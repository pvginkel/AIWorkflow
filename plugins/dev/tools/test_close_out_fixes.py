"""Tests for close_out_fixes — the fixes pass: `fix-now`, `worklist --fixes`, and the driver's
record of what landed.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_fixes.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_fixes  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    DEFECT,
    EASY,
    WORD,
    WU,
    _amend,
    _files,
    _owing_report,
    answer,
    entry_of,
    make_slice,
    report,
    restated,
    run_cli,
    with_flags,
)

# Pilot's note on its ruling of a word request it accepts on the operator's
# standing word (PilotAppSpecs slice 065, P1).
PILOT_NOTE = ("A correction of design/engine-and-sync.md to what was built, which your "
              "standing word lets Pilot accept.")


def _fix_slice(tmp):
    """B1 unruled; B2 and B3 agreed to by the operator; B4 agreed to and
    carried out; B5 a request for the operator's word Pilot agreed to, its
    note citing the operator's standing word, B6 one the operator agreed to;
    B7 deferred."""
    slice_dir = make_slice(tmp)
    close_out_store.init_report(slice_dir)
    for i in range(1, 8):
        code, _, err = run_cli("append", slice_dir, *with_flags(
            EASY, headline=f"controller: defect {i}", proposal=f"fix now: correct {i}"))
        assert code == 0, err
    for eid in ("B5", "B6"):
        restated(slice_dir, eid, headline="say it syncs on start", body=WORD)
        close_out_wrap_up.propose_entry(slice_dir, eid, WU, "edit the page on your word",
                                        mark="word")
    for eid in ("B2", "B3", "B4", "B6"):
        answer(slice_dir, eid, answer="Agree", by="pvginkel")
    answer(slice_dir, "B5", answer="Agree", by="agent", note=PILOT_NOTE)
    answer(slice_dir, "B7", answer="deferred", to="P-12", by="agent")
    close_out_rulings.rule_entry(slice_dir, "B4", "fixed by hand")
    return slice_dir


def test_fix_now_marks_a_ruled_entry_and_refuses_what_is_not_the_passs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        for eid, needle in (("B1", "B1 holds no ruling"),
                            ("B4", "B4's ruling is carried out already: fixed by hand"),
                            ("B5", "Pilot chose its ruling: that edit is made on the "
                                   "operator's own word alone"),
                            ("B7", "B7 is struck")):
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice")
            assert code == 2 and not out and needle in err, (eid, err)
            assert _files(slice_dir) == before
        code, out, err = run_cli("fix-now", slice_dir, "B2", "--by", "run-slice",
                                 "--change", "say 'ready' — the operator's words",
                                 "--date", "2026-11-15")
        assert code == 0, err
        assert out.strip() == ("B2: fix now, marked by run-slice, 2026-11-15 — the "
                               "ruled change: say 'ready' — the operator's words")
        assert entry_of(slice_dir, "B2")["fix_now"] == {
            "by": "run-slice", "date": "2026-11-15",
            "change": "say 'ready' — the operator's words"}
        # the operator's own word on a word request makes it
        assert run_cli("fix-now", slice_dir, "B6", "--by", "run-slice")[0] == 0
        # a second mark replaces the first, kept as history
        assert run_cli("fix-now", slice_dir, "B2", "--by", "run-slice",
                       "--date", "2026-11-16")[0] == 0
        b2 = entry_of(slice_dir, "B2")
        assert b2["fix_now"] == {"by": "run-slice", "date": "2026-11-16"}
        assert b2["notes"][-1]["history"] == close_out_entry.FIX_NOW_HISTORY
        assert "say 'ready'" in b2["notes"][-1]["text"][0]
        # show and the record carry the mark
        assert "**Fix now:** marked by run-slice, 2026-11-16" in close_out_document.show_view(
            slice_dir, ["B2"])


def test_fix_now_standing_takes_pilots_ruling_on_the_operators_standing_word():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        # neither way given, Pilot's ruling of a word request is refused, naming both
        code, _, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice")
        assert code == 2 and "with --standing" in err \
            and "--word asks/<n>-<slug>.md#<block>" in err, err
        # the words quoted from Pilot's note, spaced as the continuation passes them
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--standing", " your  standing word\nlets Pilot accept",
                                 "--date", "2026-11-20")
        assert code == 0, err
        said = ("marked by run-slice, 2026-11-20 — on the operator's standing word, as "
                "Pilot's note says: \"your standing word lets Pilot accept\"")
        assert out.strip() == f"B5: fix now, {said}"
        b5 = entry_of(slice_dir, "B5")
        assert b5["fix_now"] == {"by": "run-slice", "date": "2026-11-20",
                                 "standing": "your standing word lets Pilot accept"}
        assert f"**Fix now:** {said}" in close_out_document.show_view(slice_dir, ["B5"])
        close_out_document.render_report(slice_dir)
        record = (slice_dir / close_out_store.RECORD_NAME).read_text()
        assert f"**Fix now:** {said}" in record
        assert "B5" in [e["id"] for e, _ in close_out_fixes.fixes_worklist(slice_dir)]
        # with the ruled change, the mark says both
        close_out_fixes.fix_now_entry(slice_dir, "B5", "run-slice", change="say it syncs",
                                      standing="your standing word", date="2026-11-20")
        assert close_out_entry._fix_now_text(entry_of(slice_dir, "B5")["fix_now"]).endswith(
            "as Pilot's note says: \"your standing word\" — the ruled change: say it syncs")
        # it stays Pilot's ruling, chosen on the word it was given: signed so
        close_out_rulings.rule_entry(slice_dir, "B5", "corrected the record")
        assert entry_of(slice_dir, "B5")["strike"]["by"] == close_out_entry.PILOT_RULED_BY


def test_fix_now_standing_is_refused_off_pilots_note_and_off_a_pilot_word_ruling():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        # B3, ruled by Pilot with the same note, is no word request
        answer(slice_dir, "B3", answer="Agree", by="agent", note=PILOT_NOTE)
        refusals = (
            ("B5", "your standing word lets Pilot decide",
             "the words of --standing are not in Pilot's note on B5: the standing word is "
             "quoted from Pilot's note"),
            ("B5", "  ", "--standing is empty"),
            ("B6", "your standing word", "--standing is for Pilot's ruling of a request "
             "for the operator's word, and B6's ruling is not one: it would record a "
             "standing word nobody needed"),
            ("B3", "your standing word", "and B3's ruling is not one"),
            ("B1", "your standing word", "B1 holds no ruling"),
        )
        for eid, words, needle in refusals:
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     "--standing", words)
            assert code == 2 and not out and needle in err, (eid, err)
            assert _files(slice_dir) == before
        # Pilot's ruling with no note cites no standing word
        answer(slice_dir, "B5", answer="Agree", by="agent")
        before = _files(slice_dir)
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--standing", "your standing word")
        assert code == 2 and not out, err
        assert "Pilot's ruling of B5 has no note" in err and "--word" in err, err
        assert _files(slice_dir) == before


def _word_document(slice_dir, **answers):
    """A later asks document under the slice folder, written by asks.py — its
    decisions D1–D4 — with the answer lines Pilot writes back into the
    blocks named. Returns the document's path."""
    path = asks.create(slice_dir, "record-corrections", "Record corrections",
                       summary="The design records the edits correct")
    with asks.editing(path) as data:
        for i in range(1, 5):
            asks.append(data, "decision", f"Correct design record {i}",
                        "The record says what was not built.",
                        proposal=f"Correct record {i} to what was built.")
    doc = asks.render_file(path)
    lines = doc.read_text().split("\n")
    for bid, said in answers.items():
        close = lines.index("```", lines.index(f"```decision id={bid}") + 1)
        lines[close:close] = said
    doc.write_text("\n".join(lines))
    return doc


