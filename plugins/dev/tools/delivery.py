#!/usr/bin/env python3
"""Delivery: the slice's one push, by the driver, and what the push started
followed to its end (${CLAUDE_PLUGIN_ROOT}/docs/run-delivery.md § Delivery). No
session waits on a build or a rollout.

`deliver` is one round. It passes over the same steps until a pass changed
nothing, so that what is pushed is what was gated, checked and held against
origin as it stands: the hold (owed.py), the gate over what the slice wrote
since its full test run, the project's own checks over the range to be pushed,
origin's commits taken in, the dev lease. Then it pushes the first repo that is
owed one and follows its build, and passes over all of it again before the
next, since a build can commit into the next repo itself: a green PilotApp
build pins its images in PilotDeploy, whose push is then rejected until that
commit is taken in.

The commands are the project's, `.aiworkflowrc`'s `[delivery]` table
(project_config.py), each run by `sh -c` in the repo that is pushed. Where the
project names no command that follows a build, where the plan says the slice is
delivered by hand, and where the driver could not take origin in, the
acceptance session pushes and waits instead, as its procedure doc says.

Everything is on record in state.json's `delivery` before it is acted on, so a
resume goes on where the round stood: a push that reached origin is not made
again, and a build is followed again on the commit it is of.

The round itself is here. What its steps do stands in the modules beside it,
`delivery_<subject>.py`, and so does a name that a comment in one of them gives
and that the file does not define. The fixes pass takes the same steps for a
round of its own (fixes_delivery.py).

Everything here and in those modules takes the `RunLoop` it works for as
`loop`, and reaches the driver through its methods alone (loop_errors.py says
why). Stdlib only.
"""

from pathlib import Path

import another_run
import delivery_gate
import delivery_rollouts
import over_a_stop
import pilot_steps
import push_ask
import red_run
import run_tail
import same_red
from delivery_checks import _as_read, _checks, _hold
from delivery_gate import _gate_red, _ruled
from delivery_push import _send
from delivery_record import ALL, BY_AGENT, FAILED, KEPT, RED, _push_of, _rounds
from delivery_red_build import _ask_build
from delivery_repos import _anything_owed, _ends, _going, _report_holds, _repos, _take_in, note
from delivery_road import FIXED, PHASES, Road
from delivery_rollouts import _failed_in, _rollout_entry, _seen_failing, _strike_rollouts, _unlooked
from delivery_rounds import _agents_why, _back, _first_table, _open_round, _over, _round_why
from delivery_turns import _answers, _next


def deliver(loop) -> bool:
    """One round of Delivery (`_deliver`), under a step of its own for Pilot
    where it opens or takes up a round."""
    again = _deliver(loop)
    step = pilot_steps.active_step(loop.state.get(loop._steps_key))
    if step and pilot_steps.split_code(step["code"])[1] == "delivery":
        loop._progress_done()
    return again


def _deliver(loop) -> bool:
    """One round of Delivery. True where the loop goes round again, with the
    lease let go: a red phase was appended, the full test run is red on what
    origin brought, or the plan gained a phase. False once the slice is
    delivered as far as the driver takes it, and Acceptance is next.

    The hold is read when the round starts, and again after any round of a
    test-fixer's, whose session writes in the report too. Everything else is
    gone over in each pass and costs nothing where nothing changed: a gate's
    greens stand on the trees they ran on, and a check on its range. Whose
    commits go out, and whether the operator was asked about the repo, is part
    of the hold: it holds for a session that delivers too.

    While nobody has looked at a failed rollout, the round is of the repos that
    hold an answer to it alone (`only`). Once they are out that rollout is
    looked at again: come through, the others have their turn in the same
    round, and else Acceptance is next."""
    for left in _rounds(loop)[-1:]:
        if left["outcome"] is None and any(
                row["outcome"] == FAILED for row in left["pushes"][-1:]):
            return _failed(loop, left)      # a stop fell before its end
    rnd = _taken_up(loop)
    if rnd is None:
        return False
    if _answered(loop, rnd):
        return _back(loop, rnd, "the operator's answer is a phase")
    came = FIXED        # the first pass reads the hold, as one behind a fix does
    while came in (FIXED, AGAIN):
        came = _go_over(loop, rnd, hold=came == FIXED)
    return came


