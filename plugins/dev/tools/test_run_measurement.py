"""Tests for run_measurement.py: a red gate measured on its failing tests alone, or by full
runs.
"""

import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import gate_output  # noqa: E402
import red_measurement  # noqa: E402
from run_prompts import GATE_COPIED_LINE  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import (  # noqa: E402  # noqa: E402
    APP_TEST,
    CEXEC_MISSING,
    GOLDEN_EXIT,
    TREE,
    KcExitLoop,
    base_tree,
    fixer_prompt,
    fixer_rows,
    gate_fix_prompts,
    gate_rows,
    outputs_of,
    root_components,
    spec_gate_run,
    split_components,
    suite_writes,
    touched_gate_run,
    tree_is,
)
from testkit_loop import TAIL, V, run_to_exit  # noqa: E402
from testkit_measured import (  # noqa: E402
    FIXED,
    ListingLoop,
    PrintingLoop,  # noqa: E402
    listing_run,
    measurement,
    one_suite,
)
from testkit_phase import spec_check_cmd  # noqa: E402
from testkit_script import FIXER_FIXES, FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    T_SORT,
    component_argv,
    entries_in_full,
    flat,
    kc_said,  # noqa: E402
    lint_argv,
    load_state,
    make_slice,
    records_in,
    the_one_entry,
)


def test_the_re_gate_runs_the_red_commands_alone():
    """The measurement's re-gate takes every command the red gate ran green,
    or ran nothing, on the same tree — kc's from `gate_greens` — and runs
    the red ones; the base runs those alone too."""
    frontend, backend = component_argv("frontend"), component_argv("backend")
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [0, 1, 1], ["frontend/src/App.tsx", "backend/app/api.py"])
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order][:5] == [
            frontend, lint_argv("frontend"), backend, lint_argv("backend"),
            backend]
        assert r.base_runs == [(backend, base_tree(r))]
        regate = gate_rows(slice_dir)[1]
        assert regate["reused"] == {
            " ".join(frontend): "P1 gate r1",
            " ".join(lint_argv("frontend")): "P1 gate r1",
            " ".join(lint_argv("backend")): "P1 gate r1"}
        assert "— the re-gate of P1 gate r1's red" \
            in (slice_dir / "log.txt").read_text()
    # the spec check, which gate_greens never records, stands from the red
    # gate on the same tree; the repo's own red runs again
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, work, r, code = spec_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [0, 1, 1], manifest=True)
        assert code == 0 and not r.script
        ran = [argv for argv, _, _ in r.phase_gate_runs]
        assert ran[:3] == [spec_check_cmd(work).split(), ["kc", "project",
                                                          "test"]] \
            + [["kc", "project", "test"]]
        assert r.base_runs == [(["kc", "project", "test"],
                                base_tree(r, "specs"))]
        assert gate_rows(slice_dir)[1]["reused"][spec_check_cmd(work)] \
            == "P1 gate r1"


# -- a red measured on its failing tests alone (AIWF-314) --------------------
#
# Two more full runs measured every red, 16 to 25 minutes each in PilotApp,
# most of them over one flaky test, and in 5 of 36 the re-run went red on
# another test than the gate's. A project whose test command reads two
# variables lists the tests that went red and runs a list alone; the driver
# then measures on those tests, and by full runs wherever it cannot.

def placements(m, cmd=APP_TEST):
    return [(t["test"], t["tree"], t["base"], t["placed"])
            for t in m["reruns"][cmd]["tests"]]


