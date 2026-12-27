"""Tests for close_out_edits — a note, a strike, a relabel and an amendment, and the old text each
keeps.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_edits.py` or via pytest.
"""

import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_labels  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_store  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    AMENDS,
    BY,
    DECISION,
    DEFECT,
    FOR_PLANNED,
    IMPROVEMENT,
    _amend,
    _amend_refused,
    _files,
    entry_of,
    make_slice,
    plan,
    restated,
    route_of,
    run_cli,
    run_repo,
    with_flags,
)

# -- note, strike ------------------------------------------------------------------

def test_note_adds_a_dated_signed_paragraph_even_to_a_struck_entry():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        para = close_out_edits.add_note(slice_dir, "B1", " consult  1 ",
                                        "  the premise moved:\nP4 rewrote it.\n",
                                        date="2026-08-17")
        assert para == "consult 1, 2026-08-17 — the premise moved:\nP4 rewrote it."
        assert entry_of(slice_dir, "B1")["notes"] == [
            {"by": "consult 1", "date": "2026-08-17",
             "text": ["the premise moved:", "P4 rewrote it."]}]
        close_out_edits.strike_entry(slice_dir, "B1", "fixed")
        code, out, _ = run_cli("note", slice_dir, "B1", "--by", "op", "--text", "-",
                               stdin="still true\n")
        assert code == 0 and out.strip() == "B1 noted"
        assert len(entry_of(slice_dir, "B1")["notes"]) == 2
        for eid, text, date in (("B9", "t", None), ("X", "t", None), ("B1", " \n", None),
                                ("B1", "t", "17-08-2026")):
            try:
                close_out_edits.add_note(slice_dir, eid, "who", text, date=date)
                raise AssertionError(f"{eid}/{text!r}/{date} must raise")
            except ReportError:
                pass
        assert re.fullmatch(r"op, \d{4}-\d{2}-\d{2} — t",
                            close_out_edits.add_note(slice_dir, "B1", "op", "t"))


def test_strike_stores_the_reason_and_commit_and_shows_them_in_the_heading():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="nit"))
        run_cli("append", slice_dir, *DEFECT)
        code, out, _ = run_cli("strike", slice_dir, "B1", "--reason",
                               " resolved by  P4: suite re-run", "--by", "consult 1",
                               "--commit", "19640d9", "--date", "2026-09-30")
        assert code == 0
        assert out.strip() == ("### ~~B1 — controller: the status line is wrong · nit~~ — "
                               "resolved by P4: suite re-run (19640d9); struck by consult 1")
        assert entry_of(slice_dir, "B1")["strike"] == {
            "reason": "resolved by P4: suite re-run", "by": "consult 1",
            "date": "2026-09-30", "commit": "19640d9"}
        # a reason that names the commit already does not repeat it
        heading = close_out_edits.strike_entry(slice_dir, "B2", "resolved by P4 (19640d9)",
                                               commit="19640d9")
        assert heading.endswith("~~ — resolved by P4 (19640d9)")
        # a second strike replaces the first, which stays as a history note
        code, out, err = run_cli("strike", slice_dir, "B1", "--reason", "refuted: P4 was "
                                 "not it", "--by", "consult 2", "--date", "2026-10-01")
        assert code == 0, err
        assert out.strip() == ("### ~~B1 — controller: the status line is wrong · nit~~ — "
                               "refuted: P4 was not it; struck by consult 2")
        b1 = entry_of(slice_dir, "B1")
        assert b1["strike"] == {"reason": "refuted: P4 was not it", "by": "consult 2",
                                "date": "2026-10-01", "commit": None}
        assert b1["notes"] == [{
            "by": "consult 2", "date": "2026-10-01",
            "text": ["strike replaced — was: resolved by P4: suite re-run (19640d9); "
                     "struck by consult 1"],
            "history": "strike"}]
        # unsigned, the note is the tool's; the same strike again changes nothing
        close_out_edits.strike_entry(slice_dir, "B2", "resolved by P5", date="2026-10-02")
        assert entry_of(slice_dir, "B2")["notes"][-1]["by"] == "strike"
        before = _files(slice_dir)
        code, out, err = run_cli("strike", slice_dir, "B1", "--reason", " refuted:  P4 was "
                                 "not it", "--by", "consult 2", "--date", "2026-10-03")
        assert code == 2 and not out, (out, err)
        assert "strike changes nothing on B1: it is struck so already — refuted: P4 was " \
               "not it; struck by consult 2" in err, err
        assert _files(slice_dir) == before
        code, _, err = run_cli("strike", slice_dir, "B9", "--reason", "x")
        assert code == 2 and "no entry B9" in err


