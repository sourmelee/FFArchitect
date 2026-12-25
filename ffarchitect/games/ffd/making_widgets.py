"""Parts of the windows for a game of one's own: pages of text, a song or sound, a character's look, and what is given."""
from __future__ import annotations

import re
import subprocess
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from .annotations import label as annotation_label
from .authoring import FAILURES, NumberField, RowList
from .database import named_choices
from .graphics import fit_image
from .naming import SOUND_BANKS, sound_files
from .pickers import choose_label
from .ready_events import Gift

PLAIN_ANIMATION = 1, 2                  # header 0x28, 0x29 of the game's commonest character event


class PagesEditor(ttk.Frame):
    """Pages of text with a speaker each, one message of the game a page. ``pages`` = ((text, speaker), ...)."""

    def __init__(self, parent, pages=(), height=10, text_height=7, changed=None):
        super().__init__(parent)
        self._pages, self.shown, self.loading, self.changed = tuple(pages), None, False, changed
        left = ttk.Frame(self)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.list = RowList(left, (("Page", 50), ("Text", 260)), self.select_page, height=height)
        self.list.pack(fill="both", expand=True)
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(6, 0))
        for text, command in (("Add a page", self.add), ("Remove", self.remove), ("Up", lambda: self.move(-1)),
                              ("Down", lambda: self.move(1))):
            ttk.Button(buttons, text=text, command=command).pack(side="left", padx=(0, 4))
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True)
        row = ttk.Frame(right)
        row.pack(fill="x")
        ttk.Label(row, text="Speaker", width=8).pack(side="left")
        self.speaker = tk.StringVar(self)
        self.speaker_box = ttk.Entry(row, textvariable=self.speaker)
        self.speaker_box.pack(side="left", fill="x", expand=True)
        self.text = tk.Text(right, wrap="word", width=40, height=text_height, undo=True)
        self.text.pack(fill="both", expand=True, pady=(4, 0))
        self.speaker.trace_add("write", lambda *_: self.write())
        # Late events of a page shown before must not write into this one.
        self.text.bind("<<Modified>>", lambda _event: self.write() if self.text.edit_modified() else None)
        self.fill()

    @property
    def pages(self) -> tuple:
        return self._pages

    def set(self, pages, select=0):
        self._pages = tuple(pages)
        self.fill(select)
        if self.changed is not None:
            self.changed()

    def fill(self, select=0):
        self.list.fill([(index, (index + 1, " ".join(text.split()) or "(empty)"), None)
                        for index, (text, _who) in enumerate(self._pages)], (select,))
        self.show()

    def select_page(self):
        if self.list.selected() != self.shown:
            self.show()

    def show(self):
        index = self.shown = self.list.selected()
        text, who = self._pages[index] if index is not None else ("", "")
        self.loading = True
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.edit_modified(False)
        self.speaker.set(who)
        for widget in (self.text, self.speaker_box):
            widget.configure(state="normal" if index is not None else "disabled")
        self.loading = False

    def write(self):
        index = self.list.selected()
        if self.loading or index is None:
            return
        self.text.edit_modified(False)
        pages = list(self._pages)
        pages[index] = self.text.get("1.0", "end-1c"), self.speaker.get()
        self._pages = tuple(pages)
        item = next(item for item, key in self.list.keys.items() if key == index)
        self.list.tree.item(item, values=(" ".join(pages[index][0].split()) or "(empty)",))
        if self.changed is not None:
            self.changed()

    def add(self):
        """A page after the selected one, with the same speaker."""
        index = self.list.selected()
        at = len(self._pages) if index is None else index + 1
        who = self._pages[index][1] if index is not None else ""
        self.set((*self._pages[:at], ("", who), *self._pages[at:]), at)
        self.text.focus_set()

    def remove(self):
        index = self.list.selected()
        if index is not None:
            self.set((page for at, page in enumerate(self._pages) if at != index), max(0, index - 1))

    def move(self, step):
        index, pages = self.list.selected(), list(self._pages)
        if index is not None and 0 <= index + step < len(pages):
            pages[index], pages[index + step] = pages[index + step], pages[index]
            self.set(pages, index + step)


