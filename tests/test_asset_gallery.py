"""Source image catalogue and formation background/animation binding coverage."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from ffarchitect.games.ffd.asset_gallery import catalogue, choose_asset
from ffarchitect.games.ffd.formation_browser import FormationBrowser


class AssetGalleryTests(unittest.TestCase):
    def test_catalogue_families_exact_stems_and_deduplication(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            names=("btlbg10_2.dat","btlbg10_2.png","btlbg2_0.png",
                   "fldchr13_0.png","fldchr13_0_1.dat","mon2_1.dat",
                   "sysimg0_0.dat","mon2_1_1.dat","boot_data.dat","btlbgx_0.dat",
                   "btlbg1_0.jpg","btlbg1_0.dat.bak")
            for name in names:
                (root/name).write_bytes(b"not decoded during scan")
            (root/"btlbg4_0.png").mkdir()
            assets=catalogue(root)
            self.assertEqual(len(assets),6)
            backgrounds=catalogue(root,families={"btlbg"})
            self.assertEqual([a.stem for a in backgrounds],["btlbg2_0","btlbg10_2"])
            self.assertEqual(backgrounds[1].formats,("dat","png"))
            self.assertEqual([a.menu for a in catalogue(root,families={"fldchr"})],[False,True])
            with self.assertRaises(ValueError):
                catalogue(root,families={"unknown"})

    def test_gallery_cancel_identity_and_project_change(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)
            (source/"btlbg3_1.png").touch()
            project=SimpleNamespace(source=source)
            app=SimpleNamespace(project=project)
            with patch("ffarchitect.games.ffd.asset_gallery.choose_label",return_value=None):
                self.assertIsNone(choose_asset(None,app))
            def select(parent,title,choices,current,preview):
                self.assertEqual(list(choices.values()),["btlbg3_1"])
                self.assertEqual(choices[current],"btlbg3_1")
                return current
            with patch("ffarchitect.games.ffd.asset_gallery.choose_label",side_effect=select):
                self.assertEqual(choose_asset(None,app,current="btlbg3_1"),"btlbg3_1")
            def change_project(parent,title,choices,current,preview):
                app.project=object()
                return next(iter(choices))
            with patch("ffarchitect.games.ffd.asset_gallery.choose_label",side_effect=change_project):
                with self.assertRaisesRegex(ValueError,"Project changed"):
                    choose_asset(None,app)

    def test_formation_background_does_not_change_member_geometry(self):
        import tkinter as tk
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        browser=None
        try:
            app=SimpleNamespace(project=SimpleNamespace(annotations={}),
                context=SimpleNamespace(rows=lambda _:[SimpleNamespace(id=1,name="Goblin")]),
                graphics=SimpleNamespace(database=lambda *_:(Image.new("RGBA",(64,64),"red"),"Sheet"),
                                         image=lambda _:Image.new("RGBA",(240,184),"blue")))
            record={"enemies":[{"enemy_id":1,"x":-40,"y":20,"flags":0}],
                    "battle_script":8,"no_escape":0,"entries":[]}
            browser=FormationBrowser(root,app,{"Test [0:0]":(0,0,record)})
            browser.layout_mode.set("Native coordinates")
            browser.draw_layout()
            positions=list(browser.layout_members)
            with patch("ffarchitect.games.ffd.formation_browser.choose_asset",return_value="btlbg1_0"):
                browser.choose_background()
            self.assertEqual(browser.background_stem,"btlbg1_0")
            self.assertTrue(browser.canvas.find_withtag("background-reference"))
            self.assertEqual(browser.layout_members,positions)
            self.assertIsNone(browser.draft)
            browser.clear_background()
            self.assertFalse(browser.canvas.find_withtag("background-reference"))
            self.assertEqual(browser.layout_members,positions)
        finally:
            if browser is not None:
                browser.destroy()
            root.update_idletasks()
            root.destroy()
