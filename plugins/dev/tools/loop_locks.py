#!/usr/bin/env python3
"""The locks the loops hold, each a flock: the devlock, a lease over the project's one dev
instance, and the slice lock, one driver per slice folder. With them who holds one: its
note, whether a driver that a state file records still runs, and the line `status` says it
in. Stdlib only.
"""

import contextlib
import fcntl
import os
import socket
import threading
import time
from datetime import datetime
from pathlib import Path

import loop_basics
from loop_errors import Bailout, Halted
from loop_git import _git_in

# The devlock wait: poll the flock nonblocking so the wait is loggable and
# bounded (a session crash releases the lease via fd close, so a very long
# hold is a stuck holder, not a working one).
DEVLOCK_POLL = 15
DEVLOCK_MAX_WAIT = 4 * 3600
# How long the wait polls between two calls of the work its caller gives it
# (`DevLock.acquire`): Delivery's, a look at each origin (AIWF-319).
DEVLOCK_WORK_EVERY = 5 * 60


# ---------------------------------------------------------------------------
# The devlock — the cooperative occupancy lease over the single dev instance,
# a flock on the inode `devlock.lease` names (the spec repo is the shared
# mount every contending code repo can see, and devlock.sh flocks the same
# file). The driver holds it for the push and Acceptance — taken before the
# first push, released once the phase is clean and the push check has passed,
# or where the run goes back to write; what is written before
# it, the wrap-up's fixes and the docs among them, is written without it.
# Under a hold pushing and rolling dev is pre-authorized — the
# lock IS the coordination. Held in-process so a driver crash releases it via
# fd close.
# ---------------------------------------------------------------------------

class DevLock:
    def __init__(self, lease: Path | None):
        self.lock_path = lease
        # devlock.sh's own convention: a human-readable note beside the lock.
        self.holder_path = lease.parent / "dev-holder" if lease else None
        self._fd = None

    @property
    def configured(self) -> bool:
        """A project that names no lease has nothing to coordinate — one dev
        instance is a fact about a deployed project, not about every repo the
        pipeline drives. The lock degrades to a no-op."""
        return self.lock_path is not None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def holder_note(self) -> str:
        try:
            return self.holder_path.read_text().strip()
        except (OSError, AttributeError):
            return "(no holder note)"

    def acquire(self, purpose: str, log, sleep, halt=None,
                work=None) -> bool:
        """Take the lease, polling while another holder has it: False where
        the caller's `work` ended the wait with nothing held. `halt`, a
        callable, is asked at every poll: true, the wait ends in `Halted`
        with nothing held.

        `work`, a callable, is what the caller can do meanwhile: called once
        the first attempt found the lease taken, so a free one never waits
        for it, and again DEVLOCK_WORK_EVERY after each call ended. It runs
        between two polls, after the halt was asked, however long it takes:
        a flock has no queue, so no place in one is lost, and the lease is
        tried again as soon as it returns. True from it ends the wait: the
        caller has something to do before it wants the lease. What it raises
        ends the wait as a halt does."""
        if not self.configured or self._fd is not None:
            return True
        # Not `held` before the flock is this process's: `release` would
        # take the other holder's note away.
        fd = os.open(self.lock_path, os.O_WRONLY | os.O_CREAT, 0o644)
        try:
            taken = self._wait(fd, purpose, log, sleep, halt, work)
        except BaseException:
            os.close(fd)
            raise
        if not taken:
            os.close(fd)
            return False
        self._fd = fd
        session = os.environ.get("DEVLOCK_SESSION",
                                 f"run_loop[{os.getpid()}]")
        self.holder_path.write_text(
            f"session: {session}\npurpose: {purpose}\n"
            f"acquired: {loop_basics._now_iso()}\npid: {os.getpid()}\n")
        log(f"devlock ACQUIRED ({purpose})")
        return True

    def _wait(self, fd: int, purpose: str, log, sleep, halt, work) -> bool:
        """`acquire`'s polls, until the flock on `fd` is taken, or `work`
        ends them: False."""
        deadline = time.monotonic() + DEVLOCK_MAX_WAIT
        work_due = None
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                pass
            if work_due is None:
                log("devlock held — waiting; holder:\n" + self.holder_note())
                work_due = time.monotonic()
            if halt is not None and halt():
                raise Halted(f"waiting for the devlock ({purpose})")
            if time.monotonic() >= deadline:
                raise Bailout(
                    "devlock_timeout",
                    details="the dev occupancy lease stayed held for "
                            f"{DEVLOCK_MAX_WAIT}s; holder:\n"
                            + self.holder_note())
            if work is not None and time.monotonic() >= work_due:
                if work():
                    return False
                work_due = time.monotonic() + DEVLOCK_WORK_EVERY
                continue
            sleep(DEVLOCK_POLL)

    def release(self, log) -> None:
        if self._fd is None:
            return
        try:
            self.holder_path.unlink(missing_ok=True)
        except OSError:
            pass
        os.close(self._fd)
        self._fd = None
        log("devlock released")


