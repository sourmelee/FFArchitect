"""Adapt FFOracle's copy of FFSentinel's module checker without copying its schema."""
from __future__ import annotations

import hashlib
import json
import shutil
import stat
import struct
import tempfile
from contextlib import contextmanager
from pathlib import Path

from PIL import Image


def checker():
    try:
        from ffd.titles.ffsentinel.tools import module_check
    except ImportError:
        module_check = None
    if not all(hasattr(module_check, name) for name in ("map_pack", "map_read", "figures", "card", "same")):
        raise ValueError("This editor needs FFOracle with FFSentinel's module/1 tools. "
                         "Set FFORACLE_DIR to a recent checkout and restart FFArchitect.")
    return module_check


@contextmanager
def checking():
    check = checker()
    try:
        yield check
    except (check.Wrong, KeyError, TypeError, IndexError, AttributeError, OverflowError,
            RecursionError, struct.error, Image.DecompressionBombError) as exc:
        raise ValueError(f"Invalid FFSeraph module: {exc}") from exc


def regular(path, directory=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)):
        raise ValueError(f"Use ordinary files and folders without links: {path.name}")


def fingerprint(files, names=None):
    """Include names as well as bytes. Never follow a link when taking a snapshot."""
    digest = hashlib.sha256()
    for i, path in enumerate(files):
        regular(path)
        digest.update((path.name if names is None else names[i]).encode("utf-8") + b"\0")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def snapshot(folder):
    digest = hashlib.sha256()
    for path in sorted(folder.iterdir()):
        digest.update(path.name.encode("utf-8") + b"\0")
        if path.is_dir():
            regular(path, directory=True)
            content = fingerprint(sorted(path.iterdir()))
        else:
            content = fingerprint([path])
        digest.update(content.encode("ascii"))
    return digest.hexdigest()


def read_json(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError(f"Duplicate key in {path.name}")
        return obj
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except RecursionError as exc:
        raise ValueError(f"Too many nested entries in {path.name}") from exc


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


EMPTY_BAG = "FFArchitect placeholder. This edition supplies no inventory layout or starting items."


def needs_bag(manifest):
    """Some IV–VI builders predate the two tables now required by the items provider."""
    if manifest.get("id") not in {"ff4-advance", "ff5-advance", "ff5-android", "ff6-advance"}:
        return False
    rules = manifest["ruleset"]
    if "items" not in rules.get("resources", ()) or {"bag", "starting_bag"} & manifest["tables"].keys():
        return False
    provider = checker().providers()["slots"]["resources"]["providers"]["items"]
    return set(provider.get("tables", ())) == {"bag", "starting_bag"}


def add_empty_bag(folder, manifest):
    """Only on a private copy. No guess at a game's item numbers, counts or limits."""
    source = {**manifest["sources"][0], "from": EMPTY_BAG}
    schema = checker().providers()["slots"]["resources"]["providers"]["items"]["columns"]
    for name in ("bag", "starting_bag"):
        filename = f"tables/{name}.json"
        if (folder / filename).exists():
            raise ValueError(f"Unlisted inventory file {filename}. Check the module in FFOracle.")
        write_json(folder / filename, {"table": name, "columns": schema[name], "source": source, "rows": []})
        manifest["tables"][name] = filename
    write_json(folder / "module.json", manifest)


def load(folder):
    """Check all written files and any pre-existing packed twins before editing."""
    with checking() as check:
        manifest = read_json(folder / "module.json")
        # No drive-relative paths, alternate streams, directory aliases or two writers to one file.
        files = manifest.get("tables", {})
        if not isinstance(files, dict) or any(
                not isinstance(file, str) or not file.startswith("tables/") or
                not check.FILE.fullmatch(file[7:]) or not file.endswith(".json")
                for file in files.values()) or len(set(files.values())) != len(files):
            raise ValueError("Each table needs a separate tables/NAME.json file")
        try:
            manifest, tables = check.load(folder)
        except check.Wrong as exc:
            if str(exc) != "the ruleset needs the table bag" or not needs_bag(manifest):
                raise
            # Keep the original table set when comparing old packed data. The
            # new tables exist only in the checked copy and the eventual build.
            check.files(folder, manifest, check.providers())
            with tempfile.TemporaryDirectory() as temp:
                staged = Path(temp) / "copy"
                shutil.copytree(folder, staged, symlinks=True, copy_function=shutil.copyfile)
                snapshot(staged)
                add_empty_bag(staged, read_json(staged / "module.json"))
                _, tables = check.load(staged)
                tables = {name: tables[name] for name in files}
        packed = folder / "tables.ffmd"
        if packed.exists() and not check.same(tables, check.read(packed.read_bytes())):
            raise ValueError("The packed tables disagree with the written tables. Rebuild the module in FFOracle.")
        return manifest, tables


def sheet(path, dots):
    regular(path)
    with checking(), Image.open(path, formats=["PNG"]) as image:
        if image.width % (16 * dots) or image.height % dots:
            raise ValueError(f"{path.name} must contain whole rows of 16 tiles at {dots} px")
        # FFSeraph addresses the first sixteen columns and up to sixteen rows.
        return image.crop((0, 0, 16 * dots, min(image.height, 16 * dots))).convert("RGBA")


def check_tiles(data, images):
    _check_limits(data, [16 * image.height // data["dots"] for image in images])


def _check_limits(data, limits):
    for layer in data["layers"]:
        for row in layer["tiles"]:
            for word in row:
                if (word & 255) >= limits[word >> 8]:
                    raise ValueError(f"Tile {word & 255} is outside sheet {data['sheets'][word >> 8]}")


def pack(folder, manifest, maps):
    """Generate runtime files only in the staged copy. Reopen them with the independent readers."""
    with checking() as check:
        if needs_bag(manifest):
            add_empty_bag(folder, manifest)
        rows = {}
        for name in maps:
            path = folder / "maps" / (name + ".json")
            data = check.map_written(name, read_json(path), folder)
            # FFSeraph clips out-of-sheet tiles. Reject them even on maps never viewed.
            limits = []
            for stem in data["sheets"]:
                key = (stem, data["dots"])
                if key not in rows:
                    image = sheet(folder / "tilesets" / (stem + ".png"), data["dots"])
                    rows[key] = image.height // data["dots"]
                limits.append(rows[key] * 16)
            _check_limits(data, limits)
            packed = check.map_pack(data)
            if len(packed) > 16 << 20:
                raise ValueError(f"Map {name} exceeds FFSeraph's 16 MiB limit")
            path.with_suffix(".map").write_bytes(packed)
        # load() compares every packed map with its written twin and checks the edited rows,
        # provider requirements, party, references and walking figures together.
        checked, tables = check.load(folder)
        if checked != manifest:
            raise ValueError("Staged module manifest changed")
        packed = check.pack(tables)
        if len(packed) > 64 << 20:
            raise ValueError("Packed tables exceed FFSeraph's 64 MiB limit")
        path = folder / "tables.ffmd"
        path.write_bytes(packed)
        if not check.same(tables, check.read(path.read_bytes())):
            raise ValueError("The packed tables did not read back unchanged")
        (folder / "ffseraph-game.txt").write_text(check.card(checked), encoding="utf-8", newline="\n")
