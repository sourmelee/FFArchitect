import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from ffarchitect import output_panel
from ffarchitect.output_panel import OutputPanel


class OutputPanelTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    def test_log_dedupes_caps_and_clears(self):
        panel = OutputPanel(self.root)
        panel.add("info", "Opened  map\n0:0:1")
        panel.add("info", "Opened map 0:0:1")                 # consecutive duplicate
        panel.add("error", "Tile 300 is outside sheet slot 0")
        panel.add("info", "")
        self.assertEqual(panel.entries, [("info", "Opened map 0:0:1"),
                                         ("error", "Tile 300 is outside sheet slot 0")])
        text = panel.text.get("1.0", "end")
        self.assertIn("Error: Tile 300", text)
        self.assertIn("error", panel.text.tag_names("2.10"))
        with self.assertRaises(ValueError):
            panel.add("debug", "x")
        with patch.object(output_panel, "MAX_LINES", 3):
            for i in range(5):
                panel.add("info", f"line {i}")
        self.assertEqual([m for _, m in panel.entries], ["line 2", "line 3", "line 4"])
        self.assertEqual(panel.text.get("1.0", "end").count("\n"), 4)  # 3 lines + Tk's final newline
        panel.clear()
        self.assertEqual((panel.entries, panel.text.get("1.0", "end").strip()), ([], ""))

    def test_app_logs_status_and_errors_and_toggles(self):
        from ffarchitect.gui import App
        from ffarchitect.preferences import Workspace, load_workspace, save_workspace
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "w.json"
            save_workspace(path, Workspace())
            app = App(workspace_path=path)
            try:
                app.withdraw()
                app.status.set("Saved local workspace settings")
                with patch("ffarchitect.gui.messagebox.showerror") as shown:
                    app.error(ValueError("Unsupported zoom"))
                shown.assert_called_once()
                self.assertEqual(app.output.entries[-2:], [("info", "Saved local workspace settings"),
                                                           ("error", "Unsupported zoom")])
                app.show_output.set(False)
                app.toggle_output()
                self.assertNotIn(str(app.output), [str(p) for p in app.center_split.panes()])
                app.show_output.set(True)
                app.toggle_output()
                self.assertIn(str(app.output), [str(p) for p in app.center_split.panes()])
                app.show_output.set(False)
                app.save_workspace_now()
                self.assertFalse(load_workspace(path)[0].show_output)
            finally:
                app.update_idletasks()
                app.destroy()


if __name__ == "__main__":
    unittest.main()
