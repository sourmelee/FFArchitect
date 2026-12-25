"""New events, copies and deleted events: the project, its builds, the window and the compare view."""
import copy
import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_event_script import END, call, wait
from test_project import fixture
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.android_versions import CORE_OPERATIONS, AndroidAssessment
from ffarchitect.games.ffd.event_ir import decode_event_map, with_events
from ffarchitect.games.ffd.event_records import CHARACTER, FORMS, FREE, PLACE, form_of
from ffarchitect.games.ffd.event_script import Command, Fragment, Slot
from ffarchitect.games.ffd.project import Project

KEY = "0:0:7"
SHOW = bytes([0x21, 12, 1])                       # show actor 12


def header(kind, number, x=0, y=0, **values):
    made = bytearray(FORMS[kind])
    made[0:2] = number.to_bytes(2, "big")
    made[2:4] = x, y
    made[8] = 1
    for at, value in values.items():
        made[int(at[1:], 16)] = value
    return bytes(made)


def write_map(source, events, width=4, height=4):
    """The fixture's map, ``width`` × ``height`` tiles, with these (header, packets) as its events."""
    fixture(source, width=width, height=height, tile_words=tuple(range(1, width * height + 1)))
    raw = with_events((source / "mpk0_0.dat").read_bytes(), events)
    (source / "mpk0_0.dat").write_bytes(raw)
    index = bytearray((source / "mpkh0.dat").read_bytes())
    index[-2:] = len(raw).to_bytes(2, "big")
    (source / "mpkh0.dat").write_bytes(index)


EVENTS = [(header(PLACE, 10, 1, 1), [wait(1), END]),
          (header(CHARACTER, 11, 2, 1), [wait(2), SHOW, call(12, 0)]),
          (header(CHARACTER, 12, 3, 3), [])]


def contents(project, key=KEY):
    return [(event.header, [packet.data for packet in event.packets])
            for event in decode_event_map(project.effective_events(project.map(key))).events]


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = self.root / "source"
        write_map(self.source, EVENTS)
        Image.new("RGBA", (256, 256), "red").save(self.source / "mc1_0.png")
        self.project = Project(self.source)

    def numbers(self, project=None):
        return [int.from_bytes(head[:2], "big") for head, _packets in contents(project or self.project)]


