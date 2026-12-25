"""The dialogs of the behaviour window: a step, a condition, a ready-made behaviour, each a :class:`behaviour_words.Kind`."""
from __future__ import annotations

import struct
import tkinter as tk
from tkinter import ttk

from . import behaviour as B
from . import behaviour_words as W
from .behaviour_ready import READY
from .database import bind_form_scroll, named_choices
from .map_dialogs import Dialog, chosen, whole
from .pickers import choose_into

LONGEST_LINE, MOST_LINES = 36, 3        # what fits the window at the bottom
MOST_ODDS = 12
ACTION_KINDS = ("Attack", "Battle ability", "Spell", "Item", "Nothing")
VALUE_KINDS = (("a number", W.FIXED, None), ("a random number", W.RANDOM, None), ("own number", W.OWN, None),
               ("battle number", W.SHARED, None), *((text, W.FIGHTER, key) for key, text in W.FIGHTER_VALUES.items()),
               *((text, W.OTHER_VALUE, key) for key, text in W.OTHER_VALUES.items()))
PLACE_KINDS = (("own number", W.OWN, None), ("battle number", W.SHARED, None),
               *((W.FIGHTER_VALUES[key], W.FIGHTER, key) for key in W.SETTABLE), (W.OTHER_VALUES[0], W.OTHER_VALUE, 0))
LIMITS = {W.OWN: (0, 15), W.SHARED: (0, 127)}


class Pick(ttk.Frame):
    """One record of a table by name."""

    def __init__(self, parent, app, table, ident, width=22):
        super().__init__(parent)
        self.app, self.variable, self.options = app, tk.StringVar(self), {}
        self.box = ttk.Combobox(self, textvariable=self.variable, width=width)
        self.box.pack(side="left")
        ttk.Button(self, text="Browse...", command=self.browse).pack(side="left", padx=(4, 0))
        self.table = None
        self.show(table, ident)

    def show(self, table, ident):
        """Offer another table; ``ident`` is kept when it is not in it."""
        if table != self.table:
            self.table, self.options = table, choices(self.app, table)
            self.box.configure(values=tuple(self.options))
        self.variable.set(next((label for label, number in self.options.items() if number == ident), str(ident)))

    def browse(self):
        choose_into(self.winfo_toplevel(), "Choose", self.variable, self.options)

    def get(self) -> int:
        return chosen(self.variable, self.options, "The name")


def choices(app, table) -> dict:
    """{label: number} of a table, songs and sounds included."""
    try:
        if table in ("song", "sound"):
            return {app.namer().label(target): target[1] for target in app.namer().every(table)}
        return named_choices(app, table, 0, 32767)
    except (OSError, ValueError, KeyError, IndexError):
        return {}


class Choice(ttk.Combobox):
    def __init__(self, parent, pairs, value, changed=None):
        self.pairs = {text: number for number, text in pairs}
        if value not in self.pairs.values():
            self.pairs[f"{value} (as it is)"] = value
        super().__init__(parent, values=tuple(self.pairs), state="readonly", width=max(map(len, self.pairs)) + 1)
        self.set(next(text for text, number in self.pairs.items() if number == value))
        if changed is not None:
            self.bind("<<ComboboxSelected>>", lambda _event: changed())

    def value(self):
        return self.pairs[self.get()]


