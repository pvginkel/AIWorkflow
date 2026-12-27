"""Tests for failed_tests — a red held against the base's by the tests it lists, and the
variables a project's test command gets.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_failed_tests.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
import gate_commands  # noqa: E402
import gate_output  # noqa: E402
import labeller_summaries  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import APP_TEST, COVERAGE_BAR, GOLDEN_EXIT  # noqa: E402
from testkit_slice import T_OLD, T_SORT, component_argv, kc_said, lint_argv, pytest_red  # noqa: E402

NOT_COLLECTED = ("ERROR tests/test_list.py",
                 "!!!! Interrupted: 1 error during collection !!!!",
                 "==== 1 error in 0.07s ====")


def tree_run_of(*runs, cmd=APP_TEST):
    """`tree_run` over the tree's runs of `cmd`, each (the list it left, what
    it printed)."""
    component = (gate_commands.gate_cmd_key(cmd.split()))[0]
    with tempfile.TemporaryDirectory() as tmp:
        logs, counts = [], []
        for n, (names, printed) in enumerate(runs):
            logs.append(Path(tmp) / f"gate_r{n}.log")
            logs[-1].write_text(printed)
            if names is not None:
                failed_tests.failed_tests_path(logs[-1], component).write_text(
                    "".join(f"{name}\n" for name in names))
            counts.append(gate_output._test_counts(logs[-1], 0, None, component)
                          or [])
        return failed_tests.tree_run(cmd, logs, counts,
                                     gate_output.tests_named(logs[0]))


def test_a_red_on_the_base_is_the_trees_only_where_the_tests_say_so():
    """The base's whole run against the tree's, by the two lists, the two
    summaries, and whether it ran a test at all. Where neither side names a red
    test, nothing tells the two apart: `unread`, which is neither."""
    app, bare = PROJECT, "kc project test"
    red = kc_said(app, "FAILED", *pytest_red(T_SORT))
    green = kc_said(app, "  OK  ", "==== 88 passed in 80.1s ====")
    exits = kc_said(app, "FAILED", *GOLDEN_EXIT)
    silent = kc_said(app, "FAILED", "BUILD FAILED in 3s")
    bar = kc_said(app, "FAILED", *COVERAGE_BAR)
    counts = kc_said(app, "FAILED", "==== 1 failed, 87 passed in 80.1s ====")

    def on_base(tree, names, printed, cmd=APP_TEST):
        component = gate_commands.gate_cmd_key(cmd.split())[0]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "base.log"
            log.write_text(printed)
            return failed_tests.red_on_base(
                tree_run_of(*tree, cmd=cmd), names,
                gate_output.tests_named(log),
                [c["component"] for c in gate_output._test_counts(
                    log, 0, None, component) or () if c["tests"]])

    none_ran = kc_said(app, "FAILED", "==== no tests ran in 0.01s ====")
    two = [(None, kc_said("api", "  OK  ", "==== 9 passed in 1.0s ====")
            + red), (None, green)]
    for tree, names, printed, cmd, said in (
            # a project that lists nothing: by what its runner prints
            ([(None, red), (None, green)], None, exits, APP_TEST,
             "no_test_ran"),
            ([(None, red)], None, none_ran, APP_TEST, "no_test_ran"),
            ([(None, exits), (None, green)], None, exits, APP_TEST,
             "no_test_ran"),
            ([(None, red)], None, kc_said(app, "FAILED", *NOT_COLLECTED),
             APP_TEST, "other_red"),
            ([(None, red)], None, kc_said(app, "FAILED", *pytest_red(T_OLD)),
             APP_TEST, "other_red"),
            ([(None, red)], None, kc_said(
                app, "FAILED", *pytest_red(T_OLD, T_SORT)), APP_TEST, "red"),
            ([(None, exits), (None, green)], None, red, APP_TEST,
             "other_red"),
            # one run names its reds, and the other ran its tests and names
            # none: red on its coverage bar
            ([(None, red)], None, bar, APP_TEST, "other_red"),
            ([(None, bar), (None, bar)], None, red, APP_TEST, "other_red"),
            # no run names one: nothing it prints is read, or its counts alone
            ([(None, silent), (None, silent)], None, silent, APP_TEST,
             "unread"),
            ([(None, counts), (None, counts)], None, counts.replace(
                "1 failed", "2 failed"), APP_TEST, "unread"),
            ([(None, bar), (None, bar)], None, bar, APP_TEST, "unread"),
            # a project that lists its reds
            ([([T_SORT], "")], [T_SORT, T_OLD], "", APP_TEST, "red"),
            ([([T_SORT, T_OLD], "")], [T_OLD], "", APP_TEST, "other_red"),
            ([([T_SORT], "")], [], "", APP_TEST, "other_red"),
            ([([], "")], [T_OLD], "", APP_TEST, "other_red"),
            ([([], "")], [], "", APP_TEST, "unread"),
            ([([T_SORT], "")], None, silent, APP_TEST, "no_test_ran"),
            ([(None, ""), ([], "")], None, "", APP_TEST, "no_test_ran"),
            ([([T_SORT], red)], [], none_ran, APP_TEST, "no_test_ran"),
            # a base from before the project listed any: by what it prints
            ([([T_SORT], red)], None, red, APP_TEST, "red"),
            ([([T_SORT], red)], None, kc_said(
                app, "FAILED", *pytest_red(T_OLD)), APP_TEST, "other_red"),
            ([([T_SORT], red)], None, bar, APP_TEST, "other_red"),
            # its summary names one, and here the list alone does: no two names
            # to compare
            ([([T_SORT], counts)], None, red, APP_TEST, "unread"),
            # the bare command: the component that went red has to have run
            (two, None, kc_said("api", "FAILED", *pytest_red(T_OLD)) + exits,
             bare, "no_test_ran"),
            (two, None, kc_said("api", "  OK  ", "==== 9 passed in 1.0s ====")
             + red, bare, "red")):
        assert on_base(tree, names, printed, cmd) == said, (names, printed)
    # a reading that fails is none, and never fails the run
    def raises(_text):
        raise ValueError("no summary")

    with tempfile.TemporaryDirectory() as tmp, \
            patched(labeller_summaries, parse_test_summaries=raises):
        log = Path(tmp) / "gate.log"
        log.write_text(red)
        assert gate_output.tests_named(log) == set()


def test_a_listed_test_is_an_opaque_line():
    """Trailing whitespace and blank lines go, a name twice is one test, and
    nothing else of a line is read: leading spaces, separators and what looks
    like a line end to Python's splitlines are the name's."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "list.txt"
        assert failed_tests.read_failed_tests(path) is None
        path.write_text("")
        assert failed_tests.read_failed_tests(path) == []
        path.write_bytes("  a › b, c\t\r\n\n   \nx\x0cy\u2028z \n  a › b, c\n"
                         "last".encode())
        assert failed_tests.read_failed_tests(path) == [
            "  a › b, c", "x\x0cy\u2028z", "last"]
        path.write_bytes(b"caf\xe9\n")
        assert len(failed_tests.read_failed_tests(path)) == 1


def test_a_run_of_the_failing_tests_alone_is_never_given_a_selection():
    """Whoever asks: the list wins, and only a `kc project test` gets
    either."""
    over = {"changed": "/o/c.txt", "named": "/o/n.txt"}
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "x.log"
        argv = component_argv(PROJECT)
        given = str(Path(tmp) / f"x_{PROJECT}_failed-tests.txt")
        assert failed_tests.failed_tests_env(argv, log_path, selection=over) == {
            "DEV_FAILED_TESTS": given, "DEV_CHANGED_FILES": "/o/c.txt",
            "DEV_NAMED_TESTS": "/o/n.txt"}
        assert failed_tests.failed_tests_env(
            argv, log_path, Path("/lists/one.txt"), over) == {
            "DEV_FAILED_TESTS": given, "DEV_RERUN_TESTS": "/lists/one.txt"}
        assert failed_tests.failed_tests_env(lint_argv(PROJECT), log_path,
                                             selection=over) is None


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
