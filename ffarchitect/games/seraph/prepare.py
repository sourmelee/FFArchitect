"""Run FFOracle's existing local importers. No game parser or provider code lives here."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from oracle_checkout import oracle_root

from ...core.paths import checkout_root, publish_directory
from .format import add_empty_bag, checker, needs_bag, pack, read_json, snapshot, write_json
from .project import Project, check_destination

EDITIONS = {"ffd": "Final Fantasy Dimensions (module copy)",
            "ff4-advance": "Final Fantasy IV Advance", "ff5-advance": "Final Fantasy V Advance",
            "ff5-android": "Final Fantasy V (Android)", "ff6-advance": "Final Fantasy VI Advance",
            "ff7": "Final Fantasy VII (PlayStation and Record Keeper)",
            "ff8": "Final Fantasy VIII (PlayStation and Record Keeper)",
            "ff9": "Final Fantasy IX (PlayStation and Record Keeper)",
            "ff4-psp": "Final Fantasy IV (PSP with Advance)"}
for number, title in enumerate(("I", "II", "III", "IV", "V", "VI"), 1):
    EDITIONS[f"ff{number}-pixel"] = f"Final Fantasy {title} Pixel Remaster"
    if number <= 3:
        EDITIONS[f"ff{number}-famicom"] = f"Final Fantasy {title} Famicom"


def _run(tool, args, folder):
    return subprocess.run([sys.executable, "-B", tool, *args], cwd=folder,
                          env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), capture_output=True)


def _complete_disc_tables(staged, source, manifest):
    """Use FFSentinel's newer disc reader if FFOracle's bundled writer predates new_game."""
    root = Path(os.environ.get("FFSENTINEL_DIR") or checkout_root().parent / "FFSentinel").resolve()
    tool = root / "tools" / "ff7_module_tables.py"
    if not tool.is_file():
        raise ValueError("Update FFOracle or set FFSENTINEL_DIR to a checkout with the VII inventory tables.")
    other = staged.parent / "disc"
    result = _run(tool, [source, "--out", other], staged.parent)
    if result.returncode:
        raise ValueError("FFSentinel could not read the initial inventory from this disc.")
    extra = ("new_game", "bag", "starting_bag")
    # Confirm that both readers agree on the edition and every shared table.
    for name, file in manifest["tables"].items():
        if not checker().NAME.fullmatch(name) or file != f"tables/{name}.json":
            raise ValueError("Unexpected table path in the VII export")
        if name == "figures":
            continue
        ours = read_json(staged / file)
        theirs = read_json(other / "tables" / (name + ".json"))
        if name == "characters":
            ours["columns"].pop("figure")
            for row in ours["rows"]:
                row.pop("figure")
        if ours != theirs:
            raise ValueError(f"FFOracle and FFSentinel disagree on {name}. Update both before importing.")
    for name in extra:
        file = f"tables/{name}.json"
        if name in manifest["tables"] or (staged / file).exists() or not (other / file).is_file():
            raise ValueError("Expected a complete set of VII starting tables from FFSentinel.")
        write_json(staged / file, read_json(other / file))
        manifest["tables"][name] = file
    write_json(staged / "module.json", manifest)


def _recover_pixel_columns(staged, manifest, result):
    """Some PR writers fill absent optional fields with a scalar zero, even lists."""
    if b"module_check.Wrong: people row 0, keeps: a list" not in result.stderr:
        return False
    for name, optional in (("people", {"keeps": "list:u16", "heals": "u8"}), ("chests", {"stone": "i32"})):
        file = f"tables/{name}.json"
        if manifest["tables"].get(name) != file:
            return False
        data = read_json(staged / file)
        if not data["rows"]:
            continue
        for key, kind in optional.items():
            if data["columns"].get(key) == kind and all(type(row.get(key)) is int and row[key] == 0
                                                       for row in data["rows"]):
                del data["columns"][key]
                for row in data["rows"]:
                    del row[key]
                data["source"]["from"] += f" (FFArchitect omitted the unused {key} placeholders.)"
        write_json(staged / file, data)
    return True


def _finish_incomplete_export(edition, staged, source, result):
    """Only finish known incomplete exports. Any other importer failure stays a failure."""
    if not (staged / "module.json").is_file() or (staged / "tables.ffmd").exists():
        return False
    snapshot(staged)
    manifest = read_json(staged / "module.json")
    if manifest.get("id") != edition or manifest.get("local") is not True:
        return False
    if edition.endswith("-pixel") and _recover_pixel_columns(staged, manifest, result):
        pass
    elif edition == "ff7" and b"Wrong: the ruleset needs the table new_game" in result.stdout:
        _complete_disc_tables(staged, source, manifest)
    elif b"module_check.Wrong: the ruleset needs the table bag" in result.stderr and needs_bag(manifest):
        add_empty_bag(staged, manifest)
    elif ((edition.endswith("-pixel") and b"is a level its map does not have" in result.stderr)
          or (edition in ("ff2-famicom", "ff3-famicom") and b"scenes has no column map" in result.stderr)
          or (edition == "ff5-android" and b"lies behind the end of music/" in result.stderr)):
        # Project and pack below apply the same checks as opening an existing export.
        pass
    else:
        return False
    project = Project(staged)
    pack(staged, project.manifest, project.maps)
    return True


def prepare(edition, source, parent, dump=None, walls=None, *, maps="start"):
    """Build the written module separately, check it and publish it under its own name."""
    if edition not in EDITIONS:
        raise ValueError("Choose a supported edition")
    source = Path(source).resolve(strict=True)
    parent = Path(parent).resolve(strict=True)
    target = parent / edition
    check_destination(target, source)
    if walls is not None:
        walls = Path(walls).resolve(strict=True)
        if edition != "ff5-advance" or not all((walls / f).is_file() for f in ("mpkh0.dat", "boot_data_ad.dat")):
            raise ValueError("To add walls to V Advance, select the extracted Final Fantasy V Android folder")
        check_destination(target, walls)
    root = oracle_root().resolve()
    if edition == "ffd":
        if maps not in ("start", "all"):
            raise ValueError("Choose the starting map or all supported maps")
        tool = root / "tools" / "ffd_module.py"
        args = ["--android", source, "--maps", maps]
    elif edition in ("ff7", "ff8", "ff9"):
        if not dump:
            raise ValueError("Select the Record Keeper dump too")
        dump = Path(dump).resolve(strict=True)
        check_destination(target, dump)
        tool = root / "tools" / (edition + "_module.py")
        args = ["--disc", source, "--ffrk", dump]
        if edition != "ff7" or (tool.is_file() and "def add_songs(" in tool.read_text(encoding="utf-8")):
            args += ["--songs", "none"]
    elif edition.endswith("-pixel"):
        tool = root / "ffd/titles/ffsentinel/tools/pr_module.py"
        args = [source, "--only", "tables,maps"]
    elif edition.endswith("-famicom"):
        tool = root / "ffd/titles/ffsentinel/tools" / (edition[:3] + "_module.py")
        args = ["--nes", source, "--only", "tables,maps"]
        if edition == "ff2-famicom" and dump:
            dump = Path(dump).resolve(strict=True)
            check_destination(target, dump)
            args += ["--names" if dump.suffix.lower() == ".gba" else "--english", dump]
    elif edition == "ff4-psp":
        if not dump:
            raise ValueError("Select the PSP disc or extracted folder too")
        dump = Path(dump).resolve(strict=True)
        check_destination(target, dump)
        tool = root / "ffd/titles/ffsentinel/tools/ff4_module.py"
        args = ["--look", "psp", "--gba", source, "--psp", dump, "--only", "tables,maps"]
    else:
        game, look = edition.split("-")
        tool = root / "ffd" / "titles" / "ffsentinel" / "tools" / (game + "_module.py")
        # VI currently offers only the Advance edition and has no --look option.
        args = [] if game == "ff6" else ["--look", look]
        args += ["--only", "tables,maps", "--android" if look == "android" else "--gba", source]
        if walls is not None:
            args += ["--android", walls]
    if not tool.is_file():
        raise ValueError(f"Your FFOracle checkout has no {tool.name}. Select a newer checkout with FFORACLE_DIR.")
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        staged = Path(temp) / edition
        result = _run(tool, [*args, "--out", staged], temp)
        if result.returncode and not _finish_incomplete_export(edition, staged, source, result):
            detail = (result.stderr or result.stdout).decode("utf-8", "replace").strip().splitlines()
            reason = detail[-1][:500] if detail else "Check your source files."
            if edition in ("ff7", "ff8", "ff9") and reason == "LookupError" and any(
                    "in figure_sheet" in line for line in detail):
                reason = "The Record Keeper data is missing a required figure. Select the full dump."
            raise ValueError(f"FFOracle could not prepare {EDITIONS[edition]}. {reason}")
        if walls is not None:
            if not any("#" in row for path in (staged / "maps").glob("*.json") for row in read_json(path)["walls"]):
                raise ValueError("FFOracle supplied no walls. Check the FFV Android files and the FFOracle version.")
            # Keep the second edition visible in Rules and sources even with
            # builders that only credit the cartridge in a mixed export.
            manifest = read_json(staged / "module.json")
            origin = {"game": "ff5", "edition": "android"}
            if origin not in manifest["sources"]:
                manifest["sources"].append(origin)
                write_json(staged / "module.json", manifest)
        project = Project(staged)
        if project.manifest["id"] != edition or not project.manifest["local"]:
            raise ValueError("FFOracle returned a different module or did not mark it local")
        publish_directory(staged, target)
        project.source = target
        return project
