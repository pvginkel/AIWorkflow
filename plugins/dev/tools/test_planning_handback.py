"""Tests for planning_handback: the writer's questions and the review's findings as a document Pilot
reads, the faults a hand-back is nudged for, and the findings kept on the review's row.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_handback.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import asks_document  # noqa: E402
import planning_handback  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    BLOCKING,
    OPERATOR,
    QUESTION,
    R_GO,
    R_ISSUES,
    W_DONE,
    W_Q,
    ScriptedLoop,
    asks_questions,
    commits,
    finds,
    load_state,
    make_slice,
    quiet,
    run_to_exit,
)

# -- exit 4: the hand-backs as a document Pilot reads -------------------------

def test_writer_questions_exit_with_a_document_for_the_session_to_register():
    """A `questions` pass puts its hand-back to the operator as a document
    in asks/, rendered through asks.py — a decision where the writer gave
    options, its recommendation kept — names it on stdout and in the exit
    record, carries the plan task as `step`, and commits nothing of it: the
    session commits what it registers."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_Q], step="t7")
        code, out, err = quiet(loop)
        assert code == 4
        document = slice_dir / "asks" / "1-plan-questions.md"
        assert f"document: {document}" in out.splitlines()
        assert "QUESTIONS PENDING (plan-writer r1)" in err
        record = load_state(slice_dir)["exit"]
        assert record["code"] == 4
        assert record["reason"] == "questions"
        assert record["document"] == str(document)
        store = asks.load(document)
        assert store["title"] == "Slice 099: the plan-writer's questions"
        assert store["step"] == "t7"
        assert "pass r1 on slice 099's plan" in store["context"][0]
        assert [(e["id"], e["kind"], e["headline"], e.get("recommend"))
                for e in store["entries"]] == [
            ("D1", "decision", QUESTION["headline"], "Postgres")]
        assert {bid: (b["kind"], b["lines"]) for bid, b in
                asks_document.read_back(document.read_text()).items()} == {
            "D1": ("decision", {})}
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]


def test_review_findings_put_one_ask_each_and_leave_the_advisory_in_the_review():
    """An operator-decidable finding goes as a decision on its options with
    no winner named, or as a question where it gives none, and a blocking
    one with options as a decision on them; a gap, a blocking finding on the
    reviewer's disposition, goes to the writer's fix pass, and an advisory
    note stays in the prose review."""
    advisory = {"class": "advisory", "headline": "P1 runs long",
                "body": "It could split."}
    open_fact = {"class": "operator", "headline": "Which tenant owns the data",
                 "body": "Neither slice.md nor the code says."}
    choice = {"class": "blocking", "headline": "P1 and P2 both build the queue",
              "body": "Each phase's outcome carries the queue.",
              "options": [{"label": "P1", "line": "the producer builds it"},
                          {"label": "P2", "line": "the consumer builds it"}]}
    review = ("plan-reviewer", {"outcome": "issues", "summary": "x"},
              finds(OPERATOR, BLOCKING, choice, advisory, open_fact))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        code, out, _ = quiet(ScriptedLoop(slice_dir, [W_DONE, review]))
        assert code == 4
        document = slice_dir / "asks" / "1-plan-review.md"
        assert f"document: {document}" in out.splitlines()
        store = asks.load(document)
        assert store["title"] == "Slice 099: the plan review's findings"
        assert store["summary"] == ("Slice 099's plan waits on 3 rulings "
                                    "before the plan loop can go on")
        assert store["context"] == []
        assert document.read_text().split("---\n", 2)[2].startswith(
            f"\n## {OPERATOR['headline']}\n")
        assert "step" not in store
        entries = [{k: e.get(k) for k in ("id", "kind", "headline",
                                         "proposal", "recommend")}
                   for e in store["entries"]]
        assert entries == [
            {"id": "D1", "kind": "decision", "headline": OPERATOR["headline"],
             "proposal": None, "recommend": None},
            {"id": "D2", "kind": "decision", "headline": choice["headline"],
             "proposal": None, "recommend": None},
            {"id": "Q1", "kind": "question", "headline": open_fact["headline"],
             "proposal": None, "recommend": None}]
        assert load_state(slice_dir)["exit"]["reason"] == "review"


def test_the_plan_task_is_kept_for_the_reruns_that_do_not_give_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_Q], step="t3"))[0] == 4
        code, _, _ = quiet(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES]))
        assert code == 4
        assert asks.load(slice_dir / "asks" / "2-plan-review.md")["step"] == "t3"
        assert load_state(slice_dir)["step"] == "t3"