# What a pass comes to beside FIXED where the round is not over: the next one
# reads no hold.
AGAIN = "again"


def _go_over(loop, rnd: dict, hold: bool) -> bool | str:
    """One pass over the steps, up to the first push it makes or follows: the
    round's end as `_deliver` returns it, or, for another pass, FIXED where a
    test-fixer's session ran, so that the hold is read again, else AGAIN."""
    if red := _made_ready(loop, rnd, hold):
        return _back(loop, rnd, red)
    stood = {str(root): _ends(loop, root, base)[1]
             for root, base in _repos(loop)}
    fixers = loop.state.get("test_fixer_rounds", 0)
    gate = delivery_gate._gate(loop, rnd, RUN)
    if gate == PHASES:
        return _back(loop, rnd, "the gate's red has a phase")
    if gate == FIXED or loop.state.get("test_fixer_rounds", 0) != fixers:
        return FIXED
    read = _checks(loop, rnd, RUN)
    if not loop._push_on():
        loop.log("[delivery] the project does not push — the slice's "
                 "commits stay local")
        return _over(loop, rnd, KEPT)
    moved, red = _origin_and_lease(loop, rnd)
    if red:
        return _back(loop, rnd, red)
    if moved:
        return AGAIN
    if not rnd["pushes"] and loop._has_unfinished_phase():
        return _back(loop, rnd, f"the plan gained {loop._unfinished_ids()}")
    if why := _agents_why(loop, rnd):
        return _over(loop, rnd, BY_AGENT, why)
    owed = _next(loop, rnd)
    if owed is None:
        return _nothing_owed(loop, rnd)
    root, base, row = owed
    if row is None and not _as_read(loop, root, base, stood, read):
        loop.log(f"[delivery] {base} moved in {root.name}, or its origin "
                 "did, since the gate and the checks: they come first")
        return AGAIN
    ended = _send(loop, rnd, root, base, row, RUN)
    if ended == PHASES:
        return _back(loop, rnd, "the build's red has a phase")
    if ended == FAILED and not (_seen_failing(loop, rnd)
                                and delivery_rollouts._again(loop, rnd)):
        return _failed(loop, rnd)
    return FIXED if ended == FIXED else AGAIN


def _taken_up(loop) -> dict | None:
    """The round, opened or taken up over a stop, with `only` the repos that
    hold an answer to a failed rollout nobody has looked at. None where there is
    no answer yet: Acceptance comes first."""
    failed = _unlooked(loop)
    only = _answers(loop, failed) if failed else []
    if failed and not only and _rounds(loop)[-1] is failed:
        loop.log("[delivery] the last rollout failed and no acceptance round "
                 "has ruled on it: acceptance comes before the other pushes")
        return None
    loop.state["run_phase"] = "delivery"
    rnd = _open_round(loop)
    loop._progress_start("delivery", rnd["round"],
                         run_tail.label("delivery", rnd["round"]),
                         why=_round_why(loop, rnd))
    if failed:
        rnd["only"] = sorted({*rnd.get("only", ()), *only})
        loop.log("[delivery] nobody has looked at the failed rollout yet: "
                 + (", ".join(Path(repo).name for repo in rnd["only"])
                    or "nothing")
                 + " goes out as an answer to it, and no other repo before it "
                   "is looked at again")
    return rnd


def _made_ready(loop, rnd: dict, hold: bool) -> str | None:
    """What a pass opens with: the checkouts and the record as they stand, the
    hold where this pass reads it (`hold`), and the stops on whose commits go
    out. Then the full test run again, where origin's commits came in since it
    or the plan names an app that it left out: why the round goes back where
    that is red."""
    over_a_stop.clear(loop)     # the gate reads what is checked out
    _first_table(loop, rnd)
    note(loop)
    _take_in(loop, rnd)
    if hold:
        loop._owed_hold()
    owed = bool(loop._asked_since())
    if loop._push_on():
        going = [(root, base) for root, base in _going(loop)
                 if str(root) in rnd.get("only", (str(root),))]
        another_run.hold(loop, going)
        push_ask.hold(loop, going)
        owed = owed or bool((loop.state.get("gate_sweep") or {}).get(
            "origin_since"))
    return _tested(loop) if owed else None


