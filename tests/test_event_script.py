"""Inserting, deleting, moving and copying event commands: the list, the project and its builds."""
import copy
import json
import random
import tempfile
import unittest
from pathlib import Path

from test_project import fixture
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.android_versions import CORE_OPERATIONS, AndroidAssessment
from ffarchitect.games.ffd.command_list import COMMAND, ELSE, IF, TAIL, YES_NO, structure
from ffarchitect.games.ffd.event_commands import is_travel
from ffarchitect.games.ffd.command_palette import STRUCTURES, is_offered
from ffarchitect.games.ffd.event_ir import decode_event_map
from ffarchitect.games.ffd.event_script import (Command, Fragment, Script, Slot, fragment, jumps_into, slot_of, whole)
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.script_edits import with_steps
from ffarchitect.games.ffd.script_editing import neighbour_slot, selected_range
from unittest.mock import patch

KEY = "0:0:7"


def wait(frames):
    return b"\x32" + frames.to_bytes(2, "big")


def jump(block):
    return b"\x3f" + block.to_bytes(2, "big")


def if_(false_block):
    return bytes.fromhex("3d000001000000000000000c0802000000000000000100 00") + false_block.to_bytes(2, "big")


def call(event, block=0, mask=0):
    return bytes([0x66, 1, mask]) + event.to_bytes(2, "big") + block.to_bytes(2, "big")


END = b"\x57"
IF_ELSE = [wait(1), if_(4), wait(2), jump(5), wait(3), wait(4)]          # wait; if: wait / else: wait; wait


def script(packets, **options):
    return Script([Command(packet, str(i)) for i, packet in enumerate(packets)], **options)


def packets(made):
    return [command.packet for command in made.commands()]


NEW = Fragment((Command(wait(9)),), ())


