"""One-square exits, stored by map name and resolved to table rows at build time."""
from collections import Counter

from .format import checking, read_json, write_json

MAP_COLUMNS = {"map": "text", "title": "text"}
EXIT_COLUMNS = {"map": "ref:maps", "x": "i16", "y": "i16", "wide": "u16", "high": "u16",
                "to_map": "i16", "to_x": "i16", "to_y": "i16", "way": "u8", "remembers": "u8",
                "facing_to": "u8"}
DEFAULTS = {"wide": 1, "high": 1, "way": 0, "remembers": 0, "facing_to": 4, "there": 1, "asked": 0}


def _ends(route):
    yield route["from"], route["to"]
    if route["both"]:
        yield route["to"], route["from"]


def find(project, origin):
    for route in project.edits.get("routes", ()):
        for start, end in _ends(route):
            if tuple(start) == tuple(origin):
                return route, end
    return None, None


def _places(project):
    table = project.tables.get("maps")
    if not table:
        return list(project.maps)
    if table["kinds"].get("map") != ("text",):
        raise ValueError("This module needs a map-name column to connect places")
    return [project.value("maps", i, "map") for i in range(len(table["rows"]))]


def existing(project, name, *, indexed=False):
    """Regions can extend beyond the map boundary. Preserve their original extent."""
    table = project.tables.get("exits")
    if not table or "way" not in table["kinds"] or "maps" not in project.tables:
        return
    places = _places(project)
    for i, row in enumerate(table["rows"]):
        def field(key, default=0):
            return project.value("exits", i, key) if key in row else default
        index = field("map")
        if type(index) is not int or not 0 <= index < len(places) or places[index] != name:
            continue
        target = field("to_map", -1)
        destination = places[target] if type(target) is int and 0 <= target < len(places) else ""
        if field("way") == 1:
            destination = "Return"
        region = (field("x"), field("y"), field("wide", 1), field("high", 1), destination or "Outside this module")
        yield (i, region) if indexed else region


def map_rows(project):
    """Retain the source row order, including empty rows used by game tables."""
    names = _places(project)
    counts = Counter(names)
    indexes = {name: index for index, name in enumerate(names)}
    maps = project.tables.get("maps")
    extra = []
    if maps:
        columns = maps["kinds"]
        for name in project.maps:
            if name in indexes:
                continue
            values = {"map": name, "name": name, "title": name, "song": -1,
                      "battle_song": -1, "won_song": -1, "lost_song": -1}
            if not set(columns) <= values.keys():
                continue
            indexes[name] = len(names) + len(extra)
            extra.append({key: values[key] for key in columns})
    else:
        extra = [{"map": name, "title": name} for name in names]
    return extra, {name: index for name, index in indexes.items() if counts[name] <= 1}


def _layout(project, links):
    extra, indexes = map_rows(project)
    if not links:
        return extra, []
    exits = project.tables.get("exits")
    columns = exits["kinds"] if exits else EXIT_COLUMNS
    required = {"map", "x", "y", "to_map", "to_x", "to_y", "way"}
    defaults = DEFAULTS.copy()
    # Keep FFOracle's source-only fields neutral for a new direct step exit.
    # A Pixel drawing layer may already have been renamed by a previous build.
    identity = project.manifest["id"]
    if identity == "ffd":
        defaults.update(event=0, layer=0, start=6, to_layer=0, sound=0, dark=0,
                        scene=0, level=0, to_level=0)
    elif identity.endswith("-pixel"):
        defaults.update(scene="", level=0, source_level=0, script=0, to_point=0)
    if (identity == "ffd" or identity.endswith("-pixel")) and "number" in project.tables.get("maps", {}).get("kinds", {}):
        defaults["to_number"] = 0
    if not required <= columns.keys() or not columns.keys() <= required | defaults.keys():
        raise ValueError("This edition has additional exit fields. Use its Database to edit existing exits.")
    rows = []
    for route in links:
        for origin, target in _ends(route):
            name, x, y = origin
            other, tx, ty = target
            for key in (name, other):
                if key not in indexes:
                    raise ValueError(f"{key} needs a unique row in the Maps table to connect it")
            values = {**defaults, "map": indexes[name], "x": x, "y": y,
                      "to_map": indexes[other], "to_x": tx, "to_y": ty}
            if "to_number" in columns:
                values["to_number"] = project.value("maps", indexes[other], "number")
            rows.append({key: values[key] for key in columns})
    return extra, rows


