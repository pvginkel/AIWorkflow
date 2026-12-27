#!/usr/bin/env python3
"""The gate before a push: what it runs in which repo, a red of it sent its way or passed over, and
the test-fixer's round on one, a round that a stop left open among them.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

import contextlib
from collections.abc import Callable
from pathlib import Path

import delivery_commands
import delivery_rollouts
import red_run
from delivery_record import RED, _merged, _push_of, _record, _rounds
from delivery_road import FIXED, PHASES, Road
from loop_errors import Bailout


def _ruled(loop, row: dict) -> bool:
    """Whether the plan's rulings cover this red now, the gate's or a
    build's."""
    return (loop._build_accepted(row) if "build" in row
            else loop._ruled_rows([row])[0][0] != "red")


def _gate(loop, rnd: dict, road: Road) -> str | None:
    """The gate over every repo of the run with a kc manifest, on the base as
    it would be pushed: lint, build, and the tests over what changed since
    the full test run (`RunLoop._run_doc_gate`). None once each is green. In a
    round of `only` some of them the others have it before their own push, but
    for the components whose files one of these holds (`_gated`)."""
    for root, within in _gated(loop, rnd):
        while red := _met(loop, rnd, root) or _gate_run(loop, rnd, root,
                                                        within):
            way = road.gate_red(loop, rnd, root, *red)
            if way is not None:
                return way
    return None


def _gated(loop, rnd: dict) -> list[tuple[Path, set[str] | None]]:
    """What the gate of this round runs (`RunLoop._run_in`): every repo of the
    run with a manifest, or those of `only` in a round of some, or those the
    fixes pass has commits in. Beside them, of each other repo the slice
    touched, the components whose files one of these holds (AIWF-337): the
    commits that go out are what those suites test, and no other gate has
    them."""
    targets = loop._sweep_targets()
    if loop._pass_repos is None:
        return [ran for ran in loop._run_in(targets, rnd.get("only"))
                if ran[1] is None or ran[1]]
    mine = {root.resolve() for root in targets}
    others = [root for key in sorted(loop.state["bases"])
              if (root := Path(key)).resolve() not in mine
              and not loop._is_spec_root(root)]
    return [(root, None) for root in targets] + [
        ran for ran in loop._run_in(others, loop._pass_repos) if ran[1]]


@contextlib.contextmanager
def _counted(loop, root: Path):
    """The gate's record of `root` (`RunLoop._run_doc_gate`'s `ds`), its runs
    counted over all the repos, so that no two share a log or a history
    row's number."""
    record = _record(loop)
    ds = record["gates"].setdefault(str(root), {})
    ds["gate_runs"] = record["gate_runs"]
    try:
        yield ds
    finally:
        record["gate_runs"] = ds["gate_runs"]


def _gate_args(loop, rnd: dict, root: Path,
               within: set[str] | None = None) -> dict:
    """What each run of the gate in `root` is given: its names, the components
    it runs where that is not every one, and the reds this round passes over on
    the tree as it is."""
    tree = loop._tree_now(root)
    return {"stem": "delivery_gate", "role": "delivery-gate",
            "label": "[delivery]", "root": root,
            **({} if within is None else {"within": within}),
            "older": {rec["cmd"]: rec["log"] for rec in rnd["accepted"]
                      if (rec["repo"], rec["tree"]) == (str(root), tree)}}


def _gate_run(loop, rnd: dict, root: Path, within: set[str] | None = None
              ) -> tuple[str, Path, int] | None:
    """One run of the gate in `root`: None where it is green, else the command
    it stopped on, the log and the byte its output starts at. A run after a
    red one goes over the paths of both (`_red_doc_selection`): a fix can take
    a change back and leave the red test out of its own selection."""
    at: dict = {}
    with _counted(loop, root) as ds:
        green, log = loop._run_doc_gate(
            ds, at=at, **_gate_args(loop, rnd, root, within),
            **loop._red_doc_selection(ds))
    return None if green else (at["cmd"], Path(log), at.get("start", 0))


