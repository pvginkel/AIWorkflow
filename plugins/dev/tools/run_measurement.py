#!/usr/bin/env python3
"""A red gate measured before anyone edits: its failing tests alone, or its red commands whole,
on the phase's tree and on the merge base (run_on_base.py), and whether the red is older
than the phase. What the outcomes mean, and their words, are red_measurement.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import time
from pathlib import Path

import loop_basics
import red_run
from failed_tests import BASE_OUTCOME_LABELS, MAYBE_OLDER, red_tests, rerun_reds, tree_run
from gate_commands import ResolvedTarget, _ticked, gate_entry_cmds, is_test_cmd
from loop_errors import Bailout
from red_measurement import measurement_sentences, measurement_text, placed_command, placed_test


class RunMeasurement:
    """`RunLoop`'s measurement of a red gate."""

    # -- a red phase gate: the measurement, then the test-fixer ---------------
    #
    # The writer used to gate itself and fix its own red, and a red that
    # passes once more was taken as fixed. A red is now measured by the
    # driver before anyone edits — the tests that failed alone, on the tree
    # and on the merge base, or the red commands whole where the project
    # lists no failing tests — and goes to the test-fixer with that
    # measurement and the code-writer's handover; only what the fixer hands
    # back goes to an executor fix round.

    @staticmethod
    def _measurement_of(ps: dict, r: int) -> dict | None:
        """The measurement of gate-fix round `r` on record, None where the
        round has none — a round begun on an older plugin."""
        found = [m for m in ps.get("measurements") or ()
                 if isinstance(m, dict) and m.get("round") == r]
        return found[-1] if found else None

    def _cmd_outcomes(self, ps: dict, cmds: list[str],
                      passed: bool) -> dict[str, str]:
        """Each of `cmds` as the gate just run recorded it — the whole gate's
        outcome for one it has no entry of, as a gate with no projects on
        record has none."""
        ran = {cmd: o for p in self._gate_projects(ps)
               for cmd, o in gate_entry_cmds(p)}
        return {c: ran.get(c) or ("green" if passed else "red") for c in cmds}

    def _red_base(self, phase_id: str, target: ResolvedTarget,
                  merge_base: str) -> str:
        """The commit a red gate of this phase is measured against: its merge
        base, but for a red phase the commit before the slice. A red phase is
        cut from the very tree its red was found on, so the merge base has
        that red too, and a race the slice caused, red once at this gate,
        would pass it as older than the phase."""
        if red_run.phase(self.state, phase_id) is None:
            return merge_base
        return self._slice_start(target.git_root) or merge_base

    def _measure_red(self, phase_id: str, ps: dict, outputs: Path,
                     target: ResolvedTarget, merge_base: str, r: int,
                     tree: str | None, gate_log: Path | None) -> dict:
        """Gate-fix round `r`'s measurement of the red gate just run, which
        began on `tree`, before any fixer. Each red test command that listed
        its failing tests is measured on those alone, on the tree and on the
        merge base (`_measure_failing`, AIWF-314). Every other red command is
        measured by full runs: the gate again on the same tree, which takes
        every command that did not go red from that gate and so runs the red
        ones alone (`_run_gate`'s `rerun`), then each red `kc project` command
        once on the merge base, in a worktree of its own that leaves the
        phase's tree as it was (`_base_run`). A full run of a gate that ran a
        selection is that selection again, by the red gate's own two files.

        A full run on the base that went red is `red` there only where it is
        the gate's red as well, by the tests both runs list or name, and never
        where it ran no test (`red_on_base`, AIWF-340).

        Older than the phase is every red command red on the base too, on
        tests that nothing says are others (MAYBE_OLDER), and the whole gate
        green on the tree again. Full runs give that green as they
        measure. The failing tests alone never do, on two counts: the rest of
        the suite did not run with them, and a fail-fast command's red kept
        what stands behind it from running at all. So where they place every
        red before the phase, the gate runs again whole on the tree for it,
        and only then; red there, the red goes to the test-fixer with its
        placement. A re-gate green where the base was green is still the
        phase's red: a red that passes once more is no measurement.

        Recorded in the phase's `measurements` — `round`, `tree`, by which a
        resume knows a green of its gate for one on the same tree
        (`_red_over_a_stop`), `red`, `reruns` (each command measured on its
        failing tests, `_measure_failing`),
        `lists` (the list of each command whose run on it alone on the tree
        measured, the ones the base then failed among them; absent where
        there is none), `full_runs` (why each command not in `reruns` was
        not), `regate` and `base` (the outcomes of the commands that ran
        whole again there), `passed`, whether that re-gate was green whole,
        `base_sha`, `logs`, `copied` (the folders the red
        gate's red tests, then those of its re-runs on the tree, had their
        `test-results/` copied into, `_keep_gate_results`; a run on the base
        copies none), whether the red is `older` than the phase, and its
        `text`, the sentences the fixer and the executor round read
        (`measurement_text`) — a round measured again replacing its record.
        Every run but the re-gate, which is a gate's, is kept in the run
        records with its log, its outcomes and when it ran
        (`_keep_measured`)."""
        red = self._red_cmd_list(ps, target)
        named = self._gate_named
        rerun = self._rerun_of(phase_id, ps, gate_log)
        _, base_name = self._base_names(phase_id)
        self.log(f"[P{phase_id}] gate-fix round {r}: the red measured first "
                 f"— {_ticked(red)} again on the tree, then on {base_name} "
                 f"{merge_base[:12]}")
        reruns, full, rerun_logs, copies, lists = self._measure_failing(
            phase_id, outputs, target, merge_base, red, r, gate_log)
        older = not full and all(m["placed"] == "older"
                                 for m in reruns.values())
        whole = red if older else list(full)
        passed, regate, regate_log = False, {}, None
        if whole:
            rerun["measured"] = [c for c in red if c not in whole]
            passed, regate_log = self._phase_gate(
                phase_id, ps, outputs, target, merge_base, rerun=rerun)
            regate = self._cmd_outcomes(ps, whole, passed)
        copied = list(dict.fromkeys(
            [path for p in rerun["projects"]
             for path in p.get("artifacts") or ()] + copies
            + [path for p in self._gate_projects(ps)
               for path in p.get("artifacts") or ()]))
        base: dict[str, str] = {}
        base_log = outputs / f"measure_r{r}_base.log"
        if full:
            started, t0 = loop_basics._now_iso(), time.monotonic()
            ran = (rerun["projects"], self._gate_projects(ps))
            runs = {cmd: tree_run(
                        cmd, (gate_log, regate_log),
                        [[c for p in projects if p.get("cmd") == cmd
                          for c in p.get("test_counts") or ()]
                         for projects in ran], named.get(cmd, ()))
                    for cmd in full if is_test_cmd(cmd.split())}
            with self._gate_clock(phase_id):
                base = self._base_run(phase_id, target, merge_base,
                                      list(full), base_log,
                                      selection=rerun["selection"], tree=runs)
        if base:
            self._keep_measured(phase_id, "merge-base", r, started, t0, base,
                                base_log, base_sha=merge_base)
        logs = {"gate": str(gate_log) if gate_log else None,
                "regate": str(regate_log) if regate_log else None,
                "base": str(base_log) if base else None, **rerun_logs}
        m = {"round": r, "tree": tree, "red": red, "reruns": reruns,
             **({"lists": lists} if lists else {}), "full_runs": full,
             "regate": regate, "base": base, "passed": passed,
             "base_sha": merge_base, "logs": logs, "copied": copied,
             "older": passed and (older or all(base.get(c) in MAYBE_OLDER
                                               for c in red)),
             "text": measurement_text(
                 red, regate, base, merge_base, logs, reruns,
                 rerun["selection"]).replace("the merge base", base_name)}
        kept = ps.setdefault("measurements", [])
        kept[:] = [x for x in kept
                   if not (isinstance(x, dict) and x.get("round") == r)]
        kept.append(m)
        self._save_state()
        for said in (measurement_sentences(red, regate, base, merge_base,
                                           reruns)
                     if reruns else [m["text"]]):
            self.log(f"[P{phase_id}] measured: "
                     + said.replace("the merge base", base_name))
        return m

    def _measure_failing(self, phase_id: str, outputs: Path,
                         target: ResolvedTarget, merge_base: str,
                         red: list[str], r: int, gate_log: Path | None
                         ) -> tuple[dict[str, dict], dict[str, str],
                                    dict[str, str], list[str],
                                    dict[str, str]]:
        """The red commands in `red` that gate-fix round `r` can measure on
        their failing tests alone, measured (AIWF-314): (each one's record,
        why each other one takes full runs, in `red`'s order, the logs of the
        runs, the `test-results/` copies they left, the list of each command
        whose run on the tree measured, whatever the base's came to: the
        project takes RERUN_TESTS_ENV there, as its fixer is told).

        Whole, a red cost two more runs of the suite, 16 to 25 minutes in
        PilotApp, and in 5 of 36 the re-run went red on another test than the
        gate's, which the comparison of two outcomes cannot tell. Here each
        command that listed its failing tests (`red_tests`) runs on that list
        alone, on the tree and then on the merge base, and each test is
        placed by whether it went red in either (`placed_test`). A run that
        measured nothing (`rerun_reds`) gives its command back to full runs,
        both of them, so that what is compared is always two runs of one
        kind. A record is `placed`, where the command's red belongs
        (`placed_command`), and `tests`, each one's `test`, its outcome on
        `tree` and on `base`, and its own `placed`.

        No run here is a green of the command: nothing goes into
        `gate_greens`, and no history row or green commit is recorded."""
        listed: dict[str, tuple[Path, list[str]]] = {}
        full: dict[str, str] = {}
        for cmd in red:
            path, names, why = red_tests(cmd, gate_log)
            if why:
                full[cmd] = why
            else:
                listed[cmd] = (path, names)
        reds: dict[tuple[str, str], set[str]] = {}
        logs: dict[str, str] = {}
        copies: list[str] = []
        lists: dict[str, str] = {}
        for where, place in (("tree", "the tree"),
                             ("base", self._base_names(phase_id)[1])):
            if not listed:
                break
            log_path = outputs / f"measure_r{r}_rerun_{where}.log"
            outcomes, kept = self._rerun_listed(
                phase_id, target, merge_base, where, r,
                {cmd: path for cmd, (path, _) in listed.items()}, log_path)
            logs[f"rerun_{where}"] = str(log_path)
            copies += kept
            for cmd, (path, names) in list(listed.items()):
                found, why = rerun_reds(cmd, outcomes.get(cmd), log_path,
                                        names)
                if found is None:
                    del listed[cmd]
                    full[cmd] = f"its failing tests alone on {place} {why}"
                else:
                    reds[cmd, where] = found
                    lists[cmd] = str(path)
        reruns = {}
        for cmd, (_, names) in listed.items():
            on = {w: reds[cmd, w] for w in ("tree", "base")}
            tests = [{"test": name,
                      **{w: "red" if name in on[w] else "green" for w in on},
                      "placed": placed_test(name in on["tree"],
                                            name in on["base"])}
                     for name in names]
            reruns[cmd] = {"placed": placed_command(tests), "tests": tests}
        full = {cmd: full[cmd] for cmd in red if cmd in full}
        for cmd, why in full.items():
            self.log(f"[P{phase_id}] `{cmd}` measured by full runs: {why}")
        return reruns, full, logs, copies, lists

    def _rerun_listed(self, phase_id: str, target: ResolvedTarget,
                      merge_base: str, where: str, r: int,
                      lists: dict[str, Path], log_path: Path
                      ) -> tuple[dict[str, str], list[str]]:
        """Each command in `lists` run on the tests its file lists alone, on
        the phase's tree (`where` "tree") or on the merge base ("base"), into
        `log_path`: (its outcome, the `test-results/` copies of the red ones
        on the tree). On the tree a command is read as a gate's is
        (`_gate_cmd_outcome`), so a missing tool or a service killed for
        memory bails as it does there; a timeout is the outcome `timeout`,
        since full runs can still measure the red."""
        copies: list[str] = []
        started, t0 = loop_basics._now_iso(), time.monotonic()
        with self._gate_clock(phase_id):
            if where == "base":
                outcomes = self._base_run(phase_id, target, merge_base,
                                          list(lists), log_path, lists)
            else:
                outcomes = {}
                self._gate_kept = {}
                with open(log_path, "w") as log_file:
                    for cmd, path in lists.items():
                        log_file.write(f"=== `{cmd}` from {target.gate_cwd}, "
                                       f"the tests in {path} alone ===\n")
                        try:
                            outcomes[cmd], _ = self._gate_cmd_outcome(
                                phase_id, cmd.split(), target, log_file,
                                log_path, tests=path)
                        except Bailout as e:
                            if e.reason != "timeout":
                                raise
                            outcomes[cmd] = "timeout"
                copies = [p for kept in self._gate_kept.values()
                          for p in kept]
                self.log(f"[P{phase_id}] the failing tests alone on the tree: "
                         + "; ".join(f"`{c}` {BASE_OUTCOME_LABELS.get(o, o)}"
                                     for c, o in outcomes.items())
                         + f" ({log_path})")
        self._keep_measured(phase_id, f"rerun-{where}", r, started, t0,
                            outcomes, log_path,
                            **({"base_sha": merge_base} if where == "base"
                               else {}))
        return outcomes, copies

    def _keep_measured(self, phase_id: str, what: str, r: int, started: str,
                       t0: float, outcomes: dict[str, str], log_path: Path,
                       **extra) -> None:
        """A run of gate-fix round `r`'s measurement that is no gate, in the
        run records as `P<id>_<what>` (`_keep_gate`): begun at `started`, `t0`
        by the clock, each command's outcome and the log."""
        self._keep_gate(f"P{phase_id}_{what}", {
            "ts": loop_basics._now_iso(), "phase": phase_id, "round": r,
            "started_at": started, "duration_s": int(time.monotonic() - t0),
            "plugin_version": self._plugin_version, **extra,
            "outcomes": outcomes}, log_path)
