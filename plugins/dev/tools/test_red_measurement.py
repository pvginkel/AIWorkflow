"""Tests for red_measurement — the words that say whose a red is.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_measurement.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import red_measurement  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import APP_TEST  # noqa: E402


def test_the_measurement_says_whose_each_red_is():
    say = red_measurement.measurement_sentence
    sha = "abc123def4567890"
    cmd = "kc project test --project frontend"
    assert say(cmd, "red", "green", sha) == (
        f"`{cmd}` went red in 2 of 2 runs on the tree (the gate and its "
        "re-gate) and green on the merge base abc123def456: the phase's red. "
        "A test the phase added has no run on the base to compare, and is "
        "the phase's by that alone.")
    assert say(cmd, "green", "green", sha).endswith(
        "red in 1 of 2 runs on the tree (the gate and its re-gate) and green "
        "on the merge base abc123def456: the phase's red until a measurement "
        "of the failing tests alone shows otherwise.")
    assert say(cmd, "red", "red", sha).endswith(
        "and red on the merge base abc123def456 too: older than the phase by "
        "this measurement.")
    assert say(cmd, "red", "not_run", sha).endswith(
        "could not be run on the merge base abc123def456: the phase's red, "
        "with no base run to weigh it.")
    assert say("heads-are-one", "red", None, sha).endswith(
        "and has no run on the merge base: what it checks is the phase's "
        "diff, so its red is the phase's.")
    text = red_measurement.measurement_text(
        [cmd], {cmd: "red"}, {cmd: "green"}, sha,
        {"gate": "/g.log", "regate": "/r.log", "base": None})
    assert text.endswith("Their output: the gate's in /g.log, the re-gate's "
                         "in /r.log.")


def test_the_measurement_names_the_selection_over_a_red_test_alone():
    """A red lint has no selection to read of."""
    over = {"changed": "/o/c.txt", "named": "/o/n.txt"}

    def text(cmd):
        return red_measurement.measurement_text([cmd], {cmd: "red"}, {cmd: "green"},
                                                "base123", {}, None, over)

    assert text(APP_TEST).endswith(
        " The gate runs a selection of the project's tests: what its test "
        "command runs with DEV_CHANGED_FILES=/o/c.txt and "
        "DEV_NAMED_TESTS=/o/n.txt. \"Whole\", above, is that selection, not "
        "every test.")
    assert "selection" not in text(f"kc project lint --project {PROJECT}")


def test_a_red_is_placed_older_only_where_every_command_is():
    """On its failing tests alone, or whole on the base by the same tests. A
    red there that nothing tells from the tree's places nothing."""
    alone = {"a": {"placed": "older"}}
    for red, reruns, base, older in (
            (["a"], alone, {}, True),
            (["a", "b"], alone, {"b": "red"}, True),
            (["b"], {}, {"b": "red"}, True),
            (["a", "b"], alone, {"b": "green"}, False),
            (["b"], {}, {"b": "unread"}, False),
            (["b"], {}, {"b": "other_red"}, False),
            # a check with no run on the base
            (["a", "c"], alone, {}, False),
            (["a"], {"a": {"placed": "phase"}}, {}, False),
            (["a"], {"a": {"placed": "suite_only"}}, {}, False)):
        assert red_measurement.placed_older(
            {"red": red, "reruns": reruns, "base": base}) is older, (red, base)


def test_a_dispatch_is_told_of_a_green_since_only_where_there_is_one():
    m = {"text": "It went red.", "logs": {"gate": "/1", "regate": None}}
    assert red_measurement.measurement_told(m) == "It went red."
    m["logs"]["resumed"] = "/3"
    said = red_measurement.measurement_told(m)
    assert said.startswith("It went red. The run was then stopped ")
    assert "(its output: /3)" in said and "That green is no fix" in said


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
