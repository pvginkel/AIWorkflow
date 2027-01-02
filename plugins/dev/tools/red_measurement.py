#!/usr/bin/env python3
"""A red as the driver measured it: where its failing tests belong, the mark of a red row of
the full test run, and the words a dispatch says the measurement in. Stdlib only.
"""

from collections.abc import Sequence
from pathlib import Path

from failed_tests import (
    BASE_OUTCOME_LABELS,
    CHANGED_FILES_ENV,
    NAMED_TESTS_ENV,
    RERUN_TESTS_CAP,
    RERUN_TESTS_ENV,
)
from gate_commands import GATE_OUTCOME_LABELS, _ticked, is_test_cmd
from run_prompts import GATE_COPIED_LINE, GATE_RESUMED_LINE, RERUN_LIST_LINE
from sweep_prompts import SWEEP_MEASURED, SWEEP_MEASUREMENT_LINE, SWEEP_NOT_PLACED, SWEEP_SUITE_ONLY

# A red sweep `test` row's mark from its one re-run, by the re-run's outcome:
# in the dispatch label as `RED (<mark>)` and — in the short form where one
# exists — in the sweep's history summary and announce line. Whatever the
# mark, the row is red. A re-run of the row's failing tests alone says so
# behind it (`rerun_mark`).
RERUN_MARKS = {"red": "reproduced",
               "green": "flaky: passed on re-run",
               "nothing_ran": "re-run ran nothing",
               "unrunnable": "re-run unrunnable: tool missing",
               "timeout": "re-run timed out"}
RERUN_SHORT_MARKS = {"green": "flaky"}
# The mark of a whole re-run red after the row's failing tests passed alone:
# reproduced, and in the suite only.
RERUN_SUITE_MARK = "reproduced in the whole suite"

# Where the failing tests of a red sweep row belong (`placed_test`), as its
# mark counts them: by their runs alone on the swept tree and on the commit
# before the slice. `phase` is the slice's work, no one phase's.
SWEEP_PLACED_MARKS = {"phase": "the slice's",
                      "suite_only": "red only in the whole suite",
                      "older": "older than the slice"}

# The labels of the driver's close-out entry for a red of a suite's own, one
# the full test run noted (`red_run.note`) or a phase gate measured as older
# than its phase (`_report_older_red`), `repo` added per entry: a defect of
# the suite,
# red at random on an ordinary condition and loud when it is, its fix not
# known. The fix table closes that (row 10, loud), and the entry's `card:`
# proposal makes it a card request instead (close_out_routes._card_proposed).
FLAKE_LABELS = {"trigger": "ordinary-condition", "impact": "degraded",
                "signal": "loud", "fix": "unknown", "area": "plain"}


def suite_runs(rerun: dict) -> list[dict] | None:
    """The tests a red sweep row's two runs of the whole suite listed as red,
    each with the `runs` it was red in: `both`, the `first` alone, or the
    re-run alone, `new`. None where either list is missing, and where the
    re-run passed and listed none: its mark says that."""
    first = ([t["test"] for t in rerun.get("tests") or ()]
             or rerun.get("first"))
    again = rerun.get("reds")
    if first is None or again is None \
            or (not again and rerun.get("outcome") == "green"):
        return None
    return ([{"test": test, "runs": "both" if test in again else "first"}
             for test in first]
            + [{"test": test, "runs": "new"} for test in again
               if test not in first])


def rerun_mark(row: dict, short: bool = False) -> str | None:
    """A sweep row's re-run mark, None for a row with no `rerun` — lint and
    build, a row that was not red, one recorded before red rows re-ran.
    Where the row's failing tests ran alone, it says so: how many of them
    went red again and, but in the short form, how many belong where, once a
    run on the commit before the slice placed them. Where none went red
    again, the mark is that of the whole suite's re-run after it (`alone`).
    A re-run of the whole suite says how many of the first run's tests it
    listed again and how many others, where both listed theirs
    (`suite_runs`)."""
    rerun = row.get("rerun")
    if not rerun:
        return None
    outcome = rerun.get("outcome")
    mark = RERUN_MARKS.get(outcome, f"re-run {outcome}")
    if short:
        mark = RERUN_SHORT_MARKS.get(outcome, mark)
    tests = rerun.get("tests")
    if not short:
        if rerun.get("alone") and outcome == "red":
            mark = RERUN_SUITE_MARK
        both, first, new = (sum(t["runs"] == run
                                for t in suite_runs(rerun) or ())
                            for run in ("both", "first", "new"))
        if both or first:
            mark += f", {both} of {both + first} tests red again"
        if new:
            mark += f", {new} new"
    if not tests:
        return mark
    red = sum(t["tree"] == "red" for t in tests)
    if short:
        return f"{mark}, {red} of {len(tests)} failing tests alone"
    if rerun.get("alone"):
        return f"{mark}; the failing tests alone: 0 of {len(tests)} red again"
    placed = [f"{n} {said}" for where, said in SWEEP_PLACED_MARKS.items()
              if (n := sum(t.get("placed") == where for t in tests))]
    return (f"{mark}, the failing tests alone: {red} of {len(tests)} red "
            "again" + (f"; {', '.join(placed)}" if placed else ""))


