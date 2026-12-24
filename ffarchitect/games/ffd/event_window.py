"""RPG Maker-style event window: one place for an event's page (M3a).

The window gathers the event's conditions, graphic, trigger, movement and a
structured ◆ command list (``command_list.structure``). It adds no new write
capability: conditions, graphic, movement and commands open the existing
editors, and the trigger uses the same project operation as the Events dock.
FFD events have a single page; the window does not suggest otherwise.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from PIL import ImageTk

from .command_list import CASE, ELSE, IF, LABEL, NO, TAIL, YES_NO, structure
from .event_commands import COMPARISONS, command_fields

CONTAINERS = (IF, YES_NO, ELSE, NO, CASE)
TRIGGERS = {
    0: "Called by an event or the engine",
    1: "Action button in front",
    2: "Player hits active event actor",
    3: "Moving event actor hits player",
    4: "Automatic while conditions hold",
    5: "Parallel while conditions hold",
    6: "Player finishes a step inside rectangle",
    7: "Player is in rectangle (every frame)",
    8: "Action button inside rectangle",
}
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


def condition_lines(appearance: bytes) -> list[str]:
    """Enabled appearance conditions in words (31 header bytes from offset 9)."""
    lines = []
    for offset in (0, 5):
        if appearance[offset]:
            state = "On" if appearance[offset + 4] else "Off"
            lines.append(f"Switch {appearance[offset + 1]}:{_s16(appearance, offset + 2)} is {state}")
    if appearance[10]:
        comparison = dict(COMPARISONS).get(appearance[18], f"comparison {appearance[18]}")
        lines.append(f"Variable {appearance[11]}:{_s16(appearance, 12)} {comparison.lower()} "
                     f"{_s32(appearance, 14)}")
    if appearance[19]:
        lines.append(f"Item {_s16(appearance, 20)} in the bag")
    if appearance[22]:
        lines.append(f"Party member {_s16(appearance, 23)}")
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
        ident = message_id(packets[row.block]) if row.block is not None and row.block < len(packets) else None
        label = lookup(ident) if ident is not None and ident >= 0 and row.kind != LABEL else None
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


class EventWindow(tk.Toplevel):
    """The open event's page. ``app.tool_window('event')`` keeps one at a time."""

    def __init__(self, app, event_index):
        super().__init__(app)
        self.app = app
        self.key = app.current.ref.key
        self.event_index = event_index
        self.geometry("1100x700")
        self.minsize(760, 460)
        self.rows = []
        self.items = {}
        self._messages = None
        outer = ttk.Frame(self, padding=6)
        outer.pack(fill="both", expand=True)
        self.heading = tk.StringVar()
        ttk.Label(outer, textvariable=self.heading, font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        ttk.Label(outer, text="FFD events have one page. Indentation is derived from verified branch "
                  "targets (If-not-goto, yes/no, jump); other branches show as jumps with ■ labels. "
                  "Editing opens the existing editors; nothing is inserted or moved.",
                  wraplength=1050).pack(anchor="w", pady=(0, 4))
        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes, width=300), ttk.Frame(panes)
        panes.add(left, weight=0)
        panes.add(right, weight=1)
        self._build_page(left)
        self._build_commands(right)
        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(6, 0))
        ttk.Button(bottom, text="Close", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="Locate on map", command=self.locate).pack(side="right", padx=4)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.refresh()

    # Page (left) -------------------------------------------------------
    def _build_page(self, left):
        conditions = ttk.LabelFrame(left, text="Conditions", padding=4)
        conditions.pack(fill="x", pady=2)
        self.conditions = tk.StringVar()
        ttk.Label(conditions, textvariable=self.conditions, wraplength=280, justify="left").pack(anchor="w")
        ttk.Button(conditions, text="Edit conditions...", command=lambda: self.via_app("open_appearance")).pack(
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
        trigger = ttk.LabelFrame(left, text="Trigger", padding=4)
        trigger.pack(fill="x", pady=2)
        self.trigger = tk.StringVar()
        self.trigger_combo = ttk.Combobox(trigger, textvariable=self.trigger, state="readonly", width=40)
        self.trigger_combo.pack(fill="x")
        ttk.Button(trigger, text="Apply trigger", command=self.apply_trigger).pack(anchor="w", pady=(4, 0))
        movement = ttk.LabelFrame(left, text="Movement", padding=4)
        movement.pack(fill="x", pady=2)
        self.movement = tk.StringVar()
        ttk.Label(movement, textvariable=self.movement, wraplength=280).pack(anchor="w")
        self.movement_button = ttk.Button(movement, text="Edit movement...",
                                          command=lambda: self.via_app("open_movement"))
        self.movement_button.pack(anchor="w", pady=(4, 0))
        place = ttk.LabelFrame(left, text="Placement", padding=4)
        place.pack(fill="x", pady=2)
        self.placement = tk.StringVar()
        ttk.Label(place, textvariable=self.placement, wraplength=280).pack(anchor="w")

    # Commands (right) --------------------------------------------------
    def _build_commands(self, right):
        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Label(bar, text="Commands").pack(side="left")
        ttk.Button(bar, text="Collapse all", command=lambda: self.expand(False)).pack(side="right")
        ttk.Button(bar, text="Expand all", command=lambda: self.expand(True)).pack(side="right", padx=4)
        ttk.Button(bar, text="Branch graph...", command=self.open_graph).pack(side="right")
        ttk.Button(bar, text="Edit command...", command=self.edit_selected).pack(side="right", padx=4)
        frame = ttk.Frame(right)
        frame.pack(fill="both", expand=True, pady=4)
        self.tree = ttk.Treeview(frame, columns=("block",), show="tree headings", selectmode="browse")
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
        self.tree.bind("<Double-Button-1>", lambda _event: self.edit_selected())
        self.tree.bind("<Return>", lambda _event: self.edit_selected())
        self.detail = tk.StringVar()
        ttk.Label(right, textvariable=self.detail, wraplength=760, justify="left").pack(anchor="w")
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
        self.conditions.set("\n".join(condition_lines(bytes(h[9:40]))))
        character = event["type"] == 0
        self.graphic_button.configure(state="normal" if character else "disabled")
        self.movement_button.configure(state="normal" if character else "disabled")
        self.movement.set(movement_line(event) if character else "Not a character event.")
        self.placement.set(f"Position {h[2]}, {h[3]} · rectangle {h[4]} × {h[5]}")
        self.show_graphic(event, character)
        self.trigger_values = {f"{number}: {label}": number for number, label in TRIGGERS.items()}
        if event["boot"] not in TRIGGERS:
            self.trigger_values[f"{event['boot']}: Unrecognized original (preserved)"] = event["boot"]
        self.trigger_combo.configure(values=tuple(self.trigger_values))
        self.trigger.set(next(label for label, number in self.trigger_values.items() if number == event["boot"]))
        self._messages = None          # message edits may have changed the bank
        self.fill_commands()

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
        selected = self.selected_block()
        self.tree.delete(*self.tree.get_children())
        self.rows = with_message_text(structure(self.packets()), self.packets(), self.message_label)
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
            block = "" if row.block is None else str(row.block)
            item = self.tree.insert(parent, "end", text=prefix + row.text, values=(block,), tags=(tag,), open=True)
            self.items[item] = index
            del parents[row.depth + 1:]
            if row.kind in CONTAINERS:
                parents.append(item)
        if selected is not None:
            self.select_block(selected)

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

    def selected_block(self):
        selection = self.tree.selection() if self.rows else ()
        row = self.row_of(selection[0]) if selection else None
        return row.block if row is not None else None

    def select_block(self, block):
        for item, index in self.items.items():
            row = self.rows[index]
            if row.block == block and row.kind not in (LABEL,):
                parent = self.tree.parent(item)
                while parent:
                    self.tree.item(parent, open=True)
                    parent = self.tree.parent(parent)
                self.tree.selection_set(item)
                self.tree.focus(item)
                self.tree.see(item)
                return True
        return False

    def show_selected(self, _event=None):
        block = self.selected_block()
        packets = self.packets()
        if block is None or block >= len(packets):
            self.detail.set("")
            return
        from .event_commands import description
        self.detail.set(f"Block {block}: {description(packets[block])}")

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

    def edit_selected(self):
        block = self.selected_block()
        if block is None or block >= len(self.packets()):
            return
        from ...gui import CommandDialog
        dialog = CommandDialog(self.app, self.event_index)
        dialog.go_to_block(block)
        return dialog

    def open_graph(self):
        from .flow_view import choose_flow_block
        block = choose_flow_block(self, self.packets(), self.selected_block())
        if block is not None:
            self.select_block(block)

    def locate(self):
        if self.select_in_app():
            self.app.locate_event()
