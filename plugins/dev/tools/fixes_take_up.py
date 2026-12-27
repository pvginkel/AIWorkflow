#!/usr/bin/env python3
"""The fixes pass over a stop: its repos left as whoever works there next needs them, and, as its
command takes it up, what became of them meanwhile and a test-fixer's round that was left open.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

import contextlib
from pathlib import Path

import delivery_gate
import over_a_stop
import slice_commits
from fixes_branches import _catch_up, _dirty, _end_rebase, _is, _onto_branches, _own_branches
from fixes_commits import _fixing, _in, _origins, _pushes, _read
from loop_errors import Bailout, FixesLeftOut
from slice_commits import SURE, match


def _look(loop, fx: dict) -> None:
    """What became of the pass's repos over a stop, before anything is done:
    a rebase that a kill cut short is ended, origin is fetched, a push that
    nobody saw the end of is asked about, and the commits are found again
    (`_read`)."""
    for root, info in _own_branches(loop, fx):
        _end_rebase(loop, root, info)
        if "out" not in info:
            _adopt(loop, root, info)
    for key in fx["repos"] if loop._push_on() else ():
        try:
            loop._fetch_origin(Path(key))
        except Bailout as e:
            loop.log(f"[fixes] origin not fetched in {Path(key).name}: "
                     + " ".join(e.details.split())[:300])
            continue
        for row in _pushes(loop, fx):
            if row["repo"] == key and row["outcome"] is None:
                row["pushed"] = row["pushed"] or _in(
                    loop, Path(key), row["commit"],
                    f"refs/remotes/origin/{row['base']}")
    _read(loop, fx)
    for root, info in _own_branches(loop, fx):
        # deleted by a pass that was cut short at its end
        if info["commits"] and not _is(loop, root, info["branch"]):
            loop.git("branch", info["branch"],
                     info["out"][-1] if info["out"] else info["base"],
                     root=root)


def _adopt(loop, root: Path, info: dict) -> None:
    """A pass that an older plugin had taken into its base: its commits, as
    the base has them by now, go back to the branch."""
    base, there = info["base"], _origins(loop, root, info)
    if not (there and _is(loop, root, info["branch"])):
        return
    held = slice_commits.log(loop, root, f"{there}..{base}")
    mine = [c for sha, _ in info["commits"]
            for c in slice_commits.log(loop, root, "-1", sha)]
    if held and mine and len(match(mine, held, SURE)) == len(mine) == len(held):
        if loop._current_branch(root) != base:
            loop.git("checkout", base, root=root)
        loop.git("branch", "-f", info["branch"], base, root=root)
        loop.git("checkout", info["branch"], root=root)
        loop.git("branch", "-f", base,
                 loop.git("merge-base", there, base, root=root), root=root)


def _take_up(loop, fx: dict) -> None:
    """Each repo of the pass on its branch, and the test-fixer's round a stop
    left open there finished. With the fixes left out neither is wanted: what
    is out is followed whatever is checked out, and nothing of that round is to
    go out."""
    if fx.get("reason"):
        _looked(loop)
        loop._drop_reattach()
        return
    for root, info in _own_branches(loop, fx):
        base = info["base"]
        if info["commits"] and not info["out"] and loop._push_on() \
                and not _in(loop, root, info["cut"],
                            f"refs/remotes/origin/{base}"):
            raise FixesLeftOut(
                f"{base} in {root.name} held commits origin/{base} lacks when "
                "the fixes branch was cut, and the pass pushes its own alone")
    _onto_branches(loop, fx)
    was = loop.state.get("stood") or {}
    for root in map(Path, _fixing(loop)):
        # what came in beside the round's own work, or, after a kill, may have
        stood = was.get(str(root))
        if loop._worktree_dirty(root):
            if stood and not (over_a_stop.a_rounds(loop, root)
                              and over_a_stop.as_left(loop, root, stood)):
                raise _dirty(root)
            if not stood:
                over_a_stop.aside(loop, root)
        info = fx["repos"].get(str(root)) or {}
        over_a_stop.fixer(loop, root, info.get("branch")
                          or loop._base_branch(root), stood)
    _looked(loop)
    if _fixing(loop):       # a session goes back to its work there
        loop._fixes_setup()
    delivery_gate.finish_open_round(loop)
    for root, info in _own_branches(loop, fx):
        if info["commits"] and loop._worktree_dirty(root):
            raise _dirty(root)


def _looked(loop) -> None:
    """What came in over the stop is seen to: how this driver leaves the repos
    is its own to say from here on. Where it stops before that, what the one
    before it took down stands."""
    loop.state.pop("stood", None)
    loop._looked = True


def _stand_down(loop, fx: dict) -> None:
    """A stop: each repo back on its base, for whoever works there next. One
    with a test-fixer's round open, or with edits in its tree, stays as it is
    for the command that takes the pass up. Never a failure."""
    fixing = _fixing(loop)
    for root, info in _own_branches(loop, fx):
        with contextlib.suppress(Bailout, OSError):
            if str(root) not in fixing \
                    and loop._current_branch(root) == info["branch"] \
                    and not loop._worktree_dirty(root):
                _catch_up(loop, root, info)
                loop.git("checkout", info["base"], root=root)