# How a measurement sentence says a red command fared on the merge base, by
# its outcome there (`measurement_sentence`); `{sha}` is the base, shortened.
BASE_OUTCOME_PHRASES = {
    "green": "green on the merge base {sha}",
    "red": "red on the merge base {sha} too",
    "nothing_ran": "ran nothing on the merge base {sha}",
    "unread": ("red on the merge base {sha} too, and nothing there or here "
               "names a test that went red"),
    "other_red": ("went red on the merge base {sha} on other tests, not on "
                  "every one that went red here"),
    "no_test_ran": ("went red on the merge base {sha} without a sign that it "
                    "ran a test"),
    "not_run": "could not be run on the merge base {sha}",
    "unrunnable": "could not run on the merge base {sha}, a tool missing",
    "timeout": "timed out on the merge base {sha}",
    "oom_killed": ("was cut short on the merge base {sha} by a service "
                   "killed for memory or a tool container lost"),
}


def measurement_sentence(cmd: str, regate: str | None, base: str | None,
                         base_sha: str) -> str:
    """One red command of a phase gate as the driver measured it: how many
    of its two runs on the tree — the gate and its re-gate — went red, how
    it fared on the merge base (`base`, None for a check that has no run
    there: the spec check, the migration check), and whose red that makes
    it. Red on the base as well is older than the phase; where nothing tells
    the two reds apart it is taken as older only once the re-gate passed it.
    Green there, or red on other tests, is the phase's, a red the re-gate
    passed included — a red that passes once more is no measurement."""
    runs = 2 if regate == "red" else 1
    tree = (f"`{cmd}` went red in {runs} of 2 runs on the tree (the gate and "
            "its re-gate)")
    if base is None:
        return (f"{tree}, and has no run on the merge base: what it checks is "
                "the phase's diff, so its red is the phase's.")
    said = BASE_OUTCOME_PHRASES.get(
        base, f"came to {base} on the merge base {{sha}}").format(
            sha=base_sha[:12])
    if base == "red":
        return (f"{tree} and {said}: older than the phase by this "
                "measurement.")
    if base == "unread":
        return (f"{tree} and {said}: "
                + ("taken as older than the phase." if runs == 1 else
                   "nothing here says whether it is older than the phase."))
    if base == "green" and runs == 2:
        return (f"{tree} and {said}: the phase's red. A test the phase added "
                "has no run on the base to compare, and is the phase's by "
                "that alone.")
    if base == "green":
        return (f"{tree} and {said}: the phase's red until a measurement of "
                "the failing tests alone shows otherwise.")
    if base == "other_red":
        return f"{tree} and {said}: the phase's red."
    return f"{tree} and {said}: the phase's red, with no base run to weigh it."


# Where the runs of a failing test alone, on the phase's tree and on the merge
# base, place its red, and how the measurement's sentence says it
# (`rerun_sentence`). A command is placed where the first of these that any of
# its tests has is (`placed_command`): one red of the phase's makes the
# command the phase's, and it is older than the phase only where every test
# is.
RERUN_PLACED_PHRASES = {
    "phase": ("{tests} red on the tree and green on the merge base: the "
              "phase's red (a test the phase added has no run on the base to "
              "compare, and is the phase's by that alone)"),
    "suite_only": ("{tests} red in neither: red only in the whole suite, "
                   "which a pass alone does not make green"),
    "older": ("{tests} red on the merge base: older than the phase by this "
              "measurement"),
}


def placed_test(on_tree: bool, on_base: bool) -> str:
    """Where a failing test's red belongs, by whether it went red run alone
    on the tree and on the merge base."""
    return "older" if on_base else "phase" if on_tree else "suite_only"


