"""Which event opcodes FFSeraph's field interpreter handles (static source scan).

Reads ``src/field_runtime.cpp`` of a local FFSeraph checkout (``FFSERAPH_DIR``
or the sibling ``FFSeraph`` folder) and classifies each opcode:

* ``implemented``  a ``case`` in ``FieldMachine::step``'s opcode switch with no
                   ``Unsupported`` throw inside it;
* ``conditional``  handled, but the case can throw ``Unsupported`` in normal
                   play (a missing map, a call-depth bound): it may stop FFSeraph;
* ``stops``        no case: FFSeraph throws "Unimplemented field opcode".

This is a static reading of FFSeraph's source, not a runtime observation; the
owner asked FFSeraph to emit its own capability manifest, which will replace
this scan when available. Results are labelled with the scanned version.
"""
from __future__ import annotations

import functools
import os
import re
from dataclasses import dataclass
from pathlib import Path

IMPLEMENTED, CONDITIONAL, STOPS = "implemented", "conditional", "stops"
SWITCH_END = 'default:throw Unsupported("Unimplemented field opcode'
RETAIN_GUARD = re.compile(r"if\s*\(\s*retain\w+\s*\)\s*throw\s+Unsupported\((?:[^;]|;(?!\s*\n))*?\);")


@dataclass(frozen=True)
class SupportTable:
    version: str
    implemented: frozenset
    conditional: frozenset

    def status(self, opcode: int) -> str:
        if opcode in self.conditional:
            return CONDITIONAL
        return IMPLEMENTED if opcode in self.implemented else STOPS


def default_checkout() -> Path:
    override = os.environ.get("FFSERAPH_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2] / "FFSeraph"


def parse_runtime(source: str, version: str = "unknown") -> SupportTable:
    """Classify opcodes from the text of ``field_runtime.cpp``."""
    start = source.find("Unimplemented field opcode")
    switch = source.find("switch(opcode) {", start)
    end = source.find(SWITCH_END, switch)
    if start < 0 or switch < 0 or end < 0:
        raise ValueError("FFSeraph field opcode switch not found")
    body = source[switch:end]
    handled, conditional = set(), set()
    # Split at each case label; grouped labels share the following body.
    parts = re.split(r"\bcase\s+(0x[0-9a-fA-F]+|\d+)\s*:", body)
    pending = []
    for label, text in zip(parts[1::2], parts[2::2]):
        opcode = int(label, 0)
        pending.append(opcode)
        if text.strip() == "":
            continue                                  # fall-through label
        handled.update(pending)
        # Throws guarded by FFSeraph's retain*Boundary debug flags are legacy
        # validation toggles, off in normal play; they do not count.
        normal = RETAIN_GUARD.sub("", text)
        if "Unsupported(" in normal:
            conditional.update(pending)
        pending = []
    handled.update(pending)
    return SupportTable(version, frozenset(handled - conditional), frozenset(conditional))


def scan(checkout: Path | None = None) -> SupportTable | None:
    """The table for a local FFSeraph checkout, or None if it is not available."""
    root = Path(checkout) if checkout is not None else default_checkout()
    runtime = root / "src" / "field_runtime.cpp"
    if not runtime.is_file():
        return None
    version = "unknown"
    cmake = root / "CMakeLists.txt"
    if cmake.is_file():
        match = re.search(r"project\(\s*FFSeraph\s+VERSION\s+([0-9.]+)", cmake.read_text(encoding="utf-8",
                                                                                        errors="replace"))
        if match:
            version = match.group(1)
    return parse_runtime(runtime.read_text(encoding="utf-8", errors="replace"), version)


STATUS_TEXT = {IMPLEMENTED: "handled", CONDITIONAL: "handled; can stop on a runtime guard",
               STOPS: "stops FFSeraph (no handler)"}


@functools.lru_cache(maxsize=1)
def cached_scan() -> SupportTable | None:
    """``scan()`` of the default checkout, computed once per process."""
    try:
        return scan()
    except (OSError, ValueError):
        return None


def describe(opcode: int, table: SupportTable | None = None) -> str:
    """'FFSeraph 0.1.307 (source scan): ...' or '' when no checkout is available."""
    table = table if table is not None else cached_scan()
    if table is None:
        return ""
    return f"FFSeraph {table.version} (source scan): {STATUS_TEXT[table.status(opcode)]}."


def stops(opcode: int, table: SupportTable | None = None) -> bool:
    """True when the scanned FFSeraph has no handler for ``opcode`` (False without a checkout)."""
    table = table if table is not None else cached_scan()
    return table is not None and table.status(opcode) == STOPS
