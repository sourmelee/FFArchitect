"""The shared editor window: menus, toolbar, docks frame, output, history and workspace.

A game module supplies its own window by subclassing :class:`Shell` (``GameModule.window``)
and filling the extension points below; the shell itself names no game. Alone it opens and
saves a module's project, keeps undo and redo, and shows an empty view.
"""
from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import NamedTuple

from PIL import ImageTk

from . import __version__, games
from .core.output_panel import OutputPanel
from .core.preferences import Workspace, default_path, load_workspace, save_workspace, window_size
from .core.themes import THEMES, apply_theme, guard_theme_changed

FAILURES = (OSError, ValueError, KeyError)


class Draft(NamedTuple):
    """Unapplied input somewhere in the window."""
    title: str
    discard: str             # question before it is thrown away
    what: str                # "Apply or discard <what> before saving."


class Shell(tk.Tk):
    # ---- extension points -------------------------------------------------
    EDIT_TABLES = ("edits",)            # project attributes that hold its unsaved state
    WELCOME_STEPS = ()
    OPEN_FOLDER = "Open extracted folder..."
    DOCK_PX = (540, 380)                # left and right dock widths in the RPG Maker layout
    TOOLBAR = (
        (("open_folder", "Open extracted folder", "open_folder"),
         ("open_project", "Open project", "open_project"),
         ("save", "Save project", "save_project")),
        (("undo", "Undo", "undo"), ("redo", "Redo", "redo")),
    )
    TOOLBAR_ACTIONS = {"open_project": "open_project", "save": "save_project", "undo": "undo", "redo": "redo"}

    def init_panels(self, workspace):
        """Create the variables the docks and menus use; no widget exists yet."""

    def build_left(self, panes):
        """The left dock, or None."""

    def build_center(self, parent):
        """The main view above the Output panel."""
        self.view = ttk.Frame(parent, padding=16)
        self.view.pack(fill="both", expand=True)

    def build_right(self, panes):
        """The right dock, or None."""

    def panels_ready(self, workspace):
        """Every widget exists and the theme is applied."""

    def edit_menu_items(self, menu, add):
        """Entries of the Edit menu after Undo and Redo."""

    def game_menus(self, bar, add):
        """[(label, menu)] between Edit and View."""
        return []

    def view_menu_items(self, menu):
        """Entries of the View menu before Toolbar and Output panel."""

    def research_items(self, menu, add):
        """Entries of the Research menu, shown only with Advanced on; none hides it for good."""

    def toolbar_choices(self, kind):
        """(variable, value -> variable value, command(value)) for a radio group of the toolbar."""
        raise KeyError(kind)

    def drafts(self, saving=False):
        """Every :class:`Draft` in the window; ``saving``: only those the project would lose."""
        return []

    def prepare_project(self, project):
        """Read what the panels need; may raise, and must not change the window."""

    def close_panels(self):
        """The open project is about to be replaced."""

    def show_project(self, prepared):
        """``self.project`` is new: fill the panels from ``prepare_project``'s result."""
        self.status.set(f"Opened {self.project_name()}")

    def restore(self, kind, key, location, old, new, reverse):
        """Undo (``reverse``) or redo one history entry; raise ValueError when it cannot."""
        raise ValueError(f"Unknown history action: {kind}")

    def restored(self, kind, key):
        """Refresh the view after undo or redo."""

    def escape(self, _event=None):
        """Escape in the main window."""

    def advanced_changed(self):
        """The Advanced switch changed, or the window has just been built."""

    def panel_settings(self) -> dict:
        """Workspace fields the module owns."""
        return {}

    def reset_panels(self, defaults):
        """Workspace settings were reset to ``defaults``."""

    def can_close(self):
        """False while something must finish first."""
        return True

    def stop_panels(self):
        """The window is being torn down: cancel timers and child processes."""

    def about_lines(self):
        """Extra lines of the About box."""
        return []

    def place_welcome(self):
        """The parent of the start panel."""
        return self.view

    def welcome_shown(self, frame):
        frame.pack(anchor="nw")

    def welcome_hidden(self):
        """The start panel is about to be destroyed."""

    # ---- construction -----------------------------------------------------
    def __init__(self, workspace_path=None, game=None):
        super().__init__()
        try:
            self.start(workspace_path, game)
        except BaseException:
            tk.Tk.destroy(self)              # a window that failed to start must not stay on the screen
            raise

    def start(self, workspace_path, game):
        guard_theme_changed(self)
        self.game = game if game is not None else games.default_module()
        self.next_window = None             # (game, "source" | "project", path): see gui.main
        self.workspace_path = Path(workspace_path) if workspace_path is not None else default_path()
        workspace, self.workspace_warning = load_workspace(self.workspace_path)
        self.title(f"FFArchitect {__version__}")
        width, height = window_size(workspace, self.winfo_screenwidth(), self.winfo_screenheight())
        self.geometry(f"{width}x{height}")
        self.project = None
        self.path = None
        self.dirty = False
        self.built = None
        self.undo_stack = []
        self.redo_stack = []
        self.saved_state = {}
        self.status = tk.StringVar(self, value="Open an extracted game folder or an FFArchitect project.")
        self.compatibility_status = tk.StringVar(self, value="No source selected")
        self.cell_info = tk.StringVar(self, value="")       # what is under the pointer
        self.target_info = tk.StringVar(self, value="")     # active target and evidence label
        self.show_toolbar = tk.BooleanVar(self, value=workspace.show_toolbar)
        self.advanced = tk.BooleanVar(self, value=workspace.advanced)
        self.show_output = tk.BooleanVar(self, value=workspace.show_output)
        self.theme_choice = tk.StringVar(self, value=workspace.theme)
        self.layout_choice = tk.StringVar(self, value=workspace.layout)
        self.tool_windows = {}              # single-instance, non-modal tool windows
        self.shortcut_overrides = dict(workspace.shortcuts)
        self.init_panels(workspace)
        self.build_window()
        if self.workspace_path.is_file() and self.workspace_warning is None:
            apply_theme(self, workspace.theme)
        self.panels_ready(workspace)
        self.toggle_toolbar()
        if self.workspace_warning:
            self.status.set("Workspace settings could not be loaded; defaults are active. "
                            "Use View → Save workspace settings to replace the invalid file.")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.welcome_frame = None
        self.show_welcome()

    def build_window(self):
        self.menu_shortcuts = []    # (menu, label, action): accelerators follow the keymap
        self.bind("<Escape>", self.escape)
        self.bound_shortcuts = []
        self.bind_shortcuts()
        bar = ttk.Frame(self, padding=4)
        self.toolbar = bar
        bar.pack(fill="x")
        self.toolbar_icons = []
        self.layout = self.layout_choice.get()
        if self.layout == "rpgmaker":
            self.build_icon_toolbar(bar)
        else:
            for group in self.TOOLBAR:
                if not isinstance(group[0], str):
                    for _icon, tip, method in group:
                        ttk.Button(bar, text=tip, command=lambda m=method: getattr(self, m)()).pack(side="left", padx=2)
        footer = ttk.Frame(self, padding=4)
        footer.pack(side="bottom", fill="x")
        ttk.Label(footer, textvariable=self.status).pack(side="left")
        ttk.Label(footer, textvariable=self.compatibility_status).pack(side="left", padx=12)
        ttk.Label(footer, textvariable=self.target_info).pack(side="right", padx=(12, 0))
        ttk.Label(footer, textvariable=self.cell_info).pack(side="right")
        panes = ttk.Panedwindow(self, orient="horizontal")
        self.workspace_panes = panes
        panes.pack(fill="both", expand=True)
        left = self.build_left(panes)
        center = ttk.Frame(panes)
        right = self.build_right(panes)
        for dock, weight in ((left, 1), (center, 5), (right, 2)):
            if dock is not None:
                panes.add(dock, weight=weight)
        self._sashes_applied = left is None or right is None
        if self.layout == "rpgmaker" and not self._sashes_applied:
            # Apply the dock widths once the panes have a real size.
            panes.bind("<Configure>", self._first_pane_size, add="+")
        # The view above, the Output panel below.
        self.center_split = ttk.Panedwindow(center, orient="vertical")
        self.center_split.pack(fill="both", expand=True)
        view = ttk.Frame(self.center_split)
        self.center_split.add(view, weight=5)
        self.output = OutputPanel(self.center_split)
        if self.show_output.get():
            self.center_split.add(self.output, weight=1)
        self.status.trace_add("write", lambda *_: self.output.add("info", self.status.get()))
        self.build_center(view)
        self.build_menus()
        self.apply_advanced()

    def toolbar_tip(self, name, tip):
        action = self.TOOLBAR_ACTIONS.get(name)
        return (lambda: f"{tip} ({self.shortcut_label(action)})") if action else tip

    def build_icon_toolbar(self, bar):
        """RPG Maker-style icon toolbar (original 16 px icons, whole-number scale)."""
        from .core.icons import icon, ui_scale
        from .core.tooltips import Tooltip
        scale = ui_scale(float(self.tk.call("tk", "scaling")))
        self.toolbar_buttons = {}

        def image(name):
            photo = ImageTk.PhotoImage(icon(name, scale), master=bar)
            self.toolbar_icons.append(photo)
            return photo

        for index, group in enumerate(self.TOOLBAR):
            if index:
                ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=4)
            if isinstance(group[0], str):
                kind, items = group
                variable, convert, command = self.toolbar_choices(kind)
                for name, tip, value in items:
                    widget = ttk.Radiobutton(bar, image=image(name), variable=variable, value=convert(value),
                                             style="Toolbutton", command=lambda v=value, c=command: c(v))
                    widget.pack(side="left", padx=1)
                    Tooltip(widget, self.toolbar_tip(name, tip))
                    self.toolbar_buttons[name] = widget
            else:
                for name, tip, method in group:
                    widget = ttk.Button(bar, image=image(name), style="Toolbutton",
                                        command=lambda m=method: getattr(self, m)())
                    widget.pack(side="left", padx=1)
                    Tooltip(widget, self.toolbar_tip(name, tip))
                    self.toolbar_buttons[name] = widget

    def _first_pane_size(self, event):
        if not self._sashes_applied and event.width > sum(self.DOCK_PX):
            self._sashes_applied = True
            self.after_idle(self.apply_layout_sashes)

    def apply_layout_sashes(self):
        """RPG Maker layout: fixed docks, the view takes the remaining width."""
        panes = self.workspace_panes
        width = panes.winfo_width()
        if width < 2:                      # not mapped yet (withdrawn or still starting)
            return
        try:
            panes.sashpos(0, self.DOCK_PX[0])
            panes.sashpos(1, max(self.DOCK_PX[0] + 200, width - self.DOCK_PX[1]))
        except tk.TclError:
            pass

    def build_menus(self):
        """File and Edit, the module's own menus, then View, Research (with Advanced on) and Help."""
        menu = tk.Menu(self, tearoff=False)          # Tk 8.6 gives it a tear-off entry otherwise
        self.menu_bar = menu
        self.menu_shortcuts = []

        def add(target, label, command, action=None):
            target.add_command(label=label, command=command)
            if action:
                self.menu_shortcuts.append((target, label, action))

        file_menu = tk.Menu(menu, tearoff=False)
        add(file_menu, self.OPEN_FOLDER, self.open_folder)
        add(file_menu, "Open project...", self.open_project, "open_project")
        add(file_menu, "Save project", self.save_project, "save_project")
        add(file_menu, "Save project as...", lambda: self.save_project(save_as=True))
        if len(games.modules()) > 1:
            file_menu.add_separator()
            add(file_menu, "Choose game...", self.choose_game)
        file_menu.add_separator()
        add(file_menu, "Exit", self.close)
        menu.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(menu, tearoff=False)
        add(edit_menu, "Undo", self.undo, "undo")
        add(edit_menu, "Redo", self.redo, "redo")
        self.edit_menu_items(edit_menu, add)
        menu.add_cascade(label="Edit", menu=edit_menu)

        for label, game_menu in self.game_menus(menu, add):
            menu.add_cascade(label=label, menu=game_menu)

        view_menu = tk.Menu(menu, tearoff=False)
        theme_menu = tk.Menu(view_menu, tearoff=False)
        for theme in THEMES:
            theme_menu.add_radiobutton(label=theme, variable=self.theme_choice, value=theme,
                                       command=lambda: apply_theme(self, self.theme_choice.get()))
        view_menu.add_cascade(label="Theme", menu=theme_menu)
        layout_menu = tk.Menu(view_menu, tearoff=False)
        for value, label in (("classic", "Classic (text buttons)"),
                             ("rpgmaker", "RPG Maker (icons, docks left and right)")):
            layout_menu.add_radiobutton(label=label, variable=self.layout_choice, value=value,
                                        command=self.change_layout)
        view_menu.add_cascade(label="Layout", menu=layout_menu)
        view_menu.add_separator()
        self.view_menu_items(view_menu)
        view_menu.add_checkbutton(label="Toolbar", variable=self.show_toolbar, command=self.toggle_toolbar)
        view_menu.add_checkbutton(label="Output panel", variable=self.show_output, command=self.toggle_output)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Advanced (evidence, raw bytes, storage detail)", variable=self.advanced,
                                  command=self.toggle_advanced)
        view_menu.add_separator()
        add(view_menu, "Keyboard shortcuts...", self.open_shortcuts)
        add(view_menu, "Save workspace settings", self.save_workspace_now)
        add(view_menu, "Reset workspace settings...", self.reset_workspace)
        menu.add_cascade(label="View", menu=view_menu)

        research = tk.Menu(menu, tearoff=False)
        self.research_items(research, add)
        self.research_menu = research

        help_menu = tk.Menu(menu, tearoff=False)
        add(help_menu, "About FFArchitect", self.show_about)
        self.help_menu = help_menu
        menu.add_cascade(label="Help", menu=help_menu)
        self.config(menu=menu)
        self.show_research_menu()
        for target, label, action in self.menu_shortcuts:
            target.entryconfigure(target.index(label), accelerator=self.shortcut_label(action))

    def menu_labels(self):
        """Top-level menu titles, left to right."""
        return [self.menu_bar.entrycget(index, "label") for index in range(self.menu_bar.index("end") + 1)]

    def show_research_menu(self):
        """The Research menu sits before Help, only with Advanced on and something in it."""
        if self.research_menu.index("end") is None:
            return
        labels = self.menu_labels()
        if self.advanced.get() and "Research" not in labels:
            self.menu_bar.insert_cascade(labels.index("Help"), label="Research", menu=self.research_menu)
        elif not self.advanced.get() and "Research" in labels:
            self.menu_bar.delete(labels.index("Research"))

    def show_about(self):
        lines = [f"FFArchitect {__version__}", *self.about_lines(), f"Game module: {self.game.title}"]
        messagebox.showinfo("About FFArchitect", "\n".join(lines) + "\n\nA preservation-first editor for your own "
                            "extracted game data. Not an official Square Enix product.", parent=self)

    # ---- messages and shortcuts -------------------------------------------
    @staticmethod
    def set_text(widget, text):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", text)
        widget.config(state="disabled")

    def error(self, exc):
        self.output.add("error", str(exc))
        messagebox.showerror("FFArchitect", str(exc), parent=self)

    def toggle_output(self):
        panes = self.center_split.panes()
        shown = str(self.output) in [str(p) for p in panes]
        if self.show_output.get() and not shown:
            self.center_split.add(self.output, weight=1)
        elif not self.show_output.get() and shown:
            self.center_split.forget(self.output)

    def shortcut_commands(self):
        """{action: command}; an action of ``core.shortcuts`` without a command here stays unbound."""
        return {"open_project": self.open_project, "save_project": self.save_project,
                "undo": self.undo, "redo": self.redo}

    def bind_shortcuts(self):
        """(Re)bind the keymap: RPG Maker-style defaults plus workspace overrides."""
        from .core.shortcuts import ACTIONS, merged
        for sequence in self.bound_shortcuts:
            self.unbind(sequence)
        self.bound_shortcuts = []
        commands = self.shortcut_commands()
        for action, sequence in merged(self.shortcut_overrides).items():
            command = commands.get(action)
            if command is None:
                continue
            handler = self._history_shortcut if ACTIONS[action][2] == "history" else self._shortcut
            self.bind(sequence, lambda _event, c=command, h=handler: h(c))
            self.bound_shortcuts.append(sequence)
        for menu, label, action in getattr(self, "menu_shortcuts", ()):
            menu.entryconfigure(menu.index(label), accelerator=self.shortcut_label(action))

    def shortcut_label(self, action):
        from .core.shortcuts import display, merged
        return display(merged(self.shortcut_overrides)[action])

    def _shortcut(self, command):
        command()
        return "break"

    def _history_shortcut(self, command):
        focused = self.focus_get()
        if focused and focused.winfo_class() in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "Text"):
            return None
        return self._shortcut(command)

    # ---- project ----------------------------------------------------------
    def project_name(self):
        if self.path:
            return self.path.name
        return Path(self.project.source).name if self.project else "No project"

    def update_title(self):
        self.title(f"{'*' if self.dirty else ''}{self.project_name()} - FFArchitect {__version__}")

    def edit_state(self):
        return {name: getattr(self.project, name) for name in self.EDIT_TABLES}

    def mark_saved(self):
        self.saved_state = copy.deepcopy(self.edit_state())
        self.dirty = False

    def mark_edited(self):
        self.dirty = self.edit_state() != self.saved_state
        self.built = None
        self.update_title()

    def can_discard(self):
        for draft in self.drafts():
            if not messagebox.askyesno(draft.title, draft.discard, parent=self):
                return False
        return not self.dirty or messagebox.askyesno("Unsaved edits", "Discard unsaved project edits?", parent=self)

    def refuse_drafts(self, action):
        """Tell the user about unapplied input and return True, or return False."""
        for draft in self.drafts(saving=True):
            messagebox.showinfo(draft.title, f"Apply or discard {draft.what} before {action}.", parent=self)
            return True
        return False

    def set_project(self, project, path=None):
        prepared = self.prepare_project(project)
        self.close_panels()
        self.project, self.path = project, path
        self.built = None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.mark_saved()
        self.hide_welcome()
        self.update_title()
        self.show_project(prepared)

    def open_folder(self):
        if not self.can_discard():
            return
        path = filedialog.askdirectory(parent=self, title=self.game.source_prompt)
        if path:
            try:
                game = games.module_for(Path(path), self.game)
                if game is not self.game:
                    self.switch_game(game, "source", Path(path))
                    return
                self.load_path("source", Path(path))
            except FAILURES as exc:
                self.error(exc)

    def open_project(self):
        if not self.can_discard():
            return
        path = filedialog.askopenfilename(parent=self, filetypes=[*self.game.project_filetypes, ("All files", "*")])
        if path:
            try:
                game = games.module_for_project(Path(path))
                if game is not self.game:
                    self.switch_game(game, "project", Path(path))
                    return
                self.load_path("project", Path(path))
            except (*FAILURES, TypeError) as exc:
                self.error(exc)

    def load_path(self, kind, path):
        """A module may read large folders in the background before replacing the project."""
        if kind == "project":
            self.set_project(self.game.load_project(path), path)
        else:
            self.set_project(self.game.open_source(path))

    def choose_game(self):
        """Pick another registered game; it gets its own window in place of this one."""
        from .core.pickers import choose_label
        choices = {f"{game.title} ({', '.join(game.platforms)})": game for game in games.modules()}
        current = next((label for label, game in choices.items() if game is self.game), "")
        label = choose_label(self, "Choose game", choices, current)
        if label is not None and choices[label] is not self.game and self.can_discard():
            self.switch_game(choices[label])

    def switch_game(self, game, kind=None, path=None):
        """Close this window; ``gui.main`` opens ``game``'s own. Callers have asked about unsaved work."""
        if not self.can_close():
            return
        self.next_window = (game, kind, path)
        self.game = game                    # remembered in the workspace
        if self.workspace_warning is None:
            self.save_workspace_quietly()
        self.destroy()

    def save_project(self, save_as=False):
        if not self.project or self.refuse_drafts("saving"):
            return
        path = None if save_as else self.path
        path = path or filedialog.asksaveasfilename(parent=self, defaultextension=".ffarchitect",
                                                    filetypes=[("FFArchitect project", "*.ffarchitect")])
        if path:
            try:
                self.project.save(Path(path))
                self.path = Path(path)
                self.mark_saved()
                self.update_title()
                self.status.set(f"Saved project: {self.path.name}")
            except (OSError, ValueError) as exc:
                self.error(exc)

    # ---- history ----------------------------------------------------------
    def remember(self, action):
        """Record an applied edit: (kind, key, location, old value, new value)."""
        self.undo_stack.append(action)
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.mark_edited()

    def apply_history(self, stack, other, reverse):
        if not self.project or not stack:
            return
        action = stack[-1]
        kind, key = action[:2]
        try:
            self.restore(*action, reverse)
            stack.pop()
            other.append(action)
            self.mark_edited()
            self.restored(kind, key)
            self.status.set(f"{'Undid' if reverse else 'Redid'} {kind} edit on {key}")
        except FAILURES as exc:
            self.error(exc)

    def undo(self):
        self.apply_history(self.undo_stack, self.redo_stack, True)

    def redo(self):
        self.apply_history(self.redo_stack, self.undo_stack, False)

    # ---- start panel ------------------------------------------------------
    def show_welcome(self):
        """Start panel, shown whenever no project is open."""
        if self.project is not None or self.welcome_frame is not None:
            return
        frame = ttk.Frame(self.place_welcome(), padding=16)
        heading = tkfont.nametofont("TkDefaultFont", root=self).copy()
        heading.configure(size=max(12, abs(int(heading.cget("size"))) + 4), weight="bold")
        self.welcome_font = heading
        ttk.Label(frame, text="Welcome to FFArchitect", font=heading).pack(anchor="w")
        for number, text in enumerate(self.WELCOME_STEPS, 1):
            ttk.Label(frame, text=f"{number}. {text}", wraplength=520, justify="left").pack(anchor="w", pady=4)
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(buttons, text=self.OPEN_FOLDER, command=self.open_folder).pack(side="left")
        ttk.Button(buttons, text="Open project...", command=self.open_project).pack(side="left", padx=8)
        self.welcome_frame = frame
        self.welcome_shown(frame)

    def hide_welcome(self):
        if self.welcome_frame is not None:
            self.welcome_hidden()
            self.welcome_frame.destroy()
            self.welcome_frame = None

    # ---- workspace --------------------------------------------------------
    def workspace_settings(self):
        # A withdrawn/minimized window may report 1x1; do not persist that.
        previous, _ = load_workspace(self.workspace_path)
        width = self.winfo_width()
        height = self.winfo_height()
        return Workspace(**{
            "theme": self.theme_choice.get(), "show_toolbar": self.show_toolbar.get(),
            "layout": self.layout_choice.get(), "show_output": self.show_output.get(),
            "shortcuts": dict(self.shortcut_overrides), "advanced": self.advanced.get(),
            "modules": previous.modules,
            "game": "" if self.game is games.default_module() else self.game.key,
            "width": width if width >= 320 else previous.width,
            "height": height if height >= 240 else previous.height,
            **{name: getattr(previous, name) for name in ("grouped_maps", "show_overview", "show_grid",
                                                          "show_event_sprites", "zoom")},
            **self.panel_settings()})

    def toggle_toolbar(self):
        if self.show_toolbar.get():
            self.toolbar.pack(fill="x", before=self.workspace_panes)
        else:
            self.toolbar.pack_forget()

    def change_layout(self):
        """Save the chosen layout; it is applied the next time FFArchitect starts."""
        try:
            save_workspace(self.workspace_path, self.workspace_settings())
        except (OSError, ValueError) as exc:
            self.error(exc)
            return
        if self.layout_choice.get() == self.layout:
            self.status.set("Layout unchanged")
        else:
            self.status.set("Layout saved; restart FFArchitect to apply it")

    def save_workspace_quietly(self):
        """Persist workspace settings, reporting a failure in the Output panel only."""
        try:
            save_workspace(self.workspace_path, self.workspace_settings())
            return True
        except (OSError, ValueError) as exc:
            self.output.add("error", f"Workspace settings not saved: {exc}")
            return False

    def open_shortcuts(self):
        from .core.shortcut_dialog import ShortcutDialog
        if self.raise_tool_window("shortcuts") is None:
            self.keep_tool_window("shortcuts", ShortcutDialog(self))

    def save_workspace_now(self):
        try:
            save_workspace(self.workspace_path, self.workspace_settings())
            self.workspace_warning = None
            self.status.set("Saved local workspace settings")
        except (OSError, ValueError) as exc:
            self.error(exc)

    def reset_workspace(self):
        if not messagebox.askyesno("Reset workspace settings",
                                   "Restore default view settings? An unfinished tile rectangle will be cancelled.",
                                   parent=self):
            return
        defaults = Workspace()
        self.theme_choice.set(defaults.theme)
        apply_theme(self, defaults.theme)
        self.show_toolbar.set(defaults.show_toolbar)
        self.layout_choice.set(defaults.layout)
        self.show_output.set(defaults.show_output)
        self.toggle_output()
        self.advanced.set(defaults.advanced)
        self.shortcut_overrides = {}
        self.bind_shortcuts()
        self.reset_panels(defaults)
        self.toggle_toolbar()
        width, height = window_size(defaults, self.winfo_screenwidth(), self.winfo_screenheight())
        self.geometry(f"{width}x{height}")
        self.update_idletasks()
        self.save_workspace_now()

    def apply_advanced(self):
        self.show_research_menu()
        self.advanced_changed()

    def toggle_advanced(self):
        """Show or hide technical detail everywhere it is optional."""
        self.apply_advanced()
        self.status.set("Advanced detail shown" if self.advanced.get() else "Simple view")

    # ---- tool windows and closing -----------------------------------------
    def tool_window(self, key):
        """The open single-instance tool window for ``key``, or None."""
        window = self.tool_windows.get(key)
        try:
            return window if window is not None and window.winfo_exists() else None
        except tk.TclError:
            return None

    def keep_tool_window(self, key, window):
        """Register ``window`` as the one ``key`` window, closing a previous read-only one."""
        previous = self.tool_window(key)
        if previous is not None and previous is not window:
            previous.destroy()
        self.tool_windows[key] = window
        return window

    def raise_tool_window(self, key):
        window = self.tool_window(key)
        if window is None:
            return None
        window.deiconify()
        window.lift()
        window.focus_force()
        return window

    def close(self):
        if not self.can_close() or not self.can_discard():
            return
        # Preserve a corrupt/newer preference file until explicitly replaced.
        if self.workspace_warning is None:
            try:
                save_workspace(self.workspace_path, self.workspace_settings())
            except (OSError, ValueError) as exc:
                if not messagebox.askyesno("Workspace settings not saved",
                                           f"{exc}\n\nExit without saving workspace settings?", parent=self):
                    return
        self.destroy()

    def destroy(self):
        """Cancel preview work on every root teardown, not only menu exit."""
        if getattr(self, "_destroying", False):
            return
        self._destroying = True
        self.stop_panels()
        # Flush Tk's deferred geometry/theme notifications while its root
        # and child widgets are still alive. Do not process timed events.
        self.update_idletasks()
        super().destroy()
