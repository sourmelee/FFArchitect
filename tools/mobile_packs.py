"""Build local Android FFLmod packs from FFOracle recipes and original sources."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oracle_checkout import oracle_root
ROOT = oracle_root()
sys.path.insert(0, str(ROOT))
from ffd.ports.android import AndroidBase
from ffd.ports.approved import approved_catalog, bind_source
from ffd.ports.build import plan
from ffd.ports.model import load_portset, PortItem, PortSet, target_stem
from ffd.ports.session import slot_label
from ffd.ports.sources import MobileSources, jar_files
from ffarchitect.games.ffd.android_versions import ANDROID_120_OBB_SHA256


def build(obb, mobile, out):
    with obb.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ANDROID_120_OBB_SHA256:
            raise ValueError("Expected the Android 1.2.0 main.obb")
    out.mkdir(parents=True, exist_ok=False)
    base = AndroidBase.from_obb(obb)
    paths = {slot_label(p.stem): str(p) for p in (mobile / "Scratchpads").glob("*.sp")}
    sources = MobileSources.from_paths(paths, base.raw, jar_files(mobile / "Final_Fantasy_Legends.jar"))
    data = ROOT / "data"
    ctx = dict(sp_paths=paths, tileset_builds=json.loads((data / "custom_palettes.json").read_bytes()))
    report = dict(issues=[], skipped=[], recipes={}, packs={})
    batches = defaultdict(list)
    seen = set()
    for catalog in ("approved_ports", "tileset_review_candidates", "asset_review_candidates",
                    "palette_shape_candidates", "drafts/field_effects", "drafts/field_repairs",
                    "drafts/field_repairs_alternate"):
        ps = approved_catalog() if catalog == "approved_ports" else load_portset(data / (catalog + ".json"))
        for raw in ps.items:
            key = target_stem(raw) or raw.id
            if key in seen:
                report["skipped"].append([catalog, raw.id, key])
                continue
            try:
                item = bind_source(raw, sources, ctx)
            except Exception as e:
                report["issues"].append([catalog, key, str(e)])
                continue
            item.enabled = True
            # Preserve the Android canvas and sampling flags expected by FFLmod.
            if item.kind == "battle_bg":
                item.options["filter"] = "auto"
            if item.kind == "picture" and key.startswith("fldchr"):
                item.options.update(canvas="android", logical="original")
                if key == "fldchr90_0":
                    item.options["fill"] = "wrap"
            seen.add(key)
            report["recipes"][item.id] = [catalog, key]
            batches[item.kind].append(item)
    # The Port Builder maps these by name. Only use field effects with an exact 2x fit.
    for stem, pack, entry, scale in (("TitleLogo", "img_etc.dat", 1, 1),
                                     ("feimg1_0", "feimg.dat", 1, 2), ("feimg2_0", "feimg.dat", 2, 2)):
        if stem in seen:
            continue
        batches["picture"].append(PortItem("picture", dict(slot="Postgame", pack=pack, entry=entry, palette=0),
            dict(mode="replace", stem=stem), dict(scale=scale, canvas="android", logical="original",
                h_align="center", v_align="center"), id="direct-" + stem))
        report["recipes"]["direct-" + stem] = ["Port Builder", stem]
    # Both kinds edit the same two animation archives. Compile them together.
    batches["weapons"].extend(batches.pop("effect", []))
    groups = defaultdict(dict)
    for kind, items in batches.items():
        print(kind, len(items), flush=True)
        result = plan(PortSet(items=items), sources, base, ctx)
        report["issues"].extend(result.errors + result.warnings)
        print("files", len(result.raw), "errors", result.errors[:2], flush=True)
        battle = {x.stem for x in result.converted if any("(battle)" in note for note in x.notes)}
        for x in result.converted:
            if x.stem in battle:
                battle.update(y.stem for y in x.extra)
        for name, payload in result.raw.items():
            stem = Path(name).stem
            if stem.startswith("fldchr"):
                group = "party" if stem in battle else "field"
            elif stem == "TitleLogo":
                group = "title"
            elif stem.startswith("feimg"):
                group = "field-effects"
            else:
                group = {"battle_bg": "backgrounds", "tileset": "tilesets", "monster": "monsters",
                         "battle_ui": "interface", "weapons": "weapons-and-spells",
                         "picture": "effects"}.get(kind, kind)
            groups[group][name] = payload
    for group, files in groups.items():
        label = "Mobile " + group.replace("-", " ").title()
        with zipfile.ZipFile(out / (group + ".zip"), "x", zipfile.ZIP_DEFLATED) as z:
            z.writestr("pack.json", json.dumps(dict(id="mobile-" + group, name=label, version="1", ffarchitect=True,
                description="Private Mobile conversion for Android 1.2.0. Includes review candidates.")))
            for name, content in sorted(files.items()):
                z.writestr(name, content)
        report["packs"][group] = sorted(files)
        print(group, len(files))
    (out / "conversion.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("obb", "mobile", "out"):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
