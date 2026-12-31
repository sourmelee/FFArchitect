# Editing an FFSeraph module

[Documentation home](README.md) · [Dimensions projects](projects-and-builds.md) · [Modular split](modular-split.md)

**Experimental.** A module is a folder of maps, pictures and tables for FFSeraph’s second engine. The Windows test player can walk a selected map. Menus, battles and progression depend on the rules in the module and the player build. Keep modules using game files, their imports, builds and projects on your machine.

FFArchitect uses the module tools bundled with FFOracle. When those tools predate vehicle support and a newer FFSentinel checkout is available, the editor uses the standalone tools together. Set `FFSENTINEL_DIR` to a trusted checkout or place it beside FFArchitect. Restart the editor after switching checkouts. **Rules and sources** identifies the active checker.

For compiled GBA games use **Module → FFKeymaker (GBA)**. See the [cartridge editor and compatibility assessment](ffkeymaker.md).

## Compare the Prism Halls

The third option, **Slatewatch — Original inventory**, appears when
`modules/prism-slate` is installed. It uses `FFSeraphGame-Slate.exe` and
its own saves. Select this player for F9. Use the other halls' players
for their original versions. The game files and art stay local.

Slatewatch starts with original party, item, equipment, spell, rival,
shop and progression tables. It shares the VII combat scale and the local
interface pack with Sunstone Court. The `prism-use` provider takes field
effects directly from item and attack rows. Each shopkeeper uses the
optional `people.opens_shop` column. Guest items occupy the gap before
the first weapon number. Adding guests is optional.

In **Database**, choose **Items** or **Attacks** and double-click **Field**
or **Amount**. Select HP, MP, both, revival or battle only. Enter the
amount per target for a remedy. Check **Update menu help to match the
field effect** to replace the current description with the preview. Leave
it unchecked to keep custom wording. One undo restores the entire edit. In
**People**, edit **Opens shop** to link an existing shop by name or
choose **None** to restore ordinary dialogue.

The left seal leads to the Ash Foundry and the right to Moonwell. Talk
to the blue merchant for supplies. The foundry sells equipment and the
well sells stones. Press Enter at the starting position for a first
trial. The first victory is worth 12 AP at the standard rate.

**Module → Prism Hall setup…** and `tools/prism_studio.py` open the same
local setup window. This experiment expects the sibling
`FFSeraph-modules-test` installation with `modules/prism-courtyard` and
`FFSeraphGame-Courtyard.exe`. The comparison button uses the earlier
`prism-hall` and its own player. No games, presets or player are bundled.

Choose **Mixed training — Sunstone Court** for the earlier three-room game with VII battles,
Materia, Jobs, Junctions and equipment learning. Switching off starting
Materia empties the initial inventory and sockets and removes its menus.
Training still needs the underlying socket rules. Try changing AP rewards
and turning on random encounters in Brassworks. Gold and blue circles
lead to the side rooms. Use the south exit to return.

An edition in **Rules** keeps that edition’s interdependent systems together.
VII and IX can run trainer battles. The others have field and menu support
to varying degrees. **Menu pages** controls visibility and separate optional
rules. Actions that need a disabled system disappear. **Play source game**
opens the edition selected under **Import**, with its own events and maps.

In **Import**, filter a category, select a row and click **Add selection**.
Slot order is the order of addition within each category. Recheck names if
you replace an edition, as presets refer to its table row numbers.

* Visit up to three imported layouts through the north portals. Press
  Enter at the arrival point to return. Walls and layers travel with the
  map. Events, vehicles and inhabitants stay in the donor. Missing tiles
  use cell zero. Edition rules accept map visits only.
* Mixed training also accepts up to three active heroes, three trainer
  opponents and eight items. Heroes keep names, figures and compatible
  stats. Opponents take bounded stats and available pictures. Gear,
  battle patterns and progression belong to the court. Items give five
  copies of a named consumable with the effect you specify.

