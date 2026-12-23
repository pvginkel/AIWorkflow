#!/usr/bin/env python3
"""The full test run after a slice's phases, and the road of each red in it.

A red is routed by the driver's own rules, with no session asked
(${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § After the last phase, *A red full
test run*): a suite goes to the test-fixer, whose measurement says whose the
red is; what is the slice's own, and a red no fixer may take, becomes a red
phase, which the driver appends to the plan as it appends a split phase; what
is older than the slice, or nobody could place, is noted on the commit it was
red on, with a close-out entry that asks for its card; and a row red again
after its red phase is the operator's question.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone: run_loop.py runs as `__main__`, and a module
that imports it loads a second copy (loop_errors.py). `row` is a row of the
run's record, state.json's `gate_sweep`, and `rec` the test-fixer's round on
its suite, one of `base_dispatches` (`RunLoop._suite_fixer`). Stdlib only.
"""

from pathlib import Path

from loop_errors import Bailout
from run_prompts import EXECUTOR_RED_FIX_PROMPT, PLACEMENTS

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


def suite(row: dict) -> str:
    """`PilotApp/frontend`."""
    return f"{Path(row['repo']).name}/{row['component']}"


def command(row: dict) -> str:
    return f"kc project {row['verb']} --project {row['component']}"


def key(row: dict) -> tuple[str, str, str]:
    """What makes two red rows of two runs the same row."""
    return row["repo"], row["component"], row["verb"]


def passed_again(row: dict) -> bool:
    """Whether a red `test` row's re-run was green: a flake, by that alone. A
    re-run that came to nothing is no pass."""
    return (row.get("rerun") or {}).get("outcome") == "green"


def placed_by_driver(row: dict) -> str | None:
    """Where the driver's own runs of a red row's failing tests put it, on the
    tree and on the commit before the slice (`RunLoop._place_sweep_red`):
    `in_slice` where one test at least is the slice's, `before_slice` where
    each is older, and None where no such run was made or it does not say."""
    rerun = row.get("rerun") or {}
    if not rerun.get("base"):
        return None
    placed = {t.get("placed") for t in rerun.get("tests") or ()}
    return ("in_slice" if "phase" in placed else
            "before_slice" if placed == {"older"} else None)


def placement(given) -> str | None:
    """A test-fixer's `placed` as one of PLACEMENTS, however it is cased or
    joined (`In-slice`). None for one that is missing or says anything else:
    that red was placed by nobody, which is no `unplaced`."""
    said = given.strip(" `\"'\n\t").lower() if isinstance(given, str) else ""
    said = said.replace("-", "_").replace(" ", "_")
    return said if said in PLACEMENTS else None


def placing(row: dict, rec: dict | None, n: int) -> str:
    """Where a red `test` row of full run `n` belongs (PLACEMENTS). The
    test-fixer's measurement of this very red comes first, then the driver's
    own. What the fixer said of the suite in an earlier run places nothing: it
    measured another red, on another commit. With neither, as after a round
    that named no place, or for a suite red again since its round, a red that
    reproduced is the slice's, so that it is never let out unlooked at, and
    one that passed again is nobody's."""
    said = (rec.get("placed") if rec and rec.get("sweep") == n
            and rec.get("as") != "clean" else None)
    if said in ("in_slice", "before_slice"):
        return said
    own = placed_by_driver(row)
    if own is not None:
        return own
    return said or ("unplaced" if passed_again(row) else "in_slice")


# -- state.json's red_phases, noted_reds and red_question --------------------

def phases(state: dict) -> dict[str, dict]:
    """The red phases on record: {phase id: {target, sweep, rows, appended}}."""
    held = state.get("red_phases")
    return held if isinstance(held, dict) else {}


def phase(state: dict, phase_id: str) -> dict | None:
    """The record of red phase `phase_id`, None for any other phase."""
    return phases(state).get(phase_id)


def phases_for(state: dict, row: dict) -> list[str]:
    """The red phases this row had, in the order they were appended."""
    return [pid for pid, rec in phases(state).items()
            if key(row) in map(key, rec["rows"])]


def spent(state: dict, n: int) -> bool:
    """Whether full run `n` has been acted on by a red phase, so that it goes
    again even where that phase changed nothing."""
    return any(rec["sweep"] == n for rec in phases(state).values())


