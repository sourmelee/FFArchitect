"""Additional, separate FFLmod packs for G4 stand-ins and Android tile gap repair."""
from collections import defaultdict
import argparse
import json
from pathlib import Path
import zipfile

from mobile_packs import (ROOT, AndroidBase, MobileSources, PortSet, bind_source, jar_files,
                          load_portset, plan, slot_label, target_stem, hashlib, ANDROID_120_OBB_SHA256)


def build(obb, mobile, drafts, graphics, out):
    with obb.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ANDROID_120_OBB_SHA256:
            raise ValueError("Expected Android 1.2.0")
    out.mkdir(parents=True)
    data = ROOT / "data"
    paths = {slot_label(p.stem): str(p) for p in (mobile / "Scratchpads").glob("*.sp")}
    base = AndroidBase.from_obb(obb)
    sources = MobileSources.from_paths(paths, base.raw, jar_files(mobile / "Final_Fantasy_Legends.jar"))
    ctx = dict(sp_paths=paths, tileset_builds=json.loads((data / "custom_palettes.json").read_bytes()))
    report = json.loads((graphics / "conversion.json").read_bytes())
    taken = {Path(n).stem for names in report["packs"].values() for n in names}
    batches = defaultdict(list)
    for path in sorted(drafts.glob("g4_*.json")):
        for raw in load_portset(path).items:
            stem = target_stem(raw)
            if stem in taken or raw.source.get("derive") != "android":
                continue
            item = bind_source(raw, sources, ctx)
            item.enabled = True
            group = next((name for prefix, name in (("mc", "tiles"), ("mon", "monsters"), ("fldchr", "characters"),
                ("efcimg", "battle-effects"), ("feimg", "field-effects"), ("sysimg", "interface"))
                if stem.startswith(prefix)), "miscellaneous")
            batches["derived-" + group].append(item)
            taken.add(stem)
    for raw in load_portset(data / "tileset_review_candidates.json").items:
        item = bind_source(raw, sources, ctx)
        item.options["fill_from_android"] = True
        item.enabled = True
        batches["tile-gap-repair"].append(item)
    census = {}
    for name, items in batches.items():
        result = plan(PortSet(items=items), sources, base, ctx)
        print(name, len(result.raw), result.errors[:3], flush=True)
        if result.errors or result.warnings or not result.raw:
            raise ValueError(result.errors + result.warnings)
        census[name] = sorted(result.raw)
        with zipfile.ZipFile(out / (name + ".zip"), "x", zipfile.ZIP_DEFLATED) as z:
            desc = ("Put above Tilesets to fill gaps in the 83 draft atlases with Android art."
                    if name == "tile-gap-repair" else "Optional G4 recipe. Android artwork in Mobile style.")
            z.writestr("pack.json", json.dumps(dict(id="mobile-" + name, name=name.replace("-", " ").title(),
                description=desc, ffarchitect=True)))
            for key, raw in sorted(result.raw.items()):
                z.writestr(key, raw)
    (out / "inventory.json").write_text(json.dumps(census, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("obb", "mobile", "drafts", "graphics", "out"):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
