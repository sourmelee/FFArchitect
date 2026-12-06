# Roadmap

[Documentation home](README.md) · [Architecture](architecture.md) · [GUI design](gui-design.md)

This is a priority guide, not a release schedule or percentage-complete estimate. Scope is limited to Android assets and FFSeraph as the reconstructed runtime target.

## Current baseline

| Area | Available | Boundary |
| --- | --- | --- |
| Maps | Existing-cell pencil, rectangle, fill, stamps, navigation, layer views | No production map creation/resizing |
| Tiles | Native loop/ping-pong preview, chip inspector, passage and terrain overlays | Read-only metadata; approximate clock |
| Structures | Multilayer clipboard, persistent named structures, composite gallery, management/exchange and atomic stamp | Exact original snapshot or explicitly confirmed compatible map without attribute/effect planes |
| Events | Existing positions, triggers, selected properties and operands; branch graph | No insertion, deletion or reordering |
| Command clipboard | Fixed-layout copy and draft paste | Same map; branch/call context restricted |
| Quick behaviors | Five built-in compatible-block operand recipes | No event or packet insertion |
| Command sequences | Named 2–32 step presets, editable parameters, grouped actor substitution, operand diff review, atomic apply/undo | Existing compatible blocks only; actor context retained |
| Command templates | Named timing/effect and map-bound direct actor presets with editable draft | Fixed layouts; no insertion or reference remapping |
| Database | Seven browsable categories and selected numeric edits; read-only graphical formation browser with fixed native coordinates and linked selection | No formation or animation writes; no general record or text authoring |
| Dialogue | Existing English text; separate experimental new-record drafts | New records not integrated into ordinary builds |
| Projects | Source-bound save, copied folder/OBB builds | Matched asset profile only |
| Verification | Bounded original-engine tile/event experiments and event-free map preview | Not full-story/device compatibility |

## Near-term

1. Extend editor-only templates to additional evidence-backed references, broader reusable sequence support and additional evidence-backed behavior presets; retain fixed-layout validation.
2. Expand cross-map structure compatibility only with evidence for native layer roles and attribute/effect plane semantics. See also the [ecosystem reuse plan](ecosystem-reuse.md).
3. GUI polish: remaining Windows Tk theme warnings, keyboard workflows and workspace layout preferences.
4. Performance: benchmark large retail maps, dense animated water, indoor candles and repeated brush stamping; use measurements before optimizing.
5. Verify representative retail gate placement and native animation behavior with user-owned assets.

## Evidence-gated milestones

- Native tileset/collision metadata editing and custom animation authoring.
- Structural map and event creation, command insertion and deletion, branch relocation and source-preserving pack/index rebuilding.
- Integrate experimental dialogue authoring after resource limits, token semantics and runtime bank selection are verified.
- Broaden release/profile support only after operation-specific byte and runtime evidence.
- Validate a small authored quest end-to-end in FFSeraph, then extend original-engine verification when meaningful.

Optional docking, custom shortcuts, toolbar customization, audio browsing, dependency analysis and full playtesting are design targets, not shipped features. Standalone games, Android deployment and dual-runtime compatibility are not current supported workflows.

Track concrete implementation changes in [CHANGELOG](../CHANGELOG.md); preserve evidence in [HANDOFF](../HANDOFF.md) and the compatibility/verification guides.

See the [standalone RPG roadmap](standalone-rpg-roadmap.md) for the proposed long-term integrated playtest and original-game pipeline.

## Graphical database tooling

Prioritize a graphical formation workspace, then battle animation and effect
inspectors, followed by verified editing. See [graphical database roadmap](graphical-database-roadmap.md).