def placed_command(tests: list[dict]) -> str:
    """Where a command's red belongs, by its tests' placements."""
    placed = {t["placed"] for t in tests}
    return next(p for p in RERUN_PLACED_PHRASES if p in placed)


def _ticked_some(names: Sequence[str]) -> str:
    """Tests as a dispatch names them (`_ticked`), the first RERUN_TESTS_CAP
    where there are more: a suite broken wholesale is not listed whole, and
    its file has the rest."""
    more = len(names) - RERUN_TESTS_CAP
    return (_ticked(names[:RERUN_TESTS_CAP])
            + (f" and {more} more" if more > 0 else ""))


def tests_by(tests: list[dict], phrases: dict[str, str],
             key: str = "placed") -> str:
    """A measurement's `tests`, each under its `key`'s phrase of `phrases`, in
    their order."""
    return "; ".join(phrase.format(tests=_ticked_some(names))
                     for value, phrase in phrases.items()
                     if (names := [t["test"] for t in tests
                                   if t[key] == value]))


def rerun_sentence(cmd: str, rerun: dict, regate: str | None,
                   base_sha: str) -> str:
    """One red command as the driver measured it on its failing tests alone
    (`rerun`, the measurement's record of it): each test under where its red
    belongs, and how the whole command fared where it ran again after
    (`regate`)."""
    tests = rerun["tests"]
    said = (f"`{cmd}` went red on the gate on {len(tests)} "
            f"{'test' if len(tests) == 1 else 'tests'}, which the driver ran "
            f"again alone on the tree and on the merge base {base_sha[:12]}: "
            f"{tests_by(tests, RERUN_PLACED_PHRASES)}.")
    if regate:
        said += (" The whole command then ran on the tree again and came to "
                 f"{GATE_OUTCOME_LABELS.get(regate, regate)}.")
    return said


# The same for a red suite of the full test run, whose failing tests ran
# alone on the swept tree and on the commit before the slice
# (`RunLoop._place_sweep_red`), which the words around name.
SWEEP_PLACED_PHRASES = {
    "phase": ("{tests} red on the tree and green on that commit: the slice's "
              "red (a test the slice added has no run there to compare, and "
              "is the slice's by that alone)"),
    "suite_only": ("{tests} red in neither: red only in the whole suite, "
                   "which a pass alone does not make green"),
    "older": ("{tests} red on that commit: older than the slice by this "
              "measurement"),
}

# And where no run on that commit placed them: by their run on the tree.
SWEEP_ALONE_PHRASES = {"red": "{tests} red again",
                       "green": "{tests} green alone"}

# And by the row's two runs of the whole suite (`suite_runs`).
SWEEP_RUNS_PHRASES = {"both": "{tests} red in both whole runs",
                      "first": "{tests} red in the first only",
                      "new": "{tests} red in the re-run only"}


# And by the whole suite's run on the commit before the slice
# (`RunLoop._place_red_whole`): whose red that makes it, by its outcome there.
SWEEP_WHOLE_SAID = {"red": ": older than the slice by this measurement",
                    "unread": ": nothing says whether it is this red, or "
                              "older than the slice",
                    "other_red": ": the slice's red",
                    "green": ": the slice's red"}


def sweep_tests_said(rerun: dict) -> str:
    """A red sweep row's failing tests by what their runs alone came to:
    where each red belongs, or, where nothing placed them, which of them went
    red again on the tree."""
    if rerun.get("base"):
        return tests_by(rerun["tests"], SWEEP_PLACED_PHRASES)
    return tests_by(rerun["tests"], SWEEP_ALONE_PHRASES, "tree")


