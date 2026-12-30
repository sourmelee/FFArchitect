# Changelog

All notable changes are recorded using Keep a Changelog categories.

## [Unreleased]

### Added

- Place field battles using existing encounters, optional opponents and dialogue, with a choice of step or interaction triggers. Set a walking radius for new speakers.
- Inspect level changes and edit walls independently on maps with several walking levels.

- Add blank maps using the current sheets, connect them with one-way or two-way exits, and place speakers and item chests. Open the corresponding Database row from an existing marker. New connections and objects support undo, redo, project save and F9.

- Create a starter or empty FFSeraph module. Use custom PNGs or bring a map, figure and menu style from another module into a new copy with its own ID. Choose compatible rules and browse a folder of modules by title.
- Prepare Famicom I–III, Pixel Remaster I–VI, IV PSP, VIII and IX with recent FFOracle tools.

- [FFSeraph module editor](docs/seraph-modules.md) alongside Dimensions. Prepare modules with FFOracle or open an existing `module/1` folder. Paint layers and directional walls, choose the party start, import Record Keeper layouts and edit typed database fields and starting inventory. Save sparse projects, build a separate local copy and check or walk it with an experimental FFSeraph player.
- [Dimensions module playtest](docs/seraph-modules.md#walk-the-dimensions-module). FFArchitect detects older players missing `ffd-atb` before building the temporary copy. The Windows file picker suggests the local test player when available.

### Changed

- Use the newer standalone FFSentinel checker when the FFOracle copy predates vehicles. Preserve earlier Pixel Remaster layer values, Famicom script records and V Android whole-track loops in compatible builds.

- F9 runs a temporary copy of the modules player to isolate saves and settings. The editor uses FFOracle’s current module helpers, displays additive light layers and preserves the clipped tile in Famicom III world maps.

- Both editors use the same scrolling canvas, integer tile renderer, grid and no-replace build publication. Android release checks skip filesystem lookups for irrelevant filenames and still hash every selected asset.

## [0.8.0] - 2026-12-25

Monsters of your own fight your way: attacks, phases, counterattacks and texts, ready-made or line by line.

### Added

- **What monsters do in battle...** (Tools menu, the Database and the Battles window): the behaviour of every monster as lines in plain
  words, for its turn, the start of the battle, being hit, being confused and falling. Steps and conditions are added, changed, moved
  and copied in forms: attacks, spells and items by chance, whom they are for, strength, texts, switches and numbers, another look,
  music and sounds, leaving, the end of the battle. **Ready-made** writes the lines for a second phase, a strong attack at low HP, an
  attack every few turns, striking back, first and last words, and running away. **Do as another monster...** and **The game's again**
  work on the whole behaviour. All 640 of the game can be read. Compare shows such changes in words, Find usages names the monsters
  that use a spell, ability or item. For FFSeraph; project format 20 ([guide](docs/battle-behaviours.md)).
- New texts in battles, up to three lines, typed where they are said.

### Fixed

- **New spell...** no longer offers eight places that look free but are used by the game's battle scripts: 212, 213, 233, 288, 388, 394, 462
  and 484. The attack of a monster would have become the new spell. A spell of your own that has one of these numbers should be made
  again under another one; then delete the old one.

### Changed

- The guides and messages name the FFSeraph version that a game file needs: 0.3.9 or later. There is no FFSeraph 0.3.8.

## [0.7.1] - 2026-12-25

### Fixed

- A **game file** with pictures or sounds of your own now says so to FFSeraph's launcher. One that cannot use them, such as the
  one at FFSeraph's tag `v0.3.8`, answers "needs a newer FFSeraph (own pictures and sounds)" instead of leaving them out without a
  word. Make game files from 0.7.0 again; files without own pictures and sounds are the same as before.

## [0.7.0] - 2026-12-25

Makes a whole game by hand and gives it to others: a New game window, ready-made events, a terrain brush, walking marks, own
pictures and sounds, own tilesets, and one game file for FFSeraph's library.

### Added

- **New game...** (Game menu): how a game of your own starts, in one window: first map and tile, a party of up to five
  with names, jobs, levels, rows, equipment and spells, gil, items, jobs to choose from, and an opening text with
  music. It is read back from the commands, so it can be changed later, and the game's own start can be put back. For
  FFSeraph.
- **Ready-made events**: chest, talking character, something to read, shop, inn, resting place, boss battle and scene on
  arrival, each from a short form (right-click a tile on the Events layer, or **New...**). Messages, a free switch and
  names come by themselves. For FFSeraph.
- **Copy visible layers** goes to other maps of the project with the same tiles, and takes the marks of the ground along.
- **Terrain** brush: paints grass, water, rock, forest or road and chooses the edges, learnt from the game's own maps with
  the same tileset.
- **Walking** tab (F8): the map shows where the party can walk, and marks change it tile by tile: blocked, free, in front
  of the upper layer, counter, water, damage, bridges. **Mark things as the game does** sets them around signs, wells and
  trees as the game's own maps with the same tiles have them. In place where a map has room for marks, otherwise for FFSeraph.
  Project format 18.
- **Test play** can start **from New Game**, without a save. From a save it also runs as your own game once the project has a
  game file: with its name, and with Greek and other texts breaking their lines as players will see them.
- **Make a game file...** (Game menu): your game as one small `.ffgame` file for other players, with a name, maker, version,
  description and title picture. It holds your changes and nothing of the original; FFSeraph's launcher makes the game from
  the player's own files. **Add to FFSeraph** puts it straight into your own library there. Saves go on working after an
  update unless you say otherwise. Needs an FFSeraph newer than 0.3.7. Project format 19.
- **Pictures and sounds of your own** (Tools menu): tilesets, characters, monsters, battle backgrounds, effects, windows,
  songs and sounds, instead of the game's or in addition, from single files to a whole pack made from scratch. They are in one
  folder beside the project. The window shows the game's and yours side by side, saves the original to draw on, and saves
  empty templates with lines where the parts go. Songs can have a loop. For FFSeraph. [Guide](docs/pictures-and-sounds.md)
- **Tilesets...** (Tools menu): change what tiles do, such as walking, closed sides, movement, battle background; and **new tilesets**
  with pictures of your own. For FFSeraph.
- The game file carries your pictures and sounds. Of a picture drawn over one of the game's it holds only your pixels. Players need an
  FFSeraph with commit `ef612cc` (2026-12-25) or later: the launcher just before it adds such a game without your files and does not say so.
- **Compare** lists changed tilesets and your own files.

### Fixed

- After a **Boss battle** made with the form the map stayed silent; now its song plays again. For a boss made before, delete
  it with its helpers and make it again.
- **Inn** form: a bed the party cannot get out of is no longer accepted. Any part of the bed can be pointed at; the form finds
  the pillow and the side.

## [0.6.0] - 2026-12-25

Creates things of its own, for FFSeraph: new events, dialogue, maps with doors, items, spells, monsters and abilities.

### Added

- **New events, copies and deleted events** (Events dock, right-click on the map): a new character or a new
  place to step on or examine, Duplicate, Copy and Paste also onto another map, Delete with a list of the
  commands that still use the event. A new event is edited like any other. This changes the size of the
  map, so it is for FFSeraph; the editor says so first. Project format 14.
- **New messages**: **New message...** at a Show message or yes / no command writes one and uses it at
  once; the message editor adds them too. They follow the bank's own, so no number changes. For
  FFSeraph. Project format 15.
- **New maps** (map list, right-click or **New map...**): empty ones of any size up to the game's largest, or
  copies. **Map properties**: size, name in the game, music, tilesets, the tile around the map, battle backgrounds,
  default place, Teleport. **New door here...** makes a door to another map and, when wanted, the way back;
  **Go to another place** inserts the same commands into any event. New maps and sizes are for FFSeraph,
  properties for the original game too. Project format 16.
- **New items, spells, monsters and abilities** (Database window): a copy of any record with its own name, used
  like the game's own. **Names and descriptions** of every record can change, and maps can get **new names**
  that the game shows. For FFSeraph. Project format 17.
- Compare puts the whole list of events of a map back or takes it over, and new messages, new maps, a map's
  size and properties, names, descriptions and new records too.
- `tools/oracle_checks.py --check monster-table`: the original library's own loader over a built folder's monsters.
- **Ask yes or no**: which answer the hand points at first.

### Fixed

- Deleting the only event of a map was silently lost.
- A new character lets nobody walk through it any more, and it turns to the party that speaks to it, like the
  game's own.

### Changed

- The values of the game's doors have names in the event window (map, tile, facing, sound, fade) and can be chosen
  on the map.
- A right-click on the map in the Events layer opens a menu; **Move the selected event here** moves at once.

## [0.5.0] - 2026-12-24

Starts on Windows again. Everyday tools (find usages, names for switches and variables, sound test, search), test play
from a save, editors for shops, random encounters and battles, a compare view, and a command list that can grow.

### Added

- **Insert, delete, move, cut, copy and paste event commands** in the event window, also If with Else
  and yes / no with their branches; commands of another size in **Replace command...**; routes with
  another number of steps. Jumps, branches and calls follow. This changes the size of the map, so it
  is for FFSeraph; the window says so first. Project format 13.
- **Compare** (Tools): every change against the original files, the last saved version, another
  project or another extracted folder, with both sides shown (maps next to each other for tiles);
  puts selected changes back, or takes them over from the other version, in one undo step; saves
  the changes as a Markdown list.
- **Shops** (Tools): every shop by place and title; add, replace, remove and reorder what it
  sells, change its title and the prices, in all its places or in one.
- **Random encounters** (Tools): rate with the average number of steps, areas drawn on the map,
  weights, and the chance of each battle on a tile. Adding and removing areas is for FFSeraph.
- **Battles** (Tools, Database): monsters dragged into place in the battle scene, changed, added
  and removed; battle script, waiting monsters, Auto-battle; new and duplicated battles.
  New battles and other monster counts are for FFSeraph.
- Projects know whether they still fit the original game: the windows and the build report say
  why not, and a `main.obb` is not built from a project for FFSeraph. Changed encounters and
  battles use project format 12.
- **Test play from a save** (Game menu, F9, toolbar): plays the applied edits in the FFSeraph
  game from a copy of an FFSeraph save, where it was made or at the tile last pointed at, also
  on a map of another chapter. Saves, settings and the opened folder are only read; the edited
  files go to a temporary copy that later tests only update. The game program and save are
  remembered.
- **Find usages** (Tools): for 20 kinds of thing (switches, variables, database records, maps,
  events, messages, sounds, formations, graphics, effects, commands) every map, event and block
  that uses it and how; a double-click opens the command or record. Chests, warps, battles and
  inns are followed through the variables they read. Also from **Where used** at a command, in
  the Database, the map list and the event window.
- **Switches and variables** (Tools): names and notes for them, shown in command rows,
  conditions, choosers and searches; a switch set by a chest says so.
- **Sound test** (Tools) and **Listen...** at commands that play something: songs, jingles and
  sounds by title, with the chiptune versions. Plays through ffplay, mpv or VLC on the PATH,
  otherwise in the default player.
- **Search everything** (Ctrl+F): maps, events, dialogue, database, battles, sounds, notes.

### Changed

- The Dark theme is readable everywhere: list rows were white behind light text, disabled
  buttons, tabs, arrows, edges and the space behind value fields stayed light.
- The Battles window replaces the formation browser and its session drafts; its References tab
  is **Where is it used...** (Find usages).
- An Open shop command may name more goods than the original one did.
- The toolbar's **Preview in FFSeraph** is now **Test play**; the walk without events stays in
  the Game menu.
- Command rows for conditions, switches, variables, items, shops, sounds and calls are words
  with names instead of FFOracle's disassembly.
- Jumping to a command from a formation's references or a map check opens the event window at
  that command instead of the command tools window.

### Fixed

- **FFArchitect starts on Windows again.** 0.4.0 stopped with `unknown option "-label"` on every
  Python with Tk 8.6, which includes the usual Windows ones, and left an empty window behind.
- The Windows test run no longer opens its windows on the screen: it uses a hidden desktop, says
  so before it starts, shows its progress and ends when its console is closed. A window that
  fails to start now fails its test; before, the tests were counted as skipped.

## [0.4.0] - 2026-12-24

Menus closer to RPG Maker, editing inside the event window, and a shared window with one module per game.

### Added

- **A window per game** (modular split, steps 2 and 3): the shared window (`ffarchitect/shell.py`)
  names no game, and Final Fantasy Dimensions supplies its own docks, menus and tools
  (`games/ffd/window.py` and its panels). Project files name their game; files without the
  name load as before, and a project of a game this FFArchitect does not have is refused
  with a clear message. With a second module, **File → Choose game...** appears and the
  workspace remembers the choice. Nothing moved on screen, except that the classic layout's
  text buttons use the toolbar's wording.
- **Editing inside the event window**: the selected command's values are edited under the ◆
  list (Apply, Revert, Open message, Choose on map), conditions in their own tab, initial
  movement on the page. Drafts are guarded when selecting, closing, changing maps and
  saving. The former command window is **More tools...** (filters, search, clipboard,
  templates, sequences, branches).
- **Replace command...**: a searchable command list by category puts another command of
  exactly the same size in a block, as one undo step. Every form on offer occurs in the
  game's own events; replacing a branch, jump, call or end asks first.
- Command rows read routes as words ("Move the player: walk down x2, face left"), and
  commands without values have plain names. Actor lists offer "The player (125)".
- Menu bar by task, in the order of a classic RPG editor: **File, Edit, Mode, Draw, Scale,
  Tools, Game, View, Help**. Mode switches lower layer / upper layers / events; Draw holds
  the map tools, stamp options, grid and tile animation; Scale the whole-number zooms; Tools
  the Database, Messages, formations, tile properties, searches, names, the **Brushes** and
  **Structures** submenus and the map checks; Game the build and the FFSeraph walk preview.
  **Help → About** names the versions and the game module.
- With Advanced off, the fingerprint comparison, the FFDeus regression and experimental
  dialogue authoring are out of sight; with it on they form a **Research** menu. The raw
  event listing under the Events dock is Advanced-only too.

### Changed

- The Tiles dock keeps the drawing tools, copy and clear, the stamp options and the
  overlays; its ten brush and structure management buttons moved to **Tools → Brushes** and
  **Tools → Structures**. The Verification and Authoring menus are gone (see Game and
  Research).

- Database as forms: each record of Characters, Jobs, Items, Magic, Abilities, Commands and
  Monsters opens as a form of labelled fields in groups (Basics, Effect, Statuses, Growth,
  Job levels, Drops and stealing, …) with choices and related records by name, flags by name
  behind **Choose...**, **Apply** and **Revert**, and a prompt before leaving unapplied
  changes. Labels are FFOracle's words; the tooltip has the full meaning, range, storage,
  confidence and source. The older fields dialog is no longer on the page.
- Every body byte of the six `boot_data.dat` tables is a named, editable field (owner
  decision 2026-12-24: all named fields, each with its confidence): magic 54/54, abilities
  24/24, commands 25/25, items 54/54, jobs 126/126, monsters 64/64, from the FFSentinel
  schema in FFOracle 0.49+ (`games/ffd/schema_fields.py`). Fields written before the schema
  keep their indexes, so saved projects load unchanged; with an older FFOracle the earlier
  field set remains. Fields below HIGH confidence carry a "?"; Advanced shows each field's
  byte offset and confidence, and the decoded record as text.
- Retail check: all 1,993 records re-encode byte for byte from their fields (1.2.0).

### Fixed

- The warning for actors that are not on the map took event 0 for the player; the player is
  event 125.
- Item type accepts 26 (the empty item 0 holds it); the limit was 25.

- Map tree by chapter: map groups carry their scenario titles from FFOracle's names
  service ("Chapter 1: Dawn (123)") and maps hang directly under them; the pack level shows
  only with Advanced on. The tree is the default for new workspaces, and it opens the
  chapter of the current map. Maps without a name in the game data are listed as
  "Map 301" instead of "Unnamed map".
- **View → Advanced**: a simple default view; storage detail (and, as the work goes on,
  evidence labels, raw bytes and research tools) shows only with Advanced on. Saved in the
  workspace.
- `games/ffd/knowledge.py`: one place for what FFOracle 0.49+ knows about the open source
  (chapter titles, song and sound labels, system texts); older FFOracle checkouts degrade
  to no names.

### Changed

- Start conditions use FFOracle's plain words (owner decision 2026-12-24): "Talk to or
  examine", "Step on", "By itself", "In the background" and so on, each with a one-line
  explanation under the choice in the Events dock and the event window. Directions keep
  FFArchitect's labels (0 = up): an ARM check confirmed them and FFOracle was corrected
  (upstream finding U14, FFOracle `b6fc622`).

- Modular split, step 1 (FFSentinel roadmap A1, owner decision 2026-12-24): shared editor
  parts moved to `ffarchitect/core/` (11 modules, no game or FFOracle imports) and
  everything about Final Fantasy Dimensions to `ffarchitect/games/ffd/` (56 modules). A game
  registry (`ffarchitect/games`) chooses the module that opens a folder or project. Module
  code is unchanged apart from import lines and `core.paths.checkout_root()`. Old import
  paths keep working (`ffarchitect/_legacy.py`). See `docs/modular-split.md`.

### Changed

- FFOracle is found in `FFORACLE_DIR`, then a sibling `FFOracle` folder, then the older
  `Python` folder (`oracle_checkout.py`). Links and the test workflow use the new
  repository `sourmelee/FFOracle`; the pinned revisions are unchanged.

### Added

- Event window (M3a, `ffarchitect/event_window.py`): double-click an event in the list
  or on the map, or choose **Edit event...**, to see its conditions, graphic, trigger,
  movement and placement beside a collapsible, colour-coded ◆ command tree built from
  the structured listing. Double-click a command to open the command editor at it.
  Show message and yes/no rows quote the English story text (pack-group bank).
  Conditions, graphic, movement and commands open the existing editors; the trigger
  applies through the same operation as the dock. No new write capability.

- Structured command listing model (`ffarchitect/command_list.py`, display only): an
  RPG Maker-style ◆ listing that nests If / Else / End and yes/no branches from the
  verified branch semantics (ScriptIf is if-NOT-goto; FFOracle `formats/events.md`),
  shows FFOracle's readable condition text, and lists every other branch as a jump with
  a label row. Every packet appears once, in order; on the 1.2.0 extract 13,219 of
  13,656 conditional branches and 285 of 414 yes/no questions nest (retail test).

- Playtest the selected map at the last pointed tile, or run the selected
  formation in FFSeraph's headless sweep. Output and stop controls are
  available in the editor, with one private output folder per run.
- Monster battle-script listings start with the spells and commands the AI can choose, with
  ACTION_RANDOM weights (FFOracle 0.43.20 `action_census`).
- The formation browser shows FFSeraph's verdict for the selected formation (battle finished,
  stops with the reason, or not finished within the cap) from FFSeraph 0.1.315's formation
  sweep: `FFSERAPH_FORMATION_SWEEP`, `local/formation-sweep/`, or the newest
  `reports/formation-sweep-*.jsonl` of a sibling FFSeraph checkout.

