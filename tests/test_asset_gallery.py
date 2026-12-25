"""Source image catalogue and formation background/animation binding coverage."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from ffarchitect.games.ffd.asset_gallery import catalogue, choose_asset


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
            project=SimpleNamespace(source=source,own_files=dict)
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
