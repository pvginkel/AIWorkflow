#!/usr/bin/env python3
"""One command of the full test run: what it came to, the kill or the missing tool that cut it
short, and the copies of what its suite left.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import gate_output
from driver_config import GATE_TIMEOUT
from failed_tests import failed_tests_env
from gate_commands import GATE_OUTCOME_LABELS, kc_outcome
from gate_output import (
    MTIME_SLACK_S,
    TEST_RESULTS_DIR,
    TEST_RESULTS_NAME,
    _file_sig,
    _test_counts,
    copy_fresh_tree,
    fresh_file,
    tree_sigs,
)
from kc_environment import killed_containers, killed_label, unavailable_tool
from loop_errors import Bailout


class RunSweepCommand:
    """One command of `RunLoop`'s full test run."""

    def _run_sweep_cmd(self, root: Path, component: str, verb: str,
                       out_dir: Path, component_dir: Path | None = None
                       ) -> dict:
        """One sweep command, per component so a red in one suite never
        hides a red in the next (the kc verbs are fail-fast across their
        selection). A component with no statement for the verb makes a
        `nothing_ran` row — neither green nor red. So does a red that is
        only cexec's missing-tool line: an `unrunnable` row, the tool on it,
        proving nothing and asking no session to fix it (the tool check at
        startup names it to the operator; this is a repo that slipped past
        it, or a call a script makes). `green` stays on the row beside
        `outcome`, true for a green row only.

        A `test` row also keeps what its suite left, as `artifacts`
        (`_keep_test_artifacts`, AIWF-94), and a red one re-runs once, as
        `rerun` (`_rerun_sweep_test`); lint and build are deterministic and
        do neither. A `test` row's `test_counts` is what its log counted
        (`_test_counts`, D7), where it counted any. It runs with
        FAILED_TESTS_ENV and nothing else of a phase gate's: the whole suite,
        listing its reds, which are what its re-run runs (AIWF-314) and, in a
        repo whose phase gates select, what goes on record
        (`_note_selection_red`, AIWF-318).
        `component_dir` is the component's directory as kc lists it — where
        the suite's own files are looked for first.

        A red row whose command a container's kill cut short — a service kc
        says was OOM-killed since the command began, a tool container its
        output says cexec lost (`killed_containers`, AIWF-259) — stays red
        and names the kills as `killed`, and re-runs nothing: the same tree
        meets the same memory limit. Its files are kept as any red row's."""
        argv = ["kc", "project", verb, "--project", component]
        log_path = out_dir / f"{root.name}_{component}_{verb}.log"
        snapshot = (self._results_snapshot(root, component_dir)
                    if verb == "test" else None)
        t0 = time.monotonic()
        began = datetime.now(UTC)
        try:
            outcome, tool = self._sweep_exec(argv, root, log_path,
                                             failed_tests_env(argv, log_path))
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout",
                details=f"`{' '.join(argv)}` in {root} exceeded "
                        f"{GATE_TIMEOUT}s (output in {log_path})",
            ) from None
        duration_s = int(time.monotonic() - t0)
        name = f"{root.name}/{component} {verb}"
        killed = (self._sweep_killed(name, began, log_path)
                  if outcome == "red" else [])
        self.log(f"[full test run] {name} → "
                 + (f"{killed_label(killed)} ({duration_s}s) — no re-run: the "
                    "same tree meets the same memory limit" if killed else
                    f"{GATE_OUTCOME_LABELS[outcome]} ({duration_s}s)")
                 + (f" — cexec tool `{tool}` is not in this environment"
                    if tool else ""))
        row = {"repo": str(root), "component": component, "verb": verb,
               "outcome": outcome, "green": outcome == "green",
               "log": str(log_path), "duration_s": duration_s}
        if tool is not None:
            row["tool"] = tool
        if killed:
            row["killed"] = killed
        if verb == "test" and (counts := _test_counts(
                log_path, component=component, repo=root.name)):
            row["test_counts"] = counts
        if snapshot is None:
            return row
        row["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir,
            red=outcome == "red")
        if outcome == "red" and not killed:
            listed = self._rerun_sweep_listed(
                argv, root, component, component_dir, out_dir, log_path)
            row["rerun"] = (
                listed if listed and listed["outcome"] == "red" else
                self._rerun_sweep_test(argv, root, component, component_dir,
                                       out_dir, log_path, listed))
        return row

    def _sweep_killed(self, name: str, since: datetime,
                      log_path: Path) -> list[dict]:
        """The containers whose kill cut short the red sweep command `name`,
        begun at `since`, its output in `log_path` (`killed_containers`,
        AIWF-259): `{name, kind, memoryLimit}` each, as its row keeps them.
        kc not answering is a warning, and only the log is read."""
        kills = killed_containers(
            since, log_path,
            warn=lambda why: self.log(
                f"warning: [full test run] {name}'s red not checked for a service "
                f"killed for memory — {why}"))
        return [{"name": k["name"], "kind": k["kind"],
                 "memoryLimit": k.get("memoryLimit")} for k in kills]

    def _sweep_exec(self, argv: list[str], root: Path, log_path: Path,
                    env: dict[str, str] | None = None
                    ) -> tuple[str, str | None]:
        """One sweep command's outcome and, for an `unrunnable` one, the
        missing tool — its output into `log_path`, `env` over the driver's
        own. A timeout propagates: the first run bails on it, a re-run
        records it."""
        with open(log_path, "w") as log_file:
            returncode = self._gate_exec(argv, root, log_file, env)
        # rc 2 is kc's usage error — the component name came from kc's own
        # project list, so that is a driver bug, not a red suite.
        if returncode == 2:
            raise Bailout(
                "protocol_failure",
                details=f"`{' '.join(argv)}` in {root} rejected its "
                        f"arguments (output in {log_path})")
        outcome = kc_outcome(returncode)
        tool = unavailable_tool(log_path) if outcome == "red" else None
        return ("unrunnable" if tool is not None else outcome), tool

    @staticmethod
    def _results_snapshot(root: Path, component_dir: Path | None) -> dict:
        """Taken just before a sweep `test` command, so that only what it
        writes is its own: where its suite may write `test_results.md` — the
        component's directory first, then the repo root — with each one's
        `_file_sig`; the component directory's `test-results/` files'
        `tree_sigs`; and the command's start as the earliest mtime a file it
        wrote may carry (MTIME_SLACK_S)."""
        files = ([Path(component_dir) / TEST_RESULTS_NAME]
                 if component_dir is not None else [])
        root_file = Path(root) / TEST_RESULTS_NAME
        if root_file not in files:
            files.append(root_file)
        return {
            "files": files, "before": {p: _file_sig(p) for p in files},
            "tree_before": (tree_sigs(Path(component_dir) / TEST_RESULTS_DIR)
                            if component_dir is not None else {}),
            "since_ns": time.time_ns() - int(MTIME_SLACK_S * 1_000_000_000),
        }

    def _keep_test_artifacts(self, snapshot: dict, root: Path,
                             component: str, component_dir: Path | None,
                             out_dir: Path, red: bool,
                             suffix: str = "") -> list[str]:
        """Copy what a sweep `test` command left into `out_dir`, before
        anything else runs in the checkout, and return the copies' paths
        (AIWF-94). Every run: the `test_results.md` it wrote, named
        `<Repo>_<component>_test_results<suffix>.md` — so the next
        component's suite, writing the same file at the repo root, cannot
        overwrite its cause. A red run: the component directory's
        `test-results/` too, as `<Repo>_<component>_test-results<suffix>/`,
        the files the run wrote within TEST_RESULTS_DIR_CAP, a failed
        test's first, in a folder that ignores itself (`copy_fresh_tree`)
        — the `test_results.md`
        copy, small text, stays committable with the logs. Only a file
        the command wrote is its own (`snapshot`); nothing to copy is not an
        error, and a copy that fails is logged — the row stands on its
        log."""
        since_ns = snapshot["since_ns"]
        name = f"{root.name}/{component} test"
        base = f"{root.name}_{component}"
        kept: list[str] = []
        src = fresh_file(snapshot["files"], snapshot["before"], since_ns)
        if src is not None:
            results = Path(TEST_RESULTS_NAME)
            dest = out_dir / f"{base}_{results.stem}{suffix}{results.suffix}"
            try:
                shutil.copy2(src, dest)
                kept.append(str(dest))
            except OSError as e:
                self.log(f"[full test run] {name}: {src} not copied ({e})")
        if red and component_dir is not None:
            dest = out_dir / f"{base}_{TEST_RESULTS_DIR}{suffix}"
            if self._copy_test_results(
                    f"[full test run] {name}", Path(component_dir) / TEST_RESULTS_DIR,
                    dest, snapshot["tree_before"], since_ns):
                kept.append(str(dest))
        if kept:
            self.log(f"[full test run] {name}: copied "
                     + ", ".join(Path(p).name for p in kept))
        return kept

    def _copy_test_results(self, label: str, src: Path, dest: Path,
                           before: dict, since_ns: int) -> bool:
        """A `test-results/` folder's fresh files copied into `dest` within
        TEST_RESULTS_DIR_CAP (`copy_fresh_tree`) — a sweep `test` row's and
        a red phase-gate test's alike — with what the cap left out and what
        could not be copied logged under `label`: whether it copied any."""
        copied, over, over_bytes, failed = copy_fresh_tree(
            src, dest, before, since_ns, gate_output.TEST_RESULTS_DIR_CAP)
        if over:
            self.log(f"{label}: {src} is over the "
                     f"{gate_output.TEST_RESULTS_DIR_CAP / 2**20:g} MB cap — "
                     f"{copied} file(s) copied, a failed test's first, "
                     f"smallest first; {over} "
                     f"({over_bytes / 2**20:.1f} MB) left out")
        if failed:
            self.log(f"{label}: {failed} file(s) under {src} could not be "
                     "copied")
        return copied > 0
