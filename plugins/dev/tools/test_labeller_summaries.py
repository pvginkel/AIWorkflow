"""Tests for labeller_summaries — the test runners' summaries, and the Test Runs a Tool Call gets of
them.

The outputs are invented, in the shapes that pytest (plain and xdist, with the detect-flakes mode's
section), Playwright's list reporter, vitest, `go test`, `node --test` and `kc project test`'s own
per-component lines print them.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_summaries.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_summaries  # noqa: E402
from testkit_labeller_tools import (  # noqa: E402
    BG_RESULT,
    KC_TWO,
    PYTEST_FAIL,
    PYTEST_PASS,
    T0,
    T1,
    _bash,
    kc_apps,
)

# -- test runner summaries ------------------------------------------------------

PYTEST_XDIST = """\
created: 8/8 workers
8 workers [300 items]

[gw3] [ 40%] PASSED tests/test_tree.py::test_grows
[gw1] [ 41%] FAILED tests/test_tree.py::test_sheds[autumn]
[gw0] [ 42%] PASSED tests/test_tree.py::test_roots
=========================== short test summary info ============================
FAILED tests/test_tree.py::test_sheds[autumn] - AssertionError
================== 1 failed, 297 passed, 2 xfailed in 35.21s (0:00:35) ===================
"""

PYTEST_FLAKES = """\
........R..R.R.R.F.......                                                [100%]
================================ detect-flakes =================================
FLAKY tests/test_fruit.py::test_an_apple_falls - passed only on a rerun
FAILED tests/test_fruit.py::test_a_plum_rots - failed every attempt
NOT RERUN tests/test_fruit.py::test_a_fig_dries - failed once, past the cap
🔁 The run is red: 1 test passed only on a rerun, named FLAKY above. A test named FAILED\
 failed every attempt.
