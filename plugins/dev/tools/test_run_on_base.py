"""Tests for run_on_base.py: a red's commands on the merge base, in a worktree of its own.
"""

import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import kc_environment  # noqa: E402
import loop_git  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_environment import LOST_LINE  # noqa: E402
from testkit_gate import (  # noqa: E402
    APP_TEST,
    COVERAGE_BAR,
    GOLDEN_EXIT,
    base_add,
    base_tree,
    fixer_prompt,
    fixer_rows,
    outputs_of,
)
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import FIXED, PrintingLoop, listing_run, measurement, one_suite  # noqa: E402
from testkit_phase import gated_specs, specs_phase, specs_worktree  # noqa: E402
from testkit_script import FIXER_FIXES  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_SORT,
    component_argv,
    entries_in_full,
    flat,
    kc_said,
    load_state,
    make_slice,
    pytest_red,
)

# -- the merge base measured in a worktree of its own (AIWF-283) -------------
#
# The base was checked out in the phase's own tree, and the branch checked
# back out after: the gitignored build output the base's run made stayed in
# the tree, and the test-fixer's next preview-mode Playwright run, which
# serves the built `dist/`, measured the base's build (PilotApp slice 072
# P4). It runs in a linked worktree now, set up and removed after.

def watching_the_base(loop):
    """What the merge base's run did, in order — ("setup" | "cmd", cwd,
    whether a worktree stood there) — over the loop's own fakes."""
    seen = []
    setup, run = loop._base_setup_exec, loop._base_exec

    def watched(what, real):
        def call(argv, cwd, log_file, *env):
            seen.append((what, Path(cwd), (Path(cwd) / ".git").is_file()))
            return real(argv, cwd, log_file, *env)
        return call

    loop._base_setup_exec = watched("setup", setup)
    loop._base_exec = watched("cmd", run)
    return seen


