# Database and dialogue guide

[Documentation home](README.md) · [Event editor](event-editor.md) · [Project safety](projects-and-builds.md)

## Database

### Record forms (2026-12-24)

Selecting a record fills a form on the right: its fields in groups such as
**Basics**, **Effect**, **Statuses**, **Growth**, **Job levels** or **Drops and
stealing**. Values with names are chosen by name (kind of item, damage formula,
related items, spells and abilities); sets of flags show the names that are set
and open a tick list with **Choose...**; everything else is a number box.
**Apply** stores the changes in the project and the undo history, **Revert**
restores the record, and leaving a record with unapplied changes asks first.

Every byte of a magic, ability, command, item, job and monster record is a
field, named from the FFSentinel schema that FFOracle 0.49 and later carry. The
labels are FFOracle's words; hover a label for the full meaning, the allowed
range, where the value is stored, the confidence and the source. A "?" after a
label marks a meaning below HIGH confidence: the field can still be changed
(owner decision), so check such changes in the game. Writes are fixed-width and
in place; a value outside a field's range is refused unless it is the value the
record already holds. A changed number is not proof of a working change in the
game. With **View → Advanced**, each field shows its byte offset and
confidence, and **Decoded record as text** replaces the form with FFOracle's
decoded record. Sources that are not a verified release show the same forms
read-only.


Select **Database...** in the toolbar to open its own window. The grouped navigation is **Characters** (characters/jobs), **Equipment** (items), **Skills** (magic/abilities/commands), and **Battles** (monsters/formations/animations/effects/backgrounds/textures). Related-record links switch groups automatically. Each record category
has a search box, record list, readable fields and a raw JSON option. Select
an available related record and choose **Open selected related record** to
navigate to it. Character details retain the original source name alongside
the English name. Characters show a front-facing field idle frame; jobs show
the selected character's side-facing battle idle frame; monsters show their
image sheets and items show the icon for their item type. Choose **Preview as
character** on the Jobs tab to change the job preview.
Magic, ability and command graphics are not mapped. Missing or unsupported
graphics are reported in the preview. For planned formation, animation and
effect editors, see the [graphical database roadmap](graphical-database-roadmap.md).

