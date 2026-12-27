#!/usr/bin/env python3
"""The labels of a close-out entry (docs/close-out.md § The labels): the vocabulary, which
labels each kind carries, what `append` and `relabel` refuse, and the labels in words.
Stdlib only.
"""

from pathlib import Path

from close_out_slices import PAST, _for_width, _slice_number, slice_stages
from close_out_text import _join, opens_with_none

# -- the vocabulary (close-out.md § The labels) -------------------------------

# Kind → the letter its ids carry, in the contract's order.
KINDS: dict[str, str] = {
    "action": "A",
    "decision": "D",
    "event": "E",
    "defect": "B",
    "prose": "P",
    "test-gap": "T",
    "improvement": "I",
}
# The letters of the Markdown report the store replaced; an imported entry
# keeps its id, so these stay in the count wherever the store holds one.
OLD_LETTERS = ("N", "Q", "S")

# The five sections of the old report, taken as kinds wherever a caller
# passes one (the loops still do).
SECTIONS: dict[str, str] = {
    "Outstanding actions": "action",
    "Notable events": "event",
    "Bugs": "defect",
    "Open questions and rulings": "decision",
    "Suggestions": "improvement",
}

SEVERITIES = ("major", "minor", "nit", "cosmetic")
# The reading order inside a section: an ungraded entry between minor and nit.
GRADE_ORDER = ("major", "minor", None, "nit", "cosmetic")

# Every label, in the order the Triage line says them, with its values; None
# for a free value (`repo`, `for`).
LABELS: dict[str, tuple[str, ...] | None] = {
    "trigger": ("normal-use", "ordinary-condition", "fault", "future-change",
                "none", "unknown"),
    "impact": ("severe", "broken", "degraded", "none", "unknown"),
    "signal": ("loud", "silent", "none", "unknown"),
    "fix": ("one-edit", "several-places", "design", "unknown"),
    "benefit": ("user", "operations", "workflow", "code", "unknown"),
    "felt": ("in-use", "after-change", "after-incident", "not-observable",
             "unknown"),
    "change": ("remove", "adjust", "add", "unknown"),
    "size": ("one-edit", "several-places", "design", "investigate", "unknown"),
    "product-call": ("yes", "no"),
    "prevents": ("severe", "broken", "degraded", "nothing", "unknown"),
    "area": ("plain", "sensitive"),
    "repo": None,
    "for": None,
}
# What is wrong, or could go wrong — and what could be better. `area`,
# `repo` and `for` are both families'.
FIX_FAMILY = ("trigger", "impact", "signal", "fix")
IMPROVEMENT_FAMILY = ("benefit", "felt", "change", "size", "product-call",
                      "prevents")

# The kinds the tool labels itself when a loop enters one without labels.
TOOL_LABELLED = ("action", "event", "decision")

# The labels an entry's kind asks of its author (close-out.md, "Which labels
# an entry carries"); an event with an impact other than `none` owes
# EVENT_PROBLEM as well.
REQUIRED: dict[str, tuple[str, ...]] = {
    "defect": ("trigger", "impact", "signal", "fix", "area", "repo"),
    "test-gap": ("trigger", "impact", "signal", "fix", "area", "repo"),
    "prose": ("trigger", "impact", "signal", "fix", "repo"),
    "event": ("trigger", "impact", "signal"),
    "action": ("trigger", "impact", "signal"),
    "decision": ("trigger", "impact", "signal"),
    "improvement": ("benefit", "felt", "change", "size", "product-call",
                    "prevents", "area", "repo"),
}
EVENT_PROBLEM = ("fix", "area", "repo")

