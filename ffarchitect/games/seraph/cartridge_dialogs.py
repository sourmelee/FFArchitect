"""Field forms for the FFKeymaker cartridge editor."""
import tkinter as tk
from tkinter import simpledialog, ttk

from PIL import ImageTk

from .cartridge_field import WALLS
from .cartridge_map import palette

DIRECTIONS = ("Up", "Down", "Left", "Right")


class FieldDialog(simpledialog.Dialog):
    def __init__(self, parent, title, index=None):
        self.land, self.draft = parent.land, parent.draft
        self.index = index
        self.changed = False
        super().__init__(parent, title)

    def form(self, frame, fields):
        for row, (label, widget) in enumerate(fields):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=5, pady=3)
            widget.grid(row=row, column=1, sticky="ew", padx=5, pady=3)
        self.problem = ttk.Label(frame, wraplength=360)
        self.problem.grid(row=len(fields), columnspan=2, sticky="w", pady=4)
        return fields[0][1]

    def entry(self, frame, value):
        widget = ttk.Entry(frame, width=22)
        widget.insert(0, str(value))
        return widget

    def validate(self):
        try:
            self.changed = self.apply_edit()
        except ValueError as exc:
            self.problem.config(text=str(exc))
            return False
        return True


class SquareDialog(FieldDialog):
    def body(self, frame):
        self.x, self.y = self.parent.x, self.parent.y
        self.layer = ttk.Combobox(frame, values=[f"Layer {n+1}" for n in range(self.land.layers)],
                                  state="readonly")
        self.layer.current(0)
        self.layer.bind("<<ComboboxSelected>>", self.select_layer)
        self.wall = ttk.Combobox(frame, values=list(WALLS.values()), state="readonly")
        self.original_wall = self.land.walls[self.land.cell(self.x, self.y)]
        self.wall.set(WALLS.get(self.original_wall, "Keep existing"))
        self.canvas = tk.Canvas(frame, width=384, height=256, highlightthickness=0, bg="#354354")
        self.canvas.bind("<Button-1>", self.pick)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.grid(row=0, columnspan=2)
        buttons = ttk.Frame(frame)
        ttk.Button(buttons, text="Previous", command=lambda: self.page(-1)).pack(side="left")
        self.caption = ttk.Label(buttons)
        self.caption.pack(side="left", expand=True)
        ttk.Button(buttons, text="Next", command=lambda: self.page(1)).pack(side="right")
        buttons.grid(row=1, columnspan=2, sticky="ew", pady=5)
        options = ttk.Frame(frame)
        options.grid(row=2, columnspan=2, sticky="ew")
        self.number = self.entry(options, 0)
        self.width = self.entry(options, 1)
        self.height = self.entry(options, 1)
        self.paint_tiles = tk.BooleanVar(self, True)
        self.paint_walls = tk.BooleanVar(self, False)
        self.wall.bind("<<ComboboxSelected>>", lambda event: self.paint_walls.set(True))
        self.form(options, [("Layer", self.layer), ("Square (0 clears)", self.number),
                            ("Movement", self.wall), ("Width to right", self.width), ("Height down", self.height),
                            ("Apply", ttk.Checkbutton(options, text="Tiles", variable=self.paint_tiles)),
                            ("", ttk.Checkbutton(options, text="Movement", variable=self.paint_walls))])
        self.select_layer()
        return self.number

    def select_layer(self, event=None):
        self.original = self.land.square(self.layer.current(), self.x, self.y)
        self.selected = self.original
        self.number.delete(0, "end")
        self.number.insert(0, str(self.selected))
        self.page(0)

    def page(self, offset):
        base = self.first if offset else self.selected//96*96
        self.first = max(0, min((self.land.squares-1)//96*96, base+offset*96))
        self.photo = ImageTk.PhotoImage(palette(self.land, self.first), master=self)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.highlight()

    def highlight(self):
        self.canvas.delete("selection")
        position = self.selected-self.first
        if 0 <= position < 96:
            x, y = position%12*32, position//12*32
            self.canvas.create_rectangle(x+1, y+1, x+31, y+31, outline="white", width=2, tags="selection")
        self.caption.config(text=f"{self.first}–{min(self.land.squares-1, self.first+95)}")

    def hover(self, event):
        number = self.first + event.y//32*12 + event.x//32
        if number < self.land.squares:
            self.caption.config(text=f"Square {number}")

    def pick(self, event):
        number = self.first + event.y//32*12 + event.x//32
        if number < self.land.squares:
            self.selected = number
            self.number.delete(0, "end")
            self.number.insert(0, str(number))
            self.highlight()

    def apply_edit(self):
        value = int(self.number.get()) if self.paint_tiles.get() else None
        wall = next((k for k, label in WALLS.items() if label == self.wall.get()), None)
        if not self.paint_walls.get():
            wall = None
        return self.draft.paint(self.land.number, self.x, self.y, self.layer.current(),
                                value, wall, int(self.width.get()), int(self.height.get()))


class PersonDialog(FieldDialog):
    def body(self, frame):
        person = self.land.person(self.index)
        self.x, self.y = self.entry(frame, person.x), self.entry(frame, person.y)
        self.facing = ttk.Combobox(frame, values=DIRECTIONS, state="readonly")
        self.facing.current(person.facing)
        self.figures = sorted({self.land.person(i).figure for i in range(len(self.land.people))})
        self.figure = ttk.Combobox(frame, values=["Invisible" if n == 65535 else f"Figure {n}"
                                                  for n in self.figures], state="readonly")
        self.figure.current(self.figures.index(person.figure))
        self.pause, self.pace, self.over = (self.entry(frame, v) for v in (person.pause, person.pace, person.over))
        buttons = ttk.Frame(frame)
        self.flags = []
        for i, label in enumerate(("Solid", "Turn to player", "Walk", "Step in place")):
            flag = tk.BooleanVar(self, bool(person.bits & (1 << i)))
            self.flags.append(flag)
            ttk.Checkbutton(buttons, text=label, variable=flag).grid(row=i//2, column=i%2, sticky="w")
        self.speakers = [i for i in range(len(self.land.people)) if self.land.person(i).says]
        self.speech = ttk.Combobox(frame, state="readonly", values=["Keep current"] + [
            f"NPC {self.land.person(i).row} · {self.land.person(i).pages} pages" for i in self.speakers])
        self.speech.current(0)
        return self.form(frame, [("X", self.x), ("Y", self.y), ("Figure", self.figure), ("Facing", self.facing),
                                 ("Behaviour", buttons), ("Pause (1–65535)", self.pause),
                                 ("Steps per square (1–255)", self.pace), ("Counter reach (0–8)", self.over),
                                 ("Copy dialogue from", self.speech)])

    def apply_edit(self):
        choice = self.speech.current()
        return self.draft.person(self.land.number, self.index, x=int(self.x.get()), y=int(self.y.get()),
                                 figure=self.figures[self.figure.current()],
                                 facing=self.facing.current(), bits=sum(1 << i for i, f in enumerate(self.flags) if f.get()),
                                 pace=int(self.pace.get()), pause=int(self.pause.get()), over=int(self.over.get()),
                                 speaker=self.speakers[choice-1] if choice else None)


class ChestDialog(FieldDialog):
    def body(self, frame):
        box = self.land.chest(self.index)
        self.x, self.y = self.entry(frame, box.x), self.entry(frame, box.y)
        self.solid = tk.BooleanVar(self, bool(box.bits & 1))
        self.kind = ttk.Combobox(frame, values=("Empty", "Gil", "Item"), state="readonly")
        self.kind.current(2 if box.number != 65535 else int(bool(box.gil)))
        self.kind.bind("<<ComboboxSelected>>", self.toggle)
        self.item = self.entry(frame, box.number if box.number != 65535 else 0)
        self.count = self.entry(frame, box.count or 1)
        self.gil = self.entry(frame, box.gil or 1)
        note = ttk.Label(frame, text="A changed reward uses a matching message from the cartridge. "
                         "Without a match, the chest opens silently.", wraplength=340)
        fields = [("X", self.x), ("Y", self.y), ("Movement", ttk.Checkbutton(
            frame, text="Solid", variable=self.solid)), ("Reward", self.kind),
            ("Bag item number", self.item), ("Quantity", self.count), ("Gil", self.gil), ("Message", note)]
        self.toggle()
        return self.form(frame, fields)

    def toggle(self, event=None):
        kind = self.kind.current()
        for widget, enabled in ((self.item, kind == 2), (self.count, kind == 2), (self.gil, kind == 1)):
            widget.configure(state="normal" if enabled else "disabled")

    def apply_edit(self):
        kind = self.kind.current()
        return self.draft.chest(self.land.number, self.index, x=int(self.x.get()), y=int(self.y.get()),
                                solid=self.solid.get(), item=int(self.item.get()) if kind == 2 else 65535,
                                count=int(self.count.get()) if kind == 2 else 0,
                                gil=int(self.gil.get()) if kind == 1 else 0)
