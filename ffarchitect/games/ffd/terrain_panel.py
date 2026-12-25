"""The Terrain tool of the Tiles tab: paint grass, water or rock and let ``terrain_brush`` choose the edges."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from .authoring import FAILURES
from .map_records import lowest_layer
from .project import digest
from .terrain_brush import TerrainMaker, samples_for, upper_layer

SIZES = ("1", "2", "3", "4")
IN_A_ROW = 5


class TerrainPanel:
    """Part of the FFD window (``window.App``)."""

    def build_terrain_tool(self, tools):
        self.terrain_choice, self.terrain_size, self.terrain_note = tk.IntVar(value=0), tk.StringVar(value="2"), tk.StringVar()
        self.terrain_maker, self.terrain_photos, self.terrain_stroke = None, [], None
        row = ttk.Frame(tools)
        row.pack(fill="x")
        ttk.Radiobutton(row, text="Terrain, with its edges", variable=self.tile_tool, value="Terrain").pack(side="left", padx=4)
        ttk.Label(row, text="Size").pack(side="left", padx=(8, 2))
        ttk.Combobox(row, textvariable=self.terrain_size, values=SIZES, width=3, state="readonly").pack(side="left")
        self.terrain_box = ttk.Frame(tools)
        self.tile_tool.trace_add("write", lambda *_: self.show_terrains())

    def show_terrains(self):
        """The terrains of the open map's tilesets, while the tool is chosen."""
        if self.tile_tool.get() != "Terrain" or not self.current:
            self.terrain_box.pack_forget()
            return
        info = self.current.info
        slots, known = (info["mc_id_slot0"], info["mc_id_slot1"]), self.project.__dict__.setdefault("_terrain_makers", {})
        if slots not in known:
            self.status.set("Reading how the game's maps use these tiles...")
            self.update_idletasks()
            try:
                known[slots] = TerrainMaker(samples_for(self.project, self.current), info)
            except FAILURES as exc:
                self.error(exc)
                return
            self.status.set("Choose a terrain, then paint.")
        changed, self.terrain_maker = known[slots] is not self.terrain_maker, known[slots]
        for child in self.terrain_box.winfo_children():
            child.destroy()
        self.terrain_photos = []
        for number, terrain in enumerate(self.terrain_maker.terrains):
            try:
                photo = self.terrain_picture(terrain)
            except FAILURES:
                photo = None
            self.terrain_photos.append(photo)
            button = ttk.Radiobutton(self.terrain_box, variable=self.terrain_choice, value=number,
                                     **({"image": photo} if photo else {"text": f"Terrain {number + 1}"}))
            button.grid(row=number // IN_A_ROW, column=number % IN_A_ROW, padx=1, pady=1)
        if changed:
            self.terrain_choice.set(0)
        self.terrain_note.set("" if self.terrain_maker.terrains else "The game's maps with these tilesets have no terrain to learn from.")
        ttk.Label(self.terrain_box, textvariable=self.terrain_note, wraplength=320).grid(row=99, column=0, columnspan=IN_A_ROW, sticky="w")
        self.terrain_box.pack(fill="x", padx=4, pady=4)

    def terrain_picture(self, terrain):
        """2 x 2 tiles at their own size, two pixels in one where the tiles are small."""
        size = max(self.sheet(slot)[1] for slot in (0, 1) if self.sheet(slot) is not None)
        image = Image.new("RGBA", (2 * size, 2 * size), (0, 0, 0, 255))
        for at, tile in enumerate(terrain.pattern):
            word = self.terrain_maker.word(tile)
            atlas, own = self.sheet(word >> 8)
            columns = atlas.width // own
            x, y = (word & 255) % columns * own, (word & 255) // columns * own
            image.alpha_composite(atlas.crop((x, y, x + own, y + own)).convert("RGBA"), (at % 2 * size, at // 2 * size))
        return ImageTk.PhotoImage(image if size >= 32 else image.resize((4 * size, 4 * size), Image.Resampling.NEAREST), master=self)

    def terrain_cells(self, event) -> set:
        x, y = self.coords(event)
        size = int(self.terrain_size.get())
        first = (size - 1) // 2
        w, h = self.current.info["w"], self.current.info["h"]
        if not (0 <= x < w and 0 <= y < h):
            return set()
        return {(cx, cy) for cy in range(y - first, y - first + size) for cx in range(x - first, x - first + size)
                if 0 <= cx < w and 0 <= cy < h}

    def terrain_press(self, event):
        self.terrain_stroke = None
        if not self.current:
            return
        self.show_terrains() if self.terrain_maker is None else None
        try:
            layer = lowest_layer(self.current.info)
        except ValueError as exc:
            self.error(exc)
            return
        above = upper_layer(self.current.info)
        if not all(self.layer_visible(one) for one in (layer, above) if one is not None):
            self.status.set("Terrain is painted on the two lowest layers. Show them first.")
            return
        if self.terrain_maker is None or not self.terrain_choice.get() < len(self.terrain_maker.terrains):
            return
        snapshot = self.project.tile_snapshot(self.current)
        words = [None if one is None else [snapshot.tile(one, x, y) for y in range(snapshot.height) for x in range(snapshot.width)]
                 for one in (layer, above)]
        self.terrain_stroke = {"key": self.current.ref.key, "layers": (layer, above), "words": words, "cells": set(), "now": {}}
        self.terrain_drag(event)

    def terrain_drag(self, event):
        """The whole stroke is worked out again from the map as it was, so the order of the cells does not matter."""
        stroke = self.terrain_stroke
        if stroke is None or not (more := self.terrain_cells(event) - stroke["cells"]):
            return
        stroke["cells"] |= more
        info, words = self.current.info, stroke["words"]
        terrain = self.terrain_maker.terrains[self.terrain_choice.get()]
        try:
            after = self.terrain_maker.stroke(info["w"], info["h"], *words, terrain, stroke["cells"])
            before = stroke["now"]
            changes = {cell: after.get(cell, words[cell[0]][cell[2] * info["w"] + cell[1]]) for cell in {*after, *before}
                       if after.get(cell) != before.get(cell)}
            self.project.paint_layers(stroke["key"], [(stroke["layers"][one], x, y, word) for (one, x, y), word in changes.items()],
                                      expected_hash=digest(self.current.source), expected_index_hash=self.current.ref.index_hash)
        except FAILURES as exc:
            self.error(exc)
            return
        stroke["now"] = after
        for x, y in {cell[1:] for cell in changes}:
            self.redraw_cell(x, y)

    def terrain_release(self):
        stroke, self.terrain_stroke = self.terrain_stroke, None
        if not stroke or not stroke["now"]:
            return
        width, layers = self.current.info["w"], stroke["layers"]
        changes = [(layers[one], x, y, stroke["words"][one][y * width + x], word) for (one, x, y), word in stroke["now"].items()]
        self.remember(("multilayer stamp", stroke["key"], (digest(self.current.source), self.current.ref.index_hash), changes, None))
        edges = len({cell[1:] for cell in stroke["now"]} - stroke["cells"])
        self.status.set(f"Terrain on {stroke['key']}: {len(stroke['cells'])} tiles and {edges} edges")
