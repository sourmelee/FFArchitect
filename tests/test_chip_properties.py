import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_project import fixture
from test_tile_animation import metadata
from ffarchitect.games.ffd.chip_properties import chip_records, describe, effective_flags, cell_attribute, ChipInspector, ChipInspection
from ffarchitect.games.ffd.project import MapData


class ChipPropertiesTests(unittest.TestCase):
    def test_records_and_flags(self):
        data=metadata()
        rows=chip_records(data["capk.dat"],0,1)
        self.assertEqual(len(rows),6)
        self.assertEqual(rows[1][0],257)
        self.assertEqual(dict(describe(rows[1],data["field_constant.dat"]))["Animation"],"loop")
        record=list(rows[1])
        record[1]=5
        record[2]=0x100
        values=dict(describe(record,attribute=9))
        self.assertEqual(values["Direction bits (raw)"],"Up: open · Down: closed · Left: open · Right: closed")
        self.assertIn("Water battle background",values["Effective flags"])
        self.assertEqual(effective_flags(record,0),(0x100,"Chip record (zero override)"))
        self.assertIsNone(effective_flags(record,158)[0])
        with self.assertRaises(ValueError):
            chip_records(data["capk.dat"][:-1],0,1)

    def test_cell_effect_uses_second_plane_when_both_exist(self):
        raw=bytearray(30)
        raw[:4]=(26).to_bytes(4,"big")
        raw[12:16]=bytes([99]*4)
        raw[16:20]=bytes([1,9,7,0])
        m=MapData(SimpleNamespace(),bytes(raw),
                  {"w":2,"h":2,"layer_flags":[(1,1,1)]},[4])
        self.assertEqual(cell_attribute(m,0,1,0),9)
        self.assertEqual(cell_attribute(m,0,0,1),7)
        m.info["layer_flags"]=[(1,0,1)]
        self.assertEqual(cell_attribute(m,0,1,0),99)
        m.info["layer_flags"]=[(1,1,0)]
        self.assertIsNone(cell_attribute(m,0,1,0))

    def test_inspector_displays_without_mutating_record(self):
        import tkinter as tk
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        data=metadata()
        record=chip_records(data["capk.dat"],0,0)[1]
        i=ChipInspection(0,0,0,1,record,9,"Layer 0 · (1, 0)")
        window=ChipInspector(root,i,None,data["field_constant.dat"])
        try:
            rows={window.rows.item(k,"values")[0]:window.rows.item(k,"values")[1]
                  for k in window.rows.get_children()}
            self.assertEqual(rows["Flag source"],"Cell attribute override")
            self.assertEqual(rows["Animation"],"loop")
        finally:
            window.destroy()
