"""Create independent module/1 folders using the normal editor and FFOracle checks."""
from __future__ import annotations

import copy
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from ...core.paths import publish_directory
from .format import checker, checking, read_json, regular, snapshot, write_json, pack, sheet
from .layouts import blank_map, check_map_name
from .project import Project, check_destination


def starter_rules():
    # The field and shared menu work with this scale without requiring a game's
    # tables of combat numbers. The player reports the unimplemented providers.
    return {"name": "original", "party": {"active": 1, "reserve": 0, "parties": 1},
            "turns": "ff1-rounds", "growth": ["ff1-levels"], "abilities": ["ff1-magic"],
            "equipment": "ff1-equipment", "resources": ["items"], "battle": "ff1-battle",
            "monsters": "ff1-ai", "menus": ["items", "status", "config", "save"], "look": "ffseraph"}


def _empty(folder, manifest):
    source = {"game": manifest["id"], "edition": "original"}
    manifest.update(sources=[source], ruleset=starter_rules(), tables={}, start={"party": []})
    for sub in ("maps", "tilesets", "figures", "tables"):
        (folder / sub).mkdir(parents=True)
    schemas = {"maps": {"map": "text", "title": "text"},
               "figures": {"name": "text", "walk": "list:u8", "ticks": "u8"},
               "characters": {"name": "text", "figure": "ref:figures"},
               "items": {"name": "text"}, "bag": {"table": "text", "first": "u16", "many": "u16", "most": "u8"},
               "starting_bag": {"slot": "u16", "number": "u16", "count": "u8"}}
    for name, columns in schemas.items():
        path = f"tables/{name}.json"
        manifest["tables"][name] = path
        write_json(folder / path, {"table": name, "source": {**source, "from": "FFArchitect original module"},
                                   "columns": columns, "rows": []})


def _starter_art(folder):
    """An original tiled courtyard and a small lantern with a moving flame."""
    tiles = Image.new("RGBA", (512, 32))
    draw = ImageDraw.Draw(tiles)
    draw.rectangle((32, 0, 63, 31), fill="#668c78")
    draw.rectangle((33, 1, 62, 30), fill="#8bb68c")
    draw.line((35, 29, 59, 29), fill="#739e78", width=2)
    draw.rectangle((64, 0, 95, 31), fill="#294951")
    draw.rectangle((65, 1, 94, 25), fill="#56818a")
    draw.rectangle((65, 1, 94, 6), fill="#97bac1")
    draw.line((79, 7, 79, 25), fill="#3c646e", width=2)
    tiles.save(folder / "tilesets/court.png")
    figure = Image.new("RGBA", (256, 512))
    draw = ImageDraw.Draw(figure)
    for row in range(3):
        for col in range(3):
            x, y = 25 + 50 * col, 48 + 50 * row
            draw.rectangle((x-9, y-22, x+8, y-3), fill="#24374a")
            draw.rectangle((x-6, y-19, x+5, y-6), fill="#ffb434")
            draw.rectangle((x-4, y-17, x+3, y-8), fill="#fff3b0")
            draw.rectangle((x-11, y-5, x+10, y-2), fill="#16293a")
            dx = (0, -2, 2)[col]
            draw.polygon([(x-6, y-23), (x+dx, y-34), (x+5, y-23)], fill="#fb7046")
            draw.rectangle((x-2, y-25, x+1, y-22), fill="#fff8d8")
            if row:
                left = x-2 if row == 1 else x-6
                draw.rectangle((left, y-19, left+3, y-6), fill="#24374a")
    figure.save(folder / "figures/lantern.png")


def _map(name, stem, size, dots, starter):
    data = blank_map(name, [stem], size, dots)
    if starter:
        w, h = size
        walls = ["#" * w if y in (0, h-1) else "#" + "." * (w-2) + "#" for y in range(h)]
        data["walls"] = walls
        data["layers"][0]["tiles"] = [[2 if c == "#" else 1 for c in row] for row in walls]
    return data


def _unique(folder, stem, ext):
    name = stem
    n = 1
    while (folder / (name + ext)).exists():
        n += 1
        name = f"{stem}-{n}"
    return name


def _copy_image(path, target):
    regular(path)
    with Image.open(path, formats=["PNG"]) as image:
        image.convert("RGBA").save(target)


