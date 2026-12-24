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
Other fields, text, record
counts and unknown data are not edited. Changes are staged in the project
and applied only to a new build folder; they can affect game balance or
behavior and have not been tested on Android devices.

## Battle formations

Choose **Database → Battles → Formations → Open formations workspace...** to browse the decoded bank-aware
formation catalogue. The canvas supports fitted or fixed-scale native
coordinates (0.25×–4×, centered inspection origin). Click a member on the
canvas or choose its row to inspect its ID, native X/Y, flags and image
sheet. Turn Sheets off for marker-only display. Missing graphics fall back
to markers, and out-of-viewport members are counted instead of clamped.
Thumbnails show bounded source monster sheets, not verified battle poses,
camera coordinates or sprite anchors. Choose **Start draft** in the standalone browser to experiment with an existing
formation. Drag a member at fixed native scale, or choose **Edit member...**
to set its monster ID and signed 16-bit X/Y values. The session draft retains
member count and flags, and checks the original `form.bin` fingerprint before
edits and history operations. Undo/redo is local to the draft; closing or
Discard removes it after confirmation. **Validate** constructs a candidate
in memory, requires a complete exclusive record within its native bank,
rejects shared offsets, and checks that FFOracle reparses the entire catalogue
with only the intended member changes. It reports changed bytes and record
boundaries. It never writes a file. No project edits, native writes or
build changes are made. The **References** tab lists where the selected formation is named in map data. Choose **Scan maps** to read every indexed map's random-encounter areas (rate and cell rectangle) and the effective Start battle (0x50) commands, including staged project edits. The bank is the map's pack group, shown as a candidate association. Indirect Start battle operands are counted but not resolved, and references to formations absent from the catalogue or maps that cannot be read are reported. No reference does not mean the formation is unused, and the step-based area roll (common event 262) is not simulated. Double-click a row or choose **Open in map editor** to recheck it and open the event's command block or outline the area. Choose **Background...** to select a source `btlbg<ID>_<variant>` image as a visual reference beneath the formation; Clear removes it. This is a session-only illustrative background, not the native camera or an inferred encounter association. Party previews and persistent authoring remain future milestones. Formation operand selection remains read-only.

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

## Experimental dialogue authoring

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

