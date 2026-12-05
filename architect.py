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
    parser.add_argument("--reference-census", metavar="ASSET_FOLDER",
                        help="report selected encoded event references as JSON without modifying assets")
    args = parser.parse_args()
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
