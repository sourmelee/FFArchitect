"""Private Android 1.2.0 snapshots. Keep the manager's bytes beside decoded editor assets."""
from pathlib import Path
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

from .android_versions import AndroidAssessment, assess_android
from .project import Project, digest

FEATURES = ("Dash", "Wide and 4:3", "Jobs of both sides", "Stronger Jobless",
            "Guests and formation", "Shared summons", "Reward settings", "Battle rules",
            "Enemy changes", "Challenge dungeons", "Shops and treasure", "Worlds of Light and Darkness")


def read_pak(path):
    if path.stat().st_size > 1564 << 20:
        raise ValueError("Snapshot too large")
    with path.open("rb") as f:
        header = f.read(28)
        if len(header) != 28 or header[:4] != b"FFLP":
            raise ValueError("Choose an FFLmod .pak snapshot")
        version, mask, count, size, length, check = struct.unpack_from("<6I", header, 4)
        if (version != 1 or mask > 4095 or count > 4096 or size > 65536
                or length != path.stat().st_size):
            raise ValueError("Unknown or truncated FFLmod snapshot")
        records, names = f.read(12 * count), f.read(size)
        h = 2166136261
        for b in header[8:24] + records + names:
            h = ((h ^ b) * 16777619) & 0xffffffff
        if h != check or len(records) != 12 * count or len(names) != size:
            raise ValueError("Damaged snapshot index")
        files = {}
        pos = 0
        for start, offset, n in struct.iter_unpack("<III", records):
            end = names.find(b"\0", start)
            stem = names[start:end].decode("ascii")
            if (start != pos or end < 0 or not re.fullmatch(r"[a-zA-Z0-9_]{1,100}", stem)
                    or stem.lower() in files or offset != f.tell() or not 0 < n <= 64 << 20):
                raise ValueError("Invalid snapshot entry")
            files[stem.lower()] = (stem, f.read(n))
            if len(files[stem.lower()][1]) != n:
                raise ValueError("Truncated snapshot entry")
            pos = end + 1
        if pos != size or f.tell() != length:
            raise ValueError("Unexpected trailing snapshot data")
    return mask, list(files.values())


def unpack(stem, raw, original):
    from ffd.containers.obb import convert_for_proper_mode
    data = raw
    if data.startswith(b"INM") and data[-8:-4] == b"FLGS":
        data = b"INP" + data[3:-8]
    name, data, kind = convert_for_proper_mode(stem + ".dat", data)
    if kind == "icp_failed":
        raise ValueError("Cannot decode " + stem)
    if kind == "passthrough":
        name = original.get(stem.lower(), name)
    return name, data


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fingerprint(folder):
    return {f.name: digest(f.read_bytes()) for f in folder.iterdir()
            if f.suffix.lower() in (".dat", ".msd", ".bin") and f.is_file()}


def import_pak(source, pak, dest):
    """Use a new private workspace. Never enable retail writes on the modified folder."""
    source, dest = source.resolve(), dest.resolve()
    if assess_android(source).release_id != "android-1.2.0-core" or not (source / "system_message.msd").is_file():
        raise ValueError("Open a clean 1.2.0 extraction with .msd messages first")
    if dest.exists() or dest.is_relative_to(source):
        raise ValueError("Choose a new directory outside the Android source")
    mask, files = read_pak(pak)
    clean = Project(source)
    clean._check_destination(dest)
    original = {f.stem.lower(): f.name for f in source.iterdir() if f.is_file()}
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp) / "import"
        folder = root / "assets"
        shutil.copytree(source, folder)
        (root / "Overrides").mkdir()
        shutil.copyfile(pak, root / "base.pak")
        entries = {}
        for stem, data in files:
            name, decoded = unpack(stem, data, original)
            target = folder / name
            if re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", stem) or target.parent != folder:
                raise ValueError("Unsupported Android filename")
            target.write_bytes(decoded)
            entries[stem] = name
        info = dict(format="fflmod/1", source=str(source), base=digest((root / "base.pak").read_bytes()),
                    off=mask, entries=entries, data=fingerprint(folder))
        write_json(root / "fflmod.json", info)
        key = digest((root / "fflmod.json").read_bytes())
        ModProject(folder, key)
        root.rename(dest)
    project = ModProject(dest / "assets", key)
    project.set_asset_pack(dest / "Overrides")
    path = dest / "Android.ffarchitect"
    project.save(path)
    return project, path


