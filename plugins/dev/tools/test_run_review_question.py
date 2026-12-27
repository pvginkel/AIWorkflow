"""Tests for run_review_question.py: what a slice review asks the operator, and each answer to
it.
"""

import contextlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import review_funding  # noqa: E402
from plan_rulings import parse_rulings  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    entries_in_full,
    flat,
    load_state,
    make_slice,
    phase_section,
    reviewed,
    reviews_of,
    ruled_plan,
)
from testkit_verdicts import ADVISORY, BLOCKER, MAJOR  # noqa: E402


def test_the_last_round_asks_the_operator_and_fix_once_more_reviews_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        reviews = slice_dir / "review"

        def write_review(loop):
            (reviews / "code_review_r3.md").write_text("# Review r3\n")

        cap = review_funding.REVIEW_ROUND_CAP
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(BLOCKER), V["exec_done"],
                  (*reviewed(ADVISORY, BLOCKER), write_review)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.script
        rv = load_state(slice_dir)["review"]
        assert (rv["runs"], rv["round"]) == (cap, cap)
        assert rv["question"] == {
            "review": 3, "round": 3, "outcome": "issues",
            "findings": [ADVISORY, BLOCKER], "asked": ["F1"],
            "unfunded": [ADVISORY], "why": rv["question"]["why"],
            "subject": ["3"], "heads": {str(repo): "abc123"}}
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["phase"], bail["question"]) == (
            "review_question", None, True)
        assert bail["attach"] == ["review/code_review_r3.md"]
        assert bail["details"].startswith("Review round 2 is the last")
        assert bail["details"].endswith(
            "\n- F1: the empty input corrupts the row")
        store = asks.load(
            asks.store_of(bail["document"]))
        [ask] = store["entries"]
        assert ask["headline"] == "How the slice goes on after review 3"
        assert [o["label"] for o in ask["options"]] == [
            "Fix once more", "Go on", "Stop the slice"]
        # every review and every fix phase was told the round and the cap
        for n, prompt in enumerate(reviews_of(r), 1):
            assert review_funding.reviewer_round_line(n) in flat(prompt), n
        fixes = [flat(p) for role, p in r.prompts if role == "code-writer"][1:]
        assert len(fixes) == cap - 1
        for n, prompt in enumerate(fixes, 1):
            assert prompt.startswith(
                f"Execute phase P{n + 1} of slice 074_test_slice: the driver "
                f"appended it for the findings of slice review {n} that land "
                f"in app. " + review_funding.writer_round_line(n)), n

        # The operator answered "fix once more": the ruling's words are in
        # the plan, and no `proceed` line. The resume appends the fix phase
        # for F1, never reviews round 3 again; round 4 reviews on.
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        assert [role for role, _ in r2.prompts][:2] == [
            "code-writer", "code-reviewer"]
        fix = flat(r2.prompts[0][1])
        assert fix.startswith(
            "Execute phase P4 of slice 074_test_slice: the driver appended it "
            "for the findings of slice review 3 that land in app. The "
            "operator funded this fix round after review round 3")
        assert "the findings this phase is funded for, F1, and no other" in fix
        assert review_funding.reviewer_round_line(4) in flat(r2.prompts[1][1])
        review = (reviews / "code_review_r3.md").read_text()
        assert "## Operator ruling (post-review-3 question)" in review
        assert "The operator funded one further fix round." in review
        state = load_state(slice_dir)
        rv = state["review"]
        assert rv["question"] is None and rv["runs"] == 4
        assert state["phases"]["4"]["status"] == "merged"
        assert ("the operator funded one further fix round after slice review "
                "3; appending its fix phases") in (
            slice_dir / "log.txt").read_text()
        # the review's finding the operator did not fund is recorded
        report = entries_in_full(slice_dir)
        assert "The slice goes on with slice review 3's findings unresolved" \
            in report
        assert ("The operator funded one further fix round after slice review "
                "3 for F1 alone, and these findings do not clear the bar") \
            in flat(report)
        assert "F2 [Major/advisory]: the limit contradicts R3" in report


