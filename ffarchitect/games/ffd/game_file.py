"""One file that others can play: an ``.ffgame`` holds the changes of a project, never the game's own files.

The format is in FFSeraph ``docs/GAME_LIBRARY.md``; FFSeraph's launcher makes the game playable from the player's own
Final Fantasy Dimensions files. A changed file is written as pieces to copy from the player's files, found in the same
file first and then in every other data file, and the bytes that are nowhere in them: the maker's own work.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

FORMAT = "ffgame/1"
SUFFIX = ".ffgame"
CARD = "ffseraph-game.txt"
PROJECT_FORMAT = 19                     # the first project format with details of the game file
PIECE = 12                              # the shortest piece that is looked for in the player's files
VALUES = 4                              # and it has more than this many different values
TITLE_LIMIT, DESCRIPTION_LIMIT, PICTURE_LIMIT = 200, 4000, 4 << 20
ID = re.compile(r"[a-z0-9][a-z0-9-]{7,63}")
PNG = b"\x89PNG\r\n\x1a\n"
DATA = (".dat", ".bin", ".msd")
LAST = "system_message.msd"             # differs between Android 1.1.9 and 1.2.0: a source only when nothing else has the piece


@dataclass(frozen=True)
class Details:
    """What the maker says about the game. ``saves`` goes up when saves of earlier versions cannot go on."""

    id: str
    title: str
    author: str = ""
    version: str = "1.0"
    description: str = ""
    saves: int = 1
    picture: bytes = b""                # PNG for the title screen, or none

    def checked(self) -> "Details":
        for what, text, limit in (("Name", self.title, TITLE_LIMIT), ("Made by", self.author, TITLE_LIMIT),
                                  ("Version", self.version, TITLE_LIMIT)):
            if not isinstance(text, str) or text and not text.isprintable():
                raise ValueError(f"{what} is one line of text")
            if len(text.encode("utf-8")) > limit:
                raise ValueError(f"{what} is too long")
        if not self.title.strip():
            raise ValueError("Give the game a name")
        if not isinstance(self.description, str) or len(self.description) > DESCRIPTION_LIMIT:
            raise ValueError(f"The description can have {DESCRIPTION_LIMIT} characters")
        if not isinstance(self.id, str) or not ID.fullmatch(self.id) or type(self.saves) is not int or not 1 <= self.saves < 10 ** 9:
            raise ValueError("The details of the game file are damaged")
        if self.picture:
            check_picture(self.picture)
        return self

    def stored(self) -> dict:
        """For the project file."""
        return {"id": self.id, "title": self.title, "author": self.author, "version": self.version,
                "description": self.description, "saves": self.saves, "picture": base64.b64encode(self.picture).decode("ascii")}


def new_id(title: str) -> str:
    """A name for the game's save folder that no other game has: ``the-lamp-of-hollowmere-3f0c2b7e``."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower()
    words = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40].strip("-")
    return f"{words or 'game'}-{uuid.uuid4().hex[:8]}"


def check_picture(data: bytes) -> tuple[int, int]:
    """Width and height of a title picture."""
    if not data.startswith(PNG) or len(data) < 33 or data[12:16] != b"IHDR":
        raise ValueError("The title picture must be a PNG file")
    if len(data) > PICTURE_LIMIT:
        raise ValueError("The title picture is larger than 4 MB")
    width, height = struct.unpack(">II", data[16:24])
    if not (0 < width <= 4096 and 0 < height <= 4096):
        raise ValueError("The title picture can have up to 4096 × 4096 pixels")
    return width, height


def read_details(stored: dict) -> Details | None:
    """The details in a project; None when it has none."""
    if not stored:
        return None
    try:
        values = dict(stored)
        picture = base64.b64decode(values.pop("picture", ""), validate=True)
        return Details(**values, picture=picture).checked()
    except (TypeError, binascii.Error) as exc:
        raise ValueError("The details of the game file are damaged") from exc


