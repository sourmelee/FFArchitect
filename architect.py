"""Launch FFArchitect using a sibling FFOracle checkout or FFORACLE_DIR."""
from __future__ import annotations

import os
import sys
from pathlib import Path

oracle = Path(os.environ.get("FFORACLE_DIR", Path(__file__).resolve().parent.parent / "Python"))
if not (oracle / "ffd" / "__init__.py").is_file():
    sys.exit("FFOracle not found. Set FFORACLE_DIR to its checkout directory.")
sys.path.insert(0, str(oracle))

from ffarchitect.gui import main

if __name__ == "__main__":
    main()
