import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
import tempfile

from ffarchitect.games.ffd.pickers import matching_labels, message_choices, bank_choices
from ffarchitect.games.ffd.messages import append_story_record


class PickerTests(unittest.TestCase):
    def test_search_terms_and_duplicates(self):
        choices = {"1: Fire Sword": 1, "2: Ice Sword": 2, "3: Fire Sword": 3}
        self.assertEqual(matching_labels(choices, "SWORD fire"), ["1: Fire Sword", "3: Fire Sword"])
        self.assertEqual(matching_labels(choices, "3 fire"), ["3: Fire Sword"])
        self.assertEqual(matching_labels(choices, "missing"), [])

    def test_message_choices_read_effective_bank_once(self):
        slots = [""] * 12
        slots[2:4] = ["A long\nconversation about dragons", "Guide"]
        _, raw = append_story_record(b"\x00\x00", slots)
        project = Mock()
        project.effective_message_file.return_value = raw
        choices = message_choices(project, 2)
        self.assertEqual(choices, {"0: Guide — A long conversation about dragons": 0})
        project.effective_message_file.assert_called_once_with(2)

    def test_bank_labels_use_observed_maps(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            (source / "msg2.msd").touch()
            (source / "msg3.dat").touch()
            app = SimpleNamespace(project=SimpleNamespace(source=source, maps={
                "2:0:1": SimpleNamespace(group=2, key="2:0:1")}),
                map_names={"2:0:1": "Town"})
            self.assertEqual(bank_choices(app), {"Bank 2 — Town": 2, "Bank 3 — Story dialogue": 3})

    def test_gui_select_filtered_label(self):
        import tkinter as tk
        from ffarchitect.games.ffd.pickers import ChoiceDialog
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        dialog = ChoiceDialog(root, "Choose", {"1: Potion": 1, "2: Ether": 2})
        dialog.query.set("ether")
        self.assertEqual(dialog.visible, ["2: Ether"])
        dialog.accept()
        self.assertEqual(dialog.result, "2: Ether")


class GalleryPickerTests(unittest.TestCase):
    def test_gallery_paginates_and_preserves_selection(self):
        import tkinter as tk
        from ffarchitect.games.ffd.pickers import ChoiceDialog
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        choices = {f"Graphic [{i}]": i for i in range(19)}
        preview = Mock(side_effect=lambda _: tk.PhotoImage(master=root, width=8, height=8))
        dialog = ChoiceDialog(root, "Choose sprite", choices, "Graphic [10]", preview)
        try:
            preview.reset_mock()
            dialog.gallery_mode.set(True)
            dialog.toggle_gallery()
            self.assertEqual(dialog.gallery_page, 1)
            self.assertEqual(dialog.selected(), "Graphic [10]")
            self.assertEqual(len(dialog.gallery_buttons), 8)
            self.assertLessEqual(preview.call_count, 9)
            dialog.move_page(1)
            self.assertEqual(len(dialog.gallery_buttons), 3)
            self.assertEqual(dialog.selected(), "Graphic [16]")
            dialog.select_gallery(18)
            dialog.query.set("18")
            self.assertEqual(dialog.gallery_page, 0)
            self.assertEqual(dialog.selected(), "Graphic [18]")
            dialog.gallery_mode.set(False)
            dialog.toggle_gallery()
            self.assertEqual(dialog.selected(), "Graphic [18]")
            self.assertEqual(len(dialog.gallery_photos), 0)
            dialog.accept()
            self.assertEqual(dialog.result, "Graphic [18]")
        finally:
            if dialog.winfo_exists():
                dialog.destroy()
