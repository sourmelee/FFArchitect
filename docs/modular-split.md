# Modular split: shared core and game modules

[Documentation home](README.md) · [Architecture](architecture.md) · [Milestone plan](milestone-plan.md)

As of 2026-12-29 **steps 1 to 3 are complete and step 4 is available for FFOracle-built modules.** This is milestone A1 of the FFSentinel
roadmap ("split shared editor core from the FFD module"), started by owner
decision on 2026-12-24. Acceptance for A1: the existing suite stays green and
FFD output stays byte-identical.

## Why

FFArchitect is to become a creator for several engines: true editing per 2D
game, and later an open project format for games that mix systems. Each game
needs its own formats, safety rules and verification; the window, the tools
and the habits should be shared. The split makes that boundary real in the
code before a second game arrives.

## Layout

| Part | Folder | Rule |
| --- | --- | --- |
| Starter | `ffarchitect/gui.py` | Opens the last used game's window; when a window asks for another game's, opens that one next. Old names (`gui.App`, ...) still resolve |
| Shared window | `ffarchitect/shell.py` | `Shell`: File, Edit, View and Help, toolbar, dock frame, Output panel, undo and redo, unsaved state, drafts, shortcuts, workspace, start panel. Names no game; a module subclasses it |
| Shared core | `ffarchitect/core/` | Imports no game module and no FFOracle. Checked by `tests/test_modular_split.py` |
| Game registry | `ffarchitect/games/__init__.py` | `GameModule`: key, title, platforms, capabilities, `recognises`, `open_source`, `load_project`, `window` (without one the plain shell is used) |
| FFD module | `ffarchitect/games/ffd/` | Everything about Final Fantasy Dimensions (Android 1.1.9 and 1.2.0); FFOracle is its authority |
| FFSeraph modules | `ffarchitect/games/seraph/` | [Module projects](seraph-modules.md) use the checker and importers in FFOracle. A single editor follows each module’s schema. |

Inside `games/ffd/`, the window is `window.py` (`App`: state, docks, menus,
history kinds) with five parts mixed in: `map_panel.py`, `brush_panel.py`,
`event_panel.py`, `tools_panel.py` and `playtest_panel.py` hold what each dock or
menu does; the dialogs are `message_dialog.py`, `command_dialog.py` and
`event_dialogs.py`. The searchable pickers (`core/pickers.py`) and the safe
storage of local libraries (`core/library_store.py`) are shared.

Step 1 moved 11 modules to `core/` and 56 to `games/ffd/` without changing
their code, apart from import lines and one helper: modules that located the
checkout by counting parent folders now call `core.paths.checkout_root()`.
That matters for safety, because the checkout is a place builds and
verification outputs are refused.

Old import paths (`ffarchitect.project`, `ffarchitect.event_commands`, …) still
work through `ffarchitect/_legacy.py`: each resolves to the same module object
as the new path. Tests, tools and the launcher use the new paths.

## How a game is chosen

`games.module_for(folder)` returns the first registered module whose
`recognises(folder)` is true. When no module recognizes a folder, the current
editor explains which files it needs. Projects name their editor with
`"game": "ffd"` or `"game": "seraph"`. Files without the key belong to FFD
and load unchanged. An error identifies any unknown game key.

Each game has its own window. Opening a folder or project of another game, or
**File → Choose game...** (shown when more than one module is registered), closes
the window after the usual questions about unsaved work and opens the other one.
The workspace remembers the game used last.

## How a module supplies a window

Subclass `shell.Shell` and return it from `GameModule.window`. The extension
points are at the top of the class: `init_panels`, `build_left` / `build_center` /
`build_right`, `game_menus`, `edit_menu_items`, `view_menu_items`,
`research_items`, `toolbar_choices`, `drafts`, `prepare_project`, `close_panels`,
`show_project`, `restore` and `restored` for undo, `EDIT_TABLES` for unsaved state.
`tests/test_shell.py` runs the shell with a stub game, and in a fresh interpreter
checks that starting it loads neither FFOracle nor FFD code.

## What is still tied to FFD

| What | Plan |
| --- | --- |
| Dimensions chips, animations, event sprites and terrain overlays remain in its own map panel | Both windows use `core/map_view.py` for the canvas, layer composition and grid and `core/map_surface.py` for visible chunks |
| Existing workspace settings keep the Dimensions grid, zoom, overview and chapter tree | The module editor uses `modules.seraph` for its player, zoom, grid and walls |
| `core/shortcuts.py` lists layer, stamp and zoom actions | A window binds only the actions it offers |
| What a brush, structure, template or sequence contains and where it fits | Stays with the game; the file handling is shared |

## Steps

| Step | Scope | Gate | State |
| --- | --- | --- | --- |
| 1 | Folders, registry, checkout helper, old paths kept | Synthetic suite green; retail suite green including the byte-identical no-op build | **Done 2026-12-24** (406 synthetic tests, CPython 3.12.16, Linux; 9 retail tests on the 1.2.0 extract; Windows and 3.11 not run) |
| 2 | Event dialogs and FFD panels out of `gui.py`; module-provided docks, menus and tool windows; generic pickers and library storage in `core/` | As step 1, plus a shell test that opens the window with a stub module | **Done 2026-12-24** (457 synthetic tests, CPython 3.12.16, Linux; 11 retail tests on the 1.2.0 extract; Windows and 3.11 not run) |
| 3 | Game key in the project file and workspace; game picker when more than one module is registered | Old project files load unchanged | **Done 2026-12-24** (same runs) |
| 4 | Second project kind, FFSentinel M8 | Explore the edition and edit a separate copy | Available for FFOracle’s `module/1` folders. Native game data remains read-only. |

### Earlier proposal for native FFV Android inspection (2026-12-24)

The module editor works on FFOracle’s exported data. The wider native inspection proposal below remains separate.

FFOracle reads this edition through FFSentinel's readers (`ffd/titles/ff5/`, without Tk): 582 maps with their
events and encounter areas, 7,433 events with 81,668 commands in words, 21 record tables from a schema with
confidence labels, formations, shops, 12 languages of text, 1,861 pictures, 264 sound files. A read-only module
could offer from that: the map tree and map view with events, the event window as a reader, Database forms
without Apply, messages, the sound test, Search everything and Find usages. The game runs FFD's event design
with a 70-byte event record and its own additions, so FFD's readers must not be pointed at it (they return wrong
rows without an error): the module needs its own project class. Not possible yet: editing (no build path was
verified, and no runtime plays the result: FFSeraph runs FFD only), saves, battle, animation. The map view has
to move from `games/ffd/` to `core/` first.
