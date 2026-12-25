"""New events, copies and deleted events on the open map: the Events dock and the map's right-click menu.

The project keeps the list (``event_records``). Every action is one undo step. Another list of events changes the
size of the map, so the window says that the project is then for FFSeraph before the first such change.
"""
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import messagebox

from .event_records import CHARACTER, COMMON_EVENTS, PLACE

FOR_FFSERAPH = ("This changes the size of the map. The project is then for FFSeraph: test play and FFSeraph builds "
                "work, builds for the original game do not. Undo takes it back.")


class EventAdding:
    """Part of the FFD window (``window.App``)."""

    # ---- where ------------------------------------------------------------------
    def event_at(self, x, y):
        """The topmost event whose rectangle has the tile, or None."""
        for index in reversed(range(len(self.events))):
            h = self.events[index]["header"]
            if h[2] <= x < h[2] + max(1, h[4]) and h[3] <= y < h[3] + max(1, h[5]):
                return index
        return None

    def event_cell(self):
        """Where a new event goes when no tile was chosen: the tile last pointed at, or the middle of the view."""
        m = self.current
        if self.playtest_cell and self.playtest_cell[0] == m.ref.key:
            x, y = self.playtest_cell[1]
        else:
            x = int(self.canvas.canvasx(self.canvas.winfo_width() / 2) // self.tile_px)
            y = int(self.canvas.canvasy(self.canvas.winfo_height() / 2) // self.tile_px)
        return max(0, min(x, m.info["w"] - 1, 255)), max(0, min(y, m.info["h"] - 1, 255))

    def selected_event(self):
        selection = self.event_list.curselection() if self.current else ()
        return selection[0] if selection else None

    def can_change_events(self) -> bool:
        return bool(self.current) and self.current.ref.map_id != COMMON_EVENTS

    def update_event_actions(self):
        """Offer what the map and the selection allow."""
        free, chosen = self.can_change_events(), self.selected_event() is not None
        usable = {"new": free, "copy": chosen, "paste": free and self.event_clipboard is not None,
                  "duplicate": free and chosen, "delete": free and chosen}
        for key, button in self.event_buttons.items():
            button.configure(state="normal" if usable[key] else "disabled")
        return usable

    # ---- the right-click menu of the map ----------------------------------------
    def event_menu(self, event):
        """Events layer: what can be done at the tile under the pointer."""
        x, y = self.coords(event)
        if not self.current or not (0 <= x < self.current.info["w"] and 0 <= y < self.current.info["h"]):
            return None
        if (index := self.event_at(x, y)) is not None and index != self.selected_event():
            if self.event_form_draft() and not messagebox.askyesno(
                    "Unapplied event properties", "Discard unapplied event properties and select another event?",
                    parent=self):
                return None
            self.event_list.selection_clear(0, "end")
            self.event_list.selection_set(index)
            self.event_list.see(index)
            self.show_event()
        menu = self.build_event_menu(x, y, index)
        menu.tk_popup(event.x_root, event.y_root)
        return menu

    def build_event_menu(self, x, y, index):
        usable = self.update_event_actions()
        menu = tk.Menu(self.canvas, tearoff=False)
        state = lambda key: "normal" if usable[key] else "disabled"
        if index is not None:
            menu.add_command(label="Edit event...", command=lambda: self.open_event_window(index))
            menu.add_separator()
        menu.add_cascade(label="Ready-made event", state=state("new"),
                         menu=self.fill_ready_menu(tk.Menu(menu, tearoff=False), (x, y)))
        menu.add_command(label="New character here", state=state("new"),
                         command=lambda: self.new_event(CHARACTER, (x, y)))
        menu.add_command(label="New place to step on or examine here", state=state("new"),
                         command=lambda: self.new_event(PLACE, (x, y)))
        menu.add_command(label="New door here...", state=state("new"), command=lambda: self.new_door((x, y)))
        menu.add_command(label="Paste event here", state=state("paste"), command=lambda: self.paste_event((x, y)))
        if index is not None:
            menu.add_separator()
            menu.add_command(label="Copy event", command=self.copy_event)
            menu.add_command(label="Duplicate event", state=state("duplicate"), command=self.duplicate_event)
            menu.add_command(label="Delete event", state=state("delete"), command=self.delete_event)
        elif self.selected_event() is not None:
            menu.add_separator()
            menu.add_command(label="Move the selected event here", command=lambda: self.move_event_to(x, y))
        return menu

    def choose_new_event(self):
        """The New event button: which kind, at the tile last pointed at."""
        menu = self.fill_ready_menu(tk.Menu(self, tearoff=False))
        menu.add_separator()
        menu.add_command(label="An empty character", command=lambda: self.new_event(CHARACTER))
        menu.add_command(label="An empty place to step on or examine", command=lambda: self.new_event(PLACE))
        menu.add_command(label="A door to another map...", command=self.new_door)
        button = self.event_buttons["new"]
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def move_event_to(self, x, y):
        self.event_x.set(str(x))
        self.event_y.set(str(y))
        self.move_event()

    # ---- changing ---------------------------------------------------------------
    def event_state(self, key):
        """What an undo step of the list keeps: the map's edits and the names of its events."""
        prefix = f"event:{key}:"
        return (copy.deepcopy(self.project.edits.get(key)),
                {name: copy.deepcopy(value) for name, value in self.project.annotations.items() if name.startswith(prefix)})

    def set_event_state(self, key, state):
        edit, notes = copy.deepcopy(state)
        prefix = f"event:{key}:"
        for name in [name for name in self.project.annotations if name.startswith(prefix)]:
            del self.project.annotations[name]
        self.project.annotations.update(notes)
        self.project.edits.pop(key, None)
        if edit is not None:
            self.project.edits[key] = edit

    def change_events(self, change, text, questions=()):
        """``change(key)`` changes the list of events of the open map and returns the event to select (or None).
        Asks first what there is to ask. Returns that event's place, or False when nothing changed."""
        if not self.current:
            return False
        key, questions = self.current.ref.key, list(questions)
        window = self.tool_window("event")
        if self.event_form_draft() or (window is not None and window.has_draft()):
            questions.append("Unapplied changes of the selected event are discarded.")
        try:
            if not self.project.structural_changes():
                questions.append(FOR_FFSERAPH)
            if questions and not messagebox.askokcancel("Change the events of the map", "\n\n".join(questions), parent=self):
                return False
            before = self.event_state(key)
            selected = change(key)
            after = self.event_state(key)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)
            return False
        if after == before:
            return False
        self.remember(("events", key, (), before, after))
        self.events_changed(key, selected)
        self.status.set(f"{text} on {key}")
        return selected

    def events_changed(self, key, selected=None):
        """The list of events of map ``key`` is another one: show it."""
        if (window := self.tool_window("event")) is not None and window.key == key:
            window.destroy()                # its event may be another one now, or gone
        if self.current and self.current.ref.key == key:
            self.shown_event_index = None
            self.load_events(selected, preserve_position=False, preserve_trigger=False)
            if selected is not None:
                self.event_list.see(selected)
        self._namer = None                  # names of events are kept by their place

    def new_event(self, kind, cell=None):
        """A new event without commands; its window opens."""
        x, y = cell or self.event_cell()
        index = self.change_events(lambda key: self.project.paste_event(key, self.project.empty_event(kind, key), x, y),
                                   f"New {'character' if kind == CHARACTER else 'place'} at {x}, {y}")
        if index is not False:
            self.open_event_window(index)
        return index

    def copy_event(self):
        if (index := self.selected_event()) is None:
            return
        try:
            self.event_clipboard = self.project.copy_event(self.current.ref.key, index)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)
            return
        self.update_event_actions()
        self.status.set(f"Copied event {self.events[index]['event_id']}")

    def paste_event(self, cell=None):
        what = self.event_clipboard
        if what is None or not self.can_change_events():
            return False
        x, y = cell or self.event_cell()
        questions = []
        if what.map_key != self.current.ref.key:
            questions.append(f"This event is from map {what.map_key}. Event, message and switch numbers in its commands "
                             "stay the same, but can mean something else here.")
        return self.change_events(lambda key: self.project.paste_event(key, what, x, y),
                                  f"Pasted an event at {x}, {y}", questions)

    def duplicate_event(self):
        """A copy of the selected event one tile to the right, or on the same tile at the edge of the map."""
        if (index := self.selected_event()) is None or not self.can_change_events():
            return False
        h = self.events[index]["header"]
        fits = h[2] + 1 + max(1, h[4], h[0x39] + 1) <= min(self.current.info["w"], 256)
        def change(key):
            return self.project.paste_event(key, self.project.copy_event(key, index), h[2] + fits, h[3])
        return self.change_events(change, f"Duplicated event {self.events[index]['event_id']}")

    def delete_event(self):
        if (index := self.selected_event()) is None or not self.can_change_events():
            return False
        number, key = self.events[index]["event_id"], self.current.ref.key
        questions = [f"Delete event {number} with its {len(self.events[index]['scripts'])} commands?"]
        try:
            users = self.project.event_users(key, index)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)
            return False
        if users:
            places = ", ".join(f"event {self.events[e]['event_id']} block {b}" for e, b in users[:5])
            questions.append(f"{len(users)} command{'s' if len(users) != 1 else ''} on this map move{'' if len(users) != 1 else 's'}, "
                             f"show{'' if len(users) != 1 else 's'} or call{'' if len(users) != 1 else 's'} it: {places}"
                             + (" and more" if len(users) > 5 else "") + ". They would name an event that is not "
                             "there; the original game stops at some of these.")
        def change(key):
            self.project.delete_event(key, index)
            return None
        return self.change_events(change, f"Deleted event {number}", questions) is not False
