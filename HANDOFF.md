# FFArchitect handoff

Snapshot: 2026-12-05. Version: **0.1.0** (`ffarchitect/__init__.py`).

## Scope and decisions

FFArchitect is a Python/Tk prototype that consumes an extracted Android asset
folder through a sibling FFOracle checkout, or `FFORACLE_DIR`. FFOracle's
documented contracts and evidence govern original behavior; FFSeraph is the
target runtime. FFSmith's baked formats are not FFSeraph's input contract.
Do not include commercial assets, local projects, save files, or generated
asset copies in the repository.

Current functionality and user instructions are in [README.md](README.md).
Only existing tile cells can be edited. Events and databases are read-only;
the FFSeraph map explorer is event-free. Projects pin edited map chunks and
indexes by hash; builds copy the input and refuse existing destinations.
These checks do not prove Android retail compatibility.

## Evidence and validation

- FFOracle 0.43.1, commit `ff04415`: `docs/formats/maps.md` and
  `docs/formats/events.md`; map index and engine map parsers in `ffd/maps/`.
- FFSeraph 0.1.307, commit `84abf8f`: `ffseraph_walk` accepts
  `--map GROUP:PACK:ID --explore yes`.
- `python -m unittest discover -s tests -v`: six synthetic tests passed.
- A local Android extract supplied 1,679 map contexts. A map tile edit was
  saved, reopened, built to a copy and rendered in FFSeraph; before/after
  snapshots differed at the edited tile. This is not a retail-device test.

## Milestones and versioning

Use `ffarchitect/__init__.py` as the canonical semantic version. Record each
logical change under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md). At a
milestone, bump the version, promote the unreleased entries into a dated
section, update the README and this handoff, validate, and make one local
commit with the Copilot co-author trailer. Do not push unless requested.
Record validation and limitations separately from planned work.

## Next milestone

Add narrowly scoped event-position editing while preserving unknown event
bytes and scripts, with synthetic and independently parsed retail round trips.
Expose the event trigger rectangle and warn that moving it can alter story
logic and NPC spawn/wander behavior. Do not claim Android-device validation.
