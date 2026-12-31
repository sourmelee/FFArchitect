"""Independent, copy-only cartridge editor in the experimental Module workspace."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import ImageTk

from .cartridge_dialogs import ChestDialog, DIRECTIONS, PersonDialog, SquareDialog
from .cartridge_field import FieldDraft, WALLS
from .cartridge_map import preview

W, H = 25, 17


class CartridgeWindow(tk.Toplevel):
    def __init__(self, parent, path, cart):
        super().__init__(parent)
        self.title(f"FFKeymaker · {path.name} · Experimental")
        self.transient(parent)
        self.cart, self.path = cart, path
        self.draft = FieldDraft(cart)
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
        left = ttk.LabelFrame(panes, text="Map", padding=8)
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
        self.canvas.bind("<Double-1>", self.edit_at)
        ttk.Label(left, text="Double-click to edit.  Blue = NPC    Gold = chest    Green = exit").pack(anchor="w")
        controls = ttk.Frame(left)
        controls.pack(fill="x", pady=6)
        for label, dx, dy in (("←", -1, 0), ("↑", 0, -1), ("↓", 0, 1), ("→", 1, 0)):
            ttk.Button(controls, text=label, width=3, command=lambda x=dx, y=dy: self.pan(x, y)).pack(side="left")
        self.facing = ttk.Combobox(controls, state="readonly", values=DIRECTIONS, width=7)
        self.facing.pack(side="left", padx=6)
        ttk.Button(controls, text="Set as start", command=self.set_start).pack(side="right")
        self.note = ttk.Label(left, wraplength=W*16)
        self.note.pack(anchor="w")
        actions = ttk.Frame(left)
        actions.pack(fill="x", pady=(5, 0))
        ttk.Button(actions, text="Edit square…", command=self.edit_square).pack(side="left")
        self.walls = tk.BooleanVar(self)
        ttk.Checkbutton(actions, text="Show walls", variable=self.walls,
                        command=lambda: self.pan(0, 0)).pack(side="left", padx=6)
        self.undo_button = ttk.Button(actions, text="Undo field edit", command=self.undo)
        self.undo_button.pack(side="right")
        self.tabs = ttk.Notebook(panes)
        self.tabs.pack(side="left", fill="both", expand=True, padx=(10, 0))
        right = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(right, text="New game")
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
        self.objects = {}
        for label, dialog in (("NPCs", PersonDialog), ("Chests", ChestDialog)):
            panel = ttk.Frame(self.tabs, padding=8)
            self.tabs.add(panel, text=label)
            listing = tk.Listbox(panel, width=34, height=12, exportselection=False)
            self.objects[dialog] = listing
            bar = ttk.Scrollbar(panel, command=listing.yview)
            listing.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
            listing.pack(fill="both", expand=True)
            listing.bind("<<ListboxSelect>>", lambda event, d=dialog: self.locate(d))
            listing.bind("<Double-1>", lambda event, d=dialog: self.edit_object(d))
            ttk.Button(panel, text="Edit selected…", command=lambda d=dialog: self.edit_object(d)).pack(
                fill="x", pady=(8, 0))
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
        self.land = self.draft.land(self.ids[self.choice.current()])
        x, y, facing = self.start[1:] if self.start and self.land.number == self.start[0] else self.land.start
        self.x, self.y = x, y
        self.facing.current(facing)
        self.left, self.top = x-W//2, y-H//2
        self.refresh_objects()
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
        if self.walls.get():
            for y in range(self.top, min(m.height, self.top+H)):
                for x in range(self.left, min(m.width, self.left+W)):
                    wall = m.walls[m.cell(x, y)]
                    if wall:
                        self.mark(x, y, "#ed5555" if wall == 1 else "#e39bff")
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
        wall = self.land.walls[self.land.cell(self.x, self.y)]
        self.note.config(text=f"({self.x}, {self.y})   ·   {WALLS.get(wall, wall)}")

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

    def refresh_objects(self):
        for dialog, listing in self.objects.items():
            listing.delete(0, "end")
            if dialog is PersonDialog:
                for i in range(len(self.land.people)):
                    person = self.land.person(i)
                    listing.insert("end", f"NPC {person.row}   ({person.x}, {person.y})   {DIRECTIONS[person.facing]}")
            else:
                for i in range(len(self.land.chests)):
                    box = self.land.chest(i)
                    reward = f"Item {box.number} × {box.count}" if box.number != 65535 else (
                        f"{box.gil} gil" if box.gil else "Empty")
                    listing.insert("end", f"Chest {box.row}   ({box.x}, {box.y})   {reward}")

    def locate(self, dialog):
        selected = self.objects[dialog].curselection()
        if not selected:
            return
        group = self.land.people if dialog is PersonDialog else self.land.chests
        x, y = group[selected[0]][:2]
        if 0 <= x < self.land.width and 0 <= y < self.land.height:
            self.x, self.y = x, y
            self.left, self.top = x-W//2, y-H//2
            self.pan(0, 0)

    def edit_at(self, event):
        self.pick(event)
        for dialog, group in ((PersonDialog, self.land.people), (ChestDialog, self.land.chests)):
            for index, (x, y, _) in enumerate(group):
                if (x, y) == (self.x, self.y):
                    self.tabs.select(1 if dialog is PersonDialog else 2)
                    self.objects[dialog].selection_clear(0, "end")
                    self.objects[dialog].selection_set(index)
                    self.edit_object(dialog)
                    return
        self.edit_square()

    def edit_square(self):
        if self.photo and SquareDialog(self, f"Square ({self.x}, {self.y})").changed:
            self.field_changed()

    def edit_object(self, dialog):
        listing = self.objects[dialog]
        if not listing.curselection():
            self.note.config(text="Select a record first.")
            return
        index = listing.curselection()[0]
        if dialog(self, listing.get(index), index).changed:
            self.field_changed()
            listing.selection_set(index)
            listing.see(index)
            self.locate(dialog)

    def field_changed(self):
        self.unsaved = True
        self.land = self.draft.land(self.land.number)
        self.refresh_objects()
        self.pan(0, 0)
        self.update_summary()

    def undo(self):
        number = self.draft.undo()
        if number is not None:
            if number != self.land.number:
                self.choice.current(self.ids.index(number))
                self.select()
            self.field_changed()

    def update_summary(self):
        n, x, y, direction = self.start or (self.cart.start, *self.cart.maps[self.cart.start].start)
        self.undo_button.config(state="normal" if self.draft.history else "disabled")
        self.summary.config(text=f"Start on map {n} at ({x}, {y}) facing {DIRECTIONS[direction]}   ·   "
                            f"{len(self.changes)} values   ·   {len(self.draft.maps)} edited maps"
                            + ("   ·   Unsaved" if self.unsaved else ""))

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
        self.draft = FieldDraft(self.cart)
        self.start, self.unsaved = None, False
        self.show_start()

    def save(self):
        chosen = filedialog.asksaveasfilename(parent=self, title="Save a new cartridge",
            initialfile=self.path.stem+"-edited.gba", defaultextension=".gba",
            filetypes=[("GBA cartridge", "*.gba")], confirmoverwrite=False)
        if not chosen:
            return
        try:
            self.cart.save_copy(chosen, self.changes, self.start, self.draft)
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