class ScriptTests(unittest.TestCase):
    def test_nothing_changes_by_itself(self):
        for commands in (IF_ELSE, [], [jump(0)], [jump(1)], [wait(1), jump(2)]):
            self.assertEqual(packets(script(commands)), commands)
        with self.assertRaises(ValueError):
            script([jump(2)])

    def test_inserting_at_each_place_of_a_structure(self):
        for slot, expected in (
                (Slot(before=1), [wait(1), wait(9), if_(5), wait(2), jump(6), wait(3), wait(4)]),
                (Slot(before=2), [wait(1), if_(5), wait(9), wait(2), jump(6), wait(3), wait(4)]),
                (Slot(before=3), [wait(1), if_(5), wait(2), wait(9), jump(6), wait(3), wait(4)]),
                (Slot(before=4), [wait(1), if_(4), wait(2), jump(6), wait(9), wait(3), wait(4)]),
                (Slot(inside=3), [wait(1), if_(4), wait(2), jump(6), wait(3), wait(9), wait(4)]),
                (Slot(before=5), [wait(1), if_(4), wait(2), jump(5), wait(3), wait(9), wait(4)]),
                (Slot(), [*IF_ELSE, wait(9)])):
            made = script(IF_ELSE)
            made.insert(slot, NEW)
            self.assertEqual(packets(made), expected, slot)
        with self.assertRaises(ValueError):
            script(IF_ELSE).insert(Slot(inside=0), NEW)

    def test_ends_at_one_place_stay_apart(self):
        nested = [if_(3), if_(3), wait(1), wait(2)]            # both Ifs end before block 3
        for slot, expected in ((Slot(inside=1), [if_(4), if_(4), wait(1), wait(9), wait(2)]),
                               (Slot(inside=0), [if_(4), if_(3), wait(1), wait(9), wait(2)]),
                               (Slot(before=3), [if_(3), if_(3), wait(1), wait(9), wait(2)])):
            made = script(nested)
            made.insert(slot, NEW)
            self.assertEqual(packets(made), expected, slot)

    def test_a_jump_to_a_command_runs_what_is_put_before_it(self):
        made = script([wait(1), wait(2), jump(1)])
        made.insert(Slot(before=1), NEW)
        self.assertEqual(packets(made), [wait(1), wait(9), wait(2), jump(1)])

    def test_a_jump_to_the_next_command_goes_on_doing_nothing(self):
        made = script([wait(1), jump(2), wait(2)])
        made.insert(Slot(before=2), NEW)
        self.assertEqual(packets(made), [wait(1), jump(2), wait(9), wait(2)])
        made.move(3, 4, Slot(before=0))
        self.assertEqual(packets(made), [wait(2), wait(1), jump(3), wait(9)])
        # An empty Else in an If: the new command belongs to the outer If, not to the Else.
        made = script([if_(4), if_(4), wait(1), jump(4), wait(2)])
        made.insert(Slot(inside=0), NEW)
        self.assertEqual(packets(made), [if_(5), if_(4), wait(1), jump(4), wait(9), wait(2)])
        # A last jump past the end still ends the event.
        made = script([wait(1), jump(2)])
        made.insert(Slot(), NEW)
        self.assertEqual(packets(made), [wait(1), jump(3), wait(9)])

    def test_new_command_with_destinations(self):
        made = script([wait(1), wait(2), wait(3)])
        self.assertEqual(made.insert_command(Slot(before=1), Command(jump(2))), 1)
        self.assertEqual(packets(made), [wait(1), jump(3), wait(2), wait(3)])
        made = script([wait(1), wait(2)])
        made.insert_command(Slot(before=0), Command(jump(2)))        # the end of the script
        self.assertEqual(packets(made), [jump(3), wait(1), wait(2)])
        with self.assertRaises(ValueError):
            script([wait(1)]).insert_command(Slot(), Command(jump(5)))
        made = script([wait(1), wait(2), jump(1)])
        made.replace(1, Command(END))
        self.assertEqual(packets(made), [wait(1), END, jump(1)])

    def test_delete_keeps_jumps_alive(self):
        made = script([wait(1), wait(2), wait(3), jump(1)])
        made.delete(1, 2)
        self.assertEqual(packets(made), [wait(1), wait(3), jump(1)])
        self.assertEqual(jumps_into([wait(1), wait(2), wait(3), jump(1)], 1, 2, [((7, 3), 1)]),
                         ["Block 3 leads to block 1", "Event (7, 3) calls this one from block 1"])
        self.assertEqual(jumps_into(IF_ELSE, 5, 6), [])              # the end of a structure is no jump
        made = script(IF_ELSE)
        made.delete(3, 5)                                            # the Else and its branch
        self.assertEqual(packets(made), [wait(1), if_(3), wait(2), wait(4)])

    def test_move_takes_the_jumps_along(self):
        made = script([wait(1), wait(2), wait(3), jump(1)])
        self.assertEqual(made.move(1, 2, Slot(before=3)), 2)
        self.assertEqual(packets(made), [wait(1), wait(3), wait(2), jump(2)])
        made = script(IF_ELSE)
        self.assertEqual(made.move(1, 5, Slot()), 2)
        self.assertEqual(packets(made), [wait(1), wait(4), if_(5), wait(2), jump(6), wait(3)])
        with self.assertRaises(ValueError):
            script(IF_ELSE).move(1, 5, Slot(before=2))
        with self.assertRaises(ValueError):
            script(IF_ELSE).move(1, 5, Slot(inside=3))

    def test_copy_and_paste(self):
        source = script([wait(1), if_(4), wait(2), jump(0), wait(3)])
        self.assertFalse(source.copy(2, 3).leads_outside)
        copied = source.copy(1, 4)
        self.assertTrue(copied.leads_outside)
        made = script([wait(7), wait(8)])
        self.assertEqual(made.insert(Slot(before=1), copied), 1)
        self.assertEqual(packets(made), [wait(7), if_(4), wait(2), jump(4), wait(8)])

    def test_calls_and_own_calls_follow(self):
        made = script([wait(1), wait(2), call(9, 1)], calls={(3, 4): 1}.items(), ident=9)
        made.insert(Slot(before=0), NEW)
        self.assertEqual(packets(made), [wait(9), wait(1), wait(2), call(9, 2)])
        self.assertEqual(made.calls(), {(3, 4): 2})

    def test_random_lists_come_back(self):
        source = random.Random(5)
        for _ in range(300):
            count = source.randrange(1, 14)
            commands = [source.choice((wait(i), if_(source.randrange(count + 1)), jump(source.randrange(count + 1))))
                        for i in range(count)]
            rows = structure(commands, slots=True)
            for index, row in enumerate(rows):
                if row.kind not in (COMMAND, IF, YES_NO, TAIL):
                    continue
                made = script(commands)
                at = made.insert(slot_of(rows, index, count), NEW)
                shown = next(r for r in structure(packets(made), slots=True) if r.block == at and r.kind == COMMAND)
                self.assertEqual(shown.depth, row.depth, (commands, row))
                again = Script(made.commands())
                again.delete(at, at + 1)
                self.assertEqual(packets(again), commands, (commands, row))


