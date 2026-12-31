"""Named rows and schema-driven field editing for module tables."""
from __future__ import annotations

import json
import tkinter as tk
from tkinter import simpledialog, ttk

from ...core.pickers import choose_label
from . import objects


def title(name):
    return name.replace("_", " ").capitalize()


def row_name(project, name, index):
    table = project.tables[name]
    for column in ("name", "name_en", "en", "title", "name_ja", "map", "number"):
        if column in table["kinds"]:
            text = str(project.value(name, index, column)).strip().splitlines()
            if text:
                return f"{text[0][:80]}  [{index}]"
    return f"Row {index}"


def display(project, kind, value):
    if kind[0] == "ref":
        return "None" if value is None else row_name(project, kind[1], value)
    if kind[0] == "list":
        return json.dumps(value)
    return str(value)


class FieldDialog(simpledialog.Dialog):
    """Keep multiline text intact and let a failed validation leave the form open."""
    def __init__(self, parent, key, kind, value):
        self.editor, self.key, self.kind, self.value = parent, key, kind, value
        super().__init__(parent, title(key.split(":")[1]))

    def body(self, frame):
        hint = "Text"
        if self.kind[0] == "list":
            hint = "Enter a list in brackets, e.g. [1, 2, 3]."
            if self.kind[1] == "ref":
                hint += f" Use row numbers in {title(self.kind[-1])} or null."
        elif self.kind[0] != "text":
            from .format import checker
            lo, hi = checker().NUMBERS[self.kind[0]][2:]
            hint = f"Whole number from {lo} to {hi}"
        ttk.Label(frame, text=hint, wraplength=480).pack(anchor="w", pady=6)
        self.field = tk.Text(frame, width=58, height=7 if self.kind[0] in ("text", "list") else 1, wrap="word")
        self.field.pack()
        self.field.insert("1.0", display(self.editor.app.project, self.kind, self.value))
        self.problem = ttk.Label(frame, wraplength=480)
        self.problem.pack(anchor="w")
        return self.field

    def validate(self):
        raw = self.field.get("1.0", "end-1c")
        try:
            value = raw if self.kind[0] == "text" else json.loads(raw)
            self.editor.change(self.key, value)
            return True
        except (ValueError, RecursionError) as exc:
            self.problem.config(text=str(exc))
            return False


def remedy_help(effect, amount):
    if not effect:
        return "Battle only."
    if effect == "revive":
        return f"Revives with {amount} HP."
    if effect == "both":
        return f"Restores {amount} HP and {amount} MP."
    return f"Restores {amount} {effect.upper()}."


class RemedyDialog(simpledialog.Dialog):
    """The player reads the effect and amount together."""
    def body(self, frame):
        editor = self.parent
        project, name, i = editor.app.project, editor.name, editor.index
        ttk.Label(frame, text=row_name(project, name, i)).pack(anchor="w", pady=6)
        self.effect = ttk.Combobox(frame, state="readonly", values=list(objects.REMEDIES.values()))
        self.effect.set(objects.REMEDIES.get(project.value(name, i, "field"), ""))
        self.effect.pack(fill="x")
        self.effect.bind("<<ComboboxSelected>>", self.toggle)
        ttk.Label(frame, text="Amount per target").pack(anchor="w", pady=(8, 2))
        self.amount = ttk.Spinbox(frame, from_=1, to=65535)
        self.amount.set(str(project.value(name, i, "amount") or 1))
        self.amount.pack(fill="x")
        self.update_help = tk.BooleanVar(self, False)
        if project.tables[name]["kinds"].get("help") == ("text",):
            ttk.Label(frame, text="Current help", padding=(0, 8, 0, 0)).pack(anchor="w")
            ttk.Label(frame, text=project.value(name, i, "help"), wraplength=320).pack(anchor="w")
            ttk.Checkbutton(frame, text="Update menu help to match the field effect",
                            variable=self.update_help).pack(anchor="w", pady=6)
            self.preview = ttk.Label(frame, wraplength=320)
            self.preview.pack(anchor="w")
            self.amount.bind("<KeyRelease>", self.preview_help)
            self.amount.configure(command=self.preview_help)
        self.toggle()
        self.problem = ttk.Label(frame, wraplength=300)
        self.problem.pack()
        return self.effect

    def toggle(self, event=None):
        self.amount.configure(state="normal" if self.effect.current() > 0 else "disabled")
        self.preview_help()

    def preview_help(self, event=None):
        if not hasattr(self, "preview"):
            return
        index = self.effect.current()
        try:
            amount = int(self.amount.get())
        except ValueError:
            amount = 0
        text = ""
        if index == 0 or (index > 0 and 1 <= amount <= 65535):
            text = remedy_help(list(objects.REMEDIES)[index], amount)
        self.preview.config(text=text)

    def validate(self):
        if self.effect.current() < 0:
            self.problem.config(text="Choose an effect.")
            return False
        effect = list(objects.REMEDIES)[self.effect.current()]
        i = self.parent.index
        try:
            amount = int(self.amount.get()) if effect else 0
            changes = {f"{i}:field": effect, f"{i}:amount": amount}
            if self.update_help.get():
                changes[f"{i}:help"] = remedy_help(effect, amount)
            self.parent.change_fields(changes)
        except ValueError as exc:
            self.problem.config(text=str(exc))
            return False
        return True


