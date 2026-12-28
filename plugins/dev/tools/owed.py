#!/usr/bin/env python3
"""What the slice owes before it goes out, held by the driver.

Some close-out entries are owed before the push or before Acceptance: one
that may describe something the push must not carry, one that says a criterion
is worded wrong, a precondition the operator sets up (close_out_worklist.py picks them,
`owed_before_push` and `owed_before_test`). The wrap-up fixes each, which
strikes it, or notes why it holds nothing up (`note --clears`). A wrap-up can
be left out, though, and an entry can come after it, and nothing else reads
the report before the push. So the driver looks once more, right before
anything goes out, and stops the run on what is still owed: the operator's
question, or the operator's action
(${CLAUDE_PLUGIN_ROOT}/docs/run-delivery.md § Delivery, *The hold*).

An agent's clearing note is about the code as it stood. `owed_cleared` in
state.json keeps, for each one, where every code repo's base was when the
driver first saw it, and a file the entry names that has changed since ends
it, but by a test-fixer's commit (`_mended`). A note the session wrote is the
operator's answer, and stands. What a push has taken out is not asked about
before the next one (let_out.py).

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from pathlib import Path

import asks_checks
import let_out
import slice_commits
from close_out_document import _section
from close_out_edits import add_note, strike_entry
from close_out_entry import DROPPED, RUN_LOOP, _option_lines
from close_out_labels import effective_labels, repo_key
from close_out_slices import _verification
from close_out_store import CLEARABLE, ReportError, _read_store, record_path
from close_out_text import _join, _prose
from close_out_worklist import (
    _WRAP_UP_BY_RE,
    OWED_ON,
    names_file,
    operators_word,
    owed_before_push,
    owed_before_test,
    preconditions,
    standing_clear,
    standing_unsettled,
)
from loop_errors import Bailout
from tail_prompts import TEST_MET_BLOCK, TEST_MET_ROW

PUSH, TEST = "push", "test"


# -- a clearing note, and what moved under it ---------------------------------

def _bases(loop) -> dict[str, str]:
    """Where what goes out of each code repo the slice touched stands now."""
    return {str(root): loop.git("rev-parse", loop._line(root, base), root=root)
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


def _named(loop, entry: dict, root: Path, was: str, now: str) -> list[str]:
    """The files the entry names that `was` and `now` hold otherwise,
    `<repo>/<path>` each. The trees are compared, not the commits listed, so a
    rebase onto origin moves nothing but what origin's commits did; a file
    renamed counts under its old name too."""
    if not was or was == now:
        return []
    paths = loop.git("diff", "--name-only", "--no-renames", "-z", was, now,
                     root=root, check=False).split("\0")
    return [f"{root.name}/{path}" for path in paths
            if path and names_file(entry, path, root.name)]


def moved(loop, entry: dict, before: str, note: dict) -> list[str]:
    """The files the entry names that changed since `note` (`_named`). A repo
    the slice came to after the note is held against the commit before the
    slice. None for the operator's word, which is about the entry and not
    about a tree, and none on an action, since what they set up is in no file
    of the slice's."""
    if operators_word(note) or entry.get("kind") == "action":
        return []
    then = _seen_at(loop, entry, before, note)
    return [name for key, now in _bases(loop).items()
            for name in _named(loop, entry, Path(key), then.get(key)
                               or loop._slice_start(Path(key)), now)]


def fixed(loop, reported: list | None, root: Path, start: str) -> None:
    """A test-fixer's round is over, its commits standing on the base: what
    `root` holds since `start`, and of that what its verdict `reported`, where
    it reported any, since somebody else can commit there meanwhile. Never a
    failure."""
    try:
        since = loop.git("rev-list", "--reverse", f"{start}..HEAD", root=root,
                         check=False).split()
        named = {at[2] for at in map(loop._reported_commit, reported
                                     if isinstance(reported, list) else ())
                 if not isinstance(at, str)}
        _mended(loop, [(str(root), f"{sha}^", sha) for sha in since
                       if sha in named or not named.intersection(since)])
    except Exception as e:
        loop.log("the clearing notes were not held against the test-fixer's "
                 f"commits ({getattr(e, 'details', None) or e})")


