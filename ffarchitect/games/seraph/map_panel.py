"""Neutral-core map browsing, painting and collision marks."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from ...core.map_view import TileView, draw_grid, map_canvas
from ...shell import FAILURES
from .format import checker, clipped_tiles
from . import battles, objects, routes


SIDES = ("up", "down", "left", "right")
SIDE_MARKS = "123456789abcde0+"
WALL_TOOLS = ("Wall", "Free", "Sides")


def layer_label(layer):
    if layer.get("light"):
        return "light"
    if layer.get("top"):
        return "top"
    return "ground" if layer["under"] else "overhead"


def wall_label(sign):
    if sign in ".#+0":
        return {".": "Free", "#": "Wall", "+": "Enter from any side", "0": "No open sides"}[sign]
    return "Open " + ", ".join(side for i, side in enumerate(SIDES) if int(sign, 16) & (1 << i))


def wall_image(sign, px):
    if sign == ".":
        return None
    image = Image.new("RGBA", (px, px), (213, 53, 65, 92) if sign == "#" else (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    if sign == "#":
        pen.line((3, 3, px-4, px-4), fill="#ffb5a7", width=2)
        pen.line((3, px-4, px-4, 3), fill="#ffb5a7", width=2)
    elif sign == "+":
        center = px // 2
        pen.line((center, 3, center, px-4), fill="#62ffe1", width=3)
        pen.line((3, center, px-4, center), fill="#62ffe1", width=3)
    else:
        end = px - 2
        edges = ((1, 1, end, 1), (1, end, end, end), (1, 1, 1, end), (end, 1, end, end))
        for i, edge in enumerate(edges):
            if not int(sign, 16) & (1 << i):
                pen.line(edge, fill="#ff9636", width=3)
    return image


class MapPanel:
    DOCK_PX = (235, 308)

    def build_left(self, panes):
        left = ttk.Frame(panes, padding=8)
        self.heading = ttk.Label(left, text="FFSeraph modules", wraplength=215)
        self.heading.pack(anchor="w", pady=6)
        self.map_count = ttk.Label(left, text="Maps")
        self.map_count.pack(anchor="w")
        search = ttk.Entry(left, textvariable=self.query)
        search.pack(fill="x", pady=4)
        self.query.trace_add("write", lambda *_: self.fill_maps())
        for label, fn in (("Import layout…", self.import_layout), ("Database…", self.open_database),
                          ("Rules and sources…", self.rules)):
            ttk.Button(left, text=label, command=fn).pack(side="bottom", fill="x", pady=2)
        frame = ttk.Frame(left)
        frame.pack(fill="both", expand=True, pady=4)
        self.listbox = tk.Listbox(frame, exportselection=False)
        scroll = ttk.Scrollbar(frame, command=self.listbox.yview)
        scroll.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=scroll.set)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.select_map)
        return left

    def build_center(self, parent):
        self.controls = ttk.Frame(parent, padding=4)
        self.controls.pack(fill="x")
        ttk.Label(self.controls, text="Zoom").pack(side="left")
        for factor in (1, 2, 3):
            ttk.Radiobutton(self.controls, text=f"{factor}×", variable=self.zoom, value=factor,
                            command=self.render).pack(side="left", padx=3)
        for label, var in (("Grid", self.grid_on), ("Walls", self.walls), ("One layer", self.solo)):
            ttk.Checkbutton(self.controls, text=label, variable=var, command=self.render).pack(side="left", padx=3)
        self.canvas, self.surface = map_canvas(parent)
        self.canvas.bind("<Motion>", self.motion)
        self.canvas.bind("<Leave>", lambda _: self.cell_info.set(""))
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Button-3>", self.pick)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self.canvas.xview_scroll(-3 if e.delta > 0 else 3, "units"))

    def place_welcome(self):
        return self.canvas

    def welcome_shown(self, frame):
        self.canvas.create_window(12, 12, window=frame, anchor="nw", tags="welcome")

    def welcome_hidden(self):
        self.canvas.delete("welcome")

    def build_right(self, panes):
        right = ttk.Frame(panes, padding=8)
        self.details = ttk.Label(right, text="Select a map", wraplength=270)
        self.details.pack(anchor="w", pady=5)
        self.level = ttk.Combobox(right, state="readonly")
        self.level.bind("<<ComboboxSelected>>", self.change_level)
        self.layer = ttk.Combobox(right, state="readonly")
        self.layer.pack(fill="x", pady=3)
        self.layer.bind("<<ComboboxSelected>>", lambda _: self.render())
        tools = ttk.Frame(right)
        tools.pack(fill="x", pady=4)
        for i, label in enumerate(("Inspect", "Tile", "Wall", "Free", "Start", "Sides", "Exit", "Person", "Chest", "Battle")):
            button = ttk.Radiobutton(tools, text=label, variable=self.tool, value=label, command=self.tool_changed)
            button.grid(row=i//3, column=i%3, sticky="w", padx=4, pady=2)
            if label == "Sides":
                self.side_button = button
                button.config(state="disabled")
        self.sides = ttk.Combobox(right, state="disabled", values=[wall_label(s) for s in SIDE_MARKS])
        self.sides.current(0)
        self.sides.pack(fill="x", pady=2)
        self.match_button = ttk.Checkbutton(right, text="Match tiles on this layer", variable=self.match_tiles,
                                            command=self.tool_changed, state="disabled")
        self.match_button.pack(anchor="w")
        start = ttk.Frame(right)
        start.pack(fill="x", pady=4)
        ttk.Label(start, text="Facing").pack(side="left")
        ttk.Combobox(start, width=6, state="readonly", textvariable=self.facing,
                     values=("up", "down", "left", "right")).pack(side="left", padx=4)
        ttk.Button(start, text="Begin here", command=self.begin).pack(side="left")
        self.hint = ttk.Label(right, text="Right-click a map tile to pick it up.", wraplength=260)
        self.hint.pack(anchor="w", pady=4)
        self.sheet = ttk.Combobox(right, state="readonly")
        self.sheet.pack(fill="x", pady=4)
        self.sheet.bind("<<ComboboxSelected>>", lambda _: self.palette_image())
        self.tile_label = ttk.Label(right)
        self.tile_label.pack(anchor="w")
        frame = ttk.Frame(right)
        frame.pack(fill="both", expand=True, pady=4)
        self.palette = tk.Canvas(frame, width=256, height=230, background="#252525", highlightthickness=0)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self.palette.xview)
        ys = ttk.Scrollbar(frame, command=self.palette.yview)
        self.palette.config(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.palette.grid(row=0, column=0, sticky="nsew")
        xs.grid(row=1, column=0, sticky="ew")
        ys.grid(row=0, column=1, sticky="ns")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.palette.bind("<Button-1>", self.pick_palette)
        self.palette.bind("<MouseWheel>", lambda e: self.palette.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        return right

    def fill_maps(self):
        self.listbox.delete(0, "end")
        self.visible = []
        if not self.project:
            return
        labels = {}
        for table in ("maps", "maps_android"):
            for index, row in enumerate(self.project.tables.get(table, {}).get("rows", ())):
                field = "title" if "title" in row else "name"
                if "map" in row and field in row:
                    name = self.project.value(table, index, "map")
                    label = self.project.value(table, index, field)
                    if isinstance(name, str) and name and label:
                        labels[name] = str(label)
        term = self.query.get().strip().casefold()
        for name in self.project.maps:
            label = f"{labels[name]}  [{name}]" if name in labels else name
            if term in label.casefold():
                self.visible.append(name)
                prefix = "★ " if name == self.project.edits["begin"] else ""
                self.listbox.insert("end", prefix + label)
        self.map_count.config(text=f"Maps  ·  {len(self.visible)} of {len(self.project.maps)}")
        self.select_current()

    def select_current(self):
        self.listbox.selection_clear(0, "end")
        if self.current in self.visible:
            i = self.visible.index(self.current)
            self.listbox.selection_set(i)
            self.listbox.see(i)

    def select_map(self, _event=None):
        if self.listbox.curselection():
            name = self.visible[self.listbox.curselection()[0]]
            if name != self.current:
                try:
                    self.show_map(name)
                except FAILURES as exc:
                    self.select_current()
                    self.error(exc)

    def show_map(self, name, prepared=None):
        self.escape()
        if name is None:
            self.surface.clear()
            self.current = None
            self.canvas.delete("all")
            self.palette.delete("all")
            self.layer.set("")
            self.level.pack_forget()
            self.sheet.set("")
            self.layer.config(values=())
            self.sheet.config(values=())
            self.tile_label.config(text="")
            self.details.config(text="No maps. Create a map or import a layout.")
            return
        if prepared:
            data, images = prepared
        else:
            data = self.project.map(name)
            images = self.project.sheets(name, data)
        self.current, self.data, self.images = name, data, images
        self.select_current()
        self.level.pack_forget()
        self.level.config(values=[f"Walking level {i}" for i in range(1 + len(data.get("levels", ())))])
        self.level.current(0)
        if data.get("levels"):
            self.level.pack(before=self.layer, fill="x", pady=3)
        self.layer.config(values=[f"Layer {n+1} · {layer_label(layer)}"
                                  for n, layer in enumerate(data["layers"])])
        self.layer.current(0)
        self.sheet.config(values=data["sheets"])
        self.sheet.current(0)
        self.word = 0
        self.side_button.config(state="normal" if "+" in checker().WALLS else "disabled")
        self.tool.set("Inspect")
        self.match_tiles.set(False)
        self.tool_changed()
        self.facing.set(data["start"]["facing"])
        self.palette_image()
        self.render(center=True)

    def change_level(self, _event=None):
        self.escape()
        self.tool.set("Inspect")
        self.tool_changed()
        self.render()

    def walking_level(self):
        number = self.level.current()
        return self.data["levels"][number-1] if number else self.data

    def wall_plane(self):
        number = self.level.current()
        return f"wall{number}" if number else "wall"

    def palette_image(self):
        if not self.current:
            return
        self.palette.delete("all")
        image = self.images[self.sheet.current()]
        self.photo = ImageTk.PhotoImage(image, master=self.palette)
        self.palette.config(scrollregion=(0, 0, *image.size))
        self.palette.create_image(0, 0, anchor="nw", image=self.photo)
        self.highlight()

    def highlight(self):
        slot, tile = divmod(self.word, 256)
        self.tile_label.config(text=f"{self.data['sheets'][slot]}  ·  Tile {tile}" if self.word else "Empty tile")
        self.palette.delete("highlight")
        if slot == self.sheet.current():
            px = self.data["dots"]
            x, y = tile % 16 * px, tile // 16 * px
            self.palette.create_rectangle(x+1, y+1, x+px-1, y+px-1, outline="#ffdb45", width=2, tags="highlight")

    def pick_palette(self, event):
        if self.current:
            px = self.data["dots"]
            x, y = int(self.palette.canvasx(event.x)//px), int(self.palette.canvasy(event.y)//px)
            slot = self.sheet.current()
            if 0 <= x < 16 and 0 <= y < self.images[slot].height//px:
                self.word = slot * 256 + y * 16 + x
                self.tool.set("Tile")
                self.tool_changed()
                self.highlight()

    def tool_changed(self):
        tool = self.tool.get()
        self.match_button.config(state="normal" if tool in WALL_TOOLS else "disabled")
        self.sides.config(state="readonly" if tool == "Sides" else "disabled")
        self.hint.config(text={
            "Inspect": "Click to inspect. Right-click to pick up a tile.",
            "Tile": "Drag to paint. Tile 0 on the first sheet erases.",
            "Wall": "Drag to block squares. The starting square must stay free.",
            "Free": "Drag to open squares for walking.",
            "Sides": "Choose the open sides. Orange edges are closed. A plus allows entry from any side.",
            "Start": "Choose a facing, then click a free square. Begin here chooses this map for the game.",
            "Exit": "Click a free square to connect maps. Blue edits open here. Orange marks open Database.",
            "Person": "Click a free square to add a speaker. Click a marker to edit or remove it.",
            "Chest": "Pick a tile on the sheet, then choose Chest and click a free square.",
            "Battle": "Click a free square to place a battle. Orange markers open Database.",
        }[tool])
        if tool in WALL_TOOLS and self.match_tiles.get():
            self.hint.config(text="Click to mark every matching tile on this map. The start stays free.")
        if tool in WALL_TOOLS and not self.walls.get():
            self.walls.set(True)
            self.render()

    def render(self, center=False):
        if not self.current:
            return
        data = self.data
        w, h = data["size"]
        px = data["dots"] * self.zoom.get()
        start = data["start"]
        self.details.config(text=f"{self.current}  ·  {w} × {h}\nStart ({start['x']}, {start['y']}) facing {start['facing']}")
        self.canvas.delete("all")
        layers = [self.layer.current()] if self.solo.get() else range(len(data["layers"]))
        wall_images = {}
        level = self.walking_level()

        def overlay(x, y, _px):
            sign = level["walls"][y][x]
            if sign not in wall_images:
                wall_images[sign] = wall_image(sign, px)
            return wall_images[sign]

        view = TileView({n: (image, data["dots"]) for n, image in enumerate(self.images)}, px, layers,
                        lambda layer, x, y: data["layers"][layer]["tiles"][y][x],
                        overlay if self.walls.get() else None, columns=16,
                        light={i for i, layer in enumerate(data["layers"]) if layer.get("light")},
                        clip=clipped_tiles(self.project.manifest))
        self.surface.reset(w, h, px, view.compose)
        x, y = start["x"] * px, start["y"] * px
        if center:
            self.canvas.xview_moveto((x + px/2 - self.canvas.winfo_width()/2)/(w*px))
            self.canvas.yview_moveto((y + px/2 - self.canvas.winfo_height()/2)/(h*px))
        self.surface.refresh()
        if self.grid_on.get():
            draw_grid(self.canvas, w, h, px)
        if self.walls.get():
            for cy, row in enumerate(level.get("lifts", ())):
                for cx, dest in enumerate(row):
                    if dest != ".":
                        self.canvas.create_text((cx+.5)*px, (cy+.5)*px, text="→"+dest,
                                                fill="#70faff", tags="lift")
        if not self.level.current():
            self.canvas.create_rectangle(x+1, y+1, x+px-1, y+px-1, outline="#73ffc5", width=2)
            dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[start["facing"]]
            cx, cy = x + px/2, y + px/2
            self.canvas.create_line(cx-dx*px/3, cy-dy*px/3, cx+dx*px/3, cy+dy*px/3,
                                    arrow="last", fill="#73ffc5", width=2)
        self.exit_regions = [(i, region) for i, region in routes.existing(self.project, self.current, indexed=True)
                             if self.on_level("exits", i)]
        self.residents = [entry for entry in objects.existing(self.project, self.current)
                          if self.on_level(entry[0], entry[1])]
        self.encounters = list(battles.existing(self.project, self.current))
        for _, x, y, wide, high, _ in self.encounters:
            self.canvas.create_rectangle(x*px+3, y*px+3, (x+wide)*px-3, (y+high)*px-3,
                                         outline="#ffbc66", dash=(4, 3), width=2, tags="source-battle")
            self.canvas.create_text((x+.5)*px, (y+.5)*px, text="B", fill="#ffbc66", tags="source-battle")
        for _, (x, y, wide, high, _) in self.exit_regions:
            self.canvas.create_rectangle(x*px+2, y*px+2, (x+wide)*px-2, (y+high)*px-2,
                                         outline="#ffbc66", width=2, tags="source-exit")
        for route in self.project.edits.get("routes", ()):
            for key in ("from", "to") if route["both"] else ("from",):
                name, x, y = route[key]
                if name == self.current and not self.level.current():
                    self.canvas.create_rectangle(x*px+3, y*px+3, (x+1)*px-3, (y+1)*px-3,
                                                 outline="#55cbff", width=3, tags="exit")
        for table, index, x, y in self.residents:
            if 0 <= x < w and 0 <= y < h:
                self.canvas.create_text((x+.5)*px, (y+.5)*px, text="P" if table == "people" else "C",
                                        fill="#ffbc66", tags="source-object")
        for item in self.project.edits.get("objects", ()):
            name, x, y = item["at"]
            if name == self.current and not self.level.current():
                color, letter = {"person": ("#deabff", "P"), "chest": ("#ffdd65", "C"),
                                 "battle": ("#ff8392", "B")}[item["kind"]]
                self.canvas.create_rectangle(x*px+2, y*px+2, (x+1)*px-2, (y+1)*px-2,
                                             outline=color, width=2, tags=item["kind"])
                self.canvas.create_text((x+.5)*px, (y+.5)*px, text=letter,
                                        fill=color, tags=item["kind"])

    def on_level(self, table, row):
        if not self.data.get("levels"):
            return True
        fields = self.project.tables[table]["kinds"]
        number = self.project.value(table, row, "level") if "level" in fields else -1 if table == "exits" else 0
        return number in (-1, self.level.current())

    def cell(self, event):
        if self.current:
            px = self.surface.px
            x, y = int(self.canvas.canvasx(event.x)//px), int(self.canvas.canvasy(event.y)//px)
            w, h = self.data["size"]
            if 0 <= x < w and 0 <= y < h:
                return x, y

    def motion(self, event):
        place = self.cell(event)
        if place is None:
            self.cell_info.set("")
            return
        x, y = place
        word = self.data["layers"][self.layer.current()]["tiles"][y][x]
        level = self.walking_level()
        wall = wall_label(level["walls"][y][x])
        if "lifts" in level and level["lifts"][y][x] != ".":
            wall += f"  ·  To level {level['lifts'][y][x]}"
        item = None if self.level.current() else objects.find(self.project, (self.current, x, y))
        if item:
            if item["kind"] == "battle":
                label = f"Battle {item['battle']}"
            else:
                label = (item["speaker"] or "Person") if item["kind"] == "person" else f"Chest × {item['count']}"
            self.cell_info.set(f"({x}, {y})  ·  {label}")
            return
        _, target = (None, None) if self.level.current() else routes.find(self.project, (self.current, x, y))
        if target:
            self.cell_info.set(f"({x}, {y})  →  {target[0]} ({target[1]}, {target[2]})")
            return
        for index, left, top, wide, high, number in self.encounters:
            if left <= x < left + wide and top <= y < top + high:
                self.cell_info.set(f"({x}, {y})  ·  Battle {number}  [{index}]")
                return
        for table, index, left, top in self.residents:
            if (left, top) == (x, y):
                title = "Person" if table == "people" else "Chest"
                self.cell_info.set(f"({x}, {y})  ·  {title}  [{index}]")
                return
        for _, (left, top, wide, high, dest) in self.exit_regions:
            if left <= x < left + wide and top <= y < top + high:
                self.cell_info.set(f"({x}, {y})  ·  Existing exit → {dest}")
                return
        self.cell_info.set(f"({x}, {y})  ·  {wall}  ·  {self.data['sheets'][word >> 8]} / {word & 255}")

    def pick(self, event):
        if (place := self.cell(event)):
            x, y = place
            self.word = self.data["layers"][self.layer.current()]["tiles"][y][x]
            self.sheet.current(self.word >> 8)
            self.tool.set("Tile")
            self.tool_changed()
            self.palette_image()

    def wall_mark(self):
        tool = self.tool.get()
        return SIDE_MARKS[self.sides.current()] if tool == "Sides" else "#" if tool == "Wall" else "."

    def press(self, event):
        self.escape()
        self.motion(event)
        if not self.cell(event):
            return
        if self.tool.get() == "Inspect":
            self.status.set(self.cell_info.get())
            return
        if self.level.current() and self.tool.get() in ("Start", "Exit", "Battle", "Person", "Chest"):
            self.status.set("Choose walking level 0 to edit the start and field markers.")
            return
        if self.tool.get() == "Exit":
            x, y = self.cell(event)
            for index, (left, top, wide, high, _) in self.exit_regions:
                if left <= x < left + wide and top <= y < top + high:
                    self.open_record("exits", index)
                    return
            self.edit_exit(x, y)
            return
        if self.tool.get() == "Battle":
            x, y = self.cell(event)
            for index, left, top, wide, high, _ in self.encounters:
                if left <= x < left + wide and top <= y < top + high:
                    self.open_record("fights", index)
                    return
            item = objects.find(self.project, (self.current, x, y))
            if item and item["kind"] != "battle":
                self.status.set("This square already has a person or chest.")
                return
            self.edit_object(x, y)
            return
        if self.tool.get() in ("Person", "Chest"):
            x, y = self.cell(event)
            item = objects.find(self.project, (self.current, x, y))
            if item and item["kind"] == "battle":
                self.status.set("Choose Battle to edit this encounter.")
                return
            for table, index, left, top in self.residents:
                if (left, top) == (x, y):
                    self.open_record(table, index)
                    return
            self.edit_object(x, y)
            return
        if self.tool.get() in WALL_TOOLS and self.match_tiles.get():
            x, y = self.cell(event)
            tiles = self.data["layers"][self.layer.current()]["tiles"]
            start = self.data["start"]
            mark = self.wall_mark()
            plane = self.wall_plane()
            walls = self.walking_level()["walls"]
            self.stroke = {f"{plane}:{cx}:{cy}": mark
                           for cy, row in enumerate(tiles) for cx, word in enumerate(row)
                           if word == tiles[y][x] and walls[cy][cx] != mark
                           and (self.level.current() or (cx, cy) != (start["x"], start["y"]))}
            count = len(self.stroke)
            self.release()
            self.status.set(f"{count} matching squares selected")
            return
        self.stroke = {}
        self.drag(event)

    def drag(self, event):
        self.motion(event)
        if self.stroke is None or not (place := self.cell(event)):
            return
        x, y = place
        tool = self.tool.get()
        if tool == "Start":
            key, value = "start", {"x": x, "y": y, "facing": self.facing.get()}
            self.canvas.delete("stroke")
        elif tool in WALL_TOOLS:
            key, value = f"{self.wall_plane()}:{x}:{y}", self.wall_mark()
        else:
            key, value = f"{self.layer.current()}:{x}:{y}", self.word
        if self.stroke.get(key) != value:
            self.stroke[key] = value
            px = self.surface.px
            self.canvas.create_rectangle(x*px, y*px, (x+1)*px, (y+1)*px, outline="#ffdb45", width=2, tags="stroke")

    def escape(self, _event=None):
        self.stroke = None
        self.canvas.delete("stroke")

    def release(self, _event=None):
        changes = self.stroke
        self.escape()
        if changes:
            try:
                result = self.apply_edit("map", self.current, lambda: self.project.paint(self.current, changes))
                self.data = result
                self.render()
            except FAILURES as exc:
                self.error(exc)
