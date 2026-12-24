"""Retail-data verification (local only; skipped unless retail folders are configured).

Set one or both of:

    FFARCHITECT_RETAIL_119=<extracted Android 1.1.9 OBB folder>
    FFARCHITECT_RETAIL_120=<extracted Android 1.2.0 OBB folder>

and, for the OBB rebuild check, the matching original OBB files:

    FFARCHITECT_RETAIL_OBB_119=<1.1.9 main.obb>
    FFARCHITECT_RETAIL_OBB_120=<1.2.0 main.obb>

Nothing from the retail data is written into the repository; builds go to a
temporary directory. Snapshot counts below were measured on 2026-12-08 and are
identical for both releases (their map packs, boot data and story messages are
byte-identical). Run with a longer watchdog, e.g.:

    FFARCHITECT_TEST_TIMEOUT=900 python tools/run_ci_tests.py --pattern test_retail.py
"""
from __future__ import annotations

import filecmp
import os
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root
sys.path.insert(0, str(oracle_root()))

from ffarchitect.games.ffd.android_versions import CHARACTER_OPERATION, CORE_OPERATIONS, assess_android
from ffarchitect.games.ffd.battle_calls import driver_ids, event_id
from ffarchitect.games.ffd.database_fields import TABLES as DATABASE_TABLES, body_offset
from ffarchitect.games.ffd.encounter_references import AREA, COMMAND, STORY, scan_formation_references
from ffarchitect.games.ffd.event_commands import command_fields, name, update_fields, validate_change
from ffarchitect.games.ffd.event_ir import decode_event_map
from ffarchitect.games.ffd.formation_draft import FormationDraft, Member
from ffarchitect.games.ffd.formation_layout import preview_member_patch, record_layout
from ffarchitect.games.ffd.messages import message_slots
from ffarchitect.games.ffd.project import Project

SNAPSHOT = {"maps": 1679, "events": 18833, "packets": 166863, "opcodes": 88,
            "start_battle_packets": 15, "story_call_sites": 421, "resolved_call_sites": 374,
            "encounter_areas": 8154, "database_records": 1993, "database_values_outside_range": 0, "folded_ifs": 13219, "folded_yes_no": 285, "formations": 1887, "scenario_writes": 400, "dormant_area_maps": 43,
            "bank_fit": {"pack bank": 929, "scenario write": 2, "other bank": 9, "no single bank": 6}}


