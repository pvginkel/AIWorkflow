#!/usr/bin/env python3
"""The full test run after a slice's phases, and the road of each red in it.

A red is routed by the driver's own rules, with no session asked
(${CLAUDE_PLUGIN_ROOT}/docs/run-tail.md § A red full test run): a suite goes to
the test-fixer, whose measurement says whose the red is; what is the slice's
own, and a red no fixer may take, becomes a red phase, which the driver appends
to the plan as it appends a split phase; what is older than the slice, or
nobody could place, is noted on the commit it was red on, with a close-out
entry that asks for its card; and a row red again after its red phase is the
operator's question. Which red is the same one again, same_red.py says.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone: run_loop.py runs as `__main__`, and a module
that imports it loads a second copy (loop_errors.py). `row` is a row of the
run's record, state.json's `gate_sweep`, and `rec` the test-fixer's round on
its suite, one of `base_dispatches` (`RunLoop._suite_fixer`).

Delivery's gate and the build its push starts take the same road
(delivery.py): a run is a full test run by its number, or one of Delivery's by
its name, "Delivery r2's gate", and its record holds the same three keys a red
is routed by, `run`, `commits` and `results`. Stdlib only.
"""

from pathlib import Path

import over_a_stop
import project_command
import same_red
from close_out_store import ReportError, find_by_headline
from loop_errors import Bailout
from sweep_prompts import (
    EXECUTOR_RED_FIX_PROMPT,
    PLACEMENTS,
    RED_FIX_AFTER_DELIVERY,
    RED_FIX_AFTER_RUN,
    RED_FIX_AGAIN_APPS,
    RED_FIX_AGAIN_EVERY,
)

# What becomes of one red row (`course`): its fixer committed a fix, so the
# full run goes again; it is noted, and holds nothing up; or it is a red
# phase's.
FIXED, NOTED, PHASE = "fixed", "noted", "phase"

# The opening of a noted red's close-out entry, by what the driver's re-run of
# the suite came to and where the red was placed: (headline, what it is). The
# suite's name opens the headline.
NOTED_FLAKY = ("{suite}'s tests are flaky, and nobody made them deterministic",
               "The suite went red once and passed when the driver ran it "
               "again on the same tree.")
NOTED_OLDER = ("{suite}'s tests fail, and did before this slice",
               "The suite is red on this slice's tree and was red on the "
               "commit before it.")
NOTED_UNPLACED = ("{suite}'s tests fail, and nobody could tell since when",
                  "The suite is red on this slice's tree. No run on the "
                  "commit before it says whether the slice caused it.")
# The same of a red build of which nothing went red here (the row of no
# component, `RunLoop._build_rows`): its listed tests passed, or none ran.
NOTED_BUILD_PASSED = (
    "{suite}'s build went red on tests that pass outside it",
    "The build that the slice's push started is red, and every test it listed "
    "as failing passed when the driver ran them alone.")
NOTED_BUILD = (
    "{suite}'s build went red, and nobody could show on what",
    "The build that the slice's push started is red, and no run of the driver's "
    "shows what it is red on.")


def run_said(n: int | str) -> str:
    """Run `n` as the report, a phase or a question names it: a full test run
    by its number, one of Delivery's by the name it has."""
    return f"full test run r{n}" if isinstance(n, int) else n


def suite(row: dict) -> str:
    """`PilotApp/frontend`; the repo alone for a red of its build that no
    component's tests showed (`RunLoop._build_rows`)."""
    repo = Path(row["repo"]).name
    return f"{repo}/{row['component']}" if row["component"] else repo


def command(row: dict) -> str:
    return f"kc project {row['verb']}" + (
        f" --project {row['component']}" if row["component"] else "")


def home(row: dict) -> str:
    """The repo whose commits a row's suite stands and falls with: the row's
    own, but for a component whose files another repo holds (`held`,
    `RunLoop._held_elsewhere`)."""
    return row.get("held") or row["repo"]


def passed_again(row: dict) -> bool:
    """Whether a red `test` row's re-run was green: a flake, by that alone. A
    re-run that came to nothing is no pass."""
    return (row.get("rerun") or {}).get("outcome") == "green"


