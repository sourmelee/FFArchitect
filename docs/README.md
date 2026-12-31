# FFArchitect documentation

[Project home](../README.md) · [Changelog](../CHANGELOG.md)

## Using FFArchitect

| Guide | What it covers |
| --- | --- |
| [Getting started](getting-started.md) | Requirements, installation, first session, controls, workspace and troubleshooting |
| [FFSeraph modules](seraph-modules.md) | Prepare IV, V, VI, VII or a separate Dimensions module, import layouts, edit walls and tables, test a local copy |
| [FFKeymaker cartridges](ffkeymaker.md) | Inspect form 8 GBA maps, change new-game values, save a new cartridge and check a source map |
| [Pictures and sounds of your own](pictures-and-sounds.md) | Changed or new tilesets, characters, monsters, songs and sounds; what tiles do; packs made from scratch |
| [Making a game of your own](making-a-game.md) | New game: first map, party, opening text; the way from there to a finished small game and a file that others can play |
| [Map editor](map-editor.md) | Painting, layers, brushes, animations, native tile properties and overlays |
| [Event editor](event-editor.md) | Events, commands, operand clipboard, navigation, graph and search |
| [Database and dialogue](database-and-dialogue.md) | Records, previews, English messages and experimental authoring |
| [Shops, random encounters and battles](shops-encounters-battles.md) | What shops sell, where and how often battles start, which monsters they have |
| [What monsters do in battle](battle-behaviours.md) | Attacks, spells, conditions, phases, counterattacks and texts of a monster, ready-made or line by line |
| [Find, name and listen](finding-things.md) | Search everything, find usages, switch and variable names, sound test |
| [Compare](comparing.md) | What changed against the original or another version, and taking changes back or over |
| [Projects, builds and verification](projects-and-builds.md) | Save/build workflows, source safety, CLI and evidence boundaries |

## Development and research

| Guide | What it covers |
| --- | --- |
| [Architecture](architecture.md) | Ecosystem, modules, source/write boundaries and preview architecture |
| [Modular split](modular-split.md) | Shared core, game modules, the registry and the remaining steps |
| [Ecosystem reuse](ecosystem-reuse.md) | Proposed shared models, diagnostics and evidence contracts |
| [Standalone RPG roadmap](standalone-rpg-roadmap.md) | Proposed original-game creation, playtest and packaging milestones |
| [Graphical database roadmap](graphical-database-roadmap.md) | Formation, animation, effects and graphical database authoring |
| [Compatibility](compatibility.md) | Exact reviewed asset profile, fingerprints, diagnostics and runtime evidence |
| [Verification](verification.md) | FFDeus probes, OBB repack and scoped scenario/checkpoint contracts |
| [GUI design](gui-design.md) | Owner-approved design, current milestones and editor constraints |
| [Roadmap](roadmap.md) | Current scope and evidence-gated future work |
| [Milestone plan](milestone-plan.md) | Owner decisions, target/evidence labels, milestones and acceptance gates |
| [Assessment 2026-12-15](assessment-2026-12-15.md) | Verified state, user-facing gaps and a proposed order for M2 to M5 (proposal) |
| [Upstream findings](upstream-findings.md) | Decodes and corrections proposed for FFOracle and FFSeraph, with evidence and status |
| [Contributing](../CONTRIBUTING.md) | Tests, evidence, change checklist and issue reporting |
| [Handoff](../HANDOFF.md) | Detailed engineering history and next steps |

Start with the user guides for day-to-day tasks. Consult the compatibility and verification documents before interpreting a build or runtime result. The handoff is a historical development record; earlier checkpoints are not necessarily the current implementation.

For the next development session, read the [milestone plan](milestone-plan.md). The [Codex continuation plan](codex-handoff.md) records the earlier P0 recovery.
