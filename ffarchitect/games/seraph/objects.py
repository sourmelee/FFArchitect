"""Speakers, item chests and battles in the shared FFSeraph field tables."""
from copy import deepcopy

from . import battles, routes
from .format import checking

SPEAKER = {"map": "ref:maps", "x": "i16", "y": "i16", "figure": "ref:figures",
           "facing": "u8", "solid": "u8", "turns": "u8", "says": "list:ref:talk",
           "moves": "u8", "pace": "u8", "pause": "u16", "area_x": "i16", "area_y": "i16",
           "area_wide": "u16", "area_high": "u16"}
TALK = {"speaker": "text", "text": "text"}
CHEST = {"map": "ref:maps", "x": "i16", "y": "i16", "mark": "u16", "number": "i32",
         "count": "u16", "closed": "u16", "opened": "u16", "solid": "u8"}

# Add these columns to a derived copy only when a new row actually needs them.
OPTIONAL = {
    "people": {"opens_shop": ("i16", -1), "heals": ("u8", 0), "moves": ("u8", 0),
               "pace": ("u8", 12), "pause": ("u16", 95), "area_x": ("i16", 0),
               "area_y": ("i16", 0), "area_wide": ("u16", 0), "area_high": ("u16", 0)},
    "chests": {"gil": ("u32", 0), "stone": ("i32", -1)},
    "fights": {"repeat": ("u8", 0)},
}
REMEDIES = {"": "Battle only", "hp": "Restore HP", "mp": "Restore MP",
            "both": "Restore HP and MP", "revive": "Revive with HP"}


def has_remedies(project, name):
    return (name in ("items", "attacks") and "prism-use" in project.manifest["ruleset"].get("resources", ())
            and {"field", "amount"} <= project.tables[name]["kinds"].keys())


def available(project, table):
    rules = project.manifest["ruleset"]
    if table == "shops" and not set(rules["resources"]).intersection({"ff7-shops", "ff8-shops", "ff9-shops"}):
        return range(0)
    if table == "materia" and "ff7-materia" not in rules["abilities"]:
        return range(0)
    return range(len(project.tables.get(table, {}).get("rows", ())))


def find(project, point):
    return next((item for item in project.edits.get("objects", ()) if tuple(item["at"]) == tuple(point)), None)


def _rows(project, table):
    for i, row in enumerate(project.tables.get(table, {}).get("rows", ())):
        yield {key: project.value(table, i, key) for key in row}


def existing(project, name):
    """Locate existing people and chests without interpreting game-specific records."""
    maps = project.tables.get("maps", {})
    if maps.get("kinds", {}).get("map") != ("text",):
        return
    places = routes._places(project)
    for table, field in (("people", "says"), ("chests", "mark")):
        if field not in project.tables.get(table, {}).get("kinds", {}):
            continue
        for i, row in enumerate(_rows(project, table)):
            index = row.get("map")
            if type(index) is int and 0 <= index < len(places) and places[index] == name and row.get("there", 1):
                yield table, i, row["x"], row["y"]


def inventory(project):
    """The bag uses a shared number space, even with separate equipment tables."""
    for bag in _rows(project, "bag"):
        name = bag["table"]
        if name not in project.tables:
            continue
        for i in range(min(bag["many"], len(project.tables[name]["rows"]))):
            row = project.tables[name]["rows"][i]
            label = next((project.value(name, i, key) for key in ("name", "name_en", "en", "name_ja")
                          if key in row and project.value(name, i, key)), "")
            # Use restrictions (e.g. FFVII's not_allowed bit mask) are
            # distinct from whether the bag can hold a numbered item.
            if label and str(label).strip():
                yield bag["first"] + i, label, bag["most"]


def _append(project, pending, name, columns, fields):
    existing = project.tables.get(name)
    if existing:
        kinds = existing["kinds"]
        required = set(columns) - OPTIONAL.get(name, {}).keys()
        if not kinds.keys() <= fields.keys() or not required <= kinds.keys():
            raise ValueError(f"This edition has a different {name} table. Edit its existing rows in Database.")
        with checking() as check:
            for key in kinds:
                check.value(f"{name}.{key}", fields[key], kinds[key])
    keys = existing["kinds"] if existing else columns
    pending.setdefault(name, []).append({key: fields[key] for key in (*keys, *OPTIONAL.get(name, {}))})


