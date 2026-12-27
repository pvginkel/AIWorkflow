"""Tests for run_report — the close-out report as the driver makes it, enters its stops in it,
renders it and stamps its header.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_report.py` or via pytest.
"""

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import run_report  # noqa: E402
from close_out_store import append_entry  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    entries_in_full,
    green_sweep,
    load_report,
    load_state,
    make_slice,
    merged_state,
    rc,
    resume_state,
)

# -- the close-out report -----------------------------------------------------
#
# Every out-of-scope observation goes in <slice>/close-out.md; the driver
# creates it (idempotently), points every dispatch at it and at close_out.py
# (the only way to write to it), appends its own deterministic entries,
# records what the header needs (bail-outs, appended phases), renders it
# before the doc phase and at completion, and stamps the header when the
# run completes.

CLOSE_OUT_TOOL = str(Path(__file__).resolve().parent / "close_out.py")

def test_run_start_creates_and_commits_the_report_once():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        record = (slice_dir / "close-out-record.md").read_text()
        assert record.startswith("# Close-out record — slice 074 — test slice\n")
        specs = r.fake_git.specs_ops()
        creates = [c for c in specs if c[2] == "commit"
                   and c[4] == "slice 074: close-out report"]
        assert len(creates) == 1
        # A run started with the plan loop's report in place leaves it be.
        (slice_dir / "state.json").unlink()
        append_entry(slice_dir, "event", "planning saw something",
                     "body", consequence="none")
        plan = (slice_dir / "plan.md").read_text()
        (slice_dir / "plan.md").write_text(re.sub(r" ✅ DONE \S+", "", plan))
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], repo_root=repo)
        assert run_to_exit(r2) == 0
        assert "### E1 — planning saw something" in load_report(slice_dir)
        assert not [c for c in r2.fake_git.specs_ops()
                    if c[2] == "commit" and c[4] == "slice 074: close-out report"]


def test_resume_creates_the_report_when_the_run_predates_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        assert (slice_dir / "close-out.json").exists()
        assert any(c[2] == "commit" and "close-out report" in c[4]
                   for c in r.fake_git.specs_ops())


