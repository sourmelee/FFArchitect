from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import tkinter
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root
sys.path.insert(0, str(oracle_root()))

from ffd.events.android import parse_android_event_pack
from ffd.effects.archive import AnmRecord
from ffd.field import dialog_ops, flow_ops, handover, party_data_ops, party_ops, progression_ops, scheduler, scheduler_ops, vm_ops, vm_vars
from ffd.services.assets import AssetSource
from ffd.services.tables import Row
from PIL import Image
from ffarchitect.gui import App, AppearanceDialog, CommandDialog, MessageDialog, MovementDialog, SpriteDialog
from ffarchitect.games.ffd.messages import append_story_record, message_slots
from ffarchitect.games.ffd.appearance import validate_appearance
from ffarchitect.core.mask_dialog import MaskDialog
from ffarchitect.games.ffd.event_commands import WALK, command_fields, update_fields, validate_change, clipboard_operands
from ffarchitect.games.ffd.graphics import Graphics
from ffarchitect.games.ffd.project import Project, command_offsets, event_offsets, publish_directory, validate_movement
from ffarchitect.games.ffd.validation import all_map_findings, command_findings, edited_map_findings, introduced_command_findings
from ffarchitect.games.ffd.android_versions import AndroidAssessment, assess_android, compare_android_sources, CORE_OPERATIONS, CHARACTER_OPERATION
from ffarchitect.games.ffd.android_versions import _comparison_files, _core_fingerprint
from ffarchitect.games.ffd.event_ir import decode_event_map
from ffarchitect.games.ffd.event_references import event_call, incoming_local_branches, local_branch_references, reference_census
from ffarchitect.games.ffd.map_pack_ir import decode_map_pack


def _read_msg_bank(files, bank, slot=2):
    """Independent test reader for story ``msg{bank}.msd`` records.

    Deliberately separate from ``ffarchitect.games.ffd.messages`` and from legacy
    FFSmith-named FFOracle helpers. Layout: big-endian u16 record count, then
    per record 12 slots (6 languages x text/speaker), each a big-endian u16
    byte length, UTF-8 payload and NUL terminator. Trailing bytes are ignored.
    Returns {record id: non-empty string in ``slot``}.
    """
    blob = files[f"msg{bank}.msd"]
    count = int.from_bytes(blob[:2], "big")
    pos, out = 2, {}
    for ident in range(count):
        for index in range(12):
            length = int.from_bytes(blob[pos:pos + 2], "big")
            end = pos + 2 + length
            if pos + 2 > len(blob) or end >= len(blob) or blob[end] != 0:
                raise ValueError(f"truncated or unterminated slot {ident}:{index}")
            if index == slot and length:
                out[ident] = blob[pos + 2:end].decode("utf-8")
            pos = end + 1
    return out


def fixture(root: Path, width=2, height=2, tile_words=(1, 2, 3, 4), second_slot=False,
            packets=None, extra_layers=(), areas=()):
    root.mkdir()
    header = bytearray(22)
    header[4:6] = width.to_bytes(2, "big")
    header[6:8] = height.to_bytes(2, "big")
    header[21] = 1 + len(extra_layers)
    layer = bytes([1, 0, 0, 0, 0, 0, 0]) * header[21]
    cells = b"".join(tile.to_bytes(2, "little") for plane in (tile_words, *extra_layers) for tile in plane)
    spawn = bytes(6)
    slots = bytes([1, 0, 2 if second_slot else 255, 0])
    # far/BG params, overhead threshold and three bools, then encounter areas:
    # u8 count + (u16BE set ID, rate, x, y, w, h) each.
    tail = bytes(14) + bytes([len(areas)]) + b"".join(
        set_id.to_bytes(2, "big") + bytes([rate, x, y, w, h]) for set_id, rate, x, y, w, h in areas)
    event_header = bytearray(63)
    event_header[1] = 9
    event_header[4:6] = b"\x01\x01"
    event_header[7:9] = b"\x00\x01"
    scripts = (b"\x00\x02\x02\x04\x00\x01\x57" if packets is None else
               len(packets).to_bytes(2, "big") + b"".join(bytes([len(p)]) + p for p in packets))
    event_section = b"\x01" + event_header + scripts
    chunk = bytearray(bytes(4) + header + layer + cells + spawn + slots + tail + event_section)
    chunk[:4] = (len(chunk) - len(event_section) - 4).to_bytes(4, "big")
    index = bytes(4) + bytes([1, 1, 2, 1, 1, 7]) + len(chunk).to_bytes(2, "big")
    (root / "mpkh0.dat").write_bytes(index)
    (root / "mpk0_0.dat").write_bytes(chunk)
    (root / "other.dat").write_bytes(b"untouched")
    return bytes(chunk)


def message_fixture():
    fields = [f"slot{i}".encode() for i in range(24)]
    fields[2], fields[3] = b"Hello", b"Hero"
    return b"\x00\x02" + b"".join(len(text).to_bytes(2, "big") + text + b"\0"
                                      for text in fields) + b"trailing"


