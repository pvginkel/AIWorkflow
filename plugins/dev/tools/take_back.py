#!/usr/bin/env python3
"""What a wrap-up wrote in the slice's folder, taken back, and nothing else.

A wrap-up that is left out of the landing, or that a stop interrupted, and a
fixes pass that starts over have their writes in the close-out store and in
verification.json undone. They are not the only ones who write there: over a
stop the operator adds a phase with its criterion, enters an entry, strikes
another. So neither file goes back whole to where it stood before the session.

In the store the signature says whose a write is: the wrap-up signs `--by
wrap-up`, and whatever is signed otherwise, or by nobody, stays. So does one
thing it signed itself: what has an entry owed before the slice goes out. That
is about the slice's commits, which stand, and the hold reads it (owed.py). The
fix behind a strike of its own does not stand, nor what a clearing note may
rest on. So an entry that is owed without the two comes back live.
verification.json carries no signature, so the driver keeps what the session
left of the criteria (`left`), and one that says something else since was
changed by hand.

`store` and `criteria` are pure functions of a file before and now;
`take_store` and `take_criteria` apply them on disk. Stdlib only.
"""

import copy
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import close_out_store
from close_out_entry import DROPPED
from close_out_labels import CARRIES, LABELS, REQUIRED
from close_out_rulings import VERIFICATION_NAME, _dump_like, _verification_doc
from close_out_store import (
    CLEARABLE,
    ReportError,
    _load,
    _locked,
    _write_atomic,
    spend_ids,
    store_path,
)
from close_out_text import _collapse
from close_out_worklist import _WRAP_UP_BY_RE, OWED_ON, owed_of, standing_unsettled
from tail_prompts import WRAP_UP_LEFT_OUT_HEADLINE

# -- the store -----------------------------------------------------------------

# The fields of an entry whose value says who wrote it, and the proposal, whose
# writer stands beside it.
_SIGNED = ("strike", "restated", "wrap_up")
_PROPOSED = ("proposal", "proposal_by")

# What the note of an `amend` names, and the entry's fields under another name.
_AMENDED_RE = re.compile(r"amended \(([^)]*)\): ")
_AMENDED_AS = {"provenance": ("evidence", "author"), "severity": ("grade",),
               "proposal": _PROPOSED}

# A note someone wrote again keeps its writer; its text opens with who did it.
_REPLACED_RE = re.compile(r"note replaced by (.+?), \d{4}-\d{2}-\d{2} — was: ")

# The ids of a store that no longer reads.
_ID_IN_TEXT_RE = re.compile(r'"id":\s*"([A-Z]\d+)"')


def _ours(who: str | None) -> bool:
    return bool(_WRAP_UP_BY_RE.match(_collapse(who)))


def _ours_note(note: dict) -> bool:
    """Whether a note came with the wrap-up: one it signed, the mark a later
    mark of its own replaced, or the run loop's word that it was left out."""
    return _ours(note.get("by")) or note.get("history") in ("wrap-up", DROPPED)


def _labels_of(note: dict) -> dict:
    """What the note says became of the labels, `[old, new]` each, the kind
    among them: a relabel's, or an amend's."""
    return note.get("relabel") or note.get("labels") or {}


def _changed_with(note: dict) -> list[str | tuple[str, str]]:
    """The entry's unsigned fields the note says its writer changed, a label
    as `("labels", <its name>)`."""
    named = note.get("history") == "amend" and _AMENDED_RE.match(note["text"][0])
    fields = [field for name in named.group(1).split(", ") if name != "labels"
              for field in _AMENDED_AS.get(name, (name,))] if named else []
    if note.get("history") == "proposal":
        fields += _PROPOSED
    return fields + ["kind" if name == "kind" else ("labels", name)
                     for name in _labels_of(note)]


def _has_it_owed(note: dict) -> bool:
    """Whether the note changed one of the facts an entry is owed on before
    the push or Acceptance (`close_out_worklist._push_reasons`, `_test_reasons`)."""
    return bool(OWED_ON & _labels_of(note).keys()
                or "due" in _changed_with(note))


def _marks(entry: dict) -> list[dict]:
    """The notes that leave the entry unsettled (`note --unsettled`), those
    that are the last word on it. The run loop's, that the wrap-up was left
    out, carries such a mark on and is none."""
    written = {"notes": [note for note in entry["notes"]
                         if note.get("history") != DROPPED]}
    return [note for before in CLEARABLE
            if (note := standing_unsettled(written, before))]


def _labels_back(was: dict, now: dict, last: dict) -> tuple:
    """(the kind, the labels) an entry goes back to, label by label: what the
    wrap-up was the last to set as it `was`, and what anyone else has set
    since as it is. Where the two make no entry of one kind, a label set by
    hand under a kind the wrap-up gave it, both stay as they are."""
    ours = {key: mine for key, mine in last.items()
            if key == "kind" or isinstance(key, tuple)}
    if not any(ours.values()):
        return now["kind"], copy.deepcopy(now.get("labels"))
    if all(ours.values()):
        return was["kind"], copy.deepcopy(was.get("labels"))
    kind = was["kind"] if ours.get("kind") else now["kind"]
    had, have = was.get("labels") or {}, now.get("labels") or {}
    labels = {name: value for name in LABELS if (value := (
        had if ours.get(("labels", name)) else have).get(name)) is not None}
    if set(REQUIRED[kind]) <= labels.keys() <= set(CARRIES[kind]):
        return kind, labels
    return now["kind"], copy.deepcopy(now.get("labels"))


