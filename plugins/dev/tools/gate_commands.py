#!/usr/bin/env python3
"""The commands of a gate and how their exits read: `kc project test`, `lint` and `build`
over a component or a repo, the plugin's spec check, a project's migration check, and the
`Target:` that says which of them a phase gets. Stdlib only.
"""

import copy
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from kc_environment import MANIFEST_REL
from loop_git import glob_pathspecs
from plugin_install import TOOLS_DIR
from repo_apps import RepoApps

# The full test run and the gates after it run all three verbs; the per-phase
# gate runs test and lint (AIWF-105), and build breakage there surfaces at the
# full test run, where fixing it costs one phase instead of a per-phase tax.
SWEEP_VERBS = ("lint", "build", "test")

# kc's exit code for "nothing ran in the requested scope" (KC-81): `kc
# project test|build|lint` exits 3 when its selection holds no statement for
# the verb — `--project X` where X has none, or no `--project` and no
# component with any. Beside it, 0 is green, 1 red and 2 a usage error. It is
# neither green nor red: there is nothing to fix, and nothing was proved.
KC_NOTHING_RAN = 3

# Every dispatch that names a `kc project … --project <component>` gate says
# what exit 3 means there, so a session never spends turns fixing a "failure"
# that is a component with no statement for the verb. No closing period: the
# executor templates close the sentence `{gate_hint}` ends.
NOTHING_RAN_HINT = ("Exit 3 is kc's \"nothing ran\" — not red, nothing to "
                    "fix: the component declares no statement for the verb; "
                    "say what you checked instead")

# What `_gate_hint` adds for a repo whose phase gates run a selection of its
# tests (AIWF-318): the writer's `tests` are part of what the gate runs, and a
# test the gate leaves out goes red first at the full test run, after every
# phase has merged. No closing period, as NOTHING_RAN_HINT.
SELECTION_HINT = ("The gate's test commands run a selection, not the whole "
                  "suites: what the project selects from the paths your phase "
                  "changed, and the tests your verdict names in `tests`. Name "
                  "there every existing test your change can break, as the "
                  "project names a test, so that it runs at this gate. A test "
                  "the gate does not run goes red first at the slice's sweep, "
                  "after every phase has merged")

# A spec-repo phase's gate opens with the plugin's spec check (AIWF-68 —
# AnsibleSpecs has no manifest, script or CI, so every phase there wrote a
# throwaway check and the driver's gate had nothing to run), and goes on to
# the repo's own `kc project test` where its tree has a manifest: the rules
# one spec repo alone holds. The check's entry in `gate_projects`, where
# every other entry is a project, carries this name.
SPEC_CHECK_NAME = "spec_check"

# A phase on the invoking repo whose diff adds a file under `.aiworkflowrc`'s
# `migrations.paths` closes its gate with the project's migration check
# (AIWF-140 — PilotApp slice 036's migrations from P1 and P5 reused revision
# ids origin's had, and only a close-out entry of its P5 writer said so before
# the test phase's push was rejected). Like the spec check its entry in
# `gate_projects` is no project; like a lint it reds the gate and never makes
# one green.
MIGRATION_CHECK_NAME = "migration_check"

# What the spec check is, as a gate hint names it.
SPEC_CHECK_HINT = ("the plugin's spec check, `{argv}`, which lists every "
                   "whitespace error, conflict marker, ragged Markdown table, "
                   "unclosed code fence and unparseable JSON file in what "
                   "the phase changed since its base, one `path:line: what` "
                   "each")


# The component `Target: root` names, the repo as a whole to a plan's authors;
# the test gate of a Target that is a repo's path; and that one's lint, which
# is also the lint a `Target: root` falls back to where root declares none and
# the repo is one app.
ROOT_COMPONENT = "root"
REPO_GATE_ARGV = ["kc", "project", "test"]
REPO_LINT_ARGV = ["kc", "project", "lint"]

# A gate command's outcome, as the phase gate, the full test run and the gates
# after it record it — and as a sweep row renders it.
GATE_OUTCOME_LABELS = {"green": "GREEN", "red": "RED",
                       "nothing_ran": "nothing ran",
                       # every app left out, none of which the slice changed, or
                       # as an earlier run had it, none of which a merge touched
                       "left_out": "left out",
                       # a sweep `test` row a gate ruling covers: not run
                       "waived": "WAIVED",
                       # red only because a `cexec` tool container is not in
                       # this pod (CEXEC_MISSING_RE): no suite ran, nothing
                       # for a session to fix — neither green nor red
                       "unrunnable": "UNRUNNABLE (tool missing)"}


def kc_outcome(returncode: int) -> str:
    """A `kc project <verb>` exit code as a gate outcome. rc 2, kc's usage
    error, reads as red here; the phase gate and the sweep, which name a
    component kc listed, bail on it first as a driver bug."""
    if returncode == 0:
        return "green"
    return "nothing_ran" if returncode == KC_NOTHING_RAN else "red"


