# Long-term milestone: a standalone RPG creation pipeline

[Documentation home](README.md) · [Roadmap](roadmap.md) · [Ecosystem reuse](ecosystem-reuse.md)

This is a proposed long-term goal, not a supported current workflow. Milestone M5 of the [milestone plan](milestone-plan.md) is its first concrete step. Preserve
the original Final Fantasy Dimensions faithfully while establishing a separate
authoring and runtime contract for original, independently distributable games.

## Milestones and acceptance gates

| Milestone | Required outcome | Acceptance gate |
| --- | --- | --- |
| 1. Authoring foundation | Maps, fixed-layout commands, reusable structures and behavior presets | Atomic edits, stable project identity, Windows/Linux regression tests |
| 2. Structural authoring | Create/resize maps; insert/delete events and packets; relocate references | Lossless unchanged round-trip, explicit reference handling, negative tests, native reparse and execution evidence |
| 3. Integrated playtest | Launch an isolated FFSeraph session from chosen map, spawn and party | Source-safe staging, runtime version handshake, reproducible launch and stop, structured failure reporting |
| 4. Runtime debugger | Inspect event/block, actor state, switches, variables, inventory and collision | Runtime-owned read-only protocol, stable IDs, trace comparison; controlled mutation only with explicit authorization |
| 5. Original game project | Custom assets, maps, dialogue, databases, progression and battle data | Validated independent project schema, asset provenance, missing-reference checks, no retail assets required for test project |
| 6. Build and packaging | Reproducible game bundles with original assets | Deterministic manifest, verified runtime compatibility, clean-machine smoke tests, documented platform support |

## Proposed project and runtime boundary

FFArchitect owns project authoring, validation, undo history and build
orchestration. FFOracle supplies authoritative native decoding/evidence.
FFSeraph owns gameplay and any future playtest/debug protocol.
FFSmith is a discontinued prototype, slated for a future ground-up remake.
It is not a format authority, reference implementation, supported dependency,
or source of build/runtime contracts. Do not rely on its models or outputs.
FFTrainman and other preservation targets remain separate unless their
interfaces are explicitly supported.

The first vertical slice should be a tiny original test game: two maps,
a gate and an NPC, one interaction and one battle, a transition, save/load
and return to the title. Use original or redistributable assets. Prove each
step from editor to runtime before expanding scope.

## Constraints

- Keep retail preservation and original-game authoring separate.
- Never package commercial assets or private source data in a distributed game.
- Do not claim runtime support from synthetic editor tests alone.
- No arbitrary command insertion, reference relocation or executable game
  packaging until the relevant serialization and runtime evidence exists.
- Upstream implementation and platform support require separate review.
- Prioritize an isolated playtest launcher and reproducible evidence over
  speculative extensions to the game format.

Success means an author can create, validate, playtest, debug and package
an original RPG without manually editing native bytes. The current editor
is a foundation for that goal, not yet a standalone game maker.
