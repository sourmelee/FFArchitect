"""Start the editor: one window at a time, supplied by the game module in use."""
from __future__ import annotations

import importlib

from . import games
from .core.preferences import default_path, load_workspace

# Names other code and local scripts still take from here; the classes live with their game.
_MOVED = {"App": "window", "MessageDialog": "message_dialog", "CommandDialog": "command_dialog",
          "AppearanceDialog": "event_dialogs", "MovementDialog": "event_dialogs", "SpriteDialog": "event_dialogs"}


def __getattr__(name):
    if name in _MOVED:
        return getattr(importlib.import_module(f"{__package__}.games.ffd.{_MOVED[name]}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def main(workspace_path=None):
    """Open the last used game's window; another game's window replaces it on request."""
    workspace, _warning = load_workspace(workspace_path or default_path())
    request = (games.find(workspace.game) or games.default_module(), None, None)
    while request is not None:
        game, kind, path = request
        window = game.open_window(workspace_path)
        if kind is not None:
            window.after_idle(open_path, window, kind, path)
        window.mainloop()
        request = window.next_window


def open_path(window, kind, path):
    """Open a source folder or project file that another game's window handed over."""
    try:
        if kind == "project":
            window.set_project(window.game.load_project(path), path)
        else:
            window.set_project(window.game.open_source(path))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        window.error(exc)