def _in_phases(loop) -> list[tuple[str, str, str]]:
    """What the test-fixers of the merged phases' own gates committed
    (`mended`), each commit as its phase landed it, or as its record has it
    where the range is off it (history_rewrite.py), in the order they
    landed."""
    out = []
    for pid, ps in (loop.state.get("phases") or {}).items():
        for at in slice_commits.made(loop, [pid]) if ps.get("mended") else ():
            landed = loop.git("rev-list", "--reverse", at.head, f"^{at.base}",
                              root=at.root, check=False).split()
            mended = slice_commits.same(loop, at.root, ps["mended"], landed)
            out += [(str(at.root), f"{sha}^", sha) for sha in landed
                    if sha in mended]
    return out


def _mended(loop, made: list | tuple = ()) -> None:
    """What a test-fixer commits is mechanical and gated green, so it ends no
    note that cleared an entry: the note counts from that commit on, unless
    another change had ended it, and the entry says which commit it was. Those
    of the phases' gates are read off the record each time, and once more
    changes nothing. `made` is a round's on a base."""
    made = [*_in_phases(loop), *made]
    for entry in _read_store(loop.slice_dir)["entries"] if made else ():
        if not entry.get("strike"):
            _outlives(loop, entry, made)


def _outlives(loop, entry: dict, made: list[tuple[str, str, str]]) -> None:
    """The entry's clearing notes taken past the commits `made`, each a (repo,
    parent, sha), and a note on the entry per commit."""
    notes = [(before, note) for before in CLEARABLE
             if (note := standing_clear(entry, before))
             and not operators_word(note) and entry.get("kind") != "action"]
    for top, parent, sha in made if notes else ():
        key = next((key for key in _bases(loop)
                    if Path(key).resolve() == Path(top).resolve()), None)
        names = _named(loop, entry, Path(key), parent, sha) if key else []
        stands = False
        for before, note in notes if names else ():
            then = _seen_at(loop, entry, before, note)
            was = then.get(key) or loop._slice_start(Path(key))
            if not _named(loop, entry, Path(key), was, parent):
                then[key], stands = sha, True
        if stands and not any(sha[:12] in " ".join(note["text"])
                              for note in entry["notes"]
                              if note["by"] == RUN_LOOP):
            add_note(loop.slice_dir, entry["id"], RUN_LOOP,
                     f"The test-fixer's commit `{sha[:12]}` changed "
                     f"{_join([f'`{name}`' for name in names])}, which this "
                     "entry names. Such a fix is mechanical and gated like "
                     "the rest, so what was noted before it still stands.")


def _still_owed(loop) -> list[tuple[dict, dict[str, list[str]]]]:
    """Every entry the slice still owes something on, those owed before the
    push first: (entry, {what it is owed before: the reasons})."""
    _mended(loop)
    to_come = let_out.to_come(loop)
    held: dict[str, tuple[dict, dict[str, list[str]]]] = {}
    for before, picks in ((PUSH, owed_before_push), (TEST, owed_before_test)):
        for entry, reasons in picks(
                loop.slice_dir,
                lambda e, note, before=before: bool(
                    moved(loop, e, before, note))):
            if before == TEST or to_come(entry):
                held.setdefault(entry["id"], (entry, {}))[1][before] = reasons
    loop._save_state()
    return list(held.values())


def stops_on(loop) -> list[str]:
    """The ids the hold would stop on as the report stands: those owed, but
    for an action whose checks all hold, which it strikes."""
    return [entry["id"] for entry, _ in _still_owed(loop)
            if entry.get("kind") != "action" or not (
                results := loop._check_results(entry.get("check")))
            or not all(holds for _, holds, _ in results)]


