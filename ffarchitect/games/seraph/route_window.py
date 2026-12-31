"""Small modal forms for adding a room and connecting a square to another map."""
import tkinter as tk
from tkinter import simpledialog, ttk

from ...core.pickers import choose_label
from . import battles, objects, routes
from .database import row_name


class RoomDialog(simpledialog.Dialog):
    def body(self, frame):
        self.fields = []
        self.source = self.parent.current
        w, h = self.parent.data["size"]
        ttk.Label(frame, text=f"Reuse the sheets of {self.source}").grid(row=0, columnspan=2, sticky="w")
        for i, (label, value) in enumerate((("Map name", "room"), ("Width", w), ("Height", h)), 1):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", padx=5)
            entry = ttk.Entry(frame)
            entry.insert(0, str(value))
            entry.grid(row=i, column=1, pady=3)
            self.fields.append(entry)
        self.fields[0].selection_range(0, "end")
        self.problem = ttk.Label(frame, wraplength=320)
        self.problem.grid(row=4, columnspan=2)
        return self.fields[0]

    def validate(self):
        name, width, height = (entry.get().strip() for entry in self.fields)
        try:
            self.parent.apply_edit("room", name, lambda: self.parent.project.add_room(
                name, self.source, int(width), int(height)))
        except ValueError as exc:
            self.problem.config(text=str(exc))
            return False
        self.result = name
        return True


class ExitDialog(simpledialog.Dialog):
    def __init__(self, app, origin):
        self.origin = origin
        self.route, self.target = routes.find(app.project, origin)
        super().__init__(app, "Edit exit" if self.route else "Connect maps")

    def body(self, frame):
        name, x, y = self.origin
        ttk.Label(frame, text=f"From {name}  ({x}, {y})").grid(row=0, columnspan=2, sticky="w", pady=6)
        maps = [m for m in self.parent.project.maps if m != name]
        ttk.Label(frame, text="Destination").grid(row=1, column=0, sticky="w")
        self.destination = ttk.Combobox(frame, values=maps, state="readonly", width=33)
        self.destination.grid(row=1, column=1, sticky="ew")
        self.destination.bind("<<ComboboxSelected>>", self.arrival)
        self.x, self.y = tk.StringVar(self), tk.StringVar(self)
        for i, (label, variable) in enumerate((("Arrival X", self.x), ("Arrival Y", self.y)), 2):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w")
            ttk.Entry(frame, textvariable=variable).grid(row=i, column=1, sticky="ew", pady=3)
        self.both = tk.BooleanVar(self, self.route["both"] if self.route else True)
        ttk.Checkbutton(frame, text="Add a return exit at the arrival square", variable=self.both).grid(
            row=4, columnspan=2, sticky="w", pady=5)
        if self.route:
            ttk.Button(frame, text="Remove connection", command=self.remove).grid(row=5, columnspan=2, sticky="w")
        self.problem = ttk.Label(frame, wraplength=360)
        self.problem.grid(row=6, columnspan=2)
        if self.target:
            self.destination.set(self.target[0])
            self.x.set(str(self.target[1]))
            self.y.set(str(self.target[2]))
        else:
            self.destination.current(0)
            self.arrival()
        return self.destination

    def arrival(self, _event=None):
        start = self.parent.project.map(self.destination.get())["start"]
        self.x.set(str(start["x"]))
        self.y.set(str(start["y"]))

    def remove(self):
        self.parent.apply_edit("exit", self.origin[0], lambda: self.parent.project.disconnect(self.origin))
        self.result = True
        self.cancel()

    def validate(self):
        try:
            target = (self.destination.get(), int(self.x.get()), int(self.y.get()))
            self.parent.apply_edit("exit", self.origin[0], lambda: self.parent.project.connect(
                self.origin, target, both=self.both.get()))
        except ValueError as exc:
            self.problem.config(text=str(exc))
            return False
        self.result = True
        return True


