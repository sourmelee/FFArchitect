"""Synthetic files for the shop, encounter and battle tests: nothing here comes from a game."""
import struct
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd import formations as F
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS, FORMATION_OPERATION
from ffarchitect.games.ffd.database_fields import FIELDS, TABLES, patch_field

NAMES = ("Nothing", "Alpha", "Beta", "Gamma", "Delta", "Epsilon")


def verified(operations=CORE_OPERATIONS | {FORMATION_OPERATION}):
    return patch("ffarchitect.games.ffd.project.assess_android",
                 return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", operations))


def field(table, name):
    return next(i for i, f in enumerate(FIELDS[table]) if f.name == name)


def boot() -> bytes:
    """Records 1 to 5 in every table, and an empty record 0; item 5 is a key item, item 4 has no price."""
    sections = [b"\0" for _ in range(16)]
    for toc, size, described in TABLES.values():
        section = b"\x00\x06"
        for name in NAMES:
            section += bytes([len(name)]) + name.encode() + (b"\x00" if described else b"") + bytes(size)
        sections[toc // 4] = section
    offsets, cursor = [], 17 * 4
    for section in (*sections, b""):
        offsets.append(cursor)
        cursor += len(section)
    raw = struct.pack("<17I", *offsets) + b"".join(sections)
    for ident in range(1, 6):
        for name, value in (("item_type", 25 if ident == 5 else 1), ("price", 0 if ident == 4 else 100 * ident)):
            at, data = patch_field(raw, "items", ident, field("items", name), value)
            raw = raw[:at] + data + raw[at + len(data):]
    return raw


def battle(*members, script=0, auto_off=0, entries=b""):
    return F.Formation(tuple(F.Member(*m) for m in members), script, auto_off, entries)


BATTLES = {bank: {1: battle((1, 0, 0))} for bank in range(F.BANKS)}
BATTLES |= {0: {1: battle((1, 10, 20)), 2: battle((2, -5, 30), (2, 60, 30, 1), script=7)}, 3: {1: battle((3, 0, 0), auto_off=1)}}


def form(size=6) -> bytes:
    return F.join([F.Bank(size, tuple(BATTLES[bank]), BATTLES[bank]) for bank in range(F.BANKS)])


def shop(goods, kind=0, title=1) -> bytes:
    data = b"".join(ident.to_bytes(2, "big") for ident in goods).ljust(128, b"\0")
    return bytes([0x4f, kind]) + title.to_bytes(2, "big") + b"\1\2\3\4\5" + bytes([len(goods)]) + data


def start_battle(formation) -> bytes:
    return b"\x50\x00" + formation.to_bytes(2, "big") + bytes(15) + b"\x00\x00\x01"


def source_folder(root: Path, packets=None, areas=((1, 10, 0, 0, 3, 2), (2, 30, 1, 0, 1, 1)), second=None) -> Path:
    """One 3 × 2 map 0:0:7, and 0:0:8 with the commands ``second`` in the same pack."""
    source = root / "source"
    first = fixture(source, width=3, height=2, tile_words=(1, 2, 3, 4, 5, 6), packets=packets, areas=areas)
    if second is not None:
        other = fixture(root / "second", width=3, height=2, tile_words=(1, 2, 3, 4, 5, 6), packets=second)
        (source / "mpk0_0.dat").write_bytes(first + other)
        (source / "mpkh0.dat").write_bytes(bytes(4) + bytes([1, 1, 2, 1, 2]) + b"".join(
            bytes([ident]) + len(raw).to_bytes(2, "big") for ident, raw in ((7, first), (8, other))))
    (source / "boot_data.dat").write_bytes(boot())
    (source / "form.bin").write_bytes(form())
    Image.new("RGBA", (256, 256), "green").save(source / "mc1_0.png")
    return source
