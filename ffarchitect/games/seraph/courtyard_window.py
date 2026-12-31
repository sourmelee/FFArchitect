"""Local setup and import picker for the experimental Sunstone Court module."""
from __future__ import annotations

import subprocess
import tempfile
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import courtyard as court

ROOMS = dict(zip(court.ROOMS, ("Sunstone Court", "Brassworks", "Moonwell")))
KINDS = dict(maps="Maps", characters="Characters", monsters="Enemies", items="Items")
OPTIONS = dict(jobs="Jobs", abilities="Equipment learning", junction="Junctions", materia="Starting Materia",
               limit="Limit breaks", encounters="Forge encounters", trainers="Trainers", repeat="Rematches",
               supplies="Supply chests", shops="Shop rules", cheats="Give everything", party="Party cheats")


def picker(parent, values, callback=None, width=21):
    box = ttk.Combobox(parent, values=tuple(values), state="readonly", width=width)
    box.current(0)
    if callback:
        box.bind("<<ComboboxSelected>>", lambda _: callback())
    return box


def listing(parent, width):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, pady=6)
    box = tk.Listbox(frame, width=width, height=10, exportselection=False, activestyle="dotbox")
    bar = ttk.Scrollbar(frame, command=box.yview)
    box.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    box.pack(fill="both", expand=True)
    return box


def play(root, options, original=None):
    """Keep the temporary build alive until the game has exited."""
    with tempfile.TemporaryDirectory() as temp:
        base = original or options["engine"]
        players = {"prism-hall": "FFSeraphGame-Prism.exe", court.SLATE: "FFSeraphGame-Slate.exe"}
        player = root / players.get(base, "FFSeraphGame-Courtyard.exe")
        args = []
        if original:
            folder = court.child(root / "modules", original, directory=True)
        else:
            court.validate(options, court.library(root))
            if base in court.MIXED and options == dict(court.DEFAULTS, engine=base, style=options["style"]):
                folder = root / "modules" / base
            else:
                folder = court.build(root, options, Path(temp))
            args = ["--look", options["style"]]
        subprocess.run([player, "--module", folder, *args], cwd=root, check=True)


