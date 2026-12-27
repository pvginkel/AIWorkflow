#!/usr/bin/env python3
"""The fixes pass's delivery (${CLAUDE_PLUGIN_ROOT}/docs/run-delivery.md § The
fixes pass): what the operator ruled `fix now`, committed on branches of the
pass's own, gated, checked, pushed and followed to the end of its build and its
rollout, by the steps of a round of Delivery's (the modules `delivery_*.py`).

The run is over by then, so the round has no phase a red could go to and no
session that looks at the stage after it. Two rules take their place:

- **What is not on origin yet can be left out.** A red that is the fixes' and
  that the test-fixer does not settle, a gate past its time twice, an origin the
  driver cannot take in: a branch keeps what did not go out, and its entries
  come back as cards (`FixesLeftOut`). Nobody is asked. What is out is followed
  to its end all the same.
- **What only the operator can rule on stops the pass** (exit 4, a document): a
  check of the project's that holds the push, an entry owed before it, a push
  that needs their word and has none, a red build and a failed rollout. So does
  an error outside the code (exit 3), a push that is refused or a command that
  cannot tell. The pass's own command takes it up where it stood: with nothing
  it tries again, with `--go-on` it goes on over the red build or the failed
  rollout, and with `--leave-out` it ends, what is not on origin left out.

`deliver` is the stage as a whole. What its steps do stands in the modules beside
it, `fixes_<subject>.py`, and so does a name that a comment in one of them gives
and that the file does not define.

Everything is on record in state.json's `fixes`, each round in `delivery`, before
it is acted on. Everything here and in those modules takes the `RunLoop` it works
for as `loop`, and reaches the driver through its methods alone (loop_errors.py
says why). Stdlib only.
"""

import contextlib
from pathlib import Path

import delivery_commands
import delivery_record
import delivery_rollouts
import delivery_rounds
import fixes_events
import fixes_round
import fixes_take_up
import push_ask
import put_aside
from fixes_branches import _catch_up, _is, _own_branches
from fixes_commits import _in, _origins, _pushes, _scoped
from fixes_events import _tell_beside, _tell_found
from fixes_left_out import _let_go
from fixes_questions import GONE_OVER, RED
from fixes_round import LEFT
from fixes_take_up import _take_up
from loop_errors import Bailout, FixesLeftOut

# The stage of `fixes` the round is in, and the operator's two answers that the
# pass's command carries (`RunLoop.fixes_answer`).
STAGE = "delivery"
GO_ON, LEAVE_OUT = "go-on", "leave-out"


# -- the stage ------------------------------------------------------------------

def refusal(state: dict, answer: tuple[str, str] | None) -> str | None:
    """Why the pass does not take the operator's `answer` its command
    carries, None where it does."""
    if answer is None:
        return None
    fx = state.get("fixes")
    fx = fx if isinstance(fx, dict) else {}
    if fx.get("stage") != STAGE:
        return (f"--{answer[0]} answers a stop of the pass's delivery, and it "
                f"is at {fx.get('stage') or 'no stage'}")
    stops = fx.get("stops") or [{}]
    if answer[0] == GO_ON and stops[-1].get("reason") not in GONE_OVER:
        return ("--go-on goes on over a red build or a failed rollout, and the "
                f"pass stopped on {stops[-1].get('reason') or 'neither'}")
    return None


def stands_open(state) -> str | None:
    """Why a run is not resumed over this state: its fixes pass stands stopped,
    and a run would take the pass's round for one of its own and ask in its
    place. None where none does."""
    fx = state.get("fixes") if isinstance(state, dict) else None
    if not isinstance(fx, dict) or state.get("run_phase") != "done" \
            or fx.get("stage") in (None, "done"):
        return None
    return ("the run of this slice is over, and its fixes pass stands stopped "
            f"at its {fx['stage']}. The pass's own command takes it up: "
            "run_loop.py fixes <slice>, as `wait` names it.")


