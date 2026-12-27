#!/usr/bin/env python3
"""Red commands run on the commit before the work they are red on, in a worktree of that commit
added, set up and removed again: the merge base for a phase's gate, the commit before the
slice for the full test run's, the last full green's tree for Delivery's gate.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import loop_git
import red_run
from failed_tests import (
    BASE_OUTCOME_LABELS,
    TreeRun,
    failed_tests_env,
    failed_tests_path,
    read_failed_tests,
    red_on_base,
)
from gate_commands import (
    DOC_GATE,
    GATE_BASES,
    ON_COMMIT,
    WITHOUT,
    ResolvedTarget,
    _ticked,
    gate_cmd_key,
    kc_outcome,
)
from gate_output import _file_size, _inline_kc_full_output, _test_counts, tests_named
from kc_environment import SETUP_TIMEOUT, killed_containers, unavailable_tool
from loop_errors import Bailout


class RunOnBase:
    """`RunLoop`'s runs on the commit before the work."""

    def _base_worktree_path(self, root: Path, phase_id: str | None) -> Path:
        """Where a red is measured on the commit before the work it is red on
        (`_base_run`): `WORKTREE_ROOT/<repo>/<NNN>-P<id>-merge-base` for a
        phase gate's, beside a shared repo's phase worktree, never it,
        `…/<NNN>-sweep-base` for the full test run's (`phase_id` None) and
        `…/<NNN>-doc-gate-base` for Delivery's gate's (GATE_BASES)."""
        return (loop_git.WORKTREE_ROOT / Path(root).name
                / (f"{self.slice_num}-doc-gate-base"
                   if phase_id in GATE_BASES
                   else f"{self.slice_num}-P{phase_id}-merge-base" if phase_id
                   else f"{self.slice_num}-sweep-base"))

    def _base_names(self, phase_id: str | None) -> tuple[str, str]:
        """How a run on the commit before the work a red is on names whose
        red that is and the commit: a phase gate's on the merge base, a red
        phase's (`_red_base`) and, with no phase, the sweep's on the commit
        before the slice (`_place_sweep_red`), or Delivery's gate's on the tree
        its suite last went green whole on (DOC_GATE, `_measure_doc_red`) or
        on the commit alone (ON_COMMIT, `_green_on_commit`), or the fixes
        pass's on the commit the fixes stand on (WITHOUT, `_red_without`)."""
        if phase_id == DOC_GATE:
            return "[delivery]", "the tree of the suite's last full green"
        if phase_id == ON_COMMIT:
            return "[delivery]", "the commit alone"
        if phase_id == WITHOUT:
            return "[fixes]", "the commit the fixes stand on"
        return (f"[P{phase_id}]" if phase_id else "[full test run]",
                "the merge base" if phase_id
                and red_run.phase(self.state, phase_id) is None
                else "the commit before the slice")

    def _base_run(self, phase_id: str | None, target: ResolvedTarget,
                  merge_base: str, red: list[str], log_path: Path,
                  lists: dict[str, Path] | None = None,
                  selection: dict | None = None,
                  tree: dict[str, TreeRun] | None = None) -> dict[str, str]:
        """Each red `kc project` command in `red` — test or lint, the argv
        the gate ran — run once on `merge_base`, which for a sweep's red
        (`phase_id` None) is the commit before the slice (`_place_sweep_red`),
        and for a gate's after the full test run the tree or the commit that
        `_base_names` names for it:
        {command: outcome}, the output in `log_path`; a command in `lists`
        runs on the tests its file there lists alone (`_rerun_listed`), and
        any other test over the gate's `selection`, where it ran one: a path
        or a named test the base has not got is the project's to skip. A
        whole run's red is held against what the tree's runs of the command
        show of its tests, in `tree` (`red_on_base`): it is `red` only where
        it is the tree's red too, `unread` where nothing says, `other_red`
        where it is on other tests, and `no_test_ran`, which is no
        measurement, where it ran none. The
        spec check and the migration check are never run there: what they
        check is the phase's diff, so their red is the phase's. Nothing here
        is recorded in `gate_greens` — no later gate runs on the base.

        The base runs in a linked worktree of its own, added detached at
        `merge_base` (`_add_base_worktree`), set up (`_base_setup`) and
        removed after, whatever happened; the commands run from its
        counterpart of the gate's directory. The phase's tree is never
        touched. Until AIWF-283 the base was checked out in the phase's tree
        and the branch checked back out after, and the base's gitignored
        build output stayed there: PilotApp's frontend test builds `dist/`,
        and in its slice 072 P4 the test-fixer's next preview-mode
        Playwright run, which serves `dist/` and builds nothing, measured
        the base's build. The worktree also runs the base with its own
        install. A worktree that cannot be added or set up is logged, and
        every command's result is then `not_run`."""
        cmds = [c for c in red if gate_cmd_key(c.split()) is not None]
        if not cmds:
            return {}
        root = Path(target.git_root)
        path = self._base_worktree_path(root, phase_id)
        label, base = self._base_names(phase_id)
        try:
            gate_rel = Path(target.gate_cwd).resolve().relative_to(
                Path(target.work_root).resolve())
        except ValueError:
            gate_rel = Path()
        with open(log_path, "w") as log_file:
            try:
                if not (self._add_base_worktree(phase_id, target, merge_base,
                                                path, cmds, log_file)
                        and self._base_setup(phase_id, path, merge_base, cmds,
                                             log_file, log_path)):
                    return dict.fromkeys(cmds, "not_run")
                results = {cmd: self._base_cmd(cmd, path / gate_rel,
                                               merge_base, log_file, log_path,
                                               (lists or {}).get(cmd),
                                               selection, base,
                                               (tree or {}).get(cmd))
                           for cmd in cmds}
            finally:
                self._remove_worktree(root, path)
        self.log(f"{label} "
                 + ("the failing tests alone " if lists else "")
                 + f"on {base} {merge_base[:12]}: "
                 + "; ".join(f"`{c}` {BASE_OUTCOME_LABELS.get(o, o)}"
                             for c, o in results.items())
                 + f" ({log_path})")
        return results

    def _add_base_worktree(self, phase_id: str | None, target: ResolvedTarget,
                           merge_base: str, path: Path, cmds: list[str],
                           log_file) -> bool:
        """The merge base's worktree added at `path`, detached and locked —
        locked for `_ensure_worktree`'s reason — from the phase's own tree
        (a shared repo's phase is in a linked worktree too, of the same git
        dir). A leftover there, a killed driver's, is removed first, its
        registration with it. False where git refuses the add: logged, and
        said in the base's log."""
        root = Path(target.git_root)
        label, base = self._base_names(phase_id)
        if path.exists() or path.is_symlink() or any(
                Path(w.get("worktree", "")).resolve() == path.resolve()
                for w in self._worktrees(root)):
            self._remove_worktree(root, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        reason = self._lock_reason(phase_id, (
            ", its merge base's measurement"
            if phase_id and phase_id not in GATE_BASES else
            f", its red measured on {base}"))
        try:
            self.git("worktree", "add", "--detach", "--lock", "--reason",
                     reason, str(path), merge_base, root=target.work_root)
        except Bailout as e:
            why = " ".join(e.details.split())[:300]
            self.log(f"{label} {base} {merge_base[:12]} not "
                     f"checked out in a worktree at {path} — {why}; "
                     f"{_ticked(cmds)} not run on it")
            log_file.write(f"=== {base} {merge_base} could not be "
                           f"checked out in a worktree at {path}: {why} ===\n")
            return False
        return True

    def _base_setup(self, phase_id: str | None, path: Path, merge_base: str,
                    cmds: list[str], log_file, log_path: Path) -> bool:
        """`kc project setup` in the merge base's worktree at `path`, its
        output into the base's log: whether the commands go on. Bare, the
        whole repo, as `_setup_targets` runs it at the run's start — a
        component's suite can need another's install (a frontend's
        Playwright tests start the backend) — and a fresh checkout set up is
        what KubeCoder's onboarding contract makes testable. Green goes on,
        and so does exit 3, a repo that defines no setup; a red, a timeout
        (SETUP_TIMEOUT) or a setup that cannot start is logged and runs no
        command."""
        argv = ["kc", "project", "setup"]
        label, base = self._base_names(phase_id)
        log_file.write(f"=== `{' '.join(argv)}` in {path}, {base} "
                       f"{merge_base}'s worktree ===\n")
        log_file.flush()
        try:
            rc_ = self._base_setup_exec(argv, path, log_file)
        except subprocess.TimeoutExpired:
            why = f"timed out after {SETUP_TIMEOUT}s"
        except OSError as e:
            log_file.write(f"{e}\n")
            why = f"could not run ({e})"
        else:
            outcome = kc_outcome(rc_)
            if outcome != "red":
                log_file.write(f"\n=== setup: "
                               f"{BASE_OUTCOME_LABELS[outcome]} ===\n\n")
                log_file.flush()
                return True
            why = f"RED (exit {rc_})"
        log_file.write(f"\n=== setup {why}: no command run on {base} "
                       "===\n\n")
        log_file.flush()
        self.log(f"{label} `{' '.join(argv)}` {why} in {base} "
                 f"{merge_base[:12]}'s worktree {path} (output in {log_path}); "
                 f"{_ticked(cmds)} not run on it")
        return False

    def _base_setup_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """The merge base's `kc project setup` (`_base_setup`): its exit
        code, its output into `log_file` — a subprocess seam of its own,
        isolated for tests, apart from the run start's (`_setup_exec`)."""
        return subprocess.run(
            argv, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            timeout=SETUP_TIMEOUT).returncode

    def _base_cmd(self, cmd: str, cwd: Path, merge_base: str, log_file,
                  log_path: Path, tests: Path | None = None,
                  selection: dict | None = None,
                  base: str = "the merge base",
                  tree: TreeRun | None = None) -> str:
        """One red command's run on `merge_base`, which its log names as
        `base` does (`_base_names`), from `cwd` in its worktree, into the
        base's log: its outcome. Given `tests`, it runs on the tests that
        file lists alone, and given `selection`, over the gate's; a `kc
        project test` lists its reds beside that log either way
        (`failed_tests_env`). kc's usage error, a command that cannot start
        (a component the base has not got) and a red that is a missing tool,
        a service killed for memory or a tool container lost
        (`killed_containers`, AIWF-259) are no measurement of the suite
        (`not_run`, `unrunnable`, `oom_killed`); a timeout is `timeout`. Given
        `tree`, what the tree's runs of the command show of its tests, any
        other red is the tree's too, one on other tests, or a run of none
        (`red_on_base`, AIWF-340)."""
        log_file.write(f"=== `{cmd}` from {cwd}, on {base} "
                       f"{merge_base}"
                       + (f", the tests in {tests} alone" if tests else "")
                       + " ===\n")
        log_file.flush()
        start = _file_size(log_path)
        env = failed_tests_env(cmd.split(), log_path, tests, selection)
        began = datetime.now(UTC)
        try:
            rc_ = self._base_exec(cmd.split(), cwd, log_file, env)
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        except OSError as e:
            log_file.write(f"{e}\n")
            outcome = "not_run"
        else:
            log_file.flush()
            outcome = "not_run" if rc_ == 2 else kc_outcome(rc_)
            if outcome == "red" and unavailable_tool(log_path, start):
                outcome = "unrunnable"
            elif outcome == "red" and killed_containers(began, log_path,
                                                        start):
                outcome = "oom_killed"
            printed = _file_size(log_path)
            _inline_kc_full_output(log_file, log_path, start)
            if outcome == "red" and tree is not None:
                component = gate_cmd_key(cmd.split())[0]
                outcome = red_on_base(
                    tree, read_failed_tests(failed_tests_path(log_path,
                                                              component)),
                    tests_named(log_path, start),
                    [c["component"] for c in _test_counts(
                        log_path, start, printed, component) or ()
                     if c["tests"]])
        log_file.write(f"\n=== on {base}: "
                       f"{BASE_OUTCOME_LABELS.get(outcome, outcome)} ===\n\n")
        log_file.flush()
        return outcome

    def _base_exec(self, argv: list[str], cwd: Path, log_file,
                   env: dict[str, str] | None = None) -> int:
        """A red command's run on the merge base — the gate's own subprocess
        seam (`_gate_exec`), isolated for tests."""
        return self._gate_exec(argv, cwd, log_file, env)
