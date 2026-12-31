"""An experimental module workspace beside the original Android editor."""
from __future__ import annotations

import copy
import gc
import os
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from ...core.paths import checkout_root
from ...core.pickers import choose_label
from ...shell import FAILURES, Shell
from . import MODULE
from .author import create
from .author_window import NewModule
from .database import Database, title
from .format import checker, read_json, regular
from .map_panel import MapPanel
from .play import play
from .prepare import EDITIONS, prepare
from .route_window import BattleDialog, ExitDialog, ObjectDialog, RoomDialog


class App(MapPanel, Shell):
    OPEN_FOLDER = "Open module folder..."
    WELCOME_STEPS = (
        "Choose Module → New module, open a folder containing module.json or prepare one with FFOracle.",
        "Edit the map and database, then save an FFArchitect project outside that folder.",
        "Build a new local copy or test the selected map with an experimental FFSeraph modules player.",
    )
    TOOLBAR = (
        (("open_folder", "Open module folder", "open_folder"), *Shell.TOOLBAR[0][1:]),
        *Shell.TOOLBAR[1:],
        (("database", "Database", "open_database"), ("build", "Build module", "build"),
         ("playtest", "Walk selected map", "test_play")),
    )
    TOOLBAR_ACTIONS = {**Shell.TOOLBAR_ACTIONS, "playtest": "test_play"}

    def init_panels(self, workspace):
        self.current = self.stroke = self.job = None
        self.settings = copy.deepcopy(workspace.modules)
        options = self.settings.get(MODULE.key, {})
        self.player = options.get("player", "")
        self.query = tk.StringVar(self)
        self.tool = tk.StringVar(self, "Inspect")
        self.zoom = tk.IntVar(self, int(options["zoom"]) if options.get("zoom") in ("1", "2", "3") else 1)
        self.facing = tk.StringVar(self, "down")
        self.walls = tk.BooleanVar(self, options.get("walls", "1") == "1")
        self.grid_on = tk.BooleanVar(self, options.get("grid") == "1")
        self.solo = tk.BooleanVar(self, False)
        self.match_tiles = tk.BooleanVar(self, False)
        self.target_info.set("FFSeraph · experimental")
        self.status.set("Open a module folder or project.")

    def panel_settings(self):
        # During a switch the shell already points to the next game.
        self.settings[MODULE.key] = {"player": self.player, "zoom": str(self.zoom.get()),
                                     "grid": str(int(self.grid_on.get())), "walls": str(int(self.walls.get()))}
        return {"modules": self.settings}

    def reset_panels(self, defaults):
        self.player = ""
        self.zoom.set(1)
        self.grid_on.set(False)
        self.walls.set(True)
        self.solo.set(False)
        self.render()

    def advanced_changed(self):
        if db := self.tool_window("database"):
            db.select_row()

    def game_menus(self, bar, add):
        menu = tk.Menu(bar, tearoff=False)
        add(menu, "New module…", self.new_module)
        add(menu, "Create from current module…", lambda: self.new_module(derived=True))
        add(menu, "Open from modules folder…", self.open_library)
        add(menu, "Prism Hall setup…", self.courtyard)
        gba = tk.Menu(menu, tearoff=False)
        add(gba, "Open cartridge copy editor…", self.open_cartridge)
        add(gba, "Check selected map…", self.check_gba_map)
        menu.add_cascade(label="FFKeymaker (GBA)", menu=gba)
        menu.add_separator()
        imports = tk.Menu(menu, tearoff=False)
        pixel = tk.Menu(imports, tearoff=False)
        famicom = tk.Menu(imports, tearoff=False)
        imports.add_cascade(label="Pixel Remaster", menu=pixel)
        imports.add_cascade(label="Famicom", menu=famicom)
        for edition, label in EDITIONS.items():
            if edition.endswith(("-pixel", "-famicom")):
                add(pixel if edition.endswith("-pixel") else famicom, label + "…",
                    partial(self.prepare_module, edition))
                continue
            if edition == "ffd":
                dimensions = tk.Menu(imports, tearoff=False)
                for selection, text in (("start", "Starting map"), ("all", "All supported maps")):
                    add(dimensions, text + "…", partial(self.prepare_module, "ffd", maps=selection))
                imports.add_cascade(label=label, menu=dimensions)
                continue
            add(imports, label + "…", lambda e=edition: self.prepare_module(e))
            if edition == "ff5-advance":
                add(imports, label + " with Android walls…", lambda: self.prepare_module("ff5-advance", with_walls=True))
        menu.add_cascade(label="Prepare with FFOracle", menu=imports)
        add(menu, "Import FFOracle layout…", self.import_layout)
        add(menu, "Add blank map…", self.add_room)
        add(menu, "Connect maps", self.exit_tool)
        add(menu, "Begin on this map", self.begin)
        add(menu, "Database…", self.open_database)
        add(menu, "Rules and sources…", self.rules)
        menu.add_separator()
        add(menu, "Build local module…", self.build)
        add(menu, "Choose FFSeraph player…", self.choose_player)
        add(menu, "Check with FFSeraph", lambda: self.test_play(check_only=True))
        add(menu, "Walk selected map", self.test_play, "test_play")
        return [("Module", menu)]

    def shortcut_commands(self):
        return {**super().shortcut_commands(), "test_play": self.test_play,
                **{f"zoom_{f}": lambda n=f: self.set_zoom(n) for f in (1, 2, 3)}}

    def set_zoom(self, n):
        self.zoom.set(n)
        self.render()

    def load_path(self, kind, path):
        before = self.project.edit_snapshot() if self.project else None

        def finish(project):
            # The editor stays usable during the read. Guard any newer work too.
            if self.project and before != self.project.edits and not self.can_discard():
                self.status.set("Kept the current project")
                return
            self.set_project(project, path if kind == "project" else None)

        read = self.game.load_project if kind == "project" else self.game.open_source
        self.start_job(f"Checking {path.name}…", finish, read, path)

    def prepare_project(self, project):
        name = project.edits["begin"] or next(iter(project.maps), None)
        if name is None:
            return None, None
        data = project.map(name)
        return name, (data, project.sheets(name, data))

    def courtyard(self):
        from .courtyard_window import show
        show(self, checkout_root().parent / "FFSeraph-modules-test")

    def open_cartridge(self):
        from .cartridge import Cartridge
        from .cartridge_window import CartridgeWindow
        if not self.can_close():
            return
        nearby = checkout_root().parent / "FFKeymaker" / "local"
        selected = filedialog.askopenfilename(parent=self, title="Open an FFKeymaker form 8 cartridge",
            initialdir=str(nearby) if nearby.is_dir() else None, filetypes=[("GBA cartridge", "*.gba")])
        if selected:
            path = Path(selected)

            def show(cart):
                self.status.set(f"Opened {path.name} · separate cartridge editor")
                CartridgeWindow(self, path, cart)

            self.start_job("Reading cartridge…", show, Cartridge.open, path)

    def check_gba_map(self):
        from .cartridge_map import assess
        if not self.project or not self.current:
            self.status.set("Open a source module and select a map first.")
            return
        self.start_job("Checking map for FFKeymaker…", self.show_gba_result,
                       assess, self.build_snapshot(), self.current)

    def show_gba_result(self, result):
        self.status.set("FFKeymaker map check complete.")
        messagebox.showinfo("GBA map compatibility", result, parent=self)

    def open_library(self):
        if not self.can_close():
            return
        nearby = checkout_root().parent / "FFSeraph-modules-test" / "modules"
        selected = filedialog.askdirectory(parent=self, title="Choose a folder containing modules",
                                           initialdir=str(nearby) if nearby.is_dir() else None)
        if not selected:
            return
        folder = Path(selected)
        if (folder / "module.json").is_file():
            path = folder
        else:
            choices = {}
            try:
                entries = sorted(folder.iterdir())
            except OSError as exc:
                self.error(exc)
                return
            for entry in entries:
                manifest = entry / "module.json"
                if not manifest.is_file():
                    continue
                try:
                    regular(entry, directory=True)
                    regular(manifest)
                    label = read_json(manifest)["title"]
                except (ValueError, KeyError, TypeError, OSError):
                    label = "Check this module"
                choices[f"{label}  [{entry.name}]"] = entry
            if not choices:
                self.status.set("Choose a folder containing module folders.")
                return
            chosen = choose_label(self, "Open a module", choices)
            if chosen is None:
                return
            path = choices[chosen]
        if self.can_discard():
            self.load_path("source", path)

    def new_module(self, derived=False):
        if not self.can_close():
            return
        if derived and not self.project:
            self.status.set("Open a module first or choose New module.")
            return
        result = NewModule(self, self.build_snapshot() if derived else None).result
        if not result:
            return
        identity, name, options = result
        parent = filedialog.askdirectory(parent=self, title=f"Create a new {identity} folder here")
        if parent:
            self.start_job(f"Creating {identity}…", self.prepared, partial(create, **options), parent, identity, name)

    def prepare_module(self, edition, *, with_walls=False, maps="start"):
        if not self.can_close():
            return
        dump = None
        if edition == "ffd":
            source = filedialog.askdirectory(parent=self, title="Select extracted Dimensions files for a separate module")
        elif edition == "ff5-android":
            source = filedialog.askdirectory(parent=self, title="Select the extracted FFV folder with boot_data_ad.dat")
        elif edition.endswith("-pixel"):
            source = filedialog.askdirectory(parent=self, title=f"Select the {EDITIONS[edition]} folder")
        elif edition.endswith("-famicom"):
            source = filedialog.askopenfilename(parent=self, title=f"Select {EDITIONS[edition]} (Japan)",
                                                filetypes=[("Famicom", "*.nes")])
        elif edition in ("ff7", "ff8", "ff9"):
            disc = "disc 1" if edition == "ff8" else "disc"
            source = filedialog.askopenfilename(parent=self, title=f"Select the US {disc} for {EDITIONS[edition]}")
            if source:
                archive = messagebox.askyesnocancel("Record Keeper", "Use a ZIP archive? Choose No for a folder.",
                                                     parent=self)
                if archive is None:
                    return
                if archive:
                    dump = filedialog.askopenfilename(parent=self, title="Select the Record Keeper archive",
                                                      filetypes=[("ZIP archive", "*.zip")])
                else:
                    dump = filedialog.askdirectory(parent=self, title="Select the Record Keeper data folder")
                if not dump:
                    return
        else:
            source = filedialog.askopenfilename(parent=self, title=f"Select {EDITIONS[edition]} (USA)",
                                                filetypes=[("Game Boy Advance", "*.gba")])
        if not source:
            return
        if edition == "ff2-famicom":
            dump = filedialog.askopenfilename(parent=self, title="Select Dawn of Souls or the US prototype for names",
                                              filetypes=[("Game Boy Advance or Famicom", "*.gba *.nes")])
            if not dump:
                return
        if edition == "ff4-psp":
            dump = filedialog.askopenfilename(parent=self, title="Select the PSP disc or PAC0.BIN",
                                              filetypes=[("PSP", "*.chd PAC0.BIN")])
            if not dump:
                return
            if Path(dump).name.lower() == "pac0.bin":
                dump = str(Path(dump).parent)
        walls = None
        if with_walls:
            walls = filedialog.askdirectory(parent=self, title="Select extracted Final Fantasy V Android files for walls")
            if not walls:
                return
        parent = filedialog.askdirectory(parent=self, title=f"Create a new {edition} folder outside the game and repositories")
        if parent:
            self.start_job(f"Preparing {EDITIONS[edition]} with FFOracle…", self.prepared,
                           partial(prepare, maps=maps), edition, source, parent, dump, walls)

    def prepared(self, project):
        self.status.set(f"Prepared {project.source.name}")
        self.output.add("info", str(project.source))
        if self.can_discard():
            self.set_project(project)

    def close_panels(self):
        for key in ("database", "rules"):
            if window := self.tool_window(key):
                window.destroy()

    def show_project(self, prepared):
        self.heading.config(text=self.project.manifest["title"])
        self.query.set("")
        self.solo.set(False)
        self.show_map(*prepared)
        self.compatibility_status.set(f"{len(self.project.tables)} tables")
        note = "Local copy only" if self.project.manifest["local"] else "Original module"
        if self.project.empty_inventory:
            note = "No inventory in this export. The build uses an empty bag."
        if not self.current:
            note = "Use Module → Create from current module to add a map and figure."
        self.status.set(f"Opened {self.project.manifest['id']}  ·  {note}")

    def apply_edit(self, kind, key, change):
        old = self.project.edit_snapshot()
        result = change()
        if self.project.edits != old:
            self.remember((kind, key, (), old, self.project.edit_snapshot()))
            self.status.set(f"Changed {key}")
        return result

    def restore(self, kind, key, location, old, new, reverse):
        previous = self.project.edits
        self.project.edits = copy.deepcopy(old if reverse else new)
        try:
            if kind in ("map", "layout", "room"):
                name = key if key in self.project.maps else self.project.edits["begin"] or next(iter(self.project.maps), None)
                if name == self.current and name is not None:
                    self.data = self.project.map(name)
                    self.facing.set(self.data["start"]["facing"])
                    self.render()
                else:
                    self.show_map(name)
            elif kind in ("exit", "person", "chest", "battle"):
                self.render()
        except FAILURES:
            self.project.edits = previous
            raise

    def restored(self, kind, key):
        self.fill_maps()
        if kind == "field" and key in ("maps", "exits", "people", "chests", "fights", "battles"):
            self.render()
        if db := self.tool_window("database"):
            db.refresh()

    def add_room(self):
        if not self.current:
            self.status.set("Choose a map with the tileset you want to use.")
            return
        name = RoomDialog(self, "Add blank map").result
        if name:
            self.query.set("")
            self.fill_maps()
            self.show_map(name)

    def exit_tool(self):
        if not self.project or len(self.project.maps) < 2:
            self.status.set("Add a second map first with Module → Add blank map.")
            return
        self.tool.set("Exit")
        self.tool_changed()

    def edit_exit(self, x, y):
        if len(self.project.maps) < 2:
            self.exit_tool()
            return
        if ExitDialog(self, (self.current, x, y)).result:
            self.render()

    def edit_object(self, x, y):
        if self.tool.get() == "Battle":
            if not self.project.tables.get("battles", {}).get("rows"):
                self.status.set("Choose a module with a Battles table to place an encounter.")
                return
            if BattleDialog(self, (self.current, x, y)).result:
                self.render()
            return
        if ObjectDialog(self, (self.current, x, y), self.tool.get().lower()).result:
            self.render()

    def import_layout(self):
        if not self.project:
            self.status.set("Open a module before importing a layout.")
            return
        path = filedialog.askopenfilename(parent=self, title="FFOracle Record Keeper layout in maps/",
                                          filetypes=[("Layout", "*.json")])
        if not path:
            return
        name = simpledialog.askstring("Import layout", "Map name for this module (lowercase, digits, - or _)",
                                      initialvalue=Path(path).stem, parent=self)
        if name:
            try:
                match = self.apply_edit("layout", name, lambda: self.project.import_layout(name, path))
                self.query.set("")
                self.walls.set(True)
                self.show_map(name)
                if match:
                    self.status.set(f"Copied walls and start from the matching source map {match}.")
                elif all("#" not in row for row in self.data["walls"]):
                    self.status.set("All squares are free. Use Wall to mark obstacles before walking.")
                else:
                    self.status.set("Draft walls from empty ground. Check the walls and start before walking.")
            except FAILURES as exc:
                self.error(exc)

    def begin(self):
        if self.current:
            try:
                self.apply_edit("begin", self.current, lambda: self.project.begin_on(self.current))
                self.fill_maps()
                self.status.set(f"The game begins on {self.current}")
            except FAILURES as exc:
                self.error(exc)

    def open_database(self):
        if not self.project or not self.project.tables:
            self.status.set("Open a module with tables first.")
        elif not self.raise_tool_window("database"):
            self.keep_tool_window("database", Database(self))

    def open_record(self, table, index):
        self.open_database()
        db = self.tool_window("database")
        db.table.current(db.names.index(table))
        db.name = table
        db.index = index
        db.query.set("")

    def rules(self):
        if not self.project or self.raise_tool_window("rules"):
            return
        manifest = self.project.manifest
        book = checker().providers()
        window = self.keep_tool_window("rules", tk.Toplevel(self))
        window.title("Rules and sources")
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{manifest['title']}  ·  {manifest['version']}  ·  {manifest['ruleset']['name']}").pack(anchor="w")
        for source in manifest["sources"]:
            ttk.Label(frame, text=f"{source['game']}  ·  {source['edition']}").pack(anchor="w")
        if self.project.empty_inventory:
            ttk.Label(frame, text="Inventory unavailable in this export. Builds include empty inventory tables.").pack(anchor="w")
        source = "FFSentinel" if Path(checker().__file__).resolve().parents[1].name == "FFSentinel" else "FFOracle"
        ttk.Label(frame, text=f"Rule status from {source}. The installed player may differ.").pack(anchor="w", pady=8)
        text = tk.Text(frame, width=82, height=22, wrap="word", padx=8, pady=8)
        scroll = ttk.Scrollbar(frame, command=text.yview)
        text.config(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        lines = []
        for slot, about in book["slots"].items():
            chosen = manifest["ruleset"].get(slot)
            if chosen is None:
                continue
            if slot == "party":
                lines.append(f"Party    {chosen['active']} active, {chosen['reserve']} in reserve")
                continue
            for name in chosen if isinstance(chosen, list) else [chosen]:
                info = about["providers"][name]
                line = f"{title(slot)}    {name}    ·    {info['state']}"
                if self.advanced.get():
                    line += "\n" + info["about"]
                lines.append(line)
        self.set_text(text, "\n\n".join(lines))

    def choose_player(self):
        folder = checkout_root().parent / "FFSeraph-modules-test"
        suggested = folder / "FFSeraphGame-modules-test.exe"
        path = filedialog.askopenfilename(parent=self, title="Select FFSeraph built with module support",
                                          initialdir=str(folder) if folder.is_dir() else None,
                                          initialfile=suggested.name if os.name == "nt" and suggested.is_file() else None,
                                          filetypes=[("FFSeraph player", "*.exe" if os.name == "nt" else "*")])
        if path:
            self.player = path
            self.status.set(f"Module player: {Path(path).name}")
        return bool(path)

    def test_play(self, check_only=False):
        if not self.project or (not check_only and not self.current):
            self.status.set("Select a map to walk or add one with Create from current module.")
            return
        if not (self.player and Path(self.player).is_file()) and not self.choose_player():
            return
        message = "Checking a temporary copy…" if check_only else "Preparing a test copy. Close FFSeraph to finish."
        self.start_job(message, self.played, play, self.build_snapshot(), self.player,
                       None if check_only else self.current)

    def played(self, result):
        for line in result.splitlines():
            self.output.add("info", line)
        self.show_output.set(True)
        self.toggle_output()
        self.status.set("FFSeraph accepted the files. See Output for planned features.")

    def build(self):
        if not self.project:
            return
        parent = filedialog.askdirectory(parent=self, title=f"Create a new {self.project.manifest['id']} folder here")
        if parent:
            target = Path(parent) / self.project.manifest["id"]

            def built(_result):
                self.status.set(f"Built local module {target.name} · files checked")
                self.output.add("info", str(target))

            self.start_job("Building a local module…", built, self.build_snapshot().build, target)

    def build_snapshot(self):
        project = copy.copy(self.project)
        project.edits = project.edit_snapshot()
        return project

    def start_job(self, message, finish, operation, *args):
        if not self.can_close():
            return
        # The worker never touches Tcl. Later edits belong to the next build.
        self.status.set(message)
        # A closed Tk dialog can retain its variables in a cycle. Finalize it
        # here before allocation in the worker can trigger collection there.
        gc.collect()
        pool = ThreadPoolExecutor(max_workers=1)
        self.job = pool.submit(operation, *args)
        pool.shutdown(wait=False)

        def poll():
            if not self.job.done():
                self.after(150, poll)
                return
            job, self.job = self.job, None
            try:
                finish(job.result())
            except Exception as exc:
                self.status.set("The module operation failed.")
                self.error(exc)
        self.after(150, poll)

    def can_close(self):
        if self.job is not None:
            self.status.set("Wait for the build to finish or close the FFSeraph test window.")
            return False
        return True

    def can_discard(self):
        return self.can_close() and super().can_discard()

    def stop_panels(self):
        if hasattr(self, "surface"):
            self.surface.clear()
