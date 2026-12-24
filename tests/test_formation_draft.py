"""Source-bound formation draft regressions; no native write operations."""
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from ffd.formats.form_bin import parse_form_bin_android
from ffarchitect.games.ffd.formation_draft import FormationDraft, drag_coordinates
from ffarchitect.games.ffd.formation_browser import FormationBrowser


def formation_fixture():
    header = bytearray(68)
    struct.pack_into("<I",header,4,68)
    record = bytes([1,0,8,2]) + struct.pack(">hhhB",1,-40,20,3) + struct.pack(">hhhB",2,40,-20,4) + bytes([0])
    return bytes(header)+bytes([0,2])+record


class FormationDraftTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name)
        self.raw = formation_fixture()
        self.path = self.source/"form.bin"
        self.path.write_bytes(self.raw)
        self.record = parse_form_bin_android(self.raw)[0][0]

    def test_source_checked_immutable_edit_and_validation(self):
        draft = FormationDraft.capture(self.source,0,0,self.record)
        self.assertFalse(draft.changed)
        updated = draft.change(0,x=100,y=-99,enemy_id=2,available_ids={1,2})
        self.assertTrue(updated.changed)
        self.assertEqual(updated.members[0].as_record(),{"enemy_id":2,"x":100,"y":-99,"flags":3})
        self.assertEqual(draft.members[0].x,-40)
        self.assertEqual(updated.members[1],draft.members[1])
        self.assertEqual(updated.original,draft.original)
        for index,x,y,enemy in ((-1,0,0,1),(2,0,0,1),(0,32768,0,1),
                                 (0,0,-32769,1),(0,True,0,1),(0,0,0,99)):
            with self.assertRaises(ValueError):
                draft.change(index,x=x,y=y,enemy_id=enemy,available_ids={1,2})
        self.assertEqual(self.path.read_bytes(),self.raw)
        updated.verify_source(self.source)
        self.path.write_bytes(self.raw+b"x")
        with self.assertRaises(ValueError):
            updated.verify_source(self.source)

    def test_drag_conversion(self):
        self.assertEqual(drag_coordinates(-40,20,20,-10,2),(-30,15))
        self.assertEqual(drag_coordinates(-40,20,5,10,0.5),(-30,40))
        with self.assertRaises(ValueError):
            drag_coordinates(0,0,1,1,0)

    def test_gui_drag_numeric_undo_and_stale_rejection(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        rows = [SimpleNamespace(id=1,name="Goblin"),SimpleNamespace(id=2,name="Dragon")]
        app = SimpleNamespace(project=SimpleNamespace(source=self.source,annotations={}),
                              context=SimpleNamespace(rows=lambda _:rows),
                              graphics=SimpleNamespace(database=lambda *_:(Image.new("RGBA",(64,64),"red"),"Sheet")))
        browser = None
        try:
            browser = FormationBrowser(root,app,{"Test [0:0]":(0,0,self.record)})
            browser.start_draft()
            self.assertFalse(browser.draft.changed)
            self.assertEqual(browser.layout_mode.get(),"Native coordinates")
            browser.select_member_at(SimpleNamespace(x=170,y=135))
            browser.drag_preview(SimpleNamespace(x=180,y=125))
            self.assertTrue(browser.canvas.find_withtag("drag-preview"))
            browser.finish_drag(SimpleNamespace(x=180,y=125))
            self.assertEqual((browser.draft.members[0].x,browser.draft.members[0].y),(-30,10))
            self.assertEqual(len(browser.draft_undo),1)
            browser.undo_draft()
            self.assertFalse(browser.draft.changed)
            browser.redo_draft()
            self.assertTrue(browser.draft.changed)
            with patch("ffarchitect.games.ffd.formation_browser.simpledialog.askinteger",side_effect=[2,10,20]):
                browser.edit_member()
            self.assertEqual(browser.draft.members[0].as_record(),{"enemy_id":2,"x":10,"y":20,"flags":3})
            browser.validate_draft_preview()
            self.assertIn("In-memory validation passed: 1 changed member(s)",browser.draft_note.get())
            self.assertIn("No file written",browser.draft_note.get())
            self.assertEqual(self.path.read_bytes(),self.raw)
            self.path.write_bytes(self.raw+b"x")
            before = browser.draft
            with patch.object(browser,"draft_error") as error:
                browser.undo_draft()
                error.assert_called_once()
            self.assertEqual(browser.draft,before)
            with patch("ffarchitect.games.ffd.formation_browser.messagebox.askyesno",return_value=False):
                browser.discard_draft()
            self.assertEqual(browser.draft,before)
            with patch("ffarchitect.games.ffd.formation_browser.messagebox.askyesno",return_value=True):
                browser.discard_draft()
            self.assertIsNone(browser.draft)
            self.assertEqual(self.path.read_bytes(),self.raw+b"x")
        finally:
            if browser is not None and browser.winfo_exists():
                browser.destroy()
            root.update_idletasks()
            root.destroy()
