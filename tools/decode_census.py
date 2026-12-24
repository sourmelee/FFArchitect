#!/usr/bin/env python3
"""Decode frontier census: what FFArchitect cannot yet name, edit or validate (W1).

Reads one extracted Android OBB folder (the user's own files) and writes JSON and a
Markdown summary, by default under the ignored ``local/`` folder. Nothing from the
game is copied: the output holds counts, IDs, opcode numbers and byte offsets.

    python tools/decode_census.py SOURCE_DIR [--out local/decode-census]

Sections
--------
event_ops        every opcode and length variant in retail use: count, FFArchitect
                 label, FFOracle name, whether FFArchitect has an operand schema,
                 whether FFOracle's byte-exact layout describes it, and whether
                 FFSeraph handles the opcode (manifest, else source scan)
database_bytes   per boot_data table: body size and which body bytes FFArchitect
                 exposes as fields (the rest are decode targets)
system_message   per TOC section: FFOracle parser name (if any) and whether a
                 6- or 12-slot record layout consumes the section exactly
formations       records FFArchitect's strict layout accepts or refuses
battle_refs      unresolved story-battle calls and candidate-bank mismatches
"""
from __future__ import annotations

import argparse
import datetime
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root  # noqa: E402
sys.path.insert(0, str(oracle_root()))

SCHEMA = "ffarchitect.decode-census/2"


def event_ops(project):
    from ffarchitect import event_commands as ec
    from ffarchitect.games.ffd.event_ir import decode_event_map
    from ffarchitect import ffseraph_support
    from ffd.events.opcodes import EVENT_SCRIPT_OPCODES
    seraph = ffseraph_support.cached_scan()
    variants = defaultdict(lambda: {"count": 0, "editable": 0, "described": 0, "covered": 0})
    data_of = {}
    for key in sorted(project.maps):
        m = project.map(key)
        for event in decode_event_map(project.effective_events(m)).events:
            for packet in event.packets:
                data = packet.data
                if not data:
                    continue
                entry = variants[(data[0], len(data))]
                data_of.setdefault((data[0], len(data)), data)
                entry["count"] += 1
                editable = bool(ec.command_fields(data))
                described = ec.operand_layout(data) is not None
                entry["editable"] += editable
                entry["described"] += described
                entry["covered"] += editable or described
    rows = []
    for (op, length), entry in sorted(variants.items()):
        rows.append({"opcode": f"0x{op:02x}", "length": length, "count": entry["count"],
                     "editable_packets": entry["editable"],
                     "described_packets": entry["described"],
                     "covered_packets": entry["covered"],
                     "ffseraph": seraph.status(op) if seraph else None,
                     "ffarchitect_label": ec.LABELS.get(op),
                     "fforacle_name": EVENT_SCRIPT_OPCODES.get(op, {}).get("name"),
                     "status": ("schema" if entry["editable"] == entry["count"] else
                                "partial schema" if entry["editable"] else
                                "described, no operands" if entry["described"] == entry["count"]
                                and ec.has_no_operands(data_of[(op, length)]) else
                                "described, nothing editable" if entry["described"] == entry["count"] else
                                "named, no schema" if EVENT_SCRIPT_OPCODES.get(op) or op in ec.LABELS
                                else "unknown")})
    total = sum(r["count"] for r in rows)
    editable = sum(r["editable_packets"] for r in rows)
    described = sum(r["described_packets"] for r in rows)
    stopping = ("stops", "pending owner")
    stops = sorted({r["opcode"] for r in rows if r["ffseraph"] in stopping})
    return {"packets": total, "editable_packets": editable, "described_packets": described,
            "covered_packets": sum(r["covered_packets"] for r in rows),
            "ffseraph_version": seraph.version if seraph else None,
            "ffseraph_source": seraph.source if seraph else None,
            "ffseraph_stop_opcodes": stops,
            "ffseraph_stop_packets": sum(r["count"] for r in rows if r["ffseraph"] in stopping),
            "ffseraph_pending_owners": {f"0x{op:02x}": owner for op, owner in seraph.pending} if seraph else {},
            "opcodes": len({r["opcode"] for r in rows}), "variants": rows}


def database_bytes(source):
    from ffarchitect.games.ffd.database_fields import FIELDS, TABLES
    from ffd.services.assets import AssetSource
    from ffd.services.tables import DataContext
    context = DataContext(AssetSource(raw_dir=str(source)))
    result = []
    for table, (_toc, size, _desc) in TABLES.items():
        covered = set()
        for field in FIELDS.get(table, ()):
            covered.update(range(field.offset, field.offset + field.size))
        uncovered = [i for i in range(size) if i not in covered]
        result.append({"table": table, "records": len(context.rows(table)), "body_size": size,
                       "exposed_bytes": len(covered & set(range(size))),
                       "unexposed_offsets": uncovered})
    return result


