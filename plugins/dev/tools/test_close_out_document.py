"""Tests for close_out_document — the document Pilot reads, the record beside it, the run's
header, and `show`.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_document.py` or via pytest.
"""

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_checks  # noqa: E402
import asks_document  # noqa: E402
import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import close_out_text  # noqa: E402
import close_out_wrap_up  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    STATE,
    _every_place,
    _files,
    answer,
    make_slice,
    report,
    run_cli,
    store,
    with_flags,
)

# -- render ----------------------------------------------------------------------

def test_render_header_with_and_without_state_and_stamp():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        try:
            close_out_document.stamp_header(slice_dir)
            raise AssertionError("no state.json must raise")
        except ReportError as e:
            assert "state.json" in str(e)
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        header = close_out_document.stamp_header(slice_dir)
        assert header == ("Run: 2026-08-14 19:49 → 23:53 · 11 phases (8 planned, "
                          "P9, P10, P11 appended) · 2 bail-outs · doc phase "
                          "done · 1 acceptance round")
        text = (slice_dir / "close-out-record.md").read_text()
        assert "<not yet stamped>" not in text
        block = text[text.index("Run:"):]
        assert " ".join(block.split())[:len(header)] == header
        # an old state file's cost block is ignored: the header carries no cost
        state = dict(STATE, cost={"cost_usd": 118.41, "planner_share": 0.18,
                                  "research_share": 0.04, "rework_share": 0.14})
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert close_out_document.stamp_header(slice_dir) == header
        record = (slice_dir / "close-out-record.md").read_text()
        assert record.count("Run:") == 1
        # wrapped at the report's width
        assert all(len(line) <= close_out_text.HEADER_WIDTH for line in record.splitlines())
        # the document opens on its first ask: the run is the record's alone
        run_cli("append", slice_dir, *ACTION)
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        assert "Run:" not in doc and "**The run.**" not in doc
        assert doc.split("---\n\n", 1)[1].startswith("## "), doc


