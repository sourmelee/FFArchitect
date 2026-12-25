"""One file that others can play: an ``.ffgame`` holds the changes of a project and the maker's own pictures and
sounds, never the game's own files.

The format is in FFSeraph ``docs/GAME_LIBRARY.md``; FFSeraph's launcher makes the game playable from the player's own
Final Fantasy Dimensions files. A changed file is written as pieces to copy from the player's files, found in the same
file first and then in every other data file, and the bytes that are nowhere in them: the maker's own work. A picture drawn
over an original is stored the same way, as pieces of the original's pixels and the pixels that are new.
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

import numpy as np
from PIL import Image

FORMAT = "ffgame/1"
SUFFIX = ".ffgame"
OWN_FILES = "own pictures and sounds"   # under "needs": a launcher that would leave them out refuses the game instead
CARD = "ffseraph-game.txt"
PROJECT_FORMAT = 19                     # the first project format with details of the game file
PIECE = 12                              # the shortest piece that is looked for in the player's files
VALUES = 4                              # and it has more than this many different values
TITLE_LIMIT, DESCRIPTION_LIMIT, PICTURE_LIMIT = 200, 4000, 4 << 20
ID = re.compile(r"[a-z0-9][a-z0-9-]{7,63}")
PNG = b"\x89PNG\r\n\x1a\n"
DATA = (".dat", ".bin", ".msd")
RUN = 4                                 # pixels in a row that make a piece of an original picture
ALIKE = 0.05                            # share of an original's visible pixels from which a picture counts as drawn over it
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
    own: bool = True                    # the project's own pictures and sounds go into the file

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
        if (not isinstance(self.id, str) or not ID.fullmatch(self.id) or type(self.saves) is not int
                or not 1 <= self.saves < 10 ** 9 or type(self.own) is not bool):
            raise ValueError("The details of the game file are damaged")
        if self.picture:
            check_picture(self.picture)
        return self

    def stored(self) -> dict:
        """For the project file."""
        return {"id": self.id, "title": self.title, "author": self.author, "version": self.version,
                "description": self.description, "saves": self.saves, "own": self.own, "picture": base64.b64encode(self.picture).decode("ascii")}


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


# ---- own pictures and sounds ------------------------------------------------------------
def rgba(path: Path) -> np.ndarray:
    """The pixels of a picture, one number each, as rows."""
    with Image.open(path) as image:
        return np.array(image.convert("RGBA"), dtype=np.uint8).view("<u4")[..., 0]


def picture_facts(pixels: np.ndarray) -> dict:
    height, width = pixels.shape
    return {"size": [width, height], "sha256": hashlib.sha256(pixels.tobytes()).hexdigest()}


def drawn_over(project, name: str, pixels: np.ndarray):
    """(name, pixels) of the original that a picture was made from, or None for one from scratch."""
    like = project.original_like(name)
    if like is None:
        return None
    stem = like.name.split("_")[0] if not like.name.startswith("efcimg") else like.name.rpartition("_")[0]
    best, most = None, ALIKE
    for path in sorted(project.source.glob(f"{stem}_*.png")) if "_" in like.name else [like]:
        if path.suffix != ".png":
            continue
        original = rgba(path)
        if original.shape != pixels.shape:
            continue
        seen = original >> 24 > 0
        share = np.count_nonzero(seen & (original == pixels)) / max(1, np.count_nonzero(seen))
        if share > most or share == most and path.name == name:
            best, most = (path.name, original), share
    return best


def picture_pieces(pixels: np.ndarray, original: np.ndarray) -> tuple[bytes, int]:
    """``pixels`` as pieces of ``original`` (in RGBA bytes) and new pixels; and how many pixels are new."""
    new, old = pixels.ravel(), original.ravel()
    edges = np.flatnonzero(np.diff(np.concatenate(([False], new == old, [False])).astype(np.int8)))
    out, at, count = bytearray(), 0, 0

    def add(end):
        nonlocal count
        if end > at:
            data = new[at:end].tobytes()
            out.extend(struct.pack("<BI", 2, len(data)) + data)
            count += end - at

    for start, end in zip(edges[::2].tolist(), edges[1::2].tolist()):
        if end - start >= RUN:
            add(start)
            out.extend(struct.pack("<BHII", 1, 0, 4 * start, 4 * (end - start)))
            at = end
    add(len(new))
    return bytes(out), count


def own_entries(project) -> tuple[dict, dict, int, int]:
    """(keys for ``game.json``, zip entries, number of own files, how many of them are drawn over an original)."""
    if problems := project.own_problems():
        name, text = next(iter(problems.items()))
        raise ValueError(f"{name}: {text}" + (f" (and {len(problems) - 1} more files)" if len(problems) > 1 else ""))
    own, pictures, base, entries = {}, {}, {}, {}
    for name, path in project.own_files().items():
        over = None
        if name.endswith(".png"):
            pixels = rgba(path)
            over = drawn_over(project, name, pixels)
        if over is None:
            entries[f"files/{name}"] = data = path.read_bytes()
            own[name] = facts(data)
            continue
        source, original = over
        entries[f"pictures/{name}"], _count = picture_pieces(pixels, original)
        if rebuild(entries[f"pictures/{name}"], [original.tobytes()]) != pixels.tobytes():
            raise ValueError(f"{name} could not be written into the game file")
        pictures[name] = {**picture_facts(pixels), "from": source}
        base[source] = picture_facts(original)
    info = {key: value for key, value in (("own", own), ("pictures", pictures)) if value}
    return {**info, **({"base": base} if base else {})}, entries, len(own) + len(pictures), len(pictures)


def facts(data: bytes) -> dict:
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


@dataclass(frozen=True)
class Made:
    path: Path
    files: tuple                        # the changed files
    fresh: int                          # bytes that are nowhere in the game's own files
    size: int                           # of the .ffgame
    own: int = 0                        # pictures and sounds of the maker
    drawn_over: int = 0                 # so many of them hold parts of an original, taken from the player's files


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
        built = {name: (folder / name).read_bytes() for name in project.build_data(folder)}
    old = {name: (project.source / name).read_bytes() for name in built}
    built = {name: data for name, data in sorted(built.items()) if data != old[name]}
    more, own, number, over = own_entries(project) if details.own else ({}, {}, 0, 0)
    if not details.own and (added := [name for name in project.own_files() if project.original_like(name) is None
                                      or project.original_like(name).stem != Path(name).stem]):
        raise ValueError(f"{added[0]} is not in the game, so players need yours: put your pictures and sounds into the file")
    if not built and not own:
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
            "content": "ffd-files", "ruleset": "ffd", "needs": [OWN_FILES] if own else [], "changes": listed,
            "made_with": f"FFArchitect {__version__}"}
    if pictures := more.pop("base", None):
        info["base"]["pictures"] = pictures
    info |= more
    entries = {f"changes/{name}": data for name, data in stored.items()} | own
    if details.picture:
        info["title_picture"] = "own/title.png"
        entries["own/title.png"] = details.picture
    entries = {"game.json": (json.dumps(info, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"), **entries}
    handle, temporary = tempfile.mkstemp(prefix=".ffarchitect-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, data in entries.items():
                packed = zipfile.ZIP_STORED if name.startswith("files/") else zipfile.ZIP_DEFLATED     # these are packed already
                archive.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, packed)     # same work, same file
        with zipfile.ZipFile(temporary) as archive:
            if set(archive.namelist()) != set(entries) or any(archive.read(name) != data for name, data in entries.items()):
                raise ValueError("The game file could not be read back")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return Made(path, tuple(built), count, path.stat().st_size, number, over)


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
