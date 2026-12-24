"""Test play: the copy of a save, the kept test folder, the window. Synthetic saves and a stand-in game."""
import json
import shutil
import struct
import subprocess
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd import test_play as T
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
from ffarchitect.games.ffd.project import Project

try:
    from ffd.formats import ffseraph_save as F
except ImportError:
    F = None
FINGERPRINT, CONTENT = 0x1122334455667788, 0x99AABBCCDDEEFF00


def synthetic_save(story=0, **extra) -> bytes:
    image = bytearray(F.MEMBER_SIZE)
    image[:5] = b"Alpha"
    return F.encode({
        "format": 1, "extensions": [{"id": "GDID", "flags": 0, "hex": struct.pack("<IQ", 2, 5).hex()}],
        "meta": {"kind": "quick", "engine": "0.3.5", "game_data": 1, "artwork": 2, "saved_at": 3, "frames": 30 * 3660,
                 "map": 7, "layer": 0, "x": 1, "y": 0, "direction": 2, "facing": 2, "debug_profile": 0,
                 "leader": "Alpha", "map_name_id": 4},
        "bank": {"base_page": 0, "page": 3, "story": story, "language": 1, "message_bank": story,
                 "flags1": [[3] * 16 for _ in range(6)], "flags2": [0] * 3, "flags3": [[0] * 16 for _ in range(6)],
                 "flags4": [0] * 6, "flags5": 0, "vars1": [[0] * 80 for _ in range(6)], "vars3": [0] * 24,
                 "vars4": [[0] * 8 for _ in range(6)]},
        "bags": {"active": 0, "counts": [[0] * 640 for _ in range(3)], "slots": [[-1] * 640 for _ in range(3)]},
        "gil": {"side": 0, "wallets": [300, 0]},
        "party": {"active": 0, "groups": [[0] + [-1] * 7, [-1] * 8, [-1] * 8]},
        "members": [{"id": 0, "image": image.hex()}], "names": ["Alpha"],
        "pers": {"learned_jobs": 1, "config": dict.fromkeys(F.CONFIG_NAMES, 0), "shared_abilities": ["00" * 16] * 2,
                 "shared_magic": ["00" * 32] * 2, "bag_side": 0, "recollect": [0] * 5,
                 "rates": {"experience": 100, "gil": 100, "ap": 100}},
        "world": {"dungeon": None, "dungeon_raw": [0] * 4, "mini_map": [0, 0, 0]},
        "random": {"index": 624, "state": "01" * 2496, "draws": 7, "battle_draws": 3},
        "profiles": {"legacy_frequency_waits": 0, "legacy_relative_waits": 0, "legacy_teleport": 0, "_reserved": 0},
        **extra})


def actors():
    record = bytearray(349)
    return {"look_actor_slot": 0, "control_member": 0, "actors": [bytes(record).hex()]}


def with_chunk(raw, name, data):
    body = raw[32:] + name + struct.pack("<II", 1, len(data)) + data
    head = raw[:12] + struct.pack("<IQ", int.from_bytes(raw[12:16], "little") + 1, len(body))
    return head + struct.pack("<Q", F.fnv64(head, body)) + body


class FakeGame:
    """Stands in for the game program: compares identities as FFSeraph does."""

    def __init__(self, version=b"0.3.5\n"):
        self.version, self.calls = version, []

    def __call__(self, args, timeout):
        self.calls.append([str(arg) for arg in args])
        out = self.version
        if args[1] == "--check-native-save-data":
            save = F.decode(T.without_chunk(Path(args[3]).read_bytes(), "ASST"))
            out = json.dumps({"fingerprint": f"{FINGERPRINT:016x}", "content": f"{CONTENT:016x}",
                              "matches": save["meta"]["game_data"] == FINGERPRINT}).encode()
        return subprocess.CompletedProcess(args, 0, out, b"")