def stamp(loop) -> None:
    """Where the bases stand under each agent's clearing note not seen
    before: once it has landed, and at a resume where the run died in between.
    Never a failure; the hold reads the report again."""
    try:
        _still_owed(loop)
    except Exception as e:
        loop.log("the clearing notes in the close-out report were not read "
                 f"({getattr(e, 'details', None) or e})")


def met(loop) -> str:
    """The preconditions of Acceptance as a round of it after the first is
    told of them: an earlier round ran on what the operator set up, and may
    have used it up, so each is read again. The driver runs their checks; the
    session reads the rest, and answers `action` for one that is gone. Empty
    where there is none, and where the report cannot be read."""
    rows = []
    try:
        for entry, how in preconditions(loop.slice_dir):
            shown = "; ".join(
                f"`{check}` " + ("holds now" if holds else
                                 f"does NOT hold now: {shown}")
                for check, holds, shown in loop._check_results(
                    entry.get("check")))
            rows.append(TEST_MET_ROW.format(
                id=entry["id"], headline=_told(entry)["headline"],
                how=_met(entry) + f": {how.rstrip('.')}.",
                check=f" Its check: {shown}." if shown else ""))
    except Exception as e:
        loop.log("the preconditions of acceptance were not read again "
                 f"({getattr(e, 'details', None) or e})")
        return ""
    return TEST_MET_BLOCK.format(rows="\n".join(rows)) if rows else ""


def _met(entry: dict) -> str:
    """How a precondition came to stand as met. One that an agent struck may be
    a duplicate or wanted no more, which its reason says."""
    who = _WRAP_UP_BY_RE.match((entry.get("strike") or {}).get("by") or "")
    return ("Struck from the report by the wrap-up" if who
            else "Met, by the report")


def strike_met(loop) -> None:
    """Acceptance over: each precondition of it that an agent noted as
    met, struck, since what it was owed for has run on it. Left open, it would
    come to the operator as something still to do: SonosController slice
    002's A1, "Put the Garage at the first or last track of its queue,
    stopped", did after a suite had passed on it (AIWF-244). One the operator
    went on without was cleared by the session: nobody did it, so it stays
    open. Never a failure."""
    try:
        for entry, _ in owed_before_test(loop.slice_dir, lambda e, note: True):
            note = standing_clear(entry, TEST)
            if (entry.get("kind") != "action" or note is None
                    or operators_word(note)):
                continue
            said = " ".join(" ".join(note["text"]).split()).rstrip(".")
            strike_entry(loop.slice_dir, entry["id"],
                         f"acceptance ran on it: {said}",
                         by="the run loop")
            loop.log(f"[hold] {entry['id']} struck: it was met, and "
                     "acceptance ran on it")
    except Exception as e:
        loop.log(f"the preconditions acceptance ran on were not struck ({e})")


# -- the hold ------------------------------------------------------------------

def hold(loop) -> None:
    """Stop the run (`owed_hold`, exit 4) where an entry is still owed, one
    ask each; pass where none is. An action whose checks hold is struck here
    and asks nothing. The resume reads the report again, so the answer is what
    was written there: a strike or a clearing note. A report that cannot be
    read stops the run too, since nobody could say what it owes."""
    loop.state["run_phase"] = "delivery"
    loop._save_state()
    try:
        let_out.look(loop, _read_store(loop.slice_dir)["entries"])
        owed, failed = _unmet(loop, _still_owed(loop))
        if not owed:
            let_out.passed(loop, _read_store(loop.slice_dir)["entries"])
            return
    except ReportError as e:
        raise Bailout(
            "protocol_failure",
            details="the close-out report cannot be read for what the slice "
                    f"owes before its push ({e}) — fix it, then resume"
        ) from None
    ids = ", ".join(entry["id"] for entry, _ in owed)
    loop.log(f"[hold] nothing goes out yet: {ids} owed before it")
    # The document carries the record, which nothing may have rendered since
    # the last entry, or at all where the wrap-up was skipped.
    loop._render_report()
    record = record_path(loop.slice_dir)
    stop = Bailout(
        "owed_hold", question=True,
        details=f"{len(owed)} close-out "
                + ("entry is" if len(owed) == 1 else "entries are")
                + " owed before the slice goes out, neither fixed nor "
                "cleared:\n" + "\n".join(
                    f"- {entry['id']} — {_told(entry)['headline']}: "
                    + "; ".join([*(_marked(entry, rs) for rs in why.values()),
                                 *failed.get(entry["id"], ()),
                                 _standing(loop, entry, _first(why))[0]])
                    for entry, why in owed),
        asks=[_ask(loop, entry, why, failed.get(entry["id"], ()))
              for entry, why in owed],
        attach=[record.name] if record.exists() else [])
    loop.state.setdefault("owed_asked", {}).update({
        entry["id"]: {"notes": len(entry["notes"]), "merged": _merged(loop)}
        for entry, _ in owed})
    loop._save_state()
    raise stop


