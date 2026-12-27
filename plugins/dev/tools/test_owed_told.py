"""Tests for owed.py: what the ask says became of the entry before the hold stopped on it, by what
the wrap-up or a phase wrote on it, and by a wrap-up that was left out.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_owed_told.py` or via pytest.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import close_out_wrap_up  # noqa: E402
import owed  # noqa: E402
from testkit_fixes_delivery import labels  # noqa: E402
from testkit_git import sh  # noqa: E402
from testkit_loop import RealGitLoop, V  # noqa: E402
from testkit_owed import (  # noqa: E402
    HEADLINE,
    OPTIONS,
    also,
    clear,
    clears,
    commit,
    commits,
    enter,
    enters,
    entry,
    notes,
    one,
    put,
    ran,
    real,
    scripted,
    told,
    unsettles,
    writes,
)
from testkit_slice import make_slice  # noqa: E402


def test_a_wrap_up_that_did_nothing_with_it_is_said():
    ask, line = told()
    assert ("\n\nThe push waits on it: it is marked due before the push. The "
            "wrap-up neither fixed it nor noted why it holds nothing up.\n\n"
            ) in ask["body"]
    assert line == (
        f"- B1 — {HEADLINE}: it is marked due before the push; the wrap-up "
        "neither fixed it nor noted why it holds nothing up")


def test_a_plain_note_in_place_of_a_clearing_one_is_quoted():
    """The wrap-up says there why it settled nothing (wrap-up.md), so it is
    what the operator rules from. Its marks meet none of the ask's."""
    said = ('The push carries it: "10.1.0.4" is in the first commit.\n\n'
            "# A later commit takes nothing out\n```")
    ask, line = told(writes(said))
    assert (
        "neither fixed it nor noted why it holds nothing up. It said:\n\n"
        '> The push carries it: "10.1.0.4" is in the first commit.\n'
        ">\n> # A later commit takes nothing out\n> ```\n\n`src/app.py` holds"
    ) in ask["body"]
    assert line.endswith("nor noted why it holds nothing up"), \
        "the details quote nothing"
    # its last plain note, and not one of the tool's
    ask, _ = told(also(writes("read once"), writes("read twice")))
    assert "> read twice\n" in ask["body"] and "read once" not in ask["body"]


def test_what_a_phase_wrote_on_it_last_is_quoted_and_the_wrap_up_not_blamed():
    """A fix may stand merged behind it: the phase noted the entry and nobody
    struck it. What the wrap-up wrote before that is out of date, and its mark,
    which carries no place among the notes, is told beside it."""
    said = "\n\nThe last note on it, by code-writer P2 r1, said:\n\n> fixed in c2\n"
    for wrap in (writes("Beyond my bar."), None):
        ask, line = told(wrap, notes("fixed in c2"))
        assert ("It is neither struck nor noted as holding nothing up." + said
                ) in ask["body"]
        assert line.endswith("; it is neither struck nor noted as holding "
                             "nothing up")
        assert "wrap-up" not in ask["body"].split("**Provenance")[0]
    ask, _ = told(notes("PLAYER is set", "A1"), kind="action")
    assert "It is neither struck nor noted as met.\n\n" in ask["body"]
    ask, _ = told(lambda loop: close_out_wrap_up.leave_entry(
        loop.slice_dir, "B1", "wrap-up", "Beyond my bar."),
        notes("fixed in c2"))
    assert ("The wrap-up looked at it and left it as it was. It said:\n\n"
            "> Beyond my bar." + said) in ask["body"]
    # where the wrap-up was left out, the run loop's note is the last on it
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, due="push")
        close_out_edits.add_note(slice_dir, "B1", "code-writer P1 r1", "mine")
        ask, _ = one(scripted(slice_dir, repo, verdict={
            "outcome": "blocked", "summary": "the tree is not mine."}))
        assert "was left out of the landing" in ask["body"]
        assert "The last note on it" not in ask["body"]


