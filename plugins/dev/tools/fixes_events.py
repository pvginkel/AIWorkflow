#!/usr/bin/env python3
"""What the operator reads in the close-out report once the fixes pass is over: a commit that did
not go out with the fixes, what the push command found, and what became of a failed rollout.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from pathlib import Path

import delivery_commands
import delivery_record
import put_aside
import slice_commits
from close_out_edits import strike_entry
from close_out_store import ReportError, find_by_headline
from fixes_branches import _is, _not_ours, _own_branches
from fixes_commits import _origins, _pushes
from project_command import tail as _tail


def _tell_beside(loop, fx: dict) -> None:
    """What somebody committed on a base while the pass was at work, in a repo
    of which it has something out: an event for the operator, who may have meant
    it to go out with the fixes. It went nowhere, and the base has parted from
    origin there."""
    for root, info in _own_branches(loop, fx):
        base, there = info["base"], _origins(loop, root, info)
        if not there or not info["out"]:
            continue
        theirs = slice_commits.log(loop, root, f"{there}..{base}",
                                   f"^{info['cut']}", f"^{info['branch']}"
                                   if _is(loop, root, info["branch"]) else
                                   f"^{info['out'][-1]}")
        headline = (f"{base} in {root.name} has commits that did not go out "
                    "with the fixes")
        if not theirs or find_by_headline(loop.slice_dir, "event", headline):
            continue
        loop._report(
            "Notable events", headline,
            f"It holds {_not_ours(theirs)}. They came there while the pass was "
            "at work. The pass pushes its own commits alone, so origin has the "
            f"fixes without them, and {base} has parted from origin there.",
            consequence="what they change is in this checkout alone.",
            proposal="close, where a run of another slice made them: it takes "
                     "origin in and pushes them itself. Push them, where they "
                     "are yours",
            provenance=f"witnessed — `git log origin/{base}..{base}`",
            labels=put_aside.LABELS)


def _tell_found(loop, fx: dict) -> None:
    """What the project's push command found across a push of the pass's that
    went out, by an exit other than 0, or by none where a stop fell while it
    ran: an entry for the operator, once a push. A run hands it to acceptance,
    and the pass has none. The pass names the entry at its end
    (`close_out_fixes.unasked`), since nobody reads the report for it by then."""
    for row in _pushes(loop, fx):
        ran = row["push"]
        if not row["pushed"] or not ran or ran["exit"] == 0:
            continue
        name, commit = Path(row["repo"]).name, row["commit"][:12]
        cut = ran.get("cut")
        ended = ("was cut off by a stop" if cut else
                 f"ended with {delivery_commands._exited(ran)}")
        headline = (f"The fixes went out to {name} at {commit}, and the command "
                    f"that pushed them {ended}")
        try:
            if find_by_headline(loop.slice_dir, "event", headline):
                continue        # followed again, or behind a stop
        except ReportError:
            pass                # `_report` says that it cannot be written
        loop._report(
            "Notable events", headline,
            f"The push is on origin. `{ran['cmd']}` looks at more than the "
            "push itself, and what it says of that is in its output alone: "
            "the fixes pass has no session that reads it.\n\nThe end of that "
            f"output:\n\n{_tail(ran['log'])}\n\nAll of it: "
            f"{ran['log']}, its files in {ran['dir']}.",
            consequence="where it names something on the stage that is still "
                        "wrong, nobody is on it.",
            proposal="close, where nothing it names is still so. Where "
                     "something is, a card for that",
            provenance=f"witnessed — `{ran['cmd']}`, "
                       + ("cut off by a stop of the pass" if cut else
                          delivery_commands._exited(ran)),
            labels=FOUND_LABELS)


# By which that entry comes to the operator (close_out_routes.py's table).
FOUND_LABELS = {"trigger": "fault", "impact": "severe", "signal": "silent"}


def _close_events(loop, fx: dict) -> None:
    """The events of the pass's failed rollouts struck, each with what became
    of it: the operator was asked about each, and nobody reads the report for
    them again."""
    last = {(row["repo"], row["commit"]): row for row in _pushes(loop, fx)}
    for eid, row in {row["event"]: last[row["repo"], row["commit"]]
                     for row in _pushes(loop, fx) if row.get("event")}.items():
        why = ("the same push, followed again, is delivered"
               if row["outcome"] == delivery_record.ALL else
               f"the operator went on over it: {row['went_on']}"
               if "went_on" in row else fx.get("reason") or "the pass is over")
        try:
            strike_entry(loop.slice_dir, eid, why, by="the run loop")
        except ReportError as e:
            loop.log(f"[fixes] {eid} not struck ({e})")
