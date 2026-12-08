#!/usr/bin/env python3
"""ARM-oracle checks of FFArchitect's native models against the user's libjniproxy.so.

Local evidence only: runs FFOracle's Unicorn harnesses (read-only imports from
``$FFORACLE_DIR/tools``) on synthetic states and, where a check says so, on the
user's own retail data. Results are printed and optionally written as JSON to an
ignored ``local/`` path. Nothing here is committed evidence by itself.

Requirements: ``pip install unicorn pyelftools`` and your own ``libjniproxy.so``.

    python tools/oracle_checks.py --so path/to/libjniproxy.so [--so other.so] [--check NAME]
    python tools/oracle_checks.py --list

Checks
------
encount-trailing-byte
    Event op 0x50 (``FieldClass::ScriptEncount``). Every retail packet is 23 bytes:
    seven (indirect u8, u16BE) operand pairs plus one trailing byte. Runs random
    synthetic encounter states natively with the 22-byte form and with the same
    packet plus a random trailing byte, and requires identical BattleClass words,
    party placement, work area, hook calls and no NULL accesses. Also runs the
    exact retail packet shape (all operands indirect, variables 0..6).

load-formation
    Runs native ``BattleClass::LoadFormation`` on every formation of the user's
    ``form.bin`` (``--form``, or ``form.bin`` in ``$FFARCHITECT_RETAIL_120`` /
    ``_119``) and compares the loaded members (enemy ID, X, Y, flags) and battle
    script with the bytes at the offsets ``ffarchitect.formation_layout`` would
    edit. Formations whose layout FFArchitect refuses are counted separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORACLE = Path(os.environ.get("FFORACLE_DIR", ROOT.parent / "Python")).resolve()
sys.path.insert(0, str(ORACLE))
sys.path.insert(0, str(ORACLE / "tools"))

RETAIL_ENCOUNT = bytes.fromhex("50 01 00 00 01 00 01 01 00 02 01 00 03 01 00 04 01 00 05 01 00 06 00")


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_encount_trailing_byte(so_path, n=200, seed=1):
    import handover_oracle as HO
    r = random.Random(seed)
    failures = []
    cases = sensitive = 0
    for i in range(n):
        st = HO.gen_encount(r)
        if i % 10 == 0:
            # Retail shape: every operand indirect through variables 0..6.
            words = {int(k): v for k, v in st["words"].items()}
            for k in range(7):
                words.pop(HO.H.BANK2 + k, None)
            fid = r.randrange(4)
            for k, v in enumerate([fid, r.randint(0, 60), r.randint(0, 5), r.randint(0, 3),
                                   r.randint(0, 40), r.randint(0, 40), r.randint(0, 3)]):
                words[HO.H.BANK2 + k] = v
            st["words"] = {str(k): v for k, v in words.items()}
            st["op"] = RETAIL_ENCOUNT[:22].hex()
        base = bytes.fromhex(st["op"])
        assert len(base) == 22
        runs = []
        for tail in (b"", bytes([r.randrange(256)]), b"\x00", b"\xff"):
            variant = dict(st, op=(base + tail).hex())
            o = HO.HandoverOracle(so_path)
            runs.append(HO.arm_encount(o, variant))
        # Negative control: flipping the last operand byte (the flags word, offset 21)
        # must be observable, otherwise identical runs would prove nothing.
        flipped = bytearray(base)
        flipped[21] ^= 0x03
        control = HO.arm_encount(HO.HandoverOracle(so_path), dict(st, op=bytes(flipped).hex()))
        sensitive += control != runs[0]
        cases += 1
        if any(run != runs[0] for run in runs[1:]) or any(run["null"] for run in runs):
            failures.append({"case": i, "op": base.hex()})
    passed = not failures and sensitive > 0
    return {"check": "encount-trailing-byte", "so_sha256": _sha(so_path), "cases": cases,
            "variants_per_case": 4, "control_sensitive_cases": sensitive,
            "failures": failures, "passed": passed}


def _retail_form(form=None):
    if form:
        return Path(form)
    for variable in ("FFARCHITECT_RETAIL_120", "FFARCHITECT_RETAIL_119"):
        if os.environ.get(variable):
            return Path(os.environ[variable]) / "form.bin"
    raise ValueError("pass --form or set FFARCHITECT_RETAIL_120/_119")


def check_load_formation(so_path, n=None, seed=None, form=None, banks=None):
    import struct
    import handover_oracle as HO
    from ffd.formats.form_bin import parse_form_bin_android
    sys.path.insert(0, str(ROOT))
    from ffarchitect.formation_layout import record_layout
    path = _retail_form(form)
    raw = path.read_bytes()
    catalogue = parse_form_bin_android(raw)
    oracle = HO.HandoverOracle(so_path)
    matched, refused, failures = 0, [], []
    for bank, records in sorted(catalogue.items()):
        if banks is not None and bank not in banks:
            continue
        for ident in sorted(records):
            oracle.setup(4)
            image = oracle.alloc(len(raw) + 16)
            oracle.write(image, raw)
            oracle.w32(oracle.A + 0x19fe0, bank)
            oracle.retval["_ZN13BufferControl3GetEv"] = image
            oracle.w64(oracle.BC + 0x8bb8, 0)
            oracle.call("_ZN11BattleClass13LoadFormationEi", oracle.BC, ident)
            count = oracle.r32(oracle.BC + 0x6cec)
            native = ([tuple(oracle.r32(oracle.BC + 0x6cf0 + 0x10 * i + 4 * j, True) for j in range(4))
                       for i in range(count)], oracle.r32(oracle.BC + 0x8bc0, True))
            try:
                layout = record_layout(raw, bank, ident)
            except ValueError as exc:
                refused.append({"bank": bank, "formation": ident, "reason": str(exc)})
                continue
            members = [struct.unpack(">hhhB", raw[pos:pos + 7]) for pos in layout.member_offsets]
            script = struct.unpack(">h", raw[layout.start + 1:layout.start + 3])[0]
            if (members[:8], script) == (native[0], native[1]):
                matched += 1
            else:
                failures.append({"bank": bank, "formation": ident})
    total = matched + len(refused) + len(failures)
    return {"check": "load-formation", "so_sha256": _sha(so_path), "form_sha256": _sha(path),
            "cases": total, "matched": matched, "refused": refused, "failures": failures,
            "passed": not failures and matched > 0}


CHECKS = {"encount-trailing-byte": check_encount_trailing_byte, "load-formation": check_load_formation}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--so", action="append", help="libjniproxy.so path (repeatable)")
    ap.add_argument("--check", choices=sorted(CHECKS), action="append")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--form", help="retail form.bin for load-formation")
    ap.add_argument("--banks", help="comma-separated banks for load-formation (default all)")
    ap.add_argument("--json", help="write results here (keep it under ignored local/)")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)
    if args.list:
        print("\n".join(sorted(CHECKS)))
        return 0
    paths = args.so or [os.environ.get("FFARCHITECT_LIBJNIPROXY", "")]
    if not all(p and Path(p).is_file() for p in paths):
        ap.error("pass --so or set FFARCHITECT_LIBJNIPROXY to your own libjniproxy.so")
    results = []
    for so in paths:
        for name in args.check or sorted(CHECKS):
            if name == "load-formation":
                banks = {int(b) for b in args.banks.split(",")} if args.banks else None
                result = CHECKS[name](so, form=args.form, banks=banks)
            else:
                result = CHECKS[name](so, n=args.n, seed=args.seed)
            results.append(result)
            print(f"{name} so={result['so_sha256'][:16]} cases={result['cases']} "
                  f"control-sensitive={result.get('control_sensitive_cases', '-')} "
                  f"refused={len(result.get('refused', ()))} "
                  f"failures={len(result['failures'])} -> {'PASS' if result['passed'] else 'FAIL'}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
