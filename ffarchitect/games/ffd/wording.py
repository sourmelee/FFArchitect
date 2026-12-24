"""Plain words for what the editor shows, shared with FFOracle where both describe the same thing.

Owner decision 2026-12-24: FFOracle's wording (``ffd.titles.dimensions.scripts``)
is used wherever both apps describe the same thing.

Directions: 0 up, 1 down, 2 left, 3 right. FFOracle 0.52.0 said the opposite for
0 and 1; an ARM check of the library's step table and walk / face routines
confirmed FFArchitect's labels and FFOracle was corrected (upstream finding U14,
FFOracle ``ffd/field/directions.py``). The frequency, opacity and altitude commands
of 0x68 were settled the same way: FFArchitect's labels stay (U15, FFOracle
``ffd/field/chara_commands.py``).
"""
from __future__ import annotations

# How an event starts (FFOracle ``START``, events.md "Boot conditions"); used when FFOracle
# is older than 0.49.0 and has no such table.
_START = {0: "called", 1: "talk to or examine", 2: "walk into", 3: "walks into the player", 4: "by itself",
          5: "in the background", 6: "step on", 7: "stand on", 8: "confirm on"}

# One line of help per start condition, in the editor's own words.
START_HELP = {
    0: "Runs only when another event or the game calls it.",
    1: "Runs when the player presses the action button facing it.",
    2: "Runs when the player walks into this character.",
    3: "Runs when this character walks into the player.",
    4: "Runs by itself, again and again, while its conditions hold. Nothing else moves meanwhile.",
    5: "Runs in the background while its conditions hold.",
    6: "Runs when the player finishes a step inside its rectangle.",
    7: "Runs on every frame the player stands inside its rectangle.",
    8: "Runs when the player presses the action button inside its rectangle.",
}

DIRECTIONS = {0: "Up", 1: "Down", 2: "Left", 3: "Right"}


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def start_conditions() -> dict[int, str]:
    """Start condition number -> label in FFOracle's words, capitalised."""
    try:
        from ffd.titles.dimensions.scripts import START
        words = {number: START.get(number, _START[number]) for number in _START}
    except Exception:
        words = _START
    return {number: _sentence(text) for number, text in words.items()}


TRIGGER_LABELS = start_conditions()
