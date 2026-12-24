# Verification design and FFDeus probe

[Documentation home](README.md) · [Compatibility contract](compatibility.md) · [Projects and builds](projects-and-builds.md)

Snapshot: 2026-12-05.

Android remains the only original platform; FFSeraph remains the standalone
runtime target. FFDeus and FFLmod are research environments, not additional
standalone targets. No device installation or replacement is automated.

## Integrated GUI runner

Use **Verification → Run FFDeus tile regression**. Select the authorized
extracted source and original OBB, FFDeus checkout/interpreter/library/resources,
native graphics and input bridges, the documented first-slot control script,
prepared test-save directory, and a private existing output parent outside
the input directories and repository checkouts. The game must be closed
before copying the prepared saves. **Check setup** verifies the reviewed
library and archive fingerprints, source authorization, clean FFDeus revision,
required raw resources, documented replay fixture and a conservative disk-space
minimum. It does not execute the game or prove the prepared save's state.
The same checks run before every scenario. **Save new profile** stores paths
and timeout in an explicitly chosen new private JSON file; **Load profile**
restores selections without launching anything. Profiles contain local paths;
never share them or commit them. Existing files are not overwritten.
The checkout picker can suggest existing
documented paths but does not choose personal saves.

The runner creates a new isolated project containing only the reviewed tile
change (map 0:0:1, layer 0, cell 66,81, 32 to 0). It builds unchanged and
edited archives, runs the original and both repacks for 1800 frames using
the same scripted clock and input, then invokes the recovered provenance
verifier at frames 1320 and 1550. It uses no active editor-project changes.
Each replay has a user-selected wall-clock timeout. The UI remains responsive;
Stop after current phase is cooperative, not immediate process termination.
Closing the app is blocked while this runner is active.

The private run directory contains the project, OBBs, runtime reports,
captures and logs. Allow sufficient local disk space. The
verification-summary.json (also available via Copy shareable summary) contains
only scoped results and fingerprints, not local paths or raw artifacts.
Share only that summary, after reviewing it. A checkpoint mismatch is fail;
missing evidence, runtime errors and cancellation are blocked. Only two
passing provenance-bound checkpoints award the aggregate original-engine
evidence label. FFSeraph, FFLmod and retail-device results are explicitly not
run; this is not a universal four-backend runner. No local original-engine
execution of this new GUI orchestration was possible during remote development.

## FFDeus adapter

`python -m ffarchitect.ffdeus --help` exposes an isolated wrapper around
FFDeus `tools/boot_probe.py`. It requires an existing FFDeus checkout and its
own Python environment, user-supplied ARM library, OBB and resources, and a
new run directory outside all input directories and the checkout. The run
parent must already exist. For example, from FFArchitect:

```powershell
python -m ffarchitect.ffdeus --python "path\to\ffdeus-python.exe" --checkout "path\to\FFDeus" --library "path\to\libjniproxy.so" --obb "path\to\main.obb" --resources "path\to\resources" --run-dir "path\to\local-runs\run-1" --frames 900 --timeout 600 --capture
```

Add `--native-graphics` for the built graphics bridge. Native-control replay
requires both `--control-script` and `--input-bridge`; alternatively provide
`--touch-script` for raw touches. `--replay-clock` requires a script;
`--battle-trace` additionally requires native controls. `--initial-save-dir`
copies `ffl.bin` and `save.bin` into the run; close the source game first.
The source save is never passed to FFDeus. `--capture-frames 1320 1550`
requires `--capture` and stores local frame captures. `--live-status` enables
local `status.json` and a `stop` file in the run directory: create the latter
to request a normal stop. A stop may end before the requested frame budget.
The wall-clock `--timeout` is distinct from FFDeus's per-call timeout.
Stopping before requested capture frames produces an explicit missing-capture
error. `--graphics stop` is a diagnostic backend, not a headless OpenGL
replacement; the reviewed original engine stopped on its first `glViewport`
call when tested with it.