def test_an_entry_whose_strike_does_not_hold_is_put_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for _ in range(3):
            run_cli("append", slice_dir, *DEFECT)                                   # B1-B3
        back = ("unstrike", slice_dir, "B1", "--by", "code-reviewer R2", "--reason",
                "abc1234 changes  another file.", "--date", "2026-12-24")
        code, _, err = run_cli(*back)
        assert code == 2 and "B1 is not struck" in err
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="code-writer P2",
                                     commit="abc1234")
        assert "B1" not in close_out_store.live_ids(slice_dir)
        code, out, err = run_cli(*back)
        assert (code, out) == (0, "### B1 — controller: the status line is wrong\n"), err
        b1 = entry_of(slice_dir, "B1")
        assert b1["strike"] is None and b1["notes"] == [{
            "by": "code-reviewer R2", "date": "2026-12-24", "history": "strike",
            "text": ["strike taken off: abc1234 changes another file — was: fixed "
                     "(abc1234); struck by code-writer P2"]}]
        assert "B1" in close_out_store.live_ids(slice_dir)
        # what the operator ruled, or the report's close, is no role's to undo
        close_out_edits.strike_entry(slice_dir, "B2", "carded", by=close_out_entry.RULED_BY)
        close_out_edits.strike_entry(slice_dir, "B3", "fixed", by="code-writer P2")
        for eid in ("B2", "B3"):
            if eid == "B3":
                close_out_rulings.close_report(slice_dir)
            code, _, err = run_cli("unstrike", slice_dir, eid, "--by", "x", "--reason", "y")
            assert code == 2 and "which stands" in err, (eid, err)