# ---- changed files -------------------------------------------------------------------
def pieces(new: bytes, old: bytes) -> list:
    """``new`` as ``bytes`` that are not in ``old`` and ``(offset, length)`` that are."""
    places, found, fresh, at = {}, [], bytearray(), 0
    for offset in range(len(old) - PIECE, -1, -1):
        places[old[offset:offset + PIECE]] = offset
    follow = 0                          # where the last piece went on: an unchanged part stays one piece
    while at < len(new):
        gram = new[at:at + PIECE]
        offset = follow if len(gram) == PIECE and old[follow:follow + PIECE] == gram else places.get(gram)
        if offset is None:
            fresh.append(new[at])
            at += 1
            follow += 1
            continue
        while fresh and offset and old[offset - 1] == fresh[-1]:
            fresh.pop()
            offset, at = offset - 1, at - 1
        length = PIECE
        while at + length < len(new) and offset + length < len(old) and new[at + length] == old[offset + length]:
            length += 1
        if fresh:
            found.append(bytes(fresh))
            fresh.clear()
        found.append((offset, length))
        at, follow = at + length, offset + length
    if fresh:
        found.append(bytes(fresh))
    return found


def elsewhere(fresh: list, files) -> dict:
    """Where the player's files have the pieces of ``fresh``: ``{piece: (file, offset)}``. ``files`` = (name, bytes).
    A run of the same few values, such as a row of grass, is nobody's work and is not looked for."""
    wanted = {part[at:at + PIECE] for part in fresh for at in range(len(part) - PIECE + 1)
              if len(set(part[at:at + PIECE])) > VALUES}
    found = {}
    for name, data in files:
        if not wanted:
            break
        for offset in range(len(data) - PIECE + 1):
            piece = data[offset:offset + PIECE]
            if piece in wanted:
                found[piece] = name, offset
                wanted.discard(piece)
    return found


def changes(new: bytes, own: str, files: dict, found: dict) -> tuple[bytes, list, int]:
    """The changed file ``own`` as the game file stores it, the files it copies from, and how many bytes are new."""
    sources, out, count = [], bytearray(), 0

    def copy(name, offset, length):
        if name not in sources:
            sources.append(name)
        out.extend(struct.pack("<BHII", 1, sources.index(name), offset, length))

    def add(data):
        nonlocal count
        if data:
            out.extend(struct.pack("<BI", 2, len(data)) + data)
            count += len(data)

    for part in pieces(new, files[own]) if own in files else [new]:
        if type(part) is tuple:
            copy(own, *part)
            continue
        at = start = 0
        while at < len(part):
            place = found.get(part[at:at + PIECE])
            if place is None:
                at += 1
                continue
            name, offset = place
            length, data = PIECE, files[name]
            while at + length < len(part) and offset + length < len(data) and part[at + length] == data[offset + length]:
                length += 1
            add(part[start:at])
            copy(name, offset, length)
            at = start = at + length
        add(part[start:])
    return bytes(out), sources, count


def rebuild(stored: bytes, sources: list) -> bytes:
    """What the launcher makes of a stored file; the check after writing."""
    out, at = bytearray(), 0
    while at < len(stored):
        if stored[at] == 1:
            source, offset, length = struct.unpack_from("<HII", stored, at + 1)
            out += sources[source][offset:offset + length]
            at += 11
        else:
            length, = struct.unpack_from("<I", stored, at + 1)
            out += stored[at + 5:at + 5 + length]
            at += 5 + length
    return bytes(out)


def facts(data: bytes) -> dict:
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


@dataclass(frozen=True)
class Made:
    path: Path
    files: tuple                        # the changed files
    fresh: int                          # bytes that are nowhere in the game's own files
    size: int                           # of the .ffgame


