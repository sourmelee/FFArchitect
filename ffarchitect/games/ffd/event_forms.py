"""Event conditions and initial movement as frames: in the event window and in their own dialogs."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .annotations import bank_number_choices
from .database import choice_value, named_choices
from .event_commands import COMPARISONS
from .pickers import choose_into, choose_label
from .project import digest, event_offsets

MOVEMENT_GROUPS = (
    ("Movement", ((1, "Stand still"), (2, "Wander within rectangle"), (3, "Wander freely"))),
    ("Facing", ((0, "Up"), (1, "Down"), (2, "Left"), (3, "Right"))),
    ("Speed", tuple((n, f"{frames} frames per step") for n, frames in
                    enumerate((44, 30, 14, 6, 4, 22, 8, 6)))),
    ("Wander frequency", tuple((n, f"{frames} frames wait after a walk") for n, frames in
                               enumerate((180, 90, 45, 21, 0)))),
)


class EventPropertyForm(ttk.Frame):
    """A draft of some header values of one event. ``on_applied`` runs after a successful Apply."""

    def __init__(self, parent, app, event_index, on_applied=None):
        super().__init__(parent)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.on_applied = on_applied
        self.source_hash = digest(app.current.raw)
        self.build()
        self.initial_draft_values = tuple(variable.get() for variable in self.draft_variables)
        app.property_windows = [window for window in app.property_windows if window.winfo_exists()]
        app.property_windows.append(self)

    def has_draft(self):
        return tuple(variable.get() for variable in self.draft_variables) != self.initial_draft_values

    def revert(self):
        for variable, value in zip(self.draft_variables, self.initial_draft_values):
            variable.set(value)

    def applied(self):
        self.initial_draft_values = tuple(variable.get() for variable in self.draft_variables)
        if self.app.current and self.app.current.ref.key == self.key:
            self.app.refresh_events()
        if self.on_applied is not None:
            self.on_applied()


class AppearanceForm(EventPropertyForm):
    def build(self):
        frame, app = self, self.app
        pos = event_offsets(app.current.raw)[self.event_index] + 9
        self.source = app.current.raw[pos:pos + 31]
        self.original = app.events[self.event_index]["header"][9:40]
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
                    selected = choose_label(self.winfo_toplevel(), f"Choose {kind} in bank {bank}", options, current)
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
                options = named_choices(self.app, table, 0, maximum)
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
                                    command=lambda v=var, o=options, title=title: choose_into(self.winfo_toplevel(), title, v, o))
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
        variables = []
        for _offset, enabled, fields, choice, _options in self.groups:
            variables.extend((enabled, *fields, choice))
        for _offset, enabled, value, _options in self.other_groups:
            variables.extend((enabled, value))
        variables.extend((self.timer_enabled, self.timer_ticks, self.timer_mode))
        self.draft_variables = tuple(variables)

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
                self.app.status.set(f"Changed appearance conditions for event {self.event_index}")
            self.applied()
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)


class MovementForm(EventPropertyForm):
    def build(self):
        event = self.app.events[self.event_index]
        self.original = (event["move_type"], event["facing"], event["speed"], event["freq"])
        self.values = []
        self.columnconfigure(1, weight=1)
        for i, (label, choices) in enumerate(MOVEMENT_GROUPS):
            options = {f"{value}: {name}": value for value, name in choices}
            old = self.original[i]
            if old not in options.values():
                options[f"{old}: Original (preserved)"] = old
            variable = tk.StringVar(self, value=next(label for label, value in options.items() if value == old))
            ttk.Label(self, text=label).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=2)
            ttk.Combobox(self, textvariable=variable, values=tuple(options), state="readonly", width=28).grid(
                row=i, column=1, sticky="ew", pady=2)
            self.values.append((variable, options))
        self.draft_variables = tuple(variable for variable, _options in self.values)

    def apply(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            values = tuple(choice_value(variable.get(), choices) for variable, choices in self.values)
            self.project.set_movement(self.key, self.event_index, values, expected_hash=self.source_hash,
                                      expected_current=self.original)
            if values != self.original:
                self.app.remember(("movement", self.key, (self.event_index, self.source_hash), self.original, values))
                self.app.status.set(f"Changed movement for event {self.event_index}")
            self.applied()
        except (OSError, ValueError, KeyError) as exc:
            self.app.error(exc)
