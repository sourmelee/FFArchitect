"""Build local training presets from the owner's installed module/1 folders."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from ...core.paths import publish_directory
from .format import pack, read_json, regular, write_json

COURT = "prism-courtyard"
SLATE = "prism-slate"
MIXED = (COURT, SLATE)
BUILTIN = ("FFD", "Classic (Advance)", "Pixel Remaster style")
STYLES = ("Sunstone", "Final Fantasy VII", "Final Fantasy VIII", "Final Fantasy IX", "Final Fantasy IX, blue", *BUILTIN)
ROOMS = ("court", "forge", "garden")
LIMITS = {"maps": 3, "characters": 3, "monsters": 3, "items": 8}
EFFECTS = {"Restore HP": 0, "Restore MP": 3, "Revive": 7, "Clear poison": 8, "Full recovery": 5}
OPTIONAL = {
    "ff7-use": "Use items", "ff8-use": "Use items", "ff9-use": "Use items", "ffd-use": "Use items",
    "ff8-refine": "Refine", "ff8-remodel": "Remodel", "ff8-junction": "Junctions",
    "ffd-abilities": "Abilities and magic", "ffd-magic": "Magic", "ffd-parties": "Multiple parties",
}
DEFAULTS = dict(engine=COURT, style=STYLES[0], imports=[], hidden=[], disabled=[], jobs=True, abilities=True,
                junction=True, materia=True, limit=True, trainers=True, repeat=True, supplies=True,
                encounters=False, shops=True, cheats=True, party=True, rewards=1, start="court")
FIELD = set("maps figures people talk chests exits songs menu_sounds look backdrops monster_pictures "
            "events arrivals scenes vehicles triggers world_squares world_regions world_tiles outfits "
            "map_battles world_zones".split())


def child(folder, name, suffix="", directory=False):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError(f"Invalid local asset name {name!r}")
    path = folder / (name + suffix)
    regular(path, directory=directory)
    return path


def tables(folder, name):
    return read_json(child(child(folder, "tables", directory=True), name, ".json"))


def manifest(folder):
    return read_json(child(folder, "module", ".json"))


def library(root):
    modules = root / "modules"
    result = {}
    regular(modules, directory=True)
    for folder in sorted(modules.iterdir()):
        if not (folder / "module.json").is_file():
            continue
        data = manifest(child(modules, folder.name, directory=True))
        if data.get("format") == "module/1" and data["id"] == folder.name:
            result[folder.name] = data
    return result


def presets(root):
    path = root / "Prism Studio" / "presets.json"
    if not path.exists():
        return {}
    regular(path)
    saved = read_json(path)
    if not isinstance(saved, dict):
        raise ValueError("Invalid preset file")
    for options in saved.values():
        if isinstance(options, dict):
            options.setdefault("disabled", [])
    return saved


def save_preset(root, name, settings):
    if not name.strip():
        raise ValueError("Give this preset a name")
    validate(settings, library(root))
    folder = root / "Prism Studio"
    folder.mkdir(exist_ok=True)
    regular(folder, directory=True)
    saved = presets(root)
    saved[name.strip()] = settings
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "presets.json"
        write_json(path, saved)
        path.replace(folder / path.name)


def display(row, index):
    name = row.get("name_en") or row.get("title") or row.get("name")
    if not name and row.get("picture"):
        name = row["picture"].removesuffix(".png").replace("-", " ").title()
    return str(name or row.get("mes_id_name") or row.get("map") or f"Row {index}").strip()


def catalogue(folder, kind):
    """Stable IDs are table row numbers, never indices into a filtered list."""
    if kind not in LIMITS:
        raise ValueError("Unknown content kind")
    available = manifest(folder)["tables"]
    key = "monster" if kind == "monsters" and kind not in available else kind
    if key not in available:
        return {}
    rows = tables(folder, key)["rows"]
    result = {}
    for i, row in enumerate(rows):
        if kind == "maps":
            if not row.get("map") or not (folder / "maps" / (row["map"] + ".json")).is_file():
                continue
        elif kind == "characters" and row.get("figure") is None:
            continue
        elif kind == "items" and not (row.get("name_en") or row.get("name", "").strip()):
            continue
        elif kind == "monsters" and not (row.get("hp") or row.get("max_hp")):
            continue
        result[i] = row
    return result


def validate(settings, books):
    if not isinstance(settings, dict) or set(settings) != set(DEFAULTS):
        raise ValueError("This preset needs a different module library or studio version")
    for key, default in DEFAULTS.items():
        if type(settings[key]) is not type(default):
            raise ValueError(f"Invalid setting: {key}")
    engine = settings["engine"]
    if engine not in books or (engine not in MIXED and not engine.startswith("ff")):
        raise ValueError("This preset needs an installed edition or mixed training")
    if settings["style"] not in STYLES or settings["start"] not in ROOMS or settings["rewards"] not in (1, 2, 5):
        raise ValueError("Choose a listed style, starting room and reward rate")
    rules = books[settings["engine"]]["ruleset"]
    menus = rules["menus"]
    for provider in settings["disabled"]:
        if (not isinstance(provider, str) or provider not in OPTIONAL
                or provider not in rules.get("resources", []) + rules.get("abilities", [])):
            raise ValueError("This option does not fit the active rules")
    if any(key not in menus or key in ("config", "save") for key in settings["hidden"]):
        raise ValueError("This menu selection does not fit the active rules")
    counts = dict.fromkeys(LIMITS, 0)
    for entry in settings["imports"]:
        if not isinstance(entry, dict) or set(entry) != {"source", "kind", "row", "effect"}:
            raise ValueError("Invalid import")
        kind = entry["kind"]
        if not all(isinstance(entry[k], str) for k in ("kind", "source", "effect")):
            raise ValueError("Invalid import")
        if kind not in counts or entry["source"] not in books or type(entry["row"]) is not int or entry["row"] < 0:
            raise ValueError("Invalid import source or row")
        if kind == "items" and entry["effect"] not in EFFECTS:
            raise ValueError("Choose a training effect for the item")
        if kind != "maps" and settings["engine"] not in MIXED:
            raise ValueError("Use the mixed rules for party, opponent and item imports")
        counts[kind] += 1
        if counts[kind] > LIMITS[kind]:
            raise ValueError(f"Choose at most {LIMITS[kind]} {kind} per preset")
    if counts["monsters"] and not settings["trainers"]:
        raise ValueError("Enable trainers to fight imported enemies")


def room_link(a, x, y, b, u, v, asked):
    return dict(map=a, x=x, y=y, wide=1, high=1, to_map=b, to_x=u, to_y=v, way=0,
                remembers=0, facing_to=1, asked=asked)


def import_map(folder, out, data, row, number, slate=False):
    """A visit has no donor events. Enter on the arrival tile always takes the party back."""
    stem = f"visit-{number}"
    layout = read_json(child(child(folder, "maps", directory=True), row["map"], ".json"))
    for i, old in enumerate(layout["sheets"]):
        new = f"{stem}-{i}"
        shutil.copyfile(child(child(folder, "tilesets", directory=True), old, ".png"),
                        out / "tilesets" / (new + ".png"))
        layout["sheets"][i] = new
    layout["map"] = stem
    far = layout.get("behind", {})
    if far.get("picture"):
        old = far["picture"]
        shutil.copyfile(child(child(folder, "backdrops", directory=True), old, ".png"),
                        out / "backdrops" / (stem + ".png"))
        far["picture"] = stem
    # Some early exports have missing tile indices. A transparent cell is safer
    # than carrying an out-of-range index into an unrelated module.
    from PIL import Image
    limits = []
    for sheet in layout["sheets"]:
        with Image.open(out / "tilesets" / (sheet + ".png")) as im:
            limits.append(16 * (im.height // layout["dots"]))
    for layer in layout["layers"]:
        for line in layer["tiles"]:
            for x, word in enumerate(line):
                if word < 0 or word // 256 >= len(limits) or word % 256 >= limits[word // 256]:
                    line[x] = 0
    write_json(out / "maps" / (stem + ".json"), layout)
    dest = len(data["maps"]["rows"])
    data["maps"]["rows"].append(dict(data["maps"]["rows"][0], map=stem, title=display(row, number)))
    land = layout["start"]
    field = read_json(out / "maps/court.json")
    x, y = ((5, 6, 9)[number] if slate else 6 + 3 * number), 4
    field["layers"][1]["tiles"][y][x] = 259 if slate else 263
    write_json(out / "maps/court.json", field)
    # The healer stands immediately below the middle portal.
    data["exits"]["rows"].extend([room_link(0, x, y, dest, land["x"], land["y"], 0),
                                   room_link(dest, land["x"], land["y"], 0, x, y + 2, 1)])


def bounded(row, keys, fallback, low, high):
    for key in keys:
        v = row.get(key)
        if type(v) is int:
            return min(high, max(low, v))
    return fallback


def import_row(folder, out, data, entry, number, slate=False):
    kind, index = entry["kind"], entry["row"]
    row = catalogue(folder, kind).get(index)
    if row is None:
        raise ValueError(f"{folder.name} no longer contains {kind} row {index}")
    name = display(row, index)
    if kind == "maps":
        import_map(folder, out, data, row, number, slate)
        return
    if kind == "characters":
        fig = tables(folder, "figures")["rows"][row["figure"]]
        new = f"guest-{number}"
        shutil.copyfile(child(child(folder, "figures", directory=True), fig["name"], ".png"),
                        out / "figures" / (new + ".png"))
        figures = data["figures"]["rows"]
        data["characters"]["rows"][number].update(name=name, figure=len(figures))
        figures.append({**{k: fig[k] for k in ("walk", "ticks")}, "name": new})
        initial = data["starting_characters"]["rows"][number]
        for key in ("strength", "magic", "vitality", "spirit", "dexterity", "luck"):
            initial[key] = bounded(row, (key,), initial[key], 1, 80)
        for key, low, high in (("hp", 100, 1500), ("mp", 10, 300)):
            initial[key] = initial[key + "_own"] = bounded(row, (key,), initial[key + "_own"], low, high)
    elif kind == "monsters":
        slot = number if slate else (16, 18, 17)[number]
        target = data["monsters"]["rows"][slot]
        target.update(name=name, hp=bounded(row, ("hp", "max_hp"), target["hp"], 1, 5000),
                      strength=bounded(row, ("strength", "power", "attack"), target["strength"], 3, 60),
                      defence=bounded(row, ("defence", "defense"), target["defence"], 0, 100),
                      level=bounded(row, ("level", "lv"), target["level"], 1, 60))
        image = row.get("picture")
        if not image and "monster_pictures" in manifest(folder)["tables"]:
            image = next((p["picture"] for p in tables(folder, "monster_pictures")["rows"]
                          if p["monster"] == index), None)
        if image:
            filename = f"opponent-{number}"
            shutil.copyfile(child(child(folder, "monsters", directory=True), image.removesuffix(".png"), ".png"),
                            out / "monsters" / (filename + ".png"))
            for pic in data["monster_pictures"]["rows"]:
                if pic["monster"] == slot:
                    pic["picture"] = filename
        text = data["fights"]["rows"][number]["says"][0]
        data["talk"]["rows"][text]["text"] = f"Guest trial! Face {name}."
    else:
        items = data["items"]["rows"]
        if slate:
            # The original Slatewatch bag reserves eight numbers before weapons.
            free = len(items)
            kinds = {r["table"]: r for r in data["bag"]["rows"]}
            if free != kinds["items"]["many"] or free >= kinds["weapons"]["first"]:
                raise ValueError("No free guest item numbers remain")
            kinds["items"]["many"] += 1
            items.append({})
        else:
            free = next(i for i in range(len(items) - 1, 0, -1) if not items[i]["name"])
        effect = entry["effect"]
        templates = {"Restore HP": 1, "Restore MP": 0, "Revive": 6, "Clear poison": 9, "Full recovery": 8}
        target = dict(items[(templates if slate else EFFECTS)[effect]], name=name)
        if effect in ("Restore HP", "Restore MP"):
            target["power"] = bounded(row, ("power",), target["power"], 1, 50)
            target["help"] = f"{effect} | {target['power'] * 20} points"
            if slate:
                target["amount"] = target["power"] * 20
        items[free] = target
        bag = data["starting_bag"]["rows"]
        bag.append(dict(slot=max((r["slot"] for r in bag), default=-1) + 1, number=free, count=5))


def native(folder, data, module):
    """Keep combat contracts together. Only field tables and the appearance come from the court."""
    donor = manifest(folder)
    module["ruleset"] = donor["ruleset"]
    module["start"]["party"] = donor["start"]["party"]
    module["sources"].extend(donor["sources"])
    keep = FIELD | {"fights", "encounters"}
    for name in list(data):
        if name not in keep:
            del data[name]
    for name in donor["tables"]:
        if name not in keep:
            data[name] = tables(folder, name)
    for i, hero in enumerate(data["characters"]["rows"]):
        hero["figure"] = i % 3
    for shop in data.get("shops", {}).get("rows", []):
        if "maps" in shop:
            shop["maps"] = []
    if "jobs" in data and "figure" in data["jobs"]["columns"]:
        for i, job in enumerate(data["jobs"]["rows"]):
            job["figure"] = i % 3
    if folder.name != "ff7":
        data.pop("encounters")
        data["chests"]["rows"] = []
    if folder.name == "ff9":
        data["encounters"] = tables(folder, "encounters")
        data["encounters"]["rows"] = []
        for i, fight in enumerate(data["fights"]["rows"]):
            fight["battle"] = 6
            data["talk"]["rows"][fight["says"][0]]["text"] = "Practice a IX battle. Try different equipment."
        encounter = data["battles"]["rows"][6]
        data["monster_pictures"]["rows"] = [dict(monster=k, picture="brasswing") for k in encounter["kinds"]]
        data["backdrops"]["rows"] = [dict(ground=encounter["ground"], picture="garden")]
    elif folder.name != "ff7":
        for key in ("fights", "monster_pictures", "backdrops"):
            data.pop(key)
    else:
        for i, fight in enumerate(data["fights"]["rows"]):
            data["talk"]["rows"][fight["says"][0]]["text"] = "Practice a VII battle."


def configure(folder, out, data, module, settings):
    rules = module["ruleset"]
    rules["look"] = "ff9-look"
    module["start"]["map"] = settings["start"]
    talk = data["talk"]["rows"]
    slate = settings["engine"] == SLATE
    mixed = settings["engine"] in MIXED
    if not slate and (not mixed or not settings["abilities"]):
        talk[6]["text"] = "Open the menu to check the party before you set out."
    if not slate and (not mixed or not settings["junction"]):
        talk[7]["text"] = "Moonwell restores the party. Take a moment to rest."
        talk[8]["text"] = "The glowing circle will take you back to the court."
    if "fights" not in data or not settings["trainers"]:
        if not slate:
            talk[4]["text"] = "The trainers are resting. Explore at your own pace."
    elif not settings["repeat"]:
        if not slate:
            talk[4]["text"] = "Each trainer will spar with you once."
        for fight in data["fights"]["rows"]:
            for line in fight["after"]:
                talk[line]["text"] = "Well struck!"
    if mixed:
        for i in ((6, 8) if slate else (9, 11)):
            talk[i]["text"] = re.sub(r"(\d+) AP", lambda m: f"{int(m[1]) * settings['rewards']} AP", talk[i]["text"])
    looks = data["look"]["rows"]
    looks.sort(key=lambda r: r["name"] != settings["style"])
    if not settings["supplies"]:
        data["chests"]["rows"] = []
    hidden = set(settings["hidden"])
    module["cheats"] = {k: settings[k if k == "party" else "cheats"] for k in ("party", "everything")}
    if not any(module["cheats"].values()):
        hidden.add("cheats")
    disabled = set(settings["disabled"])
    if "ffd-abilities" in disabled:
        disabled.add("ffd-magic")
        hidden.add("abilities")
    if "ffd-magic" in disabled:
        hidden.add("magic")
    if "ff8-junction" in disabled:
        hidden.add("junction")
    if "ff8-refine" in disabled:
        hidden.add("ability")
    if not settings["shops"]:
        disabled.update(("ff7-shops", "ff8-shops", "ff9-shops"))
        if slate:
            for person in data["people"]["rows"]:
                person["opens_shop"] = -1
    for key in ("resources", "abilities"):
        rules[key] = [p for p in rules[key] if p not in disabled]
    if not settings["limit"]:
        rules.pop("limits", None)
        hidden.add("limit")
    if not settings["materia"] and "ff7-materia" in rules["abilities"]:
        # Training and equipment share the socket provider even with no stones.
        hidden.update(["materia", "magic"])
        for c in data["starting_characters"]["rows"]:
            for key in ("weapon_materia", "armour_materia"):
                c[key] = [4294967295] * 8
        data["new_game"]["rows"][0]["materia"] = []
    if mixed:
        for name, table in (("jobs", "prism_jobs"), ("junction", "prism_spells"), ("abilities", "prism_skills")):
            if not settings[name]:
                hidden.add(name)
                data[table]["rows"] = []
        if not settings["abilities"]:
            for job in data["prism_jobs"]["rows"]:
                job["mastery"] = None
        first = 0 if slate else 16
        for foe in data["monsters"]["rows"][first:first + 6]:
            foe["ap"] *= settings["rewards"]
        if settings["encounters"]:
            data["encounters"]["rows"] = [dict(map=1, second=0, x=0, y=0, wide=19, high=13,
                rareness=128, scale=1024, battles=[300, 302, 303, 0, 0, 0, 304, 304, 0, 0],
                weights=[24, 22, 18, 0, 0, 0, 4, 4, 0, 0])]
            if slate:
                data["encounters"]["rows"][0].update(wide=15, high=11, battles=[1, 2, 3, 0, 0, 0, 4, 4, 0, 0])
    rules["menus"] = [n for n in rules["menus"] if n not in hidden]
    exits = data["exits"]
    exits["columns"]["asked"] = "u8"
    for way in exits["rows"]:
        way["asked"] = 0
    used = dict.fromkeys(LIMITS, 0)
    for entry in settings["imports"]:
        donor = child(folder.parent, entry["source"], directory=True)
        for source in manifest(donor)["sources"]:
            if source not in module["sources"]:
                module["sources"].append(source)
        import_row(donor, out, data, entry, used[entry["kind"]], slate)
        used[entry["kind"]] += 1
    if "fights" in data:
        if not settings["trainers"]:
            data["fights"]["rows"] = []
        for fight in data["fights"]["rows"]:
            fight["repeat"] = int(settings["repeat"])


def build(root, settings, parent):
    """Always publish a new, checked copy. Equal presets share a save ID across builds."""
    books = library(root)
    validate(settings, books)
    if any((p / "module.json").exists() for p in (parent.resolve(), *parent.resolve().parents)):
        raise ValueError("Choose an export folder outside existing modules")
    base = SLATE if settings["engine"] == SLATE else COURT
    source = child(root / "modules", base, directory=True)
    module = books[base]
    structural = {k: v for k, v in settings.items() if k not in ("style", "hidden")}
    encoded = json.dumps(structural, sort_keys=True, ensure_ascii=True).encode()
    identity = "court-" + hashlib.sha256(encoded).hexdigest()[:16]
    module.update(id=identity, title="Prism Hall - Slatewatch" if base == SLATE else "Sunstone Court - " + settings["engine"])
    data = {n: tables(source, n) for n in module["tables"]}
    if settings["engine"] not in MIXED:
        native(root / "modules" / settings["engine"], data, module)
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        out = Path(temp) / identity
        out.mkdir()
        (out / "tables").mkdir()
        for sub in ("maps", "tilesets", "figures", "icons", "sounds", "monsters", "backdrops"):
            src = child(source, sub, directory=True)
            dest = out / sub
            dest.mkdir()
            for asset in src.iterdir():
                regular(asset)
                shutil.copyfile(asset, dest / asset.name)
        configure(source, out, data, module, settings)
        module["tables"] = {n: f"tables/{n}.json" for n in data}
        for name, value in data.items():
            write_json(out / module["tables"][name], value)
        write_json(out / "module.json", module)
        pack(out, module, [m["map"] for m in data["maps"]["rows"]])
        destination = parent / identity
        publish_directory(out, destination)
        return destination
