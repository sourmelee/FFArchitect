# Contributing to FFArchitect

Thank you for helping improve FFArchitect. This project prioritizes original-data preservation, transparent uncertainty and reproducible evidence.

## Setup and tests

Follow [getting started](docs/getting-started.md). CI uses Python 3.11, Pillow 10.4.0, NumPy 2.0.0 and the FFOracle revision pinned in [the workflow](.github/workflows/ci.yml).

Run the same test entry point as CI:

```sh
python tools/run_ci_tests.py
```

On Linux without a desktop session, use `xvfb-run -a python tools/run_ci_tests.py`. Alternatively, `python -m unittest discover -s tests -v` discovers the suite when FFOracle is configured. GUI tests may skip without a usable display. Check both platforms where possible and report skips/warnings honestly.

## Change checklist

- Read [architecture](docs/architecture.md), [compatibility](docs/compatibility.md), [GUI design](docs/gui-design.md) and current [handoff](HANDOFF.md).
- Keep changes small, reproducible and covered by tests. Preserve unknown bytes, native IDs, source hashes and write boundaries.
- Add synthetic fixtures rather than commercial data. For format work, test malformed/truncated inputs, bounds, stale state, round trips and unchanged bytes.
- For GUI changes, test unapplied draft cancellation, project switching, disabled/inspection-only behavior, undo/redo and cleanup where applicable.
- For builds, verify original inputs are unchanged, output is new, and failed operations do not publish partial results.
- Update the relevant user guide and `CHANGELOG.md` under Unreleased; record actual evidence and open limitations separately.
- Do not claim runtime compatibility from a successful decoder, synthetic test, screenshot or CI result alone.

## Reporting problems

Include FFArchitect version/commit, operating system, Python/Tk versions, FFOracle revision, the source compatibility banner, steps to reproduce, expected/observed behavior and relevant sanitized error text. For map/event bugs, include full bank:pack:map, original event index and block index if relevant. Explain whether the issue is in inspection, draft editing, build or runtime.

Never attach original game assets, OBB/APK files, save files, private local paths, private project documents or full generated builds. Use synthetic reproductions or minimal non-proprietary diagnostic information.

Images in this repository show only this project's own interface. Captures with
graphics, logos or other content of the original games stay in ignored local folders.

## Scope and permissions

The project does not supply game data or authorize redistribution of third-party assets. Do not introduce structural writing or expand the release gate without evidence. Upstream changes in FFOracle, FFSeraph or other projects require their own authorization and review. Prefer focused commits and respect the repository owner's branch/workflow instructions. See the [roadmap](docs/roadmap.md) for current priorities.
