# Map editor guide

[Documentation home](README.md) · [Getting started](getting-started.md) · [Event editor](event-editor.md)

FFArchitect paints existing maps, makes [new ones and changes their size](#new-maps-sizes-and-doors). All write operations require the matched source profile described in [compatibility](compatibility.md). Preview features are available without granting write authorization.

## Your first map edit

Search the map list by English name or `bank:pack:map` and select a map,
a populated layer, a sheet slot and a tile. In the **Tiles**
tab, click the palette or enter a tile ID and choose **Select tile**.
Choose **Pencil** and left-click or drag to paint. **Rectangle** paints a
filled area: drag to preview, then release to apply; press Escape to cancel.
**Fill connected area** replaces connected matching tiles on the selected
layer. Matching includes the sheet slot; diagonals alone do not connect.
One Undo reverses an entire rectangle or fill. Toggle **Show tile grid**
to see cell boundaries. Right-click to pick a tile. Slot 0, tile 0 clears
a cell. Use **Zoom** to show tiles at 1×, 2× or 3× their native size (32 px
retail tiles become 32, 64 or 96 px; nearest neighbour, whole numbers only).
Use the mouse wheel to scroll vertically and Shift+wheel to scroll
horizontally. The status bar shows the tile under the pointer. Every map opens
at every zoom: the canvas composes 16 × 16-tile chunks only for the part in
view, so even the 255 × 250 world maps open in well under a second.
**Shortcuts (RPG Maker 2003 style):** F5 selects the lower layer (layer 0),
F6 steps through the upper layers, F7 switches to event editing, and
Ctrl+1 / Ctrl+2 / Ctrl+3 set the zoom. The status bar shows the map key, the
cell under the pointer, the active layer's tile word (slot and tile) and any
event there, plus the active target (`retail-1.1.9`, `retail-1.2.0` or
inspect-only) with the strongest evidence label of the current editing mode
(from the coverage matrix in `ffarchitect/games/ffd/coverage.py`).

The default **RPG Maker** layout docks the tile palette at the top of the left
pane, above the map browser, as in RPG Maker 2003, with an icon toolbar for
files, undo/redo, layer modes (F5–F7), map tools, zoom, Database, Messages,
build and FFSeraph preview (hover for names and shortcuts). **View → Layout →
Classic** restores the palette inside the Tiles tab and the text toolbar
(applied when FFArchitect next starts).

The **Output** panel under the map keeps a timestamped log of status messages
and errors for the session; hide it from **View → Output panel** and drag the
sash to resize it.

The tile palette shows each tile at its native size (32 px for retail
tilesets) in a 16 × 16 grid; scroll it with the wheel or its scrollbar.

## New maps, sizes and doors

Right-click a map in the map list, or use **New map...** and **Properties...** above it.

**New map...** makes a map in the chapter of the map you start from:

- **An empty map** has the size you choose, one tile everywhere on the lowest layer, no events and no encounters. It
  takes the tilesets, songs and backgrounds of the map you start from; change them in its properties.
- **A copy** (also **Copy this map...**) has everything the first map has in the project now.
- The **number** is what doors and other commands use, so it cannot change later. The editor suggests one that no
  chapter uses. The name is for the editor.

**Properties...** holds what belongs to the whole map:

| Group | What it does |
|---|---|
| Name | The editor's own name; the name in the game, one of the game's list or a new one (for FFSeraph); whether it shows when the party arrives |
| Size | Width and height, 1 to 255 tiles each and at most 63,750 together, the largest the game has; the tile the game repeats **around the map** when the view reaches past its edge |
| When a command gives no place on this map | Where the party then stands, on which layer, facing where |
| Tilesets | Two of the game's tilesets. A tileset can only be taken away when no tile of it is on the map |
| Music | The song on the map and in battles |
| Battle background | On land and on water, and whether the tile under the party decides |
| Leaving | Whether Teleport works |

A map grows and shrinks at its **right and bottom edges**, so everything on it stays where it is. New tiles are the one
you choose; the layers above stay empty. Events and encounter areas must fit: the editor names those that would lie
outside, so you can move them first. It also says when doors of other maps lead to a part that is cut off.

**Doors.** In the Events layer, right-click a tile and choose **New door here...**, then the map and the tile it leads
to. The next dialog asks where the party faces, for a sound and a fade, and offers to **make the way back**: a second
door behind the party that leads to the tile in front of the first one. Both are ordinary places to step on, with the
two commands that the game's own doors have. In the event window the same pair is **Go to another place** when you
insert a command.

**Delete map** takes a map that you made out again, after naming the doors that lead to it. The game's own maps stay.

What to know:

- Everything here is one step of Undo, a door with its way back too.
- A new map can only start from a map of its chapter, and a door only leads to maps of the same chapter, as in the game.
- **New maps and other sizes are for FFSeraph**: test play and FFSeraph builds have them, and builds for the original
  game refuse the project. The editor says so before the first such change. Changed properties alone keep every file's
  size and go into builds for the original game too. Project format 16.
- **Compare** shows new maps and the size and properties of others, and puts them back or takes them over.

### What was checked

2026-12-24, on Linux:

- **The files** (Corpus): every map of 1.1.9 and 1.2.0 was made larger and smaller again without losing a byte, became an empty
  map, and had its properties changed and changed back. All 4,550 places where the game takes the party somewhere with
  this pair of commands have the form that New door makes; 1,480 events are exactly such a door.
- **The game's own loader** (Oracle): the 1.2.0 library read a build with 30 new maps and other sizes, properties and
  doors on more, 1,709 maps in all, as written.
- **In the game** (Runtime, FFSeraph 0.3.5): a door in Lux's item shop led to a new empty map and another one back. A
  copy of the shop, made larger, had its shopkeeper and could be walked on in the new part, and its door led back.
  FFSeraph needed no change.
- **Not run:** the original game, also for changed properties; Windows itself for this change; what every single
  property does in the game.

## Where the party can walk

The **Walking** tab (F8) shows over the map what the game does at each tile. Red is blocked, a red edge is closed on that
side only. By itself every tile picture brings its own answer; a **mark** on a cell of the map replaces it.

Choose a mark, then draw with the pencil or drag a rectangle. A stroke is one step of Undo. Right-click takes the mark of
a tile; **As the tile says** removes marks.

| Mark | Use |
|---|---|
| Blocked, Free | Walls, water, roofs on the upper layer; carpets and bridges that look like walls |
| In front of the upper layer | Who stands here is drawn over the tiles of layer 1 instead of under them |
| Counter | The party talks across it to the clerk behind |
| Only for the party | Walking characters stay out of a doorway |
| Shallow water, Damage | Wet feet and the water battle background; every step costs HP |
| Out of sight, Steps to layer ..., In front of layer 2 | Bridges with a way below and above, places behind walls (a check box shows these) |

**In front and behind.** The lowest layer lies under every character, layer 1 over them (when *Overhead threshold* of the
map is 0, as on most maps). So put on layer 1 only what hangs over the party: the top of a tree, a sign that sticks out.
The foot of it belongs on layer 0. When a character before the thing still disappears under it, give the tile it stands on
**In front of the upper layer**.

**Mark things as the game does...** does most of this by itself. For every sign, well, tree or shelf on the upper layer it
looks up how the game's own maps with the same tileset mark the ground around it, and sets the marks on which most of
them agree. Marks that are there stay, and it is one step of Undo. Look it over: on 41 of the game's maps, each left out
of the counting, 128 of 151 proposed marks were what that map has.

- Marks belong to the layer the party walks on, usually 0. Choose another one only for bridges.
- Characters and other events that block the way are not shown here.
- On a layer that has room for marks they change in place, and builds for the original game take them. About half of the
  game's maps have none on their lowest layer. There the first mark makes the map longer, and the project is then for
  FFSeraph; the editor asks first. Projects with marks use project format 18.

## Grouped map explorer

Switch on **Group by bank / pack** in the map browser or select
**View → Grouped map explorer**. Expand native source banks and packs,
then double-click a map or press Enter to open it. Searches and favorites
filter both list and tree; filtered groups expand automatically. The tree
uses the same project-local names, full map identities and draft guards as
the original list. This is native source organization, not a verified
chapter progression hierarchy. The list remains available.

## Map overview and layer inspection

The map browser includes a clickable overview with a live viewport outline.
Click or drag on it to pan; toggle it from View. Its title names the view:

- **game minimap**: the image the game builds for its own field minimap
  (`CreateMiniMapImage`: each layer-0 chip's minimap class through
  `field_constant`'s palette), computed by FFOracle from your edited tiles;
- **passage (layer 0)**: for maps without minimap colours (towns, interiors),
  a schematic of layer 0, the collision layer: dark blocked, green-to-tan open
  ground (one tone per chip battle-background ID), blue wading, red damage
  floor, grey unknown attributes.

Each map cell is a whole number of pixels (one on the largest maps); if the
panel is narrower than the overview, it scrolls to keep the viewport in view. The Layers dialog lets you
hide individual drawable layers, and Solo shows only the selected layer.
These controls affect rendering only, not project data or build output.
Painting a hidden layer is blocked; visibility changes cancel an unfinished
rectangle. Visibility resets on map selection. The overview ignores layer visibility and
runtime event sprites.

## Terrain brush

**Terrain, with its edges** paints grass, water, rock, forest or road, and chooses the edge tiles around it. Pick one of
the pictures, a size from 1 to 4, and draw; a stroke is one step of Undo.

Nobody told FFArchitect which tiles are edges. It counts, in all of the game's own maps that use the same tileset, which
tile stands where a terrain ends, up to three rows below and above, and which tiles stand side by side. So walls get
their height, and forests their leaves on the layer above.

- The brush paints on the two lowest layers. Houses, signs and other things that are no terrain stay as they are, walls
  and roofs right beside a new road included, and so do the edges of a third terrain nearby.
- Give rock and forest some room: a wall in front needs up to three rows of floor.
- Narrow places and corners can come out wrong, because the game has no example of them. Touch them up with the pencil.
- A tileset whose tiles never fill an area, such as furniture, offers no terrain.
- Who can walk where comes with the tiles. See [Where the party can walk](#where-the-party-can-walk).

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

## Multilayer structure clipboard

To capture a complete structure, show the drawable layers you want to copy
using the layer visibility controls. Choose **Select**, drag a rectangle
on a visible active layer, then click **Copy visible layers** instead of
the ordinary Copy button. The clipboard captures effective tile words on
all visible drawable native planes, with their original layer indices.
At least two planes are required; the selection may contain up to 4096
cells in total across all planes.

Click the destination top-left cell in Stamp mode. All captured layers
must exist and be visible. Mirror X/Y and Skip empty apply independently
to the captured planes. The complete rectangle must fit. Placement
checks the original map/index identity and both displayed and freshly
read atlas graphics, then validates and publishes the tile changes as
one operation. Undo/redo is atomic across layers and checks expected
cell values. Events and the layer configuration are not copied.

A structure copied in this session can also be stamped on another map of the project with the same tile pictures, when both
maps draw their layers in the same order: open that map and click. The marks of the ground
([Where the party can walk](#where-the-party-can-walk)) come with it, unless that would make a map of the original game longer.
Saved structures can be activated on an explicitly confirmed compatible destination (see below) and bring no marks.
Ordinary Copy and saved single-layer brushes continue to work as before.
Switch projects to clear the active clipboard.

### Persistent structure library

After copying visible layers, choose **Save brush** to name and categorize
the structure, provided the capture had complete native chip metadata.
**Structures...** opens a searchable library with composite base-frame
thumbnails. **Manage...** provides rename/move, duplicate, delete, import
and export; deleting removes an entry after confirmation,
without changing the active clipboard or project. The bounded local
`structures.json` library (128 entries, 2 MiB, 4096 cells per structure)
is stored beside workspace preferences, separately from single-layer
brushes. It uses exact map/chunk/index identity and per-plane atlas/chip
fingerprints, and locked, atomic writes. Missing chip metadata leaves
session-only capture available. Loading and stamping saved structures
recheck native identity and graphics. No graphics, source paths or event
records are stored in the library.

### Restricted cross-map structure placement

Open a destination map, choose **Structures...**, and select a compatible
saved structure. Confirm the cross-map placement prompt. The source map
must still exist in the open project and its original chunk/index hashes
must match the saved structure. All seven raw descriptor bytes for every
native layer must match, as must the clear chip/color, both tileset slots,
far/background setup, overhead threshold and map flags. Maps containing
attribute or second/effect planes are excluded from cross-map placement.
Exact per-plane chip metadata and atlas fingerprints still apply. The
confirmation binds the clipboard to that particular destination snapshot;
reopen the library on another map to confirm again. No layer remapping,
event copying, attribute copying or gameplay equivalence is implied.
All layers must be visible and the stamp must fit. Undo/redo remains atomic.

### Portable structure collections

Under **Manage...**, export one or all saved structures to a new
`.ffstructure` document; import that document or an existing compatible
structure-library JSON. Identical entries are skipped; differing entries
with conflicting case-insensitive category/name pairs reject the entire
merge. Import requires confirmation and uses stale-content-checked locked
storage. Rename/move and duplicate preserve every plane and fingerprint.
Export requires a filesystem supporting same-directory hard links, such as
NTFS or ext4, for atomic no-overwrite publication. Existing files are never
replaced. The original map/index snapshot and metadata checks still apply
on loading and placement; restricted cross-map activation requires the
original map to remain available in the destination project. These operations do not change native data or
undo history. Keep private layouts and names private.

## Persistent brush library

Capture a map selection or palette brush, then choose **Save brush** to
assign a name and category. **Brush library** searches saved entries and
shows a static thumbnail when the displayed map has compatible atlases and
metadata. Toggle **Thumbnail gallery** for up to eight entries per page.
Incompatible entries remain listed, with no preview. **Rename / move**
changes a name or category, **Duplicate** creates a second named entry,
and **Delete** removes an entry after confirmation. These operations only
change the local library; they do not change native tile words or project
undo history. Renaming an active saved brush updates its displayed label.
Thumbnails are bounded 96×96 base-frame previews with a checkerboard for
empty cells; activation and placement still perform fresh source checks. The local brushes.json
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

## Brush import and export

Use **Export brushes...** to write the entire saved library or choose one
brush to export as a new `.ffbrush` file. Exchange files use the same
bounded, versioned JSON schema as the local library and contain tile
words, names/categories, dimensions and compatibility fingerprints, not
decoded graphics, project paths, native maps or event records.

Use **Import brushes...** to read an existing `.ffbrush` or compatible
brush-library JSON document. The editor validates the complete document,
skips identical entries and rejects any differing entry with a conflicting
case-insensitive name/category. Rename conflicting entries in the originating
library before trying again. A confirmed merge is atomic and still subject
to the library size limit and stale-content check. Imported entries need
not match the current map until activation; preview and placement retain
the existing compatibility and source checks.

Export requires a new file outside the source and editor checkout, on a
filesystem supporting same-directory hard links (for atomic no-overwrite
publication, such as NTFS or ext4). Existing files are never replaced.
If a destination filesystem does not support hard links, export to a
supported local filesystem first, then copy the completed exchange file.
Neither operation changes the project, clipboard, or undo history.
Treat collections as private if they contain sensitive names or tile layouts.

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

## What a tile does

**What tiles do...** in the Tiles tab opens the tileset with the selected tile and
[changes what its tiles do](pictures-and-sounds.md#tilesets), on every map with that tileset.

Choose **Inspect map cell (read only)** and click a cell on the active layer to see all values of
one place. Inspect the
original directional pass bits, chip flags, decoded cell attribute
overrides, animation mode/count/speed, palette-animation bit, terrain
battle background and minimap color class. Cell inspection uses the
effective edited tile word, but the original attribute plane. Unknown
out-of-table override values are explicitly unresolved. This is not a
complete movement verdict: neighboring cells, actor state and events
matter.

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

## Troubleshooting

- If painting is unavailable, check the source compatibility banner and selected layer visibility.
- If a brush is incompatible, recapture it using the target map's exact atlas and native metadata. Do not edit fingerprints to force compatibility.
- If animations are static, check the preview toggle and the metadata warning count. Palette animation and exact retail timing are not implemented.
- If a large map is slow, use 1× zoom. The terrain overlay still renders as one image and is unavailable above 16 megapixels (the world maps at any zoom, other large maps at 2×/3×). Retail performance is not comprehensively benchmarked.

