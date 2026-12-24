"""Modular split (roadmap A1): package boundaries, the game registry and old import paths."""
import ast
import importlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ffarchitect
from ffarchitect import _legacy, games
from ffarchitect.core.paths import checkout_root

PACKAGE = Path(ffarchitect.__file__).resolve().parent


def imports(path):
    """(level, module) of every import statement in ``path``."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            found.append((node.level, node.module or ""))
        elif isinstance(node, ast.Import):
            found.extend((0, alias.name) for alias in node.names)
    return found


class BoundaryTests(unittest.TestCase):
    def test_core_imports_no_game_and_no_fforacle(self):
        for path in sorted((PACKAGE / "core").glob("*.py")):
            for level, module in imports(path):
                with self.subTest(file=path.name, module=module):
                    self.assertFalse(level == 0 and (module == "ffd" or module.startswith("ffd.")),
                                     "core must not import FFOracle")
                    self.assertFalse(level >= 2, "core must not import from outside its package")
                    self.assertNotIn("games", module.split("."))

    def test_checkout_root_holds_the_package(self):
        self.assertEqual(checkout_root(), PACKAGE.parent)
        self.assertTrue((checkout_root() / "architect.py").is_file())

    def test_every_moved_module_exists_and_old_path_is_the_same_object(self):
        for name, target in _legacy.MOVED.items():
            with self.subTest(module=name):
                relative = Path(*target.split(".")[1:]).with_suffix(".py")
                self.assertTrue((PACKAGE / relative).is_file(), relative)
                self.assertFalse((PACKAGE / f"{name}.py").exists(), "left behind at the old path")
        for name in ("tile_brush", "event_ir", "shortcuts"):       # no display or FFOracle needed
            self.assertIs(importlib.import_module(f"ffarchitect.{name}"),
                          importlib.import_module(_legacy.MOVED[name]))


class RegistryTests(unittest.TestCase):
    def test_ffd_is_registered_and_default(self):
        module = games.module("ffd")
        self.assertIs(games.default_module(), module)
        self.assertIn(module, games.modules())
        self.assertLessEqual({games.MAPS, games.EVENTS, games.DATABASE}, module.capabilities)

    def test_recognition_and_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            module = games.module("ffd")
            self.assertFalse(module.recognises(folder))
            self.assertIs(games.module_for(folder), module)          # default reports the problem
            (folder / "mpkh0.dat").write_bytes(b"")
            self.assertTrue(module.recognises(folder))
            self.assertIs(games.module_for(folder), module)

    def test_projects_open_through_the_module(self):
        with patch("ffarchitect.games.ffd.project.Project") as project:
            games.module("ffd").open_source(Path("somewhere"))
            project.assert_called_once_with(Path("somewhere"))
            games.module("ffd").load_project(Path("saved.ffarchitect"))
            project.load.assert_called_once_with(Path("saved.ffarchitect"))

    def test_a_second_module_takes_the_folders_it_recognises(self):
        other = games.GameModule("test-game", "Test", ("Test",), frozenset({games.MAPS}),
                                 lambda source: (Path(source) / "marker.bin").is_file(),
                                 lambda source: "opened", lambda path: "loaded")
        games.register(other)
        self.addCleanup(games._MODULES.pop, "test-game")
        with tempfile.TemporaryDirectory() as temp:
            self.assertIs(games.module_for(Path(temp)), games.module("ffd"))
            (Path(temp) / "marker.bin").write_bytes(b"")
            self.assertIs(games.module_for(Path(temp)), other)
        with self.assertRaises(ValueError):
            games.register(games.GameModule("ffd", "Other", (), frozenset(), bool, bool, bool))


if __name__ == "__main__":
    unittest.main()