class ModProject(Project):
    """Edits on a compiled overlay never authorize an OBB or a retail build."""
    def __init__(self, source, key, *, workspace=None):
        self.workspace = workspace or source.resolve().parent
        raw = (self.workspace / "fflmod.json").read_bytes()
        if digest(raw) != key:
            raise ValueError("The FFLmod workspace changed. Import the snapshot again.")
        self.mod_digest = key
        self.info = json.loads(raw)
        self.clean = Path(self.info["source"])
        super().__init__(source)
        self.android = self._assessment()
        self.off = self.info["off"]

    def _assessment(self):
        clean = assess_android(self.clean)
        if (clean.release_id != "android-1.2.0-core" or self.info["format"] != "fflmod/1"
                or fingerprint(self.source) != self.info["data"]):
            raise ValueError("The 1.2.0 source or FFLmod working data changed. Reimport the pack.")
        return AndroidAssessment("fflmod-1.2.0", True, "Experimental FFLmod copy. Export as a private pack only.",
                                 clean.operations)

    def _require_writable(self, operation="build"):
        # Recheck the whole snapshot for each build. Interactive edits already bind
        # their map or table to a content hash and never write to the source.
        if self._loading:
            return
        assessment = self._assessment() if operation == "build" else self.android
        if operation not in assessment.operations:
            raise ValueError("Unsupported FFLmod operation " + operation)

    def _staged_project(self, staged):
        return ModProject(staged, self.mod_digest, workspace=self.workspace)

    def build(self, destination):
        raise ValueError("Use Tools → FFLmod → Export Android pack for this project")

    def structural_changes(self):
        return ["FFLmod snapshot"] + super().structural_changes()


def payloads(project):
    project._check_operations()
    out = {}
    if isinstance(project, ModProject):
        pak = project.workspace / "base.pak"
        if digest(pak.read_bytes()) != project.info["base"]:
            raise ValueError("The original snapshot changed")
        for stem, data in read_pak(pak)[1]:
            out[stem] = (stem + ".dat", data)
    elif project.android.release_id != "android-1.2.0-core":
        raise ValueError("FFLmod requires a matched Android 1.2.0 project")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for f in project.source.iterdir():
            if f.suffix.lower() in (".dat", ".bin", ".msd") and f.is_file():
                shutil.copyfile(f, folder / f.name)
        for name in project.build_data(folder):
            out[Path(name).stem] = (name, (folder / name).read_bytes())
    for name, path in project.own_files().items():
        project.check_own_file(name, path)
        out[Path(name).stem] = (name, path.read_bytes())
    return out


def export_pack(project, path, *, mask=None, identity=None):
    path = path.resolve()
    if path.is_relative_to(project.source) or (isinstance(project, ModProject) and path.is_relative_to(project.clean)):
        raise ValueError("Choose a destination outside the source folders")
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Choose a new ZIP file")
    files = payloads(project)
    if mask is None:
        mask = getattr(project, "off", None)
    if not files and mask is None:
        raise ValueError("There are no applied changes to export")
    meta = dict(id=identity or re.sub("[^a-z0-9-]", "-", path.stem.lower()).strip("-")[:60] or "ffd",
                name=path.stem, ffarchitect=True, version="1", description="Private FFArchitect build for Android 1.2.0")
    if mask is not None:
        if type(mask) is not int or not 0 <= mask < 4096:
            raise ValueError("Invalid feature mask")
        meta["fflmodOff"] = mask
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        tmp = Path(temp) / "pack.zip"
        with zipfile.ZipFile(tmp, "x", zipfile.ZIP_DEFLATED) as z:
            z.writestr("pack.json", json.dumps(meta))
            for name, data in sorted(files.values()):
                z.writestr(name, data)
        tmp.rename(path)
    return len(files)


def compile_zips(jar, packs, obb, out):
    """Run only a trusted local copy of the fork's desktop pack builder."""
    java = shutil.which("java") or "java"
    if sys.platform == "win32":
        home = Path(os.environ.get("JAVA_HOME", "")) / "bin/java.exe"
        if os.environ.get("JAVA_HOME") and home.is_file():
            java = str(home)
        elif "javapath" in java.lower():
            installed = Path(os.environ["ProgramFiles"]) / "Java"
            java = str(next(iter(sorted(installed.glob("jdk-*/bin/java.exe"), reverse=True)), java))
    proc = subprocess.run([java, "-jar", str(jar), str(out), str(obb or "-"), *map(str, packs)],
                          capture_output=True, text=True, errors="replace")
    if proc.returncode:
        raise ValueError(proc.stderr[-1700:] or "Pack compilation failed")


