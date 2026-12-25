# FFArchitect milestone plan

[Documentation home](README.md) · [Roadmap](roadmap.md) · [Compatibility](compatibility.md) · [Verification](verification.md)

Plan date: 2026-12-08. Baseline: `main` at d42ba81 (292 tests green on Linux,
CPython 3.11 and 3.12). This plan supersedes the near-term priorities in
[codex-handoff.md](codex-handoff.md) and the near-term list in the previous
roadmap. The [standalone RPG roadmap](standalone-rpg-roadmap.md) remains the
long-term vision; milestone M5 below is its first concrete step.

## 1. Owner decisions (2026-12-08)

| Topic | Decision |
| --- | --- |
| Product | RPG Maker-like editor **and creator** with as many RPG Maker features as the evidence allows |
| UX reference | RPG Maker 2003 data model and layout, RPG Maker MZ-level polish |
| Targets | **Dual target.** Retail-safe mode stays strict; FFSeraph mode may create maps, events, commands and records. Every feature is labelled by the target it is verified for |
| Retail releases | Android **1.1.9** (existing) and **1.2.0** (to be added as a second supported release) |
| Verification | Local retail tests gated by environment variables; ARM oracle checks through FFOracle against the user's own `libjniproxy.so`; a generated per-feature coverage report kept out of Git |
| Pixel art | Integer nearest-neighbour **everywhere**, including map zoom, the minimap and thumbnails |
| Upstream | FFOracle and FFSeraph changes are asked for case by case. Knowledge gained here is packaged for both |
| Commits | Straight to `main`, small coherent commits |
| Order | P0, then M1 shell, M2 playtest, M3 events, M4 database, M5 creation (rationale in section 7) |

### Owner decisions of 2026-12-24

| Topic | Decision |
| --- | --- |
| Scope | **Start the modular split now** (FFSentinel roadmap A1): a shared editor core and an FFD game module, before further features. This overrides the roadmap's "research first" wait for stream A as far as A1 is concerned |
| Menus | All four: Database as forms; tidier menu bar and docks (brush and structure buttons leave the Tiles dock); editing inside the event window with a command picker; a named map tree under chapter names |
| Wording | FFOracle's plain words (`ffd/titles/dimensions/scripts.py`) wherever both apps describe the same thing |
| Database editing | **All named schema fields editable** in retail-safe builds, each with its confidence label (HIGH / MEDIUM / LOW); writes stay in place and length-preserving |
| Simple view | A simple default with an **Advanced** switch, as in FFOracle: evidence labels, raw bytes and verification tools show only with Advanced on |
| Everyday tools | Find usages; switch and variable names; sound test; search everything |
| Planned features | Real test play from a save (done); shop and encounter editors (done); compare view (done); insert, delete and move commands (done, for FFSeraph builds) |
| Version | 0.4.0 once the split and the new menus pass the tests |

Order: A1 split, FFOracle knowledge (names, schema, words), named map tree and
wording, Database forms, menu bar and Advanced switch, event window editing,
then the tools and planned features.

State at the end of 2026-12-24: split steps 1 to 3 and all four menu changes are
done, released as **0.4.0**; the tools and the planned features followed as **0.5.0**
the same day. Step 4 of the split (a second, read-only game module) waits for the owner.

Owner decisions after 0.5.0 (2026-12-24): next is creating things for FFSeraph builds
(M5), in this order: new events, new dialogue, new and resized maps with their doors, new
database records (all done 2026-12-24). Then a tiny original game made in FFArchitect and played in
FFSeraph as proof (done 2026-12-24, see M5 below); it stays **local only** for now (not in Git). Design of the split:
[modular-split.md](modular-split.md).

