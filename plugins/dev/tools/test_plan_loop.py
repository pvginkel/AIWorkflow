"""Tests for plan_loop, the command: `status`, `stop`, `run --detach` and `wait`.

What the loop does stands in the suites of its modules, `test_planning_<subject>.py`. In all of
them sessions and git are faked: a test scripts the sequence of (role, verdict) pairs it expects
the loop to request (testkit_plan_loop.py) and asserts on transitions, exits, and the persisted
plan_state.json. No kc session is created, no claude process is spawned.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_plan_loop.py` or via pytest.
"""

import contextlib
import fcntl
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import detached_run  # noqa: E402
import loop_locks  # noqa: E402
import pilot_client  # noqa: E402
import plan_loop  # noqa: E402
from testkit_driver import environment_id, patched  # noqa: E402
from testkit_loop import call  # noqa: E402
from testkit_plan_loop import (  # noqa: E402  # noqa: E402
    R_GO,
    W_DONE,
    W_Q,
    FakePilot,
    PlanLoop,
    ScriptedLoop,
    held_by,
    load_state,
    make_slice,
    plan_record,
    run_to_exit,
    wait,
)

# -- `status` and `stop` ------------------------------------------------------

def status_lines(slice_dir):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        plan_loop.cmd_status(type("Args", (), {"slice_dir": str(slice_dir)})())
    return out.getvalue().splitlines()


