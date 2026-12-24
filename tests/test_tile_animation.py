import unittest
from types import SimpleNamespace
from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd.tile_animation import decode_animations, frame_words


def metadata():
    # One section with six records; tile 1 loops and tile 3 ping-pongs.
    records=[]
    for i in range(6):
        a=(1<<8)|(3<<11)|(1<<15)|((1<<9) if i==3 else 0) if i in (1,3) else 0
        records.append(a.to_bytes(4,"big")+b"\0"*3)
    section=b"\0\x06"+b"".join(records)+b"\0\x20"
    capk=(1).to_bytes(4,"little")+(12).to_bytes(4,"little")+(12+len(section)).to_bytes(4,"little")+section
    constants=bytearray(160)
    constants[0x92]=2
    return {"capk.dat":capk,"field_constant.dat":bytes(constants)}


class AnimatedChipTests(unittest.TestCase):
    def test_native_clock_and_slot_identity(self):
        data=metadata()
        info={"mc_id_slot0":0,"mc_id_slot1":0}
        sheet=(Image.new("RGBA",(256,256)),16)
        anim,issues=decode_animations(SimpleNamespace(get=data.get),info,{0:sheet,1:sheet})
        self.assertEqual(issues,[])
        self.assertEqual(set(anim),{1,3,257,259})
        self.assertEqual([frame_words(anim,t)[1] for t in (0,2,4,6,8)],[1,2,3,1,2])
        self.assertEqual([frame_words(anim,t)[259] for t in (0,2,4,6,8)],[259,260,261,260,259])

    def test_missing_and_truncated_metadata_falls_back(self):
        info={"mc_id_slot0":0,"mc_id_slot1":-1}
        for data in ({}, {"capk.dat":b"x","field_constant.dat":b"x"}):
            anim,issues=decode_animations(SimpleNamespace(get=data.get),info,{})
            self.assertEqual(anim,{})
            self.assertTrue(issues)
        data=metadata()
        data["capk.dat"]=data["capk.dat"][:-1]
        anim,issues=decode_animations(SimpleNamespace(get=data.get),info,{0:(Image.new("RGBA",(256,256)),16)})
        self.assertEqual(anim,{})
        self.assertTrue(issues)


    def test_direct_destroy_cancels_pending_preview_callbacks(self):
        import tkinter as tk
        import tempfile
        from pathlib import Path
        from ffarchitect.gui import App
        with tempfile.TemporaryDirectory() as temp:
            try:
                app=App(workspace_path=Path(temp)/"workspace.json")
            except tk.TclError as exc:
                self.skipTest(str(exc))
            fired=[]
            animation=app.tile_animation
            overlay=app.terrain_overlay
            try:
                app.withdraw()
                animation.pending=app.after(60000,lambda: fired.append("animation"))
                overlay.pending=app.after_idle(lambda: fired.append("overlay"))
                app.destroy()
                self.assertIsNone(animation.pending)
                self.assertIsNone(overlay.pending)
                self.assertEqual(fired,[])
                app.destroy()  # Repeated cleanup should be harmless.
            finally:
                app.destroy()

    def test_preview_changes_pixels_without_editing_base_words(self):
        import tkinter as tk
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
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
            atlas=Image.new("RGBA",(256,256),"black")
            atlas.paste((255,0,0,255),(16,0,32,16))
            atlas.paste((0,255,0,255),(32,0,48,16))
            atlas.save(source/"mc1_0.png")
            app=App(workspace_path=root/"workspace.json")
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.animate_tiles.set(True)
                app.toggle_tile_animation()
                preview=app.tile_animation
                self.assertIn((0,0),preview.cells)
                self.assertTrue(app.palette_canvas.find_withtag("animated-chip"))
                app.after_cancel(preview.pending)
                preview.pending=None
                preview.started=0
                with patch.object(app,"winfo_viewable",return_value=True), patch("ffarchitect.games.ffd.tile_animation.monotonic",return_value=0.075):
                    preview.tick()
                self.assertEqual(app.surface.shown_pixel(0,0),(0,255,0))
                self.assertEqual(app.surface.pixel(0,0),(255,0,0,255))
                self.assertEqual(app.project.effective_tile(app.current,0,0,0),1)
                self.assertEqual(app.project.edits,{})
                self.assertFalse(app.dirty)
                app.animate_tiles.set(False)
                app.toggle_tile_animation()
                self.assertIsNone(preview.pending)
                self.assertEqual(app.surface.shown_pixel(0,0),(255,0,0))
            finally:
                app.tile_animation.stop()
                app.update_idletasks()
                app.destroy()


    def test_dirty_chunks_upload_only_changed_region(self):
        import tkinter as tk
        from unittest.mock import patch, Mock
        from PIL import ImageTk
        from ffarchitect.games.ffd.tile_animation import TileAnimationPreview
        from ffarchitect.core.map_render import upload_region
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            canvas=tk.Canvas(root)
            atlas=Image.new("RGBA",(256,256),"black")
            atlas.paste((255,0,0,255),(16,0,32,16))
            atlas.paste((0,255,0,255),(32,0,48,16))
            from ffarchitect.core.map_surface import ChunkedSurface
            surface=ChunkedSurface(canvas)
            surface.reset(32,32,16,lambda x0,y0,x1,y1:Image.new("RGBA",((x1-x0)*16,(y1-y0)*16),"red"))
            for key in ((0,0),(1,1)):
                surface.realize(key)
            app=SimpleNamespace(current=SimpleNamespace(info={"w":32,"h":32}),
                                animate_tiles=SimpleNamespace(get=lambda:True),
                                tile_px=16, surface=surface,
                                tile_cache={},render_sheets={0:(atlas,16)},canvas=canvas,
                                winfo_viewable=lambda:True,after=Mock(return_value="pending"),
                                animation_note=Mock())
            p=TileAnimationPreview(app)
            # Known clock output is injected to isolate the upload behavior.
            p.animations={1:Mock()}
            p.cells={(0,0):(1,), (20,20):(1,)}
            p.chunks={(0,0):{(0,0)},(1,1):{(20,20)}}
            p.previous={1:2}
            p.dirty={(0,0)}
            with patch("ffarchitect.games.ffd.tile_animation.frame_words",return_value={1:2}), \
                 patch("ffarchitect.core.map_surface.upload_region",wraps=upload_region) as upload:
                p.tick()
                self.assertEqual(upload.call_count,1)
                self.assertEqual(upload.call_args.args[1].size,(256,256))
                self.assertEqual(upload.call_args.args[2:4],(0,0))
                self.assertEqual(surface.shown_pixel(0,0),(0,255,0))
                self.assertEqual(surface.shown_pixel(320,320),(255,0,0))
                upload.reset_mock()
                p.tick()
                upload.assert_not_called()
            self.assertEqual(surface.pixel(0,0),(255,0,0,255))
        finally:
            root.update_idletasks()
            root.destroy()

    def test_region_upload_replaces_transparent_pixels(self):
        import tkinter as tk
        from PIL import ImageTk
        from ffarchitect.core.map_render import upload_region
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            photo=ImageTk.PhotoImage(Image.new("RGBA",(4,4),"red"),master=root)
            upload_region(photo,Image.new("RGBA",(1,1)),2,2,root)
            self.assertTrue(root.tk.getboolean(root.tk.call(str(photo),"transparency","get",2,2)))
            self.assertFalse(root.tk.getboolean(root.tk.call(str(photo),"transparency","get",1,1)))
        finally:
            root.update_idletasks()
            root.destroy()