class ValueBox(ttk.Frame):
    """A number, or where the monster finds it."""

    def __init__(self, parent, value, kinds):
        super().__init__(parent)
        self.kinds = {text: (source, key) for text, source, key in kinds}
        source, key = value
        text = next((text for text, (s, k) in self.kinds.items() if s == source and k in (None, key)), None)
        if text is None:
            text = W.value_words(value, W.Names()) + " (as it is)"
            self.kinds[text] = value
        self.first, self.second = tk.StringVar(self), tk.StringVar(self)
        self.box = ttk.Combobox(self, values=tuple(self.kinds), state="readonly", width=28)
        self.box.set(text)
        self.box.pack(side="left")
        self.between = ttk.Label(self, text="to")
        self.entries = [ttk.Spinbox(self, textvariable=variable, from_=0, to=99999, width=7) for variable in (self.first, self.second)]
        if source == W.RANDOM:
            self.first.set(str(key >> 16 & 0xffff))
            self.second.set(str(key & 0xffff))
        else:
            self.first.set(str(key if self.kinds[text][1] is None else 0))
            self.second.set("100")
        self.box.bind("<<ComboboxSelected>>", lambda _event: self.lay_out())
        self.lay_out()

    def lay_out(self):
        for widget in (*self.entries, self.between):
            widget.pack_forget()
        source, key = self.kinds[self.box.get()]
        if key is None:
            self.entries[0].pack(side="left", padx=(4, 0))
        if source == W.RANDOM and key is None:
            self.between.pack(side="left", padx=4)
            self.entries[1].pack(side="left")

    def value(self) -> tuple:
        source, key = self.kinds[self.box.get()]
        if key is not None:
            return source, key
        first = whole(self.first, "The number")
        if source == W.RANDOM:
            second = whole(self.second, "The second number")
            if not 0 <= first <= second <= 0x7fff:
                raise ValueError("A random number goes from a smaller to a larger number, at most 32767")
            return W.random_value(first, second)
        low, high = LIMITS.get(source, (-W.HIGHEST, W.HIGHEST))
        if not low <= first <= high:
            raise ValueError(f"{self.box.get().capitalize()}: enter a number from {low} to {high}")
        return source, first


class ActionBox(ttk.Frame):
    """An attack, battle ability, spell or item."""

    def __init__(self, parent, app, action, changed=None):
        super().__init__(parent)
        self.kind, self.changed = tk.StringVar(self), changed
        kind, ident = action
        self.box = ttk.Combobox(self, textvariable=self.kind, values=ACTION_KINDS, state="readonly", width=13)
        self.box.pack(side="left")
        self.kind.set("Attack" if tuple(action) == W.ATTACK else ACTION_KINDS[kind + 1] if 0 <= kind <= 3 else "Nothing")
        self.pick = Pick(self, app, W.ACTION_TABLES.get(kind, "magic"), ident if kind in W.ACTION_TABLES else 1)
        self.other = action if not 0 <= kind <= 2 else (3, 0)
        self.box.bind("<<ComboboxSelected>>", lambda _event: self.lay_out(True))
        self.lay_out()

    def lay_out(self, new=False):
        number = ACTION_KINDS.index(self.kind.get()) - 1
        if number in W.ACTION_TABLES:
            if new:
                self.pick.show(W.ACTION_TABLES[number], W.SPELL[1] if number == 1 else 1)
            self.pick.pack(side="left", padx=(4, 0))
        else:
            self.pick.pack_forget()

    def value(self) -> tuple:
        number = ACTION_KINDS.index(self.kind.get()) - 1
        return W.ATTACK if number == -1 else (number, self.pick.get()) if number in W.ACTION_TABLES else self.other


class OddsBox(ttk.Frame):
    """Several actions with their weights."""

    def __init__(self, parent, app, odds):
        super().__init__(parent)
        self.app, self.rows = app, []
        self.body = ttk.Frame(self)
        self.body.pack(fill="x")
        self.add_button = ttk.Button(self, text="Another one", command=lambda: self.add((10, *W.SPELL)))
        self.add_button.pack(anchor="w", pady=(4, 0))
        for row in odds:
            self.add(row)

    def add(self, row):
        frame = ttk.Frame(self.body)
        frame.pack(fill="x", pady=1)
        weight = tk.StringVar(frame, value=str(row[0]))
        ttk.Spinbox(frame, textvariable=weight, from_=1, to=255, width=4).pack(side="left")
        ttk.Label(frame, text="times").pack(side="left", padx=4)
        action = ActionBox(frame, self.app, tuple(row[1:]))
        action.pack(side="left")
        entry = (frame, weight, action)
        ttk.Button(frame, text="Remove", command=lambda: self.remove(entry)).pack(side="left", padx=(4, 0))
        self.rows.append(entry)
        self.add_button.configure(state="normal" if len(self.rows) < MOST_ODDS else "disabled")

    def remove(self, entry):
        if len(self.rows) > 1:
            self.rows.remove(entry)
            entry[0].destroy()
            self.add_button.configure(state="normal")
        else:
            self.bell()

    def value(self) -> tuple:
        found = []
        for _frame, weight, action in self.rows:
            number = whole(weight, "How often")
            if not 0 <= number <= 255:
                raise ValueError("How often: enter a number from 1 to 255")
            found.append((number, *action.value()))
        return tuple(found)


