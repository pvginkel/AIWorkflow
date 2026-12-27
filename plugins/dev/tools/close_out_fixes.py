#!/usr/bin/env python3
"""The fixes pass: a `fix now` the operator ruled, made by the wrap-up.

The continuation marks the rulings that are a `fix now` (`fix-now`: which
ones are is judgment — an Agree to a proposal that opens `fix now:`, or the
operator's own words asking for the fix); `run_loop.py fixes` takes what is
marked and not carried out (`fixes_worklist`), has the wrap-up make it on a
branch of its own, gates it and lands it, and records each entry: a fix that
landed through `rule` (`fixes_landed`), one that did not as a card request
(the wrap-up's own, or `fixes_card`) for the continuation to file. Stdlib only.
"""

import copy
from pathlib import Path

import asks
import asks_checks
import asks_document
from close_out_entry import (
    FIX_NOW_HISTORY,
    PILOT,
    RUN_LOOP,
    _answered_by,
    _fix_now_text,
    _headline_with_grade,
    _ruled,
    _ruling_text,
    _strike_tail,
)
from close_out_routes import report_section, route
from close_out_rulings import rule_entry
from close_out_slices import slice_stages, touched_repos
from close_out_store import ReportError, _date, _find, _read_store, _writing
from close_out_text import _collapse, _plural
from close_out_worklist import operators_word, standing_clear
from close_out_wrap_up import _kept_fields, _mark, _restated_note, _set_proposal

# The driver's card request on an entry the pass did not land (`fixes_card`):
# the line its section opens with, and the proposal Agree files it on.
FIXES_CARD_LINE = "The fix this entry was ruled for did not land in the fixes pass: {reason}"
FIXES_CARD_PROPOSAL = ("Card it, as this section says: the fix you agreed to did not "
                       "land in the fixes pass.")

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
