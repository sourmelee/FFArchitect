"""Battle-script listings and FFSeraph battle-support notes (synthetic bsc.dat)."""
import struct
import unittest

from ffarchitect.battle_scripts import (BattleSupport, formation_scripts, make_namer, parse_battle_manifest,
                                        record_script, script_listing, support_header)

try:
    import ffd.bsc  # noqa: F401
    HAVE_ORACLE = True
except ImportError:
    HAVE_ORACLE = False


def make_bsc(bank_records):
    """bank_records = [[record bytes per slot], ...] in FFOracle's container layout."""
    sections = []
    for recs in bank_records:
        n = len(recs)
        table, body = [], b""
        for r in recs:
            table.append(4 * n + len(body))
            body += r
        sections.append(struct.pack(">%dI" % n, *table) + body)
    offs, pos = [], 4 + 4 * len(sections) + 4
    for s in sections:
        offs.append(pos)
        pos += len(s)
    return struct.pack("<I", len(sections)) + struct.pack("<%dI" % len(offs), *offs) + struct.pack("<I", pos) + b"".join(sections)


def record(main):
    return struct.pack(">4h", -1, -1, -1, -1) + main


MANIFEST = {"schema": "ffseraph.battle-capabilities/1", "ffseraph": "0.1.310",
            "interpreted": ["0x00", "0x03", "0x34", "0xff"], "not_interpreted": ["0x3c"],
            "bank1_admitted": {"shared": [1, 47], "physical": [158]}}


class BattleScriptTests(unittest.TestCase):
    def test_manifest(self):
        support = parse_battle_manifest(MANIFEST)
        self.assertEqual(support.version, "0.1.310")
        self.assertIn(0x34, support.interpreted)
        self.assertEqual(support.family(47), "shared")
        self.assertEqual(support.family(158), "physical")
        self.assertEqual(support.family(2), "")
        with self.assertRaises(ValueError):
            parse_battle_manifest({"schema": "other"})

    def test_record_links(self):
        magic = bytearray(54)
        magic[28:30] = (0, 47)
        self.assertEqual(record_script("magic", 3, bytes(magic)), (1, 47))
        self.assertIsNone(record_script("magic", 3, bytes(54)))
        command = bytearray(25)
        command[20:22] = (0, 1)
        self.assertEqual(record_script("commands", 0, bytes(command)), (1, 0))
        self.assertIsNone(record_script("commands", 0, bytes(25)))
        self.assertEqual(record_script("monsters", 578, b""), (0, 578))
        self.assertIsNone(record_script("items", 1, bytes(54)))

    def test_formation_scripts(self):
        record_ = {"battle_script": 1005, "enemies": [{"enemy_id": 7}, {"enemy_id": 7}, {"enemy_id": 9}]}
        self.assertEqual(formation_scripts(record_), [("Formation script 1005", 0, 1005),
                                                      ("Monster 7 (monster script 7)", 0, 7),
                                                      ("Monster 9 (monster script 9)", 0, 9)])
        self.assertEqual(formation_scripts({"battle_script": 0, "enemies": []}), [])

    def test_headers(self):
        support = parse_battle_manifest(MANIFEST)
        self.assertIn("admitted (shared)", support_header(1, 47, support)[0])
        self.assertIn("may stop FFSeraph", support_header(1, 2, support)[0])
        self.assertIn("run without admission", support_header(0, 7, support)[0])
        self.assertEqual(support_header(0, 7, None), [])

    @unittest.skipUnless(HAVE_ORACLE, "FFOracle (ffd) is not importable")
    def test_listing_marks_uninterpreted_opcodes(self):
        data = make_bsc([[record(b"\x03\x05\x3c\xff")], [record(b"\xff")]])
        support = parse_battle_manifest(MANIFEST)
        text = script_listing(data, 0, 0, support, make_namer({}))
        lines = text.split("\n")
        self.assertTrue(lines[0].startswith("; bank 0 script 0"))
        self.assertIn("run without admission", lines[1])
        self.assertIn("1 instruction(s) FFSeraph cannot interpret", lines[2])
        marked = [line for line in lines if "no case for this opcode" in line]
        self.assertEqual(len(marked), 1)
        self.assertIn("PLAY_ACTION_1D", marked[0])
        plain = script_listing(data, 0, 0, None)
        self.assertNotIn("FFSeraph", plain)


if __name__ == "__main__":
    unittest.main()