def test_a_proceed_ruling_answers_the_review_question_without_a_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], reviewed(BLOCKER, outcome="critical")]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        state = load_state(slice_dir)
        # a critical funds no fix phase, even at round 1
        assert sorted(state["phases"]) == ["1"]
        assert state["review"]["question"]["round"] == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == []      # no review file on disk
        # The operator answered "go on": its machine-readable half is the
        # `proceed` line under `## Driver rulings`.
        ruled_plan(slice_dir, "proceed R1 — the premise holds; ship it",
                   body=phase_section("1", "First phase", done=True))
        r2 = ScriptedLoop(slice_dir, list(TAIL), resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        assert "code-reviewer" not in [role for role, _ in r2.prompts]
        assert "code-writer" not in [role for role, _ in r2.prompts]
        assert load_state(slice_dir)["review"]["question"] is None
        report = entries_in_full(slice_dir)
        assert "The slice goes on with slice review 1's findings unresolved" \
            in report
        assert ("Slice review 1 reported `critical`. Review round 1 reported "
                "`critical`: problems that a fix phase of the loop's own does "
                "not settle, with the slice or its premise, or in a commit "
                "that no later one takes them out of. The operator ruled that "
                "the slice goes on with the findings: `- proceed R1 — the "
                "premise holds; ship it` under plan.md's `## Driver rulings`.") in flat(report)
        assert ("**Provenance:** witnessed — plan.md's `## Driver rulings`: "
                "`- proceed R1 — the premise holds; ship it`, slice review 1 "
                "(round 1 of its cycle)") in report
        log = (slice_dir / "log.txt").read_text()
        assert ("slice review 1 goes on with its findings, as `- proceed R1 "
                "— the premise holds; ship it` rules") in log


def test_a_critical_answered_fix_once_more_goes_on_by_round_twos_rule():
    """The same resume answers a critical at round 1 and a question at the
    last round: fix phases for the findings named, then the next review
    under its own round's rule — round 2's here, which funds a fix phase
    where round 4's would ask again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"],
                                     reviewed(MAJOR, outcome="critical")],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        r2 = ScriptedLoop(slice_dir, [
            V["exec_done"], reviewed(BLOCKER), V["exec_done"],
            V["review_signoff"], *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        ruling_fix = flat(r2.prompts[0][1])
        assert ("slice review 1 that land in app. Review round 2 is the last "
                "the loop funds a fix phase from on its own") in ruling_fix
        assert "the findings this phase is funded for, F2, and no other" \
            in ruling_fix
        state = load_state(slice_dir)
        assert state["review"]["fix_phases"]["3"]["ids"] == ["F1"]
        assert [(h["round"], h.get("cycle_round")) for h in state["history"]
                if h["role"] == "code-reviewer"] == [(1, 1), (2, 2), (3, 3)]


def test_findings_unreadable_from_round_two_ask_the_operator():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_issues"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "review_question"
        assert ("Review round 2 reported `issues` with findings the driver "
                "cannot read") in bail["details"]
        question = load_state(slice_dir)["review"]["question"]
        assert (question["review"], question["round"], question["findings"]) \
            == (2, 2, [])
        # fix once more resolves every finding tagged blocking
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert "resolve every finding tagged blocking." \
            in flat(r2.prompts[0][1])


def test_a_proceed_ruling_standing_before_the_question_answers_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "proceed R3 — go on whatever the review says")
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(BLOCKER), V["exec_done"], reviewed(BLOCKER),
                  *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["review"]["question"] is None
        assert "The slice goes on with slice review 3's findings unresolved" \
            in entries_in_full(slice_dir)
        assert not (slice_dir / "bailout.json").exists()


def test_a_proceed_ruling_names_a_slice_review():
    text = ("## Driver rulings\n\n- proceed R1 — ship it\n"
            "- proceed `R2` — ship that too\n- proceed 3 — no R\n"
            "- proceed R1 — again\n- merge P1 — the old kind\n")
    rulings, errors = parse_rulings(text)
    assert [(r.kind, r.target, r.review, r.why) for r in rulings] == [
        ("proceed", "R1", 1, "ship it"), ("proceed", "R2", 2, "ship that too")]
    assert [r.key for r in rulings] == ["proceed R1", "proceed R2"]
    joined = "\n".join(errors)
    assert "`- proceed 3 — no R` is not a driver ruling" in joined
    assert "`- proceed R<n> — <why>`" in joined
    assert "`proceed R1` is ruled twice" in joined
    # the per-phase review's `merge` ruling went with it (AIWF-290)
    assert "`- merge P1 — the old kind` is not a driver ruling" in joined
    assert parse_rulings("## Driver rulings\n\n- prd ../A — go\n")[0][0].review \
        is None
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "proceed R9 — a review not run yet")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r._review_ruling("proceed", 9) is not None
        assert r._review_ruling("proceed", 1) is None
        # a proceed ruling is no target's: no gate, tool or sweep reads it
        assert r._current_rulings() == []


def test_a_review_whose_question_is_not_on_record_yet_is_made_again():
    """What the review came to and the question it asks go to the disk with
    the stop's own record. A driver killed before that leaves the phases
    unread, never read with their findings nobody's or a question answered
    that nobody was asked."""
    def dies():
        raise KeyboardInterrupt

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], reviewed(BLOCKER),
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        r._restore_bases = dies
        with contextlib.suppress(KeyboardInterrupt):
            run_to_exit(r)
        assert not r.script and not (slice_dir / "bailout.json").exists()
        review = load_state(slice_dir)["review"]
        assert (review["runs"], review["question"]) == (1, None)
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script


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
