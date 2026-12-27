"""Tests for review_funding — which findings of a slice review fund a fix phase, and what
the reviewer and the writer are told of it.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_review_funding.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review_funding  # noqa: E402
from testkit_verdicts import ADVISORY, BLOCKER, MAJOR, MINOR, RAISED, RAISED_SAID  # noqa: E402


def test_review_call_decides_from_the_round_and_the_findings():
    call = review_funding.review_call
    cap = review_funding.REVIEW_ROUND_CAP
    assert cap == 3
    # a signoff passes at any round, with nothing to record
    for n in (1, 2, cap, cap + 2):
        assert call(n, {"outcome": "signoff", "findings": [MINOR]}) \
            == review_funding.ReviewCall("pass")
    # round 1's issues fund fix phases for every finding tagged blocking,
    # readable or not
    for verdict in ({"outcome": "issues"},
                    {"outcome": "issues", "findings": [MAJOR, MINOR]},
                    {"outcome": "issues", "findings": [{"summary": "x"}]}):
        assert call(1, verdict) == review_funding.ReviewCall("fix")
    # a critical asks at any round, naming the findings tagged blocking, or
    # every finding where none is
    for n in (1, 2, cap, cap + 1):
        got = call(n, {"outcome": "critical",
                       "findings": [MAJOR, MINOR, BLOCKER]})
        assert (got.course, got.asked, got.funded, got.unfunded) == (
            "ask", (MAJOR, BLOCKER), (), ())
        assert got.why.startswith(f"Review round {n} reported `critical`")
    assert call(1, {"outcome": "critical", "findings": [MINOR]}).asked \
        == (MINOR,)
    assert call(2, {"outcome": "critical"}).asked == ()
    # from round 2 on, findings the driver cannot read ask the operator
    unreadable = [None, [], "F1", [MAJOR, dict(MINOR, anchor="taste")],
                  [dict(BLOCKER, severity="High")], [dict(BLOCKER, id="")],
                  [dict(BLOCKER, impact=None)], [BLOCKER, "F2"]]
    for findings in unreadable:
        got = call(2, {"outcome": "issues", "findings": findings})
        assert got.course == "ask", findings
        assert "cannot read" in got.why and got.funded == ()
    # none clears the bar: the review passes, every finding recorded
    sub_bar = [ADVISORY, MINOR, dict(BLOCKER, anchor="none"),
               dict(BLOCKER, impact="advisory")]
    for n in (2, cap, cap + 1):
        got = call(n, {"outcome": "issues", "findings": sub_bar})
        assert (got.course, got.unfunded) == ("pass", tuple(sub_bar))
        assert got.why == (
            "From review round 2 on only a finding tagged blocking on an "
            "anchor other than `none` funds a fix phase, and none of "
            f"round {n}'s findings is one.")
    # round 2: those that clear it fund fix phases for themselves alone,
    # whatever their severity
    second = dict(MAJOR, id="F4", severity="major", impact="BLOCKING",
                  anchor="failing-test")
    got = call(2, {"outcome": "issues",
                   "findings": [ADVISORY, BLOCKER, MINOR, second]})
    assert (got.course, got.funded, got.unfunded) == (
        "fix", ("F1", "F4"), (ADVISORY, MINOR))
    assert got.why == (
        "Review round 2 funded fix phases for F1 and F4 alone: from round 2 "
        "on only a finding tagged blocking on an anchor other than `none` "
        "funds one, and these findings are not.")
    for n in (2, cap - 1):
        assert call(n, {"outcome": "issues", "findings": [MAJOR]}).funded \
            == ("F2",)
    # from the last round on they ask the operator
    for n in (cap, cap + 2):
        got = call(n, {"outcome": "issues", "findings": [ADVISORY, BLOCKER]})
        assert (got.course, got.asked, got.unfunded, got.funded) == (
            "ask", (BLOCKER,), (ADVISORY,), ())
        assert got.why == (
            "Review round 2 is the last the loop funds a fix phase from on "
            f"its own, and round {n}'s F1 clears the bar: a finding tagged "
            "blocking on an anchor other than `none`.")


def test_every_review_and_fix_phase_is_told_the_cap_and_what_happens_at_it():
    cap = review_funding.REVIEW_ROUND_CAP
    line = review_funding.reviewer_round_line
    counts = (" Here a Major or a Blocker on the anchor `failing-test` or "
              "`coverage-gap` counts as tagged blocking, whatever its tag, "
              "unless its category is `comment-prose`.")
    for n in range(1, cap + 1):
        assert line(n) == (
            f"This is review round {n} of 3 over this work. Round 1's "
            "findings tagged blocking fund fix phases; from round 2 on only a "
            "finding tagged blocking on an anchor other than `none` "
            "funds one, and the slice goes on with the rest recorded in the "
            "close-out report. At round 3 such a finding goes to the operator "
            "instead of to a fix phase, and a `critical` goes to the operator "
            "at any round." + counts)
    assert line(cap + 1) == (
        "This is review round 4 over this work, past the loop's 3: the "
        "operator funded the fix round before it. Here too a finding "
        "tagged blocking on an anchor other than `none` goes to the "
        "operator, as a `critical` does; without one the slice goes on, the "
        "rest recorded in the close-out report." + counts)
    for n in range(1, cap):
        assert review_funding.writer_round_line(n) == (
            "Review round 2 is the last the loop funds a fix phase from on "
            "its own: a finding tagged blocking on an anchor other "
            "than `none` that a later one finds goes to the operator.")
    assert review_funding.writer_round_line(cap) == (
        "The operator funded this fix round after review round 3, past round "
        "2, the last the loop funds one from on its own: a finding tagged "
        "blocking on an anchor other than `none` that the next review still "
        "finds goes to them again.")
    assert review_funding.writer_round_line(cap + 1).startswith(
        "The operator funded this fix round after review round 4, past round "
        "2, the last the loop funds one from on its own: ")
    assert review_funding.writer_resolves(()) == "every finding tagged blocking"
    assert review_funding.writer_resolves(("F1", "F4")) == (
        "the findings this phase is funded for, F1 and F4, and no other: a "
        "finding in another Target has a fix phase of its own, and one no "
        "phase is funded for goes on with the slice as it stands, recorded "
        "by the driver in the close-out report")
    assert review_funding.delta_verify(1, ()) == (
        "every review-1 finding tagged blocking is", "")
    assert review_funding.delta_verify(2, ("F1",)) == (
        "each review-2 finding the fix phases were funded for (F1) is",
        " Review 2's other findings are not yours to verify either: they go "
        "on with the slice, and the driver records them in the close-out "
        "report.")


def test_a_major_on_a_failing_test_or_a_criterion_counts_as_blocking():
    raised = review_funding.raised_finding
    for finding in (RAISED, dict(RAISED, severity="blocker"),
                    dict(RAISED, anchor="Coverage-Gap"),
                    dict(RAISED, category=None)):
        assert raised(finding) and review_funding.counts_blocking(finding)
        assert review_funding.clears_review_bar(finding)
    # by its fields alone: a Minor, an anchor that names neither, comment
    # wording and a finding the driver cannot read stay as tagged
    for finding in (dict(RAISED, severity="Minor"),
                    dict(RAISED, anchor="contradiction"),
                    dict(RAISED, anchor="repro-trace"),
                    dict(RAISED, anchor="analyzer"),
                    dict(RAISED, anchor="none"),
                    dict(RAISED, category="comment-prose"),
                    dict(RAISED, id=""), dict(RAISED, impact="low"), "F1"):
        assert not raised(finding)
        assert not review_funding.counts_blocking(finding)
    # one tagged blocking is the reviewer's own, not raised
    assert not raised(dict(RAISED, impact="blocking"))
    assert review_funding.counts_blocking(dict(RAISED, impact="blocking"))
    assert review_funding.raised_line(()) == ""
    assert review_funding.raised_line(("F1",)) == RAISED_SAID
    assert "counts F1 and F4 as" in review_funding.raised_line(("F1", "F4"))
    assert "tags them advisory" in review_funding.raised_line(("F1", "F4"))


def test_review_call_rules_on_a_raised_finding_as_one_tagged_blocking():
    call = review_funding.review_call
    cap = review_funding.REVIEW_ROUND_CAP
    # a signoff over one is no pass; round 1 funds it with the rest
    for outcome in ("signoff", "issues"):
        assert call(1, {"outcome": outcome, "findings": [RAISED, MINOR]}) \
            == review_funding.ReviewCall("fix", raised=("F1",))
    # round 2 funds it alone, a finding the driver cannot read beside it in
    # a signoff or not
    for findings in ([RAISED, MINOR], [RAISED, {"summary": "x"}]):
        got = call(2, {"outcome": "signoff", "findings": findings})
        assert (got.course, got.funded, got.unfunded, got.raised) == (
            "fix", ("F1",), (findings[1],), ("F1",))
        assert got.why.endswith("these findings are not." + RAISED_SAID)
    # the last round asks the operator, saying who counted it
    got = call(cap, {"outcome": "signoff", "findings": [RAISED]})
    assert (got.course, got.asked) == ("ask", (RAISED,))
    assert got.why.endswith("on an anchor other than `none`." + RAISED_SAID)
    # a critical names it beside those tagged blocking
    assert call(1, {"outcome": "critical", "findings": [
        RAISED, MINOR, dict(MAJOR, id="F4")]}).asked \
        == (RAISED, dict(MAJOR, id="F4"))
    # advisory findings the driver does not raise leave a signoff a pass
    assert call(1, {"outcome": "signoff", "findings": [ADVISORY, MINOR]}) \
        == review_funding.ReviewCall("pass")


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
