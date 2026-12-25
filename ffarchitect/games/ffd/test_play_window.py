"""Test play window: the game program, a save, where to start; prepares in the background and launches."""
from __future__ import annotations

import queue
import shutil
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from . import game_file, new_game, test_play

LAYERS = ((0, "Lower"), (1, "Upper"))
POLL_MS = 100
FAILURES = (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError)


class TestPlayWindow(tk.Toplevel):
    """``app.tool_window('test-play')`` keeps one; paths are remembered in the workspace."""

    __test__ = False                    # not a test case

    def __init__(self, app):
        super().__init__(app)
        self.app, self.project = app, app.project
        self.title("Test play")
        self.transient(app)
        self.minsize(560, 0)
        self.after_id = None
        self.save = None                # the decoded save, when the chosen file can start a test
        self.key = None                 # the map "start here" means
        remembered = app.test_play_paths
        self.game = tk.StringVar(self, value=remembered.get("game") or str(test_play.default_game() or ""))
        self.file = tk.StringVar(self, value=remembered.get("save", ""))
        self.where = tk.StringVar(self, value="save")
        self.x, self.y = tk.StringVar(self, value="0"), tk.StringVar(self, value="0")
        self.layer = tk.StringVar(self, value=LAYERS[0][1])
        self.facing = tk.StringVar(self, value=test_play.FACINGS[0][1])
        self.developer = tk.BooleanVar(self, value=False)
        self.game_note, self.save_note = tk.StringVar(self), tk.StringVar(self)
        self.here_text, self.here_note = tk.StringVar(self), tk.StringVar(self)
        self.note = tk.StringVar(self)
        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)
        self.path_row(outer, 0, "Game", self.game, self.choose_game, self.game_note)
        self.path_row(outer, 2, "Save", self.file, self.choose_save, self.save_note)
        start = ttk.LabelFrame(outer, text="Start", padding=8)
        start.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        ttk.Radiobutton(start, text="From New Game: the title screen, without saves", variable=self.where, value="new",
                        command=self.show_start).pack(anchor="w")
        ttk.Radiobutton(start, text="Where the save was made", variable=self.where, value="save",
                        command=self.show_start).pack(anchor="w")
        self.here_button = ttk.Radiobutton(start, textvariable=self.here_text, variable=self.where, value="here",
                                           command=self.show_start)
        self.here_button.pack(anchor="w")
        spot = ttk.Frame(start)
        spot.pack(fill="x", padx=(20, 0), pady=(4, 0))
        self.spot = []
        for label, variable in (("X", self.x), ("Y", self.y)):
            ttk.Label(spot, text=label).pack(side="left")
            box = ttk.Spinbox(spot, textvariable=variable, from_=0, to=255, width=5)
            box.pack(side="left", padx=(4, 8))
            self.spot.append(box)
        button = ttk.Button(spot, text="Choose on map...", command=self.choose_tile)
        button.pack(side="left", padx=(0, 8))
        self.spot.append(button)
        for label, variable, choices in (("Layer", self.layer, LAYERS), ("Facing", self.facing, test_play.FACINGS)):
            ttk.Label(spot, text=label).pack(side="left")
            box = ttk.Combobox(spot, textvariable=variable, values=[name for _value, name in choices],
                               state="readonly", width=7)
            box.pack(side="left", padx=(4, 8))
            self.spot.append(box)
        ttk.Label(start, textvariable=self.here_note, wraplength=600).pack(anchor="w", padx=(20, 0))
        ttk.Checkbutton(outer, text="Developer tools in the game", variable=self.developer).grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(outer, wraplength=640, text=(
            "The test runs on a copy of the save and on a temporary copy of the edited files. Your save and the "
            "opened folder are only read. Saves made while testing stay in the test's own folder.")).grid(
                row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.progress = ttk.Progressbar(outer, mode="indeterminate")
        self.progress.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self.progress.grid_remove()
        ttk.Label(outer, textvariable=self.note, wraplength=640).grid(row=8, column=0, columnspan=3, sticky="w",
                                                                      pady=(6, 0))
        buttons = ttk.Frame(outer)
        buttons.grid(row=9, column=0, columnspan=3, sticky="e", pady=(8, 0))
        self.start_button = ttk.Button(buttons, text="Start", command=self.start)
        self.start_button.pack(side="left", padx=6)
        self.close_button = ttk.Button(buttons, text="Close", command=self.destroy)
        self.close_button.pack(side="left")
        self.protocol("WM_DELETE_WINDOW", lambda: None if self.after_id else self.destroy())
        self.bind("<Escape>", lambda _event: None if self.after_id else self.destroy())
        self.bind("<Return>", lambda _event: self.start())
        self.read_save()
        if new_game.starts_own_game(self.project) or not self.file.get():
            self.where.set("new")
        self.use_pointed_tile()
        self.start_button.focus_set()

    def path_row(self, parent, row, label, variable, command, note):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w")
        ttk.Entry(parent, textvariable=variable, state="readonly", width=70).grid(row=row, column=1, sticky="ew", padx=6)
        ttk.Button(parent, text="Choose...", command=command).grid(row=row, column=2)
        ttk.Label(parent, textvariable=note, wraplength=520).grid(row=row + 1, column=1, columnspan=2, sticky="w",
                                                                  padx=6, pady=(0, 6))

    # ---- choices --------------------------------------------------------------
    def use_pointed_tile(self):
        """Point "start here" at the selected map and the tile last pointed at on it."""
        current = self.app.current
        self.key = current.ref.key if current is not None else None
        if self.key is None:
            self.here_text.set("On the selected map (select one in the editor)")
            if self.where.get() == "here":
                self.where.set("save")
        else:
            self.here_text.set(f"On the selected map: {self.app.namer().label(('map', self.key))}")
            pointed = self.app.playtest_cell
            if pointed and pointed[0] == self.key:
                self.x.set(str(pointed[1][0]))
                self.y.set(str(pointed[1][1]))
                if self.where.get() != "new":
                    self.where.set("here")
        self.show_start()

    def show_start(self):
        here = self.where.get() == "here" and self.key is not None
        self.here_button.configure(state="normal" if self.key is not None else "disabled")
        for widget in self.spot:
            widget.configure(state=("readonly" if widget.winfo_class() == "TCombobox" else "normal") if here else "disabled")
        note = ""
        if here and self.save is not None and self.save["bank"]["story"] != int(self.key.split(":")[0]):
            note = ("The save is in another chapter than this map. The test moves the story to the map's chapter and "
                    "keeps the save's party and switches, so events can differ from normal play.")
        self.here_note.set(note)

    def choose_game(self):
        chosen = filedialog.askopenfilename(parent=self, title="Select the FFSeraph game (ffseraph_desktop)",
                                            filetypes=[("Programs", "*.exe"), ("All files", "*")])
        if chosen:
            self.game.set(str(Path(chosen).resolve()))
            self.game_note.set("")
            self.remember()

    def choose_save(self):
        previous = Path(self.file.get()) if self.file.get() else None
        folder = previous.parent if previous and previous.parent.is_dir() else None
        if folder is None and self.game.get():
            folder = next((path for path in (Path(self.game.get()).parent / "saves",) if path.is_dir()), None)
        chosen = filedialog.askopenfilename(parent=self, title="Select a save (.ffsave)", initialdir=folder,
                                            filetypes=[("FFSeraph saves", "*.ffsave"), ("All files", "*")])
        if chosen:
            self.file.set(str(Path(chosen).resolve()))
            self.read_save()
            self.show_start()
            self.remember()

    def remember(self):
        self.app.test_play_paths = {name: value for name, value in
                                    (("game", self.game.get()), ("save", self.file.get())) if value}

    def read_save(self):
        self.save = None
        if not self.file.get():
            self.save_note.set("Choose a game file made with FFSeraph: save-1.ffsave and so on in its saves folder.")
            return
        try:
            save = test_play.decode_save(Path(self.file.get()).read_bytes())
            self.save_note.set(test_play.describe(save, self.map_name, self.app.knowledge.chapter))
            self.save = save
        except FAILURES as exc:
            self.save_note.set(str(exc))

    def map_name(self, story, map_id):
        key = next((key for key, ref in self.project.maps.items() if (ref.group, ref.map_id) == (story, map_id)), None)
        return self.app.namer().name(("map", key)) if key else ""

    def choose_tile(self):
        from .destination_picker import CoordinatePicker, preview_map
        try:
            preview = preview_map(self.project, self.app.assets, self.project.map(self.key))
            picker = CoordinatePicker(self, preview, "Where does the test start?", (int(self.x.get()), int(self.y.get())))
        except FAILURES as exc:
            self.note.set(str(exc))
            return
        picker.wait_visibility()
        picker.grab_set()
        self.wait_window(picker)
        if picker.result is not None:
            self.x.set(str(picker.result[0]))
            self.y.set(str(picker.result[1]))

    def place(self):
        if self.where.get() != "here":
            return None
        if self.key not in self.project.maps:
            raise ValueError("Select a map in the editor first.")
        info = self.project.map(self.key).info
        try:
            x, y = int(self.x.get()), int(self.y.get())
        except ValueError:
            raise ValueError("X and Y must be whole numbers.") from None
        if not (0 <= x < info["w"] and 0 <= y < info["h"]):
            raise ValueError(f"The map is {info['w']} \u00d7 {info['h']} tiles; {x},{y} is outside it.")
        layer = next(value for value, name in LAYERS if name == self.layer.get())
        facing = next(value for value, name in test_play.FACINGS if name == self.facing.get())
        return test_play.Place(self.key, x, y, layer, facing)

    # ---- launch ---------------------------------------------------------------
    def start(self):
        if self.after_id is not None:
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("The project changed; open Test play again.")
            if self.app.playtest_process is not None:
                raise ValueError("FFSeraph is still running. Close it or use Game > Stop FFSeraph.")
            if not self.game.get():
                raise ValueError("Choose the FFSeraph game first.")
            if self.save is None and self.where.get() != "new":
                raise ValueError("Choose a save first, or start from New Game.")
            place = self.place()
            if (waiting := self.app.unapplied_draft()):
                raise ValueError(waiting)
        except FAILURES as exc:
            self.note.set(str(exc))
            return
        self.note.set("Copying the edited files..." if self.app.has_edits() else "Checking the save..." if self.where.get() != "new"
                      else "Starting...")
        self.answers = queue.Queue()
        self.start_button.configure(state="disabled")
        self.close_button.configure(state="disabled")
        self.progress.grid()
        self.progress.start(12)
        self.grab_set()                 # the edits must not change while they are written
        game, save, developer = Path(self.game.get()), Path(self.file.get()), self.developer.get()
        from_start = self.where.get() == "new"
        threading.Thread(target=self.prepare, args=(game, save, place, developer, from_start), daemon=True).start()
        self.after_id = self.after(POLL_MS, self.poll)

    def prepare(self, game, save, place, developer, from_start=False):
        """Worker thread: no Tk calls. The answer is (error, version, command line, folder)."""
        folder = None
        try:
            version = test_play.game_version(game)
            assets = self.app.test_assets()
            folder = Path(tempfile.mkdtemp(prefix="ffarchitect-test-"))
            if assets != self.project.source:
                game_file.write_card(self.project.game_details if from_start else {}, assets.parent)
            if from_start:
                args = test_play.start_new_game(game, assets, folder, developer, save if save.is_file() else None)
            else:
                args = test_play.start(game, assets, save, folder, place, developer, keep_actors=not self.project.edits)
                if assets != self.project.source:
                    test_play.name_the_game(game, assets, folder / "test.ffsave", self.project.game_details)
            self.answers.put((None, version, args, folder))
        except Exception as exc:        # shown in the window; a silent worker would leave it waiting
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
            self.answers.put((exc, None, None, None))

    def poll(self):
        try:
            error, version, args, folder = self.answers.get_nowait()
        except queue.Empty:
            self.after_id = self.after(POLL_MS, self.poll)
            return
        self.after_id = None
        self.grab_release()
        self.progress.stop()
        self.progress.grid_remove()
        self.start_button.configure(state="normal")
        self.close_button.configure(state="normal")
        if error is not None:
            self.note.set(str(error))
            self.app.output.add("error", f"Test play: {error}")
            return
        self.game_note.set(f"FFSeraph {version}")
        self.note.set("The game is running. The Output panel shows its messages.")
        where = {"new": "New Game", "save": "the save's place"}.get(self.where.get(),
                                                                   f"{self.key} at {self.x.get()},{self.y.get()}")
        self.app.start_playtest(args, f"Test play from {where} \u00b7 FFSeraph {version}", folder, closed="Test play closed.")

    def destroy(self):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None
        super().destroy()
