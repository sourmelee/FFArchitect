"""RPG-style multilingual dialogue draft workspace."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .dialogue_authoring import DialogueDraft, LANGUAGES, SUFFIX


class DialogueAuthoring(tk.Toplevel):
    def __init__(self, app, draft):
        super().__init__(app)
        self.draft = draft
        self.selected = None
        self.loaded = None
        self.title("Experimental dialogue authoring")
        self.geometry("1000x660")
        self.minsize(760, 500)
        self.protocol("WM_DELETE_WINDOW", self.close)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.info = tk.StringVar()
        ttk.Label(body, textvariable=self.info, wraplength=900).pack(anchor="w")
        ttk.Label(body, text="Append-only provisional message IDs. Drafts are separate from projects; "
                  "exports are not production-ready or runtime-verified.",
                  wraplength=900).pack(anchor="w", pady=(2, 8))
        panes = ttk.Panedwindow(body, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=1)
        panes.add(right, weight=3)
        self.listbox = tk.Listbox(left, exportselection=False, width=32)
        scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)
        tabs = ttk.Notebook(right)
        tabs.pack(fill="both", expand=True)
        self.editors = []
        for lang in LANGUAGES:
            page = ttk.Frame(tabs, padding=6)
            tabs.add(page, text=lang)
            ttk.Label(page, text="Speaker").pack(anchor="w")
            speaker = ttk.Entry(page)
            speaker.pack(fill="x", pady=(0, 6))
            ttk.Label(page, text="Dialogue").pack(anchor="w")
            text = tk.Text(page, wrap="word", undo=True)
            text.pack(fill="both", expand=True)
            self.editors.append((text, speaker))
        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(8, 0))
        for label, fn in (
            ("New message", self.new), ("Duplicate", self.duplicate),
            ("Remove last", self.remove_last), ("Undo", self.undo),
            ("Redo", self.redo), ("Apply text", self.apply),
        ):
            ttk.Button(actions, text=label, command=fn).pack(side="left", padx=2)
        files = ttk.Frame(body)
        files.pack(fill="x", pady=(4, 0))
        for label, fn in (
            ("New bank draft", self.new_bank), ("Load draft", self.load),
            ("Save new draft", self.save), ("Experimental export", self.export),
            ("Close", self.close),
        ):
            ttk.Button(files, text=label, command=fn).pack(side="left", padx=2)
        self.refresh()

    def values(self):
        return tuple(v for text, speaker in self.editors
                     for v in (text.get("1.0", "end-1c"), speaker.get()))

    def has_form_draft(self):
        return self.loaded is not None and self.values() != self.loaded

    def can_discard_form(self):
        return not self.has_form_draft() or messagebox.askyesno(
            "Unapplied dialogue", "Discard unapplied text in this record?", parent=self)

    def can_discard(self):
        return (not self.draft.dirty and not self.has_form_draft()) or messagebox.askyesno(
            "Unsaved dialogue draft", "Discard unsaved or unapplied dialogue changes?", parent=self)

    def refresh(self, index=None):
        self.listbox.delete(0, "end")
        for i, record in enumerate(self.draft.records):
            title = " ".join((record[3] or record[2] or "(blank)").split())
            self.listbox.insert("end", f"{self.draft.original_count + i}: {title[:48]}")
        self.selected = index if index is not None and 0 <= index < len(self.draft.records) else None
        self.loaded = self.draft.records[self.selected] if self.selected is not None else None
        values = self.loaded or ("",) * 12
        if self.selected is not None:
            self.listbox.selection_set(self.selected)
            self.listbox.see(self.selected)
        for i, (text, speaker) in enumerate(self.editors):
            text.configure(state="normal")
            speaker.configure(state="normal")
            text.delete("1.0", "end")
            text.insert("1.0", values[2 * i])
            text.edit_reset()
            speaker.delete(0, "end")
            speaker.insert(0, values[2 * i + 1])
            if self.loaded is None:
                text.configure(state="disabled")
                speaker.configure(state="disabled")
        self.info.set(f"Bank {self.draft.bank} · original records {self.draft.original_count} · "
                      f"authored {len(self.draft.records)}" + (" · unsaved" if self.draft.dirty else ""))

    def on_select(self, _event=None):
        selection = self.listbox.curselection()
        index = selection[0] if selection else None
        if index == self.selected:
            return
        if not self.can_discard_form():
            self.listbox.selection_clear(0, "end")
            if self.selected is not None:
                self.listbox.selection_set(self.selected)
            return
        self.refresh(index)

    def perform(self, fn):
        try:
            fn()
        except (ValueError, OSError, KeyError) as exc:
            messagebox.showerror("Dialogue authoring", str(exc), parent=self)

    def apply(self):
        if self.selected is not None:
            def action():
                self.draft.replace(self.selected, self.values())
                self.refresh(self.selected)
            self.perform(action)

    def new(self):
        if self.can_discard_form():
            def action():
                self.draft.add()
                self.refresh(len(self.draft.records) - 1)
            self.perform(action)

    def duplicate(self):
        if self.selected is not None and self.can_discard_form():
            def action():
                self.draft.duplicate(self.selected)
                self.refresh(len(self.draft.records) - 1)
            self.perform(action)

    def remove_last(self):
        if self.draft.records and self.can_discard_form() and messagebox.askyesno(
                "Remove last message", "Remove the final provisional record? Earlier IDs are preserved.",
                parent=self):
            self.draft.remove_last()
            self.refresh(len(self.draft.records) - 1)

    def undo(self):
        if self.can_discard_form():
            self.draft.undo()
            self.refresh(self.selected)

    def redo(self):
        if self.can_discard_form():
            self.draft.redo()
            self.refresh(self.selected)

    def new_bank(self):
        if not self.can_discard():
            return
        bank = simpledialog.askinteger("Story bank", "New draft bank (0–15)",
                                       minvalue=0, maxvalue=15, parent=self)
        if bank is not None:
            def action():
                self.draft = DialogueDraft(self.draft.source, bank)
                self.refresh()
            self.perform(action)

    def load(self):
        if not self.can_discard():
            return
        path = filedialog.askopenfilename(parent=self, filetypes=[("Dialogue drafts", "*" + SUFFIX)])
        if path:
            def action():
                self.draft = DialogueDraft.load(self.draft.source, Path(path))
                self.refresh(0)
            self.perform(action)

    def require_applied(self):
        if self.has_form_draft():
            messagebox.showinfo("Unapplied dialogue", "Apply the current text before saving or exporting.",
                                parent=self)
            return False
        return True

    def save(self):
        if not self.require_applied():
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save NEW private dialogue draft",
                                            defaultextension=SUFFIX,
                                            filetypes=[("Dialogue drafts", "*" + SUFFIX)])
        if path:
            def action():
                self.draft.save(Path(path))
                self.refresh(self.selected)
            self.perform(action)

    def export(self):
        if not self.require_applied() or not messagebox.askyesno(
                "Experimental output", "Export a standalone research message bank? "
                "This is not a verified game build; do not replace original assets.",
                parent=self):
            return
        path = filedialog.asksaveasfilename(parent=self, title="Name a NEW experimental output folder")
        if path:
            def action():
                report = self.draft.export(Path(path))
                messagebox.showinfo("Experimental output", f"Appended {len(report['appended_ids'])} records. "
                                    "Original-engine and FFSeraph verification remain pending.", parent=self)
            self.perform(action)

    def close(self):
        if self.can_discard():
            self.destroy()
