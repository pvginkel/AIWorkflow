"""Tests for planning_passes: the writer's pass, the one review and the one fix pass after it. Which
findings go to the operator and which straight to the writer, and what a rerun resumes.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_passes.py` or via pytest.
"""

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    OPERATOR,
    R_GAPS,
    R_GO,
    R_ISSUES,
    W_DONE,
    W_Q,
    ScriptedLoop,
    finds,
    load_state,
    make_slice,
    quiet,
    run_to_exit,
)

R_Q = ("plan-reviewer", {"outcome": "questions",
                         "summary": "undecided semantics"}, finds(OPERATOR))


def test_announce_lines_mark_pass_starts(capsys):
    """stdout carries one terse timestamped line per pass start and the
    final verdict — the watching caller's progress feed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 0
        lines = [ln for ln in capsys.readouterr().out.splitlines() if ln]
        assert lines, "the loop announced nothing"
        assert all(re.match(r"^\[\d\d:\d\d:\d\d\] ", ln) for ln in lines)
        joined = "\n".join(lines)
        assert "plan-writer r1" in joined
        assert "plan-reviewer r1" in joined
        assert "plan complete" in joined


def test_review_issues_exit_for_adjudication_then_one_fix_pass():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
        assert run_to_exit(loop) == 4
        state = load_state(slice_dir)
        assert state["phase"] == "adjudicating"
        assert state["pending_review"] == 1
        # The rerun once the findings are ruled: exactly one writer fix pass, no
        # confirming review.
        loop2 = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop2) == 0
        assert not loop2.script
        assert [s[0] for s in loop2.spawned] == ["plan-writer"]
        assert load_state(slice_dir)["review_rounds"] == 1
        fix_prompt = loop2.prompts[0][1]
        assert "plan_review_r1.md" in fix_prompt
        assert "rulings recorded in plan.md supersede" in fix_prompt


def test_a_review_of_gaps_alone_ends_in_the_writers_fix_pass_not_exit_4():
    """A gap — a blocking finding that says its disposition, with no options
    to choose between — needs no product choice: a review of gaps alone goes
    on to the one writer fix pass in the same run, with no document and no
    exit 4, and no review follows the pass."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GAPS, W_DONE])
        code, out, _ = quiet(loop)
        assert code == 0
        assert not loop.script
        assert loop.spawned == [("plan-writer", 1, "done"),
                                ("plan-reviewer", 1, "issues"),
                                ("plan-writer", 2, "done")]
        assert not (slice_dir / "asks").exists()
        assert "document:" not in out
        state = load_state(slice_dir)
        assert (state["phase"], state["pending_review"], state["review_ruled"],
                state["exit"]["code"]) == ("done", 1, False, 0)
        fix_prompt = loop.prompts[2][1]
        assert "plan_review_r1.md" in fix_prompt
        assert ("findings on slice 099_test_slice's plan are gaps that\n"
                "need no ruling") in fix_prompt
        assert "The operator has ruled" not in fix_prompt
        assert ("[plan-reviewer r1] 1 gap(s) need no ruling — the writer's "
                "fix pass closes them\n") in (slice_dir / "plan_log.txt").read_text()


def test_a_review_with_a_choice_puts_the_choice_alone_and_the_fix_pass_closes_its_gap():
    """The finding with options exits 4 as the document's one ask; the gap
    beside it stays out of the document and goes to the fix pass the ruling
    drives. A state from before the gaps' route reads as a ruled review."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES]))[0] == 4
        store = asks.load(slice_dir / "asks" / "1-plan-review.md")
        assert [e["headline"] for e in store["entries"]] == [OPERATOR["headline"]]
        state = load_state(slice_dir)
        assert (state["phase"], state["review_ruled"]) == ("adjudicating", True)
        assert "[plan-reviewer r1] 1 gap(s) need no ruling" in \
            (slice_dir / "plan_log.txt").read_text()
        del state["review_ruled"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        loop = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop) == 0
        assert loop.prompts[0][1].startswith(
            "The operator has ruled on the plan-reviewer's findings on slice\n"
            "099_test_slice's plan. Slice folder: ")


def test_a_gap_fix_pass_resumed_after_its_questions_still_has_no_ruling_behind_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_DONE, R_GAPS, W_Q]))[0] == 4
        assert load_state(slice_dir)["phase"] == "questions"
        loop = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop) == 0
        prompt = loop.prompts[0][1]
        assert "are gaps that\nneed no ruling" in prompt
        assert "plan_questions_r2.json" in prompt
        assert "rulings section now holds the answers" in prompt


def test_plan_edits_during_adjudication_still_dispatch_the_fix_pass():
    """Regression, Triage #460 + #511 — the loop must not infer "the fixes
    are in" from the plan's content.

    The adjudication procedure REQUIRES the rulings to be written before the
    rerun, and a reversed ruling routinely falsifies an ordering or
    not-in-scope bullet, so those edits are normal plan maintenance. The old
    hash heuristic read every one of them as applied fixes, set phase=done
    and exited 0 with the unfixed phases — silently. Nested `####`
    subheadings inside the rulings section were a second way in: the strip
    stopped at the first one, so the rest of the rulings counted too.
    """
    edits = {
        "flat rulings only": lambda t: t.replace(
            "1. The operator's first requirement, verbatim.",
            "1. The operator's first requirement, verbatim.\n"
            "- Ruling (2026-08-02): both mechanisms overturned; use the "
            "existing watch."),
        "rulings carrying #### subheadings": lambda t: t.replace(
            "1. The operator's first requirement, verbatim.",
            "#### Shape\n\n1. The operator's first requirement, verbatim.\n\n"
            "#### The daemon\n\n- Ruling (2026-08-06): keep the poll."),
        "ordering constraints rewritten": lambda t: t.replace(
            "## Ordering constraints\n\nNone.",
            "## Ordering constraints\n\nP1 before P2."),
        "a not-in-scope bullet falsified by a ruling": lambda t: t.replace(
            "## Ordering constraints",
            "## Not in scope\n\n- The codegen change (declined).\n\n"
            "## Ordering constraints"),
    }
    for label, edit in edits.items():
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
            assert run_to_exit(loop) == 4
            plan = slice_dir / "plan.md"
            plan.write_text(edit(plan.read_text()))
            loop2 = ScriptedLoop(slice_dir, [W_DONE])
            assert run_to_exit(loop2) == 0
            assert [s[0] for s in loop2.spawned] == ["plan-writer"], (
                f"{label}: the fix pass it feeds was suppressed")
            assert "rulings recorded in plan.md supersede" in \
                loop2.prompts[0][1]


def test_writer_questions_pause_and_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_Q])
        assert run_to_exit(loop) == 4
        state = load_state(slice_dir)
        assert state["pending_questions"].endswith("plan_questions_r1.json")
        loop2 = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop2) == 0
        resumed_prompt = loop2.prompts[0][1]
        assert "plan_questions_r1.json" in resumed_prompt
        assert "rulings section now holds the answers" in resumed_prompt
        assert load_state(slice_dir)["pending_questions"] is None


def test_reviewer_questions_route_to_adjudication_like_issues():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_Q])
        assert run_to_exit(loop) == 4
        state = load_state(slice_dir)
        assert state["phase"] == "adjudicating"
        assert state["pending_review"] == 1
        loop2 = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop2) == 0
        assert [s[0] for s in loop2.spawned] == ["plan-writer"]
        assert "plan_review_r1.md" in loop2.prompts[0][1]


def test_writer_blocked_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(
            slice_dir,
            [("plan-writer", {"outcome": "blocked", "summary": "no repo"})])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"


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
