"""New module and independent copy dialogs for the experimental editor."""
import copy
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

from ...core.pickers import choose_label
from .author import starter_rules
from .database import row_name, title
from .format import checker
from .project import Project


class RulesDialog(simpledialog.Dialog):
    """Offer the current catalogue. The full checker validates the finished combination."""
    def __init__(self, parent, rules):
        self.rules = copy.deepcopy(rules)
        super().__init__(parent, "Rules for the new module")

    def body(self, frame):
        self.fields = {}
        self.slots = checker().providers()["slots"]
        ttk.Label(frame, text="Choose providers from one game scale. Click to toggle multiple choices.\n"
                  "The new module must supply the required tables and columns.").grid(
                      row=0, column=0, columnspan=2, sticky="w", pady=6)
        for i, (slot, spec) in enumerate(self.slots.items(), 1):
            if slot == "party":
                continue
            chosen = self.rules.get(slot, [])
            chosen = chosen if isinstance(chosen, list) else [chosen]
            ttk.Label(frame, text=title(slot)).grid(row=i, column=0, sticky="nw", padx=6)
            values = list(spec["providers"])
            if spec["many"]:
                box = tk.Listbox(frame, selectmode="multiple", exportselection=False, height=3, width=35)
                box.insert(0, *values)
                for name in chosen:
                    box.selection_set(values.index(name))
                if chosen:
                    box.see(values.index(chosen[0]))
                scroll = ttk.Scrollbar(frame, command=box.yview)
                scroll.grid(row=i, column=2, sticky="ns")
                box.config(yscrollcommand=scroll.set)
            else:
                box = ttk.Combobox(frame, state="readonly", values=values if spec["required"] else ["", *values])
                box.set(chosen[0] if chosen else "")
            box.grid(row=i, column=1, sticky="ew", pady=2)
            self.fields[slot] = box
        self.problem = ttk.Label(frame, wraplength=410)
        self.problem.grid(row=i+1, column=0, columnspan=3)
        return next(iter(self.fields.values()))

    def validate(self):
        rules = copy.deepcopy(self.rules)
        chosen = []
        for slot, box in self.fields.items():
            spec = self.slots[slot]
            if spec["many"]:
                names = [box.get(i) for i in box.curselection()]
                original = self.rules.get(slot, [])
                names.sort(key=lambda name: original.index(name) if name in original else len(original))
            else:
                names = [box.get()] if box.get() else []
            if not names:
                if spec["required"]:
                    self.problem.config(text=f"Choose at least one provider for {title(slot)}.")
                    return False
                rules.pop(slot, None)
                continue
            rules[slot] = names if spec["many"] else names[0]
            chosen.extend((slot, name, spec["providers"][name]) for name in names)
        try:
            checker().doors(chosen)
        except checker().Wrong as exc:
            self.problem.config(text=str(exc))
            return False
        self.result = rules
        return True


