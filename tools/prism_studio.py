"""Launch the same Prism Hall setup screen used by the module editor."""
import sys
from pathlib import Path

checkout = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(checkout))
from oracle_checkout import oracle_root

sys.path.insert(0, str(oracle_root()))
from ffarchitect.games.seraph.courtyard_window import show

if __name__ == "__main__":
    show(None, checkout.parent / "FFSeraph-modules-test")
