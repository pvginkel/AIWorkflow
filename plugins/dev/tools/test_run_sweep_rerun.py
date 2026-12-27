"""Tests for run_sweep_rerun.py: a red suite of the full test run, run again on its failing tests
alone or whole, and placed by the commit before the slice.
"""

import contextlib
import io
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import gate_output  # noqa: E402
import loop_git  # noqa: E402
import red_run  # noqa: E402
import sweep_prompts  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_environment import LOST_LINE  # noqa: E402
from testkit_gate import (  # noqa: E402
    APP_TEST,
    CEXEC_MISSING,
    TREE,
    fixer_prompt,
    suite_writes,
    tree_is,
)
from testkit_loop import TAIL, TIMED_OUT, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import (  # noqa: E402
    SELECTING_RC,
    SWEEP_RED_MARK,
    Printing,
    SelectingLoop,
    suite_steps,
    told_of_a_sweep_row,
)
from testkit_script import RED_TAIL  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    T_SORT,
    component_argv,
    flat,
    kc_said,
    landed_in,
    load_state,
    make_slice,
    pytest_red,
    reviews_of,
    ruled_plan,
    sibling_phase_slice,
)
from testkit_step_lists import still_clock  # noqa: E402
from testkit_sweep import (  # noqa: E402
    SweepRunLoop,
    red_facts_of,
    run_sweep,
    sweep_block_of,
    sweep_row,
)

# -- a red suite of the full test run, on its failing tests alone (AIWF-314) --
#
# A red sweep test row was re-run whole, 14 times and 121 minutes in PilotApp.
# Where its run lists the tests that went red, those run alone, on the swept
# tree and, where one goes red again, on the commit before the slice. Where
# none does, the red may be the whole suite's alone, which then runs again.

def swept(tmp, suites, landed=True, components=None, loop=SelectingLoop,
          config=None, **kw):
    """One full test run outside a run, over a slice whose one phase merged
    base123..abc123, or left no range on record: (the slice's folder, the
    loop, its sweep's record, what it announced)."""
    slice_dir, repo = make_slice(tmp, config=config)
    r = loop(slice_dir, [], repo_root=repo, suites=suites, **kw)
    r.state["phases"] = {"1": {
        "status": "merged", "target": PROJECT,
        **(landed_in(repo, "base123", "abc123") if landed else {})}}
    with patched(loop_git, WORKTREE_ROOT=r.worktree_root), tree_is(TREE):
        sweep, out = run_sweep(r, repo, components)
    return slice_dir, r, sweep, out


def sweep_base_tree(loop):
    return loop.worktree_root / "repo" / "074-sweep-base"


