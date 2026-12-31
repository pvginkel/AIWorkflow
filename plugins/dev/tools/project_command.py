"""A project's own command, run by the driver and ended with every process it
started. A push wrapper left behind pushes on its own, with the run stopped.

A signal to the process group of its `sh` does not reach all of it:
`timeout` moves itself and its command into a group of their own, `setsid`
into a session of their own, and what ignores SIGTERM outlives the shell. So
/proc says what is left, by three signs:

- the session, which is the command's own and which `timeout` does not leave;
- the parent, for a child that made a session of its own;
- the environment, for one whose parent is gone as well. Delivery gives each
  command a folder of its own and names it in `DIR_ENV`, which every process
  of the command inherits, one that `cexec` starts in another container of the
  pod among them. It is also what tells a driver's commands from any other
  process once that driver is dead: `end_left`.

A process that left the session, lost its parent and dropped the variable is
not found. Linux alone, for /proc and pidfds. Stdlib only.
"""

import contextlib
import os
import select
import signal
import subprocess
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

# The variable that holds the folder of one delivery command
# (docs/project-contract.md § Delivery).
DIR_ENV = "DEV_DELIVERY_DIR"
# Seconds that what is left of a command has to end after its SIGTERM.
GRACE_S = 10
# Seconds a SIGKILL is waited on. One that takes longer is stuck in the
# kernel, or is another user's, and no wait of the driver's ends it.
KILL_S = 5
# Seconds between two looks at what is left.
STEP_S = 0.05
# Seconds that a process has to get through an exec, which hides its
# environment. It takes a fraction of a millisecond, or its program is still
# read from the disk.
EXEC_S = 1


class Process(NamedTuple):
    pid: int
    parent: int
    session: int
    start: int          # in ticks since the boot; pid and start are its alone
    value: str | None   # of the variable the reading was asked for


def run(cmd: str, cwd: Path, env: dict[str, str], log_path: Path, cap: float,
        poll: float, look: Callable[[], None] | None = None,
        answer: Path | None = None) -> int | None:
    """`cmd` through `sh -c` from `cwd`, `env` over the driver's own, its
    output into `log_path`, but for its stdout where `answer` names a file for
    that: its exit code, None where it outlived `cap` seconds. `look` is
    called every `poll` seconds of the wait, and what it raises ends the wait.
    However the wait ends, everything the command started is ended before this
    returns or raises, and what could not be is named at the end of its
    log."""
    folder, proc = env.get(DIR_ENV), None

    def started(p: Process) -> bool:
        return p.session == proc.pid or (bool(folder) and p.value == folder)

    with (open(log_path, "wb") as log_file,
          open(answer, "wb") if answer else contextlib.nullcontext(log_file)
          as out):
        try:
            with _interrupt_held():
                proc = subprocess.Popen(
                    ["sh", "-c", cmd], cwd=cwd, env={**os.environ, **env},
                    stdin=subprocess.DEVNULL, stdout=out, stderr=log_file,
                    start_new_session=True)
            exited = _wait(proc.pid, cap, poll, look)
        finally:
            if proc is not None:
                _, stuck = _end(DIR_ENV, started)
                proc.poll()
                for pid in stuck:
                    _say(log_file.fileno(), f"could not end pid {pid}, which "
                         "this command started: it may still run")
    return proc.returncode if exited else None


def tail(log: str, lines: int = 40, chars: int = 4000) -> str:
    """The end of a command's output as a document quotes it, or the details
    of a stop that no document carries."""
    try:
        text = Path(log).read_text(errors="replace")
    except OSError:
        return "> (its output cannot be read)"
    said = "\n".join([ln.rstrip() for ln in text.splitlines()
                      if ln.strip()][-lines:])[-chars:]
    return ("\n".join(f"> {ln}".rstrip() for ln in said.split("\n"))
            if said else "> (it printed nothing)")


def _say(log: int, line: str) -> None:
    """A line of the driver's own in a command's log, by the file descriptor
    the command was given: what still writes there goes on behind it."""
    with contextlib.suppress(OSError):
        os.write(log, f"\n[driver] {line}\n".encode())


@contextlib.contextmanager
def _interrupt_held():
    """A SIGINT that comes in here is raised as this ends, and not in the
    middle: in `Popen` the command can run already with its pid not returned.
    Python raises one in the main thread alone, so no other has to hold it,
    nor may it set a handler. One that is ignored stays so, for the command
    as well."""
    was, came = signal.getsignal(signal.SIGINT), []
    if (threading.current_thread() is not threading.main_thread()
            or not callable(was)):
        yield
        return
    signal.signal(signal.SIGINT, lambda *args: came.append(args))
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, was)
        if came:
            was(*came[0])


def end_left(mark: str, under: Path) -> tuple[list[int], list[int]]:
    """Ends every process whose environment names a path at or under `under`
    in `mark`, and what descends from one: the commands of a driver that was
    killed before it could end them. Returns the pids it ended, and those that
    nothing ended."""
    root = os.path.realpath(under)

    def left(p: Process) -> bool:
        # a relative path is from a working directory nobody knows any more
        return p.value is not None and os.path.isabs(p.value) and Path(
            os.path.realpath(p.value)).is_relative_to(root)

    return _end(mark, left)


def _wait(pid: int, cap: float, poll: float,
          look: Callable[[], None] | None) -> bool:
    """Whether the child `pid` exited within `cap` seconds. It is not reaped:
    until it is, no other process can get its pid, and the session of that
    number is the command's."""
    deadline = time.monotonic() + cap
    pidfd = os.pidfd_open(pid)
    try:
        ends = select.poll()
        ends.register(pidfd, select.POLLIN)
        while (left := deadline - time.monotonic()) > 0:
            if ends.poll(min(poll, left) * 1000):
                return True
            if look:
                look()
        return False
    finally:
        os.close(pidfd)


