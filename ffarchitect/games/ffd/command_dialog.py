"""Command tools window: filters, search, clipboard, templates, sequences and branches."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .annotations import command_number_choices
from .behavior_presets import compatible_behaviors
from .command_form import CommandFields, names_story_message
from .command_sequences import CommandSequence, load_sequences, MAX_STEPS, save_sequences, sequence_path
from .command_templates import (actor_context, ACTOR_SIZES, ALL_SIZES, CommandTemplate, load_templates,
                                save_templates, template_path)
from .database import choice_value, named_choices
from .destination_picker import direct_transfer
from .event_commands import (CATEGORIES, category, clipboard_operands, command_fields, description,
                             has_no_operands, layout_summary, name, update_fields)
from .event_references import event_call, incoming_local_branches, local_branch_references
from .ffseraph_support import describe as seraph_describe, stops as seraph_stops
from .flow_view import choose_flow_block
from .project import digest
from .search_catalogues import command_catalogue
from .validation import introduced_command_findings
from ...core import pickers


class CommandDialog(CommandFields, tk.Toplevel):
    """The command tools: filters, search, clipboard, templates, sequences and branches of one event."""
    def __init__(self, app, event_index):
        super().__init__(app)
        self.app, self.project, self.key, self.event_index = app, app.project, app.current.ref.key, event_index
        self.load_event()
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
        self.build_fields(self.fields_frame)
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

    def close(self):
        if self.confirm_discard_draft():
            self.destroy()

    def filter(self, selected):
        if not self.confirm_discard_draft():
            return False
        self.active_index = None
        self.clear_fields()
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
        self.clear_fields()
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
        self.show_fields(packet)
        self.apply_button.configure(state="normal" if fields else "disabled")
        self.destination_button.configure(state="normal" if direct_transfer(packet) else "disabled")
        self.message_button.configure(state="normal" if names_story_message(packet) else "disabled")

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
        return choices.get(pickers.choose_label(self, title, choices))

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
        return choices.get(pickers.choose_label(self, title, choices))

    def manage_sequences(self):
        actions = {"Save sequence from selected block": self.save_command_sequence,
                   "Apply sequence at selected block": self.apply_command_sequence,
                   "Quick behavior at selected block": self.apply_builtin_behavior,
                   "Delete saved sequence": self.delete_command_sequence}
        selected = pickers.choose_label(self, "Command sequences", actions)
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
                entry = choices.get(pickers.choose_label(self, "Quick behavior — existing compatible blocks only", choices))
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
        selected = pickers.choose_label(self, "Search existing event commands", choices, current)
        if selected is not None:
            self.go_to_block(choices[selected])

    def applied(self, _index):
        if self.app.current and self.app.current.ref.key == self.key:
            self.app.refresh_events()
        self.show_block(force=True)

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