# The labels a kind carries at all, `for` with every one: what a relabel to
# that kind keeps of the old labels. An event keeps EVENT_PROBLEM whatever
# its impact, an action or a decision the labels of a fix it names.
CARRIES: dict[str, tuple[str, ...]] = {
    "defect": FIX_FAMILY + ("area", "repo", "for"),
    "test-gap": FIX_FAMILY + ("area", "repo", "for"),
    "prose": FIX_FAMILY + ("repo", "for"),
    "event": FIX_FAMILY + ("area", "repo", "for"),
    "action": FIX_FAMILY + ("area", "repo", "for"),
    "decision": FIX_FAMILY + ("area", "repo", "for"),
    "improvement": IMPROVEMENT_FAMILY + ("area", "repo", "for"),
}

# The labels in words, for the Triage line; a value mapped to None is left
# out of it.
WORDS: dict[str, dict[str, str | None]] = {
    "kind": {"action": "action", "decision": "decision", "event": "event",
             "defect": "defect", "prose": "prose", "test-gap": "test gap",
             "improvement": "improvement"},
    "trigger": {"normal-use": "shows in normal use",
                "ordinary-condition": "shows on an ordinary condition",
                "fault": "needs a fault", "future-change": "needs a future change",
                "none": "nothing that could show", "unknown": "trigger unknown"},
    "impact": {"severe": "severe", "broken": "breaks a flow", "degraded": "degrades",
               "none": "no impact", "unknown": "impact unknown"},
    "signal": {"loud": "loud", "silent": "silent", "none": None,
               "unknown": "signal unknown"},
    "fix": {"one-edit": "fix is one edit",
            "several-places": "fix is known, in several places",
            "design": "fix needs design", "unknown": "fix unknown"},
    "benefit": {"user": "a user is better off",
                "operations": "operations are better off",
                "workflow": "the workflow is better off",
                "code": "the code is better off", "unknown": "benefit unknown"},
    "felt": {"in-use": "felt in use", "after-change": "felt after a change",
             "after-incident": "felt after an incident",
             "not-observable": "not observable", "unknown": "felt unknown"},
    "change": {"remove": "removes something", "adjust": "adjusts what exists",
               "add": "adds something", "unknown": "change unknown"},
    "size": {"one-edit": "one edit", "several-places": "several places",
             "design": "needs design", "investigate": "needs a look first",
             "unknown": "size unknown"},
    "product-call": {"yes": "a product call", "no": None},
    "prevents": {"severe": "prevents something severe",
                 "broken": "prevents a broken flow",
                 "degraded": "prevents a degradation", "nothing": None,
                 "unknown": "prevents unknown"},
    "area": {"sensitive": "sensitive area", "plain": None},
}
TRIAGE_ORDER = ("trigger", "impact", "signal", "fix", "benefit", "felt",
                "change", "size", "product-call", "prevents", "area", "repo",
                "for")

# "Not felt in use": the improvement table's rows 3 and 4. `unknown` is not
# taken as unfelt.
UNFELT = ("after-change", "after-incident", "not-observable")


def tool_labels(kind: str, consequence: str | None) -> dict | None:
    """The labels the tool gives an entry a loop enters without any: an
    action, an event or a decision describes no problem when its
    Consequence opens with "none", and one whose trigger and impact are
    unknown when it says anything else — the wrap-up then looks. Any other
    kind is left unlabelled."""
    if kind not in TOOL_LABELLED:
        return None
    value = "none" if opens_with_none(consequence) else "unknown"
    return dict.fromkeys(("trigger", "impact", "signal"), value)


def _ordered_labels(labels: dict) -> dict:
    return {k: labels[k] for k in LABELS if labels.get(k) is not None}


UNLABELLED_MARK = "—"


def _label_changes(old: dict | None, new: dict) -> dict:
    old = old or {}
    return {k: [old.get(k), new.get(k)] for k in LABELS
            if old.get(k) != new.get(k)}


def _changes_text(changes: dict) -> str:
    return ", ".join(f"{k}: {o or UNLABELLED_MARK} → {n or UNLABELLED_MARK}"
                     for k, (o, n) in changes.items())


# -- labels: the checks of `append` and `relabel` -----------------------------

