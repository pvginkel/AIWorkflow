#!/usr/bin/env python3
"""A red of the fixes pass's gate, or of a build it started: whether the fixes made it, and the
test-fixer's round on one that they did.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from pathlib import Path

import delivery_gate
import delivery_road
import red_run
from close_out_store import find_by_headline
from loop_errors import FixesLeftOut


def _gate_red(loop, rnd: dict, root: Path, cmd: str, log: Path,
              start: int) -> str | None:
    """A red of the pass's gate. None where the gate goes on over it: run once
    more on the same tree first, then passed over where a run's gate would
    (`delivery_gate._passed_over`), or where the same command is red on the commit
    the fixes stand on. Any other is theirs: the test-fixer has a round where
    it is a suite of the pass's own repo, and what stands after it leaves the
    fixes out. One of the suite that the full test run noted is on record
    already, so it gets no entry more."""
    loop.devlock.release(loop.log)      # each look runs the gate once more
    again = rnd.setdefault("again", [])
    at = [str(root), cmd, loop._tree_now(root)]
    if at not in again:
        again.append(at)
        loop._save_state()
        loop.log(f"[fixes] `{cmd}` in {root.name} is red with the fixes — once "
                 "more on the same tree before anything is concluded")
        return None
    row = delivery_gate._gate_row(loop, rnd, root, cmd, log)
    if delivery_gate._passed_over(loop, rnd, root, row, cmd, log, start, True):
        return None
    run = delivery_gate._keep_run(loop, rnd, f"the fixes pass's gate, round "
                                  f"{rnd['round']}", [row])
    if "held" in row:
        return _held_red(loop, rnd, root, row, cmd, log)
    outcome, bare = loop._red_without(root, cmd, log, start)
    if outcome == "red":
        if row["verb"] != "test" or loop._noted_red(
                root, row["component"]) is None:
            _report_older(loop, root, row, cmd,
                          "and once more on the commit they stand on, so it "
                          "is older than they are",
                          f"\n- the run without them: {bare}")
        delivery_gate._accept(loop, rnd, root, cmd, log,
                              f"red without the fixes too ({bare})")
        return None
    said = ""
    if delivery_gate._fixable(loop, row) and not loop.state["fixes"].get("reason"):
        if delivery_gate._fixer_settles(loop, run, row):
            return delivery_road.FIXED
        rec = loop._suite_fixer(row)
        said = (". " + red_run.fixer_said(rec, run["run"])) if rec else ""
    raise FixesLeftOut(
        # the logs by their names: the slice's folder moves as it is closed
        f"the fixes were made, and `{cmd}` in {root.name} is red with them on "
        f"two runs ({log.name})"
        + WITHOUT.get(outcome, ", and the run without them says nothing of it")
        + f" ({bare.name})" + said)


# What the run on the commit the fixes stand on said of a red that is theirs.
WITHOUT = {"green": " and green without them",
           "other_red": ", and without them it is red on other tests"}


def _held_red(loop, rnd: dict, root: Path, row: dict, cmd: str,
              log: Path) -> None:
    """A red of a component of `root` whose files another repo holds. No run
    without the fixes can be made of one: a worktree of `root` has none of
    those files. So it is the fixes' where they changed that repo, and else it
    is not."""
    held = Path(row["held"]).name if row["held"] else "no repo"
    if row["held"] in loop._pass_repos:
        raise FixesLeftOut(
            f"the fixes were made, and `{cmd}` in {root.name}, whose files are "
            f"in {held}, is red with them on two runs ({log.name})")
    _report_older(loop, root, row, cmd,
                  f"and its files are in {held}, which they did not change")
    delivery_gate._accept(loop, rnd, root, cmd, log,
                          f"its files are in {held}, which the fixes did not change")


def _report_older(loop, root: Path, row: dict, cmd: str, why: str,
                  more: str = "") -> None:
    """The entry of a red the fixes did not make, once a command: `why` that is
    known, and `more` of what the runs left."""
    verb, name = row["verb"], red_run.suite(row)
    headline = f"{name}'s {verb} is red without the fixes pass's commits too"
    if find_by_headline(loop.slice_dir, "defect", headline):
        return
    before = ("did not run it, since it left that app out"
              if loop._was_left_out(root, row["component"])
              else "did not leave it red")
    loop._report(
        "defect", headline,
        f"`{cmd}` went red twice in {root.name} with the fixes in, {why}. The "
        f"slice's full test run {before}.\n\n"
        f"- the run with the fixes: {row['log']}{more}",
        consequence=f"this {verb} goes red in any run, a phase's gate, a full "
                    "test run or CI, until it is fixed. The fixes went out "
                    "past it.",
        provenance="witnessed — the fixes pass's gate",
        proposal=f"card: make {name}'s {verb} pass, starting from the runs "
                 "above",
        labels=loop._noted_labels(row))


def _build_red(loop, run: dict, rows: list[dict]) -> bool:
    """A red build's rows: each suite has its round of the test-fixer's and
    its place, before the slice or in it, as in a run (`red_run.course`), and
    whatever stands is the operator's. No phase is appended. With the fixes
    left out there is no round either: its commit would not go out."""
    for row in rows if not loop.state["fixes"].get("reason") else ():
        red_run.course(loop, run, row)
    return False
