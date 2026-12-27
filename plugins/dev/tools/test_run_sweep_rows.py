"""Tests for run_sweep_rows.py: a row of the full test run as it is read, one that an older plugin
recorded too.
"""

import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import red_measurement  # noqa: E402
import red_run  # noqa: E402
from sweep_prompts import SWEEP_AGAIN_WHOLE  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_loop import ScriptedLoop  # noqa: E402
from testkit_measured import told_of_a_sweep_row  # noqa: E402
from testkit_slice import T_SORT, make_slice  # noqa: E402
from testkit_sweep import SweepRunLoop  # noqa: E402


def test_a_whole_re_runs_row_reads_as_it_did_before_the_lists():
    """A row a run on 0.10.164 recorded, and one whose suite lists nothing: in
    the marks, the fixer's prompt and what the red's record says a re-run is
    the suite's."""
    row = {"rerun": {"outcome": "red", "log": "/s/t_rerun.log",
                     "duration_s": 3, "artifacts": ["/s/kept"]}}
    assert red_measurement.rerun_mark(row) == "reproduced"
    assert red_measurement.rerun_mark(row, short=True) == "reproduced"
    assert red_run.placed_by_driver(row) is None
    evidence = ["- the full test run: /s/t.log",
                "- its re-run (reproduced): /s/t_rerun.log",
                "- copied: /s/kept"]
    with tempfile.TemporaryDirectory() as tmp:
        prompt, repo = told_of_a_sweep_row(tmp, row)
        assert (f"went red, and {SWEEP_AGAIN_WHOLE}. What the runs "
                "left, copied before anything else ran: "
                f"{' '.join(evidence)} - The tests that run listed as red: "
                f"`{T_SORT}`.") in prompt
        assert "The driver's measurement" not in prompt
        assert "DEV_RERUN_TESTS" not in prompt
        r = SweepRunLoop(slice_dir := Path(tmp) / "specs" / "slices"
                         / "074_test_slice", [], repo_root=repo)
        assert slice_dir.is_dir()
        assert r._red_facts({"repo": str(repo), "component": PROJECT,
                             "verb": "test", "outcome": "red",
                             "log": "/s/t.log", **row}) == (evidence, "")


def test_a_noted_red_is_red_again_on_a_commit_nobody_judged():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red", "green": False, "log": "t.log",
               "duration_s": 1}
        r.state = {"noted_reds": [{"repo": str(repo), "component": PROJECT,
                                   "sweep": 1, "placed": "unplaced",
                                   "head": "abc123", "entry": "B1"}]}
        noted = r._ruled_rows([row], {str(repo): "abc123"})
        moved = r._ruled_rows([row], {str(repo): "def456"})
        assert noted == [("noted", None)] and moved == [("red", None)]
        assert r._sweep_reds({"results": [row],
                              "commits": {str(repo): "abc123"}}) == []
        assert r._sweep_reds({"results": [row],
                              "commits": {str(repo): "def456"}}) == [row]


def test_a_sweep_recorded_before_rows_had_an_outcome_still_reads():
    """A resume takes the recorded sweep as it stands — one an older plugin
    wrote carries `green` alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "green": False, "log": "t.log"}
        old = {"commits": {str(repo): "abc123"}, "green": False,
               "results": [row, {**row, "verb": "lint", "green": True,
                                 "log": "l.log"}]}
        assert r._sweep_reds(old) == [row]
        block = r._sweep_block(old, "GREEN-STANCE")
        assert f"{PROJECT} test → RED — t.log" in block
        assert f"{PROJECT} lint → GREEN — l.log" in block


def test_sweep_rows_recorded_before_reruns_still_read():
    """A resume takes the sweep an older plugin recorded: its red rows carry
    no `rerun` and no `artifacts`, and are reds all the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo)
        old = {"commits": {str(repo): "abc123def4567"}, "outcome": "red",
               "green": False,
               "results": [{"repo": str(repo), "component": PROJECT,
                            "verb": verb, "outcome": "red", "green": False,
                            "log": f"{verb}.log", "duration_s": 3}
                           for verb in ("build", "test")]}
        assert r._sweep_reds(old) == old["results"]
        for row in old["results"]:
            assert r._red_facts(row) == ([f"- the full test run: {row['log']}"],
                                         "")
        block = r._sweep_block(old, "GREEN-STANCE")
        assert f"  - {PROJECT} build → RED — build.log\n" in block
        assert f"  - {PROJECT} test → RED — test.log\n" in block
        assert r._red_name(old["results"][1]) == f"repo/{PROJECT} test"
        assert red_measurement.rerun_mark(old["results"][1]) is None
        # one recorded with its re-run reads as it was kept
        new = {**old["results"][1], "log": "new.log",
               "rerun": {"outcome": "red", "log": "rerun.log",
                         "duration_s": 3, "artifacts": []},
               "artifacts": ["kept.md"]}
        assert r._red_facts(new) == ([
            "- the full test run: new.log",
            "- its re-run (reproduced): rerun.log", "- copied: kept.md"], "")


def test_a_killed_sweep_row_under_a_ruling_reads_the_kill():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red", "green": False, "log": "t.log",
               "killed": [{"name": "postgres", "kind": "service",
                           "memoryLimit": "512Mi"},
                          {"name": "modern-app", "kind": "tool",
                           "memoryLimit": None}]}
        both = ("RED: postgres OOMKilled at 512Mi; modern-app tool container "
                "lost mid-run")
        assert r._row_label(row, "red", None) == both
        ruling = types.SimpleNamespace(why="the operator's", substitute_text="x")
        assert r._row_label(row, "accepted", ruling) \
            == f"{both}, accepted by ruling (the operator's)"
        assert r._row_label(row, "waived", ruling) \
            == f"WAIVED by ruling (ran {both}) — substitute: x (the operator's)"
        assert r._red_name(row) == (f"repo/{PROJECT} test (postgres OOMKilled "
                                    "at 512Mi; modern-app tool container lost "
                                    "mid-run)")
        # the kill stops the run where the rulings leave the row red alone
        ruled = {"commits": {str(repo): "abc123def456"}, "results": [row]}
        assert r._sweep_reds(ruled) == [row]
        r._ruled_rows = lambda results, commits=None: [("accepted", ruling)]
        assert r._sweep_reds(ruled) == []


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
