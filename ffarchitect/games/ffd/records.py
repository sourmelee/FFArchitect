"""A project's names and descriptions of database records, and its new records.

``Project.name_edits`` is ``{"source_hash", "values": {"items:16": [name, description], ...}}`` over
``system_message.msd``, where the Android game takes every name from. The number of a record says what is new:

- **Items and magic**: the game's tables are full (640 and 512 places) and the engine reads no more. Some places have no
  name in any language and nothing in the game uses them, battle scripts included. A new item or spell takes one of these; it differs from any
  other record only in having got a name and values.
- **Monsters and abilities** go after the last one, ``"new": {"monsters": [template, ...]}`` in the edit of
  ``boot_data.dat``: a new record is a copy of a record of the files, and its values are edited like all others. A new
  monster gets the battle script of its template in ``bsc.dat``, because a monster runs the script of its own number.
- **Map names** (``maps:353``) and the **texts of a battle** (``battle_messages:673``) go after the last one too.

Jobs, battle commands and characters cannot be added: the engine knows them by number. All of this makes files longer
or shorter, so it is for FFSeraph.
"""
from __future__ import annotations

import copy
import hashlib
import re

from .database_fields import FIELDS, record_offsets
from .record_files import (TEXTS, append_records, encoded, english, has_name, read_texts, with_english,
                           with_monster_scripts, with_scripts, with_texts)

TEXT_OPERATION, NEW_OPERATION = "record_texts", "new_records"
TEXT_FILE, SCRIPT_FILE, BOOT = "system_message.msd", "bsc.dat", "boot_data.dat"
IN_FREE_PLACES = ("items", "magic")
AT_THE_END = {"monsters": 999, "abilities": 127}       # table: the highest number the game has room for
ONLY_TEXTS = ("maps", "battle_messages")               # tables without a record in boot_data.dat
ADDABLE = (*IN_FREE_PLACES, *AT_THE_END)
LEARNABLE = 256                                         # spells from this number on cannot be learned
WORDS = {"items": ("item", "items"), "magic": ("spell", "spells"), "monsters": ("monster", "monsters"),
         "abilities": ("ability", "abilities"), "maps": ("map name", "map names"),
         "battle_messages": ("battle text", "battle texts")}


