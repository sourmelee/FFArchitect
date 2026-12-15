# Assessment and proposed plan (2026-12-15)

[Documentation home](README.md) · [Milestone plan](milestone-plan.md) · [Roadmap](roadmap.md)

Status: **owner decisions recorded 2026-12-15** (section 7). The
[milestone plan](milestone-plan.md) gives the gates; this page gives the current order. Baseline: `main` at `a949fac`
(0.3.0 plus the unreleased M2 first slice).

## 1. Verified this session

| Check | Result |
| --- | --- |
| Synthetic suite, `tools/run_ci_tests.py`, CPython 3.12.16, Linux, Xvfb | 382 tests, OK (3 skipped) |
| Retail suite, `tests/test_retail.py`, Android 1.2.0 extract | 7 passed, 2 skipped (no 1.1.9 extract and no 1.2.0 OBB were set) |
| Editor walk-through, RPG Maker layout at 1600 × 900 on the 1.2.0 extract | Map editing, events dock, command window and Database opened without errors (screenshots kept in ignored `local/`) |

Not run this session: CPython 3.11, Windows, the 1.1.9 retail suite, the ARM
oracle checks and any FFSeraph launch.

## 2. Where FFArchitect stands

| Milestone | State |
| --- | --- |
| P0 verified foundation | Done (0.2.0) |
| M1 presentation shell | Done (0.3.0); Database polish carried into M4 |
| M2 playtest loop | First slice: event-free map preview at a tile; headless sweep of one formation against FFSeraph's pinned debug party |
| M3 event editor | Not started as a milestone. Decode groundwork is complete: all 166,863 retail packets match an FFOracle layout, 90.2% have editable operands, ARM check 98/98 |
| M4 database | Browsing plus selected numeric fields; formation, animation and effect inspectors are read-only |
| M5 creation | Not started; only experimental dialogue drafts |

Strengths worth keeping: the evidence and target labels, source fingerprints,
copied builds, the retail and oracle harnesses, story-bank and battle-site
analysis, and integer-only pixel scaling.

## 3. What a user experiences today

- **Maps** work much like RPG Maker: palette, layers, zoom, pencil, rectangle,
  fill, selection and stamps. The Tiles dock also carries about twenty brush and
  structure management buttons. Most maps are listed as "Unnamed map [g:p:m]".
- **Events** are text rows in the right dock. Position, sprite and trigger sit in
  the dock; appearance conditions, movement and commands each open a separate
  window.
- **Commands** are a flat list, one row per packet ("Block N: name [state]"), with
  an operand form below. Branch structure is only visible in a separate graph
  window. Existing packets can be edited in place; nothing can be inserted,
  deleted or moved.
- **Database** tabs show a record list, a preview and a read-only text dump.
  Fields are edited in a separate dialog. Undecoded bytes appear as `FieldN`.
- **Playtest** never runs story events with a real party: map preview uses
  `--explore yes` and formations use the headless sweep.
- **Creation** of maps, events, records or messages is not available.

## 4. What changed around FFArchitect

FFSeraph is now **0.2.18**. Its 0.2.0 milestone completed the campaign through the
final battle and credits, it shares native saves with Android, its narration
runtime accepts a native `.ffsave` through `--test-checkpoint`, and the Linux
desktop answers `--version` (the Windows executables have no such flag). FFArchitect's documents and support data still describe FFSeraph
0.1.307–0.1.315. A real test play with events and a real party therefore looks
reachable without new FFSeraph features. Interactive use of a checkpoint and
loading a copied build folder still need a test on Windows before this is claimed.

## 5. Gap to an RPG Maker-like editor

| RPG Maker capability | FFArchitect today | Gap |
| --- | --- | --- |
| Test play (F9), also from a chosen point | Event-free preview, headless formation sweep | Event-running play from a save; "test from here" |
| Event page: conditions, graphic, trigger, movement and command list in one window | Four places | One event window |
| Indented ◆ command list, structure visible, categorised insertion | Flat per-packet list; graph in another window | Structured list; insertion, deletion, reordering (FFSeraph target first) |
| Database as forms with labelled fields | List, text dump, edit dialog | Inline forms; more decoded fields |
| Map tree with names | Flat list, mostly unnamed | Names from game data and aliases; tree by bank and pack |
| Switch and variable names, find usages | Command search, formation references | Usages for switches, variables, messages, maps |
| New maps, events, records | None | M5 |

Code health: `gui.py` holds 4,574 lines including the main window and every event
dialog. It should be split before M3 adds an event window.

## 6. Proposed order

Each step keeps the target labels (`retail-1.1.9`, `retail-1.2.0`, `ffseraph`,
`inspect`) and the evidence rules of the milestone plan.

1. **Finish M2 with a real test play.**
   - FFSeraph handshake: identify each chosen executable (Linux `--version`; on
     Windows the capability manifests, or a version flag requested from FFSeraph),
     show it in the Output panel and warn on versions the support data does not know.
   - Refresh FFSeraph support data and documents to 0.2.x.
   - Test play from a native save: choose an `.ffsave`, build current edits into a
     temporary folder, launch FFSeraph with `--test-checkpoint`, stream its output,
     stop on request. The event-free preview stays as "Walk preview".
   - Headless check: `--tick`/`--snapshot` beside the editor render.
   - Later, with owner and FFOracle agreement: "test from here", a copy of a save
     with only map and position changed, using FFOracle's `saves.md`.
2. **Split `gui.py`** into main window, map canvas and event modules (no behaviour
   change; full suite as the gate).
3. **M3a, event window (no new write capability).** One window per event: header,
   conditions, graphic, trigger, movement and a ◆-indented command list built from
   verified branch operands, coloured by category, with collapsible blocks.
   Double-click opens the existing operand form. Map cells open their event on
   double-click. The old dialogs stay in a menu until the owner approves the window.
4. **M3b, structural event editing, `ffseraph` target first.** A lossless event
   serializer with insert, delete and reorder that relocates Jump, RandomJump,
   choice and call targets. Gates: every retail event round-trips byte-identically;
   insert followed by delete is the identity on every event; reparse; a modified
   event plays in FFSeraph (step 1). Retail stays length-preserving until Android
   evidence exists.
5. **M4, Database as forms.** Inline per-record forms in RPG Maker 2003 order with
   confidence badges, unknown bytes shown read-only in hex, ranges and find usages;
   decode the largest unknown regions with FFOracle (census 2026-12-08: jobs 18 of 126
   bytes, magic 16 of 54); formation writes once the stage 2 gate of the graphical roadmap passes.
6. **M5, creation for the `ffseraph` target.** New maps from a template, resizing,
   new events, records and messages, then the two-map vertical slice.

Small items alongside: move brush and structure management out of the Tiles dock
into a Brushes menu; name maps from game data and aliases with a bank/pack tree by
default; show "no sheet for model 0" as information rather than an image error.

## 7. Owner decisions (2026-12-15)

| Question | Decision |
| --- | --- |
| What comes first | The event window (step 3, M3a). The `gui.py` split is done as part of it, as far as the event window needs |
| Output of creation (M5) | Native files rebuilt structurally for the `ffseraph` target; Android loading stays untested until evidence exists |
| "Test from here" | Allowed to write a modified **copy** of a native save, changing only map and position; the original save is never touched |
| Commits | Commit and push each change to `origin/main` |

Revised order: event window (with the needed split), then the real test play, then
M3b, M4 and M5 as above.