def deliver(loop, fx: dict) -> None:
    """The stage from wherever a stop left it to its end: every repo's fixes on
    origin and followed, or left out. A stop leaves here as a Bailout or a
    Halted, the stage still open and each repo on its base. A leave-out does
    not: the round goes on over what is out already, until that came to its
    end too."""
    if "rounds_before" not in fx:
        fx["rounds_before"] = len(delivery_record._rounds(loop))
        fx["gates_before"] = delivery_record._record(loop)["gate_runs"]
        fx["run_pushed"] = push_ask.went_out(loop)
        for rnd in delivery_record._rounds(loop)[-1:]:
            if rnd["outcome"] is None:
                delivery_rounds._over(loop, rnd, delivery_record.BACK, "the run ended")
    with _scoped(loop, fx):
        delivery_commands.end_left(loop)
        try:
            fixes_take_up._look(loop, fx)
            if not loop._pass_repos:
                loop.log("[fixes] no commit in any code repo — nothing to "
                         "gate, land or push there")
            while loop._pass_repos and not _over_already(loop, fx):
                if fx.get("reason"):
                    _let_go(loop, fx)
                    if not loop._pass_repos:
                        break
                try:
                    _take_up(loop, fx)
                    fixes_round._round(loop, fx)
                    break
                except FixesLeftOut as out:
                    why = " ".join(out.reason.split())
                    fx["reason"] = fx.get("reason") or why
                    loop._save_state()
                    loop.log(f"[fixes] what is not on origin is left out: {why}")
        except BaseException:
            fixes_take_up._stand_down(loop, fx)
            raise
        _settle(loop, fx)
        _tell_beside(loop, fx)
        _tell_found(loop, fx)
        fixes_events._close_events(loop, fx)


def _over_already(loop, fx: dict) -> bool:
    """Whether the pass's round had come to its end when a stop cut the stage
    short behind it: another round would look at what is out once more."""
    return any(rnd["outcome"] is not None
               for rnd in delivery_record._rounds(loop)[fx["rounds_before"]:])


def take(loop, answer: tuple[str, str] | None) -> None:
    """The operator's answer to the stop the pass is taken up from, on record
    before anything else is done: the command that `wait` names next, should
    this one be cut short, carries none. An answer to a red build or a failed
    rollout is about the push the pass stopped on, whatever was looked at
    since, and the same words given twice say it once. Left out where nobody
    could tell how a push ended, the pass does not ask that once more."""
    if answer is None:
        return
    fx, what = loop.state["fixes"], answer[0]
    words = " ".join(answer[1].split()) or "no word beside it"
    stop = (fx.get("stops") or [{}])[-1].get("reason")
    if what == LEAVE_OUT:
        fx["reason"] = f"the operator left it out: {words}"
    rows = _pushes(loop, fx)
    if stop in GONE_OVER:
        at = fx.pop("asked_on", None)
        rows = [row for row in rows if [row["repo"], row["commit"]] == at]
        if rows and rows[-1]["outcome"] != delivery_record.ALL:
            for row in rows:
                row["went_on"] = words
            delivery_rollouts._ended(loop, rows[-1], delivery_record.ACCEPTED if stop == RED
                                     else delivery_record.FAILED)
    elif what == LEAVE_OUT and rows and _untold(rows[-1]):
        rows[-1]["went_on"] = words
        delivery_rollouts._ended(loop, rows[-1], delivery_record.OVERTAKEN)
        delivery_record._record(loop)["unsettled"].pop(rows[-1]["repo"], None)
    loop._save_state()
    loop.log(f"[fixes] the operator's answer: {what}, \"{words}\"")


def _untold(row: dict) -> bool:
    """Whether the command that follows the push `row` could not tell."""
    ran = row["follow"]
    return row["pushed"] and row["outcome"] is None and ran is not None \
        and ran["exit"] not in delivery_commands.FOLLOW_SAID


# -- the end ----------------------------------------------------------------------

def _settle(loop, fx: dict) -> None:
    """Each repo at the end of the stage: on its base, which has what of the
    pass is on origin, on record as `landed`; the pass's branch deleted where
    nothing on it is kept there alone; and what was left out said to stand
    where a base holds it all the same. Run again after a stop it finds the
    same."""
    for rnd in delivery_record._rounds(loop)[fx["rounds_before"]:]:
        if rnd["outcome"] is None:
            delivery_rounds._over(loop, rnd, LEFT, fx.get("reason"))
    for root, info in _own_branches(loop, fx):
        base, line = info["base"], info["branch"]
        if _is(loop, root, line):
            _home(loop, root, info)
            there = _origins(loop, root, info)
            if _in(loop, root, line, *(ref for ref in (there, base) if ref)) \
                    and loop._current_branch(root) != line:
                with contextlib.suppress(Bailout):
                    loop.git("branch", "-D", line, root=root)
        if any(_in(loop, root, sha, base) for sha, _ in info.get("left", ())):
            info["stands"] = True
    for key, info in fx["repos"].items():
        info["landed"] = (loop.git("rev-parse", info["base"], root=Path(key))
                          if info["commits"] else None)
    loop._save_state()


def _home(loop, root: Path, info: dict) -> None:
    """The repo off the pass's branch, its base brought up to what is on
    origin of it. Edits somebody made there over a stop go with it, or, where
    git refuses that, are put aside."""
    base, line = info["base"], info["branch"]
    if loop._current_branch(root) == line \
            and loop._git_attempt("checkout", base, root=root)[0]:
        put_aside.tree(loop, "fixes", root)
        loop.git("checkout", base, root=root)
    _catch_up(loop, root, info)
