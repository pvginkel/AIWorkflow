"""A driver that holds a slice's lock, or is recorded to: a process that stands in for one,
and a state file's `driver`. Stdlib only.
"""

import contextlib
import subprocess
import sys
from datetime import datetime, timedelta

import loop_locks

# A driver's stand-in: a process that takes the flock on argv[1] where one is
# given, says it is up, and sleeps until it is killed.
LIVE_HOLDER = """\
import fcntl, os, sys, time
if len(sys.argv) > 1:
    fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
print("up", flush=True)
time.sleep(600)
"""


@contextlib.contextmanager
def live_process(lock_path=None, executable=None):
    """A child process that runs until the block ends, killed and reaped
    then — holding the flock on `lock_path` where one is given."""
    argv = [str(executable or sys.executable), "-c", LIVE_HOLDER]
    if lock_path is not None:
        argv.append(str(lock_path))
    child = subprocess.Popen(argv, stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline() == "up\n"
        yield child
    finally:
        child.kill()
        child.wait()
        child.stdout.close()


def driver_record(pid, started=None, host=None, **more):
    """A state file's `driver`: `pid` on this host, started now."""
    return {"environment": "env-a",
            "host": host or loop_locks.socket.gethostname(), "pid": pid,
            "started": started or datetime.now().astimezone().isoformat(),
            **more}


def ago(**delta):
    return (datetime.now().astimezone() - timedelta(**delta)).isoformat()