def test_a_red_gate_is_measured_on_its_failing_tests_alone():
    """The suite runs whole at the gate and at the gate after the fix, never
    for the measurement: the failing test runs alone on the tree and on the
    merge base, red on the tree alone is the phase's, and the fixer is told
    which test and where it was placed."""
    greens = []
    fixes = ("test-fixer", FIXER_FIXES[1], lambda loop: (
        greens.extend(loop.state.get("gate_greens") or ()),
        FIXER_FIXES[2](loop)))
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], fixes, V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_SORT])], tree=[(1, [T_SORT])]))
        assert code == 0 and not r.script
        assert r.test_runs == [(PROJECT, "gate", None),
                               (PROJECT, "tree", [T_SORT]),
                               (PROJECT, "base", [T_SORT]),
                               (PROJECT, "gate", None)]
        assert [h["outcome"] for h in gate_rows(slice_dir)] == ["red", "green"]
        assert "test" not in [g["verb"] for g in greens]
        outputs = outputs_of(r)
        m = measurement(slice_dir)
        assert m["red"] == [APP_TEST] and m["older"] is False
        assert m["full_runs"] == m["regate"] == m["base"] == {}
        assert m["reruns"] == {APP_TEST: {"placed": "phase", "tests": [
            {"test": T_SORT, "tree": "red", "base": "green",
             "placed": "phase"}]}}
        tree_log = outputs / "measure_r1_rerun_tree.log"
        base_log = outputs / "measure_r1_rerun_base.log"
        assert m["logs"] == {"gate": str(outputs / "gate_r1.log"),
                             "regate": None, "base": None,
                             "rerun_tree": str(tree_log),
                             "rerun_base": str(base_log)}
        assert f"{APP_TEST} (tree): exit 1\n" in tree_log.read_text()
        assert f"{APP_TEST} (base): exit 0\n" in base_log.read_text()
        assert not (outputs / "measure_r1_base.log").exists()
        # the base's run in its worktree, set up and removed after
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert r.base_setups == [(["kc", "project", "setup"], base_tree(r))]
        assert not base_tree(r).exists() and not r.fake_git.worktrees
        # each run lists beside its own log, and is given the gate's list
        tests = [env for argv, env in r.envs
                 if argv == component_argv(PROJECT) and env]
        given = str(outputs / f"gate_r1_{PROJECT}_failed-tests.txt")
        assert tests == [
            {"DEV_FAILED_TESTS": given},
            {"DEV_FAILED_TESTS": str(
                outputs / f"measure_r1_rerun_tree_{PROJECT}_failed-tests.txt"),
             "DEV_RERUN_TESTS": given},
            {"DEV_FAILED_TESTS": str(
                outputs / f"measure_r1_rerun_base_{PROJECT}_failed-tests.txt"),
             "DEV_RERUN_TESTS": given},
            {"DEV_FAILED_TESTS": str(
                outputs / f"gate_r2_{PROJECT}_failed-tests.txt")}]
        said = (f"`{APP_TEST}` went red on the gate on 1 test, which the "
                "driver ran again alone on the tree and on the merge base "
                f"base123: `{T_SORT}` red on the tree and green on the merge "
                "base: the phase's red (a test the phase added has no run on "
                "the base to compare, and is the phase's by that alone).")
        assert m["text"] == (
            f"{said} Their output: the gate's in {outputs / 'gate_r1.log'}, "
            f"the failing tests' alone on the tree in {tree_log}, theirs on "
            f"the merge base in {base_log}.")
        assert f"- The driver's measurement: {m['text']}\n" in fixer_prompt(r)
        log = (slice_dir / "log.txt").read_text()
        assert f"[P1] measured: {said}\n" in log
        assert "measured by full runs" not in log
        # both runs in the run records, the base's with its commit
        gates = rec.of(slice_dir) / "gates"
        assert sorted(p.name for p in gates.iterdir()) == [
            "P1_gate_1.json", "P1_gate_2.json", "P1_rerun-base_1.json",
            "P1_rerun-tree_1.json"]
        kept = json.loads((gates / "P1_rerun-tree_1.json").read_text())
        assert (kept["outcomes"], kept["round"], kept["log"]) == (
            {APP_TEST: "red"}, 1, str(tree_log)) and "base_sha" not in kept
        kept = json.loads((gates / "P1_rerun-base_1.json").read_text())
        assert (kept["outcomes"], kept["base_sha"]) == (
            {APP_TEST: "green"}, "base123")


