"""Tests for loop_locks — the wait for the devlock, the slice lock and its note, whether a
recorded driver still runs, and git's ignore of the lock file.

The locks are real ones, on files of a temporary folder. Stdlib only; runs standalone and under
pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_loop_locks.py` or via pytest.
"""

import fcntl
import itertools
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loop_errors  # noqa: E402
import loop_locks  # noqa: E402
from testkit_driver import environment_id, patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_locks import ago, driver_record, live_process  # noqa: E402


def test_a_recorded_driver_reads_live_only_where_this_host_runs_its_pid():
    host = loop_locks.socket.gethostname()
    live = loop_locks.recorded_driver_live
    for record in (None, "pid 7", {}, {"host": host},
                   {"host": host, "pid": "seven"}, {"host": host, "pid": 0},
                   {"host": host, "pid": -1}, driver_record(os.getpid())):
        assert live(record) is None, record
    with tempfile.TemporaryDirectory() as tmp:
        # a command name with spaces and parentheses of its own, which /proc
        # prints inside the stat line's parentheses
        odd = Path(tmp) / "dr) iver (x"
        odd.symlink_to(sys.executable)
        with live_process(executable=odd) as child:
            state, began = loop_locks._proc_stat(child.pid)
            assert state in "RS" and abs(began - time.time()) < 10
            record = driver_record(child.pid)
            line = live(record)
            assert line.startswith(f"pid {child.pid} on this host ({host}) "
                                   "is still running, started ")
            assert live(dict(record, pid=str(child.pid))) == line
            # another host's process table is not this one's to see
            assert live(dict(record, host="another-pod")) is None
            # within the slack of the record's start, and past it: a pid
            # reused since the driver died
            assert live(dict(record, started=ago(seconds=20))) is not None
            assert live(dict(record, started=ago(hours=1))) is None
            # what cannot be checked counts as live, and the line says so
            for started in (None, "yesterday"):
                said = live(dict(record, started=started))
                assert said.endswith("the record holds no start that reads, "
                                     "so a reused pid cannot be told from "
                                     "the driver"), said
            with patched(loop_locks, _proc_stat=lambda pid: None):
                assert "when it started cannot be read here" in live(record)
        # gone, and reaped
        assert live(record) is None