class ProjectTests(unittest.TestCase):
    def setUp(self):
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture",
                                                        CORE_OPERATIONS | {CHARACTER_OPERATION}))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.original = fixture(self.source)
        self.project = Project(self.source)

    def tearDown(self):
        self.temp.cleanup()

    def test_multilayer_batch_all_or_nothing_and_history_guards(self):
        from ffarchitect.games.ffd.project import digest
        source = self.root / "multilayer"
        original = fixture(source, extra_layers=((5, 6, 7, 8),))
        project = Project(source)
        m = project.map("0:0:7")
        options = dict(expected_hash=digest(m.raw), expected_index_hash=m.ref.index_hash)
        self.assertEqual(len(m.offsets), 2)
        for changes in ([(0, 0, 0, 9), (2, 0, 0, 9)],
                        [(0, 0, 0, 9), (1, 9, 0, 9)],
                        [(0, 0, 0, 9), (0, 0, 0, 8)],
                        [(0, 0, 0, 9), (1, 0, 0, 512)]):
            with self.assertRaises(ValueError):
                project.paint_layers(m.ref.key, changes, **options)
            self.assertEqual(project.edits, {})
        changes = [(0, 0, 0, 9), (1, 0, 0, 10)]
        self.assertEqual(project.paint_layers(m.ref.key, changes, **options),
                         [(0, 0, 0, 1, 9), (1, 0, 0, 5, 10)])
        before = dict(project.edits[m.ref.key]["cells"])
        with self.assertRaisesRegex(ValueError, "Tile changed"):
            project.paint_layers(m.ref.key, [(0, 0, 0, 1), (1, 0, 0, 5)],
                                 expected_current={(0, 0, 0): 9, (1, 0, 0): 99}, **options)
        self.assertEqual(project.edits[m.ref.key]["cells"], before)
        project.paint_layers(m.ref.key, [(0, 0, 0, 1), (1, 0, 0, 5)],
                             expected_current={(0, 0, 0): 9, (1, 0, 0): 10}, **options)
        self.assertEqual(project.edits, {})
        self.assertEqual((source / m.ref.filename).read_bytes(), original)

    def test_map_pack_ir_preserves_index_chunks_and_trailing_bytes(self):
        index = bytes.fromhex("de ad be ef 01 01 02 02 02 07 00 03 08 00 02 01 09 00 01") + b"index-tail"
        pack = b"abcdepack-tail"
        ir = decode_map_pack(index, pack, 0)
        self.assertEqual([(c.source_index, c.map_id, c.source_offset, c.data) for c in ir.chunks],
                         [(0, 7, 0, b"abc"), (1, 8, 3, b"de")])
        self.assertEqual(ir.trailing, b"pack-tail")
        self.assertEqual(ir.encode_unchanged(), (index, pack))
        other = decode_map_pack(index, b"Ztail", 1)
        self.assertEqual(other.encode_unchanged(), (index, b"Ztail"))
        with self.assertRaisesRegex(ValueError, "not supported"):
            replace(ir, chunks=(replace(ir.chunks[0], data=b"xbc"), *ir.chunks[1:])).encode_unchanged()
        with self.assertRaisesRegex(ValueError, "not supported"):
            replace(ir, chunks=(replace(ir.chunks[0], map_id=8), *ir.chunks[1:])).encode_unchanged()
        with self.assertRaisesRegex(ValueError, "not supported"):
            replace(ir, chunks=(replace(ir.chunks[0], data=b"ab"),
                                replace(ir.chunks[1], data=b"cde"))).encode_unchanged()
        for bad_index in (b"", index[:7], index[:9], index[:11]):
            with self.assertRaises(ValueError):
                decode_map_pack(bad_index, pack, 0)
        with self.assertRaisesRegex(ValueError, "truncated"):
            decode_map_pack(index, b"abcd", 0)
        for bad_pack_index in (-1, 2, True):
            with self.assertRaises(ValueError):
                decode_map_pack(index, pack, bad_pack_index)

    def test_android_asset_comparison_reports_differences_missing_and_aliases(self):
        left, right = self.root / "compare-left", self.root / "compare-right"
        left.mkdir()
        right.mkdir()
        (left / "msg0.dat").write_bytes(b"same")
        (right / "msg0.msd").write_bytes(b"same")
        (left / "boot_data.dat").write_bytes(b"old")
        (right / "boot_data.dat").write_bytes(b"new")
        (left / "mpkh0.dat").write_bytes(b"index")
        (right / "mpk1_0.dat").write_bytes(b"pack")
        (left / "unrelated.dat").write_bytes(b"ignored")
        compared = {item.asset: item for item in compare_android_sources(left, right)}
        self.assertEqual({key: value.status for key, value in compared.items()},
                         {"boot_data.dat": "different", "mpk1_0.dat": "missing-left",
                          "mpkh0.dat": "missing-right", "msg0": "identical"})
        self.assertEqual(compared["msg0"].left_sha256, compared["msg0"].right_sha256)
        self.assertNotEqual(compared["boot_data.dat"].left_sha256, compared["boot_data.dat"].right_sha256)
        (left / "msg0.msd").write_bytes(b"same")
        with self.assertRaisesRegex(ValueError, "Ambiguous asset msg0"):
            compare_android_sources(left, right)
        (left / "msg0.msd").unlink()
        with self.assertRaisesRegex(ValueError, "Not an asset folder"):
            compare_android_sources(left, self.root / "missing")

    def test_all_map_diagnostics_include_unedited_maps_and_fail_explicitly(self):
        source = self.root / "all-maps"
        fixture(source, packets=[bytes.fromhex("2b 00 00 00 01")])
        extra = self.root / "extra-map"
        fixture(extra, packets=[bytes.fromhex("2b 00 00 00 00")])
        (source / "mpkh1.dat").write_bytes((extra / "mpkh0.dat").read_bytes())
        (source / "mpk1_0.dat").write_bytes((extra / "mpk0_0.dat").read_bytes())
        project = Project(source)
        project.set_command("0:0:7", 0, 0, bytes.fromhex("2b 00 00 00 00"))
        edited = edited_map_findings(project)
        all_findings = all_map_findings(project)
        self.assertEqual([(f["map"], f["event_index"], f["block_index"], f["origin"])
                          for f in all_findings],
                         [("0:0:7", 0, 0, "introduced"), ("1:0:7", 0, 0, "preexisting")])
        self.assertEqual(all_findings[:1], edited)
        destination = self.root / "all-maps-build"
        project.build(destination)
        report = json.loads((destination / "ffarchitect-compatibility.json").read_text(encoding="utf-8"))
        self.assertEqual(report["findings"], all_findings)
        self.assertIn("all indexed maps", report["scope"])
        (source / "mpkh1.dat").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Cannot inspect map 1:0:7"):
            all_map_findings(project)
        with self.assertRaises(ValueError):
            project.build(self.root / "uninspectable-build")
        self.assertFalse((self.root / "uninspectable-build").exists())

    def test_build_report_scans_the_staged_snapshot(self):
        source = self.root / "report-snapshot"
        original = fixture(source, packets=[bytes.fromhex("2b 00 00 00 00")])
        project = Project(source)
        copytree = shutil.copytree

        def copy_then_change_source(*args, **kwargs):
            result = copytree(*args, **kwargs)
            changed = bytearray(original)
            packet_offset, _ = command_offsets(original, 0)[0]
            changed[packet_offset + 4] = 1
            (source / "mpk0_0.dat").write_bytes(changed)
            return result

        destination = self.root / "snapshot-build"
        with patch("ffarchitect.games.ffd.project.shutil.copytree", side_effect=copy_then_change_source):
            project.build(destination)
        report = json.loads((destination / "ffarchitect-compatibility.json").read_text(encoding="utf-8"))
        self.assertEqual([f["code"] for f in report["findings"]], ["event.flash.nonpositive_duration"])
        self.assertEqual((destination / "mpk0_0.dat").read_bytes(), original)
        self.assertNotEqual((source / "mpk0_0.dat").read_bytes(), original)

    def test_story_message_edit_preserves_other_slots_and_trailing_bytes(self):
        source = self.source / "msg0.msd"
        original = message_fixture()
        source.write_bytes(original)
        project = self.project
        self.assertEqual(project.message_record(0, 0), ("Hello", "Hero"))
        project.set_message(0, 0, ("New text\né", "Friend"))
        changed = project.effective_message_file(0)
        before, after = message_slots(original), message_slots(changed)
        self.assertEqual(changed[:before[0][0][0]], original[:before[0][0][0]])
        self.assertEqual(changed[after[0][1][1]:], original[before[0][1][1]:])
        project.set_message(0, 1, ("Second", "Speaker"))
        saved = self.root / "messages.ffarchitect"
        project.save(saved)
        restored = Project.load(saved)
        self.assertEqual(restored.message_record(0, 0), ("New text\né", "Friend"))
        output = self.root / "message-build"
        restored.build(output)
        built = (output / "msg0.msd").read_bytes()
        self.assertEqual(built, restored.effective_message_file(0))
        self.assertEqual(_read_msg_bank({"msg0.msd": built}, 0)[0], "New text\né")
        self.assertEqual(_read_msg_bank({"msg0.msd": built}, 0, 3)[1], "Speaker")
        self.assertTrue(built.endswith(b"trailing"))
        self.assertEqual(source.read_bytes(), original)
        project.set_message(0, 0, ("Hello", "Hero"))
        project.set_message(0, 1, ("slot14", "slot15"))
        self.assertEqual(project.message_edits, {})
        self.assertEqual(project.effective_message_file(0), original)

    def test_story_message_validation_and_source_conflicts(self):
        source = self.source / "msg0.msd"
        source.write_bytes(message_fixture())
        with self.assertRaises(ValueError):
            self.project.set_message(0, 0, ("x\0y", ""))
        with self.assertRaises(ValueError):
            self.project.set_message(0, 0, ("a" * 32768, ""))
        with self.assertRaises(ValueError):
            self.project.set_message(0, 2, ("x", ""))
        self.project.set_message(0, 0, ("Change", "Hero"))
        with self.assertRaisesRegex(ValueError, "changed"):
            self.project.set_message(0, 0, ("other", ""), expected_current=("Hello", "Hero"))
        saved = self.root / "messages.ffarchitect"
        self.project.save(saved)
        source.write_bytes(message_fixture() + b"x")
        with self.assertRaisesRegex(ValueError, "changed"):
            Project.load(saved)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.project.build(self.root / "failed-build")
        self.assertFalse((self.root / "failed-build").exists())
        with self.assertRaises(ValueError):
            message_slots(b"\x00\x01\x00\x02a")

    def test_append_story_record_preserves_existing_records_and_trailing_data(self):
        source = message_fixture()
        slots = [f"language slot {i}" for i in range(12)]
        slots[2:4] = ["A new message é", "A speaker"]
        ident, result = append_story_record(source, slots)
        self.assertEqual(ident, 2)
        self.assertEqual(result[2:len(source) - len(b"trailing")],
                         source[2:-len(b"trailing")])
        self.assertTrue(result.endswith(b"trailing"))
        for index, value in enumerate(slots):
            self.assertEqual(_read_msg_bank({"msg0.msd": result}, 0, index)[ident], value)
        self.assertEqual(len(message_slots(result)), 3)
        for invalid in (slots[:-1], slots[:2] + ["bad\0text"] + slots[3:],
                        slots[:2] + ["x" * 32768] + slots[3:]):
            with self.assertRaises(ValueError):
                append_story_record(source, invalid)
        with self.assertRaises(ValueError):
            append_story_record(b"\x00\x01", slots)
        full = b"\x7f\xff" + b"\x00\x00\x00" * (32767 * 12)
        with self.assertRaisesRegex(ValueError, "count"):
            append_story_record(full, slots)

    def test_event_appearance_conditions_follow_model_and_preserve_other_bytes(self):
        project = self.project
        key = "0:0:7"
        pos = event_offsets(self.original)[0]
        original = self.original[pos + 9:pos + 40]
        conditions = bytes.fromhex("01 01 00 07 01 00 00 00 00 00 01 02 00 03 00 00 00 05 04") + bytes(12)
        project.set_appearance(key, 0, conditions, expected_current=original)
        m = project.map(key)
        effective = project.effective_events(m)
        machine = scheduler.Scheduler(vm_vars.FieldMem(), [], 0, lambda *_: None)
        header = effective[pos:pos + 63]
        self.assertFalse(machine.check_appear(header))
        vm_vars.set_flag(machine.m, 1, 7, True)
        vm_vars.set_variable(machine.m, 2, 3, 5)
        self.assertTrue(machine.check_appear(header))
        vm_vars.set_variable(machine.m, 2, 3, 4)
        self.assertFalse(machine.check_appear(header))
        with self.assertRaises(ValueError):
            project.set_appearance(key, 0, conditions[:1] + b"\x09" + conditions[2:])
        with self.assertRaises(ValueError):
            project.set_appearance(key, 0, conditions[:12] + b"\x00\x20" + conditions[14:])
        with self.assertRaises(ValueError):
            validate_appearance(original, b"\x00\x01" + original[2:])
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_appearance(key, 0, conditions, expected_current=original)
        saved = self.root / "appearance.ffarchitect"
        project.save(saved)
        restored = Project.load(saved)
        output = self.root / "appearance-build"
        restored.build(output)
        built = (output / "mpk0_0.dat").read_bytes()
        self.assertEqual(built[:pos + 9], self.original[:pos + 9])
        self.assertEqual(built[pos + 9:pos + 40], conditions)
        self.assertEqual(built[pos + 40:], self.original[pos + 40:])
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)
        legacy = json.loads(saved.read_text(encoding="utf-8"))
        legacy["version"] = 8
        legacy["edits"][key]["appearance"]["0"] = conditions[:19].hex()
        saved.write_text(json.dumps(legacy), encoding="utf-8")
        self.assertEqual(Project.load(saved).effective_events(m)[pos + 9:pos + 40], conditions)

    def test_character_movement_persistence_validation_and_build(self):
        project, key = self.project, "0:0:7"
        pos = event_offsets(self.original)[0]
        original = (0, 0, 0, 0)
        values = (2, 1, 5, 3)
        project.set_movement(key, 0, values, expected_current=original)
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_movement(key, 0, values, expected_current=original)
        for bad in ((4, 1, 5, 3), (2, 4, 5, 3), (2, 1, 8, 3), (2, 1, 5, 5),
                    (True, 1, 5, 3), (2, 1, 5)):
            with self.assertRaises(ValueError):
                project.set_movement(key, 0, bad)
        non_character = bytearray(self.original)
        non_character[pos + 7] = 1
        with self.assertRaisesRegex(ValueError, "character"):
            validate_movement(non_character, pos, values)
        project.move_event(key, 0, 1, 1)
        saved = self.root / "movement.ffarchitect"
        project.save(saved)
        restored = Project.load(saved)
        output = self.root / "movement-build"
        restored.build(output)
        built = (output / "mpk0_0.dat").read_bytes()
        expected = bytearray(self.original)
        expected[pos + 2:pos + 4] = b"\x01\x01"
        for offset, value in zip((0x35, 0x36, 0x38, 0x3b), values):
            expected[pos + offset] = value
        self.assertEqual(built, expected)
        self.assertEqual(restored.effective_events(restored.map(key)), built)
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)
        legacy = json.loads(saved.read_text(encoding="utf-8"))
        legacy["version"] = 9
        saved.write_text(json.dumps(legacy), encoding="utf-8")
        with self.assertRaises(ValueError):
            Project.load(saved)
        project.set_movement(key, 0, original, expected_current=values)
        self.assertEqual(project.edits[key]["movement"], {})
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_movement(key, 0, values, expected_hash="stale")
        (self.source / "mpk0_0.dat").write_bytes(self.original[:-1] + b"\x56")
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_movement(key, 0, values)

    def test_item_member_and_timer_appearance_conditions(self):
        project, key = self.project, "0:0:7"
        pos = event_offsets(self.original)[0]
        data = bytes(19) + bytes.fromhex("01 00 05 01 00 03 01 00 00 00 1e 00")
        project.set_appearance(key, 0, data)
        header = project.effective_events(project.map(key))[pos:pos + 63]
        world = scheduler.World(items={5: (0, 1)}, party_ids=[3, -1, -1, -1, -1])
        machine = scheduler.Scheduler(vm_vars.FieldMem(), [], 0, lambda *_: None, world)
        machine.m.w32(scheduler.TIMER, 30)
        self.assertTrue(machine.check_appear(header))
        machine.m.w32(scheduler.TIMER, 45)
        self.assertFalse(machine.check_appear(header))
        machine.m.w32(scheduler.TIMER, 30)
        world.items[5] = (0, 0)
        self.assertFalse(machine.check_appear(header))
        world.items[5] = (0, 1)
        world.party_ids[0] = 4
        self.assertFalse(machine.check_appear(header))
        party_zero = bytearray(header)
        party_zero[32:34] = b"\x00\x00"
        self.assertTrue(machine.check_appear(party_zero))
        for offset, value in ((20, b"\x02\x80"), (23, b"\x00\x18"), (30, b"\x06")):
            invalid = bytearray(data)
            invalid[offset:offset + len(value)] = value
            with self.assertRaises(ValueError):
                project.set_appearance(key, 0, bytes(invalid))
        saved = self.root / "other-appearance.ffarchitect"
        project.save(saved)
        restored = Project.load(saved)
        output = self.root / "other-appearance-build"
        restored.build(output)
        built = (output / "mpk0_0.dat").read_bytes()
        self.assertEqual(built[pos + 9:pos + 40], data)
        self.assertEqual(built[:pos + 9], self.original[:pos + 9])
        self.assertEqual(built[pos + 40:], self.original[pos + 40:])
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)

    def test_paint_save_reopen_build_preserves_other_bytes(self):
        m = self.project.map("0:0:7")
        self.assertEqual((m.info["w"], m.info["h"]), (2, 2))
        self.project.paint("0:0:7", 0, 1, 0, 9)
        saved = self.root / "test.ffarchitect"
        self.project.save(saved)
        restored = Project.load(saved)
        self.assertEqual(restored.effective_tile(restored.map("0:0:7"), 0, 1, 0), 9)
        output = self.root / "built"
        restored.build(output)
        edited = (output / "mpk0_0.dat").read_bytes()
        position = m.cell_offset(0, 1, 0)
        self.assertEqual(edited[:position], self.original[:position])
        self.assertEqual(edited[position:position + 2], b"\x09\x00")
        self.assertEqual(edited[position + 2:], self.original[position + 2:])
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)
        self.assertEqual((output / "other.dat").read_bytes(), b"untouched")

    def test_rejects_source_changes_and_existing_output(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        saved = self.root / "test.ffarchitect"
        self.project.save(saved)
        pack = self.source / "mpk0_0.dat"
        pack.write_bytes(self.original[:-1] + b"\x01")
        with self.assertRaisesRegex(ValueError, "changed"):
            Project.load(saved)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.project.build(self.root / "built")
        self.assertFalse((self.root / "built").exists())
        with self.assertRaisesRegex(ValueError, "already exist"):
            self.project.build(self.source)

    def test_interrupted_save_preserves_previous_project_and_cleans_temporary_file(self):
        path = self.root / "project.ffarchitect"
        self.project.save(path)
        original_save = path.read_bytes()
        self.project.paint("0:0:7", 0, 0, 0, 5)
        for target in ("ffarchitect.games.ffd.project.json.dump", "ffarchitect.games.ffd.project.os.replace"):
            with self.subTest(target=target), \
                    patch(target, side_effect=KeyboardInterrupt), \
                    self.assertRaises(KeyboardInterrupt):
                self.project.save(path)
            self.assertEqual(path.read_bytes(), original_save)
            self.assertFalse(list(self.root.glob(".ffarchitect-*.tmp")))
        self.project.save(path)
        self.assertEqual(Project.load(path).effective_tile(self.project.map("0:0:7"), 0, 0, 0), 5)

    def test_interrupted_build_does_not_publish_or_damage_source(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        destination = self.root / "interrupted-build"
        copytree = shutil.copytree

        def copy_then_interrupt(*args, **kwargs):
            copytree(*args, **kwargs)
            raise KeyboardInterrupt

        for target, failure in (("ffarchitect.games.ffd.project.shutil.copytree", copy_then_interrupt),
                                ("ffarchitect.games.ffd.project.publish_directory", KeyboardInterrupt)):
            with self.subTest(target=target), patch(target, side_effect=failure), \
                    self.assertRaises(KeyboardInterrupt):
                self.project.build(destination)
            self.assertFalse(destination.exists())
            self.assertFalse(list(self.root.glob(".ffarchitect-build-*")))
            self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)
        self.project.build(destination)
        self.assertEqual(Project(destination).map("0:0:7").tile(0, 0, 0), 5)

    def test_rejects_invalid_edits_and_source_nested_output(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.project.paint("0:0:7", 0, 2, 0, 1)
        with self.assertRaisesRegex(ValueError, "no tileset"):
            self.project.paint("0:0:7", 0, 0, 0, 0x101)
        with self.assertRaisesRegex(ValueError, "separate"):
            self.project.build(self.source / "build")
        with self.assertRaisesRegex(ValueError, "outside"):
            self.project.save(self.source / "project.ffarchitect")

    def test_painting_original_removes_edit(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        self.project.paint("0:0:7", 0, 0, 0, 1)
        self.assertEqual(self.project.edits, {})

    def test_truncated_index_is_rejected(self):
        index = self.source / "mpkh0.dat"
        index.write_bytes(index.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "Truncated records"):
            Project(self.source)

    def test_map_name_ids_use_each_chunk_header_and_signed_values(self):
        raw = bytearray(self.original)
        raw[6:8] = (-2).to_bytes(2, "big", signed=True)
        (self.source / "mpk0_0.dat").write_bytes(raw)
        self.assertEqual(self.project.map_name_ids(), {"0:0:7": -2})

    def test_changed_index_is_rejected_before_build(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        index = self.source / "mpkh0.dat"
        index.write_bytes(index.read_bytes() + b"\x00")
        with self.assertRaisesRegex(ValueError, "index changed"):
            self.project.map("0:0:7")
        with self.assertRaisesRegex(ValueError, "index changed"):
            self.project.paint("0:0:7", 0, 0, 0, 6)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.project.build(self.root / "built")
        self.assertFalse((self.root / "built").exists())

    def test_move_event_round_trip_preserves_scripts_and_tile_edits(self):
        key = "0:0:7"
        original = parse_android_event_pack(self.original)
        self.assertIsNone(original["parse_error"])
        self.project.paint(key, 0, 0, 1, 9)
        self.project.move_event(key, 0, 1, 1)
        project_file = self.root / "events.ffarchitect"
        self.project.save(project_file)
        restored = Project.load(project_file)
        output = self.root / "built"
        restored.build(output)
        raw = (output / "mpk0_0.dat").read_bytes()
        parsed = parse_android_event_pack(raw)
        self.assertIsNone(parsed["parse_error"])
        self.assertEqual(tuple(parsed["events"][0]["header"][2:4]), (1, 1))
        self.assertEqual(parsed["events"][0]["scripts"], original["events"][0]["scripts"])
        offset = event_offsets(self.original)[0]
        self.assertEqual(raw[offset:offset + 2], self.original[offset:offset + 2])
        self.assertEqual(raw[offset + 4:], self.original[offset + 4:])
        self.assertEqual(Project(output).map(key).tile(0, 0, 1), 9)
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)

    def test_event_sprite_save_reopen_build_and_validation(self):
        project, key = self.project, "0:0:7"
        project.set_event_sprite(key, 0, 25, 2, expected_current=(0, 0))
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_event_sprite(key, 0, 30, 0, expected_current=(0, 0))
        for model, variant in ((-1, 0), (32768, 0), (1, 256), (True, 0)):
            with self.assertRaises(ValueError):
                project.set_event_sprite(key, 0, model, variant)
        project.move_event(key, 0, 1, 1)
        path = self.root / "sprite.ffarchitect"
        project.save(path)
        restored = Project.load(path)
        effective = parse_android_event_pack(restored.effective_events(restored.map(key)))["events"][0]
        self.assertEqual((effective["chara_img"], effective["chara_var"]), (25, 2))
        output = self.root / "sprite-build"
        restored.build(output)
        built = (output / "mpk0_0.dat").read_bytes()
        pos = event_offsets(self.original)[0]
        expected = bytearray(self.original)
        expected[pos + 2:pos + 4] = b"\x01\x01"
        expected[pos + 0x2b:pos + 0x2e] = b"\x00\x19\x02"
        self.assertEqual(built, expected)
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)
        restored.set_event_sprite(key, 0, 0, 0)
        self.assertFalse(restored.edits[key]["sprites"])
        data = json.loads(path.read_text(encoding="utf-8"))
        data["version"] = 5
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "sprite edits"):
            Project.load(path)
        data["version"] = 6
        data["edits"][key]["sprites"]["0"] = [True, 2]
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            Project.load(path)
        raw = bytearray(self.original)
        raw[pos + 7] = 1
        (self.source / "mpk0_0.dat").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "character events"):
            Project(self.source).set_event_sprite(key, 0, 25, 2)

    def test_command_edits_round_trip_and_preserve_every_other_byte(self):
        packets = [bytes.fromhex(s) for s in (
            "00 00 05 a1 ff fe c2 d3", "04 80 00 03 00 0c 00 01",
            "32 00 14", "68 09 02 04 03 00 ff 03", "ee aa bb", "57")]
        source = self.root / "commands"
        original = fixture(source, packets=packets)
        project = Project(source)
        key = "0:0:7"
        changes = [
            {"Message ID (signed)": -12},
            {"Switch action": 2},
            {"Frames": 300},
            {"Movement step 1": 3, "Movement step 3": 8},
        ]
        replacements = [update_fields(packet, values) for packet, values in zip(packets, changes)]
        for i, replacement in enumerate(replacements):
            project.set_command(key, 0, i, replacement)
        project.move_event(key, 0, 1, 1)
        project.paint(key, 0, 0, 0, 8)
        saved = self.root / "commands.ffarchitect"
        project.save(saved)
        project = Project.load(saved)
        effective = parse_android_event_pack(project.effective_events(project.map(key)))
        self.assertEqual(effective["events"][0]["scripts"], replacements + packets[4:])
        output = self.root / "command-build"
        project.build(output)
        built = (output / "mpk0_0.dat").read_bytes()
        expected = bytearray(original)
        pos = event_offsets(original)[0]
        expected[pos + 2:pos + 4] = b"\x01\x01"
        tilepos = project.map(key).cell_offset(0, 0, 0)
        expected[tilepos:tilepos + 2] = b"\x08\x00"
        offset = pos + 0x41
        for packet in replacements:
            length = expected[offset]
            expected[offset + 1:offset + 1 + length] = packet
            offset += 1 + length
        self.assertEqual(built, expected)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)
        for i, packet in enumerate(packets[:4]):
            project.set_command(key, 0, i, packet)
        self.assertFalse(project.edits[key]["commands"])

    def test_command_rejects_protected_fields_lengths_and_stale_inputs(self):
        packets = [bytes.fromhex(s) for s in (
            "00 00 01 77 00 02 33 44", "04 01 00 03 00 04 00 01",
            "32 00 02", "68 01 02 03 02 00 fe", "ff 01",
            "32 00", "68 01 02 03 02 00")]
        source = self.root / "negative-commands"
        fixture(source, packets=packets)
        project = Project(source)
        key = "0:0:7"
        self.assertFalse(command_fields(packets[1]))
        self.assertFalse(command_fields(packets[4]))
        self.assertFalse(command_fields(packets[5]))
        self.assertFalse(command_fields(packets[6]))
        for index, replacement in ((0, packets[0][:-1]), (0, packets[0][:3] + b"\x00" + packets[0][4:]),
                                   (1, packets[1][:-1] + b"\x02"), (4, b"\xff\x02"),
                                   (3, packets[3][:-1] + b"\x00")):
            with self.subTest(index=index), self.assertRaises(ValueError):
                project.set_command(key, 0, index, replacement)
        for value in (-1, 32768, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                update_fields(packets[2], {"Frames": value})
        with self.assertRaises(ValueError):
            update_fields(packets[3], {"Movement step 2": 1})
        with self.assertRaises(ValueError):
            update_fields(packets[3], {"Movement step 1": 0x7f})
        with self.assertRaises(ValueError):
            project.set_command(key, 0, 20, packets[2])
        changed = update_fields(packets[2], {"Frames": 10})
        project.set_command(key, 0, 2, changed, expected_current=packets[2])
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_command(key, 0, 2, packets[2], expected_current=packets[2])
        saved = self.root / "invalid-command.ffarchitect"
        project.save(saved)
        data = json.loads(saved.read_text(encoding="utf-8"))
        data["edits"][key]["commands"]["0:2"] = "32000100"
        saved.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            Project.load(saved)
        data["edits"][key]["commands"]["0:2"] = changed.hex()
        data["version"] = 3
        saved.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid command edits"):
            Project.load(saved)
        pack = source / "mpk0_0.dat"
        raw = bytearray(pack.read_bytes())
        raw[-1] ^= 1
        pack.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "changed"):
            project.set_command(key, 0, 2, packets[2])
        with self.assertRaisesRegex(ValueError, "changed"):
            project.build(self.root / "stale-command-build")
        self.assertFalse((self.root / "stale-command-build").exists())

    def test_command_clipboard_requires_matching_protected_layout(self):
        source=bytes.fromhex("32 00 0c")
        destination=bytes.fromhex("32 00 02")
        values=clipboard_operands(source,destination)
        self.assertEqual(values,{"Frames":12})
        self.assertEqual(update_fields(destination,values),source)
        for a,b in (
            ("32 00 01","35 00 00 01"),
            ("32 ff ff","32 00 02"),
            ("ee 01","ee 01"),
            ("2a 01 02 03 04 05 06 00 0a 01","2a 01 03 03 04 05 06 00 0a 01"),
            ("68 01 02 00 02 40 ff","68 01 02 00 02 40 fe"),
        ):
            with self.subTest(a=a,b=b), self.assertRaises(ValueError):
                clipboard_operands(bytes.fromhex(a),bytes.fromhex(b))

    def test_command_layout_boundaries_and_original_values(self):
        self.assertEqual(dict(WALK)[0], "Walk up")
        self.assertEqual(dict(WALK)[1], "Walk down")
        wait = bytes.fromhex("32 ff ff")
        changed = update_fields(wait, {"Frames": 3})
        validate_change(wait, changed)
        validate_change(wait, wait)
        with self.assertRaises(ValueError):
            validate_change(bytes.fromhex("32 00 01"), wait)
        for raw, field, value in (
            ("3b 00 01 00 00 03", "Message ID (signed)", 8),
            ("2a 01 02 03 04 05 06 00 0a 01", "Fade duration (frames)", 24),
            ("34 00 01 00 05", "Music fade duration (frames)", 8),
            ("35 00 00 01", "Audio ID", 7),
            ("36 00 00 01", "Audio ID", 7),
            ("75 00 00 01", "Audio ID", 7),
        ):
            packet = bytes.fromhex(raw)
            changed_packet = update_fields(packet, {field: value})
            validate_change(packet, changed_packet)
        # Indirect forms (any non-zero byte 1) name a bank-2 work variable (FFOracle layouts, ARM flow).
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("35 01 00 01"))], ["Audio ID variable"])
        self.assertEqual(update_fields(bytes.fromhex("36 01 00 05"), {"Audio ID variable": 31}),
                         bytes.fromhex("36 01 00 1f"))
        with self.assertRaises(ValueError):
            update_fields(bytes.fromhex("75 01 00 05"), {"Audio ID variable": 32})
        indirect_switch = bytes.fromhex("04 06 00 00 00 06 00 03")
        self.assertEqual([f.name for f in command_fields(indirect_switch)],
                         ["Switch number variable", "Switch action variable"])
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("04 02 00 03 00 0c 00 01"))],
                         ["Switch number variable", "Switch action"])
        self.assertFalse(command_fields(bytes.fromhex("04 01 00 03 00 0c 00 01")))   # bank variable
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("68 06 04 00 00"))], ["Actor event ID"])
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("68 0c 04 04 01 86"))],
                         ["Actor event ID variable"])
        with self.assertRaises(ValueError):
            update_fields(bytes.fromhex("35 00 00 01"), {"Audio ID": 100})
        for switch in ("04 00 00 06 00 00 00 01", "04 00 00 03 ff ff 00 01",
                       "04 00 00 03 00 00 00 03"):
            self.assertFalse(command_fields(bytes.fromhex(switch)))
        self.assertEqual(len(command_fields(bytes([0x68, 0, 0, 0, 32]) + bytes(32))), 33)
        self.assertFalse(command_fields(bytes([0x68, 0, 0, 0, 33]) + bytes(33)))
        source = self.root / "negative-wait"
        fixture(source, packets=[wait])
        project = Project(source)
        project.set_command("0:0:7", 0, 0, changed)
        project.set_command("0:0:7", 0, 0, wait)
        self.assertEqual(project.edits, {})

    def test_expanded_route_actions_preserve_unrecognized_steps(self):
        packet = bytes.fromhex("68 09 02 04 05 00 20 89 30 ff")
        replacements = {"Movement step 1": 4, "Movement step 2": 0x2d,
                        "Movement step 3": 0x45}
        changed = update_fields(packet, replacements)
        self.assertEqual(changed, bytes.fromhex("68 09 02 04 05 04 2d 45 30 ff"))
        validate_change(packet, changed)
        for name in ("Movement step 4", "Movement step 5"):
            with self.assertRaises(ValueError):
                update_fields(packet, {name: 0})
        with self.assertRaises(ValueError):
            update_fields(packet, {"Movement step 1": 0x30})
        source = self.root / "route-actions"
        fixture(source, packets=[packet])
        project = Project(source)
        project.set_command("0:0:7", 0, 0, changed)
        saved = self.root / "route-actions.ffarchitect"
        project.save(saved)
        project = Project.load(saved)
        output = self.root / "route-actions-build"
        project.build(output)
        built = parse_android_event_pack((output / "mpk0_0.dat").read_bytes())
        self.assertEqual(built["events"][0]["scripts"], [changed])

    def test_button_wait_fields_follow_scheduler_and_preserve_bank(self):
        packet = bytes.fromhex("67 02 00 04 81")
        changed = update_fields(packet, {"Destination variable": 7, "Accepted buttons": 0x84})
        frame = [0] * 20
        memory = vm_vars.FieldMem()
        flow_ops.run_flow_op(memory, changed, frame, [])
        self.assertEqual(frame[11:14], [1, 2, 0x02000784])
        machine = scheduler.Scheduler(memory, [], 0, lambda *_: None)
        machine.triggers.append((2, 0x85))
        wait = [0, 2, frame[13]]
        self.assertEqual(machine.move_wait(wait), 0)
        self.assertEqual(vm_vars.get_variable(memory, 2, 7), 0x84)
        self.assertEqual(changed[1], packet[1])
        for value in (0, 256, True):
            with self.assertRaises(ValueError):
                update_fields(packet, {"Accepted buttons": value})
        with self.assertRaises(ValueError):
            update_fields(packet, {"Destination variable": 32})
        with self.assertRaises(ValueError):
            validate_change(packet, changed[:1] + b"\x03" + changed[2:])
        self.assertNotIn("Destination variable", [f.name for f in command_fields(bytes.fromhex("67 ff 00 00 01"))])
        self.assertFalse(command_fields(bytes.fromhex("67 02 00")))
        source = self.root / "key-wait"
        fixture(source, packets=[packet])
        project = Project(source)
        project.set_command("0:0:7", 0, 0, changed)
        saved = self.root / "key-wait.ffarchitect"
        project.save(saved)
        project = Project.load(saved)
        output = self.root / "key-wait-build"
        project.build(output)
        built = parse_android_event_pack((output / "mpk0_0.dat").read_bytes())
        self.assertEqual(built["events"][0]["scripts"], [changed])

    def test_button_wait_destination_diagnostics_follow_reference_banks(self):
        counts = (128, 80, 32, 24, 8)
        packet = lambda bank, index, mask=1: bytes((0x67, bank)) + index.to_bytes(2, "big") + bytes((mask,))
        for bank, count in enumerate(counts):
            with self.subTest(bank=bank):
                self.assertEqual(command_findings(packet(bank, count - 1)), ())
                self.assertEqual(command_findings(packet(bank, count))[0].code,
                                 "event.key_wait.variable_outside_bank")
        for index in (0, 2, 3, 5, 6, 7):
            self.assertEqual(command_findings(packet(5, index)), ())
        for bank, index in ((5, 1), (5, 4), (5, 8), (6, 0), (255, 0)):
            self.assertEqual(command_findings(packet(bank, index))[0].code,
                             "event.key_wait.variable_not_writable")
        self.assertEqual([f.code for f in command_findings(packet(2, 32, 0))],
                         ["event.key_wait.empty_mask", "event.key_wait.variable_outside_bank"])
        self.assertEqual([f.code for f in introduced_command_findings(packet(2, 31), packet(2, 32))],
                         ["event.key_wait.variable_outside_bank"])
        self.assertEqual(introduced_command_findings(packet(2, 32), packet(2, 33)), ())
        memory = vm_vars.FieldMem(gc={vm_vars.GC_LANG: 9})
        frame = [0] * 20
        flow_ops.run_flow_op(memory, packet(5, 4), frame, [])
        machine = scheduler.Scheduler(memory, [], 0, lambda *_: None)
        machine.triggers.append((2, 1))
        self.assertEqual(machine.move_wait([0, 2, frame[13]]), 0)
        self.assertEqual(memory.gc[vm_vars.GC_LANG], 9)
        source = self.root / "bad-wait-destination"
        original = fixture(source, packets=[packet(5, 4), packet(2, 32, 0)])
        project = Project(source)
        findings = all_map_findings(project)
        self.assertEqual([(f["block_index"], f["code"], f["origin"]) for f in findings],
                         [(0, "event.key_wait.variable_not_writable", "preexisting"),
                          (1, "event.key_wait.empty_mask", "preexisting"),
                          (1, "event.key_wait.variable_outside_bank", "preexisting")])
        output = self.root / "bad-wait-report"
        project.build(output)
        report = json.loads((output / "ffarchitect-compatibility.json").read_text(encoding="utf-8"))
        self.assertEqual(report["findings"], findings)
        self.assertEqual((output / "mpk0_0.dat").read_bytes(), original)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)

    def test_fade_and_flash_controls_follow_flow_model(self):
        memory = vm_vars.FieldMem()
        frame, hooks = [0] * 20, []
        fade = bytes.fromhex("2a 00 07 01 02 03 04 00 03 01")
        changed = update_fields(fade, {"Direction": 1})
        flow_ops.run_flow_op(memory, changed, frame, hooks)
        self.assertEqual(hooks, [("FieldClass::SetFade", 1, 7, 0x01020304, 3)])
        self.assertEqual(changed[2:], fade[2:])
        flash = bytes.fromhex("2b 01 02 03 04")
        changed_flash = update_fields(flash, {"Duration (two frames per unit)": 6})
        flow_ops.run_flow_op(memory, changed_flash, frame, [])
        self.assertEqual(memory.r32(flow_ops.BG_FRAMES), 12)
        music = bytes.fromhex("34 05 00 00 0a")
        changed_music = update_fields(music, {"Wait for music fade": 1})
        frame = [0] * 20
        flow_ops.run_flow_op(memory, changed_music, frame, [])
        self.assertEqual(frame[11:14], [1, 11, 10])
        self.assertEqual(changed_music[1], music[1])
        validate_change(fade, changed)
        validate_change(music, changed_music)
        with self.assertRaises(ValueError):
            update_fields(fade, {"Direction": 2})

    def test_semantic_diagnostics_and_report_preserve_legacy_values(self):
        fade = bytes.fromhex("2a 00 00 00 00 00 ff 00 01 01")
        flash = bytes.fromhex("2b 00 00 00 00")
        divide = struct.pack(">BBBhhhhhi", 3, 9, 0, 2, 3, 4, 0, 0, 0)
        self.assertEqual(command_findings(divide)[0].code, "event.variable.zero_divisor")
        indirect = bytearray(divide)
        indirect[2] = 0x20
        self.assertEqual(command_findings(indirect), ())
        self.assertEqual(command_findings(bytes.fromhex("67 02 00 00 00"))[0].code,
                         "event.key_wait.empty_mask")
        source = self.root / "diagnostics"
        fixture(source, packets=[fade, flash, divide])
        project = Project(source)
        changed = update_fields(fade, {"Fade duration (frames)": 0})
        project.set_command("0:0:7", 0, 0, changed)
        self.assertEqual(len(introduced_command_findings(fade, changed)), 1)
        findings = edited_map_findings(project)
        self.assertEqual([(f["block_index"], f["origin"]) for f in findings],
                         [(0, "introduced"), (1, "preexisting"), (2, "preexisting")])
        saved = self.root / "diagnostics.ffarchitect"
        project.save(saved)
        restored = Project.load(saved)
        output = self.root / "diagnostics-build"
        restored.build(output)
        report = json.loads((output / "ffarchitect-compatibility.json").read_text(encoding="utf-8"))
        self.assertEqual(report["compatibility"], "unknown")
        self.assertEqual(report["findings"], findings)
        self.assertEqual(report["changed_files"][0]["file"], "mpk0_0.dat")
        self.assertEqual(parse_android_event_pack((output / "mpk0_0.dat").read_bytes())["events"][0]["scripts"],
                         [changed, flash, divide])
        self.assertFalse((source / "ffarchitect-compatibility.json").exists())

    def test_build_report_collision_fails_without_output(self):
        (self.source / "ffarchitect-compatibility.json").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "already contains"):
            self.project.build(self.root / "failed-report-build")
        self.assertFalse((self.root / "failed-report-build").exists())
        self.assertEqual((self.source / "ffarchitect-compatibility.json").read_text(encoding="utf-8"), "keep")

    def test_build_destination_created_during_build_is_not_replaced(self):
        destination = self.root / "raced-build"
        def race(staged, output):
            output.mkdir()
            publish_directory(staged, output)
        with patch("ffarchitect.games.ffd.project.publish_directory", side_effect=race):
            with self.assertRaises(OSError):
                self.project.build(destination)
        self.assertTrue(destination.is_dir())
        self.assertEqual(list(destination.iterdir()), [])
        self.assertFalse(any(self.root.glob(".ffarchitect-build-*")))

    def test_edited_appearance_reports_known_ffseraph_discrepancies(self):
        project = self.project
        conditions = bytearray(31)
        conditions[19:22] = b"\x01\x00\x02"
        conditions[22:25] = b"\x01\x00\x00"
        conditions[25:31] = b"\x01\x00\x00\x00\x1e\x01"
        project.set_appearance("0:0:7", 0, bytes(conditions))
        findings = edited_map_findings(project)
        self.assertEqual({f["code"] for f in findings},
                         {"ffseraph.appearance.item", "ffseraph.appearance.timer",
                          "ffseraph.appearance.member_zero"})
        self.assertTrue(all(f["origin"] == "introduced" and f["block_index"] is None for f in findings))

    def test_unverified_source_is_inspection_only_and_legacy_edits_load(self):
        project = self.project
        project.paint("0:0:7", 0, 0, 0, 9)
        saved = self.root / "legacy-read-only.ffarchitect"
        project.save(saved)
        unknown = AndroidAssessment(None, False, "Unverified Android release; inspection only")
        with patch("ffarchitect.games.ffd.project.assess_android", return_value=unknown):
            restored = Project.load(saved)
            self.assertEqual(restored.effective_tile(restored.map("0:0:7"), 0, 0, 0), 9)
            calls = (
                lambda: restored.paint("0:0:7", 0, 0, 0, 3),
                lambda: restored.paint_many("0:0:7", 0, [(0, 0, 3)]),
                lambda: restored.fill("0:0:7", 0, 0, 0, 3),
                lambda: restored.move_event("0:0:7", 0, 1, 1),
                lambda: restored.set_trigger("0:0:7", 0, 2),
                lambda: restored.set_command("0:0:7", 0, 0, b"\x57"),
                lambda: restored.set_event_sprite("0:0:7", 0, 1, 0),
                lambda: restored.set_appearance("0:0:7", 0, bytes(31)),
                lambda: restored.set_movement("0:0:7", 0, (1, 1, 1, 1)),
                lambda: restored.set_database_values("items", 1, {}),
                lambda: restored.set_message(0, 0, ("x", "y")),
                lambda: restored.load_database_edits({}, 10),
                lambda: restored.load_message_edits({}, 10),
                lambda: restored.build(self.root / "unknown-build"),
            )
            for operation in calls:
                with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, "inspection only"):
                    operation()
            self.assertFalse((self.root / "unknown-build").exists())
            restored.save(self.root / "inspection-copy.ffarchitect")
            self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)

    def test_default_assessment_never_recognizes_source_by_filename(self):
        assessment = assess_android(self.source)
        self.assertIsNone(assessment.release_id)
        self.assertFalse(assessment.writable)
        with patch("ffarchitect.games.ffd.project.assess_android", side_effect=assess_android):
            unknown = Project(self.source)
            self.assertEqual(unknown.map("0:0:7").raw, self.original)
            with self.assertRaisesRegex(ValueError, "inspection only"):
                unknown.paint("0:0:7", 0, 0, 0, 9)

    def test_release_profiles_share_operations_and_keep_ids(self):
        from ffarchitect import android_versions as av
        source = self.root / "profile-120"
        fixture(source)
        files = _comparison_files(source)
        signature = _core_fingerprint(files)
        self.assertEqual(av.release_profiles()[av.ANDROID_119_CORE_SHA256][0], "android-1.1.9-119-ffdeus-core")
        self.assertEqual(len(av.OBSERVED_RELEASES), 2)
        self.assertEqual({r.application_version for r in av.OBSERVED_RELEASES}, {"1.1.9", "1.2.0"})
        self.assertEqual(len(set(av.release_profiles())), 2)
        self.assertIn(av.ANDROID_119_OBB_SHA256, av.AUTHORIZED_OBB_SHA256)
        self.assertIn(av.ANDROID_120_OBB_SHA256, av.AUTHORIZED_OBB_SHA256)
        with patch("ffarchitect.games.ffd.android_versions.ANDROID_120_CORE_SHA256", signature), \
                patch("ffarchitect.games.ffd.android_versions.ANDROID_119_CORE_COUNT", len(files)):
            assessment = assess_android(source)
        self.assertEqual(assessment.release_id, "android-1.2.0-core")
        self.assertTrue(assessment.writable)
        self.assertEqual(assessment.operations, CORE_OPERATIONS)
        self.assertIn("1.2.0", assessment.reason)
        self.assertIn("character editing is disabled", assessment.reason)

    def test_exact_core_profile_rechecks_source_and_staged_copy(self):
        source = self.root / "profile"
        fixture(source)
        (source / "msg0.msd").write_bytes(b"synthetic message bytes")
        files = _comparison_files(source)
        signature = _core_fingerprint(files)
        with patch("ffarchitect.games.ffd.android_versions.ANDROID_119_CORE_SHA256", signature), \
                patch("ffarchitect.games.ffd.android_versions.ANDROID_119_CORE_COUNT", len(files)), \
                patch("ffarchitect.games.ffd.project.assess_android", side_effect=assess_android):
            project = Project(source)
            self.assertTrue(project.android.writable)
            project.paint("0:0:7", 0, 0, 0, 5)
            message = source / "msg0.msd"
            message.rename(source / "msg0.dat")
            self.assertTrue(assess_android(source).writable)
            (source / "msg0.dat").rename(message)
            message.write_bytes(b"changed")
            self.assertFalse(assess_android(source).writable)
            with self.assertRaisesRegex(ValueError, "inspection only"):
                project.paint("0:0:7", 0, 1, 0, 5)
            message.write_bytes(b"synthetic message bytes")
            (source / "msg0.dat").write_bytes(message.read_bytes())
            self.assertIn("Ambiguous", assess_android(source).reason)
            (source / "msg0.dat").unlink()
            copytree = shutil.copytree

            def mutate_staged(*args, **kwargs):
                result = copytree(*args, **kwargs)
                path = Path(result) / "msg0.msd"
                path.write_bytes(b"changed")
                return result

            destination = self.root / "profile-build"
            with patch("ffarchitect.games.ffd.project.shutil.copytree", side_effect=mutate_staged):
                with self.assertRaisesRegex(ValueError, "Copied Android source assessment"):
                    project.build(destination)
            self.assertFalse(destination.exists())
            self.assertEqual((source / "mpk0_0.dat").read_bytes(), self.original)

    def test_project_format_rejects_boolean_and_fractional_versions(self):
        path = self.root / "malformed-version.ffarchitect"
        for value in (True, 1.0, "1"):
            path.write_text(json.dumps({"format": "ffarchitect", "version": value,
                                        "source": str(self.source), "edits": {}}), encoding="utf-8")
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Unsupported"):
                Project.load(path)

    def test_lossless_event_map_ir_preserves_unknown_packets_and_trailing_data(self):
        source = self.root / "ir-source"
        raw = bytearray(fixture(source, packets=[b"", b"\xee\x00\xff", b"\x57"]))
        start = int.from_bytes(raw[:4], "big") + 4
        raw[start] = 2
        second_header = bytearray(63)
        second_header[:2] = b"\x01\x34"
        second_header[40:43] = b"\xa1\xb2\xc3"
        raw.extend(second_header + b"\x00\x02\x01\x57\x02\xff\xfe" + b"\xde\xad\xbe\xef")
        raw = bytes(raw)
        ir = decode_event_map(raw)
        reference = parse_android_event_pack(raw)
        self.assertIsNone(reference["parse_error"])
        self.assertEqual(len(ir.events), 2)
        self.assertEqual([e.header for e in ir.events], [e["header"] for e in reference["events"]])
        self.assertEqual([[p.data for p in e.packets] for e in ir.events],
                         [e["scripts"] for e in reference["events"]])
        self.assertEqual(ir.trailing, b"\xde\xad\xbe\xef")
        self.assertEqual(ir.encode_unchanged(), raw)
        self.assertEqual(raw[ir.events[1].source_offset:ir.events[1].source_offset + 63], bytes(second_header))
        for event in ir.events:
            for packet in event.packets:
                self.assertEqual(raw[packet.source_offset:packet.source_offset + len(packet.data)], packet.data)
        modified = replace(ir.events[0].packets[1], data=b"\xee\x01\xff")
        event = replace(ir.events[0], packets=(ir.events[0].packets[0], modified, ir.events[0].packets[2]))
        with self.assertRaisesRegex(ValueError, "Structural edits"):
            replace(ir, events=(event, ir.events[1])).encode_unchanged()

    def test_event_map_ir_rejects_truncation_and_inspects_legacy_edits(self):
        raw = self.original
        for bad in (b"", b"\x00\x00\x01\x00\x00", raw[:-1], raw[:event_offsets(raw)[0] + 63]):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                decode_event_map(bad)
        self.project.move_event("0:0:7", 0, 1, 1)
        saved = self.root / "ir-project.ffarchitect"
        self.project.save(saved)
        unknown = AndroidAssessment(None, False, "Unverified Android release; inspection only")
        with patch("ffarchitect.games.ffd.project.assess_android", return_value=unknown):
            project = Project.load(saved)
            ir = project.inspect_event_map("0:0:7")
            self.assertEqual(ir.events[0].header[2:4], b"\x01\x01")
            self.assertEqual(ir.encode_unchanged(), project.effective_events(project.map("0:0:7")))

    def test_local_branch_references_match_fforacle_models(self):
        memory = vm_vars.FieldMem()
        frame = [0] * 20
        jump = bytes.fromhex("3f ff fe")
        vm_ops.run_vm_op(memory, jump, frame, {})
        self.assertEqual(local_branch_references(jump)[0].destination_block, frame[5])
        random_jump = bytes.fromhex("40 02 00 04 00 09")
        vm_ops.run_vm_op(memory, random_jump, frame, {}, rand=lambda n: 1)
        self.assertEqual([r.destination_block for r in local_branch_references(random_jump)], [4, frame[5]])
        condition = bytearray(26)
        condition[0], condition[3], condition[13] = 0x3d, 9, 9
        condition[21] = 1
        condition[24:26] = b"\xff\xfd"
        self.assertEqual(local_branch_references(bytes(condition))[0].destination_block,
                         vm_vars.script_if(memory, bytes(condition)))
        for packet in (bytes.fromhex("3b 00 01 00 00 07"),
                       bytes.fromhex("3c 00 02 00 03 00 04 00 05 ff fe")):
            dialog = dialog_ops.Dialog()
            dialog_ops.run_dialog_op(memory, packet, frame, dialog)
            targets = [ref.destination_block for ref in local_branch_references(packet)]
            calls = [hook[3] for hook in dialog.hooks if hook[0] == "FieldClass::SetDivergeParam"]
            if packet[0] == 0x3b:
                self.assertEqual(targets, calls[1:2])
            else:
                self.assertEqual(targets, calls[:-1])
        for packet in (b"", b"\xee\x00\x02", b"\x3f\x00", b"\x40\x00",
                       b"\x40\x02\x00\x01", b"\x3c\x00\x01"):
            self.assertEqual(local_branch_references(packet), ())

    def test_incoming_branches_report_only_explicit_recognized_references(self):
        packets = (bytes.fromhex("3f 00 02"), bytes.fromhex("40 03 00 02 00 02 ff ff"),
                   bytes.fromhex("57"), bytes.fromhex("3f 00"))
        refs = incoming_local_branches(packets, 2)
        self.assertEqual([(r.source_block, r.reference.kind, r.reference.operand_offset) for r in refs],
                         [(0, "jump", 1), (1, "random choice", 2), (1, "random choice", 4)])
        self.assertEqual(incoming_local_branches(packets, 0), ())
        self.assertEqual(incoming_local_branches(packets, -1)[0].source_block, 1)

    def test_reference_census_cli_reports_partial_counts_and_fails_on_bad_map(self):
        source = self.root / "census"
        fixture(source, packets=[bytes.fromhex("3f 00 01"), bytes.fromhex("3b 00 00 00 00 02"),
                                 bytes.fromhex("3c 00 01 00 01 00 03"),
                                 bytes.fromhex("66 00 01 00 02 00 03"),
                                 bytes.fromhex("66 00 02 00 02 00 03"), b"\x66", b""])
        project = Project(source)
        report = reference_census(project)
        counts = report["counts"]
        self.assertEqual(report["format"], "ffarchitect-event-reference-census/1")
        self.assertEqual((counts["maps"], counts["events"], counts["packets"], counts["empty_packets"]),
                         (1, 1, 7, 1))
        self.assertEqual((counts["explicit_local_branch_operands"], counts["choice_0x3b_packets"],
                          counts["choice_0x3c_packets"]), (3, 1, 1))
        self.assertEqual((counts["call_direct_event"], counts["call_indirect_event"],
                          counts["call_direct_block"], counts["call_indirect_block"],
                          counts["call_unrecognized_layout"]), (1, 1, 1, 1, 1))
        result = subprocess.run([sys.executable, str(ROOT / "architect.py"), "--reference-census", str(source)],
                                cwd=ROOT, capture_output=True, text=True, check=True)
        cli_report = json.loads(result.stdout)
        self.assertEqual(cli_report["counts"], counts)
        self.assertEqual(cli_report["indexed_map_snapshot_sha256"], report["indexed_map_snapshot_sha256"])
        self.assertEqual(len(cli_report["indexed_map_snapshot_sha256"]), 64)
        data = bytearray((source / "mpk0_0.dat").read_bytes())
        data[project.map("0:0:7").cell_offset(0, 0, 0)] = 9
        (source / "mpk0_0.dat").write_bytes(data)
        self.assertNotEqual(reference_census(project)["indexed_map_snapshot_sha256"],
                            report["indexed_map_snapshot_sha256"])
        (source / "mpk0_0.dat").write_bytes(b"short")
        with self.assertRaisesRegex(ValueError, "Cannot inspect map 0:0:7"):
            reference_census(project)
        result = subprocess.run([sys.executable, str(ROOT / "architect.py"), "--reference-census", str(source)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("Reference census failed:", result.stderr)

    def test_event_call_operands_match_fforacle_for_direct_and_indirect_values(self):
        for mask in (0, 1, 2, 3, 0x83):
            with self.subTest(mask=mask):
                packet = bytes((0x66, 0x75, mask, 0, 2, 0, 3))
                call = event_call(packet)
                self.assertEqual((call.event.operand_offset, call.start_block.operand_offset), (3, 5))
                self.assertEqual((call.event.value, call.start_block.value), (2, 3))
                self.assertEqual((call.event.indirect, call.start_block.indirect),
                                 (bool(mask & 1), bool(mask & 2)))
                memory = vm_vars.FieldMem()
                vm_vars.set_variable(memory, 2, 2, 31)
                vm_vars.set_variable(memory, 2, 3, 42)
                frame, hooks = [0] * 20, []
                flow_ops.run_flow_op(memory, packet, frame, hooks, event_index=lambda event: event + 100)
                expected_event = 31 if call.event.indirect else call.event.value
                expected_block = 42 if call.start_block.indirect else call.start_block.value
                self.assertEqual(hooks, [("FieldClass::EventIDToIndex", expected_event)])
                self.assertEqual((frame[8], frame[9]), (expected_event + 100, expected_block))
        call = event_call(bytes.fromhex("66 00 00 ff ff 80 00"))
        self.assertEqual((call.event.value, call.start_block.value), (-1, -32768))
        for packet in (b"", b"\x66", b"\x66\x00\x00\x00\x00\x00", b"\x3f\x00\x00"):
            self.assertIsNone(event_call(packet))

    def test_indirect_call_variable_diagnostics_respect_addressing_modes(self):
        def packet(mask, event, block):
            return bytes((0x66, 0, mask)) + struct.pack(">hh", event, block)

        self.assertEqual(command_findings(packet(3, 0, 31)), ())
        self.assertEqual(command_findings(packet(0, -1, 32)), ())
        self.assertEqual(command_findings(b"\x66\x00"), ())
        findings = command_findings(packet(3, -1, 32))
        self.assertEqual([f.code for f in findings],
                         ["event.call.event_variable_outside_bank", "event.call.block_variable_outside_bank"])
        self.assertEqual([f.code for f in introduced_command_findings(packet(0, -1, 32), packet(3, -1, 32))],
                         [f.code for f in findings])
        memory = vm_vars.FieldMem()
        memory.w32(vm_vars.VAR_BASE[2][0] - 4, 17)
        memory.w32(vm_vars.VAR_BASE[2][0] + 32 * 4, 23)
        frame = [0] * 20
        hooks = []
        flow_ops.run_flow_op(memory, packet(3, -1, 32), frame, hooks, event_index=lambda event: event)
        self.assertEqual((hooks[0][1], frame[9]), (17, 23))
        source = self.root / "indirect-call-warning"
        original = fixture(source, packets=[packet(3, -1, 32)])
        project = Project(source)
        observed = all_map_findings(project)
        self.assertEqual([f["origin"] for f in observed], ["preexisting", "preexisting"])
        output = self.root / "indirect-call-build"
        project.build(output)
        report = json.loads((output / "ffarchitect-compatibility.json").read_text(encoding="utf-8"))
        self.assertEqual(report["findings"], observed)
        self.assertEqual((output / "mpk0_0.dat").read_bytes(), original)

    def test_expanded_commands_follow_fforacle_models_and_preserve_operands(self):
        memory = vm_vars.FieldMem()
        frame = [0] * 20
        packet = struct.pack(">BBBhhhhhi", 3, 9, 0, 2, 3, 0, 0, 0, 1)
        changed = update_fields(packet, {"Constant value": -17})
        vm_ops.run_vm_op(memory, changed, frame, {})
        self.assertEqual(vm_vars._s32(vm_vars.get_variable(memory, 2, 3)), -17)
        self.assertEqual(packet[:13], changed[:13])
        self.assertNotIn("Constant value", [f.name for f in command_fields(packet[:1] + b"\x02" + packet[2:])])
        self.assertNotIn("Constant value", [f.name for f in command_fields(packet[:2] + b"\x20" + packet[3:])])

        packet = struct.pack(">BBB", 0x6b, 2, 2) + struct.pack(">hihi", 4, 1, 4, 2)
        fields = command_fields(packet)
        self.assertEqual(len({field.name for field in fields}), 4)
        changed = update_fields(packet, {fields[1].name: 30, fields[3].name: -9})
        vm_ops.run_vm_op(memory, changed, frame, {})
        self.assertEqual(vm_vars._s32(vm_vars.get_variable(memory, 2, 4)), -9)

        packet = bytes.fromhex("08 00 00 01 00 02")
        changed = update_fields(packet, {"Item ID": 5, "Quantity change": -3})
        hooks = []
        party_ops.run_op(memory, changed, [], [], hooks)
        self.assertIn(("GameClass::AddItem", 5, -3), hooks)
        validate_change(packet, changed)
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("08 01 00 01 00 02"))],
                         ["Item ID variable", "Quantity change"])
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("08 03 00 01 00 02"))],
                         ["Item ID variable", "Quantity change variable"])
        self.assertEqual([f.name for f in command_fields(bytes.fromhex("07 01 00 00 00 01"))],
                         ["Money change variable"])
        for raw, excluded in (
            ("07 01 00 00 00 01", "Money change"),
            ("10 04 01 00 02", "Character ID"),
            ("11 08 01 00 02", "Value (absolute or change)"),
        ):
            self.assertNotIn(excluded, [f.name for f in command_fields(bytes.fromhex(raw))])

        route = bytes.fromhex("68 09 02 00 02 00 10")
        changed = update_fields(route, {"Actor event ID": 8, "Movement step 2": 0x1d})
        self.assertEqual(changed, bytes.fromhex("68 08 02 00 02 00 1d"))
        with self.assertRaises(ValueError):
            update_fields(bytes.fromhex("68 09 02 04 01 00"), {"Actor event ID": 8})
        for raw, field, value in (
            ("07 00 00 00 00 01", "Money change", -10),
            ("10 00 01 00 02", "Value (absolute or change)", -10),
            ("13 ff", "Character ID (-1 = whole party)", 2),
            ("1f 01 ff", "Movement speed", 3),
            ("22 01 00 00", "Pixel offset", -10),
        ):
            original = bytes.fromhex(raw)
            validate_change(original, update_fields(original, {field: value}))

    def test_expanded_command_edits_save_reopen_and_build(self):
        packets = [
            bytes.fromhex("07 00 00 00 00 01"),
            bytes.fromhex("08 00 00 01 00 02"),
            struct.pack(">BBBhhhhhi", 3, 9, 0, 2, 3, 0, 0, 0, 1),
            bytes.fromhex("68 09 02 00 02 00 10"),
        ]
        changes = [
            {"Money change": -50},
            {"Item ID": 5, "Quantity change": -3},
            {"Constant value": -17},
            {"Actor event ID": 8, "Movement step 2": 0x1d},
        ]
        source = self.root / "expanded-commands"
        original = fixture(source, packets=packets)
        project = Project(source)
        replacements = [update_fields(packet, fields) for packet, fields in zip(packets, changes)]
        for i, replacement in enumerate(replacements):
            project.set_command("0:0:7", 0, i, replacement)
        path = self.root / "expanded.ffarchitect"
        project.save(path)
        restored = Project.load(path)
        output = self.root / "expanded-build"
        restored.build(output)
        parsed = parse_android_event_pack((output / "mpk0_0.dat").read_bytes())
        self.assertIsNone(parsed["parse_error"])
        self.assertEqual(parsed["events"][0]["scripts"], replacements)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)

    def test_progression_and_timer_commands_preserve_flags_and_follow_models(self):
        memory = vm_vars.FieldMem()
        gc = bytearray(0x35000)
        progression = progression_ops.Prog()
        ability = bytes.fromhex("0d 01 02 a0")
        changed = update_fields(ability, {"Action": 1, "Character ID": 3, "Ability ID": 7})
        self.assertEqual(changed, bytes.fromhex("0d 03 07 a1"))
        validate_change(ability, changed)
        progression_ops.run_prog_op(gc, memory, changed, progression)
        offset = progression_ops.MEMBER_BASE + 3 * progression_ops.MEMBER_SIZE + progression_ops.M_ABIL
        self.assertEqual(gc[offset], 0x80)
        with self.assertRaises(ValueError):
            validate_change(ability, changed[:-1] + bytes([changed[-1] ^ 0x20]))

        timer = bytes.fromhex("06 00 01 01 00 00 01 00 05")
        edited = update_fields(timer, {"Minutes": 2, "Seconds": 30})
        vm_ops.run_vm_op(memory, edited, [0] * 20, {})
        self.assertEqual(memory.r32(vm_ops.TIMER), 2250)
        self.assertNotIn("Minutes", [f.name for f in command_fields(
            bytes.fromhex("06 00 01 01 01 00 01 00 05"))])
        hp = bytes.fromhex("10 a0 03 00 0a")
        self.assertEqual(update_fields(hp, {"Amount mode": 1}), bytes.fromhex("10 a2 03 00 0a"))
        self.assertEqual(update_fields(bytes.fromhex("0e 03 00 04 a2"), {"Action": 1}),
                         bytes.fromhex("0e 03 00 04 a3"))
        self.assertNotIn("Character ID", [f.name for f in command_fields(
            bytes.fromhex("0e 03 00 04 02"))])
        for raw, field in (("09 00 00 03 00 01 00 02", "Character ID"),
                           ("0b 02 00 01 00 02", "Job ID"),
                           ("73 08 01 02", "JP gained"),
                           ("7c 04 01 00 02", "Character ID")):
            self.assertNotIn(field, [f.name for f in command_fields(bytes.fromhex(raw))])

    def test_flag_and_actor_controls_round_trip(self):
        packets = [bytes.fromhex("0d 01 02 a0"), bytes.fromhex("10 a0 03 00 0a"),
                   bytes.fromhex("21 09 01"), bytes.fromhex("2a 01 02 03 04 05 06 00 0a 01")]
        changes = [{"Action": 1, "Ability ID": 7}, {"Amount mode": 1},
                   {"Actor event ID": 8, "Visibility": 0}, {"Red": 200, "Wait for fade": 0}]
        replacements = [update_fields(packet, fields) for packet, fields in zip(packets, changes)]
        source = self.root / "control-commands"
        original = fixture(source, packets=packets)
        project = Project(source)
        for i, replacement in enumerate(replacements):
            project.set_command("0:0:7", 0, i, replacement)
        path = self.root / "control.ffarchitect"
        project.save(path)
        restored = Project.load(path)
        output = self.root / "control-build"
        restored.build(output)
        parsed = parse_android_event_pack((output / "mpk0_0.dat").read_bytes())
        self.assertIsNone(parsed["parse_error"])
        self.assertEqual(parsed["events"][0]["scripts"], replacements)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)
        for i, packet in enumerate(packets):
            restored.set_command("0:0:7", 0, i, packet)
        self.assertEqual(restored.edits, {})

    def test_map_transfer_and_variable_indices_follow_vm(self):
        memory = vm_vars.FieldMem()
        frame = [0] * 20
        packet = struct.pack(">BBBhhhhhi", 3, 9, 0, 2, 3, 0, 0, 0, 1)
        changed = update_fields(packet, {"Destination variable": 4, "Operation": 1, "Constant value": 12})
        vm_vars.set_variable(memory, 2, 4, 3)
        vm_ops.run_vm_op(memory, changed, frame, {})
        self.assertEqual(vm_vars.get_variable(memory, 2, 4), 15)
        with self.assertRaises(ValueError):
            update_fields(packet, {"Destination variable": 32})
        switch = bytes.fromhex("04 00 00 02 00 03 00 00")
        changed = update_fields(switch, {"Switch number": 10, "Switch action": 1})
        vm_ops.run_vm_op(memory, changed, frame, {})
        self.assertEqual(vm_vars.is_flag_enabled(memory, 2, 10), 1)
        with self.assertRaises(ValueError):
            update_fields(switch, {"Switch number": 96})
        warp = bytes.fromhex("41 00 00 01 00 00 00 01 00 02 00 00")
        changed = update_fields(warp, {"Map ID": 50, "X coordinate": 7, "Facing": 3})
        scheduler = SimpleNamespace(m=memory, hooks=[], set_next_mode=lambda *args: None)
        scheduler_ops.run_op(scheduler, changed, frame, {})
        self.assertEqual([memory.r32(scheduler_ops.MAP_CHANGE + 4 * i) for i in range(5)],
                         [50, 0, 7, 2, 3])
        self.assertNotIn("X coordinate", [f.name for f in command_fields(
            warp[:1] + b"\x04" + warp[2:])])
        validate_change(warp, changed)
        with self.assertRaises(ValueError):
            validate_change(warp, changed[:1] + b"\x04" + changed[2:])

    def test_map_and_variable_edits_save_reopen_and_build(self):
        packets = [
            bytes.fromhex("41 00 00 01 00 00 00 01 00 02 00 00"),
            struct.pack(">BBBhhhhhi", 3, 9, 0, 2, 3, 0, 0, 0, 1),
            struct.pack(">BBB", 0x6b, 2, 1) + struct.pack(">hi", 4, 1),
        ]
        changes = [
            {"Map ID": 7, "X coordinate": 3, "Facing": 1},
            {"Destination variable": 4, "Operation": 1},
            {"Entry 1 variable": 5, "Variable 4 (entry 1) value": 10},
        ]
        source = self.root / "map-variable"
        original = fixture(source, packets=packets)
        project = Project(source)
        replacements = [update_fields(packet, fields) for packet, fields in zip(packets, changes)]
        for i, replacement in enumerate(replacements):
            project.set_command("0:0:7", 0, i, replacement)
        path = self.root / "map-variable.ffarchitect"
        project.save(path)
        restored = Project.load(path)
        output = self.root / "map-variable-build"
        restored.build(output)
        parsed = parse_android_event_pack((output / "mpk0_0.dat").read_bytes())
        self.assertIsNone(parsed["parse_error"])
        self.assertEqual(parsed["events"][0]["scripts"], replacements)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)

    def test_conditional_status_and_battle_controls_follow_models(self):
        memory = vm_vars.FieldMem()
        branch = bytearray(26)
        branch[0], branch[3], branch[13] = 0x3d, 9, 10
        struct.pack_into(">i", branch, 8, 3)
        struct.pack_into(">i", branch, 18, 5)
        struct.pack_into(">h", branch, 24, 7)
        branch = bytes(branch)
        changed = update_fields(branch, {"Comparison": 3, "Right constant": 4})
        self.assertIsNone(vm_vars.script_if(memory, changed))
        changed = update_fields(changed, {"Comparison": 2})
        self.assertEqual(vm_vars.script_if(memory, changed), 7)
        indirect = bytearray(branch)
        indirect[1] = 0x64
        names = {field.name for field in command_fields(bytes(indirect))}
        self.assertNotIn("Left constant", names)
        self.assertNotIn("Right constant", names)
        self.assertNotIn("Comparison", names)

        packet = bytes.fromhex("12 a0 00 00 01")
        changed = update_fields(packet, {"Status action": 1})
        member = party_ops.Member(hp=10, max_hp=10, status=0)
        party_ops.run_op(memory, changed, [member] + [None] * 7, [0] + [-1] * 7, [])
        self.assertEqual(member.status, 1)
        self.assertEqual(changed[1], 0xa4)

        packet = b"\x50" + b"\x00\x00\x00" * 7
        changed = update_fields(packet, {"Formation ID": 4, "Initiative": 1, "Escape": 1, "Defeat": 1})
        form = struct.pack("<ii", 0, 8) + bytes(32)
        result = handover.script_encount([0] * 200, bytes(48), 0, changed, form, 0, 4)
        self.assertEqual(result.formation_id, 4)
        self.assertEqual(result.start_flags & 0x17, 1)
        self.assertEqual(result.encounter_flags & 2, 2)
        validate_change(packet, changed)
        indirect = bytearray(packet)
        indirect[19] = 1
        self.assertNotIn("Escape", {field.name for field in command_fields(bytes(indirect))})

    def test_choice_and_battle_edits_preserve_branches_and_flags(self):
        choice = bytes.fromhex("3c 00 02 00 01 00 05 00 02 00 09")
        battle = bytes.fromhex("50 00 00 01 01 00 02 00 00 03 00 00 00 00 00 04 00 00 05 00 a0 00")
        changed_choice = update_fields(choice, {"Choice 1 value": -2, "Choice 2 value": 8})
        changed_battle = update_fields(battle, {"Initiative": 3, "Escape": 1})
        self.assertEqual(changed_choice[5:7], choice[5:7])
        self.assertEqual(changed_choice[9:11], choice[9:11])
        self.assertEqual(changed_battle[20:22], b"\xa0\x01")
        self.assertNotIn("Background ID", {field.name for field in command_fields(battle)})
        source = self.root / "battle-choice"
        original = fixture(source, packets=[choice, battle])
        project = Project(source)
        project.set_command("0:0:7", 0, 0, changed_choice)
        project.set_command("0:0:7", 0, 1, changed_battle)
        path = self.root / "battle-choice.ffarchitect"
        project.save(path)
        restored = Project.load(path)
        output = self.root / "battle-choice-build"
        restored.build(output)
        parsed = parse_android_event_pack((output / "mpk0_0.dat").read_bytes())
        self.assertIsNone(parsed["parse_error"])
        self.assertEqual(parsed["events"][0]["scripts"], [changed_choice, changed_battle])
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)

    def test_party_controls_follow_membership_model(self):
        memory = vm_vars.FieldMem()
        state = party_ops.PartyState([-1] * 8, {3: SimpleNamespace(status=0, value=5)})
        packet = bytes.fromhex("18 02 00 01 01 00 00")
        changed = update_fields(packet, {"Character ID": 3, "Party slot (0–7)": 2})
        party_ops.run_party_op(memory, changed, state)
        self.assertEqual(state.slots[2], 3)
        self.assertEqual(state.members[3].value, 5)
        changed = update_fields(changed, {"Action": 0})
        party_ops.run_party_op(memory, changed, state)
        self.assertEqual(state.slots[2], -1)
        self.assertNotIn("Party slot (0–7)", {f.name for f in command_fields(
            bytes.fromhex("18 02 08 01 01 00 00"))})
        indirect = command_fields(bytes.fromhex("18 03 0f 01 01 00 00"))
        self.assertEqual(indirect, ())
        with self.assertRaises(ValueError):
            update_fields(packet, {"Party slot (0–7)": 8})
        lineup = bytes.fromhex("17 ff 00 ff 00 ff 00 ff 00 ff 00")
        changed_lineup = update_fields(lineup, {"Party slot 0 (-1 = empty)": 3,
                                                "Party slot 0 value": 8})
        party_ops.run_party_op(memory, changed_lineup, state)
        self.assertEqual(state.slots[0], 3)
        self.assertEqual(state.members[3].value, 8)
        available = bytes.fromhex("14 02 00 01")
        changed_available = update_fields(available, {"Available member 2": 3})
        party_ops.run_party_op(memory, changed_available, state)
        self.assertEqual(state.entry[0] & 9, 9)
        side = bytes.fromhex("71 03 00 01")
        changed_side = update_fields(side, {"Party side": 2, "Item bag": 0})
        sides = party_ops.SideState(0, [[-1] * 8 for _ in range(3)], 1)
        party_ops.run_side_op(changed_side, sides)
        self.assertEqual((sides.side, sides.bag), (2, 0))
        self.assertNotIn("Item bag", {f.name for f in command_fields(bytes.fromhex("71 01 00 ff"))})
        with self.assertRaises(ValueError):
            update_fields(side, {"Item bag": 3})

    def test_branch_destinations_are_validated_against_the_event(self):
        packets = [bytes.fromhex("3f 00 02"), bytes.fromhex("40 02 00 00 00 02"),
                   bytes.fromhex("57"), bytes.fromhex("3f 00 09")]
        source = self.root / "branch-targets"
        fixture(source, packets=packets)
        project = Project(source)
        key = "0:0:7"
        self.assertEqual([f.name for f in command_fields(packets[1])],
                         ["Choice 1 destination block", "Choice 2 destination block"])
        self.assertFalse(command_fields(bytes.fromhex("40 00")))          # n = 0 reads past the packet
        project.set_command(key, 0, 0, bytes.fromhex("3f 00 04"))            # 4 = end of script
        project.set_command(key, 0, 0, bytes.fromhex("3f 00 03"))
        for bad, message in (("3f 00 05", "end of script"), ("3f ff ff", "Invalid value"),
                             ("3f 00 00", "freezes")):
            with self.assertRaisesRegex(ValueError, message):
                project.set_command(key, 0, 0, bytes.fromhex(bad))
        project.set_command(key, 0, 1, bytes.fromhex("40 02 00 01 00 04"))  # random self-choice: warning only
        # An original out-of-range destination is preserved, not rejected.
        project.set_command(key, 0, 3, bytes.fromhex("3f 00 09"))
        from ffarchitect.games.ffd.validation import branch_findings, introduced_branch_findings
        loop = [bytes.fromhex("36 00 00 01"), bytes.fromhex("3f 00 00")]
        self.assertEqual([f.code for f in branch_findings(loop, 1, loop[1])], ["event.branch.loop_without_exit"])
        waiting = [bytes.fromhex("32 00 01"), bytes.fromhex("3f 00 00")]
        self.assertEqual(branch_findings(waiting, 1, waiting[1]), ())
        self.assertEqual([f.code for f in introduced_branch_findings(packets, 1, packets[1],
                                                                     bytes.fromhex("40 02 00 01 00 02"))],
                         ["event.branch.self"])

    def test_call_memory_and_message_skip_controls(self):
        memory = vm_vars.FieldMem()
        frame = [0] * 17
        hooks = []
        call = bytes.fromhex("66 9a 00 00 01 00 00")
        edited = update_fields(call, {"Called event ID": 257, "Starting block": 11})
        validate_change(call, edited)
        flow_ops.run_flow_op(memory, edited, frame, hooks, event_index=lambda event: event + 1)
        self.assertEqual(frame[7:11], [1, 258, 11, 0])
        self.assertEqual(edited[1:3], call[1:3])
        self.assertEqual({f.name for f in command_fields(bytes.fromhex("66 9a 03 00 01 00 00"))},
                         {"Called event ID variable", "Starting block variable"})

        gc = bytearray(party_data_ops.MEMORY + 20)
        command = bytes.fromhex("7b 80 00 00 0a")
        changed = update_fields(command, {"Memory counter": 3, "Amount mode": 1,
                                          "Memory value or change": 42})
        party_data_ops.run_pdata_op(gc, memory, changed, [])
        self.assertEqual(struct.unpack_from("<i", gc, party_data_ops.MEMORY + 12)[0], 42)
        self.assertEqual(changed[1] & 0xfd, command[1] & 0xfd)
        self.assertEqual({f.name for f in command_fields(bytes.fromhex("7b 0d 00 00 0a"))},
                         {"Amount mode"})
        with self.assertRaises(ValueError):
            update_fields(command, {"Memory counter": 5})

        skip = update_fields(bytes.fromhex("30 00"), {"Message skipping": 1})
        dialog_ops.run_dialog_op(memory, skip, frame, dialog_ops.Dialog())
        self.assertEqual(memory.fc[dialog_ops.SKIP_MODE], 1)
        equipment = bytes.fromhex("09 00 02 00 00 03 00 00")
        forced = update_fields(equipment, {"Force if normal equip fails": 1})
        equip_gc = bytearray(0x35000)
        offset = progression_ops.MEMBER_BASE + 3 * progression_ops.MEMBER_SIZE + progression_ops.M_EQUIP + 4
        struct.pack_into("<h", equip_gc, offset, 7)
        progression_ops.run_prog_op(equip_gc, memory, forced, progression_ops.Prog())
        self.assertEqual(struct.unpack_from("<h", equip_gc, offset)[0], 0)

    def test_command_block_identity_across_events_and_empty_packets(self):
        source = self.root / "multi-events"
        original = fixture(source, packets=[b"", b"\x32\x00\x02"])
        raw = bytearray(original)
        raw[int.from_bytes(raw[:4], "big") + 4] = 2
        header = bytearray(63)
        header[1] = 10
        raw.extend(header + b"\x00\x02\x03\x32\x00\x03\x01\x57")
        (source / "mpk0_0.dat").write_bytes(raw)
        index = bytearray((source / "mpkh0.dat").read_bytes())
        index[-2:] = len(raw).to_bytes(2, "big")
        (source / "mpkh0.dat").write_bytes(index)
        project = Project(source)
        project.set_command("0:0:7", 1, 0, b"\x32\x00\x09")
        result = parse_android_event_pack(project.effective_events(project.map("0:0:7")))
        self.assertEqual(result["events"][0]["scripts"], [b"", b"\x32\x00\x02"])
        self.assertEqual(result["events"][1]["scripts"], [b"\x32\x00\x09", b"\x57"])

    def test_move_bounds_restore_and_corrupt_scripts(self):
        key = "0:0:7"
        with self.assertRaisesRegex(ValueError, "outside"):
            self.project.move_event(key, 1, 0, 0)
        with self.assertRaisesRegex(ValueError, "must fit"):
            self.project.move_event(key, 0, 2, 0)
        with self.assertRaisesRegex(ValueError, "integers"):
            self.project.move_event(key, 0, True, 0)
        self.project.move_event(key, 0, 1, 1)
        self.project.move_event(key, 0, 0, 0)
        self.assertEqual(self.project.edits, {})
        raw = bytearray(self.original)
        raw[-2] = 10
        (self.source / "mpk0_0.dat").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "Truncated event script"):
            self.project.move_event(key, 0, 1, 1)

    def test_load_version_one_tile_project(self):
        key = "0:0:7"
        self.project.paint(key, 0, 0, 0, 5)
        saved = self.root / "legacy.ffarchitect"
        self.project.save(saved)
        data = json.loads(saved.read_text(encoding="utf-8"))
        data["version"] = 1
        for edit in data["edits"].values():
            del edit["events"]
        saved.write_text(json.dumps(data), encoding="utf-8")
        restored = Project.load(saved)
        self.assertEqual(restored.effective_tile(restored.map(key), 0, 0, 0), 5)

    def test_load_version_two_event_project(self):
        key = "0:0:7"
        self.project.move_event(key, 0, 1, 1)
        saved = self.root / "legacy.ffarchitect"
        self.project.save(saved)
        data = json.loads(saved.read_text(encoding="utf-8"))
        data["version"] = 2
        for edit in data["edits"].values():
            del edit["triggers"]
        saved.write_text(json.dumps(data), encoding="utf-8")
        restored = Project.load(saved)
        result = parse_android_event_pack(restored.effective_events(restored.map(key)))
        self.assertEqual(tuple(result["events"][0]["header"][2:4]), (1, 1))

    def test_trigger_round_trip_combines_with_position_and_preserves_other_bytes(self):
        key = "0:0:7"
        self.project.move_event(key, 0, 1, 1)
        self.project.set_trigger(key, 0, 4)
        saved = self.root / "trigger.ffarchitect"
        self.project.save(saved)
        restored = Project.load(saved)
        output = self.root / "built"
        restored.build(output)
        result = (output / "mpk0_0.dat").read_bytes()
        pos = event_offsets(self.original)[0]
        expected = bytearray(self.original)
        expected[pos + 2:pos + 4] = b"\x01\x01"
        expected[pos + 8] = 4
        self.assertEqual(result, expected)
        parsed = parse_android_event_pack(result)
        self.assertEqual(parsed["events"][0]["boot"], 4)
        self.assertEqual(parsed["events"][0]["scripts"], parse_android_event_pack(self.original)["events"][0]["scripts"])
        restored.set_trigger(key, 0, 1)
        self.assertFalse(restored.edits[key]["triggers"])
        self.assertTrue(restored.edits[key]["events"])

    def test_trigger_rejects_unknown_except_original(self):
        key = "0:0:7"
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            self.project.set_trigger(key, 0, 200)
        with self.assertRaisesRegex(ValueError, "integers"):
            self.project.set_trigger(key, 0, True)
        raw = bytearray(self.original)
        raw[event_offsets(raw)[0] + 8] = 200
        (self.source / "mpk0_0.dat").write_bytes(raw)
        self.project.set_trigger(key, 0, 4)
        self.project.set_trigger(key, 0, 200)
        self.assertEqual(self.project.edits, {})

    def test_project_rejects_invalid_trigger_and_legacy_trigger_edits(self):
        key = "0:0:7"
        self.project.set_trigger(key, 0, 4)
        saved = self.root / "invalid.ffarchitect"
        self.project.save(saved)
        data = json.loads(saved.read_text(encoding="utf-8"))
        data["edits"][key]["triggers"]["0"] = 200
        saved.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported event trigger"):
            Project.load(saved)
        data["version"] = 2
        saved.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid event trigger edits"):
            Project.load(saved)

    def test_hit_trigger_requires_character_event(self):
        raw = bytearray(self.original)
        raw[event_offsets(raw)[0] + 7] = 1
        (self.source / "mpk0_0.dat").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "character event"):
            self.project.set_trigger("0:0:7", 0, 2)
        self.project.set_trigger("0:0:7", 0, 4)

    def test_fill_connected_effective_tiles_save_and_build(self):
        source = self.root / "larger"
        original = fixture(source, 4, 3, (1, 1, 2, 1, 1, 2, 2, 1, 2, 2, 1, 1))
        project = Project(source)
        key = "0:0:7"
        project.paint(key, 0, 1, 1, 1)
        changes = project.fill(key, 0, 0, 0, 7)
        self.assertEqual({(x, y) for x, y, _, _ in changes}, {(0, 0), (1, 0), (0, 1), (1, 1)})
        self.assertTrue(all(old == 1 and new == 7 for _, _, old, new in changes))
        self.assertEqual(project.fill(key, 0, 0, 0, 7), [])
        saved = self.root / "fill.ffarchitect"
        project.save(saved)
        restored = Project.load(saved)
        output = self.root / "filled"
        restored.build(output)
        m = project.map(key)
        expected = bytearray(original)
        for x, y, _, _ in changes:
            pos = m.cell_offset(0, x, y)
            expected[pos:pos + 2] = b"\x07\x00"
        self.assertEqual((output / "mpk0_0.dat").read_bytes(), expected)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)
        self.assertEqual(restored.effective_tile(restored.map(key), 0, 3, 0), 1)

    def test_batch_is_atomic_on_invalid_coordinate_and_tile(self):
        key = "0:0:7"
        self.project.paint(key, 0, 0, 0, 5)
        before = json.dumps(self.project.edits, sort_keys=True)
        for changes in ([(1, 0, 7), (2, 0, 7)], [(1, 0, 7), (0, 1, 0x101)],
                        [(1, 0, 7), (1, 0, 8)]):
            with self.assertRaises(ValueError):
                self.project.paint_many(key, 0, changes)
            self.assertEqual(json.dumps(self.project.edits, sort_keys=True), before)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.project.fill(key, 0, 2, 0, 7)
        self.assertEqual(json.dumps(self.project.edits, sort_keys=True), before)

    def test_fill_matches_full_tile_word_and_not_diagonal_neighbors(self):
        source = self.root / "two-slots"
        fixture(source, tile_words=(1, 0x101, 0x101, 1), second_slot=True)
        project = Project(source)
        changes = project.fill("0:0:7", 0, 0, 0, 5)
        self.assertEqual(changes, [(0, 0, 1, 5)])
        m = project.map("0:0:7")
        self.assertEqual(project.effective_tile(m, 0, 1, 0), 0x101)
        self.assertEqual(project.effective_tile(m, 0, 1, 1), 1)


class GraphicsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.graphics = Graphics(AssetSource(raw_dir=str(self.root)))

    def tearDown(self):
        self.temp.cleanup()

    def write_animation(self, name, record):
        data = record.build()
        (self.root / name).write_bytes(struct.pack("<iii", 1, 12, 12 + len(data)) + data)

    def test_event_frame_and_item_icon_use_original_animation_rectangles(self):
        image = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
        image.paste((255, 0, 0, 255), (1, 1, 3, 3))
        image.save(self.root / "fldchr19_0.png")
        image.save(self.root / "sysimg1_0.png")
        part = [0, -1, -2, 1, 1, 0, b"\xff" * 4, 0.0]
        self.write_animation("field_anm.dat", AnmRecord(
            n_anims=1, bindings=[(0, 0)], sprites=[[0, 1, 1, 2, 2]],
            anims=[[1, 0, 0, 0]], keys=[[1, 1, 0]], parts=[part]))
        sprites = [[0, 0, 0, 1, 1] for _ in range(61)]
        sprites[60] = [0, 1, 1, 2, 2]
        self.write_animation("sysanm.dat", AnmRecord(bindings=[(0, 1)], sprites=sprites))
        original_files = {path.name: path.read_bytes() for path in self.root.iterdir()}
        header = bytearray(63)
        event = {"type": 0, "header": header, "chara_img": 19, "chara_var": 3}
        frame, label = self.graphics.event(event)
        self.assertEqual(frame.size, (2, 2))
        self.assertEqual(frame.getpixel((0, 0)), (255, 0, 0, 255))
        self.assertIn("fldchr19_0", label)
        icon, _ = self.graphics.database("items", Row(1, "Item", fields={"item_type": 1}))
        self.assertEqual(icon.size, (2, 2))
        self.assertEqual(icon.getpixel((0, 0)), (255, 0, 0, 255))
        with self.assertRaisesRegex(ValueError, "Not a character event"):
            self.graphics.event({**event, "type": 1})
        with self.assertRaisesRegex(ValueError, "no supported icon"):
            self.graphics.database("items", Row(2, "None", fields={"item_type": 25}))
        self.assertEqual(original_files, {path.name: path.read_bytes() for path in self.root.iterdir()})

    def test_missing_or_malformed_graphics_are_reported(self):
        Image.new("RGBA", (4, 4), "red").save(self.root / "fldchr19_0.png")
        (self.root / "field_anm.dat").write_bytes(b"\xff" * 12)
        image, note = self.graphics.character(19, 0, 0, 0)
        self.assertEqual(image.size, (4, 4))
        self.assertIn("could not be decoded", note)
        with self.assertRaisesRegex(ValueError, "missing or invalid"):
            self.graphics.character(900, 0, 0, 0)
        (self.root / "sysanm.dat").write_bytes(struct.pack("<iii", 1, 13, 12))
        with self.assertRaisesRegex(ValueError, "invalid animation offsets"):
            self.graphics.record("sysanm.dat", 0)


