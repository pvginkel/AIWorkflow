#!/usr/bin/env python3
"""A round of Delivery, opened and over: who delivers in it, what it follows, and whether another
one follows it.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

import check_table
import slice_commits
from delivery_order import _plan_order
from delivery_record import ALL, BACK, FAILED, _merged, _record, _rounds
from delivery_red_build import _red_left
from delivery_repos import _left, _repos, _since, _standing, _stands
from delivery_rollouts import _known_red
from loop_errors import Bailout

# How many rounds in a row may carry nothing but what the acceptance session
# committed behind the one before: each costs a push, a build and an acceptance
# round.
BEHIND_CAP = 2


def _open_round(loop) -> dict:
    """The round that stands open where a stop left one and no phase merged
    since, else a new one. `accepted` is the reds its gate passes over
    (`_accept`), `checks` the project's checks it ran, `reds` the runs whose
    red it routed, `pushes` its pushes, and `refused` how often in a row a
    repo's push did not go out. `only` is the repos it pushes while nobody has
    looked at a failed rollout (`_answers`), and `stood` where each repo stood
    as the driver's part of it was over (`_stands`)."""
    rounds = _record(loop)["rounds"]
    merged = _merged(loop)
    if rounds and rounds[-1]["outcome"] is None:
        if rounds[-1]["merged"] == merged:
            return rounds[-1]
        _known_red(loop, rounds[-1])
        rounds[-1].update(outcome=BACK, why="a phase merged since it stopped")
    record = _record(loop)
    if not rounds or rounds[-1]["merged"] != merged:
        record["behind"] = 0
    elif rounds[-1].get("behind") or _left_by_session(loop, rounds[-1]):
        _not_too_often(loop, left_over(loop))   # a stop fell before `owes`
        record["behind"] = record.get("behind", 0) + 1
    rnd = {"round": len(rounds) + 1, "started_at": loop._now(),
           "merged": merged, "accepted": [], "checks": [], "reds": [],
           "pushes": [], "refused": {}, "outcome": None, "why": None}
    rounds.append(rnd)
    loop._save_state()
    loop.log(f"[delivery] round {rnd['round']}")
    return rnd


def _left_by_session(loop, last: dict) -> bool:
    """Whether a repo holds what an acceptance round committed behind the round
    `last`, whose end left nothing owed there. A stop can fall between that
    session and the question whether the loop goes round again (`owes`)."""
    if last["outcome"] not in (ALL, FAILED):
        return False
    made = [c for _, rec, by in loop._own_commits(loop._landed()[0])
            if rec.get("role") == "test-agent" for c in by if not c.lost]
    for root, base in loop._touched_roots():
        was, owed = (last.get("stood") or {}).get(str(root), (None, None))
        mine = [c.sha for c in made
                if Path(c.repo).resolve() == root.resolve()]
        if was and not owed and slice_commits.same(
                loop, root, mine, _since(loop, root, base, was)):
            return True
    return False


def _over(loop, rnd: dict, outcome: str, why: str | None = None) -> bool:
    _known_red(loop, rnd)
    rnd.update(outcome=outcome, why=why)
    if outcome in (ALL, FAILED):
        rnd["stood"] = _stands(loop)
    loop._save_state()
    loop.log(f"[delivery] round {rnd['round']} over: {outcome}"
             + (f" — {why}" if why else ""))
    return outcome == BACK


def _back(loop, rnd: dict, why: str) -> bool:
    """The round over with something of the slice's still to be written: the
    loop goes round again, with the lease let go while it writes."""
    loop.devlock.release(loop.log)
    return _over(loop, rnd, BACK, why)


def by_driver(loop) -> bool:
    """Whether the driver delivered in the last round, so that the acceptance
    session owes no push and no wait, and no push check follows it."""
    rounds = _rounds(loop)
    return bool(rounds) and rounds[-1]["outcome"] in (ALL, FAILED)


def left_over(loop) -> list[Path]:
    """The repos the driver still owes something in a run it delivers: a push,
    or the wait for one that is out. None where the project does not push, by
    the switch as it stands now."""
    if not loop._push_on():
        return []
    return [root for root, base in _repos(loop, out=True)
            if _standing(loop, root, base)[1]]


