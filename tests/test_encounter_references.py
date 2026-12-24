import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_project import fixture
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS, CHARACTER_OPERATION
from ffarchitect.games.ffd.encounter_references import (AREA, COMMAND, FormationReference, ReferenceIndex,
                                              area_references, scan_formation_references,
                                              start_battle_formation)
from ffarchitect.games.ffd.project import Project


def start_battle(formation, indirect=0):
    """22-byte 0x50 packet: seven (indirect flag, BE u16) operand pairs."""
    packet = bytearray(22)
    packet[0] = 0x50
    packet[1] = indirect
    packet[2:4] = formation.to_bytes(2, "big", signed=True)
    packet[19:22] = b"\x00\x00\x01"
    return bytes(packet)


def verified():
    return patch("ffarchitect.games.ffd.project.assess_android",
                 return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture",
                                                CORE_OPERATIONS | {CHARACTER_OPERATION}))


class ReferenceModelTests(unittest.TestCase):
    def setUp(self):
        verifier = verified()
        verifier.start()
        self.addCleanup(verifier.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_start_battle_operand_layout(self):
        self.assertEqual(start_battle_formation(start_battle(12)), (12, False))
        self.assertEqual(start_battle_formation(start_battle(3, indirect=1)), (3, True))
        self.assertIsNone(start_battle_formation(start_battle(12)[:-1]))
        self.assertIsNone(start_battle_formation(b"\x51" + start_battle(12)[1:]))
        self.assertIsNone(start_battle_formation(b""))

    def test_area_references_keep_rate_and_rectangle(self):
        info = {"encount_areas": [{"set_id": 5, "rate": 40, "x": 1, "y": 2, "w": 3, "h": 4}]}
        (ref,) = area_references("0:0:7", 0, info)
        self.assertEqual((ref.kind, ref.bank, ref.formation, ref.rate, ref.rect, ref.area),
                         (AREA, 0, 5, 40, (1, 2, 3, 4), 0))
        self.assertIn("rate 40", ref.location)
        self.assertEqual(ref.cells, (1, 2, 3, 5))                 # inclusive x2 = x+w-1
        self.assertEqual(area_references("0:0:7", 0, {}), [])

    def test_area_cells_follow_load_encount_data(self):
        # FFOracle map_header (ARM): x1 = min(x, W-1), x2 = min(max(x1+w-1, 0), W-1).
        info = {"w": 10, "h": 8, "encount_areas": [
            {"set_id": 5, "rate": 1, "x": 0, "y": 0, "w": 10, "h": 8},     # whole map
            {"set_id": 6, "rate": 1, "x": 8, "y": 6, "w": 9, "h": 9},      # overhangs: clamped
            {"set_id": 7, "rate": 1, "x": 12, "y": 2, "w": 0, "h": 1},     # off-map, zero width
            {"set_id": 0xfffe, "rate": 1, "x": 0, "y": 0, "w": 1, "h": 1}]}  # signed set ID
        refs = area_references("0:0:7", 0, info)
        self.assertEqual([r.cells for r in refs], [(0, 0, 9, 7), (8, 6, 9, 7), (9, 2, 8, 2), (0, 0, 0, 0)])
        self.assertEqual(refs[3].formation, -2)
        self.assertNotIn("clamped", refs[0].location)
        self.assertIn("clamped by the engine", refs[1].location)
        self.assertIn("cells 8,6–9,7", refs[1].location)

    def test_scan_finds_areas_direct_and_indirect_commands(self):
        source = self.root / "source"
        fixture(source, packets=[bytes.fromhex("2b 00 00 00 00"), start_battle(9), start_battle(2, 1)],
                areas=[(9, 32, 0, 0, 2, 1), (4, 16, 1, 1, 1, 1)])
        project = Project(source)
        index = scan_formation_references(project)
        self.assertEqual((index.maps_scanned, index.failures), (1, ()))
        direct = index.for_formation(0, 9)
        self.assertEqual([r.kind for r in direct], [AREA, COMMAND])
        self.assertEqual((direct[1].event, direct[1].block), (0, 1))
        self.assertEqual(index.for_formation(0, 4)[0].rect, (1, 1, 1, 1))
        self.assertEqual(index.for_formation(1, 9), ())
        (indirect,) = index.indirect()
        self.assertEqual((indirect.formation, indirect.raw_operand, indirect.block), (None, 2, 2))
        self.assertEqual(index.indirect(1), ())
        self.assertEqual(index.counts(), {(0, 9): 2, (0, 4): 1})
        self.assertEqual([r.formation for r in index.missing_targets({(0, 9)})], [4])

    def test_scan_uses_effective_command_edits(self):
        source = self.root / "edited"
        fixture(source, packets=[start_battle(9)])
        project = Project(source)
        project.set_command("0:0:7", 0, 0, start_battle(11))
        index = scan_formation_references(project)
        self.assertEqual(index.for_formation(0, 9), ())
        self.assertEqual(len(index.for_formation(0, 11)), 1)

    def test_unreadable_map_is_reported_not_fatal(self):
        class Broken:
            maps = {"0:0:1": None, "0:0:2": None}

            def map(self, key):
                if key == "0:0:1":
                    raise ValueError("Truncated map 0:0:1")
                return SimpleNamespace(ref=SimpleNamespace(group=3), info={"encount_areas": [
                    {"set_id": 1, "rate": 8, "x": 0, "y": 0, "w": 1, "h": 1}]}, raw=b"")

            def encounter_info(self, m):
                return m.info

            def effective_events(self, _m):
                return bytes(4) + b"\x00"

        index = scan_formation_references(Broken())
        self.assertEqual(index.maps_scanned, 1)
        self.assertEqual(index.failures, (("0:0:1", "Truncated map 0:0:1"),))
        self.assertEqual(len(index.for_formation(3, 1)), 1)


if __name__ == "__main__":
    unittest.main()