def test_the_operators_answer_to_a_stop_is_taken_back_by_their_session_alone():
    """The session's strike carries out their `done`, and a reviewer's
    `unstrike` took it off."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        close_out_edits.strike_entry(slice_dir, "B1", "done: 'I rotated it'", by="run-slice")
        back = ("unstrike", slice_dir, "B1", "--reason", "it was another's", "--by")
        code, _, err = run_cli(*back, "code-reviewer R2")
        assert code == 2 and "on the operator's word, which stands" in err, err
        assert run_cli(*back, "run-slice")[0] == 0
        assert "B1" in close_out_store.live_ids(slice_dir)


# -- relabel ---------------------------------------------------------------------

def test_relabel_merges_the_labels_and_leaves_a_note_saying_what_changed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        code, out, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up",
                                 "--note", "the code shows one call site",
                                 "--fix", "one-edit", "--area", "plain",
                                 "--date", "2026-09-30")
        assert code == 0, err
        assert out.strip() == ("wrap-up, 2026-09-30 — relabelled (fix: design → one-edit, "
                               "area: sensitive → plain): the code shows one call site")
        e = entry_of(slice_dir, "B1")
        assert e["labels"]["fix"] == "one-edit" and e["labels"]["area"] == "plain"
        assert e["labels"]["trigger"] == "ordinary-condition"
        assert e["notes"][-1]["relabel"] == {"fix": ["design", "one-edit"],
                                             "area": ["sensitive", "plain"]}
        # a relabel that changes nothing is refused
        code, _, err = run_cli("relabel", slice_dir, "B1", "--by", "w", "--note", "n",
                               "--fix", "one-edit")
        assert code == 2 and "changes nothing" in err


def test_relabel_applies_the_refusals_but_not_the_consequence_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, consequence="none",
                                                 impact="none", signal="none"))
        run_cli("append", slice_dir, *IMPROVEMENT)
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "n")
        # the Consequence is the author's text: an impact over "none" is taken
        code, _, err = run_cli(*relabel, "--impact", "broken")
        assert code == 0, err
        code, _, err = run_cli(*relabel, "--benefit", "user")
        assert code == 2 and "--benefit: not a label of a defect" in err
        code, _, err = run_cli(*relabel, "--for", "002")
        assert code == 2 and "--for 002: slice 002 is no longer to run" in err
        code, _, err = run_cli("relabel", slice_dir, "I1", "--by", "w", "--note", "n",
                               "--benefit", "workflow")
        assert code == 2 and "Fieldnotes" in err
        # moving to the other family drops the old family's labels, and asks
        # for the new one's
        code, _, err = run_cli("relabel", slice_dir, "I1", "--by", "w", "--note", "n",
                               "--kind", "defect")
        assert code == 2 and "missing: --trigger, --impact, --signal and --fix" in err
        code, _, err = run_cli("relabel", slice_dir, "I1", "--by", "w", "--note", "n",
                               "--kind", "defect", "--trigger", "fault", "--impact",
                               "degraded", "--signal", "loud", "--fix", "design")
        assert code == 0, err
        e = entry_of(slice_dir, "I1")
        assert e["id"] == "I1" and e["kind"] == "defect"
        assert set(e["labels"]) == {"trigger", "impact", "signal", "fix", "area", "repo"}
        assert e["notes"][-1]["relabel"]["kind"] == ["improvement", "defect"]


def test_relabel_to_a_kind_drops_the_labels_it_does_not_carry_and_names_them():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        code, out, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up",
                                 "--note", "it is a comment", "--kind", "prose",
                                 "--date", "2026-10-12")
        assert code == 0, err
        assert out.strip() == ("wrap-up, 2026-10-12 — relabelled (kind: defect → prose, "
                               "area: sensitive → —; dropped area, which a prose does "
                               "not carry): it is a comment")
        e = entry_of(slice_dir, "B1")
        assert e["kind"] == "prose" and "area" not in e["labels"]
        assert e["notes"][-1]["relabel"] == {"kind": ["defect", "prose"],
                                             "area": ["sensitive", None]}
        assert "sensitive area" not in close_out_document.render_report(slice_dir)
        # back to a defect, the area is asked for again
        code, _, err = run_cli("relabel", slice_dir, "B1", "--by", "w", "--note", "n",
                               "--kind", "defect")
        assert code == 2 and "missing: --area" in err


def test_relabel_gives_an_unlabelled_entry_its_first_labels():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        close_out_store.append_entry(slice_dir, "Bugs", "an old bug", "b", consequence="c")
        base = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "from its text")
        code, _, err = run_cli(*base, "--trigger", "fault")
        assert code == 2 and "missing: --impact, --signal, --fix, --area and --repo" in err
        code, out, err = run_cli(*base, "--trigger", "fault", "--impact", "degraded",
                                 "--signal", "silent", "--fix", "design", "--area",
                                 "plain", "--repo", "KubeCoder")
        assert code == 0, err
        assert "trigger: — → fault" in out
        assert close_out_routes.route(entry_of(slice_dir, "B1"))[0] == "closed:fault"


def test_relabel_dry_run_prints_the_note_and_the_route_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        before = _files(slice_dir)
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "one call site",
                   "--date", "2026-10-13")
        code, out, err = run_cli(*relabel, "--fix", "one-edit", "--area", "plain",
                                 "--dry-run")
        assert code == 0, err
        assert out == ("wrap-up, 2026-10-13 — relabelled (fix: design → one-edit, area: "
                       "sensitive → plain): one call site\n"
                       "route: For the wrap-up — the wrap-up — fix\n")
        assert _files(slice_dir) == before
        # what relabel refuses, the dry run refuses — and writes nothing either
        for flags, needle in ((("--benefit", "user"), "--benefit: not a label of a defect"),
                              (("--fix", "design"), "changes nothing"),
                              (("--for", "002"), "--for 002")):
            code, out, err = run_cli(*relabel, *flags, "--dry-run")
            assert code == 2 and not out and needle in err, (flags, err)
            assert _files(slice_dir) == before
        # the Consequence check stays off, as on relabel: an impact of none over
        # a Consequence that is not none is taken, and closes the entry
        code, out, err = run_cli(*relabel, "--impact", "none", "--signal", "none",
                                 "--dry-run")
        assert code == 0, err
        assert out.endswith("\nroute: Closed — closed — it has no impact\n")
        assert _files(slice_dir) == before
        # the relabel itself leaves the note the dry run printed
        code, real, err = run_cli(*relabel, "--fix", "one-edit", "--area", "plain")
        assert code == 0, err
        assert real == ("wrap-up, 2026-10-13 — relabelled (fix: design → one-edit, area: "
                        "sensitive → plain): one call site\n")
        assert entry_of(slice_dir, "B1")["labels"]["fix"] == "one-edit"


def test_relabel_dry_run_prints_the_route_a_for_naming_a_planned_slice_gives():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
        plan(slice_dir.parent / "051_planned")
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        before = _files(slice_dir)
        code, out, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up", "--note",
                                 "slice 051 takes it", "--for", "51", "--date",
                                 "2026-10-14", "--dry-run")
        assert code == 0, err
        assert out == ("wrap-up, 2026-10-14 — relabelled (for: — → 051): slice 051 takes it\n"
                       f"route: Comes to you — {FOR_PLANNED[1]}\n")
        assert _files(slice_dir) == before


def test_relabel_for_none_clears_for():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--date", "2026-10-14")
        code, out, err = run_cli(*relabel, "--note", "it is this slice's", "--for", "none")
        assert code == 0, err
        assert out.strip() == ("wrap-up, 2026-10-14 — relabelled (for: 012 → —): it is "
                               "this slice's")
        e = entry_of(slice_dir, "B1")
        assert "for" not in e["labels"]
        assert e["notes"][-1]["relabel"] == {"for": ["012", None]}
        assert route_of(slice_dir, "B1")[0] != "wrap-up:fold"
        # nothing left to clear: a relabel that changes nothing
        code, _, err = run_cli(*relabel, "--note", "n", "--for", "NONE")
        assert code == 2 and "changes nothing" in err
        try:
            close_out_edits.relabel_entry(slice_dir, "B1", "w", "n", labels={"for": "none"})
            raise AssertionError("clearing a `for` the entry lacks must raise")
        except ReportError as e:
            assert "changes nothing" in str(e)


def test_a_relabel_checks_for_only_where_the_call_gives_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        root = slice_dir.parent
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))
        # 012 runs and is completed; the stored `for` names no slice to run
        (root / "012_later_slice").rename(root / "completed" / "012_later_slice")
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "n")
        code, _, err = run_cli(*relabel, "--impact", "degraded")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "012"
        # a `for` the call gives is checked, the slices that ran refused
        for target, written in (("12", "012"), ("2", "002")):
            code, _, err = run_cli(*relabel, "--for", target)
            assert code == 2 and f"--for {target}: slice {written} is no longer to " \
                "run" in err, err
        # one no folder holds is taken, at the width the folders are written in
        code, _, err = run_cli(*relabel, "--for", "77")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "077"
        code, _, err = run_cli(*relabel, "--for", "31")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "031"


# -- amend: a live entry corrected, the old text kept ------------------------------

def test_amend_replaces_each_field_given_and_checks_it_as_append_does():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT, "--by", BY)                           # B1
        code, out, err = _amend(slice_dir, "B1", "--headline",
                                "controller: the  roll's status line is wrong",
                                "--body", "-", "--provenance",
                                "read — code-reviewer, P3 r2", by=" code-reviewer P3  r1",
                                stdin="\n  new first line\n\nsecond  \n\n")
        assert code == 0, err
        assert out == "### B1 — controller: the roll's status line is wrong\n"
        b1 = entry_of(slice_dir, "B1")
        assert b1["headline"] == "controller: the roll's status line is wrong"
        assert b1["body"] == ["  new first line", "", "second"]
        assert (b1["evidence"], b1["author"]) == ("read", "code-reviewer, P3 r2")
        assert (b1["id"], b1["kind"], b1["by"]) == ("B1", "defect", BY)
        assert not (slice_dir / "close-out.md").exists()
        # the rest, the same way: the entry is what an append of it would be
        code, out, err = _amend(slice_dir, "B1", "--consequence", "an  operator misreads",
                                "--proposal", "Card it:\n a design.", "--severity", "NIT")
        assert code == 0, err
        assert out == "### B1 — controller: the roll's status line is wrong · nit\n"
        run_cli("append", slice_dir, *with_flags(
            DEFECT, headline="controller: the roll's status line is wrong",
            body="  new first line\n\nsecond", provenance="read — code-reviewer, P3 r2",
            consequence="an operator misreads", proposal="Card it: a design.",
            severity="nit", by=BY))                                                 # B2
        b1, b2 = entry_of(slice_dir, "B1"), entry_of(slice_dir, "B2")
        assert b1["created_at"] <= b2["created_at"]
        assert [n["history"] for n in b1["notes"]] == ["amend", "amend"]
        assert {**b1, "id": "B2", "created_at": b2["created_at"], "notes": []} == b2
        # a defect owes no proposal: an empty one takes it off
        assert _amend(slice_dir, "B1", "--proposal", "")[0] == 0
        assert entry_of(slice_dir, "B1")["proposal"] is None
        # the Python API is the same call, and anyone amends: --by replaces the author
        assert close_out_edits.amend_entry(slice_dir, "B1", amended_by="w", note="n",
                                           headline="h") == "### B1 — h · nit"
        assert entry_of(slice_dir, "B1")["headline"] == "h"
        assert _amend(slice_dir, "B1", "--severity", "minor", by="wrap-up")[0] == 0
        assert entry_of(slice_dir, "B1")["by"] == "wrap-up"
        # a struck entry is settled: a note adds to it
        close_out_edits.strike_entry(slice_dir, "B1", "fixed")
        _amend_refused(slice_dir, "B1", ["--headline", "x"], "B1 is struck")


def _amend_notes(slice_dir, eid):
    return [n for n in entry_of(slice_dir, eid)["notes"] if n.get("history") == "amend"]


def test_every_amend_leaves_who_why_and_what_stood_there():
    """AIWF-323: whole bodies, options and authors were overwritten, and put back
    by hand."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, body="one\n\n  two"), "--by", BY)
        # neither may be left out
        for drop, flag in ((0, "--amended-by"), (2, "--note")):
            code, _, err = run_cli("amend", slice_dir, "B1", *AMENDS[:drop],
                                   *AMENDS[drop + 2:], "--headline", "x")
            assert code == 2 and f"required: {flag}" in err, err
        for flag, says in (("--amended-by", "amend needs --amended-by"),
                           ("--note", "amend needs a --note")):
            code, _, err = run_cli("amend", slice_dir, "B1", "--headline", "x",
                                   *with_flags(AMENDS, **{flag[2:]: " "}))
            assert code == 2 and says in err, err
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "not owed", date="2026-12-01")
        code, _, err = run_cli(
            "amend", slice_dir, "B1", "--amended-by", " the  wrap-up", "--note", "-",
            "--headline", "controller: the roll is wrong", "--body", "three",
            "--proposal", "Card it.", "--severity", "minor", "--provenance", "read — P4",
            "--date", "2026-12-02", stdin="the log says so\nand the code\n")
        assert code == 0, err
        b1 = entry_of(slice_dir, "B1")
        # the author stays the author; the amend stands after the note it came after
        assert b1["by"] == BY and [n.get("history") for n in b1["notes"]] == [None, "amend"]
        assert b1["notes"][1] == {
            "by": "the wrap-up", "date": "2026-12-02", "history": "amend",
            "text": ["amended (headline, body, proposal, provenance, severity): the log "
                     "says so", "and the code",
                     "", "headline — was: controller: the status line is wrong",
                     "", "body — was:", "", "one", "", "  two",
                     "", "proposal — was: —",
                     "", "provenance — was: witnessed — code-reviewer, P3 r1",
                     "", "severity — was: —"]}
        # `show` and the record have it
        for text in (close_out_document.show_view(slice_dir, ["B1"]),
                     (close_out_document.render_report(slice_dir),
                      (slice_dir / "close-out-record.md").read_text())[1]):
            assert "body — was:\n\none\n\n  two\n\nproposal — was: —" in text, text
        # --by corrects the author, and says who it was
        assert _amend(slice_dir, "B1", by="code-writer P3")[0] == 0
        assert _amend_notes(slice_dir, "B1")[-1]["text"] == [
            "amended (by): it read wrong", "", f"by — was: {BY}"]
        # one that changes nothing leaves nothing
        _amend_refused(slice_dir, "B1", ["--severity", "minor"], "amend changes nothing",
                       by=None)
        _amend_refused(slice_dir, "B1", [], "amend needs a field to replace", by=None)


