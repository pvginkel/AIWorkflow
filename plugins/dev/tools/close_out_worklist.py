#!/usr/bin/env python3
"""What waits in the close-out report, and for what: the wrap-up's work list, what is owed
before the push and before Acceptance, the counts, and the list an agent reads before it
appends.

What is owed is computed as the routes are, never stored: before the push
(`owed_before_push()`: a live entry due before it, or in a sensitive area) and before
Acceptance (`owed_before_test()`: one due before it). An entry leaves either list struck,
or on a note that clears it (`note --clears`) until an amendment ends that
(`standing_clear()`); a note `--unsettled` leaves it there (`standing_unsettled()`). The
work list hands both to the wrap-up, and the run loop holds the delivery on what is left;
whether a commit since the note touched a file the entry names (`names_file()`) is the
loop's to say, since the store has no git. Stdlib only.
"""

import re
from collections.abc import Callable
from pathlib import Path

from close_out_entry import (
    _ID_RE,
    DROPPED,
    _headline_with_grade,
    _id_key,
    _provenance,
    _ruled,
    _strike_tail,
)
from close_out_labels import KINDS, OLD_LETTERS, _triage_words, effective_labels, names_repo
from close_out_routes import PLACES, _elsewhere, report_section, route, table_route
from close_out_slices import _verification, pushed_repos, slice_stages, touched_repos
from close_out_store import CLEARABLE, _read_store
from close_out_text import _collapse, _plural

# -- what is owed before the push and before Acceptance ---------------------------

# What the slice's push must not carry, and what its Acceptance would fail as
# worded or could not run without. No agent works the report between the
# wrap-up and either, so these pick the entries whose author said they are due
# before it (`--due`: DHCPApp slice 001's B3, production addresses in a public
# repo's tests; AnsibleSpecs slice 058's P3, V15 worded against ruling D2) and,
# for the push, those in a sensitive area: secrets, stored data, a wire
# contract. `severe` alone is no ground: it says how bad the problem is, not
# that the push carries it.
_CRITERION_RE = re.compile(r"\bV(\d+)\b")

# What a relabel changes, its kind among it, that can have an entry owed
# (`_push_reasons`). A due date is no label, and an amendment gives it.
OWED_ON = frozenset({"kind", "area", "repo"})


def _standing(entry: dict, before: str, key: str) -> dict | None:
    """The last note that settled the entry one way or the other for
    `before`, one of CLEARABLE, where that way is `key`, `clears` or
    `unsettled` — unless the entry was amended since, as what the note is
    about is then not what the entry says. A note replaced is history and
    says nothing; the run loop's, that the wrap-up was left out, says what
    the wrap-up's own did."""
    for note in reversed(entry.get("notes") or []):
        if note.get("history") == "amend":
            return None
        if note.get("history") in (None, DROPPED) and before in (
                note.get("clears"), note.get("unsettled")):
            return note if note.get(key) == before else None
    return None


def standing_clear(entry: dict, before: str) -> dict | None:
    """The note that clears the entry for the push, or for Acceptance
    (`_standing`). None without one."""
    return _standing(entry, before, "clears")


def standing_unsettled(entry: dict, before: str) -> dict | None:
    """The note that says the entry holds the push, or Acceptance, up and
    is not one to fix first (`_standing`). None without one."""
    return _standing(entry, before, "unsettled")


def _push_reasons(entry: dict, repos: set[str] | None) -> list[str]:
    """Why an entry is owed before the push: it is due before it, whatever
    its kind; its area is sensitive, unless it is an improvement or its fix
    lives in a repository the slice cannot push (`repos`, those it can)."""
    lab = effective_labels(entry) or {}
    reasons = ["due before the push"] if entry.get("due") == "push" else []
    if (entry.get("kind") != "improvement" and lab.get("area") == "sensitive"
            and (not names_repo(lab.get("repo"))
                 or _elsewhere(lab, repos) is None)):
        reasons.append("its area is sensitive")
    return reasons