The adapter records `provenance.json` (`ffarchitect.ffdeus-run/1`) containing
available repository revisions and dirty state, hashes of the executable,
interpreter, adapter, probe, OBB, optional original OBB and build manifest,
replay, bridges, resource files, initial copied saves, execution configuration,
requested captures, process outcome and optional JSON checkpoint expectations.
Use `--original-obb`, `--build-manifest`, `--expectations` and `--scenario-id`
to supply those optional inputs. It rechecks input and original-save hashes
after a successful run. It records local report, log and capture hashes.
Revisions may be null when a Git checkout is unavailable; a dirty revision is
not a complete identity for uncommitted code. A supplied manifest's hash is
recorded, not independently authenticated by the probe itself.

The adapter checks the report's input hashes and frame budget, and retains the report,
probe log, saves and optional captures locally. A zero exit or nonzero frame
count is **not** a verified checkpoint; even an early normal stop can return a
process result. Review frame counts, report and observations. Keep the whole
run directory private. FFDeus executes original ARM64 instructions in a
reconstructed environment; it is not an unmodified retail Android device.
The probe does not itself rebuild OBBs or execute FFSeraph.

## Hosted CI status

Verification is local (owner decision 2026-12-08): run
`python tools/run_ci_tests.py` (with `xvfb-run -a` on headless Linux), the
gated retail suite and the oracle checks. `.github/workflows/ci.yml` still
triggers on push, but GitHub does not start its jobs while the account has no
Actions allowance (runs #184 onwards end in seconds with zero steps: a
billing limit, not a test failure). Those red runs carry no information;
disabling Actions in the repository settings silences them.

**Windows:** `tools\run_windows_tests.bat` (double-click; it runs the suite on
the installed Python 3.11 and 3.12 and writes `local\windows-tests.log`). The tests
open and close hundreds of windows, so on Windows they run on a hidden desktop of
their own (`tools/hidden_desktop.py`): nothing appears on the screen, and closing the
console stops them. `python tools\run_ci_tests.py --show` runs them on the screen.
**Always run the suite with Tk 8.6 too**: Python on Windows has it, while a `uv` Python on
Linux has Tk 9.0, which numbers menu entries differently. 0.4.0 did not start with
Tk 8.6 because of that, and the tests counted the failed windows as "skipped"; with a
display, a Tk error is now a failure.
2026-12-24 on Windows 11 build 26300, run by the owner at `d17d53d`, on the hidden desktop: Python
3.11.9 (Tk 8.6.12, 214 s) and 3.12.0 (Tk 8.6.13, 176 s) each passed 561 tests, 3 skipped (they need
game files or an FFSeraph checkout). These tests use made-up files; nobody has worked through the
windows, sound or test play on Windows with this version.
2026-12-08 on Windows 11 build 26300: Python 3.11.9 and 3.12.0 (Tk 8.6, Pillow
10.4.0, NumPy 2.0.0) each passed 324 tests, 2 skipped (3.12 after the owner
installed NumPy and Pillow). The known `<<ThemeChanged>>` Tk messages after window
destruction still print. Screenshots of the editor on real 1.2.0 maps (Tk
scaling 1.333, 96 DPI) matched the Linux rendering.

## ARM oracle checks

`tools/oracle_checks.py` runs FFOracle's Unicorn harnesses against the user's
own `libjniproxy.so` (`pip install unicorn pyelftools`; nothing is exported):

