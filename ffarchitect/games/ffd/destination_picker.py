"""Read-only graphical destination selection for direct map-transfer operands."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from PIL import Image

from .catalogs import map_label
from .event_commands import command_fields, is_travel
from ...core.map_surface import ChunkedSurface
from .pickers import choose_label
from .project import digest


def direct_transfer(packet):
    return is_travel(packet) or (len(packet) == 12 and packet[0] == 0x41 and
            {"Map ID", "X coordinate", "Y coordinate"}.issubset(
                f.name for f in command_fields(packet)))


def destination_choices(app, bank):
    """Exclude duplicate IDs: only the ID, not pack identity, is encoded."""
    refs = [ref for ref in app.project.maps.values()
            if ref.group == bank and 0 <= ref.map_id <= 32767]
    counts = Counter(ref.map_id for ref in refs)
    return {map_label(app, ref.key): ref.key for ref in refs if counts[ref.map_id] == 1}


def tileset_sheet(assets, info, slot):
    ident, variant = info[f"mc_id_slot{slot}"], info[f"variant_slot{slot}"]
    if ident < 0:
        return None
    image = assets.image(f"mc{ident}_{variant}")
    if image is None:
        raise ValueError(f"Missing or invalid tileset mc{ident}_{variant}.dat/.png")
    if image.width < 16 or image.height < 16:
        raise ValueError(f"Invalid tileset dimensions for mc{ident}_{variant}")
    return image, 32 if image.width >= 512 else 16


@dataclass(frozen=True)
class MapPreview:
    """Static tile composite at the native tile size, composed per chunk on demand."""
    width: int
    height: int
    px: int
    compose: object          # compose(x0, y0, x1, y1) -> RGBA image of those cells

    def image(self):
        """Whole map (small maps and tests only)."""
        return self.compose(0, 0, self.width, self.height)


def preview_map(project, assets, m):
    """Static tile preview of a destination map using the effective project edits.

    Shown at 1x the native tile size (pixel art is never downscaled); the
    picker renders only the chunks in view.
    """
    w, h = m.info["w"], m.info["h"]
    sheets = {slot: tileset_sheet(assets, m.info, slot) for slot in (0, 1)}
    px = max((sheet[1] for sheet in sheets.values() if sheet is not None), default=16)
    snapshot = project.tile_snapshot(m)
    layers = [layer for layer, offset in enumerate(m.offsets) if offset is not None]
    cache = {}
    for word in {snapshot.tile(layer, i % w, i // w) for layer in layers for i in range(w*h)}:
        if not word:
            continue
        slot, tile = word >> 8, word & 255
        sheet = sheets.get(slot)
        if sheet is None:
            raise ValueError(f"Unavailable destination tileset slot {slot}")
        image, size = sheet
        cols = image.width // size
        if not cols or (tile // cols + 1)*size > image.height or px % size:
            raise ValueError(f"Tile {tile} outside destination tileset")
        sx, sy = tile % cols * size, tile // cols * size
        cache[word] = image.crop((sx, sy, sx+size, sy+size)).resize((px, px), Image.Resampling.NEAREST)

    def compose(x0, y0, x1, y1):
        out = Image.new("RGBA", ((x1-x0)*px, (y1-y0)*px), (0, 0, 0, 255))
        for layer in layers:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    word = snapshot.tile(layer, x, y)
                    if word:
                        out.alpha_composite(cache[word], ((x-x0)*px, (y-y0)*px))
        return out

    return MapPreview(w, h, px, compose)


class CoordinatePicker(tk.Toplevel):
    def __init__(self, parent, preview, title, initial=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.geometry("760x600")
        self.minsize(420, 320)
        self.result = None
        self.point = None
        self.px = preview.px
        self.width, self.height = preview.width, preview.height
        frame = ttk.Frame(self, padding=8)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Click a destination tile. Static map preview only; "
                  "passability, event state and runtime bank are not verified.",
                  wraplength=680).pack(anchor="w")
        area = ttk.Frame(frame)
        area.pack(fill="both", expand=True, pady=6)
        self.canvas = tk.Canvas(area, background="#252a32", highlightthickness=0)
        ys = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        xs = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview)
        self.surface = ChunkedSurface(self.canvas)
        self.canvas.configure(xscrollcommand=lambda a, b: (xs.set(a, b), self.surface.schedule()),
                              yscrollcommand=lambda a, b: (ys.set(a, b), self.surface.schedule()))
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.surface.reset(preview.width, preview.height, preview.px, preview.compose)
        self.surface.refresh()
        self.canvas.bind("<Configure>", lambda _event: self.surface.schedule())
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Button-2>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B2-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        self.note = ttk.Label(buttons, text="No destination selected")
        self.note.pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        self.confirm = ttk.Button(buttons, text="Choose tile", command=self.accept, state="disabled")
        self.confirm.pack(side="right", padx=6)
        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<Return>", self.accept)
        if initial is not None:
            self.mark(*initial)

    def mark(self, x, y):
        if not (0 <= x < self.width and 0 <= y < self.height):
            return
        self.point = (x, y)
        self.canvas.delete("destination")
        p = self.px
        self.canvas.create_rectangle(x*p, y*p, (x+1)*p, (y+1)*p,
                                     outline="#66e5ff", width=2, tags="destination")
        self.note.configure(text=f"Tile {x}, {y}")
        self.confirm.configure(state="normal")

    def click(self, event):
        self.mark(int(self.canvas.canvasx(event.x) // self.px),
                  int(self.canvas.canvasy(event.y) // self.px))

    def accept(self, _event=None):
        if self.point is not None:
            self.result = self.point
            self.destroy()
        return "break"


def choose_destination(parent, app, bank, map_id, x, y):
    choices = destination_choices(app, bank)
    current = next((name for name, key in choices.items()
                    if app.project.maps[key].map_id == map_id), "")
    label = choose_label(parent, f"Choose destination map — candidate bank {bank}", choices, current)
    if label is None:
        return None
    project = app.project
    key = choices[label]
    m = project.map(key)
    preview = preview_map(project, app.assets, m)
    initial = (x, y) if m.ref.map_id == map_id else None
    dialog = CoordinatePicker(parent, preview, label, initial)
    previous = parent.grab_current()
    dialog.wait_visibility()
    dialog.grab_set()
    parent.wait_window(dialog)
    if previous is not None and previous.winfo_exists():
        previous.grab_set()
    if dialog.result is None or app.project is not project:
        return None
    fresh = project.map(key)
    if digest(fresh.raw) != digest(m.raw) or fresh.ref.index_hash != m.ref.index_hash:
        raise ValueError("Destination map changed while selecting; reopen the picker")
    return m.ref.map_id, *dialog.result