def test_git_ignores_every_slices_run_lock_once_the_driver_holds_it():
    """A sweep commit must not track a live driver's run.lock, nor a pull
    put it back: the pattern goes into the checkout's own info/exclude,
    never a commit — the common dir's, from a linked worktree too."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        specs = Path(tmp) / "specs"
        slice_dir = specs / "slices" / "070_x"
        slice_dir.mkdir(parents=True)
        (slice_dir / "run.lock").write_text("pid: 1\n")
        (slice_dir / "notes.txt").write_text("notes\n")
        sh(specs, "init", "-q", "-b", "main")
        shutil.rmtree(specs / ".git" / "info", ignore_errors=True)
        assert loop_locks.ignore_run_lock(slice_dir) is None
        exclude = (specs / ".git" / "info" / "exclude").read_text()
        assert exclude == (loop_locks.RUN_LOCK_IGNORE_NOTE + "\n"
                           + loop_locks.RUN_LOCK_IGNORE + "\n")
        assert sh(specs, "status", "--porcelain", "-uall").splitlines() \
            == ["?? slices/070_x/notes.txt"]
        sh(specs, "add", "-A")
        assert sh(specs, "diff", "--cached", "--name-only").splitlines() \
            == ["slices/070_x/notes.txt"]
        for rel in ("slices/backlog/080_y/run.lock",
                    "slices/completed/060_z/run.lock"):
            sh(specs, "check-ignore", "-q", rel)
        assert loop_locks.ignore_run_lock(slice_dir) is None
        assert (specs / ".git" / "info" / "exclude").read_text() == exclude

        # from a linked worktree: the exclude every worktree of it shares
        other = Path(tmp) / "other"
        (other / "slices" / "071_w").mkdir(parents=True)
        (other / "slices" / "071_w" / "plan.md").write_text("plan\n")
        sh(other, "init", "-q", "-b", "main")
        (other / ".git" / "info" / "exclude").write_text("*.swp")
        sh(other, "add", "-A")
        sh(other, "commit", "-qm", "init")
        tree = Path(tmp) / "tree"
        sh(other, "worktree", "add", "-q", "-b", "side", str(tree))
        (tree / "slices" / "071_w" / "run.lock").write_text("")
        assert loop_locks.ignore_run_lock(tree / "slices" / "071_w") is None
        assert (other / ".git" / "info" / "exclude").read_text() == (
            "*.swp\n" + loop_locks.RUN_LOCK_IGNORE_NOTE + "\n"
            + loop_locks.RUN_LOCK_IGNORE + "\n")
        assert sh(tree, "status", "--porcelain", "-uall") == ""

        # no repo to tell: a reason, never a raise
        plain = Path(tmp) / "plain"
        plain.mkdir()
        assert "not a git repository" in loop_locks.ignore_run_lock(plain)
        assert loop_locks.ignore_run_lock(Path(tmp) / "nope")


def test_the_waits_work_starts_after_a_refused_attempt_and_comes_round():
    """A free lease is taken with no work done. A held one: the work at once,
    then DEVLOCK_WORK_EVERY after it ended, and the lease tried again as it
    returns. A halt at the poll comes before it."""
    with tempfile.TemporaryDirectory() as tmp:
        lease = Path(tmp) / "devlock.lease"
        lock = loop_locks.DevLock(lease)
        log, now, did = [], [0.0], []
        fd = os.open(lease, os.O_RDWR | os.O_CREAT, 0o644)

        def work():
            did.append(now[0])
            now[0] += 1000      # a sweep
            if len(did) == 2:
                fcntl.flock(fd, fcntl.LOCK_UN)

        def sleep(seconds):
            now[0] += seconds

        try:
            with patched(time, monotonic=lambda: now[0]):
                lock.acquire("test phase", log.append, sleep, work=work)
                assert lock.held and did == []
                lock.release(log.append)
                fcntl.flock(fd, fcntl.LOCK_EX)
                lock.acquire("test phase", log.append, sleep, work=work)
                assert lock.held
                assert did == [0.0, 1000.0 + loop_locks.DEVLOCK_WORK_EVERY]
                assert now[0] == did[1] + 1000, "tried again with no sleep"
                lock.release(log.append)
                fcntl.flock(fd, fcntl.LOCK_EX)
                did.clear()
                try:
                    lock.acquire("test phase", log.append, sleep,
                                 halt=lambda: True, work=work)
                except loop_errors.Halted:
                    pass
                assert did == []
        finally:
            os.close(fd)


def test_the_slice_lock_keeps_the_note_it_found():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.lock"
        path.write_text("host: h\npid: 7\nstarted: then\n" + "x" * 200)
        lock = loop_locks.SliceLock(path)
        assert lock.acquire() is None
        assert lock.previous_note.startswith("host: h\npid: 7")
        # the new note starts at byte 0 — no hole where the old one was
        assert path.read_text().startswith("environment: ")
        assert f"pid: {os.getpid()}" in path.read_text()
        assert "\0" not in path.read_text()
        assert "x" * 20 not in path.read_text()   # the old note's tail is cut
        lock.release()
        assert path.read_text() == ""


def test_the_slice_lock_note_names_the_environment_the_driver_runs_in():
    """A project's environments share the spec repo's mount, and the flock
    with it, but not their process tables: the note names the environment
    to look in, and the driver record the loops keep says the same."""
    host = loop_locks.socket.gethostname()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.lock"
        lock = loop_locks.SliceLock(path)
        with environment_id("env-a"), \
                patched(loop_locks, _heartbeat_stamp=lambda: "beat-0"):
            assert lock.acquire() is None
        try:
            note = path.read_text()
            assert [line.partition(":")[0] for line in note.splitlines()] \
                == ["environment", "host", "pid", "started", "heartbeat"]
            fields = loop_locks.note_fields(note)
            assert fields["environment"] == "env-a"
            assert fields["host"] == host
            assert fields["pid"] == str(os.getpid())
            assert fields["heartbeat"] == "beat-0"
            assert datetime.fromisoformat(fields["started"])
            assert lock.driver == {"environment": "env-a", "host": host,
                                   "pid": os.getpid(),
                                   "started": fields["started"]}
        finally:
            lock.release()
        # Outside KubeCoder the note says so, and the record holds no id.
        for unset in (None, ""):
            with environment_id(unset):
                assert lock.acquire() is None
            try:
                note = loop_locks.note_fields(path.read_text())
                assert note["environment"] == "(unset)"
                assert lock.driver["environment"] is None
            finally:
                lock.release()


def test_the_heartbeat_rewrites_the_note_while_the_lock_is_held():
    count, first_read = itertools.count(), threading.Event()

    def stamp():
        n = next(count)
        if n:   # no beat before the note the lock was taken with is read
            first_read.wait(30)
        return f"beat-{n:04d}"

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.lock"
        lock = loop_locks.SliceLock(path, heartbeat_s=0.01)
        with patched(loop_locks, _heartbeat_stamp=stamp):
            assert lock.acquire() is None
            try:
                first = loop_locks.note_fields(path.read_text())
                first_read.set()
                assert first["heartbeat"] == "beat-0000"
                deadline = time.monotonic() + 5
                while True:
                    now = loop_locks.note_fields(path.read_text())
                    if now.get("heartbeat", "") > "beat-0002":
                        break
                    assert time.monotonic() < deadline, "the note never beat"
                    time.sleep(0.01)
                assert loop_locks.lock_held(path)
                assert lock._beat.is_alive()
                # the beat is the only field that moves
                del first["heartbeat"], now["heartbeat"]
                assert now == first
            finally:
                lock.release()


# A holder that dies without letting go: the kernel drops its flock with the
# process, and the note — beat and all — stays behind on the free lock.
DYING_HOLDER = """\
import os, sys
sys.path.insert(0, sys.argv[1])
import loop_locks
lock = loop_locks.SliceLock(loop_locks.Path(sys.argv[2]), heartbeat_s=0.01)
assert lock.acquire() is None
os._exit(0)
"""


def test_release_stops_the_heartbeat_before_it_cuts_the_note():
    """A clean release leaves an empty note for good — no beat lands after
    it — so the next holder finds no previous note; a holder that died
    holding the lock still leaves its note for the next one to find."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.lock"
        lock = loop_locks.SliceLock(path, heartbeat_s=0.01)
        assert lock.acquire() is None
        beat = lock._beat
        time.sleep(0.05)
        lock.release()
        assert not beat.is_alive()
        time.sleep(0.05)   # where a beat that outlived the release would land
        assert path.read_text() == ""
        assert not loop_locks.lock_held(path)
        again = loop_locks.SliceLock(path)
        assert again.acquire() is None
        assert again.previous_note == ""
        again.release()

        subprocess.run([sys.executable, "-c", DYING_HOLDER,
                        str(Path(loop_locks.__file__).parent), str(path)],
                       check=True, timeout=30)
        assert not loop_locks.lock_held(path)
        assert again.acquire() is None
        try:
            left = loop_locks.note_fields(again.previous_note)
            assert left["pid"] != str(os.getpid()) and "heartbeat" in left
        finally:
            again.release()


def test_a_halt_in_the_devlock_wait_lets_go_with_nothing_held():
    with tempfile.TemporaryDirectory() as tmp:
        lease = Path(tmp) / "devlock.lease"
        holder = Path(tmp) / "dev-holder"
        holder.write_text("session: someone else\n")
        fd = os.open(lease, os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            lock = loop_locks.DevLock(lease)
            polls = []

            def halt():
                polls.append(1)
                return len(polls) >= 2

            try:
                lock.acquire("test phase", lambda m: None,
                             lambda s: None, halt=halt)
            except loop_errors.Halted as e:
                assert e.where == "waiting for the devlock (test phase)"
            else:
                raise AssertionError("the wait did not end in Halted")
            assert len(polls) == 2
            assert not lock.held
            assert holder.read_text() == "session: someone else\n", (
                "the other holder's note is not this lock's to remove")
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
