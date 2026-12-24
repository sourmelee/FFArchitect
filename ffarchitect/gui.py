"""Tk-based map editor and retail-data inspector."""
from __future__ import annotations

import copy
import re
import subprocess
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk
from ffd.events.android import parse_android_event_pack
from ffd.events.opcodes import disassemble_script_block
from ffd.services.assets import AssetSource
from ffd.services.tables import DataContext
from ffd.text.system_message import parse_system_message_msd

from . import __version__
from .games import default_module, module_for
from .games.ffd.knowledge import Knowledge, fallback_map_name
from .games.ffd.android_versions import compare_android_sources
from .games.ffd.database import DatabaseBrowser, bind_form_scroll, choice_value, named_choices
from .games.ffd.event_commands import CATEGORIES, COMPARISONS, category, command_fields, description, has_no_operands, layout_summary, name, update_fields, clipboard_operands
from .games.ffd.ffseraph_support import describe as seraph_describe, stops as seraph_stops
from .games.ffd.playtest import check_formation_assets, formation_arguments, formation_result, map_arguments
from .games.ffd.event_references import block_choices, event_call, incoming_local_branches, local_branch_references
from .games.ffd.command_templates import (CommandTemplate, template_path, load_templates, save_templates,
    ALL_SIZES, ACTOR_SIZES, actor_context)
from .games.ffd.command_sequences import CommandSequence, MAX_STEPS, sequence_path, load_sequences, save_sequences
from .games.ffd.behavior_presets import compatible_behaviors
from .games.ffd.graphics import Graphics, fit_image, event_frame_geometry
from .games.ffd.messages import message_slots
from .games.ffd.pickers import choose_label, choose_into, choose_bank, message_choices
from .games.ffd.annotations import entry as annotation_entry, display as annotation_name, label as annotation_label, command_number_choices, bank_number_choices
from .games.ffd.catalogs import map_label, event_label, formation_catalogue
from .games.ffd.formation_browser import browse_formations
from .games.ffd.event_window import EventWindow
from .games.ffd.destination_picker import direct_transfer, choose_destination, tileset_sheet
from .games.ffd.search_catalogues import search_dialogue, command_catalogue
from .games.ffd.flow_view import choose_flow_block
from .games.ffd.tile_animation import TileAnimationPreview
from .games.ffd.chip_properties import ChipInspector, inspect_chip
from .games.ffd.terrain_overlay import TerrainOverlay, MODES
from .games.ffd.annotation_gui import edit_annotation, browse_annotations
from .core.themes import apply_theme, guard_theme_changed, THEMES
from .games.ffd.map_overview import MapOverview
from .core.map_surface import ChunkedSurface, ZOOM_FACTORS
from .core.output_panel import OutputPanel
from .games.ffd.map_tree import MapTree
from .core.tile_brush import TileBrush, LayerBrush, MAX_BRUSH_CELLS, palette_rectangle, palette_brush
from .games.ffd.brush_library import SavedBrush, metadata_identity, library_path, load_library, save_library, relabel_brush, read_brush_document, merge_brushes, export_brushes
from .games.ffd.brush_preview import brush_thumbnail, structure_thumbnail
from .games.ffd.structure_library import (SavedStructure, structure_path, load_structures, save_structures,
    relabel_structure, merge_structures, read_structure_document, export_structures, validate_cross_map)
from .core.preferences import Workspace, default_path, load_workspace, save_workspace, window_size
from .core.mask_dialog import open_mask
from .games.ffd.project import Project, digest, event_offsets
from .games.ffd.validation import (COMMON_EVENT_MAP, UNCHECKED_ACTOR_OPS, actor_findings, all_map_findings,
                         edited_map_findings, introduced_branch_findings, introduced_command_findings,
                         map_findings, rectangle_findings)


from .games.ffd.wording import TRIGGER_LABELS, START_HELP  # noqa: E402  (FFOracle's words)


class MessageDialog(tk.Toplevel):
    def __init__(self, app, bank, ident=0):
        super().__init__(app)
        self.app, self.project = app, app.project
        app.message_windows.append(self)
        self.title("Story messages")
        self.geometry("700x480")
        self.loaded = None
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="English story messages. The runtime bank can differ from the map bank; "
                  "shared IDs affect every reference. Preserve control tags unless intentionally changing them.",
                  wraplength=650).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=6)
        self.bank = tk.StringVar(value=str(bank))
        self.ident = tk.StringVar(value=str(ident))
        ttk.Label(row, text="Bank (0–15)").pack(side="left")
        ttk.Spinbox(row, textvariable=self.bank, from_=0, to=15, width=5).pack(side="left", padx=4)
        ttk.Label(row, text="Message ID").pack(side="left")
        ttk.Spinbox(row, textvariable=self.ident, from_=0, to=32766, width=8).pack(side="left", padx=4)
        ttk.Button(row, text="Load", command=self.load_record).pack(side="left", padx=6)
        browse = ttk.Frame(frame)
        browse.pack(fill="x", pady=(0, 6))
        ttk.Button(browse, text="Choose story bank...", command=self.browse_bank).pack(side="left")
        ttk.Button(browse, text="Find in bank...", command=self.browse_message).pack(side="left", padx=6)
        ttk.Button(browse, text="Search all banks...", command=self.browse_all_messages).pack(side="left")
        self.previous = ttk.Button(row, text="Previous", command=lambda: self.move_record(-1), state="disabled")
        self.previous.pack(side="left", padx=2)
        self.next = ttk.Button(row, text="Next", command=lambda: self.move_record(1), state="disabled")
        self.next.pack(side="left", padx=2)
        self.info = tk.StringVar(value="Load a message to edit it.")
        ttk.Label(frame, textvariable=self.info).pack(anchor="w")
        ttk.Label(frame, text="Speaker").pack(anchor="w")
        self.speaker = ttk.Entry(frame)
        self.speaker.pack(fill="x", pady=(0, 6))
        ttk.Label(frame, text="Message").pack(anchor="w")
        text_frame = ttk.Frame(frame)
        text_frame.pack(fill="both", expand=True)
        self.text = tk.Text(text_frame, wrap="word", undo=True)
        scrollbar = ttk.Scrollbar(text_frame, command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        self.apply_button = ttk.Button(buttons, text="Apply message", command=self.apply, state="disabled")
        self.apply_button.pack(side="right")
        ttk.Button(buttons, text="Close", command=self.close).pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.load_record()

    def values(self):
        return self.text.get("1.0", "end-1c"), self.speaker.get()

    def can_discard(self):
        return (not self.has_draft()
                or messagebox.askyesno("Unapplied message", "Discard unapplied message changes?", parent=self))

    def has_draft(self):
        return bool(self.loaded and self.values() != self.loaded[3])

    def close(self):
        if self.can_discard():
            self.destroy()

    def load_record(self, confirm=True):
        if confirm and not self.can_discard():
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this window was opened")
            bank, ident = int(self.bank.get()), int(self.ident.get())
            _filename, raw = self.project.message_source(bank)
            values = self.project.message_record(bank, ident)
            self.loaded = (bank, ident, digest(raw), values)
            self.speaker.delete(0, "end")
            self.speaker.insert(0, values[1])
            self.text.delete("1.0", "end")
            self.text.insert("1.0", values[0])
            self.text.edit_reset()
            self.info.set(f"Editing bank {bank}, message {ident}; apply before loading another.")
            self.apply_button.configure(state="normal")
            self.previous.configure(state="normal" if ident > 0 else "disabled")
            self.next.configure(state="normal" if ident + 1 < len(message_slots(raw)) else "disabled")
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def browse_bank(self):
        if self.app.project is not self.project:
            return
        try:
            bank = choose_bank(self, self.app, current=int(self.bank.get()))
            if bank is not None:
                self.browse_message(bank)
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def browse_message(self, bank=None):
        if self.app.project is not self.project:
            return
        try:
            bank = int(self.bank.get()) if bank is None else bank
            choices = message_choices(self.project, bank)
            current = next((label for label, ident in choices.items()
                            if str(ident) == self.ident.get()), "")
            label = choose_label(self, f"Story messages — bank {bank}", choices, current)
            if label is not None and self.can_discard():
                self.bank.set(str(bank))
                self.ident.set(str(choices[label]))
                self.load_record(confirm=False)
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def browse_all_messages(self):
        if self.app.project is not self.project:
            return
        current = self.loaded[:2] if self.loaded else None
        try:
            selected, readable, issues = search_dialogue(self, self.project, current)
            self.app.show_dialogue_coverage(readable, issues)
            if selected is not None and self.can_discard():
                self.bank.set(str(selected[0]))
                self.ident.set(str(selected[1]))
                self.load_record(confirm=False)
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)

    def move_record(self, step):
        if not self.loaded or not self.can_discard():
            return
        self.bank.set(str(self.loaded[0]))
        self.ident.set(str(self.loaded[1] + step))
        self.load_record(confirm=False)

    def apply(self):
        if not self.loaded:
            return
        bank, ident, source_hash, old = self.loaded
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this window was opened")
            values = self.values()
            self.project.set_message(bank, ident, values, expected_current=old, expected_hash=source_hash)
            if values != old:
                self.app.remember(("message", bank, (ident, source_hash), old, values))
                self.loaded = (bank, ident, source_hash, values)
                self.app.status.set(f"Edited message {bank}:{ident}")
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class EventPropertyDraft:
    def watch_draft(self, variables):
        self.draft_variables = tuple(variables)
        self.initial_draft_values = tuple(variable.get() for variable in self.draft_variables)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.app.property_windows = [window for window in self.app.property_windows if window.winfo_exists()]
        self.app.property_windows.append(self)

    def has_draft(self):
        return tuple(variable.get() for variable in self.draft_variables) != self.initial_draft_values

    def close(self):
        if (not self.has_draft()
                or messagebox.askyesno("Unapplied event properties",
                                       "Discard unapplied event property changes?", parent=self)):
            self.destroy()