def _add_map(folder, tables, name, data):
    check_map_name(name)
    path = folder / "maps" / (name + ".json")
    if path.exists() or any(r.get("map") == name for r in tables.get("maps", {}).get("rows", [])):
        raise ValueError(f"Choose a new map name. {name} is already in this module.")
    data["map"] = name
    write_json(path, data)
    # Only add a row when we know the meaning of every column. A map can be
    # walked by name without a row, but game-specific numbers can't be guessed.
    if "maps" in tables:
        table = tables["maps"]
        values = {"map": name, "title": name, "name": name, "song": -1, "battle_song": -1, "won_song": -1}
        if "map" in table["columns"] and set(table["columns"]) <= values.keys():
            table["rows"].append({key: values[key] for key in table["columns"]})


def _add_figure(tables, manifest, row, character):
    figures = tables["figures"]
    if set(row) != set(figures["columns"]):
        raise ValueError("The walking figure needs the current FFOracle sheet format")
    index = len(figures["rows"])
    figures["rows"].append(row)
    start = manifest.setdefault("start", {"party": []})
    people = tables["characters"]
    if not people["rows"] and set(people["columns"]) == {"name", "figure"}:
        people["rows"].append({"name": character or "Walker", "figure": index})
        start["party"] = [0]
    elif start["party"] and "figure" in people["columns"]:
        people["rows"][start["party"][0]]["figure"] = index
    else:
        raise ValueError("This module needs a first character with a walking figure")


def _copy_look(folder, manifest, tables, donor):
    """Keep the donor's provider, window pictures and menu sounds together."""
    provider = donor.manifest["ruleset"]["look"]
    spec = checker().providers()["slots"]["look"]["providers"][provider]
    if spec.get("scale", "any") != "any" or "look" not in donor.tables:
        raise ValueError("Choose a donor with its own compatible menu style")
    manifest["ruleset"]["look"] = provider
    assets = (("look", "icons", ".png", ("frame", "hand", "fill")),
              ("menu_sounds", "sounds", ".wav", ("sound",)))
    for table, directory, ext, fields in assets:
        if table not in donor.tables:
            if table in tables:
                raise ValueError("The donor has no matching menu sound table")
            continue
        data = read_json(donor.source / donor.manifest["tables"][table])
        target = folder / directory
        target.mkdir(exist_ok=True)
        names = {}
        for row in data["rows"]:
            for key in fields:
                stem = row.get(key)
                if not stem:
                    continue
                if stem not in names:
                    name = _unique(target, "menu-" + str(len(names)+1), ext)
                    shutil.copyfile(donor.source / directory / (stem + ext), target / (name + ext))
                    names[stem] = name
                row[key] = names[stem]
        if table not in tables:
            file = f"tables/{table}.json"
            if (folder / file).exists():
                raise ValueError(f"{file} already exists outside the module's table list")
            manifest["tables"][table] = file
        tables[table] = data


