"""Old import paths of modules moved by the modular split (2026-12-24).

``ffarchitect.event_commands`` and the other pre-split names still import: they
resolve to the same module object as the new path, so patches and globals are
shared. New code uses the new paths; this table only keeps existing local
scripts and notes working. Remove an entry when nothing refers to it.
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys

CORE = """
    icons tooltips themes shortcuts shortcut_dialog preferences output_panel mask_dialog
    map_render map_surface tile_brush
""".split()
FFD = """
    android_versions annotation_gui annotations appearance asset_gallery
    battle_animation_browser battle_calls battle_effect_browser battle_script_viewer
    battle_scripts behavior_presets brush_library brush_preview catalogs chip_properties
    command_list command_sequences command_templates coverage database database_edits
    database_fields destination_picker dialogue_authoring dialogue_gui encounter_references
    event_commands event_ir event_references event_window ffdeus ffseraph_support flow_view
    formation_browser formation_draft formation_layout graphics map_overview map_pack_ir
    map_pack_writer map_tree messages obb_build pickers playtest project search_catalogues
    story_banks structure_library terrain_overlay tile_animation tile_scenario validation
    verification_gui verification_profile verification_runner
""".split()
MOVED = {**{name: f"ffarchitect.core.{name}" for name in CORE},
         **{name: f"ffarchitect.games.ffd.{name}" for name in FFD}}


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        package, _, name = fullname.rpartition(".")
        if package == "ffarchitect" and name in MOVED:
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        return importlib.import_module(MOVED[spec.name.rpartition(".")[2]])

    def exec_module(self, module):
        pass


def install() -> None:
    if not any(isinstance(finder, _Alias) for finder in sys.meta_path):
        sys.meta_path.append(_Alias())
