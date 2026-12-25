# Event editor guide

[Documentation home](README.md) · [Map editor](map-editor.md) · [Project safety](projects-and-builds.md)

Values of events and commands are changed in place: protected bytes and unsupported fields stay as they are. Commands can also be [inserted, deleted, moved and copied](#inserting-deleting-and-moving-commands), for FFSeraph. Inspect the event and choose the correct record before making changes.

## Event window

Double-click an event in the **Events** list, double-click its rectangle on the
map (Events tab), or choose **Edit event...** to open the event window. It
gathers the event's page in one place, RPG Maker style:

- **Conditions** lists the enabled appearance conditions in words. **Edit
  conditions** opens the **Conditions** tab of the window, with switches, a
  variable, item, party member and timer.
- **Graphic** shows the representative frame; **Change graphic...** opens the
  sprite picker (character events only).
- **Starts** changes how the event starts, as in the dock.
- **Movement at the start** sets the initial movement, facing, speed and wander
  frequency in place (character events only).
- **Commands** is a ◆ list coloured by category. If / Else / End and yes/no
  branches are nested when their verified targets allow it (ScriptIf jumps to
  its target when the condition fails; FFOracle `formats/events.md`).
  Conditions, switches, variables, items, shops, sounds and calls read as words
  with their names ("If switch 1:82 (Bridge open) is off", "Items: Potion +1",
  "Treasure: Potion (switch 3:16)"). Any other branch is shown as a jump, with a
  ■ label row at its destination. Routes read as words too ("Move the player:
  walk down x2, face left").
  Show message and yes/no rows quote the English text from the
  story bank of the map's pack group, the same bank the message editor uses;
  at runtime the bank follows the active scenario, which differs on a few
  maps. The Block column gives each command's packet index.

### Editing a command in the window

Select a command: its values appear under the list. Double-click or Enter goes to
the first value. **Apply** writes them as one undo step, **Revert** drops the draft.
**Open message...** and **Choose on map...** appear for dialogue and direct map
transfers. Selecting another command, closing the window, opening another map and
saving ask or refuse while something is not applied. With **View → Advanced** on,
the raw bytes, the operand layout and FFSeraph's support are shown as well.
**More tools...** opens the command tools window at the same command: filters,
search, copy and paste of values, templates, sequences and branch navigation.

**Where used** lists what the command refers to (a switch, item, map, sound, ...)
and opens [Find usages](finding-things.md#find-usages) there; **Listen...** appears
for songs, jingles and sounds. **Where is this event used...** at the bottom of the
window finds the commands that move, show, change or call the event.

### Inserting, deleting and moving commands

The ◆ rows without text are the places at the end of a branch and of the event.

- **Insert...** (Ins), or a double-click on a ◆, opens the list of commands with a search. The new command goes before
  the selected row. It is a draft first: set its values under the list and choose **Insert**, or **Cancel**. **If**
  (switch, variable, item held; with or without Else) and **Ask yes or no** come with their branches. **Chosen at
  first** says whether the hand points at Yes or No when the question opens.
- **Delete** (Del), **Cut**, **Copy**, **Paste** (Ctrl+X, C, V) and **Move up**, **Move down** (Alt+Up, Alt+Down) work on
  the selected rows. Ctrl or Shift selects several. An If or yes / no always goes as a whole; select its **Else** row
  and delete it to drop only that branch. Moving goes row by row, into a branch and out of it again.
- A copy can be pasted into another event or map of the same project. That is also the way to a second shop, battle or
  other command that the list does not offer. Its event and message numbers stay the same and can mean something else
  on another map; the window reminds you.
- **Number of steps...** makes the route of a Move actor command longer or shorter, 1 to 32 steps. New steps are pauses.

Jumps, branches and calls from other events on the map go on leading to the same commands; only their numbers change.
A command put before the destination of a jump also runs after that jump. When something leads to a deleted command, the
window says so first, and it goes on with the next command. A few calls read the starting block from a variable; for
an event that is called like that the window warns, because it cannot correct such a number.

**Nothing (goes on with the next block)** is a jump to the next block. A new Else starts with one, because the game's
format has no place for an empty Else; it can stay there.

**This is for FFSeraph.** The map gets longer or shorter, so the project is then for FFSeraph: test play and builds for
FFSeraph work, builds for the original game do not ([targets](shops-encounters-battles.md)). The window says so
before the first such change. When every command has its old place and size again, for example after Undo, the project
fits the original game again. Such projects use project format 13.

### Replacing a command

**Replace command...** opens the same list for the selected block. A command of exactly the block's size also fits
builds for the original game, which are written in place; **Show commands of another size** offers the others, for
FFSeraph. The new command starts as a draft: values that have no safe default (which event,
map, item, song, ...) are empty until chosen, an actor starts as the event itself or
the player, and a destination as the next block. **Do nothing** switches a 3-byte
command off. Undo brings the old command back.

Every command on offer has an opcode, length and fixed bytes that the game's own
events use (checked on the 1.2.0 files). Replacing a command that decides what runs next (If, yes / no, choice,
jump, call, end) asks for confirmation. Choice, battle, shop, caption,
actor graphic and actor property commands are not on offer; existing ones stay
editable and can be copied. A project with a
replaced command needs this FFArchitect or a later one.

One event window is open at a time; it follows edits and closes when the map or
project changes. FFD events have a single page.

## New events, copies and deleted events

In the **Events** dock, or with a right-click on a tile of the map while the Events layer is shown:

- **Ready-made events** (a chest, a talking character, a shop, a boss and so on) come from a short form:
  [Making a game of your own](making-a-game.md#ready-made-events).
- **New...** also makes an event without commands at the tile: **an empty character**, which the player talks to, or **an
  empty place to step on or examine**, which has no graphic. Its window opens, and everything about it is edited as for any other
  event: graphic, how it starts, conditions, movement, commands.
- **Duplicate** puts a copy of the selected event beside it. **Copy** and **Paste** do the same over any distance, also
  onto another map of the project; right-click the tile to paste there. On another map the event, message and switch
  numbers in its commands stay the same and can mean something else; the editor reminds you.
- **Delete** takes the selected event off the map. When commands of other events on the map move it, show it or call
  it, the editor lists them first: the original game stops at some commands whose character is missing.
- **Move the selected event here** in the right-click menu replaces the old right-click that only filled in a position.

Each of these is one step of Undo. New events are marked **· new** in the list.

What to know:

- A new event is the last one of the map and gets the next free number (125 is the player's and is skipped).
- A new event is always made from one of the game's own events: the copied one, or for **New...** the commonest plain
  character or place of the game's files, with its conditions switched off. The bytes of an event that FFArchitect does
  not understand are taken from there and never invented. A new character starts with the graphic of that event
  (choose another with **Change graphic...**), blocks the way and turns to the party that speaks to it.
- The rectangle of an event keeps its size; a new place is one tile.
- A map can have 255 events and 63 characters (the game has 64 places for characters, and the player needs one).
- Common events (map 10000) are the same in every chapter and cannot be added or deleted here.
- After deleting, the events below move up one entry. Their numbers stay, and so do their names and edits.

**This is for FFSeraph**, like [inserted commands](#inserting-deleting-and-moving-commands): the map changes its size,
so test play and FFSeraph builds work and builds for the original game refuse the project. The editor says so before
the first such change. Such projects use project format 14. **Compare** shows added and deleted events and puts the
whole list of events of a map back, or takes it over from another version of the same folder.

## Editing events and commands

In **Events**, select an event from the list or click its cyan rectangle on
the map. The selected rectangle is yellow; the red dot marks the stored
actor spawn offset. Enter X/Y and choose **Move event**. The rectangle and
actor spawn move together; scripts and conditions do not change. Movement
is limited to positions where the rectangle and stored spawn fit the map.
Character events show representative sprite frames on the map and in
their details; use **Show actor graphics on map** to toggle the overlay.
Choose **Change character sprite...** to preview and select an extracted
`fldchr` image and variant for an existing character event. The image must
be present in the source folder. The event's animation, scripts and
conditions are unchanged and can override its appearance at runtime.
The count shows how many character events have a usable frame. Conditions,
facing, animation timing, offsets, script effects and visibility are not
simulated, so this is not necessarily the in-game appearance. Events can
overlap: use the list to select the intended record. Choose a
named start trigger and select **Apply trigger** to change how the event
begins. Hit triggers require a character event; the player-hit trigger also
requires the actor to have an action running. An unrecognized original trigger
is displayed and preserved until changed. **Moving an event or changing its
trigger can change or break story progression**; automatic and parallel events
can repeat.
**Appearance conditions...** edits up to two switch conditions, one
variable comparison, item, party-member and script-timer conditions.
All enabled conditions must match. Switch and variable numbers use their
raw bank and index, not project-wide names. Party matching includes the
original's unusual member-count and character-0 behavior. Timer thresholds
use ticks, with original comparisons including a 15-tick window. **FFSeraph
currently does not support item or timer appearance conditions**, and its
party condition does not implement every original quirk. Original unsupported
values remain unchanged unless replaced.
**Movement settings...** sets a character event's initial facing, stand or
wander mode, speed and wander frequency. Rectangle-bound wandering uses the
event rectangle; scripts may override these initial settings. Frame counts
describe retail defaults and may differ with modified constants. Original
unsupported values are preserved until replaced; the static preview does
not simulate the selected movement.
Choose **Event commands...** to browse the event's existing blocks by
category. Select a block to see its description, raw bytes and adjustable
operands. Currently supported edits are message and yes/no message IDs, the answer chosen at first,
selected movement steps, direct switch numbers and actions
(not their bank), wait and fade durations, direct music, sound and jingle IDs,
direct money, inventory and HP/MP operands, selected constant and bulk
variable values, and actor movement speeds and pixel offsets. Supported
movement routes also offer direct actor IDs and additional walk/turn actions.
Recognized route steps can also be changed to diagonal movement, pauses,
altitude changes, random turns, speed, frequency, opacity, poses or
visibility actions. Unsupported steps, including jump markers, are preserved;
changing surrounding steps can still alter jump behavior.
Button-wait commands let you choose directional buttons and the destination
variable within the existing bank; unlisted button bits are preserved by
the chooser. A zero mask would wait indefinitely and cannot be newly set.
Map diagnostics also warn about destinations outside nominal variable
banks or destinations that the reference model does not write.
Screen fades offer fade-in or fade-out direction; music fades offer a wait
option. Screen flash duration units are two frames each. A zero-duration
screen fade or flash does not finish normally and can block an event.
Additional controls cover equipment and job changes, learning or forgetting
abilities, magic and jobs, level and JP, timer modes, actor visibility and
collision, map-name IDs and fade colors. Where source names are available,
select named characters, items, jobs, abilities or spells from a dropdown;
numeric IDs can also be entered. Actor choices list character events on the
current map. Direct map transfer and player-position commands offer map,
coordinates, layer and facing controls; map names are from the current
source bank, while actual destination selection still depends on runtime
state. Some variable destinations and arithmetic operations can be edited.
Conditional comparison operators and literal operands, message choice
values, status masks and direct battle setup parameters are also adjustable;
condition, choice and cancel branch destinations are preserved.

**Jump and RandomJump destinations** are editable: pick an existing block
or **End of script** (the block count; the original ends the script for any
destination at or past it). A changed destination must lie in that range,
and a Jump to its own block is refused because the original runs commands
until one waits, so it would freeze the field. A RandomJump choice that
returns to its own block, or a backward jump over blocks with no command
known to wait, call, end or branch, asks for confirmation. Original
destinations are never rejected, even when out of range.
The status-mask **Choose...** button selects named effects and preserves
unlisted bits. A negative event status mask is sign-extended by the game,
so its high bit affects status bits above the 16 shown.
Party commands can adjust existing available-member lists, five lineup
slots and their values, direct join/leave operands, and active party side
and item bag (0–2). Lineup changes clear all eight party slots first;
lineup and join/leave commands can revive party members. Party values retain
their numeric representation because their full meaning is not established.
Direct event calls offer map event choices or numeric common-event IDs and
a starting block; the destination is not validated against runtime state.
Recollect memory counters, message skipping and forced equipment changes
are also adjustable where their operands are direct.
Use the mouse wheel or keyboard focus to navigate long edit forms.
Operands a command reads from a work variable (bank 2) appear as
**"… variable"** fields (0–31) holding the variable number; the mode or
mask byte that selects this is protected, so an edit never turns a constant
into a variable or back. Covered: switches (0x04), money (0x07), items
(0x08), BGM/SE/jingle (0x35/0x36/0x75), event calls (0x66) and the actor of
Start actor action (0x68). Other unsupported layouts remain read-only.

**Actor commands.** Set actor position (0x20) edits the actor and the
layer, X, Y and facing the command sets (unset values keep the actor's
current ones; X and Y are clamped to the map by the game; the height byte is
protected because the original never applies it). Change actor graphic
(0x5A) edits the image values in mode 0, or the source character, party
slot or actor in modes 1–3. Change actor properties (0x7A) edits the values
of the flags the command already changes and the optional bytes it already
carries; which flags and bytes are present is protected because it sets the
packet length. Picking a 0x20/0x5A actor that is not a character event on
this map (or the player, 125) asks for confirmation: the original does not
check it, and a missing actor crashes the game.

**Map and screen commands.** Show map name (0x02) shows the current name or
sets a name ID first (every retail use only shows it). Fill map rectangle
(0x2F) edits size, layer (0–2 tiles, 3–5 attributes of layer n − 3),
position and value, or their work variables; a rectangle reaching past the
map asks for confirmation because the original does not clip it. Change
palette (0x27), Tilt camera (0x43) and Change map options (0x64, the value
of each option the command already selects; 0x100 is the camera clamp) are
editable in place.

**Effects, captions, filters, shakes and shops.** Show effect (0x25) edits
the effect, its draw order and variant, and each side's actor (a mode of 0)
or position; its wait and auto-release flags are offered only when the
placement bits keep them (otherwise the game keeps only "wait"). Show
caption (0x01) edits the message, timing, box, alignment, spacing, wait and
both colours. Set screen filter (0x96) edits kind and colour (strength is a
float and stays protected). Shake screen (0x2C) edits its state, wave,
duration, amplitudes, periods, wait and listed actors. Open shop (0x4F)
edits the title, the entry count (later slots are cleared by the game) and
the item or spell IDs; the shop type stays protected. **Tools → Shops...** is
the easier way ([guide](shops-encounters-battles.md#shops)).
Editing a value preserves command count, order, packet lengths and unlisted bytes;
even supported changes can alter or break story progression.
Undo/Redo operates per pencil tile, entire fill or rectangle, event move,
trigger, appearance, movement, command, database form or message change; history is session-only.

## Event graphics and map navigation

Representative event sprites now retain their decoded animation-part origin.
The map overlay positions the cropped frame at the actor's initial spawn
anchor plus that origin, not at an invented bottom-center anchor. This
corrects a source of sideways or vertical displacement for multi-tile gates
and other asymmetric sprites. The overlay still does not simulate scripts,
conditions, live animation, draw order or perspective. Use Back/Forward
in the map browser to navigate previously visited maps; history is local to
the open project/session and respects unapplied map/event draft prompts.

## Searchable selectors and map navigation

Use **Browse...** beside named database and event operands to search by
name or ID. Story-message references show existing text/speaker from the
candidate map bank; choose the correct bank when runtime state differs.
The message editor can search existing messages by text and speaker.
The sprite browser shows a representative preview for each selection.
Use Find event and Locate on map to navigate, double-click an event list
entry to open commands, middle-drag to pan, and right-click a tile in Event
mode for a menu with new events, pasting and moving the selected event there.
Raw numeric input remains available where encoded IDs or runtime references
are unresolved.

## Event branch graph

Open **Branch graph** from an event command window to inspect known
explicit local references alongside the normal command list. Nodes are
ordered by packet index, with no inferred sequential execution arrows.
Forward, backward/self and out-of-range branches are distinguished;
references to another page are shown as labeled stubs. Select a block
to inspect incoming/outgoing references and raw bytes, locate a valid
reference or open its command using existing guarded navigation. Event
calls show encoded operands, not resolved runtime targets. Jumps that end
the script are drawn violet as "→ end". With an unapplied destination draft
in the command window, **Branch graph** opens a preview: the new destination
in green, the previous one grey and dashed; nothing is applied from it. The
graph is paginated (24 blocks per page) and read-only; it is not a full CFG,
reachability proof, or safe structural relocation analysis.

## Global dialogue and event command search

Use **View → Search all story dialogue** or **Search all banks** in the
message editor to search across the effective English story banks by
speaker, text or bank:ID. The search reads each bank once, reports missing
or malformed banks and undecodable records, and opens the exact selected
record in the existing editor. Applied project edits are included; unsaved
form drafts and experimental appended records are not indexed. Existing
draft protections remain in effect.

In an event command window, **Search all event commands** searches the
entire current event irrespective of its category filter. Search by
operation, category, block number, decoded operand names and values,
available named references, descriptions or raw hex. Jumping uses existing
source/packet checks and draft confirmation. Search does not edit packets
or interpret unsupported bytes as known operands.

## Event command operand clipboard

In an event command window, select an existing supported command and use
**Copy operands**. Select a compatible existing command and use
**Paste operands**, review the draft, then choose **Apply command edit**.
Copy requires an applied command, not an unsaved draft. Pasting never
inserts, deletes or relocates packets; opcode, operand schema, length and
protected bytes must match. The clipboard is session-local and restricted
to its original project and map; explicit branches and calls stay within
the original event. IDs are not remapped. Existing source checks, warnings,
write authorization and undo/redo remain active. Switching projects clears
the clipboard.

## Reusable command templates

Use **Save template...** in an event command window to name and categorize
the selected applied command. Generic presets support Wait, Fade screen,
Flash screen and Fade music. Map-bound actor presets support movement speed,
visibility, collision, horizontal offset and vertical offset. Select an existing compatible command and use
**Load template...** to search the matching presets. Review or adjust the
populated draft and choose **Apply command edit** to commit it through the
normal write gate, diagnostics and undo history. Use **Delete template...**
to remove a local preset without altering the current draft or native data.

Templates are stored in the local `command-templates.json` beside workspace
preferences, outside the asset folder and editor checkout. The bounded
library stores a name/category, opcode, protected-layout/schema fingerprint
and verified numeric operands, not raw packets, game assets or project
paths. It supports up to 128 presets and 256 KiB. Writes use atomic
replacement, a stale-content check and an OS-locked sidecar
(`command-templates.json.lock`); reopen the library if another writer holds
the lock. Do not delete the lock sidecar while an editor is running.

Generic timing/effect presets may be reused across maps or projects when
the exact protected layout and schema match. Actor presets retain the
original map key, chunk and index fingerprints and require a unique direct
character-event ID (1–254) from the effective event headers at capture and
load. No runtime actor existence is guaranteed. The library uses schema
version 2 when actor contexts are present and continues to read version 1
for generic presets. Existing command blocks are required; templates cannot
insert or relocate commands. Branches, calls, indirect targets, unknown
layouts and legacy out-of-range values remain excluded. Loading is draft-only;
review any subsequent operand changes through the normal editor. No IDs are
remapped, and behavior is still subject to runtime state.

## Reusable command sequences

Select an existing command block and choose **Sequences... → Save sequence
from selected block**. Choose 2–32 consecutive native blocks, then give
the sequence a name and category. Every block must be a supported command
template; unsupported packets, branches and calls are rejected.

To reuse it, select a destination starting block and choose **Sequences...
→ Apply sequence at selected block**. Only sequences matching every
destination opcode, length, operand schema, protected layout and actor
context are offered. The complete sequence must fit existing blocks.
The parameter dialog lets you adjust each supported operand, reset to saved
values, or substitute every captured occurrence of a direct actor together.
Actor choices are limited to unique direct character events on the original
map. These changes apply to this invocation only and do not rewrite the
saved sequence. Choose **Review changes** for the separate scrollable review
of changed operands and newly introduced command
warnings. Cancel leaves the project unchanged. Confirm applies all changes
atomically, through the ordinary fixed-packet write gate, in one undo
step. Current unapplied command drafts must be resolved first.

The separate local `command-sequences.json` library supports 128 named
sequences, at most 32 steps each, and a 1 MiB document limit. It uses
versioned validation, stale-content checks, a persistent OS-locked
sidecar and atomic replacement. Generic steps are portable; sequences
containing actor steps retain the original map/index/chunk fingerprints
and require unique direct character-event IDs. Delete removes only the
local preset. There is no insertion, deletion, relocation, cross-map actor
remapping or runtime execution guarantee. Both original and substituted
actor IDs must pass the map context checks.
Individual commands can still be adjusted through the ordinary editor.

### Quick behavior presets

Choose **Sequences... → Quick behavior at selected block** to see built-in
recipes that match the consecutive existing commands. Initial recipes are
Open gate, Close gate, Reveal passage with fade, Flash and pause, and Reset
actor offsets. Recipes derive their protected layout from the destination
packets, never fabricate native packets, and use the same parameter editor,
diff review and atomic undo as saved sequences. Actor recipes initially
target the first validated direct actor in the matching blocks; review or
substitute that target before applying. These are operand recipes, not
complete events: triggers, switches, animation, control flow and gameplay
outcomes remain separate concerns. Incompatible block layouts are not
offered. No new blocks are inserted.

## Graphical transfer destination picker

In an existing direct Transfer to map command, use **Choose transfer
destination visually** to search named maps in the candidate bank and
click a tile on the effective static map preview. Apply command edit to
commit the draft. Layer and facing remain unchanged; indirect map or
coordinate operands and ambiguous duplicate map IDs are excluded from
visual selection. Raw editing remains available. The picker does not
verify passability, event state, runtime bank or actual transfer execution.

## Battles in commands

The battle of a Start battle command is chosen from the battles of the map's chapter, with their monsters shown. To
change the battle itself, see [Shops, random encounters and battles](shops-encounters-battles.md).

## What was checked

Inserting, deleting, moving and copying, 2026-12-24 on Linux with the 1.2.0 extract:

- **The files** (Corpus): all 8,391 different command lists of the game come out unchanged when nothing is changed, and
  again after a command was put in at a random row and deleted. Every If and yes / no on offer has the form of
  commands in the game's own events.
- **The original game's own reading code** (Oracle, 1.2.0 library, `tools/oracle_checks.py --check map-areas`): a test
  build with 175 changed events on 60 maps loads as written, all 1,679 map headers. This covers the loading routine,
  not the event sections themselves or how the game finds resized files in its archive, so such builds stay for FFSeraph.
- **New, copied and deleted events** (2026-12-24): on every map of the 1.2.0 files that has events, copies of its first
  and last event went in and a random event went out, with all others unchanged (Corpus); the game's own lists have at
  most 155 events and 60 characters, with unique rising numbers. The 1.2.0 library's map loading routine reads a test
  build with another list of events on 37 maps, all 1,679 map headers (Oracle; the same limits as above). In FFSeraph
  0.3.5 the item shop of Lux got a new character with a message, a new place with a message and a copy of the
  shopkeeper, and lost the shopkeeper herself: the character spoke, the place answered a step, the copy opened the
  shop and the counter was empty (Runtime).
- **In the game** (Runtime, FFSeraph 0.3.5): the item shop of Lux got an If with Else for a switch, a variable and an
  item, a yes / no question, messages and a five-step route in front of its shop command. Both branches of each If and
  both answers ran as shown in the window, and the shop opened after them.
- **Not run:** a phone or the original game; changed common events in the game; a save made on a map before events
  were deleted there. On Windows only the automated tests ran (those of 0.5.0 pass; new events were not run there).

## Drafts and diagnostics

The command window asks before discarding an unapplied draft when changing blocks, filters, navigating or closing. Apply or discard before saving or building. Old command windows cannot write to a switched project. Event appearance, movement, sprite, position and trigger drafts also block saving/building and guard navigation. Draft protection elsewhere is not comprehensive.

Use **Edit → Check edited maps...** or **Check all map events** to inspect selected known hazards and navigate to findings. Stale findings require a fresh check. Neither the branch graph nor the diagnostics proves reachability, structural relocation safety or runtime behavior. See [compatibility](compatibility.md) for diagnostic coverage.