def _check_square(data, x, y):
    w, h = data["size"]
    if not (0 <= x < w and 0 <= y < h):
        raise ValueError(f"Choose a square inside {data['map']}")
    if data["walls"][y][x] in ("#", "0"):
        raise ValueError(f"Open the square at ({x}, {y}) on {data['map']} before connecting it")


def check_walls(project, name, data):
    for route in project.edits.get("routes", ()):
        for key in ("from", "to"):
            place, x, y = route[key]
            if name == place:
                _check_square(data, x, y)
    for item in project.edits.get("objects", ()):
        place, x, y = item["at"]
        if name == place:
            _check_square(data, x, y)
            if (x, y) == (data["start"]["x"], data["start"]["y"]):
                raise ValueError("Choose a starting square away from field markers")


def validate(project, links=None):
    if links is None:
        links = project.edits.get("routes", [])
    if not links:
        return
    lands, occupied, starts = {}, {}, set()
    for route in links:
        for key in ("from", "to"):
            name, x, y = route[key]
            if name not in lands:
                lands[name] = project.map(name)
            _check_square(lands[name], x, y)
            if any(item["at"] == route[key] for item in project.edits.get("objects", ())):
                raise ValueError("Choose an exit away from other field markers")
        for origin, _ in _ends(route):
            name, x, y = origin
            if name not in occupied:
                occupied[name] = list(existing(project, name))
            if tuple(origin) in starts or any(a <= x < a + w and b <= y < b + h
                                                for a, b, w, h, _ in occupied[name]):
                raise ValueError(f"An exit already covers ({x}, {y}) on {name}")
            starts.add(tuple(origin))
    with checking() as check:
        extra, rows = _layout(project, links)
        if "exits" in project.tables:
            for row in rows:
                for key, value in row.items():
                    check.value(f"Exit {key}", value, project.tables["exits"]["kinds"][key])
        if "maps" in project.tables:
            for row in extra:
                for key, value in row.items():
                    check.value(f"Map {key}", value, project.tables["maps"]["kinds"][key])


def connect(project, origin, destination, both):
    for point in (origin, destination):
        if (not isinstance(point, (list, tuple)) or len(point) != 3 or point[0] not in project.maps
                or type(point[1]) is not int or type(point[2]) is not int):
            raise ValueError("Choose a map and whole-number coordinates for each end")
    if type(both) is not bool or origin[0] == destination[0]:
        raise ValueError("Choose two different maps")
    previous, _ = find(project, origin)
    links = [r for r in project.edits.get("routes", []) if r is not previous]
    links.append({"from": list(origin), "to": list(destination), "both": both})
    validate(project, links)
    project.edits["routes"] = links


def disconnect(project, origin):
    route, _ = find(project, origin)
    if route is None:
        raise ValueError("Select an exit created in this project")
    remaining = [r for r in project.edits["routes"] if r is not route]
    if remaining:
        project.edits["routes"] = remaining
    else:
        del project.edits["routes"]


def write(project, folder, manifest):
    """Extend written tables only on the staged copy. The normal packer verifies both."""
    from .objects import OPTIONAL, rows_for
    places, rows = _layout(project, project.edits.get("routes", []))
    tables = [("maps", places, MAP_COLUMNS), ("exits", rows, EXIT_COLUMNS)]
    if project.edits.get("objects"):
        tables.extend(rows_for(project))
    for name, additions, columns in tables:
        if not additions:
            continue
        if name in manifest["tables"]:
            path = folder / manifest["tables"][name]
            table = read_json(path)
        else:
            filename = f"tables/{name}.json"
            path = folder / filename
            if path.exists():
                raise ValueError(f"Unlisted {filename} already exists")
            path.parent.mkdir(exist_ok=True)
            manifest["tables"][name] = filename
            table = {"table": name, "columns": columns, "rows": [],
                     "source": {**manifest["sources"][0], "from": "FFArchitect map authoring"}}
        for key, (kind, default) in OPTIONAL.get(name, {}).items():
            if key in table["columns"]:
                continue
            if any(row[key] != default for row in additions):
                table["columns"] = {**table["columns"], key: kind}
                for row in table["rows"]:
                    row[key] = default
            else:
                for row in additions:
                    del row[key]
        table["rows"].extend(additions)
        write_json(path, table)