def _merged(loop) -> list[str]:
    return [pid for pid, ps in loop.state["phases"].items()
            if ps.get("status") == "merged"]


def _unmet(loop, owed: list) -> tuple[list, dict[str, list[str]]]:
    """`owed` without the actions whose checks all hold, each struck as the
    driver strikes one before the run, and per action left what its checks
    that do not hold showed."""
    left, failed = [], {}
    for entry, why in owed:
        results = (loop._check_results(entry.get("check"))
                   if entry.get("kind") == "action" else [])
        if results and all(holds for _, holds, _ in results):
            checked = "; ".join(check for check, _, _ in results)
            strike_entry(loop.slice_dir, entry["id"],
                         f"its checks hold: {checked}", by="the run loop")
            loop.log(f"[hold] {entry['id']} struck: its checks hold "
                     f"({checked})")
            continue
        failed[entry["id"]] = [f"`{check}`: {shown}"
                               for check, holds, shown in results if not holds]
        left.append((entry, why))
    return left, failed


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
    said = [r if r.startswith("its ") else
            f"it is marked {r}"
            for r in reasons if r.startswith(("its ", "due "))]
    if said:
        return _join(said)
    if entry.get("kind") == "action":
        return "it is marked due before acceptance"
    return (f"it says {_join(reasons)} "
            f"{'is' if len(reasons) == 1 else 'are'} worded wrong")


# -- what became of it ---------------------------------------------------------

def _standing(loop, entry: dict, before: str) -> tuple[str, str]:
    """Why nothing settled the entry before `before`: in a clause, and as the
    ask tells it, with what was last written on it (`_became`, `_later`), and
    with the phases that merged since it was asked and wrote nothing on it."""
    clause, told = _became(loop, entry, before)
    asked = (loop.state.get("owed_asked") or {}).get(entry["id"])
    since = [f"P{pid}" for pid in _merged(loop) if pid not in asked["merged"]
             ] if asked and asked["notes"] == len(entry["notes"]) else []
    if since:
        have = "has" if len(since) == 1 else "have"
        clause += (f"; {_join(since)} {have} merged since it was asked, and "
                   "nobody struck it")
        told += (f"\n\n{_join(since)} {have} merged since this was asked, and "
                 "neither the writer nor the reviewer struck it or wrote on "
                 "it: nobody has said whether it is fixed.")
    last = _later(entry)
    return clause, told if last is None else (
        f"{told}\n\nThe last note on it, by {last['by']}, said:\n\n"
        + _quote(last["text"]))


def _later(entry: dict) -> dict | None:
    """The last note somebody wrote on the entry, where that is not the
    wrap-up's and nothing settled or put the entry back since: a phase's says
    at times that it fixed it, and the wrap-up is over by then. A relabel that
    has the entry owed is one too, which says why."""
    for note in reversed(entry["notes"]):
        if (note.get("clears") or note.get("unsettled")
                or note.get("history") == DROPPED):
            return None
        wraps = _WRAP_UP_BY_RE.match(note["by"])
        if note.get("relabel") and not wraps \
                and OWED_ON & note["relabel"].keys():
            return note
        if not note.get("history") and not note.get("relabel"):
            return None if wraps else note
    return None


