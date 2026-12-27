"""Tests for take_back — what a wrap-up wrote in the close-out store and in
verification.json taken back, and what anyone else wrote there kept.

Every write is made with the functions of the close-out report's own modules, so what
take_back reads a signature off is what the tool writes. Stdlib only; runs standalone
and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_take_back.py` or via pytest.
"""

import contextlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_fixes  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
import take_back  # noqa: E402

WU, OP = "wrap-up, slice 074", "the operator"
LABELS = {"trigger": "normal-use", "impact": "degraded", "signal": "silent",
          "fix": "design", "area": "plain", "repo": "App"}


@contextlib.contextmanager
def report(n=1):
    """A slice whose store holds `n` defects, with a plain note and a proposal
    each: (the slice, its store as it stands)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "074_test_slice"
        slice_dir.mkdir()
        close_out_store.init_report(slice_dir)
        for i in range(1, n + 1):
            close_out_store.append_entry(slice_dir, "defect", f"defect {i}", "the body",
                                         consequence="it misleads", labels=LABELS,
                                         provenance="read — P1 r1", proposal="fix now: it",
                                         severity="nit")
            close_out_edits.add_note(slice_dir, f"B{i}", "code-writer P1", "seen in P1")
        yield slice_dir, read(slice_dir)


def read(slice_dir):
    return json.loads(close_out_store.store_path(slice_dir).read_text())


def back(slice_dir, before):
    """The store taken back, on disk; its entries by id."""
    take_back.take_store(slice_dir, before)
    return {e["id"]: e for e in read(slice_dir)["entries"]}


def every_write(slice_dir, eid, who, word):
    """Each verb that changes a live entry, once, signed by `who`, then the
    strike."""
    close_out_edits.add_note(slice_dir, eid, who, f"{word}'s note")
    close_out_edits.relabel_entry(slice_dir, eid, who, "it is one edit",
                                  labels={"fix": "one-edit"})
    close_out_edits.amend_entry(slice_dir, eid, amended_by=who, note="wrong",
                                headline=f"{word}'s headline", provenance=f"witnessed — {word}",
                                severity="major", by=word)
    close_out_wrap_up.propose_entry(slice_dir, eid, who, f"fix now: {word}'s")
    close_out_wrap_up.restate_entry(slice_dir, eid, who, f"{word}'s section", "told again")
    close_out_wrap_up.leave_entry(slice_dir, eid, who, f"{word} looked")
    close_out_edits.strike_entry(slice_dir, eid, f"{word}'s reason", by=who)


def test_every_write_the_wrap_up_signs_goes():
    with report(2) as (slice_dir, before):
        every_write(slice_dir, "B1", WU, "wrap-up")
        close_out_edits.replace_note(slice_dir, "B2", WU, "not so", "seen in P1")
        close_out_wrap_up.leave_entry(slice_dir, "B2", "The wrap-up", "looked")
        close_out_wrap_up.leave_entry(slice_dir, "B2", WU, "looked again")
        close_out_store.append_entry(slice_dir, "defect", "its own", "b", by=WU)
        assert back(slice_dir, before) == {e["id"]: e for e in before["entries"]}
        # and once more over the store it left, as a stop inside it has it done
        assert take_back.take_store(slice_dir, before) == []
        assert read(slice_dir) == {**before, "spent": {"B": 3}}


def test_an_id_that_went_with_its_entry_is_never_given_out_again():
    """A stopped run's report has shown the entry, and another under its id
    after the restart read as that one."""
    with report() as (slice_dir, before):
        def enters():
            return close_out_store.append_entry(slice_dir, "defect", "its own", "b", by=WU)

        assert [enters(), enters()] == ["B2", "B3"]
        close_out_store.append_entry(slice_dir, "event", "by hand", "b", by=OP,
                                     consequence="none")
        assert list(back(slice_dir, before)) == ["B1", "E1"]
        assert enters() == "B4"
        assert list(back(slice_dir, before)) == ["B1", "E1"]
        assert enters() == "B5"
        assert close_out_store.append_entry(slice_dir, "event", "another", "b",
                                            consequence="none") == "E2"
        # nor where the store no longer reads, whose text still has them
        path = close_out_store.store_path(slice_dir)
        path.write_text(path.read_text().rstrip().removesuffix("}"))
        take_back.take_store(slice_dir, before)
        assert enters() == "B6"


def test_a_mark_the_wrap_up_replaced_is_there_once():
    """The run loop's own, on a fix that did not land and is ruled again: the
    note it became when the wrap-up marked the entry goes with that mark."""
    with report() as (slice_dir, _):
        close_out_fixes.fixes_card(slice_dir, "B1", "it did not land")
        before = read(slice_dir)
        close_out_wrap_up.propose_entry(slice_dir, "B1", WU, "Card it.", mark="card")
        assert read(slice_dir)["entries"][0]["notes"][-1]["by"] == close_out_entry.RUN_LOOP
        take_back.take_store(slice_dir, before)
        assert read(slice_dir) == before


def test_every_write_signed_otherwise_stays():
    """The run loop's, the operator's by any name, and one nobody signed."""
    with report(3) as (slice_dir, before):
        every_write(slice_dir, "B1", OP, "operator")
        close_out_edits.replace_note(slice_dir, "B2", OP, "not so", "seen in P1")
        close_out_edits.strike_entry(slice_dir, "B3", "by hand")
        close_out_store.append_entry(slice_dir, "defect", "another", "b", by="run-slice")
        close_out_store.append_entry(slice_dir, "event", "the driver's", "b",
                                     consequence="none")
        now = read(slice_dir)
        assert take_back.take_store(slice_dir, before) == ["B1", "B2", "B3", "B4", "E1"]
        assert read(slice_dir) == now


def test_an_entry_both_wrote_on_keeps_the_others_part():
    with report(4) as (slice_dir, before):
        was = before["entries"][0]
        # B1: all of the wrap-up's, then a note and a strike by hand over them
        every_write(slice_dir, "B1", WU, "wrap-up")
        close_out_edits.add_note(slice_dir, "B1", OP, "seen on dev")
        close_out_edits.strike_entry(slice_dir, "B1", "not worth it", by=OP)
        # B2: a field each, the last word on the labels by hand
        close_out_edits.amend_entry(slice_dir, "B2", amended_by=WU, note="wrong",
                                    headline="the wrap-up's", consequence="it stops")
        close_out_edits.relabel_entry(slice_dir, "B2", WU, "found", labels={"fix": "one-edit"})
        close_out_edits.relabel_entry(slice_dir, "B2", OP, "found",
                                      labels={"impact": "broken"})
        close_out_edits.amend_entry(slice_dir, "B2", amended_by=OP, note="wrong",
                                    body="the body by hand", severity="major")
        # B3: the wrap-up's mark under the operator's restatement and proposal
        close_out_wrap_up.restate_entry(slice_dir, "B3", OP, "by hand", "told by hand")
        close_out_wrap_up.leave_entry(slice_dir, "B3", WU, "looked")
        close_out_wrap_up.propose_entry(slice_dir, "B3", OP, "card: it")
        # B4: a note of each in the place of the one it had
        close_out_wrap_up.leave_entry(slice_dir, "B4", WU, "looked")
        close_out_edits.replace_note(slice_dir, "B4", OP, "seen in P2", "seen in P1")
        now = back(slice_dir, before)

        b1 = now["B1"]
        assert b1["strike"]["reason"] == "not worth it"
        assert {k: v for k, v in b1.items() if k not in ("strike", "notes")} \
            == {k: v for k, v in was.items() if k not in ("strike", "notes")}
        assert [(n["by"], n.get("history")) for n in b1["notes"]] == [
            ("code-writer P1", None), (OP, None), (OP, "strike")]

        b2 = now["B2"]
        assert (b2["headline"], b2["consequence"]) == ("defect 2", "it misleads")
        assert (b2["body"], b2["grade"]) == (["the body by hand"], "major")
        assert b2["labels"] == {**LABELS, "impact": "broken"}
        assert {n["by"] for n in b2["notes"][1:]} == {OP}

        b3 = now["B3"]
        assert b3["restated"]["headline"] == "by hand" and not b3["wrap_up"]
        assert b3["proposal"] == "card: it"

        assert [n.get("history") for n in now["B4"]["notes"]] == ["note", None]
        assert now["B4"]["notes"][1]["text"] == ["seen in P2"]


def test_labels_go_back_one_by_one():
    """The operator's on one took the wrap-up's on another for theirs, and an
    entry whose area it had called plain held the push no more."""
    relabels, amends = close_out_edits.relabel_entry, close_out_edits.amend_entry
    with report(3) as (slice_dir, _):
        for eid in ("B1", "B2", "B3"):
            amends(slice_dir, eid, amended_by="code-writer P1", note="a race",
                   labels={"area": "sensitive"})
        before = read(slice_dir)
        relabels(slice_dir, "B1", WU, "no race in it",
                 labels={"area": "plain", "fix": "one-edit"})
        relabels(slice_dir, "B1", OP, "seen on dev", labels={"impact": "broken"})
        # an amend's, under both hands: the last to set one has it
        amends(slice_dir, "B2", amended_by=WU, note="no race",
               labels={"area": "plain", "impact": "none", "signal": "none"},
               consequence="none")
        amends(slice_dir, "B2", amended_by=OP, note="seen on dev",
               labels={"impact": "broken", "signal": "loud"}, consequence="it stops")
        # another kind, whose own label is set by hand since: what is left of
        # the two would be no entry of either
        relabels(slice_dir, "B3", WU, "nothing is wrong", kind="improvement",
                 labels={"benefit": "user", "felt": "in-use", "change": "adjust",
                         "size": "design", "product-call": "no",
                         "prevents": "nothing"})
        left = read(slice_dir)["entries"][2]
        relabels(slice_dir, "B3", OP, "they do", labels={"product-call": "yes"})
        now = back(slice_dir, before)
        was = {**LABELS, "area": "sensitive"}
        assert now["B1"]["labels"] == {**was, "impact": "broken"}
        assert now["B2"]["labels"] == {**was, "impact": "broken", "signal": "loud"}
        assert (now["B3"]["kind"], now["B3"]["labels"]) == (
            "improvement", {**left["labels"], "product-call": "yes"})


def test_what_has_an_entry_owed_stays():
    """And nothing else it wrote but its mark: the relabel, or the due date,
    that the mark or a plain note of its own rests on. Taken back twice, as
    where a stop had the leave-out start over, it is the same."""
    def owes(slice_dir):
        close_out_edits.relabel_entry(slice_dir, "B1", WU, "a race", labels={
            "area": "sensitive"})
        close_out_edits.relabel_entry(slice_dir, "B1", WU, "two places", labels={
            "fix": "several-places"})
        close_out_edits.add_note(slice_dir, "B1", WU, "beyond my bar")
        close_out_edits.amend_entry(slice_dir, "B2", amended_by=WU, note="V03 is on it",
                                    due="test")
        close_out_edits.add_note(slice_dir, "B2", WU, "no lock", unsettled="test")
        close_out_store.append_entry(slice_dir, "defect", "its own", "b", by=WU, labels={
            **LABELS, "area": "sensitive"})

    with report(2) as (slice_dir, before):
        owes(slice_dir)
        left = {e["id"]: e for e in read(slice_dir)["entries"]}
        assert take_back.take_store(slice_dir, before) == ["B1", "B2", "B3"]
        now = {e["id"]: e for e in read(slice_dir)["entries"]}
        assert now["B1"]["labels"] == {**LABELS, "area": "sensitive"}
        assert now["B1"]["notes"] == left["B1"]["notes"][:2]
        assert now["B2"]["due"] == "test"
        assert now["B2"]["notes"] == left["B2"]["notes"]
        assert now["B3"] == left["B3"]
        close_out_wrap_up.wrap_up_dropped(slice_dir, ["B1", "B2"], {
            "entries": list(left.values())}, "it timed out")
        take_back.take_store(slice_dir, before)
        assert read(slice_dir)["entries"] == list(now.values())


def test_an_entry_owed_without_the_wrap_ups_strike_is_live_again():
    """It fixed the entry and struck it, or cleared it for that fix, and the
    fix does not land. One whose label it took back itself, or that is owed for
    nothing, goes with its strike. So does its own."""
    owed = {"area": "sensitive"}

    def strikes(slice_dir, eid):
        close_out_edits.strike_entry(slice_dir, eid, "fixed", by=WU, commit="abc1234")

    def clears(slice_dir, eid):
        close_out_edits.add_note(slice_dir, eid, WU, "a commit holds it",
                                 unsettled="push")
        close_out_edits.add_note(slice_dir, eid, WU, "fixed", clears="push")

    for settles in (strikes, clears):
        with report(3) as (slice_dir, _):
            close_out_edits.relabel_entry(slice_dir, "B2", OP, "a race", labels=owed)
            before = read(slice_dir)
            close_out_edits.relabel_entry(slice_dir, "B1", WU, "a race", labels=owed)
            for _ in range(2):
                close_out_store.append_entry(slice_dir, "defect", "its own", "b",
                                             by=WU, labels={**LABELS, **owed})
            close_out_store.append_entry(slice_dir, "defect", "by hand", "b", by=OP,
                                         labels={**LABELS, **owed})
            for eid in ("B1", "B2", "B4", "B6"):
                settles(slice_dir, eid)
            close_out_edits.relabel_entry(slice_dir, "B5", WU, "no race",
                                          labels={"area": "plain"})
            for eid in ("B3", "B5"):
                strikes(slice_dir, eid)
            left = read(slice_dir)
            now = back(slice_dir, before)
            # and the same again behind a leave-out that a stop cut short
            close_out_wrap_up.wrap_up_dropped(slice_dir, ["B1"], left, "it timed out")
            assert back(slice_dir, before) == now
            assert list(now) == ["B1", "B2", "B3", "B4", "B6"]
            assert not any(entry["strike"] for entry in now.values())
            assert not any(note.get("clears") or note.get("unsettled")
                           for entry in now.values() for note in entry["notes"])
            assert [now[eid]["labels"]["area"] for eid in now] == [
                "sensitive", "sensitive", "plain", "sensitive", "sensitive"]
            assert close_out_worklist.owed_of(slice_dir, list(now.values())) == {
                "B1", "B2", "B4", "B6"}


def test_what_the_wrap_up_corrected_has_an_entry_owed_too():
    """Its repo, to one that the slice touched, or its kind: each as the area
    is, a fact that an entry is owed on."""
    def of_the_slice(slice_dir, eid):
        close_out_edits.relabel_entry(slice_dir, eid, WU, "it is App's",
                                      labels={"repo": "App"})

    def a_defect(slice_dir, eid):
        close_out_edits.relabel_entry(slice_dir, eid, WU, "it is wrong today",
                                      kind="defect", labels=LABELS | {
                                    "area": "sensitive"})

    for corrects, kind, labels in (
            (of_the_slice, "defect", LABELS | {"area": "sensitive",
                                               "repo": "Elsewhere"}),
            (a_defect, "improvement", {
                "benefit": "user", "felt": "in-use", "change": "adjust",
                "size": "design", "product-call": "no", "prevents": "nothing",
                "area": "sensitive", "repo": "App"})):
        with report() as (slice_dir, _):
            (slice_dir / "state.json").write_text(json.dumps(
                {"phases": {"1": {"landed": {"root": "/work/App"}}}}))
            eid = close_out_store.append_entry(slice_dir, kind, "a race", "b",
                                               consequence="it misleads",
                                               proposal="Take the lock.",
                                               labels=labels)
            before = read(slice_dir)
            assert not close_out_worklist.owed_of(slice_dir, before["entries"])
            corrects(slice_dir, eid)
            left = read(slice_dir)
            close_out_edits.strike_entry(slice_dir, eid, "fixed", by=WU)
            take_back.take_store(slice_dir, before)
            assert read(slice_dir) == left, corrects.__name__


def test_a_proposal_goes_by_who_gave_it():
    """Where there was none before, no note says whose it is."""
    with report() as (slice_dir, _):
        for _ in range(3):
            close_out_store.append_entry(slice_dir, "defect", "no proposal", "b",
                                         labels=LABELS)
        close_out_wrap_up.propose_entry(slice_dir, "B4", OP, "fix now: the page")
        before = read(slice_dir)
        close_out_wrap_up.propose_entry(slice_dir, "B2", WU, "fix now: the line")
        close_out_wrap_up.propose_entry(slice_dir, "B3", OP, "fix now: the page")
        close_out_wrap_up.leave_entry(slice_dir, "B3", WU, "looked")
        close_out_edits.amend_entry(slice_dir, "B4", amended_by=WU, note="wrong",
                                    proposal="fix now: the line")
        now = back(slice_dir, before)
        assert now["B2"]["proposal"] is None and "proposal_by" not in now["B2"]
        for eid in ("B3", "B4"):
            assert (now[eid]["proposal"], now[eid]["proposal_by"]) == (
                "fix now: the page", OP), eid


def test_an_entry_the_wrap_up_appended_stays_once_someone_wrote_on_it():
    with report() as (slice_dir, before):
        for _ in range(4):
            close_out_store.append_entry(slice_dir, "defect", "its own", "b", by=WU)
        close_out_edits.add_note(slice_dir, "B2", OP, "do this one")
        close_out_edits.strike_entry(slice_dir, "B3", "no", by=OP)
        close_out_wrap_up.leave_entry(slice_dir, "B4", WU, "looked")
        # ruled on: the operator's answer alone, read back from the document
        store = read(slice_dir)
        store["entries"][4]["ruling"] = {"answer_lines": {"answer": "agree", "by": "pvg"},
                                         "did": None, "date": "2026-12-24"}
        close_out_store.store_path(slice_dir).write_text(json.dumps(store))
        assert list(back(slice_dir, before)) == ["B1", "B2", "B3", "B5"]


def test_what_another_entered_and_the_wrap_up_struck_is_live_again():
    """While it worked. The fix behind the strike goes with the wrap-up, and the
    entry stayed struck, so nobody met it again (advisory 24 of the review of
    the driver's fixes). What its author wrote on it stays, a strike too."""
    with report() as (slice_dir, before):
        for n in (2, 3):
            assert close_out_store.append_entry(
                slice_dir, "defect", f"by hand {n}", "b", by=OP, labels=LABELS,
                consequence="it breaks") == f"B{n}"
        close_out_edits.add_note(slice_dir, "B2", OP, "seen on dev")
        close_out_edits.strike_entry(slice_dir, "B3", "not worth it", by=OP)
        was = read(slice_dir)["entries"]
        close_out_edits.strike_entry(slice_dir, "B2", "fixed in abc123", by=WU)
        assert list(back(slice_dir, before).values()) == was


def test_what_a_leave_out_a_stop_cut_short_wrote_goes_with_it():
    """The run loop's notes that the wrap-up was left out, its event and the ask
    to land the branches on it: the stage starts over, and none holds. A stop
    can fall between the event and that ask, and before the outcome."""
    with report() as (slice_dir, before):
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", by=WU)
        left = read(slice_dir)
        take_back.take_store(slice_dir, before)
        close_out_wrap_up.wrap_up_dropped(slice_dir, ["B1"], left, "it timed out")
        for asks in (True, False):
            eid = close_out_store.append_entry(
                slice_dir, "event", "The wrap-up was left out of the landing: it "
                "timed out", "b", consequence="none")
            if asks:
                close_out_fixes.set_left_out(slice_dir, eid, {"branches": []})
            close_out_store.append_entry(slice_dir, "event", "another", "b",
                                         consequence="none")
            take_back.take_store(slice_dir, before)
            [_, *others] = read(slice_dir)["entries"]
            assert read(slice_dir)["entries"][0] == before["entries"][0]
            assert [e["headline"] for e in others] == ["another"] * (2 - asks)


def test_an_entry_taken_out_by_hand_is_not_brought_back():
    with report(2) as (_, before):
        now = {**before, "entries": before["entries"][1:], "closed": {"by": OP}}
        assert take_back.store(before, now) == now


def test_a_strike_the_wrap_up_took_off_is_back():
    """No strike on the entry says whose that was, and its note does. One
    struck since by hand is as they left it."""
    with report(2) as (slice_dir, _):
        for eid in ("B1", "B2"):
            close_out_edits.strike_entry(slice_dir, eid, "fixed", by="code-writer P2")
        before = read(slice_dir)
        for eid in ("B1", "B2"):
            close_out_edits.unstrike_entry(slice_dir, eid, WU, "it is not")
        close_out_edits.strike_entry(slice_dir, "B2", "not worth it", by=OP)
        now = back(slice_dir, before)
        assert now["B1"] == before["entries"][0]
        assert now["B2"]["strike"]["reason"] == "not worth it"


def test_a_store_that_does_not_read_is_whole_again():
    with report() as (slice_dir, before):
        close_out_store.store_path(slice_dir).write_text('{"store": 2, "entr')
        assert take_back.take_store(slice_dir, before) == []
        assert read(slice_dir) == before


def criteria(**words):
    return {"slice": "074", "items": [
        {"id": vid, "description": text, "verdict": None}
        for vid, text in words.items()]}


def test_a_criterion_goes_back_where_the_wrap_up_reworded_it_alone():
    before = criteria(V01="5", V02="1", V03="shut", V04="gone")
    left = criteria(V01="6", V02="2", V03="shut", V04="gone")
    now = {**criteria(V01="6", V02="7", V03="open", V05="new"), "slice": "075"}
    kept = take_back.left(before, left)
    assert kept == {"reworded": {"V01": left["items"][0], "V02": left["items"][1]},
                    "added": {}, "removed": []}
    back, taken = take_back.criteria(before, now, kept)
    assert taken == ({"V01": (now["items"][0], before["items"][0])}, {}, {}, [])
    assert back == {**criteria(V01="5", V02="7", V03="open", V05="new"),
                    "slice": "075"}
    # nothing on record of what the session left: each worded otherwise goes
    # back, one that is missing is back in its place, and one that came stays
    back, taken = take_back.criteria(before, now)
    assert list(taken.reworded) == ["V01", "V02", "V03"]
    assert (list(taken.returned), taken.gone, taken.unknown) == (["V04"], {}, ["V05"])
    assert back == {**criteria(V01="5", V02="1", V03="shut", V04="gone", V05="new"),
                    "slice": "075"}
    assert now["items"][0]["description"] == "6", "the argument is not written to"


def test_a_criterion_the_wrap_up_took_out_is_back_and_one_it_added_goes():
    """Each stood as it left it, and nothing said so. One put back or worded
    over by hand since is as they have it."""
    before = criteria(V01="5", V02="1", V03="shut")
    left = criteria(V03="shut", V04="its own", V05="its own too")
    kept = take_back.left(before, left)
    assert (list(kept["added"]), kept["removed"]) == (["V04", "V05"], ["V01", "V02"])
    back, taken = take_back.criteria(before, left, kept)
    assert back == before
    assert (list(taken.returned), list(taken.gone)) == (["V01", "V02"], ["V04", "V05"])
    now = criteria(V02="by hand", V03="shut", V04="by hand", V05="its own too",
                   V06="by hand")
    back, taken = take_back.criteria(before, now, kept)
    assert back == criteria(V01="5", V02="by hand", V03="shut", V04="by hand",
                            V06="by hand")
    assert (list(taken.returned), list(taken.gone)) == (["V01"], ["V05"])


def test_the_criteria_are_written_the_way_the_file_is():
    with report() as (slice_dir, _):
        path = slice_dir / "verification.json"
        before = criteria(V01="a — b", V02="c — d")
        text = json.dumps(before, indent=4) + "\n"
        path.write_text(text.replace(r"a \u2014 b", "e"))
        assert list(take_back.take_criteria(slice_dir, before).reworded) == ["V01"]
        assert path.read_text() == text
        # nothing to put back: not written
        path.write_text(json.dumps(before))
        assert not any(take_back.take_criteria(slice_dir, before))
        assert path.read_text() == json.dumps(before)


def test_a_criteria_file_that_does_not_read_is_whole_again():
    with report() as (slice_dir, _):
        path = slice_dir / "verification.json"
        before = criteria(V01="5", V02="1")
        for text in (None, '{"items": [', "[]"):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            taken = take_back.take_criteria(slice_dir, before, {})
            assert list(taken.returned) == ["V01", "V02"]
            assert json.loads(path.read_text()) == before


def test_a_file_that_does_not_read_is_named_with_the_parsers_word():
    """Either of the two, and none that is not there."""
    with report() as (slice_dir, _):
        assert take_back.unreadable(slice_dir) is None
        for name, text, word in (
                ("close-out.json", '{"entries": [,]}', "is not valid JSON: Expecting"),
                ("verification.json", '{"items": []', "is not valid JSON: Expecting"),
                ("verification.json", "[]", "is not an object with an `items`")):
            path = slice_dir / name
            was = path.read_text() if path.exists() else None
            path.write_text(text)
            said = take_back.unreadable(slice_dir)
            assert said.startswith(f"{path} ") and word in said, said
            assert path.read_text() == text
            path.write_text(was) if was else path.unlink()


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
