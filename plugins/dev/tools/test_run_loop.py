"""Tests for run_loop.RunLoop — the phased-plan loop as a state machine.

Sessions, git, kc's project list, and the deterministic test gate are faked:
each test scripts the sequence of (role, outcome) verdicts it expects the
driver to request — plus the gate's green/red sequence — and asserts on
transitions, caps, plan stamps, state.json, and bail-outs. No kc session is
created, no claude process is spawned, and no real suite runs.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_loop.py` or via pytest.
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


import asks_checks  # noqa: E402
import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_fixes  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_slices  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
import detached_run  # noqa: E402
import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import loop_basics  # noqa: E402
import loop_errors  # noqa: E402
import loop_halts  # noqa: E402
import loop_locks  # noqa: E402
import plugin_install  # noqa: E402
import role_verdicts  # noqa: E402
import run_questions  # noqa: E402
import run_report  # noqa: E402
import spec_repo_push  # noqa: E402
import testkit_fixes  # noqa: E402
from close_out_store import append_entry  # noqa: E402
from tail_prompts import (  # noqa: E402
    MECHANICAL_RESIDUE,
    WRAP_UP_LANDING_CONSEQUENCE,
    WRAP_UP_LEFT_OUT_CONSEQUENCE,
)
from testkit_detached_run import exit_record, run_record  # noqa: E402
from testkit_doc_gate import (  # noqa: E402
    BACK,
    FRONT,
    OF_BOTH,
    doc_gate,
    gate_record,
    in_the_split,
    log_of,
    lost_on_test,  # noqa: E402
    selecting_tail,
    suite_greens,
)
from testkit_docs import halted_before  # noqa: E402
from testkit_driver import (  # noqa: E402
    PROJECT,
    Bailout,
    RunLoop,
    environment_id,  # noqa: E402
    patched,
    run_loop,
)
from testkit_environment import (  # noqa: E402
    LOST_LINE,
)
from testkit_fixes import (  # noqa: E402
    FIX_LABELS,
    FIXES,
    FIXES_DONE,
    FixesLoop,
    doing,
    entry_in,
    fix_in,
    fixes_to_exit,
    fixes_world,
    left_out_world,
    reports,
    ruled_fix,
    takes_back,
)
from testkit_gate import (  # noqa: E402
    APP_TEST,
    CEXEC_MISSING,
    COVERAGE_BAR,
)
from testkit_git import (  # noqa: E402
    commit_file,
    edit,
    plain_git,
    pushed,
    real_log,
    sh,
)
from testkit_locks import ago, driver_record, live_process  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    TIMED_OUT,
    WEEKLY_LIMIT_TEXT,
    RealGitLoop,
    ScriptedLoop,
    SpawningLoop,
    V,
    call,
    dry_run_from,
    dry_run_repo,
    run_to_exit,
    same_repos,
    wait,
)
from testkit_measured import (  # noqa: E402  # noqa: E402
    SELECTING_RC,
)
from testkit_phase import (  # noqa: E402
    gated_specs,
    specs_as_target,
    specs_phase,
)
from testkit_script import (  # noqa: E402
    FIXER_ISSUES,
    FIXER_UNPLACED,
    coded,
    committing_in,
    pushes_the_slice,  # noqa: E402
)
from testkit_slice import (  # noqa: E402
    DOC_SELECTING_RC,
    DOCS,
    GITHUB,
    SETUP_ARGV,
    T_OLD,
    T_RACE,
    T_SORT,
    append_phase,
    component_argv,
    creating_plan,
    doc_run,
    entries_in_full,
    entry_of_store,
    flat,
    green_sweep,
    held_sibling_slice,
    kc_lists,
    kc_said,
    load_report,
    load_state,
    make_sibling,
    make_slice,
    merged_state,
    phase_section,
    plant_waiting,
    pushes,
    put_asides,
    pytest_red,
    rc,
    records_in,
    resume_state,
    rows_of,
    ruled_plan,
    sibling_phase_slice,
    tail_world,
    the_one_entry,
    with_state,  # noqa: E402
    write_criteria,
)
from testkit_spec_push import (  # noqa: E402
    SPEC_KEYS,
    diverge,
    in_origin,
    on_a_hand_branch,
    origin_main,
    spec_note,
    spec_with_origin,
)
from testkit_step_lists import (  # noqa: E402
    advancing,
    close_out_step,
    fake_clock,
    pilot,
    sent_step,
    still_clock,  # noqa: E402
)
from testkit_sweep import (  # noqa: E402
    API,
    counted,
    kc_pytest_out,
    verbs,
)
from testkit_verdicts import (  # noqa: E402
    BLOCKER,
)
from testkit_wrap_up import (  # noqa: E402  # noqa: E402
    SW1,
    W1,
    WRAP,
    WRAP_DONE,
    criterion,
    wrap_script,
    wrap_up_fixes,
    wraps_up,
)

# -- a spec-repo phase naming the slice tree (AIWF-168) -----------------------
#
# PilotApp slice 037's P17 had the run edit the slice's own slice.md, and the
# driver takes every change a spec-repo phase makes under `slices/` back out
# at its merge: a criterion no run could earn, caught only by the plan review.

def test_a_dry_run_lists_a_spec_repo_phase_that_names_the_slice_tree():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs_target = specs_as_target(tmp)
        named = "`slices/074_test_slice/slice.md` drops the clause.\n"
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Done", specs_target, done=True, body=named)
            + "\n" + phase_section("2", "Code", PROJECT, body=named)
            + "\n" + phase_section("3", "Its record", specs_target,
                                   body=named)
            + "\n" + phase_section("4", "Read it", specs_target,
                                   body="Per `slices/074_test_slice/slice.md:"
                                        "12`, `decisions.md` gains a row.\n"))
        loop = RunLoop(slice_dir, resume=False)
        loop._spec_root = (Path(tmp) / "specs").resolve()
        rc_, out, err = dry_run_from(loop, repo)
        assert rc_ == 2
        assert "plan problems:" in err
        # the one pending spec-repo phase that plans a change there
        assert ("  - phase P3: its text names "
                "`slices/074_test_slice/slice.md`, under the spec repo's "
                "slice tree — the driver takes every change a spec-repo "
                "phase makes under `slices/` back out at its merge") in err
        assert "phase P1:" not in err and "phase P2:" not in err
        assert "phase P4:" not in err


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


# -- a run beside another driver of the slice ---------------------------------

def test_a_second_driver_on_one_slice_is_refused():
    """The run record sits on the spec repo's shared mount and the code repo
    it branches does not, so two drivers on one slice folder rebuild each
    other's phase branches. The second one never gets that far."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        first = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert first._slice_lock.acquire() is None
        second = ScriptedLoop(slice_dir, [], repo_root=repo)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(second) == 2
        assert "another driver is running this slice" in err.getvalue()
        assert f"pid: {os.getpid()}" in err.getvalue()
        assert not (slice_dir / "state.json").exists()
        # Released — by this driver's exit or by its death — the next one
        # walks straight in.
        first._slice_lock.release()
        assert second._slice_lock.acquire() is None
        second._slice_lock.release()


def test_a_resume_is_refused_beside_a_live_driver_whose_lock_was_put_back():
    """The 2026-12-03 incident: a sweep commit tracked run.lock, and another
    session's pull put it back as a new file, which the live driver does not
    hold, so the flock read free and a second driver ran beside the first.
    The driver state.json records still runs on this host, and the resume
    refuses beside it before it reads or writes anything — attached, and
    detached, where the parent relays the refusal as its own exit 2."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lock = slice_dir / "run.lock"
        with live_process(lock) as child:
            state = resume_state(PROJECT)
            state["driver"] = driver_record(child.pid)
            (slice_dir / "state.json").write_text(json.dumps(state))
            (slice_dir / "log.txt").write_text("[03:00:00] [P1] the live run\n")
            assert loop_locks.lock_held(lock)
            put_back = slice_dir / ".run.lock.tmp"
            put_back.write_text("environment: env-a\nhost: h\npid: 1\n")
            os.replace(put_back, lock)
            assert not loop_locks.lock_held(lock)
            before = {name: (slice_dir / name).read_bytes()
                      for name in ("state.json", "log.txt")}

            r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add("phase/074-P1")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(r) == 2
            lines = err.getvalue().splitlines()
            assert lines[0] == ("Error: state.json records a driver that is "
                                f"still running this slice, though {lock} is "
                                "free:")
            assert lines[1] == (f"  env env-a  host {state['driver']['host']}"
                                f"  pid {child.pid}  started "
                                f"{state['driver']['started']}")
            assert lines[2].startswith(f"  pid {child.pid} on this host (")
            assert "is still running, started " in lines[2]
            assert lines[3].startswith("A run.lock that a git checkout, stash "
                                       "or pull put back under a live driver")
            assert lines[3].endswith(
                f"Wait for it (`run_loop.py wait {slice_dir}`), or stop it "
                f"with `kill -INT {child.pid}`, before starting another.")
            assert len(lines) == 4
            assert not r.spawned and r.script and not r.fake_git.calls
            assert {name: (slice_dir / name).read_bytes()
                    for name in before} == before
            assert not (slice_dir / "bailout.json").exists()
            # released: the next driver, once the live one is gone, walks in
            fresh = loop_locks.SliceLock(lock)
            assert fresh.acquire() is None
            fresh.release()

            again = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)

            def body(started):
                again.on_start = started
                again.run()

            pid, code, text = detached_run.detach(body, again.log_path)
            assert (pid, code) == (None, 2)
            assert text.splitlines() == lines
            assert {name: (slice_dir / name).read_bytes()
                    for name in before} == before


def resumes_beside(record):
    """A resume with run.lock free and state.json recording `record` as its
    driver: whether it went on, refusing nothing, to the run's end, and put
    its own record over that one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["driver"] = record
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = run_to_exit(r)
        assert "still running" not in err.getvalue()
        return code == 0 and load_state(slice_dir)["driver"]["pid"] \
            == os.getpid()


def test_a_resume_goes_on_beside_a_recorded_driver_that_is_not_running():
    """Exited and reaped; on another host, where the flock alone speaks; a
    pid whose process started well after the record's start, reused since
    the driver died; a zombie, as a detached driver that died lingers where
    nothing reaps it."""
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    assert resumes_beside(driver_record(done.pid))
    with live_process() as child:
        assert resumes_beside(driver_record(child.pid, host="another-pod"))
        assert resumes_beside(driver_record(child.pid,
                                            started=ago(hours=1)))
    zombie = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        deadline = time.monotonic() + 10
        while (loop_locks._proc_stat(zombie.pid) or ("?",))[0] != "Z":
            assert time.monotonic() < deadline, "the child never exited"
            time.sleep(0.01)
        assert resumes_beside(driver_record(zombie.pid))
    finally:
        zombie.wait()


def test_the_run_sets_git_to_ignore_its_lock_and_goes_on_where_it_cannot():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(ScriptedLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo)) == 0
        warned = [line for line in err.getvalue().splitlines()
                  if line.startswith("warning: ")]
        assert len(warned) == 1
        assert warned[0].startswith("warning: git is not set to ignore "
                                    "run.lock: `git rev-parse --git-path "
                                    "info/exclude` failed in ")
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        specs = Path(tmp) / "specs"
        sh(specs, "init", "-q", "-b", "main")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(ScriptedLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo)) == 0
        assert "warning: git is not set" not in err.getvalue()
        assert loop_locks.RUN_LOCK_IGNORE in (
            specs / ".git" / "info" / "exclude").read_text().splitlines()
        sh(specs, "check-ignore", "-q", "slices/074_test_slice/run.lock")


# -- the wrap-up's gate, and the fixes pass's, over a selection (AIWF-345) ----

def wrap_up_branches(repo):
    """One commit to the frontend on the base, and the wrap-up's branch cut
    from it with one to the backend; the tree is on the base."""
    edit(repo, "frontend/App.tsx", "app, a fix phase's\n")
    sh(repo, "checkout", "-q", "-b", WRAP)
    edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
    sh(repo, "checkout", "-q", "main")


OF_BASE = ["frontend/App.tsx"]


def wrap_up_gated(r, wu):
    """The primary's gate on the wrap-up's commits: why it was left out, None
    where it was not."""
    try:
        with in_the_split(r):
            r._wrap_up_gate(wu, r.repo_root, WRAP, "main")
    except loop_errors.WrapUpLeftOut as e:
        return e.reason
    return None


def noted_red(r, repo, component, listed=None, printed=""):
    """The red the full test run noted for a suite: the tests its run listed,
    None where it left no list, and what it printed."""
    log = r.slice_dir / f"noted_{Path(repo).name}_{component}.log"
    log.write_text(printed)
    if listed is not None:
        failed_tests.failed_tests_path(log, component).write_text(
            "".join(f"{test}\n" for test in listed))
    r.state["noted_reds"] = [{
        "repo": str(repo), "component": component, "sweep": 1, "head": "h1",
        "entry": "B9", "logs": [str(log)]}]


def test_the_run_without_the_wrap_ups_commits_selects_by_the_paths_of_both():
    """Its green has to say that the tests that were red with them are green
    without them, so it runs live, over its own tree's paths and the red
    run's, though an earlier selection was green on that very tree."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={("frontend", "gate"): [
            (0, []), (1, [T_SORT]), (1, [T_SORT]), (0, [])]})
        wrap_up_branches(repo)
        wu = gate_record(r)
        assert doc_gate(r, wu) == (True, verbs("frontend"))
        assert wu["selected_greens"][FRONT]["run"] == "doc-gate r1"
        assert wrap_up_gated(r, wu) == (
            f"`{FRONT}` in repo is red with its commits on two runs, and is "
            f"green without them (output in {r.slice_dir}/doc_gate_r3.log)")
        assert r.selections == [
            ("frontend", "gate", (paths, []))
            for paths in (OF_BASE, OF_BOTH, OF_BOTH, OF_BOTH)]
        row = r.state["history"][-1]
        assert (row["role"], row["outcome"], row["without"], row["repo"]) == (
            "wrap-up-gate", "green", FRONT, str(repo))
        # its green stands for no other gate
        assert wu["selected_greens"][FRONT]["run"] == "doc-gate r1"
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        # the red is the wrap-up's here, and nothing of it is measured
        assert r.base_runs == [] and "measurements" not in wu
        # one red with its commits and then green: no run without them
        r.suites[("frontend", "gate")] = [(1, [T_SORT]), (0, [])]
        wu["selected_greens"].clear()
        assert wrap_up_gated(r, wu) is None
        assert r.state["history"][-1]["role"] == "doc-gate"


def test_a_red_without_the_wrap_ups_commits_too_is_passed_over():
    """Red over the paths of both on the base as well, with a list of the
    failing tests or none: the base's, and the gate goes on to the suite
    behind it."""
    for names in (None, [T_SORT]):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites={
                ("frontend", "gate"): [(1, names)] * 3})
            wrap_up_branches(repo)
            wu = gate_record(r)
            assert wrap_up_gated(r, wu) is None
            assert r.selections == [
                ("frontend", "gate", (OF_BOTH, []))] * 3 + [
                ("backend", "gate", (OF_BOTH, []))]
            bare = str(r.slice_dir / "wrap_up_gate_r1.log")
            assert wu["base_reds"] == [{
                "repo": str(repo), "cmd": FRONT, "tests": names,
                "head": sh(repo, "rev-parse", "main"), "moved": [str(repo)],
                "logs": [
                    str(r.slice_dir / "doc_gate_r1.log"),
                    str(r.slice_dir / "doc_gate_r2.log"), bare]}]
            row = r.state["history"][-1]
            assert (row["role"], row["outcome"], row["older"]) == (
                "doc-gate", "green", {FRONT: bare})
            assert (f"$ {FRONT} → not run: its red is not these commits' "
                    f"({bare})\n") in (
                        r.slice_dir / "doc_gate_r3.log").read_text()
            assert r.base_runs == [] and "measurements" not in wu


def test_a_lint_the_base_fails_too_is_passed_over_as_a_suite_is():
    """It has no list of tests, and its selection is none: run live on the
    base, and in the report as the lint it is."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, reds=["backend lint"])
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        wu = gate_record(r)
        noted_red(r, repo, "backend")
        assert wrap_up_gated(r, wu) is None
        assert [name for name, _ in r.doc_runs] == [
            "frontend lint", *["backend lint"] * 3, "frontend build",
            "backend build", "frontend test", "backend test"]
        [red] = wu["base_reds"]
        assert (red["cmd"], red["tests"]) == (
            "kc project lint --project backend", None)
        assert "noted" not in red, "the suite's note is no word on its lint"
        r._report_base_red(red)
        r._report_base_red(red)
        entry, route = the_one_entry(r.slice_dir)
        assert route == "card:author"
        assert entry["headline"] == (
            "repo/backend's lint was red under the wrap-up's gate, and "
            "without the wrap-up's commits too")


@still_clock
def test_the_fixes_passes_gate_selects():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            commit_file(w.repo, ".aiworkflowrc", DOC_SELECTING_RC, "selects")
            sh(w.repo, "push", "-q")
            # the run's last sweep, green on the tree the pass starts from
            tree, repo = sh(w.repo, "rev-parse", "HEAD^{tree}"), str(w.repo)
            state = load_state(w.slice_dir)
            state.update(sweep_runs=1, gate_sweep={
                "run": 1, "commits": {repo: sh(w.repo, "rev-parse", "HEAD")},
                "outcome": "green", "green": True, "trees": {repo: tree},
                "results": []}, gate_greens=[
                {"repo": repo, "component": PROJECT, "verb": verb,
                 "tree": tree, "outcome": "green", "run": "sweep r1",
                 "log": "x.log", "sweep": 1} for verb in gate_commands.SWEEP_VERBS])
            (w.slice_dir / "state.json").write_text(json.dumps(state))

        w = fixes_world(tmp, plant=plant)
        given = []

        class Loop(FixesLoop):
            _run_doc_gate = RunLoop._run_doc_gate

            def _doc_gate_exec(self, argv, log_file, *env):
                given.append((argv[2], *env))
                return 0

        r = Loop(w.slice_dir, [], repo_root=w.repo,
                 wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        out = w.slice_dir / "delivery_gate_r1"
        changed = Path(f"{out}_{PROJECT}_changed-files.txt")
        assert given == [("lint",), ("build",), ("test", {
            "DEV_FAILED_TESTS": f"{out}_{PROJECT}_failed-tests.txt",
            "DEV_CHANGED_FILES": str(changed),
            "DEV_NAMED_TESTS": f"{out}_named-tests.txt"})]
        assert changed.read_text() == "a.txt\n"
        state = load_state(w.slice_dir)
        row = next(h for h in state["history"] if h["role"] == "delivery-gate")
        assert row["outcome"] == "green"
        assert row["selection"]["by"][APP_TEST]["since"] == "sweep r1"
        assert state["delivery"]["gates"][str(w.repo)]["selected_greens"][
            APP_TEST]["run"] == "delivery-gate r1"
        assert (f"[delivery] gate #1 → GREEN (0s) — {PROJECT} lint, {PROJECT} "
                f"build, {PROJECT} test (a selection, by 1 path(s) changed "
                "since sweep r1) → GREEN\n") in log_of(r)
        assert sh(w.repo, "log", "-1", "--format=%s", "main") \
            == "B1: the ruled change"


def committing(rel, text):
    """A step's effect: the session commits `text` as `rel`."""
    return lambda loop: edit(loop.repo_root, rel, text)


def test_the_wrap_up_is_told_that_no_full_run_follows_a_doc_gate_that_selects():
    """In the primary repo alone, whose gate on the wrap-up's branch is the one
    that selects; off, its check is word for word what it was. In the fixes pass
    a sibling's gate selects too, by the sibling's own file."""
    checks = ("the targeted tests of what you changed, in one process, then "
              "`kc project lint` and `kc project build` from {root}, each with "
              "`--project <component>` for the component you changed. "
              + gate_commands.NOTHING_RAN_HINT + ". Not `kc project test`: ")
    once = "the driver runs the suites once, after your hand-back."
    selects = ("after your hand-back the driver runs a selection of the "
               "suites, what the project selects from the paths changed, and "
               "no full run follows before the push. So every existing test "
               "your change can break is one of your targeted tests.")
    for config, runs in ((rc(), once), (SELECTING_RC, once),
                         (DOC_SELECTING_RC, selects)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            for root in (repo, sib):
                (root / ".aiworkflowrc").write_text(config)
            r = ScriptedLoop(slice_dir, [], repo_root=repo)
            assert r._wrap_up_gate_text(repo) \
                == checks.format(root=repo) + runs
            assert r._wrap_up_gate_text(sib) == checks.format(root=sib) + once
            assert r._wrap_up_gate_text(sib, fixes=True) \
                == checks.format(root=sib) + runs


# -- the wrap-up ----------------------------------------------------------------
#
# One `dev:wrap-up` session between the slice review and the doc phase, on
# branches of its own, landed in the bases or left out whole — and never
# a reason to stop a run (run-loop.md § Wrap-up). The session is
# faked at `run_kc_session` (ScriptedLoop.run); from the hand-back before it on,
# the repos run on FakeGit's ref model, so what reached which branch can be
# read off the refs.

def main_of(loop, root):
    """The commits on the base of a modelled repo, newest first."""
    g, out = loop.fake_git, []
    sha = g.refs[str(root)]["main"]
    while sha:
        out.append(sha)
        sha = g.parents.get(sha)
    return out


def left_out_event(slice_dir):
    return [e for e in json.loads((slice_dir / "close-out.json").read_text())
            ["entries"] if e["headline"].startswith(
                "The wrap-up was left out of the landing: ")]


def test_the_wrap_up_is_skipped_when_nothing_waits():
    """No entry in the report, and one struck: nothing to reconcile. An entry
    the table keeps from it is reason enough to dispatch it."""
    for plant, dispatched in ((lambda d: None, False),
                              (lambda d: (plant_waiting(d),
                                          close_out_edits.strike_entry(
                                              d, "B1", "resolved")), False),
                              (lambda d: close_out_store.append_entry(
                                  d, "Notable events", "a stop", "body",
                                  consequence="none", provenance="witnessed"),
                               True)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            close_out_store.init_report(slice_dir)
            plant(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo)
            assert run_to_exit(r) == 0
            assert bool(r.wrap_up_sessions) is dispatched
            state = load_state(slice_dir)
            assert (state["wrap_up"]["outcome"] == "skipped") is not dispatched
            assert ("[wrap-up] the close-out report holds no live entry — "
                    "skipped" in (slice_dir / "log.txt").read_text()) \
                is not dispatched
            # the run goes on: the docs, Acceptance
            assert r.doc_gate_calls == []
            assert main_of(r, repo) == ["d1", "m0"]
            assert state["doc_phase"]["stage"] == "done"
            if not dispatched:
                assert not r.fake_git.specs_commits
                assert "wrap-up" not in load_report(slice_dir).split(
                    "\n## ")[0]


def test_the_wrap_up_answers_for_its_work_list_and_for_what_is_owed():
    """Entries the table closes but their author set as due before the push
    or Acceptance are its to settle too. The rest of the report it only
    reconciles."""
    closed = {"trigger": "fault", "impact": "none", "signal": "loud",
              "fix": "design", "area": "plain", "repo": "repo"}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plant_waiting(slice_dir)
        for headline, extra in (("V01 is worded wrong", {"due": "test"}),
                                ("an address in the tests", {"due": "push"}),
                                ("a slow page", {})):
            close_out_store.append_entry(slice_dir, "Bugs", headline, "body",
                                         consequence="c", provenance="read P1",
                                         labels=closed, **extra)
        assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]
        r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo)
        assert run_to_exit(r) == 4, "neither settled: the hold"
        assert close_out_store.live_ids(slice_dir) == {"B1", "B2", "B3", "B4"}
        assert load_state(slice_dir)["wrap_up"]["entries"] == [
            "B1", "B3", "B2"]
        prompt = flat(r.wrap_up_sessions[0]["prompt"])
        assert "1 entry owed before the push — " in prompt
        assert "B3 — an address in the tests" in prompt
        assert "B2 — V01 is worded wrong" in prompt
        assert "a slow page" not in prompt


def test_a_phase_added_while_the_wrap_up_or_the_docs_are_made_runs_first():
    """By the session, or by the operator meanwhile. The wrap-up runs once,
    and the docs again for what merged after them. It runs before Delivery
    looks at anything: its hold would stop the run on what the phase settles."""
    for adder, roles, ds in (
            ("wrap-up", ["code-writer", "code-reviewer", "doc-writer",
                         "test-agent"], (1, ["1", "2"])),
            ("doc-writer", ["doc-writer", "code-writer", "code-reviewer",
                            "doc-writer", "test-agent"], (2, ["2"]))):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            in_wrap_up = adder == "wrap-up"

            def adds(loop, slice_dir=slice_dir):
                append_phase("2", "Added")(loop)
                close_out_store.append_entry(slice_dir, "Bugs", "an address goes out",
                                             "b", consequence="it is public",
                                             due="push")

            def settles(loop, slice_dir=slice_dir):
                [eid] = [eid for eid, headline in close_out_store.live_entries(
                    slice_dir, "Bugs") if headline == "an address goes out"]
                close_out_edits.strike_entry(slice_dir, eid, "taken out",
                                             by="code-writer P2 r1")

            script = [V["exec_done"], V["review_signoff"],
                      *([] if in_wrap_up else [(*V["doc_done"], adds)]),
                      (*V["exec_done"], settles), V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo, wrap_ups=[
                (WRAP_DONE, *([adds] if in_wrap_up else []))])
            assert run_to_exit(r) == 0 and not r.script, adder
            assert [role for role, *_ in r.spawned][2:] == roles
            assert len(r.wrap_up_sessions) == 1
            state = load_state(slice_dir)
            assert (state["doc_phase"]["run"],
                    state["doc_phase"]["phases"]) == ds
            last = [p for role, p in r.prompts if role == "doc-writer"][-1]
            assert ("It committed:\n  (no commit on record)\n" in last) \
                is not in_wrap_up
            assert "### P2 — Added ✅ DONE" in (
                slice_dir / "plan.md").read_text()


def test_a_green_wrap_up_lands_in_the_bases_before_the_docs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        g = r.fake_git
        # cut in each repo from its base
        assert [(str(root), c) for root, c in g.calls
                if c[:3] == ("checkout", "-b", WRAP)] == [
            (str(repo), ("checkout", "-b", WRAP, "m0")),
            (str(sib), ("checkout", "-b", WRAP, "s0"))]
        # the dispatch: the role's model and timeout, the work list, a row
        # per repo, the verbs, the spec repo and the verdict file
        [session] = r.wrap_up_sessions
        assert (session["agent"], session["model"], session["effort"],
                session["timeout"]) == ("wrap-up", "opus", "xhigh", 7200)
        prompt = session["prompt"]
        assert prompt.startswith("Slice 074_test_slice is built")
        assert ("- What waits for you, as `worklist` prints it now, what is "
                "owed before the\n  push and the test phase under it. `list` "
                "prints the whole report, which is\n  yours to reconcile:\n"
                "  1 entry waits for the wrap-up\n"
                "  B1 · label — give it its labels from its text\n") in prompt
        for root in (repo, sib):
            assert (f"  - {root} — branch {WRAP} — check: the "
                    "targeted tests of what you changed, in one process, then "
                    f"`kc project lint` and `kc project build` from {root}, "
                    "each with `--project <component>`") in prompt
        # the suites are the driver's alone (AIWF-313)
        assert prompt.count("`kc project test`") == 2 == prompt.count(
            "Not `kc project test`: the driver runs the suites once, after "
            "your hand-back.")
        # every row naming a `--project <component>` gate says what exit 3 is
        assert prompt.count(gate_commands.NOTHING_RAN_HINT) == 2
        verbs = "\n".join("  " + v for v in close_out.verb_usage(
            "worklist", "show", "list", "relabel", "restate", "propose", "fold",
            "amend").splitlines())
        assert ("  The other verbs the wrap-up uses, with their arguments:\n"
                + verbs + "\n") in prompt
        # note and strike are the dispatch line's, once
        assert prompt.count("close_out.py note <close-out.md> <id>") == 1
        assert prompt.count("close_out.py strike <close-out.md> <id>") == 1
        assert f"The spec repo is {r.spec_root}." in prompt
        assert "a fold into another slice — goes on" in prompt
        assert "The plan holds" not in prompt
        assert f"Write your verdict to {slice_dir / 'wrap_up_result.json'}." \
            in prompt
        # gated: the sibling with a whole-repo phase's gate, the primary with
        # its own on the wrap-up branch, each once
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))]
        assert r.doc_gate_calls == [True] and r.bare_gate_calls == []
        # landed: each base fast-forwarded, the docs written over it, and
        # nothing pushed by the driver
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        assert pushes(r) == []
        assert [role for role, *_ in r.spawned][-2:] == ["doc-writer",
                                                         "test-agent"]
        state = load_state(slice_dir)
        wu = state["wrap_up"]
        assert (wu["outcome"], wu["entries"], wu["session"], wu["green"]) == \
            ("landed", ["B1"], "sess-wrap-1", True)
        assert wu["repos"] == {
            str(root): {"branch": WRAP, "base": base, "head": made,
                        "own": {"commits": [made], "tree": None}}
            for root, base, made in ((repo, "m0", W1), (sib, "s0", SW1))}
        assert wu["store"] == "spec1"
        assert g.specs_commits[0] == \
            "slice 074: close-out report before the wrap-up"
        rows = [h for h in state["history"]
                if h["role"] in ("wrap-up", "wrap-up-gate")]
        assert [(h["role"], h["outcome"]) for h in rows] == \
            [("wrap-up", "done"), ("wrap-up-gate", "green")]
        assert rows[0]["fixed"] == ["B1"] and rows[0]["left"] == []
        assert rows[0]["words"] == ["P2"]
        assert "unknown_key" not in rows[0]
        assert rows[0]["session"] == "sess-wrap-1" and rows[0]["transcript"]
        assert rows[1]["repo"] == str(sib)
        # rendered and committed after it, with the strike
        report = load_report(slice_dir)
        assert "### ~~B1 — a page reads wrong~~" in report
        assert "slice 074: close-out report after the wrap-up" \
            in g.specs_commits
        assert "wrap-up landed · doc phase done · 1 delivery · " in " ".join(report.split())
        assert state["doc_phase"]["stage"] == "done"


