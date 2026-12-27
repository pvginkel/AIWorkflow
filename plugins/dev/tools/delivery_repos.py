#!/usr/bin/env python3
"""The repos of a run, and what each would push: what it holds over its origin, whose that is, what
somebody else pushed out of it, and what it is owed.

A commit someone else pushed has a build too, so what a repo is owed goes by
every push that took the slice's commits out, the driver's and those that git's
log of origin's branch has beside them (`_take_in`). Whose a commit is,
slice_commits.py says.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

import check_table
import delivery_rollouts
import slice_commits
from delivery_order import _plan_order
from delivery_record import FOLLOW, PUSH, _last_push, _open_push, _record, _rounds
from delivery_rollouts import _close, _unseen


def _repos(loop, out: bool = False) -> list[tuple[Path, str]]:
    """The code repos of the run the plan does not hold, each with its base:
    those the plan's order names in that order, then the others by path. Given
    `out`, a held one that has something out too, by whoever pushed it: what
    that push started is still to be followed."""
    named = [root.resolve() for root in _plan_order(loop).roots]
    held = loop._held_roots()
    repos = [(root, base) for root, base in loop._touched_roots()
             if str(root) not in held or (out and (
                 _open_push(loop, root) or _hands(loop, root, base)
                 or _standing(loop, root, base)[1] == FOLLOW))]
    return sorted(repos, key=lambda repo: (
        named.index(repo[0].resolve()) if repo[0].resolve() in named
        else len(named)))


def _ahead(loop, root: Path, base: str) -> bool:
    """Whether what is to go out to `base` (`RunLoop._line`) holds commits
    `origin` does not, by the refs the last fetch left; a base origin has no
    branch of is ahead whole."""
    if not loop.git("rev-parse", "--verify", "--quiet", f"origin/{base}",
                    root=root, check=False):
        return True
    return loop.git("rev-list", "--count",
                    f"origin/{base}..{loop._line(root, base)}",
                    root=root) not in ("", "0")


def _going(loop) -> list[tuple[Path, str]]:
    return [(root, base) for root, base in _repos(loop)
            if _slices(loop, root, base)]


def _out_there(loop, root: Path, base: str) -> str:
    """The last commit of `base` that origin has: `base` itself, or, in a shared
    repo where another session's commits stand on what is out, the one below
    them."""
    return (loop.git("merge-base", f"refs/remotes/origin/{base}",
                     loop._line(root, base), root=root)
            if _ahead(loop, root, base)
            else _ends(loop, root, base)[1])


def seen(loop, root: Path) -> list[str]:
    """The commits of `root` the driver pushed, or saw standing there unpushed:
    what they hold is no news to it."""
    record = loop.state.get("delivery") or {}
    last = (record.get("unsettled") or {}).get(str(root))
    return [row["commit"] for rnd in _rounds(loop) for row in rnd["pushes"]
            if row["repo"] == str(root) and row["pushed"]] + (
        [last["commit"]] if last else [])


def _unpushed(loop, root: Path, base: str, *only: str) -> list[str]:
    """The commits `base` holds that origin lacks, by the last fetch; `only`
    is what else `git rev-list` goes by."""
    tip, line = _ends(loop, root, base)[0], loop._line(root, base)
    return loop.git("rev-list", *only,
                    f"origin/{base}..{line}" if tip else line,
                    root=root).split()


def _slices(loop, root: Path, base: str) -> bool:
    """Whether what `base` holds over its origin is the slice's to push. In a
    shared repo other sessions commit too, and push what they committed: there
    it is only where a commit of the slice's own is among it."""
    if not _ahead(loop, root, base):
        return False
    return not loop._is_shared(root) or bool(slice_commits.mine(
        loop, root, _unpushed(loop, root, base)))


def _since(loop, root: Path, base: str, was: str | None) -> list[str]:
    """The commits of the slice's that `base` holds and that were not there at
    `was`, on origin by now or not, whatever sha a rebase gave the others since;
    for a repo that was none of the run's by then, what origin lacks. In a repo
    that no session shares they are all but origin's."""
    new = slice_commits.came(loop, root, base, was) if was and loop.git_ok(
        "cat-file", "-e", f"{was}^{{commit}}", root=root) else \
        _unpushed(loop, root, base)
    if not loop._is_shared(root):
        return new
    mine = slice_commits.mine(loop, root, new)
    return [sha for sha in new if sha in mine]


def _hands(loop, root: Path, base: str) -> list[slice_commits.Push]:
    """The pushes that carry the slice and that no round has on record, the
    first one first: an operator's over a stop, a session's in a round of its
    own, another session's out of a shared repo. Once the slice is out in a repo
    that nobody shares, whatever is pushed there out of this checkout stands on
    it, and can be the cure of what its push started."""
    if loop._pass_repos is not None or not loop.cfg.follows:
        return []
    rows = {row["commit"] for rnd in _rounds(loop) for row in rnd["pushes"]
            if row["repo"] == str(root)
            and (row["pushed"] or row["outcome"] is None)}
    out, found = False, []
    for push in slice_commits.pushes(loop, root, base):
        if push.commit in rows:
            out = True
        elif (out and not loop._is_shared(root)) or slice_commits.mine(
                loop, root, slice_commits.carried(loop, root, push)):
            found.append(push)
            out = True
    late = slice_commits.beyond(loop, root, base, [
        *rows, *(push.commit for push in found)])
    return [*found, late] if late else found


