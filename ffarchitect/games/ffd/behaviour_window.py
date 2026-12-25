"""What monsters do in battle: the list of monsters, and the chosen one's behaviour as lines to add, change and move."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from . import behaviour as B
from . import behaviour_words as W
from .authoring import FAILURES, Authoring, RowList
from .behaviour_edits import OPERATION
from .behaviour_forms import KindDialog, ReadyDialog, WhenDialog, ask_test, choices, resolved
from .battle_scripts import cached_battle_support, record_script
from .pickers import choose_label

EMPTY = "\u2026"                                    # the line at the end of a block, to add there
ABOUT = {B.TURN: "What it does each time it is its turn.", B.START: "Once, before anyone has a turn.",
         B.HIT: "Right after one of the party hit it, besides its own turns.",
         B.CONFUSED: "Instead of its turn while it is confused. Without this it attacks someone by chance.",
         B.FALLS: "When it has no HP left. It falls when this is over."}


class BehaviourWindow(Authoring):
    KEY, TITLE, OPERATION = "behaviours", "What monsters do in battle", OPERATION
    SIZE, LEAST = "1180x760", (940, 560)

    def __init__(self, app):
        super().__init__(app)
        self.monster, self.parts, self.part, self.names = None, {}, B.TURN, W.Names(app)
        self.rows, self.clip = {}, ()
        panes = ttk.Panedwindow(self.outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes), ttk.Frame(panes, padding=(8, 0, 0, 0))
        panes.add(left, weight=1)
        panes.add(right, weight=4)
        self.query, self.only_own = tk.StringVar(self), tk.BooleanVar(self)
        search = ttk.Entry(left, textvariable=self.query)
        search.pack(fill="x")
        self.query.trace_add("write", lambda *_: self.fill_monsters())
        ttk.Checkbutton(left, text="Only those I changed", variable=self.only_own, command=self.fill_monsters).pack(anchor="w", pady=4)
        self.monsters = RowList(left, (("Monster", 170), ("Number", 60), ("", 60)), self.monster_chosen)
        self.monsters.pack(fill="both", expand=True)

        head = ttk.Frame(right)
        head.pack(fill="x")
        self.heading = tk.StringVar(self)
        ttk.Label(head, textvariable=self.heading, font="TkHeadingFont").pack(side="left")
        self.reset_button = ttk.Button(head, text="The game's again", command=self.reset)
        self.reset_button.pack(side="right")
        self.copy_button = ttk.Button(head, text="Do as another monster...", command=self.copy_from)
        self.copy_button.pack(side="right", padx=6)
        tabs = ttk.Frame(right)
        tabs.pack(fill="x", pady=(8, 0))
        self.tab = tk.StringVar(self, value=B.TURN)
        self.tabs = {}
        for part in B.PARTS:
            self.tabs[part] = ttk.Radiobutton(tabs, variable=self.tab, value=part, style="Toolbutton", command=self.part_chosen)
            self.tabs[part].pack(side="left", padx=(0, 4))
        self.about = tk.StringVar(self)
        ttk.Label(right, textvariable=self.about).pack(anchor="w", pady=4)
        tools = ttk.Frame(right)
        tools.pack(side="bottom", fill="x", pady=(6, 0))
        self.buttons, rows = {}, [ttk.Frame(tools), ttk.Frame(tools)]
        for row in rows:
            row.pack(fill="x", pady=(0, 4))
        for key, text, command in (("step", "Add a step...", self.add_step), ("when", "Add a condition...", self.add_when),
                                   ("otherwise", "Otherwise...", self.add_otherwise), ("ready", "Ready-made...", self.add_ready),
                                   ("change", "Change...", self.change), ("up", "Up", lambda: self.move(-1)),
                                   ("down", "Down", lambda: self.move(1)), ("copy", "Copy", self.copy), ("paste", "Paste", self.paste),
                                   ("delete", "Delete", self.delete)):
            self.buttons[key] = ttk.Button(rows[key not in ("step", "when", "otherwise", "ready")], text=text, command=command)
            self.buttons[key].pack(side="left", padx=(0, 6))
        self.script_button = ttk.Button(rows[1], text="Script...", command=self.open_script)
        self.warning = tk.StringVar(self)
        ttk.Label(right, textvariable=self.warning, wraplength=820, justify="left").pack(side="bottom", fill="x", pady=(4, 0))
        body = ttk.Frame(right)
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, show="tree", selectmode="browse")
        bar = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.enable())
        self.tree.bind("<Double-Button-1>", self.opened)
        for sequence, command in (("<Return>", self.change), ("<Delete>", self.delete), ("<Control-c>", self.copy), ("<Control-v>", self.paste),
                                  ("<Alt-Up>", lambda: self.move(-1)), ("<Alt-Down>", lambda: self.move(1))):
            self.tree.bind(sequence, lambda _event, run=command: (run(), "break")[1])
        self.refresh()
        search.focus_set()

    # ---- monsters -------------------------------------------------------------------------
    def fill_monsters(self):
        words, rows = self.query.get().casefold().split(), []
        for label, ident in choices(self.app, "monsters").items():
            own = self.project.has_own_behaviour(ident)
            if all(word in label.casefold() for word in words) and (own or not self.only_own.get()):
                rows.append((ident, (self.names.of("monsters", ident), ident, "changed" if own else ""), None))
        keep = self.monster if any(row[0] == self.monster for row in rows) else rows[0][0] if rows else None
        self.monsters.fill(rows, (keep,))
        self.monster_chosen()

    def monster_chosen(self):
        ident = self.monsters.selected()
        if ident is None or ident == self.monster:
            return
        self.monster, self.part = ident, B.TURN
        self.tab.set(B.TURN)
        self.load()

    def show(self, monster, part=B.TURN):
        """Go to a monster."""
        self.query.set("")
        self.only_own.set(False)
        self.fill_monsters()
        self.monsters.select((monster,))
        self.monster_chosen()
        self.tab.set(part)
        self.part_chosen()

    def refresh(self):
        self.names = W.Names(self.app)
        self.fill_monsters()
        self.load()
        self.show_target()

    def load(self):
        if self.monster is None:
            return
        try:
            self.parts = self.project.behaviour(self.monster)
            problem = ""
        except FAILURES as exc:
            self.parts, problem = {}, str(exc)
        self.heading.set(f"{self.names.of('monsters', self.monster)} [{self.monster}]")
        self.part_chosen()
        if problem:
            self.warning.set(problem)

    def part_chosen(self):
        if self.tab.get() != self.part:
            self.part = self.tab.get()
            self.tree.selection_set(())
        for part, button in self.tabs.items():
            button.configure(text=W.PART_NAMES[part] + ("" if self.parts.get(part) else " (nothing)"))
        self.about.set(ABOUT[self.part])
        self.fill()

    # ---- lines -----------------------------------------------------------------------------
    @property
    def block(self) -> tuple:
        return self.parts.get(self.part, ())

    def fill(self, select=None):
        """``select`` = (path, index) of the line to select; without it the selected one stays."""
        wanted = select or self.place()
        top = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        self.fill_block("", (), self.block)
        self.tree.yview_moveto(top)
        if wanted is not None:
            path, at = wanted
            row = next((row for row, (p, start, count) in self.rows.items() if p == path and start <= at < start + max(count, 1)), None)
            if row is not None:
                self.tree.selection_set(row)
                self.tree.focus(row)
                self.tree.see(row)
        self.warning.set("  ".join(self.warnings()))
        self.enable()

    def fill_block(self, parent, path, block):
        for at, count in W.slices(block):
            item = block[at]
            if isinstance(item, B.When):
                row = self.line(parent, W.when_words(item, self.names) + ":", (path, at, 1))
                self.fill_block(row, (*path, (at, "then")), item.then)
                if item.otherwise:
                    row = self.line(parent, "Otherwise:", (path, at, 1))
                    self.fill_block(row, (*path, (at, "otherwise")), item.otherwise)
            elif isinstance(item, B.Repeat):
                row = self.line(parent, "Again and again:", (path, at, 1))
                self.fill_block(row, (*path, (at, "block")), item.block)
            elif isinstance(item, B.Again):
                self.line(parent, W.lines((item,), self.names)[0], (path, at, 1))
            else:
                self.line(parent, W.step_words(block, at, self.names), (path, at, count))
        if not B.ends(block):
            self.line(parent, EMPTY, (path, len(block), 0))

    def line(self, parent, text, place) -> str:
        row = self.tree.insert(parent, "end", text=text, open=True)
        self.rows[row] = place
        return row

    def selected(self):
        """(path, index, how many items) of the selected line."""
        found = self.tree.selection()
        return self.rows.get(found[0]) if found else None

    def place(self):
        found = self.selected()
        return found[:2] if found else None

    def insertion(self):
        """Where a new line goes: before the selected one, or at the end of the part."""
        found = self.selected()
        if found is not None:
            return found[:2]
        block = self.block
        at = W.slices(block)[-1][0] if B.ends(block) and isinstance(block[-1], B.Step) else len(block)
        return (), at

    def item(self):
        found = self.selected()
        if found is None or not found[2]:
            return None
        return B.block_at(self.block, found[0])[found[1]]

    def enable(self):
        item, usable = self.item(), self.writable and self.monster is not None
        states = {"step": usable, "when": usable, "ready": usable, "paste": usable and bool(self.clip),
                  "change": usable and item is not None and not isinstance(item, (B.Repeat, B.Again)),
                  "otherwise": usable and isinstance(item, B.When) and not item.otherwise,
                  "up": usable and item is not None and self.next_place(-1) is not None,
                  "down": usable and item is not None and self.next_place(1) is not None,
                  "copy": item is not None, "delete": usable and item is not None}
        for key, button in self.buttons.items():
            button.configure(state="normal" if states[key] else "disabled")
        self.copy_button.configure(state="normal" if usable else "disabled")
        self.reset_button.configure(state="normal" if usable and self.project.has_own_behaviour(self.monster) else "disabled")
        if self.app.advanced.get():
            self.script_button.pack(side="right")
        else:
            self.script_button.pack_forget()

    # ---- what can go wrong ----------------------------------------------------------------------
    def warnings(self) -> list[str]:
        found, support = [], cached_battle_support()
        steps = [W.instruction(item.raw) for item, test in B.every(self.block) if not test and isinstance(item, B.Step)]
        if self.part == B.TURN and self.project.has_own_behaviour(self.monster) and not any(ins.op in (0x64, 0x65, 0x6e, 0x68) for ins in steps):
            found.append("It never does anything on its turn.")
        if self.part != B.HIT and self.project.has_own_behaviour(self.monster) and any(ins.op == 0x0a and ins.args["mode"] == 0xfa for ins in steps):
            found.append("\u201cWho hit it last\u201d is nobody before the first hit: use it in the part \u201cWhen it was hit\u201d.")
        if support is not None:
            if unknown := sorted({ins.op for ins in steps if ins.op not in support.interpreted and ins.op not in (0, 0xff)}):
                found.append("FFSeraph cannot do this yet: " + ", ".join(W.OTHERS.get(op, f"instruction {op:02X}") for op in unknown) + ".")
            for kind, ident in sorted(self.actions(steps)):
                if problem := self.not_ready(kind, ident, support):
                    found.append(problem)
        return found

    @staticmethod
    def actions(steps) -> set:
        return {(ins.args["type"], ins.args["id"]) for ins in steps if ins.op == 0x64} | {
            (kind, ident) for ins in steps if ins.op == 0x65 for _weight, kind, ident in ins.args["choices"]}

    def not_ready(self, kind, ident, support) -> str:
        """Whether FFSeraph does not know the spell or ability yet."""
        table = W.ACTION_TABLES.get(kind)
        if table not in ("magic", "commands"):
            return ""
        row = next((row for row in self.app.context.rows(table) if row.id == ident), None)
        if row is None:
            return f"There is no {W.action_words((kind, ident), self.names)}."
        linked = record_script(table, ident, bytes(row.body))
        if linked and support.admitted and not support.family(linked[1]):
            return f"FFSeraph may not be able to do {W.action_words((kind, ident), self.names)} yet: try it in a battle."
        return ""

    # ---- changes ----------------------------------------------------------------------------------
    def apply(self, make, select=None) -> bool:
        """``make()`` gives the new parts; it may add texts to the project."""
        monster, tab = self.monster, self.part
        if not self.author("behaviour", monster, make):
            return False
        if self.monster == monster and self.part == tab and select is not None:
            self.fill(select)
        return True

    def put(self, path, at, count, make, select=None) -> bool:
        """``make()`` gives the items for the place of ``count`` items."""
        parts, part = dict(self.parts), self.part
        return self.apply(lambda: {**parts, part: B.replaced(parts.get(part, ()), path, at, count, make())}, select or (path, at))

    def steps_of(self, kind, values):
        if kind is W.OTHER:
            return [B.Step(raw) for raw in values]
        return [B.Step(raw) for raw in kind.make(resolved(kind, values, self.project))]

    def ask_step(self, title="Add a step"):
        found = KindDialog(self, self.app, title).show()
        return None if found is None else lambda: self.steps_of(*found)

    def add_step(self):
        if make := self.ask_step():
            self.put(*self.insertion(), 0, make)

    def add_when(self):
        if (raw := ask_test(self, self.app)) is not None:
            path, at = self.insertion()
            self.put(path, at, 0, lambda: [B.When((raw,), ())], ((*path, (at, "then")), 0))

    def add_otherwise(self):
        """What happens when the conditions are not true, beginning with one step."""
        place, item = self.selected(), self.item()
        if isinstance(item, B.When) and (make := self.ask_step("Otherwise")):
            path, at, _count = place
            self.put(path, at, 1, lambda: [B.When(item.tests, item.then, tuple(make()))], ((*path, (at, "otherwise")), 0))

    def add_ready(self):
        found = ReadyDialog(self, self.app, "Ready-made behaviours").show()
        if found is None:
            return
        kind, values = found
        parts = dict(self.parts)
        if kind.key == "odds" and self.project.has_own_behaviour(self.monster) and self.parts.get(B.TURN) and not messagebox.askokcancel(
                self.TITLE, "This takes the place of everything it does on its turn now.", parent=self):
            return
        if self.apply(lambda: kind.make(parts, resolved(kind, values, self.project))):
            changed = next((part for part in B.PARTS if self.parts.get(part) != parts.get(part)), self.part)
            self.tab.set(changed)
            self.part_chosen()

    def opened(self, event):
        if self.tree.identify_row(event.y) in self.rows and "indicator" not in self.tree.identify_element(event.x, event.y):
            if self.item() is None:
                self.add_step()
            else:
                self.change()
            return "break"
        return None

    def change(self):
        place, item = self.selected(), self.item()
        if item is None or not self.writable:
            return
        path, at, count = place
        if isinstance(item, B.When):
            tests = WhenDialog(self, self.app, item.tests).show()
            if tests is not None and tests != item.tests:
                self.put(path, at, 1, lambda: [B.When(tests, item.then, item.otherwise)])
        elif isinstance(item, B.Step):
            block = B.block_at(self.block, path)
            kind, values, _count = W.read_steps(block, at)
            found = KindDialog(self, self.app, "Change the step", None, kind, values, item.raw if kind is W.OTHER else None).show()
            if found is not None and found != (kind, values):
                self.put(path, at, count, lambda: self.steps_of(*found))

    def next_place(self, way):
        """Where Up and Down take the line: past its neighbour, out of its block, or into the neighbour's."""
        path, at, count = self.selected()
        block = B.block_at(self.block, path)
        places = W.slices(block)
        here = next(i for i, (start, _n) in enumerate(places) if start == at)
        if 0 <= here + way < len(places):
            start, n = places[here + way]
            other = block[start]
            inside = "then" if isinstance(other, B.When) else "block" if isinstance(other, B.Repeat) else None
            if inside and not isinstance(block[at], B.When):                   # step into the first or last place
                ways = [inside] if way > 0 or not getattr(other, "otherwise", ()) else ["otherwise"]
                target = getattr(other, ways[0])
                return (*path, (start, ways[0])), 0 if way > 0 else len(target) - (B.ends(target) and isinstance(target[-1], B.Step))
            return path, start if way < 0 else start + n
        if not path:
            return None
        (index, _inside), outer = path[-1], path[:-1]
        return outer, index if way < 0 else index + 1

    def move(self, way):
        place = self.selected()
        if place is None or not place[2] or not self.writable or (to := self.next_place(way)) is None:
            return
        path, at, count = place
        items = B.block_at(self.block, path)[at:at + count]
        goal, index = to
        if path == goal:
            block = B.replaced(self.block, path, at, count, ())
            index -= count if index > at else 0
            block = B.replaced(block, goal, index, 0, items)
        elif len(goal) < len(path):                                           # out: the place there stays where it is
            block = B.replaced(B.replaced(self.block, path, at, count, ()), goal, index, 0, items)
        else:                                                                 # in: the line leaves this block first
            block = B.replaced(self.block, goal, index, 0, items)
            block = B.replaced(block, path, at, count, ())
            step, inside = goal[len(path)]
            goal = (*path, (step - (count if step > at else 0), inside), *goal[len(path) + 1:])
        if any(isinstance(item, B.Again) and item.outer >= B.repeats_around(block, goal) for item in items):
            self.bell()
            return
        parts, part = dict(self.parts), self.part
        self.apply(lambda: {**parts, part: block}, (goal, index))

    def copy(self):
        if (place := self.selected()) and place[2]:
            path, at, count = place
            self.clip = B.block_at(self.block, path)[at:at + count]
            self.enable()

    def paste(self):
        if self.clip and self.writable:
            path, at = self.insertion()
            clip = self.clip
            self.put(path, at, 0, lambda: clip)

    def delete(self):
        place, item = self.selected(), self.item()
        if item is None or not self.writable:
            return
        path, at, count = place
        if isinstance(item, (B.When, B.Repeat)) and any(B.every((item,))) and (getattr(item, "then", ()) or getattr(item, "block", ())) \
                and not messagebox.askokcancel(self.TITLE, "Delete this with everything in it?", parent=self):
            return
        self.put(path, at, count, lambda: ())

    # ---- whole behaviours ----------------------------------------------------------------------------
    def copy_from(self):
        """The behaviour of another monster, as it is in the project now."""
        options = choices(self.app, "monsters")
        label = choose_label(self, "Do as this monster", options)
        if label is None:
            return
        source = options[label]
        self.apply(lambda: self.project.behaviour(source))

    def reset(self):
        if messagebox.askokcancel(self.TITLE, "Give up your behaviour of this monster and take the game's again?", parent=self):
            self.apply(lambda: None)

    def open_script(self):
        from .battle_script_viewer import BattleScriptViewer
        name = self.names.of("monsters", self.monster)
        BattleScriptViewer(self, self.app, [(f"{name} #{self.monster}", 0, self.monster)], f"Battle script: {name}")