class SelectionTests(unittest.TestCase):
    rows = structure(IF_ELSE, slots=True)

    def index(self, kind, block):
        return next(i for i, row in enumerate(self.rows) if (row.kind, row.block) == (kind, block))

    def test_selected_range(self):
        at = self.index
        self.assertEqual(selected_range(self.rows, [at(COMMAND, 0)]), (0, 1))
        self.assertEqual(selected_range(self.rows, [at(IF, 1)]), (1, 5))
        self.assertEqual(selected_range(self.rows, [at(ELSE, 3)]), (3, 5))
        self.assertEqual(selected_range(self.rows, [at(COMMAND, 2)]), (2, 3))
        self.assertEqual(selected_range(self.rows, [at(COMMAND, 2), at(COMMAND, 4)]), (1, 5))     # both branches
        self.assertEqual(selected_range(self.rows, [at(COMMAND, 0), at(COMMAND, 2)]), (0, 5))
        self.assertIsNone(selected_range(self.rows, [at(TAIL, 6)]))
        self.assertTrue(whole(self.rows, 0, 5))
        self.assertFalse(whole(self.rows, 2, 5))

    def test_moving_down_and_up_visits_every_place(self):
        """A command goes through both branches and out again, and back the same way."""
        commands, at, seen = [wait(9), *[p if p[0] == 0x32 else p[:-1] + bytes([p[-1] + 1]) for p in IF_ELSE]], 0, []
        for step in (1, -1):
            while True:
                rows = structure(commands, slots=True)
                slot = neighbour_slot(rows, at, at + 1, step, len(commands))
                if slot is None:
                    break
                made = script(commands)
                at = made.move(at, at + 1, slot)
                commands = packets(made)
                seen.append((at, next(r.depth for r in structure(commands) if r.block == at and r.kind == COMMAND)))
        down = [(1, 0), (2, 1), (3, 1), (4, 1), (5, 1), (5, 0), (6, 0)]
        self.assertEqual(seen[:7], down)
        self.assertEqual(seen[7:], [*reversed(down[:-1]), (0, 0)])


def two_events(source, first, second):
    """The fixture's map with a second event, ID 10."""
    fixture(source, packets=first)
    raw = (source / "mpk0_0.dat").read_bytes()
    decoded = decode_event_map(raw)
    header = bytearray(decoded.events[0].header)
    header[1] = 10
    body = lambda head, commands: (bytes(head) + len(commands).to_bytes(2, "big")
                                   + b"".join(bytes([len(p)]) + p for p in commands))
    raw = decoded.prefix + b"\x02" + body(decoded.events[0].header, first) + body(header, second) + decoded.trailing
    (source / "mpk0_0.dat").write_bytes(raw)
    index = bytearray((source / "mpkh0.dat").read_bytes())
    index[-2:] = len(raw).to_bytes(2, "big")
    (source / "mpkh0.dat").write_bytes(index)


