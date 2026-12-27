#!/usr/bin/env python3
"""The spec repo as the plan loop works in it: git in the slice folder, what stands uncommitted
there, and the branch it was on when the loop first ran, which every dispatch and every commit of
the loop's is held to.

The loop pushes the spec repo after each commit of its own and after each session it dispatched
returns, where `push.enabled` is on and the launch carries `--spec-push`
(spec_repo_push.push_spec); a push it could not make, or was not permitted to, is
plan_state.json's `spec_unpushed` until one lands.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
from pathlib import Path, PurePosixPath

import debrief
import spec_repo_push
from planning_basics import Bailout
from planning_incoming import INCOMING_RULINGS

# Files the loop itself writes into the slice folder. They are working state,
# not slice artifacts, so they are excluded from every cleanliness check: the
# loop must not read its own output as an agent leaving work uncommitted.
LOOP_OWNED_FILES = frozenset({
    "plan_log.txt",       # loop + session output, appended across runs
    "plan_state.json",    # loop-owned state; survives so a rerun can resume
    "plan_bailout.json",  # bail record, rewritten each run
    "plan.lock",          # the loop's lock; its note names the live holder
    debrief.PLAN_FILE,    # every pass's debrief, committed with the folder
})
# The report's rendered files. The loop renders neither — the run renders the
# report — and a copy left modified in the folder is no agent's work left
# uncommitted, so the cleanliness checks pass it by as they pass the files
# above. The store itself is an agent's commit and stays checked.
RENDERED_FILES = frozenset({"close-out.md", "close-out-record.md"})


class PlanningRepo:
    """`PlanLoop`'s spec repo."""

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.slice_dir), *args],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise Bailout(
                "protocol_failure",
                details=f"git {' '.join(args)} failed:\n{result.stderr.strip()}",
            )
        return result.stdout.strip()

    def git_raw(self, *args: str) -> str:
        """`git` with its stdout as git wrote it, for porcelain status: its
        first entry opens on the status column, blank for a change only in
        the work tree, and `git`'s strip would cut that entry's path by its
        first character. A failure bails as `git`'s does."""
        result = subprocess.run(
            ["git", "-C", str(self.slice_dir), *args],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise Bailout(
                "protocol_failure",
                details=f"git {' '.join(args)} failed:\n{result.stderr.strip()}",
            )
        return result.stdout

    def _slice_dirty(self) -> bool:
        return bool(self._slice_dirty_paths())

    def _slice_dirty_paths(self) -> list[str]:
        """Changed paths under the slice dir, excluding the loop's own files
        and an incoming_rulings.md: its sender commits it, and one another
        session is still writing is neither this loop's work nor its
        writer's (`_fold_incoming` leaves it until it is committed).

        Uses -z so paths carrying spaces or quotes parse exactly; a rename or
        copy entry is followed by its origin path, which is consumed and
        ignored (the destination alone decides dirtiness).
        """
        raw = self.git_raw("status", "--porcelain", "-z", "--",
                           str(self.slice_dir))
        entries = [e for e in raw.split("\0") if e]
        dirty: list[str] = []
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            # "XY path": two status columns then a space, then the path.
            status, path = entry[:2], entry[3:]
            if status[0] in ("R", "C"):
                i += 1  # skip the origin path of a rename/copy
            if PurePosixPath(path).name not in (LOOP_OWNED_FILES | RENDERED_FILES
                                                | {INCOMING_RULINGS}):
                dirty.append(path)
        return dirty

    def _spec_root(self) -> str:
        """The spec repo's root — asked only by the bails that name it."""
        return self.git("rev-parse", "--show-toplevel")

    def _current_branch(self) -> str:
        return self.git("rev-parse", "--abbrev-ref", "HEAD")

    def _push_spec(self) -> None:
        """Push the spec repo (spec_repo_push.push_spec) — after each commit of the
        loop's there and after each session it dispatched returns — and keep
        plan_state.json's `spec_unpushed` as the answer leaves it, logged
        when its story changes. Permitted only where `push.enabled`, read
        afresh from the code repo's `.aiworkflowrc`, is on and the launch
        carries `--spec-push`; refused, nothing is pushed and the refusal is
        the record's error. What is pushed is plan_state.json's `base`,
        never the branch the tree stands on. Never raises."""
        try:
            refused = spec_repo_push.spec_push_refusal(self.repo_root,
                                                       self.spec_push)
            root = Path(self._spec_root())
            base = self.state.get("base") or None
            previous = self.state.get("spec_unpushed")
            record = spec_repo_push.push_spec(
                root, refused=refused,
                previous=previous if isinstance(previous, dict) else None,
                branch=base)
            changed, line = spec_repo_push.settle_spec_push(self.state, record,
                                                            root, base)
            if changed:
                self._save_state()
            if line:
                self.log(line)
        except Exception as e:
            why = (e.details if isinstance(e, Bailout)
                   else f"{type(e).__name__}: {e}")
            self.log(f"[spec-push] not attempted: {why}")

    def _base_branch(self) -> str:
        """The branch the spec repo was on when this loop first ran, recorded
        in plan_state.json. A `phase/` branch is never it: that one is a run
        loop's, left checked out where that run bailed, and planning onto it
        would commit this slice's plan into another slice's work."""
        if not self.state.get("base"):
            cur = self._current_branch()
            if cur.startswith("phase/"):
                raise Bailout(
                    "blocked",
                    details=f"the spec repo {self._spec_root()} is on {cur}, "
                            "a phase branch — a run loop's, left there when "
                            "it bailed; check out its base branch there and "
                            "rerun")
            self.state["base"] = cur
            self._save_state()
        return self.state["base"]

    def _assert_on_base(self) -> None:
        """The spec repo must still be on that branch before every dispatch
        and before the loop's own commit. The tree is shared with every
        parallel session — another plan loop, a run loop, the operator's own
        — so whichever branch it sits on is where this slice's plan,
        verification.json and close-out entries land. No loop moves it (a
        run loop's phase on it works in a worktree of its own), so a tree off
        its base is a hand checkout, or a run loop of a plugin before 0.9.93,
        which still branched it in place."""
        base = self._base_branch()
        cur = self._current_branch()
        if cur != base:
            raise Bailout(
                "blocked",
                details=f"the spec repo {self._spec_root()} is on {cur}, not "
                        f"{base} — a hand checkout, or a run loop of a plugin "
                        "before 0.9.93, left it there; check out "
                        f"{base} there and rerun")
