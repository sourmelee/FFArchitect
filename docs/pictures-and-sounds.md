# Pictures and sounds of your own

[Documentation home](README.md) · [Making a game of your own](making-a-game.md) · [Map editor](map-editor.md)

A project can have its own tilesets, characters, monsters, battle backgrounds, effects, windows, songs and sounds. They
take the place of the game's, or come in addition. One changed picture is enough, and so is a whole pack made from scratch.
Such a project is for [FFSeraph](https://github.com/sourmelee/FFSeraph). The game's own files are never changed.

## The folder

Your files are in one folder beside the project, *My Game assets*. They have the names of the game: `mc13_1.png` is look 1
of tileset 13, `snd0_4.ogg` is song 4. **Tools → Pictures and sounds...** shows the game's file and yours side by side and
puts files there under the right name. You can also fill the folder by hand; the window looks again when it comes to the
front. **Use another folder...** takes a pack that you made before, also one that several projects share.

| Button | What it does |
|---|---|
| Use my file... | Your file takes the place of the selected one |
| One more look... / One more sound... | Adds a look to a tileset, character, monster or background, or a song or sound with the next free number |
| Take mine out | The game's own file is back |
| Save the game's to draw on... | A copy to change in a painting program. What you leave as it is stays the original's |
| Save an empty template... | An empty picture of the right size with lines where the game cuts out its parts. Nothing of the original is in it, so what you paint is yours alone |

These changes act on the folder at once, so Undo does not take them back.

## What the game accepts

| Kind | Rule |
|---|---|
| Pictures | PNG, with the size of the original. Transparent where nothing is |
| Monsters | Any size up to 512 × 512. Look at the battle afterwards (**Battles**): the picture grows from the same corner |
| Songs and sounds | Ogg Vorbis (`.ogg`), mono or stereo, 8 to 192 kHz. Audacity and ffmpeg write it. Not Opus, not MP3 |

**Loops.** A song repeats from its end to its start. To repeat a part, add two comments to the file: `LOOPSTART` and
`LOOPLENGTH`, both in samples (one second is 44,100 or 48,000 samples, as the file says). In Audacity: *Edit → Metadata*.
The window shows what it found: *repeats from 0:12 to 1:48*.

A song that takes the place of one of the game's also takes the place of its chiptune version, unless you have one too
(`sndc0_4.ogg`).

## Tilesets

**Tools → Tilesets...** (or **What tiles do...** in the Tiles tab) shows a tileset with what its tiles do. Click a tile or
drag over several, then choose on the right:

- **Walking:** free, blocked, counter, in front of the upper layer, shallow, water, damage and so on, and which sides are open.
- **Movement:** stands still, goes round or back and forth, over how many pictures and how fast. The pictures are this tile and
  the next ones of the tileset.
- **Battle background** while the party stands there, and the colour on the small map.

This changes the tile on every map that uses the tileset. For one place on one map, use the
[Walking tab](map-editor.md#where-the-party-can-walk).

**New tileset...** adds a tileset with a picture of your own. It begins with the rules of the selected tileset, for a
picture with the same things in the same places, or with all tiles free. Choose it in **Map properties** or for a new map.
A game can have 48 new ones. Two looks of the same tileset share what the tiles do.

## Test and give away

**Test play** uses your files at once. **Make a game file...** puts them into the file unless you untick it; the form says how
many there are and how large. A picture drawn over one of the game's carries only the pixels you changed, and the rest comes
from the player's own files. All others go in whole, so put in only what you made yourself or may pass on.

Players who have FFSeraph's Mobile look switched on see your pictures as you made them.

## What stays the game's

- The rules: levels, damage, growth and what an ability does are the game's own. Records of the database can be changed or
  added, but the game file still stands on the player's Final Fantasy Dimensions files.
- The movements of characters and effects: which parts of a sheet make a step or a swing.
- Windows: FFSeraph draws them itself, in the colours that the player chooses.
- Letters: the game writes in the font that the player chooses. FFSeraph has one with Greek letters (*Fusion Pixel 12*) and uses
  it by itself for Greek texts.

## What was checked

2026-12-25, Android 1.2.0, on Linux (Runtime, FFSeraph in development): a new tileset with its own picture on a village
map, a picture drawn over a tileset, a monster of 300 × 220 pixels in place of one of 64 × 128, and a new song with a loop,
from the project through the game file and FFSeraph's launcher into the game. The recording of the sound has the start once,
then the loop, and never what comes after it. The same with other pictures as the Mobile look: yours stay. A pack with all 2,137
pictures of the game in other colours: a file of 62 MB, made in half a minute and added in five seconds; maps, characters,
monsters, battle backgrounds of a new game show the pack.

Corpus: all 80 tilesets are read and written byte for byte the same; the templates of characters fit the parts that the game
cuts out. Not checked: effects of one's own in the game, a phone, Windows with real files.