def _meet(loop, rnd: dict, root: Path, cmd: str, log: Path | str,
          start: int) -> None:
    """The red of another command `cmd`, on which a second look at one red
    ended: kept as `met`, one a repo, so that the gate takes it as a red of its
    own (`_met`). Run once more first, a flake there would be green and nobody
    told."""
    rnd.setdefault("met", {})[str(root)] = {
        "tree": loop._tree_now(root), "cmd": cmd, "log": str(log),
        "start": start}
    loop._save_state()


def _met(loop, rnd: dict, root: Path) -> tuple[str, Path, int] | None:
    """That red, as `_gate_run` gives one, once the gate comes to its repo:
    while that is as it was, and no ruling of the plan's covers the red."""
    met = rnd.get("met", {}).pop(str(root), None)
    if met is None:
        return None
    log = Path(met["log"])
    if met["tree"] != loop._tree_now(root) or _ruled(
            loop, _gate_row(loop, rnd, root, met["cmd"], log)):
        return None
    return met["cmd"], log, met["start"]


def _gate_red(loop, rnd: dict, root: Path, cmd: str, log: Path,
              start: int) -> str | None:
    """A red of the gate, sent its way. None where the gate goes on over it,
    on this tree (`_passed_over`). A suite that had its red phase is not let
    through as older: red again after it is the operator's.

    Any other is taken as the slice's. A suite goes to the test-fixer, one
    round a round of Delivery's, and what it does not settle is the operator's
    question. A `lint`, a `build` and a suite in a shared repo no fixer may
    take: each gets a red phase, and after that the question.

    A fixer that answers `blocked` stops the run, but on a red that the gate
    passes on the same tree (`_passes`): the gate goes on over that one, with
    an event (AIWF-335). Not where the fixer places it in the slice: then
    nothing outside the slice is the cause, and it is the operator's."""
    row = _gate_row(loop, rnd, root, cmd, log)
    had = red_run.phases_for(loop.state, row)
    if _passed_over(loop, rnd, root, row, cmd, log, start, not had):
        return None
    run = _keep_run(loop, rnd, f"Delivery r{rnd['round']}'s gate", [row])
    fixable = _fixable(loop, row)
    if fixable and _fixer_settles(loop, run, row,
                                  lambda: _passes(loop, rnd, row)):
        return FIXED
    if row.get("passed") and not had and (
            loop._suite_fixer(row)["placed"] != "in_slice"):
        _tell_blocked(loop, run, row)
        return None
    if (fixable or had) and not red_run.answered(loop, run, row):
        red_run.ask(loop, run, [row])
    red_run.plan(loop, run["run"], [row])
    red_run.append(loop)
    return PHASES


def _gate_row(loop, rnd: dict, root: Path, cmd: str, log: Path) -> dict:
    """A red command of the gate as red_run.py routes a red."""
    _, _, verb, _, component = cmd.split()
    away = loop._held_elsewhere(root)
    return {"repo": str(root), "component": component, "verb": verb,
            "outcome": "red", "green": False, "log": str(log), "duration_s": 0,
            "delivery": f"r{rnd['round']} gate", "measured": "",
            **({"held": away[component]} if component in away else {})}


