"""Search everything: one box over maps, events, dialogue, the database, battles, sounds and notes."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .annotations import entry
from .naming import SINGULAR, SOUND_BANKS, Namer, annotation_key
from .usages import KINDS

ORDER = ("map", "event", "characters", "jobs", "items", "magic", "abilities", "commands", "monsters", "formation",
         "message", "switch", "variable", "common", "song", "jingle", "sound")
PER_KIND = 100


class Catalogue:
    """Everything with a name or a text, read kind by kind so that a window can stay responsive."""

    def __init__(self, app):
        self.app, self.project, self.namer = app, app.project, Namer(app)
        self.entries = {}              # kind -> [(folded text, label, target)]
        self.issues = []

    def steps(self):
        """Yields the title of each kind before it is read."""
        for kind in ORDER:
            yield KINDS[kind]
            self.entries[kind] = [(f"{label} {note}".casefold(), label, target)
                                  for target, label, note in self.read(kind)]

    def note(self, target) -> str:
        key = annotation_key(target)
        return entry(self.project, key)["description"] if key else ""

    def read(self, kind):
        namer = self.namer
        if kind == "message":
            from .search_catalogues import dialogue_catalogue
            choices, _readable, self.issues = dialogue_catalogue(self.project)
            for label, (bank, ident) in choices.items():
                where, _space, text = label.partition("] ")
                yield ("message", bank, ident), f"{text} [{where[1:]}]", ""
        elif kind == "event":
            # Events have no names in the game; the project's own names and notes are found.
            for key, value in self.project.annotations.items():
                if key.startswith("event:"):
                    group, pack, map_id, index = key.split(":")[1:]
                    map_key = f"{group}:{pack}:{map_id}"
                    title = value["name"] or f"Event entry {index}"
                    yield ("entry", map_key, int(index)), f"{title} on {namer.name(('map', map_key))}", value["description"]
        elif kind == "common":
            for number in range(256, 512):
                if namer.name(("common", number)):
                    yield ("common", number), namer.label(("common", number)), ""
        elif kind in ("switch", "variable"):
            for target in namer.every(kind):
                if namer.name(target) or self.note(target):
                    yield target, namer.label(target), self.note(target)
        else:
            for target in namer.every(kind):
                yield target, namer.label(target), self.note(target)

    def find(self, query, limit=PER_KIND):
        """{kind: (number found, first ``limit`` [(label, target)])}; every word must match."""
        words = query.casefold().split()
        if not words:
            return {}
        result = {}
        for kind, entries in self.entries.items():
            found = [(label, target) for text, label, target in entries if all(word in text for word in words)]
            if found:
                result[kind] = len(found), found[:limit]
        return result


class SearchWindow(tk.Toplevel):
    """``app.tool_window('search')`` keeps one."""

    def __init__(self, app):
        super().__init__(app)
        self.app, self.project = app, app.project
        self.title("Search everything")
        self.geometry("760x620")
        self.minsize(480, 340)
        self.catalogue = Catalogue(app)
        self.after_id = None
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        self.query = tk.StringVar(self)
        self.entry = ttk.Entry(outer, textvariable=self.query)
        self.entry.pack(fill="x")
        self.query.trace_add("write", lambda *_: self.fill())
        self.note = tk.StringVar(self)
        ttk.Label(outer, textvariable=self.note, wraplength=730).pack(side="bottom", anchor="w", pady=(6, 0))
        buttons = ttk.Frame(outer)
        buttons.pack(side="bottom", fill="x", pady=(6, 0))
        self.open_button = ttk.Button(buttons, text="Open", command=self.open_selected, state="disabled")
        self.open_button.pack(side="left")
        self.uses_button = ttk.Button(buttons, text="Where used...", command=self.usages, state="disabled")
        self.uses_button.pack(side="left", padx=4)
        ttk.Button(buttons, text="Read again", command=self.read).pack(side="right")
        frame = ttk.Frame(outer)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.show_buttons())
        self.tree.bind("<Double-Button-1>", lambda _event: self.open_selected())
        self.tree.bind("<Return>", lambda _event: self.open_selected())
        self.entry.bind("<Return>", lambda _event: self.open_selected())
        self.entry.bind("<Down>", lambda _event: self.focus_results())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.rows = {}
        self.read()
        self.entry.focus_set()

    def read(self):
        """(Re)read the names; one kind per turn of the event loop."""
        if self.after_id is None:
            self.catalogue = Catalogue(self.app)
            self.steps = self.catalogue.steps()
            self.after_id = self.after(1, self.read_next)

    def read_next(self):
        self.after_id = None
        if self.app.project is not self.project:
            self.destroy()
            return
        title = next(self.steps, None)
        if title is not None:
            self.note.set(f"Reading {title.lower()}...")
            self.after_id = self.after(1, self.read_next)
            return
        issues = self.catalogue.issues
        self.ready = ("Type any part of a name, a line of dialogue or a number. Every word must match."
                      + (f" {len(issues)} dialogue bank(s) could not be read completely." if issues else ""))
        self.note.set(self.ready)
        self.fill()

    def destroy(self):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None
        super().destroy()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        first = None
        for kind, (count, found) in self.catalogue.find(self.query.get()).items():
            more = f", first {len(found)} shown" if count > len(found) else ""
            parent = self.tree.insert("", "end", text=f"{KINDS[kind]} ({count}{more})", open=True)
            for label, target in found:
                item = self.tree.insert(parent, "end", text=" ".join(label.split()))
                self.rows[item] = target
                first = first or item
        if first is not None:
            self.tree.selection_set(first)
        if self.after_id is None:
            self.note.set("Nothing found." if self.query.get().strip() and first is None else self.ready)
        self.show_buttons()

    def focus_results(self):
        selection = self.tree.selection()
        if selection:
            self.tree.focus_set()
            self.tree.focus(selection[0])
        return "break"

    def selected(self):
        selection = self.tree.selection()
        return self.rows.get(selection[0]) if selection else None

    def show_buttons(self):
        target = self.selected()
        self.open_button.configure(state="normal" if target else "disabled",
                                   text="Listen..." if target and target[0] in SOUND_BANKS else "Open")
        self.uses_button.configure(state="normal" if target and target[0] in SINGULAR else "disabled")

    def act(self, action):
        target = self.selected()
        if target is None:
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("The project changed; open the search again")
            action(target)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def open_selected(self):
        self.act(self.app.open_target)

    def usages(self):
        self.act(self.app.open_usages)
