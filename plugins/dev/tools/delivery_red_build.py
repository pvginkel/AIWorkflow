#!/usr/bin/env python3
"""A red build: sent its way as a red full test run is, the operator's question on one that nobody
settled, and the same commit built again.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

import delivery_rollouts
import red_run
import same_red
from delivery_gate import _keep_run, _looked_at_again
from delivery_order import _plan_order
from delivery_record import ACCEPTED, BY_AGENT, RED, SETTLED, _merged, _push_of, _rounds
from delivery_repos import _repos, _slices, _stands
from delivery_road import FIXED, PHASES, Road
from loop_errors import Bailout


def _reds(loop, root: Path) -> list[tuple[dict, dict]]:
    """The red builds of `root` that no good end came after, each with the round
    it was pushed in, the first one first. Later pushes that did not go out or
    were overtaken say nothing of them."""
    out: list[tuple[dict, dict]] = []
    for rnd in _rounds(loop):
        for row in rnd["pushes"]:
            if row["repo"] == str(root) and row["outcome"] == RED:
                out.append((rnd, row))
            elif row["repo"] == str(root) and row["outcome"] in SETTLED:
                out = []
    return out


def _red_left(loop) -> bool:
    """Whether a red build is open behind a round that the acceptance session
    delivers since origin could not be taken in: the session pushes what is
    left, and the driver alone has a commit built again."""
    rounds = _rounds(loop)
    return bool(rounds) and rounds[-1]["outcome"] == BY_AGENT \
        and loop.cfg.follows and not _plan_order(loop).by_hand \
        and any(_reds(loop, root) for root, _ in _repos(loop, out=True))


def _stops(loop) -> list[dict]:
    """The stops on record, the run's, or the fixes pass's while it
    delivers."""
    return (loop.state.get("bailouts") if loop._pass_repos is None
            else loop.state["fixes"].get("stops")) or []


def _asks(loop, row: dict) -> None:
    """The red build of `row` is what the stop now on its way asks about:
    `asked`, how many phases had merged, and `stop`, which one on record that
    is."""
    row.update(asked=_merged(loop), stop=len(_stops(loop)) + 1)


def _asked(loop, row: dict) -> bool:
    """Whether the operator was asked about the red build of `row`. A driver
    that was stopped before the stop was on record, or before its exit put the
    question (`RunLoop._note_untold`), asked nobody, and nobody's answer is
    another build."""
    stops, n = _stops(loop), row.get("stop", 0)
    return "asked" in row and len(stops) >= n and not (
        n and stops[n - 1].get("untold"))


def _build_red(loop, rnd: dict, root: Path, row: dict,
               road: Road) -> str | None:
    """A red build, sent its way as a red full test run is (red_run.py): the
    tests the project's command listed are run here, and each suite red again
    is a row of that run; with none, the build itself is the one row, for the
    test-fixer with its log. A suite gets one round of the test-fixer's here a
    build, the gate's apart.

    A red the operator's ruling accepts lets the round go on. One that is
    noted does not: the build deployed nothing, and nothing is left to push
    that would start another, so it is the operator's question
    (`delivery_red`). So is a red that comes back in a second build of the same
    code after its red phase: that phase found nothing to change in this repo,
    and a second would find no more. Another red in that second build
    (`same_red.same`) still gets its fixer and its phase. The resume follows
    the same commit afresh, and where it is still red with nothing merged
    since, the operator wants it built again (`_build_again`), but for a repo
    the plan came to hold over the stop, whose push would not go out: they are
    asked again.

    Where every repo stood as the build was found red is kept on its push
    (`stood`): what comes into another one after that can be its fix
    (`_fix_first`).

    The lease is let go before anything looks into the red: a red build left
    the stage as it was, and a test-fixer's round can take an hour."""
    row.setdefault("stood", _stands(loop))
    before = [other for kept in _rounds(loop) for other in kept["pushes"]
              if other is not row and other["repo"] == row["repo"]
              and other["outcome"] == RED and "again" not in other
              and _tree(loop, root, other) == _tree(loop, root, row)]
    asked = next((other for other in reversed(before)
                  if other["commit"] == row["commit"] and _asked(loop, other)
                  and other["asked"] == _merged(loop)), None)
    if asked and not _waived(loop, asked) \
            and str(root) not in loop._held_roots():
        _build_again(loop, root, row)
        return FIXED
    # a question that a kill kept from being put is put on the same red
    nth = 1 + sum(1 for other in before if other in rnd["pushes"]
                  and ("asks" not in other or _asked(loop, other)))
    name = (f"Delivery r{rnd['round']}'s build {nth if nth > 1 else ''}".strip()
            + f" of {root.name} at {row['commit'][:12]}")
    run = next((kept for kept in rnd["reds"] if kept["run"] == name), None)
    if run is None:
        loop.devlock.release(loop.log)
        run = _keep_run(loop, rnd, name, loop._build_rows(
            root, row["commit"], row["follow"],
            f"r{rnd['round']} build" + (f" {nth}" if nth > 1 else "")))
    rows = [r for r in run["results"] if not loop._build_accepted(r)]
    if not rows:
        loop.log(f"[delivery] {name} is red, accepted by plan.md's `## Driver "
                 "rulings` — the round goes on")
        return delivery_rollouts._ended(loop, row, ACCEPTED)
    loop.devlock.release(loop.log)
    routed = [r for r in rows if not red_run.phases_for(loop.state, r)] \
        if before else rows
    if routed:
        with _looked_at_again(loop, row):
            phased = road.build_red(loop, run, routed)
        if phased or any(red_run.fixed(loop, run, r, loop._suite_fixer(r))
                         for r in rows):
            delivery_rollouts._ended(loop, row, RED)
            return PHASES if phased else FIXED
    row["asks"] = True
    delivery_rollouts._ended(loop, row, RED)
    try:
        road.ask_build(loop, name, root, row, rows, _came_back(
            [_red_rows(loop, other) for other in before
             if _asked(loop, other) and other["commit"] != row["commit"]],
            rows))                      # a later look is no second build
    except Bailout:
        _asks(loop, row)
        raise


