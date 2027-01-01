"""Tests for newer_plugin — a loop that goes on from a newer installed plugin by itself: where each
loop does, how it leaves its work for that one, the options that come along, and what stands where
that one does not take over.

In the first tests the sessions are scripted and nothing takes the process over, so that the same
slice is then gone on with in this process. In the last ones the loops run for real, as copies of
this tree's plugin under several versions, over a `kc` that is a script.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_newer_plugin.py` or via pytest.
"""

import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import loop_locks  # noqa: E402
import newer_plugin  # noqa: E402
import plan_loop  # noqa: E402
import testkit_loop  # noqa: E402
import testkit_plan_loop  # noqa: E402
from loop_errors import NewerPlugin  # noqa: E402
from testkit_driver import RunLoop, patched, run_loop  # noqa: E402
from testkit_fixes_delivery import fixing  # noqa: E402
from testkit_git import plain_git, tracked_repo  # noqa: E402
from testkit_loop import TAIL, SpawningLoop, V, same_repos  # noqa: E402
from testkit_newer_plugin import NEWER, PluginHome, releases  # noqa: E402
from testkit_plan_loop import PLAN_HEADER, R_GO, W_DONE  # noqa: E402
from testkit_plugin_install import OURS  # noqa: E402
from testkit_slice import (  # noqa: E402
    load_state,
    make_slice,
    phase_section,
    plant_waiting,
    rc,
    sibling_phase_slice,
)
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- the run loop ----------------------------------------------------------------

def run_sessions(loop):
    with patched(kc_session, run_kc_session=loop.run_kc_session):
        return testkit_loop.run_to_exit(loop)


def bail_of(slice_dir, name="bailout.json"):
    return json.loads((slice_dir / name).read_text())


def test_a_run_that_meets_a_newer_plugin_goes_on_from_it():
    """At a resume's start, as after a halt that a release fell in, and before a dispatch in
    the middle of a run: the round it was about to begin is that one's, under its number."""
    for at_start in (True, False):
        with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
            slice_dir, repo = make_slice(tmp)
            r = SpawningLoop(slice_dir, [(*V["exec_done"], new.out)], repo_root=repo)
            if at_start:
                new.out()
                r.script = []
            assert run_sessions(r) == 3
            assert new.took_over == [(new.script(), ["run", str(slice_dir), "--resume"])]
            said = f"plugin {NEWER} is installed, and this loop runs {OURS}"
            assert said in (slice_dir / "log.txt").read_text() and said in new.stderr.getvalue()

            # what stands until that one has the run is a bail, and no stop of the run's
            state = load_state(slice_dir)
            assert state["exit"]["code"] == 3 and state["bailouts"] == []
            bail = bail_of(slice_dir)
            assert (bail["reason"], bail["question"]) == ("plugin_version", False)
            assert f"Relaunch from {new.script()}" in bail["details"]
            assert ("stood" in state) is not at_start, "how the repos are left"

            new.install(OURS)
            r2 = SpawningLoop(slice_dir, [*([V["exec_done"]] if at_start else []),
                                          V["review_signoff"], *TAIL],
                              resume=True, repo_root=repo)
            same_repos(r2, r)
            assert run_sessions(r2) == 0
            assert [(role, round_) for role, _, round_, *_ in r.spawned + r2.spawned] == [
                ("code-writer", 1), ("code-reviewer", 1), ("doc-writer", 1),
                ("test-agent", 1)]
            assert not (slice_dir / "bailout.json").exists()
            assert "killed from outside" not in (slice_dir / "log.txt").read_text()


def test_a_newer_plugin_under_a_round_in_flight_is_a_bail():
    """Its session is over and its round is not: a nudge goes back to that session, and the
    relaunch by hand takes the round up."""
    with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [("code-writer", "forgot the verdict", new.out)],
                         repo_root=repo)
        assert run_sessions(r) == 3
        assert new.took_over == [] and len(r.sessions) == 1
        assert "a round is in flight" in bail_of(slice_dir)["details"]
        assert load_state(slice_dir)["in_flight"]["session"] == "sess-1"


