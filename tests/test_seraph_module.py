"""Synthetic module/1 fixtures. Optional FFOracle dependency, independent of retail files."""
import subprocess
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from ffarchitect import games
from ffarchitect.core.preferences import Workspace, load_workspace, save_workspace
from ffarchitect.games.seraph import MODULE, play
from ffarchitect.games.seraph.battles import choices
from ffarchitect.games.seraph.author import create
from ffarchitect.games.seraph.format import checker, read_json, snapshot, write_json
from ffarchitect.games.seraph.prepare import _complete_disc_tables, _recover_pixel_columns, prepare
from ffarchitect.games.seraph.project import Project

RULES = {"name": "sample", "party": {"active": 2, "reserve": 1, "parties": 1},
         "turns": "ff5-atb", "growth": ["ff5-levels"], "abilities": ["ff5-jobs"],
         "resources": ["mp", "items"], "equipment": "ff5-equipment", "battle": "ff5-battle",
         "monsters": "ff5-ai", "menus": ["items", "status"], "look": "ffseraph"}


def fixture(folder):
    for sub in ("maps", "tilesets", "figures", "tables"):
        (folder / sub).mkdir(parents=True)
    source = {"game": "fixture", "edition": "made up"}
    manifest = {"format": "module/1", "id": "sample", "title": "Cove", "version": "1", "local": True,
                "saves": 1, "sources": [source], "ruleset": RULES, "start": {"map": "pier", "party": [0]},
                "tables": {}}

    def table(name, columns, rows):
        path = f"tables/{name}.json"
        manifest["tables"][name] = path
        write_json(folder / path, {"table": name, "source": dict(source, **{"from": "a fixture"}),
                                   "columns": columns, "rows": [dict(zip(columns, row)) for row in rows]})

    current = hasattr(checker(), "FIGURE_SHEET")
    columns = {"name": "text", "walk": "list:u8", "ticks": "u8"}
    if current:
        table("figures", columns, [("star", [0], 1)])
    else:
        table("figures", {**columns, "cell_w": "u16", "cell_h": "u16", "foot_x": "u16", "foot_y": "u16"},
              [("star", [0], 1, 8, 8, 4, 6)])
    table("characters", {"name": "text", "figure": "ref:figures", "score": "i16", "bag": "list:ref:items"},
          [("Fern", 0, -4, [None, 0])])
    table("items", {"name": "text", "price": "u8"}, [("Pebble", 3), ("Shell", 10)])
    table("bag", {"table": "text", "first": "u16", "many": "u16", "most": "u8"}, [("items", 0, 2, 9)])
    table("starting_bag", {"slot": "u16", "number": "u16", "count": "u8"}, [(0, 0, 2), (1, 1, 3)])
    write_json(folder / "module.json", manifest)
    Image.new("RGBA", (256, 512) if current else (8, 32), "white").save(folder / "figures/star.png")
    image = Image.new("RGBA", (256, 16), "navy")
    image.paste("red", (16, 0, 32, 16))
    image.save(folder / "tilesets/land.png")
    write_json(folder / "maps/pier.json", {"map": "pier", "dots": 16, "size": [3, 2], "sheets": ["land"],
               "start": {"x": 1, "y": 0, "facing": "down"}, "walls": ["#..", "..."],
               "layers": [{"under": True, "tiles": [[1, 2, 0], [1, 1, 1]]},
                          {"under": False, "tiles": [[0, 0, 2], [0, 0, 0]]}]})


class DimensionsPlayerTests(unittest.TestCase):
    old = b"slot turns required one\r\nprovider turns ff7-atb offers [time] needs [] scale ff7 planned\r\n"
    current = old + b"provider turns ffd-atb offers [time] needs [] scale ffd planned\r\n"

    def setUp(self):
        self.project = SimpleNamespace(manifest={"id": "ffd", "ruleset": {"turns": "ffd-atb"}}, build=Mock())

    def test_incompatible_player_stops_before_build(self):
        with patch.object(play.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, self.old)) as run:
            with self.assertRaisesRegex(ValueError, "ffd-atb.*Choose FFSeraph player"):
                play.play(self.project, __file__, "lux-501")
        self.project.build.assert_not_called()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][1:], ["--list-providers"])

    def test_planned_rule_still_checks_then_walks(self):
        results = [subprocess.CompletedProcess([], 0, data, b"")
                   for data in (self.current, b"Module: Sample\nturns: ffd-atb (planned)", b"")]
        with patch.object(play.subprocess, "run", side_effect=results) as run:
            self.assertIn("planned", play.play(self.project, __file__, "lux-501"))
        self.assertEqual([call.args[0][1] for call in run.call_args_list],
                         ["--list-providers", "--check-module", "--module"])
        folder = run.call_args.args[0][2]
        self.project.build.assert_called_once_with(folder, preview="lux-501")
        self.assertEqual(folder, run.call_args_list[1].args[0][2])

    def test_inconclusive_listings_defer_to_module_check(self):
        for listing in (subprocess.CompletedProcess([], 0, b"help"),
                        subprocess.CompletedProcess([], 1, self.old),
                        subprocess.TimeoutExpired([], 5)):
            failure = subprocess.CompletedProcess([], 1, b"", b"Map rejected")
            with self.subTest(listing=listing), patch.object(play.subprocess, "run", side_effect=[listing, failure]) as run:
                with self.assertRaisesRegex(ValueError, "Map rejected"):
                    play.play(self.project, __file__, "lux-501")
                self.assertEqual([call.args[0][1] for call in run.call_args_list], ["--list-providers", "--check-module"])


class Base(unittest.TestCase):
    def setUp(self):
        try:
            self.check = checker()
        except ValueError as exc:
            self.skipTest(str(exc))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "sample"
        self.path = self.root / "game.ffarchitect"
        self.output = self.root / "copy"
        fixture(self.source)
        self.before = snapshot(self.source)
        self.p = MODULE.open_source(self.source)

    def layout(self):
        layout = self.root / "sheets/maps/123.json"
        layout.parent.mkdir(parents=True)
        Image.new("RGBA", (512, 512), "navy").save(layout.parent.parent / "123 tiles.png")
        write_json(layout, {"game": "sample", "map": 123, "sheets": ["123 tiles.png"], "width": 2, "height": 2,
                            "layers": [{"overhead": True, "words": [1, 0, 0, 0]},
                                       {"overhead": False, "words": [0, 1, 2, 0]}]})
        return layout


