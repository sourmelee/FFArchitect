"""Battle-script listings and FFSeraph battle-support notes (synthetic bsc.dat)."""
import struct
import unittest

from ffarchitect.games.ffd.battle_scripts import (BattleSupport, formation_scripts, make_namer, parse_battle_manifest,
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


class FindingsTests(unittest.TestCase):
    def test_formation_sweep_lines(self):
        from ffarchitect.games.ffd.battle_scripts import parse_formation_sweep
        verdicts = parse_formation_sweep([
            '{"bank":10,"formation":176,"outcome":"stop","reason":"Battle script palette requires its selected actor","runtime":"0.1.315"}',
            "",
            '{"bank":0,"formation":1,"outcome":"left-battle","reason":""}',
            '{"bank":3,"formation":113,"outcome":"frame-cap","reason":""}'])
        self.assertEqual(verdicts[(10, 176)].text(),
                         "FFSeraph 0.1.315 formation sweep: stops — Battle script palette requires its selected actor")
        self.assertEqual(verdicts[(0, 1)].text(), "FFSeraph formation sweep: battle finished without a stop")
        self.assertIn("frame cap", verdicts[(3, 113)].text())

    def test_sweep_folder(self):
        import os
        import tempfile
        from pathlib import Path
        from ffarchitect.games.ffd.battle_scripts import formation_sweep
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.jsonl").write_text('{"bank":1,"formation":2,"outcome":"stop","reason":"x"}\n', encoding="utf-8")
            Path(folder, "b.jsonl").write_text("not json\n", encoding="utf-8")
            old = os.environ.get("FFSERAPH_FORMATION_SWEEP")
            os.environ["FFSERAPH_FORMATION_SWEEP"] = folder
            try:
                self.assertEqual(list(formation_sweep()), [(1, 2)])
            finally:
                if old is None:
                    del os.environ["FFSERAPH_FORMATION_SWEEP"]
                else:
                    os.environ["FFSERAPH_FORMATION_SWEEP"] = old

    def test_sibling_ffseraph_reports(self):
        import os
        import tempfile
        from pathlib import Path
        from ffarchitect.games.ffd.battle_scripts import formation_sweep
        with tempfile.TemporaryDirectory() as folder:
            reports = Path(folder, "FFSeraph", "reports")
            reports.mkdir(parents=True)
            Path(folder, "FFArchitect").mkdir()
            (reports / "formation-sweep-99.jsonl").write_text('{"bank":0,"formation":1,"outcome":"stop","reason":"old"}\n', encoding="utf-8")
            (reports / "formation-sweep-315.jsonl").write_text('{"bank":0,"formation":1,"outcome":"left-battle","reason":""}\n', encoding="utf-8")
            old = os.environ.pop("FFSERAPH_FORMATION_SWEEP", None)
            try:
                self.assertEqual(formation_sweep(Path(folder, "FFArchitect"))[(0, 1)].outcome, "left-battle")
            finally:
                if old is not None:
                    os.environ["FFSERAPH_FORMATION_SWEEP"] = old

    @unittest.skipUnless(HAVE_ORACLE, "FFOracle (ffd) is not importable")
    def test_monster_action_summary(self):
        from ffarchitect.games.ffd.battle_scripts import action_summary, script_listing
        # TARGET 2; ACTION_RANDOM 90% command 1 / 10% spell 451; END_ACTION
        data = make_bsc([[record(b"\x0a\x02\x65\x02\x5a\x00\x00\x01\x0a\x01\x01\xc3\xff")], [record(b"\xff")]])
        namer = make_namer({"magic": {451: "Spell A"}})
        self.assertEqual(action_summary(data, 0, namer),
                         ["; Chooses commands: command 1 [1] 90%", "; Chooses spells: Spell A [451] 10%"])
        self.assertIn("; Chooses spells: Spell A [451] 10%", script_listing(data, 0, 0, None, namer))
