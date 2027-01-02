#!/usr/bin/env python3
"""The test-fixer on a red phase gate: its dispatch, its hand-back held against what it
committed, which the full test run's fixer is held to as well, and the lines on it in the
code-writer's fix round.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import textwrap
from pathlib import Path

import put_aside
import red_run
from driver_config import GATE_FIX_CAP
from gate_commands import ResolvedTarget, _ticked
from loop_basics import _clip
from loop_errors import Bailout
from plan_phases import Phase, phase_section_text
from red_measurement import measurement_told, rerun_list_line
from role_verdicts import handover_text
from run_prompts import GATE_COPIED_LINE, GATE_FIXER_LINE, GATE_FIXER_PROMPT


class RunGateFixer:
    """`RunLoop`'s test-fixer on a red gate."""

    def _gate_fixer(self, phase: Phase, ps: dict, outputs: Path,
                    target: ResolvedTarget, merge_base: str, branch: str,
                    where: str, r: int, m: dict) -> dict:
        """The test-fixer on gate-fix round `r`'s red, in the phase's tree on
        its branch (GATE_FIXER_PROMPT): what it handed back, checked against
        what it committed (`_check_fixer`), on the round's measurement as
        its `fixer` — `outcome` as answered, `as` as the driver takes it,
        `summary`, `verdict`, `head_before`, `taken_back`. Its history row is
        role `test-fixer`, the phase and the round, which the run records and
        the labeller read, and carries `head_before`, and `as` and `taken_back` where
        they apply. Its commits are checked onto the branch's record as an
        executor round's are (`_assert_record_still_on`)."""
        phase_id = phase.id
        work = target.work_root
        verdict_path = outputs / f"gate_fixer_result_r{r}.json"
        head_before = self.git("rev-parse", "HEAD", root=work)
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            plan_text = ""
        section = (phase_section_text(plan_text, phase_id)
                   or f"### P{phase_id} — {phase.title}")
        secrets = self._review_secrets(
            phase.never_print or [], outputs, r, work,
            [(merge_base, head_before)], phase_id).strip("\n")
        services = self._unrun_services_hint(target)
        services = ("\n- " + services.removeprefix(". ") + "."
                    if services else "")
        copied = self._copied_line(m)
        prompt = GATE_FIXER_PROMPT.format(
            phase_id=phase_id, slice_name=self.slice_name, branch=branch,
            round=r, cap=GATE_FIX_CAP,
            services=services, copied="\n- " + copied if copied else "",
            where=where, plan_path=self.plan_path,
            red_cmds=_ticked(m["red"]),
            gate_log=m["logs"].get("gate") or "(no log)",
            measurement=measurement_told(m),
            listing=rerun_list_line(m.get("lists") or {}, target.gate_cwd),
            phase_text=textwrap.indent(section, "  "),
            handover=textwrap.indent(handover_text(ps.get("handovers")),
                                     "  "),
            merge_base=merge_base,
            measured_base=self._red_base(phase_id, target, merge_base),
            before=("the phase's work" if red_run.phase(self.state, phase_id)
                    is None else "the slice"),
            secrets=("\n" + textwrap.indent(secrets, "  ") if secrets
                     else ""),
            philosophy_line=self._philosophy_line(), root=work,
            verdict_path=verdict_path)
        self.log(f"[P{phase_id}] gate-fix round {r}: the test-fixer takes the "
                 "red first")
        verdict, session = self._spawn(
            "test-fixer", prompt, work, verdict_path, phase_id, r,
            agent="test-fixer", display="test-fixer")
        fixer = self._check_fixer(phase_id, work, branch, head_before,
                                  verdict, session, verdict_path)
        m["fixer"] = fixer
        if fixer["as"] == "clean":      # what ends no clearing note (owed.py)
            ps.setdefault("mended", []).extend(self.git(
                "rev-list", "--reverse", f"{head_before}..HEAD",
                root=work).split())
        self._mark_fixer_row(phase_id, r, fixer)
        self._save_state()
        self._assert_record_still_on(phase_id, ps, target.git_root, branch)
        self.log(f"[P{phase_id}] the test-fixer → `{fixer['as']}`"
                 + (f" (it answered `{fixer['outcome']}`)"
                    if fixer["as"] != fixer["outcome"] else "")
                 + (": the gate runs again on its commit"
                    if fixer["as"] == "clean" else
                    ": the red goes to the executor's fix round"
                    if fixer["as"] == "issues" else ""))
        return fixer

    def _fixer_row(self, phase_id: str | None, r: int) -> dict | None:
        """The test-fixer's last history row of round `r`, of phase
        `phase_id`'s gate, or of the sweep where that is None."""
        return next((h for h in reversed(self.state.get("history") or [])
                     if (h.get("role"), h.get("phase"), h.get("round"))
                     == ("test-fixer", phase_id, r)), None)

    def _mark_fixer_row(self, phase_id: str | None, r: int,
                        fixer: dict) -> None:
        """What `_check_fixer` made of round `r` on its history row:
        `head_before`, and `as` and `taken_back` where they apply. The
        caller saves; a round that timed out has no row."""
        row = self._fixer_row(phase_id, r)
        if row is None:
            return
        row["head_before"] = fixer["head_before"]
        if fixer["as"] != fixer["outcome"]:
            row["as"] = fixer["as"]
        if fixer["taken_back"]:
            row["taken_back"] = fixer["taken_back"]

    def _check_fixer(self, phase_id: str | None, work: Path, branch: str,
                     head_before: str, verdict: dict, session: str | None,
                     verdict_path: Path) -> dict:
        """What the test-fixer handed back, held against what it committed
        since `head_before` — two of the trial's fixers handed back
        unsettled and kept their commits. `branch` is the phase's, or, on a
        sweep's red (`phase_id` None), the base the sweep ran on. A tree left
        off it is checked back out, and a
        `clean` there is `issues`. A `clean` with a dirty tree takes the
        commit nudge (`_ensure_committed`), and so does a round with no
        valid verdict, whose verdict the nudge may salvage; a tree still
        dirty after it, or no verdict still, is `issues` and never a bail, so
        the executor round, or the red phase, still gets its turn. A `clean` that
        committed nothing is `issues`: a re-run to green is no fix. Whatever
        is not `clean` leaves no commit and no edit: the branch goes back to
        `head_before`, through put_aside.py. Somebody can have worked there
        beside it, so what was uncommitted has a copy, and a commit its
        verdict does not list a branch; the `summary` opens with where they
        are, for whatever reports the round."""
        label = (f"[P{phase_id}] [test-fixer]" if phase_id
                 else "[test-fixer]")
        whose = ("the phase's branch" if phase_id
                 else "the branch the full test run was on")
        answered = verdict.get("outcome") or "blocked"
        outcome, why = answered, None
        aside: list[dict | None] = []
        on = self.git("rev-parse", "--abbrev-ref", "HEAD", root=work,
                      check=False)
        if on != branch:
            aside += [put_aside.tree(self, "test-fixer", work),
                      put_aside.head(self, "test-fixer", work)]
            self.git("checkout", branch, root=work)
            self.log(f"{label} it left {work} on {on or '?'}, not {branch} — "
                     f"{branch} checked back out")
            if outcome == "clean":
                outcome, why = "issues", (f"it answered clean and left {work} "
                                          f"on {on or '?'}, not {branch} — a "
                                          f"fix off {whose} is none")
        if outcome == "clean" or verdict.get("_protocol_failure"):
            try:
                salvaged = self._ensure_committed(
                    phase_id, "test-fixer", session, work, verdict,
                    verdict_path) or verdict
            except Bailout:
                outcome, why = "issues", (f"it left uncommitted changes in "
                                          f"{work} after a commit nudge")
            else:
                if verdict.get("_protocol_failure") \
                        and not salvaged.get("_protocol_failure"):
                    verdict = salvaged
                    answered = outcome = verdict.get("outcome") or "blocked"
        summary = verdict.get("summary") or ""
        if verdict.get("_protocol_failure"):
            outcome, why = "issues", f"it handed back no valid verdict: {summary}"
        head = self.git("rev-parse", "HEAD", root=work)
        if outcome == "clean" and head == head_before:
            outcome, why = "issues", ("it answered clean and committed nothing "
                                      "— a re-run to green is no fix")
        if why:
            summary = why
            self.log(f"{label} its `{answered}` is taken as `issues`: {why}")
        taken = 0
        if outcome != "clean":
            if head != head_before:
                count = self.git("rev-list", "--count", f"{head_before}..HEAD",
                                 root=work, check=False)
                taken = int(count) if count.isdigit() else 0
            aside += put_aside.back(self, "test-fixer", work, head_before,
                                    self._listed(verdict))
            if taken:
                self.log(f"{label} the test-fixer answered `{answered}` and "
                         f"left {taken} commit(s) — taken back: a hand-back "
                         "that is not clean leaves no commit"
                         # off the base itself, so the log keeps the way back
                         + ("" if phase_id else f" (their tip was {head})"))
            summary = " ".join(filter(None, (
                put_aside.said(filter(None, aside)), summary)))
        return {"verdict": str(verdict_path), "outcome": answered,
                "as": outcome, "summary": summary, "head_before": head_before,
                "taken_back": taken}

    def _listed(self, verdict: dict | None) -> set[str]:
        """The shas of the commits that a round's `verdict` lists as its
        own."""
        listed = verdict.get("commits") if isinstance(verdict, dict) else None
        return {found[2] for entry in (listed if isinstance(listed, list)
                                       else ())
                if not isinstance(found := self._reported_commit(entry), str)}

    @staticmethod
    def _fixer_line(m: dict | None) -> str:
        """GATE_FIXER_LINE over a measurement's fixer, empty where none ran."""
        fixer = (m or {}).get("fixer")
        if not isinstance(fixer, dict):
            return ""
        summary = _clip(fixer.get("summary") or "", 600).rstrip(". ") \
            or "(no summary)"
        return GATE_FIXER_LINE.format(summary=summary,
                                      verdict=fixer.get("verdict") or "?")

    @staticmethod
    def _copied_line(m: dict | None) -> str:
        """GATE_COPIED_LINE over a measurement's `copied`, empty where it
        copied nothing — or records none, measured by an older plugin."""
        copied = (m or {}).get("copied")
        if not isinstance(copied, list) or not copied:
            return ""
        return GATE_COPIED_LINE.format(paths=", ".join(map(str, copied)))
