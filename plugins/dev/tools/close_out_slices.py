#!/usr/bin/env python3
"""What the close-out report reads of the slice it is about and of the slices beside it:
the stage of every slice folder of the spec repo, which an entry's `for` names one of;
the repositories the run touched and can push, off its state.json; and the criteria of
its verification.json. It reads, and writes nothing. Stdlib only.
"""

import json
import re
from pathlib import Path

from close_out_text import _FENCE_LINE_RE

# A phase heading as the run loop's parser reads one (run_loop.PHASE_RE;
# run_loop imports this file, so it is not imported from there).
PHASE_RE = re.compile(r"^###\s+P([A-Za-z0-9]+)\s+—\s+(.+?)\s*$")
# The heading of plan.md's `## Requirements / rulings` section as the plan
# loop reads it (plan_loop.RULINGS_HEADING_RE; plan_loop imports run_loop,
# which imports this file, so it is not imported from there). The
# plan-preparer seeds it.
RULINGS_HEADING_RE = re.compile(r"^## +requirements\b", re.I)
# The file a slice's plan loop folds into that section before every writer
# pass (plan_loop.INCOMING_RULINGS).
INCOMING_RULINGS = "incoming_rulings.md"


def _rulings_heading(plan: str) -> bool:
    """Whether `plan` holds the rulings section's heading outside a fenced
    block — a fence opened and closed as plan_loop.unfenced reads one."""
    fence: str | None = None
    for line in plan.splitlines():
        m = _FENCE_LINE_RE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
            elif RULINGS_HEADING_RE.match(line):
                return True
        elif (m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
              and line.strip() == m.group(1)):
            fence = None
    return False


