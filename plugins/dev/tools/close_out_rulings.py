#!/usr/bin/env python3
"""The close-out report after the operator's answers, for the run's continuation: `absorb`
reads them off the document into the store, `rule` records what was done on each, `settle`
the criterion an operator's action was owed for, and `close` closes the report and counts
what became of its entries. Stdlib only.
"""

import copy
import difflib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import asks
import asks_checks
import asks_document
import run_records
from close_out_edits import _strike, _strike_record
from close_out_entry import (
    PILOT,
    PILOT_RULED_BY,
    RULED_BY,
    _answered_by,
    _note_text,
    _ruled,
    _ruling_text,
    _strike_tail,
    _struck_heading,
    action_criteria,
)
from close_out_routes import route
from close_out_slices import slice_stages, touched_repos
from close_out_store import (
    ReportError,
    _date,
    _find,
    _locked,
    _write_atomic,
    _writing,
    report_path,
    store_path,
)
from close_out_text import _collapse, _lines

# -- the continuation: the answers read back, executed, the report closed ------

def _pending(entry: dict) -> bool:
    """A ruling nobody has carried out yet: the entry is live and holds one."""
    return not entry.get("strike") and _ruled(entry) and not entry["ruling"].get("did")


def _striker(entry: dict) -> str:
    """Who a strike on a ruling is signed by: the operator's ruling, or
    Pilot's where Pilot chose the answer. Where the entry is marked fix now on
    an answer in a later asks document (`fix-now --word`), that one is what the
    fix is made on, and says whose it is."""
    lines = ((entry.get("fix_now") or {}).get("word")
             or (entry.get("ruling") or {}).get("answer_lines") or {})
    return PILOT_RULED_BY if lines and _answered_by(lines) == PILOT else RULED_BY


def _absorb(store: dict, blocks: dict[str, dict], day: str) -> list[str]:
    """The answer lines of each block into the entry of its id: the ruling's
    `answer_lines`. `deferred` closes the entry as Pilot's (struck, its `to`
    named); an action's `done` is what was done on it, which strikes it.
    A block with no answer lines — never answered, or Undone — drops a
    ruling nobody carried out. Returns a line per block."""
    by_id = {e["id"]: e for e in store["entries"]}
    unknown = [bid for bid in blocks if bid not in by_id]
    if unknown:
        raise ReportError(f"close-out.md holds block{'s' if len(unknown) > 1 else ''} "
                          f"{', '.join(unknown)}, which no entry of the store is: it is "
                          "not this store's document")
    out = []
    for bid, block in blocks.items():
        entry, lines = by_id[bid], block["lines"]
        ruling = entry.get("ruling") or {}
        if not lines:
            if _pending(entry):
                entry["ruling"] = None
            out.append(f"{bid}  open")
            continue
        if ruling.get("answer_lines") != lines:
            entry["ruling"] = ruling = {"answer_lines": lines, "did": ruling.get("did"),
                                        "date": day}
        who = _answered_by(lines)
        if not entry.get("strike"):
            if lines.get("answer") == asks_checks.DEFERRED:
                _strike(entry, f"deferred to {lines.get('to')} by {who}", PILOT, None, day)
            elif "done" in lines:
                ruling["did"] = _collapse(lines.get("note")) or f"done {lines['done']}"
                _strike(entry, f"done by {who}: {ruling['did']}", _striker(entry), None, day)
        out.append(f"{bid}  {asks.state({'answer_lines': lines})}")
    return out


def absorb_report(slice_dir: Path | str, date: str | None = None) -> list[str]:
    """Read close-out.md, as Pilot wrote it back, into the store: every
    block's answer lines into its entry's ruling (`_absorb`). Refused,
    nothing written, on a document Pilot's reader would refuse or one whose
    blocks are no entries of the store. Returns a line per block, its id and
    state."""
    day = _date(date)
    path = report_path(slice_dir)
    with _writing(slice_dir) as store:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as e:
            raise ReportError(f"{path} cannot be read: {e}") from None
        try:
            blocks = asks_document.read_back(text)
        except asks_checks.AskError as e:
            raise ReportError(f"{path} cannot be read back: {e}") from None
        if not blocks:
            raise ReportError(f"{path} holds no block: there is nothing to read back")
        return _absorb(store, blocks, day)