class SoundField(ttk.Frame):
    """A song or a sound of the game by name, with Listen. ``problem(text)`` says what went wrong."""

    def __init__(self, parent, app, kind, value=0, none="(silence)", width=36, problem=None):
        super().__init__(parent)
        self.app, self.kind, self.problem = app, kind, problem
        namer = app.namer()
        self.files = sound_files(app.project.source, SOUND_BANKS[kind])
        self.choices = {none: 0, **{namer.label((kind, number)): number for number in self.files if number}}
        self.variable = tk.StringVar(self, value=next((text for text, number in self.choices.items() if number == value), str(value)))
        ttk.Combobox(self, textvariable=self.variable, values=tuple(self.choices), width=width).pack(side="left")
        ttk.Button(self, text="Listen", command=self.listen).pack(side="left", padx=4)
        if app.sound_player.can_stop:
            ttk.Button(self, text="Stop", command=app.sound_player.stop).pack(side="left")

    def get(self) -> int:
        from .map_dialogs import chosen
        return chosen(self.variable, self.choices, "Music" if self.kind == "song" else "Sound")

    def listen(self):
        try:
            path = self.files.get(self.get())
            if path is not None:
                self.app.sound_player.play(path)
        except (*FAILURES, subprocess.SubprocessError) as exc:
            if self.problem is not None:
                self.problem(str(exc))


class SpriteField(ttk.Frame):
    """How a character looks: its picture and Choose. ``value`` = (graphic, variant)."""

    SIDE = 96

    def __init__(self, parent, app, value):
        super().__init__(parent)
        self.app, self.value = app, value
        self.image = ttk.Label(self)
        self.image.pack(side="left")
        ttk.Button(self, text="Choose...", command=self.choose).pack(side="left", padx=8)
        self.show()

    def photo(self, value):
        image, _words = self.app.graphics.character(*value, *PLAIN_ANIMATION)
        return ImageTk.PhotoImage(fit_image(image, self.SIDE, self.SIDE), master=self)

    def show(self):
        try:
            self.picture = self.photo(self.value)
            self.image.configure(image=self.picture, text="")
        except FAILURES:
            self.picture = None
            self.image.configure(image="", text=f"Graphic {self.value[0]}:{self.value[1]}")

    def choose(self):
        found = set()
        for path in self.app.project.source.iterdir():
            match = re.fullmatch(r"fldchr(\d+)_(\d+)\.(?:png|dat)", path.name, re.IGNORECASE)
            if match and int(match[1]) < 32768 and int(match[2]) <= 255:
                found.add((int(match[1]), int(match[2])))
        choices = {annotation_label(self.app.project, f"sprite:{model}:{variant}", "Character graphic", f"{model}:{variant}"):
                   (model, variant) for model, variant in sorted(found)}
        top = self.winfo_toplevel()
        label = choose_label(top, "How the character looks", choices,
                             next((text for text, value in choices.items() if value == self.value), ""), self.photo)
        top.grab_set()
        if label is not None:
            self.value = choices[label]
            self.show()


def item_choices(app) -> dict:
    names = app.project.record_texts("items")
    return {label: ident for label, ident in named_choices(app, "items", 1, len(names) - 1).items() if names[ident][0]}


class GiftFields(ttk.Frame):
    """An item with its count, and gil."""

    def __init__(self, parent, app, gift=Gift()):
        super().__init__(parent)
        self.app, self.item = app, gift.item
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="Item", width=8).pack(side="left")
        self.name = tk.StringVar(self)
        ttk.Label(row, textvariable=self.name, width=26).pack(side="left")
        ttk.Button(row, text="Choose...", command=self.choose).pack(side="left", padx=4)
        ttk.Button(row, text="Nothing", command=lambda: self.set_item(0)).pack(side="left", padx=(0, 10))
        self.count = NumberField(row, "Count", 1, 99, lambda _value: None).pack()
        self.count.show(gift.count)
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(4, 0))
        self.gil = NumberField(row, "Gil", 0, 9_999_999, lambda _value: None, 10)
        self.gil.label.configure(width=8)
        self.gil.pack()
        self.gil.show(gift.gil)
        self.set_item(self.item)

    def set_item(self, ident):
        self.item = ident
        self.name.set(self.app.project.record_texts("items")[ident][0] if ident else "(nothing)")

    def choose(self):
        choices, top = item_choices(self.app), self.winfo_toplevel()
        label = choose_label(top, "Which item?", choices, next((text for text, ident in choices.items() if ident == self.item), ""))
        top.grab_set()
        if label is not None:
            self.set_item(choices[label])

    def get(self) -> Gift:
        self.count.commit()
        self.gil.commit()
        return Gift(self.item, self.count.value if self.item else 1, self.gil.value)
