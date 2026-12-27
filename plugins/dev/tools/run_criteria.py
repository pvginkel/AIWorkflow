#!/usr/bin/env python3
"""The verdicts on the slice's acceptance criteria, held against what an acceptance round answered:
one that is missing, one that is `owed` to a push already out, and a `fail` under a clean pass.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import re
from pathlib import Path

import delivery_rounds
from driver_config import TIMEOUTS
from loop_basics import _read_json
from loop_errors import Bailout
from role_verdicts import (
    _verdict_valid,
    failed_criteria,
    owed_verdicts,
    verdict_counts,
    verdict_gaps,
)
from tail_prompts import FAILED_CRITERIA_NUDGE_PROMPT, VERDICTS_NUDGE_PROMPT


class RunCriteria:
    """How `RunLoop` checks the verdicts in verification.json."""

    def _settle_failed(self, session: str | None, verdict_path: Path, r: int,
                       record: dict, verdict: dict) -> tuple[dict, bool]:
        """Acceptance round `r`, about to go on as clean, where
        verification.json rules a criterion `fail` (AIWF-315): PilotApp slice
        094's round ruled two so, answered `clean`, and the slice went on. The
        round's session is nudged once to correct the answer or the verdict
        (FAILED_CRITERIA_NUDGE_PROMPT), under the role's own timeout, as in
        `_assert_verdicts`. Returns the verdict as it then stands and
        whether the plan gained a phase, which is the findings route. An
        `action` or a `blocked` stops the run as from a first answer. A
        criterion still `fail` with no phase for it, or no session to nudge,
        bails `unverified`: the run-slice session puts it to the operator,
        and the resume runs Acceptance again.

        The round's history row keeps the criteria the answer was refused
        over (`failed_criteria`) and takes the corrected answer."""
        failed = failed_criteria(self.verification_path)
        if not failed:
            return verdict, False
        self.log("[acceptance] a clean pass over failed criteria is refused: "
                 + ", ".join(vid for vid, _ in failed))
        row = next((h for h in reversed(self.state.get("history", []))
                    if h.get("role") == "test-agent" and h.get("round") == r),
                   {})
        row["failed_criteria"] = [vid for vid, _ in failed]
        self._save_state()
        gaps: list[str] = []
        if session:
            self._nudge(
                FAILED_CRITERIA_NUDGE_PROMPT.format(
                    verification_path=self.verification_path,
                    plan_path=self.plan_path, verdict_path=verdict_path,
                    failed="\n".join(f"- {vid}: {why}"
                                     for vid, why in failed)),
                self.repo_root, session, "[acceptance]", "test-agent",
                timeout=TIMEOUTS["test-agent"])
            fresh = _read_json(verdict_path)
            if _verdict_valid("test-agent", fresh):
                verdict = fresh
                row.update(outcome=verdict["outcome"],
                           summary=verdict.get("summary", ""))
                self.log(f"[acceptance] → {verdict['outcome']}: "
                         f"{str(verdict.get('summary', ''))[:160]}")
                self._record_commits(record, verdict)
            self._save_state()
            self._stop_on_test_verdict(verdict)
            self._after_session_plan_check()
            if self._has_unfinished_phase():
                self.log("[acceptance] the failed criteria come back as "
                         + self._unfinished_ids())
                return verdict, True
            failed = failed_criteria(self.verification_path)
            gaps = self._verdict_gaps()
        if failed or gaps:
            raise Bailout(
                "unverified",
                details="acceptance handed back a clean pass over "
                        "criteria without a passing verdict"
                        + (" after a nudge" if session
                           else "; no session to nudge")
                        + " — " + "; ".join(
                            [f"{vid}: `fail`, {why.rstrip('.')}"
                             for vid, why in failed] + gaps)
                        + ". A failed criterion is a finding, which becomes "
                        "a phase, or its verdict is wrong; a ruling in the "
                        "plan that accepts what it fails on rewords the "
                        "criterion. The resume runs acceptance again.")
        self._keep_owed()
        self.log("[acceptance] no criterion is ruled `fail` after the nudge "
                 f"({verdict_counts(self.verification_path)})")
        return verdict, False

    def _verdict_gaps(self) -> list[str]:
        """`verdict_gaps` of the slice's criteria as they stand: while a repo
        still waits for its push, behind a failed rollout, a criterion can be
        `owed` to that push, which has an acceptance round after it. That round
        is held to a verdict on it, one with an `owed_after` too, whose `owed`
        as it stands is the round's before (`_keep_owed`)."""
        gaps = verdict_gaps(self.verification_path,
                            to_come=delivery_rounds.waits(self))
        if delivery_rounds.waits(self):
            return gaps
        was = self.state.get("owed_to_push") or {}
        return gaps + [
            f"{vid}: `owed` still to a push that is out by now"
            for vid, why in owed_verdicts(self.verification_path).items()
            if was.get(vid) == why
            and not any(gap.startswith(f"{vid}:") for gap in gaps)]

    def _keep_owed(self) -> None:
        """The criteria an acceptance round leaves `owed` to a push still to
        come, by the repo their rationale names, for the round after it to rule
        (`_verdict_gaps`)."""
        waiting = [root.name for root in delivery_rounds.left_over(self)] \
            if delivery_rounds.waits(self) else []
        kept = {vid: why for vid, why
                in owed_verdicts(self.verification_path).items()
                if any(re.search(rf"\b{re.escape(name)}\b", why)
                       for name in waiting)}
        if kept or "owed_to_push" in self.state:
            self.state["owed_to_push"] = kept
            self._save_state()

    def _assert_verdicts(self, session: str | None, role: str, label: str,
                         who: str) -> None:
        """Before the push check: every criterion in
        verification.json has a verdict the driver accepts (`verdict_gaps`).
        `who` is the round whose answer goes on to them — Acceptance's
        `clean`, or its `findings` with no phase appended — and `session` is
        its session.

        A gap goes back to that session once, under its role's own timeout,
        since recording a verdict can mean verifying the criterion; still
        there, or with no session to nudge, the run bails `unverified`,
        naming each. A `fail` is a verdict and passes this check; Acceptance's
        then meets `_settle_failed`. The bail
        leaves `run_phase` at the stage that stopped, so the resume runs
        that round again and meets the check again."""
        gaps = self._verdict_gaps()
        if gaps:
            self.log(f"{label} criteria without a verdict the driver accepts: "
                     + "; ".join(gaps))
            if session:
                self._nudge(
                    VERDICTS_NUDGE_PROMPT.format(
                        verification_path=self.verification_path,
                        gaps="\n".join(f"- {gap}" for gap in gaps)),
                    self.repo_root, session, label, role,
                    timeout=TIMEOUTS[role])
                gaps = self._verdict_gaps()
        if gaps:
            raise Bailout(
                "unverified",
                details=f"{who} left criteria in verification.json without "
                        "a verdict the driver accepts"
                        + (" after a nudge" if session
                           else "; no session to nudge")
                        + " — " + "; ".join(gaps) + ". A criterion takes "
                        "`pass` or `fail` with a rationale and evidence, or "
                        "`owed` with `owed_after` and a rationale. The resume "
                        f"runs {who} again.")
        self._keep_owed()
        self.log(f"{label} every criterion in verification.json has its "
                 f"verdict ({verdict_counts(self.verification_path)})")
