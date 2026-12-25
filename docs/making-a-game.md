# Making a game of your own

[Documentation home](README.md) · [Map editor](map-editor.md) · [Event editor](event-editor.md) · [Database and dialogue](database-and-dialogue.md)

A game of your own has its own maps, party, story and end, [pictures and sounds](pictures-and-sounds.md) if you like, and
uses everything else of the game files you opened: graphics, music, items, spells and rules. It is for [FFSeraph](https://github.com/sourmelee/FFSeraph); the original game cannot load it.
Your files are never changed. A [game file](#give-the-game-to-others) holds only your own work, so others can play your
game with their files. A built folder contains data of the original: keep that for yourself.

A way through:

1. **New game**: the first map, the party and the opening text.
2. **Maps**: new ones and doors between them ([Map editor](map-editor.md#new-maps-sizes-and-doors)), and
   [where the party can walk](map-editor.md#where-the-party-can-walk).
3. **Events** on the maps: [ready-made ones](#ready-made-events) from a short form, or any other in the
   [event editor](event-editor.md).
4. **Pictures and sounds** of your own, one or a whole pack ([guide](pictures-and-sounds.md)).
5. **Items, spells, monsters** of your own ([Database](database-and-dialogue.md)), then
   [shops, random encounters and battles](shops-encounters-battles.md), and
   [what the monsters do in battle](battle-behaviours.md).
6. **Test play** from New Game as often as you like (F9).
7. [**Make a game file**](#give-the-game-to-others) for other players, or add the game to your own FFSeraph library.

## New game

**Game → New game...** decides what happens when the player chooses New Game. Everything is one step of Undo.

| Page | What it sets |
|---|---|
| Start | The first map and tile (**Choose the tile...**, or **New map...**), and where the party looks |
| Party | Up to five characters. For each: name, job, level, front or back row, equipment, and spells known from the start |
| Gil and items | What the party owns |
| Jobs | Which jobs the player can choose besides those of the party |
| Opening text | Pages on a black screen before the first map, with a speaker when wanted, and music |

- The first map belongs to the first chapter, because New Game always starts there. That chapter has room for
  thousands of maps.
- The equipment lists show what the character's job can wear. After another job, what no longer fits is taken off.
- What a character of the files wears at first does not stay in the bag.
- A character keeps the spells and abilities the files give it; the list says which.
- The window reads its values back from the commands of the first event. When that event was changed by hand in
  another way, the window says so and starts with new values; OK then replaces the commands.
- **The game's own start...** puts the original beginning back.

To try it, choose **Game → Test play...** and **From New Game**.

## Ready-made events

Show the **Events** layer, right-click a tile and choose **Ready-made event** (or **New...** in the Events dock). A form
asks what is needed, and OK puts the event on the tile. That is one step of Undo.

| Event | What it does |
|---|---|
| Treasure chest | Holds an item, gil, or both. Opens once and stays open |
| Character who talks | Pages of text. Can give something once, or say something else when a switch is on. Stands or walks about |
| Something to read or look at | A sign, a book, a well: text when the party stands before it and presses the button |
| Shop | Items or spells, with a title and a clerk. Prices belong to the items and spells |
| Inn | Asks for the price, then the night. The party can wake up in a bed of the map: choose the pillow, where it can get up to one side |
| Resting place | Asks, then heals the party for free |
| Boss battle | Talks, fights (no fleeing), and is gone afterwards; then text and a reward |
| Scene on arrival | Once, when the party comes to the map: it can walk some steps, text, music, a gift. Can also be the end of the game |

- A switch that remembers something (chest opened, boss defeated, scene seen) is chosen by itself among those that
  nothing uses, and gets a name, so conditions of other events can use it: *Defeated: Lampthief*.
- Text becomes new messages of the chapter. Sentences that stand there already, such as *Sundries*, are used again.
- FFSeraph up to 0.3.7 ends the game when the party menu is opened before the first battle of a new game (finding U18, fixed
  after 0.3.7). For those versions, start with a battle.
- FFSeraph up to 0.3.7 shows a small sign on a blank line inside a page (finding U20, fixed after 0.3.7).
- Afterwards it is an ordinary event. Open it to change commands, conditions or the way it looks. A boss and a scene
  bring one or two helpers without a graphic; the list names them.
- After a boss battle the song of the map plays again.
- Doors have [their own form](map-editor.md#new-maps-sizes-and-doors): **New door here...**.

## Give the game to others

**Game → Make a game file...** writes your game as one small file that ends in `.ffgame`. It holds your changes and
nothing of Final Fantasy Dimensions itself. Players add it with **Add game...** in FFSeraph's launcher, which makes the
game from their own files of Final Fantasy Dimensions.

| Field | What it is for |
|---|---|
| Name | Stands on the title screen, in the window title and over the saves |
| Made by, Version, Description | Shown in the launcher; name and version also in the game |
| Title picture | A PNG for the title screen instead of the name. It is shown on black first, then on white |
| Your pictures and sounds | Go into the file. Untick it only when your players get them another way |
| Their saves do not work any more | For a new version that cannot be finished from an old save. Without this mark all saves go on working |
| This is another game | For a project that began as a copy of another game: it gets its own place and saves in the library |

- **Add to FFSeraph** puts the game as it is now into the library of the FFSeraph that Test play uses, without a file in
  between. Do it again after changes; the game is updated and its saves stay.
- The project keeps these details (project format 19). **Save the project** after the first file: that is how the next file
  is known as an update of the same game.
- Text, scripts and map parts that are in the original are not written into the file, only where they are in the player's
  files. The message after making a file says how many bytes are your own.
- Players need the same edition as you if your game changes names or descriptions (items, spells, characters, monsters and
  so on): Android 1.1.9 and 1.2.0 differ in the file with these texts. The launcher tells them.
- Pictures or music that you exchanged by hand in the opened folder are not in the file. Put them into the project with
  [Pictures and sounds](pictures-and-sounds.md).
- It needs an FFSeraph newer than 0.3.7. With own pictures or sounds it needs commit `ef612cc` (2026-12-25) or later;
  a launcher before that says that the game needs a newer FFSeraph. The format is described in FFSeraph's `docs/GAME_LIBRARY.md`.

## What was checked

New game, 2026-12-25 on Linux with the 1.2.0 extract:

- **The files** (Corpus): a start with five characters, items, spells and text reads back unchanged, and the original
  start comes back without an edit.
- **In the game** (Runtime, FFSeraph 0.3.7 in development): New Game with and without opening text; party, rows, jobs,
  levels, equipment, gil and items as set.
- **Ready-made events** (Runtime, FFSeraph 0.3.7 in development, a test room): every kind on Linux, from the first
  word to the end, including a won boss battle and what follows it. Corpus: the switches taken are used by no map of the
  game. Not played there: the ending that goes back to the title screen, and a full party.
- **A village made only in the window** (Runtime, the same FFSeraph): new map, terrain brush, houses copied from another map,
  marks, three rooms, doors, thirteen ready-made events and the New Game window, 81 steps of Undo. Played: standing in front
  of the signs and before and behind the well, all three houses, buying, a night at the inn, chest, gift, rest, boss. The sound
  was recorded and compared with the game's files: the songs of opening, village, battle and victory, the inn's and the resting
  place's jingle, and the sounds of doors, chests and gifts are the right ones, at the right moment, without distortion.
- **Game file** (Runtime, FFSeraph in development, Linux): the village as a file of 14 KB, added by the launcher (as a script
  and as a packaged program) and played; the folder it makes is the same as a build. A new version with the party's tile
  blocked continued the old save; one with the save mark refused it and said why.
  Corpus (1.2.0): a project with a copied map and a new name has 63 bytes of its own; the rest is pieces of the player's files.
- **Not run:** Windows, a phone. The original game cannot load such a project.