def _became(loop, entry: dict, before: str) -> tuple[str, str]:
    """What the wrap-up made of the entry, as `_standing` tells it: what ended
    the note that cleared it, why it left the entry unsettled, that the entry
    came after it, or that it was left out."""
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
    note = standing_unsettled(entry, before)
    if note is not None and not note.get("history"):
        return _tell(f"{_who(note)} left it unsettled", "It", note["text"])
    note = next((n for n in reversed(entry["notes"])
                 if n.get("clears") == before and not n.get("history")), None)
    if note is not None:
        return _tell(f"it was {met}, but amended after that", "The note",
                     note["text"])
    note = next((n for n in reversed(entry["notes"])
                 if n.get("history") in ("strike", DROPPED)), None)
    if note is not None and note["history"] == "strike":
        return _tell(f"it was struck, and {_who(note)} put it back", "The note",
                     note["text"])
    wrap_up = loop.state.get("wrap_up") or {}
    left_out = wrap_up.get("outcome") == "left_out"
    mark = (entry.get("wrap_up") or {}).get("outcome")
    if _later(entry) and not mark and not left_out:
        return _tell(f"it is neither struck nor {met}")
    # One left out before it had a store to go back to never had its list, and
    # an entry the run loop noted for it was there, on its list or not.
    if note is None and entry["id"] not in (wrap_up.get("entries") or ()) \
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
        return clause, _kept(_prose(note["text"])) if note else told
    asked = {"card": "a card", "word": "your word on an edit"}.get(mark)
    return _tell(f"the wrap-up asked for {asked} in place of settling it"
                 if asked else
                 "the wrap-up looked at it and left it as it was" if mark else
                 "the wrap-up did not note it as met" if action else
                 "the wrap-up neither fixed it nor noted why it holds nothing "
                 "up", "It", _wrote(entry))


def _who(note: dict) -> str:
    return ("the wrap-up" if _WRAP_UP_BY_RE.match(note["by"]) else note["by"])


def _left_out(loop, entry: dict) -> dict | None:
    """The run loop's note on an entry of a left-out wrap-up, while it is what
    was last said of what the entry holds up: neither an amendment nor a
    marked note came after it."""
    if (loop.state.get("wrap_up") or {}).get("outcome") != "left_out":
        return None
    for note in reversed(entry["notes"]):
        if note.get("history") == DROPPED:
            return note
        if note.get("history") == "amend" or note.get("clears") \
                or note.get("unsettled"):
            return None
    return None


def _read_as_clear(loop, entry: dict, before: str) -> bool:
    """Whether the left-out wrap-up had cleared the entry for `before`, and on
    what still stands: its words name none of its own commits, which did not
    land, and neither those nor any since it began changed a file the entry
    names. What the hold asks then says so, in place of recommending the fix
    above its words that nothing of it goes out."""
    note = _left_out(loop, entry)
    if note is None or before not in (note.get("cleared") or ()):
        return False
    bases, words = _bases(loop), " ".join(note["text"])
    for key, info in (loop.state["wrap_up"].get("repos") or {}).items():
        root, base, head = Path(key), info.get("base"), info.get("head")
        if any(_named(loop, entry, root, base, now)
               for now in (head, bases.get(key)) if now):
            return False
        if base and head and any(sha[:7] in words for sha in loop.git(
                "rev-list", head, f"^{base}", root=root, check=False).split()):
            return False
    return True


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
    a fence it leaves open, which asks_checks.py refuses, and with it the ask."""
    return (_quote(text.split("\n"))
            if asks_checks._markdown_problems(text, "the text") else text)


# -- its ask -------------------------------------------------------------------

# The answers that have an entry put right first: one owed before the push, and
# a criterion's.
FIX_FIRST, REWORD = "Fix it first", "Reword it"


def _stays(loop, entry: dict) -> str:
    """Why no push of this run's sends what the entry is about, as its ask
    says it, or "" where one does. The entry's repo is what its label names."""
    if not loop._push_on():
        return ("This project pushes nothing, so the slice's commits stay "
                "local until somebody pushes them.")
    label = repo_key((effective_labels(entry) or {}).get("repo"))
    held = next((Path(key).name for key in loop._held_roots()
                 if repo_key(key) == label), None)
    return (f"The plan holds {held}'s push, so the slice's commits there stay "
            "local until somebody pushes them.") if held else ""


