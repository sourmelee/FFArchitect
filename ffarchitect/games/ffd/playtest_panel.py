"""Building and running: retail-safe folders and FFSeraph."""
from __future__ import annotations

import copy
import shutil
import subprocess
import tempfile
from pathlib import Path
from tkinter import filedialog, messagebox

from .event_commands import name
from .playtest import check_formation_assets, formation_arguments, formation_result, map_arguments
from .validation import edited_map_findings


class PlaytestPanel:
    """Part of the FFD window (``window.App``): builds and FFSeraph launches."""

    def unapplied_draft(self):
        """What must be applied or discarded before edits can be written, in words; "" when nothing."""
        if self.event_form_draft():
            return "Apply or discard event property edits before building."
        for windows, text in ((self.message_windows, "message"), (self.command_windows, "command"),
                              (self.database_edit_windows, "database"), (self.property_windows, "event property")):
            if any(window.winfo_exists() and getattr(window, "project", self.project) is self.project
                   and window.has_draft() for window in windows):
                return f"Apply or discard {text} edits before building."
        return ""

    def has_edits(self):
        return bool(self.project.edits or self.project.database_edits or self.project.message_edits
                    or self.project.formation_edits or self.project.name_edits or self.project.tileset_edits or self.project.behaviour_edits
                    or self.project.own_files())

    def build(self):
        if not self.project:
            return
        if not self.project.android.writable:
            self.error(ValueError(self.project.android.reason))
            return
        if (waiting := self.unapplied_draft()):
            messagebox.showinfo("Unapplied edits", waiting, parent=self)
            return
        try:
            introduced = [f for f in edited_map_findings(self.project) if f["origin"] == "introduced"]
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)
            return
        if introduced and not messagebox.askyesno(
                "Potential event problems",
                f"{len(introduced)} introduced warning(s) were found in edited maps. "
                "Use Edit > Check edited maps for details. Build anyway?", parent=self):
            return
        path = filedialog.asksaveasfilename(parent=self, title="Name a NEW output folder")
        if path:
            try:
                self.status.set("Copying and building assets...")
                self.update_idletasks()
                self.project.build(Path(path))
                self.built = Path(path)
                self.status.set(f"Built {self.built.name}; source files were not modified")
            except (OSError, ValueError, KeyError) as exc:
                self.status.set("Build failed; source files were not modified")
                self.error(exc)

    def preview(self):
        if self.playtest_process is not None:
            messagebox.showinfo("Playtest", "Stop or close the active playtest first.", parent=self)
            return
        if not self.current or not self.project:
            messagebox.showinfo("Playtest", "Select a map first.", parent=self)
            return
        if self.has_edits() and not self.built:
            messagebox.showinfo("Playtest", "Build the current edits before launching this map.", parent=self)
            return
        executable = self.playtest_executable("ffseraph_walk")
        if executable is None:
            return
        key = self.current.ref.key
        cell = self.playtest_cell[1] if self.playtest_cell and self.playtest_cell[0] == key else None
        assets = (self.built or self.project.source).resolve()
        spawn = f" at {cell[0]},{cell[1]}" if cell is not None else " at the default spawn"
        self.start_playtest(map_arguments(executable, assets, key, cell), f"Map {key}{spawn} · event-free preview")

    def open_test_play(self):
        """Test play from New Game or a save, on the selected map when a tile was pointed at."""
        from .test_play_window import TestPlayWindow
        if self.needs_project():
            return None
        window = self.raise_tool_window("test-play")
        if window is None:
            return self.keep_tool_window("test-play", TestPlayWindow(self))
        window.use_pointed_tile()
        return window

    def test_assets(self):
        """The folder a test plays: the source itself, or the kept test copy with the current edits.

        Called from the test-play worker thread while its window holds the input; no Tk calls.
        """
        project = self.project
        if not self.has_edits():
            return project.source
        edits = copy.deepcopy((project.edits, project.database_edits, project.message_edits, project.formation_edits,
                               project.name_edits, project.tileset_edits, project.behaviour_edits))
        edits += {name: (path, path.stat().st_size, path.stat().st_mtime_ns) for name, path in project.own_files().items()},
        made = self.test_build
        if made is not None and made["edits"] == edits and made["folder"].is_dir():
            return made["folder"]
        self.test_build = None
        folder = made["folder"] if made is not None else Path(tempfile.mkdtemp(prefix="ffarchitect-files-")) / "assets"
        try:
            files = project.build_for_test(folder, made["files"] if made is not None else ())
        except BaseException:
            shutil.rmtree(folder.parent, ignore_errors=True)
            raise
        self.test_build = {"edits": edits, "folder": folder, "files": files}
        return folder

    def drop_test_build(self):
        made, self.test_build = self.test_build, None
        if made is not None:
            shutil.rmtree(made["folder"].parent, ignore_errors=True)

    def playtest_executable(self, name):
        executable = self.playtest_executables.get(name)
        if executable and executable.is_file():
            return executable
        chosen = filedialog.askopenfilename(parent=self, title=f"Select {name}",
                                            filetypes=[("Executables", "*.exe"), ("All files", "*")])
        if chosen:
            executable = Path(chosen).resolve()
            self.playtest_executables[name] = executable
            return executable
        return None

    def playtest_formation(self, bank, ident):
        if self.playtest_process is not None:
            messagebox.showinfo("Playtest", "Stop or close the active playtest first.", parent=self)
            return
        executable = self.playtest_executable("ffseraph_battle_sweep")
        if executable is None:
            return
        if self.playtest_reports is None:
            directory = filedialog.askdirectory(parent=self, title="Select the FFSeraph reports folder")
            if not directory:
                return
            self.playtest_reports = Path(directory).resolve()
        if self.playtest_formation_assets is None:
            directory = filedialog.askdirectory(parent=self, initialdir=self.project.source,
                title="Select the Android extract used by the FFSeraph Debug anchor")
            if not directory:
                return
            self.playtest_formation_assets = Path(directory).resolve()
        try:
            # The pinned sweep anchor checks the original extract. Formation drafts
            # and project edits belong to separate editor/build workflows.
            if not (self.playtest_reports / "debug-party-prepared-122.ffs").is_file():
                self.playtest_reports = None
                raise ValueError("Select the FFSeraph reports folder containing debug-party-prepared-122.ffs.")
            check_formation_assets(self.project.source, self.playtest_formation_assets)
            directory = Path(tempfile.mkdtemp(prefix="ffarchitect-formation-"))
            args = formation_arguments(executable, self.playtest_formation_assets, self.playtest_reports, directory, bank, ident)
            self.start_playtest(args, f"Formation {bank}/{ident} · headless test on reference data", directory, (bank, ident))
        except (OSError, ValueError) as exc:
            self.playtest_formation_assets = None
            self.error(exc)

    def start_playtest(self, args, label, directory=None, formation=None, closed="Map preview closed."):
        if self.playtest_process is not None:
            messagebox.showinfo("Playtest", "Stop or close the active playtest first.", parent=self)
            return
        try:
            directory = directory or Path(tempfile.mkdtemp(prefix="ffarchitect-map-"))
            log = directory / "playtest.log"
            with log.open("wb") as stream:
                process = subprocess.Popen(args, cwd=directory, stdout=stream, stderr=subprocess.STDOUT)
        except OSError as exc:
            self.error(exc)
            return
        self.playtest_process = process
        self.status.set(f"Running {label}")
        self.output.add("info", f"Playtest files: {directory}")
        self.poll_playtest(process, log, formation, closed=closed)

    def poll_playtest(self, process, log, formation, offset=0, closed=""):
        result = process.poll()
        try:
            with log.open("rb") as stream:
                stream.seek(offset)
                data = stream.read(16384)
        except OSError as exc:
            self.output.add("error", str(exc))
            data = b""
        if data:
            length = len(data) if result is not None or len(data) == 16384 else data.rfind(b"\n") + 1
            for line in data[:length].decode("utf-8", errors="replace").splitlines():
                self.output.add("info", line)
            offset += length
        if result is None or len(data) == 16384:
            self.after(150, self.poll_playtest, process, log, formation, offset, closed)
            return
        self.playtest_process = None
        if any((log.parent / "reports" / "automatic-stops").glob("stop-[0-9]*")):
            self.output.add("warning", f"FFSeraph stopped at something it cannot do yet; its report is in {log.parent}")
        if result != 0:
            if formation is not None:
                self.playtest_formation_assets = None
            self.status.set(f"Playtest exited with code {result}. See Output.")
        elif formation is not None:
            try:
                _, summary = formation_result(log.parent, *formation)
                self.status.set(summary)
            except (OSError, ValueError, KeyError) as exc:
                self.error(exc)
        else:
            self.status.set(closed)

    def stop_playtest(self):
        process = self.playtest_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError as exc:
                if process.poll() is None:
                    self.error(exc)
