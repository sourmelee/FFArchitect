#!/usr/bin/env python3
"""Render FFArchitect's feature x target x evidence matrix (docs/milestone-plan.md).

    python tools/coverage_report.py [--census local/decode-census.json] [--out local/coverage-report]

Writes JSON and Markdown (default: the ignored ``local/`` folder). With a decode
census, its frontier measurements are appended. Exits 1 if any cited proof is
missing, so the matrix cannot outlive its tests.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from ffarchitect.games.ffd.coverage import TARGETS, matrix, proof_problems  # noqa: E402

SCHEMA = "ffarchitect.coverage-report/1"


def oracle_check_names():
    try:
        from oracle_checks import CHECKS
    except Exception:  # FFOracle or unicorn missing: still check tests and docs
        return None
    return set(CHECKS)


def census_summary(census):
    ev = census["event_ops"]
    sm = census["system_message"]
    return {"release": census["android_release"],
            "event_packets": ev["packets"], "event_packets_with_schema": ev["editable_packets"],
            "event_variants_without_full_schema": sum(1 for r in ev["variants"] if r["status"] != "schema"),
            "database_bytes": {r["table"]: [r["exposed_bytes"], r["body_size"]] for r in census["database_bytes"]},
            "system_message_exact_sections": [r["section"] for r in sm
                                              if r["record_layout"] and r["record_layout"]["exact"]],
            "system_message_open_sections": [r["section"] for r in sm
                                             if not (r["record_layout"] and r["record_layout"]["exact"])],
            "unresolved_story_calls": len(census["battle_refs"]["unresolved_story_calls"]),
            "candidate_bank_mismatches": census["battle_refs"]["candidate_bank_mismatches"]}


def markdown(report):
    header = "| Feature | Status | " + " | ".join(TARGETS) + " |"
    lines = [f"# FFArchitect coverage — {report['generated']}", "",
             "Evidence: **Oracle** native ARM agreement, **Corpus** every retail instance, "
             "**Runtime** FFSeraph/FFDeus checkpoint, **Synthetic** constructed fixtures. "
             "Bold labels mean verified (Oracle or Runtime).", "",
             header, "| --- | --- |" + " --- |" * len(TARGETS)]
    for row in report["features"]:
        cells = []
        for target in TARGETS:
            info = row["targets"].get(target)
            if info is None:
                cells.append("")
            elif not info["labels"]:
                cells.append("planned")
            else:
                cells.append(", ".join(f"**{l}**" if l in ("Oracle", "Runtime") else l for l in info["labels"]))
        lines.append(f"| {row['title']} | {row['status']} | " + " | ".join(cells) + " |")
    notes = [row for row in report["features"] if row["notes"]]
    if notes:
        lines += ["", "## Notes", ""] + [f"- **{row['title']}**: {row['notes']}" for row in notes]
    census = report.get("census")
    if census:
        db = ", ".join(f"{t} {a}/{b}" for t, (a, b) in census["database_bytes"].items())
        lines += ["", f"## Decode frontier ({census['release']})", "",
                  f"- Event packets with a schema: {census['event_packets_with_schema']:,} of "
                  f"{census['event_packets']:,}; {census['event_variants_without_full_schema']} opcode/length "
                  "variants lack a full schema.",
                  f"- Database body bytes exposed: {db}.",
                  f"- system_message sections parsed exactly: {census['system_message_exact_sections']}; "
                  f"open: {census['system_message_open_sections']}.",
                  f"- Story calls unresolved: {census['unresolved_story_calls']}; candidate-bank mismatches: "
                  f"{census['candidate_bank_mismatches']}."]
    if report["problems"]:
        lines += ["", "## Proof problems", ""] + [f"- {p}" for p in report["problems"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--census", type=Path, help="decode_census.py JSON to append")
    parser.add_argument("--out", type=Path, default=ROOT / "local" / "coverage-report",
                        help="output path prefix (.json and .md are added)")
    args = parser.parse_args(argv)
    report = {"schema": SCHEMA, "generated": datetime.date.today().isoformat(),
              "features": matrix(), "problems": proof_problems(ROOT, oracle_check_names())}
    if args.census:
        report["census"] = census_summary(json.loads(args.census.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_name(args.out.name + ".json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    args.out.with_name(args.out.name + ".md").write_text(markdown(report), encoding="utf-8")
    print(f"wrote {args.out.name + '.md'}; proof problems: {len(report['problems'])}")
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
