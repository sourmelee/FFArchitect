"""Insert, delete, move, cut, copy and paste in the event window's command list.

The rules are in ``event_script``; the project keeps the result (``script_edits``). Every action is one undo step.
A list with other commands, or commands of another size, makes the map longer or shorter: only FFSeraph reads that,
so the window says so before a project becomes one for FFSeraph.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ...core.tooltips import Tooltip
from .command_list import CASE, COMMAND, ELSE, END, IF, LABEL, NO, TAIL, YES_NO
from .event_script import Command, Slot, jumps_into, slot_of, whole

BRANCHES = (ELSE, NO)


def row_range(row) -> tuple[int, int] | None:
    """The commands that belong to a row (first, end); a second branch with the jump before it."""
    if row.block is None or row.end is None or row.kind not in (COMMAND, IF, YES_NO, *BRANCHES):
        return None
    return row.block, row.end


def selected_range(rows, chosen) -> tuple[int, int] | None:
    """The commands of the ``chosen`` rows and everything between them, widened to whole structures."""
    ranges = [found for index in chosen if (found := row_range(rows[index]))]
    if not ranges:
        return None
    first, end = min(low for low, _high in ranges), max(high for _low, high in ranges)
    if len(ranges) == 1 and rows[chosen[0]].kind in BRANCHES:
        return first, end
    structures = [(row.block, row.end) for row in rows if row.kind in (IF, YES_NO)]
    while not whole(rows, first, end):
        low, high = min(((low, high) for low, high in structures
                         if low < end and first < high and not (first <= low and high <= end)
                         and not _inside(rows, low, high, first, end)), key=lambda item: item[1] - item[0])
        first, end = min(first, low), max(end, high)
    return first, end


def _inside(rows, low, high, first, end) -> bool:
    """True when the commands lie in one branch of the structure ``low``–``high``."""
    second = next((row.block for row in rows if row.kind in BRANCHES and row.block is not None and row.end == high
                   and row.block > low and row.depth == _depth(rows, low)), None)
    parts = [(low + 1, high)] if second is None else [(low + 1, second), (second + 1, high)]
    return any(a <= first and end <= b for a, b in parts)


def _depth(rows, block):
    return next(row.depth for row in rows if row.block == block and row.kind in (IF, YES_NO))


def neighbour_slot(rows, first: int, end: int, step: int, count: int) -> Slot | None:
    """Where commands ``first`` to before ``end`` go when moved one row up (-1) or down (1); None: nowhere."""
    starts = [i for i, row in enumerate(rows) if row.block == first and row.kind in (COMMAND, IF, YES_NO)]
    at = starts[0]
    if step < 0:
        for index in range(at - 1, -1, -1):
            if rows[index].kind in (COMMAND, IF, YES_NO, TAIL):
                return slot_of(rows, index, count)
        return None
    depth = rows[at].depth
    # The first row after the last one of these commands.
    index = max(i for i, row in enumerate(rows) if row.block is not None and row.kind not in (LABEL, TAIL)
                and first <= row.block < end) + 1
    while (rows[index].depth > depth or rows[index].kind in (END, CASE)          # still their own empty row and End
           or rows[index].kind == NO and rows[index].block is None):
        index += 1
    while rows[index].kind == LABEL and index + 1 < len(rows):
        index += 1
    if rows[index].kind != TAIL:
        return slot_of(rows, index + 1, count)
    if index + 1 >= len(rows):
        return None
    index += 1
    return slot_of(rows, index + 1 if rows[index].kind in BRANCHES else index, count)


class ScriptEditing:
    """Mixin of the event window; it has ``tree``, ``rows``, ``items``, ``command_form`` and ``packets()``."""

    def build_editing(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(4, 0))
        self.edit_buttons = {}
        self.edit_menu = tk.Menu(self.tree, tearoff=False)
        for key, text, command, shortcut, hint in (
                ("insert", "Insert...", self.insert_command, "Ins", "Put a new command before the selected row"),
                ("delete", "Delete", self.delete_commands, "Del", "Take the selected commands out"),
                ("cut", "Cut", self.cut_commands, "Ctrl+X", "Copy the selected commands and take them out"),
                ("copy", "Copy", self.copy_commands, "Ctrl+C", "Copy the selected commands"),
                ("paste", "Paste", self.paste_commands, "Ctrl+V", "Put the copied commands before the selected row"),
                ("up", "Move up", lambda: self.move_commands(-1), "Alt+Up", "Move the selected commands one row up"),
                ("down", "Move down", lambda: self.move_commands(1), "Alt+Down", "Move the selected commands one row down")):
            button = ttk.Button(bar, text=text, command=command)
            button.pack(side="left", padx=(0, 4))
            Tooltip(button, f"{hint} ({shortcut})")
            self.edit_buttons[key] = button
            if key in ("cut", "up"):
                self.edit_menu.add_separator()
            self.edit_menu.add_command(label=text, command=command, accelerator=shortcut)
        for keys, command in (("<Insert>", self.insert_command), ("<Delete>", self.delete_commands),
                              ("<Control-x>", self.cut_commands), ("<Control-c>", self.copy_commands),
                              ("<Control-v>", self.paste_commands), ("<Alt-Up>", lambda: self.move_commands(-1)),
                              ("<Alt-Down>", lambda: self.move_commands(1))):
            self.tree.bind(keys, lambda _event, run=command: (run(), "break")[1])
        self.tree.bind("<Button-3>", self.show_edit_menu)
        self.accepted_unknown_calls = False

    def show_edit_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item and item not in self.tree.selection():
            self.tree.selection_set(item)
            self.tree.focus(item)
        self.tree.focus_set()
        self.update_editing()
        self.edit_menu.tk_popup(event.x_root, event.y_root)

    # ---- selection ------------------------------------------------------------
    def chosen_rows(self) -> list[int]:
        return sorted(self.items[item] for item in self.tree.selection() if item in self.items)

    def chosen_range(self):
        return selected_range(self.rows, self.chosen_rows())

    def is_branch(self) -> bool:
        """A second branch alone: it can be deleted, but not stand elsewhere."""
        rows = self.chosen_rows()
        return len(rows) == 1 and self.rows[rows[0]].kind in BRANCHES

    def selection_text(self) -> str:
        """What the form says when no single command is selected."""
        rows, found = self.chosen_rows(), self.chosen_range()
        if len(rows) == 1 and self.rows[rows[0]].kind == TAIL:
            return "Insert a command here with Insert... or a double-click."
        if len(rows) > 1 and found:
            return f"{self.counted(found[1] - found[0])} selected, blocks {found[0]} to {found[1] - 1}."
        return "Select a command to edit it here."

    def insert_slot(self) -> Slot:
        rows = self.chosen_rows()
        return slot_of(self.rows, rows[0], len(self.packets())) if rows else Slot()

    def update_editing(self):
        """Offer what the selection allows."""
        found, branch, count = self.chosen_range(), self.is_branch(), len(self.packets())
        usable = {"insert": True, "delete": found, "cut": found and not branch, "copy": found and not branch,
                  "paste": self.app.script_clipboard is not None,
                  **{key: found and not branch and neighbour_slot(self.rows, *found, step, count) is not None
                     for key, step in (("up", -1), ("down", 1))}}
        for key, button in self.edit_buttons.items():
            state = "normal" if usable[key] else "disabled"
            button.configure(state=state)
            self.edit_menu.entryconfigure(button.cget("text"), state=state)

    # ---- changing -------------------------------------------------------------
    def change_commands(self, change, text, questions=()) -> bool:
        """``change(script)`` returns (first command to select, end); asks ``questions`` and what else there is to
        know first. False when nothing changed."""
        app, project = self.app, self.app.project
        if not app.current or app.current.ref.key != self.key or self.command_form.project is not project:
            self.destroy()
            return False
        questions, draft = list(questions), None
        try:
            unknown = project.script_calls(app.current, self.event_index)[1]
            if unknown and not self.accepted_unknown_calls:
                questions.append("\n".join(unknown[:4]) + "\nFFArchitect cannot keep such a block number right when "
                                 "commands before it change.")
            if not project.structural_changes():
                questions.append("This changes the size of the map. The project is then for FFSeraph: test play and "
                                 "FFSeraph builds work, builds for the original game do not. Undo takes it back.")
            if questions and not messagebox.askokcancel("Change the command list", "\n\n".join(questions), parent=self):
                return False
            self.accepted_unknown_calls = self.accepted_unknown_calls or bool(unknown)
            draft, self.command_form.new = self.command_form.new, None
            found = app.edit_script(self.key, self.event_index, change)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            if draft is not None:
                self.command_form.new = draft
            app.error(exc)
            return False
        if found is None or not self.winfo_exists():
            return False
        self.select_range(*found)
        app.status.set(f"{text} · event entry {self.event_index} of {self.key}")
        return True

    def select_range(self, first, end):
        """Select the rows of commands ``first`` to before ``end``, or the place where they were."""
        items = [item for item, index in self.items.items() if (found := row_range(self.rows[index]))
                 and first <= found[0] and found[1] <= end and self.rows[index].kind not in BRANCHES]
        depth = min((self.rows[self.items[item]].depth for item in items), default=0)
        items = [item for item in items if self.rows[self.items[item]].depth == depth]
        if not items:
            items = [item for item, index in self.items.items() if self.rows[index].block == first][:1]
        if items:
            self.show_item(items[0])
            self.tree.selection_set(items)
            self.tree.focus(items[0])
        self.show_selected()

    def insert_command(self):
        """Choose a new command; its values are set below the list before it goes in."""
        if not self.command_form.confirm_discard_draft():
            return
        from .command_picker import choose_command
        slot, rows = self.insert_slot(), self.rows
        entry = choose_command(self)
        if entry is None or not self.winfo_exists() or self.rows is not rows:
            return
        self.command_form.show_new(slot, entry)
        if self.command_form.has_fields():
            self.focus_first_field()
        else:
            self.command_form.apply()

    def insert_new(self, slot, what, title, questions=()) -> bool:
        """``what``: a :class:`Fragment`, or one :class:`Command` whose destinations are blocks of the list."""
        def change(script):
            before = len(script.blocks())
            at = script.insert_command(slot, what) if isinstance(what, Command) else script.insert(slot, what)
            return at, at + len(script.blocks()) - before
        return self.change_commands(change, f"Inserted {title}", questions)

    def delete_commands(self, verb="Deleted"):
        found = self.chosen_range()
        if found is None or not self.command_form.confirm_discard_draft():
            return
        first, end = found
        packets, questions = self.packets(), []
        if end - first > 1 and verb == "Deleted":
            questions.append(f"Delete {end - first} commands (blocks {first} to {end - 1})?")
        calls = self.app.project.script_calls(self.app.current, self.event_index)[0]
        if leading := jumps_into(packets, first, end, self.named_calls(calls)):
            questions.append("\n".join(leading[:6]) + (f"\n… and {len(leading) - 6} more" if len(leading) > 6 else "")
                             + "\nThey go on with the command after the deleted ones.")
        self.command_form.revert()
        self.change_commands(lambda script: (script.delete(first, end), (first, first))[1],
                             f"{verb} {self.counted(end - first)}", questions)

    def named_calls(self, calls):
        return [((self.app.events[event]["event_id"], block), start) for (event, block), start in calls.items()]

    @staticmethod
    def counted(number):
        return f"{number} command{'' if number == 1 else 's'}"

    def copy_commands(self) -> bool:
        found = self.chosen_range()
        if found is None or self.is_branch():
            return False
        try:
            script = self.app.project.open_script(self.app.current, self.event_index)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)
            return False
        self.app.script_clipboard = script.copy(*found), self.key
        self.app.status.set(f"Copied {self.counted(found[1] - found[0])}")
        self.update_editing()
        return True

    def cut_commands(self):
        if self.command_form.confirm_discard_draft() and self.copy_commands():
            self.delete_commands("Cut")

    def paste_commands(self):
        if self.app.script_clipboard is None or not self.command_form.confirm_discard_draft():
            return
        what, source = self.app.script_clipboard
        questions = []
        if what.leads_outside:
            questions.append("Some of these commands lead to blocks that were not copied. They go on after the "
                             "pasted commands instead.")
        if source != self.key:
            questions.append(f"These commands are from map {source}. Event, message and switch numbers in them stay "
                             "the same, but can mean something else here.")
        slot = self.insert_slot()
        self.command_form.revert()
        def change(script):
            at = script.insert(slot, what)
            return at, at + len(what.commands)
        self.change_commands(change, f"Pasted {self.counted(len(what.commands))}", questions)

    def move_commands(self, step):
        found = self.chosen_range()
        if found is None or self.is_branch():
            return
        first, end = found
        slot = neighbour_slot(self.rows, first, end, step, len(self.packets()))
        if slot is None or not self.command_form.confirm_discard_draft():
            return
        self.command_form.revert()
        def change(script):
            at = script.move(first, end, slot)
            return at, at + end - first
        self.change_commands(change, f"Moved {self.counted(end - first)} {'up' if step < 0 else 'down'}")