# ---------------------------------------------------------------------------
# The slice lock — one driver per slice folder. A slice's run record lives in
# the spec repo, which is the mount every environment shares; the code repo it
# branches is not. Two drivers on one folder therefore write one log.txt, one
# state.json and one phases/** while branching two different repositories, and
# the second finds no phase branch where the record says work is committed —
# so it rebuilds the branch from base and the first driver's commit is gone
# with no trace in the record. flock, so a driver that dies releases it by
# construction and a --resume walks straight in; taken non-blocking, because a
# second driver is a mistake to report, not a queue to join.
#
# The note names the holder for whoever finds the lock taken: the KubeCoder
# environment, host and pid, and a heartbeat. The environments of one project
# share the spec repo's mount — the flock reaches across them — but not their
# process tables, so `ps` in one pod cannot see a driver in another; the note
# says which environment to look in, and the beat that its driver still runs.
# ---------------------------------------------------------------------------

# How often a held lock's note is rewritten with a fresh `heartbeat:` stamp.
HEARTBEAT_S = 60


def _heartbeat_stamp() -> str:
    """The note's `heartbeat:` value: the local wall clock to the second —
    the same length at every beat, so a reader caught between a rewrite's
    write and its cut still reads one whole note."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_note(fd: int, data: bytes) -> None:
    """The whole note, overwritten in place: written over from byte 0, then
    cut to its length — never truncated to nothing first, so a reader never
    meets an empty note on a held lock."""
    os.pwrite(fd, data, 0)
    os.ftruncate(fd, len(data))


class SliceLock:
    def __init__(self, lock_path: Path, heartbeat_s: float = HEARTBEAT_S):
        self.lock_path = lock_path
        self.heartbeat_s = heartbeat_s
        self._fd = None
        # The note the lock file held when this driver took it. A clean
        # release truncates the note, so one left on a free lock is a driver
        # that died holding it — what the resume logs as a kill.
        self.previous_note = ""
        # The holder this lock's note names, set when it is taken — for the
        # loop's state file to record: environment (None outside KubeCoder;
        # the note says `(unset)`), host, pid, started.
        self.driver: dict | None = None
        self._stop: threading.Event | None = None
        self._beat: threading.Thread | None = None

    def acquire(self) -> str | None:
        """None when the lock is ours, the holder's note when it is not."""
        if self._fd is not None:
            return None
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            note = ""
            try:
                note = os.read(fd, 4096).decode(errors="replace").strip()
            except OSError:
                pass
            os.close(fd)
            return note or "(no holder note)"
        try:
            self.previous_note = os.read(fd, 4096).decode(
                errors="replace").strip()
        except OSError:
            self.previous_note = ""
        self.driver = {
            "environment": os.environ.get("KUBECODER_ENVIRONMENT_ID") or None,
            "host": socket.gethostname(),
            "pid": os.getpid(),
            "started": loop_basics._now_iso(),
        }
        _write_note(fd, self._note())
        self._fd = fd
        self._stop = threading.Event()
        self._beat = threading.Thread(
            target=self._heartbeat, args=(fd, self._stop),
            name=f"heartbeat {self.lock_path.name}", daemon=True)
        self._beat.start()
        return None

    def _note(self) -> bytes:
        d = self.driver
        return (f"environment: {d['environment'] or '(unset)'}\n"
                f"host: {d['host']}\npid: {d['pid']}\n"
                f"started: {d['started']}\n"
                f"heartbeat: {_heartbeat_stamp()}\n").encode()

    def _heartbeat(self, fd: int, stop: threading.Event) -> None:
        """Rewrite the note with a fresh beat until `release` stops it — the
        note's only writer while the lock is held, through the lock's own
        fd. A write that fails is skipped and the next beat tries again: the
        driver's work never hangs on its note, and a mount that hiccups once
        must not silence the beat for the rest of the run."""
        while not stop.wait(self.heartbeat_s):
            with contextlib.suppress(OSError):
                _write_note(fd, self._note())

    def release(self) -> None:
        if self._fd is None:
            return
        # The beat stops before the note is cut: one it rewrote after that
        # would read, on a free lock, as a driver that died holding it.
        self._stop.set()
        self._beat.join()
        os.ftruncate(self._fd, 0)
        os.close(self._fd)
        self._fd = None


