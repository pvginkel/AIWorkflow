#!/usr/bin/env python3
"""What a slice review's findings set going: which of them fund a fix phase, and which go to
the operator. Stdlib only.
"""

from collections.abc import Sequence
from typing import NamedTuple

from close_out_text import _join

# The last round of a slice review's cycle that the loop runs of itself. Round
# 1's fixes are automatic; from round 2 on only a finding that clears the bar
# funds one (`review_call`), and at this round such a finding, like a
# `critical` at any round, goes to the operator. A further round is the
# operator's to fund, one at a time.
REVIEW_ROUND_CAP = 3


# ---------------------------------------------------------------------------
# The slice review's funding rule, and the lines that tell it to the reviewer,
# a fix phase and the operator. The prompts those lines go into are
# run_prompts.py's.
# ---------------------------------------------------------------------------

# The review's funding rule, the driver's own: the round and the verdict's
# machine-readable findings decide it (`review_call`), and no session is
# asked. A finding's tags are the reviewer's vocabulary
# (agents/code-reviewer.md), read without regard to case.
REVIEW_SEVERITIES = frozenset({"blocker", "major", "minor"})
REVIEW_IMPACTS = frozenset({"blocking", "advisory"})
REVIEW_ANCHORS = frozenset({"failing-test", "repro-trace", "analyzer",
                            "contradiction", "coverage-gap", "none"})
# The bar a finding clears to fund a fix phase from round 2 on, in the
# words the prompts, the question and the close-out entries use.
REVIEW_BAR = "a finding tagged blocking on an anchor other than `none`"
# The findings that count as tagged blocking although the reviewer tagged
# them advisory (`raised_finding`, AIWF-315): PilotApp slice 094's reviewer
# wrote that a Major finding, on a test it had seen fail, departed from a
# criterion, and tagged it advisory, where 60 of its project's 64 on that
# anchor were blocking. Of the anchors, `failing-test` names a failing test
# and `coverage-gap` a criterion the diff leaves uncovered. `contradiction`
# does not say whether it names a criterion or a line of the plan, and is
# left to the reviewer's tag.
RAISED_SEVERITIES = frozenset({"blocker", "major"})
RAISED_ANCHORS = frozenset({"failing-test", "coverage-gap"})
# Comment wording never drives a round, whatever its severity.
UNRAISED_CATEGORIES = frozenset({"comment-prose"})
# The rule in the words the reviewer's dispatch, the fix phase, the question
# and the log use: said once, every "tagged blocking" beside it holds.
RAISE_RULE = ("a Major or a Blocker on the anchor `failing-test` or "
              "`coverage-gap` counts as tagged blocking, whatever its tag, "
              "unless its category is `comment-prose`")
# The Consequence of every close-out record of findings the slice goes on
# with unresolved, which the tool labels `unknown` for the wrap-up to look
# at.
UNRESOLVED_CONSEQUENCE = ("the findings listed above are in the slice's tree "
                          "as the reviewer left them; nothing later in the "
                          "run acts on them.")


class ReviewCall(NamedTuple):
    """What a slice review's verdict calls for (`review_call`). `course` is
    `pass`, `fix` or `ask`. `funded` holds the ids fix phases are funded
    for, empty where they resolve every finding tagged blocking, as round
    1's do. `asked` holds the findings an ask names. `unfunded` holds the
    findings the slice goes on with unresolved: every finding where it
    passes, the rest beside `funded` or `asked` where fix phases or an ask
    name some. `why` is the rule's own sentence, empty for a signoff and for
    round 1's fix. `raised` holds the ids the driver counts as tagged
    blocking where the reviewer tagged them advisory (`raised_finding`)."""
    course: str
    funded: tuple[str, ...] = ()
    asked: tuple[dict, ...] = ()
    unfunded: tuple[dict, ...] = ()
    why: str = ""
    raised: tuple[str, ...] = ()


def _finding_tags(finding) -> tuple[str, str, str] | None:
    """A finding's severity, impact and anchor, lower-cased; None where it
    is no mapping with an id and all three from the reviewer's
    vocabulary."""
    if not isinstance(finding, dict) or not str(finding.get("id") or "").strip():
        return None
    severity, impact, anchor = (str(finding.get(key) or "").strip().lower()
                                for key in ("severity", "impact", "anchor"))
    if (severity in REVIEW_SEVERITIES and impact in REVIEW_IMPACTS
            and anchor in REVIEW_ANCHORS):
        return severity, impact, anchor
    return None


