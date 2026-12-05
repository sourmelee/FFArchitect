# FFArchitect handoff

Snapshot: 2026-12-05. Version: **0.1.1** (`ffarchitect/__init__.py`).

## Scope and decisions

FFArchitect is a Python/Tk prototype that consumes an extracted Android asset
folder through a sibling FFOracle checkout, or `FFORACLE_DIR`. FFOracle's
documented contracts and evidence govern original behavior; FFSeraph is the
target runtime. FFSmith's baked formats are not FFSeraph's input contract.
Do not include commercial assets, local projects, save files, or generated
asset copies in the repository.

Current functionality and user instructions are in [README.md](README.md).
Existing tile cells and event X/Y positions can be edited. The Events tab
selects event rectangles without painting; the rectangle and stored actor
offset move together. Scripts, conditions, event counts and databases remain
read-only. Undo/redo is limited to the last 100 individual edits in a
session. The FFSeraph map explorer is event-free. Projects pin edited map
chunks and indexes by hash; builds copy the input, refuse existing
destinations and read back changed chunks. These checks do not prove Android
retail compatibility.

Project format v2 stores event edits by original record index and retains
loading support for v1 tile-only projects. `event_offsets` strictly walks
length-prefixed scripts before patching only header bytes 2 and 3. Source
hashes protect record identity. Position bounds include the stored rectangle
and actor offset; original coordinates can be restored. Coordinates can
influence trigger, wander and story behavior and are not rewritten in scripts.

## Evidence and validation

- FFOracle 0.43.1, commit `ff04415`: `docs/formats/maps.md` and
  `docs/formats/events.md`; map index and engine map parsers in `ffd/maps/`.
- FFSeraph 0.1.307, commit `84abf8f`: `ffseraph_walk` accepts
  `--map GROUP:PACK:ID --explore yes`.
- `python -m unittest discover -s tests -v`: 11 synthetic model/GUI tests
  passed on Windows with Tk. GUI tests skip if no display is available.
- A local Android extract supplied 1,679 map contexts. A map tile edit was
  saved, reopened, built to a copy and rendered in FFSeraph; before/after
  snapshots differed at the edited tile. This is not a retail-device test.
- On the local Android extract, all 1,679 map event-record walks matched
  FFOracle's event headers. Map `0:0:501` event 2 was moved one tile, saved,
  reopened and built; FFOracle reparsed the position and unchanged scripts.
  FFSeraph's dedicated `ffseraph_walk --npc on` fixture rendered visible
  before/after differences. That fixture does not execute retail story.

## Milestones and versioning

Use `ffarchitect/__init__.py` as the canonical semantic version. Record each
logical change under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md). At a
milestone, bump the version, promote the unreleased entries into a dated
section, update the README and this handoff, validate, and make one local
commit with the Copilot co-author trailer. Do not push unless requested.
Record validation and limitations separately from planned work.

## Next milestone

Add a small, explicitly supported set of event property or command edits.
First establish encoding, size/branch constraints and source-preserving
round-trip vectors against FFOracle; reject unsupported edits rather than
reconstructing unknown fields. Prove behavior in FFSeraph where possible,
and keep Android-device compatibility unclaimed until actually tested.
