#!/usr/bin/env python3
"""A phase's branch held against the phase's record: the commit the driver saw green on it, a
branch rewritten onto its base, one whose merge landed before the record did, and work that
is gone. And the phase's merge base, taken again at every read, and what the branch merged
of origin.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import delivery_repos
import put_aside
import slice_commits
from loop_errors import Bailout


class RunBranch:
    """`RunLoop`'s phase branches, and the record of each."""

    @staticmethod
    def _recorded_commits(ps: dict) -> list[str]:
        """Every commit the driver itself vouched for on this phase's branch:
        the gate's last green. A target with no deterministic gate records
        none."""
        sha = ps.get("gate_green_commit")
        return [sha] if sha else []

    def _work_is_in(self, ref: str, sha: str, root: Path) -> bool:
        return self.git_ok("merge-base", "--is-ancestor", sha, ref, root=root)

    def _lost_work(self, phase_id: str, sha: str, branch: str,
                   root: Path) -> Bailout:
        return Bailout(
            "lost_work", phase=phase_id,
            details=f"commit {sha[:12]} is on P{phase_id}'s record as work "
                    f"the driver saw on the branch, and {branch} in {root} "
                    "does not carry it. Something rebuilt the branch or "
                    "replaced the checkout under the run; the loop will not "
                    "carry on over the top of a commit it cannot account "
                    "for: the branch neither carries it nor is a rewrite "
                    "of the phase's work onto its base, with commits of "
                    "its own over that base's tip. "
                    "Check that no second driver is on this slice (each "
                    "holds run.lock), then either restore the branch, "
                    "rebase it onto its base, or clear the phase's record "
                    "in state.json (status, stage, gate_green_commit) to "
                    "run it again from the executor.")

    def _assert_record_still_on(self, phase_id: str, ps: dict, root: Path,
                                branch: str) -> None:
        """Every round hands back onto the branch its predecessors built,
        or onto that branch rewritten (`_take_rewritten_branch`): a writer
        or a test-fixer may rebase it onto its moved base, or reshape its
        commits, and the record follows. A branch the record's commit is
        gone from that is no such rewrite — one a reset dropped back to the
        base, or that no longer carries it — is lost work."""
        missing = [sha for sha in self._recorded_commits(ps)
                   if not self._work_is_in(branch, sha, root)]
        if missing and not self._take_rewritten_branch(
                phase_id, ps, root, self._base_branch(root), branch):
            raise self._lost_work(phase_id, missing[0], branch, root)

    def _take_rewritten_branch(self, phase_id: str, ps: dict, root: Path,
                               base: str, branch: str) -> bool:
        """The record's commits are gone from the branch: was the branch
        rewritten onto its base? True when it was, and the record now
        follows the branch; False when it was not, which is lost work.

        A rewrite drops the gate's green, the move a clean rebase makes in
        `_rebase_onto_moved_base`, so the gate re-runs before the merge.
        Which commits it kept is not checked. The proof is that gate and the
        slice review, which reads the phase's whole landed range at the tail
        as it reads every phase's, the bar the driver's own rebase meets.
        Two shapes are taken:

        - The rebase the driver asked for. `_rebase_onto_moved_base` bails
          asking the operator to rebase the branch onto its moved base, and
          marks the phase `rebase_requested`. A branch that now carries the
          base's tip is that rebase; one still short of it is the same
          request, again.
        - A writer's or a test-fixer's own rewrite, or a hand one: a branch
          that carries the base's tip and has commits of its own over it,
          while the base carries none of the record's commits (that is a
          merge that landed, the reconcile's to finish). A writer rebasing
          onto a moved base on a ruling was lost work until 0.10.150, and
          both remedies the bail offered were lossy: restoring the branch
          undid the rebase, and clearing the record threw away the phase's
          finished work. A branch reset back to its base has no commit of
          its own and stays lost work."""
        req = ps.get("rebase_requested")
        carries = self.git_ok("merge-base", "--is-ancestor", base, branch,
                              root=root)
        if not req:
            recorded = self._recorded_commits(ps)
            if not carries or any(self._work_is_in(base, sha, root)
                                  for sha in recorded):
                return False
            ahead = self.git("rev-list", "--count", f"{base}..{branch}",
                             root=root, check=False)
            if ahead in ("", "0"):
                return False
            new_head = self.git("rev-parse", branch, root=root)
            ps["gate_green_commit"] = None
            self._save_state()
            self.log(f"[P{phase_id}] {branch} was rewritten onto {base} "
                     f"under its record ({recorded[0][:12]} is not on it, "
                     f"now {new_head[:12]}): the gate re-runs, and the slice "
                     "review reads the phase's whole range")
            return True
        if not carries:
            raise Bailout(
                "blocked", phase=phase_id,
                details=f"P{phase_id} waits on the rebase the driver asked "
                        f"for: {base} in {root} moved under {branch}, and "
                        f"the branch still does not carry {base}'s tip. "
                        f"Rebase {branch} onto {base} (or merge {base} into "
                        "it), then resume — the gate re-runs.")
        new_head = self.git("rev-parse", branch, root=root)
        ps["gate_green_commit"] = None
        ps.pop("rebase_requested", None)
        self._save_state()
        old = str(req.get("from") or "?") if isinstance(req, dict) else "?"
        self.log(f"[P{phase_id}] branch rebased by hand as the driver asked "
                 f"({old[:12]} → {new_head[:12]}); the gate re-runs")
        return True

    def _reconcile_branch(self, phase_id: str, ps: dict, root: Path,
                          base: str, branch: str, existing: str) -> bool:
        """Reality-check the phase's record against the repository before
        `_run_phase` resets or recreates the branch. Returns True when the
        phase turns out to be finished already and the caller has nothing
        left to run.

        Two ways a branch and its record can disagree, and one of them has a
        benign explanation:

        - The record vouches for a commit the branch does not carry (or there
          is no branch left). If the base branch carries it the merge landed
          and the run died before the record caught up — a resume finishes
          the bookkeeping. If the branch was rewritten onto its base — the
          rebase the driver asked for, or a writer's own — the record
          follows it (`_take_rewritten_branch`). If nothing carries it, the
          work is gone: bail rather than silently rebuild the branch from
          base and spend a round redoing it.
        - The phase is `pending` — the loop knows of no work — but a branch
          of its name exists with commits the base has not got. The `git
          branch -D` there would drop them without a word.

        A branch that carries the record and that the base already carries
        whole, at the merge stage, is a merge that landed: the driver's, in
        the window before its cleanup, or the operator's by hand after a
        conflict bail (`_merge_shared`). Its worktree and the branch go, and
        the phase is stamped.
        """
        recorded = self._recorded_commits(ps)
        if ps["status"] == "pending":
            ahead = self.git("rev-list", "--count", f"{base}..{branch}",
                             root=root) if existing else "0"
            if ahead not in ("", "0"):
                raise Bailout(
                    "lost_work", phase=phase_id,
                    details=f"{branch} exists in {root} with {ahead} "
                            f"commit(s) {base} has not got, and P{phase_id} "
                            "is `pending` — the run has no record of that "
                            "work, so deleting the branch for a fresh one "
                            "would drop it unseen. Inspect it, then delete "
                            "the branch yourself or resume the run that "
                            "made it.")
            return False
        if not recorded:
            # Rounds spent before the first gate or review leave no commit on
            # the record — nothing to check them against, and a writer that
            # bailed may well have committed nothing at all.
            return False
        on_branch = bool(existing) and all(
            self._work_is_in(branch, sha, root) for sha in recorded)
        landed = (on_branch and ps.get("stage") == "merging"
                  and self._work_is_in(base, branch, root))
        if on_branch and not landed:
            return False
        if not landed:
            if existing and self._take_rewritten_branch(phase_id, ps, root,
                                                        base, branch):
                return False
            for sha in recorded:
                if not self._work_is_in(base, sha, root):
                    raise self._lost_work(phase_id, sha, branch, root)
        # The merge landed and the record did not: finish the bookkeeping,
        # with the range the merge was about to land. Where that is not on
        # record, or something else was merged by hand, the base's pre-merge
        # sha is not the driver's to reconstruct, and the phase reads as
        # merged with no range (_landed's second list).
        if ps["status"] != "merged":
            landing = ps.pop("landing", None)
            if landing and self._work_is_in(base, landing["head"], root):
                ps["landed"] = landing
            ps.update(status="merged", stage=None)
            slice_commits.find(self, phase_id, ps)
            delivery_repos.note(self)
        put_aside.unseen(self, root, ps)
        self._clear_merged_branch(phase_id, ps, root, base, branch)
        self.log(f"[P{phase_id}] already merged into {base} "
                 f"({recorded[0][:12]}) — stamping")
        self._stamp_done(phase_id)
        return True

    def _clear_merged_branch(self, phase_id: str, ps: dict, root: Path,
                             base: str, branch: str) -> None:
        """What a merged phase leaves behind once the reconcile finds it
        merged: the worktree its record names, and the branch — deleted
        only when the base carries it whole, so a same-named branch with
        work of its own is never dropped unseen."""
        path = ps.pop("worktree", None)
        if path:
            self._remove_worktree(root, Path(path))
            self._save_state()
        if not self.git("branch", "--list", branch, root=root):
            return
        if not self._work_is_in(base, branch, root):
            self.log(f"[P{phase_id}] {branch} left in {root.name}: it "
                     f"carries commits {base} has not got")
            return
        if self._current_branch(root) == branch:
            self.git("checkout", base, root=root)
        self.git("branch", "-D", branch, root=root)

    def _merge_base(self, phase_id: str, root: Path, base: str, branch: str,
                    quiet: bool = False) -> str:
        """The phase's merge base as it stands now: `git merge-base <base>
        <branch>`, taken again at every read of it — every code-writer
        dispatch, every pass of the gate loop and of the review loop, the
        merge's landed record — never once for the phase (AIWF-104).

        A writer may rebase its branch onto a moved base, or merge the base
        into it, inside its round: on an operator ruling, or on its own. A
        base taken once at the phase's start then made `<stale>..HEAD` carry
        the base's own commits, and everything downstream read them as the
        phase's: the gate ran components the phase never touched (PilotApp
        slice 020 P3: the frontend suite, red, made the writer hand back
        blocked), the review read the base's commits, and the landed record
        later phases' digests and the doc phase read was wrong.

        A value other than the one this returned last for the phase is
        logged once, as the move it is — unless `quiet`: the driver's own
        rebase, which narrates itself. The last value is held for this run
        of the phase alone, never in state.json (`_run_phase` drops it as
        it enters), so the first read when a phase starts or resumes logs
        nothing."""
        merge_base = self.git("merge-base", base, branch, root=root)
        last = self._merge_bases.get(phase_id)
        if not quiet and last is not None and last != merge_base:
            self.log(f"[P{phase_id}] merge base moved {last[:12]} → "
                     f"{merge_base[:12]} — {branch} was rebased onto or "
                     f"merged {base}; the phase's range is re-taken")
        self._merge_bases[phase_id] = merge_base
        return merge_base

    def _origin_merged(self, root: Path, base: str, merge_base: str,
                       head: str = "HEAD") -> str | None:
        """The commit of `origin/<base>` that a phase's branch, at `head` in
        `root`, merged and its merge base does not have, None where it merged
        none (AIWF-358).

        A phase that merges a moved origin has every commit origin gained in
        `<merge_base>..HEAD`, beside its own work. PilotApp slice 091's P7
        merged 60: its gate selected tests by the 231 paths the other slices
        had changed, and ran past the hour. A base that took origin itself
        (`_sync_base`, `_take_origin`) has those commits in the merge base,
        and is not this."""
        taken = self.git("merge-base", f"refs/remotes/origin/{base}", head,
                         root=root, check=False)
        if not taken or taken == merge_base or self.git_ok(
                "merge-base", "--is-ancestor", taken, merge_base, root=root):
            return None
        return taken
