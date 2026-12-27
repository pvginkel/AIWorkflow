"""Tests for run_delivery_reds.py: a red of Delivery's gate held against the one that the full test
run noted. What it makes of a red build is tested with Delivery's, in test_delivery.py.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_fixes import FixesLoop, fixes_world, ruled_fix  # noqa: E402
from testkit_gate import COVERAGE_BAR  # noqa: E402
from testkit_git import plain_git  # noqa: E402
from testkit_loop import ScriptedLoop  # noqa: E402
from testkit_slice import T_SORT, kc_said, make_slice, pytest_red  # noqa: E402


def test_a_noted_red_is_known_by_its_tests_or_by_nothing_that_tells_them_apart():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)

        def ran(name, *tests, listed=True, printed="ran\n"):
            log = slice_dir / f"{name}.log"
            log.write_text(printed)
            if listed:
                failed_tests.failed_tests_path(log, PROJECT).write_text(
                    "".join(f"{test}\n" for test in tests))
            return log
        first, again = ran("first", "a", "b"), ran("again", "c")
        bar, red = (kc_said(PROJECT, "FAILED", *said) for said in (
            COVERAGE_BAR, pytest_red(T_SORT)))
        for logs, now, known in (
                ([first, again], ran("n1", "a", "c"), True),
                ([first], ran("n2", "c"), False),
                ([first], ran("n3", "a", "c"), False),
                # a project that lists nothing: nothing tells them apart
                ([ran("bare", listed=False)], ran("n4", listed=False), True),
                ([], ran("n5", "a"), False),
                # by its runner's names, or red on its coverage bar alone,
                # which is no test's
                ([ran("bar", listed=False, printed=bar)],
                 ran("n6", listed=False, printed=bar), True),
                ([ran("bar", listed=False, printed=bar)],
                 ran("n7", listed=False, printed=red), False),
                ([ran("red", listed=False, printed=red)],
                 ran("n8", listed=False, printed=bar), False),
                ([ran("red", listed=False, printed=red)],
                 ran("n9", listed=False, printed=red), True)):
            r.state["noted_reds"] = [{
                "repo": str(repo), "component": PROJECT, "sweep": 1,
                "logs": list(map(str, logs))}]
            assert r._noted_again(repo, PROJECT, now, 0) is known, now
        assert not r._noted_again(Path(tmp) / "Other", PROJECT, first, 0)


def test_a_noted_red_is_read_where_the_closed_slices_folder_is_now():
    """The run kept its logs' paths, and closing the slice moved the folder: a
    log that is not found says nothing, and any red would pass for the noted
    one."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        log = w.slice_dir / "sweeps" / "r1" / "repo_app_test.log"
        log.parent.mkdir(parents=True)
        log.write_text("1 failed\n")
        failed_tests.failed_tests_path(log, PROJECT).write_text("test_old\n")
        was = w.specs / "slices" / w.slice_dir.name     # before it was closed
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        r.state = {"noted_reds": [{
            "repo": str(w.repo), "component": PROJECT, "sweep": 1,
            "logs": [str(was / log.relative_to(w.slice_dir))]}]}
        assert r._noted_red(w.repo, PROJECT)[0] == ["test_old"]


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
