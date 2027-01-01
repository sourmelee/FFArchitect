"""Menu bar by task, the Research menu and the Advanced switch in the main window."""
import tkinter as tk
import unittest
from tkinter import ttk

from ffarchitect.gui import App


def texts(widget):
    found = []
    for child in widget.winfo_children():
        if isinstance(child, (ttk.Button, tk.Button)):
            found.append(str(child.cget("text")))
        found.extend(texts(child))
    return found


class MenuTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = App()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.app.withdraw()

    def test_menus_follow_the_classic_editor_order(self):
        self.assertEqual(self.app.menu_labels(), ["File", "Edit", "Mode", "Draw", "Scale", "Tools", "Game", "View", "Help"])

    def test_research_menu_and_raw_event_listing_need_advanced(self):
        app = self.app
        self.assertFalse(app.event_text.winfo_manager())
        app.advanced.set(True)
        app.toggle_advanced()
        labels = app.menu_labels()
        self.assertEqual(labels[-2:], ["Research", "Help"])
        self.assertEqual(app.event_text.winfo_manager(), "pack")
        app.toggle_advanced()                                   # twice: still one Research menu
        self.assertEqual(app.menu_labels().count("Research"), 1)
        app.advanced.set(False)
        app.toggle_advanced()
        self.assertNotIn("Research", app.menu_labels())
        self.assertFalse(app.event_text.winfo_manager())

    def test_brush_management_left_the_tiles_dock(self):
        buttons = texts(self.app)
        for label in ("Brush library...", "Save brush...", "Import brushes...", "Structures...", "Manage..."):
            self.assertNotIn(label, buttons)
        tools = self.app.menu_bar.nametowidget(self.app.menu_bar.entrycget(self.app.menu_labels().index("Tools"), "menu"))
        entries = [tools.entrycget(i, "label") for i in range(tools.index("end") + 1) if tools.type(i) != "separator"]
        self.assertIn("Brushes", entries)
        self.assertIn("Structures", entries)
        self.assertIn("FFLmod", entries)
        self.assertEqual(entries[:2], ["Database...", "Messages..."])

    def test_mode_and_draw_menus_drive_the_editor_state(self):
        app = self.app
        mode = app.menu_bar.nametowidget(app.menu_bar.entrycget(app.menu_labels().index("Mode"), "menu"))
        mode.invoke(mode.index("Events"))
        self.assertEqual(app.layer_mode.get(), "event")
        draw = app.menu_bar.nametowidget(app.menu_bar.entrycget(app.menu_labels().index("Draw"), "menu"))
        draw.invoke(draw.index("Rectangle"))
        self.assertEqual(app.tile_tool.get(), "Rectangle")


if __name__ == "__main__":
    unittest.main()
