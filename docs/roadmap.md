# Roadmap

[Documentation home](README.md) · [Architecture](architecture.md) · [GUI design](gui-design.md)

This is a priority guide, not a release schedule or percentage-complete estimate. Scope: Android retail releases 1.1.9 and 1.2.0, and FFSeraph as the reconstructed runtime target.

## Current baseline

| Area | Available | Boundary |
| --- | --- | --- |
| Maps | Pencil, rectangle, fill, stamps, navigation, layer views, properties; for FFSeraph new maps, copies, sizes, doors | No growing at the left or top |
| Tiles | Native loop/ping-pong preview, passage and terrain overlays; for FFSeraph what tiles do, walking marks, new tilesets | Approximate clock |
| Structures | Multilayer clipboard, persistent named structures, composite gallery, management/exchange and atomic stamp | Exact original snapshot or explicitly confirmed compatible map without attribute/effect planes |
| Events | Positions, triggers, properties, operands, branch graph; for FFSeraph new, copied, deleted and ready-made events, and commands inserted, deleted and moved | Not every command has a form |
| Command clipboard | Fixed-layout copy and draft paste | Same map; branch/call context restricted |
| Quick behaviors | Five built-in compatible-block operand recipes | No event or packet insertion |
| Command sequences | Named 2–32 step presets, editable parameters, grouped actor substitution, operand diff review, atomic apply/undo | Existing compatible blocks only; actor context retained |
| Command templates | Named timing/effect and map-bound direct actor presets with editable draft | Fixed layouts; no insertion or reference remapping |
| Database | Every body field of six tables, character fields; shops, random encounters and battles in their own windows; for FFSeraph new records, names and descriptions, and what monsters do in battle | No new jobs, commands or characters; no scripts of spells and battles, no animations |
| Dialogue | Existing English text; for FFSeraph new messages | New text is the same in all languages |
| Pictures and sounds | For FFSeraph own files instead of or beside the game's, in a folder beside the project | Movements and rules stay the original's |
| Games | New game window, test play, game files for other players through FFSeraph's library | Players need their own Final Fantasy Dimensions files |
| Projects | Source-bound save, copied folder/OBB builds | Matched asset profile only |
| Verification | Bounded original-engine tile/event experiments and event-free map preview | Not full-story/device compatibility |

## Plan

The current milestone plan, owner decisions, target/evidence labels and
acceptance gates are in the [milestone plan](milestone-plan.md):

| Step | Focus |
| --- | --- |
| P0 | Verified foundation: Windows/CI, Android 1.2.0 as a second release, retail and ARM-oracle verification, decode census, integer scaling everywhere |
| M1 | RPG Maker 2003/MZ-style presentation shell |
| M2 | FFSeraph playtest loop and headless snapshot checks |
| M3 | RPG Maker-style event editor |
| M4 | RPG Maker 2003-style database tabs |
| M5 | FFSeraph-mode creation (dual target) |

Standing workstreams: decode frontier, knowledge flow to FFOracle and
FFSeraph, FFSeraph unblocking, verification infrastructure.

Track concrete implementation changes in [CHANGELOG](../CHANGELOG.md); preserve evidence in [HANDOFF](../HANDOFF.md) and the compatibility/verification guides.

See the [standalone RPG roadmap](standalone-rpg-roadmap.md) for the long-term original-game pipeline and the [graphical database roadmap](graphical-database-roadmap.md) for battle tooling detail.
