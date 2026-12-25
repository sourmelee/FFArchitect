# Find, name and listen

[Documentation home](README.md) · [Event editor](event-editor.md) · [Database](database-and-dialogue.md)

Four tools in the **Tools** menu. They read the open source and the project's applied edits. They change no game data; only names and notes are saved, in the project file.

## Search everything (Ctrl+F)

One box over maps, dialogue, the database, battle formations, songs, jingles, sounds, common events and the names and notes you wrote yourself (events, switches, variables). Every word must match; a number such as `0:0:503` works too. **Open** or Enter goes there: a map on the canvas, an event in its window, a record in the Database, a line in the message editor, a sound in the sound test. **Where used...** goes to Find usages.

Reading the names takes about a second. **Read again** picks up names and texts changed since.

## Find usages

The left list holds everything of one kind with the number of uses; the right list shows each map, event and block and how it is used ("turns on", "appears if off", "sells", "plays"). Double-click a use to open the event window at that command, or the database record.

- **Kinds:** switches, variables, items, magic, abilities, battle commands, jobs, characters, monsters, maps, events, common events, messages, songs, jingles, sounds, formations, character graphics, effects and commands.
- **All / Used / No use found / Named by me** filters the left list.
- The first scan reads every map (about half a minute on the 1.2.0 files); the window stays usable. After an edit only the changed maps are read again.
- The same window opens from **Where used** beside a selected command, **Where used...** in the Database, the map list, the search and the sound test, and **Where is this event used...** in the event window.

What the scan can and cannot see:

- **No use found is not proof that something is unused.** The program, the scripts of spells and battles, and tables outside the scan can use it as well. What monsters use in battle is in the list, under the monster.
- A value that a command takes from a variable is listed as a use of the variable, not of what the variable holds at run time.
- Chests, warps, battles and inns are common events that read work variables written just before the call. The scan follows constants in script order; it does not follow branches.
- Messages and formations belong to the bank of the map's pack group. At run time the bank follows the active scenario, which differs on a few maps.

## Switches and variables

**Tools → Switches and variables...** is Find usages, opened at the switches. The game has no names for them. **Name and notes...** gives one a name; it then appears in the ◆ command list, in conditions, in the choosers and in searches. A switch that a chest sets is labelled "Chest in ..." until you name it.

## Sound test

All songs, jingles and sounds with FFOracle's titles. **Repeat** loops; **Chiptune version** plays the alternative recording when the source has one. **Listen...** beside a command that plays something opens the sound test there.

FFArchitect ships no audio library. It plays with ffplay (part of FFmpeg), mpv or VLC when one is on the PATH; otherwise the file opens in your default player, and Repeat and Stop are not offered. Wrapped `.dat` sounds are unwrapped into a temporary file; your files are only read. Song and jingle 0 mean "stop" in event commands, and jingle 0 is an empty file.
