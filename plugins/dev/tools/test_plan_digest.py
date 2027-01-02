"""Tests for plan_digest — the digest a writer's dispatch carries, and the done-records'
summaries in it.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_plan_digest.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_digest  # noqa: E402
import plan_phases  # noqa: E402
from testkit_slice import phase_section  # noqa: E402


def test_phase_digest_shapes():
    """build_phase_digest and its readers, on a plan in the template's
    shape: sections run to the next `##` or the first phase heading; a done
    phase without a `**Done` opener contributes its whole section; long
    stats keep their head and their summary; slice_intent is the first
    paragraph after the title."""
    plan = "\n".join([
        "# Slice 9 — The one-liner", "",
        "## Requirements / rulings", "", "- R1. Yes.", "",
        "## Task shape", "", "localized — because.", "",
        phase_section("1", "Old", done=True, body="Did it.\n"),
        phase_section("2", "Now", body="Do this.\n"),
        "## Not in scope", "", "- Nope.", ""])
    digest = plan_digest.build_phase_digest(
        plan, "2", "", [], [("/r", "\n".join(
            [f" f{i} | 1 +" for i in range(60)] + [" 60 files changed"]))])
    assert "**Slice.** Slice 9 — The one-liner" in digest
    assert "- R1. Yes." in digest and "- Nope." in digest
    assert "localized — because." not in digest
    assert "### P1 — Old ✅ DONE" in digest and "Did it." in digest
    assert "### P2 — Now" in digest and "Do this." in digest
    assert "Later phases" not in digest
    assert " f0 | 1 +" in digest and " f59 | 1 +" not in digest
    assert " … 21 more files" in digest and " 60 files changed" in digest
    assert plan_digest.slice_intent(
        "# T\n\n\nFirst para\ncontinues.\n\nSecond.\n") \
        == "First para\ncontinues."
    assert plan_digest.slice_intent("") == ""
    # A frontmatter block above the title is skipped, blank lines around it
    # included; an opener with no closer is not frontmatter.
    assert plan_digest.slice_intent(
        "---\nissue: KC-1201\n---\n# T\n\nFirst para.\n\nSecond.\n") \
        == "First para."
    assert plan_digest.slice_intent(
        "---\nissue: KC-1201\n---\n\n\n# T\n\nFirst para.\n") == "First para."
    assert plan_digest.slice_intent(
        "---\nissue: KC-1201\n\n# T\n\nFirst para.\n") == "---\nissue: KC-1201"
    # a phase id the plan does not carry digests the slice parts only
    assert "Your phase" not in plan_digest.build_phase_digest(plan, "7", "", [], [])


def test_slice_digest_carries_rulings_and_every_done_record():
    """build_slice_digest, the doc phase's: the title, the rulings sections,
    each phase's done-record from its opener (a phase without one gives its
    whole section; one not done says so) — and no intent, no criteria, no
    phase text."""
    plan = "\n".join([
        "# Slice 9 — The one-liner", "",
        "## Requirements / rulings", "", "- R1. Yes.", "",
        "## Task shape", "", "localized — because.", "",
        phase_section("1", "Old", done=True,
                      body="Plan text.\n\n**Done (P1).** Landed X.\n"),
        phase_section("2", "Bare", done=True, body="Only text.\n"),
        phase_section("3", "Open", body="Do this.\n"),
        "## Not in scope", "", "- Nope.", ""])
    digest = plan_digest.build_slice_digest(plan)
    assert digest.startswith("---\n\n# Orientation digest — the whole slice")
    assert "**Slice.** Slice 9 — The one-liner" in digest
    assert "- R1. Yes." in digest and "- Nope." in digest
    assert "localized — because." not in digest
    assert "## What each phase settled (their done-records)" in digest
    assert "### P1 — Old ✅ DONE" in digest and "**Done (P1).** Landed X." in digest
    assert "Plan text." not in digest
    assert "### P2 — Bare ✅ DONE" in digest and "Only text." in digest
    assert "### P3 — Open" in digest and "(not done yet)" in digest
    assert "Do this." not in digest
    assert "Acceptance criteria" not in digest
    # an unreadable or empty plan digests to the heading alone
    assert "settled" not in plan_digest.build_slice_digest("")


def test_digests_carry_the_requirements_without_a_criterion():
    """Both digests — the doc phase's whole-slice one and a writer's phase
    one — carry the `## Without a criterion` section verbatim beside the
    requirements and what the slice leaves out; `## Task shape` stays out."""
    plan = "\n".join([
        "# Slice 9 — The one-liner", "",
        "## Requirements / rulings", "", "- R1. Yes.", "- R2. Also.", "",
        "## Task shape", "", "localized — because.", "",
        "## Without a criterion", "",
        '- R2, the manual page for `knob` — the doc phase\'s: docs/plan.md, '
        '"Every knob gets its page."', "",
        phase_section("1", "Now", body="Do this.\n"),
        "## Not in scope", "", "- Nope.", ""])
    bullet = ('- R2, the manual page for `knob` — the doc phase\'s: '
              'docs/plan.md, "Every knob gets its page."')
    for digest in (plan_digest.build_slice_digest(plan),
                   plan_digest.build_phase_digest(plan, "1", "", [], [])):
        assert "## Without a criterion" in digest and bullet in digest
        assert "- R1. Yes." in digest and "- Nope." in digest
        assert "localized — because." not in digest


DONE_RECORD_TWO_PART = (
    "Plan text for P1.\n\n"
    "**Done (P1).** Landed the seam in `x.py`,\n"
    "gate green on the second round.\n\n"
    "Later phases:\n"
    "- the seam is `x.py`, call it from your handler\n"
    "- the fixture is owed: P4 writes it\n\n"
    "- **Round 2 (F1):** the story.\n\n"
    "Gate: kc project test OK, 240 tests\n")


def test_phase_digest_carries_the_done_record_summary():
    """The writer's per-phase digest takes each earlier record's summary —
    its opener paragraph plus the `Later phases:` list — not the phase's own
    story (rounds, witnessed reds, the gate line). A record with no such
    block, and a done phase with no opener at all, are carried whole; the
    doc phase's whole-plan digest still gets every record entire."""
    plan = "\n".join([
        "# Slice 9 — The summary", "",
        "## Phases", "",
        phase_section("1", "Groundwork", done=True, body=DONE_RECORD_TWO_PART),
        phase_section("2", "Bare", done=True,
                      body="**Done (P2).** Bare.\n\nGate: OK\n"),
        phase_section("3", "No opener", done=True, body="Only plan text.\n"),
        phase_section("4", "Mine", body="Do this.\n")])
    digest = plan_digest.build_phase_digest(plan, "4", "", [], [])
    assert "## Settled by earlier phases (their done-record summaries)" in digest
    # P1: the opener paragraph and the whole `Later phases:` list
    assert "**Done (P1).** Landed the seam in `x.py`,\n" \
           "gate green on the second round." in digest
    assert "Later phases:" in digest
    assert "- the seam is `x.py`, call it from your handler" in digest
    assert "- the fixture is owed: P4 writes it" in digest
    # …and none of the phase's own story behind it
    assert "the story." not in digest
    assert "240 tests" not in digest
    assert "Plan text for P1." not in digest
    # P2: an opener with no block — the record whole
    assert "**Done (P2).** Bare." in digest and "Gate: OK" in digest
    # P3: no opener at all — its whole section
    assert "Only plan text." in digest
    # the doc phase reads the records entire
    assert "the story." in plan_digest.build_slice_digest(plan)

    phases, _ = plan_phases.parse_plan(plan)
    by_id = {p.id: p for p in phases}
    assert plan_digest.done_record_summary(by_id["1"]) == [
        "**Done (P1).** Landed the seam in `x.py`,",
        "gate green on the second round.",
        "",
        "Later phases:",
        "- the seam is `x.py`, call it from your handler",
        "- the fixture is owed: P4 writes it",
    ]
    assert plan_digest.done_record_summary(by_id["2"]) is None
    assert plan_digest.done_record_summary(by_id["3"]) is None
    assert plan_digest.records_without_summary(plan, "4") == ["2", "3"]
    assert plan_digest.records_without_summary(plan, "2") == []


