#!/usr/bin/env python3
"""The small things both loops and the modules beside them stand on: the clock their
records and lines read, a file read or written whole, a line of text clipped.

A name a suite replaces is read through this module, as `loop_basics._now_iso()`.
Stdlib only.
"""

import contextlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from loop_errors import Bailout


# Every timestamp the loops write or print is the operator's local wall clock
# (the process's TZ, UTC if unset) — these are read by the human watching the
# run, never compared across hosts. The ISO stamps stay offset-aware, so they
# remain unambiguous for anything that parses them back.
def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now_hms() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _one_line(e: BaseException, limit: int = 400) -> str:
    """An exception's message on one line, clipped: a Bailout's details,
    else its text — a git error's stderr folded into the line."""
    text = e.details if isinstance(e, Bailout) else str(e)
    return _clip(" ".join(text.split()), limit)


def _write_state(path: Path, state: dict) -> None:
    """state.json, written atomically: a reader — `wait`, `status`, a
    resume — never sees it half-written."""
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _write_json_atomic(path: Path, data: dict) -> None:
    """`data` as JSON at `path`, through a temp file of its own in the same
    directory: a reader never sees it half-written, and two writers never
    share a temp file."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _read_json(path: Path) -> dict | None:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return ""


def _log_from(log_path: Path, start: int = 0) -> str | None:
    """A gate log's text from byte `start` on, None where it cannot be
    read."""
    try:
        with open(log_path, "rb") as f:
            f.seek(start)
            return f.read().decode(errors="replace")
    except OSError:
        return None
