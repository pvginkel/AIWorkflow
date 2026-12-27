"""Tests for owed.py: the asks that the hold stops with, a decision or an action by what is owed,
with their options, and an action whose own checks show it done.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_owed_asks.py` or via pytest.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_document  # noqa: E402
import close_out  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_wrap_up  # noqa: E402
from testkit_fixes_delivery import labels  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_owed import (  # noqa: E402
    HEADLINE,
    OPTIONS,
    also,
    clears,
    documents,
    enter,
    enters,
    entry,
    one,
    put,
    ran,
    resumed,
    scripted,
    told,
    unsettles,
    writes,
)
from testkit_slice import make_sibling, make_slice, phase_section, rc  # noqa: E402


def criteria(slice_dir, **worded):
    (slice_dir / "verification.json").write_text(json.dumps({"items": [
        {"id": vid, "area": "core", "description": text, "verdict": "pass",
         "rationale": "Shown.", "evidence": ["src/app.py: `ok = True`"]}
        for vid, text in worded.items()]}))


def test_what_the_push_waits_on_is_a_decision_with_its_three_courses():
    """The recommendation opens it, with its ground, its price and what it
    does not mend, then why the push waits; then the entry, its restatement's
    words where it has one and its author's Consequence where that gives
    none."""
    def restates(loop):
        close_out_wrap_up.restate_entry(loop.slice_dir, "B1", "wrap-up",
                                        "Two addresses go out", "They are in a test.")
    ask, _ = told(restates, area="sensitive",
                  proposal="Use the documentation range.")
    assert (ask["kind"], labels(ask), ask["recommend"]) == (
        "decision", OPTIONS, "Fix it first")
    assert ask["headline"] == ("Fix before the push, or push with it: Two "
                               "addresses go out")
    assert ask["body"] == (
        "I recommend fixing it before the push: what a push has sent out "
        "cannot be taken back, and the fix is one more phase. A secret or an "
        "address that a commit holds goes out with that commit, whatever a "
        "later phase changes: for one, stop the slice.\n\n"
        "The push waits on it: it is marked due before the push and its area "
        "is sensitive. The wrap-up neither fixed it nor noted why it holds "
        "nothing up.\n\n"
        "They are in a test.\n\n"
        "**Consequence:** a stranger reads where production is\n\n"
        "**Provenance:** read — code-writer\n\n"
        "**Proposal:** Use the documentation range.")


def test_what_a_commit_holds_is_put_with_no_fix_and_the_stop_recommended():
    """A secret: no phase takes it out of the commit under it, so the wrap-up
    marks its note, and `Fix it first` would push it."""
    said = "The first commit holds the secret."
    ask, line = told(unsettles("B1", said), area="sensitive")
    assert (labels(ask), ask["recommend"]) == (
        ["Stop the slice", "Go on"], "Stop the slice")
    assert ask["headline"] == f"Stop the slice, or push with it: {HEADLINE}"
    assert ask["options"][0]["line"] == (
        "The run stays stopped. Take it out of the base branch's unpushed "
        "commits by hand, then start the slice again.")
    assert ask["body"].startswith(
        "I recommend stopping the slice: a commit that is not pushed yet "
        "holds this, the push sends every commit, and no phase takes it out "
        "of one. What a push has sent out cannot be taken back.\n\n"
        "The push waits on it: it is marked due before the push and its area "
        "is sensitive. The wrap-up left it unsettled. It said:\n\n"
        f"> {said}\n\n`src/app.py` holds")
    assert "ix it first" not in json.dumps(ask)
    assert line.endswith("; the wrap-up left it unsettled")


def test_a_phases_own_role_marks_what_its_commit_does_not_take_out():
    """`Fix it first` funded the phase, whose writer found the token in a
    commit under its own. It said so in a plain note, and was asked to fix it
    first again (review of W3's fixes, advisory 8)."""
    said = "Out of the tree in c2. The unpushed commit c1 still holds it."
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = scripted(slice_dir, repo, doc=enters(area="sensitive"))
        assert one(r)[0]["recommend"] == "Fix it first"
        with open(slice_dir / "plan.md", "a") as plan:
            plan.write("\n" + phase_section("2", "Take the token out"))

        def marks(loop):
            assert close_out.main(["note", str(slice_dir), "B1", "--by",
                                   "code-writer P2 r1", "--unsettled", "push",
                                   "--text", said]) == 0
        ask, line = one(resumed(slice_dir, repo, [
            (*V["exec_done"], marks), V["review_signoff"], V["doc_done"]]))
        assert (labels(ask), ask["recommend"]) == (
            ["Stop the slice", "Go on"], "Stop the slice")
        assert f"Code-writer P2 r1 left it unsettled. It said:\n\n> {said}" \
            in ask["body"]
        assert line.endswith("; code-writer P2 r1 left it unsettled")


def test_an_ask_names_no_push_that_nobody_makes():
    """In a project that does not push, and for a repo the plan holds."""
    local = ("This project pushes nothing, so the slice's commits stay local "
             "until somebody pushes them.")
    held_back = ("The plan holds Sibling's push, so the slice's commits there "
                 "stay local until somebody pushes them.")
    mark = unsettles("B1", "P1's commit holds it.")

    def asked(tmp, wrap=None, hold=False, label="../sibling", **kw):
        slice_dir, repo = make_slice(
            tmp, config=None if hold else rc(push=False))
        if hold:
            make_sibling(tmp)
            plan = slice_dir / "plan.md"
            plan.write_text(plan.read_text().replace(
                "## Phases", "## Push holds\n\n- ../Sibling — not before "
                "Friday\n\n## Phases", 1))
        enter(slice_dir, **kw)
        if hold:
            close_out_edits.relabel_entry(slice_dir, "B1", "code-writer", "there",
                                          labels={"repo": label})
        return one(scripted(slice_dir, repo, wrap=wrap))[0]

    for hold, why in ((False, local), (True, held_back)):
        with tempfile.TemporaryDirectory() as tmp:
            ask = asked(tmp, mark, hold, due="push")
            assert ask["headline"] == f"Stop the slice, or go on with it: {HEADLINE}"
            assert ask["recommend"] == "Stop the slice"
            assert ask["body"].startswith(
                "I recommend stopping the slice: a commit that is not pushed "
                f"yet holds this, and no phase takes it out of one. {why} That "
                "push sends every commit, and what it has sent out cannot be "
                "taken back.\n\nIt is owed before a push: it is marked due "
                "before the push. ")
        with tempfile.TemporaryDirectory() as tmp:
            ask = asked(tmp, None, hold, "Sibling", due="push")
            assert ask["headline"] == f"Fix it, or go on with it: {HEADLINE}"
            assert labels(ask) == OPTIONS
            assert ask["body"].startswith(f"I recommend fixing it now. {why} ")
            assert ask["options"][1]["line"] == (
                "The slice goes on with this in its commits as it stands, on "
                "your word.")
            assert "ush goes out" not in json.dumps(ask)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(push=False))
        enter(slice_dir, "action", due="push", check="manual")
        [ask] = put(scripted(slice_dir, repo)).values()
        assert ask["body"].startswith(
            "Do this before the slice goes on: it is marked due before the "
            f"push. {local} The wrap-up did not note it as met.")


