# Android and FFSeraph compatibility

[Documentation home](README.md) · [Projects and builds](projects-and-builds.md) · [Architecture](architecture.md)

Snapshot: 2026-12-08. This is an initial contract, not a compatibility claim.

## Release assessment

FFDeus `docs/runtime-status.md` at commit `1b63169` identifies a reviewed
original ARM64 library (SHA-256
`4c6dec4cec9cb58dddcb85a7dd70e289356d55564902949da2a21844b38ef93e`)
and tested user-owned OBB (SHA-256
`32821a2af97dcbf4b5fbe28838c2281091e6d46fa7035907f2fba59e48510778`)
and describes matching APK metadata as Android **1.1.9/code 119**. The local
FFDeus library and OBB independently match those hashes (HIGH for the bytes;
the release association is FFDeus's documented provenance, not a fresh
purchase or installation verification).

On 2026-12-05, FFOracle `ffd/containers/obb.py` `load_obb_as_dict(...,
mode="raw")` extracted the OBB in memory. All 103 selected core files matched
the local raw and proper extracted collections byte-for-byte: 15 map indexes,
70 packs, `boot_data.dat`, 16 story-message banks and `system_message`
(HIGH for those bytes). `.msd` names are aliases for unconverted `.dat`
message payloads. Sorted normalized names, each followed by a NUL and its
32-byte SHA-256, yield the aggregate SHA-256
`122784bcc186a616e39b2bb3f2164bae0ff5aa19df691466c2169f3cf418b9e5`.
`ffarchitect/games/ffd/android_versions.py` rehashes the complete selected set before
edits and builds. Missing, added, ambiguous or different selected files
remain inspection-only. The staged build is reassessed before publication.

This authorizes only existing fixed-size map/event and database edits and
existing English message edits for the matched core asset set; it does not
identify the user's executable, verify graphics/audio, establish semantic or
runtime compatibility, authorize structural rewriting, or prove that a
modified folder is itself an original release. Rehashing the selected files
on each edit may affect responsiveness. Other releases remain research
targets, and old projects remain readable and saveable in inspection mode.

### Android 1.2.0 (added 2026-12-08)

The owner's 1.2.0 extract (OBB SHA-256
`04646b37020e0764e8000543efb230b9bc53fa070ca4dc8d8bc360f9a3afb2b3`, ARM64
library SHA-256 prefix `d344f67e9e414b52`) has core aggregate SHA-256
`e5a0d69f6e20b08713356624ddce6cae3bd17b283280e50b4673fb6d3debb5cf`.
102 of the 103 core files are byte-identical to 1.1.9 (HIGH). The only
difference is `system_message`: one staff-credits string in TOC section 1,
which FFOracle's parser and FFArchitect neither read nor edit (HIGH).
`chara_set.dat` is identical. Release ID `android-1.2.0-core` receives the
same operations as 1.1.9. The 1.2.0 version code is not recorded because no
1.2.0 manifest was available. OBB repacking accepts either release's OBB;
the payload check refuses a 1.1.9 OBB with 1.2.0 assets and vice versa.
Since FFOracle 0.43.3, OBB builds use the layout-preserving `repack_obb`: a
no-op rebuild of either release's OBB is byte-identical to the original
(earlier builds kept every payload but laid out one chunk per file, 9,163
bytes larger). Device behaviour of edited OBBs remains unverified.

`chara_set.dat` was absent from the original 103-file gate. On 2026-12-05
the raw OBB entry and both local raw and proper extractions matched SHA-256
`17a4e01b0fa32683952b504035574616ccc901014ca2c3aefc98e77db11dbba5`
(HIGH for those bytes). Character-field editing now additionally requires
this exact hash; a missing or different file does not disable independently
authorized core operations. Build checks every operation used by loaded or new
edits, including legacy projects. A match does not establish executable
identity, original-engine behavior, device compatibility or FFSeraph
compatibility. New asset categories require their own authorization.

Ten sequential full assessments of the local collection took 1.696 seconds
in one warm local run (about 170 ms each; environment-dependent). Metadata-only
caching could miss changes that preserve or restore timestamps, so this
milestone retains full byte hashing before edits and at the staged build
boundary. A future immutable, owned snapshot could avoid repeated hashing,
but needs source-change detection and publication semantics without weakening
the current checks.

## Cross-collection fingerprint evidence

