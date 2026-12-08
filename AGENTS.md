# FFArchitect agent instructions

- Develop FFArchitect only. Inspect FFOracle, FFSeraph, FFDeus and FFLmod read-only; coordinated changes require separate owner approval.
- Android is the only original platform. FFSeraph is the only reconstructed/standalone runtime. Default dual compatibility remains a goal, not a current guarantee. Retain Tkinter.
- Preserve original assets and all supported project formats. Never overwrite original assets, OBBs or personal saves. No commercial assets, saves, captures, full traces, credentials, absolute local paths or generated builds in Git.
- Keep experimental structural authoring separate from verified production operations. No unrestricted relocation or unsupported release authorization.
- Distinguish structural verification, FFDeus original-engine observations, retail-device tests, FFLmod and FFSeraph observations. Passing process/tests are not passing gameplay checkpoints.
- Prefer small coherent commits, pinned evidence and synthetic fixtures. Run Windows/Linux CI; do not claim local runtime verification when unavailable.
- Use main for reviewed coherent changes; do not force-push. Preserve interrupted work and check HEAD before writing; milestone branches may stage tests. Ask before merging pull requests or major architecture changes.
- Read HANDOFF.md, docs/compatibility.md and docs/verification.md before changing authoring or verification. Document actual results and blockers after each milestone.

## Current priority (2026-12-08)

Read [the milestone plan](docs/milestone-plan.md) first: owner decisions, dual retail/FFSeraph targets, evidence labels and the P0 to M5 order. FFOracle and FFSeraph changes need owner approval per case. Earlier context: [the Codex continuation plan](docs/codex-handoff.md). Restore a
verified local baseline before expanding unverified native editors. Hosted
CI has reported failure with missing logs, step summaries and artifacts,
including the independent syntax-only workflow. Do not assume infrastructure
is the only cause. Last hosted baseline: 255 tests on each platform
(run 47589398690). Local Linux baseline 2026-12-08: 292 tests green on
CPython 3.11 and 3.12 under xvfb (see HANDOFF.md); Windows and hosted CI
remain unverified.

The owner wants battle formations, animations, effects, backgrounds and
related tools in Database, with coherent RPG Maker-inspired navigation.
Keep FFOracle's pinned native evidence and FFSeraph's runtime distinct.
FFSmith is a discontinued prototype pending a ground-up remake; never use
it as authority, dependency or reference implementation. Audit any legacy
FFSmith-named helpers in FFOracle without assuming their equivalence to the
discontinued project; replace unsupported reliance using verified evidence.

Current milestone: read-only graphical database tools, temporary formation
drafts and in-memory validation, multi-channel effect timeline, targeted
test runner. No native formation or animation writes, no upstream edits.
Original-engine verification and integrated FFSeraph playtest remain
long-term gates; do not silently broaden compatibility or release claims.

## GUI design

Follow the owner-approved decisions in docs/gui-design.md. Prefer names-first selectors, editor-only aliases, traditional RPG Maker layouts and reversible UI changes. Experimental authoring must be visibly restricted. Do not equate cosmetic labels with verified runtime semantics.
