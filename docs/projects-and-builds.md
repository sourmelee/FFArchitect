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
3. To inspect the result, select **Preview in FFSeraph** and locate a built
   `ffseraph_walk.exe`. This is a map explorer, not the running story or a
   validation of event behavior; it does not display event actors.

Existing projects in formats 1–9 remain readable. Unannotated saves use project format 10; projects with annotations use format 11. Older FFArchitect versions may not open newer files. Changing source map, index or database bytes invalidates affected edits. Start a new project against a different source rather than forcing old edits onto it.

Unapplied command, database, event property, position, trigger and message drafts block save/build where supported. Apply or discard them before proceeding. Undo history is session-local (up to 100 operations), not a persistent version history.

## FFSeraph playtests

- **Verification → Playtest selected map** opens the selected map at
  the last tile you pointed to on that map. The original spawn is used
  when no tile was pointed to. Select `ffseraph_walk.exe` the first time.
  Unchanged projects use the extracted folder. For applied project edits,
  use **Build folder** first. The map explorer runs without story events.
- **Database → Formations → Playtest** runs the selected bank and formation
  through `ffseraph_battle_sweep.exe`. Select the FFSeraph reports folder
  containing `debug-party-prepared-122.ffs` and the Android extract used
  by that anchor. If the editor uses a separate extract, the editor
  compares formation, battle-script and boot-data files before launch.
  The sweep checks the anchor's asset identity and uses its pinned Debug
  party. Temporary formation drafts cannot be tested through this
  entry point.

The Output panel shows diagnostics and the new local run directory.
**Verification → Stop FFSeraph playtest** stops the process the editor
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

The structural pack research API is separate from regular editing. It does not authorize creation, deletion or relocation of maps, events or commands.