class RecordEdits:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`."""

    # ---- names and descriptions ----------------------------------------------------------
    def _texts_source(self) -> bytes:
        path = self.source / TEXT_FILE
        if not path.is_file():
            raise ValueError(f"This folder has no {TEXT_FILE}; names cannot be read or changed")
        data = path.read_bytes()
        if self.name_edits and hashlib.sha256(data).hexdigest() != self.name_edits["source_hash"]:
            raise ValueError(f"Source names changed: {TEXT_FILE}")
        return data

    def record_texts(self, table: str) -> list[tuple[str, str]]:
        """(English name, description) of every record of a table, new ones included."""
        found = [english(record) for record in read_texts(self._texts_source(), table)]
        own = {int(address.split(":")[1]): tuple(texts) for address, texts in self.name_edits.get("values", {}).items()
               if address.split(":")[0] == table}
        for ident in sorted(own):
            if ident < len(found):
                found[ident] = own[ident]
            else:
                found.append(own[ident])
        return found

    def record_text(self, table: str, ident: int) -> tuple[str, str]:
        texts = self.record_texts(table)
        if type(ident) is not int or not 0 <= ident < len(texts):
            raise ValueError(f"There is no name for record {ident}")
        return texts[ident]

    def set_record_text(self, table: str, ident: int, name: str, description: str = "", expected_current=None) -> None:
        self._require_writable(TEXT_OPERATION)
        current = self.record_text(table, ident)
        if expected_current is not None and current != tuple(expected_current):
            raise ValueError("The name or description changed since the editor opened")
        if self.is_new_record(table, ident) and not name.strip():
            raise ValueError("A new record needs a name")
        self._store_text(table, ident, (name, description))

    def _store_text(self, table, ident, texts) -> None:
        data = self._texts_source()
        for text in texts:
            encoded(text)
        if TEXTS[table][1] == 1 and texts[1]:
            raise ValueError("These records have no description")
        records, values = read_texts(data, table), dict(self.name_edits.get("values", {}))
        if ident < len(records) and english(records[ident]) == tuple(texts):
            values.pop(f"{table}:{ident}", None)
        else:
            values[f"{table}:{ident}"] = list(texts)
        self._store_names(values, data)

    def _store_names(self, values, data) -> None:
        self.name_edits = {"source_hash": hashlib.sha256(data).hexdigest(), "values": values} if values else {}

    def effective_names_file(self) -> bytes:
        """``system_message.msd`` with the project's names."""
        data = self._texts_source()
        tables = {}
        for address, texts in self.name_edits.get("values", {}).items():
            table, ident = address.split(":")
            tables.setdefault(table, {})[int(ident)] = texts
        for table, own in sorted(tables.items()):
            records = list(read_texts(data, table))
            for ident in sorted(own):
                if ident == len(records):
                    records.append((b"",) * len(records[0]))
                records[ident] = with_english(records[ident], *own[ident])
            data = with_texts(data, table, records)
        return data

    # ---- new records ------------------------------------------------------------------------
    def new_records(self, table: str) -> list[int]:
        """The records behind the new ones of a table that grows, in order."""
        return list(self.database_edits.get(BOOT, {}).get("new", {}).get(table, ()))

    def file_records(self, table: str) -> int:
        """How many records the files have."""
        if table in ONLY_TEXTS:
            return len(read_texts(self._texts_source(), table))
        return max(record_offsets((self.source / BOOT).read_bytes(), table)) + 1

    def is_new_record(self, table: str, ident: int) -> bool:
        if table in IN_FREE_PLACES:
            return f"{table}:{ident}" in self.name_edits.get("values", {}) and self._is_free_place(table, ident)
        return (table in AT_THE_END or table in ONLY_TEXTS) and ident >= self.file_records(table)

    def _is_free_place(self, table, ident) -> bool:
        """Whether the files leave this item or spell without a name in any language."""
        records = read_texts(self._texts_source(), table)
        return 0 < ident < len(records) and not has_name(records[ident])

    def free_records(self, table: str) -> list[int]:
        """Places for new items or spells that nothing uses, in order."""
        records = read_texts(self._texts_source(), table)
        used = self._linked(table)
        return [ident for ident in range(1, len(records)) if not has_name(records[ident]) and ident not in used
                and f"{table}:{ident}" not in self.name_edits.get("values", {})]

    def _linked(self, table) -> set:
        """Numbers of a table's records that other database records or battle scripts name."""
        from .behaviour_edits import script_uses
        from .database_fields import source_file
        found = set()
        for other, fields in FIELDS.items():
            links = [field for field in fields if field.reference == table]
            if not links or not (self.source / source_file(other)).is_file():
                continue
            data = self.effective_database_file(source_file(other))
            for body in record_offsets(data, other).values():
                found |= {int.from_bytes(data[body + f.offset:body + f.offset + f.size], "big", signed=f.signed) for f in links}
        if (self.source / SCRIPT_FILE).is_file():
            found |= {target[1] for _bank, _script, target, _role in script_uses(self.effective_scripts_file()) if target[0] == table}
        return found

    def next_record(self, table: str) -> int:
        """The number that a new record gets."""
        if table in IN_FREE_PLACES:
            if not (free := self.free_records(table)):
                raise ValueError(f"The game's table has no free place for another {WORDS[table][0]}")
            return free[0]
        ident = self.file_records(table) + len(self.new_records(table)) if table not in ONLY_TEXTS else len(self.record_texts(table))
        if table not in ONLY_TEXTS and table not in AT_THE_END:
            raise ValueError("Jobs, battle commands and characters cannot be added: the game knows them by number")
        if ident > AT_THE_END.get(table, 32766):
            raise ValueError(f"The game has no room for another {WORDS[table][0]}")
        return ident

    def add_record(self, table: str, like: int, name: str, description: str | None = None) -> int:
        """A copy of record ``like``, as it is now, under a new name; returns its number."""
        self._require_writable(NEW_OPERATION)
        if table not in ADDABLE:
            raise ValueError("Jobs, battle commands and characters cannot be added: the game knows them by number")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A new record needs a name")
        values = self.database_values(table, like)
        if description is None:
            description = self.record_text(table, like)[1]
        ident, before = self.next_record(table), (self.database_edits, self.name_edits)
        self.database_edits, self.name_edits = copy.deepcopy(before[0]), copy.deepcopy(before[1])
        try:
            if table in AT_THE_END:
                known, count = self.new_records(table), self.file_records(table)
                self._append(table, [*known, known[like - count] if like >= count else like])
            self._store_text(table, ident, (name, description))
            self.set_database_values(table, ident, values)
            if table == "monsters":
                self.effective_scripts_file()
        except BaseException:
            self.database_edits, self.name_edits = before
            raise
        return ident

    def _append(self, table, templates) -> None:
        raw = (self.source / BOOT).read_bytes()
        append_records(raw, table, tuple(templates))
        edit = copy.deepcopy(self.database_edits.get(BOOT) or {"source_hash": hashlib.sha256(raw).hexdigest(), "values": {}})
        new = {**edit.get("new", {}), table: list(templates)}
        edit["new"] = {name: known for name, known in new.items() if known}
        if not edit["new"]:
            del edit["new"]
        self.database_edits[BOOT] = edit
        if not edit["values"] and not edit.get("new"):
            del self.database_edits[BOOT]

    def add_map_name(self, name: str) -> int:
        self._require_writable(NEW_OPERATION)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A map name needs a text")
        ident = self.next_record("maps")
        self._store_text("maps", ident, (name, ""))
        return ident

    def battle_text(self, text: str) -> int:
        """The number of a text of the battle, a new one unless the game or the project has it already."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Enter a text")
        texts = [name for name, _description in self.record_texts("battle_messages")]
        if text in texts:
            return texts.index(text)
        self._require_writable(NEW_OPERATION)
        ident = self.next_record("battle_messages")
        self._store_text("battle_messages", ident, (text, ""))
        return ident

    def drop_battle_texts(self) -> None:
        """Take out the last new battle texts as long as no behaviour uses them."""
        count, last = self.file_records("battle_messages"), len(self.record_texts("battle_messages")) - 1
        values, used = dict(self.name_edits.get("values", {})), self.battle_texts_used()
        while last >= count and last not in used:
            del values[f"battle_messages:{last}"]
            last -= 1
        self._store_names(values, self._texts_source())

    def record_users(self, table: str, ident: int) -> list:
        """What still uses a new record, as ``usages.Use``: other records, battles, and commands of changed maps. The
        game's own maps cannot know it, so the changed ones are all there is to read."""
        if table == "maps":
            return [key for key, number in self.map_name_ids().items() if number == ident]
        if table == "battle_messages":
            return [ident] if ident in self.battle_texts_used() else []
        from .usages import UsageScanner
        scanner = UsageScanner(self, {bank: {number: tuple(member.monster for member in battle.members)
                                             for number, battle in battles.items()} for bank, battles in self.formations().items()}
                               if (self.source / "form.bin").is_file() else {})
        scanner.stamps = {key: scanner.stamp(key) for key in self.maps if key not in self.edits}
        for _progress in scanner.steps():
            pass
        return [use for use in scanner.index().of((table, ident)) if use.record != (table, ident)]

    def delete_record(self, table: str, ident: int) -> None:
        """Take a new record out again. In a table that grows only the last one can go: the others keep their numbers."""
        self._require_writable(NEW_OPERATION)
        if not self.is_new_record(table, ident):
            raise ValueError("Only records that were made in this project can be deleted")
        if table not in IN_FREE_PLACES and ident != len(self.record_texts(table)) - 1:
            raise ValueError(f"Only the last new {WORDS[table][0]} can be deleted: the others would get other numbers")
        if users := self.record_users(table, ident):
            raise ValueError(f"The {WORDS[table][0]} is still used in {len(users)} place{'s' if len(users) != 1 else ''}. "
                             "Change those first")
        prefix, data = f"{table}:{ident}:", self._texts_source()
        self._store_names({address: texts for address, texts in self.name_edits["values"].items()
                           if address != f"{table}:{ident}"}, data)
        if (edit := self.database_edits.get(BOOT)) is not None:
            self.database_edits[BOOT] = {**edit, "values": {address: value for address, value in edit["values"].items()
                                                            if not address.startswith(prefix)}}
            if not self.database_edits[BOOT]["values"] and not edit.get("new"):
                del self.database_edits[BOOT]
        if table in AT_THE_END:
            self._append(table, self.new_records(table)[:-1])
        if table == "monsters":
            self._store_behaviour(ident, None)
        self.annotations.pop(f"asset:{table}:{ident}", None)

    # ---- files -----------------------------------------------------------------------------------
    def database_base(self, filename: str) -> bytes:
        """A database file with the project's new records, before any changed value."""
        data = (self.source / filename).read_bytes()
        if filename == BOOT:
            for table, templates in sorted(self.database_edits.get(filename, {}).get("new", {}).items()):
                data = append_records(data, table, tuple(templates))
        return data

    def source_scripts_file(self) -> bytes:
        """``bsc.dat`` with a battle script for every new monster, before any changed behaviour."""
        path = self.source / SCRIPT_FILE
        if not path.is_file():
            raise ValueError(f"This folder has no {SCRIPT_FILE}, the file with the battle scripts")
        templates = tuple(self.new_records("monsters"))
        return with_monster_scripts(path.read_bytes(), self.file_records("monsters"), templates) if templates else path.read_bytes()

    def effective_scripts_file(self) -> bytes:
        """``bsc.dat`` with the project's new monsters and behaviours."""
        data, scripts = self.source_scripts_file(), self.behaviour_scripts()
        return with_scripts(data, scripts) if scripts else data

    def record_files(self) -> dict:
        """{file name: how to make it} of the files that names and new monsters change."""
        return {**({TEXT_FILE: self.effective_names_file} if self.name_edits else {}),
                **({SCRIPT_FILE: self.effective_scripts_file} if self.new_records("monsters") or self.behaviour_edits else {})}

    def record_changes(self) -> list[str]:
        """What makes a file longer or shorter, in words."""
        found, values = [], self.name_edits.get("values", {})
        new = {address: self.is_new_record(address.split(":")[0], int(address.split(":")[1])) for address in values}
        for table, (one, many) in WORDS.items():
            count = sum(is_new and address.startswith(table + ":") for address, is_new in new.items())
            if count:
                found.append(f"{count} new {one if count == 1 else many}")
        if count := sum(not is_new for is_new in new.values()):
            found.append(f"{count} record{'s have' if count != 1 else ' has'} another name or description")
        if count := len(self.behaviour_edits.get("values", ())):
            found.append(f"{count} monster{'s behave' if count != 1 else ' behaves'} differently in battle")
        return found

    # ---- the project file ---------------------------------------------------------------------------
    def load_new_records(self, new, version: int) -> None:
        if new is None:
            return
        if version < 17 or not isinstance(new, dict) or not new or not set(new) <= set(AT_THE_END):
            raise ValueError("Invalid new records")
        for table, templates in new.items():
            count = self.file_records(table)
            if (not isinstance(templates, list) or not templates
                    or any(type(like) is not int or not 0 <= like < count for like in templates)
                    or count + len(templates) - 1 > AT_THE_END[table]):
                raise ValueError(f"Invalid new records: {table}")
            self._append(table, templates)

    def load_name_edits(self, edits, version: int) -> None:
        """After the new records: each of them has its name here, and nothing else may be past the end of a table."""
        self._require_writable(TEXT_OPERATION)
        if not isinstance(edits, dict) or edits and (version < 17 or set(edits) != {"source_hash", "values"}
                                                     or not isinstance(edits["values"], dict) or not edits["values"]):
            raise ValueError("Invalid names")
        own = {}
        if edits:
            data = self._texts_source()
            if hashlib.sha256(data).hexdigest() != edits["source_hash"]:
                raise ValueError(f"Source names changed: {TEXT_FILE}")
            for address, texts in edits["values"].items():
                match = re.fullmatch(r"([a-z_]+):(0|[1-9]\d{0,5})", address) if isinstance(address, str) else None
                if (match is None or match[1] not in TEXTS or not isinstance(texts, list) or len(texts) != 2
                        or not all(isinstance(text, str) for text in texts)):
                    raise ValueError("Invalid name of a record")
                own.setdefault(match[1], {})[int(match[2])] = texts
        for table in {*own, *(table for table in AT_THE_END if self.new_records(table))}:
            count = len(read_texts(self._texts_source(), table))
            past = sorted(ident for ident in own.get(table, {}) if ident >= count)
            wanted = len(past) if table in ONLY_TEXTS else len(self.new_records(table)) if table in AT_THE_END else 0
            if past != list(range(count, count + wanted)):
                raise ValueError(f"The names do not belong to the project's records: {table}")
        for table, texts in own.items():
            for ident in sorted(texts):
                self._store_text(table, ident, tuple(texts[ident]))