def _test_reasons(entry: dict, criteria: dict[int, str]) -> list[str]:
    """What an entry due before Acceptance names: the criteria in its
    headline, body or proposal, as verification.json spells them (`criteria`,
    by number), in number order (`V1` names V01) — or, naming none, that it
    is due."""
    if entry.get("due") != "test":
        return []
    texts = [_collapse(entry.get("headline")), _collapse(entry.get("proposal")),
             *(entry.get("body") or [])]
    named = {int(n) for text in texts for n in _CRITERION_RE.findall(text)}
    return ([criteria[n] for n in sorted(named & criteria.keys())]
            or ["due before acceptance"])


def _owing(slice_dir: Path | str, before: str) -> Callable[[dict], list[str]]:
    """What gives the reasons an entry is owed before `before`, one of
    CLEARABLE, whatever struck or cleared it; none where it is not owed."""
    if before == "push":
        repos = pushed_repos(slice_dir)
        return lambda entry: _push_reasons(entry, repos)
    criteria: dict[int, str] = {}
    for vid in _verification(slice_dir):
        m = re.fullmatch(r"V(\d+)", str(vid))
        if m:
            criteria.setdefault(int(m.group(1)), str(vid))
    return lambda entry: _test_reasons(entry, criteria)


# Whether a commit since the note touched a file the entry names (`names_file`):
# the caller's to answer, since the store has no git.
Touched = Callable[[dict, dict], bool]


def _owed(slice_dir: Path | str, before: str, touched: Touched | None,
          entries: list[dict] | None = None) -> list[tuple[dict, list[str]]]:
    """(entry, the reasons) for every live entry owed before `before`
    (`_owing`), in id order, but one a standing note clears — unless
    `touched(entry, note)` is given and says the code moved under that note.
    Reads the store, never writes it, or takes `entries` in its place."""
    reasons_of = _owing(slice_dir, before)
    out = []
    for entry in _read_store(slice_dir)["entries"] if entries is None else entries:
        reasons = [] if entry.get("strike") else reasons_of(entry)
        if not reasons:
            continue
        note = standing_clear(entry, before)
        if note is None or (touched is not None and touched(entry, note)):
            out.append((entry, reasons))
    return sorted(out, key=lambda item: _id_key(item[0]))


def owed_before_push(slice_dir: Path | str, touched: Touched | None = None
                     ) -> list[tuple[dict, list[str]]]:
    """What may describe something the slice's push must not carry
    (`_push_reasons`, `_owed`)."""
    return _owed(slice_dir, "push", touched)


def owed_before_test(slice_dir: Path | str, touched: Touched | None = None
                     ) -> list[tuple[dict, list[str]]]:
    """What Acceptance would fail as worded, or could not run without:
    the entries that say a criterion is worded wrong, and the actions, its
    preconditions (`_test_reasons`, `_owed`)."""
    return _owed(slice_dir, "test", touched)


def owed_of(slice_dir: Path | str, entries: list[dict]) -> set[str]:
    """The ids of those of `entries`, whatever the store holds, that are owed
    before the push or before Acceptance."""
    return {entry["id"] for before in CLEARABLE
            for entry, _ in _owed(slice_dir, before, None, entries)}


def operators_word(note: dict) -> bool:
    """Whether a clearing note is the operator's answer, which the run-slice
    session writes, or a person's own. Any other author's is an agent's
    reading of the code as it stood."""
    return bool(_OPERATORS_BY_RE.match(note["by"]))


def preconditions(slice_dir: Path | str) -> list[tuple[dict, str]]:
    """The actions Acceptance ran on, in id order, each with how it came
    to be met: struck, or live with an agent's note that it is. One the
    operator went on without is no precondition anybody met, and is left
    out."""
    out = []
    for entry in _read_store(slice_dir)["entries"]:
        if entry.get("kind") != "action" or entry.get("due") != "test":
            continue
        struck, note = entry.get("strike"), standing_clear(entry, "test")
        if struck:
            out.append((entry, _collapse(struck["reason"])))
        elif note is not None and not operators_word(note):
            out.append((entry, _collapse(" ".join(note["text"]))))
    return sorted(out, key=lambda item: _id_key(item[0]))


