"""The Events dock and the windows it opens."""
from __future__ import annotations

import copy
from tkinter import messagebox

from PIL import Image, ImageTk
from ffd.events.android import parse_android_event_pack
from ffd.events.opcodes import disassemble_script_block

from ...core import pickers
from .annotation_gui import edit_annotation
from .catalogs import event_label
from .command_dialog import CommandDialog
from .event_commands import description, name
from .event_dialogs import AppearanceDialog, MovementDialog, SpriteDialog
from .event_window import EventWindow
from .graphics import event_frame_geometry, fit_image
from .wording import TRIGGER_LABELS


class EventPanel:
    """Part of the FFD window (``window.App``): the events of the open map."""

    def annotate_event(self):
        if self.current and self.event_list.curselection():
            index = self.event_list.curselection()[0]
            edit_annotation(self, f"event:{self.current.ref.key}:{index}", event_label(self, index))

    def find_event(self):
        if not self.events:
            return
        choices = {f"{self.event_list.get(i)} [entry {i}]": i for i in range(len(self.events))}
        label = pickers.choose_label(self, "Find map event", choices)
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

    def event_form_draft(self):
        index = self.shown_event_index
        if self.current is None or index is None or not 0 <= index < len(self.events):
            return False
        event = self.events[index]
        return (self.event_x.get() != str(event["header"][2])
                or self.event_y.get() != str(event["header"][3])
                or self.trigger_values.get(self.trigger_choice.get()) != event["boot"])

    def event_window_draft(self, key):
        """True when opening map ``key`` would close an event window that has unapplied changes."""
        window = self.tool_window("event")
        return window is not None and window.key != key and window.has_draft()

    def refresh_events(self):
        self.load_events(self.shown_event_index)

    def load_events(self, selected=None, preserve_position=True, preserve_trigger=True):
        fresh = self.project.map(self.current.ref.key)
        if fresh.raw != self.current.raw:            # events were added or deleted
            self.current = fresh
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
        new = [type(entry) is not int for entry in self.project.structure(self.current)]
        for index, event in enumerate(self.events):
            name = TRIGGER_LABELS.get(event["boot"], "Unrecognized trigger")
            self.event_list.insert("end", f"{event_label(self, index)} — {name}{' · new' if new[index] else ''}")
        if selected is not None and selected < len(self.events):
            self.event_list.selection_set(selected)
        self.draw_event_markers()
        self.update_event_actions()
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
        self.update_event_actions()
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
        if window is not None and not window.confirm_discard():
            return self.raise_tool_window("event") or window
        return self.keep_tool_window("event", EventWindow(self, index))

    def edit_script(self, key, event_index, change):
        """Change an event's command list as one undo step: ``change(script)`` works on the open list and returns
        the command to select. Returns that, or None when nothing changed."""
        m = self.project.map(key)
        before = copy.deepcopy(self.project.edits.get(key))
        old = self.project.event_script(m, event_index)
        script = self.project.open_script(m, event_index)
        at = change(script)
        self.project.set_script(key, event_index, script, expected=old)
        after = copy.deepcopy(self.project.edits.get(key))
        if after == before:
            return None
        self.remember(("commands", key, (), before, after))
        if self.current and self.current.ref.key == key:
            selection = self.event_list.curselection()
            self.load_events(selection[0] if selection else None)
        return at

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
