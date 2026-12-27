"""Tests for close_out_worklist — what is owed before the push and before Acceptance, what clears
it, the wrap-up's work list, the counts and the list.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_worklist.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    IMPROVEMENT,
    STATE,
    WU,
    _amend,
    _clear,
    _files,
    _ids,
    _owed,
    _owing_report,
    answer,
    entry_of,
    fix_labels,
    imp_labels,
    make_slice,
    report,
    restated,
    run_cli,
    with_flags,
)

# -- owed before the push ---------------------------------------------------------

def test_owed_before_push_lists_a_sensitive_entry_the_push_may_carry():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)

        def add(kind, labels, headline="h"):
            return close_out_store.append_entry(slice_dir, kind, headline, "b",
                                                consequence="c", labels=labels)

        add("defect", fix_labels(area="sensitive"))                         # B1
        add("defect", fix_labels(area="sensitive", repo="HelmCharts"))      # B2
        add("defect", fix_labels(area="sensitive", repo="unknown"))         # B3
        add("defect", fix_labels(area="sensitive"))                         # B4
        close_out_edits.strike_entry(slice_dir, "B4", "fixed", commit="abc123")
        add("improvement", imp_labels(area="sensitive"))                    # I1
        # how bad it is does not say that the push carries it
        add("defect", fix_labels(impact="severe"))                          # B5
        add("defect", None)                                                 # B6
        add("action", {"trigger": "normal-use", "impact": "severe",
                       "signal": "silent", "area": "sensitive"})            # A1
        add("event", None)                                                  # E1
        # No state.json: every repository is the slice's own.
        why = ["its area is sensitive"]
        assert _owed(slice_dir) == {"A1": why, "B1": why, "B2": why, "B3": why}
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        owed = close_out_worklist.owed_before_push(slice_dir)
        # a sensitive entry in a repository the slice never touched is not this
        # push's; an unknown repository may be; report id order
        assert [e["id"] for e, _ in owed] == ["A1", "B1", "B3"]
        assert owed[1][0]["headline"] == "h"


def test_owed_before_push_without_a_store_is_a_report_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        try:
            close_out_worklist.owed_before_push(slice_dir)
            raise AssertionError("no store must raise")
        except ReportError as e:
            assert "close_out.py init" in str(e)


def test_a_repo_label_that_names_none_is_owed_as_an_unknown_one_is():
    for label in (None, "none", "unknown", "Unknown", "."):
        labels = {"area": "sensitive", **({} if label is None else {"repo": label})}
        assert close_out_worklist._push_reasons({"kind": "defect", "labels": labels}, {"Lib"}) == [
            "its area is sensitive"], label


def test_owed_before_push_and_before_the_test_phase_read_the_due_an_author_set():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "verification.json").write_text(json.dumps(
            {"items": [{"id": "V01"}, {"id": "V15"}]}))
        close_out_store.init_report(slice_dir)
        plain = with_flags(DEFECT, area="plain")
        run_cli("append", slice_dir, *with_flags(plain, due="push"))               # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, kind="prose", area=None,
                                                 due="test",
                                                 headline="V15 is worded against D2, "
                                                          "and V1 too"))          # P1
        run_cli("append", slice_dir, *with_flags(plain, due="test",
                                                 headline="no criterion named"))  # B2
        run_cli("append", slice_dir, *with_flags(DEFECT, due="push"))             # B3
        run_cli("append", slice_dir, *with_flags(plain, proposal="Fix it before the "
                                                                 "push."))        # B4
        # due before the push whatever the kind, an improvement too
        run_cli("append", slice_dir, *with_flags(IMPROVEMENT, due="push"))        # I1
        push = [(e["id"], r) for e, r in close_out_worklist.owed_before_push(slice_dir)]
        due = "due before the push"
        assert push == [("B1", [due]), ("B3", [due, "its area is sensitive"]),
                        ("I1", [due])]
        test = [(e["id"], r) for e, r in close_out_worklist.owed_before_test(slice_dir)]
        assert test == [("B2", ["due before acceptance"]), ("P1", ["V01", "V15"])]
        close_out_edits.strike_entry(slice_dir, "B1", "fixed")
        assert [e["id"] for e, _ in close_out_worklist.owed_before_push(slice_dir)] == ["B3", "I1"]


# -- to fix before Acceptance ------------------------------------------------------

def test_owed_before_test_without_a_store_is_a_report_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, name="058_secret_rotation")
        try:
            close_out_worklist.owed_before_test(slice_dir)
            raise AssertionError("no store must raise")
        except ReportError as e:
            assert "close_out.py init" in str(e)


# -- cleared for the push, or for Acceptance ---------------------------------------

def test_a_clearing_note_takes_an_entry_off_the_list_it_clears_it_for():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        assert _ids(close_out_worklist.owed_before_push(slice_dir)) == ["B1", "B2"]
        assert _ids(close_out_worklist.owed_before_test(slice_dir)) == ["A1", "B3"]
        # a plain note clears nothing, whatever it says
        code, out, _ = run_cli("note", slice_dir, "B1", "--by", WU, "--text",
                               "the push does not carry it")
        assert (code, out) == (0, "B1 noted\n")
        assert _ids(close_out_worklist.owed_before_push(slice_dir)) == ["B1", "B2"]
        code, out, err = run_cli("note", slice_dir, "B1", "--by", WU, "--clears", "push",
                                 "--text", "the push does not carry it\nre-read",
                                 "--date", "2026-12-23")
        assert (code, out) == (0, "B1 noted, cleared for the push\n"), err
        assert entry_of(slice_dir, "B1")["notes"][-1] == {
            "by": WU, "date": "2026-12-23", "clears": "push",
            "text": ["the push does not carry it", "re-read"]}
        assert "clears" not in entry_of(slice_dir, "B1")["notes"][0]
        assert _ids(close_out_worklist.owed_before_push(slice_dir)) == ["B2"]
        assert _clear(slice_dir, "A1", "test", "it is set", date="2026-12-23") == \
            f"{WU}, 2026-12-23 — clears it for the test: it is set"
        assert _ids(close_out_worklist.owed_before_test(slice_dir)) == ["B3"]
        # the entry is live, and shows the note for what it is
        said = "2026-12-23 — clears it for the push: the push does not carry it\nre-read"
        assert said in run_cli("show", slice_dir, "B1")[1]
        close_out_document.render_report(slice_dir)
        assert (f"**{WU}, 2026-12-23.** clears it for the push: the push does not carry it"
                in (slice_dir / "close-out-record.md").read_text())


def test_an_unsettling_note_leaves_the_entry_on_the_list_it_names():
    """Of two notes the last counts, and an amendment ends either."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for eid, step, offer in (
                ("B1", "push", "to stop the slice, and offered no phase that fixes it"),
                ("B3", "test", "to go on, for acceptance to fail the criterion")):
            code, out, err = run_cli("note", slice_dir, eid, "--by", WU, "--unsettled", step,
                                     "--text", "a commit holds it", "--date", "2026-12-23")
            assert (code, out) == (0, f"{eid} noted, unsettled for the {step}: the operator "
                                      f"is recommended {offer}\n"), err
        assert entry_of(slice_dir, "B1")["notes"] == [{
            "by": WU, "date": "2026-12-23", "unsettled": "push",
            "text": ["a commit holds it"]}]
        assert _ids(close_out_worklist.owed_before_push(slice_dir)) == ["B1", "B2"]
        assert _ids(close_out_worklist.owed_before_test(slice_dir)) == ["A1", "B3"]
        said = "2026-12-23 — leaves it unsettled for the push: a commit holds it"
        assert said in run_cli("show", slice_dir, "B1")[1]

        def stands():
            b1 = entry_of(slice_dir, "B1")
            return [bool(of(b1, "push")) for of in (close_out_worklist.standing_unsettled,
                                                    close_out_worklist.standing_clear)]
        assert stands() == [True, False]
        assert not close_out_worklist.standing_unsettled(entry_of(slice_dir, "B1"), "test")
        _clear(slice_dir, "B1", "push")
        assert stands() == [False, True]
        close_out_edits.add_note(slice_dir, "B1", WU, "it does", unsettled="push")
        assert stands() == [True, False]
        code, _, err = run_cli("note", slice_dir, "B1", "--by", WU, "--replaces", "it does",
                               "--text", "read again")
        assert code == 0, err
        assert "unsettled" not in entry_of(slice_dir, "B1")["notes"][-2]
        assert stands() == [False, True]
        close_out_edits.add_note(slice_dir, "B1", WU, "it does", unsettled="push")
        assert _amend(slice_dir, "B1", "--consequence", "a token is published")[0] == 0
        assert stands() == [False, False]


