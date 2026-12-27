#!/usr/bin/env python3
"""The close-out report's mechanics — the store, its verbs, the routing table, the render.

`<slice>/close-out.json` is the record every plan and run agent writes its
out-of-scope observations to (${CLAUDE_PLUGIN_ROOT}/docs/close-out.md is the
contract — the labels, the routes, who writes what; docs/close-out-template.md
the shapes). At the run's end it is rendered, once, into two files:
`close-out.md`, the document Pilot reads — one ask per entry that comes to
the operator, rendered by `asks_document.py` in the format of
`/dev:document-format` — and `close-out-record.md`, the record attached to
it. Pilot writes the answers back into close-out.md; `absorb` reads them into
the store, where the run's continuation finds each ruling, carries it out and
records what it did. Every writer goes through this tool — the shape is mechanical, the
content is judgment — and nobody edits any of the three files by hand;
importable by both loops (the way plan_loop imports run_loop) and a CLI for
the agents and the skills:

  init         create the store (no entries); an existing store is never
               touched.
  labels       print the contract's `## The labels` section.
  append       add one entry with the labels its kind carries, and what its
               kind owes: an action and an improvement a proposal, a
               decision its options and the one it recommends — refused,
               naming the flag, when one is missing, belongs to another
               kind, or contradicts the Consequence line. `--check` and
               `--due` are an action's check and what an entry must land
               before; a check whose repo is no existing directory is
               refused, here and by `amend` (`_check_repos`). Prints the id:
               the kind's letter and the next number under it.
  list         the view an agent takes before it appends: per kind, ids,
               headlines and Consequence lines, struck entries marked.
  note         add a dated paragraph `<who>, <date> — <text>` to one entry;
               `--replaces` names, by a passage it alone holds, the note
               this one takes the place of, whose text stays as a history
               note; `--left` is the wrap-up's mark that it looked and
               changed nothing — refused on an entry marked a card request,
               whose mark is `propose --card`; `--clears push|test` says
               that the entry holds the push, or Acceptance, up no
               longer, for the reason the note gives, and `--unsettled
               push|test` that it does and is not one to fix first — each
               refused on a struck entry, on one not owed before that, and
               beside the others.
  strike       strike one entry, with the reason and the commit; a second
               strike replaces the first, kept as a note. `--commit` is
               refused where it names no hash, or one that no repository of
               the slice's, nor one beside them, has (`_check_commit`).
  unstrike     put an entry back whose strike does not hold: it is live
               again, and the strike stays as a history note, with who took
               it off and what shows that it does not hold. Refused on one
               the operator's word closed, and once the report is closed.
  amend        correct a live entry: each field given replaces the entry's,
               or `--replace OLD NEW` one passage of a field, checked as
               `append` checks it. A history note says who amended it
               (`--amended-by`), why (`--note`) and what stood there;
               `--by` corrects who wrote the entry. The id and the kind
               never change.
  relabel      give an entry its labels or correct them, with a note of what
               changed and why. The id never changes, not even with the kind.
               `--dry-run` prints the note and the route it would give the
               entry, and writes nothing.
  restate      give an entry the section the document shows for it — the
               heading, the body, the consequence and the provenance, in
               place of its author's, which the record keeps; a second
               restatement replaces the first, kept as a note, and keeps
               its consequence and provenance where it gives none.
  propose      give an entry its proposal, or replace it, the old one kept as
               a note; `--card` and `--word` make it the wrap-up's request
               for a card, or for the operator's word on an edit, and take a
               restated entry: the section is the card, or the edit.
  fold         append an entry verbatim — its `show`, quoted, under a line
               naming the slice, the entry and the report — to the slice it
               is `for` (or `--into`): to its slice.md while it is still
               unplanned; as a bullet to its incoming_rulings.md once its
               preparer seeded its plan.md (its requirements put, or its
               plan loop running before its first phase); refused for one
               planned or running. Stages that file; prints what records
               it after its commit: the `rule` for an entry that holds a
               ruling, its commit pushed first; the strike otherwise.
               Writes neither the store nor the report.
  worklist     what waits for the wrap-up, with what is asked of each, then
               what is owed before the push and before Acceptance;
               `--fixes`, what the fixes pass (`run_loop.py fixes`) takes:
               every entry marked `fix now` whose ruling is not carried
               out, with the ruled change.
  fix-now      mark a ruled entry as one the fixes pass makes: `--by` who
               marks it, `--change` the ruled change in the ruling's words.
               Refused on an entry with no ruling, one struck, one whose
               ruling is carried out, and on Pilot's ruling of the
               wrap-up's request for the operator's word — unless
               `--standing` quotes Pilot's note where it stands on the
               operator's standing word, or `--word asks/<n>-<slug>.md#<block>`
               names the answer in a later asks document, for such a
               request one whose `by` is a person's handle. With `--word`
               an entry that holds no ruling takes that answer as its ruling.
  show         one or more entries in full — what the document and the
               record cut short; `--card`, the card an agreed card request
               files: the section's heading, then its body.
  render       write close-out-record.md, and close-out.md through
               asks_document.py — unless Pilot wrote that one back, its
               answers in it; `--step`, `--summary` and `--context` set the
               document's own fields.
  absorb      read close-out.md, as Pilot wrote it back, into the store:
               each block's answer lines into its entry's ruling; a
               `deferred` closes the entry as Pilot's, an action's `done`
               is what was done on it.
  rule         record what the continuation did on an entry's ruling, which
               strikes it; a second rule replaces what the first recorded,
               kept as a note.
  settle       settle a criterion owed after an operator's action, once it
               has happened: its verdict and evidence written into
               verification.json in the file's own escaping, a `Settled …`
               sentence put after the rationale Acceptance wrote (in
               place of an empty one or a `Needs …` placeholder;
               `--rationale` replaces it whole), and the action that waited
               on it struck, known by its `settles` field — an action that
               settles more criteria takes a note until the last is
               settled. A criterion settled already is settled again, on a
               closed report too: the `Settled …` sentence an earlier settle
               wrote replaced, and its earlier verdict kept as a note on the
               actions that answered it.
  close        close the report once its answers are carried out: every
               live entry struck, but one whose ruling nobody carried out;
               a report closed puts its entries by fate in the slice's
               slice.json in the run records.

The store is open to every author — the appender, the reviewers, the
wrap-up — until the report is rendered at the run's end; after
it, only the continuation writes, through `absorb`, `fix-now`, `rule`,
`fold`, `settle` and `close`, and the fixes pass it starts: the wrap-up's
card requests, and the driver's record of what landed (`fixes_landed`,
`fixes_card`, `restore_wrap_up_writes`). Nothing renders on a write. `append`, `amend`, `note` and
`propose` refuse an author's text that cites a line by its number outside a
fenced block, or holds there, outside a backtick span, a quote with an
escaped double quote or ending in an opening parenthesis or quote mark
(`asks_checks.citation_problems`; the rule is `docs/spec-tree.md` § Citing a
line), and `restate` does too; `append`, `amend` and `propose`
refuse a proposal longer than `asks_checks.PROPOSAL_MAX` once its lines are
joined (`asks_checks.proposal_problems`). `append`, `amend` and `propose` refuse a
proposal that names a phase of the running slice — one with a state.json —
that has not run yet (`pending` there, or not yet in it, and not stamped
`✅ DONE` in plan.md), unless the entry is `for` another slice: a fix wanted
from that phase goes into its section of plan.md. The functions the loops
call check neither the first two nor this, since a driver's text quotes
tool output.

The route is computed at every render, never stored: `route()` reads an
entry's kind and labels, the repositories the slice touched, and the stage
of the slice a `for` names (still unplanned; its plan.md seeded by its
preparer, with no phase yet; planned or running; or not created yet)
against the two tables of the contract (§ The routes) — the
policy is the operator's and lives here only. So does what is owed before
the push (`owed_before_push()`: a live entry due before it, or in a
sensitive area) and before Acceptance (`owed_before_test()`: one due
before it). An entry leaves either list struck, or on a note that clears it
(`note --clears`) until an amendment ends that (`standing_clear()`); a note
`--unsettled` leaves it there (`standing_unsettled()`). The
work list hands both to the wrap-up, and the run loop holds the delivery on
what is left; whether a commit since the note touched a file the entry names
(`names_file()`) is the loop's to say, since the store has no git.

Every read-modify-write of the store holds an exclusive flock on the slice
directory itself (no lock file lands in the spec repo's tree). A filesystem
that refuses the flock gets the write without it.

`<slice>` is the slice directory or its close-out.md — the dispatch names the
report, so the report's path is what an agent has in hand; a `.md` or `.json`
argument resolves to its directory.

Exit codes: 0 ok · 2 usage/precondition error.
"""

import argparse
import contextlib
import copy
import difflib
import fcntl
import json
import os
import re
import shlex
import string
import subprocess
import sys
import tempfile
import textwrap
import threading
from collections.abc import Callable, Collection
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import asks_checks  # noqa: E402
import asks_document  # noqa: E402
import checks  # noqa: E402
import project_config  # noqa: E402

REPORT_NAME = "close-out.md"
RECORD_NAME = "close-out-record.md"
STORE_NAME = "close-out.json"
STORE_VERSION = 2

# This file, resolved — the driver runs from the installed plugin clone, so
# a dispatch that names it names the copy that will run.
TOOL_PATH = Path(__file__).resolve()

# The contract ships one level up; `labels` prints a section of it.
CONTRACT_DOC = TOOL_PATH.parents[1] / "docs" / "close-out.md"
TEMPLATE_DOC = TOOL_PATH.parents[1] / "docs" / "close-out-template.md"
LABELS_HEADING = "## The labels"

# What every dispatch carries about the report: where it is, that this tool
# is the only way to write to it, the two verbs that read it (`list`, and
# `show` for an entry in full), the labels, `append`'s arguments, and what
# does not belong in it (close-out.md § What it is). Both loops use it
# as-is; it is the one text every role is sure to read — so it names `show`,
# or a role reads the store's JSON by hand (AIWF-258).
DISPATCH_LINE = """\
The slice's close-out report is {report}, rendered from its store,
{store}, once, at the run's end. Write to it only through `python3 {tool}
<verb> {report} …` — `append`, `note`, `strike`, and `amend <id>
--amended-by <who> --note <why>`, which corrects an entry and keeps the old
text as a note: any of `append`'s flags but --kind, each replacing its
field, or `--replace <old> <new>` for one passage;{relabel_line} `list`
shows what is there (ids, headlines, Consequence lines) and `show <id>…` an
entry in full, read-only (body, notes, proposal, options) —
never edit either file by hand, and commit the store with your own commit,
staged by name. An entry carries labels that say what it is, and the tool
routes it from them: you state what you know and
what you would do (`--proposal`; a decision's `--option` lines and the one it
`--recommend`s) — never where the entry goes. `python3 {tool} labels` prints
what each label means — read it before your first append. The labels each
kind carries, every one of them, `unknown` where you cannot tell:
{kind_labels}
{label_pairing}
The verbs take:
{verb_usage}
The report is about the work; what got in your way while working, and any
improvement of the workflow itself, goes to the `fieldnotes` MCP tool
`post` instead.\
"""
# What DISPATCH_LINE says of `relabel` where a dispatch offers it (`dispatch_line(...,
# relabel=True)`) — wrapped where it falls in the paragraph.
DISPATCH_RELABEL = """ `relabel <id> --by <who> --note
<what you found>` corrects an entry's labels where you can show they are
wrong, whoever appended it: the tool routes an entry from its labels,
never from a note;"""
# What it closes on for a phase's roles once the wrap-up, which strikes what the phases
# before it resolved, has run: who strikes what is in their definitions.
DISPATCH_WRAPPED = """
The slice's wrap-up is over: an entry a phase resolves is struck by that phase's own
roles. `unstrike <id> --by <who> --reason <what shows it>` puts back one whose strike
does not hold."""

# -- the vocabulary (close-out.md § The labels) -------------------------------

# Kind → the letter its ids carry, in the contract's order.
KINDS: dict[str, str] = {
    "action": "A",
    "decision": "D",
    "event": "E",
    "defect": "B",
    "prose": "P",
    "test-gap": "T",
    "improvement": "I",
}
# The letters of the Markdown report the store replaced; an imported entry
# keeps its id, so these stay in the count wherever the store holds one.
OLD_LETTERS = ("N", "Q", "S")

# The five sections of the old report, taken as kinds wherever a caller
# passes one (the loops still do).
SECTIONS: dict[str, str] = {
    "Outstanding actions": "action",
    "Notable events": "event",
    "Bugs": "defect",
    "Open questions and rulings": "decision",
    "Suggestions": "improvement",
}

SEVERITIES = ("major", "minor", "nit", "cosmetic")
# The reading order inside a section: an ungraded entry between minor and nit.
GRADE_ORDER = ("major", "minor", None, "nit", "cosmetic")

# Every label, in the order the Triage line says them, with its values; None
# for a free value (`repo`, `for`).
LABELS: dict[str, tuple[str, ...] | None] = {
    "trigger": ("normal-use", "ordinary-condition", "fault", "future-change",
                "none", "unknown"),
    "impact": ("severe", "broken", "degraded", "none", "unknown"),
    "signal": ("loud", "silent", "none", "unknown"),
    "fix": ("one-edit", "several-places", "design", "unknown"),
    "benefit": ("user", "operations", "workflow", "code", "unknown"),
    "felt": ("in-use", "after-change", "after-incident", "not-observable",
             "unknown"),
    "change": ("remove", "adjust", "add", "unknown"),
    "size": ("one-edit", "several-places", "design", "investigate", "unknown"),
    "product-call": ("yes", "no"),
    "prevents": ("severe", "broken", "degraded", "nothing", "unknown"),
    "area": ("plain", "sensitive"),
    "repo": None,
    "for": None,
}
# What is wrong, or could go wrong — and what could be better. `area`,
# `repo` and `for` are both families'.
FIX_FAMILY = ("trigger", "impact", "signal", "fix")
IMPROVEMENT_FAMILY = ("benefit", "felt", "change", "size", "product-call",
                      "prevents")

# The kinds the tool labels itself when a loop enters one without labels.
TOOL_LABELLED = ("action", "event", "decision")

# The labels an entry's kind asks of its author (close-out.md, "Which labels
# an entry carries"); an event with an impact other than `none` owes
# EVENT_PROBLEM as well.
REQUIRED: dict[str, tuple[str, ...]] = {
    "defect": ("trigger", "impact", "signal", "fix", "area", "repo"),
    "test-gap": ("trigger", "impact", "signal", "fix", "area", "repo"),
    "prose": ("trigger", "impact", "signal", "fix", "repo"),
    "event": ("trigger", "impact", "signal"),
    "action": ("trigger", "impact", "signal"),
    "decision": ("trigger", "impact", "signal"),
    "improvement": ("benefit", "felt", "change", "size", "product-call",
                    "prevents", "area", "repo"),
}
EVENT_PROBLEM = ("fix", "area", "repo")

# The labels a kind carries at all, `for` with every one: what a relabel to
# that kind keeps of the old labels. An event keeps EVENT_PROBLEM whatever
# its impact, an action or a decision the labels of a fix it names.
CARRIES: dict[str, tuple[str, ...]] = {
    "defect": FIX_FAMILY + ("area", "repo", "for"),
    "test-gap": FIX_FAMILY + ("area", "repo", "for"),
    "prose": FIX_FAMILY + ("repo", "for"),
    "event": FIX_FAMILY + ("area", "repo", "for"),
    "action": FIX_FAMILY + ("area", "repo", "for"),
    "decision": FIX_FAMILY + ("area", "repo", "for"),
    "improvement": IMPROVEMENT_FAMILY + ("area", "repo", "for"),
}

# The labels in words, for the Triage line; a value mapped to None is left
# out of it.
WORDS: dict[str, dict[str, str | None]] = {
    "kind": {"action": "action", "decision": "decision", "event": "event",
             "defect": "defect", "prose": "prose", "test-gap": "test gap",
             "improvement": "improvement"},
    "trigger": {"normal-use": "shows in normal use",
                "ordinary-condition": "shows on an ordinary condition",
                "fault": "needs a fault", "future-change": "needs a future change",
                "none": "nothing that could show", "unknown": "trigger unknown"},
    "impact": {"severe": "severe", "broken": "breaks a flow", "degraded": "degrades",
               "none": "no impact", "unknown": "impact unknown"},
    "signal": {"loud": "loud", "silent": "silent", "none": None,
               "unknown": "signal unknown"},
    "fix": {"one-edit": "fix is one edit",
            "several-places": "fix is known, in several places",
            "design": "fix needs design", "unknown": "fix unknown"},
    "benefit": {"user": "a user is better off",
                "operations": "operations are better off",
                "workflow": "the workflow is better off",
                "code": "the code is better off", "unknown": "benefit unknown"},
    "felt": {"in-use": "felt in use", "after-change": "felt after a change",
             "after-incident": "felt after an incident",
             "not-observable": "not observable", "unknown": "felt unknown"},
    "change": {"remove": "removes something", "adjust": "adjusts what exists",
               "add": "adds something", "unknown": "change unknown"},
    "size": {"one-edit": "one edit", "several-places": "several places",
             "design": "needs design", "investigate": "needs a look first",
             "unknown": "size unknown"},
    "product-call": {"yes": "a product call", "no": None},
    "prevents": {"severe": "prevents something severe",
                 "broken": "prevents a broken flow",
                 "degraded": "prevents a degradation", "nothing": None,
                 "unknown": "prevents unknown"},
    "area": {"sensitive": "sensitive area", "plain": None},
}
TRIAGE_ORDER = ("trigger", "impact", "signal", "fix", "benefit", "felt",
                "change", "size", "product-call", "prevents", "area", "repo",
                "for")

# "Not felt in use": the improvement table's rows 3 and 4. `unknown` is not
# taken as unfelt.
UNFELT = ("after-change", "after-incident", "not-observable")

# -- the report (docs/close-out-template.md) -----------------------------------

# Where a route puts an entry: the document's three places, then the record's
# two. The asks of the document are what comes to the operator, the card
# requests, and what waits for a wrap-up that did not reach it (or an entry
# without labels, which nobody routed); the record holds the rest.
PLACES = ("Comes to you", "Card requests", "For the wrap-up", "Unlabelled", "Closed",
          "Record")
ASKED = ("Comes to you", "Card requests", "For the wrap-up", "Unlabelled")
# The sections of close-out-record.md, in order: what was ruled, what is asked
# and open, what the table closed, and the record.
RECORD_SECTIONS = ("Ruled", "Asked", "Closed", "Record")
# The counts line's word for each place, in the same order.
COUNT_NAMES = ("to you", "card requests", "wrap-up", "unlabelled", "closed", "record")
# The smoke counts that trail the counts line when there are any.
NO_CONSEQUENCE = "no_consequence"
NO_PROVENANCE = "no_provenance"
NO_PROPOSAL = "no_proposal"

UNSTAMPED = "Run: <not yet stamped>"

# The kinds whose author owes a proposal: an action and an improvement; a
# decision owes its options and the one recommended in its place.
PROPOSAL_KINDS = ("action", "improvement")
PROPOSAL_HELP = "what you would do about it and why, in a sentence or two"

# What must land before a step of the run (`--due`): the store keeps it for
# the driver, and the document never shows it.
DUES = asks_checks.DUES
# The dues that hold the delivery until the entry is struck or cleared, and
# so what a note can clear an entry for (`note --clears`), or leave it
# unsettled for (`note --unsettled`).
CLEARABLE = ("push", "test")

HEADER_WIDTH = 96

# Who strikes an entry the continuation executed (`rule --did`), and one
# Pilot's answer closed (`deferred`).
RULED_BY = "the operator's ruling"
PILOT = "Pilot"
PILOT_RULED_BY = "Pilot's ruling"

_ID_RE = re.compile(r"([A-Z])(\d+)")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MARKUP = string.punctuation + "—–…“”‘’"


class ReportError(Exception):
    """A precondition the caller must fix — no store, no such entry, a label
    the entry's kind does not take."""


def report_path(slice_dir: Path | str) -> Path:
    return Path(slice_dir) / REPORT_NAME


def store_path(slice_dir: Path | str) -> Path:
    return Path(slice_dir) / STORE_NAME


def slice_dir_of(arg: Path | str) -> Path:
    """The slice directory a CLI argument names: itself, or — for the
    report's own path, which is what every dispatch hands an agent, or the
    store's — its parent. Resolved present or not, so the first call works
    before `init` too."""
    path = Path(arg)
    return path.parent if path.suffix in (".md", ".json") else path


def dispatch_line(report: Path | str, *, relabel: bool = False,
                  wrapped: bool = False) -> str:
    """The report pointer a dispatch prompt carries — the path, the store,
    the tool, the labels each kind carries and how they pair, as
    `check_labels` holds them, and the arguments of three of the verbs it
    names, rendered from the parser; `amend`, whose other flags are
    `append`'s, is named with those of its own. With `relabel`, it offers
    `relabel` too, for an entry whose labels the role can show wrong, and
    gives its arguments; with `wrapped`, it says that the wrap-up is over."""
    verbs = ("append", "note", "strike") + (("relabel",) if relabel else ())
    return DISPATCH_LINE.format(report=report, store=STORE_NAME, tool=TOOL_PATH,
                                relabel_line=DISPATCH_RELABEL if relabel else "",
                                kind_labels=kind_labels_text(),
                                label_pairing=LABEL_PAIRING,
                                verb_usage=verb_usage(*verbs)
                                ) + (DISPATCH_WRAPPED if wrapped else "")


def _collapse(text: str | None) -> str:
    return " ".join((text or "").split())


