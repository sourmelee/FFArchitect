"""Small modal annotation editor; uses the existing searchable selector."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

from .annotations import entry, validate_annotation
from .catalogs import annotation_choices
from .pickers import choose_label


CATEGORIES = ("Maps", "Current map events", "Switches", "Variables", "Battle formations",
              "Character graphics", "Characters", "Jobs", "Items", "Magic", "Abilities",
              "Commands", "Monsters")


class AnnotationDialog(tk.Toplevel):
    def __init__(self, app, key, title):
        super().__init__(app)
        self.app, self.project, self.key = app, app.project, key
        self.title("Editor name and notes")
        self.transient(app)
        self.geometry("560x360")
        current = entry(self.project, key)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=title, wraplength=520).pack(anchor="w")
        ttk.Label(frame, text="Editor metadata only — no original game names or bytes are changed.",
                  wraplength=520).pack(anchor="w", pady=6)
        ttk.Label(frame, text="Custom name").pack(anchor="w")
        self.name = tk.StringVar(value=current["name"])
        name = ttk.Entry(frame, textvariable=self.name)
        name.pack(fill="x")
        ttk.Label(frame, text="Description / design notes").pack(anchor="w", pady=(8, 0))
        self.description = tk.Text(frame, height=6, wrap="word")
        self.description.insert("1.0", current["description"])
        self.description.pack(fill="both", expand=True)
        self.favorite = tk.BooleanVar(value=current["favorite"])
        ttk.Checkbutton(frame, text="Favorite / bookmark", variable=self.favorite).pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Apply", command=self.apply).pack(side="right", padx=6)
        self.bind("<Escape>", lambda _: self.destroy())
        name.focus_set()

    def apply(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the annotation editor")
            value = validate_annotation(self.key, {"name": self.name.get(),
                        "description": self.description.get("1.0", "end-1c"),
                        "favorite": self.favorite.get()})
            self.app.change_annotation(self.key, value)
            self.destroy()
        except (ValueError, OSError, KeyError) as exc:
            messagebox.showerror("Editor annotation", str(exc), parent=self)


def edit_annotation(app, key, title):
    window = AnnotationDialog(app, key, title)
    window.wait_visibility()
    window.grab_set()
    app.wait_window(window)


def browse_annotations(app):
    categories = {name: name for name in CATEGORIES}
    category = choose_label(app, "Choose an annotation category", categories)
    if category is None:
        return
    try:
        choices = annotation_choices(app, category)
        if not choices:
            messagebox.showinfo("Editor annotations", "No records available in this category.", parent=app)
            return
        selected = choose_label(app, "Choose a record to name", choices)
        if selected is not None:
            edit_annotation(app, choices[selected], selected)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        app.error(exc)
