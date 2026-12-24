import hashlib
import tempfile
import unittest
from pathlib import Path

from test_project import fixture
from ffarchitect.games.ffd.map_pack_ir import checked_index, decode_map_pack
from ffarchitect.games.ffd.map_pack_writer import replace_chunk, write_replacement


def sha(data):
    return hashlib.sha256(data).hexdigest()


class MapPackWriterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.first = fixture(self.source)
        self.second = self.first + b"second-tail"
        self.index = (b"HEAD" + bytes([1, 1, 2, 2, 2, 7]) + len(self.first).to_bytes(2, "big")
                      + bytes([8]) + len(self.second).to_bytes(2, "big")
                      + bytes([1, 9]) + len(self.first).to_bytes(2, "big") + b"index-tail")
        self.pack = self.first + self.second + b"pack-tail"

    def test_resize_preserves_other_chunks_index_and_trailers(self):
        new_chunk = self.first + b"new-tail"
        index, pack = replace_chunk(self.index, self.pack, 0, 0, new_chunk, sha(self.first))
        old_groups, new_groups = checked_index(self.index, "old"), checked_index(index, "new")
        self.assertEqual(new_groups[0][0], (7, 0, len(new_chunk)))
        self.assertEqual(new_groups[0][1], (8, len(new_chunk), len(self.second)))
        self.assertEqual(new_groups[1], old_groups[1])
        self.assertEqual(index[:10], self.index[:10])
        self.assertEqual(index[12:], self.index[12:])
        parsed = decode_map_pack(index, pack, 0)
        self.assertEqual([c.data for c in parsed.chunks], [new_chunk, self.second])
        self.assertEqual(parsed.trailing, b"pack-tail")
        self.assertEqual(parsed.encode_unchanged(), (index, pack))

    def test_rejects_stale_invalid_and_oversized_chunks(self):
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            replace_chunk(self.index, self.pack, 0, 0, self.first, "0" * 64)
        with self.assertRaises(ValueError):
            replace_chunk(self.index, self.pack, 0, 0, b"invalid", sha(self.first))
        with self.assertRaisesRegex(ValueError, "size field"):
            replace_chunk(self.index, self.pack, 0, 0, self.first + bytes(65536), sha(self.first))
        with self.assertRaisesRegex(ValueError, "out of range"):
            replace_chunk(self.index, self.pack, 0, True, self.first, sha(self.first))

    def test_pair_is_published_without_overwriting_inputs_or_existing_output(self):
        index_path, pack_path = self.source / "index.dat", self.source / "pack.dat"
        index_path.write_bytes(self.index)
        pack_path.write_bytes(self.pack)
        output = self.root / "published"
        options = dict(index_path=index_path, pack_path=pack_path, pack_index=0, chunk_index=0,
                       replacement=self.first + b"new-tail", expected_index_sha256=sha(self.index),
                       expected_pack_sha256=sha(self.pack), expected_chunk_sha256=sha(self.first),
                       destination=output)
        write_replacement(**options)
        self.assertEqual(index_path.read_bytes(), self.index)
        self.assertEqual(pack_path.read_bytes(), self.pack)
        self.assertEqual(decode_map_pack((output / "index.dat").read_bytes(),
                                         (output / "pack.dat").read_bytes(), 0).chunks[1].data, self.second)
        with self.assertRaisesRegex(ValueError, "must not exist"):
            write_replacement(**options)
        with self.assertRaisesRegex(ValueError, "separate"):
            write_replacement(**(options | {"destination": self.source / "new"}))


if __name__ == "__main__":
    unittest.main()
