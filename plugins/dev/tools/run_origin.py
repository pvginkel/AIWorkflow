#!/usr/bin/env python3
"""What a run takes from origin: the fetch, and a moved `origin/<base>` taken into a repo's
base, at a fresh phase's start, before the full test run and before the push. With the
migrations that a phase's gate then owes a check of, and the words its writer reads about it.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import over_a_stop
import put_aside
import slice_commits
from gate_commands import _ticked
from loop_errors import Bailout
from loop_git import glob_pathspecs
from plan_phases import Phase
from run_prompts import (
    ORIGIN_AHEAD_LINE,
    ORIGIN_TAKEN_HOW,
    ORIGIN_TAKEN_LINE,
    ORIGIN_TAKEN_MIGRATIONS,
)


class RunOrigin:
    """`RunLoop`'s fetch, and its bases brought up to origin's."""

    def _fetch_origin(self, root: Path) -> None:
        """Refresh a repo's remote-tracking refs — run before an agent is
        pointed at that repo, and before the driver reads `origin/<base>`
        itself.

        Every fetch of a slice's repo that the run loop makes is this one: at a
        phase's start and an acceptance round's, where the driver takes origin
        (`_take_test_origin`), before a doc-writer's round
        (`_doc_origin_lines`), after each push it makes, at the push check, and
        as the fixes pass cuts its branch and takes up its round. The
        driver branches off the LOCAL base branch and ff-merges back into it,
        so without them a repo cloned days ago keeps whatever `origin/<base>`
        came with the clone, and an agent reading that ref reads the day of the
        clone. One run's executor called a sibling-repo commit that had been on
        `origin/main` for a day "absent from origin" and raised a Blocker over
        it. Refs only: a run moves a
        local branch to its origin at a fresh phase's start — the base,
        fast-forwarded where it has no commits of its own, rebased onto
        origin or merged with it where it has diverged and the run pushes it
        (`_sync_base`, `_take_origin`) — the same way before a full test run
        and before the push, where the driver takes origin there
        (`_take_test_origin`)."""
        self.git("fetch", "origin", root=root)

    def _sync_base(self, phase_id: str, root: Path,
                   base: str) -> dict | None:
        """Bring a fresh phase's local base up to `origin/<base>` before its
        branch is cut, when the base is a plain ancestor of it — no commit
        of its own, so none can be lost. Where the base is checked out in
        `root` (a shared repo's checkout included) it is `merge --ff-only`,
        which refuses rather than overwrite a dirty file the commits touch;
        checked out nowhere, `update-ref` against the sha it was read at;
        checked out in another worktree, it is left. A refusal, or a base
        left, is a log line and the branch is cut from the base as it
        stands — never a bail. A base with commits of its own has diverged
        from origin, and is taken onto it where the run pushes it
        (`_take_origin`, whose record of the move this returns; None for
        any other outcome); where it is left, the phase's writer is told
        (`_origin_ahead_line`). Ansible slice 049's P10 was cut from a
        `main` ten commits behind origin, where slice 052 had edited the
        same anchors, and its push needed a hand merge."""
        origin = f"refs/remotes/origin/{base}"
        tip = self.git("rev-parse", "--verify", "--quiet", origin, root=root,
                       check=False)
        if not tip or self.git_ok("merge-base", "--is-ancestor", origin, base,
                                  root=root):
            return None
        behind = self.git("rev-list", "--count", f"{base}..{origin}",
                          root=root)
        if not self.git_ok("merge-base", "--is-ancestor", base, origin,
                           root=root):
            own = self.git("rev-list", "--count", f"{origin}..{base}",
                           root=root)
            return self._take_origin(phase_id, root, base, tip, own, behind)
        holder = next((Path(entry.get("worktree", ""))
                       for entry in self._worktrees(root)
                       if entry.get("branch") == f"refs/heads/{base}"), None)
        noted = self._note_origin(root)
        was = self.git("rev-parse", f"refs/heads/{base}", root=root)
        if holder is None:
            rc, out = self._git_attempt("update-ref", f"refs/heads/{base}",
                                        tip, was, root=root)
        elif holder.resolve() == Path(root).resolve():
            rc, out = self._git_attempt("merge", "--ff-only", tip, root=root)
        else:
            rc, out = 1, f"checked out in {holder}"
        if rc:
            if noted:
                self._forget_origin(root)
            # `merge` prints its `Updating a..b` before it refuses: the
            # reason is git's complaint, not that.
            lines = [line for line in out.splitlines() if line.strip()]
            reason = next((line for line in lines
                           if line.startswith(("error:", "fatal:"))),
                          lines[0] if lines else f"git exited {rc}")
            self.log(f"[P{phase_id}] {base} left {behind} commit(s) behind "
                     f"origin/{base} in {root.name}: {reason}")
            self._note_try(root, tip, f"{base} was not fast-forwarded ({reason})")
            return None
        self._note_try(root, tip)
        self.log(f"[P{phase_id}] {base} fast-forwarded {behind} commit(s) to "
                 f"origin/{base} in {root.name}")
        return None

    def _take_origin(self, phase_id: str, root: Path, base: str, tip: str,
                     own: str, behind: str) -> dict | None:
        """Take a moved `origin/<base>` into a fresh phase's diverged base
        before its branch is cut (AIWF-140), and return the move's record —
        `_onto_origin`'s, which every code-writer dispatch of the phase
        carries (ORIGIN_TAKEN_LINE), and `migrations` where the slice's work
        there added some, whose check the phase's gate then owes — or None
        where the base is left, and the phase is cut from it as it stands.

        The base's own commits are the slice's earlier phases, unpushed
        until the slice is written, and origin moving under them used to wait
        for the test phase's push to be rejected: PilotApp slice 036 diverged at P3,
        its migrations from P1 and P5 reused revision ids origin's had, and
        its test phase rebased for 18 minutes over conflicts in 15 or more
        files; slice 031 diverged at P5, and its test phase's rebase took
        29. Taken here instead, each phase is cut from origin as it stands,
        and what is left to take before the push is less, for the driver
        (`_take_test_origin`) or for the backstop, the acceptance session's
        rebase."""
        record, _ = self._onto_origin(phase_id, root, base, tip, own, behind)
        if record is None:
            return None
        # Origin's migrations meeting the slice's own make a collision no
        # phase's diff adds: slice 036's P1 0023 met origin's 0023 at P3's
        # start, and no gate said so until P5 added another. This phase's
        # gate owes the check instead (`_migration_check`).
        owed = self._slice_migrations(root)
        if owed:
            record["migrations"] = owed
            self.log(f"[P{phase_id}] origin taken over the slice's own "
                     f"migrations in {root.name} ({', '.join(owed)}) — this "
                     "phase's gate owes the migration check")
        return record

    def _onto_origin(self, phase_id: str | None, root: Path, base: str,
                     tip: str, own: str, behind: str
                     ) -> tuple[dict | None, str]:
        """Take `origin/<base>`, at `tip`, into the diverged `base` of
        `root` — `own` commits of its own, `behind` of origin's it lacks —
        at the start of phase `phase_id`, or before a full test run or the
        push, with none. Returns the move's record, {how, base, own, behind}, or None
        and why the base is left.

        What is moved is the branch that goes out to `origin/<base>`, which
        in the fixes pass is its own (`_line`).

        A repo of this environment's own is rebased onto origin in place,
        the base checked out and its tree clean — a rewrite of commits
        nothing outside the run has read; the landed ranges of the phases
        merged before keep their shas, which the rewrite leaves readable. A
        shared repo's base is merged with origin in the shared checkout,
        never rebased (the settled rule for a shared tree), and git's
        refusal over another writer's uncommitted file is left as the
        fast-forward's is, never swept. Left with a log line, never a bail:
        the spec repo, which the run pushes after each commit and never
        rebases or merges; a project that never pushes, and a repo the plan
        holds — the slice's commits stay local by ruling there, so there is
        no push for origin to reject; a base checked out anywhere but
        `root`, a dirty tree, a rebase or merge already under way there, and
        the driver's own rebase or merge where git does not finish it, which
        is aborted: conflicts are the acceptance session's to resolve. With no
        phase, an abort that does not put the tree back bails
        `blocked`, since nothing may be swept on a base half taken; a
        phase's start goes on."""
        def left(why: str) -> tuple[None, str]:
            return self._origin_left(phase_id, root, base, tip, own, behind,
                                     why)

        if self._is_spec_root(root):
            return left(
                "the run never rebases or merges the spec repo — it pushes "
                "it after each commit, and a push it could not make is "
                "state.json's spec_unpushed")
        if not self.cfg.push:
            return left("the project does not push")
        held = self._held_roots().get(str(root))
        if held is not None:
            return left(f"the plan holds its push ({held})")
        line = self._line(root, base)
        holder = next((Path(entry.get("worktree", ""))
                       for entry in self._worktrees(root)
                       if entry.get("branch") == f"refs/heads/{line}"), None)
        if holder is None or holder.resolve() != Path(root).resolve():
            return left(f"{line} is checked out "
                        + (f"in {holder}" if holder is not None
                           else "nowhere"))
        shared = self._works_in_worktree(root)
        if not shared and self._worktree_dirty(root):
            return left(f"the tree in {root} is dirty")
        # One already under way there is someone else's, and the abort
        # below must only ever be this one's.
        if self._merge_under_way(root):
            return left(f"a rebase or merge is under way in {root}")
        was = self.git("rev-parse", f"refs/heads/{line}", root=root)
        noted = self._note_origin(root)
        if self._pass_repos is None:    # which has a mark of its own
            self.state["taking"] = str(root)
            self._save_state()
        if shared:
            verb, how = "merge", "merged"
            rc, out = self._git_attempt(
                "merge", "-m", f"slice {self.slice_num}: merge origin/{base} "
                + ("before the push" if phase_id is None
                   else f"at P{phase_id}'s start"), tip, root=root)
        else:
            verb, how = "rebase", "rebased"
            rc, out = self._git_attempt("rebase", tip, root=root)
        if rc:
            if self._merge_under_way(root):
                self.git(verb, "--abort", root=root, check=False)
            lines = [line.strip() for line in out.splitlines()
                     if line.strip()]
            conflicts = [line for line in lines if line.startswith("CONFLICT")]
            reason = ("; ".join(conflicts) if conflicts else next(
                (line for line in lines
                 if line.startswith(("error:", "fatal:"))),
                lines[0] if lines else f"git exited {rc}"))
            if phase_id is None and self._merge_under_way(root):
                raise Bailout(
                    "blocked",
                    details=f"the driver's {verb} of {line} with "
                            f"origin/{base} in {root} did not finish "
                            f"({reason}), and `git {verb} --abort` did not "
                            f"put the tree back; put {line} back at "
                            f"{was} there, checked out, and resume")
            self.state.pop("taking", None)
            if noted:
                self._forget_origin(root)
            return left(f"git's {verb} did not finish, and the tree stands "
                        f"as it did ({reason})")
        self.state.pop("taking", None)
        now = self.git("rev-parse", f"refs/heads/{line}", root=root)
        self._move_start(root, was, tip, now, shared)
        slice_commits.leave_base(self, root, base)
        self.log(f"{self._origin_label(phase_id)} {line} and origin/{base} "
                 f"had diverged in {root.name} ({own} commit(s) local, "
                 f"{behind} on origin) — "
                 + (f"origin/{base} merged into {line}" if shared
                    else f"{line} rebased onto origin/{base}")
                 + f", {was[:12]} → {now[:12]}")
        self._note_try(root, tip)
        return {"how": how, "base": base, "own": int(own),
                "behind": int(behind)}, ""

    def _end_take(self) -> None:
        """A rebase or a merge of the driver's own that a kill cut short
        (`taking`), taken back as a resume starts: it stood in the way of every
        checkout after it. One that somebody else has under way has no such
        mark, and is left. What is uncommitted there is put aside first, since
        the abort throws it away: the driver rebases a clean tree, so it is
        somebody's edit."""
        root = Path(self.state.pop("taking", None) or "")
        if root.name and root.is_dir() and self._merge_under_way(root):
            verb = "merge" if self._works_in_worktree(root) else "rebase"
            if verb == "rebase":
                put_aside.tree(self, over_a_stop.STEP, root)
            self.git(verb, "--abort", root=root, check=False)
            self.log(f"[origin] the {verb} in {root.name} that the driver was "
                     "killed in is taken back")

    @staticmethod
    def _origin_label(phase_id: str | None) -> str:
        """The log label of a take of origin: its phase's, or `[origin]` where
        it is for a full test run or the push."""
        return "[origin]" if phase_id is None else f"[P{phase_id}]"

    def _note_try(self, root: Path, tip: str, why: str | None = None) -> None:
        """The last time the driver set out to take origin, at `tip`, into
        `root` (`origin_tried`): `why` it left it, None where it is in. The
        doc-writer is told (run_doc_origin.py)."""
        self.state.setdefault("origin_tried", {})[str(root)] = {
            "origin": tip, "why": why}

    def _origin_left(self, phase_id: str | None, root: Path, base: str,
                     tip: str, own: str, behind: str, why: str
                     ) -> tuple[None, str]:
        """`_onto_origin`'s answer for a base left as it stands, logged and
        noted."""
        self._note_try(root, tip, why)
        self.log(f"{self._origin_label(phase_id)} {self._line(root, base)} and "
                 f"origin/{base} have diverged in {root.name} ({own} commit(s) "
                 f"local, {behind} on origin) — not moved: {why}")
        return None, why

    def _added_migrations(self, root: Path, between: str) -> list[str]:
        """The files under `.aiworkflowrc`'s `migrations.paths` the commits
        `between` add in `root`."""
        return [name.strip() for name in self.git(
            "diff", "--name-only", "--no-renames", "--diff-filter=A",
            between, "--", *glob_pathspecs(self.cfg.migration_paths),
            root=root, check=False).splitlines() if name.strip()]

    def _slice_migrations(self, root: Path) -> list[str]:
        """The files under `.aiworkflowrc`'s `migrations.paths` the slice's
        merged phases added in `root` (AIWF-140), read from what each made
        there (`slice_commits.made`) — the run's own record of its work, whose
        shas a rebase at a phase start leaves readable. Empty for a repo other
        than the invoking one, and where the project names no check."""
        if Path(root).resolve() != Path(self.repo_root).resolve() \
                or not self.cfg.migration_paths \
                or not self.cfg.migration_check:
            return []
        found: list[str] = []
        for at in slice_commits.made(self):
            if at.root.resolve() != Path(root).resolve():
                continue
            found += [name for name in self._added_migrations(
                root, f"{at.base}..{at.head}") if name not in found]
        return found

    def _merge_under_way(self, root: Path) -> bool:
        """Whether a rebase or a merge stands unfinished in `root`'s tree —
        git's state for it in the tree's own git dir."""
        for name in ("rebase-merge", "rebase-apply", "MERGE_HEAD"):
            path = Path(self.git("rev-parse", "--git-path", name, root=root))
            if (path if path.is_absolute() else Path(root) / path).exists():
                return True
        return False

    @staticmethod
    def _origin_taken_line(ps: dict) -> str:
        """ORIGIN_TAKEN_LINE when the phase's fresh start took origin into
        its base (`_take_origin`), else empty — closed by
        ORIGIN_TAKEN_MIGRATIONS where it took origin over the slice's own
        migrations."""
        taken = ps.get("origin_taken")
        if not isinstance(taken, dict) \
                or taken.get("how") not in ORIGIN_TAKEN_HOW:
            return ""
        base = taken.get("base")
        line = ORIGIN_TAKEN_LINE.format(
            base=base, behind=taken.get("behind"), own=taken.get("own"),
            how=ORIGIN_TAKEN_HOW[taken["how"]].format(base=base))
        owed = RunOrigin._owed_migrations(ps)
        if owed:
            line += ORIGIN_TAKEN_MIGRATIONS.format(migrations=_ticked(owed))
        return line

    @staticmethod
    def _owed_migrations(ps: dict) -> list[str]:
        """The slice's own migrations the phase's start took origin over
        (`_take_origin`), whose check the phase's gate owes — empty where it
        took none, or took nothing."""
        taken = ps.get("origin_taken")
        owed = taken.get("migrations") if isinstance(taken, dict) else None
        if not isinstance(owed, list):
            return []
        return [m for m in owed if isinstance(m, str) and m]

    def _origin_ahead_line(self, phase: Phase, root: Path, base: str) -> str:
        """ORIGIN_AHEAD_LINE when `origin/<base>` holds commits the local base
        lacks — diverged, a fast-forward skipped, or a resume after origin
        moved — else empty. Of what origin changed since the merge base, it
        names the paths the phase's own section of the plan names word for
        word."""
        origin = f"refs/remotes/origin/{base}"
        if not self.git("rev-parse", "--verify", "--quiet", origin, root=root,
                        check=False):
            return ""
        ahead = int(self.git("rev-list", "--count", f"{base}..{origin}",
                             root=root) or 0)
        if not ahead:
            return ""
        own = int(self.git("rev-list", "--count", f"{origin}..{base}",
                           root=root) or 0)
        text = "\n".join([phase.title, *phase.body])
        named = [path for path in self.git(
            "diff", "--name-only", f"{base}...{origin}",
            root=root).splitlines() if path and path in text]
        if named:
            shown = ", ".join(f"`{path}`" for path in named[:20])
            if len(named) > 20:
                shown += f" and {len(named) - 20} more"
            touches = f"they touch {shown}, which this phase names"
        else:
            touches = "none of the files they touch is named in this phase"
        return ORIGIN_AHEAD_LINE.format(
            base=base, ahead=ahead, touches=touches,
            own=(f", which has {own} commit(s) of its own origin lacks"
                 if own else ""))
