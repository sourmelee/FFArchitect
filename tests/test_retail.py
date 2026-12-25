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
import json
import os
import random
import sys
import tempfile
import unittest
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root
sys.path.insert(0, str(oracle_root()))

from ffarchitect.games.ffd.android_versions import CHARACTER_OPERATION, CORE_OPERATIONS, FORMATION_OPERATION, assess_android
from ffarchitect.games.ffd.battle_calls import driver_ids, event_id
from ffarchitect.games.ffd.command_list import structure
from ffarchitect.games.ffd.command_palette import STRUCTURES, without_destinations
from ffarchitect.games.ffd.database_fields import TABLES as DATABASE_TABLES, body_offset
from ffarchitect.games.ffd.encounter_references import AREA, COMMAND, STORY, scan_formation_references
from ffarchitect.games.ffd.event_commands import command_fields, is_travel, name, update_fields, validate_change
from ffarchitect.games.ffd.event_ir import decode_event_map
from ffarchitect.games.ffd.event_script import Command, Fragment, Script, slot_of
from ffarchitect.games.ffd import doors, encounters, event_records, formations, free_switches, game_file, map_records, new_game, ready_events, shops, terrain_brush
from ffarchitect.games.ffd.chip_properties import cell_attribute
from ffarchitect.games.ffd.formation_layout import record_layout
from ffarchitect.games.ffd.messages import append_story_record, message_slots
from ffarchitect.games.ffd.project import Project, parse_android_map_engine
from ffarchitect.games.ffd.tile_marks import BY_VALUE, plane_offsets

SNAPSHOT = {"maps": 1679, "events": 18833, "packets": 166863, "opcodes": 88,
            "start_battle_packets": 15, "story_call_sites": 421, "resolved_call_sites": 374,
            "encounter_areas": 8154, "shop_commands": 190, "shops": 101, "database_records": 1993, "database_values_outside_range": 0, "folded_ifs": 13219, "folded_yes_no": 285, "formations": 1887, "scenario_writes": 400, "dormant_area_maps": 43,
            "bank_fit": {"pack bank": 929, "scenario write": 2, "other bank": 9, "no single bank": 6}}


