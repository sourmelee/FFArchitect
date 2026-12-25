"""Multilayer structure clipboard and atomic placement regressions."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_project import fixture
from test_tile_animation import metadata
from dataclasses import replace
from ffarchitect.games.ffd.structure_library import (SavedStructure, structure_path, load_structures, save_structures, encode, decode,
    relabel_structure, merge_structures, read_structure_document, export_structures, validate_cross_map, map_layout_identity)
from ffarchitect.games.ffd.brush_preview import structure_thumbnail
from PIL import Image
from ffarchitect.core.tile_brush import LayerBrush


class MultilayerBrushTests(unittest.TestCase):
    def test_cross_map_layout_matches_and_rejects_unknown_roles(self):
        from ffarchitect.games.ffd.project import Project, digest
        from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "assets"
            original = fixture(source, extra_layers=((4,5,7,8),))
            # Two actual indexed chunks, with different tile words and map names.
            other = bytearray(original)
            other[6:8] = b"\x00\x01"
            other[40:42] = b"\x03\x00"
            index = bytes(4) + bytes([1,1,2,1,2,7]) + len(original).to_bytes(2,"big") + bytes([8]) + len(other).to_bytes(2,"big")
            (source/"mpkh0.dat").write_bytes(index)
            (source/"mpk0_0.dat").write_bytes(original+other)
            assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS)
            with patch("ffarchitect.games.ffd.project.assess_android", return_value=assessment):
                project = Project(source)
                a, b = project.map("0:0:7"), project.map("0:0:8")
                entry = SimpleNamespace(context=(a.ref.key,digest(a.raw),a.ref.index_hash),
                                        brush=SimpleNamespace(planes=((0,None),(1,None))))
                validate_cross_map(entry,a,b)
                for offset in (12, 29, 32, 35, 40+16+6+4+10):
                    changed=bytearray(b.raw)
                    changed[offset] ^= 1
                    with self.assertRaises(ValueError):
                        validate_cross_map(entry,a,replace(b,raw=bytes(changed)))
                for offset in (27,28):
                    changed=bytearray(b.raw)
                    changed[offset]=1
                    with self.assertRaisesRegex(ValueError,"attribute or effect"):
                        map_layout_identity(replace(b,raw=bytes(changed)))
                with self.assertRaises(ValueError):
                    validate_cross_map(entry,replace(a,raw=a.raw+b"x",source=a.raw+b"x"),b)
                with self.assertRaises(ValueError):
                    validate_cross_map(entry,a,replace(b,offsets=[b.offsets[0],None]))

    def test_exact_layer_indices_mirror_and_skip_empty(self):
        info = {"w": 4, "h": 4, "mc_id_slot0": 1, "variant_slot0": 0}
        sheets = {0: (Image.new("RGBA", (256, 256)), 16)}
        brush = LayerBrush.capture(2, 1, [(0, (1, 2)), (2, (0, 3))], info, sheets)
        self.assertEqual(brush.changes(1, 2, info, sheets, [1, None, 2],
                                       lambda _: True, mirror_x=True, skip_empty=True),
                         [(0, 1, 2, 2), (0, 2, 2, 1), (2, 1, 2, 3)])
        for offsets, visible in (([1, None, None], lambda _: True),
                                 ([1, None, 2], lambda layer: layer == 0)):
            with self.assertRaises(ValueError):
                brush.changes(1, 2, info, sheets, offsets, visible)
        with self.assertRaises(ValueError):
            brush.changes(3, 0, info, sheets, [1, None, 2], lambda _: True)
        with self.assertRaises(ValueError):
            LayerBrush.capture(64, 64, [(0, (1,)*4096), (1, (2,)*4096)], info, sheets)

    def test_structure_library_roundtrip_and_composite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "assets"
            source.mkdir()
            for name, raw in metadata().items():
                (source / name).write_bytes(raw)
            info = {"w": 4, "h": 4, "mc_id_slot0": 0, "variant_slot0": 0,
                    "mc_id_slot1": 0, "variant_slot1": 0}
            sheets = {0: (Image.new("RGBA", (256,256), "red"), 16),
                      1: (Image.new("RGBA", (256,256), "blue"), 16)}
            brush = LayerBrush.capture(2, 1, [(0, (1, 1)), (1, (257, 0))], info, sheets)
            context = ("0:0:7", "a"*64, "b"*64)
            entry = SavedStructure.capture("Gate", "Town", brush, context, source, info)
            path = structure_path(root/"config"/"workspace.json", source)
            save_structures(path, (entry,), expected=())
            self.assertEqual(load_structures(path), (entry,))
            entry.validate_destination(context, info, sheets, source, [1, 2])
            image = structure_thumbnail(brush, info, sheets)
            self.assertEqual(image.getpixel((30,48)), (0,0,255,255))
            self.assertEqual(image.getpixel((58,48)), (255,0,0,255))
            with self.assertRaises(ValueError):
                entry.validate_destination(("0:0:8", *context[1:]), info, sheets, source, [1,2])
            with self.assertRaises(ValueError):
                entry.validate_destination(context, info, sheets, source, [1,None])
            with self.assertRaises(ValueError):
                save_structures(path, (), expected=())
            with self.assertRaises(ValueError):
                save_structures(path, (entry,replace(entry,name="gate")), expected=(entry,))
            bad = encode(entry)
            bad["planes"][1]["layer"] = 0
            with self.assertRaises(ValueError):
                decode(bad)
            self.assertEqual(load_structures(path), (entry,))
            entries, renamed = relabel_structure((entry,), entry, "Town gate", "Buildings")
            self.assertEqual((renamed.brush, renamed.context, renamed.metadata),
                             (entry.brush, entry.context, entry.metadata))
            entries, copied = relabel_structure(entries, renamed, "Gate copy", "Buildings", duplicate=True)
            self.assertEqual(entries, (renamed, copied))
            self.assertEqual(copied.brush, entry.brush)
            with self.assertRaises(ValueError):
                relabel_structure(entries, renamed, "GATE COPY", "buildings")
            output = root / "export.ffstructure"
            workspace = root / "config" / "workspace.json"
            export_structures(output, entries, source=source, workspace=workspace)
            self.assertEqual(read_structure_document(output), entries)
            raw = output.read_bytes()
            with self.assertRaises(FileExistsError):
                export_structures(output, (entry,), source=source, workspace=workspace)
            self.assertEqual(output.read_bytes(), raw)
            self.assertEqual(merge_structures((renamed,), entries), (entries, 1, 1))
            with self.assertRaises(ValueError):
                merge_structures((renamed,), (replace(renamed, context=("0:0:8", *context[1:])),))
            with self.assertRaises(ValueError):
                export_structures(source/"bad.ffstructure", entries, source=source, workspace=workspace)
            with patch("os.link", side_effect=OSError("test failure")):
                with self.assertRaises(OSError):
                    export_structures(root/"failed.ffstructure", entries, source=source, workspace=workspace)
            self.assertFalse((root/"failed.ffstructure").exists())
            self.assertEqual(list(root.glob(".structure-export-*.tmp")), [])
            with self.assertRaises(FileNotFoundError):
                read_structure_document(root/"missing.ffstructure")

    def test_gui_structure_stamp_hidden_layer_and_undo_redo(self):
        import tkinter as tk
        from ffarchitect.gui import App
        from ffarchitect.games.ffd.project import Project
        from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "assets"
            original = fixture(source, extra_layers=((4, 5, 7, 8),))
            other = bytearray(original)
            other[6:8] = b"\x00\x01"
            (source/"mpkh0.dat").write_bytes(bytes(4)+bytes([1,1,2,1,2,7])+len(original).to_bytes(2,"big")+bytes([8])+len(other).to_bytes(2,"big"))
            (source/"mpk0_0.dat").write_bytes(original+other)
            data = metadata()
            section = data["capk.dat"][12:]
            data["capk.dat"] = (2).to_bytes(4,"little") + (16).to_bytes(4,"little") + (16+len(section)).to_bytes(4,"little") + (16+2*len(section)).to_bytes(4,"little") + section*2
            for name, raw in data.items():
                (source / name).write_bytes(raw)
            atlas = source / "mc1_0.png"
            Image.new("RGBA", (256, 256), "red").save(atlas)
            assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS)
            with patch("ffarchitect.games.ffd.project.assess_android", return_value=assessment):
                try:
                    app = App(workspace_path=root/"config"/"workspace.json")
                except tk.TclError as exc:
                    self.skipTest(str(exc))
                try:
                    app.withdraw()
                    app.set_project(Project(source))
                    app.maps.selection_set(0)
                    app.select_map()
                    app.tile_tool.set("Select")
                    app.canvas_click(SimpleNamespace(x=8, y=8))
                    app.canvas_drag(SimpleNamespace(x=24, y=8))
                    app.canvas_release(SimpleNamespace(x=24, y=8))
                    app.copy_visible_layers()
                    self.assertIsInstance(app.tile_brush, LayerBrush)
                    self.assertEqual([p.words for _, p in app.tile_brush.planes], [(1,2),(4,5)])
                    self.assertFalse(app.dirty)
                    self.assertIsNotNone(app.saved_structure)
                    with patch("tkinter.simpledialog.askstring", side_effect=["Town gate","Town"]):
                        app.save_current_brush()
                    path = structure_path(app.workspace_path, source)
                    entries = load_structures(path)
                    self.assertEqual(len(entries),1)
                    self.assertEqual(entries[0].name,"Town gate")
                    app.set_project(Project(source))
                    app.maps.selection_set(0)
                    app.select_map()
                    self.assertIsNone(app.tile_brush)
                    def choose(parent, title, choices, **kwargs):
                        key = next(iter(choices))
                        photo = kwargs["preview"](choices[key])
                        self.assertEqual((photo.width(),photo.height()),(96,96))
                        return key
                    with patch("ffarchitect.core.pickers.choose_label", side_effect=choose):
                        app.open_structure_library()
                    self.assertEqual(app.saved_structure, entries[0])
                    self.assertFalse(app.dirty)
                    with patch("ffarchitect.core.pickers.choose_label", side_effect=choose), patch("tkinter.simpledialog.askstring", side_effect=["Renamed gate","Buildings"]):
                        app.rename_saved_structure()
                    renamed = load_structures(path)[0]
                    self.assertEqual(app.saved_structure, renamed)
                    with patch("ffarchitect.core.pickers.choose_label", side_effect=choose), patch("tkinter.simpledialog.askstring", side_effect=["Gate copy","Buildings"]):
                        app.duplicate_saved_structure()
                    entries = load_structures(path)
                    self.assertEqual(len(entries),2)
                    self.assertEqual(app.saved_structure,renamed)
                    output = root/"export.ffstructure"
                    with patch("tkinter.messagebox.askyesnocancel", return_value=True), patch("tkinter.filedialog.asksaveasfilename", return_value=str(output)):
                        app.export_saved_structures()
                    self.assertEqual(read_structure_document(output),entries)
                    save_structures(path,(),expected=entries)
                    with patch("tkinter.filedialog.askopenfilename",return_value=str(output)), patch("tkinter.messagebox.askyesno",return_value=True):
                        app.import_saved_structures()
                    self.assertEqual(load_structures(path),entries)
                    self.assertFalse(app.dirty)
                    self.assertFalse(app.undo_stack)
                    # Copied on this map with a mark, stamped on the other one: tiles and mark, one step of Undo.
                    app.project.set_marks("0:0:7", 0, [(0, 0, 6)])
                    app.current = app.project.map("0:0:7")
                    app.tile_tool.set("Select")
                    app.canvas_click(SimpleNamespace(x=8, y=8))
                    app.canvas_drag(SimpleNamespace(x=24, y=8))
                    app.canvas_release(SimpleNamespace(x=24, y=8))
                    app.copy_visible_layers()
                    app.open_map("0:0:8")
                    app.stamp_tiles(SimpleNamespace(x=8, y=24))
                    there = app.project.map("0:0:8")
                    self.assertEqual((app.project.effective_tile(there, 1, 1, 1), app.project.mark(there, 0, 0, 1)), (5, 6))
                    app.undo()
                    self.assertNotIn("0:0:8", app.project.edits)
                    app.redo()
                    self.assertEqual(app.project.edits["0:0:8"]["marks"], {"0:0:1": 6})
                    app.undo()
                    app.project.set_marks("0:0:7", 0, [(0, 0, 0)])
                    app.open_map("0:0:7")
                    app.undo_stack.clear()
                    app.redo_stack.clear()
                    app.hidden_layers.add(1)
                    with patch.object(app, "error") as error:
                        app.stamp_tiles(SimpleNamespace(x=8, y=24))
                        error.assert_called_once()
                    self.assertFalse(app.undo_stack)
                    app.hidden_layers.clear()
                    Image.new("RGBA", (256,256), "green").save(atlas)
                    with patch.object(app,"error") as error:
                        app.stamp_tiles(SimpleNamespace(x=8,y=24))
                        error.assert_called_once()
                    self.assertFalse(app.project.edits)
                    Image.new("RGBA", (256,256), "red").save(atlas)
                    app.stamp_tiles(SimpleNamespace(x=8,y=24))
                    self.assertEqual(len(app.undo_stack),1)
                    def row(layer):
                        return [app.project.effective_tile(app.current,layer,x,1) for x in (0,1)]
                    self.assertEqual((row(0),row(1)),([1,2],[4,5]))
                    app.undo()
                    self.assertEqual((row(0),row(1)),([3,4],[7,8]))
                    self.assertFalse(app.dirty)
                    app.redo()
                    self.assertEqual((row(0),row(1)),([1,2],[4,5]))
                    self.assertEqual((source/"mpk0_0.dat").read_bytes(),original+other)
                    app.maps.selection_clear(0,"end")
                    app.maps.selection_set(1)
                    app.select_map()
                    self.assertEqual(app.current.ref.key,"0:0:8")
                    before = app.layer_brush_source
                    with patch("ffarchitect.core.pickers.choose_label",side_effect=choose), patch("tkinter.messagebox.askyesno",return_value=False):
                        app.open_structure_library()
                    self.assertEqual(app.layer_brush_source,before)
                    with patch("ffarchitect.core.pickers.choose_label",side_effect=choose), patch("tkinter.messagebox.askyesno",return_value=True):
                        app.open_structure_library()
                    self.assertEqual(app.layer_brush_source[0],"0:0:8")
                    self.assertEqual(app.saved_structure.context[0],"0:0:7")
                    app.stamp_tiles(SimpleNamespace(x=8,y=24))
                    self.assertEqual((row(0),row(1)),([1,2],[4,5]))
                    app.undo()
                    self.assertEqual((row(0),row(1)),([3,4],[7,8]))
                    self.assertEqual((source/"mpk0_0.dat").read_bytes(),original+other)
                    with patch("ffarchitect.core.pickers.choose_label", side_effect=choose), patch("tkinter.messagebox.askyesno", return_value=True):
                        app.delete_saved_structure()
                    self.assertEqual(load_structures(path),(entries[1],))
                    self.assertEqual(app.saved_structure,entries[0])
                finally:
                    app.destroy()
