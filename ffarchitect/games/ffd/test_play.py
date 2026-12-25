"""Test play from an FFSeraph game file: the copy of the save, the run folder, the game's command line.

The player's save is only read. A copy goes to a new temporary folder, which is also the game's
save and settings folder for the run, so nothing written while testing reaches the player's files.

A save names the game data it was made with, and FFSeraph refuses it for other data. The copy
therefore gets the identity of the tested folder, as the game itself computes it
(``--check-native-save-data``). For "start here" the copy also gets the map, layer, tile and
facing; actors and a pending map change stored for the old place are left out, which makes the
load an ordinary Load Game (FFSeraph ``docs/NATIVE_SAVES.md``: "a load is a map load").
"""
from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import game_file

FACINGS = ((1, "Down"), (0, "Up"), (2, "Left"), (3, "Right"))
OLD_PLACE = ("field_resume", "map_entry")           # ACTR, MOVE: only valid where the save was made
OLD_CHUNKS = ("ACTR", "MOVE")
# The player's settings beside the saves folder, so that a test plays with the same keys and sound.
SETTINGS = ("controls.cfg", "window-colors.cfg", "audio-options.txt", "gameplay-options.txt",
            "graphics-options.txt")
DISPLAY = "preview-display.cfg"
WINDOWED = "FFSERAPH_DISPLAY 2\nexpanded 1\ndebug 0\nfullscreen 0\n"
NOT_THE_GAME = ("This is not a game program that test play can use. Choose ffseraph_desktop (FFSeraph "
                "build/sdl/Release) or FFSeraphGame of FFSeraph 0.3 or later.")


@dataclass(frozen=True)
class Place:
    map_key: str            # "group:pack:map"
    x: int
    y: int
    layer: int = 0
    facing: int = 1

    @property
    def group(self) -> int:
        return int(self.map_key.split(":")[0])

    @property
    def map_id(self) -> int:
        return int(self.map_key.split(":")[2])


def without_chunk(raw: bytes, name: str) -> bytes:
    """The same save file without one chunk; ``raw`` itself when it has none or is not a sound file."""
    from ffd.formats.ffseraph_save import HEADER, MAGIC, fnv64
    if len(raw) < HEADER or raw[:4] != MAGIC or fnv64(raw[:24], raw[HEADER:]) != int.from_bytes(raw[24:32], "little"):
        return raw
    kept, count, at = bytearray(), 0, HEADER
    while at + 12 <= len(raw):
        end = at + 12 + int.from_bytes(raw[at + 8:at + 12], "little")
        if raw[at:at + 4] != name.encode("ascii"):
            kept += raw[at:end]
            count += 1
        at = end
    if len(kept) == len(raw) - HEADER:
        return raw
    head = raw[:12] + struct.pack("<IQ", count, len(kept))
    return head + struct.pack("<Q", fnv64(head, kept)) + bytes(kept)


def with_game(raw: bytes, details) -> bytes:
    """The save as one of the maker's own game (chunk GAME, FFSeraph ``docs/NATIVE_SAVES.md``)."""
    from ffd.formats.ffseraph_save import HEADER, fnv64
    raw = without_chunk(raw, "GAME")
    text = lambda value: struct.pack("<H", len(value.encode())) + value.encode()
    chunk = struct.pack("<I", 1) + text(details.id) + struct.pack("<I", details.saves) + text("ffd") + text(details.title) + text(details.version)
    body = raw[HEADER:] + b"GAME" + struct.pack("<II", 1, len(chunk)) + chunk
    head = raw[:12] + struct.pack("<IQ", int.from_bytes(raw[12:16], "little") + 1, len(body))
    return head + struct.pack("<Q", fnv64(head, body)) + body


def decode_save(raw: bytes) -> dict:
    """The save as FFOracle reads it; ValueError with a plain reason when it cannot start a test.

    ASST (gameplay assists were used, FFSeraph 0.2+) is left out, because FFOracle before `3c036eb`
    refuses it; the assists themselves follow the copied gameplay settings. So is GAME, which names the game
    of a save from FFSeraph's library: a test starts the opened folder, whatever the game is called.
    """
    from ffd.formats import ffseraph_save
    save = ffseraph_save.decode(without_chunk(without_chunk(raw, "ASST"), "GAME"))
    if "session" in save:
        raise ValueError("This file is a suspended session (made in a battle or scene). "
                         "Save the game normally and choose that file.")
    return save