def test_the_wrap_up_is_told_of_the_criteria_whatever_phases_the_project_runs():
    """They are ruled after it, and it rewords one that says otherwise than
    the plan."""
    for test in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(test=test))
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo),
                             repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
            assert run_to_exit(r) == 0
            [session] = r.wrap_up_sessions
            assert (f"the slice folder is {slice_dir}.\n"
                    "- The slice's acceptance criteria are in "
                    f"{slice_dir / 'verification.json'}. They are ruled\n"
                    "  after you, each as it is worded.\n- Never push") \
                in session["prompt"]
            assert (f"- Mechanical residue is {MECHANICAL_RESIDUE}."
                    "\n") in session["prompt"]


def test_the_wrap_up_is_named_the_files_the_slice_changed_and_no_diff():
    """The files of what its phases landed and its own rounds committed, never
    what stood on the base beside them, such as another slice's work taken in
    from origin. A diff it reads goes through the redactor, and a path the plan
    marks never to print is held out of it and of the list."""
    for never, cap in ((True, 40), (False, 1)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            if never:
                plan = slice_dir / "plan.md"
                plan.write_text(plan.read_text().replace(
                    f"Target: {PROJECT}\n", f"Target: {PROJECT}\nNever print: "
                    "deploy/key.enc, deploy/pass.txt\n", 1))
                sh(specs, "commit", "-qam", "the plan")
            (repo / "deploy").mkdir()

            def key(loop, repo=repo):
                commit_file(repo, "deploy/key.enc", "k3y\n", "P1: the key")

            def beside(loop, repo=repo):
                commit_file(repo, "other.py", "o\n", "another slice's")
                sha = commit_file(repo, "test_app.py", "t\n", "a fixer's")
                loop._base_dispatch("test-fixer", 1)["commits"] = [
                    {"repo": str(repo), "sha": sha}]

            r = RealGitLoop(slice_dir, [
                (*V["exec_done"], committing_in(repo, "app.py", "app = 2\n",
                                                "P1: the app", key)),
                coded(repo, sib)[1], (*V["review_signoff"], beside),
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, lambda loop: None)])
            with patched(driver_config, SLICE_FILES_CAP=cap):
                assert run_to_exit(r) == 0 and not r.script
            [session] = r.wrap_up_sessions
            prompt = session["prompt"]
            listed = slice_dir / "wrap_up_files.txt"
            named = ("`app.py`, `test_app.py`" if never
                     else f"3, listed in {listed}")
            assert (f"  - {repo} — branch {WRAP} — the files the slice changed "
                    f"there: {named} — check: ") in prompt
            assert (f"  - {sib} — branch {WRAP} — the files the slice changed "
                    "there: `chart.yaml` — check: ") in prompt
            assert listed.exists() is not never
            if not never:
                assert listed.read_text().splitlines() == [
                    f"{repo}/{name}"
                    for name in ("app.py", "deploy/key.enc", "test_app.py")]
            assert "what the slice changed there" not in prompt
            tool = plugin_install.TOOLS_DIR / "redact_secrets.py"
            assert (f"git -C <repo> diff <range> -- <path> | python3 {tool} "
                    "--root <repo> <range>") in prompt
            assert ("never to print" in prompt) is never
            assert (f"  - {repo}: `deploy/key.enc`, `deploy/pass.txt` — `-- . "
                    "':(exclude)deploy/key.enc' ':(exclude)deploy/pass.txt'`\n"
                    in prompt) is never


def left_out_run(tmp, step, reason, outcome, **kw):
    """A slice with a sibling whose wrap-up is left out: `step(repo, sib)`
    is the wrap-up's script step. Checks what every soft failure leaves —
    exit 0, no wrap-up commit on any base, the store as
    the wrap-up found it, the event in the record, the outcome and its
    reason, the history row — and returns the loop and the slice."""
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    plant_waiting(slice_dir)
    r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                     wrap_ups=[step(repo, sib)], **kw)
    r._nudge = lambda *a, **k: None
    assert run_to_exit(r) == 0
    g = r.fake_git
    assert main_of(r, repo) == ["d1", "m0"]
    assert main_of(r, sib) == ["s0"]
    assert pushes(r) == []
    # the branches stay, unmerged
    assert g.refs[str(sib)].get(WRAP) in (SW1, "s0")
    # the store as the wrap-up found it, each entry it was given noted that
    # it was left out (AIWF-143), the one event beside it
    store = json.loads((slice_dir / "close-out.json").read_text())
    [event] = left_out_event(slice_dir)
    [b1] = [e for e in store["entries"] if e["id"] == "B1"]
    [note] = [n for n in b1["notes"] if n.get("history") == close_out_entry.DROPPED]
    assert note["by"] == "the run loop"
    assert ("and was left out of the landing: " + reason) in note["text"][0]
    for e in store["entries"]:
        e["notes"] = [n for n in e["notes"]
                      if n.get("history") != close_out_entry.DROPPED]
    assert [e for e in store["entries"] if e["id"] != event["id"]] \
        == r.store_at_dispatch["entries"]
    assert event["headline"].startswith(
        "The wrap-up was left out of the landing: " + reason)
    assert f"`{WRAP}` at" in "\n".join(event["body"])
    # where it left commits, the event asks to land them (AIWF-176): the
    # branch per repo, and the store's commits before it and as it left it
    committed = {str(root): g.refs[str(root)][WRAP]
                 for root, base in ((repo, "m0"), (sib, "s0"))
                 if g.refs[str(root)].get(WRAP) not in (None, base)}
    if committed:
        assert event["consequence"] == WRAP_UP_LANDING_CONSEQUENCE
        assert event["proposal"].startswith(
            "fix now: land the wrap-up's branches — ")
        assert event["proposal"].endswith(" — gated once over them")
        record = event["left_out"]
        assert {row["repo"]: row["head"] for row in record["branches"]} \
            == committed
        assert [g.specs_commits[int(record[key][4:]) - 1]
                for key in ("store", "before")] == [
            "slice 074: close-out report as the wrap-up left it, before it is "
            "taken back", "slice 074: close-out report back to where it stood "
            f"before the wrap-up ({r.state['wrap_up']['store']})"]
        assert record["entries"] == ["B1"]
        assert close_out_routes.route(event)[0] == "operator:landing"
    else:
        assert event["consequence"].startswith("none in this run")
        assert "left_out" not in event and not event["proposal"]
    # never on the wrap-up's own list
    assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]
    report = load_report(slice_dir)
    assert f"{event['id']} — The wrap-up was left out" in report
    assert "wrap-up left out" in " ".join(report.split())
    state = load_state(slice_dir)
    assert state["wrap_up"]["outcome"] == "left_out"
    assert state["wrap_up"]["reason"].startswith(reason)
    assert [h["outcome"] for h in state["history"]
            if h["role"] == "wrap-up"] == [outcome]
    assert state["run_phase"] == "done"
    assert not (slice_dir / "bailout.json").exists()
    return r, slice_dir, repo, sib


def test_a_wrap_up_that_times_out_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (TIMED_OUT,
                                             wrap_up_fixes(repo, sib)),
                     "the session timed out after 7200s", "timeout")
    # a verdict written before the wedge is not taken: a timeout is a timeout
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: ((TIMED_OUT, WRAP_DONE),
                                             wrap_up_fixes(repo, sib)),
                     "the session timed out", "timeout")


def test_a_wrap_up_without_a_verdict_is_left_out_without_a_nudge():
    with tempfile.TemporaryDirectory() as tmp:
        r, *_ = left_out_run(
            tmp, lambda repo, sib: ("done, I think",
                                    wrap_up_fixes(repo, sib)),
            "it wrote no verdict", "invalid")
        assert len(r.wrap_up_sessions) == 1


def test_a_wrap_up_with_an_invalid_verdict_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (
            {"outcome": "question", "summary": "?"}, wrap_up_fixes(repo, sib)),
            "its verdict is invalid (outcome 'question')", "invalid")


def test_a_blocked_wrap_up_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (
            {"outcome": "blocked", "summary": "the gate cannot run"},
            wrap_up_fixes(repo, sib)),
            "it answered blocked: the gate cannot run", "blocked")


def test_a_wrap_up_that_leaves_changes_uncommitted_is_left_out():
    def dirt(loop):
        loop.fake_git.dirty_roots[str(loop.sib)] = " M chart.yaml"

    with tempfile.TemporaryDirectory() as tmp:
        def step(repo, sib):
            def effect(loop):
                loop.sib = sib
                wrap_up_fixes(repo, sib, then=dirt)(loop)
            return WRAP_DONE, effect
        r, slice_dir, repo, sib = left_out_run(
            tmp, step, "it left uncommitted changes in Sibling, or somebody "
                       "made them there meanwhile (put aside, on "
                       f"{WRAP})", "done")
        # taken off where it left them
        assert [c for root, c in r.fake_git.calls
                if str(root) == str(sib) and c[:2] == ("reset", "--hard")]
        assert r.fake_git.dirty_roots[str(sib)] == ""


def test_a_wrap_up_that_commits_outside_its_branches_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        def step(repo, sib):
            def outside(loop):
                loop.fake_git.commit_on(repo, "main", "stray1")
            return WRAP_DONE, wrap_up_fixes(repo, sib, then=outside)
        r, *_ = left_out_run(
            tmp, step, "it committed outside its branches (main in repo "
                       "moved to stray1, kept on `aside/074-wrap-up`)", "done")
        # the base put back before the docs were written on it
        assert "stray1" not in r.fake_git.refs[str(Path(tmp) / "repo")].values()


def test_no_wrap_up_goes_into_a_repo_with_uncommitted_changes():
    """In any repo it would branch: it would carry them into its commits, or
    the driver discard them behind it. They are put aside, and it goes in."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib)[:2],
            (*V["review_signoff"], lambda loop: (sib / "notes.txt").write_text(
                "the operator's, uncommitted\n")),
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        [row], [event] = put_asides(slice_dir)
        assert (row["repo"], row["step"]) == (str(sib), "found")
        assert (Path(row["untracked"]) / "notes.txt").read_text() \
            == "the operator's, uncommitted\n"
        assert "as the run came to work there" in "\n".join(event["body"])
        assert not (sib / "notes.txt").exists()


def test_what_another_session_does_in_a_shared_repo_is_none_of_the_wrap_ups():
    """A code repo kc marks shared, which the wrap-up never branches: a commit
    another session makes on its base while the wrap-up works, and an edit it
    leaves uncommitted, stay, and the wrap-up lands."""
    for work in (lambda sib: commit_file(sib, "other.yaml", "o\n", "another's"),
                 lambda sib: ((sib / "chart.yaml").write_text("another's\n"),
                              (sib / "new.yaml").write_text("another's\n"))):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)

            def in_worktree(loop):
                [chart] = loop.worktree_root.rglob("chart.yaml")
                commit_file(chart.parent, "chart.yaml", "chart: 2\n",
                            "P2: the chart")

            before = []

            def meanwhile(loop, sib=sib, work=work, before=before):
                work(sib)
                before.append((real_log(sib), sh(sib, "status", "--porcelain")))

            r = RealGitLoop(slice_dir, [
                coded(repo, sib)[0], (*V["exec_done"], in_worktree),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page", meanwhile))])
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib: {
                    sib.resolve()}):
                assert run_to_exit(r) == 0
            wu = load_state(slice_dir)["wrap_up"]
            assert (wu["outcome"], wu["reason"]) == ("landed", None)
            assert list(wu["repos"]) == [str(repo)]
            assert before == [(real_log(sib), sh(sib, "status", "--porcelain"))]
            assert real_log(repo)[0] == "B1: the page"


def test_a_red_sibling_gate_leaves_the_whole_wrap_up_out():
    with tempfile.TemporaryDirectory() as tmp:
        r, *_ = left_out_run(
            tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
            f"`{APP_TEST}` in Sibling is red with its commits on two runs, "
            "and is green without them (output in ", "done",
            wrap_gates=[False, False])
        # the primary, gated last, was never reached
        assert r.doc_gate_calls == []
        rows = [h for h in load_state(r.slice_dir)["history"]
                if h["role"] == "wrap-up-gate"]
        assert [(h["outcome"], h.get("without")) for h in rows] == [
            ("red", None), ("red", None), ("green", APP_TEST)]


def test_a_sibling_gate_red_once_and_green_on_its_rerun_lands_the_wrap_up():
    """One red is one sample (AIWF-143): the same tree is gated once more
    before anything is left out, and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False, True])
        assert run_to_exit(r) == 0
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))] * 2
        assert r.fake_git.refs[str(sib)]["main"] == SW1
        assert main_of(r, repo) == ["d1", W1, "m0"]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "wrap-up-gate"] == ["red", "green"]
        assert (f"[wrap-up] `{APP_TEST}` in Sibling is red with its commits — "
                "once more on the same tree before anything is concluded") \
            in (slice_dir / "log.txt").read_text()


def test_a_primary_gate_red_with_its_commits_and_green_without():
    with tempfile.TemporaryDirectory() as tmp:
        r, slice_dir, *_ = left_out_run(
            tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
            f"`{APP_TEST}` in repo is red with its commits on two runs, and "
            "is green without them", "done", doc_gates=[False, False])
        # red on the wrap-up branch twice, the same tree; the sibling's gate
        # was green, and its commits are left out too
        assert r.wrap_gate_calls
        assert r.doc_gate_calls == [False, False]
        assert r.bare_gate_calls == [APP_TEST.split()]
        assert (f"[wrap-up] `{APP_TEST}` in repo is red with its commits — "
                "once more on the same tree before anything is concluded") \
            in (slice_dir / "log.txt").read_text()
        # the entry the wrap-up fixed says so in the document, never that no
        # wrap-up reached it
        doc = (slice_dir / "close-out.md").read_text()
        assert "Not reached" not in doc
        assert ("**Reached, not landed.** The wrap-up reached this entry and "
                f"fixed it in `{W1}`, and was left out of the landing: "
                f"`{APP_TEST}` in repo is red with its commits on two runs, "
                "and is green without them (output in "
                f"{slice_dir / 'doc_gate_r2.log'}). What it committed stays on "
                f"`{WRAP}`, unmerged, and the entry is back as it stood before "
                "the wrap-up.\n\nIn its words: fixed\n\n**Unlabelled.** The "
                "entry carries no labels") in doc


def test_a_primary_gate_red_once_and_green_on_its_rerun_lands_the_wrap_up():
    """Slice 031 (AIWF-143): one timeout in 497 tests red the gate with
    the wrap-up's commits, the run without them was green, and five fixes
    were thrown away on one sample. The same tree is gated once more first,
    and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=[False, True])
        assert run_to_exit(r) == 0
        # red, then green on the same branch — no run without its commits
        assert r.doc_gate_calls == [False, True]
        assert r.bare_gate_calls == []
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert not left_out_event(slice_dir)
        assert "base_reds" not in state["wrap_up"]


def test_a_red_the_base_has_too_is_a_card_request_and_the_wrap_up_lands():
    """Red twice with the wrap-up's commits and once without them, in the
    primary and in a sibling: each gate goes on past the command, and the
    report names the suite, once, with the three logs."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False] * 3, doc_gates=[False] * 2,
                         bare_gates=[False])
        assert run_to_exit(r) == 0
        assert r.doc_gate_calls == [False, False, True]
        # the sibling's one component is passed over: nothing left to run
        assert len(r.wrap_gate_calls) == 3
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        assert not left_out_event(slice_dir)
        state = load_state(slice_dir)
        wu = state["wrap_up"]
        assert wu["outcome"] == "landed"
        # the full test run was made on those very bases: it stands
        assert state["sweep_runs"] == 1
        logs = {"Sibling": [f"wrap_up_gate_r{n}.log" for n in (1, 2, 3)],
                "repo": ["doc_gate_r1.log", "doc_gate_r2.log",
                         "wrap_up_gate_r5.log"]}
        assert [(Path(red["repo"]).name, red["cmd"],
                 [Path(log).name for log in red["logs"]])
                for red in wu["base_reds"]] == [
            (name, APP_TEST, logs[name]) for name in ("Sibling", "repo")]
        store = json.loads((slice_dir / "close-out.json").read_text())
        defects = [e for e in store["entries"] if e["kind"] == "defect"
                   and e["id"] != "B1"]
        assert [e["headline"] for e in defects] == [
            f"{name}/{PROJECT}'s test was red under the wrap-up's gate, and "
            "without the wrap-up's commits too" for name in logs]
        for entry, name in zip(defects, logs, strict=True):
            assert close_out_routes.route(entry, close_out_slices.touched_repos(
                slice_dir))[0] == "card:author"
            assert entry["proposal"].startswith(
                f"card: make {name}/{PROJECT}'s test pass every time")
            assert ("The full test run before it did not leave this red, so "
                    "it is a flake, or something in the environment went "
                    "wrong since.") in flat("\n".join(entry["body"]))
            for log in logs[name]:
                assert str(slice_dir / log) in "\n".join(entry["body"])
        assert (f"[wrap-up] `{APP_TEST}` in repo is red without its commits "
                f"too ({slice_dir / 'wrap_up_gate_r5.log'}) — the base's red, "
                "and the wrap-up is not left out over it") \
            in (slice_dir / "log.txt").read_text()


def test_a_suite_the_full_run_noted_keeps_no_wrap_up_out_and_has_one_entry():
    """In the primary repo and in a sibling: red with the wrap-up's commits
    and without them, as the full test run left it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        script = wrap_script(repo, sib)
        r = ScriptedLoop(
            slice_dir, [script[0], FIXER_UNPLACED, FIXER_UNPLACED,
                        *script[1:]], repo_root=repo,
            sweep_reds={(PROJECT, "test")},
            wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
            wrap_gates=[False] * 3, doc_gates=[False] * 2, bare_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        noted = {Path(rec["repo"]).name: rec["entry"]
                 for rec in state["noted_reds"]}
        assert sorted(noted) == ["Sibling", "repo"]
        assert state["wrap_up"]["outcome"] == "landed"
        assert len(state["wrap_up"]["base_reds"]) == 2
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert {e["id"] for e in store["entries"] if e["kind"] == "defect"} \
            == {"B1", *noted.values()}
        for name in noted:
            assert (f"[wrap-up] {name}/{PROJECT}'s red is the one the full "
                    "test run noted — no second entry") \
                in (slice_dir / "log.txt").read_text()


def test_a_base_red_is_entered_also_where_the_wrap_up_is_left_out():
    """For another red, its own in the primary repo: the store goes back, and
    the sibling's red, the base's, is in the report all the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False] * 3, doc_gates=[False] * 2)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert f"`{APP_TEST}` in repo is red with its commits" \
            in left_out_event(slice_dir)[0]["headline"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]
                if e["kind"] == "defect" and e["id"] != "B1"] == [
            f"Sibling/{PROJECT}'s test was red under the wrap-up's gate, and "
            "without the wrap-up's commits too"]


def past_the_gates_time():
    raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)


def wrap_up_judged(tmp, runs, config=None, primary=True, prints=(),
                   noted=None):
    """The wrap-up's gate over a backend suite that goes as `runs` do, two
    with its commits and one without them, each printing its text of `prints`,
    behind a frontend's that says what it counted: (the loop, the repo, the
    wrap-up's record, why it was left out, None where it was not). `noted` is
    the red the full test run noted there, as `noted_red` is given it, and
    under `of` the name of the repo it is of, where that is another."""
    r, repo = selecting_tail(tmp, config or rc(), suites={
        ("backend", "gate"): list(runs)})
    wrap_up_branches(repo)
    if not primary:     # `repo` stands for a sibling
        r.repo_root = Path(tmp) / "primary"
        r._wrap_up_gate_exec = types.MethodType(RunLoop._wrap_up_gate_exec, r)
    texts, real = list(prints), r._runs

    def printing(where, argv, cwd, log_file, env):
        rc_ = real(where, argv, cwd, log_file, env)
        if argv[2:] == ["test", "--project", "frontend"]:
            log_file.write(kc_said("frontend", "  OK  ",
                                   "==== 88 passed in 80.1s ===="))
        elif argv[2] == "test" and texts:
            log_file.write(texts.pop(0))
        return rc_

    r._runs = printing
    wu, reason = gate_record(r), None
    if noted is not None:
        noted = dict(noted)
        noted_red(r, repo.with_name(noted.pop("of", repo.name)), "backend",
                  **noted)
    try:
        with in_the_split(r):
            r._wrap_up_gate(wu, repo, WRAP, "main")
    except loop_errors.WrapUpLeftOut as e:
        reason = e.reason
    # live on the base, though the sweep's green on its tree stands for any
    # other gate there
    assert [c for c, *_ in r.test_runs].count("backend") == 3
    assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    return r, repo, wu, reason