def test_done_record_summary_takes_the_marker_bold_or_plain():
    """`Later phases:` is recognised bolded, as the writers emit it."""
    plan = "\n".join([
        "# Slice 9 — Bold", "", "## Phases", "",
        phase_section("1", "Groundwork", done=True,
                      body="**Done (P1).** Landed.\n\n"
                           "**Later phases:**\n- use the seam.\n\n"
                           "Gate: OK\n"),
        phase_section("2", "Mine", body="Do this.\n")])
    phases, _ = plan_phases.parse_plan(plan)
    assert plan_digest.done_record_summary(phases[0]) == [
        "**Done (P1).** Landed.", "", "**Later phases:**", "- use the seam."]
    assert plan_digest.records_without_summary(plan, "2") == []


def _recorded(body: str) -> tuple[str, plan_phases.Phase]:
    """A plan whose P1 is done with `body` as its record, and that phase."""
    plan = "\n".join([
        "# Slice 9 — The list", "", "## Phases", "",
        phase_section("1", "Groundwork", done=True, body=body),
        phase_section("2", "Mine", body="Do this.\n")])
    return plan, plan_phases.parse_plan(plan)[0][0]


def test_done_record_summary_takes_a_list_behind_blank_lines():
    """AIWF-445: a blank line between `Later phases:` and its list is ordinary
    Markdown. Of AIWorkflow's slice 029 three phases in a row had one, and the
    next writer got three bare labels."""
    for label in ("Later phases:", "**Later phases:**"):
        for blank in ("\n", "\n\n\n", "  \n"):
            plan, phase = _recorded(
                f"**Done (P1).** Landed.\n\n{label}\n{blank}"
                "- use the seam,\n  from your handler.\n- the fixture is owed.\n"
                "\nGate: OK\n")
            assert plan_digest.done_record_summary(phase) == [
                "**Done (P1).** Landed.", "", label, "- use the seam,",
                "  from your handler.", "- the fixture is owed."], (label, blank)
            assert plan_digest.records_without_summary(plan, "2") == []
            digest = plan_digest.build_phase_digest(plan, "2", "", [], [])
            assert f"{label}\n- use the seam,\n" in digest
            assert "Gate: OK" not in digest
    _, numbered = _recorded("**Done (P1).** Landed.\n\nLater phases:\n\n"
                            "1. use the seam.\n")
    assert plan_digest.done_record_summary(numbered)[-1] == "1. use the seam."