## [0.3.0] - 2026-12-09

M1 (presentation shell) closed: the owner approved the RPG Maker layout after the
Windows test gate passed (374 tests on Python 3.11.9 and 3.12.0, no ThemeChanged
messages). The Database tabs still need usability polish; that is carried into M4.

### Added

- Battle-script viewer (read-only): "Battle scripts..." in the formation browser lists the formation script and each member's monster script; "Battle script..." on magic, command and monster records opens the linked script. Listings are FFOracle's disassembly with names. With FFSeraph 0.1.310+ (`ffseraph --battle-capabilities`, or a saved JSON in `FFSERAPH_BATTLE_CAPABILITIES`), the header says whether a bank-1 action script is admitted, and instructions FFSeraph has no case for are marked.

### Changed

- FFSeraph 0.1.309 (`306679a`) owns the four former pending owners (Formation, World Map, clear save, field end) and the six unused MoveScript ops; its `pending_owners` map is empty, so no retail site is marked "stops FFSeraph" for 0x16, 0x54, 0x55 or 0xaa any more. The pending-owner reading stays for older FFSeraph builds.
- Command names follow FFOracle 0.43.15: 0x16 "Open Formation" (was "Open party menu"), 0x54 "End field (to title)" and 0xaa "Open world map".

### Added

