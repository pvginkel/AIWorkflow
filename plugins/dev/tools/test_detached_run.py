"""Tests for detached_run — `wait`, `stop` and `status` against a run's files, a real flock
and real child processes, and the detached start. Never a real run's sessions.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_detached_run.py` or via pytest.
"""

import contextlib
import fcntl
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import detached_run  # noqa: E402
import loop_locks  # noqa: E402
import pilot_steps  # noqa: E402
import step_lists  # noqa: E402
from testkit_detached_run import RUNNING_STATE, exit_record, holding, run_record, stop  # noqa: E402
from testkit_driver import environment_id, patched, run_loop  # noqa: E402
from testkit_locks import driver_record, live_process  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, call, run_to_exit, wait  # noqa: E402
from testkit_loop_log import THEIRS, replaced  # noqa: E402
from testkit_newer_plugin import releases  # noqa: E402
from testkit_slice import make_slice  # noqa: E402
from testkit_step_lists import PILOT_URL, pilot, steps_of  # noqa: E402

# -- the detached driver: the exit record, wait, stop, the handshake ---------
#
# `run --detach` leaves no process to report an exit code to, so the run puts
# it in state.json; `wait` reads that against the run.lock flock, and `stop`
# interrupts the driver the lock's note names. Tested against real files, a
# real flock and real child processes — never a real run's sessions.

def status_lines(slice_dir):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        detached_run.cmd_status(type("Args", (), {"slice_dir": str(slice_dir)})())
    return out.getvalue().splitlines()


def test_status_names_the_driver_and_whether_it_runs():
    record = {"environment": "env-a", "host": "pod-a", "pid": 4242,
              "started": "2026-10-12T03:00:00+02:00"}
    named = ("driver: env env-a  host pod-a  pid 4242  "
             "started 2026-10-12T03:00:00+02:00")
    state = {"slice": "075_waited", "run_phase": "phases", "driver": record}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=state)
        assert status_lines(slice_dir)[1] == f"  {named} — not running"
        note = ("environment: env-a\nhost: pod-a\npid: 4242\nstarted: s\n"
                "heartbeat: 2026-10-12T03:05:00+02:00\n")
        with holding(slice_dir, note=note):
            assert status_lines(slice_dir)[1] == (
                f"  {named} — running, heartbeat 2026-10-12T03:05:00+02:00")
        # a holder the record does not name is named from its note
        with holding(slice_dir, note="host: pod-b\npid: 7\n"):
            assert status_lines(slice_dir)[1] == (
                f"  {named} — run.lock is held by env ?  host pod-b  pid 7, "
                "heartbeat (none)")
        # the live lock of this process, as a driver takes it
        lock = loop_locks.SliceLock(slice_dir / "run.lock")
        with environment_id("env-c"), \
                patched(loop_locks, _heartbeat_stamp=lambda: "beat-1"):
            assert lock.acquire() is None
        try:
            state["driver"] = lock.driver
            (slice_dir / "state.json").write_text(json.dumps(state))
            line = status_lines(slice_dir)[1]
            assert line.startswith("  driver: env env-c  host ")
            assert line.endswith("— running, heartbeat beat-1")
        finally:
            lock.release()
        # a state.json from before the record
        del state["driver"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert status_lines(slice_dir)[1] == \
            "  driver: (not recorded) — not running"


def test_status_names_a_recorded_driver_still_running_on_a_free_lock():
    with tempfile.TemporaryDirectory() as tmp, live_process() as child:
        record = driver_record(child.pid)
        slice_dir = run_record(tmp, state={"slice": "075_waited",
                                           "run_phase": "phases",
                                           "driver": record}, note="")
        assert not loop_locks.lock_held(slice_dir / "run.lock")
        line = status_lines(slice_dir)[1]
        assert line.startswith(
            f"  driver: env env-a  host {record['host']}  pid {child.pid}  "
            f"started {record['started']} — running, run.lock not held: "
            f"pid {child.pid} on this host ({record['host']}) is still "
            "running, started ")


def test_status_says_a_run_bailed():
    """bailout.json is unlinked at every run's start, so one present means
    this run stopped in the stage run_phase names."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3

        class Args:
            pass

        args = Args()
        args.slice_dir = str(slice_dir)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detached_run.cmd_status(args)
        assert "run_phase=acceptance (bailed)" in out.getvalue()
        (slice_dir / "bailout.json").unlink()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detached_run.cmd_status(args)
        assert "run_phase=acceptance  " in out.getvalue()
        assert "(bailed)" not in out.getvalue()


def test_wait_answers_2_when_there_is_no_run_to_wait_on():
    with tempfile.TemporaryDirectory() as tmp:
        code, _, err = wait(Path(tmp) / "nope")
        assert code == 2 and "not found" in err
        slice_dir = run_record(tmp)
        code, _, err = wait(slice_dir)
        assert code == 2 and "never started" in err


def test_wait_answers_0_with_the_exit_and_the_document():
    """A signal, not a report: the exit, the reason and the document to
    register — no log line, no details, nothing a session reads to decide
    whether to wait again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"run_phase": "acceptance", "exit": {"code": 4, "ts": "t"}},
            bail={"reason": "operator_question", "phase": "3",
                  "question": True, "details": "which auth?\nline two",
                  "document": "/specs/slices/075_waited/asks/1-run-question.md"},
            log="[10:00:00] [P3] [code-writer] → question: which auth?\n")
        code, out, _ = wait(slice_dir)
        assert code == 0
        assert out.splitlines() == [
            "ended: exit 4", "reason: operator_question (P3)",
            "document: /specs/slices/075_waited/asks/1-run-question.md",
            f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}"]
    # the renders the document carries, a line each after it (AIWF-167)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"run_phase": "phases", "exit": {"code": 4, "ts": "t"}},
            bail={"reason": "operator_question", "phase": "3",
                  "question": True, "details": "which header?",
                  "document": "/specs/slices/075_waited/asks/1-run-question.md",
                  "attach": ["renders/P3/a.png", "renders/P3/b.svg"]})
        code, out, _ = wait(slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 4", "reason: operator_question (P3)",
            "document: /specs/slices/075_waited/asks/1-run-question.md",
            f"attach: {os.path.abspath(slice_dir / 'renders/P3/a.png')}",
            f"attach: {os.path.abspath(slice_dir / 'renders/P3/b.svg')}",
            f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}"])
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"exit": {"code": 3, "ts": "t"}},
            bail={"reason": "blocked", "phase": None, "question": False,
                  "details": "x", "document": None})
        code, out, _ = wait(slice_dir)
        assert out.splitlines() == [
            "ended: exit 3", "reason: blocked",
            f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"run_phase": "done", "exit": {"code": 0, "ts": "t"}})
        code, out, _ = wait(slice_dir)
        assert (code, out) == (0, "ended: exit 0\n")