def test_every_dispatch_carries_the_report_path():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        script = [
            V["exec_done"], FIXER_ISSUES,             # executor, the fixer,
            V["exec_done"],                           # gate-fix
            V["review_issues"], V["exec_done"],       # round 1 + review-fix
            V["review_signoff"],
            *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        pointer = f"close-out report is {slice_dir / 'close-out.md'}"
        by_role = {}
        for role, prompt in r.prompts:
            by_role.setdefault(role, []).append(prompt)
        # the gate's test-fixer hands back to the driver, never to the report
        assert not any(pointer in p for p in by_role.pop("test-fixer"))
        # initial executor, gate-fix round, review-fix round
        assert len(by_role["code-writer"]) == 3
        assert all(pointer in p for p in by_role["code-writer"])
        # round 1 full review and the round 2 delta review
        assert len(by_role["code-reviewer"]) == 2
        assert all(pointer in p for p in by_role["code-reviewer"])
        assert all(pointer in p for p in by_role["test-agent"])
        assert all(pointer in p for p in by_role["doc-writer"])
        # …and the tool, in the one dispatch line — the installed
        # close_out.py by absolute path, in the invocation and in the
        # pointer to its labels, the ban on hand edits, and `append`'s
        # arguments — never restated within a prompt.
        report = slice_dir / "close-out.md"
        for _, prompt in [(role, p) for role, p in r.prompts
                          if role != "test-fixer"]:
            assert prompt.count(CLOSE_OUT_TOOL) == 2, prompt
            assert f"`python3 {CLOSE_OUT_TOOL}\n<verb> {report} …`" in prompt
            assert f"`python3 {CLOSE_OUT_TOOL} labels` prints" in prompt
            assert "never edit either file by hand" in prompt
            assert prompt.count("close_out.py append <close-out.md> --kind") == 1
        # and no prompt still speaks of cards — but for the ruling words
        # `append`'s --proposal names
        append = close_out.verb_usage("append")
        assert not any("card" in p.replace(append, "") for _, p in r.prompts)


def test_report_is_rendered_before_the_doc_phase_and_at_completion():
    """A run that stalls in the doc phase leaves a report that can be read,
    so the driver renders before dispatching the doc-writer: the asks by
    route, graded entries first, struck entries' headings in the record's
    Record. The wrap-up the unlabelled entries wait for has rendered once
    before that, when it was over, and completion renders again (idempotent)
    and then stamps."""
    plant = {}

    def plant_entries(loop):
        # The review's session leaves entries in arrival order, one of
        # them struck — no write renders.
        d = loop.slice_dir
        append_entry(d, "Bugs", "a nit", "b1", consequence="c1",
                     provenance="read P1 r1", severity="nit")
        append_entry(d, "Bugs", "the major one", "b2",
                     consequence="c2", provenance="witnessed P2",
                     severity="major")
        append_entry(d, "Bugs", "a minor", "b3", consequence="c3",
                     provenance="read P1 r1", severity="minor")
        close_out_edits.strike_entry(d, "B1", "dup of B3")
        plant["planted"] = load_report(d)

    def snapshot(loop):
        plant["at_doc_dispatch"] = (
            loop.slice_dir / "close-out-record.md").read_text()

    script = [
        V["exec_done"], (*V["review_signoff"], plant_entries),
        (*V["doc_done"], snapshot), V["test_clean"],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert plant["planted"] == "", "no write renders"
        seen = plant["at_doc_dispatch"]
        # Rendered when the doc-writer was dispatched: the unlabelled
        # defects asked, major before minor; the struck nit's heading in the
        # Record, its body in the store.
        body = seen[seen.index("\n## "):]
        assert (body.index("## Asked")
                < body.index("### B2 — the major one · major")
                < body.index("### B3 — a minor · minor")
                < body.index("## Record")
                < body.index("### ~~B1 — a nit · nit~~ — dup of B3"))
        assert "b1\n" not in body
        doc = (slice_dir / "close-out.md").read_text()
        assert doc.index("## the major one") < doc.index("## a minor")
        # Completion rendered again and stamped: byte-identical sections,
        # header stamped, counts unchanged.
        final = (slice_dir / "close-out-record.md").read_text()
        assert final[final.index("\n## "):] == body
        assert "<not yet stamped>" not in final
        log = (slice_dir / "log.txt").read_text()
        assert ("close-out report: to you 0 · card requests 0 · wrap-up 0 · "
                "unlabelled 2 · closed 0 · record 0 — A 0 · D 0 · E 0 · B 2 · "
                "P 0 · T 0 · I 0") in log
        assert log.count("close-out rendered: ") == 3
        assert ("close-out rendered: close-out-record.md and close-out.md written: "
                "2 asks") in log
        assert len(r.wrap_up_sessions) == 1


def test_bail_outs_and_appended_phases_are_recorded_for_the_header():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "blocked",
                                                       "summary": "no creds"})],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        state = load_state(slice_dir)
        assert [b["reason"] for b in state["bailouts"]] == ["blocked"]
        assert state["bailouts"][0]["phase"] == "1"
        assert state["bailouts"][0]["question"] is False
        # The count survives the resume that unlinks bailout.json, and an
        # acceptance round's appended phase is recorded as appended, not
        # planned.
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("2", "The gap")),
            V["exec_done"], V["review_signoff"],
            *TAIL,
        ]
        r2 = ScriptedLoop(slice_dir, script, resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        state = load_state(slice_dir)
        assert len(state["bailouts"]) == 1
        assert state["known_phases"] == ["1", "2"]
        assert state["appended_phases"] == ["2"]
        # The header is stamped from that state when the run completes.
        report = load_report(slice_dir)
        assert "<not yet stamped>" not in report
        header = report[report.index("Run:"):report.index("\n## ")]
        header = " ".join(header.split())
        assert "2 phases (1 planned, P2 appended)" in header
        assert "1 bail-out" in header
        assert "2 acceptance rounds" in header
        assert "doc phase done" in header
        assert "$" not in header      # the header carries no cost
        log = (slice_dir / "log.txt").read_text()
        # the one event is that bail, written by the resume, in the record
        assert ("close-out report: to you 0 · card requests 0 · wrap-up 0 · "
                "unlabelled 0 · closed 0 · record 1 — A 0 · D 0 · E 1 · B 0") in log


def test_a_bail_renders_the_report_and_commits_nothing():
    """A run that stops leaves its report rendered from the store as it
    stood — the header naming the stage it stopped in — and the files as
    they are: a bail adds no commit."""
    def appends(loop):
        append_entry(loop.slice_dir, "defect", "found on the way", "b",
                     consequence="c")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "blocked",
                                                       "summary": "no creds"},
                                      appends)],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        report = load_report(slice_dir)
        assert "### B1 — found on the way" in report
        assert "run bailed in its phases" in " ".join(report.split())
        assert ("close-out rendered: close-out-record.md and close-out.md written: 1 ask"
                in (slice_dir / "log.txt").read_text())
        commits = [c for c in r.fake_git.specs_ops() if c[2] == "commit"]
        assert [c[4] for c in commits] == ["slice 074: close-out report"]

    # A render that fails is logged; the bail keeps its code.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def breaks_the_store(loop):
            (loop.slice_dir / "close-out.json").write_text("{ torn")

        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "question",
                                                       "summary": "which?"},
                                      breaks_the_store)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        assert "close-out not rendered: " in (slice_dir / "log.txt").read_text()