def test_status_names_the_driver_and_whether_it_runs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stderr(io.StringIO()), \
                environment_id("env-a"):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        driver = load_state(slice_dir)["driver"]
        named = (f"driver: env env-a  host {driver['host']}  "
                 f"pid {driver['pid']}  started {driver['started']}")
        assert status_lines(slice_dir)[1] == f"  {named} — not running"
        live = held_by(slice_dir, "plan.lock", "env-a")
        try:
            beat = loop_locks.note_fields(
                (slice_dir / "plan.lock").read_text())["heartbeat"]
            assert status_lines(slice_dir)[1] == \
                f"  {named} — running, heartbeat {beat}"
        finally:
            live.release()
        # a plan_state.json from before the record
        state = load_state(slice_dir)
        del state["driver"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert status_lines(slice_dir)[1] == \
            "  driver: (not recorded) — not running"


def test_status_prints_what_the_spec_repo_has_unpushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        state = {"slice": slice_dir.name, "phase": "writing",
                 "review_rounds": 0, "writer_rounds": 1, "history": [],
                 "spec_unpushed": {
                     "tip": "fedcba9876543210fedc", "ahead": None,
                     "environment": None,
                     "since": "2026-11-13T03:00:00+01:00",
                     "error": "no upstream for main"}}
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert status_lines(slice_dir)[2] == (
            "  spec repo unpushed since 2026-11-13T03:00:00+01:00: "
            "fedcba987654, ? ahead, environment (unset) — no upstream for "
            "main")
        del state["spec_unpushed"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert not [line for line in status_lines(slice_dir)
                    if "unpushed" in line]


# A plan loop in miniature: holds plan.lock with the real note's shape, and
# on SIGINT lets it go and exits 130, as PlanLoop.run does.
PLAN_DRIVER_CHILD = """\
import fcntl, os, signal, socket, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)
fd = os.open(os.path.join(sys.argv[1], "plan.lock"), os.O_RDWR | os.O_CREAT)
fcntl.flock(fd, fcntl.LOCK_EX)
os.write(fd, f"host: {socket.gethostname()}\\npid: {os.getpid()}\\n".encode())
try:
    print("ready", flush=True)
    while True:
        time.sleep(0.02)
except KeyboardInterrupt:
    os.ftruncate(fd, 0)
    sys.exit(130)
"""


def stop(slice_dir):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            plan_loop.cmd_stop(type("Args", (), {"slice_dir": str(slice_dir)})())
        except SystemExit as e:
            return e.code, out.getvalue(), err.getvalue()
    raise AssertionError("cmd_stop did not exit")


def test_stop_interrupts_the_plan_loop_and_waits_for_its_lock():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        code, out, _ = stop(slice_dir)
        assert code == 1 and "no driver is running" in out
        assert "plan.lock is free" in out

        child = subprocess.Popen(
            [sys.executable, "-c", PLAN_DRIVER_CHILD, str(slice_dir)],
            stdout=subprocess.PIPE, text=True)
        try:
            assert child.stdout.readline() == "ready\n"
            saved = detached_run.STOP_POLL
            detached_run.STOP_POLL = 0.02
            try:
                code, out, _ = stop(slice_dir)
            finally:
                detached_run.STOP_POLL = saved
            assert child.wait(timeout=10) == 130
        finally:
            child.kill()
            child.wait()
        assert code == 0, out
        assert f"sent SIGINT to the driver (pid {child.pid})" in out
        assert out.splitlines()[-1] == "stopped"
        assert not loop_locks.lock_held(slice_dir / "plan.lock")


# -- `run --detach` and `wait` ------------------------------------------------

def test_wait_answers_with_the_exit_and_what_it_leaves():
    """The plan loop's `wait` is the run loop's signal on plan.lock and
    plan_state.json: the exit and, by it, the document to register, the bail
    record, or where a halt stopped — nothing a session reads to decide."""
    with tempfile.TemporaryDirectory() as tmp:
        code, _, err = wait(Path(tmp) / "nope")
        assert code == 2 and "not found" in err
        (Path(tmp) / "099_x").mkdir()
        code, _, err = wait(Path(tmp) / "099_x")
        assert code == 2 and "never started" in err
    cases = [
        ({"code": 4, "ts": "t", "reason": "review",
          "document": "/specs/slices/backlog/099_x/asks/2-plan-review.md"},
         ["ended: exit 4", "reason: review",
          "document: /specs/slices/backlog/099_x/asks/2-plan-review.md"]),
        ({"code": 7, "ts": "t", "halted": "before the plan-writer fix pass"},
         ["ended: exit 7", "halted: before the plan-writer fix pass"]),
        ({"code": 0, "ts": "t"}, ["ended: exit 0"]),
    ]
    for record, lines in cases:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = wait(plan_record(tmp, record))
            assert (code, out.splitlines()) == (0, lines), record
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp, {"code": 3, "ts": "t", "reason": "blocked"})
        code, out, _ = wait(slice_dir)
        assert out.splitlines() == [
            "ended: exit 3", "reason: blocked",
            f"bailout: {os.path.abspath(slice_dir / 'plan_bailout.json')}"]


def test_wait_re_arms_while_the_loop_runs_and_relaunches_one_gone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        where = os.path.abspath(slice_dir)
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            code, out, _ = wait(slice_dir)
        finally:
            os.close(fd)
        assert code == detached_run.WAIT_RUNNING
        assert out.splitlines() == [
            "running", f"next: python3 {plan_loop.SCRIPT} wait {where}",
            detached_run.wait_timeout_line()]
        code, out, _ = wait(slice_dir)
        assert code == detached_run.WAIT_KILLED
        assert out.splitlines() == [
            "gone: the driver left no exit record",
            f"next: python3 {plan_loop.SCRIPT} run {where} --detach"]


def test_wait_running_names_the_pass_and_the_time_in_it():
    started = (datetime.now().astimezone()
               - timedelta(minutes=3, seconds=5)).isoformat()
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        state = load_state(slice_dir)
        state["progress"] = [
            {"code": "write", "label": "Plan · write", "state": "done"},
            {"code": "write-2", "label": "Plan · write 2", "state": "active",
             "started": started},
            {"code": "review", "label": "Plan · review", "state": "pending"}]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with patched(os, environ=env):
                code, out, _ = wait(slice_dir)
        finally:
            os.close(fd)
        assert code == detached_run.WAIT_RUNNING
        assert out.splitlines() == [
            "running: write r2, 3m",
            f"next: python3 {plan_loop.SCRIPT} wait "
            f"{os.path.abspath(slice_dir)}",
            detached_run.wait_timeout_line(env)]


def test_wait_refuses_a_short_for_as_the_run_loops_does():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            code, out, err = call(plan_loop.cmd_wait, for_seconds=10,
                                  slice_dir=str(slice_dir))
        finally:
            os.close(fd)
        assert (code, out) == (2, "")
        assert err.startswith("Error: --for 10 is too short.")
        assert err.splitlines()[-2:] == [
            f"next: python3 {plan_loop.SCRIPT} wait "
            f"{os.path.abspath(slice_dir)}", detached_run.wait_timeout_line()]


def test_wait_with_no_for_waits_the_run_loops_default():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with patched(detached_run, wait_default=lambda: 0):
                code, _, _ = wait(slice_dir, for_seconds=None)
        finally:
            os.close(fd)
        assert code == detached_run.WAIT_RUNNING


def test_the_wait_line_is_followed_by_the_bash_calls_timeout():
    """The line after `next: … wait` is the Bash call's timeout — the cap
    this environment sets, the tool's 600000 without one — and a relaunch
    gets none (AIWF-132's review)."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL", "BASH_MAX_TIMEOUT_MS")}
    for cap, said in (("3600000", "timeout: 3600000"),
                      (None, "timeout: 600000")):
        environ = dict(env, **({} if cap is None
                               else {"BASH_MAX_TIMEOUT_MS": cap}))
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = plan_record(tmp)
            where = os.path.abspath(slice_dir)
            with patched(os, environ=environ):
                fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT,
                             0o644)
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:
                    _, out, _ = wait(slice_dir)
                finally:
                    os.close(fd)
                assert out.splitlines()[1:] == [
                    f"next: python3 {plan_loop.SCRIPT} wait {where}", said]
                _, out, _ = wait(slice_dir)
                assert out.splitlines()[-1] == (
                    f"next: python3 {plan_loop.SCRIPT} run {where} --detach")
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            with patched(os, environ=environ), \
                    patched(detached_run, detach=lambda body, log: (4242, 0, "")):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    plan_loop.cmd_run(type("Args", (), {
                        "slice_dir": str(slice_dir), "verbose": False,
                        "step": None, "detach": True})())
            assert out.getvalue().splitlines()[-2:] == [
                f"next: python3 {plan_loop.SCRIPT} wait "
                f"{os.path.abspath(slice_dir)}", said]


def test_run_detach_names_the_plan_loops_own_stop_and_wait():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with patched(detached_run, detach=lambda body, log: (4242, 0, "")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                plan_loop.cmd_run(type("Args", (), {
                    "slice_dir": str(slice_dir), "verbose": False,
                    "step": None, "detach": True})())
        lines = out.getvalue().splitlines()
        assert lines[1] == ("driver detached: pid 4242 — it outlives this "
                            "shell; `plan_loop.py stop` interrupts it")
        assert lines[2] == (f"next: python3 {plan_loop.SCRIPT} wait "
                            f"{os.path.abspath(slice_dir)}")
        assert lines[3:] == [detached_run.wait_timeout_line()]


def test_a_detached_plan_loop_runs_through_the_real_handshake():
    """Detached, the loop's refusal comes back as the caller's exit, and a
    loop that starts is waited on to its exit record."""
    def detached(loop):
        def body(started):
            loop.on_start = started
            loop.run()
        return detached_run.detach(body, loop.log_path)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        pid, code, text = detached(ScriptedLoop(slice_dir, [W_DONE, R_GO]))
        assert code == 0 and pid, text
        with patched(detached_run, WAIT_POLL=0.02):
            code, out, _ = wait(slice_dir, for_seconds=30)
        assert (code, out.splitlines()) == (0, ["ended: exit 0"])
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "plan.md").unlink()
        pid, code, text = detached(ScriptedLoop(slice_dir, []))
        assert (pid, code) == (None, 2) and "does not exist" in text


def test_wait_publishes_the_plan_loops_steps_and_logs_to_plan_log():
    """Each step goes with every field Pilot takes, its kind the plan's —
    the plan's review `plan-review`, apart from the run's `review`."""
    steps = [{"code": "write", "label": "Plan · write", "state": "active"},
             {"code": "review", "label": "Plan · review", "state": "pending"}]
    sent = [dict(steps[0], kind="plan-writer", marked=False, conversations=[]),
            dict(steps[1], kind="plan-review", marked=False, conversations=[])]
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp, {"code": 4, "ts": "t"})
        state = load_state(slice_dir)
        state["progress"] = steps
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        fake = FakePilot()
        with patched(os, environ=dict(env, PILOT_TOKEN="t",
                                      PILOT_MCP_URL="http://pilot.invalid/mcp")), \
                patched(pilot_client, OPENER=fake):
            code, out, _ = wait(slice_dir)
        assert (code, out.splitlines()[0]) == (0, "ended: exit 4")
        assert fake.sent == [sent, sent]
        assert not (slice_dir / "plan_log.txt").exists()
        with patched(os, environ=env):
            code, _, _ = wait(slice_dir)
        assert code == 0
        [line] = (slice_dir / "plan_log.txt").read_text().splitlines()
        assert re.fullmatch(
            r"\[\d\d:\d\d:\d\d\] \[wait\] Pilot progress not published: no "
            r"PILOT_TOKEN/PILOT_MCP_URL in this session's environment", line)
        assert not (slice_dir / "log.txt").exists()


def test_the_spec_push_grant_rides_the_detached_plan_loop():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen, parsed = [], []

        def detach(body, log_path):
            body(lambda: None)   # the grandchild's body, run here
            return 4242, 0, ""

        with patched(detached_run, detach=detach), \
                patched(PlanLoop, run=lambda loop: seen.append(loop.spec_push)), \
                contextlib.redirect_stdout(io.StringIO()):
            for flag in (True, False):
                plan_loop.cmd_run(type("Args", (), {
                    "slice_dir": str(slice_dir), "verbose": False,
                    "step": None, "detach": True, "spec_push": flag})())
        assert seen == [True, False]
        argv = ["plan_loop.py", "run", str(slice_dir), "--spec-push",
                "--detach"]
        with patched(plan_loop, cmd_run=lambda args: parsed.append(args)), \
                patched(sys, argv=argv):
            plan_loop.main()
        assert parsed[0].spec_push is True and parsed[0].detach is True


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
