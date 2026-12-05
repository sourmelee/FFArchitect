# FFArchitect

Experimental editor for a user's extracted Final Fantasy Dimensions Android
asset folder, built on [FFOracle](https://github.com/sourmelee/ffl-ffd-analysis)
and intended for use with [FFSeraph](https://github.com/sourmelee/ffseraph).
Version **0.1.1**. See [CHANGELOG](CHANGELOG.md) and [handoff](HANDOFF.md).

## Prototype scope

- Browse indexed Android map contexts by `story bank:pack:map`, view both
  tileset slots, select a layer and paint existing tile cells.
- Inspect and move existing field events. Inspect character, job, item,
  magic, ability, command and monster records **read-only**.
- Undo and redo up to 100 tile or event edits in the current session.
- Save a source-bound `.ffarchitect` project and build a separate copy of the
  extracted folder with fixed-size tile and event-position edits. Original
  files are not changed.
- Open a built map in FFSeraph's **event-free** `ffseraph_walk` explorer.

This is not yet a full RPG Maker-style editor. Event commands and conditions,
switches, variables, dialogue, database records, map size, collision attributes,
Android OBB packing and standalone original games are not editable/exportable
here. Events cannot yet be added or deleted. Rendering is
an approximate static preview; animations, event sprites, terrain, collision,
camera and special effects are not simulated. Some maps may be unsupported.
No Android retail compatibility is claimed.

## Run

Use Python 3.11 or 3.12, Tkinter, Pillow and numpy. Install the dependencies
documented by FFOracle. Place an FFOracle checkout alongside this folder as
`Python`, or set `FFORACLE_DIR` to the FFOracle checkout. This prototype was
developed against FFOracle 0.43.1.

```powershell
python architect.py
```

1. Select **Open folder** and choose an extracted Android folder containing
   `mpkh*.dat`, `mpk*.dat` and decoded `mc*.png` or raw image `.dat` files.
2. Select a map, a populated layer, a sheet slot and a tile. In the **Tiles**
   tab, left-click or drag to paint; right-click to pick. Slot 0, tile 0
   clears a cell.
3. In **Events**, select an event from the list or click its cyan rectangle on
   the map. The selected rectangle is yellow; the red dot marks the stored
   actor spawn offset. Enter X/Y and choose **Move event**. The rectangle and
   actor spawn move together; scripts and conditions do not change. Movement
   is limited to positions where the rectangle and stored spawn fit the map.
   Events can overlap: use the list to select the intended record.
   **Moving a trigger or NPC can change or break story progression.**
   The Undo/Redo buttons operate per tile or event move; history is session-only.
4. **Save project** outside the source folder. The project records the local
   source path and hashes, not the original game data. Keep it private if
   its path or your changes are sensitive.
5. **Build folder** asks for a new, non-existing folder beside an existing
   parent. It copies the source, checks edited map and index hashes, and
   patches and rereads the copy. Existing output folders are never overwritten.
6. To inspect the result, select **Preview in FFSeraph** and locate a built
   `ffseraph_walk.exe`. This is a map explorer, not the running story or a
   validation of event behavior; it does not display event actors.

Changing the source map or index after editing invalidates that edit. Start a
new project against the intended source rather than applying a patch to a
different version. Builds and original game files should remain outside Git;
do not redistribute commercial assets. Version 1 projects can be opened;
subsequent saves use project format version 2, which older FFArchitect
versions cannot open.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The test runner also requires `FFORACLE_DIR` or the sibling `Python` checkout.
GUI tests skip when a Tk display is unavailable.
