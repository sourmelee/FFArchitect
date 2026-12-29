"""FFSeraph's module/1 folders. No reader or GUI imports at registration time."""
from .. import BUILDS, DATABASE, MAPS, PLAYTEST, GameModule, register


def open_source(folder):
    from .project import Project
    return Project(folder)


def load_project(path):
    from .project import Project
    return Project.load(path)


def window(workspace_path=None):
    from .window import App
    return App(workspace_path, MODULE)


MODULE = register(GameModule(
    key="seraph", title="FFSeraph modules", platforms=("experimental",),
    capabilities=frozenset({MAPS, DATABASE, BUILDS, PLAYTEST}),
    recognises=lambda folder: (folder / "module.json").is_file(),
    open_source=open_source, load_project=load_project, window=window,
    source_prompt="Choose the folder containing module.json or extracted Android assets",
    project_filetypes=(("FFArchitect project", "*.ffarchitect"),),
))
