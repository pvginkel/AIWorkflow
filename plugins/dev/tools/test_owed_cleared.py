"""Tests for owed.py: how long a clearing note holds, against the code as it moved on, against a
test-fixer's commits and against the operator's own answer. The repositories are real ones.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_owed_cleared.py` or via pytest.
"""

import contextlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import owed  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_git import sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, V  # noqa: E402
from testkit_owed import (  # noqa: E402
    CODE,
    WRAP_DONE,
    also,
    clear,
    clears,
    commit,
    commits,
    documents,
    enter,
    entry,
    one,
    put,
    ran,
    real,
    scripted,
    stop,
    writes,
)
from testkit_slice import append_phase, load_state, make_slice, phase_section  # noqa: E402


def at_hold(slice_dir, repo, **state):
    """A loop over real git that stands where the wrap-up is over."""
    loop = RealGitLoop(slice_dir, [], repo_root=repo)
    loop.state.update({"bases": {str(repo): "main"}, "phases": {},
                       "wrap_up": {"outcome": "landed", "store": "s",
                                   "entries": ["B1"]}, **state})
    return loop


def held(loop):
    """The entries `owed.hold` stops on, none where it passes."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            owed.hold(loop)
    except owed.Bailout as bail:
        assert bail.reason == "owed_hold", bail.details
        return [ask["id"] for ask in bail.asks]
    return []


# -- the code moved under a clearing note --------------------------------------

def test_a_change_to_a_file_the_entry_names_ends_its_clearing_note():
    """By the docs that follow the wrap-up; a change to another file ends
    nothing. The wrap-up's own commits, to that very file, end none of its
    notes: they are in what it cleared."""
    for path, ends in (("src/app.py", True), ("src/other.py", False)):
        with real() as (slice_dir, repo):
            r = scripted(
                slice_dir, repo, cls=RealGitLoop, tested=not ends,
                wrap=also(commits("src/app.py", "app = 'the wrap-up'\n"),
                          clears("B1", "`src/app.py` holds none any more.")),
                doc=commits(path))
            if not ends:
                assert ran(r) == 0
                continue
            ask, line = one(r)
            assert ("It was noted as holding nothing up, but a file it names "
                    "has changed since: `repo/src/app.py`. The note said:\n\n"
                    "> `src/app.py` holds none any more.\n\n") in ask["body"]
            assert line.endswith("changed since: `repo/src/app.py`")


def test_only_the_operators_word_stands_over_a_later_change():
    """Any role can clear an entry, and its note was read as the operator's:
    no change to the code ended it (review of W3's fixes, advisory 9)."""
    for who, stands in (("run-slice", True), ("the operator", True),
                        ("code-writer P2 r1", False),
                        ("test-agent test r1", False), ("doc-writer", False)):
        with real() as (slice_dir, repo):
            clear(slice_dir, "B1", "Fixed by my commit c2.", by=who)
            r = at_hold(slice_dir, repo)
            assert held(r) == []
            commit(repo, "src/app.py", "app = 2\n")
            assert held(r) == ([] if stands else ["B1"]), who


def test_a_precondition_noted_as_met_is_ended_by_no_changed_file():
    """What the operator set up is in no file of the slice's, so the docs that
    touch one its text names say nothing about it. An amendment does."""
    with real() as (slice_dir, repo):
        met = enter(slice_dir, "action", "Set it", due="test", check="manual",
                    body="Set it as `src/app.py` says.", proposal="Set it.")
        clear(slice_dir, met, "It stands there.", "test")
        clear(slice_dir, "B1", by="run-slice")
        r = at_hold(slice_dir, repo)
        assert held(r) == []
        commit(repo, "src/app.py", "app = 2\n")
        assert held(r) == []
        close_out_edits.amend_entry(slice_dir, met, amended_by="code-writer P2",
                                    note="another one", body="Set two.")
        assert held(r) == [met]


# -- a test-fixer's commit ------------------------------------------------------

def rounds(repo, *paths):
    """A test-fixer's round on `repo`: a commit per path. (Its commits as a
    verdict reports them, the commit the round began on.)"""
    start = sh(repo, "rev-parse", "main")
    made = []
    for path in paths:
        commit(repo, path, f"fixed = {len(made)}\n")
        made.append({"repo": str(repo), "sha": sh(repo, "rev-parse", "main")})
    return made, start


def test_a_test_fixers_commit_ends_no_clearing_note_and_is_noted_on_the_entry():
    """It mends the very test the entry names, and is gated green: the hold
    read again behind it asked whether to fix that first (review of W3's
    fixes, blocking 7). The next change by anyone else ends the note as ever."""
    for reports in (True, False):
        with real() as (slice_dir, repo):
            enter(slice_dir, area="sensitive", headline="Another",
                  body="In `src/other.py`.")
            for eid in ("B1", "B2"):
                clear(slice_dir, eid)
            r = at_hold(slice_dir, repo)
            assert held(r) == []
            made, start = rounds(repo, "src/app.py", "src/app.py")
            owed.fixed(r, made[::-1] if reports else None, repo, start)
            # a kill before the round was on record has it noted once
            owed.fixed(r, made, repo, start)
            assert held(r) == []
            said = [note["text"] for note in entry(slice_dir, "B1")["notes"][1:]]
            assert [note["by"] for note in entry(slice_dir, "B1")["notes"][1:]
                    ] == ["the run loop"] * 2
            for [text], at in zip(said, made, strict=True):
                assert text.startswith(
                    f"The test-fixer's commit `{at['sha'][:12]}` changed "
                    "`repo/src/app.py`, which this entry names.")
            assert len(entry(slice_dir, "B2")["notes"]) == 1
            commit(repo, "src/app.py", "app = 'a phase'\n")
            assert held(r) == ["B1"]


def test_a_note_that_another_change_had_ended_a_fixer_does_not_bring_back():
    with real() as (slice_dir, repo):
        clear(slice_dir, "B1")
        r = at_hold(slice_dir, repo)
        assert held(r) == []
        commit(repo, "src/app.py", "app = 'a phase'\n")
        phases = {"repo": str(repo), "sha": sh(repo, "rev-parse", "main")}
        made, start = rounds(repo, "src/app.py")
        owed.fixed(r, made, repo, start)
        assert held(r) == ["B1"]
        # nor where its verdict lists that change beside its own
        owed.fixed(r, [phases, *made], repo, start)
        assert held(r) == ["B1"]
        assert len(entry(slice_dir, "B1")["notes"]) == 1
    # one made by hand while the round ran, which its verdict does not list
    with real() as (slice_dir, repo):
        clear(slice_dir, "B1")
        r = at_hold(slice_dir, repo)
        assert held(r) == []
        made, start = rounds(repo, "src/other.py")
        commit(repo, "src/app.py", "app = 'by hand'\n")
        owed.fixed(r, made, repo, start)
        assert held(r) == ["B1"]


def test_a_test_fixer_behind_a_phases_gate_ends_no_clearing_note_either():
    """The phase of a finding wrote another file, its gate went red on the test
    the entry names, and the run stopped over what had just been mended
    (blocking 12). A change of the writer's to that file ends the note as
    ever."""
    for writes_to, code in (("src/other.py", 0), ("src/app.py", 4)):
        with real() as (slice_dir, repo):
            r = RealGitLoop(
                slice_dir, [
                    *CODE, V["doc_done"],
                    ("test-agent", {"outcome": "findings", "summary": "one"},
                     append_phase("2", "The finding")),
                    (*V["exec_done"], commits(writes_to, "written = 1\n")),
                    ("test-fixer", {"outcome": "clean", "summary": "mended"},
                     commits("src/app.py", "app = 'mended'\n")),
                    V["review_signoff"], *TAIL],
                repo_root=repo, wrap_ups=[(WRAP_DONE, clears("B1"))],
                gates=[True, False, True])
            assert ran(r) == code, writes_to
            said = [note["text"][0] for note in entry(slice_dir, "B1")["notes"]
                    if note["by"] == "the run loop"]
            assert len(said) == (code == 0)


def test_a_mended_test_is_known_again_once_its_phase_was_rebased():
    """The phase lands on a base that moved, and its commits are others then.
    One that is not merged yet ends nothing and settles nothing."""
    with real() as (slice_dir, repo):
        clear(slice_dir, "B1")
        r = at_hold(slice_dir, repo)
        assert held(r) == []
        sh(repo, "checkout", "-qb", "phase/2")
        rounds(repo, "src/app.py")
        mended = sh(repo, "rev-parse", "phase/2")
        sh(repo, "checkout", "-q", "main")
        commit(repo, "src/other.py", "other = 'meanwhile'\n")
        base = sh(repo, "rev-parse", "main")
        sh(repo, "checkout", "-q", "phase/2")
        sh(repo, "rebase", "-q", "main")
        sh(repo, "checkout", "-q", "main")
        phase = r.state["phases"]["2"] = {"status": "review",
                                          "mended": [mended]}
        assert held(r) == []
        sh(repo, "merge", "-q", "--ff-only", "phase/2")
        assert held(r) == ["B1"]
        phase.update(status="merged", landed={
            "root": str(repo), "base": base,
            "head": sh(repo, "rev-parse", "main")})
        # and a round on the base behind it, before the hold is read again
        commit(repo, "src/app.py", "app = 'mended again'\n")
        again = sh(repo, "rev-parse", "main")
        owed.fixed(r, None, repo, phase["landed"]["head"])
        assert held(r) == [] == held(r)
        for note, sha in zip(entry(slice_dir, "B1")["notes"][1:],
                             (phase["landed"]["head"], again), strict=True):
            assert sha[:12] in note["text"][0]


# -- and what else is held against it --------------------------------------------

def test_the_stamp_is_taken_once_the_wrap_up_landed():
    """`owed_cleared`: per entry and per step it was cleared for, the note's
    place among the entry's notes and where each code repo's base stood."""
    with real() as (slice_dir, repo):
        enter(slice_dir, due="push", headline="One the wrap-up strikes")
        r = scripted(slice_dir, repo, cls=RealGitLoop, tested=True,
                     wrap=also(
                         writes("read first"), commits("src/app.py"),
                         clears("B1"), lambda loop: close_out_edits.strike_entry(
                             slice_dir, "B2", "fixed", by="wrap-up")),
                     doc=commits("src/other.py"))
        assert ran(r) == 0
        assert load_state(slice_dir)["owed_cleared"] == {
            "B1": {"push": {"note": 1, "bases": {
                str(repo): sh(repo, "rev-parse", "main~1")}}}}


def test_a_rename_of_the_file_ends_the_note_too():
    with real() as (slice_dir, repo):
        clear(slice_dir, "B1")
        r = at_hold(slice_dir, repo)
        owed.stamp(r)
        sh(repo, "mv", "src/app.py", "src/addresses.py")
        sh(repo, "commit", "-qm", "rename it")
        assert held(r) == ["B1"]


def test_a_rebase_onto_origin_ends_only_what_origin_touched():
    """Every commit of the base is another one after it; what counts is the
    tree."""
    for path, ends in (("src/other.py", False), ("src/app.py", True)):
        with real() as (slice_dir, repo):
            sh(repo, "branch", "origins")
            commit(repo, "src/app.py", "app = 1\n\n\nthe = 'slice'\n")
            clear(slice_dir, "B1")
            r = at_hold(slice_dir, repo)
            owed.stamp(r)
            was = sh(repo, "rev-parse", "main")
            sh(repo, "checkout", "-q", "origins")
            commit(repo, path, "origin = 1\n" + (repo / path).read_text())
            sh(repo, "checkout", "-q", "main")
            sh(repo, "rebase", "-q", "-X", "theirs", "origins")
            assert sh(repo, "rev-parse", "main") != was
            assert held(r) == (["B1"] if ends else []), path


def test_a_repo_the_slice_came_to_later_is_held_from_before_the_slice():
    """A phase added after the note was first seen, in another repo, whose
    commits touch a file the entry names."""
    with real() as (slice_dir, repo):
        other = repo.parent / "other"
        other.mkdir()
        sh(other, "init", "-q", "-b", "main")
        (other / "src").mkdir()
        commit(other, "src/lib.py", "lib = 1\n")
        start = sh(other, "rev-parse", "main")
        clear(slice_dir, "B1")
        r = at_hold(slice_dir, repo, phases={"1": {
            "status": "merged", "landed": {
                "root": str(repo), "base": sh(repo, "rev-parse", "main"),
                "head": sh(repo, "rev-parse", "main")}}})
        assert held(r) == []
        for path, holds in (("src/lib.py", []), ("src/app.py", ["B1"])):
            commit(other, path, "x = 2\n")
            r.state["bases"][str(other)] = "main"
            r.state["phases"]["2"] = {"status": "merged", "landed": {
                "root": str(other), "base": start,
                "head": sh(other, "rev-parse", "main")}}
            assert held(r) == holds, path


def test_a_note_written_again_clears_it_again_in_the_same_words_too():
    """On the same day and in the words of the first: it is a note of its own,
    about the code as it stands now."""
    with real() as (slice_dir, repo):
        clear(slice_dir, "B1", "It is on origin.")
        r = at_hold(slice_dir, repo)
        assert held(r) == []
        commit(repo, "src/app.py", "app = 2\n")
        assert held(r) == ["B1"] and held(r) == ["B1"]
        clear(slice_dir, "B1", "It is on origin.")
        assert held(r) == []
        assert r.state["owed_cleared"]["B1"]["push"] == {
            "note": 1, "bases": {str(repo): sh(repo, "rev-parse", "main")}}
        commit(repo, "src/app.py", "app = 3\n")
        assert held(r) == ["B1"]


def answered(slice_dir, eid, *phase):
    """The operator's `Go on` on an entry, as the session writes it, and the
    phase their other answers added, all of it committed."""
    clear(slice_dir, eid, "the operator: 'push it as it is'", by="run-slice")
    if phase:
        with open(slice_dir / "plan.md", "a") as plan:
            plan.write("\n" + phase_section(*phase))
    specs = slice_dir.parent.parent
    sh(specs, "add", "-A")
    sh(specs, "commit", "-qm", "the answers")


def test_the_operators_go_on_stands_over_the_phase_another_answer_funded():
    """Two entries on one file, one answered `Fix it first`."""
    with real() as (slice_dir, repo):
        enter(slice_dir, area="sensitive", headline="A race in that file")
        assert list(put(scripted(slice_dir, repo, cls=RealGitLoop))) == [
            "B1", "B2"]
        answered(slice_dir, "B2", "2", "Take them out")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], also(
                commits("src/app.py"), lambda loop: close_out_edits.strike_entry(
                    slice_dir, "B1", "fixed", by="code-writer", commit="c2"))),
            V["review_signoff"], *TAIL], repo_root=repo, resume=True)
        assert ran(r) == 0
        assert not entry(slice_dir, "B2")["strike"]
        # an amendment is another entry than the one they answered on
        close_out_edits.amend_entry(slice_dir, "B2", amended_by="test-agent",
                                    note="two", body="Two races.")
        assert held(r) == ["B2"]


