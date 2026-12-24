"""The operand form of one event command, shared by the event window and the command tools window.

``CommandFields`` is the behaviour (fields, choices, draft, apply); a window or frame
mixes it in and supplies the widgets. ``CommandForm`` is the frame inside the event
window: it edits the selected block in place and can put another command of the same
size in its place (``command_palette``). In a project for FFSeraph the new command can have another size,
and the form also holds a new command before it is inserted (``show_new``).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from ...core.mask_dialog import open_mask
from .annotations import command_number_choices
from .battle_editor import choose_battle
from .catalogs import event_label, formation_catalogue, map_label
from .command_palette import FLOW_OPS, HINTS, PLAYER_EVENT_ID, Structure, is_replacement
from .database import bind_form_scroll, choice_value, named_choices
from .destination_picker import choose_destination, direct_transfer
from .event_commands import (category, command_fields, description, has_no_operands, is_travel, layout_summary, name,
                             update_fields)
from .event_references import block_choices
from .event_script import Command, fragment
from .ffseraph_support import describe as seraph_describe, stops as seraph_stops
from .naming import SOUND_BANKS
from .pickers import choose_into, message_choices
from .project import digest
from .script_edits import MAX_STEPS, with_steps
from .usages import packet_targets
from .validation import (COMMON_EVENT_MAP, UNCHECKED_ACTOR_OPS, Finding, actor_findings,
                         introduced_branch_findings, introduced_command_findings, rectangle_findings)


def names_story_message(packet: bytes) -> bool:
    """True when the message ID is a constant of the story bank (not indirect or a system text)."""
    return bool((len(packet) == 8 and packet[0] == 0x00 and packet[6] & 0x10)
                or (len(packet) == 6 and packet[0] == 0x3b and not packet[3] & 1))


def actor_choices(app) -> dict[str, int]:
    """Character events of the open map, and the player."""
    choices = {} if any(event["event_id"] == PLAYER_EVENT_ID for event in app.events) else {
        f"The player ({PLAYER_EVENT_ID})": PLAYER_EVENT_ID}
    choices.update((event_label(app, i), event["event_id"]) for i, event in enumerate(app.events)
                   if event["type"] == 0 and 0 <= event["event_id"] <= 255)
    return choices


def replacement_findings(packets, index: int, old: bytes) -> tuple[Finding, ...]:
    """What is lost when block ``index`` stops being ``old``."""
    if not old or old[0] not in FLOW_OPS:
        return ()
    return (Finding("event.replace.flow", "warning",
                    f"Block {index} is \"{name(old)}\": it decides what runs next. After the replacement the "
                    "event simply goes on with the next block here.",
                    "FFOracle docs/formats/events.md, Event scheduler"),)


class CommandFields:
    """Draft and apply logic for the operands of ``self.packets[self.active_index]``.

    The owner has ``app``, ``project``, ``key``, ``event_index`` and the widgets
    ``field_canvas``, ``field_contents`` and ``choice_notes``; ``shown_packet`` is the
    packet the fields describe: the applied command, or a replacement not applied yet.
    """

    shown_packet = None

    def load_event(self):
        """(Re)read the event's commands and the names its operands can refer to."""
        app = self.app
        self.source_hash = digest(app.current.raw)
        self.packets = list(app.events[self.event_index]["scripts"])
        self.actor_choices = actor_choices(app)
        self.call_event_choices = {
            event_label(app, i): event["event_id"]
            for i, event in enumerate(app.events) if 0 <= event["event_id"] <= 32767
        }
        self.map_choices = {
            map_label(app, ref.key): ref.map_id
            for ref in sorted(app.project.maps.values(), key=lambda ref: (ref.map_id, ref.pack))
            if ref.group == app.current.ref.group and 0 <= ref.map_id <= 32767
        }

    def build_fields(self, parent, height=150):
        self.field_canvas = field_canvas = tk.Canvas(parent, height=height, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=field_canvas.yview)
        field_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        field_canvas.pack(side="left", fill="both", expand=True)
        self.field_contents = ttk.Frame(field_canvas)
        field_canvas.create_window((0, 0), window=self.field_contents, anchor="nw")
        self.field_contents.bind("<Configure>", lambda _: field_canvas.configure(
            scrollregion=field_canvas.bbox("all")))
        bind_form_scroll(field_canvas, field_canvas)
        bind_form_scroll(field_canvas, self.field_contents)
        self.variables = {}
        self.controls = {}
        self.initial_values = {}
        self.active_index = None
        self.shown_packet = None
        self.choice_notes = tk.StringVar(self)

    def clear_fields(self):
        for widget in self.field_contents.winfo_children():
            widget.destroy()
        self.variables = {}
        self.controls = {}
        self.initial_values = {}
        self.shown_packet = None

    def field_choices(self, packet, field):
        """(choices or None, note) for one operand: labels -> numbers."""
        project = self.project
        if options := command_number_choices(project, packet, field):
            return options, ""
        try:
            if field.name == "Formation ID":
                return ({label: ident for label, (_, ident, _) in
                         formation_catalogue(self.app, project.maps[self.key].group).items()
                         if field.minimum <= ident <= field.maximum},
                        "Formation list uses candidate map bank; runtime bank may differ.")
            if field.name == "Message ID (signed)" and names_story_message(packet):
                return (message_choices(project, project.maps[self.key].group),
                        "Message choices use the map's story bank as a candidate; runtime bank may differ.")
        except (OSError, ValueError, KeyError, IndexError):
            return None, ""
        if not field.reference:
            return None, ""
        try:
            options = {"events": lambda: self.actor_choices, "call_events": lambda: self.call_event_choices,
                       "maps": lambda: self.map_choices, "block": lambda: block_choices(self.packets)}.get(
                field.reference, lambda: named_choices(self.app, field.reference, field.minimum, field.maximum))()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            return None, f"Names unavailable for {field.reference}: {exc}. Enter an ID."
        if field.reference == "characters" and field.minimum == -1:
            special = "Whole party" if "whole party" in field.name else "Empty"
            options = {f"-1: {special}": -1, **options}
        return options, ""

    def show_fields(self, packet, ask=(), destinations=True):
        """Lay out the operands of ``packet``; those named in ``ask`` start empty."""
        self.shown_packet = packet
        width = getattr(self, "choice_width", 32)
        for row, field in enumerate(field for field in command_fields(packet)
                                    if destinations or field.reference != "block"):
            label = ttk.Label(self.field_contents, text=field.name)
            label.grid(row=row, column=0, sticky="w", padx=4)
            bind_form_scroll(self.field_canvas, label)
            value = field.read(packet)
            var = tk.StringVar(self, value=str(value))
            if field.choices:
                options = {f"{v}: {label}": v for v, label in field.choices}
                if value not in options.values():
                    options[f"{value}: Original (preserved)"] = value
                var.set(next(label for label, number in options.items() if number == value))
                control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options),
                                       state="readonly", width=width)
            else:
                options, note = self.field_choices(packet, field)
                if note:
                    self.choice_notes.set(note)
                if options is None:
                    control = ttk.Spinbox(self.field_contents, textvariable=var,
                                          from_=field.minimum, to=field.maximum, width=12)
                else:
                    var.set(next((label for label, number in options.items() if number == value), str(value)))
                    control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options), width=width)
            if field.name in ask:
                var.set("")
            control.grid(row=row, column=1, sticky="w")
            bind_form_scroll(self.field_canvas, control, focus=True)
            if field.bit_labels:
                button = ttk.Button(self.field_contents, text="Choose...",
                                    command=lambda variable=var, f=field:
                                    open_mask(self.winfo_toplevel(), variable, f.bit_labels, f.size * 8, f.signed))
                button.grid(row=row, column=2, padx=4)
                bind_form_scroll(self.field_canvas, button, focus=True)
            if options and not field.bit_labels and not field.choices:
                if field.name == "Formation ID":
                    command = lambda v=var, o=options: self.browse_formation_operand(v, o)
                else:
                    command = lambda v=var, o=options, title=field.name: choose_into(
                        self.winfo_toplevel(), title, v, o)
                button = ttk.Button(self.field_contents, text="Browse...", command=command)
                button.grid(row=row, column=2, padx=4)
                bind_form_scroll(self.field_canvas, button, focus=True)
            self.variables[field.name] = (var, options)
            self.controls[field.name] = control
            self.initial_values[field.name] = var.get()

    def is_replacing(self):
        return (self.active_index is not None and self.shown_packet is not None
                and self.shown_packet != self.packets[self.active_index])

    def has_draft(self):
        return self.is_replacing() or any(var.get() != self.initial_values[field]
                                          for field, (var, _options) in self.variables.items())

    def confirm_discard_draft(self):
        if not self.has_draft():
            return True
        return messagebox.askyesno("Discard command draft?",
                                   "The current command has unapplied changes. Discard them?",
                                   parent=self.winfo_toplevel())

    def browse_destination(self):
        if self.active_index is None or not direct_transfer(self.shown_packet):
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the command editor")
            fields = ("Map ID", "X coordinate", "Y coordinate")
            current = [0 if (value := self.variables[f][0].get()) == "" else choice_value(value, self.variables[f][1])
                       for f in fields]
            result = choose_destination(self.winfo_toplevel(), self.app, self.project.maps[self.key].group, *current)
            if result is None:
                return
            # Draft only; normal Apply retains all existing validation and history.
            if is_travel(self.shown_packet):    # the layer that the party walks on there
                m = next(self.project.map(key) for key, ref in self.project.maps.items()
                         if (ref.group, ref.map_id) == (self.project.maps[self.key].group, result[0]))
                fields, result = (*fields, "Layer"), (*result, m.info["spawn_layer"])
            for field, value in zip(fields, result):
                variable, options = self.variables[field]
                variable.set(next((label for label, ident in (options or {}).items() if ident == value), str(value)))
            self.choice_notes.set("Destination selected in candidate map bank. Apply to commit; "
                                  + ("facing" if "Layer" in fields else "layer and facing") + " unchanged.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def browse_formation_operand(self, variable, options):
        if self.app.project is not self.project:
            self.app.error(ValueError("Project changed; reopen the command editor"))
            return
        try:
            bank = self.project.maps[self.key].group
            current = next((ident for label, ident in options.items()
                            if label == variable.get() or str(ident) == variable.get()), None)
            chosen = choose_battle(self.winfo_toplevel(), self.app, bank, current, among=set(options.values()))
            if chosen is not None:
                variable.set(next(label for label, ident in options.items() if ident == chosen[1]))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def open_message(self):
        try:
            variable, choices = self.variables["Message ID (signed)"]
            if variable.get() == "":
                raise ValueError("Choose a message first")
            ident = choice_value(variable.get(), choices)
            if ident < 0:
                raise ValueError("This negative message ID cannot be opened as a story record")
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            from .message_dialog import MessageDialog
            MessageDialog(self.app, self.project.maps[self.key].group, ident)
        except (ValueError, KeyError) as exc:
            self.app.error(exc)

    def new_message(self):
        """Write a new message for this command: it is added to the map's bank and chosen here."""
        from .message_dialog import ask_new_message
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            bank = self.project.maps[self.key].group
            values = ask_new_message(self.winfo_toplevel(), bank, self.project.message_count(bank))
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)
            return None
        if values is None or (ident := self.app.add_message(bank, values, self.winfo_toplevel())) is None:
            return None
        if not self.winfo_exists() or "Message ID (signed)" not in self.variables:
            return ident
        variable, _old = self.variables["Message ID (signed)"]
        choices = message_choices(self.project, bank)
        self.variables["Message ID (signed)"] = variable, choices
        if (control := self.controls.get("Message ID (signed)")) is not None:
            control.configure(values=tuple(choices))
        variable.set(next(label for label, number in choices.items() if number == ident))
        self.choice_notes.set("The new message is chosen. Apply or Insert to use it in this command.")
        return ident

    def draft_packet(self):
        """The command as drafted; raises ValueError naming an operand that is still empty."""
        for field, (var, _options) in self.variables.items():
            if not var.get().strip():
                raise ValueError(f"Choose a value for {field}")
        return update_fields(self.shown_packet, {field: choice_value(var.get(), options)
                                                 for field, (var, options) in self.variables.items()})

    def draft_findings(self, index, old, new, replacing):
        # For a replacement every operand is new: compare with bytes that match none of them.
        before = b"\xff" * len(new) if replacing else old
        findings = replacement_findings(self.packets, index, old) if replacing else ()
        findings += introduced_command_findings(old, new) + introduced_branch_findings(self.packets, index, old, new)
        return findings + self.place_findings(before, new)

    def place_findings(self, before, new):
        """What a command needs from the map it is on."""
        findings = ()
        if new and new[0] in UNCHECKED_ACTOR_OPS:
            findings += actor_findings(before, new, [ident for ident in self.actor_choices.values()
                                                     if ident != PLAYER_EVENT_ID])
        m = self.project.map(self.key)
        if new and new[0] == 0x2f and m.ref.map_id != COMMON_EVENT_MAP:
            findings += rectangle_findings(before, new, m.info["w"], m.info["h"])
        return findings

    def apply(self):
        """Write the draft through the project's guarded command edit, as one undo step."""
        if self.active_index is None or self.shown_packet is None:
            return
        index = self.active_index
        old = self.packets[index]
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            replacing = self.is_replacing()
            new = self.draft_packet()
            if new == old:
                return
            warnings = self.draft_findings(index, old, new, replacing)
            if warnings and not messagebox.askyesno(
                    "Potential event problem",
                    "\n\n".join(f.message for f in warnings) + "\n\nApply this change anyway?",
                    parent=self.winfo_toplevel()):
                return
            self.project.set_command(self.key, self.event_index, index, new, expected_hash=self.source_hash,
                                     expected_current=old, replace=replacing)
            self.app.remember(("command", self.key, (self.event_index, index, self.source_hash), old, new))
            self.packets[index] = new
            self.applied(index)
            self.app.status.set(f"{'Replaced' if replacing else 'Edited'} event {self.event_index}, "
                                f"block {index} on {self.key}")
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class CommandForm(CommandFields, ttk.Frame):
    """The selected command inside the event window."""

    choice_width = 48

    def __init__(self, parent, app, event_index, open_tools, window=None):
        """``window``: the event window (``script_editing.ScriptEditing``), for changes of the list itself."""
        super().__init__(parent)
        self.window, self.new = window, None      # new = (slot, palette entry) of a command not inserted yet
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.open_tools = open_tools
        from ...core.themes import bold_font
        self.title = tk.StringVar(self)
        ttk.Label(self, textvariable=self.title, font=bold_font(self)).pack(anchor="w")
        self.detail = tk.StringVar(self)
        self.detail_label = ttk.Label(self, textvariable=self.detail, justify="left")
        self.detail_label.pack(anchor="w", fill="x")
        # Buttons are packed before the fields so that they stay visible in a low window.
        buttons = ttk.Frame(self)
        buttons.pack(side="bottom", fill="x", pady=(4, 0))
        self.apply_button = ttk.Button(buttons, text="Apply", command=self.apply)
        self.apply_button.pack(side="left")
        self.revert_button = ttk.Button(buttons, text="Revert", command=self.revert)
        self.revert_button.pack(side="left", padx=4)
        self.replace_button = ttk.Button(buttons, text="Replace command...", command=self.replace)
        self.replace_button.pack(side="left")
        self.steps_button = ttk.Button(buttons, text="Number of steps...", command=self.change_steps)
        self.message_button = ttk.Button(buttons, text="Open message...", command=self.open_message)
        self.new_message_button = ttk.Button(buttons, text="New message...", command=self.new_message)
        self.destination_button = ttk.Button(buttons, text="Choose on map...", command=self.browse_destination)
        ttk.Button(buttons, text="More tools...", command=self.more_tools).pack(side="right")
        self.listen_button = ttk.Button(buttons, text="Listen...", command=self.listen)
        self.usage_menu = tk.Menu(self, tearoff=False)
        self.usage_button = ttk.Menubutton(buttons, text="Where used", menu=self.usage_menu)
        self.notes_frame = ttk.Frame(self)
        self.notes_frame.pack(side="bottom", fill="x")
        fields = ttk.Frame(self)
        fields.pack(fill="both", expand=True, pady=(4, 0))
        self.build_fields(fields, height=130)
        self.notes_label = ttk.Label(self.notes_frame, textvariable=self.choice_notes, justify="left")
        self.notes_label.pack(anchor="w")
        self.bind("<Configure>", self.fit_text)
        self.load_event()
        self.show(None)
        app.command_windows = [window for window in app.command_windows if window.winfo_exists()]
        app.command_windows.append(self)

    def fit_text(self, event):
        for label in (self.detail_label, self.notes_label):
            label.configure(wraplength=max(200, event.width - 8))

    def advanced(self):
        flag = getattr(self.app, "advanced", None)
        return bool(flag is not None and flag.get())

    def show(self, index, packet=None, ask=()):
        """Show block ``index`` (None: nothing selected), or ``packet`` as a draft in its place."""
        self.start_showing(index)
        if index is None:
            self.title.set("")
            self.detail.set("Select a command to edit it here.")
            for button in (self.apply_button, self.revert_button, self.replace_button):
                button.configure(state="disabled")
            return
        current = self.packets[index]
        packet = current if packet is None else packet
        replacing = packet != current
        self.show_fields(packet, ask)
        self.title.set(f"◆ {name(packet)}" + (f"  (replaces {name(current)}, not applied yet)" if replacing else ""))
        self.detail.set("\n".join(self.detail_lines(index, packet)))
        self.show_helpers(packet)
        if not replacing:
            self.show_targets(packet)
        for button, usable in ((self.apply_button, replacing or command_fields(packet)),
                               (self.revert_button, replacing or command_fields(packet)),
                               (self.replace_button, current)):
            button.configure(state="normal" if usable else "disabled")
        self.field_canvas.yview_moveto(0)

    def start_showing(self, index):
        self.clear_fields()
        self.choice_notes.set("")
        self.active_index, self.new = index, None
        self.apply_button.configure(text="Apply")
        self.revert_button.configure(text="Revert")
        for button in (self.steps_button, self.message_button, self.new_message_button, self.destination_button,
                       self.listen_button, self.usage_button):
            button.pack_forget()

    def show_helpers(self, packet):
        if self.window is not None and packet[:1] == b"\x68" and len(packet) == 5 + packet[4]:
            self.steps_button.pack(side="left", padx=4)
        if names_story_message(packet):
            self.message_button.pack(side="left", padx=4)
            if "Message ID (signed)" in self.variables:
                self.new_message_button.pack(side="left")
        if direct_transfer(packet):
            self.destination_button.pack(side="left", padx=4)

    def show_new(self, slot, entry, packet=None, ask=None):
        """A new command as a draft; Insert puts it in at ``slot``."""
        at = len(self.packets) if slot.before is None else slot.before
        if packet is None:
            packet = entry.start(None, at - 1, self.usual_actor())
        self.start_showing(None)
        self.new = slot, entry
        self.show_fields(packet, entry.ask if ask is None else ask, not isinstance(entry, Structure))
        self.title.set(f"◆ {entry.title}  (new, not inserted yet)")
        where = (f"Goes before block {slot.before}." if slot.before is not None else
                 "Goes to the end of this branch." if slot.inside is not None else "Goes to the end of the event.")
        self.detail.set("\n".join(line for line in (
            entry.hint, "FFSeraph does not run this command yet." if seraph_stops(packet[0]) else "", where) if line))
        self.show_helpers(packet)
        self.apply_button.configure(state="normal", text="Insert")
        self.revert_button.configure(state="normal", text="Cancel")
        self.replace_button.configure(state="disabled")
        self.field_canvas.yview_moveto(0)

    def usual_actor(self) -> int:
        """The actor a new command starts with: this event when it is a character, or the player."""
        event = self.app.events[self.event_index]
        own = event["type"] == 0 and event["event_id"] in self.actor_choices.values()
        return event["event_id"] if own else PLAYER_EVENT_ID

    def has_fields(self):
        return bool(self.variables)

    def has_draft(self):
        return self.new is not None or super().has_draft()

    def change_steps(self):
        """A longer or shorter route; new steps are pauses."""
        now = self.shown_packet[4]
        count = simpledialog.askinteger("Number of steps", f"Steps of the route (1 to {MAX_STEPS}):", initialvalue=now,
                                        minvalue=1, maxvalue=MAX_STEPS, parent=self.winfo_toplevel())
        if count is None or count == now:
            return
        try:
            packet = with_steps(self.draft_packet(), count)
        except ValueError as exc:
            self.app.error(exc)
            return
        if self.new is not None:
            self.show_new(*self.new, packet, ())
        else:
            self.show(self.active_index, packet)

    def apply(self):
        """An operand change or a command of the same size as before; others change the list."""
        if self.new is None and not (self.is_replacing() and len(self.shown_packet) != len(self.packets[self.active_index])):
            super().apply()
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            packet = self.draft_packet()
            index, old = self.active_index, b"" if self.new is not None else self.packets[self.active_index]
            findings = introduced_command_findings(old, packet) + self.place_findings(b"\xff" * len(packet), packet)
            if self.new is None:
                findings = replacement_findings(self.packets, index, old) + findings
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)
            return
        questions = [finding.message for finding in findings]
        if self.new is not None:
            slot, entry = self.new
            what = (fragment([Command(packet), *map(Command, entry.parts)]) if isinstance(entry, Structure)
                    else Command(packet))
            self.window.insert_new(slot, what, name(packet), questions)
            return
        origin = None
        if old[0] == packet[0] == 0x68:              # the same command with another number of steps
            origin = self.project.event_script(self.project.map(self.key), self.event_index)[index].origin
        def change(script):
            script.replace(index, Command(packet, origin))
            return index, index + 1
        self.window.change_commands(change, f"Replaced block {index}", questions)

    def show_targets(self, packet):
        """Offer Find usages for each thing the applied command names, and Listen for a sound."""
        ref, places = self.project.maps[self.key], {}
        for key, other in self.project.maps.items():
            places.setdefault((other.group, other.map_id), key)
        self.targets = []
        for (kind, *rest), _role in packet_targets(packet):
            if kind == "place":
                target = ("map", places[ref.group, rest[0]]) if (ref.group, rest[0]) in places else None
            elif kind == "story":
                target = "message", ref.group, rest[0]
            elif kind in ("call", "actor"):
                here = any(event["event_id"] == rest[0] for event in self.app.events)
                target = (("event", self.key, rest[0]) if here and ref.map_id != COMMON_EVENT_MAP else
                          ("common", rest[0]) if kind == "call" else None)
            else:
                target = (kind, *rest)
            if target is not None and target not in self.targets:
                self.targets.append(target)
        self.usage_menu.delete(0, "end")
        namer = self.app.namer()
        for target in self.targets[:30]:
            self.usage_menu.add_command(label=" ".join(namer.label(target).split())[:90],
                                        command=lambda t=target: self.app.open_usages(t))
        if self.targets:
            self.usage_button.pack(side="left", padx=4)
        if any(target[0] in SOUND_BANKS for target in self.targets):
            self.listen_button.pack(side="left")

    def listen(self):
        """Hear the drafted song, jingle or sound, applied or not."""
        kind = next(target[0] for target in self.targets if target[0] in SOUND_BANKS)
        try:
            variable, options = self.variables["Audio ID"]
            self.app.open_sound_test((kind, choice_value(variable.get(), options)))
        except (KeyError, ValueError) as exc:
            self.app.error(exc)

    def detail_lines(self, index, packet):
        if not packet:
            return ["An empty block. It cannot be changed."]
        lines = []
        if self.advanced():
            lines += [f"Block {index} · {category(packet)} · {len(packet)} bytes: {packet.hex(' ')}",
                      description(packet), layout_summary(packet), seraph_describe(packet[0])]
        else:
            lines.append(HINTS.get(packet[0], ""))
            if seraph_stops(packet[0]):
                lines.append("FFSeraph does not run this command yet.")
        if not command_fields(packet):
            lines.append("There is nothing to set for this command." if has_no_operands(packet) or is_replacement(packet, packet) else
                         "FFArchitect cannot change this command yet.")
        return [line for line in lines if line]

    def revert(self):
        new, self.new = self.new, None
        self.show(self.active_index)
        if new is not None and self.window is not None:
            self.window.show_selected()

    def replace(self):
        """Pick another command; it becomes a draft until applied."""
        if self.active_index is None or not self.packets[self.active_index]:
            return
        if not self.confirm_discard_draft():
            return
        from .command_picker import choose_command
        index = self.active_index
        entry = choose_command(self.winfo_toplevel(), len(self.packets[index]))
        if entry is None or self.active_index != index:
            return
        length = len(self.packets[index])
        packet = entry.start(length if entry.fits(length) else None, index, self.usual_actor())
        self.show(index, packet, entry.ask)
        self.choice_notes.set("Draft: set the values, then Apply. Undo brings the old command back.")

    def more_tools(self):
        if self.confirm_discard_draft():
            self.revert()
            self.open_tools(self.active_index)

    def refresh(self, selected):
        """After any change to the event: keep an unapplied draft whose command is still the same."""
        index, before, new = self.active_index, self.packets, self.new
        keep = index is not None and index == selected and self.has_draft()
        self.load_event()
        if new is not None and self.packets == before:
            return
        if keep and index < len(self.packets) and self.packets[index] == before[index]:
            return
        self.show(selected if selected is not None and selected < len(self.packets) else None)

    def applied(self, index):
        self.show(index)
        if self.app.current and self.app.current.ref.key == self.key:
            self.app.refresh_events()
