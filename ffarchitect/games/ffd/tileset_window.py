"""The "Tilesets" window: a tileset's picture, and what its tiles do. Select tiles, then change them on the right."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from .authoring import FAILURES
from .tilesets import MAP_LOOK, MOVES, SIDES, TILES, WALKING, Tile, walking_name, with_walking

COLUMNS, TILE = 16, 32
MIXED = "(different)"
MARKS = {0x001: ("X", (230, 40, 40)), 0x020: ("C", (240, 170, 30)), 0x080: ("F", (60, 200, 90)), 0x100: ("S", (70, 150, 250)),
         0x500: ("W", (70, 150, 250)), 0x010: ("D", (230, 60, 200)), 0x200: ("P", (240, 240, 80)), 0x040: ("H", (200, 200, 200))}


def marked(picture: Image.Image, tiles: list) -> Image.Image:
    """The tileset with a letter on tiles that are not simply free, bars on closed sides and dots on moving tiles."""
    from PIL import ImageFont
    out, font = Image.new("RGBA", (COLUMNS * TILE, TILES // COLUMNS * TILE), (90, 100, 120, 255)), ImageFont.load_default()
    out.alpha_composite(picture.convert("RGBA").crop((0, 0, *out.size)))
    draw = ImageDraw.Draw(out)
    draw.fontmode = "1"
    for number, tile in enumerate(tiles):
        x, y = number % COLUMNS * TILE, number // COLUMNS * TILE
        if tile.flags:
            letter, colour = MARKS.get(tile.flags, ("?", (255, 255, 255)))
            draw.rectangle((x + 1, y + 1, x + 10, y + 12), fill=(0, 0, 0))
            draw.text((x + 3, y + 1), letter, fill=colour, font=font)
        if not tile.flags & 1:
            for bit, box in ((1, (x + 6, y, x + 25, y + 1)), (2, (x + 6, y + 30, x + 25, y + 31)),
                             (4, (x, y + 6, x + 1, y + 25)), (8, (x + 30, y + 6, x + 31, y + 25))):
                if not tile.sides & bit:
                    draw.rectangle(box, fill=(230, 40, 40))
        if tile.moves:
            draw.rectangle((x + 25, y + 25, x + 29, y + 29), fill=(255, 255, 255), outline=(0, 0, 0))
    return out


class TilesetWindow(tk.Toplevel):
    """``app.tool_window('tilesets')`` keeps one. Every change is one step of Undo."""

    def __init__(self, app, ident=0, look=0, tile=None):
        super().__init__(app)
        self.app, self.project = app, app.project
        self.title("Tilesets")
        self.resizable(False, False)
        self.ident, self.look, self.selected, self.loading = ident, look, set(), False
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(0, 6))
        self.choice, self.look_choice = tk.StringVar(self), tk.StringVar(self)
        self.box = ttk.Combobox(bar, textvariable=self.choice, state="readonly", width=34)
        self.box.pack(side="left")
        self.box.bind("<<ComboboxSelected>>", lambda _event: self.show(self.box.current(), None))
        ttk.Label(bar, text="Look").pack(side="left", padx=(10, 4))
        self.look_box = ttk.Combobox(bar, textvariable=self.look_choice, state="readonly", width=5)
        self.look_box.pack(side="left")
        self.look_box.bind("<<ComboboxSelected>>", lambda _event: self.show(self.ident, int(self.look_choice.get())))
        ttk.Button(bar, text="New tileset...", command=self.new_tileset).pack(side="left", padx=(16, 4))
        self.remove_button = ttk.Button(bar, text="Take it away", command=self.remove_tileset)
        self.remove_button.pack(side="left")
        ttk.Button(bar, text="Its pictures...", command=self.pictures).pack(side="left", padx=4)
        self.canvas = tk.Canvas(outer, width=COLUMNS * TILE, height=TILES // COLUMNS * TILE, highlightthickness=0)
        self.canvas.pack(side="left", anchor="n")
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        form = ttk.Frame(outer)
        form.pack(side="left", fill="y", padx=(12, 0))
        self.heading = tk.StringVar(self)
        ttk.Label(form, textvariable=self.heading, wraplength=300, justify="left").pack(anchor="w", pady=(0, 6))
        group = ttk.LabelFrame(form, text="Walking", padding=8)
        group.pack(fill="x")
        self.walking = tk.StringVar(self)
        self.walk_box = ttk.Combobox(group, textvariable=self.walking, state="readonly", width=32,
                                     values=[title for _flags, title, _hint in WALKING])
        self.walk_box.pack(anchor="w")
        self.walk_box.bind("<<ComboboxSelected>>", lambda _event: self.apply_walking())
        self.hint = tk.StringVar(self)
        ttk.Label(group, textvariable=self.hint, wraplength=280, justify="left").pack(anchor="w", pady=(4, 6))
        row = ttk.Frame(group)
        row.pack(anchor="w")
        ttk.Label(row, text="Open sides").pack(side="left", padx=(0, 6))
        self.sides, self.side_boxes = {}, {}
        for text, bit in SIDES:
            self.sides[bit] = tk.BooleanVar(self)
            self.side_boxes[bit] = ttk.Checkbutton(row, text=text, variable=self.sides[bit], command=lambda bit=bit: self.apply_side(bit))
            self.side_boxes[bit].pack(side="left", padx=(0, 4))
        group = ttk.LabelFrame(form, text="Movement", padding=8)
        group.pack(fill="x", pady=(8, 0))
        self.fields = {}
        self.moves = tk.StringVar(self)
        self.move_box = ttk.Combobox(group, textvariable=self.moves, state="readonly", values=MOVES, width=32)
        self.move_box.pack(anchor="w")
        self.move_box.bind("<<ComboboxSelected>>", lambda _event: self.apply_moves())
        self.number(group, "pictures", "Pictures: this tile and the next ones", 0, 15)
        self.number(group, "speed", "Speed (0 to 7)", 0, 7)
        group = ttk.LabelFrame(form, text="Battle background while the party stands here", padding=8)
        group.pack(fill="x", pady=(8, 0))
        self.number(group, "background", "Background (0: the map's)", 0, 63)
        self.number(group, "look", f"Look ({MAP_LOOK}: the map's)", 0, 15)
        group = ttk.LabelFrame(form, text="Small map", padding=8)
        group.pack(fill="x", pady=(8, 0))
        self.number(group, "colour", "Colour (0 to 15)", 0, 15)
        ttk.Label(form, wraplength=300, justify="left", text=(
            "Click a tile, or drag over several; with Shift more are added. Letters: X blocked, C counter, F in front, S shallow, "
            "W water, D damage. Red bars are closed sides.")).pack(anchor="w", pady=(10, 0))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.selected = {tile} if tile is not None else set()
        self.show(ident, look)

    def number(self, parent, name, text, low, high):
        row, variable = ttk.Frame(parent), tk.StringVar(self)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text=text).pack(side="left")
        box = ttk.Spinbox(row, textvariable=variable, from_=low, to=high, width=5, command=lambda: self.apply_number(name))
        box.pack(side="right")
        box.bind("<Return>", lambda _event: self.apply_number(name))
        box.bind("<FocusOut>", lambda _event: self.apply_number(name))
        self.fields[name] = variable, box, low, high

    # ---- showing ------------------------------------------------------------------------
    def looks(self, ident) -> list:
        return sorted(int(name[:-4].rpartition("_")[2]) for name in self.project.asset_names() if name.startswith(f"mc{ident}_")
                      and name.endswith(".png"))

    def show(self, ident=None, look=None):
        """Another tileset or look, or the same again after a change."""
        if ident is not None:
            if ident != self.ident:
                self.selected = set()
                look = None if look is None else look
            self.ident = ident
        self.ident = min(self.ident, self.project.tileset_count() - 1)
        self.box.configure(values=[f"Tileset {n}" + (" (your own)" if self.project.is_new_tileset(n) else
                                                    " (changed)" if str(n) in self.project.tileset_edits else "")
                                   for n in range(self.project.tileset_count())])
        self.box.current(self.ident)
        looks = self.looks(self.ident)
        self.look = look if look in looks else self.look if ident is None and self.look in looks else (looks or [0])[0]
        self.look_box.configure(values=looks)
        self.look_choice.set(self.look)
        self.remove_button.configure(state="normal" if self.project.is_new_tileset(self.ident) else "disabled")
        self.tiles = self.project.tiles(self.ident)
        try:
            picture = self.app.graphics.image(f"mc{self.ident}_{self.look}")
        except FAILURES:
            picture = Image.new("RGBA", (COLUMNS * TILE, COLUMNS * TILE), (0, 0, 0, 0))
        self.photo = ImageTk.PhotoImage(marked(picture, self.tiles), master=self)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.show_selection()

    def show_selection(self):
        self.canvas.delete("selection")
        for number in self.selected:
            x, y = number % COLUMNS * TILE, number // COLUMNS * TILE
            self.canvas.create_rectangle(x + 1, y + 1, x + TILE - 2, y + TILE - 2, outline="white", width=2, tags="selection")
            self.canvas.create_rectangle(x, y, x + TILE - 1, y + TILE - 1, outline="black", tags="selection")
        chosen = [self.tiles[number] for number in sorted(self.selected)]
        some = "normal" if chosen else "disabled"
        numbers = ", ".join(map(str, sorted(self.selected)[:12])) + ("..." if len(self.selected) > 12 else "")
        self.heading.set(f"Tile{'s' if len(chosen) != 1 else ''} {numbers}" if chosen else "Select the tiles to change.")
        same = lambda name: {getattr(tile, name) for tile in chosen}
        self.loading = True
        flags = same("flags")
        self.walking.set(walking_name(next(iter(flags))) if len(flags) == 1 else MIXED if flags else "")
        self.hint.set(next((hint for value, _title, hint in WALKING if flags == {value}), ""))
        self.moves.set(MOVES[next(iter(same("moves")))] if len(same("moves")) == 1 else MIXED if chosen else "")
        for box in (self.walk_box, self.move_box):
            box.configure(state="readonly" if chosen else "disabled")
        for bit, variable in self.sides.items():
            open_ = {bool(tile.sides & bit) for tile in chosen}
            variable.set(open_ == {True})
            self.side_boxes[bit].configure(state=some)
            self.side_boxes[bit].state(["alternate" if len(open_) == 2 else "!alternate"])
        for name, (variable, box, _low, _high) in self.fields.items():
            values = same(name)
            variable.set(next(iter(values)) if len(values) == 1 else "")
            box.configure(state=some)
        self.loading = False

    # ---- selecting ------------------------------------------------------------------------
    def tile_at(self, event):
        column, row = (min(max(at // TILE, 0), COLUMNS - 1) for at in (event.x, event.y))
        return column, row

    def press(self, event):
        for name in self.fields:                # a number still being typed belongs to the tiles selected until now
            self.apply_number(name)
        self.start, self.kept = self.tile_at(event), set(self.selected) if event.state & 1 else set()
        self.canvas.focus_set()
        self.drag(event)

    def drag(self, event):
        (x0, y0), (x1, y1) = self.start, self.tile_at(event)
        self.selected = self.kept | {y * COLUMNS + x for x in range(min(x0, x1), max(x0, x1) + 1) for y in range(min(y0, y1), max(y0, y1) + 1)}
        self.show_selection()

    # ---- changing --------------------------------------------------------------------------
    def change(self, make, text):
        """``make(tile)`` for every selected tile."""
        if self.loading or not self.selected:
            return False
        try:
            wanted = {number: make(self.tiles[number]) for number in self.selected}
            if all(self.tiles[number] == tile for number, tile in wanted.items()):
                return False
            for tile in wanted.values():
                tile.packed()
        except FAILURES as exc:
            messagebox.showerror("Tilesets", str(exc), parent=self)
            self.show_selection()
            return False
        done = self.app.change_project(lambda: self.project.set_tiles(self.ident, wanted) or True,
                                       f"Tileset {self.ident}: {text}", "Tilesets", parent=self)
        self.show()
        return done is True

    def apply_walking(self):
        flags = next((value for value, title, _hint in WALKING if title == self.walking.get()), None)
        return flags is not None and self.change(lambda tile: with_walking(tile, flags), f"walking {self.walking.get()}")

    def apply_side(self, bit):
        on = self.sides[bit].get()
        return self.change(lambda tile: replace(tile, sides=tile.sides | bit if on else tile.sides & ~bit), "open sides")

    def apply_moves(self):
        kind = MOVES.index(self.moves.get()) if self.moves.get() in MOVES else None
        return kind is not None and self.change(
            lambda tile: replace(tile, moves=kind, pictures=max(tile.pictures, 2) if kind else 1, spare=0 if kind else tile.spare),
            self.moves.get().lower())

    def apply_number(self, name):
        variable, _box, low, high = self.fields[name]
        text = variable.get().strip()
        if self.loading or not text:
            return False
        if not text.isdigit() or not low <= int(text) <= high:
            messagebox.showerror("Tilesets", f"Enter a whole number from {low} to {high}.", parent=self)
            self.show_selection()
            return False
        return self.change(lambda tile: replace(tile, **{name: int(text)}), name)

    # ---- tilesets of the maker's own ----------------------------------------------------------
    def new_tileset(self, plain=None, path=None):
        """A new tileset with a picture of one's own."""
        if self.project.is_new_tileset(self.ident):
            messagebox.showinfo("New tileset", "Select one of the game's tilesets first. The new one begins as a copy of its rules.", parent=self)
            return None
        if plain is None:
            plain = messagebox.askyesnocancel(
                "New tileset", f"Shall all 256 tiles be free to walk on at first?\n\nNo: they begin with the rules of tileset {self.ident}, "
                "for a picture with the same things in the same places.", parent=self)
            if plain is None:
                return None
        window = self.app.open_own_assets()
        number = self.project.tileset_count()
        path = path or window.ask_file(f"mc{number}_0.png")
        if not path:
            return None
        like = self.ident
        if self.app.change_project(lambda: self.project.add_tileset(like, plain) is not None, f"New tileset {number}", "New tileset",
                                   parent=self) is not True:
            return None
        if window.put(f"mc{number}_0.png", path) is None:       # the picture is not one: no tileset either
            self.app.undo()
            return None
        self.show(number, 0)
        self.lift()
        return number

    def remove_tileset(self):
        ident = self.ident
        done = self.app.change_project(lambda: self.project.remove_tileset(ident) or True, f"Took tileset {ident} away", "Tilesets", parent=self)
        self.show(ident - 1 if done else None)

    def pictures(self):
        window = self.app.open_own_assets()
        if window is not None:
            window.refresh("Tilesets", (f"mc{self.ident}_{self.look}.png",))
