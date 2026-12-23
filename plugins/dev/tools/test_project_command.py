"""Tests for project_command — a project's command run by the driver, and ended
with every process it started. All of them run real processes, each command in a
folder of its own: a process whose working directory is that folder is one the
command started, and that is how a test sees what is left of it, by nothing the
module itself goes by.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_project_command.py` or via pytest.
"""

import contextlib
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import project_command as pc  # noqa: E402

# What a wrapper left behind does: it says that it runs, and a second later it
# has pushed.
PUSH = "touch ready; sleep 1; touch pushed"
# The same from one that SIGTERM does not end.
STUBBORN = f"trap '' TERM; {PUSH}"
UNTIL_READY = "while [ ! -e ready ]; do sleep 0.02; done"


class Stop(Exception):
    """What a test's `look` ends a wait with."""


def left(folder):
    """The live processes that were started in `folder` or under it."""
    found = []
    for entry in Path("/proc").iterdir():
        # a zombie has no working directory to read
        with contextlib.suppress(OSError):
            if entry.name.isdigit() and Path(
                    os.readlink(entry / "cwd")).is_relative_to(folder):
                found.append(int(entry.name))
    return sorted(found)


@contextlib.contextmanager
def a_folder():
    """A folder for one command, and nothing left of the command after the
    test, one that failed too."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        try:
            yield folder
        finally:
            for pid in left(folder):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)


def once_ready(folder, error=Stop):
    """A `look` that ends the wait once the command says that it runs."""
    def look():
        if (folder / "ready").exists():
            raise error
    return look


def run(cmd, folder, look=None, cap=60, marked=True):
    """The command's exit, or the class of what came out of `look`."""
    env = {pc.DIR_ENV: str(folder / "own")} if marked else {}
    try:
        return pc.run(cmd, folder, env, folder / "log", cap, 0.02, look)
    except (Stop, KeyboardInterrupt, SystemExit) as e:
        return type(e)


def test_the_exit_and_the_output_are_kept():
    with a_folder() as folder:
        assert pc.run('echo "$DEV_PUSH_BRANCH in $(pwd)"; echo no >&2; '
                      "read x || echo nothing to read; exit 7", folder,
                      {"DEV_PUSH_BRANCH": "main"}, folder / "log", 60, 1) == 7
        assert (folder / "log").read_text() == (
            f"main in {folder}\nno\nnothing to read\n")


def test_a_command_that_outlives_the_cap_is_ended():
    with a_folder() as folder:
        t0 = time.monotonic()
        assert run("(sleep 50; touch pushed) & sleep 50", folder, cap=0.5) is None
        assert 0.5 <= time.monotonic() - t0 < 10
        assert left(folder) == []


def test_what_look_raises_ends_the_command_and_comes_through():
    for error in (Stop, KeyboardInterrupt, SystemExit):
        with a_folder() as folder:
            assert run(f"{PUSH}; sleep 50", folder,
                       once_ready(folder, error)) is error
            assert left(folder) == [], error


def test_a_command_under_timeout_is_ended():
    """`timeout` makes a process group of its own, called by the command or
    by a script of the project's that nobody reads for it. The script's name
    is one that a reading of /proc's `stat` can trip over."""
    script = "a) Z 1 (b"
    with a_folder() as folder:
        (folder / script).write_text(
            f"#!/bin/sh\ntimeout 60 sh -c '{PUSH}'\n")
        (folder / script).chmod(0o755)
        for cmd in (f"timeout 60 sh -c '{PUSH}'",
                    f"timeout 60 sh -c '{PUSH}'; echo done", f"'./{script}'"):
            for marked in (True, False):
                (folder / "ready").unlink(missing_ok=True)
                assert run(cmd, folder, once_ready(folder),
                           marked=marked) is Stop
                assert left(folder) == [], (cmd, marked)
        time.sleep(1.1)
        assert not (folder / "pushed").exists()


def test_a_child_that_ignores_sigterm_is_killed_after_the_grace():
    with a_folder() as folder, mock.patch.object(pc, "GRACE_S", 0.3):
        t0 = time.monotonic()
        assert run(f'sh -c "{STUBBORN}" & {UNTIL_READY}; exit 3', folder) == 3
        assert time.monotonic() - t0 >= 0.3
        assert left(folder) == [] and not (folder / "pushed").exists()


def test_a_second_interrupt_ends_the_grace():
    with a_folder() as folder, mock.patch.object(pc, "GRACE_S", 50):
        again = threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGINT))

        def look():
            if (folder / "ready").exists():
                again.start()
                raise Stop

        t0 = time.monotonic()
        try:
            assert run(f'sh -c "{STUBBORN}; sleep 50"', folder,
                       look) is KeyboardInterrupt
        finally:
            again.cancel()
        assert time.monotonic() - t0 < 20 and left(folder) == []


def test_a_parent_is_signalled_before_its_child():
    """A shell whose command is ended ahead of it starts the next one."""
    sent, send = [], pc._send

    def kept(proc, sig):
        sent.append(proc)
        send(proc, sig)

    with a_folder() as folder, mock.patch.object(pc, "_send", kept):
        assert run("timeout 60 sh -c ': > ready; exec sleep 50'; touch pushed",
                   folder, once_ready(folder)) is Stop
        assert not (folder / "pushed").exists()
    shell, timeout, sleep = sent
    assert (timeout.parent, sleep.parent) == (shell.pid, timeout.pid)


