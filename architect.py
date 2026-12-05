"""Launch FFArchitect using a sibling FFOracle checkout or FFORACLE_DIR."""
from __future__ import annotations

import os
import argparse
import json
import sys
from pathlib import Path

oracle = Path(os.environ.get("FFORACLE_DIR", Path(__file__).resolve().parent.parent / "Python"))
if not (oracle / "ffd" / "__init__.py").is_file():
    sys.exit("FFOracle not found. Set FFORACLE_DIR to its checkout directory.")
sys.path.insert(0, str(oracle))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FFArchitect Android asset editor")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reference-census", metavar="ASSET_FOLDER",
                      help="report selected encoded event references as JSON without modifying assets")
    mode.add_argument("--build-obb", metavar="ORIGINAL_OBB",
                      help="rebuild a matched original OBB into a new output directory")
    mode.add_argument("--compare-tile-checkpoint", metavar="EXPECTATIONS_JSON",
                      help="compare three local FFDeus captures against a bounded tile checkpoint")
    parser.add_argument("--source", metavar="ASSET_FOLDER", help="source folder for --build-obb")
    parser.add_argument("--destination", metavar="NEW_DIRECTORY", help="new directory for --build-obb output")
    parser.add_argument("--project", metavar="PROJECT", help="optional saved project for --build-obb")
    parser.add_argument("--original-capture")
    parser.add_argument("--unchanged-capture")
    parser.add_argument("--edited-capture")
    args = parser.parse_args()
    captures = (args.original_capture, args.unchanged_capture, args.edited_capture)
    if args.compare_tile_checkpoint:
        if not all(captures) or args.source or args.destination or args.project:
            parser.error("--compare-tile-checkpoint requires all three capture paths and no build options")
        from ffarchitect.tile_scenario import compare_tile_checkpoint, load_checkpoint

        try:
            report = compare_tile_checkpoint(load_checkpoint(args.compare_tile_checkpoint), *map(Path, captures))
            print(json.dumps(report, indent=2))
            sys.exit(0 if report["status"] == "pass" else 1)
        except (OSError, ValueError, TypeError) as exc:
            print(f"Tile checkpoint failed: {exc}", file=sys.stderr)
            sys.exit(1)
    if any(captures):
        parser.error("Capture paths require --compare-tile-checkpoint")
    if args.build_obb:
        if not args.source or not args.destination:
            parser.error("--build-obb requires --source and --destination")
        from ffarchitect.obb_build import build_obb

        try:
            report = build_obb(original=args.build_obb, source=args.source,
                               destination=args.destination, project=args.project)
            print(json.dumps(report, indent=2))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            print(f"OBB build failed: {exc}", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    if args.source or args.destination or args.project:
        parser.error("--source, --destination and --project require --build-obb")
    if args.reference_census is not None:
        from ffarchitect.event_references import reference_census
        from ffarchitect.project import Project

        try:
            report = reference_census(Project(Path(args.reference_census)))
            print(json.dumps(report, indent=2))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            print(f"Reference census failed: {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        from ffarchitect.gui import main

        main()