def sweep_measurement(cmd: str, row: dict) -> str:
    """What the driver's own runs say of a red sweep `row` of `cmd`: its failing
    tests alone, where a list of them ran, which tests the whole suite's
    re-run listed, where one ran and both whole runs listed theirs
    (`suite_runs`), and what the whole suite came to on the commit before the
    slice, where it ran there. Empty where there is none of them."""
    rerun = row.get("rerun") or {}
    tests, base = rerun.get("tests"), rerun.get("base")
    alone, runs = rerun.get("alone"), suite_runs(rerun)
    whole = rerun.get("whole_base")
    if not tests and not runs and not whole:
        return ""
    if tests or runs:
        n = len(tests or [t for t in runs if t["runs"] != "new"])
        said = (f"`{cmd}` went red in the "
                + ("build " if "build" in row else "full test run ")) + (
            f"on {n} {'test' if n == 1 else 'tests'}" if n
            else "and listed none")
    else:
        said = (f"`{cmd}` went red in the full test run, and again when the "
                "driver ran it whole on the same tree")
    if tests:
        said += (", which the driver ran again alone on the same tree"
                 + (f" and on {base['sha'][:12]}, the commit before the slice"
                    if base else "") + f": {sweep_tests_said(rerun)}")
    said += "."
    if alone or runs:
        outcome = rerun.get("outcome")
        said += (f" The whole suite then ran again: "
                 f"{BASE_OUTCOME_LABELS.get(outcome, outcome)}"
                 + (f", {tests_by(runs, SWEEP_RUNS_PHRASES, 'runs')}" if runs
                    else "") + ".")
    if whole:
        outcome = whole["outcome"]
        said += (f" The whole suite on {whole['sha'][:12]}, the commit before "
                 "the slice, came to: "
                 f"{BASE_OUTCOME_LABELS.get(outcome, outcome)}"
                 + SWEEP_WHOLE_SAID.get(outcome, "") + ".")
    return said


def sweep_measurement_line(cmd: str, row: dict) -> str:
    """What the test-fixer on a red sweep `row` of `cmd` is told of the
    driver's own runs of it (SWEEP_MEASUREMENT_LINE): `sweep_measurement`, and
    what is left for it to measure. Empty where those runs say nothing. A test
    is said to pass alone and fail in the suite only where it was red in both
    whole runs."""
    said = sweep_measurement(cmd, row)
    if not said:
        return ""
    rerun = row.get("rerun") or {}
    alone, runs = rerun.get("alone"), suite_runs(rerun)
    suite = [t["test"] for t in runs or () if alone and t["runs"] == "both"]
    rest = [t["test"] for t in runs or () if t["test"] not in suite]
    if rerun.get("base"):
        said += " " + SWEEP_MEASURED
    elif suite:
        said += " " + SWEEP_SUITE_ONLY.format(tests=_ticked_some(suite))
        if rest:
            said += " " + SWEEP_NOT_PLACED.format(tests=_ticked_some(rest))
    else:
        said += " " + SWEEP_NOT_PLACED.format(tests="them")
    return SWEEP_MEASUREMENT_LINE.format(text=said)


def rerun_list_line(lists: dict[str, str], cwd: Path) -> str:
    """How a test-fixer runs a list of tests itself (RERUN_LIST_LINE), by the
    commands the driver ran a list of on the tree, run from `cwd`, each with
    that list's file (`lists`); empty where it ran none that measured, which
    is no proof that the project takes RERUN_TESTS_ENV."""
    if not lists:
        return ""
    one = len(lists) == 1
    return RERUN_LIST_LINE.format(
        runs=" and ".join(f"`{RERUN_TESTS_ENV}=<file> {cmd}`"
                          for cmd in lists),
        verb="runs" if one else "each run", cwd=cwd,
        lists="; ".join(path if one else f"{path} for `{cmd}`"
                        for cmd, path in lists.items()))


def measurement_sentences(red: list[str], regate: dict, base: dict,
                          base_sha: str,
                          reruns: dict | None = None) -> list[str]:
    """A red gate's measurement, a sentence or two per red command: on its
    failing tests alone where `reruns` has it (`rerun_sentence`), else by
    full runs (`measurement_sentence`)."""
    reruns = reruns or {}
    return [rerun_sentence(cmd, reruns[cmd], regate.get(cmd), base_sha)
            if cmd in reruns else
            measurement_sentence(cmd, regate.get(cmd), base.get(cmd), base_sha)
            for cmd in red]


def measurement_text(red: list[str], regate: dict, base: dict,
                     base_sha: str, logs: dict,
                     reruns: dict | None = None,
                     selection: dict | None = None) -> str:
    """A red gate's measurement as the test-fixer and the executor's fix
    round read it: `measurement_sentences`, then what a whole run is where
    the gate ran a `selection`, then where each run's output is."""
    sentences = measurement_sentences(red, regate, base, base_sha, reruns)
    if selection and any(is_test_cmd(c.split()) for c in red):
        sentences.append(
            "The gate runs a selection of the project's tests: what its "
            f"test command runs with {CHANGED_FILES_ENV}="
            f"{selection['changed']} and {NAMED_TESTS_ENV}="
            f"{selection['named']}. \"Whole\", above, is that selection, "
            "not every test.")
    where = [f"{whose} in {logs[key]}" for key, whose in (
        ("gate", "the gate's"),
        ("rerun_tree", "the failing tests' alone on the tree"),
        ("rerun_base", "theirs on the merge base"),
        ("regate", "the re-gate's"),
        ("base", "the merge base's")) if logs.get(key)]
    if where:
        sentences.append(f"Their output: {', '.join(where)}.")
    return " ".join(sentences)


