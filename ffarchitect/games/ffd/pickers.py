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
        self.gallery_mode = tk.BooleanVar(value=False)
        self.gallery_page = 0
        self.gallery_selected = tk.StringVar()
        self.gallery_photos = []
        self.gallery_buttons = []
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Search by name, text, or ID. Enter selects; Escape cancels.").pack(anchor="w")
        self.query = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=self.query)
        entry.pack(fill="x", pady=6)
        if preview is not None:
            ttk.Checkbutton(frame, text="Thumbnail gallery", variable=self.gallery_mode,
                            command=self.toggle_gallery).pack(anchor="w")
        self.count = tk.StringVar()
        ttk.Label(frame, textvariable=self.count).pack(anchor="w")
        self.view_area = ttk.Frame(frame)
        self.view_area.pack(fill="both", expand=True)
        body = ttk.Frame(self.view_area)
        self.list_body = body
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
        self.gallery_body = ttk.Frame(self.view_area)
        self.gallery_grid = ttk.Frame(self.gallery_body)
        self.gallery_grid.pack(fill="both", expand=True)
        for column in range(4):
            self.gallery_grid.columnconfigure(column, weight=1, uniform="gallery")
        pages = ttk.Frame(self.gallery_body)
        pages.pack(fill="x")
        self.previous_page = ttk.Button(pages, text="← Previous", command=lambda: self.move_page(-1))
        self.previous_page.pack(side="left")
        self.page_note = ttk.Label(pages)
        self.page_note.pack(side="left", padx=8)
        self.next_page = ttk.Button(pages, text="Next →", command=lambda: self.move_page(1))
        self.next_page.pack(side="right")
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
        if self.gallery_mode.get() and self.gallery_buttons:
            self.gallery_buttons[0].focus_set()
        else:
            self.listbox.focus_set()
        return "break"

    def toggle_gallery(self):
        if self.preview is None:
            self.gallery_mode.set(False)
        if self.gallery_mode.get():
            self.list_body.pack_forget()
            self.gallery_body.pack(fill="both", expand=True)
            self.geometry("850x730")
            selected = self.selected()
            self.gallery_page = self.visible.index(selected) // 8 if selected in self.visible else 0
            self.render_gallery()
        else:
            self.gallery_body.pack_forget()
            self.list_body.pack(fill="both", expand=True)
            self.clear_gallery()
        self.show_detail()

    def clear_gallery(self):
        for widget in self.gallery_grid.winfo_children():
            widget.destroy()
        self.gallery_photos.clear()
        self.gallery_buttons.clear()

    def render_gallery(self):
        """Decode at most eight thumbnails per page; no all-assets eager load."""
        self.clear_gallery()
        count = max(1, (len(self.visible) + 7) // 8)
        self.gallery_page = min(max(0, self.gallery_page), count - 1)
        self.page_note.configure(text=f"Page {self.gallery_page + 1} of {count}")
        self.previous_page.configure(state="normal" if self.gallery_page else "disabled")
        self.next_page.configure(state="normal" if self.gallery_page + 1 < count else "disabled")
        self.gallery_selected.set(self.selected() or "")
        start = self.gallery_page * 8
        for offset, label in enumerate(self.visible[start:start+8]):
            photo = None
            try:
                photo = self.preview(self.choices[label])
            except (OSError, ValueError, KeyError, IndexError, tk.TclError):
                pass
            if photo is not None:
                self.gallery_photos.append(photo)
            # Retain exact identity in the radio value; shorten display only.
            caption = label if len(label) <= 23 else label[:20] + "..."
            if photo is None:
                caption += "\nNo preview"
            button = ttk.Radiobutton(self.gallery_grid, text=caption,
                                     image=photo if photo is not None else "",
                                     compound="top", variable=self.gallery_selected, value=label,
                                     command=lambda i=start+offset: self.select_gallery(i))
            button.grid(row=offset//4, column=offset%4, sticky="nsew", padx=4, pady=4)
            self.gallery_buttons.append(button)

    def select_gallery(self, index):
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        self.listbox.see(index)
        self.gallery_selected.set(self.visible[index])
        self.show_detail()

    def move_page(self, delta):
        if not self.visible:
            return
        target = self.gallery_page + delta
        if not 0 <= target < (len(self.visible) + 7) // 8:
            return
        self.gallery_page = target
        self.select_gallery(target * 8)
        self.render_gallery()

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
        if self.gallery_mode.get():
            selected = self.selected()
            self.gallery_page = self.visible.index(selected) // 8 if selected in self.visible else 0
            self.render_gallery()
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