**Save preset** records settings in the installation’s `Prism Studio`
folder. **Play courtyard** uses the installed game for the default rules
and stages changed rules in a temporary directory. Save games live beside
the player under `library`. Different rule or import choices use different
save IDs. **Export copy** writes a checked editable module to a new folder.
Open that folder in the editor and use F9 for a temporary playtest.

Press Tab and open **Config** in play for safe changes, including the
blue-and-brass Sunstone style, VII, VIII, both IX looks, FFD, Classic
(Advance) and Pixel Remaster style. Setup passes the initial look to
the player. Select built-in styles through Config on standalone exports.

## Open a module

Start FFArchitect as usual. **File → Choose game… → FFSeraph modules** opens the module editor. To go back, choose **Final Fantasy Dimensions**. FFArchitect remembers the last editor and keeps separate map settings and player paths.

If you have a module already, open the folder that contains `module.json`. The usual **File → Open extracted folder…** in Dimensions also recognizes it. To browse a collection, choose **Module → Open from modules folder…** and select the parent folder. The picker shows each title and folder name. Keep the JSON files that FFOracle wrote. The player’s packed tables, map or card alone cannot supply an editable project.

Otherwise choose **Module → Prepare with FFOracle**. Use a recent checkout with `ffd/titles/ffsentinel/tools/module_check.py` and the builder for your edition. The older FFOracle pin for Dimensions lacks these tools.

| Choice | Select | New folder |
| --- | --- | --- |
| Final Fantasy Dimensions (module copy) | Starting map or all supported maps, then an extracted Android folder | `ffd` |
| I, II or III Famicom | Japanese cartridge file. For II, also select Dawn of Souls or the US prototype for names | `ff1-famicom` to `ff3-famicom` |
| I through VI Pixel Remaster | Folder for the selected game | `ff1-pixel` to `ff6-pixel` |
| IV PSP | US Advance cartridge file, then the PSP disc or extracted PAC0.BIN and PAC1.BIN folder | `ff4-psp` |
| Final Fantasy IV Advance | US Game Boy Advance file | `ff4-advance` |
| Final Fantasy V Advance | US Game Boy Advance file | `ff5-advance` |
| Final Fantasy V Advance with Android walls | US Game Boy Advance file, then the extracted FFV Android folder | `ff5-advance` |
| Final Fantasy V (Android) | Extracted FFV folder containing `boot_data_ad.dat` | `ff5-android` |
| Final Fantasy VI Advance | US Game Boy Advance file | `ff6-advance` |
| VII, VIII or IX | US PlayStation disc image (disc 1 for VIII), then the complete Record Keeper folder or ZIP | `ff7`, `ff8`, `ff9` |

Choose an existing parent outside the source and Git repositories. FFArchitect asks FFOracle to prepare the maps and tables, including the sheets and figures they need. The import runs in the background. FFArchitect checks the result and opens the new folder when ready. An existing folder of the same name is protected. If you have unsaved work you can keep it and open the prepared folder later.

FFOracle’s own Tool Runner can also build a module. Its additional options include other input formats and more kinds of media.

**Dimensions has two workflows.** Keep using the default editor for native projects, dialogue, OBBs, events and normal play. The separate module option uses FFOracle’s `tools/ffd_module.py` and creates a folder with the ruleset `dimensions`. Opening that folder selects the module editor. Opening the Android assets still selects the original editor. For a full module export use the raw extract. The local 1.1.9 conversion with `.msd` messages was suitable for the native editor and the module’s starting map, but FFOracle could not decode `mc60_0` for the full export.

**V Advance walls.** The cartridge alone gives an open map. With both editions FFOracle uses its map correspondences to place Android walls on the Advance maps it can match. Unmatched areas remain open. Check the route before using it. Both choices produce the same folder name, so choose different parents to keep both. In the mixed test 351 maps had at least one blocked square, including 1,619 blocked squares on the first map.

**Inventory.** Newer IV, V and VI builders provide the inventory layout. Their starting contents are unknown. Older exports can lack both tables needed by the newer player. In that case FFArchitect labels the omission in **Rules and sources** and supplies two empty tables in new copies. It leaves any existing inventory intact.