The read-only fingerprint comparator (`compare_android_sources` in
`ffarchitect/games/ffd/android_versions.py`, also in the Edit menu) hashes selected map
indexes, map packs, `boot_data.dat` and story/system message banks. It compares
`.dat` and `.msd` message names as aliases because FFOracle's proper-mode
extraction renames these bytes without conversion (HIGH:
`ffd/containers/obb.py` `MSD_BASENAMES`). Duplicate aliases are rejected.
Graphics, audio, other assets, executable behavior and release identity are
not compared; equality between arbitrary folders alone does not grant writing.

On 2026-12-05, three local extracted collections were compared read-only.
One is the previously studied collection; the other two have folder labels
suggesting 1.2.0 and 1.0.1, respectively. Those labels do **not** establish
their releases or association with an APK. Across all three, the 15 map indexes,
70 map packs and `boot_data.dat` matched byte-for-byte (HIGH for those
collections). Against the first collection, the 1.2.0-labeled collection
matched all 16 story banks but differed in the system message bank; the
1.0.1-labeled collection differed in all 16 story banks and the system bank
(HIGH for those bytes). This demonstrates that matching maps and database
files is not sufficient evidence for message-layout or version equivalence.

To reproduce on legitimately supplied folders, open one in FFArchitect and
select **Edit → Compare Android asset fingerprints**, then choose the other.
The output includes per-file SHA-256 values and missing-file distinctions.
The selected files may contain proprietary data; the tool never exports their
contents.

## Current diagnostic coverage

`ffarchitect/games/ffd/validation.py` provides stable finding codes and evidence for
selected hazards in edited maps or, through the all-map inspector, every
indexed map. It distinguishes preexisting
from introduced issues: nonpositive screen-fade and flash durations; an empty
button-wait mask or an out-of-bank/non-writable button-wait destination;
indirect call operands outside the nominal bank-2 variable range; direct
literal division or remainder by zero; changed routes containing jump
starts; and three FFSeraph appearance discrepancies. The button-wait
destination warning uses the nominal bank sizes and writable bank-5 indices in
FFOracle `ffd/field/vm_vars.py` `set_variable` and the packed destination
decoding in `ffd/field/scheduler.py` `Scheduler.move_wait` (HIGH, ARM-verified
models). The original does not bounds-check ordinary variable banks; an
out-of-bank destination can affect other field state rather than being
categorically rejected.
The call warning uses the signed bank-2 index and unchecked reads modeled by
FFOracle `ffd/field/flow_ops.py` `run_flow_op` / `_bank2` (HIGH, ARM-verified
model). It does not resolve or validate the resulting event or block.
Indirect values, database references and most event semantics are not
validated. The all-map inspector includes applied project edits, not open
drafts, and explicitly fails if an indexed map cannot be inspected. A warning
is not a proof that a particular event executes. Both diagnostic windows can
navigate to an affected event and command; a finding is rechecked before
navigation and rejected if it or the project changed.

The editor requests confirmation when a command edit introduces one of these
hazards, and before building if edited maps contain introduced findings.
Historical and unusual values remain loadable. Permitted builds generate
`ffarchitect-compatibility.json` with findings, changed-file hashes and sizes,
editor and FFOracle versions, and explicit unknown runtime/target status. The
report scans all indexed maps against the staged source snapshot and applied
event edits. A changed map index or an uninspectable map aborts the build.
No project profile is implemented and no output is advertised as dual-target.
Build publication uses a no-replace atomic directory rename on Windows and
Linux; other platforms fail explicitly rather than risk replacing an existing
destination. Linux requires `renameat2` and filesystem support for
`RENAME_NOREPLACE`.

## FFSeraph discrepancies and upstream requirements

At FFSeraph commit `84abf8f0319e043c15c7a511ad77600f305abbfe`,
`src/field_runtime.cpp` `fieldEventAppears` throws for item and timer
conditions and omits the original's final zero in party-member matching
(HIGH: compare FFOracle `ffd/field/scheduler.py` `check_appear`). FFSeraph
would need original-equivalent item/timer ownership and character-0 matching,
plus regression vectors for true/false, boundary and absent-party cases,
before these conditions can be treated as compatible. This repository does
not modify FFSeraph. Its native gameplay replay and checkpoint facilities
need an FFArchitect adapter and a documented cross-runtime state/input mapping;
the existing map explorer is event-free and cannot verify events.

## Verification

FFDeus at `1b6316944e9202b665964d6cec338b3168b10049` ran the
documented 1.1.9-associated OBB with the existing first-slot control replay,
an isolated copy of the prepared local saves, replay clock and original
battle/save observer. It presented 1,800 frames, applied 14 control
snapshots, and recorded one load and one suspend-save entry with no stop
reason (HIGH for those observations). This is an original-engine execution
in a reconstructed environment, not a retail-device test; function counts
alone do not establish gameplay checkpoints.