def test_a_mark_in_place_of_a_clearing_note_is_said_for_what_it_is():
    """A look that changed nothing is quoted; a card, or an edit it asks a
    word on, is the entry's proposal, so it is not said twice."""
    ask, _ = told(lambda loop: close_out_wrap_up.leave_entry(
        loop.slice_dir, "B1", "wrap-up", "Real, and beyond my bar."))
    assert "It said:\n\n> Real, and beyond my bar.\n" in ask["body"]
    for mark, asked in (("card", "a card"), ("word", "your word on an edit")):
        def wants(loop, mark=mark):
            close_out_wrap_up.restate_entry(loop.slice_dir, "B1", "wrap-up",
                                            "Take the addresses out", "Two of them.")
            close_out_wrap_up.propose_entry(loop.slice_dir, "B1", "wrap-up",
                                            "File it for the next slice.", mark=mark)
        ask, line = told(wants)
        assert ask["headline"] == ("Fix before the push, or push with it: "
                                   "Take the addresses out")
        assert (f"The wrap-up asked for {asked} in place of settling it.\n\n"
                "Two of them.") in ask["body"]
        assert ask["body"].count("File it for the next slice.") == 1
        assert line.endswith(
            f"the wrap-up asked for {asked} in place of settling it")


def test_a_wrap_up_left_out_is_said_with_what_it_had_done():
    """The run loop's note on the entry says both, and where its commit is."""
    blocked = {"outcome": "blocked", "summary": "the tree is not mine."}
    ask, line = told(verdict=blocked)
    assert ("The push waits on it: it is marked due before the push. The "
            "wrap-up left no mark on this entry before it was left out of "
            "the landing: ") in ask["body"]
    assert "; the wrap-up, which was to settle it, was left out of the " \
        "landing: " in line and "the tree is not mine" in line
    assert not line.endswith(".")
    ask, _ = told(verdict=blocked, wrap=lambda loop: close_out_edits.strike_entry(
        loop.slice_dir, "B1", "the addresses are out", by="wrap-up",
        commit="w1"))
    assert "The wrap-up reached this entry and fixed it in `w1`, and was " \
        "left out of the landing: " in ask["body"]
    assert "In its words: the addresses are out" in ask["body"]
    ask, _ = told(unsettles("B1", "A commit holds it."), verdict=blocked)
    assert "reached this entry and left it unsettled for the push, and was " \
        "left out" in ask["body"]
    # what it read of the slice's commits stands without its own
    assert ask["recommend"] == "Stop the slice"
    assert [o["label"] for o in ask["options"]] == ["Stop the slice", "Go on"]
    # an action is not the wrap-up's to settle, but to read
    _, line = told(kind="action", verdict=blocked)
    assert "; the wrap-up, which was to read whether it holds, was left " \
        "out of the landing" in line


BLOCKED = {"outcome": "blocked", "summary": "the lint cannot run."}


def relabels(eid, **labels):
    """A step's effect: the wrap-up corrects the entry's labels."""
    return lambda loop: close_out_edits.relabel_entry(
        loop.slice_dir, eid, "wrap-up", "The value is the live token.",
        labels=labels)