def test_fix_now_word_takes_the_operators_own_answer_from_a_later_asks_document():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        doc = _word_document(slice_dir, D1=["answer: Agree", "by: pvginkel",
                                            "at: 2026-11-21T10:00:00Z"])
        assert doc == slice_dir / "asks" / "1-record-corrections.md"
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--word", "./asks/1-record-corrections.md#D1",
                                 "--date", "2026-11-21")
        assert code == 0, err
        said = ("marked by run-slice, 2026-11-21 — on the operator's answer to "
                "asks/1-record-corrections.md#D1: Agree, by pvginkel")
        assert out.strip() == f"B5: fix now, {said}"
        assert entry_of(slice_dir, "B5")["fix_now"] == {
            "by": "run-slice", "date": "2026-11-21",
            "word": {"ask": "asks/1-record-corrections.md#D1", "answer": "Agree",
                     "by": "pvginkel", "at": "2026-11-21T10:00:00Z"}}
        assert f"**Fix now:** {said}" in close_out_document.show_view(slice_dir, ["B5"])
        assert "B5" in [e["id"] for e, _ in close_out_fixes.fixes_worklist(slice_dir)]
        # what the fix is made on is the operator's own answer: the strike says so
        close_out_fixes.fixes_landed(slice_dir, "B5", "corrected the record")
        assert entry_of(slice_dir, "B5")["strike"]["by"] == close_out_entry.RULED_BY
        # any ruled entry takes it, beside the ruled change; a mark it replaces is
        # history
        close_out_fixes.fix_now_entry(slice_dir, "B2", "run-slice", date="2026-11-20")
        close_out_fixes.fix_now_entry(slice_dir, "B2", "run-slice", change="say 'ready'",
                                      word="asks/1-record-corrections.md#D1", date="2026-11-21")
        b2 = entry_of(slice_dir, "B2")
        assert b2["fix_now"]["word"]["ask"] == "asks/1-record-corrections.md#D1"
        assert close_out_entry._fix_now_text(b2["fix_now"]).endswith(
            "#D1: Agree, by pvginkel — the ruled change: say 'ready'")
        assert b2["notes"][-1]["text"] == [
            "fix now replaced — was: marked by run-slice, 2026-11-20"]


