"""Tests for close_out_store — the store's shape, its ids, its lock, and the reads by headline
and by kind.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_store.py` or via pytest.
"""

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    IMPROVEMENT,
    T1,
    T2,
    WU,
    _files,
    clock,
    entry_of,
    make_slice,
    report,
    run_cli,
    store,
    with_flags,
)


def test_init_creates_the_store_once_and_renders_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        code, out, _ = run_cli("init", slice_dir / "close-out.md")
        assert code == 0 and out.startswith("created ")
        assert sorted(p.name for p in slice_dir.iterdir()) == ["close-out.json"]
        assert store(slice_dir) == {"store": 2, "slice": "007_argocd_tools_presync_hook",
                                    "closed": None, "entries": []}
        run_cli("append", slice_dir, *DEFECT)
        assert close_out_store.init_report(slice_dir) is False
        assert len(store(slice_dir)["entries"]) == 1
        code, out, _ = run_cli("init", slice_dir)
        assert code == 0 and out.startswith("exists ")
        code, _, err = run_cli("list", Path(tmp) / "nowhere")
        assert code == 2 and "not found" in err


def test_append_stores_the_entry_in_the_store_shape():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        with clock(T1):
            code, out, _ = run_cli("append", slice_dir, *with_flags(
                DEFECT, body="-", severity="minor",
                consequence="an operator  reads\na wrong status",
                proposal="Card it:\n  the fix  needs a design."),
                                   stdin="\n  first line\n\nsecond paragraph  \n\n")
        assert code == 0 and out.strip() == "B1"
        data = store(slice_dir)
        assert data["store"] == 2 and data["slice"] == "007_argocd_tools_presync_hook"
        assert data["closed"] is None
        assert data["entries"] == [{
            "id": "B1", "kind": "defect", "grade": "minor",
            "headline": "controller: the status line is wrong",
            "body": ["  first line", "", "second paragraph"],
            "consequence": "an operator reads a wrong status",
            "proposal": "Card it: the fix needs a design.",
            "evidence": "witnessed", "author": "code-reviewer, P3 r1", "by": None,
            "created_at": T1,
            "labels": {"trigger": "ordinary-condition", "impact": "broken",
                       "signal": "silent", "fix": "design", "area": "sensitive",
                       "repo": "KubeCoder"},
            "notes": [], "wrap_up": None, "strike": None, "ruling": None}]
        # the proposal stands right after the Consequence
        assert list(data["entries"][0])[5:7] == ["consequence", "proposal"]
        raw = (slice_dir / "close-out.json").read_text()
        assert raw.endswith("}\n") and raw == json.dumps(data, indent=2,
                                                         ensure_ascii=False) + "\n"
        # no temp file left beside it, and nothing rendered on a write
        assert sorted(p.name for p in slice_dir.iterdir()) == ["close-out.json"]
        # without --proposal, a defect stores none
        code, out, _ = run_cli("append", slice_dir, *DEFECT)
        assert entry_of(slice_dir, out.strip())["proposal"] is None
        # the block's fields only where given, after the rest
        code, out, err = run_cli("append", slice_dir, *ACTION, "--check", "env JOB_TOKEN",
                                 "--check", "slice 12 completed", "--due", "Push",
                                 "--option", "Done", "--option", "Not possible", "say why")
        assert code == 0, err
        a1 = entry_of(slice_dir, out.strip())
        assert list(a1)[-4:] == ["ruling", "options", "check", "due"]
        assert a1["options"] == [{"label": "Done"},
                                 {"label": "Not possible", "line": "say why"}]
        assert (a1["check"], a1["due"]) == ("env JOB_TOKEN; slice 12 completed", "push")