class EditorTests(unittest.TestCase):
    def setUp(self):
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture",
                                                        CORE_OPERATIONS | {CHARACTER_OPERATION}))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        fixture(self.source)
        Image.new("RGBA", (256, 256), "red").save(self.source / "mc1_0.png")
        try:
            self.app = App()
        except tkinter.TclError as exc:
            self.temp.cleanup()
            self.skipTest(f"Tk display unavailable: {exc}")
        self.app.withdraw()
        self.app.set_project(Project(self.source))
        self.app.maps.selection_set(0)
        self.app.select_map()

    def tearDown(self):
        self.app.update_idletasks()
        self.app.destroy()
        self.temp.cleanup()

    def test_move_and_tile_undo_redo_and_saved_state(self):
        app = self.app
        app.event_list.selection_set(0)
        app.show_event()
        app.event_x.set("1")
        app.event_y.set("1")
        app.move_event()
        self.assertEqual(tuple(app.events[0]["header"][2:4]), (1, 1))
        self.assertTrue(app.dirty)
        app.undo()
        self.assertEqual(tuple(app.events[0]["header"][2:4]), (0, 0))
        self.assertFalse(app.dirty)
        app.redo()
        self.assertEqual(tuple(app.events[0]["header"][2:4]), (1, 1))
        app.selected_tile = 7
        app.paint(SimpleNamespace(x=1, y=1))
        self.assertEqual(app.project.effective_tile(app.current, 0, 0, 0), 7)
        app.undo()
        self.assertEqual(app.project.effective_tile(app.current, 0, 0, 0), 1)
        app.undo()
        self.assertFalse(app.dirty)
        app.redo()
        app.redo()
        self.assertEqual(app.project.effective_tile(app.current, 0, 0, 0), 7)
        self.assertEqual(tuple(app.events[0]["header"][2:4]), (1, 1))

    def test_event_form_drafts_survive_refresh_and_other_property_application(self):
        app = self.app
        app.event_list.selection_set(0)
        app.show_event()
        app.event_x.set("1")
        app.trigger_choice.set("4: Automatic while conditions hold")
        app.change_tab()
        app.zoom.set("2\u00d7")
        app.change_zoom()
        self.assertEqual((app.event_x.get(), app.trigger_choice.get()),
                         ("1", "4: Automatic while conditions hold"))
        app.move_event()
        self.assertEqual(app.events[0]["header"][2], 1)
        self.assertEqual(app.trigger_choice.get(), "4: Automatic while conditions hold")
        app.event_y.set("1")
        app.apply_trigger()
        self.assertEqual(app.events[0]["boot"], 4)
        self.assertEqual(app.event_y.get(), "1")
        app.undo()
        self.assertEqual(app.events[0]["boot"], 1)
        self.assertEqual(app.event_y.get(), "1")

    def test_event_form_draft_blocks_navigation_save_and_close(self):
        source = self.root / "two-events"
        chunk = bytearray(fixture(source))
        event_offset = int.from_bytes(chunk[:4], "big") + 4
        chunk[event_offset] = 2
        second = bytearray(chunk[event_offset + 1:])
        second[1] = 10
        chunk.extend(second)
        (source / "mpk0_0.dat").write_bytes(chunk)
        index = bytearray((source / "mpkh0.dat").read_bytes())
        index[-2:] = len(chunk).to_bytes(2, "big")
        (source / "mpkh0.dat").write_bytes(index)
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        app.show_event()
        app.event_x.set("incomplete")
        with patch("ffarchitect.gui.messagebox.showinfo") as info, \
                patch("ffarchitect.gui.filedialog.asksaveasfilename") as save, \
                patch("ffarchitect.gui.filedialog.askdirectory") as directory:
            app.save_project()
            app.build()
            self.assertEqual(info.call_count, 2)
            save.assert_not_called()
            directory.assert_not_called()
        with patch("ffarchitect.gui.messagebox.askyesno", return_value=False), \
                patch("ffarchitect.gui.filedialog.askdirectory") as directory:
            app.event_list.selection_clear(0, "end")
            app.event_list.selection_set(1)
            app.show_event()
            self.assertEqual(app.event_list.curselection(), (0,))
            app.select_map()
            app.open_folder()
            app.close()
            directory.assert_not_called()
        self.assertTrue(app.winfo_exists())
        self.assertEqual(app.event_x.get(), "incomplete")
        with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
            app.event_list.selection_clear(0, "end")
            app.event_list.selection_set(1)
            app.show_event()
        self.assertEqual(app.shown_event_index, 1)
        self.assertFalse(app.event_form_draft())
        app.event_x.set("unfinished")
        dialog = MovementDialog(app, 0)
        try:
            variable, options = dialog.values[0]
            variable.set(next(label for label, value in options.items() if value == 2))
            dialog.apply()
            self.assertEqual(app.shown_event_index, 1)
            self.assertEqual(app.event_list.curselection(), (1,))
            self.assertEqual(app.event_x.get(), "unfinished")
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_failed_project_switch_preserves_active_status_and_drafts(self):
        source = self.root / "failed-switch"
        fixture(source)
        (source / "system_message.msd").write_bytes(b"malformed")
        project = Project(source)
        project.android = AndroidAssessment(None, False, "Unverified")
        app = self.app
        active = app.project
        status = app.compatibility_status.get()
        app.event_list.selection_set(0)
        app.show_event()
        app.event_x.set("unfinished")
        with patch("ffarchitect.gui.messagebox.askyesno", return_value=True), \
                patch("ffarchitect.gui.filedialog.askdirectory", return_value=str(source)), \
                patch("ffarchitect.games.ffd.project.Project", return_value=project), \
                patch("ffarchitect.gui.parse_system_message_msd", side_effect=ValueError("Invalid messages")), \
                patch.object(app, "error") as error:
            app.open_folder()
        error.assert_called_once()
        self.assertIs(app.project, active)
        self.assertEqual(app.compatibility_status.get(), status)
        self.assertEqual(app.event_x.get(), "unfinished")
        self.assertTrue(app.event_form_draft())

    def test_event_mode_click_selects_without_painting(self):
        app = self.app
        app.tabs.select(app.event_tab)
        app.update_idletasks()
        app.canvas_click(SimpleNamespace(x=5, y=5))
        app.canvas_drag(SimpleNamespace(x=5, y=5))
        self.assertEqual(app.event_list.curselection(), (0,))
        self.assertEqual(app.project.edits, {})
        self.assertTrue(app.canvas.find_withtag("event-highlight"))

    def test_trigger_edit_undo_redo_and_zoom_selection(self):
        app = self.app
        app.tabs.select(app.event_tab)
        app.update_idletasks()
        app.canvas_click(SimpleNamespace(x=5, y=5))
        app.trigger_choice.set("4: Automatic while conditions hold")
        app.apply_trigger()
        self.assertEqual(app.events[0]["boot"], 4)
        self.assertTrue(app.title().startswith("*"))
        app.undo()
        self.assertEqual(app.events[0]["boot"], 1)
        self.assertFalse(app.title().startswith("*"))
        app.redo()
        self.assertEqual(app.events[0]["boot"], 4)
        app.zoom.set("2\u00d7")
        app.change_zoom()
        self.assertEqual(app.tile_px, 32)            # 16-px fixture tiles at 2x
        self.assertEqual(app.surface.base((0, 0)).width, 64)
        self.assertTrue(app.canvas.find_withtag("event-highlight"))
        app.event_list.selection_clear(0, "end")
        app.canvas_click(SimpleNamespace(x=16, y=16))
        self.assertEqual(app.event_list.curselection(), (0,))

    def test_command_clipboard_pastes_draft_then_apply_undo_redo(self):
        source=self.root/"clipboard-commands"
        fixture(source,packets=[b"\x32\x00\x0c",b"\x32\x00\x02",b"\xee\x01"])
        Image.new("RGBA",(256,256),"red").save(source/"mc1_0.png")
        app=self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        dialog=CommandDialog(app,0)
        stale=CommandDialog(app,0)
        try:
            dialog.go_to_block(0)
            dialog.copy_operands()
            self.assertIsNotNone(app.command_clipboard)
            dialog.go_to_block(1)
            dialog.variables["Frames"][0].set("8")
            with patch("ffarchitect.gui.messagebox.askyesno",return_value=False):
                dialog.paste_operands()
            self.assertEqual(dialog.variables["Frames"][0].get(),"8")
            with patch("ffarchitect.gui.messagebox.askyesno",return_value=True):
                dialog.paste_operands()
            self.assertEqual(dialog.variables["Frames"][0].get(),"12")
            self.assertFalse(app.dirty)
            self.assertEqual(app.events[0]["scripts"][1],b"\x32\x00\x02")
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][1],b"\x32\x00\x0c")
            self.assertTrue(app.dirty)
            stale.blocks.selection_set(0)
            stale.show_block()
            with patch.object(app,"error") as error:
                stale.copy_operands()
            self.assertIn("changed",str(error.call_args.args[0]))
            app.undo()
            self.assertEqual(app.events[0]["scripts"][1],b"\x32\x00\x02")
            self.assertFalse(app.dirty)
            app.redo()
            self.assertEqual(app.events[0]["scripts"][1],b"\x32\x00\x0c")
            dialog.go_to_block(2)
            with patch.object(app,"error") as error:
                dialog.paste_operands()
            self.assertIn("supported command opcode",str(error.call_args.args[0]))
            app.set_project(Project(source))
            self.assertIsNone(app.command_clipboard)
        finally:
            dialog.destroy()
            stale.destroy()

    def test_command_dialog_filter_edit_undo_redo_and_stale_dialog(self):
        source = self.root / "dialog-commands"
        fixture(source, packets=[b"\x32\x00\x02", b"\xee\x01"])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        app.show_event()
        dialog = CommandDialog(app, 0)
        stale = CommandDialog(app, 0)
        try:
            dialog.filter("Wait")
            self.assertEqual(dialog.indices, [0])
            dialog.blocks.selection_set(0)
            dialog.show_block()
            dialog.variables["Frames"][0].set("12")
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0], b"\x32\x00\x0c")
            self.assertTrue(app.dirty)
            stale.blocks.selection_set(0)
            stale.show_block()
            stale.variables["Frames"][0].set("13")
            with patch.object(app, "error") as error:
                stale.apply()
            self.assertIn("changed", str(error.call_args.args[0]))
            app.undo()
            self.assertEqual(app.events[0]["scripts"][0], b"\x32\x00\x02")
            self.assertFalse(app.dirty)
            app.redo()
            self.assertEqual(app.events[0]["scripts"][0], b"\x32\x00\x0c")
            dialog.filter("Other / unknown")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            self.assertEqual(str(dialog.apply_button["state"]), "disabled")
            self.assertIn("ee 01", dialog.details.get("1.0", "end"))
            dialog.filter("Wait")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            dialog.variables["Frames"][0].set("15")
            app.set_project(Project(source))
            with patch.object(app, "error") as error:
                dialog.apply()
            self.assertIn("Project changed", str(error.call_args.args[0]))
        finally:
            dialog.destroy()
            stale.destroy()

    def test_command_dialog_route_action_picker_and_history(self):
        source = self.root / "route-dialog"
        fixture(source, packets=[bytes.fromhex("68 01 02 00 02 40 ff")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.filter("Movement")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            variable, choices = dialog.variables["Movement step 1"]
            variable.set(next(label for label, value in choices.items() if value == 0x89))
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0][-2:], b"\x89\xff")
            app.undo()
            self.assertEqual(app.events[0]["scripts"][0][-2:], b"\x40\xff")
            app.redo()
            self.assertEqual(app.events[0]["scripts"][0][-2:], b"\x89\xff")
        finally:
            dialog.destroy()

    def test_button_wait_dialog_mask_and_history(self):
        source = self.root / "key-dialog"
        fixture(source, packets=[bytes.fromhex("67 02 00 04 81")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.filter("Wait")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            variable, _ = dialog.variables["Accepted buttons"]
            picker = MaskDialog(dialog, variable, ("Up", "Down", "Left", "Right"), 8)
            picker.flags[0].set(False)
            picker.flags[2].set(True)
            picker.apply()
            dialog.variables["Destination variable"][0].set("7")
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("67 02 00 07 84"))
            app.undo()
            self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("67 02 00 04 81"))
            app.redo()
            self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("67 02 00 07 84"))
        finally:
            dialog.destroy()

    def test_fade_dialog_direction_and_history(self):
        source = self.root / "fade-dialog"
        fixture(source, packets=[bytes.fromhex("2a 00 07 01 02 03 04 00 03 01")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.filter("Screen")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            variable, choices = dialog.variables["Direction"]
            variable.set(next(label for label, value in choices.items() if value == 1))
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0][1:3], b"\x01\x07")
            app.undo()
            self.assertEqual(app.events[0]["scripts"][0][1:3], b"\x00\x07")
            app.redo()
            self.assertEqual(app.events[0]["scripts"][0][1:3], b"\x01\x07")
        finally:
            dialog.destroy()

    def test_fade_dialog_requires_confirmation_for_new_stall(self):
        source = self.root / "fade-warning"
        fixture(source, packets=[bytes.fromhex("2a 00 00 00 00 00 ff 00 01 01")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            dialog.variables["Fade duration (frames)"][0].set("0")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False) as confirm:
                dialog.apply()
            confirm.assert_called_once()
            self.assertEqual(app.events[0]["scripts"][0][-3:-1], b"\x00\x01")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0][-3:-1], b"\x00\x00")
            app.undo()
            self.assertEqual(app.events[0]["scripts"][0][-3:-1], b"\x00\x01")
        finally:
            dialog.destroy()

    def test_unknown_source_shows_inspection_only_and_blocks_build(self):
        unknown = AndroidAssessment(None, False, "Unverified Android release; inspection only")
        with patch("ffarchitect.games.ffd.project.assess_android", return_value=unknown):
            self.app.set_project(Project(self.source))
        self.assertIn("INSPECTION ONLY", self.app.compatibility_status.get())
        with patch.object(self.app, "error") as error, patch("ffarchitect.gui.filedialog.asksaveasfilename") as choose:
            self.app.build()
        self.assertIn("inspection only", str(error.call_args.args[0]))
        choose.assert_not_called()

    def test_command_dialog_edits_jump_destinations(self):
        source = self.root / "branch-dialog"
        fixture(source, packets=[bytes.fromhex("3f 00 02"), bytes.fromhex("57"),
                                 bytes.fromhex("2b 00 00 00 01")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            self.assertIn("jump → block 2", dialog.details.get("1.0", "end"))
            self.assertEqual(str(dialog.apply_button["state"]), "normal")
            var, options = dialog.variables["Destination block"]
            self.assertEqual(options["3: End of script"], 3)
            self.assertIn("1: Script End", options)
            var.set("1: Script End")
            dialog.apply()
            self.assertEqual(dialog.packets[0], bytes.fromhex("3f 00 01"))
        finally:
            dialog.destroy()

    def test_command_dialog_distinguishes_indirect_call_operands(self):
        source = self.root / "call-dialog"
        fixture(source, packets=[bytes.fromhex("66 00 01 00 02 00 03")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            self.assertIn("event ID bank-2 variable 2; starting block 3", dialog.details.get("1.0", "end"))
        finally:
            dialog.destroy()

    def test_command_dialog_navigates_known_branch_from_filtered_list(self):
        source = self.root / "branch-navigation"
        fixture(source, packets=[bytes.fromhex("40 02 00 02 00 03"),
                                 bytes.fromhex("57"), bytes.fromhex("2b 00 00 00 01")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.filter("Flow")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            self.assertEqual(str(dialog.branch_button["state"]), "normal")
            dialog.branch_choice.current(1)
            dialog.update_branch_navigation()
            self.assertEqual(str(dialog.branch_button["state"]), "disabled")
            dialog.branch_choice.current(0)
            dialog.update_branch_navigation()
            dialog.go_to_branch()
            self.assertEqual(dialog.indices[dialog.blocks.curselection()[0]], 2)
            self.assertIn("Block 2", dialog.details.get("1.0", "end"))
            self.assertEqual(str(dialog.branch_button["state"]), "disabled")
        finally:
            dialog.destroy()

    def test_branch_navigation_preserves_unapplied_draft_when_cancelled(self):
        source = self.root / "branch-draft"
        fixture(source, packets=[bytes.fromhex("3b 00 01 00 00 01"), bytes.fromhex("57")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            dialog.variables["Message ID (signed)"][0].set("12")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False) as confirm:
                dialog.go_to_branch()
            confirm.assert_called_once()
            self.assertEqual(dialog.blocks.curselection(), (0,))
            self.assertEqual(dialog.variables["Message ID (signed)"][0].get(), "12")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                dialog.go_to_branch()
            self.assertEqual(dialog.indices[dialog.blocks.curselection()[0]], 1)
        finally:
            dialog.destroy()

    def test_incoming_branch_navigation_guards_drafts_and_stale_snapshots(self):
        source = self.root / "incoming-navigation"
        packets = [bytes.fromhex("3f 00 02"), bytes.fromhex("3b 00 01 00 00 02"),
                   bytes.fromhex("2b 00 00 00 01")]
        fixture(source, packets=packets)
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.filter("Screen")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            self.assertEqual([r.source_block for r in dialog.incoming_refs], [0, 1])
            self.assertIn("Fallthrough and other references are not included", dialog.details.get("1.0", "end"))
            dialog.variables["Duration (two frames per unit)"][0].set("2")
            dialog.incoming_choice.current(1)
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False):
                dialog.go_to_incoming()
            self.assertEqual(dialog.variables["Duration (two frames per unit)"][0].get(), "2")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                dialog.go_to_incoming()
            self.assertEqual(dialog.indices[dialog.blocks.curselection()[0]], 1)
            dialog.filter("Screen")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            app.project.set_command("0:0:7", 0, 2, update_fields(packets[2], {"Red": 5}))
            with patch.object(app, "error") as error:
                dialog.go_to_incoming()
            self.assertIn("changed since", str(error.call_args.args[0]))
            self.assertEqual(dialog.active_index, 2)
        finally:
            dialog.destroy()

    def test_command_draft_survives_selection_filter_and_close_cancellation(self):
        source = self.root / "command-draft"
        fixture(source, packets=[bytes.fromhex("32 00 05"), bytes.fromhex("57")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            dialog.variables["Frames"][0].set("unfinished")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False) as confirm:
                dialog.blocks.selection_clear(0, "end")
                dialog.blocks.selection_set(1)
                dialog.show_block()
                self.assertEqual(dialog.blocks.curselection(), (0,))
                self.assertFalse(dialog.filter("Flow"))
                dialog.close()
                self.assertEqual(confirm.call_count, 3)
            self.assertTrue(dialog.winfo_exists())
            self.assertEqual(dialog.variables["Frames"][0].get(), "unfinished")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                dialog.blocks.selection_clear(0, "end")
                dialog.blocks.selection_set(1)
                dialog.show_block()
            self.assertEqual(dialog.active_index, 1)
            self.assertEqual(dialog.variables, {})
            dialog.blocks.selection_clear(0, "end")
            dialog.blocks.selection_set(0)
            dialog.show_block()
            dialog.variables["Frames"][0].set("8")
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                dialog.close()
            self.assertFalse(dialog.winfo_exists())
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_command_drafts_block_save_build_and_guard_app_transitions(self):
        source = self.root / "app-command-draft"
        fixture(source, packets=[bytes.fromhex("32 00 05")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        first = CommandDialog(app, 0)
        second = CommandDialog(app, 0)
        try:
            for dialog in (first, second):
                dialog.blocks.selection_set(0)
                dialog.show_block()
            second.variables["Frames"][0].set("8")
            with patch("ffarchitect.gui.messagebox.showinfo") as info, \
                    patch("ffarchitect.gui.filedialog.asksaveasfilename") as save_path, \
                    patch("ffarchitect.gui.filedialog.askdirectory") as directory:
                app.save_project()
                app.build()
                self.assertEqual(info.call_count, 2)
                save_path.assert_not_called()
                directory.assert_not_called()
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False), \
                    patch("ffarchitect.gui.filedialog.askdirectory") as directory:
                app.open_folder()
                app.close()
                directory.assert_not_called()
            self.assertTrue(app.winfo_exists())
            self.assertTrue(second.has_draft())
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True), \
                    patch("ffarchitect.gui.filedialog.askdirectory", return_value=""):
                app.open_folder()
            self.assertTrue(second.has_draft())
            app.set_project(Project(self.source))
            with patch("ffarchitect.gui.messagebox.showinfo") as info, \
                    patch("ffarchitect.gui.filedialog.asksaveasfilename", return_value="") as save_path:
                app.save_project()
                info.assert_not_called()
                save_path.assert_called_once()
            self.assertTrue(second.has_draft())
            first.destroy()
            second.destroy()
            self.assertTrue(app.can_discard())
        finally:
            for dialog in (first, second):
                if dialog.winfo_exists():
                    dialog.destroy()

    def test_event_property_drafts_guard_dialogs_and_application_actions(self):
        app = self.app
        app.event_list.selection_set(0)
        appearance = AppearanceDialog(app, 0)
        movement = MovementDialog(app, 0)
        sprite = SpriteDialog(app, 0)
        try:
            cases = (
                (appearance, appearance.timer_enabled, True),
                (movement, movement.values[0][0],
                 next(label for label, value in movement.values[0][1].items() if value == 2)),
                (sprite, sprite.model, "unfinished"),
            )
            for dialog, variable, changed in cases:
                original = variable.get()
                variable.set(changed)
                self.assertTrue(dialog.has_draft())
                with patch("ffarchitect.gui.messagebox.askyesno", return_value=False) as confirm:
                    dialog.close()
                confirm.assert_called_once()
                self.assertTrue(dialog.winfo_exists())
                with patch("ffarchitect.gui.messagebox.showinfo") as info, \
                        patch("ffarchitect.gui.filedialog.asksaveasfilename") as save, \
                        patch("ffarchitect.gui.filedialog.askdirectory") as build:
                    app.save_project()
                    app.build()
                    self.assertEqual(info.call_count, 2)
                    save.assert_not_called()
                    build.assert_not_called()
                variable.set(original)
                self.assertFalse(dialog.has_draft())
            for _dialog, variable, changed in cases:
                variable.set(changed)
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False):
                self.assertFalse(app.can_discard())
                app.close()
            self.assertTrue(app.winfo_exists())
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True), \
                    patch("ffarchitect.gui.filedialog.askdirectory", return_value=str(self.source)):
                app.open_folder()
            self.assertTrue(all(dialog.winfo_exists() and dialog.has_draft()
                                for dialog in (appearance, movement, sprite)))
            with patch.object(app, "error") as error:
                movement.apply()
            self.assertIn("Project changed", str(error.call_args.args[0]))
        finally:
            for dialog in (appearance, movement, sprite):
                if dialog.winfo_exists():
                    dialog.destroy()

    def test_all_map_diagnostics_window_reports_preexisting_findings(self):
        source = self.root / "all-diagnostics"
        fixture(source, packets=[bytes.fromhex("2b 00 00 00 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.filter.set("not in map names")
        app.check_all_maps()
        window = next(child for child in app.winfo_children()
                      if isinstance(child, tkinter.Toplevel) and child.title() == "All-map diagnostics")
        try:
            label = next(child for child in window.winfo_children() if child.winfo_class() == "TLabel")
            self.assertIn("not a full compatibility check", label.cget("text"))
            frames = [child for child in window.winfo_children() if child.winfo_class() == "TFrame"]
            frame = next(child for child in frames
                         if any(isinstance(widget, tkinter.Text) for widget in child.winfo_children()))
            text = next(child for child in frame.winfo_children() if isinstance(child, tkinter.Text))
            self.assertIn("Map 0:0:7, event 9 (index 0), block 0 — preexisting", text.get("1.0", "end"))
            choices = next(widget for child in frames for widget in child.winfo_children()
                           if isinstance(widget, tkinter.Listbox))
            button = next(child for child in window.winfo_children()
                          if child.winfo_class() == "TButton" and child.cget("text") == "Go to selected finding")
            choices.selection_set(0)
            button.invoke()
            self.assertEqual(app.current.ref.key, "0:0:7")
            self.assertEqual(app.event_list.curselection(), (0,))
            command = app.command_windows[-1]
            self.assertEqual(command.blocks.curselection(), (0,))
            command.destroy()
            app.project.set_command("0:0:7", 0, 0, bytes.fromhex("2b 00 00 00 01"))
            with patch.object(app, "error") as error:
                button.invoke()
            self.assertIn("no longer current", str(error.call_args.args[0]))
        finally:
            window.destroy()

    def test_finding_navigation_does_not_discard_unapplied_event_properties(self):
        source = self.root / "finding-draft"
        fixture(source, packets=[bytes.fromhex("2b 00 00 00 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        app.show_event()
        finding = all_map_findings(app.project)[0]
        app.event_x.set("unfinished")
        with patch("ffarchitect.gui.messagebox.askyesno", return_value=False) as confirm:
            app.open_finding(app.project, finding)
        confirm.assert_called_once()
        self.assertEqual(app.event_x.get(), "unfinished")
        self.assertEqual(app.command_windows, [])
        old_project = app.project
        app.set_project(Project(self.source))
        with patch.object(app, "error") as error:
            app.open_finding(old_project, finding)
        self.assertIn("project changed", str(error.call_args.args[0]).lower())

    def test_appearance_finding_selects_event_without_opening_command(self):
        source = self.root / "finding-appearance"
        original = bytearray(fixture(source))
        original[event_offsets(original)[0] + 34] = 1
        (source / "mpk0_0.dat").write_bytes(original)
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        finding = all_map_findings(app.project)[0]
        self.assertIsNone(finding["block_index"])
        app.open_finding(app.project, finding)
        self.assertEqual(app.event_list.curselection(), (0,))
        self.assertEqual(app.command_windows, [])

    def test_android_asset_comparison_window_warns_against_version_claim(self):
        other = self.root / "compare-gui"
        fixture(other)
        (other / "boot_data.dat").write_bytes(b"different asset")
        app = self.app
        with patch("ffarchitect.gui.filedialog.askdirectory", return_value=str(other)):
            app.compare_android_assets()
        window = next(child for child in app.winfo_children()
                      if isinstance(child, tkinter.Toplevel)
                      and child.title() == "Android asset fingerprint comparison")
        try:
            label = next(child for child in window.winfo_children() if child.winfo_class() == "TLabel")
            self.assertIn("do not establish an Android release", label.cget("text"))
            frame = next(child for child in window.winfo_children() if child.winfo_class() == "TFrame")
            text = next(child for child in frame.winfo_children() if isinstance(child, tkinter.Text))
            self.assertIn("database boot_data.dat: missing-left", text.get("1.0", "end"))
        finally:
            window.destroy()

    def test_command_dialog_named_item_picker_and_raw_id(self):
        source = self.root / "named-command"
        fixture(source, packets=[bytes.fromhex("08 00 00 01 00 02")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        with patch.object(app.context, "rows", return_value=[Row(1, "Potion"), Row(5, "Elixir")]):
            dialog = CommandDialog(app, 0)
            try:
                dialog.blocks.selection_set(0)
                dialog.show_block()
                variable, choices = dialog.variables["Item ID"]
                self.assertEqual(variable.get(), "Potion [1]")
                self.assertEqual(choices["Elixir [5]"], 5)
                variable.set("Elixir [5]")
                dialog.apply()
                self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("08 00 00 05 00 02"))
                app.undo()
                self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("08 00 00 01 00 02"))
            finally:
                dialog.destroy()

    def test_sprite_dialog_selection_undo_and_missing_image(self):
        Image.new("RGBA", (16, 16), "blue").save(self.source / "fldchr25_2.png")
        app = self.app
        app.event_list.selection_set(0)
        app.show_event()
        dialog = SpriteDialog(app, 0)
        try:
            dialog.choice.set("Character graphic [25:2]")
            dialog.select_sprite()
            self.assertEqual((dialog.model.get(), dialog.variant.get()), ("25", "2"))
            dialog.apply()
            self.assertEqual((app.events[0]["chara_img"], app.events[0]["chara_var"]), (25, 2))
            app.undo()
            self.assertEqual((app.events[0]["chara_img"], app.events[0]["chara_var"]), (0, 0))
            app.redo()
            self.assertEqual((app.events[0]["chara_img"], app.events[0]["chara_var"]), (25, 2))
            dialog = SpriteDialog(app, 0)
            dialog.model.set("999")
            dialog.variant.set("3")
            with patch("ffarchitect.gui.messagebox.showerror") as error:
                dialog.apply()
            self.assertIn("missing", error.call_args.args[1])
            self.assertEqual((app.events[0]["chara_img"], app.events[0]["chara_var"]), (25, 2))
            dialog.model.set("0")
            dialog.variant.set("0")
            app.set_project(Project(self.source))
            with patch("ffarchitect.gui.messagebox.showerror") as error:
                dialog.apply()
            self.assertIn("Project changed", error.call_args.args[1])
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_branch_graph_routes_to_guarded_navigation(self):
        dialog = CommandDialog(self.app, 0)
        try:
            with patch("ffarchitect.gui.choose_flow_block", return_value=1), patch.object(dialog, "go_to_block") as navigate:
                dialog.open_flow_view()
                navigate.assert_called_once_with(1)
            with patch("ffarchitect.gui.choose_flow_block", return_value=None), patch.object(dialog, "go_to_block") as navigate:
                dialog.open_flow_view()
                navigate.assert_not_called()
        finally:
            dialog.destroy()

    def test_command_search_routes_to_guarded_navigation(self):
        app = self.app
        dialog = CommandDialog(app, 0)
        try:
            with patch("ffarchitect.gui.choose_label", side_effect=lambda parent, title, choices, current: next(iter(choices))), patch.object(dialog, "go_to_block") as navigate:
                dialog.search_commands()
                navigate.assert_called_once_with(0)
            with patch("ffarchitect.gui.choose_label", return_value=None), patch.object(dialog, "go_to_block") as navigate:
                dialog.search_commands()
                navigate.assert_not_called()
        finally:
            dialog.destroy()

    def test_transfer_dialog_named_map_picker(self):
        source = self.root / "transfer-command"
        fixture(source, packets=[bytes.fromhex("41 00 00 01 00 00 00 01 00 01 00 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.map_names["0:0:7"] = "Example"
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            variable, choices = dialog.variables["Map ID"]
            label = "Example [0:0:7]"
            self.assertEqual(choices[label], 7)
            variable.set(label)
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0][2:4], b"\x00\x07")
        finally:
            dialog.destroy()

    def test_party_lineup_dialog_scroll_edit_undo_and_build(self):
        source = self.root / "party-command"
        original = fixture(source, packets=[bytes.fromhex("17 ff 00 ff 00 ff 00 ff 00 ff 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        with patch("ffarchitect.gui.named_choices", return_value={"3: Hero": 3}):
            dialog = CommandDialog(app, 0)
            try:
                dialog.blocks.selection_set(0)
                dialog.show_block()
                app.update()
                variable, choices = dialog.variables["Party slot 0 (-1 = empty)"]
                self.assertEqual(variable.get(), "-1: Empty")
                variable.set("3: Hero")
                dialog.variables["Party slot 0 value"][0].set("8")
                dialog.field_canvas.event_generate("<MouseWheel>", delta=-120)
                app.update()
                self.assertGreater(dialog.field_canvas.yview()[0], 0)
                dialog.field_canvas.yview_moveto(0)
                last_control = dialog.field_contents.grid_slaves(row=9, column=1)[0]
                last_control.event_generate("<FocusIn>")
                app.update()
                self.assertGreater(dialog.field_canvas.yview()[0], 0)
                dialog.apply()
                expected = bytes.fromhex("17 03 08 ff 00 ff 00 ff 00 ff 00")
                self.assertEqual(app.events[0]["scripts"][0], expected)
                app.undo()
                self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("17 ff 00 ff 00 ff 00 ff 00 ff 00"))
                app.redo()
                saved = self.root / "party.ffarchitect"
                app.project.save(saved)
                restored = Project.load(saved)
                output = self.root / "party-built"
                restored.build(output)
                built = (output / "mpk0_0.dat").read_bytes()
                self.assertEqual(parse_android_event_pack(built)["events"][0]["scripts"][0], expected)
                self.assertEqual((source / "mpk0_0.dat").read_bytes(), original)
            finally:
                dialog.destroy()

    def test_heal_whole_party_and_call_event_selectors(self):
        source = self.root / "call-command"
        fixture(source, packets=[bytes.fromhex("13 ff"), bytes.fromhex("66 00 00 00 09 00 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        with patch("ffarchitect.gui.named_choices", return_value={"3: Hero": 3}):
            dialog = CommandDialog(app, 0)
            try:
                dialog.blocks.selection_set(0)
                dialog.show_block()
                self.assertEqual(dialog.variables["Character ID (-1 = whole party)"][0].get(),
                                 "-1: Whole party")
                dialog.blocks.selection_clear(0, "end")
                dialog.blocks.selection_set(1)
                dialog.show_block()
                variable, choices = dialog.variables["Called event ID"]
                label = next(label for label, value in choices.items() if value == 9)
                self.assertIn("[ID 9, entry 0]", label)
                variable.set("257")
                dialog.variables["Starting block"][0].set("11")
                dialog.apply()
                self.assertEqual(app.events[0]["scripts"][1], bytes.fromhex("66 00 00 01 01 00 0b"))
                app.undo()
                self.assertEqual(app.events[0]["scripts"][1], bytes.fromhex("66 00 00 00 09 00 00"))
            finally:
                dialog.destroy()

    def test_message_dialog_apply_history_and_unapplied_drafts(self):
        (self.source / "msg0.msd").write_bytes(message_fixture())
        app = self.app
        dialog = MessageDialog(app, 0)
        try:
            self.assertEqual(dialog.values(), ("Hello", "Hero"))
            dialog.text.delete("1.0", "end")
            dialog.text.insert("1.0", "Updated")
            with patch("ffarchitect.gui.messagebox.showinfo") as info:
                app.save_project()
                info.assert_called_once()
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=False):
                self.assertFalse(app.can_discard())
                dialog.ident.set("1")
                dialog.load_record()
                self.assertEqual(dialog.loaded[1], 0)
                dialog.move_record(1)
                self.assertEqual(dialog.loaded[1], 0)
            dialog.apply()
            self.assertTrue(app.dirty)
            self.assertEqual(app.project.message_record(0, 0), ("Updated", "Hero"))
            app.undo()
            self.assertFalse(app.dirty)
            self.assertEqual(app.project.message_record(0, 0), ("Hello", "Hero"))
            app.redo()
            self.assertEqual(app.project.message_record(0, 0), ("Updated", "Hero"))
            dialog.text.delete("1.0", "end")
            dialog.text.insert("1.0", "Stale edit")
            app.undo()
            with patch.object(app, "error") as error:
                dialog.apply()
            self.assertIn("changed", str(error.call_args.args[0]))
            with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                dialog.move_record(1)
            self.assertEqual(dialog.loaded[1], 1)
            self.assertEqual(dialog.values(), ("slot14", "slot15"))
        finally:
            dialog.destroy()

    def test_appearance_dialog_and_history(self):
        app = self.app
        app.event_list.selection_set(0)
        dialog = AppearanceDialog(app, 0)
        try:
            _offset, enabled, variables, choice, _choices = dialog.groups[0]
            enabled.set(True)
            variables[0].set("1")
            variables[1].set("7")
            choice.set("1: On")
            dialog.apply()
            self.assertEqual(app.events[0]["header"][9:14], bytes.fromhex("01 01 00 07 01"))
            app.undo()
            self.assertEqual(app.events[0]["header"][9:14], bytes(5))
            app.redo()
            self.assertEqual(app.events[0]["header"][9:14], bytes.fromhex("01 01 00 07 01"))
            dialog = AppearanceDialog(app, 0)
            dialog.groups[0][1].set(False)
            dialog.apply()
            self.assertEqual(app.events[0]["header"][9:14], bytes(5))
            app.undo()
            self.assertEqual(app.events[0]["header"][9:14], bytes.fromhex("01 01 00 07 01"))
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_character_movement_dialog_and_history(self):
        app = self.app
        app.event_list.selection_set(0)
        dialog = MovementDialog(app, 0)
        stale = MovementDialog(app, 0)
        try:
            for (variable, choices), value in zip(dialog.values, (2, 1, 5, 3)):
                variable.set(next(label for label, choice in choices.items() if choice == value))
            dialog.apply()
            self.assertEqual(tuple(app.events[0][name] for name in ("move_type", "facing", "speed", "freq")),
                             (2, 1, 5, 3))
            app.undo()
            self.assertEqual(tuple(app.events[0][name] for name in ("move_type", "facing", "speed", "freq")),
                             (0, 0, 0, 0))
            app.redo()
            self.assertEqual(tuple(app.events[0][name] for name in ("move_type", "facing", "speed", "freq")),
                             (2, 1, 5, 3))
            with patch.object(app, "error") as error:
                stale.apply()
            self.assertIn("changed", str(error.call_args.args[0]))
        finally:
            if dialog.winfo_exists():
                dialog.destroy()
            if stale.winfo_exists():
                stale.destroy()

    def test_other_appearance_controls_and_undo(self):
        app = self.app
        app.event_list.selection_set(0)
        with patch("ffarchitect.gui.named_choices", side_effect=[{"5: Potion": 5}, {"3: Hero": 3}]):
            dialog = AppearanceDialog(app, 0)
        try:
            dialog.other_groups[0][1].set(True)
            dialog.other_groups[0][2].set("5: Potion")
            dialog.other_groups[1][1].set(True)
            dialog.other_groups[1][2].set("3: Hero")
            dialog.timer_enabled.set(True)
            dialog.timer_ticks.set("30")
            dialog.timer_mode.set("3: Below threshold")
            dialog.apply()
            self.assertEqual(app.events[0]["header"][28:40],
                             bytes.fromhex("01 00 05 01 00 03 01 00 00 00 1e 03"))
            app.undo()
            self.assertEqual(app.events[0]["header"][28:40], bytes(12))
            app.redo()
            self.assertEqual(app.events[0]["header"][28:40],
                             bytes.fromhex("01 00 05 01 00 03 01 00 00 00 1e 03"))
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_event_status_mask_picker_preserves_signed_high_bit(self):
        source = self.root / "status-mask-command"
        fixture(source, packets=[bytes.fromhex("12 00 01 80 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            dialog.blocks.selection_set(0)
            dialog.show_block()
            variable, _ = dialog.variables["Status mask (signed)"]
            button = next(widget for widget in dialog.field_contents.winfo_children()
                          if widget.winfo_class() == "TButton" and widget.cget("text") == "Choose...")
            button.invoke()
            picker = next(widget for widget in dialog.winfo_children() if isinstance(widget, MaskDialog))
            picker.flags[0].set(True)
            picker.apply()
            self.assertEqual(variable.get(), "-32767")
            dialog.apply()
            self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("12 00 01 80 01"))
            app.undo()
            self.assertEqual(app.events[0]["scripts"][0], bytes.fromhex("12 00 01 80 00"))
            dialog.show_block()
            variable, _ = dialog.variables["Status mask (signed)"]
            picker = MaskDialog(dialog, variable, ("Poison",), 16, signed=True)
            variable.set("3")
            with patch("ffarchitect.core.mask_dialog.messagebox.showerror") as error:
                picker.apply()
            error.assert_called_once()
            self.assertEqual(variable.get(), "3")
            picker.destroy()
        finally:
            dialog.destroy()

    def test_command_story_message_link_excludes_system_messages(self):
        source = self.root / "message-command"
        fixture(source, packets=[bytes.fromhex("00 00 00 00 00 00 10 00"),
                                 bytes.fromhex("00 00 00 00 00 00 00 00"),
                                 bytes.fromhex("3b 00 01 00 00 00"),
                                 bytes.fromhex("3b 00 01 01 00 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        app = self.app
        app.set_project(Project(source))
        app.maps.selection_set(0)
        app.select_map()
        app.event_list.selection_set(0)
        dialog = CommandDialog(app, 0)
        try:
            for index, state in enumerate(("normal", "disabled", "normal", "disabled")):
                dialog.blocks.selection_clear(0, "end")
                dialog.blocks.selection_set(index)
                dialog.show_block()
                self.assertEqual(str(dialog.message_button["state"]), state)
                if state == "normal":
                    with patch("ffarchitect.gui.MessageDialog") as opened:
                        dialog.open_message()
                    self.assertEqual(opened.call_args.args[1:], (0, 0 if index == 0 else 1))
        finally:
            dialog.destroy()

    def test_zoom_accepts_whole_factors_only_and_restores_selection(self):
        app = self.app
        for bad in ("16", "1.5\u00d7", "4\u00d7"):
            app.zoom.set(bad)
            with patch.object(app, "error") as error:
                app.change_zoom()
            error.assert_called_once()
            self.assertEqual((app.zoom_factor, app.tile_px, app.zoom.get()), (1, 16, "1\u00d7"))
        app.zoom.set("3\u00d7")
        app.change_zoom()
        self.assertEqual(app.tile_px, 48)

    def test_failed_map_selection_clears_previous_map_controls(self):
        app = self.app
        app.event_list.selection_set(0)
        app.show_event()
        app.cursor.set("Tile 0, 0")
        with patch.object(app.project, "map", side_effect=ValueError("Invalid map")):
            with patch.object(app, "error") as error:
                app.select_map()
        self.assertIsNone(app.current)
        self.assertEqual(app.event_list.size(), 0)
        self.assertEqual((app.event_x.get(), app.event_y.get(), app.trigger_choice.get()), ("", "", ""))
        self.assertEqual((app.layer.get(), app.cursor.get()), ("", ""))
        self.assertFalse(app.palette_canvas.find_all())
        error.assert_called_once()

    def test_fill_is_one_undoable_action_and_does_not_drag(self):
        app = self.app
        app.project.paint("0:0:7", 0, 1, 0, 1)
        app.project.paint("0:0:7", 0, 0, 1, 1)
        app.render_map()
        app.tile_tool.set("Fill")
        app.selected_tile = 7
        app.canvas_click(SimpleNamespace(x=1, y=1))
        m = app.current
        self.assertEqual([app.project.effective_tile(m, 0, x, y)
                          for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))], [7, 7, 7, 4])
        self.assertEqual(len(app.undo_stack), 1)
        app.canvas_drag(SimpleNamespace(x=20, y=20))
        self.assertEqual(app.project.effective_tile(m, 0, 1, 1), 4)
        app.undo()
        self.assertEqual([app.project.effective_tile(m, 0, x, y)
                          for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))], [1, 1, 1, 4])
        app.redo()
        self.assertEqual(app.project.effective_tile(m, 0, 1, 0), 7)
        self.assertEqual(app.project.effective_tile(m, 0, 1, 1), 4)
        self.assertEqual(len(app.undo_stack), 1)

    def test_fill_rejects_source_changed_since_map_was_opened(self):
        app = self.app
        pack = self.source / "mpk0_0.dat"
        changed = bytearray(pack.read_bytes())
        changed[app.current.cell_offset(0, 0, 0)] = 9
        pack.write_bytes(changed)
        app.tile_tool.set("Fill")
        app.selected_tile = 7
        with patch.object(app, "error") as error:
            app.canvas_click(SimpleNamespace(x=1, y=1))
        self.assertIn("changed since it was opened", str(error.call_args.args[0]))
        self.assertEqual(app.project.edits, {})
        self.assertEqual(app.undo_stack, [])

    def test_palette_brush_and_stamp_footprint(self):
        app = self.app
        app.palette_brush_mode.set(True)
        app.palette_press(SimpleNamespace(x=40, y=8))
        app.palette_motion(SimpleNamespace(x=24, y=8))
        self.assertTrue(app.palette_canvas.find_withtag("palette-brush-preview"))
        app.palette_release(SimpleNamespace(x=24, y=8))
        self.assertEqual(app.tile_brush.words, (1, 2))
        self.assertEqual(app.tile_tool.get(), "Stamp")
        self.assertFalse(app.palette_canvas.find_withtag("palette-brush-preview"))
        app.canvas_motion(SimpleNamespace(x=8, y=24))
        mark = app.canvas.find_withtag("stamp-footprint")
        self.assertEqual(len(mark), 1)
        self.assertEqual(app.canvas.itemcget(mark[0], "outline"), "#66e5ff")
        app.canvas_motion(SimpleNamespace(x=24, y=24))
        mark = app.canvas.find_withtag("stamp-footprint")
        self.assertEqual(app.canvas.itemcget(mark[0], "outline"), "#ff6666")
        app.leave_map()
        self.assertFalse(app.canvas.find_withtag("stamp-footprint"))
        app.palette_press(SimpleNamespace(x=24, y=8))
        self.assertEqual(app.escape_rectangle(), "break")
        app.palette_release(SimpleNamespace(x=40, y=8))
        self.assertEqual(app.tile_brush.words, (1, 2))
        self.assertEqual(app.project.edits, {})

    def test_tile_selection_copy_mirror_stamp_and_history(self):
        app = self.app
        app.tile_tool.set("Select")
        app.canvas_click(SimpleNamespace(x=24, y=8))
        app.canvas_drag(SimpleNamespace(x=8, y=8))
        app.canvas_release(SimpleNamespace(x=8, y=8))
        self.assertTrue(app.canvas.find_withtag("tile-selection"))
        self.assertEqual(app.project.edits, {})
        app.copy_tile_selection()
        self.assertEqual(app.tile_brush.words, (1, 2))
        self.assertEqual(app.tile_tool.get(), "Stamp")
        app.brush_mirror_x.set(True)
        app.canvas_click(SimpleNamespace(x=8, y=24))
        self.assertEqual([app.project.effective_tile(app.current, 0, x, 1) for x in (0, 1)], [2, 1])
        self.assertEqual(len(app.undo_stack), 1)
        app.undo()
        self.assertEqual(app.project.edits, {})
        app.redo()
        self.assertEqual([app.project.effective_tile(app.current, 0, x, 1) for x in (0, 1)], [2, 1])
        with patch.object(app, "error") as error:
            app.canvas_click(SimpleNamespace(x=24, y=24))
            error.assert_called_once()
        self.assertEqual(len(app.undo_stack), 1)
        app.hidden_layers.add(0)
        app.stamp_tiles(SimpleNamespace(x=8, y=8))
        self.assertEqual(len(app.undo_stack), 1)
        app.set_project(Project(self.source))
        self.assertIsNone(app.tile_brush)

    def test_rectangle_reverse_drag_clips_undoes_and_builds(self):
        app = self.app
        app.tile_tool.set("Rectangle")
        app.selected_tile = 7
        app.canvas_click(SimpleNamespace(x=24, y=24))
        app.canvas_drag(SimpleNamespace(x=-10, y=-10))
        self.assertTrue(app.canvas.find_withtag("rectangle-preview"))
        self.assertEqual(app.project.edits, {})
        app.canvas_release(SimpleNamespace(x=-10, y=-10))
        self.assertFalse(app.canvas.find_withtag("rectangle-preview"))
        self.assertEqual(len(app.undo_stack), 1)
        m = app.current
        self.assertEqual([app.project.effective_tile(m, 0, x, y)
                          for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))], [7, 7, 7, 7])
        app.undo()
        self.assertEqual(app.project.edits, {})
        app.redo()
        saved = self.root / "rectangle.ffarchitect"
        app.project.save(saved)
        restored = Project.load(saved)
        output = self.root / "built"
        restored.build(output)
        built = Project(output).map("0:0:7")
        self.assertEqual([built.tile(0, x, y) for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))],
                         [7, 7, 7, 7])
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), m.raw)

    def test_rectangle_cancels_and_rejects_changed_source(self):
        app = self.app
        app.tile_tool.set("Rectangle")
        app.selected_tile = 7
        app.canvas_click(SimpleNamespace(x=1, y=1))
        self.assertEqual(app.escape_rectangle(), "break")
        app.canvas_release(SimpleNamespace(x=20, y=20))
        self.assertEqual(app.project.edits, {})
        app.canvas_click(SimpleNamespace(x=1, y=1))
        app.tile_tool.set("Pencil")
        app.canvas_release(SimpleNamespace(x=20, y=20))
        self.assertEqual(app.project.edits, {})
        app.tile_tool.set("Rectangle")
        app.canvas_click(SimpleNamespace(x=1, y=1))
        app.layer.set("1")
        app.canvas_release(SimpleNamespace(x=20, y=20))
        self.assertEqual(app.project.edits, {})
        app.layer.set("0")
        app.canvas_click(SimpleNamespace(x=1, y=1))
        app.change_tab()
        app.canvas_release(SimpleNamespace(x=20, y=20))
        self.assertEqual(app.project.edits, {})
        app.canvas_click(SimpleNamespace(x=1, y=1))
        pack = self.source / "mpk0_0.dat"
        changed = bytearray(pack.read_bytes())
        changed[app.current.cell_offset(0, 0, 0)] = 9
        pack.write_bytes(changed)
        with patch.object(app, "error") as error:
            app.canvas_release(SimpleNamespace(x=20, y=20))
        self.assertIn("changed since it was opened", str(error.call_args.args[0]))
        self.assertFalse(app.canvas.find_withtag("rectangle-preview"))
        self.assertEqual(app.project.edits, {})
        self.assertEqual(app.undo_stack, [])

    def test_grid_remains_visible_after_zoom_and_can_be_hidden(self):
        app = self.app
        app.show_grid.set(True)
        app.draw_grid()
        self.assertEqual(len(app.canvas.find_withtag("tile-grid")), 6)
        app.zoom.set("3\u00d7")
        app.change_zoom()
        self.assertEqual(len(app.canvas.find_withtag("tile-grid")), 6)
        app.tabs.select(app.event_tab)
        app.update_idletasks()
        app.change_tab()
        app.draw_grid()
        items = app.canvas.find_all()
        self.assertLess(items.index(app.canvas.find_withtag("tile-grid")[-1]),
                        items.index(app.canvas.find_withtag("event-marker")[0]))
        app.show_grid.set(False)
        app.draw_grid()
        self.assertFalse(app.canvas.find_withtag("tile-grid"))

    def test_localized_map_names_and_search_keep_map_identity(self):
        app = self.app
        raw = bytearray((self.source / "mpk0_0.dat").read_bytes())
        raw[6:8] = (1).to_bytes(2, "big")
        (self.source / "mpk0_0.dat").write_bytes(raw)
        (self.source / "system_message.msd").write_bytes(b"synthetic")
        names = {"MapName": [{}, {"en": "Example Place\nFloor 1"}], "Character": [{"en": "Hero"}]}
        with patch("ffarchitect.gui.parse_system_message_msd", return_value=names):
            app.set_project(Project(self.source))
        self.assertEqual(app.maps.get(0), "Example Place Floor 1 [0:0:7]")
        app.filter.set("example")
        self.assertEqual(app.map_keys, ["0:0:7"])
        app.maps.selection_set(0)
        app.select_map()
        self.assertEqual(app.current.ref.key, "0:0:7")
        app.filter.set("0:0:7")
        self.assertEqual(app.maps.size(), 1)
        app.filter.set("missing")
        self.assertEqual(app.maps.size(), 0)

    def test_map_without_localization_has_explicit_fallback(self):
        app = self.app
        app.set_project(Project(self.source))
        self.assertEqual(app.maps.get(0), "Unnamed map [0:0:7]")
        self.assertIn("localized names unavailable", app.status.get())
        app.filter.set("0:0:7")
        self.assertEqual(app.maps.size(), 1)

    def test_database_tabs_search_names_details_and_links(self):
        app = self.app
        (self.source / "chara_set.dat").write_bytes(b"synthetic")
        app.character_names = [{"en": "Hero"}, {"en": "Friend"}]
        characters = [{"id": 0, "name": "Source name", "level": 1},
                      {"id": 1, "name": "Other source", "level": 5}]
        job = Row(4, "Knight", body=b"\x01\xff", fields={"hp_pct": 120},
                  links=[("command", "commands", 2)])
        command = Row(2, "Attack", fields={"default_action": 1})
        with patch("ffarchitect.games.ffd.database.parse_chara_set_android", return_value=characters), \
             patch.object(app.context, "rows", side_effect=lambda key: {"jobs": [job], "commands": [command]}[key]):
            app.open_database()
            browser = app.database_window
            groups = [browser.notebook.tab(tab, "text") for tab in browser.notebook.tabs()]
            self.assertEqual(groups, ["Characters", "Equipment", "Skills", "Battles"])
            sections = {group: [tabs.tab(tab, "text") for tab in tabs.tabs()]
                        for group, (_container, tabs) in browser.groups.items()}
            self.assertEqual(sections["Characters"], ["Characters", "Jobs"])
            self.assertEqual(sections["Equipment"], ["Items and equipment"])
            self.assertEqual(sections["Skills"], ["Magic", "Abilities", "Commands"])
            self.assertEqual(sections["Battles"], ["Monsters", "Formations", "Animations",
                                                   "Effects", "Backgrounds", "Textures"])
            self.assertEqual(set(browser.views), {"characters", "jobs", "items", "magic",
                                                  "abilities", "commands", "monsters"})
            chars = browser.views["characters"]
            self.assertEqual(chars["rows"].get(0), "0: Hero")
            chars["search"].set("friend")
            self.assertEqual(chars["rows"].size(), 1)
            chars["rows"].selection_set(0)
            browser.show_row("characters")
            details = chars["text"].get("1.0", "end")
            self.assertIn("Friend", details)
            self.assertIn("Other source", details)
            chars["raw"].set(True)
            browser.show_row("characters")
            self.assertEqual(json.loads(chars["text"].get("1.0", "end"))["level"], 5)
            browser.load("jobs")
            jobs = browser.views["jobs"]
            jobs["rows"].selection_set(0)
            browser.show_row("jobs")
            self.assertIn("Hp pct: 120", jobs["text"].get("1.0", "end"))
            jobs["raw"].set(True)
            browser.show_row("jobs")
            self.assertEqual(json.loads(jobs["text"].get("1.0", "end"))["body_hex"], "01ff")
            with patch.object(app.graphics, "database", return_value=(Image.new("RGBA", (8, 8), "red"), "Graphic")):
                browser.show_row("jobs")
                self.assertIsNotNone(jobs["preview"].image)
                self.assertEqual(jobs["preview_text"].get(), "Graphic")
            jobs["links"].selection_set(0)
            browser.open_link("jobs")
            commands = browser.views["commands"]
            self.assertEqual(commands["rows"].curselection(), (0,))
            self.assertIn("Attack", commands["text"].get("1.0", "end"))
            app.set_project(Project(self.source))
            self.assertIsNone(app.database_window)

    def test_database_reports_missing_files_and_source_name_fallback(self):
        app = self.app
        app.open_database()
        browser = app.database_window
        self.assertIn("Missing chara_set.dat", browser.views["characters"]["summary"].get())
        browser.load("jobs")
        self.assertIn("boot_data.dat", browser.views["jobs"]["summary"].get())
        (self.source / "chara_set.dat").write_bytes(b"synthetic")
        with patch("ffarchitect.games.ffd.database.parse_chara_set_android",
                   return_value=[{"id": 0, "name": "Source name"}]):
            browser.load("characters")
        self.assertEqual(browser.views["characters"]["rows"].get(0), "0: Source name")

    def test_event_sprite_overlay_and_selection_preview(self):
        app = self.app
        image = Image.new("RGBA", (16, 24), "red")
        image.info["ffarchitect_frame_origin"] = (-8, -24)
        with patch.object(app.graphics, "event", return_value=(image, "Representative frame: synthetic")):
            app.tabs.select(app.event_tab)
            app.draw_event_markers()
            self.assertEqual(len(app.canvas.find_withtag("event-sprite")), 1)
            item = app.canvas.find_withtag("event-sprite")[0]
            self.assertEqual(app.canvas.itemcget(item, "anchor"), "nw")
            self.assertEqual(app.canvas.coords(item), [4.0, 4.0])
            self.assertIn("1/1", app.event_sprite_note.get())
            app.event_list.selection_set(0)
            app.show_event()
            self.assertIsNotNone(app.event_preview.image)
            app.event_list.selection_clear(0, "end")
            app.show_event()
            self.assertIsNone(app.event_preview.image)
            self.assertEqual(app.event_preview_text.get(), "Select an event.")
            app.show_event_sprites.set(False)
            app.draw_event_markers()
            self.assertFalse(app.canvas.find_withtag("event-sprite"))
            self.assertEqual(app.event_sprite_note.get(), "Actor graphics hidden.")
            app.tabs.select(app.palette_tab)
            app.draw_event_markers()
            self.assertFalse(app.event_photos)
        app.tabs.select(app.event_tab)
        app.show_event_sprites.set(True)
        with patch.object(app.graphics, "event", side_effect=ValueError("Missing graphic")):
            app.draw_event_markers()
            app.event_list.selection_set(0)
            app.show_event()
            self.assertIn("0/1", app.event_sprite_note.get())
            self.assertIn("Missing graphic", app.event_preview_text.get())


if __name__ == "__main__":
    unittest.main()