@unittest.skipIf(F is None, "FFOracle without the FFSeraph save reader")
class SaveCopyTests(unittest.TestCase):
    def test_only_the_game_data_identity_changes_at_the_saved_place(self):
        raw = synthetic_save()
        before, after = F.decode(raw), F.decode(T.test_copy(raw, FINGERPRINT, CONTENT))
        self.assertEqual(after["meta"].pop("game_data"), FINGERPRINT)
        self.assertEqual(after["extensions"][0]["hex"], struct.pack("<IQ", 2, CONTENT).hex())
        before["meta"].pop("game_data")
        before["extensions"] = after["extensions"]
        self.assertEqual(before, after)

    def test_start_here_moves_the_party_and_drops_what_belonged_to_the_old_place(self):
        raw = synthetic_save(field_resume=actors())
        after = F.decode(T.test_copy(raw, FINGERPRINT, place=T.Place("0:0:9", 4, 5, 1, 3)))
        self.assertEqual([after["meta"][name] for name in F.POSITION_FIELDS], [9, 1, 4, 5, 3, 3])
        self.assertEqual((after["meta"]["kind"], after["bank"]["page"]), ("normal", 3))
        self.assertNotIn("field_resume", after)
        self.assertNotIn("map_name_id", after["meta"])
        self.assertEqual(after["bank"], F.decode(raw)["bank"])

    def test_actors_stay_only_while_the_events_are_the_same(self):
        raw = synthetic_save(field_resume=actors())
        self.assertIn("field_resume", F.decode(T.test_copy(raw, FINGERPRINT)))
        self.assertNotIn("field_resume", F.decode(T.test_copy(raw, FINGERPRINT, keep_actors=False)))

    def test_another_chapter_follows_the_games_own_story_change(self):
        after = F.decode(T.test_copy(synthetic_save(story=4), FINGERPRINT, place=T.Place("2:0:9", 0, 0),
                                     page=lambda story: {2: 5}[story]))["bank"]
        self.assertEqual([after[name] for name in ("story", "message_bank", "base_page", "page")], [2, 2, 5, 5])
        self.assertEqual([page[:2] for page in after["flags1"]], [[2, 3]] * 6)

    def test_sessions_and_damaged_files_are_refused_and_assist_marks_read(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            T.decode_save(synthetic_save()[:-1] + b"\x07")
        with self.assertRaisesRegex(ValueError, "not an FFSeraph save"):
            T.decode_save(bytes(64))
        with patch.object(F, "decode", return_value={"session": {}}), self.assertRaisesRegex(ValueError, "suspended"):
            T.decode_save(synthetic_save())
        raw = synthetic_save()
        marked = with_chunk(raw, b"ASST", struct.pack("<IBBH", 1, 2, 0, 0))
        self.assertEqual(T.without_chunk(marked, "ASST"), raw)
        self.assertEqual(T.decode_save(marked)["meta"]["leader"], "Alpha")

    def test_description(self):
        text = T.describe(T.decode_save(synthetic_save()), lambda story, map_id: "Lux", lambda story: "Prologue")
        self.assertEqual(text, "Alpha \u00b7 Prologue \u00b7 Lux [7] at 1,0 \u00b7 1:01 played")


@unittest.skipIf(F is None, "FFOracle without the FFSeraph save reader")
class RunFolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "player" / "saves").mkdir(parents=True)
        self.save = self.root / "player" / "saves" / "save-1.ffsave"
        self.save.write_bytes(synthetic_save())
        self.run = self.root / "run"
        self.run.mkdir()

    def test_the_run_has_its_own_saves_and_the_players_settings_in_a_window(self):
        home = self.root / "player"
        (home / "controls.cfg").write_text("keys")
        (home / "preview-display.cfg").write_text("FFSERAPH_DISPLAY 2\nfullscreen 1\nfit pixel\n")
        with patch.object(T, "_run", FakeGame()):
            args = T.start(Path("game"), self.root, self.save, self.run, developer=True)
        self.assertEqual(args, ["game", str(self.root), "--save-dir", str(self.run / "saves"),
                                "--load-save", str(self.run / "test.ffsave"), "--developer"])
        self.assertEqual((self.run / "controls.cfg").read_text(), "keys")
        self.assertEqual((self.run / "preview-display.cfg").read_text(),
                         "FFSERAPH_DISPLAY 2\nfullscreen 0\nfit pixel\n")
        self.assertEqual(self.save.read_bytes(), synthetic_save())
        self.assertEqual(F.decode((self.run / "test.ffsave").read_bytes())["meta"]["game_data"], FINGERPRINT)

    def test_programs_that_are_not_the_game(self):
        for answer in (b"", b"0.1.257\n", b"hello\n"):
            with patch.object(T, "_run", FakeGame(answer)), self.assertRaisesRegex(ValueError, "FFSeraph 0.3"):
                T.game_version(Path("game"))
        with patch.object(T, "_run", side_effect=OSError("no")), self.assertRaisesRegex(ValueError, "not a game"):
            T.game_version(Path("game"))
        with patch.object(T, "_run", FakeGame(b"0.4.0-beta\n")):
            self.assertEqual(T.game_version(Path("game")), "0.4.0-beta")
        broken = subprocess.CompletedProcess([], 1, b"", b"Save file is damaged\n")
        with patch.object(T, "_run", return_value=broken), self.assertRaisesRegex(ValueError, "damaged"):
            T.check_save_data(Path("game"), self.root, self.save)