def test_a_child_with_a_session_of_its_own_is_ended():
    with a_folder() as folder:
        # its parent is gone: the variable alone says whose it is
        assert run(f"(setsid sh -c '{PUSH}' &); {UNTIL_READY}", folder) == 0
        assert left(folder) == []
    with a_folder() as folder, mock.patch.object(pc, "GRACE_S", 0.3):
        # without the variable its parent does, which is gone by the SIGKILL
        assert run(f'setsid sh -c "{STUBBORN}"; true', folder,
                   once_ready(folder), marked=False) is Stop
        assert left(folder) == []


def test_a_child_that_only_just_started_is_ended():
    """The shell is gone while its child still makes a session, starts another
    child or execs, so /proc is read in the middle of all that."""
    with a_folder() as folder:
        for cmd in ("setsid sleep 50 & exit 0",
                    "setsid sh -c 'sh -c \"sleep 50; true\" & true' & exit 0"):
            for _ in range(5):
                assert run(cmd, folder) == 0
                assert left(folder) == [], cmd


def test_an_environment_that_an_exec_hides_is_read_again():
    in_exec, over = {51: b"0", 23: b"4096"}, {51: b"9", 23: b"4096"}
    kernels = {51: b"0", 23: b"0"}
    for stats, reads, came in (
            ([in_exec, in_exec], [b"", b"", b"A=1\0"], b"A=1\0"),
            ([over], [b"", b"A=1\0"], b"A=1\0"),    # it ended in between
            ([over], [b"", b""], b""),               # there is none
            ([kernels], [b"", b""], b"")):
        with mock.patch.object(pc, "_stat", side_effect=stats), \
                mock.patch.object(pc.Path, "read_bytes", side_effect=reads):
            assert pc._environ(7) == came


def test_a_process_started_during_the_reading_is_in_it():
    """Its parent can be gone when it is the parent's turn to be read."""
    with a_folder() as folder, subprocess.Popen(
            ["sleep", "50"], cwd=folder) as child:
        now = os.listdir("/proc")
        before = [entry for entry in now if entry != str(child.pid)]
        with mock.patch.object(pc.os, "listdir", side_effect=[before, now, now]):
            assert child.pid in pc._processes(pc.DIR_ENV)
        child.kill()


def test_a_child_left_in_the_background_is_ended():
    with a_folder() as folder:
        assert run(f"({PUSH}) & {UNTIL_READY}; exit 0", folder) == 0
        assert left(folder) == [] and not (folder / "pushed").exists()


def test_a_command_that_left_nothing_costs_one_look():
    with a_folder() as folder, mock.patch.object(
            pc, "_processes", wraps=pc._processes) as looks:
        assert run("exit 0", folder) == 0
        assert looks.call_count == 1


def test_a_process_nothing_can_end_does_not_hold_the_driver():
    with a_folder() as folder, mock.patch.multiple(
            pc, GRACE_S=0.1, KILL_S=0.1, _send=lambda proc, sig: None):
        t0 = time.monotonic()
        assert run("exec sleep 50", folder, cap=0.2) is None
        assert time.monotonic() - t0 < 10
        # nor is it told as ended
        assert left(folder) and pc.end_left(pc.DIR_ENV, folder) == []


def test_a_later_process_of_the_same_pid_is_left_alone():
    with a_folder() as folder, subprocess.Popen(
            ["sleep", "50"], cwd=folder) as child:
        proc = pc._processes(pc.DIR_ENV)[child.pid]
        pc._send(proc._replace(start=proc.start - 1), signal.SIGKILL)
        time.sleep(0.1)
        assert child.poll() is None
        pc._send(proc, signal.SIGKILL)
        assert child.wait(10) == -signal.SIGKILL


# -- what a killed driver left -------------------------------------------------

DRIVER = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import project_command as pc
folder = Path(sys.argv[2])
pc.run(sys.argv[3], folder, {pc.DIR_ENV: str(folder / "delivery" / "r1")},
       folder / "log", 60, 1)
"""


def killed_driver(folder, cmd):
    """`cmd` as a driver leaves it that is killed by itself: SIGKILL."""
    with subprocess.Popen([sys.executable, "-c", DRIVER, str(TOOLS),
                           str(folder), cmd], cwd="/") as driver:
        deadline = time.monotonic() + 30
        while not (folder / "ready").exists():
            assert time.monotonic() < deadline, "the command never started"
            time.sleep(0.02)
        driver.kill()


def test_what_a_killed_driver_left_is_ended_by_the_next():
    with a_folder() as top:
        # the second's name starts with the first's, and it is not under it
        ours, other = top / "001", top / "001_other"
        for folder in (ours, other):
            folder.mkdir()
            killed_driver(
                folder, "timeout 60 sh -c ': > ready; exec sleep 50'; true")
        was, others = left(ours), left(other)
        # the shell, its `timeout` and the sleep
        assert len(was) == len(others) == 3
        assert sorted(pc.end_left(pc.DIR_ENV, ours)) == was
        assert left(ours) == [] and left(other) == others
        assert pc.end_left(pc.DIR_ENV, ours) == []


def test_the_caller_and_its_ancestors_are_never_ended():
    """A driver started from a command of the folder it looks under."""
    with a_folder() as folder:
        code = ("import os, sys; sys.path.insert(0, sys.argv[1]); "
                "import project_command as pc; "
                "print(pc.end_left(pc.DIR_ENV, sys.argv[2]) "
                "== [int(sys.argv[3])])")
        done = subprocess.run(
            ["sh", "-c", 'sleep 50 & "$0" -c "$1" "$2" "$3" "$!"; echo alive',
             sys.executable, code, str(TOOLS), str(folder)],
            cwd=folder, env={**os.environ, pc.DIR_ENV: str(folder)},
            capture_output=True, text=True, timeout=60)
        assert done.stdout == "True\nalive\n", done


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