def _tested(loop) -> str | None:
    """The full test run as the push needs it (`RunLoop._full_run_for_push`):
    why the round goes back where that holds a red."""
    asked = loop._asked_since() and not loop.state["gate_sweep"].get(
        "origin_since")
    return None if loop._full_run_for_push() else (
        NAMED_RED if asked else ORIGIN_RED)


def _origin_and_lease(loop, rnd: dict) -> tuple[bool, str | None]:
    """Origin's commits taken in, and the dev lease: (whether there is another
    pass, since origin moved or may have, why the round goes back instead)."""
    took = loop._takes_origin() and loop._take_test_origin()
    if red := _tested(loop):
        return False, red
    if took:
        return True, None
    if _anything_owed(loop, rnd) and loop.devlock.configured \
            and not loop.devlock.held:
        if not loop._acquire_devlock(
                "delivery", loop._origin_while_waiting
                if loop._takes_origin() else None):
            return False, f"{ORIGIN_RED} during the wait for the devlock"
        return True, None       # origin may have moved up to here
    return False, None


def _nothing_owed(loop, rnd: dict) -> bool | str:
    """No repo is owed a push any more: the round over, or AGAIN where the
    rollout that had failed came through, so that the other repos have their
    turn."""
    if _failed_in(loop, rnd):
        return _failed(loop, rnd)
    if "only" in rnd:
        del rnd["only"]
        loop._save_state()
        loop.log("[delivery] the rollout that had failed came through: "
                 "the other repos have their turn")
        return AGAIN
    _report_holds(loop)
    if loop._has_unfinished_phase():
        return _back(loop, rnd, f"the plan gained {loop._unfinished_ids()}")
    return _over(loop, rnd, ALL)


ORIGIN_RED = "the full test run is red on what origin brought"
NAMED_RED = "the full test run is red on an app that the plan names since"


def _failed(loop, rnd: dict) -> bool:
    """The round over on a failed rollout. It is an action of the operator's in
    the close-out report from here on, one a repo, unless a later push or a
    second look shows that it came through (`_came_through`), or a session
    does: the run goes on over it, and may end behind it."""
    for row in _failed_in(loop, rnd):
        name = Path(row["repo"]).name
        _strike_rollouts(loop, row, but=True, why=(
            f"{name} was pushed again since, at {row['commit'][:12]}, and that "
            "rollout has an entry of its own"))
        _rollout_entry(
            loop, row, "Outstanding actions",
            f"See to the rollout of {name} at {row['commit'][:12]}: it did not "
            "come through",
            "the stage may still run what it ran before the slice.",
            "Put right what stops it. The slice's push is on origin, and "
            "nothing more of it is left to push there.")
    if not _going(loop):
        _report_holds(loop)
    return _over(loop, rnd, FAILED)


def _answered(loop, rnd: dict) -> bool:
    """The operator's answer to a question on a red of this round's, acted on
    before anything runs again: a run that happens to pass now would drop the
    phase they asked for. True where one was appended. The answer holds for
    the tree the question was asked on, and a ruling in the plan is the other
    answer, which the gate and the build's road read there."""
    asked = loop.state.get("red_question") or {}
    if isinstance(asked.get("sweep"), int) or not asked:
        return False
    run = next((r for r in rnd["reds"] if r["run"] == asked["sweep"]), None)
    rows = [row for row in (run or {}).get("results") or ()
            if list(same_red.key(row)) in asked["rows"] and not _ruled(loop, row)]
    now = {**(run or {}), "commits": loop._sweep_heads(
        [Path(repo) for repo in (run or {}).get("commits") or ()])}
    push = _push_of(rnd, run) if run else None
    if rows and all(red_run.answered(loop, now, row) for row in rows):
        red_run.plan(loop, run["run"], rows)
        if push is not None:
            delivery_rollouts._ended(loop, push, RED)
        red_run.append(loop)
        return True
    if rows:
        loop.log(f"[delivery] {', '.join(map(red_run.suite, rows))}: a commit "
                 "was made since the question on its red, so no phase is "
                 "appended for the answer, and what the "
                 + ("build" if push is not None else "gate")
                 + " comes to now decides")
    loop.state.pop("red_question")
    if rows and push is not None:
        push["outcome"] = RED       # something was done about it: look again
    loop._save_state()
    return False


RUN = Road(_gate_red, red_run.route, _hold, _ask_build)
