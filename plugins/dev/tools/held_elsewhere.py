#!/usr/bin/env python3
"""A kc component whose files lie in another repo than the one that lists it.

A manifest can give a component a directory outside its own repo: RecipeImportServer's `client`
had `cwd: ../RecipeImportClient`, and `kc project test --project client`, run in the server's repo,
tested the client's (AIWF-337). Every part of a run that goes by a repo then goes by the wrong one:

- a phase on it would be branched, reviewed and pushed in the repo that lists it, so it is refused
  as a Target (`refusal`), and preflight warns of it (`warning`);
- its suites stand and fall with the commits of the repo that holds its files, so the driver goes
  by those: in the full test run, in Delivery's gate and in the fixes pass
  (`RunLoop._held_elsewhere`).

A leaf: the run loop and preflight_kc.py both take it. Stdlib only.
"""

import os
from pathlib import Path

MANIFEST = ".kubecoder/project.yaml"


class FilesElsewhere(ValueError):
    """The refusal of such a component as a Target. The name is listed, so no
    phase's `Creates:` accounts for it."""


def outside(components: dict[str, Path], root: Path) -> dict[str, Path]:
    """The components of `kc project list` in the repo at `root` whose
    directory lies outside that repo: each → its directory, resolved."""
    here = Path(root).resolve()
    return {name: cwd for name, given in components.items()
            if not (cwd := Path(given).resolve()).is_relative_to(here)}


def repo_of(cwd: Path) -> Path | None:
    """The root of the git checkout that holds `cwd`, None where none does or
    the directory is not there."""
    if not cwd.is_dir():
        return None
    return next((d for d in (cwd, *cwd.parents) if (d / ".git").exists()),
                None)


def spelled(repo: Path, root: Path) -> str:
    """`repo` as a plan of the repo at `root` names it in a `Target:`."""
    rel = os.path.relpath(repo, Path(root).resolve())
    return rel if rel.startswith("../") else str(repo)


def _way_out(name: str, listed_in: Path, cwd: Path, root: Path) -> str:
    """What puts the component right, for a plan of the repo at `root`."""
    holder = repo_of(cwd)
    if holder is None:
        return (f"No git checkout holds {cwd}, so no phase can work there: "
                f"take `{name}` out of {listed_in}'s manifest")
    path = spelled(holder, root)
    return ((f"{holder.name} has a manifest of its own"
             if (holder / MANIFEST).is_file() else
             f"Write a manifest in {holder.name}, `{MANIFEST}`, with the "
             "commands of this component")
            + f", target it as `{path}`, and take `{name}` out of "
              f"{listed_in.name}'s manifest")


def refusal(name: str, listed_in: Path, cwd: Path, root: Path) -> str:
    """Why component `name` of the repo at `listed_in` is no Target of a plan of
    the repo at `root`, and what to write instead."""
    return (f"Target `{name}` is a component of {listed_in} whose `cwd`, {cwd}, "
            f"lies outside that repo: a phase on it would be branched, reviewed "
            f"and pushed in {listed_in.name}, and its files are not there. "
            + _way_out(name, listed_in, cwd, root))


def warning(name: str, root: Path, cwd: Path) -> str:
    """The same component as preflight finds it in the repo at `root`, before
    any plan names it."""
    return (f"the component `{name}` of {root} has its `cwd`, {cwd}, outside "
            "the repo. No phase can target it: the run loop would branch, "
            "review and push the wrong repo. "
            + _way_out(name, root, cwd, root))
