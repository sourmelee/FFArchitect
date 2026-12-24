"""The Shops, Random encounters and Battles windows on synthetic files: every change is one undo step."""
import copy
import tempfile
import tkinter
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from authoring_data import BATTLES, battle, boot, field, shop, source_folder, start_battle, verified
from ffarchitect.games.ffd import shops as S
from ffarchitect.games.ffd.catalogs import formation_catalogue
from ffarchitect.games.ffd.encounters import Area, Encounters
from ffarchitect.games.ffd.formations import Member
from ffarchitect.games.ffd.project import Project

EDITORS = "ffarchitect.games.ffd."


def at(x, y):
    return SimpleNamespace(x=x, y=y)


def pick(ident):
    """A chooser that takes the entry with this number; it fails when the entry is not offered."""
    return lambda _parent, _title, choices, *_args, **_options: next(t for t, i in choices.items() if i == ident)


class WindowTests(unittest.TestCase):
    PACKETS = [start_battle(1), shop((1, 2)), shop((3,), kind=1)]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        verifier = verified()
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = source_folder(Path(temp.name), self.PACKETS, second=[shop((1, 2))])
        from ffarchitect.gui import App
        try:
            self.app = App()
        except tkinter.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(Project(self.source))
        self.project = self.app.project

    def state(self):
        return copy.deepcopy((self.project.edits, self.project.database_edits, self.project.formation_edits))

    def enter(self, number, value):
        number.variable.set(str(value))
        number.commit()
        self.app.update()

    def undo_and_redo_everything(self):
        done, steps = self.state(), len(self.app.undo_stack)
        self.assertGreater(steps, 0)
        while self.app.undo_stack:
            self.app.undo()
            self.app.update()
        self.assertEqual(self.state(), ({}, {}, {}))
        while self.app.redo_stack:
            self.app.redo()
            self.app.update()
        self.assertEqual((self.state(), len(self.app.undo_stack)), (done, steps))

    # ---- shops ------------------------------------------------------------------
    def shops(self):
        window = self.app.open_shops()
        self.app.update()
        self.assertEqual(window.at, ("0:0:7", 0, 1))
        return window

    def stock_at(self, key, block):
        return next(S.read_stock(p.packet).goods for p in S.scan_shops(self.project)[0] if (p.map_key, p.block) == (key, block))

    def test_goods_change_in_every_place_of_a_shop(self):
        window = self.shops()
        self.assertEqual([len(places) for _stock, places in window.shops.values()], [2, 1])
        window.goods.select((0,))
        with patch(EDITORS + "shop_editor.choose_label", side_effect=pick(3)):
            window.add()
        self.assertEqual((self.stock_at("0:0:7", 1), self.stock_at("0:0:8", 0)), ((1, 3, 2), (1, 3, 2)))
        self.assertEqual((window.goods.selected(), len(self.app.undo_stack)), (1, 1))
        window.move(1)
        self.assertEqual(self.stock_at("0:0:8", 0), (1, 2, 3))
        window.goods.select((0,))
        window.remove()
        self.assertEqual(self.stock_at("0:0:7", 1), (2, 3))
        self.assertEqual(self.project.structural_changes(), [])
        self.undo_and_redo_everything()

    def test_one_place_of_a_shop(self):
        window = self.shops()
        window.scope.set("one")
        window.places.select((("0:0:8", 0, 0),))
        window.goods.select((1,))
        window.remove()
        self.app.update()
        self.assertEqual((self.stock_at("0:0:7", 1), self.stock_at("0:0:8", 0)), ((1, 2), (1,)))
        self.assertEqual((window.at, len(window.shops)), (("0:0:8", 0, 0), 3))
        self.undo_and_redo_everything()

    def test_a_refused_place_changes_nothing(self):
        window = self.shops()
        window.goods.select((0,))
        self.project.set_command("0:0:8", 0, 0, shop((1, 2, 3)), replace=True)   # behind the window's back
        before = self.state()
        with patch(EDITORS + "authoring.messagebox.showerror") as error:
            window.remove()
        error.assert_called_once()
        self.assertEqual((self.state(), self.app.undo_stack), (before, []))

    def test_what_a_shop_offers(self):
        window = self.shops()
        offered = {}

        def look(_parent, _title, choices, *_args, **_options):
            offered.update({ident: text for text, ident in choices.items()})

        with patch(EDITORS + "shop_editor.choose_label", side_effect=look):
            window.add()
        self.assertEqual(set(offered), {3, 4})                       # not the goods it has, no key item
        with patch(EDITORS + "shop_editor.choose_label", side_effect=pick(4)), \
             patch(EDITORS + "shop_editor.messagebox.askyesno", return_value=False) as ask:
            window.add()
        ask.assert_called_once()                                     # item 4 has no price
        self.assertEqual(self.app.undo_stack, [])

    def test_price_is_the_items(self):
        window = self.shops()
        window.goods.select((1,))
        window.show_goods()
        self.assertEqual(window.price.variable.get(), "200")
        self.enter(window.price, 55)
        self.assertEqual(self.project.database_values("items", 2)[field("items", "price")], 55)
        self.enter(window.price, "many")
        self.assertEqual(window.price.variable.get(), "55")
        self.undo_and_redo_everything()

    # ---- random encounters --------------------------------------------------------
    def encounters(self):
        self.app.open_encounters()
        window = self.app.tool_window("encounters")
        self.app.update()
        self.assertEqual(window.key, "0:0:7")
        return window

    def test_areas_rate_and_chances(self):
        window = self.encounters()
        self.assertEqual(list(window.maps.keys.values()), ["0:0:7"])
        self.enter(window.rate, 8)
        px = window.surface.px
        window.press(at(px + 2, 2))
        self.assertEqual(window.point, (1, 0))
        self.assertEqual([window.areas.tree.set(item, "c2") for item in window.areas.keys], ["25%", "75%"])
        window.areas.select((0, 1))
        window.show_selected()
        self.enter(window.fields["weight"], 7)
        self.assertEqual([a.weight for a in window.now.areas], [7, 7])
        self.assertEqual(window.note.get(), "")
        with patch.object(window, "ask_battle", return_value=2):
            window.add()
        self.assertEqual((window.now.areas[-1], window.areas.selected_all()), (Area(2, 7, 0, 0, 3, 2), (2,)))
        self.assertIn("This project is for FFSeraph", window.note.get())
        window.remove()
        self.assertEqual((len(window.now.areas), window.note.get()), (2, ""))
        self.undo_and_redo_everything()

    def test_draw_an_area(self):
        window = self.encounters()
        px = window.surface.px
        window.areas.select((1,))
        window.draw.set(True)
        window.press(at(px * 2 + 1, px + 1))
        window.drag(at(px + 1, 1))
        self.assertEqual(self.app.undo_stack, [])                    # nothing changes until the button is let go
        window.release(at(px + 1, 1))
        self.assertEqual((window.now.areas[1], window.draw.get()), (Area(2, 30, 1, 0, 2, 2), False))
        window.whole_map()
        self.assertEqual(window.now.areas[1], Area(2, 30, 0, 0, 3, 2))
        self.undo_and_redo_everything()

    def test_a_refused_value_is_taken_back(self):
        window = self.encounters()
        window.areas.select((1,))
        window.show_selected()
        with patch(EDITORS + "authoring.messagebox.showerror") as error:
            self.enter(window.fields["w"], 9)
        self.assertIn("inside the map", error.call_args.args[1])
        self.assertEqual((window.fields["w"].variable.get(), self.state()), ("1", ({}, {}, {})))

    def test_edit_battle_goes_to_the_battle(self):
        window = self.encounters()
        window.areas.select((1,))
        window.edit_battle()
        self.assertEqual(self.app.tool_window("battles").at, (0, 2))

    # ---- battles --------------------------------------------------------------------
    def battles(self, *place):
        self.app.open_formation(*place)
        window = self.app.tool_window("battles")
        self.app.update()
        self.assertEqual(window.at, place)
        return window

    def test_catalogue_names_the_chapter(self):
        self.assertEqual({value[:2] for value in formation_catalogue(self.app).values()},
                         {(0, 2), *((bank, 1) for bank in range(16))})
        self.assertEqual([value[:2] for value in formation_catalogue(self.app, 3).values()], [(3, 1)])

    def test_members(self):
        window = self.battles(0, 2)
        x0, y0 = window.drawn[0][:2]
        window.press(at(x0 + 3, y0 + 3))
        self.assertEqual(window.members.selected(), 0)
        window.drag(at(x0 + 13, y0 + 8))
        self.assertEqual(self.app.undo_stack, [])
        window.release(at(x0 + 13, y0 + 8))
        self.assertEqual(window.battle.members[0], Member(2, 5, 35))
        window.members.select((1,))
        window.show_member()
        self.assertTrue(window.reserve.get())
        self.enter(window.x, -70)
        window.reserve.set(False)
        window.change_reserve()
        self.assertEqual(window.battle.members[1], Member(2, -70, 30))
        window.auto_off.set(True)
        window.change(auto_off=1)
        with patch.object(window, "ask_monster", return_value=3):
            window.change_monster()
            self.assertEqual(window.battle.members[1].monster, 3)
            self.assertEqual(window.note.get(), "")
            window.add()
        self.assertEqual((len(window.battle.members), window.members.selected()), (3, 2))
        self.assertIn("This project is for FFSeraph", window.note.get())
        window.remove()
        self.assertEqual((len(window.battle.members), window.battle.script, window.battle.auto_off), (2, 7, 1))
        self.undo_and_redo_everything()

    def test_a_script_that_does_not_exist_is_asked_about(self):
        window = self.battles(0, 1)
        with patch(EDITORS + "battle_editor.messagebox.askyesno", return_value=False):
            self.enter(window.script, 12)
        self.assertEqual((window.script.variable.get(), self.app.undo_stack), ("0", []))
        with patch(EDITORS + "battle_editor.messagebox.askyesno", return_value=True):
            self.enter(window.script, 12)
        self.assertEqual(window.battle.script, 12)

    def test_new_duplicate_and_delete(self):
        window = self.battles(0, 2)
        self.assertIn("disabled", window.new_buttons[2].state())
        window.duplicate()
        self.assertEqual((window.at, window.battle), ((0, 3), BATTLES[0][2]))
        self.assertNotIn("disabled", window.new_buttons[2].state())
        with patch.object(window, "ask_monster", return_value=1):
            window.new()
        self.assertEqual((window.at, window.battle), ((0, 4), battle((1, 120, 100))))
        self.app.author("encounters", "0:0:7", Encounters(0, (Area(4, 1, 0, 0, 1, 1), Area(1, 1, 0, 0, 1, 1))))
        with patch(EDITORS + "authoring.messagebox.showerror") as error:
            window.delete()
        self.assertIn("still uses this battle", error.call_args.args[1])
        self.assertEqual(window.at, (0, 4))
        self.app.undo()
        window.delete()
        self.assertEqual((window.at, self.project.formation(0, 4)), ((0, 3), None))
        self.undo_and_redo_everything()

    def test_read_only_files_can_be_looked_at(self):
        with verified(frozenset()):
            self.app.set_project(Project(self.source))
        window = self.battles(0, 1)
        self.assertIn("can only be looked at", window.note.get())
        self.assertTrue(all("disabled" in b.state() for b in window.new_buttons))
        window.press(at(*window.drawn[0][:2]))
        self.assertIsNone(window.held)

    def test_boot_fixture_is_what_the_windows_read(self):
        self.assertEqual((self.source / "boot_data.dat").read_bytes(), boot())
        self.assertEqual([row.id for row in self.app.context.rows("monsters")], [0, 1, 2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
