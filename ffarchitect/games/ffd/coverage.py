"""Feature x target x evidence matrix (docs/milestone-plan.md section 2).

Each row names one editor feature, the targets it is offered for and the
evidence held for each target. Every evidence entry cites its proof: a test
(``tests/<file>.py::<name>``), an ARM oracle check (``oracle:<check>``) or a
document section (``doc:<file>#<heading>``). ``proof_problems()`` checks that
cited tests and oracle checks exist, so the matrix cannot silently outlive its
proof. The matrix records claims; it does not run anything.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

TARGETS = ("retail-1.1.9", "retail-1.2.0", "ffseraph", "inspect")
EVIDENCE = ("Oracle", "Corpus", "Runtime", "Synthetic")
RETAIL = ("retail-1.1.9", "retail-1.2.0")


@dataclass(frozen=True)
class Evidence:
    label: str
    proof: tuple[str, ...]
    note: str = ""


@dataclass(frozen=True)
class Feature:
    key: str
    area: str
    title: str
    targets: dict[str, tuple[Evidence, ...]]
    operation: str = ""          # android_versions operation gate, if any
    status: str = "available"    # available | inspect-only | planned
    notes: str = ""

    def labels(self, target: str) -> tuple[str, ...]:
        return tuple(e.label for e in self.targets.get(target, ()))

    def verified(self, target: str) -> bool:
        """'Verified' needs Oracle or Runtime evidence (milestone plan section 2)."""
        return bool({"Oracle", "Runtime"} & set(self.labels(target)))


def _both(*evidence: Evidence) -> dict[str, tuple[Evidence, ...]]:
    return {target: evidence for target in RETAIL}


RETAIL_TEST = "tests/test_retail.py::"
EVENT_GUIDE = "doc:event-editor.md#what-was-checked"
DATABASE_GUIDE = "doc:database-and-dialogue.md#what-was-checked-for-records"
GUIDE = "doc:shops-encounters-battles.md#what-was-checked"
MAP_GUIDE = "doc:map-editor.md#what-was-checked"
MARKS_GUIDE = "doc:map-editor.md#where-the-party-can-walk"
_round_trip = Evidence("Corpus", (RETAIL_TEST + "test_every_event_section_and_editable_packet_round_trips",))

FEATURES: tuple[Feature, ...] = (
    Feature("map-tiles", "Map", "Paint tiles and layers in place", operation="fixed_map_tiles",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_noop_build_is_byte_identical",),
                                   "unchanged build reproduces every core file"),
                          Evidence("Synthetic", ("tests/test_map_pack_writer.py", "tests/test_tile_brush.py"))),
            notes="FFDeus bounded tile checkpoints are local records (doc:verification.md#bounded-tile-checkpoint) "
                  "and are not counted here until a tracked result exists."),
    Feature("encounter-areas", "Map", "Change the encounter rate and areas", operation="encounter_areas",
            targets=_both(Evidence("Oracle", ("oracle:map-areas",),
                                   "all 1,679 maps on both libraries: native LoadMapInfo cells equal FFArchitect's"),
                          Evidence("Corpus", (RETAIL_TEST + "test_every_encounter_table_round_trips",)),
                          Evidence("Synthetic", ("tests/test_encounters.py", "tests/test_encounter_references.py")))),
    Feature("encounter-area-count", "Map", "Add and remove encounter areas",
            targets={"ffseraph": (Evidence("Oracle", (GUIDE,), "native LoadMapInfo reads 54 maps with another number of areas"),
                                  Evidence("Runtime", (GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_encounters.py",)))},
            notes="The map, its pack and the index change size, so builds for the original game refuse it."),
    Feature("map-properties", "Map", "Name, music, tilesets, battle backgrounds and default place of a map",
            operation="map_properties",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_every_map_takes_another_size_and_other_properties",),
                                   "every map's header values read and write back in place"),
                          Evidence("Synthetic", ("tests/test_map_records.py",))),
            notes="What a changed value does in the original game was not run."),
    Feature("tile-marks", "Map", "Where the party can walk, tile by tile", operation="tile_marks",
            targets=_both(Evidence("Oracle", (MARKS_GUIDE,), "FFOracle: what each value does, native CheckMovePass and draw order"),
                          Evidence("Corpus", (RETAIL_TEST + "test_every_map_takes_marks",)),
                          Evidence("Synthetic", ("tests/test_tile_marks.py",))),
            notes="In place on layers with marks; the first mark on another layer makes the map longer, which is for FFSeraph."),
    Feature("map-size", "Map", "Make a map larger or smaller", operation="map_size",
            targets={"ffseraph": (Evidence("Oracle", (MAP_GUIDE,), "native LoadMapInfo reads maps with another size"),
                                  Evidence("Corpus", (RETAIL_TEST + "test_every_map_takes_another_size_and_other_properties",)),
                                  Evidence("Runtime", (MAP_GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_map_records.py",)))},
            notes="The map, its pack and the index change size, so builds for the original game refuse it."),
    Feature("new-maps", "Map", "New maps and copies, doors between maps", operation="new_maps",
            targets={"ffseraph": (Evidence("Oracle", (MAP_GUIDE,), "native LoadMapInfo reads new maps from their pack"),
                                  Evidence("Corpus", (RETAIL_TEST + "test_doors_are_made_like_the_games_own",)),
                                  Evidence("Runtime", (MAP_GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_map_records.py",)))},
            notes="The pack and the index get one more map, so builds for the original game refuse it."),
    Feature("shops", "Events", "Change what shops sell", operation="fixed_event_packets",
            targets={**_both(Evidence("Corpus", (RETAIL_TEST + "test_every_shop_round_trips",)),
                             Evidence("Synthetic", ("tests/test_shops.py", "tests/test_authoring_windows.py"))),
                     "ffseraph": (Evidence("Runtime", (GUIDE,), "FFSeraph 0.3.5 on Linux; not run in the original game"),)}),
    Feature("event-fields", "Events", "Edit command fields in place", operation="fixed_event_fields",
            targets=_both(_round_trip, Evidence("Synthetic", ("tests/test_command_templates.py",)))),
    Feature("event-packets", "Events", "Replace same-length command packets", operation="fixed_event_packets",
            targets=_both(_round_trip, Evidence("Synthetic", ("tests/test_command_sequences.py",)))),
    Feature("event-scripts", "Events", "Insert, delete, move and copy commands; commands of another size",
            operation="event_scripts",
            targets={"ffseraph": (Evidence("Oracle", (EVENT_GUIDE,), "native LoadMapInfo reads 60 maps with changed lists"),
                                  Evidence("Corpus", (RETAIL_TEST + "test_every_command_list_can_change",)),
                                  Evidence("Runtime", (EVENT_GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_event_script.py", "tests/test_event_window.py")))},
            notes="The map, its pack and the index change size, so builds for the original game refuse it."),
    Feature("event-list", "Events", "New events, copies of events, deleted events", operation="event_list",
            targets={"ffseraph": (Evidence("Oracle", (EVENT_GUIDE,), "native LoadMapInfo reads maps with another list of events"),
                                  Evidence("Corpus", (RETAIL_TEST + "test_every_event_can_be_copied_and_deleted",)),
                                  Evidence("Runtime", (EVENT_GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_event_records.py",)))},
            notes="The map, its pack and the index change size, so builds for the original game refuse it."),
    Feature("event-branches", "Events", "Jump and RandomJump destinations with graph preview",
            operation="fixed_event_fields",
            targets=_both(_round_trip, Evidence("Synthetic", (
                "tests/test_project.py::test_branch_destinations_are_validated_against_the_event",
                "tests/test_flow_view.py::test_end_of_script_and_draft_preview_edges"))),
            notes="Destinations 0..block count (count = end of script); self-Jump refused; "
                  "loops without a known exit warn (FFOracle events.md, Event scheduler)."),
    Feature("event-layouts", "Events", "Every retail command named byte for byte (FFOracle layouts)",
            status="inspect-only",
            targets={"inspect": (Evidence("Oracle", ("oracle:event-layouts",),
                                          "98/98 variants on both libraries (FFOracle 0.43.13)"),
                                 Evidence("Corpus", (
                RETAIL_TEST + "test_every_packet_of_a_described_opcode_matches_its_layout",),
                "166,863 / 166,863 packets on 1.1.9 and 1.2.0 (FFOracle 0.43.12+)"))},
            notes="Byte roles checked under emulation: unread never loaded, unread/ignored change nothing."),
    Feature("start-battle", "Events", "Start battle (0x50) command fields", operation="fixed_event_fields",
            targets=_both(Evidence("Oracle", ("oracle:encount-trailing-byte",),
                                   "23-byte packet; last byte never read"), _round_trip)),
    Feature("battle-references", "Database", "Formation references (areas, commands, story calls)",
            status="inspect-only",
            targets={"inspect": (Evidence("Corpus", (RETAIL_TEST + "test_battle_reference_census",),
                                          "374 of 421 story calls resolve to constant formations"),
                                 Evidence("Synthetic", ("tests/test_battle_calls.py",)))},
            notes="Bank = active scenario (variable 5:0); 929 of 946 constrained maps fit their pack group "
                  "(story_banks, U3)."),
    Feature("formations", "Database", "Change the monsters and positions of a battle", operation="formation_records",
            targets=_both(Evidence("Oracle", ("oracle:load-formation",), "1,887/1,887 on both libraries"),
                          Evidence("Corpus", (RETAIL_TEST + "test_every_battle_and_the_whole_file_round_trip",)),
                          Evidence("Synthetic", ("tests/test_formations.py", "tests/test_formation_layout.py",
                                                 "tests/test_authoring_windows.py")))),
    Feature("formation-count", "Database", "New battles, more and fewer monsters",
            targets={"ffseraph": (Evidence("Oracle", (GUIDE,), "native LoadFormation reads 1,983 battles of a changed file"),
                                  Evidence("Runtime", (GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_formations.py",)))},
            notes="form.bin changes size, so builds for the original game refuse it."),
    Feature("database-fields", "Database", "Edit known record fields in place", operation="fixed_database_fields",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_database_tables_parse_and_bodies_are_in_bounds",
                                              RETAIL_TEST + "test_every_database_field_reads_and_rewrites_every_record"),
                                   "every body byte of all 1,993 records re-encodes from its fields; what a "
                                   "changed value does in the game is not verified per field"),
                          Evidence("Synthetic", ("tests/test_database_fields.py", "tests/test_schema_fields.py",
                                                 "tests/test_database_forms.py")))),
    Feature("record-texts", "Database", "Names and descriptions of records, new map names", operation="record_texts",
            targets={"ffseraph": (Evidence("Corpus", (RETAIL_TEST + "test_every_name_and_record_table_takes_new_ones",)),
                                  Evidence("Runtime", (DATABASE_GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_records.py",)))},
            notes="system_message.msd changes size, so builds for the original game refuse it."),
    Feature("new-records", "Database", "New items, spells, monsters and abilities", operation="new_records",
            targets={"ffseraph": (Evidence("Oracle", ("oracle:monster-table",), "native LoadMonsterData reads new monsters"),
                                  Evidence("Corpus", (RETAIL_TEST + "test_every_name_and_record_table_takes_new_ones",)),
                                  Evidence("Runtime", (DATABASE_GUIDE,), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_records.py",)))},
            notes="Items and spells take unnamed places of tables that are full; monsters also get a battle script."),
    Feature("battle-behaviours", "Database", "Change what monsters do in battle", operation="battle_behaviours",
            targets={"ffseraph": (Evidence("Corpus", (RETAIL_TEST + "test_every_battle_script_reads_as_blocks",),
                                           "all 640 scripts do the same steps again in FFOracle's reference interpreter"),
                                  Evidence("Runtime", ("doc:battle-behaviours.md#what-was-checked",), "FFSeraph 0.3.9 in development on Linux"),
                                  Evidence("Synthetic", ("tests/test_behaviour.py",)))},
            notes="A script of another length moves the ones after it; the original game was not tried, so its builds refuse it."),
    Feature("character-fields", "Database", "Edit character records in place", operation="fixed_character_fields",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_database_tables_parse_and_bodies_are_in_bounds",),
                                   "chara_set parses"))),
    Feature("messages", "Text", "Edit existing English messages", operation="existing_english_messages",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_story_messages_parse",), "all 16 story banks parse"),
                          Evidence("Synthetic", ("tests/test_dialogue_authoring.py",)))),
    Feature("new-messages", "Text", "New story messages after a bank's own", operation="new_messages",
            targets={"ffseraph": (Evidence("Corpus", (RETAIL_TEST + "test_story_messages_take_new_records",)),
                                  Evidence("Runtime", ("doc:database-and-dialogue.md#what-was-checked",), "FFSeraph 0.3.5 on Linux"),
                                  Evidence("Synthetic", ("tests/test_new_messages.py",)))},
            notes="The bank gets more records; the original game was not tried with one, so its builds refuse it."),
    Feature("core-build", "Build", "Build an edited core folder", operation="build",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_noop_build_is_byte_identical",)),
                          Evidence("Synthetic", ("tests/test_project.py",)))),
    Feature("obb-build", "Build", "Build main.obb (layout-preserving)", operation="build",
            targets=_both(Evidence("Corpus", (RETAIL_TEST + "test_noop_obb_rebuild_is_byte_identical",),
                                   "requires FFARCHITECT_RETAIL_OBB_*"),
                          Evidence("Synthetic", ("tests/test_obb_build.py",)))),
    Feature("battle-animations", "Database", "Battle animation browser", status="inspect-only",
            targets={"inspect": (Evidence("Synthetic", ("tests/test_battle_animation_browser.py",)),)}),
    Feature("battle-effects", "Database", "Battle effect browser", status="inspect-only",
            targets={"inspect": (Evidence("Synthetic", ("tests/test_battle_effect_browser.py",)),)}),
    Feature("comparison", "Project", "Compare with the original, a saved version or a folder", status="inspect-only",
            targets={"inspect": (Evidence("Corpus", (RETAIL_TEST + "test_every_map_can_be_compared",)),
                                 Evidence("Synthetic", ("tests/test_comparison.py",)))},
            notes="Taking a version over goes through the operations of the features above."),
    Feature("structural-creation", "Creation", "Create maps, events, commands and records", status="planned",
            targets={"ffseraph": ()}, notes="Milestone M5; FFSeraph target only."),
)


def _test_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}


def _has_heading(docs: Path, proof: str) -> bool:
    """``<file>#<heading as in a link>`` exists."""
    file, _, wanted = proof.partition("#")
    path = docs / file
    return path.is_file() and wanted in {re.sub(r"[^a-z0-9 -]", "", line.lstrip("#").strip().lower()).replace(" ", "-")
                                         for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("#")}