def review_findings(verdict: dict) -> list[dict] | None:
    """The verdict's findings where the driver can read every one
    (`_finding_tags`); None where the list is missing or empty, or holds one
    it cannot read."""
    findings = verdict.get("findings")
    if not isinstance(findings, list) or not findings:
        return None
    if any(_finding_tags(f) is None for f in findings):
        return None
    return findings


def raised_finding(finding) -> bool:
    """Whether the driver counts a finding the reviewer tagged advisory as
    tagged blocking (RAISE_RULE), read off its fields alone."""
    tags = _finding_tags(finding)
    return (tags is not None and tags[1] == "advisory"
            and tags[0] in RAISED_SEVERITIES and tags[2] in RAISED_ANCHORS
            and str(finding.get("category") or "").strip().lower()
            not in UNRAISED_CATEGORIES)


def counts_blocking(finding) -> bool:
    """Whether a finding is tagged blocking, or counts as it
    (`raised_finding`)."""
    return isinstance(finding, dict) and (
        str(finding.get("impact") or "").strip().lower() == "blocking"
        or raised_finding(finding))


def raised_line(raised: Sequence[str]) -> str:
    """The sentence, after a space, that names the findings the driver
    counts as tagged blocking and the rule it does so by; empty with none."""
    if not raised:
        return ""
    return (f" The driver counts {_join(list(raised))} as tagged blocking, "
            f"though the review tags {'it' if len(raised) == 1 else 'them'} "
            f"advisory: {RAISE_RULE}.")


def clears_review_bar(finding) -> bool:
    """Whether a finding funds a fix phase from round 2 on: impact
    blocking, or counted as it, and an anchor other than `none`, whatever
    its severity (REVIEW_BAR)."""
    tags = _finding_tags(finding)
    return (tags is not None and counts_blocking(finding)
            and tags[2] != "none")


def finding_ids(findings: Sequence[dict]) -> tuple[str, ...]:
    """The ids of `findings`, in order; empty where any has none, since a
    fix phase funded for some of them cannot be named."""
    ids = tuple(str(f.get("id") or "").strip() for f in findings
                if isinstance(f, dict))
    return ids if ids and len(ids) == len(findings) and all(ids) else ()


def review_call(round_: int, verdict: dict) -> ReviewCall:
    """What round `round_` of a slice review's cycle calls for, from the
    round and the verdict alone. A finding the driver raises
    (`raised_finding`) counts as tagged blocking throughout:

    - `signoff` passes, unless the driver raises a finding of it: then it is
      ruled on as `issues` is;
    - `critical`, at any round, asks the operator, naming the findings
      tagged blocking, or every finding where none is;
    - round 1's `issues` funds fix phases for every finding tagged
      blocking;
    - from round 2 on, findings the driver cannot read (`review_findings`)
      ask the operator, save a signoff's, whose raised ones it can read;
      with none that clears the bar (`clears_review_bar`) the review passes;
      those that clear it fund fix phases for themselves alone before round
      REVIEW_ROUND_CAP, and ask the operator from it on."""
    outcome = verdict.get("outcome")
    listed = verdict.get("findings")
    listed = ([f for f in listed if isinstance(f, dict)]
              if isinstance(listed, list) else [])
    raised = finding_ids([f for f in listed if raised_finding(f)])
    if outcome == "signoff" and not raised:
        return ReviewCall("pass")
    if outcome == "critical":
        named = [f for f in listed if counts_blocking(f)]
        return ReviewCall("ask", asked=tuple(named or listed), raised=raised,
                          why=(
            f"Review round {round_} reported `critical`: problems that a fix "
            "phase of the loop's own does not settle, with the slice or its "
            "premise, or in a commit that no later one takes them out of."
            + raised_line(raised)))
    if round_ <= 1:
        return ReviewCall("fix", raised=raised)
    findings = review_findings(verdict)
    if findings is None and outcome == "signoff":
        findings = listed
    if findings is None:
        return ReviewCall("ask", asked=tuple(listed), why=(
            f"Review round {round_} reported `{outcome}` with findings the "
            "driver cannot read, each needing an id, a severity, an impact "
            "and an anchor from the reviewer's vocabulary, so it cannot tell "
            "which of them fund a fix phase."))
    cleared = tuple(f for f in findings if clears_review_bar(f))
    rest = tuple(f for f in findings if not clears_review_bar(f))
    if not cleared:
        return ReviewCall("pass", unfunded=tuple(findings), why=(
            f"From review round 2 on only {REVIEW_BAR} funds a fix phase, "
            f"and none of round {round_}'s findings is one."))
    names = _join(list(finding_ids(cleared)))
    if round_ < REVIEW_ROUND_CAP:
        return ReviewCall(
            "fix", funded=finding_ids(cleared), unfunded=rest, raised=raised,
            why=(f"Review round {round_} funded fix phases for {names} "
                 f"alone: from round 2 on only {REVIEW_BAR} funds one, and "
                 "these findings are not." + raised_line(raised)))
    return ReviewCall("ask", asked=cleared, unfunded=rest, raised=raised, why=(
        f"Review round {REVIEW_ROUND_CAP - 1} is the last the loop funds a fix "
        f"phase from on its own, and round {round_}'s {names} "
        f"{'clears' if len(cleared) == 1 else 'clear'} the bar: "
        f"{REVIEW_BAR}." + raised_line(raised)))


