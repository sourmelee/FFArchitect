import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd.destination_picker import direct_transfer, destination_choices, preview_map, CoordinatePicker
from ffarchitect.gui import App, CommandDialog
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.database import choice_value


DIRECT = bytes.fromhex("41 00 00 01 00 00 00 01 00 01 00 00")


class DestinationTests(unittest.TestCase):
    def test_only_direct_map_and_coordinates(self):
        self.assertTrue(direct_transfer(DIRECT))
        for flag in (1, 4, 8, 13):
            self.assertFalse(direct_transfer(DIRECT[:1] + bytes([flag]) + DIRECT[2:]))
        self.assertTrue(direct_transfer(DIRECT[:1] + b"\x12" + DIRECT[2:]))
        self.assertFalse(direct_transfer(b"\x55" + DIRECT[1:]))

    def test_duplicate_ids_excluded(self):
        refs = {key: SimpleNamespace(key=key, group=bank, map_id=ident)
                for key, bank, ident in (("0:0:1",0,1), ("0:1:1",0,1),
                                         ("0:0:2",0,2), ("1:0:2",1,2))}
        app = SimpleNamespace(project=SimpleNamespace(maps=refs,annotations={}), map_names={})
        self.assertEqual(list(destination_choices(app, 0).values()), ["0:0:2"])

    def test_visual_choice_only_changes_draft(self):
        import tkinter as tk
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "assets"
            fixture(source, packets=[DIRECT])
            Image.new("RGBA",(256,256),"red").save(source / "mc1_0.png")
            try:
                probe = tk.Tk()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            probe.destroy()
            app = App(workspace_path=root/"workspace.json")
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                preview = preview_map(app.project, app.assets, app.current)
                image, px = preview.image(), preview.px
                self.assertEqual(px, 16)                        # native fixture tiles, 1x
                self.assertEqual(image.getpixel((0,0)), (255,0,0,255))
                self.assertEqual(image.size, (2*px,2*px))
                picker = CoordinatePicker(app,preview,"Test")
                self.assertTrue(picker.surface.chunks)
                picker.mark(1,0)
                picker.mark(2,0)
                picker.accept()
                self.assertEqual(picker.result,(1,0))
                dialog = CommandDialog(app,0)
                dialog.blocks.selection_set(0)
                dialog.show_block()
                self.assertEqual(str(dialog.destination_button.cget("state")), "normal")
                before = {k:v.get() for k,(v,_) in dialog.variables.items()}
                with patch("ffarchitect.games.ffd.command_form.choose_destination", return_value=(7,1,0)):
                    dialog.browse_destination()
                for key,expected in (("Map ID",7),("X coordinate",1),("Y coordinate",0)):
                    var, choices = dialog.variables[key]
                    self.assertEqual(choice_value(var.get(),choices),expected)
                for field in ("Layer","Facing"):
                    self.assertEqual(dialog.variables[field][0].get(),before[field])
                self.assertTrue(dialog.has_draft())
                self.assertEqual(app.project.edits,{})
                dialog.destroy()
            finally:
                app.update_idletasks()
                app.destroy()
