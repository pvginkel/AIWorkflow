#!/usr/bin/env python3
"""A loop's log, log.txt or plan_log.txt, as its driver writes it: whichever file is at the path
as a line is written.

The log is tracked once its slice's folder is committed, and the spec repo's tree is shared. So a
`git stash` or a `git pull --rebase --autostash` of any session there puts another file at the path
of a loop that runs, and what the loop goes on writing to the one it had open is in no folder any
more. Each write looks first, and opens the log anew where the path has another file, or none.
Where that fails, as in a folder that was moved, the line goes to the file that was open.

The stderr of a detached driver is the log too, on descriptor 2 (`take_stderr`), and stays so
where a newer plugin's loop takes the process over (`keep_stderr`). Stdlib only.
"""

import contextlib
import io
import os
import sys
from pathlib import Path


def _open_onto(path: Path, fd: int) -> None:
    """Descriptor `fd` on the file at `path`, made where there is none, and appended to. What
    inherits `fd` stays as it was."""
    fresh = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.dup2(fresh, fd, inheritable=os.get_inheritable(fd))
    finally:
        os.close(fresh)


class _AtPath(io.FileIO):
    """The file at `path`, appended to, which every write looks up again. Its descriptor is its
    own, or `fd`, which is left open behind it."""

    def __init__(self, path: Path, fd: int | None = None):
        super().__init__(path if fd is None else fd, "a", closefd=fd is None)
        self._path = path

    def _still_there(self) -> bool:
        try:
            return os.path.samestat(os.stat(self._path), os.fstat(self.fileno()))
        except OSError:
            return False

    def write(self, data) -> int | None:
        if not self._still_there():
            with contextlib.suppress(OSError):
                _open_onto(self._path, self.fileno())
        return super().write(data)


def _lines(raw: _AtPath) -> io.TextIOWrapper:
    """`raw` as text, written line by line; what cannot be encoded never fails a line."""
    return io.TextIOWrapper(io.BufferedWriter(raw), errors="backslashreplace",
                            line_buffering=True)


def open_log(path: Path) -> io.TextIOWrapper:
    """The log at `path`, to append lines to."""
    return _lines(_AtPath(path))


def take_stderr(path: Path) -> None:
    """This process's stderr, descriptor 2 and `sys.stderr`, on the log at `path` from here on."""
    _open_onto(path, 2)
    sys.stderr = _lines(_AtPath(path, 2))


def keep_stderr(path: Path) -> None:
    """`take_stderr` where descriptor 2 is the log at `path` already, and nothing where it is
    not."""
    try:
        is_the_log = os.path.samestat(os.fstat(2), os.stat(path))
    except OSError:
        return
    if is_the_log:
        take_stderr(path)
