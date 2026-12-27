"""Tests for close_out_wrap_up — the wrap-up's proposals, requests, restatements and marks, and
what becomes of them where the wrap-up is left out of the landing.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_wrap_up.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_document  # noqa: E402
import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
from testkit_close_out import (  # noqa: E402
    DEFECT,
    EASY,
    T1,
    T2,
    WORD,
    WU,
    _amend,
    _clear,
    _every_place,
    _ids,
    _owing_report,
    answer,
    clock,
    entry_of,
    make_slice,
    places,
    report,
    restated,
    route_of,
    run_cli,
    store,
    with_flags,
)

# -- the wrap-up's marks ------------------------------------------------------

def test_a_card_request_and_leave_mark_the_entry_and_the_card_is_its_proposal():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                  # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, fix="one-edit",
                                                 area="plain"))                 # B2
        close_out_wrap_up.propose_entry(slice_dir, "B1", "code-reviewer, P3 r1",
                                        "Close it: it needs a fault.", date="2026-09-30")
        # a card request is the section Agree files: the entry restated first
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", "wrap-up", "--card",
                               "--text", "Card it.")
        assert code == 2 and "B1 is not restated" in err and "`restate` it first" in err
        restated(slice_dir, "B1")
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", "wrap-up", "--card",
                                 "--text", "reached on every restart;\nneeds a design",
                                 "--date", "2026-09-30")
        assert code == 0, err
        assert out.strip() == "**Proposal:** reached on every restart; needs a design"
        b1 = entry_of(slice_dir, "B1")
        assert b1["wrap_up"] == {
            "outcome": "card", "by": "wrap-up", "date": "2026-09-30",
            "text": ["reached on every restart;", "needs a design"]}
        # the card request is the entry's proposal; the one it replaced is a note
        assert b1["proposal"] == "reached on every restart; needs a design"
        assert b1["notes"] == [{"by": "wrap-up", "date": "2026-09-30",
                                "text": ["proposal replaced — was: Close it: it needs a "
                                         "fault."], "history": "proposal"}]
        code, out, err = run_cli("note", slice_dir, "B2", "--by", "wrap-up", "--left",
                                 "--text", "the path is dead code", "--date", "2026-09-30")
        assert code == 0, err
        assert out.strip() == "wrap-up, 2026-09-30 — looked and left it: the path is dead code"
        assert entry_of(slice_dir, "B2")["proposal"] is None
        assert entry_of(slice_dir, "B2")["notes"] == []
        assert route_of(slice_dir, "B1") == ("card:wrap-up",
                                             "card request — the wrap-up asks for a card")
        assert route_of(slice_dir, "B2") == ("closed:left",
                                             "closed — the wrap-up looked and left it")
        assert places(slice_dir) == {"Card requests": ["B1"], "Closed": ["B2"]}
        # a card request's mark is `propose --card`: a left mark would replace it and
        # close the entry, so it is refused and the store is unchanged
        code, _, err = run_cli("note", slice_dir, "B1", "--by", "wrap-up", "--left",
                               "--text", "not likely")
        assert code == 2 and "B1 is a card request" in err and "`propose --card`" in err
        assert entry_of(slice_dir, "B1")["wrap_up"] == b1["wrap_up"]
        assert entry_of(slice_dir, "B1")["notes"] == b1["notes"]
        # a second mark replaces the first, which stays as a history note
        restated(slice_dir, "B2")
        close_out_wrap_up.propose_entry(slice_dir, "B2", "wrap-up", "the path is live after all",
                                        date="2026-10-01", mark="card")
        b2 = entry_of(slice_dir, "B2")
        assert b2["wrap_up"]["outcome"] == "card"
        assert b2["notes"][-1] == {"by": "wrap-up", "date": "2026-09-30",
                                   "text": ["looked and left it: the path is dead code"],
                                   "history": "wrap-up"}
        # the marks are among the notes of the full view
        shown = close_out_document.show_view(slice_dir, ["B1", "B2"])
        assert "wrap-up, 2026-10-01 — asks for a card: the path is live after all" in shown
        assert "wrap-up, 2026-09-30 — looked and left it: the path is dead code" in shown
        # a struck entry takes no mark
        close_out_edits.strike_entry(slice_dir, "B2", "gone")
        code, _, err = run_cli("note", slice_dir, "B2", "--by", "w", "--left", "--text", "t")
        assert code == 2 and "struck" in err
        code, _, err = run_cli("propose", slice_dir, "B2", "--by", "w", "--card",
                               "--text", "t")
        assert code == 2 and "struck" in err


def test_propose_sets_the_proposal_and_keeps_the_one_it_replaces():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                   # B1
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", "code-reviewer",
                                 "--text", "-", "--date", "2026-10-02",
                                 stdin="Card it:\n  the fix needs a design.\n")
        assert code == 0, err
        assert out.strip() == "**Proposal:** Card it: the fix needs a design."
        b1 = entry_of(slice_dir, "B1")
        assert b1["proposal"] == "Card it: the fix needs a design." and b1["notes"] == []
        line = close_out_wrap_up.propose_entry(slice_dir, "B1", " wrap-up ", "Fix now: one edit.",
                                               date="2026-10-02")
        assert line == "**Proposal:** Fix now: one edit."
        b1 = entry_of(slice_dir, "B1")
        assert b1["proposal"] == "Fix now: one edit."
        assert b1["notes"] == [{"by": "wrap-up", "date": "2026-10-02",
                                "text": ["proposal replaced — was: Card it: the fix needs "
                                         "a design."], "history": "proposal"}]
        # the same proposal again replaces nothing
        close_out_wrap_up.propose_entry(slice_dir, "B1", "wrap-up", "Fix now:  one edit.")
        assert len(entry_of(slice_dir, "B1")["notes"]) == 1
        for eid, by, text, needle in (("B1", "w", " ", "a proposal needs --text"),
                                      ("B1", " ", "t", "a proposal needs --by"),
                                      ("B9", "w", "t", "no entry B9")):
            code, _, err = run_cli("propose", slice_dir, eid, "--by", by, "--text", text)
            assert code == 2 and needle in err, err
        close_out_edits.strike_entry(slice_dir, "B1", "fixed")
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", "w", "--text", "t")
        assert code == 2 and "B1 is struck — a struck entry is settled" in err
        assert entry_of(slice_dir, "B1")["proposal"] == "Fix now: one edit."


WORD_ROUTE = ("operator:word", "to you — the wrap-up asks for your word on its edit")


def test_a_word_request_brings_the_entry_to_the_operator_whatever_the_table_said():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *EASY)                                      # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))       # B2
        assert route_of(slice_dir, "B1")[0] == "wrap-up:fix"
        assert route_of(slice_dir, "B2")[0].startswith("closed:")
        restated(slice_dir, "B1")
        restated(slice_dir, "B2")
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--word", "--text",
                                 "-", "--date", "2026-10-24", stdin=WORD + "\n")
        assert code == 0, err
        assert out == f"**Proposal:** {WORD}\n"
        close_out_wrap_up.propose_entry(slice_dir, "B2", WU, WORD, date="2026-10-24", mark="word")
        b1 = entry_of(slice_dir, "B1")
        assert b1["wrap_up"] == {"outcome": "word", "by": WU, "date": "2026-10-24",
                                 "text": [WORD]}
        # its words are the proposal the operator's assent executes
        assert b1["proposal"] == WORD and "proposed" not in b1
        for eid in ("B1", "B2"):
            assert route_of(slice_dir, eid) == WORD_ROUTE
        assert places(slice_dir) == {"Comes to you": ["B1", "B2"]}
        counts = close_out_worklist.entry_counts(slice_dir)
        assert (counts["to you"], counts["wrap-up"], counts["closed"],
                counts[close_out_worklist.NO_PROPOSAL]) == (2, 0, 0, 0)
        assert close_out_worklist.counts_line(counts).startswith(
            "to you 2 · card requests 0 · wrap-up 0 · unlabelled 0 · closed 0")
        # a marked entry waits for nothing
        assert close_out_worklist.worklist(slice_dir) == []
        assert f"**Route:** {WORD_ROUTE[1]}" in close_out_document.show_view(slice_dir, ["B1"])
        # the document asks for the word as the proposal of a decision
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        assert doc.count(f"```decision id=B1\nproposal: {asks_document.scalar(WORD)}\n```") \
            == 1
        assert close_out.verb_usage("propose").splitlines()[0] == (
            "close_out.py propose <close-out.md> <id> --by BY --text TEXT [--card | --word] "
            "[--date DATE]")


def test_restate_gives_the_section_and_the_record_keeps_the_authors_text():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="minor",
                                                 trigger="normal-use"))       # B1
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "not owed as a phase",
                                 date="2026-10-31")
        restate = ("restate", slice_dir, "B1", "--by", WU, "--date", "2026-10-31")
        code, out, err = run_cli(
            *restate, "--headline", "Card it: the status line is wrong after every restart",
            "--body", "-", "--consequence", "every operator reads a wrong status",
            "--provenance", "witnessed — wrap-up, on abc1234",
            stdin="How it is reached:\n\n- a restart\n- any reload\n")
        assert code == 0, err
        assert out == "## Card it: the status line is wrong after every restart\n"
        b1 = entry_of(slice_dir, "B1")
        assert b1["restated"] == {
            "by": WU, "date": "2026-10-31",
            "headline": "Card it: the status line is wrong after every restart",
            "body": ["How it is reached:", "", "- a restart", "- any reload"],
            "consequence": "every operator reads a wrong status",
            "evidence": "witnessed", "author": "wrap-up, on abc1234"}
        # the author's own text is untouched
        assert b1["headline"] == "controller: the status line is wrong"
        assert b1["body"] == ["the body"] and b1["notes"][0]["by"] == "consult 1"
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--card", "--text",
                                 "Card it in KubeCoder, as the section says.",
                                 "--date", "2026-10-31")
        assert code == 0, err
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        # the section is the restatement, told once: no note, no author's text
        assert ("## Card it: the status line is wrong after every restart\n\n"
                "How it is reached:\n\n- a restart\n- any reload\n\n"
                "**Consequence:** every operator reads a wrong status\n\n"
                "**Provenance:** witnessed — wrap-up, on abc1234\n\n"
                "```decision id=B1\nproposal: Card it in KubeCoder, as the section says.\n"
                "```") in doc
        for gone in ("the body", "not owed as a phase", "controller: the status line"):
            assert gone not in doc, gone
        # the record keeps the trail under the heading the document asked it by
        record = (slice_dir / "close-out-record.md").read_text()
        assert ("### B1 — Card it: the status line is wrong after every restart · minor\n\n"
                "**As its author wrote it:** controller: the status line is wrong\n\n"
                "the body\n\n**Consequence:** an operator reads a wrong status\n\n"
                "**Provenance:** witnessed — code-reviewer, P3 r1\n\n"
                "**consult 1, 2026-10-31.** not owed as a phase\n\n"
                "**wrap-up, 2026-10-31.** asks for a card: Card it in KubeCoder, as the "
                "section says.") in record
        # the card an agreed card request files: the section's heading, then its body
        code, out, err = run_cli("show", slice_dir, "B1", "--card")
        assert code == 0, err
        assert out == ("Card it: the status line is wrong after every restart\n\n"
                       "How it is reached:\n\n- a restart\n- any reload\n\n"
                       "**Consequence:** every operator reads a wrong status\n\n"
                       "**Provenance:** witnessed — wrap-up, on abc1234\n")
        code, _, err = run_cli("show", slice_dir, "--card")
        assert code == 2 and "names the entries" in err
        # the full view shows both, the restatement first
        shown = close_out_document.show_view(slice_dir, ["B1"])
        assert shown.startswith(
            "### B1 — controller: the status line is wrong · minor\n\n"
            "**Restated** (wrap-up, 2026-10-31): Card it: the status line is wrong after "
            "every restart\n\nHow it is reached:")
        assert "**As its author wrote it:**\n\nthe body\n\n" in shown
        # a second restatement replaces the first, kept as history; the same again
        # adds nothing
        close_out_wrap_up.restate_entry(slice_dir, "B1", WU, "Card it: the status line",
                                        "the new story", date="2026-11-01")
        b1 = entry_of(slice_dir, "B1")
        assert b1["restated"]["headline"] == "Card it: the status line"
        assert b1["restated"]["consequence"] == "every operator reads a wrong status"
        assert b1["notes"][-1] == {
            "by": WU, "date": "2026-11-01",
            "text": ["restatement replaced — was: Card it: the status line is wrong after "
                     "every restart", "", "How it is reached:", "", "- a restart",
                     "- any reload"], "history": "restated"}
        close_out_wrap_up.restate_entry(slice_dir, "B1", WU, "Card it: the status line",
                                        "the new story", date="2026-11-02")
        assert len(entry_of(slice_dir, "B1")["notes"]) == len(b1["notes"])
        # the consequence and the provenance it does not give are the first
        # restatement's, kept
        close_out_document.render_report(slice_dir)
        assert ("the new story\n\n**Consequence:** every operator reads a wrong status\n\n"
                "**Provenance:** witnessed — wrap-up, on abc1234") in report(slice_dir)
        # refused: no headline, no body, a line cited by its number, a struck entry
        for argv, says in [
            (("--headline", " ", "--body", "b"), "needs --headline"),
            (("--headline", "h", "--body", " "), "needs --body"),
            (("--headline", "h", "--body", "see close_out.py:12"), "cites a line"),
            (("--headline", "h", "--body", "b", "--by", " "), "needs --by"),
        ]:
            code, _, err = run_cli(*restate, *argv)
            assert code == 2 and says in err, (argv, err)
        close_out_edits.strike_entry(slice_dir, "B1", "gone")
        code, _, err = run_cli(*restate, "--headline", "h", "--body", "b")
        assert code == 2 and "B1 is struck" in err


def test_a_second_restate_keeps_the_first_ones_consequence_and_provenance():
    """KubeCoder slice 254's T1: a shorter second restate, forced by the
    word limit, brought back a Consequence and a Provenance the facts had
    already disproved. A restate that leaves either out keeps the
    restatement before's, and says which it kept; with none before, the
    section's lines are the author's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        run_cli("append", slice_dir, *DEFECT)                                    # B2

        def restate(eid, *argv):
            return run_cli("restate", slice_dir, eid, "--by", WU, "--headline", "Card it",
                           "--date", "2026-11-15", *argv)

        code, out, err = restate("B1", "--body", "the first story",
                                 "--consequence", "nobody reads a wrong status: fixed since",
                                 "--provenance", "read — wrap-up, on abc1234")
        assert (code, out) == (0, "## Card it\n"), err
        code, out, err = restate("B1", "--body", "shorter")
        assert code == 0, err
        assert out.splitlines()[:2] == [
            "## Card it",
            "kept the previous restatement's Consequence and Provenance, which this call "
            "leaves out; give --consequence or --provenance to replace them"]
        b1 = entry_of(slice_dir, "B1")
        assert b1["restated"] == {
            "by": WU, "date": "2026-11-15", "headline": "Card it", "body": ["shorter"],
            "consequence": "nobody reads a wrong status: fixed since",
            "evidence": "read", "author": "wrap-up, on abc1234"}
        assert b1["notes"][-1]["text"] == [
            "restatement replaced — was: Card it", "", "the first story"]
        assert close_out_document.card_view(slice_dir, ["B1"]) == (
            "Card it\n\nshorter\n\n**Consequence:** nobody reads a wrong status: fixed "
            "since\n\n**Provenance:** read — wrap-up, on abc1234")
        # one given, the other kept
        code, out, err = restate("B1", "--body", "shorter", "--consequence", "a wrong status")
        assert code == 0, err
        assert out.splitlines()[1] == (
            "kept the previous restatement's Provenance, which this call leaves out; give "
            "--provenance to replace it")
        b1 = entry_of(slice_dir, "B1")["restated"]
        assert (b1["consequence"], b1["evidence"], b1["author"]) == (
            "a wrong status", "read", "wrap-up, on abc1234")
        # both given: nothing kept
        code, out, err = restate("B1", "--body", "shorter", "--consequence", "a wrong status",
                                 "--provenance", "witnessed — wrap-up, on def5678")
        assert code == 0 and "kept" not in out, err
        assert entry_of(slice_dir, "B1")["restated"]["author"] == "wrap-up, on def5678"
        # a first restatement keeps nothing: the section's lines are the author's
        code, out, err = restate("B2", "--body", "the story")
        assert code == 0 and "kept" not in out, err
        assert "consequence" not in entry_of(slice_dir, "B2")["restated"]
        assert close_out_document.card_view(slice_dir, ["B2"]) == (
            "Card it\n\nthe story\n\n**Consequence:** an operator reads a wrong status\n\n"
            "**Provenance:** witnessed — code-reviewer, P3 r1")


