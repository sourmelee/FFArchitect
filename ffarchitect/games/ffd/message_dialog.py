"""The story message editor, and the small window for a new message."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .pickers import choose_bank, message_choices
from .project import digest
from .search_catalogues import search_dialogue
from ...core import pickers


class MessageDialog(tk.Toplevel):
    def __init__(self, app, bank, ident=0):
        super().__init__(app)
        self.app, self.project = app, app.project
        app.message_windows.append(self)
        self.title("Story messages")
        self.geometry("700x480")
        self.loaded = None
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="English story messages. The runtime bank can differ from the map bank; "
                  "shared IDs affect every reference. Preserve control tags unless intentionally changing them. "
                  "New messages follow the bank's own and are for FFSeraph.",
                  wraplength=650).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=6)
        self.bank = tk.StringVar(value=str(bank))
        self.ident = tk.StringVar(value=str(ident))
        ttk.Label(row, text="Bank (0–15)").pack(side="left")
        ttk.Spinbox(row, textvariable=self.bank, from_=0, to=15, width=5).pack(side="left", padx=4)
        ttk.Label(row, text="Message ID").pack(side="left")
        ttk.Spinbox(row, textvariable=self.ident, from_=0, to=32766, width=8).pack(side="left", padx=4)
        ttk.Button(row, text="Load", command=self.load_record).pack(side="left", padx=6)
        browse = ttk.Frame(frame)
        browse.pack(fill="x", pady=(0, 6))
        ttk.Button(browse, text="Choose story bank...", command=self.browse_bank).pack(side="left")
        ttk.Button(browse, text="Find in bank...", command=self.browse_message).pack(side="left", padx=6)
        ttk.Button(browse, text="Search all banks...", command=self.browse_all_messages).pack(side="left")
        self.delete_button = ttk.Button(browse, text="Delete", command=self.delete_message, state="disabled")
        self.delete_button.pack(side="right")
        ttk.Button(browse, text="New message", command=self.new_message).pack(side="right", padx=6)
        self.previous = ttk.Button(row, text="Previous", command=lambda: self.move_record(-1), state="disabled")
        self.previous.pack(side="left", padx=2)
        self.next = ttk.Button(row, text="Next", command=lambda: self.move_record(1), state="disabled")
        self.next.pack(side="left", padx=2)
        self.info = tk.StringVar(value="Load a message to edit it.")
        ttk.Label(frame, textvariable=self.info).pack(anchor="w")
        ttk.Label(frame, text="Speaker").pack(anchor="w")
        self.speaker = ttk.Entry(frame)
        self.speaker.pack(fill="x", pady=(0, 6))
        ttk.Label(frame, text="Message").pack(anchor="w")
        text_frame = ttk.Frame(frame)
        text_frame.pack(fill="both", expand=True)
        self.text = tk.Text(text_frame, wrap="word", undo=True)
        scrollbar = ttk.Scrollbar(text_frame, command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        self.apply_button = ttk.Button(buttons, text="Apply message", command=self.apply, state="disabled")
        self.apply_button.pack(side="right")
        ttk.Button(buttons, text="Close", command=self.close).pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.load_record()

    def values(self):
        return self.text.get("1.0", "end-1c"), self.speaker.get()

    def can_discard(self):
        return (not self.has_draft()
                or messagebox.askyesno("Unapplied message", "Discard unapplied message changes?", parent=self))

    def has_draft(self):
        return bool(self.loaded and self.values() != self.loaded[3])

    def close(self):
        if self.can_discard():
            self.destroy()

    def load_record(self, confirm=True):
        if confirm and not self.can_discard():
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this window was opened")
            bank, ident = int(self.bank.get()), int(self.ident.get())
            _filename, raw = self.project.message_source(bank)
            values = self.project.message_record(bank, ident)
            self.loaded = (bank, ident, digest(raw), values)
            self.speaker.delete(0, "end")
            self.speaker.insert(0, values[1])
            self.text.delete("1.0", "end")
            self.text.insert("1.0", values[0])
            self.text.edit_reset()
            count, new = self.project.message_count(bank), self.project.is_new_message(bank, ident)
            self.info.set(f"Editing bank {bank}, message {ident}{' (new)' if new else ''}; apply before loading another.")
            self.apply_button.configure(state="normal")
            self.previous.configure(state="normal" if ident > 0 else "disabled")
            self.next.configure(state="normal" if ident + 1 < count else "disabled")
            self.delete_button.configure(state="normal" if new and ident == count - 1 else "disabled")
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def refresh(self):
        """After an undo or a change elsewhere: show what the message is now, or the last one when it is gone."""
        if not self.loaded or self.app.project is not self.project or self.has_draft():
            return
        bank, ident = self.loaded[:2]
        try:
            count = self.project.message_count(bank)
        except (OSError, ValueError, KeyError):
            return
        self.ident.set(str(min(ident, max(0, count - 1))))
        self.bank.set(str(bank))
        self.load_record(confirm=False)

    def new_message(self):
        """A new message after the last one of this bank; it is loaded to be written."""
        if not self.can_discard():
            return
        try:
            bank = int(self.bank.get())
        except ValueError as exc:
            self.app.error(exc)
            return
        if self.loaded:
            self.load_record(confirm=False)              # drop the draft that was just given up
        ident = self.app.add_message(bank, parent=self)
        if ident is not None and self.winfo_exists():
            self.bank.set(str(bank))
            self.ident.set(str(ident))
            self.load_record(confirm=False)
            self.speaker.focus_set()

    def delete_message(self):
        """Only the last new message of a bank: the others would get other numbers."""
        if not self.loaded or not self.can_discard():
            return
        bank, ident = self.loaded[:2]
        self.load_record(confirm=False)
        if self.app.remove_message(bank, ident) and self.winfo_exists():
            self.refresh()

    def browse_bank(self):
        if self.app.project is not self.project:
            return
        try:
            bank = choose_bank(self, self.app, current=int(self.bank.get()))
            if bank is not None:
                self.browse_message(bank)
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def browse_message(self, bank=None):
        if self.app.project is not self.project:
            return
        try:
            bank = int(self.bank.get()) if bank is None else bank
            choices = message_choices(self.project, bank)
            current = next((label for label, ident in choices.items()
                            if str(ident) == self.ident.get()), "")
            label = pickers.choose_label(self, f"Story messages — bank {bank}", choices, current)
            if label is not None and self.can_discard():
                self.bank.set(str(bank))
                self.ident.set(str(choices[label]))
                self.load_record(confirm=False)
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def browse_all_messages(self):
        if self.app.project is not self.project:
            return
        current = self.loaded[:2] if self.loaded else None
        try:
            selected, readable, issues = search_dialogue(self, self.project, current)
            self.app.show_dialogue_coverage(readable, issues)
            if selected is not None and self.can_discard():
                self.bank.set(str(selected[0]))
                self.ident.set(str(selected[1]))
                self.load_record(confirm=False)
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def move_record(self, step):
        if not self.loaded or not self.can_discard():
            return
        self.bank.set(str(self.loaded[0]))
        self.ident.set(str(self.loaded[1] + step))
        self.load_record(confirm=False)

    def apply(self):
        if not self.loaded:
            return
        bank, ident, source_hash, old = self.loaded
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this window was opened")
            values = self.values()
            self.project.set_message(bank, ident, values, expected_current=old, expected_hash=source_hash)
            if values != old:
                self.app.remember(("message", bank, (ident, source_hash), old, values))
                self.loaded = (bank, ident, source_hash, values)
                self.app.status.set(f"Edited message {bank}:{ident}")
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class NewMessageDialog(tk.Toplevel):
    """Speaker and text of a new message; ``result`` is (text, speaker) or None."""

    def __init__(self, parent, bank, ident):
        super().__init__(parent)
        self.title("New message")
        self.transient(parent)
        self.geometry("520x320")
        self.result = None
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"It becomes message {ident} of bank {bank}. A line break starts a new line in the "
                  "game's window.", wraplength=490).pack(anchor="w")
        ttk.Label(frame, text="Speaker (may stay empty)").pack(anchor="w", pady=(6, 0))
        self.speaker = ttk.Entry(frame)
        self.speaker.pack(fill="x")
        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Add message", command=self.accept).pack(side="right", padx=6)
        ttk.Label(frame, text="Message").pack(anchor="w", pady=(6, 0))
        self.text = tk.Text(frame, wrap="word", height=6, undo=True)
        self.text.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Control-Return>", self.accept)
        self.speaker.focus_set()

    def accept(self, _event=None):
        self.result = self.text.get("1.0", "end-1c"), self.speaker.get()
        self.destroy()
        return "break"


def ask_new_message(parent, bank, ident):
    dialog = NewMessageDialog(parent, bank, ident)
    dialog.grab_set()
    parent.wait_window(dialog)
    return dialog.result
