"""Which event opcodes FFSeraph's field interpreter handles (static source scan).

Reads ``src/field_runtime.cpp`` of a local FFSeraph checkout (``FFSERAPH_DIR``
or the sibling ``FFSeraph`` folder) and classifies each opcode:

* ``implemented``  a ``case`` in ``FieldMachine::step``'s opcode switch with no
                   ``Unsupported`` throw inside it;
* ``conditional``  handled, but the case can throw ``Unsupported`` in normal
                   play (a missing map, a call-depth bound): it may stop FFSeraph;
* ``stops``        no case: FFSeraph throws "Unimplemented field opcode";
* ``pending owner`` the case runs (its wait and mode request included), but a
                   later owner it calls is still missing, so the story stops
                   there. FFSeraph 0.1.308+ lists these as ``pending_owners``
                   in its manifest and in ``fieldPendingOwners()``.

Since FFSeraph 1ba793e, ``ffseraph --field-capabilities`` prints a manifest
probed from ``FieldMachine::step`` itself. :func:`cached_scan` prefers it — a
JSON file named by ``FFSERAPH_CAPABILITIES``, or the output of an ``ffseraph``
executable (``FFSERAPH_EXE`` or a build folder of the checkout) — and falls back
to the static source scan. Results name their source and FFSeraph version.
"""
from __future__ import annotations

import functools
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from ...core.paths import checkout_root

IMPLEMENTED, CONDITIONAL, STOPS, PENDING = "implemented", "conditional", "stops", "pending owner"
SWITCH_END = 'default:throw Unsupported("Unimplemented field opcode'
PENDING_TABLE = re.compile(r"fieldPendingOwners\(\)\s*\{(.*?)\};", re.S)
PENDING_ENTRY = re.compile(r'\{\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*"((?:[^"\\]|\\.)*)"\s*\}')
RETAIN_GUARD = re.compile(r"if\s*\(\s*retain\w+\s*\)\s*throw\s+Unsupported\((?:[^;]|;(?!\s*\n))*?\);")


MANIFEST_SCHEMA = "ffseraph.field-capabilities/1"


@dataclass(frozen=True)
class SupportTable:
    version: str
    implemented: frozenset
    conditional: frozenset
    source: str = "source scan"
    pending: tuple = ()                 # ((opcode, owner), ...): runs, then stops at that owner

    def owner(self, opcode: int) -> str:
        """The missing FFSeraph owner a pending opcode stops at, or ''."""
        return dict(self.pending).get(opcode, "")

    def status(self, opcode: int) -> str:
        if opcode in dict(self.pending):
            return PENDING
        if opcode in self.conditional:
            return CONDITIONAL
        return IMPLEMENTED if opcode in self.implemented else STOPS


def default_checkout() -> Path:
    override = os.environ.get("FFSERAPH_DIR")
    if override:
        return Path(override)
    return checkout_root().parent / "FFSeraph"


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
    owners = []
    table = PENDING_TABLE.search(source)
    if table:
        owners = [(int(code, 0), text) for code, text in PENDING_ENTRY.findall(table.group(1))]
    return SupportTable(version, frozenset(handled - conditional), frozenset(conditional), "source scan",
                        tuple(sorted(owners)))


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


def parse_manifest(data: dict) -> SupportTable:
    """A :class:`SupportTable` from ``ffseraph --field-capabilities`` JSON."""
    if data.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("Not an FFSeraph field-capabilities manifest")
    handled = frozenset(int(code, 16) for code in data["handled"])
    owners = tuple(sorted((int(code, 16), str(text)) for code, text in data.get("pending_owners", {}).items()))
    return SupportTable(str(data.get("ffseraph", "unknown")), handled, frozenset(), "manifest", owners)


def find_executable(checkout: Path | None = None) -> Path | None:
    """``FFSERAPH_EXE``, or an ``ffseraph`` command-line build inside the checkout."""
    override = os.environ.get("FFSERAPH_EXE")
    if override:
        return Path(override) if Path(override).is_file() else None
    root = Path(checkout) if checkout is not None else default_checkout()
    for pattern in ("build*/ffseraph.exe", "build*/*/ffseraph.exe", "build*/ffseraph", "build*/*/ffseraph"):
        for candidate in sorted(root.glob(pattern)):
            if candidate.is_file():
                return candidate
    return None


def manifest(checkout: Path | None = None) -> SupportTable | None:
    """The FFSeraph manifest from ``FFSERAPH_CAPABILITIES`` or an executable, or None."""
    path = os.environ.get("FFSERAPH_CAPABILITIES")
    try:
        if path:
            return parse_manifest(json.loads(Path(path).read_text(encoding="utf-8")))
        exe = find_executable(checkout)
        if exe is None:
            return None
        run = subprocess.run([str(exe), "--field-capabilities"], capture_output=True, text=True, timeout=30)
        if run.returncode != 0:
            return None                 # an older build without the flag
        return parse_manifest(json.loads(run.stdout))
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


STATUS_TEXT = {IMPLEMENTED: "handled", CONDITIONAL: "handled; can stop on a runtime guard",
               STOPS: "stops FFSeraph (no handler)",
               PENDING: "runs, then stops FFSeraph at a missing owner"}


@functools.lru_cache(maxsize=1)
def cached_scan() -> SupportTable | None:
    """FFSeraph's manifest when available, else ``scan()`` of the default checkout (once)."""
    table = manifest()
    if table is not None:
        return table
    try:
        return scan()
    except (OSError, ValueError):
        return None


def describe(opcode: int, table: SupportTable | None = None) -> str:
    """'FFSeraph 0.1.307 (source scan): ...' or '' when no checkout is available."""
    table = table if table is not None else cached_scan()
    if table is None:
        return ""
    status = table.status(opcode)
    text = STATUS_TEXT[status] + (f": {table.owner(opcode)}" if status == PENDING else "")
    return f"FFSeraph {table.version} ({table.source}): {text}."


def stops(opcode: int, table: SupportTable | None = None) -> bool:
    """True when FFSeraph has no handler for ``opcode`` or stops at a missing owner after it
    (False without a checkout)."""
    table = table if table is not None else cached_scan()
    return table is not None and table.status(opcode) in (STOPS, PENDING)