**VII starting data.** Some FFOracle revisions require more tables than their disc reader writes. When preparation reports the missing `new_game` table, FFArchitect can use a trusted sibling `FFSentinel` checkout or one set with `FFSENTINEL_DIR`. It reads the same disc, compares every shared table, then adds only `new_game`, `bag` and `starting_bag`. A mismatch stops the import. Rebuild older walk tests that lack these tables in a new folder. The 20-table and 21-table VII modules tested here already have them.

**Older exports.** FFArchitect checks the original written tables against any packed twins. In a new build, Pixel Remaster drawing layers become `source_level` in the exits, people and chests tables. The Famicom II and III script records become `source_scenes`. For V Android music, an exact range from zero to the sample count becomes the whole-file setting. The project still uses the original source fields.

## Make a module

Choose **Module → New module…**. Enter a title and a new folder ID of 2 to 57 lowercase letters, digits or hyphens. FFSeraph uses this ID for the game's saves. Choose an existing parent outside the source folders and repositories. FFArchitect creates and opens the new folder after validation.

- **Starter** makes a 16 × 12 courtyard, a walking lantern and one item. Press **F9** to walk, **Tab** to open the menu and **Enter** for Items. The starter uses the FF1 scale and the shared field and menu. Its battle and progression rules are planned.
- **Empty** starts with six editable table definitions and no rows. Leave the additions blank for an empty folder. To make a walkable project, choose **Map → Own PNG…** and **Walking figure → Own PNG…**, then name the character and choose **Begin on the new map**. Use **Create from current module…** to add these later.
- For a new blank map use a PNG sheet exactly 16 tiles wide with whole rows of 16 or 32 pixel tiles. Enter the size in squares. The new ground and overhead layers start empty. Paint with the palette. Tile zero of the first sheet erases. A walking sheet is 256 × 512 or 512 × 1024. The first three rows hold down, up and left, with standing and two steps in the first three columns. At normal size the cells are 48 × 48 with a pitch of 50 and a one-pixel margin. The player mirrors the left pose for right.

### Mix modules

Open a base module, make any edits, then choose **Module → Create from current module…**. Give the copy a new ID. Choose a donor folder and select a map, a walking figure or both. You can combine a donor map with an original figure or use your own tileset with a donor figure. The copy includes current edits. It can be opened and edited independently of both source folders.

The map brings its layers, tile sheets, walls and starting square. Give it a unique name. Choose **Begin on the new map** to make it the first map. Otherwise select it in the map list and press **F9**. The first character gets the selected walking sheet. Job-specific outfits may override it. The donor's exits, people, events, battles and inventory stay with the donor. A module with donor assets is marked local. To add more maps, repeat the operation on the new copy.

When the donor has a menu style, **Use donor menu style and sounds** brings its look provider, pictures and menu sounds into the copy. This choice replaces the copy's menu style. It works across game scales. **Rules…** lists providers from the installed FFOracle checker. The checker verifies their needs, game scale, required tables and columns before the new folder is published. Other rule changes use the base module's existing data. The shared scale for combining different games' combat systems is still under development.

## Connect maps and add interactions

Start with a **Starter** module or open a module with a map and a walking figure. **Module → Add blank map…** makes a new ground layer and overhead layer using the current map’s sheets. Enter a unique name and dimensions from 1 to 1,024 squares. Paint the floor and choose the start. The new map lives in your project until you build a module.

1. Select the first map and choose **Exit**. Click a free square. Choose the destination and its arrival coordinates. They start at the destination’s starting square. Leave **Add a return exit** checked for a two-way connection. Walk off the arrival square and back onto it to return.
2. Choose **Person**, click an open square away from the start and exits, then choose a walking figure and facing. Enter a name and dialogue. Leave **Walk radius** at zero to keep the person in place, or choose up to 16 squares around their starting position. The editor clips the walking area to the map. Face them in the player and press **Enter**.
   **Restore party** selects HP, MP and status recovery independently. In modules with a supported shop provider you can select a shop instead. FFSeraph opens it immediately and skips dialogue and healing. An existing export's `shop` field has a separate meaning. New shopkeepers use `opens_shop`.
