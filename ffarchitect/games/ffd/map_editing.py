"""New maps, map properties, other sizes and doors: the map list's buttons and right-click menu.

The project keeps them (``map_records``, ``doors``). Every action is one undo step over all the maps it changes.
"""
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import messagebox

from .annotations import EMPTY, entry
from .authoring import FAILURES
from .catalogs import map_label
from .doors import add_door, ways_to
from .event_records import COMMON_EVENTS
from .knowledge import fallback_map_name
from .map_dialogs import MapPropertiesDialog, NewDoorDialog, NewMapDialog, ask_destination

FOR_FFSERAPH = ("This makes the game's map files longer or shorter. The project is then for FFSeraph: test play and "
                "FFSeraph builds work, builds for the original game do not. Undo takes it back.")


class MapEditing:
    """Part of the FFD window (``window.App``)."""

    # ---- undo -------------------------------------------------------------------
    def map_state(self, key):
        """What an undo step keeps of a map: its edits, its name and notes, and those of its events."""
        prefix = f"event:{key}:"
        return (copy.deepcopy(self.project.edits.get(key)),
                {name: copy.deepcopy(value) for name, value in self.project.annotations.items()
                 if name == f"map:{key}" or name.startswith(prefix)})

    def set_map_states(self, states):
        for key, state in states.items():
            edit, notes = copy.deepcopy(state)
            for name in self.map_state(key)[1]:
                del self.project.annotations[name]
            self.project.annotations.update(notes)
            self.project.edits.pop(key, None)
            if edit is not None:
                self.project.edits[key] = edit

    def restore_maps(self, now, then):
        if {key: self.map_state(key) for key in now} != now:
            raise ValueError("The maps changed since this history entry")
        self.set_map_states(then)
        self.restored_maps = tuple(then)        # for maps_changed, once the step is off its stack

    def change_maps(self, keys, change, text, title, questions=(), resizes=True):
        """``change()`` changes the maps ``keys`` and returns the map to show and the event to select there.
        Asks first what there is to ask. Returns that map's key, or None when nothing changed."""
        questions = list(questions)
        window = self.tool_window("event")
        if self.event_form_draft() or (window is not None and window.has_draft()):
            questions.append("Unapplied changes of the selected event are discarded.")
        before = {key: self.map_state(key) for key in keys}
        try:
            if resizes and not self.project.structural_changes():
                questions.append(FOR_FFSERAPH)
            if questions and not messagebox.askokcancel(title, "\n\n".join(questions), parent=self):
                return None
            show, event = change()
        except FAILURES as exc:
            self.set_map_states(before)
            self.error(exc)
            return None
        after = {key: self.map_state(key) for key in keys}
        if after == before:
            return None
        self.remember(("maps", keys[0], (), before, after))
        self.maps_changed(keys, show, event)
        self.status.set(text)
        return show

    # ---- showing --------------------------------------------------------------------
    def own_map_names(self):
        """The game's name of every map, as its header has it now."""
        names = {}
        for key, ident in self.project.map_name_ids().items():
            name = self.game_map_names[ident] if 0 < ident < len(self.game_map_names) else ""
            names[key] = name or fallback_map_name(self.project.maps[key].map_id)
        return names

    def maps_changed(self, keys=(), show=None, event=None):
        """Maps came, went, or have other names, sizes or properties: show what is there now."""
        there = self.project.maps
        self.map_names = self.own_map_names()
        self._namer = None
        self.map_back = [key for key in self.map_back if key in there]
        self.map_forward = [key for key in self.map_forward if key in there]
        if (window := self.tool_window("event")) is not None and (window.key in keys or window.key not in there):
            window.destroy()
        if (window := self.tool_window("encounters")) is not None:
            window.maps_changed()
        previous = self.current.ref if self.current else None
        if show is None and previous is not None:
            show = previous.key if previous.key in there else previous.like
        self.fill_maps()
        if show not in there:
            self.update_map_history()
            return
        if previous is None or show != previous.key or show in keys:
            self.open_map(show, record=previous is not None and previous.key in there)
        while self.map_back and self.map_back[-1] == show:
            self.map_back.pop()
        self.update_map_history()
        if event is not None and event < len(self.events):
            self.load_events(event, preserve_position=False, preserve_trigger=False)
            self.event_list.see(event)

    def open_map(self, key, record=True):
        """Show a map that is there, also when the list's filter hides it."""
        if key not in self.map_keys:
            self.filter.set("")
            self.favorites_only.set(False)
            self.fill_maps()
        self.maps.selection_clear(0, "end")
        self.maps.selection_set(self.map_keys.index(key))
        self.maps.see(self.map_keys.index(key))
        self.select_map(discard_confirmed=True, record_history=record)

    # ---- the map list's menu -----------------------------------------------------------
    def map_menu(self, event):
        """Right click in the map list or tree."""
        if event.widget is self.maps:
            index = self.maps.nearest(event.y)
            bounds = self.maps.bbox(index) if self.map_keys else None
            key = self.map_keys[index] if bounds and event.y < bounds[1] + bounds[3] else None
        else:
            node = self.map_tree.tree.identify_row(event.y)
            key = node[4:] if node.startswith("map:") else None
        if key is None or self.project is None:
            return None
        menu = self.build_map_menu(key)
        menu.tk_popup(event.x_root, event.y_root)
        return menu

    def build_map_menu(self, key):
        menu = tk.Menu(self, tearoff=False)
        real = self.project.maps[key].map_id != COMMON_EVENTS
        state = "normal" if real else "disabled"
        menu.add_command(label="Open", command=lambda: self.open_other_map(key))
        menu.add_command(label="Properties...", state=state, command=lambda: self.edit_map_properties(key))
        menu.add_separator()
        menu.add_command(label="New map...", state=state, command=lambda: self.new_map(key))
        menu.add_command(label="Copy this map...", state=state, command=lambda: self.new_map(key, copy=True))
        menu.add_command(label="Delete map", command=lambda: self.delete_map(key),
                         state="normal" if self.project.is_new_map(key) else "disabled")
        menu.add_separator()
        menu.add_command(label="Where used...", command=lambda: self.open_usages(("map", key)))
        menu.add_command(label="Name / notes...", command=lambda: self.annotate_map(key))
        return menu

    def open_other_map(self, key):
        if key in self.map_keys and (self.current is None or self.current.ref.key != key):
            self.maps.selection_clear(0, "end")
            self.maps.selection_set(self.map_keys.index(key))
            self.select_map()

    def chosen_map(self, key=None):
        """The map to work on, or None with a word about why not."""
        if self.needs_project():
            return None
        key = key or (self.current.ref.key if self.current else None)
        if key is None:
            self.status.set("Open a map first.")
        elif self.project.maps[key].map_id == COMMON_EVENTS:
            self.status.set("The common events of a chapter are not a map.")
            key = None
        return key

    # ---- actions ---------------------------------------------------------------------------
    def new_map(self, key=None, copy=False, answer=None):
        """A new map in the chapter of ``key``; ``answer`` as from the dialog."""
        if (key := self.chosen_map(key)) is None:
            return None
        try:
            answer = answer or NewMapDialog(self, self, key, copy).show()
            if answer is None:
                return None
            ref = self.project.maps[key]
            new = f"{ref.group}:{ref.pack}:{answer['number']}"
        except FAILURES as exc:
            self.error(exc)
            return None
        if new in self.project.maps:
            self.error(ValueError(f"The chapter has a map {answer['number']} already"))
            return None

        def change():
            self.project.add_map(key, answer["number"], answer["size"], answer["tile"])
            if answer["name"]:
                self.project.set_annotation("map:" + new, {**EMPTY, "name": answer["name"]})
            return new, None
        return self.change_maps((new,), change, f"New map {new}", "New map")

    def delete_map(self, key=None):
        if (key := self.chosen_map(key)) is None:
            return False
        questions = [f"Delete {map_label(self, key)} with everything on it?"]
        try:
            ways = [way for way in ways_to(self.project, key) if way.key != key]
        except FAILURES as exc:
            self.error(exc)
            return False
        if ways:
            questions.append(self.ways_text(ways) + " to this map. They would lead nowhere, and the game stops there.")
        like = self.project.edits[key]["like"] if self.project.is_new_map(key) else None

        def change():
            self.project.delete_map(key)
            shown = self.current.ref.key if self.current else None
            return (like if shown in (None, key) else shown), None
        return self.change_maps((key,), change, f"Deleted map {key}", "Delete map", questions, resizes=False) is not None

    def ways_text(self, ways) -> str:
        """``2 commands lead``, with where the first ones are."""
        places = ", ".join(dict.fromkeys(map_label(self, way.key) for way in ways[:4]))
        return f"{len(ways)} command{'s' if len(ways) > 1 else ''} on {places}{' and more' if len(ways) > 4 else ''} " \
               f"lead{'' if len(ways) > 1 else 's'}"

    def edit_map_properties(self, key=None, answer=None):
        if (key := self.chosen_map(key)) is None:
            return None
        try:
            m = self.project.map(key)
            answer = answer or MapPropertiesDialog(self, self, key).show()
            if answer is None:
                return None
            width, height = answer["size"]
            values = {name: value for name, value in answer["properties"].items()
                      if value != self.project.map_properties(m)[name]}      # a smaller map moves its default place itself
            resized, questions = (width, height) != (m.info["w"], m.info["h"]), []
            if resized:
                lost = [way for way in ways_to(self.project, key) if (width <= way.x < m.info["w"] or height <= way.y < m.info["h"])]
                if lost:
                    questions.append(self.ways_text(lost) + " to a part of the map that is cut off.")
        except FAILURES as exc:
            self.error(exc)
            return None

        def change():
            if resized:
                self.project.resize_map(key, width, height, answer["tile"])
            self.project.set_map_properties(key, values)
            note = entry(self.project, "map:" + key)
            if note["name"] != answer["name"]:
                self.project.set_annotation("map:" + key, {**note, "name": answer["name"]})
            return key, None
        return self.change_maps((key,), change, f"Changed the properties of map {key}", "Map properties", questions, resized)

    def new_door(self, cell=None, to=None, answer=None):
        """A place on the open map that leads to another one, and with that the way back; ``to`` = (map, x, y)."""
        if (key := self.chosen_map()) is None:
            return None
        x, y = cell or self.event_cell()
        try:
            to = to or ask_destination(self, self.project.maps[key].group)
            if to is None:
                return None
            answer = answer or NewDoorDialog(self, self, key, x, y, *to).show()
            if answer is None:
                return None
        except FAILURES as exc:
            self.error(exc)
            return None
        arrival, back = answer

        def change():
            index = add_door(self.project, key, x, y, arrival)
            if back is not None:
                add_door(self.project, arrival.key, *back)
            return key, index
        keys = tuple(dict.fromkeys((key, arrival.key) if back is not None else (key,)))
        return self.change_maps(keys, change, f"New door at {x}, {y} to {map_label(self, arrival.key)}", "New door")
