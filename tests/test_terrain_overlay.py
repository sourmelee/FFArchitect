import unittest
from test_project import fixture
from ffarchitect.terrain_overlay import Cell, directional_pass, passage, overlay_image

class TerrainOverlayTests(unittest.TestCase):
    def test_passage_both_directions_and_flags(self):
        a,b=Cell(8,0,(0,15)),Cell(4,0,(0,15))
        self.assertTrue(directional_pass(a,b,3))
        self.assertFalse(directional_pass(a,Cell(0,0,(0,0)),3))
        self.assertTrue(directional_pass(a,Cell(0,3,(0,0)),3))
        self.assertFalse(directional_pass(a,Cell(15,1,(0,0)),3))
        self.assertIsNone(directional_pass(a,Cell(15,None,(0,0)),3))

    def test_wrap_and_single_cell(self):
        c=Cell(15,0,(1,15))
        self.assertFalse(passage([c,c],2,1,0,0,2))
        self.assertTrue(passage([c,c],2,1,0,0,2,True,False))
        # Wrapped coordinates make the native test check Right, not Left.
        self.assertTrue(passage([Cell(8,0,(0,0)),Cell(4,0,(0,0))],2,1,0,0,2,True,False))
        self.assertFalse(passage([Cell(4,0,(0,0)),Cell(8,0,(0,0))],2,1,0,0,2,True,False))
        self.assertTrue(passage([Cell(0,2,(0,0))],1,1,0,0,0,False,True))

    def test_images_are_separate_and_unknown_visible(self):
        cells=[Cell(15,0,(1,15)),None]
        image=overlay_image(cells,2,1,16,"Passage")
        self.assertEqual(image.size,(32,16))
        self.assertEqual(image.getpixel((15,8)),(155,155,165,240))
        self.assertEqual(image.getpixel((8,0)),(255,85,85,240))
        self.assertNotEqual(overlay_image(cells,2,1,16,"Terrain").getpixel((0,0)),
                            overlay_image(cells,2,1,16,"Terrain").getpixel((16,0)))


    def test_overlay_modes_and_hidden_layer_do_not_mutate_map(self):
        import tkinter as tk
        import tempfile
        from pathlib import Path
        from PIL import Image
        from test_tile_animation import metadata
        from ffarchitect.gui import App
        from ffarchitect.project import Project
        try:
            probe=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        probe.destroy()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"source"
            fixture(source)
            data=metadata()
            section=data["capk.dat"][12:]
            data["capk.dat"]=(2).to_bytes(4,"little")+(16).to_bytes(4,"little")+(16+len(section)).to_bytes(4,"little")+(16+2*len(section)).to_bytes(4,"little")+section*2
            for key, raw in data.items():
                (source/key).write_bytes(raw)
            Image.new("RGBA",(256,256),"red").save(source/"mc1_0.png")
            app=App(workspace_path=root/"workspace.json")
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.overlay_mode.set("Passage")
                app.terrain_overlay.refresh()
                self.assertEqual(len(app.canvas.find_withtag("terrain-overlay")),1)
                self.assertIn("0 unknown cells",app.overlay_note.get())
                self.assertEqual(app.project.edits,{})
                self.assertFalse(app.dirty)
                self.assertEqual(app.map_image.getpixel((0,0)),(255,0,0,255))
                app.hidden_layers.add(0)
                app.terrain_overlay.refresh()
                self.assertFalse(app.canvas.find_withtag("terrain-overlay"))
                self.assertIn("hidden",app.overlay_note.get())
                app.hidden_layers.clear()
                app.overlay_mode.set("Terrain")
                app.terrain_overlay.refresh()
                self.assertEqual(len(app.canvas.find_withtag("terrain-overlay")),1)
                app.overlay_mode.set("None")
                app.terrain_overlay.refresh()
                self.assertFalse(app.canvas.find_withtag("terrain-overlay"))
                self.assertFalse(app.dirty)
            finally:
                app.terrain_overlay.clear()
                app.tile_animation.stop()
                app.update_idletasks()
                app.destroy()