- FFSeraph pending owners: with FFSeraph 0.1.308 the manifest's `pending_owners` (and `fieldPendingOwners()` in a source scan) name opcodes whose command runs but whose later owner is missing (0x16, 0xaa, 0x55, 0x54). FFArchitect still marks them "stops FFSeraph", and the details name the owner. The decode census counts them as stops and lists them under `ffseraph_pending_owners`. The other five former stoppers (0x0d, 0x14, 0x28, 0x40, 0x6f) no longer stop.
- FFSeraph stop markers prefer FFSeraph's own capability manifest (`ffseraph --field-capabilities`, FFSeraph 1ba793e): read from `FFSERAPH_CAPABILITIES` (a saved JSON file) or run from `FFSERAPH_EXE` / a build folder of the checkout; the static source scan remains the fallback. Details and the decode census name the source.
- Event coverage, step F: ARM oracle check `event-layouts` (`tools/oracle_checks.py`, delegating to FFOracle 0.43.13's `layout_oracle`) runs native `MoveScript` on every operand-layout variant. All 98 variants pass on the 1.1.9 and 1.2.0 libraries; the coverage matrix cites it. Change palette's mode is now a named choice (FFOracle's `s_PalatteModes` labels).
- Event coverage, step E: with FFOracle 0.43.12 every retail command is named byte for byte (166,863 / 166,863 packets on 1.2.0); the retail suite now also fails when a retail opcode has no FFOracle layout, and the coverage matrix lists `event-layouts`. Editable: 150,520 packets (90.2%); the other 16,343 have no operand to change (16,309 operand-less commands and 34 Open party menu packets whose byte the game never reads).
- Event coverage, step D complete: Show effect (0x25: bank, entry, observe ID, draw order, variant, each side's actor or position, and the wait / auto-release flags when the placement bits keep them), Show caption (0x01: message, timing, layout, wait and two colours), Set screen filter (0x96: kind and colour; strength stays protected because it is a float), Shake screen (0x2C: state, wave, duration, amplitudes, periods, wait and the listed actors) and Open shop (0x4F: title, entry count and the item or spell IDs).
- Event coverage, step D: palette pause/resume (0x28), tile animation speed (0x2E), connection (0x61), map zoom (0x72) and character name from a message (0x79, characters 0–23 only because the original does not check the index) are editable; Transfer to map / Move player with work-variable operands are editable as variables.
- Event coverage, step D (dialog, menu and state commands): Remove effect (0x26), map values (0x39/0x3A), dungeon values (0x5E, with work variables), Name input (0x6C), fog colour (0x6E), app flags (0x70, eleven bits), encounter effect (0x74), help dialog (0x76), text-box and message waits (0x77/0x78) and screen buttons (0xA0/0xA1) are editable. The decode census counts a packet as covered when FFArchitect can edit it or FFOracle names every byte.
- Event coverage, step D (map and screen commands): Show map name (0x02: show the current name or set an ID first), Fill map rectangle (0x2F: size, layer, position and value, or their work variables; a rectangle past the map edge asks for confirmation because the original does not clip it), Change palette (0x27), Tilt camera (0x43) and Change map options (0x64: the on/off value of each option the command already selects). Work-variable fields now list bank-2 variables with their annotations.
- Event coverage, step D (actor commands): Set actor position (0x20: actor, and the layer, X, Y and facing the command sets; height stays protected because the original ignores it), Change actor graphic (0x5A: actor plus the image values in mode 0, or the source character, party slot or actor in modes 1–3) and Change actor properties (0x7A: actor, the values of the flags the command already changes, and its optional pattern, speed, frequency, look direction, animation speed, draw bias, animation type and alpha bytes). Indirect operands use work-variable fields. Choosing a 0x20/0x5A actor that is not a character event on the map asks for confirmation, because the original does not check it and crashes.
- Event coverage, step C: Jump (0x3F) and RandomJump (0x40) destinations are editable, chosen from the event's blocks or "End of script". Changed destinations must be 0 to the block count (the count ends the script, as `MoveEventScript` does); a Jump to its own block is refused because it never yields, and a backward loop with no command known to wait, call, end or branch asks for confirmation. Branch graph… on an unapplied draft opens a preview with the new destination in green and the previous one dashed; jumps that end the script are drawn as "→ end" instead of out-of-range.
- Event coverage, step B: indirect forms are editable. Operands that a command reads from a work variable (bank 2) appear as "… variable" fields (0–31) for Set switch (0x04, switch number and action), Change money (0x07), Change items (0x08), Play BGM/SE/jingle (0x35/0x36/0x75), Call event (0x66) and Start actor action (0x68 actor); 0x68 with no commands is editable too. Details name the operands read from variables, and the FFOracle layout summary shows bit masks and repeated items. The retail suite now requires every packet of an opcode with a schema to be editable (no partial schemas).
- Event coverage, step A: commands FFOracle's operand layouts (`ffd.events.layouts`, FFOracle 0.43.4+) describe as operand-less are listed as "no operands" instead of read-only, and command details name the FFOracle layout and its evidence. A retail test requires every packet of a described opcode to match a layout.
- FFSeraph stop markers (`ffarchitect/ffseraph_support.py`): a static scan of a local FFSeraph checkout (`FFSERAPH_DIR` or the sibling `FFSeraph` folder) classifies each opcode as handled, guarded or without a handler; the event list marks "stops FFSeraph" and details name the scanned version.
- Decode census (schema `decode-census/2`): per-variant FFOracle-described packets, covered total and an FFSeraph column with the stop opcodes and packet count.
- `tools/run_windows_tests.bat`: double-click Windows test run on the installed Python 3.11 and 3.12, logged to `local/windows-tests.log`.
- Configurable keyboard shortcuts (View → Keyboard shortcuts…): press a new key for any action, with validation (function keys alone, otherwise Ctrl/Alt/Shift combinations), conflict refusal, per-action and full reset; overrides are saved in the workspace and menu accelerators and toolbar tooltips follow the keymap.
- Welcome panel on the empty map canvas whenever no project is open: how to open an extracted folder or project, what the retail/FFSeraph/inspect targets mean, and that sources are never modified. The release detection and resulting target are logged to the Output panel when a source opens.
- Single-instance, non-modal tool windows: the toolbar/menu message editor is reused (command links may still open more), the read-only tile-properties inspector no longer blocks the editor and a new inspection replaces it, and re-running map diagnostics or the asset comparison replaces the previous report window.
- Output panel under the map (View → Output panel, saved in the workspace): a timestamped session log of status messages and errors (errors still show their dialog), capped at 500 lines.
- Windows: Tk's `<<ThemeChanged>>` broadcast is wrapped so window teardown no longer prints "application has been destroyed" background errors (pending confirmation on the owner's Windows run).
- RPG Maker icon toolbar (`ffarchitect/icons.py`, original 16 px icons at whole-number scale, with tooltips): file, undo/redo, F5–F7 layer modes, map tools, zoom, Database, Messages, build and FFSeraph preview; layer, tool and zoom buttons show the current state.
- RPG Maker layout (View → Layout, applied at startup; the default since owner review 2026-12-08): the tile palette docks at the top of a left pane above the map browser and overview; Classic remains selectable. Workspace files written before the `layout` field still load.
- M1 shell, first step: status-bar fields for map key, cell, active-layer tile word and event under the pointer, and the active target with its evidence label; RPG Maker 2003-style F5/F6/F7 layer modes (lower, upper, events) and Ctrl+1–3 zoom.

### Fixed

- Windows test runs no longer print Tk's "application has been destroyed" `<<ThemeChanged>>` error: `tools/run_ci_tests.py` installs the editor's guard on every root a test creates. Before, three GUI tests per Python printed it (owner run 2026-12-09, 374 tests OK).
- Set message skipping (0x30) and Set map value 1 (0x3A) accept the retail 3-byte packets (the last byte is never read); the old 2-byte schema matched no retail packet.

## [0.2.0] - 2026-12-08

P0 verified foundation (see `docs/milestone-plan.md`). Verification is local; hosted CI is not used.

### Added

- Story-bank decode (`ffarchitect/story_banks.py`): retail writes to the story-bank and scenario variables (5:0, 5:3), per-map feasible and best-covering `form.bin` banks, and dormant encounter areas; shown in the formation References tab and the decode census.
- `tools/decode_census.py`: per-release decode frontier (opcode/length variants without a full schema, unexposed database body bytes, `system_message` sections not consumed exactly, refused formations, unresolved story calls, bank mismatches) written to ignored `local/`.
- Feature × target × evidence matrix (`ffarchitect/coverage.py`) rendered by `tools/coverage_report.py`; cited tests and oracle checks must exist and offered retail writes need Corpus evidence.
- ARM oracle check `map-areas`: native LoadMapInfo encounter areas on every retail map compared with FFArchitect's (1,679/1,679 on both libraries).
- `tools/battle_sites.py`: IDs-only JSON of where retail events start each formation (story battles, unresolved calls, optional encounter areas), for FFSeraph and research.
- ARM oracle check `load-formation`: native LoadFormation on every retail formation compared with FFArchitect's formation byte model (1,887/1,887 on both libraries).
- Retail test for byte-identical no-op OBB rebuilds (`FFARCHITECT_RETAIL_OBB_119`/`_120`).
- Android 1.2.0 as a second supported release (`android-1.2.0-core`), sharing all 1.1.9 operations; OBB repacking accepts either release's original OBB.
- Story-battle resolution: per-bank battle-driver detection and data-flow over event control flow to resolve which formations story events start, shown in the formation References tab.
- ARM-oracle checks (`tools/oracle_checks.py`) against the user's own libjniproxy.so, starting with ScriptEncount's unread trailing byte.
- Gated retail verification suite (`tests/test_retail.py`) for 1.1.9 and 1.2.0 extracts; configurable runner watchdog (`FFARCHITECT_TEST_TIMEOUT`).
- Upstream findings register for FFOracle and FFSeraph (`docs/upstream-findings.md`).
- Read-only formation References tab: explicit map scan of random-encounter areas and effective Start battle (0x50) operands, candidate-bank labelling, unresolved indirect operand counts, absent-target and per-map failure reporting, and stale-checked navigation to the event block or highlighted area.
- Shared map location navigation for diagnostics findings and formation references.
- Integer pixel-scaling regression tests and synthetic encounter-area map fixtures.
- Shared-axis multi-channel effect timeline, bounded scrollable overview and cross-track key selection.
- Targeted noninteractive test discovery/execution and Codex continuation instructions with explicit verification and authority boundaries.
- Searchable source image catalogue, paged thumbnail selection, illustrative formation background previews and animation texture browsing; dedicated Database/Battles Backgrounds and Textures entries.
- Independent syntax diagnostic workflow with retained output artifact.
- Fixed-origin, fixed-scale battle animation preview with explicit texture-slot binding, own-character bank-0 sheet selection, per-part ABGR tint and clipped zoom.
- Native FFOracle-backed battle animation key/loop sampling, scrub/step and adjustable preview playback controls.
- Read-only battle effect layer, channel, keyframe, interpolation, loop and value inspector with selectable timeline under Database/Battles.
- Grouped Database navigation with dedicated battle formation and animation workspace entries; contextual event formation selection retained.
- Read-only battle animation bank/record/sequence/key inspector with loop and part details and manual single-sheet previews.
- Strict formation bank/record boundaries, shared-offset rejection and in-memory fixed-length member patch validation with full catalogue reparse; no native writes.
- Source-checked session-only formation composition drafts with drag/numeric member positioning, monster replacement and local undo/redo; no native writes.
- Graphical formation member sheet thumbnails, fixed-scale native coordinate inspection, canvas/table selection and missing/offscreen member diagnostics.
- Five built-in quick behavior recipes for matching existing command sequences, with parameter review and atomic application.
- Proposed standalone RPG creation pipeline and integrated playtest roadmap.
- Editable sequence parameters, reset to saved values and grouped direct actor substitution, with strict operand and actor validation before final diff review and atomic application.
- Named reusable 2–32 block command sequences, strict compatibility filtering, scrollable operand/warning review, atomic fixed-packet application and single-step undo/redo.
- Map-bound direct actor command templates for speed, visibility, collision and offsets, with original map/index fingerprints, unique actor ID validation and backwards-readable library schemas.
- Restricted cross-map structure activation with exact native layer/rendering configuration, source provenance and metadata checks, explicit destination confirmation, and rejection of attribute/effect planes.
- Persistent structure rename/move/duplicate, conflict-safe `.ffstructure` import/export, and exchange regressions.
- Proposed ecosystem reuse guide for FFOracle and FFSeraph integration boundaries.
- Persistent multilayer structure library with strict map/index and native metadata fingerprints, composite thumbnails, save/load/delete and atomic locked storage.
- Session-local multilayer structure clipboard with visible drawable layer capture, same-map placement, mirror/skip-empty options, atomic tile edits and stale-checked undo/redo.
- Brush collection import/export in the existing bounded JSON schema, with single/full library export, strict conflict-safe import, atomic no-clobber publication and regression coverage.
- Saved brush gallery and static compatible-atlas thumbnails, metadata-only rename/recategorize and duplication, with regression coverage.
- Named local command templates for Wait, Fade screen, Flash screen and Fade music, with exact layout/schema matching, draft-only load, and bounded, locked atomic storage.
- Fixed-layout event command operand clipboard with project/map scoping, draft-only paste, protected-byte validation and undo/redo integration.
- Topic-based user and developer documentation, architecture overview, roadmap, and contributor guide.

### Changed

- Map zoom is now 1×, 2× or 3× of the native tile size (whole-number nearest neighbour; previously 8/16/32 px, which downscaled 32 px retail tiles). Saved 8/16/32 px workspace zooms load as 1×. The canvas renders 16 × 16-tile chunks on demand for the visible area (`ffarchitect/map_surface.py`), so every retail map opens at every zoom.
- Whole-number pixel scaling in the remaining views: the tile palette shows tiles at native size (32 px retail) and scrolls; brush and structure thumbnails compose at native size and use `fit_image`; the chip-properties preview uses the largest whole factor within 80 px (was 2.5× for 32 px chips); the destination picker shows maps at 1× through the chunked surface.
- The map overview shows the game's own minimap (`CreateMiniMapImage` via FFOracle `minimap_pixels`) or, for maps without minimap colours, a layer-0 passage schematic, at a whole-number scale instead of a downscaled tile composite.
- OBB builds use FFOracle's layout-preserving `repack_obb`; an unchanged rebuild must equal the original OBB byte for byte. CI pins FFOracle 0.43.3.
- Roadmap rewritten around a milestone plan (P0 to M5) with dual retail/FFSeraph targets, evidence labels, a 1.2.0 decode census and standing decode, upstream and FFSeraph-unblocking workstreams.
- Pixel-art previews (database, gallery, formation sheets and backgrounds) use whole-number nearest-neighbour scaling only; oversized images are shown at 1× and clipped instead of shrunk.
- Battle animation preview zoom is limited to 1–4×.
- Formation browser members and references share a tabbed panel; preview and draft controls are reserved at the bottom; default window height 740.
- Restructured the README into a concise feature and documentation hub.
- Centralized Tk root teardown and canceled pending tile animation and terrain overlay callbacks; added a teardown regression.

### Fixed

- Start battle (0x50) accepted only 22-byte packets; every retail packet is 23 bytes. Schema, references and the operand editor now handle both, preserving the unread padding byte.
- Database grouping test asserted the pre-grouping flat tab count; it now checks the group and section structure.
- Tests no longer import the legacy FFSmith-named FFOracle message helper; an independent story-message reader is used.
- Serialized brush library writes using a cross-platform OS-locked sidecar, preventing lost updates between cooperating writers.
- Bound saved brush fingerprints to used native slot mappings, including word zero, and validated freshly read atlas graphics at placement.

### Known limitations

- Windows Tk theme warnings remain in CI despite passing tests. Retail animation and gate placement need visual verification.

## [0.1.73] - 2026-12-05

### Added

- Persistent local named/categorized single-layer brush library with search, explicit deletion and bounded validated JSON.
- Exact atlas and native chip metadata fingerprint checks for saved brushes at activation and placement; session-only clipboard remains usable without metadata.
- Library roundtrip, invalid schema, stale file and compatibility tests.

## [0.1.72] - 2026-12-05

### Changed

- Incremental selected-layer overlay updates after pencil edits, with coalesced dirty cells and wrapped cardinal-neighbor invalidation for Passage.
- Reuse decoded chip records and effective cell cache until view invalidation; partial photo replacement preserves transparent marks.
- Tests compare incremental overlays against full reconstruction and check exact affected-cell sets.

## [0.1.71] - 2026-12-05

### Changed

- Use partial Tk image uploads for single-cell edits and dirty animated 16×16 tile chunks rather than copying and uploading the entire map every animation tick.
- Sample the approximate editor animation clock at about 30 Hz rather than 10 Hz.
- Preserve unchanged animated chunks across pencil edits, with static fallback and explicit preview error status.
- Add a region-upload regression and an animation dirty-chunk test.

## [0.1.70] - 2026-12-05

### Changed

- Validate source/edit provenance once per bulk tile-read operation using immutable effective tile snapshots.
- Reuse the snapshot across map rendering and animation indexing, and across the single-cell render and animation update.
- Refresh selected tile animation metadata after a new map render.
- Add a 65,536-cell scaling regression based on hash-call count, plus immutable snapshot and stale-provenance tests.

## [0.1.69] - 2026-12-05

### Added

- Selected-layer passage, battle-background category and gameplay effect overlays, using effective tile edits and a separate read-only canvas image.
- Map-only directional edge evaluation with wrapping, force/blocked flags and unresolved metadata.

### Fixed

- Read flag_b's effect plane after optional flag_a attributes, rather than treating the first extra plane as gameplay effects.

## [0.1.68] - 2026-12-05

### Added

- Read-only palette tile and map cell property inspector, including raw directional passage bits, effective attribute flags, animation timing, terrain battle backgrounds and minimap classes.
- Shared bounded chip metadata reader for animation and property inspection; unresolved attribute indices remain explicit.
- Synthetic metadata, cell override and GUI inspection tests.

## [0.1.67] - 2026-12-05

### Added

- Optional native animated chip preview, cyan palette markers and frame/mode/delay inspection using FFOracle capk and field constants.
- Bounded metadata and atlas validation, static fallback, layer-aware preview and synthetic animation regression coverage.

## [0.1.66] - 2026-12-05

### Added

- Paginated read-only event branch graph, explicit incoming and outgoing reference inspection, backward/self and invalid destination markers, and cross-page reference navigation.
- Display call operands without guessing resolved runtime event targets.
- Guarded command opening and graph-model/GUI regression tests.

## [0.1.65] - 2026-12-05

### Added

- Global English story dialogue search across the 16 bank slots, including applied edits and explicit partial-coverage diagnostics.
- Search within the message editor or directly from View and open the exact bank/record identity.
- Search all commands in the current event by operation, category, decoded fields, available names, raw bytes and descriptions, using guarded block navigation.
- Synthetic search catalogue and draft-protection regressions.

## [0.1.64] - 2026-12-05

### Added

- Graphical destination selection for direct map transfer commands, with a named candidate-bank map chooser and clickable effective tile preview.
- Preserve indirect operands, duplicate-ID ambiguity, layer and facing; route the draft through existing command validation and undo history.
- Shared tileset decoding helper and synthetic destination-picker tests.

## [0.1.63] - 2026-12-05

### Added

- Searchable battle formation browser with bank identity, fitted native coordinate layout, decoded member fields and selected monster sheet previews.
- Reuse the browser for bank-scoped Formation ID operands without altering native serialization.
- Synthetic catalogue, geometry and selection tests.

## [0.1.62] - 2026-12-05

### Added

- Drag rectangular brushes directly from the displayed tileset palette.
- Show a non-mutating stamp footprint on the map with bounds and layer feedback.
- Add palette brush selection, exact slot identity and GUI regressions.

## [0.1.61] - 2026-12-05

### Added

- Rectangular tile selection, session-local copy and repeated stamp placement, with mirror-axis and skip-empty options.
- Strict used-slot atlas identity checks and full-rectangle bounds validation; single-step stamp undo/redo via the existing batch-paint path.
- Model and GUI regression tests for brush transformations, safety and history.

## [0.1.60] - 2026-12-05

### Added

- Switchable paginated thumbnail mode in the shared preview-enabled selector; initially used by character sprite browsing.
- Search, page navigation and exact identity selection without eager decoding of the complete asset library.

### Fixed

- Restore explicitly saved Light appearance as well as Dark and Classic; select the current sprite's actual identity when opening its picker.

## [0.1.59] - 2026-12-05

### Added

- Versioned local workspace preferences for theme, map browser, overview, grid, actor graphics, toolbar visibility, zoom and window dimensions.
- Automatic save on normal exit, explicit save/reset commands, atomic writes and invalid-file recovery.
- Workspace persistence regression coverage with isolated test preferences.

## [0.1.58] - 2026-12-05

### Added

- Switchable hierarchical map explorer grouped by native bank and pack, with name-first labels, favorites, search and keyboard opening.
- Synthetic hierarchy and navigation tests.

### Fixed

- Replace a stale names-first ability selector fixture and bound CI execution; unexpected unmocked dialogs and Tk callback exceptions now fail the hosted test suite.
- Initialize the FFOracle import path before test discovery, including the annotation tests.

## [0.1.57] - 2026-12-05

### Added

- Clickable map overview with viewport indicator and visibility toggle.
- Per-map layer visibility and solo-layer inspection, with hidden-layer paint protection.
- Synthetic overview geometry and GUI layer inspection regression tests.

## [0.1.56] - 2026-12-05

### Fixed

- Preserve signed native frame origins when drawing cropped representative event sprites, rather than recentering them at the actor's feet. Add asymmetric multi-part gate geometry regressions at each zoom.

### Added

- Per-session map Back/Forward navigation independent of search and favorites filters, preserving existing draft confirmation.

## [0.1.55] - 2026-12-05

### Added

- Project-local names, descriptions and favorites for maps, events, switches, variables, formations, sprites and database records; format 11 when annotations exist.
- Search annotations and map notes, mark favorites, and undo/redo editor metadata changes without changing native files.
- Names-first database, map, sprite and event selections, bank-aware switch/variable pickers and decoded formation composition.
- Session light/dark/classic appearance presets and a persistent GUI design specification.

## [0.1.54] - 2026-12-05

### Added

- Shared searchable name/ID pickers for database references, event operands, item and party appearance conditions, and story-message browsing.
- Search existing dialogue by speaker or text; select banks using observed map names as context.
- Browse character sprites with representative previews.
- Find and locate map events, double-click event commands, middle-drag pan and right-click draft event placement.
- Retain active map selection when filtering, and add selector regression tests.

## [0.1.53] - 2026-12-05

### Fixed

- Repair the verification preflight syntax regression in v0.1.52.

### Added

- Add a separate experimental dialogue authoring workspace with six language pairs, append-only provisional IDs, duplication, undo/redo, and private source-bound drafts.
- Export a structurally checked standalone experimental message bank and scoped report without enabling production structural builds.
- Add model and GUI regression tests.

## [0.1.52] - 2026-12-05

### Added

- Add a GUI preflight for source and original-engine fingerprints, runtime checkout identity, resources, documented replay and minimum disk space; block incompatible runs before building.
- Save and load explicitly selected private verification profiles without overwriting existing files.
- Add synthetic tests for preflight failure, configuration validation and profile round-trips.

## [0.1.51] - 2026-12-05

### Added

- Integrate the reviewed FFDeus three-run tile regression into a Tk verification window, including isolated OBB builds, background execution, bounded checkpoints and a minimal shareable JSON summary.
- Add agent-independent repository instructions and synthetic orchestration and GUI tests.

## [0.1.50] - 2026-12-05

### Added

- Record isolated FFDeus run provenance, inputs, resource and capture hashes,
  process outcome and unverified checkpoint expectations.
- Verify a three-run FFDeus tile checkpoint against replay provenance, OBB
  build reports and bounded pixel expectations.
- Provide versioned expectations for the observed map 0:0:1 tile replay.
- Add an experimental, standalone twelve-slot story-message append serializer;
  project authoring and runtime compatibility are not yet enabled.

## [0.1.49] - 2026-12-05

### Added

- Rebuild the matched original OBB from a saved project or unchanged payloads,
  with isolated publication and independent verification of every entry.
- Add an experimental source-bound variable-size map-chunk replacement API,
  preserving unrelated chunks, index bytes and trailing data.
- Compare three local tile replay captures against bounded pixel expectations.

### Fixed

- Require the separately verified `chara_set.dat` fingerprint for character
  database edits, including edits loaded from existing projects.

### Changed

- Authorize fixed-field operations separately and report their scope without
  conflating asset identity with runtime compatibility.

## [0.1.48] - 2026-12-05

### Added

- Add an isolated FFDeus probe CLI with copied saves, scripted replay,
  optional captures, status and controlled termination.
- Document a common multi-environment verification contract and the
  limitations of FFDeus, FFLmod and FFSeraph testing.

## [0.1.47] - 2026-12-05

### Added

- Permit existing fixed-field edits and copied builds for the exact core assets
  matched to FFDeus's documented Android 1.1.9-associated OBB.

## [0.1.46] - 2026-12-05

### Added

- Warn about indirect event-call operands outside the nominal bank-2 variable
  range while preserving existing packets.

## [0.1.45] - 2026-12-05

### Added

- Identify the indexed map snapshot and FFOracle version in event-reference
  census reports.

## [0.1.44] - 2026-12-05

### Added

- Add a read-only JSON event-reference census for extracted Android folders,
  including direct and indirect call operands.

## [0.1.43] - 2026-12-05

### Added

- Inspect and navigate recognized incoming local branch operands, with stale
  command-snapshot checks and draft protection.

## [0.1.42] - 2026-12-05

### Fixed

- Keep the active project's compatibility status when opening another source
  fails during preparation.

## [0.1.41] - 2026-12-05

### Added

- Warn about out-of-bank or non-writable destination variables in button-wait
  commands without changing historical packets.

## [0.1.40] - 2026-12-05

### Added

- Exercise interrupted project saves and staged builds, including cleanup and
  preservation of existing projects and source assets.

## [0.1.39] - 2026-12-05

### Fixed

- Protect main event position and trigger drafts across navigation, project
  actions and event refreshes; preserve unrelated drafts when applying edits.

## [0.1.38] - 2026-12-05

### Fixed

- Protect event appearance, movement and sprite drafts when closing their
  editors, switching projects, saving, building or closing the application.

## [0.1.37] - 2026-12-05

### Fixed

- Protect database field drafts when closing editors, switching projects,
  saving, building or closing the application.

## [0.1.36] - 2026-12-05

### Added

- Exercise synthetic project migrations from every format version 1–10,
  including mixed edits and preservation of original appearance bytes.

## [0.1.35] - 2026-12-05

### Added

- Navigate from map diagnostics to the affected event and command, with
  stale-finding checks and protection for unapplied event properties.

## [0.1.34] - 2026-12-05

### Added

- Compare selected Android asset fingerprints across extracted folders without
  inferring release identity or enabling writes.

## [0.1.33] - 2026-12-05

### Changed

- Include selected findings from all indexed maps in build compatibility
  reports, evaluated against the staged source snapshot and applied edits.

## [0.1.32] - 2026-12-05

### Added

- Inspect selected event hazards and FFSeraph appearance discrepancies across
  all indexed maps, including unedited maps.

## [0.1.31] - 2026-12-05

### Added

- Add a read-only Android map-pack representation preserving index bytes,
  indexed chunks and unindexed trailing bytes for structural research.

## [0.1.30] - 2026-12-05

### Fixed

- Detect unapplied command drafts across open command windows before saving,
  building, switching projects or closing the application.

## [0.1.29] - 2026-12-05

### Fixed

- Protect unapplied command drafts when changing command selection or filter,
  navigating a branch, or closing the command window.

## [0.1.28] - 2026-12-05

### Added

- Navigate to known in-range local branch destinations from command details,
  with confirmation before discarding an unapplied command draft.

## [0.1.27] - 2026-12-05

### Added

- Inspect direct and indirect event-call operands without resolving dynamic
  variables or assuming that the called event is local.

## [0.1.26] - 2026-12-05

### Added

- Inspect selected native local branch destinations in event-command details,
  including conditional, jump, random, yes/no and choice operands.

## [0.1.25] - 2026-12-05

### Added

- Add a read-only, lossless event-map representation with original event and
  packet locations, opaque packet bytes, trailing data and exact no-op encoding.

## [0.1.24] - 2026-12-05

### Added

- Add conservative Android-release assessment and an inspection-only gate for
  unverified sources, while retaining access to historical project edits.
- Report selected event hazards and known FFSeraph appearance discrepancies
  in edited maps, with warnings for newly introduced command hazards.
- Write a machine-readable compatibility report into each permitted build.
- Add Windows and Linux test workflow definitions pinned to an FFOracle revision.

### Changed

- No Android release is currently verified for editing or export; extracted
  folders remain inspectable until a release adapter is validated.

### Fixed

- Publish staged build folders atomically without replacing a destination
  created concurrently on Windows or Linux.
- Reject malformed project versions and detect changed map indexes before
  reading or editing maps through stale offsets.

## [0.1.23] - 2026-12-05

### Added

- Choose fade direction and whether to wait for music fades.

### Fixed

- Describe screen flashes and their two-frame duration units correctly, and
  warn that zero-duration screen fades and flashes can leave events waiting.

## [0.1.22] - 2026-12-05

### Added

- Edit button-wait masks and destination variables with named directional
  buttons, retaining unlisted mask bits and the original variable bank.

## [0.1.21] - 2026-12-05

### Added

- Expand movement-route choices with diagonal steps, pauses, altitude, random
  turns, speed, frequency, opacity, poses and visibility actions.

## [0.1.20] - 2026-12-05

### Added

- Edit character-event initial facing and autonomous movement, speed and
  frequency with source-preserving project history and copied builds.

## [0.1.19] - 2026-12-05

### Added

- Expand job, item and magic database forms with verified progression,
  equipment, element, status and timed-effect fields and named bit controls.

## [0.1.18] - 2026-12-05

### Added

- Choose named status effects for event and magic masks, and named elements
  for magic masks, while retaining unlisted bits.

## [0.1.17] - 2026-12-05

### Added

- Add item, party-member and script-timer appearance conditions, with named
  item and character choices where available.

## [0.1.16] - 2026-12-05

### Added

- Edit two switch and one variable appearance conditions on existing events,
  preserving other condition types and supporting undo and copied builds.

## [0.1.15] - 2026-12-05

### Added

- Edit existing English story-message text and speaker names by bank and ID,
  including links from story-message event commands, undo and copied builds.

## [0.1.14] - 2026-12-05

### Added

- Add controls for direct event calls, Recollect memory, message skipping and
  forced equipment changes.

### Fixed

- Label the full-heal command's character ID -1 as the whole party, not an
  empty party slot.

## [0.1.13] - 2026-12-05

### Added

- Add verified party availability, lineup, join/leave, active side and item
  bag controls, with named character choices.

### Changed

- Enable mouse-wheel scrolling and automatic focus visibility in event and
  database edit forms.

## [0.1.12] - 2026-12-05

### Added

- Add controls for verified conditional comparisons and literals, message
  choice values, party status effects and direct battle setup operands.

## [0.1.11] - 2026-12-05

### Added

- Adjust direct map-transfer and player-position operands with a named map
  picker, and edit direct switch numbers and variable destinations and operations.

## [0.1.10] - 2026-12-05

### Added

- Choose and preview extracted character sprites for existing character
  events, with source-bound save, undo and copied-build support.

## [0.1.9] - 2026-12-05

### Added

- Add visual controls for equipment, jobs, ability and magic learning,
  level and JP changes, timers, actor visibility and collision, map-name IDs,
  and screen fade colors.
- Show available character, item, job, magic and ability names in supported
  event and database ID fields, and current-map actor names in movement fields.

### Changed

- Use human-readable labels for event commands and refresh related-record
  links after database edits.

## [0.1.8] - 2026-12-05

### Added

- Edit verified direct party, money, item and variable operands, actor IDs,
  movement speeds, pixel offsets and additional movement route actions.
- Edit additional character equipment, item, magic, ability and monster
  fields, including signed equipment stat bonuses.

### Changed

- Make database field forms scrollable and reject edits from stale projects.

## [0.1.7] - 2026-12-05

### Added

- Browse existing event commands by category and edit supported message IDs,
  movement steps, direct switch actions, waits, fade durations and direct
  audio IDs without changing packet lengths or unsupported bytes.
- Edit selected verified numeric character, job, item, magic, ability, command
  and monster fields in forms; save, undo and build source-bound changes.
- Choose a character for the job battle-idle preview.

### Fixed

- Show the front-facing field idle frame for database characters and a
  character-specific side idle frame for jobs instead of the full sheet.

## [0.1.6] - 2026-12-05

### Added

- Preview character, job and monster graphics and item-type icons in database
  records using the extracted assets and animation metadata.
- Show representative character-event sprites on maps and in event details,
  with a visibility toggle and explicit unavailable-image messages.

## [0.1.5] - 2026-12-05

### Added

- Show and search English map-header names with their unique map identities;
  identify maps without a usable name rather than guessing.
- Replace the database dropdown with a larger window of searchable category
  tabs, readable record details, raw fields and related-record navigation.
- Use extracted English character names when available, retaining source
  names in the record details.

## [0.1.4] - 2026-12-05

### Added

- Add a filled rectangle map tool with a live outline, cancellation and
  one-step undo/redo.
- Add an optional tile grid, retained across map redraws and zoom changes.

## [0.1.3] - 2026-12-05

### Added

- Add a connected-area fill tool for the selected map layer, with one-step
  undo and redo for the whole fill.

### Changed

- Validate and apply batches of tile edits atomically, and load saved tile
  edits in batches for practical large-fill round trips.

## [0.1.2] - 2026-12-05

### Added

- Edit supported event start triggers using descriptive choices, preserving
  unknown original trigger values and all unrelated event bytes.
- Add map zoom, scroll-wheel navigation, tile selection by ID, selection
  highlighting, cursor coordinates, menus, keyboard shortcuts and Save As.

### Changed

- Save projects in version 3 while retaining version 1 and 2 project loading.
- Show unsaved changes in the window title and clear stale event details when
  a different map is selected or cannot be opened.

## [0.1.1] - 2026-12-05

### Added

- Select existing map events and move their trigger rectangles and actor
  spawn positions, while preserving their scripts and other event bytes.
- Add event overlays and bounded undo/redo for tile and event-position edits.

### Changed

- Save projects in version 2 while retaining version 1 project loading, and
  verify edited map chunks after writing the copied asset folder.

## [0.1.0] - 2026-12-05

### Added

- Initial Android map browser and tile-painting prototype, with source-bound
  project saves, separate copied-folder builds and FFSeraph map preview.
- Read-only event and game-data inspectors using FFOracle's decoders.
- Synthetic project round-trip, source-integrity and build-safety tests.
