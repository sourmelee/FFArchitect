# Graphical database tooling

[Documentation home](README.md) · [Database and dialogue](database-and-dialogue.md) · [Roadmap](roadmap.md)

These are proposed milestones, not claims of implemented editors. FFOracle's pinned
native format evidence is the decoding authority; FFSeraph is the reconstructed
runtime for independent comparisons. FFSmith is a discontinued prototype and must
not supply models, formats, dependencies or reference implementations.

## Existing foundations

- The Battles window ([Shops, random encounters and battles](shops-encounters-battles.md)) shows battles in the scene's own pixels and
  changes monsters, positions, script and flags; new battles and other monster
  counts are for FFSeraph builds.
- The database already previews character field idle frames, job battle idle
  frames, monster sheets and item-type icons. Magic, abilities and commands
  do not yet have verified graphic mappings.
- FFOracle's `ffd/effects/archive.py` provides bank/entry archive, animation
  and effect record models for `btlanm_sp.dat` and `btlefc_sp.dat`. The
  module documents retail round-trip tests. Recheck those claims against the
  pinned revision and authorized assets before enabling authoring.
- FFArchitect's current animation decoder uses bank 0 battle records and
  representative first frames, with limited texture/transform support. It is
  not a complete native playback engine.

The Database now groups Characters, Equipment, Skills and Battles. Formations,
Animations and Effects are dedicated battle-tool entries, opening focused workspaces.
The initial battle animation
inspector supports bounded archive navigation, keys, loops, parts and manual
single-sheet previews. Preview timing now delegates native loop/key selection to FFOracle with an
adjustable editor clock. The read-only effect inspector exposes native
layers, channel ordinals, keyframes, interpolation, loop records and raw
value bytes with a selectable timeline. The multi-channel overview shares a
native frame axis across the selected layer and links key selection to the
track and value inspector. Matching bank-0 own-character records can now resolve slot 0 through the
native model/palette fields; other texture slots are explicitly assigned.
Fixed-origin zoom, clipping, ABGR color multiplication and unchanged-key
redraw avoidance are implemented. General automatic binding, full transforms,
effect playback/rendering and editing remain open.

The source image gallery now indexes actual extracted background, character,
monster and system image stems. Formation previews support an explicitly selected
reference background, and animation texture slots can be assigned through the
same paged gallery. Backgrounds and Textures are located under Database/Battles.
These are inspection assets, not inferred native runtime associations.

## Milestones

Stages 1 and 2 and the battle part of stage 6 are done (2026-12-24). The scene
places monsters by their top left corner, checked against FFSeraph 0.3.5; a party
preview remains open.

| Stage | Feature | Acceptance gate |
| --- | --- | --- |
| 1 | Formation workspace: sprite thumbnails, selectable members, native coordinate labels, background/party context preview | Correct native anchors and scaling verified against FFOracle and FFSeraph; missing assets explicit; no write support |
| 2 | Edit existing formation member ID and position with drag and numeric controls | Independently checked record boundaries and bank aliases, original bytes and index provenance, exact fixed-length output, undo/redo and reparse |
| 3 | Animation inspector: bank/record/sequence/key selection, sprite regions, offsets, timeline and playback | Bounded decoding, correct bindings, duration/loop behavior and transform evidence, explicit unsupported cases |
| 4 | Effect inspector: layers, tracks, keyframes, interpolation, variants and linked animation assets | Verified effect sampling/rendering, documented unsupported channels; no inferred magic/ability mapping |
| 5 | Controlled animation/effect edits | Lossless unchanged archive round-trip, isolated source-authorized builds, shared record/offset protection, semantic validation and runtime smoke tests |
| 6 | Structural formation and animation creation/duplication | Validated offset-table/archive rebuilding, stable references, count/range limits, reference inventory and verified playback |

The initial formation editor should distinguish enemy composition and coordinates
from runtime positioning, party overrides, encounter sets and battle scripts.
The original parser's compatibility key `no_escape` actually refers to initially
disabling auto-battle; it must not be presented as escape permission. The native
loader retains at most eight enemies.

For animation authoring, start with inspection of native frames and timelines.
Use actual asset bindings, signed origins, orientation, color/rotation, key
durations and loops only where verified. A static sprite sheet or representative
frame is not an animation playback implementation. Separate battle sprite
animation from battle effect animation and from action execution/timing.

## Broader graphical database

- Characters and jobs: field/battle sprite and palette selection, pose browsing,
  equipment/weapon preview where supported, visual job progression.
- Monsters: model/variant browser, supported pose previews, formation membership,
  drop/reward references and battle-action inspection.
- Magic/abilities/commands: evidence-backed icon and effect references, targeting
  and action timing visualization; do not infer links from matching IDs.
- Items/equipment: icon galleries, equipment comparisons and verified weapon
  sprite associations.
- Encounters: bank-aware formation and encounter-set browsing, weights and map
  cross-references; distinguish static data from runtime selection.

Every new authoring operation must respect source authorization, provenance,
bounded validation, undo history, preserved unknown fields and copied builds.
A successful synthetic GUI test is not evidence of retail gameplay fidelity.