def test_a_faulty_hand_back_is_nudged_once_then_put():
    """A hand-back the operator cannot be shown goes back to the session
    that wrote it, once, with its faults; fixed, the exit goes on."""
    missing = ("plan-writer", {"outcome": "questions", "summary": "q"})
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [missing],
                            nudge_effect=asks_questions(QUESTION))
        assert quiet(loop)[0] == 4
        assert [role for role, _ in loop.nudges] == ["plan-writer"]
        nudge = loop.nudges[0][1]
        assert "plan_questions_r1.json cannot go to the operator" in nudge
        assert "- plan_questions_r1.json is not there" in nudge
        assert (slice_dir / "asks" / "1-plan-questions.md").exists()


def test_a_hand_back_still_faulty_after_its_nudge_bails():
    headed = dict(QUESTION, body="Context.\n\n## A heading\n\nMore.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "questions", "summary": "q"},
             asks_questions(headed))])
        assert quiet(loop)[0] == 3
        assert len(loop.nudges) == 1
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"].startswith(
            "plan-writer's hand-back plan_questions_r1.json cannot go to the "
            "operator after a nudge:\n- questions 1: ")
        assert "heading" in bail["details"]
        assert not (slice_dir / "asks").exists()
        assert load_state(slice_dir)["exit"] == {
            "code": 3, "ts": load_state(slice_dir)["exit"]["ts"],
            "reason": "protocol_failure"}


def test_read_handback_names_every_fault():
    def faults(role, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "handback.json"
            path.write_text(data if isinstance(data, str) else json.dumps(data))
            return planning_handback.read_handback(role, path)

    assert faults("plan-writer", "{not json")[1][0].startswith(
        "handback.json is no JSON")
    assert faults("plan-writer", {"questions": "one"})[1] == [
        'handback.json is no {"questions": [...]}']
    assert faults("plan-writer", {"questions": []})[1] == [
        "handback.json holds no question that needs a ruling"]
    _, found = faults("plan-writer", {"questions": [
        dict(QUESTION, recommend="MySQL"),
        {"headline": "x", "body": "y", "why": "z"},
        {"headline": "", "body": "y"}]})
    assert len(found) == 3
    assert "recommend: MySQL" in found[0] and found[0].startswith("questions 1:")
    assert found[1] == "questions 2: no field why"
    assert found[2].startswith("questions 3:")
    entries, found = faults("plan-reviewer", {"findings": [
        {"class": "blocking", "headline": "h", "body": "b"},
        {"class": "nit", "headline": "h", "body": "b"},
        {"class": "advisory", "headline": "h", "body": "b"}]})
    assert entries == []
    assert found == [
        "findings 1: a blocking finding says its disposition, as a "
        "`proposal` or `options`",
        "findings 2: `class` is blocking, operator or advisory, not 'nit'"]
    entries, found = faults("plan-reviewer", {"findings": [
        {"class": "advisory", "headline": "h", "body": "b"}]})
    assert (entries, found) == (
        [], ["handback.json holds no finding that needs a ruling"])
    entries, found = faults("plan-writer", {"questions": [
        {"headline": "Name the queue", "body": "b",
         "options": ["jobs", "work"]}]})
    assert found == []
    assert entries == [{"kind": "decision", "headline": "Name the queue",
                        "body": "b", "options": ["jobs", "work"]}]


def test_the_plan_reviewers_row_keeps_its_findings_and_a_go_none():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        row = load_state(slice_dir)["history"][-1]
        assert row["role"] == "plan-reviewer"
        assert row["findings"] == [
            {"class": "operator", "headline": OPERATOR["headline"], "gap": False},
            {"class": "blocking", "headline": BLOCKING["headline"], "gap": True}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert "findings" not in load_state(slice_dir)["history"][-1]


def test_a_review_whose_hand_back_has_faults_still_keeps_what_it_found():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        bad = {"class": "blocking", "headline": "A gap with no disposition",
               "body": "It says no proposal."}
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            code = run_to_exit(ScriptedLoop(slice_dir, [
                W_DONE, ("plan-reviewer", {"outcome": "issues", "summary": "x"},
                         finds(bad))]))
        assert code == 3
        assert load_state(slice_dir)["history"][-1]["findings"] == [
            {"class": "blocking", "headline": "A gap with no disposition", "gap": True}]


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
