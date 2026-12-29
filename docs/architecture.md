# Architecture and data contracts

[Documentation home](README.md) · [Compatibility](compatibility.md) · [Contributing](../CONTRIBUTING.md)

## Ecosystem

FFArchitect edits Final Fantasy Dimensions Android data and experimental [FFSeraph modules](seraph-modules.md). [FFOracle](https://github.com/sourmelee/FFOracle) supplies format decoders, models and the FFSentinel module checker. [FFSeraph](https://github.com/sourmelee/ffseraph) is the reconstructed runtime target. For Dimensions, FFDeus is an additional original-engine verification environment and FFLmod is a modified reference. FFSmith is a discontinued prototype and has no role in this workflow.

```mermaid
flowchart TD
    A[User-owned extracted Android assets] --> B[FFOracle decoding]
    B --> C[FFArchitect inspection and editor]
    C --> D[Source-bound project edits]
    A --> E[Validated copied build]
    D --> E
    E --> F[FFSeraph map preview]
    E --> G[Scoped FFDeus verification]
    C --> H[Local workspace and brush library]
    I[Local game files] --> J[FFOracle module builder]
    J --> K[Original module folder]
    K --> L[FFArchitect module project]
    M[Optional Record Keeper layout and sheets] --> L
    L --> N[Checked local module copy]
    N --> O[FFSeraph modules test player]
```

Arrows describe data flow, not a guarantee of runtime compatibility. The original source is never the build destination.

## Modules

Since 2026-12-24 the package has these parts ([modular split](modular-split.md)):

| Part | Folder | Holds |
| --- | --- | --- |
| Starter | `ffarchitect/gui.py` | Opens one game window after another |
| Shared window | `ffarchitect/shell.py` | Menus, toolbar, dock frame, Output panel, history, drafts, workspace; names no game |
| Shared core | `ffarchitect/core/` | Icons, tooltips, themes, shortcuts, preferences, Output panel, searchable pickers, local library storage, generic map surface and tile brushes, checkout paths. Imports no game and no FFOracle |
| Game modules | `ffarchitect/games/` | The registry selects `games/ffd/` for Dimensions and `games/seraph/` for FFOracle’s `module/1` folders |

Both editors share the canvas, layer renderer and grid in `core/map_view.py`.
The module editor loads its reader only when needed. `prepare.py` invokes
FFOracle’s builders and `format.py` uses its checker to read and pack tables
and maps. `project.py` validates changes against a fingerprinted source,
replays them on a staged copy and publishes a new folder. `play.py` checks
a temporary build before starting the selected map. Each editor keeps its
own project format, player selection and build commands.

Inside `ffarchitect/games/ffd/`:

| Responsibility | Module |
| --- | --- |
| Main window and its parts | `window.py`, `map_panel.py`, `brush_panel.py`, `event_panel.py`, `tools_panel.py`, `playtest_panel.py` |
| Dialogs | `message_dialog.py`, `command_dialog.py`, `event_dialogs.py` |
| Project edits, source checks, builds | `project.py` |
| Release and operation gates | `android_versions.py` |
| Fixed command operands | `event_commands.py`, `command_templates.py`, `command_sequences.py` |
| Structured command listing, event window | `command_list.py`, `event_window.py`, `command_form.py` (operands, draft, apply), `event_forms.py` (conditions, movement) |
| Commands that may replace a block | `command_palette.py` (forms and write rule), `command_picker.py` |
| Branch and call inspection | `event_references.py`, `flow_view.py` |
| Event diagnostics | `validation.py` |
| Tiles and render updates | `tile_animation.py`, `terrain_overlay.py` (generic drawing: `core/map_render.py`, `core/map_surface.py`) |
| Native chip decoding | `chip_properties.py` |
| Tile brushes | `brush_library.py`, `brush_preview.py` (model: `core/tile_brush.py`) |
| Database edits and UI | `database_fields.py`, `database.py` |
| Messages | `messages.py` |
| Graphics and selectors | `graphics.py`, `pickers.py` |
| Find usages, names, search | `usages.py` (index), `usage_window.py`, `naming.py` (`Namer`), `command_words.py` (commands and conditions in words), `search_all.py` |
| Sound test | `sound_test.py` (player: `core/sound_player.py`) |
| Test play | `test_play.py` (save copy, run folder, command line), `test_play_window.py`; `Project.build_for_test` writes the kept test folder |
| Annotations | `annotations.py` (workspace: `core/preferences.py`) |
| OBB and bounded verification | `obb_build.py`, `tile_scenario.py`, `verification_gui.py` |
| Structural pack research | `map_pack_writer.py` |

Pre-split import paths such as `ffarchitect.event_commands` still resolve
(`ffarchitect/_legacy.py`); new code uses the new paths.

## Native data versus editor metadata

- Native identity: map bank:pack:map, event entry index, original packet block index, original tile word and encoded bank/index. These IDs are not necessarily chapter progression, localized names or runtime targets.
- Project: source-bound edits, source fingerprints and optional editor annotations. The sparse effective edit state is separate from original bytes. Project formats 10 to 17 are current: 11 with annotations, 12 with changed encounters or battles, 13 with changed command lists (`scripts` of a map edit: event index → `[hex, origin]` per command), 14 with another list of events (`structure` of a map edit: a number for an event of the files, `{from, header, commands}` for a new one; the other event edits are kept by the place in that list), 15 with new messages (`new` of a message edit: `[text, speaker]` pairs after the bank's own), 16 with new maps, sizes and properties (`like`, `size` and `properties` of a map edit; `map_records.py`), 17 with names (`name_edits`) and new records of the database (`new` of the `boot_data.dat` edit; `records.py`, `record_files.py`).
- Workspace: local display settings, not game data.
- Brush library: local tile words, dimensions and exact fingerprints, without graphics. Locking serializes cooperating writers. Thumbnails derive from compatible displayed atlases; labels can be changed or duplicated without modifying tile words or fingerprints. Exchange files reuse the validated library schema; conflict-safe merge and no-clobber export preserve the same identities. Multilayer brushes retain exact native layer indices and original map snapshot; named structures persist in a separate versioned JSON library with per-plane metadata, composite thumbnails, metadata-only management and `.ffstructure` exchange; the project publishes all fixed-cell edits in a single validated batch. History checks every expected cell before atomic undo/redo. Restricted cross-map activation compares the original source snapshot and raw seven-byte layer descriptors, rendering configuration and atlas/chip fingerprints; attribute/effect planes are excluded. Explicit confirmation binds the clipboard to a specific destination, not a rewritten source identity. The current schema is conservative; older experimental fingerprints may require recapture.
- Command clipboard: session-local applied operands, project/map-scoped and draft-only on paste. There is no structural relocation or ID remapping.
- Command templates: a local bounded JSON library of named numeric operands and protected-layout/schema fingerprints; generic wait/fade/flash and direct actor speed/visibility/collision/offset allowlists. Actor presets use version 2 with map/chunk/index provenance and unique character-event ID checks; version 1 generic presets remain readable. Loading an individual preset only drafts compatible existing fields. Sequences reuse the same operand layouts in a separate versioned library and allow temporary per-step operand overrides and grouped direct actor substitution before explicit diff review and atomic fixed-packet batch application. Every override is revalidated against the exact packet schema and original map context; the saved preset remains immutable. The original write gate is unchanged. History checks each affected packet before publishing an atomic undo/redo.

## Read and write boundaries

Read-only previews and diagnostics can operate with incomplete or unverified assets, reporting unknown values. Fixed-field edits require operation-specific authorization; apply paths check source and current values. Build paths validate all loaded edits and inspect the staged copy before publication. Source bytes, index hashes, unsupported fields, unknown bits and trailing bytes remain protected.

Operation-local immutable tile snapshots validate edit provenance once per bulk scan. They are not authorization caches. Animated frames only update preview pixels; dirty 16×16 tile chunks and incremental overlay cells reduce redundant image uploads. A full rebuild remains necessary on view changes. Runtime collision, palette animation and script-driven presentation are not simulated.

## Ecosystem reuse

See [the integration plan](ecosystem-reuse.md) for proposed sharing of pure read-only models, normalized inspection results and evidence fixtures. Editor authorization remains separate from the reconstructed runtime.

## Evidence and extension rules

Use FFOracle's actual verified decoders and FFSeraph's implementation to identify layout and behavior. Distinguish byte-layout evidence, synthetic regression, copied-source reparse, original-engine experiment and full runtime execution. For structural editing, require independent lossless serialization, index/pack resizing, relocation and reference evidence before enabling writes. Advisory opcode descriptions alone are insufficient.

See [compatibility](compatibility.md), [verification](verification.md) and [GUI design](gui-design.md) for detailed contracts; [handoff](../HANDOFF.md) retains historical evidence and engineering checkpoints.
