#!/usr/bin/env python3
"""How a push ended, and the rollouts that failed: which of them nobody has seen come through, which
pushes are to be looked at again, and the entry that each failure has in the close-out report.

**How a push ended says that of its own commit alone.** A command that follows
one exits 0 as well where there was nothing to build, so a push of docs is no
word on the one before it. A rollout that failed is over once a look at that
very commit says so (`_broken`), and one that a later push overtook before it
was followed is looked at behind that push (`_unseen`).

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

from close_out_edits import add_note, strike_entry, unstrike_entry
from close_out_store import ReportError, _read_store, find_by_headline
from delivery_commands import BUILD_RED, _exited
from delivery_record import (
    ALL,
    BY_AGENT,
    FAILED,
    KEPT,
    NOT_PUSHED,
    OVERTAKEN,
    RED,
    SETTLED,
    _record,
    _rounds,
)
from project_command import tail as _tail


def _known_red(loop, rnd: dict) -> None:
    """A build of the round's that a stop fell behind once it was known to be
    red, put down as that as the round ends: no other push of its repo's may
    come to close it."""
    for row in rnd["pushes"]:
        if row["outcome"] is None \
                and (row["follow"] or {}).get("exit") == BUILD_RED:
            _ended(loop, row, RED)


def _broken(loop) -> list[dict]:
    """The rollouts that failed and that nobody has seen come through since, one
    a repo: the last of its pushes to fail, whose look covers those before it.
    It is over once that very commit is followed to a good end. A later push's
    good end says nothing of it, since there may have been nothing to build. In
    the fixes pass its own alone: the run's was put to the operator."""
    last: dict[str, dict] = {}
    rounds = _rounds(loop) if loop._pass_repos is None else \
        _rounds(loop)[loop.state["fixes"].get("rounds_before", 0):]
    for rnd in rounds:
        for row in rnd["pushes"]:
            was = last.get(row["repo"])
            if row["pushed"] and row["outcome"] == FAILED:
                last[row["repo"]] = row
            elif was and row["outcome"] == ALL \
                    and row["commit"] == was["commit"]:
                del last[row["repo"]]
    return list(last.values())


def broken(loop) -> bool:
    """Whether the stage is still behind a rollout that failed, by the last
    that was seen of it."""
    return bool(_broken(loop))


def _unlooked(loop) -> dict | None:
    """The round that ended on a failed rollout nobody has looked at yet: a
    stop came before the acceptance session, or ended it. That session comes
    first then, and the repos still to be pushed after it. None once a session
    has looked, or once every such rollout came through."""
    for rnd in reversed(_rounds(loop)):
        if "tested" in rnd or rnd["outcome"] in (ALL, BY_AGENT, KEPT):
            return None
        if rnd["outcome"] == FAILED:
            return rnd if _broken(loop) else None
    return None


def _failed_in(loop, rnd: dict) -> list[dict]:
    """The rollouts that this round saw fail, a second time among them."""
    mine = [id(row) for row in rnd["pushes"]]
    return [row for row in _broken(loop) if id(row) in mine]


def _seen_failing(loop, rnd: dict) -> bool:
    """Whether the rollout this round saw fail last had failed in one before:
    then it is no news, and every other broken one is looked at again too
    before the round is over."""
    last = rnd["pushes"][-1]
    return any(row["outcome"] == FAILED and (row["repo"], row["commit"])
               == (last["repo"], last["commit"])
               for was in _rounds(loop) if was is not rnd
               for row in was["pushes"])


def _again(loop, rnd: dict) -> dict | None:
    """A push to be looked at once more now that whatever else was to go out
    has: one that nobody followed to its end (`_unseen`), or one whose rollout
    failed in a round before this one, of which one of those pushes, or a phase,
    may have been the cure. Such a look starts no build, and says at once that
    the stage is well. A repo that the plan holds has it too: what is out there
    is out."""
    mine = [id(row) for row in rnd["pushes"]]
    repos = {str(root) for root, _ in loop._touched_roots()}
    return next((row for row in [
                    *_unseen(loop), *(row for row in _broken(loop)
                                      if id(row) not in mine)]
                 if row["repo"] in repos and loop.cfg.delivery_for(Path(row["repo"])).follow), None)


