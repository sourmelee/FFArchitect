"""Only made-up bytes. No GBA header artwork, engine, or game files."""
import struct
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from ffarchitect.games.seraph.cartridge import Cartridge
from ffarchitect.games.seraph.cartridge_field import FieldDraft
from ffarchitect.games.seraph.cartridge_map import assess, preview
from ffarchitect.games.seraph.cartridge_window import CartridgeWindow


def sample(game=True):
    # One 4x2 map. First row has a wall, an exit, a person and a chest.
    tile = struct.pack("<I", 64*256+16) + (b"\x00\x01" + bytes(7))*8
    block = struct.pack("<4H", 0, 1024, 2048, 3072)
    land = struct.pack("<5HBBHHBBH8I8H", 4, 2, 1, 1, 2, 1, 1, 0, 1, 1, 1, 1,
                       68, 72, 148, 156, 172, 180, 196, 224, 65535, 0, 0, 1, 0, 1, 0, 0)
    land += struct.pack("<HH", 0, 31) + tile + block + bytes(16) + b"\x01" + bytes(7)
    land += struct.pack("<hhHH8x", 1, 0, 1, 1) + struct.pack("<hh3xB20x", 2, 0, 1)
    land += struct.pack("<hh2xB17x", 3, 0, 1)
    parts = [(1, 7, land), (2, 0, bytes(16))]
    if game:
        header = struct.pack("<IBBBBHHH9H6I", 30, 1, 1, 0, 0, 4, 1, 4, *([0]*9), 56, 68, 76, 84, 84, 92)
        member = struct.pack("<HHHBBHH", 0, 0, 0, 1, 0, 12, 15)
        bag = struct.pack("<HHB3xHHB3x", 0, 4, 9, 0, 3, 2)
        parts.append((6, 0, header+member+bag+bytes(16)))
    directory, body = b"", b""
    for kind, number, blob in parts:
        directory += struct.pack("<HHII", kind, number, 16+len(parts)*12+len(body), len(blob))
        body += blob
    engine = bytearray(256)
    engine[0xbd] = 231
    struct.pack_into("<4sII", engine, 192, b"FFKM", 8, 256)
    head = struct.pack("<4sHHIHH", b"FFKP", 8, len(parts), 16+len(directory)+len(body), 7, 0)
    return bytes(engine) + head + directory + body