class ProjectTests(Base):
    def test_a_copy_goes_last_with_a_new_number(self):
        project = self.project
        project.set_command(KEY, 1, 0, wait(7))
        project.move_event(KEY, 1, 0, 2)
        made = project.copy_event(KEY, 1)
        self.assertEqual((made.origin, made.map_key, made.commands[0]), (f"{KEY}:1", KEY, Command(wait(7), f"{KEY}:1:0")))
        self.assertEqual(project.paste_event(KEY, made, 3, 0), 3)
        head, packets = contents(project)[3]
        self.assertEqual((int.from_bytes(head[:2], "big"), tuple(head[2:4]), packets), (13, (3, 0), [wait(7), SHOW, call(12, 0)]))
        self.assertEqual(contents(project)[:3], [(header(PLACE, 10, 1, 1), [wait(1), END]),
                                                 (header(CHARACTER, 11, 0, 2), [wait(7), SHOW, call(12, 0)]),
                                                 EVENTS[2]])
        self.assertEqual((project.event_origin(project.map(KEY), 3), project.event_origin(project.map(KEY), 1)),
                         (f"{KEY}:1", None))
        self.assertEqual(project.structural_changes(), [f"Map {KEY} has 1 new event"])
        self.assertEqual(project.copy_event(KEY, 3).origin, f"{KEY}:1")         # a copy of a copy

    def test_a_new_event_is_edited_like_any_other(self):
        project = self.project
        index = project.paste_event(KEY, project.empty_event(CHARACTER), 1, 2)
        head, packets = contents(project)[index]
        self.assertEqual((form_of(head), head[8], packets), (FORMS[CHARACTER], 1, []))
        project.move_event(KEY, index, 2, 2)
        project.set_trigger(KEY, index, 4)
        project.set_event_sprite(KEY, index, 31, 2)
        project.set_movement(KEY, index, (2, 3, 4, 1))
        conditions = bytearray(head[9:40])
        conditions[:5] = b"\x01\x00\x00\x07\x01"
        project.set_appearance(KEY, index, bytes(conditions))
        script = project.open_script(project.map(KEY), index)
        script.insert(Slot(), Fragment((Command(wait(5)), Command(END)), ()))
        project.set_script(KEY, index, script)
        project.set_command(KEY, index, 0, wait(6))
        head, packets = contents(project)[index]
        self.assertEqual((tuple(head[2:4]), head[8], head[0x2b:0x2e], head[0x35], head[9:14], packets),
                         ((2, 2), 4, b"\x00\x1f\x02", 2, b"\x01\x00\x00\x07\x01", [wait(6), END]))
        self.assertEqual(contents(project)[:3], EVENTS)
        place = project.paste_event(KEY, project.empty_event(PLACE), 0, 0)
        self.assertEqual((contents(project)[place][0][7], contents(project)[place][0][8]), (PLACE, 6))
        with self.assertRaises(ValueError):
            project.set_event_sprite(KEY, place, 3, 0)

    def test_a_new_character_blocks_the_way_and_turns_to_the_party(self):
        made = header(CHARACTER, 1)
        self.assertEqual((made[6], made[0x34], made[0x37]), (1, 1, 3))

    def test_deleting_moves_the_edits_and_names_of_later_events(self):
        project = self.project
        project.set_trigger(KEY, 0, 8)
        project.set_command(KEY, 1, 0, wait(9))
        project.move_event(KEY, 2, 0, 0)
        script = project.open_script(project.map(KEY), 2)
        script.insert(Slot(), Fragment((Command(END),), ()))
        project.set_script(KEY, 2, script)
        for index, name in enumerate(("Door", "Guard", "Chest")):
            project.set_annotation(f"event:{KEY}:{index}", {"name": name, "description": "", "favorite": False})
        self.assertEqual(project.event_users(KEY, 2), [(1, 1), (1, 2)])
        project.delete_event(KEY, 0)
        self.assertEqual(contents(project), [(EVENTS[1][0], [wait(9), SHOW, call(12, 0)]), (header(CHARACTER, 12, 0, 0), [END])])
        edit = project.edits[KEY]
        self.assertEqual((edit["triggers"], edit["commands"], edit["events"], list(edit["scripts"]), edit["structure"]),
                         ({}, {"0:0": wait(9).hex()}, {"1": [0, 0]}, ["1"], [1, 2]))
        self.assertEqual({key[-1]: value["name"] for key, value in project.annotations.items()}, {"0": "Guard", "1": "Chest"})
        self.assertEqual(project.structural_changes(), [f"Map {KEY} has 1 deleted event",
                                                        f"Event entry 1 of map {KEY} has another list of commands"])
        self.assertEqual(project.paste_event(KEY, project.copy_event(KEY, 0), 1, 0), 2)
        self.assertEqual(self.numbers(), [11, 12, 13])
        project.delete_event(KEY, 2)
        project.delete_event(KEY, 1)
        self.assertEqual((self.numbers(), project.edits[KEY]["structure"], project.edits[KEY]["scripts"]), ([11], [1], {}))

    def test_what_is_refused(self):
        project = self.project
        made = project.copy_event(KEY, 1)
        for x, y in ((4, 0), (0, 4), (-1, 0), (300, 0)):
            with self.assertRaises(ValueError):
                project.paste_event(KEY, made, x, y)
        for change in (dict(origin="0:0:7:9"), dict(origin="0:0:8:0"), dict(origin=f"{KEY}:0"),
                       dict(header=made.header[:6] + b"\x09" + made.header[7:]), dict(header=made.header[:-1]),
                       dict(commands=(Command(b"\xee\x01"),)), dict(commands=(Command(wait(1), f"{KEY}:1:9"),))):
            before = copy.deepcopy(project.edits)
            with self.subTest(change=change), self.assertRaises(ValueError):
                project.paste_event(KEY, type(made)(**{**made.__dict__, **change}), 0, 0)
            self.assertEqual(project.edits, before)
        for index in (-1, 3, "1"):
            with self.assertRaises(ValueError):
                project.delete_event(KEY, index)
            with self.assertRaises(ValueError):
                project.copy_event(KEY, index)
        self.assertEqual(project.edits, {})

    def test_limits(self):
        many = [(header(CHARACTER, number), []) for number in range(1, 64)]
        write_map(self.root / "full", many)
        project = Project(self.root / "full")
        with self.assertRaisesRegex(ValueError, "63 character events"):
            project.paste_event(KEY, project.copy_event(KEY, 0), 0, 0)
        write_map(self.root / "numbers", [(header(PLACE, 124), []), (header(PLACE, 254), [])])
        project = Project(self.root / "numbers")
        with self.assertRaisesRegex(ValueError, "no free event number"):
            project.paste_event(KEY, project.copy_event(KEY, 0), 0, 0)
        project.delete_event(KEY, 1)
        project.paste_event(KEY, project.copy_event(KEY, 0), 0, 0)
        self.assertEqual(self.numbers(project), [124, 126])                    # 125 is the player

    def test_common_events_stay(self):
        project = self.project
        with patch("ffarchitect.games.ffd.event_records.COMMON_EVENTS", 7):
            for change in (lambda: project.delete_event(KEY, 0),
                           lambda: project.paste_event(KEY, project.copy_event(KEY, 0), 0, 0)):
                with self.assertRaisesRegex(ValueError, "Common events"):
                    change()
        self.assertEqual(project.edits, {})

    def test_back_to_the_files_leaves_no_edit(self):
        project = self.project
        project.paste_event(KEY, project.empty_event(PLACE), 0, 0)
        project.delete_event(KEY, 3)
        self.assertEqual((project.edits, project.structural_changes()), ({}, []))

    def test_saved_loaded_and_refused_when_changed(self):
        project = self.project
        index = project.paste_event(KEY, project.copy_event(KEY, 1), 0, 0)
        project.set_trigger(KEY, index, 4)
        project.delete_event(KEY, 0)
        project.paint(KEY, 0, 0, 0, 9)
        path = self.root / "project.ffarchitect.json"
        project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual((data["version"], data["edits"][KEY]["structure"][:2]), (14, [1, 2]))
        loaded = Project.load(path)
        self.assertEqual((loaded.edits, contents(loaded)), (project.edits, contents(project)))
        record = data["edits"][KEY]["structure"][2]
        for change in ({"version": 13}, {"structure": [2, 1]}, {"structure": [1, 1]}, {"structure": [7]},
                       {"structure": [1, 2, {**record, "from": "0:0:7:5"}]},
                       {"structure": [1, 2, {**record, "header": record["header"][:12] + "09" + record["header"][14:]}]},
                       {"structure": [1, 2, {**record, "commands": [["ee", None]]}]},
                       {"structure": [1, 2, {**record, "extra": 1}]}, {"structure": [1, 2, record, record]},
                       {"structure": "x"}):
            bad = copy.deepcopy(data)
            if "version" in change:
                bad.update(change)
            else:
                bad["edits"][KEY].update(change)
            path.write_text(json.dumps(bad))
            with self.subTest(change=str(change)[:60]), self.assertRaises(ValueError):
                Project.load(path)

    def test_projects_without_such_changes_keep_their_format(self):
        self.project.set_trigger(KEY, 0, 8)
        path = self.root / "project.ffarchitect.json"
        self.project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual((data["version"], "structure" in data["edits"][KEY]), (10, False))

    def test_builds_are_for_ffseraph_and_keep_tiles_and_areas(self):
        project = self.project
        index = project.paste_event(KEY, project.empty_event(CHARACTER), 1, 2)
        project.set_event_sprite(KEY, index, 31, 2)
        project.delete_event(KEY, 0)
        project.paint(KEY, 0, 3, 3, 77)
        project.build(self.root / "build")
        report = json.loads((self.root / "build" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual((report["target"], report["project_format"], len(report["structural_changes"])), ("ffseraph", 19, 2))
        built = Project(self.root / "build")
        self.assertEqual(contents(built), contents(project))
        self.assertEqual(built.map(KEY).tile(0, 3, 3), 77)
        source, made = project.map(KEY).source, built.map(KEY).raw
        start = int.from_bytes(source[:4], "big") + 4
        changed = [at for at in range(start) if source[at] != made[at]]
        self.assertEqual(len(changed), 1)                                      # the painted tile
        self.assertEqual(sorted(project.build_for_test(self.root / "test")), ["mpk0_0.dat", "mpkh0.dat"])
        self.assertEqual(contents(Project(self.root / "test")), contents(project))

    def test_compare_and_take_over(self):
        project = self.project
        project.set_trigger(KEY, 1, 4)
        project.paste_event(KEY, project.empty_event(PLACE), 0, 0)
        project.delete_event(KEY, 0)
        other = C.without_edits(project)
        changes = C.Comparison(project, other).run()
        self.assertEqual([(c.kind, c.where, c.can_take_over) for c in changes],
                         [("events", (KEY,), True), ("event", (KEY, None, 0), False), ("start", (KEY, 1), True),
                          ("event", (KEY, 2, None), False)])
        self.assertEqual((changes[0].before.numbers, changes[0].after.numbers), ((11, 12, 13), (10, 11, 12)))
        target = Project(self.source)
        target.paint(KEY, 0, 0, 0, 9)
        C.take_over(target, changes)
        self.assertEqual((contents(target), target.edits[KEY]["cells"]), (contents(project), {"0:0:0": 9}))
        C.take_over(target, C.Comparison(other, target).run())
        self.assertEqual(target.edits, {})
        # Another folder: such a list can be looked at, not taken over.
        project.build_for_test(self.root / "made")
        kinds = {c.kind for c in C.Comparison(Project(self.root / "made"), other).run()}
        self.assertEqual(kinds, {"event", "start"})


class WindowTests(Base):
    def app(self):
        from ffarchitect.gui import App
        try:
            app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.project)
        app.maps.selection_set(0)
        app.select_map()
        app.tabs.select(app.event_tab)
        patcher = patch("tkinter.messagebox.askokcancel", return_value=True)
        self.asked = patcher.start()
        self.addCleanup(patcher.stop)
        return app

    def select(self, app, index):
        app.event_list.selection_clear(0, "end")
        app.event_list.selection_set(index)
        app.show_event()

    def state(self, app):
        return {key for key, button in app.event_buttons.items() if str(button["state"]) == "normal"}

    def test_new_event_opens_its_window_and_is_one_undo_step(self):
        app = self.app()
        self.assertEqual(self.state(app), {"new"})
        self.assertEqual(app.new_event(CHARACTER, (1, 2)), 3)
        self.assertIn("for FFSeraph", self.asked.call_args.args[1])
        window = app.tool_window("event")
        self.assertEqual((window.event_index, app.event_list.curselection(), app.event_list.get(3)[-5:]), (3, (3,), "· new"))
        self.assertEqual(self.state(app), {"new", "copy", "duplicate", "delete"})
        self.assertEqual(len(app.current.raw) - len(app.current.source), 65)
        app.project.set_trigger(KEY, 3, 6)                       # the window's own edits work on it
        app.remember(("trigger", KEY, (3,), 1, 6))
        app.undo()
        app.undo()
        self.assertEqual((app.project.edits, len(app.events), app.tool_window("event")), ({}, 3, None))
        self.assertEqual(app.current.raw, app.current.source)
        app.redo()
        self.assertEqual((self.numbers(), len(app.events)), ([10, 11, 12, 13], 4))
        self.assertEqual(self.asked.call_count, 1)

    def test_copy_paste_duplicate_and_delete(self):
        app = self.app()
        self.select(app, 1)
        app.copy_event()
        self.assertIn("paste", self.state(app))
        self.assertEqual(app.paste_event((0, 3)), 3)
        self.select(app, 1)
        self.assertEqual(app.duplicate_event(), 4)
        self.assertEqual([tuple(head[2:4]) for head, _packets in contents(self.project)][3:], [(0, 3), (3, 1)])
        self.asked.reset_mock()
        self.select(app, 2)
        self.assertTrue(app.delete_event())
        question = self.asked.call_args.args[1]
        self.assertIn("Delete event 12", question)
        self.assertIn("6 commands on this map move, show or call it", question)
        self.assertEqual((self.numbers(), app.event_list.size(), app.event_list.curselection()), ([10, 11, 13, 14], 4, ()))
        for _ in range(3):
            app.undo()
        self.assertEqual((contents(self.project), self.project.edits), (EVENTS, {}))

    def test_no_means_no_and_the_menu_follows_the_tile(self):
        app = self.app()
        self.asked.return_value = False
        self.assertFalse(app.new_event(PLACE, (0, 0)))
        self.select(app, 0)
        self.assertFalse(app.delete_event())
        self.assertEqual((self.project.edits, app.undo_stack), ({}, []))
        labels = lambda menu: [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) == "command"]
        self.assertEqual(labels(app.build_event_menu(0, 0, None)),
                         ["New character here", "New place to step on or examine here", "New door here...",
                          "Paste event here", "Move the selected event here"])
        self.assertEqual(labels(app.build_event_menu(1, 1, 0))[::4], ["Edit event...", "Paste event here"])
        self.assertEqual((app.event_at(1, 1), app.event_at(0, 0)), (0, None))
        self.asked.return_value = True
        app.move_event_to(0, 0)
        self.assertEqual(self.project.edits[KEY]["events"], {"0": [0, 0]})

    def test_a_pasted_event_from_another_map_asks(self):
        app = self.app()
        self.select(app, 0)
        app.copy_event()
        app.event_clipboard = type(app.event_clipboard)(**{**app.event_clipboard.__dict__, "map_key": "0:0:8"})
        app.paste_event((0, 0))
        self.assertIn("from map 0:0:8", self.asked.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
