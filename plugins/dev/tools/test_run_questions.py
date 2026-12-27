"""Tests for run_questions — the asks a stop puts to the operator, and the renders a
writer's question attaches.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_questions.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_checks  # noqa: E402
import review_funding  # noqa: E402
import run_questions  # noqa: E402
from testkit_driver import run_loop  # noqa: E402
from testkit_verdicts import ADVISORY, BLOCKER  # noqa: E402


def test_review_question_ask_offers_the_three_courses():
    call = review_funding.review_call(3, {"outcome": "issues",
                                          "findings": [BLOCKER, ADVISORY]})
    ask = run_questions.review_question_ask(4, 3, call, "review/code_review_r4.md")
    assert ask["kind"] == "decision" and "recommend" not in ask
    assert ask["headline"] == "How the slice goes on after review 4"
    assert ask["body"] == (
        call.why + "\n\nThe findings:\n\n"
        "- F1 (Blocker, repro-trace): the empty input corrupts the row\n\n"
        "The review is `review/code_review_r4.md`, attached to this "
        "document. Each course goes on from this review as it stands: none "
        "reviews it again.")
    assert ask["options"] == [
        {"label": "Fix once more",
         "line": "One further fix round for these findings, then review "
                 "round 4: a finding that still clears the bar there asks "
                 "you again."},
        {"label": "Go on",
         "line": "The slice goes on with the findings as they stand, "
                 "recorded in the close-out report."},
        {"label": "Stop the slice", "line": "The run stays stopped here."}]
    assert asks_checks.entry_problems(dict(ask, id="1")) == []
    # a critical before the last round goes on by the loop's own rule
    early = run_questions.review_question_ask(
        1, 1, review_funding.review_call(1, {"outcome": "critical"}),
        "review/code_review_r1.md", attached=False)
    assert early["options"][0]["line"] == (
        "One further fix round for these findings, then review round 2, "
        "which goes on by the loop's own rule.")
    assert "\n\nThe findings:" not in early["body"]
    assert ("The review is `review/code_review_r1.md`, which the run did "
            "not find to attach.") in early["body"]


def test_each_question_reason_puts_its_own_ask():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "slices" / "074_x"
        slice_dir.mkdir(parents=True)
        cases = (
            (run_loop.Bailout("missing_tools", question=True,
                              details="- use: go\n# not a heading"),
             "## Give this environment the tool containers\n",
             "```action id=A1\ncheck: the pod runs every tool container"),
            (run_loop.Bailout("generation_exhausted", question=True, details="x"),
             "## Stop the follow-up work here\n",
             "```decision id=D1\nproposal: \"Stop here: the work appended last"),
            (run_loop.Bailout("plan_doc", phase="3", question=True, details="x"),
             "## Correct plan.md in P3\n", "```decision id=D1\nproposal:"),
            (run_loop.Bailout("something_new", question=True, details="why?"),
             "## The run's question\n", "```question id=Q1\n```"))
        for n, (bail, heading, block) in enumerate(cases, 1):
            path = run_questions.render_question_document(slice_dir, bail, None)
            assert path.name.startswith(f"{n}-"), path
            doc = path.read_text()
            assert heading in doc and block in doc, doc
            assert "step:" not in doc
        # a heading in the details stays the driver's text
        assert "\\# not a heading" in (slice_dir / "asks" / "1-missing-tools.md").read_text()


def test_question_renders_keeps_the_phases_images_and_drops_the_rest():
    """AIWF-167: what a question's verdict lists in `renders` goes with its
    document only where it is an image file of the phase's own folder."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "slices" / "074_x"
        mine, other = slice_dir / "renders" / "P3", slice_dir / "renders" / "P2"
        mine.mkdir(parents=True)
        other.mkdir(parents=True)
        for path in (mine / "before.png", mine / "After.SVG",
                     mine / "notes.txt", other / "p2.png",
                     Path(tmp) / "outside.png"):
            path.write_text("x")
        (mine / "folder.png").mkdir()
        (mine / "escape.png").symlink_to(Path(tmp) / "outside.png")
        (mine / "alias.png").symlink_to(mine / "before.png")
        kept, dropped = run_questions.question_renders(slice_dir, "3", [
            "renders/P3/before.png", "renders/P3/After.SVG",
            "renders/P3/../P3/before.png", "renders/P3/alias.png",
            "renders/P3/notes.txt", "renders/P2/p2.png",
            "renders/P3/missing.png", "renders/P3/folder.png",
            "renders/P3/../../../../outside.png", "renders/P3/escape.png",
            str(Path(tmp) / "outside.png"), 7, " "])
        assert kept == ["renders/P3/before.png", "renders/P3/After.SVG"]
        assert dropped == [
            "renders/P3/notes.txt: not an image",
            "renders/P2/p2.png: not inside renders/P3/",
            "renders/P3/missing.png: no such file",
            "renders/P3/folder.png: not a regular file",
            "renders/P3/../../../../outside.png: not inside renders/P3/",
            "renders/P3/escape.png: not inside renders/P3/",
            f"{Path(tmp) / 'outside.png'}: not inside renders/P3/",
            "7: not a path", "' ': not a path"]
        assert run_questions.question_renders(slice_dir, "3", None) == ([], [])
        assert run_questions.question_renders(slice_dir, "3", []) == ([], [])
        assert run_questions.question_renders(
            slice_dir, "3", "renders/P3/before.png") == (
            [], ["'renders/P3/before.png': `renders` is not a list"])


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
