"""Name-first catalogues built from existing FFOracle data and editor annotations."""
from __future__ import annotations

from collections import Counter
import re
from .annotations import label, display, bank_number_choices


def map_label(app, key):
    return label(app.project, "map:" + key, app.map_names.get(key) or "Map " + key.rsplit(":", 1)[-1], key)


def event_label(app, index):
    event = app.events[index]
    h = event["header"]
    return label(app.project, f"event:{app.current.ref.key}:{index}",
                 f"{'Character' if event['type'] == 0 else 'Event'} at {h[2]},{h[3]}",
                 f"ID {event['event_id']}, entry {index}")


def formation_catalogue(app, bank=None):
    """FFOracle's decoded formation members; bank scope must remain visible."""
    from ffd.formats.form_bin import parse_form_bin_android
    if not (app.project.source / "form.bin").is_file():
        return {}
    raw = app.project.effective_formation_file()
    formations = parse_form_bin_android(raw)
    try:
        monster_names = {row.id: row.name for row in app.context.rows("monsters")}
    except (OSError, ValueError, KeyError, IndexError):
        monster_names = {}
    result = {}
    for group, records in sorted(formations.items()):
        if bank is not None and group != bank:
            continue
        for ident, record in sorted(records.items()):
            counts = Counter(enemy["enemy_id"] for enemy in record.get("enemies", ()))
            names = []
            for monster, count in counts.items():
                name = display(app.project, f"asset:monsters:{monster}",
                               monster_names.get(monster) or f"Monster {monster}") if monster >= 0 else str(monster)
                names.append(f"{count}× {name}" if count > 1 else name)
            key = f"formation:{group}:{ident}"
            result[label(app.project, key, ", ".join(names) or "Empty formation", f"{group}:{ident}")] = (group, ident, record)
    return result


def formation_choices(app, bank=None):
    return {name: f"formation:{group}:{ident}" for name, (group, ident, _) in
            formation_catalogue(app, bank).items()}


def annotation_choices(app, category):
    from .database import named_choices
    if category == "Maps":
        return {map_label(app, key): "map:" + key for key in app.project.maps}
    if category == "Current map events":
        return {event_label(app, i): f"event:{app.current.ref.key}:{i}"
                for i in range(len(app.events))} if app.current else {}
    if category in ("Switches", "Variables"):
        kind = "switch" if category == "Switches" else "variable"
        result = {}
        for bank in range(6 if kind == "switch" else 5):
            result.update({name: f"{kind}:{bank}:{number}"
                           for name, number in bank_number_choices(app.project, kind, bank).items()})
        return result
    if category == "Battle formations":
        return formation_choices(app)
    if category == "Character graphics":
        result = {}
        for path in sorted(app.project.source.iterdir()):
            match = re.fullmatch(r"fldchr(\d+)_(\d+)\.(?:png|dat)", path.name, re.IGNORECASE)
            if match:
                model, variant = map(int, match.groups())
                if model <= 32767 and variant <= 255:
                    key = f"sprite:{model}:{variant}"
                    result[label(app.project, key, "Character graphic", f"{model}:{variant}")] = key
        return result
    table = category.casefold()
    return {name: f"asset:{table}:{ident}" for name, ident in named_choices(app, table, 0, 32767).items()}
