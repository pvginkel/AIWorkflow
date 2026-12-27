#!/usr/bin/env python3
"""Where an entry of the close-out report goes. The route is computed at every render, never
stored: `route()` reads an entry's kind and labels, the repositories the slice touched,
and the stage of the slice a `for` names (still unplanned; its plan.md seeded by its
preparer, with no phase yet; planned or running; or not created yet) against the two
tables of the contract (docs/close-out.md § The routes) — the policy is the operator's
and lives here only. Stdlib only.
"""

import re

from close_out_labels import KINDS, UNFELT, _no_repo, effective_labels, repo_key
from close_out_slices import _slice_number
from close_out_text import _collapse

# -- the report (docs/close-out-template.md) -----------------------------------

# Where a route puts an entry: the document's three places, then the record's
# two. The asks of the document are what comes to the operator, the card
# requests, and what waits for a wrap-up that did not reach it (or an entry
# without labels, which nobody routed); the record holds the rest.
PLACES = ("Comes to you", "Card requests", "For the wrap-up", "Unlabelled", "Closed",
          "Record")
ASKED = ("Comes to you", "Card requests", "For the wrap-up", "Unlabelled")

# The route of the run loop's ask to land a left-out wrap-up's branches: the
# left-out event the driver enters, given that proposal (`left_out`).
LANDING_ROUTE = ("operator:landing",
                 "to you — the wrap-up's branches, left out of the landing, land "
                 "on your word")

# -- the routes (close-out.md § The routes) ------------------------------------

def _elsewhere(lab: dict, repos: set[str] | None) -> str | None:
    """The repository the entry's fix lives in where it is none of `repos`,
    the slice's; None where it is, or where the entry has none — no label, or
    `none` (REPO_NONE): the card routing that needs a repository does not fire
    for it."""
    repo = lab.get("repo")
    if repos is None or not repo or _no_repo(repo) \
            or repo_key(repo) in map(repo_key, repos):
        return None
    return repo


def _severe(entry: dict, lab: dict) -> str | None:
    """`severe` / `graded major` where severity stands in for a close."""
    if entry.get("kind") == "improvement":
        if lab.get("prevents") == "severe":
            return "severe"
    elif lab.get("impact") == "severe" and lab.get("trigger") != "none":
        return "severe"
    return "graded major" if entry.get("grade") == "major" else None


def _risk(why: str) -> tuple[str, str]:
    return "operator:risk", f"to you — a risk: {why}, in place of a close"


def _fold(lab: dict) -> tuple[str, str]:
    return "wrap-up:fold", f"the wrap-up — fold into slice {lab['for']}"


def _for_route(lab: dict, stages: dict | None) -> tuple[str, str] | None:
    """Where the entry's `for` sends it, at the row the fold sits at, by the
    stage `slice_stages` gives the slice it names: a fold into a slice
    still unplanned, or into one whose plan.md its preparer seeded with no
    phase yet (`planning`); to the operator for one planned or running,
    whose run never reads slice.md again; to the operator for one no
    folder holds, not created yet, to hold for it — Pilot defers it to
    that slice's task; None — the table's next rows, as if the label were
    not there — for a slice no longer to run, the slice itself, or a value
    that names no slice. Without `stages` (no `slices` ancestor, no context
    given), a fold."""
    target = lab.get("for")
    if not target:
        return None
    if stages is None:
        return _fold(lab)
    number = _slice_number(target)
    if number is None:
        return None
    slot = stages.get(number)
    if slot is None:
        return ("operator:held",
                f"to you — for slice {target}, which no folder holds yet: hold it for "
                "that slice")
    if slot[1] == "planned":
        return ("operator:action",
                f"to you — an action: slice {target} is planned or running and its run "
                "never reads slice.md; add a phase or rule on its run")
    if slot[1] in ("unplanned", "planning"):
        return _fold(lab)
    return None


def _card_or_close(repo: str, card: bool) -> tuple[str, str]:
    where = f"the fix lives in {repo}, which the slice did not touch"
    return ("card:table", f"card request — {where}") if card \
        else ("closed:elsewhere", f"closed — {where}")


