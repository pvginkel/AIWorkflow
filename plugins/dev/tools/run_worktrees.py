#!/usr/bin/env python3
"""The linked worktree that a shared repo's phase works in: added on the phase's branch and
locked, taken up again by a resume, and removed. The merge base's, which a red is measured
in (run_on_base.py), is locked and removed by the same.

kc marks a repo `shared`, and the spec repo, which holds the slice's whole record, is one. Its
checkout never leaves its base.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import os
import shutil
import socket
from pathlib import Path

import loop_git
from gate_commands import GATE_BASES
from loop_errors import Bailout


class RunWorktrees:
    """`RunLoop`'s linked worktrees."""

    def _worktree_path(self, root: Path, phase_id: str) -> Path:
        return loop_git.WORKTREE_ROOT / Path(root).name / f"{self.slice_num}-P{phase_id}"

    def _lock_reason(self, phase_id: str | None, what: str = "") -> str:
        """The lock reason of a worktree the driver adds (`_ensure_worktree`
        says why it is locked): the slice and phase, or the full test run
        where that is None, or the gate after it (GATE_BASES), `what` the
        worktree is where it is not the phase's own, and the environment, host
        and pid that added it."""
        whose = ("gate after the full test run" if phase_id in GATE_BASES
                 else f"P{phase_id}" if phase_id else "full test run")
        return (f"slice {self.slice_num} {whose}{what}: "
                f"{os.environ.get('KUBECODER_ENVIRONMENT_ID') or '?'} "
                f"{socket.gethostname()} pid {os.getpid()}")

    def _ensure_worktree(self, phase_id: str, ps: dict, root: Path, base: str,
                         branch: str, existing: str) -> Path:
        """The linked worktree a shared repo's phase works in, on its branch
        — `WORKTREE_ROOT/<repo>/<NNN>-P<id>`, recorded in the phase's
        `worktree`.

        A resume reuses the one standing there on the branch — reset to its
        last commit, as a code repo's tree is, unless this resume reattaches
        to the session that left it. Anything else at the path goes, and so
        does every other registration holding the branch (`_free_branch`),
        before the worktree is added: from the base on a fresh phase (a
        branch of its name, which the reconcile found holding nothing the
        base lacks, deleted first), from the branch on a resume — whose
        committed work is all in the shared git dir, while what a lost tree
        held uncommitted is lost, as it is in a code repo.

        The worktree is added locked, and the lock is load-bearing. Its
        registration lives in the shared git dir, where every other
        environment sees it pointing at a path that does not exist there,
        and `git worktree prune` — which any environment's `git gc` runs —
        deletes such a registration unless it is locked. The reason names
        the environment, host and pid that made it."""
        path = self._worktree_path(root, phase_id)
        fresh = ps["status"] == "pending" or not existing
        if not fresh and self._worktree_on(path, branch):
            if self._reattaching(phase_id):
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']} in "
                         f"{path} (worktree preserved for reattach)")
            else:
                self._set_aside(phase_id, ps, path)
                self._reset_tracked(path)
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']} in "
                         f"{path}")
            ps["worktree"] = str(path)
            return path
        if path.exists() or path.is_symlink():
            self._remove_worktree(root, path)
        self._free_branch(root, base, branch)
        reason = self._lock_reason(phase_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        if fresh:
            if existing:
                self.git("branch", "-D", branch, root=root)
            self.git("worktree", "add", "--lock", "--reason", reason,
                     str(path), "-b", branch, base, root=root)
            self.log(f"[P{phase_id}] worktree {path} added on {branch}, cut "
                     f"from {base} in {root.name}")
        else:
            self.git("worktree", "add", "--lock", "--reason", reason,
                     str(path), branch, root=root)
            self.log(f"[P{phase_id}] resuming at stage {ps['stage']} in "
                     f"{path} — re-added from {branch}; the tree it replaces "
                     "was gone, and whatever it held uncommitted with it")
        ps["worktree"] = str(path)
        return path

    def _worktree_on(self, path: Path, branch: str) -> bool:
        """Whether a working worktree stands at `path` on `branch`. A `.git`
        that points at a pruned registration answers nothing, and is not
        one."""
        if not (path / ".git").exists():
            return False
        return self.git("rev-parse", "--abbrev-ref", "HEAD", root=path,
                        check=False) == branch

    def _worktrees(self, root: Path) -> list[dict[str, str]]:
        """`git worktree list --porcelain` in `root`, one dict per worktree
        (`worktree`, `HEAD`, `branch`, `locked`, …) — the main one first."""
        entries: list[dict[str, str]] = []
        entry: dict[str, str] = {}
        for line in self.git("worktree", "list", "--porcelain",
                             root=root).splitlines():
            if not line.strip():
                if entry:
                    entries.append(entry)
                entry = {}
                continue
            key, _, value = line.partition(" ")
            entry[key] = value
        if entry:
            entries.append(entry)
        return entries

    def _free_branch(self, root: Path, base: str, branch: str) -> None:
        """Clear every registration holding `branch` so a worktree can be
        added on it. One whose path does not exist here — another
        environment's, or one a Reset wiped — is unlocked and pruned; one
        that stands here is this run's own leftover, and is removed. The
        shared checkout itself on the branch is a hand checkout, or a run
        of a plugin before 0.9.93 that branched it in place: never touched,
        and a stop."""
        ref = f"refs/heads/{branch}"
        main = Path(root).resolve()
        prune = False
        for index, entry in enumerate(self._worktrees(root)):
            if entry.get("branch") != ref:
                continue
            where = Path(entry.get("worktree", ""))
            if index == 0 or where.resolve() == main:
                raise Bailout(
                    "blocked",
                    details=f"{root} has {branch} checked out in place — a "
                            "hand checkout, or a run of a plugin before "
                            f"0.9.93; check out {base} there and resume (the "
                            "branch's commits are kept, and the phase goes "
                            "on in a worktree of its own)")
            if where.exists():
                self._remove_worktree(root, where)
            else:
                self.git("worktree", "unlock", str(where), root=root,
                         check=False)
                prune = True
        if prune:
            self.git("worktree", "prune", root=root)

    def _remove_worktree(self, root: Path, path: Path) -> None:
        """A phase's worktree gone, its registration with it. It is locked,
        so it is unlocked first; `git worktree remove` then refuses a tree
        with changes, `--force` takes it anyway, and a tree git no longer
        knows is deleted from disk — only ever under WORKTREE_ROOT."""
        path = Path(path)
        self.git("worktree", "unlock", str(path), root=root, check=False)
        if self.git_ok("worktree", "remove", str(path), root=root) or \
                self.git_ok("worktree", "remove", "--force", str(path),
                            root=root):
            return
        try:
            path.resolve().relative_to(loop_git.WORKTREE_ROOT.resolve())
        except ValueError:
            self.log(f"{path} not removed: not a worktree git knows, and not "
                     f"under {loop_git.WORKTREE_ROOT}")
            return
        shutil.rmtree(path, ignore_errors=True)
        self.git("worktree", "prune", root=root, check=False)
