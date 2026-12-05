# FFArchitect handoff

Snapshot: 2026-12-05. Version: **0.1.6** (`ffarchitect/__init__.py`).

## Scope and decisions

FFArchitect is a Python/Tk prototype that consumes an extracted Android asset
folder through a sibling FFOracle checkout, or `FFORACLE_DIR`. FFOracle's
documented contracts and evidence govern original behavior; FFSeraph is the
target runtime. FFSmith's baked formats are not FFSeraph's input contract.
Do not include commercial assets, local projects, save files, or generated
asset copies in the repository.

Current functionality and user instructions are in [README.md](README.md).
Map labels use the signed big-endian header name ID at chunk +6 and English
`MapName` records from the user's `system_message` (HIGH, FFOracle
`ffd/field/map_header.py` and `ffd/text/system_message.py`); ID 0, missing or
empty names are shown as unnamed, not guessed. Event op 0x02 can change the
displayed name at runtime. Map identity remains bank:pack:map. The database
window has seven independently searchable, lazy-loaded category tabs, human
readable and JSON fields and available FFOracle record links. Character names
come from `Character` localization by ID with source-name fallback. All
database inspection remains read-only.
Graphics previews use the user's extracted assets via FFOracle `AssetSource`.
Character events (type 0) use header image/variant and a representative
`field_anm.dat` frame; map overlays use the stored spawn position with
approximate bottom-centre anchoring, not runtime appearance, movement,
visibility or effects. Missing/unsupported animation falls back to a sheet
in details, not the map overlay. Non-character events are not assigned
imaginary graphics. Character database records use f186/f187/f188; items use
FFOracle `ICONTBL` and `sysanm` record 0; jobs show their variant-0 model
sheet and monsters show their model/variant sheet (model >=512 selects
`fldchr`). References: `ffd/field/map_load.py`, `ffd/characters/parser.py`,
`ffd/menus/draw.py`, `ffd/ports/battle_ui.py`, `ffd/monsters/parser.py` and
FFSeraph `field_actors.cpp`. Preview selection and anchoring are approximate
(MEDIUM); original asset identifiers and item icon mapping are HIGH.
Existing tile cells, event X/Y positions and start triggers can be edited.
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
its older summary near the top. Scripts, appearance conditions, event counts
and databases remain read-only. Undo/redo is limited to the last 100
actions in a session. The FFSeraph map explorer is event-free.
Projects pin edited map chunks and indexes by hash; builds copy the input,
refuse existing destinations and read back changed chunks. These checks do
not prove Android retail compatibility.

Project format v3 adds trigger edits by original record index and retains
loading support for v1 and v2 projects. `event_offsets` strictly walks
length-prefixed scripts before patching only header bytes 2 and 3 (position)
or 8 (trigger). Source hashes protect record identity. Position bounds include
the stored rectangle and actor offset; original coordinates and unrecognized
original triggers can be restored. Edits can influence trigger, wander and
story behavior and are not rewritten in scripts.

## Evidence and validation

- FFOracle 0.43.1, commit `ff04415`: `docs/formats/maps.md` and
  `docs/formats/events.md`; map index and engine map parsers in `ffd/maps/`.
- FFSeraph 0.1.307, commit `84abf8f`: `ffseraph_walk` accepts
  `--map GROUP:PACK:ID --explore yes`.
- `python -m unittest discover -s tests -v`: 35 synthetic model/GUI tests
  passed on Windows with Tk. GUI tests skip if no display is available.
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
section, update the README and this handoff, validate, and make one local
commit with the Copilot co-author trailer. Do not push unless requested.
Record validation and limitations separately from planned work.

## Next milestone

Choose the next priority from the possible directions in the README. For
event command edits, first establish encoding, size/branch constraints and
source-preserving round-trip vectors against FFOracle; reject unsupported
edits rather than reconstructing unknown fields. Prove behavior in FFSeraph
where possible, and keep Android-device compatibility unclaimed until tested.
