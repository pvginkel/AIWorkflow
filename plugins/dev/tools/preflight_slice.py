#!/usr/bin/env python3
"""The checks that need the slice, `--slice`: which folder it is, which repos its plan targets,
whether each of those is cloned here, and whether every slice it must follow has completed.

A pending phase whose repo-path Target `.kubecoder/config.yaml` declares and the pod has not cloned
yet is an environment fault (exit 2), named as such; without `--slice` there is no plan to read, and
the check passes. A slice that `slice.md` says must follow others, by its front matter's `needs:`
line, which triage writes, is not ready to plan until each of them has completed (exit 1).
"""

import re
from pathlib import Path

import github_target
import kc_environment
import project_config
import run_records
from plan_phases import parse_plan
from preflight_answer import fail


def find_slice_dir(spec_repo: Path, num: str) -> Path | None:
    """Slice `num`'s folder: `slices/` while it runs, else backlog or
    completed. None when the spec repo has none."""
    for parent in ("slices", "slices/backlog", "slices/completed"):
        folder = spec_repo / parent
        if not folder.is_dir():
            continue
        for d in sorted(folder.iterdir()):
            if d.is_dir() and d.name.split("_")[0] == num:
                return d
    return None


def find_slice(cfg: project_config.ProjectConfig, given: str) -> Path:
    """`--slice`'s folder: a directory path as given, else the folder of
    that name in the spec repo, else slice `given` by number — zero-padded
    to the folders' three digits when the number as given finds none."""
    if Path(given).is_dir():
        return Path(given)
    for parent in ("slices", "slices/backlog", "slices/completed"):
        named = cfg.spec_repo / parent / given
        if "/" not in given and named.is_dir():
            return named
    nums = [given]
    if given.isdigit() and given.zfill(3) != given:
        nums.append(given.zfill(3))
    for num in nums:
        found = find_slice_dir(cfg.spec_repo, num)
        if found is not None:
            return found
    fail(1, "slice",
         f"`--slice {given}` names no slice folder: `{given}` is not a "
         f"directory, and the spec repo {cfg.spec_repo} has no slice "
         f"{' or '.join(nums)} under slices/, slices/backlog/ or "
         f"slices/completed/.",
         "Give the slice's number, its folder's name or its folder's path.")


def plan_targets(root: Path, slice_dir: Path) -> set[Path]:
    """The repos the slice's plan.md targets, resolved: a sibling path
    against the target repo, a `github:` Target as its scratch clone, a
    component as the target repo itself (a component that lives in a sibling
    is not looked up). Done phases count. The plan's structure errors, and a
    malformed `github:` Target, are the plan loop's to name, not preflight's;
    no plan.md yet is no Targets."""
    plan = slice_dir / "plan.md"
    if not plan.is_file():
        return set()
    phases, _errors = parse_plan(plan.read_text())
    repos = set()
    for phase in phases:
        target = phase.target
        if not target:
            continue
        if target.startswith(("../", "/")):
            repos.add((root / target).resolve())
        elif github_target.is_github(target):
            try:
                repos.add(github_target.clone_path(target).resolve())
            except ValueError:
                continue
        else:
            repos.add(root.resolve())
    return repos


def strict_repos(root: Path, cfg: project_config.ProjectConfig | None,
                 slice_arg: str | None) -> set[Path]:
    """The repos planning blocks on, by resolved path: the target repo, the
    spec repo, and — given `--slice` — every repo its plan targets."""
    strict = {root.resolve()}
    if cfg is not None and cfg.spec_repo is not None:
        strict.add(cfg.spec_repo.resolve())
    if slice_arg is not None:
        strict |= plan_targets(root, find_slice(cfg, slice_arg))
    return strict


