"""Local libraries beside the workspace file: brushes, structures, templates, sequences.

What is stored and whether an entry fits a map or event is the game module's business.
This module keeps the files safe: bounded reads, one writer at a time, no write over a
library that changed meanwhile, atomic replacement, and never inside the source folder or
the editor checkout.
"""
from __future__ import annotations

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .paths import checkout_root


def bounded_bytes(path, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit+1)
    if len(raw)>limit:
        raise ValueError(f"{Path(path).name} exceeds size limit")
    return raw


def no_duplicates(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key]=value
    return result


def _inside(path, folder):
    return path == folder or folder in path.parents


def library_file(workspace, source, name, kind):
    """The library ``name`` beside the workspace file; refused inside the source or the checkout."""
    workspace = Path(workspace).resolve()
    path = workspace.with_name(name)
    source = Path(source).resolve()
    for candidate in (path, path.with_name(path.name + ".lock")):
        resolved = candidate.resolve()
        if (candidate.is_symlink() or resolved == workspace or _inside(resolved, source)
                or _inside(resolved, checkout_root())):
            raise ValueError(f"{kind} library must be outside the source and editor checkout")
    return path


def library_document(form, key, entries, encode, limit, kind):
    raw = (json.dumps({"format": form, key: [encode(entry) for entry in entries]},
                      ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > limit:
        raise ValueError(f"{kind} library exceeds size limit")
    return raw


@contextmanager
def library_write_lock(path, *, kind="Local"):
    """Serialize cooperating writers using a persistent OS-locked sidecar.

    Never unlink the sidecar: another process may already have it open.
    Closing the handle releases the OS lock, including on process exit.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    with lock_path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise OSError(f"{kind} library is locked or unavailable; reopen it and retry") from exc
        yield


def _publish(path, raw, prefix, finish):
    fd, temporary = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        finish(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def replace_library(path, raw, *, load, expected, kind):
    """Write ``raw`` if the library still holds ``expected``, under the lock other writers use."""
    path = Path(path)
    with library_write_lock(path, kind=kind):
        if load(path) != expected:
            raise ValueError(f"{kind} library changed; reopen it")
        _publish(path, raw, f".{path.stem}-", lambda temporary, target: os.replace(temporary, target))


def export_library(path, raw, *, source, reserved, suffix):
    """Publish a complete new exchange file without replacing anything."""
    path = Path(path)
    resolved = path.resolve()
    if (path.is_symlink() or resolved.suffix.lower() != suffix
            or resolved in [Path(other).resolve() for other in reserved]
            or _inside(resolved, Path(source).resolve()) or _inside(resolved, checkout_root())):
        raise ValueError(f"Export a new {suffix} file outside the source and editor checkout")
    # A same-directory temporary file and no-clobber hard link publish a complete
    # document atomically. Unsupported filesystems fail explicitly.
    _publish(resolved, raw, f"{suffix}-export-", lambda temporary, target: os.link(temporary, target))