EVERY_GATE = ((rc(), True), (DOC_SELECTING_RC, True), (rc(), False))


def test_a_test_red_only_with_the_wrap_ups_commits_leaves_it_out():
    """The suite is red without them too, and that alone says nothing: the
    base's run has to show the very red as its own. By the lists, a test red
    both times with the commits is red there; where a run left no list, the
    two are held against that run as a phase gate's are against the merge
    base's. A run there that stopped before its list, or ran out of time,
    measured nothing."""
    passed = f"and without them `{T_SORT}` passed"
    nothing = "and the run without them {}, so nothing shows it as older"
    red = "is red with its commits on two runs, "
    for runs, why in (
            ([(1, [T_SORT, T_OLD]), (1, [T_OLD, T_SORT]), (1, [T_OLD])],
             red + passed),
            # they broke a test, and the base's run stopped before its list
            ([(1, [T_SORT])] * 2 + [(1, None)],
             red + nothing.format("listed no failing test")),
            ([(1, [T_SORT])] * 2 + [past_the_gates_time],
             red + nothing.format("timed out")),
            # they broke the suite before its first test; the base's has an
            # older red
            ([(1, None)] * 2 + [(1, [T_OLD])],
             red + nothing.format("went red on other tests")),
            ([(1, None), (1, [T_SORT]), (1, [T_OLD])],
             red + nothing.format("went red on other tests")),
            ([(1, [T_SORT]), (1, None), (1, None)],
             red + nothing.format("went red without a sign that it ran a "
                                  "test")),
            # one symptom with them and another without
            ([past_the_gates_time] * 2 + [(1, [T_OLD])],
             "timed out with its commits on two runs, "
             + nothing.format("went red in its time")),
            ([(1, [T_SORT]), past_the_gates_time, past_the_gates_time],
             "went red and timed out with its commits, "
             + nothing.format("timed out")),
            # a red the base shows as its own, beside a flake in the first
            # run, in the second or in each
            ([(1, [T_SORT, T_OLD]), (1, [T_OLD]), (1, [T_OLD, T_RACE])], None),
            ([(1, [T_OLD]), (1, [T_OLD, T_SORT]), (1, [T_OLD])], None),
            ([(1, [T_OLD, T_RACE]), (1, [T_OLD, T_SORT]), (1, [T_OLD])], None),
            ([(1, None)] * 3, None), ([past_the_gates_time] * 3, None)):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(tmp, runs, config,
                                                     primary)
                logs = r.slice_dir
                last = logs / (("doc_gate" if primary else "wrap_up_gate")
                               + "_r2.log")
                bare = logs / f"wrap_up_gate_r{1 if primary else 3}.log"
                if why is None:
                    assert reason is None, reason
                    [base] = wu["base_reds"]
                    assert "flaky" not in base
                    assert base["tests"] == (
                        runs[-1][1] if isinstance(runs[-1], tuple) else None)
                    continue
                assert reason == (f"`{BACK}` in repo {why} (output in {last} "
                                  f"and {bare})")
                assert "base_reds" not in wu


def test_a_red_no_test_had_twice_with_the_wrap_ups_commits_is_nobodys():
    """PilotApp slice 084's: two runs red on two flakes. The commits stay
    whatever the run without them came to, and the report asks for the suite's
    card."""
    for bare in ((0, []), (1, [T_OLD]), (1, None), past_the_gates_time):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(
                    tmp, [(1, [T_SORT]), (1, [T_RACE]), bare], config, primary)
                assert reason is None, reason
                [red] = wu["base_reds"]
                assert red["flaky"] == [[T_SORT], [T_RACE]]
                assert (f"[wrap-up] `{BACK}` in repo went red on other tests "
                        "each time with its commits, and on none twice ("
                        f"{red['logs'][-1]} is the run without them) — "
                        "nobody's red, and the wrap-up is not left out over it"
                        ) in log_of(r)
                close_out_store.init_report(r.slice_dir)
                # a fix phase moved the base since: a flake is one all the same
                r._wrap_up_decide(wu, "landed")
                assert "red_since" not in r.state["gate_sweep"]
                entry, route = the_one_entry(r.slice_dir)
                assert route == "card:author"
                assert entry["headline"] == (
                    "repo/backend's test was red under the wrap-up's gate, on "
                    "other tests each time")
                said = flat("\n".join(entry["body"]))
                assert flat(
                    f"first on `{T_SORT}`, then on `{T_RACE}`. No test was red "
                    "in both runs, so the red is not the wrap-up's, and those "
                    "tests are flaky.") in said
                assert (f"Red without the commits: `{T_OLD}`." in said) \
                    is (bare == (1, [T_OLD]))


def test_without_a_list_the_runners_summary_says_whose_a_red_is():
    """The names its runner prints, whole from kc's file of the output: kc's
    own lines are the last few alone, the same in every run here. Each of the
    two runs with the commits has to be the base's red."""
    def printed(tmp, names):
        full = Path(tmp) / f"full-{len(list(Path(tmp).glob('full-*')))}.log"
        said = pytest_red(*names) if names else COVERAGE_BAR
        full.write_text("\n".join(said) + "\n")
        last = [f"    FAILED {T_OLD} - assert 0\n"] if names else []
        return (f"backend: uv run pytest    [FAILED]\n{''.join(last)}"
                f"    {said[-1]}\nfull output: {full}\n")

    both, bar = [T_SORT, T_OLD], None
    for lists, prints, broke in (
            # one of them red on its coverage bar alone, which names none
            ([None] * 3, ([T_SORT], [T_SORT], bar), True),
            ([None] * 3, (bar, bar, [T_OLD]), True),
            ([None] * 3, (bar, bar, bar), False),
            ([None] * 3, (both, both, [T_OLD]), True),
            ([None] * 3, (both, both, both), False),
            ([None, [T_SORT], [T_OLD]], ([T_OLD], [T_SORT], [T_OLD]), True)):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                *_, wu, reason = wrap_up_judged(
                    tmp, [(1, names) for names in lists], config, primary,
                    prints=[printed(tmp, names) for names in prints])
                assert (reason is not None) is broke, reason
                assert ("base_reds" in wu) is not broke
                assert not broke or ("the run without them went red on other "
                                     "tests") in reason


def test_a_test_the_full_run_noted_is_nobodys_under_the_wrap_ups_gate():
    """A flake of that run's, red twice with the commits and green once
    without them, is no work of theirs: it has its entry, and has no full run
    made again. A test beside it that they alone turned red still leaves them
    out; one the base has too gets an entry for itself. A note that names no
    test spares none: nothing says that the red is that one."""
    def printed(*names):
        return kc_said("backend", "FAILED", *pytest_red(*names))

    red, green = (1, [T_RACE]), (0, [])
    both = (1, [T_RACE, T_SORT])
    unlisted = [(1, None), (1, None), (0, None)]
    summed_up = [printed(T_SORT)] * 2 + [""]
    for runs, noted, prints, comes in (
            ([red, red, green], {"listed": [T_RACE]}, (), "noted"),
            ([red, red, red], {"listed": [T_RACE, T_OLD]}, (), "noted"),
            ([red, red, past_the_gates_time], {"listed": [T_RACE]}, (),
             "entered"),
            ([both, both, (1, [T_SORT])], {"listed": [T_RACE]}, (), "entered"),
            ([red, (1, [T_OLD]), green], {"listed": [T_RACE, T_OLD]}, (),
             "noted"),
            ([red, (1, [T_OLD]), green], {"listed": [T_RACE]}, (), "flaky"),
            ([both, both, green], {"listed": [T_RACE]}, (), "left out"),
            ([both, both, (1, [T_RACE])], {"listed": [T_RACE]}, (),
             "left out"),
            ([red, red, green], {"of": "Other", "listed": [T_RACE]}, (),
             "left out"),
            # by its runner's names, in a project that lists none
            (unlisted, {"printed": printed(T_SORT)}, summed_up, "noted"),
            (unlisted, {"printed": printed(T_OLD)}, summed_up, "left out"),
            (unlisted, {}, summed_up, "left out"),
            (unlisted, {}, (), "left out"),
            # a hang is no red that run noted, which stops on its own
            ([past_the_gates_time] * 3, {}, (), "entered")):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(tmp, runs, config,
                                                     primary, prints, noted)
                assert (reason is not None) is (comes == "left out"), reason
                if reason:
                    assert "base_reds" not in wu
                    continue
                [base] = wu["base_reds"]
                assert base.get("noted", False) is (comes == "noted")
                close_out_store.init_report(r.slice_dir)
                r._wrap_up_decide(wu, "landed")
                # a fix phase moved the base since
                owed = "red_since" in r.state["gate_sweep"]
                assert owed is (comes == "entered")
                if comes == "noted":
                    assert ("[wrap-up] repo/backend's red is the one the full "
                            "test run noted — no second entry") in log_of(r)
                if comes != "flaky":
                    assert entries_in_full(r.slice_dir) == ""


def test_a_red_on_another_test_of_a_noted_suite_has_an_entry_of_its_own():
    """That run's note is on record for one test, and the base is red on
    another: one entry more, which names that one alone."""
    said = "Red without the commits: `{}`."
    for noted, runs, prints, named in (
            ({"listed": [T_RACE]}, [(1, [T_RACE, T_OLD])] * 3, (), T_OLD),
            ({"printed": kc_said("backend", "FAILED", *pytest_red(T_SORT))},
             [(1, None)] * 3, [kc_said("backend", "FAILED", *pytest_red(
                 T_SORT, T_OLD))] * 3, T_OLD)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo, wu, reason = wrap_up_judged(tmp, runs, prints=prints,
                                                 noted=noted)
            assert reason is None, reason
            [red] = wu["base_reds"]
            assert "noted" not in red
            close_out_store.init_report(r.slice_dir)
            red.pop("moved", None)  # as on the commit that run was made on
            r._wrap_up_decide(wu, "landed")
            entry, route = the_one_entry(r.slice_dir)
            assert route == "card:author"
            body = flat("\n".join(entry["body"]))
            assert said.format(named) in body
            assert ("What the full test run noted of this suite has an entry "
                    "of its own.") in body
            assert T_RACE not in body and T_SORT not in body


def test_a_red_the_base_has_too_hides_no_red_of_the_wrap_ups_behind_it():
    """Two components changed in one repo: the first's suite is red without
    the commits too, the second's by them alone."""
    for config, primary in EVERY_GATE:
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config, suites={
                ("frontend", "gate"): [(1, [T_OLD])] * 3,
                ("backend", "gate"): [(1, [T_SORT])] * 2 + [(0, [])]})
            wrap_up_branches(repo)
            if not primary:
                r.repo_root = Path(tmp) / "primary"
                r._wrap_up_gate_exec = types.MethodType(
                    RunLoop._wrap_up_gate_exec, r)
            wu = gate_record(r)
            try:
                with in_the_split(r):
                    r._wrap_up_gate(wu, repo, WRAP, "main")
                raise AssertionError("it landed")
            except loop_errors.WrapUpLeftOut as e:
                assert e.reason.startswith(
                    f"`{BACK}` in repo is red with its commits on two runs, "
                    "and is green without them (")
            assert [red["cmd"] for red in wu["base_reds"]] == [FRONT]


def test_a_siblings_lint_red_with_the_wrap_ups_commits_leaves_it_out():
    """No test is: its suites are never reached."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, rc())
        wrap_up_branches(repo)
        r.repo_root = Path(tmp) / "primary"
        ran = []

        def gate(argv, cwd, log_file, env=None):
            ran.append((f"{argv[4]} {argv[2]}",
                        sh(repo, "rev-parse", "--abbrev-ref", "HEAD")))
            return 1 if ran[-1] == ("backend lint", WRAP) else 0

        r._wrap_up_gate_exec = gate
        try:
            with in_the_split(r):
                r._wrap_up_gate(gate_record(r), repo, WRAP, "main")
            raise AssertionError("it landed")
        except loop_errors.WrapUpLeftOut as e:
            assert e.reason.startswith(
                "`kc project lint --project backend` in repo is red with its "
                "commits on two runs, and is green without them (")
        assert ran == [("frontend lint", WRAP), ("backend lint", WRAP),
                       ("backend lint", WRAP), ("backend lint", "main")]


def test_a_siblings_lint_whose_tool_this_pod_lacks_is_no_red():
    """As in the primary repo: nothing the wrap-up changed can fix it, and the
    gate goes on to the suites, where a red one of its own leaves it out."""
    for broke in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, rc())
            wrap_up_branches(repo)
            r.repo_root = Path(tmp) / "primary"
            ran = []

            def gate(argv, cwd, log_file, env=None, broke=broke, repo=repo,
                     ran=ran):
                ran.append(f"{argv[4]} {argv[2]}")
                if argv[2] == "lint":
                    log_file.write(CEXEC_MISSING)
                    return 1
                return int(broke and ran[-1] == "backend test" and sh(
                    repo, "rev-parse", "--abbrev-ref", "HEAD") == WRAP)

            r._wrap_up_gate_exec = gate
            wu, reason = gate_record(r), None
            try:
                with in_the_split(r):
                    r._wrap_up_gate(wu, repo, WRAP, "main")
            except loop_errors.WrapUpLeftOut as e:
                reason = e.reason
            assert "[wrap-up] `kc project lint --project backend` in repo " \
                "unrunnable — cexec tool" in log_of(r)
            assert "base_reds" not in wu and (reason is not None) is broke
            assert ("is green without them" in reason) if broke else \
                ran == verbs("frontend", "backend")


def test_what_a_run_past_its_time_listed_says_nothing_of_the_red():
    """Two runs with the commits hang, a flake listed before each does, and
    another each time: that is a hang of theirs and no two flakes."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, rc())
        wrap_up_branches(repo)
        flakes = [T_SORT, T_RACE]

        def runs(where, argv, cwd, log_file, env):
            if argv[2:] != ["test", "--project", "backend"] or sh(
                    repo, "rev-parse", "--abbrev-ref", "HEAD") != WRAP:
                return 0
            Path(env[failed_tests.FAILED_TESTS_ENV]).write_text(
                f"{flakes.pop(0)}\n")
            past_the_gates_time()

        r._runs = runs
        reason = wrap_up_gated(r, gate_record(r))
        assert not flakes and reason.startswith(
            f"`{BACK}` in repo timed out with its commits on two runs, and is "
            "green without them (")


def test_a_red_a_ruling_accepts_leaves_no_wrap_up_out_in_a_sibling_either():
    """Passed over after its one run, as in the primary repo: no run without
    the commits, no defect and no card."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        why = "red before this slice, ANS-99"
        ruled_plan(slice_dir, f"accept {PROJECT} test — {why}",
                   f"accept ../Sibling test — {why}",
                   body=phase_section("1", "Chart change", "../Sibling"))
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         sweep_reds={(PROJECT, "test")},
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert "base_reds" not in state["wrap_up"]
        assert state["sweep_runs"] == 1
        assert main_of(r, sib) == [SW1, "s0"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["id"] for e in store["entries"]
                if e["kind"] == "defect"] == ["B1"]
        assert (f"[wrap-up] `{APP_TEST}` in Sibling is red, accepted by "
                f"plan.md's `## Driver rulings` ({why}) — the gate goes on") \
            in (slice_dir / "log.txt").read_text()


def test_a_ruling_on_another_command_accepts_no_red_suite_in_a_sibling():
    """On that repo's lint, or on the primary's component of the same name:
    the suite the wrap-up broke there leaves it out."""
    for ruling in (f"accept {PROJECT} test", "accept ../Sibling lint"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            ruled_plan(slice_dir, f"{ruling} — red before this slice, ANS-99",
                       body=phase_section("1", "Chart change", "../Sibling"))
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                             wrap_gates=[False, False, True])
            assert run_to_exit(r) == 0 and not r.script
            wu = load_state(slice_dir)["wrap_up"]
            assert wu["outcome"] == "left_out", ruling
            assert wu["reason"].startswith(
                f"`{APP_TEST}` in Sibling is red with its commits on two runs, "
                "and is green without them (")


APP_BUILD = f"kc project build --project {PROJECT}"


class BuildingLoop(RealGitLoop):
    """RealGitLoop whose code repo has a build that reads its tree: red while
    app.ini says `broken`, in the full test run and under the wrap-up's gate
    alike, where it is the one command that can be red."""

    def _broken(self):
        ini = self.repo_root / "app.ini"
        return ini.exists() and ini.read_text() == "broken\n"

    def _run_sweep_cmd(self, root, component, verb, *args):
        self.sweep_reds = ({(component, "build")} if self._broken()
                           and Path(root) == self.repo_root else set())
        return super()._run_sweep_cmd(root, component, verb, *args)

    def _run_doc_gate(self, ds, *args, older=None, at=None, **kw):
        self.doc_gates = [APP_BUILD in (older or {}) or not self._broken()]
        ran = super()._run_doc_gate(ds, *args, older=older, at=at, **kw)
        if at is not None:
            at["cmd"] = APP_BUILD
        return ran

    def _doc_gate_exec(self, argv, log_file, env=None):
        self.bare_gates = [not self._broken()]
        return super()._doc_gate_exec(argv, log_file, env)


def stops_behind_the_wrap_up(loop):
    """`_commit_report` that a stop meets at the wrap-up's last commit, the
    stage's outcome on record."""
    real = loop._commit_report

    def commit_report(message, *args, **kw):
        if message.endswith("after the wrap-up"):
            raise KeyboardInterrupt
        return real(message, *args, **kw)

    return commit_report


def fixed_after_review(repo, sib, rel, text, at=None):
    """The world's coding, and a finding of its review whose fix phase commits
    `text` to `rel` in the code repo, or in the sibling where `at` is that
    one, behind the full test run."""
    *coding, _ = coded(repo, sib)
    return [*coding, ("code-reviewer", {
                "outcome": "issues", "summary": "gaps",
                "findings": [dict(BLOCKER, target="../Sibling" if at == sib
                                  else PROJECT)]}),
            (*V["exec_done"], committing_in(at or repo, rel, text,
                                            "P3: the gap")),
            V["review_signoff"]]


