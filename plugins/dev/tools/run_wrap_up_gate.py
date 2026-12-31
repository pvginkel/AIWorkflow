#!/usr/bin/env python3
"""The gate on the wrap-up's commits, on their branch before anything lands, in the primary repo
and in any other: a red is run once more, and one that is not theirs is passed over.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import kc_environment
import loop_basics
from close_out_text import _join
from driver_config import GATE_TIMEOUT
from failed_tests import failed_tests_env
from gate_commands import GATE_OUTCOME_LABELS, SWEEP_VERBS, kc_outcome
from gate_output import _file_size, _last_line, _test_counts
from kc_environment import kill_text, killed_containers, oom_killed_bailout, unavailable_tool
from loop_errors import Bailout
from run_left_out import LeftOut


@dataclass
class SiblingGateRun:
    """One run of the wrap-up's gate in a repo other than the primary
    (`_wrap_up_sibling_gate`): what it goes by, and what its commands came
    to, in the order they ran."""
    root: Path
    cwd: Path                       # where its commands run
    log_path: Path
    waivers: list                   # the gate rulings
    accepts: list                   # the accept rulings
    older: dict[str, str]           # a command passed over: the log of its red
    at: dict | None                 # the caller's: the command it is on
    tree: str | None = None         # the tree of the branch
    reused: dict[str, str] = field(default_factory=dict)    # a command: its run
    kept: dict[str, str] = field(default_factory=dict)  # `DocGateRun.kept`
    # (argv, outcome, log) of each command that ran
    ran: list[tuple[list[str], str, str]] = field(default_factory=list)
    outcomes: list[str] = field(default_factory=list)       # of every command
    # `_still_left_out`
    left_out: dict[str, LeftOut] = field(default_factory=dict)
    counts: list[dict] = field(default_factory=list)        # `_test_counts`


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
        AIWF-313) is not run, the row's `reused` naming the run, or `kept` where
        it is from before a merge that left the app as it was; nor is an app
        that sweep left out, while nothing of it changed (`_still_left_out`),
        which the row's `left_out` names. A red a driver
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
        rulings = self._current_rulings()
        gate = SiblingGateRun(
            root, target.gate_cwd, log_path,
            waivers=[(r, t) for r, t in rulings if r.kind == "gate"],
            accepts=[(r, t) for r, t in rulings if r.kind == "accept"],
            older=older or {}, at=at)
        try:
            gate.tree = self._tree_now(root)
            self._wrap_up_gate_cmds(gate)
        finally:
            self._note_greens(root, gate.tree, gate.ran, f"{role} r{n}")
            self.git("checkout", base, root=root)
        duration_s = int(time.monotonic() - t0)
        seen = set(gate.outcomes) - {"kept"}
        outcome = ("red" if "red" in seen
                   else "green" if "green" in seen
                   else "left_out" if (gate.left_out or gate.kept) and not seen
                   else "nothing_ran")
        tail = _last_line(log_path)
        row = self._record(None, role, n, outcome, tail, None, duration_s,
                           extra={"repo": str(root),
                                  **({"reused": gate.reused}
                                     if gate.reused else {}),
                                  **({"kept": gate.kept} if gate.kept else {}),
                                  **({"older": older} if older else {}),
                                  **({"left_out": list(gate.left_out)}
                                     if gate.left_out else {}),
                                  **({"test_counts": gate.counts}
                                     if gate.counts else {})},
                           started_at=started)
        self._keep_gate(role, row, log_path)
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s) "
                 + (f"{self._gate_kept_said(gate.kept)} — "
                    if gate.kept else "")
                 + (f"{self._apps_left_said(gate.left_out)} — "
                    if gate.left_out else "") + tail[:120])
        return outcome != "red", str(log_path)

    def _wrap_up_gate_cmds(self, gate: SiblingGateRun) -> None:
        """That gate's commands, verb by verb over the repo's components but
        those left out, into its log, up to the first red."""
        components = kc_environment.load_project_dirs(gate.cwd)
        gate.left_out = self._still_left_out(gate.root, components, gate.tree)
        with open(gate.log_path, "w") as log_file:
            runs = self._gate_leaves_out(gate.root, components, gate.left_out,
                                         log_file)
            for verb, component in ((v, c) for v in SWEEP_VERBS
                                    for c in runs):
                argv = ["kc", "project", verb, "--project", component]
                outcome = self._wrap_up_gate_spared(gate, argv, verb,
                                                    component, log_file)
                if outcome is None:
                    outcome = self._wrap_up_gate_cmd(gate, argv, verb,
                                                     component, log_file)
                gate.outcomes.append(outcome)
                if outcome == "red":
                    break

    def _wrap_up_gate_spared(self, gate: SiblingGateRun, argv: list[str],
                             verb: str, component: str, log_file
                             ) -> str | None:
        """The outcome of a command of that gate which is not run, None where
        it is to run: one whose red is not these commits', a `test` that a
        ruling waives, or one an earlier green stands for."""
        root, cmd = gate.root, " ".join(argv)
        if cmd in gate.older:
            log_file.write(f"$ {cmd} → not run: its red is not "
                           f"these commits' ({gate.older[cmd]})\n")
            return "older"
        waiver = (self._covering(gate.waivers, root, component)
                  if verb == "test" else None)
        if waiver is not None:
            log_file.write(f"$ {cmd} → waived by plan.md's `## "
                           "Driver rulings` (substitute: "
                           f"{waiver.substitute_text})\n")
            self.log(f"[wrap-up] `{cmd}` in {root.name} is waived by "
                     "plan.md's `## Driver rulings` (substitute: "
                     f"{waiver.substitute_text}) — not run")
            self._report_ruling(waiver, "wrap-up gate")
            return "waived"
        found = self._earlier_green(root, argv, gate.tree, tail=True)
        if found is None:
            return None
        log_file.write(f"$ {cmd} → not run: {self._earlier_said(found)}\n")
        before = found.get("before")
        (gate.kept if before else gate.reused)[cmd] = found["run"]
        return "kept" if before else found["outcome"]

    def _wrap_up_gate_cmd(self, gate: SiblingGateRun, argv: list[str],
                          verb: str, component: str, log_file) -> str:
        """One command of that gate, run: its outcome, the accept rulings and
        a missing tool applied. One past GATE_TIMEOUT is red, and not in
        `ran`."""
        root, log_path, at = gate.root, gate.log_path, gate.at
        cmd = " ".join(argv)
        log_file.write(f"$ {cmd}\n")
        log_file.flush()
        start, began = _file_size(log_path), datetime.now(UTC)
        given: tuple = ()
        if at is not None:
            at.update(cmd=cmd, late=False, start=start)
            given = (failed_tests_env(argv, log_path),)
        try:
            outcome = kc_outcome(self._wrap_up_gate_exec(
                argv, gate.cwd, log_file, *given))
        except subprocess.TimeoutExpired:
            log_file.write(f"→ timed out after {GATE_TIMEOUT}s\n")
            if at is not None:
                at["late"] = True
            return "red"
        log_file.flush()
        accept = (self._covering(
            [(r, t) for r, t in gate.accepts if r.verb == verb], root,
            component) if outcome == "red" else None)
        if accept is not None:
            outcome = "accepted"
            log_file.write("→ RED, accepted by plan.md's `## "
                           f"Driver rulings` ({accept.why})\n")
            self.log(f"[wrap-up] `{cmd}` in {root.name} is red, "
                     "accepted by plan.md's `## Driver rulings` "
                     f"({accept.why}) — the gate goes on")
            self._report_ruling(accept, "wrap-up gate")
        elif outcome == "red" and (
                tool := unavailable_tool(log_path, start)):
            outcome = "unrunnable"
            self.log(f"[wrap-up] `{cmd}` in {root.name} unrunnable "
                     f"— cexec tool `{tool}` is not in this "
                     "environment")
        if outcome == "red":
            self._wrap_up_kill_check(root, argv, began, log_path,
                                     "[wrap-up]", start)
        if verb == "test":
            gate.counts += _test_counts(
                log_path, start, _file_size(log_path), component,
                root.name) or []
        gate.ran.append((argv, outcome, str(log_path)))
        return outcome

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