def _push_ask(headline: str, stays: str, unsettled: bool, clear: bool
              ) -> tuple[dict, str]:
    """(the decision on an entry owed before the push, the paragraph that
    opens it with the recommendation), without its body. The push sends every
    commit, and nothing takes one out of the base, so one that a commit holds
    has no fix among its options."""
    stop = {"label": "Stop the slice", "line": "The run stays stopped here."}
    go_on = {"label": "Go on",
             "line": "The push goes out with this as it stands, on your word."}
    if stays:
        go_on["line"] = ("The slice goes on with this in its commits as it "
                         "stands, on your word.")
    if unsettled:
        stop["line"] = ("The run stays stopped. Take it out of the base "
                        "branch's unpushed commits by hand, then start the "
                        "slice again.")
        ask = {"headline": f"Stop the slice, or {'go on' if stays else 'push'} "
                           f"with it: {headline}",
               "options": [stop, go_on], "recommend": "Stop the slice"}
        opening = ("I recommend stopping the slice: a commit that is not "
                   "pushed yet holds this, ")
        opening += (f"and no phase takes it out of one. {stays} That push "
                    "sends every commit, and what it has sent out cannot be "
                    "taken back." if stays else
                    "the push sends every commit, and no phase takes it out "
                    "of one. What a push has sent out cannot be taken back.")
        return {"kind": "decision", **ask}, opening
    fix = {"label": FIX_FIRST,
           "line": "Its phase is gated and reviewed, and the docs run again "
                   "after it."}
    ask = {"headline": (f"Fix it, or go on with it: {headline}" if stays else
                        f"Fix before the push, or push with it: {headline}"),
           "options": [fix, go_on, stop],
           "recommend": "Go on" if clear else fix["label"]}
    if clear:
        opening = ("I recommend going on: the wrap-up read this and found that "
                   "the push does not carry it. That is about the slice's "
                   "commits, which stand, though the wrap-up's own were left "
                   f"out. {stays}").rstrip()
        return {"kind": "decision", **ask}, opening
    opening = (f"I recommend fixing it now. {stays} That push cannot be taken "
               "back, and the fix is one more phase." if stays else
               "I recommend fixing it before the push: what a push has sent "
               "out cannot be taken back, and the fix is one more phase.")
    return {"kind": "decision", **ask}, opening + (
        " A secret or an address that a commit holds goes out with that "
        "commit, whatever a later phase changes: for one, stop the slice.")


def _action_ask(entry: dict, why: dict, stays: str, standing: str,
                failed: list | tuple) -> tuple[dict, list[str]]:
    """(the ask of an entry that is the operator's to do, the paragraphs that
    open it), `failed` what its checks showed."""
    waits = [name for before, name in ((PUSH, "its push"),
                                       (TEST, "its acceptance"))
             if before in why]
    ask = {"kind": "action", "headline": _told(entry)["headline"],
           **{key: entry[key] for key in ("options", "check")
              if entry.get(key)}}
    parts = [("Do this before the slice goes on: "
              f"{_marked(entry, [r for rs in why.values() for r in rs])}. "
              f"{stays} {standing}") if stays else
             "Do this before the slice goes out: "
             f"{_join(waits)} {'wait' if len(waits) > 1 else 'waits'} "
             f"for it. {standing}"]
    if failed:
        parts.append("**Not met yet.** The run checks it again when it "
                     "resumes:\n\n"
                     + "\n".join(f"- {line}" for line in failed))
    return ask, parts


