"""Built-in operand recipes for existing compatible event blocks only.

No native packets are fabricated. Every recipe is instantiated from the
destination's own verified layouts and preserves all protected bytes.
"""
from __future__ import annotations

from dataclasses import dataclass

from .command_sequences import CommandSequence
from .command_templates import ACTOR_SIZES


@dataclass(frozen=True)
class BehaviorPreset:
    name: str
    description: str
    steps: tuple[tuple[int, tuple[tuple[str, int], ...]], ...]

    def instantiate(self, packets, *, context=None, actors=()):
        packets = tuple(packets)
        if len(packets) != len(self.steps) or any(
                not packet or packet[0] != op
                for packet, (op, _) in zip(packets, self.steps)):
            raise ValueError("Behavior requires the listed consecutive existing commands")
        # Validate original layouts and all direct actor references first.
        original = CommandSequence.capture(self.name, "Built-in behavior", packets,
                                           context=context, actors=actors)
        actor = next((dict(step.operands)["Actor event ID"] for step in original.steps
                      if step.opcode in ACTOR_SIZES), None)
        overrides = {}
        for i, (op, fields) in enumerate(self.steps):
            values = dict(fields)
            if op in ACTOR_SIZES:
                values["Actor event ID"] = actor
            overrides[i] = values
        # The sequence model checks choices, ranges, provenance and protected bits.
        replacements = original.replacements(packets, context=context, actors=actors,
                                             overrides=overrides)
        return CommandSequence.capture(self.name, "Built-in behavior", replacements,
                                       context=context, actors=actors)


def step(op, **fields):
    return op, tuple(fields.items())


def fade(direction):
    return step(0x2a, **{"Direction": direction, "Red": 0, "Green": 0, "Blue": 0,
                        "Opacity": 255, "Fade duration (frames)": 60, "Wait for fade": 1})


BUILTIN_BEHAVIORS = (
    BehaviorPreset("Open gate (tile actor)", "Hide one actor and disable its collision.",
                   (step(0x21, Visibility=0), step(0x24, Collision=0))),
    BehaviorPreset("Close gate (tile actor)", "Show one actor and enable its collision.",
                   (step(0x21, Visibility=1), step(0x24, Collision=1))),
    BehaviorPreset("Reveal passage with fade", "Fade out, hide actor, disable collision, wait, fade in. Existing fade type is retained.",
                   (fade(0), step(0x21, Visibility=0), step(0x24, Collision=0),
                    step(0x32, Frames=30), fade(1))),
    BehaviorPreset("Flash and pause", "White flash followed by a short wait.",
                   (step(0x2b, **{"Red": 255, "Green": 255, "Blue": 255,
                                  "Duration (two frames per unit)": 15}), step(0x32, Frames=30))),
    BehaviorPreset("Reset actor offsets", "Reset horizontal and vertical offsets on one actor.",
                   (step(0x22, **{"Pixel offset": 0}), step(0x23, **{"Pixel offset": 0}))),
)


def compatible_behaviors(packets, *, context=None, actors=()):
    result = []
    for preset in BUILTIN_BEHAVIORS:
        try:
            entry = preset.instantiate(packets[:len(preset.steps)], context=context, actors=actors)
        except ValueError:
            continue
        result.append((preset, entry))
    return tuple(result)
