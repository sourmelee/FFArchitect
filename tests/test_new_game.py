"""How a game of one's own starts: the commands, reading them back, the window, and test play from New Game."""
import shutil
import tkinter as tk
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from test_event_records import PLACE, header
from test_event_script import END, wait
from test_project import fixture, message_fixture
from test_records import Base as RecordBase
from ffarchitect.games.ffd import new_game as N, test_play as T
from ffarchitect.games.ffd.event_ir import with_events
from ffarchitect.games.ffd.event_script import Command
from ffarchitect.games.ffd.map_pack_writer import insert_chunk
from ffarchitect.games.ffd.project import Project

KEY = "0:0:7"
COLOURS = bytes.fromhex("27030000c8000001000701 00".replace(" ", ""))
FADE = bytes.fromhex("2a0100000000ff001e01")
LINEUP = bytes.fromhex("170400ff010501020 1ff00".replace(" ", ""))
PROLOGUE = [COLOURS, FADE, LINEUP, wait(5), END]


def write_start(source):
    """Map 0:0:0 with its event 1 beside the fixture's map; in these files the party command stands in it too."""
    fixture(source.parent / "start")
    chunk = with_events((source.parent / "start" / "mpk0_0.dat").read_bytes(),
                        [(header(PLACE, 0), [END]), (header(PLACE, 1, 1, 1), PROLOGUE)])
    pack, index = (source / "mpk0_0.dat").read_bytes(), (source / "mpkh0.dat").read_bytes()
    index, pack = insert_chunk(index, pack, 0, 0, chunk)
    (source / "mpk0_0.dat").write_bytes(pack)
    (source / "mpkh0.dat").write_bytes(index)
    (source / "msg0.msd").write_bytes(message_fixture())


class Base(RecordBase):
    def setUp(self):
        super().setUp()
        write_start(self.source)
        for name, origin in (("BLACK", "0:0:0:1:0"), ("FADE_IN", "0:0:0:1:1"), ("COLOURS", "0:0:0:1:0"), ("LINEUP", "0:0:0:1:2")):
            patcher = patch.object(N, name, origin)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.project = Project(self.source)
        self.setup_values = N.NewGame(KEY, 1, 0, 1, (N.Member(0, 2, 4, True, (0, 2, 0, 0, 0), (1, 2)),), 500, ((1, 5), (2, 1)), (3,),
                                      (("Long ago.", ""), ("Hello!", "Hero")), 18)

    def packets(self):
        return [command.packet for command in self.project.event_script(self.project.map(N.MAP), 1)]