def _test_ask(entry: dict, standing: str, unsettled: bool, clear: bool
              ) -> tuple[dict, list[str]]:
    """(the decision on an entry owed before Acceptance alone, a criterion that
    it says is worded wrong, the paragraphs that open it)."""
    ask = {"kind": "decision",
           "headline": f"Reword a criterion, or check it as it is: "
                       f"{_told(entry)['headline']}",
           "options": [
               {"label": REWORD,
                "line": "It is reworded to what the plan and its rulings "
                        "require and no further, and acceptance checks "
                        "that."},
               {"label": "Go on",
                "line": "It is checked as it is worded, and what the "
                        "slice falls short of comes back as a phase."},
               {"label": "Stop the slice",
                "line": "The run stays stopped here."}],
           "recommend": "Go on" if unsettled or clear else REWORD}
    # A plain note of the wrap-up's can say that the slice falls short too.
    return ask, ["I recommend going on: the criterion is worded right, and "
                 "the slice falls short of it. Acceptance fails it as it "
                 "is worded, and what is missing comes back as a phase."
                 if unsettled else
                 "I recommend going on: the wrap-up read the criterion and "
                 "found its wording right. That holds though its own commits "
                 "were left out: none changed a file this entry names."
                 if clear else
                 "I recommend rewording it"
                 + (", unless what the wrap-up said of it shows that the "
                    "slice falls short of it" if _wrote(entry) else "")
                 + ": acceptance checks each criterion as it is worded, "
                 "so as it stands, work that is right can fail it.", standing]


def _own_answer(entry: dict, fix: str | None) -> list[str]:
    """The entry's own options and its proposal, as its decision tells them.
    `fix` is the answer under which one of the options is picked."""
    parts = []
    own = _option_lines(entry)
    if own:
        parts.append("**Its own options"
                     + (f"**, one of which an answer of `{fix}` may name:"
                        if fix else ":**") + "\n\n" + "\n".join(own))
    if entry.get("proposal"):
        parts.append(f"**Proposal:** {entry['proposal']}")
    return parts


def _ask(loop, entry: dict, why: dict, failed: list | tuple = ()) -> dict:
    """The entry's ask, under its own id: an `action` where it is the
    operator's to do, `failed` what its checks showed, else a decision. The
    recommendation opens it, then why the slice waits on it and what became
    of it, then the entry as the close-out document tells it. For an entry
    whose note says that it is not one to fix first (`standing_unsettled`), or
    that a left-out wrap-up had cleared (`_read_as_clear`), it is another
    recommendation. It names no push that nobody makes (`_stays`)."""
    _, standing = _standing(loop, entry, _first(why))
    unsettled = standing_unsettled(entry, _first(why)) is not None
    clear = not unsettled and all(_read_as_clear(loop, entry, before)
                                  for before in why)
    stays = _stays(loop, entry) if PUSH in why else ""
    fix = None      # the answer under which one of its own options is picked
    if entry.get("kind") == "action":
        ask, parts = _action_ask(entry, why, stays, standing, failed)
    elif PUSH in why:
        fix = None if unsettled else FIX_FIRST
        ask, opening = _push_ask(_told(entry)["headline"], stays, unsettled,
                                 clear)
        parts = [opening,
                 ("It is owed before a push: " if stays else
                  "The push waits on it: ")
                 + f"{_marked(entry, why[PUSH])}. {standing}"]
        if TEST in why:
            parts.append(f"Acceptance waits on it too: "
                         f"{_marked(entry, why[TEST])}. Your answer settles both.")
    else:
        fix = REWORD
        ask, parts = _test_ask(entry, standing, unsettled, clear)
    parts += [_criteria(loop, entry, why), *map(_kept, _section(entry))]
    if ask["kind"] == "decision":
        parts += _own_answer(entry, fix)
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
