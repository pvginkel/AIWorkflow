"""Tests for owed — the driver's hold on the close-out entries a slice owes
before its push or its Acceptance, over the scripted loop of
testkit_loop.py: no session and no suite runs. Where a clearing note is held
against what the code did since, the repositories are real ones.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_owed.py` or via pytest.
"""

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import asks  # noqa: E402
import asks_document  # noqa: E402
import close_out  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
import owed  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    green_sweep,
    load_state,
    make_sibling,
    make_slice,
    merged_state,
    phase_section,
    rc,
)

CODE = [V["exec_done"], V["review_signoff"]]
WRAP_DONE = {"outcome": "done", "summary": "reconciled", "fixed": [],
             "commits": []}
OPTIONS = ["Fix it first", "Go on", "Stop the slice"]
HEADLINE = "Production addresses stand in a public repository's tests"


# -- the report, and what is written on it -------------------------------------

def enter(slice_dir, kind="defect", headline=HEADLINE, body="`src/app.py` "
          "holds two addresses of production.", area="plain", **kw):
    """An entry in the report, made where it is not there yet: its id."""
    close_out_store.init_report(slice_dir)
    kw.setdefault("consequence", "a stranger reads where production is")
    kw.setdefault("provenance", "read — code-writer")
    kw.setdefault("by", "code-writer")
    return close_out_store.append_entry(
        slice_dir, kind, headline, body,
        labels={"trigger": "ordinary-condition", "impact": "broken",
                "signal": "silent", "fix": "design", "area": area,
                "repo": "repo"}, **kw)


def enters(**kw):
    """A step's effect: the session enters it."""
    return lambda loop: enter(loop.slice_dir, **kw)


def clear(slice_dir, eid, text="On origin since May.", before="push",
          by="wrap-up"):
    close_out_edits.add_note(slice_dir, eid, by, text, clears=before)


def clears(eid, *args, **kw):
    """A step's effect: the session writes a clearing note."""
    return lambda loop: clear(loop.slice_dir, eid, *args, **kw)


def unsettles(eid, text, before="push"):
    """A step's effect: the wrap-up notes that it is not one to fix first."""
    return lambda loop: close_out_edits.add_note(loop.slice_dir, eid, "wrap-up",
                                                 text, unsettled=before)


def entry(slice_dir, eid):
    store = json.loads((slice_dir / "close-out.json").read_text())
    return next(e for e in store["entries"] if e["id"] == eid)


def criteria(slice_dir, **worded):
    (slice_dir / "verification.json").write_text(json.dumps({"items": [
        {"id": vid, "area": "core", "description": text, "verdict": "pass",
         "rationale": "Shown.", "evidence": ["src/app.py: `ok = True`"]}
        for vid, text in worded.items()]}))


# -- a run, and the stop --------------------------------------------------------

def ran(loop):
    """The run to its end, its announcements kept off the suite's output."""
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        return run_to_exit(loop)


def roles(loop):
    return [role for role, *_ in loop.spawned]


def scripted(slice_dir, repo, wrap=None, doc=None, tested=False, cls=None,
             verdict=WRAP_DONE, **kw):
    """The run up to its hold, and past it where `tested`: what the wrap-up
    and the doc-writer do is `wrap` and `doc`. A session after the script is
    spent fails the test, so a run that is held has dispatched nothing."""
    return (cls or ScriptedLoop)(
        slice_dir, [*CODE, (*V["doc_done"], *([doc] if doc else [])),
                    *([V["test_clean"]] if tested else [])],
        repo_root=repo, wrap_ups=[(verdict, *([wrap] if wrap else []))], **kw)


def resumed(slice_dir, repo, script):
    return ScriptedLoop(slice_dir, script, repo_root=repo, resume=True)


def stop(loop):
    """The run, stopped by the hold: what it says, `bailout.json`."""
    assert ran(loop) == 4
    bail = json.loads((loop.slice_dir / "bailout.json").read_text())
    assert (bail["reason"], bail["question"], bail["phase"]) == (
        "owed_hold", True, None)
    assert load_state(loop.slice_dir)["run_phase"] == "delivery"
    return bail


def documents(slice_dir):
    return sorted((slice_dir / "asks").glob("*.md"))


def put(loop):
    """The stop's asks by id, as its document's store holds them."""
    bail = stop(loop)
    document = Path(bail["document"])
    store = asks.load(asks.store_of(document))
    assert list(asks_document.read_back(document.read_text())) == [
        ask["id"] for ask in store["entries"]]
    return {ask["id"]: ask for ask in store["entries"]}


def one(loop):
    """The stop's single ask, and the line of the bail's details on it."""
    [ask] = put(loop).values()
    details = json.loads((loop.slice_dir / "bailout.json").read_text())[
        "details"]
    head, _, line = details.partition("\n")
    assert head == ("1 close-out entry is owed before the slice goes out, "
                    "neither fixed nor cleared:")
    assert line.startswith(f"- {ask['id']} — ")
    return ask, line


def labels(ask):
    return [option["label"] for option in ask["options"]]


# -- a real repository ----------------------------------------------------------

@contextlib.contextmanager
def real():
    """A slice over real git: the code repo with src/app.py, which B1 names,
    and src/other.py, which it does not, and the specs."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=rc(push=False))
        (repo / "src").mkdir()
        for name in ("app", "other"):
            (repo / "src" / f"{name}.py").write_text(f"{name} = 1\n")
        specs = slice_dir.parent.parent
        (specs / ".git").rmdir()
        for where in (specs, repo):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init")
        enter(slice_dir, area="sensitive")
        yield slice_dir, repo


def commit(repo, path, text):
    (repo / path).write_text(text)
    sh(repo, "add", path)
    sh(repo, "commit", "-qm", f"touch {path}")


def commits(path, text="x = 2\n"):
    """A step's effect: a commit to the code repo's `path`."""
    return lambda loop: commit(loop.repo_root, path, text)


def also(*steps):
    def effect(loop):
        for step in steps:
            step(loop)
    return effect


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


# -- what became of it, as the ask says it -------------------------------------

def told(wrap=None, doc=None, verdict=WRAP_DONE, plant=True, **kw):
    """A run held on one entry: the ask, and the line of the details."""
    kw = {"due": "push", **kw}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        if plant:
            enter(slice_dir, **kw)
        ask, line = one(scripted(slice_dir, repo, wrap=wrap, doc=doc,
                                 verdict=verdict))
        assert (slice_dir / "close-out-record.md").exists()
        return ask, line


def writes(text, **kw):
    """A step's effect: a plain note on B1, by the wrap-up."""
    return lambda loop: close_out_edits.add_note(loop.slice_dir, "B1", "wrap-up",
                                                 text, **kw)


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


def notes(text, eid="B1", by="code-writer P2 r1"):
    return lambda loop: close_out_edits.add_note(loop.slice_dir, eid, by, text)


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


# -- the asks -------------------------------------------------------------------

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
