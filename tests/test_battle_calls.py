import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS, CHARACTER_OPERATION
from ffarchitect.games.ffd.battle_calls import (PARAMS, UNKNOWN, Values, battle_calls, call_target, driver_ids,
                                      entry_states, event_id, successors, transfer, unknown_state)
from ffarchitect.games.ffd.encounter_references import STORY, scan_formation_references, start_battle_formation
from ffarchitect.games.ffd.event_commands import command_fields, update_fields, validate_change
from ffarchitect.games.ffd.event_ir import decode_event_map
from ffarchitect.games.ffd.project import Project

# The retail battle driver's Start battle packet: all operands indirect
# through work variables 0..6, plus the unread trailing byte.
RETAIL_BATTLE = bytes.fromhex("50 01 00 00 01 00 01 01 00 02 01 00 03 01 00 04 01 00 05 01 00 06 00")


def bulk(*pairs, bank=2):
    return bytes([0x6b, bank, len(pairs)]) + b"".join(
        var.to_bytes(2, "big") + value.to_bytes(4, "big", signed=True) for var, value in pairs)


def set_var(index, value, target=9, mask=0, bank=2):
    return (bytes([0x03, target, mask]) + bank.to_bytes(2, "big") + index.to_bytes(2, "big")
            + bytes(6) + value.to_bytes(4, "big", signed=True))


def call(event, block=0, mask=0):
    return bytes([0x66, 0x01, mask]) + event.to_bytes(2, "big") + block.to_bytes(2, "big")


def jump(block):
    return b"\x3f" + block.to_bytes(2, "big")


def script_if(false_block):
    packet = bytearray(26)
    packet[0] = 0x3d
    packet[24:26] = false_block.to_bytes(2, "big")
    return bytes(packet)


END = b"\x57"


def formations(packets, driver=257):
    states = entry_states(packets)
    return [states[i][0] for i, p in enumerate(packets) if call_target(p) == driver]


def known(*values):
    return Values(frozenset(values), False)


def partly(*values):
    return Values(frozenset(values), True)


class DataFlowTests(unittest.TestCase):
    def test_straight_line_bulk_write(self):
        self.assertEqual(formations([bulk((0, 160), (1, 4), (4, 31)), call(257), END]), [known(160)])

    def test_weighted_random_branches_join(self):
        packets = [set_var(2, 0, target=0x0f, bank=0),            # random roll into bank 0
                   script_if(4), bulk((0, 136)), jump(10),
                   script_if(7), bulk((0, 137)), jump(10),
                   script_if(10), bulk((0, 139)), jump(10),
                   call(257), END]
        # The last ScriptIf can also fall through with no write (in retail, an
        # infeasible out-of-range roll): the known candidates are kept, flagged partial.
        self.assertEqual(formations(packets), [partly(136, 137, 139)])
        defaulted = [set_var(2, 0, target=0x0f, bank=0),
                     script_if(4), bulk((0, 136)), jump(8),
                     script_if(7), bulk((0, 137)), jump(8),
                     bulk((0, 140)),                               # final branch is a default
                     call(257), END]
        self.assertEqual(formations(defaulted), [known(136, 137, 140)])
        # Dead code before the call is a possible CallEvent entry: flagged partial.
        dead = defaulted[:8] + [jump(10), jump(10), call(257)]     # block 9 is unreachable
        self.assertEqual(formations(dead), [partly(136, 137, 140)])

    def test_constant_and_non_constant_variable_writes(self):
        self.assertEqual(formations([set_var(0, 12), call(257)]), [known(12)])
        self.assertEqual(formations([set_var(0, 12, target=3), call(257)]), [UNKNOWN])
        self.assertEqual(formations([set_var(0, 12, mask=0x20), call(257)]), [UNKNOWN])
        self.assertEqual(formations([set_var(0, 12, mask=0x18), call(257)]), [known(12)])
        self.assertEqual(formations([bulk((0, 5)), set_var(1, 7, mask=0x02), call(257)]), [UNKNOWN])
        self.assertEqual(formations([bulk((0, 5)), set_var(0, 7, bank=0), call(257)]), [known(5)])
        self.assertEqual(formations([bulk((0, 5), bank=0), call(257)]), [UNKNOWN])

    def test_other_calls_clobber_and_end_stops(self):
        self.assertEqual(formations([bulk((0, 5)), call(300), call(257)]), [UNKNOWN])
        # Block 2 is unreachable from block 0 but may be a CallEvent start block.
        self.assertEqual(formations([bulk((0, 5)), END, call(257)]), [UNKNOWN])
        self.assertEqual(formations([bulk((0, 5)), END, bulk((0, 6)), call(257)]), [known(6)])
        self.assertIsNone(call_target(call(257, mask=1)))
        self.assertEqual(successors(0, jump(3), 5), (3,))
        self.assertEqual(successors(0, script_if(3), 5), (1, 3))
        self.assertEqual(successors(4, END, 5), ())

    def test_transfer_ignores_malformed_and_out_of_range(self):
        state = unknown_state()
        self.assertEqual(len(state), len(PARAMS))
        self.assertEqual(transfer(state, bulk((9, 1))), state)
        self.assertEqual(transfer(state, b"\x6b\x02\x02\x00"), state)
        self.assertEqual(transfer(state, b""), state)


