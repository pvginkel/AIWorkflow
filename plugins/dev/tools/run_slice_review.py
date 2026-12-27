#!/usr/bin/env python3
"""The slice review, round by round: which merged phases it reads, the reviewer's dispatch, and
what each round's verdict comes to. The rule that funds a finding is review_funding.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Sequence
from pathlib import Path

import run_tail
from close_out_text import _join
from loop_basics import _read_json
from loop_errors import Bailout
from plan_phases import phase_scope
from plugin_install import TOOLS_DIR, resolve_skills
from review_funding import ReviewCall, delta_verify, raised_line, review_call, reviewer_round_line
from role_verdicts import _verdict_valid
from run_prompts import (
    REVIEW_CONTEXT_LINE,
    REVIEW_DIFF_BLOCK,
    REVIEW_TARGET_LINE,
    REVIEW_TARGET_NUDGE,
    REVIEW_UNSWEPT_LINE,
    REVIEWER_DELTA_PROMPT,
    REVIEWER_PROMPT,
    skill_line,
    skills_named,
)
from step_lists import review_why
from sweep_prompts import SWEEP_STANCE_REVIEW_GREEN


class RunSliceReview:
    """`RunLoop`'s review of the whole slice."""

    # -- the slice review (AIWF-290) -------------------------------------------
    #
    # One review of the whole slice at the loop's tail, in place of one per
    # phase: the reviewer reads every phase no review has read yet, against
    # the plan, verification.json and the repos' conventions, with the full
    # test run's report as the gate's fact. The funding rule is the driver's
    # (`review_call`); a funded finding becomes a fix phase the driver
    # appends, one per Target, gated and merged like any phase, and the next
    # review reads what those phases shipped.

    @property
    def review_dir(self) -> Path:
        return self.slice_dir / "review"

    def _review_state(self) -> dict:
        """state.json's `review`: the slice review's record. Made where the
        state has none — a fresh run, or a resume of a run begun on a plugin
        that reviewed per phase, whose merged phases with a review round on
        record were reviewed already and are taken as read."""
        rv = self.state.get("review")
        if not isinstance(rv, dict):
            rv = self.state["review"] = {
                "runs": 0, "cycle": 0, "round": 0,
                "reviewed": [pid for pid, ps in self.state["phases"].items()
                             if ps.get("status") == "merged"
                             and (ps.get("review_rounds") or 0) >= 1],
                "fix_phases": {}, "unfunded": [], "question": None}
            self._save_state()
        return rv

    def _unreviewed(self) -> list[str]:
        """The merged phases no slice review has read, in the order the
        phases first ran."""
        reviewed = set(self._review_state()["reviewed"])
        return [pid for pid, ps in self.state["phases"].items()
                if ps.get("status") == "merged" and pid not in reviewed]

    def _merge_at_gate(self, phase_id: str, ps: dict) -> None:
        """A phase a plugin before 0.10.145 left in its per-phase review: its
        gate was green, so it goes on to its merge — which re-gates a head
        the green does not cover — and the slice review reads it at the
        tail. The round's leftovers are dropped, and so is a session of its
        that a crash interrupted: the stage it ran in is gone."""
        for key in ("reviewed_head", "reviewed_base", "review_question",
                    "operator_question", "run_action", "funded", "unfunded"):
            ps.pop(key, None)
        ps["stage"] = "merging"
        r = self._reattach
        if r and r.get("phase") == phase_id:
            self._drop_reattach()
        self._save_state()
        self.log(f"[P{phase_id}] left in its per-phase review by an older "
                 "plugin — it merges at its gate, and the slice review reads "
                 "it at the tail")

    def _slice_review(self) -> bool:
        """The slice review, where a merged phase is still unread. True →
        loop again: fix phases were appended.

        A question the run stopped on has had its answer by then
        (`_finish_interrupted`). A cycle the fix phases settled by
        refutation alone closes with no review (`_refutation_settles`).
        It starts on the full test run, which the loop makes before it
        (`_full_test_run`) and which holds no red by then; one in which
        nothing ran is unverified, and the review is told so. No round makes it
        again: a fix phase has its own gate.

        Round 1 of a cycle reads every unread phase; a later round reads the
        fix phases its cycle appended, which the round before funded. A
        cycle runs to a pass, a `proceed` ruling or a question: the round's
        call is `review_call`'s, on the round's number within its cycle.
        Work that lands after a cycle closed opens a cycle of its own.

        A review also reads what the run's own rounds committed on the base
        branches since the one before (`_review_own_commits`). Such commits
        alone start none: with no unread phase nothing runs here, and those
        left unread are logged once Acceptance is over
        (`_log_unread_commits`)."""
        rv = self._review_state()
        if self._append_fix_sections(rv):
            return True         # a stop between a phase's record and its section
        subject = self._unreviewed()
        if not subject:
            return False
        self.state["run_phase"] = "review"
        self._save_state()
        if self._refutation_settles(rv, subject):
            return False
        sweep = self._ensure_gate_sweep()
        continuing = rv["round"] > 0 and all(
            (self._fix_phase(pid) or {}).get("cycle") == rv["cycle"]
            for pid in subject)
        if rv["round"] > 0 and not continuing:
            self.log(f"review cycle {rv['cycle']} closes — work it did not "
                     "fund landed, and a cycle of its own reads it all")
            self._close_cycle(rv)
        k = rv["round"] + 1 if continuing else 1
        pending = self._reattach_round("code-reviewer", None)
        n = rv["runs"] + 1 if pending is None else pending
        verdict, session = self._dispatch_review(rv, n, k, subject, sweep)
        verdict = self._settle_targets(rv, n, k, subject, verdict, session)
        if k == 1:
            rv["cycle"] += 1
        rv.update(runs=n, round=k)
        rv["reviewed"] = list(dict.fromkeys([*rv["reviewed"], *subject]))
        # Saved with what the round's call comes to, below: a kill between the
        # two would have the phases reviewed and their findings nobody's.
        call = review_call(k, verdict)
        self._record_raised(n, call.raised)
        routes, unroutable = self._route(verdict, call, subject)
        if call.course == "fix" and unroutable:
            # every finding the round funded is asked, so the answer funds
            # the routed ones with the rest: they go where they were routed
            call = ReviewCall("ask", asked=tuple(
                self._funded_findings(verdict, call)),
                unfunded=call.unfunded, raised=call.raised, why=(
                    f"Slice review {n} funded {_join(list(unroutable))}, "
                    "and its verdict names no Target of the reviewed phases "
                    "the driver can append a fix phase on for "
                    + ("it" if len(unroutable) == 1 else "them")
                    + ". One further fix round puts "
                    + ("it" if len(unroutable) == 1 else "them")
                    + " in a fix phase on every one of them."
                    + raised_line(call.raised)))
        if call.course == "ask":
            if self._proceed_ruled(rv, n, k, verdict, call):
                return False
            self._ask_review(rv, n, k, verdict, call, subject)
        if call.course == "pass":
            if call.unfunded:
                self._report_unresolved(n, verdict.get("outcome"),
                                        call.unfunded, call.why,
                                        self._rule_provenance(n, k))
            if call.why:
                self.log(f"slice review {n} funds no fix phase — {call.why}")
            self._close_cycle(rv)
            return False
        self._fund(rv, n, verdict.get("outcome"), call.funded, call.unfunded,
                   call.why)
        if call.funded:
            self.log(f"slice review {n} funds fix phases for "
                     f"{_join(list(call.funded))} alone")
        self._append_fix_phases(rv, n, k, routes)
        self._why_next("review", review_why(verdict, call.funded))
        return True

    def _dispatch_review(self, rv: dict, n: int, k: int, subject: list[str],
                         sweep: dict) -> tuple[dict, str | None]:
        """Slice review `n`, round `k` of its cycle, over `subject`: the diff
        files written (`_write_review_diffs`), the prompt built, the
        reviewer spawned. A blocked round, or one that handed back no
        verdict the driver can rule on, stops the run."""
        self.review_dir.mkdir(exist_ok=True)
        review_path = self.review_dir / f"code_review_r{n}.md"
        verdict_path = self.review_dir / f"review_result_r{n}.json"
        rows, held_out, own_commits, clones = self._write_review_diffs(
            n, subject)
        tool = TOOLS_DIR / "redact_secrets.py"
        diff_block = REVIEW_DIFF_BLOCK.format(
            rows="\n".join(rows) or "- (no diff: every phase below changed "
                                    "nothing the driver could diff)",
            held_out=held_out, own_commits=own_commits, tool=tool)
        sweep_block = self._sweep_block(sweep, SWEEP_STANCE_REVIEW_GREEN)
        if clones:
            sweep_block += "\n" + REVIEW_UNSWEPT_LINE.format(
                clones=", ".join(clones))
        targets = self._subject_targets(subject)
        common = {
            "slice_name": self.slice_name, "round_line": reviewer_round_line(k),
            "plan_path": self.plan_path,
            "verification_path": self.verification_path,
            "diff_block": diff_block, "sweep_block": sweep_block,
            "target_line": REVIEW_TARGET_LINE.format(
                targets=", ".join(f"`{t}`" for t in targets)),
            "philosophy_line": self._philosophy_line(),
            "skill_line": self._review_skill_line(subject),
            "close_out_line": self._close_out_line(relabel=True),
            "review_path": review_path, "verdict_path": verdict_path,
            "subject": self._subject_words(subject)}
        if k > 1:
            prev = rv["runs"]
            verify, unfunded_line = delta_verify(
                prev, self._funded_ids(rv, prev), self._raised_ids(prev))
            prompt = REVIEWER_DELTA_PROMPT.format(
                prev=prev, verify=verify, unfunded_line=unfunded_line,
                prev_review=self.review_dir / f"code_review_r{prev}.md",
                **common)
        else:
            read = [pid for pid in rv["reviewed"] if pid not in subject]
            earlier = [self.review_dir / f"code_review_r{i}.md"
                       for i in range(1, rv["runs"] + 1)]
            context = (REVIEW_CONTEXT_LINE.format(reviewed=", ".join(
                f"P{pid}" for pid in read)) if read else "")
            if earlier:
                context += (" The reviews before this one: "
                            + ", ".join(str(e) for e in earlier) + ".")
            prompt = REVIEWER_PROMPT.format(context=context, **common)
        self._progress_start("review", n, run_tail.label("review", n),
                             track="review")
        self.log(f"slice review {n} (round {k} of cycle "
                 f"{rv['cycle'] + (k == 1)}) reads "
                 + ", ".join(f"P{pid}" for pid in subject))
        verdict, session = self._spawn(
            "code-reviewer", prompt, self.repo_root, verdict_path, None, n,
            agent="code-reviewer", display="slice review", cycle=k)
        if verdict["outcome"] == "blocked" or verdict.get("_protocol_failure"):
            raise Bailout("blocked", details=verdict.get("summary", ""))
        return verdict, session

    def _subject_targets(self, subject: list[str]) -> list[str]:
        """The Targets of `subject`'s phases, as the plan wrote them, each
        once, in phase order."""
        return list(dict.fromkeys(
            str(self.state["phases"][pid].get("target") or "?")
            for pid in subject))

    def _subject_words(self, subject: list[str]) -> str:
        """`subject` as a prompt names it: the phases per Target — `P1 and
        P2 in `backend`, P3 in `frontend``."""
        by_target: dict[str, list[str]] = {}
        for pid in subject:
            target = str(self.state["phases"][pid].get("target") or "?")
            by_target.setdefault(target, []).append(f"P{pid}")
        return ", ".join(f"{_join(ids)} in `{target}`"
                         for target, ids in by_target.items())

    def _review_skill_line(self, subject: list[str]) -> str:
        """The skills the reviewed phases name, and the plan's text outside
        every phase (SKILL_LINE) — as `_skill_line`, over every phase of
        the review."""
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            return ""
        skills = resolve_skills("\n".join(phase_scope(plan_text, pid)
                                          for pid in subject))
        if skills:
            self.log(f"[slice review] {skills_named(skills)}")
        return skill_line(skills, "these phases")

    def _settle_targets(self, rv: dict, n: int, k: int, subject: list[str],
                        verdict: dict, session: str | None) -> dict:
        """The verdict, its funded findings each routed to a Target of the
        reviewed phases where the driver can: where one is not, the
        reviewer's session is nudged once to name it, and the verdict read
        again. A verdict the nudge did not change, or one that cannot be
        read, is the verdict as it stood."""
        call = review_call(k, verdict)
        if call.course != "fix" or not session:
            return verdict
        _, unroutable = self._route(verdict, call, subject)
        if not unroutable:
            return verdict
        verdict_path = self.review_dir / f"review_result_r{n}.json"
        targets = self._subject_targets(subject)
        self.log(f"slice review {n}: findings {', '.join(unroutable)} name "
                 "no Target the driver can route — nudging the reviewer")
        self._nudge(
            REVIEW_TARGET_NUDGE.format(
                ids=_join(list(unroutable)), verdict_path=verdict_path,
                targets=", ".join(f"`{t}`" for t in targets)),
            self.repo_root, session, "[slice review]", "code-reviewer")
        again = _read_json(verdict_path)
        if not isinstance(again, dict) or not _verdict_valid("code-reviewer",
                                                             again):
            return verdict
        row = self._review_row(n)
        if row is not None and "findings" in again:
            row["findings"] = again["findings"]
        self._save_state()
        return again

    def _review_row(self, n) -> dict | None:
        """Slice review `n`'s history row; None where the state has none."""
        return next((row for row in reversed(self.state.get("history", []))
                     if row.get("role") == "code-reviewer"
                     and row.get("phase") is None
                     and row.get("round") == n), None)

    def _record_raised(self, n: int, raised: Sequence[str]) -> None:
        """The findings of slice review `n` the driver counts as tagged
        blocking, on the review's history row (`raised`) beside its
        `findings`, which stay as the reviewer tagged them, and in the
        log."""
        if not raised:
            return
        row = self._review_row(n)
        if row is not None:
            row["raised"] = list(raised)
        self.log(f"slice review {n}:{raised_line(raised)}")

    def _raised_ids(self, n) -> tuple[str, ...]:
        """The ids of slice review `n`'s findings the driver counted as
        tagged blocking, from its history row."""
        raised = (self._review_row(n) or {}).get("raised")
        return tuple(str(i) for i in raised) if isinstance(raised, list) \
            else ()

    def _close_cycle(self, rv: dict) -> None:
        """The review cycle over: the findings its reviews left unfunded
        while funding others recorded in the close-out report, and the next
        review opens a cycle of its own."""
        for rec in rv.get("unfunded") or []:
            if isinstance(rec, dict) and isinstance(rec.get("review"), int):
                self._report_unresolved(
                    rec["review"], rec.get("outcome"),
                    rec.get("findings") or [], str(rec.get("why") or ""),
                    self._rule_provenance(rec["review"], None))
        rv.update(unfunded=[], round=0, question=None)
        rv.pop("funded", None)
        self._save_state()