def _lines(text: str) -> list[str]:
    """Text as the store keeps it: one string per line, the outer blank
    lines and trailing spaces taken off."""
    lines = [line.rstrip() for line in (text or "").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now_iso() -> str:
    """The time an entry is created (`created_at`): the process's local wall
    clock, offset-aware, as the loops write every time (run_loop's
    `_now_iso`)."""
    return datetime.now().astimezone().isoformat()


def _date(date: str | None) -> str:
    if date is None:
        return _today()
    if not _DATE_RE.fullmatch(date):
        raise ReportError(f"--date {date!r} is not YYYY-MM-DD")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ReportError(f"--date {date!r} is not YYYY-MM-DD") from None
    return date


def _plural(n: int, noun: str, plural: str | None = None) -> str:
    return f"{n} {noun if n == 1 else (plural or noun + 's')}"


def opens_with_none(consequence: str | None) -> bool:
    """Whether a Consequence line says `none`: its first word, any case, with
    markup and punctuation stripped."""
    words = (consequence or "").split()
    return bool(words) and words[0].strip(_MARKUP).lower() == "none"


def tool_labels(kind: str, consequence: str | None) -> dict | None:
    """The labels the tool gives an entry a loop enters without any: an
    action, an event or a decision describes no problem when its
    Consequence opens with "none", and one whose trigger and impact are
    unknown when it says anything else — the wrap-up then looks. Any other
    kind is left unlabelled."""
    if kind not in TOOL_LABELLED:
        return None
    value = "none" if opens_with_none(consequence) else "unknown"
    return dict.fromkeys(("trigger", "impact", "signal"), value)


def _ordered_labels(labels: dict) -> dict:
    return {k: labels[k] for k in LABELS if labels.get(k) is not None}


def _kind_of(section: str) -> str:
    """A caller's `section` — one of the five old section names, or a
    kind — as a kind."""
    if section in SECTIONS:
        return SECTIONS[section]
    if section in KINDS:
        return section
    raise ReportError(f"unknown kind {section!r}; kinds are " + ", ".join(KINDS)
                      + " (or the sections " + ", ".join(SECTIONS) + ")")


def _home_kind(entry: dict) -> str | None:
    """The kind a section-or-kind argument matches an entry on: the section
    it stood under, for an imported entry; its kind otherwise."""
    if entry.get("section") in SECTIONS:
        return SECTIONS[entry["section"]]
    return entry.get("kind")


# -- the store: lock, load, save ---------------------------------------------

_HELD = threading.local()


@contextlib.contextmanager
def _locked(slice_dir: Path | str):
    """An exclusive flock on the slice directory for the length of one
    read-modify-write. Re-entrant within a thread (a second fd on the
    directory would be a second flock owner and wait on itself); a lock
    that is held is waited for; a filesystem that cannot lock gets the
    write without it — a write never fails for the lock."""
    key = os.path.abspath(slice_dir)
    held = getattr(_HELD, "dirs", None)
    if held is None:
        held = _HELD.dirs = {}
    if held.get(key):
        held[key] += 1
        try:
            yield
        finally:
            held[key] -= 1
        return
    fd = None
    try:
        fd = os.open(key, os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:
        if fd is not None:
            os.close(fd)
            fd = None
    held[key] = 1
    try:
        yield
    finally:
        del held[key]
        if fd is not None:
            os.close(fd)


def _write_atomic(path: Path, text: str) -> None:
    """Write through a temp file in the same directory and os.replace, so a
    reader never sees half a file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _dump(store: dict) -> str:
    return json.dumps(store, indent=2, ensure_ascii=False) + "\n"


def _save(slice_dir: Path | str, store: dict) -> None:
    _write_atomic(store_path(slice_dir), _dump(store))


def _new_store(slice_dir: Path | str) -> dict:
    return {"store": STORE_VERSION, "slice": Path(slice_dir).resolve().name,
            "closed": None, "entries": []}


def _load(slice_dir: Path | str) -> dict:
    """The store. Called under the lock."""
    path = store_path(slice_dir)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ReportError(f"{path} does not exist — run `close_out.py init` "
                          "(both loops do at start)") from None
    except OSError as e:
        raise ReportError(f"{path} is unreadable: {e}") from None
    try:
        store = json.loads(text)
    except json.JSONDecodeError as e:
        raise ReportError(f"{path} is not valid JSON: {e}") from None
    if not isinstance(store, dict) or not isinstance(store.get("entries"), list):
        raise ReportError(f"{path} is not a close-out store")
    return store


def _read_store(slice_dir: Path | str) -> dict:
    with _locked(slice_dir):
        return _load(slice_dir)


@contextlib.contextmanager
def _writing(slice_dir: Path | str):
    """The one path every change of the store takes: lock, load, change,
    save when something changed, release. Nothing is rendered: the report is
    rendered once, at the run's end (`render_report`). An exception inside
    writes nothing."""
    with _locked(slice_dir):
        store = _load(slice_dir)
        before = _dump(store)
        yield store
        if _dump(store) != before:
            _save(slice_dir, store)


def _find(store: dict, eid: str) -> dict:
    eid = eid.strip()
    if not _ID_RE.fullmatch(eid):
        raise ReportError(f"{eid!r} is not an entry id — a letter and a "
                          "number, like B3")
    for entry in store["entries"]:
        if entry["id"] == eid:
            return entry
    raise ReportError(f"no entry {eid} in the report")


def _next_id(store: dict, letter: str) -> str:
    """The letter and the next number under it — every entry that carries
    the letter counts, struck ones included, and those taken out of the store
    since (`spend_ids`); ids are never reused."""
    nums = [int(m.group(2)) for e in store["entries"]
            if (m := _ID_RE.fullmatch(e["id"])) and m.group(1) == letter]
    spent = (store.get("spent") or {}).get(letter, 0)
    return f"{letter}{max([spent, *nums]) + 1}"


def spend_ids(store: dict, ids) -> dict:
    """`store` with `ids`, of entries that are taken out of it, never to be
    given out again: `spent`, the highest number of each letter. As it is
    where there are none."""
    spent = dict(store.get("spent") or {})
    for eid in ids:
        m = _ID_RE.fullmatch(eid)
        spent[m.group(1)] = max(spent.get(m.group(1), 0), int(m.group(2)))
    return {**store, "spent": spent} if spent else store


def _split_provenance(provenance: str | None) -> tuple[str | None, str | None]:
    """(`witnessed` | `read` | None, the rest) — the evidence class is the
    first word when it is one; otherwise the provenance is kept whole."""
    text = _collapse(provenance)
    if not text:
        return None, None
    first, _, rest = text.partition(" ")
    word = first.strip(_MARKUP).lower()
    if word in ("witnessed", "read") and first.rstrip(_MARKUP).lower() == word:
        # `witnessed — author`, `read: author`, `read, author`: the
        # separator goes with the word.
        tail = first[len(first.rstrip(_MARKUP)):] + (" " + rest if rest else "")
        author = tail.strip().lstrip("—–-:;,").strip()
        return word, author or None
    return None, text


def _entry(eid: str, kind: str | None, headline: str, body: list[str],
           consequence: str | None, provenance: str | None,
           severity: str | None, labels: dict | None,
           proposal: str | None = None, by: str | None = None) -> dict:
    evidence, author = _split_provenance(provenance)
    return {
        "id": eid, "kind": kind, "grade": severity,
        "headline": _collapse(headline), "body": body,
        "consequence": _collapse(consequence) or None,
        "proposal": _collapse(proposal) or None,
        "evidence": evidence, "author": author, "by": _collapse(by) or None,
        "created_at": _now_iso(),
        "labels": _ordered_labels(labels) if labels is not None else None,
        "notes": [], "wrap_up": None, "strike": None, "ruling": None,
    }


# The kinds that take each field an entry carries for the block it renders
# to, each only where given; `due`, the driver's, any kind takes.
# `_ask_problems` applies it.
_ASK_TAKES = {"options": ("decision", "action"), "recommend": ("decision",),
              "check": ("action",)}


def _ask_problems(entry: dict) -> list[str]:
    """What keeps an entry's options, recommendation, check or due from the
    block it renders to: a field its kind does not take, an option list
    `asks_checks.py` would refuse, a recommendation naming no option, a due that is
    no step of the run."""
    kind = entry.get("kind")
    found: list[str] = []
    for key, kinds in _ASK_TAKES.items():
        if entry.get(key) is not None and kind not in kinds:
            takers = " or ".join(f"a{'n' if k[0] in 'aeiou' else ''} {k}" for k in kinds)
            found.append(f"--{'option' if key == 'options' else key} is {takers}'s, "
                         f"not a{'n' if (kind or ' ')[0] in 'aeiou' else ''} {kind}'s")
    options = entry.get("options")
    if options is not None:
        found += [f.removeprefix("the ask: ") for f in
                  asks_checks._options_problems(options, "the ask")]
        if kind == "decision" and len(options) < 2:
            found.append("a decision puts two options or more (--option, repeated)")
    recommend = entry.get("recommend")
    if recommend is not None and recommend not in [o.get("label") for o in options or ()
                                                   if isinstance(o, dict)]:
        found.append(f"--recommend {recommend!r} names no --option")
    if entry.get("check") is not None and kind == "action":
        found += [f"--check: {fault}" for fault in checks.problems(entry["check"])]
    elif entry.get("check") is not None and not _collapse(entry["check"]):
        found.append("--check is empty")
    if entry.get("due") is not None and entry["due"] not in DUES:
        found.append(f"--due is one of {', '.join(DUES)}, not {entry['due']!r}")
    return found


def _set_ask_fields(entry: dict, options=None, recommend: str | None = None,
                    check: str | None = None, due: str | None = None) -> None:
    """Each field given in place of the entry's; an empty one removes it."""
    given = {"options": options, "recommend": recommend, "check": check, "due": due}
    for key, value in given.items():
        if value is None:
            continue
        if value in ("", []):
            entry.pop(key, None)
        elif key == "options":
            entry[key] = asks._options(value)
        else:
            entry[key] = _collapse(value)


# -- the API both loops import -----------------------------------------------

def init_report(slice_dir: Path | str) -> bool:
    """Create the store, without entries. True when created; False when a
    store was already there, which is left as it is."""
    with _locked(slice_dir):
        if store_path(slice_dir).exists():
            return False
        _save(slice_dir, _new_store(slice_dir))
        return True


def append_entry(slice_dir: Path | str, section: str, headline: str,
                 body: str, consequence: str | None = None,
                 provenance: str | None = None,
                 severity: str | None = None,
                 labels: dict | None = None,
                 proposal: str | None = None,
                 by: str | None = None, *, options=None,
                 recommend: str | None = None, check: str | None = None,
                 due: str | None = None) -> str:
    """Append one entry; returns its id. `section` is a kind or one of the
    old section names. The loops' path, and it refuses nothing about labels
    or the proposal: without labels, an action, an event or a decision gets
    the tool's own (`tool_labels`) and any other kind is stored unlabelled.
    The CLI checks an author's labels and proposal before it gets here.
    `options` (labels, or (label, line) pairs), `recommend`, `check` and
    `due` are the block's and the driver's, refused where the kind does not
    take them (`_ask_problems`). `by` is the appender, kept as the record of
    who wrote it."""
    kind = _kind_of(section)
    if severity is not None and severity not in SEVERITIES:
        raise ReportError(f"unknown severity {severity!r}; one of "
                          + ", ".join(SEVERITIES))
    if labels is None:
        labels = tool_labels(kind, consequence)
    with _writing(slice_dir) as store:
        eid = _next_id(store, KINDS[kind])
        entry = _entry(eid, kind, headline, _lines(body), consequence, provenance,
                       severity, labels, proposal, by)
        _set_ask_fields(entry, options, recommend, check, due)
        errors = _ask_problems(entry)
        if errors:
            raise ReportError("\n".join(errors))
        store["entries"].append(entry)
    return eid


def _headline_with_grade(entry: dict) -> str:
    return entry["headline"] + (f" · {entry['grade']}" if entry.get("grade") else "")


def find_by_headline(slice_dir: Path | str, section: str,
                     headline: str) -> str | None:
    """The id of the entry of that kind (or, imported, under that old
    section) whose headline is `headline`, live or struck, or None. The
    comparison is whitespace-collapsed on both sides, a ` · <grade>` tail
    ignored. For a writer that must enter a thing once however often it
    runs — a struck entry counts, because striking is how the entry was
    settled, not a request to write it again."""
    kind = _kind_of(section)
    want = _collapse(headline)
    for entry in _read_store(slice_dir)["entries"]:
        if _home_kind(entry) != kind:
            continue
        if want in (entry["headline"], _headline_with_grade(entry)):
            return entry["id"]
    return None


# How the plan loop signs what it seeds: the end of the entry's provenance,
# and the writer of its history notes.
SEEDER = "the plan loop"
SEEDED = f"seeded by {SEEDER}"


def _seed_alone(entry: dict) -> bool:
    """Whether nobody but the plan loop has written on an action it seeded."""
    return not (entry.get("restated") or entry.get("wrap_up") or entry.get("ruling")
                or any(note.get("by") != SEEDER for note in entry["notes"]))


def seed_action(slice_dir: Path | str, headline: str, body: str, *,
                consequence: str, provenance: str, proposal: str,
                settles: list[str], push: bool = False) -> tuple[str, str]:
    """Enter an action the plan owes the operator once, however often the plan
    loop runs. `settles` are the criteria it settles, the field
    `settle_criterion` finds it by; `provenance` ends in SEEDED. An action
    the store holds is the same one where it settles any of them
    (`action_criteria`), a `push` hold's where it has the headline, which the
    run loop's push check finds it by too.

    One struck, or one the loop did not write, is left be, and the criteria it
    alone answers get no other. A live one of the loop's is brought to the plan's
    words where the plan changed since — it settles other criteria now, or
    nobody has written on it — with a history note of what stood there; a
    second one nobody has written on, its criteria all among these, is struck,
    since one act is one action. Returns the id and `entered`, `amended` or
    `held`."""
    day, did = _today(), "held"
    with _writing(slice_dir) as store:
        actions = [e for e in store["entries"] if _home_kind(e) == "action"]
        if push:
            found = [e for e in actions
                     if _collapse(headline) in (e["headline"], _headline_with_grade(e))]
        else:
            found = [e for e in actions if set(action_criteria(e)) & set(settles)]
        ours, theirs = [], []
        for entry in found:
            seeded = (entry.get("author") or "").endswith(SEEDED)
            (ours if seeded and not entry.get("strike") else theirs).append(entry)
        if not push:
            answered = ({vid for e in theirs for vid in action_criteria(e)}
                        - {vid for e in ours for vid in action_criteria(e)})
            settles = [vid for vid in settles if vid not in answered]
        if theirs and (not settles or (push and not ours)):
            return theirs[0]["id"], did
        new = _entry(ours[0]["id"] if ours else _next_id(store, KINDS["action"]),
                     "action", headline, _lines(body), consequence, provenance, None,
                     tool_labels("action", consequence), proposal)
        new["settles"] = settles
        if not ours:
            store["entries"].append(new)
            return new["id"], "entered"
        entry, *others = ours
        for other in others:
            if _seed_alone(other) and set(action_criteria(other)) <= set(settles):
                _strike(other, f"the same act as {entry['id']}, which settles its criteria",
                        SEEDER, None, day)
                did = "amended"
        old = json.loads(json.dumps(entry))
        entry.update({key: new[key] for key in ("headline", "body", "consequence",
                                                "proposal", "evidence", "author", "settles")})
        if entry != old:
            if _seed_alone(old) or set(action_criteria(old)) != set(settles):
                entry["notes"].append(_amend_note(
                    SEEDER, day, ["the plan was completed again"], old, entry, []))
                return entry["id"], "amended"
            entry.clear()
            entry.update(old)
        return entry["id"], did


# An action the run needs before it starts — the plan-writer heads it
# `Before /dev:run-slice: …`. After-run ones (the plan loop's push-hold and
# owed-after entries) never match.
PRERUN_HEADLINE_RE = re.compile(r"^before\s+`?/dev:run-slice\b`?", re.IGNORECASE)


def is_prerun(entry: dict) -> bool:
    return (entry.get("kind") == "action"
            and bool(PRERUN_HEADLINE_RE.match(entry.get("headline") or "")))


def prerun_actions(slice_dir: Path | str) -> list[dict]:
    """Every action the run needs before it starts, struck or live, in order
    of arrival: `{id, headline, body, check, struck}`, the body as one text.
    A missing or unreadable store has none."""
    try:
        store = _read_store(slice_dir)
    except ReportError:
        return []
    return [{"id": e["id"], "headline": _headline_with_grade(e),
             "body": "\n".join(e.get("body") or []), "check": e.get("check"),
             "struck": bool(e.get("strike"))}
            for e in store["entries"] if is_prerun(e)]


def live_entries(slice_dir: Path | str, section: str) -> list[tuple[str, str]]:
    """(id, headline) of every live entry of that kind (or, imported, under
    that old section), in order of arrival — the headline with its
    ` · <grade>` tail, as `find_by_headline` compares it."""
    kind = _kind_of(section)
    return [(e["id"], _headline_with_grade(e))
            for e in _read_store(slice_dir)["entries"]
            if _home_kind(e) == kind and not e.get("strike")]


def live_ids(slice_dir: Path | str) -> set[str]:
    """The id of every live entry, of any kind — live as `live_entries`
    takes it: no strike has closed it."""
    return {e["id"] for e in _read_store(slice_dir)["entries"] if not e.get("strike")}


def has_live_entries(slice_dir: Path | str) -> bool:
    """Whether any entry is live, whatever its kind or its route: what there
    is to reconcile, where `worklist` names only what the table sends the
    wrap-up."""
    return bool(live_ids(slice_dir))


def add_note(slice_dir: Path | str, eid: str, by: str, text: str,
             date: str | None = None, relabel: dict | None = None,
             clears: str | None = None, unsettled: str | None = None) -> str:
    """Add `{by, date, text}` to an entry's notes — struck or not. With
    `clears`, one of CLEARABLE, the note says that the entry holds the push,
    or Acceptance, up no longer, for the reason in its text: an explicit
    mark, since a plain note may well say that the push carries what the
    entry describes. With `unsettled`, one of them too, it says that the
    entry does, and is not one to fix first: a commit of the slice holds what
    the push must not carry, which none after it takes out, or the slice falls
    short of a criterion worded right, which Acceptance fails. Either is
    refused on a struck
    entry and on one that is not owed before that, the second on an action
    too, which is the operator's to do; the last one counts. Returns the
    paragraph as the report shows it."""
    lines = _lines(text.strip())
    if not lines:
        raise ReportError("a note needs text")
    who = _collapse(by)
    if not who:
        raise ReportError("a note needs --by")
    day = _date(date)
    note = {"by": who, "date": day, "text": lines}
    if relabel:
        note["relabel"] = relabel
    marks = {key: before for key, before in (("clears", clears), ("unsettled", unsettled))
             if before is not None}
    if len(marks) > 1:
        raise ReportError("a note clears an entry or leaves it unsettled, never both")
    for key, before in marks.items():
        if before not in CLEARABLE:
            says = "clears an entry" if key == "clears" else "leaves an entry unsettled"
            raise ReportError(f"a note {says} for {' or '.join(CLEARABLE)}, not {before!r}")
    note.update(marks)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        for key, before in marks.items():
            _check_owed(entry, before, f"--{key}", slice_dir)
        if unsettled and entry.get("kind") == "action":
            raise ReportError(f"{entry['id']} is an action, the operator's to do: say what "
                              "you read in a note without --unsettled")
        entry["notes"].append(note)
    return _note_text(note)


def _check_owed(entry: dict, before: str, flag: str, slice_dir: Path | str) -> None:
    """Refuse the note `flag` makes on an entry that holds nothing up before
    `before`: a struck one, or one not owed before it."""
    if entry.get("strike"):
        raise ReportError(f"{entry['id']} is struck, so it holds nothing up — a note "
                          f"without {flag} adds to it")
    if not _owing(slice_dir, before)(entry):
        what = ("not due before it, nor a fix in a sensitive area of a repository the "
                "slice can push" if before == "push" else "not due before it")
        raise ReportError(f"{entry['id']} is not owed before the {before} ({what}), so "
                          f"there is nothing to settle — write the note without {flag}")


def _spans(old: str, text: str) -> list[tuple[int, int]]:
    """Where `old` stands in `text`, overlaps included; a run of whitespace
    in it matches any other, since `show` wraps a proposal."""
    pattern = "".join(r"\s+" if part.isspace() else re.escape(part)
                      for part in re.split(r"(\s+)", old) if part)
    ends: dict[int, int] = {}
    for m in re.finditer(f"(?=({pattern}))", text):
        ends.setdefault(m.end(1), m.start(1))
    return [(start, end) for end, start in ends.items()]


def _quoted(passage: str) -> str:
    return f"`{textwrap.shorten(passage, 80, placeholder=' …')}`"


def replace_note(slice_dir: Path | str, eid: str, by: str, text: str, passage: str,
                 date: str | None = None) -> str:
    """Write an entry's note again: the one note holding `passage` keeps its
    place, its writer and its date, and becomes a history note that says who
    replaced it, over its old text; the new note stands last, where it was
    written. Only a note someone wrote is replaced: a history note and a
    relabel's are the tool's own record. A clearing note replaced clears
    nothing any more, nor does an unsettling one count. Refused where no such
    note holds the passage or several do, and where the note says that
    already."""
    lines = _lines(text.strip())
    if not lines:
        raise ReportError("a note needs text")
    who = _collapse(by)
    if not who:
        raise ReportError("a note needs --by")
    if not passage.strip():
        raise ReportError("--replaces needs a passage of the note to replace")
    day = _date(date)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        holding = [n for n in entry["notes"] if _spans(passage, "\n".join(n["text"]))]
        written = [n for n in holding if not n.get("history") and not n.get("relabel")]
        if not written:
            raise ReportError(
                f"--replaces: no note of {entry['id']} holds {_quoted(passage)}"
                + (" but the tool's own record of a change, which stays" if holding else ""))
        if len(written) > 1:
            raise ReportError(
                f"--replaces: {len(written)} notes of {entry['id']} hold "
                f"{_quoted(passage)} — give a passage only the one you mean holds")
        old = written[0]
        if (old["by"], old["text"]) == (who, lines):
            raise ReportError(f"note changes nothing on {entry['id']}: that note says so "
                              "already")
        was = _note_lines(old)
        old["text"] = [f"note replaced by {who}, {day} — was: {was[0]}", *was[1:]]
        old["history"] = "note"
        old.pop("clears", None)
        old.pop("unsettled", None)
        note = {"by": who, "date": day, "text": lines}
        entry["notes"].append(note)
    return _note_text(note)


def _strike_tail(strike: dict) -> str:
    """What a struck heading carries after its `~~…~~`: the reason, the
    commit where the reason does not name it, the striker."""
    tail = strike["reason"]
    commit = strike.get("commit")
    if commit and commit not in tail:
        tail += f" ({commit})"
    if strike.get("by"):
        tail += f"; struck by {strike['by']}"
    return tail


def _struck_heading(entry: dict) -> str:
    return (f"### ~~{entry['id']} — {_headline_with_grade(entry)}~~ — "
            + _strike_tail(entry["strike"]))


def _strike_record(reason: str, by: str | None, commit: str | None, date: str) -> dict:
    reason = _collapse(reason)
    if not reason:
        raise ReportError("a strike needs a --reason")
    return {"reason": reason, "by": _collapse(by) or None,
            "date": date, "commit": _collapse(commit) or None}


def _strike(entry: dict, reason: str, by: str | None, commit: str | None,
            date: str) -> None:
    """Strike a live entry. One struck already is refused: the tool's own
    strikes — the read-back's, the close's, a settle's — take live entries
    only; `strike_entry`, `rule_entry` and `settle_criterion` replace a
    strike themselves, keeping the earlier one as a history note."""
    if entry.get("strike"):
        raise ReportError(f"{entry['id']} is already struck: "
                          + _struck_heading(entry)[4:] + ". A note adds to it.")
    entry["strike"] = _strike_record(reason, by, commit, date)


def unstrike_entry(slice_dir: Path | str, eid: str, by: str, reason: str,
                   date: str | None = None) -> str:
    """Take an entry's strike off, one that does not hold: a commit it names
    that does not do what the reason says, say. The strike stays as a history
    note of `by`'s that opens with their `reason`. Refused where nothing
    struck it, where the operator's ruling or its execution did, and on a
    closed report. A strike that the run-slice session wrote is the operator's
    answer to a stop, `done` say, and it alone takes that off again. Returns
    the entry's heading."""
    who, why, day = _collapse(by), _collapse(reason).rstrip("."), _date(date)
    if not who or not why:
        raise ReportError("unstrike needs --by and a --reason: what shows that the "
                          "strike does not hold")
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        old = entry.get("strike")
        if not old:
            raise ReportError(f"{entry['id']} is not struck")
        answered = (_OPERATORS_BY_RE.match(old.get("by") or "")
                    and not _OPERATORS_BY_RE.match(who))
        if store.get("closed") or _ruled(entry) or answered or old.get("by") in (
                RULED_BY, PILOT, PILOT_RULED_BY):
            raise ReportError(f"{entry['id']} was closed with the report or on the "
                              "operator's word, which stands")
        entry["strike"] = None
        entry["notes"].append({"by": who, "date": day, "history": "strike",
                               "text": [f"strike taken off: {why} — was: "
                                        + _strike_tail(old)]})
        return _heading(entry)


def _strike_note(who: str, day: str, old: dict) -> dict:
    """The history note a strike becomes when a later one replaces it."""
    return {"by": who, "date": day, "text": [f"strike replaced — was: {_strike_tail(old)}"],
            "history": "strike"}


def strike_entry(slice_dir: Path | str, eid: str, reason: str,
                 by: str | None = None, commit: str | None = None,
                 date: str | None = None) -> str:
    """Strike an entry; returns its struck heading. The entry stays in the
    store — in the Record of the report. One struck already has its strike
    replaced — the reason, the striker, the date and the commit — and the
    earlier strike stays as a history note, signed by whoever struck it
    again; a strike whose reason, striker and commit are the ones it holds
    changes nothing and is refused, nothing written."""
    day = _date(date)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        old = entry.get("strike")
        if not old:
            _strike(entry, reason, by, commit, day)
            return _struck_heading(entry)
        new = _strike_record(reason, by, commit, day)
        if all(new[k] == old.get(k) for k in ("reason", "by", "commit")):
            raise ReportError(f"strike changes nothing on {entry['id']}: it is struck "
                              f"so already — {_strike_tail(old)}")
        entry["notes"].append(_strike_note(new["by"] or "strike", day, old))
        entry["strike"] = new
        return _struck_heading(entry)


UNLABELLED_MARK = "—"


def _label_changes(old: dict | None, new: dict) -> dict:
    old = old or {}
    return {k: [old.get(k), new.get(k)] for k in LABELS
            if old.get(k) != new.get(k)}


def _changes_text(changes: dict) -> str:
    return ", ".join(f"{k}: {o or UNLABELLED_MARK} → {n or UNLABELLED_MARK}"
                     for k, (o, n) in changes.items())


def _relabel(entry: dict, who: str, day: str, note_lines: list[str],
             kind: str | None, labels: dict | None,
             slice_dir: Path | str) -> dict:
    """Apply a relabel to `entry` in place — the merged labels, the kind —
    and append the note that says what changed, its `relabel` record the
    (old, new) of every key it changed. Returns the note."""
    eid = entry["id"]
    old_kind = entry.get("kind")
    new_kind = kind or old_kind
    if new_kind not in KINDS:
        raise ReportError(f"{eid} has no kind; relabel it with --kind")
    old = effective_labels(entry) or {}
    given = {k: v for k, v in (labels or {}).items() if v is not None}
    clear = _clears_for(given)
    if clear:
        del given["for"]
    dropped = ([k for k in old if k not in CARRIES[new_kind] and k not in given]
               if new_kind != old_kind else [])
    merged = {k: v for k, v in old.items() if k not in dropped}
    merged.update(given)
    if clear:
        merged.pop("for", None)
    merged = _ordered_labels(merged)
    errors = check_labels(new_kind, merged, entry.get("consequence"),
                          slice_dir, given=labels or {}, relabel=True)
    if errors:
        raise ReportError("\n".join(errors))
    changes = _label_changes(entry.get("labels"), merged)
    if new_kind != old_kind:
        changes = {"kind": [old_kind, new_kind], **changes}
    if not changes:
        raise ReportError(f"relabel changes nothing on {eid}: its labels "
                          "are already those")
    entry["kind"] = new_kind
    entry["labels"] = merged
    said = _changes_text(changes)
    if dropped:
        said += (f"; dropped {_join(dropped)}, which a"
                 f"{'n' if new_kind[0] in 'aeiou' else ''} {new_kind} does not carry")
    text = [f"relabelled ({said}): {note_lines[0]}", *note_lines[1:]]
    record = {"by": who, "date": day, "text": text, "relabel": changes}
    entry["notes"].append(record)
    return record


def relabel_entry(slice_dir: Path | str, eid: str, by: str, note: str,
                  kind: str | None = None, labels: dict | None = None,
                  date: str | None = None, dry_run: bool = False) -> str:
    """Merge `labels` into an entry's (an unlabelled one gets its first),
    correct its kind where given — the id stays — and leave a note saying
    what changed and why; `for` given as `none` (FOR_CLEAR) removes the
    label. The refusals of `append` apply to the labels as they are after
    the change, but not the one against the Consequence line (that is the
    author's text; the wrap-up corrects a label from the code), and `for`
    is checked only where the call gives one.
    A new kind drops every old label it does not carry (CARRIES), and the
    note names them. Returns the note's paragraph. With `dry_run`, the same
    relabel is made on a copy of the store and nothing is written: the
    paragraph is followed by a `route:` line — the section of the report
    and the Route the entry would take after it."""
    note_lines = _lines(note.strip())
    if not note_lines:
        raise ReportError("relabel needs a --note: what was found")
    who = _collapse(by)
    if not who:
        raise ReportError("relabel needs --by")
    day = _date(date)
    if dry_run:
        entry = _find(_read_store(slice_dir), eid)
        record = _relabel(entry, who, day, note_lines, kind, labels, slice_dir)
        key, words = route(entry, touched_repos(slice_dir), slice_stages(slice_dir))
        return f"{_note_text(record)}\nroute: {report_section(key)} — {words}"
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        return _note_text(_relabel(entry, who, day, note_lines, kind, labels,
                                   slice_dir))


def _amended(entry: dict, slice_dir: Path | str, headline: str | None,
             body: str | None, consequence: str | None, proposal: str | None,
             provenance: str | None, severity: str | None,
             labels: dict | None, asked: dict | None = None) -> dict:
    """A copy of `entry` with each field given in place of its own, and the
    checks `append` makes run on the result: the labels as they would be
    stored (the given merged over the entry's, `for` given as `none`
    removed), against the Consequence line as it would read, what an
    author owes by kind (`author_problems`), and the block's fields
    (`asked`: options, recommend, check, due). Refused — every refusal in
    one error — when it would not pass them."""
    kind = entry["kind"]
    new = json.loads(json.dumps(entry))
    errors: list[str] = []
    if headline is not None:
        new["headline"] = _collapse(headline)
        if not new["headline"]:
            errors.append("--headline needs text: the claim itself")
    if body is not None:
        new["body"] = _lines(body)
        if not new["body"]:
            errors.append("--body needs text")
    if consequence is not None:
        new["consequence"] = _collapse(consequence)
        if not new["consequence"]:
            errors.append("--consequence needs text: what an operator or user "
                          "experiences, or none")
    if proposal is not None:
        new["proposal"] = _collapse(proposal) or None
        new.pop("proposal_by", None)
    if provenance is not None:
        new["evidence"], new["author"] = _split_provenance(provenance)
    if severity is not None:
        if severity not in SEVERITIES:
            errors.append(f"unknown severity {severity!r}; one of " + ", ".join(SEVERITIES))
        new["grade"] = severity
    _set_ask_fields(new, **(asked or {}))
    given = {k: v for k, v in (labels or {}).items() if v is not None}
    merged = dict(entry.get("labels") or {})
    if given:
        clear = _clears_for(given)
        if clear:
            del given["for"]
            merged.pop("for", None)
        given = normalise_for(given, slice_dir)
        merged.update(given)
        new["labels"] = merged = _ordered_labels(merged)
    errors += check_labels(kind, merged, new["consequence"], slice_dir, given=given)
    errors += author_problems(new)
    if errors:
        raise ReportError("\n".join(errors))
    return new


def _passage_texts(entry: dict) -> dict[tuple, str]:
    """The texts of an entry `amend --replace` looks in, by the field each is
    — the keys of `_replaced`'s result — and for an option its place and
    which half it is."""
    texts = {("headline",): entry["headline"], ("body",): "\n".join(entry["body"]),
             ("consequence",): entry.get("consequence"),
             ("proposal",): entry.get("proposal"), ("provenance",): _provenance(entry),
             ("check",): entry.get("check")}
    for i, opt in enumerate(entry.get("options") or []):
        texts |= {("options", i, half): opt.get(half) for half in ("label", "line")}
    return {key: text for key, text in texts.items() if text}


def _replaced(entry: dict, pairs) -> tuple[dict, list[tuple[str, str, str]]]:
    """What `--replace OLD NEW`, given once or more, makes of an entry's
    fields: each field it changes, whole, as `amend_entry` takes it, and per
    pair the field, the passage as it stood and what stands there now. An OLD
    that is not in the entry's fields exactly once is refused, every pair's
    fault in one error; a later pair reads what an earlier one wrote."""
    texts = _passage_texts(entry)
    passages: list[tuple[str, str, str]] = []
    errors: list[str] = []
    for old, new in pairs:
        if not old.strip():
            errors.append("--replace needs OLD: the passage to replace")
            continue
        hits = [(key, *span) for key, text in texts.items() for span in _spans(old, text)]
        if len(hits) == 1:
            (key, start, end), = hits
            passages.append((key[0], texts[key][start:end], new))
            texts[key] = texts[key][:start] + new + texts[key][end:]
        elif hits:
            named = ", ".join(dict.fromkeys(key[0] for key, _, _ in hits))
            errors.append(f"--replace: {_quoted(old)} stands {len(hits)} times in "
                          f"{entry['id']} ({named}): give more of the text around the one "
                          "you mean")
        else:
            told = entry.get("restated") or {}
            where = ""
            if any(_spans(old, "\n".join(n["text"])) for n in entry["notes"]):
                where = " — a note is written again with `note --replaces`"
            elif _spans(old, "\n".join([told.get("headline", ""), *told.get("body", ()),
                                        told.get("consequence", "")])):
                where = " — the restatement is written again with `restate`"
            errors.append(f"--replace: {_quoted(old)} is nowhere in {entry['id']}'s "
                          "headline, body, consequence, proposal, provenance, options or "
                          f"check{where}")
    if errors:
        raise ReportError("\n".join(errors))
    fields: dict = {name: texts[(name,)] for name, _, _ in passages if name != "options"}
    if any(name == "options" for name, _, _ in passages):
        fields["options"] = [{half: texts.get(("options", i, half), "")
                              for half in ("label", "line")}
                             for i in range(len(entry["options"]))]
    return fields, passages


def _amendable(entry: dict) -> dict[str, list[str]]:
    """What `amend` can change of an entry but its labels, each in lines
    under its flag's name; no lines for a field the entry does not have."""
    return {"by": _lines(entry.get("by") or ""), "headline": [entry["headline"]],
            "body": entry["body"], "consequence": _lines(entry.get("consequence") or ""),
            "proposal": _lines(entry.get("proposal") or ""),
            "options": _option_lines(entry),
            **{key: _lines(entry.get(key) or "") for key in ("recommend", "check", "due")},
            "settles": _lines(", ".join(entry.get("settles") or [])),
            "provenance": _lines(_provenance(entry) or ""),
            "severity": _lines(entry.get("grade") or "")}


def _amend_note(who: str, day: str, why: list[str], old: dict, new: dict,
                passages: list[tuple[str, str, str]]) -> dict:
    """The history note an amend leaves: who made it, why, and what stood in
    each field it changed — for a passage replaced (`_replaced`) the passage
    alone, with what took its place."""
    names = list(dict.fromkeys(name for name, _, _ in passages))
    was: list[str] = []
    for name, before, after in passages:
        was += ["", *f"{name}, a passage — was: {before}".split("\n"),
                *f"now: {after or '(taken out)'}".split("\n")]
    now = _amendable(new)
    for name, before in _amendable(old).items():
        if before == now[name] or name in names:
            continue
        names.append(name)
        if name in ("body", "options") and before:
            was += ["", f"{name} — was:", "", *before]
        else:
            was += ["", f"{name} — was: {' '.join(before) or UNLABELLED_MARK}"]
    changes = _label_changes(old.get("labels"), new.get("labels") or {})
    if changes:
        names.append("labels")
        was += ["", "labels — " + _changes_text(changes)]
    return {"by": who, "date": day, "history": "amend",
            **({"labels": changes} if changes else {}),
            "text": [f"amended ({', '.join(names)}): {why[0]}", *why[1:], *was]}


def amend_entry(slice_dir: Path | str, eid: str, *, amended_by: str, note: str,
                replace=(), date: str | None = None, by: str | None = None,
                headline: str | None = None, body: str | None = None,
                consequence: str | None = None, proposal: str | None = None,
                provenance: str | None = None, severity: str | None = None,
                labels: dict | None = None, options=None,
                recommend: str | None = None, check: str | None = None,
                due: str | None = None) -> str:
    """Correct a live entry: each field given replaces the entry's, the
    labels merged over its own (`for` given as `none`, the FOR_CLEAR,
    removes the label), each (old, new) pair of `replace` one passage of a
    field (`_replaced`), and the result checked as `append` checks an
    author's entry (`_amended`); `by` replaces who wrote it. Anyone with the
    pen amends, until the report is rendered at the run's end. The amend
    stays in the entry's notes, in the order of what was written there, as a
    history note of `amended_by` with the reason, `note`, and what it
    replaced (`_amend_note`). The id and the kind never change. Returns the
    entry's heading."""
    who = _collapse(amended_by)
    if not who:
        raise ReportError("amend needs --amended-by: who corrects the entry")
    why = _lines(note.strip())
    if not why:
        raise ReportError("amend needs a --note: why the entry is corrected")
    day = _date(date)
    given = {"headline": headline, "body": body, "consequence": consequence,
             "proposal": proposal, "provenance": provenance, "options": options,
             "check": check}
    if not replace and all(v is None for v in (
            *given.values(), by, severity, recommend, due, *(labels or {}).values())):
        raise ReportError("amend needs a field to replace: any of `append`'s flags "
                          "but --kind, or --replace for one passage")
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        eid = entry["id"]
        if entry.get("strike"):
            raise ReportError(f"{eid} is struck — a struck entry is settled; a note "
                              "adds to it")
        fields, passages = _replaced(entry, replace)
        twice = [name for name in fields if given[name] is not None]
        if twice:
            raise ReportError(f"--replace changes a passage of the {_join(twice)}, which "
                              "this call also gives whole: one or the other")
        given |= fields
        new = _amended(entry, slice_dir, given["headline"], given["body"],
                       given["consequence"], given["proposal"], given["provenance"],
                       severity, labels,
                       {"options": given["options"], "recommend": recommend,
                        "check": given["check"], "due": due})
        if _collapse(by):
            new["by"] = _collapse(by)
        if new == entry:
            raise ReportError(f"amend changes nothing on {eid}: it already holds that")
        new["notes"].append(_amend_note(who, day, why, entry, new, passages))
        entry.clear()
        entry.update(new)
        return _heading(entry)


# The wrap-up's marks: outcome → (the flag that makes it, what its note says
# the wrap-up did). A card request and a request for the operator's word are
# proposals (`propose --card`, `propose --word`); a look that changed nothing
# is a note (`note --left`).
MARKS = {
    "left": ("note --left", "looked and left it"),
    "card": ("propose --card", "asks for a card"),
    "word": ("propose --word", "asks for the operator's word"),
}


def _card_text(entry: dict, vmap: dict[str, dict]) -> str:
    """The card an entry files once its card request is agreed: the
    section's heading, then its paragraphs."""
    return "\n\n".join([_ask_headline(entry, vmap), *_section(entry)])


def _proposal_note(who: str, day: str, old: str) -> dict:
    return {"by": who, "date": day, "text": [f"proposal replaced — was: {old}"],
            "history": "proposal"}


def _set_proposal(entry: dict, who: str, day: str, text: str) -> None:
    """Give the entry `text` as its proposal, `who`'s; one it already had, and
    that says something else, stays as a history note signed by whoever
    replaced it. The same words again stay whose they were."""
    old = entry.get("proposal")
    if old and old != text:
        entry["notes"].append(_proposal_note(who, day, old))
    entry.pop("proposed", None)
    if old != text:
        entry["proposal_by"] = who
    entry["proposal"] = text


def _mark(entry: dict, outcome: str, who: str, day: str, lines: list[str]) -> None:
    """The wrap-up's mark on the entry; a mark it had already stays, as a
    history note."""
    prior = entry.get("wrap_up") or None
    if prior:
        entry["notes"].append(_mark_note(prior))
    entry["wrap_up"] = {"outcome": outcome, "by": who, "date": day, "text": lines}


def propose_entry(slice_dir: Path | str, eid: str, by: str, text: str,
                  date: str | None = None, mark: str | None = None) -> str:
    """Give a live entry its proposal — what its author would do about it
    and why — or replace the one it has, the old one kept as a note. With
    `mark`, the proposal is the wrap-up's mark too: `card` asks for a card,
    and makes the entry a card request; `word` asks for the operator's word
    on an edit a rule of the project reserves for them, and brings the entry
    to them, whatever the table's route. Returns the Proposal line."""
    if mark is not None and mark not in ("card", "word"):
        raise ReportError(f"unknown mark {mark!r}; card or word")
    proposal = _collapse(text)
    if not proposal:
        raise ReportError("a proposal needs --text")
    who = _collapse(by)
    if not who:
        raise ReportError("a proposal needs --by")
    day = _date(date)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        if entry.get("strike"):
            raise ReportError(f"{eid} is struck — a struck entry is settled")
        if mark is not None and not entry.get("restated"):
            what = ("the card's summary, its body the card's text" if mark == "card"
                    else "the edit asked for, its body the exact edit and the rule "
                         "that reserves it")
            raise ReportError(
                f"{entry['id']} is not restated: the section is what Agree carries out, so "
                f"`restate` it first — its heading {what} — and propose in one line")
        _set_proposal(entry, who, day, proposal)
        if mark is not None:
            _mark(entry, mark, who, day, _lines(text.strip()))
    return f"**Proposal:** {proposal}"


def _restated_note(who: str, day: str, old: dict) -> dict:
    """The history note a restatement becomes when a later one replaces it."""
    return {"by": who, "date": day,
            "text": [f"restatement replaced — was: {old['headline']}", "", *old["body"]],
            "history": "restated"}


def _kept_fields(new: dict, old: dict | None) -> list[str]:
    """Carry into the restatement `new` the consequence and the provenance
    of the one before, `old`, where `new` gives none of its own — a shorter
    restate must not bring back the author's lines the facts disproved
    (KubeCoder slice 254's T1) — and return what it kept, by the names the
    section gives them."""
    kept: list[str] = []
    if not old:
        return kept
    if "consequence" not in new and old.get("consequence"):
        new["consequence"] = old["consequence"]
        kept.append("Consequence")
    if "evidence" not in new and (old.get("evidence") or old.get("author")):
        new.update(evidence=old.get("evidence"), author=old.get("author"))
        kept.append("Provenance")
    return kept


def _kept_text(kept: list[str]) -> str:
    """`restate`'s line for the fields it kept from the restatement before."""
    flags = " or ".join(f"--{name.lower()}" for name in kept)
    return (f"the previous restatement's {_join(kept)}, which this call leaves out; "
            f"give {flags} to replace {'them' if len(kept) > 1 else 'it'}")


def restate_entry(slice_dir: Path | str, eid: str, by: str, headline: str, body: str,
                  consequence: str | None = None, provenance: str | None = None,
                  date: str | None = None) -> str:
    """Give a live entry the section the document shows for it: its
    heading, its body, and the consequence and the provenance where given,
    in place of its author's — the current story, told once, where a note
    would have told it again under the author's. The author's text stays
    in the entry, and the record shows it; a restatement already there,
    and that says something else, stays as a history note, and its
    consequence and provenance stay in the new one where this call gives
    none (`_kept_fields`). Returns the section's heading and a line naming
    what was kept, where something was."""
    who = _collapse(by)
    if not who:
        raise ReportError("a restatement needs --by")
    head = _collapse(headline)
    if not head:
        raise ReportError("a restatement needs --headline: the ask, in one line")
    lines = _lines(body)
    if not lines:
        raise ReportError("a restatement needs --body: the story the section tells")
    day = _date(date)
    new: dict = {"by": who, "date": day, "headline": head, "body": lines}
    if _collapse(consequence):
        new["consequence"] = _collapse(consequence)
    evidence, author = _split_provenance(provenance)
    if evidence or author:
        new.update(evidence=evidence, author=author)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        if entry.get("strike"):
            raise ReportError(f"{entry['id']} is struck — a struck entry is settled")
        old = entry.get("restated")
        kept = _kept_fields(new, old)
        said = {k: v for k, v in new.items() if k not in ("by", "date")}
        if old and {k: v for k, v in old.items() if k not in ("by", "date")} != said:
            entry["notes"].append(_restated_note(who, day, old))
        entry["restated"] = new
    out = [f"## {head}"]
    if kept:
        out.append(f"kept {_kept_text(kept)}")
    return "\n".join(out)


def _mark_note(mark: dict) -> dict:
    """The history note a mark becomes when a later mark replaces it."""
    return {"by": mark["by"], "date": mark["date"], "text": _wrap_up_lines(mark),
            "history": "wrap-up"}


def _mark_text(mark: dict) -> str:
    return _note_text({"by": mark["by"], "date": mark["date"],
                       "text": _wrap_up_lines(mark)})


def leave_entry(slice_dir: Path | str, eid: str, by: str, text: str,
                date: str | None = None) -> str:
    """The wrap-up looked at an entry and changed nothing (`note --left`):
    what waited for it is closed; every other route stands. Refused on an
    entry marked a card request, whose mark is `propose --card`. Returns the
    mark as the record shows it."""
    lines = _lines(text.strip())
    if not lines:
        raise ReportError("the wrap-up's mark needs --text")
    who = _collapse(by)
    if not who:
        raise ReportError("the wrap-up's mark needs --by")
    day = _date(date)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        if entry.get("strike"):
            raise ReportError(f"{eid} is struck — a struck entry is settled")
        if (entry.get("wrap_up") or {}).get("outcome") == "card":
            raise ReportError(
                f"{entry['id']} is a card request — the wrap-up asked for a card, and "
                f"`propose --card` is its mark: a `note --left` would replace it and close "
                f"the entry. Write the card request again with `propose --card` where it "
                f"changed")
        _mark(entry, "left", who, day, lines)
        return _mark_text(entry["wrap_up"])


# The history note the run loop leaves on each entry a wrap-up was given when
# that wrap-up is left out of the landing (AIWF-143): the store goes back to
# where it stood before the wrap-up, and without the note the entry read
# "Not reached… nobody has looked at it since its author" while the wrap-up
# had fixed it on a branch nobody merged.
DROPPED = "wrap-up-dropped"

# What a wrap-up's mark says it did, in the past tense.
_MARK_DID = {"left": "looked at it", "card": "asked for a card",
             "word": "asked for your word on an edit"}


def _wrap_up_did(before: dict, after: dict) -> tuple[list[str], list[list[str]], bool]:
    """What the wrap-up did on an entry, read off the entry as it left it
    (`after`) against the entry without what it wrote (`before`): (what it
    did, each in a few words; what it wrote, the strike's reason, its mark's
    text or its note, each as lines; whether it names a commit)."""
    did: list[str] = []
    words: list[list[str]] = []
    committed = False
    strike = after.get("strike")
    if strike and strike != before.get("strike"):
        reason = strike.get("reason") or ""
        if reason.startswith("folded into"):
            did.append("folded it")
        elif strike.get("commit"):
            did.append(f"fixed it in `{strike['commit']}`")
            committed = True
        else:
            did.append("struck it")
        if reason:
            words.append([reason])
    mark = after.get("wrap_up")
    marked = bool(mark) and mark != before.get("wrap_up")
    if marked:
        did.append(_MARK_DID.get(mark.get("outcome"), _MARK_DID["left"]))
        if mark.get("text"):
            words.append(list(mark["text"]))
    held = before.get("notes") or []
    for note in (n for n in after.get("notes") or [] if n not in held):
        if note.get("relabel"):
            did.append(f"relabelled it ({_changes_text(note['relabel'])})")
        elif not note.get("history") and note.get("text"):
            did.append(f"cleared it for the {note['clears']}" if note.get("clears")
                       else f"left it unsettled for the {note['unsettled']}"
                       if note.get("unsettled") else "added a note")
            words.append(list(note["text"]))
        elif note.get("history") == "amend" and "amended it" not in did:
            did.append("amended it")
    if after.get("restated") and after.get("restated") != before.get("restated"):
        did.append("restated it")
    if not marked and after.get("proposal") \
            and after.get("proposal") != before.get("proposal"):
        did.append("gave it a proposal")
    return did, words, committed


def wrap_up_dropped(slice_dir: Path | str, ids: list[str], left: dict, reason: str,
                    branch: str | None = None, date: str | None = None) -> list[str]:
    """Note on each entry in `ids` — those the wrap-up was given — and on
    every other entry it changed, since it reconciles the whole report, that
    it was left out of the landing: what it did there, read off `left`, the
    store as it left it, against the store now, taken back to where it
    stood before it; why it was left out (`reason`); and, where it fixed
    the entry in a commit, that the commit stays on `branch`, unmerged. An
    entry it left `unsettled` stays so: what it read is about the slice's
    commits, which stand, and not about its own. For the same reason what has
    an entry owed stays on it (take_back.py), and the text says so; one of its
    own that is owed stands without what had settled it. What it
    had `cleared` an entry for is on the note too, and clears nothing: that
    may rest on its own commits, which the hold looks at (owed.py).
    The run loop's, after it takes the store back. The note is a history
    note (`DROPPED`), so it is nobody's finding, and the document's section
    opens with it in place of the lead that says no wrap-up reached the
    entry (`_ask_lead`). Returns the ids noted; one missing from either
    store is passed over."""
    reason = _collapse(reason).rstrip()
    if reason and not reason.endswith((".", "!", "?")):
        reason += "."
    reason = reason or "an unknown failure."
    after = {e.get("id"): e for e in (left.get("entries") or []) if isinstance(e, dict)}
    day = _date(date)
    noted: list[str] = []
    with _writing(slice_dir) as store:
        by_id = {e["id"]: e for e in store["entries"]}
        for eid in dict.fromkeys([*ids, *by_id]):
            entry = by_id.get(eid)
            if entry is None or eid not in after:
                continue
            its_own = _WRAP_UP_BY_RE.match(entry.get("by") or "")
            stay = [note for note in entry["notes"]
                    if _WRAP_UP_BY_RE.match(note["by"]) and not its_own]
            did, words, committed = _wrap_up_did(
                {**entry, "notes": [n for n in entry["notes"] if n not in stay]},
                after[eid])
            if not did and eid not in ids:
                continue
            if did:
                kept = ("What it committed stays on "
                        f"`{branch}`, unmerged, and the entry" if committed and branch
                        else "The entry")
                but = (", but for what has it owed before the slice goes out: that is about "
                       "the slice's own commits, which stand" if stay else "")
                stands = ("stands without that" if its_own else
                          f"is back as it stood before the wrap-up{but}")
                text = [f"The wrap-up {'entered' if its_own else 'reached'} this entry "
                        f"and {_join(did)}, and was left out of the landing: {reason} "
                        f"{kept} {stands}."]
                for lines in words:
                    text += ["", f"In its words: {lines[0]}", *lines[1:]]
            else:
                text = ["The wrap-up left no mark on this entry before it was left out "
                        f"of the landing: {reason}"]
            unsettled = next((before for before in CLEARABLE
                              if standing_unsettled(after[eid], before)), None)
            cleared = [before for before in CLEARABLE
                       if (note := standing_clear(after[eid], before))
                       and _WRAP_UP_BY_RE.match(note["by"])]
            entry["notes"].append({"by": "the run loop", "date": day, "text": text,
                                   "history": DROPPED, "reached": bool(did),
                                   **({"unsettled": unsettled} if unsettled else {}),
                                   **({"cleared": cleared} if cleared else {})})
            noted.append(eid)
    return noted


# -- the continuation: the answers read back, executed, the report closed ------

def _ruled(entry: dict) -> bool:
    """Whether the entry holds a ruling: the answer lines read back from the
    document, or the words a report before 0.10 recorded."""
    ruling = entry.get("ruling") or {}
    return bool(ruling.get("answer_lines") or ruling.get("words"))


def _pending(entry: dict) -> bool:
    """A ruling nobody has carried out yet: the entry is live and holds one."""
    return not entry.get("strike") and _ruled(entry) and not entry["ruling"].get("did")


def _answered_by(lines: dict) -> str:
    """Who the answer lines say answered: a handle, or Pilot, whose `by` is
    `agent` or absent."""
    by = lines.get("by", asks_checks.AGENT)
    return PILOT if by == asks_checks.AGENT else by


def _striker(entry: dict) -> str:
    """Who a strike on a ruling is signed by: the operator's ruling, or
    Pilot's where Pilot chose the answer. Where the entry is marked fix now on
    an answer in a later asks document (`fix-now --word`), that one is what the
    fix is made on, and says whose it is."""
    lines = ((entry.get("fix_now") or {}).get("word")
             or (entry.get("ruling") or {}).get("answer_lines") or {})
    return PILOT_RULED_BY if lines and _answered_by(lines) == PILOT else RULED_BY


def _absorb(store: dict, blocks: dict[str, dict], day: str) -> list[str]:
    """The answer lines of each block into the entry of its id: the ruling's
    `answer_lines`. `deferred` closes the entry as Pilot's (struck, its `to`
    named); an action's `done` is what was done on it, which strikes it.
    A block with no answer lines — never answered, or Undone — drops a
    ruling nobody carried out. Returns a line per block."""
    by_id = {e["id"]: e for e in store["entries"]}
    unknown = [bid for bid in blocks if bid not in by_id]
    if unknown:
        raise ReportError(f"close-out.md holds block{'s' if len(unknown) > 1 else ''} "
                          f"{', '.join(unknown)}, which no entry of the store is: it is "
                          "not this store's document")
    out = []
    for bid, block in blocks.items():
        entry, lines = by_id[bid], block["lines"]
        ruling = entry.get("ruling") or {}
        if not lines:
            if _pending(entry):
                entry["ruling"] = None
            out.append(f"{bid}  open")
            continue
        if ruling.get("answer_lines") != lines:
            entry["ruling"] = ruling = {"answer_lines": lines, "did": ruling.get("did"),
                                        "date": day}
        who = _answered_by(lines)
        if not entry.get("strike"):
            if lines.get("answer") == asks_checks.DEFERRED:
                _strike(entry, f"deferred to {lines.get('to')} by {who}", PILOT, None, day)
            elif "done" in lines:
                ruling["did"] = _collapse(lines.get("note")) or f"done {lines['done']}"
                _strike(entry, f"done by {who}: {ruling['did']}", _striker(entry), None, day)
        out.append(f"{bid}  {asks.state({'answer_lines': lines})}")
    return out


def absorb_report(slice_dir: Path | str, date: str | None = None) -> list[str]:
    """Read close-out.md, as Pilot wrote it back, into the store: every
    block's answer lines into its entry's ruling (`_absorb`). Refused,
    nothing written, on a document Pilot's reader would refuse or one whose
    blocks are no entries of the store. Returns a line per block, its id and
    state."""
    day = _date(date)
    path = report_path(slice_dir)
    with _writing(slice_dir) as store:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as e:
            raise ReportError(f"{path} cannot be read: {e}") from None
        try:
            blocks = asks_document.read_back(text)
        except asks_checks.AskError as e:
            raise ReportError(f"{path} cannot be read back: {e}") from None
        if not blocks:
            raise ReportError(f"{path} holds no block: there is nothing to read back")
        return _absorb(store, blocks, day)


# How long each git command of `rule --commit`'s check may take before the
# commit is refused.
GIT_CHECK_TIMEOUT = 30


def _git_check(repo: Path | str, *args: str) -> subprocess.CompletedProcess:
    """One git command of `rule --commit`'s check, run in `repo`; one that
    cannot run or does not answer in time is a ReportError."""
    cmd = ["git", "-C", str(repo), *args]
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=GIT_CHECK_TIMEOUT,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        raise ReportError(f"`{shlex.join(cmd)}` did not answer within "
                          f"{GIT_CHECK_TIMEOUT}s — no commit was recorded") from None
    except OSError as e:
        raise ReportError(f"`{shlex.join(cmd)}` cannot run: {e} — no commit was "
                          "recorded") from None


def _commit_on_upstream(repo: Path | str, commit: str) -> None:
    """Refuse `commit` unless it is a commit of `repo` that the upstream of
    the branch checked out there holds. The upstream is read from its
    remote-tracking ref, which a push updates, so nothing is fetched. A hash
    taken before its push is rewritten by the `git pull --rebase` that
    precedes the push, and names a commit that never reaches the remote."""
    found = _git_check(repo, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    if found.returncode != 0 or not found.stdout.strip():
        why = _collapse(found.stderr)
        raise ReportError(f"{commit} is no commit in {repo}" + (f": {why}" if why else ""))
    sha = found.stdout.strip()
    upstream = _git_check(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0 or not upstream.stdout.strip():
        head = _git_check(repo, "rev-parse", "--abbrev-ref", "HEAD")
        branch = (head.stdout.strip() if head.returncode == 0 else "") or "HEAD"
        why = _collapse(upstream.stderr)
        raise ReportError(f"{commit} is not on an upstream: {branch} in {repo} has none"
                          + (f" — git: {why}" if why else ""))
    up = upstream.stdout.strip()
    held = _git_check(repo, "merge-base", "--is-ancestor", sha, "@{u}")
    if held.returncode == 1:
        raise ReportError(f"{commit} is not on {up} in {repo}: push it first — git pull "
                          "--rebase, then git push — and record the hash it has there")
    if held.returncode != 0:
        raise ReportError(f"{commit} cannot be checked against {up} in {repo}: "
                          + (_collapse(held.stderr) or f"git exited {held.returncode}"))


def rule_entry(slice_dir: Path | str, eid: str, did: str,
               commit: str | None = None, date: str | None = None,
               repo: Path | str | None = None) -> str:
    """Record what the continuation did on an entry's ruling — "carded as
    P-12", "folded into slice 031", "closed" — which strikes the entry. The
    ruling is the answer lines `absorb` read back, or `fix-now --word` took
    from a later document; an entry without one has nothing to act on.
    Returns the ruling as the record shows it.

    A commit is recorded only once the upstream of the branch checked out in
    `repo` — the repository holding the slice folder when it is None — holds
    it: a hash taken before the push names a commit the push's `git pull
    --rebase` rewrites, which never reaches the remote. Any other commit is
    refused, whether or not the repo's push is held, and nothing is written;
    without a commit, no git runs.

    An entry whose ruling records what was done already has it replaced
    (`_rerule`): a ruling reversed, or carried out again."""
    did = _collapse(did)
    if not did:
        raise ReportError("--did is empty")
    commit = _collapse(commit) or None
    day = _date(date)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        if not _ruled(entry):
            raise ReportError(f"{entry['id']} holds no ruling to act on: `absorb` reads "
                              "the answers of close-out.md back first")
        if entry["ruling"].get("did"):
            _rerule(entry, did, commit, day, slice_dir if repo is None else repo)
            return f"{entry['id']}: {_ruling_text(entry)}"
        struck = entry.get("strike")
        if commit and not (struck and struck.get("commit")):
            _commit_on_upstream(slice_dir if repo is None else repo, commit)
        entry["ruling"]["did"] = did
        if not struck:
            _strike(entry, did, _striker(entry), commit, day)
        elif commit and not struck.get("commit"):
            struck["commit"] = commit
        return f"{entry['id']}: {_ruling_text(entry)}"


def _rerule(entry: dict, did: str, commit: str | None, day: str,
            repo: Path | str) -> None:
    """A second `rule` on an entry: `did` replaces what the ruling says was
    done, the earlier words kept as a history note. The strike the rule or
    the read-back wrote — its reason the earlier words, or `done by <who>:`
    and them — takes the new words and today's date; any other strike's
    reason stays. A commit given is checked, unless the strike holds it
    already, and replaces the strike's; none given leaves it. The same
    words and no other commit change nothing, and are refused."""
    ruling = entry["ruling"]
    old = ruling["did"]
    struck = entry.get("strike")
    held = (struck or {}).get("commit")
    new_commit = commit is not None and commit != held
    if did == old and not new_commit:
        raise ReportError(f"rule changes nothing on {entry['id']}: it records that done "
                          f"already — {old}" + (f" ({held})" if held and held not in old
                                                else ""))
    if new_commit:
        _commit_on_upstream(repo, commit)
    was = old
    if new_commit:
        was += (f" ({held})" if held not in old else "") if held else ", no commit"
    entry["notes"].append({"by": _striker(entry), "date": day,
                           "text": [f"what was done replaced — was: {was}"],
                           "history": "ruling"})
    ruling["did"] = did
    if not struck:
        _strike(entry, did, _striker(entry), commit, day)
        return
    reason = struck.get("reason") or ""
    if reason == old or (reason.startswith("done by ") and reason.endswith(f": {old}")):
        struck["reason"] = reason.removesuffix(old) + did
        struck["date"] = day
    if new_commit:
        struck["commit"] = commit


# -- the fixes pass: a `fix now` the operator ruled, made by the wrap-up -------
#
# The continuation marks the rulings that are a `fix now` (`fix-now`: which
# ones are is judgment — an Agree to a proposal that opens `fix now:`, or the
# operator's own words asking for the fix); `run_loop.py fixes` takes what is
# marked and not carried out (`fixes_worklist`), has the wrap-up make it on a
# branch of its own, gates it and lands it, and records each entry: a fix that
# landed through `rule` (`fixes_landed`), one that did not as a card request
# (the wrap-up's own, or `fixes_card`) for the continuation to file.

# Who signs what the run loop writes into the store.
RUN_LOOP = "the run loop"
# The history notes of the pass: a mark replaced, a strike the wrap-up wrote
# in the pass and the driver took back, and the note that the left-out
# wrap-up's work came back with its landing (which makes the note that it
# was left out, DROPPED, history).
FIX_NOW_HISTORY = "fix-now"
LANDED = "wrap-up-landed"
# The route of the run loop's ask to land a left-out wrap-up's branches: the
# left-out event the driver enters, given that proposal (`left_out`).
LANDING_ROUTE = ("operator:landing",
                 "to you — the wrap-up's branches, left out of the landing, land "
                 "on your word")
# The driver's card request on an entry the pass did not land (`fixes_card`):
# the line its section opens with, and the proposal Agree files it on.
FIXES_CARD_LINE = "The fix this entry was ruled for did not land in the fixes pass: {reason}"
FIXES_CARD_PROPOSAL = ("Card it, as this section says: the fix you agreed to did not "
                       "land in the fixes pass.")


def _fix_now_text(mark: dict) -> str:
    said = f"marked by {mark.get('by')}, {mark.get('date')}"
    if mark.get("standing"):
        said += (" — on the operator's standing word, as Pilot's note says: "
                 f"\"{mark['standing']}\"")
    word = mark.get("word")
    if word:
        whose = PILOT if _answered_by(word) == PILOT else "the operator"
        said += (f" — on {whose}'s answer to {word.get('ask')}: "
                 f"{_collapse(word.get('answer'))}, by {word.get('by')}")
    if mark.get("change"):
        said += f" — the ruled change: {mark['change']}"
    return said


# The form `fix-now --word` takes: an asks document of the slice, the one
# Pilot wrote back, and the block in it that holds the operator's answer.
WORD_REF = "asks/<n>-<slug>.md#<block>"


def _word_answer(slice_dir: Path | str, ref: str, own: bool) -> tuple[dict, dict]:
    """The mark `fix-now --word` records — `{ask, answer, by, at}`, `ask`
    the reference as `asks/<file>.md#<block>` — and all the answer lines it
    is taken from, read from the block of a later asks document under the
    slice folder that the reference names. ReportError where the reference
    is no block of a document in the slice's asks/, the document cannot be
    read or read back, the block is not in it or holds no answer, or, given
    `own`, the answer is Pilot's: a `by` that is `agent` or absent is no
    person's handle, and the edit is one for the operator's own word."""
    path, hashed, bid = ref.rpartition("#") if "#" in ref else (ref, "", "")
    bid = bid.strip()
    if not hashed or not bid or not path:
        raise ReportError(f"--word {ref} names no block: it is {WORD_REF}, the block's id "
                          "after the #")
    if not path.endswith(".md"):
        raise ReportError(f"--word {ref} names no asks document: the answer is read from "
                          f"the .md Pilot wrote back, {WORD_REF}")
    folder = (Path(slice_dir) / "asks").resolve()
    doc = (Path(slice_dir) / path).resolve()
    if doc.parent != folder:
        raise ReportError(f"--word {ref} is not in the slice's asks/ folder: it is "
                          f"{WORD_REF}, relative to the slice folder")
    ask = f"asks/{doc.name}#{bid}"
    try:
        text = doc.read_text(encoding="utf-8")
    except OSError as e:
        raise ReportError(f"{ask}: the document cannot be read: {e}") from None
    try:
        blocks = asks_document.read_back(text)
    except asks_checks.AskError as e:
        raise ReportError(f"{ask}: the document cannot be read back: {e}") from None
    if bid not in blocks:
        held = ", ".join(blocks) or "none"
        raise ReportError(f"{ask}: the document holds no block {bid} (it holds {held})")
    lines = blocks[bid]["lines"]
    if not lines.get("answer"):
        raise ReportError(f"{ask} holds no answer: the operator has not answered it")
    if own and _answered_by(lines) == PILOT:
        by = f"by: {lines['by']}" if "by" in lines else "no `by`"
        raise ReportError(f"{ask} is answered with {by}, which is Pilot's answer, and the "
                          "entry asks for the operator's word: --word takes their own there, "
                          "a `by` that is a person's handle")
    word = {"ask": ask, "answer": lines["answer"], "by": lines.get("by", asks_checks.AGENT)}
    if lines.get("at"):
        word["at"] = lines["at"]
    return word, lines


def fix_now_entry(slice_dir: Path | str, eid: str, by: str, change: str | None = None,
                  date: str | None = None, standing: str | None = None,
                  word: str | None = None) -> str:
    """Mark a ruled entry as one the fixes pass makes: `fix_now: {by, date,
    change}` on it, `change` the ruled change in the ruling's words where
    the proposal alone does not say it. Refused, nothing written, on an
    entry with no ruling where no `word` gives it one, one struck, one whose
    ruling is carried out already (`did`), and on an entry the wrap-up
    brought for the operator's word (`propose --word`) whose ruling Pilot
    chose: an edit a rule of the project reserves for the operator is made
    on their own word alone.

    Two ways make that edit. `standing` takes Pilot's ruling of such a
    request where Pilot's note says it stands on the operator's standing
    word: the words, quoted from the note, are recorded as the mark's
    `standing`; refused where the ruling has no note, the words are not in
    it, or the ruling is no Pilot ruling of a word request. `word` takes the
    answer from a later asks document under the slice folder, WORD_REF, on
    any live entry: recorded as the mark's `word` (`_word_answer`), and a
    strike on the entry is then signed as the ruling of whoever gave it
    (`_striker`). Pilot's answer counts there as it does in the close-out's
    own document, but on a request for the operator's word. The two are not
    given together.

    An entry that holds no ruling — one the fixes pass entered, which only
    its second document put to the operator — takes the answer `word` names
    as its ruling, in the shape `_absorb` gives one. An answer `_absorb`
    would close the entry on, `deferred` or a `done`, rules no fix and is
    refused.

    A second mark replaces the first, kept as a history note. Returns the
    mark as `show` gives it."""
    who = _collapse(by)
    if not who:
        raise ReportError("fix-now needs --by: who marks the ruling")
    said = _collapse(change) or None
    day = _date(date)
    if standing is not None and word is not None:
        raise ReportError("fix-now takes --standing or --word, not both: Pilot's ruling on "
                          "the operator's standing word, or the operator's own answer")
    quoted = _collapse(standing) if standing is not None else None
    if standing is not None and not quoted:
        raise ReportError("--standing is empty: it quotes the words of Pilot's note that "
                          "cite the operator's standing word")
    if word is not None and not _collapse(word):
        raise ReportError(f"--word is empty: it names the block of the operator's answer, "
                          f"{WORD_REF}")
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        eid = entry["id"]
        ruling = entry.get("ruling") or {}
        if ruling.get("did"):
            raise ReportError(f"{eid}'s ruling is carried out already: {ruling['did']}")
        if entry.get("strike"):
            raise ReportError(f"{eid} is struck — a struck entry is settled")
        if not _ruled(entry) and word is None:
            raise ReportError(f"{eid} holds no ruling: only a ruling makes a fix now, and "
                              "`absorb` reads the answers of close-out.md back first. An "
                              "entry the operator answered in a later document is marked "
                              f"with --word {WORD_REF}")
        lines = ruling.get("answer_lines") or {}
        pilots_word = bool((entry.get("wrap_up") or {}).get("outcome") == "word" and lines
                           and _answered_by(lines) == PILOT)
        answered, said_there = (_word_answer(
            slice_dir, _collapse(word),
            own=(entry.get("wrap_up") or {}).get("outcome") == "word")
                                if word is not None else (None, {}))
        if quoted is not None:
            if not pilots_word:
                raise ReportError(
                    f"--standing is for Pilot's ruling of a request for the operator's "
                    f"word, and {eid}'s ruling is not one: it would record a standing word "
                    "nobody needed, so mark it without --standing")
            note = _collapse(lines.get("note"))
            if not note:
                raise ReportError(
                    f"Pilot's ruling of {eid} has no note, so it cites no standing word of "
                    "the operator's: the standing word is quoted from Pilot's note, so put "
                    f"the edit to the operator and mark their answer with --word {WORD_REF}")
            if quoted not in note:
                raise ReportError(
                    f"the words of --standing are not in Pilot's note on {eid}: the "
                    "standing word is quoted from Pilot's note, as it is written there — "
                    f"{note}")
        elif pilots_word and answered is None:
            raise ReportError(
                f"{eid} asks for the operator's word on an edit a rule of the project "
                "reserves for them, and Pilot chose its ruling: that edit is made on the "
                "operator's own word alone. Where Pilot's note says it stands on the "
                "operator's standing word, quote that part of the note with --standing; "
                "else put the edit to the operator and mark their answer with --word "
                f"{WORD_REF}")
        if not _ruled(entry):
            if "done" in said_there or said_there["answer"] == asks_checks.DEFERRED:
                raise ReportError(f"{answered['ask']} is "
                                  f"{asks.state({'answer_lines': said_there})}, which "
                                  "rules no fix")
            entry["ruling"] = {"answer_lines": said_there, "did": None, "date": day}
        new = {"by": who, "date": day,
               **({"standing": quoted} if quoted else {}),
               **({"word": answered} if answered else {}),
               **({"change": said} if said else {})}
        old = entry.get("fix_now")
        if old and old != new:
            entry["notes"].append({"by": who, "date": day,
                                   "text": [f"fix now replaced — was: {_fix_now_text(old)}"],
                                   "history": FIX_NOW_HISTORY})
        entry["fix_now"] = new
        return f"{eid}: fix now, {_fix_now_text(new)}"


def _fix_waits(entry: dict) -> bool:
    """Marked `fix now`, live, its ruling not carried out, and not left out by a
    fixes pass, which made a card request of it: another pass begun before that
    card is filed would make the fix again and push it, past the answer that
    left it out. A new `fix-now` has it made all the same."""
    mark = entry.get("fix_now") or {}
    return (bool(mark) and not mark.get("carded") and not entry.get("strike")
            and _ruled(entry) and not entry["ruling"].get("did"))


def _fix_asked(entry: dict) -> str:
    """What the fixes pass is asked of a marked entry: the landing of a
    left-out wrap-up, which the driver makes, or the ruled change — the
    mark's words, else the proposal the ruling agreed to."""
    if entry.get("left_out"):
        return ("land — the wrap-up's branches, left out of its landing: the driver "
                "lands them, and they are not yours")
    change = (entry.get("fix_now") or {}).get("change")
    if change:
        return f"fix now — the ruled change: {change}"
    if entry.get("proposal"):
        return f"fix now — as the proposal the ruling agreed to says: {entry['proposal']}"
    return "fix now — as the ruling says"


def fixes_worklist(slice_dir: Path | str) -> list[tuple[dict, str]]:
    """(entry, what is asked) for every entry the fixes pass takes — marked
    `fix now`, live, its ruling not carried out — in order of arrival."""
    store = _read_store(slice_dir)
    return [(entry, _fix_asked(entry)) for entry in store["entries"]
            if _fix_waits(entry)]


def fixes_view(slice_dir: Path | str, landing: bool = True) -> str:
    """`worklist --fixes`: each entry the fixes pass takes, its id and what
    is asked, then its heading as the document showed it, its Consequence
    and its ruling. Without `landing`, a left-out wrap-up's landing — the
    driver's — is left out: the wrap-up's dispatch names it nowhere."""
    items = [(e, a) for e, a in fixes_worklist(slice_dir)
             if landing or not e.get("left_out")]
    if not items:
        return "nothing is ruled fix now"
    verb = "is" if len(items) == 1 else "are"
    out = [f"{_plural(len(items), 'entry', 'entries')} {verb} ruled fix now"]
    for entry, asked in items:
        told = entry.get("restated") or {}
        out.append(f"{entry['id']} · {asked}")
        out.append(f"    {told.get('headline') or _headline_with_grade(entry)}")
        consequence = told.get("consequence") or entry.get("consequence")
        out.append(f"    Consequence: {consequence}" if consequence
                   else "    (no Consequence line)")
        out.append(f"    Ruling: {_ruling_text(entry)}")
    return "\n".join(out)


def _take_back_strike(entry: dict, day: str) -> None:
    """A strike written on a marked entry since its ruling — by the wrap-up
    in the fixes pass, whose prompt says not to — taken off, kept as a
    history note: the driver records a fix once it has landed, with the
    commit as the upstream holds it."""
    old = entry.get("strike")
    if not old or (entry.get("ruling") or {}).get("did"):
        return
    entry["notes"].append({"by": RUN_LOOP, "date": day,
                           "text": ["strike taken back — the fixes pass records a fix "
                                    f"once it has landed; was: {_strike_tail(old)}"],
                           "history": "strike"})
    entry["strike"] = None


def fixes_landed(slice_dir: Path | str, eid: str, did: str, commit: str | None = None,
                 repo: Path | str | None = None, date: str | None = None) -> str:
    """The run loop's record of a fix the fixes pass landed: `rule` with
    `did` and the commit — refused unless the upstream of the branch
    checked out in `repo` holds it (`rule_entry`) — after any strike the
    wrap-up wrote on the entry in the pass is taken back. Returns the
    ruling as the record shows it."""
    day = _date(date)
    with _writing(slice_dir) as store:
        _take_back_strike(_find(store, eid), day)
    return rule_entry(slice_dir, eid, did, commit=commit, date=day, repo=repo)


def fixes_card(slice_dir: Path | str, eid: str, reason: str,
               date: str | None = None) -> None:
    """The run loop's card request on an entry the fixes pass did not land
    — no second document asks again: its section restated as the card — the
    heading it had, a line saying why the fix did not land (FIXES_CARD_LINE,
    with `reason`), then the body it had, its consequence and provenance
    kept whole — and the line Agree files it on, marked a card request. The
    card is an agreed section of a workflow document, filed verbatim at the
    length it has: until 0.10.148 it was cut to 200 words, and PilotApp slice
    059's cut took its entry's whole body. The ruling stays as it stands,
    without a `did`, for the continuation to file the card under the slice's
    ticket and record that. A strike the wrap-up wrote on it in the pass is
    taken back."""
    day = _date(date)
    said = _collapse(FIXES_CARD_LINE.format(reason=_collapse(reason).rstrip(".")
                                            or "an unknown failure")) + "."
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        _take_back_strike(entry, day)
        told = entry.get("restated") or {}
        new: dict = {"by": RUN_LOOP, "date": day,
                     "headline": told.get("headline") or entry["headline"],
                     "body": [said, "", *(told.get("body") or entry.get("body") or [])]}
        if not any(line.strip() for line in new["body"][2:]):
            new["body"] = [said]
        _kept_fields(new, told or None)
        if told and {k: v for k, v in told.items() if k not in ("by", "date")} \
                != {k: v for k, v in new.items() if k not in ("by", "date")}:
            entry["notes"].append(_restated_note(RUN_LOOP, day, told))
        entry["restated"] = new
        _set_proposal(entry, RUN_LOOP, day, FIXES_CARD_PROPOSAL)
        _mark(entry, "card", RUN_LOOP, day, [said])


def fix_carded(slice_dir: Path | str, eid: str, date: str | None = None) -> None:
    """The `fix now` mark of an entry that the fixes pass ends with a card for,
    the driver's or its session's own request: no other pass makes it before a
    new mark (`_fix_waits`)."""
    with _writing(slice_dir) as store:
        mark = _find(store, eid).get("fix_now")
        if mark:
            mark["carded"] = _date(date)


def set_left_out(slice_dir: Path | str, eid: str, record: dict) -> None:
    """Keep on the run loop's left-out event what a landing of the wrap-up's
    work needs (`left_out`): the branch of each repo it committed to, where
    each was cut and where it stood, and the spec repo's commits at which
    the store held what the wrap-up wrote, and what it held before it. An
    event that carries it, and a proposal, comes to the operator
    (LANDING_ROUTE)."""
    with _writing(slice_dir) as store:
        _find(store, eid)["left_out"] = copy.deepcopy(record)


def unasked(slice_dir: Path | str, known: list | None) -> list[dict]:
    """The live entries that came into the store after those of `known`, the
    ids it held as the fixes pass began, that the table does not close and
    nobody has ruled on: {id, headline} each. The document is answered by
    then, and `close` would strike them unread. One the operator's own word
    clears for the push (`standing_clear`, `operators_word`) is left out: the
    pass stopped on it, and they answered. None where `known` is None."""
    if known is None:
        return []
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)

    def went_on(entry: dict) -> bool:
        note = standing_clear(entry, "push")
        return note is not None and operators_word(note)

    return [{"id": entry["id"], "headline":
             (entry.get("restated") or {}).get("headline") or entry["headline"]}
            for entry in _read_store(slice_dir)["entries"]
            if entry["id"] not in known and not entry.get("strike")
            and not _ruled(entry) and not went_on(entry)
            and report_section(route(entry, touched, stages)[0])
            not in ("Closed", "Record")]


# What the wrap-up may have written on an entry, besides its notes and its
# strike, that a landing of its left-out work brings back — on an entry
# nobody has ruled on since; on one ruled since, the restatement alone.
_RESTORED = ("headline", "body", "consequence", "evidence", "author", "grade", "kind",
             "labels", "proposal", "proposal_by", "restated", "wrap_up", "options",
             "recommend", "check", "due")


def _remapped(commit: str | None, remap: dict[str, str]) -> str | None:
    """The commit a cherry-pick and the landing made of `commit` — a sha or
    its abbreviation of seven characters or more — or `commit` itself."""
    if not commit:
        return commit
    for old, new in remap.items():
        if len(commit) >= 7 and old.startswith(commit):
            return new
    return commit


def _of_any(strike: dict | None, commits: Collection[str]) -> bool:
    """Whether a strike names one of `commits`, as `_remapped` reads it."""
    commit = (strike or {}).get("commit") or ""
    return len(commit) >= 7 and any(sha.startswith(commit) for sha in commits)


def restore_wrap_up_writes(slice_dir: Path | str, before: dict, left: dict,
                           remap: dict[str, str], landed: str,
                           date: str | None = None,
                           dropped: Collection[str] = ()) -> list[str]:
    """Bring back what a left-out wrap-up wrote to the store, once its
    branches landed in the fixes pass: every entry `left` (the
    store as it left it) holds otherwise than `before` (the store without
    what it wrote, which holds what others wrote beside it). On an entry
    nobody has ruled on since, its restatement, labels,
    proposal, mark, amended fields and notes return, and its strike, its
    commit remapped to the commit the landing made of it (`remap`). The
    operator's rulings stand: nothing absorbed is overwritten, and an
    entry ruled since gets its restatement back — so a card filed from it
    is the wrap-up's text — and its notes, never a strike over its ruling;
    where the wrap-up had struck it, a note says so, with the commit. A
    field changed since the wrap-up is left as it stands. An entry the
    wrap-up appended comes back too, under a new id where its own is
    taken. A strike by one of its commits that did not land with the others
    (`dropped`) does not come back: a note says so. Each entry restored gets
    the history note LANDED, with `landed`, by which a second call for the same
    landing leaves it as it is. Returns the ids restored."""
    day = _date(date)
    was = {e.get("id"): e for e in before.get("entries") or [] if isinstance(e, dict)}
    restored: list[str] = []
    with _writing(slice_dir) as store:
        by_id = {e["id"]: e for e in store["entries"]}
        for after in left.get("entries") or []:
            if not isinstance(after, dict) or not after.get("id"):
                continue
            eid = after["id"]
            old = was.get(eid)
            back = (f"The wrap-up appended this entry ({eid}), and was left out of "
                    f"the landing; it is back now that {landed}." if old is None else
                    f"What the wrap-up wrote on this entry is back, now that {landed}.")
            there = next((e for e in store["entries"]
                          if (old is None or e["id"] == eid) and any(
                              n.get("history") == LANDED and n["text"][0] == back
                              for n in e.get("notes") or [])), None)
            if there is not None:       # a stop fell between this and its record
                restored.append(there["id"])
                continue
            if old is None:
                entry = copy.deepcopy(after)
                if eid in by_id:
                    entry["id"] = _next_id(store, eid[0])
                if _of_any(entry.get("strike"), dropped):
                    entry["strike"] = None
                elif entry.get("strike"):
                    entry["strike"]["commit"] = _remapped(entry["strike"].get("commit"),
                                                          remap)
                entry.setdefault("notes", []).append(
                    {"by": RUN_LOOP, "date": day, "history": LANDED, "text": [back]})
                store["entries"].append(entry)
                restored.append(entry["id"])
                continue
            cur = by_id.get(eid)
            if cur is None or after == old:
                continue
            ruled = _ruled(cur)
            for key in (("restated",) if ruled else _RESTORED):
                if after.get(key) != old.get(key) and cur.get(key) == old.get(key):
                    cur[key] = copy.deepcopy(after.get(key))
            prior, left_notes = old.get("notes") or [], after.get("notes") or []
            for i, (note, then) in enumerate(zip(prior, left_notes, strict=False)):
                if then.get("history") == "note" and note not in left_notes \
                        and cur["notes"][i:i + 1] == [note]:
                    # a note it replaced, a history note in its place
                    cur["notes"][i] = copy.deepcopy(then)
            cur["notes"] += [copy.deepcopy(note) for note in left_notes
                             if note not in prior and note not in cur["notes"]]
            text = [back]
            strike = after.get("strike")
            if strike and strike != old.get("strike") and _of_any(strike, dropped):
                text.append(f"It had struck the entry — {strike.get('reason')} "
                            f"(`{strike['commit']}`) — and that commit was taken out "
                            "by hand, so the entry stands.")
            elif strike and strike != old.get("strike"):
                commit = _remapped(strike.get("commit"), remap)
                if ruled or cur.get("strike"):
                    text.append(f"It had struck the entry — {strike.get('reason')}"
                                + (f" (`{commit}`)" if commit else "")
                                + " — and the ruling stands: no strike is written over "
                                  "it.")
                else:
                    cur["strike"] = {**copy.deepcopy(strike), "commit": commit}
            cur["notes"].append({"by": RUN_LOOP, "date": day, "text": text,
                                 "history": LANDED})
            restored.append(eid)
    return restored


# What became of each entry of a closed report, as the run records count
# it (`runner-state.md` § The run records has the mapping): a strike's
# reason that hands the entry on, a card named in what was done.
HANDED_ON = ("folded into", "deferred to")
_CARD_ID_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
_CARDED_RE = re.compile(r"\bcard(?:ed)?\b", re.IGNORECASE)


def entry_fate(entry: dict) -> str:
    """An entry's fate, one of `fixed`, `carded` and `closed`, the first
    that holds: carded where its strike hands it on — folded into another
    slice, deferred to Pilot's work; fixed where its strike names a commit,
    a change landed for it; carded where what was done on it, or its
    strike's reason, names a card id and the word card; else closed, with
    no change."""
    strike = entry.get("strike") or {}
    reason = strike.get("reason") or ""
    if reason.startswith(HANDED_ON):
        return "carded"
    if strike.get("commit"):
        return "fixed"
    did = (entry.get("ruling") or {}).get("did") or ""
    if any(_CARDED_RE.search(text) and _CARD_ID_RE.search(text)
           for text in (did, reason)):
        return "carded"
    return "closed"


def fates(store: dict) -> dict | None:
    """The report's entries by fate (`entry_fate`): `entries`, `fixed`,
    `carded` and `closed`, which add up to `entries`. None while an entry
    is live and the report is not closed: its fate is not told yet."""
    entries = [e for e in store.get("entries") or [] if isinstance(e, dict)]
    if not store.get("closed") and any(not e.get("strike") for e in entries):
        return None
    counts = {"entries": len(entries), "fixed": 0, "carded": 0, "closed": 0}
    for entry in entries:
        counts[entry_fate(entry)] += 1
    return counts


def _keep_fates(slice_dir: Path | str, store: dict) -> None:
    """The closed report's fates (`fates`) in the slice's slice.json in its
    run records, beside what the loops wrote there. Bookkeeping: a failure
    is a warning, and the close stands."""
    def warn(line: str) -> None:
        print(f"warning: {line}", file=sys.stderr)

    try:
        import run_loop

        counts = fates(store)
        folder = run_loop.run_records_dir(Path(slice_dir))
        if counts is None or folder is None:
            return
        run_loop.keep_slice_facts(run_loop.RunRecords(folder, warn), slice_dir,
                                  {"close_out": counts})
    except Exception as e:
        warn(f"the close-out's fates not kept in the run records ({type(e).__name__}: {e})")


def close_report(slice_dir: Path | str, by: str | None = None,
                 date: str | None = None) -> tuple[int, list[str]]:
    """Close the report once the continuation has carried out its answers:
    every entry still live is struck as closed with the report, but one that
    holds a ruling nobody carried out, which stays, and a report that keeps
    one is not closed. An entry the table closed keeps why in its reason —
    the route its labels took — since the strike puts it in the record, where
    no route is computed. Returns how many entries were closed, and the ids
    that stay."""
    day = _date(date)
    who = _collapse(by) or None
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    with _writing(slice_dir) as store:
        if store.get("closed"):
            raise ReportError(f"the report was closed on {store['closed']['date']}")
        n, stay = 0, []
        for entry in store["entries"]:
            if entry.get("strike"):
                continue
            if _pending(entry):
                stay.append(entry["id"])
                continue
            key, words = route(entry, touched, stages)
            reason = f"closed with the report, {day}"
            if key.startswith("closed:"):
                reason += f", as the table routed it: {words.removeprefix('closed — ')}"
            _strike(entry, reason, who, None, day)
            n += 1
        if not stay:
            store["closed"] = {"date": day, "by": who}
            closed = copy.deepcopy(store)
    if not stay:
        _keep_fates(slice_dir, closed)
    return n, stay


VERIFICATION_NAME = "verification.json"
SETTLE_VERDICTS = ("pass", "fail")
# A push hold's action, as plan_loop.py seeds it, lists the criteria owed
# after the push under this paragraph, one `- V01 — <description>` row each.
_HOLD_CRITERIA = "Criteria owed after that push"
_HOLD_ROW_RE = re.compile(r"^- (?P<vid>V\d+)\b")
# A rationale a settle replaces instead of following: Acceptance's
# one-sentence placeholder for what only the action proves, opening `Needs`
# ("Needs the display."). An inner sentence break, `;` or `:` makes it more
# than the placeholder, and it is kept.
_NEEDS_PLACEHOLDER_RE = re.compile(r"Needs\b[^.;:!?]*[.!?]?")


def _verification_doc(slice_dir: Path | str) -> tuple[Path, str, dict]:
    """verification.json's path, its text and its data — refused when it is
    missing, unreadable, or not an object with an `items` list."""
    path = Path(slice_dir) / VERIFICATION_NAME
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ReportError(f"{path} does not exist — no criterion to settle") from None
    except OSError as e:
        raise ReportError(f"{path} is unreadable: {e}") from None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ReportError(f"{path} is not valid JSON: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ReportError(f"{path} is not an object with an `items` list")
    return path, raw, data


def _dump_like(raw: str, data) -> str:
    """`data` as JSON written the way `raw`, the file it replaces, is: the
    first of ensure_ascii off or on × indent 2 or 4 whose dump of `raw`'s
    own data gives `raw` back byte for byte, its trailing newline or none
    kept; when none does, the one whose dump differs from it in the fewest
    lines. The slices' verification.json files are written both ways — one
    holds `\\u2014` escapes, another a literal `—` — so no one setting is
    safe: a round-trip under the wrong one rewrites every line that holds
    an escape, and a one-item change becomes a diff of the whole file."""
    original = json.loads(raw)
    newline = "\n" if raw.endswith("\n") else ""
    old = raw.splitlines()

    def dump(obj, ensure_ascii: bool, indent: int) -> str:
        return json.dumps(obj, indent=indent, ensure_ascii=ensure_ascii) + newline

    def lines_changed(fmt: tuple[bool, int]) -> int:
        matcher = difflib.SequenceMatcher(None, old, dump(original, *fmt).splitlines(),
                                          autojunk=False)
        return sum(max(i2 - i1, j2 - j1)
                   for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal")

    formats = [(ensure_ascii, indent) for ensure_ascii in (False, True) for indent in (2, 4)]
    fmt = next((f for f in formats if dump(original, *f) == raw), None)
    if fmt is None:
        fmt = min(formats, key=lines_changed)
    return dump(data, *fmt)


def action_criteria(entry: dict) -> list[str]:
    """The criteria an action settles once it is done: its `settles` field.
    An entry without the field, seeded before 0.10.178, is read by its
    words: the criterion its `Settle <Vnn> after …` headline names, else the
    rows of a push hold's body (`_hold_criteria`). None for any other."""
    if "settles" in entry:
        return list(entry["settles"])
    m = _OWED_HEADLINE_RE.match(entry.get("headline") or "")
    return [m.group("vid")] if m else list(dict.fromkeys(_hold_criteria(entry)))


def _hold_criteria(entry: dict) -> list[str]:
    """The criteria a push hold's action lists as owed after the push: the
    `- V01 — …` rows under its `Criteria owed after that push` paragraph,
    up to the first other line after them; none for any other entry. For an
    entry without `settles` (`action_criteria`)."""
    vids: list[str] = []
    under = False
    for line in entry.get("body") or []:
        if not under:
            under = line.startswith(_HOLD_CRITERIA)
            continue
        m = _HOLD_ROW_RE.match(line)
        if m:
            vids.append(m.group("vid"))
        elif line.strip() and vids:
            break
    return vids


def _settled_reason(listed: list[str], verdicts: dict) -> str:
    """The reason a settle strikes an action with: `settled V17 pass in
    verification.json`, every criterion it settles with its verdict."""
    settled = ", ".join(f"{v} {verdicts.get(v)}" for v in listed)
    return f"settled {settled} in {VERIFICATION_NAME}"


def _settled_rationale(held, verdict: str, after: str, day: str,
                       again: bool = False) -> str:
    """The rationale a settle without `--rationale` leaves: `Settled
    <verdict> after <owed_after>, <date>.` after the rationale `held`, one
    space between, a `.` closing a held one that ends in no `.`, `!` or `?`;
    the sentence alone where `held` is empty, not a string, or a `Needs …`
    placeholder (`_NEEDS_PLACEHOLDER_RE`). `again`, a settle of a criterion
    settled already, first takes off the Settled sentence an earlier settle
    left at the end of `held`, so a reversal replaces it and a second is
    never stacked."""
    collapsed = _collapse(after)
    sentence = f"Settled {verdict} after {collapsed}, {day}."
    text = held.strip() if isinstance(held, str) else ""
    if again:
        earlier = re.search(rf"(?:^|\s)Settled (?:{'|'.join(SETTLE_VERDICTS)}) after "
                            rf"{re.escape(collapsed)}, \d{{4}}-\d{{2}}-\d{{2}}\.\Z", text)
        if earlier:
            text = text[:earlier.start()].rstrip()
    if not text or _NEEDS_PLACEHOLDER_RE.fullmatch(text):
        return sentence
    if not text.endswith((".", "!", "?")):
        text += "."
    return f"{text} {sentence}"


def _by_settle(strike: dict) -> bool:
    """Whether a settle wrote this strike: `settled … in verification.json`."""
    reason = strike.get("reason") or ""
    return reason.startswith("settled ") and reason.endswith(f" in {VERIFICATION_NAME}")


def _resettled_note(vid: str, prior: dict, by: str | None, day: str,
                    strike: dict | None) -> dict:
    """The history note a settle of `vid` again leaves on an action that
    answered it: the verdict and the rationale it replaced and, where it
    rewrote the action's strike, the strike that was."""
    text = [f"{vid} settled again — was: {prior['verdict']}"]
    if prior.get("rationale"):
        text += ["", f"Its rationale was: {prior['rationale']}"]
    if strike is not None:
        text += ["", f"Strike replaced — was: {_strike_tail(strike)}"]
    return {"by": _collapse(by) or "settle", "date": day, "text": text,
            "history": "settled"}


def _settle_entries(store: dict, vid: str, verdicts: dict, by: str | None,
                    day: str, prior: dict | None = None) -> list[str]:
    """The live actions a settle of `vid` answers, each one that settles it
    (`action_criteria`): struck once every criterion it settles is `pass` or
    `fail` in `verdicts` (verification.json as the settle leaves it), and
    given a note naming what is still owed until then. With `prior` — the
    verdict and rationale a settle of `vid` again replaces — a struck action
    that answers `vid` takes a history note of them too: a strike a settle
    wrote is written again from `verdicts`, the note keeping the one it
    replaces; any other strike stays. Returns one line per entry changed."""
    done: list[str] = []
    for entry in store["entries"]:
        listed = action_criteria(entry)
        if vid not in listed:
            continue
        struck = entry.get("strike")
        if struck:
            if prior is None:
                continue
            rewrite = _by_settle(struck)
            note = _resettled_note(vid, prior, by, day, struck if rewrite else None)
            entry["notes"].append(note)
            if rewrite:
                entry["strike"] = _strike_record(_settled_reason(listed, verdicts), by,
                                                 struck.get("commit"), day)
                done.append(_struck_heading(entry))
            else:
                done.append(f"{entry['id']} noted: {_note_text(note)}")
            continue
        owed = [v for v in listed if verdicts.get(v) not in SETTLE_VERDICTS]
        if not owed:
            _strike(entry, _settled_reason(listed, verdicts), by, None, day)
            done.append(_struck_heading(entry))
            continue
        note = {"by": _collapse(by) or "settle", "date": day,
                "text": _lines(f"{vid} settled {verdicts[vid]} in {VERIFICATION_NAME}; "
                               f"{', '.join(owed)} still owed.")}
        entry["notes"].append(note)
        done.append(f"{entry['id']} noted: {_note_text(note)}")
    return done


def settle_criterion(slice_dir: Path | str, vid: str, verdict: str,
                     evidence: list[str], rationale: str | None = None,
                     by: str | None = None) -> list[str]:
    """Settle a criterion owed after an operator's action, once it has
    happened: its verdict, rationale and evidence into verification.json —
    `owed_after` kept, the record that it was proven after the run, the
    evidence added after Acceptance's, a sentence naming the action and
    the date put after the rationale Acceptance wrote, in place of an
    empty one or a `Needs …` placeholder (`_settled_rationale`), a
    `rationale` given replacing the whole — and the actions that waited on
    it struck or noted (`_settle_entries`). Refused, nothing written, on a
    criterion without `owed_after` or with a verdict other than `owed`,
    none, or one a settle writes (`pass`, `fail`). verification.json is
    written after the store, so a store write refused leaves both as they
    were; a slice without a store has nothing to strike and gets
    verification.json alone. An action the read-back struck as done already
    stays as it is.

    A criterion settled already is settled again — a ruling reversed, on a
    closed report too: the verdict replaced, the Settled sentence an
    earlier settle wrote replaced rather than a second added after it, the
    evidence not held yet added after what it holds, and every action that
    answers it, struck or live, given the earlier verdict as a history note,
    the strike a settle wrote written again (`_settle_entries`). A settle again
    whose verdict, rationale and evidence the criterion holds already
    changes nothing, and is refused. Returns one line per thing done."""
    vid = vid.strip()
    if verdict not in SETTLE_VERDICTS:
        raise ReportError(f"unknown verdict {verdict!r}; one of " + ", ".join(SETTLE_VERDICTS))
    evidence = [e.strip() for e in evidence]
    if not evidence or not all(evidence):
        raise ReportError("settle needs --evidence: the operator's words, or what was "
                          "observed once the action had happened")
    if rationale is not None and not rationale.strip():
        raise ReportError("--rationale is empty")
    day = _date(None)
    with _locked(slice_dir):
        path, raw, data = _verification_doc(slice_dir)
        item = next((i for i in data["items"]
                     if isinstance(i, dict) and i.get("id") == vid), None)
        if item is None:
            raise ReportError(f"no criterion {vid} in {path}")
        after = item.get("owed_after")
        if not isinstance(after, str) or not after.strip():
            raise ReportError(f"{vid} has no owed_after — settle takes a criterion owed "
                              "after an operator's action; acceptance settles the rest")
        held = item.get("verdict")
        again = held in SETTLE_VERDICTS
        if held not in (None, "owed") and not again:
            raise ReportError(f"{vid}'s verdict is {held!r} already — settle takes a "
                              "criterion still owed (verdict owed, or none), or one it "
                              f"settled ({' or '.join(SETTLE_VERDICTS)})")
        kept = item.get("evidence")
        if isinstance(kept, str):
            kept = [kept] if kept.strip() else []
        elif not isinstance(kept, list):
            kept = [kept] if kept else []
        new_rationale = (rationale.strip() if rationale is not None
                         else _settled_rationale(item.get("rationale"), verdict, after, day,
                                                 again=again))
        added = [e for e in dict.fromkeys(evidence) if e not in kept] if again else evidence
        prior = {"verdict": held, "rationale": item.get("rationale")} if again else None
        if again and verdict == held and new_rationale == item.get("rationale") \
                and not added:
            raise ReportError(f"settle changes nothing on {vid}: it is {held} already, "
                              "with that rationale and every --evidence given")
        item["verdict"] = verdict
        item["rationale"] = new_rationale
        item["evidence"] = [*kept, *added]
        text = _dump_like(raw, data)
        verdicts = {i.get("id"): i.get("verdict") for i in data["items"]
                    if isinstance(i, dict)}
        done = [f"{vid} settled {verdict} in {VERIFICATION_NAME}"
                + (f", replacing {held}" if again else "")]
        if store_path(slice_dir).exists():
            with _writing(slice_dir) as store:
                done += _settle_entries(store, vid, verdicts, by, day, prior)
        _write_atomic(path, text)
    return done


# -- labels: the checks of `append` and `relabel` -----------------------------

# A phase heading as the run loop's parser reads one (run_loop.PHASE_RE;
# run_loop imports this file, so it is not imported from there).
PHASE_RE = re.compile(r"^###\s+P([A-Za-z0-9]+)\s+—\s+(.+?)\s*$")
# The heading of plan.md's `## Requirements / rulings` section as the plan
# loop reads it (plan_loop.RULINGS_HEADING_RE; plan_loop imports run_loop,
# which imports this file, so it is not imported from there). The
# plan-preparer seeds it.
RULINGS_HEADING_RE = re.compile(r"^## +requirements\b", re.I)
# The file a slice's plan loop folds into that section before every writer
# pass (plan_loop.INCOMING_RULINGS).
INCOMING_RULINGS = "incoming_rulings.md"


def _rulings_heading(plan: str) -> bool:
    """Whether `plan` holds the rulings section's heading outside a fenced
    block — a fence opened and closed as plan_loop.unfenced reads one."""
    fence: str | None = None
    for line in plan.splitlines():
        m = _FENCE_LINE_RE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
            elif RULINGS_HEADING_RE.match(line):
                return True
        elif (m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
              and line.strip() == m.group(1)):
            fence = None
    return False


def _stage(folder: Path) -> str:
    """`planned` for a slice folder that holds a state.json, or a plan.md
    with a phase heading — its run reads the plan, never slice.md again;
    `planning` for one whose plan.md has no phase heading but holds the
    rulings heading outside a fence — its preparer seeded it and read
    slice.md, and its plan loop folds incoming_rulings.md into that section
    before every writer pass; `unplanned` otherwise, a slice.md alone among
    them. An unreadable plan.md has no phases and no heading."""
    if (folder / "state.json").exists():
        return "planned"
    try:
        plan = (folder / "plan.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "unplanned"
    if any(PHASE_RE.match(line) for line in plan.splitlines()):
        return "planned"
    return "planning" if _rulings_heading(plan) else "unplanned"


def _slices_root(slice_dir: Path | str) -> Path | None:
    """The nearest `slices` ancestor of the slice folder, resolved; None
    without one. Its parent is the spec repo's root."""
    here = Path(slice_dir).resolve()
    return next((p for p in here.parents if p.name == "slices"), None)


def _folders_to_run(slice_dir: Path | str) -> dict[int, Path] | None:
    """Number → folder of every slice still to run: a `<number>_*` folder
    directly under the nearest `slices` ancestor of the slice folder, or
    under its `backlog/` — the slice itself left out, the first folder
    found for a number taken. None without such an ancestor."""
    here = Path(slice_dir).resolve()
    root = _slices_root(here)
    if root is None:
        return None
    out: dict[int, Path] = {}
    for parent in (root, root / "backlog"):
        try:
            children = list(parent.iterdir())
        except OSError:
            continue
        for child in children:
            m = re.match(r"(\d+)_", child.name)
            if m and child.is_dir() and child.resolve() != here \
                    and int(m.group(1)) not in out:
                out[int(m.group(1))] = child
    return out


_FOLDER_RE = re.compile(r"(\d+)_")
# The stage of a slice folder that exists and is no longer to run: it has
# run, or was cancelled (`slice_stages`).
PAST = "past"
# The width a `for` naming a slice not created yet is padded to when the
# spec repo has no slice folder to take it from.
FOR_WIDTH = 3


def _slice_folders(root: Path) -> list[Path]:
    """Every slice folder under the `slices` root, at any depth: a
    `<number>_*` directory, whose own contents are not searched — every
    other directory (backlog/, completed/, cancelled/ …) is. Hidden
    directories and symlinked ones that are no slice folder are skipped."""
    out: list[Path] = []
    stack = [root]
    while stack:
        try:
            children = sorted(stack.pop().iterdir())
        except OSError:
            continue
        for child in children:
            if child.name.startswith(".") or not child.is_dir():
                continue
            if _FOLDER_RE.match(child.name):
                out.append(child)
            elif not child.is_symlink():
                stack.append(child)
    return out


def slice_stages(slice_dir: Path | str) -> dict[int, tuple[str, str]] | None:
    """Number → (folder number as written, stage) of every slice folder
    under the nearest `slices` ancestor (`_slice_folders`): `planned`,
    `planning` or `unplanned` (`_stage`) for one still to run
    (`_folders_to_run`), `own` for the slice itself, PAST for any other —
    it has run, or was cancelled. A number no folder holds is not in it: a
    slice not created yet, which an entry's `for` holds it for. The routes
    take this map. None without a `slices` ancestor."""
    here = Path(slice_dir).resolve()
    to_run = _folders_to_run(here)
    if to_run is None:
        return None
    out = {n: (_FOLDER_RE.match(f.name).group(1), _stage(f)) for n, f in to_run.items()}
    own = _FOLDER_RE.match(here.name)
    if own:
        out.setdefault(int(own.group(1)), (own.group(1), "own"))
    for folder in _slice_folders(_slices_root(here)):
        m = _FOLDER_RE.match(folder.name)
        out.setdefault(int(m.group(1)), (m.group(1), PAST))
    return out


def _for_width(stages: dict[int, tuple[str, str]]) -> int:
    """The width the spec repo writes its folder numbers in: the most
    common, the wider of a tie; FOR_WIDTH without a folder."""
    widths: dict[int, int] = {}
    for written, _ in stages.values():
        widths[len(written)] = widths.get(len(written), 0) + 1
    return max(widths, key=lambda w: (widths[w], w)) if widths else FOR_WIDTH


def _slice_number(target) -> int | None:
    """The slice number a `for` names — `12`, `012` and `012_slug` all
    name 12 — or None for a value that names none."""
    m = re.match(r"(\d+)(?:_|$)", str(target))
    return int(m.group(1)) if m else None


def _flag(label: str) -> str:
    return f"--{label}"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _flags(labels) -> str:
    return _join([_flag(k) for k in labels])


def kind_labels_text() -> str:
    """The labels each kind carries, one indented line per group of kinds
    that carry the same, rendered from REQUIRED and EVENT_PROBLEM — what
    `check_labels` refuses an append without."""
    groups: dict[tuple, list[str]] = {}
    for kind in KINDS:
        groups.setdefault((REQUIRED[kind], kind == "event"), []).append(kind)
    out = []
    for (required, event), kinds in groups.items():
        line = f"  {', '.join(kinds)}: {_flags(required)}"
        if event:
            line += f"; with an --impact other than none also {_flags(EVENT_PROBLEM)}"
        out.append(line)
    return "\n".join(out)


# The pairings `check_labels` refuses an append without, in a dispatch's
# words.
LABEL_PAIRING = """\
They pair on every kind but an improvement: a --consequence that opens
with none takes --impact none or unknown, and only it takes --impact
none; --impact none takes --signal none, and --signal none takes
--impact none or unknown.\
"""

FOR_RULE = ("--for names another slice that should take the entry — one still "
            "to run, or one triage has not created yet, which holds the entry "
            "until it does — never the slice being run: leave it out for an "
            "entry about this one; an entry for a slice already planned or "
            "running comes to the operator, since that run never reads slice.md")

# What `relabel --for` takes to remove the label.
FOR_CLEAR = "none"

# The `repo` of a fix or an event that lives in no repository — a manual
# act, a setting changed by hand (AnsibleSpecs slice 067's E5, a fix made on
# a phone, asked for a card in a repository called "none"). Taken in any
# case and stored as this; the routes that need a repository skip it.
REPO_NONE = "none"


def _clears_for(labels: dict) -> bool:
    return str(labels.get("for") or "").strip().lower() == FOR_CLEAR


def _no_repo(repo) -> bool:
    """Whether a `repo` label says the entry lives in no repository."""
    return str(repo or "").strip().lower() == REPO_NONE


def check_labels(kind: str, labels: dict, consequence: str | None,
                 slice_dir: Path | str, given: dict | None = None,
                 relabel: bool = False) -> list[str]:
    """What `append` (and `relabel`) refuse, one message per refusal, each
    naming the flag: a label the kind carries that is missing, a label of
    the other family, an impact that contradicts the Consequence line (not
    on a relabel), a signal that contradicts the impact (not on a relabel),
    a benefit of the workflow, a `for` naming no slice still to run (on a
    relabel, only a `for` the call gives: a stored one whose slice has run
    since stops no relabel). `labels` are the entry's labels as they would
    be stored; `given` the flags of this call, for the other-family check
    and a relabel's `for`."""
    errors: list[str] = []
    improvement = kind == "improvement"
    required = list(REQUIRED[kind])
    if kind == "event" and labels.get("impact") not in (None, "none"):
        required += EVENT_PROBLEM
    missing = [k for k in required if labels.get(k) is None]
    if missing:
        errors.append(f"a{'n' if kind[0] in 'aeiou' else ''} {kind} carries "
                      f"{_flags(required)}; missing: {_flags(missing)}")
    other = FIX_FAMILY if improvement else IMPROVEMENT_FAMILY
    wrong = [k for k in other if (given or labels).get(k) is not None]
    if wrong:
        errors.append(f"{_flags(wrong)}: not a label of a{'n' if kind[0] in 'aeiou' else ''}"
                      f" {kind}, which carries {_flags(REQUIRED[kind])}")
    impact, signal = labels.get("impact"), labels.get("signal")
    if not improvement and not relabel:
        if impact is not None and consequence is not None:
            none = opens_with_none(consequence)
            if none and impact not in ("none", "unknown"):
                errors.append(f"--impact {impact} over a --consequence that opens "
                              "with none: an entry nobody would notice has "
                              "--impact none")
            elif not none and impact == "none":
                errors.append("--impact none over a --consequence that is not "
                              "none: say in --impact what is experienced, or "
                              "open the consequence with none")
        if impact == "none" and signal not in (None, "none"):
            errors.append(f"--signal {signal} with --impact none: an entry with "
                          "no impact has nothing to announce — --signal none")
        elif signal == "none" and impact not in (None, "none", "unknown"):
            errors.append(f"--signal none with --impact {impact}: say whether it "
                          "is loud, silent or unknown when it happens")
    if labels.get("benefit") == "workflow":
        errors.append("--benefit workflow: an improvement of the workflow — the "
                      "agents that build slices, their suites and gates, CI, the "
                      "tools they run — is not an entry. Post it to Fieldnotes "
                      "instead: the `fieldnotes` MCP tool `post`, category `idea`")
    target = labels.get("for")
    if target is not None and (not relabel or (given or {}).get("for") is not None):
        number = _slice_number(target)
        stages = slice_stages(slice_dir)
        slot = None if stages is None else stages.get(number)
        if stages is None:
            errors.append(f"--for {target}: the slice folder has no `slices` "
                          "ancestor, so no slice still to run can be named")
        elif number is None:
            errors.append(f"--for {target} names no slice — a slice is named by its "
                          f"number: {FOR_RULE}")
        elif slot and slot[1] == "own":
            errors.append(f"--for {target} is the slice being run: {FOR_RULE}")
        elif slot and slot[1] == PAST:
            errors.append(f"--for {target}: slice {slot[0]} is no longer to run — its "
                          "folder is outside slices/ and slices/backlog/ (it has run, "
                          f"or was cancelled): {FOR_RULE}")
    return errors


def normalise_for(labels: dict, slice_dir: Path | str) -> dict:
    """`for` as the folder's number is written (`12`, `012` and `012_slug`
    all name 012); a slice not created yet at the width the spec repo
    writes its folder numbers in (`_for_width`), so 11 and 011 store
    alike. One `check_labels` refuses — the slice itself, one no longer to
    run — stays as given, so the refusal names it."""
    target = labels.get("for")
    if target is None:
        return labels
    number = _slice_number(target)
    stages = slice_stages(slice_dir)
    if number is None or stages is None:
        return labels
    if number not in stages:
        return {**labels, "for": str(number).zfill(_for_width(stages))}
    written, stage = stages[number]
    return ({**labels, "for": written} if stage in ("planned", "planning", "unplanned")
            else labels)


# -- the routes (close-out.md § The routes) ------------------------------------

def effective_labels(entry: dict) -> dict | None:
    """The entry's labels — or, for a kind the tool labels itself that
    arrived without any, the tool's."""
    if entry.get("labels") is not None:
        return entry["labels"]
    return tool_labels(entry.get("kind"), entry.get("consequence"))


def repo_key(repo: object) -> str:
    """What a repository goes by wherever two names of one are compared, an
    entry's `repo` label and a repository's folder: the last part of its path,
    whatever its case. A label is written by hand, and can have it as a
    `Target:` line does, `../Lib`."""
    return Path(str(repo or "").strip()).name.casefold()


def names_repo(repo: object) -> bool:
    """Whether a `repo` label names a repository: not where there is none, nor
    `none`, `unknown` or a path that has no name (`.`)."""
    return repo_key(repo) not in ("", REPO_NONE, "unknown")


def _run_state(slice_dir: Path | str) -> dict:
    """The run's state.json, {} where there is none or it does not read."""
    try:
        state = json.loads((Path(slice_dir) / "state.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return state if isinstance(state, dict) else {}


def _landed_and_targeted(state: dict) -> set[str]:
    """The names of every `root` in `state`, the repositories the slice's
    phases landed in, and of its `target_roots`, those the plan's unfinished
    phases target, as the run loop resolved them at its last plan load."""
    roots: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "root" and isinstance(value, str) and value:
                    roots.add(Path(value).name)
                elif key != "history":
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(state)
    targets = state.get("target_roots")
    if isinstance(targets, list):
        roots.update(Path(value).name for value in targets
                     if isinstance(value, str) and value)
    return roots


def _and_specs(slice_dir: Path | str, repos: set[str]) -> set[str] | None:
    """`repos` with the spec repo the slice folder sits in, which the doc phase
    and the wrap-up commit to (none without a `slices` ancestor). None where
    the run has no other on record: every repository is then the slice's."""
    slices = _slices_root(slice_dir)
    if not repos:
        return None
    return repos if slices is None else repos | {slices.parent.name}


def touched_repos(slice_dir: Path | str) -> set[str] | None:
    """Where the slice worked, which the routes go by, by folder name: the
    repositories its phases landed in or target, those a phase committed in
    beside its Target (`outside_commits`), and the spec repo. Not one it has
    only a base branch of, as the primary repo where every phase has another
    Target. None where the run's record names none (`_and_specs`)."""
    state = _run_state(slice_dir)
    phases = state.get("phases")
    beside = {Path(entry["repo"]).name
              for ps in (phases.values() if isinstance(phases, dict) else ())
              if isinstance(ps, dict)
              for entry in ps.get("outside_commits") or ()
              if isinstance(entry, dict) and isinstance(entry.get("repo"), str)}
    return _and_specs(slice_dir, _landed_and_targeted(state) | (beside - {""}))


def pushed_repos(slice_dir: Path | str) -> set[str] | None:
    """What the slice can push, which the hold goes by, by folder name: every
    repository the run has a base branch of (`bases`), as its push does, those
    its phases landed in or target, and the spec repo. None as
    `touched_repos`."""
    state = _run_state(slice_dir)
    return _and_specs(slice_dir, _landed_and_targeted(state) | {
        Path(key).name for key in state.get("bases") or ()})


def _elsewhere(lab: dict, repos: set[str] | None) -> str | None:
    """The repository the entry's fix lives in where it is none of `repos`,
    the slice's; None where it is, or where the entry has none — no label, or
    `none` (REPO_NONE): the card routing that needs a repository does not fire
    for it."""
    repo = lab.get("repo")
    if repos is None or not repo or _no_repo(repo) \
            or repo_key(repo) in map(repo_key, repos):
        return None
    return repo


def _severe(entry: dict, lab: dict) -> str | None:
    """`severe` / `graded major` where severity stands in for a close."""
    if entry.get("kind") == "improvement":
        if lab.get("prevents") == "severe":
            return "severe"
    elif lab.get("impact") == "severe" and lab.get("trigger") != "none":
        return "severe"
    return "graded major" if entry.get("grade") == "major" else None


def _risk(why: str) -> tuple[str, str]:
    return "operator:risk", f"to you — a risk: {why}, in place of a close"


def _fold(lab: dict) -> tuple[str, str]:
    return "wrap-up:fold", f"the wrap-up — fold into slice {lab['for']}"


def _for_route(lab: dict, stages: dict | None) -> tuple[str, str] | None:
    """Where the entry's `for` sends it, at the row the fold sits at, by the
    stage `slice_stages` gives the slice it names: a fold into a slice
    still unplanned, or into one whose plan.md its preparer seeded with no
    phase yet (`planning`); to the operator for one planned or running,
    whose run never reads slice.md again; to the operator for one no
    folder holds, not created yet, to hold for it — Pilot defers it to
    that slice's task; None — the table's next rows, as if the label were
    not there — for a slice no longer to run, the slice itself, or a value
    that names no slice. Without `stages` (no `slices` ancestor, no context
    given), a fold."""
    target = lab.get("for")
    if not target:
        return None
    if stages is None:
        return _fold(lab)
    number = _slice_number(target)
    if number is None:
        return None
    slot = stages.get(number)
    if slot is None:
        return ("operator:held",
                f"to you — for slice {target}, which no folder holds yet: hold it for "
                "that slice")
    if slot[1] == "planned":
        return ("operator:action",
                f"to you — an action: slice {target} is planned or running and its run "
                "never reads slice.md; add a phase or rule on its run")
    if slot[1] in ("unplanned", "planning"):
        return _fold(lab)
    return None


def _card_or_close(repo: str, card: bool) -> tuple[str, str]:
    where = f"the fix lives in {repo}, which the slice did not touch"
    return ("card:table", f"card request — {where}") if card \
        else ("closed:elsewhere", f"closed — {where}")


def _route_fix(entry: dict, lab: dict, touched: set[str] | None,
               stages: dict | None = None) -> tuple[str, str]:
    """What should be fixed — every kind but `improvement`: the first row
    that fits."""
    kind = entry.get("kind")
    trigger = lab.get("trigger", "unknown")
    impact = lab.get("impact", "unknown")
    signal = lab.get("signal", "unknown")
    no_impact = impact == "none" or trigger == "none"
    # Row 8's test: it has an impact, and shows in normal use, or on an
    # ordinary condition without saying so itself.
    shows = impact != "none" and (
        trigger == "normal-use"
        or (trigger == "ordinary-condition" and signal != "loud"))
    if kind == "action":                                            # 1
        return "operator:action", "to you — an action"
    if kind == "decision":                                          # 2
        return "operator:decision", "to you — a decision"
    if kind == "event" and no_impact:                               # 3
        return "record", "the record"
    taken = _for_route(lab, stages)
    if taken:                                                       # 4
        return taken
    repo = _elsewhere(lab, touched)
    if repo:                                                        # 5
        # An unknown trigger counts as one that shows, an unknown impact as
        # one that has an impact.
        shows_here = shows or (impact != "none" and trigger == "unknown")
        return _card_or_close(repo, shows_here or bool(_severe(entry, lab)))
    if kind == "prose" or (lab.get("fix") in ("one-edit", "several-places")
                           and lab.get("area") != "sensitive"):     # 6
        return "wrap-up:fix", "the wrap-up — fix"
    unknown = [k for k, v in (("trigger", trigger), ("impact", impact))
               if v == "unknown"]
    if unknown:                                                     # 7
        what = " and ".join(unknown)
        verb = "are" if len(unknown) > 1 else "is"
        return "wrap-up:look", f"the wrap-up — look: its {what} {verb} unknown"
    if shows:                                                       # 8
        return ("wrap-up:fix-or-card",
                "the wrap-up — fix within its bar, or ask for a card")
    severe = _severe(entry, lab)
    if severe:                                                      # 9
        return _risk(severe)
    if no_impact:                                                   # 10
        return "closed:no-impact", "closed — it has no impact"
    if trigger == "fault":
        return "closed:fault", "closed — it needs a fault"
    if trigger == "future-change":
        return "closed:future-change", "closed — it cannot show with the code as it is"
    return "closed:loud", "closed — it is loud on an ordinary condition"


def _route_improvement(entry: dict, lab: dict, touched: set[str] | None,
                       stages: dict | None = None) -> tuple[str, str]:
    """What could be better: the first row that fits."""
    taken = _for_route(lab, stages)
    if taken:                                                       # 1
        return taken
    change = lab.get("change")
    if (change in ("adjust", "remove")
            and lab.get("size") in ("one-edit", "several-places")
            and lab.get("product-call") == "no"):                    # 2
        repo = _elsewhere(lab, touched)
        if repo:
            return _card_or_close(repo, bool(_severe(entry, lab)))
        return "wrap-up:improvement", "the wrap-up — a small change, within its bar"
    if change == "add" and lab.get("felt") in UNFELT:
        severe = _severe(entry, lab)
        if severe:                                                  # 3
            return _risk(severe)
        return ("closed:unfelt", "closed — it adds something for a benefit "  # 4
                "that is not felt in use")
    return "operator:improvement", "to you — an improvement"        # 5


# A proposal that opens `card:` or `card —` asks for a card (P-135: slice
# 030's B1 and B2 were closed "it needs a fault" with a card proposed).
_CARD_PROPOSAL_RE = re.compile(r"^card\s*[:—]", re.IGNORECASE)
_CARD_AUTHOR = "card request — its author proposes a card"


def _card_proposed(entry: dict, key: str, words: str) -> tuple[str, str]:
    """A close made a card request, where the entry's author proposes a
    card; any other route as it is."""
    if not key.startswith("closed:") \
            or not _CARD_PROPOSAL_RE.match(_collapse(entry.get("proposal"))):
        return key, words
    if key == "closed:left":
        return "card:author", f"{_CARD_AUTHOR}; the wrap-up looked and left it"
    return ("card:author", f"{_CARD_AUTHOR}; the table alone would close it: "
            + words.removeprefix("closed — "))


def table_route(entry: dict, touched: set[str] | None = None,
                stages: dict | None = None) -> tuple[str, str]:
    """(key, the Route line's words) of a live entry by the tables alone —
    the wrap-up's mark not applied. `unlabelled` when the entry has no
    labels and is not a kind the tool labels itself. A close is a card
    request where the author proposes a card (`card: …`). `touched` is
    `touched_repos()`, `stages` `slice_stages()`, of the slice."""
    if entry.get("left_out") and entry.get("proposal"):
        return LANDING_ROUTE
    lab = effective_labels(entry)
    if lab is None or entry.get("kind") not in KINDS:
        return "unlabelled", "none yet — the entry has no labels"
    if entry["kind"] == "improvement":
        key, words = _route_improvement(entry, lab, touched, stages)
    else:
        key, words = _route_fix(entry, lab, touched, stages)
    return _card_proposed(entry, key, words)


def route(entry: dict, touched: set[str] | None = None,
          stages: dict | None = None) -> tuple[str, str]:
    """(key, the Route line's words) of an entry — computed, never stored.
    A struck entry has none: it is in the record. The wrap-up's mark
    overrides the table: a card asked for makes a card request; the
    operator's word asked for brings the entry to them, whatever the
    table's route; an entry it looked at and left is closed, where the
    table sent it to the wrap-up — or a card request, where its author
    proposes a card."""
    if entry.get("strike"):
        return "record", "the record"
    key, words = table_route(entry, touched, stages)
    mark = (entry.get("wrap_up") or {}).get("outcome")
    if mark == "card":
        return "card:wrap-up", "card request — the wrap-up asks for a card"
    if mark == "word":
        return "operator:word", "to you — the wrap-up asks for your word on its edit"
    if mark == "left" and key.startswith("wrap-up:"):
        return _card_proposed(entry, "closed:left",
                              "closed — the wrap-up looked and left it")
    return key, words


def report_section(key: str) -> str:
    """The place a route key puts an entry: one of PLACES."""
    head = key.split(":", 1)[0]
    return {"operator": "Comes to you", "card": "Card requests",
            "wrap-up": "For the wrap-up", "unlabelled": "Unlabelled",
            "closed": "Closed", "record": "Record"}[head]


# -- what is owed before the push and before Acceptance ---------------------------

# What the slice's push must not carry, and what its Acceptance would fail as
# worded or could not run without. No agent works the report between the
# wrap-up and either, so these pick the entries whose author said they are due
# before it (`--due`: DHCPApp slice 001's B3, production addresses in a public
# repo's tests; AnsibleSpecs slice 058's P3, V15 worded against ruling D2) and,
# for the push, those in a sensitive area: secrets, stored data, a wire
# contract. `severe` alone is no ground: it says how bad the problem is, not
# that the push carries it.
_CRITERION_RE = re.compile(r"\bV(\d+)\b")

# What a relabel changes, its kind among it, that can have an entry owed
# (`_push_reasons`). A due date is no label, and an amendment gives it.
OWED_ON = frozenset({"kind", "area", "repo"})


def _standing(entry: dict, before: str, key: str) -> dict | None:
    """The last note that settled the entry one way or the other for
    `before`, one of CLEARABLE, where that way is `key`, `clears` or
    `unsettled` — unless the entry was amended since, as what the note is
    about is then not what the entry says. A note replaced is history and
    says nothing; the run loop's, that the wrap-up was left out, says what
    the wrap-up's own did."""
    for note in reversed(entry.get("notes") or []):
        if note.get("history") == "amend":
            return None
        if note.get("history") in (None, DROPPED) and before in (
                note.get("clears"), note.get("unsettled")):
            return note if note.get(key) == before else None
    return None


def standing_clear(entry: dict, before: str) -> dict | None:
    """The note that clears the entry for the push, or for Acceptance
    (`_standing`). None without one."""
    return _standing(entry, before, "clears")


def standing_unsettled(entry: dict, before: str) -> dict | None:
    """The note that says the entry holds the push, or Acceptance, up and
    is not one to fix first (`_standing`). None without one."""
    return _standing(entry, before, "unsettled")


def _push_reasons(entry: dict, repos: set[str] | None) -> list[str]:
    """Why an entry is owed before the push: it is due before it, whatever
    its kind; its area is sensitive, unless it is an improvement or its fix
    lives in a repository the slice cannot push (`repos`, those it can)."""
    lab = effective_labels(entry) or {}
    reasons = ["due before the push"] if entry.get("due") == "push" else []
    if (entry.get("kind") != "improvement" and lab.get("area") == "sensitive"
            and (not names_repo(lab.get("repo"))
                 or _elsewhere(lab, repos) is None)):
        reasons.append("its area is sensitive")
    return reasons


def _test_reasons(entry: dict, criteria: dict[int, str]) -> list[str]:
    """What an entry due before Acceptance names: the criteria in its
    headline, body or proposal, as verification.json spells them (`criteria`,
    by number), in number order (`V1` names V01) — or, naming none, that it
    is due."""
    if entry.get("due") != "test":
        return []
    texts = [_collapse(entry.get("headline")), _collapse(entry.get("proposal")),
             *(entry.get("body") or [])]
    named = {int(n) for text in texts for n in _CRITERION_RE.findall(text)}
    return ([criteria[n] for n in sorted(named & criteria.keys())]
            or ["due before acceptance"])


def _owing(slice_dir: Path | str, before: str) -> Callable[[dict], list[str]]:
    """What gives the reasons an entry is owed before `before`, one of
    CLEARABLE, whatever struck or cleared it; none where it is not owed."""
    if before == "push":
        repos = pushed_repos(slice_dir)
        return lambda entry: _push_reasons(entry, repos)
    criteria: dict[int, str] = {}
    for vid in _verification(slice_dir):
        m = re.fullmatch(r"V(\d+)", str(vid))
        if m:
            criteria.setdefault(int(m.group(1)), str(vid))
    return lambda entry: _test_reasons(entry, criteria)


# Whether a commit since the note touched a file the entry names (`names_file`):
# the caller's to answer, since the store has no git.
Touched = Callable[[dict, dict], bool]


def _owed(slice_dir: Path | str, before: str, touched: Touched | None,
          entries: list[dict] | None = None) -> list[tuple[dict, list[str]]]:
    """(entry, the reasons) for every live entry owed before `before`
    (`_owing`), in id order, but one a standing note clears — unless
    `touched(entry, note)` is given and says the code moved under that note.
    Reads the store, never writes it, or takes `entries` in its place."""
    reasons_of = _owing(slice_dir, before)
    out = []
    for entry in _read_store(slice_dir)["entries"] if entries is None else entries:
        reasons = [] if entry.get("strike") else reasons_of(entry)
        if not reasons:
            continue
        note = standing_clear(entry, before)
        if note is None or (touched is not None and touched(entry, note)):
            out.append((entry, reasons))
    return sorted(out, key=lambda item: _id_key(item[0]))


def owed_before_push(slice_dir: Path | str, touched: Touched | None = None
                     ) -> list[tuple[dict, list[str]]]:
    """What may describe something the slice's push must not carry
    (`_push_reasons`, `_owed`)."""
    return _owed(slice_dir, "push", touched)


def owed_before_test(slice_dir: Path | str, touched: Touched | None = None
                     ) -> list[tuple[dict, list[str]]]:
    """What Acceptance would fail as worded, or could not run without:
    the entries that say a criterion is worded wrong, and the actions, its
    preconditions (`_test_reasons`, `_owed`)."""
    return _owed(slice_dir, "test", touched)


def owed_of(slice_dir: Path | str, entries: list[dict]) -> set[str]:
    """The ids of those of `entries`, whatever the store holds, that are owed
    before the push or before Acceptance."""
    return {entry["id"] for before in CLEARABLE
            for entry, _ in _owed(slice_dir, before, None, entries)}


def operators_word(note: dict) -> bool:
    """Whether a clearing note is the operator's answer, which the run-slice
    session writes, or a person's own. Any other author's is an agent's
    reading of the code as it stood."""
    return bool(_OPERATORS_BY_RE.match(note["by"]))


def preconditions(slice_dir: Path | str) -> list[tuple[dict, str]]:
    """The actions Acceptance ran on, in id order, each with how it came
    to be met: struck, or live with an agent's note that it is. One the
    operator went on without is no precondition anybody met, and is left
    out."""
    out = []
    for entry in _read_store(slice_dir)["entries"]:
        if entry.get("kind") != "action" or entry.get("due") != "test":
            continue
        struck, note = entry.get("strike"), standing_clear(entry, "test")
        if struck:
            out.append((entry, _collapse(struck["reason"])))
        elif note is not None and not operators_word(note):
            out.append((entry, _collapse(" ".join(note["text"]))))
    return sorted(out, key=lambda item: _id_key(item[0]))


def names_file(entry: dict, path: str, repo: str) -> bool:
    """Whether the entry's text names the repo-relative `path` of `repo`, its
    folder's name, as a file: by
    its name where that has an extension or a capital (`Jenkinsfile`), by the
    end of its path (`app/foo.py` for `src/app/foo.py`), or by a longer path
    that holds the repo (`Repo/src/app/foo.py`, an absolute one). Whatever
    stands round the name — a line number, punctuation, backticks — is no part
    of it, and a directory names no file in it. The text is the author's, and
    what the wrap-up wrote is not read: its clearing note names files to say
    why they hold nothing up, and its restatement and its proposal those that
    a later fix would touch."""
    parts = [part for part in path.split("/") if part not in ("", ".")]
    texts = [entry.get("headline"), *(entry.get("body") or []),
             entry.get("consequence"), _provenance(entry)]
    if not _WRAP_UP_BY_RE.match(entry.get("proposal_by") or ""):
        texts.append(entry.get("proposal"))
    # Its own name is in every spelling, and few of a repository's paths have it.
    texts = [text for text in texts if text and parts and parts[-1] in text]
    if not texts:
        return False
    tails = ["/".join(parts[i:]) for i in range(len(parts))]
    # Whole names only: `foo.py` is not in `barfoo.py`, `other/foo.py`,
    # `foo.pyi`, `foo.py.bak` or `foo.py/`.
    spelled = [rf"(?<![\w./~+-])(?:\./)?{re.escape(tail)}" for tail in tails
               if "/" in tail or re.search(r"\.\w|[A-Z]", tail)]
    spelled.append(rf"(?<![\w.-]){re.escape(repo)}/{re.escape(tails[0])}")
    pattern = re.compile(rf"(?:{'|'.join(spelled)})(?![\w/]|[.-]\w)")
    return any(pattern.search(text) for text in texts)


# -- worklist ----------------------------------------------------------------

# The --by the wrap-up signs with: its dispatch names none, and it writes
# `wrap-up`, at times with the slice after it (`wrap-up, slice 022`).
_WRAP_UP_BY_RE = re.compile(r"(the )?wrap[- ]up\b", re.I)
# The run-slice session signs what the operator answered (its skill gives the
# command), and a person who writes in the report by hand is the operator.
_OPERATORS_BY_RE = re.compile(r"(the )?(run-slice|operator)\b", re.I)


def _asked(entry: dict, touched: set[str] | None,
           stages: dict | None = None) -> str | None:
    """What the wrap-up is asked to do with an entry, None when it waits for
    nothing. An entry the operator has ruled on is theirs, whatever its
    route: it does not wait. One the table closed waits for nothing. One
    that comes to the operator is asked a
    `note` where it is a risk, else a `vet`: the checks the operator would
    otherwise have to make before ruling — and, a card its author asks for,
    its section held to the card it files. The run loop's ask to land a
    left-out wrap-up (`left_out`) is the driver's, and waits for no
    wrap-up."""
    if entry.get("strike") or entry.get("wrap_up") or _ruled(entry) \
            or entry.get("left_out"):
        return None
    key, _ = table_route(entry, touched, stages)
    if key == "unlabelled":
        return "label — give it its labels from its text"
    if key == "wrap-up:fold":
        return f"fold — fold it into slice {entry['labels']['for']}"
    if key == "wrap-up:fix":
        return "fix"
    if key == "wrap-up:look":
        return "look — give the label the author could not"
    if key == "wrap-up:fix-or-card":
        return "fix or card"
    if key == "wrap-up:improvement":
        return "improve — a small change, within the bar"
    if key == "operator:risk":
        return "note — note what the code says under it; the entry stays the operator's"
    if key == "card:author":
        return ("vet — a card its author asks for: before the operator reads it, what a "
                "command settles, and its section the card it files (`restate`)")
    if key.startswith(("operator:", "card:")):
        return ("vet — before the operator reads it: what a command settles, a proposal "
                "where none, its vehicle")
    return None


def worklist(slice_dir: Path | str) -> list[tuple[dict, str]]:
    """(entry, what is asked) for every entry that waits for the wrap-up,
    in order of arrival."""
    store = _read_store(slice_dir)
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    out = []
    for entry in store["entries"]:
        asked = _asked(entry, touched, stages)
        if asked:
            out.append((entry, asked))
    return out


def _owed_block(what: str, do: str, rows: list[tuple[dict, list[str]]]) -> str | None:
    """Entries owed before the push or Acceptance, a row each, under a
    line that says what they are and what is to be done with them; None
    without any."""
    if not rows:
        return None
    out = [f"{_plural(len(rows), 'entry', 'entries')} owed before {what} — {do}"]
    out += [f"{entry['id']} — {_headline_with_grade(entry)} ({'; '.join(reasons)})"
            for entry, reasons in rows]
    return "\n".join(out)


def _owed_blocks(slice_dir: Path | str) -> list[str]:
    """What is owed before the push, then before Acceptance: the entries
    that say a criterion is worded wrong apart from the actions, which are
    the operator's to do and are read alone."""
    wording, preconditions = [], []
    for entry, names in owed_before_test(slice_dir):
        said = [", ".join(names)]
        if entry.get("kind") != "action":
            wording.append((entry, said))
            continue
        if entry.get("check"):
            said.append(f"check: {entry['check']}")
        preconditions.append((entry, said))
    blocks = (
        _owed_block("the push", "for each, fix what the push would carry and strike the "
                    "entry, naming the commit that fixed it, or say why the push does not "
                    "carry it with `note --clears push`; one with neither holds the "
                    "delivery", owed_before_push(slice_dir)),
        _owed_block("the test: a criterion worded wrong", "for each, reword the criterion "
                    "to what the plan and its rulings require, no further, and strike the "
                    "entry, naming the commit, or say why the wording stands with `note "
                    "--clears test`; one with neither holds the delivery", wording),
        _owed_block("the test: a precondition, the operator's to set up", "for each, read "
                    "whether it holds, changing nothing, and where it does, say what you "
                    "read with `note --clears test`; one without that note holds the "
                    "delivery", preconditions))
    return [block for block in blocks if block]


def _worklist_items(slice_dir: Path | str) -> str | None:
    """`worklist`, an entry each under a line that counts them; None without
    any."""
    items = worklist(slice_dir)
    if not items:
        return None
    verb = "waits" if len(items) == 1 else "wait"
    out = [f"{_plural(len(items), 'entry', 'entries')} {verb} for the wrap-up"]
    for entry, asked in items:
        out.append(f"{entry['id']} · {asked}")
        out.append(f"    {_headline_with_grade(entry)}")
        triage = _triage_words(entry)
        if triage:
            out.append(f"    Triage: {triage}")
        out.append(f"    Consequence: {entry['consequence']}" if entry.get("consequence")
                   else "    (no Consequence line)")
        if entry.get("proposal"):
            out.append(f"    Proposal: {entry['proposal']}")
    return "\n".join(out)


def worklist_view(slice_dir: Path | str) -> str:
    """The wrap-up's work: what waits for it (`worklist`), then what is owed
    before the push and before Acceptance. An entry in both owes both:
    its mark, and its fix or its clearing note."""
    blocks = [_worklist_items(slice_dir), *_owed_blocks(slice_dir)]
    return "\n\n".join(block for block in blocks if block) or "nothing waits for the wrap-up"


# -- counts ------------------------------------------------------------------

def entry_counts(slice_dir: Path | str) -> dict[str, int]:
    """Live entries per place of the report — the events in the record
    counted, the struck ones not — then live entries per id letter (the
    old letters only where the store holds such entries), then the smoke
    counts: live entries without a Consequence, or without a Provenance
    line where neither the restatement nor the entry gives one, as the
    document shows it; and those that come to the operator (to you, card
    requests) without a proposal, or a decision without its options."""
    store = _read_store(slice_dir)
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    counts = dict.fromkeys(COUNT_NAMES, 0)
    by_name = dict(zip(PLACES, COUNT_NAMES, strict=True))
    letters = dict.fromkeys(KINDS.values(), 0)
    for entry in store["entries"]:
        m = _ID_RE.fullmatch(entry["id"])
        if m and m.group(1) in OLD_LETTERS:
            letters.setdefault(m.group(1), 0)
    no_consequence = no_provenance = no_proposal = 0
    for entry in store["entries"]:
        if entry.get("strike"):
            continue
        key, _ = route(entry, touched, stages)
        counts[by_name[report_section(key)]] += 1
        letter = _ID_RE.fullmatch(entry["id"]).group(1)
        letters[letter] = letters.get(letter, 0) + 1
        no_consequence += not entry.get("consequence")
        no_provenance += not (_provenance(entry.get("restated") or {})
                              or _provenance(entry))
        no_proposal += (key.startswith(("operator:", "card:"))
                        and not (entry.get("proposal") or entry.get("options")))
    counts.update(letters)
    counts[NO_CONSEQUENCE] = no_consequence
    counts[NO_PROVENANCE] = no_provenance
    counts[NO_PROPOSAL] = no_proposal
    return counts


def counts_line(counts: dict[str, int]) -> str:
    """`to you 2 · card requests 1 · wrap-up 5 · unlabelled 0 · closed 3 ·
    record 9 — A 1 · D 0 · E 3 · B 2 · P 1 · T 0 · I 1` — one line; the
    old letters after those when present, and the smoke counts (`· 2
    entries without a Consequence line`, `· 1 entry that comes to you
    without a Proposal line`) only when there are any."""
    line = " · ".join(f"{name} {counts.get(name, 0)}" for name in COUNT_NAMES)
    letters = [*KINDS.values(), *(k for k in OLD_LETTERS if k in counts)]
    line += " — " + " · ".join(f"{k} {counts.get(k, 0)}" for k in letters)
    for key, label in ((NO_CONSEQUENCE, "Consequence"),
                       (NO_PROVENANCE, "Provenance")):
        n = counts.get(key, 0)
        if n:
            line += f" · {_plural(n, 'entry', 'entries')} without a {label} line"
    n = counts.get(NO_PROPOSAL, 0)
    if n:
        line += (f" · {_plural(n, 'entry', 'entries')} that "
                 f"{'comes' if n == 1 else 'come'} to you without a Proposal line")
    return line


# -- list --------------------------------------------------------------------

def list_view(slice_dir: Path | str) -> str:
    """The view an agent takes before it appends: per kind, in the
    contract's order, `B3 — <headline> · <grade>` with the Consequence
    indented under it; a struck entry as `~~B3~~ — <headline> — <reason>`;
    `(none)` under an empty kind. An entry without a kind stands under
    `## unlabelled`."""
    store = _read_store(slice_dir)
    groups: dict[str, list[dict]] = {k: [] for k in KINDS}
    for entry in store["entries"]:
        groups.setdefault(entry.get("kind") if entry.get("kind") in KINDS
                          else "unlabelled", []).append(entry)
    out: list[str] = []
    for kind, entries in groups.items():
        out.append(f"## {kind}")
        if not entries:
            out.append("(none)")
        for entry in entries:
            if entry.get("strike"):
                out.append(f"~~{entry['id']}~~ — {_headline_with_grade(entry)} — "
                           + _strike_tail(entry["strike"]))
                continue
            out.append(f"{entry['id']} — {_headline_with_grade(entry)}")
            out.append(f"    Consequence: {entry['consequence']}"
                       if entry.get("consequence") else "    (no Consequence line)")
    return "\n".join(out)


# -- render ------------------------------------------------------------------

def _wrap(line: str) -> list[str]:
    """A line wrapped at the report's width; a ` · ` separator stays with
    the word before it, so no line opens with one."""
    glued = line.replace(" · ", " · ")
    return [part.replace(" ", " ")
            for part in textwrap.wrap(glued, width=HEADER_WIDTH,
                                      break_long_words=False,
                                      break_on_hyphens=False)] or [line]


def _triage_words(entry: dict) -> str | None:
    lab = effective_labels(entry)
    if lab is None or entry.get("kind") not in KINDS:
        return None
    words = [WORDS["kind"][entry["kind"]]]
    for key in TRIAGE_ORDER:
        value = lab.get(key)
        if value is None:
            continue
        if key == "repo":
            words.append("in no repository" if _no_repo(value) else f"in {value}")
        elif key == "for":
            words.append(f"for slice {value}")
        else:
            said = WORDS[key].get(value, value)
            if said:
                words.append(said)
    return " · ".join(words)


def _note_lines(note: dict) -> list[str]:
    """A note's text as it is shown: one that clears the entry, or leaves it
    unsettled, opens with that."""
    if note.get("clears"):
        lead = f"clears it for the {note['clears']}"
    elif note.get("unsettled") and not note.get("history"):
        lead = f"leaves it unsettled for the {note['unsettled']}"
    else:
        return note["text"]
    return [f"{lead}: {note['text'][0]}", *note["text"][1:]]


def _note_text(note: dict) -> str:
    return f"{note['by']}, {note['date']} — " + "\n".join(_note_lines(note))


def _wrap_up_lines(mark: dict) -> list[str]:
    said = MARKS.get(mark["outcome"], MARKS["left"])[1]
    return [f"{said}: {mark['text'][0]}", *mark["text"][1:]]


def _notes(entry: dict) -> list[str]:
    paras = [_note_text(n) for n in entry.get("notes") or []]
    if entry.get("wrap_up"):
        mark = entry["wrap_up"]
        paras.append(_note_text({"by": mark["by"], "date": mark["date"],
                                 "text": _wrap_up_lines(mark)}))
    return paras


def _ruling_text(entry: dict) -> str:
    """The ruling as the record and `show` give it: the answer lines as
    Pilot wrote them — the answer, where it was deferred to, when it was
    done, the note — and who answered, an answer Pilot chose said as Pilot's
    and not the operator's; then ` — ` and what the continuation did on it.
    A report before 0.10 recorded the operator's words instead. Empty
    without a ruling."""
    ruling = entry.get("ruling") or {}
    lines = ruling.get("answer_lines")
    if lines:
        bits = [f"{key}: {lines[key]}" for key in ("answer", "to", "done", "note")
                if key in lines]
        if _answered_by(lines) == PILOT:
            bits.append("chosen by Pilot; the operator did not decide this")
        else:
            bits.append(f"by {lines['by']}" + (f" via {lines['via']}"
                                               if lines.get("via") else ""))
        if lines.get("at"):
            bits.append(f"at {lines['at']}")
        said = " · ".join(bits)
    else:
        said = ruling.get("words") or ""
    if said and ruling.get("did"):
        return f"{said} — {ruling['did']}"
    return said


def _provenance(entry: dict) -> str | None:
    evidence, author = entry.get("evidence"), entry.get("author")
    if evidence and author:
        return f"{evidence} — {author}"
    return evidence or author


def _body_and_notes(entry: dict) -> str:
    return "\n\n".join(p for p in ["\n".join(entry.get("body") or []), *_notes(entry)]
                       if p.strip())


def _heading(entry: dict) -> str:
    """`### B3 — <headline> · <grade>`, or the struck heading."""
    if entry.get("strike"):
        return _struck_heading(entry)
    return f"### {entry['id']} — {_headline_with_grade(entry)}"


def _proposal_lines(entry: dict) -> list[str]:
    """The Proposal line, wrapped, and its blank; nothing without one."""
    if not entry.get("proposal"):
        return []
    return [*_wrap(f"**Proposal:** {entry['proposal']}"), ""]


def _option_lines(entry: dict) -> list[str]:
    """An entry's options, a line each, the recommended one marked."""
    out: list[str] = []
    for opt in entry.get("options") or []:
        mark = " (recommended)" if opt.get("label") == entry.get("recommend") else ""
        line = f": {opt['line']}" if opt.get("line") else ""
        out.append(f"- **{opt.get('label')}**{mark}{line}")
    return out


def _ask_field_lines(entry: dict) -> list[str]:
    """An entry's options, its check, what it is due before and the criteria
    it settles, as `show` and the record give them."""
    out = _option_lines(entry)
    if out:
        out = ["**Options:**", "", *out, ""]
    if entry.get("check"):
        out += [f"**Check:** {entry['check']}", ""]
    if entry.get("due"):
        before = "acceptance" if entry["due"] == "test" else f"the {entry['due']}"
        out += [f"**Due:** before {before}", ""]
    settles = _settles_line(entry)
    if settles:
        out += [settles, ""]
    return out


def _settles_line(entry: dict) -> str | None:
    """`**Settles:** V16, V17`, the criteria an owed-after action settles:
    the line such an action is known by wherever it is shown, whatever its
    heading says. None for any other entry."""
    vids = action_criteria(entry) if entry.get("kind") == "action" else []
    return f"**Settles:** {', '.join(vids)}" if vids else None


def _tail(entry: dict, route_words: str | None) -> list[str]:
    """The lines under the body in the full view: Consequence, then the
    lines the entry is triaged on — Triage, Provenance, Route — and the
    ruling where it has one."""
    out: list[str] = []
    if entry.get("consequence"):
        out += [f"**Consequence:** {entry['consequence']}", ""]
    out += _triage_lines(entry)
    if route_words:
        out.append(f"**Route:** {route_words}")
    if _ruled(entry):
        # the answer lines verbatim, never wrapped
        out.append(f"**Ruling:** {_ruling_text(entry)}")
    if entry.get("fix_now"):
        out.append(f"**Fix now:** {_fix_now_text(entry['fix_now'])}")
    return out


# The headline plan_loop.py gives an owed-after action whose criterion holds
# no `owed_act`, as every one had before 0.10.178, cut at 90 characters.
_OWED_HEADLINE_RE = re.compile(r"^Settle (?P<vid>V\d+) after\b")
# What plan_loop.py writes into every owed-after action: true of each one,
# so the document leaves it out (`show` keeps it). The proposal is matched
# whole: one that goes on names work of its own (`owed_work`).
_VIDS = r"V\w+(?:, V\w+)*"
_OWED_CONSEQUENCE_RE = re.compile(rf"^{_VIDS} stays? unproven until then; "
                                  r"(?:the test phase|acceptance) does not settle "
                                  r"(?:it|them)\.?$")
_OWED_PROPOSAL_RE = re.compile(r"^When that has happened, say so: the session settles "
                               rf"{_VIDS} in verification\.json\.?$")


def _verification(slice_dir: Path | str) -> dict[str, dict]:
    """verification.json's items by id; empty when it is missing or unreadable."""
    try:
        data = json.loads((Path(slice_dir) / "verification.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    items = data.get("items") if isinstance(data, dict) else None
    return {i["id"]: i for i in items or [] if isinstance(i, dict) and i.get("id")}


def _short_strike_tail(strike: dict) -> str:
    """The struck heading's tail as the record gives it: the reason up to its
    first `; `, at most a couple of lines, then the striker. `show` keeps the
    whole reason."""
    reason = strike["reason"].split("; ", 1)[0].strip()
    reason = textwrap.shorten(reason, width=220, placeholder=" …")
    commit = strike.get("commit")
    if commit and commit not in reason:
        reason += f" ({commit})"
    if strike.get("by"):
        reason += f"; struck by {strike['by']}"
    return reason


def _triage_lines(entry: dict) -> list[str]:
    """The Triage and Provenance lines, each only when the entry has it."""
    out: list[str] = []
    triage = _triage_words(entry)
    if triage:
        out += _wrap(f"**Triage:** {triage}")
    provenance = _provenance(entry)
    if provenance:
        out.append(f"**Provenance:** {provenance}")
    return out


def _render_entry(entry: dict, form: str, route_words: str | None) -> str:
    """One entry as the record or `show` gives it: `full` (the body, every
    note, the proposal, the options, check and due, then every line the
    entry is triaged on and its ruling — `show`'s), `closed` (the heading,
    the Consequence unless it says none, Triage, Provenance and Route — what
    the table closed), `asked` (the heading the document asks it under, the
    Route where words are given — the record gives a card its author
    proposes its own — and its trail), `ruled` (that heading, the ruling,
    the Route where given and the trail) and
    `record` (the heading alone, a struck one's reason cut short). All of it
    is Markdown, so every `<` outside code is escaped (`asks_document.escape_tags`)."""
    return asks_document.escape_tags(_entry_markdown(entry, form, route_words))


def _asked_heading(entry: dict) -> str:
    """The record's heading of an entry the document asked: the section's
    headline — the restatement's, where there is one — with the grade."""
    told = entry.get("restated")
    head = (f"{told['headline']} · {entry['grade']}" if told and entry.get("grade")
            else told["headline"] if told else _headline_with_grade(entry))
    if entry.get("strike"):
        return f"### ~~{entry['id']} — {head}~~ — " + _strike_tail(entry["strike"])
    return f"### {entry['id']} — {head}"


def _trail(entry: dict) -> list[str]:
    """What the document's section leaves to the record, in paragraphs:
    the author's own text where a restatement took its place, then every
    note in order — a writer's, the relabels', the amends', a replaced
    proposal or restatement — and the wrap-up's mark last."""
    paras: list[str] = []
    if entry.get("restated"):
        paras.append(f"**As its author wrote it:** {entry['headline']}")
        paras.append(_prose(entry.get("body") or []))
        if entry.get("consequence"):
            paras.append(f"**Consequence:** {entry['consequence']}")
        if _provenance(entry):
            paras.append(f"**Provenance:** {_provenance(entry)}")
    notes = list(entry.get("notes") or [])
    if entry.get("wrap_up"):
        mark = entry["wrap_up"]
        notes.append({"by": mark["by"], "date": mark["date"], "text": _wrap_up_lines(mark)})
    for note in notes:
        paras.append(f"**{note['by']}, {note['date']}.** " + _prose(_note_lines(note)))
    return [p for p in paras if p.strip()]


def _entry_markdown(entry: dict, form: str, route_words: str | None) -> str:
    if form == "record":
        if entry.get("strike"):
            return (f"### ~~{entry['id']} — {_headline_with_grade(entry)}~~ — "
                    + _short_strike_tail(entry["strike"]))
        return _heading(entry)
    if form in ("asked", "ruled"):
        ruling = [f"**Ruling:** {_ruling_text(entry)}"] if form == "ruled" else []
        if form == "ruled" and entry.get("fix_now"):
            ruling.append(f"**Fix now:** {_fix_now_text(entry['fix_now'])}")
        said = [f"**Route:** {route_words}"] if route_words else []
        return "\n\n".join([_asked_heading(entry), *ruling, *said, *_trail(entry)])
    if form == "full":
        lines = [_heading(entry), ""]
        told = entry.get("restated")
        if told:
            lines += [f"**Restated** ({told['by']}, {told['date']}): {told['headline']}", "",
                      _prose(told["body"]), ""]
            if told.get("consequence"):
                lines += [f"**Restated consequence:** {told['consequence']}", ""]
            if _provenance(told):
                lines += [f"**Restated provenance:** {_provenance(told)}", ""]
            lines += ["**As its author wrote it:**", ""]
        body = _body_and_notes(entry)
        if body:
            lines += [body, ""]
        lines += _proposal_lines(entry)
        lines += _ask_field_lines(entry)
        struck = bool(entry.get("strike"))
        return "\n".join(lines + _tail(entry, None if struck else route_words)).rstrip("\n")
    lines = [_heading(entry), ""]
    consequence = entry.get("consequence")
    if consequence and not opens_with_none(consequence):
        lines += [f"**Consequence:** {consequence}", ""]
    return "\n".join([*lines, *_triage_lines(entry), f"**Route:** {route_words}"])


def _sort_key(entry: dict) -> tuple:
    grade = entry.get("grade")
    kinds = list(KINDS)
    m = _ID_RE.fullmatch(entry["id"])
    return (GRADE_ORDER.index(grade) if grade in GRADE_ORDER else GRADE_ORDER.index(None),
            kinds.index(entry["kind"]) if entry.get("kind") in kinds else len(kinds),
            m.group(1), int(m.group(2)))


def _id_key(entry: dict) -> tuple:
    m = _ID_RE.fullmatch(entry["id"])
    return m.group(1), int(m.group(2))


def _slice_name(store: dict) -> tuple[str, str]:
    """(the slice's number, its name in words), from the folder name the
    store records: `029_notifications` is ("029", "notifications")."""
    num, _, slug = str(store.get("slice") or "").partition("_")
    return num, re.sub(r"[_-]+", " ", slug).strip()


PLAN_TITLE_RE = re.compile(r"^#\s+Slice\s+\d+\s+—\s+(.+?)\s*$")


def _slice_title(store: dict, slice_dir: Path | str) -> tuple[str, str]:
    """(the slice's number, what it is in words): the plan's one-liner,
    `# Slice NNN — <what ships>`, which says the scope as planned; the
    folder name's words where plan.md has none — triage's title, which
    planning may have moved on from."""
    num, name = _slice_name(store)
    try:
        lines = (Path(slice_dir) / "plan.md").read_text(encoding="utf-8").split("\n")
    except OSError:
        return num, name
    for line in lines:
        m = PLAN_TITLE_RE.match(line)
        if m:
            return num, m.group(1)
    return num, name


def _state(slice_dir: Path | str) -> dict | None:
    try:
        state = json.loads((Path(slice_dir) / "state.json").read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return state if isinstance(state, dict) else None


def _header(slice_dir: Path | str) -> str:
    state = _state(slice_dir)
    return UNSTAMPED if state is None else run_header(state, slice_dir)


def _placed(store: dict, slice_dir: Path | str, live_only: bool = False
            ) -> list[tuple[str, list[tuple[dict, str, str]]]]:
    """(place, [(entry, its route key, its Route words)]) in PLACES' order,
    a place's entries as the render sorts them — the record's events first,
    then what was struck. With `live_only`, struck entries are left out."""
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    placed: dict[str, list[tuple[dict, str, str]]] = {p: [] for p in PLACES}
    for entry in store["entries"]:
        if live_only and entry.get("strike"):
            continue
        key, words = route(entry, touched, stages)
        placed[report_section(key)].append((entry, key, words))
    out = []
    for place in PLACES:
        items = placed[place]
        if place == "Record":
            items = sorted(items, key=lambda x: (bool(x[0].get("strike")), _id_key(x[0])))
        else:
            items = sorted(items, key=lambda x: _sort_key(x[0]))
        out.append((place, items))
    return out


# -- the document: what Pilot reads (asks_document.py renders it) -----------------

_FENCE_LINE_RE = re.compile(r" {0,3}(`{3,}|~{3,})")
_HEADING_LINE_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")


def _prose(lines: list[str]) -> str:
    """An author's text as the document carries it: a line Markdown reads as
    a heading, outside a fence, has its first `#` escaped, so that it stays
    the author's text and does not end the ask's section."""
    out: list[str] = []
    fence: str | None = None
    for line in lines:
        if fence is None:
            m = _FENCE_LINE_RE.match(line)
            if m:
                fence = m.group(1)
            elif _HEADING_LINE_RE.match(line) and line.strip("# \t"):
                line = line.replace("#", "\\#", 1)
        elif re.fullmatch(rf" {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*", line):
            fence = None
        out.append(line)
    return "\n".join(out).strip("\n")


def _ask_headline(entry: dict, vmap: dict[str, dict]) -> str:
    """The ask's heading: the restatement's, else the entry's headline, its
    grade left off; for an owed-after action whose criterion holds no
    `owed_act`, the criterion named by its area and its owed-after in full,
    which plan_loop.py shortened before 0.10.178."""
    if entry.get("restated"):
        return entry["restated"]["headline"]
    m = _OWED_HEADLINE_RE.match(entry.get("headline") or "")
    item = vmap.get(m.group("vid")) if m else None
    if item and item.get("owed_after"):
        area = f" ({item['area']})" if item.get("area") else ""
        return _collapse(f"Settle {m.group('vid')}{area} after {item['owed_after']}")
    return entry["headline"]


def _for_planned(entry: dict, key: str) -> bool:
    """Whether the entry comes to the operator because the slice its `for`
    names is planned or running (`_for_route`), not for its kind."""
    return key == "operator:action" and entry.get("kind") != "action"


def _ask_lead(entry: dict, place: str, key: str, words: str) -> str | None:
    """What an entry that comes to the operator for a reason of its own is
    said as, before its body: one the wrap-up did not reach, one nobody
    routed, one for a later slice. An entry a wrap-up left out of the
    landing was given opens with what the run loop noted on it
    (`wrap_up_dropped`) wherever it is, and in the wrap-up's place that
    stands for the lead that says no wrap-up reached it."""
    target = (effective_labels(entry) or {}).get("for")
    # The last of the two history notes: a landing of the left-out wrap-up's
    # work (LANDED, the fixes pass) after the note that it was left out
    # makes that note history.
    dropped = next((n for n in reversed(entry.get("notes") or [])
                    if n.get("history") in (DROPPED, LANDED)), None)
    if dropped is not None and dropped.get("history") == LANDED:
        dropped = None
    if dropped is not None:
        said = ("**Reached, not landed.**" if dropped.get("reached")
                else "**Not landed.**")
        if place == "For the wrap-up":
            asked = words.removeprefix("the wrap-up — ")
            said += f" The table gave this entry to the wrap-up ({asked})."
        said += " " + _prose(dropped["text"])
        if place == "For the wrap-up":
            return said
        rest = _ask_lead({**entry, "notes": []}, place, key, words)
        return said + (f"\n\n{rest}" if rest else "")
    if place == "For the wrap-up":
        asked = words.removeprefix("the wrap-up — ")
        return (f"**Not reached.** The table gave this entry to the wrap-up ({asked}), "
                "and no wrap-up reached it: nobody has looked at it since its author.")
    if place == "Unlabelled":
        return "**Unlabelled.** The entry carries no labels, so nothing routed it."
    if key == "operator:held":
        return f"**For slice {target}**, which no folder holds yet."
    if _for_planned(entry, key):
        return (f"**For slice {target}**, which is planned or running: its run never "
                "reads slice.md again.")
    return None


def _ask_proposal(entry: dict, key: str) -> str | None:
    """The proposal a block other than an action's or a decision's with its
    options carries: the entry's own, or — where the table brought the entry
    for a reason its author did not state — the one that reason makes; an
    entry for a slice not created yet is proposed to be held for it, and
    Pilot defers it to that slice's task."""
    lab = effective_labels(entry) or {}
    own = entry.get("proposal")
    if key == "operator:held":
        hold = f"Hold it for slice {lab.get('for')}, which is not created yet."
        return f"{hold} The author proposes: {own}" if own else hold
    if own:
        return own
    if key == "card:table":
        return (f"Card it for {lab.get('repo')}: the fix lives there, and this slice "
                "did not touch it.")
    if _for_planned(entry, key):
        return f"Add a phase to slice {lab.get('for')}'s plan, or rule on its run."
    return None


def _section(entry: dict) -> list[str]:
    """The paragraphs of the entry's section, the current story told once:
    the body, an action's proposal, the consequence, the criteria an action
    settles and the provenance — each the restatement's where it gives one,
    else the author's. No note: every note is the record's, and what one
    changed is the restatement's to say."""
    told = entry.get("restated") or {}
    paras = [_prose(told.get("body") or entry.get("body") or [])]
    proposal = entry.get("proposal")
    if entry.get("kind") == "action" and proposal and not _OWED_PROPOSAL_RE.match(proposal):
        paras.append(f"**Proposal:** {proposal}")
    consequence = told.get("consequence") or entry.get("consequence")
    if consequence and not _OWED_CONSEQUENCE_RE.match(consequence):
        paras.append(f"**Consequence:** {consequence}")
    if settles := _settles_line(entry):
        paras.append(settles)
    provenance = _provenance(told) or _provenance(entry)
    if provenance:
        paras.append(f"**Provenance:** {provenance}")
    return [p for p in paras if p and p.strip()]


def _ask(entry: dict, place: str, key: str, words: str,
         vmap: dict[str, dict]) -> dict:
    """The entry as an ask of the document, in asks.py's shape: the block
    by kind — an action's with its options and check, a decision's with
    its options and the one recommended, any other a decision on its
    proposal, or a question where nobody proposed anything — and above it
    the section (`_section`), opening with what a reason of the table's own
    says. The id is the entry's, so the answers come back to it."""
    kind = entry.get("kind")
    lead = _ask_lead(entry, place, key, words)
    paras = ([lead] if lead else []) + _section(entry)
    ask: dict = {"id": entry["id"], "headline": _ask_headline(entry, vmap),
                 "body": "\n\n".join(paras) or "The entry has no body."}
    if kind == "action":
        ask["kind"] = "action"
        for field in ("options", "check", "due"):
            if entry.get(field):
                ask[field] = entry[field]
    elif kind == "decision" and entry.get("options"):
        ask.update(kind="decision", options=entry["options"])
        if entry.get("recommend"):
            ask["recommend"] = entry["recommend"]
    elif (said := _ask_proposal(entry, key)) is not None:
        ask.update(kind="decision", proposal=said)
    else:
        ask["kind"] = "question"
    return ask


def card_view(slice_dir: Path | str, ids: list[str]) -> str:
    """The card each named entry files once its card request is agreed:
    the section's heading as the card's summary, on the first line, then
    its body as the card's description — the text the operator agreed to,
    as the document showed it. Several are separated by a `---` line."""
    store = _read_store(slice_dir)
    vmap = _verification(slice_dir)
    cards = []
    for eid in ids:
        cards.append(asks_document.escape_tags(_card_text(_find(store, eid), vmap)))
    return "\n\n---\n\n".join(cards)


# What a document's summary says it holds, by the place its asks come from.
SUMMARY_WORDS = {"Comes to you": "what is yours to rule or to do",
                 "Card requests": "the cards asked for",
                 "For the wrap-up": "what no wrap-up reached",
                 "Unlabelled": "what nobody routed"}


def _shipped(slice_dir: Path | str) -> list[str]:
    """The phases plan.md stamps done, `P3 <title>` each, in plan order."""
    try:
        text = (Path(slice_dir) / "plan.md").read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.split("\n"):
        m = PHASE_RE.match(line)
        if m and re.search(r"✅\s*DONE\b", m.group(2)):
            title = re.sub(r"\s*✅\s*DONE\b.*$", "", m.group(2)).strip()
            out.append(f"P{m.group(1)} {title}")
    return out


def _wrap_up_said(store: dict) -> str | None:
    """What the wrap-up settled, in a line: the entries it fixed, a commit
    each, and those it folded into later slices."""
    fixed, folded = [], []
    for entry in store["entries"]:
        strike = entry.get("strike") or {}
        if not _WRAP_UP_BY_RE.match(_collapse(strike.get("by"))):
            continue
        if strike.get("reason", "").startswith("folded into"):
            folded.append(entry["id"])
        elif strike.get("commit"):
            fixed.append(entry["id"])
    said = []
    if fixed:
        said.append(f"fixed {_join(fixed)}, a commit each")
    if folded:
        said.append(f"folded {_join(folded)} into later slices")
    return f"**The wrap-up** {' and '.join(said)}." if said else None


def _context(store: dict) -> list[str]:
    """The paragraphs before the first ask: those the session gave
    (`render --context`) and nothing else. The document opens on its asks;
    the run, what shipped and what the wrap-up settled are the record's
    (`_account`)."""
    return [_prose(p.split("\n")) for p in store.get("context") or []]


def _account(store: dict, slice_dir: Path | str) -> list[str]:
    """The run's account under the record's header, a paragraph each: what
    shipped, and what the wrap-up settled."""
    paras = []
    shipped = _shipped(slice_dir)
    if shipped:
        paras.append("**What shipped.** " + "; ".join(shipped) + ".")
    wrap_up = _wrap_up_said(store)
    if wrap_up:
        paras.append(wrap_up)
    return paras


def _document(store: dict, slice_dir: Path | str) -> dict | None:
    """The close-out as an asks.py store, rendered to close-out.md: one ask
    per entry that comes to the operator, is a card request, or waits for a
    wrap-up that did not reach it or for labels nobody gave — None when
    there is none."""
    vmap = _verification(slice_dir)
    entries, present = [], []
    for place, items in _placed(store, slice_dir, live_only=True):
        if place not in ASKED or not items:
            continue
        present.append(place)
        entries += [_ask(entry, place, key, words, vmap) for entry, key, words in items]
    if not entries:
        return None
    num, name = _slice_title(store, slice_dir)
    doc: dict = {"title": f"Close-out of slice {num} — {name}" if name
                 else f"Close-out of slice {num}"}
    if len(entries) > 1:
        doc["summary"] = store.get("summary") or (
            f"Slice {num}'s close-out: " + _join([SUMMARY_WORDS[p] for p in present]))
    if store.get("step"):
        doc["step"] = store["step"]
    context = _context(store)
    if context:
        doc["context"] = context
    doc["entries"] = entries
    return doc


def _record(store: dict, slice_dir: Path | str) -> str:
    """close-out-record.md, the record attached to the document: the run
    header; what the operator ruled and what was done on it; what is asked
    and open; what the table closed, with its ground; and the record — the
    run's events, then every entry struck."""
    num, name = _slice_title(store, slice_dir)
    out = [f"# Close-out record — slice {num} — {name}" if name
           else f"# Close-out record — slice {num}", "",
           *_wrap(asks_document.escape_tags(_header(slice_dir)))]
    for para in _account(store, slice_dir):
        out += ["", *_wrap(asks_document.escape_tags(para))]
    closed = store.get("closed")
    if closed:
        said = closed.get("words") or (f"by {closed['by']}" if closed.get("by") else "")
        out += ["", *_wrap(asks_document.escape_tags(
            f"Closed: {closed['date']}" + (f" — {_collapse(said)}" if said else "")))]
    placed = dict(_placed(store, slice_dir))
    # the table's reason for a card its author proposes: its section carries no note
    reason = {e["id"]: w for items in placed.values() for e, key, w in items
              if key == "card:author"}
    ruled = sorted((e for e in store["entries"] if _ruled(e)), key=_id_key)
    asked = [e for place in ASKED for e, _, _ in placed[place] if not _ruled(e)]
    sections = dict(zip(RECORD_SECTIONS, (
        [_render_entry(e, "ruled", reason.get(e["id"])) for e in ruled],
        [_render_entry(e, "asked", reason.get(e["id"])) for e in asked],
        [_render_entry(e, "closed", w) for e, _, w in placed["Closed"]],
        [_render_entry(e, "record", None) for e, _, _ in placed["Record"] if not _ruled(e)],
    ), strict=True))
    for title, blocks in sections.items():
        if blocks:
            out += ["", f"## {title}"]
            for block in blocks:
                out += ["", block]
    return "\n".join(out) + "\n"


def show_view(slice_dir: Path | str, ids: list[str] | None = None) -> str:
    """Entries in full — body, every note, Proposal, the options, check and
    due, Consequence, Triage, Provenance, Route, the ruling: what the
    document and the record cut short, for the wrap-up, the continuation
    and a card filing to read. The named ids in the order given, struck ones
    too; without ids every live entry, under its place's `## ` line."""
    store = _read_store(slice_dir)
    if ids:
        touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
        entries = [_find(store, eid) for eid in ids]
        return "\n\n".join(_render_entry(e, "full", route(e, touched, stages)[1])
                            for e in entries)
    out: list[str] = []
    for place, items in _placed(store, slice_dir, live_only=True):
        if not items:
            continue
        out.append(f"## {place}")
        out += [_render_entry(entry, "full", words) for entry, _, words in items]
    return "\n\n".join(out) or "no live entries"


# -- fold: an entry into a later slice's slice.md or incoming_rulings.md ----------

FOLD_INTRO = ("Slice {own}'s close-out, entry {eid}, verbatim (`close_out.py show`, "
              "{date}; report `{report}`):")
# A fold into incoming_rulings.md is a bullet that opens with the same words,
# from the sender: the plan loop's log names the slice a ruling comes from by
# them (plan_loop.RULING_FROM_RE).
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
        own_m = re.match(r"(\d+)_", here.name)
        own = own_m.group(1) if own_m else here.name
        if own_m and number == int(own):
            raise ReportError(f"{named} is the report's own slice: an entry folds into "
                              "another slice, still to run")
        root = _slices_root(here)
        if root is None:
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
        written = re.match(r"(\d+)_", folder.name).group(1)
        stage = _stage(folder)
        if stage == "planned":
            raise ReportError(f"slice {written} is planned or running, and its run never "
                              "reads slice.md again: add a phase or rule on its run — "
                              "nothing was folded")
        planning = stage == "planning"
        spec_root = root.parent
        path = folder / (INCOMING_RULINGS if planning else "slice.md")
        rel = path.relative_to(spec_root)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            if not planning:
                raise ReportError(f"{rel} does not exist: slice {written} has no slice.md "
                                  "to fold into — nothing was folded") from None
            data = b""
        except OSError as e:
            raise ReportError(f"{rel} is unreadable: {e}") from None
        held = [(rel, data)]
        if planning:
            plan_path = folder / "plan.md"
            try:
                held.append((plan_path.relative_to(spec_root), plan_path.read_bytes()))
            except OSError as e:
                raise ReportError(f"{plan_path.relative_to(spec_root)} is unreadable: "
                                  f"{e}") from None
        for where, raw in held:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise ReportError(f"{where} is not UTF-8 — nothing was folded") from None
            if _folded_already(text, own, eid, here.name):
                raise ReportError(f"{where} holds this fold already — slice {own}'s entry "
                                  f"{eid}; nothing was folded")
        intro = _fold_intro(own, eid, day, str((here / REPORT_NAME).relative_to(spec_root)),
                            bullet=planning)
        shown = show_view(slice_dir, [eid]).rstrip("\n").split("\n")
        # Under a bullet, the quote is indented as its continuation lines are,
        # and follows its intro with no blank line between.
        indent, gap = ("  ", "\n") if planning else ("", "\n\n")
        quoted = "\n".join(f"{indent}> {line}" if line.strip() else f"{indent}>"
                           for line in shown)
        head = data.rstrip(b"\n")
        path.write_bytes((head + b"\n\n" if head.strip() else b"")
                         + f"{intro}{gap}{quoted}\n".encode())
    # A ruled entry is recorded as the continuation records every ruling — a
    # `rule`, its commit pushed first; an entry without one takes a strike.
    report = shlex.quote(str(report_path(slice_dir)))
    if ruled:
        then = "commit and push it, then"
        record = (f"close_out.py rule {report} {eid} "
                  f'--did "folded into slice {written}" --commit <sha>')
    else:
        then = "commit it, then"
        record = (f"close_out.py strike {report} {eid} "
                  f'--reason "folded into slice {written}" --commit <sha> --by <you>')
    add = ["git", "-C", str(spec_root), "add", "--", str(rel)]
    try:
        result = subprocess.run(add, capture_output=True, text=True,
                                timeout=GIT_ADD_TIMEOUT,
                                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        failed = None if result.returncode == 0 else (
            result.stderr.strip() or f"exit {result.returncode}")
    except subprocess.TimeoutExpired:
        failed = f"it did not answer within {GIT_ADD_TIMEOUT}s"
    except OSError as e:
        failed = str(e)
    if failed:
        raise ReportError(f"folded {eid} into {rel}, but staging it failed — "
                          f"`{shlex.join(add)}`: {failed}. The fold stays in {path.name}, "
                          f"unstaged: stage it by name, {then}: {record}")
    return f"folded {eid} into {rel} (staged) — {then}: {record}"



def _write_if_changed(path: Path, text: str) -> None:
    """Write `text`, left alone when the file already holds those bytes.
    Called under the lock."""
    try:
        old = path.read_text(encoding="utf-8")
    except OSError:
        old = None
    if old != text:
        _write_atomic(path, text)


def record_path(slice_dir: Path | str) -> Path:
    return Path(slice_dir) / RECORD_NAME


def _answered(path: Path) -> list[str]:
    """The ids of the blocks of a close-out.md that carry answer lines: one
    Pilot wrote back, which is never rendered over. None of them in a file
    that is missing or is no document Pilot reads."""
    try:
        blocks = asks_document.read_back(path.read_text(encoding="utf-8"))
    except (OSError, asks_checks.AskError):
        return []
    return [bid for bid, block in blocks.items() if block["lines"]]


def render_report(slice_dir: Path | str, *, step: str | None = None,
                  summary: str | None = None,
                  context: list[str] | None = None) -> str:
    """Write the record, close-out-record.md, and the document,
    close-out.md, through asks_document.py (`_document`): the asks, or — with none —
    no document, an unanswered one left from an earlier render removed. A
    document Pilot wrote back, its answers in it, is never rendered over:
    the record alone is written. `step`, `summary` and `context` set the
    document's own fields in the store, for this render and every later
    one; an empty one removes it. A ReportError names the entries Pilot
    would refuse, the record written. Returns a line saying what was
    written."""
    with _locked(slice_dir):
        store = _load(slice_dir)
        before = _dump(store)
        for key, value in (("step", step), ("summary", summary)):
            if value is not None:
                if _collapse(value):
                    store[key] = _collapse(value)
                else:
                    store.pop(key, None)
        if context is not None:
            paragraphs = [c.strip() for c in context if c.strip()]
            if paragraphs:
                store["context"] = paragraphs
            else:
                store.pop("context", None)
        store.pop("rendered", None)
        if _dump(store) != before:
            _save(slice_dir, store)
        _write_if_changed(record_path(slice_dir), _record(store, slice_dir))
        report = report_path(slice_dir)
        answered = _answered(report)
        if answered:
            return (f"{RECORD_NAME} written; {REPORT_NAME} left as Pilot wrote it back "
                    f"(answers on {', '.join(answered)}): `absorb` reads it")
        doc = _document(store, slice_dir)
        if doc is None:
            if report.exists():
                report.unlink()
            return f"{RECORD_NAME} written; nothing to ask, so no {REPORT_NAME}"
        try:
            text = asks_document.render(doc)
        except asks_checks.AskError as e:
            raise ReportError(f"{REPORT_NAME} cannot be rendered: {e}\nCorrect each entry "
                              "it names (`amend`), then render again.") from None
        _write_if_changed(report, text)
        return (f"{RECORD_NAME} and {REPORT_NAME} written: "
                f"{_plural(len(doc['entries']), 'ask')}")


# -- the run header ------------------------------------------------------------

def _fmt_ts(value, day_of: str | None = None) -> str | None:
    """`2026-08-14 19:49`, or `23:53` when the day equals `day_of`."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    day = dt.strftime("%Y-%m-%d")
    hm = dt.strftime("%H:%M")
    return hm if day_of == day else f"{day} {hm}"


# The stages of a run whose names in `run_phase` are not the operator's.
_STAGE_SAID = {"phases": "its phases", "sweep": "the full test run",
               "review": "the slice review", "wrap-up": "the wrap-up",
               "docs": "the doc phase", "delivery": "delivery",
               "acceptance": "acceptance"}


def run_header(state: dict, slice_dir: Path | str | None = None) -> str:
    """The `Run:` line from a run loop state.json — each piece only when
    the state carries it. `slice_dir` is read for one fact state.json does
    not carry: a bailout.json beside it (unlinked at the start of every run)
    means the run stopped in the stage `run_phase` names."""
    bits: list[str] = []
    start = _fmt_ts(state.get("created_at"))
    if start:
        end = _fmt_ts(state.get("updated_at"), day_of=start[:10])
        bits.append(f"{start} → {end}" if end else start)
    known = list(state.get("known_phases") or [])
    if known:
        # the run's split phases are appended too, kept apart from
        # `appended_phases` in Refactoring's record (`refactor`)
        split = state.get("refactor") if isinstance(state.get("refactor"),
                                                    dict) else {}
        appended = [p for p in [*(state.get("appended_phases") or []),
                                *(split.get("phases") or {})] if p in known]
        phrase = _plural(len(known), "phase")
        if appended:
            phrase += (f" ({len(known) - len(appended)} planned, "
                       + ", ".join(f"P{p}" for p in appended) + " appended)")
        bits.append(phrase)
    if isinstance(state.get("bailouts"), list):
        bailouts = state["bailouts"]
        phrase = _plural(len(bailouts), "bail-out")
        questions = sum(1 for b in bailouts
                        if isinstance(b, dict) and b.get("question"))
        if questions:
            phrase += f" ({_plural(questions, 'operator question')})"
        bits.append(phrase)
    wrap_up = state.get("wrap_up")
    outcome = wrap_up.get("outcome") if isinstance(wrap_up, dict) else None
    if outcome in ("landed", "left_out"):
        bits.append("wrap-up landed" if outcome == "landed"
                    else "wrap-up left out")
    doc = state.get("doc_phase")
    # An older plugin ran the ladder of a project with no doc phase for the
    # wrap-up, marked `writer: false`: that is no doc phase done.
    if isinstance(doc, dict) and doc.get("stage") and doc.get("writer", True):
        stage = doc["stage"]
        bits.append("doc phase done" if stage == "done"
                    else f"doc phase at stage {stage}")
    held = state.get("delivery")
    # the fixes pass delivers behind the run, in rounds of its own
    rounds = [rnd for rnd in (held.get("rounds") if isinstance(held, dict)
                              else None) or [] if not rnd.get("pass")]
    if rounds:
        bits.append(_plural(len(rounds), "delivery", "deliveries"))
    if isinstance(state.get("test_rounds"), int):
        bits.append(_plural(state["test_rounds"], "acceptance round"))
    run_phase = state.get("run_phase")
    if run_phase and run_phase != "done":
        bailed = bool(slice_dir
                      and (Path(slice_dir) / "bailout.json").exists())
        # A pre-0.9.28 state literally carrying "bailed" says it already;
        # a stage plus the file reads `run bailed in the doc phase`.
        stage = _STAGE_SAID.get(run_phase, run_phase)
        bits.append(f"run bailed in {stage}"
                    if bailed and run_phase != "bailed"
                    else f"run in {stage}" if run_phase in _STAGE_SAID
                    else f"run {run_phase}")
    return "Run: " + (" · ".join(bits) if bits else "(no run record)")


def stamp_header(slice_dir: Path | str) -> str:
    """Render, and return the run header — raising ReportError, before
    anything is written, when the slice holds no readable state.json."""
    state_path = Path(slice_dir) / "state.json"
    try:
        state = json.loads(state_path.read_text())
    except (OSError, json.JSONDecodeError):
        raise ReportError(f"{state_path} is missing or unreadable — nothing "
                          "to stamp from") from None
    render_report(slice_dir)
    return run_header(state, slice_dir)



def author_problems(entry: dict) -> list[str]:
    """What an author owes by the entry's kind, beyond its labels: an action
    and an improvement their proposal; a decision its options, two or more,
    and the one it would recommend, in place of a proposal; an improvement
    whose headline is a question is a decision; and the block's fields as
    their kinds take them (`_ask_problems`)."""
    kind = entry.get("kind") or ""
    article = f"a{'n' if kind[:1] in 'aeiou' else ''}"
    found: list[str] = []
    if kind in PROPOSAL_KINDS and not _collapse(entry.get("proposal")):
        found.append(f"{article} {kind} needs --proposal: {PROPOSAL_HELP}")
    if kind == "decision":
        if not entry.get("options"):
            found.append("a decision needs its --option lines, two or more — the label, "
                         "then a line saying what it costs — and the one it would "
                         "--recommend")
        elif not entry.get("recommend"):
            found.append("a decision needs --recommend: the label of the option you "
                         "would pick")
        if _collapse(entry.get("proposal")):
            found.append("a decision takes no --proposal: what you would pick is its "
                         "--recommend, and why goes in that option's line or the body")
    if kind == "improvement" and _collapse(entry.get("headline")).endswith("?"):
        found.append("a question in an improvement's headline makes it a decision: "
                     "append it as --kind decision, with its --option lines and the one "
                     "it would --recommend")
    if is_prerun(entry) and entry.get("check") is None:
        found.append("an action owed before the run needs --check: the fact that shows "
                     "it done, one of " + ", ".join(f"`{v}`" for v in checks.VOCABULARY)
                     + f" — `{checks.MANUAL}` where no check captures it; "
                     + checks.REPO_FORMS)
    return found + _ask_problems(entry)


# -- CLI --------------------------------------------------------------------

def _label_value(value: str) -> str:
    """A label value as the tool keeps it: lower-case, spaces and
    underscores as hyphens (`test gap`, `ordinary_condition`)."""
    return re.sub(r"[\s_]+", "-", value.strip().lower())


def _repo_value(value: str) -> str:
    """`--repo` as the tool keeps it: `none` in any case as REPO_NONE, a
    repository's name as given."""
    return REPO_NONE if _no_repo(value) else value


# The help strings are prompt text: `verb_usage("append", "note", "strike")`
# is rendered into every dispatch, and `relabel`'s into those that offer it.
LABEL_HELP = {
    "trigger": "what has to happen for the problem to show",
    "impact": "what is then experienced",
    "signal": "whether it then says so itself",
    "fix": "what is decided about the fix",
    "area": "sensitive: concurrency or timing, stored data, a wire contract, "
            "authentication or secrets",
    "repo": f"the repository the fix lives in, by its directory name; {REPO_NONE} for a "
            "fix or an event that lives in no repository, such as a manual act",
    "for": "the number of another slice that should take the entry — one still "
           "to run, or one the plan names that triage has not created yet, for "
           "which the operator is asked to hold it — never the slice being run; "
           "leave it out for an entry about this one. One already planned or "
           "running brings the entry to the operator, since that run never reads "
           "slice.md",
    "benefit": "improvement: who is better off",
    "felt": "improvement: when that is felt",
    "change": "improvement: whether it removes, adjusts or adds",
    "size": "improvement: what the change takes",
    "product-call": "improvement: whether it changes what a user of the product "
                    "sees or can do",
    "prevents": "improvement: the worst it would prevent",
}
LABEL_FLAG_ORDER = ("trigger", "impact", "signal", "fix", "area", "repo", "for",
                    "benefit", "felt", "change", "size", "product-call", "prevents")


def _add_label_args(p: argparse.ArgumentParser, relabel: bool = False) -> None:
    for label in LABEL_FLAG_ORDER:
        values = LABELS[label]
        help_ = LABEL_HELP[label]
        if relabel and label == "for":
            help_ += f". --for {FOR_CLEAR} clears it"
        kwargs: dict = {"dest": f"label_{label.replace('-', '_')}", "help": help_}
        if label == "repo":
            kwargs.update(metavar="NAME", type=_repo_value)
        elif values is None:
            kwargs["metavar"] = "SLICE"
        else:
            kwargs.update(choices=values, type=_label_value)
        p.add_argument(f"--{label}", **kwargs)


def _labels_from(args) -> dict:
    return {label: getattr(args, f"label_{label.replace('-', '_')}")
            for label in LABELS
            if getattr(args, f"label_{label.replace('-', '_')}", None) is not None}


def _add_ask_args(p: argparse.ArgumentParser) -> None:
    """The block's flags, `append`'s and `amend`'s: one definition each."""
    p.add_argument("--option", action="append", nargs="+", metavar=("LABEL", "LINE"),
                   help="a decision's option, or an answer an action asks for: the "
                        "label, then one line saying what it is or costs; repeat it "
                        "for each — a decision puts two or more")
    p.add_argument("--recommend", metavar="LABEL",
                   help="a decision: the label of the option you would pick — required "
                        "for a decision, in place of --proposal")
    p.add_argument("--check", action="append",
                   help="an action: the fact that shows it done — `env <NAME>`, `file "
                        "<repo>:<path>`, `origin <repo> <branch>:<path> contains <text>`, "
                        "`slice <NNN> completed`, or `manual` where none captures it; "
                        "repeat it for each fact. " + checks.REPO_FORMS + ", as in `file "
                        "../PilotApp:package.json`; one that is no existing directory is "
                        "refused. Never a commit or an environment. An action owed before "
                        "the run needs one")
    p.add_argument("--due", choices=DUES, type=_label_value,
                   help="what must not happen before the entry is dealt with: the "
                        "phase's merge, the test phase, the push, or the report's "
                        "close")


def _options_from(args) -> list | None:
    if args.option is None:
        return None
    for tokens in args.option:
        if len(tokens) > 2:
            raise ReportError(f"--option takes a label and one line, not {len(tokens)} "
                              f"words: quote each — {tokens!r}")
    return [tuple(tokens) for tokens in args.option]


def build_parser() -> tuple[argparse.ArgumentParser,
                            dict[str, argparse.ArgumentParser]]:
    """The CLI, plus its verbs by name — the second is what `verb_usage`
    renders a dispatch's verb block from, so the block and the CLI are one
    definition. `prog` is fixed: an importing script's argv[0] must not
    leak into the usage lines. Every verb's usage leads with its
    positionals (`_positionals_first`), in `--help` and error messages as
    in the dispatch block."""
    parser = argparse.ArgumentParser(prog="close_out.py",
                                     description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    slice_help = "the slice directory, or its close-out.md"
    id_help = "the entry's id, like B3"

    def verb(name: str, help_: str, entry: bool = False) -> argparse.ArgumentParser:
        # `help` is the line under the tool's own -h; `description`, the verb's -h
        p = sub.add_parser(name, help=help_, description=help_)
        p.add_argument("slice", metavar="<close-out.md>", help=slice_help)
        if entry:
            p.add_argument("id", metavar="<id>", help=id_help)
        return p

    verb("init", "create the store, if absent")

    sub.add_parser("labels", help="print what each label means")

    # `append`'s content flags, which `amend` takes too: one definition each.
    headline_help = ("one line, the claim itself — the ask, as the operator reads it: "
                     "a defect names its repo or component, an action is an "
                     "imperative, a decision asks its question, an improvement says "
                     "what it proposes")
    body_help = "entry body, or - for stdin"
    consequence_help = ("what an operator or user experiences if this stays as it is, "
                        "or none — the line the operator triages on")
    proposal_help = (f"{PROPOSAL_HELP}, in a ruling's words (card: … · fix now · "
                     "fold into <slice> · close · do it), one line of at most "
                     f"{asks_checks.PROPOSAL_MAX} characters — the operator reads it "
                     "with the headline and the Consequence; one that opens `card:` "
                     "makes a card request where the table would close the entry; "
                     "required for an action and an improvement, refused on a decision")
    provenance_help = ("witnessed | read, then role, phase, round, and the artifact "
                       "with the full record")
    severity_help = "the grade, where the entry has one"

    p = verb("append", "add one entry with its labels; prints its id")
    p.add_argument("--kind", choices=list(KINDS), type=_label_value,
                   help="what the entry is — it decides which of the labels "
                        "below the entry carries")
    p.add_argument("--section", help=argparse.SUPPRESS)
    p.add_argument("--headline", required=True, help=headline_help)
    p.add_argument("--body", required=True, help=body_help)
    p.add_argument("--consequence", required=True, help=consequence_help)
    p.add_argument("--proposal", help=proposal_help)
    _add_ask_args(p)
    p.add_argument("--provenance", help=provenance_help)
    p.add_argument("--by", help="who appends — role, phase and round")
    p.add_argument("--severity", choices=SEVERITIES, type=_label_value, help=severity_help)
    _add_label_args(p)
    # `--kind` is required unless the suppressed `--section` stands in for
    # it; the usage line an author reads says it is required.
    usage = " ".join(p.format_usage().removeprefix("usage:").split())
    p.usage = "%(prog)s" + re.sub(r"\[(--kind \{[^}]*\})\]", r"\1",
                                  usage.removeprefix(p.prog), count=1)

    verb("list", "ids, headlines and Consequence lines by kind")

    p = verb("note", "add a dated paragraph to one entry", entry=True)
    p.add_argument("--by", required=True, help="who notes — role and round")
    p.add_argument("--text", required=True, help="the note, or - for stdin")
    form = p.add_mutually_exclusive_group()
    form.add_argument("--replaces", metavar="PASSAGE",
                      help="this note takes the place of the entry's one note that holds "
                           "the passage, whose text stays as a history note")
    form.add_argument("--left", action="store_true",
                      help="the wrap-up: you looked at the entry and changed nothing — "
                           "the note says why, and is the entry's mark")
    p.add_argument("--clears", choices=CLEARABLE, type=_label_value,
                   help="the wrap-up, or the run-slice session with the operator's answer: "
                        "the entry holds the push, or the test phase, up no longer, for "
                        "the reason the note gives — a note of its own, without "
                        "--replaces or --left")
    p.add_argument("--unsettled", choices=CLEARABLE, type=_label_value,
                   help="the wrap-up, a code-writer on what a base's commit has already, "
                        "or once the wrap-up is over a phase's own role: the entry holds "
                        "that up, and is not one to fix "
                        "first: a commit of the slice holds what the push must not carry, "
                        "which none after it takes out, or the slice falls short of a "
                        "criterion worded right, which the test phase fails — a note of "
                        "its own, as --clears is")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("strike", "strike one entry, or replace its strike; prints its heading",
             entry=True)
    p.add_argument("--reason", required=True,
                   help="why — resolved/refuted names the commit and the re-run")
    p.add_argument("--by", help="who strikes, e.g. `wrap-up`")
    p.add_argument("--commit", help="the commit that resolved the entry")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("unstrike", "put an entry back whose strike does not hold; prints its heading",
             entry=True)
    p.add_argument("--by", required=True, help="who puts it back — role and round")
    p.add_argument("--reason", required=True,
                   help="what shows that the strike does not hold")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("amend", "correct a live entry: each field given replaces the entry's, "
                      "whose old text stays as a history note; prints its heading",
             entry=True)
    p.add_argument("--amended-by", required=True, help="who corrects it — role and round")
    p.add_argument("--note", required=True,
                   help="why: what was found that the entry said wrong, or - for stdin")
    p.add_argument("--replace", action="append", nargs=2, metavar=("OLD", "NEW"),
                   help="one passage of a field, for a small correction: OLD, which has to "
                        "stand exactly once in the headline, body, consequence, proposal, "
                        "provenance, options and check together, becomes NEW; repeat it "
                        "for each passage")
    p.add_argument("--by", help="who wrote the entry, where that is recorded wrong — "
                                "never who amends it")
    p.add_argument("--headline", help=headline_help)
    p.add_argument("--body", help=body_help)
    p.add_argument("--consequence", help=consequence_help)
    p.add_argument("--proposal", help=proposal_help)
    _add_ask_args(p)
    p.add_argument("--provenance", help=provenance_help)
    p.add_argument("--severity", choices=SEVERITIES, type=_label_value, help=severity_help)
    _add_label_args(p, relabel=True)
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("relabel", "give an entry its labels or correct them", entry=True)
    p.add_argument("--by", required=True, help="who relabels")
    p.add_argument("--note", required=True,
                   help="what was found that the labels now say, or - for stdin")
    p.add_argument("--kind", choices=list(KINDS), type=_label_value,
                   help="the corrected kind; the id stays")
    _add_label_args(p, relabel=True)
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")
    p.add_argument("--dry-run", action="store_true",
                   help="print the note and the route the entry would take, and "
                        "write nothing")

    p = verb("restate", "give an entry the section the document shows for it, in place "
                        "of its author's text, which the record keeps", entry=True)
    p.add_argument("--by", required=True, help="who restates")
    p.add_argument("--headline", required=True,
                   help="the section's heading: the ask, as the operator reads it")
    p.add_argument("--body", required=True,
                   help="the story as it stands, told once — for a card request the "
                        "card's text, for a word request the exact edit and the rule; "
                        "or - for stdin")
    p.add_argument("--consequence", help="the Consequence line, where the story changed it; "
                                         "left out, a previous restatement's stays")
    p.add_argument("--provenance", help="the Provenance line, where you witnessed or read "
                                        "it anew: " + provenance_help + "; left out, a "
                                        "previous restatement's stays")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("propose", "give an entry its proposal, or replace it", entry=True)
    p.add_argument("--by", required=True, help="who proposes")
    p.add_argument("--text", required=True,
                   help="what Agree does, in a ruling's words, one line of at most "
                        f"{asks_checks.PROPOSAL_MAX} characters, or - for stdin")
    mark = p.add_mutually_exclusive_group()
    mark.add_argument("--card", dest="mark", action="store_const", const="card",
                      help="the wrap-up asks for a card, the entry restated as the card; "
                           "it becomes a card request")
    mark.add_argument("--word", dest="mark", action="store_const", const="word",
                      help="the wrap-up asks for the operator's word on an edit a rule of "
                           "the project reserves for them, the entry restated as the exact "
                           "edit and the rule; the entry comes to them")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("fold", "append an entry verbatim to the slice it is for — to its slice.md "
                     "while it is still unplanned, as a bullet to its incoming_rulings.md "
                     "once its preparer seeded its plan.md (its requirements put, or its "
                     "plan loop running before its first phase); refused for one planned "
                     "or running — and stage that file; prints what records it after its "
                     "commit: the rule for an entry that holds a ruling, its commit "
                     "pushed first; the strike otherwise", entry=True)
    p.add_argument("--into", metavar="SLICE",
                   help="the slice to fold it into, by its number (12, 012 or "
                        "012_slug), in place of the one its for label names")
    p.add_argument("--date", help="YYYY-MM-DD, the date the fold's first line "
                                  "carries; today when omitted")

    p = verb("worklist", "what waits for the wrap-up, with what is asked of each, and "
                         "what is owed before the push and before the test phase")
    p.add_argument("--fixes", action="store_true",
                   help="what the fixes pass takes instead: every entry marked fix now "
                        "whose ruling is not carried out, with the ruled change")

    p = verb("fix-now", "mark a ruled entry as one the fixes pass makes — the wrap-up "
                        "makes it, the driver gates, lands and records it", entry=True)
    p.add_argument("--by", required=True, help="who marks it — the continuation")
    p.add_argument("--change",
                   help="the ruled change, the ruling's words quoted, where the proposal "
                        "the ruling agreed to does not say it alone")
    basis = p.add_mutually_exclusive_group()
    basis.add_argument("--standing", metavar="WORDS",
                       help="Pilot's ruling of a request for the operator's word, taken on "
                            "the operator's standing word: the words of Pilot's note that "
                            "cite it, quoted as the note writes them")
    basis.add_argument("--word", metavar="ASK",
                       help="the answer in a later asks document, taken from its block: "
                            f"{WORD_REF}, relative to the slice folder; the entry's ruling "
                            "where it holds none; on a request for the operator's word "
                            "refused unless the block's by is a person's handle")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("show", "one or more entries in full — body, notes, labels, marks, the "
                     "ruling; without an id, every live entry")
    p.add_argument("ids", nargs="*", metavar="<id>", help=id_help)
    p.add_argument("--card", action="store_true",
                   help="the card each named entry files: the section's heading, then "
                        "its body")

    p = verb("render", "write close-out-record.md, and close-out.md — the document "
                       "Pilot reads — unless Pilot wrote it back")
    p.add_argument("--step", help="the plan task the brief names, as the document's "
                                  "`step`; kept for every later render")
    p.add_argument("--summary", help="what the document is about, in one line; kept")
    p.add_argument("--context", action="append", metavar="PARAGRAPH",
                   help="a paragraph the asks share, before the run's own — the slice "
                        "in two lines; repeat it for each; kept")

    p = verb("absorb", "read close-out.md, as Pilot wrote it back, into the store: each "
                       "block's answer lines into its entry's ruling")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("rule", "record what was done on an entry's ruling — strikes the entry; "
                     "a second rule replaces what was done", entry=True)
    p.add_argument("--did", required=True,
                   help="what was done: carded as <card>, fixed in <commit>, folded "
                        "into <slice>, closed")
    p.add_argument("--commit", help="the commit of what was done, on the upstream of the "
                                    "branch checked out in --repo — refused otherwise")
    p.add_argument("--repo", help="the repository the commit is in; the one holding the "
                                  "slice folder when omitted")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("settle", "settle a criterion owed after an operator's action — writes its "
                       "verdict into verification.json and strikes the action that waited "
                       "on it; a criterion settled already is settled again")
    p.add_argument("vid", metavar="<Vid>",
                   help="the criterion's id in verification.json, like V17")
    p.add_argument("--verdict", required=True, choices=SETTLE_VERDICTS,
                   help="what the criterion is, now that the action has happened")
    p.add_argument("--evidence", required=True, action="append",
                   help="the operator's words, or what was observed once the action had "
                        "happened, or - for stdin; repeatable, each added after the "
                        "evidence the criterion holds")
    p.add_argument("--rationale",
                   help="replaces the criterion's whole rationale; when omitted, "
                        "`Settled <verdict> after <owed_after>, <date>.` goes after the "
                        "rationale it holds, replacing it only where it is empty or a "
                        "one-sentence `Needs …` placeholder")
    p.add_argument("--by", help="who settles — signs the strike, and the note on an "
                                "action that still waits on another criterion")

    p = verb("close", "close the report once its answers are carried out: every live "
                      "entry struck, but one whose ruling nobody carried out")
    p.add_argument("--by", help="who closes — the continuation omits it, so the record "
                                "names no signer")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    for p in sub.choices.values():
        _positionals_first(p)
    return parser, sub.choices


def _positionals_first(p: argparse.ArgumentParser) -> None:
    """Set `p`'s usage to argparse's own line with the positionals moved
    from its tail to right after the verb, in their order — `strike
    <close-out.md> <id> --reason REASON …`. A custom usage already set
    (append's required `--kind`) is reordered the same way."""
    usage = " ".join(p.format_usage().removeprefix("usage:").split())
    shapes = {"?": "[{}]", "*": "[{} ...]"}
    tokens = [shapes.get(a.nargs, "{}").format(a.metavar)
              for a in p._actions if not a.option_strings]
    if not tokens:
        return
    tail = " " + " ".join(tokens)
    assert usage.startswith(p.prog) and usage.endswith(tail), usage
    rest = usage.removeprefix(p.prog).removesuffix(tail)
    p.usage = "%(prog)s" + tail + rest


def verb_usage(*verbs: str) -> str:
    """The named verbs as a dispatch carries them: each verb's usage line
    (one line, `-h` dropped) followed by one indented line per argument
    with its help, a positional labelled by its metavar. Rendered from the
    parser, so an agent handed this block has the argument shapes without a
    `--help` round trip and the block cannot say something the CLI does
    not. The positionals lead the line: an agent reads it as the call's
    shape, and argparse's positionals-last order had agents type a
    trailing `slice` literally and put the id before the report."""
    _, subs = build_parser()
    out: list[str] = []
    for verb in verbs:
        sub = subs[verb]
        usage = " ".join(sub.format_usage().removeprefix("usage:").split())
        out.append(usage.replace(" [-h]", ""))
        for action in sub._actions:
            # `slice` is the report path the dispatch line already names
            if action.dest in ("help", "slice") or not action.help \
                    or action.help == argparse.SUPPRESS:
                continue
            name = ", ".join(action.option_strings) or action.metavar or action.dest
            if isinstance(name, tuple):
                name = " ".join(name)
            out.append(f"    {name}: {action.help}")
    return "\n".join(out)


def labels_text() -> str:
    """The contract's `## The labels` section, verbatim, up to the next
    `## ` heading."""
    try:
        text = CONTRACT_DOC.read_text(encoding="utf-8")
    except OSError as e:
        raise ReportError(f"{CONTRACT_DOC} is unreadable: {e}") from None
    lines = text.split("\n")
    try:
        start = lines.index(LABELS_HEADING)
    except ValueError:
        raise ReportError(f"{CONTRACT_DOC} has no `{LABELS_HEADING}` "
                          "section") from None
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end]).rstrip("\n")


def _check_of(args) -> str | None:
    """`--check`, repeated, as the one value the entry keeps: the checks
    joined by `; `; None when not given, and empty to remove it."""
    given = getattr(args, "check", None)
    return None if given is None else checks.join(given)


def _run_repo(slice_dir: Path | str) -> Path | None:
    """The repo the slice's run starts from, which the repo of a check
    resolves against, found from where the slice folder is: the checkout
    beside the spec repo whose `.aiworkflowrc` names that spec repo, since an
    author's shell may stand in the spec repo or in a phase's worktree. Where
    several name it, the one this process stands in, else the first — each
    has the same siblings. Without one, the checkout this process stands in;
    None outside any."""
    cwd = Path.cwd()
    here = next((p for p in (cwd, *cwd.parents) if (p / ".git").exists()), None)
    slices = _slices_root(slice_dir)
    named: list[Path] = []
    if slices is not None:
        spec = slices.parent
        for rc in sorted(spec.parent.glob(f"*/{project_config.CONFIG_NAME}")):
            with contextlib.suppress(project_config.ConfigError, OSError):
                repo = project_config.load(rc.parent).spec_repo
                if repo is not None and repo.resolve() == spec:
                    named.append(rc.parent)
    return here if here in named or not named else named[0]


def _check_repos(slice_dir: Path | str, check: str | None) -> list[str]:
    """A `--check` as `append` and `amend` take it, where the repo of a
    `file` or `origin` check is no existing directory: it could never hold,
    and the run would stop as if the fact were missing (AIWF-324). A check
    not given is not looked at: an entry's own may have been written where
    the repo was there."""
    root = _run_repo(slice_dir) if check else None
    return [] if root is None else [f"--check: {fault}"
                                    for fault in checks.repo_problems(check, root)]


def _check_commit(slice_dir: Path | str, commit: str | None) -> None:
    """Refuse a `strike --commit` that no repository has, or that names no
    commit by its hash: it would close an entry on work nobody can look up.
    Each hash in it counts, since a fix can be two commits and stand beside its
    repository's name. The repositories are those of the run
    (state.json's `bases`), the spec repo, and every checkout beside one of
    them, since a slice elsewhere may have resolved the entry; without a run
    nothing says where to look. A commit a rebase has rewritten since passes,
    its object being there still."""
    if not _collapse(commit):
        return
    try:
        bases = json.loads((Path(slice_dir) / "state.json").read_text())["bases"]
    except (OSError, ValueError, KeyError, TypeError):
        return
    mine = [Path(root) for root in bases or () if (Path(root) / ".git").exists()]
    if not mine:
        return
    beside = [folder for where in dict.fromkeys(root.parent for root in mine)
              for folder in sorted(where.iterdir()) if (folder / ".git").exists()]
    named = re.findall(r"(?<!\w)[0-9a-fA-F]{7,40}(?!\w)", commit)
    lost = [sha for sha in named if not any(
        _git_check(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0
        for root in dict.fromkeys([*mine, slice_dir, *beside]))]
    if lost or not named:
        raise ReportError(
            f"--commit {_join(lost) if lost else commit}: "
            + (f"no commit of {_join([root.name for root in mine])} or of a repository "
               "beside them" if lost else "no commit's hash, of seven characters or more")
            + " — name the one that resolved the entry as `git log` has it, or strike "
              "without --commit where no commit did")


def _stdin_or(value: str) -> str:
    return sys.stdin.read() if value == "-" else value


# A phase id named as a whole token: `P4`, `P4's`, `(P4)` name P4; `P40`,
# `P4a` and `PilotApp` do not.
_PHASE_TOKEN_RE = re.compile(r"(?<!\w)P([A-Za-z0-9]+)(?!\w)")


def _unrun_phases(slice_dir: Path | str) -> set[str] | None:
    """The phase ids of plan.md, spelled as the plan spells them, that the
    running slice has not run yet: no `✅ DONE` stamp on the heading, and
    `pending` in state.json — or not in it yet, since the run loop creates a
    phase's state when it reaches it. None without a readable state.json:
    the plan loop, before any run."""
    folder = Path(slice_dir)
    try:
        state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(state, dict):
        return None
    phases = state.get("phases")
    if not isinstance(phases, dict):
        phases = {}
    try:
        plan = (folder / "plan.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    stamped: dict[str, bool] = {}
    for line in plan.split("\n"):
        m = PHASE_RE.match(line)
        if m:
            done = bool(re.search(r"✅\s*DONE\b", m.group(2)))
            stamped[m.group(1)] = stamped.get(m.group(1), False) or done
    unrun = set()
    for pid, done in stamped.items():
        ps = phases.get(pid)
        status = (ps.get("status") if isinstance(ps, dict) else None) or "pending"
        if not done and status == "pending":
            unrun.add(pid)
    return unrun


def unrun_phase_problems(slice_dir: Path | str, text: str | None, what: str,
                         for_label: str | None) -> list[str]:
    """Where a proposal names a phase of the running slice that has not run
    yet (`_unrun_phases`), one line per phase: nothing carries a proposal
    into a phase, so the fix wanted from it goes into its section of
    plan.md. An entry `for` another slice is not checked. The CLI's check
    only — the loops' text is not checked."""
    target = str(for_label or "").strip()
    if target and target.lower() != FOR_CLEAR:
        return []
    unrun = _unrun_phases(slice_dir)
    if not unrun:
        return []
    named = dict.fromkeys(m.group(1) for m in _PHASE_TOKEN_RE.finditer(text or ""))
    return [f"{what} names {p}, a phase of this run that has not run yet, and a "
            f"proposal never reaches a phase: write the fix you want from {p} into "
            f"{p}'s section of plan.md, in place, where its writer reads it, and give "
            f"the entry a proposal that leaves {p} out"
            for p in (f"P{pid}" for pid in named if pid in unrun)]


def _stored_for(slice_dir: Path, eid: str) -> tuple[bool, str | None]:
    """Whether the store holds entry `eid`, and its `for`. A missing store
    or entry is left to the command, which reports it."""
    try:
        entry = _find(_read_store(slice_dir), eid)
    except ReportError:
        return False, None
    return True, (effective_labels(entry) or {}).get("for")


def _append_cli(slice_dir: Path, args) -> str:
    if args.kind:
        kind = args.kind
    elif args.section:
        kind = _kind_of(args.section)
    else:
        raise ReportError("append needs --kind")
    labels = _labels_from(args)
    options = _options_from(args)
    body = _stdin_or(args.body)
    candidate = {"kind": kind, "headline": args.headline, "proposal": args.proposal}
    _set_ask_fields(candidate, options, args.recommend, _check_of(args), args.due)
    errors = check_labels(kind, labels, args.consequence, slice_dir)
    errors += author_problems(candidate)
    errors += _check_repos(slice_dir, _check_of(args))
    errors += _citations(args, body)
    errors += asks_checks.proposal_problems(_collapse(args.proposal), "--proposal")
    errors += unrun_phase_problems(slice_dir, args.proposal, "--proposal",
                                   labels.get("for"))
    if errors:
        raise ReportError("\n".join(errors))
    labels = normalise_for(labels, slice_dir)
    return append_entry(slice_dir, kind, args.headline, body,
                        consequence=args.consequence, provenance=args.provenance,
                        severity=args.severity, labels=labels,
                        proposal=args.proposal, by=args.by, options=options,
                        recommend=args.recommend, check=_check_of(args), due=args.due)


def _citations(args, body: str | None) -> list[str]:
    """An author's text, as `append` and `amend` take it, where it cites a
    line by its number (`asks_checks.citation_problems`, the rule
    `docs/spec-tree.md` § Citing a line); a field not given is not checked.
    The loops' path is not checked: a driver's text quotes tool output."""
    return asks_checks._cli_citations({
        "--headline": args.headline, "--body": body, "--consequence": args.consequence,
        "--proposal": args.proposal, "an --option": args.option})


def _refuse_citations(what: str, text: str) -> str:
    """`text` as given, refused where it cites a line by its number."""
    found = asks_checks.citation_problems(text, what)
    if found:
        raise ReportError("\n".join(found))
    return text


def _replace_citations(entry: dict, fields: dict) -> list[str]:
    """The citations a `--replace` brings into the fields it changes
    (`_replaced`), read in place, so that a fence round the passage counts;
    one the field held before is left, as an amend is checked on what it
    changes. The provenance and the check are not read, as `_citations`
    reads neither."""
    changed = {**entry, **{k: v for k, v in fields.items() if k != "provenance"}}
    if "body" in fields:
        changed["body"] = fields["body"].split("\n")
    was = _passage_texts(entry)
    found: list[str] = []
    for key, text in _passage_texts(changed).items():
        if key != ("check",):
            had = asks_checks.citation_problems(was.get(key), "--replace")
            found += [f for f in asks_checks.citation_problems(text, "--replace") if f not in had]
    return found


def _note_cli(slice_dir: Path, args) -> str:
    text = _stdin_or(args.text)
    # The operator's answer is theirs, whatever stands in it.
    if not operators_word({"by": args.by}):
        _refuse_citations("the note", text)
    flag = "--clears" if args.clears else "--unsettled" if args.unsettled else None
    if flag and (args.left or args.replaces is not None):
        raise ReportError(
            f"{flag} is a note of its own: write it without --left or --replaces. An "
            "entry on the work list still gets its mark, in a call beside this one; a "
            "clearing or an unsettling note already there needs no replacing, since the "
            "last one counts")
    if args.left:
        return leave_entry(slice_dir, args.id, args.by, text, date=args.date)
    if args.replaces is not None:
        replace_note(slice_dir, args.id, args.by, text, args.replaces, date=args.date)
        return f"{args.id} noted, the note before it kept as history"
    add_note(slice_dir, args.id, args.by, text, date=args.date, clears=args.clears,
             unsettled=args.unsettled)
    if args.unsettled:
        offer = ("to stop the slice, and offered no phase that fixes it"
                 if args.unsettled == "push" else
                 "to go on, for acceptance to fail the criterion")
        return (f"{args.id} noted, unsettled for the {args.unsettled}: the operator is "
                f"recommended {offer}")
    return f"{args.id} noted" + (f", cleared for the {args.clears}" if args.clears else "")


def _amend_cli(slice_dir: Path, args) -> str:
    body = None if args.body is None else _stdin_or(args.body)
    note = _stdin_or(args.note)
    proposal, check = args.proposal, _check_of(args)
    errors = _citations(args, body) + asks_checks.citation_problems(note, "--note")
    if args.replace:
        entry = _find(_read_store(slice_dir), args.id)
        fields, _ = _replaced(entry, args.replace)
        errors += _replace_citations(entry, fields)
        proposal, check = fields.get("proposal", proposal), fields.get("check", check)
    errors += _check_repos(slice_dir, check)
    if proposal is not None:
        errors += asks_checks.proposal_problems(_collapse(proposal), "--proposal")
        given = _labels_from(args).get("for")
        found, target = ((True, given) if given is not None
                         else _stored_for(slice_dir, args.id))
        if found:
            errors += unrun_phase_problems(slice_dir, proposal, "--proposal", target)
    if errors:
        raise ReportError("\n".join(errors))
    return amend_entry(slice_dir, args.id, amended_by=args.amended_by, note=note,
                       replace=args.replace or (), date=args.date,
                       by=args.by, headline=args.headline,
                       body=body,
                       consequence=args.consequence, proposal=args.proposal,
                       provenance=args.provenance, severity=args.severity,
                       labels=_labels_from(args), options=_options_from(args),
                       recommend=args.recommend, check=_check_of(args), due=args.due)


def _restate_cli(slice_dir: Path, args) -> str:
    body = _stdin_or(args.body)
    errors = asks_checks._cli_citations({"--headline": args.headline, "--body": body,
                                         "--consequence": args.consequence})
    if errors:
        raise ReportError("\n".join(errors))
    return restate_entry(slice_dir, args.id, args.by, args.headline, body,
                         consequence=args.consequence, provenance=args.provenance,
                         date=args.date)


def _propose_cli(slice_dir: Path, args) -> str:
    text = _refuse_citations("the proposal", _stdin_or(args.text))
    errors = asks_checks.proposal_problems(_collapse(text), "the proposal")
    found, target = _stored_for(slice_dir, args.id)
    if found:
        errors += unrun_phase_problems(slice_dir, text, "the proposal", target)
    if errors:
        raise ReportError("\n".join(errors))
    return propose_entry(slice_dir, args.id, args.by, text, date=args.date, mark=args.mark)


def main(argv=None) -> int:
    parser, _ = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "labels":
            print(labels_text())
            return 0
        slice_dir = slice_dir_of(args.slice)
        if not slice_dir.is_dir():
            print(f"Error: slice directory not found: {slice_dir}", file=sys.stderr)
            return 2
        command = args.command
        if command == "init":
            created = init_report(slice_dir)
            print(f"{'created' if created else 'exists'} {store_path(slice_dir)}")
        elif command == "append":
            print(_append_cli(slice_dir, args))
        elif command == "list":
            print(list_view(slice_dir))
        elif command == "note":
            print(_note_cli(slice_dir, args))
        elif command == "strike":
            _check_commit(slice_dir, args.commit)
            print(strike_entry(slice_dir, args.id, args.reason, by=args.by,
                               commit=args.commit, date=args.date))
        elif command == "unstrike":
            print(unstrike_entry(slice_dir, args.id, args.by, args.reason,
                                 date=args.date))
        elif command == "amend":
            print(_amend_cli(slice_dir, args))
        elif command == "relabel":
            print(relabel_entry(slice_dir, args.id, args.by, _stdin_or(args.note),
                                kind=args.kind,
                                labels=normalise_for(_labels_from(args), slice_dir),
                                date=args.date, dry_run=args.dry_run))
        elif command == "restate":
            print(_restate_cli(slice_dir, args))
        elif command == "propose":
            print(_propose_cli(slice_dir, args))
        elif command == "fold":
            print(fold_entry(slice_dir, args.id, into=args.into, date=args.date))
        elif command == "worklist":
            print(fixes_view(slice_dir) if args.fixes else worklist_view(slice_dir))
        elif command == "fix-now":
            print(fix_now_entry(slice_dir, args.id, args.by, change=args.change,
                                date=args.date, standing=args.standing, word=args.word))
        elif command == "show":
            if args.card and not args.ids:
                raise ReportError("show --card names the entries whose card it prints")
            print(card_view(slice_dir, args.ids) if args.card
                  else show_view(slice_dir, args.ids))
        elif command == "render":
            print(render_report(slice_dir, step=args.step, summary=args.summary,
                                context=args.context))
        elif command == "absorb":
            print("\n".join(absorb_report(slice_dir, date=args.date)))
        elif command == "rule":
            print(rule_entry(slice_dir, args.id, args.did, commit=args.commit,
                             date=args.date, repo=args.repo))
        elif command == "settle":
            print("\n".join(settle_criterion(slice_dir, args.vid, args.verdict,
                                             [_stdin_or(e) for e in args.evidence],
                                             rationale=args.rationale, by=args.by)))
        elif command == "close":
            n, stay = close_report(slice_dir, by=args.by, date=args.date)
            if stay:
                print(f"{_plural(n, 'entry', 'entries')} closed; the report stays "
                      f"open over {', '.join(stay)}, ruled and not carried out")
            else:
                print(f"closed, {_plural(n, 'entry', 'entries')} with it")
    except ReportError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