def _passed_over(loop, rnd: dict, root: Path, row: dict, cmd: str, log: Path,
                 start: int, older: bool) -> bool:
    """Whether the gate goes on over the red `row`: one the full test run
    noted, one measured as older than what the slice wrote since its suite's
    last full green, where `older` lets that count, or one of another
    session's uncommitted edit in a shared repo. What was measured is on the
    row either way, and an older one has its entry. The lease is let go before
    anything runs to tell: that can take as long as the gate did."""
    if row["verb"] == "test" and loop._noted_again(
            root, row["component"], log, start):
        _accept(loop, rnd, root, cmd, log,
                "the full test run noted that very red")
        return True
    loop.devlock.release(loop.log)
    if row["verb"] == "test":
        with _counted(loop, root) as ds:
            measured = loop._measure_doc_red(
                ds, log, **_gate_args(loop, rnd, root))
        row["second"] = _second_look(measured)
        if measured and measured.get("met"):
            _meet(loop, rnd, root, *measured["met"])
        if measured and measured["older"]:
            if older:
                loop._report_older_doc_red(measured, root)
                _accept(loop, rnd, root, cmd, log,
                        "older than what the slice wrote since")
                return True
            loop._report_older_doc_red(measured, root, asked=True)
            row["older"] = True         # for the question's words
        row["measured"] = measured["text"] if measured else ""
    if loop._green_on_commit(root, cmd, log):
        _accept(loop, rnd, root, cmd, log, "green on the commit alone: "
                "it is of another session's uncommitted edit")
        return True
    return False


def _second_look(measured: dict | None) -> str | None:
    """What the measurement of a red of the gate saw of it on the same tree:
    `red` again, the failing tests alone or the gate's second run; `green`, that
    second run, also one that ended on another command's red behind it; None
    where nothing ran the gate again."""
    if measured is None:
        return None
    if measured.get("regate") == "red" or any(
            test["tree"] == "red" for test in measured.get("tests") or ()):
        return "red"
    return measured.get("regate")


def _passes(loop, rnd: dict, row: dict) -> bool:
    """Whether the red suite `row` of the gate is green on the same tree, asked
    where its test-fixer answered `blocked`: by the measurement, or, where
    nothing ran the gate again, by one more run of it here. A red of another
    command there is met as the gate goes on (`_meet`). It is on the row as
    `passed`."""
    if row.get("second") is None:
        root, cmd = Path(row["repo"]), red_run.command(row)
        loop.log("[delivery] the test-fixer is blocked on a red that nothing "
                 f"ran again: the gate runs once more in {root.name}, on the "
                 "same tree")
        red = _gate_run(loop, rnd, root)
        if red and red[0] != cmd:
            _meet(loop, rnd, root, *red)
        row["second"] = "green" if red is None or (
            red[0] != cmd and _green_now(loop, root, cmd)) else "red"
    row["passed"] = row["second"] == "green"
    loop._save_state()
    return row["passed"]


def _green_now(loop, root: Path, cmd: str) -> bool:
    """Whether a gate had the test command `cmd` green on `root` as it is: a
    gate that stopped on another command need not have come to this one."""
    tree = loop._tree_now(root)
    own = (_record(loop)["gates"][str(root)].get("selected_greens")
           or {}).get(cmd) or {}
    return tree is not None and (
        own.get("tree") == tree
        or loop._earlier_green(root, cmd.split(), tree) is not None)


def _tell_blocked(loop, run: dict, row: dict) -> None:
    """The event of a red of the gate its test-fixer was blocked on and the gate
    passed. Nobody works the report by now, so it asks for the card that the
    table alone would not."""
    rec, name = loop._suite_fixer(row), red_run.suite(row)
    red_run.report_blocked(
        loop, name, run["run"], [
            f"`{red_run.command(row)}` went red in {run['run']}, and passed "
            "when the gate ran again on the same tree.",
            red_run.fixer_said(rec, run["run"]),
            "\n".join(loop._red_facts(row)[0])],
        consequence="the same red can come back at any gate, a full test "
                    "run's or CI's, until what blocked the test-fixer is put "
                    "right. The slice goes out past it, its gate green.",
        provenance=f"witnessed — {run['run']}, test-fixer r{rec['round']}",
        proposal=f"card: put right what blocked the test-fixer on {name}'s "
                 "tests, unless it has its card already",
        labels=loop._noted_labels(row))


def _fixable(loop, row: dict) -> bool:
    """Whether a test-fixer may take the red: a suite's, in a repo that no
    other session shares and that holds the suite's files."""
    return (row["verb"] == "test" and "held" not in row
            and not loop._is_shared(Path(row["repo"])))


