"""Session-only formation composition drafts; never write native assets."""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

from ffd.formats.form_bin import parse_form_bin_android
from ...core.library_store import bounded_bytes

MAX_FORM_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class Member:
    enemy_id: int
    x: int
    y: int
    flags: int

    @classmethod
    def from_record(cls, record):
        return cls(record["enemy_id"], record["x"], record["y"], record["flags"])

    def as_record(self):
        return {"enemy_id": self.enemy_id, "x": self.x, "y": self.y, "flags": self.flags}


def read_formation(source, bank, ident):
    if type(bank) is not int or not 0 <= bank < 16 or type(ident) is not int or not 0 <= ident < 4096:
        raise ValueError("Invalid formation identity")
    raw = bounded_bytes(Path(source) / "form.bin", MAX_FORM_BYTES)
    record = parse_form_bin_android(raw).get(bank, {}).get(ident)
    if record is None:
        raise ValueError("Formation is absent from the source")
    return sha256(raw).hexdigest(), record


@dataclass(frozen=True)
class FormationDraft:
    bank: int
    ident: int
    source_hash: str
    original: tuple[Member, ...]
    members: tuple[Member, ...]

    @classmethod
    def capture(cls, source, bank, ident, expected_record):
        fingerprint, record = read_formation(source, bank, ident)
        if record != expected_record:
            raise ValueError("Source formation changed; reopen the browser")
        original = tuple(Member.from_record(e) for e in record["enemies"])
        if not 1 <= len(original) <= 8:
            raise ValueError("Draft editing requires 1–8 decoded members")
        return cls(bank, ident, fingerprint, original, original)

    def verify_source(self, source):
        fingerprint, record = read_formation(source, self.bank, self.ident)
        if fingerprint != self.source_hash or tuple(Member.from_record(e) for e in record["enemies"]) != self.original:
            raise ValueError("Source formation changed; discard this draft and reopen the browser")

    def change(self, index, *, x, y, enemy_id, available_ids):
        if type(index) is not int or not 0 <= index < len(self.members):
            raise ValueError("Invalid formation member index")
        if any(type(v) is not int or not -32768 <= v <= 32767 for v in (x, y)):
            raise ValueError("Coordinates must be signed 16-bit integers")
        old = self.members[index]
        if (type(enemy_id) is not int or not 0 <= enemy_id <= 32767
                or enemy_id not in available_ids):
            raise ValueError("Select an available monster record")
        member = replace(old, x=x, y=y, enemy_id=enemy_id)
        return replace(self, members=self.members[:index] + (member,) + self.members[index+1:])

    @property
    def changed(self):
        return self.members != self.original


def drag_coordinates(x, y, dx, dy, scale):
    if scale not in (0.25, 0.5, 1, 2, 4):
        raise ValueError("Invalid drag scale")
    return round(x + dx/scale), round(y + dy/scale)
