"""Make a private, reversible subset of Mobile battle balance as FFArchitect edits."""
import argparse
from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oracle_checkout import oracle_root
sys.path.insert(0, str(oracle_root()))

from ffd.containers import parse_sp
from ffd.mobile.tables import parse_table
from ffarchitect.games.ffd.database_fields import FIELDS, record_offsets
from ffarchitect.games.ffd.fflmod import Project, digest, export_pack, write_json


def build(source, scratchpads, destination):
    project = Project(source)
    if project.android.release_id != "android-1.2.0-core":
        raise ValueError("Expected Android 1.2.0")
    boot = (source / "boot_data.dat").read_bytes()
    offsets = record_offsets(boot, "monsters")
    fields = [f for f in FIELDS["monsters"] if f.offset in (2, 6, 10, 14, 15, 18, 20, 46, 53)]
    proposed = defaultdict(set)
    matched = defaultdict(list)
    for path in sorted(scratchpads.glob("*.sp")):
        data = parse_sp(str(path)).get("boot_data.dat")
        if not data:
            continue
        for ident, record in enumerate(parse_table(data, "monsters")):
            if not ident or not record or ident not in offsets:
                continue
            pos = offsets[ident]
            mobile = record["_body"]
            name = record["field_479"].encode("cp932", errors="replace")
            if not name or boot[pos-len(name)-1:pos] != bytes([len(name)]) + name:
                continue
            if len(mobile) != 64 or boot[pos+56:pos+59] != mobile[56:59]:
                continue
            matched[ident].append(path.stem)
            for field in fields:
                n = field.offset
                value = int.from_bytes(mobile[n:n+field.size], "big", signed=field.signed)
                proposed[ident, n].add(value)
    values, changes = {}, []
    for (ident, offset), options in sorted(proposed.items()):
        if len(options) != 1:
            continue
        field = next(f for f in fields if f.offset == offset)
        pos = offsets[ident] + offset
        old = int.from_bytes(boot[pos:pos+field.size], "big", signed=field.signed)
        value, = options
        if value == old or not field.minimum <= value <= field.maximum or (offset == 2 and not value):
            continue
        values[f"monsters:{ident}:{offset}"] = value
        changes.append(dict(id=ident, field=field.label, android=old, mobile=value, sources=matched[ident]))
    if not values:
        raise ValueError("No matching changes")
    project.load_database_edits({"boot_data.dat": dict(source_hash=digest(boot), values=values)}, 10)
    destination.mkdir(parents=True)
    path = destination / "Mobile balance.ffarchitect"
    project.save(path)
    export_pack(Project.load(path), destination / "Mobile balance.zip")
    write_json(destination / "changes.json", changes)
    print(len(matched), "matched enemies,", len({c["id"] for c in changes}), "changed,", len(changes), "fields")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "scratchpads", "destination"):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