def test_amend_keeps_the_option_lines_it_replaces():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DECISION, "--by", BY)                         # D1
        code, _, err = _amend(slice_dir, "D1", "--option", "Keep it", "a yearly bill",
                              "--option", "Drop it", "--recommend", "Drop it")
        assert code == 0, err
        assert _amend_notes(slice_dir, "D1")[0]["text"] == [
            "amended (options, recommend): it read wrong",
            "", "options — was:", "",
            "- **Keep it** (recommended): nothing changes",
            "- **Change it**: costs a release",
            "", "recommend — was: Keep it"]
        # one passage of one option's line: the others are not given again
        code, _, err = _amend(slice_dir, "D1", "--replace", "yearly", "monthly")
        assert code == 0, err
        d1 = entry_of(slice_dir, "D1")
        assert d1["options"] == [{"label": "Keep it", "line": "a monthly bill"},
                                 {"label": "Drop it"}]
        assert d1["recommend"] == "Drop it"
        assert _amend_notes(slice_dir, "D1")[1]["text"] == [
            "amended (options): it read wrong", "",
            "options, a passage — was: yearly", "now: monthly"]
        # a label renamed under the recommendation: checked as append checks it
        _amend_refused(slice_dir, "D1", ["--replace", "Drop it", "Remove it"],
                       "--recommend 'Drop it' names no --option")
        assert _amend(slice_dir, "D1", "--replace", "Drop it", "Remove it",
                      "--recommend", "Remove it")[0] == 0


