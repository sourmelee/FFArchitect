"""Encounter editor: how often battles start on a map, where, and which ones."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from ...core.map_surface import ChunkedSurface
from .authoring import FAILURES, Authoring, NumberField, RowList
from .destination_picker import preview_map
from .encounters import MAX_AREAS, OPERATION, Area, Encounters, average_steps

SELECTED, OTHER, POINT = "#ffe060", "#66e5ff", "#ff7ad9"


class EncounterEditor(Authoring):
    KEY, TITLE = "encounters", "Random encounters"
    OPERATION = OPERATION
    SIZE, LEAST = "1280x800", (960, 560)

    def __init__(self, app):
        super().__init__(app)
        self.key = self.m = self.now = None
        self.point = None                    # the tile the chances are for
        self.start = None                    # first tile of a rectangle being drawn
        self.sizes = None                    # {map key: (areas, rate)}, read once and kept up to date
        panes = ttk.Panedwindow(self.outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, middle, right = ttk.Frame(panes), ttk.Frame(panes, padding=(8, 0)), ttk.Frame(panes)
        for frame, weight in ((left, 2), (middle, 4), (right, 4)):
            panes.add(frame, weight=weight)
        self.query, self.which = tk.StringVar(self), tk.StringVar(self, value="Maps with encounters")
        search = ttk.Entry(left, textvariable=self.query)
        search.pack(fill="x")
        self.query.trace_add("write", lambda *_: self.fill_maps())
        box = ttk.Combobox(left, textvariable=self.which, values=("Maps with encounters", "All maps"), state="readonly")
        box.pack(fill="x", pady=4)
        box.bind("<<ComboboxSelected>>", lambda _event: self.fill_maps())
        self.maps = RowList(left, (("Map", 160), ("Number", 70), ("Areas", 45), ("Rate", 40)), self.map_chosen)
        self.maps.pack(fill="both", expand=True)

        self.heading = tk.StringVar(self)
        head = ttk.Frame(middle)
        head.pack(fill="x")
        ttk.Button(head, text="Open the map", command=self.open_map).pack(side="right")
        ttk.Label(head, textvariable=self.heading, wraplength=300, justify="left").pack(side="left")
        tools = ttk.Frame(middle)
        tools.pack(side="bottom", fill="x", pady=(4, 0))
        self.draw = tk.BooleanVar(self, value=False)
        self.draw_button = ttk.Checkbutton(tools, text="Draw the selected areas", variable=self.draw)
        self.draw_button.pack(side="left")
        self.whole_button = ttk.Button(tools, text="Whole map", command=self.whole_map)
        self.whole_button.pack(side="left", padx=8)
        area = ttk.Frame(middle)
        area.pack(fill="both", expand=True, pady=(4, 0))
        self.canvas = tk.Canvas(area, background="#252a32", highlightthickness=0, width=420)
        self.surface = ChunkedSurface(self.canvas)
        across = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview)
        down = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=lambda a, b: (across.set(a, b), self.surface.schedule()),
                              yscrollcommand=lambda a, b: (down.set(a, b), self.surface.schedule()))
        self.canvas.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.canvas.bind("<Configure>", lambda _event: self.surface.schedule())
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Button-2>", lambda event: self.canvas.scan_mark(event.x, event.y))
        self.canvas.bind("<B2-Motion>", lambda event: self.canvas.scan_dragto(event.x, event.y, gain=1))

        rate = ttk.LabelFrame(right, text="How often", padding=6)
        rate.pack(fill="x")
        row = ttk.Frame(rate)
        row.pack(fill="x")
        self.rate = NumberField(row, "Rate", 0, 255, lambda value: self.change(rate=value)).pack()
        self.often = tk.StringVar(self)
        ttk.Label(row, textvariable=self.often, wraplength=310, justify="left").pack(side="left", fill="x")
        box = ttk.LabelFrame(right, text="Which battles, and where", padding=6)
        box.pack(fill="both", expand=True, pady=(8, 0))
        self.chance_note = tk.StringVar(self)
        ttk.Label(box, textvariable=self.chance_note, wraplength=480, justify="left").pack(fill="x")
        self.areas = RowList(box, (("Battle", 200), ("Weight", 55), ("Chance", 60), ("Tiles", 120)), self.show_selected,
                             self.choose_battle, 12, "extended")
        self.areas.pack(fill="both", expand=True, pady=4)
        buttons = ttk.Frame(box)
        buttons.pack(fill="x")
        self.buttons = {}
        for key, text, command in (("add", "Add...", self.add), ("battle", "Choose battle...", self.choose_battle),
                                   ("edit", "Edit battle...", self.edit_battle), ("remove", "Remove", self.remove)):
            self.buttons[key] = ttk.Button(buttons, text=text, command=command)
            self.buttons[key].pack(side="left", padx=(0, 6))
        weight, place = ttk.Frame(box), ttk.Frame(box)
        for frame in (weight, place):
            frame.pack(fill="x", pady=(6, 0))
        self.fields = {name: NumberField(row, label, low, 255, lambda value, n=name: self.change_selected(**{n: value}), 4).pack()
                       for name, label, low, row in (("weight", "Weight", 0, weight), ("x", "X", 0, place), ("y", "Y", 0, place),
                                                     ("w", "Width", 1, place), ("h", "Height", 1, place))}
        ttk.Label(box, text="Select several areas with Ctrl or Shift to give them the same place or weight.",
                  wraplength=480).pack(anchor="w", pady=(4, 0))
        self.refresh()
        search.focus_set()

    # ---- maps -------------------------------------------------------------------
    def refresh(self):
        if self.sizes is None:
            self.sizes = {}
            for key in self.project.maps:
                try:
                    self.read_size(self.project.map(key))
                except FAILURES:
                    continue
        for key in {self.key, *(key for key, edit in self.project.edits.items() if edit["encounters"]),
                    *getattr(self, "edited", ())} - {None}:
            self.read_size(self.project.map(key))
        self.edited = {key for key, edit in self.project.edits.items() if edit["encounters"]}
        self.fill_maps()
        if self.key is not None:
            self.load(self.key, keep=True)
        self.show_target()

    def maps_changed(self):
        """Maps came, went or have another size: read the list again."""
        self.sizes, self.edited, self.m = None, (), None
        if self.key not in self.project.maps:
            self.key = self.now = None
            self.surface.clear()
        self.refresh()

    def read_size(self, m):
        now = self.project.encounters(m)
        self.sizes[m.ref.key] = len(now.areas), now.rate

    def fill_maps(self):
        words, every, rows = self.query.get().casefold().split(), self.which.get() == "All maps", []
        names = self.app.namer()
        for key, (areas, rate) in self.sizes.items():
            name = names.name(("map", key))
            if (every or areas or key == self.key) and all(word in f"{name} {key}".casefold() for word in words):
                rows.append((key, (name, key, areas, rate), None))
        rows.sort(key=lambda row: (tuple(map(int, row[0].split(":")))))
        self.maps.fill(rows, (self.key,))
        if self.key is None and rows:
            self.maps.select((rows[0][0],))

    def map_chosen(self):
        key = self.maps.selected()
        if key is not None and key != self.key:
            self.load(key)

    def show(self, key, area=None):
        """Go to a map, and to one of its areas."""
        self.query.set("")
        if key != self.key:
            self.load(key)
        self.fill_maps()
        if area is not None:
            self.areas.select((area,))
            self.show_selected()

    def load(self, key, keep=False):
        """Read a map; ``keep`` leaves the picture and the selection when only the numbers changed."""
        try:
            m = self.project.map(key)
            now = self.project.encounters(m)
        except FAILURES as exc:
            self.app.error(exc)
            return
        same = keep and self.m is not None and self.key == key
        self.key, self.m, self.now = key, m, now
        if not same:
            self.point = None
            self.canvas.delete("overlay")
            try:
                preview = preview_map(self.project, self.app.assets, m)
                self.surface.reset(preview.width, preview.height, preview.px, preview.compose)
                self.surface.refresh()
                self.canvas.xview_moveto(0)
                self.canvas.yview_moveto(0)
            except FAILURES as exc:
                self.surface.clear()
                self.heading.set(f"No picture of this map: {exc}")
        names = self.app.namer()
        self.heading.set(f"{names.name(('map', key))} [{key}], {m.info['w']} × {m.info['h']} tiles")
        self.show_all(() if not same else None)

    # ---- the shown map ------------------------------------------------------------
    def battle_name(self, ident) -> str:
        """The battle in the list of this chapter, or where else the number exists."""
        group = self.m.ref.group
        name = self.app.namer().name(("formation", group, ident))
        if name:
            return f"{name}  [{ident}]"
        elsewhere = [bank for bank, number in self.app.namer().formations() if number == ident]
        return f"Battle {ident}: not in this chapter's list" + (f" (in {len(elsewhere)} others)" if elsewhere else "")

    def show_all(self, select=None):
        now = self.now
        self.rate.show(now.rate, self.writable)
        steps = average_steps(now.rate)
        if not now.areas:
            self.often.set("This map has no encounter areas.")
        elif steps is None:
            self.often.set("Rate 0: no battles, unless an event changes the rate.")
        else:
            self.often.set(f"About one battle every {round(steps)} steps, never in the first 5. The game's own maps use 3 to 10.")
        chances = now.drawn_at(*self.point) if self.point is not None else {}
        self.chance_note.set(
            f"Chance: how often each battle comes when one starts on tile {self.point[0]}, {self.point[1]}." if self.point else
            "Click a tile on the map to see which battles can start there and how often each one comes.")
        self.areas.fill([(i, (self.battle_name(a.formation), a.weight, f"{chances[i]:.0%}" if i in chances else "",
                              f"{a.x}, {a.y}, {a.w} × {a.h}"), None) for i, a in enumerate(now.areas)], select)
        if now.areas and not self.areas.selected_all():
            self.areas.select((0,))
        self.show_selected()

    def show_selected(self):
        chosen, able = [i for i in self.areas.selected_all() if i < len(self.now.areas)], self.writable
        first = self.now.areas[chosen[0]] if chosen else None
        for name, field in self.fields.items():
            field.show(getattr(first, name) if first else None, able)
        for key, on in (("add", len(self.now.areas) < MAX_AREAS), ("battle", len(chosen) == 1), ("edit", len(chosen) == 1),
                        ("remove", bool(chosen))):
            self.buttons[key].configure(state="normal" if on and (able or key == "edit") else "disabled")
        for button in (self.draw_button, self.whole_button):
            button.configure(state="normal" if chosen and able else "disabled")
        self.draw_overlay(chosen)

    def draw_overlay(self, chosen=()):
        self.canvas.delete("overlay")
        px = self.surface.px
        if not px:
            return
        groups = {}
        for i, a in enumerate(self.now.areas):
            groups.setdefault((a.x, a.y, a.w, a.h), []).append(i)
        for (x, y, w, h), members in sorted(groups.items(), key=lambda item: any(i in chosen for i in item[1])):
            on = any(i in chosen for i in members)
            self.canvas.create_rectangle(x * px + 1, y * px + 1, (x + w) * px - 2, (y + h) * px - 2, tags="overlay",
                                         outline=SELECTED if on else OTHER, width=3 if on else 1)
        if self.point is not None:
            x, y = self.point
            self.canvas.create_rectangle(x * px, y * px, (x + 1) * px, (y + 1) * px, outline=POINT, width=2, tags="overlay")

    # ---- the map picture ------------------------------------------------------------
    def tile(self, event):
        px = self.surface.px
        if not px or self.m is None:
            return None
        x, y = int(self.canvas.canvasx(event.x) // px), int(self.canvas.canvasy(event.y) // px)
        return min(max(x, 0), self.m.info["w"] - 1), min(max(y, 0), self.m.info["h"] - 1)

    def press(self, event):
        tile = self.tile(event)
        if tile is None:
            return
        if self.draw.get() and self.areas.selected_all() and self.writable:
            self.start = tile
            self.drag(event)
            return
        self.point = tile
        self.show_all()

    def rectangle(self, tile):
        (x0, y0), (x1, y1) = self.start, tile
        return min(x0, x1), min(y0, y1), abs(x1 - x0) + 1, abs(y1 - y0) + 1

    def drag(self, event):
        if self.start is None:
            return
        x, y, w, h = self.rectangle(self.tile(event))
        px = self.surface.px
        self.canvas.delete("drawing")
        self.canvas.create_rectangle(x * px, y * px, (x + w) * px, (y + h) * px, outline=SELECTED, width=3, dash=(6, 3),
                                     tags=("overlay", "drawing"))

    def release(self, event):
        if self.start is None:
            return
        x, y, w, h = self.rectangle(self.tile(event))
        self.start = None
        self.canvas.delete("drawing")
        self.draw.set(False)
        self.change_selected(x=x, y=y, w=min(w, 255), h=min(h, 255))

    # ---- changes ----------------------------------------------------------------------
    def change(self, rate=None, areas=None) -> bool:
        new = Encounters(self.now.rate if rate is None else rate, self.now.areas if areas is None else tuple(areas))
        return self.author("encounters", self.key, new)

    def change_selected(self, **values) -> bool:
        chosen = self.areas.selected_all()
        return bool(chosen) and self.change(areas=[replace(a, **values) if i in chosen else a for i, a in enumerate(self.now.areas)])

    def whole_map(self):
        self.change_selected(x=0, y=0, w=min(self.m.info["w"], 255), h=min(self.m.info["h"], 255))

    def ask_battle(self, current=None):
        from .battle_editor import choose_battle
        found = choose_battle(self, self.app, self.m.ref.group, current)
        return found[1] if found is not None else None

    def add(self):
        ident = self.ask_battle()
        if ident is None:
            return
        chosen = self.areas.selected_all()
        like = self.now.areas[chosen[0]] if chosen else Area(0, 10, 0, 0, min(self.m.info["w"], 255), min(self.m.info["h"], 255))
        if self.change(areas=(*self.now.areas, replace(like, formation=ident))):
            self.areas.select((len(self.now.areas) - 1,))
            self.show_selected()

    def choose_battle(self):
        chosen = self.areas.selected_all()
        if len(chosen) == 1 and self.writable:
            ident = self.ask_battle(self.now.areas[chosen[0]].formation)
            if ident is not None:
                self.change_selected(formation=ident)

    def remove(self):
        chosen = self.areas.selected_all()
        if chosen:
            self.change(areas=[a for i, a in enumerate(self.now.areas) if i not in chosen])

    # ---- elsewhere ----------------------------------------------------------------------
    def edit_battle(self):
        chosen = self.areas.selected_all()
        if chosen:
            self.app.open_formation(self.m.ref.group, self.now.areas[chosen[0]].formation)

    def open_map(self):
        try:
            chosen = self.areas.selected_all()
            cells = None
            if chosen:
                a = self.now.areas[chosen[0]]
                cells = a.x, a.y, a.w, a.h
            self.app.open_map_location(self.key, cells=cells)
        except FAILURES as exc:
            self.app.error(exc)

    def destroy(self):
        self.surface.clear()
        super().destroy()