def test_fix_now_word_is_refused_on_anything_but_a_persons_answer_in_an_asks_block():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        _word_document(slice_dir, D1=["answer: Agree", "by: pvginkel"],
                       D2=["answer: Agree", "by: agent"], D3=["answer: Agree"])
        (slice_dir / "asks" / "2-broken.md").write_text("```decision id=D1\nanswer: x\n")
        doc = "asks/1-record-corrections.md"
        refusals = (
            (f"{doc}#D2", "asks/1-record-corrections.md#D2 is answered with by: agent, "
                          "which is Pilot's answer, and the entry asks for the operator's "
                          "word"),
            (f"{doc}#D3", "#D3 is answered with no `by`, which is Pilot's answer"),
            (f"{doc}#D4", "#D4 holds no answer"),
            (f"{doc}#D9", "the document holds no block D9 (it holds D1, D2, D3, D4)"),
            (doc, "names no block"),
            (f"{doc}#", "names no block"),
            ("asks/1-record-corrections.json#D1", "names no asks document"),
            ("close-out.md#B5", "is not in the slice's asks/ folder"),
            ("asks/../close-out.md#B5", "is not in the slice's asks/ folder"),
            ("asks/9-missing.md#D1", "asks/9-missing.md#D1: the document cannot be read"),
            ("asks/2-broken.md#D1", "asks/2-broken.md#D1: the document cannot be read back"),
        )
        for ref, needle in refusals:
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                     "--word", ref)
            assert code == 2 and not out and needle in err, (ref, err)
            assert _files(slice_dir) == before
        # the existing refusals stand before the document is read
        code, _, err = run_cli("fix-now", slice_dir, "B7", "--by", "run-slice",
                               "--word", f"{doc}#D1")
        assert code == 2 and "B7 is struck" in err, err
        # the two ways together are refused, by the parser and by the function
        before = _files(slice_dir)
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--word", f"{doc}#D1", "--standing", "your standing word")
        assert code == 2 and not out and "not allowed with argument" in err, err
        try:
            close_out_fixes.fix_now_entry(slice_dir, "B5", "run-slice", word=f"{doc}#D1",
                                          standing="your standing word")
            raise AssertionError("--standing with --word must raise")
        except ReportError as e:
            assert "--standing or --word, not both" in str(e)
        assert _files(slice_dir) == before


