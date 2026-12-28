#!/usr/bin/env python3
"""`fold`: an entry of the close-out report appended to a later slice's slice.md, or, once its
preparer seeded its plan.md, to its incoming_rulings.md. Stdlib only.
"""

import os
import re
import shlex
import subprocess
import textwrap
from pathlib import Path

from close_out_document import show_view
from close_out_entry import _ruled, _struck_heading
from close_out_slices import (
    _folders_to_run,
    _for_width,
    _slice_number,
    _slices_root,
    _stage,
    slice_stages,
)
from close_out_store import REPORT_NAME, ReportError, _date, _find, _load, _locked, report_path
from close_out_text import _collapse
from planning_incoming import INCOMING_RULINGS

FOLD_INTRO = ("Slice {own}'s close-out, entry {eid}, verbatim (`close_out.py show`, "
              "{date}; report `{report}`):")
# A fold into incoming_rulings.md is a bullet that opens with the same words,
# from the sender: the plan loop's log names the slice a ruling comes from by
# them (planning_incoming.RULING_FROM_RE).
FOLD_BULLET = "From s" + FOLD_INTRO[1:]
FOLD_WIDTH = 100
# How long staging the fold may take before it is reported as failed.
GIT_ADD_TIMEOUT = 30
_BACKTICKED_RE = re.compile(r"`[^`]*`")


def _fold_intro(own: str, eid: str, day: str, report: str, bullet: bool = False) -> str:
    """The paragraph a fold opens with, wrapped at FOLD_WIDTH without
    breaking a word, a hyphenated name or a backticked span; with `bullet`,
    the bullet of a fold into incoming_rulings.md (FOLD_BULLET), its lines
    after the first indented two spaces."""
    text = (FOLD_BULLET if bullet else FOLD_INTRO).format(own=own, eid=eid, date=day,
                                                          report=report)
    glued = _BACKTICKED_RE.sub(lambda m: m.group(0).replace(" ", "\0"), text)
    return textwrap.fill(glued, width=FOLD_WIDTH, break_long_words=False,
                         break_on_hyphens=False, initial_indent="- " if bullet else "",
                         subsequent_indent="  " if bullet else "").replace("\0", " ")


def _folded_already(text: str, own: str, eid: str, folder: str) -> bool:
    """Whether `text` holds the intro of a fold of entry `eid` of slice
    `own` — the report the slice folder `folder` holds, wherever in the
    spec tree it stood when it was folded (`slices/` or
    `slices/completed/`), however the line was wrapped or indented: a
    slice.md's (FOLD_INTRO), or an incoming_rulings.md bullet's
    (FOLD_BULLET), in that file or in the plan.md the plan loop moved it
    to."""
    flat = " ".join(text.split())
    return re.search(r"(?:From s|S)lice "
                     + re.escape(f"{own}'s close-out, entry {eid}, verbatim (")
                     + r"[^)]*?; report `(?:[^`]*/)?"
                     + re.escape(f"{folder}/{REPORT_NAME}`):"), flat) is not None


def _number_of(folder: Path) -> str | None:
    """The number a slice's folder is named by, as it is written there; None for
    a folder named otherwise."""
    m = re.match(r"(\d+)_", folder.name)
    return m.group(1) if m else None


def _folder_for(here: Path, entry: dict, into: str | None) -> Path:
    """The folder of the slice that `entry` is for, its `for` label or `into` in
    its place: another slice than the one at `here`, and still to run."""
    eid = entry["id"]
    target = into if into is not None else (entry.get("labels") or {}).get("for")
    target = _collapse(None if target is None else str(target))
    if not target:
        raise ReportError(f"{eid} has no `for` label: name the slice to fold it "
                          "into with --into")
    named = f"--into {target}" if into is not None else f"{eid}'s `for` {target}"
    number = _slice_number(target)
    if number is None:
        raise ReportError(f"{named} names no slice: a slice is named by its number "
                          "— 12, 012 or 012_slug")
    own = _number_of(here)
    if own and number == int(own):
        raise ReportError(f"{named} is the report's own slice: an entry folds into "
                          "another slice, still to run")
    if _slices_root(here) is None:
        raise ReportError(f"{here} has no `slices` ancestor, so no slice still to "
                          "run can be folded into")
    folder = (_folders_to_run(here) or {}).get(number)
    stages = slice_stages(here) or {}
    if folder is None and number not in stages:
        raise ReportError(f"{named}: slice {str(number).zfill(_for_width(stages))} is "
                          "not created yet — the entry comes to the operator, "
                          "to hold for that slice")
    if folder is None:
        raise ReportError(f"{named}: no other slice still to run has that number "
                          "(a <number>_* folder in slices/ or slices/backlog/)")
    return folder


def _held_now(path: Path, spec_root: Path, planning: bool) -> list[tuple[Path, bytes]]:
    """What each file that may have the fold already holds, by its path in the
    spec repo: `path`, which it goes into, first, and, while the slice is
    `planning`, the plan.md that its plan loop moves it to."""
    rel = path.relative_to(spec_root)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        if not planning:
            raise ReportError(f"{rel} does not exist: slice {_number_of(path.parent)} has "
                              "no slice.md to fold into — nothing was folded") from None
        data = b""
    except OSError as e:
        raise ReportError(f"{rel} is unreadable: {e}") from None
    held = [(rel, data)]
    if planning:
        plan_path = path.parent / "plan.md"
        try:
            held.append((plan_path.relative_to(spec_root), plan_path.read_bytes()))
        except OSError as e:
            raise ReportError(f"{plan_path.relative_to(spec_root)} is unreadable: "
                              f"{e}") from None
    return held