class NewModule(simpledialog.Dialog):
    def __init__(self, app, base=None):
        self.base = base
        self.donor = None
        self.rules = base.manifest["ruleset"] if base else starter_rules()
        self.map_source = self.figure_source = None
        super().__init__(app, "Create from current module" if base else "New module")

    def body(self, frame):
        self.identity = tk.StringVar(self, "my-module")
        self.name = tk.StringVar(self, self.base.manifest["title"] + " copy" if self.base else "My module")
        self.mode = tk.StringVar(self, "Copy" if self.base else "Starter")
        self.map_name = tk.StringVar(self)
        self.character = tk.StringVar(self, "Walker")
        self.width, self.height, self.dots = (tk.StringVar(self, value) for value in ("16", "12", "32"))
        self.begin = tk.BooleanVar(self, not self.base or not self.base.edits["begin"])
        self.donor_look = tk.BooleanVar(self, False)
        self.map_label = tk.StringVar(self, "None")
        self.figure_label = tk.StringVar(self, "None")
        self.rules_label = tk.StringVar(self, self.rules["name"])
        frame.columnconfigure(1, weight=1)
        for i, (label, var) in enumerate((("Title", self.name), ("New folder and save ID", self.identity))):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", padx=5)
            entry = ttk.Entry(frame, textvariable=var, width=43)
            entry.grid(row=i, column=1, sticky="ew", pady=3)
        if self.base:
            note = "The new folder includes your current edits. Choose a different ID."
            ttk.Label(frame, text=note).grid(row=2, column=0, columnspan=2, pady=5)
        else:
            modes = ttk.Frame(frame)
            modes.grid(row=2, column=0, columnspan=2, sticky="w", pady=6)
            for name in ("Starter", "Empty"):
                ttk.Radiobutton(modes, text=name, value=name, variable=self.mode, command=self.update_mode).pack(side="left")
        rules = ttk.Frame(frame)
        rules.grid(row=3, column=0, columnspan=2, sticky="ew", pady=5)
        ttk.Button(rules, text="Rules…", command=self.choose_rules).pack(side="left")
        ttk.Label(rules, textvariable=self.rules_label).pack(side="left", padx=8)
        self.assets = ttk.LabelFrame(frame, text="Optional additions", padding=8)
        self.assets.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.assets.columnconfigure(1, weight=1)
        ttk.Button(self.assets, text="Choose donor module…", command=self.choose_donor).grid(
            row=0, column=0, columnspan=2, sticky="w")
        self.donor_label = ttk.Label(self.assets, text="Choose a folder containing module.json")
        self.donor_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=4)
        for row, label, var, pick in ((2, "Map", self.map_label, self.choose_map),
                                      (5, "Walking figure", self.figure_label, self.choose_figure)):
            ttk.Button(self.assets, text=label+"…", command=pick).grid(row=row, column=0, sticky="ew", pady=3)
            ttk.Label(self.assets, textvariable=var, wraplength=300).grid(row=row, column=1, sticky="w", padx=6)
        ttk.Label(self.assets, text="New map name").grid(row=3, column=0, sticky="w")
        ttk.Entry(self.assets, textvariable=self.map_name).grid(row=3, column=1, sticky="ew")
        self.geometry_fields = ttk.Frame(self.assets)
        self.geometry_fields.grid(row=4, column=0, columnspan=2, sticky="w")
        for label, var in (("Width", self.width), ("Height", self.height), ("Pixels per tile", self.dots)):
            ttk.Label(self.geometry_fields, text=label).pack(side="left", padx=4)
            ttk.Entry(self.geometry_fields, textvariable=var, width=5).pack(side="left")
        if self.base and self.base.manifest.get("start", {}).get("party"):
            ttk.Label(self.assets, text="A chosen figure replaces the first character’s walking sheet.").grid(
                row=6, column=0, columnspan=2, sticky="w")
        else:
            ttk.Label(self.assets, text="Character name").grid(row=6, column=0, sticky="w")
            ttk.Entry(self.assets, textvariable=self.character).grid(row=6, column=1, sticky="ew")
        self.begin_button = ttk.Checkbutton(self.assets, text="Begin on the new map", variable=self.begin)
        self.begin_button.grid(row=7, column=0, columnspan=2, sticky="w", pady=4)
        self.look_button = ttk.Checkbutton(self.assets, text="Use donor menu style and sounds",
                                           variable=self.donor_look, state="disabled")
        self.look_button.grid(row=8, column=0, columnspan=2, sticky="w")
        self.note = ttk.Label(frame, wraplength=460)
        self.note.grid(row=5, column=0, columnspan=2, sticky="w", pady=5)
        self.problem = ttk.Label(frame, wraplength=460)
        self.problem.grid(row=6, column=0, columnspan=2, sticky="w")
        self.update_mode()
        return entry

    def update_mode(self):
        self.begin_button.configure(state="normal" if self.map_source else "disabled")
        if self.mode.get() == "Starter":
            self.assets.grid_remove()
            self.note.config(text="A courtyard, a walking lantern and one item. Press F9 to walk after creation.")
        else:
            self.assets.grid()
            self.note.config(text="Copy map layers, sheets, walls and start. Events and game records stay with their source. "
                                  "For your own sheet, use a PNG 16 tiles wide. A figure is 256 × 512 or twice that size.")
        if not isinstance(self.map_source, Path):
            self.geometry_fields.grid_remove()
        else:
            self.geometry_fields.grid()

    def choose_rules(self):
        dialog = RulesDialog(self, self.rules)
        if dialog.result:
            self.rules = dialog.result
            self.rules_label.set(self.rules["name"] + " · edited")

    def choose_donor(self):
        path = filedialog.askdirectory(parent=self, title="Choose a module folder")
        if not path:
            return
        try:
            self.donor = Project(path)
        except (ValueError, OSError) as exc:
            self.problem.config(text=str(exc))
            return
        self.donor_label.config(text=self.donor.manifest["title"])
        self.donor_look.set(False)
        self.look_button.config(state="normal" if "look" in self.donor.tables else "disabled")
        self.map_source = self.figure_source = None
        self.map_label.set("None")
        self.figure_label.set("None")
        self.map_name.set("")
        self.problem.config(text="")
        self.update_mode()

    def pick(self, kind, choices):
        options = {"None": None, "Own PNG…": None, **choices}
        label = choose_label(self, kind, options)
        if label is None:
            return False, None, ""
        selection = options[label]
        if label == "Own PNG…":
            path = filedialog.askopenfilename(parent=self, title=kind, filetypes=[("PNG", "*.png")])
            if not path:
                return False, None, ""
            return True, Path(path), Path(path).name
        return True, selection, label

    def choose_map(self):
        choices = {name: name for name in self.donor.maps} if self.donor else {}
        picked, value, label = self.pick("Map or tileset", choices)
        if picked:
            self.map_source = value
            self.map_label.set(label)
            self.map_name.set("room" if isinstance(value, Path) else value or "")
            self.update_mode()

    def choose_figure(self):
        rows = self.donor.tables.get("figures", {}).get("rows", ()) if self.donor else ()
        choices = {row_name(self.donor, "figures", i): i for i in range(len(rows))}
        picked, value, label = self.pick("Walking figure", choices)
        if picked:
            self.figure_source = value
            self.figure_label.set(label)

    def validate(self):
        identity, name = self.identity.get().strip(), self.name.get().strip()
        if not name or not checker().ID.fullmatch(identity) or len(identity) > 57 or identity == "ffd":
            self.problem.config(text="Enter a title and an ID of 2 to 57 lowercase letters, digits or hyphens.")
            return False
        if self.base and identity == self.base.manifest["id"]:
            self.problem.config(text="Use a different ID from the current module.")
            return False
        options = {"base": self.base, "rules": self.rules, "starter": self.mode.get() == "Starter"}
        if not options["starter"]:
            if self.map_source and not self.map_name.get().strip():
                self.problem.config(text="Enter a name for the new map.")
                return False
            if self.begin.get() and self.map_source and self.figure_source is None and not (
                    self.base and self.base.manifest.get("start", {}).get("party")):
                self.problem.config(text="Choose a walking figure or clear Begin on the new map.")
                return False
            options.update(donor=self.donor, donor_look=self.donor_look.get(),
                           map_name=self.map_name.get().strip() or None,
                           character=self.character.get().strip(), begin=self.begin.get() and bool(self.map_source))
            if isinstance(self.map_source, Path):
                try:
                    options.update(tileset=self.map_source, size=(int(self.width.get()), int(self.height.get())),
                                   dots=int(self.dots.get()))
                except ValueError:
                    self.problem.config(text="Enter whole numbers for map size and tile size.")
                    return False
            else:
                options["donor_map"] = self.map_source
            if isinstance(self.figure_source, Path):
                options["figure"] = self.figure_source
            else:
                options["donor_figure"] = self.figure_source
        self.result = (identity, name, options)
        return True