def _take_in(loop, rnd: dict) -> None:
    """Each push that somebody else made (`_hands`), a row of the round's as one
    of the driver's own: the last one is followed next, and what it overtook
    behind it (`_unseen`)."""
    for root, base in loop._touched_roots():
        key = str(root)
        if key not in rnd.get("only", (key,)):
            continue
        for push in _hands(loop, root, base):
            _, last = _last_push(loop, root)
            if last is not None and last["outcome"] is None:
                last["pushed"] = last["pushed"] or loop.git_ok(
                    "merge-base", "--is-ancestor", last["commit"],
                    push.commit, root=root)
                _close(loop, last)
            rnd["pushes"].append({
                "repo": key, "base": base, "pushed": True, "push": None,
                "follow": None, "outcome": None, "from": push.before,
                "commit": push.commit, "by": "another hand"})
            _record(loop)["unsettled"].setdefault(
                key, {"from": push.before, "commit": push.commit})
            loop._save_state()
            loop.log(f"[delivery] {push.commit[:12]} of {root.name} was pushed "
                     "by another hand")


def _standing(loop, root: Path, base: str) -> tuple[str, str | None]:
    """(the commit `base` stands at, what the slice is owed there): the push of
    what origin lacks, the follow of what is out and came to no end yet, or
    None."""
    return (_ends(loop, root, base)[1],
            PUSH if _slices(loop, root, base) else
            FOLLOW if str(root) in (loop.state.get("delivery") or {}).get(
                "unsettled", ()) or _hands(loop, root, base) or any(
                    row["repo"] == str(root) for row in _unseen(loop))
            else None)


def _stands(loop) -> dict[str, list]:
    """Every repo of the run as it stands (`_standing`), kept in the record for
    what comes in after."""
    return {str(root): list(_standing(loop, root, base))
            for root, base in loop._touched_roots()}


def note(loop) -> None:
    """Each repo that holds commits of the slice's origin lacks, on record as
    owed a follow (`unsettled`), a held one too, as each step of the run lands
    something and in every pass of a round before anything else. A push out of
    this checkout is found by git's own log whatever stands here (`_hands`);
    this is for one that no log of this checkout has, a clone made anew among
    them.

    What origin has that came in since the full test run by another way than
    the driver's take goes on that run's record first
    (`RunLoop._note_origin_come`): from here on it stands among what the driver
    saw in the base."""
    for root, base in loop._touched_roots():
        if loop._pass_repos is None:
            loop._note_origin_come(root, base)
        unsettled = _record(loop)["unsettled"]
        waits = _slices(loop, root, base)
        loop._stand(root)
        if not waits:
            continue
        ends = dict(zip(("from", "commit"), _ends(loop, root, base),
                        strict=True))
        if unsettled.get(str(root)) != ends:
            unsettled[str(root)] = ends
            loop._save_state()


def stand(loop, root: Path | None = None, landing: dict | None = None
          ) -> None:
    """The run's row beside `root`, or beside every repo it works in
    (`check_table.keep`): as a start finds them, before a merge puts `landing`
    there, as each step lands something, and as a stop or the end leaves them. A
    run that an older plugin began gets its rows at its next start."""
    _record(loop)
    for each in [root] if root else [at for at, _ in loop._touched_roots()]:
        check_table.keep(loop, each, landing)


def _ends(loop, root: Path, base: str) -> tuple[str | None, str]:
    """(origin's commit or None, that of what goes out, `RunLoop._line`): the
    two ends of the range a push of `root` would carry."""
    return (loop.git("rev-parse", "--verify", "--quiet",
                     f"refs/remotes/origin/{base}", root=root, check=False)
            or None,
            loop.git("rev-parse", f"refs/heads/{loop._line(root, base)}",
                     root=root))


def _anything_owed(loop, rnd: dict | None = None) -> bool:
    """Whether a push or the wait for one is still to come, which is what the
    lease is for: a push of the driver's or, where the session delivers, of
    the session's, or a second look at a rollout that failed. With none of
    them, Acceptance takes it itself."""
    note(loop)
    return any(_standing(loop, root, base)[1]
               for root, base in _repos(loop, out=True)) or bool(
        rnd is not None and delivery_rollouts._again(loop, rnd))


def _left(loop, only: list[str] | None = None) -> list[tuple[Path, str]]:
    """The repos owed a push, of `only` where that is given, whose origin holds
    commits their base lacks, after the driver's take: each with why it left
    them out."""
    out = []
    for root, base in _going(loop):
        tip, _ = _ends(loop, root, base)
        if tip is None or (only is not None and str(root) not in only) \
                or loop.git_ok("merge-base", "--is-ancestor", tip,
                               loop._line(root, base), root=root):
            continue
        why = next((row["why"] for row in
                    reversed(loop.state.get("test_origin") or [])
                    if row["repo"] == str(root) and row["how"] == "left"),
                   "the driver takes no origin in this project")
        out.append((root, why))
    return out


def _report_holds(loop) -> None:
    """The repos the plan holds with commits of the slice's, once the others
    are out, as the push check reports them."""
    for root, why in _held_back(loop):
        loop._report_hold(root, why)


def _left_behind(loop, root: Path, base: str) -> bool:
    """Whether origin holds commits `base` lacks."""
    tip, _ = _ends(loop, root, base)
    return tip is not None and not loop.git_ok(
        "merge-base", "--is-ancestor", tip, loop._line(root, base), root=root)


def _held_back(loop) -> list[tuple[Path, str]]:
    """The repos the plan holds that have commits origin lacks, each with its
    reason. One held after its push went out holds nothing back."""
    held = loop._held_roots()
    return [(root, held[str(root)]) for root, base in loop._touched_roots()
            if str(root) in held and _slices(loop, root, base)]