def check_targets_cloned(root: Path, cfg: project_config.ProjectConfig | None,
                         slice_arg: str | None) -> None:
    """Fail (exit 2) when a pending phase of the `--slice` plan targets a
    repo `.kubecoder/config.yaml` declares and the pod has not cloned
    (`kc_environment.not_cloned_message`). Such a repo was added while the
    environment ran and is cloned at the next pod start; until then the run
    loop would take the Target for a wrong path, nudge a session to fix a
    plan that is fine, and ask the operator. The environment is broken, not
    the project — hence 2.

    Only repo paths are looked at, resolved as the run loop resolves them,
    and only pending phases, which are all the run loop resolves. A
    `github:` Target's scratch clone is the loop's to make, and an unknown
    component the plan loop's to name. A missing Target config.yaml does
    not declare, or kc not answering, passes: the loop names it as before.
    No `--slice`, or no plan.md yet, is nothing to check."""
    if slice_arg is None:
        return
    plan = find_slice(cfg, slice_arg) / "plan.md"
    if not plan.is_file():
        return
    phases, _errors = parse_plan(plan.read_text())
    problems = []
    for phase in phases:
        target = phase.target
        if phase.done or not target or not target.startswith(("../", "/")):
            continue
        path = ((root / target).resolve() if not target.startswith("/")
                else Path(target))
        message = kc_environment.not_cloned_message(target, path)
        if message:
            problems.append(f"- phase P{phase.id}: {message}")
    if problems:
        fail(2, "targets_cloned",
             f"The slice's plan ({plan}) targets a repo this environment "
             f"declares but has not cloned — the plan is fine, and the "
             f"environment is a checkout short:\n" + "\n".join(problems),
             "Restart the environment (`kc env restart`), or clone each repo "
             "where its line says and run `kc project setup` in it.")


def slice_needs(slice_md: Path) -> list[str]:
    """The slices `slice.md` must follow: its front matter's `needs:` line,
    the numbers as written (`needs: 028, 031`; brackets allowed). No front
    matter, no `needs:` line or an empty one is none. A front matter is the
    block between a first line `---` and the next; a `needs:` line anywhere
    else is the slice's prose, not its order."""
    value = run_records.front_matter(slice_md.read_text()).get("needs", "")
    return [token for token in re.split(r"[\s,]+", value.strip("[]")) if token]


def check_ready_to_plan(cfg: project_config.ProjectConfig | None,
                        slice_arg: str | None) -> None:
    """Fail (exit 1) when the `--slice` slice must follow a slice that has
    not completed: each number its `slice.md` names under `needs:` must be
    a folder under `slices/completed/`. A slice planned before the one it
    builds on is planned against code that slice is about to change. The
    order is the project's — triage writes it, and the operator moves it —
    so the fix names both ways: plan once the slice has completed, or take
    it off the line. No `--slice`, or no `slice.md`, is nothing to check."""
    if slice_arg is None:
        return
    folder = find_slice(cfg, slice_arg)
    slice_md = folder / "slice.md"
    if not slice_md.is_file():
        return
    needs = slice_needs(slice_md)
    bad = [token for token in needs if not token.isdigit()]
    if bad:
        fail(1, "ready_to_plan",
             f"The `needs:` line in {slice_md} names "
             f"{', '.join(f'`{token}`' for token in bad)}, which is not a "
             f"slice number.",
             "Write the slices it must follow by number, `needs: 028, 031`, "
             "or remove the line if it must follow none.")
    waiting = []
    for token in needs:
        num = token.zfill(3)
        found = find_slice_dir(cfg.spec_repo, num)
        if found is not None and found.parent.name == "completed":
            continue
        where = (f"at {found.relative_to(cfg.spec_repo)}, not completed"
                 if found is not None else
                 "under none of slices/, slices/backlog/ or "
                 "slices/completed/")
        waiting.append(f"- {num}, {where}")
    if waiting:
        fail(1, "ready_to_plan",
             f"Slice {folder.name} must follow slices that have not "
             f"completed (the `needs:` line in its slice.md):\n"
             + "\n".join(waiting),
             "Plan it once each of them has completed. If the order no "
             "longer holds, take that slice off the `needs:` line in "
             f"{slice_md}.")