def names_file(entry: dict, path: str, repo: str) -> bool:
    """Whether the entry's text names the repo-relative `path` of `repo`, its
    folder's name, as a file: by
    its name where that has an extension or a capital (`Jenkinsfile`), by the
    end of its path (`app/foo.py` for `src/app/foo.py`), or by a longer path
    that holds the repo (`Repo/src/app/foo.py`, an absolute one). Whatever
    stands round the name — a line number, punctuation, backticks — is no part
    of it, and a directory names no file in it. The text is the author's, and
    what the wrap-up wrote is not read: its clearing note names files to say
    why they hold nothing up, and its restatement and its proposal those that
    a later fix would touch."""
    parts = [part for part in path.split("/") if part not in ("", ".")]
    texts = [entry.get("headline"), *(entry.get("body") or []),
             entry.get("consequence"), _provenance(entry)]
    if not _WRAP_UP_BY_RE.match(entry.get("proposal_by") or ""):
        texts.append(entry.get("proposal"))
    # Its own name is in every spelling, and few of a repository's paths have it.
    texts = [text for text in texts if text and parts and parts[-1] in text]
    if not texts:
        return False
    tails = ["/".join(parts[i:]) for i in range(len(parts))]
    # Whole names only: `foo.py` is not in `barfoo.py`, `other/foo.py`,
    # `foo.pyi`, `foo.py.bak` or `foo.py/`.
    spelled = [rf"(?<![\w./~+-])(?:\./)?{re.escape(tail)}" for tail in tails
               if "/" in tail or re.search(r"\.\w|[A-Z]", tail)]
    spelled.append(rf"(?<![\w.-]){re.escape(repo)}/{re.escape(tails[0])}")
    pattern = re.compile(rf"(?:{'|'.join(spelled)})(?![\w/]|[.-]\w)")
    return any(pattern.search(text) for text in texts)


# -- worklist ----------------------------------------------------------------

# The --by the wrap-up signs with: its dispatch names none, and it writes
# `wrap-up`, at times with the slice after it (`wrap-up, slice 022`).
_WRAP_UP_BY_RE = re.compile(r"(the )?wrap[- ]up\b", re.I)
# The run-slice session signs what the operator answered (its skill gives the
# command), and a person who writes in the report by hand is the operator.
_OPERATORS_BY_RE = re.compile(r"(the )?(run-slice|operator)\b", re.I)


def _asked(entry: dict, touched: set[str] | None,
           stages: dict | None = None) -> str | None:
    """What the wrap-up is asked to do with an entry, None when it waits for
    nothing. An entry the operator has ruled on is theirs, whatever its
    route: it does not wait. One the table closed waits for nothing. One
    that comes to the operator is asked a
    `note` where it is a risk, else a `vet`: the checks the operator would
    otherwise have to make before ruling — and, a card its author asks for,
    its section held to the card it files. The run loop's ask to land a
    left-out wrap-up (`left_out`) is the driver's, and waits for no
    wrap-up."""
    if entry.get("strike") or entry.get("wrap_up") or _ruled(entry) \
            or entry.get("left_out"):
        return None
    key, _ = table_route(entry, touched, stages)
    if key == "unlabelled":
        return "label — give it its labels from its text"
    if key == "wrap-up:fold":
        return f"fold — fold it into slice {entry['labels']['for']}"
    if key == "wrap-up:fix":
        return "fix"
    if key == "wrap-up:look":
        return "look — give the label the author could not"
    if key == "wrap-up:fix-or-card":
        return "fix or card"
    if key == "wrap-up:improvement":
        return "improve — a small change, within the bar"
    if key == "operator:risk":
        return "note — note what the code says under it; the entry stays the operator's"
    if key == "card:author":
        return ("vet — a card its author asks for: before the operator reads it, what a "
                "command settles, and its section the card it files (`restate`)")
    if key.startswith(("operator:", "card:")):
        return ("vet — before the operator reads it: what a command settles, a proposal "
                "where none, its vehicle")
    return None