def test_a_red_suite_of_the_sweep_runs_its_failing_tests_alone():
    """In a repo whose gates select nothing: the suite whole once, its red
    test alone on the same tree, then on the commit before the slice in a
    worktree of the sweep's own. The row says what ran and where the red
    belongs, and no run of the list is a green of the command."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, sweep, out = swept(tmp, suite_steps(
            (1, [T_SORT]), alone=[(1, [T_SORT, "a test it was not given"])]))
        runs = [s[:2] for s in r.selections]
        assert runs == [(PROJECT, "sweep"), (PROJECT, "sweep alone"),
                        (PROJECT, "sweep base")], "never whole again"
        assert r.swept_lists == [(PROJECT, "sweep alone", [T_SORT]),
                                 (PROJECT, "sweep base", [T_SORT])]
        out_dir = slice_dir / "sweeps" / "r1"
        listed, tree_list, base_list = (
            str(out_dir / f"repo_{PROJECT}_test{of}_{PROJECT}_failed-tests.txt")
            for of in ("", "_rerun_tree", "_rerun_base"))
        assert [env for *_, env in r.swept_envs] == [
            {"DEV_FAILED_TESTS": listed},
            {"DEV_FAILED_TESTS": tree_list, "DEV_RERUN_TESTS": listed},
            {"DEV_FAILED_TESTS": base_list, "DEV_RERUN_TESTS": listed}]
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and sweep["outcome"] == "red"
        tree_log, base_log = (out_dir / f"repo_{PROJECT}_test_rerun_{w}.log"
                              for w in ("tree", "base"))
        rerun = row["rerun"]
        assert isinstance(rerun.pop("duration_s"), int)
        assert isinstance(rerun["base"].pop("duration_s"), int)
        assert rerun == {
            "outcome": "red", "log": str(tree_log), "artifacts": [],
            "list": listed, "tests": [
                {"test": T_SORT, "tree": "red", "base": "green",
                 "placed": "phase"}],
            "base": {"sha": "base123", "log": str(base_log)}}
        rerun["duration_s"] = 0
        assert "(sweep alone): exit 1" in tree_log.read_text()
        assert "(sweep base): exit 0" in base_log.read_text()
        assert not (out_dir / f"repo_{PROJECT}_test_rerun.log").exists()
        # the base in a worktree of its own, set up and removed after
        work = sweep_base_tree(r)
        assert r.base_runs == [(component_argv(PROJECT), work)]
        assert r.base_setups == [(["kc", "project", "setup"], work)]
        [(root, add)] = [c for c in r.fake_git.mutations("worktree")
                         if c[1][1] == "add"]
        assert root == r.repo_root and add[-2:] == (str(work), "base123")
        [reason] = r.fake_git.lock_reasons
        assert reason.startswith("slice 074 full test run, its red measured "
                                 "on the commit before the slice: ")
        assert not work.exists() and not r.fake_git.worktrees
        assert (f"=== `{APP_TEST}` from {work}, on the commit before the slice "
                f"base123, the tests in {listed} alone ===\n") \
            in base_log.read_text()
        # no green of the suite: another sweep of the tree runs it whole
        assert {g["verb"] for g in r.state["gate_greens"]} == {"lint", "build"}
        # what the operator, the log and whoever has the red read
        assert f"RED (repo/{PROJECT} test (reproduced, 1 of 1 failing tests " \
               "alone))" in out
        log = (slice_dir / "log.txt").read_text()
        assert (f"[full test run] the failing tests alone on the commit before the "
                f"slice base123: `{APP_TEST}` GREEN ({base_log})\n") in log
        assert (f"[full test run] repo/{PROJECT} test → RED ({SWEEP_RED_MARK}) after "
                "its re-run (") in log
        assert "whole suite runs again" not in log
        evidence, measured = red_facts_of(r, sweep)
        assert evidence == [
            f"- the full test run: {row['log']}",
            f"- the tests it listed as red: {listed}",
            f"- its re-run ({SWEEP_RED_MARK}): {tree_log}, its reds in "
            f"{tree_list}",
            "- the same tests on the commit before the slice, base123: "
            f"{base_log}, its reds in {base_list}"]
        assert measured == (
            f"`{APP_TEST}` went red in the full test run on 1 test, which the driver "
            "ran again alone on the same tree and on base123, the commit "
            f"before the slice: `{T_SORT}` red on the tree and green on that "
            "commit: the slice's red (a test the slice added has no run there "
            "to compare, and is the slice's by that alone).")
        assert red_run.placed_by_driver(row) == "in_slice"


@still_clock
def test_a_red_no_test_shows_alone_has_the_whole_suites_re_run():
    """None of the listed tests red again: the whole suite runs again, listing
    its reds, and its outcome is the row's, flaky, reproduced or none. What
    the tests came to alone and which were red again in the suite is kept
    beside it, and nothing runs on the commit before the slice."""
    def times_out(listed=None):
        if listed:
            Path(listed).write_text(f"{T_RACE}\n")
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    flaky, reproduced = ("flaky: passed on re-run",
                         "reproduced in the whole suite")
    for again, outcome, reds, mark, short, runs in (
            ((0, []), "green", [], flaky, "flaky", None),
            ((0, None), "green", None, flaky, "flaky", None),
            # one that passed on its retry is listed, and the suite green
            ((0, [T_SORT]), "green", [T_SORT],
             flaky + ", 1 of 2 tests red again", "flaky",
             f"`{T_SORT}` red in both whole runs; `{T_RACE}` red in the first "
             "only"),
            ((1, [T_OLD, T_RACE]), "red", [T_OLD, T_RACE],
             reproduced + ", 1 of 2 tests red again, 1 new", "reproduced",
             f"`{T_RACE}` red in both whole runs; `{T_SORT}` red in the first "
             f"only; `{T_OLD}` red in the re-run only"),
            ((1, [T_SORT, T_RACE]), "red", [T_SORT, T_RACE],
             reproduced + ", 2 of 2 tests red again", "reproduced",
             f"`{T_RACE}`, `{T_SORT}` red in both whole runs"),
            # the suite's outcome is the command's, whatever it listed
            ((1, []), "red", [], reproduced + ", 0 of 2 tests red again",
             "reproduced", f"`{T_RACE}`, `{T_SORT}` red in the first only"),
            ((1, None), "red", None, reproduced, "reproduced", None),
            (times_out, "timeout", None, "re-run timed out",
             "re-run timed out", None)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, out = swept(tmp, suite_steps(
                (1, [T_RACE, T_SORT]), alone=[(0, [])], again=[again]),
                config=SELECTING_RC)
            assert r.swept_lists == [
                (PROJECT, "sweep alone", [T_RACE, T_SORT])]
            assert r.base_runs == r.base_setups == []
            out_dir = slice_dir / "sweeps" / "r1"
            listed, again_list = (
                out_dir / f"repo_{PROJECT}_test{of}_{PROJECT}_failed-tests.txt"
                for of in ("", "_rerun"))
            assert len(r.swept_envs) == 3
            assert r.swept_envs[-1][2] == {"DEV_FAILED_TESTS": str(again_list)}
            whole, alone = (out_dir / f"repo_{PROJECT}_test_rerun{of}.log"
                            for of in ("", "_tree"))
            row = sweep_row(sweep, PROJECT)
            assert row["outcome"] == "red"
            assert row["rerun"] == {
                "outcome": outcome, "log": str(whole), "duration_s": 0,
                "reds": reds, "artifacts": [], "list": str(listed),
                "tests": [{"test": name, "tree": "green",
                           "placed": "suite_only"}
                          for name in (T_RACE, T_SORT)],
                "alone": {"log": str(alone), "duration_s": 0}}
            evidence, measured = red_facts_of(r, sweep)
            assert evidence == [
                f"- the full test run: {row['log']}",
                f"- the tests it listed as red: {listed}",
                f"- those tests alone, none red again: {alone}",
                f"- its re-run ({mark}; the failing tests alone: 0 of 2 red "
                f"again): {whole}"
                + (f", its reds in {again_list}" if reds else "")], mark
            came_to = {"green": "GREEN", "red": "RED",
                       "timeout": "timed out"}[outcome]
            assert measured == (
                f"`{APP_TEST}` went red in the full test run on 2 tests, which the "
                f"driver ran again alone on the same tree: `{T_RACE}`, "
                f"`{T_SORT}` green alone. The whole suite then ran again: "
                f"{came_to}" + (f", {runs}" if runs else "") + "."), mark
            assert (f"(repo/{PROJECT} test ({short}, 0 of 2 failing tests "
                    "alone))") in out
            log = (slice_dir / "log.txt").read_text()
            assert (f"[full test run] repo/{PROJECT} test: its whole suite runs again: "
                    "none of its 2 failing tests red again alone (0s, "
                    f"{alone})\n") in log
            assert (f"[full test run] repo/{PROJECT} test → RED ({mark}; the failing "
                    "tests alone: 0 of 2 red again) after its re-run (") in log
            # what the whole re-run came to is what everything after reads
            assert red_run.passed_again(row) is (outcome == "green")
            assert red_run.placed_by_driver(row) is None
            assert r.state["selection_reds"][0]["rerun"] == outcome
            # the tests' green is not the suite's: no gate may take it
            assert {g["verb"] for g in r.state["gate_greens"]} == {"lint",
                                                                  "build"}
    # a list a run left before it was stopped is no run's reds
    with tempfile.TemporaryDirectory() as tmp:
        listed = (Path(tmp) / "specs" / "slices" / "074_test_slice" / "sweeps"
                  / "r1" / f"repo_{PROJECT}_test_rerun_{PROJECT}_"
                           "failed-tests.txt")
        _, _, sweep, _ = swept(tmp, suite_steps(
            (1, [T_RACE]), alone=[(0, [])],
            again=[lambda: times_out(listed)]))
        assert listed.read_text() == f"{T_RACE}\n"
        assert sweep_row(sweep, PROJECT)["rerun"]["reds"] is None


@still_clock
def test_a_list_the_sweep_cannot_run_alone_takes_the_whole_re_run():
    """No list, an empty one, one over the cap, and a run of the list that
    measured nothing, a container's kill and a missing tool among them: the
    whole suite again as ever, listing its reds, the reason logged but for a
    project that lists nothing. A project whose re-run lists none has the
    marks and the lines it always had."""
    cap = failed_tests.RERUN_TESTS_CAP
    many = [f"t{n}" for n in range(cap + 1)]
    red = (1, [T_SORT])

    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    class Prints(SelectingLoop):
        says = ""

        def _runs(self, where, argv, cwd, log_file, env):
            rc_ = super()._runs(where, argv, cwd, log_file, env)
            if env and failed_tests.RERUN_TESTS_ENV in env:
                log_file.write(self.says)
            return rc_

    alone = "its failing tests alone "
    for first, listed, says, why in (
            ((1, None), None, "", None),
            ((1, []), None, "", "the full test run went red with an empty "
                                "DEV_FAILED_TESTS list"),
            ((1, many), None, "",
             f"{cap + 1} tests went red, over the cap of {cap}"),
            (red, times_out, "", alone + "came to no result: timed out ("),
            (red, (1, None), "", alone + "left no DEV_FAILED_TESTS list ("),
            (red, (0, None), "", alone + "left no DEV_FAILED_TESTS list ("),
            (red, (1, [T_OLD]), "", alone + "went red on none of them ("),
            (red, (3, None), "", alone + "came to no result: nothing ran ("),
            (red, red, LOST_LINE,
             alone + "came to no result: cut short by a service killed for "
                     "memory or a tool container lost ("),
            (red, red, CEXEC_MISSING,
             alone + "came to no result: unrunnable (tool missing) (")):
        for rc_, mark in ((1, "reproduced"), (0, "flaky: passed on re-run")):
            with tempfile.TemporaryDirectory() as tmp, \
                    patched(Prints, says=says):
                slice_dir, r, sweep, out = swept(
                    tmp, suite_steps(first, alone=[listed] if listed else (),
                                     again=[(rc_, None)]), loop=Prints)
                assert [where for _, where, _ in r.swept_lists] == (
                    ["sweep alone"] if listed else []), why
                assert r.selections[-1][1] == "sweep again"
                assert [list(env) for *_, env in r.swept_envs] == [
                    ["DEV_FAILED_TESTS"],
                    *([["DEV_FAILED_TESTS", "DEV_RERUN_TESTS"]]
                      if listed else []), ["DEV_FAILED_TESTS"]]
                assert r.base_runs == []
                row = sweep_row(sweep, PROJECT)
                log_path = (slice_dir / "sweeps" / "r1"
                            / f"repo_{PROJECT}_test_rerun.log")
                assert row["rerun"] == {
                    "outcome": "red" if rc_ else "green", "duration_s": 0,
                    "log": str(log_path), "reds": None, "artifacts": []}, why
                assert red_facts_of(r, sweep) == ([
                    f"- the full test run: {row['log']}",
                    f"- its re-run ({mark}): {log_path}"], ""), why
                log = (slice_dir / "log.txt").read_text()
                said = f"[full test run] repo/{PROJECT} test: its whole suite runs " \
                       "again: "
                assert (said in log) is (why is not None)
                assert why is None or said + why in log, why
    # a list at the cap runs alone
    with tempfile.TemporaryDirectory() as tmp:
        _, r, sweep, _ = swept(tmp, suite_steps(
            (1, many[:-1]), alone=[(1, many[:1])]))
        assert [s[1] for s in r.selections] == [
            "sweep", "sweep alone", "sweep base"]
        assert len(sweep_row(sweep, PROJECT)["rerun"]["tests"]) == cap


def test_the_whole_re_runs_reds_are_held_against_the_first_runs():
    """Where no list ran alone and both whole runs listed theirs: the mark,
    the measurement and the fixer's dispatch say which were red again and
    which are new, the first tests of a suite broken wholesale by name and the
    rest by their number, and no test is said to pass alone."""
    cap = failed_tests.RERUN_TESTS_CAP
    many = [f"t{n:02}" for n in range(cap + 3)]
    named = ", ".join(f"`{name}`" for name in many[:cap])
    timed_out = [(1, None)]    # the list run alone left none of its own
    for first, alone, reds, mark, runs, went in (
            (many, (), [*many, T_OLD],
             f"{cap + 3} of {cap + 3} tests red again, 1 new",
             f"{named} and 3 more red in both whole runs; `{T_OLD}` red in "
             "the re-run only", f"on {cap + 3} tests"),
            ([], (), [T_OLD], "1 new", f"`{T_OLD}` red in the re-run only",
             "and listed none"),
            ([T_SORT], timed_out, [T_OLD], "0 of 1 tests red again, 1 new",
             f"`{T_SORT}` red in the first only; `{T_OLD}` red in the re-run "
             "only", "on 1 test")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, _ = swept(tmp, suite_steps(
                (1, first), alone=alone, again=[(1, reds)]))
            row = sweep_row(sweep, PROJECT)
            assert (row["rerun"]["first"], row["rerun"]["reds"]) == (first,
                                                                     reds)
            assert "tests" not in row["rerun"] and "list" not in row["rerun"]
            out_dir = slice_dir / "sweeps" / "r1"
            listed, again = (
                out_dir / f"repo_{PROJECT}_test{of}_{PROJECT}_failed-tests.txt"
                for of in ("", "_rerun"))
            said = (f"`{APP_TEST}` went red in the full test run {went}. The whole "
                    f"suite then ran again: RED, {runs}.")
            assert red_facts_of(r, sweep) == ([
                f"- the full test run: {row['log']}",
                *([f"- the tests it listed as red: {listed}"] if first
                  else []),
                f"- its re-run (reproduced, {mark}): {row['rerun']['log']}, "
                f"its reds in {again}"], said)
        with tempfile.TemporaryDirectory() as tmp:
            prompt, _ = told_of_a_sweep_row(tmp, {"rerun": row["rerun"]})
            assert flat(f"- The driver's measurement: {said} "
                        + sweep_prompts.SWEEP_NOT_PLACED.format(tests="them")) \
                in prompt
            assert "Passing alone" not in prompt
            assert "DEV_RERUN_TESTS" not in prompt


def test_a_sweeps_red_the_base_cannot_place_stands_as_the_tree_said():
    """No landing on record, a worktree that cannot be set up, a run there
    that timed out, left no list or went red on none of the tests: no
    placement, and the full run itself never runs the suite whole there."""
    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    left = "left no DEV_FAILED_TESTS list"
    for landed, setup, base, why in (
            (False, 0, None, None),
            (True, 1, None, "came to no result: not run"),
            (True, 0, times_out, "came to no result: timed out"),
            (True, 0, (0, None), left), (True, 0, (1, None), left),
            (True, 0, (1, [T_OLD]), "went red on none of them")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, _ = swept(
                tmp, suite_steps((1, [T_SORT, T_RACE]), alone=[(1, [T_SORT])],
                                 base=[base] if base else ()),
                landed=landed, base_setup_rcs=[setup])
            assert [where for _, where, _ in r.swept_lists] == [
                "sweep alone", *(["sweep base"] if base else [])]
            assert len(r.swept_envs) == 1 + len(r.swept_lists)
            assert bool(r.base_setups) is landed
            rerun = sweep_row(sweep, PROJECT)["rerun"]
            assert rerun["outcome"] == "red" and "base" not in rerun
            assert rerun["tests"] == [{"test": T_SORT, "tree": "red"},
                                      {"test": T_RACE, "tree": "green"}]
            assert red_run.placed_by_driver(
                sweep_row(sweep, PROJECT)) is None
            evidence, measured = red_facts_of(r, sweep)
            assert evidence[2].startswith(
                "- its re-run (reproduced, the failing tests alone: 1 of 2 "
                "red again): ")
            assert measured.endswith(
                " which the driver ran again alone on the same tree: "
                f"`{T_SORT}` red again; `{T_RACE}` green alone.")
            log = (slice_dir / "log.txt").read_text()
            said = (f"[full test run] repo/{PROJECT} test: its red not placed: its "
                    "failing tests alone on the commit before the slice ")
            assert (said in log) is (why is not None)
            assert why is None or said + why in log, why
            assert not sweep_base_tree(r).exists()
            assert not r.fake_git.worktrees


class PrintingSweepLoop(Printing, SelectingLoop):
    pass


def test_a_sweeps_red_nothing_placed_is_held_against_its_whole_suite_there():
    """What `red_run.course` asks for: the suite whole on the commit before the
    slice, whose red is the tree's only on the same tests, as a red gate's is:
    by their lists, else by the names their runner prints. A red that no name
    tells from the tree's places nothing, as the suite's counts alone. What it
    came to stands on the row, one that measured nothing too, beside what the
    tests alone did, and in the run's record."""
    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    in_the_suite = suite_steps((1, [T_SORT]), alone=[(0, [])],
                               again=[(1, [T_SORT])])
    unlisted = suite_steps((1, None), again=[(1, None)])
    older = ": older than the slice by this measurement"
    untold = ("RED, its tests not named: nothing says whether it is this red, "
              "or older than the slice")

    def printed(*lines):
        return kc_said(PROJECT, "FAILED", *lines)

    def failed(n):
        return printed(f"==== {n} failed, 40 passed in 2.00s ====")

    for suites, whole, outcome, placed, said, *prints in (
            (in_the_suite, (1, [T_OLD, T_SORT]), "red", "before_slice",
             f"RED{older}"),
            (in_the_suite, (1, [T_OLD]), "other_red", "in_slice",
             "RED, on other tests: the slice's red"),
            (in_the_suite, (0, []), "green", "in_slice",
             "GREEN: the slice's red"),
            (suite_steps((1, [T_SORT]), alone=[(1, [T_SORT])],
                         base=[(1, None)]), (1, [T_SORT]), "red",
             "before_slice", f"RED{older}"),
            (unlisted, (1, None), "unread", None, untold),
            (unlisted, (1, None), "unread", None, untold, failed(2), failed(1)),
            (unlisted, (1, None), "red", "before_slice", f"RED{older}",
             printed(*pytest_red(T_OLD)), printed(*pytest_red(T_SORT, T_OLD))),
            (unlisted, (1, None), "other_red", "in_slice",
             "RED, on other tests: the slice's red",
             printed(*pytest_red(T_SORT)), printed(*pytest_red(T_OLD))),
            # its suite cannot start in the worktree of that commit
            (unlisted, (1, None), "no_test_ran", None,
             "RED with no test run, no measurement", failed(1),
             printed("ERROR: no such fixture folder")),
            (unlisted, times_out, "timeout", None, "timed out")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, _ = swept(
                tmp, {**suites, (PROJECT, "whole base"): [whole]},
                loop=PrintingSweepLoop)
            r.prints = {(PROJECT, "whole base"): prints[1:]}
            row = sweep_row(sweep, PROJECT)
            for log in (row["log"], row["rerun"]["log"]) if prints else ():
                Path(log).write_text(prints[0])
            assert red_run.placed_by_driver(row) is None
            before, _ = red_facts_of(r, sweep)
            with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
                r._place_red_whole(1, row)
            log = slice_dir / "sweeps" / "r1" / f"repo_{PROJECT}_test_base.log"
            kept = dict(row["rerun"]["whole_base"])
            assert isinstance(kept.pop("duration_s"), int)
            assert kept == {"sha": "base123", "outcome": outcome,
                            "log": str(log)}
            assert red_run.placed_by_driver(row) == placed
            evidence, measured = red_facts_of(r, sweep)
            assert evidence[:-1] == before
            assert evidence[-1].startswith(
                "- the whole suite on the commit before the slice, base123: "
                f"{log}")
            assert measured.endswith(
                "The whole suite on base123, the commit before the slice, came "
                f"to: {said}.")
            assert load_state(slice_dir)["gate_sweep"] == sweep
            assert not sweep_base_tree(r).exists()


def test_a_siblings_whole_suite_runs_on_the_siblings_commit_before_the_slice():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"gate_sweep": {"run": 1}, "progress": [], "history": []}
        r._slice_start = {repo: "a0", sib: "s0"}.get
        ran = []

        def base_run(phase_id, target, start, cmds, log_path, tree=None):
            ran.append((target.git_root, target.gate_cwd, start, cmds,
                        log_path))
            return dict.fromkeys(cmds, "green")

        r._base_run = base_run
        row = {"repo": str(sib), "component": PROJECT, "verb": "test",
               "log": str(slice_dir / "a.log"),
               "rerun": {"log": str(slice_dir / "b.log")}}
        r._place_red_whole(1, row)
        assert ran == [(sib, sib, "s0", [APP_TEST],
                        slice_dir / f"Sibling_{PROJECT}_test_base.log")]
        assert row["rerun"]["whole_base"]["sha"] == "s0"


