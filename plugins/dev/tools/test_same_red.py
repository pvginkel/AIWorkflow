"""Tests for same_red.py: what a red is known by, and which two are the same one.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_same_red.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import same_red  # noqa: E402
from failed_tests import failed_tests_path  # noqa: E402

APP, T1, T2, T3 = "/work/App", "a.spec › adds", "b.spec › sorts", "c.spec › waits"


def build(*tests, stages=(), component=None, **more):
    """A build's row: its listed tests, which went red again in `component`."""
    return {"repo": APP, "component": component, "verb": "test", "log": "/logs/follow.log",
            "build": {"tests": list(tests), "stages": list(stages), **more},
            **({"rerun": {"tests": [{"test": t, "tree": "red"} for t in tests]}}
               if component else {})}


def kept(row):
    """What a red phase keeps of a row."""
    return {**{k: row[k] for k in ("repo", "component", "verb")}, "on": same_red.red_on(row)}


def suite_red(*tests, component="app", log="/logs/none.log"):
    """A red of the full test run or of the gate, as a red phase keeps it."""
    return {"repo": APP, "component": component, "verb": "test", "on": {"tests": list(tests)}}


def test_a_builds_red_is_its_tests_or_the_stages_of_one_that_lists_none():
    for had, row, is_same in (
            (build(T1), build(T1), True),
            (build(T1), build(T2), False),
            (build(T1, T2), build(T2), True),
            (build(T1, T2), build(T2, T3), True),       # one of them came back
            (build(T1, component="app"), build(T1, component="app"), True),
            (build(T1, component="app"), build(T2, component="app"), False),
            (build(T1, component="app"), build(T1), True),      # passes here now
            (build(T1), build(T1, component="app"), True),
            # one that lists its tests and one that lists none, either way round
            (build(), build(T1), False),
            (build(T1), build(), False),
            (build(stages=["image"]), build(T1, stages=["suite"]), False),
            (build(stages=["suite"]), build(T1, stages=["suite"]), False),
            (build(T1, stages=["suite"]), build(stages=["suite"]), False),
            # and two that list none
            (build(stages=["image"]), build(stages=["image"]), True),
            (build(stages=["image"]), build(stages=["suite"]), False),
            (build(stages=["image", "suite"]), build(stages=["suite"]), True),
            (build(stages=["image"]), build(), False),
            (build(), build(stages=["image"]), False),
            (build(), build(), True)):
        assert same_red.same(kept(had), row) is is_same, (had, row)
        assert same_red.same(had, row) is is_same, "a row, as what was kept of one"


def test_two_suites_that_both_showed_their_red_are_two_whatever_it_is_called():
    """Two components can have a test of one name."""
    assert not same_red.same(kept(build(T1, component="app")), build(T1, component="web"))
    other = {**build(T1), "repo": "/work/Deploy"}
    assert not same_red.same(kept(build(T1)), other)


def test_a_builds_red_is_held_against_a_suites_by_its_tests_too():
    """Of the full test run or the gate, whichever of the two came first."""
    for named, row, is_same in (
            ((T1,), build(T1, component="app"), True),
            ((T1,), build(T2, component="app"), False),
            ((T1,), build(T1), True),
            ((T1,), build(T2), False),
            ((), build(T1, component="app"), False),
            ((T1,), build(stages=["suite"]), False),
            ((), build(), False)):
        assert same_red.same(suite_red(*named), row) is is_same, (named, row)
        assert same_red.same(kept(row), suite_red(*named)) is is_same, (row, named)


def test_two_reds_of_which_neither_is_a_builds_are_their_suites():
    """So is anything held against what an older plugin kept."""
    assert same_red.same(suite_red(T1), suite_red(T2))
    assert not same_red.same(suite_red(T1), suite_red(T1, component="web"))
    old = {"repo": APP, "component": None, "verb": "test", "evidence": ["- the build"]}
    assert same_red.red_on(old) is None
    assert same_red.same(old, build(T1)) and same_red.same(old, build(stages=["image"]))
    assert not same_red.same(old, build(T1, component="app"))
    assert same_red.beside([old], build(T1)) == ""


def test_a_suites_red_is_what_both_its_runs_listed():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "App_app_test.log"
        row = {"repo": APP, "component": "app", "verb": "test", "log": str(log)}
        assert same_red.red_on(row) == {"tests": []}
        failed_tests_path(log, "app").write_text(f"{T1}\n{T2}\n")
        assert same_red.red_on(row) == {"tests": [T1, T2]}
        row["rerun"] = {"outcome": "red", "reds": [T2, T3]}
        assert same_red.red_on(row) == {"tests": [T1, T2, T3]}
        row["rerun"]["reds"] = None
        assert same_red.red_on(row) == {"tests": [T1, T2]}
        assert same_red.red_on({**row, "verb": "lint", "rerun": None}) == {"tests": []}


def test_a_run_of_an_older_plugin_has_no_stages_and_says_so_of_nothing():
    row = build(T1)
    del row["build"]["stages"]
    assert same_red.red_on(row) == {"tests": [T1], "stages": []}
    assert same_red.ran_in(row) is None


def test_what_no_phase_was_for_is_said():
    def said(had, row):
        return same_red.beside([kept(was) for was in had], row)
    assert said([build(T1)], build(T1)) == ""
    assert said([build(T1, T2)], build(T2)) == ""
    assert said([build(T1)], build(T1, T2, T3)) == \
        f" No phase was for `{T2}`, `{T3}`, red beside it."
    assert said([build(T1), build(T2)], build(T1, T2)) == ""
    assert said([build(stages=["image"])], build(stages=["image", "suite"])) == \
        " No phase was for `suite`, red beside it."
    assert said([build()], build()) == (
        " Neither build named a test or a stage, so nothing says that it is the same red.")
    assert said([], build(T1)) == ""
    # the full test run's among themselves are their suite, and nothing more is said
    assert same_red.beside([suite_red(T1)], suite_red(T2)) == ""


def test_the_component_of_a_red_that_passes_here_is_the_one_that_ran_it_all():
    def ran(*counts):
        return [{"component": name, "tests": n, "log": f"/logs/{name}.log", "duration_s": 1}
                for name, n in counts]
    for tests, counts, component in (
            ((T1,), [("web", 1)], "web"),
            ((T1, T2), [("web", 2)], "web"),
            ((T1, T2), [("web", 6)], "web"),            # each of them three times
            ((T1, T2), [("web", 1)], None),             # the other is somebody's
            ((T1, T2), [("app", 1), ("web", 1)], None),
            ((T1,), [], None)):
        assert same_red.ran_in(build(*tests, ran=ran(*counts))) == component, (tests, counts)
    assert same_red.ran_in(build(T1, component="app")) is None
    assert same_red.ran_in(suite_red(T1)) is None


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