def measurement_told(m: dict) -> str:
    """The measurement `m` of a phase gate's red as either gate-fix dispatch
    says it: its `text`, and where the gate of a resume has passed on the tree
    it measured, that too."""
    resumed = m["logs"].get("resumed")
    return m["text"] + (GATE_RESUMED_LINE.format(log=resumed) if resumed
                        else "")


def placed_older(m: dict) -> bool:
    """Whether the measurement `m` of a phase gate's red places every red
    command before the phase, whatever the re-gate came to: on its failing
    tests alone, or by a whole run on the base that is red on the same tests.
    An `unread` red there is none: only a green re-gate has it taken as
    older."""
    return all((m["reruns"].get(cmd) or {}).get("placed") == "older"
               or m["base"].get(cmd) == "red" for cmd in m["red"])


# Where the runs of a failing test alone, on the tree and on the tree its suite
# last went green whole on, place the red of a gate after the full test run
# (`_measure_doc_red`), as
# RERUN_PLACED_PHRASES places a phase gate's.
DOC_PLACED_PHRASES = {
    "phase": ("{tests} red on the tree and green there: the red of the "
              "commits since (a test they added has no run there to compare, "
              "and is theirs by that alone)"),
    "suite_only": ("{tests} red in neither: red only beside the gate's other "
                   "tests, which a pass alone does not make green"),
    "older": "{tests} red there too: older than those commits",
}


def doc_measurement_text(m: dict, selection: dict) -> str:
    """The measurement `m` (`_measure_doc_red`) of a red gate after the full
    test run as its fix round reads it: the red command's failing tests by
    where each belongs, or its two runs over the gate's `selection` where they
    could not be measured alone, then how to run either again, and where the
    output is."""
    cmd, tests, logs = m["red"], m["tests"], m["logs"]
    there = (f"on {m['base_sha'][:12]}, the tree of its last full green "
             f"({m['since']})")
    if tests:
        said = [f"`{cmd}` went red on {len(tests)} "
                f"{'test' if len(tests) == 1 else 'tests'}, which the driver "
                f"ran again alone on the tree and {there}: "
                f"{tests_by(tests, DOC_PLACED_PHRASES)}."]
    else:
        base = m["base"]
        said = [f"The driver ran `{cmd}` again, over the same selection: "
                f"{BASE_OUTCOME_LABELS.get(m['regate'], m['regate'])} on the "
                f"tree, {BASE_OUTCOME_LABELS.get(base, base)} {there}. "
                + {"red": "The red is older than the commits since.",
                   "unread": "Nothing tells the two reds apart: taken as "
                             "older than the commits since.",
                   "other_red": "The red is the commits' since.",
                   "green": "The red is the commits' since."}.get(
                       base, "Nothing there weighs it: take it as the "
                             "commits' since.")]
    if m["regate"]:
        said.append("The gate ran again and came to "
                    f"{'GREEN' if m['passed'] else 'RED'}.")
    said.append("Its test command runs a selection of the project's tests, "
                f"with {CHANGED_FILES_ENV}={selection['changed']} and "
                f"{NAMED_TESTS_ENV}={selection['named']} set.")
    if m["list"]:
        said.append(f"With {RERUN_TESTS_ENV}={m['list']} set in place of "
                    "those two, it runs the failing tests alone.")
    if m["copied"]:
        said.append(GATE_COPIED_LINE.format(paths=", ".join(m["copied"])))
    where = [f"{whose} in {logs[key]}" for key, whose in (
        ("gate", "the gate's"),
        ("rerun_tree", "the failing tests' alone on the tree"),
        ("rerun_base", "theirs on the last green tree"),
        ("regate", "the gate's second run"),
        ("base", "the selection's on the last green tree"))
        if logs.get(key)]
    said.append(f"Their output: {', '.join(where)}.")
    return " ".join(said)