def worklist(slice_dir: Path | str) -> list[tuple[dict, str]]:
    """(entry, what is asked) for every entry that waits for the wrap-up,
    in order of arrival."""
    store = _read_store(slice_dir)
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    out = []
    for entry in store["entries"]:
        asked = _asked(entry, touched, stages)
        if asked:
            out.append((entry, asked))
    return out


def _owed_block(what: str, do: str, rows: list[tuple[dict, list[str]]]) -> str | None:
    """Entries owed before the push or Acceptance, a row each, under a
    line that says what they are and what is to be done with them; None
    without any."""
    if not rows:
        return None
    out = [f"{_plural(len(rows), 'entry', 'entries')} owed before {what} — {do}"]
    out += [f"{entry['id']} — {_headline_with_grade(entry)} ({'; '.join(reasons)})"
            for entry, reasons in rows]
    return "\n".join(out)


def _owed_blocks(slice_dir: Path | str) -> list[str]:
    """What is owed before the push, then before Acceptance: the entries
    that say a criterion is worded wrong apart from the actions, which are
    the operator's to do and are read alone."""
    wording, preconditions = [], []
    for entry, names in owed_before_test(slice_dir):
        said = [", ".join(names)]
        if entry.get("kind") != "action":
            wording.append((entry, said))
            continue
        if entry.get("check"):
            said.append(f"check: {entry['check']}")
        preconditions.append((entry, said))
    blocks = (
        _owed_block("the push", "for each, fix what the push would carry and strike the "
                    "entry, naming the commit that fixed it, or say why the push does not "
                    "carry it with `note --clears push`; one with neither holds the "
                    "delivery", owed_before_push(slice_dir)),
        _owed_block("the test: a criterion worded wrong", "for each, reword the criterion "
                    "to what the plan and its rulings require, no further, and strike the "
                    "entry, naming the commit, or say why the wording stands with `note "
                    "--clears test`; one with neither holds the delivery", wording),
        _owed_block("the test: a precondition, the operator's to set up", "for each, read "
                    "whether it holds, changing nothing, and where it does, say what you "
                    "read with `note --clears test`; one without that note holds the "
                    "delivery", preconditions))
    return [block for block in blocks if block]


def _worklist_items(slice_dir: Path | str) -> str | None:
    """`worklist`, an entry each under a line that counts them; None without
    any."""
    items = worklist(slice_dir)
    if not items:
        return None
    verb = "waits" if len(items) == 1 else "wait"
    out = [f"{_plural(len(items), 'entry', 'entries')} {verb} for the wrap-up"]
    for entry, asked in items:
        out.append(f"{entry['id']} · {asked}")
        out.append(f"    {_headline_with_grade(entry)}")
        triage = _triage_words(entry)
        if triage:
            out.append(f"    Triage: {triage}")
        out.append(f"    Consequence: {entry['consequence']}" if entry.get("consequence")
                   else "    (no Consequence line)")
        if entry.get("proposal"):
            out.append(f"    Proposal: {entry['proposal']}")
    return "\n".join(out)


def worklist_view(slice_dir: Path | str) -> str:
    """The wrap-up's work: what waits for it (`worklist`), then what is owed
    before the push and before Acceptance. An entry in both owes both:
    its mark, and its fix or its clearing note."""
    blocks = [_worklist_items(slice_dir), *_owed_blocks(slice_dir)]
    return "\n\n".join(block for block in blocks if block) or "nothing waits for the wrap-up"


# -- counts ------------------------------------------------------------------

# The counts line's word for each place, in the order of PLACES.
COUNT_NAMES = ("to you", "card requests", "wrap-up", "unlabelled", "closed", "record")
# The smoke counts that trail the counts line when there are any.
NO_CONSEQUENCE = "no_consequence"
NO_PROVENANCE = "no_provenance"
NO_PROPOSAL = "no_proposal"