class AppearanceDialog(EventPropertyDraft, tk.Toplevel):
    def __init__(self, app, event_index):
        super().__init__(app)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.source_hash = digest(app.current.raw)
        pos = event_offsets(app.current.raw)[event_index] + 9
        self.source = app.current.raw[pos:pos + 31]
        self.original = app.events[event_index]["header"][9:40]
        self.title(f"Event {app.events[event_index]['event_id']} appearance")
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="All enabled conditions must match. Changes can break story logic. "
                  "FFSeraph does not yet support item or timer conditions.",
                  wraplength=560).pack(anchor="w", pady=(0, 8))
        tabs = ttk.Notebook(frame)
        tabs.pack(fill="both", expand=True)
        switch_tab, other_tab = ttk.Frame(tabs, padding=4), ttk.Frame(tabs, padding=4)
        tabs.add(switch_tab, text="Switches and variable")
        tabs.add(other_tab, text="Item, party and timer")
        self.groups = []
        for i, offset in enumerate((0, 5, 10)):
            variable = i == 2
            group = ttk.LabelFrame(switch_tab, text="Variable condition" if variable else f"Switch condition {i + 1}")
            group.pack(fill="x", pady=4)
            enabled = tk.BooleanVar(value=bool(self.original[offset]))
            ttk.Checkbutton(group, text="Require this condition", variable=enabled).grid(
                row=0, column=0, columnspan=6, sticky="w")
            fields = [
                ("Bank", self.original[offset + 1], 0, 4 if variable else 5),
                ("Number", int.from_bytes(self.original[offset + 2:offset + 4], "big", signed=True), 0, 511),
            ]
            if variable:
                fields += [("Value", int.from_bytes(self.original[offset + 4:offset + 8], "big", signed=True),
                            -2147483648, 2147483647)]
            variables, widgets = [], []
            for col, (label, value, minimum, maximum) in enumerate(fields):
                ttk.Label(group, text=label).grid(row=1, column=2 * col, padx=4)
                var = tk.StringVar(value=str(value))
                control = ttk.Spinbox(group, textvariable=var, from_=minimum, to=maximum, width=12)
                control.grid(row=1, column=2 * col + 1, padx=4, pady=4)
                variables.append(var)
                widgets.append(control)
            def browse_number(bank_var=variables[0], number_var=variables[1], kind="variable" if variable else "switch"):
                try:
                    bank = int(bank_var.get())
                    options = bank_number_choices(self.project, kind, bank)
                    current = next((name for name, number in options.items() if str(number) == number_var.get()), "")
                    selected = choose_label(self, f"Choose {kind} in bank {bank}", options, current)
                    if selected is not None:
                        number_var.set(str(options[selected]))
                except ValueError as exc:
                    self.app.error(exc)
            browse = ttk.Button(group, text="Browse names...", command=browse_number)
            browse.grid(row=3, column=0, columnspan=3, sticky="w", padx=4)
            widgets.append(browse)
            choices = COMPARISONS if variable else ((0, "Off"), (1, "On"))
            raw = self.original[offset + (8 if variable else 4)]
            selected = raw if variable else int(bool(raw))
            options = {f"{value}: {label}": value for value, label in choices}
            if selected not in options.values():
                options[f"{selected}: Original"] = selected
            choice = tk.StringVar(value=next(label for label, value in options.items() if value == selected))
            ttk.Label(group, text="Comparison" if variable else "Required state").grid(row=2, column=0, padx=4)
            combo = ttk.Combobox(group, textvariable=choice, values=tuple(options), state="readonly", width=28)
            combo.grid(row=2, column=1, columnspan=3, sticky="w", padx=4, pady=4)
            widgets.append(combo)
            def toggle(*_args, flag=enabled, controls=widgets):
                for control in controls:
                    control.configure(state=("readonly" if isinstance(control, ttk.Combobox) else "normal")
                                      if flag.get() else "disabled")
            enabled.trace_add("write", toggle)
            toggle()
            self.groups.append((offset, enabled, variables, choice, options))
        self.other_groups = []
        for offset, title, table, maximum in ((19, "Item in bag", "items", 639),
                                               (22, "Party member", "characters", 23)):
            group = ttk.LabelFrame(other_tab, text=title)
            group.pack(fill="x", pady=4)
            enabled = tk.BooleanVar(value=bool(self.original[offset]))
            ttk.Checkbutton(group, text="Require this condition", variable=enabled).pack(anchor="w")
            value = int.from_bytes(self.original[offset + 1:offset + 3], "big", signed=True)
            var = tk.StringVar(value=str(value))
            try:
                options = named_choices(app, table, 0, maximum)
                var.set(next((label for label, ident in options.items() if ident == value), str(value)))
                control = ttk.Combobox(group, textvariable=var, values=tuple(options), width=35)
            except (OSError, ValueError, KeyError, IndexError) as exc:
                options = None
                control = ttk.Spinbox(group, textvariable=var, from_=0, to=maximum, width=12)
                ttk.Label(group, text=f"Names unavailable: {exc}. Enter an ID.", wraplength=500).pack(anchor="w")
            control.pack(anchor="w", padx=4, pady=4)
            enabled.trace_add("write", lambda *_args, flag=enabled, widget=control:
                              widget.configure(state="normal" if flag.get() else "disabled"))
            control.configure(state="normal" if enabled.get() else "disabled")
            if options:
                browse = ttk.Button(group, text="Browse...",
                                    command=lambda v=var, o=options, title=title: choose_into(self, title, v, o))
                browse.pack(anchor="w", padx=4)
                enabled.trace_add("write", lambda *_args, flag=enabled, widget=browse:
                                  widget.configure(state="normal" if flag.get() else "disabled"))
                browse.configure(state="normal" if enabled.get() else "disabled")
            self.other_groups.append((offset, enabled, var, options))
        ttk.Label(other_tab, text="Party matching follows the original's unusual member-count and "
                  "character-0 behavior, not just the visible party.", wraplength=520).pack(anchor="w")
        group = ttk.LabelFrame(other_tab, text="Script timer")
        group.pack(fill="x", pady=4)
        self.timer_enabled = tk.BooleanVar(value=bool(self.original[25]))
        ttk.Checkbutton(group, text="Require this condition", variable=self.timer_enabled).grid(
            row=0, column=0, columnspan=4, sticky="w")
        self.timer_ticks = tk.StringVar(value=str(int.from_bytes(self.original[26:30], "big", signed=True)))
        ttk.Label(group, text="Threshold (ticks)").grid(row=1, column=0, padx=4)
        timer_entry = ttk.Spinbox(group, textvariable=self.timer_ticks, from_=0, to=2147483632, width=14)
        timer_entry.grid(row=1, column=1, padx=4, pady=4)
        timer_modes = ((0, "Within [threshold, threshold + 15)"),
                       (1, "Outside [threshold, threshold + 15)"),
                       (2, "At least threshold + 15"), (3, "Below threshold"),
                       (4, "At least threshold"), (5, "At most threshold + 15"))
        self.timer_choices = {f"{value}: {label}": value for value, label in timer_modes}
        timer_mode = self.original[30]
        if timer_mode not in self.timer_choices.values():
            self.timer_choices[f"{timer_mode}: Original"] = timer_mode
        self.timer_mode = tk.StringVar(value=next(label for label, value in self.timer_choices.items()
                                                   if value == timer_mode))
        timer_combo = ttk.Combobox(group, textvariable=self.timer_mode, values=tuple(self.timer_choices),
                                   state="readonly", width=39)
        timer_combo.grid(row=2, column=0, columnspan=3, sticky="w", padx=4, pady=4)
        def toggle_timer(*_args):
            timer_entry.configure(state="normal" if self.timer_enabled.get() else "disabled")
            timer_combo.configure(state="readonly" if self.timer_enabled.get() else "disabled")
        self.timer_enabled.trace_add("write", toggle_timer)
        toggle_timer()
        ttk.Label(group, text="Original timer uses 15 ticks per second; device timing can differ.",
                  wraplength=500).grid(row=3, column=0, columnspan=4, sticky="w", padx=4)
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="Cancel", command=self.close).pack(side="right", padx=4)
        ttk.Button(row, text="Apply conditions", command=self.apply).pack(side="right")
        variables = []
        for _offset, enabled, fields, choice, _options in self.groups:
            variables.extend((enabled, *fields, choice))
        for _offset, enabled, value, _options in self.other_groups:
            variables.extend((enabled, value))
        variables.extend((self.timer_enabled, self.timer_ticks, self.timer_mode))
        self.watch_draft(variables)

    def apply(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            result = bytearray(self.original)
            for offset, enabled, variables, choice, options in self.groups:
                size = 9 if offset == 10 else 5
                if not enabled.get():
                    result[offset:offset + size] = self.source[offset:offset + size]
                    result[offset] = 0
                    continue
                result[offset] = self.original[offset] or 1
                bank, index = (int(value.get()) for value in variables[:2])
                if not 0 <= bank <= 255 or not -32768 <= index <= 32767:
                    raise ValueError("Condition bank or number is outside its encoded range")
                result[offset + 1] = bank
                result[offset + 2:offset + 4] = index.to_bytes(2, "big", signed=True)
                value = choice_value(choice.get(), options)
                if size == 5:
                    previous = self.original[offset + 4]
                    result[offset + 4] = previous if bool(previous) == bool(value) else value
                else:
                    number = int(variables[2].get())
                    if not -2147483648 <= number <= 2147483647:
                        raise ValueError("Variable value must fit in a signed 32-bit integer")
                    result[offset + 4:offset + 8] = number.to_bytes(4, "big", signed=True)
                    result[offset + 8] = value
            for offset, enabled, var, options in self.other_groups:
                if not enabled.get():
                    result[offset:offset + 3] = self.source[offset:offset + 3]
                    result[offset] = 0
                    continue
                ident = choice_value(var.get(), options)
                if not -32768 <= ident <= 32767:
                    raise ValueError("Condition ID must fit in a signed 16-bit integer")
                result[offset] = self.original[offset] or 1
                result[offset + 1:offset + 3] = ident.to_bytes(2, "big", signed=True)
            if self.timer_enabled.get():
                ticks = int(self.timer_ticks.get())
                if not -2147483648 <= ticks <= 2147483647:
                    raise ValueError("Timer threshold must fit in a signed 32-bit integer")
                result[25] = self.original[25] or 1
                result[26:30] = ticks.to_bytes(4, "big", signed=True)
                result[30] = choice_value(self.timer_mode.get(), self.timer_choices)
            else:
                result[25:31] = self.source[25:31]
                result[25] = 0
            data = bytes(result)
            self.project.set_appearance(self.key, self.event_index, data, expected_hash=self.source_hash,
                                        expected_current=self.original)
            if data != self.original:
                self.app.remember(("appearance", self.key, (self.event_index, self.source_hash), self.original, data))
                if self.app.current and self.app.current.ref.key == self.key:
                    self.app.refresh_events()
                self.app.status.set(f"Changed appearance conditions for event {self.event_index}")
            self.destroy()
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class MovementDialog(EventPropertyDraft, tk.Toplevel):
    def __init__(self, app, event_index):
        super().__init__(app)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.source_hash = digest(app.current.raw)
        event = app.events[event_index]
        self.original = (event["move_type"], event["facing"], event["speed"], event["freq"])
        self.title(f"Event {event['event_id']} movement")
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Scripts may change these initial settings. Wander within rectangle "
                  "uses the event rectangle as its bounds. Frame counts use retail defaults.",
                  wraplength=480).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        groups = (
            ("Movement", ((1, "Stand still"), (2, "Wander within rectangle"), (3, "Wander freely"))),
            ("Facing", ((0, "Up"), (1, "Down"), (2, "Left"), (3, "Right"))),
            ("Speed", tuple((n, f"{frames} frames per step") for n, frames in
                            enumerate((44, 30, 14, 6, 4, 22, 8, 6)))),
            ("Wander frequency", tuple((n, f"{frames} frames wait after a walk") for n, frames in
                                       enumerate((180, 90, 45, 21, 0)))),
        )
        self.values = []
        for i, (label, choices) in enumerate(groups):
            options = {f"{value}: {name}": value for value, name in choices}
            old = self.original[i]
            if old not in options.values():
                options[f"{old}: Original (preserved)"] = old
            variable = tk.StringVar(value=next(label for label, value in options.items() if value == old))
            ttk.Label(frame, text=label).grid(row=i + 1, column=0, sticky="w", padx=(0, 10), pady=4)
            ttk.Combobox(frame, textvariable=variable, values=tuple(options), state="readonly", width=36).grid(
                row=i + 1, column=1, sticky="ew", pady=4)
            self.values.append((variable, options))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=4)
        ttk.Button(buttons, text="Apply", command=self.apply).pack(side="right")
        self.watch_draft(variable for variable, _options in self.values)

    def apply(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            values = tuple(choice_value(variable.get(), choices) for variable, choices in self.values)
            self.project.set_movement(self.key, self.event_index, values, expected_hash=self.source_hash,
                                      expected_current=self.original)
            if values != self.original:
                self.app.remember(("movement", self.key, (self.event_index, self.source_hash), self.original, values))
                if self.app.current and self.app.current.ref.key == self.key:
                    self.app.refresh_events()
                self.app.status.set(f"Changed movement for event {self.event_index}")
            self.destroy()
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class SpriteDialog(EventPropertyDraft, tk.Toplevel):
    def __init__(self, app, event_index):
        super().__init__(app)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.source_hash = digest(app.current.raw)
        self.event = app.events[event_index]
        self.original = (self.event["chara_img"], self.event["chara_var"])
        self.title(f"Event {self.event['event_id']} sprite")
        self.transient(app)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Choose an extracted character sprite, or enter its image ID and variant. "
                  "Animation and scripts are unchanged.", wraplength=430).pack(anchor="w")
        choices = set()
        for path in self.project.source.iterdir():
            match = re.fullmatch(r"fldchr(\d+)_(\d+)\.(?:png|dat)", path.name, re.IGNORECASE)
            if match:
                model, variant = map(int, match.groups())
                if model < 32768 and variant <= 255:
                    choices.add((model, variant))
        self.choices = {annotation_label(self.project, f"sprite:{model}:{variant}", "Character graphic", f"{model}:{variant}"): (model, variant)
                        for model, variant in sorted(choices)}
        self.choice = tk.StringVar()
        self.combo = ttk.Combobox(frame, textvariable=self.choice, values=tuple(self.choices),
                                  state="readonly", width=28)
        self.combo.pack(anchor="w", fill="x", pady=6)
        self.combo.bind("<<ComboboxSelected>>", self.select_sprite)
        ttk.Button(frame, text="Browse sprites with preview...", command=self.browse_sprite).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(anchor="w")
        self.model, self.variant = tk.StringVar(value=str(self.original[0])), tk.StringVar(value=str(self.original[1]))
        for label, variable, maximum in (("Image ID", self.model, 32767), ("Variant", self.variant, 255)):
            ttk.Label(row, text=label).pack(side="left", padx=(0, 4))
            ttk.Spinbox(row, textvariable=variable, from_=0, to=maximum, width=8).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Preview", command=self.show_preview).pack(side="left")
        preview = ttk.Frame(frame)
        preview.pack(fill="x", pady=8)
        self.image = ttk.Label(preview)
        self.image.pack(side="left")
        self.note = tk.StringVar()
        ttk.Label(preview, textvariable=self.note, wraplength=300).pack(side="left", padx=8)
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(8, 0))
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=4)
        ttk.Button(buttons, text="Apply", command=self.apply).pack(side="right")
        self.show_preview()
        self.watch_draft((self.model, self.variant))

    def browse_sprite(self):
        if self.app.project is not self.project:
            self.app.error(ValueError("Project changed; reopen the sprite dialog"))
            return
        def preview(value):
            model, variant = value
            image, _ = self.app.graphics.event(dict(self.event, chara_img=model, chara_var=variant))
            return ImageTk.PhotoImage(fit_image(image, 128, 128), master=self)
        current = next((label for label, (model, variant) in self.choices.items()
                        if (str(model), str(variant)) == (self.model.get(), self.variant.get())), "")
        label = choose_label(self, "Character graphics", self.choices, current, preview)
        if label is not None:
            self.choice.set(label)
            self.select_sprite()

    def select_sprite(self, _event=None):
        model, variant = self.choices[self.choice.get()]
        self.model.set(str(model))
        self.variant.set(str(variant))
        self.show_preview()

    def sprite(self):
        try:
            model, variant = int(self.model.get()), int(self.variant.get())
        except ValueError as exc:
            raise ValueError("Enter whole numbers for the image ID and variant") from exc
        if not (0 <= model < 32768 and 0 <= variant <= 255):
            raise ValueError("Sprite ID must be 0–32767 and variant 0–255")
        return model, variant

    def show_preview(self):
        try:
            model, variant = self.sprite()
            image, description = self.app.graphics.event(dict(self.event, chara_img=model, chara_var=variant))
            photo = ImageTk.PhotoImage(fit_image(image, 128, 128), master=self)
            self.image.configure(image=photo)
            self.image.image = photo
            self.note.set(description)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.image.configure(image="")
            self.image.image = None
            self.note.set(f"No preview: {exc}")

    def apply(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            model, variant = self.sprite()
            if (model, variant) != self.original:
                if self.app.assets.image(f"fldchr{model}_{variant}") is None:
                    raise ValueError("The chosen sprite image is missing or invalid in the source folder")
                self.project.set_event_sprite(self.key, self.event_index, model, variant,
                                              expected_hash=self.source_hash, expected_current=self.original)
                self.app.remember(("sprite", self.key, (self.event_index, self.source_hash),
                                   self.original, (model, variant)))
                if self.app.current and self.app.current.ref.key == self.key:
                    self.app.refresh_events()
                self.app.status.set(f"Changed sprite for event {self.event_index}")
            self.destroy()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Cannot change sprite", str(exc), parent=self)


class CommandDialog(tk.Toplevel):
    """Browse existing blocks; fixed-size operands only, never insert or reorder."""
    def __init__(self, app, event_index):
        super().__init__(app)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.source_hash = digest(app.current.raw)
        self.packets = list(app.events[event_index]["scripts"])
        self.actor_choices = {
            event_label(app, i): event["event_id"]
            for i, event in enumerate(app.events) if event["type"] == 0 and 0 <= event["event_id"] <= 255
        }
        self.call_event_choices = {
            event_label(app, i): event["event_id"]
            for i, event in enumerate(app.events) if 0 <= event["event_id"] <= 32767
        }
        self.map_choices = {
            map_label(app, ref.key): ref.map_id
            for ref in sorted(app.project.maps.values(), key=lambda ref: (ref.map_id, ref.pack))
            if ref.group == app.current.ref.group and 0 <= ref.map_id <= 32767
        }
        self.title(f"Event {app.events[event_index]['event_id']} commands")
        self.geometry("850x650")
        ttk.Label(self, text="Existing blocks only. Edits can change story behavior; text is referenced by ID.",
                  wraplength=800).pack(anchor="w", padx=8, pady=4)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=8)
        for i, label in enumerate(("All", *CATEGORIES, "Other / unknown")):
            ttk.Button(buttons, text=label, command=lambda label=label: self.filter(label)).grid(
                row=i // 6, column=i % 6, sticky="ew", padx=2, pady=2)
        navigation = ttk.Frame(self)
        navigation.pack(fill="x", padx=8)
        ttk.Button(navigation, text="Search all event commands...", command=self.search_commands).pack(side="left")
        ttk.Button(navigation, text="Branch graph...", command=self.open_flow_view).pack(side="left", padx=6)
        ttk.Button(navigation, text="Copy operands", command=self.copy_operands).pack(side="left", padx=4)
        ttk.Button(navigation, text="Paste operands", command=self.paste_operands).pack(side="left")
        templates = ttk.Frame(self)
        templates.pack(fill="x", padx=8, pady=2)
        ttk.Button(templates, text="Save template...", command=self.save_command_template).pack(side="left")
        ttk.Button(templates, text="Load template...", command=self.load_command_template).pack(side="left", padx=4)
        ttk.Button(templates, text="Delete template...", command=self.delete_command_template).pack(side="left")
        ttk.Button(templates, text="Sequences...", command=self.manage_sequences).pack(side="left", padx=8)
        block_frame = ttk.Frame(self)
        block_frame.pack(fill="x", padx=8, pady=4)
        self.blocks = tk.Listbox(block_frame, height=10, exportselection=False)
        block_scroll = ttk.Scrollbar(block_frame, orient="vertical", command=self.blocks.yview)
        self.blocks.configure(yscrollcommand=block_scroll.set)
        block_scroll.pack(side="right", fill="y")
        self.blocks.pack(side="left", fill="x", expand=True)
        self.blocks.bind("<<ListboxSelect>>", self.show_block)
        detail_frame = ttk.Frame(self)
        detail_frame.pack(fill="both", expand=True, padx=8)
        self.details = tk.Text(detail_frame, height=7, wrap="word")
        detail_scroll = ttk.Scrollbar(detail_frame, orient="vertical", command=self.details.yview)
        self.details.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side="right", fill="y")
        self.details.pack(side="left", fill="both", expand=True)
        self.details.configure(state="disabled")
        branch_frame = ttk.Frame(self)
        branch_frame.pack(fill="x", padx=8, pady=4)
        ttk.Label(branch_frame, text="Local destination").pack(side="left")
        self.branch_choice = ttk.Combobox(branch_frame, state="disabled", width=42)
        self.branch_choice.pack(side="left", padx=4)
        self.branch_choice.bind("<<ComboboxSelected>>", self.update_branch_navigation)
        self.branch_button = ttk.Button(branch_frame, text="Go to block", command=self.go_to_branch,
                                        state="disabled")
        self.branch_button.pack(side="left")
        self.branch_refs = ()
        incoming_frame = ttk.Frame(self)
        incoming_frame.pack(fill="x", padx=8, pady=4)
        ttk.Label(incoming_frame, text="Known incoming branch").pack(side="left")
        self.incoming_choice = ttk.Combobox(incoming_frame, state="disabled", width=42)
        self.incoming_choice.pack(side="left", padx=4)
        self.incoming_button = ttk.Button(incoming_frame, text="Go to source", command=self.go_to_incoming,
                                          state="disabled")
        self.incoming_button.pack(side="left")
        self.incoming_refs = ()
        self.fields_frame = ttk.LabelFrame(self, text="Adjustable operands")
        self.fields_frame.pack(fill="x", padx=8, pady=4)
        self.field_canvas = field_canvas = tk.Canvas(self.fields_frame, height=150, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.fields_frame, orient="vertical", command=field_canvas.yview)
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
        self.initial_values = {}
        self.active_index = None
        self.choice_notes = tk.StringVar()
        ttk.Label(self, textvariable=self.choice_notes, wraplength=800).pack(anchor="w", padx=8)
        self.destination_button = ttk.Button(self, text="Choose transfer destination visually...",
                                             command=self.browse_destination, state="disabled")
        self.destination_button.pack(anchor="e", padx=8)
        self.apply_button = ttk.Button(self, text="Apply command edit", command=self.apply)
        self.apply_button.pack(anchor="e", padx=8, pady=4)
        self.message_button = ttk.Button(self, text="Open referenced story message...", command=self.open_message,
                                         state="disabled")
        self.message_button.pack(anchor="e", padx=8)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.filter("All")
        app.command_windows = [window for window in app.command_windows if window.winfo_exists()]
        app.command_windows.append(self)

    def has_draft(self):
        return any(var.get() != self.initial_values[field]
                   for field, (var, _options) in self.variables.items())

    def confirm_discard_draft(self):
        if not self.has_draft():
            return True
        return messagebox.askyesno("Discard command draft?",
                                   "The current command has unapplied changes. Discard them?",
                                   parent=self)

    def close(self):
        if self.confirm_discard_draft():
            self.destroy()

    def filter(self, selected):
        if not self.confirm_discard_draft():
            return False
        self.active_index = None
        self.variables = {}
        self.initial_values = {}
        self.indices = [i for i, packet in enumerate(self.packets)
                        if selected == "All" or category(packet) == selected]
        self.blocks.delete(0, "end")
        for i in self.indices:
            packet = self.packets[i]
            state = ("editable" if command_fields(packet) else
                     "no operands" if has_no_operands(packet) else "read-only")
            if packet and seraph_stops(packet[0]):
                state += ", stops FFSeraph"
            self.blocks.insert("end", f"Block {i}: {name(packet)} [{state}]")
        self.show_block()
        return True

    def show_block(self, _event=None, *, force=False):
        selection = self.blocks.curselection()
        selected_index = self.indices[selection[0]] if selection else None
        if selected_index != self.active_index and not self.confirm_discard_draft():
            self.blocks.selection_clear(0, "end")
            if self.active_index in self.indices:
                self.blocks.selection_set(self.indices.index(self.active_index))
            return
        if (selected_index == self.active_index and self.variables and not force
                and (_event is not None or any(var.get() != self.initial_values[field]
                                               for field, (var, _options) in self.variables.items()))):
            return
        self.active_index = selected_index
        for widget in self.field_contents.winfo_children():
            widget.destroy()
        self.variables = {}
        self.initial_values = {}
        self.choice_notes.set("")
        self.destination_button.configure(state="disabled")
        self.branch_refs = ()
        self.branch_choice.configure(values=(), state="disabled")
        self.branch_choice.set("")
        self.branch_button.configure(state="disabled")
        self.incoming_refs = ()
        self.incoming_choice.configure(values=(), state="disabled")
        self.incoming_choice.set("")
        self.incoming_button.configure(state="disabled")
        if not self.blocks.curselection():
            self.app.set_text(self.details, "Select a block. Unsupported operations are read-only.")
            self.apply_button.configure(state="disabled")
            self.message_button.configure(state="disabled")
            return
        index = self.indices[self.blocks.curselection()[0]]
        packet = self.packets[index]
        fields = command_fields(packet)
        details = (f"Block {index} | {name(packet)} | {category(packet)}\n"
                   f"Raw ({len(packet)} bytes): {packet.hex(' ') or '(empty)'}\n"
                   f"{description(packet)}\n"
                   + "".join(line + "\n" for line in (layout_summary(packet),
                                                     seraph_describe(packet[0]) if packet else "") if line)
                   + ("Only listed operands can be changed; all other bytes are preserved."
                      if fields else "Nothing to edit: the command has no operands."
                      if has_no_operands(packet) else "Read-only: unsupported layout, opcode, or operands."))
        refs = local_branch_references(packet)
        if refs:
            details += "\nKnown local destinations: " + ", ".join(
                f"{ref.kind} → block {ref.destination_block}" for ref in refs)
            details += ". Other control flow may exist."
            self.branch_refs = refs
            self.branch_choice.configure(values=tuple(
                f"{ref.kind}: block {ref.destination_block}" for ref in refs), state="readonly")
            self.branch_choice.current(0)
            self.update_branch_navigation()
        self.incoming_refs = incoming_local_branches(self.packets, index)
        if self.incoming_refs:
            details += "\nKnown incoming branches: " + ", ".join(
                f"block {ref.source_block} ({ref.reference.kind})" for ref in self.incoming_refs)
            details += ". Fallthrough and other references are not included."
            self.incoming_choice.configure(values=tuple(
                f"block {ref.source_block}: {ref.reference.kind} (operand +{ref.reference.operand_offset})"
                for ref in self.incoming_refs), state="readonly")
            self.incoming_choice.current(0)
            self.incoming_button.configure(state="normal")
        call = event_call(packet)
        if call:
            def describe_operand(operand):
                return f"bank-2 variable {operand.value}" if operand.indirect else str(operand.value)

            details += (f"\nCall operands: event ID {describe_operand(call.event)}; "
                        f"starting block {describe_operand(call.start_block)}. "
                        "Indirect values and event lookup are resolved at runtime.")
        self.app.set_text(self.details, details)
        story_message = ((len(packet) == 8 and packet[0] == 0x00 and packet[6] & 0x10)
                         or (len(packet) == 6 and packet[0] == 0x3b and not packet[3] & 1))
        for row, field in enumerate(fields):
            label = ttk.Label(self.field_contents, text=field.name)
            label.grid(row=row, column=0, sticky="w", padx=4)
            bind_form_scroll(self.field_canvas, label)
            value = field.read(packet)
            var = tk.StringVar(value=str(value))
            if field.choices:
                options = {f"{v}: {label}": v for v, label in field.choices}
                if value not in options.values():
                    options[f"{value}: Original (preserved)"] = value
                var.set(next(label for label, number in options.items() if number == value))
                control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options),
                                       state="readonly", width=32)
            elif (number_options := command_number_choices(self.project, packet, field)):
                options = number_options
                var.set(next((label for label, number in options.items() if number == value), str(value)))
                control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options), width=32)
            elif field.name == "Formation ID":
                try:
                    options = {label: ident for label, (_, ident, _) in
                               formation_catalogue(self.app, self.project.maps[self.key].group).items()
                               if field.minimum <= ident <= field.maximum}
                    var.set(next((label for label, number in options.items() if number == value), str(value)))
                    control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options), width=32)
                    self.choice_notes.set("Formation list uses candidate map bank; runtime bank may differ.")
                except (OSError, ValueError, KeyError, IndexError):
                    options = None
                    control = ttk.Spinbox(self.field_contents, textvariable=var, from_=field.minimum, to=field.maximum, width=12)
            elif field.name == "Message ID (signed)" and story_message:
                try:
                    options = message_choices(self.project, self.project.maps[self.key].group)
                    var.set(next((label for label, number in options.items() if number == value), str(value)))
                    control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options), width=32)
                    self.choice_notes.set("Message choices use the map's story bank as a candidate; runtime bank may differ.")
                except (OSError, ValueError, KeyError, IndexError):
                    options = None
                    control = ttk.Spinbox(self.field_contents, textvariable=var,
                                          from_=field.minimum, to=field.maximum, width=12)
            elif field.reference:
                try:
                    if field.reference == "events":
                        options = self.actor_choices
                    elif field.reference == "block":
                        options = block_choices(self.packets)
                    elif field.reference == "call_events":
                        options = self.call_event_choices
                    elif field.reference == "maps":
                        options = self.map_choices
                    else:
                        options = named_choices(self.app, field.reference, field.minimum, field.maximum)
                    if field.reference == "characters" and field.minimum == -1:
                        special = "Whole party" if "whole party" in field.name else "Empty"
                        options = {f"-1: {special}": -1, **options}
                    var.set(next((label for label, number in options.items() if number == value), str(value)))
                    control = ttk.Combobox(self.field_contents, textvariable=var, values=tuple(options), width=32)
                except (OSError, ValueError, KeyError, IndexError) as exc:
                    options = None
                    self.choice_notes.set(f"Names unavailable for {field.reference}: {exc}. Enter an ID.")
                    control = ttk.Spinbox(self.field_contents, textvariable=var,
                                          from_=field.minimum, to=field.maximum, width=12)
            else:
                options = None
                control = ttk.Spinbox(self.field_contents, textvariable=var,
                                      from_=field.minimum, to=field.maximum, width=12)
            control.grid(row=row, column=1, sticky="w")
            bind_form_scroll(self.field_canvas, control, focus=True)
            if field.bit_labels:
                button = ttk.Button(self.field_contents, text="Choose...",
                                    command=lambda variable=var, f=field:
                                    open_mask(self, variable, f.bit_labels, f.size * 8, f.signed))
                button.grid(row=row, column=2, padx=4)
                bind_form_scroll(self.field_canvas, button, focus=True)
            if options and not field.bit_labels and not field.choices:
                if field.name == "Formation ID":
                    command = lambda v=var, o=options: self.browse_formation_operand(v, o)
                else:
                    command = lambda v=var, o=options, title=field.name: choose_into(self, title, v, o)
                button = ttk.Button(self.field_contents, text="Browse...", command=command)
                button.grid(row=row, column=2, padx=4)
                bind_form_scroll(self.field_canvas, button, focus=True)
            self.variables[field.name] = (var, options)
            self.initial_values[field.name] = var.get()
        self.apply_button.configure(state="normal" if fields else "disabled")
        self.destination_button.configure(state="normal" if direct_transfer(packet) else "disabled")
        story_message = ((len(packet) == 8 and packet[0] == 0x00 and packet[6] & 0x10)
                         or (len(packet) == 6 and packet[0] == 0x3b and not packet[3] & 1))
        self.message_button.configure(state="normal" if story_message else "disabled")

    def clipboard_packet(self):
        if self.active_index is None:
            raise ValueError("Select an existing command first")
        if self.app.project is not self.project:
            raise ValueError("Project changed; reopen the command editor")
        m = self.project.map(self.key)
        if digest(m.raw) != self.source_hash:
            raise ValueError("Source map changed; reopen the command editor")
        ir = self.project.inspect_event_map(self.key)
        packets = tuple(packet.data for packet in ir.events[self.event_index].packets)
        if packets != tuple(self.packets):
            raise ValueError("Event commands changed; reopen the command editor")
        return packets[self.active_index]

    def copy_operands(self):
        try:
            packet = self.clipboard_packet()
            if self.has_draft():
                raise ValueError("Apply or discard the current draft before copying")
            if not command_fields(packet):
                raise ValueError("This command has no supported editable operands")
            self.app.command_clipboard = (self.project, self.key, self.event_index,
                                          self.source_hash, packet)
            self.choice_notes.set(f"Copied applied operands: {name(packet)}")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def paste_operands(self):
        try:
            packet = self.clipboard_packet()
            entry = self.app.command_clipboard
            if entry is None:
                raise ValueError("Copy command operands first")
            project, key, event_index, source_hash, source = entry
            if (project is not self.project or key != self.key
                    or source_hash != self.source_hash):
                raise ValueError("Clipboard operands are scoped to the original project and map")
            # Block numbers and call context are not relocated across events.
            if event_index != self.event_index and (
                    local_branch_references(source) or event_call(source)
                    or local_branch_references(packet) or event_call(packet)):
                raise ValueError("Control-flow operands may only be pasted within the original event")
            values = clipboard_operands(source, packet)
            if set(values) != set(self.variables):
                raise ValueError("Command form does not match the clipboard")
            if not self.confirm_discard_draft():
                return
            for field, value in values.items():
                variable, options = self.variables[field]
                variable.set(next((label for label, number in (options or {}).items()
                                   if number == value), str(value)))
            self.choice_notes.set("Pasted draft only. IDs are not remapped; review, then Apply.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def command_template_file(self):
        if self.app.project is not self.project:
            raise ValueError("Project changed; reopen the command editor")
        return template_path(self.app.workspace_path, self.project.source)

    def template_context(self, packet):
        if packet and packet[0] in ACTOR_SIZES:
            context, actors = actor_context(self.project, self.key)
            if context[1] != self.source_hash:
                raise ValueError("Source map changed; reopen the command editor")
            return {"context": context, "actors": actors}
        return {}

    def save_command_template(self):
        try:
            packet = self.clipboard_packet()
            if self.has_draft():
                raise ValueError("Apply or discard the current draft before saving a template")
            # Validate before showing modal prompts.
            context = self.template_context(packet)
            CommandTemplate.capture("Preview", "General", packet, **context)
            path = self.command_template_file()
            entries = load_templates(path)
            title = simpledialog.askstring("Save command template", "Template name:", parent=self)
            if title is None:
                return
            group = simpledialog.askstring("Save command template", "Category:",
                                           initialvalue="General", parent=self)
            if group is None:
                return
            packet = self.clipboard_packet()
            entry = CommandTemplate.capture(title.strip(), group.strip(), packet, **self.template_context(packet))
            save_templates(path, (*entries, entry), expected=entries)
            self.choice_notes.set(f"Saved template: {entry.category} / {entry.name}")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def choose_command_template(self, entries, title):
        choices = {f"{entry.category} / {entry.name} [0x{entry.opcode:02X}, {entry.context[0] if entry.context else 'generic'}] #{i+1}": entry
                   for i, entry in enumerate(entries)}
        if not choices:
            self.choice_notes.set("No matching command templates.")
            return None
        return choices.get(choose_label(self, title, choices))

    def load_command_template(self):
        try:
            packet = self.clipboard_packet()
            if not packet or ALL_SIZES.get(packet[0]) != len(packet):
                raise ValueError("Select a supported timing/effect or direct actor command")
            context = self.template_context(packet)
            entries = load_templates(self.command_template_file())
            compatible = []
            for entry in entries:
                try:
                    entry.draft(packet, **context)
                except ValueError:
                    continue
                compatible.append(entry)
            entry = self.choose_command_template(compatible, "Load compatible command template")
            if entry is None:
                return
            packet = self.clipboard_packet()
            values = entry.draft(packet, **self.template_context(packet))
            if set(values) != set(self.variables):
                raise ValueError("Command form does not match the template")
            if not self.confirm_discard_draft():
                return
            for field, value in values.items():
                variable, options = self.variables[field]
                variable.set(next((label for label, number in (options or {}).items()
                                   if number == value), str(value)))
            self.choice_notes.set("Map-bound actor template loaded as draft; verify actor ID and runtime context before Apply."
                                  if entry.context else "Template loaded as draft. Adjust values, review, then Apply.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def delete_command_template(self):
        try:
            path = self.command_template_file()
            entries = load_templates(path)
            entry = self.choose_command_template(entries, "Delete saved command template")
            if entry is not None and messagebox.askyesno(
                    "Delete command template", f"Delete {entry.category} / {entry.name}?",
                    parent=self):
                save_templates(path, tuple(e for e in entries if e != entry), expected=entries)
                self.choice_notes.set("Template deleted. Current draft is unchanged.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def sequence_file(self):
        if self.app.project is not self.project:
            raise ValueError("Project changed; reopen the command editor")
        return sequence_path(self.app.workspace_path, self.project.source)

    def sequence_context(self):
        context, actors = actor_context(self.project, self.key)
        if context[1] != self.source_hash:
            raise ValueError("Source map changed; reopen the command editor")
        return context, actors

    def choose_sequence(self, entries, title):
        choices = {f"{entry.category} / {entry.name} [{len(entry.steps)} blocks] #{i+1}": entry
                   for i, entry in enumerate(entries)}
        if not choices:
            self.choice_notes.set("No compatible command sequences.")
            return None
        return choices.get(choose_label(self, title, choices))

    def manage_sequences(self):
        actions = {"Save sequence from selected block": self.save_command_sequence,
                   "Apply sequence at selected block": self.apply_command_sequence,
                   "Quick behavior at selected block": self.apply_builtin_behavior,
                   "Delete saved sequence": self.delete_command_sequence}
        selected = choose_label(self, "Command sequences", actions)
        if selected in actions:
            actions[selected]()

    def save_command_sequence(self):
        try:
            self.clipboard_packet()
            if self.has_draft():
                raise ValueError("Apply or discard the current draft before saving a sequence")
            start = self.active_index
            limit = min(MAX_STEPS, len(self.packets) - start)
            if limit < 2:
                raise ValueError("Select a block with at least two consecutive commands remaining")
            count = simpledialog.askinteger("Save command sequence",
                    "Number of consecutive blocks (including the selected block):",
                    minvalue=2, maxvalue=limit, initialvalue=2, parent=self)
            if count is None:
                return
            context, actors = self.sequence_context()
            CommandSequence.capture("Preview", "General", self.packets[start:start+count],
                                    context=context, actors=actors)
            path = self.sequence_file()
            entries = load_sequences(path)
            title = simpledialog.askstring("Save command sequence", "Sequence name:", parent=self)
            if title is None:
                return
            group = simpledialog.askstring("Save command sequence", "Category:",
                                           initialvalue="General", parent=self)
            if group is None:
                return
            self.clipboard_packet()
            if self.active_index != start or self.has_draft():
                raise ValueError("Selection or draft changed; reopen the sequence dialog")
            context, actors = self.sequence_context()
            entry = CommandSequence.capture(title.strip(), group.strip(), self.packets[start:start+count],
                                           context=context, actors=actors)
            save_sequences(path, (*entries, entry), expected=entries)
            self.choice_notes.set(f"Saved sequence: {entry.category} / {entry.name}")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def apply_builtin_behavior(self):
        self.apply_command_sequence(builtin=True)

    def apply_command_sequence(self, *, builtin=False):
        try:
            self.clipboard_packet()
            # Do not silently discard a single-command draft or mutate another dialog's draft.
            if self.has_draft():
                raise ValueError("Apply or discard the current command draft first")
            start = self.active_index
            context, actors = self.sequence_context()
            if builtin:
                choices = {f"{preset.name} — {preset.description}": entry for preset, entry in
                           compatible_behaviors(self.packets[start:], context=context, actors=actors)}
                if not choices:
                    self.choice_notes.set("No quick behavior matches the consecutive existing blocks.")
                    return
                entry = choices.get(choose_label(self, "Quick behavior — existing compatible blocks only", choices))
            else:
                compatible = []
                for entry in load_sequences(self.sequence_file()):
                    try:
                        entry.replacements(self.packets[start:start+len(entry.steps)],
                                           context=context, actors=actors)
                    except ValueError:
                        continue
                    compatible.append(entry)
                entry = self.choose_sequence(compatible, "Apply compatible command sequence")
            if entry is None:
                return
            self.clipboard_packet()
            if self.active_index != start or self.has_draft():
                raise ValueError("Selection or draft changed; reopen the sequence dialog")
            context, actors = self.sequence_context()
            before = tuple(self.packets[start:start+len(entry.steps)])
            overrides = self.edit_sequence_parameters(entry, before, context, actors)
            if overrides is None:
                return
            self.clipboard_packet()
            if self.active_index != start or self.has_draft():
                raise ValueError("Selection or draft changed; reopen the sequence dialog")
            after = entry.replacements(before, context=context, actors=actors, overrides=overrides)
            changes = [(start+i, new, old) for i, (old, new) in enumerate(zip(before, after, strict=True))]
            changed = [(index, old, new) for index, new, old in changes if old != new]
            if not changed:
                self.choice_notes.set("Sequence makes no changes.")
                return
            lines = []
            for index, old, new in changed:
                fields = command_fields(old)
                differences = [f"{field.name}: {field.read(old)} → {field.read(new)}"
                               for field in fields if field.read(old) != field.read(new)]
                lines.append(f"Block {index}: {name(old)} — " + "; ".join(differences))
                lines.extend("WARNING: " + finding.message for finding in introduced_command_findings(old, new))
            # The summary is bounded by the sequence limit; a scrollable text dialog
            # is preferable to a messagebox with an unbounded line count.
            if not self.confirm_sequence_changes(entry, lines):
                return
            self.clipboard_packet()
            if self.active_index != start or self.has_draft():
                raise ValueError("Selection or draft changed; reopen the sequence dialog")
            checked_context, checked_actors = self.sequence_context()
            if checked_context != context or entry.replacements(before, context=checked_context,
                                                                 actors=checked_actors, overrides=overrides) != after:
                raise ValueError("Sequence context changed; review again")
            applied = self.project.set_commands(self.key, self.event_index, changes,
                       expected_hash=context[1], expected_index_hash=context[2])
            if not applied:
                return
            self.app.remember(("command sequence", self.key,
                               (self.event_index, context[1], context[2]), applied, None))
            self.packets[start:start+len(after)] = after
            if self.app.current and self.app.current.ref.key == self.key:
                self.app.refresh_events()
            self.show_block(force=True)
            self.choice_notes.set(f"Applied {len(applied)} command changes in one undo step.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def edit_sequence_parameters(self, entry, packets, context, actors):
        """Edit an application-local draft; never mutate the library entry."""
        dialog = tk.Toplevel(self)
        dialog.title("Sequence parameters")
        dialog.transient(self)
        dialog.geometry("760x540")
        ttk.Label(dialog, text=f"{entry.category} / {entry.name} — adjust this application only.",
                  wraplength=700).pack(anchor="w", padx=8, pady=6)
        result = [None]
        controls = {}
        # Group substitution uses the originally captured ID, so repeated
        # operations on one actor can be retargeted together.
        captured = sorted({dict(step.operands)["Actor event ID"] for step in entry.steps
                           if step.opcode in ACTOR_SIZES})
        if captured:
            group = ttk.LabelFrame(dialog, text="Replace all captured occurrences of an actor")
            group.pack(fill="x", padx=8, pady=4)
            old_actor = tk.StringVar(value=str(captured[0]))
            new_actor = tk.StringVar(value=str(captured[0]))
            ttk.Combobox(group, state="readonly", textvariable=old_actor,
                         values=tuple(map(str,captured)), width=8).pack(side="left", padx=4)
            ttk.Label(group, text="→").pack(side="left")
            ttk.Combobox(group, state="readonly", textvariable=new_actor,
                         values=tuple(map(str,sorted(actors))), width=8).pack(side="left", padx=4)
            def substitute():
                try:
                    for i, values in entry.actor_substitution(int(old_actor.get()), int(new_actor.get()),
                                                             actors=actors).items():
                        for field, value in values.items():
                            var, options = controls[i,field]
                            var.set(next((key for key, number in options.items() if number == value), str(value)))
                except (ValueError, KeyError) as exc:
                    messagebox.showerror("Invalid actor substitution", str(exc), parent=dialog)
            ttk.Button(group, text="Substitute", command=substitute).pack(side="left", padx=4)
        frame = ttk.Frame(dialog)
        frame.pack(fill="both", expand=True, padx=8)
        canvas = tk.Canvas(frame, highlightthickness=0)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        contents = ttk.Frame(canvas)
        window = canvas.create_window((0,0), window=contents, anchor="nw")
        contents.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window,width=event.width))
        defaults = {}
        for i, (step, packet) in enumerate(zip(entry.steps, packets, strict=True)):
            fields = command_fields(packet)
            values = step.draft(packet, context=context, actors=actors)
            section = ttk.LabelFrame(contents, text=f"Step {i+1}: {name(packet)}")
            section.pack(fill="x", padx=4, pady=4)
            section.columnconfigure(1, weight=1)
            for row, field in enumerate(fields):
                ttk.Label(section, text=field.name).grid(row=row, column=0, sticky="w", padx=4, pady=2)
                options = {}
                if field.reference == "events":
                    options = {str(ident): ident for ident in sorted(actors)}
                elif field.choices:
                    options = {f"{value}: {caption}": value for value,caption in field.choices}
                initial = next((key for key, number in options.items() if number == values[field.name]),
                               str(values[field.name]))
                var = tk.StringVar(value=initial)
                if options:
                    widget = ttk.Combobox(section, textvariable=var, values=tuple(options), state="readonly")
                else:
                    widget = ttk.Spinbox(section, textvariable=var, from_=field.minimum, to=field.maximum)
                widget.grid(row=row, column=1, sticky="ew", padx=4, pady=2)
                controls[i,field.name] = (var,options)
                defaults[i,field.name] = initial

        def reset():
            for key, (var, _options) in controls.items():
                var.set(defaults[key])

        def accept():
            try:
                overrides = {}
                for (i, field), (var, options) in controls.items():
                    value = choice_value(var.get(), options or None)
                    if value != dict(entry.steps[i].operands)[field]:
                        overrides.setdefault(i,{})[field] = value
                entry.replacements(packets, context=context, actors=actors, overrides=overrides)
            except (ValueError, KeyError, OverflowError) as exc:
                messagebox.showerror("Invalid sequence parameters", str(exc), parent=dialog)
                return
            result[0] = overrides
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.pack(fill="x", padx=8, pady=6)
        ttk.Button(buttons, text="Reset to saved values", command=reset).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(buttons, text="Review changes", command=accept).pack(side="right", padx=4)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.grab_set()
        self.wait_window(dialog)
        return result[0]

    def confirm_sequence_changes(self, entry, lines):
        dialog = tk.Toplevel(self)
        dialog.title("Review command sequence")
        dialog.transient(self)
        dialog.geometry("720x420")
        ttk.Label(dialog, text=f"{entry.category} / {entry.name} — review all changed operands.",
                  wraplength=680).pack(anchor="w", padx=8, pady=6)
        frame = ttk.Frame(dialog)
        frame.pack(fill="both", expand=True, padx=8)
        detail = tk.Text(frame, wrap="word")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=detail.yview)
        detail.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        detail.pack(side="left", fill="both", expand=True)
        detail.insert("1.0", "\n\n".join(lines))
        detail.configure(state="disabled")
        ttk.Label(dialog, text="Existing blocks only. No insertion or control-flow relocation.",
                  wraplength=680).pack(anchor="w", padx=8, pady=4)
        result = [False]
        def accept():
            result[0] = True
            dialog.destroy()
        buttons = ttk.Frame(dialog)
        buttons.pack(fill="x", padx=8, pady=6)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(buttons, text="Apply sequence", command=accept).pack(side="right", padx=4)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.grab_set()
        self.wait_window(dialog)
        return result[0]

    def delete_command_sequence(self):
        try:
            path = self.sequence_file()
            entries = load_sequences(path)
            entry = self.choose_sequence(entries, "Delete saved sequence")
            if entry is not None and messagebox.askyesno(
                    "Delete command sequence", f"Delete {entry.category} / {entry.name}?", parent=self):
                save_sequences(path, tuple(e for e in entries if e != entry), expected=entries)
                self.choice_notes.set("Sequence deleted. Native data is unchanged.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def open_flow_view(self):
        if self.app.project is not self.project:
            self.app.error(ValueError("Project changed; reopen the command editor"))
            return
        packets, preview = list(self.packets), None
        if self.active_index is not None and self.has_draft():
            # Graph preview of the unapplied draft: only branch operands can differ.
            try:
                values = {field: choice_value(var.get(), options)
                          for field, (var, options) in self.variables.items()}
                draft = update_fields(self.packets[self.active_index], values)
            except (ValueError, KeyError, OverflowError) as exc:
                self.app.error(exc)
                return
            if draft != packets[self.active_index]:
                preview = (self.active_index, packets[self.active_index])
                packets[self.active_index] = draft
        selected = choose_flow_block(self, packets, self.active_index, preview=preview)
        if selected is not None and preview is None:
            self.go_to_block(selected)
        elif selected is not None:
            self.choice_notes.set(f"Preview only: block {selected}. Apply or discard the draft to navigate.")

    def search_commands(self):
        if self.app.project is not self.project:
            self.app.error(ValueError("Project changed; reopen the command editor"))
            return
        cache = {}
        def resolve(packet, field, value):
            try:
                options = command_number_choices(self.project, packet, field)
                if not options and field.reference:
                    ref = field.reference
                    if ref == "events":
                        options = self.actor_choices
                    elif ref == "call_events":
                        options = self.call_event_choices
                    elif ref == "maps":
                        options = self.map_choices
                    else:
                        key = (ref, field.minimum, field.maximum)
                        if key not in cache:
                            cache[key] = named_choices(self.app, *key)
                        options = cache[key]
                return " / ".join(label for label, number in (options or {}).items() if number == value)
            except (OSError, ValueError, KeyError, IndexError):
                return ""
        choices = command_catalogue(self.packets, resolve)
        current = next((label for label, index in choices.items() if index == self.active_index), "")
        selected = choose_label(self, "Search existing event commands", choices, current)
        if selected is not None:
            self.go_to_block(choices[selected])

    def browse_destination(self):
        if self.active_index is None or not direct_transfer(self.packets[self.active_index]):
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the command editor")
            fields = ("Map ID", "X coordinate", "Y coordinate")
            current = [choice_value(self.variables[f][0].get(), self.variables[f][1]) for f in fields]
            result = choose_destination(self, self.app, self.project.maps[self.key].group, *current)
            if result is None:
                return
            # Draft only; normal Apply retains all existing validation and history.
            for field, value in zip(fields, result):
                variable, options = self.variables[field]
                variable.set(next((label for label, ident in (options or {}).items() if ident == value), str(value)))
            self.choice_notes.set("Destination selected in candidate map bank. Apply to commit; layer and facing unchanged.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def browse_formation_operand(self, variable, options):
        if self.app.project is not self.project:
            self.app.error(ValueError("Project changed; reopen the command editor"))
            return
        try:
            bank = self.project.maps[self.key].group
            catalogue = {label: record for label, record in formation_catalogue(self.app, bank).items()
                         if label in options and record[1] == options[label]}
            current = next((label for label, ident in options.items()
                            if label == variable.get() or str(ident) == variable.get()), "")
            choice = browse_formations(self, self.app, catalogue, current, select=True)
            if choice is not None:
                variable.set(choice)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def update_branch_navigation(self, _event=None):
        selected = self.branch_choice.current()
        valid = (0 <= selected < len(self.branch_refs)
                 and 0 <= self.branch_refs[selected].destination_block < len(self.packets))
        self.branch_button.configure(state="normal" if valid else "disabled")

    def go_to_branch(self):
        selected = self.branch_choice.current()
        if not 0 <= selected < len(self.branch_refs):
            return
        destination = self.branch_refs[selected].destination_block
        if not 0 <= destination < len(self.packets):
            return
        self.go_to_block(destination)

    def go_to_incoming(self):
        selected = self.incoming_choice.current()
        if 0 <= selected < len(self.incoming_refs):
            self.go_to_block(self.incoming_refs[selected].source_block)

    def go_to_block(self, destination):
        if self.blocks.curselection() and self.indices[self.blocks.curselection()[0]] == destination:
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            m = self.project.map(self.key)
            if digest(m.raw) != self.source_hash:
                raise ValueError("Source map changed since this dialog was opened")
            ir = self.project.inspect_event_map(self.key)
            packets = tuple(packet.data for packet in ir.events[self.event_index].packets)
            if packets != tuple(self.packets):
                raise ValueError("Event commands changed since this dialog was opened")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)
            return
        if not self.filter("All"):
            return
        self.blocks.selection_set(destination)
        self.blocks.see(destination)
        self.show_block()

    def open_message(self):
        try:
            variable, choices = self.variables["Message ID (signed)"]
            ident = choice_value(variable.get(), choices)
            if ident < 0:
                raise ValueError("This negative message ID cannot be opened as a story record")
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            MessageDialog(self.app, self.project.maps[self.key].group, ident)
        except (ValueError, KeyError) as exc:
            self.app.error(exc)

    def apply(self):
        if not self.blocks.curselection():
            return
        index = self.indices[self.blocks.curselection()[0]]
        old = self.packets[index]
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            values = {field: choice_value(var.get(), options)
                      for field, (var, options) in self.variables.items()}
            new = update_fields(old, values)
            if new == old:
                return
            warnings = (introduced_command_findings(old, new)
                        + introduced_branch_findings(self.packets, index, old, new))
            if new and new[0] in UNCHECKED_ACTOR_OPS:
                warnings += actor_findings(old, new, actor_context(self.project, self.key)[1])
            m = self.project.map(self.key)
            if new and new[0] == 0x2f and m.ref.map_id != COMMON_EVENT_MAP:
                warnings += rectangle_findings(old, new, m.info["w"], m.info["h"])
            if warnings and not messagebox.askyesno(
                    "Potential event problem",
                    "\n\n".join(f.message for f in warnings) + "\n\nApply this change anyway?",
                    parent=self):
                return
            self.app.project.set_command(self.key, self.event_index, index, new,
                                         expected_hash=self.source_hash, expected_current=old)
            self.app.remember(("command", self.key, (self.event_index, index, self.source_hash), old, new))
            self.packets[index] = new
            if self.app.current and self.app.current.ref.key == self.key:
                self.app.refresh_events()
            self.show_block(force=True)
            self.app.status.set(f"Edited event {self.event_index}, block {index} on {self.key}")
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class App(tk.Tk):
    def __init__(self, workspace_path=None):
        super().__init__()
        guard_theme_changed(self)
        self.workspace_path = Path(workspace_path) if workspace_path is not None else default_path()
        workspace, self.workspace_warning = load_workspace(self.workspace_path)
        self.title(f"FFArchitect {__version__} - prototype")
        width, height = window_size(workspace, self.winfo_screenwidth(), self.winfo_screenheight())
        self.geometry(f"{width}x{height}")
        self.project = None
        self.path = None
        self.current = None
        self.dirty = False
        self.built = None
        self.playtest_process = None
        self.playtest_cell = None
        self.playtest_executables = {}
        self.playtest_reports = None
        self.playtest_formation_assets = None
        self.photos = []
        self.status = tk.StringVar(value="Open an extracted Android folder or an FFArchitect project.")
        self.compatibility_status = tk.StringVar(value="No Android source selected")
        self.layer = tk.StringVar()
        self.slot = tk.StringVar(value="0")
        self.selected_tile = 1
        self.tile_number = tk.StringVar(value="1")
        self.tile_tool = tk.StringVar(value="Pencil")
        self.show_grid = tk.BooleanVar(value=workspace.show_grid)
        self.animate_tiles = tk.BooleanVar(value=False)
        self.overlay_mode = tk.StringVar(value="None")
        self.overlay_note = tk.StringVar()
        self.terrain_overlay = TerrainOverlay(self)
        self.animation_note = tk.StringVar(value="Select a map to inspect animated tiles")
        self.tile_animation = TileAnimationPreview(self)
        self.rectangle_start = None
        self.tile_selection = None
        self.tile_brush = None
        self.layer_brush_source = None
        self.saved_structure = None
        self.brush_metadata = None
        self.saved_brush = None
        self.palette_drag = None
        self.palette_brush_mode = tk.BooleanVar(value=False)
        self.brush_mirror_x = tk.BooleanVar(value=False)
        self.brush_mirror_y = tk.BooleanVar(value=False)
        self.brush_skip_empty = tk.BooleanVar(value=False)
        self.brush_note = tk.StringVar(value="No tile clipboard")
        self.undo_stack = []
        self.redo_stack = []
        self.saved_edits = {}
        self.saved_database_edits = {}
        self.saved_message_edits = {}
        self.saved_annotations = {}
        self.favorites_only = tk.BooleanVar(value=False)
        self.map_back = []
        self.map_forward = []
        self.hidden_layers = set()
        self.solo_layer = tk.BooleanVar(value=False)
        self.show_overview = tk.BooleanVar(value=workspace.show_overview)
        self.grouped_maps = tk.BooleanVar(value=workspace.grouped_maps)
        self.show_toolbar = tk.BooleanVar(value=workspace.show_toolbar)
        self.advanced = tk.BooleanVar(value=workspace.advanced)
        self.show_output = tk.BooleanVar(value=workspace.show_output)
        self.theme_choice = tk.StringVar(value=workspace.theme)
        self.layout_choice = tk.StringVar(value=workspace.layout)
        self.tool_windows = {}      # single-instance, non-modal tool windows (M1)
        self.shortcut_overrides = dict(workspace.shortcuts)
        self.event_x = tk.StringVar()
        self.event_y = tk.StringVar()
        self.trigger_choice = tk.StringVar()
        self.trigger_values = {}
        # Whole-number zoom of the map's native tile size (1x, 2x, 3x).
        self.zoom_factor = workspace.zoom
        self.tile_px = 16 * workspace.zoom          # replaced by native size x factor on render
        self.zoom = tk.StringVar(value=f"{workspace.zoom}\u00d7")
        self.cursor = tk.StringVar(value="")
        self.cell_info = tk.StringVar(value="")       # map, cell, tile word, event under the pointer
        self.target_info = tk.StringVar(value="")     # active target and evidence label
        self.events = []
        self.shown_event_index = None
        self.map_names = {}
        self.knowledge = None
        self.character_names = []
        self.database_window = None
        self.database_edit_windows = []
        self.message_windows = []
        self.command_windows = []
        self.command_clipboard = None
        self.property_windows = []
        self.verification_window = None
        self.dialogue_window = None
        self.show_event_sprites = tk.BooleanVar(value=workspace.show_event_sprites)
        self.event_photos = []
        self.event_sprite_note = tk.StringVar(value="")
        self._ui()
        if self.workspace_path.is_file() and self.workspace_warning is None:
            apply_theme(self, workspace.theme)
        self.toggle_map_view()
        self.toggle_overview()
        self.toggle_toolbar()
        if self.workspace_warning:
            self.status.set("Workspace settings could not be loaded; defaults are active. "
                            "Use View → Save workspace settings to replace the invalid file.")
        for variable in (self.tile_tool, self.layer, self.slot):
            variable.trace_add("write", lambda *_: self.cancel_rectangle())
        self.layer.trace_add("write", lambda *_: self.clear_tile_selection())
        self.layer.trace_add("write", lambda *_: self.terrain_overlay.schedule())
        self.slot.trace_add("write", lambda *_: self.cancel_palette_drag())
        self.tile_tool.trace_add("write", lambda *_: self.canvas.delete("stamp-footprint"))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.welcome_frame = None
        self.show_welcome()

    def _ui(self):
        self.menu_shortcuts = []    # (menu, label, action): accelerators follow the keymap
        self.bind("<Escape>", self.escape_rectangle)
        self.bound_shortcuts = []
        self.bind_shortcuts()
        bar = ttk.Frame(self, padding=4)
        self.toolbar = bar
        bar.pack(fill="x")
        self.layer_mode = tk.StringVar(value="lower")
        self.toolbar_icons = []
        if self.layout_choice.get() == "rpgmaker":
            self.build_icon_toolbar(bar)
        else:
            for label, fn in (("Open folder", self.open_folder), ("Open project", self.open_project),
                              ("Save project", self.save_project), ("Undo", self.undo), ("Redo", self.redo),
                              ("Database...", self.open_database),
                              ("Messages...", self.open_messages),
                              ("Build folder", self.build),
                              ("Preview in FFSeraph", self.preview)):
                ttk.Button(bar, text=label, command=fn).pack(side="left", padx=2)
        footer = ttk.Frame(self, padding=4)
        footer.pack(side="bottom", fill="x")
        ttk.Label(footer, textvariable=self.status).pack(side="left")
        ttk.Label(footer, textvariable=self.compatibility_status).pack(side="left", padx=12)
        ttk.Label(footer, textvariable=self.target_info).pack(side="right", padx=(12, 0))
        ttk.Label(footer, textvariable=self.cell_info).pack(side="right")
        panes = ttk.Panedwindow(self, orient="horizontal")
        self.workspace_panes = panes
        panes.pack(fill="both", expand=True)
        self.layout = self.layout_choice.get()
        self.palette_dock = None
        if self.layout == "rpgmaker":
            # RPG Maker-style left dock: tile palette above the map browser.
            left_dock = ttk.Panedwindow(panes, orient="vertical", width=540)
            self.palette_dock = ttk.LabelFrame(left_dock, text="Tile palette", padding=2)
            left = ttk.Frame(left_dock)
            left_dock.add(self.palette_dock, weight=1)
            left_dock.add(left, weight=1)
        else:
            left_dock = left = ttk.Frame(panes, width=220)
        center = ttk.Frame(panes)
        right = ttk.Frame(panes, width=380)
        panes.add(left_dock, weight=1)
        panes.add(center, weight=5)
        panes.add(right, weight=2)
        if self.layout == "rpgmaker":
            # Apply the dock widths once the panes have a real size.
            self._sashes_applied = False
            panes.bind("<Configure>", self._first_pane_size, add="+")
        ttk.Label(left, text="Maps - search name or bank:pack:map").pack(anchor="w")
        self.filter = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.filter)
        entry.pack(fill="x")
        self.filter.trace_add("write", lambda *_: self.fill_maps())
        map_tools = ttk.Frame(left)
        map_tools.pack(fill="x")
        ttk.Button(map_tools, text="Name / notes...", command=self.annotate_map).pack(side="left", padx=2)
        ttk.Button(map_tools, text="★", width=3, command=self.toggle_map_favorite).pack(side="left")
        ttk.Checkbutton(left, text="Favorites only", variable=self.favorites_only,
                        command=self.fill_maps).pack(anchor="w")
        map_nav = ttk.Frame(left)
        map_nav.pack(fill="x")
        self.back_button = ttk.Button(map_nav, text="← Back", command=lambda: self.navigate_history(True))
        self.back_button.pack(side="left", padx=2)
        self.forward_button = ttk.Button(map_nav, text="Forward →", command=lambda: self.navigate_history(False))
        self.forward_button.pack(side="left", padx=2)
        self.update_map_history()
        ttk.Checkbutton(left, text="Group by chapter", variable=self.grouped_maps,
                        command=self.toggle_map_view).pack(anchor="w")
        self.map_view_container = ttk.Frame(left)
        self.map_view_container.pack(fill="both", expand=True)
        map_frame = ttk.Frame(self.map_view_container)
        self.map_list_frame = map_frame
        map_frame.pack(fill="both", expand=True)
        self.maps = tk.Listbox(map_frame, exportselection=False)
        map_scroll = ttk.Scrollbar(map_frame, orient="vertical", command=self.maps.yview)
        self.maps.configure(yscrollcommand=map_scroll.set)
        map_scroll.pack(side="right", fill="y")
        self.maps.pack(side="left", fill="both", expand=True)
        self.maps.bind("<<ListboxSelect>>", self.select_map)
        self.map_tree = MapTree(self.map_view_container, self)
        self.tree_hint = ttk.Label(self.map_view_container, text="Double-click or Enter to open", wraplength=200)
        self.overview = MapOverview(left, self)
        self.overview.pack(side="bottom", fill="x", pady=4)
        # Map above, Output panel below (M1 shell).
        self.center_split = ttk.Panedwindow(center, orient="vertical")
        self.center_split.pack(fill="both", expand=True)
        map_area = ttk.Frame(self.center_split)
        self.center_split.add(map_area, weight=5)
        self.output = OutputPanel(self.center_split)
        if self.show_output.get():
            self.center_split.add(self.output, weight=1)
        self.status.trace_add("write", lambda *_: self.output.add("info", self.status.get()))
        controls = ttk.Frame(map_area)
        controls.pack(fill="x")
        ttk.Label(controls, text="Layer").pack(side="left")
        self.layers = ttk.Combobox(controls, textvariable=self.layer, width=5, state="readonly")
        self.layers.pack(side="left", padx=4)
        self.layers.bind("<<ComboboxSelected>>", self.layer_selected)
        ttk.Button(controls, text="Layers...", command=self.open_layer_visibility).pack(side="left", padx=2)
        ttk.Checkbutton(controls, text="Solo", variable=self.solo_layer,
                        command=self.refresh_layer_view).pack(side="left")
        ttk.Label(controls, text="Sheet slot").pack(side="left")
        self.slots = ttk.Combobox(controls, textvariable=self.slot, values=("0", "1"), width=4, state="readonly")
        self.slots.pack(side="left", padx=4)
        self.slots.bind("<<ComboboxSelected>>", lambda _: self.show_palette())
        ttk.Label(controls, text="Zoom").pack(side="left", padx=(8, 0))
        zoom = ttk.Combobox(controls, textvariable=self.zoom, values=tuple(f"{f}\u00d7" for f in ZOOM_FACTORS),
                            width=5, state="readonly")
        zoom.pack(side="left", padx=4)
        zoom.bind("<<ComboboxSelected>>", self.change_zoom)
        frame = ttk.Frame(map_area)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="#252525")
        ys = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)
        self.surface = ChunkedSurface(self.canvas)
        def scroll_changed(scrollbar, first, last):
            scrollbar.set(first, last)
            self.overview.viewport()
            self.surface.schedule()
        self.canvas.configure(yscrollcommand=lambda a, b: scroll_changed(ys, a, b),
                              xscrollcommand=lambda a, b: scroll_changed(xs, a, b))
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.canvas.bind("<Button-1>", self.canvas_click)
        self.canvas.bind("<B1-Motion>", self.canvas_drag)
        self.canvas.bind("<Configure>", lambda _event: self.surface.schedule(), add="+")
        self.canvas.bind("<ButtonRelease-1>", self.canvas_release)
        self.canvas.bind("<Double-Button-1>", self.canvas_double_click)
        self.canvas.bind("<Button-3>", self.canvas_pick)
        self.canvas.bind("<Button-2>", lambda event: self.canvas.scan_mark(event.x, event.y))
        self.canvas.bind("<B2-Motion>", lambda event: self.canvas.scan_dragto(event.x, event.y, gain=1))
        self.canvas.bind("<Motion>", self.canvas_motion)
        self.canvas.bind("<Leave>", self.leave_map)
        self.canvas.bind("<MouseWheel>", self.scroll_map)
        self.canvas.bind("<Shift-MouseWheel>", self.scroll_map_horizontal)
        self.canvas.bind("<Button-4>", lambda _: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind("<Button-5>", lambda _: self.canvas.yview_scroll(3, "units"))
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        palette = ttk.Frame(self.tabs)
        events = ttk.Frame(self.tabs)
        self.palette_tab, self.event_tab = palette, events
        self.tabs.add(palette, text="Tiles")
        self.tabs.add(events, text="Events")
        self.tabs.bind("<<NotebookTabChanged>>", self.change_tab)
        self.tile_label = ttk.Label(palette, text="Select a map.")
        self.tile_label.pack(anchor="w")
        tile_controls = ttk.Frame(palette)
        tile_controls.pack(fill="x")
        ttk.Label(tile_controls, text="Tile ID").pack(side="left")
        ttk.Spinbox(tile_controls, textvariable=self.tile_number, from_=0, to=255, width=5).pack(side="left", padx=4)
        ttk.Button(tile_controls, text="Select tile", command=self.select_tile_number).pack(side="left")
        ttk.Button(palette, text="Tile properties...", command=self.open_chip_inspector).pack(anchor="w")
        tools = ttk.LabelFrame(palette, text="Map tool")
        tools.pack(fill="x", pady=4)
        tool_row = ttk.Frame(tools)
        tool_row.pack(fill="x")
        ttk.Radiobutton(tool_row, text="Pencil", variable=self.tile_tool, value="Pencil").pack(side="left", padx=4)
        ttk.Radiobutton(tool_row, text="Rectangle", variable=self.tile_tool, value="Rectangle").pack(side="left", padx=4)
        ttk.Radiobutton(tools, text="Fill connected area", variable=self.tile_tool, value="Fill").pack(anchor="w", padx=4)
        ttk.Radiobutton(tools, text="Inspect map cell (read only)", variable=self.tile_tool, value="Inspect").pack(anchor="w", padx=4)
        brush_row = ttk.Frame(tools)
        brush_row.pack(fill="x")
        ttk.Radiobutton(brush_row, text="Select", variable=self.tile_tool, value="Select").pack(side="left", padx=4)
        ttk.Radiobutton(brush_row, text="Stamp", variable=self.tile_tool, value="Stamp").pack(side="left", padx=4)
        ttk.Button(brush_row, text="Copy", command=self.copy_tile_selection).pack(side="left", padx=2)
        ttk.Button(brush_row, text="Clear", command=self.clear_tile_selection).pack(side="left", padx=2)
        ttk.Label(tools, text="Saved brushes and structures are in the Tools menu.",
                  wraplength=320).pack(anchor="w", padx=4)
        options = ttk.Frame(tools)
        options.pack(fill="x")
        ttk.Checkbutton(options, text="Mirror X", variable=self.brush_mirror_x).pack(side="left")
        ttk.Checkbutton(options, text="Mirror Y", variable=self.brush_mirror_y).pack(side="left")
        ttk.Checkbutton(options, text="Skip empty", variable=self.brush_skip_empty).pack(side="left")
        ttk.Label(tools, textvariable=self.brush_note, wraplength=320).pack(anchor="w", padx=4)
        ttk.Checkbutton(tools, text="Show tile grid", variable=self.show_grid, command=self.draw_grid).pack(anchor="w", padx=4)
        ttk.Checkbutton(tools, text="Preview animated tiles", variable=self.animate_tiles, command=self.toggle_tile_animation).pack(anchor="w", padx=4)
        ttk.Label(tools, textvariable=self.animation_note, wraplength=320).pack(anchor="w", padx=4)
        overlay_row = ttk.Frame(tools)
        overlay_row.pack(fill="x")
        ttk.Label(overlay_row, text="Overlay").pack(side="left", padx=4)
        overlay_select = ttk.Combobox(overlay_row, textvariable=self.overlay_mode, values=MODES, state="readonly", width=12)
        overlay_select.pack(side="left")
        overlay_select.bind("<<ComboboxSelected>>", lambda _: self.terrain_overlay.refresh())
        ttk.Label(tools, textvariable=self.overlay_note, wraplength=320).pack(anchor="w", padx=4)
        palette_home = self.palette_dock or palette
        ttk.Label(palette_home, text="Drag Select, Ctrl+C to copy, Ctrl+V to activate Stamp, then click to paste. Right-click picks a tile; Escape cancels selection.",
                  wraplength=520 if self.palette_dock else 320).pack(anchor="w")
        # Tiles at native size (whole-number scale only); scroll for the rest.
        self.palette_cell = 16
        palette_frame = ttk.Frame(palette_home)
        palette_frame.pack(anchor="nw")
        self.palette_canvas = tk.Canvas(palette_frame, width=256, height=256, background="#111",
                                        highlightthickness=0, scrollregion=(0, 0, 256, 256))
        palette_scroll = ttk.Scrollbar(palette_frame, orient="vertical", command=self.palette_canvas.yview)
        self.palette_canvas.configure(yscrollcommand=palette_scroll.set)
        self.palette_canvas.grid(row=0, column=0, sticky="nw")
        palette_scroll.grid(row=0, column=1, sticky="ns")
        self.palette_canvas.bind("<MouseWheel>", lambda e: (self.palette_canvas.yview_scroll(
            -2 if e.delta > 0 else 2, "units"), "break")[1])
        ttk.Checkbutton(palette_home, text="Drag a rectangular palette brush", variable=self.palette_brush_mode,
                        command=self.cancel_palette_drag).pack(anchor="w", before=palette_frame)
        self.palette_canvas.bind("<Button-1>", self.palette_press)
        self.palette_canvas.bind("<B1-Motion>", self.palette_motion)
        self.palette_canvas.bind("<ButtonRelease-1>", self.palette_release)
        self.event_list = tk.Listbox(events, height=12, exportselection=False)
        self.event_list.pack(fill="x")
        self.event_list.bind("<<ListboxSelect>>", self.show_event)
        self.event_list.bind("<Double-Button-1>", lambda _: self.open_event_window())
        event_nav = ttk.Frame(events)
        event_nav.pack(fill="x")
        ttk.Button(event_nav, text="Find event...", command=self.find_event).pack(side="left", padx=2)
        ttk.Button(event_nav, text="Locate on map", command=self.locate_event).pack(side="left", padx=2)
        ttk.Button(event_nav, text="Name...", command=self.annotate_event).pack(side="left", padx=2)
        ttk.Button(events, text="Edit event...", command=self.open_event_window).pack(anchor="w", pady=(2, 4))
        ttk.Checkbutton(events, text="Show actor graphics on map", variable=self.show_event_sprites,
                        command=self.draw_event_markers).pack(anchor="w")
        ttk.Label(events, textvariable=self.event_sprite_note, wraplength=320).pack(anchor="w")
        sprite_row = ttk.Frame(events)
        sprite_row.pack(fill="x")
        self.event_preview = ttk.Label(sprite_row)
        self.event_preview.pack(side="left", padx=4)
        self.event_preview_text = tk.StringVar(value="Select an event.")
        ttk.Label(sprite_row, textvariable=self.event_preview_text, wraplength=220).pack(side="left")
        ttk.Button(events, text="Change character sprite...", command=self.open_sprite).pack(anchor="w")
        event_controls = ttk.Frame(events)
        event_controls.pack(fill="x", pady=4)
        ttk.Label(event_controls, text="Position X").pack(side="left")
        ttk.Entry(event_controls, textvariable=self.event_x, width=5).pack(side="left", padx=3)
        ttk.Label(event_controls, text="Y").pack(side="left")
        ttk.Entry(event_controls, textvariable=self.event_y, width=5).pack(side="left", padx=3)
        ttk.Button(event_controls, text="Move event", command=self.move_event).pack(side="left", padx=4)
        ttk.Label(events, text="Right-click a map tile to set the selected event's draft position; "
                  "Move event applies it. Middle-drag pans the map.", wraplength=320).pack(anchor="w")
        ttk.Label(events, text="Moving an event also moves its trigger rectangle and actor spawn; story logic may change.",
                  wraplength=320).pack(anchor="w")
        trigger_controls = ttk.LabelFrame(events, text="When does this event start?")
        trigger_controls.pack(fill="x", pady=4)
        self.trigger_combo = ttk.Combobox(trigger_controls, textvariable=self.trigger_choice, state="readonly")
        self.trigger_combo.pack(fill="x", padx=4, pady=4)
        ttk.Button(trigger_controls, text="Apply trigger", command=self.apply_trigger).pack(anchor="w", padx=4)
        self.trigger_help = tk.StringVar()
        ttk.Label(trigger_controls, textvariable=self.trigger_help, wraplength=310).pack(anchor="w", padx=4)
        self.trigger_choice.trace_add("write", lambda *_: self.trigger_help.set(
            START_HELP.get(getattr(self, "trigger_values", {}).get(self.trigger_choice.get()), "")))
        ttk.Label(trigger_controls, text="Events that start by themselves or in the background can repeat. Walk-into starts need a character event. Changes may break story logic.",
                  wraplength=310).pack(anchor="w", padx=4, pady=4)
        ttk.Button(events, text="Appearance conditions...", command=self.open_appearance).pack(anchor="w", pady=4)
        ttk.Button(events, text="Movement settings...", command=self.open_movement).pack(anchor="w", pady=4)
        ttk.Button(events, text="Event commands...", command=self.open_commands).pack(anchor="w", pady=4)
        self.event_text = tk.Text(events, wrap="word", height=25)
        self.event_text.pack(fill="both", expand=True)
        self.event_text.config(state="disabled")
        self.build_menus()
        self.apply_advanced()

    def build_menus(self):
        """Menus by task, in the order of a classic RPG editor: File, Edit, Mode, Draw, Scale, Tools, Game.

        Research tools (asset fingerprints, FFDeus regression, experimental authoring) sit in
        their own menu, shown only with Advanced on.
        """
        menu = tk.Menu(self)
        self.menu_bar = menu
        self.menu_shortcuts = []

        def add(target, label, command, action=None):
            target.add_command(label=label, command=command)
            if action:
                self.menu_shortcuts.append((target, label, action))

        file_menu = tk.Menu(menu, tearoff=False)
        add(file_menu, "Open extracted folder...", self.open_folder)
        add(file_menu, "Open project...", self.open_project, "open_project")
        add(file_menu, "Save project", self.save_project, "save_project")
        add(file_menu, "Save project as...", lambda: self.save_project(save_as=True))
        file_menu.add_separator()
        add(file_menu, "Exit", self.close)
        menu.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(menu, tearoff=False)
        add(edit_menu, "Undo", self.undo, "undo")
        add(edit_menu, "Redo", self.redo, "redo")
        edit_menu.add_separator()
        add(edit_menu, "Copy selected tiles", self.copy_tile_selection)
        add(edit_menu, "Copy visible layers", self.copy_visible_layers)
        add(edit_menu, "Clear tile selection", self.clear_tile_selection)
        menu.add_cascade(label="Edit", menu=edit_menu)

        mode_menu = tk.Menu(menu, tearoff=False)
        for value, label in (("lower", "Lower layer"), ("upper", "Upper layers"), ("event", "Events")):
            mode_menu.add_radiobutton(label=label, variable=self.layer_mode, value=value,
                                      command=lambda v=value: self.set_layer_mode(v))
            self.menu_shortcuts.append((mode_menu, label, f"layer_{value}"))
        menu.add_cascade(label="Mode", menu=mode_menu)

        draw_menu = tk.Menu(menu, tearoff=False)
        for value, label in (("Pencil", "Pencil"), ("Rectangle", "Rectangle"), ("Fill", "Fill connected area"),
                             ("Select", "Select"), ("Stamp", "Stamp"), ("Inspect", "Inspect map cell (read only)")):
            draw_menu.add_radiobutton(label=label, variable=self.tile_tool, value=value,
                                      command=self.toolbar_tool_chosen)
        draw_menu.add_separator()
        draw_menu.add_checkbutton(label="Mirror stamp left to right", variable=self.brush_mirror_x)
        draw_menu.add_checkbutton(label="Mirror stamp top to bottom", variable=self.brush_mirror_y)
        draw_menu.add_checkbutton(label="Stamp skips empty tiles", variable=self.brush_skip_empty)
        draw_menu.add_separator()
        draw_menu.add_checkbutton(label="Show tile grid", variable=self.show_grid, command=self.draw_grid)
        draw_menu.add_checkbutton(label="Preview animated tiles", variable=self.animate_tiles,
                                  command=self.toggle_tile_animation)
        menu.add_cascade(label="Draw", menu=draw_menu)

        scale_menu = tk.Menu(menu, tearoff=False)
        for factor in ZOOM_FACTORS:
            add(scale_menu, f"{factor}\u00d7", lambda f=factor: self.set_zoom(f), f"zoom_{factor}")
        menu.add_cascade(label="Scale", menu=scale_menu)

        tools_menu = tk.Menu(menu, tearoff=False)
        add(tools_menu, "Database...", self.open_database)
        add(tools_menu, "Messages...", self.open_messages)
        add(tools_menu, "Battle formations...", self.open_formation_browser)
        add(tools_menu, "Tile properties...", self.open_chip_inspector)
        tools_menu.add_separator()
        add(tools_menu, "Search all story dialogue...", self.open_dialogue_search)
        add(tools_menu, "Names and notes...", lambda: browse_annotations(self) if self.project else None)
        tools_menu.add_separator()
        brushes = tk.Menu(tools_menu, tearoff=False)
        add(brushes, "Save brush...", self.save_current_brush)
        add(brushes, "Brush library...", self.open_brush_library)
        add(brushes, "Rename or move...", self.rename_saved_brush)
        add(brushes, "Duplicate...", self.duplicate_saved_brush)
        add(brushes, "Delete...", self.delete_saved_brush)
        brushes.add_separator()
        add(brushes, "Import brushes...", self.import_saved_brushes)
        add(brushes, "Export brushes...", self.export_saved_brushes)
        tools_menu.add_cascade(label="Brushes", menu=brushes)
        structures = tk.Menu(tools_menu, tearoff=False)
        add(structures, "Copy visible layers", self.copy_visible_layers)
        add(structures, "Structure library...", self.open_structure_library)
        add(structures, "Manage structures...", self.manage_structure_library)
        tools_menu.add_cascade(label="Structures", menu=structures)
        tools_menu.add_separator()
        add(tools_menu, "Check edited maps...", self.check_edits)
        add(tools_menu, "Check all map events...", self.check_all_maps)
        menu.add_cascade(label="Tools", menu=tools_menu)

        game_menu = tk.Menu(menu, tearoff=False)
        add(game_menu, "Build folder...", self.build)
        game_menu.add_separator()
        add(game_menu, "Walk the selected map in FFSeraph (no events)...", self.preview)
        add(game_menu, "Stop FFSeraph", self.stop_playtest)
        menu.add_cascade(label="Game", menu=game_menu)

        view_menu = tk.Menu(menu, tearoff=False)
        theme_menu = tk.Menu(view_menu, tearoff=False)
        for theme in THEMES:
            theme_menu.add_radiobutton(label=theme, variable=self.theme_choice, value=theme,
                                       command=lambda: apply_theme(self, self.theme_choice.get()))
        view_menu.add_cascade(label="Theme", menu=theme_menu)
        layout_menu = tk.Menu(view_menu, tearoff=False)
        for value, label in (("classic", "Classic (palette in the Tiles tab)"),
                             ("rpgmaker", "RPG Maker (palette docked left)")):
            layout_menu.add_radiobutton(label=label, variable=self.layout_choice, value=value,
                                        command=self.change_layout)
        view_menu.add_cascade(label="Layout", menu=layout_menu)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Map tree by chapter", variable=self.grouped_maps, command=self.toggle_map_view)
        view_menu.add_checkbutton(label="Favorite maps only", variable=self.favorites_only, command=self.fill_maps)
        view_menu.add_checkbutton(label="Map overview", variable=self.show_overview, command=self.toggle_overview)
        view_menu.add_checkbutton(label="Toolbar", variable=self.show_toolbar, command=self.toggle_toolbar)
        view_menu.add_checkbutton(label="Output panel", variable=self.show_output, command=self.toggle_output)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Advanced (evidence, raw bytes, storage detail)", variable=self.advanced,
                                  command=self.toggle_advanced)
        view_menu.add_separator()
        add(view_menu, "Keyboard shortcuts...", self.open_shortcuts)
        add(view_menu, "Save workspace settings", self.save_workspace_now)
        add(view_menu, "Reset workspace settings...", self.reset_workspace)
        menu.add_cascade(label="View", menu=view_menu)

        research = tk.Menu(menu, tearoff=False)
        add(research, "Compare Android asset fingerprints...", self.compare_android_assets)
        add(research, "Run FFDeus tile regression...", self.open_verification)
        add(research, "Experimental dialogue authoring...", self.open_dialogue_authoring)
        self.research_menu = research

        help_menu = tk.Menu(menu, tearoff=False)
        add(help_menu, "About FFArchitect", self.show_about)
        self.help_menu = help_menu
        menu.add_cascade(label="Help", menu=help_menu)
        self.config(menu=menu)
        self.show_research_menu()
        for target, label, action in self.menu_shortcuts:
            target.entryconfigure(target.index(label), accelerator=self.shortcut_label(action))

    def menu_labels(self):
        """Top-level menu titles, left to right."""
        return [self.menu_bar.entrycget(index, "label") for index in range(self.menu_bar.index("end") + 1)]

    def show_research_menu(self):
        """The Research menu sits before Help, only with Advanced on."""
        labels = self.menu_labels()
        if self.advanced.get() and "Research" not in labels:
            self.menu_bar.insert_cascade(labels.index("Help"), label="Research", menu=self.research_menu)
        elif not self.advanced.get() and "Research" in labels:
            self.menu_bar.delete(labels.index("Research"))

    def show_about(self):
        try:
            from ffd import __version__ as oracle
        except ImportError:
            oracle = "not found"
        game = module_for(self.project.source).title if self.project else default_module().title
        messagebox.showinfo("About FFArchitect", f"FFArchitect {__version__}\nFFOracle {oracle}\n"
                            f"Game module: {game}\n\nA preservation-first editor for your own extracted "
                            "game data. Not an official Square Enix product.", parent=self)

    @staticmethod
    def set_text(widget, text):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", text)
        widget.config(state="disabled")

    def error(self, exc):
        self.output.add("error", str(exc))
        messagebox.showerror("FFArchitect", str(exc), parent=self)

    def toggle_output(self):
        panes = self.center_split.panes()
        shown = str(self.output) in [str(p) for p in panes]
        if self.show_output.get() and not shown:
            self.center_split.add(self.output, weight=1)
        elif not self.show_output.get() and shown:
            self.center_split.forget(self.output)

    def shortcut_commands(self):
        return {
            "open_project": self.open_project, "save_project": self.save_project,
            "undo": self.undo, "redo": self.redo,
            "copy_selection": self.copy_tile_selection, "activate_stamp": self.activate_stamp,
            "layer_lower": lambda: self.set_layer_mode("lower"),
            "layer_upper": lambda: self.set_layer_mode("upper"),
            "layer_event": lambda: self.set_layer_mode("event"),
            **{f"zoom_{f}": (lambda f=f: self.set_zoom(f)) for f in ZOOM_FACTORS},
        }

    def bind_shortcuts(self):
        """(Re)bind the keymap: RPG Maker-style defaults plus workspace overrides."""
        from .core.shortcuts import ACTIONS, merged
        for sequence in self.bound_shortcuts:
            self.unbind(sequence)
        self.bound_shortcuts = []
        commands = self.shortcut_commands()
        for action, sequence in merged(self.shortcut_overrides).items():
            command = commands[action]
            handler = self._history_shortcut if ACTIONS[action][2] == "history" else self._shortcut
            self.bind(sequence, lambda _event, c=command, h=handler: h(c))
            self.bound_shortcuts.append(sequence)
        for menu, label, action in getattr(self, "menu_shortcuts", ()):
            menu.entryconfigure(menu.index(label), accelerator=self.shortcut_label(action))

    def shortcut_label(self, action):
        from .core.shortcuts import display, merged
        return display(merged(self.shortcut_overrides)[action])

    def _shortcut(self, command):
        command()
        return "break"

    def _history_shortcut(self, command):
        focused = self.focus_get()
        if focused and focused.winfo_class() in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "Text"):
            return None
        return self._shortcut(command)

    def update_title(self):
        name = self.path.name if self.path else (self.project.source.name if self.project else "No project")
        self.title(f"{'*' if self.dirty else ''}{name} - FFArchitect {__version__}")

    def can_discard(self):
        self.message_windows = [window for window in self.message_windows if window.winfo_exists()]
        self.command_windows = [window for window in self.command_windows if window.winfo_exists()]
        self.property_windows = [window for window in self.property_windows if window.winfo_exists()]
        self.database_edit_windows = [window for window in self.database_edit_windows if window.winfo_exists()]
        if any(window.has_draft() for window in self.database_edit_windows):
            if not messagebox.askyesno("Unapplied database fields",
                                       "Discard unapplied database field changes?", parent=self):
                return False
        if any(window.has_draft() for window in self.message_windows):
            if not messagebox.askyesno("Unapplied message", "Discard unapplied message changes?", parent=self):
                return False
        if any(window.has_draft() for window in self.command_windows):
            if not messagebox.askyesno(
                    "Unapplied command",
                    "Command drafts are not saved. Closing discards them; after switching projects "
                    "open drafts cannot be applied. Continue?", parent=self):
                return False
        if any(window.has_draft() for window in self.property_windows):
            if not messagebox.askyesno(
                    "Unapplied event properties",
                    "Event property drafts are not saved. Closing discards them; after switching projects "
                    "open drafts cannot be applied. Continue?", parent=self):
                return False
        if (self.event_form_draft() or self.rectangle_start is not None) and not messagebox.askyesno(
                "Unapplied map or event changes",
                "Discard unapplied event properties or the in-progress rectangle?", parent=self):
            return False
        return not self.dirty or messagebox.askyesno("Unsaved edits", "Discard unsaved project edits?", parent=self)

    def open_formation_browser(self):
        self.open_database("formations")

    def open_dialogue_authoring(self):
        if self.dialogue_window is not None and self.dialogue_window.winfo_exists():
            self.dialogue_window.lift()
            return
        if self.project is None:
            self.error(ValueError("Open an extracted source or project first"))
            return
        from .games.ffd.dialogue_authoring import DialogueDraft
        from .games.ffd.dialogue_gui import DialogueAuthoring
        bank = choose_bank(self, self, current=self.current.ref.group if self.current else 0)
        if bank is not None:
            try:
                self.dialogue_window = DialogueAuthoring(self, DialogueDraft(self.project.source, bank))
            except (OSError, ValueError) as exc:
                self.error(exc)

    def open_verification(self):
        from .games.ffd.verification_gui import VerificationDialog
        if self.verification_window is None or not self.verification_window.winfo_exists():
            self.verification_window = VerificationDialog(self)
        else:
            self.verification_window.lift()

    def close(self):
        if (self.verification_window is not None and self.verification_window.winfo_exists()
                and self.verification_window.busy):
            self.verification_window.close()
            return
        if (self.dialogue_window is not None and self.dialogue_window.winfo_exists()
                and not self.dialogue_window.can_discard()):
            return
        if self.can_discard():
            # Preserve a corrupt/newer preference file until explicitly replaced.
            if self.workspace_warning is None:
                try:
                    save_workspace(self.workspace_path, self.workspace_settings())
                except (OSError, ValueError) as exc:
                    if not messagebox.askyesno("Workspace settings not saved",
                                               f"{exc}\n\nExit without saving workspace settings?",
                                               parent=self):
                        return
            self.destroy()

    def destroy(self):
        """Cancel preview work on every root teardown, not only menu exit."""
        if getattr(self, "_destroying", False):
            return
        self._destroying = True
        if getattr(self, "playtest_process", None) is not None:
            self.stop_playtest()
        if hasattr(self, "tile_animation"):
            self.tile_animation.stop()
        if hasattr(self, "terrain_overlay") and hasattr(self, "canvas"):
            self.terrain_overlay.clear()
        # Flush Tk's deferred geometry/theme notifications while its root
        # and child widgets are still alive. Do not process timed events.
        self.update_idletasks()
        super().destroy()

    def set_project(self, project, path=None):
        self.playtest_cell = None
        assets = AssetSource(raw_dir=str(project.source))
        context = DataContext(assets)
        map_labels = {}
        character_names = []
        raw = assets.get("system_message.msd") or assets.get("system_message.dat")
        if raw:
            names = parse_system_message_msd(raw)
            map_names = names.get("MapName", [])
            character_names = names.get("Character", [])
            for key, ident in project.map_name_ids().items():
                if 0 < ident < len(map_names):
                    name = " ".join(map_names[ident].get("en", "").split())
                    if name:
                        map_labels[key] = name
        knowledge = Knowledge(project.source, context)
        for key, ref in project.maps.items():
            map_labels.setdefault(key, fallback_map_name(ref.map_id))
        self.cancel_rectangle()
        if self.database_window is not None and self.database_window.winfo_exists():
            self.database_window.destroy()
        self.database_window = None
        for window in self.message_windows:
            if window.winfo_exists():
                window.destroy()
        self.message_windows.clear()
        self.tile_animation.stop()
        self.terrain_overlay.clear()
        self.overlay_note.set("")
        self.tile_animation.animations = {}
        self.animation_note.set("Select a map to inspect animated tiles")
        self.project, self.path, self.current = project, path, None
        self.knowledge = knowledge
        self.command_clipboard = None
        self.clear_tile_selection()
        self.cancel_palette_drag()
        self.tile_brush = None
        self.layer_brush_source = None
        self.saved_structure = None
        self.brush_metadata = None
        self.saved_brush = None
        self.brush_note.set("No tile clipboard")
        if self.tile_tool.get() == "Stamp":
            self.tile_tool.set("Pencil")
        self.map_back.clear()
        self.map_forward.clear()
        self.hidden_layers.clear()
        self.solo_layer.set(False)
        self.overview.clear()
        self.map_tree.reset()
        self.update_map_history()
        self.compatibility_status.set(
            ("Matched Android core — fixed-field editing"
             + ("" if "fixed_character_fields" in project.android.operations else "; character data read-only"))
            if project.android.writable
            else "INSPECTION ONLY — Android release unverified")
        self.dirty, self.built = False, None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.saved_edits = copy.deepcopy(project.edits)
        self.saved_database_edits = copy.deepcopy(project.database_edits)
        self.saved_message_edits = copy.deepcopy(project.message_edits)
        self.saved_annotations = copy.deepcopy(project.annotations)
        self.hide_welcome()
        self.log_source(project)
        self.assets, self.context = assets, context
        self.graphics = Graphics(assets)
        self.map_names, self.character_names = map_labels, character_names
        self.canvas.delete("all")
        self.event_photos = []
        self.events = []
        self.shown_event_index = None
        if (window := self.tool_window("event")) is not None:
            window.destroy()
        self.event_list.delete(0, "end")
        self.event_preview.configure(image="")
        self.event_preview.image = None
        self.event_preview_text.set("Select an event.")
        self.event_sprite_note.set("")
        self.set_text(self.event_text, "")
        self.event_x.set("")
        self.event_y.set("")
        self.trigger_choice.set("")
        self.trigger_combo.configure(values=())
        self.palette_canvas.delete("all")
        self.update_title()
        self.fill_maps()
        note = "" if raw and map_names and character_names else "; some localized names unavailable"
        self.status.set(f"{len(project.maps)} map contexts; {len(project.edits)} edited maps{note}")

    def open_folder(self):
        if not self.can_discard():
            return
        path = filedialog.askdirectory(parent=self, title=default_module().source_prompt)
        if path:
            try:
                self.set_project(module_for(Path(path)).open_source(Path(path)))
            except (OSError, ValueError, KeyError) as exc:
                self.error(exc)

    def open_project(self):
        if not self.can_discard():
            return
        game = default_module()
        path = filedialog.askopenfilename(parent=self, filetypes=[*game.project_filetypes, ("All files", "*")])
        if path:
            try:
                self.set_project(game.load_project(Path(path)), Path(path))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.error(exc)

    def save_project(self, save_as=False):
        if not self.project:
            return
        if self.event_form_draft():
            messagebox.showinfo("Unapplied event properties", "Apply or discard event property edits before saving.",
                                parent=self)
            return
        if any(window.winfo_exists() and window.has_draft() for window in self.message_windows):
            messagebox.showinfo("Unapplied message", "Apply or discard message edits before saving.", parent=self)
            return
        if any(window.winfo_exists() and window.project is self.project and window.has_draft()
               for window in self.command_windows):
            messagebox.showinfo("Unapplied command", "Apply or discard command edits before saving.", parent=self)
            return
        if any(window.winfo_exists() and window.project is self.project and window.has_draft()
               for window in self.database_edit_windows):
            messagebox.showinfo("Unapplied database fields", "Apply or discard database edits before saving.",
                                parent=self)
            return
        if any(window.winfo_exists() and window.project is self.project and window.has_draft()
               for window in self.property_windows):
            messagebox.showinfo("Unapplied event properties", "Apply or discard event property edits before saving.",
                                parent=self)
            return
        path = None if save_as else self.path
        path = path or filedialog.asksaveasfilename(parent=self, defaultextension=".ffarchitect",
                                                    filetypes=[("FFArchitect project", "*.ffarchitect")])
        if path:
            try:
                self.project.save(Path(path))
                self.path, self.dirty = Path(path), False
                self.saved_edits = copy.deepcopy(self.project.edits)
                self.saved_database_edits = copy.deepcopy(self.project.database_edits)
                self.saved_message_edits = copy.deepcopy(self.project.message_edits)
                self.saved_annotations = copy.deepcopy(self.project.annotations)
                self.update_title()
                self.status.set(f"Saved project: {self.path.name}")
            except (OSError, ValueError) as exc:
                self.error(exc)

    def toggle_toolbar(self):
        if self.show_toolbar.get():
            self.toolbar.pack(fill="x", before=self.workspace_panes)
        else:
            self.toolbar.pack_forget()

    def workspace_settings(self):
        # A withdrawn/minimized window may report 1x1; do not persist that.
        previous, _ = load_workspace(self.workspace_path)
        width = self.winfo_width()
        height = self.winfo_height()
        return Workspace(theme=self.theme_choice.get(), grouped_maps=self.grouped_maps.get(),
                         show_overview=self.show_overview.get(), show_grid=self.show_grid.get(),
                         show_event_sprites=self.show_event_sprites.get(), show_toolbar=self.show_toolbar.get(),
                         layout=self.layout_choice.get(), show_output=self.show_output.get(),
                         shortcuts=dict(self.shortcut_overrides),
                         advanced=self.advanced.get(),
                         zoom=self.zoom_factor, width=width if width >= 320 else previous.width,
                         height=height if height >= 240 else previous.height)

    LEFT_DOCK_PX, RIGHT_DOCK_PX = 540, 380

    TOOLBAR = (
        (("open_folder", "Open extracted Android folder", "open_folder"),
         ("open_project", "Open project", "open_project"),
         ("save", "Save project", "save_project")),
        (("undo", "Undo", "undo"), ("redo", "Redo", "redo")),
        ("layer", (("layer_lower", "Lower layer", "lower"), ("layer_upper", "Upper layers", "upper"),
                   ("layer_event", "Events", "event"))),
        ("tool", (("pencil", "Pencil", "Pencil"), ("rectangle", "Rectangle", "Rectangle"),
                  ("fill", "Fill connected area", "Fill"), ("select", "Select (then copy)", "Select"),
                  ("stamp", "Stamp", "Stamp"), ("inspect", "Inspect map cell (read only)", "Inspect"))),
        ("zoom", (("zoom_1", "Zoom 1\u00d7", 1), ("zoom_2", "Zoom 2\u00d7", 2),
                  ("zoom_3", "Zoom 3\u00d7", 3))),
        (("database", "Database", "open_database"), ("messages", "Messages", "open_messages")),
        (("build", "Build folder", "build"), ("playtest", "Preview in FFSeraph", "preview")),
    )

    TOOLBAR_ACTIONS = {"open_project": "open_project", "save": "save_project", "undo": "undo", "redo": "redo",
                       "layer_lower": "layer_lower", "layer_upper": "layer_upper", "layer_event": "layer_event",
                       "select": "copy_selection", "stamp": "activate_stamp",
                       "zoom_1": "zoom_1", "zoom_2": "zoom_2", "zoom_3": "zoom_3"}

    def toolbar_tip(self, name, tip):
        action = self.TOOLBAR_ACTIONS.get(name)
        return (lambda: f"{tip} ({self.shortcut_label(action)})") if action else tip

    def build_icon_toolbar(self, bar):
        """RPG Maker-style icon toolbar (original 16 px icons, whole-number scale)."""
        from .core.icons import icon, ui_scale
        from .core.tooltips import Tooltip
        scale = ui_scale(float(self.tk.call("tk", "scaling")))
        self.toolbar_buttons = {}

        def image(name):
            photo = ImageTk.PhotoImage(icon(name, scale), master=bar)
            self.toolbar_icons.append(photo)
            return photo

        for index, group in enumerate(self.TOOLBAR):
            if index:
                ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=4)
            if isinstance(group[0], str):
                kind, items = group
                for name, tip, value in items:
                    if kind == "layer":
                        widget = ttk.Radiobutton(bar, image=image(name), variable=self.layer_mode, value=value,
                                                 style="Toolbutton",
                                                 command=lambda v=value: self.set_layer_mode(v))
                    elif kind == "tool":
                        widget = ttk.Radiobutton(bar, image=image(name), variable=self.tile_tool, value=value,
                                                 style="Toolbutton", command=self.toolbar_tool_chosen)
                    else:
                        widget = ttk.Radiobutton(bar, image=image(name), variable=self.zoom,
                                                 value=f"{value}\u00d7", style="Toolbutton",
                                                 command=self.change_zoom)
                    widget.pack(side="left", padx=1)
                    Tooltip(widget, self.toolbar_tip(name, tip))
                    self.toolbar_buttons[name] = widget
            else:
                for name, tip, method in group:
                    widget = ttk.Button(bar, image=image(name), style="Toolbutton",
                                        command=lambda m=method: getattr(self, m)())
                    widget.pack(side="left", padx=1)
                    Tooltip(widget, self.toolbar_tip(name, tip))
                    self.toolbar_buttons[name] = widget

    def toolbar_tool_chosen(self):
        """A map tool picked on the toolbar implies tile editing."""
        if self.current and self.tabs.select() != str(self.palette_tab):
            self.set_layer_mode("lower" if self.layer_mode.get() == "event" else self.layer_mode.get())

    def _first_pane_size(self, event):
        if not self._sashes_applied and event.width > self.LEFT_DOCK_PX + self.RIGHT_DOCK_PX:
            self._sashes_applied = True
            self.after_idle(self.apply_layout_sashes)

    def apply_layout_sashes(self):
        """RPG Maker layout: fixed docks, the map takes the remaining width."""
        panes = self.workspace_panes
        width = panes.winfo_width()
        if width < 2:                      # not mapped yet (withdrawn or still starting)
            return
        try:
            panes.sashpos(0, self.LEFT_DOCK_PX)
            panes.sashpos(1, max(self.LEFT_DOCK_PX + 200, width - self.RIGHT_DOCK_PX))
        except tk.TclError:
            pass

    def change_layout(self):
        """Save the chosen layout; it is applied the next time FFArchitect starts."""
        try:
            save_workspace(self.workspace_path, self.workspace_settings())
        except (OSError, ValueError) as exc:
            self.error(exc)
            return
        if self.layout_choice.get() == self.layout:
            self.status.set("Layout unchanged")
        else:
            self.status.set("Layout saved; restart FFArchitect to apply it")

    def save_workspace_quietly(self):
        """Persist workspace settings, reporting a failure in the Output panel only."""
        try:
            save_workspace(self.workspace_path, self.workspace_settings())
            return True
        except (OSError, ValueError) as exc:
            self.output.add("error", f"Workspace settings not saved: {exc}")
            return False

    def open_shortcuts(self):
        from .core.shortcut_dialog import ShortcutDialog
        if self.raise_tool_window("shortcuts") is None:
            self.keep_tool_window("shortcuts", ShortcutDialog(self))

    def save_workspace_now(self):
        try:
            save_workspace(self.workspace_path, self.workspace_settings())
            self.workspace_warning = None
            self.status.set("Saved local workspace settings")
        except (OSError, ValueError) as exc:
            self.error(exc)

    def reset_workspace(self):
        if not messagebox.askyesno("Reset workspace settings",
                                   "Restore default view settings? An unfinished tile rectangle will be cancelled.",
                                   parent=self):
            return
        defaults = Workspace()
        self.theme_choice.set(defaults.theme)
        apply_theme(self, defaults.theme)
        self.grouped_maps.set(defaults.grouped_maps)
        self.show_overview.set(defaults.show_overview)
        self.show_grid.set(defaults.show_grid)
        self.show_event_sprites.set(defaults.show_event_sprites)
        self.show_toolbar.set(defaults.show_toolbar)
        self.layout_choice.set(defaults.layout)
        self.show_output.set(defaults.show_output)
        self.toggle_output()
        self.advanced.set(defaults.advanced)
        self.shortcut_overrides = {}
        self.bind_shortcuts()
        self.zoom.set(f"{defaults.zoom}\u00d7")
        self.change_zoom()
        self.toggle_map_view()
        self.toggle_overview()
        self.toggle_toolbar()
        self.draw_grid()
        self.draw_event_markers()
        width, height = window_size(defaults, self.winfo_screenwidth(), self.winfo_screenheight())
        self.geometry(f"{width}x{height}")
        self.update_idletasks()
        self.save_workspace_now()

    def apply_advanced(self):
        """Main-window parts that are technical detail: the Research menu and the raw event listing."""
        self.show_research_menu()
        if self.advanced.get():
            self.event_text.pack(fill="both", expand=True)
        else:
            self.event_text.pack_forget()

    def toggle_advanced(self):
        """Show or hide technical detail everywhere it is optional."""
        if self.grouped_maps.get():
            self.map_tree.refresh()
        window = self.database_window
        if window is not None and window.winfo_exists() and hasattr(window, "set_advanced"):
            window.set_advanced(self.advanced.get())
        self.apply_advanced()
        self.status.set("Advanced detail shown" if self.advanced.get() else "Simple view")

    def toggle_map_view(self):
        if self.grouped_maps.get():
            self.map_list_frame.pack_forget()
            self.tree_hint.pack(side="bottom", anchor="w")
            self.map_tree.pack(fill="both", expand=True)
            self.map_tree.refresh()
        else:
            self.map_tree.pack_forget()
            self.tree_hint.pack_forget()
            self.map_list_frame.pack(fill="both", expand=True)

    def fill_maps(self):
        self.maps.delete(0, "end")
        self.map_keys = []
        if self.project:
            term = self.filter.get().casefold().strip()
            self.map_keys = [key for key in self.project.maps
                             if (not self.favorites_only.get() or annotation_entry(self.project, "map:" + key)["favorite"])
                             and (term in map_label(self, key).casefold()
                                  or term in self.map_names.get(key, "").casefold()
                                  or term in annotation_entry(self.project, "map:" + key)["description"].casefold())]
            for key in self.map_keys:
                favorite = annotation_entry(self.project, "map:" + key)["favorite"]
                self.maps.insert("end", ("★ " if favorite else "") + map_label(self, key))
            if self.current and self.current.ref.key in self.map_keys:
                index = self.map_keys.index(self.current.ref.key)
                self.maps.selection_set(index)
                self.maps.see(index)
        if self.grouped_maps.get():
            self.map_tree.refresh()

    def annotate_map(self):
        if self.current:
            key = self.current.ref.key
            edit_annotation(self, "map:" + key, map_label(self, key))

    def annotate_event(self):
        if self.current and self.event_list.curselection():
            index = self.event_list.curselection()[0]
            edit_annotation(self, f"event:{self.current.ref.key}:{index}", event_label(self, index))

    def toggle_map_favorite(self):
        if self.current:
            key = "map:" + self.current.ref.key
            value = annotation_entry(self.project, key)
            value["favorite"] = not value["favorite"]
            self.change_annotation(key, value)

    def refresh_annotations(self):
        self.fill_maps()
        if self.current:
            selected = self.event_list.curselection()
            self.load_events(selected[0] if selected else None)

    def change_annotation(self, key, value):
        old = annotation_entry(self.project, key)
        self.project.set_annotation(key, value)
        new = annotation_entry(self.project, key)
        if new != old:
            self.remember(("annotation", key, (), old, new))
            self.refresh_annotations()
            self.status.set("Updated editor-only name / notes")

    def update_map_history(self):
        self.back_button.configure(state="normal" if self.map_back else "disabled")
        self.forward_button.configure(state="normal" if self.map_forward else "disabled")

    def navigate_history(self, backwards):
        stack, other = (self.map_back, self.map_forward) if backwards else (self.map_forward, self.map_back)
        if not stack or not self.project:
            return
        target = stack[-1]
        previous = self.current.ref.key if self.current else None
        # History is independent of the current list filter.
        self.filter.set("")
        self.favorites_only.set(False)
        self.fill_maps()
        if target not in self.map_keys:
            return
        self.maps.selection_clear(0, "end")
        self.maps.selection_set(self.map_keys.index(target))
        self.maps.see(self.map_keys.index(target))
        self.select_map(record_history=False)
        if self.current and self.current.ref.key == target:
            stack.pop()
            if previous and previous != target:
                other.append(previous)
            self.update_map_history()

    def select_map(self, _event=None, discard_confirmed=False, record_history=True):
        selection = self.maps.curselection()
        if not selection:
            return
        if not discard_confirmed and (self.event_form_draft() or self.rectangle_start is not None):
            if not messagebox.askyesno(
                    "Unapplied map or event changes",
                    "Discard unapplied event properties or the in-progress rectangle and open this map?", parent=self):
                self.maps.selection_clear(0, "end")
                if self.current and self.current.ref.key in self.map_keys:
                    self.maps.selection_set(self.map_keys.index(self.current.ref.key))
                return
        previous_key = self.current.ref.key if self.current else None
        self.cancel_rectangle()
        self.clear_tile_selection()
        self.cancel_palette_drag()
        try:
            m = self.project.map(self.map_keys[selection[0]])
            edit = self.project.edits.get(m.ref.key)
            if edit and (digest(m.raw) != edit["chunk_hash"] or m.ref.index_hash != edit["index_hash"]):
                raise ValueError("The source map changed since editing")
            self.current = m
            self.hidden_layers.clear()
            self.solo_layer.set(False)
            self.shown_event_index = None
            available = [str(i) for i, offset in enumerate(m.offsets) if offset is not None]
            self.layers.configure(values=available)
            self.layer.set(available[0] if available else "")
            self.show_palette()
            self.render_map()
            self.load_events()
            name = annotation_name(self.project, "map:" + m.ref.key, self.map_names.get(m.ref.key, "Unnamed map"))
            self.status.set(f"{name} [{m.ref.key}] - {m.info['w']} x {m.info['h']} tiles")
            self.update_target_info()
            if record_history and previous_key and previous_key != m.ref.key:
                self.map_back.append(previous_key)
                self.map_back = self.map_back[-100:]
                self.map_forward.clear()
            self.update_map_history()
            if self.grouped_maps.get():
                self.map_tree.sync_current()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.current = None
            self.events = []
            self.shown_event_index = None
            if (window := self.tool_window("event")) is not None:
                window.destroy()
            self.surface.clear()
            self.canvas.delete("all")
            self.canvas.configure(scrollregion=(0, 0, 0, 0))
            self.palette_canvas.delete("all")
            self.tile_label.config(text="Select a map.")
            self.layers.configure(values=())
            self.layer.set("")
            self.event_list.delete(0, "end")
            self.event_preview.configure(image="")
            self.event_preview.image = None
            self.event_preview_text.set("Select an event.")
            self.event_sprite_note.set("")
            self.set_text(self.event_text, "")
            self.event_x.set("")
            self.event_y.set("")
            self.trigger_choice.set("")
            self.trigger_values = {}
            self.trigger_combo.configure(values=())
            self.cursor.set("")
            self.overview.clear()
            if self.grouped_maps.get():
                self.map_tree.sync_current()
            self.status.set("Map could not be opened")
            self.error(exc)

    def sheet(self, slot):
        return tileset_sheet(self.assets, self.current.info, slot)

    def show_palette(self):
        self.cancel_palette_drag()
        self.palette_canvas.delete("all")
        if not self.current:
            return
        try:
            sheet = self.sheet(int(self.slot.get()))
            if sheet is None:
                self.tile_label.config(text="This map has no tileset in this slot.")
                return
            image, tile_size = sheet
            columns = image.width // tile_size
            cell = self.palette_cell = tile_size          # native size: no resampling
            palette = Image.new("RGBA", (16 * cell, 16 * cell), (0, 0, 0, 255))
            for tile in range(256):
                x, y = tile % columns * tile_size, tile // columns * tile_size
                if y + tile_size <= image.height:
                    part = image.crop((x, y, x + tile_size, y + tile_size))
                    palette.alpha_composite(part, ((tile % 16) * cell, (tile // 16) * cell))
            self.palette_photo = ImageTk.PhotoImage(palette, master=self.palette_canvas)
            self.palette_canvas.configure(width=16 * cell, height=min(16 * cell, 256),
                                          scrollregion=(0, 0, 16 * cell, 16 * cell))
            self.palette_canvas.create_image(0, 0, image=self.palette_photo, anchor="nw")
            self.mark_animated_palette()
            self.highlight_tile()
        except (OSError, ValueError) as exc:
            self.error(exc)

    def palette_cell_at(self, event):
        """Palette (column, row) under the pointer, or None outside the 16 x 16 grid."""
        cell = self.palette_cell
        x = int(self.palette_canvas.canvasx(event.x)) // cell
        y = int(self.palette_canvas.canvasy(event.y)) // cell
        return (x, y) if 0 <= x < 16 and 0 <= y < 16 else None

    def palette_clamped(self, event):
        cell = self.palette_cell
        return (max(0, min(15, int(self.palette_canvas.canvasx(event.x)) // cell)),
                max(0, min(15, int(self.palette_canvas.canvasy(event.y)) // cell)))

    def cancel_palette_drag(self):
        self.palette_drag = None
        self.palette_canvas.delete("palette-brush-preview")

    def palette_press(self, event):
        if not self.palette_brush_mode.get():
            self.choose_tile(event)
            return
        self.cancel_palette_drag()
        position = self.palette_cell_at(event)
        if self.current and position is not None:
            self.palette_drag = (self.current.ref.key, self.slot.get(), position)
            self.palette_motion(event)

    def palette_motion(self, event):
        if self.palette_drag is None:
            return
        _, _, start = self.palette_drag
        x0, y0, x1, y1 = palette_rectangle(start, self.palette_clamped(event))
        c = self.palette_cell
        self.palette_canvas.delete("palette-brush-preview")
        self.palette_canvas.create_rectangle(x0*c, y0*c, (x1+1)*c-1, (y1+1)*c-1,
                                             outline="#66e5ff", width=2,
                                             tags="palette-brush-preview")

    def palette_release(self, event):
        if self.palette_drag is None:
            return
        key, slot, start = self.palette_drag
        self.cancel_palette_drag()
        if not self.current or key != self.current.ref.key or slot != self.slot.get():
            return
        try:
            bounds = palette_rectangle(start, self.palette_clamped(event))
            brush = palette_brush(int(slot), bounds, self.current.info, self.render_sheets)
            self.tile_brush = brush
            self.layer_brush_source = None
            self.capture_brush_metadata()
            self.brush_note.set(f"Palette brush: {brush.width} × {brush.height} tiles (slot {slot})")
            self.activate_stamp()
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def choose_tile(self, event):
        position = self.palette_cell_at(event)
        if position is not None:
            self.cancel_rectangle()
            self.selected_tile = position[1] * 16 + position[0]
            self.tile_number.set(str(self.selected_tile))
            self.highlight_tile()

    def select_tile_number(self):
        try:
            tile = int(self.tile_number.get())
            if not 0 <= tile <= 255:
                raise ValueError("Tile ID must be between 0 and 255")
            self.cancel_rectangle()
            self.selected_tile = tile
            self.highlight_tile()
        except ValueError as exc:
            self.error(exc)

    def mark_animated_palette(self):
        self.palette_canvas.delete("animated-chip")
        if not self.current:
            return
        slot = int(self.slot.get())
        for word in self.tile_animation.animations:
            if word >> 8 == slot:
                c = self.palette_cell
                x,y = (word&15)*c, ((word&255)>>4)*c
                self.palette_canvas.create_oval(x+c-7,y+2,x+c-2,y+7,fill="#66e5ff",outline="#18252e",tags="animated-chip")
        self.palette_canvas.tag_raise("tile-highlight")

    def toggle_tile_animation(self):
        if self.current and self.surface.active:
            self.surface.restore()
            self.tile_animation.prepare()
            self.mark_animated_palette()
            self.highlight_tile()

    def highlight_tile(self):
        self.palette_canvas.delete("tile-highlight")
        c = self.palette_cell
        x, y = self.selected_tile % 16 * c, self.selected_tile // 16 * c
        self.palette_canvas.create_rectangle(x, y, x + c - 1, y + c - 1, outline="yellow", width=2, tags="tile-highlight")
        word = (int(self.slot.get()) << 8) | self.selected_tile
        animation = self.tile_animation.animations.get(word)
        note = f" · {animation.count} frames, {animation.mode}, {animation.delay} ticks/step" if animation else ""
        self.tile_label.config(text=f"Slot {self.slot.get()}, tile {self.selected_tile}; tile 0 / slot 0 clears"+note)

    def toggle_overview(self):
        if self.show_overview.get():
            self.overview.pack(side="bottom", fill="x", pady=4)
            self.overview.schedule()
        else:
            self.overview.pack_forget()

    def layer_visible(self, index):
        if self.solo_layer.get():
            return str(index) == self.layer.get()
        return index not in self.hidden_layers

    def layer_selected(self, _event=None):
        if self.solo_layer.get():
            self.refresh_layer_view()

    def refresh_layer_view(self):
        if not self.current:
            return
        self.cancel_rectangle()
        try:
            self.render_map()
            self.draw_event_markers()
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def open_layer_visibility(self):
        if not self.current:
            return
        window = tk.Toplevel(self)
        window.title("Layer visibility")
        window.transient(self)
        frame = ttk.Frame(window, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Preview only — hidden layers cannot be painted.").pack(anchor="w")
        flags = {}
        for index, offset in enumerate(self.current.offsets):
            if offset is not None:
                flag = tk.BooleanVar(value=index not in self.hidden_layers)
                flags[index] = flag
                ttk.Checkbutton(frame, text=f"Layer {index}", variable=flag).pack(anchor="w")
        def apply():
            self.hidden_layers = {index for index, flag in flags.items() if not flag.get()}
            self.solo_layer.set(False)
            self.refresh_layer_view()
            window.destroy()
        ttk.Button(frame, text="Show all", command=lambda: [flag.set(True) for flag in flags.values()]).pack(side="left")
        ttk.Button(frame, text="Apply", command=apply).pack(side="left", padx=6)
        ttk.Button(frame, text="Cancel", command=window.destroy).pack(side="right")
        window.wait_visibility()
        window.grab_set()
        self.wait_window(window)

    def can_paint_layer(self):
        if not self.current or not self.layer.get():
            return False
        if not self.layer_visible(int(self.layer.get())):
            self.status.set("Selected layer is hidden. Show it before painting.")
            return False
        return True

    def native_tile_px(self, sheets):
        """Native tile size of the open map (32 retail, 16 converted/synthetic)."""
        sizes = {sheet[1] for sheet in sheets.values() if sheet is not None}
        return max(sizes) if sizes else 16

    def render_map(self):
        self.tile_animation.stop()
        self.terrain_overlay.clear()
        m = self.current
        width, height = m.info["w"], m.info["h"]
        sheets = {slot: self.sheet(slot) for slot in (0, 1)}
        px = self.native_tile_px(sheets) * self.zoom_factor
        snapshot = self.project.tile_snapshot(m)
        layers = [layer for layer, offset in enumerate(m.offsets)
                  if offset is not None and self.layer_visible(layer)]
        # Validate every referenced tile up front so errors surface now, not
        # when a chunk is first scrolled into view.
        for word in {snapshot.tile(layer, i % width, i // width) for layer in layers for i in range(width * height)}:
            if word == 0:
                continue
            slot, tile = word >> 8, word & 255
            if slot not in sheets or sheets[slot] is None:
                raise ValueError(f"Map references unavailable sheet slot {slot}")
            image, size = sheets[slot]
            if px % size:
                raise ValueError(f"Sheet slot {slot} tile size {size} does not divide {px} px")
            if (tile // (image.width // size)) * size + size > image.height:
                raise ValueError(f"Tile {tile} is outside sheet slot {slot}")
        cache = {}

        def tile_image(word):
            if word not in cache:
                image, size = sheets[word >> 8]
                cols = image.width // size
                x, y = (word & 255) % cols * size, (word & 255) // cols * size
                # Whole-number factor only (px is a multiple of size).
                cache[word] = image.crop((x, y, x + size, y + size)).resize((px, px), Image.Resampling.NEAREST)
            return cache[word]

        def compose(x0, y0, x1, y1):
            out = Image.new("RGBA", ((x1 - x0) * px, (y1 - y0) * px), (0, 0, 0, 255))
            for layer in layers:
                for y in range(y0, y1):
                    for x in range(x0, x1):
                        word = snapshot.tile(layer, x, y)
                        if word:
                            out.alpha_composite(tile_image(word), ((x - x0) * px, (y - y0) * px))
            return out

        self.tile_px = px
        self.tile_cache = cache
        self.render_sheets = sheets
        self.canvas.delete("all")
        self.surface.reset(width, height, px, compose)
        self.surface.refresh()
        self.draw_grid()
        self.draw_tile_selection()
        self.overview.schedule()
        self.tile_animation.prepare(snapshot)
        self.mark_animated_palette()
        if self.render_sheets.get(int(self.slot.get())) is not None:
            self.highlight_tile()
        self.terrain_overlay.schedule()

    def draw_grid(self):
        self.canvas.delete("tile-grid")
        if not self.current or not self.show_grid.get():
            return
        width, height = self.current.info["w"], self.current.info["h"]
        px = self.tile_px
        for x in range(width + 1):
            self.canvas.create_line(x * px, 0, x * px, height * px, fill="#888888", tags="tile-grid")
        for y in range(height + 1):
            self.canvas.create_line(0, y * px, width * px, y * px, fill="#888888", tags="tile-grid")
        if self.canvas.find_withtag("map-image"):
            self.canvas.tag_raise("tile-grid", "map-image")
        self.canvas.tag_raise("rectangle-preview")

    def redraw_cell(self, x, y):
        m = self.current
        px = self.tile_px
        image = Image.new("RGBA", (px, px), (0, 0, 0, 255))
        snapshot = self.project.tile_snapshot(m)
        for layer, offset in enumerate(m.offsets):
            if offset is None or not self.layer_visible(layer):
                continue
            word = snapshot.tile(layer, x, y)
            if not word:
                continue
            if word not in self.tile_cache:
                slot, tile = word >> 8, word & 255
                sheet = self.render_sheets.get(slot)
                if sheet is None:
                    raise ValueError(f"Map references unavailable sheet slot {slot}")
                atlas, size = sheet
                cols = atlas.width // size
                tx, ty = tile % cols * size, tile // cols * size
                if ty + size > atlas.height:
                    raise ValueError(f"Tile {tile} is outside sheet slot {slot}")
                self.tile_cache[word] = atlas.crop((tx, ty, tx + size, ty + size)).resize((px, px), Image.Resampling.NEAREST)
            image.alpha_composite(self.tile_cache[word])
        self.surface.update_cell(x, y, image)
        was_blocked=self.tile_animation.blocked
        self.tile_animation.update_cell(x,y,snapshot)
        if self.tile_animation.blocked and not was_blocked:
            self.surface.restore()
        self.tile_animation.update_note()
        self.tile_animation.schedule()
        self.overview.update_cell(x, y)
        self.terrain_overlay.queue_cell(x,y)

    def coords(self, event):
        return int(self.canvas.canvasx(event.x) // self.tile_px), int(self.canvas.canvasy(event.y) // self.tile_px)

    def leave_map(self, _event=None):
        self.cursor.set("")
        self.cell_info.set("")
        self.canvas.delete("stamp-footprint")

    def canvas_motion(self, event):
        self.canvas.delete("stamp-footprint")
        if not self.current:
            return
        x, y = self.coords(event)
        if 0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"]:
            self.playtest_cell = self.current.ref.key, (x, y)
            self.cursor.set(f"Tile {x}, {y}")
            self.cell_info.set(self.describe_cell(x, y))
            if (self.tile_tool.get() == "Stamp" and self.tile_brush is not None
                    and self.tabs.select() == str(self.palette_tab)):
                brush = self.tile_brush
                fits = x + brush.width <= self.current.info["w"] and y + brush.height <= self.current.info["h"]
                visible = bool(self.layer.get()) and self.layer_visible(int(self.layer.get()))
                if isinstance(brush, LayerBrush):
                    # Hover is advisory only; full source hashing occurs on placement.
                    visible = visible and self.layer_brush_source is not None and (
                        self.layer_brush_source[0] == self.current.ref.key and
                        self.layer_brush_source[2] == self.current.ref.index_hash)
                    visible = visible and all(layer < len(self.current.offsets) and self.current.offsets[layer] is not None
                                              and self.layer_visible(layer) for layer, _ in brush.planes)
                px = self.tile_px
                self.canvas.create_rectangle(x*px, y*px, (x+brush.width)*px, (y+brush.height)*px,
                                             outline="#66e5ff" if fits and visible else "#ff6666",
                                             dash=(4, 3), width=2, tags="stamp-footprint")
        else:
            self.cursor.set("")

    def scroll_map(self, event):
        self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")
        return "break"

    def scroll_map_horizontal(self, event):
        self.canvas.xview_scroll(-3 if event.delta > 0 else 3, "units")
        return "break"

    # -- status bar and layer modes (M1 shell) --------------------------------
    def describe_cell(self, x, y):
        """Status-bar text: map key, cell, tile word of the active layer, event."""
        m = self.current
        parts = [m.ref.key, f"cell {x}, {y}"]
        if self.layer.get():
            layer = int(self.layer.get())
            try:
                word = self.project.effective_tile(m, layer, x, y)
                parts.append(f"L{layer} word 0x{word:04X} (slot {word >> 8}, tile {word & 255})")
            except (IndexError, KeyError, ValueError):
                pass
        from .games.ffd.battle_calls import event_id
        for index, event in enumerate(self.events):
            h = event.get("header") if isinstance(event, dict) else None
            if h and h[2] <= x < h[2] + max(1, h[4]) and h[3] <= y < h[3] + max(1, h[5]):
                parts.append(f"event {event_id(h)} (#{index})")
                break
        return " \u00b7 ".join(parts)

    def active_target(self):
        """Target label of the open project (milestone plan section 2)."""
        android = getattr(self.project, "android", None) if self.project else None
        return self.active_target_for(android)

    def update_target_info(self):
        from .games.ffd.coverage import FEATURES
        if not self.project:
            self.target_info.set("")
            return
        target = self.active_target()
        if target == "inspect":
            self.target_info.set("Inspect only (source not verified for writing)")
            return
        key = "event-fields" if self.tabs.select() == str(self.event_tab) else "map-tiles"
        feature = next(f for f in FEATURES if f.key == key)
        labels = feature.labels(target)
        best = next((label for label in ("Oracle", "Runtime", "Corpus", "Synthetic") if label in labels),
                    "unverified")
        self.target_info.set(f"Target {target} \u00b7 {feature.title}: {best}")

    def set_layer_mode(self, mode):
        """F5 lower layer, F6 next upper layer (cycles), F7 events."""
        if not self.current:
            return
        self.layer_mode.set(mode)
        if mode == "event":
            self.tabs.select(self.event_tab)
            self.change_tab()
            return
        layers = [i for i, offset in enumerate(self.current.offsets) if offset is not None]
        if not layers:
            return
        if mode == "lower":
            choice = layers[0]
        else:
            upper = [i for i in layers if i > 0] or layers
            current = int(self.layer.get()) if self.layer.get() else -1
            choice = next((i for i in upper if i > current), upper[0])
        self.tabs.select(self.palette_tab)
        self.change_tab()
        self.layer.set(str(choice))
        self.layer_selected()
        self.status.set(f"Layer {choice} ({'lower' if choice == layers[0] else 'upper'})")

    def set_zoom(self, factor):
        self.zoom.set(f"{factor}\u00d7")
        self.change_zoom()

    def change_zoom(self, _event=None):
        self.cancel_rectangle()
        previous = self.zoom_factor
        try:
            target = int(self.zoom.get().rstrip("\u00d7x"))
            if target not in ZOOM_FACTORS:
                raise ValueError("Unsupported zoom; whole-number factors 1\u00d7 to 3\u00d7 only")
            self.zoom_factor = target
            if self.current:
                selected = self.event_list.curselection()
                self.render_map()
                self.load_events(selected[0] if selected else None)
            self.status.set(f"Zoom: {target}\u00d7 ({self.tile_px} px per tile)" if self.current
                            else f"Zoom: {target}\u00d7")
        except (OSError, ValueError, KeyError) as exc:
            self.zoom_factor = previous
            self.zoom.set(f"{previous}\u00d7")
            if self.current:
                try:
                    self.render_map()
                except (OSError, ValueError, KeyError):
                    pass
            self.error(exc)

    def canvas_click(self, event):
        if self.tabs.select() == str(self.palette_tab):
            if self.tile_tool.get() == "Fill":
                self.fill(event)
            elif self.tile_tool.get() in ("Rectangle", "Select"):
                self.start_rectangle(event)
            elif self.tile_tool.get() == "Stamp":
                self.stamp_tiles(event)
            elif self.tile_tool.get() == "Inspect":
                self.inspect_map_cell(event)
            else:
                self.paint(event)
        elif self.tabs.select() == str(self.event_tab) and self.current:
            x, y = self.coords(event)
            for index in reversed(range(len(self.events))):
                header = self.events[index]["header"]
                if header[2] <= x < header[2] + max(1, header[4]) and header[3] <= y < header[3] + max(1, header[5]):
                    self.event_list.selection_clear(0, "end")
                    self.event_list.selection_set(index)
                    self.event_list.see(index)
                    self.show_event()
                    return
            self.status.set("No event rectangle at this tile; select an event from the list.")

    def canvas_double_click(self, event):
        """Events layer: double-clicking an event's rectangle opens its event window."""
        if self.tabs.select() != str(self.event_tab) or not self.current:
            return
        x, y = self.coords(event)
        for index in reversed(range(len(self.events))):
            header = self.events[index]["header"]
            if header[2] <= x < header[2] + max(1, header[4]) and header[3] <= y < header[3] + max(1, header[5]):
                self.event_list.selection_clear(0, "end")
                self.event_list.selection_set(index)
                self.show_event()
                self.open_event_window(index)
                return

    def canvas_drag(self, event):
        if self.tabs.select() == str(self.palette_tab):
            if self.tile_tool.get() == "Pencil":
                self.paint(event)
            elif self.rectangle_start:
                self.preview_rectangle(event)

    def canvas_release(self, event):
        if not self.rectangle_start:
            return
        start = self.rectangle_start
        self.cancel_rectangle()
        if not self.current or self.current.ref.key != start[5]:
            return
        x1, y1, x2, y2 = self.rectangle_bounds(start[:2], event)
        if start[3] is None:
            self.tile_selection = (start[5], start[2], start[4], (x1, y1, x2, y2))
            self.draw_tile_selection()
            self.status.set(f"Selected {x2-x1+1} × {y2-y1+1} tiles; Copy creates a stamp.")
            return
        try:
            changes = self.project.paint_many(
                start[5], start[2], ((x, y, start[3]) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1)),
                expected_hash=start[4])
            if not changes:
                self.status.set("Rectangle made no changes.")
                return
            self.remember(("rectangle", start[5], (start[2],), changes, None))
            self.render_map()
            self.status.set(f"Painted {len(changes)} tiles on {start[5]}, layer {start[2]}")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def start_rectangle(self, event):
        self.cancel_rectangle()
        if self.tile_tool.get() == "Select":
            self.clear_tile_selection()
        if not self.can_paint_layer():
            return
        x, y = self.coords(event)
        if not (0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"]):
            return
        try:
            word = None if self.tile_tool.get() == "Select" else self.selected_word()
            self.rectangle_start = (x, y, int(self.layer.get()), word,
                                    digest(self.current.raw), self.current.ref.key)
            self.preview_rectangle(event)
        except (OSError, ValueError) as exc:
            self.error(exc)

    def rectangle_bounds(self, start, event):
        x, y = self.coords(event)
        x = max(0, min(self.current.info["w"] - 1, x))
        y = max(0, min(self.current.info["h"] - 1, y))
        return min(start[0], x), min(start[1], y), max(start[0], x), max(start[1], y)

    def preview_rectangle(self, event):
        x1, y1, x2, y2 = self.rectangle_bounds(self.rectangle_start[:2], event)
        self.canvas.delete("rectangle-preview")
        px = self.tile_px
        self.canvas.create_rectangle(x1 * px, y1 * px, (x2 + 1) * px, (y2 + 1) * px,
                                     outline="#ffff00", width=2, tags="rectangle-preview")
        action = "select" if self.rectangle_start[3] is None else "paint"
        self.status.set(f"Rectangle: {x2 - x1 + 1} x {y2 - y1 + 1} tiles; release to {action}, Escape to cancel")

    def cancel_rectangle(self):
        self.rectangle_start = None
        self.canvas.delete("rectangle-preview")

    def clear_tile_selection(self):
        self.tile_selection = None
        self.canvas.delete("tile-selection")

    def draw_tile_selection(self):
        self.canvas.delete("tile-selection")
        if (not self.current or self.tile_selection is None or
                self.tabs.select() != str(self.palette_tab)):
            return
        key, layer, source_hash, bounds = self.tile_selection
        if key != self.current.ref.key or str(layer) != self.layer.get() or not self.layer_visible(layer):
            return
        x1, y1, x2, y2 = bounds
        px = self.tile_px
        self.canvas.create_rectangle(x1*px, y1*px, (x2+1)*px, (y2+1)*px,
                                     outline="#66e5ff", width=2, dash=(5, 3), tags="tile-selection")

    def copy_tile_selection(self):
        if (not self.current or self.tile_selection is None or
                self.tabs.select() != str(self.palette_tab)):
            self.status.set("Choose Select and drag a tile rectangle first.")
            return
        try:
            key, layer, source_hash, (x1, y1, x2, y2) = self.tile_selection
            if key != self.current.ref.key or str(layer) != self.layer.get() or not self.layer_visible(layer):
                raise ValueError("Selection is not on the visible active layer")
            current = self.project.map(key)
            if digest(current.raw) != source_hash or current.ref.index_hash != self.current.ref.index_hash:
                raise ValueError("Source map changed; select it again")
            width, height = x2-x1+1, y2-y1+1
            if width * height > MAX_BRUSH_CELLS:
                raise ValueError("Choose a selection of at most 4096 tiles")
            snapshot = self.project.tile_snapshot(current)
            words = (snapshot.tile(layer, x, y)
                     for y in range(y1, y2+1) for x in range(x1, x2+1))
            self.tile_brush = TileBrush.capture(width, height, words, current.info, self.render_sheets)
            self.layer_brush_source = None
            self.capture_brush_metadata()
            self.brush_note.set(f"Clipboard: {width} × {height} tiles (one layer)")
            self.activate_stamp()
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def copy_visible_layers(self):
        if (not self.current or self.tile_selection is None or
                self.tabs.select() != str(self.palette_tab)):
            self.status.set("Choose Select and drag a tile rectangle first.")
            return
        try:
            key, selected_layer, source_hash, (x1, y1, x2, y2) = self.tile_selection
            if (key != self.current.ref.key or str(selected_layer) != self.layer.get()
                    or not self.layer_visible(selected_layer)):
                raise ValueError("Selection is not on the visible active layer")
            current = self.project.map(key)
            if digest(current.raw) != source_hash or current.ref.index_hash != self.current.ref.index_hash:
                raise ValueError("Source map changed; select it again")
            layers = [i for i, offset in enumerate(current.offsets)
                      if offset is not None and self.layer_visible(i)]
            width, height = x2-x1+1, y2-y1+1
            if len(layers) < 2 or width * height * len(layers) > MAX_BRUSH_CELLS:
                raise ValueError("Choose at least two visible layers and at most 4096 total cells")
            snapshot = self.project.tile_snapshot(current)
            planes = [(layer, tuple(snapshot.tile(layer, x, y)
                                    for y in range(y1, y2+1) for x in range(x1, x2+1)))
                      for layer in layers]
            brush = LayerBrush.capture(width, height, planes, current.info, self.render_sheets)
            # Initially restrict structures to their exact source map; native
            # layer roles may differ even when another map uses the same atlas.
            self.tile_brush = brush
            self.layer_brush_source = (key, source_hash, current.ref.index_hash)
            self.saved_structure = None
            try:
                self.saved_structure = SavedStructure.capture("Unsaved", "General", brush,
                    self.layer_brush_source, self.project.source, current.info)
            except (OSError, ValueError, KeyError, IndexError):
                pass  # The session clipboard does not require chip metadata.
            self.saved_brush = None
            self.brush_metadata = None
            availability = "save available" if self.saved_structure is not None else "session only"
            self.brush_note.set(f"Structure: {width} × {height}, {len(layers)} layers ({availability})")
            self.activate_stamp()
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def capture_brush_metadata(self):
        self.saved_structure = None
        self.saved_brush = None
        self.brush_metadata = None
        try:
            self.brush_metadata = metadata_identity(self.project.source,self.tile_brush,self.current.info)
        except (OSError,ValueError,KeyError,IndexError):
            # Session clipboard remains available for inspection-only or
            # incomplete sources. Persistence needs complete metadata.
            pass

    def validate_saved_brush(self, entry, info):
        # Check both the displayed snapshot and newly read source graphics.
        # This catches external atlas replacement since map selection.
        entry.validate_destination(info,self.render_sheets,self.project.source)
        fresh_assets=AssetSource(raw_dir=str(self.project.source))
        fresh_sheets={slot:tileset_sheet(fresh_assets,info,slot)
                      for slot,_ in entry.brush.identities}
        entry.validate_destination(info,fresh_sheets,self.project.source)

    def save_current_brush(self):
        if not self.current or self.tile_brush is None:
            self.status.set("Copy a brush before saving it.")
            return
        if isinstance(self.tile_brush, LayerBrush):
            self.save_current_structure()
            return
        try:
            if self.brush_metadata is None:
                raise ValueError("Brush has no verified chip metadata; capture it again from complete assets")
            path = library_path(self.workspace_path,self.project.source)
            entries = load_library(path)
            name = simpledialog.askstring("Save brush","Brush name:",parent=self)
            if name is None:
                return
            category = simpledialog.askstring("Save brush","Category:",initialvalue="General",parent=self)
            if category is None:
                return
            entry = SavedBrush(name.strip(),category.strip(),self.tile_brush,self.brush_metadata)
            self.validate_saved_brush(entry,self.current.info)
            save_library(path,(*entries,entry),expected=entries)
            self.status.set(f"Saved brush: {entry.category} / {entry.name}")
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.error(exc)

    def structure_context(self, m):
        return m.ref.key, digest(m.raw), m.ref.index_hash

    def validate_saved_structure(self, entry, m, *, fresh=True):
        context = self.structure_context(m)
        if context != entry.context:
            if entry.context[0] == m.ref.key:
                raise ValueError("Original structure map snapshot changed")
            original = self.project.map(entry.context[0])
            validate_cross_map(entry, original, m)
        # Context substitution is local to this validation call; saved provenance
        # is never rewritten. Exact atlas and chip checks still apply.
        entry.validate_destination(entry.context, m.info, self.render_sheets,
                                   self.project.source, m.offsets)
        if fresh:
            assets = AssetSource(raw_dir=str(self.project.source))
            slots = {slot for _, plane in entry.brush.planes for slot, _ in plane.identities}
            sheets = {slot: tileset_sheet(assets, m.info, slot) for slot in slots}
            entry.validate_destination(entry.context, m.info, sheets, self.project.source, m.offsets)

    def save_current_structure(self):
        try:
            if self.saved_structure is None:
                raise ValueError("Structure has no verified chip metadata; capture it again from complete assets")
            m = self.project.map(self.current.ref.key)
            self.validate_saved_structure(self.saved_structure, m)
            path = structure_path(self.workspace_path, self.project.source)
            entries = load_structures(path)
            title = simpledialog.askstring("Save structure", "Structure name:", parent=self)
            if title is None:
                return
            category = simpledialog.askstring("Save structure", "Category:", initialvalue="General", parent=self)
            if category is None:
                return
            entry = SavedStructure(title.strip(), category.strip(), self.saved_structure.brush,
                                   self.saved_structure.context, self.saved_structure.metadata)
            save_structures(path, (*entries, entry), expected=entries)
            self.saved_structure = entry
            self.brush_note.set(f"Structure: {entry.category} / {entry.name}")
            self.status.set(f"Saved structure: {entry.category} / {entry.name}")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def choose_structure(self, entries, title):
        choices = {f"{e.category} / {e.name} [{e.brush.width}×{e.brush.height}, {len(e.brush.planes)} layers] #{i+1}": e
                   for i, e in enumerate(entries)}
        if not choices:
            self.status.set("Structure library is empty.")
            return None
        cache = {}
        def preview(entry):
            if entry not in cache:
                if not self.current:
                    raise ValueError("Open a compatible map to preview structures")
                self.validate_saved_structure(entry, self.current, fresh=False)
                cache[entry] = ImageTk.PhotoImage(
                    structure_thumbnail(entry.brush, self.current.info, self.render_sheets), master=self)
            return cache[entry]
        return choices.get(choose_label(self, title, choices, preview=preview))

    def open_structure_library(self):
        if not self.current:
            self.status.set("Open a destination map first.")
            return
        try:
            entries = load_structures(structure_path(self.workspace_path, self.project.source))
            entry = self.choose_structure(entries, "Choose saved structure — exact native compatibility required")
            if entry is None:
                return
            m = self.project.map(self.current.ref.key)
            self.validate_saved_structure(entry, m)
            destination = self.structure_context(m)
            if destination != entry.context and not messagebox.askyesno(
                    "Cross-map structure placement",
                    "Native layer layout and atlas metadata match. Only tile words will be copied; "
                    "events, runtime behavior and collision outcomes are not verified. "
                    "Enable stamping on this destination map?", parent=self):
                return
            self.tile_brush = entry.brush
            self.layer_brush_source = destination
            self.saved_structure = entry
            self.saved_brush = None
            self.brush_metadata = None
            self.brush_note.set(f"Structure: {entry.category} / {entry.name}")
            self.activate_stamp()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def manage_structure_library(self):
        actions = {"Rename / move structure": self.rename_saved_structure,
                   "Duplicate structure": self.duplicate_saved_structure,
                   "Delete structure": self.delete_saved_structure,
                   "Import structures": self.import_saved_structures,
                   "Export structures": self.export_saved_structures}
        action = choose_label(self, "Structure library management", actions)
        if action in actions:
            actions[action]()

    def edit_structure_label(self, *, duplicate=False):
        if not self.project:
            return
        try:
            path = structure_path(self.workspace_path, self.project.source)
            entries = load_structures(path)
            title = "Duplicate structure" if duplicate else "Rename or move structure"
            entry = self.choose_structure(entries, title)
            if entry is None:
                return
            name = simpledialog.askstring(title, "Structure name:",
                    initialvalue=entry.name[:95] + " copy" if duplicate else entry.name, parent=self)
            if name is None:
                return
            category = simpledialog.askstring(title, "Category:",
                    initialvalue=entry.category, parent=self)
            if category is None:
                return
            updated, replacement = relabel_structure(entries, entry, name.strip(), category.strip(),
                                                       duplicate=duplicate)
            if updated != entries:
                save_structures(path, updated, expected=entries)
            if not duplicate and self.saved_structure == entry:
                self.saved_structure = replacement
                self.brush_note.set(f"Structure: {replacement.category} / {replacement.name}")
            self.status.set(f"{'Duplicated' if duplicate else 'Renamed / moved'} structure: "
                            f"{replacement.category} / {replacement.name}")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def rename_saved_structure(self):
        self.edit_structure_label()

    def duplicate_saved_structure(self):
        self.edit_structure_label(duplicate=True)

    def import_saved_structures(self):
        if not self.project:
            self.status.set("Open a project or source first.")
            return
        try:
            path = structure_path(self.workspace_path, self.project.source)
            entries = load_structures(path)
            selected = filedialog.askopenfilename(parent=self, title="Import structure collection",
                filetypes=[("FFArchitect structures", "*.ffstructure"), ("JSON", "*.json")])
            if not selected:
                return
            merged, added, skipped = merge_structures(entries, read_structure_document(selected))
            if not added:
                self.status.set(f"No new structures to import ({skipped} identical).")
                return
            if messagebox.askyesno("Import structure collection",
                    f"Import {added} new structures and skip {skipped} identical entries?\n"
                    "Placement requires the original map snapshot and an exact compatible destination.", parent=self):
                save_structures(path, merged, expected=entries)
                self.status.set(f"Imported {added} structures; skipped {skipped} identical.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def export_saved_structures(self):
        if not self.project:
            self.status.set("Open a project or source first.")
            return
        try:
            entries = load_structures(structure_path(self.workspace_path, self.project.source))
            if not entries:
                self.status.set("Structure library is empty.")
                return
            scope = messagebox.askyesnocancel("Export structure collection",
                "Export the entire library?\nYes: all structures. No: choose one structure.", parent=self)
            if scope is None:
                return
            if not scope:
                entry = self.choose_structure(entries, "Choose structure to export")
                if entry is None:
                    return
                entries = (entry,)
            selected = filedialog.asksaveasfilename(parent=self, title="Export structures to a new file",
                defaultextension=".ffstructure", filetypes=[("FFArchitect structures", "*.ffstructure")])
            if not selected:
                return
            export_structures(selected, entries, source=self.project.source,
                              workspace=self.workspace_path)
            self.status.set(f"Exported {len(entries)} structures to a new file.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def delete_saved_structure(self):
        if not self.project:
            return
        try:
            path = structure_path(self.workspace_path, self.project.source)
            entries = load_structures(path)
            entry = self.choose_structure(entries, "Delete saved structure")
            if entry is not None and messagebox.askyesno(
                    "Delete saved structure", f"Delete {entry.category} / {entry.name} from the local library?",
                    parent=self):
                save_structures(path, tuple(e for e in entries if e != entry), expected=entries)
                self.status.set("Saved structure deleted. Active clipboard is unchanged.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def choose_saved_brush(self,entries,title):
        choices={f"{e.category} / {e.name} [{e.brush.width}×{e.brush.height}] #{i+1}":e
                 for i,e in enumerate(entries)}
        if not choices:
            self.status.set("Brush library is empty.")
            return None
        # Cache only for this modal picker. Preview uses the displayed
        # snapshot; activation and stamping still re-read native assets.
        cache = {}
        def preview(entry):
            if entry not in cache:
                if not self.current:
                    raise ValueError("Open a map to preview brushes")
                entry.validate_destination(self.current.info, self.render_sheets, self.project.source)
                cache[entry] = ImageTk.PhotoImage(
                    brush_thumbnail(entry.brush, self.current.info, self.render_sheets), master=self)
            return cache[entry]
        return choices.get(choose_label(self, title, choices, preview=preview))

    def edit_saved_brush_label(self, *, duplicate=False):
        if not self.project:
            return
        try:
            path = library_path(self.workspace_path, self.project.source)
            entries = load_library(path)
            title = "Duplicate brush" if duplicate else "Rename or move brush"
            entry = self.choose_saved_brush(entries, title)
            if entry is None:
                return
            name = simpledialog.askstring(title, "Brush name:",
                                          initialvalue=(entry.name[:95] + " copy" if duplicate else entry.name),
                                          parent=self)
            if name is None:
                return
            category = simpledialog.askstring(title, "Category:",
                                              initialvalue=entry.category, parent=self)
            if category is None:
                return
            updated, replacement = relabel_brush(entries, entry, name.strip(), category.strip(),
                                                  duplicate=duplicate)
            if updated != entries:
                save_library(path, updated, expected=entries)
            if not duplicate and self.saved_brush == entry:
                self.saved_brush = replacement
                self.brush_note.set(f"Saved: {replacement.category} / {replacement.name} "
                                    f"({replacement.brush.width} × {replacement.brush.height})")
            self.status.set(f"{'Duplicated' if duplicate else 'Renamed / moved'} brush: "
                            f"{replacement.category} / {replacement.name}")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def rename_saved_brush(self):
        self.edit_saved_brush_label()

    def duplicate_saved_brush(self):
        self.edit_saved_brush_label(duplicate=True)

    def import_saved_brushes(self):
        if not self.project:
            self.status.set("Open a project or source first.")
            return
        try:
            path = library_path(self.workspace_path, self.project.source)
            entries = load_library(path)
            selected = filedialog.askopenfilename(parent=self, title="Import brush collection",
                filetypes=[("FFArchitect brushes", "*.ffbrush"), ("JSON", "*.json")])
            if not selected:
                return
            incoming = read_brush_document(selected)
            merged, added, skipped = merge_brushes(entries, incoming)
            if not added:
                self.status.set(f"No new brushes to import ({skipped} identical).")
                return
            if messagebox.askyesno("Import brush collection",
                    f"Import {added} new brushes and skip {skipped} identical entries?\n"
                    "Compatibility is checked when activating each brush.", parent=self):
                save_library(path, merged, expected=entries)
                self.status.set(f"Imported {added} brushes; skipped {skipped} identical.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def export_saved_brushes(self):
        if not self.project:
            self.status.set("Open a project or source first.")
            return
        try:
            entries = load_library(library_path(self.workspace_path, self.project.source))
            if not entries:
                self.status.set("Brush library is empty.")
                return
            scope = messagebox.askyesnocancel("Export brush collection",
                "Export the entire library?\nYes: all brushes. No: choose one brush.",
                parent=self)
            if scope is None:
                return
            if not scope:
                entry = self.choose_saved_brush(entries, "Choose brush to export")
                if entry is None:
                    return
                entries = (entry,)
            selected = filedialog.asksaveasfilename(parent=self, title="Export brushes to a new file",
                defaultextension=".ffbrush", filetypes=[("FFArchitect brushes", "*.ffbrush")])
            if not selected:
                return
            export_brushes(selected, entries, source=self.project.source,
                           workspace=self.workspace_path)
            self.status.set(f"Exported {len(entries)} brushes to a new file.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def open_brush_library(self):
        if not self.current:
            self.status.set("Open a destination map first.")
            return
        try:
            entries=load_library(library_path(self.workspace_path,self.project.source))
            entry=self.choose_saved_brush(entries,"Choose saved brush — exact compatibility required")
            if entry is None:
                return
            self.validate_saved_brush(entry,self.current.info)
            self.tile_brush=entry.brush
            self.layer_brush_source = None
            self.saved_structure = None
            self.brush_metadata=entry.metadata
            self.saved_brush=entry
            self.brush_note.set(f"Saved: {entry.category} / {entry.name} ({entry.brush.width} × {entry.brush.height})")
            self.activate_stamp()
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.error(exc)

    def delete_saved_brush(self):
        if not self.project:
            return
        try:
            path=library_path(self.workspace_path,self.project.source)
            entries=load_library(path)
            entry=self.choose_saved_brush(entries,"Delete saved brush")
            if entry is not None and messagebox.askyesno("Delete saved brush",
                    f"Delete {entry.category} / {entry.name} from the local library?",parent=self):
                save_library(path,tuple(e for e in entries if e!=entry),expected=entries)
                self.status.set("Saved brush deleted. Active clipboard is unchanged.")
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.error(exc)

    def activate_stamp(self):
        if self.tabs.select() != str(self.palette_tab):
            return
        if self.tile_brush is None:
            self.status.set("Copy a tile selection before activating Stamp.")
            return
        self.clear_tile_selection()
        self.tile_tool.set("Stamp")
        self.status.set("Stamp active — click a destination top-left tile.")

    def stamp_tiles(self, event):
        if not self.can_paint_layer():
            return
        if self.tile_brush is None:
            self.status.set("Copy a tile selection first.")
            return
        x, y = self.coords(event)
        try:
            layer = int(self.layer.get())
            key = self.current.ref.key
            fresh = self.project.map(key)
            if digest(fresh.raw) != digest(self.current.raw) or fresh.ref.index_hash != self.current.ref.index_hash:
                raise ValueError("Source map changed; select it again")
            if isinstance(self.tile_brush, LayerBrush):
                if self.layer_brush_source != (key, digest(fresh.raw), fresh.ref.index_hash):
                    raise ValueError("Multilayer clipboard is restricted to its original map snapshot")
                if self.saved_structure is not None:
                    self.validate_saved_structure(self.saved_structure, fresh)
                fresh_assets = AssetSource(raw_dir=str(self.project.source))
                slots = {slot for _, plane in self.tile_brush.planes for slot, _ in plane.identities}
                fresh_sheets = {slot: tileset_sheet(fresh_assets, fresh.info, slot) for slot in slots}
                options = dict(mirror_x=self.brush_mirror_x.get(), mirror_y=self.brush_mirror_y.get(),
                               skip_empty=self.brush_skip_empty.get())
                changes = self.tile_brush.changes(x, y, fresh.info, self.render_sheets,
                                                   fresh.offsets, self.layer_visible, **options)
                self.tile_brush.changes(x, y, fresh.info, fresh_sheets, fresh.offsets,
                                        self.layer_visible, **options)
                applied = self.project.paint_layers(key, changes, expected_hash=digest(fresh.raw),
                                                    expected_index_hash=fresh.ref.index_hash)
                if not applied:
                    self.status.set("Structure stamp made no changes.")
                    return
                self.remember(("multilayer stamp", key, (digest(fresh.raw), fresh.ref.index_hash), applied, None))
                self.clear_tile_selection()
                self.render_map()
                self.status.set(f"Stamped {len(applied)} cells across layers; one undo step.")
                return
            if self.saved_brush is not None:
                self.validate_saved_brush(self.saved_brush,fresh.info)
            changes = self.tile_brush.changes(x, y, fresh.info, self.render_sheets,
                                               mirror_x=self.brush_mirror_x.get(),
                                               mirror_y=self.brush_mirror_y.get(),
                                               skip_empty=self.brush_skip_empty.get())
            applied = self.project.paint_many(key, layer, changes, expected_hash=digest(fresh.raw))
            if not applied:
                self.status.set("Stamp made no changes.")
                return
            self.remember(("rectangle", key, (layer,), applied, None))
            self.clear_tile_selection()
            self.render_map()
            self.status.set(f"Stamped {len(applied)} changed tiles; one undo step.")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def escape_rectangle(self, _event=None):
        if self.palette_drag is not None:
            self.cancel_palette_drag()
            self.status.set("Palette brush selection cancelled.")
            return "break"
        if self.rectangle_start:
            self.cancel_rectangle()
            self.status.set("Rectangle cancelled.")
            return "break"
        if self.tile_selection is not None:
            self.clear_tile_selection()
            self.status.set("Tile selection cleared.")
            return "break"

    def change_tab(self, _event=None):
        self.cancel_rectangle()
        self.cancel_palette_drag()
        self.canvas.delete("stamp-footprint")
        self.clear_tile_selection()
        self.draw_event_markers()
        self.update_target_info()
        if self.tabs.select() == str(self.event_tab):
            self.layer_mode.set("event")
        elif self.layer_mode.get() == "event":
            self.layer_mode.set("upper" if self.layer.get() not in ("", "0") else "lower")

    def canvas_pick(self, event):
        if self.tabs.select() == str(self.palette_tab):
            self.pick(event)
        elif self.current and self.event_list.curselection():
            x, y = self.coords(event)
            if 0 <= x < min(256, self.current.info["w"]) and 0 <= y < min(256, self.current.info["h"]):
                self.event_x.set(str(x))
                self.event_y.set(str(y))
                self.status.set(f"Draft event position {x}, {y}; choose Move event to apply.")

    def find_event(self):
        if not self.events:
            return
        choices = {f"{self.event_list.get(i)} [entry {i}]": i for i in range(len(self.events))}
        label = choose_label(self, "Find map event", choices)
        if label is not None:
            self.event_list.selection_clear(0, "end")
            self.event_list.selection_set(choices[label])
            self.event_list.see(choices[label])
            self.show_event()
            if self.shown_event_index == choices[label]:
                self.locate_event()

    def locate_event(self):
        if not self.current or not self.event_list.curselection():
            return
        h = self.events[self.event_list.curselection()[0]]["header"]
        width = self.current.info["w"] * self.tile_px
        height = self.current.info["h"] * self.tile_px
        x = (h[2] + max(1, h[4]) / 2) * self.tile_px
        y = (h[3] + max(1, h[5]) / 2) * self.tile_px
        self.canvas.xview_moveto(max(0, (x - self.canvas.winfo_width() / 2) / width))
        self.canvas.yview_moveto(max(0, (y - self.canvas.winfo_height() / 2) / height))

    def draw_event_markers(self):
        self.canvas.delete("event-marker")
        self.canvas.delete("event-highlight")
        self.canvas.delete("event-sprite")
        self.event_photos = []
        if not self.current or self.tabs.select() != str(self.event_tab):
            self.event_sprite_note.set("")
            return
        if self.show_event_sprites.get():
            actor_count = sum(event["type"] == 0 for event in self.events)
            for event in self.events:
                try:
                    image, description = self.graphics.event(event)
                    if not description.startswith("Representative frame:"):
                        continue
                    (x, y), size = event_frame_geometry(image, event["header"], self.tile_px)
                    image = image.resize(size, Image.Resampling.NEAREST)
                    photo = ImageTk.PhotoImage(image, master=self.canvas)
                    self.event_photos.append(photo)
                    self.canvas.create_image(x, y, image=photo, anchor="nw", tags="event-sprite")
                except (OSError, ValueError, KeyError, IndexError):
                    continue
            self.event_sprite_note.set(
                f"Representative sprites: {len(self.event_photos)}/{actor_count} character events. "
                "Conditions and script effects are not simulated.")
        else:
            self.event_sprite_note.set("Actor graphics hidden.")
        for event in self.events:
            h = event["header"]
            x, y = h[2] * self.tile_px, h[3] * self.tile_px
            self.canvas.create_rectangle(x, y, x + max(1, h[4]) * self.tile_px, y + max(1, h[5]) * self.tile_px,
                                         outline="#44ccff", tags="event-marker")
        if self.event_list.curselection():
            self.show_event()

    def remember(self, action):
        self.undo_stack.append(action)
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = (self.project.edits != self.saved_edits
                      or self.project.database_edits != self.saved_database_edits
                      or self.project.message_edits != self.saved_message_edits
                      or self.project.annotations != self.saved_annotations)
        self.built = None
        self.update_title()

    def apply_history(self, stack, other, reverse):
        if not self.project or not stack:
            return
        kind, key, location, old, new = stack[-1]
        value = old if reverse else new
        try:
            if kind == "tile":
                self.project.paint(key, *location, value)
            elif kind == "multilayer stamp":
                self.project.paint_layers(key, ((layer, x, y, before if reverse else after)
                                               for layer, x, y, before, after in old),
                                          expected_hash=location[0], expected_index_hash=location[1],
                                          expected_current={(layer, x, y): after if reverse else before
                                                            for layer, x, y, before, after in old})
            elif kind in ("fill", "rectangle"):
                self.project.paint_many(key, location[0],
                                        ((x, y, before if reverse else after) for x, y, before, after in old))
            elif kind == "event":
                self.project.move_event(key, location[0], *value)
            elif kind == "trigger":
                self.project.set_trigger(key, location[0], value)
            elif kind == "command sequence":
                self.project.set_commands(key, location[0],
                    ((index, before if reverse else after, after if reverse else before)
                     for index, before, after in old), expected_hash=location[1], expected_index_hash=location[2])
            elif kind == "command":
                self.project.set_command(key, location[0], location[1], value, expected_hash=location[2],
                                         expected_current=new if reverse else old)
            elif kind == "sprite":
                self.project.set_event_sprite(key, location[0], *value, expected_hash=location[1],
                                              expected_current=new if reverse else old)
            elif kind == "appearance":
                self.project.set_appearance(key, location[0], value, expected_hash=location[1],
                                            expected_current=new if reverse else old)
            elif kind == "movement":
                self.project.set_movement(key, location[0], value, expected_hash=location[1],
                                          expected_current=new if reverse else old)
            elif kind == "database":
                self.project.set_database_values(key, location[0], value,
                                                 expected_current=new if reverse else old, expected_hash=location[1])
            elif kind == "message":
                self.project.set_message(key, location[0], value, expected_hash=location[1],
                                         expected_current=new if reverse else old)
            elif kind == "annotation":
                if annotation_entry(self.project, key) != (new if reverse else old):
                    raise ValueError("Annotation changed since this history entry")
                self.project.set_annotation(key, value)
            else:
                raise ValueError(f"Unknown history action: {kind}")
            stack.pop()
            other.append((kind, key, location, old, new))
            self.dirty = (self.project.edits != self.saved_edits
                          or self.project.database_edits != self.saved_database_edits
                          or self.project.message_edits != self.saved_message_edits
                          or self.project.annotations != self.saved_annotations)
            self.built = None
            self.update_title()
            if self.current and self.current.ref.key == key:
                selection = self.event_list.curselection()
                selected = selection[0] if selection else None
                self.render_map()
                self.load_events(selected)
            if kind == "annotation":
                self.refresh_annotations()
            if kind == "database" and self.database_window and self.database_window.winfo_exists():
                self.database_window.show_row(key)
            self.status.set(f"{'Undid' if reverse else 'Redid'} {kind} edit on {key}")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def undo(self):
        self.apply_history(self.undo_stack, self.redo_stack, True)

    def redo(self):
        self.apply_history(self.redo_stack, self.undo_stack, False)

    def open_chip_inspector(self, word=None, cell=None):
        if not self.current:
            return
        try:
            if word is None:
                word = self.selected_word()
            inspection = inspect_chip(self, word, cell)
            # Read-only: non-modal, and a new inspection replaces the previous window.
            self.keep_tool_window("chip", ChipInspector(self, inspection, self.render_sheets.get(inspection.slot),
                                                        self.assets.get("field_constant.dat")))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def inspect_map_cell(self, event):
        if not self.current or not self.layer.get():
            return
        x,y = self.coords(event)
        if not (0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"]):
            return
        try:
            layer = int(self.layer.get())
            word = self.project.effective_tile(self.current, layer, x, y)
            self.open_chip_inspector(word, (layer,x,y))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def selected_word(self):
        slot = int(self.slot.get())
        tile = (slot << 8) | self.selected_tile
        if tile:
            sheet = self.render_sheets.get(slot)
            if sheet is None:
                raise ValueError(f"Map has no tileset in slot {slot}")
            atlas, size = sheet
            cols = atlas.width // size
            if (self.selected_tile // cols + 1) * size > atlas.height:
                raise ValueError("Selected tile is outside the tileset image")
        return tile

    def paint(self, event):
        if not self.can_paint_layer():
            return
        x, y = self.coords(event)
        if not (0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"]):
            return
        try:
            tile = self.selected_word()
            layer = int(self.layer.get())
            old = self.project.effective_tile(self.current, layer, x, y)
            if old == tile:
                return
            self.project.paint(self.current.ref.key, layer, x, y, tile)
            self.remember(("tile", self.current.ref.key, (layer, x, y), old, tile))
            self.redraw_cell(x, y)
            self.status.set(f"Edited {self.current.ref.key} layer {self.layer.get()} at {x},{y}")
        except (OSError, ValueError) as exc:
            self.error(exc)

    def fill(self, event):
        if not self.can_paint_layer():
            return
        x, y = self.coords(event)
        if not (0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"]):
            return
        try:
            layer = int(self.layer.get())
            changes = self.project.fill(self.current.ref.key, layer, x, y, self.selected_word(),
                                        expected_hash=digest(self.current.raw))
            if not changes:
                self.status.set("Fill made no changes.")
                return
            self.remember(("fill", self.current.ref.key, (layer,), changes, None))
            self.render_map()
            self.status.set(f"Filled {len(changes)} tiles on {self.current.ref.key}, layer {layer}")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def pick(self, event):
        if not self.current or not self.layer.get():
            return
        try:
            x, y = self.coords(event)
            word = self.project.effective_tile(self.current, int(self.layer.get()), x, y)
            if word >> 8 not in (0, 1):
                raise ValueError("This tile uses an unsupported slot")
            self.slot.set(str(word >> 8))
            self.selected_tile = word & 255
            self.tile_number.set(str(self.selected_tile))
            self.show_palette()
        except ValueError as exc:
            self.error(exc)

    def event_form_draft(self):
        index = self.shown_event_index
        if self.current is None or index is None or not 0 <= index < len(self.events):
            return False
        event = self.events[index]
        return (self.event_x.get() != str(event["header"][2])
                or self.event_y.get() != str(event["header"][3])
                or self.trigger_values.get(self.trigger_choice.get()) != event["boot"])

    def refresh_events(self):
        self.load_events(self.shown_event_index)

    def load_events(self, selected=None, preserve_position=True, preserve_trigger=True):
        draft_position = draft_trigger = None
        if selected is not None and selected == self.shown_event_index and selected < len(self.events):
            event = self.events[selected]
            position = (self.event_x.get(), self.event_y.get())
            if preserve_position and position != (str(event["header"][2]), str(event["header"][3])):
                draft_position = position
            if preserve_trigger and self.trigger_values.get(self.trigger_choice.get()) != event["boot"]:
                draft_trigger = self.trigger_choice.get()
        self.event_list.delete(0, "end")
        self.shown_event_index = None
        self.canvas.delete("event-highlight")
        self.event_x.set("")
        self.event_y.set("")
        self.trigger_choice.set("")
        self.trigger_combo.configure(values=())
        self.event_preview.configure(image="")
        self.event_preview.image = None
        self.event_preview_text.set("Select an event.")
        result = parse_android_event_pack(self.project.effective_events(self.current))
        self.events = result["events"]
        self.set_text(self.event_text, f"Event parse error: {result['parse_error']}" if result["parse_error"] else "")
        for index, event in enumerate(self.events):
            name = TRIGGER_LABELS.get(event["boot"], "Unrecognized trigger")
            self.event_list.insert("end", f"{event_label(self, index)} — {name}")
        if selected is not None and selected < len(self.events):
            self.event_list.selection_set(selected)
        self.draw_event_markers()
        window = self.tool_window("event")
        if window is not None:
            window.refresh()
        if selected is not None and selected < len(self.events):
            self.show_event()
            if draft_position is not None:
                self.event_x.set(draft_position[0])
                self.event_y.set(draft_position[1])
            if draft_trigger is not None:
                self.trigger_choice.set(draft_trigger)

    def show_event(self, _event=None):
        if not self.event_list.curselection():
            self.event_preview.configure(image="")
            self.event_preview.image = None
            self.event_preview_text.set("Select an event.")
            return
        index = self.event_list.curselection()[0]
        if index != self.shown_event_index and self.event_form_draft():
            if not messagebox.askyesno("Unapplied event properties",
                                       "Discard unapplied event properties and select another event?", parent=self):
                self.event_list.selection_clear(0, "end")
                self.event_list.selection_set(self.shown_event_index)
                return
        same_event = index == self.shown_event_index
        self.shown_event_index = index
        event = self.events[index]
        try:
            image, description = self.graphics.event(event)
            photo = ImageTk.PhotoImage(fit_image(image, 96, 96), master=self.event_preview)
            self.event_preview.configure(image=photo)
            self.event_preview.image = photo
            self.event_preview_text.set(description)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.event_preview.configure(image="")
            self.event_preview.image = None
            self.event_preview_text.set(f"No preview: {exc}")
        h = event["header"]
        if not same_event:
            self.event_x.set(str(h[2]))
            self.event_y.set(str(h[3]))
        self.trigger_values = {f"{number}: {label}": number for number, label in TRIGGER_LABELS.items()}
        if event["boot"] not in TRIGGER_LABELS:
            self.trigger_values[f"{event['boot']}: Unrecognized original (preserved)"] = event["boot"]
        self.trigger_combo.configure(values=tuple(self.trigger_values))
        if not same_event:
            self.trigger_choice.set(next(label for label, number in self.trigger_values.items() if number == event["boot"]))
        self.canvas.delete("event-highlight")
        if self.tabs.select() == str(self.event_tab):
            x, y = h[2] * self.tile_px, h[3] * self.tile_px
            self.canvas.create_rectangle(x, y, x + max(1, h[4]) * self.tile_px, y + max(1, h[5]) * self.tile_px,
                                         outline="#ffff00", width=2, tags="event-highlight")
            ax = (h[2] + h[0x39] + 0.5) * self.tile_px
            ay = (h[3] + h[0x3a] + 0.5) * self.tile_px
            self.canvas.create_oval(ax - 3, ay - 3, ax + 3, ay + 3, fill="#ff5555", tags="event-highlight")
        text = (f"ID: {event['event_id']}\nPosition: {h[2]}, {h[3]}\n"
                f"Rectangle: {h[4]} x {h[5]}\nType: {event['type']}\n"
                f"Trigger: {event['boot']} - {TRIGGER_LABELS.get(event['boot'], 'unrecognized')}\n"
                f"Sprite: {event['chara_img']}/{event['chara_var']}\n"
                f"Appearance bytes: {h[9:40].hex(' ')}\n\n")
        for i, script in enumerate(event["scripts"]):
            packet = disassemble_script_block(script, version="android") if script else "(empty)"
            text += f"{i}: {packet}\n"
        self.set_text(self.event_text, text)

    def move_event(self):
        if not self.current or not self.event_list.curselection():
            return
        index = self.event_list.curselection()[0]
        header = self.events[index]["header"]
        old = (header[2], header[3])
        try:
            new = (int(self.event_x.get()), int(self.event_y.get()))
            if new == old:
                return
            self.project.move_event(self.current.ref.key, index, *new)
            self.remember(("event", self.current.ref.key, (index,), old, new))
            self.load_events(index, preserve_position=False)
            self.status.set(f"Moved event {self.events[index]['event_id']} to {new[0]},{new[1]}")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def open_event_window(self, index=None):
        """RPG Maker-style event window for the selected (or given) event; one at a time."""
        if index is None:
            if not self.current or not self.event_list.curselection():
                return None
            index = self.event_list.curselection()[0]
        window = self.tool_window("event")
        if window is not None and window.key == self.current.ref.key and window.event_index == index:
            window.refresh()
            return self.raise_tool_window("event") or window
        return self.keep_tool_window("event", EventWindow(self, index))

    def open_commands(self):
        if self.current and self.event_list.curselection():
            CommandDialog(self, self.event_list.curselection()[0])

    def open_sprite(self):
        if not self.current or not self.event_list.curselection():
            return
        index = self.event_list.curselection()[0]
        if self.events[index]["type"] != 0:
            self.error(ValueError("Only character events have a sprite"))
            return
        SpriteDialog(self, index)

    def apply_trigger(self):
        if not self.current or not self.event_list.curselection():
            return
        index = self.event_list.curselection()[0]
        old = self.events[index]["boot"]
        try:
            if self.trigger_choice.get() not in self.trigger_values:
                raise ValueError("Choose a supported trigger")
            new = self.trigger_values[self.trigger_choice.get()]
            if new == old:
                return
            self.project.set_trigger(self.current.ref.key, index, new)
            self.remember(("trigger", self.current.ref.key, (index,), old, new))
            self.load_events(index, preserve_trigger=False)
            self.status.set(f"Changed event {self.events[index]['event_id']} trigger to {new}")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def open_database(self, section=None):
        if not self.project:
            messagebox.showinfo("FFArchitect", "Open an extracted folder or project first.", parent=self)
            return
        if self.database_window is None or not self.database_window.winfo_exists():
            self.database_window = DatabaseBrowser(self)
        else:
            self.database_window.lift()
            self.database_window.focus_force()
        if section is not None:
            self.database_window.select_section(section)

    def show_dialogue_coverage(self, readable, issues):
        self.status.set(f"Dialogue search: {readable}/16 banks readable; {len(issues)} coverage warnings.")
        if issues:
            # Show partial coverage explicitly, including the actual omitted banks.
            messagebox.showwarning("Dialogue search coverage",
                                   f"{readable}/16 banks readable. Some records may be missing.\n\n"
                                   + "\n".join(issues), parent=self)

    def open_dialogue_search(self):
        if not self.project:
            return
        try:
            project = self.project
            selected, readable, issues = search_dialogue(self, project)
            self.show_dialogue_coverage(readable, issues)
            if selected is not None and self.project is project:
                MessageDialog(self, *selected)
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    WELCOME_STEPS = (
        "Open the folder you extracted from the game's main.obb (the raw files). "
        "FFArchitect fingerprints it: the Android 1.1.9 and 1.2.0 cores enable in-place editing; "
        "any other folder opens read-only.",
        "Targets: retail-1.1.9 and retail-1.2.0 allow length-preserving edits the original game "
        "can load; FFSeraph will allow structural creation (planned); inspect is read-only. "
        "The status bar shows the active target and the evidence behind the current tool.",
        "Your files are never modified. Edits live in an FFArchitect project file, and builds "
        "write a new folder (or a new main.obb) at a location you choose.",
    )

    def show_welcome(self):
        """Start panel on the empty map canvas (shown whenever no project is open)."""
        if self.project is not None or self.welcome_frame is not None:
            return
        frame = ttk.Frame(self.canvas, padding=16)
        from tkinter import font as tkfont
        heading = tkfont.nametofont("TkDefaultFont").copy()
        heading.configure(size=max(12, abs(int(heading.cget("size"))) + 4), weight="bold")
        self.welcome_font = heading
        ttk.Label(frame, text="Welcome to FFArchitect", font=heading).pack(anchor="w")
        for number, text in enumerate(self.WELCOME_STEPS, 1):
            ttk.Label(frame, text=f"{number}. {text}", wraplength=520, justify="left").pack(anchor="w", pady=4)
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(buttons, text="Open extracted Android folder...", command=self.open_folder).pack(side="left")
        ttk.Button(buttons, text="Open project...", command=self.open_project).pack(side="left", padx=8)
        self.welcome_frame = frame
        self.canvas.create_window(16, 16, window=frame, anchor="nw", tags="welcome")

    def hide_welcome(self):
        if self.welcome_frame is not None:
            self.canvas.delete("welcome")
            self.welcome_frame.destroy()
            self.welcome_frame = None

    def log_source(self, project):
        """Record the release detection and resulting target in the Output panel."""
        android = project.android
        if android.writable:
            self.output.add("info", f"Source matched {android.release_id}: target {self.active_target_for(android)}, "
                                    "in-place editing of fixed fields")
        else:
            self.output.add("warning", f"Source not recognised as a supported Android release "
                                       f"({android.reason}); inspect only")

    @staticmethod
    def active_target_for(android):
        release = getattr(android, "release_id", None) or ""
        if not getattr(android, "writable", False):
            return "inspect"
        return "retail-1.2.0" if "1.2.0" in release else "retail-1.1.9" if "1.1.9" in release else "inspect"

    def tool_window(self, key):
        """The open single-instance tool window for ``key``, or None."""
        window = self.tool_windows.get(key)
        try:
            return window if window is not None and window.winfo_exists() else None
        except tk.TclError:
            return None

    def keep_tool_window(self, key, window):
        """Register ``window`` as the one ``key`` window, closing a previous read-only one."""
        previous = self.tool_window(key)
        if previous is not None and previous is not window:
            previous.destroy()
        self.tool_windows[key] = window
        return window

    def raise_tool_window(self, key):
        window = self.tool_window(key)
        if window is None:
            return None
        window.deiconify()
        window.lift()
        window.focus_force()
        return window

    def open_messages(self):
        if not self.project:
            messagebox.showinfo("FFArchitect", "Open an extracted folder or project first.", parent=self)
            return
        # One message editor from the toolbar/menu; links from commands may open more.
        if self.raise_tool_window("messages") is not None:
            return
        self.keep_tool_window("messages", MessageDialog(self, self.current.ref.group if self.current else 0))

    def open_appearance(self):
        if self.current and self.event_list.curselection():
            AppearanceDialog(self, self.event_list.curselection()[0])

    def open_movement(self):
        if not self.current or not self.event_list.curselection():
            return
        index = self.event_list.curselection()[0]
        if self.events[index]["type"] != 0:
            self.error(ValueError("Only character events have movement settings"))
            return
        MovementDialog(self, index)

    def check_all_maps(self):
        self.check_edits(all_maps=True)

    def compare_android_assets(self):
        if not self.project:
            messagebox.showinfo("Compare Android assets", "Open an extracted folder or project first.", parent=self)
            return
        path = filedialog.askdirectory(parent=self, title="Select another extracted Android asset folder")
        if not path:
            return
        try:
            results = compare_android_sources(self.project.source, Path(path))
            window = self.keep_tool_window("asset-compare", tk.Toplevel(self))
            window.title("Android asset fingerprint comparison")
            window.geometry("760x500")
            ttk.Label(window, text="Compares map indexes, map packs, boot data and story/system messages by "
                      "SHA-256. Matching files do not establish an Android release or runtime compatibility.",
                      wraplength=720).pack(anchor="w", padx=8, pady=8)
            frame = ttk.Frame(window)
            frame.pack(fill="both", expand=True, padx=8, pady=8)
            text = tk.Text(frame, wrap="word")
            scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            text.pack(fill="both", expand=True)
            counts = {status: sum(item.status == status for item in results)
                      for status in ("identical", "different", "missing-left", "missing-right")}
            summary = ", ".join(f"{key}: {value}" for key, value in counts.items())
            details = "\n".join(
                f"{item.category} {item.asset}: {item.status}\n"
                f"  current: {item.left_sha256 or 'missing'}\n"
                f"  other: {item.right_sha256 or 'missing'}"
                for item in sorted(results, key=lambda item: (item.status == "identical", item.asset)))
            self.set_text(text, f"{summary}\n\n{details}")
        except (OSError, ValueError) as exc:
            self.error(exc)

    def check_edits(self, all_maps=False):
        scope = "all indexed maps" if all_maps else "edited maps"
        if not self.project:
            messagebox.showinfo("Map diagnostics", "Open a project first.", parent=self)
            return
        try:
            findings = all_map_findings(self.project) if all_maps else edited_map_findings(self.project)
            window = self.keep_tool_window("diagnostics", tk.Toplevel(self))
            window.title("All-map diagnostics" if all_maps else "Edited map diagnostics")
            window.geometry("720x450")
            ttk.Label(window, text=f"Known command hazards and selected FFSeraph differences in {scope}. "
                      "Only applied edits are included. This is not a full compatibility check.",
                      wraplength=680).pack(anchor="w", padx=8, pady=8)
            finding_frame = ttk.Frame(window)
            finding_frame.pack(fill="x", padx=8)
            choices = tk.Listbox(finding_frame, height=6, exportselection=False)
            finding_scroll = ttk.Scrollbar(finding_frame, orient="vertical", command=choices.yview)
            choices.configure(yscrollcommand=finding_scroll.set)
            finding_scroll.pack(side="right", fill="y")
            choices.pack(side="left", fill="x", expand=True)
            for f in findings:
                location = "appearance" if f["block_index"] is None else f"block {f['block_index']}"
                choices.insert("end", f"{f['map']} / event {f['event_id']} (index {f['event_index']}) / "
                               f"{location} — {f['code']}")
            report_project = self.project

            def open_selected(_event=None):
                selected = choices.curselection()
                if selected:
                    self.open_finding(report_project, findings[selected[0]])

            choices.bind("<Double-Button-1>", open_selected)
            ttk.Button(window, text="Go to selected finding", command=open_selected).pack(anchor="w", padx=8, pady=4)
            frame = ttk.Frame(window)
            frame.pack(fill="both", expand=True, padx=8, pady=8)
            text = tk.Text(frame, wrap="word")
            scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            text.pack(fill="both", expand=True)
            result = "\n\n".join(
                f"Map {f['map']}, event {f['event_id']} (index {f['event_index']}), "
                f"{'appearance' if f['block_index'] is None else 'block ' + str(f['block_index'])}"
                f" — {f['origin']}\n{f['message']}"
                for f in findings) or f"No known hazards found in {scope}."
            self.set_text(text, result)
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def open_finding(self, report_project, finding):
        try:
            if self.project is not report_project:
                raise ValueError("The project changed since this report was generated. Run the check again.")
            if finding not in map_findings(self.project, finding["map"]):
                raise ValueError("This finding is no longer current. Run the check again.")
            self.open_map_location(finding["map"], finding["event_index"], finding["block_index"],
                                   stale="Run the check again.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    def open_map_location(self, key, event_index=None, block=None, cells=None, stale="Refresh and try again."):
        """Open a map, then an event/command block or a highlighted cell rectangle.

        Returns False if the user keeps an unapplied draft. Raises ValueError if
        the target no longer exists.
        """
        draft = self.rectangle_start is not None or self.event_form_draft()
        if draft and not messagebox.askyesno(
                "Unapplied map or event changes",
                "Discard unapplied event properties or the in-progress rectangle and navigate?", parent=self):
            return False
        if key not in self.map_keys:
            self.filter.set("")
            self.favorites_only.set(False)
            self.fill_maps()
        if key not in self.map_keys:
            raise ValueError(f"Map {key} is not available. {stale}")
        row = self.map_keys.index(key)
        self.maps.selection_clear(0, "end")
        self.maps.selection_set(row)
        self.maps.see(row)
        self.select_map(discard_confirmed=True)
        if not self.current or self.current.ref.key != key:
            return False
        if cells is not None:
            self.highlight_cells(*cells)
        if event_index is None:
            return True
        if not 0 <= event_index < len(self.events):
            raise ValueError(f"The event is no longer available. {stale}")
        self.tabs.select(self.event_tab)
        self.event_list.selection_clear(0, "end")
        self.event_list.selection_set(event_index)
        self.event_list.see(event_index)
        self.show_event()
        if block is not None:
            if not 0 <= block < len(self.events[event_index]["scripts"]):
                raise ValueError(f"The command is no longer available. {stale}")
            dialog = CommandDialog(self, event_index)
            dialog.blocks.selection_set(block)
            dialog.blocks.see(block)
            dialog.show_block()
        return True

    def highlight_cells(self, x, y, w, h):
        """Outline and centre a map cell rectangle (cleared by the next render)."""
        if not self.current:
            return
        px = self.tile_px
        w, h = max(1, w), max(1, h)
        self.canvas.delete("location-highlight")
        self.canvas.create_rectangle(x * px, y * px, (x + w) * px, (y + h) * px, outline="#ffdb80",
                                     width=3, dash=(6, 3), tags="location-highlight")
        width, height = self.current.info["w"] * px, self.current.info["h"] * px
        self.canvas.xview_moveto(max(0, ((x + w / 2) * px - self.canvas.winfo_width() / 2) / width))
        self.canvas.yview_moveto(max(0, ((y + h / 2) * px - self.canvas.winfo_height() / 2) / height))

    def open_formation_reference(self, report_project, ref):
        """Navigate to a scanned formation reference after re-checking it."""
        from .games.ffd.encounter_references import AREA, area_references, command_references
        from .games.ffd.event_ir import decode_event_map
        if self.project is not report_project:
            raise ValueError("The project changed since the scan. Scan maps again.")
        m = self.project.map(ref.map_key)
        if ref.kind == AREA:
            current = area_references(ref.map_key, m.ref.group, m.info)
        else:
            current = command_references(ref.map_key, m.ref.group,
                                         decode_event_map(self.project.effective_events(m)))
        if ref not in current:
            raise ValueError("This reference is no longer current. Scan maps again.")
        if ref.kind == AREA:
            x1, y1, x2, y2 = ref.cells
            opened = self.open_map_location(ref.map_key, cells=(x1, y1, x2 - x1 + 1, y2 - y1 + 1),
                                            stale="Scan maps again.")
        else:
            opened = self.open_map_location(ref.map_key, ref.event, ref.block, stale="Scan maps again.")
        if opened:
            self.lift()

    def build(self):
        if not self.project:
            return
        if self.event_form_draft():
            messagebox.showinfo("Unapplied event properties", "Apply or discard event property edits before building.",
                                parent=self)
            return
        if not self.project.android.writable:
            self.error(ValueError(self.project.android.reason))
            return
        if any(window.winfo_exists() and window.has_draft() for window in self.message_windows):
            messagebox.showinfo("Unapplied message", "Apply or discard message edits before building.", parent=self)
            return
        if any(window.winfo_exists() and window.project is self.project and window.has_draft()
               for window in self.command_windows):
            messagebox.showinfo("Unapplied command", "Apply or discard command edits before building.", parent=self)
            return
        if any(window.winfo_exists() and window.project is self.project and window.has_draft()
               for window in self.database_edit_windows):
            messagebox.showinfo("Unapplied database fields", "Apply or discard database edits before building.",
                                parent=self)
            return
        if any(window.winfo_exists() and window.project is self.project and window.has_draft()
               for window in self.property_windows):
            messagebox.showinfo("Unapplied event properties", "Apply or discard event property edits before building.",
                                parent=self)
            return
        try:
            introduced = [f for f in edited_map_findings(self.project) if f["origin"] == "introduced"]
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)
            return
        if introduced and not messagebox.askyesno(
                "Potential event problems",
                f"{len(introduced)} introduced warning(s) were found in edited maps. "
                "Use Edit > Check edited maps for details. Build anyway?", parent=self):
            return
        path = filedialog.asksaveasfilename(parent=self, title="Name a NEW output folder")
        if path:
            try:
                self.status.set("Copying and building assets...")
                self.update_idletasks()
                self.project.build(Path(path))
                self.built = Path(path)
                self.status.set(f"Built {self.built.name}; source files were not modified")
            except (OSError, ValueError, KeyError) as exc:
                self.status.set("Build failed; source files were not modified")
                self.error(exc)

    def preview(self):
        if self.playtest_process is not None:
            messagebox.showinfo("Playtest", "Stop or close the active playtest first.", parent=self)
            return
        if not self.current or not self.project:
            messagebox.showinfo("Playtest", "Select a map first.", parent=self)
            return
        edited = self.project.edits or self.project.database_edits or self.project.message_edits
        if edited and not self.built:
            messagebox.showinfo("Playtest", "Build the current edits before launching this map.", parent=self)
            return
        executable = self.playtest_executable("ffseraph_walk")
        if executable is None:
            return
        key = self.current.ref.key
        cell = self.playtest_cell[1] if self.playtest_cell and self.playtest_cell[0] == key else None
        assets = (self.built or self.project.source).resolve()
        spawn = f" at {cell[0]},{cell[1]}" if cell is not None else " at the default spawn"
        self.start_playtest(map_arguments(executable, assets, key, cell), f"Map {key}{spawn} · event-free preview")

    def playtest_executable(self, name):
        executable = self.playtest_executables.get(name)
        if executable and executable.is_file():
            return executable
        chosen = filedialog.askopenfilename(parent=self, title=f"Select {name}",
                                            filetypes=[("Executables", "*.exe"), ("All files", "*")])
        if chosen:
            executable = Path(chosen).resolve()
            self.playtest_executables[name] = executable
            return executable
        return None

    def playtest_formation(self, bank, ident):
        if self.playtest_process is not None:
            messagebox.showinfo("Playtest", "Stop or close the active playtest first.", parent=self)
            return
        executable = self.playtest_executable("ffseraph_battle_sweep")
        if executable is None:
            return
        if self.playtest_reports is None:
            directory = filedialog.askdirectory(parent=self, title="Select the FFSeraph reports folder")
            if not directory:
                return
            self.playtest_reports = Path(directory).resolve()
        if self.playtest_formation_assets is None:
            directory = filedialog.askdirectory(parent=self, initialdir=self.project.source,
                title="Select the Android extract used by the FFSeraph Debug anchor")
            if not directory:
                return
            self.playtest_formation_assets = Path(directory).resolve()
        try:
            # The pinned sweep anchor checks the original extract. Formation drafts
            # and project edits belong to separate editor/build workflows.
            if not (self.playtest_reports / "debug-party-prepared-122.ffs").is_file():
                self.playtest_reports = None
                raise ValueError("Select the FFSeraph reports folder containing debug-party-prepared-122.ffs.")
            check_formation_assets(self.project.source, self.playtest_formation_assets)
            directory = Path(tempfile.mkdtemp(prefix="ffarchitect-formation-"))
            args = formation_arguments(executable, self.playtest_formation_assets, self.playtest_reports, directory, bank, ident)
            self.start_playtest(args, f"Formation {bank}/{ident} · headless test on reference data", directory, (bank, ident))
        except (OSError, ValueError) as exc:
            self.playtest_formation_assets = None
            self.error(exc)

    def start_playtest(self, args, label, directory=None, formation=None):
        if self.playtest_process is not None:
            messagebox.showinfo("Playtest", "Stop or close the active playtest first.", parent=self)
            return
        try:
            directory = directory or Path(tempfile.mkdtemp(prefix="ffarchitect-map-"))
            log = directory / "playtest.log"
            with log.open("wb") as stream:
                process = subprocess.Popen(args, cwd=directory, stdout=stream, stderr=subprocess.STDOUT)
        except OSError as exc:
            self.error(exc)
            return
        self.playtest_process = process
        self.status.set(f"Running {label}")
        self.output.add("info", f"Playtest files: {directory}")
        self.poll_playtest(process, log, formation)

    def poll_playtest(self, process, log, formation, offset=0):
        result = process.poll()
        try:
            with log.open("rb") as stream:
                stream.seek(offset)
                data = stream.read(16384)
        except OSError as exc:
            self.output.add("error", str(exc))
            data = b""
        if data:
            length = len(data) if result is not None or len(data) == 16384 else data.rfind(b"\n") + 1
            for line in data[:length].decode("utf-8", errors="replace").splitlines():
                self.output.add("info", line)
            offset += length
        if result is None or len(data) == 16384:
            self.after(150, self.poll_playtest, process, log, formation, offset)
            return
        self.playtest_process = None
        if result != 0:
            if formation is not None:
                self.playtest_formation_assets = None
            self.status.set(f"Playtest exited with code {result}. See Output.")
        elif formation is not None:
            try:
                _, summary = formation_result(log.parent, *formation)
                self.status.set(summary)
            except (OSError, ValueError, KeyError) as exc:
                self.error(exc)
        else:
            self.status.set("Map preview closed.")

    def stop_playtest(self):
        process = self.playtest_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError as exc:
                if process.poll() is None:
                    self.error(exc)


def main():
    App().mainloop()
