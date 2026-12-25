"""The forms of the ready-made events: a few values each, then OK puts the event on the map.

``result`` is one of the classes of :mod:`ready_events`; :meth:`game_making.GameMaking.new_ready_event` applies it.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from . import ready_events as R
from .authoring import FAILURES, NumberField, RowList
from .catalogs import map_label
from .database import named_choices
from .destination_picker import CoordinatePicker, preview_map
from .doors import LEFT, RIGHT, UP
from .event_commands import DIRECTIONS
from .making_widgets import GiftFields, PagesEditor, SoundField, SpriteField, item_choices
from .map_dialogs import Dialog
from .pickers import choose_label
from .shops import MOST, TABLES
from .terrain_overlay import layer_cells, passage

TITLES = {False: ("Weaponsmith", "Armorer", "Sundries"), True: ("Spells",)}
UNCHANGED = "Afterwards it is an ordinary event: open it to change anything."


class ReadyEventForm(Dialog):
    """``at`` = (map key, x, y)."""

    OK = "Make the event"
    HINT = ""

    def __init__(self, parent, app, at):
        super().__init__(parent, app)
        self.at, self.group_number = at, app.project.maps[at[0]].group
        ttk.Label(self.outer, text=f"On tile {at[1]}, {at[2]} of {map_label(app, at[0])}. " + " ".join(filter(None, (self.HINT, UNCHANGED))),
                  wraplength=720, justify="left").pack(anchor="w", pady=(0, 8))
        self.build()
        self.unbind("<Return>")                    # Return belongs to the lists and the texts here

    def build(self):
        raise NotImplementedError

    def number(self, parent, label, low, high, value, width=8):
        row = self.row(parent)
        box = NumberField(row, label, low, high, lambda _value: None, width)
        box.label.configure(width=16)
        box.pack()
        box.show(value)
        return box

    def look(self, parent, value, facing=1):
        self.sprite = SpriteField(self.row(parent, "Looks like"), self.app, value)
        self.sprite.pack(side="left")
        if facing is not None:
            self.facing = self.pick(parent, "Faces", {text: number for number, text in DIRECTIONS}, facing)

    def pick(self, parent, label, options, value, width=30, text=None):
        """A list to choose one of ``options`` = {text: value} from; returns a function that gives the value."""
        text = text or tk.StringVar(self)
        text.set(next(name for name, number in options.items() if number == value))
        ttk.Combobox(self.row(parent, label), textvariable=text, values=tuple(options), state="readonly", width=width).pack(side="left")
        return lambda: options[text.get()]

    def pages(self, title, parent=None, height=4, pages=()):
        editor = PagesEditor(self.group(title, parent), pages, height=height, text_height=4)
        editor.pack(fill="both", expand=True)
        return editor

    def gift(self, title, parent=None):
        fields = GiftFields(self.group(title, parent), self.app)
        fields.pack(fill="x")
        return fields


class ChestForm(ReadyEventForm):
    TITLE, HINT = "Treasure chest", "It opens once; the switch for that is chosen by itself."

    def build(self):
        self.inside = self.gift("In the chest")

    def values(self):
        gift = self.inside.get()
        if not gift:
            raise ValueError("Choose what is in the chest: an item, gil, or both")
        return R.Chest(gift)


class InnForm(ReadyEventForm):
    TITLE = "Inn"
    HINT = "The innkeeper asks for the price; a night heals the party. Put a counter or a free tile in front."

    def build(self):
        self.price = self.number(self.outer, "Price of a night", 0, R.MOST_PRICE, 10)
        self.look(self.outer, R.Inn.sprite)
        self.bed = None
        row = self.row(self.outer, "Wakes up")
        self.bed_text = tk.StringVar(self)
        ttk.Label(row, textvariable=self.bed_text, width=30).pack(side="left")
        ttk.Button(row, text="Choose the bed...", command=self.choose_bed).pack(side="left", padx=4)
        ttk.Button(row, text="Where it stood", command=lambda: self.set_bed(None)).pack(side="left")
        self.side_name = tk.StringVar(self)
        self.side = self.pick(self.outer, "Gets up to the", {"Left": LEFT, "Right": RIGHT}, RIGHT, 10, self.side_name)
        self.set_bed(None)

    def set_bed(self, bed):
        self.bed = bed
        self.bed_text.set(f"in the bed at {bed[1]}, {bed[2]}" if bed else "where it stood")

    def choose_bed(self):
        m = self.project.map(self.at[0])
        picker = CoordinatePicker(self, preview_map(self.project, self.app.assets, m), "Choose the bed: its pillow",
                                  self.bed[1:] if self.bed else None)
        picker.grab_set()
        self.wait_window(picker)
        self.grab_set()
        if picker.result is None:
            return
        layer = m.info["spawn_layer"]
        found = R.way_out_of_bed(self.open_side(layer), *picker.result, self.side())
        if found is None:
            messagebox.showinfo("Bed", "The party cannot get up there. Choose the pillow of a bed with free floor beside it.", parent=self)
            return
        self.side_name.set("Left" if found[2] == LEFT else "Right")
        self.set_bed((layer, *found[:2]))

    def open_side(self, layer):
        """Whether one can step from a tile to the left or right, as the marks and tiles of the map say."""
        m = self.project.map(self.at[0])
        width, height = m.info["w"], m.info["h"]
        cells, _warnings = layer_cells(self.project, self.app.assets, m, layer)
        return lambda x, y, side: 0 <= x < width and 0 <= y < height and passage(cells, width, height, x, y, 2 if side == LEFT else 3) is not False

    def values(self):
        self.price.commit()
        if self.bed and not self.open_side(self.bed[0])(*self.bed[1:], self.side()):
            raise ValueError("The party cannot get up to that side; choose the other one or another bed")
        return R.Inn(self.price.value, self.sprite.value, self.facing(), self.bed, self.side())


class ShopForm(ReadyEventForm):
    TITLE = "Shop"
    HINT = "Prices belong to the items and spells (Database). Put a counter or a free tile in front of the clerk."

    def build(self):
        self.magic = tk.BooleanVar(self, value=False)
        row = self.row(self.outer, "Sells")
        for text, value in (("Weapons, armor and items", False), ("Spells", True)):
            ttk.Radiobutton(row, text=text, variable=self.magic, value=value, command=self.kind_changed).pack(side="left", padx=(0, 10))
        self.title_text = tk.StringVar(self, value=TITLES[False][-1])
        self.title_box = ttk.Combobox(self.row(self.outer, "Title"), textvariable=self.title_text, values=TITLES[False], width=30)
        self.title_box.pack(side="left")
        self.look(self.outer, R.Shop.sprite)
        frame = self.group("On sale")
        self.goods = ()
        self.list = RowList(frame, (("Name", 260), ("Price", 80), ("Description", 320)), height=8)
        self.list.pack(fill="both", expand=True)
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(6, 0))
        for text, command in (("Add...", self.add), ("Remove", self.remove), ("Up", lambda: self.move(-1)), ("Down", lambda: self.move(1))):
            ttk.Button(row, text=text, command=command).pack(side="left", padx=(0, 4))

    @property
    def table(self) -> str:
        return TABLES[int(self.magic.get())]

    def price(self, ident) -> int:
        from .database_fields import FIELDS
        at = next(i for i, field in enumerate(FIELDS[self.table]) if field.name == "price")
        return self.project.database_values(self.table, ident)[at]

    def kind_changed(self):
        titles = TITLES[self.magic.get()]
        self.title_box.configure(values=titles)
        self.title_text.set(titles[-1])
        self.goods = ()
        self.fill()

    def fill(self, select=None):
        texts = self.project.record_texts(self.table)
        self.list.fill([(ident, (texts[ident][0], self.price(ident), " ".join(texts[ident][1].split())), None)
                        for ident in self.goods], None if select is None else (select,))

    def add(self):
        if len(self.goods) >= MOST[int(self.magic.get())]:
            self.problem.set(f"This shop can sell {MOST[int(self.magic.get())]} different things at most")
            return
        texts = self.project.record_texts(self.table)
        every = named_choices(self.app, "magic", 1, 255) if self.magic.get() else item_choices(self.app)
        choices = {label: ident for label, ident in every.items() if ident not in self.goods and texts[ident][0]
                   and self.price(ident) > 0}
        label = choose_label(self, "Which spell?" if self.magic.get() else "Which item?", choices)
        self.grab_set()
        if label is not None:
            at = self.goods.index(self.list.selected()) + 1 if self.list.selected() in self.goods else len(self.goods)
            self.goods = (*self.goods[:at], choices[label], *self.goods[at:])
            self.fill(choices[label])

    def remove(self):
        self.goods = tuple(ident for ident in self.goods if ident != self.list.selected())
        self.fill()

    def move(self, step):
        ident, goods = self.list.selected(), list(self.goods)
        if ident in goods and 0 <= goods.index(ident) + step < len(goods):
            at = goods.index(ident)
            goods[at], goods[at + step] = goods[at + step], goods[at]
            self.goods = tuple(goods)
            self.fill(ident)

    def values(self):
        if not self.goods:
            raise ValueError("Add something to sell")
        if not self.title_text.get().strip():
            raise ValueError("The shop needs a title")
        return R.Shop(self.goods, self.magic.get(), self.title_text.get().strip(), self.sprite.value, self.facing())


class VillagerForm(ReadyEventForm):
    TITLE = "Character who talks"
    SAME, GIVES, SWITCH = range(3)

    def build(self):
        top = ttk.Frame(self.outer)
        top.pack(fill="x")
        left, right = ttk.Frame(top), ttk.Frame(top)
        left.pack(side="left", fill="x")
        right.pack(side="left", fill="x", padx=(20, 0), anchor="n")
        self.look(left, R.Villager.sprite)
        self.movement = self.pick(right, "Moves", {"Stands still": R.STANDS, "Walks about": R.STROLLS}, R.STANDS, 16)
        self.lines = self.pages("Says", pages=(("", ""),))
        self.kind = tk.IntVar(self, value=self.SAME)
        row = self.row(self.outer, "And then")
        for text, value in (("says the same again", self.SAME), ("gives something, once", self.GIVES),
                            ("says something else when a switch is on", self.SWITCH)):
            ttk.Radiobutton(row, text=text, variable=self.kind, value=value, command=self.show_more).pack(side="left", padx=(0, 10))
        self.more = ttk.Frame(self.outer)
        self.more.pack(fill="both", expand=True)
        self.gifts = GiftFields(self.more, self.app)
        self.switch, self.switch_row = None, self.row(self.more, "Switch")
        self.switch_text = tk.StringVar(self, value="(not chosen)")
        ttk.Label(self.switch_row, textvariable=self.switch_text, width=46).pack(side="left")
        ttk.Button(self.switch_row, text="Choose...", command=self.choose_switch).pack(side="left", padx=4)
        self.later_words = tk.StringVar(self)
        self.later_label = ttk.Label(self.more, textvariable=self.later_words)
        self.later = PagesEditor(self.more, height=3, text_height=3)
        self.show_more()

    def show_more(self):
        kind = self.kind.get()
        for widget in (self.gifts, self.switch_row, self.later_label, self.later):
            widget.pack_forget()
        if kind == self.GIVES:
            self.gifts.pack(fill="x", pady=4)
        if kind == self.SWITCH:
            self.switch_row.pack(fill="x", pady=4)
        if kind != self.SAME:
            self.later_words.set("Says after the gift (without a page: the same as before)" if kind == self.GIVES
                                 else "Says instead when the switch is on")
            self.later_label.pack(anchor="w")
            self.later.pack(fill="both", expand=True)

    def choose_switch(self):
        found = choose_switch(self, self.app, self.switch)
        if found is not None:
            self.switch = found
            self.switch_text.set(self.app.namer().label(("switch", *found)))

    def values(self):
        lines, kind = self.lines.pages, self.kind.get()
        if not lines:
            raise ValueError("Add a page with what the character says")
        R.check_lines(lines, "Says")
        gift = self.gifts.get() if kind == self.GIVES else R.Gift()
        if kind == self.GIVES and not gift:
            raise ValueError("Choose what the character gives")
        if kind == self.SWITCH and self.switch is None:
            raise ValueError("Choose the switch")
        later = self.later.pages if kind != self.SAME else ()
        if kind == self.SWITCH and not later:
            raise ValueError("Add a page with what the character says when the switch is on")
        R.check_lines(later, "Says later")
        return R.Villager(lines, self.sprite.value, self.facing(), self.movement(), gift, later,
                          self.switch if kind == self.SWITCH else None)


class LookForm(ReadyEventForm):
    TITLE = "Something to read or look at"
    HINT = "A sign, a book, a well: the party stands before it and presses the button."

    def build(self):
        self.lines = self.pages("Text", pages=(("", ""),))
        self.blocks = tk.BooleanVar(self, value=True)
        ttk.Checkbutton(self.outer, text="Blocks the way", variable=self.blocks).pack(anchor="w")

    def values(self):
        if not self.lines.pages:
            raise ValueError("Add a page with the text")
        R.check_lines(self.lines.pages, "Text")
        return R.Look(self.lines.pages, self.blocks.get())


class RestForm(ReadyEventForm):
    TITLE, HINT = "Resting place", "Asks, then heals the party for free: a campfire, a spring, a friend's house."

    def build(self):
        self.question, self.after_text = tk.StringVar(self, value=R.Rest.question), tk.StringVar(self, value=R.Rest.after)
        ttk.Entry(self.row(self.outer, "Question"), textvariable=self.question, width=60).pack(side="left", fill="x", expand=True)
        ttk.Entry(self.row(self.outer, "Afterwards"), textvariable=self.after_text, width=60).pack(side="left", fill="x", expand=True)
        self.visible = tk.BooleanVar(self, value=False)
        ttk.Checkbutton(self.outer, text="Has a picture of its own (otherwise the tiles of the map show it)", variable=self.visible).pack(
            anchor="w", pady=4)
        self.look(self.outer, (86, 0), None)

    def values(self):
        if not self.question.get().strip():
            raise ValueError("Write the question")
        return R.Rest(self.question.get().strip(), self.after_text.get().strip(), self.sprite.value if self.visible.get() else None)


class BossForm(ReadyEventForm):
    TITLE = "Boss battle"
    HINT = "It talks, then fights, and is gone afterwards. New battles are made in Tools, Battles."

    def build(self):
        self.look(self.outer, R.Boss.sprite)
        self.battle = None
        row = self.row(self.outer, "Battle")
        self.battle_text = tk.StringVar(self, value="(not chosen)")
        ttk.Label(row, textvariable=self.battle_text, width=46).pack(side="left")
        ttk.Button(row, text="Choose...", command=self.choose_battle).pack(side="left", padx=4)
        self.song = SoundField(self.row(self.outer, "Battle music"), self.app, "song", R.Boss.song, problem=self.problem.set)
        self.song.pack(side="left")
        self.before, self.after_lines = self.pages("Before the battle", height=3), self.pages("After the battle", height=3)
        self.gifts = self.gift("The party receives")

    def choose_battle(self):
        from .battle_editor import choose_battle
        try:
            found = choose_battle(self, self.app, self.group_number, self.battle)
        except FAILURES as exc:
            self.problem.set(str(exc))
            found = None
        self.grab_set()
        if found is not None:
            self.battle = found[1]
            self.battle_text.set(self.app.namer().label(("formation", *found)))

    def values(self):
        if self.battle is None:
            raise ValueError("Choose the battle")
        R.check_lines(self.before.pages, "Before the battle")
        R.check_lines(self.after_lines.pages, "After the battle")
        return R.Boss(self.battle, self.before.pages, self.sprite.value, self.facing(), self.song.get(), None,
                      self.after_lines.pages, self.gifts.get())


class SceneForm(ReadyEventForm):
    TITLE = "Scene on arrival"
    HINT = "It starts by itself, once, when the party comes to this map. Its tile does not matter."

    def build(self):
        row = self.row(self.outer)
        self.steps = NumberField(row, "The party walks", 0, R.MOST_STEPS, lambda _value: None, 4)
        self.steps.label.configure(width=16)
        self.steps.pack()
        self.steps.show(0)
        ttk.Label(row, text="steps").pack(side="left")
        directions = {text: number for number, text in DIRECTIONS}
        self.direction = tk.StringVar(self, value=dict(DIRECTIONS)[UP])
        ttk.Combobox(row, textvariable=self.direction, values=tuple(directions), state="readonly", width=8).pack(side="left", padx=6)
        self.directions = directions
        self.lines = self.pages("Then this is said", height=5)
        self.song = SoundField(self.row(self.outer, "Music"), self.app, "song", 0, "(that of the map)", problem=self.problem.set)
        self.song.pack(side="left")
        self.gifts = self.gift("The party receives")
        self.the_end = tk.BooleanVar(self, value=False)
        ttk.Checkbutton(self.outer, text="The game ends here: fade out and back to the title screen", variable=self.the_end).pack(anchor="w")

    def values(self):
        self.steps.commit()
        R.check_lines(self.lines.pages, "Text")
        scene = R.Scene(self.lines.pages, self.steps.value, self.directions[self.direction.get()], self.song.get(), self.gifts.get(),
                        self.the_end.get())
        if not (scene.lines or scene.steps or scene.gift or scene.the_end):
            raise ValueError("Nothing happens in this scene yet")
        return scene


def choose_switch(parent, app, current=None):
    """(bank, number) of a saved switch, those with names first, or None."""
    namer = app.namer()
    every = [target for target in namer.every("switch") if target[1] in (1, 3)]
    every.sort(key=lambda target: (not namer.name(target), target))
    choices = {namer.label(target): target[1:] for target in every}
    label = choose_label(parent, "Which switch?", choices, next((text for text, value in choices.items() if value == current), ""))
    parent.grab_set()
    return choices[label] if label is not None else None


FORMS = (("Treasure chest", ChestForm), ("Character who talks", VillagerForm), ("Something to read or look at", LookForm),
         ("Shop", ShopForm), ("Inn", InnForm), ("Resting place", RestForm), ("Boss battle", BossForm), ("Scene on arrival", SceneForm))
