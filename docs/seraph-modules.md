# Editing an FFSeraph module

[Documentation home](README.md) · [Dimensions projects](projects-and-builds.md) · [Modular split](modular-split.md)

**Experimental, local only.** A module is a folder of maps, pictures and tables for FFSeraph’s second engine. The Windows test player can walk the selected map and open an early menu in Dimensions and VII. Battles, saves and full chapters are still in development. Keep the module, imports, builds and project on your machine.

## Open a module

Start FFArchitect as usual. **File → Choose game… → FFSeraph modules** opens the module editor. To go back, choose **Final Fantasy Dimensions**. FFArchitect remembers the last editor and keeps separate map settings and player paths.

If you have a module already, open the folder that contains `module.json`. The usual **File → Open extracted folder…** in Dimensions also recognizes it. Choose the individual module inside `modules`, for example `modules/ff7`. Keep the JSON files that FFOracle wrote. The player’s packed tables, map or card alone cannot supply an editable project.

Otherwise choose **Module → Prepare with FFOracle**. Use a recent checkout with `ffd/titles/ffsentinel/tools/module_check.py` and the builder for your edition. The older FFOracle pin for Dimensions lacks these tools.

| Choice | Select | New folder |
| --- | --- | --- |
| Final Fantasy Dimensions (module copy) | Starting map or all supported maps, then an extracted Android folder | `ffd` |
| Final Fantasy IV Advance | US Game Boy Advance file | `ff4-advance` |
| Final Fantasy V Advance | US Game Boy Advance file | `ff5-advance` |
| Final Fantasy V Advance with Android walls | US Game Boy Advance file, then the extracted FFV Android folder | `ff5-advance` |
| Final Fantasy V (Android) | Extracted FFV folder containing `boot_data_ad.dat` | `ff5-android` |
| Final Fantasy VI Advance | US Game Boy Advance file | `ff6-advance` |
| Final Fantasy VII | US PlayStation disc image, then the Record Keeper data folder | `ff7` |

Choose an existing parent outside the source and Git repositories. FFArchitect asks FFOracle to prepare the maps and tables, including the sheets and figures they need. The import runs in the background. FFArchitect checks the result and opens the new folder when ready. An existing folder of the same name is protected. If you have unsaved work you can keep it and open the prepared folder later.

FFOracle’s own Tool Runner can also build a module. Its additional options include other input formats and more kinds of media.

**Dimensions has two workflows.** Keep using the default editor for native projects, dialogue, OBBs, events and normal play. The separate module option uses FFOracle’s `tools/ffd_module.py` and creates a folder with the ruleset `dimensions`. Opening that folder selects the module editor. Opening the Android assets still selects the original editor. For a full module export use the raw extract. The local 1.1.9 conversion with `.msd` messages was suitable for the native editor and the module’s starting map, but FFOracle could not decode `mc60_0` for the full export.

**V Advance walls.** The cartridge alone gives an open map. With both editions FFOracle uses its map correspondences to place Android walls on the Advance maps it can match. Unmatched areas remain open. Check the route before using it. Both choices produce the same folder name, so choose different parents to keep both. In the mixed test 351 maps had at least one blocked square, including 1,619 blocked squares on the first map.

**Inventory.** Newer IV, V and VI builders provide the inventory layout. Their starting contents are unknown. Older exports can lack both tables needed by the newer player. In that case FFArchitect labels the omission in **Rules and sources** and supplies two empty tables in new copies. It leaves any existing inventory intact.

**VII starting data.** Some FFOracle revisions require more tables than their disc reader writes. When preparation reports the missing `new_game` table, FFArchitect can use a trusted sibling `FFSentinel` checkout or one set with `FFSENTINEL_DIR`. It reads the same disc, compares every shared table, then adds only `new_game`, `bag` and `starting_bag`. A mismatch stops the import. Rebuild older walk tests that lack these tables in a new folder. The 20-table and 21-table VII modules tested here already have them.

## Try a change