def _entry(was: dict, now: dict, owed: bool = False) -> dict:
    """An entry the store held already, `now`, less what the wrap-up wrote on
    it: each field it was the last to write as it `was`, and none of its
    notes. Given `owed`, the relabel or the amendment that has the entry owed
    stays, whole, and its mark that leaves the entry unsettled."""
    held, notes = was["notes"], now["notes"]
    gained, marks = notes[len(held):], _marks(now)
    goes = [_ours_note(note) and not (owed and (
        _has_it_owed(note) or any(note is mark for mark in marks)))
            for note in gained]
    last: dict = {key: _ours((now.get(key) or {}).get("by")) for key in _SIGNED
                  if now.get(key) != was.get(key)}
    if now.get("proposal") != was.get("proposal"):
        last.update(dict.fromkeys(_PROPOSED, _ours(now.get("proposal_by"))))
    for note, mine in zip(gained, goes, strict=True):
        last.update(dict.fromkeys(_changed_with(note), mine))
        if note.get("history") == "strike" and not now.get("strike"):
            last["strike"] = mine       # the note is all a strike taken off leaves
    back = copy.deepcopy(now)
    for key in (key for key, ours in last.items()
                if ours and key != "kind" and isinstance(key, str)):
        back.pop(key, None)
        if key in was:
            back[key] = copy.deepcopy(was[key])
    back["kind"], back["labels"] = _labels_back(was, now, last)
    back["notes"] = [
        copy.deepcopy(old if (m := _REPLACED_RE.match(new["text"][0]))
                      and _ours(m.group(1)) else new)
        for old, new in zip(held, notes, strict=False)
    ] + [copy.deepcopy(note) for note, mine in zip(gained, goes, strict=True)
         if not mine]
    return back


def _unsettled(entry: dict) -> dict:
    """An entry appended since, less what the wrap-up settled it with: its
    strike and its clearing notes, and what the run loop wrote of a leave-out
    that a stop cut short."""
    marks, back = _marks(entry), copy.deepcopy(entry)
    if _ours((entry.get("strike") or {}).get("by")):
        back["strike"] = None
    back["notes"] = [copy.deepcopy(note) for note in entry["notes"]
                     if note.get("history") != DROPPED and not (
                         _ours(note.get("by")) and (
                             note.get("clears") or (note.get("unsettled") and
                             not any(note is mark for mark in marks))))]
    return back


def _others_on(entry: dict) -> bool:
    """Whether anyone but the wrap-up wrote on an entry it appended."""
    strike = entry.get("strike")
    return bool(entry.get("ruling") or (strike and not _ours(strike.get("by")))
                or not all(map(_ours_note, entry["notes"])))


def _of_the_stage(entry: dict) -> bool:
    """Whether the entry, appended since, goes with the wrap-up: its own, and
    the run loop's event that it was left out, which is there only where a
    stop cut that leave-out short of its end."""
    return bool(_ours(entry.get("by")) or entry.get("left_out")
                or (entry["kind"] == "event" and entry["headline"].startswith(
                    WRAP_UP_LEFT_OUT_HEADLINE.partition("{")[0])))


def store(before: dict, now: dict,
          owed: Callable[[list[dict]], set[str]] = lambda entries: set()
          ) -> dict:
    """The store `now` less what the wrap-up wrote in it since `before`: every
    entry it had as `_entry` takes it back, one appended since kept without the
    wrap-up's strike and clearing notes, unless the wrap-up appended it and
    nobody else wrote on it, one no longer there not brought back. `owed` picks
    the ids of what is owed before the slice goes out. Each entry that is, once
    the wrap-up's strike and its clearing notes are off it, comes back so: with
    what has it owed, live, whoever appended it. The ids of the entries that go
    are spent: a stopped run's report has shown them."""
    stood = {entry["id"]: entry for entry in before["entries"]}
    live = {entry["id"]: _entry(stood[entry["id"]], entry, True)
            if entry["id"] in stood else _unsettled(entry)
            for entry in now["entries"]}
    due = owed(list(live.values()))
    entries, gone = [], []
    for entry in now["entries"]:
        eid = entry["id"]
        if eid in due:
            entries.append(live[eid])
        elif eid in stood:
            entries.append(_entry(stood[eid], entry))
        elif not _of_the_stage(entry) or _others_on(entry):
            entries.append(live[eid])   # the fix behind the strike did not land
        else:
            gone.append(eid)
    return spend_ids({**now, "entries": entries}, gone)