class ObjectDialog(simpledialog.Dialog):
    def __init__(self, app, point, kind):
        self.point = point
        self.item = objects.find(app.project, point)
        self.kind = self.item["kind"] if self.item else kind
        super().__init__(app, "Person and dialogue" if self.kind == "person" else "Treasure chest")

    def body(self, frame):
        name, x, y = self.point
        ttk.Label(frame, text=f"{name}  ({x}, {y})").grid(row=0, columnspan=2, sticky="w", pady=6)
        item = self.item or {}
        project = self.parent.project
        if self.kind == "person":
            choices = {row_name(project, "figures", i): i
                       for i in range(len(project.tables.get("figures", {}).get("rows", ())))}
            self.speaker = ttk.Entry(frame, width=38)
            self.speaker.insert(0, item.get("speaker", ""))
            self.facing = ttk.Combobox(frame, values=("up", "down", "left", "right"), state="readonly")
            self.facing.current(item.get("facing", 1))
            self.text = tk.Text(frame, width=38, height=5, wrap="word")
            self.text.insert("1.0", item.get("text", ""))
            self.radius = ttk.Spinbox(frame, from_=0, to=16, width=5)
            self.radius.set(str(item.get("radius", 0)))
            healing = ttk.Frame(frame)
            self.heals = []
            for bit, caption in enumerate(("HP", "MP", "Status")):
                flag = tk.BooleanVar(self, bool(item.get("heals", 0) & (1 << bit)))
                self.heals.append(flag)
                ttk.Checkbutton(healing, text=caption, variable=flag).pack(side="left")
            shops = [row_name(project, "shops", i) for i in objects.available(project, "shops")]
            self.shop = ttk.Combobox(frame, values=["None", *shops], state="readonly" if shops else "disabled")
            self.shop.current(item.get("opens_shop", -1) + 1)
            fields = (("Speaker", self.speaker), ("Facing", self.facing),
                      ("Walk radius (0 stays put)", self.radius), ("Restore party", healing),
                      ("Shop (skips dialogue)", self.shop), ("Dialogue", self.text))
            label, selection = "Figure", item.get("figure", 0)
        else:
            choices = {"Gil": -1}
            choices.update({f"Materia · {row_name(project, 'materia', i)}": -2-i
                            for i in objects.available(project, "materia")})
            rewards = {f"{label}  [{number}] · max {limit}": number
                       for number, label, limit in objects.inventory(project)}
            choices.update(rewards)
            self.count = ttk.Entry(frame)
            self.count.insert(0, str(item.get("gil") or item.get("count", 1)))
            self.tile_field = ttk.Entry(frame)
            self.tile_field.insert(0, str(item.get("tile", self.parent.word)))
            self.opened = ttk.Entry(frame)
            self.opened.insert(0, str(item.get("opened", 0)))
            fields = (("Quantity (1 for Materia)", self.count), ("Closed tile", self.tile_field),
                      ("Open tile (0 hides)", self.opened))
            label, selection = "Reward", item.get("number", next(iter(rewards.values()), -1))
            if item.get("stone", -1) >= 0:
                selection = -2-item["stone"]
        self.choices = choices
        self.choice = ttk.Combobox(frame, state="readonly", values=list(choices), width=36)
        if choices:
            self.choice.current(next((i for i, v in enumerate(choices.values()) if v == selection), 0))
        for i, (caption, widget) in enumerate(((label, self.choice), *fields), 1):
            ttk.Label(frame, text=caption).grid(row=i, column=0, sticky="nw", padx=5)
            widget.grid(row=i, column=1, sticky="ew", pady=3)
        if self.item:
            ttk.Button(frame, text="Remove", command=self.remove).grid(row=len(fields)+2, columnspan=2, sticky="w")
        self.problem = ttk.Label(frame, wraplength=380)
        self.problem.grid(row=len(fields)+3, columnspan=2)
        return self.choice

    def remove(self):
        self.parent.apply_edit(self.kind, self.point[0], lambda: self.parent.project.remove_object(self.point))
        self.result = True
        self.cancel()

    def validate(self):
        if not self.choice.get():
            self.problem.config(text="This module needs a figure or a named item in its bag.")
            return False
        choice = self.choices[self.choice.get()]
        item = {"kind": self.kind, "at": list(self.point)}
        try:
            if self.kind == "person":
                item.update(figure=choice, speaker=self.speaker.get(), facing=self.facing.current(),
                            radius=int(self.radius.get()), opens_shop=self.shop.current()-1,
                            heals=sum(1 << i for i, flag in enumerate(self.heals) if flag.get()),
                            text=self.text.get("1.0", "end-1c"))
            else:
                amount = int(self.count.get())
                item.update(number=max(-1, choice), count=1 if choice == -1 else amount,
                            gil=amount if choice == -1 else 0, stone=-2-choice if choice < -1 else -1,
                            tile=int(self.tile_field.get()), opened=int(self.opened.get()))
            self.parent.apply_edit(self.kind, self.point[0], lambda: self.parent.project.place_object(item))
        except ValueError as exc:
            self.problem.config(text=str(exc))
            return False
        self.result = True
        return True