1. Select a map by name or search the list. The star marks the game’s first map. **Inspect** shows the square, wall and tile under the pointer. Use the wheel or drag with the middle button to move around.
2. Select a layer. **One layer** hides the others. Ground layers are below the party and overhead layers are above. Choose a tile on the sheet or right-click the map to pick it up. Drag to paint and release to apply. Tile zero of the first sheet erases. Use **Ctrl+1**, **Ctrl+2** or **Ctrl+3** for whole-number zoom.
3. **Wall** blocks a square and **Free** opens it. Red crosses show blocked squares. With a recent FFOracle, choose **Sides** to specify which edges are open. Orange lines mark closed edges. A green plus allows entry even across a closed edge of the previous square. For repeated tiles, turn on **Match tiles on this layer** and click once to mark every occurrence on this map. The starting square is skipped. **Ctrl+Z** undoes a stroke or a whole group. **Ctrl+Y** restores it.
4. Choose **Start**, choose a facing, then click a free square. The green arrow marks where the party starts on this map. **Begin here** also makes this the first map for the game. A starting party and a walking figure are required.
5. Open **Database…**, choose a table and search for a row. Double-click a field. Names and text can span lines. Whole numbers have a range, references offer a list of rows, and lists use brackets such as `[1, 2]`. A star marks a changed field. Walking sheet definitions are read-only. **View → Advanced** shows column types and source information.
6. **File → Save project as…** saves the edits as an `.ffarchitect` file outside the module. Keep the original module. The project records its path and fingerprint. If FFOracle rebuilds it with different data, FFArchitect refuses to apply the old changes to that new source.

### Bring in a Record Keeper layout

In FFOracle, export the Record Keeper tilesets with their map layouts. Keep each `maps/NUMBER.json` together with its PNG sheets one directory above `maps`. Choose **Module → Import FFOracle layout…**, select the JSON and give the place a unique short name using lowercase letters, digits, hyphens or underscores.

The layout has no movement rules. If a single source map matches in size, layer order, every tile and all sheet pixels, FFArchitect uses that map’s original walls and start. Otherwise it blocks squares without any ground tile and chooses a free square near the centre. Many painted backgrounds cover every square. On these maps **all squares initially allow walking**. Use **Wall**, **Free** and **Start** to set the actual route. Check the result in the player.

The project stores a reference to the layout and its sheets. Keep them in place. The build gives the sheets their own module names. It leaves the export unchanged.

## Check, walk and build

- **Module → Rules and sources…** lists the rules requested by this module and their status in FFOracle’s copy of FFSentinel. A rule marked planned can appear in the data before FFSeraph implements it.
- **Module → Choose FFSeraph player…** selects a trusted local executable built with `SERAPH_MODULES=ON`. On Windows the picker suggests `FFSeraphGame-modules-test.exe` if it is in the neighbouring `FFSeraph-modules-test` folder. You confirm the selection. The standard FFSeraph 0.3.10 release lacks this mode. This selection is separate from the original Dimensions player.
- **Module → Check with FFSeraph** builds a temporary copy and runs `--check-module` on it. Read **Output** for the installed player’s report. A successful check establishes file compatibility only.
- **F9** checks a temporary copy starting on the selected map and opens it with `--module`. Walk with the arrow keys or WASD. From the map, **Escape** closes the player. The test does not change the first map in your project or ask for a personal save. Close the player before leaving the editor.
- In Dimensions and VII, press **Tab** to open the menu and **Enter** to see Items. **Backspace** goes back a page. **Tab** returns to the map. The Dimensions export starts with an empty bag. In VII you can change the initial quantities in **Database → Starting bag → Count**. Each item must have a unique number and slot, and its count must fit the limit in **Bag**. Player changes last for that session. If the player reports that its menu is unavailable, see **Output** after closing it.
- **Module → Build local module…** asks for a parent directory and creates a new folder named after the module. It rebuilds the game card, packed tables and maps, checks them against the written data and publishes the folder only after validation. The build uses the edits applied when you started it. Later edits go into your next build.

