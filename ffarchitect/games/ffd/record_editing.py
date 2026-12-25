"""New database records, names and descriptions in the FFD window: applying them, undo, and showing the result.

The project keeps them (``records``); the Database window has the buttons and the fields.
"""
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import messagebox, ttk

from ffd.services.assets import AssetSource

from .authoring import FAILURES
from .map_dialogs import Dialog
from .records import BOOT, LEARNABLE, SCRIPT_FILE, TEXT_FILE, WORDS
from .tilesets import FILE as TILESETS

FOR_FFSERAPH = ("This makes files of the game longer or shorter. The project is then for FFSeraph: test play and FFSeraph "
                "builds work, builds for the original game do not. Undo takes it back.")
ABOUT = {
    "items": "It takes one of the places that the game's table of 640 items leaves empty.",
    "magic": f"It takes one of the places that the game's table of 512 spells leaves empty. Only spells below number "
             f"{LEARNABLE} can be learned; those places go first.",
    "monsters": "It fights with the battle script of the monster it is a copy of.",
    "abilities": "The game has room for abilities up to number 127.",
}


class ProjectAssets(AssetSource):
    """The source files, with the project's names, new records, battle scripts, pictures and sounds in place."""

    def __init__(self, project):
        super().__init__(raw_dir=str(project.source))
        self.project = project
        self.own = project.own_files()             # as they are now; make a new ProjectAssets when they change

    def get(self, name):
        project = self.project
        if name in self.own:
            return self.own[name].read_bytes()
        if name.endswith(".dat") and f"{name[:-4]}.png" in self.own:
            return None                            # the original's packing of a picture that is another one now
        try:
            if name == TILESETS and project.tileset_edits:
                return project.effective_tileset_file()
            if name == TEXT_FILE and project.name_edits:
                return project.effective_names_file()
            if name == BOOT and project.database_edits.get(BOOT, {}).get("new"):
                return project.database_base(BOOT)
            if name == SCRIPT_FILE and (project.new_records("monsters") or project.behaviour_edits):
                return project.effective_scripts_file()
        except ValueError:
            pass                                   # a changed source file: show it as it is; edits refuse it
        return super().get(name)


class NewRecordDialog(Dialog):
    """``result`` = (name, description or None)."""

    OK = "Create"

    def __init__(self, parent, app, table, like, ident, texts, described):
        super().__init__(parent, app)
        self.title(f"New {WORDS[table][0]}")
        self.resizable(False, False)
        ttk.Label(self.outer, text=f"A copy of {texts[0] or f'record {like}'} with number {ident}. {ABOUT[table]}",
                  wraplength=460, justify="left").pack(anchor="w", pady=(0, 8))
        self.name = tk.StringVar(self)
        box = ttk.Entry(self.row(self.outer, "Name"), textvariable=self.name, width=44)
        box.pack(side="left")
        self.description = None
        if described:
            row = self.row(self.outer, "Description")
            self.description = tk.Text(row, width=44, height=3, wrap="word")
            self.description.insert("1.0", texts[1])
            self.description.pack(side="left")
            self.description.bind("<Return>", lambda _event: None)
        box.focus_set()

    def accept(self, event=None):
        if event is not None and event.widget is self.description:
            return None                            # Return writes a new line there
        return super().accept(event)

    def values(self):
        if not self.name.get().strip():
            raise ValueError("Give it a name")
        return self.name.get().strip(), None if self.description is None else self.description.get("1.0", "end-1c")


class RecordEditing:
    """Part of the FFD window (``window.App``)."""

    def record_state(self):
        """What an undo step keeps: values, new records and names, behaviours in battle, and the notes about records."""
        return (copy.deepcopy(self.project.database_edits), copy.deepcopy(self.project.name_edits),
                {key: copy.deepcopy(value) for key, value in self.project.annotations.items() if key.startswith("asset:")},
                copy.deepcopy(self.project.behaviour_edits))

    def set_record_state(self, state):
        database, names, notes, behaviours = copy.deepcopy(state)
        self.project.database_edits, self.project.name_edits, self.project.behaviour_edits = database, names, behaviours
        for key in [key for key in self.project.annotations if key.startswith("asset:")]:
            del self.project.annotations[key]
        self.project.annotations.update(notes)

    def change_records(self, change, text, parent=None):
        """``change()`` changes records of the project; its result, or None when nothing changed."""
        before = self.record_state()
        try:
            found = change()
            after = self.record_state()
            if after == before:
                return None
            if (self.project.structural_changes() and not self.for_ffseraph(before)
                    and not messagebox.askokcancel("Database", FOR_FFSERAPH, parent=parent or self)):
                self.set_record_state(before)
                return None
        except FAILURES as exc:
            self.set_record_state(before)
            messagebox.showerror("Database", str(exc), parent=parent or self)
            return None
        self.remember(("records", "database", (), before, after))
        self.records_changed()
        self.status.set(text)
        return found

    def for_ffseraph(self, state) -> bool:
        """Whether the project was one for FFSeraph with this state already."""
        now = self.record_state()
        self.set_record_state(state)
        try:
            return bool(self.project.structural_changes())
        finally:
            self.set_record_state(now)

    def records_changed(self):
        """Names or records are others now: read them again everywhere."""
        from .graphics import Graphics
        self.assets = ProjectAssets(self.project)
        self.read_records()
        self.graphics = Graphics(self.assets)
        self.map_names = self.own_map_names()
        self._namer = None
        if self._usage_scanner is not None:
            self._usage_scanner.formations = self.formation_monsters()
        self.fill_maps()
        if self.database_window is not None and self.database_window.winfo_exists():
            self.database_window.reload()
        for name in ("shops", "encounters", "battles", "behaviours"):
            if (window := self.tool_window(name)) is not None:
                window.names_changed()
        if (window := self.tool_window("event")) is not None and not window.has_draft():
            window.refresh()

    def new_record(self, table, like, parent=None, answer=None):
        """A new record as a copy of ``like``; returns its number."""
        project = self.project
        try:
            texts, ident = project.record_text(table, like), project.next_record(table)
            answer = answer or NewRecordDialog(parent or self, self, table, like, ident, texts, table != "monsters").show()
        except FAILURES as exc:
            messagebox.showerror("Database", str(exc), parent=parent or self)
            return None
        if answer is None:
            return None
        name, description = answer
        return self.change_records(lambda: project.add_record(table, like, name, "" if table == "monsters" else description),
                                   f"New {WORDS[table][0]}: {name}", parent)

    def delete_record(self, table, ident, parent=None) -> bool:
        name = self.project.record_text(table, ident)[0]
        if not messagebox.askokcancel("Database", f"Delete the new {WORDS[table][0]} {name} [{ident}]?", parent=parent or self):
            return False
        return self.change_records(lambda: self.project.delete_record(table, ident) or True,
                                   f"Deleted {WORDS[table][0]} {name}", parent) is not None

    def new_map_name(self, name, parent=None):
        """A name that the game can show for a map; returns its number."""
        return self.change_records(lambda: self.project.add_map_name(name), f"New map name: {name}", parent)
