"""Source-bound edits to English story message records."""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _message_slots_and_end(data):
    return _read_slots(bytes(data))


@lru_cache(maxsize=20)            # the 16 banks and a few changed ones: every edit asks again
def _read_slots(data):
    if len(data) < 2:
        raise ValueError("Truncated message count")
    count = int.from_bytes(data[:2], "big", signed=True)
    if count < 0:
        raise ValueError("Invalid message count")
    pos = 2
    records = []
    for _ in range(count):
        english = []
        for slot in range(12):
            if pos + 2 > len(data):
                raise ValueError("Truncated message length")
            length = int.from_bytes(data[pos:pos + 2], "big", signed=True)
            end = pos + 2 + length
            if length < 0 or end >= len(data) or data[end] != 0:
                raise ValueError("Invalid or unterminated message")
            if slot in (2, 3):
                english.append((pos, end + 1))
            pos = end + 1
        records.append(tuple(english))
    return tuple(records), pos


def message_slots(data):
    return _message_slots_and_end(data)[0]


def _text(data, bounds):
    start, end = bounds
    payload = data[start + 2:end - 1]
    if b"\0" in payload:
        raise ValueError("Message contains an embedded NUL")
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Message is not valid UTF-8") from exc


def _encoded(value):
    if not isinstance(value, str) or "\0" in value:
        raise ValueError("Message must be text without embedded NULs")
    try:
        payload = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("Message contains invalid Unicode") from exc
    if len(payload) > 32767:
        raise ValueError("Message exceeds the 32767-byte limit")
    return len(payload).to_bytes(2, "big") + payload + b"\0"


def append_story_record(data, slots):
    """Append twelve language/text/speaker slots; structural evidence only."""
    records, end = _message_slots_and_end(data)
    if len(records) >= 32767:
        raise ValueError("Message count exceeds the signed 16-bit limit")
    if not isinstance(slots, (tuple, list)) or len(slots) != 12:
        raise ValueError("A story message requires twelve language slots")
    encoded = b"".join(_encoded(value) for value in slots)
    result = (len(records) + 1).to_bytes(2, "big") + data[2:end] + encoded + data[end:]
    parsed, new_end = _message_slots_and_end(result)
    if (len(parsed) != len(records) + 1 or parsed[:-1] != records
            or new_end != end + len(encoded) or result[new_end:] != data[end:]):
        raise ValueError("Appended message failed structural re-parsing")
    return len(records), result


class MessageEdits:
    def message_source(self, bank):
        if type(bank) is not int or not 0 <= bank <= 15:
            raise ValueError("Message bank must be 0–15")
        filename = f"msg{bank}.msd"
        data = (self.source / filename).read_bytes()
        edit = self.message_edits.get(filename)
        if edit and _digest(data) != edit["source_hash"]:
            raise ValueError(f"Source messages changed: {filename}")
        return filename, data

    def message_record(self, bank, ident):
        filename, data = self.message_source(bank)
        slots = message_slots(data)
        if type(ident) is not int or not 0 <= ident < len(slots):
            raise ValueError("Message ID is outside this bank")
        values = tuple(_text(data, bounds) for bounds in slots[ident])
        return tuple(self.message_edits.get(filename, {}).get("values", {}).get(str(ident), values))

    def set_message(self, bank, ident, values, expected_current=None, expected_hash=None):
        self._require_writable("existing_english_messages")
        filename, data = self.message_source(bank)
        if expected_hash is not None and _digest(data) != expected_hash:
            raise ValueError(f"Source messages changed: {filename}")
        slots = message_slots(data)
        if type(ident) is not int or not 0 <= ident < len(slots):
            raise ValueError("Message ID is outside this bank")
        if not isinstance(values, (tuple, list)) or len(values) != 2:
            raise ValueError("Message requires text and speaker")
        for value in values:
            _encoded(value)
        current = self.message_record(bank, ident)
        if expected_current is not None and current != tuple(expected_current):
            raise ValueError("Message changed since the editor opened")
        original = tuple(_text(data, bounds) for bounds in slots[ident])
        edit = self.message_edits.get(filename)
        changed = dict(edit["values"]) if edit else {}
        if tuple(values) == original:
            changed.pop(str(ident), None)
        else:
            changed[str(ident)] = list(values)
        if changed:
            self.message_edits[filename] = {"source_hash": _digest(data), "values": changed}
        else:
            self.message_edits.pop(filename, None)

    def load_message_edits(self, edits, version):
        self._require_writable("existing_english_messages")
        if not isinstance(edits, dict) or (version < 7 and edits):
            raise ValueError("Invalid message edits")
        for filename, edit in edits.items():
            match = re.fullmatch(r"msg(0|[1-9]\d?)\.msd", filename) if isinstance(filename, str) else None
            if not match or int(match.group(1)) > 15 or not isinstance(edit, dict):
                raise ValueError("Invalid message edit file")
            source_hash, values = edit.get("source_hash"), edit.get("values")
            if not isinstance(source_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", source_hash) or not isinstance(values, dict):
                raise ValueError(f"Invalid message edits for {filename}")
            bank = int(match.group(1))
            for ident, value in values.items():
                if not isinstance(ident, str) or not re.fullmatch(r"0|[1-9]\d*", ident):
                    raise ValueError("Invalid message ID")
                self.set_message(bank, int(ident), value, expected_hash=source_hash)
            if not values and _digest((self.source / filename).read_bytes()) != source_hash:
                raise ValueError(f"Source messages changed: {filename}")

    def effective_message_file(self, bank):
        filename, data = self.message_source(bank)
        edit = self.message_edits.get(filename)
        if not edit:
            return data
        slots = message_slots(data)
        patches = []
        for ident, values in edit["values"].items():
            for bounds, text in zip(slots[int(ident)], values):
                patches.append((bounds[0], bounds[1], _encoded(text)))
        result = bytearray(data)
        for start, end, encoded in sorted(patches, reverse=True):
            result[start:end] = encoded
        return bytes(result)