A module project has its own game key and format version. It cannot be used for a Dimensions OBB rebuild or an `.ffgame` export. Existing Dimensions projects, including files with no game key, open in the Dimensions editor.

### Walk the Dimensions module

Open `modules/ffd` and select `lux-501`. If FFArchitect says the player lacks `ffd-atb`, choose a newer modules player and retry. Both **F9** and **Check with FFSeraph** ask for the player’s list of rules before preparing the full copy. An unavailable or unfamiliar list falls back to the usual file check. A rule marked **planned** allows the map test. It gives no assurance that battles work.

To repeat the Windows movement check, allow a few minutes for two temporary builds. Each run opens a separate player window. Square coordinates start at zero.

1. On `lux-501`, choose **Sides → Open up, down, left**. Click (4, 10) to close its right edge. Save a project outside the module and reopen it.
2. Press **F9**. From (6, 10), hold **A** for two seconds. The figure should stop at (5, 10). Try **Tab**, **Enter**, **Backspace**, **Tab** and check that the figure is still there. Press **Escape**.
3. Open the original `modules/ffd` folder and press **F9**. The same movement should now reach (1, 10). Press **Escape** to return to the editor.

## What was checked

The first five Windows checks on 2026-12-29 used FFOracle `0262efb`, FFSentinel `b8042e6` and FFSeraph’s `modules` branch at `e582e50`. Each check changed a character name and the party’s facing, saved and reopened the project, built a copy and ran `--check-module`. The original module folders retained their fingerprints. The IV, V and VI table counts include the two empty inventory tables added for these older builders.

| Local module | Maps checked during build | Tables | First map |
| --- | ---: | ---: | --- |
| IV Advance | 495 | 16 | `baron-30` |
| V Advance | 541 | 16 | `tule-32` |
| V Android | 578 | 23 | `tule-3000` |
| VI Advance | 410 | 20 | `narshe-20` |
| VII | 1 | 20 | `nrthmk` |

FFOracle `9a2c439` also prepared the 20-table VII module directly. Both raw Dimensions Android extracts produced 1,192 supported maps and 17 tables, starting on `lux-501`. Changes to three directional wall signs survived a save, reload, build and second reload on both versions. The module format omits some original mechanics such as wrapping and movement between levels.

The Windows player at `e582e50` rejected `ffd-atb`. The installed build at `53c0a04` accepted it as planned. Both Lux runs above passed through FFArchitect on Windows. A third F9 run started on the selected map `lux-506` and left the project’s first map set to `lux-501`. The test located the figure in the rendered window, checked the Items page and return to the map, then verified that each temporary copy was removed. The source module and executable kept their fingerprints. IV, V and VI Advance also passed the player’s file check through FFArchitect.

In the Windows editor, importing layout 107002 matched the VII bridge and copied 532 blocked squares. Opening one square on the import and setting it as the first map survived a save, reload, player check and build. The original bridge still had 532 blocked squares in the build. The imported map had 531.

The movement check used FFSentinel’s synthetic example on a hidden Windows desktop with the earlier `522e45c` player. Both runs launched the real player from the editor and checked the figure’s position from the rendered pixels. To repeat it manually, allow about a minute. A separate player window opens for each run.

1. Open `docs/modules/example` from the FFSentinel checkout. On the `room` map the figure starts at (1, 3). Mark a wall at (3, 3).
2. Save the project in a temporary folder, reopen it and press **F9**. Hold **D**. The figure should stop at (2, 3). Press **Escape**.
3. Use **Free** on (3, 3), save, reopen and try again. The figure should reach (6, 3). The automated control used **Undo** before saving to restore the original free square.

In VII the Items page was opened three times from the editor. The first count was 3, then 55 after a database edit, save and reload, then 3 again on the original module. Only the digit positions changed in the sampled region. This also passed at `53c0a04` with the 21-table module and its menu pictures. The planned battle and menu test room, full chapters and device play remain unverified.