def test_amend_replace_changes_the_one_passage_and_is_refused_on_none_or_two():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        run_repo(slice_dir)
        close_out_store.init_report(slice_dir)
        body = "12 of 40 runs failed.\n\n  12 of  41\nwere aaa."
        run_cli("append", slice_dir, *with_flags(
            DEFECT, body=body, consequence="12 runs fail", proposal="Card it: a design."),
            "--by", BY)                                                             # B1
        code, out, err = _amend(slice_dir, "B1", "--replace", "12 of 40", "14 of 40",
                                "--replace", "runs fail", "runs in 40 fail")
        # each pair in a field of its own, and `runs fail` is the body's too
        assert code == 2 and "`runs fail` stands 2 times in B1 (body, consequence): give " \
            "more of the text" in err, err
        assert _amend_notes(slice_dir, "B1") == []
        code, out, err = _amend(slice_dir, "B1", "--replace", "12 of 40", "14 of 40",
                                "--replace", "12 runs", "14 runs")
        assert code == 0 and out.startswith("### B1 — "), err
        b1 = entry_of(slice_dir, "B1")
        assert b1["body"] == ["14 of 40 runs failed.", "", "  12 of  41", "were aaa."]
        assert b1["consequence"] == "14 runs fail"
        assert _amend_notes(slice_dir, "B1")[0]["text"] == [
            "amended (body, consequence): it read wrong",
            "", "body, a passage — was: 12 of 40", "now: 14 of 40",
            "", "consequence, a passage — was: 12 runs", "now: 14 runs"]
        # a passage over a line break, its whitespace as `show` wrapped it; one taken out
        code, _, err = _amend(slice_dir, "B1", "--replace", "of 41 were", "of 41\nare",
                              "--replace", ": a design", "")
        assert code == 0, err
        b1 = entry_of(slice_dir, "B1")
        assert b1["body"][2:] == ["  12 of 41", "are aaa."]
        assert b1["proposal"] == "Card it."
        assert _amend_notes(slice_dir, "B1")[1]["text"][2:] == [
            "body, a passage — was: of  41", "were", "now: of 41", "are",
            "", "proposal, a passage — was: : a design", "now: (taken out)"]
        close_out_edits.add_note(slice_dir, "B1", "me", "a word of mine")
        restated(slice_dir, "B1", body="as it is told")
        for pair, says in (
                (("nope", "x"), "`nope` is nowhere in B1's headline, body, consequence, "
                                "proposal, provenance, options or check\n"),
                (("a word of mine", "x"), "written again with `note --replaces`"),
                (("as it is told", "x"), "the restatement is written again with `restate`"),
                (("aa", "b"), "`aa` stands 2 times"),            # overlapping
                ((" ", "x"), "--replace needs OLD"),
                (("aaa", "aaa"), "amend changes nothing on B1"),
                (("14 runs fail", " "), "--consequence needs text")):
            _amend_refused(slice_dir, "B1", ["--replace", *pair], says)
        # a field is given whole or in a passage
        _amend_refused(slice_dir, "B1", ["--replace", "aaa", "b", "--body", "c"],
                       "a passage of the body, which this call also gives whole")
        # what a passage makes of a field is checked as the field is
        _amend_refused(slice_dir, "B1", ["--replace", "Card it.", "x" * 301],
                       "--proposal is")
        run_cli("append", slice_dir, *ACTION, "--check", "file ../PilotApp:x")      # A1
        _amend_refused(slice_dir, "A1", ["--replace", "../PilotApp", "PilotApp"],
                       "here `../PilotApp`")
        assert _amend(slice_dir, "A1", "--replace", "PilotApp:x", "PilotApp:y")[0] == 0
        assert entry_of(slice_dir, "A1")["check"] == "file ../PilotApp:y"
        assert _amend(slice_dir, "B1", "--replace", "witnessed", "read")[0] == 0
        b1 = entry_of(slice_dir, "B1")
        assert (b1["evidence"], b1["author"]) == ("read", "code-reviewer, P3 r1")


