"""RPG Maker-style event window: the event's page, edited in place.

The window gathers the event's conditions, graphic, trigger, movement and a
structured ◆ command list (``command_list.structure``). The selected command is
edited under the list (``command_form.CommandForm``) and can give its place to
another command of the same size (``command_palette``); conditions and movement
are forms in the window (``event_forms``). Every Apply goes through the project's
guarded operations and undo. Commands are inserted, deleted, moved and copied with
``script_editing``. FFD events have a single page; the window does not suggest otherwise.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk

from PIL import ImageTk

from ...core.themes import bold_font
from .command_list import CASE, ELSE, IF, LABEL, NO, TAIL, YES_NO, structure
from .command_form import CommandForm
from .command_words import named, nameless
from .event_commands import COMPARISONS, command_fields
from .event_forms import AppearanceForm, MovementForm
from .script_editing import ScriptEditing
from .wording import START_HELP, TRIGGER_LABELS

CONTAINERS = (IF, YES_NO, ELSE, NO, CASE)
TRIGGERS = TRIGGER_LABELS
MOVEMENT = {1: "Stand still", 2: "Wander within rectangle", 3: "Wander freely"}
FACING = {0: "Up", 1: "Down", 2: "Left", 3: "Right"}
TIMER_MODES = {0: "within [t, t+15)", 1: "outside [t, t+15)", 2: "at least t+15",
               3: "below t", 4: "at least t", 5: "at most t+15"}

# Foreground per command category (light theme, dark theme).
CATEGORY_COLOURS = {
    "Messages": ("#1f4fa8", "#8fb6ff"), "Movement": ("#8a5a00", "#e0b060"),
    "Switches": ("#b02828", "#ff8a8a"), "Variables": ("#b02828", "#ff8a8a"),
    "Wait": ("#5a5a5a", "#b8b8b8"), "Party": ("#9a4a1a", "#f0a070"),
    "Map": ("#2f7a2f", "#88d888"), "Screen": ("#1f7a5a", "#70d8b0"),
    "Audio": ("#1f7a7a", "#70d0d0"), "Flow": ("#7a2fa8", "#d09aff"),
    "Battle / menus": ("#a8285a", "#ff88b8"), "Other / unknown": ("#404040", "#d0d0d0"),
}


def _s16(data, offset):
    return int.from_bytes(data[offset:offset + 2], "big", signed=True)


def _s32(data, offset):
    return int.from_bytes(data[offset:offset + 4], "big", signed=True)


def condition_lines(appearance: bytes, names=nameless) -> list[str]:
    """Enabled appearance conditions in words (31 header bytes from offset 9); ``names``: see ``command_words``."""
    lines = []
    for offset in (0, 5):
        if appearance[offset]:
            state = "On" if appearance[offset + 4] else "Off"
            what = named("switch", appearance[offset + 1], _s16(appearance, offset + 2), names)
            lines.append(f"{what[:1].upper()}{what[1:]} is {state}")
    if appearance[10]:
        comparison = dict(COMPARISONS).get(appearance[18], f"comparison {appearance[18]}")
        what = named("variable", appearance[11], _s16(appearance, 12), names)
        lines.append(f"{what[:1].upper()}{what[1:]} {comparison.lower()} "
                     f"{_s32(appearance, 14)}")
    if appearance[19]:
        item = _s16(appearance, 20)
        lines.append(f"{names(('items', item)) or f'Item {item}'} in the bag")
    if appearance[22]:
        member = _s16(appearance, 23)
        lines.append(f"{names(('characters', member)) or f'Character {member}'} in the party")
    if appearance[25]:
        mode = TIMER_MODES.get(appearance[30], f"mode {appearance[30]}")
        lines.append(f"Script timer {mode}, t = {_s32(appearance, 26)}")
    return lines or ["None (always appears)"]


def movement_line(event) -> str:
    return (f"{MOVEMENT.get(event['move_type'], 'type ' + str(event['move_type']))}, "
            f"facing {FACING.get(event['facing'], event['facing'])}, "
            f"speed {event['speed']}, frequency {event['freq']}")


def message_id(packet: bytes) -> int | None:
    """Story message ID of a Show message (0x00) or yes/no (0x3b) packet, when constant."""
    if not packet or packet[0] not in (0x00, 0x3b):
        return None
    field = next((f for f in command_fields(packet) if f.name == "Message ID (signed)"), None)
    return field.read(packet) if field is not None else None


def with_message_text(rows, packets, lookup, limit=110):
    """Rows whose Show message / yes-no text names the message (``lookup(id)`` -> label or None)."""
    result = []
    for row in rows:
        shown = row.block is not None and row.block < len(packets) and row.kind not in (LABEL, TAIL)
        ident = message_id(packets[row.block]) if shown else None
        label = lookup(ident) if ident is not None and ident >= 0 else None
        if label:
            text = label if len(label) <= limit else label[:limit - 1] + "…"
            verb = "Show message" if packets[row.block][0] == 0x00 else "Ask yes or no"
            row = replace(row, text=f"{verb} {text}")
        result.append(row)
    return result


def is_dark(widget) -> bool:
    try:
        red, green, blue = widget.winfo_rgb(ttk.Style(widget).lookup(".", "background") or "#eeeeee")
    except tk.TclError:
        return False
    return (red + green + blue) / 3 < 0x8000


class EventWindow(ScriptEditing, tk.Toplevel):
    """The open event's page. ``app.tool_window('event')`` keeps one at a time."""

    def __init__(self, app, event_index):
        super().__init__(app)
        self.app = app
        self.key = app.current.ref.key
        self.event_index = event_index
        self.geometry("1180x780")
        self.minsize(860, 560)
        self.command_form = self.movement_form = self.appearance_form = None
        self.rows = []
        self.items = {}
        self._messages = None
        outer = ttk.Frame(self, padding=6)
        outer.pack(fill="both", expand=True)
        self.heading = tk.StringVar()
        ttk.Label(outer, textvariable=self.heading, font=bold_font(self)).pack(anchor="w")
        bottom = ttk.Frame(outer)
        bottom.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(bottom, text="Close", command=self.close).pack(side="right")
        ttk.Button(bottom, text="Locate on map", command=self.locate).pack(side="right", padx=4)
        ttk.Button(bottom, text="Where is this event used...", command=self.event_usages).pack(side="left")
        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True, pady=(4, 0))
        left, right = ttk.Frame(panes, width=300), ttk.Frame(panes)
        panes.add(left, weight=0)
        panes.add(right, weight=1)
        self._build_page(left)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        commands = ttk.Frame(self.tabs, padding=4)
        self.conditions_tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(commands, text="Commands")
        self.tabs.add(self.conditions_tab, text="Conditions")
        self._build_commands(commands)
        self._build_conditions(self.conditions_tab)
        self.bind("<Escape>", lambda _event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    # Drafts ------------------------------------------------------------
    def forms(self):
        return tuple(form for form in (self.command_form, self.movement_form, self.appearance_form)
                     if form is not None and form.winfo_exists())

    def has_draft(self):
        return any(form.has_draft() for form in self.forms())

    def confirm_discard(self):
        return not self.has_draft() or messagebox.askyesno(
            "Unapplied event changes", "This event has changes that are not applied. Discard them?", parent=self)

    def close(self):
        if self.confirm_discard():
            self.destroy()

    # Page (left) -------------------------------------------------------
    def _build_page(self, left):
        conditions = ttk.LabelFrame(left, text="Conditions", padding=4)
        conditions.pack(fill="x", pady=2)
        self.conditions = tk.StringVar()
        ttk.Label(conditions, textvariable=self.conditions, wraplength=280, justify="left").pack(anchor="w")
        ttk.Button(conditions, text="Edit conditions", command=lambda: self.tabs.select(self.conditions_tab)).pack(
            anchor="w", pady=(4, 0))
        graphic = ttk.LabelFrame(left, text="Graphic", padding=4)
        graphic.pack(fill="x", pady=2)
        self.preview = ttk.Label(graphic)
        self.preview.pack(anchor="w")
        self.graphic = tk.StringVar()
        ttk.Label(graphic, textvariable=self.graphic, wraplength=280).pack(anchor="w")
        self.graphic_button = ttk.Button(graphic, text="Change graphic...",
                                         command=lambda: self.via_app("open_sprite"))
        self.graphic_button.pack(anchor="w", pady=(4, 0))
        trigger = ttk.LabelFrame(left, text="Starts", padding=4)
        trigger.pack(fill="x", pady=2)
        self.trigger = tk.StringVar()
        self.trigger_combo = ttk.Combobox(trigger, textvariable=self.trigger, state="readonly", width=40)
        self.trigger_combo.pack(fill="x")
        self.trigger_help = tk.StringVar()
        ttk.Label(trigger, textvariable=self.trigger_help, wraplength=280).pack(anchor="w")
        self.trigger.trace_add("write", lambda *_: self.trigger_help.set(
            START_HELP.get(getattr(self, "trigger_values", {}).get(self.trigger.get()), "")))
        ttk.Button(trigger, text="Apply", command=self.apply_trigger).pack(anchor="w", pady=(4, 0))
        movement = ttk.LabelFrame(left, text="Movement at the start", padding=4)
        movement.pack(fill="x", pady=2)
        self.movement = tk.StringVar()
        self.movement_label = ttk.Label(movement, textvariable=self.movement, wraplength=280)
        self.movement_label.pack(anchor="w")
        self.movement_box = ttk.Frame(movement)
        self.movement_box.pack(fill="x")
        buttons = ttk.Frame(movement)
        buttons.pack(anchor="w", pady=(4, 0))
        self.movement_button = ttk.Button(buttons, text="Apply", command=lambda: self.movement_form.apply())
        self.movement_button.pack(side="left")
        self.movement_revert = ttk.Button(buttons, text="Revert", command=lambda: self.movement_form.revert())
        self.movement_revert.pack(side="left", padx=4)
        place = ttk.LabelFrame(left, text="Placement", padding=4)
        place.pack(fill="x", pady=2)
        self.placement = tk.StringVar()
        ttk.Label(place, textvariable=self.placement, wraplength=280).pack(anchor="w")

    def _build_conditions(self, tab):
        ttk.Label(tab, text="All conditions that are switched on must match, or the event does not appear. "
                  "FFSeraph does not support item or timer conditions yet.", wraplength=700).pack(anchor="w")
        buttons = ttk.Frame(tab)
        buttons.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Apply conditions", command=lambda: self.appearance_form.apply()).pack(side="left")
        ttk.Button(buttons, text="Revert", command=lambda: self.appearance_form.revert()).pack(side="left", padx=4)
        self.conditions_box = ttk.Frame(tab)
        self.conditions_box.pack(fill="both", expand=True, pady=(6, 0))

    # Commands (right) --------------------------------------------------
    def _build_commands(self, right):
        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Label(bar, text="Select a command to edit it below; double-click a ◆ to insert one.").pack(side="left")
        ttk.Button(bar, text="Collapse all", command=lambda: self.expand(False)).pack(side="right")
        ttk.Button(bar, text="Expand all", command=lambda: self.expand(True)).pack(side="right", padx=4)
        ttk.Button(bar, text="Branch graph...", command=self.open_graph).pack(side="right")
        tools = ttk.Frame(right)
        tools.pack(fill="x")
        split = ttk.Panedwindow(right, orient="vertical")
        split.pack(fill="both", expand=True, pady=4)
        frame = ttk.Frame(split)
        split.add(frame, weight=3)
        self.tree = ttk.Treeview(frame, columns=("block",), show="tree headings", selectmode="extended", height=8)
        self.tree.heading("#0", text="◆ Command")
        self.tree.heading("block", text="Block")
        self.tree.column("#0", width=640, stretch=True)
        self.tree.column("block", width=60, anchor="e", stretch=False)
        ys = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        dark = is_dark(self)
        for name, colours in CATEGORY_COLOURS.items():
            self.tree.tag_configure(name, foreground=colours[dark])
        self.tree.tag_configure("structure", foreground=CATEGORY_COLOURS["Flow"][dark])
        self.tree.tag_configure(LABEL, foreground=CATEGORY_COLOURS["Wait"][dark])
        self.build_editing(tools)
        self.tree.bind("<Double-Button-1>", self.double_click)
        self.tree.bind("<Return>", lambda _event: self.edit_selected())
        editor = ttk.LabelFrame(split, text="Selected command", padding=6)
        split.add(editor, weight=2)
        self.command_form = CommandForm(editor, self.app, self.event_index, self.open_tools, self)
        self.command_form.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.show_selected)

    # Data ----------------------------------------------------------------
    def event(self):
        return self.app.events[self.event_index]

    def packets(self):
        return tuple(self.event()["scripts"])

    def refresh(self):
        """Re-read the event from the editor; close when its map is no longer open."""
        if (not self.app.current or self.app.current.ref.key != self.key
                or self.event_index >= len(self.app.events)):
            self.destroy()
            return
        from .catalogs import event_label
        event = self.event()
        h = event["header"]
        self.title(f"Event {event['event_id']} — {self.key}")
        self.heading.set(f"{event_label(self.app, self.event_index)} · map {self.key}")
        self.conditions.set("\n".join(condition_lines(bytes(h[9:40]), self.names)))
        character = event["type"] == 0
        self.graphic_button.configure(state="normal" if character else "disabled")
        self.show_forms(event, character)
        self.placement.set(f"Position {h[2]}, {h[3]} · rectangle {h[4]} × {h[5]}")
        self.show_graphic(event, character)
        self.trigger_values = {f"{number}: {label}": number for number, label in TRIGGERS.items()}
        if event["boot"] not in TRIGGERS:
            self.trigger_values[f"{event['boot']}: Unrecognized original (preserved)"] = event["boot"]
        self.trigger_combo.configure(values=tuple(self.trigger_values))
        self.trigger.set(next(label for label, number in self.trigger_values.items() if number == event["boot"]))
        self._messages = None          # message edits may have changed the bank
        self.fill_commands()
        self.command_form.refresh(self.selected_block())

    def show_forms(self, event, character):
        """Conditions and movement; a form with a draft stays while its event values are the same."""
        def current(form, original):
            return form is not None and form.original == original
        if not current(self.appearance_form, event["header"][9:40]):
            if self.appearance_form is not None:
                self.appearance_form.destroy()
            self.appearance_form = AppearanceForm(self.conditions_box, self.app, self.event_index)
            self.appearance_form.pack(fill="both", expand=True)
        values = (event["move_type"], event["facing"], event["speed"], event["freq"])
        if character and not current(self.movement_form, values):
            if self.movement_form is not None:
                self.movement_form.destroy()
            self.movement_form = MovementForm(self.movement_box, self.app, self.event_index)
            self.movement_form.pack(fill="x")
        self.movement.set("" if character else "Not a character event.")
        if character:
            self.movement_label.pack_forget()
        for button in (self.movement_button, self.movement_revert):
            button.configure(state="normal" if character else "disabled")

    def show_graphic(self, event, character):
        self.preview.configure(image="")
        self.preview.image = None
        if not character:
            self.graphic.set("No graphic (not a character event).")
            return
        from .graphics import fit_image
        try:
            image, description = self.app.graphics.event(event)
            photo = ImageTk.PhotoImage(fit_image(image, 96, 96), master=self.preview)
            self.preview.configure(image=photo)
            self.preview.image = photo
            self.graphic.set(description)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.graphic.set(f"Model {event['chara_img']}, variant {event['chara_var']}: no sheet shown ({exc}).")

    def fill_commands(self):
        selected, chosen = self.selected_block(), self.selected_row()
        self.tree.delete(*self.tree.get_children())
        self.rows = with_message_text(structure(self.packets(), self.names, slots=True), self.packets(), self.message_label)
        self.items = {}
        parents = [""]          # parents[d]: tree parent of rows at depth d
        for index, row in enumerate(self.rows):
            parent = parents[min(row.depth, len(parents) - 1)]
            if row.kind in (LABEL, TAIL):
                tag, prefix = LABEL, ""
            elif row.text.startswith(":"):
                tag, prefix = "structure", ""
            else:
                tag, prefix = (row.category or "Other / unknown"), "◆ "
            block = "" if row.block is None or row.kind == TAIL and row.depth else str(row.block)
            item = self.tree.insert(parent, "end", text=prefix + row.text, values=(block,), tags=(tag,), open=True)
            self.items[item] = index
            del parents[row.depth + 1:]
            if row.kind in CONTAINERS:
                parents.append(item)
        if chosen is not None and chosen.kind == TAIL:
            self.select_place(chosen)
        elif selected is None or not self.select_block(selected):
            if self.command_form.active_index is not None:
                self.select_block(self.command_form.active_index)
        self.update_editing()

    def names(self, target):
        """Names for the listing; a map or battle number belongs to the map's own pack group."""
        return self.app.namer().in_chapter(self.app.project.maps[self.key].group)(target)

    def message_label(self, ident):
        """``id: speaker — text`` from the map group's story bank (the editor's bank)."""
        if self._messages is None:
            from .pickers import message_choices
            try:
                bank = self.app.project.maps[self.key].group
                self._messages = {number: label for label, number in
                                  message_choices(self.app.project, bank).items()}
            except (OSError, ValueError, KeyError, IndexError):
                self._messages = {}
        return self._messages.get(ident)

    def expand(self, state):
        def walk(item):
            for child in self.tree.get_children(item):
                self.tree.item(child, open=state)
                walk(child)
        walk("")

    def row_of(self, item):
        return self.rows[self.items[item]] if item in self.items else None

    def selected_row(self):
        """The row that is selected alone."""
        selection = self.tree.selection() if self.rows else ()
        return self.row_of(selection[0]) if len(selection) == 1 else None

    def selected_block(self):
        """The selected command; None for several, and for a ◆ where one can be inserted."""
        row = self.selected_row()
        return row.block if row is not None and row.kind != TAIL else None

    def select_block(self, block):
        for item, index in self.items.items():
            row = self.rows[index]
            if row.block == block and row.kind not in (LABEL, TAIL):
                self.select_item(item)
                return True
        return False

    def select_place(self, row):
        """Select the ◆ that is like ``row``."""
        for item, index in self.items.items():
            other = self.rows[index]
            if other.kind == TAIL and (other.block, other.closes, other.depth) == (row.block, row.closes, row.depth):
                self.select_item(item)
                return True
        return False

    def show_item(self, item):
        parent = self.tree.parent(item)
        while parent:
            self.tree.item(parent, open=True)
            parent = self.tree.parent(parent)
        self.tree.see(item)

    def select_item(self, item):
        self.show_item(item)
        self.tree.selection_set(item)
        self.tree.focus(item)

    def show_selected(self, _event=None):
        block = self.selected_block()
        if block is not None and block >= len(self.packets()):
            block = None               # the row after the last command
        self.update_editing()
        form = self.command_form
        if block == form.active_index:
            if block is None and form.new is None:
                form.detail.set(self.selection_text())
            return
        if not form.confirm_discard_draft():
            if form.active_index is not None:
                self.select_block(form.active_index)
            return
        form.show(block)
        if block is None:
            form.detail.set(self.selection_text())

    def set_advanced(self, _advanced):
        """The Advanced switch changed: show or hide raw bytes and storage detail."""
        if not self.command_form.has_draft():
            self.command_form.show(self.command_form.active_index)

    # Actions ---------------------------------------------------------------
    def via_app(self, method):
        """Open one of the existing property editors for this event."""
        if not self.select_in_app():
            return
        getattr(self.app, method)()

    def select_in_app(self):
        if not self.app.current or self.app.current.ref.key != self.key:
            self.destroy()
            return False
        self.app.event_list.selection_clear(0, "end")
        self.app.event_list.selection_set(self.event_index)
        self.app.event_list.see(self.event_index)
        self.app.show_event()
        return True

    def apply_trigger(self):
        if not self.select_in_app():
            return
        self.app.trigger_choice.set(self.trigger.get())
        self.app.apply_trigger()

    def double_click(self, event):
        """Edit the command, or insert one at a ◆."""
        if self.tree.identify_row(event.y):
            self.edit_selected()

    def edit_selected(self):
        """Double-click or Enter in the list: go to the first value of the command; at a ◆ insert one."""
        row = self.selected_row()
        if row is not None and row.kind == TAIL:
            self.insert_command()
            return None
        self.show_selected()
        return self.focus_first_field()

    def focus_first_field(self):
        for widget in self.command_form.field_contents.winfo_children():
            if isinstance(widget, (ttk.Combobox, ttk.Spinbox)):
                widget.focus_set()
                return widget
        return None

    def open_tools(self, block):
        """Clipboard, templates, sequences, search and branch navigation at ``block``."""
        if block is None or block >= len(self.packets()):
            return None
        from .command_dialog import CommandDialog
        dialog = CommandDialog(self.app, self.event_index)
        dialog.go_to_block(block)
        return dialog

    def open_graph(self):
        from .flow_view import choose_flow_block
        block = choose_flow_block(self, self.packets(), self.selected_block())
        if block is not None:
            self.select_block(block)

    def event_usages(self):
        from .validation import COMMON_EVENT_MAP
        ident = self.event()["event_id"]
        common = self.app.project.maps[self.key].map_id == COMMON_EVENT_MAP
        self.app.open_usages(("common", ident) if common else ("event", self.key, ident))

    def locate(self):
        if self.select_in_app():
            self.app.locate_event()
