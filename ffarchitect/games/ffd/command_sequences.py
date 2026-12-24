"""Editor-only presets for contiguous, existing fixed-layout commands."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile

from .brush_library import bounded_bytes, no_duplicates, library_write_lock
from .command_templates import (CommandTemplate, encode as encode_template, decode as decode_template,
    label, checked_values, check_actor, ACTOR_SIZES)
from .event_commands import command_fields, update_fields, validate_change
from ...core.paths import checkout_root

FORMAT = "ffarchitect.command-sequences/1"
MAX_STEPS = 32
MAX_ENTRIES = 128
MAX_BYTES = 1024 * 1024


@dataclass(frozen=True)
class CommandSequence:
    name: str
    category: str
    steps: tuple[CommandTemplate, ...]

    @classmethod
    def capture(cls, name, category, packets, *, context=None, actors=()):
        packets = tuple(packets)
        if not 2 <= len(packets) <= MAX_STEPS:
            raise ValueError("Select 2–32 consecutive existing command blocks")
        return cls(label(name, 100), label(category, 60), tuple(
            CommandTemplate.capture(f"Step {i+1}", "Sequence", packet,
                                    context=context, actors=actors)
            for i, packet in enumerate(packets)))

    def replacements(self, packets, *, context=None, actors=(), overrides=None):
        """Apply temporary numeric parameters without changing the saved preset.

        Overrides are keyed by zero-based step index, then verified field name.
        Even with a substituted actor, original map provenance and the captured
        actor's existence remain mandatory. Never accept unknown field names,
        protected bytes, indirect targets or out-of-range preserved values.
        """
        packets = tuple(packets)
        if len(packets) != len(self.steps):
            raise ValueError("The complete sequence must fit existing command blocks")
        if overrides is None:
            overrides = {}
        if not isinstance(overrides, dict) or any(
                type(i) is not int or not 0 <= i < len(self.steps)
                or not isinstance(values, dict) for i, values in overrides.items()):
            raise ValueError("Invalid sequence parameter step")
        result = []
        for i, (step, packet) in enumerate(zip(self.steps, packets, strict=True)):
            values = step.draft(packet, context=context, actors=actors)
            changes = overrides.get(i, {})
            if set(changes) - values.keys():
                raise ValueError("Unsupported sequence parameter")
            values.update(changes)
            values = dict(checked_values(command_fields(packet), values))
            if step.opcode in ACTOR_SIZES:
                check_actor(values, actors)
            replacement = update_fields(packet, values)
            validate_change(packet, replacement)
            result.append(replacement)
        return tuple(result)

    def actor_substitution(self, old, new, *, actors):
        """Return overrides for every captured occurrence of a direct actor."""
        if (type(old) is not int or type(new) is not int
                or old not in actors or new not in actors):
            raise ValueError("Actor substitution requires unique direct character events")
        overrides = {i: {"Actor event ID": new}
                     for i, step in enumerate(self.steps)
                     if step.opcode in ACTOR_SIZES and dict(step.operands)["Actor event ID"] == old}
        if not overrides:
            raise ValueError("Actor does not occur in this sequence")
        return overrides


def encode(entry):
    return {"name": entry.name, "category": entry.category,
            "steps": [encode_template(step) for step in entry.steps]}


def decode(data):
    if not isinstance(data, dict) or set(data) != {"name", "category", "steps"}:
        raise ValueError("Invalid command sequence fields")
    if not isinstance(data["steps"], list) or not 2 <= len(data["steps"]) <= MAX_STEPS:
        raise ValueError("Invalid command sequence length")
    steps = tuple(decode_template(step) for step in data["steps"])
    if any(step.name != f"Step {i+1}" or step.category != "Sequence"
           for i, step in enumerate(steps)):
        raise ValueError("Invalid sequence step identity")
    if len({step.context for step in steps if step.context is not None}) > 1:
        raise ValueError("Sequence actor steps must share one map context")
    return CommandSequence(label(data["name"], 100), label(data["category"], 60), steps)


def validated(entries):
    if len(entries) > MAX_ENTRIES:
        raise ValueError("Command sequence library is full")
    result = tuple(decode(encode(entry)) for entry in entries)
    names = [(e.category.casefold(), e.name.casefold()) for e in result]
    if len(names) != len(set(names)):
        raise ValueError("Sequence name already exists in this category")
    return result


def sequence_path(workspace, source):
    workspace = Path(workspace).resolve()
    path = workspace.with_name("command-sequences.json")
    source = Path(source).resolve()
    checkout = checkout_root()
    for candidate in (path, path.with_name(path.name + ".lock")):
        resolved = candidate.resolve()
        if (candidate.is_symlink() or resolved == workspace or resolved == source
                or source in resolved.parents or resolved == checkout or checkout in resolved.parents):
            raise ValueError("Sequence library must be outside the source and editor checkout")
    return path


def load_sequences(path):
    try:
        raw = bounded_bytes(path, MAX_BYTES)
    except FileNotFoundError:
        return ()
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)
    if (not isinstance(data, dict) or set(data) != {"format", "sequences"}
            or data["format"] != FORMAT or not isinstance(data["sequences"], list)
            or len(data["sequences"]) > MAX_ENTRIES):
        raise ValueError("Invalid command sequence library")
    return validated(tuple(decode(entry) for entry in data["sequences"]))


def save_sequences(path, entries, *, expected):
    path = Path(path)
    entries = validated(tuple(entries))
    raw = (json.dumps({"format": FORMAT, "sequences": [encode(e) for e in entries]},
                      ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Command sequence library exceeds size limit")
    with library_write_lock(path, kind="Command sequence"):
        if load_sequences(path) != expected:
            raise ValueError("Command sequence library changed; reopen it")
        fd, tmp = tempfile.mkstemp(prefix=".command-sequences-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
