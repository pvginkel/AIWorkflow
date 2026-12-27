#!/usr/bin/env python3
"""What another run left on a base that this one is about to push.

A run that stops leaves its merged phases on each base, and it stops because
something about them is not settled: a finding of its review, an entry owed
before the push, a check that hit. The next slice in that checkout pushes the
base, and with it what the other one held back. A slice that is over can have
left commits too, in a repo that its plan holds. So before a repo goes out,
whoever pushes it, the driver holds what waits there against the other runs'
rows beside it (check_table.py, `others`), and asks where one of theirs would
go along (`hold`, `another_run`, exit 4).

**A person alone lets them out.** Pilot's answer opens nothing, as with a check
that a person retires: what a review or a check held back is public behind that
push. The driver reads the answer in the document itself, and it holds for the
commits it was given on. Each start looks again, so that nothing is asked once
the other run is over, or once those commits are off the base or on origin.

**Two stopped slices can each hold the other's commits.** One that stands at
this very question over this run's has nothing of its own left to settle, so
there letting them out is what the driver recommends.

What a person committed by hand goes out as it does anywhere, and a repo that
sessions share is not asked about: others' commits stand there the whole time.
Nor is the fixes pass, which pushes its own commits alone.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from pathlib import Path
from typing import NamedTuple

import check_table
import slice_commits
from close_out_entry import PILOT, _answered_by
from close_out_text import _join
from loop_errors import Bailout

REASON = "another_run"
LET = "Let them out"
KEEP = "Keep them back"
# How many of the commits left in one repo the question names.
NAMED = 10

# What a run stands at by the reason of its last stop, as the question says it.
STANDS = {
    "review_question": "a finding of its slice review that only you can rule on",
    "owed_hold": "an entry of its close-out report that is owed before its push",
    "delivery_hold": "a check of the project's that holds its push",
    "delivery_red": "a red build of what it pushed",
    "red_question": "a red test run that nothing settled",
    "operator_question": "a question to you",
    "run_action": "something for you to do",
    REASON: "the commits of another run, which would go out with its own",
}


class Left(NamedTuple):
    """What one other run left waiting in the repos that are to go out."""
    name: str                       # as its rows have it
    row: dict
    state: dict | None              # None where it is on record no more
    commits: dict[Path, list[str]]  # per repo, the oldest first


def hold(loop, repos: list[tuple[Path, str]]) -> None:
    """Stop the run where a push of `repos` would take out what another run
    left there, one ask a run, unless a person let those very commits go."""
    if loop._pass_repos is not None:
        return
    _taken_up(loop)
    if not (found := _left(loop, repos)):
        return
    runs = [(f"D{n}", left) for n, left in enumerate(found, 1)]
    raise Bailout(
        REASON, question=True,
        details="this slice's push would take out what another run left:\n"
                + "\n".join(
                    f"- {_slice(left)} ({_stands(left)}): " + "; ".join(
                        f"{len(shas)} commit(s) in {root} ("
                        + ", ".join(sha[:12] for sha in shas[:5]) + ")"
                        for root, shas in left.commits.items())
                    for _, left in runs)
                + "\nNothing of this slice goes out from there first. The driver "
                f"reads a `{LET}` in the document itself, and takes it from a "
                "person alone. Without one the resume looks again.",
        about={"runs": {bid: {
            "run": left.name, "commits": {
                str(root): shas for root, shas in left.commits.items()}}
            for bid, left in runs}},
        asks=[{"id": bid, **_ask(loop, left)} for bid, left in runs])


def _left(loop, repos: list[tuple[Path, str]]) -> list[Left]:
    """What the other runs left in `repos` that nobody let go: of each that is
    not over, and of one that is where its plan holds that repo. A run of this
    very slice, whose record was deleted, is not another's."""
    out: dict[str, Left] = {}
    let = list((loop.state.get("delivery") or {}).get("let_go") or ())
    for root, _ in repos:
        if loop._is_shared(root):
            continue
        for name, (row, waits) in check_table.others(loop, root).items():
            gone = {sha for at in let if at["repo"] == str(root)
                    for sha in slice_commits.same(loop, root, at["commits"],
                                                  waits)}
            if not (waits := waits - gone) or check_table.folder(
                    loop, name, row) == loop.slice_dir:
                continue
            state = check_table.record(loop, name, row)
            if over(state) and str(root) not in _held(loop, name, row):
                continue
            out.setdefault(name, Left(name, row, state, {})).commits[root] = [
                c.sha for c in slice_commits.log(
                    loop, root, "--no-walk=sorted", *sorted(waits))]
    return list(out.values())


def over(state: dict | None) -> bool:
    return (state or {}).get("run_phase") == "done"


def _held(loop, name: str, row: dict) -> dict[str, str]:
    """The repos that the other run's plan holds, by root, each with why."""
    at = check_table.folder(loop, name, row)
    try:
        return loop._push_holds((at / "plan.md").read_text())[0]
    except (OSError, TypeError):
        return {}


# -- the question ----------------------------------------------------------------

def _slice(left: Left) -> str:
    return "slice " + left.name.split("_")[0]


def _stops(left: Left) -> dict:
    return ((left.state or {}).get("bailouts") or [{}])[-1]