# How long each git command of `rule --commit`'s check may take before the
# commit is refused.
GIT_CHECK_TIMEOUT = 30


def _git_check(repo: Path | str, *args: str) -> subprocess.CompletedProcess:
    """One git command of `rule --commit`'s check, run in `repo`; one that
    cannot run or does not answer in time is a ReportError."""
    cmd = ["git", "-C", str(repo), *args]
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=GIT_CHECK_TIMEOUT,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        raise ReportError(f"`{shlex.join(cmd)}` did not answer within "
                          f"{GIT_CHECK_TIMEOUT}s — no commit was recorded") from None
    except OSError as e:
        raise ReportError(f"`{shlex.join(cmd)}` cannot run: {e} — no commit was "
                          "recorded") from None


def _commit_on_upstream(repo: Path | str, commit: str) -> None:
    """Refuse `commit` unless it is a commit of `repo` that the upstream of
    the branch checked out there holds. The upstream is read from its
    remote-tracking ref, which a push updates, so nothing is fetched. A hash
    taken before its push is rewritten by the `git pull --rebase` that
    precedes the push, and names a commit that never reaches the remote."""
    found = _git_check(repo, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    if found.returncode != 0 or not found.stdout.strip():
        why = _collapse(found.stderr)
        raise ReportError(f"{commit} is no commit in {repo}" + (f": {why}" if why else ""))
    sha = found.stdout.strip()
    upstream = _git_check(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0 or not upstream.stdout.strip():
        head = _git_check(repo, "rev-parse", "--abbrev-ref", "HEAD")
        branch = (head.stdout.strip() if head.returncode == 0 else "") or "HEAD"
        why = _collapse(upstream.stderr)
        raise ReportError(f"{commit} is not on an upstream: {branch} in {repo} has none"
                          + (f" — git: {why}" if why else ""))
    up = upstream.stdout.strip()
    held = _git_check(repo, "merge-base", "--is-ancestor", sha, "@{u}")
    if held.returncode == 1:
        raise ReportError(f"{commit} is not on {up} in {repo}: push it first — git pull "
                          "--rebase, then git push — and record the hash it has there")
    if held.returncode != 0:
        raise ReportError(f"{commit} cannot be checked against {up} in {repo}: "
                          + (_collapse(held.stderr) or f"git exited {held.returncode}"))


def rule_entry(slice_dir: Path | str, eid: str, did: str,
               commit: str | None = None, date: str | None = None,
               repo: Path | str | None = None) -> str:
    """Record what the continuation did on an entry's ruling — "carded as
    P-12", "folded into slice 031", "closed" — which strikes the entry. The
    ruling is the answer lines `absorb` read back, or `fix-now --word` took
    from a later document; an entry without one has nothing to act on.
    Returns the ruling as the record shows it.

    A commit is recorded only once the upstream of the branch checked out in
    `repo` — the repository holding the slice folder when it is None — holds
    it: a hash taken before the push names a commit the push's `git pull
    --rebase` rewrites, which never reaches the remote. Any other commit is
    refused, whether or not the repo's push is held, and nothing is written;
    without a commit, no git runs.

    An entry whose ruling records what was done already has it replaced
    (`_rerule`): a ruling reversed, or carried out again."""
    did = _collapse(did)
    if not did:
        raise ReportError("--did is empty")
    commit = _collapse(commit) or None
    day = _date(date)
    with _writing(slice_dir) as store:
        entry = _find(store, eid)
        if not _ruled(entry):
            raise ReportError(f"{entry['id']} holds no ruling to act on: `absorb` reads "
                              "the answers of close-out.md back first")
        if entry["ruling"].get("did"):
            _rerule(entry, did, commit, day, slice_dir if repo is None else repo)
            return f"{entry['id']}: {_ruling_text(entry)}"
        struck = entry.get("strike")
        if commit and not (struck and struck.get("commit")):
            _commit_on_upstream(slice_dir if repo is None else repo, commit)
        entry["ruling"]["did"] = did
        if not struck:
            _strike(entry, did, _striker(entry), commit, day)
        elif commit and not struck.get("commit"):
            struck["commit"] = commit
        return f"{entry['id']}: {_ruling_text(entry)}"


def _rerule(entry: dict, did: str, commit: str | None, day: str,
            repo: Path | str) -> None:
    """A second `rule` on an entry: `did` replaces what the ruling says was
    done, the earlier words kept as a history note. The strike the rule or
    the read-back wrote — its reason the earlier words, or `done by <who>:`
    and them — takes the new words and today's date; any other strike's
    reason stays. A commit given is checked, unless the strike holds it
    already, and replaces the strike's; none given leaves it. The same
    words and no other commit change nothing, and are refused."""
    ruling = entry["ruling"]
    old = ruling["did"]
    struck = entry.get("strike")
    held = (struck or {}).get("commit")
    new_commit = commit is not None and commit != held
    if did == old and not new_commit:
        raise ReportError(f"rule changes nothing on {entry['id']}: it records that done "
                          f"already — {old}" + (f" ({held})" if held and held not in old
                                                else ""))
    if new_commit:
        _commit_on_upstream(repo, commit)
    was = old
    if new_commit:
        was += (f" ({held})" if held not in old else "") if held else ", no commit"
    entry["notes"].append({"by": _striker(entry), "date": day,
                           "text": [f"what was done replaced — was: {was}"],
                           "history": "ruling"})
    ruling["did"] = did
    if not struck:
        _strike(entry, did, _striker(entry), commit, day)
        return
    reason = struck.get("reason") or ""
    if reason == old or (reason.startswith("done by ") and reason.endswith(f": {old}")):
        struck["reason"] = reason.removesuffix(old) + did
        struck["date"] = day
    if new_commit:
        struck["commit"] = commit


# What became of each entry of a closed report, as the run records count
# it (`runner-state.md` § The run records has the mapping): a strike's
# reason that hands the entry on, a card or a Pilot project named in what
# was done.
HANDED_ON = ("folded into", "deferred to")
_CARD_ID_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
_CARDED_RE = re.compile(r"\bcard(?:ed)?\b", re.IGNORECASE)
_PROJECT_RE = re.compile(r"\bPilot project https?://\S")


def entry_fate(entry: dict) -> str:
    """An entry's fate, one of `fixed`, `carded` and `closed`, the first
    that holds: carded where its strike hands it on — folded into another
    slice, deferred to Pilot's work; fixed where its strike names a commit,
    a change landed for it; carded where what was done on it, or its
    strike's reason, names a card id and the word card, or the link of a
    Pilot project; else closed, with no change."""
    strike = entry.get("strike") or {}
    reason = strike.get("reason") or ""
    if reason.startswith(HANDED_ON):
        return "carded"
    if strike.get("commit"):
        return "fixed"
    did = (entry.get("ruling") or {}).get("did") or ""
    if any((_CARDED_RE.search(text) and _CARD_ID_RE.search(text))
           or _PROJECT_RE.search(text) for text in (did, reason)):
        return "carded"
    return "closed"


def fates(store: dict) -> dict | None:
    """The report's entries by fate (`entry_fate`): `entries`, `fixed`,
    `carded` and `closed`, which add up to `entries`. None while an entry
    is live and the report is not closed: its fate is not told yet."""
    entries = [e for e in store.get("entries") or [] if isinstance(e, dict)]
    if not store.get("closed") and any(not e.get("strike") for e in entries):
        return None
    counts = {"entries": len(entries), "fixed": 0, "carded": 0, "closed": 0}
    for entry in entries:
        counts[entry_fate(entry)] += 1
    return counts


def _keep_fates(slice_dir: Path | str, store: dict) -> None:
    """The closed report's fates (`fates`) in the slice's slice.json in its
    run records, beside what the loops wrote there. Bookkeeping: a failure
    is a warning, and the close stands."""
    def warn(line: str) -> None:
        print(f"warning: {line}", file=sys.stderr)

    try:
        counts = fates(store)
        folder = run_records.run_records_dir(Path(slice_dir))
        if counts is None or folder is None:
            return
        run_records.keep_slice_facts(run_records.RunRecords(folder, warn), slice_dir,
                                     {"close_out": counts})
    except Exception as e:
        warn(f"the close-out's fates not kept in the run records ({type(e).__name__}: {e})")


def close_report(slice_dir: Path | str, by: str | None = None,
                 date: str | None = None) -> tuple[int, list[str]]:
    """Close the report once the continuation has carried out its answers:
    every entry still live is struck as closed with the report, but one that
    holds a ruling nobody carried out, which stays, and a report that keeps
    one is not closed. An entry the table closed keeps why in its reason —
    the route its labels took — since the strike puts it in the record, where
    no route is computed. Returns how many entries were closed, and the ids
    that stay."""
    day = _date(date)
    who = _collapse(by) or None
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    with _writing(slice_dir) as store:
        if store.get("closed"):
            raise ReportError(f"the report was closed on {store['closed']['date']}")
        n, stay = 0, []
        for entry in store["entries"]:
            if entry.get("strike"):
                continue
            if _pending(entry):
                stay.append(entry["id"])
                continue
            key, words = route(entry, touched, stages)
            reason = f"closed with the report, {day}"
            if key.startswith("closed:"):
                reason += f", as the table routed it: {words.removeprefix('closed — ')}"
            _strike(entry, reason, who, None, day)
            n += 1
        if not stay:
            store["closed"] = {"date": day, "by": who}
            closed = copy.deepcopy(store)
    if not stay:
        _keep_fates(slice_dir, closed)
    return n, stay


# -- settle: a criterion owed after an operator's action ------------------------------

VERIFICATION_NAME = "verification.json"
SETTLE_VERDICTS = ("pass", "fail")

# A rationale a settle replaces instead of following: Acceptance's
# one-sentence placeholder for what only the action proves, opening `Needs`
# ("Needs the display."). An inner sentence break, `;` or `:` makes it more
# than the placeholder, and it is kept.
_NEEDS_PLACEHOLDER_RE = re.compile(r"Needs\b[^.;:!?]*[.!?]?")


def _verification_doc(slice_dir: Path | str) -> tuple[Path, str, dict]:
    """verification.json's path, its text and its data — refused when it is
    missing, unreadable, or not an object with an `items` list."""
    path = Path(slice_dir) / VERIFICATION_NAME
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ReportError(f"{path} does not exist — no criterion to settle") from None
    except OSError as e:
        raise ReportError(f"{path} is unreadable: {e}") from None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ReportError(f"{path} is not valid JSON: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ReportError(f"{path} is not an object with an `items` list")
    return path, raw, data


def _dump_like(raw: str, data) -> str:
    """`data` as JSON written the way `raw`, the file it replaces, is: the
    first of ensure_ascii off or on × indent 2 or 4 whose dump of `raw`'s
    own data gives `raw` back byte for byte, its trailing newline or none
    kept; when none does, the one whose dump differs from it in the fewest
    lines. The slices' verification.json files are written both ways — one
    holds `\\u2014` escapes, another a literal `—` — so no one setting is
    safe: a round-trip under the wrong one rewrites every line that holds
    an escape, and a one-item change becomes a diff of the whole file."""
    original = json.loads(raw)
    newline = "\n" if raw.endswith("\n") else ""
    old = raw.splitlines()

    def dump(obj, ensure_ascii: bool, indent: int) -> str:
        return json.dumps(obj, indent=indent, ensure_ascii=ensure_ascii) + newline

    def lines_changed(fmt: tuple[bool, int]) -> int:
        matcher = difflib.SequenceMatcher(None, old, dump(original, *fmt).splitlines(),
                                          autojunk=False)
        return sum(max(i2 - i1, j2 - j1)
                   for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal")

    formats = [(ensure_ascii, indent) for ensure_ascii in (False, True) for indent in (2, 4)]
    fmt = next((f for f in formats if dump(original, *f) == raw), None)
    if fmt is None:
        fmt = min(formats, key=lines_changed)
    return dump(data, *fmt)


def _settled_reason(listed: list[str], verdicts: dict) -> str:
    """The reason a settle strikes an action with: `settled V17 pass in
    verification.json`, every criterion it settles with its verdict."""
    settled = ", ".join(f"{v} {verdicts.get(v)}" for v in listed)
    return f"settled {settled} in {VERIFICATION_NAME}"


def _settled_rationale(held, verdict: str, after: str, day: str,
                       again: bool = False) -> str:
    """The rationale a settle without `--rationale` leaves: `Settled
    <verdict> after <owed_after>, <date>.` after the rationale `held`, one
    space between, a `.` closing a held one that ends in no `.`, `!` or `?`;
    the sentence alone where `held` is empty, not a string, or a `Needs …`
    placeholder (`_NEEDS_PLACEHOLDER_RE`). `again`, a settle of a criterion
    settled already, first takes off the Settled sentence an earlier settle
    left at the end of `held`, so a reversal replaces it and a second is
    never stacked."""
    collapsed = _collapse(after)
    sentence = f"Settled {verdict} after {collapsed}, {day}."
    text = held.strip() if isinstance(held, str) else ""
    if again:
        earlier = re.search(rf"(?:^|\s)Settled (?:{'|'.join(SETTLE_VERDICTS)}) after "
                            rf"{re.escape(collapsed)}, \d{{4}}-\d{{2}}-\d{{2}}\.\Z", text)
        if earlier:
            text = text[:earlier.start()].rstrip()
    if not text or _NEEDS_PLACEHOLDER_RE.fullmatch(text):
        return sentence
    if not text.endswith((".", "!", "?")):
        text += "."
    return f"{text} {sentence}"


def _by_settle(strike: dict) -> bool:
    """Whether a settle wrote this strike: `settled … in verification.json`."""
    reason = strike.get("reason") or ""
    return reason.startswith("settled ") and reason.endswith(f" in {VERIFICATION_NAME}")


def _resettled_note(vid: str, prior: dict, by: str | None, day: str,
                    strike: dict | None) -> dict:
    """The history note a settle of `vid` again leaves on an action that
    answered it: the verdict and the rationale it replaced and, where it
    rewrote the action's strike, the strike that was."""
    text = [f"{vid} settled again — was: {prior['verdict']}"]
    if prior.get("rationale"):
        text += ["", f"Its rationale was: {prior['rationale']}"]
    if strike is not None:
        text += ["", f"Strike replaced — was: {_strike_tail(strike)}"]
    return {"by": _collapse(by) or "settle", "date": day, "text": text,
            "history": "settled"}


def _settle_entries(store: dict, vid: str, verdicts: dict, by: str | None,
                    day: str, prior: dict | None = None) -> list[str]:
    """The live actions a settle of `vid` answers, each one that settles it
    (`action_criteria`): struck once every criterion it settles is `pass` or
    `fail` in `verdicts` (verification.json as the settle leaves it), and
    given a note naming what is still owed until then. With `prior` — the
    verdict and rationale a settle of `vid` again replaces — a struck action
    that answers `vid` takes a history note of them too: a strike a settle
    wrote is written again from `verdicts`, the note keeping the one it
    replaces; any other strike stays. Returns one line per entry changed."""
    done: list[str] = []
    for entry in store["entries"]:
        listed = action_criteria(entry)
        if vid not in listed:
            continue
        struck = entry.get("strike")
        if struck:
            if prior is None:
                continue
            rewrite = _by_settle(struck)
            note = _resettled_note(vid, prior, by, day, struck if rewrite else None)
            entry["notes"].append(note)
            if rewrite:
                entry["strike"] = _strike_record(_settled_reason(listed, verdicts), by,
                                                 struck.get("commit"), day)
                done.append(_struck_heading(entry))
            else:
                done.append(f"{entry['id']} noted: {_note_text(note)}")
            continue
        owed = [v for v in listed if verdicts.get(v) not in SETTLE_VERDICTS]
        if not owed:
            _strike(entry, _settled_reason(listed, verdicts), by, None, day)
            done.append(_struck_heading(entry))
            continue
        note = {"by": _collapse(by) or "settle", "date": day,
                "text": _lines(f"{vid} settled {verdicts[vid]} in {VERIFICATION_NAME}; "
                               f"{', '.join(owed)} still owed.")}
        entry["notes"].append(note)
        done.append(f"{entry['id']} noted: {_note_text(note)}")
    return done


def settle_criterion(slice_dir: Path | str, vid: str, verdict: str,
                     evidence: list[str], rationale: str | None = None,
                     by: str | None = None) -> list[str]:
    """Settle a criterion owed after an operator's action, once it has
    happened: its verdict, rationale and evidence into verification.json —
    `owed_after` kept, the record that it was proven after the run, the
    evidence added after Acceptance's, a sentence naming the action and
    the date put after the rationale Acceptance wrote, in place of an
    empty one or a `Needs …` placeholder (`_settled_rationale`), a
    `rationale` given replacing the whole — and the actions that waited on
    it struck or noted (`_settle_entries`). Refused, nothing written, on a
    criterion without `owed_after` or with a verdict other than `owed`,
    none, or one a settle writes (`pass`, `fail`). verification.json is
    written after the store, so a store write refused leaves both as they
    were; a slice without a store has nothing to strike and gets
    verification.json alone. An action the read-back struck as done already
    stays as it is.

    A criterion settled already is settled again — a ruling reversed, on a
    closed report too: the verdict replaced, the Settled sentence an
    earlier settle wrote replaced rather than a second added after it, the
    evidence not held yet added after what it holds, and every action that
    answers it, struck or live, given the earlier verdict as a history note,
    the strike a settle wrote written again (`_settle_entries`). A settle again
    whose verdict, rationale and evidence the criterion holds already
    changes nothing, and is refused. Returns one line per thing done."""
    vid = vid.strip()
    if verdict not in SETTLE_VERDICTS:
        raise ReportError(f"unknown verdict {verdict!r}; one of " + ", ".join(SETTLE_VERDICTS))
    evidence = [e.strip() for e in evidence]
    if not evidence or not all(evidence):
        raise ReportError("settle needs --evidence: the operator's words, or what was "
                          "observed once the action had happened")
    if rationale is not None and not rationale.strip():
        raise ReportError("--rationale is empty")
    day = _date(None)
    with _locked(slice_dir):
        path, raw, data = _verification_doc(slice_dir)
        item = next((i for i in data["items"]
                     if isinstance(i, dict) and i.get("id") == vid), None)
        if item is None:
            raise ReportError(f"no criterion {vid} in {path}")
        after = item.get("owed_after")
        if not isinstance(after, str) or not after.strip():
            raise ReportError(f"{vid} has no owed_after — settle takes a criterion owed "
                              "after an operator's action; acceptance settles the rest")
        held = item.get("verdict")
        again = held in SETTLE_VERDICTS
        if held not in (None, "owed") and not again:
            raise ReportError(f"{vid}'s verdict is {held!r} already — settle takes a "
                              "criterion still owed (verdict owed, or none), or one it "
                              f"settled ({' or '.join(SETTLE_VERDICTS)})")
        kept = item.get("evidence")
        if isinstance(kept, str):
            kept = [kept] if kept.strip() else []
        elif not isinstance(kept, list):
            kept = [kept] if kept else []
        new_rationale = (rationale.strip() if rationale is not None
                         else _settled_rationale(item.get("rationale"), verdict, after, day,
                                                 again=again))
        added = [e for e in dict.fromkeys(evidence) if e not in kept] if again else evidence
        prior = {"verdict": held, "rationale": item.get("rationale")} if again else None
        if again and verdict == held and new_rationale == item.get("rationale") \
                and not added:
            raise ReportError(f"settle changes nothing on {vid}: it is {held} already, "
                              "with that rationale and every --evidence given")
        item["verdict"] = verdict
        item["rationale"] = new_rationale
        item["evidence"] = [*kept, *added]
        text = _dump_like(raw, data)
        verdicts = {i.get("id"): i.get("verdict") for i in data["items"]
                    if isinstance(i, dict)}
        done = [f"{vid} settled {verdict} in {VERIFICATION_NAME}"
                + (f", replacing {held}" if again else "")]
        if store_path(slice_dir).exists():
            with _writing(slice_dir) as store:
                done += _settle_entries(store, vid, verdicts, by, day, prior)
        _write_atomic(path, text)
    return done
