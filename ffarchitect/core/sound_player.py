"""Play an OGG file with a player that is already on the computer.

FFArchitect ships no audio library. ffplay (part of FFmpeg), mpv or VLC are used when they
are on the PATH, so that sounds start, repeat and stop inside the editor; otherwise the file
opens in the system's default player.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLAYERS = (
    ("ffplay", ("-nodisp", "-autoexit", "-loglevel", "error"), ("-loop", "0")),
    ("mpv", ("--no-video", "--no-terminal"), ("--loop-file=inf",)),
    ("cvlc", ("--play-and-exit", "--quiet"), ("--loop",)),
    ("vlc", ("--intf", "dummy", "--play-and-exit", "--quiet"), ("--loop",)),
)
OGG, WRAPPER, WRAPPER_SIZE = b"OggS", b"mtxs", 16       # mtxs: a 16-byte header before the OGG


def ogg_bytes(raw: bytes) -> bytes:
    """The OGG stream of a sound file, without the game's wrapper; ValueError when it is something else."""
    if not raw:
        raise ValueError("The file is empty")
    if raw[:4] == WRAPPER:
        raw = raw[WRAPPER_SIZE:]
    if raw[:4] != OGG:
        raise ValueError("This file is not an OGG sound")
    return raw


class SoundPlayer:
    def __init__(self):
        self.process = None
        self.folder = None
        found = next(((path, plain, loop) for name, plain, loop in PLAYERS if (path := shutil.which(name))), None)
        self.command = found

    @property
    def can_stop(self) -> bool:
        """True when sounds play inside the editor rather than in the default player."""
        return self.command is not None

    @property
    def name(self) -> str:
        return Path(self.command[0]).stem if self.command else "the default player"

    @property
    def playing(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def play(self, path: Path, loop: bool = False) -> None:
        """Start ``path``, stopping what plays now. The original file is only read."""
        self.stop()
        raw = Path(path).read_bytes()
        stream = ogg_bytes(raw)
        if stream is not raw or path.suffix.lower() != ".ogg":
            if self.folder is None:
                self.folder = tempfile.TemporaryDirectory(prefix="ffarchitect-sound-", ignore_cleanup_errors=True)
            path = Path(self.folder.name) / (Path(path).stem + ".ogg")
            path.write_bytes(stream)
        if self.command is None:
            open_default(path)
            return
        program, plain, looping = self.command
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        self.process = subprocess.Popen([program, *plain, *(looping if loop else ()), str(path)],
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, **flags)

    def stop(self) -> None:
        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()

    def close(self) -> None:
        self.stop()
        if self.folder is not None:
            self.folder.cleanup()
            self.folder = None


def open_default(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606  (the user's own player)
        return
    subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