def test_a_note_is_replaced_and_its_old_text_stays_as_history():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        note = ("note", slice_dir, "B1", "--by", "code-writer P4")
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "resolved by P3\nre-run green",
                                 date="2026-12-01")
        assert _amend(slice_dir, "B1", "--severity", "nit")[0] == 0
        close_out_edits.relabel_entry(slice_dir, "B1", "wrap-up", "one edit after all",
                                      labels={"fix": "one-edit"})
        code, out, err = run_cli(*note, "--text", "resolved by P4", "--replaces",
                                 "by P3", "--date", "2026-12-03")
        assert (code, out) == (0, "B1 noted, the note before it kept as history\n"), err
        notes = entry_of(slice_dir, "B1")["notes"]
        # the old one in its place, its writer and date kept; the new one last
        assert [n.get("history") for n in notes] == ["note", "amend", None, None]
        assert notes[0] == {"by": "consult 1", "date": "2026-12-01", "history": "note",
                            "text": ["note replaced by code-writer P4, 2026-12-03 — was: "
                                     "resolved by P3", "re-run green"]}
        assert notes[3] == {"by": "code-writer P4", "date": "2026-12-03",
                            "text": ["resolved by P4"]}
        close_out_edits.add_note(slice_dir, "B1", "me", "resolved twice")
        before = _files(slice_dir)
        for passage, says in (("by P3", "holds `by P3` but the tool's own record"),
                              ("one edit after all", "but the tool's own record"),
                              ("nope", "no note of B1 holds `nope`\n"),
                              ("resolved", "2 notes of B1 hold `resolved`"),
                              (" ", "--replaces needs a passage")):
            code, _, err = run_cli(*note, "--text", "t", "--replaces", passage)
            assert code == 2 and says in err, (passage, err)
        code, _, err = run_cli(*note, "--text", "resolved by P4", "--replaces", "by P4")
        assert code == 2 and "note changes nothing on B1" in err, err
        code, _, err = run_cli(*note, "--text", "t", "--replaces", "x", "--left")
        assert code == 2 and "not allowed with" in err, err
        assert _files(slice_dir) == before