def test_append_entry_takes_a_kind_or_one_of_the_five_sections_and_nothing_else():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for bad in ("Summary", "Defects", "bug"):
            try:
                close_out_store.append_entry(slice_dir, bad, "x", "y")
                raise AssertionError(f"{bad} must raise")
            except ReportError as e:
                assert "unknown kind" in str(e)
        try:
            close_out_store.append_entry(slice_dir, "Bugs", "x", "y", severity="Blocker")
            raise AssertionError("reviewer severities never reach the report")
        except ReportError:
            pass
        assert store(slice_dir)["entries"] == []


def test_append_without_a_store_or_report_says_run_init():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        try:
            close_out_store.append_entry(slice_dir, "Bugs", "x", "y")
            raise AssertionError("no store must raise")
        except ReportError as e:
            assert "close_out.py init" in str(e)
        code, _, err = run_cli("list", slice_dir / "close-out.md")
        assert code == 2 and "does not exist" in err and "init" in err


def test_provenance_splits_the_evidence_class_off():
    split = close_out_store._split_provenance
    assert split("witnessed — code-reviewer, P3 r1") == ("witnessed", "code-reviewer, P3 r1")
    assert split("read, plan-reviewer r2") == ("read", "plan-reviewer r2")
    assert split("Read: P2 r1 F3") == ("read", "P2 r1 F3")
    assert split("read-only probe of P2") == (None, "read-only probe of P2")
    assert split("P3 review r1 F3") == (None, "P3 review r1 F3")
    assert split(None) == (None, None)


# -- ids ----------------------------------------------------------------------------

def test_ids_are_minted_per_letter_struck_counted_and_never_renamed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        ids = [run_cli("append", slice_dir, *argv)[1].strip() for argv in (
            DEFECT, IMPROVEMENT, DEFECT, with_flags(DEFECT, kind="prose", area=None))]
        assert ids == ["B1", "I1", "B2", "P1"]
        close_out_edits.strike_entry(slice_dir, "B2", "duplicate of B1")
        assert run_cli("append", slice_dir, *DEFECT)[1].strip() == "B3"
        code, _, err = run_cli("relabel", slice_dir, "B3", "--by", "wrap-up",
                               "--note", "it is text, not code", "--kind", "prose")
        assert code == 0, err
        e = entry_of(slice_dir, "B3")
        assert e["kind"] == "prose"
        # the next prose is P2, the next defect B4: the id stays B3
        assert run_cli("append", slice_dir, *with_flags(DEFECT, kind="prose",
                                                        area=None))[1].strip() == "P2"
        assert run_cli("append", slice_dir, *DEFECT)[1].strip() == "B4"


# -- find_by_headline, live_entries ------------------------------------------------

def test_find_by_headline_and_live_entries_on_a_new_store():
    push = "Push HelmCharts by hand when its hold lifts"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        close_out_store.append_entry(slice_dir, "Outstanding actions", push, "b",
                                     consequence="none")
        close_out_store.append_entry(slice_dir, "Outstanding actions", "Settle V05", "b",
                                     consequence="none")
        close_out_store.append_entry(slice_dir, "Bugs", "presync traceback", "b",
                                     consequence="c", severity="minor")
        close_out_store.append_entry(slice_dir, "Notable events", "resumed", "b",
                                     consequence="none")
        close_out_store.append_entry(slice_dir, "Open questions and rulings", "which", "b",
                                     consequence="c")
        close_out_store.append_entry(slice_dir, "Suggestions", "an idea", "b", consequence="c")
        close_out_edits.strike_entry(slice_dir, "A2", "settled")
        find = close_out_store.find_by_headline
        assert find(slice_dir, "Outstanding actions", " Push  HelmCharts by hand\nwhen "
                                                      "its hold lifts ") == "A1"
        assert find(slice_dir, "Outstanding actions", "Settle V05") == "A2"   # struck
        assert find(slice_dir, "action", push) == "A1"
        assert find(slice_dir, "Bugs", "presync traceback") == "B1"
        assert find(slice_dir, "Bugs", "presync traceback · minor") == "B1"
        assert find(slice_dir, "Notable events", "resumed") == "E1"
        assert find(slice_dir, "Open questions and rulings", "which") == "D1"
        assert find(slice_dir, "Suggestions", "an idea") == "I1"
        assert find(slice_dir, "Outstanding actions", "Push HelmCharts by hand") is None
        assert find(slice_dir, "Suggestions", push) is None
        live = close_out_store.live_entries
        assert live(slice_dir, "Outstanding actions") == [("A1", push)]
        assert live(slice_dir, "Bugs") == [("B1", "presync traceback · minor")]
        for section in ("Notable events", "Open questions and rulings", "Suggestions"):
            assert len(live(slice_dir, section)) == 1
        for section in ("Summary", "Nope"):
            try:
                live(slice_dir, section)
                raise AssertionError(f"{section} must raise")
            except ReportError:
                pass


