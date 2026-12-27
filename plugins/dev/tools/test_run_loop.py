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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


import asks_checks  # noqa: E402
import close_out  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import delivery  # noqa: E402
import detached_run  # noqa: E402
import driver_config  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import loop_locks  # noqa: E402
import plugin_install  # noqa: E402
import role_verdicts  # noqa: E402
import run_questions  # noqa: E402
import run_report  # noqa: E402
import spec_repo_push  # noqa: E402
from close_out_store import append_entry  # noqa: E402
from testkit_detached_run import exit_record, run_record  # noqa: E402
from testkit_driver import (  # noqa: E402
    PROJECT,
    RunLoop,
    environment_id,  # noqa: E402
    patched,
    run_loop,
)
from testkit_git import (  # noqa: E402
    edit,
    plain_git,
    sh,
)
from testkit_locks import ago, driver_record, live_process  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    TIMED_OUT,
    ScriptedLoop,
    SpawningLoop,
    V,
    call,
    dry_run_from,
    dry_run_repo,
    run_to_exit,
    wait,
)
from testkit_phase import (  # noqa: E402
    gated_specs,
    specs_as_target,
    specs_phase,
)
from testkit_script import (  # noqa: E402
    FIXER_ISSUES,  # noqa: E402
)
from testkit_slice import (  # noqa: E402
    append_phase,
    creating_plan,
    entries_in_full,
    green_sweep,
    kc_lists,
    load_report,
    load_state,
    make_sibling,
    make_slice,
    merged_state,
    phase_section,
    rc,
    resume_state,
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


def committing(rel, text):
    """A step's effect: the session commits `text` as `rel`."""
    return lambda loop: edit(loop.repo_root, rel, text)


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
                    delivery, unread=lambda *a, u=unread: u):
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