def test_wait_answers_0_with_the_halt_and_where_it_stopped():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"run_phase": "phases", "exit": {"code": 7, "ts": "t"},
                        "halts": [{"at": "before P1", "run_phase": "phases",
                                   "ts": "t"},
                                  {"at": "before P3", "run_phase": "phases",
                                   "ts": "t"}]})
        code, out, _ = wait(slice_dir)
        assert code == 0
        assert out.splitlines() == ["ended: exit 7", "halted: before P3"]


def test_wait_answers_5_with_the_wait_to_re_arm_and_nothing_else():
    log = ("[03:00:00] [P2] [code-reviewer] session starting\n"
           "    [P2] [code-reviewer] [1s] [text] Reading the diff.\n")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=RUNNING_STATE, log=log)
        with holding(slice_dir):
            code, out, _ = wait(slice_dir)
        assert code == detached_run.WAIT_RUNNING == 5
        assert out.splitlines() == [
            "running", f"next: python3 {run_loop.SCRIPT} wait "
                       f"{os.path.abspath(slice_dir)}",
            detached_run.wait_timeout_line()]


def test_wait_running_names_the_phase_the_step_and_the_time_in_it():
    """The `running` line says where the run stands, from the step its
    state holds active; a step an older loop started, with no time, says
    what it can, and a state with no active step says `running` alone."""
    started = (datetime.now().astimezone()
               - timedelta(minutes=12, seconds=5)).isoformat()
    active = {"code": "P4.review-2", "label": "P4 · review 2",
              "state": "active", "started": started}
    cases = [(active, "running: P4 review r2, 12m"),
             (dict(active, code="P4.code"), "running: P4 code, 12m"),
             (dict(active, code="wrap-up"), "running: wrap-up, 12m"),
             ({k: v for k, v in active.items() if k != "started"},
              "running: P4 review r2"),
             (dict(active, state="done"), "running")]
    for step, line in cases:
        with tempfile.TemporaryDirectory() as tmp:
            state = dict(RUNNING_STATE,
                         progress=steps_of("P3.code", "P3.review") + [step])
            slice_dir = run_record(tmp, state=state)
            with pilot(), holding(slice_dir):
                code, out, _ = wait(slice_dir)
            assert code == detached_run.WAIT_RUNNING
            assert out.splitlines() == [
                line, f"next: python3 {run_loop.SCRIPT} wait "
                      f"{os.path.abspath(slice_dir)}",
                detached_run.wait_timeout_line()], step