@unittest.skipIf(F is None, "FFOracle without the FFSeraph save reader")
class WindowTests(unittest.TestCase):
    KEY = "0:0:7"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        fixture(self.source)
        Image.new("RGBA", (256, 256), "red").save(self.source / "mc1_0.png")
        self.save = self.root / "save-1.ffsave"
        self.save.write_bytes(synthetic_save())
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.game = FakeGame()
        for target, value in ((T, "_run"), (T, "default_game")):
            patcher = patch.object(target, value, self.game if value == "_run" else lambda: None)
            patcher.start()
            self.addCleanup(patcher.stop)
        from ffarchitect.gui import App
        try:
            self.app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(Project(self.source))
        self.app.maps.selection_set(0)
        self.app.select_map()
        self.app.test_play_paths = {"game": str(self.root / "game"), "save": str(self.save)}

    def launch(self, window):
        with patch.object(self.app, "start_playtest") as started:
            window.start()
            for _ in range(3000):
                if window.after_id is None:
                    break
                self.app.update()
                self.app.after(2)
            self.assertIsNone(window.after_id, "the preparation did not finish")
        if started.called:
            folder = started.call_args.args[2]
            self.addCleanup(shutil.rmtree, folder, True)
            return started.call_args.args[0]
        return None

    def test_unchanged_projects_play_the_source_and_edits_play_a_kept_copy(self):
        window = self.app.open_test_play()
        self.assertIn("Alpha", window.save_note.get())
        self.assertEqual(window.where.get(), "save")
        self.assertEqual(self.launch(window)[1], str(self.app.project.source))
        self.assertIsNone(self.app.test_build)
        original = (self.source / "mpk0_0.dat").read_bytes()
        self.app.project.move_event(self.KEY, 0, 1, 1)
        assets = Path(self.launch(window)[1])
        self.assertNotEqual(assets, self.source)
        first = (assets / "mpk0_0.dat").read_bytes()
        self.assertNotEqual(first, original)
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), original)
        with patch.object(Project, "build_for_test") as again:
            self.assertEqual(self.launch(window)[1], str(assets))         # same edits, same folder
            again.assert_not_called()
        self.app.project.edits.clear()
        self.app.project.set_trigger(self.KEY, 0, 2)
        self.assertEqual(self.launch(window)[1], str(assets))
        now = (assets / "mpk0_0.dat").read_bytes()                        # the earlier move is gone
        self.assertEqual(sum(old != new for old, new in zip(original, now)), 1)
        self.app.set_project(self.app.project)
        self.assertFalse(assets.exists())

    def test_pointed_tile_and_checks(self):
        self.app.playtest_cell = self.KEY, (1, 1)
        window = self.app.open_test_play()
        self.assertEqual((window.where.get(), window.x.get(), window.y.get()), ("here", "1", "1"))
        self.assertEqual(window.place(), T.Place(self.KEY, 1, 1, 0, 1))
        window.x.set("200")
        self.assertIsNone(self.launch(window))
        self.assertIn("outside", window.note.get())
        self.app.playtest_cell = self.KEY, (0, 1)
        self.assertIs(self.app.open_test_play(), window)
        args = self.launch(window)
        self.assertEqual([F.decode(Path(args[5]).read_bytes())["meta"][name] for name in ("map", "x", "y")], [7, 0, 1])
        with patch.object(self.app, "unapplied_draft", return_value="Apply or discard command edits before building."):
            self.assertIsNone(self.launch(window))
        self.assertIn("command edits", window.note.get())

    def test_failures_are_shown_and_leave_no_folder(self):
        window = self.app.open_test_play()
        self.game.version = b"something else"
        self.assertIsNone(self.launch(window))
        self.assertIn("not a game program", window.note.get())
        self.assertEqual(str(window.start_button["state"]), "normal")
        self.game.version = b"0.3.5"
        self.app.project.move_event(self.KEY, 0, 1, 1)
        with patch.object(Project, "_write_edits", side_effect=OSError("disk full")):
            self.assertIsNone(self.launch(window))
        self.assertIn("disk full", window.note.get())
        self.assertIsNone(self.app.test_build)

    def test_paths_are_remembered(self):
        window = self.app.open_test_play()
        window.remember()
        settings = self.app.workspace_settings()
        self.assertEqual(settings.modules, {"ffd": self.app.test_play_paths})


if __name__ == "__main__":
    unittest.main()
