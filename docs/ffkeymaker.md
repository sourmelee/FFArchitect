# FFKeymaker cartridges

[Documentation home](README.md) · [FFSeraph modules](seraph-modules.md)

## Edit a copy

Switch to the experimental FFSeraph module workspace. Choose **Module → FFKeymaker (GBA) → Open cartridge copy editor…**. Select a local FFKeymaker 0.0.9 `.gba` using pack form 8. This works independently of the current module project.

- Choose a map by its source table row. The arrows pan the preview. Blue outlines indicate people, gold indicates chests and green marks exits. The white square is the current selection.
- Click a free square, choose a direction and press **Set as start**. Browsing alone keeps the original start. A new start must be on an unrestricted square away from exits and solid objects. The editor cannot guarantee a route out.
- Double-click a value to edit starting gil, level, HP, maximum HP or quantities in existing bag slots. An empty bag has no stacks to change. Some cartridges omit the entire new game table.
- **Reset all** restores values from the loaded file. **Save new .gba** requires a new filename. The copy contains only the applied changes. The editor never runs the engine, writes into an existing file or changes the module project.

The reader checks the GBA header sum, FFKeymaker engine and pack markers, form, size, part boundaries, map sections and new game layout. It reads compressed graphics for the current view. It checks stack limits and HP, preserves the engine and section lengths, and parses the edited bytes before saving. These checks cover the editable records. They cannot authenticate a ROM or test the engine, dialogue, events or game balance. Use your own trusted builds.

## When to return to the source

For maps, actors, new items, scripts or rules, open the original module folder in FFArchitect. Build a new local module and run FFKeymaker on that copy. Reapply any cartridge-only changes you want to keep. A ROM lacks the original tables, artwork and source identifiers needed to reconstruct a complete project. F9 remains a test of the module in FFSeraph.

**Module → FFKeymaker (GBA) → Check selected map…** checks tile scale and flags features that 0.0.9 omits, including additional walking levels, lifts, wrapping, moving tiles, light layers and special views. FFKeymaker accepts 16 px tiles and exact pixel doubles at 32 px. It combines layers, reduces colours and allows up to 768 distinct 8 × 8 tiles per map. Check the actual builder report for omissions, reduced palettes and hardware limits. The GBA engine covers walking, interactions, chests and initial menus. It does not carry over all FFSeraph scenes, services, battle and progression rules.

## Check a cartridge in mGBA

Use the trusted `gbarun` binary built by FFKeymaker's `tools/emu/build_mgba.sh`.
The following command runs the Linux binary from Windows through WSL. Replace
the runner path with your installation's absolute path. For a native runner
omit `--wsl Ubuntu`.

```powershell
python -B tools/check_keymaker_play.py my-copy.gba --runner /path/to/gbarun --wsl Ubuntu --step RIGHT
```

The check boots a temporary copy, compares the starting map, square, facing,
gil, party and bag with the cartridge, and visits the menu and Items page
when present. It checks the captured screens for dimensions and colour
variation. Use `--step` only for an open neighbouring square without an exit
or moving obstacle. Omit it for a stationary check. A failed comparison exits
with a nonzero status.

## Local assessment

Checked against FFKeymaker `f4ef9e1`, including `docs/architecture/gba-pack.md`, the builder, and its independent screen reader.

- The local III Pixel build had 352 of the source's 354 maps. Two exceeded the tile budget. FFArchitect opened 352 map previews, 358 people and 415 chests. Sampled background pixels matched FFKeymaker's reader, including flipped tiles. Changing the start square, facing, level, gil and both HP values changed seven bytes in a temporary copy. Its reader returned the edited values and the original stayed identical.
- A separate scale scan of 7,318 maps in 21 installed modules found 4,657 meeting the tile scale requirement. This included all three Slatewatch maps, the first Prism Hall map, 5 of 11 IX maps and 4 of 1,655 Dimensions maps. None of the three Sunstone Court maps, IV PSP maps or V Android maps met it. The scan found omitted map features on 1,634 Dimensions, 29 VI Advance and 6 V Advance maps. These counts describe the local exports and can overlap with scale failures.
- mGBA 0.10.5 in WSL booted the edited copy at map 11, square (17, 30) facing right. It reported 789 gil, level 3 and 40 of 44 HP. The menu and bag opened, the player returned to the field and stepped east to (18, 30). A second copy started at (7, 12) facing a chest. The first interaction added item 2 to slot 0. The second left the quantity at one, confirmed in the Items page. These are emulator observations of form 8.