def test_every_stop_becomes_one_notable_event_written_by_the_resume():
    """The report's Events said the run recorded no bail-out beneath a
    header counting one. Each stop is written once its resume has the report
    and the spec tree back — once, however many resumes follow."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "blocked", "summary": "no creds for the registry"})],
            repo_root=repo)
        assert run_to_exit(r1) == 3
        row, = load_state(slice_dir)["bailouts"]
        assert row["details"] == "no creds for the registry"
        assert row["run_phase"] == "phases" and "reported" not in row
        assert "### E" not in entries_in_full(slice_dir), "not while stopped"

        r2 = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "question", "summary": "which registry, prod or dev?"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 4
        events = entries_in_full(slice_dir)
        assert "### E1 — Run stopped (blocked) in P1\n" in events
        assert "> no creds for the registry" in events
        assert "resumed" in events
        assert ("**Provenance:** witnessed — the driver's bail record in "
                "state.json") in events
        assert "**Consequence:** none the loop acts on" in events
        assert "### E2" not in events, "the question is still open"
        first, second = load_state(slice_dir)["bailouts"]
        assert first["reported"] is True and "reported" not in second

        r3 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r3) == 0
        events = entries_in_full(slice_dir)
        assert events.count("Run stopped (blocked) in P1") == 1
        assert "### E2 — Run paused for an operator question in P1\n" \
            in events
        assert "> which registry, prod or dev?" in events
        assert "### E3" not in events
        assert all(b["reported"] for b in load_state(slice_dir)["bailouts"])


def test_a_run_action_stop_is_a_notable_event_in_its_own_words():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "action", "summary": "Run the plan Job at abc123.",
            "paste_back": "its last line"})], repo_root=repo)
        assert run_to_exit(r1) == 4
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        events = entries_in_full(slice_dir)
        assert "### E1 — Run paused for an action outside the run in P1\n" \
            in events
        assert ("The action, as the driver recorded it:\n\n"
                "> Run the plan Job at abc123.") in events
        assert ("**Consequence:** none the loop acts on — the action was "
                "done and what was pasted back was in before the run resumed "
                "where it paused") in events.replace("\n", " ")
        assert "operator question" not in events
        assert "The question, as" not in events


def test_a_resume_that_dispatches_nothing_reports_the_stop_at_completion():
    """An acceptance round whose verdict was written as the run died, with
    nothing left to run behind it: the resume takes the verdict and completes
    without a session. It enters the stop as it takes it, and where that entry
    could not be written, once more when the run is over."""
    refused = iter([close_out_store.ReportError("the store is locked")])

    def busy(*args, **kw):
        for error in refused:
            raise error
        return close_out_store.append_entry(*args, **kw)
    with tempfile.TemporaryDirectory() as tmp, patched(
            run_report, append_entry=busy):
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)],
            config=rc(doc=False))
        state = merged_state(repo, "acceptance", **green_sweep(repo))
        state["bailouts"] = [
            {"reason": "blocked", "phase": None, "question": False,
             "ts": "2026-09-21T08:00:00.000000+02:00", "run_phase": "delivery",
             "details": "the cluster was down"}]
        verdict_path = slice_dir / "test_phase_result_r1.json"
        verdict_path.write_text(json.dumps(V["test_clean"][1]))
        state.update(test_rounds=1, in_flight={
            "role": "test-agent", "phase": None, "round": 1,
            "verdict_path": str(verdict_path)})
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.spawned and not r.wrap_up_sessions
        assert ("### E1 — Run stopped (blocked) in the delivery"
                in entries_in_full(slice_dir))
        assert load_state(slice_dir)["bailouts"][0]["reported"] is True


def test_a_stop_outside_a_phase_and_a_row_without_details_are_reported():
    """No phase named: the stage the run stopped in heads the entry. A row an
    earlier driver wrote has no details, and says where they are."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "acceptance")
        state["bailouts"] = [
            {"reason": "unpushed", "phase": None, "question": False,
             "ts": "2026-09-20T10:11:12.000000+02:00"},
            {"reason": "blocked", "phase": None, "question": False,
             "ts": "2026-09-21T08:00:00.000000+02:00",
             "run_phase": "acceptance",
             "details": "the cluster was down\n\n### not a heading"}]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 0
        events = entries_in_full(slice_dir)
        assert "### E1 — Run stopped (unpushed) outside any phase" in events
        assert "the stop is in full in log.txt" in events
        assert "Stopped 2026-09-20 10:11; resumed" in events
        assert "### E2 — Run stopped (blocked) at acceptance" in events
        # quoted, so an agent's text can never open an entry of its own
        assert "> ### not a heading" in events and "### E3" not in events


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
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