class CartridgeTests(unittest.TestCase):
    def test_interaction_checks_chest_reward_once(self):
        from tools.check_keymaker_play import check_interaction, interaction
        cart = Cartridge(sample())
        draft = FieldDraft(cart)
        draft.chest(7, 0, x=1, y=1, solid=True, item=3, count=4, gil=0)
        edited = Cartridge(cart.edited({}, draft=draft))
        target = interaction(edited, "RIGHT")
        first, repeat = bytearray(64), bytearray(64)
        struct.pack_into("<h", first, 26, -2)
        struct.pack_into("<h", repeat, 26, -1)
        game = bytearray(72)
        struct.pack_into("<I", game, 4, 30)
        struct.pack_into("<HBB", game, 56, 3, 6, 1)
        check_interaction(edited, [first, repeat], [game, game], target)
        second = bytearray(game)
        second[58] += 1
        with self.assertRaises(ValueError):
            check_interaction(edited, [first, repeat], [game, second], target)
        with self.assertRaises(ValueError):
            interaction(edited, "UP")

    def test_rectangle_painting_and_undo(self):
        cart = Cartridge(sample())
        draft = FieldDraft(cart)
        draft.paint(7, 1, 1, 0, None, 2, width=3)
        self.assertEqual(draft.land(7).walls[4:8], bytes([0, 2, 2, 2]))
        with self.assertRaises(ValueError):
            draft.paint(7, 1, 1, 0, 0, 1, width=4)
        with self.assertRaises(ValueError):
            draft.paint(7, 1, 0, 0, 0, 1, width=3, height=2)
        self.assertEqual(len(draft.history), 1)
        draft.undo()
        self.assertEqual(draft.land(7).walls, cart.maps[7].walls)

    def test_map_edits_keep_packed_sections_and_original_bytes(self):
        source = sample()
        cart = Cartridge(source)
        draft = FieldDraft(cart)
        draft.paint(7, 1, 1, 0, 0, 1)
        draft.person(7, 0, x=2, y=1, facing=3, bits=3, pause=5, pace=6, over=1)
        draft.chest(7, 0, x=3, y=1, solid=True, item=3, count=4, gil=0)
        copy = Cartridge(cart.edited({0: 91}, (7, 0, 1, 2), draft))
        land = copy.maps[7]
        self.assertEqual(land.walls[5], 1)
        self.assertEqual(land.person(0)[:2], (2, 1))
        self.assertEqual(land.person(0).pause, 5)
        self.assertEqual(land.chest(0).count, 4)
        self.assertEqual(land.chest(0).mark, cart.maps[7].chest(0).mark)
        self.assertEqual(copy.fields[0].read(copy.data), 91)
        self.assertEqual(cart.data, source)
        self.assertEqual(len(copy.data), len(source))
        for i in range(3):
            self.assertEqual(draft.undo(), 7)
        self.assertEqual(cart.edited({}, draft=draft), source)

    def test_reject_invalid_field_changes_without_partial_writes(self):
        cart = Cartridge(sample())
        draft = FieldDraft(cart)
        for square, wall in ((1, 0), (0, 4), (0, 31)):
            with self.assertRaises(ValueError):
                draft.paint(7, 1, 1, 0, square, wall)
        for x, y in ((-1, 1), (0, 0), (1, 0), (3, 0)):
            with self.assertRaises(ValueError):
                draft.person(7, 0, x=x, y=y, facing=0, bits=1, pause=1, pace=1, over=0)
        for item, count, gil in ((4, 1, 0), (3, 10, 0), (3, 1, 60), (65535, 0, -1)):
            with self.assertRaises(ValueError):
                draft.chest(7, 0, x=3, y=1, solid=True, item=item, count=count, gil=gil)
        self.assertFalse(draft.history)
        draft.paint(7, 0, 1, 0, None, 1)
        with self.assertRaises(ValueError):
            cart.edited({}, draft=draft)
        with self.assertRaises(ValueError):
            cart.edited({}, (7, 0, 1, 0), draft)
        with self.assertRaises(ValueError):
            Cartridge(sample()).edited({}, draft=draft)
        self.assertEqual(Cartridge(cart.edited({}, (7, 1, 1, 0), draft)).maps[7].start, (1, 1, 0))

    def test_new_reward_replaces_stale_message_and_preserves_flags(self):
        data = bytearray(sample())
        offset = Cartridge(data).maps[7].offset+224
        struct.pack_into("<hhHBBHHHHHHI", data, offset, 3, 0, 22, 7, 1, 0, 5, 1, 3, 2, 0, 0)
        cart = Cartridge(data)
        draft = FieldDraft(cart)
        draft.chest(7, 0, x=3, y=1, solid=False, item=65535, count=0, gil=345)
        box = draft.land(7).chest(0)
        self.assertEqual((box.says, box.pages, box.mark, box.bits, box.gil), (0, 0, 22, 6, 345))
        draft.chest(7, 0, x=3, y=1, solid=True, item=3, count=2, gil=0)
        self.assertEqual(draft.land(7).chest(0).says, 5)

    def test_emulator_check_compares_actual_new_game_state(self):
        from tools.check_keymaker_play import check, script
        cart = Cartridge(sample())
        _, screens = script(cart, None)
        field = bytearray(64)
        field[:4] = b"KMST"
        struct.pack_into("<hhB", field, 12, 0, 1, 1)
        struct.pack_into("<H", field, 20, 7)
        game = bytearray(72)
        game[:4] = b"KMGA"
        struct.pack_into("<I", game, 4, 30)
        struct.pack_into("<BxH", game, 28, 1, 4)
        struct.pack_into("<BxHH", game, 32, 1, 12, 15)
        struct.pack_into("<HBB", game, 56, 3, 2, 1)
        def output():
            return f"peek 0203fc00: {field.hex()}\npeek 0203e000: {game.hex()}"
        check(cart, output(), screens, None)
        for pos in (4, 13, 30, 32, 58):
            game[pos] ^= 1
            with self.assertRaises(ValueError):
                check(cart, output(), screens, None)
            game[pos] ^= 1
        with self.assertRaises(ValueError):
            check(cart, output(), screens, "RIGHT")

    def test_round_trip_only_whitelisted_bytes_change(self):
        src = sample()
        c = Cartridge(src)
        self.assertEqual(c.edited({}), src)
        data = c.edited({0: 77, 1: 9, 2: 27, 3: 30, 4: 6}, (7, 2, 1, 3))
        new = Cartridge(data)
        self.assertEqual([f.read(data) for f in new.fields], [77, 9, 27, 30, 6])
        self.assertEqual(new.maps[7].start, (2, 1, 3))
        self.assertEqual(len(data), len(src))
        self.assertEqual({i for i in range(len(src)) if data[i] != src[i]},
                         {c.maps[7].offset+12, c.maps[7].offset+16, *(f.offset for f in c.fields)})
        self.assertEqual(c.data, src)

    def test_map_only_and_flipped_tiles(self):
        c = Cartridge(sample(False))
        self.assertFalse(c.fields)
        im = preview(c.maps[7], 0, 0, 1, 1)
        for x, y in ((0, 0), (15, 0), (0, 15), (15, 15)):
            self.assertEqual(im.getpixel((x, y)), (255, 0, 0))
        self.assertEqual(im.getpixel((1, 1)), (0, 0, 0))
        for x in range(4):
            with self.assertRaises(ValueError):
                c.edited({}, (7, x, 0, 1))
        for at in [(8, 2, 1, 0), (7, 4, 1, 0), (7, 1, 1, 4)]:
            with self.assertRaises(ValueError):
                c.edited({}, at)

    def test_reject_malformed_or_unsupported_layout(self):
        src = sample()
        for pos, byte in ((192, 0), (196, 7), (200, 1), (189, 0), (256, 0), (260, 7),
                          (268, 3), (276, 0), (288, 52), (308+36, 0), (len(src)-68, 0), (len(src)-20, 10)):
            data = bytearray(src)
            data[pos] = byte
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                Cartridge(data)
        for data in (b"", src[:-1], src + bytes(8)):
            with self.assertRaises(ValueError):
                Cartridge(data)

    def test_reject_bad_edits_and_never_overwrite(self):
        c = Cartridge(sample())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"new.gba"
            for change in ({-1: 2}, {0: -1}, {0: 2**32}, {1: 256}, {2: 16}, {4: 0}, {4: 10}, {3: True}):
                with self.assertRaises(ValueError):
                    c.save_copy(out, change)
                self.assertFalse(out.exists())
            c.save_copy(out, {})
            with self.assertRaises(FileExistsError):
                c.save_copy(out, {0: 5})
            self.assertEqual(out.read_bytes(), sample())

    def test_source_limits(self):
        land = dict(dots=32, sheets=["one"], levels=[{}], layers=[{"light": True}])
        pic = Image.new("RGBA", (32, 32))
        project = SimpleNamespace(map=lambda n: land, sheets=lambda n, m: [pic])
        self.assertIn("exact double", assess(project, "a"))
        pic.putpixel((1, 2), (1, 2, 3, 255))
        for issue in ("cannot be halved", "light layers", "levels"):
            self.assertIn(issue, assess(project, "a"))

    def test_window_edit_save_and_reset(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"new.gba"
            window = CartridgeWindow(root, Path("sample.gba"), Cartridge(sample()))
            window.pick(SimpleNamespace(x=35, y=18))
            window.set_start()
            with patch("tkinter.simpledialog.askinteger", return_value=101):
                window.edit()
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(out)):
                window.save()
            changed = Cartridge.open(out)
            self.assertEqual(changed.maps[7].start, (2, 1, 1))
            self.assertEqual(changed.fields[0].read(changed.data), 101)
            window.reset()
            self.assertFalse(window.changes)
            self.assertIsNone(window.start)
            window.close()
