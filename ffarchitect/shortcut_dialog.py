"""View > Keyboard shortcuts: rebind actions by pressing the new key."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .shortcuts import ACTIONS, display, merged, sequence_from_event, validate_overrides


class ShortcutDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Keyboard shortcuts")
        self.transient(app)
        self.geometry("460x420")
        self.capturing = None
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Select an action and press Change, then press the new key combination. "
                  "Function keys may be used alone; other keys need Ctrl, Alt or Shift.",
                  wraplength=430).pack(anchor="w")
        self.tree = ttk.Treeview(frame, columns=("action", "keys"), show="headings", height=12,
                                 selectmode="browse")
        self.tree.heading("action", text="Action")
        self.tree.heading("keys", text="Shortcut")
        self.tree.column("action", width=260)
        self.tree.column("keys", width=140)
        self.tree.pack(fill="both", expand=True, pady=6)
        self.tree.bind("<Double-Button-1>", lambda _e: self.start_capture())
        self.note = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.note, wraplength=430).pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Change...", command=self.start_capture).pack(side="left")
        ttk.Button(buttons, text="Default", command=self.reset_selected).pack(side="left", padx=4)
        ttk.Button(buttons, text="Reset all", command=self.reset_all).pack(side="left")
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        self.bind("<KeyPress>", self.key_pressed)
        self.fill()

    def fill(self):
        keymap = merged(self.app.shortcut_overrides)
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for action, (label, default, _kind) in ACTIONS.items():
            mark = "" if keymap[action] == default else "  (custom)"
            self.tree.insert("", "end", iid=action, values=(label, display(keymap[action]) + mark))
        if selected:
            self.tree.selection_set(selected)

    def selected(self):
        selection = self.tree.selection()
        return selection[0] if selection else None

    def start_capture(self):
        action = self.selected()
        if action is None:
            self.note.set("Select an action first.")
            return
        self.capturing = action
        self.note.set(f"Press the new shortcut for “{ACTIONS[action][0]}” (Escape cancels).")
        self.focus_force()

    def key_pressed(self, event):
        if self.capturing is None:
            return None
        if event.keysym == "Escape":
            self.capturing = None
            self.note.set("Cancelled.")
            return "break"
        sequence = sequence_from_event(event)
        if sequence is None:
            if event.keysym.endswith(("_L", "_R")):
                return "break"                       # a modifier alone: keep waiting
            self.note.set("Not allowed: use a function key, or Ctrl/Alt/Shift with a letter, digit "
                          "or function key.")
            return "break"
        self.assign(self.capturing, sequence)
        return "break"

    def assign(self, action, sequence):
        overrides = dict(self.app.shortcut_overrides)
        if sequence == ACTIONS[action][1]:
            overrides.pop(action, None)
        else:
            overrides[action] = sequence
        try:
            validate_overrides(overrides)
        except ValueError as exc:
            self.note.set(str(exc).replace(sequence, display(sequence)))
            return False
        self.capturing = None
        self.apply(overrides)
        self.note.set(f"{ACTIONS[action][0]}: {display(sequence)}")
        return True

    def reset_selected(self):
        action = self.selected()
        if action is not None:
            self.assign(action, ACTIONS[action][1])

    def reset_all(self):
        self.apply({})
        self.note.set("All shortcuts restored to their defaults.")

    def apply(self, overrides):
        self.app.shortcut_overrides = overrides
        self.app.bind_shortcuts()
        self.app.save_workspace_quietly()
        self.fill()
