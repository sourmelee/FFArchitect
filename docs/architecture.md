# Architecture and data contracts

[Documentation home](README.md) · [Compatibility](compatibility.md) · [Contributing](../CONTRIBUTING.md)

## Ecosystem

FFArchitect is the desktop authoring and inspection layer for Final Fantasy Dimensions Android data. [FFOracle](https://github.com/sourmelee/ffl-ffd-analysis) supplies format decoders and evidence-backed models. [FFSeraph](https://github.com/sourmelee/ffseraph) is the reconstructed runtime target. FFDeus is an additional original-engine verification environment; FFLmod is a modified reference, not a retail oracle. FFSmith is a discontinued prototype pending a ground-up remake; it is not an authority, reference implementation or dependency.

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
```

Arrows describe data flow, not a guarantee of runtime compatibility. The original source is never the build destination.

## Modules

| Area | Primary implementation |
| --- | --- |
| Entry point and CLI | `architect.py` |
| GUI and history | `ffarchitect/gui.py` |
| Project edits, source checks, builds | `ffarchitect/project.py` |
| Release and operation gates | `ffarchitect/android_versions.py` |
| Fixed command operands | `ffarchitect/event_commands.py`, `command_templates.py`, `command_sequences.py` |
| Branch and call inspection | `ffarchitect/event_references.py`, `flow_view.py` |
| Event diagnostics | `ffarchitect/validation.py` |
| Tiles and render updates | `ffarchitect/map_render.py`, `tile_animation.py`, `terrain_overlay.py` |
| Native chip decoding | `ffarchitect/chip_properties.py` |
| Tile brushes | `ffarchitect/tile_brush.py`, `brush_library.py`, `brush_preview.py` |
| Database edits and UI | `ffarchitect/database_fields.py`, `database.py` |
| Messages | `ffarchitect/messages.py` |
| Graphics and selectors | `ffarchitect/graphics.py`, `pickers.py` |
| Workspace and annotations | `ffarchitect/preferences.py`, `annotations.py` |
| OBB and bounded verification | `ffarchitect/obb_build.py`, `tile_scenario.py`, `verification_gui.py` |
| Structural pack research | `ffarchitect/map_pack_writer.py` |

## Native data versus editor metadata

- Native identity: map bank:pack:map, event entry index, original packet block index, original tile word and encoded bank/index. These IDs are not necessarily chapter progression, localized names or runtime targets.
- Project: source-bound edits, source fingerprints and optional editor annotations. The sparse effective edit state is separate from original bytes. Project formats 10 and 11 are current, depending on annotations.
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
