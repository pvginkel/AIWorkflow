#!/usr/bin/env python3
"""The close-out report's store, `<slice>/close-out.json`: its files' names, the lock, the
load and the save, an entry as the store keeps it, what an author owes by its kind,
`append`, and the reads by headline and by kind.

Every read-modify-write of the store holds an exclusive flock on the slice
directory itself (no lock file lands in the spec repo's tree). A filesystem
that refuses the flock gets the write without it. Stdlib only.
"""

import contextlib
import fcntl
import json
import os
import re
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import asks
import asks_checks
import checks
from close_out_entry import _ID_RE, _headline_with_grade
from close_out_labels import KINDS, SECTIONS, SEVERITIES, _ordered_labels, tool_labels
from close_out_text import _MARKUP, _collapse, _lines

REPORT_NAME = "close-out.md"
RECORD_NAME = "close-out-record.md"
STORE_NAME = "close-out.json"
STORE_VERSION = 2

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

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class ReportError(Exception):
    """A precondition the caller must fix — no store, no such entry, a label
    the entry's kind does not take."""


def report_path(slice_dir: Path | str) -> Path:
    return Path(slice_dir) / REPORT_NAME


def store_path(slice_dir: Path | str) -> Path:
    return Path(slice_dir) / STORE_NAME


def record_path(slice_dir: Path | str) -> Path:
    return Path(slice_dir) / RECORD_NAME


def slice_dir_of(arg: Path | str) -> Path:
    """The slice directory a CLI argument names: itself, or — for the
    report's own path, which is what every dispatch hands an agent, or the
    store's — its parent. Resolved present or not, so the first call works
    before `init` too."""
    path = Path(arg)
    return path.parent if path.suffix in (".md", ".json") else path


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now_iso() -> str:
    """The time an entry is created (`created_at`): the process's local wall
    clock, offset-aware, as the loops write every time
    (`loop_basics._now_iso`)."""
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