def test_what_has_an_entry_owed_outlives_a_wrap_up_that_is_left_out():
    """The mark did, and what it rests on did not: the token it found went out
    with no question (review of W3's fixes, blocking 5). Its words are about
    the slice's commits, which stand; what else it wrote on the entry goes."""
    held = unsettles("B1", "Unpushed commit c1 holds the live token.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, headline="A long string in a fixture")
        ask, line = one(scripted(slice_dir, repo, verdict=BLOCKED, wrap=also(
            relabels("B1", fix="one-edit"), relabels("B1", area="sensitive"),
            held)))
        assert labels(ask) == ["Stop the slice", "Go on"]
        assert ask["recommend"] == "Stop the slice"
        assert ("relabelled it (fix: design → one-edit), relabelled it (area: "
                "plain → sensitive) and left it unsettled for the push, and "
                "was left out of the landing: ") in ask["body"]
        assert ("The entry is back as it stood before the wrap-up, but for "
                "what has it owed before the slice goes out: that is about the "
                "slice's own commits, which stand.") in ask["body"]
        assert ": its area is sensitive; the wrap-up" in line
        got = entry(slice_dir, "B1")
        assert (got["labels"]["area"], got["labels"]["fix"]) == (
            "sensitive", "design")
        assert [note["relabel"] for note in got["notes"]
                if note.get("relabel")] == [{"area": ["plain", "sensitive"]}]
        event = entry(slice_dir, "E1")
        assert "the run stops on B1 before anything goes out" in \
            event["consequence"]


def test_an_entry_the_left_out_wrap_up_made_stays_while_it_is_owed():
    """Found by it and by nobody else. One it fixed and struck was gone from
    the report, and went out unfixed and unasked: the fix behind the strike did
    not land (review of the driver's fixes, blocking 11). One that is not owed
    goes with the rest of what it wrote."""
    def its_own(loop):
        for name in ("a token", "beyond my bar", "cleared", "struck", "plain"):
            enter(loop.slice_dir, headline=name, by="wrap-up",
                  area="plain" if name == "plain" else "sensitive")
        unsettles("B2", "Unpushed commit c1 holds it.")(loop)
        close_out_edits.add_note(loop.slice_dir, "B3", "wrap-up", "It needs design.")
        clear(loop.slice_dir, "B4")
        close_out_edits.strike_entry(loop.slice_dir, "B5", "the line is gone",
                                     by="wrap-up", commit="abc1234")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, headline="Another, plain entry")
        asked = put(scripted(slice_dir, repo, verdict=BLOCKED, wrap=its_own))
        assert {eid: ask["recommend"] for eid, ask in asked.items()} == {
            "B2": "Stop the slice", "B3": "Fix it first", "B4": "Go on",
            "B5": "Fix it first"}
        assert ("The wrap-up left it unsettled. It said:\n\n> Unpushed commit "
                "c1 holds it.\n") in asked["B2"]["body"]
        for eid, did in (("B4", "cleared it for the push"),
                         ("B5", "fixed it in `abc1234`")):
            assert (f"The wrap-up entered this entry and {did}, and was left "
                    "out of the landing: ") in asked[eid]["body"]
        assert "the entry stands without that.\n\nIn its words: the line is " \
            "gone" in asked["B5"]["body"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [(e["id"], e["strike"]) for e in store["entries"]] == [
            (eid, None) for eid in ("B1", "B2", "B3", "B4", "B5", "E1")]


def test_what_a_left_out_wrap_up_found_sensitive_and_fixed_is_asked():
    """It labelled an entry so, then struck it over its fix, or cleared it for
    that. The label went back with the strike, and the defect went out
    (blocking 11)."""
    def fixes(loop):
        commit(loop.repo_root, "src/other.py", "other = 'fixed'\n")
        relabels("B1", area="sensitive")(loop)

    def strikes(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "it is not printed now",
                                     by="wrap-up", commit="abc1234")

    def says_so(loop):
        sha = sh(loop.repo_root, "rev-parse", "--short=12", "HEAD")
        clear(loop.slice_dir, "B1", f"The push does not carry it: {sha}.")

    def not_its_own(loop):
        clear(loop.slice_dir, "B1", "The token is made up.")

    for settles, recommends in ((strikes, "Fix it first"),
                                (says_so, "Fix it first"),
                                (not_its_own, "Go on")):
        with real() as (slice_dir, repo):
            close_out_edits.relabel_entry(slice_dir, "B1", "code-reviewer R1",
                                          "It says nothing.", labels={"area": "plain"})
            for args in (("add", "-A"), ("commit", "-qm", "the report")):
                sh(slice_dir.parent.parent, *args)
            ask, _ = one(scripted(slice_dir, repo, cls=RealGitLoop,
                                  wrap=also(fixes, settles), verdict=BLOCKED))
            assert ask["recommend"] == recommends, settles.__name__
            got = entry(slice_dir, "B1")
            assert not got["strike"] and got["labels"]["area"] == "sensitive"


def test_a_mark_outlives_a_stop_before_the_wrap_up_is_left_out():
    """It found the secret, was stopped, started over, and was left out before
    it read anything (advisory 11). The same for what it had struck."""
    def strikes(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up")

    for settles, recommends in (
            (unsettles("B1", "Commit c1 holds it."), "Stop the slice"),
            (strikes, "Fix it first")):
        with real() as (slice_dir, repo):
            close_out_edits.relabel_entry(slice_dir, "B1", "code-reviewer R1",
                                          "It says nothing.", labels={"area": "plain"})
            for args in (("add", "-A"), ("commit", "-qm", "the report")):
                sh(slice_dir.parent.parent, *args)

            def stopped(loop):
                raise KeyboardInterrupt

            r = scripted(slice_dir, repo, cls=RealGitLoop, wrap=also(
                relabels("B1", area="sensitive"), settles, stopped))
            assert ran(r) == 130
            r = RealGitLoop(slice_dir, [V["doc_done"]], repo_root=repo,
                            resume=True, wrap_ups=[(BLOCKED,)])
            ask, _ = one(r)
            assert ask["recommend"] == recommends


def test_what_a_left_out_wrap_up_had_cleared_is_put_to_go_on():
    """It was put with `Fix it first` over the wrap-up's own words that it is
    on origin. Where those may rest on a commit of its own, which did not land,
    or on code that changed since, the fix is recommended as ever."""
    said = "On origin since May."
    fixed = commits("src/app.py", "app = 'without them'\n")
    for wrap, doc, recommends in (
            (clears("B1", said), None, "Go on"),
            (also(fixed, clears("B1", said)), None, "Fix it first"),
            (clears("B1", said), fixed, "Fix it first"),
            (also(clears("B1", said), lambda loop: close_out_edits.amend_entry(
                loop.slice_dir, "B1", amended_by="wrap-up", note="three",
                body="Three of them.")), None, "Fix it first")):
        with real() as (slice_dir, repo):
            ask, _ = one(scripted(slice_dir, repo, cls=RealGitLoop,
                                  wrap=wrap, doc=doc, verdict=BLOCKED))
            assert (labels(ask), ask["recommend"]) == (OPTIONS, recommends)
            assert ask["body"].startswith(
                "I recommend going on: the wrap-up read this and found that "
                "the push does not carry it. That is about the slice's "
                "commits, which stand, though the wrap-up's own were left out."
                if recommends == "Go on" else "I recommend fixing it now. "), (
                ask["body"])
            assert f"In its words: {said}" in ask["body"]
    # a criterion whose wording it found right
    ask, _ = told(clears("B1", "Ruling D2 has it so.", before="test"),
                  verdict=BLOCKED, due="test")
    assert ask["recommend"] == "Go on"
    assert ask["body"].startswith(
        "I recommend going on: the wrap-up read the criterion and found its "
        "wording right.")
    # one it cleared for the push alone is still owed before Acceptance
    ask, _ = told(clears("B1", said), verdict=BLOCKED, area="sensitive",
                  due="test")
    assert ask["recommend"] == "Fix it first"


def test_the_left_out_event_names_only_what_the_hold_stops_on():
    """An action whose check holds is struck there, and one whose check does
    not is asked."""
    os.environ["OWED_PLAYER"] = "x"
    try:
        for check, holds in (("env OWED_PLAYER", True),
                             ("env OWED_PLAYER; env NOT_SET", False)):
            with tempfile.TemporaryDirectory() as tmp:
                slice_dir, repo = make_slice(tmp)
                enter(slice_dir, "action", "Set the player", due="test",
                      check=check, proposal="Set it.")
                r = scripted(slice_dir, repo, verdict=BLOCKED, tested=holds)
                assert ran(r) == (0 if holds else 4)
                said = entry(slice_dir, "E1")["consequence"]
                assert ("the run stops on A1" in said) is not holds, said
                assert said.startswith("none in this run") is holds
    finally:
        del os.environ["OWED_PLAYER"]


def test_a_left_out_wrap_ups_reason_makes_a_sentence_however_it_is_written():
    """Where no note of the run loop's says it: none written, a full stop at
    its end, a line break in it. A wrap-up left out before it could read its
    list was to settle whatever the report held then."""
    for reason, said in (
            (None, "was left out of the landing."),
            (" . ", "was left out of the landing."),
            ("it timed out.", "was left out of the landing: it timed out."),
            ("git failed:\n fatal", "was left out of the landing: git failed: "
                                    "fatal.")):
        for record in ({"entries": ["B1"], "store": "s"},
                       {"entries": [], "store": None}):
            with tempfile.TemporaryDirectory() as tmp:
                slice_dir, repo = make_slice(tmp)
                enter(slice_dir, due="push")
                r = scripted(slice_dir, repo)
                r.state["wrap_up"] = {"outcome": "left_out", "reason": reason,
                                      **record}
                ask = owed._ask(r, entry(slice_dir, "B1"), {"push": [
                    "due before the push"]})
                assert ("The wrap-up, which was to settle it, "
                        f"{said}\n\n") in ask["body"], reason


def test_an_entry_that_came_after_the_wrap_up_is_said_to():
    """The doc-writer's, whether the wrap-up had work or none; and one the
    wrap-up entered itself, after its list was made."""
    late = ("came up after the wrap-up's work list was made, so nobody has "
            "settled it")
    for before in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            if before:
                enter(slice_dir, headline="Another", due="close")
            r = scripted(slice_dir, repo, doc=enters(due="push"))
            ask, line = one(r)
            assert bool(r.wrap_up_sessions) is before
            assert f"It {late}." in ask["body"] and line.endswith(late)
            # the record the document carries has it, though nothing rendered
            # the report since
            assert HEADLINE in (slice_dir / "close-out-record.md").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, headline="Another", due="close")
        ask, _ = one(scripted(slice_dir, repo, wrap=enters(due="push")))
        assert late in ask["body"]
    # which it settles as it enters it, one way or the other
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, headline="Another", due="close")
        assert ran(scripted(slice_dir, repo, tested=True, wrap=also(
            enters(due="push"), clears("B2")))) == 0
    ask, _ = told(plant=False, doc=also(
        enters(due="push"), unsettles("B1", "A commit holds it.")))
    assert "The wrap-up left it unsettled. It said:" in ask["body"]
    ask, _ = told(plant=False, doc=enters(kind="action", due="push"))
    assert ("It came up after the wrap-up's work list was made, so nobody has "
            "read whether it holds.") in ask["body"]


def test_an_amendment_after_a_clearing_note_ends_it():
    def amends(eid):
        return lambda loop: close_out_edits.amend_entry(
            loop.slice_dir, eid, amended_by="doc-writer",
            note="there are three", body="Three addresses.")
    ask, line = told(clears("B1"), amends("B1"))
    assert ("It was noted as holding nothing up, but amended after that. The "
            "note said:\n\n> On origin since May.\n\nThree addresses."
            ) in ask["body"]
    assert line.endswith(
        "; it was noted as holding nothing up, but amended after that")
    # the operator's answer is said once too
    ask, _ = told(clears("B1", "'push it'", by="run-slice"), amends("B1"))
    assert ask["body"].count("> 'push it'") == 1
    ask, _ = told(clears("A1"), amends("A1"), kind="action",
                  proposal="Set them.")
    assert "It was noted as met, but amended after that. The note said:" \
        in ask["body"]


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
