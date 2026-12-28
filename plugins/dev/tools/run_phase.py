#!/usr/bin/env python3
"""A phase from its branch to its merge: the plan worked front to back, and one phase of it
taken through its branch, the code-writer's round, the gate, the merge and the stamp. What
each of these does stands in a module of its own.

The target repo is fetched first, since an unfetched clone dates an agent's read of
`origin/<base>` to the day it was cloned, and a base with no commits of its own is
fast-forwarded. A red gate is measured, then goes to the test-fixer, and where that hands it
back to a fresh writer's fix round, capped. Only the driver merges, and only it stamps.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from functools import partial
from pathlib import Path

import delivery_repos
import loop_basics
import over_a_stop
import pilot_steps
import put_aside
import red_run
import slice_commits
from gate_commands import ResolvedTarget
from loop_errors import Bailout
from plan_phases import Phase
from run_prompts import EXECUTOR_PROMPT, set_aside_line


class RunPhase:
    """The road of `RunLoop`'s phases."""

    def _run_phases(self) -> None:
        """Work the plan front to back until no unfinished phase remains.
        The plan is re-parsed every iteration — phases appended mid-run are
        picked up in document order."""
        self.state["run_phase"] = "phases"
        self._save_state()
        while True:
            phases = self._load_plan()
            pending = next((p for p in phases if not p.done), None)
            if pending is None:
                return
            self._halt_point(f"before P{pending.id}")
            self._run_phase(pending)

    def _run_phase(self, phase: Phase) -> None:
        phase_id = phase.id
        ps = self._phase_state(phase_id)
        if ps.get("stage") == "review":
            self._merge_at_gate(phase_id, ps)
        target = self._resolve_target(phase.target, creates=phase.creates)
        self._report_scratch_clone(target)
        self._refuse_ungated_github(phase_id, target,
                                    claimed=bool(phase.creates))
        root = target.git_root
        outputs = self.slice_dir / "phases" / f"P{phase_id}"
        outputs.mkdir(parents=True, exist_ok=True)
        branch = f"phase/{self.slice_num}-P{phase_id}"
        base = self._base_branch(root)
        if ps["status"] != "in_progress" \
                or self._current_branch(root) != branch:
            over_a_stop.clear(self, [root])

        self.log(f"[P{phase_id}] start (target={target.name}, "
                 f"branch={branch}, root={root})")
        self._fetch_for_phase(phase_id, root)
        self._merge_bases.pop(phase_id, None)
        self._drop_fixer_reattach(phase_id)

        # Branch setup (fresh or resume) — over a branch reconciled against
        # what the record says is committed on it.
        existing = self.git("branch", "--list", branch, root=root)
        if self._reconcile_branch(phase_id, ps, root, base, branch, existing):
            return
        fresh = ps["status"] == "pending" or not existing
        taken = None
        if fresh:
            taken = self._sync_base(phase_id, root, base)
        origin_line = self._origin_ahead_line(phase, root, base)
        target = self._check_out_phase(phase_id, ps, target, base, branch,
                                       existing, fresh)
        if fresh:
            self._open_phase_record(phase, ps, branch, taken)
        self._save_state()
        origin_line = self._origin_taken_line(ps) + origin_line
        where = self._executor_where(target)
        spawn_executor = partial(self._spawn_executor, phase, ps, outputs,
                                 target, branch, origin_line)

        # ---- executor stage ----
        if ps["stage"] == "executor":
            self._write_phase(phase, target, base, branch, where,
                              spawn_executor)
            ps["stage"] = "gate"
            self._save_state()

        if not fresh:           # a stop fell between a round and its record
            self._keep_outside(phase_id, ps, outputs, target, branch)

        # ---- gate + executor-fix loop ----
        if ps["stage"] == "gate":
            self._gate_until_green(phase, ps, outputs, target, base, branch,
                                   where, spawn_executor)
            ps["stage"] = "merging"
            self._save_state()

        # ---- merge + stamp ----
        if ps["stage"] == "merging":
            self._land_phase(phase_id, ps, outputs, target, base, branch)
            self._close_phase(phase_id, ps, root, base)

    def _fetch_for_phase(self, phase_id: str, root: Path) -> None:
        """Origin fetched at a phase's start."""
        try:
            self._fetch_origin(root)
        except Bailout as e:
            # No network is no reason to stop a phase: it goes on from the
            # refs the last fetch left, which only take less of origin.
            self.log(f"[P{phase_id}] origin not fetched in {root.name}, the "
                     "phase goes on from the refs it has — "
                     + " ".join(e.details.split())[:300])

    def _check_out_phase(self, phase_id: str, ps: dict,
                         target: ResolvedTarget, base: str, branch: str,
                         existing: str, fresh: bool) -> ResolvedTarget:
        """The phase's branch checked out, cut from the base where the phase
        starts `fresh`, and the target as the phase works it from there."""
        root = target.git_root
        if self._works_in_worktree(root):
            # A shared checkout never leaves its base: the phase works in a
            # linked worktree of its own, on its branch, and every working-
            # tree read and write from here on goes there.
            return target.in_worktree(self._ensure_worktree(
                phase_id, ps, root, base, branch, existing))
        if fresh:
            if existing:
                self.git("checkout", base, root=root)
                self.git("branch", "-D", branch, root=root)
            self.git("checkout", "-b", branch, base, root=root)
        else:
            self.git("checkout", branch, root=root)
            if self._reattaching(phase_id):
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']} "
                         "(worktree preserved for reattach)")
            else:
                self._set_aside(phase_id, ps, root)
                self._reset_tracked(root)
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']}")
        return target

    def _open_phase_record(self, phase: Phase, ps: dict, branch: str,
                           taken: dict | None) -> None:
        """The record of a phase that starts fresh, `taken` being what its
        start took of origin into the base (`_sync_base`)."""
        ps.update(status="in_progress", stage="executor", branch=branch,
                  target=phase.target)
        # origin taken into the base at this start rides every writer
        # round of the phase, a resume's too
        if taken:
            ps["origin_taken"] = taken
        else:
            ps.pop("origin_taken", None)
        # What the phase's review set held before the phase did anything:
        # the slice review reads the pairs, and the lines naming more
        # than one commit, the phase adds or changes.
        if phase.review is None:
            ps["review_set_start"] = None
            ps["review_set_ambiguous_start"] = None
        else:
            pairs, ambiguous = self._review_set_now(phase) or ([], [])
            ps["review_set_start"] = [list(pair) for pair in pairs]
            ps["review_set_ambiguous_start"] = [
                [clone, list(shas)] for clone, shas in ambiguous]

    def _spawn_executor(self, phase: Phase, ps: dict, outputs: Path,
                        target: ResolvedTarget, branch: str, origin_line: str,
                        build_prompt, kind: str) -> dict:
        """One code-writer round of the phase; its verdict.

        build_prompt(verdict_path) → prompt, to which the phase digest
        is appended; `kind` is the round's on its history row — `first`
        (a phase's opening prompt), `review-fix` (the opening prompt of
        a fix phase the slice review appended), `red-fix` (of a red
        phase, red_run.py) or `gate-fix`. Every
        round is a fresh session — fix rounds read their inputs from the
        digest, the plan and the durable outputs dir, never from the
        prior round's context. A round a crash interrupted keeps its
        number: the in-flight record banked it. What a resume set aside
        rides the first round after it, and is dropped from the state
        only once that round's session returns: a run that dies
        mid-dispatch hands it to the next one. A `done` round's handover
        is kept on the phase for the test-fixer (`_keep_handover`), and
        the tests it names for a gate that selects
        (`_keep_named_tests`)."""
        phase_id, work = phase.id, target.work_root
        pending = self._reattach_round("code-writer", phase_id)
        if pending is None:
            ps["executor_rounds"] += 1
        r = ps["executor_rounds"] if pending is None else pending
        self._save_state()
        # The driver's gate after the round is the round's step too.
        self._progress_start(
            "code", r, f"P{phase_id} · "
            + (self._plain_title(phase) if r == 1 else f"code {r}"),
            phase_id, track=f"P{phase_id}")
        verdict_path = outputs / f"executor_result_r{r}.json"
        prompt = (build_prompt(verdict_path) + "\n"
                  + self._phase_digest(phase_id))
        if ps.get("set_aside"):
            prompt += set_aside_line(ps["set_aside"])
        prompt += origin_line
        verdict, session = self._spawn(
            "code-writer", prompt,
            self.repo_root, verdict_path,
            phase_id, r, agent="code-writer", kind=kind,
        )
        if ps.pop("set_aside", None) is not None:
            self._save_state()
        verdict = self._ensure_committed(
            phase_id, "code-writer", session, work,
            verdict, verdict_path)
        self._assert_record_still_on(phase_id, ps, target.git_root, branch)
        self._keep_outside(phase_id, ps, outputs, target, branch, verdict)
        self._handle_executor_terminals(verdict, phase_id)
        self._keep_handover(phase_id, ps, r, verdict)
        self._keep_named_tests(phase_id, ps, r, verdict, work)
        return verdict

    def _write_phase(self, phase: Phase, target: ResolvedTarget, base: str,
                     branch: str, where: str, spawn_executor) -> None:
        """The executor stage: the phase's opening round."""
        # Every code-writer dispatch, the gate loop's every pass and the
        # merge each re-take the merge base (`_merge_base`): a writer may
        # have moved it since the last read. A fix phase the slice review
        # appended opens on the review-fix contract (`_fix_phase`), a red
        # phase on its own (red_run.py).
        phase_id = phase.id
        gate_hint = self._gate_hint(
            target, self._merge_base(phase_id, target.git_root, base, branch))
        fix = self._fix_phase(phase_id)
        red = red_run.phase(self.state, phase_id)
        if red is not None:
            spawn_executor(lambda vp: red_run.writer_prompt(
                self, phase_id, red, target, branch, where, gate_hint,
                vp), "red-fix")
            self._after_session_plan_check()
        elif fix is None:
            spawn_executor(lambda vp: EXECUTOR_PROMPT.format(
                phase_id=phase_id, plan_path=self.plan_path,
                slice_name=self.slice_name, target=phase.target,
                branch=branch, where=where, gate_hint=gate_hint,
                verdict_path=vp,
                pointers=self._pointers(target, phase_id)), "first")
            self._after_session_plan_check()
        else:
            verdict = spawn_executor(
                lambda vp: self._review_fix_prompt(
                    phase_id, fix, target, branch, where, gate_hint, vp),
                "review-fix")
            self._after_session_plan_check()
            self._handle_refutations(phase_id, fix, verdict)

    def _land_phase(self, phase_id: str, ps: dict, outputs: Path,
                    target: ResolvedTarget, base: str, branch: str) -> None:
        """The phase's branch merged into the base, gated again where it had
        to be rebased."""
        root = target.git_root
        # The landed record's base is taken before anything merges into
        # the base: once the branch is in it, `merge-base <base>
        # <branch>` is the branch's own head, and the range is empty.
        merge_base = self._merge_base(phase_id, root, base, branch)
        # Before a rebase onto a moved base, which flattens the merge
        # origin's commits came in by.
        origin = self._origin_merged(root, base, merge_base, branch)
        if target.work_root != root:
            self._merge_shared(phase_id, ps, outputs, target, base,
                               branch, merge_base, origin)
            return
        if self._worktree_dirty(root):
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details="worktree dirty at merge — an agent left "
                        "changes outside its commit boundary",
            )
        behind = self.git("rev-list", "--count", f"{branch}..{base}",
                          root=root)
        if behind not in ("", "0"):
            merge_base = self._rebase_onto_moved_base(
                phase_id, ps, root, base, branch, behind)
        head = self.git("rev-parse", "HEAD", root=root)
        self._regate_for_merge(phase_id, ps, outputs, target, head,
                               merge_base)
        self._about_to_land(ps, root, merge_base, head, origin)
        self.git("checkout", base, root=root)
        self.git("merge", "--ff-only", branch, root=root)
        self.git("branch", "-D", branch, root=root)

    def _close_phase(self, phase_id: str, ps: dict, root: Path,
                     base: str) -> None:
        """What a phase's merge leaves on record, in the steps and in the
        plan."""
        ps.pop("rebase_requested", None)
        ps.update(status="merged", stage=None, landed=ps.pop("landing"))
        slice_commits.find(self, phase_id, ps)
        put_aside.unseen(self, root, ps)
        delivery_repos.note(self)
        merged_at = loop_basics._now_iso()
        self._progress(lambda steps: pilot_steps.finish_phase(
            steps, phase_id, merged_at))
        self._take_why(f"P{phase_id}")
        self.log(f"[P{phase_id}] merged into {base}")
        self.announce(f"P{phase_id} merged")
        self._stamp_done(phase_id)

    def _after_session_plan_check(self) -> None:
        """Re-parse the plan right after a session that may have edited it,
        so a malformed edit is nudged back to its author while that session
        is still resumable."""
        self._load_plan()