def _flag(label: str) -> str:
    return f"--{label}"


def _flags(labels) -> str:
    return _join([_flag(k) for k in labels])


def kind_labels_text() -> str:
    """The labels each kind carries, one indented line per group of kinds
    that carry the same, rendered from REQUIRED and EVENT_PROBLEM — what
    `check_labels` refuses an append without."""
    groups: dict[tuple, list[str]] = {}
    for kind in KINDS:
        groups.setdefault((REQUIRED[kind], kind == "event"), []).append(kind)
    out = []
    for (required, event), kinds in groups.items():
        line = f"  {', '.join(kinds)}: {_flags(required)}"
        if event:
            line += f"; with an --impact other than none also {_flags(EVENT_PROBLEM)}"
        out.append(line)
    return "\n".join(out)


# The pairings `check_labels` refuses an append without, in a dispatch's
# words.
LABEL_PAIRING = """\
They pair on every kind but an improvement: a --consequence that opens
with none takes --impact none or unknown, and only it takes --impact
none; --impact none takes --signal none, and --signal none takes
--impact none or unknown.\
"""

FOR_RULE = ("--for names another slice that should take the entry — one still "
            "to run, or one triage has not created yet, which holds the entry "
            "until it does — never the slice being run: leave it out for an "
            "entry about this one; an entry for a slice already planned or "
            "running comes to the operator, since that run never reads slice.md")

# What `relabel --for` takes to remove the label.
FOR_CLEAR = "none"

# The `repo` of a fix or an event that lives in no repository — a manual
# act, a setting changed by hand (AnsibleSpecs slice 067's E5, a fix made on
# a phone, asked for a card in a repository called "none"). Taken in any
# case and stored as this; the routes that need a repository skip it.
REPO_NONE = "none"


def _clears_for(labels: dict) -> bool:
    return str(labels.get("for") or "").strip().lower() == FOR_CLEAR


def _no_repo(repo) -> bool:
    """Whether a `repo` label says the entry lives in no repository."""
    return str(repo or "").strip().lower() == REPO_NONE


def check_labels(kind: str, labels: dict, consequence: str | None,
                 slice_dir: Path | str, given: dict | None = None,
                 relabel: bool = False) -> list[str]:
    """What `append` (and `relabel`) refuse, one message per refusal, each
    naming the flag: a label the kind carries that is missing, a label of
    the other family, an impact that contradicts the Consequence line (not
    on a relabel), a signal that contradicts the impact (not on a relabel),
    a benefit of the workflow, a `for` naming no slice still to run (on a
    relabel, only a `for` the call gives: a stored one whose slice has run
    since stops no relabel). `labels` are the entry's labels as they would
    be stored; `given` the flags of this call, for the other-family check
    and a relabel's `for`."""
    errors: list[str] = []
    improvement = kind == "improvement"
    required = list(REQUIRED[kind])
    if kind == "event" and labels.get("impact") not in (None, "none"):
        required += EVENT_PROBLEM
    missing = [k for k in required if labels.get(k) is None]
    if missing:
        errors.append(f"a{'n' if kind[0] in 'aeiou' else ''} {kind} carries "
                      f"{_flags(required)}; missing: {_flags(missing)}")
    other = FIX_FAMILY if improvement else IMPROVEMENT_FAMILY
    wrong = [k for k in other if (given or labels).get(k) is not None]
    if wrong:
        errors.append(f"{_flags(wrong)}: not a label of a{'n' if kind[0] in 'aeiou' else ''}"
                      f" {kind}, which carries {_flags(REQUIRED[kind])}")
    impact, signal = labels.get("impact"), labels.get("signal")
    if not improvement and not relabel:
        if impact is not None and consequence is not None:
            none = opens_with_none(consequence)
            if none and impact not in ("none", "unknown"):
                errors.append(f"--impact {impact} over a --consequence that opens "
                              "with none: an entry nobody would notice has "
                              "--impact none")
            elif not none and impact == "none":
                errors.append("--impact none over a --consequence that is not "
                              "none: say in --impact what is experienced, or "
                              "open the consequence with none")
        if impact == "none" and signal not in (None, "none"):
            errors.append(f"--signal {signal} with --impact none: an entry with "
                          "no impact has nothing to announce — --signal none")
        elif signal == "none" and impact not in (None, "none", "unknown"):
            errors.append(f"--signal none with --impact {impact}: say whether it "
                          "is loud, silent or unknown when it happens")
    if labels.get("benefit") == "workflow":
        errors.append("--benefit workflow: an improvement of the workflow — the "
                      "agents that build slices, their suites and gates, CI, the "
                      "tools they run — is not an entry. Post it to Fieldnotes "
                      "instead: the `fieldnotes` MCP tool `post`, category `idea`")
    target = labels.get("for")
    if target is not None and (not relabel or (given or {}).get("for") is not None):
        number = _slice_number(target)
        stages = slice_stages(slice_dir)
        slot = None if stages is None else stages.get(number)
        if stages is None:
            errors.append(f"--for {target}: the slice folder has no `slices` "
                          "ancestor, so no slice still to run can be named")
        elif number is None:
            errors.append(f"--for {target} names no slice — a slice is named by its "
                          f"number: {FOR_RULE}")
        elif slot and slot[1] == "own":
            errors.append(f"--for {target} is the slice being run: {FOR_RULE}")
        elif slot and slot[1] == PAST:
            errors.append(f"--for {target}: slice {slot[0]} is no longer to run — its "
                          "folder is outside slices/ and slices/backlog/ (it has run, "
                          f"or was cancelled): {FOR_RULE}")
    return errors