def proof_problems(root: Path, oracle_checks=None) -> list[str]:
    """Cited proof that does not exist (empty when the matrix is consistent)."""
    problems, cache = [], {}
    for feature in FEATURES:
        for target, evidence in feature.targets.items():
            if target not in TARGETS:
                problems.append(f"{feature.key}: unknown target {target}")
            for item in evidence:
                if item.label not in EVIDENCE:
                    problems.append(f"{feature.key}: unknown evidence {item.label}")
                for proof in item.proof:
                    if proof.startswith("oracle:"):
                        if oracle_checks is not None and proof[7:] not in oracle_checks:
                            problems.append(f"{feature.key}: no oracle check {proof[7:]}")
                        continue
                    if proof.startswith("doc:"):
                        if not _has_heading(root / "docs", proof[4:]):
                            problems.append(f"{feature.key}: missing {proof}")
                        continue
                    file, _, name = proof.partition("::")
                    path = root / file
                    if not path.is_file():
                        problems.append(f"{feature.key}: missing {file}")
                    elif name:
                        if file not in cache:
                            cache[file] = _test_names(path)
                        if name not in cache[file]:
                            problems.append(f"{feature.key}: missing {proof}")
            if target in RETAIL and feature.status == "available" and "Corpus" not in feature.labels(target) \
                    and not feature.verified(target):
                problems.append(f"{feature.key}: retail write on {target} without Corpus evidence")
    return problems


def matrix() -> list[dict]:
    rows = []
    for feature in FEATURES:
        rows.append({"key": feature.key, "area": feature.area, "title": feature.title,
                     "status": feature.status, "operation": feature.operation, "notes": feature.notes,
                     "targets": {target: {"labels": list(feature.labels(target)),
                                          "verified": feature.verified(target),
                                          "proof": [{"label": e.label, "proof": list(e.proof), "note": e.note}
                                                    for e in evidence]}
                                 for target, evidence in feature.targets.items()}})
    return rows