def test_the_sweeps_reds_are_placed_each_by_its_own_two_runs():
    """Each test by its two runs, whichever way the command's exit codes
    went; the row is older than the slice only where every one of its tests
    is, and the slice's where one is."""
    order = [T_OLD, T_SORT, T_RACE]
    with tempfile.TemporaryDirectory() as tmp:
        # red by the list, the command green: a test that passed on a retry
        _, r, sweep, _ = swept(tmp, suite_steps(
            (1, order), alone=[(0, [T_SORT, T_OLD])], base=[(0, [T_OLD])]))
        row = sweep_row(sweep, PROJECT)
        assert row["rerun"]["outcome"] == "red"
        assert [(x["test"], x["tree"], x["base"], x["placed"])
                for x in row["rerun"]["tests"]] == [
            (T_OLD, "red", "red", "older"), (T_SORT, "red", "green", "phase"),
            (T_RACE, "green", "green", "suite_only")]
        assert red_run.placed_by_driver(row) == "in_slice"
        evidence, measured = red_facts_of(r, sweep)
        assert ("(reproduced, the failing tests alone: 2 of 3 red again; "
                "1 the slice's, 1 red only in the whole suite, 1 older than "
                "the slice): ") in evidence[2]
        assert measured.endswith(
            f": `{T_SORT}` red on the tree and green on that commit: the "
            "slice's red (a test the slice added has no run there to compare, "
            "and is the slice's by that alone); "
            f"`{T_RACE}` red in neither: red only in the whole suite, which a "
            "pass alone does not make green; "
            f"`{T_OLD}` red on that commit: older than the slice by this "
            "measurement.")
    for alone in ([T_OLD, T_RACE], [T_RACE]):
        with tempfile.TemporaryDirectory() as tmp:
            _, r, sweep, _ = swept(tmp, suite_steps(
                (1, [T_OLD, T_RACE]), alone=[(1, alone)],
                base=[(1, [T_RACE, T_OLD])]))
            row = sweep_row(sweep, PROJECT)
            assert red_run.placed_by_driver(row) == "before_slice"
            mark = (f"the failing tests alone: {len(alone)} of 2 red again; 2 "
                    "older than the slice)")
            assert mark in red_facts_of(r, sweep)[0][2]
            # under a ruling the row is no red, and reads as it was measured
            r._ruled_rows = lambda results, commits=None, row=row: [
                ("accepted" if x is row else "green",
                 types.SimpleNamespace(why="w") if x is row else None)
                for x in results]
            r._report_ruling = lambda ruling, where: None
            block = sweep_block_of(r, sweep)
            assert f"{mark}, accepted by ruling (w) — " in block
            assert "GREEN-STANCE" in block


