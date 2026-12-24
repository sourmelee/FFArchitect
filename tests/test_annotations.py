import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import json

from test_project import fixture
from ffarchitect.games.ffd.annotations import (EMPTY, validate_annotation, load_annotations, entry,
                                      bank_number_choices, command_number_choices)
from ffarchitect.games.ffd.catalogs import formation_choices, map_label
from ffarchitect.games.ffd.event_commands import command_fields
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS


class AnnotationTests(unittest.TestCase):
    def test_metadata_roundtrip_and_unchanged_build(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            raw = fixture(source)
            assessment = AndroidAssessment("test", True, "Synthetic", CORE_OPERATIONS)
            with patch("ffarchitect.games.ffd.project.assess_android", return_value=assessment):
                project = Project(source)
                path = root / "test.ffarchitect"
                project.save(path)
                self.assertEqual(json.loads(path.read_text())["version"], 10)
                project.set_annotation("map:0:0:7", {"name": "Town", "description": "Quest hub", "favorite": True})
                project.set_annotation("switch:0:3", {"name": "Gate open", "description": "", "favorite": False})
                project.save(path)
                self.assertEqual(json.loads(path.read_text())["version"], 11)
                reopened = Project.load(path)
                self.assertEqual(reopened.annotations, project.annotations)
                self.assertEqual(reopened.edits, {})
                reopened.build(root / "output")
                self.assertEqual((root / "output/mpk0_0.dat").read_bytes(), raw)
                self.assertEqual((source / "mpk0_0.dat").read_bytes(), raw)
                reopened.set_annotation("map:0:0:7", EMPTY)
                self.assertNotIn("map:0:0:7", reopened.annotations)

    def test_invalid_annotations_and_nominal_limits(self):
        for key in ("switch:0:128", "variable:5:0", "event:0:0:7:-1", "asset:unknown:0", "sprite:1:256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_annotation(key, EMPTY)
        with self.assertRaises(ValueError):
            load_annotations({"map:0:0:7": {"name": "x", "description": "", "favorite": 1}})

    def test_named_direct_operands_preserve_numeric_mapping(self):
        project = SimpleNamespace(annotations={"variable:2:4": {"name": "Quest stage",
            "description": "", "favorite": False}})
        packet = bytes.fromhex("67 02 00 04 81")
        choices = command_number_choices(project, packet, command_fields(packet)[0])
        self.assertEqual(choices["Quest stage [2:4]"], 4)
        self.assertEqual(len(choices), 32)
        self.assertEqual(bank_number_choices(project, "switch", 99), {})

    def test_formation_catalogue_keeps_bank_identity(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        source = Path(temp.name)
        (source / "form.bin").touch()
        app = SimpleNamespace(project=SimpleNamespace(annotations={}, source=source, effective_formation_file=lambda: b"fixture"),
                              context=SimpleNamespace(rows=lambda _: [SimpleNamespace(id=1, name="Goblin")]))
        formations = {1: {2: {"enemies": [{"enemy_id": 1}, {"enemy_id": 1}]}},
                      2: {2: {"enemies": [{"enemy_id": 1}]}}}
        with patch("ffd.formats.form_bin.parse_form_bin_android", return_value=formations):
            self.assertEqual(formation_choices(app), {"2× Goblin [1:2]": "formation:1:2",
                                                      "Goblin [2:2]": "formation:2:2"})
            self.assertEqual(formation_choices(app, 2), {"Goblin [2:2]": "formation:2:2"})
