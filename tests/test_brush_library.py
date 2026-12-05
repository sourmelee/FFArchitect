import tempfile
import subprocess
import sys
import unittest
from pathlib import Path
from dataclasses import replace
from PIL import Image
from test_project import fixture
from test_tile_animation import metadata
from ffarchitect.tile_brush import TileBrush
from ffarchitect.brush_library import (SavedBrush,metadata_identity,load_library,
    save_library,encode,decode,library_path,library_write_lock)


class BrushLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/"assets"
        self.source.mkdir()
        for name,data in metadata().items():
            (self.source/name).write_bytes(data)
        self.info={"w":4,"h":4,"mc_id_slot0":0,"variant_slot0":0,"mc_id_slot1":0,"variant_slot1":0}
        self.sheets={0:(Image.new("RGBA",(256,256),"red"),16),1:(Image.new("RGBA",(256,256),"blue"),16)}
        b=TileBrush.capture(2,2,[1,257,0,3],self.info,self.sheets)
        self.entry=SavedBrush("Bridge","Structures",b,metadata_identity(self.source,b,self.info))
        self.path=library_path(self.root/"config"/"workspace.json",self.source)

    def test_roundtrip_and_stale_document(self):
        self.assertEqual(load_library(self.path),())
        save_library(self.path,(self.entry,),expected=())
        self.assertEqual(load_library(self.path),(self.entry,))
        with self.assertRaises(ValueError):
            save_library(self.path,(),expected=())
        with self.assertRaises(ValueError):
            save_library(self.path,(self.entry,replace(self.entry,name="bridge")),expected=(self.entry,))
        save_library(self.path,(),expected=(self.entry,))
        self.assertEqual(load_library(self.path),())

    def test_concurrent_writer_refused_and_lock_released(self):
        save_library(self.path,(self.entry,),expected=())
        raw=self.path.read_bytes()
        # A separate interpreter tests the actual platform OS lock, not a mock.
        child=(
            "import sys; from pathlib import Path; "
            "sys.path[:0] = " + repr([str(p) for p in sys.path]) + "; "
            "from ffarchitect.brush_library import library_write_lock\n"
            "try:\n"
            "    with library_write_lock(Path(sys.argv[1])): pass\n"
            "except OSError:\n"
            "    sys.exit(23)\n"
        )
        with library_write_lock(self.path):
            result=subprocess.run([sys.executable,"-c",child,str(self.path)],
                                  capture_output=True,timeout=15)
            self.assertEqual(result.returncode,23,result.stderr.decode(errors="replace"))
            with self.assertRaises(OSError):
                save_library(self.path,(),expected=(self.entry,))
            self.assertEqual(self.path.read_bytes(),raw)
        # Releasing the handle must make the persistent sidecar reusable.
        result=subprocess.run([sys.executable,"-c",child,str(self.path)],
                              capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
        save_library(self.path,(),expected=(self.entry,))
        self.assertEqual(load_library(self.path),())

    def test_failed_replace_releases_lock_and_preserves_library(self):
        from unittest.mock import patch
        save_library(self.path,(self.entry,),expected=())
        raw=self.path.read_bytes()
        with patch("ffarchitect.brush_library.os.replace",side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                save_library(self.path,(),expected=(self.entry,))
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(list(self.path.parent.glob(".brushes-*.tmp")),[])
        save_library(self.path,(),expected=(self.entry,))
        self.assertEqual(load_library(self.path),())

    def test_exact_metadata_and_graphics_match(self):
        self.entry.validate_destination(self.info,self.sheets,self.source)
        with self.assertRaises(ValueError):
            self.entry.validate_destination(dict(self.info,variant_slot0=1),self.sheets,self.source)
        path=self.source/"field_constant.dat"
        raw=path.read_bytes()
        path.write_bytes(raw+b"x")
        with self.assertRaises(ValueError):
            self.entry.validate_destination(self.info,self.sheets,self.source)
        path.write_bytes(raw[:2])
        with self.assertRaises(ValueError):
            self.entry.validate_destination(self.info,self.sheets,self.source)

    def test_invalid_schema_and_corrupt_file_preserved(self):
        for field,value in (("width",True),("words",[0,1,2,512]),("identities",[]),
                            ("metadata",["fake","fake"]),("name","bad\nname")):
            data=encode(self.entry)
            data[field]=value
            with self.assertRaises(ValueError):
                decode(data)
        self.path.parent.mkdir()
        raw=b'{"format":"ffarchitect.brushes/1","format":"bad","brushes":[]}'
        self.path.write_bytes(raw)
        with self.assertRaises(ValueError):
            save_library(self.path,(self.entry,),expected=())
        self.assertEqual(self.path.read_bytes(),raw)

    def test_library_path_protects_source(self):
        with self.assertRaises(ValueError):
            library_path(self.source/"workspace.json",self.source)
        with self.assertRaises(ValueError):
            library_path(self.root/"brushes.json",self.source)


    def test_empty_word_requires_matching_slot_metadata(self):
        b=TileBrush.capture(1,1,[0],self.info,self.sheets)
        entry=SavedBrush("Clear","Terrain",b,metadata_identity(self.source,b,self.info))
        self.assertEqual(b.identities,())
        with self.assertRaises(ValueError):
            entry.validate_destination(dict(self.info,variant_slot0=1),self.sheets,self.source)

    def test_gui_save_reload_stamp_undo_and_delete(self):
        import tkinter as tk
        from types import SimpleNamespace
        from unittest.mock import patch
        from ffarchitect.gui import App
        from ffarchitect.project import Project
        from ffarchitect.android_versions import AndroidAssessment,CORE_OPERATIONS
        try:
            probe=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        probe.update_idletasks()
        probe.destroy()
        source=self.root/"gui-assets"
        fixture(source)
        data=metadata()
        section=data["capk.dat"][12:]
        data["capk.dat"]=(2).to_bytes(4,"little")+(16).to_bytes(4,"little")+(16+len(section)).to_bytes(4,"little")+(16+2*len(section)).to_bytes(4,"little")+section*2
        for key,raw in data.items():
            (source/key).write_bytes(raw)
        Image.new("RGBA",(256,256),"red").save(source/"mc1_0.png")
        workspace=self.root/"gui-config"/"workspace.json"
        assessment=AndroidAssessment("synthetic-test",True,"Synthetic fixture",CORE_OPERATIONS)
        with patch("ffarchitect.project.assess_android",return_value=assessment):
            app=App(workspace_path=workspace)
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.tile_tool.set("Select")
                app.canvas_click(SimpleNamespace(x=8,y=8))
                app.canvas_drag(SimpleNamespace(x=24,y=8))
                app.canvas_release(SimpleNamespace(x=24,y=8))
                app.copy_tile_selection()
                self.assertEqual(app.tile_brush.words,(1,2))
                self.assertIsNotNone(app.brush_metadata)
                with patch("ffarchitect.gui.simpledialog.askstring",side_effect=["Bridge","Structures"]):
                    app.save_current_brush()
                path=library_path(workspace,source)
                saved=load_library(path)
                self.assertEqual(len(saved),1)
                self.assertEqual(saved[0].name,"Bridge")
                self.assertFalse(app.dirty)
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                self.assertIsNone(app.tile_brush)
                with patch("ffarchitect.gui.choose_label",side_effect=lambda parent,title,choices:next(iter(choices))):
                    app.open_brush_library()
                self.assertEqual(app.saved_brush,saved[0])
                # External change must refuse saved placement without history.
                atlas=source/"mc1_0.png"
                Image.new("RGBA",(256,256),"green").save(atlas)
                with patch.object(app,"error") as error:
                    app.stamp_tiles(SimpleNamespace(x=8,y=24))
                    error.assert_called_once()
                self.assertFalse(app.undo_stack)
                Image.new("RGBA",(256,256),"red").save(atlas)
                app.stamp_tiles(SimpleNamespace(x=8,y=24))
                self.assertEqual(len(app.undo_stack),1)
                self.assertEqual([app.project.effective_tile(app.current,0,x,1) for x in (0,1)],[1,2])
                app.undo()
                self.assertEqual(app.project.edits,{})
                with patch("ffarchitect.gui.choose_label",side_effect=lambda parent,title,choices:next(iter(choices))), \
                     patch("ffarchitect.gui.messagebox.askyesno",return_value=True):
                    app.delete_saved_brush()
                self.assertEqual(load_library(path),())
                self.assertEqual(app.tile_brush.words,(1,2))
            finally:
                app.terrain_overlay.clear()
                app.tile_animation.stop()
                app.update_idletasks()
                app.destroy()
