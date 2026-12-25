# Projects, builds and verification

[Documentation home](README.md) · [Getting started](getting-started.md) · [Compatibility contract](compatibility.md)

## Source safety

Original assets are inputs, not an editing destination. A project stores local source identity and edits separately. A build creates a new copy, validates provenance and patches the copy. Save files, reports, original OBBs, private path profiles and extracted assets should remain outside the repository. Do not distribute proprietary assets.

The reviewed core is associated with Android 1.1.9/code 119; the 103-file gate is not proof of executable identity or device behavior. A separately matched character database enables its supported fields. Other collections can be inspected and existing project changes saved, but cannot be built or edited unless the operation is authorized. See [the evidence](compatibility.md).

## Save, build and preview

1. **Save project** outside the source folder. The project records the local
   source path and hashes, not the original game data. Keep it private if
   its path or your changes are sensitive. Use File > Save project as to
   create another project file. An asterisk in the title means unsaved edits.
2. **Build folder** asks for a new, non-existing folder beside an existing
   parent. It copies the source, checks edited map, index and database hashes, and
   patches and rereads the copy. Existing output folders are never overwritten.
   For an authorized source, each output includes
   `ffarchitect-compatibility.json`: changed-file hashes and sizes plus scoped
   diagnostics for all indexed maps, not a declaration of retail or FFSeraph
   compatibility. If any indexed map cannot be inspected, the build fails.
   Its `target` is `retail`, or `ffseraph` when the project has changes that make a file longer or
   shorter ([which ones](shops-encounters-battles.md#which-changes-the-original-game-can-have)); a
   `main.obb` is not built from such a project.
3. To walk around in the result without events, select **Game → Walk the selected map in FFSeraph** and locate a built
   `ffseraph_walk.exe`. This is a map explorer, not the running story or a
   validation of event behavior; it does not display event actors.

Existing projects in formats 1–9 remain readable. Unannotated saves use project format 10; projects with annotations use format 11, projects with changed encounters or battles format 12, projects with inserted, deleted or moved commands format 13, projects with new or deleted events format 14, projects with new messages format 15, projects with new maps or changed map sizes or properties format 16, projects with names or new records of the database format 17, projects with tile marks format 18, projects that have been made a [game file](making-a-game.md#give-the-game-to-others) or have [their own pictures, sounds or tile properties](pictures-and-sounds.md) format 19, projects with changed [behaviours of monsters](battle-behaviours.md) or new battle texts format 20. The folder with your pictures and sounds is not part of the project file: move or copy both. Older FFArchitect versions may not open newer files. Changing source map, index or database bytes invalidates affected edits. Start a new project against a different source rather than forcing old edits onto it.

Unapplied command, database, event property, position, trigger and message drafts block save/build where supported. Apply or discard them before proceeding. Undo history is session-local (up to 100 operations), not a persistent version history.

## Test play

**Game → Test play...** (F9, or **Test play** in the toolbar) starts the FFSeraph game with your
applied edits: events, party, menus and battles all run. No build is needed first.

1. **Game:** choose `ffseraph_desktop` (FFSeraph `build/sdl/Release`) or `FFSeraphGame` of FFSeraph 0.3 or later.
   The build of an `FFSeraph` checkout beside FFArchitect is found by itself.
2. **Save:** choose an FFSeraph game file (`save-1.ffsave` and so on). The line below it names the party, chapter,
   place and play time. A suspended session (made in a battle or scene) cannot be used; save normally first.
3. **Start** from New Game (the title screen, without saves; no save has to be chosen), where the save was made, or
   on the selected map. Point at a tile and press F9 to start there, or use
   X / Y or **Choose on map...**. Layer and facing can be set too.

What happens to your files:

- The save, the opened folder and the player's settings are only read. The test uses a copy of the save, changed to
  name the tested files (FFSeraph refuses a save made with other game data) and, for a start on the map, the place.
- Edits are written into a temporary copy of the opened folder. The first test copies everything; later tests only
  rewrite changed files. The copy is deleted when the project or FFArchitect closes. It is not a build.
- A save of a game from FFSeraph's library (`library/<game>/saves`) can start a test like any other. Once the project has been made a game
  file, a test shows the name or picture of your game, from New Game and (FFSeraph newer than 0.3.7) from a save.
- Saves, settings, screenshots and reports made while testing stay in the test's own temporary folder, which the
  Output panel names. They never reach your own saves.

Limits:

- The party, items and switches are the save's. An event that appears only later in the story needs a save from then.
- On a map of another chapter the story moves to that chapter, as the game itself does it, but the switches stay the
  save's. Events can then differ from normal play.
- A blocked tile is accepted; the party can get stuck there.
- FFSeraph is a new engine. A test shows how it plays the edit, not how the Android game does.

**Game → Stop FFSeraph** ends the running test. When FFSeraph stops at something it cannot do yet, the Output panel
says where its report is.

## Other FFSeraph previews

- **Game → Walk the selected map in FFSeraph (no events)...** opens the selected map at
  the last tile you pointed to on that map. The original spawn is used
  when no tile was pointed to. Select `ffseraph_walk.exe` the first time.
  Unchanged projects use the extracted folder. For applied project edits,
  use **Build folder** first. The map explorer runs without story events.
- **Tools → Battles → Check in FFSeraph...** (with **View → Advanced**) runs an unchanged battle
  through `ffseraph_battle_sweep.exe`. Select the FFSeraph reports folder
  containing `debug-party-prepared-122.ffs` and the Android extract used
  by that anchor. If the editor uses a separate extract, the editor
  compares formation, battle-script and boot-data files before launch.
  The sweep checks the anchor's asset identity and uses its pinned Debug
  party. Changed battles are tried with test play.

The Output panel shows diagnostics and the new local run directory.
**Game → Stop FFSeraph** stops the process the editor
launched. A formation result distinguishes departure from battle mode,
an explicit stop, and reaching the frame cap.

## Reference census

```sh
python architect.py --reference-census "path/to/extracted-assets"
```

This read-only JSON report identifies the indexed map snapshot and FFOracle version and counts selected encoded branch and call operands. It is not complete control flow, runtime execution or a relocation-safety proof.

## Repack a matched OBB

```sh
python architect.py --build-obb "path/to/original.obb" --source "path/to/extracted-assets" --destination "path/to/new-output" --project "path/to/project.ffarchitect"
```

Omit `--project` for an unchanged repack. The destination must be new. Output includes `main.obb` and local reports, not an Android installer. Keep them private. Repacking is limited to the exact reviewed original. See [verification](verification.md).

## Verification runner

Open **Verification → Run FFDeus tile regression** to reproduce the documented
1.1.9-associated tile experiment from an independent test project. Supply the
matched assets, original archive, prepared FFDeus environment, first-slot
control replay and copied test saves. Choose a private output parent outside
the input directories and checkouts. Use **Check setup** before running, or save
and reload a private path profile for subsequent sessions. The runner builds and verifies the
unchanged and edited OBBs, executes three bounded replays and checks frames
1320 and 1550. A pass concerns this specific original-engine experiment only.
The shareable summary excludes local paths and raw artifacts. See
[verification details](verification.md).

## Interpreting evidence

| Check | What it establishes | What it does not establish |
| --- | --- | --- |
| Matching core fingerprints | Identity of the selected bytes | Full release or executable identity |
| Copied build / reparse | Expected encoded changes in the output | Successful gameplay |
| FFSeraph walk preview | Map rendering in an event-free explorer | Event or story execution |
| Bounded FFDeus checkpoint | Specific reproduced original-engine experiment | All edits or device compatibility |
| CI | Automated model and GUI regressions for a pinned code snapshot | Retail visual fidelity or full-story compatibility |

The structural pack research API is separate from regular editing. It does not authorize creation, deletion or relocation of maps or events.

