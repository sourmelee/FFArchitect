"""Dialogs of the map list: the properties of a map, a new map, a new door, and choosing a tile.

Each holds a draft and gives it back in ``result``; :mod:`map_editing` applies it.
"""
from __future__ import annotations

from collections import Counter
import tkinter as tk
from tkinter import simpledialog, ttk

from PIL import Image, ImageTk

from .annotations import entry
from .authoring import FAILURES
from .catalogs import map_label
from .destination_picker import choose_destination, tileset_sheet
from .doors import Arrival, way_back
from .event_commands import DIRECTIONS
from .map_records import HIGHEST_ID, LONGEST_SIDE, lowest_layer
from .naming import SOUND_BANKS, sound_files
from .pickers import choose_into

EDGE = "The map grows and shrinks at its right and bottom edges, so everything on it stays where it is."


def palette_image(sheet) -> Image.Image:
    """The 256 tiles of a tileset, 16 in a row, at their own size."""
    image, size = sheet
    columns = image.width // size
    palette = Image.new("RGBA", (16 * size, 16 * size), (0, 0, 0, 255))
    for tile in range(256):
        x, y = tile % columns * size, tile // columns * size
        if y + size <= image.height:
            palette.alpha_composite(image.crop((x, y, x + size, y + size)), (tile % 16 * size, tile // 16 * size))
    return palette


def tile_picture(assets, info, word) -> Image.Image:
    image = Image.new("RGBA", (32, 32), (0, 0, 0, 255))
    sheet = tileset_sheet(assets, info, word >> 8) if word else None
    if sheet is not None:
        atlas, size = sheet
        x, y = (word & 255) % (atlas.width // size) * size, (word & 255) // (atlas.width // size) * size
        image = Image.new("RGBA", (size, size), (0, 0, 0, 255))
        if y + size <= atlas.height:
            image.alpha_composite(atlas.crop((x, y, x + size, y + size)))
    return image


def commonest_tile(project, m) -> int:
    """The tile that the map's lowest layer has most often, but not the empty one."""
    layer, snapshot = lowest_layer(m.info), project.tile_snapshot(m)
    width = m.info["w"]
    counts = Counter(snapshot.tile(layer, at % width, at // width) for at in range(width * m.info["h"]))
    counts.pop(0, None)
    return next((word for word, _count in counts.most_common()
                 if word >> 8 < 2 and m.info[f"mc_id_slot{word >> 8}"] >= 0), 0)


class Dialog(tk.Toplevel):
    """A modal dialog with OK and Cancel; ``accept`` sets ``result`` and closes, or shows what is wrong."""

    TITLE, OK = "", "OK"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.project, self.result = app, app.project, None
        self.title(self.TITLE)
        self.transient(parent)
        self.outer = ttk.Frame(self, padding=12)
        self.outer.pack(fill="both", expand=True)
        buttons = ttk.Frame(self.outer)
        buttons.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        self.ok = ttk.Button(buttons, text=self.OK, command=self.accept)
        self.ok.pack(side="right", padx=6)
        self.problem = tk.StringVar(self)
        ttk.Label(self.outer, textvariable=self.problem, wraplength=560, justify="left").pack(side="bottom", fill="x")
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", self.accept)

    def values(self):
        raise NotImplementedError

    def accept(self, _event=None):
        try:
            self.result = self.values()
        except FAILURES as exc:
            self.problem.set(str(exc))
            self.bell()
            return "break"
        self.destroy()
        return "break"

    def show(self):
        """Wait for the answer; None when cancelled."""
        self.wait_visibility()
        self.grab_set()
        self.master.wait_window(self)
        return self.result

    def group(self, title, parent=None):
        frame = ttk.LabelFrame(parent or self.outer, text=title, padding=8)
        frame.pack(fill="x", pady=(0, 8))
        return frame

    @staticmethod
    def row(parent, label="", width=16):
        frame = ttk.Frame(parent)
        frame.pack(fill="x", pady=2)
        if label:
            ttk.Label(frame, text=label, width=width).pack(side="left")
        return frame


def whole(variable, what) -> int:
    try:
        return int(variable.get().strip())
    except ValueError:
        raise ValueError(f"{what}: enter a whole number") from None


def chosen(variable, options, what) -> int:
    text = variable.get().strip()
    if text in options:
        return options[text]
    try:
        return int(text)
    except ValueError:
        raise ValueError(f"{what}: choose one of the list") from None


class TileChooser(Dialog):
    """One tile of the map's two tilesets; ``result`` is the tile word. Empty is tile 0 of tileset 0."""

    TITLE = "Choose a tile"

    def __init__(self, parent, app, info, current=0):
        super().__init__(parent, app)
        self.info, self.word = info, current
        self.resizable(False, False)
        slots = self.row(self.outer)
        self.slot = tk.StringVar(self, value=str(current >> 8))
        for slot in (0, 1):
            ttk.Radiobutton(slots, text=f"Tileset {slot}", variable=self.slot, value=str(slot), command=self.draw,
                            state="normal" if info[f"mc_id_slot{slot}"] >= 0 else "disabled").pack(side="left", padx=(0, 8))
        self.canvas = tk.Canvas(self.outer, highlightthickness=0, background="#252a32")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Double-Button-1>", self.accept)
        self.draw()

    def draw(self):
        self.canvas.delete("all")
        sheet = tileset_sheet(self.app.assets, self.info, int(self.slot.get()))
        if sheet is None:
            return
        self.cell = sheet[1]
        self.photo = ImageTk.PhotoImage(palette_image(sheet), master=self)
        self.canvas.configure(width=16 * self.cell, height=16 * self.cell)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.mark()

    def mark(self):
        self.canvas.delete("chosen")
        if self.word >> 8 == int(self.slot.get()):
            x, y, c = self.word % 16 * self.cell, (self.word & 255) // 16 * self.cell, self.cell
            self.canvas.create_rectangle(x, y, x + c - 1, y + c - 1, outline="yellow", width=2, tags="chosen")

    def click(self, event):
        x, y = event.x // self.cell, event.y // self.cell
        if 0 <= x < 16 and 0 <= y < 16:
            self.word = int(self.slot.get()) << 8 | y * 16 + x
            self.mark()

    def values(self):
        return self.word


class SizeFields:
    """Width, height and the tile that new places get, for the two dialogs with a map size."""

    def build_size(self, parent, width, height, info, tile, text):
        self.info, self.tile = info, tile
        row = self.row(parent)
        self.width, self.height = tk.StringVar(self, value=str(width)), tk.StringVar(self, value=str(height))
        self.size_boxes = []
        for label, variable in (("Width", self.width), ("Height", self.height)):
            ttk.Label(row, text=label).pack(side="left")
            box = ttk.Spinbox(row, textvariable=variable, from_=1, to=LONGEST_SIDE, width=6)
            box.pack(side="left", padx=(4, 12))
            self.size_boxes.append(box)
        ttk.Label(row, text=text).pack(side="left")
        self.tile_button = self.tile_field(row, "tile")

    def tile_field(self, row, name):
        """The picture of the tile word in attribute ``name``, and a button to choose another."""
        picture = ttk.Label(row)
        picture.pack(side="left", padx=6)
        self.tile_pictures = {**getattr(self, "tile_pictures", {}), name: [picture, None]}
        button = ttk.Button(row, text="Choose...", command=lambda: self.choose_tile(name))
        button.pack(side="left")
        self.show_tiles()
        return button

    def show_tiles(self):
        for name, field in self.tile_pictures.items():
            try:
                field[1] = ImageTk.PhotoImage(tile_picture(self.app.assets, self.info, getattr(self, name)), master=self)
                field[0].configure(image=field[1])
            except FAILURES as exc:
                self.problem.set(str(exc))

    def choose_tile(self, name="tile"):
        try:
            word = TileChooser(self, self.app, self.info, getattr(self, name)).show()
        except FAILURES as exc:
            self.problem.set(str(exc))
            return
        self.grab_set()
        if word is not None:
            setattr(self, name, word)
            self.show_tiles()


class NewMapDialog(SizeFields, Dialog):
    """``result`` = {"name", "number", "size": (w, h) or None for a copy, "tile"}."""

    TITLE, OK = "New map", "Create map"

    def __init__(self, parent, app, key, copy=False):
        super().__init__(parent, app)
        m = self.project.map(key)
        self.resizable(False, False)
        self.copy = tk.BooleanVar(self, value=copy)
        name = map_label(app, key)
        first = self.group("Start with")
        for value, text in ((False, f"An empty map with the tilesets, songs and backgrounds of {name}"),
                            (True, f"A copy of {name}, with its tiles, events and encounters")):
            ttk.Radiobutton(first, text=text, variable=self.copy, value=value, command=self.show_kind).pack(anchor="w")
        second = self.group("The new map")
        row = self.row(second, "Name in the editor")
        self.name = tk.StringVar(self)
        box = ttk.Entry(row, textvariable=self.name, width=36)
        box.pack(side="left")
        row = self.row(second, "Number")
        self.number = tk.StringVar(self, value=str(self.project.free_map_id(m.ref.group)))
        ttk.Spinbox(row, textvariable=self.number, from_=0, to=HIGHEST_ID, width=8).pack(side="left")
        ttk.Label(row, text="Doors and other commands use this number; it cannot change later.").pack(side="left", padx=8)
        size = self.group("Size")
        self.build_size(size, 20, 15, m.info, commonest_tile(self.project, m), "Filled with")
        self.problem.set(f"The map goes into {app.namer().app.knowledge.chapter(m.ref.group) or f'chapter {m.ref.group}'}, "
                         "like the map it starts from.")
        self.show_kind()
        box.focus_set()

    def show_kind(self):
        state = "disabled" if self.copy.get() else "normal"
        for widget in (*self.size_boxes, self.tile_button):
            widget.configure(state=state)

    def values(self):
        size = None if self.copy.get() else (whole(self.width, "Width"), whole(self.height, "Height"))
        return {"name": " ".join(self.name.get().split()), "number": whole(self.number, "Number"), "size": size,
                "tile": self.tile}


class MapPropertiesDialog(SizeFields, Dialog):
    """``result`` = {"name", "size": (w, h), "tile", "properties": {...}}."""

    TITLE = "Map properties"

    def __init__(self, parent, app, key):
        super().__init__(parent, app)
        self.key = key
        self.m = m = self.project.map(key)
        self.now = now = self.project.map_properties(m)
        self.title(f"Map properties: {map_label(app, key)}")
        self.resizable(False, False)
        columns = ttk.Frame(self.outer)
        columns.pack(fill="both", expand=True)
        left, right = ttk.Frame(columns), ttk.Frame(columns)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right.pack(side="left", fill="both", expand=True)

        box = self.group("Name", left)
        self.name = tk.StringVar(self, value=entry(self.project, "map:" + key)["name"])
        ttk.Entry(self.row(box, "In the editor"), textvariable=self.name, width=36).pack(side="left")
        self.names = {f"{name} [{number}]": number for number, name in enumerate(app.game_map_names) if number and name}
        self.game_name = self.pick(box, "In the game", self.names, now["name"], "(none)" if now["name"] == 0 else None)
        ttk.Button(self.game_row, text="New...", command=self.new_name).pack(side="left")
        self.show_name = self.check(box, "Show the name when the party comes here", now["show_name"])

        box = self.group("Size", left)
        self.build_size(box, m.info["w"], m.info["h"], m.info, commonest_tile(self.project, m), "New tiles")
        ttk.Label(box, text=EDGE, wraplength=430, justify="left").pack(anchor="w")
        self.around = now["around"]
        self.tile_field(self.row(box, "Around the map"), "around")

        box = self.group("When a command gives no place on this map", left)
        row = self.row(box)
        self.start = [tk.StringVar(self, value=str(value)) for value in now["start"]]
        for label, variable, most in (("X", self.start[1], LONGEST_SIDE - 1), ("Y", self.start[2], LONGEST_SIDE - 1),
                                      ("Layer", self.start[0], 3)):
            ttk.Label(row, text=label).pack(side="left")
            ttk.Spinbox(row, textvariable=variable, from_=0, to=most, width=5).pack(side="left", padx=(4, 10))
        self.facing = {text: number for number, text in DIRECTIONS}
        self.start[3].set(dict(DIRECTIONS).get(now["start"][3], str(now["start"][3])))
        ttk.Label(row, text="Facing").pack(side="left")
        ttk.Combobox(row, textvariable=self.start[3], values=tuple(self.facing), state="readonly", width=7).pack(side="left", padx=4)

        self.pictures = {name: tuple(now[name]) for name in ("tileset_0", "tileset_1", "background", "water_background")}
        self.picture_notes = {name: tk.StringVar(self) for name in self.pictures}
        box = self.group("Tilesets", right)
        self.picture(box, "Tileset 0", "tileset_0", "mc")
        self.picture(box, "Tileset 1", "tileset_1", "mc", none=True)
        box = self.group("Music", right)
        namer = app.namer()
        self.songs = {namer.label(("song", number)): number for number in sound_files(self.project.source, SOUND_BANKS["song"])}
        self.song = self.pick(box, "On the map", self.songs, now["song"])
        self.battle_song = self.pick(box, "In battle", self.songs, now["battle_song"])
        box = self.group("Battle background", right)
        self.picture(box, "On land", "background", "btlbg")
        self.picture(box, "On water", "water_background", "btlbg")
        self.terrain = self.check(box, "The tile the party stands on decides, when it has a background", now["terrain_backgrounds"])
        box = self.group("Leaving", right)
        self.teleport = self.check(box, "Teleport works here", now["teleport"])

    def new_name(self):
        """A map name that the game does not have yet; it is its own step of Undo."""
        text = simpledialog.askstring("New map name", "The name as the game shows it:", parent=self)
        if text and text.strip():
            number = self.app.new_map_name(text.strip(), self)
            if number is not None:
                self.names[f"{text.strip()} [{number}]"] = number
                self.name_box.configure(values=tuple(self.names))
                self.game_name.set(f"{text.strip()} [{number}]")
        self.grab_set()

    def check(self, parent, text, value):
        variable = tk.BooleanVar(self, value=bool(value))
        ttk.Checkbutton(parent, text=text, variable=variable).pack(anchor="w", pady=2)
        return variable

    def pick(self, parent, label, options, value, other=None):
        """A list to choose from; a value that is not in it shows as its number."""
        row = self.row(parent, label)
        shown = next((text for text, number in options.items() if number == value), other or str(value))
        if other:
            options[other] = value
        variable = tk.StringVar(self, value=shown)
        box = ttk.Combobox(row, textvariable=variable, values=tuple(options), width=32)
        box.pack(side="left")
        ttk.Button(row, text="Browse...", command=lambda: (choose_into(self, label, variable, options), self.grab_set())
                   ).pack(side="left", padx=4)
        if options is self.names:
            self.game_row, self.name_box = row, box
        return variable

    def picture(self, parent, label, name, family, none=False):
        row = self.row(parent, label)
        ttk.Label(row, textvariable=self.picture_notes[name], width=14).pack(side="left")
        ttk.Button(row, text="Choose...", command=lambda: self.choose_picture(name, family)).pack(side="left", padx=4)
        if none:
            ttk.Button(row, text="None", command=lambda: self.set_picture(name, (-1, 0))).pack(side="left")
        self.family = {**getattr(self, "family", {}), name: family}
        self.set_picture(name, self.pictures[name])

    def set_picture(self, name, value):
        self.pictures[name] = value
        self.picture_notes[name].set("none" if value[0] < 0 else f"{self.family[name]}{value[0]}_{value[1]}")
        if name.startswith("tileset"):
            slot = name[-1]
            self.info = {**self.info, f"mc_id_slot{slot}": value[0], f"variant_slot{slot}": value[1]}
            for tile in ("tile", "around") if value[0] < 0 else ():
                if getattr(self, tile) >> 8 == int(slot):
                    setattr(self, tile, 0)
            self.show_tiles()

    def choose_picture(self, name, family):
        from .asset_gallery import choose_asset
        ident, variant = self.pictures[name]
        try:
            stem = choose_asset(self, self.app, families={family}, current=f"{family}{ident}_{variant}",
                                title="Choose a tileset" if family == "mc" else "Choose a battle background")
        except FAILURES as exc:
            self.problem.set(str(exc))
            return
        self.grab_set()
        if stem is not None:
            self.set_picture(name, tuple(map(int, stem[len(family):].split("_"))))

    def values(self):
        layer, x, y = (whole(variable, what) for variable, what in zip(self.start, ("Layer", "X", "Y")))
        start = (layer, x, y, chosen(self.start[3], self.facing, "Facing"))
        return {"name": " ".join(self.name.get().split()), "size": (whole(self.width, "Width"), whole(self.height, "Height")),
                "tile": self.tile,
                "properties": {"name": chosen(self.game_name, self.names, "Name in the game"),
                               "show_name": int(self.show_name.get()), "around": self.around, "start": start,
                               "song": chosen(self.song, self.songs, "Music on the map"),
                               "battle_song": chosen(self.battle_song, self.songs, "Music in battle"),
                               "teleport": int(self.teleport.get()), "terrain_backgrounds": int(self.terrain.get()),
                               **self.pictures}}


class NewDoorDialog(Dialog):
    """How a door from ``key`` at ``x``, ``y`` to tile (``tx``, ``ty``) of map ``to`` works. ``result`` is
    (Arrival, way back or None), the way back as in ``doors.way_back``."""

    TITLE, OK = "New door", "Make the door"

    def __init__(self, parent, app, key, x, y, to, tx, ty):
        super().__init__(parent, app)
        self.resizable(False, False)
        self.place, self.to = (key, x, y), (to, tx, ty)
        ttk.Label(self.outer, text=f"The party steps on tile {x}, {y} of {map_label(app, key)}\n"
                  f"and arrives on tile {tx}, {ty} of {map_label(app, to)}.", justify="left").pack(anchor="w", pady=(0, 8))
        self.facings = {text: number for number, text in DIRECTIONS}
        self.facing = tk.StringVar(self, value=DIRECTIONS[0][1])
        ttk.Combobox(self.row(self.outer, "It then faces"), textvariable=self.facing, values=tuple(self.facings),
                     state="readonly", width=10).pack(side="left")
        namer = app.namer()
        self.sounds = {"(none)": 0, **{namer.label(("sound", number)): number
                                       for number in sound_files(self.project.source, SOUND_BANKS["sound"]) if number}}
        self.sound = tk.StringVar(self, value="(none)")
        row = self.row(self.outer, "Sound")
        ttk.Combobox(row, textvariable=self.sound, values=tuple(self.sounds), width=30).pack(side="left")
        ttk.Button(row, text="Browse...", command=lambda: (choose_into(self, "Sound", self.sound, self.sounds), self.grab_set())
                   ).pack(side="left", padx=4)
        self.fade = tk.BooleanVar(self, value=True)
        ttk.Checkbutton(self.outer, text="Fade out", variable=self.fade).pack(anchor="w", pady=2)
        self.both = tk.BooleanVar(self, value=True)
        ttk.Checkbutton(self.outer, text="Also make the way back", variable=self.both).pack(anchor="w", pady=2)
        self.back_note = tk.StringVar(self)
        ttk.Label(self.outer, textvariable=self.back_note, wraplength=470, justify="left").pack(anchor="w", padx=(22, 0))
        self.facing.trace_add("write", lambda *_: self.show_back())
        self.both.trace_add("write", lambda *_: self.show_back())
        self.show_back()

    def arrival(self) -> Arrival:
        return Arrival(*self.to, self.facings[self.facing.get()], sound=chosen(self.sound, self.sounds, "Sound"),
                       fade=self.fade.get())

    def back(self):
        """The door back, or None when one of its two tiles is not on its map."""
        x, y, home = way_back(*self.place, self.arrival())
        there, here = (self.project.map(key).info for key in (self.to[0], self.place[0]))
        fits = 0 <= x < there["w"] and 0 <= y < there["h"] and 0 <= home.x < here["w"] and 0 <= home.y < here["h"]
        return (x, y, home) if fits else None

    def show_back(self):
        try:
            back = self.back()
        except FAILURES:
            return
        if back is None:
            self.back_note.set("There is no room for a way back behind the party. Choose another direction or make it by hand.")
        else:
            x, y, home = back
            self.back_note.set(f"The way back starts on tile {x}, {y}, behind the party, and leads to tile {home.x}, {home.y} "
                               f"here, facing {dict(DIRECTIONS)[home.facing].lower()}. Both can be moved or changed afterwards.")

    def values(self):
        back = self.back() if self.both.get() else None
        if self.both.get() and back is None:
            raise ValueError("There is no room for a way back; switch it off or choose another direction")
        return self.arrival(), back


def ask_destination(app, group):
    """(map key, x, y) chosen on the maps of a chapter, or None."""
    found = choose_destination(app, app, group, -1, 0, 0)
    if found is None:
        return None
    number, x, y = found
    return next(key for key, ref in app.project.maps.items() if (ref.group, ref.map_id) == (group, number)), x, y
