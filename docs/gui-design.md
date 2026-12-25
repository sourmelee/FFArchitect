# Owner-approved GUI design

[Documentation home](README.md) · [Roadmap](roadmap.md) · [Architecture](architecture.md)

This is the design contract and historical implementation record, not a list of fully shipped features. Consult the user guides for current workflows.

Accepted 2026-12-05. Keep Tkinter and the existing Android/FFSeraph scope.

1. Hybrid of RPG Maker 2000/2003, XP, VX Ace and MV/MZ: approachable traditional layout, contemporary search and tooling.
2. Traditional map tree, canvas, palette and event inspector, with optional dockable/rearrangeable panels.
3. Names first, IDs shown as secondary disambiguation; raw input remains available for unresolved references and advanced users.
4. Editor-only names and descriptions for maps, events, switches, variables, formations and assets; never conflate them with native names.
5. Searchable categorized lists and switchable thumbnail galleries for visual assets.
6. Traditional event command list with optional graph and raw views; mark unknown/indirect/fallthrough edges honestly.
7. Light, dark and classic themes.
8. Professional QoL beyond RPG Maker: favorites, history, global search, dependency analysis, validation, asset tools and runtime verification.
9. Integrate experimental authoring in ordinary editors with explicit experimental labels and restricted export; no silent runtime authorization.
10. Custom shortcuts, toolbars, layouts and persistent preferences.

## Implementation order

- Shared pickers (v0.1.54), annotation metadata and names-first catalogues, bank-aware selectors, map favorites, basic session themes (v0.1.55).
- Visual map hierarchy, map tabs/history, optional docking and panel layout persistence; theme/shortcut preferences and shortcut conflict checks.
- Thumbnail gallery, visual formation preview, map-coordinate destination pickers, audio browsing, dialogue search across banks.
- Event command list enhancements, scope-limited graph and raw views, event clipboard and reusable templates.
- Integrate experimental dialogue and event authoring with explicit gates; keep native edits limited to verified operations.
- Continue original-engine and FFSeraph verification for the first new quest (v0.2.0).

Current annotations are stored in the project only, with event keys using the map context and original event entry index. Structural relocation must migrate those identities before becoming a production operation. No new runtime evidence is implied by these UX changes.

## Event overlay placement

v0.1.56 preserves native part origins in the cropped representative frame. See FFOracle `ffd/field/chara_draw.py` and FFSeraph `src/field_story_render.cpp` / `src/field_actors.cpp`: actor spawn center plus 16 native pixels on Y, then each part's own signed offset. Do not recenter large sprites on the trigger rectangle; its dimensions are independent. Exact reported retail gate appearance requires local inspection.

## Map view tools

v0.1.57 adds session-only layer visibility, solo inspection, a clickable overview and hidden-layer paint guards. Since 2026-12-08 the overview shows the game minimap or a layer-0 passage schematic, not the tile art. Map changes reset visibility.

## Grouped explorer

v0.1.58 provides a switchable bank/pack tree based on source metadata, sharing names, search, favorites and map navigation with the original list. Do not equate bank or pack identifiers with chapter progression without evidence. Custom folders and persistent layout are pending.

## Workspace persistence

v0.1.59 stores only display settings in a versioned OS-local workspace document, atomically saved on normal exit or explicitly. Malformed files are preserved until explicit replacement. No asset paths or project data. Custom shortcuts, panel arrangement and toolbar item configuration remain pending.

## Visual asset picker

v0.1.60 adds switchable list/gallery views for preview-enabled selectors, with paginated thumbnails and exact identity retention. Character sprite browsing is the first consumer. Other visual asset categories require verified metadata/preview adapters.

## Tile clipboard

v0.1.61 adds single-layer rectangle selection, copy and repeated stamps with optional mirror-order and skip-zero. Preserve exact encoded words and require full destination bounds and identical used-slot decoded atlas identity. Clipboard is editor-session only; no native project format change, multi-layer operations or structural authoring.

## Palette brush

