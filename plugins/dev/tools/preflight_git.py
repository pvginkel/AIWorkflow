#!/usr/bin/env python3
"""What preflight asks of git, and the one thing it changes by it here, a fetch, retried where
another session's fetch of the same clone won the race.
"""

import subprocess
import time
from pathlib import Path

from preflight_answer import fail


def _git(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True)


# git's ref-update race: two sessions in one pod fetching the same clone at the
# same moment (parallel /dev:plan-slice sessions share the /work siblings), and
# the loser's ref transaction finds the ref already moved. Nothing is wrong with
# the network or the credentials, and a moment later the fetch goes through —
# so it is retried, with these waits (seconds) between the attempts.
FETCH_RACE_MARKER = "incorrect old value provided"
FETCH_RACE_BACKOFF = (1, 2)


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _lost_race(result: subprocess.CompletedProcess) -> bool:
    return FETCH_RACE_MARKER in (result.stderr or "") + (result.stdout or "")


def _fetch(path: str, remote: str) -> tuple[subprocess.CompletedProcess, int]:
    """`git fetch` with the ref-update race retried; any other failure is
    returned at once. Returns the last result and the attempts it took."""
    attempts = 0
    for wait in (*FETCH_RACE_BACKOFF, None):
        attempts += 1
        fetched = _git(["-C", path, "fetch", "--quiet", remote])
        if fetched.returncode == 0 or wait is None or not _lost_race(fetched):
            break
        _sleep(wait)
    return fetched, attempts


def repo_root() -> Path:
    result = _git(["rev-parse", "--show-toplevel"])
    if result.returncode != 0:
        fail(2, "git_repo", "Not inside a git repository.",
             "Run the pipeline command from the target code repo.")
    return Path(result.stdout.strip())


def current_branch(repo: Path) -> str | None:
    """The checked-out branch, None on a detached HEAD."""
    branch = _git(["-C", str(repo), "symbolic-ref", "--quiet", "--short", "HEAD"])
    return branch.stdout.strip() if branch.returncode == 0 else None


# The run loop's lock, untracked wherever it sits: a live run holds it, and a
# clean exit empties its note and leaves the file until close_slice.py deletes
# it at close-out. No pull writes it, so the dirty test passes it over — or a
# spec repo with a run on, or a lock a close-out predating the deletion left,
# would never be pulled again.
RUN_LOCK = "run.lock"


def _ahead_behind(path: str) -> tuple[int, int] | None:
    """(ahead, behind) against the upstream; None when nothing is countable."""
    counts = _git(["-C", path, "rev-list", "--left-right", "--count",
                   "HEAD...@{u}"])
    parts = counts.stdout.split()
    if counts.returncode != 0 or len(parts) != 2 or not all(
            p.isdigit() for p in parts):
        return None
    return int(parts[0]), int(parts[1])


def _uncommitted(path: str) -> str:
    """`git status --porcelain`, less its untracked run.lock lines (RUN_LOCK).
    A path git quotes keeps its closing quote, stripped before the name."""
    status = _git(["-C", path, "status", "--porcelain"]).stdout
    return "".join(
        line for line in status.splitlines(keepends=True)
        if not (line.startswith("?? ")
                and line[3:].rstrip('\n"').rsplit("/", 1)[-1] == RUN_LOCK))


def _index_lock(repo: Path) -> Path | None:
    """Where git's index lock for `repo` would be (relative answers are to
    the repo); None when git does not say."""
    where = _git(["-C", str(repo), "rev-parse", "--git-path", "index.lock"])
    if where.returncode != 0 or not where.stdout.strip():
        return None
    lock = Path(where.stdout.strip())
    return lock if lock.is_absolute() else repo / lock
