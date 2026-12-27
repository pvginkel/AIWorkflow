"""Tests for owed — the driver's hold on the close-out entries a slice owes
before its push or its Acceptance, over the scripted loop of
testkit_loop.py: no session and no suite runs. What an ask says became of its
entry, the asks themselves, and a clearing note held against what the code did
since have a suite each, test_owed_*.py.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_owed.py` or via pytest.
"""

import ast
import json
import os
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out_edits  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, roles  # noqa: E402
from testkit_owed import (  # noqa: E402
    CODE,
    HEADLINE,
    WRAP_DONE,
    also,
    clear,
    clears,
    documents,
    enter,
    enters,
    entry,
    notes,
    one,
    put,
    ran,
    resumed,
    scripted,
    stop,
)
from testkit_slice import (  # noqa: E402
    append_phase,
    green_sweep,
    make_slice,
    merged_state,
    phase_section,
    rc,
)

# -- what holds, and what does not ---------------------------------------------

def test_an_entry_owed_before_the_push_stops_the_run_before_anything_goes_out():
    """One due before it and one in a sensitive area alike, where the
    acceptance session pushes under a lease and where the driver itself
    does."""
    for config in (rc(devlock=True), rc(test=False)):
        for kw in ({"due": "push"}, {"area": "sensitive"}):
            with tempfile.TemporaryDirectory() as tmp:
                slice_dir, repo = make_slice(tmp, config=config)
                (slice_dir.parent.parent / "scripts").mkdir()
                eid = enter(slice_dir, **kw)
                r = scripted(slice_dir, repo)
                bail = stop(r)
                assert roles(r) == ["code-writer", "code-reviewer",
                                    "doc-writer"]
                assert not [c for _, c in r.fake_git.calls if "push" in c]
                log = (slice_dir / "log.txt").read_text()
                assert "devlock ACQUIRED" not in log
                assert f"[hold] nothing goes out yet: {eid} owed" in log
                assert bail["attach"] == ["close-out-record.md"]
                assert (slice_dir / "close-out-record.md").exists()


def test_a_struck_entry_and_a_cleared_one_hold_nothing():
    """Nor does a severe one that is neither due nor in a sensitive area."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        due = enter(slice_dir, due="push")
        area = enter(slice_dir, area="sensitive")
        wording = enter(slice_dir, due="test")
        enter(slice_dir, severity="major")
        r = scripted(slice_dir, repo, tested=True, wrap=also(
            lambda loop: close_out_edits.strike_entry(
                slice_dir, due, "fixed", by="wrap-up", commit="w1"),
            clears(area), clears(wording, before="test")))
        assert ran(r) == 0
        assert roles(r)[-1] == "test-agent"
        assert not (slice_dir / "asks").exists()


def test_a_note_clears_the_step_it_names_and_no_other():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        eid = enter(slice_dir, area="sensitive", due="test")
        ask, line = one(scripted(slice_dir, repo, wrap=clears(eid)))
        assert ask["headline"].startswith("Reword a criterion")
        assert "it is marked due before acceptance; " in line
        assert "sensitive" not in line


def test_what_is_owed_before_the_push_is_asked_first():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        action = enter(slice_dir, "action", due="test", check="manual")
        first = enter(slice_dir, due="test")
        second = enter(slice_dir, due="push")
        r = scripted(slice_dir, repo)
        assert list(put(r)) == [second, action, first]
        document = documents(slice_dir)[0].read_text()
        assert 'title: "Slice 074: what it owes before its push"' in document
        assert "summary: Slice 074's run waits on 3 asks" in document
        assert "3 close-out entries are owed before the slice goes out" in \
            (slice_dir / "bailout.json").read_text()


def test_every_push_is_held_and_the_record_goes_with_the_question():
    """A finding of Acceptance became a phase, and an entry with it. No
    step rendered the report until then: the wrap-up had nothing to do, and
    the project writes no docs."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(doc=False))
        r = ScriptedLoop(slice_dir, [
            *CODE, ("test-agent", {"outcome": "findings", "summary": "one"},
                    also(append_phase("2", "The finding"),
                         enters(due="push"))), *CODE], repo_root=repo)
        bail = stop(r)
        assert roles(r) == ["code-writer", "code-reviewer", "test-agent",
                            "code-writer", "code-reviewer"]
        assert bail["attach"] == ["close-out-record.md"]
        assert HEADLINE in (slice_dir / "close-out-record.md").read_text()