def normalise_for(labels: dict, slice_dir: Path | str) -> dict:
    """`for` as the folder's number is written (`12`, `012` and `012_slug`
    all name 012); a slice not created yet at the width the spec repo
    writes its folder numbers in (`_for_width`), so 11 and 011 store
    alike. One `check_labels` refuses — the slice itself, one no longer to
    run — stays as given, so the refusal names it."""
    target = labels.get("for")
    if target is None:
        return labels
    number = _slice_number(target)
    stages = slice_stages(slice_dir)
    if number is None or stages is None:
        return labels
    if number not in stages:
        return {**labels, "for": str(number).zfill(_for_width(stages))}
    written, stage = stages[number]
    return ({**labels, "for": written} if stage in ("planned", "planning", "unplanned")
            else labels)


def effective_labels(entry: dict) -> dict | None:
    """The entry's labels — or, for a kind the tool labels itself that
    arrived without any, the tool's."""
    if entry.get("labels") is not None:
        return entry["labels"]
    return tool_labels(entry.get("kind"), entry.get("consequence"))


def repo_key(repo: object) -> str:
    """What a repository goes by wherever two names of one are compared, an
    entry's `repo` label and a repository's folder: the last part of its path,
    whatever its case. A label is written by hand, and can have it as a
    `Target:` line does, `../Lib`."""
    return Path(str(repo or "").strip()).name.casefold()


def names_repo(repo: object) -> bool:
    """Whether a `repo` label names a repository: not where there is none, nor
    `none`, `unknown` or a path that has no name (`.`)."""
    return repo_key(repo) not in ("", REPO_NONE, "unknown")


def _triage_words(entry: dict) -> str | None:
    lab = effective_labels(entry)
    if lab is None or entry.get("kind") not in KINDS:
        return None
    words = [WORDS["kind"][entry["kind"]]]
    for key in TRIAGE_ORDER:
        value = lab.get(key)
        if value is None:
            continue
        if key == "repo":
            words.append("in no repository" if _no_repo(value) else f"in {value}")
        elif key == "for":
            words.append(f"for slice {value}")
        else:
            said = WORDS[key].get(value, value)
            if said:
                words.append(said)
    return " · ".join(words)