def test_the_sweeps_failing_tests_alone_keep_what_they_left():
    """The copies of the run on the tree, under a name of their own; the run
    on the commit before the slice keeps none."""
    with tempfile.TemporaryDirectory() as tmp:
        front = Path(tmp) / "repo" / "frontend"
        spec = (front / gate_output.TEST_RESULTS_DIR / "a-spec"
                / "error-context.md")

        def writes(text):
            return lambda: (suite_writes(1, {spec: text})(), [T_RACE])

        slice_dir, _, sweep, _ = swept(tmp, suite_steps(
            writes("the suite"), alone=[writes("alone")],
            base=[writes("on the base")],
            component="frontend"), components={"frontend": front})
        row = sweep_row(sweep, "frontend")
        out_dir = slice_dir / "sweeps" / "r1"
        kept = [out_dir / f"repo_frontend_test-results{of}"
                for of in ("", "_rerun_tree")]
        assert (row["artifacts"], row["rerun"]["artifacts"]) == (
            [str(kept[0])], [str(kept[1])])
        assert [(k / "a-spec" / "error-context.md").read_text()
                for k in kept] == ["the suite", "alone"]
        assert not list(out_dir.glob("*rerun_base*results*"))
    # none red alone: the copies are the whole re-run's, under its old name
    with tempfile.TemporaryDirectory() as tmp:
        front = Path(tmp) / "repo" / "frontend"
        spec = (front / gate_output.TEST_RESULTS_DIR / "a-spec"
                / "error-context.md")
        slice_dir, _, sweep, _ = swept(tmp, suite_steps(
            writes("the suite"), again=[writes("the suite again")],
            component="frontend"), components={"frontend": front})
        kept = (slice_dir / "sweeps" / "r1"
                / "repo_frontend_test-results_rerun")
        assert sweep_row(sweep, "frontend")["rerun"]["artifacts"] == [
            str(kept)]
        assert (kept / "a-spec" / "error-context.md").read_text() \
            == "the suite again"


