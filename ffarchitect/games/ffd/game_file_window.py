"""The "Make a game file" window: what the maker says about the game, and where it goes."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, ttk

from . import game_file as G
from .map_dialogs import Dialog

ABOUT = ("A game file holds your changes, and your own pictures and sounds if you like, but nothing of Final Fantasy Dimensions "
         "itself. Others add it in FFSeraph's launcher and play it with their own files of the game.")


class GameFileWindow(Dialog):
    """``result`` = (game_file.Details, "file" or "add")."""

    TITLE, OK = "Make a game file", "Make game file..."

    def __init__(self, parent, app, details: G.Details | None):
        super().__init__(parent, app)
        self.minsize(560, 0)
        self.known, self.picture = details, details.picture if details else b""
        self.where = "file"
        ttk.Label(self.outer, text=ABOUT, wraplength=600, justify="left").pack(anchor="w", pady=(0, 8))
        details = details or G.Details("", "")
        self.fields = {}
        for key, label, width in (("title", "Name", 46), ("author", "Made by", 46), ("version", "Version", 12)):
            self.fields[key] = tk.StringVar(self, value=getattr(details, key))
            entry = ttk.Entry(self.row(self.outer, label), textvariable=self.fields[key], width=width)
            entry.pack(side="left")
            if key == "title":
                entry.focus_set()
        row = self.row(self.outer, "Description")
        self.description = tk.Text(row, wrap="word", width=56, height=5, undo=True)
        self.description.pack(side="left", fill="x", expand=True)
        self.description.insert("1.0", details.description)
        row = self.row(self.outer, "Title picture")
        self.picture_note = tk.StringVar(self)
        ttk.Button(row, text="Choose...", command=self.choose_picture).pack(side="left")
        self.no_picture = ttk.Button(row, text="Remove", command=lambda: self.set_picture(b""))
        self.no_picture.pack(side="left", padx=4)
        ttk.Label(row, textvariable=self.picture_note).pack(side="left", padx=4)
        self.set_picture(self.picture)
        self.own = tk.BooleanVar(self, value=details.own)
        files = self.project.own_files()
        if files:
            size = sum(path.stat().st_size for path in files.values())
            box = self.group("Your own pictures and sounds")
            ttk.Checkbutton(box, text=f"Put them into the file ({len(files)} file{'s' if len(files) != 1 else ''}, "
                            f"{max(1, round(size / 1024)):,} KB)", variable=self.own).pack(anchor="w")
            ttk.Label(box, wraplength=560, justify="left", text=(
                "A picture that you drew over one of the game's goes in as your changes only. Everything else goes in whole, so put "
                "in only what you made or may pass on. Without the mark, players see and hear the game's own.")
                      ).pack(anchor="w", padx=(20, 0))
        self.old_saves, self.separate = tk.BooleanVar(self, value=False), tk.BooleanVar(self, value=False)
        if self.known:
            box = self.group("Players who have an earlier version")
            ttk.Checkbutton(box, text="Their saves do not work any more", variable=self.old_saves).pack(anchor="w")
            ttk.Label(box, wraplength=560, justify="left", text=(
                "Without this mark, saves go on working after an update. Mark it only when the game "
                "can no longer be finished from an old save.")).pack(anchor="w", padx=(20, 0), pady=(0, 6))
            ttk.Checkbutton(box, text=f"This is another game, not a new version of {details.title}",
                            variable=self.separate).pack(anchor="w")
        self.add_button = ttk.Button(self.ok.master, text="Add to FFSeraph", command=self.accept_and_add)
        self.add_button.pack(side="right")
        self.unbind("<Return>")                    # Return belongs to the description

    def set_picture(self, data):
        self.picture = data
        self.no_picture.configure(state="normal" if data else "disabled")
        if data:
            width, height = G.check_picture(data)
            self.picture_note.set(f"PNG, {width} \u00d7 {height}")
        else:
            self.picture_note.set("None: the title screen shows the name")

    def choose_picture(self):
        path = filedialog.askopenfilename(parent=self, title="Title picture", filetypes=[("PNG pictures", "*.png")])
        if not path:
            return
        try:
            self.set_picture(Path(path).read_bytes())
            self.problem.set("")
        except (OSError, ValueError) as exc:
            self.problem.set(str(exc))

    def accept_and_add(self):
        self.where = "add"
        self.accept()
        if self.winfo_exists():
            self.where = "file"

    def values(self):
        values = {key: variable.get().strip() for key, variable in self.fields.items()}
        values["description"] = self.description.get("1.0", "end-1c").strip()
        known = self.known if not self.separate.get() else None
        details = replace(known or G.Details(G.new_id(values["title"]), ""), picture=self.picture, own=self.own.get(), **values)
        if known and self.old_saves.get():
            details = replace(details, saves=details.saves + 1)
        return details.checked(), self.where
