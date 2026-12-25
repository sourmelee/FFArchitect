"""The game file for other players, and adding it to FFSeraph's library."""
import json
import struct
import subprocess
import tempfile
import tkinter as tk
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from test_new_game import KEY, Base
from test_test_play import F, synthetic_save, with_chunk
from ffarchitect.games.ffd import ffseraph_library as L, game_file as G, new_game as N, test_play as T
from ffarchitect.games.ffd.project import Project

DETAILS = G.Details("my-game-0001", "My Game", "Someone", "1.0", "About it.", 1)


class PieceTests(unittest.TestCase):
    def test_only_what_is_nowhere_in_the_players_files_is_carried(self):
        old = bytes(range(256)) * 2
        other = b"The quick brown fox jumps over the lazy dog"
        new = old[:100] + b"MY OWN BYTES" + old[130:300] + other[4:30] + b"!" + old[300:]
        fresh = [part for part in G.pieces(new, old) if type(part) is bytes]
        files = {"a.dat": old, "b.dat": other}
        stored, sources, count = G.changes(new, "a.dat", files, G.elsewhere(fresh, files.items()))
        self.assertEqual((sources, count), (["a.dat", "b.dat"], len(b"MY OWN BYTES!")))
        self.assertEqual(G.rebuild(stored, [files[name] for name in sources]), new)
        self.assertNotIn(b"quick", stored)

    def test_a_changed_value_costs_only_itself(self):
        old = bytes(5000)
        new = old[:2500] + b"\7\7" + old[2502:]
        self.assertEqual(G.pieces(new, old), [(0, 2500), b"\7\7", (2502, 2498)])
        self.assertEqual(G.pieces(b"", old), [])
        self.assertEqual(G.pieces(b"short", b"tiny"), [b"short"])

    def test_rows_of_the_same_tile_are_not_looked_for(self):
        self.assertEqual(G.elsewhere([bytes(40)], [("a.dat", bytes(80))]), {})


class DetailTests(unittest.TestCase):
    def test_names_make_folder_names_that_differ(self):
        self.assertRegex(G.new_id("The Lamp of Hollowmere!"), r"^the-lamp-of-hollowmere-[0-9a-f]{8}$")
        self.assertRegex(G.new_id("Ο Λύχνος"), r"^game-[0-9a-f]{8}$")
        self.assertRegex(G.new_id("a" * 300), rf"^{'a' * 40}-[0-9a-f]{{8}}$")
        self.assertNotEqual(G.new_id("Same"), G.new_id("Same"))
        self.assertEqual(G.file_name(replace(DETAILS, title='Who? "Me": 1/2.')), "Who Me 1 2.ffgame")

    def test_what_a_card_cannot_hold_is_refused(self):
        for wrong, words in ((dict(title=" "), "Give the game a name"), (dict(title="two\nlines"), "one line"),
                             (dict(author="é" * 101), "too long"), (dict(description="x" * 4001), "4000"),
                             (dict(picture=b"GIF"), "PNG"), (dict(id="../x"), "damaged"), (dict(saves=0), "damaged")):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, words):
                replace(DETAILS, **wrong).checked()

    def test_edition(self):
        self.assertEqual((G.edition("android-1.2.0-core"), G.edition("synthetic-test"), G.edition(None)), ("1.2.0", "", ""))