def export_module(project, dest):
    """Make an editable module copy, leaving the Android project available for the return trip."""
    from oracle_checkout import oracle_root
    from ..seraph.project import Project as ModuleProject
    if isinstance(project, ModProject) and dest.resolve().is_relative_to(project.clean):
        raise ValueError("Choose a destination outside the Android source")
    project._check_destination(dest.resolve())
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        folder = Path(tmp) / "assets"
        shutil.copytree(project.source, folder)
        project.build_data(folder)
        project.write_own_files(folder)
        proc = subprocess.run([sys.executable, "-B", str(oracle_root() / "tools/ffd_module.py"),
                               "--android", str(folder), "--out", str(dest / "ffd"), "--maps", "all", "--no-music"],
                              capture_output=True, text=True, errors="replace")
        if proc.returncode:
            raise ValueError(proc.stderr[-1500:] or "Module build failed")
    module = ModuleProject(dest / "ffd")
    module.save(dest / "Module.ffarchitect")
    write_json(dest / "android-origin.json", {"native": native_key(project), "module": module.digest})


def native_key(project):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "base.ffarchitect"
        project.save(path)
        state = json.loads(path.read_bytes())
    for key in ("annotations", "fflmod_off", "game_details", "version"):
        state.pop(key, None)
    state["pictures"] = {name: digest(file.read_bytes()) for name, file in project.own_files().items()}
    return digest(json.dumps(state, sort_keys=True).encode())


def from_module(project, path):
    """Translate only reversible edits on a paired module. Never change the open project."""
    from ..seraph.project import Project as ModuleProject
    from .database_fields import FIELDS
    module = ModuleProject.load(path)
    pair = module.source.parent / "android-origin.json"
    if not pair.is_file() or json.loads(pair.read_bytes()) != {"native": native_key(project), "module": module.digest}:
        raise ValueError("Open the Android project as it was when this module copy was made.")
    edits = module.edits
    if any(v for k, v in edits.items() if k not in ("maps", "tables", "begin")) or edits["begin"] != module.initial_map:
        raise ValueError("New rooms, objects, routes, imports and a different opening map need the Android editor.")
    with tempfile.TemporaryDirectory() as tmp:
        saved = Path(tmp) / "copy.ffarchitect"
        project.save(saved)
        result = Project.load(saved)
    rows = module.tables["maps"]["rows"]
    keys = {(ref.group, ref.map_id): k for k, ref in result.maps.items()}
    by_name = {row["map"]: keys.get((row["group"], row["id"])) for row in rows if row["map"]}
    for name, changes in edits["maps"].items():
        key = by_name.get(name)
        if key is None:
            raise ValueError(f"No original Android map for {name}")
        source = module._original(name)
        m = result.map(key)
        layers = [i for i, offset in enumerate(m.offsets) if offset is not None]
        sheets = [f"sheet-{m.info[f'mc_id_slot{i}']}-{m.info[f'variant_slot{i}']}" for i in (0, 1)]
        for cell, word in changes.items():
            if cell == "start" or cell.startswith("wall"):
                raise ValueError(f"Edit starts and collision in the Android project ({name}).")
            plane, x, y = map(int, cell.split(":"))
            if plane >= len(layers):
                raise ValueError("A generated layer cannot be transferred")
            layer = layers[plane]
            old = result.effective_tile(m, layer, x, y)
            before = source["layers"][plane]["tiles"][y][x]
            if old and (sheets[old >> 8] != source["sheets"][before >> 8] or old & 255 != before & 255):
                raise ValueError(f"Source tile differs on {name}")
            sheet = source["sheets"][word >> 8]
            if sheet not in sheets:
                raise ValueError("Generated tiles cannot be transferred")
            result.paint(key, layer, x, y, (sheets.index(sheet) << 8 | word & 255) if word else 0)
    for table, changes in edits["tables"].items():
        columns = {f.name: i for i, f in enumerate(FIELDS.get(table, ())) if f.name}
        for address, value in changes.items():
            index, column = address.split(":")
            ident = int(index)
            original = module.tables[table]["rows"][ident]
            if table == "maps" and column in ("song", "battle_song"):
                result.set_map_properties(by_name[original["map"]], {column: value})
                continue
            if column not in columns or type(value) is not int:
                raise ValueError(f"Edit {table}.{column} in the Android editor. It has no matching numeric field.")
            values = result.database_values(table, ident)
            if values[columns[column]] != original[column]:
                raise ValueError(f"{table} {ident} differs from the original module")
            values[columns[column]] = value
            result.set_database_values(table, ident, values)
    return result