def _record_offsets(data, table):
    from ffarchitect.games.ffd.database_fields import record_offsets
    return record_offsets(data, table)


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
        self.assertEqual(assessment.operations, CORE_OPERATIONS | {CHARACTER_OPERATION, FORMATION_OPERATION})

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
        """The index against counts measured on 2026-12-24 (checked command by command against FFOracle's links); since
        2026-12-25 with the four songs that monsters start in battle."""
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
                          "common": (19, 7418), "song": (44, 3346), "sprite": (269, 9005)})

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

    def test_story_messages_take_new_records(self):
        """Two new messages at the end of each of the 16 banks: every record of the game stays byte for byte."""
        banks = [path for path in self.source.iterdir()
                 if path.name.lower().startswith("msg") and path.suffix.lower() in (".msd", ".dat")
                 and path.stem[3:].isdigit()]
        self.assertEqual(len(banks), 16)
        for path in banks:
            raw = path.read_bytes()
            slots = message_slots(raw)
            with self.subTest(file=path.name):
                self.assertLess(len(slots), 32000)
                first, made = append_story_record(raw, ("One\nline", "Speaker") * 6)
                second, made = append_story_record(made, ("", "") * 6)
                self.assertEqual((first, second), (len(slots), len(slots) + 1))
                again = message_slots(made)
                self.assertEqual((again[:-2], len(again)), (slots, len(slots) + 2))
                end = again[len(slots)][0][0] - len(b"\0\x08One\nline\0\0\x07Speaker\0")
                self.assertEqual(made[2:end], raw[2:end])
                self.assertEqual(made[len(made) - (len(raw) - end):] if len(raw) > end else b"", raw[end:])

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

    def test_every_battle_and_the_whole_file_round_trip(self):
        import struct
        raw = (self.source / "form.bin").read_bytes()
        self.assertEqual(self.project.android.operations & {formations.OPERATION}, {formations.OPERATION})
        banks = formations.split(raw)
        self.assertEqual(formations.join(banks), raw)
        self.assertEqual(sum(len(bank.records) for bank in banks), SNAPSHOT["formations"])
        for number, bank in enumerate(banks):
            for ident, record in bank.records.items():
                with self.subTest(battle=(number, ident)):
                    layout = record_layout(raw, number, ident)          # a second reader finds the same bytes
                    self.assertEqual(raw[layout.start:layout.end], record.encode())
                    self.assertEqual((layout.end, layout.aliases), (layout.limit, ()))
                    self.assertEqual([raw[pos:pos + 7] for pos in layout.member_offsets],
                                     [struct.pack(">hhhB", m.monster, m.x, m.y, m.flags) for m in record.members])
                    self.assertTrue(1 <= len(record.members) <= formations.MAX_MEMBERS and not record.entries)

    def test_every_encounter_table_round_trips(self):
        areas = 0
        for key in self.project.maps:
            m = self.project.map(key)
            with self.subTest(map=key):
                now, at = encounters.source_encounters(m), encounters.table_offset(m)
                self.assertEqual(encounters.with_areas(m.raw, at, len(now.areas), now.areas), m.raw)
                self.assertEqual(now.rate, m.info["encount_ratio"])
                self.assertLessEqual(len(now.areas), encounters.MAX_AREAS)
                areas += len(now.areas)
        self.assertEqual(areas, SNAPSHOT["encounter_areas"])

    def test_every_map_can_be_compared(self):
        """Each map is taken apart without a failure, and nothing is reported for equal files."""
        from ffarchitect.games.ffd import comparison
        same = comparison.without_edits(self.project)
        for key in self.project.maps:
            with self.subTest(map=key):
                m = self.project.map(key)
                parts = comparison.map_properties(m)
                self.assertEqual((parts["Width"], parts["Height"]), (m.info["w"], m.info["h"]))
                self.assertEqual(comparison.map_changes(key, same, self.project), [])

    def test_every_command_list_can_change(self):
        """Every event as a list that can grow: nothing changes by itself, and a new command can go at any row and out
        again. The structures FFArchitect offers have the form of the game's own commands."""
        source, seen, branches = random.Random(3), set(), set()
        new = Fragment((Command(b"\x32\x00\x1e"),), ())
        for map_key, (_m, event_map) in self.event_maps().items():
            for index, event in enumerate(event_map.events):
                packets = tuple(packet.data for packet in event.packets)
                if packets in seen:
                    continue
                seen.add(packets)
                branches |= {without_destinations(p) for p in packets
                             if p and (p[0] in (0x3b, 0x3d) or is_travel(p))}
                commands = [Command(packet, str(block)) for block, packet in enumerate(packets)]
                rows = structure(packets, slots=True)
                places = [i for i, row in enumerate(rows) if row.kind in ("command", "if", "yes-no", "end-script")]
                with self.subTest(map=map_key, event=index):
                    script = Script(commands)
                    self.assertEqual(script.commands(), commands)
                    at = script.insert(slot_of(rows, source.choice(places), len(packets)), new)
                    script = Script(script.commands())
                    script.delete(at, at + 1)
                    self.assertEqual(script.commands(), commands)
        self.assertGreater(len(seen), 8000)
        for title, shape in {(entry.title.split(",")[0], without_destinations(entry.packet)) for entry in STRUCTURES}:
            fields = command_fields(shape)
            self.assertTrue(any(command_fields(p) == fields and
                                update_fields(shape, {field.name: field.read(p) for field in fields}) == p
                                for p in branches if len(p) == len(shape)), title)

    def test_every_map_takes_another_size_and_other_properties(self):
        """Every map of the game grows and shrinks with everything on it in place, and becomes an empty one; its
        header values read and write back. What the sizes rest on: at most 63,750 tiles, sides of at most 255."""
        most, widest = 0, 0
        for map_key, (m, event_map) in self.event_maps().items():
            raw, info = m.raw, m.info
            most, widest = max(most, info["w"] * info["h"]), max(widest, info["w"], info["h"])
            with self.subTest(map=map_key):
                values = map_records.read_properties(raw, info)
                self.assertEqual(map_records.with_properties(raw, info, values), raw)
                if m.ref.map_id == 10000:
                    continue
                turned = {**values, "song": 255 - values["song"], "teleport": 1 - values["teleport"], "start": (1, 0, 0, 3),
                          "tileset_1": (5, 2), "name": 351}
                other = map_records.with_properties(raw, info, turned)
                self.assertEqual((map_records.read_properties(other, info), len(other)), (turned, len(raw)))
                if not any(tiles for tiles, _a, _b in info["layer_flags"]):
                    continue
                w, h = info["w"], info["h"]
                larger = map_records.with_size(raw, info, w + 3, h + 2, 5)
                grown = parse_android_map_engine(larger)
                same = {name: value for name, value in info.items() if name not in ("w", "h")}
                self.assertEqual({name: grown[name] for name in same}, same)
                self.assertEqual(map_records.with_size(larger, grown, w, h, 0), raw)
                empty = map_records.with_size(raw, info, 20, 15, 5, True)
                self.assertEqual((parse_android_map_engine(empty)["encount_areas"], empty[24]), ([], 0))
                for made in (larger, empty):
                    self.assertEqual([event.header for event in decode_event_map(made).events],
                                     [event.header for event in event_map.events])
        self.assertEqual((most, widest), (map_records.MOST_TILES, map_records.LONGEST_SIDE))

    def test_doors_are_made_like_the_games_own(self):
        """The values for common event 260 have one form, and the next call after them is always that event."""
        found, plain = Counter(), 0
        for _key, (_m, event_map) in self.event_maps().items():
            for event in event_map.events:
                packets = [packet.data for packet in event.packets]
                for block, packet in enumerate(packets):
                    if is_travel(packet):
                        after = next((p for p in packets[block + 1:] if p[:1] == b"\x66"), b"")
                        found[after[3:5].hex()] += 1
                if event.header[7:9] == b"\1\6" and len(packets) == 2 and is_travel(packets[0]):
                    self.assertEqual(packets[1], doors.TRAVEL.parts[0])
                    plain += 1
        self.assertEqual((dict(found), plain), ({"0104": 4550}, 1480))

    def test_new_game_can_start_a_game_of_ones_own(self):
        project = Project(self.source)
        self.assertEqual(new_game.read_new_game(project), (new_game.ORIGINAL, None))
        closet = new_game.Wardrobe(project)
        robe = closet.of(5, 3)[0]
        self.assertFalse(closet.fits(315, 5, 3))             # a leather shirt is not for white mages
        party = tuple(new_game.Member(who, job, 4 + who, who % 2 == 1, gear, spells) for who, job, gear, spells in (
            (5, 6, (85, 0, 0, robe, 0), (25, 26)), (0, 2, (20, 215, 0, 295, 0), ()), (3, 5, (70, 0, 0, robe, 0), (1,)),
            (6, 4, (0,) * 5, ()), (7, 3, (0,) * 5, ())))
        start = new_game.NewGame("0:0:501", 10, 10, 1, party, 500, ((420, 5),), (10,), (("One day.", ""),), 18)
        new_game.set_new_game(project, start)
        self.assertEqual(new_game.read_new_game(project), (new_game.OWN, start))
        for member in party:                     # what these jobs wear in the game's own shops
            self.assertTrue(all(closet.fits(item, member.job, slot) for slot, item in enumerate(member.equipment) if item))
        new_game.original_new_game(project)
        self.assertEqual((project.edits, project.message_edits), ({}, {}))

    def test_ready_events_are_made_like_the_games_own(self):
        """Their origins are what they should be, the game's own events have the same shape, and nothing is taken twice."""
        project = Project(self.source)
        R, key = ready_events, project.add_map("0:0:506", 9000, (20, 12), 7)
        chests = Counter(len(event.packets) for _m, event_map in self.event_maps().values() for event in event_map.events
                         if event.header[0x2b:0x2d] == b"\0\7" and event.header[7:9] == b"\0\1" and len(event.packets) < 4
                         and event.packets and event.packets[-1].data[:1] in (b"\x66", b"\x57"))
        self.assertGreater(sum(chests.values()), 700)
        line = (("Hello.", "Pip"),)
        made = [R.add_ready_event(project, key, x, 5, values) for x, values in enumerate((
            R.Chest(R.Gift(420, 2)), R.Chest(R.Gift(gil=150)), R.Inn(20, bed=(0, 5, 3)), R.Shop((420, 426), title="Sundries"),
            R.Shop((1, 2), True, "Spells"), R.Villager(line, gift=R.Gift(421)), R.Look(line), R.Rest(), R.Boss(1, line, after=line),
            R.Scene(line, 3), R.Scene(line, the_end=True)))]
        used = [one.switch for one in made if one.switch]
        self.assertEqual(len(set(used)), len(used))
        for (bank, number) in used:
            self.assertFalse(any((bank, number) in free_switches.switches_of(m.raw) for m, _events in self.event_maps().values()))

    def test_every_map_takes_marks(self):
        """In place on a layer that has marks; on others the map grows by one byte per tile and nothing else moves."""
        project = Project(self.source)
        planes, values = Counter(), Counter()
        for key, (m, event_map) in self.event_maps().items():
            if not any(flags[0] for flags in m.info["layer_flags"]):       # the common events and 9 maps without tiles
                continue
            layer = next(i for i, flags in enumerate(m.info["layer_flags"]) if flags[0])
            corner = m.info["w"] - 1, m.info["h"] - 1
            old, had = project.mark(m, layer, *corner), bool(m.info["layer_flags"][layer][2])
            new = 1 if old != 1 else 2
            self.assertEqual(project.set_marks(key, layer, [(*corner, new)]), [(*corner, old, new)])
            made = project.map(key)
            self.assertEqual((project.mark(made, layer, *corner), cell_attribute(made, layer, *corner)), (new, new))
            self.assertEqual(len(made.raw) - len(m.raw), 0 if had else m.info["w"] * m.info["h"])
            self.assertEqual({**made.info, "layer_flags": 0}, {**m.info, "layer_flags": 0})
            self.assertEqual([event.header for event in decode_event_map(made.raw).events], [event.header for event in event_map.events])
            self.assertEqual(bool(project.structural_changes()), not had)
            project.set_marks(key, layer, [(*corner, old)])
            self.assertEqual(project.edits, {})
            planes[had] += 1
            for at, (tiles, _other, marked) in enumerate(m.info["layer_flags"]):
                if tiles and marked:
                    start = plane_offsets(m.info)[at]
                    values.update(m.raw[start:start + m.info["w"] * m.info["h"]])
        self.assertEqual(sum(planes.values()), 1655)
        self.assertEqual(set(values) - set(BY_VALUE), {12, 158})          # 6 and 175 cells: the tile decides

    def test_the_terrain_brush_uses_pairs_of_the_games_own_maps(self):
        """An odd shape in three strokes: 85 to 99 of 100 pairs of neighbours that differ are somewhere in the game."""
        project, shape = Project(self.source), {(x, y) for left, top, w, h in ((4, 4, 7, 5), (8, 8, 9, 4), (4, 12, 3, 5), (17, 5, 4, 5))
                                                for x in range(left, left + w) for y in range(top, top + h)}
        for key, one, other, least in (("0:0:500", 20, 36, .98), ("0:0:500", 157, 36, .9), ("3:0:100", 256 + 76, 36, .92),
                                       ("3:0:100", 20, 36, .98), ("4:1:500", 2, 1, .87), ("4:1:500", 1, 2, .87), ("0:1:1000", 1, 128, .85)):
            with self.subTest(key=key, one=one, other=other):
                m = project.map(key)
                samples = terrain_brush.samples_for(project, m)
                maker = terrain_brush.TerrainMaker(samples, m.info)
                a, b = (next(t for t in maker.terrains if word in map(maker.word, t.tiles)) for word in (one, other))
                size = 24
                words, above = [maker.word(b.pattern[x % 2 + 2 * (y % 2)]) for y in range(size) for x in range(size)], [0] * size ** 2
                cells = sorted(shape)
                for part in (cells[:40], cells[40:80], cells[80:]):
                    for (layer, x, y), word in maker.stroke(size, size, words, above, a, part).items():
                        (above if layer else words)[y * size + x] = word
                pairs = set()
                for sample in samples:
                    w, g = sample.width, sample.tiles
                    pairs |= {(0, g[at], g[at + 1]) for at in range(len(g) - 1) if (at + 1) % w} | {
                        (1, g[at], g[at + w]) for at in range(len(g) - w)}
                tiles = terrain_brush.words_to_tiles(words, m.info)
                mine = [(0, tiles[at], tiles[at + 1]) for at in range(size ** 2 - 1) if (at + 1) % size] + [
                    (1, tiles[at], tiles[at + size]) for at in range(size ** 2 - size)]
                odd = [pair for pair in mine if pair[1] != pair[2]]
                self.assertGreater(len(odd), 60)
                self.assertGreaterEqual(round(sum(pair in pairs for pair in odd) / len(odd), 3), least)

    def test_every_battle_script_reads_as_blocks(self):
        """The 640 monsters of the game with a script of their own: as blocks and made to code again, FFOracle's reference
        interpreter does the same steps in the same order for the same answers; most of what they do has words of its own."""
        import random
        from ffarchitect.games.ffd import behaviour, behaviour_words, records
        from ffd.bsc import parse_bsc
        from ffd.bsc.vm import BscHost, BscVM, Frame

        class Host(BscHost):
            """Answers by chance, the same for the same seed as long as the same is asked."""
            def __init__(self, seed):
                self.random, self.log = random.Random(seed), []

            def ask(self, *what):
                self.log.append(what)
                return self.random.random()

            def get_flag(self, _frame, bank, key): return self.ask("flag", bank, key) < 0.5
            def set_flag(self, _frame, *what): self.log.append(("flag is", *what))
            def get_value(self, _frame, bank, key): return key if bank == 0 else int(self.ask("value", bank, key) * 120)
            def set_value(self, _frame, *what): self.log.append(("value is", *what))
            def get_status(self, _frame, field): return int(self.ask("status", field) * 2 ** 32)
            def search(self, _frame, *what): return 3 if self.ask("who", *what) < 0.7 else None
            def rand(self, count): return int(self.ask("random", count) * max(1, count))
            def hit_by(self, _frame, *what): return self.ask("hit by", *what) < 0.5
            def learned(self, _frame, *what): return self.ask("learned", *what) < 0.5
            def effect(self, _frame, ins): self.log.append(ins.raw)
            def set_action(self, _frame, *what):
                self.log.append(("does", *what))
                return True

        def run(code, start, seed):
            host = Host(seed)
            machine = BscVM(code, host)
            machine.push(Frame(pc=start))
            while machine.top >= 0 and machine.frames[0].pc and len(host.log) < 3000:
                machine.exec()
            return host.log

        raw = (self.source / records.SCRIPT_FILE).read_bytes()
        file, read, worded = parse_bsc(raw), 0, 0
        for monster in range(645):
            if file.is_empty_slot(0, monster):
                continue
            record = file.record(0, monster)
            parts = behaviour.read_record(raw, record.offset)
            self.assertEqual(behaviour.parts_from_json(behaviour.parts_to_json(parts)), parts)
            self.assertFalse(any(map(behaviour.endless, parts.values())))
            made = bytes(16) + behaviour.write_record(parts) + bytes(16)
            made_record = behaviour.read_record(made, 16)
            self.assertEqual(made_record.keys(), parts.keys())
            starts = [(record.offset + 8, 24), *((record.entry(hook), 16 + 2 * hook + int.from_bytes(
                made[16 + 2 * hook:18 + 2 * hook], "big", signed=True)) for hook in range(4) if record.entry(hook) is not None)]
            for old, new in starts:
                for seed in range(12):
                    self.assertEqual(run(raw, old, seed), run(made, new, seed), (monster, old, seed))
            read += 1
            worded += all(behaviour_words.read_test(item.raw)[0] is not behaviour_words.OTHER_TEST if test else
                          behaviour_words.read_steps(block, at)[0] is not behaviour_words.OTHER
                          for block, at, item, test in self._shown(parts))
        self.assertEqual((read, worded), (640, 478))

    @staticmethod
    def _shown(parts):
        from ffarchitect.games.ffd import behaviour, behaviour_words
        work = list(parts.values())
        while work:
            block = work.pop()
            for at, _count in behaviour_words.slices(block):
                item = block[at]
                if isinstance(item, behaviour.When):
                    yield from ((block, at, behaviour.Step(test), True) for test in item.tests)
                    work += [item.then, item.otherwise]
                elif isinstance(item, behaviour.Repeat):
                    work.append(item.block)
                elif isinstance(item, behaviour.Step):
                    yield block, at, item, False

    def test_every_name_and_record_table_takes_new_ones(self):
        """What new records rest on: the texts of every table re-encode byte for byte; the places for new items and
        spells have no name in any language, and no map, shop, battle or record of the game uses one; 355 monsters and
        15 abilities fit after the game's own, each monster with a battle script."""
        from ffarchitect.games.ffd import record_files, records
        from ffarchitect.games.ffd.usages import UsageScanner
        boot, scripts = ((self.source / name).read_bytes() for name in (records.BOOT, records.SCRIPT_FILE))
        for table, last in records.AT_THE_END.items():
            count = self.project.file_records(table)
            made = record_files.append_records(boot, table, tuple(range(1, last + 2 - count)))
            self.assertEqual(max(_record_offsets(made, table)), last)
        self.assertEqual({table: self.project.file_records(table) for table in records.AT_THE_END}, {"monsters": 645, "abilities": 113})
        record_files.with_monster_scripts(scripts, 645, tuple(range(1, 356)))
        path = self.source / records.TEXT_FILE
        if not path.is_file():
            self.skipTest(f"This extract has no {records.TEXT_FILE}")
        texts = path.read_bytes()
        for table in record_files.TEXTS:
            self.assertEqual(record_files.with_texts(texts, table, record_files.read_texts(texts, table)), texts)
        free = {table: self.project.free_records(table) for table in records.IN_FREE_PLACES}
        self.assertEqual((len(free["items"]), len(free["magic"]), sum(ident < records.LEARNABLE for ident in free["magic"])), (140, 36, 30))
        scanner = UsageScanner(self.project)
        for _done in scanner.steps():
            pass
        index = scanner.index()
        self.assertEqual([(table, ident) for table, idents in free.items() for ident in idents if index.of((table, ident))], [])

    def test_every_event_can_be_copied_and_deleted(self):
        """What new events rest on: the game's own lists have at most 155 events and 60 characters, unique rising
        numbers below 255, and plain events of both kinds to start from. On every map a copy of its first and
        last event and a new empty one go in, and a deleted one goes out, with the others untouched."""
        project, source = self.project, random.Random(11)
        project._loading = True                        # the source was checked when the project was opened
        self.addCleanup(setattr, project, "_loading", False)
        self.addCleanup(project.edits.clear)
        most = [0, 0]
        for kind in (event_records.CHARACTER, event_records.PLACE):
            origin, header = project.empty_event(kind).origin, project.empty_event(kind).header
            self.assertEqual(event_records.form_of(header), event_records.FORMS[kind])
            self.assertEqual(event_records.form_of(project.source_header(origin)), event_records.FORMS[kind])
        for map_key, (m, event_map) in self.event_maps().items():
            events = [(event.header, [packet.data for packet in event.packets]) for event in event_map.events]
            numbers = [event_records.number_of(header) for header, _packets in events]
            most = [max(most[0], len(events)), max(most[1], sum(header[7] == 0 for header, _packets in events))]
            with self.subTest(map=map_key):
                self.assertEqual(numbers, sorted(set(numbers)))
                self.assertTrue({header[7] for header, _packets in events} <= {0, 1})
                if m.ref.map_id == event_records.COMMON_EVENTS or not events:
                    continue
                self.assertLess(numbers[-1], event_records.HIGHEST_NUMBER)
                expected = list(events)
                for index in dict.fromkeys((0, len(events) - 1)):
                    if events[index][0][7] == 0 and most[1] >= event_records.MOST_CHARACTERS:
                        continue
                    x, y = events[index][0][2:4]
                    at = project.paste_event(map_key, project.copy_event(map_key, index), x, y)
                    self.assertEqual(at, len(expected))
                    header = bytearray(events[index][0])
                    header[0:2] = (max(event_records.number_of(h) for h, _p in expected) + 1 +
                                   (max(event_records.number_of(h) for h, _p in expected) == 124)).to_bytes(2, "big")
                    expected.append((bytes(header), events[index][1]))
                gone = source.randrange(len(events))
                project.delete_event(map_key, gone)
                del expected[gone]
                made = decode_event_map(project.effective_events(project.map(map_key)))
                self.assertEqual([(e.header, [p.data for p in e.packets]) for e in made.events], expected)
                self.assertEqual(made.trailing, event_map.trailing)
                del project.edits[map_key]
        self.assertEqual(most, [155, 60])

    def test_every_shop_round_trips(self):
        places, failed = shops.scan_shops(self.project)
        self.assertEqual((len(places), failed), (SNAPSHOT["shop_commands"], []))
        stocks = shops.by_stock(places)
        self.assertEqual(len(stocks), SNAPSHOT["shops"])
        self.assertEqual([shops.write_stock(p.packet, shops.read_stock(p.packet)) for p in places],
                         [p.packet for p in places])
        for stock in stocks:
            self.assertTrue(1 <= len(stock.goods) <= shops.MOST[stock.kind])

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


    def test_a_game_file_carries_only_what_is_new(self):
        """A copied map is pieces of the player's own files; a name is the maker's."""
        project = Project(self.source)
        key = project.add_map("0:0:1", 9000)
        project.set_record_text("characters", 0, "Rowan")
        details = game_file.Details("retail-check", "Retail check")
        with tempfile.TemporaryDirectory(prefix="ffarchitect-retail-game-") as temp:
            made = game_file.make(project, details, Path(temp) / "check.ffgame")
            project.build(Path(temp) / "build")
            with zipfile.ZipFile(made.path) as archive:
                info = json.loads(archive.read("game.json"))
                for name, facts in info["changes"].items():
                    data = game_file.rebuild(archive.read(f"changes/{name}"),
                                             [(self.source / one).read_bytes() for one in facts["from"]])
                    self.assertEqual(data, (Path(temp) / "build" / name).read_bytes())
        self.assertGreater(len(project.map(key).raw), 5000)
        self.assertLess(made.fresh, 200)
        self.assertEqual(info["base"]["edition"], game_file.edition(self.release_id))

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