class GameFileTests(Base):
    def setUp(self):
        super().setUp()
        N.set_new_game(self.project, self.setup_values)
        self.path = self.root / "My Game.ffgame"

    def picture(self):
        path = self.root / "title.png"
        Image.new("RGB", (32, 16), "navy").save(path)
        return path.read_bytes()

    def test_the_file_rebuilds_what_a_build_makes(self):
        made = G.make(self.project, replace(DETAILS, picture=self.picture()), self.path)
        self.project.build(self.root / "build")
        with zipfile.ZipFile(self.path) as archive:
            info = json.loads(archive.read("game.json"))
            self.assertEqual(archive.read("own/title.png"), self.picture())
            self.assertEqual(sorted(info["changes"]), list(made.files))
            for name, facts in info["changes"].items():
                data = G.rebuild(archive.read(f"changes/{name}"), [(self.source / one).read_bytes() for one in facts["from"]])
                self.assertEqual(data, (self.root / "build" / name).read_bytes())
                self.assertEqual(G.facts(data), {key: facts[key] for key in ("size", "sha256")})
                self.assertLessEqual({name, *facts["from"]}, set(info["base"]["files"]))
        self.assertEqual([info[key] for key in ("format", "id", "title", "author", "version", "description", "saves", "content",
                                               "ruleset", "needs", "title_picture")],
                         ["ffgame/1", "my-game-0001", "My Game", "Someone", "1.0", "About it.", 1, "ffd-files", "ffd", [],
                          "own/title.png"])
        self.assertEqual((info["base"]["game"], info["base"]["files"]["msg0.msd"]),
                         ("ffd", G.facts((self.source / "msg0.msd").read_bytes())))
        self.assertNotIn(str(self.root), json.dumps(info))
        first = self.path.read_bytes()
        G.make(self.project, replace(DETAILS, picture=self.picture()), self.path)
        self.assertEqual(self.path.read_bytes(), first)         # the same work gives the same file

    def test_nothing_to_give_and_no_place_for_it(self):
        with self.assertRaisesRegex(ValueError, "no changes yet"):
            G.make(Project(self.source), DETAILS, self.path)
        for path in (self.source / "x.ffgame", self.root / "nowhere" / "x.ffgame"):
            with self.assertRaises(ValueError):
                G.make(self.project, DETAILS, path)
        self.assertEqual(list(self.root.glob("*.ffgame")) + list(self.root.glob(".ffarchitect-*")), [])

    def test_the_project_keeps_the_details(self):
        details = replace(DETAILS, saves=3, picture=self.picture())
        self.project.save(self.root / "before.ffarchitect")
        self.assertNotIn("game_details", json.loads((self.root / "before.ffarchitect").read_text()))
        self.project.game_details = details.stored()
        path = self.root / "after.ffarchitect"
        self.project.save(path)
        self.assertEqual(json.loads(path.read_text())["version"], 19)
        self.assertEqual(G.read_details(Project.load(path).game_details), details)
        self.assertIsNone(G.read_details(Project.load(self.root / "before.ffarchitect").game_details))
        data = json.loads(path.read_text())
        for wrong in ({**data, "version": 18}, {**data, "game_details": {**data["game_details"], "id": "../../x"}},
                      {**data, "game_details": {"colour": "red"}}, {**data, "game_details": {**data["game_details"], "picture": "?"}}):
            path.write_text(json.dumps(wrong))
            with self.assertRaisesRegex(ValueError, "damaged"):
                Project.load(path)

    def test_a_test_from_new_game_has_the_games_name(self):
        G.write_card(replace(DETAILS, picture=self.picture()).stored(), self.root)
        text = (self.root / G.CARD).read_text(encoding="utf-8")
        self.assertEqual(text.splitlines()[:4], ["FFSeraph game card 1", "id=my-game-0001", "saves=1", "title=My Game"])
        self.assertIn("title-picture=title.png\n", text)
        self.assertTrue((self.root / "title.png").is_file())
        G.write_card({}, self.root)
        self.assertFalse((self.root / G.CARD).exists() or (self.root / "title.png").exists())


