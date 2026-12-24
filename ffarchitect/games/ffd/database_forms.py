"""Database records as forms: labelled fields in groups, choices by name, flags by name.

One form per table, built once and refilled for each record. Fields come from
``database_fields.FIELDS`` (the editor's own plus the FFSentinel schema's), so
the form edits exactly what the project can store: fixed-width values at fixed
offsets, nothing inserted. Applying goes through ``Project.set_database_values``
and the editor's undo history, like the older fields dialog.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ...core.mask_dialog import open_mask
from ...core.tooltips import Tooltip
from . import schema_fields
from .database_fields import FIELDS, field_title

GROUP_COLUMNS = {"Job levels": 3}          # one job level per row: AP, what it teaches, which one
DEFAULT_COLUMNS = 2
CHARACTER_GROUP = "Character"


def grouped_fields(table):
    """[(group title, [(field index, field), ...]), ...] in form order; empty groups are left out."""
    fields = FIELDS.get(table, ())
    if not any(field.name for field in fields):
        return [(CHARACTER_GROUP if table == "characters" else schema_fields.OTHER, list(enumerate(fields)))]
    groups = {title: [] for title in schema_fields.group_titles(table)}
    for index, field in sorted(enumerate(fields), key=lambda item: item[1].offset):
        groups[schema_fields.group_of(table, field.name or field.label)].append((index, field))
    return [(title, members) for title, members in groups.items() if members]


def mask_summary(value, labels, limit=4):
    """Names of the set bits, e.g. ``Fire, Ice``; bits without a name are counted."""
    named = [label for bit, label in enumerate(labels) if label and value & (1 << bit)]
    unnamed = sum(1 for bit in range(64) if value & (1 << bit) and not (bit < len(labels) and labels[bit]))
    parts = named[:limit] + ([f"+{len(named) - limit} more"] if len(named) > limit else [])
    if unnamed:
        parts.append(f"{unnamed} unnamed")
    return ", ".join(parts) if parts else "None"


HIGH_BITS = " (bits 16-23)"
LONG_TITLE = 34


def short_title(field):
    """The label on the form: the field's title without its remarks (the tooltip has all of it)."""
    title = field_title(field)
    suffix = HIGH_BITS if title.endswith(HIGH_BITS) else ""
    text = title[:len(title) - len(suffix)].split(";", 1)[0].strip()
    for separator in (" (", ": "):
        if len(text) > LONG_TITLE and separator in text:
            text = text.split(separator, 1)[0].strip()
    return (text or title) + suffix


def technical_note(field):
    """Advanced detail beside a field: byte offset in the record and confidence."""
    note = f"+{field.offset}"
    if field.confidence:
        note += f" · {schema_fields.level(field.confidence)}"
    return note


def storage(field):
    size = {1: "one byte", 2: "two bytes", 4: "four bytes"}.get(field.size, f"{field.size} bytes")
    return f"Stored at byte {field.offset} of the record, {size}{', signed' if field.signed else ''}"


def help_text(field):
    lines = [field_title(field)]
    if field.label and field.label != field_title(field):
        lines.append(f"Earlier label: {field.label}")
    lines.append(f"Allowed: {field.minimum} to {field.maximum}")
    lines.append(storage(field))
    if field.confidence:
        lines.append(f"Confidence: {field.confidence}")
    if field.cite:
        lines.append(f"Source: {field.cite}")
    return "\n".join(lines)