# -- a wrap-up left out of the landing ----------------------------------------

def test_a_wrap_up_left_out_of_the_landing_leaves_each_entry_saying_what_it_did():
    """Slice 031 (AIWF-143): the wrap-up fixed five entries, its landing was
    dropped, the store went back to before it, and each read "Not reached…
    nobody has looked at it since its author". The run loop notes on each
    entry the wrap-up was given what it did there and why it was left out,
    and the document says so in place of that lead."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _every_place(tmp)
        before = (slice_dir / "close-out.json").read_text()
        waits = [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)]
        # what the wrap-up did: B6 fixed in a commit, B1 looked at; D1 untouched
        close_out_edits.strike_entry(slice_dir, "B6", "Fixed in KubeCoder c0ffee1: the line",
                                     by="wrap-up", commit="c0ffee1", date="2026-08-14")
        close_out_wrap_up.leave_entry(slice_dir, "B1", "wrap-up", "Vetted. The claim holds.",
                                      date="2026-08-14")
        left = store(slice_dir)
        # the store taken back
        (slice_dir / "close-out.json").write_text(before)
        reason = ("the doc gate is red with its commits on two runs and green without "
                  "them (output in doc_gate_r2.log)")
        noted = close_out_wrap_up.wrap_up_dropped(slice_dir, ["B1", "B6", "D1", "E9"], left, reason,
                                                  "phase/007-wrap-up", date="2026-08-15")
        assert noted == ["B1", "B6", "D1"], "an id in neither store is passed over"
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        assert "Not reached" not in doc
        assert ("**Reached, not landed.** The table gave this entry to the wrap-up (fix "
                "within its bar, or ask for a card). The wrap-up reached this entry and "
                "fixed it in `c0ffee1`, and was left out of the landing: the doc gate is "
                "red with its commits on two runs and green without them (output in "
                "doc_gate_r2.log). What it committed stays on `phase/007-wrap-up`, "
                "unmerged, and the entry is back as it stood before the wrap-up.\n\n"
                "In its words: Fixed in KubeCoder c0ffee1: the line\n\nthe body") in doc
        assert ("**Reached, not landed.** The wrap-up reached this entry and looked at "
                "it, and was left out of the landing: the doc gate is red with its "
                "commits on two runs and green without them (output in doc_gate_r2.log)."
                " The entry is back as it stood before the wrap-up.\n\nIn its words: "
                "Vetted. The claim holds.\n\nthe body") in doc
        assert ("**Not landed.** The wrap-up left no mark on this entry before it was "
                "left out of the landing: the doc gate is red") in doc
        # the record keeps it as the run loop's note
        record = (slice_dir / "close-out-record.md").read_text()
        assert ("**the run loop, 2026-08-15.** The wrap-up reached this entry and fixed "
                "it in `c0ffee1`") in record
        # a history note: nobody's finding, so nothing waits that did not before
        assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == waits
        assert entry_of(slice_dir, "B6")["notes"][-1]["history"] == close_out_entry.DROPPED


def test_a_left_out_wrap_up_is_noted_on_every_entry_it_changed_given_it_or_not():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for _ in range(3):
            run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))   # B5, B6, B7
        assert not {"B5", "B6", "B7"} & {e["id"] for e, _ in close_out_worklist.worklist(slice_dir)}
        before = (slice_dir / "close-out.json").read_text()
        close_out_edits.strike_entry(slice_dir, "B5", "resolved by P4", by=WU)
        close_out_edits.relabel_entry(slice_dir, "B6", WU, "it is one edit",
                                      labels={"fix": "one-edit"})
        _clear(slice_dir, "B2", "push", "nothing of it is new")
        assert _amend(slice_dir, "A1", "--check", "env STAGE_KEY")[0] == 0
        run_cli("append", slice_dir, *DEFECT)                                    # B8, its own
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(before)
        assert close_out_wrap_up.wrap_up_dropped(slice_dir, ["B4", "B1"], left, "it timed out") == \
            ["B4", "B1", "B2", "A1", "B5", "B6"]
        notes = {e["id"]: e["notes"] for e in store(slice_dir)["entries"]}
        assert notes["B3"] == notes["B7"] == notes["I1"] == []
        for eid, did in (("B5", "struck it"), ("B6", "relabelled it (fix: design → one-edit)"),
                         ("B2", "cleared it for the push"), ("A1", "amended it")):
            note, = notes[eid]
            assert note["history"] == close_out_entry.DROPPED and note["reached"], eid
            assert note["text"][0].startswith(f"The wrap-up reached this entry and {did}, and "
                                              "was left out"), (eid, note["text"])
        assert "In its words: nothing of it is new" in notes["B2"][0]["text"]
        assert not notes["B4"][0]["reached"] and not notes["B1"][0]["reached"]
        # what it cleared is owed again, and the note says that it had
        assert notes["B2"][0]["cleared"] == ["push"]
        assert not any("cleared" in notes[eid][0] for eid in ("B4", "B5", "B6", "A1"))
        assert "B2" in _ids(close_out_worklist.owed_before_push(slice_dir))


def test_restore_wrap_up_writes_brings_its_work_back_over_no_ruling():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for _ in range(3):
            run_cli("append", slice_dir, *EASY)                               # B1–B3
        before = store(slice_dir)
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", by=WU, commit="w1" + "0" * 38)
        close_out_edits.strike_entry(slice_dir, "B2", "fixed", by=WU, commit="w2" + "0" * 38)
        restated(slice_dir, "B3", headline="the card", body="its text")
        close_out_wrap_up.propose_entry(slice_dir, "B3", WU, "Card it.", mark="card")
        close_out_store.append_entry(slice_dir, "event", "the wrap-up's own", "b",
                                     consequence="none")                            # E1
        left = store(slice_dir)
        # taken back, the rollback's event in E1's place, B2 and B3 ruled since
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out_store.append_entry(slice_dir, "event", "left out", "b", consequence="none")
        answer(slice_dir, "B2", answer="card", by="pvginkel")
        answer(slice_dir, "B3", answer="Agree", by="pvginkel")
        restored = close_out_wrap_up.restore_wrap_up_writes(
            slice_dir, before, left, {"w1" + "0" * 38: "p1" + "0" * 38,
                                      "w2" + "0" * 38: "p2" + "0" * 38},
            "the fixes pass landed its branches", date="2026-11-15")
        assert restored == ["B1", "B2", "B3", "E2"]
        b1, b2, b3 = (entry_of(slice_dir, i) for i in ("B1", "B2", "B3"))
        assert b1["strike"]["commit"] == "p1" + "0" * 38
        assert b1["notes"][-1]["history"] == close_out_entry.LANDED
        assert not b2["strike"] and b2["ruling"]["answer_lines"]["answer"] == "card"
        assert "It had struck the entry — fixed (`p2" in " ".join(b2["notes"][-1]["text"])
        assert b3["restated"]["headline"] == "the card" and not b3.get("wrap_up")
        assert b3["proposal"] == entry_of(slice_dir, "B3")["proposal"] != "Card it."
        # the appended entry comes back under a free id
        e2 = entry_of(slice_dir, "E2")
        assert e2["headline"] == "the wrap-up's own"
        assert entry_of(slice_dir, "E1")["headline"] == "left out"


def test_an_entry_the_wrap_up_appended_comes_back_with_its_own_time():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        before = store(slice_dir)
        with clock(T1):
            close_out_store.append_entry(slice_dir, "event", "the wrap-up's own", "b",
                                         consequence="none")                        # E1
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        with clock(T2):
            close_out_store.append_entry(slice_dir, "event", "left out", "b", consequence="none")
            assert close_out_wrap_up.restore_wrap_up_writes(
                slice_dir, before, left, {}, "the fixes pass landed its branches",
                date="2026-11-16") == ["E2"]
        assert entry_of(slice_dir, "E1")["created_at"] == T2
        assert entry_of(slice_dir, "E2")["created_at"] == T1


def test_an_entry_the_wrap_up_appended_is_live_where_its_fix_was_taken_out():
    """It had struck its own entry by a commit that did not land with the
    others: back with that strike, the defect counts as fixed."""
    gone = "a" * 40
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        before = store(slice_dir)
        run_cli("append", slice_dir, *EASY)                       # B1
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", by=WU, commit=gone)
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        assert close_out_wrap_up.restore_wrap_up_writes(
            slice_dir, before, left, {}, "it landed", dropped=[gone]) == ["B1"]
        assert not entry_of(slice_dir, "B1")["strike"]


def test_a_note_the_left_out_wrap_up_replaced_comes_back_replaced():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "resolved by P3")
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "still there")
        before = store(slice_dir)
        close_out_edits.replace_note(slice_dir, "B1", WU, "not resolved", "by P3")
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        assert close_out_wrap_up.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed") \
            == ["B1"]
        notes = entry_of(slice_dir, "B1")["notes"]
        assert notes[:3] == left["entries"][0]["notes"]
        assert [n.get("history") for n in notes] == ["note", None, None, close_out_entry.LANDED]


def test_a_note_of_anothers_is_neither_the_left_out_wrap_ups_nor_brought_back_twice():
    """Written while the wrap-up worked: it stands in the store without the
    wrap-up's writes and in the store as it left it, among them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "resolved by P3")
        before = store(slice_dir)
        close_out_edits.replace_note(slice_dir, "B1", WU, "not resolved", "by P3")
        close_out_edits.add_note(slice_dir, "B1", "the operator", "seen on dev")
        close_out_edits.add_note(slice_dir, "B1", WU, "it is the page")
        left = store(slice_dir)
        before["entries"][0]["notes"].append(left["entries"][0]["notes"][2])
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out_wrap_up.wrap_up_dropped(slice_dir, ["B1"], left, "it timed out")
        assert close_out_wrap_up.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed") \
            == ["B1"]
        notes = entry_of(slice_dir, "B1")["notes"]
        assert [n.get("history") or n["text"][0] for n in notes] == [
            "note", "seen on dev", close_out_entry.DROPPED, "not resolved", "it is the page",
            close_out_entry.LANDED]
        words = [line for line in notes[2]["text"] if line.startswith("In its words")]
        assert words == ["In its words: not resolved", "In its words: it is the page"]


