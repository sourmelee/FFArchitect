"""Configurable keyboard shortcuts (RPG Maker 2003-style defaults).

The workspace stores only overrides (action -> Tk event sequence); defaults
apply to everything else. Sequences are limited to plain function keys and
Control/Alt/Shift combinations of letters, digits and function keys, so a
preference file cannot bind arbitrary Tk events.
"""
from __future__ import annotations

import re
import sys

# action: (label, default sequence, "history" if text fields keep the key)
ACTIONS = {
    "open_project": ("Open project", "<Control-o>", "app"),
    "save_project": ("Save project", "<Control-s>", "app"),
    "undo": ("Undo", "<Control-z>", "history"),
    "redo": ("Redo", "<Control-y>", "history"),
    "copy_selection": ("Copy map selection", "<Control-c>", "history"),
    "activate_stamp": ("Stamp the copied selection", "<Control-v>", "history"),
    "search": ("Search everything", "<Control-f>", "app"),
    "test_play": ("Test play", "<F9>", "app"),
    "layer_lower": ("Lower layer", "<F5>", "app"),
    "layer_upper": ("Next upper layer", "<F6>", "app"),
    "layer_event": ("Events", "<F7>", "app"),
    "layer_walk": ("Walking", "<F8>", "app"),
    "zoom_1": ("Zoom 1×", "<Control-Key-1>", "app"),
    "zoom_2": ("Zoom 2×", "<Control-Key-2>", "app"),
    "zoom_3": ("Zoom 3×", "<Control-Key-3>", "app"),
}

SEQUENCE = re.compile(r"^<(?:(?:Control|Alt|Shift)-){0,3}(?:Key-)?(?:F(?:[1-9]|1[0-2])|[a-z0-9])>$")
RESERVED = {"<Escape>"}


def valid_sequence(sequence):
    if not isinstance(sequence, str) or sequence in RESERVED or not SEQUENCE.match(sequence):
        return False
    modifiers = sequence[1:-1].split("-")[:-1]
    if "Key" in modifiers:
        modifiers.remove("Key")
    key = sequence[1:-1].split("-")[-1]
    # A bare letter or digit would hijack typing: require a modifier unless it is a function key.
    return len(set(modifiers)) == len(modifiers) and (key.startswith("F") and len(key) > 1 or bool(modifiers))


def canonical(sequence):
    """One spelling per key: ``<Control-Key-1>`` and ``<Control-1>`` are the same binding."""
    inner = sequence[1:-1].split("-")
    key = inner[-1]
    modifiers = sorted(m for m in inner[:-1] if m != "Key")
    if key.isdigit():
        return "<" + "-".join(modifiers + ["Key", key]) + ">"
    return "<" + "-".join(modifiers + [key]) + ">"


def validate_overrides(overrides):
    """Check stored overrides; return them as a plain dict or raise ValueError."""
    if not isinstance(overrides, dict):
        raise ValueError("Invalid shortcut preferences")
    for action, sequence in overrides.items():
        if action not in ACTIONS:
            raise ValueError(f"Unknown shortcut action: {action}")
        if not valid_sequence(sequence):
            raise ValueError(f"Invalid shortcut for {action}")
    keymap = merged(overrides)
    seen = {}
    for action, sequence in keymap.items():
        key = canonical(sequence)
        if key in seen:
            raise ValueError(f"Shortcut {sequence} is assigned to both {seen[key]} and {action}")
        seen[key] = action
    return dict(overrides)


def merged(overrides):
    return {action: overrides.get(action, default) for action, (_label, default, _kind) in ACTIONS.items()}


def display(sequence):
    """Human-readable form: ``<Control-Key-1>`` -> ``Ctrl+1``."""
    parts = [p for p in sequence[1:-1].split("-") if p != "Key"]
    names = {"Control": "Ctrl", "Alt": "Alt", "Shift": "Shift"}
    return "+".join(names.get(p, p.upper() if len(p) == 1 else p) for p in parts)


def sequence_from_event(event):
    """Tk event sequence for a key press, or None for a lone modifier key."""
    keysym = event.keysym
    if keysym in ("Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R", "Meta_L", "Meta_R"):
        return None
    modifiers = []
    if event.state & 0x4:
        modifiers.append("Control")
    if event.state & (0x20000 if sys.platform == "win32" else 0x8):   # Alt: Windows vs X11 Mod1
        modifiers.append("Alt")
    if event.state & 0x1:
        modifiers.append("Shift")
    key = keysym.lower() if len(keysym) == 1 else keysym
    sequence = "<" + "-".join(modifiers + (["Key"] if key.isdigit() else []) + [key]) + ">"
    return sequence if valid_sequence(sequence) else None