def rows_for(project, items=None):
    """Keep earlier talk references and chest marks stable in a derived copy."""
    if items is None:
        items = project.edits.get("objects", ())
    if not items:
        return []
    _, indexes = routes.map_rows(project)
    pending = {}
    next_line = len(project.tables.get("talk", {}).get("rows", ()))

    def dialogue(speaker, text):
        nonlocal next_line
        if not text.strip():
            return []
        _append(project, pending, "talk", TALK, {"speaker": speaker, "text": text})
        next_line += 1
        return [next_line - 1]

    fight_marks = set(battles.marks(project))
    next_fight = 0
    used = {row["mark"] for row in _rows(project, "chests") if "mark" in row}
    next_mark = 0
    for item in items:
        name, x, y = item["at"]
        if name not in indexes:
            raise ValueError(f"{name} needs a unique row in the Maps table")
        # New neutral rows have no original Pixel script or Dimensions event.
        spot = {"map": indexes[name], "x": x, "y": y, "solid": 1, "there": 1, "level": 0,
                "source_level": 0, "scene": "", "script": 0, "event": 0}
        if item["kind"] == "person":
            radius = item.get("radius", 0)
            left, top = max(0, x-radius), max(0, y-radius)
            w, h = project.map(name)["size"]
            _append(project, pending, "people", SPEAKER, {
                **spot, "figure": item["figure"], "facing": item["facing"], "turns": 1,
                "says": dialogue(item["speaker"], item["text"]), "moves": int(bool(radius)),
                "treads": 0, "pace": 12, "pause": 30 if radius else 95,
                "area_x": left if radius else 0, "area_y": top if radius else 0,
                "area_wide": min(w, x+radius+1)-left if radius else 0,
                "area_high": min(h, y+radius+1)-top if radius else 0, "keeps": [], "over": 0,
                "heals": item.get("heals", 0), "opens_shop": item.get("opens_shop", -1),
                "from": 0, "before": -1, "needs": -1, "without": -1,
                "picture": "", "shop": 0, "way": 0, "layer": 0, "sheet_number": 0, "variant": 0,
                "record": 0, "group": 0, "animation": 0, "start": 0, "blocks": 0, "movement": 0, "inn": 0})
        elif item["kind"] == "battle":
            while next_fight in fight_marks:
                next_fight += 1
            if next_fight > 65535:
                raise ValueError("No unused victory marks remain")
            fields = {"map": indexes[name], "x": x, "y": y, "battle": item["battle"], "mark": next_fight,
                      "repeat": int(item.get("repeat", False)),
                      "needs": item["needs"], "asked": int(item["asked"]), "figure": item["figure"],
                      "facing": item["facing"], "there": 1, "wide": 1, "high": 1,
                      "says": dialogue("", item["before"]), "after": dialogue("", item["after"])}
            required = {key: battles.COLUMNS[key] for key in ("map", "x", "y", "battle", "mark")}
            _append(project, pending, "fights", required if "fights" in project.tables else battles.COLUMNS, fields)
            next_fight += 1
        else:
            while next_mark in used:
                next_mark += 1
            if next_mark > 65535:
                raise ValueError("No unused chest marks remain")
            _append(project, pending, "chests", CHEST, {
                **spot, "mark": next_mark, "number": item["number"], "count": item["count"],
                "closed": item["tile"], "opened": item.get("opened", 0), "gil": item.get("gil", 0),
                "stone": item.get("stone", -1), "battle": -1, "locked": 0})
            next_mark += 1
    schemas = {"people": SPEAKER, "talk": TALK, "chests": CHEST, "fights": battles.COLUMNS}
    return [(key, rows, schemas[key]) for key, rows in pending.items()]