def _refuse_folded(held: list[tuple[Path, bytes]], own: str, eid: str,
                   folder: str) -> None:
    """Refuses a fold that one of the files `held` has already
    (`_folded_already`)."""
    for where, raw in held:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ReportError(f"{where} is not UTF-8 — nothing was folded") from None
        if _folded_already(text, own, eid, folder):
            raise ReportError(f"{where} holds this fold already — slice {own}'s entry "
                              f"{eid}; nothing was folded")


def _fold_text(slice_dir: Path | str, eid: str, intro: str, bullet: bool) -> str:
    """The fold: `intro`, and entry `eid` as `show` prints it, every line
    quoted. Under a `bullet`, the quote is indented as its continuation lines
    are, and follows its intro with no blank line between."""
    shown = show_view(slice_dir, [eid]).rstrip("\n").split("\n")
    indent, gap = ("  ", "\n") if bullet else ("", "\n\n")
    quoted = "\n".join(f"{indent}> {line}" if line.strip() else f"{indent}>"
                       for line in shown)
    return f"{intro}{gap}{quoted}\n"


def _recorded_by(slice_dir: Path | str, eid: str, ruled: bool, written: str
                 ) -> tuple[str, str]:
    """(what is done with the fold first, the command that then records it): a
    ruled entry is recorded as the continuation records every ruling — a
    `rule`, its commit pushed first; an entry without one takes a strike."""
    report = shlex.quote(str(report_path(slice_dir)))
    if ruled:
        return ("commit and push it, then",
                f"close_out.py rule {report} {eid} "
                f'--did "folded into slice {written}" --commit <sha>')
    return ("commit it, then",
            f"close_out.py strike {report} {eid} "
            f'--reason "folded into slice {written}" --commit <sha> --by <you>')


def _run_add(add: list[str]) -> str | None:
    """Runs `add`, the `git add` of a fold. Returns why it failed, None where it
    did not."""
    try:
        result = subprocess.run(add, capture_output=True, text=True,
                                timeout=GIT_ADD_TIMEOUT,
                                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        return f"it did not answer within {GIT_ADD_TIMEOUT}s"
    except OSError as e:
        return str(e)
    return None if result.returncode == 0 else (
        result.stderr.strip() or f"exit {result.returncode}")


def fold_entry(slice_dir: Path | str, eid: str, into: str | None = None,
               date: str | None = None) -> str:
    """Append entry `eid` verbatim to the slice it is for — its `for`
    label, or `into` in its place — as `show` prints it, every line quoted;
    then stage the file it went into in the spec repo (`git add`, by name).
    For a slice still unplanned, that is its slice.md, under the intro
    FOLD_INTRO gives. For one whose plan.md its preparer seeded, with no
    phase yet — its requirements put, or its plan loop running before its
    first phase — slice.md is read already: the fold is one bullet
    (FOLD_BULLET) with the quote indented under it, at the end of its
    incoming_rulings.md, created where there is none, which its plan loop
    folds into plan.md's rulings section before its next writer pass. One
    planned or running is refused: its run never reads slice.md again. The
    report's own slice, a struck entry, an entry with no target, and a fold
    the target holds already — in slice.md; in incoming_rulings.md, or in
    the plan.md the plan loop moves it to — are refused, and nothing is
    written. Neither the store nor the report is written — what records the
    fold after its commit is the caller's: a `rule` for an entry that holds
    a ruling, the commit pushed first, as the continuation records every
    ruling; a strike for one without. Returns what was done and the command
    that records it; a staging that fails is a ReportError that says so,
    the fold left in the file."""
    day = _date(date)
    here = Path(slice_dir).resolve()
    with _locked(slice_dir):
        entry = _find(_load(slice_dir), eid)
        eid = entry["id"]
        ruled = _ruled(entry)
        if entry.get("strike"):
            raise ReportError(f"{eid} is struck — a struck entry is settled: "
                              + _struck_heading(entry)[4:])
        folder = _folder_for(here, entry, into)
        written = _number_of(folder)
        stage = _stage(folder)
        if stage == "planned":
            raise ReportError(f"slice {written} is planned or running, and its run never "
                              "reads slice.md again: add a phase or rule on its run — "
                              "nothing was folded")
        planning = stage == "planning"
        spec_root = _slices_root(here).parent
        path = folder / (INCOMING_RULINGS if planning else "slice.md")
        held = _held_now(path, spec_root, planning)
        rel, data = held[0]
        own = _number_of(here) or here.name
        _refuse_folded(held, own, eid, here.name)
        intro = _fold_intro(own, eid, day, str((here / REPORT_NAME).relative_to(spec_root)),
                            bullet=planning)
        fold = _fold_text(slice_dir, eid, intro, bullet=planning)
        head = data.rstrip(b"\n")
        path.write_bytes((head + b"\n\n" if head.strip() else b"") + fold.encode())
    then, record = _recorded_by(slice_dir, eid, ruled, written)
    add = ["git", "-C", str(spec_root), "add", "--", str(rel)]
    failed = _run_add(add)
    if failed:
        raise ReportError(f"folded {eid} into {rel}, but staging it failed — "
                          f"`{shlex.join(add)}`: {failed}. The fold stays in {path.name}, "
                          f"unstaged: stage it by name, {then}: {record}")
    return f"folded {eid} into {rel} (staged) — {then}: {record}"