| Check | Native routine | Result 2026-12-08 (1.1.9 `4c6dec4c…` and 1.2.0 `d344f67e…`) |
| --- | --- | --- |
| `encount-trailing-byte` | `FieldClass::ScriptEncount` | 23-byte retail packet's last byte never read; negative control observable |
| `load-formation` | `BattleClass::LoadFormation` | all 1,887 retail formations: members and battle script equal the bytes at `formation_layout` offsets; none refused |
| `map-areas` | `FieldClass::LoadMapInfo` | all 1,679 maps per release (each library with its own release's data): native encounter set ID, rate and covered cells equal FFArchitect's (signed set ID, inclusive rectangle clamped to the map); 0 failures |
| `event-layouts` | `FieldClass::MoveScript` | every FFOracle operand-layout variant (98), 30 random packets each: bytes marked unread are never loaded, unread or ignored bytes and bits change nothing, every named field is loaded, a control mutation is observable; 98/98 on 1.1.9 and 1.2.0 (2026-12-08, about 40 s per library) |

`--form` and `--source` also take a build: a changed `form.bin` and changed maps passed both checks on
2026-12-24 ([details](shops-encounters-battles.md#what-was-checked)).

These are Oracle evidence for the formation byte model, the Start battle
schema and encounter-area display, not runtime or device verification.
`--start`/`--count` split `map-areas` into chunks (about 100 maps per 18 s).

## Decode census and coverage report

`tools/decode_census.py SOURCE` measures the decode frontier of one extracted
release: opcode/length variants without a full operand schema, database body
bytes not exposed as fields, `system_message` sections that no 6- or 12-slot
layout consumes exactly, formation layouts refused, unresolved story calls and
candidate-bank mismatches. It writes counts, IDs and offsets only (no game
text) to `local/decode-census.{json,md}`.

`tools/coverage_report.py [--census FILE]` renders the feature × target ×
evidence matrix kept in `ffarchitect/games/ffd/coverage.py` (labels from the milestone
plan) to `local/coverage-report.{json,md}`. Every evidence entry cites a test,
an oracle check or a document; the tool and `tests/test_coverage_report.py`
fail when a cited test or check no longer exists, when an offered retail write
lacks Corpus evidence, or when the matrix and the release operation gates
disagree. Synthetic tests alone never make a row "verified".

## OBB build

`architect.py --build-obb` accepts only the documented original OBB
fingerprints (Android 1.1.9 or 1.2.0) and a source folder whose selected
core matches that OBB.
An optional saved project is loaded and built into a private temporary copy;
the builder validates its generated manifest, source and output hashes,
checks the complete copied folder for undeclared changes, and substitutes
only supported changed payloads. Story `.msd` names map to the original
`.dat` entries without conversion. The original source and archive remain
untouched.

FFOracle's `repack_obb` (0.43.3+) keeps the original container layout —
chunks, `FFDL` prefixes, padding, header word and trailing bytes — and moves
only replaced payloads, while an independent range-checked file-table reader
verifies every raw output payload, including unchanged entries. A build with
no changed payloads must reproduce the original OBB byte for byte (checked;
retail: `tests/test_retail.py` with `FFARCHITECT_RETAIL_OBB_119`/`_120`). Unsupported names, duplicate names, compressed entries,
unknown changed files and mismatches fail closed. The new directory is
published without replacement and contains `main.obb`, an OBB report and,
for project builds, the exact source build manifest. The report identifies
hashes and does **not** claim runtime or device verification. Memory use is substantial because FFOracle's
packer and extractor work in memory. The builder does not install an app.

## Bounded tile checkpoint

`architect.py --compare-tile-checkpoint <expectations.json>
--original-capture <image> --unchanged-capture <image> --edited-capture <image>`
compares local captures and prints a versioned JSON result. For the documented
1,800-frame local replay, the expectations in
`scenarios/ffdeus-tile-0-0-1.json` apply to frames 1320 and 1550 on the
observed 960-by-544 render. Replay provenance binds the exact expectation-file
bytes, so all runs must use the same file. Original assets and saves are not
included:

```json
{
  "format": "ffarchitect.tile-checkpoint/1",
  "image_size": [960, 544],
  "allowed_rectangles": [[512, 243, 584, 302], [840, 157, 846, 163]],
  "minimum_changed_pixels": 100,
  "sample": {"position": [545, 270], "edited_rgb": [0, 0, 0]}
}
```

The original and unchanged captures must match exactly; the edited capture
must differ only inside the half-open rectangles, change at least the stated
number of pixels and change the sample to the stated RGB. Exit 0 means these
pixel checks passed; exit 1 means they failed or could not be evaluated. It
does not validate the source, OBB, input replay, runtime or save identities,
and consequently does not automatically award any evidence classification.
The caller must independently retain and verify those identities and FFDeus
reports. Renderer or state differences can invalidate these specific pixel
expectations even when a different setup is correct.

For three runs recorded by the current probe, `--verify-tile-replays`
additionally checks matching provenance, the documented executable and
original OBB fingerprints, a clean identified FFDeus revision, completed
scripted-clock runs, unchanged input hashes, artifact hashes and FFArchitect
OBB build-report bindings before applying the pixel comparison. Run
`python architect.py --help` for the required run, report and frame options.
It emits `ffarchitect.tile-result/1`, with `pass`, `fail`, or `blocked`
status; only a pass records `ffdeus_original_engine_verified`. This verifies
the specified capture checkpoint, not an entire game or the precise semantic
meaning of every changed pixel. Reports are local records, not signed proof
against malicious alteration.

## Scenario and result contract (design only)

The following `ffarchitect.scenario/1` and `ffarchitect.result/1` contracts
are proposals, not implemented interchange parsers or claims of supported
backend automation. Values absent or unavailable must be `null`, never
invented. Paths and references are local, relative to a private evidence
directory, not published assets. A future validator must reject traversal and
unexpected schema versions. Binary proprietary data stays outside records.

Scenario fields:

| Field | Meaning |
|---|---|
| `schema`, `id` | `ffarchitect.scenario/1`; stable test identifier |
| `source` | Android version and executable/asset SHA-256 identities, each nullable |
| `build_manifest` | Local manifest reference and SHA-256, or null for unchanged assets |
| `initial_state` | Initial save hashes and semantic setup, or explicit nulls |
| `input` | Replay format, local reference and SHA-256, or manual instructions |
| `checkpoints` | Ordered unique IDs with expected observable or semantic state and comparison rules |
| `environments` | Required backend identities and known expected differences |

Result fields:

| Field | Meaning |
|---|---|
| `schema`, `scenario_id`, `checkpoint_id` | `ffarchitect.result/1` and scenario/checkpoint identities |
| `backend`, `runtime_revision`, `android_version` | `retail_android`, `ffdeus`, `fflmod_android`, or `ffseraph`; revision and version may be null |
| `executable_sha256`, `original_assets`, `modified_assets` | Applicable executable and per-asset/container hashes; explicitly null when unknown |
| `build_manifest`, `initial_state`, `input` | Actual local references and hashes, including nulls when unavailable |
| `expected`, `observed` | Expected and observed gameplay/semantic state, including the comparison method |
| `trace_refs`, `capture_refs` | Private local references, not embedded trace or image contents |
| `status`, `reason`, `environment_differences` | `pass`, `fail`, or `blocked`; reason and differences must explain missing evidence |
| `evidence` | Independently supported classifications from the list below |

Results compare equivalent *observable* behavior and semantic state, not
identical internal representations. One result concerns one checkpoint in one
backend; cross-backend comparison links results with the same scenario and
checkpoint and matching, documented setup. A pass requires an actual
observation satisfying the checkpoint, not a successful process or structural
round-trip. Unavailable execution, observation, or a required identity yields
`blocked`, not a pass.

Evidence classifications are separate: `structurally_verified`,
`ffdeus_original_engine_verified`, `fflmod_environment_verified`,
`unmodified_retail_android_verified`, `ffseraph_verified`, and
`differentially_verified`. Differential verification requires independently
observed equivalent checkpoints from the named environments with a documented
comparison; it does not imply retail-device verification. Labels apply only to
the recorded test and asset identities, not the whole game.

Only the bounded FFDeus probe and tile-specific replay verifier are implemented;
the common four-backend scenario/result contract remains a design. Retail Android and FFLmod need
authorized, manually controlled device/emulator execution and observation;
FFSeraph has native gameplay replay and checkpoint facilities, but needs an
FFArchitect-side adapter and equivalent cross-runtime inputs and initial
state; its separate map explorer is event-free. No universal scenario runner,
automatic comparison, device tooling or structural event insertion is implemented.

## FFLmod reference

The inspected `sourmelee/ffl_mod` fork at
`5c0b09fe96c198a24bfb78cba5005052bfdf3ddf` targets the Japanese Android
1.2.0/code 120 release, not the international 1.1.9 application (HIGH:
`README.md` and packaging code). It modifies the application/runtime while
using the original OBB; challenge-dungeon restoration includes runtime
event replacement/insertion rather than a general event serializer (HIGH:
`src/fflmod.c`). It also changes jobs, characters and combat, offers input and
save import/export, and has packaging and localization work. These features
can confound any verification. A minimal configuration with unrelated changes
disabled has not been established, and FFLmod outcomes are not unmodified
retail evidence.

FFLmod's own code is MIT licensed, but its README explicitly excludes
original-game fragments in `*_tab.h` from that license. Do not copy those
fragments or unverified localization assets. Its installation workflow
replaces the retail application and needs explicit user action; FFArchitect
does not perform it. Purchase verification remains the user's responsibility.

No upstream change is currently required merely to run the tested FFDeus
probe or rebuild the matched OBB. Any proposed upstream changes need separate
authorization.
