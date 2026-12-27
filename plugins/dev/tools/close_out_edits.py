#!/usr/bin/env python3
"""What is written on an entry of the close-out report that is there: a note, or one put in
another's place; a strike, and one taken off; its labels corrected; its fields amended, the
old text kept as a history note. And the action the plan loop seeds, entered once and
brought to the plan's words when that changes. Stdlib only.
"""

import json
import re
import textwrap
from pathlib import Path

import close_out_store
from close_out_entry import (
    PILOT,
    PILOT_RULED_BY,
    RULED_BY,
    _heading,
    _headline_with_grade,
    _note_lines,
    _note_text,
    _option_lines,
    _provenance,
    _ruled,
    _strike_tail,
    _struck_heading,
    action_criteria,
)
from close_out_labels import (
    CARRIES,
    KINDS,
    SEVERITIES,
    UNLABELLED_MARK,
    _changes_text,
    _clears_for,
    _label_changes,
    _ordered_labels,
    check_labels,
    effective_labels,
    normalise_for,
    tool_labels,
)
from close_out_routes import report_section, route
from close_out_slices import slice_stages, touched_repos
from close_out_store import (
    CLEARABLE,
    ReportError,
    _date,
    _entry,
    _find,
    _home_kind,
    _next_id,
    _read_store,
    _set_ask_fields,
    _split_provenance,
    _writing,
    author_problems,
)
from close_out_text import _collapse, _join, _lines
from close_out_worklist import _OPERATORS_BY_RE, _owing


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
    day, did = close_out_store._today(), "held"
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