def make(project, details: Details, path: Path) -> Made:
    """Write the applied edits of ``project`` as the game file ``path`` and read it back."""
    from ... import __version__
    details.checked()
    path = Path(path).resolve()
    if path == project.source or project.source in path.parents:
        raise ValueError("Save the game file outside the original asset folder")
    if not path.parent.is_dir():
        raise ValueError("Choose a folder that exists")
    data_files = [item for item in project.source.iterdir() if item.is_file() and item.suffix.lower() in DATA]
    with tempfile.TemporaryDirectory(prefix="ffarchitect-game-") as temp:
        folder = Path(temp) / "assets"
        folder.mkdir()                  # an existing folder is taken as it is: no pictures and sounds here
        for item in data_files:
            shutil.copyfile(item, folder / item.name)
        built = {name: (folder / name).read_bytes() for name in project.build_for_test(folder)}
    old = {name: (project.source / name).read_bytes() for name in built}
    built = {name: data for name, data in sorted(built.items()) if data != old[name]}
    if not built:
        raise ValueError("The project has no changes yet, so there is no game to give to others")
    fresh = [part for name, data in built.items() for part in pieces(data, old[name]) if type(part) is bytes]
    order = sorted((item.name for item in data_files), key=lambda name: (name not in built, name == LAST, name))
    files = dict(old)

    def pool():
        for name in order:
            if name not in files:
                files[name] = (project.source / name).read_bytes()
            yield name, files[name]

    found = elsewhere(fresh, pool())
    stored, listed, base, count = {}, {}, {}, 0
    for name, data in built.items():
        stored[name], sources, new = changes(data, name, files, found)
        if rebuild(stored[name], [files[source] for source in sources]) != data:
            raise ValueError(f"{name} could not be written into the game file")
        listed[name] = {**facts(data), "from": sources}
        base |= {source: facts(files[source]) for source in {name, *sources}}
        count += new
    info = {"format": FORMAT, "id": details.id, "title": details.title.strip(), "author": details.author.strip(),
            "version": details.version.strip(), "description": details.description.strip(), "saves": details.saves,
            "base": {"game": "ffd", "edition": edition(project.android.release_id), "files": base},
            "content": "ffd-files", "ruleset": "ffd", "needs": [], "changes": listed,
            "made_with": f"FFArchitect {__version__}"}
    entries = {f"changes/{name}": data for name, data in stored.items()}
    if details.picture:
        info["title_picture"] = "own/title.png"
        entries["own/title.png"] = details.picture
    entries = {"game.json": (json.dumps(info, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"), **entries}
    handle, temporary = tempfile.mkstemp(prefix=".ffarchitect-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, data in entries.items():
                archive.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)   # same work, same file
        with zipfile.ZipFile(temporary) as archive:
            if {name: archive.read(name) for name in archive.namelist()} != entries:
                raise ValueError("The game file could not be read back")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return Made(path, tuple(built), count, path.stat().st_size)


def write_card(stored: dict, folder: Path) -> None:
    """Name a test from New Game as players will see it: the card FFSeraph reads beside the game data. {} = none."""
    details = read_details(stored)
    (folder / CARD).unlink(missing_ok=True)
    (folder / "title.png").unlink(missing_ok=True)
    if details is None:
        return
    lines = ["FFSeraph game card 1", f"id={details.id}", f"saves={details.saves}", f"title={details.title}",
             f"author={details.author}", f"version={details.version}", "base=ffd", "ruleset=ffd"]
    if details.picture:
        (folder / "title.png").write_bytes(details.picture)
        lines.append("title-picture=title.png")
    (folder / CARD).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def edition(release: str | None) -> str:
    """``1.2.0`` of FFArchitect's name for a release."""
    found = re.search(r"\d+(\.\d+)+", release or "")
    return found[0] if found else ""


def file_name(details: Details) -> str:
    """A name for the file that every system takes."""
    words = re.sub(r"[^\w .-]+", " ", details.title)
    return (" ".join(words.split()).strip(". ") or "Game") + SUFFIX
