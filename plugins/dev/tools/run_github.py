#!/usr/bin/env python3
"""A phase whose Target is a GitHub repo: what stands in for a gate where its clone has none, and
the scratch clone itself, reported once and removed at the run's end.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import shutil
from pathlib import Path

import github_target
from close_out_edits import add_note
from close_out_store import ReportError, find_by_headline, live_entries
from gate_commands import ResolvedTarget
from loop_errors import Bailout
from loop_git import scratch_clone_findings


class RunGithub:
    """What `RunLoop` does for a `github:` Target and its clone."""

    def _github_gate_problem(self, target: ResolvedTarget,
                             claimed: bool = False) -> str | None:
        """Why a GitHub target cannot run as planned, None when it can. Its
        clone gates through kc when it carries a manifest; one without has
        no gate at all, and a phase nothing verifies runs only on the
        operator's word — a `## Driver rulings` gate line covering it. A
        plan problem: the dry run lists it, and `_run_phase` refuses the
        phase with it.

        `claimed` is a phase's `Creates:` saying the manifest is still to
        come — the phase's own (`_run_phase`), or a pending one's at or
        before it (the dry run, `manifest_claimer`). The phase will be gated
        by what it writes, so it runs; the gate itself holds it to that
        (`_phase_gate`), where the clone still lacking one is this problem
        again."""
        if claimed or not github_target.is_github(target.name) \
                or target.gate_argv is not None \
                or self._gate_ruling(target) is not None:
            return None
        return (f"Target `{target.name}` is cloned at {target.git_root}, "
                "which has no `.kubecoder/project.yaml` — no deterministic "
                "gate, and no driver ruling waives one. Add a gate ruling for "
                "it under plan.md's `## Driver rulings`: "
                f"`- gate {target.name} — <substitute or none> — <why>`")

    def _refuse_ungated_github(self, phase_id: str, target: ResolvedTarget,
                               claimed: bool = False) -> None:
        """Stop the run on `_github_gate_problem` as the operator's question
        — before the writer, and again at the gate."""
        problem = self._github_gate_problem(target, claimed=claimed)
        if problem:
            raise Bailout(
                "plan_doc", question=True, phase=phase_id,
                details="the plan doc needs a fix only you can make:\n"
                        f"- phase P{phase_id}: {problem}")

    def _report_scratch_clone(self, target: ResolvedTarget) -> None:
        """A GitHub target's clone, entered in the close-out report once per
        clone per run, as an event that describes no problem — the record:
        the driver made (or adopted) it, and removes it at the run's end
        when nothing in it is the run's alone (`_remove_scratch_clones`).
        Nothing is asked of the operator. Marked in state.json once the write is over, so a write an
        operator's edit stopped is the resume's to make."""
        if not github_target.is_github(target.name):
            return
        clone = target.git_root
        key = str(clone)
        reported = self.state.setdefault("scratch_clones_reported", [])
        if key in reported:
            return
        headline = (f"The driver left a scratch clone at {clone} "
                    f"(`Target: {target.name}`)")
        try:
            if find_by_headline(self.slice_dir, "Notable events",
                                headline) is not None:
                self.log(f"close-out already holds: {headline}")
                reported.append(key)
                self._save_state()
                return
        except ReportError as e:
            self.log(f"close-out not searched for the scratch clone ({e})")
        self._report(
            "Notable events", headline,
            f"The driver cloned (or adopted) `{clone}` for `Target: "
            f"{target.name}`; the slice's phases for that repo are branched, "
            "merged and pushed there.\n\n"
            "The run loop removes it at the run's end when its tree is clean "
            "and every commit on its branches is on origin, and says so under "
            "this entry; otherwise it says what it found and leaves it. "
            "Nothing is asked of the operator. A clone left in place is "
            "synced by every later preflight in this environment and adopted "
            "by the next `github:` target naming that repo.",
            consequence="none — the clone is where the run works; left "
                        "behind, it takes disk space and a sync in every "
                        "later preflight.",
            provenance="witnessed — the driver's target resolution")
        reported.append(key)
        self._save_state()

    def _remove_scratch_clones(self) -> None:
        """At the run's end: each scratch clone the run reported
        (`_report_scratch_clone`) is removed when its tree is clean and every
        commit on its branches is on a remote — nothing in it is the run's
        alone — and the clone's event says so; one that is not stays, and the
        event says what was found. Never a failure: the run is done."""
        for key in self.state.get("scratch_clones_reported") or []:
            clone = Path(key)
            if not clone.is_dir():
                continue
            found = scratch_clone_findings(clone)
            if not found:
                try:
                    shutil.rmtree(clone)
                    said = ("Removed by the run loop at the run's end: its tree "
                            "was clean and every commit on its branches was on "
                            "its origin.")
                except OSError as e:
                    said = f"Left in place at the run's end: removing it failed ({e})."
            else:
                said = ("Left in place at the run's end: "
                        + "; ".join(found) + ".")
            self.log(f"scratch clone {clone}: {said}")
            eid = self._scratch_clone_entry(clone)
            if eid is None:
                continue
            try:
                add_note(self.slice_dir, eid, "the run loop", said)
            except ReportError as e:
                self.log(f"close-out note on {eid} not written ({e})")

    def _scratch_clone_entry(self, clone: Path) -> str | None:
        prefix = f"The driver left a scratch clone at {clone} "
        try:
            for eid, headline in live_entries(self.slice_dir, "Notable events"):
                if headline.startswith(prefix):
                    return eid
        except ReportError as e:
            self.log(f"close-out not searched for the scratch clone ({e})")
        return None