FFOracle `ffd/containers/obb.py` `dict_to_obb` rebuilt the supplied OBB
from raw payloads locally. All 2,533 extracted payloads matched after
repacking, and FFDeus presented 900 title frames from the rebuilt archive
without a stop reason (HIGH for these checks). That demonstrates a
limited repack/startup path, not general gameplay compatibility.
The adapter, OBB builder and evidence framework are described in
[verification.md](verification.md).

On the same local setup, FFArchitect built a copy with one existing layer-0
tile at map `0:0:1` position `(66,81)` changed from 32 to 0. Only its
`mpk0_0.dat` raw payload was substituted into the raw OBB; all 2,533
re-extracted payloads matched the intended dictionary. The original source
pack and source saves remained unchanged. With the same copied first-slot
save and control replay, the original and unchanged-repacked OBB captures at
frames 1320 and 1550 matched exactly; the edited OBB visibly cleared that
tile in both captures. Each repacked replay reached 1,800 frames and the
observer recorded one load and one suspend-save entry (HIGH for this local
test). Captures and full reports remain private.

FFSeraph `ffseraph_walk` at commit
`84abf8f0319e043c15c7a511ad77600f305abbfe` inspected the same original
and edited map at camera tile `(65,81)`: its snapshots differed only in one
32-by-32 tile region, which visibly cleared (HIGH for this event-free
explorer). FFDeus rendered the empty cell black and the FFSeraph explorer
blue; they are not pixel-identical and no equivalent story replay or retail
device test was performed. These observations concern this one tile and
context, not general compatibility or other edit types.

The FFArchitect OBB CLI repeated the unchanged and single-tile builds from
the saved project on 2026-12-05; independent file-table readback verified all
2,533 intended raw payloads (HIGH). FFDeus replayed each integrated output
for 1,800 frames with the same scripted clock and 14/14 input snapshots; each
recorded one load and one suspend-save entry with no stop reason. At frames
1320 and 1550 the bounded capture comparator passed against the original
run: the unchanged repack matched, and all 4,047 changed pixels lay in the
specified tile/minimap rectangles with the expected sample color. The source
pack and source saves retained their initial hashes. The comparator itself
does not validate provenance; the replay and hash observations above were
checked separately. This is FFDeus original-engine evidence for this one
experiment, not retail-device or complete compatibility evidence.

On 2026-12-05, the provenance-bound three-run verifier repeated that checkpoint
with the original OBB, unchanged rebuilt OBB and edited rebuilt OBB: frames
1320 and 1550 passed, each with 4,047 changed pixels inside the permitted
regions (HIGH for this captured checkpoint). The verifier requires matching
input, save, bridge and resource hashes and a clean FFDeus revision; it does
not independently derive the edited map cell from the image.

An independent event-position experiment moved event 20 on map `0:0:1` from
`(62,88)` to `(66,81)` in an isolated project and rebuilt the OBB. With the
same copied saves and scripted right-step input, both original and modified
replays presented 1,700 frames and applied all 16 snapshots; source inputs
remained unchanged. Manual capture inspection showed the original remaining on
the field while the modified replay had transitioned to a different scene by
frame 1400 (HIGH for these observations; the trigger interpretation is MEDIUM).
This is one FFDeus original-engine observation, not automated semantic
checkpoint verification, unmodified retail-device evidence, or FFSeraph evidence.
Full reports, captures and saves remain local.

`messages.append_story_record` is a standalone structural experiment, not an
authorized project operation. It appends twelve explicitly supplied language
text/speaker slots, allocates the next ID, and retains existing record bytes
and trailing data. A local bank-0 in-memory append allocated ID 1069 and
FFOracle independently read its new English text and speaker (HIGH for that
structural check). FFOracle `docs/formats/text.md` documents the six language
pairs; Android `GameClass::ReadStoryMessageData` and `LoadMessageData_UTF8`
allocate/read using the count. The serializer's signed-16-bit limits are
encoding bounds, not established native memory limits. Native tokens, safe
resource limits, bank selection and execution are not verified; no project,
GUI or OBB authoring path enables new records yet.