def test_a_red_a_fix_phase_made_goes_to_the_full_run_before_the_docs():
    """The review's fix phase breaks the build, which no phase gate runs, and
    the wrap-up's gate is the first to build since the full run. The slice did
    that, so it is no flake with a card: the full run is made again on the
    wrap-up's commits, its red has its red phase, and the docs and the test
    agent come after it. A stop right behind the wrap-up changes none of it,
    and the wrap-up runs once."""
    for stop in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            script = [
                *fixed_after_review(repo, sib, "app.ini", "broken\n"),
                (*V["exec_done"], committing_in(repo, "app.ini", "mended\n",
                                                "P4: the build")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))]
            r = BuildingLoop(slice_dir, script, repo_root=repo,
                             wrap_ups=[wraps_up(repo, sib)])
            if stop:
                r._commit_report = stops_behind_the_wrap_up(r)
                assert run_to_exit(r) == 130
                assert load_state(slice_dir)["run_phase"] == "wrap-up"
                r = BuildingLoop(slice_dir, r.script, resume=True,
                                 repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert len(r.wrap_up_sessions) == (0 if stop else 1)
            assert real_log(repo) == ["P4: the build", "B1: the page",
                                      "P3: the gap", "P1: the app", "init"]
            state = load_state(slice_dir)
            [red] = state["wrap_up"]["base_reds"]
            assert (red["cmd"], red["head"]) == (APP_BUILD, sh(
                repo, "log", "-1", "--format=%H", "--grep=^P3:"))
            assert [h["role"] for h in state["history"] if h["role"] in (
                "sweep", "wrap-up", "code-reviewer", "doc-writer",
                "test-agent")] == [
                "sweep", "code-reviewer", "code-reviewer", "wrap-up", "sweep",
                "sweep", "code-reviewer", "doc-writer", "test-agent"]
            [phase] = state["red_phases"].values()
            assert [row["verb"] for row in phase["rows"]] == ["build"]
            assert "red_since" not in state["gate_sweep"]
            # nothing in the report calls it a flake
            store = json.loads((slice_dir / "close-out.json").read_text())
            assert [e["id"] for e in store["entries"]
                    if e["kind"] == "defect"] == ["B1"]
            log = (slice_dir / "log.txt").read_text()
            assert (f"[wrap-up] repo/{PROJECT}'s build is red on "
                    f"{red['head'][:12]}, with repo not as the full test run "
                    "had it — the run is made again before the docs") in log
            assert (f"The wrap-up's gate met repo/{PROJECT} build red without "
                    "the wrap-up's commits, on bases full test run 1 never ran "
                    "on") in json.dumps(state["progress"])


def test_a_red_the_full_run_made_again_does_not_have_was_a_flake():
    """Its entry is written then. A phase that merged in either repo has the
    run made again, since the suite may read the one beside it: in the red's
    repo and in each that moved, the other one's rows standing."""
    for beside in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            r = RealGitLoop(
                slice_dir, [*fixed_after_review(repo, sib, "gap.py",
                                                "gap = 0\n",
                                                at=sib if beside else repo),
                            V["doc_done"],
                            (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page"))],
                doc_gates=[False] * 2, bare_gates=[False])
            assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            assert state["wrap_up"]["outcome"] == "landed"
            assert state["sweep_runs"] == 2 and "red_phases" not in state
            everywhere = [(str(root), PROJECT, verb) for root in (sib, repo)
                          for verb in gate_commands.SWEEP_VERBS]
            assert r.sweep_calls == everywhere + [
                call for call in everywhere if beside or call[0] == str(repo)]
            assert state["gate_sweep"]["since"] == (
                {} if beside else {str(sib.resolve()): 1})
            assert state["gate_sweep"]["commits"] == {
                str(root): sh(root, "rev-parse", "main")
                for root in (repo, sib)}
            store = json.loads((slice_dir / "close-out.json").read_text())
            [entry] = [e for e in store["entries"] if e["kind"] == "defect"
                       and e["id"] != "B1"]
            assert entry["headline"].startswith(
                f"repo/{PROJECT}'s test was red under the wrap-up's gate, and")
            assert ("Full test run r2, made again after it, was green on it, "
                    "so it is a flake, or something in the environment went "
                    "wrong since.") in flat("\n".join(entry["body"]))
            [red] = state["wrap_up"]["base_reds"]
            assert red["moved"] == [str(sib if beside else repo)]


def test_the_run_made_again_covers_the_reds_repo_where_it_did_not_move():
    """The wrap-up was left out, and the phase that merged since is another
    repo's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(sib): "main"},
                   "gate_sweep": {
                       "run": 1, "results": [], "outcome": "green",
                       "commits": {str(repo): "a1", str(sib): "s1"}}}
        r._sweep_heads = lambda targets: {str(repo): "a1", str(sib): "s2"}
        assert not r._full_run_owed() and r._owed_again_in() is None
        r._owe_full_run({"repo": str(repo), "cmd": APP_TEST, "head": "a1",
                         "moved": [str(sib)]})
        assert r._full_run_owed()
        assert r._owed_again_in() == {str(repo), str(sib)}
        assert (f"[wrap-up] repo/{PROJECT}'s test is red on a1, with Sibling "
                "not as the full test run had it") in log_of(r)


def test_a_red_the_full_run_noted_has_no_run_made_again_over_a_moved_base():
    """It has its entry, and that run would only note it once more: before the
    docs of every slice with a fix phase, in every repo."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        script = [*fixed_after_review(repo, sib, "gap.py", "gap = 0\n"),
                  V["doc_done"],
                  (*V["test_clean"], pushes_the_slice(repo, sib))]
        script[2:2] = [FIXER_UNPLACED] * 2
        r = RealGitLoop(
            slice_dir, script, repo_root=repo, sweep_reds={(PROJECT, "test")},
            wrap_ups=[wraps_up(repo, sib)], doc_gates=[False] * 2,
            bare_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [red] = state["wrap_up"]["base_reds"]
        assert red["noted"] is True and red["moved"] == [str(repo)]
        assert state["sweep_runs"] == 1
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert {e["id"] for e in store["entries"] if e["kind"] == "defect"} \
            == {"B1", *(rec["entry"] for rec in state["noted_reds"])}


def test_a_green_the_run_made_again_took_is_said_to_be_that_ones():
    """A phase's gate had run the suite whole on the very tree: the run made
    again passes over it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("backend", "gate"): [(1, None)] * 3})
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        r._note_greens(repo, r._tree_now(repo), [
            (component_argv("backend"), "green", "/p3.log")], "P3 gate r1")
        wu = gate_record(r)
        assert wrap_up_gated(r, wu) is None
        r._wrap_up_decide(wu, "left_out")
        with in_the_split(r):
            assert r._ensure_gate_sweep()["run"] == 2
        assert ("backend", "sweep", None) not in r.selections
        entry, _ = the_one_entry(r.slice_dir)
        assert ("Full test run r2, made again after it, took the green P3 gate "
                "r1 had left on the same tree, so it is a flake, or something "
                "in the environment went wrong since.") in flat(
                    "\n".join(entry["body"]))


def test_a_red_in_a_repo_the_full_run_never_covered_goes_to_that_run():
    """A later phase was the first to touch the repo. The record holds the red
    once, and dies with the run it is on."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("frontend", "gate"): [(1, None)] * 3})
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        wu = gate_record(r)
        del r.state["gate_sweep"]["commits"][str(repo)]
        assert wrap_up_gated(r, wu) is None
        for _ in range(2):
            r._wrap_up_decide(wu, "landed")
        assert r.state["gate_sweep"]["red_since"] == wu["base_reds"]
        assert r._full_run_owed()
        assert not json.loads(
            (r.slice_dir / "close-out.json").read_text())["entries"]


def test_a_primary_gate_timed_out_once_and_green_on_its_rerun_lands_the_wrap_up():
    """Slice 038 (AIWF-176): the gate with the wrap-up's commits ran
    `kc project test` past GATE_TIMEOUT, and the wrap-up was left out on
    that one run. A timeout there is a red: the same tree is gated once
    more, and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=["timeout", True])
        assert run_to_exit(r) == 0
        assert not (slice_dir / "bailout.json").exists()
        # timed out, then green on the same branch — no run without its
        # commits
        assert r.doc_gate_calls == ["timeout", True]
        assert r.bare_gate_calls == []
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert r.fake_git.refs[str(sib)]["main"] == SW1
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert not left_out_event(slice_dir)
        narration = (slice_dir / "log.txt").read_text()
        assert ("[wrap-up] gate #1 timed out — doc gate `kc project "
                f"test` exceeded {driver_config.GATE_TIMEOUT}s (output in "
                f"{slice_dir / 'doc_gate_r1.log'})") in narration
        assert (f"[wrap-up] `{APP_TEST}` in repo timed out with its commits — "
                "once more on the same tree before anything is concluded") \
            in narration
        assert "is red with its commits" not in narration


def test_a_primary_gate_timed_out_twice_goes_to_the_run_without_its_commits():
    """Timed out on both runs with its commits, the wrap-up goes on as two
    reds do: once more without them, which tells whose red it is."""
    # a timeout and a red, either way round, say that there was one of each
    mixed = "went red and timed out with its commits"
    for gates, went in ((["timeout", "timeout"],
                         "timed out with its commits on two runs"),
                        (["timeout", False], mixed),
                        ([False, "timeout"], mixed)):
        with tempfile.TemporaryDirectory() as tmp:
            r, slice_dir, *_ = left_out_run(
                tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
                f"`{APP_TEST}` in repo {went}, and is green without them "
                "(output in ", "done", doc_gates=gates)
            assert r.doc_gate_calls == gates
            assert (f"[wrap-up] `{APP_TEST}` in repo {went} — once on main "
                    "without them") in (slice_dir / "log.txt").read_text()
            assert (f"(output in {slice_dir / 'doc_gate_r2.log'})"
                    in load_state(slice_dir)["wrap_up"]["reason"])
    # past the time without them too: the base's, and the wrap-up lands
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=["timeout"] * 2, bare_gates=["timeout"])
        assert run_to_exit(r) == 0
        assert main_of(r, repo) == ["d1", W1, "m0"]
        [red] = load_state(slice_dir)["wrap_up"]["base_reds"]
        assert red["tests"] is None


def test_a_project_without_a_doc_phase_runs_the_wrap_up_and_lands_it():
    """Or lands nothing of one left out: no doc branch, no doc phase on
    record, and nothing pushed by the driver."""
    for verdict, main in ((WRAP_DONE, [W1, "m0"]),
                          ({"outcome": "blocked", "summary": "no"}, ["m0"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(doc=False))
            plant_waiting(slice_dir)
            script = wrap_script(repo)
            r = ScriptedLoop(slice_dir, [*script[:2], script[3]],
                             repo_root=repo,
                             wrap_ups=[(verdict, wrap_up_fixes(repo))])
            assert run_to_exit(r) == 0 and not r.script
            landed = verdict is WRAP_DONE
            assert r.doc_gate_calls == ([True] if landed else [])
            assert main_of(r, repo) == main
            assert DOCS not in r.fake_git.refs[str(repo)]
            assert not pushes(r)
            state = load_state(slice_dir)
            assert "doc_phase" not in state
            outcome = "landed" if landed else "left_out"
            assert state["wrap_up"]["outcome"] == outcome
            assert state["run_phase"] == "done"
            report = " ".join((slice_dir / "close-out-record.md").read_text()
                              .split())
            header = report[report.index("Run:"):report.index("## ")]
            assert f"wrap-up {outcome.replace('_', ' ')}" in header
            assert "doc phase" not in header


def test_a_held_repo_gets_no_wrap_up_branch_and_is_named_in_the_prompt():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
        assert run_to_exit(r) == 0
        assert not [c for root, c in r.fake_git.calls
                    if str(root) == str(sib) and c[:3] == ("checkout", "-b",
                                                           WRAP)]
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert ("- The plan holds these repos (`## Push holds`): they are not "
                "yours to\n  change, and the driver cut no branch in them:\n"
                "  - ../Sibling — a push deploys dev and prd together\n") \
            in prompt
        assert "yours to push" not in prompt
        assert f"  - {sib} — branch" not in prompt
        assert list(load_state(slice_dir)["wrap_up"]["repos"]) == [str(repo)]
        assert main_of(r, repo) == ["d1", W1, "m0"]


def test_a_resume_into_the_wrap_up_starts_it_again_from_a_clean_slate():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)

        def interrupted(loop):
            loop.fake_git.dirty_roots[str(repo)] = " M half-done.py"
            raise KeyboardInterrupt

        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(
                             repo, sib, then=interrupted))])
        assert run_to_exit(r) == 130
        state = load_state(slice_dir)
        assert state["run_phase"] == "wrap-up" and "doc_phase" not in state
        assert state["wrap_up"]["store"] == "spec1"
        assert not close_out_worklist.worklist(slice_dir), "the attempt struck B1"

        r2 = ScriptedLoop(slice_dir, r.script, resume=True, repo_root=repo,
                          wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        same_repos(r2, r)
        r2.fake_git.parents.pop(W1)
        r2.fake_git.parents.pop(SW1)
        assert run_to_exit(r2) == 0
        g = r2.fake_git
        calls = [(str(root), c) for root, c in g.calls]
        # the tree it left put back, its changes discarded, its branches
        # deleted before they are cut again
        first_cut = calls.index((str(repo), ("checkout", "-b", WRAP, "m0")))
        assert calls.index((str(repo), ("reset", "--hard", "HEAD"))) < first_cut
        assert calls.index((str(repo), ("branch", "-D", WRAP))) < first_cut
        assert calls.index((str(sib), ("branch", "-D", WRAP))) < first_cut
        # the store back to where it stood: B1 waits again, and the second
        # dispatch is told so
        assert "B1 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert any("back to where it stood before the wrap-up (spec1)" in m
                   for m in g.specs_commits)
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_resume_past_the_wrap_up_never_dispatches_it():
    """Once a run, whatever became of it, though an entry of its waits."""
    docs, landing, done = (doc_run(), doc_run("landing", phases=["1"],
                                              heads={}),
                           doc_run("done", phases=["1"]))
    for run_phase, ds, outcome in (("docs", docs, "left_out"),
                                   ("docs", landing, "landed"),
                                   ("delivery", done, "left_out"),
                                   ("test", done, "skipped")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First", PROJECT,
                                                       True)])
            plant_waiting(slice_dir)
            (slice_dir / "state.json").write_text(json.dumps(merged_state(
                repo, run_phase, doc_phase=ds, wrap_up={
                    "outcome": outcome, "reason": None, "session": None,
                    "entries": ["B1"], "store": None, "repos": {}})))
            r = ScriptedLoop(slice_dir, TAIL if ds is docs else TAIL[1:],
                             resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script, run_phase
            assert not r.wrap_up_sessions, run_phase
            assert close_out_worklist.worklist(slice_dir), "B1 still waits"
            state = load_state(slice_dir)
            assert state["wrap_up"]["outcome"] == outcome
            assert state["doc_phase"]["stage"] == "done"


# -- the tail over real git -----------------------------------------------------
#
# What reaches which base from the wrap-up to Acceptance, what each session
# is handed of it, and what a stop leaves: the code repo and a sibling, each
# with an origin.

def killed_between_merges(slice_dir, repo, sib):
    """The world's run up to a stop with the wrap-up merged in the code repo
    and not yet in the sibling."""
    r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                    wrap_ups=[wraps_up(repo, sib)])
    real = r.git

    def git(*args, root=None, check=True):
        if args[:1] == ("merge",) and WRAP in args and root == sib:
            raise KeyboardInterrupt
        return real(*args, root=root, check=check)

    r.git = git
    assert run_to_exit(r) == 130


def test_what_was_done_by_hand_over_a_stop_in_the_wrap_up_is_kept():
    """In each repo it had branched. Its own commit and its own half edit are
    kept too, as the stage starts over, and nobody is asked about a repo that
    holds those alone."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def stopped(loop):
            (sib / "chart.yaml").write_text("chart: half\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, stopped)])
        assert run_to_exit(r) == 130
        sha = commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        (repo / "app.py").write_text("app = 3  # an experiment\n")
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r2) == 0 and not r2.script
        assert real_log(repo) == ["B1: the page", "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "P2: the chart", "init"]
        assert real_log(repo, "aside/074-wrap-up")[0] == "by hand"
        rows, [event] = put_asides(slice_dir)
        assert close_out_routes.route(event)[0] == "operator:risk"
        theirs = [row for row in rows if not row.get("cut")]
        assert {row["repo"] for row in theirs} == {str(repo)}
        [made] = [row["commits"] for row in theirs if "commits" in row]
        assert [c["subject"] for c in made] == ["B1: the page", "by hand"]
        assert made[-1]["sha"] == sha
        assert ["an experiment" in Path(row["patch"]).read_text()
                for row in theirs if "patch" in row] == [True]
        assert {row["repo"] for row in rows if row.get("cut")} == {str(sib)}

    # none of its session's on the branch: the base takes the commit
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        halted_before(tmp, slice_dir, repo, sib, lambda loop: commit_file(
            sib, "values.yaml", "by hand\n", "by hand"), step="wrap-up",
            wrap_ups=[wraps_up(repo, sib)])
        assert real_log(sib) == ["B1: the chart", "by hand", "P2: the chart",
                                 "init"]
        assert put_asides(slice_dir) == ([], [])


def test_a_commit_the_wrap_up_is_taken_off_a_base_with_is_kept():
    """Its session, or somebody beside it, commits on the base itself: the
    base goes back and the wrap-up is left out, but the commit has a branch."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def on_the_base(loop):
            sh(sib, "checkout", "-q", "main")
            commit_file(sib, "values.yaml", "by hand\n", "by hand")

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            repo_root=repo, wrap_ups=[wraps_up(repo, sib, on_the_base)])
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert real_log(sib) == ["P2: the chart", "init"]
        assert real_log(sib, "aside/074-wrap-up") == ["by hand",
                                                      "P2: the chart", "init"]
        [event] = left_out_event(slice_dir)
        assert "kept on `aside/074-wrap-up`" in event["headline"]


def test_a_kill_between_two_repos_merges_lands_the_rest_on_resume():
    """Its gates were green, so the wrap-up's work is done: no session, no
    gate and nothing taken back, and its commits on record once."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        wu = load_state(slice_dir)["wrap_up"]
        assert wu["green"] is True and wu["outcome"] is None
        assert real_log(repo)[0] == "B1: the page"
        assert real_log(sib)[0] == "P2: the chart"

        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert not r2.wrap_up_sessions
        assert r2.wrap_gate_calls == [] == r2.doc_gate_calls
        assert real_log(repo)[0] == "B1: the page"
        assert real_log(sib)[0] == "B1: the chart"
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [rec] = [rec for rec in state["base_dispatches"]
                 if rec["role"] == "wrap-up"]
        assert [c["sha"] for c in rec["commits"]] == [
            sh(root, "log", "--format=%H", "--grep=^B1:")
            for root in (repo, sib)]
        assert "~~B1" in load_report(slice_dir)
        assert criterion(slice_dir) == "The page says 6."


def test_a_commit_made_by_hand_over_a_stop_is_never_undone_with_the_wrap_up():
    """The operator's, on the sibling's base while the run stood between the
    two merges: the wrap-up's branch no longer fast-forwards there, so all of
    it is left out, its merge in the other repo undone, and that commit
    stays. What lay uncommitted beside it is put aside."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        assert real_log(repo)[0] == "B1: the page"
        commit_file(sib, "values.yaml", "by hand\n", "the operator's")
        (sib / "notes.txt").write_text("the operator's, uncommitted\n")
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert real_log(repo) == ["P1: the app", "init"]
        assert real_log(sib) == ["the operator's", "P2: the chart", "init"]
        # what lay uncommitted beside it is no session's to commit
        assert not sh(sib, "status", "--porcelain")
        [row], [_] = put_asides(slice_dir)
        assert (Path(row["untracked"]) / "notes.txt").read_text() == \
            "the operator's, uncommitted\n"
        assert left_out_event(slice_dir)


def test_a_stop_inside_the_leave_out_of_a_green_wrap_up_starts_it_over():
    """Its branches did not land and were being undone: the resume does not
    try them again."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        commit_file(sib, "values.yaml", "by hand\n", "the operator's")
        r2 = RealGitLoop(slice_dir, [], resume=True, repo_root=repo)

        def stops(*args, **kw):
            raise KeyboardInterrupt

        r2._wrap_up_restore_store = stops
        assert run_to_exit(r2) == 130
        assert load_state(slice_dir)["wrap_up"]["outcome"] is None

        r3 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r3) == 0 and not r3.script
        assert len(r3.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert real_log(repo) == ["B1: the page", "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "the operator's",
                                 "P2: the chart", "init"]


def test_a_stopped_wrap_up_is_undone_before_a_phase_the_stop_added_runs():
    """The store and the criteria go back first, so what that phase's agents
    enter stays; the stage starts over on it when the run gets there."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def stopped(loop):
            (repo / "app.py").write_text("half done\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, stopped)])
        assert run_to_exit(r) == 130
        assert criterion(slice_dir) == "The page says 6."
        append_phase("3", "Added over the stop")(r)

        def enters(loop):
            assert criterion(slice_dir) == "The page says 5."
            assert (repo / "app.py").read_text() == "app = 2\n"
            close_out_store.append_entry(slice_dir, "Bugs", "P3's own", "body",
                                         consequence="c", provenance="read P3")

        seen = []
        r2 = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap", enters)),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo,
            wrap_ups=[wraps_up(repo, sib, lambda loop: seen.append(
                close_out_store.live_ids(slice_dir)))])
        assert run_to_exit(r2) == 0 and not r2.script
        assert "B1 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert "B2 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert "B1" not in seen[0] and "B2" in seen[0]
        assert real_log(repo) == ["B1: the page", "P3: the gap",
                                  "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "P2: the chart", "init"]
        assert "P3's own" in load_report(slice_dir)
        assert load_state(slice_dir)["doc_phase"]["phases"] == ["1", "2", "3"]


def wording(slice_dir):
    return {item["id"]: item["description"] for item in json.loads(
        (slice_dir / "verification.json").read_text())["items"]}


def words(slice_dir, vid, text):
    """A criterion worded by hand, or a new one entered."""
    path = slice_dir / "verification.json"
    data = json.loads(path.read_text())
    item = next((i for i in data["items"] if i["id"] == vid), None)
    if item is None:
        item = {**data["items"][0], "id": vid}
        data["items"].append(item)
    item["description"] = text
    path.write_text(json.dumps(data))


def test_what_was_written_over_a_wrap_ups_stop_stays_when_it_starts_over():
    """The operator adds a phase with its criterion, enters an entry, strikes
    one and notes on another while the run stands stopped in the wrap-up, by a
    limit or an interrupt. The resume takes back what the wrap-up wrote, its
    rewording and its strike, and nothing of theirs: the phase is ruled on its
    criterion. A criterion they reworded after the session is as they left it,
    and the log names the commit that holds what the other replaced."""
    for ends in ("limit", "interrupt"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            write_criteria(slice_dir, {"description": "The page says 5."},
                           {"description": "The chart is 1."},
                           {"description": "The door is shut."})
            for headline in ("struck by hand", "noted by hand"):
                close_out_store.append_entry(slice_dir, "Bugs", headline, "body",
                                             consequence="c", provenance="read P1")
            sh(specs, "add", "-A")
            sh(specs, "commit", "-qm", "the criteria")

            def wrote(loop, slice_dir=slice_dir, ends=ends):
                words(slice_dir, "V02", "The chart is 2.")
                close_out_wrap_up.leave_entry(slice_dir, "B3", "wrap-up", "looked at it")
                close_out_store.append_entry(slice_dir, "Bugs", "the wrap-up's own",
                                             "b", consequence="c", by="wrap-up")
                if ends == "interrupt":
                    raise KeyboardInterrupt

            _, session = wraps_up(repo, sib, wrote)
            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[(WEEKLY_LIMIT_TEXT if ends == "limit"
                                       else WRAP_DONE, session)])
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r) == (7 if ends == "limit" else 130)
            assert load_state(slice_dir)["run_phase"] == "wrap-up"
            assert list(load_state(slice_dir)["wrap_up"]["reworded"]) == [
                "V01", "V02"]
            assert wording(slice_dir)["V01"] == "The page says 6."

            append_phase("3", "Added over the stop")(r)
            words(slice_dir, "V04", "The gap is closed.")
            words(slice_dir, "V02", "The chart is 7.")
            words(slice_dir, "V03", "The door is open.")
            sh(specs, "commit", "-qam", "plan: P3 and V04")
            close_out_edits.strike_entry(slice_dir, "B2", "not worth it")
            close_out_edits.add_note(slice_dir, "B3", "the operator", "seen on dev")
            close_out_store.append_entry(slice_dir, "Bugs", "entered by hand", "b",
                                         consequence="c", provenance="witnessed")
            theirs = {"V01": "The page says 5.", "V02": "The chart is 7.",
                      "V03": "The door is open.", "V04": "The gap is closed."}

            def finds(loop, slice_dir=slice_dir, theirs=theirs):
                assert wording(slice_dir) == theirs
                assert close_out_store.live_ids(slice_dir) == {"B1", "B3", "B5", "E1"}
                assert "had left in repo and Sibling as it was cut short" in \
                    entry_of_store(slice_dir, "E1")["headline"]
                assert entry_of_store(slice_dir, "B2")["strike"]["reason"] \
                    == "not worth it"
                b3 = entry_of_store(slice_dir, "B3")
                assert not b3["wrap_up"]
                assert [n["text"] for n in b3["notes"]] == [["seen on dev"]]
                assert entry_of_store(slice_dir, "B5")["headline"] \
                    == "entered by hand"

            r2 = RealGitLoop(slice_dir, [
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap", finds)),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo,
                wrap_ups=[wraps_up(repo, sib)])
            assert run_to_exit(r2) == 0 and not r2.script
            ruled_on = json.loads((slice_dir / "verification.json").read_text())
            assert {i["id"]: i["verdict"] for i in ruled_on["items"]} \
                == dict.fromkeys(theirs, "pass")
            [line] = [line for line in (slice_dir / "log.txt").read_text()
                      .splitlines() if "is worded as it was before" in line]
            assert "criterion V01 " in line
            held = sh(specs, "show", f"{line.split()[-1]}:./"
                      + str((slice_dir / 'verification.json').relative_to(specs)))
            assert "The page says 6." in held and "The gap is closed." in held


def left_nothing_on_record(slice_dir):
    """The state as a driver killed with the wrap-up's session leaves it."""
    state = load_state(slice_dir)
    for key in ("reworded", "added", "removed"):
        del state["wrap_up"][key]
    (slice_dir / "state.json").write_text(json.dumps(state))


def criteria_event(slice_dir):
    return [e for e in json.loads((slice_dir / "close-out.json").read_text())[
        "entries"] if e["headline"].startswith("Acceptance criteria went back")]


def test_a_criterion_changed_over_a_drivers_death_goes_back_with_its_commit():
    """The driver died with the wrap-up's session, so nothing on record says
    what the session left: each criterion worded otherwise goes back, the log
    names it, and the commit it names holds the words."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)

        def killed(loop):
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, killed)])
        assert run_to_exit(r) == 130
        left_nothing_on_record(slice_dir)
        words(slice_dir, "V01", "The page says 7.")
        seen = []
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE, lambda loop: (
                seen.append(criterion(slice_dir))))])
        assert run_to_exit(r2) == 0
        assert seen == ["The page says 5."]
        [line] = [line for line in (slice_dir / "log.txt").read_text()
                  .splitlines() if "criterion V01 is worded" in line]
        assert "The page says 7." in sh(
            specs, "show", f"{line.split()[-1]}:./"
            + str((slice_dir / "verification.json").relative_to(specs)))


def test_what_went_back_over_a_drivers_death_is_an_event_with_both_wordings():
    """The slice is ruled on words the operator had replaced, and only the log
    said so (review of W3's fixes, advisory 15). One they took out comes back
    too, and one that came stays, since nothing says whose it is. A stop with
    the session's end on record enters nothing: it tells theirs apart."""
    for killed in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            write_criteria(slice_dir, {"description": "The page says 5."},
                           {"description": "The chart is 1."},
                           {"description": "The door is shut."})
            sh(specs, "commit", "-qam", "the criteria")

            def stops(loop):
                raise KeyboardInterrupt

            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[wraps_up(repo, sib, stops)])
            assert run_to_exit(r) == 130
            if killed:
                left_nothing_on_record(slice_dir)
            words(slice_dir, "V02", "The chart is 7.\nFor good.")
            words(slice_dir, "V04", "The gap is closed.")
            path = slice_dir / "verification.json"
            data = json.loads(path.read_text())
            data["items"] = [i for i in data["items"] if i["id"] != "V03"]
            path.write_text(json.dumps(data))
            seen = []
            r2 = RealGitLoop(slice_dir, [
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo, wrap_ups=[(
                    WRAP_DONE, lambda loop, seen=seen, slice_dir=slice_dir:
                    seen.append(wording(slice_dir)))])
            assert run_to_exit(r2) == 0
            if not killed:
                assert seen == [{"V01": "The page says 5.",
                                 "V02": "The chart is 7.\nFor good.",
                                 "V04": "The gap is closed."}]
                assert criteria_event(slice_dir) == []
                continue
            assert seen == [{
                "V01": "The page says 5.", "V02": "The chart is 1.",
                "V03": "The door is shut.", "V04": "The gap is closed."}]
            [event] = criteria_event(slice_dir)
            assert event["headline"].endswith(": V01, V02 and V03")
            body = "\n".join(event["body"])
            assert ("**V02** read:\n\n> The chart is 7.\n> For good.\n\nand "
                    "reads again:\n\n> The chart is 1.") in body
            assert ("**V03** was gone, and reads again:\n\n> The door is "
                    "shut.") in body
            sha = re.search(r"spec repo's `([0-9a-f]{12})`", body).group(1)
            assert "The chart is 7." in sh(
                specs, "show", f"{sha}:./{path.relative_to(specs)}")
            log = (slice_dir / "log.txt").read_text()
            assert ("criterion V04 came since the wrap-up began, and nothing "
                    "says who added it: it stays") in log
            assert "criterion V03 is there again as it was before" in log


def test_a_kill_between_that_event_and_the_criteria_leaves_one_event():
    """It is entered first, so that no change goes unsaid, and once."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)

        def killed(loop):
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, killed)])
        assert run_to_exit(r) == 130
        left_nothing_on_record(slice_dir)
        with patched(run_loop.take_back, take_criteria=lambda *a: killed(r)):
            assert run_to_exit(RealGitLoop(slice_dir, [], resume=True,
                                           repo_root=repo)) == 130
        assert criterion(slice_dir) == "The page says 6."
        assert len(criteria_event(slice_dir)) == 1
        assert run_to_exit(RealGitLoop(
            slice_dir, [V["doc_done"],
                        (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE,)])) == 0
        assert criterion(slice_dir) == "The page says 5."
        assert len(criteria_event(slice_dir)) == 1


def test_a_file_a_hand_edit_broke_over_a_wrap_ups_stop_stops_the_resume():
    """One comma too many, and what was written there over the stop was put
    away under the file as it stood before (review of W3's fixes, advisory
    16). Put right, the resume takes back the wrap-up's and nothing else. One
    that ran to its end and left a file broken is taken back as ever."""
    for name in ("close-out.json", "verification.json"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)

            def stops(loop):
                raise KeyboardInterrupt

            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[wraps_up(repo, sib, stops)])
            assert run_to_exit(r) == 130
            words(slice_dir, "V02", "The gap is closed.")
            close_out_store.append_entry(slice_dir, "Bugs", "entered by hand", "b",
                                         consequence="c")
            path = slice_dir / name
            good = path.read_text()
            broken = good[:good.rindex("]")] + "," + good[good.rindex("]"):]
            path.write_text(broken)
            sh(specs, "commit", "-qam", "by hand")
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(RealGitLoop(
                    slice_dir, [], resume=True, repo_root=repo)) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert bail["details"].startswith(
                f"{path} is not valid JSON: "), bail["details"]
            assert path.read_text() == broken
            path.write_text(good)
            r = RealGitLoop(slice_dir, [
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE,)])
            assert run_to_exit(r) == 0
            assert wording(slice_dir) == {"V01": "The page says 5.",
                                          "V02": "The gap is closed."}
            assert entry_of_store(slice_dir, "B2")["headline"] \
                == "entered by hand"
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        _, given = left_out_for_a_red(slice_dir, repo, sib, lambda loop: (
            slice_dir / "verification.json").write_text("{"))
        assert given == {"V01": "The page says 5."}


def test_a_criterion_a_left_out_wrap_up_added_goes_and_one_it_took_out_is_back():
    """Neither did, and no line said so."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def splits(loop):
            path = slice_dir / "verification.json"
            data = json.loads(path.read_text())
            data["items"] = [{**data["items"][0], "id": vid}
                             for vid in ("V02", "V03")]
            path.write_text(json.dumps(data))

        _, given = left_out_for_a_red(slice_dir, repo, sib, splits)
        assert given == {"V01": "The page says 5."}
        log = (slice_dir / "log.txt").read_text()
        assert ("criterion V01 is there again as it was before the wrap-up; "
                "the file without it is in ") in log
        for vid in ("V02", "V03"):
            assert (f"criterion {vid}, which the wrap-up added, is taken out; "
                    "it is in ") in log


def left_out_for_a_red(slice_dir, repo, sib, *also, before=None):
    """The world's run to its end with the wrap-up left out for a red of its
    own, `before` a step's effect ahead of it and `also` the rest of its
    session; the loop, and the criteria as the hold found them."""
    given = []
    script = coded(repo, sib)
    if before:
        script[2] = (*V["review_signoff"], before)
    r = RealGitLoop(slice_dir, [
        *script, V["doc_done"],
        (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo,
        wrap_ups=[wraps_up(repo, sib, *also)], doc_gates=[False, False])
    r._owed_hold = lambda: given.append(wording(slice_dir))
    assert run_to_exit(r) == 0
    assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
    return r, given[0]


def test_a_criterion_not_committed_before_the_wrap_up_goes_back_to_its_words():
    """They are committed with the store before the dispatch, so that what a
    left-out wrap-up reworded goes back to them and not to the last commit."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        _, given = left_out_for_a_red(
            slice_dir, repo, sib, lambda loop: words(slice_dir, "V01", "Else."),
            before=lambda loop: words(slice_dir, "V01", "The page says 4."))
        assert given == {"V01": "The page says 4."}


def test_what_a_left_out_wrap_up_reworded_is_in_the_history():
    """Also where its session never committed it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        _, given = left_out_for_a_red(slice_dir, repo, sib)
        assert given == {"V01": "The page says 5."}
        [line] = [line for line in (slice_dir / "log.txt").read_text()
                  .splitlines() if "criterion V01 is worded" in line]
        assert "The page says 6." in sh(
            specs, "show", f"{line.split()[-1]}:./"
            + str((slice_dir / "verification.json").relative_to(specs)))


def test_a_wrap_up_is_taken_back_where_there_were_no_criteria():
    """The store goes back, and no verification.json is made of nothing."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        path = slice_dir / "verification.json"

        def gone(loop):
            path.unlink()
            sh(specs, "commit", "-qam", "no criteria")

        there = []
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib)[:2], (*V["review_signoff"], gone), V["doc_done"],
            (*V["test_clean"], lambda loop: (
                write_criteria(slice_dir, {}),
                pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo, doc_gates=[False, False], wrap_ups=[(
                WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page",
                    lambda loop: close_out_edits.strike_entry(
                        slice_dir, "B1", "fixed", by="wrap-up")))])
        r._owed_hold = lambda: there.append(
            (path.exists(), close_out_store.live_ids(slice_dir)))
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        [(exists, live)] = there
        assert not exists and "B1" in live
        [event] = left_out_event(slice_dir)
        assert event["left_out"], "nothing failed on the way"


def test_a_left_out_wrap_up_gives_back_the_criteria_and_what_it_reconciled():
    """The criterion it reworded stands as it was worded, in the spec repo's
    commit too, and an entry it struck without being given it is live again,
    with a note of what it did."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        close_out_store.append_entry(slice_dir, "Notable events", "a stop", "body",
                                     consequence="none", provenance="witnessed")

        def reconciles(loop):
            close_out_edits.strike_entry(slice_dir, "E1", "resolved", by="wrap-up")

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo,
            wrap_ups=[wraps_up(repo, sib, reconciles)],
            doc_gates=[False, False])
        given = []
        r._owed_hold = lambda: given.append(
            (criterion(slice_dir), sh(specs, "status", "--porcelain", "--",
                                      str(slice_dir / "verification.json"))))
        assert run_to_exit(r) == 0
        wu = load_state(slice_dir)["wrap_up"]
        assert (wu["outcome"], wu["entries"]) == ("left_out", ["B1"])
        assert given == [("The page says 5.", "")]
        assert {"B1", "E1"} <= close_out_store.live_ids(slice_dir)
        event = next(e for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
            if e["id"] == "E1")
        [note] = [n for n in event["notes"]
                  if n.get("history") == close_out_entry.DROPPED]
        assert "left out of the landing" in note["text"][0]
        assert real_log(repo) == ["P1: the app", "init"]


def test_an_entry_entered_while_a_left_out_wrap_up_worked_stays_once():
    """Another session's, in the store the leave-out takes back: it is there
    after it, and the landing the operator then asks for finds it on both
    sides, so it brings back no second one."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        left_out_for_a_red(slice_dir, repo, sib, lambda loop: (
            close_out_store.append_entry(slice_dir, "Bugs", "another session's", "b",
                                         consequence="c", by="the operator"),
            close_out_edits.add_note(slice_dir, "B1", "the operator", "seen on dev")))
        [event] = left_out_event(slice_dir)
        rec = event["left_out"]
        before, left = (json.loads(sh(specs, "show", f"{rec[key]}:{rec['path']}"))
                        for key in ("before", "store"))
        assert entry_of_store(slice_dir, "B2")["headline"] == "another session's"
        assert close_out_wrap_up.restore_wrap_up_writes(
            slice_dir, before, left, {}, "it landed") == ["B1"]
        b1 = entry_of_store(slice_dir, "B1")
        assert b1["strike"]["reason"] == "fixed"
        assert [n["text"] for n in b1["notes"] if not n.get("history")] == [
            ["seen on dev"]]
        assert [e["headline"] for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]].count(
            "another session's") == 1


def test_a_left_out_wrap_ups_event_names_what_the_run_stops_on():
    """An entry owed before the push, or before Acceptance, that the
    wrap-up was to settle: the run stops on it, so the event does not say that
    nothing comes of the leave-out in this run. It is the record's all the
    same."""
    for due, ids in ((None, None), ("push", "B2"), ("test", "B2")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            close_out_store.append_entry(slice_dir, "Bugs", "an address goes out", "b",
                                         consequence="it is public", due=due)
            r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo,
                             wrap_ups=[({"outcome": "blocked",
                                         "summary": "no gate"},
                                        lambda loop: None)])
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r) == (4 if due else 0)
            [event] = left_out_event(slice_dir)
            assert event["consequence"] == (
                f"the run stops on {ids} before anything goes out, owed before "
                "that and unsettled without the wrap-up; what the table gave "
                "the wrap-up comes to the operator in the close-out, said as "
                "not reached" if ids else WRAP_UP_LEFT_OUT_CONSEQUENCE)
            assert close_out_routes.route(event)[0] == "record"
            if due:
                bail = json.loads((slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "owed_hold" and ids in bail["details"]


def test_the_wrap_up_is_a_required_agent_refused_when_missing():
    assert "wrap-up" in driver_config.REQUIRED_AGENTS
    assert driver_config.MODELS["wrap-up"] == ("opus", "xhigh")
    assert driver_config.TIMEOUTS["wrap-up"] == 7200
    assert role_verdicts.VERDICTS["wrap-up"] == {"done", "blocked"}
    with tempfile.TemporaryDirectory() as tmp:
        agents = Path(tmp) / "agents"
        agents.mkdir()
        for role in driver_config.REQUIRED_AGENTS:
            if role != "wrap-up":
                (agents / f"{role}.md").write_text("---\nname: x\n---\n")
        loop = RunLoop.__new__(RunLoop)
        err = io.StringIO()
        with patched(kc_session, AGENTS_DIR=agents), \
                contextlib.redirect_stderr(err):
            try:
                loop._assert_agents()
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("a missing wrap-up.md must exit 2")
        assert "agent definition(s) not found: wrap-up" in err.getvalue()


# -- optional phases (.aiworkflowrc) -----------------------------------------

def test_a_repo_with_no_aiworkflowrc_cannot_be_driven():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".aiworkflowrc").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


# -- resume / reattach --------------------------------------------------------

def test_a_question_the_driver_died_with_is_put_by_the_resume():
    """Its record was on disk and its exit was not, so nobody was asked: the
    resume exits 4 with it, and does not take the plan as it stands for the
    answer. The resume after that does."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        asked = json.loads((slice_dir / "bailout.json").read_text())
        state = load_state(slice_dir)
        del state["exit"]           # as a kill before the exit leaves it
        (slice_dir / "state.json").write_text(json.dumps(state))

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text()) == asked
        assert len(load_state(slice_dir)["bailouts"]) == 1

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script

    # an earlier driver's question was asked, and the one that died after it
    # had its answer
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        assert run_to_exit(r) == 4

        def dies(loop):
            raise KeyboardInterrupt

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], dies)], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 130
        state = load_state(slice_dir)
        del state["exit"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script


def test_a_resume_past_the_review_skips_the_full_run_and_the_review():
    """At each step after it: the run on record stands, and the run goes on
    at the step it stopped in."""
    assert driver_config.PAST_REVIEW == ("wrap-up", "docs", "delivery",
                                         "acceptance")
    for run_phase, roles in (
            ("wrap-up", ["doc-writer", "test-agent"]),
            ("docs", ["doc-writer", "test-agent"]),
            ("delivery", ["test-agent"]), ("acceptance", ["test-agent"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "First", PROJECT, True)])
            (slice_dir / "state.json").write_text(json.dumps(
                merged_state(repo, run_phase, **green_sweep(repo))))
            r = ScriptedLoop(slice_dir, TAIL[-len(roles):], resume=True,
                             repo_root=repo)
            assert run_to_exit(r) == 0
            assert [role for role, *_ in r.spawned] == roles, run_phase
            assert r.sweep_calls == []


def test_a_phase_a_stop_added_runs_before_the_step_the_run_stopped_in():
    """The plan is the queue at each step after the review: the phase runs, a
    review reads it, and the docs follow it, again where they were written
    already."""
    for run_phase, docs_before in (("wrap-up", 0), ("docs", 0),
                                   ("delivery", 1), ("acceptance", 1)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "First", PROJECT, True), ("2", "Added")])
            (slice_dir / "state.json").write_text(json.dumps(
                merged_state(repo, run_phase, **green_sweep(repo))))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script, run_phase
            assert [(role, n) for role, _, n, *_ in r.spawned] == [
                ("code-writer", 1), ("code-reviewer", 1),
                ("doc-writer", docs_before + 1), ("test-agent", 1)]
            assert r.sweep_calls == [], "the green run on record stands"
            ds = load_state(slice_dir)["doc_phase"]
            assert ds["phases"] == (["2"] if docs_before else ["1", "2"])