def _stands(left: Left) -> str:
    """Where the other run stands, as a clause."""
    if left.state is None:
        return "its run is on record no more"
    if over(left.state):
        return "it is over, and its plan holds that push"
    code = (left.state.get("exit") or {}).get("code")
    if code in (3, 4):
        reason = _stops(left).get("reason")
        return "its run stopped on " + STANDS.get(reason, f"`{reason}`")
    return {7: "its run was halted", 130: "its run was interrupted"}.get(
        code, "its run is still at work, or was cut short")


def _on_us(loop, left: Left) -> bool:
    """Whether the other run stands at this very question, over this one's
    commits."""
    stop = _stops(left)
    return stop.get("reason") == REASON and any(
        at["run"] == check_table.run_name(loop)
        for at in (stop.get("about") or {}).get("runs", {}).values())


def _ask(loop, left: Left) -> dict:
    who, repos = _slice(left), list(left.commits)
    n = sum(map(len, left.commits.values()))
    them = f"{n} commit{'s' if n > 1 else ''}"
    where = _join([root.name for root in repos])
    those = "that commit" if n == 1 else "those commits"
    if _on_us(loop, left):
        why = (f"I recommend letting {those} out. {who.capitalize()} has nothing "
               "of its own left to settle: it stands at this same question about "
               "this slice's commits, so each waits for the other. The project's "
               "checks before a push still read all of it.")
    elif over(left.state):
        held = "; ".join(f"{root.name}: {reason}" for root in repos if (
            reason := _held(loop, left.name, left.row).get(str(root))))
        why = (f"I recommend keeping {those} back. {who.capitalize()} is over, "
               f"and its plan holds that push ({held}). This slice pushes the "
               f"same branch, so {those} would go along.")
    elif left.state is None:
        why = (f"I recommend keeping {those} back. {who.capitalize()} left "
               f"{'it' if n == 1 else 'them'} there, and {_stands(left)}, so "
               "nothing says whether it was ever settled. This slice pushes the "
               f"same branch, so {those} would go along.")
    else:
        why = (f"I recommend taking {who} up first: {_stands(left)}. This slice "
               f"pushes the same branch, so {those} would go along, with whatever "
               "kept that run from pushing.")
    again = ("Once that run is over" if left.state and not over(left.state) else
             "Once you pushed them") + (
        ", or once they are off that branch, this slice goes on and asks nothing.")
    return {
        "kind": "decision",
        "headline": f"Keep {them} of {who} in {where} back, or let "
                    f"{'it' if n == 1 else 'them'} out with this slice's push",
        "body": f"{why} A push cannot be taken back.\n\n"
                f"What {who} left there:\n\n" + "\n".join(
                    _named(loop, root, shas)
                    for root, shas in left.commits.items())
                + _said_before(loop, left),
        "options": [
            {"label": KEEP,
             "line": "This slice stays stopped, and nothing of it is pushed from "
                     f"there. {again}"},
            {"label": LET,
             "line": "They go out with this slice's push, as they stand. This "
                     "holds for these commits alone, and only you can answer "
                     "it."}],
        "recommend": LET if _on_us(loop, left) else KEEP}


def _named(loop, root: Path, shas: list[str]) -> str:
    rows = [f"- {root.name}: {c.subject} (`{c.sha[:12]}`)" for c in
            slice_commits.log(loop, root, "--no-walk=sorted", *shas)]
    return "\n".join(rows[:NAMED] + (
        [f"- {root.name}: {len(rows) - NAMED} more"] if len(rows) > NAMED
        else []))


# -- the answer ------------------------------------------------------------------

def _said(loop) -> dict[str, tuple[dict, dict]]:
    """{a run the last such stop asked about: (what it was asked about, the
    answer's lines)}."""
    stop = check_table.last_stop(loop, REASON)
    asked = (stop.get("about") or {}).get("runs") or {}
    return {asked[bid]["run"]: (asked[bid], lines) for bid, lines in
            check_table.answers(loop, stop).items() if bid in asked} \
        if asked else {}


def _taken_up(loop) -> None:
    """What a person answered, on record (`let_go`) before anything is held
    against it."""
    held = loop.state["delivery"].setdefault("let_go", [])
    document = Path(check_table.last_stop(loop, REASON).get("document") or "").name
    for name, (asked, lines) in _said(loop).items():
        who = _answered_by(lines)
        if lines.get("answer") != LET or who == PILOT or any(
                (row["run"], row["document"]) == (name, document)
                for row in held):
            continue
        held += [{"run": name, "repo": repo, "commits": shas, "by": who,
                  "at": lines.get("at"), "document": document}
                 for repo, shas in asked["commits"].items()]
        loop._save_state()
        loop.log(f"[delivery] what the run {name.split()[0]} left goes out with "
                 f"this slice's push, on {who}'s answer in {document}")


def _said_before(loop, left: Left) -> str:
    """Why the question is put again behind an answer that did not count."""
    _, lines = _said(loop).get(left.name) or ({}, {})
    if lines.get("answer") == LET and _answered_by(lines) == PILOT:
        return ("\n\n**This is asked again because Pilot answered it.** Only a "
                "person's answer lets another run's commits out.")
    if check_table.last_stop(loop, REASON).get("unread"):
        return ("\n\n**This is asked again because the last answer did not "
                "read.** log.txt says why.")
    return ""
