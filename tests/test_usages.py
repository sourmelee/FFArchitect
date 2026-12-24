"""Find usages, names in the listing, the sound test and Search everything."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture, message_fixture
from ffarchitect.core.sound_player import SoundPlayer, ogg_bytes
from ffarchitect.games.ffd import usages as U
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
from ffarchitect.games.ffd.command_list import command_text, operand_summary, structure
from ffarchitect.games.ffd.event_window import condition_lines
from ffarchitect.games.ffd.project import Project

H = bytes.fromhex
SWITCH_ON, SONG, MESSAGE = H("04 00 00 01 00 05 00 01"), H("35 00 00 03"), H("00 00 02 00 00 00 72 00")
BULK_CHEST = H("6b 02 03 00 08 00 00 00 0b 00 09 00 00 00 02 00 0c 00 00 00 07")
CHEST, WARP_CALL, END = H("66 00 00 01 03 00 00"), H("66 00 00 01 04 00 00"), b"\x57"
IF_VARIABLE = H("3d 00 00 03 00 00 00 01 00 00 00 04 06 09 00 00 00 00 00 00 00 03 00 02 00 02")


class TargetTests(unittest.TestCase):
    def check(self, packet, *expected):
        self.assertEqual(set(U.packet_targets(packet)), set(expected))

    def test_switches_variables_and_conditions(self):
        self.check(SWITCH_ON, (("switch", 1, 5), "turns on"))
        self.check(H("04 02 00 03 00 10 00 00"), (("variable", 2, 16), "reads"))      # the number is in a variable
        self.check(IF_VARIABLE, (("variable", 1, 4), "tests"))
        self.check(H("03 03 00 00 02 00 01 00 00 00 00 00 03 00 00 00 05"),
                   (("variable", 2, 1), "sets"), (("variable", 3, 5), "reads"))
        self.check(H("67 00 00 07 0f"), (("variable", 0, 7), "sets"))
        self.check(BULK_CHEST, *((("variable", 2, n), "sets") for n in (8, 9, 12)))

    def test_records_sounds_actors_and_messages(self):
        self.check(SONG, (("song", 3), "plays"))
        self.check(H("08 01 00 04 00 01"), (("variable", 2, 4), "reads"))
        self.check(H("08 00 00 04 00 01"), (("items", 4), "gives or takes"))
        self.check(H("21 05 01"), (("actor", 5), "moves or changes"))
        self.check(H("21 7d 01"))                                                    # the player is no map event
        self.check(CHEST, (("call", 259), "calls"))
        self.check(MESSAGE, (("story", 2), "shows"))
        self.check(H("00 00 02 00 00 00 62 00"))                                     # a text of the program
        self.check(H("5a 00 0f 00 05 01 0d 00 22"), (("actor", 5), "moves or changes"), (("sprite", 269), "changes to"))
        self.check(b"\x99\x01")
        self.check(b"")

    def test_constants_before_a_call(self):
        known = U.work_constants([BULK_CHEST, CHEST, WARP_CALL])
        self.assertEqual(known, [None, {8: 11, 9: 2, 12: 7}, {}])          # a call uses them up
        targets = [target for target, _role in U.call_targets(259, known[1])]
        self.assertEqual(targets, [("switch", 3, 7), ("items", 11)])
        self.assertEqual(U.call_targets(260, {0: 200})[0][0], ("place", 200))
        self.assertEqual(U.call_targets(259, {8: 11}), [])
        unknown = H("03 0a 03 00 02 00 00 00 00 00 00 00 00 00 00 00 00")
        self.assertEqual(U.work_constants([BULK_CHEST, unknown, CHEST])[2], {})

    def test_header(self):
        header = bytearray(63)
        header[0x2b:0x2d] = H("00 86")
        header[9:14] = bytes([1, 1, 0, 82, 0])
        header[28:31] = bytes([1, 0, 5])
        self.assertEqual(U.header_targets(bytes(header)), [
            (("sprite", 134), "looks like"), (("switch", 1, 82), "appears if off"), (("items", 5), "appears if held")])


class WordsTests(unittest.TestCase):
    NAMES = {("switch", 1, 5): "Bridge open", ("items", 11): "Potion", ("song", 3): "Dancer fever",
             ("place", 200): "Falgabard", ("common", 259): "treasure"}

    def text(self, packet, **options):
        return command_text(packet, 9, lambda target: self.NAMES.get(target, ""), **options)

    def test_commands_in_words(self):
        self.assertEqual(self.text(SWITCH_ON), "Turn on switch 1:5 (Bridge open)")
        self.assertEqual(self.text(SONG), "Play song 3 (Dancer fever)")
        self.assertEqual(self.text(H("08 00 00 0b ff ff")), "Items: Potion -1")
        self.assertEqual(self.text(IF_VARIABLE), "If variable 1:4 > 3")
        self.assertEqual(self.text(H("03 05 00 00 02 00 00 00 01 00 00 00 01 00 00 00 01")),
                         "Set variable 2:0 += the player's x")
        self.assertEqual(self.text(CHEST), "Call event 259 (treasure)")
        self.assertEqual(self.text(CHEST, known={8: 11, 9: 2, 12: 7}), "Treasure: Potion x2 (switch 3:7)")
        self.assertEqual(self.text(WARP_CALL, known={0: 200, 2: 4, 3: 5}), "Go to Falgabard at 4,5")

    def test_shops_and_records_by_name(self):
        shop = H("4f 00 00 00 00 00 1c 00 00 06") + b"".join(n.to_bytes(2, "big") for n in (11, 12, 13, 14, 15, 16))
        shop = shop.ljust(138, b"\0")
        self.assertEqual(self.text(shop), "Open shop: Potion, item 12, item 13, item 14 and 2 more")
        self.assertEqual(operand_summary(H("09 00 03 01 00 00 00 0b"), names=lambda target: self.NAMES.get(target, "")),
                         "Force if normal equip fails No, Equipment slot Body, Item ID (0 = remove) Potion")

    def test_listing_follows_the_constants(self):
        rows = structure([BULK_CHEST, CHEST, END], lambda target: self.NAMES.get(target, ""))
        self.assertEqual(rows[1].text, "Treasure: Potion x2 (switch 3:7)")

    def test_conditions_with_names(self):
        appearance = bytearray(31)
        appearance[0:5] = bytes([1, 1, 0, 5, 1])
        appearance[19:22] = bytes([1, 0, 11])
        self.assertEqual(condition_lines(bytes(appearance), lambda target: self.NAMES.get(target, "")),
                         ["Switch 1:5 (Bridge open) is On", "Potion in the bag"])


class SoundPlayerTests(unittest.TestCase):
    def test_wrapper_is_removed_and_other_files_refused(self):
        self.assertEqual(ogg_bytes(b"mtxs" + bytes(12) + b"OggSdata"), b"OggSdata")
        self.assertEqual(ogg_bytes(b"OggSdata"), b"OggSdata")
        with self.assertRaises(ValueError):
            ogg_bytes(b"RIFF1234")
        with self.assertRaisesRegex(ValueError, "empty"):
            ogg_bytes(b"")

    def test_player_starts_one_sound_and_never_writes_the_source(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "snd0_1.dat"
            path.write_bytes(b"mtxs" + bytes(12) + b"OggSdata")
            with patch("ffarchitect.core.sound_player.shutil.which", side_effect=lambda name: name if name == "mpv" else None):
                player = SoundPlayer()
            self.assertEqual((player.name, player.can_stop), ("mpv", True))
            with patch("ffarchitect.core.sound_player.subprocess.Popen") as start:
                start.return_value.poll.return_value = None
                player.play(path, loop=True)
                command = start.call_args.args[0]
                self.assertIn("--loop-file=inf", command)
                self.assertNotEqual(Path(command[-1]).parent, path.parent)
                self.assertEqual(Path(command[-1]).read_bytes(), b"OggSdata")
                self.assertTrue(player.playing)
                player.close()
                start.return_value.terminate.assert_called_once()
            self.assertFalse(Path(command[-1]).exists())
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["snd0_1.dat"])

    def test_default_player_is_the_fallback(self):
        with patch("ffarchitect.core.sound_player.shutil.which", return_value=None):
            player = SoundPlayer()
        with tempfile.TemporaryDirectory() as temp, patch("ffarchitect.core.sound_player.open_default") as opened:
            path = Path(temp) / "snd0_1.ogg"
            path.write_bytes(b"OggSdata")
            player.play(path)
            opened.assert_called_once_with(path)
            self.assertFalse(player.playing)


class ToolTests(unittest.TestCase):
    PACKETS = [SWITCH_ON, SONG, MESSAGE, BULK_CHEST, CHEST, H("21 09 01"), END]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        source = root / "source"
        fixture(source, packets=self.PACKETS)
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        (source / "msg0.msd").write_bytes(message_fixture())
        (source / "snd0_3.ogg").write_bytes(b"OggSdata")
        (source / "sndc0_3.ogg").write_bytes(b"OggSchip")
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        from ffarchitect.gui import App
        try:
            self.app = App(workspace_path=root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(Project(source))
        self.app.maps.selection_set(0)
        self.app.select_map()
        self.key = "0:0:7"

    def settle(self, window, done):
        for _ in range(2000):
            self.app.update()
            if window.after_id is None and done():
                return
        self.fail("the window did not finish reading")

    def usages(self, target):
        window = self.app.open_usages(target)
        self.settle(window, lambda: window.index is not None)
        return window

    def test_index_and_refresh_after_an_edit(self):
        scanner = self.app.usage_scanner()
        list(scanner.steps())
        index = scanner.index()
        self.assertEqual(index.of(("switch", 1, 5)), (U.Use("turns on", self.key, 0, 9, 0),))
        self.assertEqual([use.block for use in index.of(("switch", 3, 7))], [4])
        self.assertEqual(index.of(("event", self.key, 9))[0].block, 5)            # shown or hidden by itself
        self.assertEqual(index.of(("message", 0, 2))[0].block, 2)
        self.assertEqual(scanner.stale(), [])
        self.app.project.set_command(self.key, 0, 0, H("04 00 00 01 00 06 00 01"))
        self.assertEqual(scanner.stale(), [self.key])
        list(scanner.steps())
        index = scanner.index()
        self.assertEqual((index.of(("switch", 1, 5)), len(index.of(("switch", 1, 6)))), ((), 1))

    def test_window_lists_names_and_opens_the_command(self):
        window = self.usages(("switch", 1, 5))
        self.assertEqual(window.selected(), ("switch", 1, 5))
        rows = [window.uses.item(item, "values") for item in window.uses.get_children()]
        self.assertEqual([tuple(map(str, row)) for row in rows], [("9", "0", "turns on")])
        window.open_use()
        event = self.app.tool_window("event")
        self.assertEqual(event.command_form.active_index, 0)
        self.app.change_annotation("switch:1:5", {"name": "Bridge open", "description": "", "favorite": False})
        self.assertIn("Bridge open [1:5]", window.targets.item(window.targets.selection()[0], "text"))
        self.assertIn("(Bridge open)", event.tree.item(event.tree.get_children()[0], "text"))
        window.which.set("Named by me")
        window.fill()
        self.assertEqual(len(window.rows), 1)
        window.which.set("No use found")
        window.fill()
        self.assertNotIn(("switch", 1, 5), window.rows.values())
        self.assertIn(("switch", 1, 6), window.rows.values())
        window.show(("switch", 3, 7))
        self.assertIn("Chest in", window.targets.item(window.targets.selection()[0], "text"))
        self.assertIs(self.app.open_usages(("song", 3)), window)
        self.assertEqual(window.count.get(), "1 use")

    def test_command_form_offers_where_used_and_listen(self):
        self.app.event_list.selection_set(0)
        event = self.app.open_event_window()
        form = event.command_form
        event.select_block(1)
        event.show_selected()
        self.assertEqual(form.targets, [("song", 3)])
        self.assertEqual(form.listen_button.winfo_manager(), "pack")
        form.listen()
        sounds = self.app.tool_window("sounds")
        self.assertEqual(sounds.selected(), ("song", 3))
        event.select_block(4)
        event.show_selected()
        self.assertEqual(form.targets, [("common", 259)])
        self.assertEqual(form.listen_button.winfo_manager(), "")
        with patch.object(self.app, "open_usages") as opened:
            form.usage_menu.invoke(0)
            opened.assert_called_once_with(("common", 259))
            event.event_usages()
            opened.assert_called_with(("event", self.key, 9))

    def test_sound_test_plays_either_version(self):
        with patch.object(self.app.sound_player, "command", ("ffplay", (), ())):
            window = self.app.open_sound_test(("song", 3))
            with patch.object(self.app.sound_player, "play") as play:
                window.play()
                self.assertEqual(play.call_args.args[0].name, "snd0_3.ogg")
                window.chiptune.set(True)
                window.play()
                self.assertEqual(play.call_args.args[0].name, "sndc0_3.ogg")
        self.assertFalse(window.show(("song", 99)))
        window.query.set("no such sound")
        self.assertEqual(window.rows, {})

    def test_search_everything_finds_and_opens(self):
        self.app.change_annotation("switch:1:5", {"name": "Bridge open", "description": "after the boss",
                                                  "favorite": False})
        self.app.change_annotation("event:0:0:7:0", {"name": "Old sage", "description": "", "favorite": False})
        window = self.app.open_search()
        self.settle(window, lambda: len(window.catalogue.entries) > 5)
        for query, target in (("boss bridge", ("switch", 1, 5)), ("sage", ("entry", self.key, 0)),
                              ("hello", ("message", 0, 0)), ("0:0:7", ("map", self.key))):
            window.query.set(query)
            self.assertIn(target, window.rows.values(), query)
        window.query.set("sage")
        window.open_selected()
        self.assertEqual(self.app.tool_window("event").event_index, 0)
        window.query.set("zzz")
        self.assertEqual((window.rows, window.note.get()), ({}, "Nothing found."))
        self.assertEqual(str(window.open_button["state"]), "disabled")

    def test_windows_close_with_the_project(self):
        windows = [self.app.open_usages(), self.app.open_sound_test(), self.app.open_search()]
        self.app.set_project(self.app.project)
        self.app.update()
        self.assertFalse(any(window.winfo_exists() for window in windows))


if __name__ == "__main__":
    unittest.main()