class _RetailRelease:
    variable = ""
    obb_variable = ""
    release_id = ""
    _cache: dict = {}

    @classmethod
    def setUpClass(cls):
        folder = os.environ.get(cls.variable)
        if not folder:
            raise unittest.SkipTest(f"{cls.variable} is not set")
        cls.source = Path(folder).resolve()
        if not cls.source.is_dir():
            raise unittest.SkipTest(f"{cls.variable} is not a folder")
        cls.project = Project(cls.source)

    @classmethod
    def event_maps(cls):
        key = (cls.variable, "events")
        if key not in cls._cache:
            maps = {}
            for map_key in sorted(cls.project.maps):
                m = cls.project.map(map_key)
                maps[map_key] = (m, decode_event_map(cls.project.effective_events(m)))
            cls._cache[key] = maps
        return cls._cache[key]

    def test_release_profile(self):
        assessment = assess_android(self.source)
        self.assertEqual(assessment.release_id, self.release_id)
        self.assertTrue(assessment.writable)
        self.assertEqual(assessment.operations, CORE_OPERATIONS | {CHARACTER_OPERATION})

    def test_every_event_section_and_editable_packet_round_trips(self):
        events = packets = editable = 0
        opcodes = Counter()
        editable_by_op = Counter()
        for map_key, (m, event_map) in self.event_maps().items():
            with self.subTest(map=map_key):
                event_map.encode_unchanged()
            events += len(event_map.events)
            for event in event_map.events:
                for packet in event.packets:
                    data = packet.data
                    packets += 1
                    opcodes[data[0]] += 1
                    fields = command_fields(data)
                    if fields:
                        editable += 1
                        editable_by_op[data[0]] += 1
                        same = {field.name: field.read(data) for field in fields}
                        self.assertEqual(update_fields(data, same), data, (map_key, data.hex()))
                        validate_change(data, data)
        self.assertEqual((len(self.event_maps()), events, packets, len(opcodes)),
                         (SNAPSHOT["maps"], SNAPSHOT["events"], SNAPSHOT["packets"], SNAPSHOT["opcodes"]))
        unnamed = sorted(f"0x{op:02x}" for op in opcodes if name(bytes([op])).startswith("Unknown opcode"))
        self.assertEqual(unnamed, [], "every retail opcode needs a name")
        self.assertEqual(opcodes[0x50], SNAPSHOT["start_battle_packets"])
        self.assertGreater(editable / packets, 0.73)
        # Event coverage step B: an opcode with a schema accepts every retail packet of it.
        partial = sorted(f"0x{op:02x}: {editable_by_op[op]}/{opcodes[op]}" for op in editable_by_op
                         if editable_by_op[op] != opcodes[op])
        self.assertEqual(partial, [], "retail packets refused by an opcode's schema")

    def test_structured_listing_shows_every_packet_once_in_order(self):
        """The RPG Maker-style listing is display-only: every block once, in packet order."""
        from ffarchitect.games.ffd.command_list import IF, LABEL, TAIL, YES_NO, structure
        folded = Counter()
        for map_key, (_m, event_map) in self.event_maps().items():
            for event in event_map.events:
                packets = [packet.data for packet in event.packets]
                rows = structure(packets)
                shown = [row.block for row in rows if row.block is not None and row.kind not in (LABEL, TAIL)]
                self.assertEqual(shown, list(range(len(packets))), map_key)
                depth = 0
                for row in rows:
                    self.assertLessEqual(row.depth, depth + 1, map_key)
                    depth = row.depth
                folded.update(row.kind for row in rows if row.kind in (IF, YES_NO))
        self.assertEqual((folded[IF], folded[YES_NO]), (SNAPSHOT["folded_ifs"], SNAPSHOT["folded_yes_no"]))

    def test_every_palette_command_occurs_in_the_games_own_events(self):
        """Opcode, length and protected bytes of each command the picker offers are the release's own."""
        from ffarchitect.games.ffd.command_palette import ENTRIES
        from ffarchitect.games.ffd.event_commands import command_fields

        def shape(packet):
            fields = command_fields(packet)
            data = bytearray(packet)
            for field in fields:
                if field.bit_mask:
                    data[field.offset] &= ~field.bit_mask & 0xFF
                else:
                    data[field.offset:field.offset + field.size] = bytes(field.size)
            return bytes(data), tuple(field.name for field in fields)

        wanted = {}
        for entry in ENTRIES:
            for length in range(6, 14) if entry.steps else (len(entry.packet),):
                wanted.setdefault(shape(entry.shape(length)), f"{entry.title}, {length} bytes")
        for key in self.project.maps:
            for event in self.project.inspect_event_map(key).events:
                for packet in event.packets:
                    if packet.data:
                        wanted.pop(shape(packet.data), None)
            if not wanted:
                break
        self.assertEqual(sorted(wanted.values()), [])

    def test_find_usages_reads_every_map(self):
        """The index against counts measured on 2026-12-24 (checked command by command against FFOracle's links)."""
        from ffarchitect.games.ffd.usages import UsageScanner
        scanner = UsageScanner(self.project)
        for _done in scanner.steps():
            pass
        index = scanner.index()
        self.assertEqual((index.maps, index.failures, scanner.stale()), (1679, (), []))

        def uses(kind):
            return sum(len(index.of(target)) for target in index.targets(kind))
        self.assertEqual(uses("command"), 166863)
        self.assertEqual({kind: (len(index.targets(kind)), uses(kind)) for kind in
                          ("switch", "variable", "map", "common", "song", "sprite")},
                         {"switch": (853, 24438), "variable": (178, 94720), "map": (1574, 4271),
                          "common": (19, 7418), "song": (44, 3342), "sprite": (269, 9005)})

    def test_every_packet_of_a_described_opcode_matches_its_layout(self):
        """FFOracle's byte-exact layouts must cover every retail packet of their opcodes."""
        from ffarchitect.games.ffd.event_commands import _oracle_layouts
        if _oracle_layouts is None:
            self.skipTest("FFOracle without ffd.events.layouts")
        described = set(_oracle_layouts.LAYOUTS)
        misses = Counter()
        for map_key, (m, event_map) in self.event_maps().items():
            for event in event_map.events:
                for packet in event.packets:
                    data = packet.data
                    if data and data[0] in described and _oracle_layouts.layout_for(data) is None:
                        misses[(f"0x{data[0]:02x}", len(data))] += 1
        self.assertEqual(dict(misses), {}, "retail packets outside FFOracle's layout variants")
        from ffd import __version__ as oracle_version
        if tuple(int(part) for part in oracle_version.split(".")[:3]) >= (0, 43, 12):
            # Since FFOracle 0.43.12 every retail opcode has a layout (event coverage step E).
            opcodes = {packet.data[0] for _, event_map in self.event_maps().values()
                       for event in event_map.events for packet in event.packets if packet.data}
            self.assertEqual(sorted(f"0x{op:02x}" for op in opcodes - described), [],
                             "retail opcodes without an FFOracle layout")

    def test_story_messages_parse(self):
        banks = [path for path in self.source.iterdir()
                 if path.name.lower().startswith("msg") and path.suffix.lower() in (".msd", ".dat")
                 and path.stem[3:].isdigit()]
        self.assertEqual(len(banks), 16)
        for path in banks:
            with self.subTest(file=path.name):
                self.assertGreater(len(message_slots(path.read_bytes())), 0)

    def test_database_tables_parse_and_bodies_are_in_bounds(self):
        from ffd.characters.parser import parse_chara_set_android
        from ffd.services.assets import AssetSource
        from ffd.services.tables import DataContext
        context = DataContext(AssetSource(raw_dir=str(self.source)))
        boot = (self.source / "boot_data.dat").read_bytes()
        for table in DATABASE_TABLES:
            with self.subTest(table=table):
                rows = context.rows(table)
                self.assertGreater(len(rows), 0)
                for row in rows:
                    offset = body_offset(boot, table, row.id)
                    self.assertLessEqual(offset + DATABASE_TABLES[table][1], len(boot))
        characters = parse_chara_set_android((self.source / "chara_set.dat").read_bytes())
        self.assertGreater(len(characters), 0)

    def test_every_database_field_reads_and_rewrites_every_record(self):
        """Schema fields (every body byte named) are fixed-width: each record's fields must
        re-encode to the bytes they were read from, and one changed field must change only its bytes."""
        from ffd.services.assets import AssetSource
        from ffd.services.tables import DataContext
        from ffarchitect.games.ffd.database_fields import FIELDS, field_value, patch_field
        context = DataContext(AssetSource(raw_dir=str(self.source)))
        boot = (self.source / "boot_data.dat").read_bytes()
        records = outside = 0
        for table, (_toc, size, _described) in DATABASE_TABLES.items():
            fields = FIELDS[table]
            covered = sorted(f.offset + i for f in fields for i in range(f.size))
            if covered != list(range(size)):
                self.skipTest("FFOracle without the FFSentinel schema")
            for row in context.rows(table):
                start = body_offset(boot, table, row.id)
                body = boot[start:start + size]
                rebuilt = bytearray(size)
                for field in fields:
                    value = int.from_bytes(body[field.offset:field.offset + field.size], "big", signed=field.signed)
                    outside += not field.minimum <= value <= field.maximum
                    rebuilt[field.offset:field.offset + field.size] = value.to_bytes(field.size, "big",
                                                                                     signed=field.signed)
                self.assertEqual(bytes(rebuilt), body, (table, row.id))
                records += 1
            # The project path, on the first and last record: unchanged values, then one changed field.
            for row in (context.rows(table)[1], context.rows(table)[-1]):
                last = len(fields) - 1
                value = field_value(boot, table, row.id, last)
                pos, encoded = patch_field(boot, table, row.id, last, value)
                self.assertEqual(boot[pos:pos + len(encoded)], encoded)
                changed = fields[last].minimum if value != fields[last].minimum else fields[last].maximum
                pos, encoded = patch_field(boot, table, row.id, last, changed)
                edited = boot[:pos] + encoded + boot[pos + len(encoded):]
                self.assertEqual(len(edited), len(boot))
                self.assertEqual(field_value(edited, table, row.id, last), changed)
                self.assertEqual(sum(a != b for a, b in zip(edited, boot)) <= len(encoded), True)
        self.assertEqual(records, SNAPSHOT["database_records"])
        self.assertEqual(outside, SNAPSHOT["database_values_outside_range"])

    def test_every_formation_layout_and_unchanged_patch(self):
        import struct
        from ffd.formats.form_bin import parse_form_bin_android
        from hashlib import sha256
        raw = (self.source / "form.bin").read_bytes()
        digest = sha256(raw).hexdigest()
        catalogue = parse_form_bin_android(raw)
        count = 0
        patchable = []
        for bank, records in catalogue.items():
            for ident, record in records.items():
                count += 1
                with self.subTest(formation=(bank, ident)):
                    # Every record: strict byte ownership and native member bytes.
                    layout = record_layout(raw, bank, ident)
                    self.assertEqual(len(layout.member_offsets), len(record["enemies"]))
                    for pos, enemy in zip(layout.member_offsets, record["enemies"]):
                        self.assertEqual(raw[pos:pos + 7], struct.pack(
                            ">hhhB", enemy["enemy_id"], enemy["x"], enemy["y"], enemy["flags"]))
                    if not layout.aliases and 1 <= len(record["enemies"]) <= 8:
                        patchable.append((bank, ident, record))
        self.assertEqual(count, SNAPSHOT["formations"])
        # Each patch preview reparses the whole catalogue, so run it on a fixed sample.
        step = max(1, len(patchable) // 60)
        for bank, ident, record in patchable[::step]:
            with self.subTest(patch=(bank, ident)):
                members = tuple(Member.from_record(e) for e in record["enemies"])
                draft = FormationDraft(bank, ident, digest, members, members)
                candidate, ranges, _ = preview_member_patch(
                    raw, draft, available_ids={m.enemy_id for m in members})
                self.assertEqual((candidate, ranges), (raw, ()))

    def test_battle_reference_census(self):
        index = scan_formation_references(self.project)
        self.assertEqual((index.maps_scanned, index.failures), (SNAPSHOT["maps"], ()))
        kinds = Counter(ref.kind for ref in index.references)
        self.assertEqual(kinds[AREA], SNAPSHOT["encounter_areas"])
        self.assertEqual(kinds[COMMAND], SNAPSHOT["start_battle_packets"])
        sites = {(r.map_key, r.event, r.block) for r in index.references if r.kind == STORY}
        resolved = {(r.map_key, r.event, r.block) for r in index.references
                    if r.kind == STORY and not r.indirect}
        self.assertEqual(len(sites), SNAPSHOT["story_call_sites"])
        self.assertEqual(len(resolved), SNAPSHOT["resolved_call_sites"])
        drivers = {}
        for map_key, (m, event_map) in self.event_maps().items():
            for ident in driver_ids(event_map):
                drivers.setdefault(m.ref.group, set()).add(ident)
        self.assertEqual(len(drivers), 15)
        self.assertTrue(all(len(ids) == 1 for ids in drivers.values()), drivers)
        # The prologue boss (formation 150) is started from map 0:0:300.
        self.assertIn(("0:0:300", 150), {(r.map_key, r.formation) for r in index.references if r.kind == STORY})
        # Story bank = variable 5:0; retail writes it (and scenario 5:3) with constants only.
        from ffd.formats.form_bin import parse_form_bin_android
        catalogue = parse_form_bin_android((self.source / "form.bin").read_bytes())
        self.assertEqual(len(index.scenario_writes), SNAPSHOT["scenario_writes"])
        self.assertTrue(all(w.value is not None for w in index.scenario_writes))
        self.assertEqual(len(index.dormant_maps), SNAPSHOT["dormant_area_maps"])
        fit = Counter(c.status for c in index.bank_constraints(catalogue).values())
        self.assertEqual(dict(fit), SNAPSHOT["bank_fit"])

    def test_noop_build_is_byte_identical(self):
        with tempfile.TemporaryDirectory(prefix="ffarchitect-retail-") as temp:
            destination = Path(temp) / "build"
            self.project.build(destination)
            source_files = {p.name for p in self.source.iterdir() if p.is_file()}
            built_files = {p.name for p in destination.iterdir() if p.is_file()}
            self.assertEqual(built_files - source_files, {"ffarchitect-compatibility.json"})
            self.assertEqual(source_files - built_files, set())
            _, mismatch, errors = filecmp.cmpfiles(self.source, destination, sorted(source_files), shallow=False)
            self.assertEqual((mismatch, errors), ([], []))


    def test_noop_obb_rebuild_is_byte_identical(self):
        from ffarchitect.games.ffd.obb_build import build_obb
        original = os.environ.get(self.obb_variable)
        if not original:
            self.skipTest(f"{self.obb_variable} is not set")
        with tempfile.TemporaryDirectory(prefix="ffarchitect-retail-obb-") as temp:
            destination = Path(temp) / "obb"
            report = build_obb(original=Path(original), source=self.source, destination=destination)
            self.assertEqual(report["changed_files"], [])
            self.assertEqual(report["output_obb_sha256"], report["original_obb_sha256"])
            self.assertTrue(filecmp.cmp(original, destination / "main.obb", shallow=False))


class Retail119Tests(_RetailRelease, unittest.TestCase):
    variable = "FFARCHITECT_RETAIL_119"
    obb_variable = "FFARCHITECT_RETAIL_OBB_119"
    release_id = "android-1.1.9-119-ffdeus-core"


class Retail120Tests(_RetailRelease, unittest.TestCase):
    variable = "FFARCHITECT_RETAIL_120"
    obb_variable = "FFARCHITECT_RETAIL_OBB_120"
    release_id = "android-1.2.0-core"


if __name__ == "__main__":
    unittest.main()
