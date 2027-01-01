# FFArchitect handoff

Updated 2026-12-31. Released version **0.8.0** (`ffarchitect/__init__.py`).

**Local experiment · FFLmod exchange.** [Private pack guide](docs/fflmod.md).
The Dimensions editor imports FFLP snapshots, keeps the packed originals,
and exports replacement ZIPs for the local manager build. The optional module
copy supports a limited return of tile and numeric changes. Retail source
assessment remains separate. Cellar and Hollowmere each passed a map-edit
round trip with a switch change. Android hardware gameplay remains unverified.
The owner's scope is local work on FFArchitect and the FFLmod fork only.

The final private build is under `output/FFLmod` beside the checkouts.
Open `Android/Android.ffarchitect` for all 2,286 entries or
`Module/Module.ffarchitect` for the paired 1,655-map copy. Keep the
original source, snapshot and pairing file together. The Android project
recompiled byte-for-byte. A temporary module edit to Lux and Goblin HP
changed only the expected map pack and database in the returned build.
The FFLmod ARM64 loader served every entry. Windows ran 797 tests with
four skips. The local 1.2.0 round trip passed separately. The native
monster table and ten map-area checks passed. See the private workspace
handoff for the pack order, build inputs and remaining device checks.

**Unreleased · FFKeymaker field editor.** The cartridge window now paints
rectangles using the map's own squares and collision rules. NPC and chest
forms edit existing records and support field undo. The form 8 editor
preserves section lengths and chest marks. A changed reward without an
existing matching message opens silently. Windows GUI edits were tested in
mGBA 0.10.5 using FFKeymaker `f4ef9e1`. The [cartridge guide](docs/ffkeymaker.md)
records the pixel comparison, blocked step, NPC speech and item and gil
rewards. The runner's `--ask` option verifies adjacent interactions.
The Windows regression run passed 791 tests with the two gated retail
classes skipped. The final focused cartridge run passed all 12 tests,
including the new interaction test added during the full run.