def describe(save: dict, map_name=lambda story, map_id: "", chapter=lambda story: "") -> str:
    """``Sol, Diana, ... · Chapter 3 · World of Light [1] at 72,69 · 12:34 played``."""
    meta, names = save["meta"], save["names"]
    group = save["party"]["groups"][save["party"]["active"]]
    members = [names[member] for member in group if 0 <= member < len(names)] or [meta["leader"]]
    story = save["bank"]["story"]
    place = f"{map_name(story, meta['map']) or 'Map'} [{meta['map']}] at {meta['x']},{meta['y']}"
    minutes = meta["frames"] // 30 // 60
    return " \u00b7 ".join(part for part in (", ".join(members), chapter(story), place,
                                            f"{minutes // 60}:{minutes % 60:02} played") if part)


def scenario_page(boot: bytes, story: int) -> int:
    """The event page set that a chapter starts with (scenario record byte 7, FFSeraph loadStoryData)."""
    from ffd.boot.scenario import parse_scenario_android
    record = next((row for row in parse_scenario_android(boot) if row["index"] == story), None)
    if record is None:
        raise ValueError(f"boot_data.dat has no chapter record {story}")
    return record["bytes"][0]


def test_copy(raw: bytes, fingerprint: int, content: int | None = None, place: Place | None = None,
              page=None, keep_actors: bool = True) -> bytes:
    """The save for one test; ``raw`` itself is returned unchanged when nothing has to differ.

    ``page(story)`` is asked for the event page set when ``place`` is in another chapter.
    ``keep_actors=False`` drops the stored actors, for a map whose events were edited.
    """
    from ffd.formats import ffseraph_save
    save = decode_save(raw)
    meta, bank = save["meta"], save["bank"]
    drop = set()
    if "field_resume" in save and not keep_actors:
        drop.add("ACTR")
    if place is not None:
        meta.update(map=place.map_id, layer=place.layer, x=place.x, y=place.y,
                    direction=place.facing, facing=place.facing, kind="normal")
        drop.update(OLD_CHUNKS)
        drop.add("MPNM")                            # the slot label of the old map
        if bank["story"] != place.group:
            # What the game does when the story moves to another chapter (loadStoryData).
            bank["story"] = bank["message_bank"] = place.group
            bank["base_page"] = bank["page"] = page(place.group)
            for flags in bank["flags1"]:
                flags[0] &= ~1
    meta["game_data"] = fingerprint
    for extension in save["extensions"]:            # GDID: u32 version 2, u64 content identity
        if extension["id"] == "GDID" and content is not None:
            extension["hex"] = struct.pack("<IQ", 2, content).hex()
    save["_order"] = [chunk for chunk in save["_order"] if chunk not in drop]
    if "ACTR" in drop:
        save.pop("field_resume", None)
    if "MOVE" in drop:
        save.pop("map_entry", None)
    if "MPNM" in drop:
        meta.pop("map_name_id", None)
    return ffseraph_save.encode(save)


test_copy.__test__ = False              # not a test case


def default_game() -> Path | None:
    """The player build of a sibling FFSeraph checkout, when there is one."""
    from .ffseraph_support import default_checkout
    build = default_checkout() / "build"
    names = [build / "sdl" / "Release" / "ffseraph_desktop.exe"] if sys.platform == "win32" else [
        build / "linux-desktop" / "ffseraph_desktop", build / "sdl" / "ffseraph_desktop"]
    return next((path for path in names if path.is_file()), None)


def _run(args, timeout):
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    return subprocess.run([str(arg) for arg in args], stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=timeout, cwd=Path(args[0]).parent, **flags)


def game_version(executable: Path) -> str:
    """``--version`` of the game; ValueError when the program is something else or too old."""
    try:
        text = _run([executable, "--version"], 15).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(NOT_THE_GAME) from exc
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)\S*", text)
    if match is None or (int(match[1]), int(match[2])) < (0, 3):
        raise ValueError(NOT_THE_GAME)
    return text