def placed_by_driver(row: dict) -> str | None:
    """Where the driver's own runs of a red row put it, on the tree and on the
    commit before the slice. By its failing tests alone
    (`RunLoop._place_sweep_red`): `in_slice` where one at least is the
    slice's, `before_slice` where each is older. By the whole suite there
    (`RunLoop._place_red_whole`): `before_slice` where that is the same red,
    `in_slice` where it is green or red on other tests. None where no such
    run was made or it does not say, as one red with nothing that tells the
    two reds apart (`unread`)."""
    rerun = row.get("rerun") or {}
    placed = ({t.get("placed") for t in rerun.get("tests") or ()}
              if rerun.get("base") else set())
    whole = (rerun.get("whole_base") or {}).get("outcome")
    return ("in_slice" if "phase" in placed or whole in ("green", "other_red")
            else "before_slice" if placed == {"older"} or whole == "red"
            else None)


def placement(given) -> str | None:
    """A test-fixer's `placed` as one of PLACEMENTS, however it is cased or
    joined (`In-slice`). None for one that is missing or says anything else:
    that red was placed by nobody, which is no `unplaced`."""
    said = given.strip(" `\"'\n\t").lower() if isinstance(given, str) else ""
    said = said.replace("-", "_").replace(" ", "_")
    return said if said in PLACEMENTS else None


def placed(row: dict, rec: dict | None, n: int) -> str | None:
    """Where a red `test` row of full run `n` was put (PLACEMENTS), None where
    nobody put it anywhere. The test-fixer's measurement of this very red
    comes first, then the driver's own. What the fixer said of the suite in an
    earlier run places nothing: it measured another red, on another commit."""
    said = rec.get("placed") if rec and rec.get("sweep") == n else None
    if said in ("in_slice", "before_slice"):
        return said
    return placed_by_driver(row) or said


def placing(row: dict, rec: dict | None, n: int) -> str:
    """Where a red `test` row of full run `n` belongs (PLACEMENTS): where it
    was put (`placed`), and with no word of it, a red that reproduced is the
    slice's, so that it is never let out unlooked at, and one that passed
    again is nobody's."""
    return placed(row, rec, n) or (
        "unplaced" if passed_again(row) else "in_slice")


# -- state.json's red_phases, noted_reds and red_question --------------------

def phases(state: dict) -> dict[str, dict]:
    """The red phases on record: {phase id: {target, sweep, rows, appended}}."""
    held = state.get("red_phases")
    return held if isinstance(held, dict) else {}


def phase(state: dict, phase_id: str) -> dict | None:
    """The record of red phase `phase_id`, None for any other phase."""
    return phases(state).get(phase_id)


def phases_for(state: dict, row: dict) -> list[str]:
    """The red phases this red had (`same_red.same`), in the order they were
    appended."""
    return [pid for pid, rec in phases(state).items()
            if any(same_red.same(had, row) for had in rec["rows"])]


def beside(state: dict, row: dict, ids: list[str]) -> str:
    """What the red phases `ids`, which `row` had, leave to be said of it
    (`same_red.beside`)."""
    return same_red.beside([had for pid, rec in phases(state).items() if pid in ids
                            for had in rec["rows"] if same_red.same(had, row)], row)


def spent(state: dict, n: int) -> bool:
    """Whether full run `n` has been acted on by a red phase, so that it goes
    again even where that phase changed nothing."""
    return any(rec["sweep"] == n for rec in phases(state).values())


def noted(state: dict, row: dict, commits: dict | None) -> dict | None:
    """The record of a red noted on the commit this row ran on, or None. A
    later commit in that repo, another suite's fix included, is a tree nobody
    judged it on, so a red there is routed again. So is one a container's kill
    cut short: the note is about the suite's tests."""
    head = (commits or {}).get(home(row))
    return next((rec for rec in full_run_notes(state)
                 if head is not None and rec.get("head") == head
                 and not row.get("killed")
                 and (rec.get("repo"), rec.get("component"))
                 == (row["repo"], row["component"])), None)


def noted_before(state: dict, row: dict) -> bool:
    """Whether a full test run noted a red of this suite, on any commit."""
    return any((rec.get("repo"), rec.get("component"))
               == (row["repo"], row["component"])
               for rec in full_run_notes(state))


def full_run_notes(state: dict) -> list[dict]:
    """The reds a full test run noted. A build's red is noted for its card
    alone: the operator is asked how the slice goes on with it, and a note
    that let it pass would send the slice out again on the red they had
    fixed."""
    return [rec for rec in state.get("noted_reds") or ()
            if isinstance(rec.get("sweep"), int)]


def answered(loop, sweep: dict, row: dict) -> bool:
    """Whether the operator was asked about this row on the tree it is red on,
    so that the resume is their answer: one further phase, since `Go on` is a
    ruling and leaves no red. A commit since the question makes it another
    red, the operator's own fix or a phase they added to the plan; but not one
    in a shared repo, where other sessions commit too. An answer on a build's
    red is of that build alone: the next one can be red on something else."""
    asked = loop.state.get("red_question") or {}
    was = asked.get("commits") or {}
    if ("build" in row or asked.get("build")) \
            and asked.get("sweep") != sweep["run"]:
        return False
    return list(same_red.key(row)) in (asked.get("rows") or []) and all(
        was.get(repo) == sha or loop._is_shared(Path(repo))
        for repo, sha in sweep["commits"].items())


