"""Find usages: what exists on the left, where it is used on the right."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .naming import SOUND_BANKS, Namer, annotation_key
from .usages import KINDS

STEP_MS = 60              # how long one slice of the scan may hold the window
MAX_ROWS = 3000


def natural(target):
    """Sort key: map keys by their numbers, everything else as it is."""
    return tuple(tuple(map(int, part.split(":"))) if isinstance(part, str) and ":" in part else (part,)
                 for part in target[1:])


def switch_hint(index, target, namer) -> str:
    """What a switch without a name evidently is: the chest that sets it."""
    for use in index.of(target):
        if use.role.startswith("chest opened"):
            place = namer.name(("map", use.map_key))
            return f"Chest in {place}"
    return ""


class UsageWindow(tk.Toplevel):
    """``app.tool_window('usages')`` keeps one; :meth:`show` points it at a target."""

    def __init__(self, app, kind="switch"):
        super().__init__(app)
        self.app, self.project = app, app.project
        self.title("Find usages")
        self.geometry("1120x680")
        self.minsize(760, 420)
        self.namer = Namer(app)
        self.index = None
        self.wanted = None
        self.after_id = None
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        bar = ttk.Frame(outer)
        bar.pack(fill="x")
        ttk.Label(bar, text="Show").pack(side="left")
        self.kinds = {title: key for key, title in KINDS.items()}
        self.kind = tk.StringVar(self, value=KINDS[kind])
        chooser = ttk.Combobox(bar, textvariable=self.kind, values=tuple(self.kinds), state="readonly", width=20)
        chooser.pack(side="left", padx=6)
        chooser.bind("<<ComboboxSelected>>", lambda _event: self.fill())
        ttk.Label(bar, text="Search").pack(side="left")
        self.query = tk.StringVar(self)
        search = ttk.Entry(bar, textvariable=self.query, width=30)
        search.pack(side="left", padx=6)
        self.query.trace_add("write", lambda *_: self.fill())
        self.which = tk.StringVar(self, value="All")
        only = ttk.Combobox(bar, textvariable=self.which, values=("All", "Used", "No use found", "Named by me"),
                            state="readonly", width=14)
        only.pack(side="left")
        only.bind("<<ComboboxSelected>>", lambda _event: self.fill())
        self.refresh_button = ttk.Button(bar, text="Read again", command=self.scan)
        self.refresh_button.pack(side="right")
        self.progress = ttk.Progressbar(outer, mode="determinate")
        self.note = tk.StringVar(self)
        ttk.Label(outer, textvariable=self.note).pack(side="bottom", anchor="w", pady=(4, 0))
        panes = ttk.Panedwindow(outer, orient="horizontal")
        self.panes = panes
        panes.pack(fill="both", expand=True, pady=(6, 0))
        left, right = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(left, weight=2)
        panes.add(right, weight=3)
        buttons = ttk.Frame(left)
        buttons.pack(side="bottom", fill="x", pady=(4, 0))
        self.name_button = ttk.Button(buttons, text="Name and notes...", command=self.rename)
        self.name_button.pack(side="left")
        self.play_button = ttk.Button(buttons, text="Listen...", command=self.listen)
        self.targets = self._tree(left, (("uses", "Uses", 60),), "Name", 300)
        self.targets.bind("<<TreeviewSelect>>", lambda _event: self.show_uses())
        self.targets.bind("<Double-Button-1>", lambda _event: self.rename())
        below = ttk.Frame(right)
        below.pack(side="bottom", fill="x", pady=(4, 0))
        self.open_button = ttk.Button(below, text="Open", command=self.open_use)
        self.open_button.pack(side="left")
        self.count = tk.StringVar(self)
        ttk.Label(below, textvariable=self.count).pack(side="left", padx=8)
        self.uses = self._tree(right, (("event", "Event", 60), ("block", "Block", 55), ("how", "How", 190)), "Where", 260)
        self.uses.bind("<Double-Button-1>", lambda _event: self.open_use())
        self.uses.bind("<Return>", lambda _event: self.open_use())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.rows, self.use_rows = {}, {}
        self.fill()
        self.scan()
        search.focus_set()

    def _tree(self, parent, columns, heading, width):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=[key for key, _title, _width in columns], show="tree headings",
                            selectmode="browse")
        tree.heading("#0", text=heading)
        tree.column("#0", width=width, stretch=True)
        for key, title, size in columns:
            tree.heading(key, text=title)
            tree.column(key, width=size, stretch=key == "how")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    # Reading the maps ------------------------------------------------------
    def scan(self):
        """Read every map whose edits changed, a slice at a time so that the window stays usable."""
        if self.after_id is not None or self.app.project is not self.project:
            return
        scanner = self.app.usage_scanner()
        self.refresh_button.configure(state="disabled")
        self.progress.pack(fill="x", pady=(6, 0), before=self.panes)
        self.steps = scanner.steps()
        self.after_id = self.after(1, self.scan_slice, scanner)

    def scan_slice(self, scanner):
        from time import monotonic
        self.after_id = None
        if self.app.project is not self.project:
            self.destroy()
            return
        until = monotonic() + STEP_MS / 1000
        for done, total in self.steps:
            if monotonic() >= until:
                self.progress.configure(maximum=max(total, 1), value=done)
                self.note.set(f"Reading maps: {done} of {total}")
                self.after_id = self.after(1, self.scan_slice, scanner)
                return
        self.progress.pack_forget()
        self.refresh_button.configure(state="normal")
        self.index = scanner.index()
        failed = f"; {len(self.index.failures)} could not be read" if self.index.failures else ""
        self.note.set(f"{self.index.maps} maps read{failed}. The program itself can use things too: "
                      "no use found is not proof that something is unused.")
        self.fill()
        if self.wanted is not None:
            self.show(self.wanted)

    def destroy(self):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None
        super().destroy()

    # Lists -------------------------------------------------------------------
    def selected(self):
        selection = self.targets.selection()
        return self.rows.get(selection[0]) if selection else None

    def label(self, target):
        text = self.namer.label(target)
        if self.index is not None and target[0] == "switch" and not self.namer.name(target):
            hint = switch_hint(self.index, target, self.namer)
            if hint:
                return f"{text} — {hint}"
        return text

    def fill(self):
        previous = self.selected()
        kind = self.kinds[self.kind.get()]
        targets = dict.fromkeys(self.namer.every(kind))
        if self.index is not None:
            targets.update(dict.fromkeys(self.index.targets(kind)))
        words, which = self.query.get().casefold().split(), self.which.get()
        self.targets.delete(*self.targets.get_children())
        self.rows = {}
        shown = matching = 0
        for target in sorted(targets, key=natural):
            uses = len(self.index.of(target)) if self.index is not None else None
            if which == "Used" and not uses or which == "No use found" and uses != 0:
                continue
            if which == "Named by me":
                from .annotations import entry
                key = annotation_key(target)
                if key is None or not entry(self.project, key)["name"]:
                    continue
            text = self.label(target)
            if words and not all(word in text.casefold() for word in words):
                continue
            matching += 1
            if shown < MAX_ROWS:
                shown += 1
                item = self.targets.insert("", "end", text=text, values=("" if uses is None else uses,))
                self.rows[item] = target
        if matching > shown:
            self.targets.insert("", "end", text=f"… {matching - shown} more: search to narrow the list")
        if previous is not None:
            self.select(previous)
        self.show_uses()

    def select(self, target):
        item = next((item for item, row in self.rows.items() if row == target), None)
        if item is None:
            return False
        self.targets.selection_set(item)
        self.targets.focus(item)
        self.targets.see(item)
        return True

    def show(self, target):
        """Point the window at ``target``; it stays wanted until the maps have been read."""
        self.wanted = target if self.index is None else None
        self.which.set("All")
        self.query.set("")
        self.kind.set(KINDS[target[0]])
        self.fill()
        if not self.select(target):
            self.query.set(":".join(map(str, target[1:])))
            self.select(target)
        self.show_uses()

    def show_uses(self):
        target = self.selected()
        self.uses.delete(*self.uses.get_children())
        self.use_rows = {}
        self.name_button.configure(state="normal" if target and annotation_key(target) else "disabled")
        if target and target[0] in SOUND_BANKS:
            self.play_button.pack(side="left", padx=4)
        else:
            self.play_button.pack_forget()
        self.open_button.configure(state="disabled")
        if target is None or self.index is None:
            self.count.set("" if target is None else "Reading the maps...")
            return
        uses = self.index.of(target)
        for use in uses[:MAX_ROWS]:
            item = self.uses.insert("", "end", text=self.where(use), values=(
                "" if use.event_id is None else use.event_id, "" if use.block is None else use.block, use.role))
            self.use_rows[item] = use
        self.count.set(f"{len(uses)} use{'s' if len(uses) != 1 else ''}"
                       + (f", the first {MAX_ROWS} shown" if len(uses) > MAX_ROWS else ""))
        if uses:
            self.open_button.configure(state="normal")

    def where(self, use):
        if use.record is not None:
            return self.namer.label(use.record)
        return self.namer.label(("map", use.map_key))

    # Actions -------------------------------------------------------------------
    def open_use(self):
        selection = self.uses.selection() or self.uses.get_children()[:1]
        use = self.use_rows.get(selection[0]) if selection else None
        if use is None:
            return
        try:
            if self.app.project is not self.project:
                raise ValueError("The project changed; open Find usages again")
            if use.record is not None:
                self.app.open_target(use.record)
            else:
                self.app.open_map_location(use.map_key, use.event, use.block, stale="Choose Read again.")
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.app.error(exc)

    def rename(self):
        target = self.selected()
        key = annotation_key(target) if target else None
        if key is None:
            return
        from .annotation_gui import edit_annotation
        edit_annotation(self.app, key, self.namer.label(target))      # refresh_annotations updates this window

    def listen(self):
        target = self.selected()
        if target and target[0] in SOUND_BANKS:
            self.app.open_sound_test(target)

    def names_changed(self):
        self.namer = Namer(self.app)
        self.fill()
