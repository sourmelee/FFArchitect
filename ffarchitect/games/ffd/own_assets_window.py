"""The "Pictures and sounds" window: the project's asset pack, file by file beside the originals."""
from __future__ import annotations

import re
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .authoring import FAILURES, RowList
from .graphics import integer_scale
from .naming import SOUND_BANKS
from .own_assets import KINDS, SOUNDS, character_parts, kind_of, picture_size, read_sound, template

ALL = "Everything of yours"
SHOWN = 264, 320
ABOUT = ("Your files take the place of the game's, or add to them. The game's own files are never changed. Put in only what you "
         "made yourself or may pass on: a game file carries these files to other players.")


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02}"


def in_order(name: str) -> list:
    """mc2_0 before mc10_0."""
    return [(int(part), "") if part.isdigit() else (0, part) for part in re.split(r"(\d+)", name)]


class OwnAssetsWindow(tk.Toplevel):
    """``app.tool_window('own-assets')`` keeps one. Changes act on the folder at once, so they are no steps of Undo."""

    def __init__(self, app):
        super().__init__(app)
        self.app, self.project, self.namer = app, app.project, app.namer()
        self.title("Pictures and sounds")
        self.geometry("1120x680")
        self.minsize(900, 560)
        self.photos, self.seen = {}, None
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text=ABOUT, wraplength=1080, justify="left").pack(anchor="w", pady=(0, 6))
        bottom = ttk.Frame(outer)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.folder_note = tk.StringVar(self)
        ttk.Label(bottom, textvariable=self.folder_note).pack(side="left", fill="x", expand=True)
        ttk.Button(bottom, text="Use another folder...", command=self.choose_folder).pack(side="right")
        self.open_button = ttk.Button(bottom, text="Open the folder", command=self.open_folder)
        self.open_button.pack(side="right", padx=4)
        self.note = tk.StringVar(self)
        ttk.Label(outer, textvariable=self.note, wraplength=960, justify="left").pack(side="bottom", fill="x", pady=(6, 0))
        right = ttk.Frame(outer)                # first, so that the list gives way in a narrow window
        right.pack(side="right", fill="y")
        left = ttk.Frame(outer)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(0, 6))
        self.kind = tk.StringVar(self)
        self.kind_box = ttk.Combobox(row, textvariable=self.kind, state="readonly", width=34)
        self.kind_box.pack(side="left")
        self.kind_box.bind("<<ComboboxSelected>>", lambda _event: self.fill())
        self.query = tk.StringVar(self)
        ttk.Label(row, text="Search").pack(side="left", padx=(10, 4))
        ttk.Entry(row, textvariable=self.query).pack(side="left", fill="x", expand=True)
        self.query.trace_add("write", lambda *_: self.fill())
        self.list = RowList(left, (("File", 170), ("Name", 180), ("Yours", 90)), self.show, self.listen_or_use, height=20)
        self.list.pack(fill="both", expand=True)
        views = ttk.Frame(right)
        views.pack(fill="x")
        self.views, self.facts = {}, {}
        for column, (key, text) in enumerate((("original", "The game's"), ("own", "Yours"))):
            frame = ttk.LabelFrame(views, text=text, padding=4)
            frame.grid(row=0, column=column, padx=(0, 6 * (1 - column)), sticky="n")
            self.views[key] = view = tk.Canvas(frame, width=SHOWN[0], height=SHOWN[1], highlightthickness=0, background="#5a6478",
                                               cursor="fleur")
            view.pack()
            view.bind("<ButtonPress-1>", lambda event: self.pan("scan_mark", event))    # both move together
            view.bind("<B1-Motion>", lambda event: self.pan("scan_dragto", event, 1))
            self.facts[key] = tk.StringVar(self)
            ttk.Label(frame, textvariable=self.facts[key], wraplength=SHOWN[0], justify="left").pack(anchor="w", pady=(4, 0))
        self.buttons = {}
        for keys in ((("use", "Use my file...", self.use_file), ("more", "One more...", self.one_more),
                      ("take", "Take mine out", self.take_out)),
                     (("copy", "Save the game's to draw on...", self.save_original), ("template", "Save an empty template...", self.save_template)),
                     (("hear", "Listen to the game's", lambda: self.listen("original")), ("hear_own", "Listen to mine", lambda: self.listen("own")),
                      ("stop", "Stop", app.sound_player.stop))):
            row = ttk.Frame(right)
            row.pack(fill="x", pady=(8, 0))
            for key, text, command in keys:
                self.buttons[key] = ttk.Button(row, text=text, command=command)
                self.buttons[key].pack(side="left", padx=(0, 4))
        self.monsters = self.monster_names()
        self.bind("<FocusIn>", lambda event: self.look_again() if event.widget is self else None)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.refresh(KINDS["tileset"][0])

    # ---- the list ---------------------------------------------------------------------
    def monster_names(self) -> dict:
        found = {}
        try:
            for record in self.app.context.rows("monsters"):
                if record.name:
                    found.setdefault(f"mon{record.fields['model_id']}_{record.fields['model_variant']}.png", record.name)
        except FAILURES:
            pass
        return found

    def refresh(self, kind=None, select=None):
        """Read both folders again."""
        self.names, self.own = self.project.asset_names(), self.project.own_files()
        self.seen = self.signature()
        kind = kind or self.kind_now()
        titles = [f"{ALL} ({len(self.own)})"]
        self.kinds = {titles[0]: None}
        for key, (title, _pattern) in KINDS.items():
            total = sum(kind_of(name) == key for name in self.names)
            mine = sum(kind_of(name) == key for name in self.own)
            if total:
                titles.append(f"{title} ({total}{f', {mine} yours' if mine else ''})")
                self.kinds[titles[-1]] = key
        self.kind_box.configure(values=titles)
        self.kind.set(next((title for title in titles if title.startswith(f"{kind} (")), titles[0]))
        pack = self.project.asset_pack
        self.folder_note.set(f"Your files are in {pack}" if pack else "No files of your own yet. They get a folder beside the project.")
        self.open_button.configure(state="normal" if pack and pack.is_dir() else "disabled")
        self.fill(select)
        problems = self.project.own_problems()
        self.note.set("\n".join(f"{name}: {text}" for name, text in list(problems.items())[:4])
                      + (f"\nand {len(problems) - 4} more" if len(problems) > 4 else ""))

    def kind_now(self) -> str:
        return self.kind.get().rpartition(" (")[0]

    def signature(self):
        return tuple((name, path.stat().st_size, path.stat().st_mtime_ns) for name, path in self.project.pack_files().items())

    def look_again(self):
        """Files changed in a painting program show when the window comes to the front again."""
        if self.winfo_exists() and self.signature() != self.seen:
            self.refresh()
            self.app.own_assets_changed()

    def label(self, name) -> str:
        kind = kind_of(name)
        if kind in SOUND_BANKS:
            return self.namer.name((kind, int(name.rpartition("_")[2][:-4])))
        if kind == "chiptune":
            return self.namer.name(("song" if name[4] == "0" else "jingle", int(name.rpartition("_")[2][:-4])))
        return self.monsters.get(name, "")

    def fill(self, select=None):
        kind, words = self.kinds.get(self.kind.get()), self.query.get().casefold().split()
        rows = []
        for name in sorted(self.names, key=in_order):
            if (name in self.own if kind is None else kind_of(name) == kind):
                text = self.label(name)
                if all(word in f"{name} {text}".casefold() for word in words):
                    mine = name in self.own
                    rows.append((name, (name, text, ("replaces" if (self.project.source / name).is_file() else "new") if mine else ""), None))
        self.list.fill(rows, select)
        if self.list.selected() is None and rows:
            self.list.select((rows[0][0],))
        self.show()

    # ---- one file ---------------------------------------------------------------------
    def pan(self, how, event, *gain):
        for view in self.views.values():
            getattr(view, how)(event.x, event.y, *gain)

    def original(self, name) -> Path | None:
        path = self.project.source / name
        return path if path.is_file() else None

    def show(self):
        name = self.list.selected()
        files = {"original": name and self.original(name), "own": name and self.own.get(name)}
        for key, path in files.items():
            self.views[key].delete("all")
            self.photos.pop(key, None)
            self.facts[key].set(self.describe(key, name, path) if name else "")
        kind, sound = name and kind_of(name), name is not None and kind_of(name) in SOUNDS
        for key, on in (("use", name), ("more", name and kind in ("tileset", "character", "monster", "background", "song", "jingle", "sound")),
                        ("take", files["own"]), ("copy", files["original"]), ("template", files["original"] and not sound),
                        ("hear", sound and files["original"]), ("hear_own", sound and files["own"]), ("stop", sound)):
            self.buttons[key].configure(state="normal" if on else "disabled")
        self.buttons["more"].configure(text="One more sound..." if sound else "One more look...")
        self.buttons["copy"].configure(text="Save a copy of the game's..." if sound else "Save the game's to draw on...")

    def describe(self, key, name, path) -> str:
        if path is None:
            return "None" if key == "original" else "None: the game's is used" if self.original(name) else "None"
        try:
            if kind_of(name) in SOUNDS:
                sound = read_sound(path)
                loop = (f"repeats from {clock(sound.loop[0])} to {clock(sound.loop[1])}" if sound.loop else
                        "repeats from the end to the start" if kind_of(name) in ("song", "chiptune") else "")
                return "\n".join(part for part in (f"{clock(sound.seconds)}, {'stereo' if sound.channels == 2 else 'mono'}, "
                                                   f"{sound.rate} Hz", loop if key == "own" else "") if part)
            width, height = picture_size(path)
            with Image.open(path) as image:
                scale = integer_scale(image, *SHOWN)
                shown = image.convert("RGBA").resize((width * scale, height * scale), Image.Resampling.NEAREST)
            self.photos[key] = ImageTk.PhotoImage(shown, master=self)
            view = self.views[key]
            view.create_image(0, 0, anchor="nw", image=self.photos[key])
            view.configure(scrollregion=(0, 0, max(shown.width, SHOWN[0]), max(shown.height, SHOWN[1])))
            view.xview_moveto(0)
            view.yview_moveto(0)
            larger = shown.width > SHOWN[0] or shown.height > SHOWN[1]
            return f"{width} × {height} pixels" + (". Drag to see the rest" if larger else "")
        except FAILURES as exc:
            return str(exc)

    def pack_ready(self) -> bool:
        """The project has a folder for own files; it is made beside the saved project."""
        if self.project.asset_pack is not None:
            return True
        if self.app.path is None:
            if not messagebox.askokcancel("Pictures and sounds", "Save the project first. The folder with your pictures and sounds "
                                          "is made beside it.", parent=self):
                return False
            self.app.save_project()
            if self.app.path is None:
                return False
        folder = self.app.path.with_name(f"{self.app.path.stem} assets")
        try:
            folder.mkdir(exist_ok=True)
            self.project.set_asset_pack(folder)
        except FAILURES as exc:
            messagebox.showerror("Pictures and sounds", str(exc), parent=self)
            return False
        return True

    def ask_file(self, name):
        sound = kind_of(name) in SOUNDS
        return filedialog.askopenfilename(parent=self, title=f"Your file for {name}",
                                          filetypes=[("Ogg Vorbis sounds", "*.ogg")] if sound else [("PNG pictures", "*.png")])

    def put(self, name, path=None):
        path = path or self.ask_file(name)
        if not path or not self.pack_ready():
            return None
        try:
            self.project.put_own_file(name, Path(path))
        except FAILURES as exc:
            messagebox.showerror("Pictures and sounds", str(exc), parent=self)
            return None
        self.changed(name)
        return name

    def changed(self, name):
        self.refresh(select=(name,))
        self.app.own_assets_changed()

    def use_file(self, path=None):
        name = self.list.selected()
        if name is not None and (name not in self.own or path or messagebox.askokcancel(
                "Pictures and sounds", f"Put another file in the place of your {name}?", parent=self)):
            return self.put(name, path)
        return None

    def one_more(self, path=None):
        """The next free look of a tileset, character, monster or background, or the next free sound."""
        name = self.list.selected()
        if name is None:
            return None
        try:
            return self.put(self.project.next_look(name), path)
        except FAILURES as exc:
            messagebox.showerror("Pictures and sounds", str(exc), parent=self)
            return None

    def take_out(self):
        name = self.list.selected()
        if name in self.own and messagebox.askokcancel(
                "Pictures and sounds", f"Delete {name} from your folder?" + (" The game's own is used again." if self.original(name) else
                " Maps, events and records that use it show nothing then."), parent=self):
            try:
                self.project.take_own_file(name)
            except FAILURES as exc:
                messagebox.showerror("Pictures and sounds", str(exc), parent=self)
            self.changed(name)

    def save_to(self, name, title):
        path = filedialog.asksaveasfilename(parent=self, title=title, initialfile=name, defaultextension=Path(name).suffix,
                                            filetypes=[(Path(name).suffix[1:].upper(), f"*{Path(name).suffix}")])
        if path and self.project.source in Path(path).resolve().parents:
            messagebox.showerror("Pictures and sounds", "Choose a folder outside the original asset folder.", parent=self)
            return None
        return Path(path) if path else None

    def save_original(self):
        name = self.list.selected()
        if name and (path := self.save_to(name, "Save a copy")):
            path.write_bytes(self.original(name).read_bytes())
            self.note.set(f"Saved {path}. Change it, then choose Use my file.")

    def save_template(self):
        name = self.list.selected()
        if name and (path := self.save_to(f"{Path(name).stem} template.png", "Save an empty template")):
            kind = kind_of(name)
            parts = character_parts(self.project, self.app.graphics, self.app.context, int(name[6:].split("_")[0])
                                    ) if kind == "character" else ()
            with Image.open(self.original(name)) as image:
                template(image.convert("RGBA"), kind, parts).save(path)
            self.note.set(f"Saved {path}: the size the game needs, with lines where the original has its parts. Paint over the lines.")

    def listen(self, key):
        name = self.list.selected()
        path = self.own.get(name) if key == "own" else name and self.original(name)
        if path is not None:
            try:
                self.app.sound_player.play(path)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                self.note.set(f"Cannot play {name}: {exc}")

    def listen_or_use(self):
        name = self.list.selected()
        if name and kind_of(name) in SOUNDS:
            self.listen("own" if name in self.own else "original")
        elif name:
            self.use_file()

    # ---- the folder ---------------------------------------------------------------------
    def choose_folder(self, folder=None):
        """Another pack, also one that other projects use."""
        folder = folder or filedialog.askdirectory(parent=self, title="A folder with your pictures and sounds")
        if not folder:
            return
        try:
            self.project.set_asset_pack(Path(folder))
        except FAILURES as exc:
            messagebox.showerror("Pictures and sounds", str(exc), parent=self)
            return
        self.refresh(ALL)
        self.app.own_assets_changed()

    def open_folder(self):
        folder = self.project.asset_pack
        if sys.platform == "win32":
            import os
            os.startfile(folder)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])

    def destroy(self):
        self.app.sound_player.stop()
        super().destroy()