class ProjectTests(Base):
    def test_a_start_is_read_back_from_its_commands(self):
        project, setup = self.project, self.setup_values
        self.assertEqual(N.read_new_game(project), (N.ORIGINAL, None))
        N.set_new_game(project, setup)
        self.assertEqual(N.read_new_game(project), (N.OWN, setup))
        self.assertTrue(N.starts_own_game(project))
        packets = self.packets()
        self.assertEqual(packets[0][2:5], b"\0\0\0")                                    # a black screen for the text
        self.assertIn(bytes.fromhex("1700 01".replace(" ", "")) + b"\xff\0" * 4, packets)
        self.assertLess(packets.index(bytes.fromhex("6d000203")), packets.index(bytes.fromhex("0b0000000002")))
        self.assertIn(bytes.fromhex("0700000001f4"), packets)
        self.assertEqual([project.message_record(0, i) for i in (2, 3)], [("Long ago.", ""), ("Hello!", "Hero")])
        path = self.root / "own.ffarchitect"
        project.save(path)
        self.assertEqual(N.read_new_game(Project.load(path)), (N.OWN, setup))

    def test_messages_are_used_again_and_the_original_comes_back(self):
        project, setup = self.project, self.setup_values
        N.set_new_game(project, setup)
        shorter = replace(setup, opening=(("Only this.", ""),))
        N.set_new_game(project, shorter)
        self.assertEqual((N.read_new_game(project)[1], project.message_count(0)), (shorter, 3))
        N.set_new_game(project, replace(setup, opening=(), song=0))
        self.assertEqual(project.message_count(0), 2)
        self.assertEqual(self.packets()[0], N.FADE_OUT)
        N.set_new_game(project, setup)
        N.original_new_game(project)
        self.assertEqual((project.edits, project.message_edits, self.packets()), ({}, {}, PROLOGUE))

    def test_gear_from_the_files_does_not_stay_in_the_bag(self):
        values = self.project.database_values("characters", 0)
        self.project.set_database_values("characters", 0, {**values, 7: 3, 10: 2})
        N.set_new_game(self.project, self.setup_values)
        packets = self.packets()
        for slot, item in ((0, 3), (3, 2)):
            at = packets.index(N.equip(0, slot, 0))
            self.assertEqual(packets[at + 1], N.add_item(item, -1))
        self.assertEqual(N.read_new_game(self.project), (N.OWN, self.setup_values))

    def test_changed_by_hand_is_not_guessed(self):
        N.set_new_game(self.project, self.setup_values)
        commands = self.project.event_script(self.project.map(N.MAP), 1)
        self.project.set_script(N.MAP, 1, [Command(wait(9)), *commands])
        self.assertEqual(N.read_new_game(self.project), (N.CHANGED, None))
        N.set_new_game(self.project, self.setup_values)
        self.assertEqual(N.read_new_game(self.project)[0], N.OWN)

    def test_what_is_refused(self):
        setup = self.setup_values
        for values, words in (({"key": ""}, "map where"), ({"party": ()}, "at least one"), ({"party": setup.party * 2}, "only once"),
                              ({"party": tuple(N.Member(i) for i in range(6))}, "at most 5"), ({"gil": -1}, "Gil"),
                              ({"items": ((1, 100),)}, "1 to 99"), ({"items": ((1, 1), (1, 2))}, "twice"),
                              ({"opening": (("  ", ""),)}, "empty"), ({"x": 9}, "on the map"),
                              ({"party": (N.Member(0, 25),)}, "job"), ({"party": (N.Member(0, 2, 100),)}, "level")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                N.set_new_game(self.project, replace(setup, **values))

    def test_who_can_wear_what(self):
        names = {name: i for i, name in enumerate(field.name for field in N.FIELDS["items"])}
        jobs = {name: i for i, name in enumerate(field.name for field in N.FIELDS["jobs"])}
        def item(ident, **values):
            old = self.project.database_values("items", ident)
            self.project.set_database_values("items", ident, {**old, **{names[key]: value for key, value in values.items()}})
        item(1, item_type=3, item_flags=1)
        item(2, item_type=16)
        item(3, item_type=20, job_mask=0b1000)
        old = self.project.database_values("jobs", 2)
        self.project.set_database_values("jobs", 2, {**old, jobs["equip_type_mask"]: 1 << 2 | 1 << 15, jobs["equip_class"]: 2})
        w = N.Wardrobe(self.project)
        self.assertEqual([w.of(2, slot) for slot in range(5)], [[1, 2], [1, 2], [], [3], []])
        self.assertEqual([w.of(3, slot) for slot in range(5)], [[]] * 5)
        self.assertIn("both hands", w.problem(N.Member(0, equipment=(1, 2, 0, 0, 0))))
        self.assertIn("two shields", w.problem(N.Member(0, equipment=(2, 2, 0, 0, 0))))
        self.assertEqual(w.problem(N.Member(0, equipment=(1, 0, 0, 3, 0))), "")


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
        patcher = patch("tkinter.messagebox.askokcancel", return_value=True)
        self.asked = patcher.start()
        self.addCleanup(patcher.stop)
        return app

    def test_one_step_of_undo_and_the_question(self):
        app = self.app()
        self.assertTrue(app.edit_new_game((self.setup_values, {0: "Rowan"})))
        self.assertIn("for FFSeraph", self.asked.call_args.args[1])
        self.assertEqual(self.project.record_text("characters", 0)[0], "Rowan")
        app.undo()
        self.assertEqual((self.project.edits, self.project.message_edits, self.project.name_edits), ({}, {}, {}))
        app.redo()
        self.assertEqual(N.read_new_game(self.project), (N.OWN, self.setup_values))
        self.assertTrue(app.edit_new_game((None, {})))
        self.assertEqual(N.read_new_game(self.project)[0], N.ORIGINAL)

    def test_no_and_refusals_change_nothing(self):
        app = self.app()
        self.asked.return_value = False
        self.assertFalse(app.edit_new_game((self.setup_values, {})))
        with patch("tkinter.messagebox.showerror") as shown:
            self.assertFalse(app.edit_new_game((replace(self.setup_values, x=9), {0: "Rowan"})))
        self.assertIn("on the map", shown.call_args.args[1])
        self.assertEqual((self.project.edits, self.project.message_edits, self.project.name_edits, app.undo_stack), ({}, {}, {}, []))

    def test_the_window_holds_a_draft(self):
        from ffarchitect.games.ffd.new_game_window import NewGameWindow
        app = self.app()
        window = NewGameWindow(app, app)
        self.assertEqual((window.member.character, window.setup.key, str(window.party_buttons["remove"]["state"])), (0, "", "disabled"))
        with self.assertRaisesRegex(ValueError, "map where"):
            window.values()
        window.setup = replace(window.setup, key=KEY)
        window.name.set("  Rowan ")
        window.change_member(level=7)
        window.opening.add()
        window.opening.text.insert("1.0", "Long ago.")
        app.update()
        self.assertEqual(window.opening.pages, (("Long ago.", ""),))
        window.opening.add()
        window.opening.text.insert("1.0", "Second")
        app.update()
        window.opening.move(-1)
        window.open_jobs[3].set(True)
        setup, names = window.values()
        self.assertEqual((setup.opening, names, setup.jobs, setup.party[0].level),
                         ((("Second", ""), ("Long ago.", "")), {0: "Rowan"}, (3,), 7))
        window.accept()
        self.assertEqual(window.result, (setup, names))
        app.edit_new_game(window.result)
        again = NewGameWindow(app, app)
        self.addCleanup(again.destroy)
        self.assertEqual((again.state, again.setup), (N.OWN, setup))
        self.assertEqual([again.opening.list.tree.item(item, "values")[0] for item in again.opening.list.keys], ["Second", "Long ago."])

    def test_test_play_from_new_game_needs_no_save(self):
        app = self.app()
        app.edit_new_game((self.setup_values, {}))
        window = app.open_test_play()
        self.assertEqual(window.where.get(), "new")
        folder = self.root / "run"
        folder.mkdir()
        (self.root / "graphics-options.txt").write_text("x")
        args = T.start_new_game(self.root / "game", self.source, folder)
        self.assertEqual(args, [str(self.root / "game"), str(self.source), "--save-dir", str(folder / "saves")])
        self.assertEqual((folder / "graphics-options.txt").read_text(), "x")
        self.assertIn("fullscreen 0", (folder / T.DISPLAY).read_text())


if __name__ == "__main__":
    unittest.main()