def component_gate_argv(name: str) -> list[str]:
    """The test gate of one `kc project list` component."""
    return ["kc", "project", "test", "--project", name]


def component_lint_argv(name: str) -> list[str]:
    """The lint the phase gate runs beside a component's test (AIWF-105)."""
    return ["kc", "project", "lint", "--project", name]


def lint_twin(test_argv: list[str]) -> list[str]:
    """The `kc project lint` over the scope a phase-gate `kc project test`
    covers — one component's, or the whole repo's (AIWF-105). Every test
    command the phase gate runs is one of those two shapes."""
    return [*test_argv[:2], "lint", *test_argv[3:]]


def gate_cmd_key(argv: Sequence[str]) -> tuple[str | None, str] | None:
    """(the component, the verb) of a `kc project <verb> [--project <c>]`
    gate command — the component None for the whole repo's — or None for
    any other command (the spec check), which no gate takes from an earlier
    run (AIWF-142)."""
    argv = list(argv)
    if len(argv) < 3 or argv[:2] != ["kc", "project"] \
            or argv[2] not in SWEEP_VERBS:
        return None
    if len(argv) == 3:
        return None, argv[2]
    if len(argv) == 5 and argv[3] == "--project":
        return argv[4], argv[2]
    return None


# A `gate_projects` entry's outcome; its `lint`'s (AIWF-105) is one of these
# or `accepted`, not run because an accept ruling covers it. `covered` is a
# component's lint the bare `kc project lint` that `Target: root`'s fell back
# to already ran, every component once — not run again (AIWF-154): neither
# green nor red, no part of the gate's outcome, and never named uncovered. A
# run before 0.10.187 may have it on a test, for root's bare `kc project test`.
GATE_ENTRY_OUTCOMES = ("green", "red", "nothing_ran", "waived", "covered")
GATE_LINT_OUTCOMES = (*GATE_ENTRY_OUTCOMES, "accepted")


def gate_entry_cmds(entry: dict) -> list[tuple[str, str]]:
    """A `gate_projects` entry's commands with their outcomes, in the order
    the gate ran them: the test (or the spec check), then the lint beside
    it — none on the spec check's entry, nor on one recorded before the
    gate linted — and then, on root's, its `lints`: those of the root app's
    other components that the gate linted for root and did not test."""
    lint = entry.get("lint")
    return [(entry["cmd"], entry["outcome"]),
            *((run["cmd"], run["outcome"])
              for run in (*([lint] if lint else ()), *entry.get("lints", ())))]


def spec_check_argv(base: str, work_root: Path) -> list[str]:
    """The spec check over what a spec-repo phase changed since `base` in
    the tree at `work_root` (AIWF-68): the plugin's own tool, from the tools
    dir this driver runs from. `base` is a sha, never a ref that moves: the
    driver resolves the phase's merge base again at every gate (AIWF-104),
    so a branch rebased onto a moved base is checked against the new one."""
    return ["python3", str(TOOLS_DIR / "spec_check.py"), "--base", base,
            str(work_root)]


def migration_check_argv(check: str) -> list[str]:
    """The project's migration check as the phase gate runs it, from the
    phase's tree: its `migrations.check`, through `sh -c`."""
    return ["sh", "-c", check]


def migration_check_why(added: list[str], owed: list[str]) -> str:
    """Why a phase's gate runs the migration check, as its log header says:
    the migrations the phase adds, else the slice's own that the phase's
    start took origin over (AIWF-140)."""
    if added:
        return f"the phase adds {', '.join(added)} under `migrations.paths`"
    return ("origin came in at this phase's start over the slice's own "
            f"migrations {', '.join(owed)}")


def _diff_name(line: str) -> str:
    """One name of a `git diff --name-only` listing: a name git C-quoted
    (core.quotePath) keeps its directories."""
    return line.strip().strip('"')


def owned_files(entries: Iterable[tuple[str, tuple[str, ...]]],
                components: dict[str, Path], work_root: Path,
                matched: Callable[[list[str]], Iterable[str]]
                ) -> dict[str, set[str]]:
    """`touched_components`' `owned`, from the `[[component_paths]]` `entries`
    of a config: each component that names its paths → the files that
    `matched` gives for them as pathspecs. An entry counts only for one that
    `components` lists at the repo root, `work_root`; preflight refuses any
    other."""
    here = Path(work_root).resolve()
    return {component: set(matched(glob_pathspecs(globs)))
            for component, globs in entries
            if (cwd := components.get(component)) is not None
            and Path(cwd).resolve() == here}