# -- the ending ----------------------------------------------------------------

def _end(name: str, started: Callable[[Process], bool]
         ) -> tuple[list[int], list[int]]:
    """Ends each process `started` holds for, read with the value of the
    variable `name`, and what descends from it: asked to, then made to after
    GRACE_S, or at once where the grace is interrupted, by a second Ctrl-C.
    The pids that are gone, and those that nothing ended."""
    held: dict[int, int] = {}

    def left() -> list[Process]:
        """What is left of the command. `held` keeps the start of every pid
        found so far, since one that is found by its parent alone is lost once
        that parent is gone."""
        procs = _processes(name)
        found = _with_descendants(procs, [
            p.pid for p in procs.values()
            if started(p) or held.get(p.pid) == p.start])
        held.update((p.pid, p.start) for p in found)
        return found

    over = False
    try:
        over = not _signal(left, signal.SIGTERM, GRACE_S)
    finally:
        found = [] if over else _signal(left, signal.SIGKILL, KILL_S)
    stuck = [p.pid for p in found]
    return [pid for pid in held if pid not in stuck], stuck


def _signal(left: Callable[[], list[Process]], sig: signal.Signals,
            seconds: float) -> list[Process]:
    """`sig` once to each process of the command, until none is `left` or
    `seconds` have passed: what is left then."""
    deadline = time.monotonic() + seconds
    sent: set[tuple[int, int]] = set()
    while found := left():
        # Oldest first, so a parent before its child: a shell whose command
        # ends ahead of it goes on to the next one.
        for proc in sorted(found, key=lambda p: (p.start, p.pid)):
            if (proc.pid, proc.start) not in sent:
                sent.add((proc.pid, proc.start))
                _send(proc, sig)
        if time.monotonic() >= deadline:
            break
        time.sleep(STEP_S)
    return found


def _send(proc: Process, sig: signal.Signals) -> None:
    """`sig` to `proc`, and never to a later process of its pid: the pidfd is
    of whatever has the pid now, and the start says whether that is `proc`."""
    # gone, another user's, or EINVAL for one that is being reaped
    with contextlib.suppress(OSError):
        pidfd = os.pidfd_open(proc.pid)
        try:
            if _stat(proc.pid).get(22) == b"%d" % proc.start:
                signal.pidfd_send_signal(pidfd, sig)
        finally:
            os.close(pidfd)


# -- /proc ---------------------------------------------------------------------

def _processes(name: str) -> dict[int, Process]:
    """Every live process by its pid, with its value of the variable `name`.
    Listed again until no new one shows, each one read before that: one that
    starts another and exits after the listing would leave neither in sight.
    Bounded, for a machine that starts them faster than they are read."""
    seen: set[int] = set()
    procs = {}
    for _ in range(10):
        new = {int(entry) for entry in os.listdir("/proc")
               if entry.isdigit()} - seen
        if not new:
            break
        seen |= new
        procs.update((pid, proc) for pid in new
                     if (proc := _process(pid, name)))
    return procs


def _stat(pid: int) -> dict[int, bytes]:
    """The fields of its `stat` from the third on, by the numbers proc(5)
    gives them; none for a process that is gone. The second, the command's
    name, can hold spaces and parentheses of its own, up to the last `)`."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_bytes()
    except OSError:
        return {}
    return dict(enumerate(stat[stat.rindex(b")") + 1:].split(), start=3))


def _process(pid: int, name: str) -> Process | None:
    """None for one that is gone or a zombie, which nothing may ever reap."""
    stat = _stat(pid)
    if not stat or stat[3] in (b"Z", b"X", b"x"):
        return None
    prefix = os.fsencode(name) + b"="
    value = next((os.fsdecode(entry[len(prefix):])
                  for entry in _environ(pid).split(b"\0")
                  if entry.startswith(prefix)), None)
    return Process(pid, int(stat[4]), int(stat[6]), int(stat[22]), value)


def _environ(pid: int) -> bytes:
    """The environment as /proc has it, blank where it cannot be read: another
    user's, or a process that is gone. It is blank in the middle of an exec
    too, so there it is read again. The kernel shows that by an end of the
    environment of 0 (field 51) with memory in use (23), which a kernel thread
    has none of."""
    deadline = time.monotonic() + EXEC_S
    execs = True
    while True:
        try:
            environ = Path(f"/proc/{pid}/environ").read_bytes()
        except OSError:
            return b""
        if environ or not execs or time.monotonic() >= deadline:
            return environ
        stat = _stat(pid)
        # read once more after an exec that ended between the two readings
        execs = bool(stat) and stat[51] == b"0" and stat[23] != b"0"
        if execs:
            time.sleep(0.001)


def _with_descendants(procs: dict[int, Process],
                      roots: list[int]) -> list[Process]:
    """`roots` and what descends from them, without this process and its
    ancestors, whatever their environment says."""
    own, pid = {os.getpid()}, os.getpid()
    while pid in procs and (pid := procs[pid].parent) not in own:
        own.add(pid)
    children = defaultdict(list)
    for proc in procs.values():
        children[proc.parent].append(proc.pid)
    found: dict[int, Process] = {}
    todo = list(roots)
    while todo:
        pid = todo.pop()
        if pid not in found and pid not in own:
            found[pid] = procs[pid]
            todo += children[pid]
    return list(found.values())
