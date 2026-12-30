"""Run the neutral-core player only on a fresh module, isolated from the editor's source."""
import shutil
import subprocess
import tempfile
from pathlib import Path


def _check_dimensions_player(program, temp):
    """Catch pre-D1 players before copying and repacking over a thousand maps."""
    try:
        result = subprocess.run([program, "--list-providers"], cwd=temp, capture_output=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=5)
    except subprocess.TimeoutExpired:
        return
    # This listing is optional. Only act on a known format and still run the
    # real module check when the rule is present (even if marked "planned").
    lines = result.stdout.splitlines()
    if result.returncode or b"slot turns required one" not in lines:
        return
    turns = [line.split() for line in lines if line.startswith(b"provider turns ")]
    if not turns or any(len(parts) < 4 or parts[3] != b"offers" for parts in turns):
        return
    if not any(parts[2] == b"ffd-atb" for parts in turns):
        raise ValueError(f"{program.name} does not recognize the Dimensions module rule ffd-atb. "
                         "Use Module → Choose FFSeraph player… to select an updated modules build "
                         "(FFSeraphGame-modules-test.exe on Windows).")


def _playtest_player(program, folder):
    """SDL_GetBasePath points to the executable, even with a temporary cwd."""
    folder.mkdir()
    files = [program, *program.parent.glob("*.dll"), *program.parent.glob("*.ttf")]
    for path in files:
        if path.is_file():
            shutil.copyfile(path, folder / path.name)
    return folder / program.name


def play(project, executable, name=None):
    """Check the staged build. With a selected map, also request the walking window."""
    program = Path(executable).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="ffarchitect-walk-") as temp:
        if project.manifest["ruleset"].get("turns") == "ffd-atb":
            _check_dimensions_player(program, temp)
        folder = Path(temp) / project.manifest["id"]
        project.build(folder, preview=name)
        try:
            result = subprocess.run([program, "--check-module", folder], cwd=temp, capture_output=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("FFSeraph did not finish checking this module within 30 seconds") from exc
        report = result.stdout.decode("utf-8", "replace")
        if result.returncode or not report.startswith("Module: "):
            reason = result.stderr.decode("utf-8", "replace").strip()
            raise ValueError(reason or "Select an FFSeraph build with module support (--check-module and --module).")
        if name is None:
            return report.strip()
        # A dot cannot occur in a module ID.
        isolated = _playtest_player(program, Path(temp) / ".player")
        result = subprocess.run([isolated, "--module", folder], cwd=temp, capture_output=True)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf-8", "replace").strip() or
                             f"FFSeraph exited with code {result.returncode}")
        # A player can walk successfully while reporting an unavailable menu.
        warning = result.stderr.decode("utf-8", "replace").strip()
        return "\n".join(filter(None, (report.strip(), warning)))