def _route_fix(entry: dict, lab: dict, touched: set[str] | None,
               stages: dict | None = None) -> tuple[str, str]:
    """What should be fixed — every kind but `improvement`: the first row
    that fits."""
    kind = entry.get("kind")
    trigger = lab.get("trigger", "unknown")
    impact = lab.get("impact", "unknown")
    signal = lab.get("signal", "unknown")
    no_impact = impact == "none" or trigger == "none"
    # Row 8's test: it has an impact, and shows in normal use, or on an
    # ordinary condition without saying so itself.
    shows = impact != "none" and (
        trigger == "normal-use"
        or (trigger == "ordinary-condition" and signal != "loud"))
    if kind == "action":                                            # 1
        return "operator:action", "to you — an action"
    if kind == "decision":                                          # 2
        return "operator:decision", "to you — a decision"
    if kind == "event" and no_impact:                               # 3
        return "record", "the record"
    taken = _for_route(lab, stages)
    if taken:                                                       # 4
        return taken
    repo = _elsewhere(lab, touched)
    if repo:                                                        # 5
        # An unknown trigger counts as one that shows, an unknown impact as
        # one that has an impact.
        shows_here = shows or (impact != "none" and trigger == "unknown")
        return _card_or_close(repo, shows_here or bool(_severe(entry, lab)))
    if kind == "prose" or (lab.get("fix") in ("one-edit", "several-places")
                           and lab.get("area") != "sensitive"):     # 6
        return "wrap-up:fix", "the wrap-up — fix"
    unknown = [k for k, v in (("trigger", trigger), ("impact", impact))
               if v == "unknown"]
    if unknown:                                                     # 7
        what = " and ".join(unknown)
        verb = "are" if len(unknown) > 1 else "is"
        return "wrap-up:look", f"the wrap-up — look: its {what} {verb} unknown"
    if shows:                                                       # 8
        return ("wrap-up:fix-or-card",
                "the wrap-up — fix within its bar, or ask for a card")
    severe = _severe(entry, lab)
    if severe:                                                      # 9
        return _risk(severe)
    if no_impact:                                                   # 10
        return "closed:no-impact", "closed — it has no impact"
    if trigger == "fault":
        return "closed:fault", "closed — it needs a fault"
    if trigger == "future-change":
        return "closed:future-change", "closed — it cannot show with the code as it is"
    return "closed:loud", "closed — it is loud on an ordinary condition"


def _route_improvement(entry: dict, lab: dict, touched: set[str] | None,
                       stages: dict | None = None) -> tuple[str, str]:
    """What could be better: the first row that fits."""
    taken = _for_route(lab, stages)
    if taken:                                                       # 1
        return taken
    change = lab.get("change")
    if (change in ("adjust", "remove")
            and lab.get("size") in ("one-edit", "several-places")
            and lab.get("product-call") == "no"):                    # 2
        repo = _elsewhere(lab, touched)
        if repo:
            return _card_or_close(repo, bool(_severe(entry, lab)))
        return "wrap-up:improvement", "the wrap-up — a small change, within its bar"
    if change == "add" and lab.get("felt") in UNFELT:
        severe = _severe(entry, lab)
        if severe:                                                  # 3
            return _risk(severe)
        return ("closed:unfelt", "closed — it adds something for a benefit "  # 4
                "that is not felt in use")
    return "operator:improvement", "to you — an improvement"        # 5


# A proposal that opens `card:` or `card —` asks for a card (P-135: slice
# 030's B1 and B2 were closed "it needs a fault" with a card proposed).
_CARD_PROPOSAL_RE = re.compile(r"^card\s*[:—]", re.IGNORECASE)
_CARD_AUTHOR = "card request — its author proposes a card"


def _card_proposed(entry: dict, key: str, words: str) -> tuple[str, str]:
    """A close made a card request, where the entry's author proposes a
    card; any other route as it is."""
    if not key.startswith("closed:") \
            or not _CARD_PROPOSAL_RE.match(_collapse(entry.get("proposal"))):
        return key, words
    if key == "closed:left":
        return "card:author", f"{_CARD_AUTHOR}; the wrap-up looked and left it"
    return ("card:author", f"{_CARD_AUTHOR}; the table alone would close it: "
            + words.removeprefix("closed — "))


def table_route(entry: dict, touched: set[str] | None = None,
                stages: dict | None = None) -> tuple[str, str]:
    """(key, the Route line's words) of a live entry by the tables alone —
    the wrap-up's mark not applied. `unlabelled` when the entry has no
    labels and is not a kind the tool labels itself. A close is a card
    request where the author proposes a card (`card: …`). `touched` is
    `touched_repos()`, `stages` `slice_stages()`, of the slice."""
    if entry.get("left_out") and entry.get("proposal"):
        return LANDING_ROUTE
    lab = effective_labels(entry)
    if lab is None or entry.get("kind") not in KINDS:
        return "unlabelled", "none yet — the entry has no labels"
    if entry["kind"] == "improvement":
        key, words = _route_improvement(entry, lab, touched, stages)
    else:
        key, words = _route_fix(entry, lab, touched, stages)
    return _card_proposed(entry, key, words)


def route(entry: dict, touched: set[str] | None = None,
          stages: dict | None = None) -> tuple[str, str]:
    """(key, the Route line's words) of an entry — computed, never stored.
    A struck entry has none: it is in the record. The wrap-up's mark
    overrides the table: a card asked for makes a card request; the
    operator's word asked for brings the entry to them, whatever the
    table's route; an entry it looked at and left is closed, where the
    table sent it to the wrap-up — or a card request, where its author
    proposes a card."""
    if entry.get("strike"):
        return "record", "the record"
    key, words = table_route(entry, touched, stages)
    mark = (entry.get("wrap_up") or {}).get("outcome")
    if mark == "card":
        return "card:wrap-up", "card request — the wrap-up asks for a card"
    if mark == "word":
        return "operator:word", "to you — the wrap-up asks for your word on its edit"
    if mark == "left" and key.startswith("wrap-up:"):
        return _card_proposed(entry, "closed:left",
                              "closed — the wrap-up looked and left it")
    return key, words


def report_section(key: str) -> str:
    """The place a route key puts an entry: one of PLACES."""
    head = key.split(":", 1)[0]
    return {"operator": "Comes to you", "card": "Card requests",
            "wrap-up": "For the wrap-up", "unlabelled": "Unlabelled",
            "closed": "Closed", "record": "Record"}[head]