def test_wait_answers_running_while_the_recorded_driver_runs_on_a_free_lock():
    """A run.lock put back under a live driver reads free; the pid the
    state records, on this host, still says `running` — never `gone` while
    that driver runs, and `gone` or the exit once it does not."""
    with tempfile.TemporaryDirectory() as tmp:
        with live_process() as child:
            state = dict(RUNNING_STATE, driver=driver_record(child.pid))
            slice_dir = run_record(tmp, state=state, note="")
            assert not loop_locks.lock_held(slice_dir / "run.lock")
            code, out, _ = wait(slice_dir)
            assert code == detached_run.WAIT_RUNNING
            assert out.splitlines()[:2] == [
                "running", f"next: python3 {run_loop.SCRIPT} wait "
                           f"{os.path.abspath(slice_dir)}"]
            # the wait ends as the driver does
            timer = threading.Timer(0.2, child.kill)
            timer.start()
            try:
                with patched(detached_run, WAIT_POLL=0.02):
                    code, out, _ = wait(slice_dir, for_seconds=30)
            finally:
                timer.join()
            assert code == detached_run.WAIT_KILLED, out
        code, out, _ = wait(slice_dir)
        assert code == detached_run.WAIT_KILLED
        assert out.splitlines()[0] == "gone: the driver left no exit record"
        state["exit"] = {"code": 0, "ts": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        code, out, _ = wait(slice_dir)
        assert (code, out) == (0, "ended: exit 0\n")


def test_wait_answers_6_for_a_driver_gone_without_an_exit_record():
    note = "host: pod\npid: 4242\nstarted: 2026-10-01T03:00:00+00:00\n"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=RUNNING_STATE, note=note,
                               log="[03:00:00] [P2] start\n")
        code, out, _ = wait(slice_dir)
        assert code == detached_run.WAIT_KILLED == 6
        assert out.splitlines() == [
            "gone: the driver left no exit record",
            f"next: python3 {run_loop.SCRIPT} run "
            f"{os.path.abspath(slice_dir)} --resume --detach"]


def test_wait_names_a_newer_plugins_commands():
    """The loop goes on from that one by itself, and the session's next call
    with it, so that no older `wait` reads what a newer loop writes."""
    with tempfile.TemporaryDirectory() as tmp, releases(tmp) as new:
        new.install()
        slice_dir = run_record(tmp, state=RUNNING_STATE)
        where = os.path.abspath(slice_dir)
        with holding(slice_dir):
            assert wait(slice_dir)[1].splitlines()[1] == (
                f"next: python3 {new.script()} wait {where}")
            _, _, err = call(run_loop.cmd_wait, slice_dir=str(slice_dir), for_seconds=1)
            assert f"next: python3 {new.script()} wait {where}" in err
        assert wait(slice_dir)[1].splitlines()[1] == (
            f"next: python3 {new.script()} run {where} --resume --detach")
        (slice_dir / "bailout.json").write_text('{"reason": "blocked"}')
        (slice_dir / "state.json").write_text(json.dumps(
            {"run_phase": "done", "exit": {"code": 3, "pass": "fixes"}}))
        assert wait(slice_dir)[1].splitlines()[-1] == (
            f"next: python3 {new.script()} fixes {where} --detach")


