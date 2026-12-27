#!/usr/bin/env python3
"""What the operator is told where a push is theirs to make: which of the
project's checks have not read it.

The driver runs the checks that `[delivery]` names before the slice's own pushes
(check_table.py). A repo that the plan holds is passed over, and a commit in a
repo that the run cannot push is never looked at. Both are an action in the
close-out report, `Push <repo> by hand …` or `Take P<n>'s commit … out by hand`,
and what a scan would have found goes out where the action does not say that
nothing has looked. So each ends in one paragraph (`told`): the checks, as lines
to paste, or that the project names none.

A hold's action is there from planning on, by the table as it was then. The run
brings the paragraph to what holds at its end (`bring`), in the entry and in the
text the wrap-up put in its place, since a note is in no document that the
operator reads.

Everything here that takes the `RunLoop` it works for takes it as `loop`, and
reaches the driver through its methods alone (loop_errors.py says why). Stdlib
only.
"""

import shlex
from pathlib import Path

import check_table
import delivery_record
import project_config
from close_out_edits import amend_entry
from close_out_entry import RUN_LOOP
from close_out_store import ReportError, _read_store
from close_out_text import _lines
from close_out_wrap_up import restate_entry

# Opens the paragraph, and is what an entry's own is known by.
LEAD = "**Before you push.**"
# In the lines of the checks, for a paragraph that somebody worded anew.
GIVEN = "DEV_PUSH_RANGE="


def told(root: Path, home: Path, checks: list[str], why: str | None) -> str:
    """The paragraph on a push of `root`: `checks`, which are run from there as
    the driver runs them (docs/project-contract.md § Delivery), `home` the repo
    whose file names them; or that there is none, with `why` where the project
    has some for other repos."""
    if not checks:
        return (f"{LEAD} Nothing has read these commits for what must not go "
                "out: the project names no check "
                + (f"for a push of {root.name} ({why})." if why else
                   "before a push."))
    given = {"DEV_PROJECT_ROOT": shlex.quote(str(home)),
             "DEV_PUSH_REPO": shlex.quote(str(root)),
             "DEV_PUSH_BRANCH": '"$B"',
             "DEV_PUSH_COMMIT": '"$(git rev-parse "$B")"',
             "DEV_PUSH_RANGE": '"origin/$B..$B"',
             "DEV_DELIVERY_DIR": '"$(mktemp -d)"'}
    return "\n".join([
        f"{LEAD} The project's checks have not read these commits, since the "
        "run has them read its own pushes alone. Run them with the branch you "
        "push checked out, and push only where this ends in `clear`:",
        "```sh",
        f"cd {shlex.quote(str(root))} && git fetch -q && "
        "B=$(git branch --show-current)",
        "export " + " ".join(f"{key}={value}" for key, value in given.items()),
        " &&\n".join([*(f"sh -c {shlex.quote(cmd)}" for cmd in checks),
                      "echo clear"]),
        "```"])


def at_planning(home: Path, root: Path) -> str:
    """`told`, by the project's file as planning finds it; empty for one that
    does not load, which preflight refuses the run on."""
    try:
        cfg = project_config.load(home)
    except project_config.ConfigError:
        return ""
    return told(root, home, list(cfg.delivery_for(root).before),
                cfg.unchecked(root))


def in_run(loop, root: Path) -> str:
    """`told`, by what the run would have had read a push of its own there."""
    delivery_record._record(loop)      # what the table is held against goes on it
    return told(root, loop.repo_root, check_table.by_hand(loop, root),
                check_table.config(loop).unchecked(root))


def _brought(lines: list[str], said: str) -> str:
    """An entry's text with `said` in place of the paragraph on the checks it
    has, or behind the rest where it has none."""
    paras, fenced = [[]], False
    for line in lines:
        fenced ^= line.lstrip().startswith("```")
        if line.strip() or fenced:
            paras[-1].append(line)
        elif paras[-1]:
            paras.append([])
    kept = ["\n".join(para) for para in paras if para]
    at = next((n for n, para in enumerate(kept)
               if para.startswith(LEAD) or GIVEN in para), len(kept))
    return "\n\n".join([*kept[:at], said, *kept[at + 1:]])


def bring(loop, eid: str, said: str) -> None:
    """The paragraph on the checks of the entry `eid`, as the operator reads it,
    brought to `said`. Never a failure."""
    said = "\n".join(_lines(said))      # as the store keeps it
    try:
        entry = next(e for e in _read_store(loop.slice_dir)["entries"]
                     if e["id"] == eid)
        anew = entry.get("restated")
        if entry.get("strike") or said in "\n".join((anew or entry)["body"]):
            return
        if anew:
            restate_entry(loop.slice_dir, eid, RUN_LOOP, anew["headline"],
                          _brought(anew["body"], said))
        else:
            amend_entry(loop.slice_dir, eid, amended_by=RUN_LOOP,
                        note="the checks as the run goes by them",
                        body=_brought(entry["body"], said))
        loop.log(f"close-out {eid}: the checks before its push are brought up "
                 "to date")
    except ReportError as e:
        loop.log(f"close-out {eid}: which checks have not read its push was "
                 f"not brought up to date ({e})")
