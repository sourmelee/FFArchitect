"""Choose a command by category or name, as in RPG Maker's command list.

Release builds write in place, so only commands of the block's size can be chosen;
the others can be shown, greyed, with the size they need.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .command_palette import ENTRIES
from .event_commands import CATEGORIES
from .ffseraph_support import stops as seraph_stops


def matching_entries(length: int, query: str = "", every: bool = False):
    """[(category, [entries])] in the editor's category order; every search word must match."""
    words = query.casefold().split()
    result = []
    for group in CATEGORIES:
        found = [entry for entry in ENTRIES if entry.category == group and (every or entry.fits(length))
                 and all(word in f"{entry.title} {group} {entry.hint}".casefold() for word in words)]
        if found:
            result.append((group, found))
    return result


class CommandPicker(tk.Toplevel):
    def __init__(self, parent, length):
        super().__init__(parent)
        self.title("Replace command")
        self.transient(parent)
        self.geometry("620x560")
        self.minsize(460, 360)
        self.length = length
        self.result = None
        self.entries = {}
        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)
        row = ttk.Frame(outer)
        row.pack(fill="x")
        ttk.Label(row, text="Search").pack(side="left")
        self.query = tk.StringVar(self)
        self.entry = ttk.Entry(row, textvariable=self.query)
        self.entry.pack(side="left", fill="x", expand=True, padx=6)
        self.every = tk.BooleanVar(self, value=False)
        ttk.Checkbutton(outer, text="Show commands that do not fit", variable=self.every,
                        command=self.fill).pack(anchor="w", pady=(4, 0))
        buttons = ttk.Frame(outer)
        buttons.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        self.choose_button = ttk.Button(buttons, text="Choose", command=self.accept, state="disabled")
        self.choose_button.pack(side="right", padx=6)
        self.detail = tk.StringVar(self)
        ttk.Label(outer, textvariable=self.detail, wraplength=580, justify="left").pack(
            side="bottom", anchor="w", fill="x", pady=(6, 0))
        frame = ttk.Frame(outer)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.tree = ttk.Treeview(frame, columns=("size",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Command")
        self.tree.heading("size", text="Size")
        self.tree.column("#0", width=440, stretch=True)
        self.tree.column("size", width=110, stretch=False)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("unfit", foreground="#808080")
        self.query.trace_add("write", lambda *_: self.fill())
        self.tree.bind("<<TreeviewSelect>>", self.show_detail)
        self.tree.bind("<Double-Button-1>", self.accept)
        self.bind("<Return>", self.accept)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.entry.bind("<Down>", lambda _event: self.focus_tree())
        self.fill()
        self.entry.focus_set()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        self.entries = {}
        for group, found in matching_entries(self.length, self.query.get(), self.every.get()):
            parent = self.tree.insert("", "end", text=group, open=True)
            for entry in found:
                fits = entry.fits(self.length)
                item = self.tree.insert(parent, "end", text=entry.title, values=(entry.size_text(),),
                                        tags=() if fits else ("unfit",))
                self.entries[item] = entry
        self.show_detail()

    def selected(self):
        selection = self.tree.selection()
        return self.entries.get(selection[0]) if selection else None

    def show_detail(self, _event=None):
        entry = self.selected()
        size = f"{self.length} byte{'s' if self.length != 1 else ''}"
        if entry is None:
            self.detail.set(f"This block has {size}. A build writes in place, so only a command of "
                            "the same size can take it." if self.entries else
                            f"No command matches for a block of {size}.")
        elif not entry.fits(self.length):
            self.detail.set(f"{entry.hint} It needs {entry.size_text()}; this block has {size}.")
        else:
            self.detail.set(entry.hint + (" FFSeraph does not run this command yet."
                                          if seraph_stops(entry.packet[0]) else ""))
        self.choose_button.configure(state="normal" if entry is not None and entry.fits(self.length) else "disabled")

    def focus_tree(self):
        items = list(self.entries)
        if items:
            self.tree.focus_set()
            self.tree.selection_set(items[0])
            self.tree.focus(items[0])
        return "break"

    def accept(self, _event=None):
        entry = self.selected()
        if entry is None or not entry.fits(self.length):
            return
        self.result = entry
        self.destroy()


def choose_command(parent, length):
    """The palette entry chosen for a block of ``length`` bytes, or None."""
    dialog = CommandPicker(parent, length)
    dialog.grab_set()
    parent.wait_window(dialog)
    return dialog.result