def test_amend_runs_appends_checks_on_the_entry_as_it_would_be():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT, "--by", BY)                           # B1
        assert _amend(slice_dir, "B1", "--impact", "degraded")[0] == 0
        # the Consequence against the impact, either way round — which relabel skips
        _amend_refused(slice_dir, "B1", ["--consequence", "none"],
                       "--impact degraded over a --consequence that opens with none")
        _amend_refused(slice_dir, "B1", ["--impact", "none", "--signal", "none"],
                       "--impact none over a --consequence that is not none")
        _amend_refused(slice_dir, "B1", ["--signal", "none"],
                       "--signal none with --impact degraded")
        code, _, err = _amend(slice_dir, "B1", "--consequence", "none", "--impact", "none",
                              "--signal", "none")
        assert code == 0, err
        _amend_refused(slice_dir, "B1", ["--signal", "loud"], "--signal loud with --impact none")
        # a field append requires is not emptied
        for flag in ("--headline", "--body", "--consequence"):
            _amend_refused(slice_dir, "B1", [flag, " \n "], f"{flag} needs text")
        # a label of the other family, and a for naming no slice still to run
        _amend_refused(slice_dir, "B1", ["--benefit", "user"],
                       "--benefit: not a label of a defect")
        _amend_refused(slice_dir, "B1", ["--for", "002"],
                       "--for 002: slice 002 is no longer to run")
        run_cli("append", slice_dir, *IMPROVEMENT, "--by", BY)                      # I1
        _amend_refused(slice_dir, "I1", ["--trigger", "fault"],
                       "--trigger: not a label of an improvement")
        # an action and an improvement keep their proposal, a decision its options
        run_cli("append", slice_dir, *ACTION, "--by", BY)                           # A1
        run_cli("append", slice_dir, *DECISION, "--by", BY)                         # D1
        for eid, article in (("A1", "an action"), ("I1", "an improvement")):
            for empty in ("", " \n "):
                _amend_refused(slice_dir, eid, ["--proposal", empty],
                               f"Error: {article} needs --proposal: what you would do "
                               "about it and why, in a sentence or two")
        _amend_refused(slice_dir, "D1", ["--option", "Only one"],
                       "a decision puts two options or more")
        _amend_refused(slice_dir, "D1", ["--recommend", "Drop"], "names no --option")
        _amend_refused(slice_dir, "D1", ["--proposal", "Keep."],
                       "a decision takes no --proposal")
        assert _amend(slice_dir, "D1", "--option", "A", "--option", "B", "--recommend",
                      "B")[0] == 0
        assert entry_of(slice_dir, "D1")["options"] == [{"label": "A"}, {"label": "B"}]
        _amend_refused(slice_dir, "A1", ["--due", "never"], "invalid choice")
        assert _amend(slice_dir, "A1", "--due", "test", "--check", "manual")[0] == 0
        assert (entry_of(slice_dir, "A1")["due"], entry_of(slice_dir, "A1")["check"]) == \
            ("test", "manual")
        assert _amend(slice_dir, "A1", "--check", "")[0] == 0
        assert "check" not in entry_of(slice_dir, "A1")
        # every refusal in one error
        err = _amend_refused(slice_dir, "A1", ["--proposal", "", "--benefit", "user"],
                             "--benefit: not a label", "an action needs --proposal")
        assert err.count("Error:") == 1