def validate(project, items):
    if not items:
        return
    lands, occupied, seen = {}, set(), set()
    limits = {number: limit for number, _, limit in inventory(project)}
    places = routes._places(project)
    for name in ("chests", "people"):
        for row in _rows(project, name):
            index = row.get("map")
            if type(index) is int and 0 <= index < len(places) and "x" in row and "y" in row:
                occupied.add((places[index], row["x"], row["y"]))
    for link in project.edits.get("routes", ()):
        occupied.update((tuple(link["from"]), tuple(link["to"])))
    for item in items:
        point = item["at"]
        if (not isinstance(point, list) or len(point) != 3 or point[0] not in project.maps
                or any(type(v) is not int for v in point[1:])):
            raise ValueError("Choose a square on a map")
        name, x, y = point
        if name not in lands:
            lands[name] = project.map(name)
        land = lands[name]
        routes._check_square(land, x, y)
        if (x, y) == (land["start"]["x"], land["start"]["y"]):
            raise ValueError("Leave the starting square free")
        if tuple(point) in occupied or tuple(point) in seen or any(
                a <= x < a+w and b <= y < b+h for a, b, w, h, _ in routes.existing(project, name)):
            raise ValueError("Choose a square away from other field markers")
        seen.add(tuple(point))
        if item["kind"] == "person":
            if set(item) - {"radius", "heals", "opens_shop"} != {"kind", "at", "speaker", "text", "figure", "facing"}:
                raise ValueError("Invalid speaker fields")
            shop, heals = item.get("opens_shop", -1), item.get("heals", 0)
            if type(shop) is not int or shop != -1 and shop not in available(project, "shops"):
                raise ValueError("Choose a shop supported by this module")
            if type(heals) is not int or not 0 <= heals <= 7 or (heals and shop != -1):
                raise ValueError("Choose healing or a shop. Opening a shop skips healing.")
            if type(item.get("radius", 0)) is not int or not 0 <= item.get("radius", 0) <= 16:
                raise ValueError("Choose a walking radius from 0 to 16 squares")
            if not isinstance(item["text"], str) or (shop == -1 and not item["text"].strip()):
                raise ValueError("Enter what the person says")
            with checking() as check:
                for key in ("speaker", "text"):
                    check.value(key, item[key], ("text",))
                    item[key].encode("utf-8")
            figures = project.tables.get("figures", {}).get("rows", ())
            if type(item["figure"]) is not int or not 0 <= item["figure"] < len(figures):
                raise ValueError("Choose an existing walking figure")
            if type(item["facing"]) is not int or not 0 <= item["facing"] < 4:
                raise ValueError("Choose a direction")
        elif item["kind"] == "battle":
            battles.validate(project, item)
        elif item["kind"] == "chest":
            if set(item) - {"gil", "stone", "opened"} != {"kind", "at", "number", "count", "tile"}:
                raise ValueError("Invalid chest fields")
            number, count, tile = item["number"], item["count"], item["tile"]
            gil, stone = item.get("gil", 0), item.get("stone", -1)
            if (any(type(v) is not int for v in (number, count, gil, stone))
                    or not 0 <= gil <= 0xffffffff or (stone != -1 and stone not in available(project, "materia"))
                    or sum((number != -1, gil > 0, stone != -1)) != 1):
                raise ValueError("Choose one item, a positive gil amount or one available Materia")
            if not 1 <= count <= (1 if number == -1 else limits.get(number, 0)):
                raise ValueError("Choose an item and a quantity within its stack limit")
            for value, minimum in ((tile, 1), (item.get("opened", 0), 0)):
                if type(value) is not int or not minimum <= value < 256 * len(land["sheets"]):
                    raise ValueError("Pick a visible tile for the chest")
                sheet = project.sheets(name, land)[value >> 8]
                if (value & 255) >= 16 * sheet.height // land["dots"]:
                    raise ValueError("Pick a tile on the current sheet")
        else:
            raise ValueError("Choose a person, chest or battle")
    rows_for(project, items)


def place(project, item):
    if not isinstance(item, dict) or not isinstance(item.get("at"), list):
        raise ValueError("Choose a square on the map")
    previous = find(project, item["at"])
    items = [other for other in project.edits.get("objects", ()) if other is not previous]
    items.append(deepcopy(item))
    validate(project, items)
    project.edits["objects"] = items


def remove(project, point):
    previous = find(project, point)
    if not previous:
        raise ValueError("Select a marker added in this project")
    remaining = [other for other in project.edits["objects"] if other is not previous]
    if remaining:
        project.edits["objects"] = remaining
    else:
        del project.edits["objects"]
