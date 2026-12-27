#!/usr/bin/env python3
"""The gate on the wrap-up's commits, on their branch before anything lands, in the primary repo
and in any other: a red is run once more, and one that is not theirs is passed over.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import kc_environment
import loop_basics
from close_out_text import _join
from driver_config import GATE_TIMEOUT
from failed_tests import failed_tests_env
from gate_commands import GATE_OUTCOME_LABELS, SWEEP_VERBS, kc_outcome
from gate_output import _file_size, _test_counts
from kc_environment import kill_text, killed_containers, oom_killed_bailout, unavailable_tool
from loop_errors import Bailout


class RunWrapUpGate:
    """`RunLoop`'s gate on the wrap-up's commits."""

    def _wrap_up_gate(self, wu: dict, root: Path, branch: str,
                      base: str) -> None:
        """The gate on the wrap-up's commits in `root`, on their branch
        before anything lands: returns once they may land there, and raises
        WrapUpLeftOut where a red is theirs. It is lint, build and the tests
        over what changed, in the primary repo (`_run_doc_gate`) as in any
        other (`_wrap_up_sibling_gate`).

        A command red, or past GATE_TIMEOUT, is run once more on the same
        tree before anything is concluded (AIWF-143 — slice 031's landing
        went on one timeout in a suite of 497, and the continuation redid its
        five fixes). Red twice, `_wrap_up_red` says whose red it is; one that
        is not the commits' is passed over from there on, and the gate goes on
        to the commands behind it."""
        reds: dict[str, list[dict]] = {}
        older: dict[str, str] = {}
        self.log(f"[wrap-up] the gate in {root.name} on {branch}, with its "
                 "commits")
        while True:
            run = self._wrap_up_gate_run(wu, root, branch, base, older)
            if run is None:
                return
            runs = reds.setdefault(run["cmd"], [])
            runs.append(run)
            if len(runs) < 2:
                self.log(f"[wrap-up] `{run['cmd']}` in {root.name} "
                         + ("timed out" if run["late"] else "is red")
                         + " with its commits — once more on the same tree "
                           "before anything is concluded")
                continue
            older[run["cmd"]] = self._wrap_up_red(wu, root, base, runs)

    def _wrap_up_gate_run(self, wu: dict, root: Path, branch: str, base: str,
                          older: dict[str, str]) -> dict | None:
        """One run of the wrap-up's gate in `root`, the commands in `older`
        passed over: None where it is green, else the command it stopped on
        (`_wrap_up_red_run`). The tree is back on `base` either way."""
        at: dict = {}
        if self._is_primary(root):
            self.git("checkout", branch, root=root)
            try:
                green, log_path, late = self._wrap_up_doc_gate(
                    wu, older=older, at=at)
            finally:
                self.git("checkout", base, root=root)
        else:
            green, where = self._wrap_up_sibling_gate(root, branch, base,
                                                      older=older, at=at)
            log_path, late = Path(where), at.get("late", False)
        if green:
            return None
        return self._wrap_up_red_run(at["cmd"], log_path, at.get("start", 0),
                                     late)

    def _wrap_up_doc_gate(self, ds: dict, older: dict[str, str] | None = None,
                          at: dict | None = None) -> tuple[bool, Path, bool]:
        """One run of the primary repo's gate (`_run_doc_gate`, whose `older`
        and `at` these are): (green, its output, whether it timed out). A
        command past GATE_TIMEOUT is no stop here (`_doc_gate_cmd`): the run
        is red, and gets the re-run a red gets (AIWF-176 — slice 038's
        landing went on one run of `kc project test` past GATE_TIMEOUT). Any
        other stop passes."""
        label = "[wrap-up]"
        try:
            green, log_path = self._run_doc_gate(ds, label=label, older=older,
                                                 at=at)
        except Bailout as e:
            if e.reason != "timeout":
                raise
            self.log(f"{label} gate #{ds['gate_runs']} timed out — "
                     f"{e.details}")
            return (False, self.slice_dir / f"doc_gate_r{ds['gate_runs']}.log",
                    True)
        return green, log_path, False

    def _wrap_up_sibling_gate(self, root: Path, branch: str, base: str,
                              older: dict[str, str] | None = None,
                              at: dict | None = None) -> tuple[bool, str]:
        """The gate of a repo other than the primary, run by the driver on the
        wrap-up branch as the primary's is (`_run_doc_gate`): `kc project
        lint`, `build` and `test`, a command per component: (passed, where its
        output is). A repo with no manifest passes unrun, as a phase there
        does. A gate ruling waives the `test` of the component it names, or
        every `test` where it names the repo, and no lint and no build. A
        command an earlier green of this
        run stands for on the branch's tree (`_earlier_green`, by the tail's
        rule: none of the component's files changed since the last sweep,
        AIWF-313) is not run, the row's `reused` naming the run. A red a driver
        ruling accepts is not red, nor is one of a cexec tool this pod has not
        got. The first red ends the gate, and a command that times out is red.
        The run
        leaves a `wrap-up-gate` history row, and one thing in it bails: a red
        a container's kill cut short — a service kc says was OOM-killed since
        the command began, a tool container its output says cexec lost
        (`killed_containers`, AIWF-259) — bails `service_oom_killed` with no
        phase, as the phase gate's does, and leaves no row: the memory is
        the operator's, and its red says nothing of the commits. The tree is
        back on `base` either way. What each test that ran counted in its
        own output is the row's `test_counts`, where any counted (D7).
        `older` and `at` are `_run_doc_gate`'s, `at` saying too whether the
        command it stopped on ran `late`, past GATE_TIMEOUT."""
        role, label = "wrap-up-gate", "[wrap-up]"
        target = self._repo_path_target(str(root), root)
        if target.gate_argv is None:
            self.log(f"{label} no deterministic gate in {root.name} — its "
                     "commits pass unverified")
            return True, "no gate"
        n = 1 + sum(1 for row in self.state["history"]
                    if row.get("role") == role)
        started = loop_basics._now_iso()
        log_path = self.slice_dir / f"wrap_up_gate_r{n}.log"
        self.log(f"{label} gate #{n} running in {root.name} on {branch} "
                 f"(kc project {' + '.join(SWEEP_VERBS)}, over what changed "
                 "since each component's last green)")
        self.git("checkout", branch, root=root)
        t0 = time.monotonic()
        reused: dict[str, str] = {}
        ran: list[tuple[list[str], str, str]] = []
        outcomes: list[str] = []
        counts: list[dict] = []
        tree = None
        rulings = self._current_rulings()
        waivers = [(r, t) for r, t in rulings if r.kind == "gate"]
        accepts = [(r, t) for r, t in rulings if r.kind == "accept"]
        try:
            tree = self._tree_now(root)
            components = kc_environment.load_project_dirs(target.gate_cwd)
            with open(log_path, "w") as log_file:
                for verb, component in ((v, c) for v in SWEEP_VERBS
                                        for c in components):
                    argv = ["kc", "project", verb, "--project", component]
                    cmd = " ".join(argv)
                    if cmd in (older or {}):
                        log_file.write(f"$ {cmd} → not run: its red is not "
                                       f"these commits' ({older[cmd]})\n")
                        outcomes.append("older")
                        continue
                    waiver = (self._covering(waivers, root, component)
                              if verb == "test" else None)
                    if waiver is not None:
                        log_file.write(f"$ {cmd} → waived by plan.md's `## "
                                       "Driver rulings` (substitute: "
                                       f"{waiver.substitute_text})\n")
                        self.log(f"{label} `{cmd}` in {root.name} is waived by "
                                 "plan.md's `## Driver rulings` (substitute: "
                                 f"{waiver.substitute_text}) — not run")
                        self._report_ruling(waiver, "wrap-up gate")
                        outcomes.append("waived")
                        continue
                    found = self._earlier_green(root, argv, tree, tail=True)
                    if found is not None:
                        log_file.write(f"$ {cmd} → not run: "
                                       f"{self._earlier_said(found)}\n")
                        reused[cmd] = found["run"]
                        outcomes.append(found["outcome"])
                        continue
                    log_file.write(f"$ {cmd}\n")
                    log_file.flush()
                    start, began = _file_size(log_path), datetime.now(UTC)
                    given: tuple = ()
                    if at is not None:
                        at.update(cmd=cmd, late=False, start=start)
                        given = (failed_tests_env(argv, log_path),)
                    try:
                        outcome = kc_outcome(self._wrap_up_gate_exec(
                            argv, target.gate_cwd, log_file, *given))
                    except subprocess.TimeoutExpired:
                        log_file.write(f"→ timed out after {GATE_TIMEOUT}s\n")
                        outcomes.append("red")
                        if at is not None:
                            at["late"] = True
                        break
                    log_file.flush()
                    accept = (self._covering(
                        [(r, t) for r, t in accepts if r.verb == verb], root,
                        component) if outcome == "red" else None)
                    if accept is not None:
                        outcome = "accepted"
                        log_file.write("→ RED, accepted by plan.md's `## "
                                       f"Driver rulings` ({accept.why})\n")
                        self.log(f"{label} `{cmd}` in {root.name} is red, "
                                 "accepted by plan.md's `## Driver rulings` "
                                 f"({accept.why}) — the gate goes on")
                        self._report_ruling(accept, "wrap-up gate")
                    elif outcome == "red" and (
                            tool := unavailable_tool(log_path, start)):
                        outcome = "unrunnable"
                        self.log(f"{label} `{cmd}` in {root.name} unrunnable "
                                 f"— cexec tool `{tool}` is not in this "
                                 "environment")
                    if outcome == "red":
                        self._wrap_up_kill_check(root, argv, began, log_path,
                                                 label, start)
                    if verb == "test":
                        counts += _test_counts(
                            log_path, start, _file_size(log_path), component,
                            root.name) or []
                    ran.append((argv, outcome, str(log_path)))
                    outcomes.append(outcome)
                    if outcome == "red":
                        break
        finally:
            self._note_greens(root, tree, ran, f"{role} r{n}")
            self.git("checkout", base, root=root)
        duration_s = int(time.monotonic() - t0)
        outcome = ("red" if "red" in outcomes
                   else "green" if "green" in outcomes else "nothing_ran")
        try:
            lines = [ln for ln in log_path.read_text().splitlines()
                     if ln.strip()]
        except OSError:
            lines = []
        tail = lines[-1] if lines else ""
        row = self._record(None, role, n, outcome, tail, None, duration_s,
                           extra={"repo": str(root),
                                  **({"reused": reused} if reused else {}),
                                  **({"older": older} if older else {}),
                                  **({"test_counts": counts} if counts else {})},
                           started_at=started)
        self._keep_gate(role, row, log_path)
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s) {tail[:120]}")
        return outcome != "red", str(log_path)

    def _wrap_up_kill_check(self, root: Path, argv: list[str], since: datetime,
                            log_path: Path, label: str, start: int) -> None:
        """Bail `service_oom_killed`, with no phase, where a container's kill
        cut the red wrap-up gate command `argv` in `root` short — begun at
        `since`, its output in the gate's log `log_path` from byte `start`
        on (`killed_containers`, AIWF-259).
        kc not answering is a warning, and only the log is read."""
        cmd = " ".join(argv)
        kills = killed_containers(
            since, log_path, start,
            warn=lambda why: self.log(
                f"warning: {label} the red `{cmd}` in {root.name} not checked "
                f"for a service killed for memory — {why}"))
        if not kills:
            return
        self.log(f"{label} {_join([kill_text(k) for k in kills])} while "
                 f"`{cmd}` ran in {root.name} — the environment's, not the "
                 "commits': the run stops for the operator")
        raise oom_killed_bailout(None, kills, f"`{cmd}` in {root}", log_path,
                                 self.repo_root)

    def _wrap_up_gate_exec(self, argv: list[str], cwd: Path, log_file,
                           env: dict[str, str] | None = None) -> int:
        """One wrap-up gate command, `env` over the driver's own where it
        lists its reds — the seam the wrap-up's tests replace."""
        return self._gate_exec(argv, cwd, log_file, env)