v0.1.62 permits rectangular selection from the displayed tile-ID grid and a non-mutating stamp footprint. A valid-looking footprint is not runtime/atlas evidence; placement still checks exact slot identity and batch authorization.

## Search navigation

v0.1.65 adds global English dialogue search and current-event command search. Preserve bank and block identities, report incomplete index coverage, and use existing draft guards. Search names only where decoded references are available; never imply unknown bytes are understood.

## Event branch graph

v0.1.66 adds an optional read-only paginated graph of explicit local references, with raw packet inspection and guarded navigation. Never infer complete control flow, reachability, runtime event call destinations or relocation safety from this graph.

## Animated chips

v0.1.67 adds opt-in native chip animation preview and palette metadata markers. Read capk.dat and field_constant.dat through the pinned FFOracle model; never rewrite base map words to the current displayed frame. No custom animation serialization or runtime timing claim.

## Tile properties

Since 2026-12-25 the Tilesets window changes base chip properties (`tilesets.py`, `tileset_window.py`): pictures and rules
on one sheet, a selection of any size, every control one undo step, mixed values shown as *(different)*. The cell inspector
stays read-only.

v0.1.68 exposes base chip properties and per-cell flag overrides without mutating native data. Raw directional bits are not complete movement verdicts; preserve unknown override values as unresolved. Shared chip loader validates bounds before Oracle decoding.

## Terrain overlays

v0.1.69 adds read-only selected-layer overlays for map-only cardinal passage, native chip battle-background categories and effect flags. Use the flag_b effect plane after optional flag_a attributes. Preserve unresolved values and distinguish static map passage from runtime actor/motor/event collision.

## Pixel-art scaling

Owner rule: pixel art is presented only at whole-number nearest-neighbour scales. Never resample by a fractional ratio to fit a box. Show it at 1× and clip it instead, and say so. `graphics.fit_image` enforces this for previews and records `ffarchitect_scale`/`ffarchitect_clipped` in the image info. Map zoom is 1×/2×/3× of the native tile with viewport-chunked rendering, and the overview is the game's own minimap or a layer-0 passage schematic, both data views at whole-number scale (2026-12-08). The tile palette shows tiles at native size and scrolls; brush and structure thumbnails use `fit_image`; the chip-properties preview uses the largest whole factor within 80 px; the destination picker shows the map at 1× with the same chunked surface. Event sprites scale by `tile_px / 32`, which is whole-number on retail (32 px) maps only.

## Current follow-ups

- v0.1.70–0.1.72: immutable tile snapshots, dirty animation chunks and incremental overlay refresh; no weakened source validation.
- v0.1.73 and subsequent main commits: named persistent brushes with exact atlas/metadata identity and concurrent-write protection.
- Unreleased: copy applied command operands and paste into a compatible draft within the same project/map; do not change native packet structure or relocate control-flow targets.
- Unreleased: centralized preview shutdown; Windows theme warnings still require investigation.

See the [map editor](map-editor.md), [event editor](event-editor.md) and [roadmap](roadmap.md) for user-visible behavior and remaining work.

## Menus, simple view and wording (owner decisions 2026-12-24)

- **Menu bar by task:** File, Edit, Mode, Draw, Scale, Tools, Game, View, Help. A command
  lives where its task is, not where its implementation is; docks keep what is used while
  drawing, and management (saved brushes, structures) lives in Tools.
- **Simple view by default.** View → Advanced adds what is technical: the Research menu
  (fingerprints, FFDeus, experimental authoring), byte offsets and confidence labels in
  Database forms, the decoded record as text, the pack level of the map tree and the raw
  event listing. New technical detail goes behind the same switch.
- **Words:** FFOracle's plain words where both apps describe the same thing (start
  conditions, database fields). Exceptions are written down with their evidence
  (`games/ffd/wording.py`, upstream finding U14).
- **Database:** one form per record, fields in groups, names instead of numbers wherever a
  name exists; every named field is editable and shows its confidence on hover.
- **Map tree:** chapters, then maps; names first, the native key in brackets.

