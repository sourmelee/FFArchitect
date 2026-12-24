"""Source-bound fixed-width database overrides for a project."""
from __future__ import annotations

import copy
import hashlib
import re

from .database_fields import FIELDS, field_value, patch_field, source_file


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _field_index(table, offset):
    for index, field in enumerate(FIELDS[table]):
        if field.offset == offset:
            return index
    raise ValueError("Unsupported database field")


class DatabaseEdits:
    def load_database_edits(self, edits, version):
        self._require_writable()
        if not isinstance(edits, dict) or (version < 5 and edits):
            raise ValueError("Invalid database edits")
        for filename, edit in edits.items():
            if filename not in ("boot_data.dat", "chara_set.dat") or not isinstance(edit, dict):
                raise ValueError("Invalid database edit file")
            self._require_writable("fixed_character_fields" if filename == "chara_set.dat"
                                   else "fixed_database_fields")
            source_hash = edit.get("source_hash")
            if set(edit) - {"source_hash", "values", "new"} or "new" in edit and filename != "boot_data.dat":
                raise ValueError(f"Invalid database edits for {filename}")
            values = edit.get("values")
            if (not isinstance(source_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", source_hash)
                    or not isinstance(values, dict)):
                raise ValueError(f"Invalid database edits for {filename}")
            raw = (self.source / filename).read_bytes()
            if _digest(raw) != source_hash:
                raise ValueError(f"Source database changed: {filename}")
            self.load_new_records(edit.get("new"), version)
            raw, validated = self.database_base(filename), {}
            for address, value in values.items():
                if not isinstance(address, str) or not re.fullmatch(r"[a-z]+:(0|[1-9]\d*):(0|[1-9]\d*)", address):
                    raise ValueError(f"Invalid database field address {address}")
                table, number, field = address.split(":")
                if source_file(table) != filename:
                    raise ValueError("Database field belongs to a different file")
                ident, index = int(number), _field_index(table, int(field))
                patch_field(raw, table, ident, index, value)
                if value != field_value(raw, table, ident, index):
                    validated[address] = value
            if validated:
                self.database_edits[filename] = {**self.database_edits.get(filename, {}), "source_hash": source_hash,
                                                 "values": validated}

    def effective_database_file(self, filename):
        if filename not in ("boot_data.dat", "chara_set.dat"):
            raise ValueError("Unsupported database file")
        raw = (self.source / filename).read_bytes()
        edit = self.database_edits.get(filename)
        if not edit:
            return raw
        if _digest(raw) != edit["source_hash"]:
            raise ValueError(f"Source database changed: {filename}")
        raw = self.database_base(filename)
        out = bytearray(raw)
        for address, value in edit["values"].items():
            table, ident, field = address.split(":")
            if source_file(table) != filename:
                raise ValueError("Database field belongs to a different file")
            pos, encoded = patch_field(raw, table, int(ident), _field_index(table, int(field)), value)
            out[pos:pos + len(encoded)] = encoded
        return bytes(out)

    def database_values(self, table, ident):
        data = self.effective_database_file(source_file(table))
        return {i: field_value(data, table, ident, i) for i in range(len(FIELDS[table]))}

    def set_database_values(self, table, ident, values, expected_current=None, expected_hash=None):
        filename = source_file(table)
        self._require_writable("fixed_character_fields" if filename == "chara_set.dat"
                               else "fixed_database_fields")
        if not isinstance(values, dict) or set(values) != set(range(len(FIELDS[table]))):
            raise ValueError("Database edit must contain all supported fields")
        raw = (self.source / filename).read_bytes()
        if expected_hash is not None and _digest(raw) != expected_hash:
            raise ValueError(f"Source database changed: {filename}")
        source_hash, raw = _digest(raw), self.database_base(filename)
        current = self.database_values(table, ident)
        if expected_current is not None and current != expected_current:
            raise ValueError("Database record changed since the editor opened")
        changes = {}
        for i, value in values.items():
            patch_field(raw, table, ident, i, value)
            changes[f"{table}:{ident}:{FIELDS[table][i].offset}"] = value
        result = copy.deepcopy(self.database_edits.get(filename, {"source_hash": source_hash, "values": {}}))
        for i, value in values.items():
            address = f"{table}:{ident}:{FIELDS[table][i].offset}"
            if value == field_value(raw, table, ident, i):
                result["values"].pop(address, None)
            else:
                result["values"][address] = changes[address]
        if result["values"] or result.get("new"):
            self.database_edits[filename] = result
        else:
            self.database_edits.pop(filename, None)
