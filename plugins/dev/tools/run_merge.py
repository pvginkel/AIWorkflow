#!/usr/bin/env python3
"""A phase's merge into its base: the gate made again where its green no longer covers the head,
the range put on record before it lands, a branch rebased onto a base that moved, and, in a
shared repo, the merge in its shared checkout.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import loop_basics
from gate_commands import ResolvedTarget
from loop_errors import Bailout
from loop_git import INDEX_LOCK_WAIT, MERGE_ATTEMPTS, overwritten_paths


class RunMerge:
    """`RunLoop`'s merges of a phase."""

    def _about_to_land(self, ps: dict, root: Path, base: str, head: str,
                       origin: str | None) -> None:
        """The range a merge is about to land, on record as `landing`: once it
        is in, the base no longer says where it stood, and a kill before the
        merge's own record would leave the review and the docs without the
        phase's diff (`_reconcile_branch`)."""
        ps["landing"] = {"root": str(root), "base": base, "head": head,
                         **({"origin": origin} if origin else {})}
        if origin:
            self._note_origin(root)
        self._save_state()
        if not self._is_spec_root(root):
            self._stand(root, ps["landing"])

    def _regate_for_merge(self, phase_id: str, ps: dict, outputs: Path,
                          target: ResolvedTarget, head: str,
                          merge_base: str) -> None:
        """The gate again, before the merge, when its recorded green no
        longer speaks for the head about to merge; red bails. `merge_base`
        is the one the merge stage took before anything merged, as a rebase
        onto a moved base re-took it (AIWF-104)."""
        if not self._has_gate(target) or self._green_covers(ps, head):
            return
        green, gate_log = self._phase_gate(phase_id, ps, outputs, target,
                                           merge_base)
        if not green:
            raise Bailout(
                "gate_red", phase=phase_id,
                details=f"cannot merge a red test gate ({gate_log})",
            )

    @staticmethod
    def _green_covers(ps: dict, head: str) -> bool:
        """Whether the gate's recorded green still speaks for `head` at the
        merge — only when it is that very commit. A rebase onto a moved base
        drops the green, and the slice tree taken back out of a shared
        repo's branch moves the head, so either re-gates."""
        green = ps.get("gate_green_commit")
        return bool(green) and green == head

    def _merge_shared(self, phase_id: str, ps: dict, outputs: Path,
                      target: ResolvedTarget, base: str, branch: str,
                      merge_base: str, origin: str | None = None) -> None:
        """Merge a shared repo's phase branch into its base, in the shared
        checkout, and clear its worktree.

        The worktree clean, as at any merge. Then, where the shared repo
        holds the slice folder, the slice tree taken back out of the branch
        (`_revert_slice_tree`), and the gate run again where its green no
        longer covers the head. Then `git merge` on the base — a fast-forward
        when the base stood still, a merge commit when it moved, as it does
        with every session's commit there; never a rebase, which would
        rewrite what the review read. Bounded at MERGE_ATTEMPTS:

        - another writer's uncommitted edit in a file the merge would touch
          (staged, modified or untracked): swept — committed on the base by
          name — and the merge tried again;
        - another git's index.lock: waited out briefly, and tried again;
        - a conflict: the merge aborted, the shared tree as it was, and a
          `blocked` stop asking for the merge by hand — the resume then
          finds the branch in the base and stamps (`_reconcile_branch`);
        - anything else is git's own error, a protocol failure.

        `merge_base` is the branch's, taken before the merge (AIWF-104): the
        re-gate's range, and the landed record's base."""
        root, work = target.git_root, target.work_root
        if self._worktree_dirty(work):
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details="worktree dirty at merge — an agent left changes "
                        f"outside its commit boundary in {work}",
            )
        if self._is_spec_root(root):
            self._revert_slice_tree(phase_id, work, base, branch)
        head = self.git("rev-parse", "HEAD", root=work)
        self._regate_for_merge(phase_id, ps, outputs, target, head,
                               merge_base)
        self._about_to_land(ps, root, merge_base, head, origin)
        message = f"slice {self.slice_num}: merge {branch} (P{phase_id})"
        last = ""
        for _ in range(MERGE_ATTEMPTS):
            code, out = self._git_attempt("merge", "-m", message, branch,
                                          root=root)
            if code == 0:
                how = ("fast-forward" if "Fast-forward" in out else
                       f"a merge commit — {base} had moved")
                self.log(f"[P{phase_id}] {branch} merged into {base} in "
                         f"{root.name} ({how})")
                break
            last = out
            in_the_way = overwritten_paths(out)
            if in_the_way:
                self._sweep_into_base(phase_id, root, base, in_the_way)
                continue
            if "index.lock" in out:
                self.log(f"[P{phase_id}] another git holds {root.name}'s "
                         f"index.lock — the merge waits {INDEX_LOCK_WAIT}s")
                self._sleep(INDEX_LOCK_WAIT)
                continue
            if "CONFLICT" in out or "Automatic merge failed" in out:
                self.git("merge", "--abort", root=root, check=False)
                conflicts = [ln.strip() for ln in out.splitlines()
                             if ln.startswith("CONFLICT")]
                raise Bailout(
                    "blocked", phase=phase_id,
                    details=f"{branch} does not merge cleanly into {base} in "
                            f"{root}: {base} moved under it with changes "
                            "that conflict with the phase's"
                            + (" (" + "; ".join(conflicts) + ")"
                               if conflicts else "")
                            + ". The merge was aborted, so the tree stands "
                              f"as it did. Merge {branch} into {base} in "
                              f"{root} by hand — resolve, commit — then "
                              "resume: the resume finds the branch in "
                              f"{base}, clears its worktree and stamps the "
                              "phase.")
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details=f"git merge {branch} into {base} failed in "
                        f"{root}:\n{out}")
        else:
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details=f"{branch} did not merge into {base} in {root} in "
                        f"{MERGE_ATTEMPTS} attempts; the last failed:\n"
                        f"{last}")
        self._remove_worktree(root, work)
        self.git("branch", "-D", branch, root=root)
        ps.pop("worktree", None)
        self._save_state()

    def _revert_slice_tree(self, phase_id: str, work: Path, base: str,
                           branch: str) -> None:
        """Take the slice tree back out of a phase branch of the repo that
        holds it. The worktree carries `slices/**` as it stood at the fork,
        and a writer that greps for `plan.md` may edit that copy; the plan is
        the shared checkout's, and the slice tree is never a phase's
        deliverable. So whatever the branch changed there goes back to its
        state at the branch's merge base, in one commit on the branch, the
        files logged — back to the fork rather than to the base's tip, so
        the branch then changes nothing there and the merge cannot conflict
        with a parallel session's edit in the tree."""
        changed = self.git("diff", "--name-only", f"{base}...{branch}", "--",
                           "slices/", root=work)
        if not changed:
            return
        fork = self.git("merge-base", base, branch, root=work)
        self.git("restore", f"--source={fork}", "--staged", "--worktree",
                 "--", "slices/", root=work)
        self.git("commit", "-m",
                 f"slice {self.slice_num}: slices/** taken back out of "
                 f"{branch} — the slice tree is never a phase's deliverable",
                 root=work)
        self.log(f"[P{phase_id}] {branch} changed the slice tree — taken back "
                 "out, the slice tree is never a phase's deliverable: "
                 + ", ".join(changed.splitlines()))

    def _sweep_into_base(self, phase_id: str, root: Path, base: str,
                         paths: list[str]) -> None:
        """Another writer's uncommitted edits standing in a merge's way,
        committed on the shared repo's base by name, so the merge can go
        on: one commit, logged. Whoever left them finds them committed — a
        sweep, not a loss."""
        self.git("add", "-A", "--", *paths, root=root)
        self.git("commit", "-m",
                 f"slice {self.slice_num}: edits left uncommitted in "
                 f"{root.name}, swept at P{phase_id}'s merge", "--", *paths,
                 root=root)
        self.log(f"[P{phase_id}] uncommitted edits in {root.name} stood in "
                 f"the merge's way — swept into {base}: " + ", ".join(paths))

    def _rebase_onto_moved_base(self, phase_id: str, ps: dict, root: Path,
                                base: str, branch: str,
                                behind: str) -> str:
        """Rebase a gated phase branch onto a base that moved under it, and
        return the branch's new merge base.

        A repo of this environment's own merges by `checkout <base>` +
        `merge --ff-only` (a shared repo's phase merges instead —
        `_merge_shared`), so a parallel session landing on the base between
        the gate and the merge makes the fast-forward impossible. Rebasing
        by hand afterwards is worse: `gate_green_commit` then sits on
        neither branch nor base, which the
        resume reads as lost work and the operator resolves by editing
        state.json. Done here, the driver repoints its own record — after
        proving the deliverable survived, by diffing the phase's range before
        and after (the bookkeeping tree excluded, as everywhere else). The
        gate's green is dropped rather than moved: these commits were never
        gated in this order, so the merge stage re-runs it.

        Either bail below hands the rebase to the operator, and records that
        it did (`rebase_requested`): the resume then takes the rewritten
        branch as the one it asked for (`_take_rewritten_branch`) instead of
        reading its own request as lost work."""
        pathspec = self._bookkeeping_pathspec(root)

        def deliverable(frm: str, to: str) -> str:
            return self.git("diff", frm, to,
                            *(["--", *pathspec] if pathspec else []),
                            root=root)

        def request_rebase() -> None:
            ps["rebase_requested"] = {"base": base, "from": old_head,
                                      "ts": loop_basics._now_iso()}
            self._save_state()

        old_head = self.git("rev-parse", branch, root=root)
        before = deliverable(
            self.git("merge-base", base, old_head, root=root), old_head)
        self.git("checkout", branch, root=root)
        try:
            self.git("rebase", base, root=root)
        except Bailout:
            self.git("rebase", "--abort", root=root, check=False)
            request_rebase()
            raise Bailout(
                "blocked", phase=phase_id,
                details=f"{base} in {root} moved by {behind} commit(s) under "
                        f"{branch}, and the branch does not rebase onto it "
                        "cleanly — rebase or merge it yourself, then "
                        "resume; the resume takes the rewritten branch as "
                        "the phase's and re-runs the gate") from None
        new_head = self.git("rev-parse", "HEAD", root=root)
        if deliverable(base, new_head) != before:
            request_rebase()
            raise Bailout(
                "blocked", phase=phase_id,
                details=f"rebasing {branch} onto the moved {base} changed "
                        "the phase's diff — the branch is left rebased on "
                        f"{new_head[:12]}; check it, then resume — the "
                        "resume takes the branch as it then stands as the "
                        "phase's and re-runs the gate")
        # the driver's own move of the merge base, which its line below
        # narrates
        merge_base = self._merge_base(phase_id, root, base, branch,
                                      quiet=True)
        ps["gate_green_commit"] = None
        self._save_state()
        self.log(f"[P{phase_id}] {base} moved by {behind} commit(s) under "
                 f"{branch}; rebased {old_head[:12]} → {new_head[:12]}, "
                 "diff unchanged")
        return merge_base