def noted(state: dict, row: dict, commits: dict | None) -> dict | None:
    """The record of a red noted on the commit this row ran on, or None. A
    later commit in that repo, another suite's fix included, is a tree nobody
    judged it on, so a red there is routed again. So is one a container's kill
    cut short: the note is about the suite's tests."""
    head = (commits or {}).get(row["repo"])
    return next((rec for rec in state.get("noted_reds") or ()
                 if head is not None and rec.get("head") == head
                 and not row.get("killed")
                 and (rec.get("repo"), rec.get("component"))
                 == (row["repo"], row["component"])), None)


def answered(loop, sweep: dict, row: dict) -> bool:
    """Whether the operator was asked about this row on the tree it is red on,
    so that the resume is their answer: one further phase, since `Go on` is a
    ruling and leaves no red. A commit since the question makes it another
    red, the operator's own fix or a phase they added to the plan; but not one
    in a shared repo, where other sessions commit too."""
    asked = loop.state.get("red_question") or {}
    was = asked.get("commits") or {}
    return list(key(row)) in (asked.get("rows") or []) and all(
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
    take it (`[devlock] take_origin`), so that what is run is what goes out."""
    loop.state["run_phase"] = "sweep"
    loop._save_state()
    if append(loop):
        return True         # a stop between a phase's record and its section
    while True:
        if loop._full_run_owed() and loop._origin_before_lease():
            loop._take_test_origin()
        sweep = loop._ensure_gate_sweep()
        reds = loop._sweep_reds(sweep)
        if not reds:
            # What a run made again would have been told: none is.
            loop._take_why("check")
            if loop.state.pop("red_question", None) is not None:
                loop._save_state()
            return False
        if route(loop, sweep, reds):
            return True


def finish_open_round(loop) -> None:
    """A resume's first work: the test-fixer's round a stop left open is
    finished before a phase runs or anything sweeps. The commit it may have
    made moved the head its red was swept on, and a sweep there would replace
    the record that red is in. What the round comes to is routed when the loop
    gets to the full run (`course`)."""
    sweep = loop.state.get("gate_sweep") or {}
    for row in sweep.get("results") or ():
        rec = loop._suite_fixer(row) if row["verb"] == "test" else None
        if rec is not None and "as" not in rec \
                and rec.get("sweep") == sweep["run"]:
            loop._fix_sweep_red(sweep["run"], row, rec)


def route(loop, sweep: dict, reds: list[dict]) -> bool:
    """Every red row of a full run sent its way: True where a red phase was
    appended. A container's kill stops the run first, since no code fixes it,
    then a row red again after its red phase, which is the operator's wherever
    its red is measured now: neither gains from the work the other rows would
    be given meanwhile. The fixers' rounds come before any phase is appended,
    so that one pass of the loop holds the fixes and the phases."""
    state, n = loop.state, sweep["run"]
    for row in reds:
        if row.get("killed"):
            loop._sweep_killed_bail(row)
    again = [row for row in reds if phases_for(state, row)]
    if not all(answered(loop, sweep, row) for row in again):
        ask(loop, sweep, again)
    owed, fixed = [], []
    for row in reds:
        if row in again:
            owed.append(row)
            continue
        way = course(loop, n, row)
        if way == PHASE:
            owed.append(row)
        elif way == NOTED:
            note(loop, sweep, row)
        else:
            fixed.append(Path(row["repo"]).name)
    if owed:
        plan(loop, n, owed)
    state.pop("red_question", None)
    loop._save_state()
    if fixed and not owed:
        loop._why_next("check", "The test-fixer committed in "
                       f"{', '.join(dict.fromkeys(fixed))} on gate sweep {n}'s "
                       "red, so the sweep runs again")
    return append(loop)


def course(loop, n: int, row: dict) -> str:
    """What becomes of a red row of full run `n` that had no red phase yet.

    A `lint` and a `build` are a phase's. So is a suite in a shared repo, whose
    tree holds other sessions' commits and edits, which taking a fixer's back
    would take too; but one the driver measured as older than the slice is
    noted there, since no phase of the slice caused it. Every other suite goes
    to the test-fixer, one round per suite per run, and where the round leaves
    it red, what it is (`placing`) decides."""
    if row["verb"] != "test":
        return PHASE
    rec = loop._suite_fixer(row)
    if (rec is None or "as" not in rec) and not loop._is_shared(
            Path(row["repo"])):
        rec = loop._fix_sweep_red(n, row, rec)
    if rec is None:
        return NOTED if placed_by_driver(row) == "before_slice" else PHASE
    if rec["as"] == "clean" and rec["sweep"] == n:
        return FIXED
    return PHASE if placing(row, rec, n) == "in_slice" else NOTED


# -- a noted red -------------------------------------------------------------

def note(loop, sweep: dict, row: dict) -> None:
    """A red the run goes on over, on record in `noted_reds`, one per suite:
    its close-out entry, written once a suite, the run it was last red in and
    the commit that run was made on, where alone the note stands (`noted`)."""
    n = sweep["run"]
    records = loop.state.setdefault("noted_reds", [])
    rec = next((r for r in records if (r["repo"], r["component"])
                == (row["repo"], row["component"])), None)
    if rec is None:
        rec = {"repo": row["repo"], "component": row["component"]}
        records.append(rec)
    where = placing(row, loop._suite_fixer(row), n)
    rec.update(sweep=n, placed=where, head=sweep["commits"][row["repo"]])
    if not rec.get("entry"):
        rec["entry"] = report_noted(loop, n, row, where)
    loop._save_state()
    loop.log(f"[sweep] {suite(row)} test noted: "
             + {"before_slice": "older than the slice",
                "unplaced": "placed nowhere"}[where] + " — "
             + (f"close-out {rec['entry']} asks for its card" if rec["entry"]
                else "no close-out entry written")
             + "; the run goes on over it")


def report_noted(loop, n: int, row: dict, where: str) -> str | None:
    """The close-out entry of a noted red: a defect of the suite, whose labels
    alone would close it, and whose `card:` proposal makes it a card request
    instead (close_out.table_route)."""
    headline, what = (NOTED_FLAKY if passed_again(row) else
                      NOTED_OLDER if where == "before_slice" else
                      NOTED_UNPLACED)
    rec = loop._suite_fixer(row)
    evidence, measured = loop._red_facts(row)
    body = [f"{what} It was red in full test run r{n}, on `{command(row)}`."]
    if measured:
        body.append(f"The driver's measurement: {measured}")
    if rec is not None:
        body.append(fixer_said(rec, n))
    body.append("\n".join(evidence))
    return loop._report(
        "defect", headline.format(suite=suite(row)), "\n\n".join(body),
        consequence="this suite can go red in any run, a phase's gate, a full "
                    "test run or CI, until its tests are fixed. This slice "
                    "went on past it.",
        provenance=f"witnessed — full test run r{n}"
                   + (f", test-fixer r{rec['round']}" if rec else ""),
        proposal=f"card: make {suite(row)}'s tests pass every time, starting "
                 "from the runs and the measurement above",
        labels=loop._noted_labels(row))


def fixer_said(rec: dict, n: int) -> str:
    """The test-fixer's round on a suite, as a report or a phase of full run
    `n` tells it: which run's red it had, where that was an earlier one."""
    had = (f", on full test run r{rec['sweep']}" if rec["sweep"] != n else "")
    return (f"The test-fixer's round (r{rec['round']}{had}) answered "
            f"`{rec['outcome']}`"
            + (f", taken as `{rec['as']}`" if rec["as"] != rec["outcome"]
               else "") + ": "
            + (" ".join(str(rec.get("summary") or "").split())
               or "(no summary)"))


# -- a red phase -------------------------------------------------------------

def plan(loop, n: int, rows: list[dict]) -> None:
    """The red phases for full run `n`'s `rows`, on record: one per Target
    (`phase_target`). Each row's record is what its section is written from
    (`section`), so a run killed before the plan has the section appends it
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
            "after": phases_for(loop.state, row)})
    held = loop.state.setdefault("red_phases", {})
    for pid, (target, facts) in zip(loop._fresh_phase_ids(len(groups)),
                                    groups.items(), strict=True):
        held[pid] = {"target": target, "sweep": n, "rows": facts,
                     "appended": False}
    loop.state.pop("red_question", None)
    ids = ", ".join(f"P{pid}" for pid, rec in held.items()
                    if not rec["appended"])
    loop._why_next("check", f"Follows {ids}, for gate sweep {n}'s red: "
                   + ", ".join(f"{suite(row)} {row['verb']}" for row in rows))


def append(loop) -> bool:
    """Every red phase on record and not yet in the plan, appended and
    committed: True where there was one."""
    return loop._append_phases("red", "the full test run's red",
                               phases(loop.state),
                               lambda *args: section(loop, *args))


def section(loop, pid: str, rec: dict, text: str, planned: list) -> str:
    """A red phase's section: its heading, its Target and what a phase there
    carries, and each red command with what its runs left, the driver's
    measurement and the test-fixer's hand-back."""
    head, skills = loop._phase_head(
        pid, f"Resolve the full test run's red in {rec['target']}",
        rec["target"], text, planned)
    lines = [*head, "", "The driver appended this phase for full test run "
             f"r{rec['sweep']}: make what is red below pass, under the "
             "red-phase contract of its dispatch. Every suite runs again once "
             "it has merged."]
    for row in rec["rows"]:
        lines += ["", f"`{command(row)}`, run in {row['repo']}, is red:",
                  *row["evidence"]]
        if row["measured"]:
            lines.append(f"- The driver's measurement: {row['measured']}")
        if row["fixer"]:
            lines.append(f"- {row['fixer']}")
        if row["after"]:
            lines.append(
                f"- {_phases_said(row['after'])} before this one, and it is "
                "red again. The operator funded this phase: their words are "
                "in this plan's requirements and rulings.")
    if skills:
        lines += ["", "The slice's phases on this Target name "
                  + ", ".join(f"`{name}`" for name in skills) + "."]
    return "\n".join(lines) + "\n"


def writer_prompt(loop, phase_id: str, rec: dict, target, branch: str,
                  where: str, gate_hint: str, verdict_path: Path) -> str:
    """A red phase's opening writer prompt."""
    return EXECUTOR_RED_FIX_PROMPT.format(
        phase_id=phase_id, slice_name=loop.slice_name, target=rec["target"],
        plan_path=loop.plan_path, branch=branch, where=where,
        gate_hint=gate_hint, verdict_path=verdict_path,
        pointers=loop._pointers(target, phase_id))


def _phases_said(ids: list[str]) -> str:
    return (" and ".join(f"P{pid}" for pid in ids)
            + (" was appended for it" if len(ids) == 1
               else " were appended for it"))


# -- the operator's question -------------------------------------------------

def ask(loop, sweep: dict, rows: list[dict]) -> None:
    """Stop the run on rows red again after their red phase (exit 4), one ask
    each. They stay on record as `red_question`, with the commits the run was
    made on, so that the resume acts on the answer: a row the plan's rulings
    then accept is red no more, and any other gets one further red phase
    (`answered`). The record is saved with the bail's own (`RunLoop._bail`): a
    run killed before that asked nobody."""
    n = sweep["run"]
    loop.state["red_question"] = {"sweep": n, "commits": sweep["commits"],
                                  "rows": [list(key(row)) for row in rows]}
    asks, details = [], []
    for row in rows:
        name, target = f"{suite(row)} {row['verb']}", phase_target(loop, row)
        had = _phases_said(phases_for(loop.state, row))
        evidence, measured = loop._red_facts(row)
        rec = loop._suite_fixer(row) if row["verb"] == "test" else None
        asks.append({
            "kind": "decision",
            "headline": f"How the slice goes on with {name} still red",
            "body": "\n\n".join(part for part in (
                f"`{command(row)}` fails on the slice's tree. {had}, and the "
                "run after it is red on it again. I recommend one further "
                "phase: going on sends the slice out with this command red.",
                "What the phase did is its done-record in the attached "
                "`plan.md`.",
                f"What was measured: {measured}" if measured else "",
                fixer_said(rec, n) if rec else "",
                f"What the runs left, in the environment, full test run r{n}:"
                "\n\n" + "\n".join(evidence)) if part),
            "options": [
                {"label": "Fix once more",
                 "line": f"One further phase in `{target}` for this red, then "
                         "every suite again. Red after that asks you again."},
                {"label": "Go on",
                 "line": "The red stands, accepted on your word, and the "
                         "slice goes on to its review and its push with it."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here."}],
            "recommend": "Fix once more"})
        details.append(
            f"- {name}: {had}, and it is red again in full test run r{n}"
            + (f". {measured}" if measured else "")
            + f" (output: {row.get('log')}). `Go on` is the ruling `- accept "
              f"{loop._row_ruled(row)} {row['verb']} — <their words>`")
    loop.log("the full test run goes to the operator: "
             + ", ".join(f"{suite(row)} {row['verb']}" for row in rows)
             + " red again after its red phase")
    raise Bailout(
        "red_question", question=True, asks=asks,
        details=f"Full test run r{n} is red on a command a red phase was "
                "appended for:\n" + "\n".join(details))