`ffarchitect/games/ffd/event_references.py` exposes explicitly encoded signed local block
destinations for recognized layouts of opcodes 0x3d, 0x3f, 0x40, 0x3b and
0x3c (HIGH for these operands: FFOracle `ffd/field/vm_vars.py` `script_if`,
`vm_ops.py` `run_vm_op` and `dialog_ops.py` `run_dialog_op`, ARM-verified
models). The command window displays them and their incoming sources without
modifying packets; navigation rechecks the event command snapshot. Malformed
or unrecognized layouts have no extracted references. Implicit fallthrough
and other control flow are not covered; an empty result does not prove
that a packet has no references or is safe to relocate.

For opcode 0x66 the same module exposes each encoded signed event ID and
starting-block operand, its byte offset and its direct or bank-2-indirect
mode (HIGH: FFOracle `ffd/field/flow_ops.py` `run_flow_op`, ARM-verified).
The command window presents the encoded operands, not a resolved destination:
the runtime resolves indirect operands and looks up the first matching map or
common event. This does not validate the target or its starting block.

The read-only `--reference-census` CLI scans an extracted folder and reports
aggregate encoded references without disclosing packet contents. On the local
1,679-map collection on 2026-12-05, it counted 18,833 event records, 166,863
packets, 20,512 recognized explicit local branch operands, 414 opcode 0x3b
packets and 86 opcode 0x3c packets. Of 9,426 recognized calls, 149 encode an
indirect starting block and 42 an indirect event operand; the two categories
can overlap. This is a static byte census, not proof that those calls execute.
Choice defaults depend on the next block rather than an encoded target (HIGH:
FFOracle `ffd/field/dialog_ops.py` `run_dialog_op`). Dynamic calls and implicit
choice paths demonstrate why merely rewriting explicit branch operands does
not establish safe structural relocation.

Its `indexed_map_snapshot_sha256` for this collection is
`8e9c48c9b60cb55148d16a3fe3cd0f6eccfd2a4e0c99d81dfda67c8aa7938504`.
For each indexed map in lexicographic key order, the digest receives its ASCII
`group:pack:map` key, a NUL, the 32-byte SHA-256 of its full index, and the
32-byte SHA-256 of its effective map chunk. It excludes unindexed packs and
other assets, and is not an Android release fingerprint. The report records
the FFOracle version; its revision remains explicitly unknown.

Synthetic tests exercise diagnostics, source-bound project restoration,
unchanged bytes, isolated builds and GUI warning confirmation. Build byte
readback is structural verification, not original Android or FFSeraph gameplay.
No retail device or full-story runtime test was performed for this milestone.
The Windows/Linux workflow definition has not yet run on GitHub Actions.

On the local extracted asset set, the read-only event-map IR reconstructed
all 1,679 indexed map chunks byte-for-byte, and event headers and packet
payloads matched FFOracle's independent event parser in all 1,679 (HIGH for
this dataset, 2026-12-05). The aggregate map-index fingerprint is SHA-256
`0309d884ccb565c967c6f800dff3cfb334dd795363c389594a768bd856a421fb`:
for each of the 15 `mpkh*.dat` files in name order, hash the ASCII filename,
a NUL, and the 32-byte SHA-256 of that file. This identifies the inspected
index set only, not the application release or the contents of the packs.
No asset bytes were exported or modified. Structural changes and runtime
behavior remain unverified.

The all-map inspector completed on the same local dataset and reported six
preexisting FFSeraph appearance discrepancy warnings (one timer, one item and
four character-0 cases). A 0.1.46 rescan found no button-wait destination or
indirect-call bank warnings in these 1,679 maps. These are static findings
against the inspected FFSeraph revision and reference model, not executed tests
or a complete compatibility assessment.

The read-only map-pack representation also round-tripped the full index and
pack bytes of all 70 packs in this same local dataset (1,679 indexed chunks;
no unindexed trailing pack bytes observed). Index chunk sizes produce offsets
as cumulative sums (HIGH: FFOracle `ffd/maps/mobile.py` `parse_mpkh_index`).
The representation retains any unindexed pack tail and the entire index,
including unknown bytes, and its `encode_unchanged` still rejects edits.
Separately, `ffarchitect/games/ffd/map_pack_writer.py` can replace a hash-bound map
chunk with a different-sized, parseable chunk, update its index size and
atomically publish the pair. Synthetic checks cover offsets, field overflow,
other chunks and trailing bytes. A local isolated test appended one byte to
map `0:0:1`, independently reparsed the resulting 19-chunk pack, and
preserved the other chunks and source files (HIGH for those bytes). This is
not proof that the resized map will load or behave correctly; the writer is
not yet connected to project authoring or the OBB builder.
