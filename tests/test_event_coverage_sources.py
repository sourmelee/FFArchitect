"""FFOracle operand layouts and the FFSeraph opcode scan, as FFArchitect consumes them."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from ffarchitect import ffseraph_support as fs
from ffarchitect.games.ffd.event_commands import command_fields, has_no_operands, layout_summary, operand_layout

SYNTHETIC_RUNTIME = """
void FieldMachine::step() {
    if(bad) throw Unsupported("Unimplemented field opcode");
    switch(opcode) {
    case 0x57: { state.done=true; break; }
    case 0x31:
    case 0x38: { sound(0); break; }
    case 0x3a: { if(!state.map)throw Unsupported("Map environment update requires loaded map metadata"); break; }
    case 0x2b: {
        if(retainFlashBoundary) throw Unsupported("legacy flash boundary");
        flash(); break; }
    case 0x16:return request({});
    default:throw Unsupported("Unimplemented field opcode " + hex(opcode));
    }
}
const std::vector<FieldPendingOwner>& fieldPendingOwners() {
    static const std::vector<FieldPendingOwner> owners{
        {0x16,"MenuClass::MenuInit(7): the party-select menu (mode 0x30001)"},
    };
    return owners;
}
"""


class OracleLayoutTests(unittest.TestCase):
    def test_tier_a_commands_are_described_without_operands(self):
        for opcode in (0x57, 0x69, 0x31, 0x38, 0x37, 0x42, 0xAA, 0x54, 0x51, 0x6F):
            packet = bytes([opcode])
            self.assertIsNotNone(operand_layout(packet), hex(opcode))
            self.assertTrue(has_no_operands(packet))
            self.assertFalse(command_fields(packet))
            self.assertIn("No operands", layout_summary(packet))

    def test_wrong_length_and_unlisted_opcodes_are_not_described(self):
        self.assertIsNone(operand_layout(b"\x69\x00"))      # 0x69 has no operand byte
        self.assertIsNone(operand_layout(b""))
        self.assertFalse(has_no_operands(b"\x57\x00"))
        self.assertEqual(layout_summary(b"\x57\x00"), "")


class FFSeraphScanTests(unittest.TestCase):
    def test_synthetic_switch_classifies_cases(self):
        table = fs.parse_runtime(SYNTHETIC_RUNTIME, "9.9.9")
        self.assertEqual(table.status(0x57), fs.IMPLEMENTED)
        self.assertEqual(table.status(0x31), fs.IMPLEMENTED)      # grouped label shares the body
        self.assertEqual(table.status(0x38), fs.IMPLEMENTED)
        self.assertEqual(table.status(0x3A), fs.CONDITIONAL)      # runtime guard in normal play
        self.assertEqual(table.status(0x2B), fs.IMPLEMENTED)      # debug-flag throw does not count
        self.assertEqual(table.status(0x40), fs.STOPS)
        self.assertTrue(fs.stops(0x40, table))
        self.assertIn("9.9.9", fs.describe(0x40, table))
        self.assertIn("no handler", fs.describe(0x40, table))
        self.assertEqual(table.status(0x16), fs.PENDING)          # fieldPendingOwners() entry
        self.assertTrue(fs.stops(0x16, table))
        self.assertIn("MenuInit(7)", fs.describe(0x16, table))

    def test_missing_switch_is_an_error_and_missing_checkout_is_none(self):
        with self.assertRaises(ValueError):
            fs.parse_runtime("int main() {}")
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(fs.scan(Path(empty)))

    def test_checkout_version_comes_from_cmake(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "src").mkdir()
            (root / "src" / "field_runtime.cpp").write_text(SYNTHETIC_RUNTIME, encoding="utf-8")
            (root / "CMakeLists.txt").write_text("project(FFSeraph VERSION 1.2.3 LANGUAGES CXX)\n",
                                                 encoding="utf-8")
            self.assertEqual(fs.scan(root).version, "1.2.3")

    def test_manifest_from_a_file_replaces_the_scan(self):
        data = {"schema": "ffseraph.field-capabilities/1", "ffseraph": "0.1.307",
                "handled": ["0x57", "0x50"], "unimplemented": ["0x40"], "notes": {}}
        table = fs.parse_manifest(data)
        self.assertEqual((table.source, table.status(0x57), table.status(0x40)),
                         ("manifest", fs.IMPLEMENTED, fs.STOPS))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "caps.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            old = os.environ.get("FFSERAPH_CAPABILITIES")
            os.environ["FFSERAPH_CAPABILITIES"] = str(path)
            try:
                self.assertEqual(fs.manifest().source, "manifest")
                self.assertIn("(manifest)", fs.describe(0x40, fs.manifest()))
            finally:
                if old is None:
                    del os.environ["FFSERAPH_CAPABILITIES"]
                else:
                    os.environ["FFSERAPH_CAPABILITIES"] = old
        with self.assertRaises(ValueError):
            fs.parse_manifest({"schema": "other"})

    def test_manifest_pending_owners_stop(self):
        data = {"schema": "ffseraph.field-capabilities/1", "ffseraph": "0.1.308",
                "handled": ["0x57", "0x40", "0x55"], "unimplemented": [], "notes": {},
                "pending_owners": {"0x55": "GameClass::StartSaveScene(5) (mode 0x30006)"}}
        table = fs.parse_manifest(data)
        self.assertEqual((table.status(0x40), table.status(0x55)), (fs.IMPLEMENTED, fs.PENDING))
        self.assertFalse(fs.stops(0x40, table))
        self.assertTrue(fs.stops(0x55, table))
        self.assertIn("StartSaveScene(5)", fs.describe(0x55, table))
        self.assertEqual(table.owner(0x40), "")
        older = fs.parse_manifest({k: v for k, v in data.items() if k != "pending_owners"})
        self.assertEqual(older.status(0x55), fs.IMPLEMENTED)     # 0.1.307 manifests have no such key

    @unittest.skipUnless(os.environ.get("FFSERAPH_DIR"), "FFSERAPH_DIR not set")
    def test_local_checkout_scans(self):
        table = fs.scan(Path(os.environ["FFSERAPH_DIR"]))
        self.assertIsNotNone(table)
        self.assertEqual(table.status(0x57), fs.IMPLEMENTED)    # every build ends scripts
        self.assertEqual(table.status(0x50), fs.IMPLEMENTED)    # start battle


if __name__ == "__main__":
    unittest.main()
