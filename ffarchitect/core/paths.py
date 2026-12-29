"""Locations that do not depend on where a module sits inside the package."""
from __future__ import annotations

import errno
import os
import sys
from pathlib import Path


def checkout_root() -> Path:
    """The FFArchitect checkout: the folder that holds the ``ffarchitect`` package.

    Build destinations, libraries and verification outputs are refused inside it.
    """
    return Path(__file__).resolve().parents[2]


def publish_directory(staged: Path, destination: Path) -> None:
    """Atomically publish without replacing even an empty destination directory."""
    if os.name == "nt":
        os.rename(staged, destination)
        return
    if not sys.platform.startswith("linux"):
        raise OSError(errno.ENOTSUP, "Atomic no-replace directory publication is unavailable")
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        rename = libc.renameat2
    except AttributeError as exc:
        raise OSError(errno.ENOTSUP, "renameat2 is unavailable") from exc
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(staged), -100, os.fsencode(destination), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(destination))
