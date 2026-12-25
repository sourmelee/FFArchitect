# Making a game of your own

[Documentation home](README.md) · [Map editor](map-editor.md) · [Event editor](event-editor.md) · [Database and dialogue](database-and-dialogue.md)

A game of your own has its own maps, party, story and end, and uses the graphics, sounds, items, spells and rules of the
game files you opened. It is for [FFSeraph](https://github.com/sourmelee/FFSeraph); the original game cannot load it.
Your files are never changed. A finished game contains data of the original, so it is for yourself: do not pass it on.

A way through:

1. **New game**: the first map, the party and the opening text.
2. **Maps**: new ones and doors between them ([Map editor](map-editor.md#new-maps-sizes-and-doors)).
3. **Events** on the maps ([Event editor](event-editor.md)).
4. **Items, spells, monsters** of your own ([Database](database-and-dialogue.md)), then
   [shops, random encounters and battles](shops-encounters-battles.md).
5. **Test play** from New Game as often as you like (F9).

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

## What was checked

New game, 2026-12-25 on Linux with the 1.2.0 extract:

- **The files** (Corpus): a start with five characters, items, spells and text reads back unchanged, and the original
  start comes back without an edit.
- **In the game** (Runtime, FFSeraph 0.3.7 in development): New Game with and without opening text; party, rows, jobs,
  levels, equipment, gil and items as set.
- **Not run:** Windows, a phone. The original game cannot load such a project.
