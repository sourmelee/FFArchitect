"""Map overview: the game's own minimap colours at a whole-number scale.

The overview is a data view, not a reduced copy of the tile art (pixel art is
never shown at a non-integer scale). It is the image the engine builds for its
field minimap: ``FieldClass::CreateMiniMapImage``, one colour per cell of
layer 0 from the chip's minimap class (capk word 9) through ``field_constant``
0xb8 (class to palette index) and 0xab/0xac (the palette); colour 0 is
transparent. FFOracle's ``ffd.field.chips.minimap_pixels`` implements it
(ARM-verified, ``maps.md`` "Minimap"); FFArchitect only feeds it the effective
layer-0 tiles of the open project, so edits show at once, whereas the game
rebuilds its minimap only on map load or a view switch.

Maps whose chips define no minimap class (towns and interiors, where the game
shows no minimap) fall back to a passage schematic of layer 0, the engine's
collision layer (FFOracle ``maps.md`` "Cell flags"): black no tile, grey
attributes unknown, dark blocked (``flags & 3 == 1``), red damage floor (0x10),
blue wading (0x100), otherwise a light colour per chip battle-background ID
(not a decoded terrain type). Flag 0x400 only selects the water battle
background and is not shown. The frame title names the view in use.

Each cell is ``scale`` x ``scale`` pixels, the largest whole number that fits
``LIMIT`` (at least 1; the largest retail map, 255 x 250, fits at 1). A panel
narrower than the image shows a whole-pixel window that follows the viewport.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

LIMIT = 256
BACKING = (0, 0, 0, 255)
EMPTY = (0, 0, 0)
UNKNOWN = (110, 110, 120)
BLOCKED = (38, 38, 46)
DAMAGE = (220, 80, 60)
WADING = (70, 140, 230)
GAME_MINIMAP = "Map overview \u2014 game minimap"
PASSAGE_VIEW = "Map overview \u2014 passage (layer 0)"


def cell_colour(word, cell):
    """Passage-schematic colour of one layer-0 cell (fallback view)."""
    if not word:
        return EMPTY
    if cell is None or cell.flags is None:
        return UNKNOWN
    flags = cell.flags
    if flags & 0x10:
        return DAMAGE
    if flags & 0x100:
        return WADING
    if flags & 3 == 1:
        return BLOCKED
    # Light, earthy tones so open ground never reads as wading blue or damage red.
    ident, variant = cell.terrain
    n = ident * 37 + variant * 17
    return (150 + n % 90, 150 + (n * 3 + 47) % 90, 100 + (n * 7 + 89) % 70)


def minimap_image(width, height, tiles, capk, slots, const, wrap=(False, False)):
    """RGBA image (one pixel per cell) via FFOracle's CreateMiniMapImage model.

    ``tiles``: layer-0 chip words, row-major; ``slots``: ``{slot: mc}`` loaded
    from ``capk``; ``const``: ``field_constant.dat`` bytes.
    """
    from ffd.field.chips import ChipWorld, Layer, load_chip_attribute, minimap_pixels
    if len(tiles) != width * height:
        raise ValueError("Minimap tile count does not match the map size")
    layer = Layer(tiles=True, wrap_x=wrap[0], wrap_y=wrap[1], tile=list(tiles))
    world = ChipWorld(width, height, [layer], const=const)
    for slot, mc in slots.items():
        if mc is not None and mc >= 0 and capk:
            load_chip_attribute(world, capk, slot, mc)
    image = Image.frombytes("RGBA", (width, height), minimap_pixels(world, width, height))
    backed = Image.new("RGBA", image.size, BACKING)
    backed.alpha_composite(image)
    return backed.convert("RGB")


def overview_scale(width, height, limit=LIMIT):
    """Largest whole-number cell size that fits; never below 1."""
    if min(width, height, limit) <= 0:
        raise ValueError("Invalid overview dimensions")
    return max(1, min(limit // width, limit // height))


def overview_size(width, height, limit=LIMIT):
    scale = overview_scale(width, height, limit)
    return width * scale, height * scale


def centered_fraction(point, overview_extent, map_extent, view_extent):
    """Tk scroll fraction that centers a clicked overview coordinate."""
    if min(overview_extent, map_extent, view_extent) <= 0:
        return 0.0
    return max(0.0, min(max(0.0, 1 - view_extent / map_extent),
                        point / overview_extent - view_extent / (2 * map_extent)))


class MapOverview(ttk.LabelFrame):
    def __init__(self, parent, app):
        super().__init__(parent, text="Map overview")
        self.app = app
        self.photo = None
        self.image = None
        self.size = None
        self.scale = 1
        self.pending = None
        self.cells_dirty = set()
        self.canvas = tk.Canvas(self, width=180, height=180, background="#252525",
                                highlightthickness=0)
        self.canvas.pack(anchor="center")
        self.canvas.bind("<Button-1>", self.navigate)
        self.canvas.bind("<B1-Motion>", self.navigate)
        self.clear()

    def clear(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        self.photo = self.image = self.size = None
        self.cells_dirty.clear()
        self.canvas.delete("all")
        self.canvas.configure(width=180, height=180, scrollregion=(0, 0, 180, 180))
        self.canvas.xview_moveto(0)
        self.canvas.create_text(90, 90, text="Select a map", fill="#dddddd")
        self.configure(text="Map overview")

    def schedule(self):
        """Full rebuild (map, layer or visibility changed)."""
        self.cells_dirty.clear()
        self.size = None
        if self.pending is None:
            self.pending = self.after_idle(self.refresh)

    def update_cell(self, x, y):
        """Recolour one edited cell on the next idle pass."""
        if self.size is None:
            self.schedule()
            return
        self.cells_dirty.add((x, y))
        if self.pending is None:
            self.pending = self.after_idle(self.refresh)

    def refresh(self):
        self.pending = None
        a = self.app
        if not a.current or not a.surface.active:
            self.clear()
            return
        m = a.current
        w, h = m.info["w"], m.info["h"]
        if self.size is None or self.image is None or self.cells_dirty:
            snapshot = a.project.tile_snapshot(m)
            has_layer = bool(m.offsets) and m.offsets[0] is not None
            tiles = [snapshot.tile(0, x, y) if has_layer else 0 for y in range(h) for x in range(w)]
            header = 26                        # layer 0 record: wrap x / y at +5 / +6
            wrap = (bool(m.raw[header + 5]), bool(m.raw[header + 6])) if len(m.raw) > header + 6 else (False, False)
            slots = {slot: m.info.get(f"mc_id_slot{slot}") for slot in (0, 1)}
            try:
                self.image = minimap_image(w, h, tiles, a.assets.get("capk.dat") or b"", slots,
                                           a.assets.get("field_constant.dat") or b"", wrap)
                title = GAME_MINIMAP
                if self.image.getextrema() == ((0, 0), (0, 0), (0, 0)):
                    self.image = self.passage_image(snapshot, has_layer)
                    title = PASSAGE_VIEW
                self.configure(text=title)
            except (ValueError, IndexError, KeyError) as exc:
                self.clear()
                self.canvas.delete("all")
                self.canvas.create_text(90, 90, text=f"Minimap unavailable:\n{exc}", fill="#dddddd", width=170)
                return
            self.scale = overview_scale(w, h)
            self.size = overview_size(w, h)
        self.cells_dirty.clear()
        shown = self.image if self.scale == 1 else self.image.resize(self.size, Image.Resampling.NEAREST)
        self.photo = ImageTk.PhotoImage(shown, master=self.canvas)
        self.canvas.delete("all")
        # Never shrink the art: if the panel is narrower than the image,
        # show a whole-pixel window onto it and keep the viewport box in view.
        room = self.winfo_width() - 6
        room = room if room > 32 else LIMIT
        self.canvas.configure(width=min(self.size[0], room), height=min(self.size[1], LIMIT),
                              scrollregion=(0, 0, *self.size))
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.viewport()

    def passage_image(self, snapshot, has_layer):
        from .terrain_overlay import cell_at, layer_records
        a, m = self.app, self.app.current
        w, h = m.info["w"], m.info["h"]
        image = Image.new("RGB", (w, h), EMPTY)
        if not has_layer:
            return image
        try:
            records, _warnings = layer_records(a.assets, m)
        except (OSError, ValueError, KeyError):
            records = {}
        colours = []
        for y in range(h):
            for x in range(w):
                word = snapshot.tile(0, x, y)
                colours.append(cell_colour(word, cell_at(snapshot, m, 0, x, y, records) if word else None))
        image.putdata(colours)
        return image

    def viewport(self):
        self.canvas.delete("viewport")
        if self.size is None or not self.app.current:
            return
        w, h = self.size
        x0, x1 = self.app.canvas.xview()
        y0, y1 = self.app.canvas.yview()
        self.canvas.create_rectangle(x0*w, y0*h, max(x0*w+1, x1*w-1),
                                     max(y0*h+1, y1*h-1),
                                     outline="#ffff55", width=2, tags="viewport")
        shown = int(self.canvas.cget("width"))
        if shown < w:
            centre = (x0 + x1) / 2 * w
            self.canvas.xview_moveto(max(0.0, min(1 - shown / w, (centre - shown / 2) / w)))

    def navigate(self, event):
        if self.size is None or not self.app.current or not self.app.surface.active:
            return
        w, h = self.size
        px, py = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        if not (0 <= px < w and 0 <= py < h):
            return
        mw, mh = self.app.surface.pixel_size
        self.app.canvas.xview_moveto(centered_fraction(px, w, mw, self.app.canvas.winfo_width()))
        self.app.canvas.yview_moveto(centered_fraction(py, h, mh, self.app.canvas.winfo_height()))
        self.viewport()
