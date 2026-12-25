"""Copied tiles, saved brushes and structures."""
from __future__ import annotations

from tkinter import filedialog, messagebox, simpledialog

from PIL import ImageTk
from ffd.services.assets import AssetSource

from ...core.tile_brush import LayerBrush, MAX_BRUSH_CELLS
from .brush_library import (export_brushes, library_path, load_library, merge_brushes, metadata_identity,
                            read_brush_document, relabel_brush, save_library, SavedBrush)
from .brush_preview import brush_thumbnail, structure_thumbnail
from .destination_picker import tileset_sheet
from .event_commands import category, name
from .map_records import lowest_layer
from .project import digest
from .structure_library import (export_structures, load_structures, merge_structures, read_structure_document,
                                relabel_structure, save_structures, SavedStructure, structure_path,
                                validate_cross_map)
from .tile_marks import BY_VALUE
from ...core import pickers


class BrushPanel:
    """Part of the FFD window (``window.App``): the tile clipboard, stamps and their libraries."""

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
            if digest(current.source) != source_hash or current.ref.index_hash != self.current.ref.index_hash:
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
            self.brush_marks = self.copied_marks(current, x1, y1, width, height)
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

    def copied_marks(self, m, x, y, width, height):
        """(where it was copied, threshold, the marks of the lowest layer by row): these go with a copied structure."""
        layer = lowest_layer(m.info)
        return self.structure_context(m), m.info["overhead_threshold"], tuple(
            tuple(self.project.mark(m, layer, cx, cy) for cx in range(x, x + width)) for cy in range(y, y + height))

    def can_stamp_elsewhere(self, fresh) -> bool:
        """A structure copied in this session goes onto another map whose layers are drawn in the same order. Its tile
        pictures are compared when it is stamped."""
        return (self.brush_marks is not None and self.brush_marks[0] == self.layer_brush_source
                and self.brush_marks[1] == fresh.info["overhead_threshold"])

    def stamped_marks(self, m, x, y) -> list:
        """(x, y, mark) for the cells under the stamp, with its mirroring; [] when neither side has marks."""
        rows = self.brush_marks[2]
        if self.brush_mirror_x.get():
            rows = tuple(row[::-1] for row in rows)
        if self.brush_mirror_y.get():
            rows = rows[::-1]
        layer = lowest_layer(m.info)
        found = [(x + cx, y + cy, mark) for cy, row in enumerate(rows) for cx, mark in enumerate(row)
                 if mark or not self.brush_skip_empty.get()]
        return [cell for cell in found if cell[2] in BY_VALUE and cell[2] != self.project.mark(m, layer, *cell[:2])]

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
        return m.ref.key, digest(m.source), m.ref.index_hash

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
        return choices.get(pickers.choose_label(self, title, choices, preview=preview))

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
        action = pickers.choose_label(self, "Structure library management", actions)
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
        return choices.get(pickers.choose_label(self, title, choices, preview=preview))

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
            if digest(fresh.source) != digest(self.current.source) or fresh.ref.index_hash != self.current.ref.index_hash:
                raise ValueError("Source map changed; select it again")
            if isinstance(self.tile_brush, LayerBrush):
                elsewhere = self.layer_brush_source != (key, digest(fresh.source), fresh.ref.index_hash)
                if elsewhere and not self.can_stamp_elsewhere(fresh):
                    raise ValueError("These tiles were copied on a map whose layers are drawn in another order")
                if self.saved_structure is not None and not elsewhere:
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
                applied = self.project.paint_layers(key, changes, expected_hash=digest(fresh.source),
                                                    expected_index_hash=fresh.ref.index_hash)
                marks, mark_layer = [], lowest_layer(fresh.info)
                if self.brush_marks is not None and self.brush_marks[0] == self.layer_brush_source:
                    marks = self.stamped_marks(fresh, x, y)
                    if marks and (self.project.structural_changes() or not self.project.marks_make_longer(fresh, mark_layer)):
                        marks = self.project.set_marks(key, mark_layer, marks)
                    else:
                        marks = []
                if not applied and not marks:
                    self.status.set("Structure stamp made no changes.")
                    return
                self.remember(("multilayer stamp", key, (digest(fresh.source), fresh.ref.index_hash), applied,
                               (mark_layer, marks) if marks else None))
                if marks:
                    self.marks_changed(key, [])
                self.clear_tile_selection()
                self.render_map()
                self.status.set(f"Stamped {len(applied)} cells across layers" + (f" and {len(marks)} marks" if marks else "") + "; one undo step.")
                return
            if self.saved_brush is not None:
                self.validate_saved_brush(self.saved_brush,fresh.info)
            changes = self.tile_brush.changes(x, y, fresh.info, self.render_sheets,
                                               mirror_x=self.brush_mirror_x.get(),
                                               mirror_y=self.brush_mirror_y.get(),
                                               skip_empty=self.brush_skip_empty.get())
            applied = self.project.paint_many(key, layer, changes, expected_hash=digest(fresh.source))
            if not applied:
                self.status.set("Stamp made no changes.")
                return
            self.remember(("rectangle", key, (layer,), applied, None))
            self.clear_tile_selection()
            self.render_map()
            self.status.set(f"Stamped {len(applied)} changed tiles; one undo step.")
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)
