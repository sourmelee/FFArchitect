"""Arguments and results for the two FFSeraph playtest entry points."""
from __future__ import annotations

import json
from pathlib import Path


def map_arguments(executable, assets, key, cell=None):
    args = [str(executable), str(assets), "--map", key, "--explore", "yes"]
    if cell is not None:
        args.extend(("--spawn", f"{cell[0]},{cell[1]}"))
    return args


def formation_arguments(executable, assets, reports, output, bank, ident):
    if not isinstance(bank, int) or not 0 <= bank < 16 or not 0 < ident < 2048:
        raise ValueError("Select an Android formation with a valid story bank and ID.")
    if not (reports / "debug-party-prepared-122.ffs").is_file():
        raise ValueError("Select the FFSeraph reports folder that contains debug-party-prepared-122.ffs.")
    return [str(executable), str(assets), str(reports), str(output), "--formation-sweep",
            str(bank), str(bank), "12000", "5000", str(ident)]


def check_formation_assets(source: Path, reference: Path):
    if source.resolve() == reference.resolve():
        return
    for name in ("form.bin", "bsc.dat", "boot_data.dat"):
        if (source / name).read_bytes() != (reference / name).read_bytes():
            raise ValueError(f"{name} differs from the project's source. Choose a matching FFSeraph test extract.")


def formation_result(output: Path, bank: int, ident: int):
    with (output / f"formation-sweep-{bank}-{bank}.jsonl").open(encoding="utf-8") as file:
        records = [json.loads(line) for line in file if line.strip()]
    if len(records) != 1 or (records[0].get("bank"), records[0].get("formation")) != (bank, ident):
        raise ValueError("FFSeraph did not report the selected formation.")
    row = records[0]
    outcome = row["outcome"]
    detail = row.get("reason") or row.get("last_script_step")
    summary = f"Formation {bank}/{ident} · {outcome} · {row['frames']} frames"
    return outcome, f"{summary} · {detail}" if detail else summary