def phase_target(loop, row: dict) -> str:
    """The Target of a red phase for this row: the one the test-fixer's
    verdict names as the fault's where it resolves, else the row's own
    component."""
    rec = loop._suite_fixer(row) if row["verb"] == "test" else None
    return ((loop._fault_target(row, rec.get("target")) if rec else None)
            or loop._row_target(row))


# -- the step ----------------------------------------------------------------

def full_test_run(loop) -> bool:
    """The full test run, until it stands: True → loop again, red phases were
    appended and not run yet; False once it holds no red the plan's rulings and
    the noted reds do not cover, or once nothing ran.

    A run that stands is not made again, whatever merges after it
    (`RunLoop._full_run_owed`): the caller then passes straight through. Before
    a run is made, a moved origin is taken where the project has the driver
    take it (`[devlock] take_origin`), so that what is run is what goes out; but
    not before one that goes on after Pilot's halt (`_halted_results_stand`)."""
    loop.state["run_phase"] = "sweep"
    loop._save_state()
    if loop._full_run_owed() and answer(loop):
        return True
    while True:
        if loop._full_run_owed():
            over_a_stop.clear(loop)     # the suites read what is checked out
            if loop._takes_origin() and not loop._halted_results_stand():
                loop._take_test_origin()
        sweep = loop._ensure_gate_sweep()
        reds = loop._sweep_reds(sweep)
        if not reds:
            # What a run made again would have been told: none is.
            loop._take_why("check")
            asked = loop.state.get("red_question") or {}
            # Delivery's is answered where its red is met again
            if isinstance(asked.get("sweep"), int):
                loop.state.pop("red_question")
                loop._save_state()
            return False
        if route(loop, sweep, reds):
            return True


def answer(loop) -> bool:
    """The operator's answer to a question on the run on record, acted on
    before that run is made again for another session's commit in a shared
    repo: one that happens to pass now would drop the phase they asked for
    (`delivery._answered` is the same for the gate's). True where one was
    appended. What else was red then is met again in the run after it. A
    commit in any other repo may be their own fix, which the run made again
    looks at first."""
    sweep = loop.state.get("gate_sweep") or {}
    asked = loop.state.get("red_question") or {}
    if not sweep or asked.get("sweep") != sweep["run"]:
        return False
    rows = [row for row in loop._sweep_reds(sweep)
            if list(same_red.key(row)) in asked["rows"]]
    moved = loop._moved_since_sweep(loop._sweep_heads(loop._sweep_targets()))
    if not rows or not all(loop._is_shared(Path(repo)) for repo in moved):
        return False
    plan(loop, sweep["run"], rows)
    return append(loop)


def finish_open_round(loop) -> None:
    """A resume's first work, before a phase runs or anything sweeps: what a
    stop cut short between a red and its phase. The test-fixer's round left
    open is finished: the commit it may have made moved the head its red was
    swept on, and a sweep there would replace the record that red is in. A red
    that a round of this run found to be a phase's has its phase put on
    record, since the next full run would not know what that round measured;
    any other red is routed when the loop gets there (`course`). A round on
    one of Delivery's reds is finished the same way, and its red is met again
    in Delivery (`delivery_gate.finish_open_round`). Then every phase on
    record is put in the plan (`append`)."""
    loop._finish_delivery_fixer()
    sweep = loop.state.get("gate_sweep") or {}
    for row in sweep.get("results") or ():
        rec = loop._suite_fixer(row) if row["verb"] == "test" else None
        if rec is None or rec.get("sweep") != sweep["run"]:
            continue
        if "as" not in rec:
            loop._fix_sweep_red(sweep["run"], row, rec)
        if row in loop._sweep_reds(sweep) and not phases_for(loop.state, row) \
                and course(loop, sweep, row) == PHASE:
            plan(loop, sweep["run"], [row])
            tell_blocked(loop, sweep["run"], row)
    append(loop)


