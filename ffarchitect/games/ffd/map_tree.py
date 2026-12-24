"""Map tree: chapters (map groups), then maps. Native identity remains the full map key.

The pack level is storage detail and shows only with Advanced on."""
from __future__ import annotations

from tkinter import ttk
from .annotations import entry
from .catalogs import map_label


def group_maps(maps, keys):
    groups = {}
    for key in keys:
        ref = maps[key]
        groups.setdefault(ref.group, {}).setdefault(ref.pack, []).append(key)
    return {bank: {pack: packs[pack] for pack in sorted(packs)}
            for bank, packs in sorted(groups.items())}


def chapter_label(knowledge, bank, count):
    """``Chapter 1: Dawn (123)``; the bank number alone when the chapter has no title."""
    title = knowledge.chapter(bank) if knowledge is not None else ""
    return f"{title} ({count})" if title else f"Bank {bank} ({count})"


class MapTree(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.expanded = set()
        self.seen_groups = set()
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-Button-1>", self.activate_mouse)
        self.tree.bind("<Return>", self.activate)
        self.tree.bind("<<TreeviewOpen>>", self.on_expand)
        self.tree.bind("<<TreeviewClose>>", self.on_collapse)

    def reset(self):
        self.expanded.clear()
        self.seen_groups.clear()
        self.tree.delete(*self.tree.get_children())

    def on_expand(self, _event=None):
        self.expanded.add(self.tree.focus())

    def on_collapse(self, _event=None):
        self.expanded.discard(self.tree.focus())

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if self.app.project is None:
            return
        groups = group_maps(self.app.project.maps, self.app.map_keys)
        filtered = bool(self.app.filter.get().strip() or self.app.favorites_only.get())
        knowledge = getattr(self.app, "knowledge", None)
        advanced = bool(getattr(self.app, "advanced", None) and self.app.advanced.get())
        for bank, packs in groups.items():
            parent = f"bank:{bank}"
            if parent not in self.seen_groups and (len(groups) == 1 or advanced):
                self.expanded.add(parent)
            self.seen_groups.add(parent)
            count = sum(map(len, packs.values()))
            self.tree.insert("", "end", iid=parent, text=chapter_label(knowledge, bank, count),
                             open=filtered or parent in self.expanded)
            for pack, keys in packs.items():
                branch = parent
                if advanced:
                    branch = f"pack:{bank}:{pack}"
                    self.seen_groups.add(branch)
                    self.tree.insert(parent, "end", iid=branch, text=f"Pack {pack} ({len(keys)})",
                                     open=filtered or branch in self.expanded)
                for key in keys:
                    favorite = entry(self.app.project, "map:" + key)["favorite"]
                    text = ("★ " if favorite else "") + map_label(self.app, key)
                    self.tree.insert(branch, "end", iid="map:" + key, text=text)
        self.sync_current()

    def sync_current(self):
        current = self.app.current
        node = "map:" + current.ref.key if current else ""
        if node and self.tree.exists(node):
            parent = self.tree.parent(node)
            while parent:
                self.tree.item(parent, open=True)
                self.expanded.add(parent)
                parent = self.tree.parent(parent)
            self.tree.selection_set(node)
            self.tree.see(node)
        else:
            selected = self.tree.selection()
            if selected:
                self.tree.selection_remove(*selected)

    def activate_mouse(self, event):
        node = self.tree.identify_row(event.y)
        if node.startswith("map:"):
            self.tree.selection_set(node)
            return self.activate()
        return None

    def activate(self, _event=None):
        selected = self.tree.selection()
        if not selected or not selected[0].startswith("map:"):
            return None
        key = selected[0][4:]
        if key in self.app.map_keys and (not self.app.current or self.app.current.ref.key != key):
            self.app.maps.selection_clear(0, "end")
            self.app.maps.selection_set(self.app.map_keys.index(key))
            self.app.select_map()
            self.sync_current()
        return "break"
