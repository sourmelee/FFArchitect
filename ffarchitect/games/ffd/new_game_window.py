"""The "New game" window: first map, party, items, jobs and opening text of a game of one's own.

It holds a draft; :meth:`game_making.GameMaking.edit_new_game` applies it as one undo step.
"""
from __future__ import annotations

import subprocess
import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk

from . import new_game as N
from .authoring import FAILURES, NumberField, RowList
from .catalogs import map_label
from .database import named_choices
from .event_commands import DIRECTIONS
from .map_dialogs import Dialog, ask_destination, chosen, whole
from .naming import SOUND_BANKS, sound_files
from .pickers import choose_label

PARTS = ("Right hand", "Left hand", "Head", "Body", "Accessory")
ROWS = ("Front", "Back")
NOTHING = "(nothing)"
FIRST_LINES = {
    N.ORIGINAL: "New Game starts the story of Final Fantasy Dimensions now. With OK it starts your game instead.",
    N.OWN: "New Game starts your game with these values.",
    N.CHANGED: "The first event of New Game was changed by hand. OK replaces its commands with the start chosen here.",
}


class NewGameWindow(Dialog):
    """``result`` = (NewGame or None for the game's own start, {character: new name})."""

    TITLE, OK = "New game", "OK"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.geometry("980x680")
        self.minsize(760, 560)
        self.state, setup = N.read_new_game(self.project)
        self.setup = setup or self.first_setup()
        self.wardrobe = N.Wardrobe(self.project)
        self.names, self.at, self.loading = {}, 0, False
        ttk.Label(self.outer, text=FIRST_LINES[self.state], wraplength=840, justify="left").pack(anchor="w", pady=(0, 8))
        self.tabs = ttk.Notebook(self.outer)
        self.tabs.pack(fill="both", expand=True)
        for title, build in (("Start", self.build_start), ("Party", self.build_party), ("Gil and items", self.build_items),
                             ("Jobs", self.build_jobs), ("Opening text", self.build_opening)):
            page = ttk.Frame(self.tabs, padding=10)
            self.tabs.add(page, text=title)
            build(page)
        if self.state != N.ORIGINAL:
            ttk.Button(self.ok.master, text="The game's own start...", command=self.give_back).pack(side="left")
        self.fill_party()
        self.fill_items()
        self.fill_pages()
        self.unbind("<Return>")                    # Return belongs to the lists and the text here

    def first_setup(self) -> N.NewGame:
        """The leader of the game's own start, as the files have the character."""
        current = self.app.current.ref if self.app.current else None
        key = current.key if current is not None and current.group == 0 and self.project.is_new_map(current.key) else ""
        start = self.project.map_properties(self.project.map(key))["start"] if key else (0, 0, 0, N.DOWN)
        return N.NewGame(key, *start[1:], (replace(N.start_values(self.project, 0), level=1),), jobs=())

    # ---- where it starts ------------------------------------------------------------
    def build_start(self, page):
        row = self.row(page, "First map")
        self.place = tk.StringVar(self)
        ttk.Label(row, textvariable=self.place, width=52).pack(side="left")
        ttk.Button(row, text="Choose the tile...", command=self.choose_place).pack(side="left", padx=4)
        ttk.Button(row, text="New map...", command=self.new_map).pack(side="left")
        self.facings = {text: number for number, text in DIRECTIONS}
        self.facing = tk.StringVar(self, value=dict(DIRECTIONS)[self.setup.facing])
        ttk.Combobox(self.row(page, "The party faces"), textvariable=self.facing, values=tuple(self.facings),
                     state="readonly", width=10).pack(side="left")
        ttk.Label(page, wraplength=820, justify="left", text=(
            "The first map belongs to the first chapter, where New Game always starts. An opening scene on that map is an "
            "event that starts by itself; right-click the map and choose Ready-made event, Arrival scene.\n\n"
            "Try it out with Game, Test play, From New Game.")).pack(anchor="w", pady=(16, 0))
        self.show_place()

    def show_place(self):
        self.place.set(f"{map_label(self.app, self.setup.key)}, tile {self.setup.x}, {self.setup.y}" if self.setup.key
                       else "(not chosen)")

    def choose_place(self):
        try:
            found = ask_destination(self.app, 0)
        except FAILURES as exc:
            self.problem.set(str(exc))
            found = None
        self.grab_set()
        if found is not None:
            self.setup = replace(self.setup, key=found[0], x=found[1], y=found[2])
            self.show_place()

    def new_map(self):
        near = next(key for key, ref in self.project.maps.items() if ref.group == 0 and ref.map_id not in (0, 10000))
        key = self.app.new_map(self.setup.key or near)
        self.grab_set()
        if key is not None:
            start = self.project.map_properties(self.project.map(key))["start"]
            self.setup = replace(self.setup, key=key, x=start[1], y=start[2])
            self.show_place()

    # ---- the party ------------------------------------------------------------------
    def build_party(self, page):
        left = ttk.Frame(page)
        left.pack(side="left", fill="y", padx=(0, 12))
        self.members = RowList(left, (("Character", 150), ("Job", 90), ("Level", 45)), self.select_member, height=9)
        self.members.pack(fill="both", expand=True)
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(6, 0))
        self.party_buttons = {}
        for key, text, command in (("add", "Add...", self.add_member), ("remove", "Remove", self.remove_member),
                                   ("up", "Up", lambda: self.move_member(-1)), ("down", "Down", lambda: self.move_member(1))):
            self.party_buttons[key] = ttk.Button(buttons, text=text, command=command, width=8)
            self.party_buttons[key].pack(side="left", padx=(0, 4))
        ttk.Label(left, text="The first one leads the party.", wraplength=330).pack(anchor="w", pady=(6, 0))
        form = ttk.Frame(page)
        form.pack(side="left", fill="both", expand=True)
        self.name = tk.StringVar(self)
        ttk.Entry(self.row(form, "Name"), textvariable=self.name, width=24).pack(side="left")
        self.name.trace_add("write", lambda *_: self.rename())
        self.job_names = {label: ident for label, ident in named_choices(self.app, "jobs", N.JOBLESS, N.LAST_JOB).items()
                          if ident <= 18}
        self.job = tk.StringVar(self)
        ttk.Combobox(self.row(form, "Job"), textvariable=self.job, values=tuple(self.job_names), state="readonly",
                     width=26).pack(side="left")
        self.job.trace_add("write", lambda *_: self.change_job())
        row = self.row(form)
        self.level = NumberField(row, "Level", 1, N.MOST_LEVEL, lambda value: self.change_member(level=value))
        self.level.label.configure(width=16)
        self.level.pack()
        self.line = tk.StringVar(self)
        ttk.Label(row, text="Row").pack(side="left")
        ttk.Combobox(row, textvariable=self.line, values=ROWS, state="readonly", width=8).pack(side="left", padx=4)
        self.line.trace_add("write", lambda *_: self.loading or self.change_member(back=self.line.get() == ROWS[1]))
        gear = ttk.LabelFrame(form, text="Equipment", padding=6)
        gear.pack(fill="x", pady=8)
        self.gear = []
        for slot, part in enumerate(PARTS):
            row, text = self.row(gear, part, 14), tk.StringVar(self)
            ttk.Label(row, textvariable=text, width=22).pack(side="left")
            ttk.Button(row, text="Choose...", command=lambda slot=slot: self.choose_gear(slot)).pack(side="left", padx=4)
            ttk.Button(row, text="Nothing", command=lambda slot=slot: self.wear(slot, 0)).pack(side="left")
            self.gear.append(text)
        spells = ttk.LabelFrame(form, text="Knows these spells from the start", padding=6)
        spells.pack(fill="both", expand=True)
        buttons = ttk.Frame(spells)
        buttons.pack(side="right", fill="y", padx=(6, 0))
        ttk.Button(buttons, text="Add...", command=self.add_spell).pack(fill="x")
        ttk.Button(buttons, text="Remove", command=self.remove_spell).pack(fill="x", pady=4)
        self.spells = RowList(spells, (("Spell", 220),), height=4)
        self.spells.pack(side="left", fill="both", expand=True)

    @property
    def member(self) -> N.Member | None:
        return self.setup.party[self.at] if 0 <= self.at < len(self.setup.party) else None

    def character_name(self, ident) -> str:
        return self.names.get(ident) or self.project.record_text("characters", ident)[0] or f"Character {ident}"

    def name_of(self, table, ident) -> str:
        return self.project.record_texts(table)[ident][0] or f"{table} {ident}"

    def fill_party(self):
        rows = [(index, (self.character_name(member.character), self.name_of("jobs", member.job), member.level), None)
                for index, member in enumerate(self.setup.party)]
        self.loading = True
        self.members.fill(rows, (self.at,))
        self.loading = False
        self.show_member()

    def select_member(self):
        index = self.members.selected()
        if not self.loading and index is not None and index != self.at:
            self.at = index
            self.show_member()

    def show_member(self):
        member, count = self.member, len(self.setup.party)
        for key, on in (("add", count < N.MOST_MEMBERS), ("remove", count > 1), ("up", self.at > 0), ("down", self.at < count - 1)):
            self.party_buttons[key].configure(state="normal" if on else "disabled")
        self.loading = True
        self.name.set(self.character_name(member.character))
        self.job.set(next((label for label, ident in self.job_names.items() if ident == member.job), ""))
        self.level.show(member.level)
        self.line.set(ROWS[member.back])
        for slot, text in enumerate(self.gear):
            item = member.equipment[slot]
            note = "" if not item or self.wardrobe.fits(item, member.job, slot) else "  (not for this job)"
            text.set((self.name_of("items", item) if item else NOTHING) + note)
        anyway = [spell for spell in N.known_spells(self.project, member.character) 
                  if spell and spell not in member.spells]
        self.spells.fill([(spell, (self.name_of("magic", spell),), None) for spell in member.spells]
                         + [(-spell, (f"{self.name_of('magic', spell)} (knows it anyway)",), None) for spell in anyway])
        self.loading = False

    def change_member(self, **values):
        party = list(self.setup.party)
        party[self.at] = replace(party[self.at], **values)
        self.setup = replace(self.setup, party=tuple(party))
        self.fill_party()

    def rename(self):
        if not self.loading:
            self.names[self.member.character] = self.name.get()
            item = next(item for item, key in self.members.keys.items() if key == self.at)
            self.members.tree.item(item, text=self.name.get())

    def change_job(self):
        if self.loading or self.job.get() not in self.job_names:
            return
        job, member = self.job_names[self.job.get()], self.member
        gear = tuple(item if self.wardrobe.fits(item, job, slot) else 0 for slot, item in enumerate(member.equipment))
        lost = [self.name_of("items", item) for item, kept in zip(member.equipment, gear) if item and not kept]
        self.problem.set(f"{self.character_name(member.character)} cannot use {', '.join(lost)} with this job and takes "
                         f"{'it' if len(lost) == 1 else 'them'} off." if lost else "")
        self.change_member(job=job, equipment=gear)

    def add_member(self):
        inside = {member.character for member in self.setup.party}
        choices = {}
        for ident in range(len(self.project.record_texts("characters"))):
            if ident not in inside:
                choices[f"{self.character_name(ident)} [{ident}]"] = ident
        label = choose_label(self, "Who joins the party?", choices)
        self.grab_set()
        if label is not None:
            self.at = len(self.setup.party)
            level = self.setup.party[0].level
            self.setup = replace(self.setup, party=(*self.setup.party, replace(
                N.start_values(self.project, choices[label]), level=level)))
            self.fill_party()

    def remove_member(self):
        party = [member for index, member in enumerate(self.setup.party) if index != self.at]
        self.setup, self.at = replace(self.setup, party=tuple(party)), max(0, self.at - 1)
        self.fill_party()

    def move_member(self, step):
        party = list(self.setup.party)
        party[self.at], party[self.at + step] = party[self.at + step], party[self.at]
        self.setup, self.at = replace(self.setup, party=tuple(party)), self.at + step
        self.fill_party()

    def choose_gear(self, slot):
        fitting = self.wardrobe.of(self.member.job, slot)
        texts = self.project.record_texts("items")
        choices = {f"{texts[item][0]} [{item}]  {' '.join(texts[item][1].split())}": item for item in fitting if texts[item][0]}
        current = next((label for label, item in choices.items() if item == self.member.equipment[slot]), "")
        label = choose_label(self, f"{PARTS[slot]} of {self.character_name(self.member.character)}", choices, current)
        self.grab_set()
        if label is not None:
            self.wear(slot, choices[label])

    def wear(self, slot, item):
        gear = list(self.member.equipment)
        gear[slot] = item
        self.change_member(equipment=tuple(gear))
        self.problem.set(self.wardrobe.problem(self.member))

    def add_spell(self):
        known = {*self.member.spells, *N.known_spells(self.project, self.member.character)}
        choices = {label: ident for label, ident in named_choices(self.app, "magic", 1, 255).items()
                   if ident not in known and self.project.record_texts("magic")[ident][0]}
        label = choose_label(self, "Which spell?", choices)
        self.grab_set()
        if label is not None:
            self.change_member(spells=(*self.member.spells, choices[label]))

    def remove_spell(self):
        spell = self.spells.selected()
        if spell is not None and spell > 0:
            self.change_member(spells=tuple(other for other in self.member.spells if other != spell))

    # ---- gil and items ----------------------------------------------------------------
    def build_items(self, page):
        self.gil = NumberField(self.row(page), "Gil", 0, N.MOST_GIL,
                               lambda value: setattr(self, "setup", replace(self.setup, gil=value)), 12).pack()
        self.gil.show(self.setup.gil)
        self.items = RowList(page, (("Item", 260), ("Count", 60), ("Description", 420)), self.select_item, height=12)
        self.items.pack(fill="both", expand=True, pady=6)
        row = ttk.Frame(page)
        row.pack(fill="x")
        ttk.Button(row, text="Add...", command=self.add_start_item).pack(side="left")
        ttk.Button(row, text="Remove", command=self.remove_start_item).pack(side="left", padx=6)
        self.count = NumberField(row, "Count", 1, N.MOST_COUNT, self.change_count).pack()

    def fill_items(self, select=None):
        texts = self.project.record_texts("items")
        self.items.fill([(item, (texts[item][0], count, " ".join(texts[item][1].split())), None)
                         for item, count in self.setup.items], None if select is None else (select,))
        self.select_item()

    def select_item(self):
        item = self.items.selected()
        self.count.show(dict(self.setup.items).get(item))

    def add_start_item(self):
        inside = dict(self.setup.items)
        choices = {label: ident for label, ident in named_choices(self.app, "items", 1, 639).items()
                   if ident not in inside and self.project.record_texts("items")[ident][0]}
        label = choose_label(self, "Which item?", choices)
        self.grab_set()
        if label is not None:
            self.setup = replace(self.setup, items=(*self.setup.items, (choices[label], 1)))
            self.fill_items(choices[label])

    def remove_start_item(self):
        item = self.items.selected()
        self.setup = replace(self.setup, items=tuple(pair for pair in self.setup.items if pair[0] != item))
        self.fill_items()

    def change_count(self, value):
        item = self.items.selected()
        self.setup = replace(self.setup, items=tuple((other, value if other == item else count)
                                                     for other, count in self.setup.items))
        self.fill_items(item)

    # ---- jobs --------------------------------------------------------------------------
    def build_jobs(self, page):
        ttk.Label(page, wraplength=820, justify="left", text=(
            "Jobs the player can choose from the start, besides the jobs of the party. Others can be given later with the "
            "command Learn or forget job.")).pack(anchor="w", pady=(0, 8))
        grid = ttk.Frame(page)
        grid.pack(anchor="w")
        self.open_jobs = {}
        for index, (label, ident) in enumerate((label, ident) for label, ident in self.job_names.items() if ident != N.JOBLESS):
            self.open_jobs[ident] = tk.BooleanVar(self, value=ident in self.setup.jobs)
            ttk.Checkbutton(grid, text=label, variable=self.open_jobs[ident]).grid(row=index // 3, column=index % 3, sticky="w",
                                                                                   padx=(0, 24), pady=2)

    # ---- the opening text ------------------------------------------------------------------
    def build_opening(self, page):
        ttk.Label(page, wraplength=820, justify="left", text=(
            "Shown on a black screen before the first map, page by page. Without a page the game starts on the map at once."
            )).pack(anchor="w", pady=(0, 6))
        body = ttk.Frame(page)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.pages = RowList(left, (("Page", 50), ("Text", 280)), self.select_page, height=10)
        self.pages.pack(fill="both", expand=True)
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(6, 0))
        for text, command in (("Add a page", self.add_page), ("Remove", self.remove_page), ("Up", lambda: self.move_page(-1)),
                              ("Down", lambda: self.move_page(1))):
            ttk.Button(buttons, text=text, command=command).pack(side="left", padx=(0, 4))
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self.speaker = tk.StringVar(self)
        self.speaker_box = ttk.Entry(self.row(right, "Speaker", 8), textvariable=self.speaker)
        self.speaker_box.pack(side="left", fill="x", expand=True)
        self.text = tk.Text(right, wrap="word", width=40, height=7, undo=True)
        self.text.pack(fill="both", expand=True, pady=(4, 0))
        self.speaker.trace_add("write", lambda *_: self.write_page())
        self.text.bind("<<Modified>>", lambda _event: self.write_page() if self.text.edit_modified() else None)
        namer = self.app.namer()
        self.songs = {"(silence)": 0, **{namer.label(("song", number)): number for number
                                         in sound_files(self.project.source, SOUND_BANKS["song"]) if number}}
        self.song = tk.StringVar(self, value=next((text for text, number in self.songs.items() if number == self.setup.song),
                                                  str(self.setup.song)))
        row = self.row(page, "Music", 8)
        ttk.Combobox(row, textvariable=self.song, values=tuple(self.songs), width=36).pack(side="left")
        ttk.Button(row, text="Listen", command=self.listen).pack(side="left", padx=4)
        if self.app.sound_player.can_stop:
            ttk.Button(row, text="Stop", command=self.app.sound_player.stop).pack(side="left")

    def fill_pages(self, select=0):
        rows = [(index, (index + 1, " ".join(text.split()) or "(empty)"), None) for index, (text, _who)
                in enumerate(self.setup.opening)]
        self.pages.fill(rows, (select,))
        self.show_page()

    def select_page(self):
        if self.pages.selected() != self.shown_page:
            self.show_page()

    def show_page(self):
        index = self.shown_page = self.pages.selected()
        text, who = self.setup.opening[index] if index is not None else ("", "")
        self.loading = True
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.edit_modified(False)
        self.speaker.set(who)
        for widget in (self.text, self.speaker_box):
            widget.configure(state="normal" if index is not None else "disabled")
        self.loading = False

    def write_page(self):
        index = self.pages.selected()
        if self.loading or index is None:
            return
        self.text.edit_modified(False)
        opening = list(self.setup.opening)
        opening[index] = self.text.get("1.0", "end-1c"), self.speaker.get()
        self.setup = replace(self.setup, opening=tuple(opening))
        item = next(item for item, key in self.pages.keys.items() if key == index)
        self.pages.tree.item(item, values=(" ".join(opening[index][0].split()) or "(empty)",))

    def add_page(self):
        index = self.pages.selected()
        at = len(self.setup.opening) if index is None else index + 1
        self.setup = replace(self.setup, opening=(*self.setup.opening[:at], ("", ""), *self.setup.opening[at:]))
        self.fill_pages(at)
        self.text.focus_set()

    def remove_page(self):
        index = self.pages.selected()
        if index is not None:
            self.setup = replace(self.setup, opening=tuple(page for at, page in enumerate(self.setup.opening) if at != index))
            self.fill_pages(max(0, index - 1))

    def move_page(self, step):
        index, opening = self.pages.selected(), list(self.setup.opening)
        if index is not None and 0 <= index + step < len(opening):
            opening[index], opening[index + step] = opening[index + step], opening[index]
            self.setup = replace(self.setup, opening=tuple(opening))
            self.fill_pages(index + step)

    def listen(self):
        try:
            number = chosen(self.song, self.songs, "Music")
            path = sound_files(self.project.source, SOUND_BANKS["song"]).get(number)
            if path is not None:
                self.app.sound_player.play(path)
        except (*FAILURES, subprocess.SubprocessError) as exc:
            self.problem.set(str(exc))

    # ---- the answer --------------------------------------------------------------------------
    def give_back(self):
        if messagebox.askokcancel(self.TITLE, "New Game starts the story of Final Fantasy Dimensions again, and this start is "
                                  "forgotten. Your maps, events and records stay.", parent=self):
            self.result = None, {}
            self.destroy()

    def values(self):
        for field in (self.level, self.gil, self.count):
            field.commit()
        setup = replace(self.setup, facing=chosen(self.facing, self.facings, "Facing"),
                        jobs=tuple(ident for ident, on in self.open_jobs.items() if on.get()
                                   and ident not in {member.job for member in self.setup.party}),
                        song=chosen(self.song, self.songs, "Music") if self.setup.opening else 0)
        N.check(self.project, setup)
        names = {ident: " ".join(name.split()) for ident, name in self.names.items()
                 if " ".join(name.split()) != self.project.record_text("characters", ident)[0]}
        if not all(names.values()):
            raise ValueError("A character needs a name")
        return setup, names

    def destroy(self):
        self.app.sound_player.stop()
        super().destroy()
