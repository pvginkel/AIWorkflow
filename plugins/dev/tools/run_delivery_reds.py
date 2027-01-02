#!/usr/bin/env python3
"""A red of Delivery's: the failing tests of a build, run here, and a red of its gate held
against the commit alone, the tree without the fixes, the red that the full test run noted and
the plan's rulings.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import kc_environment
import red_run
from failed_tests import (
    FAILED_TESTS_ENV,
    MAYBE_OLDER,
    RERUN_TESTS_CAP,
    failed_stages_path,
    failed_tests_env,
    failed_tests_path,
    read_failed_tests,
    red_on_base,
    rerun_reds,
    tree_run,
)
from gate_commands import (
    ON_COMMIT,
    ROOT_COMPONENT,
    WITHOUT,
    ResolvedTarget,
    component_gate_argv,
    gate_cmd_key,
    is_test_cmd,
)
from gate_output import _test_counts, tests_named, tests_skipped


@dataclass
class RedBuild:
    """A red build as `_build_rows` makes its rows: what the project's command
    left of it, and what the runs of its tests here came to where they showed
    none red again."""
    root: Path
    commit: str
    of: str                         # its rows' `delivery`
    log: Path
    out_dir: Path
    names: list[str]                # the tests the command listed as red
    stages: list[str]               # the stages it named as failed
    away: dict[str, str | None]     # `_held_elsewhere` of its repo
    # the runs that ran some of its tests and had none red: the `component`,
    # the `tests` it counted, the `log` and `duration_s`
    ran: list[dict] = field(default_factory=list)
    whys: list[str] = field(default_factory=list)   # what the others say

    def row(self, component: str | None, why: str | None = None,
            rerun: dict | None = None) -> dict:
        """Its red in `component`, or in none, as red_run.py routes one."""
        return {"repo": str(self.root), "component": component, "verb": "test",
                "outcome": "red", "green": False, "log": str(self.log),
                "duration_s": 0, "delivery": self.of,
                "build": {"commit": self.commit[:12],
                          "dir": str(self.out_dir),
                          "tests": self.names, "stages": self.stages,
                          "why": why,
                          **({} if component else {"ran": self.ran})},
                **({"held": self.away[component]}
                   if component in self.away else {}),
                **({"rerun": rerun} if rerun else {})}

    def passes(self) -> int:
        """The passes that the runs here counted."""
        return sum(run["tests"] for run in self.ran)

    def green(self) -> dict | None:
        """Its `rerun` where each of its tests ran here and passed: the runs
        counted as many passes as it listed tests."""
        return {"outcome": "green", "log": self.ran[0]["log"],
                "duration_s": sum(run["duration_s"] for run in self.ran)} \
            if self.ran and self.passes() == len(self.names) else None

    def unshown(self) -> str:
        """Why the runs here do not say that its tests pass."""
        ran, listed = self.passes(), len(self.names)
        return "; ".join(
            ([f"the runs here counted {ran} passes for the {listed} it "
              "listed, which does not say that each ran"]
             if ran > listed else
             [f"{ran} of the {listed} it listed ran here, and passed"]
             if ran else []) + self.whys) \
            or "no run here shows that a component has them"


class RunDeliveryReds:
    """What `RunLoop` finds of a red of Delivery's."""

    def _build_rows(self, root: Path, commit: str, follow: dict,
                    of: str) -> list[dict]:
        """A red build of `root`, which stands at `commit`, as the rows its
        red is routed by (red_run.py), `follow` the project's command that
        followed it and `of` their `delivery`. The tests that command listed
        run alone here, by each component's `kc project test` in turn, since a
        suite skips a test it does not have; each component with one red again
        is a row, those tests placed on the commit before the slice as a
        sweep's are (`_place_sweep_red`). One a gate ruling waives is not run.

        Where none goes red here there is one row, of no component: its
        `rerun` is green where the runs counted as many passes as the build
        listed tests, so that each ran and passed, and `build` says `why` it
        says nothing where they did not: no list, one over RERUN_TESTS_CAP, no
        component that has the tests, a run that skipped one or measured
        nothing, or more passes than tests, as where a suite repeats one, by
        which nobody can say that each had its turn. A
        component that is green and left no list ran its suite whole, as one
        that reads neither variable does, which is no reason either way. Which
        components ran some of them is the `build`'s `ran`, each with its log:
        the red is of theirs, though it does not show here
        (`same_red.ran_in`)."""
        log = Path(follow["log"])
        names = read_failed_tests(failed_tests_path(log, None)) or []
        why = self._build_unrun(root, names)
        build = RedBuild(root, commit, of, log, Path(follow["dir"]), names,
                         read_failed_tests(failed_stages_path(log)) or [],
                         self._held_elsewhere(root))
        if why:
            return [build.row(None, why)]
        rows = []
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        for component, component_dir in kc_environment.load_project_dirs(root).items():
            if self._covering(gates, root, component) is not None:
                self.log(f"[delivery] {root.name}/{component} test: waived by "
                         "plan.md's `## Driver rulings`, so the build's "
                         "failing tests do not run there")
                build.whys.append(f"{component}'s tests are waived by the plan")
                continue
            row = self._build_in(build, component, component_dir)
            if row is not None:
                rows.append(row)
        if rows:
            return rows
        if green := build.green():
            return [build.row(None, rerun=green)]
        return [build.row(None, build.unshown())]

    @staticmethod
    def _build_unrun(root: Path, names: list[str]) -> str | None:
        """Why the failing tests of a red build of `root`, `names`, are not run
        here, None where they are."""
        if not names:
            return f"it left no list of them in {FAILED_TESTS_ENV}"
        if len(names) > RERUN_TESTS_CAP:
            return (f"it listed {len(names)}, over the {RERUN_TESTS_CAP} the "
                    "driver runs alone")
        if not (root / ".kubecoder" / "project.yaml").is_file():
            return "the repo has no kc manifest, so no `kc project test`"
        return None

    def _build_in(self, build: RedBuild, component: str,
                  component_dir: Path) -> dict | None:
        """The build's failing tests, run alone in `component` here: its row
        where one is red again. None where none is, and what the run says then
        is on `build`."""
        root, names = build.root, build.names
        name = f"{root.name}/{component} test"
        argv = component_gate_argv(component)
        run_log = build.out_dir / f"{root.name}_{component}_test.log"
        snapshot = self._results_snapshot(root, component_dir)
        t0, began = time.monotonic(), datetime.now(UTC)
        try:
            outcome, _ = self._sweep_exec(
                argv, root, run_log, failed_tests_env(
                    argv, run_log, failed_tests_path(build.log, None)))
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        if outcome == "nothing_ran":
            return None
        if outcome == "red" and self._sweep_killed(name, began, run_log):
            outcome = "oom_killed"
        duration_s = int(time.monotonic() - t0)
        reds, unread = rerun_reds(" ".join(argv), outcome, run_log, names)
        whole = outcome == "green" and reds is None
        self.log(f"[delivery] {name}: the build's {len(names)} failing "
                 "test(s) alone here → "
                 + ("green, its suite whole by the look of it: it left no "
                    "list" if whole else unread if reds is None else
                    f"{len(reds)} red again" if reds else "none red")
                 + f" ({duration_s}s, {run_log})")
        if whole:
            return None
        if reds is None:
            build.whys.append(f"{component}'s run {unread}")
            return None
        if not reds:
            ran = sum(count["tests"] for count in _test_counts(
                run_log, component=component, repo=root.name) or ()) \
                - tests_skipped(run_log)
            if ran > 0:
                build.ran.append({"component": component, "tests": ran,
                                  "log": str(run_log),
                                  "duration_s": duration_s})
            return None
        mine = [test for test in names if test in reds]
        listed = failed_tests_path(build.log, component)
        listed.write_text("".join(f"{test}\n" for test in mine))
        rerun = {"outcome": "red", "log": str(run_log),
                 "duration_s": duration_s, "list": str(listed),
                 "tests": [{"test": t, "tree": "red"} for t in mine],
                 "artifacts": self._keep_test_artifacts(
                     snapshot, root, component, component_dir, build.out_dir,
                     red=True)}
        self._place_sweep_red(argv, root, component, build.out_dir, rerun)
        return build.row(component, rerun=rerun)

    def _green_on_commit(self, root: Path, cmd: str, log: Path) -> bool:
        """Whether a red of Delivery's gate in a shared repo is of another
        session's edit: its tree holds one uncommitted, and `cmd` is green on
        the commit alone, in a worktree of it (`_base_run`). What goes out is
        the commit. False in any other repo, whose tree is the run's own."""
        if not self._is_shared(root) or not self._worktree_dirty(root):
            return False
        head = self.git("rev-parse", "HEAD", root=root)
        argv = cmd.split()
        run_log = log.with_name(f"{log.stem}_commit.log")
        self.log(f"[delivery] `{cmd}` is red in {root.name}, whose tree holds "
                 "uncommitted edits: run again on its commit alone")
        return self._base_run(
            ON_COMMIT, ResolvedTarget(gate_cmd_key(argv)[0], "project", root,
                                      argv, root),
            head, [cmd], run_log).get(cmd) == "green"

    def _red_without(self, root: Path, cmd: str, log: Path,
                     start: int) -> tuple[str | None, Path]:
        """What the red command `cmd` of the fixes pass's gate, its output in
        `log` from byte `start` on, comes to on the commit the fixes stand on,
        and that run's log: `red` where it is the same red there, or where
        nothing tells the two apart (`red_on_base`), as the wrap-up's gate
        takes one; else the run's own outcome. A `test` over a selection runs
        over the same one there."""
        argv, run_log = cmd.split(), log.with_name(f"{log.stem}_without.log")
        component = gate_cmd_key(argv)[0]
        n = 1
        while run_log.exists():
            n += 1
            run_log = log.with_name(f"{log.stem}_without_{n}.log")
        record = self.state["delivery"]["gates"].get(str(root)) or {}
        tree = ({cmd: tree_run(cmd, [log], [_test_counts(
                    log, start, None, component, root.name) or []],
                    tests_named(log, start))} if is_test_cmd(argv) else None)
        self.log(f"[fixes] `{cmd}` in {root.name} is red with the fixes on two "
                 "runs — once without them")
        outcome = self._base_run(
            WITHOUT, ResolvedTarget(component, "project", root, argv, root),
            self._slice_start(root), [cmd], run_log,
            selection=(record.get("gate_selection") or {}).get(cmd),
            tree=tree).get(cmd)
        return "red" if outcome in MAYBE_OLDER else outcome, run_log

    def _noted_again(self, root: Path, component: str, log: Path,
                     start: int) -> bool:
        """Whether a red `test` of Delivery's gate, its output in `log` from
        byte `start` on, is the red the full test run noted for that suite
        (`_noted_red`), on another commit: no test red now that was not red
        then, or nothing that tells the two apart (`red_on_base`): asking
        about that one each time would stop every such run. In the fixes pass
        the first alone counts (`_red_without`)."""
        noted = self._noted_red(root, component)
        cmd = " ".join(component_gate_argv(component))
        same = noted and red_on_base(tree_run(cmd, [log], [
            _test_counts(log, start, None, component, Path(root).name) or []],
            tests_named(log, start)), *noted)
        # the pass has a live run without the fixes to go by, and asks nobody
        return same == "red" if self._pass_repos is not None \
            else same in MAYBE_OLDER

    def _noted_red(self, root: Path, component: str
                   ) -> tuple[list[str] | None, set[str], set[str]] | None:
        """What the runs of the red the full test run noted for a suite
        (`red_run.note`) show of its tests, for another red of it to be held
        against (`red_on_base`): the tests they listed, None where none left a
        list, those their runner's summaries name and the components they
        counted tests of. It has its close-out entry, and a red the run went
        on over once is no news on the next commit. None where that run noted
        none; a build's red is not one of these (`red_run.full_run_notes`)."""
        rec = next((rec for rec in red_run.full_run_notes(self.state)
                    if Path(rec["repo"]).resolve() == Path(root).resolve()
                    and rec["component"] == component), None)
        logs = [self._moved_with_the_slice(at)
                for at in (rec or {}).get("logs") or ()]
        if not logs:
            return None
        lists = [read_failed_tests(failed_tests_path(at, component))
                 for at in logs]
        return (None if all(names is None for names in lists) else
                [name for names in lists for name in names or ()],
                set().union(*(tests_named(at) for at in logs)),
                {count["component"] for at in logs
                 for count in _test_counts(at, component=component,
                                           repo=Path(root).name) or ()
                 if count["tests"]})

    def _moved_with_the_slice(self, at: str) -> Path:
        """A file of the slice's folder that the record names where the folder
        stood: a slice that is closed moves to `slices/completed/`, and the
        fixes pass reads what the run recorded before that."""
        path, name = Path(at), self.slice_dir.name
        if path.exists() or name not in path.parts:
            return path
        n = len(path.parts) - 1 - path.parts[::-1].index(name)
        return self.slice_dir.joinpath(*path.parts[n + 1:])

    def _build_accepted(self, row: dict) -> bool:
        """Whether an accept ruling in the plan covers this red of a build
        (`_row_ruled`): one no component showed takes a ruling on the repo
        whole."""
        accepts = [(r, t) for r, t in self._current_rulings()
                   if r.kind == "accept" and r.verb == row["verb"]
                   and (row["component"] or t.kind == "sibling"
                        or t.name == ROOT_COMPONENT)]
        return self._covering(accepts, row["repo"],
                              row["component"]) is not None
