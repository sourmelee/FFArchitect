"""Ready-made events: the commands they are made of, free switches, their forms and the window's menus."""
import tkinter as tk
import unittest
from dataclasses import replace
from unittest.mock import patch

from authoring_data import form, shop
from test_event_records import CHARACTER, PLACE, contents, header
from test_event_script import END, call
from test_new_game import Base as NewGameBase, KEY
from test_project import fixture
from ffarchitect.games.ffd import event_writing as W, free_switches as S, new_game as N, ready_events as R
from ffarchitect.games.ffd.command_words import condition_words
from ffarchitect.games.ffd.event_ir import with_events
from ffarchitect.games.ffd.map_pack_writer import insert_chunk
from ffarchitect.games.ffd.project import Project

PARTS = "0:0:8"
SONG_NOW = bytes.fromhex("0311000002000000000000000000000004")


def values(count, **given):
    """``Set variables`` of bank 2 for the variables 0 to ``count`` - 1."""
    return bytes([0x6b, 2, count]) + b"".join(i.to_bytes(2, "big") + given.get(f"v{i}", 0).to_bytes(4, "big") for i in range(count))


def variables(packet):
    return {int.from_bytes(packet[at:at + 2], "big"): int.from_bytes(packet[at + 2:at + 6], "big") for at in range(3, len(packet), 6)}


class Base(NewGameBase):
    """The new game's files with a map that has the game's own events the ready-made ones come from."""

    def setUp(self):
        super().setUp()
        fixture(self.root / "parts")
        (self.source / "form.bin").write_bytes(form())
        chest = bytearray(header(CHARACTER, 1, _28=7, _2c=7))
        chest[9:14] = bytes([1, 3, 0, 4, 0])
        events = [(bytes(chest), [values(15, v12=4), call(259), END]), (header(CHARACTER, 2, 1, 0, _2c=99), [END]),
                  (header(PLACE, 3), [values(7, v0=200, v4=3, v5=3, v6=1), shop([1, 2]), shop([1], kind=1), values(8, v7=1),
                                      bytes([4, 0, 0, 1, 1, 255, 0, 1]), SONG_NOW])]
        chunk = with_events((self.root / "parts" / "mpk0_0.dat").read_bytes(), events)
        pack, index = (self.source / "mpk0_0.dat").read_bytes(), (self.source / "mpkh0.dat").read_bytes()
        index, pack = insert_chunk(index, pack, 0, 8, chunk)
        (self.source / "mpk0_0.dat").write_bytes(pack)
        (self.source / "mpkh0.dat").write_bytes(index)
        for name, origin in (("CHEST", (PARTS, 0)), ("BLOCK", (PARTS, 1)), ("INN", f"{PARTS}:2:0"), ("SHOP", f"{PARTS}:2:1"),
                             ("SPELLS", f"{PARTS}:2:2"), ("FIGHT_VALUES", f"{PARTS}:2:3"), ("SONG_NOW", f"{PARTS}:2:5")):
            patcher = patch.object(R, name, origin)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.project = Project(self.source)

    def made(self, values, x=1, y=0):
        made = R.add_ready_event(self.project, KEY, x, y, values)
        return made, *contents(self.project)[made.event]

    def said(self, packet):
        return self.project.message_record(0, int.from_bytes(packet[1:3], "big"))


class WritingTests(unittest.TestCase):
    def test_conditions_and_questions_lead_to_the_right_blocks(self):
        both = W.flat([W.wait(1), W.If(1, 300, False, (W.HEAL, W.If(1, 5, True, (W.END,))), (W.wait(2),)), W.wait(3)])
        self.assertEqual([command.packet[0] for command in both], [0x32, 0x3d, 0x13, 0x3d, 0x57, 0x3f, 0x32, 0x32])
        self.assertEqual([both[1].packet[-1], both[3].packet[-1], both[5].packet[-1]], [6, 5, 7])
        self.assertEqual([condition_words(both[at].packet) for at in (1, 3)], ["switch 1:300 is off", "switch 1:5 is on"])
        question = W.flat([W.Ask(7, (W.HEAL,), (W.END,))])
        self.assertEqual([command.packet for command in question], [bytes.fromhex(text) for text in ("3b00070c0003", "13ff", "3f0004", "57")])


