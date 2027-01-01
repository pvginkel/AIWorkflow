#!/usr/bin/env python3
"""A loop that goes on from a newer installed plugin by itself.

Every agent a loop dispatches loads the installed plugin, so a release leaves each loop that runs
behind its agents. A loop sees that at its start and before a dispatch
(`plugin_install.assert_plugin_current`, which raises `NewerPlugin`). It then stops as at a halt,
and the installed copy of its script takes its process over with the resume's command.

- **The process stays** (`os.execv`): its pid, its session, stdin, stdout and stderr, and its
  environment. So a detached driver stays detached, `stop` finds it by its pid and `wait` counts it
  as running all along, and who started an attached one gets the new loop's exit code. Its locks
  are let go first, and the new loop takes them as any start does.
- **The bail is on record before that.** Nobody is left to say that the new loop did not start: a
  file of it that does not load, an option it no longer has. So the old one leaves the exit 3 and
  the bailout file of a `plugin_version` bail. The new loop clears them as it takes the run over,
  and where it ends before that, `wait` finds the bail.
- **No loop goes round.** It goes on to a higher version alone, and to one whose copy is there and
  says that it is that version. So each step leads up, and a further one takes a further release.

Everything here takes the loop it works for as `loop`. Stdlib only.
"""

import contextlib
import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import loop_basics
import loop_log
from loop_errors import NewerPlugin


def leave_bail(loop, newer: NewerPlugin, path: Path, **more) -> None:
    """The bail that stands until the newer plugin's loop has the run, at `path`, with `more` of
    what a bail of this loop's has; and the move said, in the log and on stderr. An attached loop's
    caller reads the latter, and a detached one's is brought to where the log is by now."""
    with open(path, "w") as f:
        json.dump({"reason": "plugin_version", "details": newer.details, **more,
                   "ts": loop_basics._now_iso()}, f, indent=2)
        f.write("\n")
    said = (f"plugin {newer.version} is installed, and this loop runs {newer.ours}: it goes on "
            f"from {newer.script}")
    loop.log(f"[plugin] {said}")
    print(f"Newer plugin: {said}", file=sys.stderr)


def launch_args(loop, command: str, *flags: str) -> list[str]:
    """The arguments, `flags` among them, that take the loop's work up again with the options it
    was launched with.
    `--detach` is none of them, since the process is out of its shell already, nor is the fixes
    pass's answer, which is on record by then."""
    ask_push = getattr(loop, "ask_push", None)
    return [
        command, str(loop.slice_dir), *flags,
        *(["--verbose"] if loop.verbose else []),
        *([f"--step={loop.step}"] if loop.step else []),
        *(["--spec-push"] if loop.spec_push else []),
        *(["--no-ask-push"] if ask_push is False else []),
        # last, since it takes every word behind it
        *(["--ask-push", *ask_push] if isinstance(ask_push, list) else [])]


@contextlib.contextmanager
def goes_on(loop, command: str, *flags: str) -> Iterator[None]:
    """What a loop does under its lock. Where it met a newer plugin there, the lock free and its
    exit on record by now, that one's loop takes the process over, with `command` and `flags`."""
    # this loop may be the newer one, whose process was a detached driver's
    loop_log.keep_stderr(loop.log_path)
    try:
        yield
    except NewerPlugin as newer:
        _take_over(loop, [sys.executable, newer.script,
                          *launch_args(loop, command, *flags)])


def _take_over(loop, argv: list[str]) -> None:
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        _exec(argv)
    except OSError as e:
        loop.log(f"[plugin] {argv[1]} could not be started: {e}")
    sys.exit(3)


def _exec(argv: list[str]) -> None:
    os.execv(argv[0], argv)
