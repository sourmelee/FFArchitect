"""Conditions, movement and sprite of one event, each in its own window."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import ImageTk

from .annotations import label as annotation_label
from .event_commands import description
from .event_forms import AppearanceForm, MovementForm
from .graphics import fit_image
from .project import digest
from ...core import pickers


class EventPropertyDraft:
    def watch_draft(self, variables):
        self.draft_variables = tuple(variables)
        self.initial_draft_values = tuple(variable.get() for variable in self.draft_variables)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.app.property_windows = [window for window in self.app.property_windows if window.winfo_exists()]
        self.app.property_windows.append(self)

    def has_draft(self):
        return tuple(variable.get() for variable in self.draft_variables) != self.initial_draft_values

    def close(self):
        if (not self.has_draft()
                or messagebox.askyesno("Unapplied event properties",
                                       "Discard unapplied event property changes?", parent=self)):
            self.destroy()


class EventFormDialog(tk.Toplevel):
    """One event form in its own window."""

    def host(self, form, frame, text, wraplength, buttons):
        self.form = form
        self.app, self.project, self.key, self.event_index = form.app, form.project, form.key, form.event_index
        self.has_draft, self.apply = form.has_draft, form.apply
        ttk.Label(frame, text=text, wraplength=wraplength).pack(anchor="w", pady=(0, 8))
        form.pack(in_=frame, fill="both", expand=True)
        form.lift()
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="Cancel", command=self.close).pack(side="right", padx=4)
        ttk.Button(row, text=buttons, command=self.apply).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):
        if (not self.has_draft()
                or messagebox.askyesno("Unapplied event properties",
                                       "Discard unapplied event property changes?", parent=self)):
            self.destroy()


class AppearanceDialog(EventFormDialog):
    def __init__(self, app, event_index):
        super().__init__(app)
        self.title(f"Event {app.events[event_index]['event_id']} appearance")
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        form = AppearanceForm(self, app, event_index, on_applied=self.destroy)
        self.host(form, frame, "All enabled conditions must match. Changes can break story logic. "
                  "FFSeraph does not yet support item or timer conditions.", 560, "Apply conditions")
        self.groups, self.other_groups = form.groups, form.other_groups
        self.timer_enabled, self.timer_ticks, self.timer_mode = form.timer_enabled, form.timer_ticks, form.timer_mode


class MovementDialog(EventFormDialog):
    def __init__(self, app, event_index):
        super().__init__(app)
        self.title(f"Event {app.events[event_index]['event_id']} movement")
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        form = MovementForm(self, app, event_index, on_applied=self.destroy)
        self.host(form, frame, "Scripts may change these initial settings. Wander within rectangle "
                  "uses the event rectangle as its bounds. Frame counts use retail defaults.", 480, "Apply")
        self.values = form.values


class SpriteDialog(EventPropertyDraft, tk.Toplevel):
    def __init__(self, app, event_index):
        super().__init__(app)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.source_hash = digest(app.current.raw)
        self.event = app.events[event_index]
        self.original = (self.event["chara_img"], self.event["chara_var"])
        self.title(f"Event {self.event['event_id']} sprite")
        self.transient(app)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Choose an extracted character sprite, or enter its image ID and variant. "
                  "Animation and scripts are unchanged.", wraplength=430).pack(anchor="w")
        choices = set()
        for path in self.project.source.iterdir():
            match = re.fullmatch(r"fldchr(\d+)_(\d+)\.(?:png|dat)", path.name, re.IGNORECASE)
            if match:
                model, variant = map(int, match.groups())
                if model < 32768 and variant <= 255:
                    choices.add((model, variant))
        self.choices = {annotation_label(self.project, f"sprite:{model}:{variant}", "Character graphic", f"{model}:{variant}"): (model, variant)
                        for model, variant in sorted(choices)}
        self.choice = tk.StringVar()
        self.combo = ttk.Combobox(frame, textvariable=self.choice, values=tuple(self.choices),
                                  state="readonly", width=28)
        self.combo.pack(anchor="w", fill="x", pady=6)
        self.combo.bind("<<ComboboxSelected>>", self.select_sprite)
        ttk.Button(frame, text="Browse sprites with preview...", command=self.browse_sprite).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(anchor="w")
        self.model, self.variant = tk.StringVar(value=str(self.original[0])), tk.StringVar(value=str(self.original[1]))
        for label, variable, maximum in (("Image ID", self.model, 32767), ("Variant", self.variant, 255)):
            ttk.Label(row, text=label).pack(side="left", padx=(0, 4))
            ttk.Spinbox(row, textvariable=variable, from_=0, to=maximum, width=8).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Preview", command=self.show_preview).pack(side="left")
        preview = ttk.Frame(frame)
        preview.pack(fill="x", pady=8)
        self.image = ttk.Label(preview)
        self.image.pack(side="left")
        self.note = tk.StringVar()
        ttk.Label(preview, textvariable=self.note, wraplength=300).pack(side="left", padx=8)
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(8, 0))
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=4)
        ttk.Button(buttons, text="Apply", command=self.apply).pack(side="right")
        self.show_preview()
        self.watch_draft((self.model, self.variant))

    def browse_sprite(self):
        if self.app.project is not self.project:
            self.app.error(ValueError("Project changed; reopen the sprite dialog"))
            return
        def preview(value):
            model, variant = value
            image, _ = self.app.graphics.event(dict(self.event, chara_img=model, chara_var=variant))
            return ImageTk.PhotoImage(fit_image(image, 128, 128), master=self)
        current = next((label for label, (model, variant) in self.choices.items()
                        if (str(model), str(variant)) == (self.model.get(), self.variant.get())), "")
        label = pickers.choose_label(self, "Character graphics", self.choices, current, preview)
        if label is not None:
            self.choice.set(label)
            self.select_sprite()

    def select_sprite(self, _event=None):
        model, variant = self.choices[self.choice.get()]
        self.model.set(str(model))
        self.variant.set(str(variant))
        self.show_preview()

    def sprite(self):
        try:
            model, variant = int(self.model.get()), int(self.variant.get())
        except ValueError as exc:
            raise ValueError("Enter whole numbers for the image ID and variant") from exc
        if not (0 <= model < 32768 and 0 <= variant <= 255):
            raise ValueError("Sprite ID must be 0–32767 and variant 0–255")
        return model, variant

    def show_preview(self):
        try:
            model, variant = self.sprite()
            image, description = self.app.graphics.event(dict(self.event, chara_img=model, chara_var=variant))
            photo = ImageTk.PhotoImage(fit_image(image, 128, 128), master=self)
            self.image.configure(image=photo)
            self.image.image = photo
            self.note.set(description)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.image.configure(image="")
            self.image.image = None
            self.note.set(f"No preview: {exc}")

    def apply(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            model, variant = self.sprite()
            if (model, variant) != self.original:
                if self.app.assets.image(f"fldchr{model}_{variant}") is None:
                    raise ValueError("The chosen sprite image is missing or invalid in the source folder")
                self.project.set_event_sprite(self.key, self.event_index, model, variant,
                                              expected_hash=self.source_hash, expected_current=self.original)
                self.app.remember(("sprite", self.key, (self.event_index, self.source_hash),
                                   self.original, (model, variant)))
                if self.app.current and self.app.current.ref.key == self.key:
                    self.app.refresh_events()
                self.app.status.set(f"Changed sprite for event {self.event_index}")
            self.destroy()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Cannot change sprite", str(exc), parent=self)
