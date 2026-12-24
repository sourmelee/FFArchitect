import tempfile
import tkinter as tk
import tkinter.ttk
import unittest
from pathlib import Path
from unittest.mock import patch

from ffarchitect import output_panel
from ffarchitect.core.output_panel import OutputPanel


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
        from ffarchitect.core.preferences import Workspace, load_workspace, save_workspace
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "w.json"
            save_workspace(path, Workspace())
            app = App(workspace_path=path)
            try:
                app.withdraw()
                app.status.set("Saved local workspace settings")
                with patch("tkinter.messagebox.showerror") as shown:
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


class ToolWindowTests(unittest.TestCase):
    def test_single_instance_non_modal_tool_windows(self):
        from ffarchitect.gui import App
        from ffarchitect.core.preferences import Workspace, save_workspace
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "w.json"
            save_workspace(path, Workspace())
            try:
                app = App(workspace_path=path)
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                self.assertIsNone(app.tool_window("messages"))
                first = app.keep_tool_window("report", tk.Toplevel(app))
                self.assertIs(app.tool_window("report"), first)
                second = app.keep_tool_window("report", tk.Toplevel(app))
                self.assertFalse(first.winfo_exists())            # replaced, not stacked
                self.assertIs(app.raise_tool_window("report"), second)
                self.assertEqual(app.grab_current(), None)         # nothing modal
                second.destroy()
                self.assertIsNone(app.tool_window("report"))
                self.assertIsNone(app.raise_tool_window("report"))
            finally:
                app.update_idletasks()
                app.destroy()

    def test_messages_and_chip_inspector_reuse_one_window(self):
        from PIL import Image
        from test_project import fixture
        from ffarchitect.gui import App
        from ffarchitect.core.preferences import Workspace, save_workspace
        from ffarchitect.games.ffd.project import Project
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            fixture(source)
            from test_project import message_fixture
            (source / "msg0.msd").write_bytes(message_fixture())
            Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
            save_workspace(root / "w.json", Workspace())
            try:
                app = App(workspace_path=root / "w.json")
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.open_messages()
                window = app.tool_window("messages")
                self.assertIsNotNone(window)
                app.open_messages()
                self.assertIs(app.tool_window("messages"), window)
                self.assertEqual(sum(1 for w in app.message_windows if w.winfo_exists()), 1)
                from types import SimpleNamespace
                with patch("ffarchitect.games.ffd.map_panel.inspect_chip", return_value=SimpleNamespace(slot=0)), \
                        patch("ffarchitect.games.ffd.map_panel.ChipInspector", side_effect=lambda parent, *a: tk.Toplevel(parent)), \
                        patch.object(app, "error", side_effect=AssertionError):
                    app.open_chip_inspector(word=1)
                    first = app.tool_window("chip")
                    self.assertIsNotNone(first)
                    self.assertIsNone(app.grab_current())          # no longer modal
                    app.open_chip_inspector(word=2)
                    self.assertFalse(first.winfo_exists())
                    self.assertIsNotNone(app.tool_window("chip"))
            finally:
                app.update_idletasks()
                app.destroy()


class WelcomeTests(unittest.TestCase):
    def test_welcome_panel_until_a_source_opens_and_detection_logged(self):
        from PIL import Image
        from test_project import fixture
        from ffarchitect.gui import App
        from ffarchitect.core.preferences import Workspace, save_workspace
        from ffarchitect.games.ffd.project import Project
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            fixture(source)
            Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
            save_workspace(root / "w.json", Workspace())
            try:
                app = App(workspace_path=root / "w.json")
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                self.assertTrue(app.canvas.find_withtag("welcome"))
                self.assertTrue(app.welcome_frame.winfo_exists())
                labels = [w.cget("text") for w in app.welcome_frame.winfo_children() if isinstance(w, tk.ttk.Label)]
                self.assertTrue(any("Targets: retail-1.1.9" in text for text in labels))
                app.set_project(Project(source))
                self.assertIsNone(app.welcome_frame)
                self.assertFalse(app.canvas.find_withtag("welcome"))
                kind, message = app.output.entries[-1] if app.output.entries[-1][0] == "warning" else \
                    next(e for e in reversed(app.output.entries) if "Source" in e[1])
                self.assertEqual(kind, "warning")              # the synthetic fixture is not a retail release
                self.assertIn("inspect only", message)
                self.assertEqual(app.active_target(), "inspect")
            finally:
                app.update_idletasks()
                app.destroy()
