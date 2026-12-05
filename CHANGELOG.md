# Changelog

All notable changes are recorded using Keep a Changelog categories.

## [Unreleased]

## [0.1.1] - 2026-12-05

### Added

- Select existing map events and move their trigger rectangles and actor
  spawn positions, while preserving their scripts and other event bytes.
- Add event overlays and bounded undo/redo for tile and event-position edits.

### Changed

- Save projects in version 2 while retaining version 1 project loading, and
  verify edited map chunks after writing the copied asset folder.

## [0.1.0] - 2026-12-05

### Added

- Initial Android map browser and tile-painting prototype, with source-bound
  project saves, separate copied-folder builds and FFSeraph map preview.
- Read-only event and game-data inspectors using FFOracle's decoders.
- Synthetic project round-trip, source-integrity and build-safety tests.
