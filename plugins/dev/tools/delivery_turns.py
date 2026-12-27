#!/usr/bin/env python3
"""Whose turn it is: the next repo that is owed something, and what goes out before it. That is an
answer to a rollout that failed, or the fix of a red build that is in another repo.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

import delivery_rollouts
import red_run
import slice_commits
from delivery_order import _plan_order
from delivery_push import _on_origin, _refused
from delivery_record import (
    AFRESH,
    FAILED,
    FOLLOW,
    OVERTAKEN,
    PUSH,
    RED,
    _last_push,
    _push_of,
    _record,
)
from delivery_red_build import _asks, _reds
from delivery_repos import _out_there, _repos, _since, _slices, _standing, _unpushed
from delivery_rollouts import _close
from loop_errors import Bailout


def _answers(loop, failed: dict) -> list[str]:
    """The repos that hold somebody's answer to the failed rollout the round
    `failed` ended on: what a phase or a person committed there since
    (`_remedies`), and a push somebody made since. Each has to go out, or to be
    followed, to be one; no other repo's turn has come. What another session of
    the run's committed is no answer, a page of docs above all, nor what others
    commit in a shared repo."""
    out = []
    for root, base in _repos(loop, out=True):
        was, owed = (failed.get("stood") or {}).get(str(root), (None, None))
        now = _standing(loop, root, base)[1]
        if now and (now == FOLLOW != owed or _remedies(
                loop, root, base, was, _since_round(loop, failed))):
            out.append(str(root))
    return out


def _since_round(loop, rnd: dict) -> list[str]:
    """The phases that merged since the round `rnd` began."""
    return [pid for pid, ps in loop.state["phases"].items()
            if ps.get("status") == "merged"][rnd["merged"]:]


def _remedies(loop, root: Path, base: str, was: str | None,
              phases: list[str]) -> set[str]:
    """The commits in `root` that can mend what went wrong while its base stood
    at `was`: they came in since, and one of `phases` made them or nobody of the
    run did, so that a person has. What the docs, the wrap-up or a test-fixer
    committed since mends nothing."""
    new = _since(loop, root, base, was)
    theirs = slice_commits.shas(loop, root, slice_commits.made(loop, phases))
    return slice_commits.same(loop, root, theirs, new) | (
        set(new) - slice_commits.mine(loop, root, new, found=False))


def _next(loop, rnd: dict) -> tuple[Path, str, dict | None] | None:
    """The first repo in the push order that is owed something: (it, its base,
    its push to follow, or None where it is owed the push itself). None where
    nothing is.

    A commit whose build went red is followed afresh once nothing of its own
    repo's is left to push: a phase that found nothing to change there, one
    whose fix went into another repo, what a `blocked` test-fixer named put
    right, or the build the operator asked for. A fix in another repo goes out
    ahead of whatever that repo is owed itself (`_fix_first`).

    Once everything is out, a push that nobody followed to its end, and a rollout
    that failed in a round before this one, are looked at (`_again`)."""
    for root, base in _repos(loop, out=True):
        if str(root) not in rnd.get("only", (str(root),)):
            continue
        owed, row = _owed(loop, rnd, root, base)
        if owed is None:
            continue
        if owed != FOLLOW and (first := _fix_first(loop, rnd, root)):
            return first
        if owed != AFRESH:
            return root, base, row
        return root, base, _afresh(loop, rnd, root, base, row)
    if row := delivery_rollouts._again(loop, rnd):
        root, base = Path(row["repo"]), row["base"]
        _record(loop)["unsettled"][row["repo"]] = {
            "from": row["from"], "commit": row["commit"]}
        return root, base, _afresh(loop, rnd, root, base, row)
    return None


def _afresh(loop, rnd: dict, root: Path, base: str,
            row: dict | None) -> dict:
    """A push to follow for a commit that is on origin and was not followed to
    its end, `row` the repo's last push: that same commit's again, with what
    the command that pushed it said, or, where origin has gone on, that of
    whoever pushed what it holds of the base now."""
    head = _out_there(loop, root, base)
    was = row if row is not None and row["pushed"] else {}
    failed = was.get("outcome") == FAILED
    if was.get("commit") == head or was.get("outcome") in (FAILED, OVERTAKEN):
        head = was["commit"]
        mine = {key: was[key] for key in ("from", "commit", "by", "push")
                if key in was}
    else:
        seen = _record(loop)["unsettled"][str(root)]
        mine = {"from": seen["from"], "commit": head, "by": "another hand"}
    fresh = {"repo": str(root), "base": base, "pushed": True,
             "push": None, "follow": None, "outcome": None, **mine}
    rnd["pushes"].append(fresh)
    loop._save_state()
    loop.log(f"[delivery] {head[:12]} of {root.name} is on origin"
             + (", pushed by another hand" if "by" in fresh else "")
             + (", and its rollout failed: looked at again now that the rest "
                "is out" if failed else
                ", and a later push overtook it before it was followed: "
                "followed now" if was.get("outcome") == OVERTAKEN else
                ", and was not followed to a green build: followed now"))
    return fresh


def _owed(loop, rnd: dict, root: Path, base: str
          ) -> tuple[str | None, dict | None]:
    """What `root` is owed, and its last push. A push on record with no
    outcome is closed here where a later commit overtook it, or where the round
    it is of is over: its commit is then followed afresh, as a push of this
    round, by which alone an answer or a test-fixer finds the build a red is
    of. Origin is asked about one a stop fell behind."""
    _, row = _last_push(loop, root)
    held = str(root) in loop._held_roots()
    more = _slices(loop, root, base)
    if row is not None and row["outcome"] is None:
        if not row["pushed"]:
            while (out := _on_origin(loop, root, row)) is None:
                _refused(loop, rnd, root, base, "nobody can say whether the "
                         "push went out", "origin could not be reached")
            row["pushed"] = out     # a stop fell between the two
            loop._save_state()
            more = _slices(loop, root, base)
        if row["pushed"] and (held or not more) and any(
                row is mine for mine in rnd["pushes"]):
            return FOLLOW, row
        _close(loop, row)
    if more:
        return (None if held else PUSH), None
    if str(root) in _record(loop)["unsettled"]:
        return AFRESH, row
    return None, row


def _menders(loop, reds: list[tuple[dict, dict]]) -> list[str]:
    """The phases that can hold the fix of a build that has been red since the
    first of `reds`: each that merged since, but for a red phase of another
    red."""
    runs = {run["run"] for rnd, red in reds for run in rnd["reds"]
            if _push_of(rnd, run) is red}
    return [pid for pid in _since_round(loop, reds[0][0])
            if (rec := red_run.phase(loop.state, pid)) is None
            or rec["sweep"] in runs]


def _fix_first(loop, rnd: dict, root: Path
               ) -> tuple[Path, str, dict | None] | None:
    """The repo that goes out before `root` is owed anything more, as `_next`
    gives it: `root`'s build is red and the fix is in that repo, a phase's or one
    that somebody committed there by hand (`_remedies`), and has come to no good
    end there yet: it is still to be pushed or followed, or its own build is red.
    No build of `root`'s is green without it, so it goes first whatever the
    plan's order says. The fix is looked for from the first of `root`'s red
    builds in a row on: a later look at the same red finds it there already.

    What else is unpushed there goes out with it, but where somebody put the fix
    on origin alone: then that push is followed first. Where the plan has `root`
    ahead of that repo, those commits may need the build that is red, which is
    what the order is for: then the operator is asked once
    (`_ask_order`)."""
    reds = _reds(loop, root)
    if not reds or loop._pass_repos is not None:
        return None
    phases = _menders(loop, reds)
    order = [named.resolve() for named in _plan_order(loop).roots]
    for other, base in _repos(loop, out=True):
        if other == root or str(other) not in rnd.get("only", (str(other),)):
            continue
        was = (reds[0][1].get("stood") or {}).get(str(other), (None, None))[0]
        if not (fix := _remedies(loop, other, base, was, phases)):
            continue
        ahead = _unpushed(loop, other, base, "--no-merges")
        _, last = _last_push(loop, other)
        if fix.isdisjoint(ahead) and not (
                last and last["pushed"] and last["outcome"] == RED):
            # it is out already, and the rest of that repo has its own turn
            if last and last["pushed"] and last["outcome"] is None:
                return other, base, last if any(
                    last is mine for mine in rnd["pushes"]) else _afresh(
                        loop, rnd, other, base, last)
            continue
        owed, row = _owed(loop, rnd, other, base)
        if owed is None:
            continue
        since = _since(loop, other, base, was)
        rest = [sha for sha in ahead if sha not in since
                and (not loop._is_shared(other)
                     or slice_commits.mine(loop, other, [sha]))]
        here = order.index(root.resolve()) if root.resolve() in order else None
        there = order.index(other.resolve()) if other.resolve() in order \
            else len(order)
        if rest and here is not None and here < there and not any(
                str(other) in red.get("ahead_of_order", ())
                for _, red in reds):
            _ask_order(loop, root, reds[-1][1], other,
                       [sha for sha in ahead if sha in fix], rest)
        loop.log(f"[delivery] {other.name} comes before {root.name}, whose "
                 "build is red: it holds the fix")
        return other, base, (_afresh(loop, rnd, other, base, row)
                             if owed == AFRESH else row)
    return None


def _ask_order(loop, root: Path, red: dict, other: Path, fix: list[str],
               rest: list[str]) -> None:
    """Stop the run where what can be the `fix` of `root`'s red build is in
    `other`, with commits that the plan's order has go out after `root` (exit
    4). It costs no stop more: `other`'s push starts no build of `root`'s, so
    the run would stop on that red build behind it, and here the answer is given
    for both (`asked`, by which the resume has it built again). A plain resume
    is the recommendation."""
    def named(shas: list[str]) -> str:
        return "\n".join(
            "- " + loop.git("log", "-1", "--format=%s (`%h`)", sha, root=other)
            for sha in shas[:10]) + (f"\n- and {len(shas) - 10} more"
                                     if len(shas) > 10 else "")

    count = f"{len(rest)} other commit{'s' if len(rest) > 1 else ''}"
    # a phase was made for the red; what a person committed says not why
    phased = slice_commits.mine(loop, other, fix, found=False)
    what = ("Its fix was committed in" if phased else
            "Since then somebody committed what may be its fix in")
    those = "that one commit" if len(fix) == 1 else "those commits"
    stop = Bailout(
        "delivery_red", question=True,
        details=f"the build of {red['commit'][:12]} in {root} is red, and "
                f"{'its fix' if phased else 'what may be its fix'} is in "
                f"{other}, unpushed ({', '.join(sha[:12] for sha in fix)}), "
                f"with {count} of the slice's "
                f"that plan.md's `## Push order` has go out after {root.name}. "
                f"The resume pushes {other.name} first, unless the fix is on "
                f"origin by then, and has {root.name} built again.",
        asks=[{
            "kind": "decision",
            "headline": f"Push {other.name} ahead of {root.name}, whose build "
                        "waits for a fix there",
            "body": f"The build of {root.name} is red. {what} "
                    f"{other.name}:\n\n{named(fix)}\n\n"
                    f"No build of {root.name} is green before its fix is on "
                    "origin. The plan has "
                    f"{root.name} go out and build first, and {other.name} "
                    f"holds {count} that would go out with it.\n\n"
                    f"I recommend pushing {other.name} first: it is the one "
                    "way that needs nothing of you. What it takes along may "
                    f"need the build of {root.name} that is still to come. "
                    "Its rollout then fails until that build is out, and that "
                    "costs one more round of acceptance.\n\n"
                    f"What {other.name} would take along:\n\n{named(rest)}",
            "options": [
                {"label": f"Push {other.name} first",
                 "line": f"All of it goes out, ahead of the plan's order. Then "
                         f"the driver has {root.name} built again."},
                {"label": "I push the fix alone",
                 "line": f"You put {those} ("
                         + ", ".join(f"`{sha[:12]}`" for sha in fix)
                         + f") on {other.name}'s origin. "
                         f"The driver then has {root.name} built again, and "
                         f"the rest of {other.name} goes out after it."},
                {"label": "Stop the slice",
                 "line": f"The run stays stopped here, with {root.name}'s push "
                         "on origin and its build red."}],
            "recommend": f"Push {other.name} first"}])
    # saved with the bail's own record: a run killed before that asked nobody
    red.setdefault("ahead_of_order", []).append(str(other))
    _asks(loop, red)
    raise stop
