"""Sound test: every song, jingle and sound of the open source, by name."""
from __future__ import annotations

import subprocess
import tkinter as tk
from tkinter import ttk

from .naming import SOUND_BANKS, Namer, sound_files

TITLES = {"song": "Songs", "jingle": "Jingles", "sound": "Sounds"}


class SoundTest(tk.Toplevel):
    """``app.tool_window('sounds')`` keeps one; the player is the app's."""

    def __init__(self, app, target=None):
        super().__init__(app)
        self.app, self.project, self.player = app, app.project, app.sound_player
        self.title("Sound test")
        self.geometry("620x560")
        self.minsize(420, 320)
        self.namer = Namer(app)
        self.files = {(kind, number): path for kind, bank in SOUND_BANKS.items()
                      for number, path in sound_files(self.project.source, bank).items()}
        self.chiptunes = {(kind, number): path for kind, bank in SOUND_BANKS.items()
                          for number, path in sound_files(self.project.source, bank, "sndc").items()}
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        row = ttk.Frame(outer)
        row.pack(fill="x")
        ttk.Label(row, text="Search").pack(side="left")
        self.query = tk.StringVar(self)
        entry = ttk.Entry(row, textvariable=self.query)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        self.query.trace_add("write", lambda *_: self.fill())
        self.note = tk.StringVar(self, value=f"Plays with {self.player.name}." if self.player.can_stop else
                                 "Opens in your default player. With FFmpeg, mpv or VLC on the PATH, sounds "
                                 "play and stop here.")
        ttk.Label(outer, textvariable=self.note, wraplength=590).pack(side="bottom", anchor="w", pady=(6, 0))
        buttons = ttk.Frame(outer)
        buttons.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Play", command=self.play).pack(side="left")
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.player.stop)
        self.repeat = tk.BooleanVar(self, value=False)
        self.repeat_check = ttk.Checkbutton(buttons, text="Repeat", variable=self.repeat)
        if self.player.can_stop:
            self.stop_button.pack(side="left", padx=4)
            self.repeat_check.pack(side="left", padx=4)
        self.chiptune = tk.BooleanVar(self, value=False)
        if self.chiptunes:
            ttk.Checkbutton(buttons, text="Chiptune version", variable=self.chiptune).pack(side="left", padx=4)
        ttk.Button(buttons, text="Where used...", command=self.usages).pack(side="right")
        frame = ttk.Frame(outer)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.tree = ttk.Treeview(frame, columns=("number",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Name")
        self.tree.heading("number", text="Number")
        self.tree.column("#0", width=440, stretch=True)
        self.tree.column("number", width=70, stretch=False, anchor="e")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self.play)
        self.tree.bind("<Return>", self.play)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.rows = {}
        self.fill()
        if target is not None:
            self.show(target)
        entry.focus_set()

    def fill(self):
        words = self.query.get().casefold().split()
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        for kind, title in TITLES.items():
            found = []
            for target in self.files:
                if target[0] == kind:
                    name = self.namer.name(target) or f"{title[:-1]} {target[1]}"
                    if all(word in f"{name} {target[1]} {title}".casefold() for word in words):
                        found.append((target, name))
            if found:
                parent = self.tree.insert("", "end", text=f"{title} ({len(found)})", open=True)
                for target, name in found:
                    self.rows[self.tree.insert(parent, "end", text=name, values=(target[1],))] = target
        if not self.files:
            self.note.set("The open folder has no sound files (snd0_1.ogg and so on).")

    def show(self, target):
        item = next((item for item, row in self.rows.items() if row == target), None)
        if item is None:
            self.note.set(f"{self.namer.label(target)} has no sound file in the open folder.")
            return False
        self.tree.selection_set(item)
        self.tree.focus(item)
        self.tree.see(item)
        return True

    def selected(self):
        selection = self.tree.selection()
        return self.rows.get(selection[0]) if selection else None

    def play(self, _event=None):
        target = self.selected()
        if target is None:
            return
        try:
            chiptune = self.chiptune.get() and target in self.chiptunes
            path = self.chiptunes[target] if chiptune else self.files[target]
            self.player.play(path, self.repeat.get() and self.player.can_stop)
            self.note.set(f"{'Playing' if self.player.can_stop else 'Opened'} {self.namer.label(target)}"
                          + (" (chiptune)" if chiptune else ""))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.note.set(f"Cannot play {self.namer.label(target)}: {exc}")

    def usages(self):
        target = self.selected()
        if target is not None:
            self.app.open_usages(target)

    def destroy(self):
        self.player.stop()
        super().destroy()
