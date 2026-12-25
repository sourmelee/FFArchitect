"""Making a game of one's own in the FFD window: changes that touch maps, messages, names and battles at once.

:meth:`GameMaking.change_project` is their one way in: it asks what there is to ask, and the whole change is one
undo step or none.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from tkinter import filedialog, messagebox

from . import ffseraph_library, game_file, new_game, test_play
from .authoring import FAILURES
from .comparison import edit_tables, set_edit_tables

FOR_FFSERAPH = ("This makes files of the game longer or shorter. The project is then for FFSeraph: test play and FFSeraph "
                "builds work, builds for the original game do not. Undo takes it back.")


class GameMaking:
    """Part of the FFD window (``window.App``)."""

    def change_project(self, change, text, title, questions=(), parent=None, event=None):
        """``change()`` changes any part of the project. Returns its result, or None when nothing changed.
        ``event(result)`` = the event of the open map to select afterwards."""
        if self.refuse_drafts("changing the project"):
            return None
        questions, before = list(questions), edit_tables(self.project)
        for_seraph = bool(self.project.structural_changes())
        try:
            found = change()
            after = edit_tables(self.project)
            if after == before:
                return None
            if not for_seraph and self.project.structural_changes():
                questions.append(FOR_FFSERAPH)
            if questions and not messagebox.askokcancel(title, "\n\n".join(questions), parent=parent or self):
                set_edit_tables(self.project, before)
                return None
        except FAILURES as exc:
            set_edit_tables(self.project, before)
            messagebox.showerror(title, str(exc), parent=parent or self)
            return None
        self.remember(("compared", text, (), before, after))
        self.restored("compared", text)
        if event is not None and self.current:
            index = event(found)
            self.load_events(index, preserve_position=False, preserve_trigger=False)
            self.event_list.see(index)
        self.status.set(text)
        return found

    def edit_new_game(self, answer=None):
        """The start of a game of one's own; ``answer`` as from the window."""
        from .new_game_window import NewGameWindow
        if self.needs_project():
            return False
        try:
            new_game.start_event(self.project)
            answer = answer or NewGameWindow(self, self).show()
        except FAILURES as exc:
            self.error(exc)
            return False
        if answer is None:
            return False
        setup, names = answer

        def change():
            for ident, name in names.items():
                self.project.set_record_text("characters", ident, name)
            if setup is None:
                new_game.original_new_game(self.project)
            else:
                new_game.set_new_game(self.project, setup)
            return True
        return self.change_project(change, "Changed how New Game starts" if setup else "New Game is the game's own again",
                                   "New game") is True

    def fill_ready_menu(self, menu, cell=None):
        """The ready-made events, for the menus of the map and of the New event button."""
        from .ready_event_window import FORMS
        for text, form in FORMS:
            menu.add_command(label=f"{text}...", command=lambda form=form: self.new_ready_event(form, cell))
        return menu

    def new_ready_event(self, form=None, cell=None, values=None):
        """A ready-made event at ``cell`` of the open map; ``values`` as from its form. Returns what was made."""
        from . import ready_events
        if self.needs_project() or not self.can_change_events():
            return None
        key, (x, y) = self.current.ref.key, cell or self.event_cell()
        try:
            values = values or form(self, self, (key, x, y)).show()
        except FAILURES as exc:
            self.error(exc)
            return None
        if values is None:
            return None
        return self.change_project(lambda: ready_events.add_ready_event(self.project, key, x, y, values),
                                   f"New {ready_events.WORDS[type(values)]} at {x}, {y} on {key}", "Ready-made event",
                                   event=lambda made: made.event)

    # ---- the game file --------------------------------------------------------------
    def make_game_file(self, answer=None, path=None):
        """Ask what the game is called and make its file, or add it to FFSeraph; ``answer`` as from the window."""
        from .game_file_window import GameFileWindow
        if self.needs_project() or self.refuse_drafts("making a game file"):
            return None
        try:
            answer = answer or GameFileWindow(self, self, game_file.read_details(self.project.game_details)).show()
        except FAILURES as exc:
            self.error(exc)
            return None
        if answer is None:
            return None
        details, where = answer
        if where == "add":
            return self.add_to_ffseraph(details)
        path = path or filedialog.asksaveasfilename(
            parent=self, title="Make a game file", initialfile=game_file.file_name(details), defaultextension=game_file.SUFFIX,
            filetypes=[("FFSeraph games", f"*{game_file.SUFFIX}")])
        if not path:
            return None
        made = self.write_game_file(details, path)
        if made is not None:
            text = (f"{made.path.name} ({max(1, round(made.size / 1024))} KB): {len(made.files)} changed "
                    f"file{'s' if len(made.files) != 1 else ''}, {made.fresh:,} bytes of your own")
            if made.own:
                text += f", {made.own} picture{'s' if made.own != 1 else ''} or sound{'s' if made.own != 1 else ''} of yours"
            self.output.add("info", f"Game file: {made.path}")
            self.status.set(text)
            messagebox.showinfo("Game file", f"{text}.\n\nPlayers add it in FFSeraph's launcher with Add game.\n\nSave the project "
                                "too: it now knows this game, so the next file is an update of it.", parent=self)
        return made

    def write_game_file(self, details, path):
        """Write the file and keep the details in the project. None and a message when it does not work."""
        self.status.set("Making the game file...")
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            made = game_file.make(self.project, details, Path(path))
        except FAILURES as exc:
            self.status.set("No game file was made")
            messagebox.showerror("Game file", str(exc), parent=self)
            return None
        finally:
            self.configure(cursor="")
        self.project.game_details = details.stored()
        self.mark_edited()
        return made

    def add_to_ffseraph(self, details=None):
        """Put the game as it is now into the library of the FFSeraph that Test play uses."""
        if self.needs_project() or self.refuse_drafts("adding the game to FFSeraph"):
            return None
        try:
            details = details or game_file.read_details(self.project.game_details)
            if details is None:
                return self.make_game_file()    # the window has the same button
            game = self.test_play_paths.get("game") or test_play.default_game()
            if not game:
                raise ValueError("Choose the FFSeraph game in Game, Test play first.")
            command = ffseraph_library.launcher(Path(game))
        except FAILURES as exc:
            messagebox.showerror("Add to FFSeraph", str(exc), parent=self)
            return None
        with tempfile.TemporaryDirectory(prefix="ffarchitect-add-") as folder:
            made = self.write_game_file(details, Path(folder) / f"game{game_file.SUFFIX}")
            if made is None:
                return None
            try:
                added = ffseraph_library.add(command, made.path)
            except FAILURES as exc:
                self.status.set("The game was not added to FFSeraph")
                messagebox.showerror("Add to FFSeraph", str(exc), parent=self)
                return None
        text = f"{added['title']} {added['version']}".strip() + " is in FFSeraph's library"
        self.output.add("info", f"{text}: {added['folder']}")
        self.status.set(text)
        if messagebox.askyesno("Add to FFSeraph", f"{text}. Open FFSeraph's launcher now?", parent=self):
            subprocess.Popen(command)
        return added