3. Pick a visible tile on the palette, choose **Chest**, then click a free square. Choose a named item within its stack limit, a positive amount of gil or one Materia when supported by the rules. Press **Enter** facing it to collect its contents. Set **Open tile** to a second tile number or leave zero to show the floor after opening.
4. If the module has encounters, choose **Battle** and click a free square. Choose a formation. For VII the list shows its monsters. For IX it shows the possible opponents. The default trigger is stepping on the square. Check **Start with Enter** to use an interaction and optionally show an opponent figure. Add dialogue before the fight or after victory. You can require a victory already recorded in the source module. New battles get their own victory marks.
5. Save the project. Press **F9** from the map you want to test. Selecting a different map for F9 leaves the project’s first map as chosen.

For a sparring partner, select **Start with Enter** and **Allow rematches after victory**.
The first victory counts toward other battles' requirements. The opponent stays on the
map for another challenge. Leave this option off for a one-time encounter. Older
players may ignore the rematch setting. Existing rows get a zero when the editor
first adds the optional `repeat` column to a copy.

Click a new marker with its tool to edit or remove it. Blue marks exits, purple **P** marks people, yellow **C** marks chests and red **B** marks battles. Orange marks come from the source module. Click one with the corresponding tool to open its Database row. A return connection is one undo step. The editor checks the squares against walls and other field markers before applying the edit.

The tools write the shared field tables. Existing rows keep their numbers. In Dimensions and Pixel Remaster exports, **Exit** can connect two existing maps with a direct step on level 0. FFArchitect looks up the destination's original map number and writes the corresponding Maps row. For other edition-specific fields, use Database to edit existing rows.

### Walking levels

On maps with multiple walking levels, choose **Walking level 0** or another level above the layer list. The tile layers are shared. **Wall**, **Free**, **Sides** and **Match tiles on this layer** edit the selected level’s movement rules. With **Walls** visible, a turquoise arrow and number show where stepping on a square changes levels. Use level 0 for the start and new field markers. F9 starts on level 0.

### Try the courtyard route

Create a starter and add a 16 × 12 map called `garden`. Paint its floor. On `court`, connect (7, 6) to (8, 6) in `garden` with a return exit. Put a speaker at (7, 6) and a chest at (8, 7) in `garden`. Set the chest to two glass beads. Return to `court` and press **F9**. The first step left takes you to the garden. Press **Enter** to speak, then face down and press **Enter** to open the chest. The bag should hold three beads. Step right and then left to return to the courtyard.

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
- **F9** checks a temporary copy starting on the selected map and opens it with `--module`. Walk with the arrow keys or WASD. From the map, **Escape** closes the player. FFArchitect also copies the player, neighbouring DLLs and fonts into the temporary folder. Playtest saves and settings disappear when you close the player. The first map in your project stays as chosen. Close the player before leaving the editor.
- In Dimensions and VII, press **Tab** to open the menu and **Enter** to see Items. **Backspace** goes back a page. **Tab** returns to the map. The Dimensions export starts with an empty bag. In VII you can change the initial quantities in **Database → Starting bag → Count**. Each item must have a unique number and slot, and its count must fit the limit in **Bag**. Player changes last for that session. If the player reports that its menu is unavailable, see **Output** after closing it.
- **Module → Build local module…** asks for a parent directory and creates a new folder named after the module. It rebuilds the game card, packed tables and maps, checks them against the written data and publishes the folder only after validation. The build uses the edits applied when you started it. Later edits go into your next build.

A module project has its own game key and format version. It cannot be used for a Dimensions OBB rebuild or an `.ffgame` export. Existing Dimensions projects, including files with no game key, open in the Dimensions editor.

### Play and edit Prism Hall

