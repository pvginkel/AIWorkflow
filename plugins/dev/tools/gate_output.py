#!/usr/bin/env python3
"""What a gate command leaves behind: its output in the gate's log, the tests that output
counts and names, and the files it wrote. Stdlib only.
"""

import os
import re
import shutil
import stat
from collections.abc import Sequence
from pathlib import Path

import labeller_summaries
from loop_basics import _log_from

# What a sweep `test` row keeps of its run beside kc's lines (AIWF-94). A
# suite's own report is `test_results.md`, in the component's directory or at
# the repo root — where a ModernAppTemplate repo's backend and frontend suites
# both write it, so the second overwrote the first's failure cause; and
# Playwright keeps a failing test's logs and error-context.md under the
# component's `test-results/`, which its next run empties. Template
# conventions, not a project's names.
TEST_RESULTS_NAME = "test_results.md"
TEST_RESULTS_DIR = "test-results"
# A red row's test-results/ copy stops at this many bytes, a backstop. Video
# and traces are off by default in ModernAppTemplate's frontend since v0.21.0;
# what grows is each test's own logs, a test late in its worker carrying that
# worker's whole log so far. PilotApp slice 038's sweep r2 left 405 files
# (505.9 MB) out, the failing test's backend.log among them, while passing
# tests' folders filled the cap (AIWF-170). So a failed test's files — those
# under a folder Playwright wrote TEST_FAILED_MARK into — are copied first,
# smallest first, and the rest fills what is left of the cap.
TEST_RESULTS_DIR_CAP = 50 * 1024 * 1024
TEST_FAILED_MARK = "error-context.md"
# A file's mtime comes off the kernel's coarse clock, which runs up to a tick
# behind time.time(): a file a command wrote at once can read as older than
# the command's start by that much, which "at or after the start" allows.
MTIME_SLACK_S = 1.0

# The line `kc project <verb>` ends on: it prints a status line and the last
# few lines per statement, and keeps the whole run in a file it names here.
KC_FULL_OUTPUT_RE = re.compile(r"^full output: (/\S+)\s*$", re.M)
# How much of that file a gate log takes, in bytes: one longer is inlined as
# its head and its tail (`_inline_kc_full_output`).
FULL_OUTPUT_HEAD = 256 * 1024
FULL_OUTPUT_TAIL = 1024 * 1024


def kc_full_output(log_path: Path, start: int = 0) -> str | None:
    """The file kc's last `full output:` line in a gate log names
    (KC_FULL_OUTPUT_RE), reading from byte `start` on — the pointer of the
    command that began there, never one an earlier command printed. The
    last, because kc's pointer closes its output and a statement's own
    lines above it may quote another kc run's."""
    try:
        with open(log_path, "rb") as f:
            f.seek(start)
            text = f.read().decode(errors="replace")
    except OSError:
        return None
    matches = KC_FULL_OUTPUT_RE.findall(text)
    return matches[-1] if matches else None


def _byte_size(n: int) -> str:
    """A byte count as the cut line gives it — `256 KiB`, `1 MiB`, else in
    bytes."""
    for unit, size in (("MiB", 1024 * 1024), ("KiB", 1024)):
        if n >= size and n % size == 0:
            return f"{n // size} {unit}"
    return f"{n} bytes"


def _full_output_text(path: Path) -> str:
    """kc's full output as a gate log takes it: verbatim up to
    FULL_OUTPUT_HEAD + FULL_OUTPUT_TAIL bytes, else its first
    FULL_OUTPUT_HEAD bytes, a line saying how many were cut, and its last
    FULL_OUTPUT_TAIL — which end on the output's own last line, a test
    runner's summary. Cut by bytes and decoded with replacement, so a
    character split at a cut is one replacement character. Raises OSError
    as reading the file does."""
    head, tail = FULL_OUTPUT_HEAD, FULL_OUTPUT_TAIL
    size = path.stat().st_size
    if size <= head + tail:
        return path.read_text(errors="replace")
    with open(path, "rb") as f:
        first = f.read(head).decode(errors="replace")
        f.seek(size - tail)
        last = f.read().decode(errors="replace")
    cut = (f"=== … {size - head - tail} bytes of kc's full output cut here: "
           f"the first {_byte_size(head)} and the last {_byte_size(tail)} "
           "are kept ===\n")
    return first + ("" if first.endswith("\n") else "\n") + cut + last


def _inline_kc_full_output(log_file, log_path: Path, start: int) -> None:
    """Append the file the command that began at byte `start` points at
    (`kc_full_output`) to its gate log: a blank line, a marker naming it,
    its text (`_full_output_text`) — verbatim, or its head and tail when it
    is long (AIWF-131: slice 030's backend gate logs were 35 MB each, nearly
    all of it this file, and a slice folder commits them whole). The cut
    changes no outcome: the inline comes after the command is classified,
    and its last line stays the file's own. No pointer, no block; a file kc
    has rotated out or a restart took is one line saying so, never a
    raise."""
    path = kc_full_output(log_path, start)
    if path is None:
        return
    try:
        text = _full_output_text(Path(path))
    except OSError:
        log_file.write(f"\n=== kc's full output ({path}) is gone — "
                       "not inlined ===\n")
    else:
        log_file.write(f"\n=== kc's full output ({path}) ===\n{text}")
    log_file.flush()


