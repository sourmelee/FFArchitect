# Verification design and FFDeus probe

Snapshot: 2026-12-05.

Android remains the only original platform; FFSeraph remains the standalone
runtime target. FFDeus and FFLmod are research environments, not additional
standalone targets. No device installation or replacement is automated.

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

The adapter records the library, OBB and copied initial-save SHA-256 values,
checks the report's input hashes and frame budget, and retains the report,
probe log, saves and optional captures locally. A zero exit or nonzero frame
count is **not** a verified checkpoint; even an early normal stop can return a
process result. Review frame counts, report and observations. Keep the whole
run directory private. FFDeus executes original ARM64 instructions in a
reconstructed environment; it is not an unmodified retail Android device.
This wrapper does not rebuild OBBs or execute FFSeraph.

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

Only the bounded FFDeus probe is implemented. Retail Android and FFLmod need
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

FFOracle's `dict_to_obb` can rebuild a raw OBB locally; this is a research
operation, not an FFArchitect deployment feature. A safe productized workflow
still needs validated original and changed-file hashes, manifest binding,
strict output isolation and preservation of all unrelated raw payloads.
No upstream change is currently required merely to run the tested FFDeus
probe. Any proposed upstream changes need separate authorization.