# -- the whole suite run again, where it lists no failing test (AIWF-94) ------

def test_a_red_sweep_test_row_that_passes_its_rerun_is_red_and_flaky():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [V["exec_done"], *RED_TAIL],
                         repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 0]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert run_to_exit(r) == 0
        test_argv = ["kc", "project", "test", "--project", PROJECT]
        # the whole component, the same command, once more — and only once
        assert r.sweep_argvs.count(test_argv) == 2
        state = load_state(slice_dir)
        sweep = state["gate_sweep"]
        assert sweep["outcome"] == "red" and sweep["green"] is False
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and row["green"] is False
        rerun = row["rerun"]
        assert rerun["outcome"] == "green"
        out_dir = slice_dir / "sweeps" / "r1"
        assert rerun["log"] == str(out_dir / f"repo_{PROJECT}_test_rerun.log")
        assert Path(rerun["log"]).is_file()
        assert isinstance(rerun["duration_s"], int)
        assert rerun["artifacts"] == [] and row["artifacts"] == []
        summary = next(h for h in state["history"]
                       if h["role"] == "sweep")["summary"]
        assert summary == f"repo/{PROJECT} test (flaky)"
        assert f"full test run r1 → RED (repo/{PROJECT} test (flaky))" \
            in out.getvalue()
        # the fixer has both runs; whoever goes on over it, that it is noted
        fixer = fixer_prompt(r)
        assert f"- the full test run: {row['log']}\n" in fixer
        assert (f"- its re-run (flaky: passed on re-run): {rerun['log']}\n"
                ) in fixer
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            assert (f"  - {PROJECT} test → RED (flaky: passed on re-run), "
                    f"noted (close-out B1) — {row['log']}\n") in prompt
        assert "test → RED (flaky: passed on re-run) after its re-run" \
            in (slice_dir / "log.txt").read_text()


