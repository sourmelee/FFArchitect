"""The changes of :mod:`comparison` in words, with the names of the open project."""
from __future__ import annotations

from . import behaviour_words
from .command_list import TAIL, command_text, structure
from .command_words import record
from .database_fields import FIELDS, field_title
from .database_forms import mask_summary, short_title
from .encounters import average_steps
from .event_commands import command_fields
from .event_forms import MOVEMENT_GROUPS
from .event_window import condition_lines, message_id, with_message_text
from .naming import Namer
from .shops import TABLES as SHOP_TABLES, is_shop, read_stock
from .usages import KINDS
from .wording import TRIGGER_LABELS, _sentence

NOTHING = "(not there)"
KIND_NAMES = {"maps": "Map names", "battle_messages": "Texts in battles"}
TEXT_NAMES = {"maps": "Map name", "battle_messages": "Text"}
SECTIONS = {"maps": "Maps and events", "database": "Database", "battles": "Battles", "messages": "Messages",
            "notes": "Names and notes", "files": "Files"}
MAP_KINDS = ("map", "settings", "map data", "tiles", "rate", "areas", "events")
EVENT_KINDS = ("event", "place", "start", "conditions", "sprite", "movement", "commands", "command")
TITLES = {"rate": "Encounter rate", "areas": "Encounter areas", "place": "Position", "start": "How it starts",
          "conditions": "Conditions", "sprite": "Graphic", "movement": "Movement", "event": "Other event data",
          "monsters": "Monsters", "script": "Battle script", "auto": "Auto-battle", "battle": "The battle", "behaviour": "What it does in battle",
          "text": "Text", "commands": "The whole command list", "events": "The whole list of events", "settings": "Size, properties and tile marks", "new records": "New records", "name": "Name", "description": "Description", "speaker": "Speaker", "message": "The message", "record": "Other record data"}


def _s16(raw, at):
    return int.from_bytes(raw[at:at + 2], "big", signed=True)


def flat(text) -> str:
    return " ".join(str(text).split())