def test_an_unsettling_note_counts_while_it_is_the_last_word_on_the_entry():
    note = unsettles("B1", "The first commit holds it.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, due="push")
        assert ran(scripted(slice_dir, repo, tested=True,
                            wrap=also(note, clears("B1")))) == 0
    ask, _ = told(also(clears("B1"), note))
    assert ask["recommend"] == "Stop the slice"
    amended = also(note, lambda loop: close_out_edits.amend_entry(
        loop.slice_dir, "B1", amended_by="wrap-up", note="another file",
        body="An address stands in the working tree alone."))
    ask, _ = told(amended)
    assert (labels(ask), ask["recommend"]) == (OPTIONS, "Fix it first")
    # one about the other step says nothing about this one
    ask, _ = told(unsettles("B1", "V03 falls short.", before="test"),
                  area="sensitive", due="test")
    assert ask["recommend"] == "Fix it first"


def test_a_criterion_the_slice_falls_short_of_is_put_to_go_on():
    """It is worded right: Acceptance fails it, and its finding becomes
    the phase that `Reword it` would do away with."""
    ask, _ = told(unsettles("B1", "No writer locks.", before="test"),
                  due="test")
    assert (labels(ask), ask["recommend"]) == (
        ["Reword it", "Go on", "Stop the slice"], "Go on")
    assert ask["body"].startswith(
        "I recommend going on: the criterion is worded right, and the slice "
        "falls short of it. Acceptance fails it as it is worded, and what "
        "is missing comes back as a phase.\n\nThe wrap-up left it unsettled. "
        "It said:\n\n> No writer locks.\n")


def test_a_criterion_worded_wrong_is_a_decision_that_quotes_it():
    """The text of the criterion is what is ruled on. The wrap-up leaves one
    it finds worded right, and the slice short of, with a note that says so
    (wrap-up.md), so the recommendation yields to that."""
    def run(wrap=None, body="Ruling D2 has it lock."):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            criteria(slice_dir, V03="Two writers\nnever lock.", V04="It logs.")
            enter(slice_dir, headline="V3 contradicts D2", body=body,
                  due="test")
            return one(scripted(slice_dir, repo, wrap=wrap))
    ask, line = run()
    assert (ask["kind"], labels(ask), ask["recommend"]) == (
        "decision", ["Reword it", "Go on", "Stop the slice"], "Reword it")
    assert ask["headline"] == ("Reword a criterion, or check it as it is: V3 "
                               "contradicts D2")
    assert ask["body"].startswith(
        "I recommend rewording it: acceptance checks each criterion as "
        "it is worded, so as it stands, work that is right can fail it.\n\n"
        "The wrap-up neither fixed it nor noted why it holds nothing up.\n\n"
        "The criterion reads:\n\n> **V03.** Two writers never lock.\n\n"
        "Ruling D2 has it lock.\n\n")
    assert ": it says V03 is worded wrong; the wrap-up" in line
    ask, _ = run(writes("V03 is what the plan asks, and the code locks."))
    assert ask["body"].startswith(
        "I recommend rewording it, unless what the wrap-up said of it shows "
        "that the slice falls short of it: acceptance checks")
    assert "> V03 is what the plan asks, and the code locks." in ask["body"]
    # one the entry quotes itself is not said twice
    ask, _ = run(body="It says two writers: \"Two writers never lock.\" and "
                      "V04 is wrong too.")
    assert ask["body"].count("Two writers never lock.") == 1
    assert "The criterion reads:\n\n> **V04.** It logs.\n" in ask["body"]
    ask, line = run(body="V04 is wrong too.")
    assert ("The criteria read:\n\n> **V03.** Two writers never lock.\n>\n"
            "> **V04.** It logs.\n") in ask["body"]
    assert "it says V03 and V04 are worded wrong; " in line


def test_a_precondition_nobody_noted_as_met_is_an_action_with_its_check():
    """Its options too, where it asks for an answer back. It names a
    criterion as what waits for it, never as worded wrong."""
    options = [{"label": "Room", "line": "The one downstairs."},
               {"label": "Garage"}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        criteria(slice_dir, V03="The last track ends.")
        eid = enter(slice_dir, "action", "Put a player at its last track",
                    "V03 is read on it.", due="test", check="env PLAYER",
                    options=options, consequence="V03 cannot be read",
                    proposal="Do it, and say which.")
        ask, line = one(scripted(slice_dir, repo))
    assert {k: ask[k] for k in ("id", "kind", "headline", "check", "options")
            } == {"id": eid, "kind": "action", "check": "env PLAYER",
                  "headline": "Put a player at its last track",
                  "options": options}
    assert ask["body"].startswith(
        "Do this before the slice goes out: its acceptance waits for it. The "
        "wrap-up did not note it as met.\n\n**Not met yet.** The run checks it "
        "again when it resumes:\n\n- `env PLAYER`: PLAYER is not set in this "
        "pod\n\nV03 is read on it.\n\n"
        "**Proposal:** Do it, and say which.\n\n")
    assert line == ("- A1 — Put a player at its last track: it is marked due "
                    "before acceptance; `env PLAYER`: PLAYER is not set in "
                    "this pod; the wrap-up did not note it as met")
    ask, _ = told(kind="action", due="push", wrap=lambda loop:
                  close_out_edits.add_note(loop.slice_dir, "A1", "wrap-up",
                                           "PLAYER is not set."))
    assert ("its push waits for it. The wrap-up did not note it as met. It "
            "said:\n\n> PLAYER is not set.\n") in ask["body"]


def test_an_action_whose_checks_hold_is_struck_and_asks_nothing():
    """By the run loop, as it strikes one owed before the run: where the act
    was done before the hold, and where the operator did it over the stop. One
    check of two that fails leaves it, and the ask names that one."""
    def names(slice_dir):
        return entry(slice_dir, "A1")["strike"]

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        check = f"env OWED_PLAYER; file {repo}:plan-b.md"
        enter(slice_dir, "action", "Set the player", due="test", check=check,
              proposal="Set it.")
        (repo / "plan-b.md").write_text("x")
        ask, _ = one(scripted(slice_dir, repo))
        assert ("\n\n- `env OWED_PLAYER`: OWED_PLAYER is not set in this pod"
                "\n\n") in ask["body"]
        assert "is in" not in ask["body"] and not names(slice_dir)
        os.environ["OWED_PLAYER"] = "x"
        try:
            r = resumed(slice_dir, repo, [V["test_clean"]])
            assert ran(r) == 0
        finally:
            del os.environ["OWED_PLAYER"]
        assert (names(slice_dir)["reason"], names(slice_dir)["by"]) == (
            f"its checks hold: {check}", "the run loop")
        assert len(documents(slice_dir)) == 1
        assert "[hold] A1 struck: its checks hold (" in \
            (slice_dir / "log.txt").read_text()


def test_an_action_due_before_the_push_has_its_checks_run_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, "action", "Put the plan there", due="push",
              check=f"file {repo}:plan-b.md", proposal="Put it.")
        ask, _ = one(scripted(slice_dir, repo))
        assert "**Not met yet.**" in ask["body"]
        (repo / "plan-b.md").write_text("x")
        assert ran(resumed(slice_dir, repo, [V["test_clean"]])) == 0
        assert entry(slice_dir, "A1")["strike"]["by"] == "the run loop"


def test_an_action_the_driver_cannot_check_is_asked_as_it_is():
    for check in ("manual", None):
        ask, _ = told(kind="action", check=check, proposal="Do it.")
        assert "Not met yet" not in ask["body"]


def test_an_entry_owed_on_both_counts_is_one_ask():
    """Before the push and before Acceptance: the push's decision, since
    that is what cannot be taken back, which says that it settles both."""
    ask, line = told(area="sensitive", due="test")
    assert labels(ask) == OPTIONS
    assert ("\n\nAcceptance waits on it too: it is marked due before "
            "acceptance. Your answer settles both.\n\n") in ask["body"]
    assert line.startswith(f"- B1 — {HEADLINE}: its area is sensitive; it is "
                           "marked due before acceptance; the wrap-up ")
    ask, _ = told(kind="action", area="sensitive", due="test")
    assert ask["body"].startswith("Do this before the slice goes out: its "
                                  "push and its acceptance wait for it. ")


def test_a_decisions_own_options_are_in_its_ask():
    """Each a way to settle it, which the answer that settles it may name;
    where a commit holds it, none does."""
    kw = {"kind": "decision", "recommend": "Mask", "options": [
        {"label": "Mask", "line": "It is masked."}, {"label": "Drop"}]}
    for more, answer in (({}, "Fix it first"), ({"due": "test"}, "Reword it")):
        ask, _ = told(**kw, **more)
        assert labels(ask)[0] == answer
        assert (f"**Its own options**, one of which an answer of `{answer}` may "
                "name:\n\n- **Mask** (recommended): It is masked.\n- **Drop**"
                ) in ask["body"]
    ask, _ = told(unsettles("D1", "A commit holds it."), **kw)
    assert "\n\n**Its own options:**\n\n- **Mask**" in ask["body"]


def test_every_ask_renders_as_the_kind_it_was_given():
    """`_append_ask` puts an ask whose fields are refused as a bare question,
    and one whose body is refused not at all, and the document with it: a
    long headline, a heading, a block and a fence left open in a body, a tag
    and quotes, on an entry and in what the wrap-up wrote."""
    bodies = {
        "a heading": "Read this.\n\n# Heading\n## Another\ntext",
        "a block": "It said:\n```decision id=D9\nproposal: no\n```\n# After",
        "an open fence": "It printed:\n~~~\n# not closed <b>",
        "quotes": 'It says "a \\"b\\" c" and <script>.'}
    long = " ".join(["An address of production stands in the tests"] * 12)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        for body in bodies.values():
            enter(slice_dir, headline=long, body=body, due="push",
                  proposal="Take it out.")
            enter(slice_dir, headline=long, body=body, due="test")
            enter(slice_dir, "action", long, body, due="test", check="manual")
        ids = [e["id"] for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]]

        def wrap(loop):
            for eid, body in zip(ids, [*bodies.values()] * 3, strict=True):
                close_out_edits.add_note(slice_dir, eid, "wrap-up", body)
        r = scripted(slice_dir, repo, wrap=wrap)
        asked = put(r)
        assert sorted(asked) == sorted(ids)
        for eid, ask in asked.items():
            action = eid.startswith("A")
            assert ask["kind"] == ("action" if action else "decision"), eid
            assert ("check" if action else "recommend") in ask
            assert ask["headline"].endswith(long)
        [document] = documents(slice_dir)
        blocks = asks_document.read_back(document.read_text())
        assert set(blocks) == set(ids)
        headings = [line for line in document.read_text().splitlines()
                    if line.startswith("## ")]
        assert len(headings) == len(ids)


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
