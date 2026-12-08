"""Viewport-chunked map rendering at whole-number zoom.

The map canvas shows native tiles at 1x, 2x or 3x their own size (nearest
neighbour, integer factors only). A 255 x 250 world map is 8,160 x 8,000
pixels at 1x, too large for one image, so the surface composes
``CHUNK_TILES`` x ``CHUNK_TILES`` tile chunks on demand for the visible part of
the canvas (plus a margin) and drops the least recently used chunks outside it
once a pixel budget is exceeded. Each realized chunk keeps its static PIL
image (``base``) and a Tk photo that animation previews may overwrite.
"""
from __future__ import annotations

from collections import OrderedDict

from PIL import ImageTk

from .map_render import CHUNK_TILES, chunk_bounds, chunk_key, upload_region

ZOOM_FACTORS = (1, 2, 3)
PIXEL_BUDGET = 40_000_000      # realized chunk pixels kept beyond the visible set
MARGIN_PX = 256


class ChunkedSurface:
    def __init__(self, canvas, budget=PIXEL_BUDGET, margin=MARGIN_PX):
        self.canvas = canvas
        self.budget = budget
        self.margin = margin
        self.compose = None
        self.width = self.height = self.px = 0
        self.chunks = OrderedDict()    # key -> [base image, photo, canvas item]
        self.pending = None

    # -- lifetime -----------------------------------------------------------
    def reset(self, width, height, px, compose):
        """Start a new map view; ``compose(x0, y0, x1, y1)`` returns chunk pixels."""
        self.clear()
        self.width, self.height, self.px, self.compose = width, height, px, compose
        self.canvas.configure(scrollregion=(0, 0, width * px, height * px))

    def clear(self):
        if self.pending is not None:
            try:
                self.canvas.after_cancel(self.pending)
            except Exception:
                pass
            self.pending = None
        self.canvas.delete("map-chunk")
        self.chunks.clear()
        self.compose = None
        self.width = self.height = self.px = 0

    @property
    def active(self):
        return self.compose is not None

    @property
    def pixel_size(self):
        return self.width * self.px, self.height * self.px

    # -- realization --------------------------------------------------------
    def visible_keys(self):
        if not self.active:
            return set()
        px, step = self.px, CHUNK_TILES * self.px
        left = max(0, self.canvas.canvasx(0) - self.margin)
        top = max(0, self.canvas.canvasy(0) - self.margin)
        right = self.canvas.canvasx(max(1, self.canvas.winfo_width())) + self.margin
        bottom = self.canvas.canvasy(max(1, self.canvas.winfo_height())) + self.margin
        max_x, max_y = (self.width - 1) // CHUNK_TILES, (self.height - 1) // CHUNK_TILES
        x0, y0 = int(left // step), int(top // step)
        x1 = min(max_x, int(min(right, self.width * px - 1) // step))
        y1 = min(max_y, int(min(bottom, self.height * px - 1) // step))
        return {(cx, cy) for cy in range(min(y0, max_y), y1 + 1) for cx in range(min(x0, max_x), x1 + 1)}

    def schedule(self):
        if self.pending is None and self.active:
            self.pending = self.canvas.after_idle(self.refresh)

    def refresh(self):
        self.pending = None
        if not self.active:
            return
        visible = self.visible_keys()
        for key in sorted(visible):
            self.realize(key)
            self.chunks.move_to_end(key)
        self.evict(visible)

    def realize(self, key):
        if key in self.chunks:
            return self.chunks[key]
        x0, y0, x1, y1 = chunk_bounds(key, self.width, self.height)
        base = self.compose(x0, y0, x1, y1)
        expected = ((x1 - x0) * self.px, (y1 - y0) * self.px)
        if base.size != expected:
            raise ValueError(f"Chunk {key} composed at {base.size}, expected {expected}")
        photo = ImageTk.PhotoImage(base, master=self.canvas)
        item = self.canvas.create_image(x0 * self.px, y0 * self.px, image=photo, anchor="nw",
                                        tags=("map-image", "map-chunk"))
        self.canvas.tag_lower(item)
        self.chunks[key] = [base, photo, item]
        return self.chunks[key]

    def evict(self, keep):
        used = sum(b.width * b.height for b, _, _ in self.chunks.values())
        for key in list(self.chunks):
            if used <= self.budget:
                break
            if key in keep:
                continue
            base, _photo, item = self.chunks.pop(key)
            self.canvas.delete(item)
            used -= base.width * base.height

    # -- edits and previews -------------------------------------------------
    def base(self, key):
        entry = self.chunks.get(key)
        return entry[0] if entry else None

    def upload(self, key, image, x=0, y=0):
        """Overwrite part of a realized chunk's photo (not its base)."""
        entry = self.chunks.get(key)
        if entry is not None:
            upload_region(entry[1], image, x, y, self.canvas)

    def update_cell(self, x, y, tile):
        """Replace one cell's static pixels if its chunk is realized."""
        key = chunk_key(x, y)
        entry = self.chunks.get(key)
        if entry is None:
            return False
        x0, y0, _x1, _y1 = chunk_bounds(key, self.width, self.height)
        lx, ly = (x - x0) * self.px, (y - y0) * self.px
        entry[0].paste(tile, (lx, ly))
        upload_region(entry[1], tile, lx, ly, self.canvas)
        return True

    def restore(self):
        """Show the static pixels again after an animation preview."""
        for base, photo, _item in self.chunks.values():
            photo.paste(base)

    def pixel(self, x, y):
        """Static map pixel at canvas coordinates (realizing its chunk)."""
        key = chunk_key(x // self.px, y // self.px)
        x0, y0, _x1, _y1 = chunk_bounds(key, self.width, self.height)
        return self.realize(key)[0].getpixel((x - x0 * self.px, y - y0 * self.px))

    def shown_pixel(self, x, y):
        """Displayed photo pixel (RGB) at canvas coordinates."""
        key = chunk_key(x // self.px, y // self.px)
        x0, y0, _x1, _y1 = chunk_bounds(key, self.width, self.height)
        photo = self.realize(key)[1]
        return tuple(photo.tk.call(str(photo), "get", x - x0 * self.px, y - y0 * self.px))