Owner decisions after 0.6.0 (2026-12-25): making a game by hand in the window, in this order: (1) a **"New game"
setup** in one window (starting map, party, levels, equipment, gil, opening text); (2) **ready-made events** (chest,
inn, shop, villager, door, boss, arrival scene) placed with a short form; (3) a **terrain brush** that picks the edge
tiles; (4) **walkable tiles**, tile by tile. As the test, the village of the tiny game is made again through the window
only, with proper layers (the party walks in front of and behind a shop sign, not under it) and with its music and
sound effects heard. The game stays local only. **All four done 2026-12-25**, and the test with them; see
[Making a game](making-a-game.md#what-was-checked).

Owner decisions of the same day on giving games to others: a **game file** (`.ffgame`) that others play with their own
files of the game, and a **library in FFSeraph's launcher** with Final Fantasy Dimensions first and always selected;
saves go on working after an update until the maker marks a version; all games share the settings. **Done 2026-12-25**:
[Give the game to others](making-a-game.md#give-the-game-to-others). Content in FFSeraph's own formats and own rules are later
steps, not started.

Later the same day: **pictures and sounds of one's own** in a project and in the game file, single files or a whole pack made from
scratch, and FFOracle reading game files so that its Save Editor can edit their saves. **Done 2026-12-25**:
[Pictures and sounds](pictures-and-sounds.md). The difference between Android 1.1.9 and 1.2.0 in names and descriptions is
accepted as a limit. All of this is **0.7.0**.

Owner decisions after 0.7.0 (2026-12-25). The goal: **games of any length and setting, in any language the fonts can write, with
own art or the game's**. All four large pieces are wanted, and all four kinds of help for a person who makes a game by hand.
Order (proposed by the agent, small and useful first):

| | Piece | Why here |
| --- | --- | --- |
| 1 | **Battle scripts**: what a monster does in battle, as forms. Done 2026-12-25 ([guide](battle-behaviours.md)), released in 0.8.0 | A boss of one's own needs it; before, a new monster copied another one's behaviour |
| 2 | **Starter project** (local only) and a **step-by-step tutorial** with pictures of the editor | The owner then makes something by hand on Windows and says what is awkward; fixes follow at once |
| 3 | **Drawing help**: tilesets, characters and monsters that fit | Own art is half of the goal, and the owner's try will show what is hard |
| 4 | **Several games on devices**: a list on Android and consoles, Save Transfer for each game | Step 3 of the library plan |
| 5 | **Final Fantasy V for Android** as a second, read-only game | Split step 4; the map view moves to `core/` first |
| 6 | **Own rules**: open project format, then rule sets (FF5 jobs, Materia, Junction) | The longest road; steps 4 and 5 of the library plan |

The starter project uses the game's art, so it stays local like Hollowmere. Pictures of the editor in the tutorial follow the
rule for repository images: the editor's own interface, no game graphics.

## 2. Target and evidence labels

Every editor operation carries one target label and one evidence label,
shown in the UI and in the coverage report.

| Target label | Meaning |
| --- | --- |
| `retail-1.1.9`, `retail-1.2.0` | In-place, length-preserving writes on a fingerprinted release; output must stay loadable by the original engine |
| `ffseraph` | Structural or extended data written only to FFSeraph-target builds; never included in a retail export |
| `inspect` | Read-only |

| Evidence label | Required proof |
| --- | --- |
| **Oracle** | The operation's native consumer was run on the ARM oracle against `libjniproxy.so` and agrees with FFArchitect's model |
| **Corpus** | Every retail instance (all maps, records or files) parses, round-trips byte-identically and reparses after a representative edit |
| **Runtime** | Exercised in FFSeraph playtest or FFDeus with a recorded checkpoint |
| **Synthetic** | Unit tests on constructed fixtures only |

A retail write requires at least Corpus evidence. A feature is called
"verified" only with Oracle or Runtime evidence.

## 3. Baseline census (Android 1.2.0, 2026-12-08)

Measured with FFArchitect's own decoder over the extracted 1.2.0 assets:

| Measure | Value |
| --- | --- |
| Maps / events / command packets | 1,679 / 18,833 / 166,863 (no read failures) |
| Distinct event opcodes in retail use | 88 |
| Opcodes with an FFArchitect label | 46 (74.3% of packets); the remaining 42 are named through FFOracle's opcode database, so all 88 have a display name |
| Packets with an editable operand schema | 73.7% |
| Opcodes with no FFArchitect operand schema | 46, led by 0x57 (8,970), 0x69 (6,366), 0x3f (5,728), 0x7a (4,688), 0x20 (4,457), 0x2f (2,617), 0x5a (2,333) |
| Labelled but no schema | 0x02 Show map name (583), 0x30 message skipping (94), 0x41 Transfer to map (12-byte form, 15), 0x50 Start battle (23-byte form, 15; resolved 2026-12-08) |
| Partial schemas (some length variants) | 0x68, 0x66, 0x04, 0x36, 0x35, 0x08, 0x75, 0x07 |
| 1.1.9 → 1.2.0 core asset delta | 102 of 103 identical; only `system_message.msd` differs |
| Database body bytes exposed as fields | magic 16/54, abilities 8/24, commands 5/25, items 33/54, jobs 18/126, monsters 27/64 |
| `system_message` sections consumed exactly | 1, 3, 6, 8, 10, 11, 15. Open: 2, 4, 5, 13 (6-slot walk completes but stops mid-string: a length or terminator rule differs, or the record count is not the leading u16), 7 and 9 (walk completes with 4 and 38 bytes unconsumed), 12 (16 records, 1,065 bytes unconsumed at 12 slots), 14 (62 bytes: a count of 15 then 15 × 4-byte records; lead, LOW) |

FFOracle's opcode database already names and, for most entries, ARM-cites
every opcode FFArchitect lacks a schema for, so most of the gap is
integration rather than new reverse engineering.

**Resolved 2026-12-08 (W1):** every retail Start battle packet is 23 bytes;
the last byte is never read (decompile; ARM oracle on the 1.1.9 and 1.2.0
`.so`). Each story bank has one battle-driver common event; story events set
work variables 0–6 and call it. FFArchitect now resolves 374 of 421 driver
calls to constant formations (see HANDOFF). Open follow-up: 114 references
name formations absent from the map's pack-group bank but present in other
banks, so the runtime story bank for some map packs differs from the pack
group. **Decoded the same day (U3):** the bank is the active scenario
(variable 5:0, set from the pending scenario 5:3 on map load), so it follows
progression; 929 of 946 constrained maps fit their pack group, 17 need a
progression-chosen bank, and 43 maps' areas are dormant (ratio 0).

## 4. Standing workstreams

These run alongside every milestone.

### W1 Decode frontier

FFArchitect is the corpus-wide detector of what nobody can decode yet.

1. A census tool (`tools/decode_census.py`) lists, per release, every
   opcode, length variant, database field and file region FFArchitect
   cannot name, give a schema for or validate. Its output goes to ignored
   `local/`, not Git.
2. Each finding becomes a decode task:
   - check FFOracle's opcode database, format docs and vectors;
   - if absent or contradicted, read the native consumer (for event ops,
     `FieldClass::MoveScript` and the op handler) and run it on the ARM
     oracle with synthetic operands;
   - record the result with a HIGH/MEDIUM/LOW confidence label and citations.
3. The result lands in FFArchitect as a schema plus tests (synthetic always,
   corpus or oracle where possible), and is packaged for FFOracle (W2).
4. Unknown fields remain visible as `unknown_NN` with a "decode" action in
   the UI. Nothing is silently hidden or guessed.

Field-event and battle data are both in scope: event opcodes, `bsc.dat`
battle scripts, `btlanm`/`btlefc` unknown fields, monster body bytes still
open, and map header bytes.

#### Event coverage to 100% (owner request 2026-12-08)

Owner decisions: the bar is **every operand byte named and every retail packet
round-tripping** (ARM oracle as a second pass); Jump/RandomJump targets become
editable with validation and a graph preview; the authoritative byte layouts
live in FFOracle (`ffd/events/layouts.py`, 0.43.4+) and FFArchitect consumes
them; FFSeraph stoppers are marked from a static scan of its source and
FFSeraph is asked to emit a capability manifest.

Baseline (1.2.0): 166,863 packets, 73.7% with an FFArchitect schema. After step A
(census 2026-12-08, identical on 1.1.9): 139,265 covered (83.5%); after step B:
139,649 (83.7%), 123,340 editable, 57,377 described byte-exact by FFOracle. Path:

| Step | Scope | Packets | State |
| --- | --- | --- | --- |
| A | Operand-less commands (0x57, 0x69, 0x31, 0x38, 0x37, 0x42, 0xAA, 0x54, 0x51, 0x6F) | 16,309 | **Done**: FFOracle 0.43.4 layouts; shown as "no operands"; retail test requires every packet to match |
| B | Packets of schema'd opcodes that the schema refused (0x35 114, 0x04 103, 0x08 53, 0x07 37, 0x36 32, 0x66 15, 0x75 15, 0x68 15 incl. 7 with no commands) | 384 | **Done**: indirect operands editable as work-variable fields; FFOracle 0.43.5 layouts (with repeated items) describe all packets of these opcodes; retail test forbids partial schemas |
| C | Jump / RandomJump block targets: edit, validate, graph preview | 5,847 | **Done**: destinations 0..block count (count ends the script), self-Jump refused, loop-without-exit warning, draft preview in the branch graph; FFOracle 0.43.6 layouts |
| — | FFOracle schema infrastructure: variants, mode/indirect/block/unread roles | — | In `layouts.py`; extend as B–D need |
| D | ~30 remaining opcodes, top 11 first (0x20, 0x7a, 0x2f, 0x5a, 0x27, 0x25, 0x01, 0x96, 0x02, 0x64, 0x2c), then the tail | 21,367 | **Done** (2026-12-08): actor commands 0x20, 0x5a, 0x7a (11,438 packets; FFOracle 0.43.7 adds `Optional` bytes) map/screen commands 0x02, 0x2f, 0x27, 0x43, 0x64 (5,344; FFOracle 0.43.8) fifteen dialog/menu/state commands (FFOracle 0.43.9) and 0x28, 0x2e, 0x61, 0x72, 0x79 plus indirect 0x41/0x55 (FFOracle 0.43.10), then 0x25, 0x01, 0x96, 0x2c, 0x4f (FFOracle 0.43.11) |
| E | Port FFArchitect's existing operand schemas into FFOracle layouts so every byte (not only edited ones) is named in one place | 82,287 | **Done** (2026-12-08): FFOracle 0.43.12 has a layout for all 88 retail opcodes; all 166,863 retail packets of 1.2.0 match one (retail test). FFArchitect still edits through its own schemas; generating them from the layouts is optional follow-up |
| F | ARM-oracle pass: run each handler with synthetic operands; raise evidence from corpus to arm | all | **Done** (2026-12-08): `oracle_checks.py --check event-layouts` (FFOracle `layout_oracle`), 98/98 variants on both libraries; four bytes reclassified as loaded-but-ignored |
| G | FFOracle advisory `fmt` corrections found on the way | — | **Done** (FFOracle 0.43.14): 0x69, 0x20, 0x7a, 0x25, 0x16, 0x27, 0x2f, 0x42, 0x55, 0x61, 0x79 corrected; a test keeps every fmt consistent with its layout |

FFSeraph stoppers (`ffarchitect/games/ffd/ffseraph_support.py`, static scan of
`src/field_runtime.cpp`, FFSeraph 0.1.307): no handler for 0x0d, 0x14, 0x16,
0x28, 0x40, 0x54, 0x55, 0x6f and 0xaa (248 retail packets); 0x39/0x3a (map not loaded) and 0x66
(call depth over 256) can throw on runtime guards. Throws behind FFSeraph's
`retain*Boundary` debug flags are not counted. The event list marks
"stops FFSeraph" and the command details name the scanned version; the decode
census adds an FFSeraph column. The capability manifest (approved) will replace
the scan (done 2026-12-08: FFSeraph 1ba793e `--field-capabilities`, probed from `FieldMachine::step`; FFArchitect prefers it and agrees with the scan: 80 dispatched opcodes, the same nine retail stoppers). The owner approved handlers for all nine (2026-12-09). FFSeraph 0.1.308 (`85e5ac0`) dispatches them (89 opcodes). FFSeraph 0.1.309 (`306679a`) adds the four mode owners (MenuInit 7, MenuInit 16, StartSaveScene(5), field end); `pending_owners` is empty and no retail site stops FFSeraph. See upstream findings U10 and U11.

### W2 Knowledge flow to FFOracle and FFSeraph

Each decode produces an upstream package, applied only with owner approval
per case:

- **FFOracle:** an opcode database entry or `docs/formats/*.md` section with
  confidence and citation, a discoveries-log row, and ARM acceptance vectors.
- **FFSeraph:** a short request note when runtime behaviour is affected,
  naming the opcode or field, the retail sites that use it and the oracle
  vectors.

FFArchitect keeps its own schema in sync with the accepted upstream version
and never forks semantics silently.

### W3 FFSeraph unblocking

FFArchitect makes FFSeraph stoppers cheaper to reproduce and fix:

1. **Find every use** of an opcode, operand value, formation, battle script,
   effect, animation, message or map, across all retail maps and common
   events, with jump-to navigation. This extends the formation References
   scan.
2. **Playtest at the site:** launch FFSeraph at the map and cell of a found
   use (`--map`/`--spawn`), using FFSeraph's existing CLI.
3. **Minimal reproduction builds** (`ffseraph` target): a copied build with a
   single test room whose event triggers the failing case, for example
   starting Formation 158 directly.
4. **Capability diff:** compare FFArchitect's decoded corpus against FFSeraph's
   implemented operations to list every retail site FFSeraph would stop at.
   This needs a machine-readable capability list from FFSeraph; request it
   per case.
5. **Checkpoint fixtures** (evidence-gated): FFSeraph and Android 1.1.9/1.2.0
   share native saves, so a save inspector and editor built on FFOracle's
   `saves.md` can place a party, flags and position directly before a
   stopper.

### W4 Verification infrastructure

- `FFARCHITECT_RETAIL_119`, `FFARCHITECT_RETAIL_120`: extracted asset
  folders. Retail tests skip in CI and when the variables are unset.
- `FFARCHITECT_LIBJNIPROXY`: path to the user's `libjniproxy.so` for oracle
  tests (requires `unicorn` and `pyelftools`, local only).
- `tools/coverage_report.py`: feature × target × evidence matrix written to
  `local/`.
- Retail assets, the `.so`, traces and reports never enter Git.

## 5. Milestones

### P0 Verified foundation

| Item | Acceptance gate |
| --- | --- |
| Windows test run and hosted CI diagnosis | **Owner decision 2026-12-08: verify locally, hosted CI not used; P0 closed at 0.2.0; Windows suite then passed locally on Python 3.11.9 and 3.12.0 (324 tests each).** Cause of the hosted failures: billing, not code. Every run since #184 fails in 3–4 s with zero steps on both `ubuntu-latest` and `windows-latest`; GitHub's annotation: the job was not started because recent account payments failed or the spending limit must be raised (last green run #183, 2026-12-06). Owner action: Billing & plans. Windows suite then runs in CI |
| Register 1.2.0 as a supported release | **Done 2026-12-08**: the only delta is one staff-credits string in `system_message.msd` section 1; full operation set; OBB repack accepts either release's OBB and refuses mixed releases |
| Retail test harness | **Done 2026-12-08** (`tests/test_retail.py`): every map's event section and every editable packet round-trip; every opcode named; database tables in bounds; every formation layout and unchanged patch; battle-reference snapshot; no-op build byte-identical; on both releases |
| Oracle harness | **Done 2026-12-08** (`tools/oracle_checks.py`): `ScriptEncount` padding byte, `LoadFormation` on all 1,887 formations, and `LoadMapInfo` encounter areas on all 1,679 maps agree with FFArchitect on both `.so` (each with its own release's data) |
| 23-byte Start battle | **Done 2026-12-08**: oracle-verified padding byte; schema, References scan and story-battle resolution cover all 0x50 packets |
| Decode census and coverage report | **Done 2026-12-08**: `tools/decode_census.py` ran on both releases (identical frontier apart from section 1's size); `tools/coverage_report.py` renders `ffarchitect/games/ffd/coverage.py` with 0 proof problems. Results in ignored `local/` |
| Integer scaling everywhere | **Map zoom and overview done 2026-12-08**: 1×/2×/3× of the native tile, viewport-chunked (`map_surface.py`; world maps open in about 0.4 s at 1×); overview = the game's own minimap (FFOracle `minimap_pixels`) or a layer-0 passage schematic. **Palette, thumbnails, chip-properties and destination previews done the same day**: no fractional or downscaling resize remains for retail art |

### M1 Presentation shell

Status 2026-12-08: started after 0.2.0. Done: status-bar fields (map key, cell,
tile word, event, target and evidence label); F5/F6/F7 layer modes and
Ctrl+1–3 zoom; Windows suite green on 3.11/3.12; RPG Maker layout (palette
docked left), owner-approved from Windows screenshots and now the default
(Classic stays selectable); original-icon toolbar; Output panel; Windows `<<ThemeChanged>>` guard (owner
to confirm). Single-instance non-modal tool windows (Database was
already; Messages, tile properties, reports now). Welcome panel and logged
release detection (first-run setup; no paths stored). Configurable shortcuts.
**M1 closed 2026-12-09 (0.3.0)**: owner approved the layout; the Database tabs need usability polish, carried into M4. The Windows run of
`tools\\run_windows_tests.bat` passed 2026-12-09 (374 tests on 3.11 and 3.12, no
ThemeChanged messages). Windows test runs are done by the owner (`tools\\run_windows_tests.bat`).


Single main window in the RPG Maker 2003/MZ layout:

- Menu bar and an icon toolbar: project, undo/redo, layer mode
  (lower/upper/event), drawing tools, zoom, Database, Resources, Playtest.
  Icons are original; no RPG Maker assets.
- Left dock: tile palette above the map tree. Centre: map. Right or
  bottom dock: inspector and an Output/Diagnostics panel.
- Status bar: map key, cell, tile word, event ID, active target and
  evidence label.
- Configurable RPG Maker-style function-key layer switching and shortcuts.
- Database, formation and animation workspaces become single-instance,
  non-modal windows; no modal dead-ends.
- First-run setup: choose source folder, detect release, explain targets.
- Fix the Windows Tk theme warnings; high-DPI scaling at integer factors.

Gate: all existing tests pass in the shell; new shell tests; owner reviews
screenshots on Windows before the old layout is removed.

### M2 Playtest loop

Status 2026-12-24: test play from a save is done (F9; `test_play.py`): temporary copy of
the edited files, copy of the save, start at the save's place or a chosen tile, version
check, output and stop. FFSeraph loads a loose folder and checks saves itself, so nothing
was needed from it. Open: headless snapshot beside the editor render; a run on Windows.

- Settings for the FFSeraph executable and version check (a handshake is
  requested per case if FFSeraph lacks one).
- **Playtest:** build to a temporary folder, launch FFSeraph at the current
  map and cursor cell, stream its output to the Output panel, stop button.
- **Headless check:** `--snapshot` after N ticks, shown beside the editor
  render with a difference overlay.
- Retail export for both fingerprinted releases.

Gate: reproducible launch and stop on Windows; FFSeraph load failures are
reported, not swallowed; anything FFSeraph lacks (for example loading a
loose build folder) is raised with the owner before work around it.

### M3 Event editor (RPG Maker style)

Status 2026-12-15: started first (owner decision; see
[the assessment](assessment-2026-12-15.md)). Done: display-only structured
◆ listing and the event window (conditions, graphic, trigger, movement and
the command tree in one place). Done 2026-12-24: embedded forms, command
palette (replacement of equal size), find usages. Open: structural editing for
the `ffseraph` target.

- FFD's event header (appearance, trigger, movement, appear conditions)
  shown as an RPG Maker event page with a Conditions panel. The UI does not
  claim multiple pages where FFD has one.
- Indented, coloured command list (◆ style) with If/Else/End, choice and
  jump structure from verified branch operands; collapsible blocks.
- Event-command palette in categorised tabs like RPG Maker 2003. Retail
  mode: compatible in-place replacement only. FFSeraph mode: insert,
  delete and reorder with branch and call relocation.
- Move-route editor for movement and actor ops.
- Common events browser, including the encounter driver (common event 262).
- Find usages across the corpus: done 2026-12-24 for 20 kinds, with switch and
  variable names, sound test and search everything ([guide](finding-things.md)).

Gate: all 88 retail opcodes named; at least 95% of retail packets with an
operand schema; every newly editable op has Oracle evidence; every retail
edit is Corpus-verified.

### M4 Database (RPG Maker 2003 tabs)

| RPG Maker tab | FFD data |
| --- | --- |
| Actors | Characters (`chara_set.dat`) |
| Classes | Jobs, job progression |
| Skills | Magic, abilities, commands |
| Items / Weapons / Armor | Items and equipment, split where fields support it |
| Enemies | Monsters, including body fields, drops and steal |
| Troops | Formations: members, battle script, encounter references, preview with background and party |
| Battle animations | `btlanm_sp.dat` workspace |
| Effects | `btlefc_sp.dat` workspace |
| Tilesets | Chip properties and animation metadata |
| Common events | Common event list (shared with M3) |
| Terms / System | `system_message.msd` names and terms |
| Shops, Encounters | Shop tables; map encounter areas and rates |

Every decoded field is shown with a label and confidence; unknown bytes are
`unknown_NN` with a decode action (W1). Retail writes are length-preserving.

Owner note (2026-12-09): polish the Database tabs for usability.

Gate: per-table Corpus evidence; Oracle evidence for each editable field's
consumer; writes reparse the full table.

### M5 FFSeraph-mode creation

- FFSeraph-target projects: create and resize maps, insert and delete events
  and commands with reference relocation, add database records and messages.
- First vertical slice from the standalone roadmap: two maps, an NPC with a
  gate, one dialogue, one battle, a transition, save and load.
- Retail exports refuse FFSeraph-only content with an explicit report.

Gate: the slice playtests end to end in FFSeraph; any FFSeraph support it
needs has been agreed with the owner per case.

**Reached 2026-12-24** with "The Lamp of Hollowmere", a small game with its own seven maps, heroes, dialogue, two items
and four monsters: a village with an inn and a shop, a cave with random battles, chests and a place to rest, a boss
and an ending. It was made only with FFArchitect's own operations, from a script rather than by hand in the window, over
a copy of the 1.2.0 files with FFOracle's approved Mobile graphics. In FFSeraph 0.3.6 (built from its tag, on Linux) a
script played the finished game from New Game to the end and back to the title, in six parts joined by the game's own
Quick Save, and the screenshots were looked at (Runtime). FFSeraph needed no change; two findings, since then settled, are U18 and U19 in [upstream findings](upstream-findings.md). **Not run:** Windows, a phone,
the original game. The game is not in Git.

### Later

Resource manager (PNG import to native sheets under the integer rule),
audio browser for the OGG banks, runtime debugger hooks (with FFSeraph
agreement), packaging.

## 6. Boundaries

- Original assets, OBBs, `libjniproxy.so`, saves, traces and generated
  builds are never committed; local evidence lives in ignored `local/`.
- FFSmith is never an authority, dependency or reference.
- FFOracle and FFSeraph are changed only with owner approval per case.
- No RPG Maker assets, icons or names are copied; only layout and workflow
  conventions are borrowed.
- Synthetic tests alone never justify a "verified" label.

## 7. Order rationale

1. **P0 first:** new features must not be built on unverified ones, and the
   1.2.0 registration and oracle harness are prerequisites for every gate.
2. **Shell before features:** every later feature lands in the shell;
   building events or database first would mean rehousing their dialogs.
3. **Playtest early:** it is cheap because FFSeraph's flags exist, and it
   makes every later milestone testable end to end.
4. **Events, then database:** the event editor is the largest daily-use gain
   and its opcode coverage directly feeds W1 and W3.
5. **Creation last:** it depends on all of the above plus FFSeraph support.