class Studio(ttk.Frame):
    def __init__(self, window, root):
        super().__init__(window)
        self.root = root
        self.books = court.library(root)
        if court.COURT not in self.books:
            raise ValueError(f"Install Sunstone Court in {root / 'modules'} first.")
        self.editions = [k for k in self.books if k.startswith("ff")]
        self.engines = [k for k in court.MIXED if k in self.books] + self.editions
        self.sources = list(self.books)
        self.worker = ThreadPoolExecutor(1)
        self.bind("<Destroy>", lambda e: self.worker.shutdown(wait=False) if e.widget is self else None)
        self.pack(fill="both", expand=True)
        self.status = tk.StringVar(self)
        self.name = tk.StringVar(self)
        banner = tk.Frame(self, bg="#132d49", padx=16, pady=10)
        banner.pack(fill="x")
        tk.Label(banner, text="PRISM HALL    /    TRAINING SETUP", font=("Segoe UI", 13, "bold"),
                 bg="#132d49", fg="#ffda91").pack(side="left")
        tk.Label(banner, text="EXPERIMENTAL     •     LOCAL PLAY", bg="#132d49", fg="#cbe4fa").pack(side="right")
        row = ttk.Frame(self, padding=(12, 8))
        row.pack(fill="x")
        ttk.Label(row, text="Preset  ").pack(side="left")
        self.presets = ttk.Combobox(row, textvariable=self.name, values=sorted(court.presets(root)), width=32)
        self.presets.pack(side="left", fill="x", expand=True)
        self.presets.bind("<<ComboboxSelected>>", lambda _: self.load())
        for label, fn in (("Load", self.load), ("Save preset", self.save), ("Reset", self.reset)):
            ttk.Button(row, text=label, command=fn).pack(side="left", padx=(6, 0))

        foot = ttk.Frame(self, padding=(12, 8))
        foot.pack(side="bottom", fill="x")
        self.actions = []
        for label, fn, side in (("Play courtyard", self.start, "right"), ("Export copy…", self.export, "right"),
                                ("Play original hall", lambda: self.start("prism-hall"), "left"),
                                ("Play source game", self.source_game, "left")):
            button = ttk.Button(foot, text=label, command=fn)
            button.pack(side=side, padx=3)
            self.actions.append(button)
        ttk.Label(self, textvariable=self.status, padding=(16, 3), wraplength=760).pack(side="bottom", fill="x")
        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True, padx=12, pady=4)
        main, pages, imports = (ttk.Frame(tabs, padding=12) for _ in range(3))
        for frame, title in ((main, " Play & rules "), (pages, " Menu pages "), (imports, " Import ")):
            tabs.add(frame, text=title)
        left = ttk.Frame(main)
        left.pack(side="left", anchor="n", padx=(0, 15))
        names = {court.COURT: "Mixed training — Sunstone Court", court.SLATE: "Slatewatch — Original inventory"}
        self.engine = picker(left, [names.get(k, self.books[k]["title"]) for k in self.engines], self.rules, 38)
        self.style = picker(left, court.STYLES, width=28)
        self.room = picker(left, ROOMS.values(), self.preview, 28)
        self.reward = picker(left, ("1× AP", "2× AP", "5× AP"), width=12)
        for i, (name, field) in enumerate((("Rules", self.engine), ("Menu look", self.style),
                                             ("Start", self.room), ("Training", self.reward))):
            ttk.Label(left, text=name).grid(row=i, column=0, sticky="w", pady=5, padx=(0, 12))
            field.grid(row=i, column=1, sticky="w")
        switches = ttk.LabelFrame(left, text="Game options", padding=8)
        switches.grid(columnspan=2, sticky="ew", pady=(10, 4))
        self.flags, self.switches = {}, {}
        for i, (k, name) in enumerate(OPTIONS.items()):
            flag = self.flags[k] = tk.BooleanVar(self)
            button = self.switches[k] = ttk.Checkbutton(switches, text=name, variable=flag)
            button.grid(row=i // 2, column=i % 2, sticky="w", padx=6, pady=2)
        self.image = tk.Label(main, bg="#132d49", fg="white", bd=2)
        self.image.pack(anchor="n")
        self.guide = ttk.Label(main, wraplength=314, justify="left")
        self.guide.pack(anchor="n", pady=8)
        ttk.Label(pages, text="Choose the pages shown under the current rules. Hiding a page keeps its rules active.\n"
                  "Config and Save stay available. Disabled systems also remove their pages.").pack(anchor="w")
        self.pages = ttk.Frame(pages)
        self.pages.pack(fill="x", pady=18)
        self.extras = ttk.LabelFrame(pages, text="Optional rules", padding=6)
        self.extras.pack(fill="x", pady=(0, 12))
        ttk.Label(pages, text="During play, press Tab and open Config for menu looks, font, size, sound and battle speed.\n"
                  "To change the rules or imports, exit and play another preset. Each build has its own save folder.").pack(anchor="w")
        self.import_panel(imports)
        self.reset()
        self.refresh()

    def reset(self):
        self.name.set("")
        self.apply(court.DEFAULTS)
        self.status.set("Choose a preset or type a new name to save these settings.")

    def error(self, exc):
        messagebox.showerror("Prism Hall setup", str(exc), parent=self)

    def apply(self, options):
        court.validate(options, self.books)
        self.engine.current(self.engines.index(options["engine"]))
        self.room.current(court.ROOMS.index(options["start"]))
        self.style.set(options["style"])
        self.reward.current((1, 2, 5).index(options["rewards"]))
        for key in OPTIONS:
            self.flags[key].set(options[key])
        self.rules()
        for key in options["hidden"]:
            self.visible[key].set(False)
        for key in options["disabled"]:
            self.enabled[key].set(False)
        self.entries = list(options["imports"])
        self.summary()
        self.preview()

    def options(self):
        return dict(engine=self.engines[self.engine.current()], style=self.style.get(),
                    rewards=(1, 2, 5)[self.reward.current()], start=court.ROOMS[self.room.current()],
                    imports=list(self.entries), hidden=[k for k, v in self.visible.items() if not v.get()],
                    disabled=[k for k, v in self.enabled.items() if not v.get()],
                    **{k: v.get() for k, v in self.flags.items()})

    def save(self):
        try:
            name = self.name.get().strip()
            if name in court.presets(self.root) and not messagebox.askyesno(
                    "Save preset", f"Replace the settings in {name}?", parent=self):
                return
            court.save_preset(self.root, name, self.options())
            self.presets.configure(values=sorted(court.presets(self.root)))
            self.status.set(f"Saved {name}.")
        except (ValueError, OSError, TypeError) as exc:
            self.error(exc)

    def load(self):
        try:
            self.apply(court.presets(self.root)[self.name.get().strip()])
            self.status.set("Loaded preset. Press Play courtyard when ready.")
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.error(exc)

    def preview(self):
        room = court.ROOMS[self.room.current()]
        slate = self.engines[self.engine.current()] == court.SLATE
        art = "Slatewatch/packed/preview" if slate else "art"
        path = self.root / "Prism Studio" / art / (room + ".png")
        if path.is_file():
            self.photo = tk.PhotoImage(master=self, file=path).subsample(2)
            self.image.configure(image=self.photo)
        else:
            self.image.configure(image="", text=ROOMS[room])

    def rules(self):
        key = self.engines[self.engine.current()]
        mixed = key in court.MIXED
        index = max(0, self.room.current())
        self.room.configure(values=("Slatewatch", "Ash Foundry", "Moonwell") if key == court.SLATE else tuple(ROOMS.values()))
        self.room.current(index)
        self.preview()
        active = {"cheats", "party"}
        if key in (court.COURT, "ff7", "ff9"):
            active.update(("trainers", "repeat"))
        if key in (court.COURT, "ff7"):
            active.update(("materia", "supplies"))
        if key in (court.COURT, "ff7", "ff8", "ff9"):
            active.update(("shops", "limit"))
        self.switches["limit"].configure(text="Trance" if key == "ff9" else "Limit breaks")
        for k, b in self.switches.items():
            b.configure(state="normal" if mixed or k in active else "disabled")
        self.reward.configure(state="readonly" if mixed else "disabled")
        for w in self.pages.winfo_children() + self.extras.winfo_children():
            w.destroy()
        rules = self.books[key]["ruleset"]
        self.enabled = {}
        for provider in rules["abilities"] + rules["resources"]:
            if provider in court.OPTIONAL:
                v = self.enabled[provider] = tk.BooleanVar(self, True)
                ttk.Checkbutton(self.extras, text=court.OPTIONAL[provider], variable=v).pack(side="left", padx=6)
        if not self.enabled:
            ttk.Label(self.extras, text="This edition keeps its core systems together.").pack(anchor="w")
        self.visible = {}
        for k in self.books[key]["ruleset"]["menus"]:
            if k not in ("config", "save"):
                i = len(self.visible)
                v = self.visible[k] = tk.BooleanVar(self, True)
                ttk.Checkbutton(self.pages, text=k.replace("-", " ").title(), variable=v).grid(
                    row=i // 3, column=i % 3, sticky="w", padx=20, pady=5)
        note = ("Mix all four systems with VII battles. Import maps, heroes, enemies and items." if mixed else
                ("Trainer battles available." if key in ("ff7", "ff9") else "Field and menus only. Battles are unfinished.") +
                " Edition rules support map imports. Use Mixed training for other imports.")
        if key == court.SLATE:
            note = "Original supplies, gear and rivals. Talk to the blue merchant for provisions. Use the left seal for gear and the right for Materia."
        self.guide.configure(text=note + "\n\nTab opens the menu. Use Config for live changes. Play source game opens the edition selected on Import, with its own maps and events.")

    def import_panel(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x")
        self.source = picker(bar, [self.books[k]["title"] for k in self.sources], self.refresh, width=38)
        self.kind = picker(bar, KINDS.values(), self.refresh, width=13)
        self.effect = picker(bar, court.EFFECTS, width=17)
        for widget in (self.source, self.kind, self.effect):
            widget.pack(side="left", padx=(0, 8))
        self.hint = ttk.Label(parent, wraplength=720)
        self.hint.pack(fill="x", pady=6)
        left = ttk.Frame(parent)
        left.pack(side="left", expand=True, fill="both", padx=(0, 14))
        self.search = tk.StringVar(self)
        self.search.trace_add("write", lambda *_: self.filter())
        top = ttk.Frame(left)
        top.pack(fill="x")
        ttk.Label(top, text="Filter  ").pack(side="left")
        ttk.Entry(top, textvariable=self.search).pack(fill="x", expand=True)
        self.available = listing(left, 36)
        self.available.bind("<Double-Button-1>", lambda _: self.add())
        ttk.Button(left, text="Add selection →", command=self.add).pack(anchor="e")
        right = ttk.Frame(parent)
        right.pack(side="left", expand=True, fill="both")
        ttk.Label(right, text="Included in this preset, in slot order").pack(anchor="w")
        self.selected = listing(right, 45)
        ttk.Button(right, text="Remove selection", command=self.remove).pack(anchor="w")

    def selection(self):
        return self.sources[self.source.current()], tuple(KINDS)[self.kind.current()]

    def refresh(self):
        source, kind = self.selection()
        self.effect.configure(state="readonly" if kind == "items" else "disabled")
        note = {"maps": "Layout and walls only. Use the north portals. Press Enter at the arrival point to return.",
                "characters": "Replaces active slots in order. Uses the name, figure and compatible stats with court gear.",
                "monsters": "Replaces trainer opponents in order. Uses compatible stats and available art with court battle logic.",
                "items": "Choose a usable effect above. Five copies with the imported name go into the starting bag."}
        self.hint.configure(text=f"Up to {court.LIMITS[kind]} per preset. " + note[kind])
        self.rows = {}
        try:
            self.rows = court.catalogue(self.root / "modules" / source, kind)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.error(exc)
        self.search.set("")
        if not self.rows:
            self.hint.configure(text="This edition has no compatible entries in this category.")

    def filter(self):
        text = self.search.get().casefold()
        self.ids = []
        self.available.delete(0, "end")
        for i, row in self.rows.items():
            label = f"{court.display(row, i)}  [{i}]"
            if text in label.casefold():
                self.ids.append(i)
                self.available.insert("end", label)

    def add(self):
        chosen = self.available.curselection()
        if chosen:
            source, kind = self.selection()
            item = dict(source=source, kind=kind, row=self.ids[chosen[0]], effect=self.effect.get() if kind == "items" else "Restore HP")
            try:
                court.validate(dict(self.options(), imports=self.entries + [item]), self.books)
            except ValueError as exc:
                self.error(exc)
                return
            self.entries.append(item)
            self.summary()

    def remove(self):
        chosen = self.selected.curselection()
        if chosen:
            self.entries.pop(chosen[0])
            self.summary()

    def summary(self):
        self.selected.delete(0, "end")
        cache = {}
        for item in self.entries:
            src, kind, i = item["source"], item["kind"], item["row"]
            if (src, kind) not in cache:
                cache[src, kind] = court.catalogue(self.root / "modules" / src, kind)
            row = cache[src, kind].get(i)
            name = court.display(row, i) if row else "Missing"
            extra = " • " + item["effect"] if kind == "items" else ""
            self.selected.insert("end", f"{KINDS[kind]} • {name} • {src} [{i}]{extra}")

    def source_game(self):
        self.start(self.selection()[0])

    def start(self, original=None):
        self.run(play, self.root, self.options(), original)

    def export(self):
        folder = filedialog.askdirectory(parent=self, title="Choose a parent folder for a new module", mustexist=True)
        if folder:
            self.run(court.build, self.root, self.options(), Path(folder))

    def run(self, fn, *args):
        for button in self.actions:
            button.configure(state="disabled")
        self.status.set("Preparing your game… Close the player to return here." if fn is play else "Checking and exporting…")
        task = self.worker.submit(fn, *args)

        def finish():
            if not task.done():
                self.after(150, finish)
                return
            for button in self.actions:
                button.configure(state="normal")
            try:
                path = task.result()
                self.status.set(f"Exported {path}" if path else "Back from the player.")
            except Exception as exc:
                self.status.set("Review the selected rules and imports.")
                self.error(exc)

        self.after(150, finish)


def show(parent, root):
    window = tk.Toplevel(parent) if parent else tk.Tk()
    window.title("Prism Hall setup")
    try:
        Studio(window, root)
    except (OSError, KeyError, TypeError, ValueError, tk.TclError) as exc:
        messagebox.showerror("Prism Hall setup", str(exc), parent=window)
        window.destroy()
        return
    if not parent:
        window.mainloop()
