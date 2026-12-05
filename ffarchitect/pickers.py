"""Shared searchable selection dialogs; labels never replace encoded identifiers."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .messages import message_slots, _text


def matching_labels(choices, query):
    """Match every whitespace-separated term, case-insensitively."""
    terms = query.casefold().split()
    return [label for label in choices if all(term in label.casefold() for term in terms)]


def message_choices(project, bank):
    """Read the effective bank once; include existing edits and full searchable text."""
    data = project.effective_message_file(bank)
    choices = {}
    for ident, (text, speaker) in enumerate(message_slots(data)):
        try:
            dialogue = " ".join(_text(data, text).split())
            who = " ".join(_text(data, speaker).split())
            label = f"{ident}: {who + ' — ' if who else ''}{dialogue or '(empty message)'}"
        except ValueError:
            label = f"{ident}: (undecodable original message)"
        choices[label] = ident
    return choices


def bank_choices(app, source=None):
    """Use observed map names as context, not invented chapter names."""
    source = source if source is not None else app.project.source
    result = {}
    for bank in range(16):
        if not any((source / f"msg{bank}.{suffix}").is_file() for suffix in ("msd", "dat")):
            continue
        names = []
        if app.project is not None and app.project.source == source:
            for ref in app.project.maps.values():
                name = app.map_names.get(ref.key)
                if ref.group == bank and name and name not in names:
                    names.append(name)
        context = ", ".join(names[:4])
        result[f"Bank {bank} — {context or 'Story dialogue'}"] = bank
    return result


class ChoiceDialog(tk.Toplevel):
    def __init__(self, parent, title, choices, current="", preview=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.geometry("760x530")
        self.minsize(480, 340)
        self.choices = dict(choices)
        self.current = current
        self.preview = preview
        self.result = None
        self.visible = []
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Search by name, text, or ID. Enter selects; Escape cancels.").pack(anchor="w")
        self.query = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=self.query)
        entry.pack(fill="x", pady=6)
        self.count = tk.StringVar()
        ttk.Label(frame, textvariable=self.count).pack(anchor="w")
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(body, exportselection=False)
        y = ttk.Scrollbar(body, orient="vertical", command=self.listbox.yview)
        x = ttk.Scrollbar(body, orient="horizontal", command=self.listbox.xview)
        self.listbox.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        self.listbox.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        self.detail = ttk.Label(frame, wraplength=680, justify="left")
        self.detail.pack(fill="x", pady=6)
        if preview is not None:
            self.image = ttk.Label(frame)
            self.image.pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        self.select_button = ttk.Button(buttons, text="Select", command=self.accept)
        self.select_button.pack(side="right", padx=6)
        self.query.trace_add("write", lambda *_: self.refresh())
        self.listbox.bind("<<ListboxSelect>>", self.show_detail)
        self.listbox.bind("<Double-Button-1>", self.accept)
        self.bind("<Return>", self.accept)
        self.bind("<Escape>", lambda _: self.destroy())
        entry.bind("<Down>", self.focus_list)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.refresh()
        entry.focus_set()

    def focus_list(self, _event):
        self.listbox.focus_set()
        return "break"

    def refresh(self):
        old = self.selected() or self.current
        self.visible = matching_labels(self.choices, self.query.get())
        self.listbox.delete(0, "end")
        for label in self.visible:
            self.listbox.insert("end", label)
        if self.visible:
            idx = self.visible.index(old) if old in self.visible else 0
            self.listbox.selection_set(idx)
            self.listbox.activate(idx)
            self.listbox.see(idx)
        self.count.set(f"{len(self.visible)} of {len(self.choices)} choices")
        self.show_detail()

    def selected(self):
        selection = self.listbox.curselection()
        return self.visible[selection[0]] if selection and selection[0] < len(self.visible) else None

    def show_detail(self, _event=None):
        label = self.selected()
        self.select_button.configure(state="normal" if label is not None else "disabled")
        self.detail.configure(text=label or "No matching choices")
        if self.preview is not None:
            self.image.configure(image="")
            self.image.image = None
            if label is not None:
                try:
                    photo = self.preview(self.choices[label])
                    self.image.configure(image=photo)
                    self.image.image = photo
                except (OSError, ValueError, KeyError, IndexError, tk.TclError):
                    self.detail.configure(text=label + " (preview unavailable)")

    def accept(self, _event=None):
        label = self.selected()
        if label is not None:
            self.result = label
            self.destroy()
        return "break"


def choose_label(parent, title, choices, current="", preview=None):
    if not choices:
        return None
    dialog = ChoiceDialog(parent, title, choices, current, preview)
    previous = parent.grab_current()
    dialog.wait_visibility()
    dialog.grab_set()
    parent.wait_window(dialog)
    if previous is not None and previous.winfo_exists():
        previous.grab_set()
    return dialog.result


def choose_into(parent, title, variable, choices, preview=None):
    label = choose_label(parent, title, choices, variable.get(), preview)
    if label is not None:
        variable.set(label)
    return label


def choose_bank(parent, app, source=None, current=None):
    choices = bank_choices(app, source)
    selected = choose_label(parent, "Select story bank", choices,
                            next((k for k, v in choices.items() if v == current), ""))
    return choices[selected] if selected is not None else None
