#!/usr/bin/env python3
"""What the slice owes before it goes out, held by the driver.

Some close-out entries are owed before the push or before the test phase: one
that may describe something the push must not carry, one that says a criterion
is worded wrong, a precondition the operator sets up (close_out.py picks them,
`owed_before_push` and `owed_before_test`). The wrap-up fixes each, which
strikes it, or notes why it holds nothing up (`note --clears`). A wrap-up can
be left out, though, and an entry can come after it, and nothing else reads
the report before the push. So the driver looks once more, right before
anything goes out, and stops the run on what is still owed: the operator's
question, or the operator's action
(${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § After the last phase, *The hold*).

A clearing note is about the code as it stood. `owed_cleared` in state.json
keeps, for each one, where every code repo's base was when the driver first
saw it, and a file the entry names that has changed since ends it.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from pathlib import Path

import asks
from close_out import (
    _WRAP_UP_BY_RE,
    DROPPED,
    ReportError,
    _join,
    _option_lines,
    _prose,
    _section,
    _verification,
    names_file,
    owed_before_push,
    owed_before_test,
    record_path,
    standing_clear,
    strike_entry,
)
from loop_errors import Bailout

PUSH, TEST = "push", "test"


# -- a clearing note, and what moved under it ---------------------------------

def _bases(loop) -> dict[str, str]:
    """Where the base of each code repo the slice touched stands now."""
    return {str(root): loop.git("rev-parse", base, root=root)
            for root, base in loop._touched_roots()}


def _seen_at(loop, entry: dict, before: str, note: dict) -> dict[str, str]:
    """Where the bases stood when the driver first saw `note`, the entry's
    standing clear for `before`: now, for one it had not seen."""
    of_entry = loop.state.setdefault("owed_cleared", {}).setdefault(
        entry["id"], {})
    # By identity: the same words written again are another note.
    n = next(i for i, held in enumerate(entry["notes"]) if held is note)
    rec = of_entry.get(before)
    if rec is None or rec["note"] != n:
        rec = of_entry[before] = {"note": n, "bases": _bases(loop)}
    return rec["bases"]


def moved(loop, entry: dict, before: str, note: dict) -> list[str]:
    """The files the entry names that changed since `note`, `<repo>/<path>`
    each. The trees are compared, not the commits listed, so a rebase onto
    origin moves nothing but what origin's commits did; a file renamed counts
    under its old name too. A repo the slice came to after the note is held
    against the commit before the slice."""
    then = _seen_at(loop, entry, before, note)
    out = []
    for key, now in _bases(loop).items():
        was = then.get(key) or loop._slice_start(Path(key))
        if not was or was == now:
            continue
        paths = loop.git("diff", "--name-only", "--no-renames", "-z", was, now,
                         root=Path(key), check=False).split("\0")
        out += [f"{Path(key).name}/{path}" for path in paths
                if path and names_file(entry, path, Path(key).name)]
    return out


def _still_owed(loop) -> list[tuple[dict, dict[str, list[str]]]]:
    """Every entry the slice still owes something on, those owed before the
    push first: (entry, {what it is owed before: the reasons})."""
    held: dict[str, tuple[dict, dict[str, list[str]]]] = {}
    for before, picks in ((PUSH, owed_before_push), (TEST, owed_before_test)):
        for entry, reasons in picks(
                loop.slice_dir,
                lambda e, note, before=before: bool(
                    moved(loop, e, before, note))):
            held.setdefault(entry["id"], (entry, {}))[1][before] = reasons
    loop._save_state()
    return list(held.values())


def stamp(loop) -> None:
    """Where the bases stand under each clearing note not seen before: the
    wrap-up's, once it has landed, and at a resume the one an answer was
    written as. Never a failure; the hold reads the report again."""
    try:
        _still_owed(loop)
    except Exception as e:
        loop.log("the clearing notes in the close-out report were not read "
                 f"({getattr(e, 'details', None) or e})")


def strike_met(loop) -> None:
    """The test phase over: each precondition of it that was noted as met,
    struck, since what it was owed for has run on it. Left open, it would
    come to the operator as something still to do: SonosController slice
    002's A1, "Put the Garage at the first or last track of its queue,
    stopped", did after a suite had passed on it (AIWF-244). Never a
    failure."""
    try:
        for entry, _ in owed_before_test(loop.slice_dir, lambda e, note: True):
            note = standing_clear(entry, TEST)
            if entry.get("kind") != "action" or note is None:
                continue
            said = " ".join(" ".join(note["text"]).split()).rstrip(".")
            strike_entry(loop.slice_dir, entry["id"],
                         f"the test phase ran on it: {said}",
                         by="the run loop")
            loop.log(f"[hold] {entry['id']} struck: it was met, and the test "
                     "phase ran on it")
    except Exception as e:
        loop.log(f"the preconditions the test phase ran on were not struck ({e})")


# -- the hold ------------------------------------------------------------------

def hold(loop) -> None:
    """Stop the run (`owed_hold`, exit 4) where an entry is still owed, one
    ask each; pass where none is. The resume reads the report again, so the
    answer is what was written there: a strike or a clearing note.

    Not asked while a test session a crash interrupted waits to be
    reattached: what it owed was held before it started. A report that cannot
    be read stops the run too, since nobody could say what it owes."""
    pending = loop._pending_reattach("test-agent", None)
    if pending and pending.get("session"):
        return
    loop.state["run_phase"] = "delivery"
    loop._save_state()
    try:
        owed = _still_owed(loop)
    except ReportError as e:
        raise Bailout(
            "protocol_failure",
            details="the close-out report cannot be read for what the slice "
                    f"owes before its push ({e}) — fix it, then resume"
        ) from None
    if not owed:
        return
    ids = ", ".join(entry["id"] for entry, _ in owed)
    loop.log(f"[hold] nothing goes out yet: {ids} owed before it")
    # The document carries the record, which nothing may have rendered since
    # the last entry, or at all where the wrap-up was skipped.
    loop._render_report()
    record = record_path(loop.slice_dir)
    raise Bailout(
        "owed_hold", question=True,
        details=f"{len(owed)} close-out "
                + ("entry is" if len(owed) == 1 else "entries are")
                + " owed before the slice goes out, neither fixed nor "
                "cleared:\n" + "\n".join(
                    f"- {entry['id']} — {_told(entry)['headline']}: "
                    + "; ".join([*(_marked(entry, rs) for rs in why.values()),
                                 _standing(loop, entry, _first(why))[0]])
                    for entry, why in owed),
        asks=[_ask(loop, entry, why) for entry, why in owed],
        attach=[record.name] if record.exists() else [])


def _told(entry: dict) -> dict:
    """The entry's text as the operator reads it: its restatement's, where it
    has one."""
    return entry.get("restated") or entry


def _first(why: dict) -> str:
    """What the entry's ask is about: the push, where it is owed before both,
    since that is what cannot be taken back."""
    return PUSH if PUSH in why else TEST


def _marked(entry: dict, reasons: list[str]) -> str:
    """The reasons an entry is owed as a clause: what it is marked, its area,
    or the criteria it says are worded wrong. An action names one only as
    what waits for it."""
    said = [r if r.startswith("its ") else f"it is marked {r}"
            for r in reasons if r.startswith(("its ", "due "))]
    if said:
        return _join(said)
    if entry.get("kind") == "action":
        return "it is marked due before the test phase"
    return (f"it says {_join(reasons)} "
            f"{'is' if len(reasons) == 1 else 'are'} worded wrong")


# -- what became of it ---------------------------------------------------------

def _standing(loop, entry: dict, before: str) -> tuple[str, str]:
    """Why nothing settled the entry before `before`: in a clause, and as the
    ask tells it, with what was written on it. What ended the note that
    cleared it, that it came after the wrap-up, or what became of that."""
    action = entry.get("kind") == "action"
    met = "noted as met" if action else "noted as holding nothing up"
    note = standing_clear(entry, before)
    if note is not None:
        files = [f"`{name}`" for name in moved(loop, entry, before, note)]
        return _tell(f"it was {met}, but "
                     + ("a file it names has" if len(files) == 1 else
                        "files it names have")
                     + f" changed since: {_join(files)}",
                     "The note", note["text"])
    note = next((n for n in reversed(entry["notes"])
                 if n.get("clears") == before and not n.get("history")), None)
    if note is not None:
        return _tell(f"it was {met}, but amended after that", "The note",
                     note["text"])
    wrap_up = loop.state.get("wrap_up") or {}
    # One left out before it had a store to go back to never had its list.
    left_out = wrap_up.get("outcome") == "left_out"
    if entry["id"] not in (wrap_up.get("entries") or ()) \
            and (wrap_up.get("store") or not left_out):
        return _tell("it came up after the wrap-up's work list was made, so "
                     "nobody has "
                     + ("read whether it holds" if action else "settled it"))
    if left_out:
        reason = " ".join(str(wrap_up.get("reason") or "").split())
        clause, told = _tell(
            "the wrap-up, which was to "
            + ("read whether it holds" if action else "settle it")
            + ", was left out of the landing"
            + (f": {reason.rstrip('.')}" if reason.rstrip(".") else ""))
        # The run loop's note on it says that and what was done on it there.
        note = next((n for n in reversed(entry["notes"])
                     if n.get("history") == DROPPED), None)
        return clause, _kept(_prose(note["text"])) if note else told
    asked = {"card": "a card", "word": "your word on an edit"}.get(
        (entry.get("wrap_up") or {}).get("outcome"))
    return _tell(f"the wrap-up asked for {asked} in place of settling it"
                 if asked else
                 "the wrap-up did not note it as met" if action else
                 "the wrap-up neither fixed it nor noted why it holds nothing "
                 "up", "It", _wrote(entry))


def _wrote(entry: dict) -> list[str]:
    """What the wrap-up wrote on an entry it did not settle: its last plain
    note, or the note that is its mark. A card it asks for, and an edit it
    asks a word on, are the entry's proposal."""
    for note in reversed(entry["notes"]):
        if _WRAP_UP_BY_RE.match(note["by"]) and not any(
                note.get(key) for key in ("history", "relabel", "clears")):
            return note["text"]
    mark = entry.get("wrap_up") or {}
    return mark["text"] if mark.get("outcome") == "left" else []