def _fixer_settles(loop, run: dict, row: dict,
                   passes: Callable[[], bool] | None = None) -> bool:
    """The test-fixer's round on a red suite of the gate, one a round of
    Delivery's: whether it left a fix now. The lease is let go first, since the
    round can take an hour. `passes` is what a `blocked` one is asked
    (`RunLoop._fix_sweep_red`); the fixes pass gives none, whose gate has run
    twice on the same tree before a fixer sees its red."""
    rec = loop._suite_fixer(row)
    if rec is not None and "as" in rec:
        return False
    loop.devlock.release(loop.log)
    return loop._fix_sweep_red(run["run"], row, rec, passes)["as"] == "clean"


def _accept(loop, rnd: dict, root: Path, cmd: str, log: Path,
            why: str) -> None:
    """The gate goes on over this red, on this tree alone: a later commit is a
    tree nobody judged it on."""
    rnd["accepted"].append({"repo": str(root), "cmd": cmd,
                            "tree": loop._tree_now(root), "log": str(log),
                            "why": why})
    loop._save_state()
    loop.log(f"[delivery] `{cmd}` in {root.name} is red and holds nothing up: "
             f"{why} ({log})")


def _keep_run(loop, rnd: dict, name: str, rows: list[dict]) -> dict:
    """A red run of Delivery's as red_run.py routes one, on record under its
    name before anything is done about it, so that a round a stop cuts short
    is finished on the same red (`finish_open_round`)."""
    roots = [*loop._sweep_targets(), *(Path(row["repo"]) for row in rows)]
    run = {"run": name, "results": rows,
           "commits": loop._sweep_heads(list(dict.fromkeys(roots)))}
    rnd["reds"] = [kept for kept in rnd["reds"] if kept["run"] != name] + [run]
    loop._save_state()
    return run


def finish_open_round(loop) -> None:
    """A resume's first work: what a killed driver left running is ended
    (`end_left`). Then the test-fixer's round a stop left open over one of
    Delivery's reds is finished on the red it was given, before the commit it
    may have made moves the head under the next step. Of a build's red that it
    leaves the slice's the phase goes on record here, since what it measured is
    known to nobody once another suite's phase, on record already, has closed
    the round. A gate's is the operator's question, or has its event where the
    fixer was blocked and the gate passes, and the fixes pass has no phases."""
    delivery_commands.end_left(loop)
    for rnd in _rounds(loop)[-1:]:
        for run in rnd["reds"] if rnd["outcome"] is None else ():
            for row in run["results"]:
                rec, push = loop._suite_fixer(row), _push_of(rnd, run)
                if rec is None:
                    continue
                gate = push is None and loop._pass_repos is None
                if "as" not in rec:
                    with _looked_at_again(loop, push):
                        loop._fix_sweep_red(
                            run["run"], row, rec,
                            (lambda rnd=rnd, row=row: _passes(loop, rnd, row))
                            if gate else None)
                if gate and row.get("passed") \
                        and not red_run.phases_for(loop.state, row):
                    _tell_blocked(loop, run, row)
                if push is not None and push["outcome"] is None \
                        and loop._pass_repos is None \
                        and not red_run.phases_for(loop.state, row) \
                        and red_run.course(loop, run, row) == red_run.PHASE:
                    red_run.plan(loop, run["run"], [row])


@contextlib.contextmanager
def _looked_at_again(loop, push: dict | None):
    """A test-fixer that answers `blocked` on a build names something outside
    the tree. Its push is closed as red, and once that is put right the resume
    follows the commit afresh (`_owed`), and has it built again where nobody
    did (`_build_again`)."""
    try:
        yield
    except Bailout as bail:
        if push is not None and bail.reason == "blocked":
            push["asked"] = _merged(loop)
            delivery_rollouts._ended(loop, push, RED)
        raise
