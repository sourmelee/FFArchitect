# FFArchitect

**A preservation-first, RPG Maker-inspired editor and authoring toolkit for Final Fantasy Dimensions.**

FFArchitect lets you inspect and modify supported data from your own extracted Android game assets, using evidence-backed format models from [FFOracle](https://github.com/sourmelee/FFOracle) and targeting the reconstructed [FFSeraph](https://github.com/sourmelee/ffseraph) runtime.

**New in the working tree** — [FFSeraph modules](docs/seraph-modules.md). Use **File → Choose game… → FFSeraph modules** to open an FFOracle module, make a starter or empty module, or combine a map and figure with your own edits in a new copy. Connect maps, edit walking levels, add dialogue, chests and battles, edit database fields and test the selected map with F9. The original Dimensions editor remains the default.

The module workspace also opens [FFKeymaker GBA cartridges](docs/ffkeymaker.md) in pack form 8. Preview maps, choose a starting location and edit the initial party and bag in a new copy. Use **Module → FFKeymaker (GBA) → Check selected map…** to check a source map before building.

![Version](https://img.shields.io/badge/version-0.8.0-blue)
![Status](https://img.shields.io/badge/status-experimental-orange)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-blue)

[Getting started](docs/getting-started.md) · [User guides](docs/README.md) · [Roadmap](docs/roadmap.md) · [Changelog](CHANGELOG.md)

## What is FFArchitect?

The goal is to make the original game's maps, events, database and dialogue approachable through a familiar visual development environment while preserving its native formats and unknown data. FFArchitect is not a general-purpose RPG engine, an Android installer or a replacement for FFSeraph. It is an experimental desktop editor with a deliberately conservative write boundary.

## Features

| Area | Available today |
| --- | --- |
| Map editor | Bank/pack explorer, map history, minimap, layer visibility, pencil, rectangle, fill, selection and tile stamps |
| Tiles and terrain | Native animation preview, chip properties, directional passage, battle-background and effect overlays |
| Brushes | Session clipboard, rectangular palette brushes, reusable named single-layer brushes with thumbnail gallery, rename, duplicate, import/export and compatibility checks; persistent multilayer structures with composite thumbnails, management, import/export and restricted cross-map placement |
| Events | Existing event positions, triggers, selected appearance/movement settings and representative sprites |
| Command editor | Supported fixed-layout operands, named selectors, command search, explicit branch graph, draft-only operand clipboard, reusable timing/effect and map-bound actor templates, atomic fixed-layout command sequences with editable parameters, grouped actor substitution and quick behavior presets |
| Database | Record forms for characters, jobs, items, magic, abilities, commands and monsters: labelled fields in groups, choices and related records by name, flags by name, Apply/Revert. Every byte of the six `boot_data.dat` tables is a named, editable field (FFSentinel schema via FFOracle 0.49+), each with a confidence label; grouped Characters/Equipment/Skills/Battles navigation; native battle animation and effect inspectors with timeline controls |
| What monsters do in battle | The behaviour of every monster as lines in plain words: attacks and spells by chance, conditions, second phases, counterattacks, texts; ready-made from a short form or line by line, for FFSeraph ([guide](docs/battle-behaviours.md)) |
| Battle scripts | Read-only `bsc.dat` listings (FFOracle disassembly) from formations, monsters, magic and commands; monster listings name the spells and commands the AI can choose; with FFSeraph 0.1.310+, admitted action scripts and opcodes FFSeraph cannot interpret are marked. The Battles window shows FFSeraph's formation-sweep verdict (0.1.315+, `FFSERAPH_FORMATION_SWEEP` or a sibling FFSeraph checkout's `reports/`) |
| Dialogue | Existing English story messages, global search and separate experimental new-record authoring |
| Shops, encounters, battles | What every shop sells and for how much; how often, where and which battles start on a map; the monsters of a battle, dragged into place; new battles and more areas for FFSeraph ([guide](docs/shops-encounters-battles.md)) |
| Compare | Every change against the original, the last saved version, another project or another folder, side by side; put any of them back or take it over ([guide](docs/comparing.md)) |
| Finding things | Search everything (Ctrl+F); find usages of switches, variables, records, maps, events, messages, sounds and more across all maps; names for switches and variables, shown in commands and conditions; a sound test ([guide](docs/finding-things.md)) |
| Test play | F9 plays the applied edits in FFSeraph from a copy of one of your saves, where it was made or at a tile you point at ([guide](docs/projects-and-builds.md#test-play)) |
| Own pictures and sounds | A folder of your own tilesets, characters, monsters, backgrounds, songs and sounds beside the project, instead of the game's or in addition; new tilesets; what every tile does ([guide](docs/pictures-and-sounds.md)) |
| Game file | Your game as one small `.ffgame` file without anything of the original; others play it with FFSeraph and their own files ([guide](docs/making-a-game.md#give-the-game-to-others)) |
| Workspace | Menus by task (File, Edit, Mode, Draw, Scale, Tools, Game, View, Help), a map tree by chapter, a simple view with an Advanced switch for technical detail, light/dark/classic themes, editor-only names, notes, favorites and saved display preferences |
| Projects | Source-bound edits, undo/redo, copied folder builds and limited matched-OBB repacking |
| Verification | Scoped diagnostics, source fingerprint comparison, event-free FFSeraph map preview and bounded FFDeus experiments |

For detailed workflows and limitations, see the [documentation index](docs/README.md).

## Quick start

1. Obtain Python 3.11 or 3.12 with Tkinter and a compatible FFOracle checkout. The [older CI pin](.github/workflows/ci.yml) covers Dimensions only. For modules use recent FFOracle and FFSentinel checkouts. See the [module guide](docs/seraph-modules.md) for tested revisions.
2. From the FFArchitect directory, install Pillow and NumPy:

   ```sh
   python -m pip install Pillow==10.4.0 numpy==2.0.0
   ```

3. Set `FFORACLE_DIR` to the checkout containing `ffd/__init__.py`, or place that checkout in a sibling folder named `FFOracle` (the older name `Python` also works). Install any other dependencies required by that revision.
4. Launch:

   ```sh
   python architect.py
   ```

5. For Dimensions, choose **File → Open extracted folder...**, select your own Android asset folder, and check the compatibility banner. Use the extraction with `system_message.msd` and `msg*.msd` for name and story editing. For other modules follow the [module guide](docs/seraph-modules.md).

See the [installation guide](docs/getting-started.md) for Windows and Linux commands, keyboard controls and troubleshooting.

## Compatibility and source safety

> **Inspection is not authorization to edit, and successful serialization is not proof of runtime compatibility.**

Supported writes and copied builds require an exact match to the selected 103 core assets of the reviewed Android 1.1.9-associated OBB or the Android 1.2.0 OBB. Character database edits require the separately matched `chara_set.dat`. Other sources remain inspection-only; existing project changes can still be saved.

- Original assets are never an editing destination.
- Projects store source identity, fingerprints, sparse edits and optional editor annotations; build into a new directory.
- Unsupported bytes, packet lengths, native IDs and unknown fields are preserved.
- Applied edits can still change or break gameplay. Inspect diagnostics, keep backups and verify the result.
- FFSeraph preview is event-free; bounded FFDeus experiments establish only the tested scenarios.

Read the full [compatibility contract](docs/compatibility.md) and [build guide](docs/projects-and-builds.md) before modifying or exporting data.

## Documentation

| User guides | Developer and research guides |
| --- | --- |
| [Installation and controls](docs/getting-started.md) | [Architecture and data contracts](docs/architecture.md) |
| [Map and tile editor](docs/map-editor.md) | [Compatibility and evidence](docs/compatibility.md) |
| [Event and command editor](docs/event-editor.md) | [Verification design](docs/verification.md) |
| [Database and dialogue](docs/database-and-dialogue.md) | [GUI design](docs/gui-design.md) |
| [Projects, builds and CLI](docs/projects-and-builds.md) | [Roadmap](docs/roadmap.md) |
| [Documentation home](docs/README.md) | [Contributing](CONTRIBUTING.md) · [Handoff](HANDOFF.md) |

## Android mod packs

The Dimensions editor has a local [FFLmod exchange](docs/fflmod.md) under **Tools → FFLmod**. Import individual or merged snapshots, edit the Android copy and export a private ZIP for the manager. A separate FFSeraph module copy can send compatible tile and table edits back to its paired Android project.

## The project ecosystem

- **FFArchitect** — visual inspection and editing.
- **[FFOracle](https://github.com/sourmelee/FFOracle)** — reverse engineering, native format knowledge and behavioral models.
- **[FFSeraph](https://github.com/sourmelee/ffseraph)** — reconstructed game runtime.
- **FFDeus** — additional scoped original-engine verification environment; not a new supported authoring target.

See the [ecosystem reuse plan](docs/ecosystem-reuse.md) for proposed read-only model sharing and runtime diagnostic integration. The [standalone RPG roadmap](docs/standalone-rpg-roadmap.md) describes the proposed long-term authoring, playtest and packaging milestones.

The project works with user-owned assets only; no commercial game data is supplied.

## Development status

Version **0.8.0** (2026-12-25; see the [changelog](CHANGELOG.md)) makes a whole small game by hand and gives it to others, for [FFSeraph](https://github.com/sourmelee/FFSeraph): a [New game window, ready-made events and a game file](docs/making-a-game.md), a [terrain brush and walking marks](docs/map-editor.md), [your own pictures, sounds and tilesets](docs/pictures-and-sounds.md), and [monsters that fight your way](docs/battle-behaviours.md). A game file needs FFSeraph 0.3.9 or later. Everything that makes a file longer or shorter is for FFSeraph and is refused in builds for the original game. Verification is local: on 2026-12-25 `python tools/run_ci_tests.py` passed **726 tests** (3 skipped) on Linux with Python 3.12 (Tk 8.6) and on a Windows Python 3.11 under Wine, against FFOracle 0.62.0; the gated retail checks passed on the Android 1.2.0 extract (not run: the same checks on 1.1.9, and the OBB rebuild). What each feature was tried with in the game is in its guide under "What was checked". Hosted CI is not used. This version was not run on a real Windows computer, and nothing of it was tried in the original game.

Next priorities are the owner's and are kept in the [milestone plan](docs/milestone-plan.md). Palette animation, new scripts for spells and whole battles, new character movements, games that need no Final Fantasy Dimensions files, and Android deployment are not supported.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), then run:

```sh
python tools/run_ci_tests.py
```

For a headless Linux environment, use `xvfb-run -a python tools/run_ci_tests.py`. FFOracle must be configured. See [CI](.github/workflows/ci.yml) for the tested dependency revision.

Report reproducible issues without including proprietary assets or private project/save data. FFArchitect's purpose is preservation and responsible experimentation; it is not an official Square Enix product.

## License and disclaimer

Original code is licensed under [GPL-3.0-or-later](LICENSE). This independent project is unaffiliated with Square Enix. The license excludes game content and separately licensed components. See [credits, third-party terms and usage notes](NOTICE.md).
