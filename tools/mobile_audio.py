"""Convert local MLD Player MIDI exports with a JDK 17+ GM synthesizer and libsndfile."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave
import zipfile

import numpy as np


class Info(c.Structure):
    _fields_ = [("frames", c.c_longlong)] + [(n, c.c_int) for n in ("rate", "channels", "format", "sections", "seek")]


def encode(lib, source, dest):
    with wave.open(str(source), "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (44100, 2, 2):
            raise ValueError("Unexpected synthesizer output")
        count = wav.getnframes()
        data = np.frombuffer(wav.readframes(count), dtype="<i2")
        if not data.any():
            return False
    info = Info(0, 44100, 2, 0x200060, 0, 0)
    handle = lib.sf_open(os.fsencode(dest), 0x20, c.byref(info))
    if not handle:
        raise IOError("Cannot write Ogg Vorbis")
    try:
        for start in range(0, count, 4096):
            size = min(4096, count - start)
            buf = c.c_void_p(data.ctypes.data + start * 4)
            if lib.sf_writef_short(c.c_void_p(handle), buf, c.c_longlong(size)) != size:
                raise IOError("Short write")
    finally:
        if lib.sf_close(c.c_void_p(handle)):
            raise IOError("Error closing encoder")
    return True


def build(midi, table, jdk, sndfile, dest):
    if os.name == "nt":
        dll_dir = os.add_dll_directory(str(sndfile.parent.resolve()))
    lib = c.CDLL(str(sndfile.resolve()))
    lib.sf_open.restype = c.c_void_p
    lib.sf_writef_short.restype = c.c_longlong
    known = {row.split()[0] for row in table.read_text().splitlines() if row.split()[1] in ("m", "o")}
    dest.mkdir(parents=True, exist_ok=True)
    jobs = {}
    report = {"missing": [], "silent": [], "sources": {}}
    for path in sorted(midi.glob("*__*.mid")):
        bank, number = path.stem.split("__")[-1].split("_")
        stem = f"snd{('bgm', 'bgm2', 'sfx').index(bank)}_{int(number)}"
        if stem not in known:
            report["missing"].append(path.name)
            continue
        if stem not in jobs or path.name.startswith("Postgame"):
            jobs[stem] = path
    if not jobs:
        raise ValueError("Expected exported Mobile .mid files")
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        tmp = Path(tmp)
        (tmp / "jobs.txt").write_text("".join(f"{n}\t{p.resolve()}\n" for n,p in jobs.items()), encoding="utf-8")
        exports = "--add-exports=java.desktop/com.sun.media.sound=ALL-UNNAMED"
        subprocess.run([jdk / "bin/javac", exports, "-d", tmp, Path(__file__).with_name("MobileAudio.java")], check=True)
        subprocess.run([jdk / "bin/java", exports, "-cp", tmp, "MobileAudio", tmp], check=True)
        for group, prefixes in (("music", ("snd0_", "snd1_")), ("sounds", ("snd2_",))):
            with zipfile.ZipFile(tmp / (group + ".zip"), "x") as z:
                z.writestr("pack.json", json.dumps(dict(id="mobile-" + group, name="Mobile " + group,
                    description="Local MIDI export rendered with General MIDI instruments. Full-track loops.")))
                for stem, path in jobs.items():
                    if not stem.startswith(prefixes):
                        continue
                    target = tmp / (stem + ".ogg")
                    if encode(lib, tmp / (stem + ".wav"), target):
                        report["sources"][stem] = path.name
                        z.write(target, target.name)
                    else:
                        report["silent"].append(stem)
        for name in ("music.zip", "sounds.zip"):
            (tmp / name).rename(dest / name)
    (dest / "audio.json").write_text(json.dumps(report,indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("midi", "table", "jdk", "sndfile", "dest"):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
