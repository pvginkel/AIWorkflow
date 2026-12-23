"""Tests for take_back — what a wrap-up wrote in the close-out store and in
verification.json taken back, and what anyone else wrote there kept.

Every write is made with close_out.py's own functions, so what take_back reads
a signature off is what the tool writes. Stdlib only; runs standalone and under
pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_take_back.py` or via pytest.
"""

import contextlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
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
        close_out.init_report(slice_dir)
        for i in range(1, n + 1):
            close_out.append_entry(slice_dir, "defect", f"defect {i}", "the body",
                                   consequence="it misleads", labels=LABELS,
                                   provenance="read — P1 r1", proposal="fix now: it",
                                   severity="nit")
            close_out.add_note(slice_dir, f"B{i}", "code-writer P1", "seen in P1")
        yield slice_dir, read(slice_dir)


def read(slice_dir):
    return json.loads(close_out.store_path(slice_dir).read_text())


def back(slice_dir, before):
    """The store taken back, on disk; its entries by id."""
    take_back.take_store(slice_dir, before)
    return {e["id"]: e for e in read(slice_dir)["entries"]}


def every_write(slice_dir, eid, who, word):
    """Each verb that changes a live entry, once, signed by `who`, then the
    strike."""
    close_out.add_note(slice_dir, eid, who, f"{word}'s note")
    close_out.relabel_entry(slice_dir, eid, who, "it is one edit",
                            labels={"fix": "one-edit"})
    close_out.amend_entry(slice_dir, eid, amended_by=who, note="wrong",
                          headline=f"{word}'s headline", provenance=f"witnessed — {word}",
                          severity="major", by=word)
    close_out.propose_entry(slice_dir, eid, who, f"fix now: {word}'s")
    close_out.restate_entry(slice_dir, eid, who, f"{word}'s section", "told again")
    close_out.leave_entry(slice_dir, eid, who, f"{word} looked")
    close_out.strike_entry(slice_dir, eid, f"{word}'s reason", by=who)


def test_every_write_the_wrap_up_signs_goes():
    with report(2) as (slice_dir, before):
        every_write(slice_dir, "B1", WU, "wrap-up")
        close_out.replace_note(slice_dir, "B2", WU, "not so", "seen in P1")
        close_out.leave_entry(slice_dir, "B2", "The wrap-up", "looked")
        close_out.leave_entry(slice_dir, "B2", WU, "looked again")
        close_out.append_entry(slice_dir, "defect", "its own", "b", by=WU)
        assert back(slice_dir, before) == {e["id"]: e for e in before["entries"]}
        # and once more over the store it left, as a stop inside it has it done
        assert take_back.take_store(slice_dir, before) == []
        assert read(slice_dir) == before


def test_a_mark_the_wrap_up_replaced_is_there_once():
    """The run loop's own, on a fix that did not land and is ruled again: the
    note it became when the wrap-up marked the entry goes with that mark."""
    with report() as (slice_dir, _):
        close_out.fixes_card(slice_dir, "B1", "it did not land")
        before = read(slice_dir)
        close_out.propose_entry(slice_dir, "B1", WU, "Card it.", mark="card")
        assert read(slice_dir)["entries"][0]["notes"][-1]["by"] == close_out.RUN_LOOP
        take_back.take_store(slice_dir, before)
        assert read(slice_dir) == before


def test_every_write_signed_otherwise_stays():
    """The run loop's, the operator's by any name, and one nobody signed."""
    with report(3) as (slice_dir, before):
        every_write(slice_dir, "B1", OP, "operator")
        close_out.replace_note(slice_dir, "B2", OP, "not so", "seen in P1")
        close_out.strike_entry(slice_dir, "B3", "by hand")
        close_out.append_entry(slice_dir, "defect", "another", "b", by="run-slice")
        close_out.append_entry(slice_dir, "event", "the driver's", "b",
                               consequence="none")
        now = read(slice_dir)
        assert take_back.take_store(slice_dir, before) == ["B1", "B2", "B3", "B4", "E1"]
        assert read(slice_dir) == now


def test_an_entry_both_wrote_on_keeps_the_others_part():
    with report(4) as (slice_dir, before):
        was = before["entries"][0]
        # B1: all of the wrap-up's, then a note and a strike by hand over them
        every_write(slice_dir, "B1", WU, "wrap-up")
        close_out.add_note(slice_dir, "B1", OP, "seen on dev")
        close_out.strike_entry(slice_dir, "B1", "not worth it", by=OP)
        # B2: a field each, the last word on the labels by hand
        close_out.amend_entry(slice_dir, "B2", amended_by=WU, note="wrong",
                              headline="the wrap-up's", consequence="it stops")
        close_out.relabel_entry(slice_dir, "B2", WU, "found", labels={"fix": "one-edit"})
        close_out.relabel_entry(slice_dir, "B2", OP, "found",
                                labels={"impact": "broken"})
        close_out.amend_entry(slice_dir, "B2", amended_by=OP, note="wrong",
                              body="the body by hand", severity="major")
        # B3: the wrap-up's mark under the operator's restatement and proposal
        close_out.restate_entry(slice_dir, "B3", OP, "by hand", "told by hand")
        close_out.leave_entry(slice_dir, "B3", WU, "looked")
        close_out.propose_entry(slice_dir, "B3", OP, "card: it")
        # B4: a note of each in the place of the one it had
        close_out.leave_entry(slice_dir, "B4", WU, "looked")
        close_out.replace_note(slice_dir, "B4", OP, "seen in P2", "seen in P1")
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
        assert b2["labels"]["impact"] == "broken"
        assert {n["by"] for n in b2["notes"][1:]} == {OP}

        b3 = now["B3"]
        assert b3["restated"]["headline"] == "by hand" and not b3["wrap_up"]
        assert b3["proposal"] == "card: it"

        assert [n.get("history") for n in now["B4"]["notes"]] == ["note", None]
        assert now["B4"]["notes"][1]["text"] == ["seen in P2"]