def test_the_close_out_is_titled_by_the_plans_one_liner():
    """The title and the record's heading say the slice as planned — the
    plan's `# Slice NNN — <what ships>` — not the folder name triage gave
    it, which planning may have moved on from; the folder's words only where
    plan.md has no such line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, name="002_marks_last_line_common_words")
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        close_out_document.render_report(slice_dir)
        assert "title: Close-out of slice 002 — marks last line common words\n" in \
            report(slice_dir)
        (slice_dir / "plan.md").write_text(
            "# Slice 002 — A word keeps its combining marks, and top leaves common "
            "words out\n\n## Requirements / rulings\n")
        close_out_document.render_report(slice_dir)
        assert ("title: Close-out of slice 002 — A word keeps its combining marks, and "
                "top leaves common words out\n") in report(slice_dir)
        assert (slice_dir / "close-out-record.md").read_text().startswith(
            "# Close-out record — slice 002 — A word keeps its combining marks, and top "
            "leaves common words out\n")


def test_render_writes_the_asks_as_the_document_pilot_reads():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _every_place(tmp)
        said = close_out_document.render_report(slice_dir, step="T7")
        assert said == "close-out-record.md and close-out.md written: 9 asks"
        doc = report(slice_dir)
        blocks = asks_document.read_back(doc)
        assert {bid: b["kind"] for bid, b in blocks.items()} == {
            "A1": "action", "D1": "decision", "B1": "decision", "B3": "decision",
            "B4": "decision", "B5": "decision", "B2": "decision", "B6": "question",
            "B7": "question"}
        assert all(not b["lines"] for b in blocks.values())
        # what comes to the operator, then the card requests, then what no wrap-up
        # reached, then what nobody routed — each by grade, kind and id
        heads = re.findall(r"^## (.+)$", doc, re.M)
        assert len(heads) == 9
        assert doc.startswith(
            "---\ntitle: Close-out of slice 007 — argocd tools presync hook\n"
            "summary: \"Slice 007's close-out: what is yours to rule or to do, the cards "
            "asked for, what no wrap-up reached and what nobody routed\"\nstep: T7\n---\n")
        # it opens on its first ask; the run's account is the record's
        assert doc.split("---\n\n", 1)[1].startswith("## "), doc
        assert "**The run.**" not in doc and "**What shipped.**" not in doc
        record = (slice_dir / "close-out-record.md").read_text()
        assert "**What shipped.** P1 the hook." in record
        assert "**The wrap-up** fixed B9, a commit each." in record
        # the blocks, each as its kind takes it
        assert ("```action id=A1\noptions:\n  - Done\n  - Not possible: say why\n"
                "check: file .:jobs/nightly.yaml\n```") in doc
        assert ("```decision id=D1\noptions:\n  - Keep it: nothing changes\n"
                "  - Change it: costs a release\nrecommend: Keep it\n```") in doc
        assert "```decision id=B1\nproposal: \"Card it: it needs a design.\"\n```" in doc
        assert ("```decision id=B4\nproposal: Hold it for slice 077, which is not created "
                "yet.\n```") in doc
        assert ("```decision id=B5\nproposal: Add a phase to slice 051's plan, or rule on "
                "its run.\n```") in doc
        assert "```question id=B7\n```" in doc
        # the prose above each block: an action's proposal, the consequence, the
        # provenance; no note, no route, no grade, no labels
        assert ("**Proposal:** Do it before the next run: one command.\n\n**Consequence:** "
                "an operator reads a wrong status\n\n**Provenance:** witnessed — "
                "code-reviewer, P3 r1\n\n```action id=A1") in doc
        assert "still true" not in doc
        # a restated entry's section is its restatement, a heading in its text
        # escaped and one inside a fence left alone
        assert ("## edit the page, on your word\n\n\\## the page, as it would be\n\n```\n"
                "# k\n```\n\nthe rule that reserves it\n\n**Consequence:** an operator "
                "reads a wrong status\n\n**Provenance:** witnessed — code-reviewer, P3 r1"
                "\n\n```decision id=B3\nproposal: edit the page; a rule reserves it\n```"
                ) in doc
        assert "**Not reached.** The table gave this entry to the wrap-up" in doc
        assert "**Unlabelled.** The entry carries no labels" in doc
        assert "**For slice 077**, which no folder holds yet." in doc
        for gone in ("**Route:**", "**Triage:**", "**Disposition:**", " · minor",
                     "**Latest**", "due"):
            assert gone not in doc, gone
        # the document is one Pilot takes: the store it came from has no fault
        assert asks_checks.problems(close_out_document._document(
            close_out_store._read_store(slice_dir), slice_dir)) == []
        # the record holds what the document leaves out
        record = (slice_dir / "close-out-record.md").read_text()
        assert record.startswith("# Close-out record — slice 007 — argocd tools presync hook"
                                 "\n\nRun: 2026-08-14 19:49 → 23:53")
        assert re.findall(r"^## (.+)$", record, re.M) == ["Asked", "Closed", "Record"]
        # what the document asks, with the trail its section leaves out: the
        # author's own text where a restatement took its place, every note, the
        # wrap-up's mark
        asked = record[record.index("## Asked"):record.index("## Closed")]
        assert ("### B3 — edit the page, on your word\n\n**As its author wrote it:** "
                "controller: the status line is wrong\n\n\\## the page\n\n```\n# k\n```"
                "\n\n**Consequence:** an operator reads a wrong status") in asked
        assert ("**wrap-up, 2026-08-14.** asks for the operator's word: edit the page; a "
                "rule reserves it") in asked
        assert ("### B6 — controller: the status line is wrong\n\n**consult 1, "
                "2026-08-14.** still true") in asked
        assert "### D1 — " in asked and "### A1 — " in asked
        closed = record[record.index("## Closed"):record.index("## Record")]
        assert "### B8 — controller: the status line is wrong" in closed
        assert "**Route:** closed — it needs a fault" in closed
        assert ("### ~~B9 — controller: the status line is wrong~~ — fixed (abc1234); "
                "struck by wrap-up") in record
        assert "### E1 — resumed" in record
        # rendering again changes nothing
        before = _files(slice_dir)
        close_out_document.render_report(slice_dir)
        assert _files(slice_dir) == before
        assert store(slice_dir)["step"] == "T7"


def test_render_leaves_a_written_back_document_and_removes_one_left_with_no_ask():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        assert close_out_document.render_report(slice_dir) == \
            "close-out-record.md written; nothing to ask, so no close-out.md"
        assert not (slice_dir / "close-out.md").exists()
        run_cli("append", slice_dir, *ACTION)
        close_out_document.render_report(slice_dir)
        assert (slice_dir / "close-out.md").exists()
        close_out_edits.strike_entry(slice_dir, "A1", "done after all")
        close_out_document.render_report(slice_dir)
        assert not (slice_dir / "close-out.md").exists()
        run_cli("append", slice_dir, *ACTION)                                    # A2
        close_out_document.render_report(slice_dir)
        written = report(slice_dir).replace("```action id=A2\n",
                                            "```action id=A2\ndone: 2026-10-30T12:00:00Z\n")
        (slice_dir / "close-out.md").write_text(written)
        run_cli("append", slice_dir, *DEFECT)
        assert close_out_document.render_report(slice_dir) == (
            "close-out-record.md written; close-out.md left as Pilot wrote it back "
            "(answers on A2): `absorb` reads it")
        assert report(slice_dir) == written
        # a store Pilot would refuse is refused, naming the entry, the record written
        data = store(slice_dir)
        data["entries"][-1]["headline"] = "ends in a mark #"
        (slice_dir / "close-out.json").write_text(json.dumps(data))
        (slice_dir / "close-out.md").unlink()
        try:
            close_out_document.render_report(slice_dir)
            raise AssertionError("a heading Pilot reads otherwise must raise")
        except ReportError as e:
            assert "ask B1: the headline ends in `#`" in str(e) and "`amend`" in str(e)


def test_the_record_show_and_document_escape_an_authors_less_than_outside_code():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        code, _, err = run_cli("append", slice_dir, *with_flags(
            ACTION, headline="controller: the <time> line is wrong",
            body="It shows `<time>` raw and <time> after.",
            proposal="Fix the <time> line: `fmt(<time>)`."))
        assert code == 0, err
        code, _, err = run_cli(
            "append", slice_dir,
            *with_flags(ACTION, kind="decision", proposal=None,
                        headline="which <tag> the line keeps"),
            "--option", "Keep <it>", "nothing changes", "--option", "Change it",
            "costs a release", "--recommend", "Keep <it>")
        assert code == 0, err
        close_out_document.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        assert "A1 — controller: the \\<time> line is wrong" in record
        assert "D1 — which \\<tag> the line keeps" in record
        assert "Run: \\<not yet stamped>" in record
        assert "<" not in record.replace("\\<", "")
        document = report(slice_dir)
        for line in ("## controller: the \\<time> line is wrong",
                     "It shows `<time>` raw and \\<time> after.",
                     "**Proposal:** Fix the \\<time> line: `fmt(<time>)`.",
                     "## which \\<tag> the line keeps",
                     "  - Keep <it>: nothing changes", "recommend: Keep <it>"):
            assert f"\n{line}\n" in document, line
        shown = close_out_document.show_view(slice_dir, ["A1", "D1"])
        assert "It shows `<time>` raw and \\<time> after." in shown
        assert "- **Keep \\<it>** (recommended): nothing changes" in shown


# -- the run header -----------------------------------------------------------

def test_run_header_pieces():
    """What the state does not carry is left out; a bailed run names its
    stage; operator questions are counted among the bail-outs."""
    state = {"created_at": "2026-08-14T19:49:12+02:00",
             "updated_at": "2026-08-15T01:02:03+02:00",
             "run_phase": "bailed", "known_phases": ["1"], "test_rounds": 0}
    assert close_out_document.run_header(state) == (
        "Run: 2026-08-14 19:49 → 2026-08-15 01:02 · 1 phase · 0 acceptance rounds · run bailed")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "bailout.json").write_text("{}")
        assert close_out_document.run_header({"run_phase": "docs"}, slice_dir) == \
            "Run: run bailed in the doc phase"
    state = dict(STATE, bailouts=[{"question": True}, {"question": False}])
    assert "2 bail-outs (1 operator question)" in close_out_document.run_header(state)
    assert "· 0 bail-outs ·" in close_out_document.run_header(dict(STATE, bailouts=[]))


def test_run_header_says_what_the_wrap_up_did():
    """`wrap-up landed` or `wrap-up left out`, before the doc phase's piece,
    nothing for a wrap-up nothing waited for. An older plugin ran the doc
    phase's ladder for the wrap-up alone in a project with none (`writer:
    false`), and that is no doc phase done."""
    def header(**wrap_up):
        return close_out_document.run_header(dict(STATE, wrap_up=wrap_up))
    said = " · doc phase done · 1 acceptance round"
    assert header(outcome="landed").endswith("· wrap-up landed" + said)
    assert header(outcome="left_out", reason="the session timed out after 7200s"
                  ).endswith("· wrap-up left out" + said)
    for quiet in (header(outcome="skipped"), header(outcome=None),
                  close_out_document.run_header(STATE)):
        assert "wrap-up" not in quiet
        assert quiet.endswith(said)
    no_writer = dict(STATE, doc_phase={"stage": "done", "writer": False},
                     wrap_up={"outcome": "landed"})
    text = close_out_document.run_header(no_writer)
    assert "doc phase" not in text
    assert text.endswith("· wrap-up landed · 1 acceptance round")


def test_run_header_counts_the_runs_own_deliveries():
    """In the order the steps are taken, the fixes pass's rounds apart."""
    rounds = [{"round": 1}, {"round": 2}, {"round": 3, "pass": "fixes"}]
    text = close_out_document.run_header(dict(STATE, delivery={"rounds": rounds}))
    assert text.endswith("· doc phase done · 2 deliveries · 1 acceptance round")
    for none in (None, {}, {"rounds": rounds[2:]}):
        assert "deliver" not in close_out_document.run_header(dict(STATE, delivery=none))
    for stage, said in (("delivery", "run in delivery"), ("phases", "run in its phases"),
                        ("sweep", "run in the full test run"),
                        ("consult", "run consult")):    # an older plugin's
        assert close_out_document.run_header({"run_phase": stage}) == f"Run: {said}"


def test_run_header_counts_the_split_phases_among_the_appended():
    """Refactoring's phases are kept apart from `appended_phases`, in
    its record, and are appended all the same."""
    state = dict(STATE, known_phases=[*STATE["known_phases"], "12"],
                 refactor={"phases": {"12": {"target": "app"}}, "left": []})
    assert "12 phases (8 planned, P9, P10, P11, P12 appended)" \
        in close_out_document.run_header(state)


# -- show ---------------------------------------------------------------------

def test_show_prints_entries_in_full_by_id_or_every_live_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *ACTION)                                    # A1
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="minor"))      # B1
        close_out_edits.add_note(slice_dir, "B1", "consult 1", "still true after P4",
                                 date="2026-10-01")
        close_out_wrap_up.leave_entry(slice_dir, "B1", "wrap-up", "the path is dead code",
                                      date="2026-10-01")
        close_out_store.append_entry(slice_dir, "event", "resumed", "ok", consequence="none")
        run_cli("append", slice_dir, *DEFECT)                                    # B2
        close_out_edits.strike_entry(slice_dir, "B2", "dup of B1", by="consult 1")
        answer(slice_dir, "A1", answer="do it", by="pvginkel")
        code, out, err = run_cli("show", slice_dir / "close-out.md", "B1", "A1")
        assert code == 0, err
        b1, a1 = out.rstrip("\n").split("\n\n### A1 — ")
        assert b1.startswith(
            "### B1 — controller: the status line is wrong · minor\n\nthe body\n\n"
            "consult 1, 2026-10-01 — still true after P4\n\n"
            "wrap-up, 2026-10-01 — looked and left it: the path is dead code\n\n"
            "**Consequence:** an operator reads a wrong status\n\n**Triage:** defect · ")
        assert b1.endswith(
            "\n**Provenance:** witnessed — code-reviewer, P3 r1\n"
            "**Route:** closed — the wrap-up looked and left it")
        assert "**Proposal:**" not in b1
        assert a1.startswith(
            "controller: the status line is wrong\n\nthe body\n\n"
            "**Proposal:** Do it before the next run: one command.\n\n"
            "**Consequence:** an operator reads a wrong status\n\n"
            "**Triage:** action · shows on an ordinary condition · breaks a flow · silent\n"
            "**Provenance:** witnessed — code-reviewer, P3 r1\n"
            "**Route:** to you — an action\n**Ruling:** answer: do it · by pvginkel")
        # a struck entry by its id: its struck heading, no Route
        code, out, _ = run_cli("show", slice_dir, "B2")
        assert out.startswith("### ~~B2 — controller: the status line is wrong~~ — dup "
                              "of B1; struck by consult 1\n\nthe body\n\n")
        assert "**Route:**" not in out and "**Triage:** defect" in out
        # without an id: every live entry, under its section, in the report's order
        code, out, _ = run_cli("show", slice_dir)
        assert code == 0
        assert re.findall(r"^#{2,3} .*?(?= —|$)", out, re.M) == [
            "## Comes to you", "### A1", "## Closed", "### B1", "## Record", "### E1"]
        assert "ok\n\n**Consequence:** none" in out and "B2" not in out
        code, _, err = run_cli("show", slice_dir, "B9")
        assert code == 2 and "no entry B9" in err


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