class BattleDialog(simpledialog.Dialog):
    def __init__(self, app, point):
        self.point = point
        self.item = objects.find(app.project, point)
        super().__init__(app, "Battle on the map")

    def body(self, frame):
        project = self.parent.project
        item = self.item or {}
        self.options = battles.choices(project)
        self.battle = item.get("battle")
        self.selection = tk.StringVar(self, self.options.get(self.battle, "Choose an encounter"))
        name, x, y = self.point
        ttk.Label(frame, text=f"{name}  ({x}, {y})").grid(row=0, columnspan=2, sticky="w")
        button = ttk.Button(frame, text="Choose battle…", command=self.pick)
        button.grid(row=1, column=0, sticky="w", pady=6)
        ttk.Label(frame, textvariable=self.selection, wraplength=320).grid(row=1, column=1, sticky="w")
        self.asked = tk.BooleanVar(self, item.get("asked", False))
        self.trigger = ttk.Checkbutton(frame, text="Start with Enter instead of stepping on the square",
                                       variable=self.asked, command=self.update_trigger)
        self.trigger.grid(row=2, columnspan=2, sticky="w")
        self.repeat = tk.BooleanVar(self, item.get("repeat", False))
        self.rematch = ttk.Checkbutton(frame, text="Allow rematches after victory (requires updated player)",
                                       variable=self.repeat)
        self.rematch.grid(row=3, columnspan=2, sticky="w")
        self.figures = [None, *range(len(project.tables.get("figures", {}).get("rows", ())))]
        self.figure = ttk.Combobox(frame, values=["None", *[row_name(project, "figures", i)
                                                              for i in self.figures[1:]]], state="readonly")
        self.figure.current(self.figures.index(item.get("figure")))
        self.facing = ttk.Combobox(frame, values=("up", "down", "left", "right"), state="readonly")
        self.facing.current(item.get("facing", 1))
        marks = battles.marks(project)
        self.needs = [-1, *marks]
        self.prerequisite = ttk.Combobox(frame, state="readonly", width=39,
                                         values=["None", *[f"Mark {k} · {self.options.get(v, v)}"
                                                           for k, v in marks.items()]])
        self.prerequisite.current(self.needs.index(item.get("needs", -1)))
        self.before, self.after_text = (tk.Text(frame, width=39, height=3, wrap="word") for _ in range(2))
        self.before.insert("1.0", item.get("before", ""))
        self.after_text.insert("1.0", item.get("after", ""))
        fields = (("Opponent figure", self.figure), ("Facing", self.facing), ("Required victory", self.prerequisite),
                  ("Before battle", self.before), ("After victory", self.after_text))
        for i, (label, widget) in enumerate(fields, 4):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="nw", padx=4)
            widget.grid(row=i, column=1, sticky="ew", pady=3)
        if self.item:
            ttk.Button(frame, text="Remove battle", command=self.remove).grid(row=9, columnspan=2, sticky="w")
        self.problem = ttk.Label(frame, wraplength=410)
        self.problem.grid(row=10, columnspan=2)
        self.update_trigger()
        return button

    def update_trigger(self):
        state = "readonly" if self.asked.get() else "disabled"
        self.rematch.config(state="normal" if self.asked.get() else "disabled")
        self.figure.config(state=state)
        self.facing.config(state=state)

    def pick(self):
        options = {label: number for number, label in self.options.items()}
        selected = choose_label(self, "Battles", options, self.selection.get())
        if selected is not None:
            self.battle = options[selected]
            self.selection.set(selected)

    def remove(self):
        self.parent.apply_edit("battle", self.point[0], lambda: self.parent.project.remove_object(self.point))
        self.result = True
        self.cancel()

    def validate(self):
        item = {"kind": "battle", "at": list(self.point), "battle": self.battle, "asked": self.asked.get(),
                "repeat": self.asked.get() and self.repeat.get(),
                "figure": self.figures[self.figure.current()] if self.asked.get() else None,
                "facing": self.facing.current(), "needs": self.needs[self.prerequisite.current()],
                "before": self.before.get("1.0", "end-1c"), "after": self.after_text.get("1.0", "end-1c")}
        try:
            self.parent.apply_edit("battle", self.point[0], lambda: self.parent.project.place_object(item))
        except ValueError as exc:
            self.problem.config(text=str(exc))
            return False
        self.result = True
        return True