def test_a_newer_plugin_at_the_wrap_up_does_not_leave_the_wrap_up_out():
    """Its leave-out takes every Exception. The plugin is released as the phase's review hands
    back, and the wrap-up's session is the next."""
    with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        script = wrap_script(repo, sib)
        role, verdict, model = script[1]
        script[1] = (role, verdict, lambda loop: (model(loop), new.out()))
        r = testkit_loop.ScriptedLoop(slice_dir, script, repo_root=repo)
        assert testkit_loop.run_to_exit(r) == 3
        assert len(new.took_over) == 1 and not r.wrap_up_sessions
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] is None and state["in_flight"] is None

        new.install(OURS)
        r2 = testkit_loop.ScriptedLoop(
            slice_dir, r.script, resume=True, repo_root=repo,
            wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        same_repos(r2, r)
        assert testkit_loop.run_to_exit(r2) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"


def test_a_fixes_pass_goes_on_from_a_newer_plugin_with_its_own_command():
    """Days can lie between a run and the answers to its close-out, so a pass meets one at its
    start above all. By then it has reported that it started."""
    with fixing() as p, tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
        new.install()
        started = []

        def launched(loop):
            loop.on_start = lambda: started.append(len(new.took_over))
        assert p.run(wrap_ups=[p.session()], prep=launched) == 3
        assert new.took_over == [(new.script(), ["fixes", str(p.slice_dir)])]
        assert started == [0] and not p.r.wrap_up_sessions
        assert p.state["exit"]["code"] == 3 and p.state["exit"]["pass"] == "fixes"
        assert bail_of(p.slice_dir)["reason"] == "plugin_version"

        new.install(OURS)
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}

        # one that is over when its driver is cut short has nothing to go on with
        state = p.state
        state["exit"] = {"code": 130, "ts": state["exit"]["ts"], "pass": "fixes"}
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        new.install()
        assert p.run(wrap_ups=[]) == 0
        assert len(new.took_over) == 1


# -- the plan loop ---------------------------------------------------------------

