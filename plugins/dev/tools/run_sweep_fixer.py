#!/usr/bin/env python3
"""The test-fixer's round on a red suite of the full test run, and on one of Delivery's gate or
of the build: its dispatch, its record, and what a stop left of it.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import textwrap
from collections.abc import Callable
from pathlib import Path

import owed
import red_run
import same_red
from close_out_text import _join
from failed_tests import RERUN_TESTS_CAP, failed_tests_path, read_failed_tests
from gate_commands import _ticked, component_gate_argv
from loop_basics import _read_json
from loop_errors import Bailout
from red_measurement import rerun_list_line, rerun_mark, sweep_measurement_line
from role_verdicts import _verdict_valid, handover_text
from sweep_prompts import (
    BEFORE_FIXES,
    BEFORE_KNOWN,
    BEFORE_UNKNOWN,
    FIXER_AGAIN_APPS,
    FIXER_AGAIN_EVERY,
    FIXER_BUILD_AFTER,
    FIXER_BUILD_AGAIN_GREEN,
    FIXER_BUILD_AGAIN_RED,
    FIXER_BUILD_OPENING,
    FIXER_BUILD_PER,
    FIXER_BUILD_UNLISTED,
    FIXER_BUILD_UNSETTLED,
    FIXER_BUILD_WENT,
    FIXER_FIXES_BUILD_OPENING,
    FIXER_FIXES_BUILD_UNSETTLED,
    FIXER_FIXES_OPENING,
    FIXER_FIXES_UNSETTLED,
    FIXER_GATE_AFTER,
    FIXER_GATE_OPENING,
    FIXER_GATE_UNSETTLED,
    FIXER_MINE_ASKED,
    FIXER_MINE_LEFT_OUT,
    FIXER_MINE_PHASE,
    FIXER_RUN_AFTER,
    FIXER_RUN_APPS,
    FIXER_RUN_EVERY,
    FIXER_RUN_OPENING,
    FIXER_RUN_UNSETTLED,
    FIXER_RUN_WENT,
    SWEEP_AGAIN_LISTED,
    SWEEP_AGAIN_ONCE,
    SWEEP_AGAIN_PASSED,
    SWEEP_AGAIN_UNREAD,
    SWEEP_AGAIN_WHOLE,
    SWEEP_FIXER_PROMPT,
    SWEEP_GATES_LINE,
    SWEEP_MEASUREMENT_LINE,
    SWEEP_UNLISTED,
)


class RunSweepFixer:
    """`RunLoop`'s test-fixer on a red suite."""

    # -- the road of a red, and the test-fixer's round on one -----------------
    # What becomes of a red is red_run.py's: which rows a test-fixer takes, and
    # what its hand-back makes of them. Here is the round itself, which is
    # held against what the fixer committed as a phase gate's is.

    def _finish_sweep_fixer(self) -> None:
        red_run.finish_open_round(self)

    def _suite_fixer(self, row: dict) -> dict | None:
        """The record of the test-fixer's round on this row's suite
        (`_fix_sweep_red`), or None: one per suite per run, and one more for
        the gate and for the build of each round of Delivery, which the row's
        `delivery` names. Of the builds of a round each red has one of its own,
        since the next build can be red on something else (`same_red.same`).
        The last one, where a red that was noted had another
        (`red_run.course`). It has no `as`
        until its round is over. A round that stopped the run `blocked` is not
        the suite's one: what blocked it was outside the tree, and the red the
        resume's sweep finds still gets its round."""
        return next((rec for rec in reversed(
                         self.state.get("base_dispatches") or [])
                     if isinstance(rec, dict)
                     and rec.get("role") == "test-fixer"
                     and (rec.get("repo"), rec.get("component"))
                     == (row["repo"], row["component"])
                     and rec.get("delivery") == row.get("delivery")
                     and same_red.same({**rec, "verb": row["verb"]}, row)
                     and rec.get("as") != "blocked"), None)

    def _fix_sweep_red(self, n: int | str, row: dict, rec: dict | None,
                       passes: Callable[[], bool] | None = None) -> dict:
        """The test-fixer's round on one red `test` row of sweep `n`, or of
        the gate or the build of Delivery's that `n` names, in the
        row's repo on the base branch the sweep ran on: its record, whose `as`
        is its outcome as the driver takes it (`_check_fixer`). `clean` leaves
        its commit there; `issues` nothing. `blocked` bails, the sweep's
        record dropped with it: that names something outside the tree, whose
        repair moves no head, so the resume sweeps again as it gates a phase
        again, and a suite still red there has its round then
        (`_suite_fixer`). On a red that passed again a `blocked` is no
        stop but an `issues`: the suite ran green in this environment, and the
        red is routed as any the fixer could not settle. A full run's row, and
        a build's, says so by its re-run. `passes` says it of any other,
        Delivery's gate, which it may run once more for that, and is asked for
        no other answer (AIWF-335).

        The record is one of `base_dispatches`, on disk before the round:
        `sweep`, `repo`, `component`, the `tests` the sweep's run listed,
        `head_before`, for a red of Delivery's its row's `delivery`, and for a
        build's what it is red `on` (`same_red.red_on`); for a
        `blocked` one, `settled`, what `_check_fixer` made of it, before the
        gate runs once more; then what `_check_fixer` returns; `placed` and
        `target`, where the verdict put the red and its fix, each null where
        it names none (`red_run.placement`); and as `commits` those its verdict
        reported, for the diff files (`_record_commits`), none where the
        driver took them back. The red's entry in `selection_reds` gets the
        outcome as `fixer`. It runs inside the sweep's own step.

        `rec` is that record where a stop left the round open. The round
        keeps its number, so its session is reattached or its verdict taken
        (`_spawn`), and one already ruled on is not run again
        (`_ruled_fixer`). A round that timed out is over: its leftovers are
        taken back before the bail, and the resume routes the red."""
        root = Path(row["repo"])
        name = f"{red_run.suite(row)} test"
        full = isinstance(n, int)
        red = self._selection_red(n, row) if full else None
        tests = read_failed_tests(
            failed_tests_path(Path(row["log"]), row["component"]))
        rec, ruled = self._open_sweep_fixer(n, row, rec, tests)
        r = rec["round"]
        base = (self.state.get("bases") or {}).get(row["repo"])
        base = self._line(root, base) if base else self._current_branch(root)
        if full:
            self._progress_start("sweep", n, self._sweep_label(n))
        stopped = None
        if ruled is not None:
            self.log(f"[test-fixer] {name}: round r{r} was over when the run "
                     "stopped — not dispatched again")
            verdict, session = ruled
        else:
            self.log(f"[test-fixer] {name}: {rerun_mark(row) or 'red'} — the "
                     f"test-fixer takes it (r{r})")
            verdict, session, stopped = self._spawn_sweep_fixer(
                row, base, red, tests, r)
        fixer, moved = self._settle_sweep_fixer(row, rec, base, verdict,
                                                session, passes)
        self._keep_sweep_fixer(rec, root, fixer,
                               verdict if stopped is None else None)
        if red:
            red["fixer"] = fixer["as"]
        self._mark_fixer_row(None, r, fixer)
        if fixer["as"] == "blocked" and full:
            self._drop_sweep()
        self._save_state()
        self.log(f"[test-fixer] {name} → `{fixer['as']}`"
                 + (f" (it answered `{fixer['outcome']}`)"
                    if fixer["as"] != fixer["outcome"] else "")
                 + {"clean": f": the {'full test run' if full else 'gate'} "
                             "starts again on its commit",
                    "issues": f": it placed the red {rec['placed']}"
                              if rec["placed"] else ": it placed nothing",
                    }.get(fixer["as"], ""))
        if stopped is not None:
            raise stopped
        if moved:
            self.log(f"[test-fixer] {name}: the tree is another since the round "
                     "was over, so what runs on it next decides")
        elif fixer["as"] == "blocked":
            raise Bailout("blocked", details=f"the test-fixer on {name}, red "
                                             f"in {red_run.run_said(n)}: "
                                             f"{fixer['summary']}")
        if full:
            self._progress_done()
        return rec

    def _open_sweep_fixer(self, n: int | str, row: dict, rec: dict | None,
                          tests: list[str] | None
                          ) -> tuple[dict, tuple[dict, str | None] | None]:
        """The record of the round on `row`, whose run listed `tests` as red,
        and the verdict and session of a round that is over already
        (`_ruled_fixer`): a new record, or `rec`, the one a stop left open."""
        root = Path(row["repo"])
        if rec is None:
            if self._reattach_round("test-fixer", None) is not None:
                # another red's: its session knows nothing of this one
                self._drop_reattach()
            r = self.state["test_fixer_rounds"] = \
                self.state.get("test_fixer_rounds", 0) + 1
            return self._base_dispatch(
                "test-fixer", r, sweep=n, repo=row["repo"],
                component=row["component"], tests=tests,
                head_before=self.git("rev-parse", "HEAD", root=root),
                **({} if isinstance(n, int)
                   else {"delivery": row["delivery"]}),
                **({"on": same_red.red_on(row)} if "build" in row else {})), None
        ruled = self._ruled_fixer(rec["round"])
        if ruled is None and not self._to_finish("test-fixer"):
            # No session of the round got to work: a commit that stands
            # there by now is no part of what an `issues` takes back.
            rec["head_before"] = self.git("rev-parse", "HEAD", root=root)
        return rec, ruled

    def _spawn_sweep_fixer(self, row: dict, base: str, red: dict | None,
                           tests: list[str] | None, r: int
                           ) -> tuple[dict, str | None, Bailout | None]:
        """Round `r`'s session: its verdict, the session, and the stop where it
        timed out, which is raised once the round is on record."""
        verdict_path = self._sweep_fixer_verdict(r)
        try:
            return (*self._spawn(
                "test-fixer",
                self._sweep_fixer_prompt(row, base, red, tests,
                                         r, verdict_path),
                Path(row["repo"]), verdict_path, None, r, agent="test-fixer",
                display="test-fixer"), None)
        except Bailout as bail:
            if bail.reason != "timeout":
                raise
            return {"outcome": "issues",
                    "summary": f"no verdict: {bail.details}"}, None, bail

    def _settle_sweep_fixer(self, row: dict, rec: dict, base: str,
                            verdict: dict, session: str | None,
                            passes: Callable[[], bool] | None
                            ) -> tuple[dict, bool]:
        """What the round comes to: `_check_fixer`'s answer, `issues` where it
        is `blocked` and the red passed again; and whether the tree is another
        by now, which only a round that a stop left `settled` can find."""
        root = Path(row["repo"])
        # Its part of the tree is over with this, on record before anything
        # else runs: a stop behind it takes back nothing that came there since.
        settled, moved = rec.get("settled"), False
        if settled is None:
            fixer = self._check_fixer(None, root, base, rec["head_before"],
                                      verdict, session,
                                      self._sweep_fixer_verdict(rec["round"]))
            if fixer["as"] == "blocked":
                rec["settled"] = {**fixer, "tree": self._tree_now(root)}
                self._save_state()
        else:
            fixer = {key: settled[key] for key in settled if key != "tree"}
            moved = self._tree_now(root) != settled["tree"]
        if fixer["as"] == "blocked" and (row.get("passed") or (not moved and (
                red_run.passed_again(row) or (passes and passes())))):
            fixer["as"], moved = "issues", False    # asked, or answered by then
        return fixer, moved

    def _keep_sweep_fixer(self, rec: dict, root: Path, fixer: dict,
                          verdict: dict | None) -> None:
        """What the round came to, on its record: `fixer`, where its `verdict`
        put the red and its fix, and the commits it reported. A round that a
        timeout ended has no verdict to go by, None here."""
        # the file has the last word: the commit nudge may have added to it
        given = _read_json(self._sweep_fixer_verdict(rec["round"]))
        if not _verdict_valid("test-fixer", given):
            given = verdict
        if verdict is None or given.get("_protocol_failure"):
            given = {}
        rec.update(fixer, target=given.get("target"),
                   placed=red_run.placement(given.get("placed")))
        if fixer["as"] == "clean":
            # before the round is on record as over: a kill in between has it
            # taken up here again
            owed.fixed(self, given.get("commits"), root, rec["head_before"])
            self._record_commits(rec, given)
        else:
            rec["commits"] = []

    def _sweep_fixer_verdict(self, r: int) -> Path:
        """Where the test-fixer's round `r` on a sweep row writes its
        verdict."""
        return self.slice_dir / f"test_fixer_result_r{r}.json"

    def _ruled_fixer(self, r: int) -> tuple[dict, str | None] | None:
        """Round `r`'s verdict and session where its history row says the
        round was over, the run stopped between that row and what the driver
        makes of it; None where the round is still to finish. A verdict not
        on disk by then is the protocol failure `_spawn` ruled it."""
        done = self._fixer_row(None, r)
        if done is None or done.get("outcome") == "session_limit":
            return None
        verdict = _read_json(self._sweep_fixer_verdict(r))
        if not _verdict_valid("test-fixer", verdict):
            verdict = {"outcome": "blocked", "_protocol_failure": True,
                       "summary": done.get("summary") or ""}
        return verdict, done.get("session")

    def _selection_red(self, n: int, row: dict) -> dict | None:
        """Row `row` of sweep `n`'s entry in `selection_reds`
        (`_note_selection_red`), None in a repo whose phase gates do not
        select, and for a sweep taken before they did."""
        cmd = " ".join(component_gate_argv(row["component"]))
        return next((red for red in self.state.get("selection_reds") or []
                     if (red.get("sweep"), red.get("repo"), red.get("cmd"))
                     == (n, row["repo"], cmd)), None)

    def _sweep_fixer_prompt(self, row: dict, base: str, red: dict | None,
                            tests: list[str] | None, r: int,
                            verdict_path: Path) -> str:
        """SWEEP_FIXER_PROMPT for round `r` on the sweep row `row`, whose run
        listed `tests` as red, `red` its entry in `selection_reds`. A row of
        Delivery's gate or build is told as that (`_fixer_words`)."""
        root = Path(row["repo"])
        start = self._slice_start(root)
        handovers = []
        for pid, ps in self.state["phases"].items():
            if ps.get("status") == "merged":
                handovers += [f"P{pid}, on `{ps.get('target') or '?'}`:",
                              textwrap.indent(
                                  handover_text(ps.get("handovers")), "  ")]
        ranges, work = self._landed_here(root)
        secrets = self._review_secrets(
            self._never_print_here(root), Path(row["log"]).parent, r, root,
            ranges, stem="test_fixer").strip("\n") if ranges else ""
        tests = tests or []
        listed = _ticked(tests[:RERUN_TESTS_CAP]) or SWEEP_UNLISTED
        if len(tests) > RERUN_TESTS_CAP:
            whole = failed_tests_path(Path(row["log"]), row["component"])
            listed += f" and {len(tests) - RERUN_TESTS_CAP} more, all in {whole}"
        gates = ""
        if red is not None:
            ran = red.get("gates")
            gates = SWEEP_GATES_LINE.format(
                ran=(f"{_join(ran)} ran part of this one" if ran
                     else "none of them ran this one"))
        command = red_run.command(row)
        rerun = row.get("rerun") or {}
        listing = rerun.get("list")
        return SWEEP_FIXER_PROMPT.format(
            **self._fixer_words(row, command, base),
            plan_path=self.plan_path, root=root, base_branch=base,
            evidence=textwrap.indent("\n".join(self._red_facts(row)[0]),
                                     "  "),
            measurement=self._whose(
                SWEEP_MEASUREMENT_LINE.format(text=row["measured"])
                if row.get("measured")
                else sweep_measurement_line(command, row)),
            listing=rerun_list_line({command: listing} if listing else {},
                                    root),
            tests=listed, gates=gates,
            handovers=textwrap.indent("\n".join(handovers), "  "),
            work=textwrap.indent("\n".join(work), "  "),
            secrets=("\n" + textwrap.indent(secrets, "  ") if secrets
                     else ""),
            before=((BEFORE_FIXES if self._pass_repos is not None
                     else BEFORE_KNOWN).format(sha=start, base_branch=base)
                    if start else BEFORE_UNKNOWN.format(base_branch=base)),
            target=self._row_target(row),
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    def _fixer_words(self, row: dict, command: str, base: str
                     ) -> dict[str, str]:
        """SWEEP_FIXER_PROMPT's words for the run its red is of: the full test
        run, Delivery's gate, or the build its push started. What was run,
        what came of a second look at it, what becomes of a red the round
        leaves, and what runs on its commit."""
        rerun, build = row.get("rerun") or {}, row.get("build")
        fixes = self._pass_repos is not None
        if build:
            opening, went = FIXER_BUILD_OPENING, FIXER_BUILD_WENT
            unsettled, after = FIXER_BUILD_UNSETTLED, FIXER_BUILD_AFTER
            mine = FIXER_MINE_PHASE
            again = (FIXER_BUILD_AGAIN_GREEN if red_run.passed_again(row) else
                     FIXER_BUILD_AGAIN_RED if rerun else
                     FIXER_BUILD_UNLISTED)
        elif row.get("delivery"):
            opening, went = FIXER_GATE_OPENING, FIXER_RUN_WENT
            unsettled, after = FIXER_GATE_UNSETTLED, FIXER_GATE_AFTER
            mine = FIXER_MINE_ASKED
            again = SWEEP_AGAIN_ONCE
            if fixes:
                opening, unsettled = FIXER_FIXES_OPENING, FIXER_FIXES_UNSETTLED
                mine, again = FIXER_MINE_LEFT_OUT, SWEEP_AGAIN_WHOLE
        else:
            opening, went = FIXER_RUN_OPENING, FIXER_RUN_WENT
            unsettled, after = FIXER_RUN_UNSETTLED, FIXER_RUN_AFTER
            mine = FIXER_MINE_PHASE
            again = (SWEEP_AGAIN_PASSED if red_run.passed_again(row) else
                     SWEEP_AGAIN_UNREAD if rerun.get("outcome") != "red" else
                     SWEEP_AGAIN_LISTED if rerun.get("tests")
                     and not rerun.get("alone") else SWEEP_AGAIN_WHOLE)
        if build and fixes:
            opening, unsettled = (FIXER_FIXES_BUILD_OPENING,
                                  FIXER_FIXES_BUILD_UNSETTLED)
            mine = FIXER_MINE_ASKED
        whole = self._ran_whole()
        facts = {"slice_name": self.slice_name, "command": command,
                 "suites": FIXER_RUN_EVERY if whole else FIXER_RUN_APPS,
                 "root": row["repo"], "base_branch": base,
                 "repo": Path(row["repo"]).name,
                 "commit": (build or {}).get("commit"),
                 "why": (build or {}).get("why"),
                 "mark": rerun_mark(row) or "none"}
        return {"opening": opening.format(**facts),
                "went": went.format(again=again.format(**facts), **facts),
                "unsettled": unsettled, "after": after.format(
                    again=FIXER_AGAIN_EVERY if whole else FIXER_AGAIN_APPS,
                    **facts),
                "mine": mine,
                "per": (FIXER_BUILD_PER if build else
                        "round of the delivery" if row.get("delivery")
                        else "run")}
