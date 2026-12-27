#!/usr/bin/env python3
"""The fixes pass's branches: checked out, brought onto an origin that moved, and landed.

**The fixes stand on their branch, and no base has them before origin does.** A stop can stand for
days, and other work goes on in the same checkouts: on the base, what a check held or the operator
refused would go out with the next slice. So the gate, the project's checks and the push all work on
the branch, and what is pushed is its commit, to the branch of origin's that the base follows. At a
stop each repo is on its base, but for one with a test-fixer's round open, where no other run works
(`RunLoop._assert_own_checkouts`). What somebody commits on the branch meanwhile is the pass's. What
they commit on the base is not: it stays there, and they are told so (`_tell_beside`).

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from collections.abc import Iterator
from pathlib import Path

import delivery_repos
import put_aside
import slice_commits
from fixes_commits import _in
from loop_errors import Bailout, FixesLeftOut
from slice_commits import Commit


def _own_branches(loop, fx: dict) -> Iterator[tuple[Path, dict]]:
    """The repos the pass has a branch in, each with its record."""
    return ((Path(key), info) for key, info in fx["repos"].items()
            if not info.get("shared") and info.get("branch"))


def _is(loop, root: Path, branch: str) -> bool:
    return bool(loop.git("branch", "--list", branch, root=root))


def _end_rebase(loop, root: Path, info: dict) -> None:
    """The driver's rebase of the branch onto origin, which stood at `taking`
    before it, over: one that a kill cut short is taken back. One that moved the
    branch is told to `_read` (`rebased`): what is on it no more is on origin.
    A rebase that somebody else has under way there is left, and stops the pass
    (`_take_up`)."""
    was, line = info.pop("taking", None), info["branch"]
    if not was:
        return
    if loop._merge_under_way(root):
        put_aside.tree(loop, "fixes", root)     # the abort throws an edit away
        loop.git("rebase", "--abort", root=root, check=False)
        loop.log(f"[fixes] the rebase of {line} in {root.name} that the "
                 "driver was killed in is taken back")
    elif loop.git("rev-parse", "--verify", "--quiet", f"refs/heads/{line}",
                  root=root, check=False) != was:
        info["rebased"] = True


def _onto_branches(loop, fx: dict) -> None:
    """The pass's branch checked out in each of its repos. Another run's branch
    and edits on the base stop the pass, since neither is its own to move."""
    for root, info in _own_branches(loop, fx):
        base, line = info["base"], info["branch"]
        if not info["commits"] or (at := loop._current_branch(root)) == line:
            continue
        if at != base:
            raise Bailout("blocked", details=f"{root} is on {at}, neither on "
                          f"{base} nor on the pass's own {line}: another run's "
                          "branch, which the fixes pass does not move. Take "
                          "the pass up once it is back.")
        if loop._worktree_dirty(root):
            raise _dirty(root)
        loop.git("checkout", line, root=root)


def _dirty(root: Path) -> Bailout:
    return Bailout("blocked", details=f"{root} holds uncommitted changes that "
                   "are not the fixes pass's. Commit them elsewhere or put "
                   "them away, then take the pass up.")


def _catch_up(loop, root: Path, info: dict) -> None:
    """The base brought up to what is on origin of the pass's, where it
    fast-forwards: somebody who committed on it keeps it as it is."""
    base, out = info["base"], info.get("out")
    if out and _in(loop, root, base, out[-1]):
        loop._git_attempt(*(("merge", "--ff-only", out[-1])
                            if loop._current_branch(root) == base else
                            ("branch", "-f", base, out[-1])), root=root)


def _onto_origin(loop, fx: dict) -> bool:
    """A moved origin taken into the pass's branches (`_take_test_origin`),
    whether one was. One that cannot be leaves the fixes out. It is on record
    while it goes on: a rebase that a kill cuts short is the driver's to end
    (`_end_rebase`)."""
    for root, info in _own_branches(loop, fx):
        info["taking"] = loop.git("rev-parse", "--verify", "--quiet",
                                  f"refs/heads/{info['branch']}", root=root,
                                  check=False)
    loop._save_state()
    took = loop._take_test_origin()
    for root, info in _own_branches(loop, fx):
        _end_rebase(loop, root, info)
        _up_to_out(loop, root, info)
    loop._save_state()
    if behind := delivery_repos._left(loop):
        raise FixesLeftOut("origin moved, and the driver could not take it "
                           "in: " + "; ".join(f"{root.name}, {why}"
                                              for root, why in behind))
    return took


def _up_to_out(loop, root: Path, info: dict) -> None:
    """The pass's branch on what origin has of it, where somebody pushed that
    from elsewhere and nothing else is left on the branch: what is followed is
    what the branch has out."""
    line = info["branch"]
    for sha in info["out"]:
        if not _in(loop, root, sha, line) and _in(loop, root, line, sha):
            loop.git(*(("merge", "--ff-only", sha)
                       if loop._current_branch(root) == line else
                       ("branch", "-f", line, sha)), root=root)


def _land_here(loop, fx: dict) -> None:
    """The fixes on each base, for good, in a project that does not push. One
    that somebody else committed on since the branch was cut leaves them
    out."""
    for root, info in _own_branches(loop, fx):
        if info["commits"]:
            base, line = info["base"], info["branch"]
            if theirs := slice_commits.log(loop, root, f"{line}..{base}"):
                raise FixesLeftOut(
                    f"{base} in {root.name} holds {_not_ours(theirs)}. The "
                    "fixes cannot go in as a fast-forward")
            loop.git("checkout", base, root=root)
            loop.git("merge", "--ff-only", line, root=root)


def _not_ours(theirs: list[Commit]) -> str:
    return (f"{len(theirs)} commit(s) that are not the fixes pass's: "
            + "; ".join(f"`{c.sha[:12]}` {c.subject}" for c in theirs[-5:]))