def test_a_planning_that_meets_a_newer_plugin_goes_on_from_it():
    """Before the review, and at the start of a rerun over what a pass left uncommitted as a
    usage limit ended it: the newer loop's start is not refused for it either."""
    with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
        slice_dir = testkit_plan_loop.make_slice(tmp)

        def writes(loop):
            W_DONE[2](loop)
            new.out()
        loop = testkit_plan_loop.SessionLoop(slice_dir, [(*W_DONE[:2], writes)], step="t2")
        assert testkit_plan_loop.run_sessions(loop) == 3
        assert new.took_over == [(new.script(name="plan_loop.py"),
                                  ["run", str(slice_dir), "--step=t2"])]
        state = testkit_plan_loop.load_state(slice_dir)
        assert (state["phase"], state["writer_rounds"], state["review_rounds"]) == (
            "reviewing", 1, 0), "the review's round is the newer loop's to draw"
        assert (state["exit"]["code"], state["exit"]["reason"]) == (3, "plugin_version")
        assert str(new.script(name="plan_loop.py")) in bail_of(
            slice_dir, "plan_bailout.json")["details"]

        state["exit"]["left"] = ["specs/099/plan.md"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        for version, code in ((NEWER, 3), (OURS, 0)):
            new.install(version)
            loop = testkit_plan_loop.SessionLoop(slice_dir, [R_GO])
            dirty = loop._slice_dirty_paths
            loop._slice_dirty_paths = lambda loop=loop, dirty=dirty: (
                dirty() if loop.script == [] else ["specs/099/plan.md"])
            assert testkit_plan_loop.run_sessions(loop) == code, new.stderr.getvalue()
        assert len(new.took_over) == 2
        state = testkit_plan_loop.load_state(slice_dir)
        assert (state["writer_rounds"], state["review_rounds"]) == (1, 1)
        codes = [step["code"] for step in state["progress"]]
        assert codes == ["ground", "write", "review"]


# -- what comes along --------------------------------------------------------------

def parsed(module, name, argv):
    """What `argv` makes of the loop that `module`'s command builds: (positional, keywords)."""
    made = []

    class Loop:
        log_path = "log"

        def __init__(self, *args, **kw):
            made.append((args, kw))

        def run(self):
            pass
        fixes = run

    with patched(module, **{name: Loop}), patched(sys, argv=["loop", *argv]), \
            contextlib.redirect_stdout(io.StringIO()):
        module.main()
    return made[0]


def test_every_option_of_a_launch_comes_along():
    """Each launch, and the one that goes on from it, build the same loop. `--detach` stays
    behind: the process is out of its shell already."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = str(Path(tmp).resolve())
        ask = ([], ["--ask-push"], ["--ask-push", "../A", "github:b/C"], ["--no-ask-push"])
        run = (run_loop, "RunLoop", RunLoop)
        plan = (plan_loop, "PlanLoop", plan_loop.PlanLoop)
        launches = [
            *((run, "run", ["--resume"], ["--step", "t2", "--spec-push", *more]) for more in ask),
            *((run, "fixes", [], ["--spec-push", "-v", *more]) for more in ask),
            *((plan, "run", [], more) for more in (
                [], ["--step", "t2"], ["--spec-push", "--verbose"]))]
        for (module, name, real), command, flags, options in launches:
            args, kw = parsed(module, name, [command, slice_dir, *flags, *options])
            again = newer_plugin.launch_args(real(*args, **kw), command, *flags)
            assert parsed(module, name, again) == (args, kw), options


def test_a_launch_has_no_option_that_nobody_thought_of_here():
    """A new option of a launch comes along as well (`launch_args`), or stays behind for a
    reason."""
    come_along = {"--step", "--spec-push", "--verbose", "--ask-push", "--no-ask-push"}
    # --resume is the relaunch's own, --help and --dry-run start no loop, and the last two are
    # the operator's answer, on record before the pass begins
    stay = {"--detach", "--resume", "--help", "--dry-run", "--go-on", "--leave-out"}
    for module, commands in ((run_loop, ("run", "fixes")), (plan_loop, ("run",))):
        for command in commands:
            out = io.StringIO()
            with patched(sys, argv=["loop", command, "--help"]), \
                    contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
                module.main()
            options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", out.getvalue().split(
                "positional arguments:")[0]))
            assert options and options <= come_along | stay, (command, options)


def test_a_copy_that_cannot_be_started_leaves_the_bail():
    with tempfile.TemporaryDirectory() as tmp:
        said = []
        loop = type("Loop", (), {
            "slice_dir": Path(tmp), "log_path": Path(tmp) / "log.txt", "verbose": False,
            "step": None, "spec_push": False, "log": lambda self, line: said.append(line)})()

        def fails(argv):
            raise OSError("no memory")
        try:
            with patched(newer_plugin, _exec=fails), newer_plugin.goes_on(loop, "run"):
                raise NewerPlugin(OURS, NEWER, "/there/run_loop.py", "the bail")
        except SystemExit as e:
            assert e.code == 3
        else:
            raise AssertionError("it went on")
        assert said == ["[plugin] /there/run_loop.py could not be started: no memory"]


# -- real loops --------------------------------------------------------------------

class RealSlice:
    """A slice in a spec repo beside its code repo, both in git, holding `files`; and the plugin
    in versions 1.0.0 to 1.0.2, 1.0.1 installed. `script` is the loop that works on it."""

    def __init__(self, tmp, script, log, **files):
        root = Path(tmp).resolve()
        self.script = script
        self.home = PluginHome(tmp)
        for version in ("1.0.0", "1.0.1", "1.0.2"):
            self.home.copy(version)
        self.home.install("1.0.1")
        self.repo = tracked_repo(root / "repo", {
            ".aiworkflowrc": rc(), ".kubecoder/project.yaml": "projects: {}\n",
            "test-plan.md": "t\n", "doc-plan.md": "d\n", "philosophy.md": "p\n"})
        where = "slices/backlog/099_test"
        self.slice_dir = tracked_repo(root / "specs", {
            f"{where}/{name.replace('_', '.')}": text for name, text in files.items()}) / where
        self.log_path = self.slice_dir / log

    def loop(self, *args, version="1.0.0"):
        return subprocess.run(
            [sys.executable, str(self.home.script(version, self.script)), *args], cwd=self.repo,
            env=self.home.environment(), capture_output=True, text=True, timeout=120)

    def launch(self, *options):
        """The loop detached, from the oldest version, to its end: (the pid that the launch
        names, what `wait` says of the end)."""
        done = self.loop("run", str(self.slice_dir), "--detach", *options)
        assert done.returncode == 0, done.stderr
        pid = int(re.search(r"driver detached: pid (\d+)", done.stdout).group(1))
        deadline = time.monotonic() + 60
        # one that ended may linger unreaped
        while (loop_locks._proc_stat(pid) or "Z")[0] not in ("Z", "X"):
            assert time.monotonic() < deadline, self.log_path.read_text()
            time.sleep(0.05)
        return pid, self.loop("wait", str(self.slice_dir)).stdout.splitlines()


def planning(tmp):
    return RealSlice(tmp, "plan_loop.py", "plan_log.txt", slice_md="# a slice\n",
                     plan_md=PLAN_HEADER)


def test_a_detached_planning_goes_on_over_two_releases_in_one_process():
    """One lies behind the launch, and the next comes out while the writer works."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        p = planning(tmp)
        p.home.release_during("plan-writer", "1.0.2")
        pid, said = p.launch()
        log = p.log_path.read_text()
        assert said == ["ended: exit 0"], log
        state = testkit_plan_loop.load_state(p.slice_dir)
        assert state["driver"]["pid"] == pid
        assert [(row["role"], row["round"], row["plugin_version"])
                for row in state["history"]] == [
            ("plan-writer", 1, "1.0.1"), ("plan-reviewer", 1, "1.0.2")]
        assert p.home.sessions() == ["plan-writer plan_writer_result_r1.json",
                                     "plan-reviewer plan_review_result_r1.json"]
        moves = re.findall(r"\[plugin\] plugin (\S+) is installed, and this loop runs (\S+):", log)
        assert moves == [("1.0.1", "1.0.0"), ("1.0.2", "1.0.1")]
        assert "killed from outside" not in log
        assert not (p.slice_dir / "plan_bailout.json").exists()


def test_what_the_newer_loop_says_on_stderr_is_in_the_log_that_was_replaced():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        p = planning(tmp)
        p.home.change("1.0.1", "planning_course.py", """
def _breaks(self):
    theirs = self.log_path.with_name("theirs")
    theirs.write_text("the file git put there\\n")
    theirs.replace(self.log_path)
    raise RuntimeError("in the newer loop")


PlanningCourse._ensure_report = _breaks
""")
        _, said = p.launch()
        assert said == ["ended: exit 1"]
        log = p.log_path.read_text()
        assert log.startswith("the file git put there\n")
        assert "RuntimeError: in the newer loop" in log


def test_a_newer_loop_that_does_not_start_leaves_the_bail_and_its_reason_in_the_log():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        p = planning(tmp)
        p.home.change("1.0.1", "planning_course.py", "import a_module_that_is_not_there\n")
        _, said = p.launch()
        assert said == ["ended: exit 3", "reason: plugin_version",
                        f"bailout: {p.slice_dir / 'plan_bailout.json'}"]
        assert str(p.home.script("1.0.1")) in bail_of(p.slice_dir, "plan_bailout.json")["details"]
        assert "No module named 'a_module_that_is_not_there'" in p.log_path.read_text()
        assert p.home.sessions() == []


def test_what_a_newer_loop_refuses_is_its_own_stop_to_tell():
    """It takes the record over and does not go on with a tail that the older plugin began
    (run_tail.py). That stands as the run's stop, and no plugin_version: the session has nothing
    to relaunch."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        p = RealSlice(tmp, "run_loop.py", "log.txt", plan_md="# Slice 099\n\n## Phases\n\n"
                      + phase_section("1", "The app"), verification_json='{"items": []}\n')
        (p.slice_dir / "state.json").write_text(json.dumps({
            "slice": "099_test", "plugin_version": "1.0.0", "run_phase": "phases",
            "phases": {}, "known_phases": ["1"], "bases": {}, "bailouts": [], "history": [],
            "exit": {"code": 7}}))
        # as this tree's own refuses a run that one before the tail redesign began
        p.home.change("1.0.1", "run_tail.py",
                      "def begun_before(state):\n    return ['the doc phase']\n")
        pid, said = p.launch("--resume")
        assert said[:2] == ["ended: exit 3", "reason: protocol_failure"], p.log_path.read_text()
        assert "and has on record from there: the doc phase" in bail_of(p.slice_dir)["details"]
        state = load_state(p.slice_dir)
        assert [row["reason"] for row in state["bailouts"]] == ["protocol_failure"]
        assert state["driver"]["pid"] == pid
        assert "plugin 1.0.1 is installed, and this loop runs 1.0.0" in p.log_path.read_text()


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
            print(f"FAIL {_fn.__name__}: {type(e).__name__} {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