def test_a_landing_leaves_another_note_where_it_stands():
    """The left-out wrap-up wrote its own note again, and another's stands
    where that one was by now: it is not the note that was replaced. Nor is
    one somebody has written again since themselves."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        close_out_edits.add_note(slice_dir, "B1", WU, "first words")
        close_out_edits.add_note(slice_dir, "B1", "the operator", "seen on dev")
        close_out_edits.replace_note(slice_dir, "B1", WU, "better words", "first")
        left = store(slice_dir)
        before = json.loads(json.dumps(left))
        before["entries"][0]["notes"] = [left["entries"][0]["notes"][1]]
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out_wrap_up.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed")
        assert [n.get("history") or n["text"][0] for n in entry_of(slice_dir, "B1")["notes"]
                ] == ["seen on dev", "note", "better words", close_out_entry.LANDED]

        run_cli("append", slice_dir, *DEFECT)                                       # B2
        close_out_edits.add_note(slice_dir, "B2", "consult 1", "resolved by P3")
        before = store(slice_dir)
        close_out_edits.replace_note(slice_dir, "B2", WU, "not resolved", "by P3")
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out_edits.replace_note(slice_dir, "B2", "the operator", "by hand", "by P3")
        theirs = entry_of(slice_dir, "B2")["notes"]
        close_out_wrap_up.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed")
        assert entry_of(slice_dir, "B2")["notes"][:2] == theirs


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