def test_a_red_in_neither_run_alone_goes_to_the_fixer_and_is_no_green():
    """Red only in the whole suite: the fixer takes it, and the green the
    tests came to alone is recorded nowhere, so the gate after the fixer runs
    the suite whole again on the very same tree."""
    greens = []
    fixes = ("test-fixer", FIXER_FIXES[1], lambda loop: (
        greens.append((copy.deepcopy(loop.state.get("gate_greens") or []),
                       loop.state["phases"]["1"].get("gate_green_commit"))),
        FIXER_FIXES[2](loop)))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], fixes, V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_RACE])]))
        assert code == 0 and not r.script
        assert r.test_runs == [(PROJECT, "gate", None),
                               (PROJECT, "tree", [T_RACE]),
                               (PROJECT, "base", [T_RACE]),
                               (PROJECT, "gate", None)]
        [(recorded, commit)] = greens
        assert [g["verb"] for g in recorded] == ["lint"] and commit is None
        m = measurement(slice_dir)
        assert m["reruns"][APP_TEST]["placed"] == "suite_only"
        assert placements(m) == [(T_RACE, "green", "green", "suite_only")]
        assert m["older"] is False and m["fixer"]["as"] == "clean"
        assert (f"`{T_RACE}` red in neither: red only in the whole suite, "
                "which a pass alone does not make green.") in fixer_prompt(r)


def test_a_red_whose_every_test_is_older_gates_whole_once_for_the_phase():
    """Red on the merge base, whichever way it went on the tree: the suite
    runs whole once more, and its green is the phase's gate, no fixer
    dispatched, the close-out entry naming the test."""
    for tree in ((0, []), (1, [T_OLD])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, [V["exec_done"], V["review_signoff"], *TAIL],
                suites=one_suite([(1, [T_OLD])], tree=[tree],
                                 base=[(1, [T_OLD])]))
            assert code == 0 and not r.script
            assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                       "gate"]
            m = measurement(slice_dir)
            assert m["older"] is True and "fixer" not in m
            assert m["reruns"][APP_TEST]["placed"] == "older"
            assert placements(m) == [
                (T_OLD, "red" if tree[0] else "green", "red", "older")]
            assert m["regate"] == {APP_TEST: "green"} and m["base"] == {}
            ps = load_state(slice_dir)["phases"]["1"]
            assert ps["gate_green_commit"] == r.fake_git.head
            # the phase's green is the whole suite's
            assert ps["gate_green_log"] == str(outputs_of(r) / "gate_r2.log")
            [green] = [g for g in load_state(slice_dir)["gate_greens"]
                       if g["verb"] == "test"]
            assert green["run"] == "P1 gate r2"
            entry, route = the_one_entry(slice_dir)
            assert route == "card:author" and entry["headline"] == (
                f"repo/{PROJECT}'s tests went red on P1's gate and on the "
                "merge base alike, and green on its re-gate")
            shown = flat(entries_in_full(slice_dir))
            assert (f"Its failing test was `{T_OLD}`. The driver ran it alone "
                    "on the merge base base123, the commit before the phase's "
                    "work, where it went red too: the red is older than the "
                    "phase. The whole gate then went green again on the "
                    "phase's tree. No test-fixer ran") in shown
            assert ("the merge base's run: "
                    f"{outputs_of(r) / 'measure_r1_rerun_base.log'}") in shown


