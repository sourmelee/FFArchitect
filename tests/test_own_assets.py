"""Pictures and sounds of the maker's own, tilesets, and what of them goes into a game file."""
import json
import struct
import tkinter as tk
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from test_game_file import DETAILS
from test_new_messages import Base as MessageBase
from ffarchitect.games.ffd import comparison as C, game_file as G, own_assets as O, tilesets as T
from ffarchitect.games.ffd.project import Project


def capk(count=3) -> bytes:
    """Tilesets whose tiles are all free, but tile n of tileset n is blocked."""
    parts = []
    for ident in range(count):
        tiles = [T.Tile().packed()] * T.TILES
        tiles[ident] = T.Tile(sides=0, flags=1).packed()
        parts.append(T.TILES.to_bytes(2, "big") + b"".join(tiles) + bytes([ident, 7]))
    return T.joined(parts)


def ogg(*comments, frames=48000, channels=2, rate=48000, kind=b"vorbis") -> bytes:
    """The head of an Ogg Vorbis file; there is no sound in it."""
    def page(data, number, position):
        lacing = [255] * (len(data) // 255) + [len(data) % 255]
        return struct.pack("<4sBBqIIIB", b"OggS", 0, 0, position, 1, number, 0, len(lacing)) + bytes(lacing) + data
    texts = [text.encode() for text in comments]
    head = b"\1" + kind + bytes(4) + bytes([channels]) + struct.pack("<I", rate) + bytes(14)
    said = b"\3" + kind + struct.pack("<I", 4) + b"test" + struct.pack("<I", len(texts)) + b"".join(
        struct.pack("<I", len(text)) + text for text in texts) + b"\1"
    return page(head, 0, 0) + page(said, 1, 0) + page(b"\5" + kind, 2, frames)


class Base(MessageBase):
    def setUp(self):
        super().setUp()
        original = Image.effect_noise((256, 256), 90).convert("RGBA")
        original.save(self.source / "mc1_0.png")
        Image.new("RGBA", (64, 64), "blue").save(self.source / "mon3_0.png")
        Image.new("RGBA", (16, 16), "blue").save(self.source / "sysimg0_0.png")
        (self.source / "sysimg0_0.dat").write_bytes(b"the same in the game's packing")
        for name in ("snd0_4.ogg", "sndc0_4.ogg", "snd2_9.ogg"):
            (self.source / name).write_bytes(ogg("TITLE=original"))
        (self.source / "capk.dat").write_bytes(capk())
        self.project = Project(self.source)
        (self.root / "my pack").mkdir()
        self.project.set_asset_pack(self.root / "my pack")

    def file(self, name, content) -> Path:
        path = self.root / name
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            content.save(path)
        return path

    def put(self, name, content):
        return self.project.put_own_file(name, self.file(f"made{Path(name).suffix}", content))


class SoundTests(unittest.TestCase):
    def read(self, data):
        with patch.object(Path, "read_bytes", return_value=data):
            return O.read_sound(Path("x.ogg"))

    def test_length_and_loop(self):
        self.assertEqual(self.read(ogg(frames=96000)), O.Sound(48000, 2, 2.0))
        self.assertEqual(self.read(ogg("title=x" * 60, "LoopStart=12000", "LOOPLENGTH=24000")).loop, (0.25, 0.75))

    def test_what_the_game_cannot_play_is_said_in_words(self):
        for data, words in ((b"RIFF", "not an Ogg file"), (ogg(kind=b"xorbis"), "not Vorbis"), (ogg(channels=6), "mono and stereo"),
                            (ogg(rate=4000), "8 and 192"), (ogg(frames=0), "empty"), (ogg("LOOPSTART=5"), "both comments"),
                            (ogg("LOOPSTART=48000", "LOOPLENGTH=5"), "inside the song"), (ogg("LOOPSTART=1", "LOOPLENGTH=0"), "both")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                self.read(data)


class PackTests(Base):
    def test_a_picture_takes_the_place_of_the_original_only_in_what_is_made(self):
        before = (self.source / "mon3_0.png").read_bytes()
        self.put("mon3_0.png", Image.new("RGBA", (200, 100), "red"))
        self.put("mc1_1.png", Image.new("RGBA", (256, 256), "red"))
        self.put("snd0_4.ogg", ogg("LOOPSTART=0", "LOOPLENGTH=9"))
        self.put("sysimg0_0.png", Image.new("RGBA", (16, 16), "red"))
        project = self.project
        self.assertEqual((self.source / "mon3_0.png").read_bytes(), before)
        self.assertIn("4 pictures or sounds of your own", project.structural_changes())
        folder = self.root / "build"
        project.build(folder)
        with Image.open(folder / "mon3_0.png") as image:
            self.assertEqual(image.size, (200, 100))
        self.assertTrue((folder / "mc1_1.png").is_file())
        for hidden in ("sndc0_4.ogg", "sysimg0_0.dat"):         # the game would take these before the maker's
            self.assertFalse((folder / hidden).exists(), hidden)
        self.assertTrue((folder / "snd2_9.ogg").is_file())

    def test_a_test_folder_gets_the_originals_back(self):
        self.put("mon3_0.png", Image.new("RGBA", (20, 10), "red"))
        self.put("mc1_1.png", Image.new("RGBA", (256, 256), "red"))
        self.put("snd0_4.ogg", ogg())
        folder = self.root / "test"
        files = self.project.build_for_test(folder)
        self.assertTrue((folder / "mc1_1.png").is_file())
        for name in ("mon3_0.png", "mc1_1.png", "snd0_4.ogg"):
            self.project.take_own_file(name)
        self.project.build_for_test(folder, files)
        self.assertEqual((folder / "mon3_0.png").read_bytes(), (self.source / "mon3_0.png").read_bytes())
        self.assertEqual(((folder / "mc1_1.png").exists(), (folder / "sndc0_4.ogg").exists()), (False, True))

    def test_what_the_game_cannot_use_is_refused_in_words(self):
        small = Image.new("RGBA", (30, 30))
        for name, content, words in (
                ("mc1_0.png", small, "must have 256 × 256 pixels; yours has 30 × 30"), ("mc9_0.png", small, "Tools, Tilesets"),
                ("mon3_1.png", Image.new("RGBA", (513, 8)), "up to 512"), ("hero.png", small, "not a name"), ("evil.txt", b"", "not a name"),
                ("mc1_0.png", b"\x89PNG", "not a PNG"), ("snd0_4.ogg", b"mp3", "Audacity"), ("btlbg7_0.png", small, "nothing that")):
            with self.subTest(name, words=words), self.assertRaisesRegex(ValueError, words):
                self.put(name, content)
        for folder in (self.source, self.source / "inside", self.root):
            with self.assertRaisesRegex(ValueError, "outside"):
                self.project.set_asset_pack(folder)

    def test_a_pack_filled_by_hand(self):
        pack = self.root / "my pack"
        (pack / "mc1_0.png").write_bytes((self.source / "mc1_0.png").read_bytes())
        with Image.open(self.source / "mon3_0.png") as image:
            image.convert("P").save(pack / "mon3_0.png")            # another file with the same picture
        self.assertEqual((self.project.own_files(), self.project.own_problems()), ({}, {}))
        (pack / "song.mp3").write_bytes(b"x")
        (pack / "notes.txt").write_bytes(b"x")
        Image.new("RGBA", (5, 5)).save(pack / "mc1_2.png")
        self.assertEqual(sorted(self.project.own_problems()), ["mc1_2.png", "song.mp3"])
        with self.assertRaisesRegex(ValueError, r"mc1_2\.png: .*and 1 more file"):
            self.project.build(self.root / "build")

    def test_next_numbers(self):
        project = self.project
        self.assertEqual([project.next_look(name) for name in ("mc1_0.png", "mon3_0.png", "snd0_4.ogg", "snd2_9.ogg")],
                         ["mc1_1.png", "mon3_1.png", "snd0_1.ogg", "snd2_1.ogg"])
        with self.assertRaises(ValueError):
            project.next_look("sysimg0_0.png")

    def test_the_project_file_keeps_the_folder_so_that_both_can_move(self):
        self.put("mon3_0.png", Image.new("RGBA", (20, 10), "red"))
        path = self.root / "game.ffarchitect"
        self.project.save(path)
        stored = json.loads(path.read_text())
        self.assertEqual((stored["asset_pack"], stored["version"]), ("my pack", 19))
        self.assertEqual(list(Project.load(path).own_files()), ["mon3_0.png"])

    def test_a_template_has_nothing_of_the_original(self):
        original = Image.new("RGBA", (256, 256), (12, 34, 56, 255))
        made = O.template(original, "tileset")
        self.assertEqual(made.size, original.size)
        self.assertNotIn((12, 34, 56, 255), {colour for _count, colour in made.getcolors()})
        sheet = Image.new("RGBA", (64, 64))
        sheet.paste((9, 9, 9, 255), (8, 8, 24, 40))
        self.assertEqual(O.figures(sheet), [(8, 8, 24, 40)])
        self.assertEqual(O.template(sheet, "monster").getpixel((8, 20)), (0, 160, 255, 255))


class TilesetTests(Base):
    def test_every_bit_of_a_tile_comes_back(self):
        for raw in ("00000000000000", "1000080f000000", "ffffffffffffff", "2f0412ff800500", "10001305000001", "10001d0f000020"):
            with self.subTest(raw):
                self.assertEqual(T.Tile.read(bytes.fromhex(raw)).packed().hex(), raw)
        self.assertEqual(T.joined(T.sections(capk())), capk())
        for damaged in (b"", capk()[:-1], capk() + b"x"):
            with self.assertRaisesRegex(ValueError, "damaged|layout"):
                T.sections(damaged)

    def test_changed_tiles(self):
        project = self.project
        water = T.with_walking(project.tiles(1)[1], 0x500)
        self.assertEqual((water.sides, T.walking_name(water.flags)), (15, "Shallow water"))
        project.set_tiles(1, {1: water, 5: replace(T.Tile(), moves=2, pictures=3)})
        self.assertEqual(project.tileset_changes(), ["Tileset 1 has 2 tiles with other properties"])
        folder = self.root / "build"
        project.build(folder)
        built, before = (T.sections(data) for data in ((folder / "capk.dat").read_bytes(), capk()))
        self.assertEqual([one == two for one, two in zip(built, before)], [True, False, True])
        self.assertEqual(built[1][-2:], before[1][-2:])
        path = self.root / "game.ffarchitect"
        project.save(path)
        self.assertEqual(Project.load(path).tileset_edits, project.tileset_edits)
        project.set_tiles(1, {1: T.Tile(sides=0, flags=1), 5: T.Tile()})
        self.assertEqual(project.tileset_edits, {})
        for wrong in (replace(T.Tile(), pictures=16), replace(T.Tile(), moves=2, pictures=1), replace(T.Tile(), background=-1)):
            with self.assertRaises(ValueError):
                project.set_tiles(1, {0: wrong})

    def test_a_new_tileset(self):
        project = self.project
        with self.assertRaisesRegex(ValueError, "Tools, Tilesets"):
            self.put("mc3_0.png", Image.new("RGBA", (256, 256)))
        self.assertEqual((project.add_tileset(1), project.add_tileset(0, plain=True), project.tileset_count()), (3, 4, 5))
        self.assertEqual((project.tiles(3), {tile.flags for tile in project.tiles(4)}), (project.tiles(1), {0}))
        self.put("mc3_0.png", Image.new("RGBA", (256, 256)))
        with self.assertRaisesRegex(ValueError, "Tileset 4: .*no picture"):
            project.build(self.root / "build")
        with self.assertRaisesRegex(ValueError, "last tileset"):
            project.remove_tileset(3)
        project.remove_tileset(4)
        project.build(self.root / "build")
        self.assertEqual(len(T.sections((self.root / "build" / "capk.dat").read_bytes())), 4)
        path = self.root / "game.ffarchitect"
        project.save(path)
        again = Project.load(path)
        self.assertEqual((again.tileset_count(), again.is_new_tileset(3)), (4, True))
        stored = json.loads(path.read_text())
        for wrong in ({"3": {"like": 9, "tiles": {}}}, {"7": {"like": 1, "tiles": {}}}, {"1": {"tiles": {"300": "00" * 7}}},
                      {"1": {"tiles": {"3": "zz" * 7}}}, {"3": {"tiles": {}}}, []):
            path.write_text(json.dumps({**stored, "tileset_edits": wrong}))
            with self.subTest(wrong), self.assertRaises(ValueError):
                Project.load(path)

    def test_the_compare_view_lists_them(self):
        project = self.project
        project.set_tiles(1, {5: T.Tile(flags=0x20)})
        self.put("mon3_0.png", Image.new("RGBA", (20, 10), "red"))
        blank = C.without_edits(project)
        self.assertEqual([change.where for change in C.Comparison(blank, project).run()], [("Tileset 1: 1 tile",), ("mon3_0.png (your own)",)])
        self.assertEqual(C.Comparison(project, project).run(), [])


class GameFileTests(Base):
    def make(self, **details):
        path = self.root / "game.ffgame"
        made = G.make(self.project, replace(DETAILS, **details), path)
        archive = zipfile.ZipFile(path)
        self.addCleanup(archive.close)
        return made, archive, json.loads(archive.read("game.json"))

    def test_a_picture_drawn_over_an_original_holds_only_the_new_pixels(self):
        with Image.open(self.source / "mc1_0.png") as image:
            changed = image.convert("RGBA")
        changed.paste((1, 2, 3, 255), (32, 32, 64, 64))
        self.put("mc1_7.png", changed)
        self.put("mon3_0.png", Image.new("RGBA", (200, 100), "red"))
        song = ogg("LOOPSTART=1", "LOOPLENGTH=9")
        self.put("snd0_4.ogg", song)
        made, archive, info = self.make()
        self.assertEqual((made.own, made.drawn_over, made.files), (3, 1, ()))
        self.assertEqual(sorted(info["own"]), ["mon3_0.png", "snd0_4.ogg"])
        self.assertEqual(info["needs"], ["own pictures and sounds"])        # an older launcher would leave them out
        self.assertEqual(archive.read("files/snd0_4.ogg"), song)
        self.assertEqual(info["own"]["snd0_4.ogg"], G.facts(song))
        self.assertEqual((info["pictures"]["mc1_7.png"]["from"], info["pictures"]["mc1_7.png"]["size"]), ("mc1_0.png", [256, 256]))
        with Image.open(self.source / "mc1_0.png") as image:
            original = image.convert("RGBA").tobytes()
        pieces = archive.read("pictures/mc1_7.png")
        self.assertEqual(G.rebuild(pieces, [original]), changed.tobytes())
        self.assertLess(len(pieces), 32 * 32 * 4 + 32 * 40)
        self.assertEqual(info["base"]["pictures"]["mc1_0.png"]["size"], [256, 256])

    def test_without_the_own_files(self):
        self.put("mon3_0.png", Image.new("RGBA", (20, 10), "red"))
        with self.assertRaisesRegex(ValueError, "no changes yet"):
            self.make(own=False)
        self.project.set_tiles(1, {5: T.Tile(flags=0x20)})
        made, archive, info = self.make(own=False)
        self.assertEqual((made.files, made.own, "own" in info, info["needs"]), (("capk.dat",), 0, False, []))
        self.put("mon3_1.png", Image.new("RGBA", (20, 10), "red"))
        with self.assertRaisesRegex(ValueError, "mon3_1.png is not in the game"):
            self.make(own=False)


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
        for name in ("askokcancel", "showerror"):
            patcher = patch(f"tkinter.messagebox.{name}", return_value=True)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        return app

    def test_pictures_and_sounds(self):
        app = self.app()
        window = app.open_own_assets()
        self.assertIs(app.open_own_assets(), window)
        self.assertEqual((window.kind_now(), window.list.selected()), ("Tilesets", "mc1_0.png"))
        mine = self.file("red.png", Image.new("RGBA", (256, 256), "red"))
        self.assertEqual(window.use_file(mine), "mc1_0.png")
        self.assertEqual(app.graphics.image("mc1_0").getpixel((0, 0)), (255, 0, 0, 255))     # the map shows it at once
        self.assertEqual(window.one_more(mine), "mc1_1.png")
        self.assertEqual(window.list.selected(), "mc1_1.png")
        window.list.select(("mc1_0.png",))
        window.show()
        window.take_out()
        self.assertNotEqual(app.graphics.image("mc1_0").getpixel((0, 0)), (255, 0, 0, 255))
        self.assertIsNone(window.one_more(self.file("small.png", Image.new("RGBA", (2, 2)))))
        self.assertIn("256 × 256", self.showerror.call_args.args[1])
        window.kind.set(next(title for title in window.kinds if title.startswith("Songs")))
        window.fill()
        self.assertEqual(window.use_file(self.file("song.ogg", ogg("LOOPSTART=48", "LOOPLENGTH=48", frames=960000))), "snd0_4.ogg")
        self.assertIn("0:20", window.facts["own"].get())

    def test_the_folder_is_made_beside_the_project(self):
        self.project.set_asset_pack(None)
        app = self.app()
        window = app.open_own_assets()
        app.path = self.root / "My Game.ffarchitect"
        window.use_file(self.file("red.png", Image.new("RGBA", (256, 256), "red")))
        self.assertTrue((self.root / "My Game assets" / "mc1_0.png").is_file())
        self.assertEqual(app.project.asset_pack.name, "My Game assets")

    def test_tilesets(self):
        app = self.app()
        window = app.open_tilesets()
        self.assertEqual((window.ident, window.look, len(window.selected)), (1, 0, 1))
        window.selected = {1, 5}
        window.show_selection()
        self.assertEqual(window.walking.get(), "(different)")
        window.walking.set("Counter")
        self.assertTrue(window.apply_walking())
        self.assertEqual([self.project.tiles(1)[n].flags for n in (1, 5, 6)], [0x20, 0x20, 0])
        window.sides[4].set(False)
        window.apply_side(4)
        window.moves.set("Back and forth")
        window.apply_moves()
        window.fields["background"][0].set("70")
        self.assertFalse(window.apply_number("background"))
        self.assertIn("0 to 63", self.showerror.call_args.args[1])
        window.fields["background"][0].set("7")
        window.apply_number("background")
        self.assertEqual(self.project.tiles(1)[5], T.Tile(sides=11, flags=0x20, moves=2, pictures=2, background=7))
        for _ in range(4):
            app.undo()
        self.assertEqual((self.project.tileset_edits, window.tiles[5]), ({}, T.Tile()))
        app.redo()
        self.assertEqual(window.tiles[5].flags, 0x20)

    def test_a_new_tileset_for_a_map(self):
        app = self.app()
        window = app.open_tilesets()
        red = self.file("red.png", Image.new("RGBA", (256, 256), "red"))
        self.assertIsNone(window.new_tileset(True, self.file("small.png", Image.new("RGBA", (2, 2)))))
        self.assertEqual(self.project.tileset_count(), 3)
        self.assertEqual(window.new_tileset(True, red), 3)
        self.assertEqual((window.ident, str(window.remove_button["state"])), (3, "normal"))
        self.assertTrue((self.root / "my pack" / "mc3_0.png").is_file())
        window.remove_tileset()
        self.assertEqual((self.project.tileset_count(), window.ident), (3, 2))


if __name__ == "__main__":
    unittest.main()
