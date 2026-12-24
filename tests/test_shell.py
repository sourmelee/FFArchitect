"""The shared window with a stub game: nothing in it may need Final Fantasy Dimensions."""
import json
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import ffarchitect
from ffarchitect import games, gui
from ffarchitect.core.preferences import Workspace, load_workspace, save_workspace
from ffarchitect.shell import Draft, Shell

PACKAGE = Path(ffarchitect.__file__).resolve().parent


class StubProject:
    def __init__(self, source):
        self.source = Path(source)
        self.edits = {}

    def save(self, path):
        Path(path).write_text(json.dumps({"format": "ffarchitect", "version": 1, "game": "stub",
                                          "source": str(self.source), "edits": self.edits}), encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        project = cls(data["source"])
        project.edits = data["edits"]
        return project


class StubWindow(Shell):
    """A module window that adds one menu, one edit kind and one draft."""
    draft = False

    def game_menus(self, bar, add):
        menu = tk.Menu(bar, tearoff=False)
        add(menu, "Set value", lambda: self.set_value("a", 1), "undo")
        return [("Stub", menu)]

    def set_value(self, key, value):
        old = self.project.edits.get(key)
        self.project.edits[key] = value
        self.remember(("value", key, (), old, value))

    def restore(self, kind, key, location, old, new, reverse):
        value = old if reverse else new
        if value is None:
            self.project.edits.pop(key)
        else:
            self.project.edits[key] = value

    def drafts(self, saving=False):
        return [Draft("Unapplied stub", "Discard the stub draft?", "the stub draft")] if self.draft else []


def stub_module(window=None):
    return games.GameModule("stub", "Stub game", ("Nowhere",), frozenset(),
                            lambda source: (Path(source) / "stub.bin").is_file(),
                            StubProject, StubProject.load, "Select a stub folder",
                            (("Stub project", "*.ffarchitect"),), window)


class StartTests(unittest.TestCase):
    def setUp(self):
        try:
            tk.Tk().destroy()
        except tk.TclError as exc:
            self.skipTest(str(exc))

    def test_menu_titles_come_first_with_every_tk(self):
        """Tk 8.6 gives a menu a tear-off entry unless told not to; the menu bar must have none."""
        window = StubWindow(Path(tempfile.gettempdir()) / "ffarchitect-no-such-workspace.json", stub_module())
        self.addCleanup(window.destroy)
        window.withdraw()
        self.assertEqual(window.menu_labels(), ["File", "Edit", "Stub", "View", "Help"])
        for index in range(window.menu_bar.index("end") + 1):
            self.assertEqual(window.menu_bar.type(index), "cascade")

    def test_a_window_that_cannot_start_does_not_stay(self):
        made = []

        class Broken(StubWindow):
            def build_menus(self):
                made.append(self)
                raise tk.TclError("broken")
        with self.assertRaisesRegex(tk.TclError, "broken"):
            Broken(Path(tempfile.gettempdir()) / "ffarchitect-no-such-workspace.json", stub_module())
        with self.assertRaises(tk.TclError):
            made[0].winfo_exists()


class ShellTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = self.root / "config" / "workspace.json"
        self.source = self.root / "stub-source"
        self.source.mkdir()
        (self.source / "stub.bin").write_bytes(b"")
        self.module = games.register(stub_module())
        self.addCleanup(games._MODULES.pop, "stub")

    def window(self, cls=Shell):
        try:
            window = cls(self.workspace, self.module)
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(window.destroy)
        window.withdraw()
        return window

    def test_plain_shell_opens_a_project_of_a_module_without_a_window(self):
        window = self.module.open_window(self.workspace)
        self.addCleanup(window.destroy)
        window.withdraw()
        self.assertIs(type(window), Shell)
        self.assertEqual(window.menu_labels(), ["File", "Edit", "View", "Help"])
        self.assertEqual(set(window.toolbar_buttons), {"open_folder", "open_project", "save", "undo", "redo"})
        self.assertTrue(window.welcome_frame.winfo_exists())
        with patch("tkinter.filedialog.askdirectory", return_value=str(self.source)) as ask:
            window.open_folder()
        self.assertEqual(ask.call_args.kwargs["title"], "Select a stub folder")
        self.assertEqual(window.project.source, self.source)
        self.assertIsNone(window.welcome_frame)
        self.assertIn("stub-source", window.title())
        window.advanced.set(True)
        window.toggle_advanced()                                # no research tools: no empty menu
        self.assertNotIn("Research", window.menu_labels())
        with patch("tkinter.messagebox.showinfo") as about:
            window.show_about()
        self.assertIn("Stub game", about.call_args.args[1])
        self.assertNotIn("FFOracle", about.call_args.args[1])
        window.remember(("nothing", "x", (), 0, 1))
        with patch.object(window, "error") as error:
            window.undo()                                       # the plain shell knows no edit kinds
        self.assertIn("nothing", str(error.call_args.args[0]))

    def test_module_window_edits_undoes_saves_and_guards_drafts(self):
        window = self.window(StubWindow)
        self.assertEqual(window.menu_labels(), ["File", "Edit", "Stub", "View", "Help"])
        window.set_project(StubProject(self.source))
        window.set_value("a", 1)
        self.assertTrue(window.dirty and window.title().startswith("*"))
        window.undo()
        self.assertEqual((window.project.edits, window.dirty), ({}, False))
        window.redo()
        self.assertEqual(window.project.edits, {"a": 1})
        path = self.root / "p.ffarchitect"
        window.draft = True
        with patch("tkinter.messagebox.showinfo") as told, \
                patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
            window.save_project()
            self.assertIn("the stub draft before saving", told.call_args.args[1])
            self.assertFalse(path.exists())
            window.draft = False
            window.save_project()
        self.assertFalse(window.dirty)
        self.assertIs(games.module_for_project(path), self.module)
        window.set_value("a", 2)
        with patch("tkinter.messagebox.askyesno", return_value=False), \
                patch("tkinter.filedialog.askopenfilename", return_value=str(path)) as ask:
            window.open_project()
            ask.assert_not_called()
        with patch("tkinter.messagebox.askyesno", return_value=True), \
                patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            window.open_project()
        self.assertEqual((window.project.edits, window.dirty), ({"a": 1}, False))

    def test_only_offered_actions_have_shortcuts(self):
        window = self.window()
        self.assertIn("<Control-o>", window.bound_shortcuts)
        self.assertNotIn("<F5>", window.bound_shortcuts)

    def test_workspace_keeps_what_another_game_set(self):
        save_workspace(self.workspace, Workspace(zoom=3, show_grid=True))
        window = self.window()
        window.save_workspace_now()
        stored, warning = load_workspace(self.workspace)
        self.assertIsNone(warning)
        self.assertEqual((stored.zoom, stored.show_grid, stored.game), (3, True, "stub"))

    def test_another_games_folder_hands_over_to_its_window(self):
        window = self.window()
        other = self.root / "ffd-source"
        other.mkdir()
        (other / "boot_data.dat").write_bytes(b"")
        with patch("tkinter.filedialog.askdirectory", return_value=str(other)):
            window.open_folder()
        self.assertEqual(window.next_window, (games.module("ffd"), "source", other))
        self.assertTrue(window._destroying)
        self.assertEqual(load_workspace(self.workspace)[0].game, "")     # the default game

    def test_choose_game_asks_only_with_more_than_one_module(self):
        window = self.window()
        labels = [window.nametowidget(window.menu_bar.entrycget("File", "menu"))]
        file_menu = labels[0]
        entries = [file_menu.entrycget(i, "label") for i in range(file_menu.index("end") + 1)
                   if file_menu.type(i) == "command"]
        self.assertIn("Choose game...", entries)
        with patch("ffarchitect.core.pickers.choose_label",
                   side_effect=lambda _p, _t, choices, _c: next(l for l in choices if "Dimensions" in l)):
            window.choose_game()
        self.assertEqual(window.next_window, (games.module("ffd"), None, None))

    def test_main_opens_windows_one_after_another(self):
        opened = []

        class Fake:
            def __init__(self, game, following):
                self.game, self.next_window = game, following

            def mainloop(self):
                opened.append(self.game.key)

            def after_idle(self, function, *args):
                opened.append((function.__name__, args[1], args[2]))

        save_workspace(self.workspace, Workspace(game="stub"))
        ffd = games.module("ffd")

        def open_window(game, _path=None):
            return Fake(game, (ffd, "project", Path("x")) if game.key == "stub" else None)
        with patch.object(games.GameModule, "open_window", open_window):
            gui.main(self.workspace)
        self.assertEqual(opened, ["stub", ("open_path", "project", Path("x")), "ffd"])


class ProjectKeyTests(unittest.TestCase):
    def check(self, data):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "p.ffarchitect"
            path.write_text(json.dumps(data), encoding="utf-8")
            return games.module_for_project(path)

    def test_files_without_a_game_belong_to_the_default_module(self):
        self.assertIs(self.check({"format": "ffarchitect", "version": 3}), games.module("ffd"))
        self.assertIs(self.check({"format": "ffarchitect", "game": "ffd"}), games.module("ffd"))

    def test_unknown_game_and_other_files_are_refused(self):
        for data in ({"format": "ffarchitect", "game": "ffx"}, {"format": "ffarchitect", "game": 3}, {}, []):
            with self.assertRaises(ValueError):
                self.check(data)


class BoundaryTests(unittest.TestCase):
    def test_shell_starts_without_loading_ffd_or_fforacle(self):
        """In a fresh interpreter: the shell and the start module pull in no game code."""
        code = ("import sys; import ffarchitect.gui, ffarchitect.shell; from ffarchitect import games; games.modules(); "
                "print([m for m in sys.modules if m == 'ffd' or m.startswith('ffd.') "
                "or m.startswith('ffarchitect.games.ffd.')])")
        done = subprocess.run([sys.executable, "-c", code], cwd=PACKAGE.parent, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "[]"), done.stderr)

    def test_shell_and_starter_name_no_game_internals(self):
        text = (PACKAGE / "shell.py").read_text(encoding="utf-8")
        self.assertNotIn("games.ffd", text)
        self.assertNotIn("from ffd", text)
        self.assertLess(len((PACKAGE / "gui.py").read_text(encoding="utf-8").splitlines()), 80)


if __name__ == "__main__":
    unittest.main()
