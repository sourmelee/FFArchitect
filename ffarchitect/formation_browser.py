"""Read-only formation inspection and bank-scoped selection."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from .annotations import display
from .graphics import fit_image


def layout_points(enemies, width=420, height=230, padding=24):
    """Fit native coordinates for inspection, not runtime rendering."""
    if not enemies:
        return []
    xs, ys = [e["x"] for e in enemies], [e["y"] for e in enemies]
    scale = min((width-2*padding)/max(1, max(xs)-min(xs)),
                (height-2*padding)/max(1, max(ys)-min(ys)))
    cx, cy = (max(xs)+min(xs))/2, (max(ys)+min(ys))/2
    return [(round(width/2+(x-cx)*scale), round(height/2+(y-cy)*scale))
            for x, y in zip(xs, ys)]


class FormationBrowser(tk.Toplevel):
    def __init__(self, parent, app, catalogue, current="", select=False):
        super().__init__(parent)
        self.app, self.project = app, app.project
        self.catalogue, self.result = dict(catalogue), None
        self.select_mode = select
        self.title("Battle formation browser")
        self.transient(parent)
        self.geometry("1000x680")
        self.minsize(650, 420)
        self.rows = {}
        try:
            self.rows = {r.id: r for r in app.context.rows("monsters")}
        except (OSError, ValueError, KeyError, IndexError):
            pass
        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Search encounter names, enemy composition or bank:ID").pack(anchor="w")
        self.query = tk.StringVar()
        search = ttk.Entry(outer, textvariable=self.query)
        search.pack(fill="x", pady=4)
        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(left, weight=2)
        panes.add(right, weight=3)
        self.listbox = tk.Listbox(left, exportselection=False)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.listbox.pack(fill="both", expand=True)
        self.detail = ttk.Label(right, wraplength=480)
        self.detail.pack(anchor="w")
        self.canvas = tk.Canvas(right, width=420, height=230, background="#252a32")
        self.canvas.pack(anchor="w")
        ttk.Label(right, text="Fitted native coordinates; numbered markers are not live sprite anchors.",
                  wraplength=480).pack(anchor="w")
        self.members = ttk.Treeview(right, columns=("enemy", "xy", "flags"), show="headings", height=7)
        for k, title, size in (("enemy", "Enemy [ID]", 210), ("xy", "Native X,Y", 100), ("flags", "Flags", 65)):
            self.members.heading(k, text=title)
            self.members.column(k, width=size)
        self.members.pack(fill="both", expand=True)
        self.sheet = ttk.Label(right, compound="left", wraplength=400)
        self.sheet.pack(fill="x", pady=4)
        self.members.bind("<<TreeviewSelect>>", self.member_preview)
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Close" if not select else "Cancel", command=self.destroy).pack(side="right")
        if select:
            self.accept_button = ttk.Button(buttons, text="Select formation", command=self.accept)
            self.accept_button.pack(side="right", padx=6)
            self.bind("<Return>", self.accept)
            self.listbox.bind("<Double-Button-1>", self.accept)
        self.visible = []
        self.listbox.bind("<<ListboxSelect>>", self.show)
        self.query.trace_add("write", lambda *_: self.refresh())
        self.bind("<Escape>", lambda _: self.destroy())
        self.refresh(current)
        search.focus_set()

    def selected(self):
        indices = self.listbox.curselection()
        return self.visible[indices[0]] if indices and indices[0] < len(self.visible) else None

    def refresh(self, current=""):
        from .pickers import matching_labels
        previous = self.selected() or current
        self.visible = matching_labels(self.catalogue, self.query.get())
        self.listbox.delete(0, "end")
        for label in self.visible:
            self.listbox.insert("end", label)
        if self.visible:
            i = self.visible.index(previous) if previous in self.visible else 0
            self.listbox.selection_set(i)
            self.listbox.see(i)
        self.show()

    def name(self, ident):
        row = self.rows.get(ident)
        name = (row.name if row is not None else None) or f"Monster {ident}"
        return display(self.project, f"asset:monsters:{ident}", name) if ident >= 0 else name

    def show(self, _event=None):
        self.canvas.delete("all")
        self.members.delete(*self.members.get_children())
        self.sheet.configure(image="", text="")
        self.sheet.image = None
        label = self.selected()
        if self.select_mode:
            self.accept_button.configure(state="normal" if label else "disabled")
        if not label:
            self.detail.configure(text="No matching encounter")
            return
        _, _, record = self.catalogue[label]
        enemies = record.get("enemies", ())
        self.detail.configure(text=f"{label}\nScript: {record.get('battle_script', '?')} · "
                              f"Auto-battle off flag: {record.get('no_escape', '?')} · "
                              f"Party entry overrides: {len(record.get('entries', ()))}")
        for i, (e, (x, y)) in enumerate(zip(enemies, layout_points(enemies))):
            self.canvas.create_oval(x-11,y-11,x+11,y+11,fill="#506c92",outline="white")
            self.canvas.create_text(x,y,text=str(i+1),fill="white")
            self.members.insert("", "end", iid=str(i), values=(
                f"{i+1}. {self.name(e['enemy_id'])} [{e['enemy_id']}]", f"{e['x']}, {e['y']}", f"0x{e['flags']:02X}"))
        if enemies:
            self.members.selection_set("0")
            self.member_preview()

    def member_preview(self, _event=None):
        label, selected = self.selected(), self.members.selection()
        self.sheet.configure(image="", text="")
        self.sheet.image = None
        if not label or not selected:
            return
        enemies = self.catalogue[label][2].get("enemies", ())
        i = int(selected[0])
        if i >= len(enemies):
            return
        eid = enemies[i]["enemy_id"]
        try:
            if eid not in self.rows:
                raise ValueError("Monster record unavailable")
            image, note = self.app.graphics.database("monsters", self.rows[eid])
            photo = ImageTk.PhotoImage(fit_image(image,120,100),master=self)
            self.sheet.configure(image=photo,text=note)
            self.sheet.image = photo
        except (OSError, ValueError, KeyError, IndexError, tk.TclError) as exc:
            self.sheet.configure(text=f"Preview unavailable: {exc}")

    def accept(self, _event=None):
        if self.app.project is not self.project:
            self.destroy()
        elif self.select_mode and self.selected():
            self.result = self.selected()
            self.destroy()
        return "break"


def browse_formations(parent, app, catalogue, current="", select=False):
    if not catalogue:
        return None
    dialog = FormationBrowser(parent, app, catalogue, current, select)
    previous = parent.grab_current()
    dialog.wait_visibility()
    dialog.grab_set()
    parent.wait_window(dialog)
    if previous is not None and previous.winfo_exists():
        previous.grab_set()
    return dialog.result
