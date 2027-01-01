#!/usr/bin/env python3
"""Which apps of a repository a change touches: each that holds a file of it, and each that uses
a library that holds one.

What an app uses outside its own files is for its project to say, by a command that
`[apps] libraries` in `.aiworkflowrc` names (docs/project-contract.md § The libraries an app
uses). The command is asked on the tree that is checked out. An answer that breaks the contract is
none at all: a misspelled folder that was let through would leave an app untested with nobody told.

Stdlib only.
"""

import json
import os
import tempfile
from collections.abc import Collection, Iterable
from pathlib import Path

import kc_environment
import loop_git
import project_command
import project_config
from close_out_text import _join
from gate_commands import owned_files
from kc_environment import MANIFEST_REL
from loop_basics import _clip
from repo_apps import RepoApps, app_of

# Seconds the project's command has. It is asked under the devlock too, with
# other runs waiting for that.
ANSWER_S = 60
# How much of what the command said a NoAnswer keeps.
SAID_LINES = 20
SAID_CHARS = 4000


class NoAnswer(Exception):
    """Why nobody can tell what the apps of a repository use, in words for a
    log. `output` is the end of what the project's command said, where it
    ran."""

    def __init__(self, why: str, output: str = ""):
        super().__init__(why)
        self.output = output


# -- what the project says ---------------------------------------------------------

def libraries(root: Path) -> dict[str, tuple[str, ...]] | None:
    """Each app of the repository at `root` that the project's command names →
    the folders and files that it uses outside its own, relative to `root`, by
    the command that the `.aiworkflowrc` there names now. None where it names
    none. NoAnswer where the command gives no answer to go by, and where that
    file does not load, so that nobody can tell whether it names one."""
    root = Path(root).resolve()
    command = _command(root)
    return _ask(root, command) if command else None


def says(root: Path) -> bool:
    """Whether the project at `root` names such a command, which is not asked
    here. True too where nobody can tell, which `libraries` then says."""
    try:
        return _command(Path(root)) is not None
    except NoAnswer:
        return True


def _command(root: Path) -> str | None:
    """The command that the `.aiworkflowrc` at `root` names, None for none."""
    if not project_config.config_path(root).is_file():
        return None
    try:
        return project_config.load(root).app_libraries or None
    except project_config.ConfigError as e:
        raise NoAnswer(f"the .aiworkflowrc there does not load: {e}") from None


def _ask(root: Path, command: str) -> dict[str, tuple[str, ...]]:
    """What `command` answers in the repository at `root`, held to the
    contract; NoAnswer where it does not keep it."""
    with tempfile.TemporaryDirectory(prefix="app-libraries-") as tmp:
        answer, log = Path(tmp) / "answer", Path(tmp) / "log"
        code = project_command.run(command, root, {}, log, ANSWER_S, 1,
                                   answer=answer)
        printed = answer.read_text(errors="replace")
        said = _end_of(f"{printed}\n{log.read_text(errors='replace')}")
    its = "the command of `[apps] libraries`"
    if code is None:
        raise NoAnswer(f"{its} still ran after {ANSWER_S} seconds", said)
    if code:
        last = _clip(said.rpartition("\n")[2], 240)
        raise NoAnswer(f"{its} exited {code}" + (f": {last}" if last else ""),
                       said)
    try:
        uses = json.loads(printed)
    except ValueError:
        uses = None
    if not isinstance(uses, dict) or not all(map(_paths, uses.values())):
        raise NoAnswer(f"{its} printed something else than one JSON object "
                       "with a list of paths for each app", said)
    tracked = _tracked(root)
    for app, paths in uses.items():
        for path in paths:
            at = (root / path).resolve()
            if not at.is_relative_to(root):
                raise NoAnswer(f"{its} names `{path}` for {app}, which lies "
                               "outside the repository", said)
            if at.relative_to(root) not in tracked:
                raise NoAnswer(f"{its} names `{path}` for {app}, and git "
                               "tracks no such file or folder", said)
    return {app: tuple(paths) for app, paths in uses.items()}


def _paths(value: object) -> bool:
    return isinstance(value, list) and all(
        isinstance(path, str) and path.strip() for path in value)


def _end_of(output: str) -> str:
    lines = [line.rstrip() for line in output.splitlines() if line.strip()]
    return "\n".join(lines[-SAID_LINES:])[-SAID_CHARS:]


def _tracked(root: Path) -> set[Path]:
    """Every file that git tracks in the repository at `root`, and every
    folder that holds one, relative to it. What is on the disk alone, as an
    install is that outlived the library around it, no change ever touches."""
    files = [Path(os.fsdecode(name)) for name in loop_git._git_bytes(
        root, "ls-files", "-z").split(b"\0") if name]
    return {at for file in files for at in (file, *file.parents)}


# -- what a change touches ---------------------------------------------------------

def holders(apps: RepoApps, names: Iterable[str],
            owned: dict[str, set[str]]) -> set[str]:
    """The apps that a change of the files at `names` is of: those whose
    folder, or whose component, holds one, and that of each component that
    names one (`owned`, `gate_commands.owned_files`)."""
    return ({app for name in names for app in apps.apps_of(name)}
            | {app_of(component) for component, files in owned.items() if files})


def touched(apps: RepoApps, old: str, new: str,
            uses: dict[str, tuple[str, ...]]) -> dict[str, str]:
    """The apps that the change between the trees or commits `old` and `new`
    touches, by what the project says they use (`libraries`), in manifest
    order, each with why in words for a log. An app that `uses` does not have
    is touched by any change. ValueError where git cannot compare the two."""
    names = loop_git.changed_names(apps.root, old, new)
    if not names:
        return {}
    own = holders(apps, names, owned(apps, old, new))
    files = [apps.root / name for name in names]
    out: dict[str, str] = {}
    for app in apps.parts:
        if app in own:
            out[app] = "a file of its own changed"
        elif app not in uses:
            out[app] = "the project does not say what it uses"
        elif changed := [path for path in uses[app]
                         if _holds(apps.root / path, files)]:
            out[app] = f"it uses {_join(changed)}, which changed"
    return out


def owned(apps: RepoApps, old: str, new: str) -> dict[str, set[str]]:
    """Each component that names its paths in the `.aiworkflowrc` of the
    checkout → the files that differ between `old` and `new` and that those
    match."""
    if not project_config.config_path(apps.root).is_file():
        return {}
    return owned_files(
        project_config.load(apps.root).component_paths, apps.dirs, apps.root,
        lambda globs: loop_git.changed_names(apps.root, old, new, *globs))


def listed_on(root: Path, tree: str) -> set[str]:
    """The apps of the repository at `root` by its manifest on `tree`, which is
    checked out nowhere: kc needs that one file to list them. ValueError or a
    Bailout where there is none, or kc cannot read it."""
    with tempfile.TemporaryDirectory(prefix="manifest-") as tmp:
        at = Path(tmp) / Path(root).name
        (at / MANIFEST_REL).parent.mkdir(parents=True)
        (at / MANIFEST_REL).write_bytes(loop_git._git_bytes(
            root, "show", f"{tree}:{MANIFEST_REL}"))
        return set(map(app_of, kc_environment.load_project_dirs(at)))


def _holds(at: Path, files: Collection[Path]) -> bool:
    """Whether one of `files` is `at` or lies in it, by its path as the
    project gave it and by where a link on that path leads."""
    return any(file.is_relative_to(place)
               for place in {at, at.resolve()} for file in files)