class ModuleTests(Base):
    def test_remedy_effect_and_amount_are_one_validated_edit(self):
        from ffarchitect.games.seraph.database import remedy_help
        self.assertEqual(remedy_help("both", 3), "Restores 3 HP and 3 MP.")
        self.assertEqual(remedy_help("revive", 10), "Revives with 10 HP.")
        self.assertEqual(remedy_help("", 0), "Battle only.")
        self.p.manifest["ruleset"]["resources"].append("prism-use")
        for name in ("items", "attacks"):
            self.p.tables[name] = {"kinds": {"field": ("text",), "amount": ("u16",)},
                                   "rows": [{"field": "", "amount": 0}]}
            with self.assertRaises(ValueError):
                self.p.set_fields(name, {"0:field": "hp"})
            self.p.set_fields(name, {"0:field": "both", "0:amount": 25})
            saved = self.p.edit_snapshot()
            for bad in ({"0:amount": 0}, {"0:field": "unknown", "0:amount": 5}):
                with self.assertRaises(ValueError):
                    self.p.set_fields(name, bad)
                self.assertEqual(self.p.edits, saved)
            self.p.set_fields(name, {"0:field": "", "0:amount": 0})

    def test_new_exits_keep_source_map_numbers(self):
        self.p.add_room("garden", "pier", 6, 4)
        self.p.tables["maps"] = {"kinds": {"map": ("text",), "number": ("u16",)},
                                 "rows": [{"map": "pier", "number": 45}, {"map": "garden", "number": 100}]}
        columns = {"map": "ref:maps", "x": "u8", "y": "u8", "way": "u8", "to_map": "i32",
                   "to_x": "u8", "to_y": "u8", "to_number": "u16", "there": "u8"}
        for game, extra in (("ffd", {"level": "i8", "start": "u8", "scene": "u8", "event": "u16"}),
                            ("ff3-pixel", {"source_level": "u8", "scene": "text", "script": "u16"})):
            self.p.manifest["id"] = game
            self.p.tables["exits"] = {"kinds": {k: tuple(v.split(":")) for k, v in (columns | extra).items()},
                                      "rows": []}
            self.p.connect(("pier", 2, 0), ("garden", 3, 2))
            from ffarchitect.games.seraph.routes import _layout
            _, rows = _layout(self.p, self.p.edits["routes"])
            self.assertEqual([(r["to_map"], r["to_number"]) for r in rows], [(1, 100), (0, 45)])
            self.assertEqual(rows[0]["scene"], 0 if game == "ffd" else "")
            self.p.disconnect(("pier", 2, 0))

    def test_field_services_and_treasure(self):
        if not hasattr(self.check, "ways"):
            self.skipTest("Requires FFOracle field tables")
        person = dict(kind="person", at=["pier", 0, 1], figure=0, facing=1, speaker="Fern", text="Rest.")
        chest = dict(kind="chest", at=["pier", 1, 1], tile=1, number=-1, count=1)
        for bad in (dict(person, heals=8), dict(person, opens_shop=0), dict(chest, stone=0),
                    dict(chest, gil=0), dict(chest, gil=5, number=0), dict(chest, gil=1, opened=16)):
            with self.assertRaises(ValueError):
                self.p.place_object(bad)
        self.assertNotIn("objects", self.p.edits)
        self.p.place_object(person)
        self.p.place_object(dict(chest, number=1))
        self.p.build(self.output)
        old = Project(self.output)
        self.assertNotIn("gil", old.tables["chests"]["kinds"])
        old.add_room("garden", "pier", 6, 4)
        old.place_object(dict(person, at=["garden", 0, 1], heals=5))
        old.place_object(dict(chest, at=["garden", 1, 1], gil=70000, opened=2))
        old.save(self.path)
        Project.load(self.path).build(self.root / "second")
        new = Project(self.root / "second")
        self.assertEqual([r["heals"] for r in new.tables["people"]["rows"]], [0, 5])
        self.assertEqual([(r["gil"], r["opened"]) for r in new.tables["chests"]["rows"]], [(0, 0), (70000, 2)])
        self.assertEqual(self.before, snapshot(self.source))

    def test_shop_and_materia_require_enabled_providers(self):
        from ffarchitect.games.seraph.objects import rows_for
        self.p.manifest["ruleset"]["resources"].append("ff7-shops")
        self.p.manifest["ruleset"]["abilities"].append("ff7-materia")
        for name in ("shops", "materia"):
            self.p.tables[name] = self.p.tables["items"]
        person = dict(kind="person", at=["pier", 0, 1], figure=0, facing=1, speaker="", text="", opens_shop=1)
        self.p.place_object(person)
        self.p.place_object(dict(kind="chest", at=["pier", 1, 1], tile=1, number=-1, count=1, stone=0))
        rows = {name: data[0] for name, data, _ in rows_for(self.p)}
        self.assertEqual(rows["people"]["opens_shop"], 1)
        self.assertEqual(rows["chests"]["stone"], 0)
        self.assertNotIn("talk", rows)
        for bad in (dict(person, heals=1), dict(person, opens_shop=2)):
            with self.assertRaises(ValueError):
                self.p.place_object(bad)

    def test_field_battles_and_walking_area_round_trip(self):
        manifest = self.p.manifest
        for name, columns, rows in (
                ("monsters", {"name": "text"}, [{"name": "Moth"}]),
                ("battles", {"kinds": "list:u16"}, [{"kinds": []}, {"kinds": [0]}])):
            path = f"tables/{name}.json"
            manifest["tables"][name] = path
            write_json(self.source / path, {"table": name, "source": self.p.tables["items"]["source"],
                                            "columns": columns, "rows": rows})
        write_json(self.source / "module.json", manifest)
        p = Project(self.source)
        self.assertEqual(list(choices(p)), [1])
        self.assertIn("Moth", choices(p)[1])
        p.add_room("garden", "pier", 6, 4)
        p.place_object({"kind": "person", "at": ["garden", 0, 1], "figure": 0, "facing": 3,
                        "speaker": "Guide", "text": "Good morning!", "radius": 2})
        fight = {"kind": "battle", "at": ["garden", 4, 2], "battle": 1, "asked": True, "figure": 0,
                 "facing": 2, "needs": -1, "before": "Ready?", "after": "Done."}
        p.place_object({**fight, "repeat": True})
        for bad in ({"battle": 0}, {"asked": False}, {"needs": 99}, {"repeat": 1},
                    {"repeat": True, "asked": False, "figure": None}):
            with self.assertRaises(ValueError):
                p.place_object({**fight, **bad})
        p.place_object({**fight, "at": ["garden", 5, 1], "asked": False, "figure": None})
        p.save(self.path)
        Project.load(self.path).build(self.output)
        built = Project(self.output)
        walker = built.tables["people"]["rows"][0]
        self.assertEqual([walker[k] for k in ("moves", "area_x", "area_y", "area_wide", "area_high")],
                         [1, 0, 0, 3, 4])
        first, second = built.tables["fights"]["rows"]
        self.assertEqual((first["map"], first["battle"], first["says"], first["after"]), (1, 1, [1], [2]))
        self.assertEqual((first["mark"], second["mark"], second["asked"]), (0, 1, 0))
        self.assertEqual((first["repeat"], second["repeat"]), (1, 0))
        self.assertEqual([r["text"] for r in built.tables["talk"]["rows"]][:3],
                         ["Good morning!", "Ready?", "Done."])

    def test_pixel_layer_survives_as_source_data_and_packed_twin_is_checked(self):
        self.p.add_room("garden", "pier", 6, 4)
        self.p.connect(("pier", 2, 0), ("garden", 3, 2))
        self.p.build(self.output)
        manifest = read_json(self.output / "module.json")
        manifest["id"] = "ff1-pixel"
        origin = {"game": "ff1", "edition": "pixel-remaster-steam"}
        manifest["sources"].append(origin)
        write_json(self.output / "module.json", manifest)
        path = self.output / "tables/exits.json"
        exits = read_json(path)
        exits["source"] = {**origin, "from": "level: the layer it is on"}
        exits["columns"]["level"] = "u8"
        for row in exits["rows"]:
            row["level"] = 2
        write_json(path, exits)
        packed = self.output / "tables.ffmd"
        with self.assertRaisesRegex(ValueError, "packed tables disagree"):
            Project(self.output)
        tables = self.check.read(packed.read_bytes())
        tables["exits"] = self.check.table("exits", exits, {("ff1", "pixel-remaster-steam")})
        packed.write_bytes(self.check.pack(tables))
        before = snapshot(self.output)
        project = Project(self.output)
        self.assertEqual(project.value("exits", 0, "level"), 2)
        project.build(self.root / "updated")
        self.assertEqual(Project(self.root / "updated").value("exits", 0, "source_level"), 2)
        self.assertEqual(snapshot(self.output), before)

    def test_rooms_routes_and_objects_round_trip(self):
        if not hasattr(self.check, "ways"):
            self.skipTest("Requires FFOracle field tables")
        self.p.add_room("garden", "pier", 6, 4)
        self.p.add_room("shed", "garden", 5, 5)
        self.p.paint("garden", {"0:1:1": 1})
        self.p.connect(("pier", 2, 0), ("garden", 3, 2))
        self.p.connect(("garden", 1, 0), ("shed", 2, 2), both=False)
        person = {"kind": "person", "at": ["garden", 2, 2], "figure": 0, "facing": 3,
                  "speaker": "Guide", "text": "Good morning!"}
        chest = {"kind": "chest", "at": ["garden", 4, 2], "tile": 1, "number": 0, "count": 2}
        self.p.place_object(person)
        self.p.place_object(chest)
        self.p.save(self.path)
        restored = Project.load(self.path)
        self.assertEqual(restored.edits, self.p.edits)
        restored.build(self.output)
        built = Project(self.output)
        self.assertEqual(built.map("garden")["sheets"], ["land"])
        self.assertEqual(built.map("garden")["layers"][0]["tiles"][1][1], 1)
        self.assertEqual([r["map"] for r in built.tables["maps"]["rows"]], ["pier", "garden", "shed"])
        self.assertEqual([r["to_map"] for r in built.tables["exits"]["rows"]], [1, 0, 2])
        self.assertEqual(built.tables["people"]["rows"][0]["says"], [0])
        self.assertEqual(built.tables["talk"]["rows"], [{"speaker": "Guide", "text": "Good morning!"}])
        self.assertEqual(built.tables["chests"]["rows"][0]["count"], 2)
        self.assertEqual(self.before, snapshot(self.source))
        from ffd.titles.ffsentinel import tool
        ways = tool("module_ways").Ways(self.output)
        arrived, _ = ways.step(ways.begin, 3)
        self.assertEqual(arrived[:3], (1, 3, 2))
        restored.disconnect(("garden", 3, 2))
        restored.remove_object(("garden", 4, 2))
        self.assertEqual(len(restored.edits["routes"]), 1)
        self.assertEqual(restored.edits["objects"], [person])

    def test_invalid_connections_and_objects_are_atomic(self):
        self.p.add_room("room", "pier", 4, 4)
        self.p.connect(("pier", 2, 0), ("room", 2, 2))
        before = self.p.edit_snapshot()
        for origin, target in ((("pier", 0, 0), ("room", 0, 0)), (("pier", 1, 1), ("room", 5, 1)),
                               (("pier", 1, 1), ("room", 2, 2))):
            with self.assertRaises(ValueError):
                self.p.connect(origin, target)
        with self.assertRaises(ValueError):
            self.p.paint("room", {"wall:2:2": "#"})
        with self.assertRaises(ValueError):
            self.p.place_object({"kind": "chest", "at": ["room", 1, 1], "tile": 1, "number": 0, "count": 10})
        with self.assertRaises(ValueError):
            self.p.place_object({"kind": "person", "at": ["pier", 2, 0], "figure": 0, "facing": 1,
                                 "speaker": "", "text": "Hello"})
        self.assertEqual(self.p.edits, before)

    def test_mix_look_keeps_the_base_scale_and_copies_named_assets(self):
        if not hasattr(self.check, "LOOK_COLUMNS") or not hasattr(self.check, "FIGURE_SHEET"):
            self.skipTest("Requires current FFOracle look sheets")
        manifest = read_json(self.source / "module.json")
        manifest["tables"]["look"] = "tables/look.json"
        manifest["tables"]["menu_sounds"] = "tables/menu_sounds.json"
        manifest["ruleset"]["look"] = "ff7-look"
        write_json(self.source / "module.json", manifest)
        write_json(self.source / "tables/menu_sounds.json", {"table": "menu_sounds",
                   "source": self.p.tables["items"]["source"], "columns": {"event": "text", "sound": "text"},
                   "rows": []})
        (self.source / "icons").mkdir()
        for stem in ("frame", "pointer"):
            Image.new("RGBA", (3, 3), "orange").save(self.source / "icons" / (stem + ".png"))
        row = {"name": "Autumn", "frame": "frame", "hand": "pointer", "corner": 1, "inset": 1,
               "corners": [0] * 12, "ink": [255] * 3, "ink_heading": [255] * 3,
               "ink_dim": [128] * 3, "ink_shadow": []}
        write_json(self.source / "tables/look.json", {"table": "look", "source": self.p.tables["items"]["source"],
                   "columns": {key: ":".join(kind) for key, kind in self.check.LOOK_COLUMNS.items()}, "rows": [row]})
        donor = Project(self.source)
        base = create(self.root, "base", "Base", starter=True)
        mixed = create(self.root, "mix", "Mix", base=base, donor=donor, donor_look=True)
        self.assertEqual(mixed.manifest["ruleset"], {**base.manifest["ruleset"], "look": "ff7-look"})
        self.assertEqual(mixed.initial_map, "court")
        self.assertTrue(mixed.manifest["local"])
        self.assertEqual(snapshot(self.source), donor.digest)
        self.assertEqual(snapshot(base.source), base.digest)
        for key in ("hand", "frame"):
            path = mixed.source / "icons" / (mixed.value("look", 0, key) + ".png")
            self.assertEqual(path.read_bytes(), (self.source / "icons" / (row[key] + ".png")).read_bytes())

    def test_pixel_recovery_keeps_real_data(self):
        manifest = {"tables": {"people": "tables/people.json", "chests": "tables/chests.json"}}
        people = {"source": {"from": "Synthetic"}, "columns": {"keeps": "list:u16", "heals": "u8"},
                  "rows": [{"keeps": 0, "heals": 0}, {"keeps": 0, "heals": 1}]}
        chests = {"source": {"from": "Synthetic"}, "columns": {"stone": "i32"}, "rows": [{"stone": 0}]}
        for name, data in (("people", people), ("chests", chests)):
            write_json(self.source / manifest["tables"][name], data)
        failure = subprocess.CompletedProcess([], 1, b"", b"module_check.Wrong: people row 0, keeps: a list")
        self.assertTrue(_recover_pixel_columns(self.source, manifest, failure))
        self.assertEqual(read_json(self.source / "tables/people.json")["rows"], [{"heals": 0}, {"heals": 1}])
        self.assertEqual(read_json(self.source / "tables/chests.json")["rows"], [{}])

    def test_clipped_famicom_world_tile_cannot_be_painted(self):
        manifest = read_json(self.source / "module.json")
        manifest["sources"].append({"game": "ff3", "edition": "nes-japan"})
        write_json(self.source / "module.json", manifest)
        Image.new("RGBA", (256, 128), "navy").save(self.source / "tilesets/land.png")
        data = self.p.map("pier")
        data["layers"][0]["tiles"][0][0] = 128
        write_json(self.source / "maps/pier.json", data)
        project = Project(self.source)
        with self.assertRaisesRegex(ValueError, "Choose a tile"):
            project.paint("pier", {"0:1:0": 128})
        project.build(self.output)
        self.assertEqual(Project(self.output).map("pier"), data)

    def test_create_starter_empty_and_mix_preserve_sources_and_edits(self):
        if not hasattr(self.check, "FIGURE_SHEET"):
            self.skipTest("Requires current FFOracle figure sheets")
        blank = create(self.root, "blank", "Blank")
        self.assertEqual(blank.maps, ())
        self.assertIsNone(blank.initial_map)
        starter = create(self.root, "starter", "First room", starter=True)
        self.assertEqual(starter.initial_map, "court")
        starter.paint("court", {"wall:4:6": "#"})
        starter.set_fields("characters", {"0:name": "Firefly"})
        mix = create(self.root, "mix", "Mix", base=starter, donor=self.p,
                     donor_map="pier", donor_figure=0, begin=True)
        self.assertEqual(mix.initial_map, "pier")
        self.assertTrue(mix.manifest["local"])
        self.assertEqual(mix.map("court")["walls"][6][4], "#")
        self.assertEqual(mix.map("pier")["walls"], self.p.map("pier")["walls"])
        self.assertEqual(mix.value("characters", 0, "name"), "Firefly")
        self.assertEqual(mix.value("characters", 0, "figure"), 1)
        self.assertEqual(snapshot(self.source), self.before)
        self.assertEqual(snapshot(starter.source), starter.digest)
        mix.save(self.path)
        Project.load(self.path).build(self.output)
        self.assertEqual(Project(self.output).map("pier"), mix.map("pier"))

    def test_empty_to_own_art_and_invalid_combinations(self):
        if not hasattr(self.check, "FIGURE_SHEET"):
            self.skipTest("Requires current FFOracle figure sheets")
        blank = create(self.root, "blank", "Empty")
        room = create(self.root, "home", "Home", base=blank, tileset=self.source / "tilesets/land.png",
                      figure=self.source / "figures/star.png", size=(10, 7), dots=16, character="Pip")
        self.assertEqual(room.map("room")["size"], [10, 7])
        self.assertEqual(room.value("characters", 0, "name"), "Pip")
        self.assertEqual(room.initial_map, "room")
        rules = dict(room.manifest["ruleset"], turns="ff5-atb")
        with self.assertRaisesRegex(ValueError, "scale"):
            create(self.root, "bad", "Bad", base=room, rules=rules)
        self.assertFalse((self.root / "bad").exists())
        with self.assertRaises(ValueError):
            create(self.root, "bad", "Bad", base=room, donor=self.p, donor_map="pier", map_name="../escape")
        self.assertFalse((self.root / "bad").exists())
        self.assertEqual(snapshot(self.source), self.before)

    def test_f9_separates_player_library_from_installed_files(self):
        program = self.root / "test.exe"
        program.touch()
        (self.root / "font.ttf").touch()
        library = self.root / "library"
        library.mkdir()
        (library / "save").write_bytes(b"original")

        def run(args, **kw):
            if args[1] == "--module":
                self.assertNotEqual(args[0].parent, program.parent)
                self.assertTrue((args[0].parent / "font.ttf").is_file())
                saves = args[0].parent / "library"
                saves.mkdir()
                (saves / "save").write_bytes(b"test")
            return subprocess.CompletedProcess(args, 0, b"Module: Sample", b"")

        with patch.object(play.subprocess, "run", side_effect=run):
            play.play(self.p, program, "pier")
        self.assertEqual((library / "save").read_bytes(), b"original")

    def test_inventory_matches_the_item_provider(self):
        for table, field, value in (("bag", "table", "missing"), ("bag", "many", 3), ("bag", "most", 2),
                                    ("starting_bag", "slot", 1), ("starting_bag", "number", 1),
                                    ("starting_bag", "number", 4), ("starting_bag", "count", 10)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.p.set_fields(table, {f"0:{field}": value})
            self.assertEqual(self.p.edits["tables"], {})
        self.p.set_fields("starting_bag", {"0:count": 9})
        self.p.build(self.output)
        self.assertEqual(Project(self.output).value("starting_bag", 0, "count"), 9)

    def test_legacy_inventory_is_added_only_to_a_checked_copy(self):
        if "bag" not in self.check.providers()["slots"]["resources"]["providers"]["items"].get("tables", []):
            self.skipTest("FFOracle predates the inventory provider")
        manifest = self.p.manifest
        manifest["id"] = "ff5-advance"
        for name in ("bag", "starting_bag"):
            (self.source / manifest["tables"].pop(name)).unlink()
            self.p.tables.pop(name)
        write_json(self.source / "module.json", manifest)
        (self.source / "tables.ffmd").write_bytes(self.check.pack(self.p.tables))
        before = snapshot(self.source)
        legacy = Project(self.source)
        self.assertTrue(legacy.empty_inventory)
        legacy.set_fields("items", {"1:price": 7})
        legacy.build(self.output)
        built = Project(self.output)
        self.assertEqual(built.value("items", 1, "price"), 7)
        self.assertTrue(built.empty_inventory)
        self.assertEqual(built.tables["bag"]["rows"], [])
        self.assertEqual(built.tables["starting_bag"]["rows"], [])
        self.assertEqual(snapshot(self.source), before)
        (self.source / "tables.ffmd").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            Project(self.source)

    def test_registry_and_noop_rebuild(self):
        self.assertIs(games.module_for(self.source), MODULE)
        self.assertEqual(games.default_module().key, "ffd")
        self.p.build(self.output)
        self.assertEqual(self.before, snapshot(self.source))
        self.assertEqual(self.p.map("pier"), Project(self.output).map("pier"))
        self.assertEqual((self.output / "ffseraph-game.txt").read_text(), self.check.card(self.p.manifest))
        self.assertEqual((self.output / "tables.ffmd").read_bytes(), self.check.pack(self.p.tables))
        for file in self.source.rglob("*"):
            if file.is_file():
                self.assertEqual(file.read_bytes(), (self.output / file.relative_to(self.source)).read_bytes())

    def test_dimensions_copy_keeps_the_two_project_types_separate(self):
        tool = self.root / "tools/ffd_module.py"
        tool.parent.mkdir()
        tool.touch()
        assets = self.root / "android"
        assets.mkdir()
        (assets / "boot_data.dat").touch()

        def run(script, args, folder):
            self.assertEqual(script, tool)
            self.assertEqual(args[:4], ["--android", assets, "--maps", "all"])
            fixture(args[-1])
            manifest = args[-1] / "module.json"
            write_json(manifest, {**read_json(manifest), "id": "ffd"})
            return subprocess.CompletedProcess(args, 0)

        with patch("ffarchitect.games.seraph.prepare._run", side_effect=run), \
                patch("ffarchitect.games.seraph.prepare.oracle_root", return_value=self.root):
            project = prepare("ffd", assets, self.root, maps="all")
        self.assertIs(games.module_for(assets), games.default_module())
        self.assertIs(games.module_for(project.source), MODULE)
        project.save(self.path)
        self.assertIs(games.module_for_project(self.path), MODULE)
        self.assertEqual(Project.load(self.path).manifest["id"], "ffd")
        self.assertEqual(list(assets.iterdir()), [assets / "boot_data.dat"])

    def test_map_and_database_saved_then_built(self):
        self.p.paint("pier", {"start": {"x": 2, "y": 1, "facing": "right"}, "wall:1:0": "#", "1:2:1": 1})
        self.p.set_fields("characters", {"0:score": -200, "0:bag": [1, 0, None], "0:name": "Test\n春"})
        self.p.save(self.path)
        self.assertIs(games.module_for_project(self.path), MODULE)
        loaded = MODULE.load_project(self.path)
        loaded.build(self.output)
        self.assertEqual(self.before, snapshot(self.source))
        data = self.check.map_read((self.output / "maps/pier.map").read_bytes())
        self.assertEqual((data["walls"], data["start"]["x"], data["layers"][1]["tiles"][1][2]), (["##.", "..."], 2, 1))
        table = self.check.read((self.output / "tables.ffmd").read_bytes())["characters"]
        self.assertEqual(table["rows"][0], {"name": "Test\n春", "score": -200, "bag": [1, 0, None], "figure": 0})

    def test_stroke_and_form_refusals_are_atomic(self):
        for key, value in (("wall:1:0", "#"), ("wall:-1:0", "."), ("wall:3:0", "#"), ("1:0:1", 16),
                           ("1:0:1", 257), ("2:0:1", 1), ("0:0:0", True), ("start", {"x": 0, "y": 0, "facing": "up"})):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.p.paint("pier", {"wall:0:1": "#", key: value})
        for key, value in (("0:bag", [0, 2]), ("0:bag", [-1]), ("0:score", 32768), ("0:figure", None),
                           ("0:score", True), ("2:name", "x"), ("0:name", "x\0"), ("0:bad", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.p.set_fields("characters", {"0:name": "Changed", key: value})
        self.assertEqual((self.p.edits["maps"], self.p.edits["tables"]), ({}, {}))
        self.p.paint("pier", {"wall:0:0": "."})
        self.p.paint("pier", {"wall:0:0": "#"})
        self.assertEqual(self.p.edits["maps"], {})

    def test_changed_source_and_tampered_edits(self):
        self.p.save(self.path)
        data = read_json(self.path)
        data["edits"]["tables"]["items"] = {"1:price": -1}
        write_json(self.path, data)
        with self.assertRaises(ValueError):
            Project.load(self.path)
        self.p.save(self.path)
        (self.source / "README.txt").write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            Project.load(self.path)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.p.build(self.output)
        self.assertFalse(self.output.exists())

    def test_refuse_unsafe_paths_and_existing_destinations(self):
        self.output.mkdir()
        self.path.write_text('{"format":"ffarchitect","game":"ffd"}')
        for path in (self.source, self.source / "inside", self.output):
            with self.assertRaises(ValueError):
                self.p.build(path)
        for path in (self.source / "inside.ffarchitect", self.path, self.root / "main.obb"):
            with self.assertRaises(ValueError):
                self.p.save(path)
        self.assertEqual(read_json(self.path)["game"], "ffd")
        self.assertEqual(self.before, snapshot(self.source))
        for name in ("../outside.json", "C:outside.json", "tables/../a.json", "tables/x.json:stream"):
            manifest = self.p.manifest
            manifest["tables"]["items"] = name
            write_json(self.source / "module.json", manifest)
            with self.assertRaisesRegex(ValueError, "separate"):
                Project(self.source)

    def test_reject_stale_twins_and_failed_publication(self):
        with patch.object(self.check, "pack", return_value=b"damaged"), self.assertRaises(ValueError):
            self.p.build(self.output)
        self.assertFalse(self.output.exists())
        self.p.build(self.output)
        (self.output / "tables.ffmd").write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            Project(self.output)
        (self.source / "maps/pier.map").write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            Project(self.source)

    def test_import_layout_with_draft_walls_and_references(self):
        path = self.layout()
        self.p.import_layout("hill", path)
        self.assertEqual(self.p.map("hill")["walls"], ["#.", ".#"])
        self.assertTrue(self.p.map("hill")["layers"][0]["under"])
        self.p.begin_on("hill")
        self.p.save(self.path)
        loaded = Project.load(self.path)
        loaded.build(self.output)
        self.assertEqual(Project(self.output).initial_map, "hill")
        self.assertTrue((self.output / "tilesets/hill-1.png").is_file())
        self.assertEqual(self.before, snapshot(self.source))
        path.write_text(path.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "changed"):
            Project.load(self.path)
        with self.assertRaisesRegex(ValueError, "changed"):
            loaded.build(self.root / "again")

    def test_layout_cannot_escape_or_overwrite(self):
        path = self.layout()
        for name in ("pier", "../hill", "a.bad", "mc80_0"):
            with self.assertRaises(ValueError):
                self.p.import_layout(name, path)
        data = read_json(path)
        for filename in ("../escape.png", "x:y.png", "C:\\bad.png", "/bad.png"):
            data["sheets"] = [filename]
            write_json(path, data)
            with self.assertRaises(ValueError):
                self.p.import_layout("hill", path)
        self.assertEqual(self.p.maps, ("pier",))

    def test_only_a_unique_exact_source_match_supplies_walls_and_start(self):
        layout = self.layout()
        source = self.p.import_layout("hill", layout)
        self.assertIsNone(source)
        self.p.paint("hill", {"wall:0:0": ".", "start": {"x": 0, "y": 0, "facing": "left"}})
        self.p.build(self.output)
        p = Project(self.output)
        self.assertEqual(p.import_layout("again", layout), "hill")
        self.assertEqual(p.map("again")["start"]["facing"], "left")
        self.assertEqual(p.map("again")["walls"], ["..", ".#"])
        p.paint("hill", {"wall:0:1": "#", "start": {"x": 1, "y": 0, "facing": "right"}})
        p.paint("again", {"wall:1:1": "."})
        p.save(self.path)
        restored = Project.load(self.path)
        self.assertEqual(restored.map("again"), p.map("again"))
        restored.build(self.root / "both")
        built = Project(self.root / "both")
        self.assertEqual(built.map("again"), p.map("again"))
        self.assertEqual(built.map("hill"), p.map("hill"))
        self.assertIsNone(built.import_layout("ambiguous", layout))
        self.assertEqual(built.map("ambiguous")["walls"], ["#.", ".#"])
        Image.new("RGBA", (512, 512), "red").save(layout.parent.parent / "123 tiles.png")
        self.assertIsNone(p.import_layout("different", layout))
        self.assertEqual(p.map("different")["walls"], ["#.", ".#"])

    def test_walk_uses_checked_temporary_copy_and_the_selected_map(self):
        self.p.import_layout("hill", self.layout())
        calls = []

        def run(args, **kw):
            calls.append(args)
            self.assertEqual(Project(args[-1]).initial_map, "hill")
            return subprocess.CompletedProcess(args, 0, b"Module: Sample", b"No menu" if args[1] == "--module" else b"")

        with patch.object(play.subprocess, "run", side_effect=run):
            self.assertIn("No menu", play.play(self.p, __file__, "hill"))
        self.assertEqual([args[1] for args in calls], ["--check-module", "--module"])
        self.assertFalse(calls[0][-1].exists())
        self.assertEqual(self.p.edits["begin"], "pier")
        self.assertEqual(self.before, snapshot(self.source))

    def test_old_player_never_gets_walk_request(self):
        with patch.object(play.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"help", b"")) as run:
            with self.assertRaisesRegex(ValueError, "module support"):
                play.play(self.p, __file__, "pier")
            self.assertEqual(run.call_count, 1)

    def test_check_only_preserves_start_and_never_opens_window(self):
        result = subprocess.CompletedProcess([], 0, b"Module: Sample\nMenus: planned", b"")
        with patch.object(play.subprocess, "run", return_value=result) as run:
            self.assertIn("planned", play.play(self.p, __file__))
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][1], "--check-module")

    def test_build_checks_tiles_on_an_unvisited_map(self):
        data = self.p.map("pier")
        data["map"] = "elsewhere"
        data["layers"][0]["tiles"][0][0] = 77
        write_json(self.source / "maps/elsewhere.json", data)
        project = Project(self.source)
        with self.assertRaisesRegex(ValueError, "outside sheet"):
            project.build(self.output)
        self.assertFalse(self.output.exists())

    def test_importers_use_only_the_requested_inputs_and_new_folders(self):
        rom = self.root / "sample.gba"
        rom.write_bytes(b"fixture")
        dump = self.root / "data"
        dump.mkdir()
        for edition, source, flag in (("ff4-advance", rom, "--gba"), ("ff5-advance", rom, "--gba"),
                                      ("ff5-android", dump, "--android"), ("ff6-advance", rom, "--gba"),
                                      ("ff7", rom, "--disc")):
            def run(args, **kw):
                self.assertEqual(args[args.index(flag)+1], source)
                if edition == "ff7":
                    self.assertEqual(args[args.index("--ffrk")+1], dump)
                else:
                    self.assertIn("tables,maps", args)
                    self.assertEqual("--look" in args, edition != "ff6-advance")
                staged = args[-1]
                self.assertFalse(staged.exists())
                fixture(staged)
                file = staged / "module.json"
                write_json(file, {**read_json(file), "id": edition})
                return subprocess.CompletedProcess(args, 0)

            with self.subTest(edition=edition), patch("subprocess.run", side_effect=run) as invoke, \
                    patch("ffarchitect.games.seraph.prepare.oracle_root", return_value=self.root):
                tool = self.root / ("tools/ff7_module.py" if edition == "ff7" else
                                    f"ffd/titles/ffsentinel/tools/{edition[:3]}_module.py")
                tool.parent.mkdir(parents=True, exist_ok=True)
                tool.touch()
                project = prepare(edition, source, self.root, dump)
                self.assertEqual(project.source, self.root / edition)
                self.assertEqual(snapshot(project.source), project.digest)
                with self.assertRaises(ValueError):
                    prepare(edition, source, self.root, dump)
                invoke.assert_called_once()
        self.assertEqual(rom.read_bytes(), b"fixture")
        self.assertEqual(list(dump.iterdir()), [])

    def test_failed_import_never_publishes_files(self):
        result = subprocess.CompletedProcess([], 1, b"", b"invalid data")
        with patch("subprocess.run", return_value=result), self.assertRaises(ValueError):
            prepare("ff5-android", self.source, self.root)
        self.assertFalse((self.root / "ff5-android").exists())

    def test_advance_can_explicitly_request_android_walls(self):
        rom = self.root / "source.gba"
        rom.touch()
        android = self.root / "android"
        android.mkdir()
        tool = self.root / "ffd/titles/ffsentinel/tools/ff5_module.py"
        tool.parent.mkdir(parents=True)
        tool.touch()
        with self.assertRaises(ValueError):
            prepare("ff5-advance", rom, self.root, walls=android)
        for name in ("boot_data_ad.dat", "mpkh0.dat"):
            (android / name).touch()

        def run(tool, args, folder):
            self.assertEqual(args[args.index("--gba")+1], rom)
            self.assertEqual(args[args.index("--android")+1], android)
            self.assertEqual(args[args.index("--look")+1], "advance")
            fixture(args[-1])
            path = args[-1] / "module.json"
            write_json(path, {**read_json(path), "id": "ff5-advance"})
            return subprocess.CompletedProcess(args, 0)

        with patch("ffarchitect.games.seraph.prepare._run", side_effect=run), \
                patch("ffarchitect.games.seraph.prepare.oracle_root", return_value=self.root):
            project = prepare("ff5-advance", rom, self.root, walls=android)
            self.assertIn({"game": "ff5", "edition": "android"}, project.manifest["sources"])
            self.assertEqual(project.digest, snapshot(project.source))

    def test_supplementary_disc_tables_must_agree_with_the_export(self):
        manifest = self.p.manifest
        sentinel = self.root / "sentinel"
        (sentinel / "tools").mkdir(parents=True)
        (sentinel / "tools/ff7_module_tables.py").touch()
        other = self.root / "disc/tables"
        other.mkdir(parents=True)
        for name in ("bag", "starting_bag"):
            (self.source / manifest["tables"].pop(name)).rename(other / (name + ".json"))
        write_json(other / "new_game.json", {"table": "new_game"})
        people = read_json(self.source / manifest["tables"]["characters"])
        people["columns"].pop("figure")
        people["rows"][0].pop("figure")
        write_json(other / "characters.json", people)
        items = read_json(self.source / manifest["tables"]["items"])
        write_json(other / "items.json", {**items, "rows": []})
        with patch.dict("os.environ", {"FFSENTINEL_DIR": str(sentinel)}), \
                patch("ffarchitect.games.seraph.prepare._run", return_value=subprocess.CompletedProcess([], 0)):
            with self.assertRaisesRegex(ValueError, "disagree"):
                _complete_disc_tables(self.source, self.path, manifest)
            self.assertFalse((self.source / "tables/bag.json").exists())
            write_json(other / "items.json", items)
            _complete_disc_tables(self.source, self.path, manifest)
            self.assertTrue({"bag", "starting_bag", "new_game"} <= read_json(self.source / "module.json")["tables"].keys())

    def test_optional_reader_is_not_a_dimensions_requirement(self):
        import sys
        with patch.dict(sys.modules, {"ffd.titles.ffsentinel": None}):
            with self.assertRaisesRegex(ValueError, "FFORACLE_DIR"):
                MODULE.open_source(self.source)
            self.assertIs(games.module_for(self.root), games.module("ffd"))


