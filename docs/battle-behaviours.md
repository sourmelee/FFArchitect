# What monsters do in battle

[Documentation](README.md) · [Shops, encounters, battles](shops-encounters-battles.md)

**Tools → What monsters do in battle...**, also **What it does...** in the Battles window and **What it does in battle...** in the
Database. Choose a monster on the left; its behaviour is on the right, as lines that are done from the top to the bottom:

```text
When HP is at most 50 %:
    When own number 1 is 0:
        Own number 1 is set to 1
        Say (bottom): "Now I am angry!"
    Aim at one of the party, by chance
    Use one of: Attack 50 %, Fira 50 %
    It is done here
Aim at one of the party, by chance
Use one of: Attack 90 %, Goblin Punch 10 %
It is done here
```

A behaviour has up to five parts: **On its turn**, **When the battle starts**, **When it was hit**, **On its turn while confused** and
**When it falls**. All 640 behaviours of the game can be read and changed this way. A project with a changed one is for
[FFSeraph](projects-and-builds.md).

## The quick way: ready-made

**Ready-made...** asks a few questions and writes the lines, which can be changed afterwards like all others:

| Ready-made | What the monster does |
| --- | --- |
| Attacks, and sometimes a spell | The whole turn: choose someone, use one of several things by chance |
| A strong attack when its HP are low, once | Says something, then hits harder than usual, one time |
| Another way to fight when its HP are low | A second phase |
| A special attack every few turns | The other turns stay as they are |
| Strikes back | Hits the one who hit it, by chance |
| Says something when the battle starts | A text before the first turn |
| Last words | A text before it disappears |
| Runs away | From some turn on, by chance; it gives nothing then |

**Do as another monster...** takes the whole behaviour of another monster, and **The game's again** gives yours up.

## Line by line

- **Add a step...** puts a line before the selected one; the line **…** is the end of a block. Double-click a line to change it. **Up** and
  **Down** (Alt and an arrow key) also take a line into a condition and out of it. **Copy** and **Paste** work between monsters.
- **Add a condition...** makes a "When": its HP, which of its turns it is, chance, what hit it, who is in the battle, a status, switches and
  numbers. **Change...** adds more conditions with **And...**; all of them have to be true. **Otherwise...** adds what is done when they are not.
- **It is done here** ends the turn. Without it the lines after the "When" are done as well.
- **Aim at** decides who the spells and attacks after it are for.
- **Texts** are typed in. The game's own 673 can be chosen too. The window at the bottom waits for a key; the line at the top goes by itself.
- **Numbers and switches**: every monster has 16 *own numbers*, which start at 0 in each battle and which two monsters of a kind do not share.
  *Battle numbers* and *battle switches*, 128 of each, belong to all monsters of a battle together; use 64 and above, the game's own monsters
  use lower ones.

Lines without a form of their own, such as movements and light effects of the game's bosses, have a name and their plain numbers. They can be
kept, moved, copied and deleted; changing their numbers is for people who know the
[battle scripts](https://github.com/sourmelee/FFOracle/blob/main/docs/formats/battle_scripts.md).

A line under the list says what will not work: a monster that never does anything on its turn, "who hit it last" before anyone hit it,
and, when FFSeraph is installed, spells and steps that it cannot do yet. A repeat that can never end is refused.

A [new monster](database-and-dialogue.md#new-items-spells-monsters-and-abilities) starts with the behaviour of the one it is a copy of.
**Compare** shows changed behaviours in words and takes them back or over, and **Find usages** names the monsters that use a spell or an item.

## Saved projects

Projects with changed behaviours or new battle texts use project format 20, which older FFArchitect versions refuse.

## What was checked

Checked 2026-12-25 on Linux, with the 1.2.0 extract:

- **The files** (Corpus): all 640 battle scripts of monsters are read as lines and made to scripts again. Both were run in FFOracle's
  reference interpreter, 40 times each part with the same chances: every step came in the same order. 297 scripts are the same byte for
  byte; in 32 the new script is more than 15 % longer, because lines that two ways share are written twice. 478 behaviours are in words
  from top to bottom, the others have some lines with plain numbers. None of the other scripts in the file changed.
- **In the game** (Runtime, FFSeraph 0.3.9 in development): two goblins with a text at the start, a second phase, striking back and last words, each
  on its own; a goblin that counts its turns, casts Fire on all with 300 %, turns into another monster with other music on its second turn
  and runs away on its third; one that looks at its own status and at the HP of a party member, and that ends the battle as won when it
  was hit.
- **The editor**: 726 tests on Linux (Tk 8.6) and on a Windows Python under Wine; the retail checks on 1.2.0.
- **Not run:** a real Windows computer, a phone, and the original game (its builds refuse such a project).
