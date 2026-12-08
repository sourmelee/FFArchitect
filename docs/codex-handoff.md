# Codex continuation plan — 2026-12-06

[Documentation home](README.md) · [Graphical database roadmap](graphical-database-roadmap.md) · [Standalone RPG roadmap](standalone-rpg-roadmap.md)

## Read this first

**Superseded 2026-12-08** for priorities by the [milestone plan](milestone-plan.md). The authority boundaries below still apply.

The owner wants development on FFArchitect main, with small coherent commits,
a traditional RPG Maker-inspired editor and battle tools inside Database.
FFOracle is the pinned native evidence authority; FFSeraph is the reconstructed
runtime. Inspect upstream read-only unless separately authorized. FFSmith is a
discontinued prototype, pending a ground-up remake. Do not use it as an authority,
dependency, format reference or implementation source. Existing legacy
FFSmith-named symbols in FFOracle need a provenance audit, not a blanket assumption
that their names establish authority.

Read AGENTS.md, HANDOFF.md, compatibility.md, verification.md and gui-design.md.
Keep original assets and personal saves untouched. No commercial assets, local
paths, private traces, generated builds or saves in commits.

## P0: recover verified development baseline

**Status 2026-12-08:** local Linux baseline restored. 292 tests pass on
CPython 3.11.15 and 3.12 against the pinned FFOracle under xvfb, with no Tk
callback errors. The single pre-existing failure was a stale test. Steps 3
(Windows desktop run) and 5 (hosted CI) remain open; details in HANDOFF.md.

Last confirmed green: CI run [47589398690](https://github.com/sourmelee/FFArchitect/actions/runs/47589398690),
255 tests per platform at the parameterized command-sequence milestone. Later
Quick Behavior and graphical database changes have not been independently tested.
The ordinary hosted CI and a minimal syntax-only workflow
[47643837414](https://github.com/sourmelee/FFArchitect/actions/runs/47643837414)
reported failure, without accessible job logs, steps or artifacts. This suggests
but does not prove a runner/service issue; application regressions may coexist.
Do not reset or discard the new work to make CI green.

1. Inspect HEAD and worktree. Preserve local changes. Use Python 3.11 and
   the pinned dependency revision `ff04415abef8d0cd50208be531abe894d65d6db9`
   of `sourmelee/ffl-ffd-analysis` (FFOracle). Set FFORACLE_DIR to its checkout.
   Install Pillow 10.4.0 and numpy 2.0.0 in the project's environment.
2. Run syntax checks and list test IDs. Then isolate the files below, capture
   actual failures and fix root causes. Run the full suite before declaring green.
3. On Linux, use xvfb-run for real Tk regressions. On Windows, use the normal
   interactive desktop. Do not count Tk-skipped tests as passing GUI coverage.
4. Check callback errors, unexpected modal dialogs, stale UI state and lifecycle.
   Record exact commit, OS, Python version, test counts, failures and skips.
5. If hosted CI remains unavailable, report local verification separately.

PowerShell example (from FFArchitect; set your actual dependency directory):

```powershell
$env:FFORACLE_DIR = "PATH_TO_PINNED_FFORACLE"
python -m pip install Pillow==10.4.0 numpy==2.0.0
python -m compileall -q ffarchitect tests tools
python tools/run_ci_tests.py --list
python tools/run_ci_tests.py --pattern test_behavior_presets.py
python tools/run_ci_tests.py --pattern "test_formation*.py"
python tools/run_ci_tests.py --pattern "test_battle*.py"
python tools/run_ci_tests.py --pattern test_asset_gallery.py
python tools/run_ci_tests.py
```

Linux: use the same commands with the environment variable exported and
prefix test execution with `xvfb-run -a`. The targeted runner retains the
existing callback-aware result, dialog guards and temporary workspace.

Audit candidates (not confirmed failures): Quick Behavior packet fixtures and
protected field schemas; formation offset table boundaries and source freshness;
empty/aliased animation records; preview clipping and texture bindings; grouped
Database cross-navigation; stale window and playback callback handling; actual
system-image filename conventions. `tests/test_project.py` imports a legacy
FFOracle helper named `ffd.android_export.ffsmith_bake._read_msg_bank`; establish
its provenance, then remove any actual dependency on discontinued FFSmith
rather than treating that name as native evidence.

## P1: finish the graphical database

| Area | Current committed scope (post-baseline unverified) | Next acceptance gate |
| --- | --- | --- |
| Formations | Source-sheet thumbnails, fixed/fitted coordinates, drag/numeric temporary drafts, local history, strict in-memory member patch validation | Representative authorized retail record reparse; true battle anchor/pose evidence; no persistent edits yet |
| Animations | Bank/record/key inspector, FFOracle timeline sampling, fixed-origin viewport, per-slot texture binding, ABGR tint, own-character selector | Verify texture/pose/rotation semantics and timers; native model selection and supported rendering |
| Effects | Bank/record/layer/track/key inspection, raw value bytes, shared-axis multi-channel timeline | Sample native channels using FFOracle's model; compare draw operations before full effect rendering |
| Backgrounds / Textures | Searchable paged source-name gallery; illustrative formation background; explicit texture selection | Verify actual naming coverage; integrated gallery/detail panel and native associations only with evidence |
| Database layout | Characters, Equipment, Skills, Battles; contextual formation picker retained | Reduce modal windows, preserve cross-record links and draft close protections |

Prefer a usable, verified vertical slice rather than speculative feature breadth.
Add encounter cross-references, party previews, verified monster poses and effect
playback next. Separate visual inspection from persistent authoring. Do not
equate editor preview coordinates, manual texture assignment or synthetic
fixtures with retail battle presentation.

## P2: controlled authoring and playtest

Only after a verified baseline, native record ownership, source authorization,
reparse, preserved unknown bytes and undo/redo should persistent formation
editing enter copied builds. Apply the same discipline to animation/effect
archives and shared-offset records. Structural creation and arbitrary
relocation require additional evidence and explicit write gates.

Long-term goal: a complete standalone RPG creation pipeline in FFArchitect,
with isolated FFSeraph playtest, original assets, runtime-owned debug protocol,
and reproducible game packaging. Do not use retail commercial assets for
distribution. Existing project and build formats must remain compatible.

## Handoff rule

Each milestone should update HANDOFF.md, CHANGELOG.md and applicable guides,
with measured results and blockers. The first Codex session should restore a
confirmed local baseline, not simply add more unverified features.
