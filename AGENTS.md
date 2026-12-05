# FFArchitect agent instructions

- Develop FFArchitect only. Inspect FFOracle, FFSeraph, FFDeus and FFLmod read-only; coordinated changes require separate owner approval.
- Android is the only original platform. FFSeraph is the only reconstructed/standalone runtime. Default dual compatibility remains a goal, not a current guarantee. Retain Tkinter.
- Preserve original assets and all supported project formats. Never overwrite original assets, OBBs or personal saves. No commercial assets, saves, captures, full traces, credentials, absolute local paths or generated builds in Git.
- Keep experimental structural authoring separate from verified production operations. No unrestricted relocation or unsupported release authorization.
- Distinguish structural verification, FFDeus original-engine observations, retail-device tests, FFLmod and FFSeraph observations. Passing process/tests are not passing gameplay checkpoints.
- Prefer small coherent commits, pinned evidence and synthetic fixtures. Run Windows/Linux CI; do not claim local runtime verification when unavailable.
- Use main for reviewed coherent changes; do not force-push. Preserve interrupted work and check HEAD before writing; milestone branches may stage tests. Ask before merging pull requests or major architecture changes.
- Read HANDOFF.md, docs/compatibility.md and docs/verification.md before changing authoring or verification. Document actual results and blockers after each milestone.

## Current priority

Integrate the automated verification runner into the existing GUI. Reuse the
OBB builder, probe and replay verifier; avoid duplicating format research.
The first supported regression is the reviewed three-run tile scenario.
Keep local artifacts private; export only a minimal summary with explicit
scope and statuses. Subsequent tasks: other edit-category scenarios, FFSeraph
adapter, structural message/event authoring, then first complete authored
quest with original-engine and FFSeraph evidence (v0.2.0).

## GUI design

Follow the owner-approved decisions in docs/gui-design.md. Prefer names-first selectors, editor-only aliases, traditional RPG Maker layouts and reversible UI changes. Experimental authoring must be visibly restricted. Do not equate cosmetic labels with verified runtime semantics.
