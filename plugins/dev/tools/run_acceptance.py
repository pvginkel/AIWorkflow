#!/usr/bin/env python3
"""Acceptance: one session a round, which rules the slice's acceptance criteria on what was
delivered, its dispatch, and what its answer comes to. The check on its verdicts is
run_criteria.py's, the one on its pushes run_push_check.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import delivery_rollouts
import delivery_rounds
import delivery_told
import owed
import pilot_steps
import run_tail
from close_out import dispatch_line
from driver_config import PUSH_NUDGE_CAP
from loop_errors import Bailout
from run_questions import run_action_ask
from sweep_prompts import SWEEP_STANCE_REVIEW_GREEN, SWEEP_STANCE_TEST_GREEN
from tail_prompts import (
    PUSH_CHECK_LINE,
    TEST_LEASE,
    TEST_OPENING,
    TEST_OPENING_BARE,
    TEST_PHASE_PROMPT,
    TEST_STAGE_DELIVERED,
    TEST_STAGE_PUSHES,
)


class RunAcceptance:
    """Acceptance as `RunLoop` runs it, round by round."""

    def _test_phase(self) -> bool:
        """Acceptance, inside the loop: one session that rules the slice's
        acceptance criteria on what was delivered, by the project's procedure
        doc, or from the code and the suites where the project has
        `test_phase` off and names none. True → loop again: blocking findings
        were appended as phases, which spends a generation, or the plan gained
        a phase beside a clean pass, which spends none, since the bar is on
        what Acceptance finds. A round a crash interrupted keeps its number — a
        second one would look for its verdict under a name the finished round
        never wrote, and re-run the whole verification — and its record for the
        diff files (`_base_dispatch`).

        That record takes the commits the round's verdict reported, whatever
        its outcome, and takes them again from the verdict file once the
        push check is over (`_pushed_and_recorded`): its nudges resume the
        same session, and a commit one makes — a rebase's, a fix's — goes
        into the same file (AIWF-285)."""
        self.state["run_phase"] = "acceptance"
        pending = self._reattach_round("test-agent", None)
        if pending is None:
            self.state["test_rounds"] = self.state.get("test_rounds", 0) + 1
        self._save_state()
        r = self.state["test_rounds"] if pending is None else pending
        if self.cfg.test_phase and not self.cfg.test_strategy:
            raise Bailout(
                "protocol_failure",
                details=f"{self.cfg.path} has `test_phase` on but names no "
                        "`test_phase.strategy` — it has no procedure doc to "
                        "execute")
        # The session works across every repo the slice touched, so all of them
        # are refreshed, not just the one it spawns in.
        for root, _ in self._touched_roots():
            self._fetch_origin(root)
        verdict_path = self.slice_dir / f"test_phase_result_r{r}.json"
        # Its push check's nudges are the round's step too.
        self._progress_start("acceptance", r, run_tail.label("acceptance", r),
                             track="acceptance")
        # The round's commits, for the diff files: those its verdict reports.
        record = self._base_dispatch("test-agent", r)
        verdict, session = self._spawn(
            "test-agent", self._test_prompt(r, verdict_path),
            self.repo_root, verdict_path, None, r, agent="test-agent",
            display="acceptance",
        )
        self._record_commits(record, verdict)
        self._stop_on_test_verdict(verdict)
        # Of a clean pass too: the push check reads the plan's holds, so a
        # malformed edit is nudged back while the session that made it is
        # still resumable.
        self._after_session_plan_check()
        # findings → blocking phases were appended. A phase the plan gained
        # beside a clean pass, the operator's, is owed the same: it runs, and
        # Acceptance after it.
        found = verdict["outcome"] != "clean"
        if not self._has_unfinished_phase():
            if found:
                self.log("acceptance reported `findings` but appended no "
                         "phase — its findings are in the close-out report; "
                         "treating as clean")
            self._assert_verdicts(session, "test-agent", "[acceptance]",
                                  "acceptance")
            verdict, found = self._settle_failed(session, verdict_path, r,
                                                 record, verdict)
            if not found:
                self._pushed_and_recorded(session, verdict_path, record,
                                          verdict)
                self._progress_done()
                return False
        if found:
            self._why_next(
                "acceptance", pilot_steps.clip_why(verdict.get("why"))
                or f"Acceptance appended {self._unfinished_ids()}")
            self._spend_generation("acceptance")
        else:
            self._why_next(
                "acceptance", f"The plan gained {self._unfinished_ids()} "
                              "while acceptance ran")
        self._progress_done()
        return True

    def _test_prompt(self, r: int, verdict_path: Path) -> str:
        """Acceptance round `r`'s dispatch, one of three. Where the session
        pushes the slice, it is told of its pushes: what of origin is in, what
        it gates after a rebase, what the plan holds, the check behind them.
        Where the driver delivered, or the project pushes nothing, it is told
        so, and that no push and no rebase is its own. Where the project has
        `test_phase` off, it has no procedure doc and touches no stage
        either."""
        strategy = self.cfg.test_strategy if self.cfg.test_phase else None
        pushes = (bool(strategy) and not delivery_rounds.by_driver(self)
                  and self._push_on())
        base = self._base_branch(self.repo_root)
        stage = ""
        if strategy:
            prd_line, prd_rulings = self._prd_line()
            for ruling in prd_rulings:
                self._report_ruling(ruling, "acceptance dispatch")
            stage = (TEST_STAGE_PUSHES if pushes
                     else TEST_STAGE_DELIVERED).format(
                lease=TEST_LEASE if self.devlock.configured else "",
                prd_line=prd_line)
        return TEST_PHASE_PROMPT.format(
            opening=(TEST_OPENING if strategy else TEST_OPENING_BARE).format(
                slice_name=self.slice_name, base_branch=base,
                test_plan_doc=strategy),
            stage_block=stage, slice_dir=self.slice_dir,
            plan_path=self.plan_path,
            verification_path=self.verification_path,
            close_out_line=dispatch_line(self.report_path),
            starts_line=self._starts_line(),
            met_block=owed.met(self) if r >= 2 else "",
            origin_line=self._test_origin_line(r) if pushes else "",
            rebase_block=self._rebase_gate_block() if pushes else "",
            hold_block=self._hold_block() if pushes else "",
            push_line=(PUSH_CHECK_LINE.format(cap=PUSH_NUDGE_CAP)
                       if pushes else ""),
            delivered_block=delivery_told.told(self),
            rulings_block=self._rulings_block(pushes),
            sweep_block=self._sweep_block(
                self.state["gate_sweep"], SWEEP_STANCE_TEST_GREEN if pushes
                else SWEEP_STANCE_REVIEW_GREEN, pushes),
            generation_bar=self._generation_bar(pushes),
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    @staticmethod
    def _stop_on_test_verdict(verdict: dict) -> None:
        """The test agent's two answers that stop the run: `blocked`, and
        `action`, an act outside the run, the operator's (exit 4). The
        resume runs Acceptance again after either."""
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", details=verdict.get("summary", ""))
        if verdict["outcome"] == "action":
            raise Bailout("run_action", question=True,
                          details=verdict.get("summary", ""),
                          asks=[run_action_ask(verdict, "test agent")])

    def _acceptance(self) -> bool:
        """Acceptance, on what Delivery left on the stage; True → loop
        again. It runs in every project: where one has `test_phase` off,
        nothing else would rule the criteria.

        A project's procedure checks the stage, so its round holds the devlock,
        which Delivery took where it pushed. A project with none keeps what
        Delivery took, and takes it itself only behind a rollout that failed,
        whose dispatch sends the session to look at the stage: after a stop
        another slice could have it by then. Where the round leaves a phase
        to run, the lock is let go: the phase, its review and the docs again
        can take an hour and more, and the next round of Delivery takes it
        before it pushes. Kept, where all that is left is a push."""
        if self.cfg.test_phase or (self.devlock.configured
                                   and delivery_rollouts.broken(self)):
            self._acquire_devlock("acceptance")
        again = self._test_phase()
        delivery_rounds.tested(self)
        if self._has_unfinished_phase():
            self.devlock.release(self.log)
        return again