# What a build is red on beside one of the very same code that the run stopped
# on before it (`_came_back`).
SAME, OTHER = "same", "other"
OTHER_BEFORE = ("A build of the same code before this one was red on something "
                "else, so this red is a new one. ")


def _came_back(before: list[list[dict]], rows: list[dict]) -> str | None:
    """Whether one of `rows`, the reds of a build, is one of the builds
    `before` it had, each given by its rows: SAME, or OTHER. None where there
    is no build before it."""
    return None if not before else SAME if any(
        same_red.same(had, row) for was in before for had in was
        for row in rows) else OTHER


def _tree(loop, root: Path, row: dict) -> str:
    """The code a push of `root` carried, whichever commit brought it: an
    empty commit that has a red one built again is the same."""
    return loop.git("rev-parse", f"{row['commit']}^{{tree}}", root=root)


def _waived(loop, push: dict) -> bool:
    """Whether the plan's rulings accept by now every red of `push`'s build,
    which stopped the run: the operator answered with one."""
    rows = _red_rows(loop, push)
    return bool(rows) and all(loop._build_accepted(row) for row in rows)


def _red_rows(loop, push: dict) -> list[dict]:
    """The rows that the red of `push`'s build was routed by."""
    return [row for rnd in _rounds(loop) for run in rnd["reds"]
            if _push_of(rnd, run) is push for row in run["results"]]


def _build_again(loop, root: Path, push: dict) -> None:
    """The red commit of `push` built again, by an empty commit on top of its
    base, which goes out as any other: a push has the lease, its wrapper watches
    the roll and its build is followed. A build somebody started by hand has
    none of the three. Made of the base's tree and not through the index, which
    may hold another session's work in a shared repo. Where the base has gone on
    since, over the stop or during the last look, what the slice has there to
    push starts that build, and no other commit is made for it."""
    base, was = push["base"], push["commit"]
    line = loop._line(root, base)
    tip = loop.git("rev-parse", f"refs/heads/{line}", root=root)
    if tip != was and _slices(loop, root, base):
        delivery_rollouts._ended(loop, push, RED)
        loop.log(f"[delivery] {was[:12]} of {root.name} is still red, and "
                 f"{tip[:12]} stands on it by now: its push starts the build")
        return
    made = loop.git(
        "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m",
        f"Build {was[:12]} again, whose build was red (slice "
        f"{loop.slice_num})", root=root)
    push["again"] = made        # a second look at that build, not another
    loop._save_state()          # first: in a shared repo it is ours by this
    loop.git("update-ref", f"refs/heads/{line}", made, tip, root=root)
    delivery_rollouts._ended(loop, push, RED)
    loop.log(f"[delivery] {was[:12]} of {root.name} is still red, and what the "
             f"run stopped on was answered: built again, by the empty commit "
             f"{made[:12]} on top of it")


def _here(r: dict) -> str:
    """What the driver's own runs of a build's red came to, for the question
    and its details."""
    if r["component"]:
        return "red here too"
    if red_run.passed_again(r):
        return "every test it listed passed here"
    return f"none of it could be run here: {r['build']['why']}"