def _unseen(loop) -> list[dict]:
    """The pushes that a later one of their repo overtook before they were
    followed, the last one first. The end of the later one is no word on them:
    a page of docs builds nothing. None in the fixes pass, where the operator
    can have answered for one."""
    if loop._pass_repos is not None:
        return []
    rows = [row for rnd in _rounds(loop) for row in rnd["pushes"]
            if row["pushed"]]
    ended = {(row["repo"], row["commit"]) for row in rows
             if row["outcome"] in (*SETTLED, RED)}
    return [row for row in reversed(rows) if row["outcome"] == OVERTAKEN
            and (row["repo"], row["commit"]) not in ended]


def _rollout_entry(loop, row: dict, kind: str, headline: str,
                   consequence: str, proposal: str | None = None) -> None:
    """The entry of the push `row`, whose rollout failed, one a commit, known by
    what the push before it has on record, since its headline can be amended. A
    second look that found no more is a note on it, and puts it back where
    somebody struck it for a cure that was none. Where that strike is the
    operator's own answer it stands, and the failure has a new entry."""
    if row.get("event"):
        return
    name, commit = Path(row["repo"]).name, row["commit"][:12]
    ran = row["follow"]
    again = (f"`{ran['cmd']}` was run again on the same push once what "
             "else there was to push was out, and the rollout has "
             f"still not come through (output: {ran['log']})")
    eid = next((was["event"] for rnd in reversed(_rounds(loop))
                for was in reversed(rnd["pushes"]) if was.get("event")
                and (was["repo"], was["commit"])
                == (row["repo"], row["commit"])), None)
    try:
        if eid is None:
            # a stop can fall between the entry and the row's record of it
            eid = find_by_headline(loop.slice_dir, kind, headline)
        elif _struck(loop, eid):
            unstrike_entry(loop.slice_dir, eid, "the run loop", again)
        else:
            add_note(loop.slice_dir, eid, "the run loop", f"{again}.")
    except ReportError:
        eid, headline = None, f"{headline}, seen again behind a later push"
    row["event"] = eid or loop._report(
        kind, headline,
        f"The slice's push of `{commit}` in {name} is on origin with its "
        f"build green, and `{ran['cmd']}` says that its rollout failed or did "
        f"not come (output: {ran['log']}).\n\nThe end of that output:\n\n"
        + _tail(ran["log"]),
        consequence=consequence, proposal=proposal,
        provenance="witnessed — the project's command that follows a push, "
                   f"{_exited(ran)}")
    loop._save_state()


def _came_through(loop, row: dict) -> None:
    """The push `row` came to a good end: where its rollout had failed, what
    that left for the operator is struck, and no other push's entry
    (`_broken`). The fixes pass strikes its own at its end, and a run's entry
    was answered by then."""
    if loop._pass_repos is None:
        _strike_rollouts(loop, row, why=(
            f"the rollout came through: `{(row['follow'] or {}).get('cmd')}` "
            f"says that {Path(row['repo']).name} at {row['commit'][:12]} is "
            "delivered"))


def _strike_rollouts(loop, row: dict, why: str, but: bool = False) -> None:
    """The entry of the failed rollout of `row`'s commit struck, or, given `but`,
    those of its repo's other commits."""
    for eid in dict.fromkeys(
            was["event"] for rnd in _rounds(loop) for was in rnd["pushes"]
            if was["repo"] == row["repo"] and was.get("event")
            and (was["commit"] != row["commit"]) is but):
        try:
            if _struck(loop, eid):
                continue
            strike_entry(loop.slice_dir, eid, why, by="the run loop")
            loop.log(f"[delivery] close-out {eid} struck: {why}")
        except ReportError as e:
            loop.log(f"[delivery] close-out {eid} not struck ({e})")


def _struck(loop, eid: str) -> bool:
    return any(entry["id"] == eid and entry.get("strike")
               for entry in _read_store(loop.slice_dir)["entries"])


def _close(loop, row: dict) -> None:
    """The end of a push that a later one overtook, or whose round is over."""
    _ended(loop, row, NOT_PUSHED if not row["pushed"] else
           RED if (row["follow"] or {}).get("exit") == BUILD_RED else OVERTAKEN)


def _ended(loop, row: dict, outcome: str) -> None:
    if outcome == ALL:      # first: a stop between the two has it followed again
        _came_through(loop, row)
    row["outcome"] = outcome
    if outcome in SETTLED:
        _record(loop)["unsettled"].pop(row["repo"], None)
    loop._save_state()