def test_a_bail_leaves_run_phase_at_its_stage_and_resume_reenters_it():
    """Slice 209's second waste: the doc phase bailed, and the resume replayed
    every step after the phases before reaching the doc writer again.
    `run_phase` is left where the run stopped, so `--resume` re-enters that
    stage — what the contract always promised."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "blocked",
                            "summary": "a survey never came back"}),
        ]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        assert not r1.script
        state = load_state(slice_dir)
        assert state["run_phase"] == "docs", (
            "the stage the run stopped in, not `bailed`")
        assert len(state["bailouts"]) == 1
        assert json.loads((slice_dir / "bailout.json").read_text())["reason"] \
            == "blocked"

        r2 = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == [
            "doc-writer", "test-agent"], "no second review"
        assert r2.sweep_calls == []
        assert load_state(slice_dir)["run_phase"] == "done"


def test_status_says_a_run_bailed():
    """bailout.json is unlinked at every run's start, so one present means
    this run stopped in the stage run_phase names."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3

        class Args:
            pass

        args = Args()
        args.slice_dir = str(slice_dir)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detached_run.cmd_status(args)
        assert "run_phase=acceptance (bailed)" in out.getvalue()
        (slice_dir / "bailout.json").unlink()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detached_run.cmd_status(args)
        assert "run_phase=acceptance  " in out.getvalue()
        assert "(bailed)" not in out.getvalue()


# -- preconditions ------------------------------------------------------------

def test_missing_plan_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_dirty_worktree_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.dirty = " M some/file.py"
        assert run_to_exit(r) == 2


def test_existing_state_requires_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text("{}")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_assert_agents_reports_missing_definitions():
    """The definitions ship with the plugin, so an incomplete agents/ dir means
    a broken install — not something the target repo can supply."""
    with tempfile.TemporaryDirectory() as tmp:
        agents = Path(tmp) / "agents"
        agents.mkdir(parents=True)
        for role in ("code-writer", "code-reviewer"):
            (agents / f"{role}.md").write_text("---\nname: x\n---\n")
        loop = RunLoop.__new__(RunLoop)
        with patched(kc_session, AGENTS_DIR=agents):
            try:
                loop._assert_agents()
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("missing agents must exit 2")


def test_every_required_agent_ships_with_the_plugin():
    """REQUIRED_AGENTS and the shipped agents/ dir must not drift apart — a
    role added to one without the other bails every run at dispatch time."""
    loop = RunLoop.__new__(RunLoop)
    loop._assert_agents()


# -- dry run ------------------------------------------------------------------

def test_dry_run_lists_phases_and_validates_targets(capsys=None):
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Done already", PROJECT, done=True)
            + "\n" + phase_section("2", "Component work", PROJECT)
            + "\n" + phase_section("3", "Chart work", "../Sibling"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                raise AssertionError(
                    f"dry run must pass, exited {e.code}") from None
        text = out.getvalue()
        assert "3 phase(s)" in text
        assert "P1  DONE" in text
        assert f"target={PROJECT} [project]" in text
        assert "target=../Sibling [sibling]" in text
        assert str(sib) in text
        # nothing written: no state.json, so no `target_roots` either
        assert not (slice_dir / "state.json").exists()


def test_a_dry_run_names_the_spec_check_as_a_spec_repo_phases_gate():
    check = (f"python3 {plugin_install.TOOLS_DIR / 'spec_check.py'} --base <the "
             "phase's base> <its worktree>")
    for manifest, gate in ((False, check),
                           (True, f"{check}, then kc project test")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            if manifest:
                gated_specs(tmp)
            specs = specs_phase(slice_dir, tmp)
            loop = RunLoop(slice_dir, resume=False)
            loop._spec_root = specs
            rc_, out, err = dry_run_from(loop, repo)
            assert rc_ == 0, err
            assert f"target=../specs [sibling]  root={specs}  gate: {gate}\n" \
                in out


def test_dry_run_flags_bad_targets():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "X", "nosuch"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        import contextlib
        import io
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("bad target must exit 2")
        assert "target=INVALID" in out.getvalue()
        assert "neither a `kc project list` component" in err.getvalue()


def test_dry_run_accepts_a_target_a_phase_creates():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Stand it up", PROJECT,
                            body="Creates: newcomp\n")
            + "\n" + phase_section("2", "Use it", "newcomp")
            + "\n" + phase_section("3", "Its own target", "othercomp",
                                   body="Creates: othercomp\n"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                raise AssertionError(
                    f"declared components must pass, exited {e.code}"
                ) from None
        text = out.getvalue()
        assert "target=newcomp [project]  (created by P1)" in text
        assert "target=othercomp [project]  (created by P3)" in text
        assert "INVALID" not in text


def dry_run_of(tmp, *sections, mine=(PROJECT,), **siblings):
    """(exit code, stdout, stderr) of a dry run over `sections` in tmp/repo,
    whose components are `mine`, beside a sibling per keyword, whose
    components are its value (None: it has no manifest)."""
    for name, components in siblings.items():
        make_sibling(tmp, name=name, manifest=components is not None)
    slice_dir, _ = make_slice(tmp, repo=False)
    (slice_dir / "plan.md").write_text(creating_plan(*sections))
    root = dry_run_repo(tmp)
    (root / ".git").mkdir()
    lists = {name: c for name, c in siblings.items() if c is not None}
    with patched(kc_environment, load_project_dirs=kc_lists(repo=mine, **lists)):
        return dry_run_from(RunLoop(slice_dir, resume=False), root)


def test_dry_run_refuses_a_created_target_another_repo_already_has():
    """3DHouse slice 001 (AIWF-332): P1 generates the app and its `root`,
    and the deploy repo beside it already had a `root`. All three phases on
    `root` resolved there, and the dry run exited 0."""
    def plan(target):
        return [phase_section("1", "Generate the app", target,
                              body="Creates: root\n"),
                phase_section("2", "Render the template", target),
                phase_section("3", "Chart", "../Deploy"),
                phase_section("5", "Serve it", target)]

    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = dry_run_of(tmp, *plan("root"), Deploy=["root"])
        repo, deploy = Path(tmp) / "repo", Path(tmp) / "Deploy"
        assert code == 2
        assert out.count("target=INVALID") == 3
        assert f"target=root [project]  root={deploy}" not in out
        assert f"target=../Deploy [sibling]  root={deploy}" in out
        assert (f"phase P1: Target `root` is already a component of {deploy}, "
                f"and it declares `Creates: root` in {repo}.") in err
        for pid in ("P2", "P5"):
            assert (f"phase {pid}: Target `root` is already a component of "
                    f"{deploy}, and phase P1 declares `Creates: root` in "
                    f"{repo}.") in err
        assert err.count("`Target: ../repo` or `Target: ../Deploy`.") == 3
    # the way out the message gives
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = dry_run_of(tmp, *plan("../repo"), Deploy=["root"])
        assert code == 0, err
        assert out.count(f"root={Path(tmp) / 'repo'}  gate: kc project test"
                         ) == 3


def test_dry_run_holds_a_created_target_against_the_repo_creating_it():
    """What passes and what does not, by the repo the declaring phase
    creates the component in (AIWF-332)."""
    def verdict(*sections, **repos):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = dry_run_of(tmp, *sections, **repos)
            return code, (out + err).replace(f"{tmp}/", "")

    def stand_up(name, target="../New", pid="1", **kwargs):
        return phase_section(pid, "Stand it up", target,
                             body=f"Creates: {name}\n", **kwargs)

    def use(name, pid="2"):
        return phase_section(pid, "Use it", name)

    # a sibling's first manifest declares its `root`; `Target: root` is this
    # repo's own all the same (plan-template.md)
    code, said = verdict(stand_up("root"), use("root"),
                         mine=[PROJECT, "root"], New=None, Deploy=["root"])
    assert code == 0, said
    assert "target=root [project]  root=repo" in said
    # created in a sibling and registered there since: the same repo
    for done in (True, False):
        code, said = verdict(stand_up("lib", done=done), use("lib"),
                             New=["root", "lib"])
        assert code == 0, said
        assert "target=lib [project]  root=New" in said
    # created in a sibling while another has it
    code, said = verdict(stand_up("lib"), use("lib"), New=["root"],
                         Other=["lib"])
    assert code == 2
    assert ("phase P2: Target `lib` is already a component of Other, and "
            "phase P1 declares `Creates: lib` in New.") in said
    # created in a sibling while this repo has it: P2 may mean either, and
    # a phase before the creating one means this repo's
    code, said = verdict(use("lib", pid="0"), stand_up("lib"), use("lib"),
                         mine=["lib"], New=None)
    assert code == 2
    assert "target=lib [project]  root=repo" in said
    assert "phase P0:" not in said
    assert ("phase P2: Target `lib` is already a component of repo, and "
            "phase P1 declares `Creates: lib` in New.") in said
    # several siblings have it: one more must not make a refused plan pass
    code, said = verdict(stand_up("root", target="root"), New=["root"],
                         Other=["root"])
    assert code == 2
    assert ("phase P1: Target `root` is already a component of New and "
            "Other, and it declares `Creates: root` in repo.") in said
    assert "`Target: ../repo` or `Target: ../New` or `Target: ../Other`" \
        in said
    # the declaring phase comes later: the name means the sibling's until
    # then, and this repo's from then on
    code, said = verdict(use("root", pid="1"),
                         stand_up("root", target=PROJECT, pid="2"),
                         New=["root"])
    assert code == 2
    assert "phase P1:" in said and "phase P2 declares" in said
    # two phases create one, here and in a sibling: the name will be this
    # repo's, which shadows the sibling's
    code, said = verdict(stand_up("root", target="../repo"),
                         stand_up("root", pid="2"), use("root", pid="3"),
                         New=None, Deploy=["root"])
    assert code == 2
    assert ("phase P3: Target `root` is already a component of Deploy, and "
            "phase P1 declares `Creates: root` in repo.") in said
    # declared through a component an earlier phase creates
    code, said = verdict(stand_up("lib"),
                         stand_up("tools", target="lib", pid="2"),
                         use("tools", pid="3"), New=["root"],
                         Other=["tools"])
    assert code == 2
    assert ("phase P3: Target `tools` is already a component of Other, and "
            "phase P2 declares `Creates: tools` in New.") in said


def test_dry_run_accepts_every_component_a_phase_creates():
    """A monorepo's generation adds `root`, `backend` and `frontend`, and a
    later phase targets the one it works on (AIWF-332)."""
    for body in ("Creates: root\nCreates: backend\nCreates: frontend\n",
                 "Creates: root, backend, frontend\n"):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = dry_run_of(
                tmp, phase_section("1", "Generate the app", "root", body=body),
                phase_section("2", "The API", "backend"),
                phase_section("3", "The page", "frontend"))
        assert code == 0, err
        for name in ("root", "backend", "frontend"):
            assert f"target={name} [project]  (created by P1)" in out


def test_dry_run_flags_a_component_a_done_phase_never_created():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Stood it up", PROJECT, done=True,
                            body="Creates: newcomp\n")
            + "\n" + phase_section("2", "Use it", "newcomp"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("a false `Creates:` claim must exit 2")
        assert "target=INVALID" in out.getvalue()
        assert "declared `Creates:` by phase P1" in err.getvalue()


def test_a_dry_run_gates_a_manifest_less_repo_from_the_phase_that_adds_one():
    """`Creates:` on a phase of a repo with no manifest is the phase writing
    it, and the gate is read at gate time: that phase and every later one in
    the repo print the gate they will run. A DONE claimer, or one after the
    phase, gates nothing (AIWF-77)."""
    with tempfile.TemporaryDirectory() as tmp:
        make_sibling(tmp, manifest=False)
        make_sibling(tmp, name="Bare", manifest=False)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Stood up", "../Bare", done=True,
                            body="Creates: root\n")
            + "\n" + phase_section("2", "Bootstrap", "../Sibling",
                                   body="Creates: root\n")
            + "\n" + phase_section("3", "Build on it", "../Sibling")
            + "\n" + phase_section("4", "Before its claim", "../Bare")
            + "\n" + phase_section("5", "Late claim", "../Bare",
                                   body="Creates: root\n"))
        code, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                      dry_run_repo(tmp))
    assert code == 0, err
    gates = [ln.split("gate: ", 1)[1] for ln in out.splitlines()
             if "gate: " in ln]
    assert gates == [
        "kc project test (gated once P2 adds the manifest)",
        "kc project test (gated once P2 adds the manifest)",
        "(no deterministic gate)",
        "kc project test (gated once P5 adds the manifest)",
    ]


# /dev:plan-slice leaves its session in the spec repo, and a dry run from
# there asked kc about a repo with no manifest: a warning, then every
# component Target of a valid plan reported as a plan problem (AIWF-9).

def code_repo(tmp, name="code", spec_repo="../specs"):
    """A code repo beside make_slice's spec tree — a checkout with a kc
    manifest whose `.aiworkflowrc` names `spec_repo`."""
    root = Path(tmp) / name
    (root / ".git").mkdir(parents=True)
    (root / ".kubecoder").mkdir()
    (root / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
    (root / ".aiworkflowrc").write_text(
        rc().replace('"../specs"', f'"{spec_repo}"'))
    return root


def test_a_dry_run_from_the_spec_repo_resolves_in_its_code_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False)
        code = code_repo(tmp)
        code_repo(tmp, name="elsewhere", spec_repo="../otherspecs")
        unconfigured = code_repo(tmp, name="unconfigured")
        (unconfigured / ".aiworkflowrc").write_text("not = [toml\n")
        loop = RunLoop(slice_dir, resume=False)
        rc_, out, err = dry_run_from(loop, Path(tmp) / "specs")
        assert rc_ == 0, err
        assert f"targets resolve in {code}:" in out
        assert f"target={PROJECT} [project]  root={code}" in out
        assert loop.repo_root == code


