"""What the shop, encounter and battle windows share: number fields, lists, undo, and one way to edit.

These windows hold no drafts. Every change goes through ``app.author`` at once, is checked by the project
and is one step of the editor's undo; the windows then show the project again (:meth:`Authoring.refresh`)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

FAILURES = (OSError, ValueError, KeyError, IndexError)
TYPING = ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "Text")


class NumberField:
    """A labelled spin box that calls ``changed(value)`` when a new whole number is entered."""

    def __init__(self, parent, label, low, high, changed, width=6):
        self.changed, self.low, self.high = changed, low, high
        self.value = None
        self.label = ttk.Label(parent, text=label)
        self.variable = tk.StringVar(parent)
        self.box = ttk.Spinbox(parent, textvariable=self.variable, from_=low, to=high, width=width,
                               command=self.commit)
        self.box.bind("<Return>", lambda _event: self.commit())
        self.box.bind("<FocusOut>", lambda _event: self.commit())

    def pack(self, **options):
        self.label.pack(side="left", **options)
        self.box.pack(side="left", padx=(4, 10))
        return self

    def show(self, value, enabled=True):
        self.value = value
        self.variable.set("" if value is None else str(value))
        self.box.configure(state="normal" if enabled and value is not None else "disabled")

    def commit(self):
        text = self.variable.get().strip()
        if self.value is None or text == str(self.value):
            return
        try:
            value = int(text)
            if not self.low <= value <= self.high:
                raise ValueError
        except ValueError:
            self.variable.set(str(self.value))
            self.box.bell()
            return
        old, self.value = self.value, value
        if self.changed(value) is False:
            self.show(old)


class RowList(ttk.Frame):
    """A Treeview whose rows have keys; ``fill`` keeps the selection and the place."""

    def __init__(self, parent, columns, on_select=None, on_open=None, height=10, selectmode="browse"):
        """``columns`` = ((title, width), ...); the last one takes the spare room."""
        super().__init__(parent)
        names = [f"c{i}" for i in range(1, len(columns))]
        self.tree = ttk.Treeview(self, columns=names, show="tree headings", height=height, selectmode=selectmode)
        for name, (title, width) in zip(["#0", *names], columns):
            self.tree.heading(name, text=title, anchor="w")
            self.tree.column(name, width=width, minwidth=40, stretch=(title, width) == columns[-1])
        bar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.keys, self.images = {}, []
        # Rows selected before the window has its size are scrolled to as if the list were tiny.
        self.tree.bind("<Map>", lambda _event: self.after_idle(self.see_selected))
        if on_select is not None:
            self.tree.bind("<<TreeviewSelect>>", lambda _event: on_select())
        if on_open is not None:
            self.tree.bind("<Double-Button-1>",
                           lambda event: on_open() if self.tree.identify_row(event.y) in self.keys else None)
            self.tree.bind("<Return>", lambda _event: on_open())

    def fill(self, rows, select=None):
        """``rows`` = [(key, (text, value, ...), photo or None)]; ``select`` = keys instead of the kept ones."""
        wanted, top = self.selected_all() if select is None else tuple(select), self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        self.keys, self.images = {}, []
        for key, (text, *values), photo in rows:
            options = {"image": photo} if photo is not None else {}
            self.keys[self.tree.insert("", "end", text=text, values=values, **options)] = key
            self.images.append(photo)
        self.tree.yview_moveto(top)
        self.select(wanted)

    def selected_all(self) -> tuple:
        return tuple(self.keys[item] for item in self.tree.selection() if item in self.keys)

    def selected(self):
        found = self.selected_all()
        return found[0] if found else None

    def see_selected(self):
        if self.tree.winfo_exists() and (items := self.tree.selection()):
            self.tree.see(items[0])

    def select(self, keys):
        items = [item for item, key in self.keys.items() if key in keys]
        self.tree.selection_set(items)
        if items:
            self.tree.focus(items[0])
            self.tree.see(items[0])


class Authoring(tk.Toplevel):
    """A tool window of the open project; ``KEY`` is its name for ``app.tool_window``."""

    KEY = TITLE = ""
    SIZE, LEAST = "1160x740", (860, 520)

    def __init__(self, app):
        super().__init__(app)
        self.app, self.project = app, app.project
        self.title(self.TITLE)
        self.geometry(self.SIZE)
        self.minsize(*self.LEAST)
        self.outer = ttk.Frame(self, padding=8)
        self.outer.pack(fill="both", expand=True)
        foot = ttk.Frame(self.outer)
        foot.pack(side="bottom", fill="x", pady=(6, 0))
        for text, command in (("Close", self.destroy), ("Redo", app.redo), ("Undo", app.undo)):
            ttk.Button(foot, text=text, command=command).pack(side="right", padx=(6, 0))
        self.note = tk.StringVar(self)
        ttk.Label(foot, textvariable=self.note, wraplength=820, justify="left").pack(side="left", fill="x")
        self.bind("<Escape>", lambda _event: self.destroy())
        for sequence, command in (("<Control-z>", app.undo), ("<Control-y>", app.redo)):
            self.bind(sequence, lambda _event, run=command: None if self.typing() else run())

    def names_changed(self):
        """Records came, went or have other names."""
        self.refresh()

    def typing(self) -> bool:
        focused = self.focus_get()
        return focused is not None and focused.winfo_class() in TYPING

    @property
    def writable(self) -> bool:
        return self.project.android.writable and self.OPERATION in self.project.android.operations

    OPERATION = ""

    def author(self, change, *args) -> bool:
        """``app.author(change, ...)``; a refusal is shown and leaves everything as it was."""
        try:
            if self.app.project is not self.project:
                raise ValueError("The project changed; open this window again")
            self.app.author(change, *args)
            return True
        except FAILURES as exc:
            messagebox.showerror(self.TITLE, str(exc), parent=self)
            return False

    def refresh(self):
        """Show the project again after any change, also one from another window or from undo."""

    def show_target(self):
        """Why the project is for FFSeraph, if it is."""
        if not self.writable:
            self.note.set("These files can only be looked at: " + self.project.android.reason)
            return
        changes = self.project.structural_changes()
        if not changes:
            self.note.set("")
            return
        more = f" and {len(changes) - 1} more" if len(changes) > 1 else ""
        self.note.set(f"This project is for FFSeraph: {changes[0][:1].lower()}{changes[0][1:]}{more}. "
                      "Test play and Build folder write it; a main.obb for the original game cannot have it.")
