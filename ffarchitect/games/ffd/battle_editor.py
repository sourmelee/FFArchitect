"""Battle editor: which monsters a battle has and where they stand (``form.bin``)."""
from __future__ import annotations

import tkinter as tk
from collections import Counter
from dataclasses import replace
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from .authoring import FAILURES, Authoring, NumberField, RowList
from .catalogs import formation_catalogue
from .database import named_choices
from .formations import MAX_MEMBERS, OPERATION, Formation, Member
from .graphics import fit_image
from .pickers import choose_label

WINDOWS_AT = 275                  # below this line FFSeraph draws the command windows
SCENE = 640, 384                  # BattleDraw's scene; formation positions are pixels in it
RESERVE = 1                       # member flags bit 0: waits until the battle script calls it


def line_up(app, battle, size=96) -> Image.Image:
    """The monsters of a battle side by side, for choosers."""
    rows = {row.id: row for row in app.context.rows("monsters")}
    out = Image.new("RGBA", (max(1, len(battle.members)) * (size + 4), size), (0, 0, 0, 0))
    for i, member in enumerate(battle.members):
        try:
            picture = fit_image(app.graphics.battle_monster(rows[member.monster])[0], size, size, upscale=False)
            out.alpha_composite(picture.convert("RGBA"), (i * (size + 4), size - picture.height))
        except FAILURES:
            continue
    return out


def choose_battle(parent, app, bank, current=None, among=None):
    """(bank, number) of a battle of one chapter, or None. ``among``: only these numbers."""
    battles = app.project.formations().get(bank, {})
    choices = {label: ident for label, (_bank, ident, _record) in formation_catalogue(app, bank).items()
               if among is None or ident in among}
    label = choose_label(parent, "Choose a battle", choices, next((t for t, i in choices.items() if i == current), ""),
                         preview=lambda ident: ImageTk.PhotoImage(line_up(app, battles[ident]), master=parent))
    return None if label is None else (bank, choices[label])