def test_the_merge_base_is_measured_in_a_worktree_set_up_and_removed_after():
    """No checkout in the phase's tree: a worktree added detached and locked
    at the merge base from the phase's tree, `kc project setup` run bare in
    it before the command, the command run from it, and the worktree removed
    after — the base's log holding both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        seen = watching_the_base(r)
        assert run_to_exit(r) == 0 and not r.script
        work = base_tree(r)
        assert seen == [("setup", work, True), ("cmd", work, True)]
        assert r.base_setups == [(["kc", "project", "setup"], work)]
        assert r.base_runs == [(component_argv(PROJECT), work)]
        calls = r.fake_git.calls
        add = calls.index((repo, base_add(r)))
        removed = calls.index((repo, ("worktree", "remove", str(work))), add)
        assert calls[removed - 1] == (repo, ("worktree", "unlock", str(work)))
        assert not [c for _, c in calls[add:removed] if c[0] == "checkout"]
        assert not [c for _, c in r.fake_git.mutations("checkout")
                    if "--detach" in c or "base123" in c]
        assert not work.exists() and not r.fake_git.worktrees
        assert r.fake_git.branch_at.get(str(work)) == "HEAD"
        cmd = f"kc project test --project {PROJECT}"
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["base"] == {cmd: "green"} and m["older"] is False
        log = (outputs_of(r) / "measure_r1_base.log").read_text()
        assert log.index(f"=== `kc project setup` in {work}, the merge base "
                         "base123's worktree ===\nkc project setup: exit 0\n"
                         "\n=== setup: GREEN ===") \
            < log.index(f"=== `{cmd}` from {work}, on the merge base base123")
        assert (f"[P1] on the merge base base123: `{cmd}` GREEN "
                f"({outputs_of(r) / 'measure_r1_base.log'})") \
            in (slice_dir / "log.txt").read_text()


def test_the_merge_base_worktree_is_removed_when_its_command_times_out():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        stood = []

        def hangs(argv, cwd, log_file, env=None):
            stood.append((Path(cwd) / ".git").is_file())
            raise subprocess.TimeoutExpired(argv, driver_config.GATE_TIMEOUT)

        r._base_exec = hangs
        assert run_to_exit(r) == 0 and not r.script
        assert stood == [True]
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["base"] == {f"kc project test --project {PROJECT}": "timeout"}
        assert not base_tree(r).exists() and not r.fake_git.worktrees
    # and whatever else ends the run on the base goes through it too
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        target = types.SimpleNamespace(git_root=repo, work_root=repo,
                                       gate_cwd=repo)

        def breaks(argv, cwd, log_file, env=None):
            raise RuntimeError("the driver killed mid-run")

        r._base_exec = breaks
        with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
            try:
                r._base_run("1", target, "base123",
                            [f"kc project test --project {PROJECT}"],
                            Path(tmp) / "base.log")
            except RuntimeError:
                pass
            else:
                raise AssertionError("the run on the base did not raise")
        assert (repo, ("worktree", "remove", str(base_tree(r)))) \
            in r.fake_git.calls
        assert not base_tree(r).exists() and not r.fake_git.worktrees


def test_a_merge_base_setup_that_is_not_green_runs_no_command():
    """A red setup, one timed out and one that cannot start: every command
    `not_run`, none run, the worktree removed, and the log names the base's
    log. Exit 3, a repo that defines no setup, goes on."""
    cmd = f"kc project test --project {PROJECT}"
    for answer, said in (
            (1, "RED (exit 1)"),
            (subprocess.TimeoutExpired(["kc"], kc_environment.SETUP_TIMEOUT),
             f"timed out after {kc_environment.SETUP_TIMEOUT}s"),
            (OSError("kc: not found"), "could not run (kc: not found)")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                         V["review_signoff"], *TAIL],
                             repo_root=repo, gates=[False, True],
                             base_setup_rcs=[answer])
            assert run_to_exit(r) == 0 and not r.script, said
            assert r.base_setups == [(["kc", "project", "setup"],
                                      base_tree(r))]
            assert r.base_runs == []
            m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
            assert m["base"] == {cmd: "not_run"}
            assert "could not be run on the merge base" in fixer_prompt(r)
            assert not base_tree(r).exists() and not r.fake_git.worktrees
            base_log = outputs_of(r) / "measure_r1_base.log"
            assert (f"[P1] `kc project setup` {said} in the merge base "
                    f"base123's worktree {base_tree(r)} (output in "
                    f"{base_log}); `{cmd}` not run on it") \
                in (slice_dir / "log.txt").read_text()
            assert (f"=== setup {said}: no command run on the merge base ==="
                    in base_log.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True],
                         base_setup_rcs=[3])
        assert run_to_exit(r) == 0 and not r.script
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert "=== setup: nothing ran ===" \
            in (outputs_of(r) / "measure_r1_base.log").read_text()


def test_a_merge_base_that_cannot_be_added_as_a_worktree_is_no_measurement():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        r.fake_git.fails.add(base_add(r))
        assert run_to_exit(r) == 0 and not r.script
        assert r.base_setups == [] and r.base_runs == []
        cmd = f"kc project test --project {PROJECT}"
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["base"] == {cmd: "not_run"}
        assert "could not be run on the merge base" in fixer_prompt(r)
        assert (f"[P1] the merge base base123 not checked out in a worktree "
                f"at {base_tree(r)} — git worktree add --detach") \
            in (slice_dir / "log.txt").read_text()
        assert (f"=== the merge base base123 could not be checked out in a "
                f"worktree at {base_tree(r)}: ") \
            in (outputs_of(r) / "measure_r1_base.log").read_text()
        # whatever the add left is removed
        assert (repo, ("worktree", "remove", str(base_tree(r)))) \
            in r.fake_git.calls
        assert not base_tree(r).exists()


def test_a_lost_tool_on_the_merge_base_is_no_measurement():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        log_path = Path(tmp) / "base.log"

        def lost(argv, cwd, log_file, env=None):
            log_file.write(LOST_LINE)
            return 1

        r._base_exec = lost
        with open(log_path, "w") as log_file:
            assert r._base_cmd("kc project test", repo, "abc123", log_file,
                               log_path) == "oom_killed"
        assert ("on the merge base: cut short by a service killed for memory "
                "or a tool container lost") in log_path.read_text()
        r._base_exec = lambda argv, cwd, log_file, env=None: 1
        with open(log_path, "w") as log_file:
            assert r._base_cmd("kc project test", repo, "abc123", log_file,
                               log_path) == "red"


def test_a_leftover_merge_base_worktree_is_removed_before_the_add():
    """A killed driver's worktree at the path, or its registration alone
    where the folder is gone, is removed before the worktree is added."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        work = base_tree(r)
        work.mkdir(parents=True)
        (work / "stale").write_text("a killed driver's\n")
        stale = []
        run = r._base_exec

        def looks(argv, cwd, log_file, env=None):
            stale.append((Path(cwd) / "stale").exists())
            return run(argv, cwd, log_file, env)

        r._base_exec = looks
        assert run_to_exit(r) == 0 and not r.script
        assert stale == [False]
        calls = r.fake_git.calls
        assert calls.index((repo, ("worktree", "remove", str(work)))) \
            < calls.index((repo, base_add(r)))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        work = base_tree(r)
        r.fake_git.worktree_list = (f"worktree {work}\nHEAD base123\n"
                                    "detached\nlocked\n")
        assert run_to_exit(r) == 0 and not r.script
        calls = r.fake_git.calls
        assert calls.index((repo, ("worktree", "unlock", str(work)))) \
            < calls.index((repo, base_add(r)))


