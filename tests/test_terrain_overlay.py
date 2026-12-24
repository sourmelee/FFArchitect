import unittest
from test_project import fixture
from ffarchitect.games.ffd.terrain_overlay import Cell, directional_pass, passage, overlay_image, affected_cells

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

    def test_affected_cells_wrap_only_for_passage(self):
        self.assertEqual(affected_cells({(0,0)},5,5,"Passage",True,True),
                         {(0,0),(1,0),(4,0),(0,1),(0,4)})
        self.assertEqual(affected_cells({(2,2)},5,5,"Passage"),
                         {(2,2),(1,2),(3,2),(2,1),(2,3)})
        self.assertEqual(affected_cells({(0,0)},5,5,"Terrain",True,True),{(0,0)})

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
        from ffarchitect.games.ffd.project import Project
        try:
            probe=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        probe.update_idletasks()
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
                self.assertEqual(app.surface.pixel(0,0),(255,0,0,255))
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


    def test_incremental_overlay_matches_full_rebuild(self):
        import tkinter as tk
        import tempfile
        from pathlib import Path
        from PIL import Image, ImageTk
        from unittest.mock import patch
        from test_tile_animation import metadata
        from ffarchitect.gui import App
        from ffarchitect.games.ffd.project import Project,digest
        from ffarchitect.core.map_render import upload_region
        try:
            probe=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        probe.update_idletasks()
        probe.destroy()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"source"
            fixture(source,width=8,height=8,tile_words=(1,)*64)
            data=metadata()
            section=data["capk.dat"][12:]
            data["capk.dat"]=(2).to_bytes(4,"little")+(16).to_bytes(4,"little")+(16+len(section)).to_bytes(4,"little")+(16+2*len(section)).to_bytes(4,"little")+section*2
            for key,raw in data.items():
                (source/key).write_bytes(raw)
            Image.new("RGBA",(256,256),"red").save(source/"mc1_0.png")
            app=App(workspace_path=root/"workspace.json")
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.overlay_mode.set("Passage")
                ov=app.terrain_overlay
                ov.refresh()
                old=ov.photo
                m=app.current
                # Introduce a valid sparse editor edit without depending
                # on the synthetic fixture's retail authorization.
                app.project.edits[m.ref.key]={"chunk_hash":digest(m.raw),"index_hash":m.ref.index_hash,
                                             "cells":{"0:3:3":7}}
                with patch("ffarchitect.games.ffd.terrain_overlay.upload_region",wraps=upload_region) as upload:
                    ov.queue_cell(3,3)
                    ov.queue_cell(3,3)
                    app.update_idletasks()
                    self.assertIs(ov.photo,old)
                    self.assertEqual(upload.call_count,5)
                    self.assertEqual(ov.unknown,1)
                # Compare Tk-visible pixels/transparent masks against a
                # full rebuild. The test uses an unknown record to exercise
                # gray edges and verifies transparent replacement too.
                expected=ImageTk.PhotoImage(overlay_image(ov.cells,8,8,app.tile_px,"Passage"),master=app.canvas)
                for x,y in ((3,3),(2,3),(4,3),(3,2),(3,4),(0,0)):
                    for dx,dy in ((8,0),(8,15),(0,8),(15,8),(0,0)):
                        px,py=x*16+dx,y*16+dy
                        self.assertEqual(app.tk.call(str(ov.photo),"get",px,py),app.tk.call(str(expected),"get",px,py))
                        self.assertEqual(app.tk.call(str(ov.photo),"transparency","get",px,py),
                                         app.tk.call(str(expected),"transparency","get",px,py))
                self.assertEqual(app.project.edits[m.ref.key]["cells"],{"0:3:3":7})
            finally:
                app.terrain_overlay.clear()
                app.tile_animation.stop()
                app.update_idletasks()
                app.destroy()
