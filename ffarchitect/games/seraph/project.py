"""Source-bound, sparse projects for FFSeraph's experimental module format."""
from __future__ import annotations

import copy
import os
import shutil
import tempfile
from pathlib import Path

from ...core.paths import checkout_root, publish_directory
from . import MODULE
from .format import (EMPTY_BAG, checker, checking, check_tiles, clipped_tiles, fingerprint, load, needs_bag, pack, read_json,
                     sheet, snapshot, write_json)
from .layouts import blank_map, check_map_name, read_layout
from . import objects, routes


def _index(text, limit):
    if not text.isascii() or not text.isdecimal() or not 0 <= int(text) < limit or str(int(text)) != text:
        raise ValueError(f"Invalid index {text!r}")
    return int(text)


def _walls(data, plane):
    if plane == "wall":
        return data["walls"]
    level = _index(plane[4:], len(data.get("levels", ())) + 1)
    if level == 0:
        raise ValueError("Use wall for the first level")
    return data["levels"][level - 1]["walls"]


def _outside(path, source):
    if (source is not None and (path == source or source in path.parents)
            or any((p / "module.json").is_file() for p in path.parents)):
        raise ValueError("Choose a destination outside the source and other modules")


def check_destination(destination, source):
    _outside(destination, source)
    if destination.exists() or destination.is_symlink() or not destination.parent.is_dir():
        raise ValueError("Choose a new folder in an existing directory")
    if any((p / ".git").exists() or p == checkout_root() for p in destination.parents):
        raise ValueError("Build outside every repository")


