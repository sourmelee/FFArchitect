"""New maps, other sizes, map properties and doors: the project, its builds, the window and the compare view."""
import json
import unittest
from unittest.mock import patch

from PIL import Image
from test_event_records import EVENTS, KEY, Base, WindowTests as EventWindow, contents
from test_event_script import END, wait
from test_project import fixture
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.doors import DOWN, LEFT, UP, Arrival, add_door, way_back, ways_to
from ffarchitect.games.ffd.encounters import Area, Encounters
from ffarchitect.games.ffd.event_commands import command_fields, is_travel
from ffarchitect.games.ffd.event_records import PLACE
from ffarchitect.games.ffd.map_pack_ir import checked_index, decode_map_pack
from ffarchitect.games.ffd.map_pack_writer import insert_chunk
from ffarchitect.games.ffd.map_records import LONGEST_SIDE, read_properties
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.usages import UsageScanner

NEW = "0:0:8"


def tiles(project, key=KEY, layer=0):
    m = project.map(key)
    now = project.tile_snapshot(m)
    return [[now.tile(layer, x, y) for x in range(m.info["w"])] for y in range(m.info["h"])]


FILE = [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]]


class ProjectTests(Base):
    def setUp(self):
        super().setUp()
        for name in ("mc2_0.png", "btlbg3_1.png"):
            Image.new("RGBA", (256, 256), "blue").save(self.source / name)

    def again(self):
        """The project after saving and opening it."""
        self.project.save(self.root / "p.json")
        project = Project.load(self.root / "p.json")
        self.assertEqual(project.edits, self.project.edits)
        self.assertEqual(json.loads((self.root / "p.json").read_text())["version"], 16)
        return project

    def built(self, name="made"):
        """The written files opened as a source, without any project."""
        self.project.build(self.root / name)
        return Project(self.root / name)

    # ---- size --------------------------------------------------------------------
    def test_a_larger_map_keeps_everything_where_it_was(self):
        project = self.project
        project.paint(KEY, 0, 1, 1, 99)
        project.resize_map(KEY, 6, 5, 50)
        wanted = [[*row, 50, 50] for row in FILE] + [[50] * 6]
        wanted[1][1] = 99
        for one in (project, self.again(), self.built()):
            self.assertEqual((tiles(one), contents(one)), (wanted, EVENTS))
        self.assertEqual(project.structural_changes(), [f"Map {KEY} has 6 × 5 tiles instead of 4 × 4"])
        # What is new can be painted and used, and a second size keeps the first one's new tiles.
        project.paint(KEY, 0, 5, 4, 77)
        project.move_event(KEY, 0, 5, 4)
        project.resize_map(KEY, 7, 5, 60)
        self.assertEqual([row[4:] for row in tiles(project)], [[50, 50, 60]] * 4 + [[50, 77, 60]])

    def test_back_to_the_old_size_is_no_change(self):
        project = self.project
        project.resize_map(KEY, 6, 6, 50)
        project.resize_map(KEY, 4, 4, 0)
        self.assertEqual((project.edits, tiles(project)), ({}, FILE))

    def test_a_smaller_map_refuses_what_would_lie_outside(self):
        project = self.project
        with self.assertRaisesRegex(ValueError, "lie outside the map: event 12$"):
            project.resize_map(KEY, 4, 3)
        with self.assertRaisesRegex(ValueError, "events 11, 12$"):
            project.resize_map(KEY, 2, 4)
        project.delete_event(KEY, 2)
        project.set_encounters(KEY, Encounters(5, (Area(1, 1, 0, 0, 4, 4),)))
        with self.assertRaisesRegex(ValueError, "encounter area 1"):
            project.resize_map(KEY, 3, 2)
        project.set_encounters(KEY, Encounters(5, (Area(1, 1, 0, 0, 3, 2),)))
        project.set_map_properties(KEY, {"start": (0, 3, 3, UP)})
        project.resize_map(KEY, 3, 2)
        self.assertEqual((tiles(project), project.map_properties(project.map(KEY))["start"]),
                         ([row[:3] for row in FILE[:2]], (0, 2, 1, UP)))
        made = self.built()
        self.assertEqual((tiles(made), made.encounters(made.map(KEY))), (tiles(project), project.encounters(project.map(KEY))))
        project.resize_map(KEY, 4, 4)
        self.assertEqual(tiles(project), FILE)          # the file's tiles come back

    def test_sizes_have_limits(self):
        for size in ((0, 4), (4, LONGEST_SIDE + 1), (255, 251), ("4", 4), (True, 4)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                self.project.resize_map(KEY, *size)
        with self.assertRaisesRegex(ValueError, "no tileset in slot 1"):
            self.project.resize_map(KEY, 5, 5, 0x101)
        self.assertEqual(self.project.edits, {})

    def test_every_layer_and_extra_plane_grows(self):
        source = self.root / "layers"
        fixture(source, extra_layers=((5, 6, 7, 8),))
        raw = bytearray((source / "mpk0_0.dat").read_bytes())
        raw[34] = 1                                       # layer 1 has a byte more for each tile
        at = 26 + 14 + 16
        raw[at:at] = b"\1\2\3\4"
        raw[:4] = (int.from_bytes(raw[:4], "big") + 4).to_bytes(4, "big")
        (source / "mpk0_0.dat").write_bytes(raw)
        index = bytearray((source / "mpkh0.dat").read_bytes())
        index[-2:] = len(raw).to_bytes(2, "big")
        (source / "mpkh0.dat").write_bytes(index)
        project = Project(source)
        project.resize_map(KEY, 3, 3, 9)
        m = project.map(KEY)
        self.assertEqual((tiles(project), tiles(project, layer=1)), ([[1, 2, 9], [3, 4, 9], [9] * 3], [[5, 6, 0], [7, 8, 0], [0] * 3]))
        self.assertEqual(m.raw[m.offsets[1] + 18:m.offsets[1] + 27], b"\1\2\0\3\4\0\0\0\0")
        self.assertEqual(contents(project), contents(Project(source)))

    # ---- new maps --------------------------------------------------------------------
    def test_an_empty_map(self):
        project = self.project
        project.set_encounters(KEY, Encounters(9, (Area(1, 1, 0, 0, 4, 4),)))
        self.assertEqual(project.free_map_id(0), 8)
        self.assertEqual(project.add_map(KEY, 8, (3, 2), 50), NEW)
        self.assertEqual(list(project.maps), [KEY, NEW])
        self.assertEqual((tiles(project, NEW), contents(project, NEW)), ([[50] * 3] * 2, []))
        self.assertEqual(project.encounters(project.map(NEW)), Encounters(0, ()))
        project.paint(NEW, 0, 2, 1, 7)
        index = project.paste_event(NEW, project.empty_event(PLACE, NEW), 1, 1)
        project.set_script(NEW, index, [*project.event_script(project.map(KEY), 0)])
        project.set_encounters(NEW, Encounters(4, (Area(1, 1, 0, 0, 2, 2),)))
        for one in (project, self.again(), self.built()):
            self.assertEqual(list(one.maps), [KEY, NEW])
            self.assertEqual((tiles(one, NEW), tiles(one)), ([[50] * 3, [50, 50, 7]], FILE))
            self.assertEqual([packets for _head, packets in contents(one, NEW)], [[wait(1), END]])
            self.assertEqual((one.encounters(one.map(NEW)).rate, one.encounters(one.map(KEY)).rate), (4, 9))
        self.assertEqual(project.structural_changes(), [f"Map {NEW} is new, made from map {KEY}",
                                                        f"Map {KEY} has another number of encounter areas"])
        # The last event can go again, also on a map of the files.
        project.delete_event(NEW, 0)
        self.assertEqual((contents(project, NEW), contents(self.again(), NEW)), ([], []))

    def test_a_copy_is_the_map_as_it_is_now(self):
        project = self.project
        project.paint(KEY, 0, 0, 0, 99)
        project.set_command(KEY, 1, 0, wait(9))
        project.delete_event(KEY, 0)
        project.set_annotation(f"event:{KEY}:1", {"name": "Guard", "description": "", "favorite": False})
        project.add_map(KEY, 9)
        project.add_map("0:0:9", 3)                        # a copy of a copy comes from the same file
        self.assertEqual(list(project.maps), ["0:0:3", KEY, "0:0:9"])
        self.assertEqual({project.maps[key].like for key in ("0:0:3", "0:0:9")}, {KEY})
        project.paint(KEY, 0, 0, 0, 1)
        made = self.built()
        for one in (project, self.again(), made):
            for key in ("0:0:3", "0:0:9"):
                self.assertEqual((tiles(one, key)[0][0], contents(one, key)), (99, contents(project)))
        self.assertEqual((tiles(made)[0][0], project.annotations["event:0:0:9:1"]["name"]), (1, "Guard"))
        self.assertEqual(project.event_script(project.map("0:0:9"), 0)[1].origin, f"{KEY}:1:1")
        # Events move between the maps, and the copy can change its list.
        project.paste_event(KEY, project.copy_event("0:0:9", 0), 0, 0)
        project.delete_event("0:0:9", 1)
        self.assertEqual(contents(self.again()), contents(project))

    def test_what_a_new_map_may_be(self):
        project = self.project
        for number, text in ((7, "has a map 7 already"), (10000, "0 to 9999"), (-1, "chapter and pack")):
            with self.assertRaisesRegex(ValueError, text):
                project.add_map(KEY, number)
        with self.assertRaises(ValueError):
            project.add_map(KEY, 8, (0, 5))
        with self.assertRaises(ValueError):
            project.add_map(KEY, 8, (5, 5), 0x100)
        with self.assertRaisesRegex(ValueError, "made in this project"):
            project.delete_map(KEY)
        self.assertEqual(project.edits, {})
        project.add_map(KEY, 8)
        project.set_annotation("map:" + NEW, {"name": "Cave", "description": "", "favorite": False})
        project.delete_map(NEW)
        self.assertEqual((project.edits, project.annotations, list(project.maps)), ({}, {}, [KEY]))

    def test_project_files_are_checked(self):
        project = self.project
        project.add_map(KEY, 8, (3, 2), 50)
        project.save(self.root / "p.json")
        data = json.loads((self.root / "p.json").read_text())
        def broken(change):
            other = json.loads(json.dumps(data))
            change(other, other["edits"][NEW])
            (self.root / "q.json").write_text(json.dumps(other))
            with self.assertRaises(ValueError):
                Project.load(self.root / "q.json")
        broken(lambda d, e: d.update(version=15))
        broken(lambda d, e: e.update(like="0:0:5"))
        broken(lambda d, e: e.update(like=NEW))
        broken(lambda d, e: e.pop("like"))
        broken(lambda d, e: e["size"].update(w=300))
        broken(lambda d, e: e["size"].update(tile=0x101))
        broken(lambda d, e: e["size"].update(more=1))
        broken(lambda d, e: e.update(properties={"song": 300}))
        broken(lambda d, e: e.update(properties={"other": 3}))
        broken(lambda d, e: d["edits"].update({"0:1:9": d["edits"].pop(NEW)}))
        broken(lambda d, e: d["edits"].update({KEY: {**e, "like": None}}))

    def test_deleting_the_only_event_of_a_map_stays(self):
        for _ in EVENTS:
            self.project.delete_event(KEY, 0)
        self.assertEqual(contents(self.project), [])
        self.project.save(self.root / "p.json")
        self.assertEqual((contents(Project.load(self.root / "p.json")), contents(self.built())), ([], []))
        self.assertEqual(self.project.structural_changes(), [f"Map {KEY} has 3 deleted events"])

    # ---- properties --------------------------------------------------------------------
    def test_properties_are_written_in_place(self):
        project, m = self.project, self.project.map(KEY)
        new = {"name": 300, "show_name": 1, "around": 0x105, "song": 12, "battle_song": 31, "start": (0, 2, 3, LEFT), "tileset_0": (2, 0),
               "tileset_1": (1, 0), "background": (3, 1), "water_background": (3, 1), "teleport": 1, "terrain_backgrounds": 1}
        before = project.map_properties(m)
        self.assertEqual(set(before), set(new))
        project.set_map_properties(KEY, new, expected_current=before)
        self.assertEqual((project.structural_changes(), project.map_name_ids()), ([], {KEY: 300}))
        for one in (project, self.again(), self.built()):
            now = one.map(KEY)
            self.assertEqual((read_properties(now.raw, now.info), len(now.raw)), (new, len(m.raw)))
            self.assertEqual((tiles(one), contents(one)), (FILE, EVENTS))
        report = json.loads((self.root / "made" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual((report["target"], [item["file"] for item in report["changed_files"]]), ("retail", ["mpk0_0.dat"]))
        with self.assertRaisesRegex(ValueError, "changed since"):
            project.set_map_properties(KEY, before, expected_current=before)
        project.set_map_properties(KEY, before)
        self.assertEqual(project.edits, {})

    def test_property_values_are_checked(self):
        for values, text in (({"song": 256}, "0 to 255"), ({"around": 0x105}, "tile around the map"), ({"around": 512}, "tile around the map"), ({"tileset_0": (9, 0)}, "no tileset 9:0"), ({"background": (4, 0)}, "no battle background"),
                             ({"tileset_0": (-1, 0)}, "Tiles of tileset 0"), ({"start": (0, 4, 0, 0)}, "must lie on the map"),
                             ({"start": (1, 0, 0, 0)}, "Invalid default place"), ({"start": (0, 0, 0)}, "Invalid"),
                             ({"teleport": 2}, "Invalid"), ({"name": -5}, "Invalid"), ({"width": 5}, "Unknown")):
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, text):
                self.project.set_map_properties(KEY, values)
        self.assertEqual(self.project.edits, {})

    # ---- the pack ------------------------------------------------------------------------
    def test_a_map_goes_in_by_its_number(self):
        chunk = (self.source / "mpk0_0.dat").read_bytes()
        other = chunk + b""
        index = (b"HEAD" + bytes([1, 1, 2, 2, 2, 7]) + len(chunk).to_bytes(2, "big") + bytes([20]) + len(chunk).to_bytes(2, "big")
                 + bytes([1, 9]) + len(chunk).to_bytes(2, "big") + b"tail")
        for number, order in ((3, [3, 7, 20]), (8, [7, 8, 20]), (99, [7, 20, 99])):
            new_index, new_pack = insert_chunk(index, chunk * 2, 0, number, other)
            self.assertEqual([c.map_id for c in decode_map_pack(new_index, new_pack, 0).chunks], order)
            self.assertEqual((new_index[:4], new_index[-9:], checked_index(new_index, "")[1]), (b"HEAD", index[-9:], [(9, 0, len(chunk))]))
        for number in (7, 9, 128, -1):
            with self.assertRaises(ValueError):
                insert_chunk(index, chunk * 2, 0, number, other)
        with self.assertRaisesRegex(ValueError, "after its last map"):
            insert_chunk(index, chunk * 2 + b"x", 0, 8, other)

    # ---- doors ---------------------------------------------------------------------------
    def test_a_door_and_the_way_back(self):
        project = self.project
        project.add_map(KEY, 8, (5, 5), 50)
        to = Arrival(NEW, 2, 3, UP, sound=6)
        self.assertEqual(way_back(KEY, 1, 1, to), (2, 4, Arrival(KEY, 1, 2, DOWN, sound=6)))
        self.assertEqual(add_door(project, KEY, 1, 1, to), 3)
        add_door(project, NEW, *way_back(KEY, 1, 1, to))
        head, (values, run) = contents(project)[3]
        self.assertEqual((head[2:4], head[7:9], run), (b"\1\1", b"\1\6", bytes.fromhex("66010001040000")))
        self.assertTrue(is_travel(values))
        self.assertEqual([field.read(values) for field in command_fields(values)], [8, 0, 2, 3, UP, 6, 0, 1, 0])
        self.assertEqual([(way.key, way.event, way.x, way.y) for way in ways_to(project, NEW)], [(KEY, 3, 2, 3)])
        self.assertEqual([(way.key, way.event, way.x, way.y) for way in ways_to(project, KEY)], [(NEW, 0, 1, 2)])
        self.assertEqual((contents(self.built()), contents(self.again())), (contents(project),) * 2)
        with self.assertRaisesRegex(ValueError, "must lie on the map"):
            add_door(project, KEY, 0, 0, Arrival(NEW, 5, 0, UP))

    def test_find_usages_follows_new_maps(self):
        project = self.project
        scanner = UsageScanner(project)
        def of(target):
            for _ in scanner.steps():
                pass
            return [(use.map_key, use.event) for use in scanner.index().of(target)]
        of(("map", KEY))
        project.add_map(KEY, 8)
        add_door(project, KEY, 0, 0, Arrival(NEW, 1, 1, UP))
        self.assertEqual(of(("map", NEW)), [(KEY, 3)])
        project.delete_map(NEW)
        self.assertEqual((of(("map", NEW)), scanner.stale()), ([], []))
        project.add_map(KEY, 8, (3, 3), 1)
        self.assertEqual(of(("map", NEW)), [(KEY, 3)])

    # ---- compare ------------------------------------------------------------------------------
    def test_compare_and_take_over(self):
        project = self.project
        project.resize_map(KEY, 6, 5, 50)
        project.paint(KEY, 0, 5, 4, 7)
        project.set_map_properties(KEY, {"song": 12})
        project.add_map(KEY, 8, (3, 2), 50)
        project.paint(NEW, 0, 0, 0, 7)
        plain = C.without_edits(project)
        self.assertEqual(list(plain.maps), [KEY])
        changes = C.Comparison(project, plain).run()
        self.assertEqual([(c.kind, c.where) for c in changes if c.can_take_over], [("settings", (KEY,)), ("map", (NEW,))])
        target = Project(self.source)
        C.take_over(target, changes)
        self.assertEqual({key: tiles(target, key) for key in target.maps}, {key: tiles(project, key) for key in project.maps})
        self.assertEqual([c for c in C.Comparison(project, target).run()], [])
        C.take_over(target, C.Comparison(plain, target).run())
        self.assertEqual(target.edits, {})
        # Not when events of the taking project would lie outside.
        project.paste_event(KEY, project.empty_event(PLACE), 5, 4)
        with self.assertRaisesRegex(ValueError, "would lie outside: event 13"):
            C.take_over(project, [c for c in C.Comparison(plain, project).run() if c.kind == "settings"])
        self.assertEqual(project.map(KEY).info["w"], 6)


class WindowTests(Base):
    app = EventWindow.app

    def test_a_new_map_opens_and_undo_takes_it_away(self):
        app = self.app()
        answer = {"name": "Cave", "number": 8, "size": (6, 5), "tile": 50}
        self.assertEqual(app.new_map(answer=answer), NEW)
        self.assertIn("for FFSeraph", self.asked.call_args.args[1])
        self.assertEqual((app.current.ref.key, app.current.info["w"], app.map_keys), (NEW, 6, [KEY, NEW]))
        self.assertTrue(app.maps.get(1).startswith("Cave"))
        self.assertEqual(app.map_back, [KEY])
        app.undo()
        self.assertEqual((app.current.ref.key, app.map_keys, app.map_back, self.project.edits, self.project.annotations),
                         (KEY, [KEY], [], {}, {}))
        app.redo()
        self.assertEqual((app.map_keys, app.current.ref.key), ([KEY, NEW], KEY))
        app.open_other_map(NEW)
        self.assertTrue(app.delete_map(NEW))
        self.assertEqual((app.current.ref.key, app.map_keys), (KEY, [KEY]))
        app.undo()
        self.assertEqual(self.project.annotations["map:" + NEW]["name"], "Cave")

    def test_properties_change_size_and_header_in_one_step(self):
        app = self.app()
        now = self.project.map_properties(self.project.map(KEY))
        answer = {"name": "Hall", "size": (6, 5), "tile": 50, "properties": {**now, "song": 12}}
        self.assertEqual(app.edit_map_properties(answer=answer), KEY)
        self.assertEqual((app.current.info["w"], app.current.info["field_bgm"], len(app.undo_stack)), (6, 12, 1))
        app.undo()
        self.assertEqual((app.current.info["w"], self.project.edits, self.project.annotations), (4, {}, {}))
        # Nothing about FFSeraph when only the header changes; a smaller map moves an untouched default place.
        self.asked.reset_mock()
        app.edit_map_properties(answer={**answer, "size": (4, 4)})
        self.asked.assert_not_called()
        self.assertEqual(self.project.structural_changes(), [])
        with patch.object(app, "error") as error:
            app.edit_map_properties(answer={**answer, "size": (3, 4)})
        self.assertIn("event 12", str(error.call_args.args[0]))

    def test_the_dialogs_give_what_they_show(self):
        from ffarchitect.games.ffd.map_dialogs import MapPropertiesDialog, NewDoorDialog, NewMapDialog, TileChooser
        app = self.app()
        dialog = MapPropertiesDialog(app, app, KEY)
        now = self.project.map_properties(self.project.map(KEY))
        self.assertEqual(dialog.values(), {"name": "", "size": (4, 4), "tile": 1, "properties": now})
        dialog.width.set("x")
        dialog.accept()
        self.assertEqual((dialog.problem.get(), dialog.winfo_exists()), ("Width: enter a whole number", 1))
        dialog.width.set("8")
        dialog.accept()
        self.assertEqual((dialog.result["size"], dialog.winfo_exists()), ((8, 4), 0))
        dialog = NewMapDialog(app, app, KEY)
        self.assertEqual(dialog.values(), {"name": "", "number": 8, "size": (20, 15), "tile": 1})
        dialog.copy.set(True)
        dialog.show_kind()
        self.assertEqual((dialog.values()["size"], str(dialog.tile_button["state"])), (None, "disabled"))
        dialog.destroy()
        dialog = NewDoorDialog(app, app, KEY, 1, 1, KEY, 2, 2)
        self.assertEqual(dialog.values(), (Arrival(KEY, 2, 2, UP), (2, 3, Arrival(KEY, 1, 2, DOWN))))
        self.assertIn("leads to tile 1, 2", dialog.back_note.get())
        dialog.facing.set("Left")
        self.assertEqual(dialog.back()[:2], (3, 2))
        dialog.place, dialog.to = (KEY, 3, 1), (KEY, 0, 2)
        self.assertIsNone(dialog.back())
        with self.assertRaisesRegex(ValueError, "no room"):
            dialog.values()
        dialog.both.set(False)
        self.assertIsNone(dialog.values()[1])
        dialog.destroy()
        dialog = TileChooser(app, app, self.project.map(KEY).info, 1)
        dialog.click(type("Event", (), {"x": dialog.cell * 2 + 1, "y": dialog.cell + 1}))
        self.assertEqual(dialog.values(), 18)
        dialog.destroy()

    def test_a_door_with_its_way_back_is_one_step(self):
        app = self.app()
        app.new_map(answer={"name": "", "number": 8, "size": (6, 5), "tile": 50})
        app.open_other_map(KEY)
        to = Arrival(NEW, 2, 2, UP)
        self.assertEqual(app.new_door((0, 0), (NEW, 2, 2), (to, way_back(KEY, 0, 0, to))), KEY)
        self.assertEqual((app.event_list.curselection(), len(contents(self.project, NEW))), ((3,), 1))
        window = app.open_event_window(3)
        self.assertIn("Destination: Map 8 at 2,2", [row.text for row in window.rows])
        app.open_other_map(NEW)
        app.undo()                                  # the map on the screen is the other one of the two
        self.assertEqual((contents(self.project), contents(self.project, NEW), app.events), (EVENTS, [], []))

    def test_the_menu_and_a_refusal(self):
        app = self.app()
        menu = app.build_map_menu(KEY)
        states = {menu.entrycget(i, "label"): menu.entrycget(i, "state") for i in range(menu.index("end") + 1)
                  if menu.type(i) == "command"}
        self.assertEqual((states["Delete map"], states["New map..."]), ("disabled", "normal"))
        self.asked.return_value = False
        self.assertIsNone(app.new_map(answer={"name": "", "number": 8, "size": None, "tile": 0}))
        self.assertEqual((self.project.edits, app.undo_stack), ({}, []))
        with patch.object(app, "error") as error:
            app.new_map(answer={"name": "", "number": 7, "size": None, "tile": 0})
        self.assertIn("already", str(error.call_args.args[0]))


if __name__ == "__main__":
    unittest.main()