def test_a_dry_run_that_finds_no_code_repo_stops_with_the_one_instruction():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False, phases=[
            ("1", "First"), ("2", "Second", "other")])
        code_repo(tmp, name="elsewhere", spec_repo="../otherspecs")
        rc_, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                     Path(tmp) / "specs")
        assert rc_ == 2
        assert "run from the code repo that holds .kubecoder/project.yaml" \
            in err
        assert "no code repo beside" in err
        assert "INVALID" not in out and "plan problems" not in err


def test_a_dry_run_whose_spec_repo_serves_two_code_repos_names_both():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False)
        one, two = code_repo(tmp, name="one"), code_repo(tmp, name="two")
        rc_, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                     Path(tmp) / "specs")
        assert rc_ == 2
        assert "run from the code repo that holds .kubecoder/project.yaml" \
            in err
        assert str(one) in err and str(two) in err
        assert "INVALID" not in out


def test_dry_run_prints_the_push_order_and_refuses_one_that_leaves_a_repo_out():
    """The plan loop holds its writer's plan to the dry run."""
    for order, code, out, err in (
            ("- ../Deploy — its key first\n- app", 0,
             ("push 1  root=", "push 2  root="), ""),
            ("- by hand — the first deploy", 0,
             ("by the acceptance session: the first deploy",), ""),
            ("- app", 2, ("push 1  root=",),
             "the push order leaves out"),
            ("- ../Deploy soon", 2, (), "is no row of the push order")):
        with tempfile.TemporaryDirectory() as tmp:
            make_sibling(tmp, name="Deploy")
            root = dry_run_repo(tmp)
            (root / ".git").mkdir()
            (root / ".aiworkflowrc").write_text(rc())
            slice_dir, _ = make_slice(tmp, repo=False)
            sh(Path(tmp) / "specs", "init", "-q")
            (slice_dir / "plan.md").write_text(
                f"# plan\n\n## Push order\n\n{order}\n\n"
                + phase_section("1", "Here") + "\n"
                + phase_section("2", "There", "../Deploy"))
            got, said, wrong = dry_run_from(
                RunLoop(slice_dir, resume=False), root)
            assert got == code, (order, said, wrong)
            assert all(line in said for line in out) and err in wrong, wrong


def test_dry_run_names_a_repo_whose_push_no_check_reads():
    """Told, and no plan problem: what is checked is the project's to name."""
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        for unread in ({root: "`[delivery]` has no entry for it"}, {}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), patched(
                    run_loop.delivery, unread=lambda *a, u=unread: u):
                run_loop.cmd_dry_run(loop)
            assert (f"  unchecked  root={root}  `[delivery]` has no entry for "
                    "it: its push goes out with no check read"
                    in out.getvalue()) is bool(unread)


# -- a question's document and its renders ------------------------------------

def test_a_writers_question_is_rendered_as_the_document_to_register():
    """Decision 4: a question verdict's options and recommendation make a
    decision; without them it is a question; options asks.py refuses are
    said in the body, never dropped."""
    for verdict, block in (
            ({"outcome": "question", "summary": "Which auth scheme?",
              "options": ["OIDC", {"label": "Basic", "line": "one header"}],
              "recommend": "OIDC"},
             "```decision id=D1\noptions:\n  - OIDC\n  - Basic: one header\n"
             "recommend: OIDC\n```"),
            ({"outcome": "question", "summary": "Which auth scheme?"},
             "```question id=Q1\n```"),
            ({"outcome": "question", "summary": "Which auth scheme?",
              "options": ["OIDC", "OIDC"]},
             "```question id=Q1\n```")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict)], repo_root=repo)
            assert run_to_exit(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            document = Path(bail["document"])
            assert document == slice_dir / "asks" / "1-run-question.md"
            assert load_state(slice_dir)["bailouts"][-1]["document"] == str(document)
            doc = document.read_text()
            assert "## The code-writer's question in P1\n\nWhich auth scheme?" in doc
            assert block in doc, doc
            assert ("The run of slice 074 stopped in P1 on a writer's question "
                    "only you can answer.") in doc
            if verdict.get("options") == ["OIDC", "OIDC"]:
                assert "The options it gave:\n\n- OIDC\n- OIDC" in doc


def test_a_question_whose_document_cannot_be_written_still_stops():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "question",
                                                      "summary": "which?"})],
                         repo_root=repo)

        def refuse(*a, **kw):
            raise asks_checks.AskError("no")
        with patched(run_questions, render_question_document=refuse):
            assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())["document"] is None
        assert "the question's document was not written: no" in \
            (slice_dir / "log.txt").read_text()


def test_a_writers_question_attaches_its_renders_to_its_document():
    """The renders kept go into bailout.json and the bail's row as
    `attach`, the document's ask names them, `wait` prints a line per file
    after `document:`, and the ones dropped are in the log."""
    verdict = {"outcome": "question", "summary": "Ship the new header?",
               "options": ["Ship it", "Keep the old one"],
               "recommend": "Ship it",
               "renders": ["renders/P1/before.png", "renders/P1/after.webp",
                           "renders/P2/elsewhere.png", "renders/P1/gone.png"]}

    def draw(loop):
        for name in ("P1/before.png", "P1/after.webp", "P2/elsewhere.png"):
            path = loop.slice_dir / "renders" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x89PNG")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", verdict, draw)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        kept = ["renders/P1/before.png", "renders/P1/after.webp"]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == kept
        assert bail["document"] and bail["reason"] == "operator_question"
        assert load_state(slice_dir)["bailouts"][-1]["attach"] == kept
        doc = Path(bail["document"]).read_text()
        assert ("Ship the new header?\n\nOpen the renders attached to this "
                "document before you answer: `renders/P1/before.png` and "
                "`renders/P1/after.webp`.") in doc
        assert "```decision id=D1\n" in doc
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] a render the question lists is not attached — "
                "renders/P2/elsewhere.png: not inside renders/P1/") in log
        assert ("[P1] a render the question lists is not attached — "
                "renders/P1/gone.png: no such file") in log
        assert ("[P1] the question attaches 2 render(s): "
                "renders/P1/before.png, renders/P1/after.webp") in log
        assert detached_run._ended_lines(4, slice_dir) == [
            "ended: exit 4", "reason: operator_question (P1)",
            f"document: {bail['document']}",
            f"attach: {os.path.abspath(slice_dir / kept[0])}",
            f"attach: {os.path.abspath(slice_dir / kept[1])}",
            f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}"]
    # one render is said in the singular; none leaves the body as it was
    assert run_questions.renders_sentence(["renders/P1/a.png"]) == (
        "Open the render attached to this document before you answer: "
        "`renders/P1/a.png`.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", dict(
            verdict, renders=["renders/P1/gone.png"]))], repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == []
        assert "Open the render" not in Path(bail["document"]).read_text()
        assert not [ln for ln in detached_run._ended_lines(4, slice_dir)
                    if ln.startswith("attach:")]


def test_the_doc_writers_question_attaches_no_renders():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "renders" / "P1").mkdir(parents=True)
        (slice_dir / "renders" / "P1" / "a.png").write_bytes(b"x")
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "question", "summary": "Which page?",
                            "renders": ["renders/P1/a.png"]})],
            repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["phase"] is None and bail["attach"] == []
        assert "Open the render" not in Path(bail["document"]).read_text()


# -- a tool container lost, and the gates beyond the phase gate (AIWF-259) ------
#
# PilotApp slice 066's sweep row read `PilotApp/frontend test → RED
# (reproduced)` when the modern-app tool container had died at its 8Gi limit:
# the loop-tail sweep, the doc gate and the wrap-up gate never asked, and kc
# keeps no termination for a tool container — cexec's lost-connection line at
# the end of the command's output is its one sign. Every gate now reads both,
# and a killed sweep row names the kill and is not re-run.

class RealDocGateLoop(ScriptedLoop):
    """ScriptedLoop running the driver's own gates after the full test run,
    their kc runs scripted by `doc_exec(argv, log_file) → rc` (all green when
    None); each command run is in `doc_exec_calls`."""

    _run_doc_gate = RunLoop._run_doc_gate

    def __init__(self, slice_dir, script, doc_exec=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.doc_exec = doc_exec
        self.doc_exec_calls = []

    def _doc_gate_exec(self, argv, log_file, env=None):
        self.doc_exec_calls.append(" ".join(argv))
        return self.doc_exec(argv, log_file) if self.doc_exec else 0


ALL_DOC_GATE = [f"kc project {verb} --project {PROJECT}"
                for verb in ("lint", "build", "test")]


class LostWrapGateLoop(ScriptedLoop):
    """ScriptedLoop whose red wrap-up gate commands end on cexec's line for
    the modern-app tool container, lost while they ran."""

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._wrap_up_gate_exec(argv, cwd, log_file)
        if rc_:
            log_file.write(LOST_LINE)
        return rc_


def resume_wrap_up(r, slice_dir, repo, *roots, loop=ScriptedLoop, **kw):
    """The resume after a stop inside the wrap-up, on the ref model `r` left:
    the wrap-up's session commits again."""
    r2 = loop(slice_dir, r.script, resume=True, repo_root=repo,
              wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, *roots))], **kw)
    same_repos(r2, r)
    for sha in (W1, SW1):
        r2.fake_git.parents.pop(sha, None)
    return r2


def assert_stopped_in_the_wrap_up(slice_dir):
    """The wrap-up stopped for the operator, neither left out nor decided."""
    bail = json.loads((slice_dir / "bailout.json").read_text())
    assert (bail["reason"], bail["phase"], bail["question"]) \
        == ("service_oom_killed", None, True)
    state = load_state(slice_dir)
    assert state["run_phase"] == "wrap-up" and "doc_phase" not in state
    assert state["wrap_up"]["outcome"] is None, "not left out"
    assert not left_out_event(slice_dir)
    assert ("[wrap-up] stopped for the operator, not left out"
            in (slice_dir / "log.txt").read_text())
    return bail


def assert_stop_entered(slice_dir):
    """The resume entered that stop under the stage it was in."""
    assert "Run paused for an operator question in the wrap-up" \
        in entries_in_full(slice_dir)


def test_a_killed_wrap_up_sibling_gate_bails_and_the_resume_starts_it_over():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = LostWrapGateLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                             wrap_gates=[False])
        assert run_to_exit(r) == 4
        bail = assert_stopped_in_the_wrap_up(slice_dir)
        assert (f"lost mid-run, during `kc project test --project {PROJECT}` "
                f"in {sib} (output in "
                f"{slice_dir / 'wrap_up_gate_r1.log'})") in bail["details"]
        # one run, no second: the same tree meets the same limit; the
        # sibling's tree back on its base, nothing landed
        assert len(r.wrap_gate_calls) == 1 and r.doc_gate_calls == []
        calls = [(str(root), c) for root, c in r.fake_git.calls]
        gated = calls.index((str(sib), ("checkout", WRAP)))
        assert (str(sib), ("checkout", "main")) in calls[gated:]
        assert r.fake_git.refs[str(sib)]["main"] == "s0"
        assert r.fake_git.refs[str(repo)]["main"] == "m0"
        assert ("[wrap-up] modern-app tool container lost mid-run while `kc "
                f"project test --project {PROJECT}` ran in Sibling — the "
                "environment's, not the "
                "commits': the run stops for the operator") \
            in (slice_dir / "log.txt").read_text()

        r2 = resume_wrap_up(r, slice_dir, repo, sib)
        assert run_to_exit(r2) == 0
        assert len(r2.wrap_up_sessions) == 1
        assert "the stage starts again from a clean slate" \
            in (slice_dir / "log.txt").read_text()
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert_stop_entered(slice_dir)
        assert main_of(r2, sib) == [SW1, "s0"]
        assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_killed_wrap_up_doc_gate_bails_and_the_resume_starts_it_over():
    """The gate with its commits, and the run without them: a kill in either
    says nothing of whose red it is."""
    def red_then_lost(argv, log_file):
        tests.append(argv)
        if len(tests) == 3:
            log_file.write(LOST_LINE)
        return 1

    for doc_exec, ran in (
            (lost_on_test, ALL_DOC_GATE),
            # red twice on the branch, then lost on the base
            (lambda argv, log_file: 0 if argv[2] != "test"
             else red_then_lost(argv, log_file),
             [*ALL_DOC_GATE, APP_TEST, APP_TEST])):
        with tempfile.TemporaryDirectory() as tmp:
            tests = []
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            r = RealDocGateLoop(slice_dir, wrap_script(repo), repo_root=repo,
                                wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))],
                                doc_exec=doc_exec)
            assert run_to_exit(r) == 4
            assert_stopped_in_the_wrap_up(slice_dir)
            assert [cmd for cmd in r.doc_exec_calls
                    if cmd not in ALL_DOC_GATE[:2]] == ran[2:]
            # the tree back on the base, and nothing landed
            calls = [c for root, c in r.fake_git.calls
                     if str(root) == str(repo)]
            gated = calls.index(("checkout", WRAP))
            assert ("checkout", "main") in calls[gated:]
            assert main_of(r, repo) == ["m0"]

            r2 = resume_wrap_up(r, slice_dir, repo, loop=RealDocGateLoop)
            assert run_to_exit(r2) == 0
            assert len(r2.wrap_up_sessions) == 1
            # its own gate, then Delivery's
            assert r2.doc_exec_calls == ALL_DOC_GATE * 2
            # its count of gates goes on, so no earlier log is written over
            assert load_state(slice_dir)["wrap_up"]["gate_runs"] \
                == len(ran) // 2 + 1
            assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
            assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_killed_fixes_pass_gate_stops_the_pass_as_it_stops_a_run():
    """The memory is the operator's to give, and leaving the fixes out over it
    would have them made twice: the same command goes on from the gate."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before = sh(w.repo, "rev-parse", "main")

        class Loop(FixesLoop):
            _run_doc_gate = RunLoop._run_doc_gate

            def _doc_gate_exec(self, argv, log_file, *env):
                return lost_on_test(argv, log_file)

        r = Loop(w.slice_dir, [], repo_root=w.repo,
                 wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 4
        assert sh(w.repo, "rev-parse", "origin/main") == before
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "service_oom_killed" and bail["question"]
        document = Path(bail["document"]).read_text()
        assert "Give modern-app more memory" in document
        assert "The fixes pass of slice 074 stopped" in document
        state = load_state(w.slice_dir)
        assert state["fixes"]["entries"]["B1"]["state"] == "pending"
        assert state["run_phase"] == "done"
        r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r2) == 0
        assert not r2.wrap_up_sessions
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"


# -- the exit record, and the driver a run puts on record --------------------

def test_a_second_fresh_run_is_refused_before_the_start_and_off_the_record():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        before = (slice_dir / "state.json").read_text()
        again = ScriptedLoop(slice_dir, [], repo_root=repo)
        started = []
        again.on_start = lambda: started.append(True)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(again) == 2
        assert "Pass --resume" in err.getvalue()
        assert not started
        # the refusal is not this state's run: its exit record stands
        assert (slice_dir / "state.json").read_text() == before


def test_the_start_point_is_reached_once_before_the_first_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []

        def check(loop):
            seen.append("dispatched")

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], check),
                                     V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.on_start = lambda: seen.append("started")
        assert run_to_exit(r) == 0
        assert seen == ["started", "dispatched"]


def test_a_resume_clears_the_exit_record_before_anything_else():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        assert exit_record(slice_dir)["code"] == 3
        on_disk = []

        def look(loop):
            on_disk.append(load_state(slice_dir).get("exit"))

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.on_start = lambda: look(r)
        r.script = [(*V["exec_done"], look), V["review_signoff"], *TAIL]
        assert run_to_exit(r) == 0
        assert on_disk == [None, None]
        assert exit_record(slice_dir)["code"] == 0
        assert "killed from outside" not in (slice_dir / "log.txt").read_text()


def test_a_resume_logs_a_driver_killed_from_outside():
    """A clean release truncates the holder note, so a note on a free lock
    with no exit record is a driver that died holding the lock."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        assert (slice_dir / "run.lock").read_text() == ""
        state = load_state(slice_dir)
        del state["exit"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        (slice_dir / "run.lock").write_text(
            "host: pod\npid: 4242\nstarted: 2026-10-01T03:00:00+00:00\n")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert ("the previous driver (pid 4242, started "
                "2026-10-01T03:00:00+00:00) left no exit record: killed "
                "from outside") in log
        # the note is this driver's now, and released clean
        assert (slice_dir / "run.lock").read_text() == ""


def test_the_run_records_its_driver_and_a_resume_replaces_it():
    """state.json says where the run is: the driver run.lock's note names,
    on disk before the start is reported — and a resume's, once a resume
    holds the lock, wherever the run was before."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []
        first = ScriptedLoop(
            slice_dir, [("code-writer", {"outcome": "blocked",
                                         "summary": "x"})], repo_root=repo)
        first.on_start = lambda: seen.append(load_state(slice_dir)["driver"])
        with environment_id("env-a"), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(first) == 3
        driver = load_state(slice_dir)["driver"]
        assert seen == [driver]
        assert driver == {"environment": "env-a",
                          "host": loop_locks.socket.gethostname(),
                          "pid": os.getpid(), "started": driver["started"]}

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.on_start = lambda: seen.append(load_state(slice_dir)["driver"])
        with environment_id("env-b"):
            assert run_to_exit(r) == 0
        resumed = load_state(slice_dir)["driver"]
        assert resumed["environment"] == "env-b"
        assert resumed["started"] != driver["started"]
        assert seen[1] == resumed


def test_wait_answers_0_with_the_halt_and_where_it_stopped():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"run_phase": "phases", "exit": {"code": 7, "ts": "t"},
                        "halts": [{"at": "before P1", "run_phase": "phases",
                                   "ts": "t"},
                                  {"at": "before P3", "run_phase": "phases",
                                   "ts": "t"}]})
        code, out, _ = wait(slice_dir)
        assert code == 0
        assert out.splitlines() == ["ended: exit 7", "halted: before P3"]


def test_detach_with_a_dry_run_is_a_usage_error():
    with tempfile.TemporaryDirectory() as tmp:
        code, _, err = call(run_loop.cmd_run, slice_dir=tmp, resume=False,
                            verbose=False, dry_run=True, detach=True)
        assert code == 2 and "--detach" in err


# -- the spec repo's push (AIWF-159) -------------------------------------------
#
# Both loops push the spec repo after each commit of theirs and after each
# session they dispatched returns, and a push they could not make is the state
# file's `spec_unpushed`. The push itself is test_spec_repo_push.py's.

def test_the_run_loop_pushes_the_spec_repos_recorded_base_off_it_too():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs, origin = spec_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.spec_push = True
        r.state = {"bases": {str(r.spec_root): "main"}}
        diverge(tmp, origin)
        spec_note(specs)
        hand_tip = on_a_hand_branch(specs)
        r._push_spec()   # refused on main: recorded
        assert r.state["spec_unpushed"]["error"].startswith(
            "git push refused: ")
        sh(specs, "checkout", "-q", "main")
        sh(specs, "pull", "-q", "--rebase", "origin", "main")
        base_tip = sh(specs, "rev-parse", "main")
        sh(specs, "checkout", "-q", "hand")
        r._push_spec()
        assert origin_main(origin) == base_tip
        assert not in_origin(origin, hand_tip)
        assert "spec_unpushed" not in load_state(slice_dir)
        assert spec_push_lines(slice_dir)[-1] == (
            f"[spec-push] pushed {base_tip[:12]} — spec_unpushed cleared")


def spec_slice(tmp, config=None):
    """make_slice's tree over real git: the specs a clone of a bare origin,
    everything committed and pushed; (slice_dir, repo, specs, origin)."""
    slice_dir, repo = make_slice(tmp, config=config)
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    _, origin = spec_with_origin(tmp, spec=specs)
    return slice_dir, repo, specs, origin


def spec_push_lines(slice_dir):
    return [line.split("] ", 1)[1] for line in
            (slice_dir / "log.txt").read_text().splitlines()
            if "[spec-push]" in line]


def test_the_run_loop_records_a_push_it_could_not_make_and_clears_it():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        slice_dir, repo, specs, origin = spec_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.spec_push = True
        # a push that lands with nothing recorded before it is no news
        tip = spec_note(specs)
        r._push_spec()
        assert origin_main(origin) == tip
        assert "spec_unpushed" not in r.state
        assert not (slice_dir / "log.txt").exists() \
            or not spec_push_lines(slice_dir)
        # refused: recorded, on disk, and logged once
        diverge(tmp, origin)
        tip = spec_note(specs, "second.md")
        r._push_spec()
        record = r.state["spec_unpushed"]
        assert set(record) == SPEC_KEYS and record["tip"] == tip
        assert load_state(slice_dir)["spec_unpushed"] == record
        refused = ("git push refused: ! [rejected] main -> main (fetch "
                   "first)")
        assert spec_push_lines(slice_dir) == [
            f"[spec-push] not pushed: {refused} — tip {tip[:12]}, 1 ahead, "
            "environment env-a"]
        # refused again for the same reason: the record moves on, its
        # `since` stands, and the log says nothing new
        since = record["since"]
        tip = spec_note(specs, "third.md")
        r._push_spec()
        record = load_state(slice_dir)["spec_unpushed"]
        assert (record["tip"], record["ahead"], record["since"]) == (
            tip, 2, since)
        assert len(spec_push_lines(slice_dir)) == 1
        # origin taken in by hand: the next push lands and clears it
        sh(specs, "pull", "-q", "--rebase", "origin", "main")
        head = sh(specs, "rev-parse", "HEAD")
        r._push_spec()
        assert origin_main(origin) == head
        assert "spec_unpushed" not in load_state(slice_dir)
        assert spec_push_lines(slice_dir)[-1] == (
            f"[spec-push] pushed {head[:12]} — spec_unpushed cleared")


def test_without_the_grant_or_with_push_off_the_run_loop_pushes_nothing():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id(None):
        slice_dir, repo, specs, origin = spec_slice(tmp)
        before = origin_main(origin)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r.spec_push is False   # the default: no grant
        tip = spec_note(specs)
        r._push_spec()
        assert r.state["spec_unpushed"]["error"] == (
            "push not granted: the loop was launched without --spec-push")
        # push.enabled read afresh: switched off mid-run, it is the reason
        (repo / ".aiworkflowrc").write_text(rc(push=False))
        r.spec_push = True
        r._push_spec()
        disabled = (f"push is disabled: push.enabled = false in "
                    f"{repo}/.aiworkflowrc")
        assert r.state["spec_unpushed"]["error"] == disabled
        assert origin_main(origin) == before
        assert spec_push_lines(slice_dir) == [
            "[spec-push] not pushed: push not granted: the loop was launched "
            f"without --spec-push — tip {tip[:12]}, 1 ahead, environment "
            "(unset)",
            f"[spec-push] not pushed: {disabled} — tip {tip[:12]}, 1 ahead, "
            "environment (unset)"]
        # a dry run's loop pushes nothing at all
        r.dry_run = True

        def boom(*a, **kw):
            raise AssertionError("a dry run pushed")

        with patched(spec_repo_push, push_spec=boom):
            r._push_spec()


def spec_commit_messages(loop):
    return [c[c.index("-m") + 1] for c in loop.fake_git.specs_ops()
            if len(c) > 2 and c[2] == "commit"]


def test_the_run_loop_pushes_after_its_own_spec_commits():
    """After the report's creation, the stamp, and every report commit —
    each push sees the commit it follows as the spec repo's last."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.spec_push = True
        after = []
        r._push_spec = lambda: after.append(
            (spec_commit_messages(r) or [None])[-1])
        assert run_to_exit(r) == 0
        assert "slice 074: close-out report" in after
        assert "slice 074: stamp P1 done" in after
        assert set(spec_commit_messages(r)) <= set(after)
        # the grant is the launch's alone: never in state.json
        assert "spec_push" not in load_state(slice_dir)


def test_the_run_loop_pushes_after_every_session_and_one_that_bails():
    roles = ["code-writer", "code-reviewer", "doc-writer", "test-agent"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        events = []
        r._push_spec = lambda: events.append("push")
        ruled = r._rule_on_round

        def rule(role, *args, **kw):
            answer = ruled(role, *args, **kw)
            events.append(role)
            return answer

        r._rule_on_round = rule
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert [e for e in events if e != "push"] == roles
        # each round's ruling is followed at once by the push
        for i, event in enumerate(events):
            if event != "push":
                assert events[i + 1] == "push", events
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [("code-writer", TIMED_OUT)],
                         repo_root=repo)
        seen = []
        r._push_spec = lambda: seen.append(
            (len(r.sessions), len(r.state.get("bailouts") or [])))
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert load_state(slice_dir)["bailouts"][-1]["reason"] == "timeout"
        # pushed as the round bailed: its session ran, its stop not yet
        # recorded
        assert (1, 0) in seen, seen


def test_a_nudge_and_the_wrap_up_dispatch_push_the_spec_repo_after():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        order = []
        r._push_spec = lambda: order.append("push")

        def session(**kw):
            order.append("session")
            result = kc_session.SessionResult()
            result.result_text = "committed"
            return 0, result

        with patched(kc_session, run_kc_session=session):
            assert r._nudge("commit it", repo, "sess-1", "[t]",
                            "code-writer") is False
        assert order == ["session", "push"]
        order.clear()
        r._dispatch_wrap_up_session = lambda *a: order.append("wrap-up")
        r._dispatch_wrap_up("prompt", slice_dir / "wrap_up_result.json", {})
        assert order == ["wrap-up", "push"]


def test_the_spec_push_grant_rides_the_detached_driver():
    """`run --spec-push --detach`: the detached driver is a fork of the
    launching process, so the loop it runs is the one the flag built."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp)
        seen, parsed = [], []

        def detach(body, log_path):
            body(lambda: None)   # the grandchild's body, run here
            return 4242, 0, ""

        with patched(detached_run, detach=detach), \
                patched(RunLoop, run=lambda loop: seen.append(loop.spec_push)), \
                contextlib.redirect_stdout(io.StringIO()):
            for flag in (True, False):
                run_loop.cmd_run(type("Args", (), {
                    "slice_dir": str(slice_dir), "resume": flag,
                    "verbose": False, "dry_run": False, "detach": True,
                    "step": None, "spec_push": flag})())
        assert seen == [True, False]
        argv = ["run_loop.py", "run", str(slice_dir), "--resume", "--detach",
                "--spec-push"]
        with patched(run_loop, cmd_run=lambda args: parsed.append(args)), \
                patched(sys, argv=argv):
            run_loop.main()
        assert parsed[0].spec_push is True and parsed[0].detach is True


def test_the_spec_repo_s_diverged_base_is_left_for_the_run_to_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r._take_origin("1", r.spec_root, "main", "tip", "1",
                              "2") is None
        assert ("not moved: the run never rebases or merges the spec repo — "
                "it pushes it after each commit, and a push it could not "
                "make is state.json's spec_unpushed") in \
            (slice_dir / "log.txt").read_text()


# -- the fixes pass (AIWF-171) ---------------------------------------------------
#
# `run_loop.py fixes`, after the close-out is answered: the wrap-up's second
# dispatch over what the continuation marked `fix now`, on branches of its own,
# gated once over the stack, landed and pushed, and recorded by the driver —
# and the landing of a left-out wrap-up's branches (AIWF-176). Over real git
# with real origins, since what it records is a commit as the upstream holds
# it, which `rule --commit` checks for real; the session and the gates stay
# scripted.

def test_the_fixes_pass_with_nothing_ruled_fix_now_ends_at_once():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: close_out_store.append_entry(
            w.slice_dir, "event", "resumed", "b", consequence="none"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions and not r.delivery_gate_calls
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert (fx["stage"], fx["outcome"], fx["entries"]) == ("done", "nothing", {})
        assert state["exit"]["code"] == 0 and state["exit"]["pass"] == "fixes"
        assert state["driver"]["pass"] == "fixes"
        assert not sh(w.repo, "branch", "--list", FIXES)
        assert [s["code"] for s in state["progress"]] == ["wrap-up"]
        # the completed slice's lock goes with the pass
        assert not (w.slice_dir / "run.lock").exists()
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (
            0, ["ended: exit 0", "fixes: nothing was ruled fix now"])


def test_the_fixes_pass_is_refused_beside_a_live_pass_whose_lock_was_put_back():
    """The fixes pass refuses as the run does, before it reads or writes
    anything, and a completed slice's lock goes with the refusal as it goes
    with the pass."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        lock = w.slice_dir / "run.lock"
        with live_process(lock) as child:
            state = load_state(w.slice_dir)
            del state["exit"]
            state["driver"] = driver_record(child.pid, **{"pass": "fixes"})
            (w.slice_dir / "state.json").write_text(json.dumps(state))
            before = (w.slice_dir / "state.json").read_bytes()
            put_back = w.slice_dir / ".run.lock.tmp"
            put_back.write_text("")
            os.replace(put_back, lock)
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert fixes_to_exit(r) == 2
            text = err.getvalue()
            assert text.startswith(
                "Error: state.json records a driver that is still running "
                f"this slice, though {lock} is free:\n")
            assert f"pid {child.pid} on this host (" in text
            assert text.endswith(f"or stop it with `kill -INT {child.pid}`, "
                                 "before the fixes pass.\n")
            assert (w.slice_dir / "state.json").read_bytes() == before
            assert not r.wrap_up_sessions
            assert not sh(w.repo, "branch", "--list", FIXES)
            assert not lock.exists()


def test_the_fixes_pass_refuses_a_run_not_over_and_a_halt():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        state = load_state(w.slice_dir)
        state["run_phase"] = "docs"
        (w.slice_dir / "state.json").write_text(json.dumps(state))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 2
        assert "fixes" not in load_state(w.slice_dir)
        assert load_state(w.slice_dir)["exit"] == state["exit"], "nothing recorded"
        state["run_phase"] = "done"
        (w.slice_dir / "state.json").write_text(json.dumps(state))
        halt = Path(tmp) / "halt"
        halt.write_text("")
        with patched(loop_halts, HALT_FILE=halt):
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
            assert fixes_to_exit(r) == loop_halts.EXIT_HALTED
        assert "fixes" not in load_state(w.slice_dir)
        assert not r.wrap_up_sessions


def test_two_fixes_gated_green_are_landed_pushed_and_ruled_with_upstream_hashes():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong",
                      change="the page reads 'ready' — 'say ready', the operator")
            ruled_fix(w.slice_dir, "the chart pins the old tag", repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   fix_in(w.sib, "B2",
                                                          "chart.yaml")))])
        r.spec_push = True
        assert fixes_to_exit(r) == 0
        # the dispatch: the fixes pass's opening, what was ruled, the repos
        # with their branch and gate, and its own verdict file
        [session] = r.wrap_up_sessions
        assert session["agent"] == "wrap-up"
        prompt = session["prompt"]
        flat = " ".join(prompt.split())
        assert flat.startswith(
            "Slice 074_test_slice is built and its close-out answered. This is "
            "the fixes pass, the wrap-up's second dispatch")
        assert ("  2 entries are ruled fix now\n"
                "  B1 · fix now — the ruled change: the page reads 'ready' — "
                "'say ready', the operator\n") in prompt
        assert ("  B2 · fix now — as the proposal the ruling agreed to says: "
                "fix now: the chart pins the old tag\n") in prompt
        for root in (w.repo, w.sib):
            assert (f"  - {root} — branch {FIXES} — check: the targeted tests "
                    "of what you changed, in one process") in prompt
        assert "Strike nothing, and never push" in flat
        assert (f"Write your verdict to {w.slice_dir / 'fixes_result.json'}: "
                "`fixed`") in flat
        # asked for, or every fix in a tree that sessions share is a card
        assert ('`commits`, every commit you made, in any repo, oldest first, '
                'each as {"repo": "<its path>", "sha": "<its full sha>"}') in flat
        assert '"commits": [{"repo": ' in (
            kc_session.AGENTS_DIR / "wrap-up.md").read_text()
        assert "worklist <close-out.md> [--fixes]" in prompt
        # landed: each base fast-forwarded to its fix and pushed
        for root, eid in ((w.repo, "B1"), (w.sib, "B2")):
            assert sh(root, "log", "-1", "--format=%s", "main") \
                == f"{eid}: the ruled change"
            assert sh(root, "rev-parse", "main") == sh(root, "rev-parse",
                                                      "origin/main")
            assert not sh(root, "branch", "--list", FIXES)
            assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        b1_sha = sh(w.repo, "rev-parse", "main")
        b2_sha = sh(w.sib, "rev-parse", "main")
        # recorded by the driver: ruled done with the commit the upstream holds
        b1, b2 = entry_in(w.slice_dir, "B1"), entry_in(w.slice_dir, "B2")
        assert b1["strike"]["commit"] == b1_sha
        assert b2["strike"]["commit"] == b2_sha
        assert b1["ruling"]["did"] == (
            f"fixed in the fixes pass: `{b1_sha[:12]}` in repo — the fixes "
            "pass's gate green over it (delivery_gate_r6.log), pushed, with no "
            "command that follows what it starts")
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert (fx["stage"], fx["outcome"], fx["reason"]) == ("done", "landed", None)
        assert fx["entries"]["B1"]["state"] == "landed"
        assert fx["entries"]["B1"]["commit"] == b1_sha
        assert fx["entries"]["B1"]["repo"] == str(w.repo)
        assert fx["repos"][str(w.repo)]["landed"] == b1_sha
        assert fx["repos"][str(w.sib)]["pushed"] is True
        assert fx["session"] == "sess-wrap-1"
        # gated before each push, and once more behind the last
        assert r.delivery_gate_calls == [("Sibling", True), ("repo", True)] * 3
        assert len(rows_of(w.slice_dir, "delivery-gate")) \
            == len(r.delivery_gate_calls), "one row a gate"
        [rnd] = state["delivery"]["rounds"]
        assert (rnd["pass"], rnd["outcome"]) == ("fixes", "delivered")
        # Pilot's tile: the close-out continuation's step, done, saying what
        # came of it, with its session and its time; the run's list is the
        # run's, as the run left it (D2)
        assert state["progress"] == [
            {"code": "wrap-up", "label": "Wrap-up", "state": "done"}]
        [fixes] = state["close_out_progress"]
        assert {k: fixes[k] for k in ("code", "label", "state", "kind",
                                      "conversations")} == {
            "code": "fixes", "label": "Fixes · 2 landed", "state": "done",
            "kind": "fixes", "conversations": ["sess-wrap-1"]}
        assert isinstance(fixes["duration"], int)
        assert state["exit"]["pass"] == "fixes"
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 0", f"landed: B1 {b1_sha}", f"landed: B2 {b2_sha}"])
        # the store's commits went out with --spec-push
        assert sh(w.specs, "rev-parse", "main") == sh(w.specs, "rev-parse",
                                                     "origin/main")
        assert "slice 074: close-out report after the fixes pass" in sh(
            w.specs, "log", "--format=%s", "main")


