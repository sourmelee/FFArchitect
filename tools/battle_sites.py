#!/usr/bin/env python3
"""List where retail events start each battle formation (IDs only, no game content).

Reads an extracted Android OBB folder and writes JSON with, per (candidate bank,
formation), every story-battle call site resolved by ``ffarchitect.games.ffd.battle_calls``
and, with ``--areas``, every random-encounter area. Unresolved driver calls and
references to formations absent from their candidate bank are listed separately.
The output contains map keys, event and block indexes and numeric IDs only, so it
can be shared with FFSeraph without copying game data.

    python tools/battle_sites.py SOURCE_DIR [--areas] [--out battle-sites.json]

Limitations: the bank is the map's pack group (a candidate; some packs run under
another story bank); candidates are a static over-approximation; the random
encounter roll (common event 262) is not simulated.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root  # noqa: E402
sys.path.insert(0, str(oracle_root()))

SCHEMA = "ffarchitect.battle-sites/1"


def build(source: Path, include_areas: bool = False) -> dict:
    from ffd import __version__ as oracle_version
    from ffd.formats.form_bin import parse_form_bin_android
    from ffarchitect.games.ffd.encounter_references import AREA, COMMAND, STORY, scan_formation_references
    from ffarchitect.games.ffd.project import Project

    project = Project(source)
    index = scan_formation_references(project)
    catalogue = parse_form_bin_android((source / "form.bin").read_bytes())
    known = {(bank, ident) for bank, records in catalogue.items() for ident in records}
    formations = defaultdict(list)
    unresolved, drivers = [], []
    for ref in index.references:
        if ref.kind == COMMAND:
            drivers.append({"map": ref.map_key, "event": ref.event, "block": ref.block,
                            "indirect": ref.indirect})
            continue
        if ref.kind == STORY and ref.indirect:
            unresolved.append({"map": ref.map_key, "bank": ref.bank, "event": ref.event, "block": ref.block})
            continue
        if ref.kind == AREA:
            if not include_areas:
                continue
            site = {"kind": "area", "map": ref.map_key, "area": ref.area, "rate": ref.rate,
                    "rect": list(ref.rect), "cells": list(ref.cells)}
        else:
            site = {"kind": "story", "map": ref.map_key, "event": ref.event, "block": ref.block,
                    "alternatives": ref.alternatives, "partial": ref.partial}
        formations[(ref.bank, ref.formation)].append(site)
    rows = [{"bank": bank, "formation": ident, "in_candidate_bank": (bank, ident) in known,
             "sites": sites} for (bank, ident), sites in sorted(formations.items())]
    return {
        "schema": SCHEMA,
        "generated": datetime.date.today().isoformat(),
        "android_release": project.android.release_id,
        "fforacle_version": oracle_version,
        "maps_scanned": index.maps_scanned,
        "map_failures": [list(item) for item in index.failures],
        "story_call_sites": len({(r.map_key, r.event, r.block) for r in index.references if r.kind == STORY}),
        "start_battle_packets": drivers,
        "unresolved_story_calls": unresolved,
        "formations": rows,
        "limitations": [
            "Bank is the map's pack group (candidate); some packs run under another story bank.",
            "Story candidates are a static over-approximation; 'partial' means some path is unresolved.",
            "Random-encounter selection (common event 262) is not simulated; areas are listed only with --areas.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", type=Path, help="extracted Android OBB folder")
    parser.add_argument("--areas", action="store_true", help="include random-encounter areas")
    parser.add_argument("--out", type=Path, help="write JSON here instead of stdout")
    args = parser.parse_args(argv)
    result = build(args.source.resolve(), include_areas=args.areas)
    text = json.dumps(result, indent=1, sort_keys=False) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"{len(result['formations'])} formations, {result['story_call_sites']} story call sites "
              f"-> {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
