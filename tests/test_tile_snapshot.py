import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_project import fixture
from test_tile_animation import metadata
from ffarchitect.games.ffd.project import Project, MapData, digest
from ffarchitect.games.ffd.terrain_overlay import layer_cells


class TileSnapshotTests(unittest.TestCase):
    def make_map(self, width=256, height=256):
        # A synthetic in-memory large layer avoids changing the native pack
        # format's size restrictions just to exercise the scan algorithm.
        raw = b"\x01\x00" * (width*height)
        ref = SimpleNamespace(key="0:0:1", index_hash="index")
        info = {"w":width,"h":height,"mc_id_slot0":0,"mc_id_slot1":-1,
                "layer_flags":[(1,0,0)]}
        m = MapData(ref, raw, info, [0])
        project = Project.__new__(Project)
        project.edits = {ref.key: {"chunk_hash":digest(raw), "index_hash":"index",
                                    "cells":{"0:0:0":2, f"0:{width-1}:{height-1}":3}}}
        return project,m

    def test_large_edited_scan_hashes_once(self):
        project,m = self.make_map()
        with patch("ffarchitect.games.ffd.project.digest", wraps=digest) as hashed:
            snapshot = project.tile_snapshot(m)
            words = [snapshot.tile(0,x,y) for y in range(256) for x in range(256)]
            self.assertEqual(len(words),65536)
            self.assertEqual(words[0],2)
            self.assertEqual(words[-1],3)
            self.assertEqual(sum(words),65539)
            hashed.assert_called_once_with(m.raw)

    def test_snapshot_is_immutable_and_rejects_stale_provenance(self):
        project,m = self.make_map(2,2)
        snapshot = project.tile_snapshot(m)
        project.edits[m.ref.key]["cells"]["0:0:0"] = 0
        self.assertEqual(snapshot.tile(0,0,0),2)
        self.assertEqual(project.tile_snapshot(m).tile(0,0,0),0)
        with self.assertRaises(TypeError):
            snapshot.cells["0:0:0"] = 4
        for coords in ((1,0,0),(0,-1,0),(0,2,0)):
            with self.assertRaises(ValueError):
                snapshot.tile(*coords)
        project.edits[m.ref.key]["index_hash"] = "stale"
        with self.assertRaises(ValueError):
            project.tile_snapshot(m)
        project.edits[m.ref.key]["index_hash"] = "index"
        project.edits[m.ref.key]["chunk_hash"] = "stale"
        with self.assertRaises(ValueError):
            project.tile_snapshot(m)

    def test_overlay_large_scan_uses_one_validation(self):
        project,m = self.make_map()
        with patch("ffarchitect.games.ffd.project.digest", wraps=digest) as hashed:
            cells, warnings = layer_cells(project, SimpleNamespace(get=metadata().get), m, 0)
            self.assertEqual(len(cells),65536)
            self.assertFalse(warnings)
            self.assertTrue(all(c is not None for c in cells))
            hashed.assert_called_once_with(m.raw)
