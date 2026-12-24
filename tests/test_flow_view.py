import unittest

from test_project import fixture
from ffarchitect.games.ffd.flow_view import changed_edges, explicit_edges, call_summary, FlowDialog


class FlowViewTests(unittest.TestCase):
    def test_only_explicit_edges_and_invalid_targets(self):
        packets = [b"\x3f\x00\x02", b"\x3f\xff\xff", b"\x3f\x00\x00",
                   b"\x3f\x00\x03", b"\x66\x00\x03\x00\x02\x00\x04", b"\xff", b""]
        edges = explicit_edges(packets)
        self.assertEqual([(e.source,e.destination,e.valid) for e in edges],
                         [(0,2,True),(1,-1,False),(2,0,True),(3,3,True)])
        self.assertIn("event bank-2 variable 2", call_summary(packets[4]))
        self.assertIn("start block bank-2 variable 4", call_summary(packets[4]))
        self.assertIn("unresolved", call_summary(packets[4]))
        self.assertEqual(call_summary(b"\x66"), "Unrecognized call layout")

    def test_end_of_script_and_draft_preview_edges(self):
        packets = [b"\x3f\x00\x02", b"\x57"]
        edge = explicit_edges(packets)[0]
        self.assertTrue(edge.valid and edge.ends)
        draft = [b"\x3f\x00\x01", b"\x57"]
        removed, added = changed_edges(draft, (0, packets[0]))
        self.assertEqual([(e.destination, e.ends) for e in removed], [(2, True)])
        self.assertEqual([e.destination for e in added], [1])
        self.assertEqual(changed_edges(draft, None), ((), ()))

    def test_preview_dialog_draws_previous_destination(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        dialog = FlowDialog(root, [b"\x3f\x00\x01", b"\x57"], 0, preview=(0, b"\x3f\x00\x02"))
        try:
            self.assertIn("draft not applied", dialog.title())
            texts = [dialog.canvas.itemcget(i, "text") for i in dialog.canvas.find_all()
                     if dialog.canvas.type(i) == "text"]
            self.assertIn("was → 2", texts)
        finally:
            dialog.destroy()

    def test_paginated_navigation_and_selection(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        packets = [b"\x3f\x00\x19"] + [b"\xff"]*24 + [b"\x3f\x00\x00", b"\x3f\xff\xff"]
        dialog = FlowDialog(root, packets, 0)
        try:
            self.assertEqual(dialog.selected,0)
            self.assertEqual(dialog.range(),(0,24))
            ref = next(iter(dialog.ref_targets))
            dialog.refs.selection_set(ref)
            dialog.follow_reference()
            self.assertEqual(dialog.selected,25)
            self.assertEqual(dialog.range(),(24,27))
            self.assertEqual(set(dialog.ref_targets.values()),{0})
            dialog.locate(26)
            self.assertEqual(dialog.ref_targets,{})
            dialog.accept()
            self.assertEqual(dialog.result,26)
        finally:
            if dialog.winfo_exists():
                dialog.destroy()