def lock_held(lock_path: Path) -> bool:
    """Whether a driver holds `lock_path` now — taken non-blocking and let go
    at once. The flock is the liveness test, not the note's pid: the kernel
    drops it with the process, and no other process inherits it the way a
    pid is reused."""
    try:
        fd = os.open(lock_path, os.O_RDONLY)
    except FileNotFoundError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def holder_note(lock_path: Path) -> str:
    try:
        return lock_path.read_text(errors="replace").strip()
    except OSError:
        return ""


def note_fields(note: str) -> dict[str, str]:
    """A holder note's `key: value` lines (environment, host, pid, started,
    heartbeat)."""
    fields = {}
    for line in note.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


# A driver records `started` once its process runs, so its own process always
# started before the record says. One that started this much later is a pid
# reused since the driver died; the slack covers /proc's whole-second boot
# time and a clock stepped since the boot.
DRIVER_START_SLACK_S = 30


def _proc_stat(pid: int) -> tuple[str, float] | None:
    """A process's state letter (`R`, `S`, `Z`, …) and when it started, in
    epoch seconds, from /proc; None where /proc does not say. Its fields are
    read after the last `)`, since the command name before it may hold
    spaces and parentheses of its own."""
    try:
        line = Path(f"/proc/{pid}/stat").read_text(errors="replace")
        boot = next(float(row.split()[1])
                    for row in Path("/proc/stat").read_text().splitlines()
                    if row.startswith("btime "))
        # field 3, the state, comes first; field 22 is the start, in ticks
        # since the boot
        fields = line[line.rindex(")") + 1:].split()
        return fields[0], boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def recorded_driver_live(record) -> str | None:
    """Whether the driver a loop's state file records (`SliceLock.driver`)
    still runs, whatever its lock says: a lock file a git checkout, stash or
    pull put back under a live driver is a new file that driver does not
    hold, so its flock reads free. One line saying what was found where the
    recorded driver is live, or cannot be shown not to be; None where it is
    not.

    Only on this host: another host's process table is not this one's to
    see, and there the flock alone speaks. Never this process — a resume in
    the process that recorded the first driver, or a pid since reused by
    it. Not a pid with no process, or only a zombie's: a detached driver is
    reparented, and one that died may linger unreaped. Not a process that
    started more than DRIVER_START_SLACK_S after the record's `started`:
    that pid was reused since the driver died. A record with no start that
    reads, or a process whose start /proc does not give, counts as live."""
    if not isinstance(record, dict):
        return None
    try:
        pid = int(record.get("pid"))
    except (TypeError, ValueError):
        return None
    here = socket.gethostname()
    if pid <= 0 or record.get("host") != here or pid == os.getpid():
        return None
    try:
        os.kill(pid, 0)
    except PermissionError:
        pass   # another user's process, which exists all the same
    except (OSError, OverflowError):
        return None
    who = f"pid {pid} on this host ({here}) is still running"
    facts = _proc_stat(pid)
    if facts is not None and facts[0] in ("Z", "X"):
        return None
    try:
        started = datetime.fromisoformat(str(record.get("started"))).timestamp()
    except (TypeError, ValueError, OverflowError):
        return (f"{who}; the record holds no start that reads, so a reused "
                "pid cannot be told from the driver")
    if facts is None:
        return (f"{who}; when it started cannot be read here, so a reused "
                "pid cannot be told from the driver")
    if facts[1] > started + DRIVER_START_SLACK_S:
        return None
    began = datetime.fromtimestamp(facts[1]).astimezone().isoformat(
        timespec="seconds")
    return f"{who}, started {began}"


