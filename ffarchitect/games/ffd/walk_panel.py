"""The Walking tab: where the party can walk, shown over the map and changed tile by tile.

The map shows what the game will do at each cell of one layer: the mark of the cell, or else what the tile's own
picture says (``tile_marks``). A stroke with the mouse is one step of Undo.
"""
from __future__ import annotations

import tkinter as tk
from collections import Counter
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from .authoring import FAILURES
from .event_adding import FOR_FFSERAPH
from .map_records import lowest_layer
from .terrain_overlay import cell_at, layer_records
from .tile_marks import BY_VALUE, MARKS

BLOCKED, SIDE, UNKNOWN = (235, 60, 60, 120), (235, 60, 60, 230), (150, 150, 160, 120)
TINTS = {5: (150, 90, 220, 110), 7: (255, 140, 40, 120), 8: (240, 200, 70, 120), 9: (60, 150, 245, 120), 11: (240, 120, 200, 100)}
INK, LIGHT = (20, 20, 24, 255), (255, 255, 255, 255)


def _sign(pen, px, value):
    """A small sign in the middle of the cell for the marks that say more than blocked."""
    c, r = px // 2, max(3, px // 5)
    if value == 2:
        pen.ellipse((c - r, c - r, c + r, c + r), outline=INK, fill=(70, 215, 110, 235))
    elif value in (6, 17):                          # a figure before a plate
        pen.rectangle((c - r, c - r, c + r, c + r // 2), fill=(90, 170, 250, 235), outline=INK)
        for step in range(1 if value == 6 else 2):
            pen.ellipse((c - 2 + 5 * step, c - 1, c + 2 + 5 * step, c + 3), fill=LIGHT, outline=INK)
            pen.rectangle((c - 2 + 5 * step, c + 3, c + 2 + 5 * step, c + r + 2), fill=LIGHT, outline=INK)
    elif value in (3, 4, 16):                       # stairs up or down
        up = value != 4
        steps = [(c - r + i * r * 2 // 3, c + r - (i if up else 2 - i) * r * 2 // 3) for i in range(3)]
        for x, y in steps:
            pen.rectangle((x, y - 1, x + r * 2 // 3, c + r), fill=LIGHT, outline=INK)


def cell_picture(cell, value, px) -> Image.Image | None:
    """What the overlay shows on one cell, or None for a plain free cell."""
    image = Image.new("RGBA", (px, px))
    pen = ImageDraw.Draw(image)
    if cell is None or cell.flags is None:
        pen.rectangle((0, 0, px, px), fill=UNKNOWN)
        return image
    blocked = cell.flags & 3 == 1 or not cell.flags & 2 and not cell.directions & 15
    if blocked:
        pen.rectangle((0, 0, px, px), fill=TINTS.get(value, BLOCKED))
        edge = max(2, px // 5)
        for line in ((edge, edge, px - edge - 1, px - edge - 1), (px - edge - 1, edge, edge, px - edge - 1)):
            pen.line(line, fill=SIDE, width=max(1, px // 16))
    elif value in TINTS:
        pen.rectangle((0, 0, px, px), fill=TINTS[value])
    if not blocked and not cell.flags & 2:                  # closed on some sides only
        wide = max(2, px // 10)
        for side, box in enumerate(((0, 0, px, wide - 1), (0, px - wide, px, px), (0, 0, wide - 1, px), (px - wide, 0, px, px))):
            if not cell.directions >> side & 1:
                pen.rectangle(box, fill=SIDE)
    _sign(pen, px, value)
    return image if image.getbbox() else None


class WalkPanel:
    """Part of the FFD window (``window.App``)."""

    def build_walk_tab(self, page):
        self.walk_mark, self.walk_level, self.walk_shape = tk.IntVar(value=1), tk.StringVar(), tk.StringVar(value="Pencil")
        self.walk_more = tk.BooleanVar(value=False)
        self.walk_stroke = self.walk_start = None
        self.walk_records, self.walk_note = {}, tk.StringVar()
        ttk.Label(page, wraplength=340, justify="left", text=(
            "Where the party can walk. Red is blocked; a red edge is closed on that side. Choose a mark and paint with it. "
            "Right-click takes the mark of a tile.")).pack(anchor="w", padx=4, pady=4)
        row = ttk.Frame(page)
        row.pack(fill="x", padx=4)
        ttk.Label(row, text="Party walks on layer").pack(side="left")
        self.walk_levels = ttk.Combobox(row, textvariable=self.walk_level, width=5, state="readonly")
        self.walk_levels.pack(side="left", padx=4)
        self.walk_levels.bind("<<ComboboxSelected>>", lambda _event: self.show_walking())
        row = ttk.Frame(page)
        row.pack(fill="x", padx=4, pady=4)
        for text in ("Pencil", "Rectangle"):
            ttk.Radiobutton(row, text=text, variable=self.walk_shape, value=text).pack(side="left", padx=(0, 8))
        self.walk_marks = ttk.LabelFrame(page, text="Marks", padding=4)
        self.walk_marks.pack(fill="x", padx=4, pady=4)
        self.walk_icons = []
        self.fill_walk_marks()
        ttk.Checkbutton(page, text="Show marks for bridges and hidden places", variable=self.walk_more,
                        command=self.fill_walk_marks).pack(anchor="w", padx=4)
        ttk.Button(page, text="Mark things as the game does...", command=self.advise_marks).pack(anchor="w", padx=4, pady=(6, 0))
        ttk.Label(page, textvariable=self.walk_note, wraplength=340, justify="left").pack(anchor="w", padx=4, pady=6)
        self.walk_mark.trace_add("write", lambda *_: self.show_walk_hint())
        self.show_walk_hint()

    def fill_walk_marks(self):
        from .terrain_overlay import Cell
        for child in self.walk_marks.winfo_children():
            child.destroy()
        self.walk_icons = []
        flags = {1: 1, 2: 2}
        for mark in MARKS:
            if not (mark.common or self.walk_more.get()):
                continue
            sample = Image.new("RGBA", (32, 32), (120, 160, 110, 255))
            picture = cell_picture(Cell(15, flags.get(mark.value, 0), (0, 0)), mark.value, 32)
            if picture is not None:
                sample.alpha_composite(picture)
            icon = ImageTk.PhotoImage(sample, master=self.walk_marks)
            self.walk_icons.append(icon)
            ttk.Radiobutton(self.walk_marks, text=" " + mark.title, image=icon, compound="left", variable=self.walk_mark,
                            value=mark.value).pack(anchor="w")

    def show_walk_hint(self):
        self.walk_note.set(BY_VALUE[self.walk_mark.get()].hint)

    # ---- showing ------------------------------------------------------------------------
    def walking(self) -> bool:
        return self.tabs.select() == str(self.walk_tab)

    def set_walk_levels(self):
        """The layers of the open map; the party starts on the one of the map's default place."""
        m = self.current
        levels = [str(i) for i, offset in enumerate(m.offsets) if offset is not None]
        self.walk_levels.configure(values=levels)
        start = str(m.info["spawn_layer"])
        self.walk_level.set(start if start in levels else levels[0] if levels else "")
        self.walk_records = {}

    def walk_picture(self, snapshot, x, y, px):
        """The overlay of one cell of the open map, or None."""
        layer = int(self.walk_level.get())
        if not self.walk_records:
            self.walk_records = layer_records(self.assets, self.current)[0]
        return cell_picture(cell_at(snapshot, self.current, layer, x, y, self.walk_records),
                            self.project.mark(self.current, layer, x, y), px)

    def show_walking(self):
        """Draw the map again, with or without the marks."""
        if self.current:
            self.refresh_layer_view()

    # ---- changing -----------------------------------------------------------------------
    def walk_cell(self, event):
        x, y = self.coords(event)
        return (x, y) if 0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"] else None

    def walk_press(self, event):
        self.walk_stroke = self.walk_start = None
        if not self.current or not self.walk_level.get() or (cell := self.walk_cell(event)) is None:
            return
        if not self.may_mark():
            return
        if self.walk_shape.get() == "Rectangle":
            self.walk_start = cell
            self.walk_drag(event)
        else:
            self.walk_stroke = {}
            self.mark_cells([cell])

    def may_mark(self, any_mark=False) -> bool:
        """Nothing unapplied is lost, and the user knows when this makes the project one for FFSeraph."""
        if self.refuse_drafts("marking tiles"):
            return False
        key, layer = self.current.ref.key, int(self.walk_level.get())
        try:
            if ((any_mark or self.walk_mark.get()) and self.project.marks_make_longer(self.current, layer) and not self.project.structural_changes()
                    and not messagebox.askokcancel("Tile marks", "This layer has no marks yet. " + FOR_FFSERAPH, parent=self)):
                return False
        except FAILURES as exc:
            self.error(exc)
            return False
        if (window := self.tool_window("event")) is not None and window.key == key:
            window.destroy()                        # it holds the bytes of the map from before
        return True

    def mark_cells(self, cells):
        """Paint now; the stroke remembers what every cell was before."""
        key, layer, value = self.current.ref.key, int(self.walk_level.get()), self.walk_mark.get()
        try:
            applied = self.project.set_marks(key, layer, [(x, y, value) for x, y in cells])
        except FAILURES as exc:
            self.walk_stroke = None
            self.error(exc)
            return
        for x, y, old, new in applied:
            self.walk_stroke[x, y] = self.walk_stroke.get((x, y), (old,))[0], new
        if applied:
            self.marks_changed(key, [(x, y) for x, y, _old, _new in applied])

    def marks_changed(self, key, cells):
        if not self.current or self.current.ref.key != key:
            return
        longer = len(self.current.raw)
        self.current = self.project.map(key)
        if len(self.current.raw) != longer:
            selection = self.event_list.curselection()
            self.load_events(selection[0] if selection else None)
        if len(cells) > 400:
            self.show_walking()
        else:
            for x, y in cells:
                self.redraw_cell(x, y)

    def advise_marks(self, sure=False):
        """Marks around signs, wells, trees and so on as the game's own maps have them, for cells without a mark."""
        if not self.current:
            return 0
        from .mark_advice import advice
        try:
            layer, found = lowest_layer(self.current.info), advice(self.project, self.current)
        except FAILURES as exc:
            self.error(exc)
            return 0
        if not found:
            self.status.set("The game's maps have no other marks for the things on this map.")
            return 0
        kinds = Counter(BY_VALUE[value].title.lower() for _x, _y, value in found)
        self.walk_level.set(str(layer))
        if not sure and not messagebox.askokcancel("Mark things as the game does", (
                f"The game's own maps with these tiles mark {len(found)} more tile{'s' if len(found) > 1 else ''} of this map: "
                + ", ".join(f"{n} {kind}" for kind, n in kinds.most_common()) + ". Set these marks?"), parent=self):
            return 0
        if not self.may_mark(True):
            return 0
        key = self.current.ref.key
        try:
            applied = self.project.set_marks(key, layer, found)
        except FAILURES as exc:
            self.error(exc)
            return 0
        self.remember(("marks", key, (layer,), applied, None))
        self.marks_changed(key, [(x, y) for x, y, _old, _new in applied])
        self.status.set(f"Marked {len(applied)} tiles of {key} as the game does")
        return len(applied)

    def walk_drag(self, event):
        if self.walk_start is not None:
            x1, y1, x2, y2 = self.rectangle_bounds(self.walk_start, event)
            px = self.tile_px
            self.canvas.delete("rectangle-preview")
            self.canvas.create_rectangle(x1 * px, y1 * px, (x2 + 1) * px, (y2 + 1) * px, outline="#ffff00", width=2,
                                         tags="rectangle-preview")
        elif self.walk_stroke is not None and (cell := self.walk_cell(event)) is not None:
            self.mark_cells([cell])

    def walk_release(self, event):
        if self.walk_start is not None:
            x1, y1, x2, y2 = self.rectangle_bounds(self.walk_start, event)
            self.walk_start, self.walk_stroke = None, {}
            self.canvas.delete("rectangle-preview")
            self.mark_cells([(x, y) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1)])
        stroke, self.walk_stroke = self.walk_stroke, None
        changes = [(x, y, old, new) for (x, y), (old, new) in (stroke or {}).items() if old != new]
        if changes:
            key, layer = self.current.ref.key, int(self.walk_level.get())
            self.remember(("marks", key, (layer,), changes, None))
            self.status.set(f"{BY_VALUE[self.walk_mark.get()].title}: {len(changes)} tile{'s' if len(changes) > 1 else ''} on {key}, layer {layer}")

    def walk_pick(self, event):
        """Right click: go on with the mark of this tile."""
        if self.current and self.walk_level.get() and (cell := self.walk_cell(event)) is not None:
            value = self.project.mark(self.current, int(self.walk_level.get()), *cell)
            if value in BY_VALUE:
                if not BY_VALUE[value].common and not self.walk_more.get():
                    self.walk_more.set(True)
                    self.fill_walk_marks()
                self.walk_mark.set(value)

    def restore_marks(self, key, layer, changes, reverse):
        self.project.set_marks(key, layer, [(x, y, old if reverse else new) for x, y, old, new in changes],
                               expected={(x, y): new if reverse else old for x, y, old, new in changes})
        self.marks_changed(key, [(x, y) for x, y, _old, _new in changes])