def test_fix_now_word_rules_an_entry_answered_in_a_later_document():
    """An entry the fixes pass entered is in no close-out.md: its second
    document's answer is its ruling, and the fix goes the road of one ruled in
    the close-out."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        said = {"answer": "Agree", "by": "pvginkel", "at": "2026-11-21T10:00:00Z",
                "note": "the footer too", "via": "app"}
        _word_document(slice_dir, D1=[f"{key}: {value}" for key, value in said.items()],
                       D2=['answer: "Fix now: say it in the footer"', "by: pvginkel"])
        doc = "asks/1-record-corrections.md"
        for eid, block in (("B1", "D1"), ("B8", "D2"), ("B9", "D1")):
            if eid != "B1":
                assert run_cli("append", slice_dir, *with_flags(
                    EASY, proposal="fix now: correct it"))[1].strip().startswith(eid)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     "--word", f"{doc}#{block}", "--date", "2026-11-21")
            assert code == 0, err
            assert f"on the operator's answer to {doc}#{block}" in out
        b1 = entry_of(slice_dir, "B1")
        assert b1["ruling"] == {"answer_lines": said, "did": None, "date": "2026-11-21"}
        assert b1["fix_now"]["word"] == {"ask": f"{doc}#D1", "answer": "Agree",
                                         "by": "pvginkel", "at": "2026-11-21T10:00:00Z"}
        assert entry_of(slice_dir, "B8")["ruling"]["answer_lines"] == {
            "answer": "Fix now: say it in the footer", "by": "pvginkel"}
        # the shape is the one `absorb` gives a ruling
        answer(slice_dir, "B2", **said)
        assert {**entry_of(slice_dir, "B2")["ruling"], "date": "2026-11-21"} == b1["ruling"]
        code, out, _ = run_cli("worklist", slice_dir, "--fixes")
        assert code == 0 and out.startswith("3 entries are ruled fix now\nB1 · fix now — as "
                                            "the proposal the ruling agreed to says: fix "
                                            "now: correct 1\n"), out
        assert ("    Ruling: answer: Agree · note: the footer too · by pvginkel via app · at "
                "2026-11-21T10:00:00Z") in out.splitlines()

        # landed: ruled done, and struck on the operator's word
        close_out_fixes.fixes_landed(slice_dir, "B1", "fixed in the fixes pass", date="2026-11-22")
        b1 = entry_of(slice_dir, "B1")
        assert b1["ruling"] == {"answer_lines": said, "did": "fixed in the fixes pass",
                                "date": "2026-11-21"}
        assert b1["strike"] == {"reason": "fixed in the fixes pass",
                                "by": close_out_entry.RULED_BY, "date": "2026-11-22",
                                "commit": None}
        # not landed: a card request, its ruling open until the card is recorded
        close_out_fixes.fixes_card(slice_dir, "B8", "the gate went red")
        b8 = entry_of(slice_dir, "B8")
        assert close_out_routes.route(b8)[0] == "card:wrap-up" and not b8["strike"]
        assert b8["ruling"]["did"] is None
        for eid in ("B2", "B3", "B5", "B6", "B9"):
            close_out_rulings.rule_entry(slice_dir, eid, "done")
        code, out, _ = run_cli("close", slice_dir)
        assert code == 0 and "stays open over B8, ruled and not carried out" in out, out
        code, _, err = run_cli("rule", slice_dir, "B8", "--did", "carded as X-1")
        assert code == 0, err
        b8 = entry_of(slice_dir, "B8")
        assert b8["strike"]["reason"] == "carded as X-1"
        assert b8["strike"]["by"] == close_out_entry.RULED_BY
        assert close_out_rulings.entry_fate(b8) == "carded"


def test_fix_now_word_rules_no_entry_on_an_answer_that_is_none_to_a_fix():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        _word_document(slice_dir, D1=["answer: Agree", "by: pvginkel"])
        later = asks.create(slice_dir, "closed", "Closed in the document", summary="Two")
        with asks.editing(later) as data:
            for i in (1, 2):
                asks.append(data, "decision", f"Decide {i}", "b", proposal="fix now: it")
        closed = asks.render_file(later)
        text = closed.read_text()
        for bid, said in (("D1", "answer: deferred\nto: P-12\nby: pvginkel"),
                          ("D2", "answer: Agree\nby: pvginkel\ndone: 2026-11-21T10:00:00Z")):
            head, fence, rest = text.partition(f"```decision id={bid}\n")
            text = head + fence + rest.replace("```", f"{said}\n```", 1)
        closed.write_text(text)
        run_cli("append", slice_dir, *EASY)                                      # B8
        close_out_edits.strike_entry(slice_dir, "B8", "fixed by hand", by="op")
        doc = "asks/1-record-corrections.md"
        for eid, ref, needle in (
                ("B1", f"{doc}#D4", "#D4 holds no answer"),
                ("B1", "asks/2-closed.md#D1", "asks/2-closed.md#D1 is deferred to P-12 by "
                                              "pvginkel, which rules no fix"),
                ("B1", "asks/2-closed.md#D2", "is done by pvginkel, which rules no fix"),
                ("B8", f"{doc}#D1", "B8 is struck"),
                ("B1", None, "B1 holds no ruling: only a ruling makes a fix now, and `absorb` "
                             "reads the answers of close-out.md back first. An entry the "
                             "operator answered in a later document is marked with --word "
                             "asks/<n>-<slug>.md#<block>")):
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     *(("--word", ref) if ref else ()))
            assert code == 2 and not out and needle in err, (eid, ref, err)
            assert _files(slice_dir) == before


def test_pilots_answer_in_a_later_document_rules_a_fix_as_it_does_in_the_first():
    """A ruling delegated to it, on an entry of the fixes pass's own: it was
    refused, and nothing else could mark it (blocking 7 of the review of W6's
    fixes). Everything it produces is said to be Pilot's. A request for the
    operator's word is made on theirs alone still."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        _word_document(slice_dir, D1=["answer: Agree", "by: agent",
                                      "at: 2026-11-21T10:00:00Z"],
                       D2=["answer: Agree"])
        doc = "asks/1-record-corrections.md"
        for eid, block in (("B1", "D1"), ("B8", "D2")):
            if eid == "B8":
                run_cli("append", slice_dir, *with_flags(EASY, proposal="fix now: it"))
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     "--word", f"{doc}#{block}")
            assert code == 0, err
            assert f"on Pilot's answer to {doc}#{block}: Agree, by agent" in out
            assert eid in [e["id"] for e, _ in close_out_fixes.fixes_worklist(slice_dir)]
            assert "chosen by Pilot; the operator did not decide this" in \
                close_out_document.show_view(slice_dir, [eid])
            close_out_fixes.fixes_landed(slice_dir, eid, "fixed in the fixes pass")
            assert entry_of(slice_dir, eid)["strike"]["by"] == close_out_entry.PILOT_RULED_BY
        # one the pass's session brought for the operator's word, unruled yet
        run_cli("append", slice_dir, *EASY)                                      # B9
        restated(slice_dir, "B9")
        close_out_wrap_up.propose_entry(slice_dir, "B9", WU, WORD, mark="word")
        before = _files(slice_dir)
        code, _, err = run_cli("fix-now", slice_dir, "B9", "--by", "run-slice",
                               "--word", f"{doc}#D1")
        assert code == 2 and "the entry asks for the operator's word" in err, err
        assert _files(slice_dir) == before