def test_an_unsettling_note_is_refused_as_a_clearing_one_is():
    """And on an action, which is the operator's to do; and beside the other."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", commit="abc1234")
        before = _files(slice_dir)
        for eid, step, *flag, says in (
                ("B1", "push", "B1 is struck, so it holds nothing up — a note without "
                               "--unsettled"),
                ("B4", "push", "B4 is not owed before the push"),
                ("B2", "test", "write the note without --unsettled"),
                ("A1", "test", "A1 is an action, the operator's to do"),
                ("B2", "push", "--left", "--unsettled is a note of its own"),
                ("B2", "push", "--clears", "push", "a note clears an entry or leaves it "
                                                   "unsettled, never both"),
                ("B2", "merge", "invalid choice")):
            code, out, err = run_cli("note", slice_dir, eid, "--by", WU, "--text", "t",
                                     "--unsettled", step, *flag)
            assert code == 2 and not out and says in err, (eid, err)
        assert _files(slice_dir) == before


def test_an_entry_owed_before_both_is_cleared_for_each_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, due="test"))              # B1
        _clear(slice_dir, "B1", "push")
        assert close_out_worklist.owed_before_push(slice_dir) == []
        assert _ids(close_out_worklist.owed_before_test(slice_dir)) == ["B1"]


def test_a_clearing_note_is_refused_where_there_is_nothing_to_clear():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))       # B5
        # one cleared already takes another
        _clear(slice_dir, "B2", "push")
        _clear(slice_dir, "B2", "push", "read again: still not")
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", commit="abc1234")
        before = _files(slice_dir)
        note = ("note", slice_dir)
        said = ("--by", WU, "--text", "t")
        for eid, step, says in (
                ("B1", "push", "B1 is struck, so it holds nothing up"),
                ("B4", "push", "B4 is not owed before the push (not due before it, nor a "
                               "fix in a sensitive area"),
                ("I1", "push", "I1 is not owed before the push"),
                ("B5", "push", "B5 is not owed before the push"),
                ("B3", "push", "B3 is not owed before the push"),
                ("B2", "test", "B2 is not owed before the test (not due before it)")):
            code, out, err = run_cli(*note, eid, *said, "--clears", step)
            assert code == 2 and not out and says in err and "without --clears" in err, err
        for flag in (("--left",), ("--replaces", "read again")):
            code, out, err = run_cli(*note, "B2", *said, "--clears", "push", *flag)
            assert code == 2 and not out, (flag, out)
            assert "a note of its own: write it without --left or --replaces" in err, err
            assert "still gets its mark" in err, err
        code, _, err = run_cli(*note, "B2", *said, "--clears", "merge")
        assert code == 2 and "invalid choice" in err, err
        try:
            _clear(slice_dir, "B2", "merge")
            raise AssertionError("only the push and the test are cleared")
        except ReportError as e:
            assert "push or test, not 'merge'" in str(e)
        assert _files(slice_dir) == before


def test_the_operators_words_are_noted_whatever_stands_in_them():
    """The run-slice session writes their answer down as they gave it, and the
    tool refused it over a line number. Another author's text is held to the
    rule as ever."""
    said = "the operator: 'go on, src/app.py:12 is a test address'"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        code, out, err = run_cli("note", slice_dir, "B1", "--by", "run-slice",
                                 "--clears", "push", "--text", said)
        assert (code, out) == (0, "B1 noted, cleared for the push\n"), err
        assert entry_of(slice_dir, "B1")["notes"][-1]["text"] == [said]
        for by in (WU, "code-writer P2 r1"):
            code, _, err = run_cli("note", slice_dir, "B2", "--by", by, "--clears",
                                   "push", "--text", said)
            assert code == 2 and "cites a line by its number" in err, err


def test_a_clearing_note_replaced_is_history_and_clears_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        _clear(slice_dir, "B2", "push", "nothing of it is new")
        code, _, err = run_cli("note", slice_dir, "B2", "--by", WU, "--replaces",
                               "nothing of it", "--text", "the push carries it, beyond my bar",
                               "--date", "2026-12-23")
        assert code == 0, err
        old, new = entry_of(slice_dir, "B2")["notes"]
        assert old["history"] == "note" and "clears" not in old and "clears" not in new
        assert old["text"] == [f"note replaced by {WU}, 2026-12-23 — was: clears it for the "
                               "push: nothing of it is new"]
        assert _ids(close_out_worklist.owed_before_push(slice_dir)) == ["B1", "B2"]


def test_a_standing_clear_is_the_last_with_no_amendment_after_it():
    clear = close_out_worklist.standing_clear
    one = {"by": WU, "date": "d", "text": ["one"], "clears": "push"}
    two = {**one, "text": ["two"]}
    test = {**one, "clears": "test"}
    amend = {"by": "x", "date": "d", "text": ["amended"], "history": "amend"}
    relabel = {"by": "x", "date": "d", "text": ["r"], "relabel": {"fix": ["a", "b"]}}
    other = {"by": "x", "date": "d", "text": ["o"], "history": "proposal"}
    plain = {"by": "x", "date": "d", "text": ["p"]}
    for notes, stands in (([], None), ([plain], None), ([one], one), ([one, two], two),
                          ([one, plain, relabel, other], one), ([one, test], one),
                          ([one, amend], None), ([one, amend, plain], None),
                          ([one, amend, two], two), ([amend, one], one), ([test], None),
                          ([{**one, "history": "note"}], None)):
        assert clear({"notes": notes}, "push") is stands, notes
    assert clear({}, "push") is None
    assert clear({"notes": [one, test]}, "test") is test


def test_an_amendment_or_a_commit_on_a_file_it_names_puts_a_cleared_entry_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for eid, step in (("B1", "push"), ("B2", "push"), ("B3", "test"), ("A1", "test")):
            _clear(slice_dir, eid, step)
        assert close_out_worklist.owed_before_push(slice_dir) == []
        assert close_out_worklist.owed_before_test(slice_dir) == []
        for owed, eid, others in ((close_out_worklist.owed_before_push, "B2", ["B1", "B2"]),
                                  (close_out_worklist.owed_before_test, "A1", ["A1", "B3"])):
            asked = []

            def touched(entry, note, eid=eid, asked=asked):
                asked.append((entry["id"], note["text"]))
                return entry["id"] == eid

            assert _ids(owed(slice_dir, touched)) == [eid]
            assert sorted(asked) == [(i, ["not in what the slice committed"]) for i in others]
        assert _amend(slice_dir, "B1", "--consequence", "a token is published")[0] == 0
        assert close_out_worklist.owed_before_push(slice_dir)[0][1] == ["due before the push"]
        assert _ids(close_out_worklist.owed_before_push(slice_dir)) == ["B1"]
        # an entry no note clears is owed whatever the caller says of the code
        assert _ids(close_out_worklist.owed_before_push(slice_dir, lambda e, n: False)) == ["B1"]


def test_an_entry_names_a_file_by_its_name_or_the_end_of_its_path():
    path = "src/app/foo.py"

    def names(text, path=path, field="headline"):
        return close_out_worklist.names_file({field: text}, path, "Repo")

    for text in ("src/app/foo.py", "foo.py", "app/foo.py", "Repo/src/app/foo.py",
                 "/work/Repo/src/app/foo.py", "../Repo/src/app/foo.py", "./src/app/foo.py",
                 "`src/app/foo.py:123`", "foo.py:12-40", "(app/foo.py)", "read in foo.py.",
                 "**foo.py**, twice", "foo.py's lift", "[the lift](src/app/foo.py)",
                 "test it: foo.py::test_x", "Repo:src/app/foo.py", "bar.py and foo.py"):
        assert names(text), text
    for text in ("", "src/app/", "src/app", "the app's foo", "foo", "bar.py", "barfoo.py",
                 "my-foo.py", "other/foo.py", "lib/app/foo.py", "foo.pyi", "foo.py.bak",
                 "foo.py/x", "test_foo.py", ".foo.py", "src/app/foo_py", "Foo.py",
                 "Other/src/app/foo.py", "lib/src/app/foo.py", "MyRepo/src/app/foo.py"):
        assert not names(text), text
    # a file at the root is no other folder's file of that name
    assert names("README.md", "README.md") and names("Repo/README.md", "README.md")
    assert not names("docs/README.md", "README.md")
    # a name with neither an extension nor a capital takes a slash: a word is
    # not a file
    assert names("the Dockerfile copies it", "deploy/Dockerfile")
    assert names("the `Jenkinsfile`", "Jenkinsfile")
    assert not names("the Dockerfile", "deploy/Dockerfile/x")
    assert not names("Jenkinsfile.release", "Jenkinsfile")
    assert not names("the hosts entry", "etc/hosts")
    assert names("etc/hosts", "etc/hosts") and names("Repo/hosts", "hosts")
    assert names("app/hosts", "deploy/app/hosts")
    assert names("see app/[id]/page.tsx", "web/app/[id]/page.tsx")
    assert names("the .gitignore", "web/.gitignore")
    assert not names("anything", "")
    # every field of its author's text, and no note
    for field in ("headline", "consequence", "proposal", "evidence", "author"):
        assert names("read in foo.py", field=field), field
    assert close_out_worklist.names_file({"body": ["a", "in foo.py"]}, path, "Repo")
    assert not close_out_worklist.names_file({"notes": [{"by": "w", "text": ["foo.py"]}]}, path,
                                             "Repo")


def test_what_the_wrap_up_wrote_names_no_file_of_the_entry():
    """Its restatement and its proposal name what a later fix would touch. A
    proposal is its author's until somebody else gives it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for kw in ({}, {"proposal": "Fix now: `src/a.py`."}):
            run_cli("append", slice_dir, *with_flags(DEFECT, **kw))                # B1, B2

        def names(eid, path):
            return close_out_worklist.names_file(entry_of(slice_dir, eid), path, "Repo")
        assert names("B2", "src/a.py") and not names("B1", "src/a.py")
        close_out_wrap_up.restate_entry(slice_dir, "B1", WU, "In `src/a.py`", "And `docs/b.md`.",
                                        consequence="`c.md` is stale", provenance="read — `d.md`")
        assert not any(names("B1", path) for path in ("src/a.py", "docs/b.md", "c.md", "d.md"))
        for eid in ("B1", "B2"):
            close_out_wrap_up.propose_entry(slice_dir, eid, WU, "Fix now: `docs/e.md`.")
            assert not names(eid, "docs/e.md"), eid
        # the words it already has, given again, stay their author's
        run_cli("append", slice_dir, *with_flags(DEFECT, proposal="Fix `src/a.py`."))  # B3
        close_out_wrap_up.propose_entry(slice_dir, "B3", WU, "Fix `src/a.py`.")
        assert names("B3", "src/a.py")
        # and one an amendment gives is the entry's
        assert _amend(slice_dir, "B1", "--proposal", "Fix now: `docs/f.md`.")[0] == 0
        assert names("B1", "docs/f.md")


