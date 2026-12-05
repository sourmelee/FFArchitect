import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_project import fixture
from ffarchitect.formation_browser import layout_points, FormationBrowser
from ffarchitect.catalogs import formation_catalogue


class FormationBrowserTests(unittest.TestCase):
    def test_native_coordinate_layout(self):
        self.assertEqual(layout_points([]), [])
        self.assertEqual(layout_points([{"x": -10, "y": 45}]), [(210, 115)])
        self.assertEqual(layout_points([{"x": -10, "y": -10}, {"x": 10, "y": 10}]),
                         [(119, 24), (301, 206)])

    def test_bank_identity(self):
        app = SimpleNamespace(project=SimpleNamespace(annotations={}),
                              assets=SimpleNamespace(get=lambda _: b"fixture"),
                              context=SimpleNamespace(rows=lambda _: [SimpleNamespace(id=1, name="Goblin")]))
        record = {"enemies": [{"enemy_id": 1, "x": -3, "y": 4, "flags": 0}],
                  "battle_script": 8, "no_escape": 1, "entries": []}
        with patch("ffd.formats.form_bin.parse_form_bin_android", return_value={0: {7: record}, 1: {7: record}}):
            self.assertEqual(set(formation_catalogue(app)), {"Goblin [0:7]", "Goblin [1:7]"})
            self.assertEqual(formation_catalogue(app, 1), {"Goblin [1:7]": (1, 7, record)})

    def test_search_and_selection(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        app = SimpleNamespace(project=SimpleNamespace(annotations={}), context=SimpleNamespace(rows=lambda _: []))
        record = {"enemies": [{"enemy_id": 1, "x": 0, "y": 0, "flags": 2}],
                  "battle_script": 8, "no_escape": 1, "entries": []}
        browser = FormationBrowser(root, app, {"Goblin [0:7]": (0, 7, record),
                                               "Goblin [1:7]": (1, 7, record)}, select=True)
        try:
            browser.query.set("1:7")
            self.assertEqual(browser.selected(), "Goblin [1:7]")
            self.assertIn("Auto-battle off flag: 1", browser.detail.cget("text"))
            self.assertEqual(len(browser.members.get_children()), 1)
            browser.accept()
            self.assertEqual(browser.result, "Goblin [1:7]")
        finally:
            if browser.winfo_exists():
                browser.destroy()
