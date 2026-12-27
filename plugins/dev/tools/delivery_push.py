#!/usr/bin/env python3
"""A push: made, read off origin, tried again, and followed to the end of what it started.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

import check_table
import delivery_red_build
import delivery_rollouts
from delivery_commands import BUILD_RED, DELIVERED, FOLLOW_SAID, ROLLOUT_FAILED, _command, _exited
from delivery_record import ALL, FAILED, NOT_PUSHED, PUSHED
from delivery_repos import _ends, _left_behind
from delivery_road import Road
from loop_errors import Bailout
from project_command import tail as _tail

# How often a push that did not go out is made in a round before the run
# stops, and the pause before the next where origin had not moved: a wrapper
# may want the rollout before it over first.
PUSH_TRIES = 3
PUSH_WAIT = 60


def _on_origin(loop, root: Path, row: dict) -> bool | None:
    """Whether the commit of the push `row` is on origin, asked of origin
    itself; None where it cannot be reached. That is how the driver knows that
    a push went out, whatever the command that made it exits with: PilotApp's
    roll check exits other than 0 after a push that went out, for a read that
    failed or a roll that was late, and a `git push` whose connection drops
    once the ref has moved says that it failed."""
    try:
        loop._fetch_origin(root)
    except Bailout as e:
        loop.log(f"[delivery] {root.name}: origin could not be asked — "
                 + " ".join(e.details.split())[:300])
        return None
    return loop.git_ok("merge-base", "--is-ancestor", row["commit"],
                       f"refs/remotes/origin/{row['base']}", root=root)


def _send(loop, rnd: dict, root: Path, base: str, row: dict | None,
          road: Road) -> str | None:
    """The push of `root`, unless `row` is one that is out already, and what
    it started followed to its end. None where the round goes on, else FIXED,
    PHASES or FAILED."""
    if row is None:
        row = _push(loop, rnd, root, base)
        if row is None:
            return None         # it did not go out: origin first, then again
    check_table.tell(loop)
    conf = loop.cfg.delivery_for(root)
    if not conf.follow:
        return delivery_rollouts._ended(loop, row, PUSHED)
    if (row["follow"] or {}).get("exit") != BUILD_RED:   # else a stop fell
        _follow(loop, rnd, root, base, row, conf.follow)
    code = row["follow"]["exit"]
    if code == DELIVERED:
        return delivery_rollouts._ended(loop, row, ALL)
    if code == ROLLOUT_FAILED:
        delivery_rollouts._ended(loop, row, FAILED)
        return FAILED
    return delivery_red_build._build_red(loop, rnd, root, row, road)


def _push(loop, rnd: dict, root: Path, base: str) -> dict | None:
    """The push of what goes out to `root`'s base, through the project's wrapper
    where it names one: its row, or None where it did not go out, or nobody can
    say. Then the round takes origin again, which most often moved, and pushes
    once more (`_refused`). It is of the commit that was gated and read, and of
    no branch, which somebody may have committed on since."""
    tip, head = ends = _ends(loop, root, base)
    loop._halt_point(f"before pushing {base} in {root}")
    row = {"repo": str(root), "base": base, "from": tip, "commit": head,
           "pushed": False, "push": None, "follow": None, "outcome": None}
    rnd["pushes"].append(row)
    loop._save_state()
    wrapper = loop.cfg.delivery_for(root).push
    if wrapper:
        row["push"] = _command(loop, rnd, root, base, ends, "push", wrapper,
                               on=row)
        out = _on_origin(loop, root, row)
        said = f"`{wrapper}` ended with {_exited(row['push'])}"
        output = f"output in {row['push']['log']}"
    else:
        code, printed = loop._git_attempt(
            "push", "origin", f"{head}:refs/heads/{base}", root=root)
        out = code == 0 or _on_origin(loop, root, row)
        said, output = (f"`git push origin {head[:12]}:{base}` exited {code}",
                        printed.strip())
    row["pushed"] = bool(out)
    if row["pushed"]:
        rnd["refused"].pop(str(root), None)
        loop._save_state()
        loop.log(f"[delivery] pushed {base} in {root}, {head[:12]}"
                 + (f" — {said}" if wrapper or code else ""))
        return row
    if out is not None:         # else origin is asked again (`_owed`)
        row["outcome"] = NOT_PUSHED
    _refused(loop, rnd, root, base, said, output, row["push"])
    return None


def _refused(loop, rnd: dict, root: Path, base: str, said: str, output: str,
             ran: dict | None = None) -> None:
    """One more try of `root`'s push that did not go out, or that origin could
    not be asked about: PUSH_TRIES in a row stop the run, and so does the first
    of a wrapper's, whose run is `ran`, that hung to the driver's cap, which a
    second would too. A pause before the next where origin has not moved."""
    tries = rnd["refused"][str(root)] = rnd["refused"].get(str(root), 0) + 1
    loop.log(f"[delivery] {base} in {root} did not go out, try {tries} of "
             f"{PUSH_TRIES}: {said} — {output[-300:]}")
    if (ran and ran["exit"] is None) or tries >= PUSH_TRIES:
        del rnd["refused"][str(root)]
        loop._save_state()
        raise Bailout(
            "blocked",
            details=f"{base} in {root} did not reach origin in {tries} "
                    f"{'try' if tries == 1 else 'tries'}: {said} "
                    f"({output[-600:]}). Put right what refuses "
                    "it, then resume: the round goes on from this push."
                    + (f"\n\nThe end of its output:\n\n{_tail(ran['log'])}"
                       if ran else ""))
    loop._save_state()
    if not _left_behind(loop, root, base):
        loop._sleep(PUSH_WAIT)


def _follow(loop, rnd: dict, root: Path, base: str, row: dict,
            cmd: str) -> None:
    """The project's command waited on until it says how the push ended, on
    the row as `follow`. One that could not tell is run once more, but for one
    that hung to the driver's cap, and then the run stops: the resume runs it
    again on the same commit."""
    ends, runs = (row["from"], row["commit"]), 0
    while runs < 2:
        runs += 1
        row["follow"] = None
        loop._save_state()
        ran = _command(loop, rnd, root, base, ends, "follow", cmd,
                       halts=True, lists=True)
        row["follow"] = ran
        loop._save_state()
        if ran["exit"] in FOLLOW_SAID:
            loop.log(f"[delivery] {root.name} at {row['commit'][:12]}: "
                     f"{FOLLOW_SAID[ran['exit']]}")
            return
        if ran["exit"] is None:
            break
    raise Bailout(
        "blocked",
        details=f"`{cmd}` could not tell{', twice,' if runs > 1 else ''} how "
                "the push of "
                f"{row['commit'][:12]} in {root} ended ({_exited(ran)}, output "
                f"in {ran['log']}). The push is out. Put right what kept it "
                "from telling, then resume: it runs again on that commit.\n\n"
                f"The end of its output:\n\n{_tail(ran['log'])}")
