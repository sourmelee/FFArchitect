"""Read-only graphical destination selection for direct map-transfer operands."""
from __future__ import annotations

from collections import Counter
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk

from .catalogs import map_label
from .event_commands import command_fields
from .pickers import choose_label
from .project import digest


def direct_transfer(packet):
    return (len(packet) == 12 and packet[0] == 0x41 and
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


def preview_map(project, assets, m):
    """Render a bounded static tile composite using the effective project edits."""
    w, h = m.info["w"], m.info["h"]
    px = max(1, min(16, 2048 // max(w, h)))
    out = Image.new("RGBA", (w*px, h*px), (0, 0, 0, 255))
    sheets = {slot: tileset_sheet(assets, m.info, slot) for slot in (0, 1)}
    edit = project.edits.get(m.ref.key)
    if edit and (edit["chunk_hash"] != digest(m.raw) or edit["index_hash"] != m.ref.index_hash):
        raise ValueError("Destination map changed since it was edited")
    cells = edit["cells"] if edit else {}
    cache = {}
    for layer, offset in enumerate(m.offsets):
        if offset is None:
            continue
        for i in range(w*h):
            x, y = i % w, i // w
            word = cells.get(f"{layer}:{x}:{y}")
            if word is None:
                word = int.from_bytes(m.raw[offset+i*2:offset+i*2+2], "little")
            if not word:
                continue
            if word not in cache:
                slot, tile = word >> 8, word & 255
                sheet = sheets.get(slot)
                if sheet is None:
                    raise ValueError(f"Unavailable destination tileset slot {slot}")
                image, size = sheet
                cols = image.width // size
                if not cols or (tile // cols + 1)*size > image.height:
                    raise ValueError(f"Tile {tile} outside destination tileset")
                sx, sy = tile % cols * size, tile // cols * size
                cache[word] = image.crop((sx, sy, sx+size, sy+size)).resize(
                    (px, px), Image.Resampling.NEAREST)
            out.alpha_composite(cache[word], (x*px, y*px))
    return out, px


class CoordinatePicker(tk.Toplevel):
    def __init__(self, parent, image, px, title, initial=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.geometry("760x600")
        self.minsize(420, 320)
        self.result = None
        self.point = None
        self.px = px
        self.width, self.height = image.width // px, image.height // px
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
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set,
                              scrollregion=(0, 0, image.width, image.height))
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.photo = ImageTk.PhotoImage(image, master=self.canvas)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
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
    image, px = preview_map(project, app.assets, m)
    initial = (x, y) if m.ref.map_id == map_id else None
    dialog = CoordinatePicker(parent, image, px, label, initial)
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
