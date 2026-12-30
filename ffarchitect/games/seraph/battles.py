"""Named encounters and their one-square field triggers."""
from collections import Counter

from . import routes

COLUMNS = {"map": "ref:maps", "x": "i16", "y": "i16", "battle": "ref:battles", "mark": "u16",
           "needs": "i32", "asked": "u8", "figure": "ref:figures", "facing": "u8", "there": "u8",
           "says": "list:ref:talk", "after": "list:ref:talk"}


def choices(project):
    """Use battle row IDs, even when two formations contain the same monsters."""
    table = project.tables.get("battles", {})
    monsters = project.tables.get("monsters", {})
    names = [project.value("monsters", i, "name") for i in range(len(monsters.get("rows", ())))] \
        if "name" in monsters.get("kinds", {}) else []
    result = {}
    for i, row in enumerate(table.get("rows", ())):
        # IX lists possible kinds across groups. VII gives the actual formation.
        column = "monsters" if "monsters" in row else "kinds" if "kinds" in row else None
        members = project.value("battles", i, column) if column else []
        if column and (not members or any(type(n) is not int or n < 0 or n >= len(names)
                                           for n in members)):
            continue
        roster = Counter(names[n].strip() or f"Monster {n}" for n in members)
        label = ", ".join(f"{name} × {count}" if count > 1 else name for name, count in roster.items())
        if column == "kinds":
            label = "Possible opponents · " + label
        if not label and "name" in row:
            label = project.value("battles", i, "name")
        result[i] = f"{i}  ·  {label}" if label else f"Battle {i}"
    return result


def existing(project, name):
    table = project.tables.get("fights", {})
    if "mark" not in table.get("kinds", {}):
        return
    places = routes._places(project)
    for i, row in enumerate(table["rows"]):
        def field(key, default=0):
            return project.value("fights", i, key) if key in row else default
        index = field("map")
        if type(index) is int and 0 <= index < len(places) and places[index] == name and field("there", 1):
            yield i, field("x"), field("y"), field("wide", 1), field("high", 1), field("battle")


def marks(project):
    table = project.tables.get("fights", {})
    if "mark" not in table.get("kinds", {}):
        return {}
    result = {}
    for i, row in enumerate(table["rows"]):
        mark = project.value("fights", i, "mark")
        result[mark] = project.value("fights", i, "battle")
    return result


def validate(project, item):
    if set(item) - {"repeat"} != {"kind", "at", "battle", "asked", "figure", "facing", "needs", "before", "after"}:
        raise ValueError("Invalid battle fields")
    if type(item["battle"]) is not int or item["battle"] not in choices(project):
        raise ValueError("Choose a battle with a valid formation in this module")
    if type(item["asked"]) is not bool:
        raise ValueError("Choose how this battle starts")
    if type(item.get("repeat", False)) is not bool or item.get("repeat") and not item["asked"]:
        raise ValueError("Rematches require a battle started with Enter")
    if type(item["needs"]) is not int or (item["needs"] != -1 and item["needs"] not in marks(project)):
        raise ValueError("Choose an existing victory or allow the battle immediately")
    if item["figure"] is not None:
        figures = project.tables.get("figures", {}).get("rows", ())
        if type(item["figure"]) is not int or not 0 <= item["figure"] < len(figures) or not item["asked"]:
            raise ValueError("A visible opponent needs a figure and an interaction trigger")
    if type(item["facing"]) is not int or item["facing"] not in range(4):
        raise ValueError("Choose a facing")
    for key in ("before", "after"):
        if not isinstance(item[key], str) or "\0" in item[key]:
            raise ValueError("Enter dialogue as text")
        item[key].encode("utf-8")
    fields = project.tables.get("fights", {}).get("kinds", COLUMNS)
    for key, column in (("before", "says"), ("after", "after")):
        if item[key] and column not in fields:
            raise ValueError(f"This edition's fights table has no {column} field")
    if item["figure"] is not None and "figure" not in fields:
        raise ValueError("This edition has no battle figures")
    if (item["asked"] and "asked" not in fields) or (item["needs"] != -1 and "needs" not in fields):
        raise ValueError("This edition does not support the chosen trigger")
    name, x, y = item["at"]
    if any(left <= x < left+w and top <= y < top+h for _, left, top, w, h, _ in existing(project, name)):
        raise ValueError("An existing battle covers this square")