def take_store(slice_dir: Path | str, before: dict) -> list[str]:
    """The slice's store less what the wrap-up wrote in it since `before`
    (`store`), written. Returns the entries that stand otherwise than they did
    then. What it found to be owed before the push or Acceptance stays,
    since no other session reads the slice's commits for that. A store that no
    longer reads tells nothing apart, and is `before` again."""
    with _locked(slice_dir):
        try:
            now = _load(slice_dir)
            back = store(before, now, lambda entries: owed_of(slice_dir, entries))
        except ReportError:
            back = spend_ids(dict(before), _ID_IN_TEXT_RE.findall(
                store_path(slice_dir).read_text(errors="replace")
                if store_path(slice_dir).exists() else ""))
        close_out_store._save(slice_dir, back)
    stood = {entry["id"]: entry for entry in before["entries"]}
    return [entry["id"] for entry in back["entries"]
            if entry != stood.get(entry["id"])]


# -- the criteria --------------------------------------------------------------

def _items(doc: dict | None) -> dict[str, dict]:
    return {item["id"]: item for item in (doc or {}).get("items") or ()
            if isinstance(item, dict) and item.get("id")}


def reworded(before: dict | None, now: dict | None) -> dict[str, dict]:
    """The criteria both hold that `now` has otherwise, by id, each as `now`
    has it: read as the wrap-up's session ends, those it reworded."""
    was = _items(before)
    return {vid: item for vid, item in _items(now).items()
            if vid in was and item != was[vid]}


def left(before: dict | None, now: dict) -> dict:
    """What the wrap-up's session made of the criteria, read as it ends: those
    it `reworded`, those it `added`, each as it left it, and the ids of those
    it `removed`."""
    was, have = _items(before), _items(now)
    return {"reworded": reworded(before, now),
            "added": {vid: item for vid, item in have.items() if vid not in was},
            "removed": [vid for vid in was if vid not in have]}


class Taken(NamedTuple):
    """What became of the criteria as the wrap-up's were taken back: those
    `reworded`, by id, each as it stood until then and as it stands again;
    those that had been taken out and are `returned`; those it had added,
    which are `gone`; and the ids of those that came since and that nothing
    says whose are, which stay (`unknown`)."""
    reworded: dict[str, tuple[dict, dict]]
    returned: dict[str, dict]
    gone: dict[str, dict]
    unknown: list[str]


def criteria(before: dict, now: dict, session: dict | None = None
             ) -> tuple[dict, Taken]:
    """verification.json `now` less what the wrap-up made of the criteria
    since `before`, and what became of each. `session` is what its session
    left (`left`): a criterion that says something else since was changed by
    hand after it, and stays; so does one taken out or put back by hand.

    Without it, where the driver died with the session, nothing tells the two
    apart. Then every criterion worded otherwise goes back and every one that
    is missing comes back, since a slice ruled on fewer or other words than
    the plan's is the worse of the two errors; and one that came since stays."""
    was, have = _items(before), _items(now)
    if session is None:
        mine, out = reworded(before, now), [v for v in was if v not in have]
        gone, unknown = {}, [vid for vid in have if vid not in was]
    else:
        mine = {vid: item for vid, item in reworded(before, now).items()
                if session["reworded"].get(vid) == item}
        out = [vid for vid in session["removed"] if vid in was and vid not in have]
        gone = {vid: item for vid, item in have.items()
                if vid not in was and session["added"].get(vid) == item}
        unknown = []
    ids = [item.get("id") if isinstance(item, dict) else None
           for item in now["items"]]
    items = [was[vid] if vid in mine else item
             for vid, item in zip(ids, now["items"], strict=True) if vid not in gone]
    order = list(was)
    for vid in out:         # behind the nearest one before it that is there
        there = [item.get("id") if isinstance(item, dict) else None for item in items]
        at = next((there.index(other) + 1
                   for other in reversed(order[:order.index(vid)]) if other in there), 0)
        items.insert(at, was[vid])
    return {**now, "items": items}, Taken(
        {vid: (item, was[vid]) for vid, item in mine.items()},
        {vid: was[vid] for vid in out}, gone, unknown)


def take_criteria(slice_dir: Path | str, before: dict,
                  session: dict | None = None) -> Taken:
    """The slice's verification.json with what the wrap-up made of the
    criteria since `before` taken back (`criteria`), written the way the file
    is. Returns what became of each. A file that no longer reads is `before`
    again, every criterion of it `returned`."""
    with _locked(slice_dir):
        try:
            path, raw, now = _verification_doc(slice_dir)
        except ReportError:
            _write_atomic(Path(slice_dir) / VERIFICATION_NAME,
                          json.dumps(before, indent=2, ensure_ascii=False) + "\n")
            return Taken({}, _items(before), {}, [])
        back, taken = criteria(before, now, session)
        if back != now:
            _write_atomic(path, _dump_like(raw, back))
    return taken


# -- a file nobody can tell apart ----------------------------------------------

def unreadable(slice_dir: Path | str) -> str | None:
    """Why the store or verification.json, where it is there, cannot be read:
    the file and the parser's word. None where both can."""
    for path, read in ((store_path(slice_dir), _load),
                       (Path(slice_dir) / VERIFICATION_NAME, _verification_doc)):
        if path.exists():
            try:
                read(slice_dir)
            except ReportError as e:
                return str(e)
    return None