def test_a_label_with_nothing_behind_it_is_a_record_without_a_summary():
    """AIWF-445: at the end of the record, or with the record's own text behind
    a blank line, which is not taken for the list. The record rides whole."""
    for label in ("Later phases:", "**Later phases:**"):
        for behind in ("", "\n\n",
                       "\nThe re-capture found two payloads.\n\n- its story\n",
                       "\n**Round 2 (F1).** The story.\n",
                       "\n2026 was the year.\n"):
            plan, phase = _recorded(
                f"**Done (P1).** Landed.\n\n{label}\n{behind}")
            assert plan_digest.done_record_summary(phase) is None, behind
            assert plan_digest.records_without_summary(plan, "2") == ["1"]
            digest = plan_digest.build_phase_digest(plan, "2", "", [], [])
            assert "\n".join(plan_digest.done_record(phase)) in digest


def test_text_right_behind_the_label_is_taken_as_it_stands():
    """With no blank line between, what follows the label is its own, whether
    it opens with a list marker or not."""
    _, phase = _recorded("**Done (P1).** Landed.\n\nLater phases:\n"
                         "nothing is owed.\n\nGate: OK\n")
    assert plan_digest.done_record_summary(phase) == [
        "**Done (P1).** Landed.", "", "Later phases:", "nothing is owed."]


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
