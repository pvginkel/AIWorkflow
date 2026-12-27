"""Tests for run_delivery.py: the driver's own push where the project has no test phase, and the
devlock from the push to the end of Acceptance. What Delivery does is in the suites
of delivery.py and its modules.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_delivery.py` or via pytest.
"""

import fcntl
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loop_locks  # noqa: E402
from testkit_driver import PROJECT, Bailout  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import rewrites_rc  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    load_report,
    make_slice,
    phase_section,
    plant_waiting,
    pushes,
    rc,
)
from testkit_wrap_up import WRAP_DONE  # noqa: E402

# -- the driver's own push, with no test phase --------------------------------

def test_a_project_that_runs_neither_phase_still_pushes_what_it_committed():
    """The Ansible shape: phases merge, the driver pushes, and the criteria
    are ruled."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "test-agent"]
        assert (str(repo), "main") in pushes(r)


def test_the_drivers_own_push_honours_a_plan_hold():
    """With `test_phase` off the driver is the pusher, so the plan's holds bind
    it exactly as they bind the test agent — reported, never pushed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        (slice_dir / "plan.md").write_text(
            f"# plan\n\n## Push holds\n\n- {PROJECT} — prd rolls on this "
            "push\n\n" + phase_section("1", "First phase"))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == []
        assert "Push repo by hand when its hold lifts" in load_report(slice_dir)


def test_with_no_test_phase_the_drivers_push_takes_the_devlock():
    """The stage is the project's, whoever pushes to it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        at_push = watch_push_holder(r, scripts_dir / "dev-holder")
        assert run_to_exit(r) == 0
        assert at_push == [True]
        assert not (scripts_dir / "dev-holder").exists(), "let go at the end"


def test_a_phase_that_switches_push_on_without_a_test_phase_gets_the_drivers_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [(*V["exec_done"], rewrites_rc(rc(test=False, doc=False))),
                  V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == [(str(repo), "main")]
        assert r.cfg.takes_origin is False and r._takes_origin() is True


# -- the devlock --------------------------------------------------------------

def watch_push_holder(loop, holder):
    """Wrap the loop's git so every `git push` records whether the devlock's
    holder note was in place at the moment of the push."""
    inner = loop.git
    seen = []

    def watching(*args, **kwargs):
        if args and args[0] == "push":
            seen.append(holder.exists())
        return inner(*args, **kwargs)

    loop.git = watching
    return seen


def test_devlock_held_for_the_test_phase_only():
    """What is written before the push, the wrap-up's fixes and the docs, is
    written with the lease free, and nothing of the driver's goes out before
    Acceptance or after it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        plant_waiting(slice_dir)
        events = []

        def wraps(loop):
            events.append(("wrap-up", (scripts_dir / "dev-holder").exists()))

        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "done", "summary": "ok"},
             lambda loop: events.append(
                 ("doc", (scripts_dir / "dev-holder").exists()))),
            ("test-agent", {"outcome": "clean", "summary": "ok"},
             lambda loop: events.append(
                 ("test", (scripts_dir / "dev-holder").exists()))),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wraps)])
        at_push = watch_push_holder(r, scripts_dir / "dev-holder")
        assert run_to_exit(r) == 0
        assert events == [("wrap-up", False), ("doc", False), ("test", True)]
        assert at_push == []
        assert not (scripts_dir / "dev-holder").exists(), "released at end"
        log = (slice_dir / "log.txt").read_text()
        assert [line.split("devlock ACQUIRED ")[1]
                for line in log.splitlines()
                if "devlock ACQUIRED" in line] == ["(slice 074 acceptance)"]
        assert log.count("devlock released") == 1


def test_the_devlock_is_free_while_what_a_test_round_found_is_written():
    """The phase, its review and the docs can take an hour and more, on a
    stage that carries the slice's push already (C4 of the tail's redesign).
    A phase the plan gained beside a clean round is the same."""
    for outcome in ("findings", "clean"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
            holder = slice_dir.parent.parent / "scripts" / "dev-holder"
            holder.parent.mkdir()
            held = []

            def notes(name, *also, held=held, holder=holder):
                def effect(loop):
                    held.append((name, holder.exists()))
                    for step in also:
                        step(loop)
                return effect

            script = [
                V["exec_done"], V["review_signoff"], V["doc_done"],
                ("test-agent", {"outcome": outcome, "summary": "a gap"},
                 notes("test", append_phase("2", "The gap"))),
                (*V["exec_done"], notes("code")),
                (*V["review_signoff"], notes("review")),
                (*V["doc_done"], notes("docs")),
                (*V["test_clean"], notes("test"))]
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert held == [("test", True), ("code", False),
                            ("review", False), ("docs", False),
                            ("test", True)], outcome
            assert not holder.exists()


def test_devlock_released_on_bail():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        assert not (scripts_dir / "dev-holder").exists()


def test_devlock_unconfigured_is_a_noop():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)   # the default rc names no lease
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.devlock.configured


def test_a_stop_in_the_waits_work_leaves_the_lease_to_its_holder():
    """Whatever ends the wait, this lock is not held after it, so the run's
    release does not take the other holder's note away."""
    for stop in (Bailout("timeout"), KeyboardInterrupt()):
        with tempfile.TemporaryDirectory() as tmp:
            lease, holder = Path(tmp) / "devlock.lease", Path(tmp) / "dev-holder"
            holder.write_text("session: someone else\n")
            fd = os.open(lease, os.O_RDWR | os.O_CREAT, 0o644)
            fcntl.flock(fd, fcntl.LOCK_EX)

            def work(stop=stop):
                raise stop

            try:
                lock = loop_locks.DevLock(lease)
                try:
                    lock.acquire("test phase", lambda m: None,
                                 lambda s: None, work=work)
                except (Bailout, KeyboardInterrupt) as e:
                    assert e is stop
                else:
                    raise AssertionError("the wait went on")
                assert not lock.held
                lock.release(lambda m: None)
                assert holder.read_text() == "session: someone else\n"
            finally:
                os.close(fd)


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