def test_unasked_leaves_out_what_the_operator_cleared_for_the_push():
    """The pass stopped on it and they answered `Go on`: it is read, and ruled
    on. An agent's clearing is no word of theirs, and an amended entry says
    what they have not read."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for _ in range(3):
            run_cli("append", slice_dir, *DEFECT)                             # B5–B7
        known = ["A1", "B1", "B2", "B3", "I1"]

        def asked():
            return [e["id"] for e in close_out_fixes.unasked(slice_dir, known)]
        assert asked() == ["B4", "B5", "B6", "B7"]
        for eid, by in (("B5", "run-slice"), ("B6", WU), ("B7", "run-slice")):
            code, _, err = run_cli("note", slice_dir, eid, "--by", by, "--clears", "push",
                                   "--text", "the operator: 'they are public'")
            assert code == 0, err
        assert asked() == ["B4", "B6"]
        assert _amend(slice_dir, "B7", "--consequence", "a token is published")[0] == 0
        assert asked() == ["B4", "B6", "B7"]
        # the agent's word after theirs is the one that stands
        close_out_edits.add_note(slice_dir, "B5", WU, "it does", unsettled="push")
        assert asked() == ["B4", "B5", "B6", "B7"]


def test_worklist_fixes_names_what_the_pass_takes_and_the_plain_worklist_never():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        code, out, _ = run_cli("worklist", slice_dir, "--fixes")
        assert (code, out.strip()) == (0, "nothing is ruled fix now")
        close_out_fixes.fix_now_entry(slice_dir, "B2", "run-slice", change="say 'ready'")
        close_out_fixes.fix_now_entry(slice_dir, "B3", "run-slice")
        close_out_store.append_entry(slice_dir, "event", "The wrap-up was left out", "b",
                                     consequence="its fixes stay on branches",
                                     proposal="fix now: land the wrap-up's branches")
        close_out_fixes.set_left_out(slice_dir, "E1", {"branches": [], "entries": []})
        answer(slice_dir, "E1", answer="Agree", by="pvginkel")
        close_out_fixes.fix_now_entry(slice_dir, "E1", "run-slice")
        code, out, _ = run_cli("worklist", slice_dir, "--fixes")
        assert code == 0
        lines = out.splitlines()
        assert lines[0] == "3 entries are ruled fix now"
        assert "B2 · fix now — the ruled change: say 'ready'" in lines
        assert ("B3 · fix now — as the proposal the ruling agreed to says: fix now: "
                "correct 3") in lines
        assert ("E1 · land — the wrap-up's branches, left out of its landing: the "
                "driver lands them, and they are not yours") in lines
        assert "    Ruling: answer: Agree · by pvginkel" in lines
        # the dispatch's view leaves the driver's landing out
        assert "E1 ·" not in close_out_fixes.fixes_view(slice_dir, landing=False)
        # carried out, an entry leaves the list
        close_out_fixes.fixes_landed(slice_dir, "B3", "fixed in the fixes pass")
        assert [e["id"] for e, _ in close_out_fixes.fixes_worklist(slice_dir)] == ["B2", "E1"]
        # the plain worklist names none of them: a ruled entry waits for no
        # wrap-up
        assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]


def test_the_left_out_events_landing_comes_to_the_operator():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        close_out_store.append_entry(slice_dir, "event", "The wrap-up was left out", "b",
                                     consequence="its fixes stay on branches",
                                     proposal="fix now: land the wrap-up's branches")
        # the plain event: the tool's labels, which would send it to a look
        assert close_out_routes.route(entry_of(slice_dir, "E1"))[0] == "wrap-up:look"
        close_out_fixes.set_left_out(slice_dir, "E1", {"branches": [{"repo": "/r"}]})
        assert close_out_routes.route(entry_of(slice_dir, "E1")) == close_out_routes.LANDING_ROUTE
        assert not close_out_worklist.worklist(slice_dir), "the driver's, not the wrap-up's"
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        assert "```decision id=E1" in doc
        assert "proposal: \"fix now: land the wrap-up's branches\"" in doc \
            or "proposal: fix now: land the wrap-up's branches" in doc


def test_fixes_card_restates_the_whole_entry_as_its_card():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(
            EASY, body="\n\n".join(f"Paragraph {i}: " + "the long story " * 25
                                   for i in range(4)),
            proposal="fix now: correct it"))                                  # B1
        answer(slice_dir, "B1", answer="Agree", by="pvginkel")
        close_out_fixes.fix_now_entry(slice_dir, "B1", "run-slice")
        # a strike the session wrote in the pass is the driver's to take back
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="wrap-up", commit="abc1234")
        close_out_fixes.fixes_card(slice_dir, "B1", "the gate went red (output in "
                                   "/s/fixes_doc_gate_r2.log)", date="2026-11-15")
        e = entry_of(slice_dir, "B1")
        assert not e["strike"] and not e["ruling"].get("did")
        assert e["notes"][-1]["history"] == "strike" or any(
            "strike taken back" in n["text"][0] for n in e["notes"])
        assert e["restated"]["by"] == close_out_entry.RUN_LOOP
        assert e["restated"]["headline"] == "controller: the status line is wrong"
        assert e["restated"]["body"][0] == (
            "The fix this entry was ruled for did not land in the fixes pass: the gate "
            "went red (output in /s/fixes_doc_gate_r2.log).")
        assert e["restated"]["body"][-1].startswith("Paragraph 3: the long story")
        assert e["proposal"] == close_out_fixes.FIXES_CARD_PROPOSAL
        assert e["wrap_up"]["outcome"] == "card" and e["wrap_up"]["by"] == "the run loop"
        assert close_out_routes.route(e)[0] == "card:wrap-up"
        # the operator's ruling stands, and the proposal it ruled on is history
        assert e["ruling"]["answer_lines"] == {"answer": "Agree", "by": "pvginkel"}
        assert any("proposal replaced — was: fix now: correct it" in n["text"][0]
                   for n in e["notes"])
        # filed verbatim at the length it has: well past the 200 words it
        # was once cut to, and every paragraph in it
        card = close_out_document.card_view(slice_dir, ["B1"])
        assert len(card.split()) > 200
        assert all(f"Paragraph {i}:" in card for i in range(4))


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