def touched_components(components: dict[str, Path], work_root: Path,
                       changed_names: str, target_name: str, *,
                       owned: dict[str, set[str]] | None = None
                       ) -> tuple[list[str], bool]:
    """The components other than `target_name` that a `git diff
    --name-only` listing (`changed_names`, paths relative to `work_root`,
    the repo root) touches, in manifest order — and whether some file of it
    goes to no component at all. A file below the repo root is the
    component's whose directory holds it most deeply, or every component's
    of the app whose folder does (`RepoApps.takers`). One that neither
    holds is root's, where `components` lists it, and every component's
    whose cwd is the repo root — but for one that names its paths (`owned`:
    such a component → the files of the listing its `[[component_paths]]`
    globs match), which has exactly the files those match, wherever they
    sit, beside the components that take them by where they lie
    (AIWF-243)."""
    apps = RepoApps(components, work_root)
    owned = {component: {_diff_name(n) for n in names}
             for component, names in (owned or {}).items()
             if component in components}
    catch_all = {c for c, cwd in apps.dirs.items() if c == ROOT_COMPONENT
                 or (cwd == apps.root and c not in owned)}
    touched: set[str] = set()
    uncovered = False
    for line in changed_names.splitlines():
        name = _diff_name(line)
        if not name:
            continue
        gone_to = set(apps.takers(name) or catch_all)
        gone_to.update(c for c, names in owned.items() if name in names)
        uncovered = uncovered or not gone_to
        touched |= gone_to
    return ([name for name in components
             if name in touched and name != target_name], uncovered)


def sweep_row_outcome(row: dict) -> str:
    """A sweep row's outcome — read off its `green` for a row recorded
    before rows carried one (a resume over an older plugin's sweep)."""
    return row.get("outcome") or ("green" if row.get("green") else "red")


def is_test_cmd(argv: Sequence[str]) -> bool:
    """Whether a gate command is a `kc project test`, one component's or the
    whole repo's."""
    return (gate_cmd_key(argv) or (None, None))[1] == "test"


# ---------------------------------------------------------------------------
# Target resolution — the `Target:` line names where a phase lands, from
# which the driver roots its git operations and picks the gate.
# ---------------------------------------------------------------------------

# What a run on another tree measures a red for, where that is no phase but a
# gate after the full test run (`_base_run`'s `phase_id`): Delivery's on the
# tree of the suite's last full green, and in a shared repo on the commit
# without what is uncommitted there; the fixes pass's on the commit the fixes
# stand on.
DOC_GATE, ON_COMMIT, WITHOUT = "doc-gate", "on-commit", "without"
GATE_BASES = (DOC_GATE, ON_COMMIT, WITHOUT)


class DocSelecting(NamedTuple):
    """One run of a gate after the full test run whose tests select
    (`[doc_gate] selection`, AIWF-345), as its commands share it
    (`_doc_gate_cmd`)."""
    # the selection's greens of this gate's earlier runs, by command
    # (`_note_selected`)
    greens: dict
    # the selections of a red run this one is held against, by command
    also: dict
    # each component's directory, for what a red suite leaves there
    dirs: dict
    # filled as the commands run: what each `test` selected by, why each other
    # one ran whole, and where a red one's `test-results/` were copied
    cmds: dict
    whole: dict
    copied: list


class ResolvedTarget:
    def __init__(self, name: str, kind: str, git_root: Path,
                 gate_argv: list[str] | None, gate_cwd: Path,
                 manifest_gate: bool = False):
        self.name = name
        # What the Target names, not where it lives: "project" is a `kc
        # project list` component, gated on its own — the invoking repo's, or
        # a sibling repo's (git_root says which); "sibling" is a whole repo,
        # named by its path.
        self.kind = kind            # "project" | "sibling"
        self.git_root = git_root    # the repo: its base, merges, pushes
        self._gate_argv = gate_argv
        # A whole repo's gate is its manifest's, looked for whenever the
        # gate is read (`gate_argv`), not fixed when the Target resolved.
        self.manifest_gate = manifest_gate
        self.gate_cwd = gate_cwd
        # The working tree the phase's branch is checked out in — the repo's
        # own, except for a shared repo's phase, which works in a linked
        # worktree of its own (`RunLoop._ensure_worktree`).
        self.work_root = git_root

    @property
    def gate_argv(self) -> list[str] | None:
        """The gate's command, None for no deterministic gate. A whole repo
        (`manifest_gate`) gates through kc from its root when the phase's
        tree carries a manifest — read now, in `gate_cwd`, so a phase that
        bootstraps the repo's `.kubecoder/project.yaml` is gated by the
        manifest it wrote: the Target resolves at phase start, before the
        writer has written anything (AIWF-77)."""
        if not self.manifest_gate:
            return self._gate_argv
        return (list(REPO_GATE_ARGV)
                if (self.gate_cwd / MANIFEST_REL).is_file() else None)

    def in_worktree(self, path: Path) -> "ResolvedTarget":
        """This target as its phase works it from the linked worktree at
        `path`: everything that reads or changes a working tree, the gate
        among them, runs there; `git_root` stays the shared repo the branch
        merges into."""
        moved = copy.copy(self)
        moved.work_root = moved.gate_cwd = Path(path)
        return moved


def _ticked(cmds: Sequence[str]) -> str:
    """Gate commands as a dispatch names them: each in backticks, joined
    ", "."""
    return ", ".join(f"`{cmd}`" for cmd in cmds)