The local training module needs FFSentinel `1e4b6ea` and the FFSeraph
`modules` player `2958cd9` or compatible later versions. Open
`modules/prism-hall`, then use **Module → Choose FFSeraph player…** to
select `FFSeraphGame-Prism.exe`. Press **F9**. Use **Tab** to try Materia,
Junction, Abilities and Jobs on the same party. Outside the editor,
`Play Prism Hall.cmd` starts the local game with persistent save slots.

The left chest contains five Hi-Potions. Face the guard on the right and
press **Enter** for 4 AP. A second trainer farther right gives 6 AP.
The medic above the rug restores the party. Try learning Second Wind from
the Bronze Bangle, then change armour. Two wins worth 10 AP in the same job
teach its mastery skill. Choose which skills to set within three Focus points.

In **Database**, use **Prism jobs** for stat bonuses, rank costs and mastery,
**Prism skills** for equipment rows, AP and Focus costs, **Prism spells**
for junction stocks and bonuses, and **Materia** for socketed magic.
The junctions affect stats directly. These are original training mechanics
using VII battles. Keep the module local along with its imported artwork.

### Walk the Dimensions module

Open `modules/ffd` and select `lux-501`. If FFArchitect says the player lacks `ffd-atb`, choose a newer modules player and retry. Both **F9** and **Check with FFSeraph** ask for the player’s list of rules before preparing the full copy. An unavailable or unfamiliar list falls back to the usual file check. A rule marked **planned** allows the map test. It gives no assurance that battles work.

To repeat the Windows movement check, allow a few minutes for two temporary builds. Each run opens a separate player window. Square coordinates start at zero.

1. On `lux-501`, choose **Sides → Open up, down, left**. Click (4, 10) to close its right edge. Save a project outside the module and reopen it.
2. Press **F9**. From (6, 10), hold **A** for two seconds. The figure should stop at (5, 10). Try **Tab**, **Enter**, **Backspace**, **Tab** and check that the figure is still there. Press **Escape**.
3. Open the original `modules/ffd` folder and press **F9**. The same movement should now reach (1, 10). Press **Escape** to return to the editor.

## What was checked

**Battles and levels, 2026-12-30.** The installed Windows player `5a44fe0` accepted temporary builds of the 18 local modules. F9 opened new arenas with VII battle 300 and IX battle 6. Both encounters displayed dialogue, ran through victory and stayed cleared on a second interaction. Two speakers in a starter courtyard demonstrated the walking and stationary settings. The Dimensions export contained 1,655 maps. F9 walked out of Lux and back. On a copied Castle Avalon map, changing one wall on level 1 changed where the player stopped after stepping onto a level transition. These tests used the existing encounters and transitions.

**Field authoring, 2026-12-30.** The Windows test created the courtyard route through the editor, undid and redid the connection, saved and reopened the project and pressed F9. FFOracle’s reference reader and the player agreed on the outward and return destinations. The player displayed dialogue and opened the chest once. The inventory matched a separate run starting with three beads. In a separate VII build the additional map, exits, person, dialogue and chest preserved all original table rows. Clicking existing markers selected the corresponding Database rows.

**2026-12-30.** The installed Windows player `2da21e6` accepted temporary FFArchitect builds of all 18 local modules. The checks covered Famicom I–III, Pixel Remaster I–VI, IV Advance and PSP, V Advance and Android, VI Advance, VII–IX and Dimensions. The III world sheets use tile 128 beyond their last row. FFArchitect preserves this existing word and shows the same empty space as the player. It refuses to paint new out-of-sheet tiles.

The new starter passed F9 before and after a wall edit, save and reload. The lantern moved from column 8 to 1 on the original courtyard and stopped at 5 with the new wall. A new copy retained that edit and opened the selected donor map and figure with the donor menu style and sound files. Both runs and the mixed copy passed menu, Items and return to the field. The temporary folders were removed.

Fresh preparation also passed for Famicom I–III, IV PSP and I Pixel Remaster. An FFOracle revision filled unused optional fields with scalar zeroes in the Pixel Remaster export. FFArchitect omitted those placeholders from the private build after checking every row. The available partial IX archive lacked a required figure. The existing IX module passed the build check.

### Earlier checks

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
