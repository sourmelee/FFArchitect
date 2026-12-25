"""Compare: every change of the project against the original, a saved version or another folder, and back."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from time import monotonic
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from ...core.map_surface import ChunkedSurface
from .authoring import FAILURES
from .comparison import Comparison, edit_tables, take_over, without_edits
from .comparison_words import Words, report

STEP_MS = 60              # how long one slice of the reading may hold the window
LATER_MS = 300            # wait after an edit, so that a series of strokes is read once
OPEN_UP_TO = 40           # branches stay open while the list is this short
ORIGINAL, SAVED = "The original files", "The last saved version"
PROJECT, FOLDER = "Another project or version...", "Another extracted folder..."
CHANGED, CURRENT = "#66e5ff", "#ffe060"


def cell_groups(cells) -> list[tuple]:
    """Rectangles (x, y, w, h) around the touching cells of ``cells``, from top to bottom."""
    left, found = set(cells), []
    for start in sorted(cells, key=lambda c: c[::-1]):
        if start not in left:
            continue
        left.discard(start)
        pending, group = [start], [start]
        while pending:
            x, y = pending.pop()
            for near in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if near in left:
                    left.discard(near)
                    pending.append(near)
                    group.append(near)
        xs, ys = zip(*group)
        found.append((min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
    return found


class MapPair(ttk.Frame):
    """One map twice, before and after, scrolled together."""

    def __init__(self, parent):
        super().__init__(parent)
        self.groups, self.at = [], 0
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        self.previous = ttk.Button(bar, text="Previous place", command=lambda: self.go(self.at - 1))
        self.next = ttk.Button(bar, text="Next place", command=lambda: self.go(self.at + 1))
        self.previous.pack(side="left")
        self.next.pack(side="left", padx=6)
        self.note = tk.StringVar(self)
        ttk.Label(bar, textvariable=self.note).pack(side="left")
        self.across = ttk.Scrollbar(self, orient="horizontal", command=lambda *a: self.move("xview", *a))
        self.down = ttk.Scrollbar(self, orient="vertical", command=lambda *a: self.move("yview", *a))
        self.across.pack(side="bottom", fill="x")
        self.down.pack(side="right", fill="y")
        self.canvases, self.surfaces = [], []
        for side in range(2):
            canvas = tk.Canvas(self, background="#252a32", highlightthickness=0, width=200, height=160)
            canvas.pack(side="left", fill="both", expand=True, padx=(0, 4) if side == 0 else 0)
            surface = ChunkedSurface(canvas)
            canvas.configure(xscrollcommand=lambda a, b, s=surface: (self.across.set(a, b), s.schedule()),
                             yscrollcommand=lambda a, b, s=surface: (self.down.set(a, b), s.schedule()))
            canvas.bind("<Configure>", lambda _event, s=surface: s.schedule())
            canvas.bind("<Button-2>", lambda event: self.each("scan_mark", event.x, event.y))
            canvas.bind("<B2-Motion>", lambda event: self.each("scan_dragto", event.x, event.y, 1))
            canvas.bind("<Button-1>", lambda event: self.each("scan_mark", event.x, event.y))
            canvas.bind("<B1-Motion>", lambda event: self.each("scan_dragto", event.x, event.y, 1))
            canvas.bind("<MouseWheel>", lambda event: self.move("yview", "scroll", -2 if event.delta > 0 else 2, "units"))
            canvas.bind("<Button-4>", lambda _event: self.move("yview", "scroll", -2, "units"))
            canvas.bind("<Button-5>", lambda _event: self.move("yview", "scroll", 2, "units"))
            self.canvases.append(canvas)
            self.surfaces.append(surface)

    def each(self, method, *args):
        for canvas in self.canvases:
            getattr(canvas, method)(*args)

    def move(self, axis, *args):
        self.each(axis, *args)

    def show(self, previews, cells):
        for surface, preview in zip(self.surfaces, previews):
            surface.reset(preview.width, preview.height, preview.px, preview.compose)
        self.groups = cell_groups(cells)
        self.go(0)

    def go(self, index):
        self.at = min(max(index, 0), len(self.groups) - 1)
        self.previous.configure(state="normal" if self.at > 0 else "disabled")
        self.next.configure(state="normal" if self.at < len(self.groups) - 1 else "disabled")
        self.note.set(f"Place {self.at + 1} of {len(self.groups)}")
        self.update_idletasks()
        x, y, w, h = self.groups[self.at]
        for canvas, surface in zip(self.canvases, self.surfaces):
            px, (width, height) = surface.px, surface.pixel_size
            canvas.delete("changed")
            for index, (gx, gy, gw, gh) in enumerate(self.groups):
                canvas.create_rectangle(gx * px, gy * px, (gx + gw) * px - 1, (gy + gh) * px - 1, tags="changed",
                                        outline=CURRENT if index == self.at else CHANGED, width=2 if index == self.at else 1)
            canvas.xview_moveto(max(0, (x + w / 2) * px - canvas.winfo_width() / 2) / width)
            canvas.yview_moveto(max(0, (y + h / 2) * px - canvas.winfo_height() / 2) / height)
            surface.refresh()

    def clear(self):
        for canvas, surface in zip(self.canvases, self.surfaces):
            surface.clear()
            canvas.delete("changed")


class ComparisonWindow(tk.Toplevel):
    """``app.tool_window('compare')`` keeps one."""

    def __init__(self, app):
        super().__init__(app)
        self.app, self.project = app, app.project
        self.title("Compare")
        self.geometry("1180x800")
        self.minsize(820, 520)
        self.comparison = self.words = self.steps = self.after_id = None
        self.other_assets = None
        self.other = ORIGINAL
        self.rows, self.branches, self.photos = {}, {}, []
        self.closed, self.opened = set(), set()
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        bar = ttk.Frame(outer)
        bar.pack(fill="x")
        ttk.Label(bar, text="Compare this project with").pack(side="left")
        self.choice = tk.StringVar(self, value=ORIGINAL)
        self.chooser = ttk.Combobox(bar, textvariable=self.choice, state="readonly", width=34)
        self.chooser.pack(side="left", padx=6)
        self.chooser.bind("<<ComboboxSelected>>", lambda _event: self.choose(self.choice.get()))
        ttk.Label(bar, text="Search").pack(side="left", padx=(8, 0))
        self.query = tk.StringVar(self)
        self.search = ttk.Entry(bar, textvariable=self.query)
        self.search.pack(side="left", fill="x", expand=True, padx=6)
        self.query.trace_add("write", lambda *_: self.fill())
        self.save_button = ttk.Button(bar, text="Save as a list...", command=self.save_list)
        self.save_button.pack(side="right")
        self.progress = ttk.Progressbar(outer, mode="determinate")
        foot = ttk.Frame(outer)
        foot.pack(side="bottom", fill="x", pady=(6, 0))
        for text, command in (("Close", self.destroy), ("Redo", app.redo), ("Undo", app.undo)):
            ttk.Button(foot, text=text, command=command).pack(side="right", padx=(6, 0))
        self.note = tk.StringVar(self)
        ttk.Label(foot, textvariable=self.note, wraplength=780, justify="left").pack(side="left", fill="x")
        self.panes = ttk.Panedwindow(outer, orient="vertical")
        self.panes.pack(fill="both", expand=True, pady=(6, 0))
        top, below = ttk.Frame(self.panes), ttk.Frame(self.panes)
        self.panes.add(top, weight=3)
        self.panes.add(below, weight=2)
        buttons = ttk.Frame(top)
        buttons.pack(side="bottom", fill="x", pady=4)
        self.back_button = ttk.Button(buttons, command=self.take_back)
        self.back_button.pack(side="left")
        self.open_button = ttk.Button(buttons, text="Open", command=self.open_change)
        self.open_button.pack(side="left", padx=6)
        self.chosen = tk.StringVar(self)
        ttk.Label(buttons, textvariable=self.chosen).pack(side="left")
        self.tree = ttk.Treeview(top, columns=("before", "after"), show="tree headings", selectmode="extended")
        for name, title, width in (("#0", "What", 380), ("before", ORIGINAL, 360), ("after", "This project", 360)):
            self.tree.heading(name, text=title, anchor="w")
            self.tree.column(name, width=width, minwidth=120)
        scroll = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.show_change())
        self.tree.bind("<Double-Button-1>", self.double_click)
        self.tree.bind("<<TreeviewOpen>>", lambda _event: self.remember_branch(True))
        self.tree.bind("<<TreeviewClose>>", lambda _event: self.remember_branch(False))

        self.heading = tk.StringVar(self)
        ttk.Label(below, textvariable=self.heading, wraplength=1100, justify="left").pack(anchor="w")
        self.titles = ttk.Frame(below)
        self.titles.pack(fill="x")
        self.side_titles = [tk.StringVar(self, value=text) for text in (ORIGINAL, "This project")]
        for column, variable in enumerate(self.side_titles):
            ttk.Label(self.titles, textvariable=variable).grid(row=0, column=column, sticky="w")
            self.titles.columnconfigure(column, weight=1, uniform="side")
        self.texts = ttk.Frame(below)
        self.sides, self.pictures = [], []
        for column in range(2):
            side = ttk.Frame(self.texts)
            side.grid(row=0, column=column, sticky="nsew", padx=(0, 4) if column == 0 else 0)
            self.texts.columnconfigure(column, weight=1, uniform="side")
            picture = ttk.Label(side)
            picture.pack(anchor="w")
            text = tk.Text(side, wrap="word", height=6, width=20, state="disabled", font="TkDefaultFont")
            bar = ttk.Scrollbar(side, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
            text.pack(side="left", fill="both", expand=True)
            text.tag_configure("changed", background="#7a5a10", foreground="#ffffff")
            self.sides.append(text)
            self.pictures.append(picture)
        self.texts.rowconfigure(0, weight=1)
        self.maps = MapPair(below)
        self.texts.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _event: self.destroy())
        for sequence, command in (("<Control-z>", app.undo), ("<Control-y>", app.redo)):
            self.bind(sequence, lambda _event, run=command: None if self.focus_get() is self.search else run())
        self.choose(ORIGINAL)
        self.search.focus_set()

    # ---- the other side -----------------------------------------------------------
    def choices(self) -> list[str]:
        return [ORIGINAL, *([SAVED] if self.app.path is not None else []), PROJECT, FOLDER]

    def choose(self, choice):
        """Take another version as the *before* side."""
        self.chooser.configure(values=self.choices())
        try:
            found = self.version(choice)
        except (*FAILURES, TypeError) as exc:
            messagebox.showerror("Compare", str(exc), parent=self)
            found = None
        if found is None:
            self.choice.set(self.other)
            return
        project, self.other = found
        self.choice.set(self.other)
        same = project.source == self.project.source
        if same:
            self.other_assets = self.app.assets
        else:
            from ffd.services.assets import AssetSource
            self.other_assets = AssetSource(raw_dir=str(project.source))
        self.comparison = Comparison(project, self.project)
        self.closed, self.opened = set(), set()
        self.back_button.configure(text="Put back the original" if self.other == ORIGINAL else f"Take from {self.other_words}")
        self.tree.heading("before", text=self.other)
        self.side_titles[0].set(self.other)
        self.read()

    def version(self, choice):
        """(project, name) of a choice, or None when the user changes their mind."""
        if choice == ORIGINAL:
            return without_edits(self.project), ORIGINAL
        load, open_source = self.app.game.load_project, self.app.game.open_source
        if choice == SAVED:
            return load(Path(self.app.path)), SAVED
        if choice == PROJECT:
            path = filedialog.askopenfilename(parent=self, title="Compare with this project",
                                              filetypes=[*self.app.game.project_filetypes, ("All files", "*")])
            return (load(Path(path)), Path(path).name) if path else None
        if choice == FOLDER:
            path = filedialog.askdirectory(parent=self, title="Compare with this extracted folder")
            return (open_source(Path(path)), f"Folder {Path(path).name}") if path else None
        return None

    @property
    def other_words(self) -> str:
        return self.other[0].lower() + self.other[1:] if self.other in (ORIGINAL, SAVED) else self.other

    # ---- reading ---------------------------------------------------------------------
    def later(self):
        """The project changed: read again soon."""
        self.stop()
        self.after_id = self.after(LATER_MS, self.read)

    def stop(self):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None

    def read(self):
        self.stop()
        self.steps = self.comparison.steps()
        self.read_slice()

    def read_slice(self):
        self.after_id = None
        if self.app.project is not self.project:
            self.destroy()
            return
        until = monotonic() + STEP_MS / 1000
        for done, total in self.steps:
            if monotonic() >= until and done < total:
                self.progress.configure(maximum=max(total, 1), value=done)
                self.progress.pack(fill="x", pady=(6, 0), before=self.panes)
                self.note.set(f"Reading: {done} of {total}")
                self.after_id = self.after(1, self.read_slice)
                return
        self.progress.pack_forget()
        self.words = Words(self.app)
        self.fill()

    def destroy(self):
        self.stop()
        self.maps.clear()
        super().destroy()

    # ---- the list ------------------------------------------------------------------------
    def fill(self):
        """Show the changes that match the search, keeping what is selected and what is open."""
        if self.words is None:
            return
        chosen, top = {change.id for change in self.selected()}, self.tree.yview()[0]
        wanted, shown = self.query.get().casefold().split(), []
        for change in self.comparison.changes:
            groups = self.words.groups(change)
            row = (self.words.title(change), self.words.short(change, change.before), self.words.short(change, change.after))
            text = " ".join([*(title for _key, title in groups), *row]).casefold()
            if all(word in text for word in wanted):
                shown.append((change, groups, row))
        self.tree.delete(*self.tree.get_children())
        self.rows, self.branches, parents = {}, {}, {}
        for change, groups, row in shown:
            parent = ""
            for depth, (key, title) in enumerate(groups):
                path = tuple(key for key, _title in groups[:depth + 1])
                if path not in parents:
                    is_open = (path in self.opened or path not in self.closed
                               and (depth == 0 or bool(wanted) or len(shown) <= OPEN_UP_TO))
                    parents[path] = self.tree.insert(parent, "end", text=title, open=is_open)
                    self.branches[parents[path]] = path
                parent = parents[path]
            self.rows[self.tree.insert(parent, "end", text=row[0], values=row[1:])] = change
        for path, item in parents.items():
            count = len(self.leaves(item))
            self.tree.item(item, text=f"{self.tree.item(item, 'text')}  ({count})")
        items = [item for item, change in self.rows.items() if change.id in chosen]
        self.tree.selection_set(items)
        self.tree.yview_moveto(top)
        every, failed = len(self.comparison.changes), self.comparison.failures
        text = (f"{every} change{'s' if every != 1 else ''} compared with {self.other_words}." if every else
                f"No changes compared with {self.other_words}.")
        if len(shown) != every:
            text += f" {len(shown)} match the search."
        if failed:
            name, reason = next(iter(failed.items()))
            text += f" {len(failed)} could not be compared, for example {name}: {reason}"
        self.note.set(text)
        self.save_button.configure(state="normal" if every else "disabled")
        self.show_change()

    def leaves(self, item) -> list:
        """The changes under a row, or its own."""
        if item in self.rows:
            return [self.rows[item]]
        return [change for child in self.tree.get_children(item) for change in self.leaves(child)]

    def selected(self) -> list:
        """The changes that are selected, themselves or with a branch above them, once each."""
        found = {}
        for item in self.tree.selection():
            found.update((change.id, change) for change in self.leaves(item))
        return list(found.values())

    def remember_branch(self, is_open):
        path = self.branches.get(self.tree.focus())
        if path is not None:
            (self.opened if is_open else self.closed).add(path)
            (self.closed if is_open else self.opened).discard(path)

    # ---- the shown change ---------------------------------------------------------------------
    def show_change(self):
        changes, single = self.selected(), None
        if len(self.tree.selection()) == 1:
            single = self.rows.get(self.tree.selection()[0])
        possible = sum(change.can_take_over for change in changes)
        able = self.project.android.writable and possible > 0
        self.back_button.configure(state="normal" if able else "disabled")
        self.open_button.configure(state="normal" if single and self.words.target(single) else "disabled")
        text = f"{len(changes)} change{'s' if len(changes) != 1 else ''} selected" if changes else ""
        if changes and possible < len(changes):
            text += f", {possible} of them can be put back"
        self.chosen.set(text)
        self.photos = []
        self.maps.clear()
        self.maps.pack_forget()
        self.texts.pack_forget()
        if single is None:
            self.heading.set("" if changes or not self.rows else "Select a change to see both sides.")
            self.write(([], []))
            for picture in self.pictures:
                picture.configure(image="")
            self.texts.pack(fill="both", expand=True)
            return
        place = ", ".join(title for _key, title in self.words.groups(single)[1:])
        remark = self.words.remark(single)
        self.heading.set(f"{place + ': ' if place else ''}{self.words.title(single)}" + (f"\n{remark}" if remark else ""))
        if single.kind == "tiles" and self.show_maps(single):
            return
        images = self.images(single)
        for picture, image in zip(self.pictures, images):
            photo = ImageTk.PhotoImage(image, master=self) if image is not None else ""
            self.photos.append(photo)
            picture.configure(image=photo)
        self.write([self.words.lines(single, value) for value in (single.before, single.after)])
        self.texts.pack(fill="both", expand=True)

    def show_maps(self, change) -> bool:
        from .destination_picker import preview_map
        try:
            previews = [preview_map(side, assets, side.map(change.where[0])) for side, assets in
                        ((self.comparison.left, self.other_assets), (self.project, self.app.assets))]
        except FAILURES as exc:
            self.heading.set(f"{self.heading.get()}\nNo picture of this map: {exc}")
            return False
        self.maps.pack(fill="both", expand=True)
        self.maps.show(previews, change.after)
        return True

    def images(self, change) -> list:
        """A picture for each side where the change has one."""
        from .battle_editor import line_up
        from .graphics import Graphics, fit_image
        from .formations import Formation
        found = []
        for value, assets in ((change.before, self.other_assets), (change.after, self.app.assets)):
            image = None
            try:
                if change.kind == "sprite":
                    graphics = self.app.graphics if assets is self.app.assets else Graphics(assets)
                    header = self.project.effective_events(self.project.map(change.where[0]))
                    from .project import event_offsets
                    at = event_offsets(header)[change.where[1]]
                    image = fit_image(graphics.character(int.from_bytes(value[:2], "big", signed=True), value[2],
                                                         header[at + 40], header[at + 41])[0], 96, 96)
                elif change.kind == "monsters":
                    image = line_up(self.app, Formation(tuple(value)))
                elif change.kind == "battle" and value is not None:
                    image = line_up(self.app, value)
            except FAILURES:
                pass
            found.append(image)
        return found

    def write(self, sides):
        """Both texts, with the lines that the other side does not have marked."""
        for text, lines, others in zip(self.sides, sides, reversed(sides)):
            text.configure(state="normal")
            text.delete("1.0", "end")
            left = list(others)
            for line in lines:
                if line in left:
                    left.remove(line)
                    text.insert("end", line + "\n")
                else:
                    text.insert("end", line, "changed" if len(lines) > 1 or len(others) > 1 else ())
                    text.insert("end", "\n")
            text.configure(state="disabled")

    # ---- actions ---------------------------------------------------------------------------------
    def double_click(self, event):
        if self.tree.identify_row(event.y) in self.rows:
            self.open_change()

    def open_change(self):
        selection = self.tree.selection()
        change = self.rows.get(selection[0]) if selection else None
        target = self.words.target(change) if change else None
        if target is None:
            return
        try:
            if target[0] == "place":
                key, event, block, cells = target[1:]
                self.app.open_map_location(key, event, block, cells)
            elif target[0] == "encounters":
                self.app.open_author("encounters", target[1])
            elif target[0] == "behaviour":
                self.app.open_behaviours(target[1])
            else:
                self.app.open_target(target)
        except FAILURES as exc:
            self.app.error(exc)

    def take_back(self):
        """The *before* side of everything selected, as one step of undo."""
        wanted = {change.id for change in self.selected()}
        if not wanted or self.app.refuse_drafts("changing what these windows show"):
            return
        self.stop()
        changes = [change for change in self.comparison.run() if change.id in wanted and change.can_take_over]
        if not changes:
            self.later()
            return
        before = edit_tables(self.project)
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            take_over(self.project, changes)
        except FAILURES as exc:
            messagebox.showerror("Compare", str(exc), parent=self)
            self.fill()
            return
        finally:
            self.configure(cursor="")
        what = f"{len(changes)} change{'s' if len(changes) != 1 else ''}"
        self.app.remember(("compared", what, (), before, edit_tables(self.project)))
        self.app.restored("compared", what)
        self.app.status.set(f"Took back {what}" if self.other == ORIGINAL else f"Took {what} from {self.other_words}")
        self.read()

    def save_list(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".md", initialfile="changes.md",
                                            filetypes=[("Markdown text", "*.md"), ("All files", "*")])
        if path:
            try:
                Path(path).write_text(report(self.words, self.comparison.changes, self.other_words, self.app.project_name()),
                                      encoding="utf-8")
                self.app.status.set(f"Saved the list of changes: {Path(path).name}")
            except OSError as exc:
                self.app.error(exc)
