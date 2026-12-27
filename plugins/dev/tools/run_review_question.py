#!/usr/bin/env python3
"""A slice review's findings that no fix phase takes: those the slice goes on with, on record in
the close-out report, and the question to the operator with each answer to it.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import contextlib
from collections.abc import Sequence
from pathlib import Path

import history_rewrite
import slice_commits
from close_out_text import _join
from loop_errors import Bailout
from review_funding import REVIEW_BAR, UNRESOLVED_CONSEQUENCE, ReviewCall
from run_prompts import REVIEW_QUESTION_TAG
from run_questions import review_question_ask


class RunReviewQuestion:
    """What `RunLoop` asks, and records, of a slice review's findings."""

    @staticmethod
    def _rule_provenance(n: int, k: int | None) -> str:
        return (f"witnessed — the driver's review rule, slice review {n}"
                + (f" (round {k} of its cycle)" if k else "")
                + "; the review verdict's findings list in state.json")

    def _report_unresolved(self, n: int, outcome, findings: Sequence[dict],
                           why: str, provenance: str) -> None:
        """The close-out report's record of slice review `n`'s findings the
        slice goes on with unresolved: the rule's sentence (`why`), the
        findings as the reviewer tagged them, the review file."""
        review_path = self.review_dir / f"code_review_r{n}.md"
        listing = "\n".join(
            f"- {f.get('id', '?')} [{f.get('severity', '?')}/"
            f"{f.get('impact', '?')}]"
            + (f" in {f['target']}" if isinstance(f.get("target"), str)
               and f["target"] else "")
            + f": {f.get('summary', '')}"
            for f in findings if isinstance(f, dict))
        self._report(
            "Notable events",
            f"The slice goes on with slice review {n}'s findings unresolved",
            (f"Slice review {n} reported `{outcome}`. {why}"
             + (f"\n\nThe unresolved findings, as the reviewer tagged "
                f"them:\n{listing}" if listing else "")
             + f"\n\nThe full review is {review_path}."),
            consequence=UNRESOLVED_CONSEQUENCE, provenance=provenance)

    def _proceed_ruled(self, rv: dict, n: int, k: int, verdict: dict,
                       call: ReviewCall) -> bool:
        """Where slice review `n` would ask the operator: True, the cycle
        closed with its findings recorded, when a `proceed` ruling for it
        stands in the plan (`_review_ruling`) — the answer the run-slice
        session writes, or one written before the review ran — and False
        otherwise."""
        ruling = self._review_ruling("proceed", n)
        if ruling is None:
            return False
        listed = verdict.get("findings")
        self._report_unresolved(
            n, verdict.get("outcome"),
            listed if isinstance(listed, list) else [],
            f"{call.why} The operator ruled that the slice goes on with the "
            f"findings: `{ruling.text}` under plan.md's `## Driver rulings`.",
            f"witnessed — plan.md's `## Driver rulings`: `{ruling.text}`, "
            f"slice review {n} (round {k} of its cycle)")
        self._close_cycle(rv)
        self.log(f"slice review {n} goes on with its findings, as "
                 f"`{ruling.text}` rules")
        return True

    def _ask_review(self, rv: dict, n: int, k: int, verdict: dict,
                    call: ReviewCall, subject: list[str]) -> None:
        """Stop the run with the operator question slice review `n` calls
        for (exit 4): the rule's sentence and the findings it names, the
        review attached, and the courses — fix once more, go on, stop the
        slice, and after a `critical` take it out of the history. The review
        and its call stay on record (`question`), so the resume acts on the
        answer without reviewing again (`_answer_review_question`). They are
        saved with the bail's own record (`_bail`): a run killed before that
        asked nobody."""
        listed = verdict.get("findings")
        rv["question"] = {
            "review": n, "round": k, "outcome": verdict.get("outcome"),
            "findings": listed if isinstance(listed, list) else [],
            "asked": [str(f.get("id") or "").strip() for f in call.asked],
            "unfunded": list(call.unfunded), "why": call.why,
            "subject": list(subject), "heads": history_rewrite.heads(self)}
        review = self.review_dir / f"code_review_r{n}.md"
        rel = review.relative_to(self.slice_dir).as_posix()
        attached = review.exists()
        named = "".join(f"\n- {f.get('id', '?')}: {f.get('summary', '')}"
                        for f in call.asked)
        self.log(f"slice review {n} goes to the operator: {call.why}")
        raise Bailout(
            "review_question", question=True, details=call.why + named,
            asks=[review_question_ask(
                n, k, call, rel, attached,
                critical=verdict.get("outcome") == "critical")],
            attach=[rel] if attached else [])

    def _rewrite_ruled(self, n: int, asked: dict) -> tuple[str, ...]:
        """The findings of slice review `n` that the operator had taken out of
        the commits that carried them, by the `rewrite` ruling the run-slice
        session wrote; empty with none. The driver's record of the slice's
        commits follows the rewrite first (`history_rewrite.follow`), and the
        close-out report says what was done. A ruling over a history nobody
        rewrote stops the run: what the finding names would go out."""
        ruling = self._review_ruling("rewrite", n)
        if ruling is None:
            return ()
        known = {str(f.get("id") or "").strip(): f
                 for f in asked.get("findings") or () if isinstance(f, dict)}
        was = asked.get("heads") or {}
        done = {root.resolve() for root in history_rewrite.happened(self, was)}
        for fid in ruling.findings:
            if fid not in known:
                raise Bailout("blocked", details=(
                    f"plan.md's `{ruling.text}` names {fid}, which slice review "
                    f"{n} did not find ({_join(sorted(filter(None, known)))}). "
                    "Put the ids right, then resume."))
            where = self._finding_repos(known[fid], asked, was)
            if done.isdisjoint(root.resolve() for root in where):
                raise Bailout("blocked", details=(
                    f"plan.md's `{ruling.text}` says that {fid} of slice review "
                    f"{n} was taken out of the history, and the base of "
                    f"{_join([root.name for root in where])} still holds what "
                    "that review read: a rebase alone changes no commit. Take "
                    "it out of the commit that has it, or take the ruling out "
                    "of the plan, then resume."))
        history_rewrite.follow(self, was)
        ids = _join(list(ruling.findings))
        if not asked.get("told"):       # a kill can fall before the answer ends
            self._report(
                "Notable events",
                f"Slice review {n}'s {ids} was taken out of the history",
                f"The operator ruled it, as `{ruling.text}` under plan.md's "
                "`## Driver rulings` says, and the commits that had it were "
                "rewritten by hand before anything of them was pushed.\n\n"
                f"The review is {self.review_dir / f'code_review_r{n}.md'}.",
                consequence="none — the commits that go out are the rewritten "
                            "ones, gated and checked before the push as any.",
                provenance="witnessed — a base of the slice's no longer holds the "
                           f"commit it stood at when review {n} asked")
            asked["told"] = True
            self._save_state()
        self.log(f"slice review {n}: {ids} taken out of the history, as "
                 f"`{ruling.text}` rules")
        return ruling.findings

    def _finding_repos(self, finding: dict, asked: dict, was: dict
                       ) -> list[Path]:
        """The repos whose history can hold what a review's `finding` names:
        its Target's, and any that the phases under review committed in outside
        their Targets, which no finding can name. Every one where it has no
        Target that resolves."""
        every = [Path(key) for key in was]
        try:
            root = Path(self._resolve_target(str(finding["target"])).git_root)
        except (KeyError, ValueError, Bailout):
            return every
        subject = asked.get("subject") or ()
        outside = {at.root.resolve() for at in slice_commits.made(
            self, subject)}
        ranged, unranged = self._landed()
        homes = [at["root"] for pid, at in ranged if pid in subject]
        for pid in unranged:
            # its range is off the record after a rewrite: its Target's
            if pid in subject:
                with contextlib.suppress(ValueError, Bailout):
                    homes.append(self._resolve_target(str(
                        self.state["phases"][pid].get("target"))).git_root)
        landed = {Path(home).resolve() for home in homes}
        return [at for at in every if at.resolve() == root.resolve()
                or at.resolve() in outside - landed] or every

    def _answer_review_question(self, rv: dict) -> bool:
        """The operator's answer to the review question the run stopped on
        (`_ask_review`), acted on without reviewing again. A `rewrite` ruling
        is looked at first (`_rewrite_ruled`), whatever stands beside it: what
        it names is out of the history, and one that names every finding asked
        about closes the cycle. A `proceed` one closes it with the other
        findings recorded (`_proceed_ruled`): False, the slice goes on. Else the
        answer is one further fix round for the rest: the review file tagged
        with the question, fix phases appended for the findings the question
        named — every finding tagged blocking where it named none — and True:
        the loop runs them, and the cycle's next round reviews them."""
        asked = rv["question"]
        n, k = asked.get("review"), asked.get("round")
        if not isinstance(n, int) or not isinstance(k, int):
            raise Bailout("blocked", details="state.json's review question "
                          "names no review — clear `review.question` and "
                          "resume to review again")
        verdict = {"outcome": asked.get("outcome"),
                   "findings": asked.get("findings")}
        call = ReviewCall("ask", unfunded=tuple(asked.get("unfunded") or ()),
                          why=str(asked.get("why") or ""))
        funded = tuple(i for i in asked.get("asked") or () if i)
        taken = self._rewrite_ruled(n, asked)
        if taken:
            funded = tuple(i for i in funded if i not in taken)
            verdict["findings"] = [
                f for f in verdict["findings"] or () if not isinstance(f, dict)
                or str(f.get("id") or "").strip() not in taken]
        if verdict["findings"] and self._proceed_ruled(rv, n, k, verdict, call):
            return False
        if taken and not funded:
            self._close_cycle(rv)
            return False
        fix_call = ReviewCall("fix", funded=funded)
        subject = [pid for pid in asked.get("subject") or ()
                   if pid in self.state["phases"]]
        routes, unroutable = self._route(verdict, fix_call, subject)
        broadcast: list[str] = []
        if unroutable:
            broadcast = [i for i in unroutable if not i.startswith("(")]
            for target in self._subject_targets(subject):
                routes.setdefault(target, [])
        self._fund(rv, n, verdict["outcome"], funded, call.unfunded, (
            f"The operator funded one further fix round after slice review "
            f"{n} for {_join(list(funded))} alone, and these findings do not "
            f"clear the bar: {REVIEW_BAR}.") if funded else "")
        review_path = self.review_dir / f"code_review_r{n}.md"
        if review_path.exists():
            review_path.write_text(review_path.read_text()
                                   + REVIEW_QUESTION_TAG.format(
                                       review=n, why=call.why))
        rv["question"] = None
        self.log(f"the operator funded one further fix round after slice "
                 f"review {n}; appending its fix phases")
        # the review after them opens with the resume's own why — it
        # follows the operator's answer — not the findings'
        self._append_fix_phases(rv, n, k, routes, broadcast)
        return True