def _tell(clause: str, who: str = "", words: list[str] | None = None
          ) -> tuple[str, str]:
    """`clause`, and the sentence it makes, with the words of `who` under it."""
    told = clause[0].upper() + clause[1:] + "."
    return clause, (f"{told} {who} said:\n\n{_quote(words)}" if words
                    else told)


def _quote(lines: list[str]) -> str:
    """Someone's words as a quotation, a block of its own: no mark in them
    meets one of the sentence before it, and nothing in them ends the ask."""
    return "\n".join(f"> {line}".rstrip() for line in lines)


def _kept(text: str) -> str:
    """An entry's text as an ask can hold it: quoted where it has a block or
    a fence it leaves open, which asks.py refuses, and with it the ask."""
    return (_quote(text.split("\n"))
            if asks._markdown_problems(text, "the text") else text)


# -- its ask -------------------------------------------------------------------

def _ask(loop, entry: dict, why: dict) -> dict:
    """The entry's ask, under its own id: an `action` where it is the
    operator's to do, else a decision. The recommendation opens it, then why
    the slice waits on it and what became of it, then the entry as the
    close-out document tells it."""
    _, standing = _standing(loop, entry, _first(why))
    headline = _told(entry)["headline"]
    if entry.get("kind") == "action":
        waits = [name for before, name in ((PUSH, "its push"),
                                           (TEST, "its test phase"))
                 if before in why]
        ask = {"kind": "action", "headline": headline,
               **{key: entry[key] for key in ("options", "check")
                  if entry.get(key)}}
        parts = ["Do this before the slice goes out: "
                 f"{_join(waits)} {'wait' if len(waits) > 1 else 'waits'} "
                 f"for it. {standing}"]
    elif PUSH in why:
        ask = {"kind": "decision",
               "headline": f"Fix before the push, or push with it: {headline}",
               "options": [
                   {"label": "Fix it first",
                    "line": "Its phase is gated and reviewed, and the docs "
                            "run again after it."},
                   {"label": "Go on",
                    "line": "The push goes out with this as it stands, on "
                            "your word."},
                   {"label": "Stop the slice",
                    "line": "The run stays stopped here."}],
               "recommend": "Fix it first"}
        # The push sends every commit, and nothing takes one out of the base.
        parts = ["I recommend fixing it before the push: what a push has sent "
                 "out cannot be taken back, and the fix is one more phase. A "
                 "secret or an address that a commit holds goes out with that "
                 "commit, whatever a later phase changes: for one, stop the "
                 "slice.",
                 f"The push waits on it: {_marked(entry, why[PUSH])}. {standing}"]
        if TEST in why:
            parts.append(f"The test phase waits on it too: "
                         f"{_marked(entry, why[TEST])}. Your answer settles both.")
    else:
        ask = {"kind": "decision",
               "headline": f"Reword a criterion, or check it as it is: "
                           f"{headline}",
               "options": [
                   {"label": "Reword it",
                    "line": "It is reworded to what the plan and its rulings "
                            "require and no further, and the test phase "
                            "checks that."},
                   {"label": "Go on",
                    "line": "It is checked as it is worded, and what the "
                            "slice falls short of comes back as a phase."},
                   {"label": "Stop the slice",
                    "line": "The run stays stopped here."}],
               "recommend": "Reword it"}
        # The wrap-up leaves a criterion that is worded right, and that the
        # slice falls short of, with a note that says so.
        parts = ["I recommend rewording it"
                 + (", unless what the wrap-up said of it shows that the "
                    "slice falls short of it" if _wrote(entry) else "")
                 + ": the test phase checks each criterion as it is worded, "
                 "so as it stands, work that is right can fail it.", standing]
    parts += [_criteria(loop, entry, why), *map(_kept, _section(entry))]
    if ask["kind"] == "decision":
        own = _option_lines(entry)
        if own:
            parts.append("**Its own options:**\n\n" + "\n".join(own))
        if entry.get("proposal"):
            parts.append(f"**Proposal:** {entry['proposal']}")
    return {**ask, "id": entry["id"],
            "body": "\n\n".join(part for part in parts if part)}


def _criteria(loop, entry: dict, why: dict) -> str:
    """The criteria the entry says are worded wrong, as they are worded: that
    text is what the operator rules on. One the entry quotes is not said
    twice."""
    if entry.get("kind") == "action":
        return ""
    items = _verification(loop.slice_dir)
    body = " ".join(" ".join(_told(entry)["body"]).split())
    rows = []
    for vid in why.get(TEST, ()):
        text = " ".join(str(items.get(vid, {}).get("description") or "").split())
        if text and text not in body:
            rows.append(f"**{vid}.** {text}")
    if not rows:
        return ""
    return (("The criterion reads" if len(rows) == 1 else "The criteria read")
            + ":\n\n" + _quote("\n\n".join(rows).split("\n")))
