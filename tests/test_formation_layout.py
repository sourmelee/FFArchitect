"""Strict byte ownership checks for experimental formation patch previews."""
import struct
import unittest
from dataclasses import replace
from hashlib import sha256

from ffd.formats.form_bin import parse_form_bin_android
from ffarchitect.games.ffd.formation_draft import FormationDraft, Member
from ffarchitect.games.ffd.formation_layout import record_layout, preview_member_patch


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


def draft_for(raw, bank=0, ident=0):
    decoded = parse_form_bin_android(raw)[bank][ident]
    members = tuple(Member.from_record(e) for e in decoded["enemies"])
    return FormationDraft(bank,ident,sha256(raw).hexdigest(),members,members)


class FormationLayoutTests(unittest.TestCase):
    def test_patch_preserves_counts_flags_padding_and_other_banks(self):
        raw = archive()
        draft = draft_for(raw)
        layout = record_layout(raw,0,0)
        self.assertEqual((layout.start,layout.end,layout.limit),(74,90,92))
        self.assertEqual(layout.member_offsets,(78,))
        self.assertEqual(layout.aliases,())
        updated = draft.change(0,x=-123,y=456,enemy_id=2,available_ids={1,2,3})
        result,ranges,checked = preview_member_patch(raw,updated,available_ids={1,2,3})
        self.assertEqual(checked,layout)
        self.assertEqual(ranges,((78,84),))
        self.assertEqual(len(result),len(raw))
        self.assertEqual(result[:78],raw[:78])
        self.assertEqual(result[84:],raw[84:])
        self.assertEqual(result[78:84],struct.pack(">hhh",2,-123,456))
        self.assertEqual(preview_member_patch(raw,draft,available_ids={1})[:2],(raw,()))
        self.assertEqual(parse_form_bin_android(result)[1],parse_form_bin_android(raw)[1])

    def test_record_and_bank_aliases_rejected(self):
        for raw,expected in ((archive(alias=True),((0,1),)),(archive(bank_alias=True),((1,0),))):
            with self.subTest(expected=expected):
                self.assertEqual(record_layout(raw,0,0).aliases,expected)
                with self.assertRaisesRegex(ValueError,"Shared formation"):
                    preview_member_patch(raw,draft_for(raw),available_ids={1,2,3})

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

    def test_stale_and_forged_drafts_rejected(self):
        raw = archive()
        draft = draft_for(raw)
        with self.assertRaisesRegex(ValueError,"fingerprint"):
            preview_member_patch(raw+b"x",draft,available_ids={1})
        original = draft.members[0]
        for member in (replace(original,flags=9),replace(original,enemy_id=99),
                       replace(original,x=32768),replace(original,y=True)):
            with self.assertRaises(ValueError):
                preview_member_patch(raw,replace(draft,members=(member,)),available_ids={1,2})
        with self.assertRaises(ValueError):
            preview_member_patch(raw,replace(draft,members=()),available_ids={1})