def driver_line(record: dict | None, lock_path: Path) -> str:
    """A loop's `status` line for its driver: who the state file says runs
    it (`SliceLock.driver`, recorded at the run's start), and whether
    `lock_path` is held now — with the heartbeat the live note carries, the
    one sign of life a reader in another environment gets. A lock held by
    someone the record does not name (a driver that has not recorded itself
    yet, or one of a plugin that never did) is named from its note. A free
    lock under a recorded driver this host still runs (`recorded_driver_live`)
    says so, with what was found."""
    rec = record if isinstance(record, dict) else {}
    named = (f"env {rec.get('environment') or '(unset)'}  "
             f"host {rec.get('host') or '?'}  pid {rec.get('pid') or '?'}  "
             f"started {rec.get('started') or '?'}") if rec else "(not recorded)"
    if not lock_held(lock_path):
        live = recorded_driver_live(rec) if rec else None
        if live is not None:
            return (f"driver: {named} — running, {lock_path.name} not held: "
                    f"{live}")
        return f"driver: {named} — not running"
    note = note_fields(holder_note(lock_path))
    beat = note.get("heartbeat") or "(none)"
    if rec and (note.get("host"), note.get("pid")) == (rec.get("host"),
                                                       str(rec.get("pid"))):
        return f"driver: {named} — running, heartbeat {beat}"
    return (f"driver: {named} — {lock_path.name} is held by env "
            f"{note.get('environment') or '?'}  host {note.get('host') or '?'}"
            f"  pid {note.get('pid') or '?'}, heartbeat {beat}")


# Every slice's run.lock, to git's eye: slices sit at the spec repo's top
# level, in `slices/`, `slices/backlog/` and `slices/completed/`.
RUN_LOCK_IGNORE = "/slices/**/run.lock"
RUN_LOCK_IGNORE_NOTE = (
    "# run_loop.py: a live driver holds the flock on its slice's run.lock; a "
    "sweep commit must not track it, nor a pull put it back under the driver")


def ignore_run_lock(slice_dir: Path) -> str | None:
    """Make the repo that holds `slice_dir` ignore every slice's run.lock:
    RUN_LOCK_IGNORE appended to its `info/exclude`, under a line saying why.
    A lock git tracks is one a sweep commit takes in and a pull or a
    checkout puts back as a new file, which the live driver does not hold,
    so its flock reads free. Local to the checkout, never a commit: every
    session on that checkout shares its .git, and every worktree of it the
    common dir's exclude, which `--git-path` names. A pattern already there
    is left as it is. None when it is done, else why it could not be; never
    raises."""
    slice_dir = Path(slice_dir)
    try:
        exclude = Path(_git_in(slice_dir, "rev-parse", "--git-path",
                               "info/exclude"))
    except ValueError as e:
        return " ".join(str(e).split())   # git's message on one line
    if not exclude.is_absolute():
        exclude = slice_dir / exclude
    try:
        text = (exclude.read_text(errors="replace") if exclude.is_file()
                else "")
        if RUN_LOCK_IGNORE in (line.strip() for line in text.splitlines()):
            return None
        exclude.parent.mkdir(parents=True, exist_ok=True)
        lead = "\n" if text and not text.endswith("\n") else ""
        with open(exclude, "a") as f:
            f.write(f"{lead}{RUN_LOCK_IGNORE_NOTE}\n{RUN_LOCK_IGNORE}\n")
    except OSError as e:
        return f"{exclude}: {e.strerror or e}"
    return None