def route(loop, sweep: dict, reds: list[dict]) -> bool:
    """Every red row of a full run sent its way: True where a red phase was
    appended. A container's kill stops the run first, since no code fixes it,
    then a row red again after its red phase, which is the operator's wherever
    its red is measured now: neither gains from the work the other rows would
    be given meanwhile.

    A red phase goes on record as soon as it is known to be owed: the ones the
    operator's answer funds before any fixer's commit can make another red of
    what they were asked about, and each other row's before the next row's
    fixer starts, whose stop would have the run made again and what was
    measured forgotten. The sections wait for the last row, so that one pass
    of the loop holds the fixes and the phases."""
    state, n = loop.state, sweep["run"]
    for row in reds:
        if row.get("killed"):
            loop._sweep_killed_bail(row)
    again = [row for row in reds if phases_for(state, row)]
    if again:
        if not all(answered(loop, sweep, row) for row in again):
            ask(loop, sweep, again)
        plan(loop, n, again)
    fixed = []
    for row in reds:
        if row in again:
            continue
        way = course(loop, sweep, row)
        if way == PHASE:
            plan(loop, n, [row])
        elif way == NOTED:
            note(loop, sweep, row)
        else:
            fixed.append(Path(row["repo"]).name)
        tell_blocked(loop, n, row)
    state.pop("red_question", None)
    loop._save_state()
    if fixed and isinstance(n, int) and not spent(state, n):
        loop._why_next("check", "The test-fixer committed in "
                       f"{', '.join(dict.fromkeys(fixed))} on full test run {n}'s "
                       "red, so the full test run is made again")
    return append(loop)


def course(loop, sweep: dict, row: dict) -> str:
    """What becomes of a red row of the full run `sweep` that had no red phase
    yet.

    A `lint` and a `build` are a phase's. So is a suite in a shared repo, whose
    tree holds other sessions' commits and edits, which taking a fixer's back
    would take too; but one the driver measured as older than the slice is
    noted there, since no phase of the slice caused it. So is a component's
    whose files another repo holds: a fixer works in the repo of the row, and
    its fix would be in the other. Every other suite goes
    to the test-fixer, one round per suite per run, and where the round leaves
    it red, what it is (`placing`) decides. A fix counts while it is in the
    tree: with the repo's HEAD where the red was found, the commit was taken
    out over a stop, and the full run would be the one on record for ever.

    A red that reproduced and that nobody put anywhere is measured before it
    buys a phase: one older than the slice would keep that phase's gate red
    whatever its writer did. Where that says nothing either, a suite that was
    noted before has one more round of the test-fixer's, on this red."""
    if row["verb"] != "test":
        return PHASE
    n, root = sweep["run"], Path(row["repo"])
    rec = loop._suite_fixer(row)
    if (rec is None or "as" not in rec) and not loop._is_shared(root) \
            and "held" not in row:
        rec = loop._fix_sweep_red(n, row, rec)
    if fixed(loop, sweep, row, rec):
        return FIXED
    rerun = row.get("rerun") or {}
    if placed(row, rec, n) is None and rerun.get("outcome") == "red" \
            and "whole_base" not in rerun:
        loop._place_red_whole(n, row)
    if placed(row, rec, n) is None and rerun.get("outcome") == "red" \
            and rec is not None and rec["sweep"] != n \
            and noted_before(loop.state, row):
        # Noted by what a fixer measured then, and its runner names nothing the
        # driver could hold this red against. Taken for the slice's it buys a
        # phase whose gate it keeps red; taken for the noted one it may hide a
        # new red beside it. So it is measured.
        rec = loop._fix_sweep_red(n, row, None)
        if fixed(loop, sweep, row, rec):
            return FIXED
    if rec is None:
        return NOTED if placed_by_driver(row) == "before_slice" else PHASE
    return PHASE if placing(row, rec, n) == "in_slice" else NOTED


def fixed(loop, sweep: dict, row: dict, rec: dict | None) -> bool:
    """Whether `rec`, the test-fixer's round on this row of `sweep`, left a
    commit that is in the tree. Nobody else's commit is one, whichever repo
    of the run it moved."""
    return (rec is not None and rec.get("as") == "clean"
            and rec["sweep"] == sweep["run"]
            and loop.git("rev-parse", "HEAD", root=Path(row["repo"]))
            != sweep["commits"][row["repo"]])


# -- a noted red -------------------------------------------------------------