# -- the resume -----------------------------------------------------------------

def test_what_was_written_while_it_stood_stopped_lets_it_go_on():
    """A clearing note, or a strike. The run goes into Acceptance, with
    nothing dispatched before it and no document asked again."""
    for answer in (
            lambda slice_dir: clear(slice_dir, "B1", "the operator: 'go'",
                                    by="run-slice"),
            lambda slice_dir: close_out_edits.strike_entry(
                slice_dir, "B1", "done", by="run-slice")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            enter(slice_dir, due="push")
            stop(scripted(slice_dir, repo))
            answer(slice_dir)
            r = resumed(slice_dir, repo, [V["test_clean"]])
            assert ran(r) == 0
            assert roles(r) == ["test-agent"] and not r.wrap_up_sessions
            assert len(documents(slice_dir)) == 1


def test_an_entry_left_as_it_was_is_asked_again():
    """A plain note settles nothing, whoever writes it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, due="push")
        stop(scripted(slice_dir, repo))
        close_out_edits.add_note(slice_dir, "B1", "run-slice", "he said go on")
        r = resumed(slice_dir, repo, [])
        assert list(put(r)) == ["B1"]
        assert len(documents(slice_dir)) == 2


def test_a_phase_added_as_the_answer_runs_before_the_hold():
    """Then the docs again. The phase's writer strikes the entry; left live,
    it is asked again, and nothing went out meanwhile."""
    def strikes(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed in P2",
                                     by="code-writer", commit="c2")
    for effect in (strikes, None):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            enter(slice_dir, due="push")
            stop(scripted(slice_dir, repo))
            with open(slice_dir / "plan.md", "a") as plan:
                plan.write("\n" + phase_section("2", "Take them out"))
            r = resumed(slice_dir, repo, [
                (*V["exec_done"], *([effect] if effect else [])),
                V["review_signoff"], V["doc_done"],
                *([V["test_clean"]] if effect else [])])
            if effect:
                assert ran(r) == 0
            else:
                assert list(put(r)) == ["B1"]
            assert roles(r) == ["code-writer", "code-reviewer", "doc-writer",
                                *(["test-agent"] if effect else [])]


def test_a_second_ask_names_the_phase_that_merged_since_the_first():
    """Its writer and its reviewer wrote nothing on the entry, and the ask
    read as the first one did. One that wrote is quoted instead."""
    for wrote in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            enter(slice_dir, due="push")
            ask, line = one(scripted(slice_dir, repo))
            assert "merged since" not in ask["body"] + line
            with open(slice_dir / "plan.md", "a") as plan:
                plan.write("\n" + phase_section("2", "Take them out"))
            ask, line = one(resumed(slice_dir, repo, [
                (*V["exec_done"], *([notes("one is left")] if wrote else [])),
                V["review_signoff"], V["doc_done"]]))
            assert ("\n\nP2 has merged since this was asked, and neither the "
                    "writer nor the reviewer struck it or wrote on it: nobody "
                    "has said whether it is fixed.\n\n" in ask["body"]
                    ) is not wrote
            assert line.endswith("; P2 has merged since it was asked, and "
                                 "nobody struck it") is not wrote
            assert ("> one is left" in ask["body"]) is wrote


def test_an_entry_a_reviewer_put_back_is_owed_again():
    """The strike of a phase after the wrap-up let it out, whatever the commit
    it named had done: nobody read it (review of W3's fixes, advisory 10)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, due="push")
        one(scripted(slice_dir, repo))
        with open(slice_dir / "plan.md", "a") as plan:
            plan.write("\n" + phase_section("2", "Take them out"))
        ask, line = one(resumed(slice_dir, repo, [
            (*V["exec_done"], lambda loop: close_out_edits.strike_entry(
                slice_dir, "B1", "fixed", by="code-writer P2 r1",
                commit="c2")),
            (*V["review_signoff"], lambda loop: close_out_edits.unstrike_entry(
                slice_dir, "B1", "code-reviewer R2",
                "c2 changes another file.")), V["doc_done"]]))
        assert ("It was struck, and code-reviewer R2 put it back. The note "
                "said:\n\n> strike taken off: c2 changes another file — was: "
                "fixed (c2); struck by code-writer P2 r1\n") in ask["body"]
        assert line.endswith("; it was struck, and code-reviewer R2 put it back")


def test_a_phase_after_the_wrap_up_is_told_that_its_own_roles_strike():
    """The writer and the reviewer of a phase that ran before it are not: what
    those resolve is the wrap-up's to strike."""
    said = ("The slice's wrap-up is over: an entry a phase resolves is struck "
            "by that phase's own")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            *CODE, V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one"},
             append_phase("2", "The finding")), *CODE, *TAIL],
            repo_root=repo)
        assert ran(r) == 0
        told_so = [(role, said in prompt) for role, prompt in r.prompts
                   if role.startswith("code-")]
        assert told_so == [("code-writer", False), ("code-reviewer", False),
                           ("code-writer", True), ("code-reviewer", True)]


