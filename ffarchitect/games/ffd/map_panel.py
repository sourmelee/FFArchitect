"""The map view and its docks: browser, layers, palette, drawing tools and overview."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from ...core.map_surface import ZOOM_FACTORS
from ...core.tile_brush import LayerBrush, MAX_BRUSH_CELLS, palette_brush, palette_rectangle, TileBrush
from .annotation_gui import edit_annotation
from .annotations import display as annotation_name, entry as annotation_entry
from .catalogs import map_label
from .chip_properties import ChipInspector, inspect_chip
from .destination_picker import tileset_sheet
from .map_dialogs import palette_image
from .project import digest


class MapPanel:
    """Part of the FFD window (``window.App``): showing and painting maps."""

    def toolbar_tool_chosen(self):
        """A map tool picked on the toolbar implies tile editing."""
        if self.current and self.tabs.select() != str(self.palette_tab):
            self.set_layer_mode("lower" if self.layer_mode.get() in ("event", "walk") else self.layer_mode.get())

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

    def annotate_map(self, key=None):
        if key or self.current:
            key = key or self.current.ref.key
            edit_annotation(self, "map:" + key, map_label(self, key))

    def map_usages(self):
        """Which events lead to the open map."""
        if self.current:
            self.open_usages(("map", self.current.ref.key))

    def toggle_map_favorite(self):
        if self.current:
            key = "map:" + self.current.ref.key
            value = annotation_entry(self.project, key)
            value["favorite"] = not value["favorite"]
            self.change_annotation(key, value)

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
        if not discard_confirmed and (self.event_form_draft() or self.rectangle_start is not None
                                      or self.event_window_draft(self.map_keys[selection[0]])):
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
            if edit and (digest(m.source) != edit["chunk_hash"] or m.ref.index_hash != edit["index_hash"]):
                raise ValueError("The source map changed since editing")
            self.current = m
            self.hidden_layers.clear()
            self.solo_layer.set(False)
            self.shown_event_index = None
            available = [str(i) for i, offset in enumerate(m.offsets) if offset is not None]
            self.layers.configure(values=available)
            self.layer.set(available[0] if available else "")
            self.set_walk_levels()
            self.show_terrains()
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
            cell = self.palette_cell = sheet[1]          # native size: no resampling
            palette = palette_image(sheet)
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
            if walking:
                for y in range(y0, y1):
                    for x in range(x0, x1):
                        picture = self.walk_picture(snapshot, x, y, px)
                        if picture is not None:
                            out.alpha_composite(picture, ((x - x0) * px, (y - y0) * px))
            return out

        walking = self.walking() and bool(self.walk_level.get())
        self.walk_shown = walking
        self.walk_records = {}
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
        if self.walk_shown and (picture := self.walk_picture(snapshot, x, y, px)) is not None:
            image.alpha_composite(picture)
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
                        self.layer_brush_source[2] == self.current.ref.index_hash or self.can_stamp_elsewhere(self.current))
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
        from .battle_calls import event_id
        for index, event in enumerate(self.events):
            h = event.get("header") if isinstance(event, dict) else None
            if h and h[2] <= x < h[2] + max(1, h[4]) and h[3] <= y < h[3] + max(1, h[5]):
                parts.append(f"event {event_id(h)} (#{index})")
                break
        return " \u00b7 ".join(parts)

    def set_layer_mode(self, mode):
        """F5 lower layer, F6 next upper layer (cycles), F7 events, F8 walking."""
        if not self.current:
            return
        self.layer_mode.set(mode)
        if mode in ("event", "walk"):
            self.tabs.select(self.event_tab if mode == "event" else self.walk_tab)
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
        if self.walking():
            self.walk_press(event)
        elif self.tabs.select() == str(self.palette_tab):
            if self.tile_tool.get() == "Fill":
                self.fill(event)
            elif self.tile_tool.get() == "Terrain":
                self.terrain_press(event)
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
        if self.walking():
            self.walk_drag(event)
        elif self.tabs.select() == str(self.palette_tab):
            if self.tile_tool.get() == "Pencil":
                self.paint(event)
            elif self.terrain_stroke is not None:
                self.terrain_drag(event)
            elif self.rectangle_start:
                self.preview_rectangle(event)

    def canvas_release(self, event):
        if self.walk_stroke is not None or self.walk_start is not None:
            self.walk_release(event)
            return
        if self.terrain_stroke is not None:
            self.terrain_release()
            return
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
                                    digest(self.current.source), self.current.ref.key)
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
            if digest(current.source) != source_hash or current.ref.index_hash != self.current.ref.index_hash:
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
        self.walk_stroke = self.walk_start = None
        if self.current and self.walking() != self.walk_shown:
            self.show_walking()
        self.draw_event_markers()
        self.update_target_info()
        if self.tabs.select() == str(self.event_tab):
            self.layer_mode.set("event")
        elif self.walking():
            self.layer_mode.set("walk")
        elif self.layer_mode.get() in ("event", "walk"):
            self.layer_mode.set("upper" if self.layer.get() not in ("", "0") else "lower")

    def canvas_pick(self, event):
        if self.tabs.select() == str(self.palette_tab):
            self.pick(event)
        elif self.walking():
            self.walk_pick(event)
        elif self.current and self.tabs.select() == str(self.event_tab):
            self.event_menu(event)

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
                                        expected_hash=digest(self.current.source))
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
