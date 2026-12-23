#!/usr/bin/env python3
"""What a wrap-up wrote in the slice's folder, taken back, and nothing else.

A wrap-up that is left out of the landing, or that a stop interrupted, and a
fixes pass that starts over have their writes in the close-out store and in
verification.json undone. They are not the only ones who write there: over a
stop the operator adds a phase with its criterion, enters an entry, strikes
another. So neither file goes back whole to where it stood before the session.

In the store the signature says whose a write is: the wrap-up signs `--by
wrap-up`, and whatever is signed otherwise, or by nobody, stays.
verification.json carries no signature, so the driver keeps which criteria the
session left reworded (`reworded`), and one that says something else since was
changed by hand.

`store` and `criteria` are pure functions of a file before and now;
`take_store` and `take_criteria` apply them on disk. Stdlib only.
"""

import copy
import json
import re
from pathlib import Path

from close_out import (
    _WRAP_UP_BY_RE,
    DROPPED,
    VERIFICATION_NAME,
    ReportError,
    _collapse,
    _dump_like,
    _load,
    _locked,
    _save,
    _verification_doc,
    _write_atomic,
)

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


def _ours(who: str | None) -> bool:
    return bool(_WRAP_UP_BY_RE.match(_collapse(who)))


def _ours_note(note: dict) -> bool:
    """Whether a note came with the wrap-up: one it signed, the mark a later
    mark of its own replaced, or the run loop's word that it was left out."""
    return _ours(note.get("by")) or note.get("history") in ("wrap-up", DROPPED)


def _changed_with(note: dict) -> list[str]:
    """The entry's unsigned fields the note says its writer changed."""
    if note.get("relabel"):
        return ["kind", "labels"]
    if note.get("history") == "proposal":
        return list(_PROPOSED)
    named = note.get("history") == "amend" and _AMENDED_RE.match(note["text"][0])
    return [field for name in named.group(1).split(", ")
            for field in _AMENDED_AS.get(name, (name,))] if named else []


def _entry(was: dict, now: dict) -> dict:
    """An entry the store held already, `now`, less what the wrap-up wrote on
    it: each field it was the last to write as it `was`, and none of its
    notes."""
    held, notes = was["notes"], now["notes"]
    gained = notes[len(held):]
    last = {key: _ours((now.get(key) or {}).get("by")) for key in _SIGNED
            if now.get(key) != was.get(key)}
    if now.get("proposal") != was.get("proposal"):
        last.update(dict.fromkeys(_PROPOSED, _ours(now.get("proposal_by"))))
    for note in gained:
        last.update(dict.fromkeys(_changed_with(note), _ours_note(note)))
    back = copy.deepcopy(now)
    for key in (key for key, ours in last.items() if ours):
        back.pop(key, None)
        if key in was:
            back[key] = copy.deepcopy(was[key])
    back["notes"] = [
        copy.deepcopy(old if (m := _REPLACED_RE.match(new["text"][0]))
                      and _ours(m.group(1)) else new)
        for old, new in zip(held, notes, strict=False)
    ] + [copy.deepcopy(note) for note in gained if not _ours_note(note)]
    return back


def _others_on(entry: dict) -> bool:
    """Whether anyone but the wrap-up wrote on an entry it appended."""
    strike = entry.get("strike")
    return bool(entry.get("ruling") or (strike and not _ours(strike.get("by")))
                or not all(map(_ours_note, entry["notes"])))


def store(before: dict, now: dict) -> dict:
    """The store `now` less what the wrap-up wrote in it since `before`: every
    entry it had as `_entry` takes it back, one appended since kept unless the
    wrap-up appended it and nobody else wrote on it, one no longer there not
    brought back. The run loop's ask to land a left-out wrap-up goes too: it
    is there only where a stop cut that leave-out short."""
    stood = {entry["id"]: entry for entry in before["entries"]}
    entries = []
    for entry in now["entries"]:
        if entry["id"] in stood:
            entries.append(_entry(stood[entry["id"]], entry))
        elif not (_ours(entry.get("by")) or entry.get("left_out")) or _others_on(entry):
            entries.append(copy.deepcopy(entry))
    return {**now, "entries": entries}


def take_store(slice_dir: Path | str, before: dict) -> list[str]:
    """The slice's store less what the wrap-up wrote in it since `before`
    (`store`), written. Returns the entries on which something others wrote
    since stays. A store that no longer reads tells nothing apart, and is
    `before` again."""
    with _locked(slice_dir):
        try:
            back = store(before, _load(slice_dir))
        except ReportError:
            back = before
        _save(slice_dir, back)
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


def criteria(before: dict, now: dict,
             left: dict[str, dict] | None = None) -> tuple[dict, list[str]]:
    """verification.json `now` with each criterion the wrap-up reworded as
    `before` has it, and the ids of those. It rewords and never adds or takes
    one out, so a criterion that only one of the two holds is by hand, and
    stays so. `left` is what the session left reworded (`reworded`): one that
    says something else since was changed by hand after it, and stays. Without
    it, where the driver died with the session, nothing tells the two apart,
    and every one worded otherwise goes back."""
    was = _items(before)
    changed = reworded(before, now)
    ids = [vid for vid, item in changed.items()
           if left is None or left.get(vid) == item]
    items = [was[item["id"]] if isinstance(item, dict) and item.get("id") in ids
             else item for item in now["items"]]
    return {**now, "items": items}, ids


def take_criteria(slice_dir: Path | str, before: dict,
                  left: dict[str, dict] | None = None) -> list[str]:
    """The slice's verification.json with what the wrap-up reworded since
    `before` taken back (`criteria`), written the way the file is. Returns the
    ids put back. A file that no longer reads is `before` again, every
    criterion of it put back."""
    with _locked(slice_dir):
        try:
            path, raw, now = _verification_doc(slice_dir)
        except ReportError:
            _write_atomic(Path(slice_dir) / VERIFICATION_NAME,
                          json.dumps(before, indent=2, ensure_ascii=False) + "\n")
            return list(_items(before))
        back, ids = criteria(before, now, left)
        if ids:
            _write_atomic(path, _dump_like(raw, back))
    return ids