def test_a_red_sweep_test_row_that_fails_its_rerun_is_reproduced():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 1]})
        sweep, out = run_sweep(r, repo)
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and row["rerun"]["outcome"] == "red"
        assert f"full test run r1 → RED (repo/{PROJECT} test (reproduced))" in out
        assert red_facts_of(r, sweep)[0][1] == (
            f"- its re-run (reproduced): {row['rerun']['log']}")


def test_a_sweep_rerun_that_times_out_is_recorded_not_bailed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, TIMED_OUT]})
        sweep, out = run_sweep(r, repo)
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and row["green"] is False
        assert row["rerun"]["outcome"] == "timeout"
        assert sweep["outcome"] == "red"
        assert f"repo/{PROJECT} test (re-run timed out)" in out
        assert red_facts_of(r, sweep)[0][1] == (
            f"- its re-run (re-run timed out): {row['rerun']['log']}")
    # the first run's timeout still bails, as before
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [TIMED_OUT]})
        try:
            run_sweep(r, repo)
        except Bailout as e:
            assert e.reason == "timeout"
        else:
            raise AssertionError("a first run that timed out did not bail")
    # and a re-run kc refuses as a usage error is the driver bug it always is
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 2]})
        try:
            run_sweep(r, repo)
        except Bailout as e:
            assert e.reason == "protocol_failure"
            assert "test_rerun.log" in e.details
        else:
            raise AssertionError("a re-run's rc 2 did not bail")


def test_a_red_row_an_accept_ruling_covers_reruns_and_carries_its_mark():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "accept app test — flaky before this slice, "
                              "ANS-7")
        r = SweepRunLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 0]})
        assert run_to_exit(r) == 0
        row = sweep_row(load_state(slice_dir)["gate_sweep"], PROJECT)
        assert row["rerun"]["outcome"] == "green"
        [review] = reviews_of(r)
        assert (f"{PROJECT} test → RED (flaky: passed on re-run), accepted "
                "by ruling (flaky before this slice, ANS-7) — ") in review
        # accepted is not red: no fixer had it, and nothing is noted
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        assert "marked noted" not in review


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
