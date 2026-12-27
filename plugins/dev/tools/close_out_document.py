#!/usr/bin/env python3
"""The close-out report rendered: `close-out.md`, the document Pilot reads, an ask per entry
that comes to the operator; `close-out-record.md`, the record attached to it, under the
run's header; and `show`, entries in full. The document is built here as an asks store,
and asks_document.py renders it. Stdlib only.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import asks_checks
import asks_document
import close_out_store
from close_out_entry import (
    _OWED_HEADLINE_RE,
    DROPPED,
    LANDED,
    _id_key,
    _provenance,
    _render_entry,
    _ruled,
    _settles_line,
    _sort_key,
)
from close_out_labels import effective_labels
from close_out_routes import ASKED, PLACES, report_section, route
from close_out_slices import _verification, slice_stages, touched_repos
from close_out_store import (
    RECORD_NAME,
    REPORT_NAME,
    ReportError,
    _dump,
    _find,
    _load,
    _locked,
    _read_store,
    _write_atomic,
    record_path,
    report_path,
)
from close_out_text import _collapse, _join, _plural, _prose, _wrap
from close_out_worklist import _WRAP_UP_BY_RE
from plan_phases import PHASE_RE

# The sections of close-out-record.md, in order: what was ruled, what is asked
# and open, what the table closed, and the record.
RECORD_SECTIONS = ("Ruled", "Asked", "Closed", "Record")

UNSTAMPED = "Run: <not yet stamped>"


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

# What planning_owed.py writes into every owed-after action: true of each one,
# so the document leaves it out (`show` keeps it). The proposal is matched
# whole: one that goes on names work of its own (`owed_work`).
_VIDS = r"V\w+(?:, V\w+)*"
_OWED_CONSEQUENCE_RE = re.compile(rf"^{_VIDS} stays? unproven until then; "
                                  r"(?:the test phase|acceptance) does not settle "
                                  r"(?:it|them)\.?$")
_OWED_PROPOSAL_RE = re.compile(r"^When that has happened, say so: the session settles "
                               rf"{_VIDS} in verification\.json\.?$")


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


def _card_text(entry: dict, vmap: dict[str, dict]) -> str:
    """The card an entry files once its card request is agreed: the
    section's heading, then its paragraphs."""
    return "\n\n".join([_ask_headline(entry, vmap), *_section(entry)])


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


# -- render ------------------------------------------------------------------

def _write_if_changed(path: Path, text: str) -> None:
    """Write `text`, left alone when the file already holds those bytes.
    Called under the lock."""
    try:
        old = path.read_text(encoding="utf-8")
    except OSError:
        old = None
    if old != text:
        _write_atomic(path, text)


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
            close_out_store._save(slice_dir, store)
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
