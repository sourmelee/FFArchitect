"""Where the FFOracle checkout is: ``$FFORACLE_DIR``, else ``../FFOracle``, else ``../Python``
(its folder name before 2026-12-22)."""
import os
from pathlib import Path


def oracle_root() -> Path:
    if os.environ.get('FFORACLE_DIR'):
        return Path(os.environ['FFORACLE_DIR']).resolve()
    siblings = Path(__file__).resolve().parents[1]
    for name in ("FFOracle", "Python"):
        if (siblings / name / "ffd" / "__init__.py").is_file():
            return siblings / name
    return siblings / "FFOracle"