class BattleEditor(Authoring):
    KEY, TITLE, OPERATION = "battles", "Battles", OPERATION
    SIZE, LEAST = "1160x860", (1000, 640)

    def __init__(self, app):
        super().__init__(app)
        self.at = None                       # (bank, number)
        self.battles = {}
        self.photos, self.drawn = {}, []
        self.held = None                     # (member, pointer - position in x and y) while dragging
        self.background = self.background_photo = None
        self.monsters = {row.id: row for row in app.context.rows("monsters")}
        panes = ttk.Panedwindow(self.outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes), ttk.Frame(panes, padding=(8, 0, 0, 0))
        panes.add(left, weight=1)
        panes.add(right, weight=0)
        banks = sorted(self.project.formations())
        self.chapters = {app.knowledge.chapter(bank) or f"Bank {bank}": bank for bank in banks}
        start = app.current.ref.group if app.current and app.current.ref.group in banks else banks[0]
        self.chapter = tk.StringVar(self, value=next(name for name, bank in self.chapters.items() if bank == start))
        box = ttk.Combobox(left, textvariable=self.chapter, values=tuple(self.chapters), state="readonly")
        box.pack(fill="x")
        box.bind("<<ComboboxSelected>>", lambda _event: self.fill_battles())
        self.query = tk.StringVar(self)
        search = ttk.Entry(left, textvariable=self.query)
        search.pack(fill="x", pady=4)
        self.query.trace_add("write", lambda *_: self.fill_battles())
        buttons = ttk.Frame(left)
        buttons.pack(side="bottom", fill="x", pady=(4, 0))
        self.new_buttons = [ttk.Button(buttons, text=text, command=command) for text, command in (
            ("New battle...", self.new), ("Duplicate", self.duplicate), ("Delete", self.delete))]
        for button in self.new_buttons:
            button.pack(side="left", padx=(0, 6))
        self.list = RowList(left, (("Battle", 240), ("Number", 60)), self.battle_chosen)
        self.list.pack(fill="both", expand=True)

        head = ttk.Frame(right)
        head.pack(fill="x")
        self.heading = tk.StringVar(self)
        ttk.Label(head, textvariable=self.heading, wraplength=420, justify="left").pack(side="left")
        ttk.Button(head, text="Where is it used...", command=self.usages).pack(side="right")
        ttk.Button(head, text="Background...", command=self.choose_background).pack(side="right", padx=6)
        self.check_button = ttk.Button(head, text="Check in FFSeraph...", command=self.playtest)
        self.verdict = tk.StringVar(self)
        self.verdict_label = ttk.Label(right, textvariable=self.verdict, wraplength=620, justify="left")
        self.canvas = tk.Canvas(right, width=SCENE[0], height=SCENE[1], background="#252a32", highlightthickness=0)
        self.canvas.pack(anchor="nw", pady=4)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.members = RowList(right, (("Monster", 260), ("Position", 90), ("", 220)), self.show_member, self.change_monster, 6)
        self.members.pack(fill="both", expand=True)
        row = ttk.Frame(right)
        row.pack(fill="x", pady=(4, 0))
        self.buttons = {}
        for key, text, command in (("add", "Add monster...", self.add), ("monster", "Change monster...", self.change_monster),
                                   ("remove", "Remove", self.remove), ("record", "Open in the database", self.open_record),
                                   ("behaviour", "What it does...", self.open_behaviour)):
            self.buttons[key] = ttk.Button(row, text=text, command=command)
            self.buttons[key].pack(side="left", padx=(0, 6))
        row = ttk.Frame(right)
        row.pack(fill="x", pady=(6, 0))
        self.x = NumberField(row, "X", -32768, 32767, lambda value: self.change_member(x=value), 7).pack()
        self.y = NumberField(row, "Y", -32768, 32767, lambda value: self.change_member(y=value), 7).pack()
        self.reserve = tk.BooleanVar(self)
        self.reserve_box = ttk.Checkbutton(row, text="Waits until the battle script calls it", variable=self.reserve,
                                           command=self.change_reserve)
        self.reserve_box.pack(side="left")
        box = ttk.LabelFrame(right, text="The whole battle", padding=6)
        box.pack(fill="x", pady=(8, 0))
        self.auto_off = tk.BooleanVar(self)
        self.auto_box = ttk.Checkbutton(box, text="Switch Auto-battle off when it starts", variable=self.auto_off,
                                        command=lambda: self.change(auto_off=int(self.auto_off.get())))
        self.auto_box.pack(side="left")
        self.script = NumberField(box, "Battle script (0: none)", 0, 32767, self.change_script, 7).pack(padx=(12, 0))
        ttk.Button(box, text="Read the scripts...", command=self.open_scripts).pack(side="left")
        self.refresh()
        search.focus_set()

    # ---- the list -----------------------------------------------------------------
    @property
    def bank(self) -> int:
        return self.chapters[self.chapter.get()]

    @property
    def battle(self) -> Formation | None:
        return self.battles.get(self.at[0], {}).get(self.at[1]) if self.at else None

    def monster(self, ident) -> str:
        return self.app.namer().name(("monsters", ident)) or f"Monster {ident}"

    def battle_name(self, bank, ident, battle) -> str:
        from .annotations import entry
        own = entry(self.project, f"formation:{bank}:{ident}")["name"]
        counts = Counter(m.monster for m in battle.members)
        return own or ", ".join((f"{n}× " if n > 1 else "") + self.monster(i) for i, n in counts.items()) or "Empty"

    def names_changed(self):
        self.monsters = {row.id: row for row in self.app.context.rows("monsters")}
        self.photos = {}
        self.refresh()

    def refresh(self):
        self.battles = self.project.formations()
        self.fill_battles()
        self.show_target()

    def fill_battles(self):
        bank, words, rows = self.bank, self.query.get().casefold().split(), []
        for ident, battle in sorted(self.battles[bank].items()):
            name = self.battle_name(bank, ident, battle)
            text = f"{name} {ident} " + " ".join(self.monster(m.monster) for m in battle.members)
            if all(word in text.casefold() for word in words):
                rows.append((ident, (name + (" (new)" if self.project.is_new_formation(bank, ident) else ""), ident), None))
        wanted = self.at[1] if self.at and self.at[0] == bank and any(r[0] == self.at[1] for r in rows) else (rows[0][0] if rows else None)
        self.at = (bank, wanted) if wanted is not None else None
        self.list.fill(rows, (wanted,))
        self.show_battle()

    def battle_chosen(self):
        ident = self.list.selected()
        if ident is not None and self.at != (self.bank, ident):
            self.at = self.bank, ident
            self.members.select(())
            self.show_battle()

    def show(self, bank, ident):
        if ident not in self.battles.get(bank, {}):
            raise ValueError(f"There is no battle {bank}:{ident}")
        self.query.set("")
        self.chapter.set(next(name for name, number in self.chapters.items() if number == bank))
        self.at = bank, ident
        self.fill_battles()

    # ---- the shown battle ------------------------------------------------------------
    def show_battle(self, select=None):
        battle, able = self.battle, self.writable
        self.new_buttons[0].configure(state="normal" if able else "disabled")
        self.new_buttons[1].configure(state="normal" if able and battle else "disabled")
        self.new_buttons[2].configure(state="normal" if able and battle and self.project.is_new_formation(*self.at) else "disabled")
        for box in (self.auto_box, self.reserve_box):
            box.configure(state="normal" if able and battle else "disabled")
        self.script.show(battle.script if battle else None, able)
        self.auto_off.set(bool(battle and battle.auto_off))
        if battle is None:
            self.heading.set("No battle matches")
            self.members.fill([])
        else:
            self.heading.set(f"{self.battle_name(*self.at, battle)}  [{self.at[0]}:{self.at[1]}]")
            self.members.fill([(i, (f"{i + 1}. {self.monster(m.monster)}  [{m.monster}]", f"{m.x}, {m.y}",
                                    "waits for the battle script" if m.flags & RESERVE else ""), None)
                               for i, m in enumerate(battle.members)], select)
            if not self.members.selected_all():
                self.members.select((0,))
        self.set_advanced(self.app.advanced.get())
        self.draw()
        self.show_member()

    def set_advanced(self, advanced):
        """With Advanced: what FFSeraph's sweep of the unchanged battles found, and the same check again."""
        from .battle_scripts import cached_formation_sweep
        unchanged = self.battle is not None and self.battle == self.project.formations_of_source()[self.at[0]].get(self.at[1])
        found = cached_formation_sweep().get(self.at) if advanced and unchanged else None
        self.verdict.set(found.text() if found else "")
        if found:
            self.verdict_label.pack(anchor="w", before=self.canvas)
        else:
            self.verdict_label.pack_forget()
        if advanced and unchanged:
            self.check_button.pack(side="right")
        else:
            self.check_button.pack_forget()

    def show_member(self):
        battle, index, able = self.battle, self.members.selected(), self.writable
        member = battle.members[index] if battle and index is not None and index < len(battle.members) else None
        self.x.show(member.x if member else None, able)
        self.y.show(member.y if member else None, able)
        self.reserve.set(bool(member and member.flags & RESERVE))
        count = len(battle.members) if battle else 0
        for key, on in (("add", battle and count < MAX_MEMBERS), ("monster", member), ("remove", member and count > 1),
                        ("record", member)):
            self.buttons[key].configure(state="normal" if on and (able or key == "record") else "disabled")
        self.reserve_box.configure(state="normal" if member and able else "disabled")
        self.mark()

    def picture(self, ident):
        """(photo, dx, dy, width, height) of a monster, or None when it has no picture."""
        if ident not in self.photos:
            try:
                image, dx, dy = self.app.graphics.battle_monster(self.monsters[ident])
                left, top, right, bottom = image.getchannel("A").getbbox() or (0, 0, image.width, image.height)
                shown = image.crop((left, top, right, bottom))      # the free border only makes it hard to click
                self.photos[ident] = (ImageTk.PhotoImage(shown, master=self), dx + left, dy + top, shown.width, shown.height)
            except (*FAILURES, tk.TclError):
                self.photos[ident] = None
        return self.photos[ident]

    def draw(self):
        self.canvas.delete("all")
        self.drawn = []
        if self.background_photo is not None:
            self.canvas.create_image(SCENE[0] // 2, SCENE[1] // 2, image=self.background_photo)
        else:
            self.canvas.create_text(SCENE[0] - 12, SCENE[1] - 10, anchor="se", fill="#8b95a3",
                                    text="The party stands on the right")
        self.canvas.create_line(0, WINDOWS_AT, SCENE[0], WINDOWS_AT, fill="#5d6775", dash=(2, 4))
        self.canvas.create_text(8, WINDOWS_AT + 4, anchor="nw", fill="#8b95a3", text="Behind the command windows")
        for index, member in enumerate(self.battle.members if self.battle else ()):
            tag, picture = f"member:{index}", self.picture(member.monster)
            if picture is None:
                box = member.x, member.y, member.x + 64, member.y + 64
                self.canvas.create_rectangle(box, outline="#8fa7c4", tags=tag)
                self.canvas.create_text(member.x + 32, member.y + 32, text=self.monster(member.monster), fill="white",
                                        width=62, tags=tag)
            else:
                photo, dx, dy, width, height = picture
                box = member.x + dx, member.y + dy, member.x + dx + width, member.y + dy + height
                self.canvas.create_image(box[0], box[1], image=photo, anchor="nw", tags=tag)
            self.canvas.create_text(box[0], box[1], text=str(index + 1), fill="#ffe060", anchor="se", tags=tag)
            self.drawn.append(box)

    def mark(self):
        self.canvas.delete("mark")
        index = self.members.selected()
        if index is not None and index < len(self.drawn):
            x0, y0, x1, y1 = self.drawn[index]
            self.canvas.create_rectangle(x0 - 2, y0 - 2, x1 + 1, y1 + 1, outline="#ffe060", dash=(4, 3), tags="mark")

    def press(self, event):
        index = next((i for i in reversed(range(len(self.drawn)))
                      if self.drawn[i][0] <= event.x < self.drawn[i][2] and self.drawn[i][1] <= event.y < self.drawn[i][3]), None)
        if index is None:
            return
        self.members.select((index,))
        self.show_member()
        if self.writable:
            member = self.battle.members[index]
            self.held = index, event.x - member.x, event.y - member.y

    def drag(self, event):
        """The held monster follows the pointer; the battle changes when it is let go."""
        if self.held is None:
            return
        index, dx, dy = self.held
        x, y = event.x - dx, event.y - dy
        by = x - int(self.x.variable.get()), y - int(self.y.variable.get())
        for tag in (f"member:{index}", "mark"):
            self.canvas.move(tag, *by)
        self.x.variable.set(str(x))
        self.y.variable.set(str(y))

    def release(self, event):
        held, self.held = self.held, None
        if held is not None:
            index, dx, dy = held
            member = self.battle.members[index]
            if (event.x - dx, event.y - dy) != (member.x, member.y):
                self.change_member(x=event.x - dx, y=event.y - dy)

    # ---- changes ------------------------------------------------------------------------
    def change(self, select=None, **values) -> bool:
        done = self.author("battle", *self.at, replace(self.battle, **values))
        self.show_battle(select if done else None)          # a refused change is taken back on the screen
        return done

    def change_member(self, **values) -> bool:
        index = self.members.selected()
        if index is None:
            return False
        return self.change(members=tuple(replace(m, **values) if i == index else m for i, m in enumerate(self.battle.members)))

    def change_reserve(self):
        member = self.battle.members[self.members.selected()]
        self.change_member(flags=member.flags | RESERVE if self.reserve.get() else member.flags & ~RESERVE)

    def change_script(self, script) -> bool:
        from .battle_scripts import has_script
        if script and not has_script(self.app.assets, script) and not messagebox.askyesno(
                self.TITLE, f"There is no battle script {script}. Use the number anyway?", parent=self):
            return False
        return self.change(script=script)

    def ask_monster(self, current=None):
        choices = named_choices(self.app, "monsters", 1, 32767)
        label = choose_label(self, "Choose a monster", choices, next((t for t, i in choices.items() if i == current), ""),
                             preview=self.preview)
        return choices[label] if label is not None else None

    def preview(self, ident):
        image = self.app.graphics.battle_monster(self.monsters[ident])[0]
        return ImageTk.PhotoImage(fit_image(image, 160, 150, upscale=False), master=self)

    def add(self):
        if self.battle is None or (ident := self.ask_monster()) is None:
            return
        index = self.members.selected()
        near = self.battle.members[index if index is not None else -1]
        member = Member(ident, near.x + 32, near.y + 24)
        self.change(select=(len(self.battle.members),), members=(*self.battle.members, member))

    def change_monster(self):
        index = self.members.selected()
        if index is not None and self.writable and (ident := self.ask_monster(self.battle.members[index].monster)) is not None:
            self.change_member(monster=ident)

    def remove(self):
        index = self.members.selected()
        if index is not None and len(self.battle.members) > 1:
            self.change(select=(max(0, index - 1),), members=tuple(m for i, m in enumerate(self.battle.members) if i != index))

    def make(self, battle):
        try:
            ident = self.project.free_formation(self.bank)
        except FAILURES as exc:
            self.app.error(exc)
            return
        self.query.set("")
        shown, self.at = self.at, (self.bank, ident)
        if not self.author("battle", self.bank, ident, battle):
            self.at = shown

    def new(self):
        if (ident := self.ask_monster()) is not None:
            self.make(Formation((Member(ident, 120, 100),)))

    def duplicate(self):
        if self.battle is not None:
            self.make(self.battle)

    def delete(self):
        """Only battles made in this project; the project refuses while a map or event still names it."""
        bank, ident = self.at
        near = [number for number in self.list.keys.values() if number != ident]
        self.at = (bank, max((n for n in near if n < ident), default=near[0] if near else ident))
        if not self.author("battle", bank, ident, None):
            self.at = bank, ident

    # ---- elsewhere -------------------------------------------------------------------------
    def choose_background(self):
        from .asset_gallery import choose_asset
        stem = choose_asset(self, self.app, families={"btlbg"}, current=self.background or "", title="Choose a background")
        if stem is None:
            return
        try:
            self.background_photo = ImageTk.PhotoImage(self.app.graphics.image(stem), master=self)
            self.background = stem
        except FAILURES as exc:
            self.app.error(exc)
        self.draw()
        self.mark()

    def playtest(self):
        self.app.playtest_formation(*self.at)

    def usages(self):
        if self.at is not None:
            self.app.open_usages(("formation", *self.at))

    def open_record(self):
        index = self.members.selected()
        if index is not None:
            self.app.open_target(("monsters", self.battle.members[index].monster))

    def open_behaviour(self):
        index = self.members.selected()
        if index is not None:
            self.app.open_behaviours(self.battle.members[index].monster)

    def open_scripts(self):
        from .battle_script_viewer import BattleScriptViewer
        from .battle_scripts import formation_scripts
        if self.battle is None:
            return
        record = {"battle_script": self.battle.script, "enemies": [{"enemy_id": m.monster} for m in self.battle.members]}
        BattleScriptViewer(self, self.app, formation_scripts(record, self.monster), f"Battle scripts: {self.heading.get()}")