def check_save_data(executable: Path, assets: Path, save: Path) -> dict:
    """The game's own comparison: ``fingerprint`` and ``content`` of the folder, ``matches``."""
    try:
        done = _run([executable, "--check-native-save-data", assets, save], 180)
        result = json.loads(done.stdout)
        return {"fingerprint": int(result["fingerprint"], 16), "content": int(result["content"], 16),
                "matches": bool(result["matches"])}
    except subprocess.TimeoutExpired as exc:
        raise ValueError("The game took too long to check the save") from exc
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        reason = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"The game could not check the save: {reason[-1] if reason else 'no answer'}") from exc


def settings_homes(save: Path) -> list[Path]:
    """Where the settings that belong to a save can be; games of FFSeraph's library (library/<id>/saves) share those beside it."""
    home = save.parent.parent
    return [home, save.parent, *([home.parent.parent] if home.parent.name == "library" else [])]


def prepare_run(folder: Path, homes) -> Path:
    """Make ``folder`` the game's own save and settings folder, with the player's settings from the first of ``homes``
    that has some; returns the saves folder in it."""
    saves = folder / "saves"
    saves.mkdir()
    for home in homes:
        found = [home / name for name in SETTINGS if (home / name).is_file()]
        if found:
            for path in found:
                (folder / path.name).write_bytes(path.read_bytes())
            break
    display = next((home / DISPLAY for home in homes if (home / DISPLAY).is_file()), None)
    text = display.read_text(encoding="utf-8", errors="replace") if display else ""
    if text.startswith("FFSERAPH_DISPLAY 2"):       # a window beside the editor, everything else as chosen
        text = re.sub(r"(?m)^fullscreen .*$", "fullscreen 0", text)
    else:
        text = WINDOWED
    (folder / DISPLAY).write_text(text, encoding="utf-8", newline="\n")
    return saves


def play_arguments(executable: Path, assets: Path, saves: Path, save: Path | None, developer: bool = False) -> list[str]:
    args = [str(executable), str(assets), "--save-dir", str(saves)]
    return args + (["--load-save", str(save)] if save is not None else []) + (["--developer"] if developer else [])


def start_new_game(executable: Path, assets: Path, folder: Path, developer: bool = False, save: Path | None = None) -> list[str]:
    """The command line that shows the title screen of ``assets`` with no saves. The settings are those beside
    ``save``, when one is chosen, or else beside the game."""
    homes = [*(settings_homes(save) if save is not None else ()), executable.parent]
    return play_arguments(executable, assets, prepare_run(folder, homes), None, developer)


def name_the_game(executable: Path, assets: Path, copy: Path, stored: dict) -> bool:
    """Let a test from a save run as the maker's own game, as for players: with its name, and with texts that break by
    their letters. False with an FFSeraph up to 0.3.7, which does not know such saves; the test runs as before then."""
    details = game_file.read_details(stored)
    if details is None:
        return False
    raw = copy.read_bytes()
    game_file.write_card(stored, assets.parent)
    copy.write_bytes(with_game(raw, details))
    try:
        if check_save_data(executable, assets, copy)["matches"]:
            return True
    except ValueError:
        pass
    game_file.write_card({}, assets.parent)
    copy.write_bytes(raw)
    return False


def start(executable: Path, assets: Path, save: Path, folder: Path, place: Place | None = None,
          developer: bool = False, keep_actors: bool = True) -> list[str]:
    """Write the copy of ``save`` for ``assets`` into the new ``folder``; returns the command line."""
    raw = without_chunk(save.read_bytes(), "GAME")
    decode_save(raw)
    saves = prepare_run(folder, settings_homes(save))
    copy = folder / "test.ffsave"
    copy.write_bytes(raw)
    data = check_save_data(executable, assets, copy)
    if not data["matches"] or place is not None or not keep_actors:
        copy.write_bytes(test_copy(
            raw, data["fingerprint"], data["content"], place,
            lambda story: scenario_page((assets / "boot_data.dat").read_bytes(), story), keep_actors))
        if not check_save_data(executable, assets, copy)["matches"]:
            raise ValueError("The game does not accept the copy of this save")
    return play_arguments(executable, assets, saves, copy, developer)