class Words:
    def __init__(self, app):
        self.app, self.namer = app, Namer(app)          # a new one: names and messages change with the project

    # ---- where a change is ----------------------------------------------------
    def groups(self, change) -> list[tuple]:
        """[(key, title), ...] of the branches above a change, from the top."""
        kind, where = change.kind, change.where
        if kind in MAP_KINDS or kind in EVENT_KINDS:
            ref = self.app.project.maps.get(where[0])
            group = int(where[0].split(":")[0])
            path = [("maps", SECTIONS["maps"]), (("chapter", group), self.chapter(group)),
                    (("map", where[0]), f"{self.namer.name(('map', where[0])) if ref else 'Map'} [{where[0]}]")]
            if kind in EVENT_KINDS:
                index = where[2] if kind == "event" else where[1]
                left = kind == "event" and index is None
                path.append((("event", where[0], where[1] if left else index, left), self.event(change, index)))
            return path
        if kind == "new records":
            return [("database", SECTIONS["database"]), (("table", where[0]), KIND_NAMES.get(where[0]) or KINDS[where[0]])]
        if kind in ("name", "description") and where[0] in KIND_NAMES:
            return [("database", SECTIONS["database"]), (("table", where[0]), KIND_NAMES[where[0]]),
                    (("record", *where), f"{TEXT_NAMES[where[0]]} {where[1]}")]
        if kind == "behaviour":
            return [("database", SECTIONS["database"]), (("table", "monsters"), KINDS["monsters"]),
                    (("record", "monsters", *where), self.namer.label(("monsters", *where)))]
        if kind in ("field", "record", "name", "description"):
            table, ident = where[:2]
            return [("database", SECTIONS["database"]), (("table", table), KINDS[table]),
                    (("record", table, ident), self.namer.label((table, ident)))]
        if kind in ("battle", "monsters", "script", "auto"):
            return [("battles", SECTIONS["battles"]), (("battle chapter", where[0]), self.chapter(where[0])),
                    (("battle", *where), self.battle(*where))]
        if kind in ("text", "speaker", "message"):
            return [("messages", SECTIONS["messages"]), (("message chapter", where[0]), self.chapter(where[0])),
                    (("message", *where), f"Message {where[1]}")]
        return [("notes" if kind == "note" else "files", SECTIONS["notes" if kind == "note" else "files"])]

    def chapter(self, group) -> str:
        return self.app.knowledge.chapter(group) or f"Bank {group}"

    def event(self, change, index) -> str:
        from .annotations import entry
        key = change.where[0]
        if index is None:
            return f"Event {_s16(change.before.header, 0)}, not in this project"
        if change.kind == "event" and change.before is None:
            return f"Event {_s16(change.after.header, 0)}, only in this project"
        own = entry(self.app.project, f"event:{key}:{index}")["name"]
        ident = self.event_ids(key).get(index)
        return (f"{own} [event {ident}]" if own else f"Event {ident}") if ident is not None else f"Event entry {index}"

    def event_ids(self, key) -> dict:
        from .project import event_offsets
        cached = getattr(self, "_event_ids", {})
        if key not in cached:
            raw = self.app.project.map(key).raw if key in self.app.project.maps else b""
            cached[key] = {i: _s16(raw, at) for i, at in enumerate(event_offsets(raw))} if raw else {}
            self._event_ids = cached
        return cached[key]

    def battle(self, bank, ident) -> str:
        name = self.namer.name(("formation", bank, ident))
        return f"{name} [{bank}:{ident}]" if name else f"Battle {bank}:{ident}"

    def title(self, change) -> str:
        kind, where = change.kind, change.where
        if kind == "tiles":
            count = len(change.after)
            return f"{count} tile{'s' if count != 1 else ''} on layer {where[1]}"
        if kind == "map data":
            return where[1]
        if kind == "map":
            return "The map"
        if kind == "command":
            before, after = where[2:]
            return (f"Command {after}" if before == after else f"New command {after}" if before is None
                    else f"Removed command {before}" if after is None else f"Command {after} (there {before})")
        if kind == "field":
            return _sentence(short_title(FIELDS[where[0]][where[2]]))
        if kind == "note":
            return self.note(where[0])
        if kind == "file":
            return where[0]
        return "The event" if kind == "event" and None in (change.before, change.after) else TITLES[kind]

    def note(self, key) -> str:
        kind, *rest = key.split(":")
        if kind == "map":
            return f"Map {':'.join(rest)}"
        if kind == "event":
            return f"Event entry {rest[3]} on map {':'.join(rest[:3])}"
        if kind == "asset":
            return self.game_name((rest[0], int(rest[1])))
        return f"{ {'switch': 'Switch', 'variable': 'Variable', 'formation': 'Battle', 'sprite': 'Character graphic'}[kind]} {':'.join(rest)}"

    def game_name(self, target) -> str:
        return f"{self.namer.table(target[0]).get(target[1], KINDS[target[0]])} [{target[1]}]"

    def target(self, change):
        """What ``app.open_target`` or ``open_map_location`` shows for a change: ("place", map, event, block, cells)
        or a target; None for what the editor cannot open."""
        kind, where = change.kind, change.where
        if kind in MAP_KINDS or kind in EVENT_KINDS:
            if where[0] not in self.app.project.maps:
                return None
            if kind in ("rate", "areas"):
                return "encounters", where[0]
            cells = None
            if kind == "tiles":
                xs, ys = zip(*change.after)
                cells = min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
            event = None if kind in MAP_KINDS else where[2] if kind == "event" else where[1]
            return "place", where[0], event, where[3] if kind == "command" else None, cells
        if kind in ("field", "record"):
            return where[:2]
        if kind in ("battle", "monsters", "script", "auto"):
            return ("formation", *where) if change.after is not None else None
        if kind in ("text", "speaker", "message"):
            return ("message", *where)
        if kind == "behaviour":
            return "behaviour", *where
        return None

    # ---- the two sides -----------------------------------------------------------
    def short(self, change, value) -> str:
        """One line for the list."""
        kind = change.kind
        if kind == "map" and value not in (None, True):
            return f"made from {self.namer.name(('map', value.like))} [{value.like}], {value.size[0]} × {value.size[1]} tiles"
        if kind == "new records":
            return ", ".join(f"{name} [{number}]" for number, name in value.names) or "none"
        if kind == "settings":
            return f"{value.size[0]} × {value.size[1]} tiles" + (
                ", other properties or tile marks" if change.before.size == change.after.size else "")
        if kind in ("file", "map"):
            return NOTHING if not value else "different" if change.before and change.after else "there"
        if value is None:
            return "" if kind == "note" else NOTHING
        if kind == "tiles":
            words = sorted(set(value.values()))
            return "tile " + ", ".join(self.tile(word) for word in words[:4]) + (" ..." if len(words) > 4 else "")
        if kind == "areas":
            return f"{len(value)} area{'s' if len(value) != 1 else ''}"
        if kind == "conditions":
            return "; ".join(condition_lines(value, self.namer.name))
        if kind == "movement":
            both = [self.movement_lines(side) for side in (value, change.after if value is change.before else change.before)]
            return ", ".join(line for line, other in zip(*both) if line != other)
        if kind in ("record", "event", "message", "monsters", "battle"):
            return flat("; ".join(self.lines(change, value))) if kind in ("monsters", "message") else (
                "there" if None in (change.before, change.after) else f"{self.different(change)} bytes differ")
        if kind == "behaviour":
            count = sum(len(behaviour_words.lines(block, self.behaviour_names())) for block in value.values())
            return f"{count} line{'s' if count != 1 else ''}"
        if kind == "commands":
            return f"{len(value)} command{'s' if len(value) != 1 else ''}"
        if kind == "events":
            return f"{len(value.numbers)} event{'s' if len(value.numbers) != 1 else ''}"
        if kind == "command":
            return self.command(change, value)
        return flat((" " if kind in ("text", "speaker") else "; ").join(self.lines(change, value)))

    @staticmethod
    def different(change) -> int:
        try:
            return sum(a != b for a, b in zip(change.before, change.after))
        except TypeError:
            return 1

    @staticmethod
    def tile(word) -> str:
        return "none" if word == 0 else f"{word & 255}" + (f" (sheet {word >> 8})" if word >> 8 else "")

    def lines(self, change, value) -> list[str]:
        """Everything about one side."""
        kind, where = change.kind, change.where
        if kind in ("file", "map", "settings", "new records") or value is None:
            return [self.short(change, value)] if kind != "note" else []
        if kind == "tiles":
            return [f"{x}, {y}: tile {self.tile(word)}" for (x, y), word in value.items()]
        if kind == "map data":
            return [self.data(value)]
        if kind == "rate":
            steps = average_steps(value)
            return [f"{value}" + (f" (about one battle every {round(steps)} steps)" if steps else " (no battles)")]
        if kind == "areas":
            group = int(where[0].split(":")[0])
            return [f"{self.battle(group, a.formation)}, weight {a.weight}, at {a.x}, {a.y}, {a.w} × {a.h} tiles" for a in value]
        if kind == "place":
            return [f"{value[0]}, {value[1]}"]
        if kind == "start":
            return [TRIGGER_LABELS.get(value, f"start condition {value}")]
        if kind == "conditions":
            return condition_lines(value, self.namer.name)
        if kind == "sprite":
            model, variant = _s16(value, 0), value[2]
            name = self.namer.name(("sprite", model, variant))
            return [f"{name} [{model}:{variant}]" if name else f"Character graphic {model}:{variant}"]
        if kind == "movement":
            return self.movement_lines(value)
        if kind == "events":
            other = (change.after if value is change.before else change.before).numbers
            return [f"Event {number}" + ("" if number in other else "  (only here)") for number in value.numbers]
        if kind == "commands":
            packets = [command.packet for command in value]
            rows = with_message_text(structure(packets, self.names(change)), packets,
                                     self.namer.messages(int(where[0].split(":")[0])).get)
            return ["    " * row.depth + row.text for row in rows if row.kind != TAIL]
        if kind == "command":
            return self.command_lines(change, value)
        if kind == "field":
            return self.field_lines(where, value)
        if kind == "monsters":
            return self.monster_lines(value)
        if kind == "behaviour":
            return [line for part, title in behaviour_words.PART_NAMES.items() if value.get(part)
                    for line in (title + ":", *behaviour_words.lines(value[part], self.behaviour_names(), 1))]
        if kind == "script":
            return [f"{value}" if value else "0 (none)"]
        if kind == "auto":
            return ["Switched off when the battle starts" if value else "As the player set it"]
        if kind == "battle":
            return [*self.monster_lines(value.members), f"Battle script {value.script}"]
        if kind == "message":
            return [value[1], value[0]] if value[1] else [value[0]]
        if kind in ("text", "speaker", "name", "description"):
            return value.split("\n")
        if kind == "note":
            lines = [value["name"], *value["description"].split("\n"), "★ Favorite" if value["favorite"] else ""]
            return [line for line in lines if line]
        raw = bytes(value) if isinstance(value, (bytes, bytearray)) else value.header
        return [self.data(raw)]

    @staticmethod
    def data(value) -> str:
        if isinstance(value, (bytes, bytearray)):
            return value.hex(" ") if len(value) <= 64 else f"{len(value):,} bytes, starting {value[:16].hex(' ')} ..."
        return ", ".join(map(str, value)) if isinstance(value, tuple) else str(value)

    def names(self, change):
        return self.namer.in_chapter(int(change.where[0].split(":")[0]))

    def command(self, change, value) -> str:
        """The command as its row in the event window; when that is the same on both sides, what differs."""
        names = self.names(change)
        text = self.with_message(change, value, command_text(value, None, names))
        other = change.after if value is change.before else change.before
        if other is None or text != self.with_message(change, other, command_text(other, None, names)):
            return text
        mine, theirs = self.command_lines(change, value)[1:], set(self.command_lines(change, other)[1:])
        parts = [line for line in mine if line not in theirs]
        return f"{text}: {', '.join(parts)}" if parts else f"{text}: {value.hex(' ')}"

    def with_message(self, change, packet, text) -> str:
        ident = message_id(packet) if packet else None
        if ident is None or ident < 0:
            return text
        label = self.namer.messages(int(change.where[0].split(":")[0])).get(ident)
        return f"{'Show message' if packet[0] == 0 else 'Ask yes or no'} {ident}: {label}" if label else text

    def command_lines(self, change, value) -> list[str]:
        names = self.names(change)
        found = [self.with_message(change, value, command_text(value, None, names))]
        if is_shop(value):
            stock = read_stock(value)
            title = self.namer.messages(int(change.where[0].split(":")[0])).get(stock.title, "")
            return ["Open shop", f"Title: {title or f'message {stock.title}'}",
                    *(record(SHOP_TABLES[stock.kind], ident, names) for ident in stock.goods)]
        for field in command_fields(value):
            number = field.read(value)
            label = dict(field.choices).get(number) if field.choices else None
            if label is None and field.reference in KINDS:
                label = names((field.reference, number))
            found.append(f"{field.name}: {f'{label} [{number}]' if label else number}")
        if self.app.advanced.get():
            found.append(value.hex(" "))
        return found

    @staticmethod
    def movement_lines(value) -> list[str]:
        return [f"{title}: {dict(choices).get(number, number)}" for (title, choices), number in zip(MOVEMENT_GROUPS, value)]

    def field_lines(self, where, value) -> list[str]:
        field = FIELDS[where[0]][where[2]]
        if field.bit_labels:
            return [mask_summary(value & ((1 << field.size * 8) - 1), field.bit_labels, limit=64)]
        label = dict(field.choices).get(value)
        if label is None and field.reference in KINDS and value:
            label = self.namer.name((field.reference, value))
        return [f"{label} [{value}]" if label else f"{value:,}"]

    def monster_lines(self, members) -> list[str]:
        return [f"{self.namer.name(('monsters', m.monster)) or f'Monster {m.monster}'} at {m.x}, {m.y}"
                + (", waits for the battle script" if m.flags & 1 else "") for m in members]

    def behaviour_names(self):
        return behaviour_words.Names(self.app)

    def remark(self, change) -> str:
        """One line under the title for what the words do not say."""
        if change.kind == "field":
            return field_title(FIELDS[change.where[0]][change.where[2]])
        if change.kind == "file":
            return "This file is not taken apart here; only that it differs is known."
        if change.kind == "map data":
            return "Size, properties and tile marks are taken over together, in their own line. FFArchitect cannot change the rest."
        if change.kind == "map" and change.can_take_over:
            return "A map that was made in a project comes and goes as a whole, with its tiles and events."
        if change.kind == "new records":
            return "New records come and go together, with their names and values. A project with them is for FFSeraph."
        if change.kind in ("name", "description"):
            return "A project with another name or description is for FFSeraph."
        if change.kind == "behaviour":
            return ("Takes over everything that the monster does in battle. Its texts are those of the project: new ones come with "
                    "\u201cTexts in battles\u201d. A project with another behaviour is for FFSeraph.")
        if change.kind == "settings":
            return ("Takes over the size and everything in the map's properties, and the tile marks"
                    + (", and with another size the painted tiles." if change.before.size != change.after.size else "."))
        if change.kind in ("event", "record", "map", "message") and not change.can_take_over:
            return "FFArchitect cannot change this yet; it can only be looked at."
        if change.kind == "events":
            return ("Events were added or deleted. This line takes over all events of the map with everything about "
                    "them; a project with another list of events is for FFSeraph.")
        if change.kind == "event" and None in (change.before, change.after):
            return "Added and deleted events are taken over with the whole list of events."
        if change.kind == "commands":
            return ("Takes over every command of the event. When commands have other sizes or places than in the "
                    "game's files, the project is for FFSeraph.")
        if change.kind == "command" and not change.can_take_over:
            return "Added, removed and resized commands are taken over with the whole command list."
        return ""


def report(words, changes, before, after) -> str:
    """All changes as a Markdown list, for notes and release texts."""
    out, open_groups = [f"# Changes from {before} to {after}", ""], []
    for change in changes:
        groups = words.groups(change)
        for depth, group in enumerate(groups):
            if open_groups[:depth + 1] != groups[:depth + 1]:
                out += ["", f"## {group[1]}", ""] if depth == 0 else [f"{'  ' * (depth - 1)}- {group[1]}"]
        open_groups = groups
        one, two = (words.short(change, value) for value in (change.before, change.after))
        out.append(f"{'  ' * (len(groups) - 1)}- {words.title(change)}: {one or '-'} → {two or '-'}")
    return "\n".join(out).replace("\n\n\n", "\n\n") + "\n"
