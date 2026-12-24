"""Structured (RPG Maker-style) command listing: display-only nesting rules."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root
sys.path.insert(0, str(oracle_root()))

from ffarchitect.games.ffd.command_list import (COMMAND, ELSE, END, IF, LABEL, NO, TAIL, YES_NO,
                                      block_rows, structure)

WAIT = bytes([0x32, 0, 10])


def if_not(target):
    return bytes([0x3d]) + bytes(23) + target.to_bytes(2, "big", signed=True)


def jump(target):
    return bytes([0x3f]) + target.to_bytes(2, "big", signed=True)


def yes_no(no_target):
    return bytes([0x3b, 0, 5, 0]) + no_target.to_bytes(2, "big", signed=True)


def shape(rows):
    return [(row.depth, row.kind, row.block) for row in rows]


class StructureTests(unittest.TestCase):
    def assert_each_block_once(self, packets, rows):
        shown = [row.block for row in rows if row.block is not None and row.kind not in (LABEL, TAIL)]
        self.assertEqual(shown, list(range(len(packets))))

    def test_if_else_folds_the_forward_jump(self):
        packets = [WAIT, if_not(4), WAIT, jump(6), WAIT, WAIT, WAIT]
        rows = structure(packets)
        self.assertEqual(shape(rows), [(0, COMMAND, 0), (0, IF, 1), (1, COMMAND, 2), (0, ELSE, 3),
                                       (1, COMMAND, 4), (1, COMMAND, 5), (0, END, None),
                                       (0, COMMAND, 6), (0, TAIL, 7)])
        self.assert_each_block_once(packets, rows)

    def test_if_without_else(self):
        rows = structure([if_not(2), WAIT, WAIT])
        self.assertEqual(shape(rows), [(0, IF, 0), (1, COMMAND, 1), (0, END, None),
                                       (0, COMMAND, 2), (0, TAIL, 3)])

    def test_if_to_end_of_script_nests_the_rest(self):
        rows = structure([if_not(3), WAIT, WAIT])
        self.assertEqual(shape(rows), [(0, IF, 0), (1, COMMAND, 1), (1, COMMAND, 2), (0, END, None),
                                       (0, TAIL, 3)])

    def test_backward_targets_stay_flat_with_labels(self):
        packets = [WAIT, if_not(0), WAIT, jump(1)]
        rows = structure(packets)
        self.assertEqual(shape(rows), [(0, LABEL, 0), (0, COMMAND, 0), (0, LABEL, 1), (0, COMMAND, 1),
                                       (0, COMMAND, 2), (0, COMMAND, 3), (0, TAIL, 4)])
        self.assert_each_block_once(packets, rows)

    def test_target_outside_the_enclosing_body_is_not_folded(self):
        # The inner If jumps past the outer If's end: listed flat with a label.
        packets = [if_not(3), if_not(4), WAIT, WAIT, WAIT]
        rows = structure(packets)
        self.assertEqual(shape(rows), [(0, IF, 0), (1, COMMAND, 1), (1, COMMAND, 2), (0, END, None),
                                       (0, COMMAND, 3), (0, LABEL, 4), (0, COMMAND, 4), (0, TAIL, 5)])

    def test_else_jump_beyond_the_parent_is_not_folded(self):
        # Inner If's block before its target jumps to 6, past the outer body (ends at 5).
        packets = [if_not(5), if_not(4), WAIT, jump(6), WAIT, WAIT]
        rows = structure(packets)
        self.assertEqual([row.kind for row in rows if row.depth == 1], [IF, END, COMMAND])
        self.assertNotIn(ELSE, [row.kind for row in rows])
        self.assert_each_block_once(packets, rows)

    def test_yes_no_with_both_branches(self):
        packets = [yes_no(3), WAIT, jump(4), WAIT, WAIT]
        rows = structure(packets)
        self.assertEqual(shape(rows), [(0, YES_NO, 0), (0, "case", None), (1, COMMAND, 1), (0, NO, 2),
                                       (1, COMMAND, 3), (0, END, None), (0, COMMAND, 4), (0, TAIL, 5)])

    def test_plain_jump_gets_a_label_and_text(self):
        rows = structure([jump(2), WAIT, WAIT])
        self.assertEqual(rows[0].text, "Jump to block 2")
        self.assertEqual(shape(rows)[2:4], [(0, LABEL, 2), (0, COMMAND, 2)])
        self.assertEqual(structure([jump(1)])[0].text, "End event (jump past the last block)")

    def test_empty_event_and_block_rows(self):
        self.assertEqual(shape(structure([])), [(0, TAIL, 0)])
        rows = structure([WAIT, if_not(3), WAIT])
        self.assertEqual(block_rows(rows), {0: 0, 1: 1, 2: 2})

    def test_operand_summary_names_choices(self):
        rows = structure([WAIT])
        self.assertTrue(rows[0].text.startswith("Wait"), rows[0].text)
        self.assertEqual(rows[0].category, "Wait")


class RouteTextTests(unittest.TestCase):
    def test_routes_read_as_words(self):
        from ffarchitect.games.ffd.command_list import command_text
        self.assertEqual(command_text(bytes.fromhex("68 7d 04 00 04 01 01 12 86")),
                         "Move the player: walk down x2, face left, step 0x86")
        self.assertEqual(command_text(bytes.fromhex("68 05 04 00 01 45")), "Move actor 5: stand and wait")
        self.assertEqual(command_text(bytes.fromhex("68 05 04 04 00")), "Move the actor in variable 5: no steps")
        self.assertEqual(command_text(b"\x69"), "Wait until the movement ends")


if __name__ == "__main__":
    unittest.main()
