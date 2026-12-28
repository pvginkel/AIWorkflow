#!/usr/bin/env python3
"""The road of a red phase gate until it is green: each gate-fix round, capped, with its
measurement (run_measurement.py), its test-fixer (run_gate_fixer.py) and the code-writer's
fix round; and the entries in the close-out report of a red that is older than the phase
and of one that blocked the test-fixer and then passed.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import copy
from collections.abc import Callable
from pathlib import Path

import over_a_stop
import red_run
from close_out_store import find_by_headline
from close_out_text import _join
from driver_config import GATE_FIX_CAP
from gate_commands import ResolvedTarget, _ticked, gate_cmd_key
from loop_errors import Bailout
from plan_phases import Phase
from red_measurement import FLAKE_LABELS
from run_prompts import EXECUTOR_GATE_FIX_PROMPT, GATE_MEASUREMENT_LINE


class RunRedGate:
    """`RunLoop`'s road from a red gate to a green one."""

    def _gate_until_green(self, phase: Phase, ps: dict, outputs: Path,
                          target: ResolvedTarget, base: str, branch: str,
                          where: str, spawn_executor) -> None:
        """The phase gate until it is green. A red banks a gate-fix round,
        capped (GATE_FIX_CAP); still red at the cap bails `gate_red`. A gate
        that ran nothing passes (`_run_gate`): no round can make a target
        without tests go green.

        The round measures the red first (`_measure_red`): its failing tests
        alone, or the red commands whole, on the tree and on the merge base.
        A red the re-gate passes that is red on the base as well is older
        than the phase: the round ends there, the re-gate's green the phase's
        gate, and the close-out report asks for its card
        (`_report_older_red`). Any other red goes to the test-fixer
        (`_gate_fixer`), told what was measured and what the code-writer
        changed on purpose. Its `clean` is gated again; its `issues` is the
        round's executor fix round, which reads what it handed back; its
        `blocked` bails, but on a red its gate passes on the same tree
        (`_passes_again`), which the phase goes on over with an event
        (`red_run.report_blocked`). The fixer is no step of Pilot's of its own — it
        belongs to the gate, in the code step before it — so only the
        executor round, its own code step, gets a why.

        Every pass re-takes the merge base first (`_merge_base`, AIWF-104),
        and the gate, the measurement and the fix round all read that one:
        the round before may have rebased the branch onto a moved base.

        A resume at stage `gate` re-runs the gate before anything else, so a
        round a crash interrupted arrives here again, its number banked
        before the crash: re-banking it would spend the cap twice. An
        executor round is reattached (`_reattach_round`); a round that died
        in its measurement or its fixer — `gate_fix_open` still names it —
        is measured again and its fixer dispatched afresh, a fixer's
        session never reattached (`_drop_fixer_reattach`). What came into
        the tree while the gate ran is put aside before either session
        (`over_a_stop.in_a_gate`)."""
        while True:
            merge_base = self._merge_base(phase.id, target.git_root, base,
                                          branch)
            with over_a_stop.gate(self, target.work_root) as stood:
                passed, gate_log = self._phase_gate(phase.id, ps, outputs,
                                                    target, merge_base)
                if passed:
                    if ps.pop("gate_fix_open", None) is not None:
                        self._save_state()
                    return
                r, writer, reopened = self._bank_gate_fix(phase.id, ps,
                                                          gate_log)
                if writer:
                    m = self._measurement_of(ps, r)
                else:
                    if reopened:
                        self.log(f"[P{phase.id}] gate-fix round {r} died before "
                                 "its fix — measured again, its test-fixer "
                                 "dispatched afresh")
                    m = self._measure_red(
                        phase.id, ps, outputs, target,
                        self._red_base(phase.id, target, merge_base), r, gate_log)
                    if m["older"]:
                        ps.pop("gate_fix_open", None)
                        self._save_state()
                        self._report_older_red(phase.id, target, m)
                        return
                over_a_stop.in_a_gate(self, target.work_root, stood)
            if not writer:
                fixed = self._fix_red_gate(phase, ps, outputs, target,
                                           merge_base, branch, where, r, m)
                if fixed == "passes":
                    return
                if fixed == "clean":
                    continue
            spawn_executor(self._gate_fix_prompt(
                phase.id, ps, target, merge_base, branch, where, r, m,
                gate_log), "gate-fix")
            self._after_session_plan_check()

    def _bank_gate_fix(self, phase_id: str, ps: dict,
                       gate_log: Path | None) -> tuple[int, bool, bool]:
        """The gate-fix round of a red gate, banked unless the round before a
        stop goes on: (its number, whether its code-writer's round is
        reattached, whether it died before its fix). Bails at the cap."""
        writer = self._reattach_round("code-writer", phase_id) is not None
        reopened = (not writer and ps["gate_fix_rounds"] > 0
                    and ps.get("gate_fix_open") == ps["gate_fix_rounds"])
        if ps["gate_fix_rounds"] >= GATE_FIX_CAP \
                and not (writer or reopened):
            raise Bailout(
                "gate_red", phase=phase_id,
                details=f"gate still red after {GATE_FIX_CAP} gate-fix "
                        f"rounds (latest output: {gate_log})",
            )
        if not (writer or reopened):
            ps["gate_fix_rounds"] += 1
            ps["gate_fix_open"] = ps["gate_fix_rounds"]
        self._save_state()
        return ps["gate_fix_rounds"], writer, reopened

    def _fix_red_gate(self, phase: Phase, ps: dict, outputs: Path,
                      target: ResolvedTarget, merge_base: str, branch: str,
                      where: str, r: int, m: dict) -> str:
        """The test-fixer's part in gate-fix round `r`, over the red that `m`
        measured: `clean`, the gate is to run again; `issues`, the code-writer
        is next; `passes`, it is blocked and the gate is green on the same
        tree. Any other `blocked` bails."""
        fixer = self._gate_fixer(phase, ps, outputs, target,
                                 merge_base, branch, where, r, m)
        passes = (fixer["as"] == "blocked" and self._passes_again(
            phase.id, ps, outputs, target, merge_base, m))
        if passes:
            self._report_blocked_gate(phase.id, target, m)
        ps.pop("gate_fix_open", None)
        self._save_state()
        if passes:
            return "passes"
        if fixer["as"] == "blocked":
            again = m["logs"].get("passes")
            raise Bailout(
                "blocked", phase=phase.id,
                details=fixer["summary"] + (
                    "\n\nThe gate ran once more on the same tree and "
                    f"is red again (output: {again})." if again
                    else ""))
        if fixer["as"] != "clean":
            self._why_next(f"P{phase.id}", "The gate went red: "
                           + ", ".join(m["red"]))
        return fixer["as"]

    def _gate_fix_prompt(self, phase_id: str, ps: dict,
                         target: ResolvedTarget, merge_base: str, branch: str,
                         where: str, r: int, m: dict | None,
                         gate_log: Path | None) -> Callable[[Path], str]:
        """The prompt of gate-fix round `r`'s code-writer, by the path of its
        verdict file. `m` is the round's measurement, None where it has none
        on record."""
        red_cmds = (_ticked(m["red"]) if m
                    else self._red_cmds(ps, target))
        red_log = (m["logs"].get("gate") if m else None) or gate_log
        measurement = (GATE_MEASUREMENT_LINE.format(text=m["text"])
                       if m and m.get("text") else "")
        fixer_line = self._fixer_line(m)
        copied = self._copied_line(m)
        copied_line = copied + "\n" if copied else ""
        hint = (self._gate_hint(target, merge_base)
                + self._unrun_services_hint(target))
        return lambda vp: EXECUTOR_GATE_FIX_PROMPT.format(
            phase_id=phase_id, slice_name=self.slice_name,
            branch=branch, round=r, cap=GATE_FIX_CAP,
            plan_path=self.plan_path, red_cmds=red_cmds,
            gate_log=red_log, merge_base=merge_base,
            where=where, measurement=measurement, fixer=fixer_line,
            copied=copied_line, gate_hint=hint, verdict_path=vp,
            pointers=self._pointers(target, phase_id))

    def _passes_again(self, phase_id: str, ps: dict, outputs: Path,
                      target: ResolvedTarget, merge_base: str,
                      m: dict) -> bool:
        """Whether the red gate that `m` measured is green on the same tree,
        asked where its test-fixer answered `blocked` (AIWF-335): what blocked
        it then lies outside what the slice may change, a port of the test
        harness's or a defect with a card, and the suite runs here all the
        same. PilotApp slice 080's P10 stopped for an hour on one.

        The measurement's re-gate is the answer where the whole gate was in
        it. Failing tests that passed alone are no green of the gate, so it
        runs once more, its red commands alone; one of them red again alone,
        or in the re-gate, reproduced, and nothing runs. The log of that run
        is the measurement's `passes`."""
        if "red" in m["regate"].values() or any(
                test["tree"] == "red" for run in m["reruns"].values()
                for test in run["tests"]):
            return False
        if m["passed"]:
            return True
        self.log(f"[P{phase_id}] the test-fixer is blocked and none of the "
                 "gate's failing tests is red again alone: the gate runs once "
                 "more on the same tree")
        passed, log = self._phase_gate(
            phase_id, ps, outputs, target, merge_base,
            rerun=self._rerun_of(phase_id, ps))
        m["logs"]["passes"] = str(log) if log else None
        self._save_state()
        return passed

    def _rerun_of(self, phase_id: str, ps: dict,
                  log: Path | None = None) -> dict:
        """The phase's last gate as one that runs its red commands again on the
        same tree takes it (`_run_gate`'s `rerun`)."""
        return {"tree": ps.get("gate_tree"),
                "projects": copy.deepcopy(self._gate_projects(ps)),
                "selection": ps.get("gate_selection"),
                "run": f"P{phase_id} gate r{ps['gate_runs']}",
                "log": str(log) if log else None}

    def _report_blocked_gate(self, phase_id: str, target: ResolvedTarget,
                             m: dict) -> None:
        """The event of a phase gate's test-fixer that was blocked on a red
        the gate then passed. The wrap-up looks at it: whoever reads it last
        can tell whether what blocked it has its card."""
        logs, repo = m["logs"], Path(target.git_root).name
        suites = dict.fromkeys(
            f"{repo}/{component}" if (component := (
                gate_cmd_key(cmd.split()) or (None, ""))[0]) else repo
            for cmd in m["red"])
        tests = list(dict.fromkeys(
            t["test"] for run in m["reruns"].values() for t in run["tests"]))
        red_run.report_blocked(
            self, _join(list(suites)), f"P{phase_id}'s gate", [
                f"P{phase_id}'s gate went red on {_ticked(m['red'])} in "
                f"{repo}, in gate-fix round {m['round']}"
                + (f", on {_ticked(tests)}" if tests else "")
                + ", and the same gate went green on the same tree.",
                f"The test-fixer answered `blocked`: {m['fixer']['summary']}",
                f"- the gate's run: {logs.get('gate') or '(no log)'}\n"
                "- its green run: "
                f"{logs.get('passes') or logs.get('regate') or '(no log)'}"],
            consequence="the same red can come back at any gate, the full "
                        "test run's or CI's, until what blocked the "
                        "test-fixer is put right. The phase went on past it, "
                        "its gate green.",
            provenance=f"witnessed — P{phase_id}'s gate, gate-fix round "
                       f"{m['round']}")

    def _report_older_red(self, phase_id: str, target: ResolvedTarget,
                          m: dict) -> None:
        """The close-out entry of a red older than the phase (`_measure_red`),
        one per suite, in `red_run.report_noted`'s shape: a defect of the suite,
        labelled FLAKE_LABELS so the fix table closes it, its `card:`
        proposal making it a card request instead. It names the failing tests
        where the measurement ran them alone. Entered once: a phase that
        meets the same red again says so in the log alone."""
        repo = Path(target.git_root).name
        suites: dict[str, list[str]] = {}
        for cmd in m["red"]:
            component = (gate_cmd_key(cmd.split()) or (None, ""))[0]
            suites.setdefault(f"{repo}/{component}" if component else repo,
                              []).append(cmd)
        r, sha = m["round"], m["base_sha"]
        logs, reruns = m.get("logs") or {}, m.get("reruns") or {}
        _, base = self._base_names(phase_id)
        named = (f"{base} {sha}, the commit before the phase's work,"
                 if base == "the merge base" else f"{base}, {sha},")
        for suite, cmds in suites.items():
            one = len(cmds) == 1
            headline = (f"{suite}'s tests went red on P{phase_id}'s gate and "
                        f"on {base} alike, and green on its re-gate")
            if find_by_headline(self.slice_dir, "defect", headline):
                self.log(f"[P{phase_id}] the close-out report already says "
                         f"{suite}'s red is older than the phase — no second "
                         "entry")
                continue
            tests = [t["test"] for c in cmds
                     for t in (reruns.get(c) or {}).get("tests") or ()]
            if tests:
                lone = len(tests) == 1
                ran = (f"{'Its' if one else 'Their'} failing "
                       f"{'test was' if lone else 'tests were'} "
                       f"{_ticked(tests)}. The driver ran "
                       f"{'it' if lone else 'them'} alone on {named} where "
                       f"{'it' if lone else 'each'} went red too: the red is "
                       "older than the phase. The whole gate then went green "
                       "again on the phase's tree.")
            else:
                ran = (f"The driver ran {'it' if one else 'them'} again on "
                       f"the same tree, where {'it' if one else 'they'} went "
                       f"green, and once on {named} where "
                       f"{'it' if one else 'they'} went red too: the red is "
                       "older than the phase.")
            base_log = logs.get("base") or logs.get("rerun_base")
            body = (f"P{phase_id}'s gate went red on {_ticked(cmds)} in "
                    f"{repo}, in gate-fix round {r}. {ran} No test-fixer ran, "
                    "and the phase went on, its re-gate green.\n\n"
                    f"- the gate's run: {logs.get('gate') or '(no log)'}\n"
                    f"- its re-gate: {logs.get('regate') or '(no log)'}\n"
                    f"- {base}'s run: {base_log or '(no log)'}")
            self._report(
                "defect", headline, body,
                consequence="the suite can go red at random — in a phase "
                            "gate, a full test run or CI — until those tests are "
                            "deterministic; this phase went on past it, its "
                            "re-gate green.",
                provenance=f"witnessed — P{phase_id}'s gate, gate-fix round "
                           f"{r}",
                proposal=f"card: make the tests of {suite} deterministic — "
                         f"red on {base} {sha[:12]} as on "
                         f"P{phase_id}'s tree, from the three runs above",
                labels={**FLAKE_LABELS, "repo": repo})
