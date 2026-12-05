"""Read-only map overview and viewport coordinate helpers."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk


def overview_size(width, height, limit=180):
    if min(width, height, limit) <= 0:
        raise ValueError("Invalid overview dimensions")
    scale = min(limit / width, limit / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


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
        self.size = None
        self.pending = None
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
        self.photo = None
        self.size = None
        self.canvas.delete("all")
        self.canvas.create_text(90, 90, text="Select a map", fill="#dddddd")

    def schedule(self):
        if self.pending is None:
            self.pending = self.after_idle(self.refresh)

    def refresh(self):
        self.pending = None
        if not self.app.current or getattr(self.app, "map_image", None) is None:
            self.clear()
            return
        image = self.app.map_image
        self.size = overview_size(*image.size)
        self.photo = ImageTk.PhotoImage(image.resize(self.size, Image.Resampling.NEAREST),
                                        master=self.canvas)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.viewport()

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

    def navigate(self, event):
        if self.size is None or not self.app.current:
            return
        w, h = self.size
        if not (0 <= event.x < w and 0 <= event.y < h):
            return
        mw, mh = self.app.map_image.size
        self.app.canvas.xview_moveto(centered_fraction(event.x, w, mw, self.app.canvas.winfo_width()))
        self.app.canvas.yview_moveto(centered_fraction(event.y, h, mh, self.app.canvas.winfo_height()))
        self.viewport()