def test_wait_returns_when_the_driver_lets_the_lock_go():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=RUNNING_STATE)
        fd = os.open(slice_dir / "run.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)

        def finish():
            state = dict(RUNNING_STATE, exit={"code": 0, "ts": "t"})
            (slice_dir / "state.json").write_text(json.dumps(state))
            os.close(fd)

        timer = threading.Timer(0.2, finish)
        timer.start()
        try:
            with patched(detached_run, WAIT_POLL=0.02):
                code, out, _ = wait(slice_dir, for_seconds=30)
        finally:
            timer.join()
        assert code == 0 and out.startswith("ended: exit 0")


def test_wait_stays_inside_the_bash_tools_ten_minutes():
    assert detached_run.WAIT_DEFAULT < 600


def test_wait_sizes_its_default_a_minute_under_the_bash_tools_cap():
    def default(cap):
        return detached_run.wait_default({"BASH_MAX_TIMEOUT_MS": cap})

    assert detached_run.wait_default({}) == detached_run.WAIT_DEFAULT == 540
    assert default("3600000") == detached_run.WAIT_CEILING == 3300
    assert [default("1200000"), default(" 900000\n"), default("600000"),
            default("61000"), default("61999")] == [1140, 840, 540, 1, 1]
    # not a whole number of milliseconds, or nothing left under the cap
    for cap in ("", "an hour", "3.6e6", "3600000ms", "60999", "0", "-1"):
        assert default(cap) == 540, cap


def test_every_next_wait_line_is_followed_by_the_bash_calls_timeout():
    """AIWF-132's review: since 0.10.39, 12 of 221 stage waits passed
    `timeout: 600000` on a host that allows 3600000, ran past it and were
    moved to the background. The line after a `next:` that names a wait is
    the timeout to pass: the cap where one is set, the tool's ten minutes
    otherwise; a relaunch gets none."""
    def line(cap=None):
        return detached_run.wait_timeout_line(
            {} if cap is None else {"BASH_MAX_TIMEOUT_MS": cap})

    assert line("3600000") == "timeout: 3600000"
    assert line(" 1200000\n") == "timeout: 1200000"
    assert line() == "timeout: 600000"
    for cap in ("", "an hour", "3.6e6", "0", "-1"):
        assert line(cap) == "timeout: 600000", cap
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    for cap, said in (("3600000", "timeout: 3600000"),
                      (None, "timeout: 600000")):
        environ = {k: v for k, v in env.items() if k != "BASH_MAX_TIMEOUT_MS"}
        if cap is not None:
            environ["BASH_MAX_TIMEOUT_MS"] = cap
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = run_record(tmp, state=RUNNING_STATE)
            where = os.path.abspath(slice_dir)
            with patched(os, environ=environ):
                with holding(slice_dir):
                    code, out, _ = wait(slice_dir)
                assert (code, out.splitlines()) == (detached_run.WAIT_RUNNING, [
                    "running", f"next: python3 {run_loop.SCRIPT} wait {where}",
                    said])
                code, out, _ = wait(slice_dir)
                assert code == detached_run.WAIT_KILLED
                assert out.splitlines() == [
                    "gone: the driver left no exit record",
                    f"next: python3 {run_loop.SCRIPT} run {where} "
                    "--resume --detach"]
                loop = type("Loop", (), {"log_path": slice_dir / "log.txt"})()
                printed = io.StringIO()
                with patched(detached_run, detach=lambda body, log: (4242, 0, "")), \
                        contextlib.redirect_stdout(printed):
                    detached_run.run_detached(loop, slice_dir)
                assert printed.getvalue().splitlines()[-2:] == [
                    f"next: python3 {run_loop.SCRIPT} wait {where}", said]


def test_wait_with_no_for_waits_the_default_this_environment_gives():
    """The CLI's `--for` default is the session's own cap, read at the
    call: BASH_MAX_TIMEOUT_MS=61000 leaves one second."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    env["BASH_MAX_TIMEOUT_MS"] = "61000"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=RUNNING_STATE)
        with holding(slice_dir):
            t0 = time.monotonic()
            done = subprocess.run(
                [sys.executable, str(run_loop.SCRIPT), "wait", str(slice_dir)],
                env=env, capture_output=True, text=True, timeout=60)
            took = time.monotonic() - t0
        assert done.returncode == detached_run.WAIT_RUNNING, done.stderr
        assert done.stdout.splitlines()[0] == "running"
        assert 1 <= took < 30
    # in the loop's own `wait`, None is the default
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=RUNNING_STATE)
        with holding(slice_dir), patched(detached_run, wait_default=lambda: 0):
            code, _, _ = wait(slice_dir, for_seconds=None)
        assert code == detached_run.WAIT_RUNNING


def test_wait_floor_is_the_default_wait_itself():
    """AIWF-317: under a nine-minute floor a hurried session could still take
    six waits where one does."""
    def floor(cap):
        return detached_run.wait_floor({"BASH_MAX_TIMEOUT_MS": cap})

    assert detached_run.wait_floor({}) == detached_run.WAIT_DEFAULT == 540
    assert [floor("3600000"), floor("600000"), floor("120000")] \
        == [3300, 540, 60]
    for cap in ("3600000", "600000", "120000"):
        assert floor(cap) == detached_run.wait_default(
            {"BASH_MAX_TIMEOUT_MS": cap})


def test_wait_refuses_a_short_for_while_the_driver_runs():
    """AIWF-312: Claude Code's "make slow commands finish sooner" took two
    stage sessions down to `--for 10`. The refusal comes at once, publishes
    nothing and hands back the wait to run; at the floor, and on a run that
    ended or is gone, `--for` is taken as given."""
    def short(slice_dir, seconds):
        return call(run_loop.cmd_wait, slice_dir=str(slice_dir),
                    for_seconds=seconds)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=RUNNING_STATE)
        sent = []
        with patched(detached_run, wait_floor=lambda: 1), \
                patched(step_lists, StatePublisher=lambda *a, **kw: sent.append(a)), \
                holding(slice_dir):
            for seconds in (0, 0.5):
                code, out, err = short(slice_dir, seconds)
                assert (code, out) == (2, "")
                assert err.startswith(
                    f"Error: --for {seconds:g} is too short.")
                assert err.splitlines()[-2:] == [
                    f"next: python3 {run_loop.SCRIPT} wait "
                    f"{os.path.abspath(slice_dir)}",
                    detached_run.wait_timeout_line()]
        assert sent == []
        with patched(detached_run, wait_floor=lambda: 1), holding(slice_dir):
            assert short(slice_dir, 1)[0] == detached_run.WAIT_RUNNING
        assert short(slice_dir, 10)[0] == detached_run.WAIT_KILLED
        state = dict(RUNNING_STATE, exit={"code": 0, "ts": "t"})
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert short(slice_dir, 10)[:2] == (0, "ended: exit 0\n")


def driver_moving(slice_dir, *lists, exit_code=0):
    """`lock_held` for a driver that, between one probe and the next, moves
    its list on to each of `lists` in turn, and then exits."""
    probes = []

    def lock_held(path):
        probes.append(path)
        state = json.loads((slice_dir / "state.json").read_text())
        if len(probes) <= len(lists):
            state["progress"] = lists[len(probes) - 1]
        else:
            state["exit"] = {"code": exit_code, "ts": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        return len(probes) <= len(lists)
    return lock_held


def wait_lines(slice_dir):
    return [line for line in (slice_dir / "log.txt").read_text().splitlines()
            if "[wait]" in line]


WAIT_LINE_RE = re.compile(
    r"^\[\d\d:\d\d:\d\d\] \[wait\] Pilot progress not published: (.+)$")


def as_sent(steps):
    """`steps` as a publication sends them: every one with its kind, its
    mark and its conversations, since a call clears a field it leaves out."""
    return [dict(s, kind=pilot_steps.kind_of(s["code"]),
                 marked=False, conversations=[]) for s in steps]


def test_wait_publishes_at_its_first_probe_each_change_and_its_return():
    first, second = steps_of("P1.code"), steps_of("P1.code", "P1.review")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=dict(RUNNING_STATE, progress=first))
        # probe 1 finds the list as it was, probe 2 a new one, and the
        # driver is gone at probe 3
        moving = driver_moving(slice_dir, first, second)
        with pilot() as fake, patched(loop_locks, lock_held=moving), \
                patched(detached_run, WAIT_POLL=0):
            code, out, err = wait(slice_dir, for_seconds=30)
        assert (code, out, err) == (0, "ended: exit 0\n", "")
        assert fake.sent == [as_sent(first), as_sent(second),
                             as_sent(second)]
        assert wait_lines(slice_dir) == []


def test_wait_logs_each_failure_once_per_invocation_as_whole_lines():
    cases = [
        ("down", None, f"no answer from {PILOT_URL}: URLError: connection "
                       "refused"),
        ("refused", None, "Pilot refused it: steps: invalid"),
        ("ok", {}, "no PILOT_TOKEN/PILOT_MCP_URL in this session's "
                   "environment"),
    ]
    for mode, env, why in cases:
        with tempfile.TemporaryDirectory() as tmp:
            lists = [steps_of("P1.code"), steps_of("P1.code", "P1.review"),
                     steps_of("P1.code", "P1.review", "sweep")]
            slice_dir = run_record(
                tmp, state=dict(RUNNING_STATE, progress=lists[0]),
                log="[03:00:00] [P1] start\n")
            for _ in range(2):
                (slice_dir / "state.json").write_text(
                    json.dumps(dict(RUNNING_STATE, progress=lists[0])))
                with pilot(mode, env) as fake, patched(detached_run, WAIT_POLL=0), \
                        patched(loop_locks,
                                lock_held=driver_moving(slice_dir, *lists)):
                    code, out, _ = wait(slice_dir, for_seconds=30)
                assert (code, out) == (0, "ended: exit 0\n"), mode
                assert len(fake.sent) == (0 if env == {} else 4), mode
            # one line per `wait`, each whole, after what the driver wrote
            log = (slice_dir / "log.txt").read_text()
            assert log.startswith("[03:00:00] [P1] start\n"), mode
            assert log.endswith("\n") and log.count("\n") == 3, mode
            assert [WAIT_LINE_RE.match(line).group(1)
                    for line in log.splitlines()[1:]] == [why, why], mode


def test_wait_says_and_exits_the_same_with_pilot_there_failing_or_absent():
    where = None

    def expected(kind):
        if kind == "ended":
            return 0, ["ended: exit 0"]
        if kind == "running":
            return 5, ["running", f"next: python3 {run_loop.SCRIPT} wait "
                                  f"{where}", detached_run.wait_timeout_line()]
        return 6, ["gone: the driver left no exit record",
                   f"next: python3 {run_loop.SCRIPT} run {where} "
                   "--resume --detach"]

    for mode, env in (("ok", None), ("down", None), ("refused", None),
                      ("ok", {})):
        for kind in ("ended", "running", "gone"):
            with tempfile.TemporaryDirectory() as tmp:
                state = dict(RUNNING_STATE, progress=steps_of("P1.code"))
                if kind == "ended":
                    state["exit"] = {"code": 0, "ts": "t"}
                slice_dir = run_record(tmp, state=state)
                where = os.path.abspath(slice_dir)
                with pilot(mode, env), contextlib.ExitStack() as stack:
                    if kind == "running":
                        stack.enter_context(holding(slice_dir))
                    code, out, err = wait(slice_dir)
                assert (code, out.splitlines(), err) == \
                    (*expected(kind), ""), (mode, env, kind)


def test_wait_on_a_state_with_no_steps_publishes_and_logs_nothing():
    for env in (None, {}):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = run_record(tmp, state=RUNNING_STATE,
                                   log="[03:00:00] [P2] start\n")
            with pilot(env=env) as fake:
                code, _, _ = wait(slice_dir)
            assert code == detached_run.WAIT_KILLED
            assert fake.sent == []
            assert (slice_dir / "log.txt").read_text() == \
                "[03:00:00] [P2] start\n"


def test_stop_on_a_free_lock_says_nothing_runs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state={}, note="host: h\npid: 1\n")
        code, out, _ = stop(slice_dir)
        assert code == 1 and "no driver is running" in out


def test_stop_refuses_a_driver_on_another_host():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state={})
        with holding(slice_dir, note="host: elsewhere\npid: 1\n"):
            code, _, err = stop(slice_dir)
        assert code == 2 and "runs on host elsewhere" in err
        with holding(slice_dir,
                     note="environment: env-b\nhost: elsewhere\npid: 1\n"):
            code, _, err = stop(slice_dir)
        assert code == 2
        assert "runs on host elsewhere (environment env-b)" in err


# A driver in miniature: holds run.lock with the real note's shape, and on
# SIGINT records its exit and lets the lock go, as RunLoop.run does. With
# `ignore` it starts the way a background job may — SIGINT ignored, which is
# why the detached driver resets it.
DRIVER_CHILD = """\
import fcntl, json, os, signal, socket, sys, time
slice_dir, mode = sys.argv[1], sys.argv[2]
signal.signal(signal.SIGINT, signal.SIG_IGN if mode == "ignore"
              else signal.default_int_handler)
fd = os.open(os.path.join(slice_dir, "run.lock"), os.O_RDWR | os.O_CREAT)
fcntl.flock(fd, fcntl.LOCK_EX)
os.write(fd, f"host: {socket.gethostname()}\\npid: {os.getpid()}\\n".encode())
try:
    print("ready", flush=True)
    while True:
        time.sleep(0.02)
except KeyboardInterrupt:
    with open(os.path.join(slice_dir, "state.json"), "w") as f:
        json.dump({"exit": {"code": 130, "ts": "t"}}, f)
    os.ftruncate(fd, 0)
    sys.exit(130)
"""


def driver_child(slice_dir, mode="default"):
    child = subprocess.Popen(
        [sys.executable, "-c", DRIVER_CHILD, str(slice_dir), mode],
        stdout=subprocess.PIPE, text=True)
    assert child.stdout.readline() == "ready\n"
    return child


def test_stop_interrupts_the_driver_and_waits_for_the_lock():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state={})
        child = driver_child(slice_dir)
        try:
            with patched(detached_run, STOP_POLL=0.02):
                code, out, _ = stop(slice_dir)
            assert child.wait(timeout=10) == 130
        finally:
            child.kill()
            child.wait()
        assert code == 0, out
        assert f"sent SIGINT to the driver (pid {child.pid})" in out
        assert out.splitlines()[-1] == "stopped: exit 130"
        assert not loop_locks.lock_held(slice_dir / "run.lock")


def test_stop_gives_up_on_a_driver_that_keeps_the_lock():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state={})
        child = driver_child(slice_dir, "ignore")
        try:
            with patched(detached_run, STOP_POLL=0.02, STOP_WAIT=0.2):
                code, out, _ = stop(slice_dir)
            assert child.poll() is None
        finally:
            child.kill()
            child.wait()
        assert code == 1 and "still holds run.lock" in out


# The handshake, around bodies that stand in for the run.

def await_file(path, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not path.exists():
        assert time.monotonic() < deadline, f"{path} never appeared"
        time.sleep(0.01)
    time.sleep(0.05)   # written whole: the child renames it into place
    return path.read_text()


def test_detach_relays_a_refusal_with_its_code():
    def refuse(started):
        print("Error: state.json exists. Pass --resume", file=sys.stderr)
        sys.exit(2)

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.txt"
        assert detached_run.detach(refuse, log) == (
            None, 2, "Error: state.json exists. Pass --resume\n")
        assert not log.exists()


def test_detach_relays_a_crash_and_a_death_before_the_start():
    def crash(started):
        raise ValueError("boom")

    def die(started):
        os._exit(9)

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.txt"
        pid, code, text = detached_run.detach(crash, log)
        assert (pid, code) == (None, 1) and "ValueError: boom" in text
        pid, code, text = detached_run.detach(die, log)
        assert (pid, code) == (None, 1) and "died before it started" in text


def test_detach_refuses_beside_another_thread_of_its_process():
    """The one word on it: pyproject.toml's filter hides Python's own warning
    at such a fork. An xdist worker's thread is not counted, or every test
    here that detaches would be refused."""
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.txt"
        lock = loop_locks.SliceLock(Path(tmp) / "run.lock")
        assert lock.acquire() is None    # its heartbeat is the driver's thread
        try:
            assert detached_run.detach(lambda started: started(), log) == (
                None, 1, "Error: cannot detach the driver: another thread "
                "runs in this process ('heartbeat run.lock'), and a lock it "
                "holds at the fork would stay held in the driver for good. "
                "Detach before that thread starts.\n")
        finally:
            lock.release()
        assert not log.exists()
        pid, code, text = detached_run.detach(lambda started: started(), log)
        assert pid and (code, text) == (0, "")


def test_detach_returns_the_started_drivers_pid_and_leaves_it_running():
    """The driver runs on in a session of its own with SIGINT live — even
    where it was launched with SIGINT ignored — and after the start its
    stderr is log.txt."""
    def body(started):
        print("before the start", file=sys.stderr)
        started()
        print("after the start", file=sys.stderr)
        print("stdout goes nowhere")
        facts = {"pid": os.getpid(), "sid": os.getsid(0),
                 "sigint": signal.getsignal(signal.SIGINT)
                 is signal.default_int_handler}
        tmp_path = done.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(facts))
        os.replace(tmp_path, done)
        raise RuntimeError("a traceback after the start")

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.txt"
        log.write_text("earlier run\n")
        done = Path(tmp) / "facts.json"
        saved = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            pid, code, text = detached_run.detach(body, log)
        finally:
            signal.signal(signal.SIGINT, saved)
        assert code == 0 and text == "before the start\n"
        facts = json.loads(await_file(done))
        assert facts["pid"] == pid != os.getpid()
        assert facts["sid"] != os.getsid(0)
        assert facts["sigint"] is True
        deadline = time.monotonic() + 5
        while "RuntimeError" not in log.read_text():
            assert time.monotonic() < deadline, log.read_text()
            time.sleep(0.01)
        written = log.read_text()
        assert written.startswith("earlier run\nafter the start\n")
        assert "stdout goes nowhere" not in written


def test_a_detached_drivers_stderr_follows_a_log_that_is_replaced():
    def body(started):
        started()
        print("before", file=sys.stderr)
        replaced(log).close()
        raise RuntimeError("a traceback after the log was replaced")

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.txt"
        pid, code, text = detached_run.detach(body, log)
        assert pid and (code, text) == (0, "")
        deadline = time.monotonic() + 5
        while not log.exists() or "RuntimeError" not in log.read_text():
            assert time.monotonic() < deadline, log.read_text()
            time.sleep(0.01)
        assert log.read_text().startswith(THEIRS + "Traceback")


def test_run_detach_prints_the_pid_and_the_wait_to_follow():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "074_x"
        slice_dir.mkdir()
        (slice_dir / "log.txt").write_text("12345\n")
        loop = type("Loop", (), {"log_path": slice_dir / "log.txt"})()
        out = io.StringIO()
        with patched(detached_run, detach=lambda body, log: (4242, 0, "")), \
                contextlib.redirect_stdout(out):
            detached_run.run_detached(loop, slice_dir)
        lines = out.getvalue().splitlines()
        assert "pid 4242" in lines[0]
        assert lines[-2:] == [f"next: python3 {run_loop.SCRIPT} wait "
                              f"{os.path.abspath(slice_dir)}",
                              detached_run.wait_timeout_line()]
        err = io.StringIO()
        with patched(detached_run, detach=lambda body, log: (None, 2, "Error: x\n")), \
                contextlib.redirect_stderr(err):
            try:
                detached_run.run_detached(loop, slice_dir)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("a refusal did not exit")
        assert err.getvalue() == "Error: x\n"


def test_a_detached_run_refuses_and_runs_through_the_real_handshake():
    """The run itself under `detach`: a resume-less second start comes back
    as the parent's exit 2, and a run that starts is waited on to its exit
    record."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)

        def body(started):
            r.on_start = started
            r.run()

        pid, code, text = detached_run.detach(body, r.log_path)
        assert code == 0 and pid, text
        with patched(detached_run, WAIT_POLL=0.02):
            code, out, _ = wait(slice_dir, for_seconds=30)
        assert code == 0, out
        assert out.splitlines() == ["ended: exit 0"]

        again = ScriptedLoop(slice_dir, [], repo_root=repo)

        def body2(started):
            again.on_start = started
            again.run()

        pid, code, text = detached_run.detach(body2, again.log_path)
        assert (pid, code) == (None, 2) and "Pass --resume" in text
        assert exit_record(slice_dir)["code"] == 0


def test_status_prints_what_the_spec_repo_has_unpushed():
    record = {"tip": "0123456789abcdef0123", "ahead": 2,
              "environment": "env-a", "since": "2026-11-13T03:00:00+01:00",
              "error": "git push refused: ! [rejected] main -> main (fetch "
                       "first)"}
    state = {"slice": "075_waited", "run_phase": "phases",
             "spec_unpushed": record}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=state)
        assert status_lines(slice_dir)[2] == (
            "  spec repo unpushed since 2026-11-13T03:00:00+01:00: "
            "0123456789ab, 2 ahead, environment env-a — git push refused: "
            "! [rejected] main -> main (fetch first)")
        record.update(ahead=None, environment=None)
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert status_lines(slice_dir)[2] == (
            "  spec repo unpushed since 2026-11-13T03:00:00+01:00: "
            "0123456789ab, ? ahead, environment (unset) — git push refused: "
            "! [rejected] main -> main (fetch first)")
        del state["spec_unpushed"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert not [line for line in status_lines(slice_dir)
                    if "unpushed" in line]


def test_wait_relaunches_a_gone_fixes_pass_with_its_own_command():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state={
            "run_phase": "done", "driver": {"pid": 1, "pass": "fixes"},
            "fixes": {"stage": "dispatch", "entries": {"B1": {"state": "pending"}}}})
        code, out, _ = wait(slice_dir)
        assert code == detached_run.WAIT_KILLED
        assert out.splitlines()[1] == (
            f"next: python3 {run_loop.SCRIPT} fixes "
            f"{os.path.abspath(slice_dir)} --detach")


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
