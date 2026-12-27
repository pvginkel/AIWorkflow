#!/usr/bin/env python3
"""A red suite of the full test run, run once more: its failing tests alone, or whole; and the
same tests, or the suite, on the commit before the slice, which says whose the red is.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from failed_tests import (
    failed_tests_env,
    failed_tests_path,
    read_failed_tests,
    red_tests,
    rerun_reds,
    tree_run,
)
from gate_commands import ResolvedTarget, component_gate_argv
from gate_output import _test_counts, tests_named
from red_measurement import placed_test, rerun_mark


class RunSweepRerun:
    """`RunLoop`'s second look at a red suite."""

    def _rerun_sweep_test(self, argv: list[str], root: Path, component: str,
                          component_dir: Path | None, out_dir: Path,
                          red_log: Path, listed: dict | None = None) -> dict:
        """A red sweep `test` row's re-run of the whole component (AIWF-94),
        where its failing tests alone reproduced nothing
        (`_rerun_sweep_listed`): the same command again, as it first ran.
        Its outcome marks the row (`rerun_mark`); the row stays red whatever
        it is, since a flake can be a real bug. The tests it listed as red
        are its `reds`, null where a run that came to no green or red or a
        project that lists none left no list. A suite can go red again on
        another test, so they are held against the first run's
        (`suite_runs`): those in `tests`, or, where no list ran alone, the
        ones the run logged in `red_log` left, as `first`.

        `listed` is the run of those tests in which none went red again,
        which the record keeps beside its own: the `list`, the `tests`, and
        as `alone` that run's `log` and `duration_s`. Such a run is never the
        row's re-run: the red may show only with the other tests beside it,
        and a flake settled on it could leave a tree on which the suite never
        went green.

        A re-run that times out records that as its outcome and bails
        nothing — the first run's red already stands; its rc 2 is the
        driver bug it always is."""
        log_path = out_dir / f"{root.name}_{component}_test_rerun.log"
        snapshot = self._results_snapshot(root, component_dir)
        t0 = time.monotonic()
        tool = None
        try:
            outcome, tool = self._sweep_exec(argv, root, log_path,
                                             failed_tests_env(argv, log_path))
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        duration_s = int(time.monotonic() - t0)
        first, reds = (read_failed_tests(failed_tests_path(log, component))
                       for log in (red_log, log_path))
        if outcome not in ("green", "red"):
            reds = None
        rerun = {"outcome": outcome, "log": str(log_path),
                 "duration_s": duration_s, "reds": reds}
        if tool is not None:
            rerun["tool"] = tool
        if listed:
            rerun.update(list=listed["list"], tests=listed["tests"],
                         alone={"log": listed["log"],
                                "duration_s": listed["duration_s"]})
        elif first is not None and reds is not None:
            rerun["first"] = first
        self.log(f"[full test run] {root.name}/{component} test → RED "
                 f"({rerun_mark({'rerun': rerun})}) after its re-run "
                 f"({duration_s}s)"
                 + (f" — cexec tool `{tool}` is not in this environment"
                    if tool else ""))
        rerun["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir,
            red=outcome == "red", suffix="_rerun")
        return rerun

    def _rerun_sweep_listed(self, argv: list[str], root: Path, component: str,
                            component_dir: Path | None, out_dir: Path,
                            red_log: Path) -> dict | None:
        """A red sweep `test` row's failing tests run alone (AIWF-314), where
        the run logged in `red_log` listed them: the same command on the same
        tree, given that list (`red_tests`), read as the red gate's is
        (`rerun_reds`). None where that says nothing: no list, an empty one,
        one over RERUN_TESTS_CAP, or a run of it that measured nothing, a
        container's kill among the reasons. Each is logged but the missing
        list, which is a project that reads no variable of the driver's.

        Its `outcome` is `red` where one of the tests at least went red
        again, whatever the command came to. That is the row's re-run, and
        the whole suite does not run again: 14 whole re-runs took PilotApp
        121 minutes. It is `green` where none did, and then, as where it is
        None, the whole suite's re-run is the row's (`_rerun_sweep_test`).
        Beside that one's keys it has the `list` it ran, and in `tests` each
        `test` of it with its outcome on the `tree`; then, where a test went
        red again, what the commit before the slice says of them
        (`_place_sweep_red`), and where none did, each `placed` `suite_only`,
        with no run there. It is no green of the command, whose row is
        red."""
        cmd = " ".join(argv)
        name = f"{root.name}/{component} test"
        path, names, why = red_tests(cmd, red_log, "the full test run")
        if why:
            if path is not None and path.is_file():
                self.log(f"[full test run] {name}: its whole suite runs again: {why}")
            return None
        log_path = out_dir / f"{root.name}_{component}_test_rerun_tree.log"
        snapshot = self._results_snapshot(root, component_dir)
        t0, began = time.monotonic(), datetime.now(UTC)
        try:
            outcome, _ = self._sweep_exec(
                argv, root, log_path, failed_tests_env(argv, log_path, path))
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        duration_s = int(time.monotonic() - t0)
        if outcome == "red" and self._sweep_killed(name, began, log_path):
            outcome = "oom_killed"
        reds, why = rerun_reds(cmd, outcome, log_path, names)
        if reds is None:
            self.log(f"[full test run] {name}: its whole suite runs again: its "
                     f"failing tests alone {why} ({duration_s}s, {log_path})")
            return None
        rerun = {"outcome": "red" if reds else "green", "log": str(log_path),
                 "duration_s": duration_s, "list": str(path),
                 "tests": [{"test": test,
                            "tree": "red" if test in reds else "green"}
                           for test in names]}
        if not reds:
            for test in rerun["tests"]:
                test["placed"] = placed_test(False, False)
            self.log(f"[full test run] {name}: its whole suite runs again: none of "
                     f"its {len(names)} failing tests red again alone "
                     f"({duration_s}s, {log_path})")
            return rerun
        rerun["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir, red=True,
            suffix="_rerun_tree")
        self._place_sweep_red(argv, root, component, out_dir, rerun)
        self.log(f"[full test run] {name} → RED ({rerun_mark({'rerun': rerun})}) "
                 f"after its re-run ({duration_s}s)")
        return rerun

    def _place_sweep_red(self, argv: list[str], root: Path, component: str,
                         out_dir: Path, rerun: dict) -> None:
        """Where the failing tests of a red sweep row belong, `rerun` its
        re-run on them alone in which one at least went red again: the same
        list run on the commit before the slice (`_slice_start`), in a
        worktree of its own, as a red gate's is on the merge base
        (`_base_run`). Each of its `tests` gets its outcome there as `base`
        and, by the two, its `placed` (`placed_test`; `phase` is the slice's
        work), and `rerun` a `base`: that commit's `sha`, the run's `log` and
        its `duration_s`, the worktree's setup in it. None of them where no
        landing in the repo is on record, or that run measured nothing: what
        the tree said stands. Nor for a component whose files another repo
        holds: a worktree of this one has none of them."""
        start = self._slice_start(root)
        if start is None or component in self._held_elsewhere(root):
            return
        cmd = " ".join(argv)
        log_path = out_dir / f"{root.name}_{component}_test_rerun_base.log"
        t0 = time.monotonic()
        outcomes = self._base_run(
            None, ResolvedTarget(component, "project", root, argv, root),
            start, [cmd], log_path, {cmd: Path(rerun["list"])})
        reds, why = rerun_reds(cmd, outcomes.get(cmd), log_path,
                               [t["test"] for t in rerun["tests"]])
        if reds is None:
            self.log(f"[full test run] {root.name}/{component} test: its red not "
                     "placed: its failing tests alone on the commit before "
                     f"the slice {why} ({log_path})")
            return
        for test in rerun["tests"]:
            on_base = test["test"] in reds
            test["base"] = "red" if on_base else "green"
            test["placed"] = placed_test(test["tree"] == "red", on_base)
        rerun["base"] = {"sha": start, "log": str(log_path),
                         "duration_s": int(time.monotonic() - t0)}

    def _place_red_whole(self, n: int | str, row: dict) -> None:
        """A red `test` row of sweep `n` that reproduced and that neither the
        test-fixer nor the run of its failing tests alone placed
        (`red_run.course`), as in a project whose tests list no names: its
        suite run whole, once, on the commit before the slice, and held
        against the tree's two runs as a red gate's is (`red_on_base`). Its
        `rerun` gets a `whole_base`: that commit's `sha`, the run's `outcome`,
        `log` and `duration_s`, kept where the run measured nothing too, so
        that a resume does not make it again. Nothing where no landing in the
        repo is on record, or for a row whose files another repo holds."""
        root, component = Path(row["repo"]), row["component"]
        start = self._slice_start(root)
        if start is None or "held" in row:
            return
        argv = component_gate_argv(component)
        cmd = " ".join(argv)
        logs = [Path(row["log"]), Path(row["rerun"]["log"])]
        tree = tree_run(cmd, logs, [
            _test_counts(log, component=component, repo=root.name) or []
            for log in logs], tests_named(logs[0]))
        log_path = logs[0].with_name(f"{root.name}_{component}_test_base.log")
        full = isinstance(n, int)
        if full:
            self._progress_start("sweep", n, self._sweep_label(n))
        self.log(f"[full test run] {root.name}/{component} test: nobody placed its "
                 "red, so the whole suite runs on the commit before the slice")
        t0 = time.monotonic()
        outcomes = self._base_run(
            None, ResolvedTarget(component, "project", root, argv, root),
            start, [cmd], log_path, tree={cmd: tree})
        row["rerun"]["whole_base"] = {
            "sha": start, "outcome": outcomes[cmd], "log": str(log_path),
            "duration_s": int(time.monotonic() - t0)}
        self._save_state()
        if full:
            self._run_records().write(f"sweeps/r{n}.json",
                                      self.state["gate_sweep"])
            self._progress_done()