class Database(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Module database")
        self.geometry("900x560")
        self.minsize(630, 400)
        self.names = sorted(app.project.tables)
        self.query = tk.StringVar(self)
        self.caption = tk.StringVar(self)
        left = ttk.Frame(self, padding=8)
        left.pack(side="left", fill="y")
        self.table = ttk.Combobox(left, state="readonly", width=28,
                                  values=[f"{title(n)} ({len(app.project.tables[n]['rows'])})" for n in self.names])
        self.table.pack(fill="x")
        self.table.bind("<<ComboboxSelected>>", self.select_table)
        ttk.Label(left, text="Find a row by name or number").pack(anchor="w", pady=(8, 2))
        ttk.Entry(left, textvariable=self.query).pack(fill="x")
        self.rows = tk.Listbox(left, exportselection=False)
        scroll = ttk.Scrollbar(left, command=self.rows.yview)
        scroll.pack(side="right", fill="y", pady=6)
        self.rows.config(yscrollcommand=scroll.set)
        self.rows.pack(fill="both", expand=True, pady=6)
        self.rows.bind("<<ListboxSelect>>", self.select_row)
        right = ttk.Frame(self, padding=8)
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, textvariable=self.caption, wraplength=490).pack(anchor="w", pady=(0, 6))
        self.edit = ttk.Button(right, text="Edit selected field…", command=self.edit_field)
        self.edit.pack(side="bottom", anchor="e", pady=(6, 0))
        self.fields = ttk.Treeview(right, columns=("value", "type"), selectmode="browse")
        self.fields.heading("#0", text="Field", anchor="w")
        self.fields.column("#0", width=160)
        for column, width in (("value", 240), ("type", 95)):
            self.fields.heading(column, text=title(column), anchor="w")
            self.fields.column(column, width=width)
        scroll = ttk.Scrollbar(right, command=self.fields.yview)
        scroll.pack(side="right", fill="y")
        self.fields.config(yscrollcommand=scroll.set)
        self.fields.pack(fill="both", expand=True)
        self.fields.bind("<Double-Button-1>", self.edit_field)
        self.fields.bind("<Return>", self.edit_field)
        self.query.trace_add("write", lambda *_: self.refresh())
        self.table.current(self.names.index("characters") if "characters" in self.names else 0)
        self.select_table()

    def select_table(self, _event=None):
        self.name = self.names[self.table.current()]
        self.index = 0
        self.query.set("")

    def refresh(self):
        term = self.query.get().strip().casefold()
        table = self.app.project.tables[self.name]
        self.indices = []
        labels = []
        for i in range(len(table["rows"])):
            label = row_name(self.app.project, self.name, i)
            if term in label.casefold():
                self.indices.append(i)
                labels.append(label)
        self.rows.delete(0, "end")
        if labels:
            self.rows.insert("end", *labels)
            selected = self.indices.index(self.index) if self.index in self.indices else 0
            self.rows.selection_set(selected)
            self.rows.see(selected)
        self.select_row()

    def select_row(self, _event=None):
        project = self.app.project
        table = project.tables[self.name]
        advanced = self.app.advanced.get()
        self.fields.configure(displaycolumns=("value", "type") if advanced else ("value",))
        previous = self.fields.selection()
        self.fields.delete(*self.fields.get_children())
        self.edit.configure(state="disabled")
        if not self.rows.curselection():
            self.caption.set("No matching rows")
            return
        self.index = self.indices[self.rows.curselection()[0]]
        label = row_name(project, self.name, self.index)
        if self.name == "figures":
            label += "  ·  Walking sheets are read-only"
        else:
            self.edit.configure(state="normal")
        self.caption.set(label + ("\n" + table["source"]["from"] if advanced else ""))
        for column, kind in table["kinds"].items():
            value = project.value(self.name, self.index, column)
            changed = value != table["rows"][self.index][column]
            text = display(project, kind, value).replace("\n", " ")[:250]
            if column == "field" and objects.has_remedies(project, self.name):
                text = objects.REMEDIES.get(value, text)
            if self.name == "people" and column == "opens_shop":
                if value == -1:
                    text = "None"
                elif value in objects.available(project, "shops"):
                    text = row_name(project, "shops", value)
            self.fields.insert("", "end", iid=column, text=("* " if changed else "") + title(column),
                               values=(text, ":".join(kind)))
        if previous and self.fields.exists(previous[0]):
            self.fields.selection_set(previous[0])
            self.fields.see(previous[0])

    def edit_field(self, _event=None):
        if not self.fields.selection() or self.name == "figures":
            return
        column = self.fields.selection()[0]
        project = self.app.project
        kind = project.tables[self.name]["kinds"][column]
        value = project.value(self.name, self.index, column)
        key = f"{self.index}:{column}"
        merchant = self.name == "people" and column == "opens_shop"
        if column in ("field", "amount") and objects.has_remedies(project, self.name):
            RemedyDialog(self, "Field remedy")
        elif kind[0] == "ref" or merchant:
            target = "shops" if merchant else kind[1]
            choices = {"None": -1 if merchant else None}
            indices = objects.available(project, target) if merchant else range(len(project.tables[target]["rows"]))
            for i in indices:
                choices[row_name(project, target, i)] = i
            current = next((label for label, number in choices.items() if number == value), "None")
            label = choose_label(self, title(column), choices, current)
            if label is not None:
                try:
                    self.change(key, choices[label])
                except ValueError as exc:
                    self.app.error(exc)
        else:
            FieldDialog(self, key, kind, value)

    def change(self, key, value):
        self.change_fields({key: value})

    def change_fields(self, changes):
        self.app.apply_edit("field", self.name, lambda: self.app.project.set_fields(self.name, changes))
        if self.name in ("maps", "maps_android"):
            self.app.fill_maps()
        if self.name in ("maps", "exits", "people", "chests", "fights", "battles"):
            self.app.render()
        self.refresh()
