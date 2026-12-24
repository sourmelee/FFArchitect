"""Locations that do not depend on where a module sits inside the package."""
from __future__ import annotations

from pathlib import Path


def checkout_root() -> Path:
    """The FFArchitect checkout: the folder that holds the ``ffarchitect`` package.

    Build destinations, libraries and verification outputs are refused inside it.
    """
    return Path(__file__).resolve().parents[2]
