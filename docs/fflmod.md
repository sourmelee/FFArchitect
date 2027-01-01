# FFLmod on Android 1.2.0

This experimental workflow is for private copies of the Japanese Android 1.2.0 game with the English FFLmod fork. A snapshot can include entire original files. Keep the projects, packs and assets local. The unmodified Android editor still requires a matching retail extraction.

## From the phone to the editor

1. In the updated manager, open **Mods and features**. Use **Export this pack to FFArchitect** or **Export enabled packs to FFArchitect**. The second choice compiles the enabled list in its current order, including pending choices. Neither action applies changes to the game.
2. Transfer the resulting `.pak` to the computer. Open a clean 1.2.0 extraction with `.msd` messages in the Dimensions editor.
3. Choose **Tools → FFLmod → Import Android snapshot** and give the new workspace a name. Save and reopen `Android.ffarchitect`. Keep the working folder and original Android extraction in place.
4. Use the normal map, event, database and message editors. For artwork and audio use **Tools → Pictures and sounds** with the separate `Overrides` folder. Leave `assets`, `base.pak` and `fflmod.json` unchanged. The editor keeps the original packed image and sound bytes until you override them.
5. **Built-in feature switches** edits all twelve settings. The snapshot captures the settings, not the C implementations of abilities, restored content or control changes.

To start with ZIPs on the computer, use **Import and merge ZIP packs**. This uses the fork's trusted `ArchitectPack.jar` with Java 17 or newer. First selected wins file conflicts. For precise ordering, use the phone's up and down controls and export a snapshot. Supply the original 1.2.0 `main.obb` when the pack contains map definitions. Otherwise cancel the OBB picker. A ZIP without switch metadata starts with all switches on.

## Back to the phone

1. Apply any drafts. Choose **Tools → FFLmod → Export Android pack** and select a new ZIP filename. A clean 1.2.0 project can also export directly.
2. Back up saves. In the manager, add the ZIP. Choose **With switches** to replace the current switch settings too, or the ordinary add option to keep them. Disable the older packs represented by this snapshot. It already contains their combined files, including all compiled map additions.
3. Check pack order, then **Apply**. Use a separate New Game for a changed opening or progression. The game still shares saves across packs. A missing-map fallback cannot reconstruct removed story state.

A combined snapshot preserves the winning data. It cannot restore individual layers, source JSON, Tiled projects, editor undo history or hidden lower-priority changes. Keep the source packs. Compiled map indexes are treated conservatively for backup warnings. The editor checks structure and provenance, while the Android engine decides how expanded data behaves. Custom game logic, new IDs, map names, and changes competing with enabled native features need playtesting.

## Optional module editing

**Make FFSeraph module copy** uses the sibling FFOracle module builder with all supported maps and without music. Open `Module.ffarchitect` in the module editor. For a return trip, save the module project, reopen its unchanged Android project, choose **Export pack with module edits**, then select that saved module project. This reads the applied module changes into a temporary copy. It leaves the two projects intact.

Transfer is limited to tiles on the matching original sheets and layers, numeric database fields shared by both schemas, and map song numbers. Start, wall, room, imported layout, generated chest layer, route and object changes require native editing. An unrelated module or unsupported change stops the export. Keep the paired `android-origin.json` beside the module folder.

## Local conversion tools

Run the following from the FFArchitect checkout with the matching FFOracle sibling. Use a fresh private destination outside the repositories.

```text
python -B tools/mobile_packs.py MAIN_OBB MOBILE_FOLDER GRAPHICS
python -B tools/mobile_drafts.py MAIN_OBB MOBILE_FOLDER PROPOSALS GRAPHICS DRAFTS
python -B tools/mobile_extras.py MAIN_OBB MOBILE_FOLDER G4_DRAFTS GRAPHICS OPTIONAL
python -B tools/mobile_balance.py EXTRACT_120 SCRATCHPADS GAMEPLAY
python -B tools/mobile_audio.py MIDI_FOLDER GAMEFILES_TXT JDK_HOME SNDFILE_DLL AUDIO
python -B tools/mobile_bundle.py ROOT MAIN_OBB GAMEFILES_TXT BUNDLE
```

For the bundle tool, put the outputs under ROOT in folders named `Graphics`, `Drafts`, `Optional`, `Gameplay` and `Mobile Audio`, with the trusted `ArchitectPack.jar` at the root. Give the bundle a new output directory. The audio tool uses an installed GM soundbank and the local JDK synthesizer. The MIDI directory must contain the exported bank and slot names, such as `Postgame__bgm_001.mid`.

Graphics use the original scratchpads, JAR and OBB. Approved recipes have priority over drafts targeting the same file. Review candidates are enabled only in the build. Weapons and spells must share a pack as both rewrite the same animation banks. Extra G4 recipes use Android sources to approximate the Mobile look. Keep them separate from direct conversions. Put gap repair above the base tilesets to retain Android cells missing from draft maps. The bundle tool fills remaining visible assets with FFOracle's phone-style recolouring and reduction recipes. The coverage file records the winning source for each file.

Balance imports a subset of enemy statistics, rewards and rates, requiring matching IDs, original Japanese names, model and variant, and agreement across available chapters. It replaces the whole boot database. Switch off competing reward and enemy changes. Audio uses previously exported MIDI files, the JDK General MIDI bank and libsndfile with Vorbis. It keeps matching bank and slot numbers, prefers the Postgame export when present and skips missing or silent targets. This changes instrumentation and loop behaviour. There is no device installation step in these tools.