def test_an_older_red_whose_whole_gate_is_red_again_goes_to_the_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, suites=one_suite(
                [(1, [T_OLD]), (1, [T_OLD])], base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate", "gate"]
        m = measurement(slice_dir)
        assert m["older"] is False and m["regate"] == {APP_TEST: "red"}
        assert m["reruns"][APP_TEST]["placed"] == "older"
        prompt = fixer_prompt(r)
        assert (f"`{T_OLD}` red on the merge base: older than the phase by "
                "this measurement. The whole command then ran on the tree "
                "again and came to RED.") in prompt
        assert f"the re-gate's in {outputs_of(r) / 'gate_r2.log'}" in prompt


def test_a_mixed_list_places_each_test_and_the_command_by_the_first():
    """One test of the phase's makes the command the phase's; without one, a
    test red only in the whole suite makes it that; the fixer and the writer
    after it read where each was placed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_OLD, T_SORT, T_RACE])],
                             tree=[(1, [T_SORT, T_OLD])],
                             base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        m = measurement(slice_dir)
        assert m["reruns"][APP_TEST]["placed"] == "phase"
        assert placements(m) == [
            (T_OLD, "red", "red", "older"),
            (T_SORT, "red", "green", "phase"),
            (T_RACE, "green", "green", "suite_only")]
        # not older as a whole, so no whole gate before the fixer
        assert m["older"] is False and m["regate"] == {}
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate"]
        [fix] = gate_fix_prompts(r)
        for prompt in (fixer_prompt(r), fix):
            assert "went red on the gate on 3 tests, which" in prompt
            order = [prompt.index(f"`{T_SORT}` red on the tree and green on"),
                     prompt.index(f"`{T_RACE}` red in neither"),
                     prompt.index(f"`{T_OLD}` red on the merge base: older")]
            assert order == sorted(order)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, suites=one_suite([(1, [T_OLD, T_RACE])],
                                         base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        m = measurement(slice_dir)
        assert m["reruns"][APP_TEST]["placed"] == "suite_only"
        assert m["older"] is False and m["regate"] == {}


def full_run_text(slice_dir, base="green"):
    """The text a measurement by full runs has, red on the tree again."""
    outputs = slice_dir / "phases" / "P1"
    return red_measurement.measurement_text(
        [APP_TEST], {APP_TEST: "red"}, {APP_TEST: base}, "base123",
        {"gate": outputs / "gate_r1.log"}).split(" Their output:")[0]


def test_a_red_the_failing_tests_cannot_measure_takes_the_full_runs():
    """No list, an empty one, one over the cap, and a run of the list that
    measured nothing, on the tree or on the merge base: the suite whole
    again on the tree and once on the base, as ever, the reason on record
    and in the log."""
    one, cap = [T_SORT], failed_tests.RERUN_TESTS_CAP
    many = [f"t{n}" for n in range(cap + 1)]
    red, whole = (1, one), ["gate", "whole base"]

    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    left = "left no DEV_FAILED_TESTS list"
    on_tree = "its failing tests alone on the tree "
    on_base = "its failing tests alone on the merge base "
    for gate, tree, base, alone, why in (
            ((1, None), (), (), [], f"the gate's run {left}"),
            ((1, []), (), (), [], "the gate's run went red with an empty "
                                  "DEV_FAILED_TESTS list"),
            ((1, many), (), (), [],
             f"{cap + 1} tests went red, over the cap of {cap}"),
            (red, [(1, None)], (), ["tree"], on_tree + left),
            (red, [(0, None)], (), ["tree"], on_tree + left),
            (red, [(1, [])], (), ["tree"], on_tree + "went red on none of "
                                                     "them"),
            (red, [(1, [T_OLD])], (), ["tree"],
             on_tree + "went red on none of them"),
            (red, [(3, None)], (), ["tree"],
             on_tree + "came to no result: nothing ran"),
            (red, [times_out], (), ["tree"],
             on_tree + "came to no result: timed out"),
            (red, [red], [(0, None)], ["tree", "base"], on_base + left),
            (red, [red], [(1, None)], ["tree", "base"], on_base + left),
            (red, [red], [(1, [T_OLD])], ["tree", "base"],
             on_base + "went red on none of them"),
            (red, [red], [times_out], ["tree", "base"],
             on_base + "came to no result: timed out")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, suites=one_suite([gate, (1, one)], tree=tree,
                                             base=base))
            assert code == 0 and not r.script, why
            assert [run[1] for run in r.test_runs] == [
                "gate", *alone, *whole, "gate"], why
            m = measurement(slice_dir)
            assert m["reruns"] == {} and m["full_runs"] == {APP_TEST: why}
            assert m["regate"] == {APP_TEST: "red"}, why
            assert m["base"] == {APP_TEST: "green"}, why
            assert m["text"].startswith(full_run_text(slice_dir) + " Their")
            assert (f"[P1] `{APP_TEST}` measured by full runs: {why}\n"
                    in (slice_dir / "log.txt").read_text()), why
            assert not base_tree(r).exists() and not r.fake_git.worktrees
    # a list at the cap is still measured alone
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, suites=one_suite([(1, many[:-1])]))
        assert code == 0 and not r.script
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate"]
        assert len(measurement(slice_dir)["reruns"][APP_TEST]["tests"]) == cap


def test_a_crash_before_the_first_test_is_not_the_red_the_base_counts():
    """The base's runner says how many of its tests failed, and names none.
    Taken for the same red, the crash is entered as older than the phase and
    goes out with it."""
    exits = kc_said(PROJECT, "FAILED", *GOLDEN_EXIT)
    green = kc_said(PROJECT, "  OK  ", "==== 88 passed in 80.1s ====")
    counts = kc_said(PROJECT, "FAILED",
                       "==== 1 failed, 87 passed in 80.1s ====")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, loop=PrintingLoop,
            suites=one_suite([(1, None), (0, None)], whole_base=[(1, None)]),
            prints={(PROJECT, "gate"): [exits, green],
                    (PROJECT, "whole base"): [counts]})
        assert code == 0 and not r.script
        measured = measurement(slice_dir)
        assert measured["base"] == {APP_TEST: "other_red"}
        assert not measured["older"] and len(fixer_rows(slice_dir)) == 1


def test_a_base_that_cannot_be_set_up_takes_the_full_runs():
    """The merge base's worktree not set up: no failing test ran there, so
    the red is measured whole, as before, its base run `not_run` where the
    setup is red again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, base_setup_rcs=[1, 1],
            suites=one_suite([(1, [T_SORT]), (1, [T_SORT])],
                             tree=[(1, [T_SORT])]))
        assert code == 0 and not r.script
        m = measurement(slice_dir)
        assert m["full_runs"] == {
            APP_TEST: "its failing tests alone on the merge base came to no "
                      "result: not run"}
        assert m["base"] == {APP_TEST: "not_run"} and m["older"] is False
        assert r.base_runs == []


