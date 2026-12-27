#!/usr/bin/env python3
"""One entry of the close-out report in words: its heading, its notes, the wrap-up's mark,
its ruling, its proposal and options, the criteria it settles, and the whole entry in
each of the forms that the record and `show` give it. Who signs what the tool and the
run loop write, and the kinds of their history notes, stand here too. Text out of an
entry, and no file read or written. Stdlib only.
"""

import re
import textwrap

import asks_checks
import asks_document
from close_out_labels import GRADE_ORDER, KINDS, _triage_words
from close_out_text import _collapse, _prose, _wrap, opens_with_none

# Who strikes an entry the continuation executed (`rule --did`), and one
# Pilot's answer closed (`deferred`).
RULED_BY = "the operator's ruling"
PILOT = "Pilot"
PILOT_RULED_BY = "Pilot's ruling"

_ID_RE = re.compile(r"([A-Z])(\d+)")

# The wrap-up's marks: outcome → (the flag that makes it, what its note says
# the wrap-up did). A card request and a request for the operator's word are
# proposals (`propose --card`, `propose --word`); a look that changed nothing
# is a note (`note --left`).
MARKS = {
    "left": ("note --left", "looked and left it"),
    "card": ("propose --card", "asks for a card"),
    "word": ("propose --word", "asks for the operator's word"),
}

# The history note the run loop leaves on each entry a wrap-up was given when
# that wrap-up is left out of the landing (AIWF-143): the store goes back to
# where it stood before the wrap-up, and without the note the entry read
# "Not reached… nobody has looked at it since its author" while the wrap-up
# had fixed it on a branch nobody merged.
DROPPED = "wrap-up-dropped"

# Who signs what the run loop writes into the store.
RUN_LOOP = "the run loop"
# The history notes of the fixes pass: a mark replaced, a strike the wrap-up wrote
# in the pass and the driver took back, and the note that the left-out
# wrap-up's work came back with its landing (which makes the note that it
# was left out, DROPPED, history).
FIX_NOW_HISTORY = "fix-now"
LANDED = "wrap-up-landed"


def _headline_with_grade(entry: dict) -> str:
    return entry["headline"] + (f" · {entry['grade']}" if entry.get("grade") else "")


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


def _ruled(entry: dict) -> bool:
    """Whether the entry holds a ruling: the answer lines read back from the
    document, or the words a report before 0.10 recorded."""
    ruling = entry.get("ruling") or {}
    return bool(ruling.get("answer_lines") or ruling.get("words"))


def _answered_by(lines: dict) -> str:
    """Who the answer lines say answered: a handle, or Pilot, whose `by` is
    `agent` or absent."""
    by = lines.get("by", asks_checks.AGENT)
    return PILOT if by == asks_checks.AGENT else by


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


# A push hold's action, as planning_owed.py seeds it, lists the criteria owed
# after the push under this paragraph, one `- V01 — <description>` row each.
_HOLD_CRITERIA = "Criteria owed after that push"
_HOLD_ROW_RE = re.compile(r"^- (?P<vid>V\d+)\b")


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


# The headline planning_owed.py gives an owed-after action whose criterion holds
# no `owed_act`, as every one had before 0.10.178, cut at 90 characters.
_OWED_HEADLINE_RE = re.compile(r"^Settle (?P<vid>V\d+) after\b")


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