def create(parent, identity, title, *, base=None, starter=False, donor=None, map_name=None,
           donor_map=None, donor_figure=None, tileset=None, figure=None, size=(16, 12), dots=32,
           character="Walker", begin=False, rules=None, donor_look=False):
    """Create a fresh, checked folder. A donor contributes selected pictures and geometry only."""
    check = checker()
    if not check.ID.fullmatch(identity) or len(identity) > 57 or identity == "ffd":
        raise ValueError("Choose a new ID of 2 to 57 lowercase letters, digits or hyphens")
    if not title.strip():
        raise ValueError("Give your module a title")
    if (starter and (base or donor_map or tileset or figure or donor_figure is not None or donor_look)
            or (donor_map and tileset) or (donor_figure is not None and figure)):
        raise ValueError("Choose one source for each part of the module")
    parent = Path(parent).resolve(strict=True)
    target = parent / identity
    check_destination(target, base.source if base else None)
    if base and identity == base.manifest["id"]:
        raise ValueError("Choose a new ID so the two games have separate saves")
    using_donor = bool(donor_map or donor_figure is not None or donor_look)
    if using_donor:
        if donor is None:
            raise ValueError("Choose a module to copy from")
        check_destination(target, donor.source)
        if donor.manifest["id"] == identity:
            raise ValueError("Choose a different ID from the donor module")
        if snapshot(donor.source) != donor.digest:
            raise ValueError("The donor changed. Select it again.")
    with tempfile.TemporaryDirectory(dir=parent) as temp, checking():
        folder = Path(temp) / identity
        if base:
            base.stage(folder)
            manifest = read_json(folder / "module.json")
        else:
            manifest = {"format": "module/1", "version": "1", "saves": 1, "author": "", "local": False}
            manifest["id"] = identity
            _empty(folder, manifest)
        manifest.update(id=identity, title=title.strip())
        if rules is not None:
            manifest["ruleset"] = copy.deepcopy(rules)
        if using_donor:
            manifest["local"] = True
            for source in donor.manifest["sources"]:
                if source not in manifest["sources"]:
                    manifest["sources"].append(source)
        tables = {name: read_json(folder / file) for name, file in manifest["tables"].items()}
        if donor_look:
            _copy_look(folder, manifest, tables, donor)
        for name in ("maps", "tilesets", "figures"):
            (folder / name).mkdir(exist_ok=True)
        if starter:
            _starter_art(folder)
            map_name = "court"
            data = _map(map_name, "court", (16, 12), 32, True)
            _add_figure(tables, manifest, {"name": "lantern", "walk": [1, 0, 2, 0], "ticks": 5}, "Lantern")
            tables["items"]["rows"].append({"name": "Glass bead"})
            tables["bag"]["rows"].append({"table": "items", "first": 0, "many": 1, "most": 99})
            tables["starting_bag"]["rows"].append({"slot": 0, "number": 0, "count": 1})
        elif donor_map:
            data = donor.map(donor_map)
            donor.sheets(donor_map, data)
            names = []
            for index, stem in enumerate(data["sheets"]):
                new = _unique(folder / "tilesets", f"import-{index+1}", ".png")
                shutil.copyfile(donor.source / "tilesets" / (stem + ".png"), folder / "tilesets" / (new + ".png"))
                names.append(new)
            data["sheets"] = names
            map_name = map_name or donor_map
        elif tileset:
            if dots not in (16, 32):
                raise ValueError("Choose 16 or 32 pixels per tile")
            stem = _unique(folder / "tilesets", "original", ".png")
            _copy_image(Path(tileset), folder / "tilesets" / (stem + ".png"))
            sheet(folder / "tilesets" / (stem + ".png"), dots)
            map_name = map_name or "room"
            data = _map(map_name, stem, size, dots, False)
        elif map_name:
            raise ValueError("Choose a map or a tileset")
        if map_name:
            _add_map(folder, tables, map_name, data)
        if donor_figure is not None or figure:
            name = _unique(folder / "figures", "walker", ".png")
            path = folder / "figures" / (name + ".png")
            if donor_figure is not None:
                rows = donor.tables["figures"]["rows"]
                if type(donor_figure) is not int or not 0 <= donor_figure < len(rows):
                    raise ValueError("Choose a walking figure from the donor")
                row = dict(rows[donor_figure])
                shutil.copyfile(donor.source / "figures" / (row["name"] + ".png"), path)
                row["name"] = name
            else:
                _copy_image(Path(figure), path)
                row = {"name": name, "walk": [1, 0, 2, 0], "ticks": 4}
            _add_figure(tables, manifest, row, character)
        if map_name and (begin or not manifest.get("start", {}).get("map")):
            if manifest.get("start", {}).get("party"):
                manifest["start"]["map"] = map_name
            elif begin:
                raise ValueError("Choose a walking figure to begin on this map")
        if not manifest.get("start", {}).get("map") and manifest.get("start", {}).get("party"):
            first = min((folder / "maps").glob("*.json"), default=None)
            if first:
                manifest["start"]["map"] = first.stem
        if using_donor and snapshot(donor.source) != donor.digest:
            raise ValueError("The donor changed during the copy")
        for name, table in tables.items():
            write_json(folder / manifest["tables"][name], table)
        write_json(folder / "module.json", manifest)
        pack(folder, manifest, sorted(path.stem for path in (folder / "maps").glob("*.json")))
        project = Project(folder)
        publish_directory(folder, target)
        project.source = target
        return project
