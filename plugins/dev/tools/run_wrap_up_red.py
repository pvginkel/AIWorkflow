#!/usr/bin/env python3
"""Whose a red under the wrap-up's gate is, its commits' or the base's: the same command run
without them, what the runs show of their tests, and the entry on a red that is nobody's work.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import loop_basics
from close_out_store import find_by_headline
from driver_config import GATE_TIMEOUT
from failed_tests import (
    MAYBE_OLDER,
    RERUN_TESTS_CAP,
    TreeRun,
    failed_tests_env,
    failed_tests_path,
    read_failed_tests,
    red_on_base,
    tree_run,
)
from gate_commands import GATE_OUTCOME_LABELS, _ticked, gate_cmd_key, is_test_cmd, kc_outcome
from gate_output import _file_size, _inline_kc_full_output, _test_counts, tests_named
from loop_errors import WrapUpLeftOut
from red_measurement import FLAKE_LABELS


class RunWrapUpRed:
    """What `RunLoop` finds of a red under the wrap-up's gate."""

    @staticmethod
    def _wrap_up_red_run(cmd: str, log_path: Path, start: int,
                         late: bool) -> dict:
        """A red run of `cmd`, its output in `log_path` from byte `start` to
        the end, as another is held against it: `cmd`, the `log`, whether it
        ran `late`, past GATE_TIMEOUT, and of a `test` that did not, the
        `tests` it listed as red, None where it left no list, what its output
        `counts` and the tests its runner's summary `named`, read as a phase
        gate's are (`tree_run`)."""
        run = {"cmd": cmd, "log": str(log_path), "late": late, "tests": None,
               "counts": [], "named": set()}
        if late or not is_test_cmd(cmd.split()):
            return run
        component = gate_cmd_key(cmd.split())[0]
        run["tests"] = read_failed_tests(
            failed_tests_path(log_path, component))
        run["counts"] = _test_counts(log_path, start, None, component) or []
        with open(log_path, "a") as log_file:
            _inline_kc_full_output(log_file, log_path, start)
        run["named"] = tests_named(log_path, start)
        return run

    def _wrap_up_red(self, wu: dict, root: Path, base: str,
                     runs: list[dict]) -> str:
        """Whose the red of `runs` is, the two with the wrap-up's commits:
        the same command is run live on `base` without them, and never read
        off a green an earlier run left. PilotApp slice 084's wrap-up went on
        two flakes held against a green from hours earlier, with two verified
        fixes in it (AIWF-335).

        Two runs that listed other tests each time are nobody's red, whatever
        the run without the commits came to: slice 084's two flakes again.
        Any other is the commits' unless that run shows it as the base's, or
        the full test run noted it (`_wrap_up_theirs`). What is not theirs
        does not leave the wrap-up out: with the jobs it has, that would hold
        the push on every entry owed. It goes on record in `base_reds`, to be
        settled with the stage (`_wrap_up_decide`), as `noted` where the full
        run noted every test of it, as `left_out` where that run left its app
        out, and with the repos that `moved` since that run, or since the last
        one of an app that a merge left as it was, any of which can
        have made it. Returns the log of the run without them."""
        cmd, name = runs[-1]["cmd"], root.name
        component, verb = gate_cmd_key(cmd.split())
        noted = self._noted_red(root, component) if verb == "test" else None
        lates = [run["late"] for run in runs]
        went = ("timed out with its commits on two runs" if all(lates) else
                "is red with its commits on two runs" if not any(lates) else
                "went red and timed out with its commits")
        self.log(f"[wrap-up] `{cmd}` in {name} {went} — once on {base} "
                 "without them")
        bare = self._wrap_up_base_run(wu, root, base, cmd)
        lists = [run["tests"] for run in runs]
        flaky = all(lists) and not set(lists[0]) & set(lists[1])
        if not flaky and (theirs := self._wrap_up_theirs(cmd, runs, bare,
                                                         noted)):
            raise WrapUpLeftOut(
                f"`{cmd}` in {name} {went}, and {theirs} (output in "
                f"{runs[-1]['log']}"
                + (f" and {bare['log']}" if bare["red"] else "") + ")")
        self.log(f"[wrap-up] `{cmd}` in {name} "
                 + ("went red on other tests each time with its commits, and "
                    f"on none twice ({bare['log']} is the run without them) — "
                    "nobody's red" if flaky else
                    f"is red without its commits too ({bare['log']}) — the "
                    "base's red" if bare["red"] else
                    "is red with its commits on tests the full test run noted, "
                    f"and green without them ({bare['log']}) — nobody's red")
                 + ", and the wrap-up is not left out over it")
        # What both runs with the commits had is red on the base or noted.
        reds = [*(runs if flaky else ()), *([bare] if bare["red"] else ())]
        known = noted and not any(
            run.get("late") for run in (*runs, bare)) and all(
            red_on_base(self._wrap_up_tree(cmd, run), *noted) in MAYBE_OLDER
            for run in reds)
        head = self.git("rev-parse", base, root=root)
        moved = self._moved_since_it_ran(root, component, {
            **self._sweep_heads(self._sweep_targets()), str(root): head})
        wu.setdefault("base_reds", []).append({
            "repo": str(root), "cmd": cmd, "head": head,
            "tests": bare["tests"] or sorted(bare.get("named", ())) or None,
            **({"flaky": lists} if flaky else {}),
            **({"noted": True} if known else {}),
            **({"left_out": True} if self._was_left_out(root, component)
               else {}),
            **({"moved": moved} if moved else {}),
            "logs": [*(run["log"] for run in runs), bare["log"]]})
        self._save_state()
        return bare["log"]

    @staticmethod
    def _wrap_up_tree(cmd: str, *runs: dict) -> TreeRun:
        """What `runs` of `cmd`, the red one first, show of its tests, for a
        run elsewhere to be held against (`tree_run`)."""
        return tree_run(cmd, [Path(run["log"]) for run in runs],
                        [run["counts"] for run in runs], runs[0]["named"])

    @staticmethod
    def _wrap_up_theirs(cmd: str, runs: list[dict], bare: dict,
                        noted: tuple | None) -> str | None:
        """What `bare`, the run without the wrap-up's commits, says of the red
        of `runs`, the two with them, where that leaves the red theirs, as the
        reason they are left out ends; None where it shows it as the base's,
        or it is on no test but those the full test run `noted`
        (`_noted_red`): a flake that run saw can be red twice with the commits
        and green once without them.

        A test red in both runs is theirs unless it is red there too. A run
        there that left no list, or timed out, measured nothing. Where a run
        with the commits left no list, each is held against the run there by a
        phase gate's rules for the merge base (`red_on_base`): red there on
        other tests, or before a first one, the red is theirs. Where no run
        names a test it stays the base's. A timeout is the base's where all
        three runs timed out, and a `lint` or a `build`, which lists nothing,
        where it is red there."""
        lists = [run["tests"] for run in runs]
        trees = [RunWrapUpRed._wrap_up_tree(cmd, *pair)
                 for pair in (runs, runs[::-1])]
        if all(lists):
            theirs = [test for test in lists[1] if test in lists[0]
                      and test not in (bare["tests"] or ())
                      and not (noted and test in (noted[0] or ()))]
            if not theirs:
                return None
        elif noted and not any(run["late"] for run in runs) and all(
                red_on_base(tree, *noted) == "red" for tree in trees):
            return None
        if not bare["red"]:
            return "is green without them"
        lates = [run["late"] for run in (*runs, bare)]
        if all(lates):
            return None
        if any(lates):
            said = "timed out" if bare["late"] else "went red in its time"
        elif all(lists):
            if bare["tests"]:
                return ("without them "
                        f"{_ticked(theirs[:RERUN_TESTS_CAP])} passed")
            said = "listed no failing test"
        elif not is_test_cmd(cmd.split()):
            return None
        else:
            base = {red_on_base(
                        tree, bare["tests"], bare["named"],
                        [c["component"] for c in bare["counts"] if c["tests"]])
                    for tree in trees}
            if base <= set(MAYBE_OLDER):
                return None
            said = ("went red without a sign that it ran a test"
                    if "no_test_ran" in base else "went red on other tests")
        return f"the run without them {said}, so nothing shows it as older"

    def _wrap_up_base_run(self, wu: dict, root: Path, base: str,
                          cmd: str) -> dict:
        """`cmd`, live in `root` on `base`, which is checked out there:
        whether it is `red`, a run past GATE_TIMEOUT among them, its `log`,
        and what a red run shows of its tests (`_wrap_up_red_run`). Where the
        run with the wrap-up's commits went over a selection, this one is
        given the same: by fewer paths it could leave out the very test that
        was red, and its green would lay the red at the wrap-up's door. It is
        a `wrap-up-gate` row whose `without` is the command, and its green
        stands for no other gate."""
        label, role = "[wrap-up]", "wrap-up-gate"
        argv = cmd.split()
        primary = self._is_primary(root)
        selection = ((wu.get("gate_selection") or {}).get(cmd) if primary
                     else None)
        n = 1 + sum(1 for row in self.state["history"]
                    if row.get("role") == role)
        log_path = self.slice_dir / f"wrap_up_gate_r{n}.log"
        env = failed_tests_env(argv, log_path, None, selection)
        started, t0 = loop_basics._now_iso(), time.monotonic()
        late = False
        with open(log_path, "w") as log_file:
            log_file.write(f"$ {cmd} → on {base}, without the wrap-up's "
                           "commits\n")
            log_file.flush()
            start, began = _file_size(log_path), datetime.now(UTC)
            try:
                outcome = kc_outcome(
                    self._doc_gate_exec(argv, log_file, env) if primary else
                    self._wrap_up_gate_exec(
                        argv, self._repo_path_target(str(root), root).gate_cwd,
                        log_file, env))
            except subprocess.TimeoutExpired:
                log_file.write(f"→ timed out after {GATE_TIMEOUT}s\n")
                outcome, late = "red", True
        if outcome == "red" and not late:
            self._wrap_up_kill_check(root, argv, began, log_path, label, start)
        duration_s = int(time.monotonic() - t0)
        row = self._record(None, role, n, outcome,
                           f"{cmd} on {base}, without the wrap-up's commits",
                           None, duration_s,
                           extra={"repo": str(root), "without": cmd},
                           started_at=started)
        self._keep_gate(role, row, log_path)
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s) on {base} in {root.name}, without its "
                 "commits")
        if outcome != "red":
            return {"log": str(log_path), "red": False, "tests": None}
        return {**self._wrap_up_red_run(cmd, log_path, start, late),
                "red": True}

    def _report_base_red(self, red: dict,
                         after: tuple[int, str | None] | None = None) -> None:
        """The close-out entry of a red the wrap-up's gate met that is neither
        its commits' nor another phase's, one per command: a defect of the
        suite, a card request, as the full test run's noted reds are
        (red_run.py). One that run noted has its entry already; one on
        another test of the same suite gets its own, for that test alone.
        `after` is the full run made again for this red, green on it, and the
        earlier run whose green it took, None where it ran the command."""
        root = Path(red["repo"])
        component, verb = gate_cmd_key(red["cmd"].split())
        name = f"{root.name}/{component}"
        if red.get("noted"):
            self.log(f"[wrap-up] {name}'s red is the one the full test run "
                     "noted — no second entry")
            return
        noted = self._noted_red(root, component) if verb == "test" else None
        listed, named, _ = noted or ((), (), ())
        tests = [test for test in red["tests"] or ()
                 if test not in (listed or ()) and test not in named]
        flaky = red.get("flaky")
        headline = (f"{name}'s {verb} was red under the wrap-up's gate, "
                    + ("on other tests each time" if flaky else
                       "and without the wrap-up's commits too"))
        if find_by_headline(self.slice_dir, "defect", headline):
            return
        if flaky:
            first, second = (_ticked(tests[:RERUN_TESTS_CAP])
                             for tests in flaky)
            body = [f"`{red['cmd']}` went red twice on the wrap-up's branch in "
                    f"{root.name}, first on {first}, then on {second}. No test "
                    "was red in both runs, so the red is not the wrap-up's, "
                    "and those tests are flaky."]
        else:
            body = [f"`{red['cmd']}` went red twice on the wrap-up's branch in "
                    f"{root.name}, and once more on the slice's base without "
                    "the wrap-up's commits. "
                    + ("The full test run before it did not leave this red"
                       if after is None else
                       f"Full test run r{after[0]}, made again after it, "
                       + ("was green on it" if after[1] is None else
                          f"took the green {after[1]} had left on the same "
                          "tree"))
                    + ", so it is a flake, or something in the environment "
                      "went wrong since."]
        if tests:
            body.append("Red without the commits: "
                        f"{_ticked(tests[:RERUN_TESTS_CAP])}.")
        if noted:
            body.append("What the full test run noted of this suite has an "
                        "entry of its own.")
        body.append("\n".join(
            f"- {what}: {log}" for what, log in zip(
                ("the first run with the commits", "the second",
                 "the run without them"), red["logs"], strict=True)))
        self._report(
            "defect", headline, "\n\n".join(body),
            consequence=f"this {verb} can go red in any run, a phase's gate, "
                        "a full test run or CI, until what makes it red is "
                        "found. This slice went on past it.",
            provenance="witnessed — the wrap-up's gate",
            proposal=f"card: make {name}'s {verb} pass every time, starting "
                     "from the runs above",
            labels={**FLAKE_LABELS, "repo": root.name})
