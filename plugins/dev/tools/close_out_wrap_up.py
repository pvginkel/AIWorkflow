#!/usr/bin/env python3
"""What the wrap-up writes on an entry of the close-out report besides notes, strikes and
labels: a proposal, a request for a card or for the operator's word, a restatement, and
the mark that it looked and changed nothing. And what the run loop makes of a wrap-up that
is left out of the landing: the note on each entry of what it did, and what it wrote
brought back once its branches land. Stdlib only.
"""

import copy
from collections.abc import Collection
from pathlib import Path

from close_out_entry import DROPPED, LANDED, RUN_LOOP, _note_text, _ruled, _wrap_up_lines
from close_out_labels import _changes_text
from close_out_store import (
    CLEARABLE,
    ReportError,
    _date,
    _find,
    _next_id,
    _split_provenance,
    _writing,
)
from close_out_text import _collapse, _join, _lines
from close_out_worklist import _WRAP_UP_BY_RE, standing_clear, standing_unsettled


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


def _brought_back(store: dict, eid: str, appended: bool, back: str) -> dict | None:
    """The entry that a call for the same landing brought back already, told by
    `back`, the first line of its LANDED note: `eid`, or, where the wrap-up
    had `appended` it, whichever has that note."""
    return next((e for e in store["entries"]
                 if (appended or e["id"] == eid) and any(
                     n.get("history") == LANDED and n["text"][0] == back
                     for n in e.get("notes") or [])), None)


def _append_back(store: dict, after: dict, taken: bool, remap: dict[str, str],
                 dropped: Collection[str], day: str, back: str) -> str:
    """An entry the wrap-up had appended, back in the store with a LANDED note
    that says `back`, under a new id where its own is `taken`. Returns its
    id."""
    entry = copy.deepcopy(after)
    if taken:
        entry["id"] = _next_id(store, after["id"][0])
    if _of_any(entry.get("strike"), dropped):
        entry["strike"] = None
    elif entry.get("strike"):
        entry["strike"]["commit"] = _remapped(entry["strike"].get("commit"), remap)
    entry.setdefault("notes", []).append(
        {"by": RUN_LOOP, "date": day, "history": LANDED, "text": [back]})
    store["entries"].append(entry)
    return entry["id"]


def _fields_back(cur: dict, old: dict, after: dict, ruled: bool) -> None:
    """Each field the wrap-up changed and nobody has since; of an entry `ruled`
    since, the restatement alone."""
    for key in (("restated",) if ruled else _RESTORED):
        if after.get(key) != old.get(key) and cur.get(key) == old.get(key):
            cur[key] = copy.deepcopy(after.get(key))


def _notes_back(cur: dict, old: dict, after: dict) -> None:
    """The notes the wrap-up wrote, and the history notes it left in the place
    of those it replaced."""
    prior, left_notes = old.get("notes") or [], after.get("notes") or []
    for i, (note, then) in enumerate(zip(prior, left_notes, strict=False)):
        if then.get("history") == "note" and note not in left_notes \
                and cur["notes"][i:i + 1] == [note]:
            # a note it replaced, a history note in its place
            cur["notes"][i] = copy.deepcopy(then)
    cur["notes"] += [copy.deepcopy(note) for note in left_notes
                     if note not in prior and note not in cur["notes"]]


def _strike_back(cur: dict, strike: dict, ruled: bool, remap: dict[str, str],
                 dropped: Collection[str]) -> str | None:
    """The wrap-up's strike on an entry it had not appended: written again, its
    commit remapped, or, where it does not come back, what a note says of
    it."""
    if _of_any(strike, dropped):
        return (f"It had struck the entry — {strike.get('reason')} "
                f"(`{strike['commit']}`) — and that commit was taken out "
                "by hand, so the entry stands.")
    commit = _remapped(strike.get("commit"), remap)
    if ruled or cur.get("strike"):
        return (f"It had struck the entry — {strike.get('reason')}"
                + (f" (`{commit}`)" if commit else "")
                + " — and the ruling stands: no strike is written over it.")
    cur["strike"] = {**copy.deepcopy(strike), "commit": commit}
    return None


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
            there = _brought_back(store, eid, old is None, back)
            if there is not None:       # a stop fell between this and its record
                restored.append(there["id"])
                continue
            if old is None:
                restored.append(_append_back(store, after, eid in by_id, remap, dropped,
                                             day, back))
                continue
            cur = by_id.get(eid)
            if cur is None or after == old:
                continue
            ruled = _ruled(cur)
            _fields_back(cur, old, after, ruled)
            _notes_back(cur, old, after)
            text = [back]
            strike = after.get("strike")
            if strike and strike != old.get("strike"):
                said = _strike_back(cur, strike, ruled, remap, dropped)
                if said:
                    text.append(said)
            cur["notes"].append({"by": RUN_LOOP, "date": day, "text": text,
                                 "history": LANDED})
            restored.append(eid)
    return restored
