# FFArchitect agent instructions

- Develop FFArchitect only. Inspect FFOracle, FFSeraph, FFDeus and FFLmod read-only; coordinated changes require separate owner approval.
- Android is the only original platform. FFSeraph is the only reconstructed/standalone runtime. Default dual compatibility remains a goal, not a current guarantee. Retain Tkinter.
- Preserve original assets and all supported project formats. Never overwrite original assets, OBBs or personal saves. No commercial assets, saves, captures, full traces, credentials, absolute local paths or generated builds in Git.
- Images in Git show only the editor's own interface; captures with game graphics or logos stay local (owner rule, all repositories, 2026-12-22).
- Keep experimental structural authoring separate from verified production operations. No unrestricted relocation or unsupported release authorization.
- Distinguish structural verification, FFDeus original-engine observations, retail-device tests, FFLmod and FFSeraph observations. Passing process/tests are not passing gameplay checkpoints.
- Prefer small coherent commits, pinned evidence and synthetic fixtures. Verify locally (`tools/run_ci_tests.py`, gated retail suite, oracle checks); hosted CI is not used by owner decision and must not be relied on. Do not claim verification on a platform you did not run.
- Use main for reviewed coherent changes; do not force-push. Preserve interrupted work and check HEAD before writing; milestone branches may stage tests. Ask before merging pull requests or major architecture changes.
- Read HANDOFF.md, docs/compatibility.md and docs/verification.md before changing authoring or verification. Document actual results and blockers after each milestone.

## Current priority (2026-12-24)

Owner decisions of 2026-12-24 are in [the milestone plan](docs/milestone-plan.md); the state and what was not verified are at the top of [HANDOFF.md](HANDOFF.md). Next, in order: editing inside the event window with a command picker; modular split steps 2 and 3 ([docs/modular-split.md](docs/modular-split.md)); find usages, switch and variable names, sound test, search everything; real test play from a save; shop and encounter editors; compare view; structural command editing for FFSeraph builds. FFOracle is the sibling `FFOracle/` checkout (0.49+ for the database schema). Use FFOracle's words where both apps describe the same thing, keep technical detail behind View → Advanced, and ask before the 0.4.0 bump unless the split and all four menu changes pass the tests.

## Earlier priority (2026-12-08)

Read [the milestone plan](docs/milestone-plan.md) first: owner decisions, dual retail/FFSeraph targets, evidence labels and the P0 to M5 order. FFOracle and FFSeraph changes need owner approval per case and are tracked in [upstream findings](docs/upstream-findings.md). Earlier context: [the Codex continuation plan](docs/codex-handoff.md).

Baseline: synthetic suite green on CPython 3.11 and 3.12 (Linux, xvfb);
retail suite (`tests/test_retail.py`) green on the 1.1.9 and 1.2.0 extracts;
ARM oracle checks (`tools/oracle_checks.py`) pass on both libraries. Windows
passed 324 tests on Python 3.11.9 and 3.12.0 (2026-12-08); hosted CI is not used (owner decision 2026-12-08: work locally). CI pins FFOracle 0.43.3 (`61fa5b2`); event layouts need 0.43.14 (`0b06e36`) and are skipped on older checkouts (the workflow pin is not updated: the session token cannot push workflow files).

The owner wants an RPG Maker-like editor and creator: battle formations,
animations, effects, backgrounds and related tools in Database, with coherent
RPG Maker 2003-style navigation and MZ-level polish. Keep FFOracle's pinned
native evidence and FFSeraph's runtime distinct. FFSmith is a discontinued
prototype; never use it as authority, dependency or reference implementation.
Pixel art is shown at integer nearest-neighbour scales only.

Retail writes stay in-place and length-preserving on fingerprinted releases;
structural creation belongs to the FFSeraph target (M5). No native formation
or animation writes yet. Do not silently broaden compatibility or release claims.

## Package layout (2026-12-24)

Shared parts live in `ffarchitect/core/` and must not import a game module or FFOracle. Everything about one game lives in `ffarchitect/games/<game>/`; Final Fantasy Dimensions is `games/ffd/`. Register a game with `ffarchitect.games.register`. Read [docs/modular-split.md](docs/modular-split.md) before moving code between the parts.

## GUI design

Follow the owner-approved decisions in docs/gui-design.md. Prefer names-first selectors, editor-only aliases, traditional RPG Maker layouts and reversible UI changes. Experimental authoring must be visibly restricted. Do not equate cosmetic labels with verified runtime semantics.
