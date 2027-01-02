"""Tests for run_delivery_reds.py: a red of Delivery's gate held against the one that the full test
run noted, and what the tests that a build listed as red come to here.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
import kc_environment  # noqa: E402
import red_run  # noqa: E402
from testkit_delivery import FOLLOW, T1, T2, BuildLoop, door, fixer, lists_red, quiet  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_fixes import FixesLoop, fixes_world, ruled_fix  # noqa: E402
from testkit_gate import COVERAGE_BAR  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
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


class Suites(BuildLoop):
    """BuildLoop whose components each have a run of their own: `each` is
    {component: (outcome, the tests it lists as red, or None for one that
    leaves no list, how many tests it counts, or its summary)}."""

    each = {}

    def _sweep_exec(self, argv, root, log_path, env=None):
        name = argv[4]
        self.did.append(f"tests {name}")
        outcome, reds, count = self.each[name]
        Path(log_path).write_text(
            count if isinstance(count, str) else
            f"{count} passed in 0.10s\n" if count else "ran\n")
        if reds is not None:
            Path(env["DEV_FAILED_TESTS"]).write_text(
                "".join(f"{name}\n" for name in reds))
        return outcome, None


def build_rows(each, *tests, plan="", manifest=True):
    """What a build of App that listed `tests` comes to here."""
    with door(loop=Suites, ahead=("App",), plan=plan) as d, patched(
            kc_environment, load_project_dirs=lambda cwd: dict.fromkeys(
                each, Path(cwd))):
        d.r.each, d.r.project_dirs = each, dict.fromkeys(each, d.app)
        if not manifest:
            (d.app / ".kubecoder" / "project.yaml").unlink()
        own = d.slice_dir / "follow"
        own.mkdir()
        log = d.slice_dir / "follow.log"
        log.write_text("red\n")
        failed_tests.failed_tests_path(log, None).write_text(
            "".join(f"{name}\n" for name in tests))
        rows = quiet(lambda: d.r._build_rows(
            d.app, d.head(d.app), {"log": str(log), "dir": str(own)}, "r1"))
        return rows, d.r.did


def test_a_component_that_reads_neither_variable_does_not_spoil_the_rerun():
    [row], _ = build_rows({"app": ("green", [], 1),
                           "collector": ("green", None, 0)}, T1)
    assert red_run.passed_again(row) and row["build"]["why"] is None


def test_a_listed_test_nothing_here_ran_did_not_pass():
    for each, tests, why in (
            ({"app": ("green", [], 0)}, (T1,),
             "no run here shows that a component has them"),
            ({"app": ("green", [], 1), "collector": ("green", None, 0)},
             (T1, T2), "1 of the 2 it listed ran here, and passed"),
            ({"app": ("green", [], 1), "web": ("red", None, 3)}, (T1, T2),
             "1 of the 2 it listed ran here, and passed; web's run left no "
             "DEV_FAILED_TESTS list"),
            # what a run counts is not what it passed, nor each test's turn
            ({"app": ("green", [], "2 skipped in 0.10s")}, (T1, T2),
             "no run here shows that a component has them"),
            ({"app": ("green", [], " Test Files  1 passed | 3 skipped (4)\n"
                      "      Tests  1 passed | 240 skipped (241)")}, (T1, T2),
             "1 of the 2 it listed ran here, and passed"),
            ({"app": ("green", [], 5)}, (T1, T2),
             "the runs here counted 5 passes for the 2 it listed, which does "
             "not say that each ran")):
        [row], _ = build_rows(each, *tests)
        assert row["build"]["why"] == why and not red_run.passed_again(row)


def test_the_components_that_ran_a_builds_tests_are_kept_with_their_logs():
    """The link was to the first one's that was green, which had none of them
    (AIWF-444)."""
    [row], _ = build_rows({"app": ("green", [], 0), "site": ("green", None, 9),
                           "web": ("green", [], 1)}, T1)
    [ran] = row["build"]["ran"]
    assert (ran["component"], ran["tests"]) == ("web", 1)
    assert Path(ran["log"]).name == "App_web_test.log" == Path(
        row["rerun"]["log"]).name
    assert row["build"]["stages"] == []
    # those that ran fewer than it listed too, and none of a red that shows
    [row], _ = build_rows({"app": ("green", [], 1), "web": ("green", [], 0)},
                          T1, T2)
    assert [ran["component"] for ran in row["build"]["ran"]] == ["app"]
    assert "rerun" not in row
    [row], _ = build_rows({"app": ("green", [], 1), "web": ("red", [T2], 1)},
                          T1, T2)
    assert row["component"] == "web" and "ran" not in row["build"]


def test_a_suite_the_plan_waives_is_not_run_for_a_build():
    waived = "## Driver rulings\n\n- gate web — none — its stage is gone"
    [row], did = build_rows({"app": ("green", [], 1), "web": ("red", [T2], 1)},
                            T1, T2, plan=waived)
    assert did == ["tests app"] and row["component"] is None
    assert "web's tests are waived by the plan" in row["build"]["why"]


def test_a_red_build_of_a_repo_with_no_manifest_is_routed():
    [row], did = build_rows({"app": ("green", [], 1)}, T1, manifest=False)
    assert not did and "no kc manifest" in row["build"]["why"]
    with door(loop=BuildLoop, ahead=("Deploy",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red()]}) as d:
        (d.deploy / ".kubecoder" / "project.yaml").unlink()
        sh(d.deploy, "commit", "-qam", "no manifest")
        d.stops("delivery_red")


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
