"""Read-only battle-script (``bsc.dat``) listings with FFSeraph's battle-script support.

Listings come from FFOracle's disassembler (``ffd.bsc``). FFSeraph's support comes from
``ffseraph --battle-capabilities`` (FFSeraph 0.1.310+, schema
``ffseraph.battle-capabilities/1``): the opcodes its interpreter has a case for, probed from
``ScriptMachine::step``, and the bank-1 action scripts that run through admitted owners. The
manifest is read from ``FFSERAPH_BATTLE_CAPABILITIES`` (a saved JSON file) or from the same
``ffseraph`` executable the event markers use. Without it, listings show no FFSeraph notes.

Script slots: bank 0 holds monster scripts (slot = monster ID) and formation scripts (the
formation's ``battle_script``); bank 1 holds action scripts, linked from magic body bytes 28–29
and command body bytes 20–21 (stored + 1), as FFOracle's ``ffd.bsc.census.action_links`` reads them.
"""
from __future__ import annotations

import functools
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

BATTLE_SCHEMA = "ffseraph.battle-capabilities/1"
LINE = re.compile(r"^  ([0-9a-f]{6})  ")


@dataclass(frozen=True)
class BattleSupport:
    version: str
    interpreted: frozenset
    admitted: tuple = ()            # ((family, frozenset of bank-1 script IDs), ...)
    source: str = "manifest"

    def family(self, script_id: int) -> str:
        """The admitted family of a bank-1 action script, or ''."""
        for name, ids in self.admitted:
            if script_id in ids:
                return name
        return ""


def parse_battle_manifest(data: dict) -> BattleSupport:
    if data.get("schema") != BATTLE_SCHEMA:
        raise ValueError("Not an FFSeraph battle-capabilities manifest")
    interpreted = frozenset(int(code, 16) for code in data["interpreted"])
    admitted = tuple((str(name), frozenset(int(i) for i in ids))
                     for name, ids in data.get("bank1_admitted", {}).items())
    return BattleSupport(str(data.get("ffseraph", "unknown")), interpreted, admitted)


def battle_manifest(checkout: Path | None = None) -> BattleSupport | None:
    path = os.environ.get("FFSERAPH_BATTLE_CAPABILITIES")
    try:
        if path:
            return parse_battle_manifest(json.loads(Path(path).read_text(encoding="utf-8")))
        from .ffseraph_support import find_executable
        exe = find_executable(checkout)
        if exe is None:
            return None
        run = subprocess.run([str(exe), "--battle-capabilities"], capture_output=True, text=True, timeout=30)
        if run.returncode != 0:
            return None                 # FFSeraph before 0.1.310
        return parse_battle_manifest(json.loads(run.stdout))
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


@functools.lru_cache(maxsize=1)
def cached_battle_support() -> BattleSupport | None:
    return battle_manifest()


def record_script(table: str, ident: int, body: bytes) -> tuple[int, int] | None:
    """(bank, script ID) a database record runs, or None."""
    if table == "magic" and len(body) >= 30:
        sid = body[28] << 8 | body[29]
        return (1, sid) if sid else None
    if table == "commands" and len(body) >= 22:
        sid = (body[20] << 8 | body[21]) - 1
        return (1, sid) if sid >= 0 else None
    if table == "monsters" and ident >= 0:
        return 0, ident
    return None


def formation_scripts(record: dict, monster_name=lambda ident: f"Monster {ident}") -> list[tuple[str, int, int]]:
    """(label, bank, script ID): the formation script, then each distinct member's script."""
    out = []
    script = record.get("battle_script", 0)
    if script and script > 0:
        out.append((f"Formation script {script}", 0, script))
    seen = set()
    for enemy in record.get("enemies", ()):
        ident = enemy.get("enemy_id", -1)
        if ident >= 0 and ident not in seen:
            seen.add(ident)
            out.append((f"{monster_name(ident)} (monster script {ident})", 0, ident))
    return out


def make_namer(names: dict):
    """FFOracle namer from ``{'magic': {id: name}, 'ability': ..., 'item': ..., 'monster': ...,
    'chara': ...}``; battle messages stay numeric."""
    def namer(kind, ident):
        return names.get(kind, {}).get(ident)
    return namer


def support_header(bank: int, script_id: int, support: BattleSupport | None) -> list[str]:
    if support is None:
        return []
    head = f"; FFSeraph {support.version} ({support.source}): "
    if bank == 1:
        family = support.family(script_id)
        return [head + (f"action script admitted ({family})." if family else
                        "not an admitted action script; using this action may stop FFSeraph.")]
    return [head + "monster and formation scripts run without admission; a gated owner can still "
            "stop one (FFSeraph tools/battle_capability_census.py gives per-script verdicts)."]


def script_listing(bsc_bytes: bytes, bank: int, script_id: int,
                   support: BattleSupport | None = None, namer=None) -> str:
    """FFOracle's listing with FFSeraph notes: a header line and a mark on every instruction
    whose opcode FFSeraph's interpreter has no case for."""
    from ffd.bsc import parse_bsc, format_script, disassemble_script
    bsc = parse_bsc(bsc_bytes)
    text = format_script(bsc, bank, script_id, namer)
    _, _, instructions = disassemble_script(bsc, bank, script_id)
    lines = text.split("\n")
    missing = 0
    if support is not None:
        for index, line in enumerate(lines):
            match = LINE.match(line)
            if not match:
                continue
            ins = instructions.get(int(match.group(1), 16))
            if ins is not None and ins.op not in support.interpreted:
                lines[index] = line + "    ; <- FFSeraph has no case for this opcode"
                missing += 1
    header = support_header(bank, script_id, support)
    if support is not None and missing:
        header.append(f"; {missing} instruction(s) FFSeraph cannot interpret: reaching one stops it.")
    return "\n".join(lines[:1] + header + lines[1:])