class TextBox(ttk.Frame):
    """The text itself; one of the game's can be chosen. ``value`` is the text, or its number when it was not changed."""

    def __init__(self, parent, app, number, optional):
        super().__init__(parent)
        self.app, self.number, self.optional = app, number, optional
        self.texts = [name for name, _description in app.project.record_texts("battle_messages")]
        ttk.Label(self, text=f"In the window at the bottom, up to {MOST_LINES} lines of about {LONGEST_LINE} letters.").pack(side="bottom", anchor="w")
        self.box = tk.Text(self, width=44, height=4, wrap="word")
        self.box.pack(side="left")
        ttk.Button(self, text="The game's texts...", command=self.browse).pack(side="left", anchor="n", padx=(4, 0))
        self.put(self.texts[number] if number is not None and 0 <= number < len(self.texts) else "")
        # Return makes a new line here, and does not close the dialog
        self.box.bind("<Return>", lambda _event: (self.box.insert("insert", "\n"), "break")[1])

    def put(self, text):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        self.first = text

    def browse(self):
        labels = {f"{number}: {' '.join(text.split())}": number for number, text in enumerate(self.texts) if text.strip()}
        variable = tk.StringVar(self)
        choose_into(self.winfo_toplevel(), "Texts of battles", variable, labels)
        if variable.get() in labels:
            self.number = labels[variable.get()]
            self.put(self.texts[self.number])

    def value(self):
        text = self.box.get("1.0", "end-1c")
        if text == self.first and self.number is not None:
            return self.number
        if not text.strip():
            if self.optional:
                return None
            raise ValueError("Enter a text")
        return text.rstrip("\n")


class LookBox(ttk.Frame):
    """The picture of a monster, chosen by the monster."""

    def __init__(self, parent, app, names, values):
        super().__init__(parent)
        self.looks, self.kept = names.looks(), dict(values)
        found = self.looks.get((values["model"], values["variant"]))
        self.pick = Pick(self, app, "monsters", found[0] if found else 0)
        self.pick.pack(side="left")
        self.first = self.pick.variable.get() if found else None

    def value(self) -> dict:
        if self.first is not None and self.pick.variable.get() == self.first:
            return self.kept
        ident = self.pick.get()
        for (model, variant), monsters in self.looks.items():
            if ident in monsters:
                return {**self.kept, "model": model, "variant": variant}
        raise ValueError("This monster has no picture")


