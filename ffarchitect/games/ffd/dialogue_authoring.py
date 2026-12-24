"""Experimental append-only dialogue authoring, separate from production projects."""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from .android_versions import assess_android
from .messages import append_story_record, message_slots, _encoded
from .project import publish_directory
from ...core.paths import checkout_root

FORMAT = "ffarchitect.dialogue-draft/1"
SUFFIX = ".ffdialogue"
MAX_RECORDS = 128
MAX_DRAFT_BYTES = 16 * 1024 * 1024
LANGUAGES = ("Japanese", "English", "French", "Simplified Chinese", "Traditional Chinese", "Korean")
EMPTY = ("",) * 12


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _slots(values):
    if not isinstance(values, (tuple, list)) or len(values) != 12:
        raise ValueError("A dialogue record requires all twelve text/speaker slots")
    for value in values:
        _encoded(value)
    return tuple(values)


class DialogueDraft:
    """IDs are provisional, append-only, and bound to the exact original bank."""
    def __init__(self, source: Path, bank: int):
        if type(bank) is not int or not 0 <= bank <= 15:
            raise ValueError("Story bank must be between 0 and 15")
        self.source = Path(source).resolve(strict=True)
        self.bank = bank
        candidates = [self.source / f"msg{bank}.{suffix}" for suffix in ("msd", "dat")]
        present = [path for path in candidates if path.is_file()]
        if len(present) != 1:
            raise ValueError("Exactly one original .msd or .dat bank is required")
        self.source_file = present[0]
        if self.source_file.is_symlink():
            raise ValueError("Original message bank must not be a symbolic link")
        raw = self.source_file.read_bytes()
        self.source_hash = _hash(raw)
        self.original_count = len(message_slots(raw))
        self.records: tuple[tuple[str, ...], ...] = ()
        self.saved = self.records
        self._undo = []
        self._redo = []

    @property
    def dirty(self):
        return self.records != self.saved

    def _checked_raw(self):
        raw = self.source_file.read_bytes()
        if _hash(raw) != self.source_hash:
            raise ValueError("Original message bank changed; reopen the draft against the correct source")
        return raw

    def _change(self, records):
        records = tuple(records)
        if records == self.records:
            return
        if len(records) > MAX_RECORDS or self.original_count + len(records) > 32767:
            raise ValueError("Experimental draft or encoded record-count limit exceeded")
        self._undo.append(self.records)
        self._undo = self._undo[-64:]
        self.records = records
        self._redo.clear()

    def add(self, values=EMPTY):
        self._change(self.records + (_slots(values),))
        return self.original_count + len(self.records) - 1

    def replace(self, index, values):
        if type(index) is not int or not 0 <= index < len(self.records):
            raise ValueError("Select an authored record")
        self._change(self.records[:index] + (_slots(values),) + self.records[index + 1:])

    def duplicate(self, index):
        if type(index) is not int or not 0 <= index < len(self.records):
            raise ValueError("Select an authored record")
        return self.add(self.records[index])

    def remove_last(self):
        if self.records:
            self._change(self.records[:-1])

    def undo(self):
        if self._undo:
            self._redo.append(self.records)
            self.records = self._undo.pop()

    def redo(self):
        if self._redo:
            self._undo.append(self.records)
            self.records = self._redo.pop()

    def _outside(self, path):
        path = Path(path).expanduser().resolve()
        protected = (self.source, checkout_root())
        if any(path == p or p in path.parents for p in protected):
            raise ValueError("Keep drafts and experimental output outside the source and repository")
        return path

    def save(self, path):
        self._checked_raw()
        path = self._outside(path)
        if not path.name.endswith(SUFFIX):
            raise ValueError("Use the " + SUFFIX + " suffix")
        data = {"format": FORMAT, "bank": self.bank, "source_sha256": self.source_hash,
                "original_count": self.original_count, "records": self.records}
        encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if len(encoded) > MAX_DRAFT_BYTES:
            raise ValueError("Draft exceeds the private document size limit")
        with path.open("xb") as stream:
            stream.write(encoded)
        self.saved = self.records

    @classmethod
    def load(cls, source, path):
        path = Path(path)
        if path.stat().st_size > MAX_DRAFT_BYTES:
            raise ValueError("Draft exceeds the private document size limit")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if (not isinstance(data, dict)
                or set(data) != {"format", "bank", "source_sha256", "original_count", "records"}
                or data["format"] != FORMAT or not isinstance(data["records"], list)
                or type(data["original_count"]) is not int):
            raise ValueError("Unsupported dialogue draft")
        draft = cls(source, data["bank"])
        if (data["source_sha256"] != draft.source_hash
                or data["original_count"] != draft.original_count):
            raise ValueError("Dialogue draft belongs to a different original bank")
        draft._change(tuple(_slots(record) for record in data["records"]))
        draft._undo.clear()
        draft.saved = draft.records
        return draft

    def export(self, destination):
        """Publish only a standalone experimental bank, never a project/OBB."""
        if not self.records:
            raise ValueError("Add at least one new dialogue record")
        destination = self._outside(destination)
        if destination.exists() or not destination.parent.is_dir():
            raise ValueError("Choose a new output directory with an existing parent")
        assessment = assess_android(self.source)
        if not assessment.writable or "existing_english_messages" not in assessment.operations:
            raise ValueError("Experimental export requires the authorized Android core source")
        raw = self._checked_raw()
        result = raw
        for offset, record in enumerate(self.records):
            ident, result = append_story_record(result, record)
            if ident != self.original_count + offset:
                raise ValueError("Unexpected appended record ID")
        report = {"format": "ffarchitect.experimental-dialogue-export/1",
                  "status": "experimental_structural_only",
                  "android_profile": assessment.release_id, "bank": self.bank,
                  "source_sha256": self.source_hash, "output_sha256": _hash(result),
                  "original_count": self.original_count, "new_count": len(message_slots(result)),
                  "appended_ids": list(range(self.original_count, self.original_count + len(self.records))),
                  "retail_verified": False, "ffdeus_verified": False, "ffseraph_verified": False,
                  "scope": "Standalone research bank; not authorized for production project or OBB builds."}
        with tempfile.TemporaryDirectory(prefix=".ffarchitect-dialogue-", dir=destination.parent) as temp:
            stage = Path(temp) / "output"
            stage.mkdir()
            output = stage / self.source_file.name
            output.write_bytes(result)
            if output.read_bytes() != result:
                raise OSError("Experimental bank readback mismatch")
            (stage / "experimental-dialogue-report.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8")
            self._checked_raw()
            if assess_android(self.source) != assessment:
                raise ValueError("Source authorization changed during export")
            publish_directory(stage, destination)
        return report
