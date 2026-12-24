import importlib.util
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ffarchitect import coverage  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CoverageMatrixTests(unittest.TestCase):
    def test_every_cited_proof_exists(self):
        self.assertEqual(coverage.proof_problems(ROOT), [])

    def test_missing_proof_is_reported(self):
        bad = coverage.Feature("x", "Map", "X", {"retail-1.2.0": (
            coverage.Evidence("Corpus", ("tests/test_retail.py::no_such_test",)),)})
        original = coverage.FEATURES
        try:
            coverage.FEATURES = (bad,)
            problems = coverage.proof_problems(ROOT, oracle_checks=set())
        finally:
            coverage.FEATURES = original
        self.assertEqual(problems, ["x: missing tests/test_retail.py::no_such_test"])

    def test_a_cited_document_needs_its_heading(self):
        self.assertTrue(coverage._has_heading(ROOT / "docs", "shops-encounters-battles.md#what-was-checked"))
        self.assertFalse(coverage._has_heading(ROOT / "docs", "shops-encounters-battles.md#no-such-heading"))
        self.assertFalse(coverage._has_heading(ROOT / "docs", "no-such-file.md#what-was-checked"))

    def test_retail_writes_need_corpus_and_verified_needs_oracle_or_runtime(self):
        weak = coverage.Feature("w", "Map", "W", {"retail-1.1.9": (coverage.Evidence("Synthetic", ()),)})
        original = coverage.FEATURES
        try:
            coverage.FEATURES = (weak,)
            self.assertIn("without Corpus evidence", coverage.proof_problems(ROOT, set())[0])
        finally:
            coverage.FEATURES = original
        self.assertFalse(weak.verified("retail-1.1.9"))
        start = next(f for f in coverage.FEATURES if f.key == "start-battle")
        self.assertTrue(start.verified("retail-1.2.0"))

    def test_operations_match_release_gates(self):
        from ffarchitect.games.ffd.android_versions import CHARACTER_OPERATION, CORE_OPERATIONS, FORMATION_OPERATION
        used = {f.operation for f in coverage.FEATURES if f.operation}
        self.assertEqual(used, set(CORE_OPERATIONS) | {CHARACTER_OPERATION, FORMATION_OPERATION})

    def test_report_renders_without_census(self):
        tool = _load("coverage_report")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            tool.oracle_check_names = lambda: None
            self.assertEqual(tool.main(["--out", str(out)]), 0)
            data = json.loads(out.with_name(out.name + ".json").read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "ffarchitect.coverage-report/1")
            self.assertIn("| Change the encounter rate and areas | available |",
                          out.with_name(out.name + ".md").read_text(encoding="utf-8"))


class DecodeCensusHelperTests(unittest.TestCase):
    def setUp(self):
        self.census = _load("decode_census")

    @staticmethod
    def _strings(*texts):
        return b"".join(struct.pack(">H", len(t)) + t + b"\0" for t in texts)

    def test_slot_walk_counts_unconsumed_bytes(self):
        raw = self._strings(b"ab", b"", b"c") + b"\x01\x02"
        self.assertEqual(self.census._slot_walk(raw, 0, len(raw), 3), 2)
        self.assertEqual(self.census._slot_walk(raw, 0, len(raw), 2), 6)
        self.assertIsNone(self.census._slot_walk(raw, 0, len(raw), 4))

    def test_slot_walk_requires_terminators(self):
        raw = struct.pack(">H", 2) + b"abX"
        self.assertIsNone(self.census._slot_walk(raw, 0, len(raw), 1))


if __name__ == "__main__":
    unittest.main()
