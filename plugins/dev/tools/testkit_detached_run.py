"""A run's files as `wait` and `stop` find them: its state and log, and the run.lock as a
live driver holds it. Stdlib only.
"""

import contextlib
import fcntl
import json
import os
from pathlib import Path

import detached_run
from testkit_loop import call
from testkit_slice import load_state


def exit_record(slice_dir):
    return load_state(slice_dir).get("exit")


# `wait` and `stop` against a hand-built run record.
def run_record(tmp, state=None, log="", note=None, bail=None):
    slice_dir = Path(tmp) / "slices" / "075_waited"
    slice_dir.mkdir(parents=True)
    if state is not None:
        (slice_dir / "state.json").write_text(json.dumps(state))
    if log is not None:
        (slice_dir / "log.txt").write_text(log)
    if note is not None:
        (slice_dir / "run.lock").write_text(note)
    if bail is not None:
        (slice_dir / "bailout.json").write_text(json.dumps(bail))
    return slice_dir


@contextlib.contextmanager
def holding(slice_dir, note=None):
    """The run.lock held as a live driver holds it — on an open file
    description of its own, so the probe `wait` and `stop` make fails."""
    fd = os.open(slice_dir / "run.lock", os.O_RDWR | os.O_CREAT, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    if note is not None:
        os.ftruncate(fd, 0)
        os.write(fd, note.encode())
    try:
        yield
    finally:
        os.close(fd)


RUNNING_STATE = {
    "run_phase": "phases",
    "phases": {"2": {"stage": "review"}},
    "in_flight": {"phase": "2", "role": "code-reviewer", "round": 2,
                  "started_at": "2026-10-01T03:00:00+00:00"},
}


def stop(slice_dir):
    return call(detached_run.cmd_stop, slice_dir=str(slice_dir))
