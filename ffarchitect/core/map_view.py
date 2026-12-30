"""Scrollable map view shared by editors with layered tile sheets."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageChops

from .map_surface import ChunkedSurface


def map_canvas(parent, viewport=None):
    """The canvas owns its chunks. Scrolling and resizing request only the visible ones."""
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    canvas = tk.Canvas(frame, background="#252525")
    surface = ChunkedSurface(canvas)
    ys = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
    xs = ttk.Scrollbar(frame, orient="horizontal", command=canvas.xview)

    def changed(scrollbar, first, last):
        scrollbar.set(first, last)
        if viewport is not None:
            viewport()
        surface.schedule()

    canvas.configure(yscrollcommand=lambda a, b: changed(ys, a, b),
                     xscrollcommand=lambda a, b: changed(xs, a, b))
    canvas.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    xs.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    canvas.bind("<Configure>", lambda _: surface.schedule(), add="+")
    canvas.bind("<Button-2>", lambda e: canvas.scan_mark(e.x, e.y))
    canvas.bind("<B2-Motion>", lambda e: canvas.scan_dragto(e.x, e.y, gain=1))
    canvas.bind("<Button-4>", lambda _: canvas.yview_scroll(-3, "units"))
    canvas.bind("<Button-5>", lambda _: canvas.yview_scroll(3, "units"))
    return canvas, surface


class TileView:
    """A tile word gives the sheet slot in its high byte and the tile in its low byte."""

    def __init__(self, sheets, px, layers, tile, overlay=None, *, columns=None, light=(), clip=False):
        self.sheets, self.px = sheets, px
        self.layers, self.tile, self.overlay = layers, tile, overlay
        self.columns = columns
        self.light = light
        self.clip = clip
        self.cache = {}

    def locate(self, word):
        slot, tile = word >> 8, word & 255
        sheet = self.sheets.get(slot)
        if sheet is None:
            raise ValueError(f"Map references unavailable sheet slot {slot}")
        image, size = sheet
        if self.px % size:
            raise ValueError(f"Sheet slot {slot} tile size {size} does not divide {self.px} px")
        cols = self.columns or image.width // size
        if not cols or cols * size > image.width or (not self.clip and (tile // cols + 1) * size > image.height):
            raise ValueError(f"Tile {tile} is outside sheet slot {slot}")
        return image, size, tile % cols * size, tile // cols * size

    def picture(self, word):
        if word not in self.cache:
            image, size, x, y = self.locate(word)
            self.cache[word] = image.crop((x, y, x + size, y + size)).resize(
                (self.px, self.px), Image.Resampling.NEAREST)
        return self.cache[word]

    def compose(self, x0, y0, x1, y1):
        px = self.px
        out = Image.new("RGBA", ((x1 - x0) * px, (y1 - y0) * px), (0, 0, 0, 255))
        for layer in self.layers:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    word = self.tile(layer, x, y)
                    if word:
                        point = ((x - x0) * px, (y - y0) * px)
                        tile = self.picture(word)
                        if layer in self.light:
                            # FFSeraph adds RGB wherever the source alpha is nonzero.
                            old = out.crop((*point, point[0] + px, point[1] + px))
                            mask = tile.getchannel("A").point(lambda a: 255 if a else 0)
                            out.paste(ImageChops.add(old, tile), point, mask)
                        else:
                            out.alpha_composite(tile, point)
        if self.overlay:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    picture = self.overlay(x, y, px)
                    if picture is not None:
                        out.alpha_composite(picture, ((x - x0) * px, (y - y0) * px))
        return out


def draw_grid(canvas, width, height, px):
    canvas.delete("tile-grid")
    for x in range(width + 1):
        canvas.create_line(x * px, 0, x * px, height * px, fill="#888888", tags="tile-grid")
    for y in range(height + 1):
        canvas.create_line(0, y * px, width * px, y * px, fill="#888888", tags="tile-grid")
    if canvas.find_withtag("map-image"):
        canvas.tag_raise("tile-grid", "map-image")