class RecordForm(ttk.Frame):
    def __init__(self, parent, browser, table):
        super().__init__(parent)
        self.browser, self.table = browser, table
        self.app = browser.parent
        self.ident = self.original = self.source_hash = self.project = None
        self.variables, self.choices, self.controls, self.notes = {}, {}, {}, []
        self.initial = {}
        self.message = tk.StringVar()
        ttk.Label(self, textvariable=self.message, wraplength=620).pack(anchor="w")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, highlightthickness=0, height=260)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.contents = ttk.Frame(self.canvas)
        window = self.canvas.create_window((0, 0), window=self.contents, anchor="nw")
        self.contents.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(window, width=event.width))
        self._scroll(self.canvas)
        self._scroll(self.contents)
        references = {}
        self._texts()
        for title, members in grouped_fields(table):
            frame = ttk.LabelFrame(self.contents, text=title, padding=6)
            frame.pack(fill="x", padx=2, pady=3)
            self._scroll(frame)
            columns = GROUP_COLUMNS.get(title, DEFAULT_COLUMNS)
            for position, (index, field) in enumerate(members):
                self._field(frame, position // columns, (position % columns) * 4, index, field, references)
            for column in range(columns):
                frame.columnconfigure(column * 4 + 1, weight=1, minsize=170)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(4, 0))
        self.apply_button = ttk.Button(buttons, text="Apply", command=self.apply, state="disabled")
        self.apply_button.pack(side="right")
        self.revert_button = ttk.Button(buttons, text="Revert", command=self.revert, state="disabled")
        self.revert_button.pack(side="right", padx=4)
        self.state_note = tk.StringVar()
        ttk.Label(buttons, textvariable=self.state_note).pack(side="left")
        self.set_advanced(bool(getattr(self.app, "advanced", None) and self.app.advanced.get()))
        self.enable(False)

    # Building ---------------------------------------------------------
    def _scroll(self, widget):
        def scroll(event):
            steps = -1 if event.num == 4 else 1 if event.num == 5 else -int(event.delta / 120)
            if steps:
                self.canvas.yview_scroll(steps * 3, "units")
            return "break"
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            widget.bind(sequence, scroll)

    def _reference_choices(self, field, references):
        key = (field.reference, field.minimum, field.maximum)
        if key not in references:
            from .database import named_choices
            try:
                choices = named_choices(self.app, *key)
                references[key] = {"0: None": 0, **{label: number for label, number in choices.items() if number}}
            except (OSError, ValueError, KeyError, IndexError):
                references[key] = None
        return references[key]

    def _texts(self):
        """Name and description, as the game shows them."""
        from .record_files import TEXTS
        self.name, self.name_box, self.description = tk.StringVar(), None, None
        self.texts = self.first_texts = None            # as in the project; as first shown
        frame = ttk.LabelFrame(self.contents, text="Text in the game (English)", padding=6)
        frame.pack(fill="x", padx=2, pady=3)
        ttk.Label(frame, text="Name").grid(row=0, column=0, sticky="nw", padx=(0, 6), pady=2)
        self.name_box = ttk.Entry(frame, textvariable=self.name)
        self.name_box.grid(row=0, column=1, sticky="ew", pady=2)
        widgets = [frame, self.name_box]
        if TEXTS[self.table][1] == 2:
            ttk.Label(frame, text="Description").grid(row=1, column=0, sticky="nw", padx=(0, 6), pady=2)
            self.description = tk.Text(frame, height=2, wrap="word", undo=True)
            self.description.grid(row=1, column=1, sticky="ew", pady=2)
            self.description.bind("<<Modified>>", self._text_modified)
            widgets.append(self.description)
        frame.columnconfigure(1, weight=1)
        for widget in widgets:
            self._scroll(widget)
        self.name.trace_add("write", self._changed)

    def _text_modified(self, _event):
        if self.description.edit_modified():
            self.description.edit_modified(False)
            self._changed()

    def shown_texts(self):
        return self.name.get(), "" if self.description is None else self.description.get("1.0", "end-1c")

    def show_texts(self, texts, writable=True):
        """``texts`` = (name, description), or None when this source has none that can change."""
        self.texts = texts
        for widget in (self.name_box, self.description):
            if widget is not None:
                widget.configure(state="normal")
        self.name.set(texts[0] if texts else "")
        if self.description is not None:
            self.description.delete("1.0", "end")
            self.description.insert("1.0", texts[1] if texts else "")
        for widget in (self.name_box, self.description):
            if widget is not None and (texts is None or not writable):
                widget.configure(state="disabled")
        self.first_texts = self.shown_texts() if texts else None
        self._changed()

    def text_draft(self):
        return self.texts is not None and self.original is not None and self.shown_texts() != self.first_texts

    def _field(self, frame, row, column, index, field, references):
        uncertain = bool(field.confidence) and schema_fields.level(field.confidence) != "HIGH"
        label = ttk.Label(frame, text=short_title(field) + (" ?" if uncertain else ""), wraplength=170, justify="left")
        label.grid(row=row, column=column, sticky="w", padx=(0, 6), pady=2)
        Tooltip(label, help_text(field))
        variable = tk.StringVar()
        self.variables[index] = variable
        choices = None
        if field.bit_labels:
            holder = ttk.Frame(frame)
            summary = tk.StringVar()
            button = ttk.Button(holder, text="Choose...", command=lambda: open_mask(
                self.winfo_toplevel(), variable, field.bit_labels, field.size * 8, field.signed))
            button.pack(side="right", padx=(2, 0))
            entry = ttk.Entry(holder, textvariable=summary, state="readonly", width=10)
            entry.pack(side="left", fill="x", expand=True)
            Tooltip(entry, "Flags that are set. Choose... lists them all; flags without a name are kept.")

            def update(*_args, var=variable, out=summary, labels=field.bit_labels, bits=field.size * 8):
                try:
                    out.set(mask_summary(int(var.get()) & ((1 << bits) - 1), labels))
                except ValueError:
                    out.set(var.get())
            variable.trace_add("write", update)
            control, widgets = holder, (button,)
        elif field.choices:
            choices = {f"{value}: {text}": value for value, text in field.choices}
            control = ttk.Combobox(frame, textvariable=variable, values=tuple(choices), width=18)
            widgets = (control,)
        elif field.reference and (choices := self._reference_choices(field, references)):
            control = ttk.Combobox(frame, textvariable=variable, values=tuple(choices), width=18)
            widgets = (control,)
        else:
            control = ttk.Spinbox(frame, textvariable=variable, from_=field.minimum, to=field.maximum, width=10)
            widgets = (control,)
        control.grid(row=row, column=column + 1, sticky="ew", pady=2)
        note = ttk.Label(frame, text=technical_note(field), foreground="#777777")
        note.grid(row=row, column=column + 2, sticky="w", padx=(6, 12))
        self.notes.append(note)
        for widget in (label, control, note, *widgets):
            self._scroll(widget)
        self.choices[index] = choices
        self.controls[index] = widgets
        variable.trace_add("write", self._changed)

    # State ------------------------------------------------------------
    def set_advanced(self, advanced):
        for note in self.notes:
            if advanced:
                note.grid()
            else:
                note.grid_remove()

    def enable(self, enabled):
        for widgets in self.controls.values():
            for widget in widgets:
                widget.configure(state="normal" if enabled else "disabled")

    def _show(self, index, value):
        choices = self.choices[index]
        text = next((label for label, number in (choices or {}).items() if number == value), str(value))
        self.variables[index].set(text)

    def _value(self, index):
        text = self.variables[index].get().strip()
        choices = self.choices[index]
        if choices and text in choices:
            return choices[text]
        return int(text.split(":", 1)[0]) if choices and ":" in text else int(text)

    def clear(self, message=""):
        self.ident = self.original = None
        self.initial = {}
        for variable in self.variables.values():
            variable.set("")
        self.enable(False)
        self.show_texts(None)
        self.message.set(message)
        self._changed()

    def load(self, ident, values, source_hash, writable=True, reason="", texts=None):
        """Fill the form with ``values`` ({field index: number}) of record ``ident``."""
        self.project = self.app.project
        self.ident, self.original, self.source_hash = ident, dict(values), source_hash
        self.initial = {}
        for index, value in values.items():
            if index in self.variables:
                self._show(index, value)
        self.initial = {index: variable.get() for index, variable in self.variables.items()}
        self.enable(writable)
        self.writable = writable
        self.show_texts(texts, writable)
        self.message.set("" if writable else (reason or "This source is inspection-only; fields cannot be changed."))
        self._changed()

    def has_draft(self):
        return self.text_draft() or self.original is not None and any(
            variable.get() != self.initial.get(index, variable.get()) for index, variable in self.variables.items())

    def _changed(self, *_args):
        if not hasattr(self, "apply_button"):
            return
        draft = self.has_draft() and getattr(self, "writable", False)
        self.apply_button.configure(state="normal" if draft else "disabled")
        self.revert_button.configure(state="normal" if draft else "disabled")
        self.state_note.set("Unapplied changes" if draft else "")

    def revert(self):
        if self.original is not None:
            self.show_texts(self.texts, getattr(self, "writable", False))
            for index, value in self.original.items():
                if index in self.variables:
                    self._show(index, value)

    def apply(self):
        if self.original is None:
            return False
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this record was opened")
            try:
                new = {index: self._value(index) for index in self.variables}
            except ValueError as exc:
                raise ValueError("Enter a whole number or choose a listed value in each field") from exc
            if self.text_draft():
                table, ident, texts, values = self.table, self.ident, self.shown_texts(), self.original

                def change():
                    self.project.set_record_text(table, ident, *texts, expected_current=self.texts)
                    self.project.set_database_values(table, ident, new, expected_current=values, expected_hash=self.source_hash)
                    self.original = None              # applied: the browser may load the form again
                    return True
                if self.app.change_records(change, f"Updated {table} record #{ident}", self.winfo_toplevel()) is None:
                    self.original = values
                    return False
                return True
            if new != self.original:
                self.app.project.set_database_values(self.table, self.ident, new, expected_current=self.original,
                                                     expected_hash=self.source_hash)
                self.app.remember(("database", self.table, (self.ident, self.source_hash), self.original, new))
                self.app.status.set(f"Updated {self.table} record #{self.ident}")
            self.original = None                      # the browser reloads the record
            self.browser.show_row(self.table)
            return True
        except (OSError, ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Cannot apply fields", str(exc), parent=self.winfo_toplevel())
            return False
