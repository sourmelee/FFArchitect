"""Merge the private FFLmod graphics categories. Verify precedence with the manager compiler."""
from io import BytesIO
from pathlib import Path
import argparse
import json
import zipfile

from PIL import Image
from mobile_packs import AndroidBase, ANDROID_120_OBB_SHA256, hashlib
from ffd.ports.convert import encode
from ffd.ports.phone_style import fill
from ffarchitect.games.ffd.fflmod import compile_zips, read_pak, unpack


def pack(out, identity, label, files, description):
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        z.writestr("pack.json", json.dumps(dict(id=identity, name=label, version="1", description=description,
                                               ffarchitect=True)))
        for key in sorted(files):
            name, content = files[key]
            z.writestr(name, content)


def build(root, obb, table, dest):
    with obb.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ANDROID_120_OBB_SHA256:
            raise ValueError("Expected Android 1.2.0")
    dest.mkdir(parents=True)
    jar = root / "ArchitectPack.jar"
    base = AndroidBase.from_obb(obb)
    images = {line.split()[0] for line in table.read_text().splitlines() if line.split()[1] in ("i", "p", "n")}
    groups = {name: sorted((root / name).glob("*.zip")) for name in ("Graphics", "Drafts", "Optional")}
    if not all(groups.values()):
        raise ValueError("Build Graphics, Drafts and Optional first")
    files, origins = {}, {}
    for folder in ("Graphics", "Drafts", "Optional"):
        for path in groups[folder]:
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if name == "pack.json":
                        continue
                    stem = Path(name).stem
                    if stem in files and path.stem != "tile-gap-repair":
                        if folder != "Optional":
                            raise ValueError(f"{path.name} conflicts with {origins[stem]}")
                        continue
                    files[stem] = (name, z.read(name))
                    origins[stem] = path.name
        if folder == "Drafts":
            pack(dest / "Mobile Artwork.zip", "mobile-artwork", "Mobile Artwork", files,
                 "Direct conversions and draft matches. No G4 substitutes or extra tile gap repair.")
            print("Direct files", len(files), flush=True)

    def picture(stem):
        data = unpack(stem, files[stem][1], {})[1]
        return Image.open(BytesIO(data)).convert("RGBA")

    missing = images - files.keys()
    blank = sorted(n for n in missing if not base.original_image(n).convert("RGBA").getbbox())
    remaining = fill(missing - set(blank), base.original_image,
                     {n: lambda n=n: picture(n) for n in images.intersection(files)})
    for family, label in (("btlbg", "backgrounds"), ("fldchr", "characters")):
        subset = {}
        for stem, (im, method) in remaining.items():
            if not stem.startswith(family):
                continue
            meta = base.meta(stem)
            raw = encode(im, meta["container"], meta["filter"], meta["logical"])[0]
            subset[stem] = files[stem] = (base.raw_name(stem), raw)
            origins[stem] = method
        if subset:
            pack(dest / ("extra-" + label + ".zip"), "mobile-extra-" + label, "Mobile style " + label,
                 subset, "Additional Android artwork adapted to Mobile style.")
    if images - files.keys() != set(blank):
        raise ValueError("Uncovered visible images")
    print("Combined files", len(files), "unchanged transparent entries", blank, flush=True)
    pack(dest / "Mobile Complete.zip", "mobile-complete", "Mobile Complete", files,
         "All graphics, including draft matches, Android-derived substitutes and tile gap repair. Audio and balance are separate.")
    (dest / "coverage.json").write_text(json.dumps(dict(blank=blank, origins=origins), indent=2, sort_keys=True))
    compile_zips(jar, [dest / "Mobile Complete.zip"], None, dest / "Complete.pak")
    compile_zips(jar, [*dest.glob("extra-*.zip"), *groups["Drafts"], *groups["Optional"], *groups["Graphics"]],
                 None, dest / "Selection.pak")
    if (dest / "Selection.pak").read_bytes() != (dest / "Complete.pak").read_bytes():
        raise ValueError("Combined output differs from category selection")
    compile_zips(jar, [dest / "Mobile Artwork.zip"], None, dest / "Artwork.pak")
    compile_zips(jar, [dest / "Mobile Complete.zip", root / "Mobile Audio/music.zip",
                      root / "Mobile Audio/sounds.zip", root / "Gameplay/Mobile balance.zip"], None, dest / "All.pak")
    print("Full selection", len(read_pak(dest / "All.pak")[1]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "obb", "table", "dest"):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