=========================== short test summary info ============================
FAILED tests/test_fruit.py::test_a_plum_rots - assert False
FAILED tests/test_fruit.py::test_a_fig_dries - assert False
============= 2 failed, 120 passed, 4 rerun in 9.80s ==============
"""

PLAYWRIGHT_RED = """\
Running 132 tests using 4 workers

  ✓  1 [chromium] › tests/orchard/rows.spec.ts:10:3 › Rows › a new row is shown (1.2s)
  ✘  2 [chromium] › tests/orchard/trees.spec.ts:44:5 › Trees › a felled tree goes (30.1s)
  ✘  3 [chromium] › tests/orchard/trees.spec.ts:44:5 › Trees › a felled tree goes (retry #1) (30.2s)
  ✘  4 [chromium] › tests/orchard/trees.spec.ts:44:5 › Trees › a felled tree goes (retry #2) (30.0s)
  ✘  5 [chromium] › tests/orchard/fruit.spec.ts:7:3 › Fruit › a ripe pear is picked (4.0s)
  ✓  6 [chromium] › tests/orchard/fruit.spec.ts:7:3 › Fruit › a ripe pear is picked\
 (retry #1) (3.9s)

  1) [chromium] › tests/orchard/trees.spec.ts:44:5 › Trees › a felled tree goes ──────────────

    Error: expect(locator).toBeVisible() failed

  1 failed
    [chromium] › tests/orchard/trees.spec.ts:44:5 › Trees › a felled tree goes
  1 flaky
    [chromium] › tests/orchard/fruit.spec.ts:7:3 › Fruit › a ripe pear is picked
  3 skipped
  127 passed (7.6m)

  🔁 The run is red: 1 test passed only on a rerun, named flaky above. A test named failed\
 failed every attempt.
 ELIFECYCLE  Command failed with exit code 1.
"""

PLAYWRIGHT_GREEN = """\
Running 12 tests using 2 workers
  12 passed (41.0s)
"""

VITEST_RED = """\
 ❯ tests/unit/basket.test.ts (12 tests | 1 failed) 40ms
   × Basket > weighs its fruit 3ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  tests/unit/basket.test.ts > Basket > weighs its fruit
AssertionError: expected 3 to be 4

 Test Files  1 failed | 4 passed (5)
      Tests  1 failed | 100 passed (101)
   Start at  10:24:45
   Duration  619ms
"""

GO_PLAIN = """\
--- FAIL: TestPruneKeepsTheTrunk (0.05s)
    prune_test.go:139: trunk cut
FAIL
FAIL\texample.org/orchard/prune\t0.119s
ok  \texample.org/orchard/rows\t1.490s
ok  \texample.org/orchard/soil\t(cached)
?   \texample.org/orchard/cmd\t[no test files]
FAIL
"""

GO_VERBOSE = """\
=== RUN   TestRows
--- PASS: TestRows (0.00s)
=== RUN   TestSoil
=== RUN   TestSoil/clay
    --- FAIL: TestSoil/clay (0.00s)
--- FAIL: TestSoil (0.00s)
=== RUN   TestSun
--- SKIP: TestSun (0.00s)
FAIL
FAIL\texample.org/orchard/soil\t0.010s
"""

NODE = """\
ℹ tests 14
ℹ suites 3
ℹ pass 14
ℹ fail 0
ℹ cancelled 0
"""


def _runs(cmd, text, **kw):
    return _bash(cmd, text, **kw)["test_runs"]


def test_pytest_plain_passes():
    (run,) = _runs("cd /work/Orchard && uv run pytest -q", PYTEST_PASS)
    assert run == {"suite": "Orchard/pytest", "passed": True, "tests": 121,
                   "retries_allowed": None, "started_at": T0, "ended_at": T1, "failures": []}
    assert _bash("pytest -q", PYTEST_PASS)["test_suites"] == [
        {"code": "Orchard/pytest", "name": "Orchard pytest"}]


def test_pytest_names_its_failures_and_errors():
    (run,) = _runs("pytest", PYTEST_FAIL, is_error=True)
    assert (run["passed"], run["tests"]) == (False, 44)
    assert run["failures"] == [
        {"test": "tests/test_fruit.py::test_a_pear_is_ripe", "attempts": 1, "flaky": False},
        {"test": "tests/test_basket.py::test_weight", "attempts": 1, "flaky": False}]


def test_pytest_on_xdist():
    (run,) = _runs("pytest -n 8 -v", PYTEST_XDIST)
    assert (run["passed"], run["tests"]) == (False, 300)
    assert [f["test"] for f in run["failures"]] == ["tests/test_tree.py::test_sheds[autumn]"]


def test_pytest_in_the_detect_flakes_mode():
    (run,) = _runs("pytest", PYTEST_FLAKES, is_error=True)
    assert (run["passed"], run["tests"]) == (False, 122)
    got = {f["test"].rsplit("::", 1)[1]: (f["attempts"], f["flaky"]) for f in run["failures"]}
    assert got == {"test_a_plum_rots": (1, False), "test_a_fig_dries": (1, False),
                   "test_an_apple_falls": (2, True)}
    (run,) = _runs("pytest --reruns 2", PYTEST_FLAKES, is_error=True)
    assert run["retries_allowed"] == 2


def test_pytest_reruns_shown_give_the_retries_and_the_attempts():
    text = ("tests/test_a.py::test_x RERUN\ntests/test_a.py::test_x RERUN\n"
            "tests/test_a.py::test_x FAILED\n"
            "FAILED tests/test_a.py::test_x - failed every attempt\n"
            "1 failed, 9 passed, 2 rerun in 0.50s\n")
    (run,) = _runs("pytest -v", text)
    assert run["retries_allowed"] == 2
    assert run["failures"] == [{"test": "tests/test_a.py::test_x", "attempts": 3,
                                "flaky": False}]
    no_lines = "FAILED tests/test_a.py::test_x - failed every attempt\n" \
               "1 failed, 9 passed, 2 rerun in 0.50s\n"
    (run,) = _runs("pytest", no_lines)
    assert run["retries_allowed"] == 2 and run["failures"][0]["attempts"] == 3


def test_playwright_failed_flaky_and_the_run_red():
    (run,) = _runs("cd frontend && pnpm exec playwright test", PLAYWRIGHT_RED, is_error=True)
    assert (run["suite"], run["passed"], run["tests"]) == ("Orchard/playwright", False, 132)
    assert run["retries_allowed"] == 2
    assert run["failures"] == [
        {"test": "tests/orchard/trees.spec.ts › Trees › a felled tree goes", "attempts": 3,
         "flaky": False},
        {"test": "tests/orchard/fruit.spec.ts › Fruit › a ripe pear is picked", "attempts": 2,
         "flaky": True}]


def test_playwright_green_and_its_retries_flag():
    (run,) = _runs("npx playwright test --retries=1", PLAYWRIGHT_GREEN)
    assert (run["passed"], run["tests"], run["retries_allowed"]) == (True, 12, 1)
    flaky_only = PLAYWRIGHT_RED.replace("  1 failed\n    [chromium] › tests/orchard/trees.spec.ts"
                                        ":44:5 › Trees › a felled tree goes\n",
                                        "").replace("  🔁 The run is red", "  done")
    (run,) = _runs("npx playwright test", flaky_only)
    assert run["passed"]                        # a flake alone passes a run that is not red


def test_vitest():
    (run,) = _runs("npm test", VITEST_RED, is_error=True)
    assert (run["suite"], run["passed"], run["tests"]) == ("Orchard/vitest", False, 101)
    assert run["failures"] == [{"test": "tests/unit/basket.test.ts > Basket > weighs its fruit",
                                "attempts": 1, "flaky": False}]


def test_go_test_counts_its_packages_or_with_v_its_tests():
    (run,) = _runs("cd /work/Orchard/sidecar && go test ./...", GO_PLAIN, is_error=True)
    assert (run["suite"], run["passed"], run["tests"]) == ("Orchard/go", False, 3)
    assert run["failures"] == [{"test": "example.org/orchard/prune.TestPruneKeepsTheTrunk",
                                "attempts": 1, "flaky": False}]
    (run,) = _runs("go test -v ./soil", GO_VERBOSE)
    assert (run["passed"], run["tests"]) == (False, 3)
    assert [f["test"] for f in run["failures"]] == ["example.org/orchard/soil.TestSoil"]
    (run,) = _runs("go test ./...", "ok  \texample.org/orchard/rows\t1.490s\n")
    assert (run["passed"], run["tests"]) == (True, 1)


def test_node_test():
    (run,) = _runs("npm test", NODE)
    assert (run["suite"], run["passed"], run["tests"]) == ("Orchard/node", True, 14)


def test_a_grep_of_a_log_is_read_without_its_line_numbers():
    text = "".join(f"{n}:{ln}\n" for n, ln in enumerate(PYTEST_FAIL.splitlines(), 300))
    (run,) = _runs("pytest > /tmp/p.log 2>&1; grep -n 'FAILED\\|passed' /tmp/p.log", text)
    assert (run["tests"], len(run["failures"])) == (44, 2)


def test_a_coloured_summary_is_read_without_its_colours():
    text = ("\x1b[31mFAILED\x1b[0m tests/test_a.py::\x1b[1mtest_x\x1b[0m - assert 0\n"
            "\x1b[31m\x1b[1m1 failed\x1b[0m, \x1b[32m14 passed\x1b[0m\x1b[31m in 0.21s\x1b[0m\n")
    (run,) = _runs("uv run pytest --color=yes", text)
    assert (run["passed"], run["tests"]) == (False, 15)
    assert run["failures"][0]["test"] == "tests/test_a.py::test_x"


def test_two_runners_in_one_call_are_two_runs_and_one_runner_twice_is_one():
    runs = _runs("pytest -q && go test ./...", PYTEST_PASS + GO_PLAIN, is_error=True)
    assert [(r["suite"], r["passed"]) for r in runs] == [("Orchard/pytest", True),
                                                        ("Orchard/go", False)]
    (run,) = _runs("pytest a && pytest b", PYTEST_PASS + PYTEST_FAIL)
    assert (run["tests"], run["passed"], len(run["failures"])) == (165, False, 2)


def test_no_summary_no_background_run_no_test_run():
    assert _runs("pytest", "ERROR: file or directory not found: tests/x\n", is_error=True) == []
    out = _bash("pytest > /tmp/p.log 2>&1", BG_RESULT, background=True)
    assert out["test_runs"] == [] and out["command_class"] == "test_suite"
    assert _runs("tail -5 /tmp/p.log", PYTEST_PASS) == []       # no test suite ran here


# -- kc project test ------------------------------------------------------------

KC_LINT_AND_TEST = """\
backend: cexec toolbox uv run ruff check .    [FAILED]
    E501 line too long
full output: /tmp/kc/project/lint-20261115T095900Z-4240.log
backend: cexec toolbox uv run pytest    [  OK  ]
    75 passed in 12.31s
backend: cexec toolbox uv run mypy .    [  OK  ]
full output: /tmp/kc/project/test-20261115T100000Z-4242.log
"""


def test_kc_project_test_is_one_run_per_component():
    runs = _runs("cd /work/Orchard && timeout 900 kc project test", KC_TWO, is_error=True)
    got = [(r["suite"], r["passed"], r["tests"]) for r in runs]
    assert got == [("Orchard/backend/test", True, 75), ("Orchard/frontend/test", False, 41),
                   ("Orchard/sidecar/test", True, 2)]
    assert runs[1]["failures"][0]["test"] == \
        "tests/orchard/trees.spec.ts › Trees › a felled tree goes"
    out = _bash("kc project test", KC_TWO, is_error=True)
    assert out["test_suites"][0] == {"code": "Orchard/backend/test", "name": "Orchard backend test"}
    assert out["events"] == [{"kind": "gate_red", "at": T1, "detail": "test"}]


def test_kc_a_lint_beside_the_test_is_no_test_run_and_no_red():
    (run,) = _runs("kc project lint --project backend; kc project test --project backend",
                   KC_LINT_AND_TEST)
    assert (run["suite"], run["passed"], run["tests"]) == ("Orchard/backend/test", True, 75)


def test_kc_a_failed_command_without_a_summary_reds_its_component():
    text = ("backend: cexec toolbox uv run pytest    [  OK  ]\n    75 passed in 12.31s\n"
            "backend: cexec toolbox uv run vulture app    [FAILED]\n    app/x.py:3: unused\n"
            "full output: /tmp/kc/project/test-20261115T100000Z-1.log\n")
    (run,) = _runs("kc project test --project backend", text, is_error=True)
    assert (run["passed"], run["tests"]) == (False, 75)


def test_kc_a_tail_that_cut_the_component_line_takes_the_command_s_project():
    text = "    ============ 2743 passed, 2141 warnings in 282.37s (0:04:42) ============\n" \
           "full output: /tmp/kc/project/test-20261115T100000Z-87913.log\n"
    (run,) = _runs("kc project test --project backend 2>&1 | tail -2", text)
    assert (run["suite"], run["tests"]) == ("Orchard/backend/test", 2743)
    assert _runs("kc project test 2>&1 | tail -2", text) == []   # which component: unknown


def test_kc_a_component_with_no_summary_has_no_run():
    text = "manual: cexec toolbox mkdocs build --strict    [  OK  ]\n" \
           "full output: /tmp/kc/project/test-20261115T100000Z-2.log\n"
    assert _runs("kc project test --project manual", text) == []


def test_kc_test_counts_are_the_driver_s_reading_of_its_gate_log():
    """D7: the driver counts a gate's and a sweep's tests from its own log, per component."""
    assert labeller_summaries.kc_test_counts(KC_TWO) == [
        {"component": "backend", "tests": 75, "passed": True},
        {"component": "frontend", "tests": 41, "passed": False},
        {"component": "sidecar", "tests": 2, "passed": True}]
    assert labeller_summaries.kc_test_counts(KC_LINT_AND_TEST) == [
        {"component": "backend", "tests": 75, "passed": True}]
    cut = "    ===== 2743 passed in 282.37s =====\n" \
          "full output: /tmp/kc/project/test-20261115T100000Z-87913.log\n"
    assert labeller_summaries.kc_test_counts(cut, "backend") == [
        {"component": "backend", "tests": 2743, "passed": True}]
    assert labeller_summaries.kc_test_counts(cut) == []
    coloured = "\x1b[1mbackend: cexec toolbox uv run pytest    [  OK  ]\x1b[0m\n" \
               "    75 passed in 12.31s\n"
    assert labeller_summaries.kc_test_counts(coloured) == [{"component": "backend", "tests": 75,
                                                            "passed": True}]
    assert labeller_summaries.kc_test_counts("nothing to see\n", "backend") == []


def test_kc_a_component_of_an_app_is_a_suite_of_its_own():
    """Its tests are its own, and never go to the component above it that has no colon."""
    out = _bash("cd /work/Orchard && kc project test", kc_apps(), is_error=True)
    assert [(r["suite"], r["passed"], r["tests"], r["started_at"], r["ended_at"])
            for r in out["test_runs"]] == [
        ("Orchard/rows/test", True, 2, T0, T1),
        ("Orchard/core:backend/test", True, 12, T0, T1),
        ("Orchard/core:web/test", False, 15, T0, T1)]
    assert out["test_suites"][1] == {"code": "Orchard/core:backend/test",
                                     "name": "Orchard core:backend test"}
    # and with none above it: the same two
    alone = kc_apps("core:backend", "core:web")
    assert [(r["suite"], r["tests"]) for r in _runs("kc project test", alone)] == [
        ("Orchard/core:backend/test", 12), ("Orchard/core:web/test", 15)]
    assert labeller_summaries.kc_test_counts(kc_apps()) == [
        {"component": "rows", "tests": 2, "passed": True},
        {"component": "core:backend", "tests": 12, "passed": True},
        {"component": "core:web", "tests": 15, "passed": False}]
    # the name is whole, whatever number of colons it has
    unit = kc_apps("core:web").replace("core:web: ", "core:web:unit: ")
    assert labeller_summaries.kc_test_counts(unit) == [
        {"component": "core:web:unit", "tests": 15, "passed": False}]


def test_kc_s_mark_reds_a_component_of_an_app_that_the_command_names():
    for component, tests, passed in (("core:web", 15, False), ("core:backend", 12, True)):
        text = kc_apps(component)
        out = _bash(f"kc project test --project {component}", text, is_error=not passed)
        (run,) = out["test_runs"]
        assert (run["suite"], run["tests"], run["passed"]) == (
            f"Orchard/{component}/test", tests, passed)
        assert labeller_summaries.kc_test_counts(text, component) == [
            {"component": component, "tests": tests, "passed": passed}]


def test_kc_a_line_that_names_a_place_in_a_file_is_no_component():
    """As mypy ends one: in a red command's output it stands at the line's start, as a head does."""
    text = kc_apps("core:web").replace(
        "15 passed", 'web.py:3: error: Name "y" is not defined  [name-defined]\n15 passed')
    assert labeller_summaries.kc_test_counts(text) == [
        {"component": "core:web", "tests": 15, "passed": False}]


def test_kc_a_line_numbered_by_grep_names_no_component():
    """`2:backend: …` is no part `backend` of an app `2`."""
    for text in (KC_TWO, kc_apps()):
        lines = [f"{n}:{ln}\n" for n, ln in enumerate(text.splitlines(), 1)]
        assert _runs("kc project test > /tmp/t.log; grep -n '' /tmp/t.log", "".join(lines)) == []


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
