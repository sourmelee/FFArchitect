# FFArchitect

Experimental editor for a user's extracted Final Fantasy Dimensions Android
asset folder, built on [FFOracle](https://github.com/sourmelee/ffl-ffd-analysis)
and intended for use with [FFSeraph](https://github.com/sourmelee/ffseraph).
Version **0.1.73**. See [CHANGELOG](CHANGELOG.md) and [handoff](HANDOFF.md).

**Source safety gate:** Existing fixed-field edits and copied builds are enabled
only when 103 core assets match the OBB documented by FFDeus for the reviewed
Android 1.1.9 environment. Other sources remain inspection-only; existing
project changes can still be saved. Matching these assets does not verify the
entire collection, executable, retail behavior or FFSeraph compatibility.
Character database edits additionally require the independently matched
`chara_set.dat`; other permitted edits do not depend on that file.
Details: [compatibility evidence](docs/compatibility.md).
The editing instructions below apply to this exact matched core profile;
other sources are inspection-only.

## Map rendering performance

Read-only map scans now use an operation-local immutable tile snapshot:
the source/edit fingerprint is checked once and the sparse effective
edits are copied. Rendering, animation indexing, overlays, destination
previews and selection copying use that snapshot instead of repeatedly
hashing the map chunk per tile. Native write authorization, fresh source
checks, build validation and undo history are unchanged.
Animation updates replace only affected 16×16 tile chunks, and pencil
edits upload only the changed cell. The sampled clock is approximately
30 Hz, with native speed indices; late GUI callbacks may skip frames.

## Map passage and terrain overlays

Select Passage, Terrain or Effects from the tile tools' Overlay selector.
The overlay applies to the selected visible layer only. Passage draws
cardinal movement edges using source and destination pass bits, effective
flags and map wrapping, following FFSeraph's map-only directional test.
Green/red/gray mean open/blocked/unknown; actor collision, events, motor
layer changes and live script modifications are not simulated. Terrain
colors encode chip battle-background ID/variant, not named terrain types.
Effects highlights selected flag categories (damage, water/wading,
counter, draw/visibility, other). All modes are read-only and use
effective tile edits. The overlay is a separate image above the map,
not a mutation of the animated tile preview or exported map. Pencil
changes coalesce at idle and refresh only the edited cell and affected
cardinal neighbors (including wrapped neighbors for Passage); full
refreshes are reserved for changed view state or larger operations.

The inspector and overlay use the actual effect plane (flag_b), after
the optional attribute plane (flag_a), as verified by FFSeraph's
fieldTileMap decoder. Unknown effect indices remain unresolved.

## Native tile properties

Use **Tile properties** for the selected palette chip or choose **Inspect
map cell (read only)** and click a cell on the active layer. Inspect the
original directional pass bits, chip flags, decoded cell attribute
overrides, animation mode/count/speed, palette-animation bit, terrain
battle background and minimap color class. Cell inspection uses the
effective edited tile word, but the original attribute plane. Unknown
out-of-table override values are explicitly unresolved. This is not a
complete movement verdict: neighboring cells, actor state and events
matter. No capk or field constant serialization is authorized.

## Animated map chips

Existing animated base chips (water, flames and other tile-based effects)
retain their encoded tile word when painted or copied. Enable **Preview
animated tiles** in the tile tools to display their native loop/ping-pong
frames. Cyan palette markers identify decoded animated base tiles; the
selected tile reports its frame count, mode and delay. The preview uses
FFOracle's chip decoder and clock with capk.dat and field_constant.dat,
samples an approximate 30 field ticks/second at about 30 Hz, and recomposites
animated cells with the visible layers. It pauses when the editor is not
viewable and is capped at 32,768 animated cells. Missing/unsupported
metadata remains static and is counted in the status. The minimap remains
a static base-frame overview. The setting is session-local and defaults
off. No new chip metadata, collision flags, palette animations or
tileset files are written; original runtime timing and specific retail
visuals still need local confirmation.

## Event branch graph

Open **Branch graph** from an event command window to inspect known
explicit local references alongside the normal command list. Nodes are
ordered by packet index, with no inferred sequential execution arrows.
Forward, backward/self and out-of-range branches are distinguished;
references to another page are shown as labeled stubs. Select a block
to inspect incoming/outgoing references and raw bytes, locate a valid
reference or open its command using existing guarded navigation. Event
calls show encoded operands, not resolved runtime targets. The graph
is paginated (24 blocks per page) and read-only; it is not a full CFG,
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

## Graphical transfer destination picker

In an existing direct Transfer to map command, use **Choose transfer
destination visually** to search named maps in the candidate bank and
click a tile on the effective static map preview. Apply command edit to
commit the draft. Layer and facing remain unchanged; indirect map or
coordinate operands and ambiguous duplicate map IDs are excluded from
visual selection. Raw editing remains available. The picker does not
verify passability, event state, runtime bank or actual transfer execution.

## Battle formation browser

Use **View → Battle formations** to search and inspect encounters across
banks by name, composition or full bank/formation identity. The browser
shows the decoded native enemy coordinates, flags, script reference,
auto-battle-off field, party-entry override count and selected monster
image sheet. Its fitted coordinate layout is not a live battle renderer.
Formation ID operands use the same browser scoped to the candidate map
bank and encoded operand range. Raw IDs remain available. No formation
serialization or runtime compatibility claim is introduced.

## Persistent brush library

Capture a map selection or palette brush, then choose **Save brush** to
assign a name and category. **Brush library** searches saved entries;
**Delete** removes an entry after confirmation. The local brushes.json
lives beside workspace preferences, outside the asset folder and editor
checkout. It stores tile words, dimensions and fingerprints, not graphics
or native map records. Up to 128 named brushes, 4096 cells each, with a
2 MiB file limit. Saving requires valid chip metadata at capture; loading
and stamping saved brushes require exact decoded atlas identity and
whole capk.dat/field_constant.dat fingerprints, including the used-slot
mapping even for word zero. Saved placement also re-reads the used
source graphics to detect changes since map selection. This deliberately conservative
check can reject otherwise compatible sources. Cell effect/attribute
planes, event records and collision state are not copied. The existing
session clipboard remains available without chip metadata. A saved brush
does not bypass native authorization or bounds checks; stamping remains
one undo action. Invalid or changed library documents are not silently
overwritten. Concurrent editor instances use an OS-locked `brushes.json.lock`
sidecar to serialize writes; if another writer holds it, reopen the library
and retry. The sidecar may remain after exit and should not be deleted while
an editor is running. Keep the library local; it contains your selected tile IDs.

## Rectangular selection and tile stamps

In the tile palette tab, choose **Select** and drag a rectangle on the active
visible layer. Use **Copy** or Ctrl+C to capture the effective tile words
(including project edits) as a session-local brush of up to 4096 tiles.
Copy activates Stamp; Ctrl+V returns to Stamp later. Click a top-left
destination tile to paste repeatedly. Each stamp is one undo/redo step.
Mirror X/Y reverses cell order, not the native graphics themselves; Skip
empty leaves destination cells unchanged where the clipboard word is zero.

Alternatively enable **Drag a rectangular palette brush** and drag over
adjacent displayed palette tile IDs. This creates a stamp without copying
an existing map region. The brush follows the displayed 16-column palette
layout, which may differ from the physical atlas layout. The map shows a
hover outline for the stamp footprint (red for bounds/hidden-layer issues;
full tileset compatibility is checked on placement).

Pasting requires the whole rectangle to fit and each used slot to match
the original brush's decoded atlas identity, dimensions and tile size.
Cross-map copying is allowed only within the same project and with matching
used slots; slot remapping and multi-layer clipboard are not implemented.
Hidden layers cannot be painted; project switches clear the clipboard.
Selection/copy never edits native data, and inspection-only sources remain
blocked from painting. Escape clears a selection or cancels an active drag.

## Visual asset gallery

In **Browse sprites with preview**, toggle Thumbnail gallery to switch from
the searchable list to paginated representative sprite previews. Browse up
to eight previews per page, search by name or ID, and select the desired
graphic; the exact original model/variant identifier is retained. Failed
previews remain identifiable in the list. This does not authorize new
graphics or simulate live animations. The same selector can support future
visual asset catalogues.

## Persistent workspace settings

FFArchitect remembers the selected theme, map browser style, overview,
tile grid, event graphics, toolbar visibility, zoom and window dimensions
on a normal exit. Use **View → Save workspace settings** to save immediately
or **Reset workspace settings** to restore defaults. Settings are a small
versioned JSON document in the OS user configuration directory, separate
from projects and original assets. No project paths, saves or game content
are stored. Invalid preference files are preserved until explicitly replaced;
defaults remain usable. Window dimensions are clamped to the current screen.
Panel docking, custom shortcuts and toolbar item arrangement are not yet
implemented.

## Grouped map explorer

Switch on **Group by bank / pack** in the map browser or select
**View → Grouped map explorer**. Expand native source banks and packs,
then double-click a map or press Enter to open it. Searches and favorites
filter both list and tree; filtered groups expand automatically. The tree
uses the same project-local names, full map identities and draft guards as
the original list. This is native source organization, not a verified
chapter progression hierarchy. The list remains available.

## Map overview and layer inspection

The map browser includes a clickable minimap with a live viewport outline.
Click or drag on it to pan; toggle it from View. The Layers dialog lets you
hide individual drawable layers, and Solo shows only the selected layer.
These controls affect rendering only, not project data or build output.
Painting a hidden layer is blocked; visibility changes cancel an unfinished
rectangle. Visibility resets on map selection. The overview depicts the
current static tile composite, without runtime event sprites.

## Event graphics and map navigation

Representative event sprites now retain their decoded animation-part origin.
The map overlay positions the cropped frame at the actor's initial spawn
anchor plus that origin, not at an invented bottom-center anchor. This
corrects a source of sideways or vertical displacement for multi-tile gates
and other asymmetric sprites. The overlay still does not simulate scripts,
conditions, live animation, draw order or perspective. Use Back/Forward
in the map browser to navigate previously visited maps; history is local to
the open project/session and respects unapplied map/event draft prompts.

## Editor-only names, notes and favorites

Use **View → Names and notes** to name existing maps, current map events,
switches, variables, battle formations, character graphics and database
records. Map/event names also have direct editing buttons. The name layer is
stored in format 11 projects only when annotations exist; unannotated
projects retain format 10. Notes and names do not change game data or
authorize any new native operations. The ordinary undo/redo history includes
metadata changes. Map searches include notes and names; the star button and
Favorites only filter provide map bookmarks. Direct switch and variable
operands use bank-specific names; formation selection uses a candidate
map bank and the decoded enemy composition, not a confirmed runtime bank.
Choose Light, Dark or Classic through View → Theme; the choice is remembered in local workspace settings.

## Searchable selectors and map navigation

Use **Browse...** beside named database and event operands to search by
name or ID. Story-message references show existing text/speaker from the
candidate map bank; choose the correct bank when runtime state differs.
The message editor can search existing messages by text and speaker.
The sprite browser shows a representative preview for each selection.
Use Find event and Locate on map to navigate, double-click an event list
entry to open commands, middle-drag to pan, and right-click a tile in Event
mode to draft the selected event's position (apply with Move event).
Raw numeric input remains available where encoded IDs or runtime references
are unresolved.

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

## Verification runner

Open **Verification → Run FFDeus tile regression** to reproduce the documented
1.1.9-associated tile experiment from an independent test project. Supply the
matched assets, original archive, prepared FFDeus environment, first-slot
control replay and copied test saves. Choose a private output parent outside
the input directories and checkouts. Use **Check setup** before running, or save
and reload a private path profile for subsequent sessions. The runner builds and verifies the
unchanged and edited OBBs, executes three bounded replays and checks frames
1320 and 1550. A pass concerns this specific original-engine experiment only.
The shareable summary excludes local paths and raw artifacts. See
[verification details](docs/verification.md).

## Prototype scope

- Browse indexed Android map contexts by English name or `story bank:pack:map`, view both
  tileset slots, select a layer and paint, fill or draw rectangles on existing
  tile cells. An optional grid helps align edits.
- Inspect and move existing field events, change character-event sprites and
  movement, start triggers and selected appearance conditions, and edit supported
  operands of existing commands in a categorized command window. Inspect
  selected local branch destinations and direct or indirect event-call
  operands in command details, including in inspection-only mode. Choose a
  known in-range local destination and **Go to block** to inspect it.
- Open the **Database** window for separate, searchable character, job, item,
  magic, ability, command and monster tabs with record details and available
  related-record links. Character, job, item and monster records include
  graphic previews and forms for selected numeric fields.
- Edit existing English story messages and speaker names in `msg0.msd`–`msg15.msd`.
- Undo and redo up to 100 tile, event, database or message edits in the current session.
- Use **Edit → Check all map events** to inspect selected known hazards and
  FFSeraph discrepancies across indexed maps, including unedited maps. This
  checks applied changes only and is not a full compatibility assessment.
  Select a finding and choose **Go to selected finding** to open its event
  and, when applicable, command. Stale findings require a fresh check.
- Use **Edit → Compare Android asset fingerprints** to compare map indexes,
  map packs, boot data and story/system messages with another extracted
  folder. Identical hashes do not identify a release or prove compatibility.
- Save a source-bound `.ffarchitect` project and build a separate copy of the
  extracted folder with tile, event, database and story-message edits.
  Original files are not changed.
- Open a built map in FFSeraph's **event-free** `ffseraph_walk` explorer.
- Run isolated, user-supplied FFDeus probes with scripted input and local
  reports and captures. See [verification](docs/verification.md).
- Repack the matched original OBB, unchanged or from a saved project, into a
  new local output directory with independently checked payloads.

This is not yet a full RPG Maker-style editor. Only the command operands and
database fields described below are editable. Creating, deleting or reordering
events or commands, editing system text or other languages, variable
definitions, other database fields, map size, collision attributes, Android
installation/packaging and standalone original games are not supported. Rendering is
an approximate static preview; animations, event sprites, terrain, collision,
camera and special effects are not simulated. Some maps may be unsupported.
No Android retail compatibility is claimed.
The core also provides read-only, lossless event-map and map-pack
representations for structural research. A separate experimental API can
replace a complete map chunk and resize its pack; it is not integrated into
project editing and does not establish safe event relocation.
Reference inspection is partial: unsupported layouts and implicit or other
control flow are not a complete reference graph or a safety check. Event calls
are not resolved to a local or common event; indirect values require runtime
state. The command window lists known incoming local branches and can navigate
to their source blocks. Branch navigation rejects a changed command snapshot;
an empty incoming list does not mean a block is unreachable. Map diagnostics
warn when indirect call operands name variables outside the nominal bank-2 range.
The command window asks before discarding an unapplied command draft when
changing blocks or filters, navigating a branch, or closing the window.
Saving or building is blocked while the active project has a command draft;
closing or switching projects asks for confirmation. After switching, old
command windows remain open for reference but cannot apply edits to the new
project.
Database field drafts similarly block saving and building and prompt before
closing their editor, the database window, or the application, or switching
projects. Event appearance, movement and sprite drafts also block saving and
building and prompt before their dialog or the application closes, or projects
are switched. Pending position and trigger values in the main event form block
saving and building, prompt before navigation or closing, and survive
unrelated form refreshes. To discard them, confirm navigation to another event
or map. Draft protection elsewhere is not yet comprehensive.

## Run

Use Python 3.11 or 3.12, Tkinter, Pillow and numpy. Install the dependencies
documented by FFOracle. Place an FFOracle checkout alongside this folder as
`Python`, or set `FFORACLE_DIR` to the FFOracle checkout. This prototype was
developed against FFOracle 0.43.1.

```powershell
python architect.py
```

For a read-only, aggregate event-reference report without starting the GUI:

```powershell
python architect.py --reference-census "path\to\extracted-assets"
```

The JSON identifies the indexed map snapshot and FFOracle version and counts
selected encoded branch and call operands, not execution, complete control
flow, release compatibility or relocation safety.

To repack the exact matched 1.1.9-associated original OBB into a **new**
directory, optionally applying a saved source-bound project:

```powershell
python architect.py --build-obb "path\to\original.obb" --source "path\to\extracted-assets" --destination "path\to\new-output" --project "path\to\project.ffarchitect"
```

Omit `--project` for an unchanged repack. The output contains `main.obb` and
local reports; it is not an Android installer. Keep them private. See
[verification](docs/verification.md) for restrictions and checkpoint comparison.

1. Select **Open folder** and choose an extracted Android folder containing
   `mpkh*.dat`, `mpk*.dat` and decoded `mc*.png` or raw image `.dat` files.
2. Search the map list by English name or `bank:pack:map` and select a map,
   a populated layer, a sheet slot and a tile. In the **Tiles**
   tab, click the palette or enter a tile ID and choose **Select tile**.
   Choose **Pencil** and left-click or drag to paint. **Rectangle** paints a
   filled area: drag to preview, then release to apply; press Escape to cancel.
   **Fill connected area** replaces connected matching tiles on the selected
   layer. Matching includes the sheet slot; diagonals alone do not connect.
   One Undo reverses an entire rectangle or fill. Toggle **Show tile grid**
   to see cell boundaries. Right-click to pick a tile. Slot 0, tile 0 clears
   a cell. Use the tile-size selector to zoom (8, 16 or 32 pixels), the mouse
   wheel to scroll vertically, and Shift+wheel to scroll horizontally. The
   status bar shows the tile under the pointer. Larger maps may require a
   smaller tile size.
3. In **Events**, select an event from the list or click its cyan rectangle on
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
   operands. Currently supported edits are message and yes/no message IDs,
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
   existing branch destinations are preserved.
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
   Indirect operands and other unsupported layouts remain read-only.
   Command count, order, packet lengths and unlisted bytes are preserved;
   even supported changes can alter or break story progression.
   Undo/Redo operates per pencil tile, entire fill or rectangle, event move,
   trigger, appearance, movement, command, database form or message change; history is session-only.
4. **Save project** outside the source folder. The project records the local
   source path and hashes, not the original game data. Keep it private if
   its path or your changes are sensitive. Use File > Save project as to
   create another project file. An asterisk in the title means unsaved edits.
5. **Build folder** asks for a new, non-existing folder beside an existing
   parent. It copies the source, checks edited map, index and database hashes, and
   patches and rereads the copy. Existing output folders are never overwritten.
   For an authorized source, each output includes
   `ffarchitect-compatibility.json`: changed-file hashes and sizes plus scoped
   diagnostics for all indexed maps, not a declaration of retail or FFSeraph
   compatibility. If any indexed map cannot be inspected, the build fails.
6. To inspect the result, select **Preview in FFSeraph** and locate a built
   `ffseraph_walk.exe`. This is a map explorer, not the running story or a
   validation of event behavior; it does not display event actors.

Select **Database...** in the toolbar to open its own window. Each category
has a search box, record list, readable fields and a raw JSON option. Select
an available related record and choose **Open selected related record** to
navigate to it. Character details retain the original source name alongside
the English name. Characters show a front-facing field idle frame; jobs show
the selected character's side-facing battle idle frame; monsters show their
image sheets and items show the icon for their item type. Choose **Preview as
character** on the Jobs tab to change the job preview.
Magic, ability and command graphics are not mapped. Missing or unsupported
graphics are reported in the preview.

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

Select **Messages...** to load an English story message and speaker by bank
and ID; use Previous/Next to browse and **Apply message** to stage changes.
Supported story-message commands also link to this window. Its initial bank
is the selected map's bank, not a guarantee of the runtime bank. A message
ID may be shared by multiple references. Preserve control tags unless
intentionally changing them: formatting, substitutions and rendering are
not previewed. Unapplied drafts must be applied or discarded before saving
or building. Other languages, system messages, record counts and trailing
bytes are preserved; changing a message bank on disk invalidates its edits.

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

Changing the source map or index after editing invalidates that edit. Start a
new project against the intended source rather than applying a patch to a
different version. Builds and original game files should remain outside Git;
do not redistribute commercial assets. Projects in formats 1–9 can be
opened; subsequent saves use project format version 10, which older FFArchitect
versions cannot open.

The File and Edit menus expose Ctrl+O (open project), Ctrl+S (save),
Ctrl+Z (undo) and Ctrl+Y (redo). When a text-entry control has focus, undo
and redo remain with that control instead of changing the map.
**Edit > Check edited maps...** identifies selected command hazards and known
FFSeraph appearance differences in edited maps only. It does not check every
map, database reference, dynamic command or runtime behavior. Newly introduced
hazards request confirmation; older unusual values remain preserved.

## Possible future directions

These are not implemented or guaranteed; priorities and feasibility depend on
the desired workflow, FFOracle's format evidence and FFSeraph support.

- **Maps:** create or resize maps, edit collision and terrain, add map
  connections, copy selections and display event sprites and animation.
- **Events:** create and delete events and commands; edit variables, other
  message types and the remaining command operands.
- **Database:** add more fields, named choices and cross-record validation,
  and edit names, descriptions and related records.
- **Assets:** preview, import and replace graphics, audio and text while
  preserving unsupported data and the user's originals.
- **Playtesting and distribution:** run full FFSeraph gameplay from a chosen
  location, package standalone projects or mods, and investigate Android
  retail repacking and device compatibility.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The test runner also requires `FFORACLE_DIR` or the sibling `Python` checkout.
GUI tests skip when a Tk display is unavailable.
The CI workflow specifies Windows and Linux with a virtual display and an
FFOracle revision; hosted execution has not yet been verified.