def test_the_operators_go_on_stands_after_the_push_too():
    """A finding's phase changes the file: what they let go out is on origin
    by then."""
    with real() as (slice_dir, repo):
        stop(scripted(slice_dir, repo, cls=RealGitLoop))
        answered(slice_dir, "B1")
        r = RealGitLoop(slice_dir, [
            ("test-agent", {"outcome": "findings", "summary": "one"},
             append_phase("2", "The finding")),
            (*V["exec_done"], commits("src/app.py")), V["review_signoff"],
            *TAIL], repo_root=repo, resume=True)
        assert ran(r) == 0
        assert len(documents(slice_dir)) == 1


def test_a_run_that_died_before_the_stamp_takes_it_as_it_resumes():
    """Before the phase added over the stop, whose change then ends the
    note."""
    def dies(loop):
        raise KeyboardInterrupt

    with real() as (slice_dir, repo):
        r = scripted(slice_dir, repo, cls=RealGitLoop, wrap=clears("B1"))
        with patched(owed, stamp=dies):
            ran(r)
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert "owed_cleared" not in state
        append_phase("2", "Another thing")(r)
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], commits("src/app.py")), V["review_signoff"],
            V["doc_done"]], repo_root=repo, resume=True)
        assert list(put(r)) == ["B1"]


def test_several_files_that_changed_are_a_list():
    with real() as (slice_dir, repo):
        eid = enter(slice_dir, due="push", body="In `src/app.py`, and in "
                    "`src/other.py` again.")
        clear(slice_dir, eid)
        r = at_hold(slice_dir, repo)
        owed.stamp(r)
        commit(repo, "src/app.py", "app = 2\n")
        commit(repo, "src/other.py", "other = 2\n")
        assert owed._standing(r, entry(slice_dir, eid), "push")[0] == (
            "it was noted as holding nothing up, but files it names have "
            "changed since: `repo/src/app.py` and `repo/src/other.py`")


def test_a_stamp_that_cannot_be_taken_stops_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        enter(slice_dir, due="push")
        r = scripted(slice_dir, repo)
        (slice_dir / "close-out.json").write_text("{")
        owed.stamp(r)
        owed.strike_met(r)
        log = (slice_dir / "log.txt").read_text()
        assert "the clearing notes in the close-out report were not read (" \
            in log
        assert "the preconditions acceptance ran on were not struck (" \
            in log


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
