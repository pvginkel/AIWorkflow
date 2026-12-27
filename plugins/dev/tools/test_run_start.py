"""Tests for run_start — what a run is refused for before anything is dispatched: another driver
of the slice, and what it cannot start without.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_start.py` or via pytest.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import detached_run  # noqa: E402
import driver_config  # noqa: E402
import kc_session  # noqa: E402
import loop_locks  # noqa: E402
import role_verdicts  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_locks import ago, driver_record, live_process  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import load_state, make_slice, resume_state  # noqa: E402

# -- a run beside another driver of the slice ---------------------------------

def test_a_second_driver_on_one_slice_is_refused():
    """The run record sits on the spec repo's shared mount and the code repo
    it branches does not, so two drivers on one slice folder rebuild each
    other's phase branches. The second one never gets that far."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        first = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert first._slice_lock.acquire() is None
        second = ScriptedLoop(slice_dir, [], repo_root=repo)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(second) == 2
        assert "another driver is running this slice" in err.getvalue()
        assert f"pid: {os.getpid()}" in err.getvalue()
        assert not (slice_dir / "state.json").exists()
        # Released — by this driver's exit or by its death — the next one
        # walks straight in.
        first._slice_lock.release()
        assert second._slice_lock.acquire() is None
        second._slice_lock.release()


def test_a_resume_is_refused_beside_a_live_driver_whose_lock_was_put_back():
    """The 2026-12-03 incident: a sweep commit tracked run.lock, and another
    session's pull put it back as a new file, which the live driver does not
    hold, so the flock read free and a second driver ran beside the first.
    The driver state.json records still runs on this host, and the resume
    refuses beside it before it reads or writes anything — attached, and
    detached, where the parent relays the refusal as its own exit 2."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lock = slice_dir / "run.lock"
        with live_process(lock) as child:
            state = resume_state(PROJECT)
            state["driver"] = driver_record(child.pid)
            (slice_dir / "state.json").write_text(json.dumps(state))
            (slice_dir / "log.txt").write_text("[03:00:00] [P1] the live run\n")
            assert loop_locks.lock_held(lock)
            put_back = slice_dir / ".run.lock.tmp"
            put_back.write_text("environment: env-a\nhost: h\npid: 1\n")
            os.replace(put_back, lock)
            assert not loop_locks.lock_held(lock)
            before = {name: (slice_dir / name).read_bytes()
                      for name in ("state.json", "log.txt")}

            r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add("phase/074-P1")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(r) == 2
            lines = err.getvalue().splitlines()
            assert lines[0] == ("Error: state.json records a driver that is "
                                f"still running this slice, though {lock} is "
                                "free:")
            assert lines[1] == (f"  env env-a  host {state['driver']['host']}"
                                f"  pid {child.pid}  started "
                                f"{state['driver']['started']}")
            assert lines[2].startswith(f"  pid {child.pid} on this host (")
            assert "is still running, started " in lines[2]
            assert lines[3].startswith("A run.lock that a git checkout, stash "
                                       "or pull put back under a live driver")
            assert lines[3].endswith(
                f"Wait for it (`run_loop.py wait {slice_dir}`), or stop it "
                f"with `kill -INT {child.pid}`, before starting another.")
            assert len(lines) == 4
            assert not r.spawned and r.script and not r.fake_git.calls
            assert {name: (slice_dir / name).read_bytes()
                    for name in before} == before
            assert not (slice_dir / "bailout.json").exists()
            # released: the next driver, once the live one is gone, walks in
            fresh = loop_locks.SliceLock(lock)
            assert fresh.acquire() is None
            fresh.release()

            again = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)

            def body(started):
                again.on_start = started
                again.run()

            pid, code, text = detached_run.detach(body, again.log_path)
            assert (pid, code) == (None, 2)
            assert text.splitlines() == lines
            assert {name: (slice_dir / name).read_bytes()
                    for name in before} == before


def resumes_beside(record):
    """A resume with run.lock free and state.json recording `record` as its
    driver: whether it went on, refusing nothing, to the run's end, and put
    its own record over that one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["driver"] = record
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = run_to_exit(r)
        assert "still running" not in err.getvalue()
        return code == 0 and load_state(slice_dir)["driver"]["pid"] \
            == os.getpid()


