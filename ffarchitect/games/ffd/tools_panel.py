"""Database, messages, searches, checks and research tools of the FFD window."""
from __future__ import annotations

import copy

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .android_versions import compare_android_sources
from .annotations import entry as annotation_entry
from .database import DatabaseBrowser
from .message_dialog import MessageDialog
from .pickers import choose_bank
from .record_editing import ProjectAssets
from .search_catalogues import search_dialogue
from .validation import all_map_findings, edited_map_findings, map_findings


class ToolsPanel:
    """Part of the FFD window (``window.App``): what the Tools and Research menus open."""

    def open_dialogue_authoring(self):
        if self.dialogue_window is not None and self.dialogue_window.winfo_exists():
            self.dialogue_window.lift()
            return
        if self.project is None:
            self.error(ValueError("Open an extracted source or project first"))
            return
        from .dialogue_authoring import DialogueDraft
        from .dialogue_gui import DialogueAuthoring
        bank = choose_bank(self, self, current=self.current.ref.group if self.current else 0)
        if bank is not None:
            try:
                self.dialogue_window = DialogueAuthoring(self, DialogueDraft(self.project.source, bank))
            except (OSError, ValueError) as exc:
                self.error(exc)

    def open_verification(self):
        from .verification_gui import VerificationDialog
        if self.verification_window is None or not self.verification_window.winfo_exists():
            self.verification_window = VerificationDialog(self)
        else:
            self.verification_window.lift()

    def refresh_annotations(self):
        self._namer = None
        self.fill_maps()
        window = self.tool_window("usages")
        if window is not None:
            window.names_changed()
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

    def active_target(self):
        """Target label of the open project (milestone plan section 2)."""
        android = getattr(self.project, "android", None) if self.project else None
        return self.active_target_for(android)

    def update_target_info(self):
        from .coverage import FEATURES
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

    # ---- new messages -------------------------------------------------------------
    def message_state(self, bank):
        return copy.deepcopy(self.project.message_edits.get(f"msg{bank}.msd"))

    def change_messages(self, bank, change, text, parent=None):
        """``change()`` adds or removes a message of ``bank``, as one undo step. Returns its result, or None when
        nothing changed."""
        try:
            if not self.project.structural_changes() and not messagebox.askokcancel(
                    "New message", "A bank with new messages is for FFSeraph: test play and FFSeraph builds work, "
                    "builds for the original game do not. Undo takes it back.", parent=parent or self):
                return None
            before = self.message_state(bank)
            result = change()
            after = self.message_state(bank)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)
            return None
        if after == before:
            return None
        self.remember(("messages", bank, (), before, after))
        self.messages_changed()
        self.status.set(text(result))
        return result

    def add_message(self, bank, values=("", ""), parent=None):
        """A new message after the last one of ``bank``; returns its number, or None."""
        return self.change_messages(bank, lambda: self.project.add_message(bank, values),
                                    lambda ident: f"New message {bank}:{ident}", parent)

    def remove_message(self, bank, ident) -> bool:
        return self.change_messages(bank, lambda: (self.project.remove_message(bank, ident), True)[1],
                                    lambda _done: f"Deleted message {bank}:{ident}") is True

    def messages_changed(self):
        """Messages were added or removed: names in lists and rows follow."""
        self._namer = None
        if (window := self.tool_window("event")) is not None:
            window.refresh()

    def open_messages(self):
        if not self.project:
            messagebox.showinfo("FFArchitect", "Open an extracted folder or project first.", parent=self)
            return
        # One message editor from the toolbar/menu; links from commands may open more.
        if self.raise_tool_window("messages") is not None:
            return
        self.keep_tool_window("messages", MessageDialog(self, self.current.ref.group if self.current else 0))

    def usage_scanner(self):
        """The reader behind Find usages; it keeps what it read while the project stays open."""
        from .usages import UsageScanner
        if self._usage_scanner is None or self._usage_scanner.project is not self.project:
            formations = {}
            try:
                formations = self.formation_monsters()
            except (OSError, ValueError, KeyError, IndexError) as exc:
                self.output.add("warning", f"Battle formations are missing from Find usages: {exc}")
            self._usage_scanner = UsageScanner(self.project, formations)
        return self._usage_scanner

    def namer(self):
        """Names of the open project's records, switches and so on, read once until a name changes."""
        from .naming import Namer
        if self._namer is None or self._namer.project is not self.project:
            self._namer = Namer(self)
        return self._namer

    def needs_project(self):
        if not self.project:
            messagebox.showinfo("FFArchitect", "Open an extracted folder or project first.", parent=self)
        return self.project is None

    def open_usages(self, target=None, kind="switch"):
        """Find usages, at ``target`` when given."""
        from .usage_window import UsageWindow
        if self.needs_project():
            return None
        window = self.raise_tool_window("usages")
        if window is None:
            window = self.keep_tool_window("usages", UsageWindow(self, target[0] if target else kind))
        if target is not None:
            window.show(target)
        return window

    def open_switches(self):
        """Switches and variables with their names: Find usages, opened at the switches."""
        window = self.open_usages()
        if window is not None:
            window.show(("switch", 0, 0))

    def open_sound_test(self, target=None):
        from .sound_test import SoundTest
        if self.needs_project():
            return None
        window = self.raise_tool_window("sounds")
        if window is None:
            return self.keep_tool_window("sounds", SoundTest(self, target))
        if target is not None:
            window.show(target)
        return window

    def open_own_assets(self):
        """The project's own pictures and sounds beside the game's."""
        from .own_assets_window import OwnAssetsWindow
        if self.needs_project():
            return None
        return self.raise_tool_window("own-assets") or self.keep_tool_window("own-assets", OwnAssetsWindow(self))

    def open_tilesets(self):
        """What the tiles of the tilesets do; opens at the tile that is selected for painting."""
        from .tileset_window import TilesetWindow
        if self.needs_project():
            return None
        ident, look, tile = 0, 0, None
        if self.current:
            slot, tile = self.selected_word() >> 8, self.selected_word() & 255
            ident, look = self.current.info.get(f"mc_id_slot{slot}", 0), self.current.info.get(f"variant_slot{slot}", 0)
        if not 0 <= ident < self.project.tileset_count():
            ident, look, tile = 0, 0, None
        window = self.raise_tool_window("tilesets")
        if window is None:
            try:
                return self.keep_tool_window("tilesets", TilesetWindow(self, ident, look, tile))
            except (OSError, ValueError, KeyError, IndexError) as exc:
                self.error(exc)
                return None
        return window

    def own_assets_changed(self):
        """Pictures or sounds are others now: read them again and draw the open map with them."""
        from .graphics import Graphics
        self.assets = ProjectAssets(self.project)
        self.graphics = Graphics(self.assets)
        self._namer = None
        self.mark_edited()
        if self.current:
            selection = self.event_list.curselection()
            self.show_palette()
            self.render_map()
            self.load_events(selection[0] if selection else None)

    def open_comparison(self):
        """Every change of the project against the original or another version."""
        from .comparison_window import ComparisonWindow
        if self.needs_project():
            return None
        window = self.raise_tool_window("compare")
        return window if window is not None else self.keep_tool_window("compare", ComparisonWindow(self))

    def open_search(self):
        from .search_all import SearchWindow
        if self.needs_project():
            return None
        window = self.raise_tool_window("search")
        if window is None:
            return self.keep_tool_window("search", SearchWindow(self))
        window.entry.focus_set()
        return window

    def open_target(self, target):
        """Open what a name stands for: a record, map, event, message, battle or sound."""
        kind, *rest = target
        if kind in ("characters", "jobs", "items", "magic", "abilities", "commands", "monsters"):
            self.open_database(kind)
            self.database_window.select_record(kind, rest[0])
        elif kind == "formation":
            self.open_formation(*rest)
        elif kind == "map":
            self.open_map_location(rest[0])
        elif kind == "entry":
            if self.open_map_location(rest[0], rest[1]):
                self.open_event_window(rest[1])
        elif kind == "message":
            MessageDialog(self, *rest)
        elif kind in ("song", "jingle", "sound"):
            self.open_sound_test(target)
        else:
            self.open_usages(target)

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
        draft = self.rectangle_start is not None or self.event_form_draft() or self.event_window_draft(key)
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
            window = self.open_event_window(event_index)
            window.tabs.select(0)
            window.select_block(block)
            window.show_selected()
        return True