def reviewer_round_line(round_: int) -> str:
    """The reviewer's line on the round it runs: the cap, what its verdict
    sets going, what happens at the cap, and what counts as tagged
    blocking."""
    counts = f" Here {RAISE_RULE}."
    if round_ > REVIEW_ROUND_CAP:
        return (f"This is review round {round_} over this work, past the "
                f"loop's {REVIEW_ROUND_CAP}: the operator funded the fix "
                f"round before it. Here too {REVIEW_BAR} goes to the "
                "operator, as a `critical` does; without one the slice goes "
                "on, the rest recorded in the close-out report." + counts)
    return (f"This is review round {round_} of {REVIEW_ROUND_CAP} over this "
            "work. Round 1's findings tagged blocking fund fix phases; from "
            f"round 2 on only {REVIEW_BAR} funds one, and the slice goes on "
            "with the rest recorded in the close-out report. At round "
            f"{REVIEW_ROUND_CAP} such a finding goes to the operator instead "
            "of to a fix phase, and a `critical` goes to the operator at any "
            "round." + counts)


def writer_round_line(round_: int) -> str:
    """The fix phase's line on the review round it answers and what happens
    at the cap."""
    last = REVIEW_ROUND_CAP - 1
    if round_ > last:
        return (f"The operator funded this fix round after review round "
                f"{round_}, past round {last}, the last the loop funds one "
                f"from on its own: {REVIEW_BAR} that the next review still "
                "finds goes to them again.")
    return (f"Review round {last} is the last the loop funds a fix phase "
            f"from on its own: {REVIEW_BAR} that a later one finds goes to "
            "the operator.")


def writer_resolves(funded: Sequence[str]) -> str:
    """What a fix phase resolves: every finding tagged blocking in its
    Target, or the findings it is funded for and no other."""
    if not funded:
        return "every finding tagged blocking"
    return (f"the findings this phase is funded for, {_join(list(funded))}, "
            "and no other: a finding in another Target has a fix phase of "
            "its own, and one no phase is funded for goes on with the slice "
            "as it stands, recorded by the driver in the close-out report")


def delta_verify(prev: int, funded: Sequence[str],
                 raised: Sequence[str] = ()) -> tuple[str, str]:
    """The delta reviewer's subject, and the lines on review `prev`'s
    findings its fix phases were not funded for (none where they were
    funded for every finding tagged blocking) and on those the driver
    `raised`, which the review itself tags advisory."""
    if not funded:
        return (f"every review-{prev} finding tagged blocking is",
                raised_line(raised))
    return (f"each review-{prev} finding the fix phases were funded for "
            f"({_join(list(funded))}) is",
            f" Review {prev}'s other findings are not yours to verify "
            "either: they go on with the slice, and the driver records them "
            "in the close-out report." + raised_line(raised))