def test_live_ids_are_every_kind_s_unstruck_entries():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        assert close_out_store.live_ids(slice_dir) == set()
        close_out_store.append_entry(slice_dir, "test-gap", "no test pins it", "b", consequence="c")
        close_out_store.append_entry(slice_dir, "improvement", "an idea", "b", consequence="c")
        close_out_store.append_entry(slice_dir, "event", "resumed", "b", consequence="none")
        close_out_edits.strike_entry(slice_dir, "I1", "a duplicate")
        assert close_out_store.live_ids(slice_dir) == {"T1", "E1"}


def test_a_report_has_live_entries_until_the_last_is_struck():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        assert close_out_store.has_live_entries(slice_dir) is False
        # an event the table sends to the record, which waits for nobody
        eid = close_out_store.append_entry(slice_dir, "event", "resumed", "b", consequence="none")
        assert close_out_worklist.worklist(slice_dir) == []
        assert close_out_store.has_live_entries(slice_dir) is True
        close_out_edits.strike_entry(slice_dir, eid, "x")
        assert close_out_store.has_live_entries(slice_dir) is False


def test_slice_dir_of_accepts_the_directory_the_report_or_the_store():
    assert close_out_store.slice_dir_of("/s/007_x") == Path("/s/007_x")
    assert close_out_store.slice_dir_of("/s/007_x/close-out.md") == Path("/s/007_x")
    assert close_out_store.slice_dir_of("/s/007_x/close-out.json") == Path("/s/007_x")


# -- the lock ------------------------------------------------------------------------