def owes(loop) -> bool:
    """Whether the loop goes round again before it ends: the pushes are the
    driver's, and a repo is still owed one, or the wait for one that is out. A
    failed rollout kept what is behind it back, another hand can push while a
    session works, and a session can commit after the push. So it does behind
    a round that the session delivered over a red build of the driver's
    (`_red_left`). More than BEHIND_CAP rounds in a row for what a session
    commits stop the run, since one that commits each time would never let it
    end: each is counted as it opens (`_open_round`)."""
    if loop.cfg.test_phase and not by_driver(loop) and not _red_left(loop):
        return False
    left = left_over(loop)
    if not left:
        return False
    rounds = _rounds(loop)
    stood = (rounds[-1].get("stood") or {}) if rounds else {}
    if any(stood.get(str(root), (None, None))[1] for root in left):
        return True         # it was owed before the session started
    _not_too_often(loop, left)
    if rounds:
        rounds[-1]["behind"] = True
        loop._save_state()
    return True


def _not_too_often(loop, left: list[Path]) -> None:
    """The stop on what a session commits behind one delivery more than
    BEHIND_CAP rounds in a row carried."""
    record = _record(loop)
    if record.get("behind", 0) < BEHIND_CAP:
        return
    # The resume's round is on somebody's word. Saved with the stop's own
    # record: a run killed before that has stopped for nobody.
    record["behind"] = -1
    raise Bailout(
        "blocked",
        details=f"commits came in behind {BEHIND_CAP + 1} deliveries in a "
                f"row, now in {', '.join(map(str, left))}, and each has "
                "its own push, build and acceptance round. Where it is the "
                "acceptance session that makes them, see why it goes on "
                "committing, then resume: they are gated and pushed as "
                "they stand.")


def waits(loop) -> bool:
    """Whether a failed rollout, or a red build in a round that the session
    delivers, kept something back that a round after this acceptance round
    still pushes or follows, with another acceptance round behind it: a
    criterion that needs it is `owed` to that."""
    return (any(rnd["outcome"] == FAILED for rnd in _rounds(loop)[-1:])
            or _red_left(loop)) and bool(left_over(loop))


def tested(loop) -> None:
    """Acceptance ruled on what the last round delivered. A failed rollout
    holds the other repos' pushes until then (`_unlooked`)."""
    for rnd in _rounds(loop)[-1:]:
        rnd["tested"] = loop.state["test_rounds"]
        loop._save_state()
        check_table.tell(loop)      # of a push that its session made


def _round_why(loop, rnd: dict) -> str | None:
    """What the round `rnd` follows, as Pilot shows it with the round's step:
    what sent the one before back to the code, the phases that merged since,
    a rollout that failed, a commit that came in behind, or a stop. None for
    the first."""
    earlier = _rounds(loop)[:rnd["round"] - 1]
    if not earlier:
        return None
    last = earlier[-1]
    merged = [pid for pid, ps in loop.state["phases"].items()
              if ps.get("status") == "merged"][last["merged"]:]
    after = f"Follows {', '.join(f'P{pid}' for pid in merged)}" if merged \
        else "Goes over it again"
    if last["outcome"] == BACK and last["why"]:
        return f"{after}: {last['why']}"
    if last["outcome"] == FAILED:
        return f"{after}: the last rollout failed"
    if merged:
        return after
    if left_over(loop):
        return "Commits came in behind the last one"
    return f"{after}: the run stopped after the last one"


def _agents_why(loop, rnd: dict) -> str | None:
    """Why the acceptance session delivers this round; None where the driver
    does. In a project with `test_phase` off the session has no procedure
    to deliver by: there a repo the driver cannot take origin into stops the
    run."""
    left = _left(loop, rnd.get("only"))
    if not loop.cfg.test_phase:
        if left:
            raise Bailout(
                "blocked",
                details="the slice cannot be pushed: origin has moved, and "
                        "the driver did not take it in — "
                        + "; ".join(f"{root}: {why}" for root, why in left)
                        + ". Bring each base onto its origin by hand, then "
                          "resume.")
        return None
    if by_hand := _plan_order(loop).by_hand:
        return f"the plan has it delivered by hand: {by_hand}"
    if not loop.cfg.follows:
        return rnd.get("table") or NO_FOLLOW
    if left:
        return "origin was not taken in: " + "; ".join(
            f"{root.name}, {why}" for root, why in left)
    return None


NO_FOLLOW = "the project names no command that follows a build"


def _first_table(loop, rnd: dict) -> None:
    """The project's first `[delivery]` table gone by from here on, where the
    file gained it since the driver started (`check_table.take_first`). Where it
    has to wait for the next start, why is on the round as `table`, for the log
    and for the session that delivers in its place."""
    why = check_table.take_first(loop)
    if why and why != rnd.get("table"):
        rnd["table"] = why
        loop._save_state()
        loop.log(f"[delivery] {why}")
