# Getting started

[Documentation home](README.md) · [Map editor](map-editor.md) · [Project safety](projects-and-builds.md)

## Requirements

- Python 3.11 or 3.12 with Tkinter available.
- Pillow and NumPy, plus the dependencies of the matching FFOracle checkout.
- For Dimensions, use your own extracted Android assets. Choose FFOracle’s proper extraction with `system_message.msd` and `msg*.msd` to edit names and dialogue. A raw extract with `.dat` message files can match the release checks but lacks the filenames those editors require.
- For the [experimental module editor](seraph-modules.md), use a recent FFOracle with the FFSentinel module checker and your own game files. No Dimensions folder is needed to edit a module.
- FFOracle 0.43.14 ([`0b06e36`](https://github.com/sourmelee/FFOracle/commit/0b06e36)) or later for event operand layouts; 0.43.3 (the revision pinned in [the workflow](../.github/workflows/ci.yml)) still runs, without them.
- Optional: an FFSeraph checkout beside FFArchitect (or `FFSERAPH_DIR`) to mark commands FFSeraph cannot run. FFArchitect prefers FFSeraph's own manifest (`ffseraph --field-capabilities`, found through `FFSERAPH_EXE` or a build folder of the checkout, or saved to a file named by `FFSERAPH_CAPABILITIES`). FFSeraph 0.1.308 or later also names the missing owner of commands that run but then stop.

The launcher expects a sibling checkout named `FFOracle` (or the older name `Python`) or the explicit `FFORACLE_DIR` environment variable. The directory must contain `ffd/__init__.py`. Do not assume the latest upstream revision is compatible.

## Install from source

Clone or download FFArchitect and obtain the compatible [FFOracle](https://github.com/sourmelee/FFOracle) checkout separately. From the FFArchitect directory, install the dependencies in your Python environment.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install Pillow==10.4.0 numpy==2.0.0
$env:FFORACLE_DIR = "C:\path\to\FFOracle"
python architect.py
```

Linux (bash):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install Pillow==10.4.0 numpy==2.0.0
export FFORACLE_DIR="/path/to/FFOracle"
python architect.py
```

Install any additional dependencies required by the chosen FFOracle revision. On Linux, install your distribution's Tkinter package if `python -m tkinter` fails. These are source-based instructions, not a packaged installer. CI uses the Pillow and NumPy versions above.

## First session

While no project is open, the map area shows a welcome panel that summarises these steps and the targets.

1. Open the extracted Android asset folder using **File → Open extracted folder...** (or the welcome panel's button). Look for `mpkh*.dat`, `mpk*.dat` and decoded `mc*.png` or raw image `.dat` files.
2. Check the compatibility banner and the Output panel, which records the detected release and target. Matching the reviewed 103 core assets permits the supported fixed-field operations; character fields require the separate matching character file. Other sources remain inspection-only. See [compatibility](compatibility.md).
3. Select a map by name or full bank:pack:map identity. Use the Tiles tab to inspect layers or the Events tab to inspect existing events.
4. If authorized, change a supported field, undo/redo it, then save a project **outside the original assets**.
5. Build to a new folder. Review the report and compare the copied result before attempting further testing.

## Workspace and navigation

### Persistent workspace settings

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

### Visual asset gallery

In **Browse sprites with preview**, toggle Thumbnail gallery to switch from
the searchable list to paginated representative sprite previews. Browse up
to eight previews per page, search by name or ID, and select the desired
graphic; the exact original model/variant identifier is retained. Failed
previews remain identifiable in the list. This does not authorize new
graphics or simulate live animations. The same selector can support future
visual asset catalogues.

### Editor-only names, notes and favorites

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

## Keyboard and mouse reference

| Input | Action |
| --- | --- |
| Ctrl+O | Open project |
| Ctrl+S | Save project |
| Ctrl+Z / Ctrl+Y | Undo / redo; text-entry controls retain their own history |
| Ctrl+C / Ctrl+V | Copy map selection / return to Stamp mode |
| Ctrl+F | Search everything |
| F9 | Test play from New Game or from a save, at the tile last pointed at |
| F5 / F6 / F7 | Lower layer / next upper layer / events |
| View → Keyboard shortcuts… | Change any shortcut in this table above Escape (saved in the workspace) |
| Ctrl+1 / Ctrl+2 / Ctrl+3 | Zoom 1× / 2× / 3× |
| Escape | Cancel rectangle or selection |
| Middle drag | Pan map |
| Mouse wheel / Shift+wheel | Vertical / horizontal map scrolling |
| Right-click in Tiles | Pick tile |
| Right-click in Events | Menu: new event, paste event, move the selected event here |

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| FFOracle not found | Set FFORACLE_DIR to the directory containing the ffd package, not its parent. |
| Tkinter unavailable | Run python -m tkinter and install your platform's Tk support. |
| Inspection-only banner | Check source identity and missing/ambiguous assets. Do not bypass the gate or rename a release to force a match. |
| Missing map labels or previews | The relevant localized message bank, graphics or animation metadata may be missing or unsupported. Raw IDs remain useful. |
| Save/build blocked | Apply or discard drafts; ensure output paths are outside protected input directories. |
| Source changed | Restore the correct original collection or begin a new project; don't overwrite fingerprint checks. |

See [project safety](projects-and-builds.md) for private output and verification procedures.
