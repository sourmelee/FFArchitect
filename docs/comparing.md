# Compare: what changed, and back

[Documentation home](README.md) · [Projects and builds](projects-and-builds.md)

**Tools → Compare...** lists everything that is different between your project and another version, by map, event,
record, message and battle. It keeps up while you go on editing.

## With what

- **The original files:** everything your project changes. This is where the window starts.
- **The last saved version:** what you did since you saved. It is offered once the project has a file.
- **Another project or version...:** any `.ffarchitect` file, for example an older copy or a friend's project for the
  same game files.
- **Another extracted folder...:** the files of another release, a folder made with **Build folder**, or files that
  another tool changed. Reading a whole folder takes up to a minute; the window stays usable.

## Reading the list

The left column shows the other version, the right one your project. **Search** looks through names, places and both
values. A click on a change shows both sides below, with the lines that differ marked:

- **Tiles:** the map twice, scrolled together, with the changed places framed. **Next place** jumps from one to the next.
- **Graphics and monsters:** their pictures.
- **Commands:** in the words of the event window, with every value under them. Commands behind an inserted or deleted
  one still count as equal when they only have other numbers.

**Open** or a double-click goes to the place in the editor. **Save as a list...** writes all changes to a Markdown text,
handy for release notes. The list contains texts of the game where you changed them.

## Putting something back, or taking it over

Select changes or whole branches (Ctrl and Shift select several) and press **Put back the original**, or **Take from ...**
with another version. That is one step of **Undo**, and it is all or nothing: if one change cannot be made, the window
says why and leaves the project as it was. Undo elsewhere takes back your last step; this takes back any step.

When an event has commands added, removed or resized, **The whole command list** stands above them. That line can be put
back or taken over; it brings all commands of the event. A changed value of a single command can still go alone.

**The map** with "made from ..." is a new map, and **Size, properties and tile marks** stand together in one line; both can be put
back or taken over. The size only goes when the events of the project fit on it.

**What a monster does in battle** is one line for each monster, and both sides are shown in words. **New records** of a database table stand in one line and go together; names and descriptions have a line each. New
records that the project still uses are not taken away.

When events were added or deleted, **The whole list of events** stands above the map's events. It can be put back or
taken over between versions of the same folder and brings every event of the map with it; a single added or deleted
event cannot go alone.

Some differences can only be looked at, because FFArchitect cannot make them yet:
map sizes, songs and tilesets, and names inside `boot_data.dat`. They appear only when you compare with other files.

## What it covers

Every byte of a map, a database record, an English message and a battle belongs to something in the list. What is not
taken apart (pictures, sounds, texts in other languages, scripts) shows as one line for the file, saying only that it
differs. A folder with the raw `.dat` files and one with the `.png`, `.ogg` and `.msd` made from them count as equal.

Checked 2026-12-24 on Linux with the 1.2.0 extract: 3,333 random changes on 120 maps, in the database, messages and
battles were all found, also in a built folder; putting them back left an unedited project, and taking them over from the
project or from the built folder gave the same project again. Between the 1.1.9 and 1.2.0 files only `system_message`
differs. On Windows only the automated tests ran (they pass, 2026-12-24).
