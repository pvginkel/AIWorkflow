#!/usr/bin/env python3
"""Delivery on record: state.json's `delivery`, its rounds and their pushes, and the words it is
written in: how a round ended, how a push did, and what a repo is owed.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

# How a round ended (`outcome`): each push followed to its end; the last one's
# rollout failed; the acceptance session pushes; the project does not push;
# or the run has something to write first.
ALL, FAILED, BY_AGENT, KEPT, BACK = (
    "delivered", "rollout_failed", "agent", "kept", "back")
# And how a push did: followed to its end, or pushed with nothing to follow it
# by; its build red, with something still to be done about it, or accepted by
# the operator's ruling; its rollout failed; one a later push of the repo
# overtook before it was followed; and one that did not go out.
PUSHED, RED, ACCEPTED, OVERTAKEN, NOT_PUSHED = (
    "pushed", "build_red", "red_accepted", "overtaken", "not_pushed")
# The outcomes that end what a repo's commits are owed.
SETTLED = (ALL, PUSHED, ACCEPTED, FAILED)
# What a repo is owed (`_owed`): the push itself, the wait on one that is out,
# or that wait afresh, on a commit whose build went red.
PUSH, FOLLOW, AFRESH = "push", "follow", "afresh"


def _record(loop) -> dict:
    """`unsettled` is, per repo, the two ends of the range a push of it would
    have carried when the driver last saw commits of the slice's there that
    origin lacked (`note`): there until a push that carries them is followed to
    its end, whoever made that push."""
    return loop.state.setdefault(
        "delivery", {"gate_runs": 0, "gates": {}, "unsettled": {},
                     "rounds": []})


def _rounds(loop) -> list[dict]:
    held = loop.state.get("delivery")
    return held["rounds"] if isinstance(held, dict) else []


def _merged(loop) -> int:
    return sum(1 for ps in loop.state["phases"].values()
               if ps.get("status") == "merged")


def _push_of(rnd: dict, run: dict) -> dict | None:
    """The push whose build the red `run` of this round is, None for a run of
    its gate. A build's rows have the log of the command that followed it."""
    logs = {row["log"] for row in run["results"] if "build" in row}
    return next((row for row in rnd["pushes"]
                 if (row["follow"] or {}).get("log") in logs), None)


def _last_push(loop, root: Path) -> tuple[dict, dict] | tuple[None, None]:
    """The last push of `root` on record, and the round it was made in."""
    return next(((rnd, row) for rnd in reversed(_rounds(loop))
                 for row in reversed(rnd["pushes"])
                 if row["repo"] == str(root)), (None, None))


def _open_push(loop, root: Path) -> bool:
    """Whether a push of `root` went out and has not been followed to its
    end."""
    _, row = _last_push(loop, root)
    return row is not None and row["pushed"] and row["outcome"] is None