def interrupted(slice_dir, repo, session):
    """A run whose driver died in Acceptance, with an entry owed."""
    enter(slice_dir, due="push")
    (slice_dir / "state.json").write_text(json.dumps(merged_state(
        repo, "acceptance", test_rounds=1, **green_sweep(repo), in_flight={
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(slice_dir / "test_phase_result_r1.json"),
            "session": session, "started_at": "t"})))
    with open(slice_dir / "plan.md", "r+") as plan:
        text = plan.read().replace("First phase", "First phase ✅ DONE "
                                   "2026-07-30")
        plan.seek(0)
        plan.write(text)


def test_an_interrupted_test_session_is_finished_and_what_follows_it_held():
    """It was held before it started, and is not again. A phase the stop
    added merges after its round, so what that phase enters is held. A session
    that never got an id is dispatched afresh, and so held first."""
    for session, added in (("sess-crashed", False), ("sess-crashed", True),
                           (None, False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            interrupted(slice_dir, repo, session)
            if added:
                with open(slice_dir / "plan.md", "a") as plan:
                    plan.write("\n" + phase_section("2", "Another thing"))
            r = resumed(slice_dir, repo, [
                *([V["test_clean"]] if session else []),
                *([(*V["exec_done"], enters(due="push")),
                   V["review_signoff"], V["doc_done"]] if added else [])])
            if session and not added:
                assert ran(r) == 0
            else:
                assert list(put(r)) == ["B1", *(["B2"] if added else [])]
            assert not r.script
            assert roles(r) == [
                *(["test-agent"] if session else []),
                *(["code-writer", "code-reviewer", "doc-writer"]
                  if added else [])]
            if session:
                assert r.spawned[0][-1] == session, "reattached"


def test_a_report_that_cannot_be_read_stops_the_run():
    """Nobody could say what it owes."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, due="push")
        r = scripted(slice_dir, repo, doc=lambda loop: (
            slice_dir / "close-out.json").write_text("{"))
        assert ran(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"]) == ("protocol_failure",
                                                      False)
        assert bail["details"].startswith(
            "the close-out report cannot be read for what the slice owes "
            "before its push (")
        assert roles(r)[-1] == "doc-writer"


# -- Acceptance over -------------------------------------------------------------

def test_a_precondition_noted_as_met_is_struck_once_the_test_phase_ran_on_it():
    """Not one nobody noted, which only the acceptance session itself leaves,
    after the hold; not a criterion's entry; and not before Acceptance is
    clean."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        met = enter(slice_dir, "action", "Put a player there", due="test")
        wording = enter(slice_dir, due="test")
        seen = []
        r = ScriptedLoop(
            slice_dir, [*CODE, V["doc_done"], (*V["test_clean"], also(
                lambda loop: seen.append(entry(slice_dir, met)["strike"]),
                enters(kind="action", headline="Another", due="test")))],
            repo_root=repo, wrap_ups=[(WRAP_DONE, also(
                clears(met, "It stands\nat its last track.", "test"),
                clears(wording, "The plan asks for that.", "test")))])
        assert ran(r) == 0
        assert seen == [None]
        strike = entry(slice_dir, met)["strike"]
        assert (strike["reason"], strike["by"]) == (
            "acceptance ran on it: It stands at its last track",
            "the run loop")
        assert not entry(slice_dir, wording)["strike"]
        assert not entry(slice_dir, "A2")["strike"]
        assert "[hold] A1 struck: it was met" in \
            (slice_dir / "log.txt").read_text()


def test_an_action_the_operator_went_on_without_stays_open():
    """Nobody did it, so it comes back to them in the close-out."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, "action", "Put a player there", due="test")
        stop(scripted(slice_dir, repo))
        clear(slice_dir, "A1", "the operator: 'not today, go on without it'",
              "test", by="run-slice")
        assert ran(resumed(slice_dir, repo, [V["test_clean"]])) == 0
        assert not entry(slice_dir, "A1")["strike"]


def test_a_precondition_is_struck_in_a_project_that_runs_no_test_phase():
    """Its criteria are ruled all the same, by a session with no procedure."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False))
        met = enter(slice_dir, "action", "Put a player there", due="test")
        r = ScriptedLoop(
            slice_dir, [*CODE, V["doc_done"], V["test_clean"]],
            repo_root=repo,
            wrap_ups=[(WRAP_DONE, clears(met, "It is.", "test"))])
        assert ran(r) == 0
        assert entry(slice_dir, met)["strike"]["reason"] == \
            "acceptance ran on it: It is"


def test_a_later_test_round_reads_what_was_met_again():
    """The round before may have used it up (review of W3): the dispatch says
    of each how it was met and what its check shows now. Not of one the
    operator went on without, or one no acceptance round waits for."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        noted = enter(slice_dir, "action", "Put a player there", due="test")
        checked = enter(slice_dir, "action", "Set the player", due="test",
                        check="env PLAYER")
        enter(slice_dir, "action", "Skip this one", due="test")
        double = enter(slice_dir, "action", "Put the player there",
                       due="test")
        close_out_edits.strike_entry(slice_dir, double, "a duplicate of A1",
                                     by="wrap-up")
        later = enter(slice_dir, "action", "Promote it")
        close_out_edits.strike_entry(slice_dir, later, "done", by="run-slice")
        clear(slice_dir, "A3", "the operator: 'go on without it'", "test",
              by="run-slice")
        finds = ("test-agent", {"outcome": "findings", "summary": "off"}, also(
            append_phase("2", "Mend it"),
            lambda loop: os.environ.pop("PLAYER")))
        r = ScriptedLoop(
            slice_dir, [*CODE, V["doc_done"], finds,
                        *CODE, V["doc_done"], V["test_clean"]],
            repo_root=repo, wrap_ups=[(WRAP_DONE, clears(
                noted, "It stands at its\nlast track.", "test"))])
        os.environ["PLAYER"] = "garage"
        try:
            assert ran(r) == 0 and not r.script
        finally:
            os.environ.pop("PLAYER", None)
        first, second = (p for role, p in r.prompts if role == "test-agent")
        assert "An earlier test round" not in first
        rows = [line for line in second.splitlines()
                if line.startswith(("  - A", "- An earlier"))]
        assert rows == [
            "- An earlier test round of this slice ran on what the operator "
            "had set up for",
            f"  - {noted} — Put a player there. Met, by the report: It stands "
            "at its last track.",
            f"  - {checked} — Set the player. Met, by the report: its checks "
            "hold: env PLAYER. Its check: `env PLAYER` does NOT hold now: "
            "PLAYER is not set in this pod.",
            f"  - {double} — Put the player there. Struck from the report by "
            "the wrap-up: a duplicate of A1."] and later not in "".join(rows)


def test_the_module_reaches_the_driver_through_the_loop_alone():
    """run_loop runs as `__main__`: a module that imports it raises errors its
    own copy of the driver does not catch (loop_errors.py)."""
    tree = ast.parse((TOOLS / "owed.py").read_text())
    imported = {name for n in ast.walk(tree)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module] if isinstance(n, ast.ImportFrom)
                             else [])}
    assert imported == {"pathlib", "asks_checks", "close_out_document", "close_out_edits",
                        "close_out_entry", "close_out_labels", "close_out_slices",
                        "close_out_store", "close_out_text", "close_out_worklist", "let_out",
                        "loop_errors", "slice_commits", "tail_prompts"}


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