def note(loop, sweep: dict, row: dict) -> None:
    """A red the run goes on over, on record in `noted_reds`, one per suite
    and one more for its builds (`full_run_notes`): its close-out entry,
    written once a suite, the run it was last red in, the commit that run was
    made on, where alone the note stands (`noted`), and that run's `logs`,
    which Delivery's gate holds a later red of the suite against
    (`RunLoop._noted_again`)."""
    n, rerun = sweep["run"], row.get("rerun") or {}
    records = loop.state.setdefault("noted_reds", [])
    same = [r for r in records if (r["repo"], r["component"])
            == (row["repo"], row["component"])]
    rec = next((r for r in same if isinstance(r["sweep"], int)
                == isinstance(n, int)), None)
    if rec is None:
        rec = {"repo": row["repo"], "component": row["component"],
               "entry": next((r["entry"] for r in same if r.get("entry")),
                             None)}
        records.append(rec)
    where = placing(row, loop._suite_fixer(row), n)
    rec.update(sweep=n, placed=where, head=sweep["commits"].get(home(row)),
               logs=[log for log in (row.get("log"), rerun.get("log")) if log])
    if not rec.get("entry"):
        rec["entry"] = report_noted(loop, n, row, where)
    loop._save_state()
    loop.log(f"[{'full test run' if isinstance(n, int) else 'delivery'}] "
             f"{suite(row)} test noted: "
             + {"before_slice": "older than the slice",
                "unplaced": "placed nowhere"}[where] + " — "
             + (f"close-out {rec['entry']} asks for its card" if rec["entry"]
                else "no close-out entry written")
             + ("; the run goes on over it" if isinstance(n, int) else ""))


def report_noted(loop, n: int, row: dict, where: str) -> str | None:
    """The close-out entry of a noted red: a defect of the suite, whose labels
    alone would close it, and whose `card:` proposal makes it a card request
    instead (close_out_routes.table_route)."""
    build = "build" in row and not row["component"]
    headline, what = (NOTED_BUILD_PASSED if build and passed_again(row) else
                      NOTED_BUILD if build else
                      NOTED_FLAKY if passed_again(row) else
                      NOTED_OLDER if where == "before_slice" else
                      NOTED_UNPLACED)
    headline = headline.format(suite=suite(row))
    try:
        # A stop can fall between the entry and the note's own record.
        written = find_by_headline(loop.slice_dir, "defect", headline)
    except ReportError:
        written = None      # `_report` says that it cannot be written
    if written:
        return written
    rec = loop._suite_fixer(row)
    evidence, measured = loop._red_facts(row)
    body = [f"{what} It was red in {run_said(n)}, on `{command(row)}`."]
    if measured:
        body.append(f"The driver's measurement: {measured}")
    if rec is not None:
        body.append(fixer_said(rec, n))
    body.append("\n".join(evidence))
    return loop._report(
        "defect", headline, "\n\n".join(body),
        consequence="a build of this repo can go red on it again, and one that "
                    "does holds up the slice that pushed it." if build else
                    "this suite can go red in any run, a phase's gate, a full "
                    "test run or CI, until its tests are fixed."
                    + (" This slice went on past it."
                       if isinstance(n, int) else ""),
        provenance=f"witnessed — {run_said(n)}"
                   + (f", test-fixer r{rec['round']}" if rec else ""),
        proposal=(f"card: find what turned {suite(row)}'s build red, starting "
                  "from its log above" if build else
                  f"card: make {suite(row)}'s tests pass every time, starting "
                  "from the runs and the measurement above"),
        labels=loop._noted_labels(row))


def tell_blocked(loop, n: int | str, row: dict) -> None:
    """The event of a red of full run `n` that its test-fixer was blocked on
    and the suite's second run passed, once the red has its road: the entry it
    was noted in, or its phase, says what is still to be done about it."""
    rec = loop._suite_fixer(row) if row["verb"] == "test" else None
    if not isinstance(n, int) or rec is None or rec["sweep"] != n \
            or (rec["outcome"], rec["as"]) != ("blocked", "issues") \
            or not passed_again(row):
        return
    ids = phases_for(loop.state, row)
    entry = next((r.get("entry") for r in full_run_notes(loop.state)
                  if (r["repo"], r["component"], r["sweep"])
                  == (row["repo"], row["component"], n)), None)
    report_blocked(
        loop, suite(row), run_said(n), [
            f"`{command(row)}` went red in {run_said(n)}, and passed when the "
            "driver ran it again on the same tree.",
            fixer_said(rec, n), "\n".join(loop._red_facts(row)[0])],
        consequence="none of its own: " + (
            phases_said(ids) if ids else f"{entry} asks for the suite's card"
            if entry else "the red is noted, and the run went on over it")
        + ".",
        provenance=f"witnessed — {run_said(n)}, test-fixer r{rec['round']}")


