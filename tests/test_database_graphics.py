import struct
import tempfile
import tkinter
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture
from ffd.effects.archive import AnmRecord
from ffd.services.tables import Row
from ffarchitect.games.ffd.graphics import Graphics, event_frame_geometry
from ffarchitect.gui import App
from ffarchitect.games.ffd.project import Project


class Assets:
    def __init__(self):
        self.files = {}
        self.images = {}

    def get(self, name):
        return self.files.get(name)

    def image(self, stem):
        return self.images.get(stem)


def animation():
    return AnmRecord(
        n_anims=3, bindings=[(0, 0)], sprites=[[0, 0, 0, 1, 1], [0, 1, 0, 1, 1]],
        anims=[[1, 0, 0, 0], [1, 0, 0, 0], [1, 1, 0, 0]],
        keys=[[1, 1, 0], [1, 1, 1]],
        parts=[[0, 0, 0, 0, 0, 0, b"\xff" * 4, 0.0],
               [1, 0, 0, 0, 0, 0, b"\xff" * 4, 0.0]]).build()


def character(ident, variant, palette):
    return {"id": ident, "name": "", "f173": variant, "f186": 13, "f187": 0,
            "f188": 0, "f189": 0, "f190": palette}


class DatabaseGraphicsTests(unittest.TestCase):
    def setUp(self):
        self.assets = Assets()
        self.graphics = Graphics(self.assets)
        boot = bytearray(91)
        struct.pack_into("<II", boot, 0x38, 80, 91)
        boot[80:82] = b"\x00\x01"
        boot[87:91] = bytes([0, 1, 2, 3])
        self.assets.files["boot_data.dat"] = bytes(boot)
        data = animation()
        self.assets.files["field_anm.dat"] = struct.pack("<iii", 1, 12, 12 + len(data)) + data
        bank = struct.pack("<iii", 1, 12, 12 + len(data)) + data
        self.assets.files["btlanm_sp.dat"] = struct.pack("<iii", 1, 12, 12 + len(bank)) + bank
        sheet = Image.new("RGBA", (2, 1))
        sheet.putpixel((0, 0), (255, 0, 0, 255))
        sheet.putpixel((1, 0), (0, 255, 0, 255))
        for stem in ("fldchr13_0", "fldchr30_0", "fldchr31_3"):
            self.assets.images[stem] = sheet

    def test_asymmetric_multipart_gate_preserves_native_origin_at_every_zoom(self):
        sheet = Image.new("RGBA", (96, 64), "red")
        record = AnmRecord(n_anims=1, bindings=[(0, 0)],
                           sprites=[[0, 0, 0, 64, 64], [0, 64, 0, 32, 64]],
                           anims=[[1, 0, 0, 0]], keys=[[1, 2, 0]],
                           parts=[[0, -16, -48, 0, 0, 0, b"\xff" * 4, 0.0],
                                  [1, 48, -48, 0, 0, 0, b"\xff" * 4, 0.0]])
        image, sequence = self.graphics.frame(sheet, record, [0])
        self.assertEqual(sequence, 0)
        self.assertEqual(image.size, (96, 64))
        self.assertEqual(image.info["ffarchitect_frame_origin"], (-16, -48))
        header = bytearray(63)
        header[2:6] = bytes([4, 5, 3, 2])
        header[0x39:0x3b] = bytes([1, 1])
        for zoom in (8, 16, 32):
            with self.subTest(zoom=zoom):
                self.assertEqual(event_frame_geometry(image, header, zoom),
                                 ((5 * zoom, round(5.5 * zoom)), (3 * zoom, 2 * zoom)))
        # Rectangle dimensions must not override the actor's explicit spawn origin.
        header[4:6] = bytes([7, 9])
        self.assertEqual(event_frame_geometry(image, header, 32), ((160, 176), (96, 64)))

    def test_frame_without_native_origin_is_not_placed_on_map(self):
        with self.assertRaises(KeyError):
            event_frame_geometry(Image.new("RGBA", (96, 64)), bytearray(63), 16)

    def test_character_front_uses_down_facing_animation_not_up(self):
        image, label = self.graphics.database("characters", character(0, 0, 0))
        self.assertEqual(image.getpixel((0, 0)), (0, 255, 0, 255))
        self.assertIn("animation 0:2", label)

    def test_job_uses_character_model_palette_and_idle(self):
        row = Row(1, "Job", body=bytes([0, 30, 0, 31, 0]))
        for person, stem in ((character(0, 0, 0), "fldchr30_0"),
                             (character(3, 1, 3), "fldchr31_3")):
            image, label = self.graphics.database("jobs", row, person)
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0, 255))
            self.assertIn(stem, label)
            self.assertIn("battle animation 0:0", label)
        _, label = self.graphics.database("jobs", Row(0, "Own", body=bytes(5)), character(0, 0, 0))
        self.assertIn("fldchr13_0", label)
        with self.assertRaisesRegex(ValueError, "Choose a character"):
            self.graphics.database("jobs", row)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            self.graphics.database("jobs", row, character(0, 2, 0))

    def test_unavailable_battle_animation_is_reported(self):
        self.assets.files["btlanm_sp.dat"] = b"\xff" * 12
        with self.assertRaisesRegex(ValueError, "could not be decoded"):
            self.graphics.database("jobs", Row(1, "Job", body=bytes([0, 30, 0, 31, 0])),
                                   character(0, 0, 0))

    def test_job_character_picker_refreshes_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            try:
                app = App()
            except tkinter.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            try:
                app.withdraw()
                app.set_project(Project(source))
                people = [character(0, 0, 0), character(1, 1, 3)]
                app.character_names = [{"en": "First"}, {"en": "Second"}]
                jobs = [Row(1, "Job", body=bytes([0, 30, 0, 31, 0]))]
                with patch.object(app.assets, "get", return_value=b"present"), \
                        patch("ffarchitect.games.ffd.database.parse_chara_set_android", return_value=people), \
                        patch.object(app.context, "rows", return_value=jobs), \
                        patch.object(app.graphics, "database", return_value=(Image.new("RGBA", (1, 1)), "Idle")) as preview:
                    app.open_database()
                    browser = app.database_window
                    browser.load("jobs")
                    view = browser.views["jobs"]
                    view["rows"].selection_set(0)
                    view["character_choice"].set("1: Second")
                    view["character_combo"].event_generate("<<ComboboxSelected>>")
                    app.update()
                    self.assertEqual(preview.call_args.args[2], people[1])
                    self.assertEqual(view["preview_text"].get(), "Idle")
            finally:
                app.update_idletasks()
                app.destroy()


if __name__ == "__main__":
    unittest.main()
