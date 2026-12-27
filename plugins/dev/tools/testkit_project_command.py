"""A project's command run in a folder of its own, and what is left of it: the
live processes that were started there. Stdlib only.
"""

import contextlib
import os
import signal
import tempfile
from pathlib import Path
from unittest import mock

import project_command as pc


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
def fence(folder):
    """Nothing outside `folder` is signalled, and a test in which the module
    wants to fails. The containers of a pod share its /proc, so a module that
    matches too much would end all of it, the test's own session first. Every
    suite that has the module end something for real runs inside one."""
    strays, send = [], pc._send

    def fenced(proc, sig):
        # one that is gone has no working directory to read
        with contextlib.suppress(OSError):
            if Path(os.readlink(f"/proc/{proc.pid}/cwd")).is_relative_to(folder):
                send(proc, sig)
            else:
                strays.append(proc.pid)

    with mock.patch.object(pc, "_send", fenced):
        yield
    assert strays == [], "it would have ended what it did not start"


@contextlib.contextmanager
def a_folder():
    """A folder for one command, and nothing left of the command after the
    test, one that failed too."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        try:
            with fence(folder):
                yield folder
        finally:
            for pid in left(folder):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