def report_blocked(loop, name: str, run: str, body: list[str],
                   consequence: str, provenance: str, **more) -> None:
    """The event of a test-fixer that answered `blocked` on suite `name`'s red
    in `run`, which the suite then passed (AIWF-335): what blocked it lies
    outside what the slice may change, so the run goes on. Entered once."""
    headline = (f"The test-fixer was blocked on {name}'s red in {run}, which "
                "then passed, and the run went on")
    try:
        # A stop can fall between the entry and what the run does next.
        if find_by_headline(loop.slice_dir, "event", headline):
            return
    except ReportError:
        pass                # `_report` says that it cannot be written
    loop._report("event", headline, "\n\n".join(body),
                 consequence=consequence, provenance=provenance, **more)


def fixer_said(rec: dict, n: int) -> str:
    """The test-fixer's round on a suite, as a report or a phase of run `n`
    tells it: which run's red it had, where that was an earlier one, and
    that a fix of this one is out of the tree (`course`)."""
    had = (f", on {run_said(rec['sweep'])}" if rec["sweep"] != n else
           ", whose commit is no longer in the tree" if rec["as"] == "clean"
           else "")
    return (f"The test-fixer's round (r{rec['round']}{had}) answered "
            f"`{rec['outcome']}`"
            + (f", taken as `{rec['as']}`" if rec["as"] != rec["outcome"]
               else "") + ": "
            + (" ".join(str(rec.get("summary") or "").split())
               or "(no summary)"))


# -- a red phase -------------------------------------------------------------

def title(rec: dict) -> str:
    whose = ("the full test run's red" if isinstance(rec["sweep"], int)
             else f"the red of {rec['sweep']}")
    return f"Resolve {whose} in {rec['target']}"


def plan(loop, n: int, rows: list[dict]) -> None:
    """The red phases for run `n`'s `rows`, on record: one per Target
    (`phase_target`), a row joining the one this run has on record for its
    Target already. Each row's record is what its section is written from
    (`section`), so a run stopped before the plan has the section appends it
    from here on resume. The question a phase answers goes in the same write,
    so that no stop leaves it to fund a second one."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        rec = loop._suite_fixer(row) if row["verb"] == "test" else None
        evidence, measured = loop._red_facts(row)
        groups.setdefault(phase_target(loop, row), []).append({
            "repo": row["repo"], "component": row["component"],
            "verb": row["verb"], "evidence": evidence, "measured": measured,
            "fixer": fixer_said(rec, n) if rec else None,
            "on": same_red.red_on(row), "after": phases_for(loop.state, row)})
    held = loop.state.setdefault("red_phases", {})
    owed = {rec["target"]: rec for rec in held.values()
            if rec["sweep"] == n and not rec["appended"]}
    fresh = [target for target in groups if target not in owed]
    for pid, target in zip(loop._fresh_phase_ids(len(fresh)), fresh,
                           strict=True):
        owed[target] = held[pid] = {"target": target, "sweep": n, "rows": [],
                                    "appended": False}
    for target, facts in groups.items():
        owed[target]["rows"] += facts
    loop.state.pop("red_question", None)
    if not isinstance(n, int):
        loop._save_state()
        return
    ids = ", ".join(f"P{pid}" for pid, rec in held.items()
                    if not rec["appended"])
    loop._why_next("check", f"Follows {ids}, for full test run {n}'s red: "
                   + ", ".join(f"{suite(row)} {row['verb']}"
                               for rec in owed.values() for row in rec["rows"]))


def append(loop) -> bool:
    """Every red phase on record and not yet in the plan, appended and
    committed: True where there was one. A phase another hand added to the
    plan since that record was made may have its number, and would run as the
    red phase: the record takes a fresh one."""
    held = phases(loop.state)
    waiting = {pid: rec for pid, rec in held.items() if not rec["appended"]}
    if waiting:
        in_plan = {p.id: p.title for p in loop._load_plan()}
        for pid, rec in waiting.items():
            if in_plan.get(pid, title(rec)) != title(rec):
                [other] = loop._fresh_phase_ids(1)
                held[other] = held.pop(pid)
    runs = dict.fromkeys(rec["sweep"] for rec in waiting.values())
    return loop._append_phases(
        "red", "the full test run's red" if all(
            isinstance(n, int) for n in runs)
        else "the red of " + " and ".join(map(run_said, runs)), held,
        lambda *args: section(loop, *args))


def section(loop, pid: str, rec: dict, text: str, planned: list) -> str:
    """A red phase's section: its heading, its Target and what a phase there
    carries, and each red command with what its runs left, the driver's
    measurement and the test-fixer's hand-back."""
    head, skills = loop._phase_head(pid, title(rec), rec["target"], text,
                                    planned)
    n = rec["sweep"]
    lines = [*head, "", f"The driver appended this phase for {run_said(n)}: "
             "make what is red below pass, under the red-phase contract of its "
             "dispatch. "
             + (("Every suite runs again" if loop._ran_whole() else
                 "The full test run is made again") + " once it has merged."
                if isinstance(n, int) else
                "Once it has merged it is reviewed, and the slice is gated, "
                "pushed and built again.")]
    for row in rec["rows"]:
        lines += ["", f"`{command(row)}`, run in {row['repo']}, is red:",
                  *row["evidence"]]
        if row["measured"]:
            lines.append(f"- The driver's measurement: {row['measured']}")
        if row["fixer"]:
            lines.append(f"- {row['fixer']}")
        if row["after"]:
            lines.append(
                f"- {phases_said(row['after'])} before this one, and it is "
                f"red again.{beside(loop.state, row, row['after'])} The "
                "operator funded this phase: their words are in this plan's "
                "requirements and rulings.")
    if skills:
        lines += ["", "The slice's phases on this Target name "
                  + ", ".join(f"`{name}`" for name in skills) + "."]
    return "\n".join(lines) + "\n"