@unittest.skipIf(F is None, "FFOracle without the FFSeraph save reader")
class SaveTests(unittest.TestCase):
    def test_saves_of_a_library_game_can_start_a_test(self):
        raw = synthetic_save()
        named = with_chunk(raw, b"GAME", struct.pack("<I", 1) + bytes(12))
        self.assertEqual(T.decode_save(named), T.decode_save(raw))

    def test_a_test_from_a_save_is_the_makers_game_where_ffseraph_knows_such_saves(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        copy, raw = folder / "test.ffsave", synthetic_save()
        for knows in (True, False):
            def answer(_game, _assets, path):
                if b"GAME" in path.read_bytes() and not knows:
                    raise ValueError("This save needs a newer FFSeraph")
                return {"matches": True}
            copy.write_bytes(raw)
            with self.subTest(knows=knows), patch.object(T, "check_save_data", side_effect=answer):
                self.assertEqual(T.name_the_game(folder, folder / "assets", copy, DETAILS.stored()), knows)
                self.assertEqual((folder / G.CARD).is_file(), knows)
                self.assertEqual(copy.read_bytes() == raw, not knows)
                self.assertEqual(T.decode_save(copy.read_bytes()), T.decode_save(raw))
        self.assertFalse(T.name_the_game(folder, folder / "assets", copy, {}))
        if "GAME" in F.ADDITIONAL_CHUNKS:               # FFOracle since 2026-12-25
            self.assertEqual(F.decode(T.with_game(raw, DETAILS))["game"], {
                "id": "my-game-0001", "saves": 1, "ruleset": "ffd", "title": "My Game", "version": "1.0"})

    def test_library_games_share_the_settings_beside_the_library(self):
        home = Path("player")
        self.assertIn(home, T.settings_homes(home / "library" / "my-game-0001" / "saves" / "save-1.ffsave"))
        self.assertEqual(T.settings_homes(home / "saves" / "save-1.ffsave"), [home, home / "saves"])


class LauncherTests(Base):
    def answer(self, usage=b"FFSeraphGame [GAME_DATA] [--settings-dir DIR]"):
        return patch.object(L, "_run", return_value=subprocess.CompletedProcess([], 0, usage, b""))

    def test_the_launcher_beside_the_game_or_of_its_checkout(self):
        game = self.root / "port" / "FFSeraphGame.exe"
        game.parent.mkdir()
        game.touch()
        with self.answer(b"old"), self.assertRaisesRegex(ValueError, "no game library yet"):
            L.launcher(game)
        with self.answer(), self.assertRaisesRegex(ValueError, "was not found"):
            L.launcher(game)
        script = self.root / "launcher" / "ffseraph_launcher.py"
        script.parent.mkdir()
        script.touch()
        with self.answer(), self.assertRaisesRegex(ValueError, "no game library yet"):
            L.launcher(game)
        (script.parent / "game_library.py").touch()
        with self.answer():
            self.assertEqual(L.launcher(game)[1:], [str(script.resolve()), "--game", str(game)])
            (game.parent / "FFSeraphLauncher.exe").touch()
            self.assertEqual(L.launcher(game), [str(game.parent / "FFSeraphLauncher.exe")])

    def test_the_launchers_answer(self):
        def run(answer, code=0):
            def program(args, **_options):
                if answer is not None:
                    Path(args[args.index("--result") + 1]).write_text(json.dumps(answer), encoding="utf-8")
                self.args = args
                return subprocess.CompletedProcess(args, code)
            return patch.object(L.subprocess, "run", program)
        with run({"title": "My Game"}):
            self.assertEqual(L.add(["launcher"], Path("game.ffgame")), {"title": "My Game"})
        self.assertEqual((self.args[0], self.args[-2:]), ("launcher", ["add", "game.ffgame"]))
        with run({"error": "Import your files first."}, 1), self.assertRaisesRegex(ValueError, "Import your files first"):
            L.add(["launcher"], Path("game.ffgame"))
        with run(None, 2), self.assertRaisesRegex(ValueError, "did not add the game"):
            L.add(["launcher"], Path("game.ffgame"))


class WindowTests(Base):
    def setUp(self):
        super().setUp()
        from ffarchitect.gui import App
        N.set_new_game(self.project, self.setup_values)
        try:
            self.app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(self.project)
        self.shown = {}
        for name, answer in (("showinfo", None), ("showerror", None), ("askyesno", False)):
            patcher = patch(f"tkinter.messagebox.{name}", return_value=answer)
            self.shown[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def window(self, details=None):
        from ffarchitect.games.ffd.game_file_window import GameFileWindow
        window = GameFileWindow(self.app, self.app, details)
        self.addCleanup(lambda: window.winfo_exists() and window.destroy())
        return window

    def test_the_first_file_and_its_updates(self):
        window = self.window()
        with self.assertRaisesRegex(ValueError, "Give the game a name"):
            window.values()
        window.fields["title"].set("  Next Game ")
        window.description.insert("1.0", "Two\nlines\n")
        details, where = window.values()
        self.assertRegex(details.id, r"^next-game-")
        self.assertEqual((details.title, details.description, details.saves, where), ("Next Game", "Two\nlines", 1, "file"))
        update = self.window(details)
        self.assertEqual(update.values()[0], details)
        update.old_saves.set(True)
        self.assertEqual(update.values()[0], replace(details, saves=2))
        update.separate.set(True)
        other = update.values()[0]
        self.assertEqual((other.saves, other.id == details.id, other.title), (1, False, "Next Game"))
        update.accept_and_add()
        self.assertEqual((update.result[1], update.winfo_exists()), ("add", 0))

    def test_a_picture_that_is_none(self):
        window, path = self.window(), self.root / "not.png"
        path.write_bytes(b"text")
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            window.choose_picture()
        self.assertIn("PNG", window.problem.get())
        Image.new("RGB", (32, 16)).save(path)
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            window.choose_picture()
        self.assertEqual((window.problem.get(), window.picture_note.get(), window.picture), ("", "PNG, 32 × 16", path.read_bytes()))

    def test_making_a_file_marks_the_project(self):
        self.app.mark_saved()
        path = self.root / "game.ffgame"
        made = self.app.make_game_file((DETAILS, "file"), path)
        self.assertEqual((made.path, path.is_file(), self.app.dirty), (path.resolve(), True, True))
        self.assertEqual(G.read_details(self.project.game_details), DETAILS)
        self.assertIn("bytes of your own", self.shown["showinfo"].call_args.args[1])
        self.assertIsNone(self.app.make_game_file((DETAILS, "file"), self.source / "x.ffgame"))
        self.assertIn("outside", self.shown["showerror"].call_args.args[1])

    def test_adding_to_ffseraph(self):
        seen = []

        def add(command, file):
            with zipfile.ZipFile(file) as archive:
                seen.append((command, json.loads(archive.read("game.json"))["title"]))
            return {"title": "My Game", "version": "1.0", "folder": "library/my-game-0001"}

        with patch.object(T, "default_game", return_value=None):
            self.assertIsNone(self.app.add_to_ffseraph(DETAILS))
        self.assertIn("Test play first", self.shown["showerror"].call_args.args[1])
        self.app.test_play_paths["game"] = "game"
        with patch.object(L, "launcher", return_value=["launcher"]), patch.object(L, "add", add):
            self.assertEqual(self.app.make_game_file((DETAILS, "add"))["title"], "My Game")
            self.assertTrue(self.app.add_to_ffseraph())         # the details are known now
        self.assertEqual(seen, [(["launcher"], "My Game")] * 2)
        self.assertIn("My Game 1.0 is in FFSeraph's library", self.shown["askyesno"].call_args.args[1])
        with patch.object(L, "launcher", return_value=["launcher"]), patch.object(L, "add", side_effect=ValueError("closed")):
            self.assertIsNone(self.app.add_to_ffseraph())


del Base                                # its tests run in test_new_game
if __name__ == "__main__":
    unittest.main()