def system_message(source):
    from ffd.text import system_message as sm
    raw = None
    for name in ("system_message.msd", "system_message.dat"):
        if (source / name).is_file():
            raw = (source / name).read_bytes()
    if raw is None:
        return {"error": "system_message not found"}
    toc = sm._read_toc(raw)
    rows = []
    for section in range(1, len(toc) - 1):
        start, end = toc[section], toc[section + 1]
        count = struct.unpack_from(">H", raw, start)[0] if end - start >= 2 else 0
        fits = {}
        for slots in (6, 12):
            trailing = _slot_walk(raw, start + 2, end, count * slots)
            if trailing is not None:
                fits[slots] = trailing
        exact = [slots for slots, trailing in fits.items() if trailing == 0]
        best = exact[0] if exact else (min(fits, key=fits.get) if fits else None)
        declared = sm.SYSTEM_MESSAGE_SECTIONS.get(section)
        rows.append({"section": section, "bytes": end - start, "first_u16": count,
                     "fforacle_name": declared[0] if declared else None,
                     "fforacle_slots": declared[1] if declared else None,
                     "record_layout": ({"slots": best, "trailing_bytes": fits[best], "exact": bool(exact)}
                                       if best else None),
                     # structural lead only: a count followed by equal-sized records
                     "fixed_record_bytes": ((end - start - 2) // count
                                            if count and not exact and (end - start - 2) % count == 0
                                            and (end - start - 2) // count <= 64 else None)})
    return rows


def _slot_walk(raw, pos, end, strings):
    """Walk ``strings`` u16-length, NUL-terminated strings; trailing bytes or None."""
    for _ in range(strings):
        if pos + 2 > end:
            return None
        pos += 2 + struct.unpack_from(">H", raw, pos)[0]
        if pos >= end or raw[pos] != 0:
            return None
        pos += 1
    return end - pos


def formations(source):
    from ffarchitect.games.ffd.formation_layout import record_layout
    from ffd.formats.form_bin import parse_form_bin_android
    raw = (source / "form.bin").read_bytes()
    accepted, shared, refused = 0, 0, []
    for bank, records in parse_form_bin_android(raw).items():
        for ident in records:
            try:
                layout = record_layout(raw, bank, ident)
            except ValueError as exc:
                refused.append({"bank": bank, "formation": ident, "reason": str(exc)})
                continue
            accepted += 1
            shared += bool(layout.aliases)
    return {"accepted": accepted, "shared_offsets": shared, "refused": refused}


def battle_refs(project, source):
    from ffarchitect.games.ffd.encounter_references import STORY, scan_formation_references
    from ffd.formats.form_bin import parse_form_bin_android
    index = scan_formation_references(project)
    catalogue = parse_form_bin_android((source / "form.bin").read_bytes())
    known = {(bank, ident) for bank, records in catalogue.items() for ident in records}
    missing = index.missing_targets(known)
    packs = Counter(":".join(r.map_key.split(":")[:2]) for r in missing)
    unresolved = [r for r in index.references if r.kind == STORY and r.indirect]
    constraints = index.bank_constraints(catalogue)
    statuses = Counter(c.status for c in constraints.values())
    return {"scenario_writes": len(index.scenario_writes),
            "scenario_writes_non_constant": sum(w.value is None for w in index.scenario_writes),
            "scenario_values": sorted({w.value for w in index.scenario_writes if w.value is not None}),
            "dormant_area_maps": len(index.dormant_maps),
            "bank_constraints": dict(statuses),
            "bank_misfits": [{"map": k, "status": c.status, "feasible": sorted(c.feasible),
                              "best": list(c.best), "coverage": [c.best_coverage, len(c.formations)]}
                             for k, c in sorted(constraints.items()) if not c.fits_pack_bank],
            "maps_scanned": index.maps_scanned, "map_failures": len(index.failures),
            "story_calls": len({(r.map_key, r.event, r.block) for r in index.references if r.kind == STORY}),
            "unresolved_story_calls": [{"map": r.map_key, "event": r.event, "block": r.block}
                                       for r in unresolved],
            "candidate_bank_mismatches": len(missing), "mismatches_by_pack": dict(packs.most_common())}


def markdown(result):
    ev = result["event_ops"]
    lines = [f"# Decode census — {result['android_release']} ({result['generated']})", "",
             f"Event packets: {ev['packets']:,}; with an FFArchitect schema: {ev['editable_packets']:,} "
             f"({100 * ev['editable_packets'] / max(1, ev['packets']):.1f}%); opcodes: {ev['opcodes']}.",
             f"Described byte-exact by FFOracle layouts: {ev['described_packets']:,}; covered (FFArchitect "
             f"schema or FFOracle layout): {ev['covered_packets']:,} "
             f"({100 * ev['covered_packets'] / max(1, ev['packets']):.1f}%).",
             (f"FFSeraph {ev['ffseraph_version']} ({ev.get('ffseraph_source') or 'source scan'}) has no handler for "
              f"{', '.join(ev['ffseraph_stop_opcodes']) or 'none'} ({ev['ffseraph_stop_packets']:,} packets)."
              if ev["ffseraph_version"] else "FFSeraph checkout not found; stop column empty."), "",
             "## Event opcodes not fully covered", "",
             "| Opcode | Length | Count | Editable | Described | FFOracle name | Status | FFSeraph |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in sorted(ev["variants"], key=lambda r: -r["count"]):
        if (row["status"] not in ("schema", "described, no operands", "described, nothing editable")
                or row["ffseraph"] == "stops"):
            lines.append(f"| {row['opcode']} | {row['length']} | {row['count']} | {row['editable_packets']} | "
                         f"{row['described_packets']} | {row['fforacle_name'] or '—'} | {row['status']} | "
                         f"{row['ffseraph'] or '—'} |")
    lines += ["", "## Database body bytes not exposed as fields", "",
              "| Table | Records | Body | Exposed | Unexposed offsets |", "| --- | --- | --- | --- | --- |"]
    for row in result["database_bytes"]:
        offsets = row["unexposed_offsets"]
        shown = ", ".join(map(str, offsets[:24])) + (" …" if len(offsets) > 24 else "")
        lines.append(f"| {row['table']} | {row['records']} | {row['body_size']} | {row['exposed_bytes']} | {shown} |")
    lines += ["", "## system_message sections", "",
              "| Section | Bytes | Records | FFOracle name | Record layout |", "| --- | --- | --- | --- | --- |"]
    for row in result["system_message"]:
        layout = row["record_layout"]
        text = (f"{row['fixed_record_bytes']}-byte fixed records (lead)" if row.get("fixed_record_bytes") else
                "no 6/12-slot layout" if not layout else
                f"{layout['slots']} slots, exact" if layout["exact"] else
                f"{layout['slots']} slots, {layout['trailing_bytes']} bytes unconsumed")
        name = row["fforacle_name"] or "—"
        if row["fforacle_slots"]:
            name += f" ({row['fforacle_slots']} slots)"
        lines.append(f"| {row['section']} | {row['bytes']} | {row['first_u16']} | {name} | {text} |")
    f, b = result["formations"], result["battle_refs"]
    lines += ["", "## Formations and battle references", "",
              f"- Formation layouts accepted: {f['accepted']} (shared offsets {f['shared_offsets']}); "
              f"refused: {len(f['refused'])}.",
              f"- Story calls: {b['story_calls']}; unresolved: {len(b['unresolved_story_calls'])}.",
              f"- Candidate-bank mismatches: {b['candidate_bank_mismatches']} "
              f"({', '.join(f'{k} {v}' for k, v in b['mismatches_by_pack'].items())}).",
              f"- Scenario writes (variable 5:0/5:3): {b['scenario_writes']} "
              f"({b['scenario_writes_non_constant']} non-constant), values {b['scenario_values']}.",
              f"- Maps with dormant areas (encounter ratio 0): {b['dormant_area_maps']}.",
              f"- Story-bank fit per map: {b['bank_constraints']}.", ""]
    if b["bank_misfits"]:
        lines += ["| Map | Status | Feasible banks | Best banks | Coverage |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {m['map']} | {m['status']} | {m['feasible'] or '—'} | {m['best']} | "
                  f"{m['coverage'][0]}/{m['coverage'][1]} |" for m in b["bank_misfits"]]
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "local" / "decode-census",
                        help="output path prefix (.json and .md are added)")
    args = parser.parse_args(argv)
    from ffd import __version__ as oracle_version
    from ffarchitect.games.ffd.project import Project
    source = args.source.resolve()
    project = Project(source)
    result = {"schema": SCHEMA, "generated": datetime.date.today().isoformat(),
              "android_release": project.android.release_id, "fforacle_version": oracle_version,
              "event_ops": event_ops(project), "database_bytes": database_bytes(source),
              "system_message": system_message(source), "formations": formations(source),
              "battle_refs": battle_refs(project, source)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_name(args.out.name + ".json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    args.out.with_name(args.out.name + ".md").write_text(markdown(result), encoding="utf-8")
    print(f"wrote {args.out.name + '.json'} and .md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