def writer_prompt(loop, phase_id: str, rec: dict, target, branch: str,
                  where: str, gate_hint: str, verdict_path: Path) -> str:
    """A red phase's opening writer prompt."""
    full = isinstance(rec["sweep"], int)
    return EXECUTOR_RED_FIX_PROMPT.format(
        red_of="its full test run" if full else rec["sweep"],
        after=RED_FIX_AFTER_RUN.format(
            again=RED_FIX_AGAIN_EVERY if loop._ran_whole()
            else RED_FIX_AGAIN_APPS) if full else RED_FIX_AFTER_DELIVERY,
        phase_id=phase_id, slice_name=loop.slice_name, target=rec["target"],
        plan_path=loop.plan_path, branch=branch, where=where,
        gate_hint=gate_hint, verdict_path=verdict_path,
        pointers=loop._pointers(target, phase_id))


def phases_said(ids: list[str]) -> str:
    return (" and ".join(f"P{pid}" for pid in ids)
            + (" was appended for it" if len(ids) == 1
               else " were appended for it"))


# -- the operator's question -------------------------------------------------

def build_said(row: dict) -> str:
    """The end of what the project's command that followed a red build printed,
    `row` a red of that build: what the stage came to it alone can say, and a
    question on the red holds nothing against it."""
    return ("The end of what the command that followed the build printed:\n\n"
            + project_command.tail(row["log"]))


def goes_on(row: dict, full: bool) -> str:
    """What the slice goes on to over a red the operator accepts, by where it
    was met: the full test run, the build, or the gate before the push."""
    return ("its review and its push" if full else
            "its acceptance" if "build" in row else "its push")


def _reach(row: dict, ruled: str) -> str:
    """What `Go on` accepts beside the red it is asked about: the ruling is on
    the suite, `ruled` as it names that, and holds to the run's end."""
    if row["verb"] != "test":
        return (f"This accepts any red `{row['verb']}` of {suite(row)} for the "
                "rest of the run.")
    tests = f"any red test of {suite(row)}"
    if row["component"]:
        return (f"This accepts {tests} for the rest of the run, one in a later "
                "build too.")
    return ("The build named no test that is red here, so this accepts "
            + tests + ("'s `root`" if ruled == "root" else "")
            + " for the rest of the run.")


