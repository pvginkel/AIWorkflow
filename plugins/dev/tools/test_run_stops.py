"""Tests for run_stops — a bail, what it leaves for the resume, and the question it puts to the
operator.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_stops.py` or via pytest.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_checks  # noqa: E402
import detached_run  # noqa: E402
import run_questions  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import load_state, make_slice  # noqa: E402

# -- a stop, and the resume after it ------------------------------------------

def test_a_question_the_driver_died_with_is_put_by_the_resume():
    """Its record was on disk and its exit was not, so nobody was asked: the
    resume exits 4 with it, and does not take the plan as it stands for the
    answer. The resume after that does."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        asked = json.loads((slice_dir / "bailout.json").read_text())
        state = load_state(slice_dir)
        del state["exit"]           # as a kill before the exit leaves it
        (slice_dir / "state.json").write_text(json.dumps(state))

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text()) == asked
        assert len(load_state(slice_dir)["bailouts"]) == 1

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script

    # an earlier driver's question was asked, and the one that died after it
    # had its answer
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        assert run_to_exit(r) == 4

        def dies(loop):
            raise KeyboardInterrupt

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], dies)], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 130
        state = load_state(slice_dir)
        del state["exit"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script


def test_a_bail_leaves_run_phase_at_its_stage_and_resume_reenters_it():
    """Slice 209's second waste: the doc phase bailed, and the resume replayed
    every step after the phases before reaching the doc writer again.
    `run_phase` is left where the run stopped, so `--resume` re-enters that
    stage — what the contract always promised."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "blocked",
                            "summary": "a survey never came back"}),
        ]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        assert not r1.script
        state = load_state(slice_dir)
        assert state["run_phase"] == "docs", (
            "the stage the run stopped in, not `bailed`")
        assert len(state["bailouts"]) == 1
        assert json.loads((slice_dir / "bailout.json").read_text())["reason"] \
            == "blocked"

        r2 = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == [
            "doc-writer", "test-agent"], "no second review"
        assert r2.sweep_calls == []
        assert load_state(slice_dir)["run_phase"] == "done"


# -- a question's document and its renders ------------------------------------

def test_a_writers_question_is_rendered_as_the_document_to_register():
    """Decision 4: a question verdict's options and recommendation make a
    decision; without them it is a question; options asks.py refuses are
    said in the body, never dropped."""
    for verdict, block in (
            ({"outcome": "question", "summary": "Which auth scheme?",
              "options": ["OIDC", {"label": "Basic", "line": "one header"}],
              "recommend": "OIDC"},
             "```decision id=D1\noptions:\n  - OIDC\n  - Basic: one header\n"
             "recommend: OIDC\n```"),
            ({"outcome": "question", "summary": "Which auth scheme?"},
             "```question id=Q1\n```"),
            ({"outcome": "question", "summary": "Which auth scheme?",
              "options": ["OIDC", "OIDC"]},
             "```question id=Q1\n```")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict)], repo_root=repo)
            assert run_to_exit(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            document = Path(bail["document"])
            assert document == slice_dir / "asks" / "1-run-question.md"
            assert load_state(slice_dir)["bailouts"][-1]["document"] == str(document)
            doc = document.read_text()
            assert "## The code-writer's question in P1\n\nWhich auth scheme?" in doc
            assert block in doc, doc
            assert ("The run of slice 074 stopped in P1 on a writer's question "
                    "only you can answer.") in doc
            if verdict.get("options") == ["OIDC", "OIDC"]:
                assert "The options it gave:\n\n- OIDC\n- OIDC" in doc


def test_a_question_whose_document_cannot_be_written_still_stops():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "question",
                                                      "summary": "which?"})],
                         repo_root=repo)

        def refuse(*a, **kw):
            raise asks_checks.AskError("no")
        with patched(run_questions, render_question_document=refuse):
            assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())["document"] is None
        assert "the question's document was not written: no" in \
            (slice_dir / "log.txt").read_text()


def test_a_writers_question_attaches_its_renders_to_its_document():
    """The renders kept go into bailout.json and the bail's row as
    `attach`, the document's ask names them, `wait` prints a line per file
    after `document:`, and the ones dropped are in the log."""
    verdict = {"outcome": "question", "summary": "Ship the new header?",
               "options": ["Ship it", "Keep the old one"],
               "recommend": "Ship it",
               "renders": ["renders/P1/before.png", "renders/P1/after.webp",
                           "renders/P2/elsewhere.png", "renders/P1/gone.png"]}

    def draw(loop):
        for name in ("P1/before.png", "P1/after.webp", "P2/elsewhere.png"):
            path = loop.slice_dir / "renders" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x89PNG")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", verdict, draw)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        kept = ["renders/P1/before.png", "renders/P1/after.webp"]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == kept
        assert bail["document"] and bail["reason"] == "operator_question"
        assert load_state(slice_dir)["bailouts"][-1]["attach"] == kept
        doc = Path(bail["document"]).read_text()
        assert ("Ship the new header?\n\nOpen the renders attached to this "
                "document before you answer: `renders/P1/before.png` and "
                "`renders/P1/after.webp`.") in doc
        assert "```decision id=D1\n" in doc
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] a render the question lists is not attached — "
                "renders/P2/elsewhere.png: not inside renders/P1/") in log
        assert ("[P1] a render the question lists is not attached — "
                "renders/P1/gone.png: no such file") in log
        assert ("[P1] the question attaches 2 render(s): "
                "renders/P1/before.png, renders/P1/after.webp") in log
        assert detached_run._ended_lines(4, slice_dir) == [
            "ended: exit 4", "reason: operator_question (P1)",
            f"document: {bail['document']}",
            f"attach: {os.path.abspath(slice_dir / kept[0])}",
            f"attach: {os.path.abspath(slice_dir / kept[1])}",
            f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}"]
    # one render is said in the singular; none leaves the body as it was
    assert run_questions.renders_sentence(["renders/P1/a.png"]) == (
        "Open the render attached to this document before you answer: "
        "`renders/P1/a.png`.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", dict(
            verdict, renders=["renders/P1/gone.png"]))], repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == []
        assert "Open the render" not in Path(bail["document"]).read_text()
        assert not [ln for ln in detached_run._ended_lines(4, slice_dir)
                    if ln.startswith("attach:")]


def test_the_doc_writers_question_attaches_no_renders():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "renders" / "P1").mkdir(parents=True)
        (slice_dir / "renders" / "P1" / "a.png").write_bytes(b"x")
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "question", "summary": "Which page?",
                            "renders": ["renders/P1/a.png"]})],
            repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["phase"] is None and bail["attach"] == []
        assert "Open the render" not in Path(bail["document"]).read_text()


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