# -- the work list ------------------------------------------------------------

def test_worklist_names_what_waits_and_what_is_asked():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        code, out, _ = run_cli("worklist", slice_dir)
        assert code == 0 and out.strip() == "nothing waits for the wrap-up"
        close_out_store.append_entry(slice_dir, "Bugs", "unlabelled", "b", consequence="c")  # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))             # B2
        run_cli("append", slice_dir, *with_flags(DEFECT, fix="one-edit",
                                                 area="plain", severity="minor"))      # B3
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="unknown"))           # B4
        run_cli("append", slice_dir, *DEFECT)                                          # B5
        run_cli("append", slice_dir, *IMPROVEMENT)                                     # I1
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))             # B6
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="ordinary-condition",
                                                 signal="loud"))                        # B7
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="severe"))                      # B8
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="degraded"))                    # B9
        run_cli("append", slice_dir, *ACTION)                                          # A1
        asked = {e["id"]: a.split(" — ")[0] for e, a in close_out_worklist.worklist(slice_dir)}
        # B6 and B7 the table closed: a closed entry waits for nobody
        assert asked == {"B1": "label", "B2": "fold", "B3": "fix", "B4": "look",
                         "B5": "fix or card", "I1": "improve", "B8": "note", "A1": "vet"}
        items = {e["id"]: a for e, a in close_out_worklist.worklist(slice_dir)}
        assert items["B2"] == "fold — fold it into slice 012"
        code, out, _ = run_cli("worklist", slice_dir)
        lines = out.splitlines()
        assert lines[0] == "8 entries wait for the wrap-up"
        assert items["A1"] == ("vet — before the operator reads it: what a command settles, "
                               "a proposal where none, its vehicle")
        i = lines.index("B3 · fix")
        assert lines[i + 1] == "    controller: the status line is wrong · minor"
        assert lines[i + 2].startswith("    Triage: defect · shows on an ordinary condition")
        assert lines[i + 3] == "    Consequence: an operator reads a wrong status"
        assert lines[i + 4] == "B4 · look — give the label the author could not"
        # the proposal, where the entry has one, after the Consequence
        i = lines.index("I1 · improve — a small change, within the bar")
        assert lines[i + 3:i + 5] == ["    Consequence: none",
                                      "    Proposal: Drop it now: one caller, one edit."]
        # a mark takes the entry off the list; a struck one is off it too
        restated(slice_dir, "B5")
        close_out_wrap_up.propose_entry(slice_dir, "B5", "wrap-up", "more than the bar",
                                        mark="card")
        close_out_edits.strike_entry(slice_dir, "B3", "fixed", commit="abc123")
        remaining = [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)]
        assert remaining == ["B1", "B2", "B4", "I1", "B8", "A1"]
        # an entry the operator ruled on is theirs: it waits for nobody
        answer(slice_dir, "B4", answer="card it", by="pvginkel")
        remaining = [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)]
        assert remaining == ["B1", "B2", "I1", "B8", "A1"]
        close_out_edits.strike_entry(slice_dir, "B1", "x")
        for eid in ("B2", "I1", "B8", "A1"):
            close_out_wrap_up.leave_entry(slice_dir, eid, "w", "t")
        # nothing on the list, and what is owed before the push stands alone
        assert close_out_worklist.worklist(slice_dir) == []
        code, out, _ = run_cli("worklist", slice_dir)
        assert code == 0 and out.startswith("7 entries owed before the push — "), out