def _stage(folder: Path) -> str:
    """`planned` for a slice folder that holds a state.json, or a plan.md
    with a phase heading — its run reads the plan, never slice.md again;
    `planning` for one whose plan.md has no phase heading but holds the
    rulings heading outside a fence — its preparer seeded it and read
    slice.md, and its plan loop folds incoming_rulings.md into that section
    before every writer pass; `unplanned` otherwise, a slice.md alone among
    them. An unreadable plan.md has no phases and no heading."""
    if (folder / "state.json").exists():
        return "planned"
    try:
        plan = (folder / "plan.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "unplanned"
    if any(PHASE_RE.match(line) for line in plan.splitlines()):
        return "planned"
    return "planning" if _rulings_heading(plan) else "unplanned"


def _slices_root(slice_dir: Path | str) -> Path | None:
    """The nearest `slices` ancestor of the slice folder, resolved; None
    without one. Its parent is the spec repo's root."""
    here = Path(slice_dir).resolve()
    return next((p for p in here.parents if p.name == "slices"), None)


def _folders_to_run(slice_dir: Path | str) -> dict[int, Path] | None:
    """Number → folder of every slice still to run: a `<number>_*` folder
    directly under the nearest `slices` ancestor of the slice folder, or
    under its `backlog/` — the slice itself left out, the first folder
    found for a number taken. None without such an ancestor."""
    here = Path(slice_dir).resolve()
    root = _slices_root(here)
    if root is None:
        return None
    out: dict[int, Path] = {}
    for parent in (root, root / "backlog"):
        try:
            children = list(parent.iterdir())
        except OSError:
            continue
        for child in children:
            m = re.match(r"(\d+)_", child.name)
            if m and child.is_dir() and child.resolve() != here \
                    and int(m.group(1)) not in out:
                out[int(m.group(1))] = child
    return out


_FOLDER_RE = re.compile(r"(\d+)_")
# The stage of a slice folder that exists and is no longer to run: it has
# run, or was cancelled (`slice_stages`).
PAST = "past"
# The width a `for` naming a slice not created yet is padded to when the
# spec repo has no slice folder to take it from.
FOR_WIDTH = 3


def _slice_folders(root: Path) -> list[Path]:
    """Every slice folder under the `slices` root, at any depth: a
    `<number>_*` directory, whose own contents are not searched — every
    other directory (backlog/, completed/, cancelled/ …) is. Hidden
    directories and symlinked ones that are no slice folder are skipped."""
    out: list[Path] = []
    stack = [root]
    while stack:
        try:
            children = sorted(stack.pop().iterdir())
        except OSError:
            continue
        for child in children:
            if child.name.startswith(".") or not child.is_dir():
                continue
            if _FOLDER_RE.match(child.name):
                out.append(child)
            elif not child.is_symlink():
                stack.append(child)
    return out


def slice_stages(slice_dir: Path | str) -> dict[int, tuple[str, str]] | None:
    """Number → (folder number as written, stage) of every slice folder
    under the nearest `slices` ancestor (`_slice_folders`): `planned`,
    `planning` or `unplanned` (`_stage`) for one still to run
    (`_folders_to_run`), `own` for the slice itself, PAST for any other —
    it has run, or was cancelled. A number no folder holds is not in it: a
    slice not created yet, which an entry's `for` holds it for. The routes
    take this map. None without a `slices` ancestor."""
    here = Path(slice_dir).resolve()
    to_run = _folders_to_run(here)
    if to_run is None:
        return None
    out = {n: (_FOLDER_RE.match(f.name).group(1), _stage(f)) for n, f in to_run.items()}
    own = _FOLDER_RE.match(here.name)
    if own:
        out.setdefault(int(own.group(1)), (own.group(1), "own"))
    for folder in _slice_folders(_slices_root(here)):
        m = _FOLDER_RE.match(folder.name)
        out.setdefault(int(m.group(1)), (m.group(1), PAST))
    return out


def _for_width(stages: dict[int, tuple[str, str]]) -> int:
    """The width the spec repo writes its folder numbers in: the most
    common, the wider of a tie; FOR_WIDTH without a folder."""
    widths: dict[int, int] = {}
    for written, _ in stages.values():
        widths[len(written)] = widths.get(len(written), 0) + 1
    return max(widths, key=lambda w: (widths[w], w)) if widths else FOR_WIDTH


def _slice_number(target) -> int | None:
    """The slice number a `for` names — `12`, `012` and `012_slug` all
    name 12 — or None for a value that names none."""
    m = re.match(r"(\d+)(?:_|$)", str(target))
    return int(m.group(1)) if m else None


def _run_state(slice_dir: Path | str) -> dict:
    """The run's state.json, {} where there is none or it does not read."""
    try:
        state = json.loads((Path(slice_dir) / "state.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return state if isinstance(state, dict) else {}


def _landed_and_targeted(state: dict) -> set[str]:
    """The names of every `root` in `state`, the repositories the slice's
    phases landed in, and of its `target_roots`, those the plan's unfinished
    phases target, as the run loop resolved them at its last plan load."""
    roots: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "root" and isinstance(value, str) and value:
                    roots.add(Path(value).name)
                elif key != "history":
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(state)
    targets = state.get("target_roots")
    if isinstance(targets, list):
        roots.update(Path(value).name for value in targets
                     if isinstance(value, str) and value)
    return roots


def _and_specs(slice_dir: Path | str, repos: set[str]) -> set[str] | None:
    """`repos` with the spec repo the slice folder sits in, which the doc phase
    and the wrap-up commit to (none without a `slices` ancestor). None where
    the run has no other on record: every repository is then the slice's."""
    slices = _slices_root(slice_dir)
    if not repos:
        return None
    return repos if slices is None else repos | {slices.parent.name}


def touched_repos(slice_dir: Path | str) -> set[str] | None:
    """Where the slice worked, which the routes go by, by folder name: the
    repositories its phases landed in or target, those a phase committed in
    beside its Target (`outside_commits`), and the spec repo. Not one it has
    only a base branch of, as the primary repo where every phase has another
    Target. None where the run's record names none (`_and_specs`)."""
    state = _run_state(slice_dir)
    phases = state.get("phases")
    beside = {Path(entry["repo"]).name
              for ps in (phases.values() if isinstance(phases, dict) else ())
              if isinstance(ps, dict)
              for entry in ps.get("outside_commits") or ()
              if isinstance(entry, dict) and isinstance(entry.get("repo"), str)}
    return _and_specs(slice_dir, _landed_and_targeted(state) | (beside - {""}))


def pushed_repos(slice_dir: Path | str) -> set[str] | None:
    """What the slice can push, which the hold goes by, by folder name: every
    repository the run has a base branch of (`bases`), as its push does, those
    its phases landed in or target, and the spec repo. None as
    `touched_repos`."""
    state = _run_state(slice_dir)
    return _and_specs(slice_dir, _landed_and_targeted(state) | {
        Path(key).name for key in state.get("bases") or ()})


def _verification(slice_dir: Path | str) -> dict[str, dict]:
    """verification.json's items by id; empty when it is missing or unreadable."""
    try:
        data = json.loads((Path(slice_dir) / "verification.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    items = data.get("items") if isinstance(data, dict) else None
    return {i["id"]: i for i in items or [] if isinstance(i, dict) and i.get("id")}
