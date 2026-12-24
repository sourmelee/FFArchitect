import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from test_project import fixture
from ffarchitect.games.ffd.messages import append_story_record
from ffarchitect.games.ffd.search_catalogues import dialogue_catalogue, command_catalogue


class SearchCatalogueTests(unittest.TestCase):
    def test_dialogue_identity_and_partial_coverage(self):
        slots = [""] * 12
        slots[2:4] = ["Edited dragon\nquest", "Guide"]
        _, raw = append_story_record(b"\x00\x00", slots)
        project = Mock()
        def bank_data(bank):
            if bank in (0, 3):
                return raw
            if bank == 4:
                return b"\x00"
            raise FileNotFoundError("missing")
        project.effective_message_file.side_effect = bank_data
        choices, readable, issues = dialogue_catalogue(project)
        self.assertEqual(readable, 2)
        self.assertEqual(len(issues), 14)
        self.assertEqual(choices, {"[0:0] Guide — Edited dragon quest": (0, 0),
                                   "[3:0] Guide — Edited dragon quest": (3, 0)})
        self.assertEqual(project.effective_message_file.call_count, 16)

    def test_command_search_keeps_indices_and_unknowns(self):
        packets = [bytes.fromhex("41 00 00 01 00 00 00 01 00 02 00 00"), b"\xff", b""]
        results = command_catalogue(packets, lambda p, f, v: "Castle" if f.name == "Map ID" else "")
        self.assertEqual(list(results.values()), [0, 1, 2])
        label = next(iter(results))
        self.assertIn("Transfer to map", label)
        self.assertIn("Map ID: 1 (Castle)", label)
        self.assertIn("Y coordinate: 2", label)
        self.assertIn("Raw: 41 00", label)
        self.assertIn("read-only", list(results)[1])
        self.assertIn("(empty)", list(results)[2])