def test_a_shared_repos_phase_measures_its_merge_base_in_a_worktree_apart():
    """The phase works in its own worktree; the base is measured in another,
    added from the phase's, and the phase's is never checked out."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        gated_specs(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        phase_tree, work = specs_worktree(r), base_tree(r, "specs")
        seen = watching_the_base(r)
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 0 and not r.script
        assert work != phase_tree
        assert seen == [("setup", work, True), ("cmd", work, True)]
        assert r.base_runs == [(["kc", "project", "test"], work)]
        assert (phase_tree, base_add(r, "specs")) in r.fake_git.calls
        assert (specs, ("worktree", "remove", str(work))) in r.fake_git.calls
        assert not [c for root, c in r.fake_git.calls
                    if c[0] == "checkout" and str(root) in (str(phase_tree),
                                                            str(specs))]
        assert not work.exists() and not r.fake_git.worktrees


def test_a_merge_base_measurement_leaves_no_build_output_of_the_base_in_the_tree():
    """Over real git: the base's run builds a gitignored `dist/`, as
    PilotApp's frontend test does; the phase's tree keeps its own build, on
    its branch, clean, and no worktree is left registered."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        (repo / ".gitignore").write_text("dist/\n")
        (repo / "app.py").write_text("the base's\n")
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        base = sh(repo, "rev-parse", "HEAD")
        sh(repo, "checkout", "-q", "-b", "phase/074-P1")
        (repo / "app.py").write_text("the phase's\n")
        sh(repo, "commit", "-qam", "P1: the work")
        head = sh(repo, "rev-parse", "HEAD")
        (repo / "dist").mkdir()
        (repo / "dist" / "marker").write_text(head)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        ran_on = []

        def builds(argv, cwd, log_file, env=None):
            ran_on.append(sh(cwd, "rev-parse", "HEAD"))
            (Path(cwd) / "dist").mkdir(exist_ok=True)
            (Path(cwd) / "dist" / "marker").write_text(ran_on[-1])
            return 1

        r._base_exec = builds
        cmd = f"kc project test --project {PROJECT}"
        target = types.SimpleNamespace(git_root=repo, work_root=repo,
                                       gate_cwd=repo)
        with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
            outcomes = r._base_run("1", target, base, [cmd],
                                   Path(tmp) / "base.log")
        assert outcomes == {cmd: "red"}
        assert ran_on == [base]
        assert r.base_setups == [(["kc", "project", "setup"], base_tree(r))]
        assert (repo / "dist" / "marker").read_text() == head
        assert (repo / "app.py").read_text() == "the phase's\n"
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "phase/074-P1"
        assert sh(repo, "rev-parse", "HEAD") == head
        assert sh(repo, "status", "--porcelain") == ""
        listed = [line for line in sh(repo, "worktree", "list",
                                      "--porcelain").splitlines()
                  if line.startswith("worktree ")]
        assert listed == [f"worktree {repo.resolve()}"]
        assert not base_tree(r).exists()