class RetailShapeTests(unittest.TestCase):
    def setUp(self):
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture",
                                                        CORE_OPERATIONS | {CHARACTER_OPERATION}))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_retail_start_battle_schema_preserves_padding(self):
        self.assertEqual(start_battle_formation(RETAIL_BATTLE), (0, True))
        fields = {field.name: field for field in command_fields(RETAIL_BATTLE)}
        self.assertEqual(set(fields), {"Formation ID variable", "Background ID variable",
                                       "Background variant variable", "Initiative variable",
                                       "Battle music ID variable", "Keep-music comparison ID variable",
                                       "Flags variable"})
        changed = update_fields(RETAIL_BATTLE, {"Formation ID variable": 9})
        self.assertEqual(changed[2:4], b"\x00\x09")
        self.assertEqual(changed[22], 0)
        with self.assertRaises(ValueError):
            update_fields(RETAIL_BATTLE, {"Formation ID variable": 32})
        with self.assertRaises(ValueError):
            validate_change(RETAIL_BATTLE, RETAIL_BATTLE[:22] + b"\x01")
        direct = bytearray(RETAIL_BATTLE)
        for i in range(7):
            direct[1 + i * 3] = 0
        self.assertIn("Formation ID", {f.name for f in command_fields(bytes(direct))})

    def test_scan_resolves_story_battles_through_driver(self):
        source = self.root / "story"
        # Fixture event ID is 9; it holds the driver's Start battle and calls itself.
        fixture(source, packets=[bulk((0, 7), (1, 4)), call(9), END, RETAIL_BATTLE])
        project = Project(source)
        event_map = decode_event_map(project.effective_events(project.map("0:0:7")))
        self.assertEqual(event_id(event_map.events[0].header), 9)
        self.assertEqual(driver_ids(event_map), {9})
        (resolved,) = battle_calls("0:0:7", 0, event_map, {9})
        self.assertEqual((resolved.formations, resolved.partial, resolved.block, resolved.params[1]),
                         ((7,), False, 1, known(4)))
        index = scan_formation_references(project)
        story = [r for r in index.for_formation(0, 7) if r.kind == STORY]
        self.assertEqual(len(story), 1)
        self.assertIn("formation 7", story[0].location)
        self.assertEqual(len(index.indirect()), 1)   # the driver's own all-indirect packet

    def test_scan_reports_unresolved_and_multiple_candidates(self):
        source = self.root / "random"
        fixture(source, packets=[script_if(3), bulk((0, 20)), jump(5), bulk((0, 21)), jump(5),
                                 call(9), call(300), call(9), END, RETAIL_BATTLE])
        index = scan_formation_references(project := Project(source))
        twenty = [r for r in index.for_formation(0, 20) if r.kind == STORY]
        self.assertEqual([(r.alternatives, r.partial) for r in twenty], [(2, False)])
        self.assertIn("one of 2", twenty[0].location)
        self.assertNotIn("unresolved", twenty[0].location)
        unresolved = [r for r in index.indirect() if r.kind == STORY]
        self.assertEqual([(r.block, r.formation) for r in unresolved], [(7, None)])
        self.assertIn("not a known constant", unresolved[0].location)
        self.assertEqual(project.maps["0:0:7"].key, "0:0:7")

    def test_partial_candidates_are_labelled(self):
        source = self.root / "partial"
        fixture(source, packets=[script_if(3), bulk((0, 30)), jump(3), call(9), END, RETAIL_BATTLE])
        index = scan_formation_references(Project(source))
        (ref,) = [r for r in index.for_formation(0, 30) if r.kind == STORY]
        self.assertTrue(ref.partial)
        self.assertIn("some paths unresolved", ref.location)


if __name__ == "__main__":
    unittest.main()