class EventTests(Base):
    def test_a_free_switch_is_used_by_nothing(self):
        self.assertIn((1, 511), S.used_switches(self.project))               # a command of the other map turns it on
        self.assertIn((3, 4), S.used_switches(self.project))                 # the chest there
        self.assertEqual(S.free_switch(self.project, S.SAVED), 510)
        self.project.set_annotation("switch:1:510", {"name": "Mine", "description": "", "favorite": False})
        self.assertEqual(S.free_switch(self.project, S.SAVED), 509)
        N.set_new_game(self.project, self.setup_values)                      # the game's own maps are never seen then
        self.assertEqual(S.free_switch(self.project, S.SAVED), 511)

    def test_chest(self):
        made, head, packets = self.made(R.Chest(R.Gift(1, 2, 50)))
        self.assertEqual(made.switch, (3, 511))
        self.assertEqual(head[9:14], bytes([1, 3, 1, 255, 0]))
        known = variables(packets[0])
        self.assertEqual([known[i] for i in (8, 9, 10, 12)], [1, 2, 50, 511])
        self.assertEqual((packets[1][3:5].hex(), packets[2]), ("0103", END))
        self.assertEqual(self.project.annotations[f"event:{KEY}:{made.event}"]["name"], "Chest: 2 x en items 1 and 50 gil")
        self.assertEqual(self.made(R.Chest(R.Gift(gil=5)))[0].switch, (3, 510))

    def test_inn_and_shops(self):
        _made, head, packets = self.made(R.Inn(30, (5, 1), 2, (0, 1, 1), 2))
        self.assertEqual(variables(packets[0]), {0: 30, 1: 0, 2: 1, 3: 1, 4: 2, 5: 3, 6: 1})
        self.assertEqual((head[0x2b:0x2e], head[0x35], head[0x36]), (bytes([0, 5, 1]), 1, 2))
        self.assertEqual(variables(self.made(R.Inn(30))[2][0])[6], 0)
        _made, _head, packets = self.made(R.Shop((2, 1), title="Sundries"))
        stock = R.read_stock(packets[0])
        self.assertEqual((stock.kind, stock.goods, self.project.message_record(0, stock.title)), (0, (2, 1), ("Sundries", "")))
        again = R.read_stock(self.made(R.Shop((1,), True, "Sundries"))[2][0])
        self.assertEqual((again.kind, again.title), (1, stock.title))          # the same words are one message

    def test_a_character_gives_something_once(self):
        villager = R.Villager((("Take this.", "Mabel"),), gift=R.Gift(1), later=(("Go on.", "Mabel"),))
        made, _head, packets = self.made(villager)
        self.assertEqual([packet[0] for packet in packets], [0x3d, 0, 0x36, 8, 0, 4, 0x3f, 0])
        self.assertEqual([self.said(packets[at]) for at in (1, 4, 7)],
                         [("Take this.", "Mabel"), ("Received en items 1.", ""), ("Go on.", "Mabel")])
        self.assertEqual(condition_words(packets[0]), "switch {}:{} is off".format(*made.switch))
        same = self.made(replace(villager, later=()))[2]
        self.assertEqual(same[1], same[-1])                                    # says the same again
        packets = self.made(R.Villager((("Hm.", ""),), movement=R.STROLLS, later=(("Ah!", ""),), when=(1, 20)))[2]
        self.assertEqual((condition_words(packets[0]), self.said(packets[1])[0], self.said(packets[3])[0]), ("switch 1:20 is on", "Ah!", "Hm."))

    def test_look_rest_and_boss(self):
        self.assertEqual(self.made(R.Look((("A well.", ""),)))[1][0x2c], 99)
        head = self.made(R.Look((("A sign.", ""),), False))[1]
        self.assertEqual((head[7], head[8]), (1, 1))
        packets = self.made(R.Rest())[2]
        self.assertEqual([packet[0] for packet in packets], [0x3b, 0x2a, 0x13, 0x75, 0x32, 0x2a, 0])
        with patch.object(Project, "formation", return_value=object()):
            made, head, packets = self.made(R.Boss(5, (("Grr.", "Thief"),), song=31, background=(8, 1), after=(("Ow.", ""),), gift=R.Gift(gil=9)))
        self.assertEqual(variables(packets[2]), {0: 5, 1: 8, 2: 1, 3: 0, 4: 31, 5: 0, 6: 0, 7: 1})
        self.assertEqual(packets[3], SONG_NOW[:6] + bytes([5]) + SONG_NOW[7:])           # the map's song plays afterwards
        self.assertEqual((made.switch, head[9:14]), ((1, 510), bytes([1, 1, 1, 254, 0])))
        dark, then = (contents(self.project)[at] for at in made.helpers)
        self.assertEqual((dark[0][8], then[0][8], [packet[0] for packet in then[1]]), (4, 4, [0x2a, 0x32, 0, 0x36, 7, 0, 4, 4]))
        self.assertEqual(self.project.annotations["switch:1:510"]["name"], "Defeated: Thief")

    def test_scene(self):
        made, head, packets = self.made(R.Scene((("Home.", ""),), 3, 0, 18, the_end=True))
        self.assertEqual([packet[0] for packet in packets], [0x35, 0x2a, 0x32, 0x68, 0x69, 0x32, 0, 4, 0x34, 0x2a, 0x32, 0x54])
        self.assertEqual(packets[3], bytes([0x68, N.PLAYER, 4, 0, 3, 0, 0, 0]))
        self.assertEqual((head[9:14], head[14:19]), (bytes([1, 1, 1, 254, 0]), bytes([1, 0, 0, 0, 1])))
        self.assertEqual(len(made.helpers), 1)
        path = self.root / "scene.ffarchitect"
        self.project.save(path)
        self.assertEqual(contents(Project.load(path)), contents(self.project))

    def test_what_is_refused(self):
        line = (("Hello.", ""),)
        for made, words in ((R.Chest(), "in the chest"), (R.Chest(R.Gift(99)), "no such item"), (R.Inn(-1), "Price"), (R.Inn(1, bed=(0, 90, 0)), "bed"),
                            (R.Shop(), "sells"), (R.Shop((1,)), "title"), (R.Villager(), "says nothing"), (R.Villager((("", ""),)), "empty"),
                            (R.Villager(line, gift=R.Gift(1), when=(1, 2)), "not both"), (R.Villager(line, when=(1, 2)), "other lines"),
                            (R.Look(), "reads"), (R.Rest(" "), "question"), (R.Boss(250), "battle"), (R.Scene(), "Nothing happens")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                R.add_ready_event(self.project, KEY, 0, 0, made)
        self.assertEqual(self.project.edits, {})


class WindowTests(Base):
    def setUp(self):
        super().setUp()
        from ffarchitect.gui import App
        try:
            self.app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(self.project)
        self.app.open_map(KEY)
        patcher = patch("tkinter.messagebox.askokcancel", return_value=True)
        self.asked = patcher.start()
        self.addCleanup(patcher.stop)

    def form(self, kind):
        from ffarchitect.games.ffd.ready_event_window import FORMS
        window = dict(FORMS)[kind](self.app, self.app, (KEY, 1, 0))
        self.addCleanup(lambda: window.winfo_exists() and window.destroy())
        return window

    def test_menus_and_one_step_of_undo(self):
        app = self.app
        menu = app.build_event_menu(1, 0, None)
        inside = menu.nametowidget(menu.entrycget("Ready-made event", "menu"))
        self.assertEqual([inside.entrycget(at, "label") for at in (0, inside.index("end"))], ["Treasure chest...", "Scene on arrival..."])
        before = len(app.events)
        made = app.new_ready_event(cell=(1, 0), values=R.Villager((("Hello.", "Pip"),)))
        self.assertIn("for FFSeraph", self.asked.call_args.args[1])
        self.assertEqual((made.event, app.selected_event(), len(app.events)), (before, before, before + 1))
        app.undo()
        self.assertEqual((self.project.edits, self.project.message_edits, self.project.annotations, len(app.events)), ({}, {}, {}, before))
        with patch("tkinter.messagebox.showerror") as shown:
            self.assertIsNone(app.new_ready_event(cell=(1, 0), values=R.Boss(250, (("Grr.", ""),))))
        self.assertIn("battle", shown.call_args.args[1])
        self.assertEqual((self.project.edits, self.project.message_edits, self.project.annotations), ({}, {}, {}))

    def test_every_form_gives_its_event(self):
        chest = self.form("Treasure chest")
        with self.assertRaisesRegex(ValueError, "in the chest"):
            chest.values()
        chest.inside.set_item(2)
        chest.inside.count.variable.set("3")
        self.assertEqual(chest.values(), R.Chest(R.Gift(2, 3)))
        person = self.form("Character who talks")
        person.lines.text.insert("1.0", "Take this.")
        person.lines.speaker.set("Mabel")
        self.app.update()
        self.assertEqual(person.values(), R.Villager((("Take this.", "Mabel"),)))
        person.kind.set(person.GIVES)
        person.show_more()
        person.gifts.set_item(1)
        self.assertEqual(person.values().gift, R.Gift(1))
        person.kind.set(person.SWITCH)
        with self.assertRaisesRegex(ValueError, "switch"):
            person.values()
        shop_form = self.form("Shop")
        shop_form.goods = (1,)
        shop_form.fill(1)
        self.assertEqual(shop_form.values(), R.Shop((1,), title="Sundries"))
        shop_form.magic.set(True)
        shop_form.kind_changed()
        self.assertEqual((shop_form.goods, shop_form.title_text.get()), ((), "Spells"))
        inn = self.form("Inn")
        inn.set_bed((0, 1, 1))
        inn.open_side = lambda layer: lambda x, y, side: (x, y, side) == (1, 1, R.RIGHT)
        self.assertEqual(inn.values(), R.Inn(bed=(0, 1, 1)))
        inn.side_name.set("Left")
        with self.assertRaisesRegex(ValueError, "side"):
            inn.values()
        with patch("ffarchitect.games.ffd.ready_event_window.CoordinatePicker") as picker, patch.object(inn, "wait_window"), \
                patch.object(inn, "grab_set"), patch("ffarchitect.games.ffd.ready_event_window.preview_map"), \
                patch("ffarchitect.games.ffd.ready_event_window.messagebox.showinfo") as told:
            picker.return_value.result = (1, 2)                     # the blanket: the pillow above it is meant
            inn.choose_bed()
            self.assertEqual((inn.bed, inn.side()), ((0, 1, 1), R.RIGHT))
            picker.return_value.result = (4, 3)
            inn.choose_bed()
        self.assertEqual((inn.bed, told.call_count), ((0, 1, 1), 1))
        self.assertEqual(self.form("Resting place").values(), R.Rest())
        look = self.form("Something to read or look at")
        look.lines.text.insert("1.0", "A well.")
        self.app.update()
        self.assertEqual(look.values(), R.Look((("A well.", ""),)))
        boss = self.form("Boss battle")
        with self.assertRaisesRegex(ValueError, "battle"):
            boss.values()
        boss.battle = 7
        self.assertEqual((boss.values().battle, boss.values().song), (7, 33))
        scene = self.form("Scene on arrival")
        scene.the_end.set(True)
        self.assertEqual(scene.values(), R.Scene(the_end=True))


if __name__ == "__main__":
    unittest.main()
