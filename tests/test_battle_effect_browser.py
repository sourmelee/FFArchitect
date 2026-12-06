"""Synthetic battle-effect archive and timeline inspection tests."""
import struct
import unittest
from types import SimpleNamespace
from ffd.effects.archive import EfcRecord
from ffarchitect.battle_animation_browser import BattleArchive
from ffarchitect.battle_effect_browser import read_effect, layer_tracks, track_keys, value_bytes, BattleEffectBrowser
from test_battle_animation_browser import pack


def effect_fixture():
    record=EfcRecord(duration=20,layers=[[0,1,0,0,2,0,0,0]],
        tracks=[[99,2,0,0,0],[88,2,2,1,0]],
        keys=[[0,0,0],[10,1,1],[0,0,0],[15,1,1]],
        loops=[[0,10,15]],
        values={6:bytes(24)+bytes([1])*24,13:bytes(4)+bytes([2])*4})
    return pack([pack([record.build()])])


class BattleEffectBrowserTests(unittest.TestCase):
    def test_native_channel_ordinal_and_values(self):
        archive=BattleArchive(effect_fixture())
        record=read_effect(archive,0,0)
        self.assertEqual(record.duration,20)
        self.assertEqual(layer_tracks(record,0),(0,1))
        self.assertEqual(track_keys(record,1),(2,3))
        self.assertEqual(value_bytes(record,0,0,1),(6,bytes([1])*24))
        self.assertEqual(value_bytes(record,0,1,3),(13,bytes([2])*4))
        with self.assertRaises(ValueError):
            value_bytes(record,0,1,1)
        record.keys[3][2]=100
        with self.assertRaises(ValueError):
            value_bytes(record,0,1,3)
        record.layers[0][4]=9999
        with self.assertRaises(ValueError):
            layer_tracks(record,0)
        with self.assertRaises(ValueError):
            read_effect(BattleArchive(pack([pack([b"short"])])),0,0)

    def test_gui_timeline_navigation(self):
        import tkinter as tk
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        browser=None
        try:
            app=SimpleNamespace(assets=SimpleNamespace(get=lambda _:effect_fixture()))
            browser=BattleEffectBrowser(root,app)
            self.assertIn("20",browser.note.get())
            browser.lists[1].selection_clear(0,"end")
            browser.lists[1].selection_set(1)
            browser.select_track()
            self.assertEqual(browser.key_indices,(2,3))
            browser.lists[2].selection_clear(0,"end")
            browser.lists[2].selection_set(1)
            browser.select_key()
            self.assertIn("frame 15",browser.detail.get())
            self.assertIn("linear",browser.detail.get())
            self.assertIn("Value section 13",browser.detail.get())
            root.update_idletasks()
            self.assertEqual(len(browser.timeline_points()),2)
        finally:
            if browser is not None:
                browser.destroy()
            root.update_idletasks()
            root.destroy()
