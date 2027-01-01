"""Additional local Mobile drafts, prioritising original artwork over derived stand-ins."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import zipfile

from mobile_packs import (ROOT, AndroidBase, MobileSources, PortSet, bind_source, jar_files,
                          load_portset, plan, slot_label, target_stem, ANDROID_120_OBB_SHA256)


def build(obb, mobile, drafts, graphics, out):
    with obb.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ANDROID_120_OBB_SHA256:
            raise ValueError("Expected Android 1.2.0")
    out.mkdir(parents=True)
    paths = {slot_label(p.stem): str(p) for p in (mobile / "Scratchpads").glob("*.sp")}
    base = AndroidBase.from_obb(obb)
    sources = MobileSources.from_paths(paths, base.raw, jar_files(mobile / "Final_Fantasy_Legends.jar"))
    ctx = dict(sp_paths=paths)
    report = json.loads((graphics / "conversion.json").read_bytes())
    taken = {Path(n).stem for names in report["packs"].values() for n in names}
    batches = defaultdict(list)
    for path in sorted(drafts.glob("*proposals*.json")):
        for raw in load_portset(path).items:
            stem = target_stem(raw)
            if stem in taken:
                continue
            item = bind_source(raw, sources, ctx)
            item.enabled = True
            if item.kind == "character" and item.options.get("spec"):
                spec = drafts / "char_specs" / Path(item.options["spec"]).name
                if spec.is_file():
                    item.options["spec"] = str(spec.resolve())
            if item.target.get("mode") == "add":
                item.target["start"] = 2000
                batches["unassigned"].append(item)
                continue
            if stem not in base.stems():
                raise ValueError(f"No target {stem}")
            group = {"picture": "effects", "monster": "monsters", "character": "characters"}[item.kind]
            batches[group].append(item)
            taken.add(stem)
    census = {}
    for group, items in batches.items():
        result = plan(PortSet(items=items), sources, base, ctx)
        print(group, len(result.raw), result.errors[:3], result.warnings[:2], flush=True)
        if result.errors or result.warnings or not result.raw:
            raise ValueError(result.errors + result.warnings)
        census[group] = result.stems
        if group == "unassigned":
            # These have no matching Android actor. Keep them available as an art library.
            library = out / "Unassigned"
            library.mkdir()
            for item in result.converted:
                (library / (item.stem + ".png")).write_bytes(item.proper)
            continue
        with zipfile.ZipFile(out / ("draft-" + group + ".zip"), "x", zipfile.ZIP_DEFLATED) as z:
            z.writestr("pack.json", json.dumps(dict(id="mobile-draft-" + group, name="Mobile draft " + group,
                description="Additional Mobile matches. Place above the G4 stand-ins.", ffarchitect=True)))
            for key, raw in sorted(result.raw.items()):
                z.writestr(key, raw)
    (out / "inventory.json").write_text(json.dumps(census, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("obb", "mobile", "drafts", "graphics", "out"):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