def entry_counts(slice_dir: Path | str) -> dict[str, int]:
    """Live entries per place of the report — the events in the record
    counted, the struck ones not — then live entries per id letter (the
    old letters only where the store holds such entries), then the smoke
    counts: live entries without a Consequence, or without a Provenance
    line where neither the restatement nor the entry gives one, as the
    document shows it; and those that come to the operator (to you, card
    requests) without a proposal, or a decision without its options."""
    store = _read_store(slice_dir)
    touched, stages = touched_repos(slice_dir), slice_stages(slice_dir)
    counts = dict.fromkeys(COUNT_NAMES, 0)
    by_name = dict(zip(PLACES, COUNT_NAMES, strict=True))
    letters = dict.fromkeys(KINDS.values(), 0)
    for entry in store["entries"]:
        m = _ID_RE.fullmatch(entry["id"])
        if m and m.group(1) in OLD_LETTERS:
            letters.setdefault(m.group(1), 0)
    no_consequence = no_provenance = no_proposal = 0
    for entry in store["entries"]:
        if entry.get("strike"):
            continue
        key, _ = route(entry, touched, stages)
        counts[by_name[report_section(key)]] += 1
        letter = _ID_RE.fullmatch(entry["id"]).group(1)
        letters[letter] = letters.get(letter, 0) + 1
        no_consequence += not entry.get("consequence")
        no_provenance += not (_provenance(entry.get("restated") or {})
                              or _provenance(entry))
        no_proposal += (key.startswith(("operator:", "card:"))
                        and not (entry.get("proposal") or entry.get("options")))
    counts.update(letters)
    counts[NO_CONSEQUENCE] = no_consequence
    counts[NO_PROVENANCE] = no_provenance
    counts[NO_PROPOSAL] = no_proposal
    return counts


def counts_line(counts: dict[str, int]) -> str:
    """`to you 2 · card requests 1 · wrap-up 5 · unlabelled 0 · closed 3 ·
    record 9 — A 1 · D 0 · E 3 · B 2 · P 1 · T 0 · I 1` — one line; the
    old letters after those when present, and the smoke counts (`· 2
    entries without a Consequence line`, `· 1 entry that comes to you
    without a Proposal line`) only when there are any."""
    line = " · ".join(f"{name} {counts.get(name, 0)}" for name in COUNT_NAMES)
    letters = [*KINDS.values(), *(k for k in OLD_LETTERS if k in counts)]
    line += " — " + " · ".join(f"{k} {counts.get(k, 0)}" for k in letters)
    for key, label in ((NO_CONSEQUENCE, "Consequence"),
                       (NO_PROVENANCE, "Provenance")):
        n = counts.get(key, 0)
        if n:
            line += f" · {_plural(n, 'entry', 'entries')} without a {label} line"
    n = counts.get(NO_PROPOSAL, 0)
    if n:
        line += (f" · {_plural(n, 'entry', 'entries')} that "
                 f"{'comes' if n == 1 else 'come'} to you without a Proposal line")
    return line


# -- list --------------------------------------------------------------------

def list_view(slice_dir: Path | str) -> str:
    """The view an agent takes before it appends: per kind, in the
    contract's order, `B3 — <headline> · <grade>` with the Consequence
    indented under it; a struck entry as `~~B3~~ — <headline> — <reason>`;
    `(none)` under an empty kind. An entry without a kind stands under
    `## unlabelled`."""
    store = _read_store(slice_dir)
    groups: dict[str, list[dict]] = {k: [] for k in KINDS}
    for entry in store["entries"]:
        groups.setdefault(entry.get("kind") if entry.get("kind") in KINDS
                          else "unlabelled", []).append(entry)
    out: list[str] = []
    for kind, entries in groups.items():
        out.append(f"## {kind}")
        if not entries:
            out.append("(none)")
        for entry in entries:
            if entry.get("strike"):
                out.append(f"~~{entry['id']}~~ — {_headline_with_grade(entry)} — "
                           + _strike_tail(entry["strike"]))
                continue
            out.append(f"{entry['id']} — {_headline_with_grade(entry)}")
            out.append(f"    Consequence: {entry['consequence']}"
                       if entry.get("consequence") else "    (no Consequence line)")
    return "\n".join(out)