def test_a_proposal_goes_by_who_gave_it():
    """Where there was none before, no note says whose it is."""
    with report() as (slice_dir, _):
        for _ in range(3):
            close_out.append_entry(slice_dir, "defect", "no proposal", "b",
                                   labels=LABELS)
        close_out.propose_entry(slice_dir, "B4", OP, "fix now: the page")
        before = read(slice_dir)
        close_out.propose_entry(slice_dir, "B2", WU, "fix now: the line")
        close_out.propose_entry(slice_dir, "B3", OP, "fix now: the page")
        close_out.leave_entry(slice_dir, "B3", WU, "looked")
        close_out.amend_entry(slice_dir, "B4", amended_by=WU, note="wrong",
                              proposal="fix now: the line")
        now = back(slice_dir, before)
        assert now["B2"]["proposal"] is None and "proposal_by" not in now["B2"]
        for eid in ("B3", "B4"):
            assert (now[eid]["proposal"], now[eid]["proposal_by"]) == (
                "fix now: the page", OP), eid


def test_an_entry_the_wrap_up_appended_stays_once_someone_wrote_on_it():
    with report() as (slice_dir, before):
        for _ in range(3):
            close_out.append_entry(slice_dir, "defect", "its own", "b", by=WU)
        close_out.add_note(slice_dir, "B2", OP, "do this one")
        close_out.strike_entry(slice_dir, "B3", "no", by=OP)
        close_out.leave_entry(slice_dir, "B4", WU, "looked")
        assert list(back(slice_dir, before)) == ["B1", "B2", "B3"]


def test_what_a_leave_out_a_stop_cut_short_wrote_goes_with_it():
    """The run loop's notes that the wrap-up was left out, and its ask to land
    the branches: the stage starts over, and neither holds."""
    with report() as (slice_dir, before):
        close_out.strike_entry(slice_dir, "B1", "fixed", by=WU)
        left = read(slice_dir)
        take_back.take_store(slice_dir, before)
        close_out.wrap_up_dropped(slice_dir, ["B1"], left, "it timed out")
        eid = close_out.append_entry(slice_dir, "event", "left out", "b",
                                     consequence="none")
        close_out.set_left_out(slice_dir, eid, {"branches": []})
        take_back.take_store(slice_dir, before)
        assert read(slice_dir) == before


def test_an_entry_taken_out_by_hand_is_not_brought_back():
    with report(2) as (_, before):
        now = {**before, "entries": before["entries"][1:], "closed": {"by": OP}}
        assert take_back.store(before, now) == now


def test_a_store_that_does_not_read_is_whole_again():
    with report() as (slice_dir, before):
        close_out.store_path(slice_dir).write_text('{"store": 2, "entr')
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
    kept = take_back.reworded(before, left)
    assert kept == {"V01": left["items"][0], "V02": left["items"][1]}
    back, ids = take_back.criteria(before, now, kept)
    assert ids == ["V01"]
    assert back == {**criteria(V01="5", V02="7", V03="open", V05="new"),
                    "slice": "075"}
    # nothing on record of what the session left: each worded otherwise goes
    # back, and one only one side holds is by hand all the same
    back, ids = take_back.criteria(before, now)
    assert ids == ["V01", "V02", "V03"]
    assert back == {**criteria(V01="5", V02="1", V03="shut", V05="new"),
                    "slice": "075"}
    assert now["items"][0]["description"] == "6", "the argument is not written to"


def test_the_criteria_are_written_the_way_the_file_is():
    with report() as (slice_dir, _):
        path = slice_dir / "verification.json"
        before = criteria(V01="a — b", V02="c — d")
        text = json.dumps(before, indent=4) + "\n"
        path.write_text(text.replace(r"a \u2014 b", "e"))
        assert take_back.take_criteria(slice_dir, before) == ["V01"]
        assert path.read_text() == text
        # nothing to put back: not written
        path.write_text(json.dumps(before))
        assert take_back.take_criteria(slice_dir, before) == []
        assert path.read_text() == json.dumps(before)


def test_a_criteria_file_that_does_not_read_is_whole_again():
    with report() as (slice_dir, _):
        path = slice_dir / "verification.json"
        before = criteria(V01="5", V02="1")
        for text in (None, '{"items": [', "[]"):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            assert take_back.take_criteria(slice_dir, before, {}) == ["V01", "V02"]
            assert json.loads(path.read_text()) == before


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