Choose **Edit supported fields...** to adjust the listed numeric fields.
These include character starting job, level, stats and equipment; job growth
and slots; item prices, combat stats and bonuses; selected magic, ability and
command values; and monster rewards, drops and model IDs. Scroll the form to
see all available fields. Related item, job, magic and command IDs offer named
dropdowns where available; type a numeric ID when the desired record is absent.
Magic element and status masks also have named **Choose...** controls.
Item use and equipment flags, elemental properties and status masks, job
side and progression flags, innate abilities, and magic timed statuses are
also editable. Named bit pickers preserve unlisted bits; raw numeric fields
remain available. Changing these values may alter equipment and battle rules.
Names, descriptions and new records have [their own section](#names-and-new-records). Changes are staged in the project
and applied only to a new build folder; they can affect game balance or
behavior and have not been tested on Android devices.

## Names and new records

**Names.** Every record has its English **Name** at the top of the form, and a **Description** where the game shows one.
Change them and choose **Apply**, together with any numbers. The other five languages keep their texts.

**New item..., New spell..., New monster..., New ability...** make a copy of the selected record, as it is in the project
now, with a name of its own. The new record is marked **· new**, is edited like any other, and can be chosen everywhere:
in shops, chests, drops, battles and event commands. **Delete** takes a new one out again, unless something still uses it.

| New | Where it goes | How many |
|---|---|---|
| Item | The game's table has exactly 640 places. A new item takes one that has no name and that nothing uses | 140 |
| Spell | The same, with 512 places. Only spells below number 256 can be learned; those places go first | 36, of them 30 to learn |
| Monster | After the last one, with a copy of the battle script of the monster it is a copy of | 355 |
| Ability | After the last one | 15 |
| Map name | After the last one: **New...** beside **In the game** in the [properties of a map](map-editor.md#new-maps-sizes-and-doors) | Enough |

What to know:

- **Jobs, battle commands and characters cannot be added.** The game knows them by number, in its saves and its program.
  They can be renamed and changed.
- Numbers never move. For that reason only the last new monster, ability or map name can be deleted.
- A new monster fights like the one it is a copy of, until you [change what it does](battle-behaviours.md).
- A new record gets its name in all six languages.
- An own name in **Name / notes...** still goes first in the editor's lists; it never reaches the game.
- **All of this is for FFSeraph**: test play and FFSeraph builds have it, and builds for the original game refuse the
  project. The editor says so before the first such change. Project format 17.
- **Compare** shows names, descriptions and new records, and puts them back or takes them over.

### What was checked for records

2026-12-24, on Linux; the free places again on 2026-12-25:

- **The files** (Corpus, 1.2.0): the texts of all nine tables re-encode byte for byte. None of the 176 free places has a
  name in any language, and no map, shop, battle, record or battle script of the game uses one. Up to 0.7.1 eight spells without a
  name counted as free although battle scripts use them (212, 213, 233, 288, 388, 394, 462, 484): make a spell of your own that has
  one of these numbers again, under another one. 355 monsters with battle scripts and
  15 abilities fit without changing anything else.
- **The game's own loader** (Oracle, `monster-table`): the 1.2.0 library read a build with 60 new monsters, 705 in all,
  as written.
- **In the game** (Runtime, FFSeraph 0.3.5): a new knife was bought in a shop, with its name, description, icon and price; a
  new spell was bought and learned; a new monster appeared with its name, attacked, was beaten and gave its own gil; a
  new map name was shown. A game in which every playable job has a new ability loads and fights. FFSeraph needed no change.
- **Not run:** the original game; casting the new spell; what the new ability does; Windows itself for this change.

## Battles

**Database → Battles → Formations** opens the Battles window, where the monsters, positions and script of a battle
are changed. See [Shops, random encounters and battles](shops-encounters-battles.md).

## Battle animations

Open **Database → Battles → Animations → Open animations workspace...**.
Choose a native bank, record and sequence from `btlanm_sp.dat`, then select
an individual key. The inspector lists native durations, loop records,
texture bindings, sprite regions, part offsets, orientation, color and rotation.
Select a texture slot, enter an extracted image stem and choose **Bind / Preview**.
Multiple slots can be assigned independently. **Browse...** opens the shared searchable source image gallery for the selected slot. For matching bank-0 own-character
records, select a character to bind its native model/palette sheet to slot 0;
this does not simulate job/status-dependent runtime model selection. Other
bindings remain manual. The preview uses a fixed native origin, adjustable
whole-number 1×–4× zoom and explicit viewport clipping; it no longer fits each key
independently. Stored ABGR color is multiplied per channel. Unsupported
orientation/rotation and missing texture slots are reported explicitly. Use Play, Pause, Reset, step buttons or the timeline slider to sample the
native key and loop model from FFOracle. The selectable preview tick rate
is an editor clock, not a guarantee of retail timing. The finite preview
window includes the initial duration and declared loop limits; optional
repeat restarts that window. General automatic binding, full transforms and native editing remain future work. No native files are changed.

## Battle effects

Open **Database → Battles → Effects → Open effects workspace...** to inspect
`btlefc_sp.dat` banks and records. Select a layer, channel and key to see
frame, interpolation, loops and raw value bytes. The timeline displays all channels of the selected layer on one shared native
frame axis. Click a diamond to select its channel and key together. Disable
**All channels in selected layer** to return to the single-channel view.
The overview is bounded to 64 tracks and 4096 keys; oversized or malformed
layers report a diagnostic. Channel identity follows the track's position in
its layer, not the stored channel ID. The inspector does not simulate or
render effect layers, infer spell associations or write archives.

## Backgrounds and textures

Open **Database → Battles → Backgrounds** for a filtered source background gallery,
or **Textures** for the supported background, character, monster and system image
families. The picker lists exact source stems and available DAT/PNG formats, deduplicates
format alternatives, and offers a paged thumbnail gallery. Images are decoded only
for requested previews. The catalogue reads the open extracted source directory;
it does not scan arbitrary binary archives or infer runtime asset associations.
Choosing an image in a standalone gallery does not edit the project.

## Story messages

Select **Messages...** to load an English story message and speaker by bank
and ID; use Previous/Next to browse and **Apply message** to stage changes.
Supported story-message commands also link to this window. Its initial bank
is the selected map's bank, not a guarantee of the runtime bank. A message
ID may be shared by multiple references. Preserve control tags unless
intentionally changing them: formatting, substitutions and rendering are
not previewed. Unapplied drafts must be applied or discarded before saving
or building. Other languages, system messages, record counts and trailing
bytes are preserved; changing a message bank on disk invalidates its edits.

## New messages

A new character needs new lines. Two ways:

- **In the event window**, at a Show message or Ask yes or no command: **New message...** asks for speaker and text,
  adds the message to the chapter of the map and chooses it in the command. **Apply** or **Insert** then uses it.
- **In the message editor**: **New message** adds an empty one to the bank that is shown. Write it and choose **Apply
  message**.

What to know:

- New messages follow the bank's own and get the next numbers, so no number of the game changes. For the same reason
  only the last new message of a bank can be deleted, and only while no command uses it.
- The text and the speaker are written into all six languages of the new record.
- A line break in the text is a line break in the game's window. The editor does not check how many lines fit.
- The bank is that of the map's chapter. At run time the chapter follows the story, which differs on a few maps.
- **This is for FFSeraph**: a bank with more messages is written to test play and FFSeraph builds, and builds for the
  original game refuse the project. The editor says so before the first such change. Project format 15.
- **Compare** shows new messages and puts them back or takes them over.

### What was checked

2026-12-24, on Linux:

- **The files** (Corpus): all 16 banks of 1.1.9 and 1.2.0 take new records, and every record of the game stays as it is.
- **In the game** (Runtime, FFSeraph 0.3.5): a new character in the item shop of Lux said a new two-line message with a
  new speaker, asked a new yes / no question and gave a new answer in both branches.
- **Not run:** the original game, languages other than English, Windows itself for this change.

## Experimental dialogue authoring

The older, separate way, for drafts with six different languages. For new lines in a project use
[New messages](#new-messages).

Open an extracted source and select **Authoring → Experimental dialogue
authoring**. Select a story bank, create and duplicate new records, edit the
six language text/speaker pairs, apply text, and undo/redo draft changes.
Provisional IDs append after the original records. Removing the last new
record preserves earlier IDs. Save or load private source-bound
`.ffdialogue` drafts outside the source and repository.

The experimental export writes a standalone new message bank and report
to a new directory only for the authorized Android core. This is separate
from ordinary project and OBB builds. Native message limits, runtime bank
selection, token rendering and execution still require verification.
Do not replace the original bank.

## Graphics and localized names

Event graphics require the extracted `field_anm.dat` and matching `fldchr`
images; item icons use `sysanm.dat` and `sysimg` images. Doors, save points
and other objects may be tiles, effects or script-controlled rather than
character events; such graphics are not inferred. An unsupported animation
may show its entire source sheet in the event details instead of an overlay.
Job previews also need `btlanm_sp.dat`; character front views use the field
animation type table in `boot_data.dat`.

English names come from the extracted `system_message.msd` (or `.dat`).
Map labels use the name ID stored in the map header, not an inferred location:
an unnamed or missing name appears as **Unnamed map** with its unique ID.
Scripts can change the name at runtime, and multiple maps may share one name.
If the localization file or an English entry is unavailable, character and
other database names fall back to source names; map IDs remain searchable.

For the complete write-authorization contract, see [compatibility](compatibility.md). Keep exported banks private; experimental dialogue export is not a validated in-game installation path.