def _build_facts(loop, name: str, rows: list[dict]
                 ) -> tuple[list[str], list[str], bool]:
    """What is known of a red build nobody settled, for the question on it:
    its body's paragraphs, the end of what the command that followed the build
    said first, since that alone knows what the stage came to; a line of
    details per row; and whether a test-fixer had it."""
    body, details, fixer = [red_run.build_said(rows[0])], [], False
    for r in rows:
        evidence, measured = loop._red_facts(r)
        rec = loop._suite_fixer(r)
        body.append("\n".join(evidence))
        if measured:
            body.append(f"What was measured: {measured}")
        if rec:
            fixer = True
            body.append(red_run.fixer_said(rec, name))
        details.append(f"- {red_run.suite(r)}: {_here(r)}")
    return body, details, fixer


def _why_again(row: dict) -> str:
    """Why another build of the same commit may be green: what the driver's
    own runs of `row`, a red of the build that no component shows here, came
    to."""
    return ("I recommend another build of the same commit: "
            + (f"{_here(row)}, so it may be a race or something of the "
               "build's own." if red_run.passed_again(row) else
               "nothing shows that the code is at fault, and a second build "
               "says whether the red comes back."))


BUILD_AGAIN = {
    "label": "Build it again",
    "line": "The driver pushes an empty commit on top of it, with the devlock "
            "held and the push's own check, and follows the build that starts."}


def _ask_build(loop, name: str, root: Path, row: dict, rows: list[dict],
               came_back: str | None) -> None:
    """Stop the run on a red build nobody settled (exit 4), `came_back` where
    the run stopped on a build of this very code before (`_came_back`). The
    recommendation is another build until the red came back in one, but where
    the tests are red here and no phase has looked at them: a phase that
    changed nothing here found nothing, or put its fix in another repo, and
    neither has had a build since."""
    here = [r for r in rows if r["component"]]
    suites = ", ".join(red_run.suite(r) for r in rows)
    body, details, fixer = _build_facts(loop, name, rows)
    had = {red_run.suite(r): red_run.phases_for(loop.state, r) for r in rows}
    phased = [pid for ids in had.values() for pid in ids]
    others = [suite for suite, ids in had.items() if not ids]
    unsettled = ("the test-fixer did not settle it, and nothing measured makes "
                 "it this slice's" if fixer else
                 "nothing measured makes it this slice's")
    done = ("; ".join(
                f"{red_run.phases_said(ids)}" if len(had) == 1 else
                f"{red_run.phases_said(ids).removesuffix('it')}{suite}"
                for suite, ids in had.items() if ids)
            + (f"; of {', '.join(others)}, {unsettled}" if others else "")
            + f", and nothing more is left to push in {root.name}" if phased
            else unsettled[0].upper() + unsettled[1:])
    left = "".join(red_run.beside(loop.state, r, had[red_run.suite(r)])
                   for r in rows)
    if str(root) in loop._held_roots():
        done += (". The plan holds that repo by now, so no build can be "
                 "started there: lift the hold to have one")
    fix, build = "Fix it in this slice", BUILD_AGAIN["label"]
    why = ("I recommend fixing it here: a second build of the same code was "
           "red on it too, so a third would most likely be as well."
           if came_back == SAME else
           "I recommend another build of the same commit: it has had none "
           "since that phase." if phased else
           "I recommend fixing it here all the same: the tests are red in this "
           "environment too, so another build would most likely be red as well."
           if here else _why_again(rows[0]))
    raise Bailout(
        "delivery_red", question=True,
        details=f"{name} is red, nobody made it the slice's, and nothing is "
                "left to push that would start another build:\n"
                + "\n".join(details)
                + "\nThe resume follows the same commit again, and has it "
                  "built again where it is still red and no phase merged.",
        asks=[{
            "kind": "decision",
            "headline": f"How the slice goes on after a red build of "
                        f"{root.name}",
            "body": "\n\n".join([
                f"The build of `{row['commit'][:12]}` is red on {suites}. "
                f"{done}.{left} "
                f"{OTHER_BEFORE if came_back == OTHER else ''}{why}",
                *body]),
            "options": [
                BUILD_AGAIN,
                {"label": fix,
                 "line": "One more phase makes it pass. It is reviewed, the "
                         "docs run again, and the slice is pushed again."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here. The push is on origin, "
                         "and its build red."}],
            "recommend": fix if came_back == SAME or (here and not phased)
            else build}])
