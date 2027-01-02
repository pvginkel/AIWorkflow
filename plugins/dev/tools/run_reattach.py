#!/usr/bin/env python3
"""A round that a stop cut short, as the resume takes it up again: the record of it that
state.json keeps in flight, the verdict its session had already written, or else the session
itself, told of the phases that the plan has gained since. The test-fixer of a phase's gate is
never taken up: that gate runs again first.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import over_a_stop
from loop_basics import _read_json
from plan_phases import Phase, parse_plan
from role_verdicts import VERDICTS, _verdict_valid
from run_prompts import REATTACH_ASIDE, REATTACH_GAINED, REATTACH_PROMPT, REATTACH_TREE


class RunReattach:
    """`RunLoop`'s way back into an interrupted round."""

    def _take_reattach(self) -> None:
        """The interrupted round is taken up: the next dispatch puts its own
        record on disk over it, or the ruling on its verdict clears it. One it
        was dispatched ahead of (`behind`) is pending again."""
        self._reattach = (self._reattach or {}).get("behind")

    def _drop_reattach(self) -> None:
        """The interrupted round let go on purpose: nothing takes it up."""
        self._take_reattach()
        self.state["in_flight"] = self._reattach

    def _pending_reattach(self, role: str, phase_id: str | None) -> dict | None:
        """The in-flight record a crashed run left for this role and phase,
        or None."""
        r = self._reattach
        if r and role in VERDICTS and r.get("role") == role \
                and r.get("phase") == phase_id:
            return r
        return None

    def _reattach_round(self, role: str, phase_id: str | None) -> int | None:
        """The round number the interrupted round already banked, or None
        when this dispatch is a fresh round. A resume must not advance a
        counter the crashed round advanced: a second number means the round's
        verdict file is looked for under a name nothing wrote, so finished
        work is re-run (#957)."""
        r = self._pending_reattach(role, phase_id)
        return r.get("round") if r else None

    def _to_finish(self, role: str) -> bool:
        """Whether the run stopped in a round of `role`, one of no phase, that
        a resume can finish: it has a session to go back to, or had written
        its verdict. With neither the round is dispatched afresh when the loop
        gets to it."""
        r = self._pending_reattach(role, None)
        return r is not None and bool(
            r.get("session") or _verdict_valid(
                role, _read_json(Path(r["verdict_path"]))))

    def _finish_interrupted(self) -> bool:
        """A resume's first work on the slice review, the doc phase or
        Acceptance a stop interrupted, before the plan's queue is read: the
        round's session is reattached, or the verdict it had written taken
        (`_to_finish`), and the round ruled on as if nothing had stopped it.
        What the plan gained, over the stop or by that verdict, runs after it,
        and the steps behind it again. Finished over such a phase, the round
        would count as the review, the docs or the test of work its session
        never saw.

        Docs whose writer was over are landed. A doc-writer's round with
        nothing to finish leaves nothing to a phase that runs first
        (`_leave_doc_branch`).

        The answer to a slice review's question is carried out first of all:
        behind a phase that the operator added with it, the driver's own rebase
        would pass for the history they had rewritten, and the cycle that the
        answer closes would take that phase for reviewed.

        True where an acceptance round ended the loop: clean, and no phase left
        to run. It takes the devlock as any round does, and no origin before
        it, since its session's work, a rebase of its own among it, is in those
        trees."""
        rv = self._review_state()
        if isinstance(rv.get("question"), dict):
            self.state["run_phase"] = "review"
            self._save_state()
            self._answer_review_question(rv)
            return False
        docs = (self.state.get("doc_phase") or {}).get("stage")
        if self._to_finish("code-reviewer"):
            self._slice_review()
        elif self._to_finish("doc-writer") or docs == "landing" or (
                docs == "writer" and self._ruled_docs(self.state["doc_phase"])):
            self._doc_phase()
        elif docs == "writer":
            self._leave_doc_branch()
        elif self._to_finish("test-agent"):
            return not self._acceptance() and self._all_out()
        return False

    def _salvage_reattach(self, role: str, phase_id: str | None,
                          verdict_path: Path,
                          label: str) -> tuple[dict, str | None] | None:
        """The verdict the interrupted round had already written, with the
        session that wrote it — or None, leaving the reattach to
        `_resolve_reattach`.

        A send that hangs after the turn is over leaves a finished round
        behind: the work is committed and the verdict is on disk. Dispatching
        anything there is paying twice for one round. The file is only this
        round's when the record names the same path — an interrupted round
        whose dispatch now computes a different name proves nothing about
        what is lying there."""
        r = self._pending_reattach(role, phase_id)
        if r is None:
            return None
        recorded = r.get("verdict_path")
        if not recorded \
                or Path(recorded).resolve() != Path(verdict_path).resolve():
            if recorded:
                self.log(f"{label} the interrupted round wrote {recorded}, "
                         f"not {verdict_path} — nothing to salvage")
            return None
        verdict = _read_json(verdict_path)
        if not _verdict_valid(role, verdict):
            return None
        self._take_reattach()
        self.log(f"{label} the interrupted round had already written "
                 f"{verdict_path.name} — salvaged, no session dispatched")
        return verdict, r.get("session")

    def _resolve_reattach(self, role: str, phase_id: str | None, prompt: str,
                          verdict_path: Path,
                          label: str) -> tuple[str, str | None]:
        """If this spawn matches the session a crashed run left in flight,
        resume that session with a recovery prompt instead of dispatching
        fresh. The record is spent either way — a crash that
        never heard a session id leaves nothing to resume, and this round is
        the one it belonged to."""
        r = self._pending_reattach(role, phase_id)
        if r is None:
            return prompt, None
        self._take_reattach()
        if not r.get("session"):
            return prompt, None
        self.log(f"{label} reattaching to the interrupted session "
                 f"{r['session']}")
        knew = r.get("plan") or self.state.get("known_phases") or ()
        gained = [f"P{p.id} — {p.title}" for p in self._plan_phases()
                  if p.id not in knew]
        aside = over_a_stop.told(r)
        return (REATTACH_PROMPT.format(
                    verdict_path=verdict_path,
                    tree=REATTACH_ASIDE.format(rows=aside) if aside
                    else REATTACH_TREE)
                + (REATTACH_GAINED.format(phases="; ".join(gained))
                   if gained else "")), r["session"]

    def _plan_phases(self) -> list[Phase]:
        """The plan's phases as the file has them now, none where it cannot be
        read: `_load_plan` is what rules on it."""
        try:
            return parse_plan(self.plan_path.read_text())[0]
        except OSError:
            return []

    def _read_test_rounds(self) -> None:
        """The commits of an acceptance round whose verdict a stop kept from
        being read, off that verdict (`_record_commits`): the next round of
        Delivery tells by them whose commit it takes out."""
        for rec in self.state.get("base_dispatches") or ():
            if isinstance(rec, dict) and rec.get("role") == "test-agent" \
                    and "commits" not in rec:
                self._record_commits(rec, _read_json(
                    self.slice_dir
                    / f"test_phase_result_r{rec.get('round')}.json"))

    def _drop_fixer_reattach(self, phase_id: str) -> None:
        """A test-fixer of this phase's gate a crash interrupted is never
        reattached: the resume is one at stage `gate` (`_gate_until_green`),
        which sets the tree's uncommitted work aside and resets it, gates
        again first, and dispatches the round's fixer afresh where the red
        stands, or was measured as the phase's own on the same tree."""
        r = self._reattach
        if r and r.get("role") == "test-fixer" and r.get("phase") == phase_id:
            self.log(f"[P{phase_id}] the interrupted test-fixer (gate-fix "
                     f"round {r.get('round')}) is not reattached — the gate "
                     "runs again first")
            self._drop_reattach()
            if isinstance(r.get("round"), int):
                self._dead_fixer = (phase_id, r["round"])

    def _reattaching(self, phase_id: str) -> bool:
        """Whether this resume reattaches to a session of this phase that a
        crash interrupted — which needs the tree as it left it, so nothing
        resets it."""
        r = self._reattach
        return bool(r and r.get("session") and r.get("phase") == phase_id)