def test_two_writers_interleaved_lose_nothing():
    """Every save made slow, so two writers without the lock would overwrite
    each other's work; with it, every append and every note lands."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        real_save = close_out_store._save

        def slow_save(d, data):
            time.sleep(0.002)
            real_save(d, data)

        errors: list[BaseException] = []

        def writer(n):
            try:
                for i in range(15):
                    close_out_store.append_entry(slice_dir, "event", f"w{n} e{i}", "b",
                                                 consequence="none")
                    close_out_edits.add_note(slice_dir, "B1", f"w{n}", f"note {i}")
            except BaseException as e:   # noqa: BLE001 — reported below
                errors.append(e)

        close_out_store._save = slow_save
        try:
            threads = [threading.Thread(target=writer, args=(n,), daemon=True)
                       for n in (1, 2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)
            assert not any(t.is_alive() for t in threads), "a writer hung"
        finally:
            close_out_store._save = real_save
        assert not errors, errors
        data = store(slice_dir)
        headlines = [e["headline"] for e in data["entries"] if e["kind"] == "event"]
        assert sorted(headlines) == sorted(f"w{n} e{i}" for n in (1, 2) for i in range(15))
        ids = [e["id"] for e in data["entries"]]
        assert len(ids) == len(set(ids)) == 31
        assert len(data["entries"][0]["notes"]) == 30


def test_a_filesystem_without_the_lock_still_takes_the_write():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        real = close_out_store.fcntl.flock

        def refuse(fd, op):
            raise OSError(38, "Function not implemented")

        close_out_store.fcntl.flock = refuse
        try:
            assert run_cli("append", slice_dir, *DEFECT)[1].strip() == "B1"
        finally:
            close_out_store.fcntl.flock = real
        assert len(store(slice_dir)["entries"]) == 1


def test_a_write_that_fails_leaves_the_store_as_it_was():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        before = _files(slice_dir)
        code, _, err = run_cli("note", slice_dir, "B9", "--by", "op", "--text", "t")
        assert code == 2 and "no entry B9" in err
        code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, impact="none"))
        assert code == 2
        assert _files(slice_dir) == before


# -- when an entry was created, and a store from before a field ---------------

def test_a_store_written_before_the_proposal_reads_as_without_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *ACTION)
        data = store(slice_dir)
        del data["entries"][0]["proposal"]
        (slice_dir / "close-out.json").write_text(json.dumps(data))
        close_out_document.render_report(slice_dir)
        assert "```action id=A1" in report(slice_dir)
        assert "**Proposal:**" not in report(slice_dir)
        assert "**Proposal:**" not in close_out_document.show_view(slice_dir, ["A1"])
        assert close_out_worklist.entry_counts(slice_dir)[close_out_worklist.NO_PROPOSAL] == 1
        close_out_wrap_up.propose_entry(slice_dir, "A1", "the operator", "Do it.")
        assert entry_of(slice_dir, "A1")["proposal"] == "Do it."
        assert entry_of(slice_dir, "A1")["notes"] == []


def test_an_entry_is_stamped_when_created_and_keeps_the_time_through_every_update():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        with clock(T1):
            run_cli("append", slice_dir, *DEFECT)                                 # B1
            eid = close_out_store.append_entry(slice_dir, "event", "an event", "b",
                                               consequence="none")
        assert entry_of(slice_dir, "B1")["created_at"] == T1
        assert entry_of(slice_dir, eid)["created_at"] == T1
        with clock(T2):
            close_out_edits.add_note(slice_dir, "B1", "code-reviewer", "a note")
            close_out_edits.amend_entry(slice_dir, "B1", amended_by="w", note="n",
                                        headline="controller: amended")
            close_out_wrap_up.propose_entry(slice_dir, "B1", WU, "Card it: a design.")
            close_out_document.render_report(slice_dir)
            close_out_edits.strike_entry(slice_dir, "B1", "fixed", by=WU, commit="a" * 40)
            close_out_edits.strike_entry(slice_dir, eid, "closed")
        b1 = entry_of(slice_dir, "B1")
        assert b1["strike"] and b1["headline"] == "controller: amended"
        assert b1["created_at"] == entry_of(slice_dir, eid)["created_at"] == T1


def test_a_store_from_before_the_creation_time_loads_renders_and_stays_without_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        with clock(T1):
            run_cli("append", slice_dir, *DEFECT)                                 # B1
            run_cli("append", slice_dir, *ACTION)                                 # A1
        close_out_document.render_report(slice_dir)
        rendered = (report(slice_dir), (slice_dir / close_out_store.RECORD_NAME).read_text(),
                    close_out_document.show_view(slice_dir),
                    close_out_worklist.list_view(slice_dir))
        assert not any(T1 in text or "created_at" in text for text in rendered)
        old = store(slice_dir)
        for entry in old["entries"]:
            del entry["created_at"]
        (slice_dir / "close-out.json").write_text(json.dumps(old, indent=2) + "\n")
        close_out_document.render_report(slice_dir)
        assert (report(slice_dir), (slice_dir / close_out_store.RECORD_NAME).read_text(),
                close_out_document.show_view(slice_dir),
                close_out_worklist.list_view(slice_dir)) == rendered
        close_out_edits.add_note(slice_dir, "B1", "code-reviewer", "a note")
        close_out_edits.amend_entry(slice_dir, "A1", amended_by="w", note="n",
                                    headline="controller: amended")
        assert not any("created_at" in e for e in store(slice_dir)["entries"])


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