class WindowTests(Base):
    def test_existing_locations_open_the_exact_database_row(self):
        if not hasattr(self.check, "ways"):
            self.skipTest("Requires FFOracle field tables")
        self.p.add_room("room", "pier", 6, 5)
        self.p.connect(("pier", 2, 0), ("room", 3, 2))
        self.p.place_object({"kind": "person", "at": ["room", 2, 2], "figure": 0, "facing": 1,
                             "speaker": "Guide", "text": "Good morning"})
        self.p.place_object({"kind": "chest", "at": ["room", 4, 2], "tile": 1, "number": 0, "count": 2})
        self.p.build(self.output)
        app = self.window()
        app.set_project(Project(self.output))
        app.show_map("room")
        for tool, x, table, row in (("Exit", 3, "exits", 1), ("Person", 2, "people", 0), ("Chest", 4, "chests", 0)):
            app.tool.set(tool)
            app.tool_changed()
            px = app.surface.px
            app.press(SimpleNamespace(x=(x+.5)*px-app.canvas.canvasx(0), y=2.5*px-app.canvas.canvasy(0)))
            db = app.tool_window("database")
            self.assertEqual((db.name, db.index), (table, row))
        self.assertFalse(app.dirty)

    def test_open_from_module_library(self):
        app = self.window()
        with patch("tkinter.filedialog.askdirectory", return_value=str(self.root)), \
                patch("ffarchitect.games.seraph.window.choose_label", return_value="Cove  [sample]") as picker:
            app.open_library()
        self.finish_job(app)
        self.assertEqual(picker.call_args.args[2], {"Cove  [sample]": self.source})
        self.assertEqual(app.project.source, self.source)
        self.assertEqual(app.current, "pier")

    def window(self):
        self.workspace = self.root / "workspace.json"
        save_workspace(self.workspace, Workspace(zoom=3, modules={"ffd": {"keep": "yes"}}))
        try:
            app = MODULE.open_window(self.workspace)
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.p)
        app.update_idletasks()
        return app

    def finish_job(self, app):
        deadline = time.monotonic() + 10
        while app.job is not None and time.monotonic() < deadline:
            app.update()
            time.sleep(.01)
        self.assertIsNone(app.job)

    def test_load_and_build_in_background_preserve_later_edits(self):
        app = self.window()
        self.p.save(self.path)
        app.load_path("project", self.path)
        self.finish_job(app)
        self.assertEqual(app.path, self.path)
        self.output.mkdir()
        with patch("tkinter.filedialog.askdirectory", return_value=str(self.output)):
            app.build()
        self.assertFalse(app.can_close())
        app.apply_edit("field", "items", lambda: app.project.set_fields("items", {"0:price": 55}))
        self.finish_job(app)
        self.assertEqual(Project(self.output / "sample").value("items", 0, "price"), 3)
        self.assertEqual(app.project.value("items", 0, "price"), 55)
        self.assertTrue(app.dirty)

    def test_redo_import_then_undo_an_edit_does_not_mutate_saved_history(self):
        app = self.window()
        path = self.layout()
        app.apply_edit("layout", "hill", lambda: app.project.import_layout("hill", path))
        app.apply_edit("map", "hill", lambda: app.project.paint("hill", {"wall:0:0": "."}))
        app.apply_edit("map", "hill", lambda: app.project.paint("hill", {"wall:1:1": "."}))
        for _ in range(3):
            app.undo()
        self.assertEqual(app.project.maps, ("pier",))
        app.redo()
        app.redo()
        self.assertEqual(app.data["walls"], ["..", ".#"])
        app.redo()
        self.assertEqual(app.data["walls"], ["..", ".."])

    def test_window_paint_history_zoom_and_database(self):
        app = self.window()
        self.assertEqual(app.current, "pier")
        self.assertNotEqual(app.surface.pixel(8, 8)[:3], (255, 0, 0))   # wall overlay
        app.walls.set(False)
        app.render()
        self.assertEqual(app.surface.pixel(8, 8)[:3], (255, 0, 0))
        app.set_zoom(2)
        self.assertEqual(app.surface.px, 32)
        app.tool.set("Wall")
        app.tool_changed()
        point = SimpleNamespace(x=16-app.canvas.canvasx(0), y=48-app.canvas.canvasy(0))
        app.press(point)
        app.release()
        self.assertEqual(app.data["walls"][1], "#..")
        self.assertTrue(app.dirty)
        app.undo()
        self.assertFalse(app.dirty)
        app.redo()
        app.open_database()
        db = app.tool_window("database")
        db.change("0:score", 11)
        self.assertEqual(self.p.value("characters", 0, "score"), 11)
        app.undo()
        self.assertEqual(self.p.value("characters", 0, "score"), -4)
        app.rules()
        app.save_workspace_now()
        settings, _warning = load_workspace(self.workspace)
        self.assertEqual((settings.zoom, settings.modules["ffd"], settings.modules["seraph"]["zoom"]),
                         (3, {"keep": "yes"}, "2"))
        app.set_project(Project(self.source))
        self.assertIsNone(app.tool_window("database"))

    def test_mark_matching_tiles_in_one_step_without_blocking_start(self):
        app = self.window()
        app.tool.set("Wall")
        app.match_tiles.set(True)
        app.tool_changed()
        app.layer.current(1)
        app.press(SimpleNamespace(x=8-app.canvas.canvasx(0), y=24-app.canvas.canvasy(0)))
        self.assertEqual(app.data["walls"], ["#..", "###"])
        app.undo()
        self.assertEqual(app.data["walls"], ["#..", "..."])
        self.assertFalse(app.dirty)

    def test_walking_levels_keep_independent_walls_and_lifts(self):
        if not hasattr(self.check, "LEVELS"):
            self.skipTest("Requires a module checker with walking levels")
        path = self.source / "maps/pier.json"
        data = read_json(path)
        data.update(lifts=["...", "1.."], levels=[{"walls": ["...", "..."], "lifts": ["...", "..0"]}])
        write_json(path, data)
        self.p = Project(self.source)
        app = self.window()
        self.assertEqual(app.level.current(), 0)
        app.level.current(1)
        app.change_level()
        self.assertTrue(app.canvas.find_withtag("lift"))
        app.tool.set("Wall")
        app.tool_changed()
        app.press(SimpleNamespace(x=24-app.canvas.canvasx(0), y=8-app.canvas.canvasy(0)))
        app.release()
        self.assertEqual(app.data["levels"][0]["walls"][0], ".#.")
        self.assertEqual(app.data["walls"], data["walls"])
        app.undo()
        self.assertEqual(app.data["levels"], data["levels"])
        app.redo()
        self.p.save(self.path)
        Project.load(self.path).build(self.output)
        self.assertEqual(Project(self.output).map("pier"), app.data)
        with self.assertRaises(ValueError):
            self.p.paint("pier", {"wall2:1:0": "#"})

    def test_directional_walls_render_and_round_trip(self):
        if "+" not in self.check.WALLS:
            self.skipTest("FFOracle predates directional walls")
        from ffarchitect.games.seraph.map_panel import SIDE_MARKS, wall_label
        app = self.window()
        app.tool.set("Sides")
        app.sides.current(SIDE_MARKS.index("5"))
        app.tool_changed()
        point = SimpleNamespace(x=8-app.canvas.canvasx(0), y=24-app.canvas.canvasy(0))
        app.press(point)
        app.release()
        self.assertEqual(app.data["walls"][1], "5..")
        self.assertEqual(wall_label("5"), "Open up, left")
        self.assertEqual(app.surface.pixel(14, 24)[:3], (255, 150, 54))
        self.assertNotEqual(app.surface.pixel(1, 24)[:3], (255, 150, 54))
        app.undo()
        self.assertEqual(app.data["walls"][1], "...")
        app.redo()
        self.p.paint("pier", {"wall:1:1": "+", "wall:2:1": "0"})
        for bad in ("f", "F", "", "1a", True):
            with self.assertRaises(ValueError):
                self.p.paint("pier", {"wall:1:1": bad})
        self.p.save(self.path)
        Project.load(self.path).build(self.output)
        self.assertEqual(Project(self.output).map("pier")["walls"][1], "5+0")

    def test_import_undo_redo_and_return_to_dimensions(self):
        app = self.window()
        with patch("tkinter.filedialog.askopenfilename", return_value=str(self.layout())), \
                patch("tkinter.simpledialog.askstring", return_value="hill"):
            app.import_layout()
        app.begin()
        self.assertEqual(app.current, "hill")
        app.undo()
        app.undo()
        self.assertEqual((app.current, app.dirty), ("pier", False))
        app.redo()
        self.assertEqual(app.current, "hill")
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(self.path)):
            app.save_project()
        self.assertEqual(Project.load(self.path).maps, ("pier", "hill"))
        other = self.root / "other"
        other.mkdir()
        (other / "boot_data.dat").write_bytes(b"")
        app.player = "module-player.exe"
        app.set_zoom(2)
        with patch("tkinter.filedialog.askdirectory", return_value=str(other)):
            app.open_folder()
        self.assertEqual(app.next_window, (games.module("ffd"), "source", other))
        workspace, warning = load_workspace(self.workspace)
        self.assertIsNone(warning)
        self.assertEqual(workspace.modules["ffd"], {"keep": "yes"})
        self.assertEqual(workspace.modules["seraph"]["player"], "module-player.exe")
        self.assertEqual((workspace.game, workspace.zoom, workspace.modules["seraph"]["zoom"]), ("", 3, "2"))