class Asked:
    """A red row that the operator is asked about (`ask`), `n` the run it is
    red in: what its ask and the stop's own words say of it."""

    def __init__(self, loop, n: int | str, row: dict):
        self.row, self.run, self.full = row, run_said(n), isinstance(n, int)
        self.name, self.target = f"{suite(row)} {row['verb']}", phase_target(loop, row)
        self.ids = phases_for(loop.state, row)
        self.had = phases_said(self.ids) if self.ids else "The test-fixer took it"
        self.beside = beside(loop.state, row, self.ids)
        self.ruled = loop._row_ruled(row)
        self.again = ("every suite again" if loop._ran_whole()
                      else "the full test run again")
        # red before what the slice wrote last, and green on a second run
        self.older = bool(self.ids and row.get("older"))
        self.passed = bool(row.get("passed")) and not self.older
        self.evidence, self.measured = loop._red_facts(row)
        rec = loop._suite_fixer(row) if row["verb"] == "test" else None
        self.fixer = fixer_said(rec, n) if rec else ""

    def opening(self) -> str:
        """What the ask opens with: how it is red, what was done about it, and
        the recommendation with its ground."""
        cmd = command(self.row)
        if self.older:
            return (f"`{cmd}` went red at the gate before the push and "
                    "passed when the gate ran again on the same tree, and it is "
                    "red on the tree of its last full green too: it is older than "
                    "what the slice wrote since. It comes to you because the suite "
                    f"had its phase: {self.had}. I recommend going on: a further "
                    "phase would look for a fault that no commit since made. The "
                    "close-out report asks for a card on those tests.")
        if self.passed:
            return (f"`{cmd}` went red at the gate before the push and "
                    f"passed when the gate ran again on the same tree. {self.had}, "
                    "and "
                    + ("it is red now and then all the same. I recommend going "
                       "on: that phase found nothing more to change" if self.ids else
                       "was blocked, and places the red in the slice. I recommend "
                       "one phase: a test that the slice made red now and then "
                       "goes on failing for everybody after it")
                    + ".")
        return (f"`{cmd}` fails on the slice's tree. {self.had}, and "
                + (f"{'the run after it' if self.full else self.run} is red on "
                   "it again" if self.ids else "it is not settled")
                + f".{self.beside} I recommend one "
                f"{'further ' if self.ids else ''}phase: going "
                "on sends the slice out with this command red.")

    def ask(self) -> dict:
        """The decision on it."""
        row, ids = self.row, self.ids
        fix = "Fix once more" if ids else "Fix it in a phase"
        return {
            "kind": "decision",
            "headline": f"How the slice goes on with {self.name} "
                        + ("red now and then" if self.older or self.passed else
                           "still red"),
            "body": "\n\n".join(part for part in (
                self.opening(),
                "What the phase did is its done-record in the attached "
                "`plan.md`." if ids else "",
                build_said(row) if "build" in row else "",
                f"What was measured: {self.measured}" if self.measured else "",
                self.fixer,
                f"What the runs left, in the environment, {self.run}:"
                "\n\n" + "\n".join(self.evidence)) if part),
            "options": [
                {"label": fix,
                 "line": f"One {'further ' if ids else ''}phase in `{self.target}` "
                         "for this red, then "
                         + (f"{self.again}." if self.full else
                            "its review, the docs and the delivery again.")
                         + " Red after that asks you again."},
                {"label": "Go on",
                 "line": "The red stands, accepted on your word, and the "
                         f"slice goes on to {goes_on(row, self.full)} with it. "
                         + _reach(row, self.ruled)},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here."}],
            "recommend": "Go on" if self.older or (self.passed and ids) else fix}

    def detail(self) -> str:
        """The stop's own words on it, with the ruling that accepts it."""
        return (f"- {self.name}: {self.had}, and it is "
                + (f"red in {self.run}, on something older than what the slice "
                   "wrote since, and green on a second run" if self.older else
                   f"red in {self.run}, and green on a second run of the same "
                   "tree" if self.passed else
                   f"red again in {self.run}" if self.ids
                   else f"still red in {self.run}")
                + (f".{self.beside}".rstrip(".") if self.beside else "")
                + (f". {self.measured}" if self.measured else "")
                + f" (output: {self.row.get('log')}). `Go on` is the ruling `- accept "
                  f"{self.ruled} {self.row['verb']} — <their words>`")


def ask(loop, sweep: dict, rows: list[dict]) -> None:
    """Stop the run on rows red again after their red phase, or of Delivery's
    gate, which the test-fixer did not settle (exit 4), one ask each. They
    stay on record as `red_question`, with the commits the run was
    made on, so that the resume acts on the answer: a row the plan's rulings
    then accept is red no more, and any other gets one further red phase
    (`answered`). They go on record once every ask is written, and are saved
    with the bail's own record (`RunLoop._bail`): a run that failed or was
    killed before that asked nobody."""
    n = sweep["run"]
    asks, details = [], []
    for row in rows:
        red = Asked(loop, n, row)
        asks.append(red.ask())
        details.append(red.detail())
    again = any(phases_for(loop.state, row) for row in rows)
    said = run_said(n)
    loop.log(f"{'the full test run' if isinstance(n, int) else said} goes to the "
             "operator: "
             + ", ".join(f"{suite(row)} {row['verb']}" for row in rows)
             + (" red again after its red phase" if again
                else " red after the test-fixer's round"))
    loop.state["red_question"] = {
        "sweep": n, "commits": sweep["commits"],
        "rows": [list(same_red.key(row)) for row in rows],
        **({"build": True} if any("build" in row for row in rows) else {})}
    raise Bailout(
        "red_question", question=True, asks=asks,
        details=f"{said[0].upper()}{said[1:]} is red on a command "
                + ("a red phase was appended for" if again
                   else "the test-fixer did not settle") + ":\n"
                + "\n".join(details))
