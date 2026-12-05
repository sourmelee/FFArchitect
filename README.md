# FFArchitect

Experimental editor for a user's extracted Final Fantasy Dimensions Android
asset folder, built on [FFOracle](https://github.com/sourmelee/ffl-ffd-analysis)
and intended for use with [FFSeraph](https://github.com/sourmelee/ffseraph).
Version **0.1.6**. See [CHANGELOG](CHANGELOG.md) and [handoff](HANDOFF.md).

## Prototype scope

- Browse indexed Android map contexts by English name or `story bank:pack:map`, view both
  tileset slots, select a layer and paint, fill or draw rectangles on existing
  tile cells. An optional grid helps align edits.
- Inspect and move existing field events and change their start triggers.
- Open the **Database** window for separate, searchable character, job, item,
  magic, ability, command and monster tabs with record details and available
  related-record links. Character, job, item and monster records include
  graphic previews where supported. The database is **read-only**.
- Undo and redo up to 100 tile or event edits in the current session.
- Save a source-bound `.ffarchitect` project and build a separate copy of the
  extracted folder with fixed-size tile, event-position and trigger edits.
  Original files are not changed.
- Open a built map in FFSeraph's **event-free** `ffseraph_walk` explorer.

This is not yet a full RPG Maker-style editor. Event commands and appearance
conditions, switches, variables, dialogue, database records, map size, collision
attributes, Android OBB packing and standalone original games are not
editable/exportable here. Events cannot yet be added or deleted. Rendering is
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
2. Search the map list by English name or `bank:pack:map` and select a map,
   a populated layer, a sheet slot and a tile. In the **Tiles**
   tab, click the palette or enter a tile ID and choose **Select tile**.
   Choose **Pencil** and left-click or drag to paint. **Rectangle** paints a
   filled area: drag to preview, then release to apply; press Escape to cancel.
   **Fill connected area** replaces connected matching tiles on the selected
   layer. Matching includes the sheet slot; diagonals alone do not connect.
   One Undo reverses an entire rectangle or fill. Toggle **Show tile grid**
   to see cell boundaries. Right-click to pick a tile. Slot 0, tile 0 clears
   a cell. Use the tile-size selector to zoom (8, 16 or 32 pixels), the mouse
   wheel to scroll vertically, and Shift+wheel to scroll horizontally. The
   status bar shows the tile under the pointer. Larger maps may require a
   smaller tile size.
3. In **Events**, select an event from the list or click its cyan rectangle on
   the map. The selected rectangle is yellow; the red dot marks the stored
   actor spawn offset. Enter X/Y and choose **Move event**. The rectangle and
   actor spawn move together; scripts and conditions do not change. Movement
   is limited to positions where the rectangle and stored spawn fit the map.
   Character events show representative sprite frames on the map and in
   their details; use **Show actor graphics on map** to toggle the overlay.
   The count shows how many character events have a usable frame. Conditions,
   facing, animation timing, offsets, script effects and visibility are not
   simulated, so this is not necessarily the in-game appearance. Events can
   overlap: use the list to select the intended record. Choose a
   named start trigger and select **Apply trigger** to change how the event
   begins. Hit triggers require a character event; the player-hit trigger also
   requires the actor to have an action running. An unrecognized original trigger
   is displayed and preserved until changed. **Moving an event or changing its
   trigger can change or break story progression**; automatic and parallel events
   can repeat.
   Undo/Redo operates per pencil tile, entire fill or rectangle, event move
   or trigger change; history is session-only.
4. **Save project** outside the source folder. The project records the local
   source path and hashes, not the original game data. Keep it private if
   its path or your changes are sensitive. Use File > Save project as to
   create another project file. An asterisk in the title means unsaved edits.
5. **Build folder** asks for a new, non-existing folder beside an existing
   parent. It copies the source, checks edited map and index hashes, and
   patches and rereads the copy. Existing output folders are never overwritten.
6. To inspect the result, select **Preview in FFSeraph** and locate a built
   `ffseraph_walk.exe`. This is a map explorer, not the running story or a
   validation of event behavior; it does not display event actors.

Select **Database...** in the toolbar to open its own window. Each category
has a search box, record list, readable fields and a raw JSON option. Select
an available related record and choose **Open selected related record** to
navigate to it. Character details retain the original source name alongside
the English name. Characters show a representative field frame; jobs and
monsters show their image sheets; items show the icon for their item type.
Magic, ability and command graphics are not mapped. Missing or unsupported
graphics are reported in the preview. These are inspection controls, not
database editing.

Event graphics require the extracted `field_anm.dat` and matching `fldchr`
images; item icons use `sysanm.dat` and `sysimg` images. Doors, save points
and other objects may be tiles, effects or script-controlled rather than
character events; such graphics are not inferred. An unsupported animation
may show its entire source sheet in the event details instead of an overlay.

English names come from the extracted `system_message.msd` (or `.dat`).
Map labels use the name ID stored in the map header, not an inferred location:
an unnamed or missing name appears as **Unnamed map** with its unique ID.
Scripts can change the name at runtime, and multiple maps may share one name.
If the localization file or an English entry is unavailable, character and
other database names fall back to source names; map IDs remain searchable.

Changing the source map or index after editing invalidates that edit. Start a
new project against the intended source rather than applying a patch to a
different version. Builds and original game files should remain outside Git;
do not redistribute commercial assets. Version 1 and 2 projects can be
opened; subsequent saves use project format version 3, which older FFArchitect
versions cannot open.

The File and Edit menus expose Ctrl+O (open project), Ctrl+S (save),
Ctrl+Z (undo) and Ctrl+Y (redo). When a text-entry control has focus, undo
and redo remain with that control instead of changing the map.

## Possible future directions

These are not implemented or guaranteed; priorities and feasibility depend on
the desired workflow, FFOracle's format evidence and FFSeraph support.

- **Maps:** create or resize maps, edit collision and terrain, add map
  connections, copy selections and display event sprites and animation.
- **Events:** create and delete events; edit appearance conditions, switches,
  variables, dialogue and supported commands in a visual event editor.
- **Database:** edit characters, jobs, abilities, items, monsters and related
  records rather than only inspecting them.
- **Assets:** preview, import and replace graphics, audio and text while
  preserving unsupported data and the user's originals.
- **Playtesting and distribution:** run full FFSeraph gameplay from a chosen
  location, package standalone projects or mods, and investigate Android
  retail repacking and device compatibility.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The test runner also requires `FFORACLE_DIR` or the sibling `Python` checkout.
GUI tests skip when a Tk display is unavailable.
