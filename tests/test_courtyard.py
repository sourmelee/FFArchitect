"""Synthetic fixtures only. No installed games or test player required."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from ffarchitect.games.seraph import courtyard as court
from ffarchitect.games.seraph.courtyard_window import play


class CourtyardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "modules" / court.COURT
        self.donor = self.root / "modules" / "ff-test"
        for folder in (self.source, self.donor):
            for d in ("tables", "maps", "tilesets"):
                (folder / d).mkdir(parents=True)
            court.write_json(folder / "module.json", dict(
                format="module/1", id=folder.name, tables={"maps": "tables/maps.json"},
                ruleset={"menus": ["items", "save", "config"]}))
        self.books = court.library(self.root)
        self.entry = dict(source="ff-test", kind="maps", row=1, effect="Restore HP")

    def test_preset_round_trip_and_bad_options(self):
        options = dict(court.DEFAULTS, imports=[self.entry], hidden=["items"], jobs=False)
        court.save_preset(self.root, "Field", options)
        court.save_preset(self.root, "Ordinary", court.DEFAULTS)
        self.assertEqual(court.presets(self.root)["Field"], options)
        for override in (dict(hidden=["config"]), dict(rewards=4), dict(rewards=True),
                         dict(disabled=["ff8-refine"]), dict(disabled=[{}]), dict(engine="prism-hall"),
                         dict(imports=[self.entry] * 4), dict(imports=[dict(self.entry, row=-1)]),
                         dict(engine="ff-test", imports=[dict(self.entry, kind="items")]),
                         dict(trainers=False, imports=[dict(self.entry, kind="monsters")])):
            with self.subTest(override=override), self.assertRaises(ValueError):
                court.validate(dict(options, **override), self.books)

    def test_visit_preserves_row_and_returns_clear_of_healer(self):
        layout = dict(sheets=["town"], dots=16, start=dict(x=2, y=1),
                      layers=[dict(tiles=[[1, 16, 512]])])
        file = self.donor / "maps" / "guest.json"
        court.write_json(file, layout)
        Image.new("RGBA", (256, 16)).save(self.donor / "tilesets" / "town.png")
        court.write_json(self.donor / "tables" / "maps.json", dict(rows=[{}, dict(map="guest")]))
        court.write_json(self.source / "maps" / "court.json", dict(layers=[{}, dict(tiles=[[0]*19]*13)]))
        data = dict(maps=dict(rows=[{}]*3), exits=dict(rows=[]))
        self.assertEqual(list(court.catalogue(self.donor, "maps")), [1])
        court.import_row(self.donor, self.source, data, self.entry, 1)
        self.assertEqual(court.read_json(file), layout)
        visit = court.read_json(self.source / "maps" / "visit-1.json")
        self.assertEqual(visit["layers"][0]["tiles"], [[1, 0, 0]])
        out, back = data["exits"]["rows"]
        self.assertEqual((out["x"], out["to_map"], out["asked"]), (9, 3, 0))
        self.assertEqual((back["to_x"], back["to_y"], back["asked"]), (9, 6, 1))

    def test_optional_rules_remove_dependent_pages(self):
        for engine, provider, page in (("ff8", "ff8-refine", "ability"), ("ffd", "ffd-abilities", "magic")):
            rules = dict(resources=[provider], abilities=["ffd-magic"] if engine == "ffd" else [],
                         menus=["config", page, "save"])
            module = dict(ruleset=rules, start={})
            data = dict(talk=dict(rows=[{} for _ in range(9)]), look=dict(rows=[]),
                        exits=dict(columns={}, rows=[]))
            court.configure(self.source, self.source, data, module,
                            dict(court.DEFAULTS, engine=engine, disabled=[provider]))
            self.assertEqual(rules["menus"], ["config", "save"])
            self.assertFalse(rules["resources"] or rules["abilities"])

    def test_refuse_source_edits_and_path_traversal(self):
        with self.assertRaises(ValueError):
            court.build(self.root, court.DEFAULTS, self.donor / "maps")
        with self.assertRaises(ValueError):
            court.child(self.donor, "../other", ".png")

    def test_look_only_uses_installed_court(self):
        with patch("subprocess.run") as run:
            play(self.root, dict(court.DEFAULTS, style="FFD"))
            self.assertEqual(run.call_args.args[0][1:], ["--module", self.source, "--look", "FFD"])

    def test_slate_uses_its_own_player_and_module(self):
        slate = self.source.with_name(court.SLATE)
        slate.mkdir()
        court.write_json(slate / "module.json", dict(self.books[court.COURT], id=slate.name))
        with patch("subprocess.run") as run:
            play(self.root, dict(court.DEFAULTS, engine=slate.name))
            self.assertEqual(run.call_args.args[0][:3], [self.root / "FFSeraphGame-Slate.exe", "--module", slate])

    def test_slate_guest_remedy_stops_before_weapon_numbers(self):
        data = dict(bag=dict(rows=[dict(table="items", many=2), dict(table="weapons", first=3)]),
                    items=dict(rows=[{}, dict(field="hp", amount=10, power=1)]),
                    starting_bag=dict(rows=[]))
        item = dict(self.entry, kind="items")
        with patch.object(court, "catalogue", return_value={1: dict(name="New fruit", power=7)}):
            court.import_row(self.donor, self.source, data, item, 0, slate=True)
            self.assertEqual(data["items"]["rows"][2]["amount"], 140)
            self.assertEqual(data["starting_bag"]["rows"][0]["number"], 2)
            with self.assertRaises(ValueError):
                court.import_row(self.donor, self.source, data, item, 1, slate=True)
        self.assertEqual(len(data["items"]["rows"]), 3)
