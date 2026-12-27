#!/usr/bin/env python3
"""The passes of a planning: the plan-writer's first one, the plan-reviewer's one round, and the
writer's fix pass after it. Each one's prompt is filled here, and its outcome says where the loop
goes next: on, to the operator with an exit 4 (planning_handback.py), or to a bail.

There is no review loop. A `go` completes the plan; after any other review the loop dispatches ONE
writer fix pass, which resolves every finding the rulings do not overrule, and no review follows
it.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

from close_out import dispatch_line
from planning_basics import Bailout
from planning_handback import is_gap
from planning_prompts import (
    FIX_OPENING_FOLDED,
    FIX_OPENING_GAPS,
    FIX_OPENING_RULED,
    REVIEWER_PROMPT,
    WRITER_FIX_PROMPT,
    WRITER_INITIAL_PROMPT,
    WRITER_RESUME_NOTE,
)
from planning_steps import STEP_LABELS

# The why of the writer's pass after the operator answered its questions,
# the loop's own words; a pass after a review takes the review's findings'
# headlines, and one after a stop the stop's reason (`_why_next`).
QUESTIONS_WHY = "Follows the operator's answers to the writer's questions"


class PlanningPasses:
    """`PlanLoop`'s passes."""

    def _writer_paths(self) -> tuple[int, Path, Path]:
        self.state["writer_rounds"] += 1
        w = self.state["writer_rounds"]
        self._save_state()
        return (w, self.slice_dir / f"plan_writer_result_r{w}.json",
                self.slice_dir / f"plan_questions_r{w}.json")

    def _writer_pass(self, initial: bool) -> None:
        # A sibling's ruling joins plan.md before the pass reads it — past
        # the halt check, before the round is drawn: a fold that bails
        # spends none.
        self._fold_incoming(f"plan-writer r{self.state['writer_rounds'] + 1}")
        w, verdict_path, questions_path = self._writer_paths()
        self._progress_start("write", w, STEP_LABELS["write"])
        if initial:
            prompt = WRITER_INITIAL_PROMPT.format(
                slice_name=self.slice_name, slice_dir=self.slice_dir,
                philosophy_line=self._philosophy_line(),
                skill_line=self._skill_line(f"[plan-writer r{w}]"),
                close_out_line=dispatch_line(self.report_path),
                verdict_path=verdict_path, questions_path=questions_path)
        else:
            review_path = (self.slice_dir /
                           f"plan_review_r{self.state['pending_review']}.md")
            # A state from before the gaps' route has no `review_ruled`:
            # its review went to the operator whole.
            opening = (FIX_OPENING_RULED if self.state.get("review_ruled", True)
                       else FIX_OPENING_GAPS)
            if self.state.get("fold_pass"):
                opening = FIX_OPENING_FOLDED
            prompt = WRITER_FIX_PROMPT.format(
                opening=opening.format(slice_name=self.slice_name),
                slice_name=self.slice_name, slice_dir=self.slice_dir,
                philosophy_line=self._philosophy_line(),
                skill_line=self._skill_line(f"[plan-writer r{w}]"),
                close_out_line=dispatch_line(self.report_path),
                review_path=review_path, verdict_path=verdict_path,
                questions_path=questions_path)
        if self.state.get("pending_questions"):
            prompt += "\n" + WRITER_RESUME_NOTE.format(
                questions_file=self.state["pending_questions"])

        # The pass's kind, for its row: the plan's first writing, the fix
        # pass after a review, or the pass that folds in a sibling's ruling
        # once the review is behind the plan. A pass after the writer's own
        # questions is the kind of the pass that asked them.
        kind = ("first" if initial
                else "fold" if self.state.get("fold_pass") else "review-fix")
        self.announce(f"plan-writer r{w}"
                      + ("" if initial else " (fix pass)"))
        verdict = self._spawn("plan-writer", prompt, verdict_path, w,
                              kind=kind)
        if verdict["outcome"] == "questions":
            entries = self._handback("plan-writer", questions_path, w)
            self.state.update(pending_questions=str(questions_path),
                              phase="questions")
            self._save_state()
            self._why_next(QUESTIONS_WHY)
            self._exit_questions(entries, w, initial)
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", details=verdict.get("summary", ""))
        # The initial pass goes to its one review; the fix pass completes
        # the plan — no confirming review, the operator's read follows.
        self.state.update(pending_questions=None,
                          phase="reviewing" if initial else "done")
        self.state.pop("fold_pass", None)
        self._save_state()
        self._check_scratch(w)
        self._check_owed(w)

    def _review_round(self) -> None:
        self.state["review_rounds"] += 1
        r = self.state["review_rounds"]
        self._save_state()
        self._progress_start("review", r, STEP_LABELS["review"])
        review_path = self.slice_dir / f"plan_review_r{r}.md"
        findings_path = self.slice_dir / f"plan_review_r{r}.json"
        verdict_path = self.slice_dir / f"plan_review_result_r{r}.json"
        prompt = REVIEWER_PROMPT.format(
            slice_name=self.slice_name, slice_dir=self.slice_dir,
            philosophy_line=self._philosophy_line(),
            skill_line=self._skill_line(f"[plan-reviewer r{r}]"),
            close_out_line=dispatch_line(self.report_path),
            other_holds_line=self._other_holds_line(f"[plan-reviewer r{r}]"),
            review_path=review_path, findings_path=findings_path,
            verdict_path=verdict_path)

        self.announce(f"plan-reviewer r{r}")
        verdict = self._spawn("plan-reviewer", prompt, verdict_path, r)
        if verdict["outcome"] == "go":
            self.state.update(pending_review=r, phase="done")
            self._save_state()
            return
        # issues / questions: the findings that need a ruling are the
        # operator's, as one document; a gap needs none, and the one writer
        # fix pass closes it with the rulings. A review of gaps alone goes on
        # to that pass with no exit. There is no fix-verify loop.
        try:
            entries = self._handback("plan-reviewer", findings_path, r)
        finally:
            self._keep_review_findings(findings_path, r)
        self._why_next("; ".join(e["headline"].strip().rstrip(".")
                                 for e in entries))
        rulings = [e for e in entries if not is_gap(e)]
        gaps = len(entries) - len(rulings)
        if gaps:
            self.log(f"[plan-reviewer r{r}] {gaps} gap(s) need no ruling — "
                     "the writer's fix pass closes them")
        self.state.update(pending_review=r, review_ruled=bool(rulings),
                          phase="adjudicating" if rulings else "fixing")
        self._save_state()
        if rulings:
            self._exit_adjudication(rulings, r)