def test_a_fix_the_wrap_up_takes_back_is_carded_and_the_other_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the status line is stale")

        w = fixes_world(tmp, plant=plant)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   takes_back("B2")))])
        assert fixes_to_exit(r) == 0
        b1_sha = sh(w.repo, "rev-parse", "origin/main")
        assert sh(w.repo, "log", "-1", "--format=%s", b1_sha) \
            == "B1: the ruled change"
        assert entry_in(w.slice_dir, "B1")["strike"]["commit"] == b1_sha
        # the one it took back: its card request stands, its ruling uncarried
        b2 = entry_in(w.slice_dir, "B2")
        assert b2["wrap_up"]["outcome"] == "card" and b2["wrap_up"]["by"] == "wrap-up"
        assert b2["restated"]["headline"] == "B2 needs a design"
        assert not b2["strike"] and not b2["ruling"].get("did")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["outcome"] == "partial"
        assert fx["entries"]["B2"] == {
            "state": "carded", "landing": False, "commit": None, "repo": None,
            "card": "wrap-up", "written": True,
            "reason": "the wrap-up took the fix back: Tried the ruled change; "
                      "test_page went red on it."}
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == [
            "ended: exit 0", f"landed: B1 {b1_sha}",
            "carded: B2 — the wrap-up took the fix back: Tried the ruled "
            "change; test_page went red on it."]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            detached_run.cmd_status(types.SimpleNamespace(slice_dir=str(w.slice_dir)))
        out = printed.getvalue()
        assert "  fixes pass: stage done, partial" in out.splitlines()
        assert f"    landed: B1 {b1_sha}" in out.splitlines()


def test_a_gate_red_twice_lands_nothing_and_every_entry_gets_the_drivers_card():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the status line is stale")

        w = fixes_world(tmp, plant=plant)
        before = sh(w.repo, "rev-parse", "main")
        r = FixesLoop(w.slice_dir, [("test-fixer", {
                          "outcome": "issues", "summary": "the page is wrong"})],
                      repo_root=w.repo, delivery_gates=[False, False],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   fix_in(w.repo, "B2", "b.txt")))])
        assert fixes_to_exit(r) == 0
        assert r.delivery_gate_calls == [("repo", False)] * 2
        # nothing landed, nothing pushed; the branch stays, unmerged
        assert sh(w.repo, "rev-parse", "main") == before
        assert sh(w.repo, "rev-parse", "origin/main") == before
        assert sh(w.repo, "log", "--format=%s", f"main..{FIXES}").splitlines() \
            == ["B2: the ruled change", "B1: the ruled change"]
        assert sh(w.repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        reason = ("the fixes were made, and `kc project test --project app` in "
                  "repo is red with them on two runs (delivery_gate_r2.log) and "
                  "green without them (delivery_gate_r2_without.log). The "
                  "test-fixer's round (r1) answered `issues`: the page is wrong")
        fx = load_state(w.slice_dir)["fixes"]
        assert (fx["outcome"], fx["reason"]) == ("carded", reason)
        for eid, headline in (("B1", "the page reads wrong"),
                              ("B2", "the status line is stale")):
            assert fx["entries"][eid]["state"] == "carded"
            assert fx["entries"][eid]["card"] == "driver"
            entry = entry_in(w.slice_dir, eid)
            assert not entry["strike"] and not entry["ruling"].get("did")
            assert entry["wrap_up"]["outcome"] == "card"
            assert entry["proposal"] == close_out_fixes.FIXES_CARD_PROPOSAL
            assert entry["restated"]["by"] == "the run loop"
            assert entry["restated"]["headline"] == headline
            sha = sh(w.repo, "rev-parse", f"{FIXES}~1" if eid == "B1" else FIXES)
            assert entry["restated"]["body"] == [
                "The fix this entry was ruled for did not land in the fixes "
                f"pass: {reason}. `{sha[:12]}` is on the branch `{FIXES}` in "
                "repo.", "", f"The body of {headline}."]
            card = close_out_document.card_view(w.slice_dir, [eid])
            assert card.startswith(f"{headline}\n\nThe fix this entry was ruled")
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines()[1] == \
            f"carded: B1 — {loop_basics._clip(fx['entries']['B1']['reason'], 240)}"


def test_a_soft_failure_of_the_fixes_pass_lands_nothing():
    if shutil.which("git") is None:
        return
    # the session timed out after it committed
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before = sh(w.repo, "rev-parse", "main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(TIMED_OUT, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls
        assert sh(w.repo, "rev-parse", "origin/main") == before
        assert sh(w.repo, "log", "-1", "--format=%s", FIXES) == "B1: the ruled change"
        fx = load_state(w.slice_dir)["fixes"]
        why = f"the session timed out after {driver_config.TIMEOUTS['wrap-up']}s"
        assert fx["reason"] == why
        assert fx["entries"]["B1"]["reason"] == (
            f"{why}. `{sh(w.repo, 'rev-parse', FIXES)[:12]}` is on the branch "
            f"`{FIXES}` in repo")
        assert entry_in(w.slice_dir, "B1")["wrap_up"]["outcome"] == "card"
    # uncommitted work in a repo it would branch: no dispatch at all
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        (w.repo / "a.txt").write_text("someone's edit\n")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions
        assert (w.repo / "a.txt").read_text() == "someone's edit\n", "left as found"
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["reason"] == "uncommitted changes in repo before its dispatch"
        assert fx["entries"]["B1"]["state"] == "carded"


def test_the_fixes_pass_leaves_a_shared_repo_to_its_sessions():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"),
                        sibling=True)
        with_state(w.slice_dir, shared_repos=[str(w.sib)])

        def another(loop):
            commit_file(w.sib, "other.yaml", "o\n", "another session's")
            (w.sib / "chart.yaml").write_text("another session's, uncommitted\n")

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   another))])
        assert fixes_to_exit(r) == 0
        fx = load_state(w.slice_dir)["fixes"]
        assert (fx["outcome"], fx["reason"]) == ("landed", None)
        assert list(fx["repos"]) == [str(w.repo)]
        assert real_log(w.sib)[0] == "another session's"
        assert (w.sib / "chart.yaml").read_text() \
            == "another session's, uncommitted\n"


def test_what_was_written_over_a_fixes_passs_stop_stays_when_it_starts_over():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            raise KeyboardInterrupt

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (FIXES_DONE, doing(takes_back("B1"), interrupted))])
        assert fixes_to_exit(r) == 130
        assert entry_in(w.slice_dir, "B1")["wrap_up"]["outcome"] == "card"
        close_out_store.append_entry(w.slice_dir, "defect", "entered by hand", "b",
                                     consequence="c", labels=FIX_LABELS)
        found = []
        r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                       wrap_ups=[(FIXES_DONE, doing(
                           lambda loop: found.append(
                               entry_in(w.slice_dir, "B1")),
                           fix_in(w.repo, "B1")))])
        assert fixes_to_exit(r2) == 0
        [b1] = found
        assert not b1.get("restated") and not b1["wrap_up"] and b1["fix_now"]
        assert b1["proposal"] == "fix now: a page"
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"
        assert entry_in(w.slice_dir, "B2")["headline"] == "entered by hand"


def test_what_an_interrupted_fixes_session_entered_as_owed_stays():
    """What it committed where sessions share a tree stands, so what it found
    there that no push may carry has to hold the next one all the same."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            for due in ("push", None):
                close_out_store.append_entry(
                    w.slice_dir, "defect", f"found, due {due}", "b", due=due,
                    by="wrap-up", consequence="c", labels=FIX_LABELS)
            raise KeyboardInterrupt

        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(FixesLoop(
                w.slice_dir, [], repo_root=w.repo,
                wrap_ups=[(FIXES_DONE, interrupted)])) == 130
            assert fixes_to_exit(FixesLoop(
                w.slice_dir, [], repo_root=w.repo,
                wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])) == 4
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "owed_hold"
        assert [e["headline"] for e in json.loads(
            (w.slice_dir / "close-out.json").read_text())["entries"]] == [
            "a page", "found, due push"]


def test_a_fixes_pass_that_starts_over_takes_no_criterion_back():
    """Its session rewords none, so one worded otherwise is the operator's."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: (
            ruled_fix(w.slice_dir, "a page"),
            write_criteria(w.slice_dir, {"description": "The page says 5."})))

        def interrupted(loop):
            raise KeyboardInterrupt

        assert fixes_to_exit(FixesLoop(
            w.slice_dir, [], repo_root=w.repo,
            wrap_ups=[(FIXES_DONE, doing(interrupted))])) == 130
        words(w.slice_dir, "V01", "The operator's words.")
        assert fixes_to_exit(FixesLoop(
            w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
            wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])) == 0
        assert wording(w.slice_dir) == {"V01": "The operator's words."}


def test_a_fixes_pass_is_not_taken_up_over_a_store_that_does_not_read():
    """What was written over the stop would go with its session's writes."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            raise KeyboardInterrupt

        assert fixes_to_exit(FixesLoop(
            w.slice_dir, [], repo_root=w.repo,
            wrap_ups=[(FIXES_DONE, doing(interrupted))])) == 130
        path = w.slice_dir / "close-out.json"
        path.write_text(path.read_text() + ",")
        broken = path.read_text()
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 3
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert f"{path} is not valid JSON: " in bail["details"]
        assert path.read_text() == broken


def test_a_red_the_base_has_too_does_not_leave_the_fixes_out():
    """The suite is as red on the commit the fixes stand on."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      doc_gates=[False, False], delivery_gates=[False, False],
                      base_gates=[False],
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"
        # an entry of its own asks for a card, and the operator hears of it
        [red] = [e for e in json.loads((w.slice_dir / "close-out.json").read_text())["entries"]
                 if "red without the fixes" in e["headline"]]
        assert red["proposal"].startswith("card: ")
        assert f"asks: {red['id']} — {red['headline']}" \
            in wait(w.slice_dir)[1].splitlines()


def test_a_fix_in_a_shared_repo_goes_out_with_the_others():
    """It is committed on the branch checked out there, as every session
    commits there, and the operator had read that it was not made."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "a page")
            ruled_fix(w.slice_dir, "the chart", repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        with_state(w.slice_dir, shared_repos=[str(w.sib)])
        made = []
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (reports(made), doing(fix_in(w.repo, "B1"), lambda loop: made.append(
                (w.sib, commit_file(w.sib, "chart.yaml", "the new tag\n",
                                    "B2: the ruled change")))))])
        assert fixes_to_exit(r) == 0
        b2 = load_state(w.slice_dir)["fixes"]["entries"]["B2"]
        sha = sh(w.sib, "rev-parse", "origin/main")
        assert (b2["state"], b2["commit"], b2["repo"]) == (
            "landed", sha, str(w.sib)), b2["reason"]
        assert ("Sibling", True) in r.delivery_gate_calls
        assert f"  - {w.sib} — main, the branch that is checked out there" \
            in r.wrap_up_sessions[0]["prompt"]


def test_a_shared_repos_fix_that_is_left_out_is_said_to_stand_there():
    """Nothing takes a commit back where other sessions stand on it."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, sibling=True, plant=lambda w: ruled_fix(
            w.slice_dir, "the chart", repo="Sibling"))
        with_state(w.slice_dir, shared_repos=[str(w.sib)])
        for timed_out in (True, False):
            made = []
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                          delivery_gates=[False, False], wrap_ups=[
                (TIMED_OUT if timed_out else reports(made),
                 lambda loop, made=made: made.append((w.sib, commit_file(
                    w.sib, "chart.yaml", f"{loop}\n",
                    "B1: the ruled change"))))])
            assert fixes_to_exit(r) == 0
            sha = sh(w.sib, "rev-parse", "main")
            [b1] = load_state(w.slice_dir)["fixes"]["entries"].values()
            assert b1["state"] == "carded"
            assert (f"`{sha[:12]}` in Sibling, which sessions share, has this "
                    "entry's id in the subject and stays there" if timed_out else
                    f"`{sha[:12]}` stays on main in Sibling, where other work "
                    "stands on it, and goes out with the next push there") \
                in b1["reason"]
            # it is a card by now: another pass makes it on a new mark alone
            close_out_fixes.fix_now_entry(w.slice_dir, "B1", "run-slice",
                                          change="once more")


def test_the_fixes_session_is_told_what_never_to_print():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "a page")
            plan = w.slice_dir / "plan.md"
            plan.write_text(plan.read_text().replace(
                f"Target: {PROJECT}\n",
                f"Target: {PROJECT}\nNever print: keys/x.pem\n", 1))

        w = fixes_world(tmp, plant=plant)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert "redact_secrets.py --root <repo> <range>" in prompt
        assert "`keys/x.pem`" in prompt and ":(exclude)keys/x.pem" in prompt


def test_a_fix_committed_in_the_spec_repo_before_a_stop_is_recorded_as_made():
    """Nothing takes it back there, so the session of the pass that starts over
    is told of it by name. Where that one reports it as its entry's fix it is,
    and where it does not, it may be another slice's: each has a B1."""
    if shutil.which("git") is None:
        return
    for theirs in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            fix_before_a_stop(tmp, theirs)


def fix_before_a_stop(tmp, theirs):
    w = fixes_world(tmp, plant=lambda w: ruled_fix(
        w.slice_dir, "the design record", repo="specs"))

    def interrupted(loop):
        commit_file(w.specs, "design.md", "it syncs on start\n",
                    "B1: the design record syncs on start")
        raise KeyboardInterrupt

    r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                  wrap_ups=[(FIXES_DONE, interrupted)])
    with contextlib.redirect_stderr(io.StringIO()):
        assert fixes_to_exit(r) == 130
    sha = sh(w.specs, "log", "-1", "--format=%H", "--", "design.md")
    r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
        (reports([] if theirs else [(w.specs, sha)]),)])
    assert fixes_to_exit(r2) == 0
    b1 = load_state(w.slice_dir)["fixes"]["entries"]["B1"]
    assert (b1["state"], b1["commit"]) == (
        ("carded", None) if theirs else ("landed", sha)), b1["reason"]
    prompt = r2.wrap_up_sessions[0]["prompt"]
    assert f"  - `{sha[:12]}` in {w.specs}: B1: the design record" in prompt
    assert "or a session of another slice" in flat(prompt)


