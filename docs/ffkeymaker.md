# FFKeymaker cartridges

[Documentation home](README.md) · [FFSeraph modules](seraph-modules.md)

## Edit a copy

Switch to the experimental FFSeraph module workspace. Choose **Module → FFKeymaker (GBA) → Open cartridge copy editor…**. Select a local FFKeymaker 0.0.9 `.gba` using pack form 8. This works independently of the current module project.

- Choose a map by its source table row. The arrows pan the preview. Blue outlines indicate people, gold indicates chests and green marks exits. The white square is the current selection.
- Double-click a square or choose **Edit square…**. Pick a layer and a square from that map's palette. Square 0 clears the layer. Width and height extend the selection right and down. Apply tiles, movement or both. **Show walls** outlines blocked squares in red and other movement rules in purple. The direction list specifies the open sides.
- Double-click an NPC or select a row on the **NPCs** tab. Change its position, facing, figure, movement, pause, pace, counter reach and whether it turns to face the player. Choose a figure or dialogue from another NPC on the same map. Walking NPCs must stay within their compiled walking area and permitted squares.
- Double-click a chest or select one on the **Chests** tab. Set its position, solidity and reward. Item numbers use the cartridge's bag ranges and stack limits. Choose gil, an item or an empty chest. A changed reward reuses an existing message for the same contents when available. Otherwise the chest opens silently. The collection mark and pictures stay with the chest.
- **Undo field edit** reverses the last square, NPC or chest edit, including an entire rectangle. It keeps up to 40 field edits. **Reset all** also resets starting values and location.
- Click a free square, choose a direction and press **Set as start**. Browsing alone keeps the original start. A new start must be on an unrestricted square away from exits and solid objects. The editor cannot guarantee a route out.
- Double-click a value to edit starting gil, level, HP, maximum HP or quantities in existing bag slots. An empty bag has no stacks to change. Some cartridges omit the entire new game table.
- **Reset all** restores values from the loaded file. **Save new .gba** requires a new filename. The copy contains only the applied changes. The editor never runs the engine, writes into an existing file or changes the module project.

The reader checks the GBA header sum, FFKeymaker engine and pack markers, form, size, part boundaries, map sections and new game layout. It reads compressed graphics for the current view. It checks stack limits and HP, preserves the engine and section lengths, and parses the edited bytes before saving. These checks cover the editable records. They cannot authenticate a ROM or test the engine, dialogue, events or game balance. Use your own trusted builds.

## When to return to the source

For new maps, additional actors or chests, new graphics, new dialogue, scripts or rules, open the original module folder in FFArchitect. Build a new local module and run FFKeymaker on that copy. Reapply any cartridge-only changes you want to keep. A ROM lacks the original tables, artwork and source identifiers needed to reconstruct a complete project. F9 remains a test of the module in FFSeraph.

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

Replace `--step RIGHT` with `--ask RIGHT` to face a solid chest or stationary
solid NPC beside the starting square. The check verifies the NPC's first
dialogue page or the chest's reward and a second attempt to collect it.
Use a different direction to test the other side of the same starting square.

## Local assessment

The form 8 field editor was tested on a local III Pixel cartridge in mGBA
0.10.5. On map 11, a two-square paint operation changed the ground and
collision. An NPC moved to (6, 12), used figure 61 and spoke the copied
page 230. The chest at (8, 12) gave four of item 3 once. The starting frame
matched FFKeymaker's screen reader across all 38,400 pixels. A second
copy allowed a step east, blocked the next step and awarded 850 gil.

Checked against FFKeymaker `f4ef9e1`, including `docs/architecture/gba-pack.md`, the builder, and its independent screen reader.

- The local III Pixel build had 352 of the source's 354 maps. Two exceeded the tile budget. FFArchitect opened 352 map previews, 358 people and 415 chests. Sampled background pixels matched FFKeymaker's reader, including flipped tiles. Changing the start square, facing, level, gil and both HP values changed seven bytes in a temporary copy. Its reader returned the edited values and the original stayed identical.
- A separate scale scan of 7,318 maps in 21 installed modules found 4,657 meeting the tile scale requirement. This included all three Slatewatch maps, the first Prism Hall map, 5 of 11 IX maps and 4 of 1,655 Dimensions maps. None of the three Sunstone Court maps, IV PSP maps or V Android maps met it. The scan found omitted map features on 1,634 Dimensions, 29 VI Advance and 6 V Advance maps. These counts describe the local exports and can overlap with scale failures.
- mGBA 0.10.5 in WSL booted the edited copy at map 11, square (17, 30) facing right. It reported 789 gil, level 3 and 40 of 44 HP. The menu and bag opened, the player returned to the field and stepped east to (18, 30). A second copy started at (7, 12) facing a chest. The first interaction added item 2 to slot 0. The second left the quantity at one, confirmed in the Items page. These are emulator observations of form 8.