def _last_line(path: Path) -> str:
    """A log's last non-empty line, '' when it has none or cannot be
    read."""
    try:
        lines = [ln for ln in path.read_text().splitlines() if ln.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


def _file_size(path: Path) -> int:
    """Where a gate log ends now — the offset its next command's output
    starts at, for `unavailable_tool` and `kc_full_output`."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _test_counts(log_path: Path, start: int = 0, end: int | None = None,
                 component: str | None = None, repo: str = "?"
                 ) -> list[dict] | None:
    """The tests one `kc project test` counted, read from its own bytes
    `[start, end)` of `log_path` (`labeller_summaries.kc_test_counts`, D7):
    `[{"repo", "component", "tests", "passed"}]`, `component` the
    `--project` the command named. None where it counted none — and where
    the reading fails at all: a count never fails the run."""
    try:
        with open(log_path, "rb") as f:
            f.seek(start)
            data = f.read() if end is None else f.read(max(end - start, 0))
        counts = labeller_summaries.kc_test_counts(
            data.decode("utf-8", errors="replace"), component)
        return [{"repo": repo, **c} for c in counts] or None
    except Exception:
        return None


def tests_skipped(log_path: Path) -> int:
    """The tests a `kc project test`'s output counts as skipped, by its
    runners' own summaries: a count of tests has them in it (`_test_counts`).
    A summary of files is none of tests."""
    return sum(int(n) for line in (_log_from(log_path, 0) or "").splitlines()
               if "Test Files" not in line
               for n in re.findall(r"\b(\d+) skipped\b", line))


def tests_named(log_path: Path, start: int = 0) -> set[str]:
    """The tests that went red, one that passed on a retry included, by the
    runner's own summary in a `kc project test`'s output, from byte `start`
    of `log_path` on (`labeller_summaries.parse_test_summaries`). Empty
    where the summary names none, where no runner's is there, and where the
    reading fails at all: it never fails the run."""
    try:
        return {f["test"] for s in labeller_summaries.parse_test_summaries(
                    _log_from(log_path, start) or "") for f in s.failures}
    except Exception:
        return set()


def _file_sig(path: Path) -> tuple[int, int, int] | None:
    """A regular file's (mtime_ns, size, inode), None where there is none —
    what the sweep compares across a command to tell a file it wrote from
    one an earlier command left."""
    try:
        st = path.stat()
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def fresh_file(candidates: Sequence[Path],
               before: dict[Path, tuple[int, int, int] | None],
               since_ns: int) -> Path | None:
    """The first of `candidates` the command just run wrote: changed since
    `before` (each one's `_file_sig` taken just before it ran) and modified
    at or after `since_ns`. A file another command left — another
    component's, at a repo root several suites write to — is unchanged, so
    it is never this command's, however recent."""
    for path in candidates:
        sig = _file_sig(path)
        if sig is not None and sig != before.get(path) and sig[0] >= since_ns:
            return path
    return None


def tree_sigs(root: Path) -> dict[str, tuple[int, int, int]]:
    """Every regular file under `root`, by its path relative to it, with
    its `_file_sig`; symlinks are not followed, and a missing directory has
    none."""
    sigs: dict[str, tuple[int, int, int]] = {}
    if not root.is_dir():
        return sigs
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            path = Path(dirpath) / name
            try:
                st = path.lstat()
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                sigs[str(path.relative_to(root))] = (
                    st.st_mtime_ns, st.st_size, st.st_ino)
    return sigs


def copy_fresh_tree(src: Path, dest: Path,
                    before: dict[str, tuple[int, int, int]], since_ns: int,
                    cap: int) -> tuple[int, int, int, int]:
    """Copy the files under `src` the command just run wrote — changed
    since `before` (its `tree_sigs` taken just before it ran) and modified
    at or after `since_ns`, as `fresh_file` judges one — into `dest`,
    keeping their layout, while the total stays within `cap` bytes: a
    failed test's files first — those under a folder holding a fresh
    TEST_FAILED_MARK — smallest first, then the rest, smallest first, in
    what is left. Returns (copied, over the cap, bytes over the cap,
    failed). A missing or empty `src` copies nothing and creates no
    `dest`.

    `dest` ignores itself (`.gitignore`, `*`), written as it is created:
    the copies are evidence for this run's dispatches, not record, and a
    slice folder's sweep logs are committed with it. A top-level
    `.gitignore` under `src` is never copied over it."""
    fresh = [(sig[1], rel) for rel, sig in tree_sigs(src).items()
             if sig != before.get(rel) and sig[0] >= since_ns
             and rel != ".gitignore"]
    failed_dirs = {Path(rel).parent for _, rel in fresh
                   if Path(rel).name == TEST_FAILED_MARK}
    fresh.sort(key=lambda f: (failed_dirs.isdisjoint(Path(f[1]).parents),
                              f))
    copied = over = over_bytes = failed = total = 0
    for size, rel in fresh:
        if total + size > cap:
            over += 1
            over_bytes += size
            continue
        target = dest / rel
        try:
            if not dest.is_dir():
                dest.mkdir(parents=True)
                (dest / ".gitignore").write_text("*\n")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, target)
        except OSError:
            failed += 1
            continue
        copied += 1
        total += size
    return copied, over, over_bytes, failed