def test_what_a_person_did_on_a_fixes_branch_over_a_stop_is_kept():
    """The pass starts over and cuts its branch anew: the session's commit
    goes, and a hotfix and an edit made there meanwhile do not."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            fix_in(w.repo, "B1")(loop)
            raise KeyboardInterrupt

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, interrupted)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 130
        assert sh(w.repo, "rev-parse", "--abbrev-ref", "HEAD") == FIXES
        hotfix = commit_file(w.repo, "b.txt", "b, by hand\n", "a hotfix")
        (w.repo / "a.txt").write_text("an edit by hand\n")
        r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                       wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r2) == 0
        assert sh(w.repo, "log", "--format=%s", "origin/main").splitlines() \
            == ["B1: the ruled change", "init"]
        assert sh(w.repo, "rev-parse", "aside/074-fixes") == hotfix
        [patch] = (w.slice_dir / "set-aside").glob("*.patch")
        assert "+an edit by hand" in patch.read_text()
        # the document is answered, so the pass's own lines bring it up
        [event] = [e for e in json.loads((w.slice_dir / "close-out.json").read_text())["entries"]
                   if e["kind"] == "event"]
        assert "`aside/074-fixes`" in "\n".join(event["body"])
        assert f"asks: {event['id']} — {event['headline']}" \
            in wait(w.slice_dir)[1].splitlines()


def test_a_commit_the_fixes_session_makes_outside_its_branch_is_kept():
    """Its base goes back to where it stood, and nothing of the pass lands."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before, made = sh(w.repo, "rev-parse", "main"), []

        def astray(loop):
            sh(w.repo, "checkout", "-q", "main")
            made.append(commit_file(w.repo, "b.txt", "astray\n", "astray"))

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, astray)])
        assert fixes_to_exit(r) == 0
        assert sh(w.repo, "rev-parse", "main") == before
        assert sh(w.repo, "rev-parse", "aside/074-fixes") == made[0]
        [b1] = load_state(w.slice_dir)["fixes"]["entries"].values()
        assert "kept on `aside/074-fixes`" in b1["reason"]


def test_a_repo_the_plan_holds_gets_no_fixes_branch():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"),
                        sibling=True,
                        holds="\n## Push holds\n\n- ../Sibling — the operator "
                              "pushes the chart\n")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert "- The plan holds these repos (`## Push holds`)" in prompt
        assert "  - ../Sibling — the operator pushes the chart" in prompt
        assert f"  - {w.sib} — branch" not in prompt
        fx = load_state(w.slice_dir)["fixes"]
        assert list(fx["repos"]) == [str(w.repo)]
        assert not sh(w.sib, "branch", "--list", FIXES)
        assert {repo for repo, _ in r.delivery_gate_calls} == {"repo"}
        assert fx["entries"]["B1"]["state"] == "landed"


def test_a_left_out_wrap_ups_branches_land_and_what_it_wrote_comes_back():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        assert close_out_routes.route(entry_in(w.slice_dir, w.event))[0] \
            == "operator:landing"
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True])
        assert fixes_to_exit(r) == 0
        # the landing is the driver's: no session
        assert not r.wrap_up_sessions
        assert set(r.delivery_gate_calls) == {("repo", True)}
        # the wrap-up's two commits picked onto the base, gated, pushed
        assert sh(w.repo, "log", "--format=%s", "origin/main").splitlines()[:3] \
            == ["B2: the status", "B1: the page", "docs: the doc phase"]
        p2 = sh(w.repo, "rev-parse", "origin/main")
        p1 = sh(w.repo, "rev-parse", "origin/main~1")
        assert {p1, p2}.isdisjoint({w.w1, w.w2})
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["picked"][w.event] == {str(w.repo): [[w.w1, p1], [w.w2, p2]]}
        assert fx["entries"][w.event]["state"] == "landed"
        assert fx["entries"][w.event]["commit"] == p2
        # the event ruled done, naming what landed, on the upstream's hash
        event = entry_in(w.slice_dir, w.event)
        assert event["strike"]["commit"] == p2
        assert event["ruling"]["did"].startswith(
            f"landed the wrap-up's branches in the fixes pass: 2 commit(s) in "
            f"repo, `{p2[:12]}` the last — the fixes pass's gate green over it "
            "(delivery_gate_r2.log), pushed, with no command that follows what "
            "it starts; what the wrap-up wrote to the store is back on B1, B2 "
            "and T1")
        # B1, unruled: its strike back, remapped to the commit that landed
        b1 = entry_in(w.slice_dir, "B1")
        assert b1["strike"]["commit"] == p1 and b1["strike"]["by"] == "wrap-up"
        assert b1["notes"][-1]["history"] == close_out_entry.LANDED
        # B2, ruled since: the ruling stands — no strike over it, a note
        b2 = entry_in(w.slice_dir, "B2")
        assert not b2["strike"] and b2["ruling"]["answer_lines"]["answer"] == "card"
        assert f"It had struck the entry — fixed (`{p2}`) — and the ruling " \
               "stands" in " ".join(b2["notes"][-1]["text"])
        # T1, ruled since: its restatement back, so the card filed from it is
        # the wrap-up's text; its mark is not
        t1 = entry_in(w.slice_dir, "T1")
        assert t1["restated"]["headline"] == "pin the page"
        assert not t1.get("wrap_up")
        card = close_out_document.card_view(w.slice_dir, ["T1"])
        assert card.startswith("pin the page\n\nA test that reads the page's status.")
        # no section opens with "not landed" any more
        assert close_out_document._ask_lead(t1, "Comes to you", "operator:x", "") is None
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0", f"landed: {w.event} {p2}"]


def test_a_left_out_wrap_ups_picks_are_recorded_as_a_moved_origin_left_them():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        far = Path(tmp) / "far"
        sh(tmp, "clone", "-q", sh(w.repo, "remote", "get-url", "origin"),
           str(far))

        class Loop(FixesLoop):
            def _run_doc_gate(self, ds, *args, **kw):
                if not self.delivery_gate_calls:
                    pushed(far, "theirs.txt", "x\n")
                return super()._run_doc_gate(ds, *args, **kw)

        r = Loop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        p1, p2 = sh(w.repo, "rev-list", "--reverse", "-2",
                    "origin/main").split()
        assert "theirs.txt" in sh(w.repo, "ls-tree", "--name-only", p1)
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["picked"][w.event] == {str(w.repo): [[w.w1, p1], [w.w2, p2]]}
        assert entry_in(w.slice_dir, w.event)["strike"]["commit"] == p2
        assert entry_in(w.slice_dir, "B1")["strike"]["commit"] == p1


def test_a_landing_stopped_before_its_record_brings_nothing_back_twice():
    """The store has what the wrap-up wrote by then, an entry of its own among
    it, and the event is not ruled."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)

        def stops(*_, **__):
            raise KeyboardInterrupt
        with patched(run_loop, fixes_landed=stops):
            assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 130
        once = entry_in(w.slice_dir, "B1")
        assert once["strike"]
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
        assert entry_in(w.slice_dir, "B1") == once
        assert "is back on B1, B2 and T1" in \
            entry_in(w.slice_dir, w.event)["ruling"]["did"]


def dropped_over_a_stop(w, keep):
    """The pass of `left_out_world` stopped as its delivery begins, the picks
    but for those of `keep` taken off its branch by hand, and taken up."""
    def stops(*_):
        raise KeyboardInterrupt
    with patched(run_loop.fixes_delivery, _round=stops):
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 130
    picks = [new for _, new in load_state(w.slice_dir)["fixes"]["picked"][
        w.event][str(w.repo)]]
    sh(w.repo, "checkout", "-q", FIXES)
    sh(w.repo, "reset", "-q", "--hard", "HEAD~2")
    for sha in picks:
        if sha in [picks[n] for n in keep]:
            sh(w.repo, "cherry-pick", sha)
    sh(w.repo, "checkout", "-q", "main")
    assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
    return picks, load_state(w.slice_dir)["fixes"]["entries"][w.event]


def test_a_landing_whose_commit_was_taken_out_by_hand_says_so():
    """And no strike by that commit comes back: its entry is not fixed."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        picks, ent = dropped_over_a_stop(w, keep=[1])
        assert sh(w.repo, "log", "--format=%s", "-2", "origin/main"
                  ).splitlines() == ["B2: the status", "docs: the doc phase"]
        assert ent["state"] == "landed"
        did = entry_in(w.slice_dir, w.event)["ruling"]["did"]
        assert "1 commit(s) in repo" in did
        assert "1 more taken out by hand while the pass stood stopped: " \
            f"`{w.w1[:12]}`" in did
        b1 = entry_in(w.slice_dir, "B1")
        assert not b1["strike"]
        assert "that commit was taken out by hand, so the entry stands" in \
            " ".join(b1["notes"][-1]["text"])
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        picks, ent = dropped_over_a_stop(w, keep=[])
        assert ent["state"] == "carded"
        assert "were taken out by hand in repo" in ent["reason"]
        assert not entry_in(w.slice_dir, "B1")["strike"]


def test_a_left_out_landing_that_does_not_pick_cleanly_is_carded():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp, conflict=True)
        origin = sh(w.repo, "rev-parse", "origin/main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls and not r.wrap_up_sessions
        assert sh(w.repo, "rev-parse", "origin/main") == origin
        assert sh(w.repo, "status", "--porcelain") == ""
        assert not sh(w.repo, "branch", "--list", FIXES), "an empty branch goes"
        reason = (f"the wrap-up's commit {w.w1[:12]} does not cherry-pick cleanly "
                  f"onto {FIXES} in repo (conflicts in a.txt)")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["entries"][w.event]["reason"] == reason
        event = entry_in(w.slice_dir, w.event)
        assert event["wrap_up"]["outcome"] == "card"
        assert not event["ruling"].get("did")
        # nothing the wrap-up wrote came back
        assert not entry_in(w.slice_dir, "B1")["strike"]
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0", f"carded: {w.event} — {reason}"]


def test_a_fix_in_the_spec_repo_lands_with_its_commit_on_the_upstream():
    """An edit a project rule reserves for the operator's word, agreed to:
    the pass makes it in the spec repo, on the branch checked out there, and
    the commit as origin holds it is the record — no code repo is gated."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            eid = close_out_store.append_entry(
                w.slice_dir, "prose", "the design record says on demand", "b",
                consequence="a reader is misled", labels={**FIX_LABELS,
                                                          "repo": "specs"})
            close_out_wrap_up.restate_entry(w.slice_dir, eid, "wrap-up",
                                            "say it syncs on start",
                                            "design.md: on demand → on start; the rule")
            close_out_wrap_up.propose_entry(w.slice_dir, eid, "wrap-up",
                                            "Edit design.md on your word.", mark="word")
            testkit_fixes.ruled(w.slice_dir, eid)
            close_out_fixes.fix_now_entry(w.slice_dir, eid, "run-slice")

        w = fixes_world(tmp, plant=plant)

        made = []

        def edit(loop):
            made.append((loop.spec_root, commit_file(
                loop.spec_root, "design.md", "it syncs on start\n",
                "P1: the design record syncs on start")))

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(reports(made), edit)])
        r.spec_push = True
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls
        sha = sh(w.specs, "log", "-1", "--format=%H", "--", "design.md")
        assert sh(w.specs, "merge-base", "--is-ancestor", sha, "origin/main") == ""
        p1 = entry_in(w.slice_dir, "P1")
        assert p1["strike"]["commit"] == sha
        assert p1["ruling"]["did"] == (
            f"fixed in the fixes pass: `{sha[:12]}` in specs — no gate of the "
            "fixes pass covers the spec repo")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["spec_commits"] == [[sha, "P1: the design record syncs on start"]]
        assert fx["entries"]["P1"]["repo"] == str(w.specs)
        assert not sh(w.repo, "branch", "--list", FIXES)


# -- the fixes pass's setup (AIWF-278) -----------------------------------------
#
# The pass runs after the run's end, which removes a scratch clone once nothing
# in it is the run's alone. Before anything else it sets up each repo it works
# in, as a run's start does, cloning such a clone again; a repo it cannot set
# up is a bail, `fixes_setup`, with nothing carded and every mark left on.

def recloning(w, fails=None):
    """(the `ensure_clone` calls as (target, owned), the patch) — the
    world's scratch root, and `ensure_clone` faked to clone the Widget's
    origin again at its clone path, or to raise `fails`."""
    calls = []

    def ensure(target, *, owned=False):
        calls.append((target, owned))
        if fails is not None:
            raise fails
        path = run_loop.github_target.clone_path(target)
        sh(w.scratch, "clone", "-q", str(w.scratch / "origins" / "Widget.git"),
           str(path))
        return path

    return calls, patched(run_loop.github_target, SCRATCH_ROOT=w.scratch,
                          ensure_clone=ensure)


def test_the_fixes_pass_sets_up_each_repo_it_works_in_before_its_dispatch():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, sibling=True, plant=lambda w: ruled_fix(
            w.slice_dir, "the page reads wrong"))
        seen = []

        def works(loop):
            seen.append([cwd for _, cwd, _ in loop.setup_runs])
            fix_in(w.repo, "B1")(loop)

        # a red setup stays the warning it is at a run's start
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      setup_rcs=[1], wrap_ups=[(FIXES_DONE, works)])
        assert fixes_to_exit(r) == 0
        assert seen == [[w.sib, w.repo]]
        # and once more where the fix is, before the gate
        assert [(argv, cwd) for argv, cwd, _ in r.setup_runs] == [
            (SETUP_ARGV, root) for root in (w.sib, w.repo, w.repo)]
        log = (w.slice_dir / "log.txt").read_text()
        assert f"warning: [setup] {w.sib.name} → RED (exit 1" in log
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"


def test_a_scratch_clone_the_runs_end_removed_is_cloned_again_and_its_fix_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the widget pins the old tag", repo="Widget")

        w = fixes_world(tmp, plant=plant, clone=True)
        assert not w.widget.exists()
        calls, patch = recloning(w)
        seen = []

        def works(loop):
            seen.append([cwd for _, cwd, _ in loop.setup_runs])
            fix_in(w.repo, "B1")(loop)
            fix_in(w.widget, "B2", "widget.yaml")(loop)

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_gates=[True], wrap_ups=[(FIXES_DONE, works)])
        with patch:
            assert fixes_to_exit(r) == 0
        # cloned again, unowned, on the base the run recorded, and set up
        assert calls == [(GITHUB, False)]
        assert seen == [[w.repo, w.widget]]
        log = (w.slice_dir / "log.txt").read_text()
        assert (f"[fixes] Widget cloned again at {w.widget}, on develop — the "
                "run's end removed it") in log
        assert f"  - {w.widget} — branch {FIXES}" in r.wrap_up_sessions[0]["prompt"]
        # both fixes landed and pushed, the one in the present repo too
        assert sh(w.widget, "log", "-1", "--format=%s", "develop") \
            == "B2: the ruled change"
        assert sh(w.widget, "rev-parse", "develop") == sh(
            w.widget, "rev-parse", "origin/develop")
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["outcome"] == "landed"
        assert fx["entries"]["B2"]["repo"] == str(w.widget)
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []


def test_a_repo_the_fixes_pass_cannot_set_up_bails_with_every_fix_now_mark_on():
    """The incident: a gone repo was a soft failure, so the pass landed
    nothing and carded every entry, one in a present repo too. Now every
    repo's failure is one bail, before the store is committed or anything
    dispatched: the marks stay on, the entries pending, and the same command
    lands the fixes once the repos are back."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the widget pins the old tag", repo="Widget")

        w = fixes_world(tmp, plant=plant, sibling=True, clone=True)
        away = w.sib.with_name("Sibling.away")
        w.sib.rename(away)          # gone, and no scratch clone of the plan's
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        store = (w.slice_dir / "close-out.json").read_text()
        calls, patch = recloning(w, fails=ValueError(
            "`git clone https://github.com/acme/Widget` failed (rc=128).\n"
            "fatal: could not read Username"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        err = io.StringIO()
        with patch, contextlib.redirect_stderr(err):
            assert fixes_to_exit(r) == 3
        assert calls == [(GITHUB, False)]
        assert not r.wrap_up_sessions and not r.setup_runs
        assert "BAIL-OUT (fixes_setup)" in err.getvalue()
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert {k: v for k, v in bail.items() if k not in ("details", "ts")} == {
            "reason": "fixes_setup", "phase": None, "question": False,
            "document": None, "attach": []}
        assert bail["details"].splitlines() == [
            f"{w.sib} is gone, and it is no scratch clone the pass clones "
            "again — restore it, then run the pass again",
            f"{w.widget} is gone, and cloning `{GITHUB}` there again failed: "
            "`git clone https://github.com/acme/Widget` failed (rc=128). "
            "fatal: could not read Username — clone it there, then run the "
            "pass again"]
        # nothing carded, the store untouched, every mark on
        assert (w.slice_dir / "close-out.json").read_text() == store
        assert [e["id"] for e, _ in close_out_fixes.fixes_worklist(w.slice_dir)] \
            == ["B1", "B2"]
        for eid in ("B1", "B2"):
            entry = entry_in(w.slice_dir, eid)
            assert entry["fix_now"] and not entry.get("restated")
            assert (entry.get("wrap_up") or {}).get("outcome") != "card"
            assert entry["proposal"] != close_out_fixes.FIXES_CARD_PROPOSAL
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert [e["state"] for e in fx["entries"].values()] == ["pending"] * 2
        assert (fx["store"], fx["repos"]) == (None, {})
        assert (state["exit"]["code"], state["exit"]["pass"]) == (3, "fixes")
        assert not state["bailouts"], "the run's own, untouched"
        # the step banked, its clock stopped, as an interrupt or a halt leaves
        # it, and the close-out's clock running again
        close, fixes = state["close_out_progress"]
        assert (fixes["code"], fixes["state"]) == ("fixes", "active")
        assert "started" not in fixes and "paused" not in close
        where = os.path.abspath(w.slice_dir)
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 3", "reason: fixes_setup",
            f"bailout: {os.path.join(where, 'bailout.json')}",
            f"next: python3 {run_loop.SCRIPT} fixes {where} --detach"])
        # the repos back, the same command: both fixes land, one step
        away.rename(w.sib)
        calls, patch = recloning(w)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(
                          fix_in(w.repo, "B1"),
                          fix_in(w.widget, "B2", "widget.yaml")))])
        with patch:
            assert fixes_to_exit(r) == 0
        assert calls == [(GITHUB, False)]
        assert not (w.slice_dir / "bailout.json").exists()
        state = load_state(w.slice_dir)
        assert [e["state"] for e in state["fixes"]["entries"].values()] \
            == ["landed"] * 2
        assert [(s["code"], s["state"]) for s in state["close_out_progress"]] \
            == [("close-out", "active"), ("fixes", "done")]
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []


def test_a_stale_bailout_json_is_gone_once_a_fixes_pass_starts():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: close_out_store.append_entry(
            w.slice_dir, "event", "resumed", "b", consequence="none"))
        stale = w.slice_dir / "bailout.json"
        stale.write_text(json.dumps({"reason": "fixes_setup", "phase": None,
                                     "details": "an earlier pass's"}))
        # a refusal at the start leaves it: the pass did not start
        state = load_state(w.slice_dir)
        (w.slice_dir / "state.json").write_text(
            json.dumps(dict(state, run_phase="docs")))
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 2
        assert stale.exists()
        (w.slice_dir / "state.json").write_text(json.dumps(state))
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
        assert not stale.exists()
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0",
                                    "fixes: nothing was ruled fix now"]


# -- the close-out continuation's steps (D2, AIWF-200) --------------------------
#
# The continuation is a work item of its own, and its list is the close-out's
# steps alone, state.json's `close_out_progress`: `close-out`, which its
# session publishes through `progress --close-out`, and `fixes` where a fixes
# pass runs, which its launcher lists pending and its `wait` carries on, the
# close-out's clock standing paused while it runs.

def test_a_fixes_pass_that_never_runs_finishes_its_listed_step_unrun():
    """AIWF-200: the `fixes` step the launcher listed pending is on record
    from the pass's start; a pass that finds nothing marked, or is refused
    past its start, finishes it unrun, with no duration, so the
    continuation's list is whole; the close-out's clock runs on, and
    `--close-out done` sees both steps done."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fake_clock() as clock:
        w = fixes_world(tmp, plant=lambda w: close_out_store.append_entry(
            w.slice_dir, "event", "resumed", "b", consequence="none"))
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        clock[0] += timedelta(seconds=40)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions
        close, fixes = load_state(w.slice_dir)["close_out_progress"]
        assert (fixes["code"], fixes["state"]) == ("fixes", "done")
        assert "duration" not in fixes
        assert (close["state"], close.get("paused")) == ("active", None)
        with pilot() as fake:
            assert wait(w.slice_dir)[0] == 0
        assert fake.sent[-1] == [sent_step("close-out", "active"),
                                 sent_step("fixes", "done")]
        clock[0] += timedelta(seconds=20)
        with pilot() as fake:
            close_out_step(w.slice_dir, "done")
        assert fake.sent == [[sent_step("close-out", "done", 60),
                              sent_step("fixes", "done")]]
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        # refused past its start: the projects could not be listed
        w = pass_world(tmp)

        def refused(cwd):
            raise Bailout("kc", details="kc project list failed")

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        with patched(kc_environment, load_project_dirs=refused), \
                contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 3
        [fixes] = load_state(w.slice_dir)["close_out_progress"]
        assert (fixes["state"], "duration" in fixes) == ("done", False)


def pass_world(tmp):
    return fixes_world(tmp, plant=lambda w: ruled_fix(
        w.slice_dir, "the page reads wrong"))


def test_the_fixes_pass_publishes_the_continuations_list_and_its_own_time():
    """D2: the pass's steps are the continuation's — `wait` publishes the
    close-out and `fixes`, never the run's — `fixes` active with its session
    while it runs and done with its seconds, the close-out's clock paused
    meanwhile, so `--close-out done` gives the close-out its own work alone,
    and the fixes pass's debrief entry stands under `fixes`."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fake_clock() as clock:
        w = pass_world(tmp)
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        clock[0] += timedelta(seconds=60)           # the absorb
        during = []

        def works(loop):
            during.append(load_state(loop.slice_dir)["close_out_progress"])
            clock[0] += timedelta(seconds=300)
            fix_in(w.repo, "B1")(loop)

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, works)])
        assert fixes_to_exit(r) == 0
        [(close, fixes)] = during
        assert (close["state"], close["paused"], close["spent"]) == (
            "active", "fixes", 60)
        assert (fixes["state"], fixes["conversations"]) == (
            "active", ["sess-wrap-1"])
        with pilot() as fake:
            code, _, _ = wait(w.slice_dir)
        assert code == 0
        assert fake.sent[-1] == [
            sent_step("close-out", "active"),
            sent_step("fixes", "done", 300, ["sess-wrap-1"],
                      label="Fixes · 1 landed")]
        clock[0] += timedelta(seconds=120)          # the rest of the rulings
        with pilot() as fake:
            assert close_out_step(w.slice_dir, "done") == (0, "", "")
        assert fake.sent == [[
            sent_step("close-out", "done", 60 + 120),
            sent_step("fixes", "done", 300, ["sess-wrap-1"],
                      label="Fixes · 1 landed")]]
        state = load_state(w.slice_dir)
        assert [s["code"] for s in state["progress"]] == ["wrap-up"]
        [entry] = json.loads((w.slice_dir / "debrief.json").read_text())[
            "entries"]
        assert (entry["step"], entry["section"]) == ("fixes", "Fixes")


def test_a_fixes_pass_relaunched_after_an_interrupt_keeps_one_fixes_step():
    """The interrupt banks `fixes` and lets the close-out's clock run
    again, the relaunch starts the same step with the time it ran kept,
    and the close-out counts the time between the two, the session's
    own."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fake_clock() as clock:
        w = pass_world(tmp)
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        clock[0] += timedelta(seconds=10)

        def cut(loop):
            clock[0] += timedelta(seconds=100)
            raise KeyboardInterrupt

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, cut)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 130
        close, fixes = load_state(w.slice_dir)["close_out_progress"]
        assert (fixes["state"], fixes["spent"]) == ("active", 100)
        assert "started" not in fixes
        assert "paused" not in close and close["spent"] == 10
        clock[0] += timedelta(seconds=30)           # the session relaunches
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(advancing(clock, 200),
                                                   fix_in(w.repo, "B1")))])
        r.wrap_up_sessions.append({})       # its session is the second
        assert fixes_to_exit(r) == 0
        steps = load_state(w.slice_dir)["close_out_progress"]
        assert [(s["code"], s["state"]) for s in steps] == [
            ("close-out", "active"), ("fixes", "done")]
        assert steps[1]["duration"] == 300
        assert steps[1]["conversations"] == ["sess-wrap-1", "sess-wrap-2"]
        with pilot():
            close_out_step(w.slice_dir, "done")
        assert load_state(w.slice_dir)["close_out_progress"][0][
            "duration"] == 10 + 30


# -- the driver counts each suite's tests (D7) ---------------------------------
#
# The operator ruled (2026-11-16) that the driver reads each suite's test count
# from its own gate log as the gate ends, and keeps it in the gate's record and
# in each sweep row: `test_counts`, only where a count was read.

class WrapCountsLoop(ScriptedLoop):
    """ScriptedLoop whose wrap-up gate prints a pytest summary per
    component."""

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._wrap_up_gate_exec(argv, cwd, log_file)
        log_file.write(kc_pytest_out("chart", 4))
        return rc_


def test_a_wrap_up_gate_keeps_the_tests_its_command_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = WrapCountsLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                           wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        [gate] = rows_of(slice_dir, "wrap-up-gate")
        assert gate["outcome"] == "green"
        assert gate["test_counts"] == [counted(sib, "chart", 4)]
        kept = json.loads((rec.of(slice_dir) / "gates"
                           / "wrap-up-gate_1.json").read_text())
        assert kept["test_counts"] == gate["test_counts"]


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
