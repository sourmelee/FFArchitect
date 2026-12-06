# Sharing tooling across the Final Fantasy Dimensions ecosystem

[Documentation home](README.md) · [Architecture](architecture.md) · [Roadmap](roadmap.md)

This is a proposed integration plan, not a claim that FFOracle or FFSeraph already contains these FFArchitect features. Upstream changes require separate authorization and review.

## Responsibilities

- **FFOracle:** authoritative native-format decoding, evidence-backed behavioral models, normalized read-only inspection results and reusable research fixtures.
- **FFArchitect:** visual authoring, editing policies, local libraries, source-bound project state, transactional edits, drafts and undo/redo.
- **FFSeraph:** reconstructed runtime, native rendering and execution, runtime diagnostics and gameplay verification.

FFSmith is a discontinued prototype pending a ground-up remake. Do not use it as an authority, reference implementation, dependency or native build contract.

Keep the dependency direction one-way: the authoring application can consume FFOracle models and compare results with FFSeraph, but the runtime should not require Tkinter, Python editor state, or an installed FFArchitect. Avoid copying native format decoders into the editor.

## Reuse candidates

| Capability | Candidate home | Integration boundary |
| --- | --- | --- |
| Native chip animation, layer attributes and passage decoding | FFOracle | Extract pure read-only models only where not already supplied by Oracle; compare against existing models first |
| Event branch/call reference census | FFOracle | Explicit encoded references; unknown edges remain unresolved |
| Composite tile thumbnails | FFOracle inspection tooling | Accept decoded atlases and tile words; no authoring dependency |
| Collision and terrain visualization | FFSeraph debug tooling | Use actual runtime state for actor/motor/event rules; compare map-only results as a subset |
| Event inspection and tracing | FFSeraph debug tooling | Runtime packet/block identities and traces, not a static graph presented as execution |
| Command templates and structure presets | FFArchitect | Optional versioned interchange for inspection/test tooling, not a runtime asset format |
| Verification scenarios | Shared evidence contract | Record source and revision hashes, inputs, checkpoints and expected/observed results; keep commercial assets private |

## Proposed sequence

1. Inventory matching implementations and their provenance in the three repositories. Establish what already exists and where behavior differs.
2. Select one read-only model with synthetic tests and no GUI dependencies. Move or adapt it in the appropriate authoritative repository, preserving old interfaces until downstream consumers migrate.
3. Define versioned, bounded, language-neutral fixtures for C++/Python comparisons. Include explicit unknown fields, native IDs, units, invalid input and expected output. Do not silently substitute editor IDs for runtime references.
4. Pin the verified upstream revision in FFArchitect and run existing Windows/Linux tests; run each upstream project's own tests independently.
5. Compare against FFSeraph runtime traces and scoped original-engine evidence when available. Promote behavioral claims only for the tested cases.

## Important boundaries

FFArchitect's approximate clock, static thumbnails, map-only passage and explicit branch graphs are useful inspection tools, not replacements for runtime execution. Structure collections contain map-specific fingerprints and native tile indices; loading one into an inspection tool must not grant write authorization or imply compatibility with another map. Keep source authorization, transactions and local library persistence in the editor.

Prioritize shared evidence and models before shared UI. This document proposes future work only; no upstream code changes are included.
