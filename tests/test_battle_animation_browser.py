"""Synthetic archive and grouped database navigation regressions."""
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from ffd.effects.archive import AnmRecord
from ffarchitect.battle_animation_browser import BattleArchive, sequence_keys, key_parts, render_key, BattleAnimationBrowser, timeline_key, timeline_extent
from ffd.effects.anime import AnimeData
from ffarchitect.graphics import Graphics
from ffarchitect.database import DatabaseBrowser, TABLE_GROUPS


def pack(entries):
    start=4*(len(entries)+2)
    offsets=[]
    body=b""
    for entry in entries:
        offsets.append(start+len(body))
        body+=entry
    return struct.pack(f"<{len(entries)+2}i",len(entries),*offsets,start+len(body))+body


def fixture():
    r=AnmRecord(n_anims=1,bindings=[(0,0)],sprites=[[0,0,0,2,2]],
                anims=[[2,0,0,0]],keys=[[3,1,0],[6,1,1]],
                parts=[[0,-2,-1,0,0,0,b"\xff"*4,0.0],
                       [0,4,5,0,0,1,b"\xff"*4,0.0]])
    return pack([pack([r.build()]),pack([r.build()])])


class BattleAnimationBrowserTests(unittest.TestCase):
    def test_archive_key_inspection_and_render(self):
        archive=BattleArchive(fixture())
        self.assertEqual(len(archive.banks)-1,2)
        r=archive.record(1,0)
        self.assertEqual(sequence_keys(r,0),(0,1))
        self.assertEqual(key_parts(r,1)[0],6)
        sheet=Image.new("RGBA",(2,2),"red")
        sheet.putpixel((0,0),(0,255,0,255))
        image,origin=render_key(Graphics(None),r,1,sheet)
        self.assertEqual(origin,(4,5))
        self.assertEqual(image.getpixel((1,0)),(0,255,0,255))
        with self.assertRaises(ValueError):
            archive.record(2,0)
        with self.assertRaises(ValueError):
            BattleArchive(b"\x00")
        r.parts[1][5]=7
        with self.assertRaises(ValueError):
            render_key(Graphics(None),r,1,sheet)
        r.anims[0][0]=9999
        with self.assertRaises(ValueError):
            sequence_keys(r,0)

    def test_native_timing_loop_and_final_hold(self):
        r=AnmRecord(n_anims=1,bindings=[(0,0)],sprites=[[0,0,0,2,2]],
                    anims=[[3,0,1,0]],loops=[[2,5,7]],keys=[[3,0,0],[3,0,0],[3,0,0]])
        raw=r.build()
        model=AnimeData(raw)
        expected={0:(0,0),2:(0,2),3:(1,3),5:(0,2),7:(1,4),8:(2,8),20:(2,20)}
        for tick,value in expected.items():
            self.assertEqual(timeline_key(model,r,0,tick),value)
        self.assertEqual(timeline_extent(r,0),9)
        with self.assertRaises(ValueError):
            timeline_key(model,r,0,-1)

    def test_gui_archive_navigation(self):
        import tkinter as tk
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        browser=None
        try:
            assets=SimpleNamespace(get=lambda _:fixture(),image=lambda _:Image.new("RGBA",(2,2),"red"))
            app=SimpleNamespace(assets=assets,graphics=Graphics(assets),project=object())
            browser=BattleAnimationBrowser(root,app)
            browser.bank_value.set("1")
            browser.select_bank()
            self.assertEqual(browser.key_indices,(0,1))
            browser.keys.selection_clear(0,"end")
            browser.keys.selection_set(1)
            browser.sheet.set("mon1_0")
            browser.show_key()
            self.assertIn("native top-left offset (4, 5)",browser.preview_note.get())
            self.assertIn("duration 6",browser.details.get("1.0","end"))
            browser.seek(3)
            self.assertEqual(browser.keys.curselection(),(1,))
            self.assertIn("native loop frame 3",browser.frame_note.get())
            browser.play()
            self.assertIsNotNone(browser.play_job)
            browser.pause()
            self.assertIsNone(browser.play_job)
            browser.play()
            browser.select_bank()
            self.assertIsNone(browser.play_job)
            browser.play()
            browser.destroy()
            self.assertIsNone(browser.play_job)
            browser=None
        finally:
            if browser is not None:
                browser.destroy()
            root.update_idletasks()
            root.destroy()

    def test_grouped_database_navigation(self):
        import tkinter as tk
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        browser=None
        try:
            root.assets=SimpleNamespace(get=lambda _:None)
            root.context=SimpleNamespace(rows=lambda _:[])
            root.character_names=[]
            root.project=object()
            root.set_text=lambda *_:None
            root.database_edit_windows=[]
            browser=DatabaseBrowser(root)
            self.assertEqual(tuple(browser.groups),("Characters","Equipment","Skills","Battles"))
            for key in ("jobs","items","magic","monsters","formations","animations","effects"):
                browser.select_section(key)
                container,tabs=browser.groups[browser.section_groups[key]]
                frame=browser.views[key]["frame"] if key in browser.views else browser.battle_tools[key]
                self.assertEqual(browser.notebook.select(),str(container))
                self.assertEqual(tabs.select(),str(frame))
            self.assertEqual(set(browser.views),{key for _,tables in TABLE_GROUPS for key,_ in tables})
        finally:
            if browser is not None:
                browser.destroy()
            root.update_idletasks()
            root.destroy()