REVIEWER = "code-reviewer, slice review 1"


def test_a_closed_entry_waits_for_nobody_whoever_notes_it():
    """The wrap-up's `check` and `recheck` second looks at what the table
    closed went in 0.10.146: over 37 slices of a month they never fired, and
    the three in the corpus changed nothing (the unhobbling read's H7)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))     # B1, broken
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="degraded"))           # B2
        assert close_out_routes.table_route(entry_of(slice_dir, "B1"))[0] == "closed:fault"
        code, _, err = run_cli("note", slice_dir, "B2", "--by", REVIEWER,
                               "--text", "its impact is wrong: the flow breaks")
        assert code == 0, err
        assert close_out_worklist.worklist(slice_dir) == []


def test_the_work_list_ends_on_what_is_owed_before_the_push_and_the_test():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        items, push, wording, actions = run_cli("worklist", slice_dir)[1].rstrip("\n") \
            .split("\n\n")
        assert items.startswith("6 entries wait for the wrap-up\nB1 · ")
        head, *rows = push.split("\n")
        assert head.startswith("2 entries owed before the push — for each, fix what the push")
        assert "`note --clears push`" in head
        assert rows == ["B1 — controller: the status line is wrong · major "
                        "(due before the push)",
                        "B2 — controller: the status line is wrong (its area is sensitive)"]
        head, *rows = wording.split("\n")
        assert head.startswith("1 entry owed before the test: a criterion worded wrong — ")
        assert "`note --clears test`" in head
        assert rows == ["B3 — V03 asks for less than D2 (V03)"]
        head, *rows = actions.split("\n")
        assert head.startswith("1 entry owed before the test: a precondition, the "
                               "operator's to set up — for each, read whether it holds, "
                               "changing nothing")
        assert "`note --clears test`" in head
        assert rows == ["A1 — Set the stage's token (due before acceptance; check: env "
                        "STAGE_TOKEN)"]
        # a mark takes an entry off the list and not out of its block, a clearing
        # note the other way round
        close_out_wrap_up.leave_entry(slice_dir, "B1", WU, "beyond my bar")
        _clear(slice_dir, "B2", "push")
        out = run_cli("worklist", slice_dir)[1]
        assert "B1 · " not in out and "\nB1 — " in out
        assert "\nB2 · " in out and "B2 — " not in out
        # each block goes with its last row
        _clear(slice_dir, "B1", "push")
        _clear(slice_dir, "A1", "test")
        assert [b.split(" — ")[0] for b in run_cli("worklist", slice_dir)[1].split("\n\n")][1:] \
            == ["1 entry owed before the test: a criterion worded wrong"]


# -- counts, list -------------------------------------------------------------

def test_counts_live_entries_per_section_and_per_letter_on_one_line():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        assert close_out_worklist.counts_line(close_out_worklist.entry_counts(slice_dir)) == (
            "to you 0 · card requests 0 · wrap-up 0 · unlabelled 0 · closed 0 · "
            "record 0 "
            "— A 0 · D 0 · E 0 · B 0 · P 0 · T 0 · I 0")
        run_cli("append", slice_dir, *ACTION)
        run_cli("append", slice_dir, *DEFECT)
        run_cli("append", slice_dir, *DEFECT)
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))
        close_out_store.append_entry(slice_dir, "event", "resumed", "b", consequence="none")
        close_out_store.append_entry(slice_dir, "event", "struck", "b", consequence="none")
        close_out_store.append_entry(slice_dir, "defect", "unlabelled", "b")
        close_out_edits.strike_entry(slice_dir, "B2", "dup")
        close_out_edits.strike_entry(slice_dir, "E2", "dup")
        assert close_out_worklist.counts_line(close_out_worklist.entry_counts(slice_dir)) == (
            "to you 1 · card requests 0 · wrap-up 1 · unlabelled 1 · closed 1 · "
            "record 1 "
            "— A 1 · D 0 · E 1 · B 3 · P 0 · T 0 · I 0 · 1 entry without a Consequence "
            "line · 2 entries without a Provenance line")
        # what comes to the operator without a proposal: an action entered
        # without one, a risk; a card request has the wrap-up's words as its own
        close_out_store.append_entry(slice_dir, "action", "Do X", "b", consequence="none",
                                     provenance="witnessed — the driver")            # A2
        line = close_out_worklist.counts_line(close_out_worklist.entry_counts(slice_dir))
        assert line.endswith("line · 1 entry that comes to you without a Proposal line")
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="severe"))              # B5
        restated(slice_dir, "B1")
        close_out_wrap_up.propose_entry(slice_dir, "B1", "wrap-up", "needs a design", mark="card")
        counts = close_out_worklist.entry_counts(slice_dir)
        assert counts[close_out_worklist.NO_PROPOSAL] == 2
        assert close_out_worklist.counts_line(counts).endswith(
            " · 2 entries that come to you without a Proposal line")


def test_an_entry_whose_restatement_gives_the_provenance_is_not_counted_without_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for headline in ("Do X", "Do Y"):                                   # A1, A2
            close_out_store.append_entry(slice_dir, "action", headline, "b", consequence="none",
                                         proposal="Do it before the next run.")
        assert close_out_worklist.entry_counts(slice_dir)[close_out_worklist.NO_PROVENANCE] == 2
        restated(slice_dir, "A1")
        assert close_out_worklist.entry_counts(slice_dir)[close_out_worklist.NO_PROVENANCE] == 2
        close_out_wrap_up.restate_entry(slice_dir, "A1", WU, "Do X", "b",
                                        provenance="witnessed — the wrap-up")
        counts = close_out_worklist.entry_counts(slice_dir)
        assert counts[close_out_worklist.NO_PROVENANCE] == 1
        assert close_out_worklist.counts_line(counts).endswith(
            " · 1 entry without a Provenance line")
        # the count follows the document: A1 shows the restatement's line, A2 none
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        assert doc.count("**Provenance:**") == 1
        assert "**Provenance:** witnessed — the wrap-up" in doc


def test_list_groups_by_kind_with_consequence_lines_and_struck_entries_marked():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="minor"))
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="nit"))
        run_cli("append", slice_dir, *IMPROVEMENT)
        close_out_edits.strike_entry(slice_dir, "B2", "duplicate of B1", by="consult 1")
        code, out, _ = run_cli("list", slice_dir)
        assert code == 0
        assert out.strip() == (
            "## action\n(none)\n## decision\n(none)\n## event\n(none)\n## defect\n"
            "B1 — controller: the status line is wrong · minor\n"
            "    Consequence: an operator reads a wrong status\n"
            "~~B2~~ — controller: the status line is wrong · nit — duplicate of B1; "
            "struck by consult 1\n"
            "## prose\n(none)\n## test-gap\n(none)\n## improvement\n"
            "I1 — drop the duplicate helper\n    Consequence: none")
        assert "the body" not in out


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