def test_a_resume_goes_on_beside_a_recorded_driver_that_is_not_running():
    """Exited and reaped; on another host, where the flock alone speaks; a
    pid whose process started well after the record's start, reused since
    the driver died; a zombie, as a detached driver that died lingers where
    nothing reaps it."""
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    assert resumes_beside(driver_record(done.pid))
    with live_process() as child:
        assert resumes_beside(driver_record(child.pid, host="another-pod"))
        assert resumes_beside(driver_record(child.pid,
                                            started=ago(hours=1)))
    zombie = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        deadline = time.monotonic() + 10
        while (loop_locks._proc_stat(zombie.pid) or ("?",))[0] != "Z":
            assert time.monotonic() < deadline, "the child never exited"
            time.sleep(0.01)
        assert resumes_beside(driver_record(zombie.pid))
    finally:
        zombie.wait()


def test_the_run_sets_git_to_ignore_its_lock_and_goes_on_where_it_cannot():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(ScriptedLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo)) == 0
        warned = [line for line in err.getvalue().splitlines()
                  if line.startswith("warning: ")]
        assert len(warned) == 1
        assert warned[0].startswith("warning: git is not set to ignore "
                                    "run.lock: `git rev-parse --git-path "
                                    "info/exclude` failed in ")
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        specs = Path(tmp) / "specs"
        sh(specs, "init", "-q", "-b", "main")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(ScriptedLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo)) == 0
        assert "warning: git is not set" not in err.getvalue()
        assert loop_locks.RUN_LOCK_IGNORE in (
            specs / ".git" / "info" / "exclude").read_text().splitlines()
        sh(specs, "check-ignore", "-q", "slices/074_test_slice/run.lock")


# -- preconditions ------------------------------------------------------------

def test_missing_plan_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_dirty_worktree_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.dirty = " M some/file.py"
        assert run_to_exit(r) == 2


def test_existing_state_requires_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text("{}")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_a_repo_with_no_aiworkflowrc_cannot_be_driven():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".aiworkflowrc").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_assert_agents_reports_missing_definitions():
    """The definitions ship with the plugin, so an incomplete agents/ dir means
    a broken install — not something the target repo can supply."""
    with tempfile.TemporaryDirectory() as tmp:
        agents = Path(tmp) / "agents"
        agents.mkdir(parents=True)
        for role in ("code-writer", "code-reviewer"):
            (agents / f"{role}.md").write_text("---\nname: x\n---\n")
        loop = RunLoop.__new__(RunLoop)
        with patched(kc_session, AGENTS_DIR=agents):
            try:
                loop._assert_agents()
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("missing agents must exit 2")


def test_every_required_agent_ships_with_the_plugin():
    """REQUIRED_AGENTS and the shipped agents/ dir must not drift apart — a
    role added to one without the other bails every run at dispatch time."""
    loop = RunLoop.__new__(RunLoop)
    loop._assert_agents()


def test_the_wrap_up_is_a_required_agent_refused_when_missing():
    assert "wrap-up" in driver_config.REQUIRED_AGENTS
    assert driver_config.MODELS["wrap-up"] == ("opus", "xhigh")
    assert driver_config.TIMEOUTS["wrap-up"] == 7200
    assert role_verdicts.VERDICTS["wrap-up"] == {"done", "blocked"}
    with tempfile.TemporaryDirectory() as tmp:
        agents = Path(tmp) / "agents"
        agents.mkdir()
        for role in driver_config.REQUIRED_AGENTS:
            if role != "wrap-up":
                (agents / f"{role}.md").write_text("---\nname: x\n---\n")
        loop = RunLoop.__new__(RunLoop)
        err = io.StringIO()
        with patched(kc_session, AGENTS_DIR=agents), \
                contextlib.redirect_stderr(err):
            try:
                loop._assert_agents()
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("a missing wrap-up.md must exit 2")
        assert "agent definition(s) not found: wrap-up" in err.getvalue()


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
