#!/usr/bin/env python3
"""The fixes pass's round of Delivery, and where it goes another way than the run's (`PASS`).

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

import delivery_checks
import delivery_gate
import delivery_push
import delivery_record
import delivery_repos
import delivery_road
import delivery_rounds
import delivery_turns
from fixes_branches import _land_here, _onto_branches, _onto_origin
from fixes_commits import _read
from fixes_questions import _ask_build, _ask_push, _ask_rollout, _check_hold, _hold, _or_left_out
from fixes_reds import _build_red, _gate_red
from loop_errors import Bailout, FixesLeftOut

# How a round of the pass's ends beside Delivery's own ways (delivery_record.py):
# what was not on origin left out.
LEFT = "left_out"


def _round(loop, fx: dict) -> None:
    """The pass's round of Delivery (delivery.deliver has the run's), which
    stays open over a stop. It differs in four things. It takes a moved origin
    whatever `take_origin` says, since nobody else would, and the gate runs
    again over what that brought, with no full test run. The project's own
    commands deliver, or a plain push does, also where the plan had the slice
    delivered by hand: the pass has no session to do it. It has no plan to look
    at. And a red goes `PASS`'s way.

    With what is not on origin left out, it is the round of what is out alone:
    nothing is owed before a push any more, and there is none but the empty
    commit by which the operator has a red build made again."""
    rnd = _taken_up(loop, fx)
    over = False
    while not over:
        over = _go_over(loop, fx, rnd)


def _taken_up(loop, fx: dict) -> dict:
    """The round, opened or taken up over a stop: the reds of the run's own
    gates behind it, a rollout that had failed to be looked at again, and
    origin's commits taken in."""
    rnd = delivery_rounds._open_round(loop)
    if rnd.get("pass") is None:
        rnd["pass"] = "fixes"
        for gate in delivery_record._record(loop)["gates"].values():
            gate.pop("gate_red", None)      # the run's last, and answered
    _look_again(loop, rnd)
    if loop._push_on():     # a stop can stand for days: before the first gate
        _onto_origin(loop, fx)
    return rnd


def _go_over(loop, fx: dict, rnd: dict) -> bool:
    """One pass over the steps, up to the first push it makes or follows:
    whether the round is over."""
    delivery_rounds._first_table(loop, rnd)
    _read(loop, fx)
    left = bool(fx.get("reason"))
    if loop._push_on():     # on record before a stop, over which another
        delivery_repos._anything_owed(loop)       # hand may push
    going = not left or bool(delivery_repos._going(loop))
    stood = {key: info["tip"] for key, info in loop._pass_repos.items()}
    read: dict[str, str] | None = {}
    if not left:
        _hold(loop, fx)
        _ask_push(loop, fx)
    if going:
        _onto_branches(loop, fx)
    loop._fixes_setup()     # what runs a suite from here on finds it so
    if going:
        read = _gate_and_checks(loop, fx, rnd, stood)
        if read is None:
            return False
    if not loop._push_on():
        _land_here(loop, fx)
        loop.log("[fixes] the project does not push — the fixes stay local")
        delivery_rounds._over(loop, rnd, delivery_record.KEPT)
        return True
    if _onto_origin(loop, fx):
        return False
    if delivery_repos._anything_owed(loop) and loop.devlock.configured \
            and not loop.devlock.held:
        loop._acquire_devlock("fixes delivery")
        return False            # origin may have moved up to here
    owed_ = delivery_turns._next(loop, rnd)
    if owed_ is None:
        _end(loop, fx, rnd)
        return True
    root, base, row = owed_
    if row is None and not delivery_checks._as_read(loop, root, base, stood, read):
        return False            # the gate and the checks come first
    if delivery_push._send(loop, rnd, root, base, row, PASS) == delivery_record.FAILED:
        _ask_rollout(loop, fx, rnd["pushes"][-1])
    return False


def _gate_and_checks(loop, fx: dict, rnd: dict, stood: dict
                     ) -> dict[str, str] | None:
    """The gate and the project's checks on the trees as they `stood`: what the
    checks read (`delivery_checks._checks`), or None where the round passes over
    it all again, behind a fix or a gate past its time."""
    try:
        if delivery_gate._gate(loop, rnd, PASS) == delivery_road.FIXED:
            return None
    except Bailout as late:
        if late.reason != "timeout":
            raise _or_left_out(loop, fx, late) from None
        _late(loop, rnd, stood, late.details)
        return None
    return delivery_checks._checks(loop, rnd, PASS)


def _end(loop, fx: dict, rnd: dict) -> None:
    """The round over, with nothing owed any more: what was not on origin left
    out, a rollout failed that the operator went on over, or all of it out."""
    failed = any("went_on" in row and row["outcome"] == delivery_record.FAILED
                 for row in rnd["pushes"])
    delivery_rounds._over(loop, rnd, LEFT if fx.get("reason") else
                          delivery_record.FAILED if failed else delivery_record.ALL,
                          fx.get("reason"))


def _look_again(loop, rnd: dict) -> None:
    """The push whose rollout failed as the pass stopped, followed once more
    unless the operator went on over it: a rollout that was late, or that was
    put right since, reads as delivered then."""
    for row in rnd["pushes"][-1:]:
        if row["outcome"] == delivery_record.FAILED and "went_on" not in row:
            delivery_record._record(loop)["unsettled"][row["repo"]] = {
                "from": row["from"], "commit": row["commit"]}
            loop._save_state()


def _late(loop, rnd: dict, stood: dict, details: str) -> None:
    """A gate past its time, once more on the same trees, and then the fixes
    are left out."""
    if stood in rnd.setdefault("late", []):
        raise FixesLeftOut("the fixes were made, and the gate timed out on "
                           f"them twice ({details})")
    rnd["late"].append(stood)
    loop._save_state()
    loop.log("[fixes] the gate timed out with the fixes — once more on the "
             f"same tree before they are left out ({details})")


PASS = delivery_road.Road(_gate_red, _build_red, _check_hold, _ask_build)