class Project:
    def __init__(self, source):
        self.source = Path(source).resolve(strict=True)
        if not (self.source / "module.json").is_file():
            raise ValueError("Choose the folder containing module.json or use Module → Prepare with FFOracle.")
        self.digest = snapshot(self.source)
        self.manifest, self.tables = load(self.source)
        self.names = tuple(sorted(p.stem for p in (self.source / "maps").glob("*.json")))
        self.edits = {"imports": {}, "maps": {}, "tables": {}, "begin": self.initial_map}
        self._layouts = {}

    @property
    def initial_map(self):
        return self.manifest.get("start", {}).get("map")

    @property
    def maps(self):
        return self.names + tuple(self.edits["imports"]) + tuple(self.edits.get("rooms", {}))

    def add_room(self, name, source, width, height):
        check_map_name(name)
        if name in self.maps:
            raise ValueError(f"This module already has a map called {name}")
        if source not in self.maps:
            raise ValueError("Select an existing map to supply the tileset")
        # Point directly at the original sheet owner, even when adding a room from a room.
        source = self.edits.get("rooms", {}).get(source, {}).get("source", source)
        data = self._original(source)
        blank_map(name, data["sheets"], (width, height), data["dots"])
        self.edits.setdefault("rooms", {})[name] = {"source": source, "size": [width, height]}

    def connect(self, origin, destination, *, both=True):
        routes.connect(self, origin, destination, both)

    def disconnect(self, origin):
        routes.disconnect(self, origin)

    def place_object(self, item):
        objects.place(self, item)

    def remove_object(self, point):
        objects.remove(self, point)

    @property
    def empty_inventory(self):
        bag = self.tables.get("bag")
        return needs_bag(self.manifest) or (bag is not None and bag["source"]["from"] == EMPTY_BAG)

    def matching_map(self, data, files):
        """Only identical geometry, layer order, tile words and rendered sheets may supply walls."""
        found = None
        for key in self.names:
            original = self._original(key)
            if (any(original[field] != data[field] for field in ("dots", "size", "layers"))
                    or len(original["sheets"]) != len(files)):
                continue
            paths = [self.source / "tilesets" / (stem + ".png") for stem in original["sheets"]]
            if all(sheet(a, data["dots"]).tobytes() == sheet(b, data["dots"]).tobytes()
                   for a, b in zip(paths, files)):
                if found is not None:
                    return None
                found = key
        return found

    def import_layout(self, name, path):
        path = Path(path).resolve(strict=True)
        if name in self.maps:
            raise ValueError(f"This module already has a map called {name}")
        data, files, digest = read_layout(name, path)
        if any((self.source / "tilesets" / (stem + ".png")).exists() for stem in data["sheets"]):
            raise ValueError("A sheet with that name already exists. Choose another map name.")
        match = self.matching_map(data, files)
        self._layouts[name] = (data, files, digest)
        self.edits["imports"][name] = {"path": str(path), "digest": digest, "match": match}
        return match

    def _layout(self, name, *, verify=False):
        item = self.edits["imports"][name]
        if verify or name not in self._layouts or self._layouts[name][2] != item["digest"]:
            self._layouts[name] = read_layout(name, Path(item["path"]))
        data, files, digest = self._layouts[name]
        if digest != item["digest"]:
            raise ValueError(f"The layout or sheets for {name} changed")
        if match := item["match"]:
            original = self._original(match)
            data = {**data, "walls": original["walls"], "start": original["start"]}
        return data, files

    def _original(self, name):
        if name in self.names:
            return read_json(self.source / "maps" / (name + ".json"))
        if name in self.edits["imports"]:
            return copy.deepcopy(self._layout(name)[0])
        if name in self.edits.get("rooms", {}):
            room = self.edits["rooms"][name]
            source = self._original(room["source"])
            return blank_map(name, source["sheets"], room["size"], source["dots"])
        raise ValueError(f"Unknown map {name!r}")

    def sheets(self, name, data):
        name = self.edits.get("rooms", {}).get(name, {}).get("source", name)
        if name in self.names:
            paths = [self.source / "tilesets" / (stem + ".png") for stem in data["sheets"]]
        else:
            paths = self._layout(name)[1]
        images = [sheet(path, data["dots"]) for path in paths]
        check_tiles(data, images, clipped=clipped_tiles(self.manifest) and name in self.names)
        return images

    def _paint(self, name, changes):
        data = self._original(name)
        w, h = data["size"]
        for key, value in changes.items():
            if key == "start":
                if not isinstance(value, dict) or set(value) != {"x", "y", "facing"}:
                    raise ValueError("A starting square needs x, y and a facing")
                data["start"] = value
                continue
            plane, xx, yy = key.split(":")
            x, y = _index(xx, w), _index(yy, h)
            if plane.startswith("wall"):
                if not isinstance(value, str) or len(value) != 1 or value not in checker().WALLS:
                    raise ValueError("Choose a wall sign supported by this version of FFOracle")
                walls = _walls(data, plane)
                row = walls[y]
                walls[y] = row[:x] + value + row[x+1:]
            else:
                layer = _index(plane, len(data["layers"]))
                data["layers"][layer]["tiles"][y][x] = value
        with checking() as check:
            return check.map_written(name, data)

    def map(self, name):
        return self._paint(name, self.edits["maps"].get(name, {}))

    def paint(self, name, changes):
        """One stroke is all or nothing, including moving the start and changing its old wall."""
        base = self._original(name)
        merged = {**self.edits["maps"].get(name, {}), **changes}
        data = self._paint(name, merged)
        if self.edits.get("routes") or self.edits.get("objects"):
            routes.check_walls(self, name, data)
        images = self.sheets(name, data)
        for key, word in changes.items():
            if key != "start" and not key.startswith("wall"):
                if (word & 255) >= 16 * images[word >> 8].height // data["dots"]:
                    raise ValueError("Choose a tile on the sheet")
        for key in changes:
            if key == "start":
                old = base["start"]
            else:
                plane, x, y = key.split(":")
                old = (_walls(base, plane)[int(y)][int(x)] if plane.startswith("wall") else
                       base["layers"][int(plane)]["tiles"][int(y)][int(x)])
            if merged[key] == old:
                del merged[key]
        self._store("maps", name, merged)
        return data

    def _store(self, group, name, changes):
        if changes:
            self.edits[group][name] = copy.deepcopy(changes)
        else:
            self.edits[group].pop(name, None)

    def edit_snapshot(self):
        """Only the outer dictionaries change in place. Each stroke or form replaces its entry."""
        return {key: copy.copy(value) for key, value in self.edits.items()}

    def value(self, table, row, column):
        base = self.tables[table]["rows"][row][column]
        return self.edits["tables"].get(table, {}).get(f"{row}:{column}", base)

    def set_fields(self, name, changes):
        """Validate the entire form against the schema, including references inside lists."""
        if name not in self.tables or name == "figures":
            raise ValueError(f"Unknown or read-only table {name}")
        table = self.tables[name]
        merged = dict(self.edits["tables"].get(name, {}))
        with checking() as check:
            for key, value in changes.items():
                index, column = key.split(":")
                row = _index(index, len(table["rows"]))
                kind = table["kinds"][column]
                check.value(f"{name} {key}", value, kind)
                if kind[0] == "text":
                    value.encode("utf-8")
                if kind[0] == "ref" or kind[:2] == ("list", "ref"):
                    for ref in (value if kind[0] == "list" else [value]):
                        if ref is not None and not 0 <= ref < len(self.tables[kind[-1]]["rows"]):
                            raise ValueError(f"No row {ref} in {kind[-1]}")
                if name == "characters" and column == "figure" and value is None:
                    party = self.manifest.get("start", {}).get("party", [])
                    if party and row == party[0] and self.edits["begin"] is not None:
                        raise ValueError("The first character needs a walking figure")
                if table["rows"][row][column] == value:
                    merged.pop(key, None)
                else:
                    merged[key] = value
        if objects.has_remedies(self, name):
            for index in {key.split(":")[0] for key in changes if key.endswith((":field", ":amount"))}:
                original = table["rows"][int(index)]
                effect = merged.get(f"{index}:field", original["field"])
                amount = merged.get(f"{index}:amount", original["amount"])
                if effect not in objects.REMEDIES or (effect and not 1 <= amount <= 65535):
                    raise ValueError("Choose a field remedy and an amount from 1 to 65535, or Battle only.")
        if name in ("bag", "starting_bag") and {"bag", "starting_bag"} <= self.tables.keys():
            self._check_inventory(name, merged)
        if name in ("maps", "exits", "bag", "chests", "people", "battles", "fights") and (
                self.edits.get("routes") or self.edits.get("objects")):
            draft = copy.copy(self)
            draft.edits = self.edit_snapshot()
            draft._store("tables", name, merged)
            routes.validate(draft)
            objects.validate(draft, draft.edits.get("objects", ()))
        self._store("tables", name, merged)

    def _check_inventory(self, name, merged):
        """Check the proposed form against FFSeraph's items provider before changing the project."""
        def rows(table):
            edits = merged if table == name else self.edits["tables"].get(table, {})
            for index, row in enumerate(self.tables[table]["rows"]):
                yield {k: edits.get(f"{index}:{k}", v) for k, v in row.items()}

        ranges = []
        places = 0
        for kind in sorted(rows("bag"), key=lambda r: r["first"]):
            first, many, most = kind["first"], kind["many"], kind["most"]
            table = self.tables.get(kind["table"])
            if not table or not 0 < many <= len(table["rows"]) or most <= 0:
                raise ValueError("Choose an existing item table, a valid row count and a positive stack limit")
            if ranges and first < ranges[-1][1]:
                raise ValueError("Inventory number ranges cannot overlap")
            ranges.append((first, first + many, most))
            places += many
        slots, numbers = set(), set()
        for item in rows("starting_bag"):
            slot, number = item["slot"], item["number"]
            limit = next((maximum for lo, hi, maximum in ranges if lo <= number < hi), 0)
            if slot >= places or slot in slots or number in numbers:
                raise ValueError("Use each item and each available starting slot only once")
            if not limit or not 1 <= item["count"] <= limit:
                raise ValueError(f"Choose a listed item with a valid starting count (item {number}, limit {limit})")
            slots.add(slot)
            numbers.add(number)

    def begin_on(self, name):
        party = self.manifest.get("start", {}).get("party", [])
        people = self.tables.get("characters", {})
        if name not in self.maps:
            raise ValueError("Select a map to begin on")
        if (not party or people.get("kinds", {}).get("figure") != ("ref", "figures")
                or self.value("characters", party[0], "figure") is None):
            raise ValueError("The module needs a starting party with a walking figure")
        self.edits["begin"] = name

    def _restore(self, edits):
        if not isinstance(edits, dict) or set(edits) - {"rooms", "routes", "objects"} != set(self.edits):
            raise ValueError("Unsupported module edits")
        with checking():
            for name, item in edits["imports"].items():
                if set(item) != {"path", "digest", "match"} or not Path(item["path"]).is_absolute():
                    raise ValueError("Invalid layout reference")
                self.import_layout(name, item["path"])
                if self.edits["imports"][name] != item:
                    raise ValueError(f"The layout or sheets for {name} changed")
            for name, room in edits.get("rooms", {}).items():
                self.add_room(name, room["source"], *room["size"])
            for name, changes in edits["maps"].items():
                self.paint(name, changes)
            for name, changes in edits["tables"].items():
                self.set_fields(name, changes)
            if edits["begin"] is not None:
                self.begin_on(edits["begin"])
            for route in edits.get("routes", []):
                self.connect(route["from"], route["to"], both=route["both"])
            for item in edits.get("objects", []):
                self.place_object(item)
            if self.edits != edits:
                raise ValueError("Inconsistent module edits")

    @classmethod
    def load(cls, path):
        data = read_json(Path(path))
        if (not isinstance(data, dict) or data.get("format") != "ffarchitect" or data.get("game") != MODULE.key
                or type(data.get("version")) is not int or data["version"] != 1
                or set(data) != {"format", "game", "version", "source", "digest", "edits"}
                or not isinstance(data["source"], str) or not Path(data["source"]).is_absolute()):
            raise ValueError("Unsupported FFSeraph module project")
        project = cls(data["source"])
        if project.digest != data["digest"]:
            raise ValueError("The source module changed since this project was created")
        project._restore(data["edits"])
        return project

    def save(self, path):
        path = Path(path).absolute()
        _outside(path.resolve(), self.source)
        if path.suffix.lower() != ".ffarchitect" or path.is_symlink():
            raise ValueError("Save the project as an .ffarchitect file")
        if path.exists():
            previous = read_json(path)
            if not isinstance(previous, dict) or previous.get("format") != "ffarchitect" or previous.get("game") != MODULE.key:
                raise ValueError("Choose a new file to avoid replacing another kind of project")
        data = {"format": "ffarchitect", "game": MODULE.key, "version": 1, "source": str(self.source),
                "digest": self.digest, "edits": self.edits}
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            staged = Path(temp) / "project"
            write_json(staged, data)
            os.replace(staged, path)

    def build(self, destination, *, preview=None):
        """Only publish a new, checked copy. A preview may override the first map for this run."""
        destination = Path(destination)
        destination = destination.parent.resolve() / destination.name
        check_destination(destination, self.source)
        if destination.parent.name == "modules" and destination.name != self.manifest["id"]:
            raise ValueError(f"Under modules/ the folder must be named {self.manifest['id']}")
        if snapshot(self.source) != self.digest:
            raise ValueError("The source module changed. Reopen it before building.")
        with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
            staged = Path(temp) / self.manifest["id"]
            self.stage(staged, preview)
            publish_directory(staged, destination)

    def stage(self, staged, preview=None):
        """Materialize edits in a private folder before a build or a new module."""
        shutil.copytree(self.source, staged, symlinks=True, copy_function=shutil.copyfile)
        if snapshot(staged) != self.digest:
            raise ValueError("Source changed during the copy")
        other = copy.copy(self)
        other.source = staged
        other.manifest = read_json(staged / "module.json")
        other.edits = {"imports": {}, "maps": {}, "tables": {}, "begin": other.initial_map}
        other._layouts = {}
        other._restore(self.edits)
        if preview is not None:
            other.begin_on(preview)
        other._write(staged)

    def _write(self, folder):
        manifest = copy.deepcopy(self.manifest)
        if self.edits["begin"] is not None:
            manifest["start"]["map"] = self.edits["begin"]
        if self.edits["imports"]:
            manifest["local"] = True
            (folder / "maps").mkdir(exist_ok=True)
            (folder / "tilesets").mkdir(exist_ok=True)
            for name in self.edits["imports"]:
                data, paths = self._layout(name, verify=True)
                item = self.edits["imports"][name]
                layout = Path(item["path"])
                copied = [layout]
                for src, stem in zip(paths, data["sheets"]):
                    copied.append(folder / "tilesets" / (stem + ".png"))
                    shutil.copyfile(src, copied[-1])
                if fingerprint(copied, [layout.name, *(p.name for p in paths)]) != item["digest"]:
                    raise ValueError(f"The layout or sheets for {name} changed during the copy")
        if manifest != self.manifest:
            write_json(folder / "module.json", manifest)
        # A matched import must read the source walls and start before we replace
        # any original map in the staged folder. Write edited imports only once.
        for name in self.edits["imports"] | self.edits["maps"] | self.edits.get("rooms", {}):
            write_json(folder / "maps" / (name + ".json"), self.map(name))
        for name, changes in self.edits["tables"].items():
            path = folder / manifest["tables"][name]
            table = read_json(path)
            for key, value in changes.items():
                index, column = key.split(":")
                table["rows"][int(index)][column] = value
            write_json(path, table)
        if self.edits.get("routes") or self.edits.get("objects"):
            routes.write(self, folder, manifest)
            write_json(folder / "module.json", manifest)
        pack(folder, manifest, self.maps)