**Unreleased · Gameplay checks.** Windows F9 walks through the new links
from Lux to Abyssal Shrine and from Ur to the world map, returning both
times. Slatewatch opened the new equipment shop and collected 555 gil
and Kiln Rose. Redleaf Wrap restored 5 MP and consumed one item. Mend
Thread restored 3 HP and 3 MP, spending 4 MP. The healer refilled the
party. The optional remedy help update was verified in both menus.
The [mGBA check](docs/ffkeymaker.md#check-a-cartridge-in-mgba) verified
the edited III Pixel cartridge's start, stats, menu, bag and movement.
A second start beside a chest verified one-time collection.
Windows passed 787 regression tests with two retail classes skipped
because their extract paths were unset. The proof report found zero problems.

**Unreleased · Remedies and exits.** Database edits a Slatewatch item or
attack's field effect and amount together. The Windows editor test covered
undo, redo and assigning a shop to an existing person. Saved and reopened
projects passed the Slate player's `--check-module` with revised remedies
in Slatewatch and new two-way exits in Dimensions and III Pixel. The
FFSentinel ways reader resolved both directions for each new link. These
checks cover the records and destinations. See the gameplay checks above.
The Windows regression run passed 786 tests with both retail classes skipped
because their extract paths were unset. The proof report found zero problems.

**Unreleased · [FFKeymaker GBA form 8](docs/ffkeymaker.md).** The Module
menu has a separate cartridge copy editor and selected-map compatibility
check. Six synthetic tests passed on Windows. The real III Pixel cartridge
opened alongside Slatewatch and the GUI saved an edited copy without
changing the project. FFKeymaker's reader separately confirmed the edits.
The map scan covers 21 local modules. See the mGBA observations above.

**Unreleased · Field services and treasure.** The module Person and Chest
tools support the new FFSeraph shop and healing choices, gil, Materia and
opened pictures. Tested with FFOracle `191cee2`, FFSentinel `dca6a7d` and
FFSeraph modules `929bea00`. On Windows 45 module tests passed. Temporary
projects for Slatewatch, III Pixel, IX and Dimensions were saved, reopened,
built with healers and treasure and accepted by the Slate player's
`--check-module`. Slatewatch also included a new Materia chest and both
Slatewatch and IX included shopkeepers. These were structural checks only.

**Unreleased · [Slatewatch](docs/seraph-modules.md#compare-the-prism-halls).**
The third local module uses its own player, saves and original inventory.
FFSentinel `dca6a7d` and FFSeraph modules `929bea00` support field remedies
and shopkeepers. On Windows, F9 reached the first victory and rematch.
The native test covered the six trials, shops, spell, gear learning,
levelled stones, side rooms and save round trip. All three local presets,
a guest build with full import slots, a stripped build and an earlier
mixed build passed player checks. The regression run covered 774 tests
with three skips. Additional synthetic tests cover player selection and
guest item boundaries. No new Android verification.

**Unreleased · [Sunstone Court](docs/seraph-modules.md#compare-the-prism-halls).**
The module editor and standalone launcher share a local Prism Hall setup
window. The optional sibling game, original artwork, player and examples
stay outside Git. Tested on Windows with FFSeraph modules `22a7bd09`
and FFSentinel `1e4b6ea`. F9 opened the new field and menu, won the
first battle, started the rematch and returned without source changes.
The standalone setup launched the mixed Visitors preset. The native
preset test visited both side rooms and all three imported maps. All
18 local edition choices passed module and player startup checks. Only
VII, IX and mixed training have working battles. No claim of full
gameplay coverage for those editions or compatibility with Android.

The Windows regression run covered 769 tests with three skips. The local
FFSeraph source scan passed separately. Retail extracts were not configured.
Run `tools/run_ci_tests.py --pattern test_courtyard.py` for the additional
synthetic preset and map tests.

**Unreleased · Rematches and [Prism Hall](docs/seraph-modules.md#play-and-edit-prism-hall).**
FFSentinel `1e4b6ea` and the FFSeraph modules branch `2958cd9` support
interaction-only rematches. The Battle tool writes the optional flag on a
staged copy. Existing projects default to one victory. The local training
game and its art remain outside Git.

On Windows, F9 opened the training hall, the chest, all four development
menus and a warm-up battle. A second interaction after victory started
the rematch dialogue. Closing the player returned to the editor and
removed the temporary build. A separate project round trip changed all
four tables and added a gated rematch. The original game stayed unchanged.
The new player accepted the 18 existing modules and Prism Hall in file checks.
The rematch checkbox passed a Windows create, undo and redo test. The Python
3.12 suite ran 769 tests with zero failures and three skips after raising the
three-minute timeout. The optional FFSeraph source scan passed separately.
The two Android retail classes were outside this module-only change.

**Unreleased · Battles and walking levels (2026-12-30)**. See [field tools](docs/seraph-modules.md#connect-maps-and-add-interactions).
Windows modules player `5a44fe0`, SHA-256
`ea8cdd24dee5bda9e238d91c265f87893c497958e17ae33c4daa847fdf186d16`.
FFOracle moved from `154958a` to `191cee2` and FFSentinel from
`39ff24e` to `0e6717a` during development. The editor uses the newer
standalone checker when the bundled copy predates vehicles.

- New battle markers use existing encounters. Enter interactions can have a
  visible opponent. Step triggers, dialogue and an optional existing victory
  requirement are stored in the project's `objects` edits. New speakers can
  walk about a bounded area. A zero radius keeps the earlier behavior.
- F9 on saved, reopened VII and IX arenas reached battles 300 and 6
  respectively, displayed dialogue and returned to the field after victory.
  Enter did not trigger a second battle. The IX arena used map row 13 after
  the existing 13 rows, of which 11 had drawable maps. A separate starter
  test tracked a wandering speaker and a stationary one in the same courtyard.
- The new Dimensions export has 1,655 maps, 137 with a second walking
  level. F9 walked out of Lux and returned to the starting view. A new
  module combined a Castle Avalon map and figure. A wall at (11, 10)
  on level 1 changed the result of holding Right from (9, 10) in F9.
  FFSentinel's reference reader stopped at (10, 10) with the wall and
  (12, 10) without it. The editor preserves the level transitions.
- Earlier Pixel Remaster layers, Famicom II and III script tables and V
  Android whole-file music ranges have compatibility handling on a copy.
  All 18 installed modules passed FFArchitect builds and the Windows player's
  file check across the test runs. All 18 also opened in the Windows editor,
  including the 256 × 256 Famicom III world preview. The gameplay runs
  covered the cases above. The 43 focused tests passed with both sets of
  tools. FFSentinel's checker self-test passed. The full Python 3.12 and
  Tk 8.6 suite ran 769 tests with zero failures and two retail classes
  skipped in that run.
- Both Android retail groups passed separately across several runs, 28 tests
  per release. The first 1.1.9 folder lacked `system_message.msd`. The three
  affected tests passed with the complete extract. Both original OBBs
  rebuilt byte for byte. The combined run reached its 900-second limit on
  the 1.2.0 tile marks test. That test passed separately in 402 seconds,
  and the remaining tests passed in separate runs.
- New field markers use level 0. Additional levels support wall editing.
  The editor still needs tools for creating level transitions, vehicle routes,
  scripted scenes and new formations. Importing systems across game scales
  still depends on compatible providers and the required tables.

**Unreleased · Field authoring (2026-12-30)**. See [the courtyard route](docs/seraph-modules.md#try-the-courtyard-route).
FFOracle `154958a`, FFSentinel `39ff24e`, Windows modules player `2da21e6`.

- **Add blank map** reuses the selected map's sheets. **Exit**, **Person**
  and **Chest** add connections, stationary speakers and item chests. New
  markers are editable or removable. Existing markers open their Database rows.
  Version 1 projects can now carry optional `rooms`, `routes` and `objects`
  edits. Existing sparse projects still load. The staged build resolves map
  names to row numbers, appends compatible rows and reserves unused chest marks.
  Extra game-specific columns require the edition's own authoring support.
- Windows F9 on a saved, reopened starter project took the player from
  `court` (8, 6) to `garden` (8, 6) and back to `court` (7, 6).
  FFOracle's `module_ways` produced the same route. A speaker answered and a
  chest opened once. The Items view matched a separate control starting with
  three beads after collecting two from a starting count of one. Return to the
  editor and temporary cleanup passed. The two-way exit was also undone and redone.
- A VII copy gained one map, two exits, one person, one line of dialogue and
  one chest. All original table rows matched. The player accepted the build.
  Clicking two people, a chest and an exit on the original module selected
  their respective records in the editor. All 40 focused module tests passed.
  Scripted scenes, moving people, conditional exits and new battle authoring
  remain open.
- All 18 installed modules opened in the Windows editor with field markers.
  The 256 × 256 Famicom III world map also rendered. The clean full run
  on Python 3.12 and Tk 8.6 ran 766 tests with zero failures and two retail
  classes skipped. A prior run had loaded the old exit reader before the
  marker update. The fresh process used the final code throughout.

**Unreleased · New modules and mixing (2026-12-30)**. See [the module guide](docs/seraph-modules.md#make-a-module).
FFArchitect uses FFOracle's tool loader for the checker and its sibling readers.
The installed Windows modules player was `2da21e6`, SHA-256
`cf349e3b4d6bf2aebf19d53a1badd3de9b2171eda97b2cd9110a98dd8a497a83`.
FFOracle moved from `d7d0984` to `154958a` during these checks.

- **New module** creates a courtyard with an original lantern or six empty
  table definitions. Own PNGs can supply the tileset and figure. **Create from
  current module** stages the current edits under a new ID, optionally importing
  a map, first character's figure and menu style with its sounds. Donor copies
  are local. Names are assigned in the new folder. FFOracle checks the result
  before publication. Rules can be changed within the provider, table and scale
  constraints. Cross-scale combat still requires FFSentinel's M10.
- **Open from modules folder** lists titles from the selected collection. The
  editor opened all 18 installed modules, checked their initial maps and staged
  temporary copies accepted by the player. The Famicom III world sheet has a
  clipped tile 128. The editor preserves the word and refuses to paint it.
  Additive light layers use the player's RGB addition rule.
- **F9** stages the executable, fonts and DLLs beside the test copy so SDL's
  executable-relative library stays temporary. The Windows test opened VII
  through the folder picker, created an empty module, rejected mixed scales and
  walked the starter. A saved and reopened wall at (4, 6) changed the stopping
  point from (1, 6) to (5, 6). A new copy retained that edit, used VII's
  `md1stin`, first figure and menu look with its sound files, and kept the
  starter's turn rules. Menu, Items, return to the field and cleanup passed.
  Original module and player fingerprints matched. Sound output and saving
  inside the player were not exercised.
- Fresh preparation and player checks passed for Famicom I, II with Dawn of
  Souls, III, IV PSP with Advance and I Pixel Remaster. The PR writer used
  zero placeholders for optional columns. The private copy omits them only
  when the specific checker error occurs and every value is a scalar zero.
  The partial IX archive lacked a figure. Its installed module passed.
  Other new preparation routes need their own source checks.
- Windows Python 3.12 and Tk 8.6 ran 759 tests with two retail classes skipped
  and zero failures. After the last additions all 37 module tests passed.
  The current editor follows FFOracle's bundled checker. FFSentinel's newer
  scenes, wrapping, levels and moving tiles need the updated reader and player.
  Donor maps bring geometry and graphics. Field authoring is covered above.

**Earlier work · FFSeraph modules (2026-12-29)**. The [module guide](docs/seraph-modules.md)
covers preparation, editing and [the Windows checks](docs/seraph-modules.md#what-was-checked).
FFSentinel’s M8 is in progress. Windows F9 tests covered the example room, the
[Dimensions module in Lux](docs/seraph-modules.md#walk-the-dimensions-module)
and the VII Items page. The M6 battle and menu room remains unavailable.
No version bump, device deployment or changes to the other repositories.

**Dimensions module player check (2026-12-29)**. The installed Windows test
player was already at `53c0a04` according to its README. Its SHA-256 was
`f23ed86e6eb7a690990f545827e9bcebc16f899e8581aa93b59a226e8817e639`.
The original FFSeraph player and its settings are separate.

- For modules requesting `ffd-atb`, **Check with FFSeraph** and **F9** query
  `--list-providers` first. The archived `e582e50` produced a prompt to choose
  a newer player in under a second, before any map build. An inconclusive list
  falls through to the regular build and `--check-module` gate. The file picker
  suggests the sibling Windows test build and still requires selection.
- In the same session, choosing `53c0a04` let F9 launch two temporary copies of
  the 1,192-map, 17-table module. The hidden desktop test compared rendered pixels.
  From (6, 10) on `lux-501` the saved and reopened right-edge edit at (4, 10)
  stopped movement at (5, 10). The untouched source allowed movement to (1, 10).
  Both runs opened Items and resumed at the same position. A third F9 run on the
  narrower, centred `lux-506` moved from (4, 10) to (1, 10) while the project
  retained `lux-501` as its first map. All three exited cleanly and removed their
  temporary folders. Source and player fingerprints were unchanged.
  The player lists 20 planned rules including `ffd-atb`. This checks walking
  and menu navigation only. Battles, progression, doors and saves remain open.
- The same player passed a VII Items check with the 21-table module (3 → 55 → 3)
  and file checks on staged IV, V and VI Advance modules. An extra III Famicom
  check exposed a separate gap. This player reads it directly, but FFOracle
  `9a2c439` rejects `ff3-rounds` during import. Its checks remain in force.

**Editor implementation and earlier checks**

- `games/seraph/` registers `game="seraph"`, project version 1. Builds replay
  sparse edits against the fingerprinted source and publish a new folder only after
  FFOracle reads back the maps and tables. Layout imports retain references to the
  exported JSON and sheets. Only a unique visual and structural match supplies
  original walls and start. Otherwise check the suggested walls by hand.
- The reader and builders come from FFOracle. The older Dimensions pin lacks them.
  Windows checks covered `75838db`, `0262efb` and `9a2c439`. On the middle revision
  the checker required tables its own builders omitted. For VII the supplementary
  reader from FFSentinel `b8042e6` agreed on all shared disc tables. For IV, V and VI
  FFArchitect added two explicitly empty inventory tables to temporary builds.
  Newer builders include inventory tables. The VII disc import passed with the
  newer builder too. The installed 14-table IV and V Advance folders, 20-table
  VII and 17-table Dimensions all opened with their fingerprints unchanged.
- FFSeraph `modules` at `522e45c` ran the wall test and `e582e50` ran the menu test.
  The separate D1 module (FFOracle `9a2c439`, FFSentinel `ea337f8`) has id `ffd`,
  ruleset `dimensions` and project key `seraph`. Both raw Android versions produced
  1,192 maps and 17 tables. Directional edits round-tripped. The converted 1.1.9
  folder worked for the starting room, but its `mc60_0` failed the all-map export.
  FFSeraph main at `f2a561f` remains the native project workflow’s reconstructed runtime.
- `core/map_view.py` shares the canvas, grid and tile composition. The Dimensions
  editor retains its original brushes, animations, overlays, project formats and
  release gates. Android checks filter by filename before requesting file metadata
  and continue hashing the selected assets on each write check.

**Dimensions compatibility checks** on Windows, Python 3.12.0 and Tk 8.6.

- Baseline `e4920ba` ran 726 tests with three skips. After the Dimensions player
  check, `tools/run_ci_tests.py` ran 756 tests in 291 seconds with two skips and no
  failures. The 30 new tests cover validation, GUI history, inventory, directional
  walls, background jobs, settings isolation and player compatibility. The FFSeraph
  checkout scan was enabled. The two skipped retail classes were run separately
  before the player check was added.
- Six existing Hollowmere files across versions 17 to 19 produced identical
  re-saved project bytes, change lists and all 130 rebuilt data files per project
  on the baseline and updated code. Five used their stored paths. One duplicate
  differed only by a missing Linux source path. Only its temporary copy was
  pointed to the matching Windows source.
- Unedited asset builds and OBB rebuilds for Android 1.1.9 and 1.2.0 matched the
  originals byte for byte. All five ARM oracle checks passed on each library.
  The raw 1.1.9 extract with `.dat` messages gave the same three errors and one
  skip on both revisions for names, game files, new games and ready-made events.
  All four passed with the `.msd` extraction. Both all-map mark tests passed
  (1,655 maps per version). The other 54 checks passed together on matching
  extracts and OBBs. No retail device, FFDeus replay or Linux run was performed.

FFOracle moved (2026-12-22): new repository `sourmelee/FFOracle` with the same commit ids, local folder `FFOracle`
(`oracle_checkout.py` still accepts `Python`). Repository images show only the editor's own interface (owner rule).

**What monsters do in battle (2026-12-25)**, piece 1 of the order in `docs/milestone-plan.md`, in 0.8.0. `games/ffd/behaviour.py`: a script as blocks (`Step`, `When`, `Repeat`, `Again`), read from code with jumps and written back;
every step keeps its instruction's bytes. `_Reader.meeting` chooses where two ways go on together so that the least is shown twice.
`behaviour_edits.py` (mixin; `Project.behaviour_edits`, format 20, operation `battle_behaviours`; the file is written from the stored blocks,
so an own behaviour stays as its author left it), `behaviour_words.py` (`Kind`s: words and forms, also for a few instructions together),
`behaviour_ready.py`, `behaviour_forms.py`, `behaviour_window.py` (`app.open_behaviours(monster)`; no drafts, each change is `author("behaviour")`).
Battle texts are the table `battle_messages` (section 4 of `system_message.msd`); unused new ones at its end go by themselves.
`record_files.with_scripts` puts scripts of any length into bank 0. `script_uses` feeds Find usages, `record_users` and the free places:
eight nameless spells that battle scripts use had counted as free. Not done: scripts of spells (bank 1) and of whole battles (1000 and up),
flag bank 0, which FFSeraph does not have; own numbers are actor variables 0 to 15. Tried in FFSeraph on Linux
([what was checked](docs/battle-behaviours.md#what-was-checked)). A picture of FFSeraph's window on a virtual screen without a window
manager hides its top line, where battle texts are: press F11 first.

**Own pictures and sounds (2026-12-25, owner request)**, in 0.7.0. `games/ffd/own_assets.py` (`OwnAssets` in `Project`: the
pack folder, `own_files`, `check_own_file`, `write_own_files`, templates), `own_assets_window.py`; `tilesets.py`
(`TilesetEdits`: `capk.dat`, new tilesets from 80 on), `tileset_window.py`; `game_file.own_entries` (whole files, or pieces of
the original's pixels). `Project.build_data` writes the data files only, `build_for_test` the own files too. Test play from a save
adds the chunk `GAME` and the card (`test_play.name_the_game`), with a way back for FFSeraph up to 0.3.7. FFOracle reads
`.ffgame` files and such saves since 2026-12-25. Files in the pack
are no undo steps; `asset_pack` and `tileset_edits` are. 697 tests on Linux (Tk 8.6) and under Wine; played through the whole
chain on Linux ([what was checked](docs/pictures-and-sounds.md#what-was-checked)). Open: effects of one's own have
not been seen in the game; a game that needs no Final Fantasy Dimensions files at all is not possible, because
the rules tables are the original's.
FFSeraph's tag `v0.3.8` (made by the owner at 13:52) stands on `11c86fb`, one commit before own pictures: its launcher adds a game
file with `own` / `pictures` and leaves these files out without a word (tried 2026-12-25). Since 0.7.1 such a file has
`needs: ["own pictures and sounds"]`, which that launcher refuses with a sentence (tried too); FFSeraph's later launcher and FFOracle
know the word. No release came out of the tag: the source there still says 0.3.7, and the release workflow stops at that check. The
next release is FFSeraph 0.3.9 (owner, 2026-12-25), so all texts here name 0.3.9 as the version that game files need.

Unreleased (2026-12-10): monster listings name the AI's action choices (FFOracle 0.43.20); the formation browser shows FFSeraph 0.1.315's formation-sweep verdict (U13).

M2 first slice (2026-12-11): selected-map preview passes the last pointed
tile to FFSeraph. The formation browser runs one ID in its selected Android
bank through the headless sweep. Both stream diagnostics and can be stopped.
Four argument/result tests and five formation browser tests passed on
Windows. A smoke run rendered map 0:0:1 at (65,81) and formation 0/1
left battle at frame 1683 using the pinned Android extract. Interactive
formation rendering and editor/headless snapshot comparison remain open.

Session of 2026-12-24 (owner decisions in `docs/milestone-plan.md`, "Owner decisions of
2026-12-24": modular split first; all four menu changes; FFOracle's words; all named
database fields editable; Advanced switch; four tools and four larger features wanted;
0.4.0 approved once the split and the menus pass the tests).

Done and pushed, in order:
1. **Modular split, step 1** (`docs/modular-split.md`, FFSentinel roadmap A1): `ffarchitect/core/`
   (11 modules, no game or FFOracle import), `ffarchitect/games/ffd/` (56 modules),
   `ffarchitect/games` registry (`GameModule`, `module_for`), `core.paths.checkout_root()`,
   old import paths kept by `ffarchitect/_legacy.py`. Steps 2 and 3 are item 7.
2. **FFOracle knowledge**: `games/ffd/knowledge.py` (chapter titles, sound labels, system
   texts; cheap, lazy, degrades on old FFOracle), `games/ffd/schema_fields.py` (FFSentinel
   schema carried by FFOracle 0.49+), `games/ffd/wording.py` (start conditions in
   FFOracle's words). FFArchitect needs FFOracle 0.49+ for the schema; it works without.
3. **Map tree by chapter**, "Map N" for unnamed maps (96 of 1,679 have no name in the game
   data; the other 1,583 were already named), start-condition wording with help lines.
4. **Database forms** (`games/ffd/database_forms.py`): every body byte of the six
   `boot_data.dat` tables is a named, editable field appended after the hand-written ones
   (indexes and saved edit addresses unchanged). Characters keep their 12 fields.
5. **Menus by task**, brush and structure management in Tools, Research menu and raw
   event listing behind **View → Advanced** (`Workspace.advanced`).

6. **Event window editing** (the fourth menu change): the selected command is edited under the
   list (`command_form.CommandForm`, shared behaviour `CommandFields` with the command tools
   window), conditions and initial movement are forms in the window (`event_forms.py`).
   **Replace command...** (`command_picker.py`) puts another command of exactly the same size in
   a block. `command_palette.ENTRIES` is the list of allowed forms; `Project.set_commands`
   takes a replacement only with `replace=True` or when the block already holds one, and the
   stored hex is checked again on load, inspection and build (`validate_stored`). No project
   format change; older versions refuse such a project.
7. **Modular split, steps 2 and 3**: `ffarchitect/shell.py` (`Shell`) is the shared window and
   names no game; FFD's window is `games/ffd/window.py` with its panels and dialogs beside it;
   `gui.py` only starts windows. `core/pickers.py` and `core/library_store.py` are shared.
   Project files carry `"game": "ffd"` (absent = FFD), the workspace remembers the last game,
   **File → Choose game...** appears with a second module. `tests/test_shell.py` drives the
   shell with a stub game. In tests, patch where the code lives now (`tkinter.messagebox...`,
   `ffarchitect.core.pickers.choose_label`), not `ffarchitect.gui`.

Findings: (a) FFOracle's direction words (0 = down) were wrong: an ARM check of the
library's step table and walk / face routines on both libraries gives 0 = up, as FFArchitect
labels it. FFOracle is corrected (`b6fc622`, `tools/direction_oracle.py`); upstream finding
U14 is applied. The frequency, opacity and altitude commands were settled the same way on
both libraries and the i-mode jar: FFArchitect's labels are right in all three groups and
FFOracle is corrected (`495097a`, `tools/chara_command_oracle.py`); U15 is applied. 0x45 is "Stand and
wait" in both apps (it is no longer than 0x0b "Pause").
(b) Item 0 holds item type 26; the old limit was 25. (c) The schema names timed-status
bits 14 and 15, which the editor had hidden. (d) The player is event 125, not 0
(`field_constant.dat` byte 0x0b, FFOracle `field_constant.md`; 5,929 retail operands name 125
and no character event has that ID, while 0 is an ordinary ID on 80 maps). The missing-actor
warning had it wrong; actor lists now offer "The player (125)".

Verified 2026-12-24: 457 synthetic tests, CPython 3.12.16, Linux/Xvfb, FFOracle `bf4d0b2` (0.53.0+);
retail 1.2.0 extract: 11 tests pass after the split, among them the byte-identical no-op build and
all 1,993 database records re-encoding from their fields (the OBB rebuild test was skipped: no OBB
path set); one build with two replaced commands changed only their bytes. Both layouts eyeballed on
the 1.2.0 extract. **Not run:** CPython 3.11, Windows (the owner runs
`tools\run_windows_tests.bat`), the 1.1.9 extract, ARM oracle checks, any FFSeraph launch, and no
changed database value or replaced command was tried in the game.

8. **Four tools** (unreleased, `docs/finding-things.md`): find usages (`usages.py`,
   `usage_window.py`), names (`naming.Namer`, `command_words.py`), sound test (`sound_test.py`,
   `core/sound_player.py`), search everything (`search_all.py`). `usages.packet_targets` was
   compared command by command with the links of FFOracle's Script Tools on all 166,863 retail
   1.2.0 commands: equal, except 19 "song 0" (stop) commands that only FFArchitect lists.
   `test_retail.py::test_find_usages_reads_every_map` pins the counts. Checked on Linux/Xvfb,
   CPython 3.12.16, FFOracle `bf4d0b2`: 474 synthetic tests; ffplay started and stopped a retail
   song with a dummy audio device (nobody listened); mpv, VLC and Windows playback not run.

9. **Test play from a save** (unreleased; `docs/projects-and-builds.md`, "Test play"): `test_play.py`,
   `test_play_window.py`, `PlaytestPanel.test_assets`, `Project.build_for_test`. The game itself
   computes the identity of the tested folder (`--check-native-save-data`), which the copy of the
   save gets. Checked with FFSeraph 0.3.5 (`25d7af5`) built on Linux and the 1.2.0 extract: 23
   archived player saves (0.1.208 to 0.1.284) and five with stored actors load and run at their own
   place and at map 0:0:503, four more places from one save; an edited sprite and position show in
   the game and an undone move is gone in the next test. One archived file is a session and is
   refused. "Runs" means alive after 6 s without an error, not a play-through. 486 synthetic tests.
   **Not run:** the Windows build, saves made by a 0.3 Windows player, sound, 1.1.9.

10. **Shops, random encounters, battles** (`docs/shops-encounters-battles.md`): models `shops.py`, `encounters.py`,
   `formations.py` (mixins of `Project`), windows `shop_editor.py`, `encounter_editor.py`, `battle_editor.py` on the
   shared `authoring.py`, applied through `App.author` (`authoring_panel.py`). `form.bin` has a 17th header word, the
   file size. `Project.structural_changes()` decides the target; `obb_build` refuses `ffseraph` builds. Map edits have
   the key `encounters`, projects `formation_edits` (format 12). Removed: `formation_browser.py`,
   `formation_draft.py`. The three windows, the shared theme fix (Dark drew light rows behind light
   text) and the old tests are covered by 510 synthetic tests (3 skipped; Linux/Xvfb, CPython 3.12.16, FFOracle
   `3c036eb`). Retail: all checks except the OBB rebuild (not run this time) on 1.2.0, the battle, encounter, shop
   and profile checks on 1.1.9. Checked in FFSeraph 0.3.5 on Linux: a new battle in a new area, a changed shop and
   price. **Not run:** Windows, the original game.

11. **Compare** (`docs/comparing.md`): `comparison.py` (two `Project` objects in, `Change` list out, `take_over` with the
   guarded setters, all or none), `comparison_words.py`, `comparison_window.py`. Commands and events are aligned
   (`pairs`), so the view already shows inserted and removed commands for the next feature. Undo entries of kind
   `compared` hold all edit tables. The tests change every byte of synthetic files and expect a difference.
   526 synthetic tests (3 skipped; Linux/Xvfb, CPython 3.12.16); every 1.2.0 map taken apart; 3,333 random changes found,
   put back and taken over, also through a built folder; 1.1.9 against 1.2.0. **Not run:** Windows.

12. **Inserting, deleting and moving commands** (`docs/event-editor.md`): `event_script.py` is the list (`Script`: commands
   and marks; the order of marks at one place decides whether a new command belongs to a branch; a jump to the next
   command stays one), `script_edits.py` the project side (mixin; map edit key `scripts`, format 13; falls back to
   in-place edits when every place and size is as in the source; calls on the map that start inside the event follow),
   `script_editing.py` the window side. `command_list.structure(..., slots=True)` gives the empty rows.
   `command_palette.STRUCTURES` are If and yes / no with their branches. Undo entries of kind `commands` hold the map's
   edits before and after. Compare has a takeable change `commands` for the whole list. Only targets FFSeraph.
   561 synthetic tests (Tk 9.0 and 8.6 on Linux, and a Windows Python 3.11.9 under Wine); the retail check of every command list on 1.1.9 and 1.2.0; the map loading routine of the 1.2.0 library
   on 60 changed maps; If (switch, variable, item), yes / no, messages and a route in FFSeraph 0.3.5 on Linux.
   **Not run:** the original game, the OBB rebuild.

13. **New, copied and deleted events** (after 0.5.0; `docs/event-editor.md`): `event_records.py` (mixin). A map edit's
   `structure` lists the map's events: a number = event of the files, a record `{from, header, commands}` = new event,
   made from an event of the files (only number, position, start, conditions, graphic and movement may differ).
   **`Project.map()` returns the map with that list in place (`MapData.raw`); `MapData.source` are the file's bytes.**
   All other event edits stay keyed by the place in that list, so every event operation works on new events unchanged;
   `delete_event` moves the keyed edits and the event names along. Tile, brush and encounter code identifies a map by
   `digest(m.source)`, event code by `digest(m.raw)`. Builds write the whole event section of such a map
   (`_rewrite_map`). Window: `event_adding.py`; undo kind `events` (the map's edits and event names before and after).
   Compare: kind `events`, takeable within one source folder. Project format 14, operation `event_list`.
   576 synthetic tests (Tk 9.0 and 8.6 on Linux, a Windows Python 3.11.9 under Wine); nine retail checks on the 1.2.0 files, the new one on every map;
   the 1.2.0 library's map loader on 37 changed maps; a new character, a new place, a copied and a deleted event in
   FFSeraph 0.3.5 on Linux. **Not run:** real Windows, the original game, 1.1.9, saves made on a map before a deletion.
14. **New messages** (`docs/database-and-dialogue.md`): `messages.py` (`add_message`, `remove_message`, only the last unused one; `new` in a
   bank's edit; the text goes into all six languages), `message_dialog.py` (`NewMessageDialog`), `App.add_message` /
   `change_messages` in `tools_panel.py`, undo kind `messages`, `CommandForm.new_message`. Compare kind `message` is takeable.
   Project format 15, operation `new_messages`. FFSeraph needed no change: it takes the count from the file. 586 synthetic
   tests (Tk 9.0 and 8.6 on Linux, a Windows Python under Wine); the retail check on 1.1.9 and 1.2.0; new lines, a new question and both answers in
   FFSeraph 0.3.5 on Linux. **Not run:** real Windows, the original game, other languages.
15. **New maps, sizes, map properties, doors** (`docs/map-editor.md`): `map_records.py` (mixin; the parts `like`, `size`, `properties`
   of a map's edit). `Project.source_maps` are the maps of the files; `Project.maps` adds the edits with `like` (a new
   map, `MapRef.like`), so undoing an edit also takes the map away. **`MapData.source` of a new map are the bytes of the map it
   was made from**; `base_chunk` puts size and properties on them, then comes the list of events. Command and event
   origins of a new map name that map of the files (`Project.file_map`). A map grows at the right and bottom; the
   fill is one tile word, and what differs after a second size becomes painted cells. `Project.effective_chunk` is
   the whole map as built; `map_pack_writer.insert_chunk` adds a map to pack and index. `doors.py` (`add_door`, `way_back`,
   `ways_to`): Set variables 2:0 to 2:8 and Call common event 260, `event_commands.is_travel`. Window:
   `map_editing.py`, `map_dialogs.py`; undo kind `maps` = states of every map of the step. Compare kinds `map` and `settings`.
   Project format 16; operations `new_maps`, `map_size` (FFSeraph) and `map_properties` (in place, original game too).
   An empty event list (`structure: []`) is a value, not "unchanged": test with `is not None`. 611 synthetic tests (Tk 9.0 and
   8.6 on Linux, a Windows Python 3.11.9 under Wine); all retail checks on 1.2.0, the two new ones on 1.1.9 too; the 1.2.0
   library's map loader on a build of 1,709 maps, 30 of them new; new map, copy, size and doors both ways in FFSeraph 0.3.5
   on Linux; random editing with undo, redo, saving and opening.
   **FFSeraph needed no change.** **Not run:** real Windows, the original game.
16. **Names, descriptions, new records** (`docs/database-and-dialogue.md`, "Names and new records"): `record_files.py` (bytes of
   `boot_data.dat`, `system_message.msd`, `bsc.dat`), `records.py` (mixin: `record_text`, `set_record_text`, `add_record`, `delete_record`,
   `add_map_name`, `record_users`). `Project.name_edits` = `{"source_hash", "values": {"items:16": [name, description]}}`. New **items and
   spells** take places without a name in any language (`free_records`), because both engines stop at 640 and 512; new **monsters
   and abilities** are `new` in the edit of `boot_data.dat` (numbers of the records they copy). **`Project.database_base` = the file with
   the new records, before changed values**; every value function reads that. A monster runs the battle script of its own
   number, and an empty slot runs the next one, so new monsters get a copy (`with_monster_scripts`; `_write_edits` makes these files
   before it writes the database). Window: `record_editing.py` (`ProjectAssets` puts new names and records into what
   FFOracle's readers see; `records_changed` refreshes), undo kind `records`. Compare kinds `new records`, `name`, `description`.
   Project format 17; operations `record_texts`, `new_records`, both for FFSeraph. 625 synthetic tests (Tk 9.0 and 8.6
   on Linux, a Windows Python 3.11.9 under Wine); all retail checks on 1.2.0; the 1.2.0 library's monster loader on 705 monsters
   (new check `monster-table`); new item, spell, monster, ability and map name in FFSeraph 0.3.5 on Linux; random editing
   with undo, redo, saving and opening.
   **FFSeraph needed no change.** **Not run:** real Windows, the original game, a cast of the new spell, the effect of the new ability.
   Jobs, battle commands and characters cannot be added (by number in program and saves).
17. **The tiny original game** (owner decision; local only, not in Git): state and what was checked in
   `docs/milestone-plan.md`, M5. It needed four small things here, all in this version: the tile around the map
   (`map_records.HEADER["around"]`), new characters that block the way and turn to the party (`event_records.FORMS`),
   the answer chosen at first (0x3b), and nothing for pictures: a complete asset folder with FFOracle's approved Mobile
   conversions (same file names) opens like any other. Useful for the next game: New Game starts scenario 0 at map
   0:0:0, event 1, so an own start replaces that script; a scene of its own on arrival is an event that starts by
   itself with a switch as its condition; switch 0:10 stops the automatic fade-in. Findings for FFSeraph: U18 (applied), U19 (gone since 0.3.6).
   Not possible yet: changing which cells of a map can be walked on apart from the tile (seen, not asked for).

18. **Making a game by hand** (after 0.6.0; `docs/making-a-game.md`, `docs/map-editor.md`): **New Game** (`new_game.py` reads and writes map 0:0:0
   event 1, `new_game_window.py`), **ready-made events** (`ready_events.py`, forms in `ready_event_window.py`, commands from words in
   `event_writing.py`, free switches in `free_switches.py`), **terrain brush** (`terrain_brush.py`: terrains and edges counted in the
   maps with the same tilesets), **Walking** (`tile_marks.py`: the second attribute plane, project format 18; `mark_advice.py`: marks
   as the game's maps have them). Window side: `game_making.py`, `terrain_panel.py`, `walk_panel.py`.
   As the owner's test, Hollowmere's village was made again only through the window: a script pressed the window's own buttons, forms
   and canvas, not a person with a mouse (81 undo steps; local only). It found and fixed: a brush that ate walls beside a road, an inn
   whose guest stayed in bed for good, silence after a boss. **After a battle the map is loaded again and plays the song in variable
   2:5 of the battle call** (common event 261, blocks 57 to 63); `ready_events._song_after` puts the map's current song there.
   Sound was checked by recording FFSeraph (SDL's disk driver) and correlating with the OGG files. 659 synthetic tests (Tk 8.6 on Linux);
   all 26 retail checks on 1.2.0 (1 skipped). **Not run:** Tk 9, real Windows, the original game. Found in FFSeraph: U20 (applied).

19. **Game files** (after 0.6.0; owner decisions 2026-12-25: saves survive updates until the maker raises the save number, shared
   settings, game files can be given to others; format and rules in FFSeraph `docs/GAME_LIBRARY.md`). `game_file.py` writes
   `.ffgame` (pieces copied from the player's files, looked for in the changed file first and then in all `.dat`, `.bin` and `.msd`
   files; new bytes; the file is read back before it is kept), `game_file_window.py` asks for the details, which the project
   keeps as `game_details` (project format 19, with the title picture), `ffseraph_library.py` runs the `add` command of the launcher
   that belongs to the Test play game (`--help` of the game names `--settings-dir` when it is new enough). `game_making.py`
   has the two menu entries. A test from New Game writes the same card beside the test folder; saves with the chunk `GAME` start a
   test without it (`test_play.without_chunk`), because FFOracle's reader refuses the chunk. Checked: `tests/test_game_file.py`, 677 synthetic tests on Linux and with a Windows Python under Wine, the retail checks on 1.2.0; the village through
   the whole chain with FFSeraph's launcher as a script and packaged (Linux). **Not run:** real Windows, macOS.
   Own pictures and sounds came later the same day (top of this page). One file does not serve both editions when
   `system_message.msd` changes; the owner accepts this.

**Windows start failure, fixed 2026-12-24:** since the menus by task, the window did not start with Tk 8.6 (Windows);
   all Linux runs had used Tk 9.0. See `docs/verification.md`, "Windows": run the suite with Tk 8.6 as well.
   Confirmed the same day: the owner's Windows 11 run of `d17d53d` passed 561 tests on Python 3.11.9 and 3.12.0. This
   covers items 1 to 12 with made-up files; F9 and the sound test on Windows are still untried.

**0.7.0** (2026-12-25, approved by the owner) holds items 18 and 19 and own pictures, sounds and tilesets; 0.7.1 the `needs` entry.
**0.8.0** (2026-12-25, approved by the owner) holds what monsters do in battle and the places of new spells.
Next by owner decision of the same day: `docs/milestone-plan.md`, "Owner decisions after 0.7.0".

**0.6.0** (2026-12-25, approved by the owner) holds items 13 to 17. Next by owner decision of the same day: `docs/milestone-plan.md`,
"Owner decisions after 0.6.0".

**0.5.0** (2026-12-24) holds items 8 to 12 and the Windows fix. The owner's feature list of 2026-12-24 is done; next
by owner decision is creation for FFSeraph builds (new events first; `docs/milestone-plan.md`). A second game module (split step 4) waits for the owner.

Environment notes for agents: the device shell needs delete permission before git can
update the mounted checkout (a refused pull leaves `.git/index.lock` and half the files;
see this session's repair: remove the lock, remove only the new untracked paths, pull
again). Work in a clone under `/tmp`, fast-forward the mount, push from a cloud clone
through a bundle. `/sessions` on the VM is full; keep caches in `/tmp`.

M3a event window (2026-12-15; owner decisions: event window first, native
rebuild for M5 creation, test-from-here may write a modified save copy, commits
pushed). `ffarchitect/command_list.py` builds a display-only ◆ listing: If/Else/End
and yes/no nesting from verified branch semantics, FFOracle condition text, other
branches as jumps with label rows; every packet once and in order on all 18,833
retail events (1.2.0: 13,219/13,656 Ifs and 285/414 yes/no nest; retail test).
`ffarchitect/event_window.py`: one event window (list or map double-click, or
**Edit event...**) with conditions in words, graphic, trigger, movement,
placement and a collapsible coloured command tree; message rows quote story text;
commands open the existing editor at the block. No new writes. Verified: 398
synthetic tests on CPython 3.12.16 (Linux, Xvfb); retail 1.2.0 listing test.
Not run: 3.11, Windows. Next in M3a: embed the condition/movement forms, names
for switches and variables, find usages; then the real test play (M2).
See `docs/assessment-2026-12-15.md`.

## Remote development checkpoint

Event coverage (2026-12-08, owner request "bring event coverage to 100%"):
steps A–G of `docs/milestone-plan.md` (W1, "Event coverage to 100%") are done.
All 166,863 retail event packets of 1.1.9 and 1.2.0 match an FFOracle
byte-exact layout (FFOracle 0.43.14, `ffd/events/layouts.py`); 150,520 (90.2%)
are editable, the other 16,343 have no operand to change. Jump/RandomJump
destinations are editable with validation and a draft preview in the branch
graph. ARM check `tools/oracle_checks.py --check event-layouts`: 98/98 variants
on both libraries. FFSeraph stop markers come from `ffseraph --field-capabilities`
(FFSeraph 1ba793e) or a source scan. With FFSeraph 0.1.309 (`306679a`, owner-approved),
no retail opcode stops FFSeraph: Formation (0x16), the World Map (0xaa), the clear
save (0x55) and the field end (0x54) have owners and `pending_owners` is empty (U11). Linux: 369 tests on 3.11 and 3.12; the Windows run is still pending.
The CI workflow still pins FFOracle 0.43.3 (the session cannot push workflow
files); newer layout features skip there.

M1 status (2026-12-08, end of day): shell features done on main through
`29a6876`: status-bar cell/target fields, F5–F7 and Ctrl+1–3, RPG Maker
layout (default) with docked palette and fixed dock widths, original-icon
toolbar, Output panel, single-instance non-modal tool windows (Messages,
tile properties, reports), welcome panel with logged release detection,
configurable shortcuts (workspace overrides), Windows `<<ThemeChanged>>`
guard. **Windows test gate passed 2026-12-09** (`tools\run_windows_tests.bat` on the
owner's machine): 374 tests OK on 3.11.9 and 3.12.0, no ThemeChanged messages, after
`db0316e` guarded every test root (the first run that day printed it from three GUI
tests per Python). The owner approved the layout the same day and 0.3.0 (M1 closed). Owner note: the
Database tabs need usability polish (carried into M4). Next: M2 (playtest loop).

M1 step 2 (2026-12-08): owner approved the RPG Maker layout from Windows
screenshots; it is now the default (`Workspace.layout`, missing field reads
as rpgmaker). Icon toolbar: `icons.py` (original primitives, whole-number
`ui_scale`), `tooltips.py`, `App.build_icon_toolbar`. Owner preference: they
run Windows tests themselves; do not take control of their computer unless
absolutely necessary.

Windows (2026-12-08, owner's machine via `tools\run_windows_tests.bat`):
324 tests pass on Python 3.11.9 and 3.12.0. Editor screenshots
on Windows match Linux; the Events panel's trigger field overflows the right
dock at 1380 px (M1 dock work). `<<ThemeChanged>>` messages still print.

Released 0.2.0 (P0 closed, owner decision: verify locally; hosted CI not
used; the `v0.2.0` tag exists on the owner's disk but this session cannot
push tags or workflow files). M1 step 1: status-bar fields and F5/F6/F7
layer modes, Ctrl+1–3 zoom (`describe_cell`, `update_target_info`,
`set_layer_mode` in `gui.py`).

P0 batch 6 (2026-12-08): hosted CI diagnosed with `gh`. All runs since #184
fail in 3–4 s with no steps on both OS jobs; the check-run annotation says the
job was not started because recent account payments failed or the spending
limit needs raising (last green run #183, 2026-12-06). Owner action in GitHub
Billing & plans; nothing to fix in the workflow. Windows has not been run
locally (the remote VM is Linux); the CI matrix covers it once billing is
restored.

P0 batch 5 (2026-12-08): integer map zoom and overview. Zoom is 1×/2×/3× of
the native tile (`ChunkedSurface` in `ffarchitect/map_surface.py`: 16 × 16-tile
chunks for the visible area, LRU beyond a 40-megapixel budget; tile animation
uploads into realized chunks only). Measured on the 1.2.0 extract: World of
Dusk (255 × 250) opens in 0.36–0.49 s at 1× and 0.38 s at 3×, peak RSS
99–141 MB. The overview is the game's own minimap (FFOracle `minimap_pixels`,
ARM) or, on maps without minimap classes, a layer-0 passage schematic;
eyeballed on 0:0:2, 11:1:1, 0:0:200 and 0:5:2625. Same day: native-size
scrolling tile palette, `fit_image` brush/structure thumbnails, whole-factor
chip preview, 1× chunked destination picker; no downscaling resize remains
for retail art. Terrain overlay remains one image (unavailable above 16 MP).

P0 batch 4 (2026-12-08): story bank decoded (upstream finding U3). The
`form.bin` bank is variable 5:0, set from the pending scenario 5:3 when a map
loads ("MoveScenario", `FieldClass::LoadData`), so it follows progression,
not the map. `ffarchitect/story_banks.py` lists the 400 constant retail
writes to 5:0/5:3 and gives each map its feasible banks: 929 of 946
constrained maps fit their pack group, 2 a scenario written in the pack, 9
only other banks, 6 no single bank (pack 0:5 mostly); 43 maps have dormant
areas (ratio 0). Shown in the formation References tab and the decode
census; snapshot in `tests/test_retail.py`. Sent upstream with owner approval:
FFOracle `ab77923` (docs), FFSeraph intake `473067c` (FFSeraph already
implements the chain). Remaining P0: integer map zoom with schematic minimap,
Windows/CI.

P0 batch 3 (2026-12-08): `tools/oracle_checks.py map-areas` passes on all
1,679 maps for both libraries (1.1.9 `.so` with 1.1.9 data, 1.2.0 with 1.2.0),
after FFArchitect adopted the engine's signed set ID and inclusive clamped
rectangle; no retail rectangle actually needs the clamp. Long oracle runs:
the remote VM does not keep detached processes, so run `--start/--count`
chunks (≈100 maps per 18 s). New `tools/decode_census.py` and
`tools/coverage_report.py` (matrix in `ffarchitect/coverage.py`, proof checked
by `tests/test_coverage_report.py`); outputs stay in ignored `local/`. Census
1.2.0: 73.7% of packets have a schema, 66 opcode/length variants lack a full
one; database bodies expose magic 16/54, abilities 8/24, commands 5/25, items
33/54, jobs 18/126, monsters 27/64 bytes; `system_message` sections 2, 4, 5,
7, 9, 12, 13 and 14 are open decode leads (details in the milestone plan,
section 3). The coverage report flags two weak Corpus claims to strengthen:
tile painting (no-op build only) and database fields (parse and bounds only).
Synthetic suite: 311 tests, green on 3.11 and 3.12.

P0 batch 2 (2026-12-08): FFOracle 0.43.2 and 0.43.3 applied the approved
upstream findings U1, U2, U4, U5 and U6 (see `docs/upstream-findings.md`); CI
pins `61fa5b2`. OBB builds now use `repack_obb`, so a no-op rebuild of either
release's OBB is byte-identical. `tools/oracle_checks.py load-formation`: native
LoadFormation equals FFArchitect's formation byte model on all 1,887 retail
formations (1.1.9 and 1.2.0 libraries). `tools/battle_sites.py` produced the
FFSeraph intake table (`ffseraph` `6f1b4fd`). Remaining P0: LoadMapInfo oracle
check, decode census and coverage report, per-map story bank decode, integer
map zoom with schematic minimap, Windows/CI verification.

P0 batch 1 of the [milestone plan](docs/milestone-plan.md) (2026-12-08):

- **Start battle decode (W1).** Every retail `0x50` packet is 23 bytes (15
  packets, one per story bank, all identical). `FieldClass::ScriptEncount`
  reads bytes 1..21 only (decompile, HIGH). `tools/oracle_checks.py
  encount-trailing-byte` ran it natively on the 1.1.9 (`4c6dec4c…`) and 1.2.0
  (`d344f67e…`) libraries: 30 cases × 4 trailing-byte variants identical,
  29/30 negative controls sensitive to the flags byte (Oracle evidence).
  Schema accepts 22/23 bytes; indirect operands are editable as work-variable
  indexes; the padding byte is protected.
- **Battle driver.** The retail `0x50` packet sits in one common event per
  bank (map `N:x:10000`, event ID 257, all operands indirect through
  work-bank variables 0..6). Story events write those variables, mostly with
  `0x6b` bulk writes, then CallEvent 257. `ffarchitect/battle_calls.py` runs a
  forward data-flow over each event's local control flow (jumps, ScriptIf,
  choices; unreachable blocks seeded as possible CallEvent entries; other
  calls clobber). Retail 1.1.9 and 1.2.0: 421 driver calls, 374 resolved to
  constant formations (375 story references incl. 18 six-way and 70 five-way
  random picks; 14 sites have some unresolved path). Formation 150 (prologue
  boss) resolves to `0:0:300`; formation 158 to `0:5:2625`, `7:5:1105` and
  `8:3:1140` (story bank 8, Castle Burtgang, where FFSeraph currently stops).
  Most unresolved calls are inside common-event maps (likely the encounter
  driver reading areas at runtime). References tab shows story battles.
- **Bank caveat confirmed.** 114 references name formations absent from the
  map's pack-group bank but present in other banks (packs 14:1, 9:4, 0:5,
  14:2 …). The runtime story bank is not always the pack group. Next W1 task:
  decode which story banks load each map.
- **1.2.0 registered** as `android-1.2.0-core` (see compatibility guide).
- **Retail suite** `tests/test_retail.py` (gated by `FFARCHITECT_RETAIL_119`
  / `_120`; `FFARCHITECT_TEST_TIMEOUT` raises the runner watchdog): all
  checks pass on both releases (results below). All 88 retail opcodes have a
  display name via FFOracle; 46 lack an FFArchitect operand schema.
- Synthetic suite: 303 tests green on CPython 3.11 and 3.12 (Linux, xvfb).

Local baseline restored (2026-12-08, Linux only): working tree at 02d153c
plus this batch, pinned FFOracle ff04415a, Pillow 10.4.0, numpy 2.0.0,
under xvfb. Before fixes: 279 tests, 1 failure: a stale assertion expecting
7 flat Database tabs after grouping into Characters/Equipment/Skills/Battles.
After this batch: **292 tests, 0 failures, 0 skips, 0 Tk callback errors** on
CPython 3.11.15 and 3.12. Windows not run locally; hosted CI still
unverified. A compileall-only job failing with no logs or steps suggests the
job never started (account/billing/Actions setting), not code.

Audit of post-baseline work: the `form.bin` record/table model in
formation_layout.py matches FFOracle's LoadFormation-derived decoder and is
stricter in the right places; Quick Behavior fade directions match the 0x2a
schema; animation playback timers cancel on destroy and project change.
Fixed: tests imported a legacy FFOracle helper
`ffd.android_export.ffsmith_bake._read_msg_bank`. It is replaced with an
independent test reader for the story `.msd` layout (u16BE count; 12 u16BE
length-prefixed NUL-terminated UTF-8 slots). No FFSmith-named import remains.
Note for FFOracle (not edited): `ffd/text/parser.parse_msd` assumes u8
length prefixes and does not read story `.msd` correctly.

Pixel-art presentation is now integer nearest-neighbour only (owner rule).
`fit_image` previously resampled by fractional ratios. It now enlarges by
the largest whole factor and otherwise shows 1× clipped (top-left for
sheets, centre for backgrounds), recording scale/clipping in `info`.
The battle animation preview offers 1–4× only. Not changed, pending an
owner decision: map zoom 8/16 px (½, ¼ decimation), the minimap and brush or
structure thumbnails, which still downscale.

Encounter cross-references (read-only): Formations workspace gains a
References tab. **Scan maps** reads every indexed map's random-encounter
areas (FFOracle LoadMapInfo tail: set ID, rate, rectangle) and effective
`0x50` Start battle operands. It lists direct references for the selected
formation, counts unresolved indirect operands per bank, flags references to
absent formations and collects per-map read failures instead of aborting.
Bank = map pack group, labelled as a candidate. Absence is not proof of
non-use; common event 262's area roll is not simulated. **Open in map editor**
rechecks the reference against current effective data, then opens the
event/command block or outlines the area. Shared `open_map_location` is
also used by diagnostics findings. Window 1000×740; draft controls are
reserved before the expanding notebook so they stay visible.

Final pre-Codex milestone (2026-12-06): Effects workspace now has a shared
native frame axis across channels in the selected layer, a scrollable
bounded overview (64 tracks/4096 keys), linked cross-track key selection,
and a single-channel fallback. Synthetic model/GUI tests added. Test
runner accepts --pattern and --list for local failure isolation. Read
`docs/codex-handoff.md` and updated AGENTS.md first. Last confirmed
baseline 255 tests per platform (47589398690); subsequent commits remain
unverified. Even minimal syntax CI 47643837414 failed with no logs, steps
or artifacts. Restore local baseline before expanding persistent edits.
No native writes, no upstream edits, FFSmith excluded as authority.

Source graphics gallery: enumerate bounded known image families (btlbg,
fldchr including menu suffix, mon, sysimg) in the open extracted source;
deduplicate DAT/PNG stems, preserve numeric identity, decode only requested
thumbnails through the existing paged picker. Backgrounds/Textures entries
under Database/Battles; formation background is a session-only visual
reference, preserving native inspection coordinates, and animation Browse
binds the selected slot explicitly. No inferred encounter associations or
native writes. Added synthetic gallery and formation geometry tests.
Independent Source diagnostics workflow checks syntax without FFOracle
checkout/dependencies and preserves output as an artifact if the runner
executes. Existing CI diagnostic logs remain inaccessible, so the baseline
is still 255 verified tests per platform. Prioritize restoring verified tests
before persistent native edits or further complex rendering.

Battle animation preview refinement: fixed 320×220 viewport centered on
native origin, 0.25–4× zoom with clipping, explicit multi-slot texture
assignment, and source character model/palette resolution for matching
bank-0 own-model records only. Native ABGR per-part tint, supported flips,
no arbitrary rotations; cumulative sprite-region work bounded; unchanged
keys skip recomposition. Bindings cleared on record/bank change. Added
synthetic texture/tint/geometry/character matching and GUI regressions.
No runtime job/status model simulation or general texture binding inference.
CI logs remain unavailable; last confirmed baseline 255. Next: integrate
battle backgrounds and asset galleries, native effect sampling, persistent
formation edits only after verified regressions and retail evidence.

Battle animation preview: validated bounded record bytes feed FFOracle
AnimeData for native loop/key sampling, adjustable preview ticks/s,
scrub/step/play/pause/reset and optional repeat of the finite preview
window. Timer cancels on context change/close. Manual single-sheet
composition remains restricted; not live runtime playback. Effects tab
under Database/Battles opens a bounded EfcRecord inspector: layer track
ordinal determines channel, raw key/value/loop metadata, selectable key
timeline. No rendering, inferred associations or writes. Synthetic tests
added for timing, lifecycle, effect values and navigation. CI diagnostics
still unavailable; last confirmed baseline 255. Next: automatic verified
binding, stable preview origin and integrated panel polish, then native
effect sampling/rendering through FFOracle models.

Database layout: grouped Characters/Equipment/Skills/Battles notebooks;
existing record tabs and cross-record links preserved via select_section.
Standalone formation access now lives under Database/Battles, with contextual
event picker unchanged. Battle animation inspector uses bounded native archive
tables and FFOracle AnmRecord, exposes banks/records/sequences/keys/loops and
parts, and manually previews supported single-sheet compositions. No native
binding inference, playback or writes. Added synthetic model/GUI tests.
CI failure diagnostics remain unavailable; last confirmed baseline 255.
Next: verify grouped navigation and animation tests, then native binding and
preview timing, battle effect workspace, and broader layout cleanup.

Formation patch preview: strict bank/table bounds and all neighboring record
boundaries, maximum eight native members, explicit bank/record aliases;
reject shared targets. Fixed-length in-memory member ID/X/Y patches preserve
flags/counts, padding and unrelated data, with exact source SHA-256 and full
FFOracle catalogue comparison after reparse. GUI Validate reports changed
member/byte counts and record range. Synthetic boundary, alias, stale/forged
draft and GUI tests added; no native output or project build integration.
CI diagnostics remain unavailable; last verified baseline 255 per platform.
Next: restore confirmed CI and validate representative authorized retail
records before native formation edits. Battle animation inspection remains
an independent read-only workstream.

Formation drafts: immutable source-bound member snapshots, signed 16-bit
coordinate and available monster validation, preserved flags/count, fixed-scale
drag preview, numeric editing, local undo/redo and discard confirmation.
Standalone browser only; no native writes, project history or persistent
export. Source hash checked before editing/history. Synthetic form.bin and
GUI tests added. CI failure diagnostics remain unavailable (empty job step
summaries, missing logs and no artifacts); last verified baseline 255.
Next: establish CI recovery and strict formation record boundary/alias model
before enabling source-authorized copied builds.

Formation workspace: read-only sheet thumbnail layout, fitted or fixed
native-coordinate modes (centered inspection origin; 0.25–4×), linked canvas
and member table selection, bounded thumbnail caches, missing asset fallback
and out-of-viewport counts. No inferred battle poses or runtime anchors,
no native writes. Added synthetic model/GUI tests; CI not yet verified.
Previous Quick Behavior CI remains failed with job logs returning
BlobNotFound. Next: isolate CI diagnostics, verify native battle geometry,
then formation member drafts and animation key/record inspection.

Owner clarification: FFSmith is discontinued and will be remade from scratch
in the future. Exclude it from format, runtime and build authority, reference
implementations and dependencies. FFOracle provides native evidence;
FFSeraph is the reconstructed runtime, not an independent retail oracle.
Prioritize graphical database tooling (formation composition, animation and
effect inspection) using these boundaries. Quick Behavior CI remains failed;
GitHub job logs returned BlobNotFound, so the cause is unconfirmed.

Quick behaviors: built-in recipes for opening/closing an actor gate,
revealing a passage with fade, flash/pause and resetting actor offsets.
Instantiate only from compatible existing packets, preserve protected
bytes, bind actor defaults to the first validated direct actor and use
existing parameter/diff review and atomic history. No structural changes.
New behavior model/GUI tests pending CI. Previous parameter CI 47589398690
passed 255 tests per platform. Long-term milestone documented in
`docs/standalone-rpg-roadmap.md`: separate original-game authoring,
structural serialization, isolated FFSeraph playtest, runtime debugger,
custom assets and reproducible packaging. No upstream changes made.

Sequence parameters: `CommandSequence.replacements` accepts temporary
per-step numeric overrides, validates full operand schema and actor context,
and preserves the stored preset. Group substitution affects all occurrences
of a captured actor; both original and replacement IDs must be unique direct
character events on the original map. GUI parameter dialog, reset, review and
cancel, with final context revalidation and existing atomic history. Tests
cover two synthetic actors, invalid overrides and preserved library state.
Previous sequence CI 47587673498 passed 254 tests on both platforms. New
parameter regressions pending CI. Next: reusable behavior presets and
additional evidence-backed command types, then workspace QoL.

Command sequences: separate bounded `command-sequences.json` library,
128 presets/1 MiB/2–32 consecutive existing blocks. Reuse generic and
map-bound actor template validation; no raw packets or structural edits.
GUI save/apply/delete, compatible destination filtering, scrollable operand
changes and diagnostics review. `Project.set_commands` publishes one copied
sparse command dictionary after checking every packet and expected current
value. Atomic history uses source/index fingerprints. No insertion or
parameter substitution. Model/GUI regression tests pending CI. Previous
actor template CI 47587249332 passed 251 tests per platform. Next: editable
sequence parameter review, broader reference presets and workspace QoL.

Actor templates: extend named presets to direct actor speed, visibility,
collision and horizontal/vertical offsets. Require original map key/chunk/
index and a unique character-event ID 1–254 in effective headers; no
reserved endpoints, indirect targets, branches, calls or remapping. Generic
version 1 remains readable; version 2 records actor contexts. Load is draft
only, ordinary Apply semantics unchanged. New model/GUI tests pending CI.
Cross-map structure CI 47586837182 passed 249 tests per platform. Next:
atomic reusable sequences and broader evidence-backed reference presets.

Restricted cross-map structures: compare pinned FFOracle LoadMapInfo evidence
(`ffd/field/map_header.py`, `ffd/maps/android.py`) against raw layer headers,
clear chip/color, slots, far/background, overhead and map flags. Require
original source map/index/chunk identity, matching metadata/atlases, no
attribute/effect planes anywhere, and explicit confirmation for each new
destination activation. Retain original saved identity; stamp is bound to
destination snapshot. No general layer remapping or runtime guarantee.
Added indexed two-map and GUI confirmation/undo tests; CI pending. Next:
context-aware command templates and reusable sequences, with broader
structure compatibility gated on native attribute-plane evidence.

Structure management/exchange: metadata-only rename/move/duplicate,
versioned `.ffstructure` export of one/all entries with no-clobber publication,
strict validated import/merge, identical-entry skipping and conflict rejection.
Original map/index and per-plane metadata authorization unchanged. Existing
persistence CI 47584928222 passed 248 tests on both platforms; new exchange
regressions pending CI. `docs/ecosystem-reuse.md` proposes read-only model
sharing, native identity and evidence contracts for FFOracle/FFSeraph;
no upstream repositories modified. Next: investigate map layer-role evidence
for cross-map structures, then broader context-aware templates and GUI QoL.

Persistent structures: separate `structures.json` schema (128 entries,
2 MiB, 4096 total cells per structure), exact map/chunk/index identity,
per-plane chip and atlas fingerprints, composite thumbnails, locked atomic
storage, GUI save/load/delete. Session capture still works without complete
chip metadata; persistent save requires metadata captured with the brush.
No cross-map mapping, native serialization changes, import/export or
rename/duplicate yet. Multilayer clipboard CI 47584478830 passed 247 tests
per platform. Persistence regressions subsequently passed (248 per platform). Next: structure
management/exchange and broader context-aware templates.

Multilayer clipboard: capture all visible drawable planes by exact native
layer index (4096 total cells), retain original map/index snapshot, require
visible destination planes and exact displayed/fresh atlas identities.
`Project.paint_layers` validates the full sparse batch before publishing;
undo/redo checks source and effective cell values atomically. No native
attribute/effect plane changes, event copying, layer remapping, persistence
or cross-map structure placement. Tests added for atomic rejection and
GUI capture/stamp/undo/redo; latest CI pending. Brush exchange CI
47584067116 passed 244 tests per platform. Next: persistent multilayer
format design and context-aware templates.

Brush exchange: import existing strict library JSON or `.ffbrush`, skip
identical entries, reject conflicting case-insensitive category/name pairs
atomically, confirm before locked stale-checked merge. Export one or all
entries as new `.ffbrush` outside source/checkout using atomic no-clobber
hard-link publication (requires filesystem support). No graphics, paths,
project mutation or compatibility bypass. Model/GUI tests passed on both platforms.
Previous brush gallery CI 47583775623 passed 242 tests per platform.
Next: multilayer brushes and context-aware templates.

Saved brush QoL: compatible displayed-atlas thumbnails (96×96, base frames,
checkerboard empty cells), existing searchable picker gallery, rename/move
category and duplicate operations. Preserve native words and metadata
fingerprints, keep project history unchanged, update active renamed brush
label. Library path checks now also cover the lock sidecar. Activation and
placement still check fresh source graphics. Model/GUI tests passed on both platforms.
Command templates passed 240 tests per platform (CI 47582555327). Next:
brush import/export, context-aware templates and multilayer brush design.

Unreleased command templates: `ffarchitect/command_templates.py` stores
named/categorized numeric operand presets for wait, screen fade, flash and
music fade only. Strict schema, protected-layout fingerprint, local JSON,
128 entries/256 KiB, OS lock and atomic replacement. No raw packets or
project paths, no native writes, no reference remapping or insertion.
GUI save/load/delete is integrated; load is a draft with normal Apply and
undo semantics. Model and GUI tests passed on Windows and Linux. Next:
brush management and explicit context-bound template expansion.

Documentation overhaul: the [README](README.md) is now the entry point;
[docs index](docs/README.md) links to installation, map editor, event editor,
database/dialogue, builds, architecture and roadmap guides. Existing
compatibility and verification evidence is retained. [CONTRIBUTING](CONTRIBUTING.md)
documents test and evidence expectations. The clipboard checkpoint
`3d3087c` passed 236 tests per platform on Windows and Linux (CI 47581044644).
Windows theme warnings remain (five destroyed-application warnings in that
run); no claim of a complete teardown fix. Next: reusable editor-only command
templates, then brush management. Historical notes below describe their own
checkpoints and may not reflect the latest implementation.

Command clipboard follow-up: existing supported commands can copy applied
operands and paste a draft into an identical fixed-layout packet on the same
project/map. Protected bytes, source identity and packet snapshots are checked;
explicit branches/calls stay in the original event. Apply retains existing
warnings, authorization and undo history. No structural changes or ID remapping.
Added model and GUI regression tests; CI 47581044644 passed both platforms. Previous
teardown CI (47580730609) passed 234 tests per platform, though Windows theme
warnings remain. Next: editor-only reusable command templates.

Main follow-up: brush writes now use a persistent OS-locked sidecar across
stale-content validation and atomic replacement. Merge f61f9ad passed all
233 tests on Windows and Linux (CI 47580549703). Editor root destruction
now cancels animation and overlay callbacks and drains idle notifications
before destroying Tk widgets; display probe cleanup and a direct teardown
regression were added. Teardown CI passed both platforms; Windows theme warnings remain. Next: fixed-layout command clipboard and editor-only templates;
retain native source and packet validation. Retail water/candle and gate
visual verification remain pending.

Brush follow-up: bind chip metadata to all used native slots including
zero-only slots, validate fresh atlas reads as well as displayed sheets,
and add an end-to-end GUI save/reload/stamp/undo/delete regression with
external atlas replacement rejection. The first chip fingerprint now
includes the used-slot mapping in addition to the complete capk hash;
brushes saved from the immediately preceding experimental commit must be
recaptured if they fail compatibility. No library migration is attempted.

v0.1.73 adds a local persistent brush library beside workspace preferences.
Saved brushes retain words and exact atlas identities plus whole capk and
field_constant SHA-256 fingerprints captured from disk. Complete chip
records are required, including word zero if present. Saved placement
rechecks compatibility and existing native authorization; no effect-plane
or event copying. Conservative exact metadata matches, no source assets
in library, no native serialization changes. Bounded strict JSON and
atomic replacement with stale-content check. v0.1.72 CI passed all 225
tests on Windows and Linux. Next: command clipboard and library GUI
integration coverage, then templates.

v0.1.72 incrementally refreshes selected-layer overlay cells after pencil
edits, including wrapped cardinal neighbors for passage. Mode, layer,
map and zoom changes or larger batches still rebuild. The idle queue
coalesces edits and validates one current snapshot before processing;
the cache is read-only and separate from map rendering. v0.1.70 CI
passed 221 tests on Windows and Linux. Latest CI and retail performance
remain to be checked. Next: review regression results, then persistent
brush library and command clipboard.

v0.1.71 uploads only affected animated 16×16 tile chunks and uses a
partial Tk photo copy for pencil changes. The editor samples its
approximate native clock at ~30 Hz rather than 10 Hz; no timing
equivalence claim. Dirty chunks recomposite all animated cells within
their bounds, retaining static layer composition. New tests verify
region replacement and small uploads on a larger synthetic image.
Overlay incremental refresh remains next. Retail performance is still
unmeasured.

v0.1.70 addresses the audit's repeated per-cell hashing bottleneck.
TileSnapshot is immutable and operation-local, validates source/edit
provenance once, and freezes sparse tile edits. Bulk read consumers
reuse it; all native mutation/build checks remain unchanged. The
scaling regression counts digest invocations across 65,536 cells
rather than relying on machine-dependent timings. v0.1.69 CI run
47571883839 passed all 218 tests on Windows and Linux.
Next: incremental animation/overlay uploads and large-map interaction
regressions. Local retail performance remains unmeasured.

Overlay follow-up: match FFSeraph's fieldDirectionToward after wrap rather
than using the original input direction. Correct the draw/visibility
flag mask and add a synthetic GUI test for overlay isolation, hidden
layers and mode switching.

v0.1.69 adds selected-layer map-only directional passage, chip battle
background category and effect overlays. The separate canvas image
does not alter tile preview pixels, game data or export. FFSeraph
src/field_walk.cpp fieldTileMap confirms flag_a is the optional first
attribute plane and flag_b the subsequent effect plane; fix v0.1.68's
incorrect first-plane interpretation and test distinct values. Passage
does not simulate actors, motor layer transitions or script state.
v0.1.68 CI passed 214 tests on both platforms. Next: command clipboard,
templates and persistent brush library.

v0.1.68 adds native tile and selected-cell properties through a read-only
inspector. It shares the animation decoder's bounded capk loader, exposes
raw pass bits and flag overrides separately, and does not infer a full
movement verdict or resolve arbitrary out-of-table attribute values. No
capk edits, format changes or authorization changes. v0.1.67 CI passed
211 tests on both Windows and Linux (11.840s and 6.328s). Next: map passage
overlay, command clipboard, templates and brush library.

Animated-preview follow-up: reject degenerate one-frame ping-pong records
and preserve static rendering when metadata reads fail. A synthetic GUI
regression samples a native loop frame and checks that only the Tk photo
changes, leaving the base image, project tile word and history unchanged.

v0.1.67 adds an optional read-only animated chip preview based on pinned
FFOracle chip metadata and frame selection. Map words remain base IDs;
only the canvas photo changes. The editor uses a sampled approximate
clock, not native runtime execution. Missing metadata stays static,
palette animation and custom chip authoring are not supported. The
preview is bounded and off by default. Local water/candle visual
verification remains pending. v0.1.66 passed 208 tests on Windows and
Linux. Next: command clipboard/templates and persistent brushes.

v0.1.66 adds a paginated explicit local branch graph to the command
editor. It preserves packet order, highlights backward/self and invalid
references, and shows unresolved direct/indirect call operands. No
fallthrough edges or runtime call targets are inferred. Graph navigation
uses the existing source/packet checks and draft guard. v0.1.65 passed
205 tests on both Windows and Linux (12.349s and 5.305s). Latest CI and
local visual confirmation pending. Next: fixed-layout command clipboard,
editor-only templates and persistent brush library.

v0.1.65 adds a read-only global English dialogue catalogue with explicit
coverage diagnostics and a current-event command search including decoded
operands, available name labels and raw bytes. Existing editor navigation
and unsaved-draft guards are reused. The search does not include unapplied
form changes or experimental appended messages, and no structural editing
or new runtime claims are introduced. v0.1.64 CI passed 202 tests on both
platforms (6.021s Linux, 15.764s Windows). Next: known-branch control-flow
visualization, command templates and persistent brush library.

v0.1.64 adds a graphical direct-transfer destination picker. Map IDs are
scoped to the candidate source bank and duplicate IDs are excluded because
the packet does not encode pack identity. The bounded static map preview
includes effective tile edits. The picker changes draft map ID and X/Y
only; existing Apply/undo and authorization remain authoritative. No
passability or runtime-bank claim. v0.1.63 CI passed all 199 tests on
Windows and Linux. Next: global dialogue search and command navigation.

v0.1.63 adds a read-only formation browser and candidate-bank Formation ID
picker. Native coordinates are fitted as markers, not live sprite anchors;
monster previews are sheets. The legacy no_escape field denotes initial
auto-battle disable, not escape permission. v0.1.62 CI passed 196 tests on
Windows and Linux (13.847s and 3.544s); latest CI and local visual
confirmation remain pending. Next: global dialogue search and command
navigation. No native format or authorization change.

v0.1.62 builds on the tile clipboard with rectangular palette brushes and a
hover footprint for stamp placement. The palette uses the displayed
16-column tile-ID grid; it does not assert a physical atlas layout.
Bounds and hidden-layer feedback are advisory; the actual stamp retains
the existing full atlas-identity and atomic paint guards. Local visual
testing is pending, as are the hosted regression results for the latest
increments.

v0.1.61 adds single-layer rectangular selection/copy and reusable stamps
(up to 4096 cells), mirroring cell order, optional skip-zero, full-fit
placement and matching used-slot decoded atlas identities. Each stamp uses
the existing atomic batch-paint path and one history action. Cross-map use
within the project requires matching slots; no cross-project, multi-layer,
slot remap or structural changes. Previous v0.1.60 CI run 47562977909 passed
190 tests on both Windows and Linux (12.038s and 5.724s). Local visual/game
verification remains pending. Next: palette-defined multi-tile brushes,
visual formation previews and command navigation improvements.

CI exposed a pre-existing theme widget-type defect when persistent Dark
mode was restored at startup: ttk.Entry inherits the classic Entry class
but rejects classic selection-color options. Restrict classic styling to
non-ttk widgets, bind preview images to their actual Tk owners, and make
the preference regression fail on application-construction errors rather
than skipping them. Recheck hosted CI after this correction.

v0.1.60 adds a paginated thumbnail mode to preview-enabled shared pickers,
initially used for character graphics. The list and gallery share exact
selection identities and the same search. Each page decodes at most eight
thumbnails; runtime graphic verification remains separate. Current sprite
selection and explicit Light theme restoration are corrected. More asset
catalogues, multi-tile editing and configurable shortcuts remain pending.

v0.1.59 remembers workspace display preferences in an independent local
versioned JSON file. It saves on accepted normal exit or explicit save;
invalid files remain intact until explicitly replaced. Tests use isolated
settings. v0.1.58 CI run 47561372998 passed all 185 tests on Windows and
Linux (11.953s and 4.531s respectively). Local original assets remain
unavailable. Next: visual galleries, multi-tile editing and additional
workspace customization; this does not change project format or native
authorization.

v0.1.58 adds a switchable grouped map explorer (bank → pack → map) sharing
the existing list's search, favorite filtering and map opening guards.
Source group names are deliberately not asserted to be chapter names.
The list remains the default; the tree is optional. No native edits or
project format changes. Persistent workspace preferences remain pending.

The bounded CI runner completed on Windows and Linux with 179 tests passing
and one annotation-test module import failure. This increment initializes
the pinned FFOracle path before discovery and ensures the annotation test
imports the fixture bootstrap before FFArchitect. Recheck CI for the new head.

CI hardening: correct an obsolete ability selector label in a GUI test and
run discovery through a noninteractive runner that rejects unexpected modal
dialogs, records Tk callback errors, and emits a traceback on a timeout.
The earlier long-running jobs were observed still in the test step; their
logs were unavailable, so the exact hang location was not confirmed.

v0.1.57 adds a static tile minimap with click/drag viewport navigation and
layer visibility/solo controls. View changes are session-only and leave
game data and authorization unchanged. All tile-paint entry points reject
a hidden selected layer; changing visibility cancels an active rectangle.
Local assets and visual testing remain unavailable. Recent CI results
must be checked before declaring these increments verified.

v0.1.56 addresses the reported sideways placement of large gate sprites:
the representative frame compositor now retains its signed native top-left
part offset, and the canvas uses a northwest anchor at the actor spawn
origin plus that offset. This follows FFOracle's DrawChara model and
FFSeraph's field renderer; no original game assets were available for the
reported gate, so local visual confirmation remains required. Added
synthetic asymmetric multi-part frame geometry coverage at all three zooms.
Map Back/Forward navigation is session-local and uses the existing draft
guard. No game data or runtime authorization changes.

v0.1.55 implements the first project-local annotation layer with format 11
metadata (format 10 retained for unannotated projects). It supports names,
notes and favorites, direct bank-aware operand browsing, formation composition
from FFOracle, map favorites and appearance presets. The metadata is not
included in native asset output. See docs/gui-design.md for the owner's
approved design and remaining work; themes are session-only, and panel
docking, persistent preferences, thumbnail grids and command graphs remain
future implementation. The prior v0.1.54 Windows/Linux CI succeeded.

v0.1.54 starts the RPG Maker-like UX pass: common searchable selectors,
story bank/message browsing, sprite preview selection and map event navigation
and placement. Existing numeric fallback remains, and the message picker
explicitly uses the candidate map bank rather than asserting runtime bank
selection. No serialization or authorization boundaries changed. Future
work: visual map tree, named project-local switches/variables, formation and
asset pickers backed by verified metadata, reusable event templates.

v0.1.53 repairs the v0.1.52 preflight import failure and adds an independent
experimental dialogue authoring GUI. The source-bound draft model allocates
append-only provisional IDs, validates all twelve slots, supports duplication
and bounded undo/redo, and saves private draft documents. Export is deliberately
restricted to a standalone structurally checked bank from the authorized
source, outside normal project and OBB builds. No local original-engine
execution is claimed. Next: verify a newly allocated message through FFDeus
before authorizing structural project integration, and continue safe event
authoring foundations.

v0.1.52 adds setup checks and reusable private path profiles. These checks
are prerequisites only; the correct prepared save state, usable runtime and
actual checkpoint outcomes still require the local three-run experiment.
The profile contains absolute paths; keep it private and outside checkouts.
The preceding v0.1.51 Windows/Linux CI passed 160 tests on both platforms.

The integrated Tk verification window now orchestrates the exact documented
three-run FFDeus tile regression using the recovered provenance and checkpoint
APIs. It creates a separate source-bound test project, not a modification of
the active editor project, and retains private outputs locally. A shareable
summary omits paths, images, traces and raw saves. Cancellation stops between
phases; active probes retain their existing wall-clock timeout. Other backends
remain explicitly not run. This implementation was developed against the
recovered v0.1.50 commit without original game files; local execution of the
new GUI workflow is still required. See AGENTS.md and docs/verification.md.
The next milestone is a local GUI-run report, then expansion to other edit
categories and equivalent FFSeraph gameplay scenarios.

## Scope and decisions

FFArchitect is a Python/Tk prototype that consumes an extracted Android asset
folder through a sibling FFOracle checkout, or `FFORACLE_DIR`. FFOracle's
documented contracts and evidence govern original behavior; FFSeraph is the
target runtime. FFSmith is a discontinued prototype pending a ground-up remake, not an authority, reference implementation or dependency.
Do not include commercial assets, local projects, save files, or generated
asset copies in the repository.

Phase II decisions: Android only; FFSeraph is the sole reconstructed runtime;
Tkinter remains; inspect other repositories read-only and seek separate
authorization for upstream changes. Dual compatibility, retail-only, extended
and standalone profiles are targets, not yet implemented. The exact core asset
set matched to FFDeus's documented 1.1.9-associated OBB permits existing
fixed-field edits and copied builds; other sources remain inspection-only.
Character edits additionally require the separate matching `chara_set.dat`
SHA-256. Authorization is checked per operation, including loaded edits at
build time.
This is structural authorization, not executable, retail-device or FFSeraph
runtime verification. Old projects may be saved without losing edits.
Details and upstream requirements:
`docs/compatibility.md`.

FFDeus is an additional original-engine verification environment, and FFLmod
is a modified Android reference, not a new runtime target or unmodified retail
oracle. `docs/verification.md` documents the FFArchitect-side probe CLI, the
proposed common scenario/result contract and FFLmod licensing and confounders.
The adapter copies the two initial save files into a fresh isolated run and
leaves reports, logs and captures local; successful execution does not
automatically validate a checkpoint. Do not copy proprietary content into the
repository or modify FFDeus/FFLmod without separate authorization.
The local FFOracle OBB repack and the first isolated FFDeus/FFSeraph
single-tile observation, including differing empty-cell colors and its
event-free limitation, are recorded in `docs/compatibility.md`. They do not
verify device deployment or other edits.
The FFDeus CLI also ran a 10-frame OpenGL smoke. A graphics-stop
probe failed explicitly on the original engine's `glViewport` call; it is not
a headless graphics substitute. Reproduce the FFDeus replay with its documented
`tests/fixtures/load_first_slot_controls.json`, copied prepared first-slot
save, native bridges, replay clock, battle trace and captures at frames 1320
and 1550. Reproduce the explorer view with `ffseraph_walk <assets> --map
0:0:1 --spawn 65,81 --explore yes --snapshot <local-output>`. The prepared
save, original OBB, screenshots and reports are private local inputs/artifacts.

The OBB CLI now creates unchanged or saved-project builds, compares the
generated folder to its source and manifest, independently checks every
repacked raw entry, and atomically publishes a new directory. Its source is
the exact matched original OBB. See `docs/verification.md`; it does not
deploy apps. `map_pack_writer.py` separately provides source-hash-bound,
different-sized chunk replacement and atomic pair publication, with synthetic
and local copied-pack checks; it is not connected to project authoring and
does not prove relocated-event safety. `tile_scenario.py` compares bounded
local captures; the separate three-run verifier checks run and build
provenance before classifying a bounded FFDeus checkpoint. The proposed
unified four-backend scenario/result framework remains open.
`messages.append_story_record` is a standalone structural serializer for a
complete twelve-slot UTF-8 record; it preserves existing IDs and trailing
bytes. It is not enabled in projects, the GUI or builds, and native tokens,
memory/resource limits, bank selection and runtime execution remain open.
The integrated unchanged and edited OBBs each replayed for 1,800 FFDeus frames
with all 14 scripted snapshots and one load and suspend-save entry. At frames
1320 and 1550 the bounded comparator passed against the prior original-OBB
run; source pack and save hashes remained unchanged. This verifies only the
specified tile experiment, not device compatibility. The full reports and
captures are private.
The provenance-bound three-run verifier independently passed both tile
checkpoints. A separate FFDeus event-position experiment observed a transition
in the edited run but not the original run; see `docs/compatibility.md` for
the exact setup and scope. No equivalent FFSeraph or retail-device run exists.
Validation for the preceding milestone: `python -m unittest discover -s tests -q`
passed 151 tests on Windows; the existing Linux CI job was not run locally.

Current functionality and user instructions are in the [documentation index](docs/README.md).
Map labels use the signed big-endian header name ID at chunk +6 and English
`MapName` records from the user's `system_message` (HIGH, FFOracle
`ffd/field/map_header.py` and `ffd/text/system_message.py`); ID 0, missing or
empty names are shown as unnamed, not guessed. Event op 0x02 can change the
displayed name at runtime. Map identity remains bank:pack:map. The database
window has seven independently searchable, lazy-loaded category tabs, human
readable and JSON fields and available FFOracle record links. Character names
come from `Character` localization by ID with source-name fallback. Database
forms edit only the fixed-width fields enumerated in
`ffarchitect/database_fields.py`; all other data remains unchanged.
Graphics previews use the user's extracted assets via FFOracle `AssetSource`.
Character events (type 0) use header image/variant and a representative
`field_anm.dat` frame; map overlays use the stored spawn position with
native animation-part origin, not runtime appearance, movement,
visibility or effects (the earlier bottom-centre approximation was replaced in v0.1.56). Missing/unsupported animation falls back to a sheet
in details, not the map overlay. Non-character events are not assigned
imaginary graphics. Character database records use f186/f187/f188 and field
animation type 0's down-facing offset (`boot_data.dat` section 14,
`field_walk.cpp`); retail down is direction 1, giving sequence 2. Items use
FFOracle `ICONTBL` and `sysanm` record 0. Job previews use the chosen
character's f173 model selector and f190 palette with the job body model and
battle-animation record, or the own model when the job has none; they render
animation 0 from `btlanm_sp.dat` bank 0. They do not model status or overrides.
Monsters show their model/variant sheet (model >=512 selects `fldchr`).
References: `ffd/field/map_load.py`, `ffd/characters/parser.py`,
`ffd/menus/draw.py`, `ffd/ports/battle_ui.py`, `ffd/monsters/parser.py` and
`ffd/battle/player_model.py`; FFSeraph `field_actors.cpp` and `field_walk.cpp`.
Preview selection and anchoring are approximate
(MEDIUM); original asset identifiers and item icon mapping are HIGH.
Existing tile cells, event X/Y positions and start triggers can be edited.
Character events also support selecting and previewing an extracted `fldchr`
image/variant. Only header +0x2b..+0x2d changes; animation, conditions and
scripts remain intact (HIGH, FFOracle `ffd/events/android.py` and FFSeraph
`FieldActors::initialize`). The representative preview may not match runtime
appearance (MEDIUM). The GUI requires a decodable chosen image.
The map tools offer a pencil, filled rectangle and four-neighbor fill of the
selected layer, matching the full tile word including sheet slot. Rectangles
preview before release, clip to the map and cancel on Escape or context
changes. Rectangle and fill each form one undoable action. An optional grid
survives redraws and zoom changes. Batch tile validation happens before
changes are stored; project loading batches tile edits per layer, avoiding
repeated map reads for large fills.
The Events tab selects event rectangles without painting; the rectangle and
stored actor offset move together. Named triggers distinguish call-only 0,
select 1, hit triggers 2/3, automatic 4, parallel 5 and rectangle triggers
6–8; new hit triggers require a character event. FFOracle's
`docs/formats/events.md` **Boot conditions** table supersedes
its older summary near the top. The event command window groups existing
packets and edits selected message/yes-no IDs, wait and fade frames, direct
audio and switch actions, money, inventory, HP/MP, literal variable values,
actor movement and route operands, progression, timers, visibility, collision
and screen fade/flash colors, direct map transfers, bounded switch numbers and variable
destinations/operations (`event_commands.py`); unsupported
packets/operands are explicitly read-only. Command and event
insertion/deletion/reordering, system text and variable definitions remain
unsupported. Operand layouts follow FFOracle
`ffd/field/vm_ops.py`, `vm_vars.py`, `party_ops.py`, `progression_ops.py`,
`scheduler_ops.py`, `handover.py`
and FFSeraph `field_runtime.cpp`
(HIGH for byte layout; runtime results depend on game state).
Named ID selectors use source table names, accept numeric IDs when absent, and
do not establish that a reference is meaningful at runtime. Actor selectors
list character events from the opened map; dynamic and missing actors can
still be entered by ID. Flag controls modify only their verified bit.
Movement-route controls include diagonal steps, pause, altitude, random turns,
frequency, speed, opacity, pose and visibility actions (HIGH for command
mapping, FFSeraph `field_actor_commands.cpp` and `field_motor.cpp`).
Jump markers and unknown steps remain protected; editing adjacent steps can
change jump lookahead and execution. Runtime results depend on actor state and
engine support.
Screen fade direction and music-fade waiting are adjustable; fade type and
music-fade kind are preserved. Opcode 0x2b is a screen flash, with each stored
duration unit representing two frames; zero-duration flashes and fades do not
produce normal completion (HIGH, FFOracle `ffd/field/flow_ops.py`, `screen.py`
and `docs/formats/events.md` Fade, flash and shake). Existing zero values and
previous project patches are retained for compatibility; the editor warns.
Button-wait opcode 0x67 exposes the destination variable index in its existing
bank and a button mask with named direction bits; the mask chooser preserves
other bits and newly setting a zero mask is rejected because the wait would
not end (HIGH, FFOracle `ffd/field/scheduler.py` `move_wait` and FFSeraph
`field_runtime.cpp` `fieldKeyPush`). Other buttons are not named here.
Diagnostics also warn when a button-wait destination is outside its nominal
variable bank or cannot be written (HIGH, FFOracle `ffd/field/vm_vars.py`
`set_variable` and `ffd/field/scheduler.py` `move_wait`). This preserves
historical packets and does not prove that the event executes.
Map picker labels describe source contexts in the current bank, not a proof of
which map the runtime will load. Switch and variable index bounds are
conservative subsets of FFSeraph `FieldBanks`, not a claim that every index
has a known gameplay meaning (HIGH for index storage, LOW for meaning).
Conditional literals/comparisons, choice values, status masks and direct
battle setup operands are editable, but branch destinations and indirect
operands remain unchanged. Battle flags modify only their verified bits.
Event status masks and magic status/element masks have named bit selectors
that preserve unlisted bits (HIGH, FFOracle `ffd/constants.py`). Event status
masks are signed and sign-extended by the original, including bits above 15.
Job side/flags, equipment class, innate abilities and menu order; item use and
equipment flags, elemental and status properties; and magic timed statuses
are exposed as fixed-width database fields (HIGH, FFOracle
`ffd/jobs/parser.py`, `ffd/items/parser.py`, `ffd/abilities/parser.py` and
`docs/formats/equipment.md`). Named mask controls preserve unspecified bits,
including unknown timed-status bits 14 and 15.
Party 0x14 / 0x17 / 0x18 and side/bag 0x71 expose bounded, directly encoded
operands; lineup values remain numeric and indirect operands remain protected
(HIGH, FFOracle `ffd/field/party_ops.py` and `docs/formats/events.md`).
Lineup replaces all eight slots and both lineup and join/leave can revive
members. Form controls support mouse-wheel scrolling and reveal keyboard focus.
Direct call-event IDs and starting blocks, Recollect memory counters, message
skipping and forced equipment changes are adjustable (HIGH, FFOracle
`ffd/field/flow_ops.py`, `party_data_ops.py`, `dialog_ops.py` and
`progression_ops.py`). Call choices list map events but allow numeric common
IDs; neither destination existence nor target block validity is verified.
Diagnostics warn on indirect call operands outside the nominal bank-2 variable
range (HIGH, FFOracle `ffd/field/flow_ops.py` `_bank2`); they do not resolve
the dynamic destination.
The full-heal selector distinguishes the whole party from an empty slot.
Appearance conditions expose both flag slots, variable, item, member and timer
slots of the event header with conservative bounds (HIGH, FFOracle
`ffd/field/scheduler.py` `check_appear`). Enabled conditions are conjunctive,
can alter story execution and are not runtime-previewed. The original member
check also matches the member count and character 0. FFSeraph
`field_runtime.cpp` `fieldEventAppears` does not support item or timer slots
and omits the original character-0 quirk.
Character-event movement settings edit header bytes +0x35, +0x36, +0x38 and
+0x3b for initial mode, facing, speed and frequency. Other header bytes and
unrecognized original values are preserved. Mode 2 wandering is bounded by the
event rectangle; scripts may change these settings. Frame labels use retail
constant values, which modified assets could change (HIGH, FFOracle
`ffd/events/android.py`, `docs/formats/events.md` NPC auto-wander, FFSeraph
`field_actors.cpp` `initialize` and `field_event_reference.h`).
The Messages window edits existing English story text and speaker slots by
bank and ID with source hashes, project history and copied builds. The command
link is offered only for story-bank message operands; the initial map bank may
not equal the runtime bank, and IDs can be shared. Other languages, unknown
trailing bytes and record counts are preserved. Formatting tags are not
interpreted. HIGH for serialization (FFOracle `docs/formats/text.md`,
`ffd/android_export/ffsmith_bake.py` and FFSeraph `field_sentence.cpp`);
runtime rendering and compatibility are not proven by this editor.
FFSeraph `field_event_reference.h` establishes direction 0 up, 1 down for
movement steps; the older overview in FFOracle events.md reverses those
labels. Undo/redo is limited to the last 100
actions in a session. The FFSeraph map explorer is event-free.
Projects pin edited map chunks and indexes by hash; builds copy the input,
refuse existing destinations and read back changed chunks. These checks do
not prove Android retail compatibility.

Project format v10 adds character-event movement overrides; v9 extends appearance overrides to all six condition slots; v8 adds switch/variable appearance overrides; v7 adds source-hashed English story-message overrides; v6 adds character-event sprite overrides; v5 adds source-hashed `boot_data.dat` / `chara_set.dat` field
overrides, addressed by table, record ID and body offset; v4 adds fixed-size
command patches; v3 adds trigger edits. Versions 1–9 remain readable.
`event_offsets` strictly walks length-prefixed scripts before patching header
bytes 2 and 3 (position), 8 (trigger), 0x09..0x27 (appearance),
0x2b..0x2d (sprite), selected movement bytes, or supported command operands in place.
No packet lengths, block indexes or unlisted bytes are rewritten.
Database builds patch verified field offsets in a copied source and read it
back. Source hashes protect record identity. Position bounds include
the stored rectangle and actor offset; original coordinates and unrecognized
original triggers can be restored. Edits can influence trigger, wander and
story behavior and are not rewritten in scripts.

`ffarchitect/event_ir.py` independently walks the event section into immutable
source-indexed event headers and packet payloads, retaining prefix and trailing
bytes. `encode_unchanged` reconstructs and hash-checks the exact input and
rejects modifications; it is **not** a structural editor or relocation
serializer. `Project.inspect_event_map` accepts effective legacy edits even in
inspection-only mode. HIGH for the observed no-op format. Selected explicit
local branch destinations are displayed read-only in command details
(HIGH for operands, FFOracle `ffd/field/vm_vars.py`, `vm_ops.py` and
`dialog_ops.py`). This is not a complete control-flow graph: implicit branches,
unknown layouts, relocation, cross-references and new content remain
unimplemented. Opcode 0x66 call inspection identifies direct operands and
bank-2 indirect indices without resolving event IDs or runtime values (HIGH:
FFOracle `ffd/field/flow_ops.py` `run_flow_op`). Map and common-event lookup
and target validity remain unverified.
The command window navigates to recognized in-range local branch targets,
and from destinations to recognized incoming branch sources, including across
its command filters. Navigation rechecks the event command snapshot and rejects
stale sources. Incoming references omit fallthrough, calls and unknown control
flow and do not establish reachability. It asks before discarding a draft via
that navigation, a block or filter change, or the window close control. Draft
command windows are tracked across application close and project switching;
saving or building is blocked while the active project has a command draft.
Old command windows remain open after switching projects but cannot apply
edits to the new project. Database field drafts block save/build and require
confirmation before closing their editor, the database window or application,
or switching projects. Appearance, movement and sprite property dialogs also
track drafts, prevent save/build and prompt before dialog or application close
and project switching. Old property dialogs cannot apply to the new project.
Main event position and trigger drafts block save/build and require confirmation
before event/map navigation, project switching or application close. Unrelated
event refreshes preserve them, including when a dialog for another event
applies changes. Draft protection in other editors is not comprehensive.
Out-of-range targets are not labeled invalid:
the reference scheduler documents jumps beyond the end as ending a script
(HIGH, FFOracle `docs/formats/events.md` MoveEventScript).
`ffarchitect/map_pack_ir.py` retains an entire index, indexed map chunks and
any unindexed pack tail. `encode_unchanged()` validates reconstruction and
rejects edits; index records use cumulative sizes (HIGH, FFOracle
`ffd/maps/mobile.py` `parse_mpkh_index`). This is research infrastructure,
not a pack/index writer or permission to resize maps.

## Evidence and validation

- FFOracle 0.43.1, commit `ff04415`: `docs/formats/maps.md` and
  `docs/formats/events.md`; map index and engine map parsers in `ffd/maps/`.
- FFSeraph 0.1.307, commit `84abf8f`: `ffseraph_walk` accepts
  `--map GROUP:PACK:ID --explore yes`.
- `python -m unittest discover -s tests -q`: 127 synthetic model/GUI tests
  passed on Windows with Tk. GUI tests skip if no display is available.
- The synthetic GUI suite exercises each event-property dialog's draft guard,
  save/build blocking, cancelled close and stale-project rejection; this does
  not establish runtime or Android compatibility.
- Synthetic event-form tests cover selection and project-action guards, zoom,
  undo and independent property edits; they are not retail runtime tests.
- Injected `KeyboardInterrupt` tests cover project serialization and replacement
  and staged-build copy and publication. They check cleanup and preservation;
  abrupt process termination and power-loss durability have not been tested.
- Synthetic diagnostics cover button-wait bank boundaries, non-writable
  special variables, combined warnings and unchanged build output. A bank-5
  case is checked against FFOracle's scheduler model, not a retail device.
- Synthetic indirect-call tests cover signed bank-2 boundaries, direct versus
  indirect operands, and preserved build output; an out-of-bank case is
  checked against FFOracle's flow model.
- Synthetic profile tests check exact matching, changed files, duplicate
  aliases and staged-source reassessment. A matched local source was edited
  and built into an isolated temporary folder: the intended tile was present,
  the original map pack was unchanged, and runtime compatibility stayed
  unknown. This is structural verification, not a game execution.
- A simulated failed project switch during message-name decoding leaves the
  original project, compatibility label and main event draft intact.
- Synthetic reference tests cover duplicate branch operands, unsupported
  packets, filtered incoming navigation, cancelled drafts and stale snapshots;
  they do not establish complete control flow or relocation safety.
- `python architect.py --reference-census "<extracted-assets>"` scans read-only
  and emits aggregate JSON with an indexed-map snapshot digest and FFOracle
  version; malformed maps fail instead of producing partial results. The local
  1,679-map collection has 9,426 recognized calls, including
  149 indirect starting blocks, and 500 choice packets with implicit next-block
  defaults. See `docs/compatibility.md` for the scoped census and limitations.
- A synthetic matrix loads versions 1–10 with the edits supported in each
  version, builds them and reloads their v10 saves. It checks full map,
  database and message output bytes, including preservation of inactive
  appearance-slot operands in the v8 migration. These generated examples do
  not establish that every historical project variation was tested.
- All 16 local story-message banks parsed and their English text matched
  FFOracle's bank reader without writing original assets. Synthetic edits were
  saved, reopened and built, with other slots and trailing bytes preserved.
  An in-memory edit of bank 0 record 0 also reparsed through FFOracle and
  preserved surrounding retail bytes; no gameplay or device test was run.
- The local extracted asset set's 1,679 map chunks all decoded and encoded
  byte-identically with the event IR; event headers and packet payloads
  matched FFOracle's event parser for all 1,679. Index fingerprint and scope
  are in `docs/compatibility.md`; this does not establish a release identity,
  safe structural edits or runtime compatibility.
- All 70 local indexed map packs and their indexes round-tripped byte-for-byte
  through the read-only pack IR; no unindexed pack tails were observed.
  No pack or source asset was written.
- **Edit → Check all map events** scans applied changes and unedited indexed
  maps for the same selected hazards as the edited-map check. On the local
  1,679-map set it found six preexisting static FFSeraph appearance warnings
  (one timer, one item and four character-0 cases); a 0.1.46 rescan found no
  button-wait destination or indirect-call bank warnings. It does not check drafts,
  database references or most event behavior; it fails explicitly on an
  uninspectable map. Permitted builds report the same all-map findings against
  the staged source snapshot and applied edits; changed indexes or an
  uninspectable map abort publication.
- Diagnostic findings can navigate to their event and command after a fresh
  per-map check; stale reports or a switched project are rejected. Navigation
  asks before discarding pending event position/trigger changes or a rectangle.
- **Edit → Compare Android asset fingerprints** compares selected indexes,
  packs, boot data and message banks without identifying a release or enabling
  writes. On three local collections, indexes, packs and boot data matched;
  one additional collection differed in its system-message bank and the other
  differed in all story and system banks. Folder labels and release association
  remain unverified. Details and reproducibility: `docs/compatibility.md`.
- The retail extract's 21 character records all produced a front-facing field
  preview; job 2 produced selected-character battle idle frames for members
  0–7. Individual source files were not written.
- Retail database record offsets matched FFOracle's parsed bodies for all seven
  sections; an in-memory edit for one field per section decoded to the
  intended value. A retail wait packet and item data were used with a synthetic
  map to exercise GUI command editing plus database save/reopen/copy-build;
  FFOracle reparsed both changes and the sources remained unchanged. This is
  not an Android-device or full-story execution test.
- Retail extract map `0:0:501` showed event 1 (`fldchr92_0`) and event 2
  (`fldchr19_0`) as representative frames. Database previews showed character 0,
  job 2, item 1 and monster 1; magic reported no mapping. Non-character event 3
  reported no preview. No original files were written or runtime visibility
  validated.
- Local extracted Android data: 1,488 of 1,679 map contexts have a nonempty
  English header name; `0:0:501` displays `Lux`. All seven database categories
  loaded and showed details; character 0 displayed `Sol`. This verifies
  inspection only, not runtime name changes or database editing.
- On the local Android extract, map `0:0:501` was edited with the rectangle
  tool and grid through the GUI, undone/redone, saved, reopened and built.
  The copied map matched the four intended tile-word changes and the source
  remained unchanged. This was not an Android-device or gameplay test.
- A synthetic 10,000-tile fill, save, reopen and copied build completed
  successfully. On the local Android extract, map `0:0:501` was filled through
  the GUI (three tiles), undone/redone, saved, reopened and built. The copied
  map matched the expected tile-byte changes and the source remained unchanged.
  Fill behavior was not tested on an Android device.
- A local Android extract supplied 1,679 map contexts. A map tile edit was
  saved, reopened, built to a copy and rendered in FFSeraph; before/after
  snapshots differed at the edited tile. This is not a retail-device test.
- On the local Android extract, all 1,679 map event-record walks matched
  FFOracle's event headers. Map `0:0:501` event 2 was moved one tile, saved,
  reopened and built; FFOracle reparsed the position and unchanged scripts.
  FFSeraph's dedicated `ffseraph_walk --npc on` fixture rendered visible
  before/after differences. That fixture does not execute retail story.
- On map `0:0:501`, event 2's trigger was changed from select to automatic
  through the GUI, saved, reopened and built. Only header byte 8 changed.
  FFOracle's event and field parsers and FFSeraph's `--inspect-field-map 501`
  read the new value. The event was not executed in this check.

## Milestones and versioning

Use `ffarchitect/__init__.py` as the canonical semantic version. Record each
logical change under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md). At a
milestone, bump the version, promote the unreleased entries into a dated
section, update the README and this handoff, validate, and make focused commits. Follow the owner's current branch/push instructions; do not attribute work to an unrelated tool.
Record validation and limitations separately from planned work.

## Next milestone

Formalize reproducible FFDeus scenarios with complete replay, resource,
revision and save provenance, then verify additional edit categories. The
capture comparator alone cannot establish provenance. Validate
other releases before enabling their adapters. Extend scoped
semantic diagnostics and compatibility profiles without implying that partial
checks establish compatibility. Investigate lossless structural event and map
serialization and relocation, building on the read-only event IR. Inserting commands or changing their
packet sizes requires source-preserving encoding, map-pack/index resizing and
branch-target handling (done for FFSeraph builds, see item 12); do not infer them from advisory opcode `fmt` strings.
Investigate operation-specific references before enabling any new event; the
experimental pack writer is not evidence that insertion is safe. New message
records, native token/resource limits and runtime-bank selection still need
verification. Prove behavior in FFSeraph where possible, and keep Android-device
compatibility unclaimed until tested.