class ProjectScriptTests(unittest.TestCase):
    first = [wait(1), wait(2), b"\x51"]
    second = [call(9, 1), call(9), END]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = self.root / "source"
        two_events(self.source, self.first, self.second)
        self.project = Project(self.source)

    def script(self, project=None, event=0):
        project = project or self.project
        return project.open_script(project.map(KEY), event)

    def packets(self, project=None, event=0):
        project = project or self.project
        return [command.packet for command in project.event_script(project.map(KEY), event)]

    def insert(self, packet=wait(9), slot=Slot(before=0), event=0):
        made = self.script(event=event)
        made.insert(slot, Fragment((Command(packet),), ()))
        self.project.set_script(KEY, event, made)

    def test_insert_updates_calls_and_going_back_leaves_no_edit(self):
        self.insert()
        self.assertEqual(self.packets(), [wait(9), *self.first])
        self.assertEqual(self.packets(event=1), [call(9, 2), call(9), END])
        self.assertEqual(self.project.structural_changes(), [f"Event entry 0 of map {KEY} has another list of commands"])
        effective = decode_event_map(self.project.effective_events(self.project.map(KEY)))
        self.assertEqual([[p.data for p in event.packets] for event in effective.events],
                         [[wait(9), *self.first], [call(9, 2), call(9), END]])
        made = self.script()
        made.delete(0, 1)
        self.project.set_script(KEY, 0, made)
        self.assertEqual((self.project.edits, self.project.structural_changes()), ({}, []))

    def test_same_places_and_sizes_stay_an_edit_in_place(self):
        made = self.script()
        made.replace(0, Command(wait(5)))
        self.project.set_script(KEY, 0, made)
        self.assertEqual(self.project.edits[KEY]["commands"], {"0:0": wait(5).hex()})
        self.assertEqual(self.project.structural_changes(), [])

    def test_ordinary_edits_work_on_a_changed_list(self):
        self.project.set_command(KEY, 0, 1, wait(7))
        self.insert()
        self.project.set_command(KEY, 0, 2, wait(8), expected_current=wait(7))
        self.assertEqual(self.packets(), [wait(9), wait(1), wait(8), b"\x51"])
        self.project.set_command(KEY, 0, 1, jump(3), replace=True)
        self.assertEqual(self.packets()[1], jump(3))
        for block, packet in ((9, wait(1)), (3, b"\x52"), (0, b"\x32\x00")):
            with self.assertRaises(ValueError):
                self.project.set_command(KEY, 0, block, packet)
        with self.assertRaises(ValueError):
            self.project.set_command(KEY, 0, 1, wait(3), expected_current=wait(99))

    def test_a_replaced_command_can_come_back(self):
        """Also when the list changed before or after it was replaced."""
        two_events(self.root / "old", [b"\x51", b"\xee\x01\x02"], self.second)       # block 1 is no offered command
        self.project = Project(self.root / "old")
        self.project.set_command(KEY, 0, 1, wait(3), replace=True)
        self.insert()
        self.project.set_command(KEY, 0, 2, b"\xee\x01\x02", replace=True)
        self.project.set_command(KEY, 0, 2, jump(3), replace=True)
        self.project.set_command(KEY, 0, 2, b"\xee\x01\x02", replace=True)
        self.assertEqual(self.packets(), [wait(9), b"\x51", b"\xee\x01\x02"])
        with self.assertRaises(ValueError):
            self.project.set_command(KEY, 0, 2, b"\xee\x01\x03", replace=True)

    def test_only_known_commands_are_stored(self):
        for command in (Command(b"\xee\x01"), Command(b"\x51\x00", f"{KEY}:0:2"), Command(wait(1), f"{KEY}:0:9"),
                        Command(wait(1), "0:0:99:0:0"), Command(wait(1), "nonsense"), Command(jump(77))):
            before = copy.deepcopy(self.project.edits)
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.project.set_script(KEY, 0, [*self.project.event_script(self.project.map(KEY), 0), command])
            self.assertEqual(self.project.edits, before)

    def test_guards(self):
        with self.assertRaisesRegex(ValueError, "Source map changed"):
            self.project.set_script(KEY, 0, self.script(), expected_hash="0")
        with self.assertRaisesRegex(ValueError, "The event changed"):
            self.project.set_script(KEY, 0, self.script(), expected=[])

    def test_calls_from_a_variable_are_reported(self):
        two_events(self.root / "indirect", self.first, [call(9, 1, 2), call(4, 0, 3), call(8, 1, 2), END])
        project = Project(self.root / "indirect")
        known, unknown = project.script_calls(project.map(KEY), 0)
        self.assertEqual((known, len(unknown)), ({}, 2))
        self.assertIn("reads from a variable", unknown[0])

    def test_saved_and_loaded(self):
        self.insert()
        path = self.root / "project.ffarchitect.json"
        self.project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual(data["version"], 13)
        self.assertEqual(data["edits"][KEY]["scripts"]["0"][0], [wait(9).hex(), None])
        self.assertEqual(Project.load(path).edits, self.project.edits)
        for change in ({"version": 12}, {"scripts": []}, {"scripts": {"0": [["zz", None]]}},
                       {"scripts": {"0": [[b"\xee".hex(), None]]}}, {"scripts": {"x": []}}):
            bad = copy.deepcopy(data)
            if "version" in change:
                bad.update(change)
            else:
                bad["edits"][KEY].update(change)
            path.write_text(json.dumps(bad))
            with self.subTest(change=change), self.assertRaises(ValueError):
                Project.load(path)

    def test_projects_without_such_changes_keep_their_format(self):
        self.project.set_command(KEY, 0, 0, wait(5))
        path = self.root / "project.ffarchitect.json"
        self.project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual((data["version"], "scripts" in data["edits"][KEY]), (10, False))

    def test_build_is_for_ffseraph(self):
        self.insert()
        self.project.build(self.root / "build")
        report = json.loads((self.root / "build" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual((report["target"], report["project_format"], len(report["structural_changes"])), ("ffseraph", 16, 1))
        self.assertEqual(self.packets(Project(self.root / "build")), [wait(9), *self.first])
        folder = self.root / "test"
        self.assertEqual(sorted(self.project.build_for_test(folder)), ["mpk0_0.dat", "mpkh0.dat"])
        built = Project(folder)
        self.assertEqual(self.packets(built), [wait(9), *self.first])
        self.assertEqual(built.map(KEY).raw[4:22], self.project.map(KEY).raw[4:22])

    def test_steps_of_a_route(self):
        route = bytes([0x68, 5, 0, 0, 2, 1, 1])
        self.assertEqual(with_steps(route, 4), bytes([0x68, 5, 0, 0, 4, 1, 1, 0x0b, 0x0b]))
        self.assertEqual(with_steps(route, 1), bytes([0x68, 5, 0, 0, 1, 1]))
        with self.assertRaises(ValueError):
            with_steps(route[:-1], 3)

    def test_every_structure_is_offered_and_reads_as_one(self):
        for entry in STRUCTURES:
            self.assertTrue(is_offered(entry.packet), entry.title)
            made = Script([Command(wait(1))])
            made.insert(Slot(before=0), fragment([Command(entry.packet), *map(Command, entry.parts)]))
            self.project.set_script(KEY, 0, made)
            kinds = [row.kind for row in structure(self.packets())]
            if is_travel(entry.packet):
                self.assertEqual((kinds[:2], len(entry.parts)), (["command"] * 2, 1))
                continue
            self.assertIn(kinds[0], (IF, YES_NO))
            self.assertEqual(ELSE in kinds or "no" in kinds, bool(entry.parts), entry.title)

    def test_compare_and_take_over(self):
        self.insert()
        self.project.set_command(KEY, 0, 2, wait(6))
        other = C.without_edits(self.project)
        changes = C.Comparison(self.project, other).run()
        self.assertEqual([(c.kind, c.where, c.can_take_over) for c in changes],
                         [("commands", (KEY, 0), True), ("command", (KEY, 0, 0, None), False),
                          ("command", (KEY, 0, 2, 1), True), ("command", (KEY, 1, 0, 0), True)])
        target = Project(self.source)
        C.take_over(target, changes)
        self.assertEqual(target.edits, self.project.edits)
        C.take_over(target, C.Comparison(other, target).run())
        self.assertEqual(target.edits, {})
        # A single command of a list with other numbers gets the numbers of this one.
        C.take_over(target, [changes[2]])
        self.assertEqual(self.packets(target), [wait(1), wait(6), b"\x51"])

    def test_equal_commands_behind_a_new_one_are_no_changes(self):
        one = [wait(1), jump(3), wait(2), wait(3)]
        two = [wait(9), wait(1), jump(4), wait(2), wait(3)]
        self.assertEqual([(i, j) for i, j, a, b in C.command_pairs(one, two) if a != b], [(None, 0)])


if __name__ == "__main__":
    unittest.main()
