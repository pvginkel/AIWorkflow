#!/usr/bin/env python3
"""The fix phases a slice review funds: the Target each finding goes to, the phase's record, its
section and its writer's prompt, and what the phase refutes.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Sequence
from pathlib import Path

import slice_commits
from close_out_text import _join
from gate_commands import ResolvedTarget
from loop_errors import Bailout
from plan_phases import Phase
from review_funding import (
    ReviewCall,
    counts_blocking,
    raised_line,
    writer_resolves,
    writer_round_line,
)
from run_prompts import EXECUTOR_REVIEW_FIX_PROMPT, REFUTATION_TAG


class RunFixPhases:
    """What `RunLoop` makes of a slice review's funded findings."""

    def _fix_phase(self, phase_id: str) -> dict | None:
        """The record of a fix phase the slice review appended, None for any
        other phase."""
        rv = self.state.get("review")
        fixes = rv.get("fix_phases") if isinstance(rv, dict) else None
        fix = fixes.get(phase_id) if isinstance(fixes, dict) else None
        return fix if isinstance(fix, dict) else None

    @staticmethod
    def _funded_findings(verdict: dict, call: ReviewCall) -> list[dict]:
        """The verdict's findings a fix call funds: those `funded` names, or
        every finding tagged blocking where it names none."""
        listed = verdict.get("findings")
        listed = [f for f in listed if isinstance(f, dict)] \
            if isinstance(listed, list) else []
        if call.funded:
            return [f for f in listed
                    if str(f.get("id") or "").strip() in call.funded]
        return [f for f in listed if counts_blocking(f)]

    def _route(self, verdict: dict, call: ReviewCall,
               subject: list[str]) -> tuple[dict[str, list[str]], list[str]]:
        """Where a fix call's findings go: ({Target: the ids funded there},
        the ids the driver cannot route). A finding goes to the Target it
        names, matched to a reviewed phase's as the plan writes it or as the
        two resolve; where the reviewed phases share one Target, every
        finding goes there, and the ids are left empty where a finding has
        none — the fix phase then resolves every finding tagged blocking.
        A finding with no id has no route among several Targets."""
        if call.course != "fix":
            return {}, []
        targets = self._subject_targets(subject)
        findings = self._funded_findings(verdict, call)
        ids = [str(f.get("id") or "").strip() for f in findings]
        if len(targets) == 1:
            return {targets[0]: ids if all(ids) and ids else []}, []
        routes: dict[str, list[str]] = {}
        unroutable: list[str] = []
        for finding, fid in zip(findings, ids, strict=True):
            target = self._match_target(finding.get("target"), targets)
            if target is None or not fid:
                unroutable.append(fid or "(a finding with no id)")
            else:
                routes.setdefault(target, []).append(fid)
        if not findings:
            unroutable.append("(no finding listed)")
        return routes, unroutable

    def _match_target(self, named, targets: list[str]) -> str | None:
        """The Target of `targets` a finding's `target` names: the same
        text, or the same component in the same repo once both resolve;
        None where it names none of them."""
        if not isinstance(named, str) or not named.strip():
            return None
        text = named.strip().strip("`").strip()
        if text in targets:
            return text
        try:
            mine = self._resolve_target(text)
        except (ValueError, Bailout):
            return None
        for target in targets:
            try:
                theirs = self._resolve_target(target)
            except (ValueError, Bailout):
                continue
            if theirs.name == mine.name and Path(theirs.git_root).resolve() \
                    == Path(mine.git_root).resolve():
                return target
        return None

    def _append_fix_phases(self, rv: dict, n: int, k: int,
                           routes: dict[str, list[str]],
                           broadcast: Sequence[str] = ()) -> None:
        """One fix phase per Target in `routes`, for the ids routed there:
        its record put in state.json first (`fix_phases`), then its section
        appended to the plan (`_append_fix_sections`), so a run killed in
        between appends it on resume. Its id is the number after the
        plan's highest. `broadcast` are ids no Target could be named for,
        funded in every one of them."""
        fresh = self._fresh_phase_ids(len(routes))
        for pid, (target, ids) in zip(fresh, routes.items(), strict=True):
            rv["fix_phases"][pid] = {
                "review": n, "cycle": rv["cycle"], "round": k,
                "target": target, "ids": list(ids),
                "broadcast": list(broadcast), "appended": False}
        self._save_state()
        self._append_fix_sections(rv)

    def _append_fix_sections(self, rv: dict) -> bool:
        """Every fix phase on record and not yet in the plan, appended to it
        (`_append_phases`): True where there was one."""
        fixes = rv.get("fix_phases", {})
        review = next((fix.get("review") for fix in fixes.values()
                       if isinstance(fix, dict) and not fix.get("appended")),
                      None)
        return self._append_phases("fix", f"slice review {review}", fixes,
                                   self._fix_section)

    def _fix_section(self, pid: str, fix: dict, plan_text: str,
                     phases: list[Phase]) -> str:
        """A fix phase's section: its head (`_phase_head`), what it
        resolves, and the skills of the reviewed phases on its Target."""
        target = fix["target"]
        review = f"review/code_review_r{fix['review']}.md"
        named = [*fix["ids"], *(fix.get("broadcast") or [])]
        what = (f"its findings {_join(named)}" if named
                else "its findings tagged blocking")
        lines, skills = self._phase_head(
            pid, f"Resolve slice review {fix['review']}'s findings in {target}",
            target, plan_text, phases)
        lines += ["", f"The driver appended this phase for slice review "
                      f"{fix['review']} (`{review}`): resolve {what} in "
                      f"`{target}`, under the review-fix contract. The next "
                      "slice review verifies them."
                      + raised_line(self._raised_in(fix))]
        if fix.get("broadcast"):
            lines.append(f"{_join(list(fix['broadcast']))} named no Target "
                         "the driver could route, and every fix phase of "
                         "this review carries them: resolve each where its "
                         "work is in this Target, and refute it where none "
                         "of it is.")
        if skills:
            lines.append("The phases it fixes name "
                         + ", ".join(f"`{s}`" for s in skills) + ".")
        return "\n".join(lines) + "\n"

    def _raised_in(self, fix: dict) -> list[str]:
        """The findings a fix phase resolves that the driver counted as
        tagged blocking: those of its ids, or every one of its review's
        where it names none."""
        ids = [*(fix.get("ids") or []), *(fix.get("broadcast") or [])]
        return [i for i in self._raised_ids(fix.get("review"))
                if not ids or i in ids]

    def _review_fix_prompt(self, phase_id: str, fix: dict,
                           target: ResolvedTarget, branch: str, where: str,
                           gate_hint: str, verdict_path: Path) -> str:
        """A fix phase's writer prompt: what it resolves (`writer_resolves`)
        and the cap it runs under (`writer_round_line`)."""
        ids = list(fix.get("ids") or []) + list(fix.get("broadcast") or [])
        return EXECUTOR_REVIEW_FIX_PROMPT.format(
            phase_id=phase_id, slice_name=self.slice_name,
            review=fix.get("review"), target=fix.get("target"),
            round_line=writer_round_line(int(fix.get("round") or 1)),
            resolves=writer_resolves(ids),
            raised_line=raised_line(self._raised_in(fix)),
            plan_path=self.plan_path,
            branch=branch, where=where,
            review_path=self.review_dir / f"code_review_r{fix.get('review')}.md",
            gate_hint=gate_hint, verdict_path=verdict_path,
            pointers=self._pointers(target, phase_id))

    def _handle_refutations(self, phase_id: str, fix: dict,
                            verdict: dict) -> None:
        """The refuted-verdict path: a finding the fix phase could not make
        fail is put on its record (`refuted`), appended to the review file,
        where the next review reads it, and entered in the close-out report
        with its refutation evidence."""
        entries = verdict.get("refuted")
        if not isinstance(entries, list) or not entries:
            return
        n = fix.get("review")
        review_path = self.review_dir / f"code_review_r{n}.md"
        ids: list[str] = []
        lines = []
        for e in entries:
            fid = str(e.get("id", "?")) if isinstance(e, dict) else str(e)
            evidence = str(e.get("evidence", "")) if isinstance(e, dict) \
                else ""
            ids.append(fid)
            lines.append(f"- {fid}: {evidence}" if evidence else f"- {fid}")
            claim = self._finding_summary(n, fid)
            self._report(
                "Notable events",
                f"Fix phase P{phase_id} refuted {fid} of slice review {n}",
                ("The fix phase witnessed the claimed failure of the "
                 f"reviewer's finding {fid}"
                 + (f' — "{claim}" —' if claim else "")
                 + " and could not make it fail: no code changed for it, "
                 "and the finding funds no further work. The writer's "
                 "evidence: " + (evidence or "(none given)")
                 + f"\n\nThe full finding and the refutation record are in "
                 f"{review_path}."),
                consequence="none the loop acts on — the finding funds no "
                            "further work and no code changed for it; "
                            "recorded so the reviewer's claim is not "
                            "re-filed as open.",
                provenance=f"witnessed — code-writer P{phase_id}, the fix "
                           f"phase after slice review {n}; the review "
                           "verdict's findings list in state.json")
        fix["refuted"] = list(dict.fromkeys(ids))
        self._save_state()
        if review_path.exists():
            review_path.write_text(
                review_path.read_text() + REFUTATION_TAG.format(
                    phase_id=phase_id, review=n, entries="\n".join(lines)))
        self.log(f"[P{phase_id}] the fix phase refuted {len(ids)} "
                 f"finding(s): {', '.join(ids)}")

    def _refutation_settles(self, rv: dict, subject: list[str]) -> bool:
        """True, the cycle closed, where every unread phase is a fix phase
        of the open cycle that changed nothing in its Target and refuted
        every finding it was funded for: a review of an unchanged tree would
        be relitigation by construction. A fix phase funded for every
        finding tagged blocking — no ids — settles only with the review's
        findings on record to compare."""
        if rv["round"] < 1:
            return False
        for pid in subject:
            fix = self._fix_phase(pid)
            if fix is None or fix.get("cycle") != rv["cycle"]:
                return False
            refuted = set(fix.get("refuted") or [])
            funded = set(fix.get("ids") or []) | set(fix.get("broadcast")
                                                     or [])
            if not funded:
                funded = self._blocking_ids(fix.get("review"))
            if not refuted or not funded or not funded <= refuted:
                return False
            if not self._landed_empty(pid):
                return False
        self.log("every finding the fix phases " + ", ".join(
            f"P{pid}" for pid in subject) + " were funded for was refuted "
            "with no code change — the review cycle is settled")
        rv["reviewed"] = list(dict.fromkeys([*rv["reviewed"], *subject]))
        self._close_cycle(rv)
        return True

    def _blocking_ids(self, n) -> set[str]:
        """The ids of slice review `n`'s findings tagged blocking, and of
        those the driver counted as it, from its history row; empty where
        one has none or the row is missing."""
        ids = {str(f.get("id") or "").strip()
               for f in (self._review_row(n) or {}).get("findings") or []
               if isinstance(f, dict)
               and str(f.get("impact") or "").lower() == "blocking"}
        return set() if "" in ids else ids | set(self._raised_ids(n))

    def _landed_empty(self, pid: str) -> bool:
        """Whether phase `pid` changed nothing: a range on record whose
        trees are the same, the bookkeeping held out, and no commit outside
        its Target that changed anything but that. No range on record
        is not empty — the flag is raised only on evidence."""
        landed = self.state["phases"].get(pid, {}).get("landed")
        return bool(isinstance(landed, dict) and landed.get("head")) and all(
            not self.git("diff", "--stat", f"{at.base}..{at.head}",
                         *(["--", *spec] if (
                             spec := self._bookkeeping_pathspec(at.root))
                           else []), root=at.root, check=False)
            for at in slice_commits.made(self, [pid]))

    def _finding_summary(self, n, fid: str) -> str | None:
        """The one-line summary slice review `n` reported for finding `fid`,
        from the history row that persisted its `findings` list."""
        for row in reversed(self.state.get("history", [])):
            if (row.get("phase") is None and row.get("round") == n
                    and row.get("role") == "code-reviewer"):
                for f in row.get("findings") or []:
                    if isinstance(f, dict) and str(f.get("id")) == fid:
                        return str(f.get("summary") or "") or None
                return None
        return None

    @staticmethod
    def _funded_ids(rv: dict, n: int) -> tuple[str, ...]:
        """The ids the fix phases after slice review `n` were funded for, as
        the review's `funded` record holds them; empty where they were
        funded for every finding tagged blocking, or where the record is
        another review's."""
        funded = rv.get("funded")
        if not isinstance(funded, dict) or funded.get("review") != n:
            return ()
        ids = funded.get("ids")
        return tuple(str(i) for i in ids) if isinstance(ids, list) else ()

    def _fund(self, rv: dict, n: int, outcome, funded: Sequence[str],
              unfunded: Sequence[dict], why: str) -> None:
        """Fix phases funded after slice review `n`, on the review's record
        before they are appended: the ids they are funded for (`funded`,
        for the delta review that follows), and the review's findings they
        were not, which the close-out report receives when the cycle closes
        (`_close_cycle`). Saved with the phases (`_append_fix_phases`): a kill
        between the two would have the review over and nothing funded."""
        rv["funded"] = {"review": n, "ids": list(funded)}
        if unfunded:
            rv["unfunded"] = [u for u in rv.get("unfunded") or []
                              if isinstance(u, dict) and u.get("review") != n]
            rv["unfunded"].append({"review": n, "outcome": outcome,
                                   "findings": list(unfunded), "why": why})
