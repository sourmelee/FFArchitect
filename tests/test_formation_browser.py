import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_project import fixture
from ffarchitect.games.ffd.formation_browser import layout_points, native_points, FormationBrowser
from PIL import Image
from ffarchitect.games.ffd.catalogs import formation_catalogue


class FormationBrowserTests(unittest.TestCase):
    def test_native_coordinate_layout(self):
        self.assertEqual(layout_points([]), [])
        self.assertEqual(layout_points([{"x": -10, "y": 45}]), [(210, 115)])
        self.assertEqual(layout_points([{"x": -10, "y": -10}, {"x": 10, "y": 10}]),
                         [(119, 24), (301, 206)])

    def test_fixed_native_coordinate_layout(self):
        enemies = [{"x": -10,"y": 45},{"x": 20,"y": -10}]
        self.assertEqual(native_points(enemies),[(200,160),(230,105)])
        self.assertEqual(native_points(enemies,scale=2),[(190,205),(250,95)])
        self.assertEqual(native_points([{"x": 32767,"y": -32768}]),[(32977,-32653)])
        with self.assertRaises(ValueError):
            native_points(enemies,scale=0)

    def test_graphical_layout_selection_and_missing_assets(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        row = SimpleNamespace(id=1,name="Goblin")
        preview = Image.new("RGBA",(192,96),"red")
        graphics = SimpleNamespace(database=lambda *_:(preview,"Source monster sheet"))
        app = SimpleNamespace(project=SimpleNamespace(annotations={}),
                              context=SimpleNamespace(rows=lambda _:[row]),graphics=graphics)
        record = {"enemies":[{"enemy_id":1,"x":-40,"y":20,"flags":0},
                             {"enemy_id":2,"x":40,"y":-20,"flags":1},
                             {"enemy_id":1,"x":300,"y":20,"flags":0}],
                  "battle_script":8,"no_escape":0,"entries":[]}
        browser = None
        try:
            browser = FormationBrowser(root,app,{"Test [0:7]":(0,7,record)})
            browser.layout_mode.set("Native coordinates")
            browser.draw_layout()
            self.assertEqual(browser.layout_members,[(0,170,135),(1,250,95)])
            self.assertEqual(len(browser.layout_images),1)
            self.assertIn("1 missing graphic",browser.layout_note.get())
            self.assertIn("1 member(s) outside viewport",browser.layout_note.get())
            browser.select_member_at(SimpleNamespace(x=250,y=95))
            self.assertEqual(browser.members.selection(),("1",))
            self.assertTrue(browser.canvas.find_withtag("selection"))
            self.assertIn("Preview unavailable",browser.sheet.cget("text"))
            browser.show_sheets.set(False)
            browser.draw_layout()
            self.assertEqual(browser.layout_images,[])
            self.assertEqual(browser.members.selection(),("1",))
            self.assertEqual(len(browser.members.get_children()),3)
        finally:
            if browser is not None and browser.winfo_exists():
                browser.destroy()
            root.update_idletasks()
            root.destroy()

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
