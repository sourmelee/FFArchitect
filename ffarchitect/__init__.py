"""FFArchitect: a shared editor core (``core``), game modules (``games``) and the editor window (``gui``)."""

__version__ = "0.3.0"

from ._legacy import install as _install_legacy_paths

_install_legacy_paths()