def test_amend_merges_the_labels_over_the_entrys_and_for_none_clears_for():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}), "--by", BY)
        code, _, err = _amend(slice_dir, "B1", "--fix", "one-edit", "--area", "Plain")
        assert code == 0, err
        b1 = entry_of(slice_dir, "B1")
        assert b1["labels"] == {"trigger": "ordinary-condition", "impact": "broken",
                                "signal": "silent", "fix": "one-edit", "area": "plain",
                                "repo": "KubeCoder", "for": "012"}
        assert list(b1["labels"]) == [k for k in close_out_labels.LABELS if k in b1["labels"]]
        assert b1["notes"][0]["text"] == [
            "amended (labels): it read wrong", "",
            "labels — fix: design → one-edit, area: sensitive → plain"]
        assert _amend(slice_dir, "B1", "--for", "none")[0] == 0
        assert "for" not in entry_of(slice_dir, "B1")["labels"]
        _amend_refused(slice_dir, "B1", ["--for", "NONE"], "amend changes nothing on B1")
        # a given for is written as the folder's number
        assert _amend(slice_dir, "B1", "--for", "31")[0] == 0
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "031"
        # the CLI documents the clearing value
        _, subs = close_out.build_parser()
        assert "--for none clears it" in " ".join(subs["amend"].format_help().split())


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