class KindForm(ttk.Frame):
    """The fields of one kind; :meth:`values` reads them, with texts as they were typed."""

    def __init__(self, parent, app, kind, values):
        super().__init__(parent)
        self.app, self.kind, self.start, self.boxes = app, kind, dict(values), {}
        self.names = W.Names(app)
        for row, field in enumerate(kind.fields):
            ttk.Label(self, text=field.label[:1].upper() + field.label[1:] if field.type != "yes" else "", wraplength=195,
                      justify="left").grid(row=row, column=0, sticky="nw", padx=(0, 8), pady=4)
            box = self.boxes[field.key] = self.box(field)
            box.grid(row=row, column=1, sticky="w", pady=2)
        if not kind.fields:
            ttk.Label(self, text="There is nothing to choose.").grid(row=0, column=0)

    def box(self, field):
        value = self.start.get(field.key)
        if field.type == "choice":
            return Choice(self, field.choices, value, self.dependent)
        if field.type == "number":
            box = ttk.Spinbox(self, from_=field.low, to=field.high, width=7)
            box.set(str(value))
            return box
        if field.type == "yes":
            variable = tk.BooleanVar(self, value=bool(value))
            box = ttk.Checkbutton(self, text=field.label, variable=variable)
            box.value = variable.get
            box.variable = variable
            return box
        if field.type == "bits":
            box = ttk.Frame(self)
            marks = {}
            for at, (bit, text) in enumerate(field.choices):
                marks[bit] = tk.BooleanVar(box, value=bool(value >> bit & 1))
                ttk.Checkbutton(box, text=text, variable=marks[bit]).grid(row=at // 4, column=at % 4, sticky="w", padx=(0, 8))
            box.marks, box.value = marks, lambda: sum(1 << bit for bit, mark in marks.items() if mark.get())
            return box
        if field.type == "text":
            return TextBox(self, self.app, value, "can stay empty" in field.label)
        if field.type == "look":
            return LookBox(self, self.app, self.names, self.start)
        if field.type in ("fighter", "hit", "sound"):
            box = Pick(self, self.app, self.table(field), value)
            box.value = box.get
            return box
        make = {"action": lambda: ActionBox(self, self.app, value), "odds": lambda: OddsBox(self, self.app, value),
                "value": lambda: ValueBox(self, value, VALUE_KINDS), "place": lambda: ValueBox(self, value, PLACE_KINDS)}
        return make[field.type]()

    def table(self, field) -> str:
        if field.type == "sound":
            return field.table
        by = self.boxes["who" if field.type == "fighter" else "kind"].value()
        return ({1: "characters", 2: "monsters"} if field.type == "fighter" else {0: "commands"}).get(by, "monsters" if field.type == "fighter" else "magic")

    def dependent(self):
        """Another "who": the names to choose from are others."""
        for field in self.kind.fields:
            if field.type in ("fighter", "hit") and field.key in self.boxes:
                box, table = self.boxes[field.key], self.table(field)
                if table != box.table:
                    box.show(table, 1)

    def values(self) -> dict:
        found = dict(self.start)
        for field in self.kind.fields:
            box = self.boxes[field.key]
            if field.type == "number":
                number = whole(box, field.label or "The number")
                if not field.low <= number <= field.high:
                    raise ValueError(f"{field.label or 'The number'}: enter a number from {field.low} to {field.high}")
                found[field.key] = number
            elif field.type == "look":
                found.update(box.value())
            else:
                found[field.key] = box.value()
            if field.type == "bits" and not found[field.key]:
                raise ValueError(f"{field.label}: choose at least one")
        return found


class PlainForm(ttk.Frame):
    """The numbers of an instruction that has no form of its own."""

    SIZES = {"u8": ("B", 0, 255), "s16": ("h", -32768, 32767), "s32": ("i", -W.HIGHEST - 1, W.HIGHEST), "rel": ("", 0, 0)}

    def __init__(self, parent, raw, names):
        super().__init__(parent)
        from ffd.bsc.opcodes import ATTACK_HEADER, ATTACK_SUBOPS, IF_SUBOPS, OPCODES
        self.raw, self.fields = raw, []
        ins = W.instruction(raw)
        head = 1
        if ins.op == B.IF:
            operands, head = IF_SUBOPS[raw[1]].operands if raw[1] in IF_SUBOPS else (), 2
        elif ins.op == 0x6e:
            operands = (*ATTACK_HEADER, *(ATTACK_SUBOPS[raw[1]].operands if raw[1] in ATTACK_SUBOPS else ()))
        else:
            operands = OPCODES[ins.op].operands if ins.op in OPCODES else ()
        ttk.Label(self, text=W.raw_words(raw, names), wraplength=520, justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        at = head
        for name, size in operands:
            code, low, high = self.SIZES[size]
            if not code:
                continue
            value, = struct.unpack_from(">" + code, raw, at)
            variable = tk.StringVar(self, value=str(value))
            ttk.Label(self, text=name).grid(row=len(self.fields) + 1, column=0, sticky="w", padx=(0, 8))
            box = ttk.Spinbox(self, textvariable=variable, from_=low, to=high, width=12)
            box.grid(row=len(self.fields) + 1, column=1, sticky="w", pady=1)
            if ins.op == 0x6e and name == "sub":
                box.configure(state="disabled")             # it decides which numbers follow
            self.fields.append((name, code, low, high, at, variable))
            at += struct.calcsize(">" + code)
        if not self.fields:
            ttk.Label(self, text="There is nothing to choose.").grid(row=1, column=0, sticky="w")

    def raws(self) -> list:
        raw = bytearray(self.raw)
        for name, code, low, high, at, variable in self.fields:
            value = whole(variable, name)
            if not low <= value <= high:
                raise ValueError(f"{name}: enter a number from {low} to {high}")
            struct.pack_into(">" + code, raw, at, value)
        return [bytes(raw)]


class KindDialog(Dialog):
    """Choose a kind on the left and fill in its form. ``result`` = (kind, values), or (OTHER, [instruction])."""

    KINDS = W.STEPS

    def __init__(self, parent, app, title, kinds=None, kind=None, values=None, raw=None, only=False):
        super().__init__(parent, app)
        self.title(title)
        self.minsize(900, 400)
        self.names, self.form = W.Names(app), None
        self.kinds = {k.key: k for k in kinds or self.KINDS}
        self.given = (kind.key, dict(values or {})) if kind is not None and raw is None else None
        self.raw = raw
        panes = ttk.Frame(self.outer)
        panes.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(panes, show="tree", height=17, selectmode="browse")
        self.tree.column("#0", width=350)
        if not only:
            self.tree.pack(side="left", fill="y")
        right = ttk.Frame(panes, padding=(12, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        self.heading, self.about = tk.StringVar(self), tk.StringVar(self)
        ttk.Label(right, textvariable=self.heading, font="TkHeadingFont").pack(anchor="w")
        ttk.Label(right, textvariable=self.about, wraplength=720, justify="left").pack(anchor="w", pady=(2, 8))
        canvas = self.canvas = tk.Canvas(right, highlightthickness=0, width=760, height=340)
        bar = ttk.Scrollbar(right, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.place = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=self.place, anchor="nw")
        self.place.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        bind_form_scroll(canvas, canvas)
        groups = {}
        for each in self.kinds.values():
            if each.group and each.group not in groups:
                groups[each.group] = self.tree.insert("", "end", text=each.group, open=True, iid="group " + each.group)
            self.tree.insert(groups.get(each.group, ""), "end", iid=each.key, text=each.title)
        if raw is not None:
            self.tree.insert("", 0, iid="other", text=(W.raw_words(raw, self.names)[:60]))
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.kind_chosen())
        first = "other" if raw is not None else self.given[0] if self.given else next(iter(self.kinds))
        self.tree.selection_set(first)
        if raw is not None or self.given:
            self.tree.see(first)
        self.shown = None
        self.kind_chosen()

    def kind_chosen(self):
        chosen_ = self.tree.selection()
        if not chosen_ or chosen_[0].startswith("group ") or chosen_[0] == self.shown:
            return
        self.shown = key = chosen_[0]
        if self.form is not None:
            self.form.destroy()
        if key == "other":
            self.heading.set("An instruction without a form of its own")
            self.about.set("These are its plain numbers, as in FFOracle's notes about battle scripts. Change them only if you know what they do.")
            self.form = PlainForm(self.place, self.raw, self.names)
        else:
            kind = self.kinds[key]
            values = self.given[1] if self.given and self.given[0] == key else kind.start
            self.heading.set(kind.title)
            self.about.set(kind.words if isinstance(kind.words, str) else HELP.get(key, ""))
            self.form = KindForm(self.place, self.app, kind, values)
        self.form.pack(anchor="nw", fill="x")
        self.problem.set("")

    def values(self):
        if self.shown == "other":
            return W.OTHER, self.form.raws()
        return self.kinds[self.shown], self.form.values()


HELP = {
    "target": "Spells and attacks after this go to them. Without it, an attack chooses for itself.",
    "odds": "The more times, the more often. 80 times and 20 times are 80 % and 20 %.",
    "strength": "For everything it uses until the strength is the usual one again.",
    "number": "A monster has 16 own numbers, which are 0 when the battle starts and which nobody else sees. The 128 battle "
              "numbers are shared by all monsters of a battle; the game's own monsters use 0 to 6 and 32 to 60.",
    "switch": "The 128 battle switches are off when the battle starts and are shared by all monsters. "
              "The game's own monsters use 0 and 32 to 62.",
    "compare": "Own numbers belong to this monster alone, battle numbers to the whole battle.",
    "about": "HP, turns, status and other values are those of the one chosen last. At the start that is the monster itself.",
    "leave": "It disappears without being defeated and gives nothing. The battle ends when nobody else is left.",
    "over": "Nothing after this happens. The next turn starts from the top again.",
    "hit": "For the part \u201cWhen it was hit\u201d.",
    "turn": "The first turn is number 1.",
    "say": "The battle waits until the text was read.",
}


class ReadyDialog(KindDialog):
    KINDS = READY


class WhenDialog(Dialog):
    """The conditions of a "when": all of them have to be true. ``result`` = the tests."""

    TITLE = "When"

    def __init__(self, parent, app, tests):
        super().__init__(parent, app)
        self.names, self.tests = W.Names(app), list(tests)
        ttk.Label(self.outer, text="All of these have to be true:").pack(anchor="w")
        self.list = tk.Listbox(self.outer, width=80, height=8, exportselection=False)
        self.list.pack(fill="both", expand=True, pady=6)
        self.list.bind("<Double-Button-1>", lambda _event: self.change())
        bar = ttk.Frame(self.outer)
        bar.pack(fill="x")
        for text, command in (("And...", self.add), ("Change...", self.change), ("Remove", self.remove)):
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=(0, 6))
        self.fill(0)

    def fill(self, at):
        self.list.delete(0, "end")
        for test in self.tests:
            text = W.test_words(test, self.names)
            self.list.insert("end", text[:1].upper() + text[1:])
        self.list.selection_set(min(at, len(self.tests) - 1))

    def add(self):
        if (raw := ask_test(self, self.app)) is not None:
            self.tests.append(raw)
            self.fill(len(self.tests) - 1)

    def change(self):
        at, = self.list.curselection() or (0,)
        if (raw := ask_test(self, self.app, self.tests[at])) is not None:
            self.tests[at] = raw
            self.fill(at)

    def remove(self):
        at, = self.list.curselection() or (0,)
        if len(self.tests) > 1:
            del self.tests[at]
            self.fill(at)
        else:
            self.problem.set("One condition has to stay. Delete the whole \u201cWhen\u201d in the list instead.")

    def values(self):
        return tuple(self.tests)


def ask_test(parent, app, raw=None):
    """A condition, or None."""
    kind, values = W.read_test(raw) if raw is not None else (None, None)
    found = KindDialog(parent, app, "When...", W.TESTS, kind, values, raw if kind is W.OTHER_TEST else None).show()
    if hasattr(parent, "grab_set") and parent.winfo_exists() and isinstance(parent, Dialog):
        parent.grab_set()
    if found is None:
        return None
    kind, values = found
    return values[0] if kind is W.OTHER else raw if raw is not None and W.read_test(raw) == (kind, values) else kind.make(values)[0]


def resolved(kind, values, project) -> dict:
    """Texts that were typed get their number; new ones are added to the project."""
    return {**values, **{field.key: project.battle_text(values[field.key]) for field in kind.fields
                         if field.type == "text" and isinstance(values[field.key], str)}}
