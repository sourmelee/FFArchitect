"""Independent, copy-only cartridge editor in the experimental Module workspace."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import ImageTk

from .cartridge_map import preview

DIRECTIONS = ("Up", "Down", "Left", "Right")
W, H = 25, 17


class CartridgeWindow(tk.Toplevel):
    def __init__(self, parent, path, cart):
        super().__init__(parent)
        self.title(f"FFKeymaker · {path.name} · Experimental")
        self.transient(parent)
        self.cart, self.path = cart, path
        self.changes, self.start = {}, None
        self.unsaved = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"{cart.title}   ·   GBA pack 8   ·   {len(cart.maps)} maps   ·   "
                  f"{sum(len(m.people) for m in cart.maps.values())} people   ·   "
                  f"{sum(len(m.chests) for m in cart.maps.values())} chests").pack(anchor="w")
        ttk.Label(body, text="Save a separate cartridge. For new maps, scripts or artwork, edit the source "
                  "module and rebuild in FFKeymaker.").pack(anchor="w", pady=(3, 10))
        panes = ttk.Frame(body)
        panes.pack(fill="both", expand=True)
        left = ttk.LabelFrame(panes, text="Starting location", padding=8)
        left.pack(side="left", fill="y")
        self.ids = sorted(cart.maps)
        self.choice = ttk.Combobox(left, state="readonly", values=[
            f"Map {m.number}   ·   {m.width} × {m.height}   ·   {len(m.exits)} exits   ·   {len(m.chests)} chests"
            for m in sorted(cart.maps.values(), key=lambda land: land.number)])
        self.choice.pack(fill="x")
        self.choice.bind("<<ComboboxSelected>>", self.select)
        self.canvas = tk.Canvas(left, width=W*16, height=H*16, highlightthickness=0, bg="#171e2b")
        self.canvas.pack(pady=5)
        self.canvas.bind("<Button-1>", self.pick)
        ttk.Label(left, text="Click a square.  Blue = person    Gold = chest    Green = exit").pack(anchor="w")
        controls = ttk.Frame(left)
        controls.pack(fill="x", pady=6)
        for label, dx, dy in (("←", -1, 0), ("↑", 0, -1), ("↓", 0, 1), ("→", 1, 0)):
            ttk.Button(controls, text=label, width=3, command=lambda x=dx, y=dy: self.pan(x, y)).pack(side="left")
        self.facing = ttk.Combobox(controls, state="readonly", values=DIRECTIONS, width=7)
        self.facing.pack(side="left", padx=6)
        ttk.Button(controls, text="Set as start", command=self.set_start).pack(side="right")
        self.note = ttk.Label(left, wraplength=W*16)
        self.note.pack(anchor="w")
        right = ttk.LabelFrame(panes, text="New game", padding=8)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        box = ttk.Frame(right)
        box.pack(fill="both", expand=True)
        self.rows = ttk.Treeview(box, columns=("value",), selectmode="browse", height=12)
        self.rows.heading("#0", text="Field")
        self.rows.heading("value", text="Value")
        self.rows.column("#0", width=159)
        self.rows.column("value", width=95, anchor="e")
        scroll = ttk.Scrollbar(box, command=self.rows.yview)
        scroll.pack(side="right", fill="y")
        self.rows.configure(yscrollcommand=scroll.set)
        self.rows.pack(fill="both", expand=True)
        for i, field in enumerate(cart.fields):
            self.rows.insert("", "end", iid=str(i), text=field.label, values=(field.read(cart.data),))
        if cart.fields:
            self.rows.selection_set("0")
        else:
            ttk.Label(right, text="No new game table in this pack.").pack()
        self.rows.bind("<Double-1>", self.edit)
        self.rows.bind("<Return>", self.edit)
        ttk.Button(right, text="Edit selected value…", command=self.edit,
                   state="normal" if cart.fields else "disabled").pack(fill="x", pady=(8, 0))
        self.summary = ttk.Label(body)
        self.summary.pack(anchor="w", pady=8)
        buttons = ttk.Frame(body)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Reset all", command=self.reset).pack(side="left")
        ttk.Button(buttons, text="Close", command=self.close).pack(side="right")
        ttk.Button(buttons, text="Save new .gba…", command=self.save).pack(side="right", padx=6)
        self.show_start()
        self.grab_set()

    def show_start(self):
        self.choice.current(self.ids.index(self.cart.start))
        self.select()
        self.update_summary()

    def select(self, event=None):
        self.land = self.cart.maps[self.ids[self.choice.current()]]
        x, y, facing = self.start[1:] if self.start and self.land.number == self.start[0] else self.land.start
        self.x, self.y = x, y
        self.facing.current(facing)
        self.left, self.top = x-W//2, y-H//2
        self.pan(0, 0)

    def pan(self, dx, dy):
        m = self.land
        self.left = max(0, min(m.width-W, self.left+dx*(W-2)))
        self.top = max(0, min(m.height-H, self.top+dy*(H-2)))
        self.canvas.delete("all")
        try:
            self.photo = ImageTk.PhotoImage(preview(m, self.left, self.top, W, H), master=self)
        except ValueError as exc:
            self.canvas.create_text(10, 10, anchor="nw", fill="white", text=str(exc))
            self.photo = None
            self.note.config(text="Preview unavailable")
            return
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        for x, y, w, h in m.exits:
            self.mark(x, y, "#62ee95", w, h)
        for group, colour in ((m.people, "#58bdff"), (m.chests, "#ffcb48")):
            for x, y, _ in group:
                self.mark(x, y, colour)
        self.cursor()

    def mark(self, x, y, colour, w=1, h=1):
        a, b = 16*(x-self.left), 16*(y-self.top)
        self.canvas.create_rectangle(a+1, b+1, a+16*w-1, b+16*h-1, outline=colour, width=2, tags=colour)

    def cursor(self):
        self.canvas.delete("white")
        self.mark(self.x, self.y, "white")
        self.note.config(text=f"Selected square  ({self.x}, {self.y})")

    def pick(self, event):
        x, y = self.left+event.x//16, self.top+event.y//16
        if self.photo and 0 <= x < self.land.width and 0 <= y < self.land.height:
            self.x, self.y = x, y
            self.cursor()

    def set_start(self):
        if not self.photo:
            return
        facing = self.facing.current()
        try:
            self.land.check_start(self.x, self.y, facing)
        except ValueError as exc:
            self.note.config(text=str(exc))
            return
        self.start = self.land.number, self.x, self.y, facing
        self.cursor()
        self.unsaved = True
        self.update_summary()

    def update_summary(self):
        n, x, y, direction = self.start or (self.cart.start, *self.cart.maps[self.cart.start].start)
        self.summary.config(text=f"New game starts on map {n} at ({x}, {y}) facing {DIRECTIONS[direction]}   ·   "
                            f"{len(self.changes)} changed values" + ("   ·   Unsaved" if self.unsaved else ""))

    def edit(self, event=None):
        if not self.rows.selection():
            return
        i = int(self.rows.selection()[0])
        field = self.cart.fields[i]
        original = field.read(self.cart.data)
        value = simpledialog.askinteger(field.label, f"{field.minimum} to {field.maximum}", parent=self,
                                        initialvalue=self.changes.get(i, original),
                                        minvalue=field.minimum, maxvalue=field.maximum)
        if value is not None:
            if value == original:
                self.changes.pop(i, None)
            else:
                self.changes[i] = value
            self.rows.set(str(i), "value", value)
            self.unsaved = True
            self.update_summary()

    def reset(self):
        if not self.discard():
            return
        for i in self.changes:
            self.rows.set(str(i), "value", self.cart.fields[i].read(self.cart.data))
        self.changes.clear()
        self.start, self.unsaved = None, False
        self.show_start()

    def save(self):
        chosen = filedialog.asksaveasfilename(parent=self, title="Save a new cartridge",
            initialfile=self.path.stem+"-edited.gba", defaultextension=".gba",
            filetypes=[("GBA cartridge", "*.gba")], confirmoverwrite=False)
        if not chosen:
            return
        try:
            self.cart.save_copy(chosen, self.changes, self.start)
        except FileExistsError:
            messagebox.showerror("Choose a new name", "Existing files are never replaced.", parent=self)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Cannot save cartridge", str(exc), parent=self)
        else:
            self.unsaved = False
            self.update_summary()
            self.summary.config(text=f"Saved {Path(chosen).name}   ·   Original unchanged")

    def discard(self):
        return not self.unsaved or messagebox.askyesno("Discard edits?", "Discard unsaved cartridge changes?", parent=self)

    def close(self):
        if self.discard():
            self.destroy()