def test_a_red_lint_beside_a_red_test_is_the_one_run_whole_again():
    """The lint is measured by its full runs; the test, placed on its failing
    tests alone, stands red in the re-gate, which runs its suite no second
    time and takes no green of it."""
    lint = f"kc project lint --project {PROJECT}"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, lint_rcs=[1, 1, 0],
            suites=one_suite([(1, [T_OLD])], base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate"]
        m = measurement(slice_dir)
        assert m["red"] == [APP_TEST, lint]
        assert m["full_runs"] == {
            lint: "it is no `kc project test`, and lists no tests"}
        assert m["regate"] == {lint: "red"} and m["base"] == {lint: "green"}
        assert placements(m) == [(T_OLD, "green", "red", "older")]
        assert m["older"] is False
        assert f"`{lint}` went red in 2 of 2 runs on the tree" in m["text"]
        regate = gate_rows(slice_dir)[1]
        assert regate["outcome"] == "red"
        assert regate["reused"] == {APP_TEST: "P1 gate r1"}
        outputs = outputs_of(r)
        assert (f"`{APP_TEST}` not run: RED in P1 gate r1, measured on its "
                "failing tests alone\n") \
            in (outputs / "gate_r2.log").read_text()
        # one line in the log per command
        log = (slice_dir / "log.txt").read_text()
        assert log.count("[P1] measured: ") == 2
    # the lint alone red: the test's green on that tree stands, whole. And
    # a tree git cannot hash, where no green stands: the red test does
    for tree, tests, runs in ((TREE, (0, []), ["gate"]),
                              (None, (1, [T_OLD]),
                               ["gate", "tree", "base", "gate"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, lint_rcs=[1, 1, 0], tree=tree,
                suites=one_suite([tests]))
            assert code == 0 and not r.script
            assert [run[1] for run in r.test_runs] == runs
            assert measurement(slice_dir)["regate"] == {lint: "red"}


def test_two_red_components_are_each_measured_on_their_own_list():
    """A list per command beside the gate's log; one that lists none takes the
    full runs alone."""
    front, back = (" ".join(component_argv(c)) for c in ("frontend",
                                                         "backend"))
    touched = ["frontend/src/App.tsx", "backend/app/api.py"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, touched, "frontend", split_components, suites={
                **one_suite([(1, [T_RACE])], tree=[(1, [T_RACE])],
                            component="frontend"),
                **one_suite([(1, [T_SORT])], base=[(1, [T_SORT])],
                            component="backend")})
        assert code == 0 and not r.script
        assert r.test_runs[:6] == [
            ("frontend", "gate", None), ("backend", "gate", None),
            ("frontend", "tree", [T_RACE]), ("backend", "tree", [T_SORT]),
            ("frontend", "base", [T_RACE]), ("backend", "base", [T_SORT])]
        assert len(r.base_setups) == 1
        m = measurement(slice_dir)
        assert {c: x["placed"] for c, x in m["reruns"].items()} == {
            front: "phase", back: "older"}
        assert m["older"] is False and m["regate"] == {}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, touched, "frontend", split_components, suites={
                **one_suite([(1, [T_RACE])], component="frontend"),
                **one_suite([(1, None), (0, [])], component="backend",
                            whole_base=[(1, [])])})
        assert code == 0 and not r.script
        assert [run[:2] for run in r.test_runs[2:6]] == [
            ("frontend", "tree"), ("frontend", "base"), ("backend", "gate"),
            ("backend", "whole base")]
        m = measurement(slice_dir)
        assert list(m["reruns"]) == [front] and list(m["full_runs"]) == [back]
        assert m["regate"] == {back: "green"}
        assert m["base"] == {back: "unread"}
        assert m["older"] is False


def test_a_whole_repo_targets_red_is_measured_on_the_bare_commands_list():
    """Its list has no component's name."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, target="../repo", components=root_components,
            setup=lambda loop: (loop.repo_root / ".git").mkdir(),
            suites=one_suite([(1, [T_SORT])], component=None))
        assert code == 0 and not r.script
        assert r.test_runs[:3] == [(None, "gate", None),
                                   (None, "tree", [T_SORT]),
                                   (None, "base", [T_SORT])]
        assert (outputs_of(r) / "gate_r1_failed-tests.txt").is_file()


def test_a_stale_list_of_failed_tests_is_never_read():
    """A file standing where a run is to list its reds is gone before the
    run, at the gate and on the failing tests alone: a run that lists none
    leaves none."""
    def stale(*names):
        def write(loop):
            outputs = outputs_of(loop)
            outputs.mkdir(parents=True, exist_ok=True)
            for name in names:
                (outputs / f"{name}_{PROJECT}_failed-tests.txt").write_text(
                    f"{T_OLD}\n")
        return write

    left = "left no DEV_FAILED_TESTS list"
    for stood, gate, tree, why in (
            ("gate_r1", (1, None), (), f"the gate's run {left}"),
            ("measure_r1_rerun_tree", (1, [T_OLD]), [(1, None)],
             f"its failing tests alone on the tree {left}"),
            ("measure_r1_rerun_base", (1, [T_OLD]), [(1, [T_OLD])],
             f"its failing tests alone on the merge base {left}")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, setup=stale(stood), suites=one_suite(
                    [gate, (1, [T_OLD])], tree=tree, base=[(1, None)]))
            assert code == 0 and not r.script
            assert measurement(slice_dir)["full_runs"] == {APP_TEST: why}


def test_a_project_that_reads_neither_variable_is_measured_as_before():
    """KcExitLoop's project leaves no list: the same commands, rows, base
    run, sentences and older red as before the variables."""
    cmd = APP_TEST
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, FIXED, repo_root=repo, gate_rcs=[1, 1, 0])
        assert run_to_exit(r) == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] \
            == [component_argv(PROJECT)] * 3
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert [h["outcome"] for h in gate_rows(slice_dir)] == ["red", "red",
                                                                "green"]
        outputs, m = outputs_of(r), measurement(slice_dir)
        m.pop("fixer")
        assert m == {
            "round": 1, "red": [cmd], "reruns": {},
            "full_runs": {cmd: "the gate's run left no DEV_FAILED_TESTS list"},
            "regate": {cmd: "red"}, "base": {cmd: "green"},
            "passed": False, "base_sha": "base123", "copied": [],
            "older": False,
            "logs": {"gate": str(outputs / "gate_r1.log"),
                     "regate": str(outputs / "gate_r2.log"),
                     "base": str(outputs / "measure_r1_base.log")},
            "text": full_run_text(slice_dir) + " Their output: the gate's in "
                    f"{outputs / 'gate_r1.log'}, the re-gate's in "
                    f"{outputs / 'gate_r2.log'}, the merge base's in "
                    f"{outputs / 'measure_r1_base.log'}."}
        assert not list(outputs.glob("*failed-tests*"))
        assert not list(outputs.glob("*rerun*"))
        assert f"[P1] measured: {m['text']}\n" \
            in (slice_dir / "log.txt").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, gate_rcs=[1, 0], base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert measurement(slice_dir)["older"] is True
        assert ("The driver ran it again on the same tree, where it went "
                "green, and once on the merge base base123, the commit before "
                "the phase's work, where it went red too: the red is older "
                "than the phase. No test-fixer ran") \
            in flat(entries_in_full(slice_dir))


def test_the_failing_tests_alone_on_the_tree_keep_what_they_left():
    """What the red run of the list wrote in test-results/ is copied beside
    its log and named to the fixer after the gate's copies."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = (Path(tmp) / "repo" / "frontend" / gate_output.TEST_RESULTS_DIR
                / "a-spec" / "error-context.md")

        def writes(text):
            return lambda: (suite_writes(1, {spec: text})(), [T_RACE])

        slice_dir, r, code = listing_run(
            tmp, FIXED, target="frontend", components=split_components,
            suites=one_suite([writes("gate")], tree=[writes("alone")],
                             component="frontend"))
        assert code == 0 and not r.script
        kept = [outputs_of(r) / f"{stem}_frontend_test-results"
                for stem in ("gate_r1", "measure_r1_rerun_tree")]
        assert [(k / "a-spec" / "error-context.md").read_text()
                for k in kept] == ["gate", "alone"]
        assert measurement(slice_dir)["copied"] == [str(k) for k in kept]
        assert GATE_COPIED_LINE.format(
            paths=f"{kept[0]}, {kept[1]}") in fixer_prompt(r)


def test_a_missing_tool_met_by_the_failing_tests_bails_as_the_re_gate_does():
    class Lost(ListingLoop):
        def _runs(self, where, argv, cwd, log_file, env):
            rc_ = super()._runs(where, argv, cwd, log_file, env)
            if self.test_runs and self.test_runs[-1][1] == "tree":
                log_file.write(CEXEC_MISSING)
            return rc_

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = Lost(slice_dir, [V["exec_done"]], repo_root=repo,
                 suites=one_suite([(1, [T_SORT])], tree=[(1, None)]))
        assert run_to_exit(r) == 4 and not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "missing_tools"
        assert r.base_runs == []


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)

