"""Strict byte ownership of one formation record."""
import struct
import unittest

from ffarchitect.games.ffd.formation_layout import record_layout


def record(enemy, x, y, flag=3):
    return bytes([1,0,8,1]) + struct.pack(">hhhB",enemy,x,y,flag) + bytes([1,0,2,0,5])


def archive(*, alias=False, bank_alias=False):
    first, second = record(1,-40,20), record(2,30,-10)
    header = bytearray(68)
    struct.pack_into("<I",header,4,68)
    section = struct.pack(">HHH",6,6 if alias else 6+len(first)+2,0)
    section += first + b"\xaa\xbb" + second + b"\xcc"
    if bank_alias:
        struct.pack_into("<I",header,8,68)
        return bytes(header)+section
    struct.pack_into("<I",header,8,68+len(section))
    return bytes(header)+section+b"\x00\x02"+record(3,10,20)


class FormationLayoutTests(unittest.TestCase):
    def test_bounds_of_a_record(self):
        layout = record_layout(archive(),0,0)
        self.assertEqual((layout.start,layout.end,layout.limit),(74,90,92))
        self.assertEqual(layout.member_offsets,(78,))
        self.assertEqual(layout.aliases,())

    def test_record_and_bank_aliases_are_reported(self):
        for raw,expected in ((archive(alias=True),((0,1),)),(archive(bank_alias=True),((1,0),))):
            with self.subTest(expected=expected):
                self.assertEqual(record_layout(raw,0,0).aliases,expected)

    def test_invalid_boundaries_rejected(self):
        raw = archive()
        for offset,value in ((4,1),(69,5),(71,7),(77,9),(77,3),(85,255)):
            changed = bytearray(raw)
            changed[offset] = value
            with self.subTest(offset=offset,value=value), self.assertRaises(ValueError):
                record_layout(bytes(changed),0,0)
        # A previous record must not overlap a later target.
        changed = bytearray(raw)
        changed[77] = 3
        with self.assertRaises(ValueError):
            record_layout(bytes(changed),0,1)
        for bank,ident in ((0,2),(2,0),(-1,0),(0,4096)):
            with self.assertRaises(ValueError):
                record_layout(raw,bank,ident)
