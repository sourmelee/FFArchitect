# Modular split: shared core and game modules

[Documentation home](README.md) · [Architecture](architecture.md) · [Milestone plan](milestone-plan.md)

Status 2026-12-24: **step 1 done**. This is milestone A1 of the FFSentinel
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
| Editor window | `ffarchitect/gui.py` | Asks the game registry who opens a folder or project. Still imports the FFD module directly for its panels (see "What is still coupled") |
| Shared core | `ffarchitect/core/` | Imports no game module and no FFOracle. Checked by `tests/test_modular_split.py` |
| Game registry | `ffarchitect/games/__init__.py` | `GameModule`: key, title, platforms, capabilities, `recognises`, `open_source`, `load_project` |
| FFD module | `ffarchitect/games/ffd/` | Everything about Final Fantasy Dimensions (Android 1.1.9 and 1.2.0); FFOracle is its authority |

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
`recognises(folder)` is true, else the default module. With one module the
behaviour is the same as before the split: an unsuitable folder reaches the FFD
project code, which reports what is wrong. Saved projects are loaded through the
default module until the project file names its game (step 3).

## What is still coupled

| Coupling | Plan |
| --- | --- |
| `gui.py` builds the FFD panels itself (map editing against FFD chips, the Events dock, database, messages, verification) and holds the event dialogs | Step 2 (begun: the command, conditions and movement forms are in `command_form.py` and `event_forms.py`): move the event dialogs and the FFD panels into `games/ffd/`, and let a module hand the window its docks, menus and tool windows |
| `games/ffd/pickers.py` mixes generic list pickers with FFD message pickers | Step 2: generic pickers to `core/` |
| Brush, structure, template and sequence libraries are generic in shape but validate against FFD chips and events | Step 2 or 3: a generic store in `core/` with a per-game compatibility check |
| Menus and toolbar name FFD-only tools unconditionally | Step 2: show what `GameModule.capabilities` lists |
| The project file does not name its game | Step 3: add the game key; files without it are FFD |

## Steps

| Step | Scope | Gate | State |
| --- | --- | --- | --- |
| 1 | Folders, registry, checkout helper, old paths kept | Synthetic suite green; retail suite green including the byte-identical no-op build | **Done 2026-12-24** (406 synthetic tests, CPython 3.12.16, Linux; 9 retail tests on the 1.2.0 extract; Windows and 3.11 not run) |
| 2 | Event dialogs and FFD panels out of `gui.py`; module-provided docks, menus and tool windows; generic pickers and libraries in `core/` | As step 1, plus a shell test that opens the window with a stub module | Open |
| 3 | Game key in the project file and workspace; game picker when more than one module is registered | Old project files load unchanged | Open |
| 4 | A second module, read-only (FFSentinel roadmap A5) | Its edition is explorable | Waits for the owner |
