# Shops, random encounters and battles

[Documentation home](README.md) · [Database and dialogue](database-and-dialogue.md) · [Projects and builds](projects-and-builds.md)

Three windows in the **Tools** menu. They have no drafts and no Apply button: a change is in the project at once
and is one step of Undo (**Undo** and **Redo** in the window, or Ctrl+Z and Ctrl+Y). A change that the project
refuses is explained and taken back. **Game → Test play** (F9) shows the result in FFSeraph.

## Which changes the original game can have

| Change | Builds |
| --- | --- |
| What a shop sells, its title, prices | Folder, `main.obb`, test play |
| Encounter rate; battle, weight and place of the areas a map has | Folder, `main.obb`, test play |
| Monsters and positions of a battle, its script, the Auto-battle switch | Folder, `main.obb`, test play |
| **More or fewer encounter areas** | Folder and test play, for **FFSeraph** |
| **More or fewer monsters in a battle, new battles** | Folder and test play, for **FFSeraph** |
| **Inserted, deleted, moved or resized [event commands](event-editor.md#inserting-deleting-and-moving-commands)** | Folder and test play, for **FFSeraph** |
| **[New, copied and deleted events](event-editor.md#new-events-copies-and-deleted-events)** | Folder and test play, for **FFSeraph** |
| **[New messages](database-and-dialogue.md#new-messages)** | Folder and test play, for **FFSeraph** |
| **[New maps and other map sizes](map-editor.md#new-maps-sizes-and-doors)** | Folder and test play, for **FFSeraph** |
| **[Names, descriptions and new records](database-and-dialogue.md#names-and-new-records)** | Folder and test play, for **FFSeraph** |

The last seven make a file longer or shorter. The line at the bottom of each window then says that the project is for
FFSeraph and why, the build report says `"target": "ffseraph"` with the reasons, and **Build main.obb** refuses it.
Undoing those changes makes the project fit the original game again.

## Shops

**Tools → Shops...** lists every shop of the game by place and title. The game has no table of shops: each one is an
Open shop command in an event, and the same shop often stands in several events.

- **Add, Replace, Remove, Up, Down** change what the selected shop sells, 1 to 64 items or 1 to 15 spells. Goods the
  shop has already and key items are left out of the chooser; something without a price is asked about.
- **Price** belongs to the item or spell, so it changes in every shop.
- **Where this shop is** lists the events. Choose whether a change applies to all of them (all or none is changed) or
  only to the selected one.
- **Change title...** picks another message of the chapter. A double-click on a place opens the event.

A shop cannot change from items to magic. For a new shop, copy an Open shop command in one event and paste it in another
([event editor](event-editor.md#inserting-deleting-and-moving-commands)); that is for FFSeraph.

## Random encounters

**Tools → Random encounters...** opens at the map that is open in the editor.

- **Rate** 0 to 255 is how often battles start; the line beside it gives the average number of steps. The first five
  steps after a battle are always safe.
- Each **area** is a rectangle of tiles with a battle and a weight. Areas may overlap. **Click a tile** to see which
  battles can start there and how often each one comes.
- **Draw the selected areas**, then drag on the map, or type X, Y, width and height; **Whole map** does what it says.
  Select several areas with Ctrl or Shift to change them together.
- **Edit battle...** opens the battle; a double-click chooses another one.

The battles offered are those of the map's chapter. At run time the chapter follows the story, which differs on a few
maps (see [upstream findings](upstream-findings.md), U3). Events can also change the rate while the game runs.

## Battles

**Tools → Battles...**, also from the Database, an encounter area or a search.

- **Drag a monster** in the picture, or type its X and Y. The picture is the battle scene, 640 × 384 pixels at its real
  size; the party stands on the right, and FFSeraph's command windows cover the part below the dotted line.
  **Background...** puts a background behind it, only in this window.
- **Add, Change, Remove** monsters, 1 to 8. **Waits until the battle script calls it** keeps a monster out of the
  battle until its script brings it in.
- **Battle script** is a number in `bsc.dat`; **Read the scripts...** lists what it and the monsters' own scripts do.
- **What it does...** opens the [behaviour in battle](battle-behaviours.md) of the selected monster.
- **New battle...** and **Duplicate** make a battle with the next free number of the chapter. Only such battles can be
  deleted, and only while no map or event of the project uses them; the game's own battles are named by many events.
- **Where is it used...** opens Find usages.

With **View → Advanced**, an unchanged battle also shows what FFSeraph's test of all battles found, and
**Check in FFSeraph...** runs that test again. Changed battles are tried with test play.

## Saved projects

Projects with changed encounters or battles use project format 12, which older FFArchitect versions refuse. Shops and
prices need no new format. Battles can be changed only when `form.bin` is the known file, which is the same in the
Android 1.1.9 and 1.2.0 releases.

## What was checked

Checked 2026-12-24 on Linux, with the 1.2.0 extract unless another release is named:

- **The files** (Corpus): `form.bin` taken apart and put together again is byte-identical, 1,887 battles; so are the
  encounter tables of all 1,679 maps and all 190 Open shop commands (101 different shops), in
  1.1.9 and 1.2.0 alike.
- **The original game's own reading code** (Oracle, 1.2.0 library, `tools/oracle_checks.py` on a test build): a
  `form.bin` with 96 new battles and 98 with another number of monsters loads as written, 1,983 of 1,983 battles. The
  map headers of the same build, 60 of them changed and 54 with another number of areas, also load as written, 1,679 of 1,679 maps. This covers
  the two loading routines, not how the game finds the resized files in its archive, so the rule above stays.
- **In the game** (Runtime, FFSeraph 0.3.5): walking on the first world map started a new four-monster battle, with the
  monsters where the editor shows them; the item shop of Lux sold the changed list at the changed price.
- **Not run:** a phone or the original game, and a play-through with changed battles. On Windows only the automated
  tests ran (they pass, 2026-12-24).