# -- a whole run on the base that is not the tree's red (AIWF-340) -----------
#
# A base run's red exit alone was read as the tree's red. RecipeImportServer's
# golden suite reads a checkout beside its repo, which the base's worktree has
# not got: it exited before its first test, and slices 003 and 004 each had an
# entry in the close-out report calling a fresh defect older than the phase.

def test_a_base_run_of_no_test_or_of_other_tests_calls_no_red_older():
    """The re-gate green and the base red, as in RecipeImportServer: with the
    gate's own test red there the phase goes on past an older red; with
    another, on its coverage bar or with none run, the red goes to the
    test-fixer, the measurement says which it was, and the report has no
    entry. Where no run names a test the green re-gate decides, and the
    measurement says that nothing told the two apart."""
    component = PROJECT
    red = kc_said(component, "FAILED", *pytest_red(T_SORT))
    green = kc_said(component, "  OK  ", "==== 88 passed in 80.1s ====")
    for printed, names, outcome, label, said in (
            (red, None, "red", "RED",
             "red on the merge base base123 too: older than the phase by "
             "this measurement."),
            ("", None, "unread", "RED, its tests not named",
             "red on the merge base base123 too, and nothing there or here "
             "names a test that went red: taken as older than the phase."),
            (kc_said(component, "FAILED", *COVERAGE_BAR), None,
             "other_red", "RED, on other tests",
             "on other tests, not on every one that went red here: the "
             "phase's red."),
            (kc_said(component, "FAILED", *GOLDEN_EXIT), None, "no_test_ran",
             "RED with no test run, no measurement",
             "went red on the merge base base123 without a sign that it ran a "
             "test: the phase's red, with no base run to weigh it."),
            (kc_said(component, "FAILED", *pytest_red(T_OLD)), None,
             "other_red", "RED, on other tests",
             "went red on the merge base base123 on other tests, not on every "
             "one that went red here: the phase's red."),
            ("", [T_OLD], "other_red", "RED, on other tests",
             "on other tests, not on every one that went red here: the "
             "phase's red.")):
        # a list over the cap is measured by full runs too, by the two lists
        many = [f"t{n}" for n in range(failed_tests.RERUN_TESTS_CAP + 1)]
        older, silent = outcome in ("red", "unread"), outcome == "unread"
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, [V["exec_done"], V["review_signoff"], *TAIL]
                if older else FIXED, loop=PrintingLoop,
                suites=one_suite(
                    [(1, many if names else None), (0, [] if names else None)],
                    whole_base=[(1, names)]),
                prints={} if names or silent else {
                    (component, "gate"): [red, green],
                    (component, "whole base"): [printed]})
            assert code == 0 and not r.script, outcome
            m = measurement(slice_dir)
            assert m["base"] == {APP_TEST: outcome}
            assert m["regate"] == {APP_TEST: "green"}
            assert m["older"] is older
            assert said in m["text"]
            outputs = outputs_of(r)
            assert f"\n=== on the merge base: {label} ===\n" \
                in (outputs / "measure_r1_base.log").read_text()
            assert (f"[P1] on the merge base base123: `{APP_TEST}` {label} ("
                    in (slice_dir / "log.txt").read_text())
            # the base's whole run is asked for its list as any test run is
            [env] = [env for argv, env in r.envs if env and "measure_r1_base_"
                     in env["DEV_FAILED_TESTS"]]
            assert env == {"DEV_FAILED_TESTS": str(
                outputs / f"measure_r1_base_{component}_failed-tests.txt")}
            entries = flat(entries_in_full(slice_dir))
            assert ("tests went red on P1's gate and on the merge base alike"
                    in entries) is older
            assert len(fixer_rows(slice_dir)) == (0 if older else 1)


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
