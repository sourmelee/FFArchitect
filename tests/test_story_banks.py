import struct
import unittest
from types import SimpleNamespace

from ffarchitect.games.ffd.encounter_references import AREA, COMMAND, FormationReference
from ffarchitect.games.ffd.story_banks import (NO_SINGLE_BANK, OTHER_BANK, PACK_BANK, PACK_WRITE, ScenarioWrite,
                                     map_bank_constraints, packet_scenario_writes, scenario_writes)


def set_variable(bank, index, value, target=9, mask=0):
    """17-byte 0x03 SetReferenceVariable (FFArchitect schema field order)."""
    return (bytes([0x03, target, mask]) + struct.pack(">hhh", bank, index, 0)
            + bytes(4) + struct.pack(">i", value))


def bulk(bank, *pairs):
    return bytes([0x6b, bank, len(pairs)]) + b"".join(struct.pack(">hi", i, v) for i, v in pairs)


def ref(map_key, formation, bank=0, kind=AREA, indirect=False):
    return FormationReference(kind, map_key, bank, formation, indirect, formation)


class ScenarioWriteTests(unittest.TestCase):
    def test_constant_writes_to_story_and_scenario_slots(self):
        self.assertEqual(packet_scenario_writes(set_variable(5, 3, 8)), [(3, 8)])
        self.assertEqual(packet_scenario_writes(set_variable(5, 0, 11, target=10)), [(0, 11)])
        self.assertEqual(packet_scenario_writes(set_variable(5, 2, 8)), [])
        self.assertEqual(packet_scenario_writes(set_variable(2, 3, 8)), [])
        self.assertEqual(packet_scenario_writes(bulk(5, (3, 4), (1, 9), (0, 4))), [(3, 4), (0, 4)])
        self.assertEqual(packet_scenario_writes(bulk(2, (3, 4))), [])

    def test_non_constant_and_variable_addressed_writes(self):
        self.assertEqual(packet_scenario_writes(set_variable(5, 3, 8, target=3)), [(3, None)])
        self.assertEqual(packet_scenario_writes(set_variable(5, 3, 8, mask=0x20)), [(3, None)])
        # bank or index taken from a variable: reported as unknown, not as a 5:0/5:3 write
        self.assertEqual(packet_scenario_writes(set_variable(5, 3, 8, mask=1)), [(-1, None)])

    def test_scenario_writes_locate_event_and_block(self):
        event = SimpleNamespace(header=bytes([0, 7, 0, 0]),
                                packets=[SimpleNamespace(data=b"\x57"),
                                         SimpleNamespace(data=set_variable(5, 3, 2))])
        writes = scenario_writes("1:2:3", SimpleNamespace(events=[event]))
        self.assertEqual(writes, [ScenarioWrite("1:2:3", 7, 1, 3, 2)])
        self.assertEqual(writes[0].location, "event 7, block 1")


class BankConstraintTests(unittest.TestCase):
    catalogue = {0: {1, 2, 3}, 1: {1, 2, 9}, 2: {9, 10}, 3: {2, 9}}

    def test_status_classes(self):
        refs = [ref("0:0:1", 1), ref("0:0:1", 2),                 # bank 0 holds both
                ref("0:1:5", 9), ref("0:1:5", 2),                 # banks 1 and 3; pack writes 3
                ref("0:2:6", 9), ref("0:2:6", 10),                # bank 2 only, never written
                ref("0:3:7", 3), ref("0:3:7", 10, kind=COMMAND)]  # no bank holds both
        writes = [ScenarioWrite("0:1:99", 1, 0, 3, 3), ScenarioWrite("0:1:99", 1, 1, 0, None)]
        result = map_bank_constraints(refs, self.catalogue, writes)
        self.assertEqual(result["0:0:1"].status, PACK_BANK)
        self.assertTrue(result["0:0:1"].fits_pack_bank)
        self.assertEqual(result["0:1:5"].status, PACK_WRITE)
        self.assertEqual(result["0:1:5"].feasible, {1, 3})
        self.assertEqual(result["0:1:5"].pack_writes, {3})
        self.assertEqual(result["0:2:6"].status, OTHER_BANK)
        self.assertEqual(result["0:3:7"].status, NO_SINGLE_BANK)
        self.assertEqual((result["0:3:7"].best, result["0:3:7"].best_coverage), ((0, 2), 1))

    def test_indirect_and_dormant_areas_do_not_constrain(self):
        refs = [ref("0:4:1", 1), ref("0:4:1", 10), ref("0:4:1", 5, kind=COMMAND, indirect=True),
                ref("0:4:2", 10), ref("0:4:2", 1, kind=COMMAND)]
        result = map_bank_constraints(refs, self.catalogue, dormant_maps={"0:4:1", "0:4:2"})
        self.assertNotIn("0:4:1", result)               # only dormant areas: no constraint
        self.assertEqual(result["0:4:2"].formations, {1})
        self.assertTrue(result["0:4:2"].dormant)
        self.assertEqual(result["0:4:2"].status, PACK_BANK)


if __name__ == "__main__":
    unittest.main()
