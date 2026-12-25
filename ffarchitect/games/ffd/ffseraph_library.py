"""Add a game file to the library of FFSeraph's launcher, by the launcher's own ``add`` command."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from .test_play import _run

NAMES = ("FFSeraphLauncher.exe", "FFSeraphLauncher", "FFSeraph")   # beside the game; the last one is the Mac app's
TOO_OLD = "This FFSeraph has no game library yet. Use one that is newer than 0.3.7."
NO_LAUNCHER = ("The launcher was not found beside this FFSeraph game. Keep FFSeraphLauncher and FFSeraphGame together, "
               "or make a game file and add it in the launcher yourself.")


def launcher(game: Path) -> list[str]:
    """The command of the launcher that belongs to ``game``: the program beside it, or the script of its checkout."""
    game = Path(game)
    try:
        usage = _run([game, "--help"], 15).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("This FFSeraph game does not start") from exc
    if "--settings-dir" not in usage:
        raise ValueError(TOO_OLD)
    for name in NAMES:
        if (game.parent / name).is_file() and game.name != name:
            return [str(game.parent / name)]
    for folder in game.resolve().parents:
        script = folder / "launcher" / "ffseraph_launcher.py"
        if script.is_file():
            if not (script.parent / "game_library.py").is_file():
                raise ValueError(TOO_OLD)
            return [sys.executable, str(script), "--game", str(game)]
    raise ValueError(NO_LAUNCHER)


def add(command: list[str], file: Path) -> dict:
    """Add ``file``; returns what the launcher says of the game: id, title, version, folder."""
    with tempfile.TemporaryDirectory(prefix="ffarchitect-add-") as temp:
        result = Path(temp) / "result.json"
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        try:
            done = subprocess.run([*command, "--result", str(result), "add", str(file)], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=600, **flags)
            answer = json.loads(result.read_text(encoding="utf-8"))
        except subprocess.TimeoutExpired as exc:
            raise ValueError("The launcher took too long to add the game") from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("The launcher did not add the game. Is this FFSeraph complete?") from exc
    if done.returncode or "error" in answer:
        raise ValueError(f"The launcher did not add the game. {answer.get('error', '')}".strip())
    return answer
