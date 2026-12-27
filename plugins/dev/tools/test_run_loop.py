"""Tests for run_loop.RunLoop — the phased-plan loop as a state machine.

Sessions, git, kc's project list, and the deterministic test gate are faked:
each test scripts the sequence of (role, outcome) verdicts it expects the
driver to request — plus the gate's green/red sequence — and asserts on
transitions, caps, plan stamps, state.json, and bail-outs. No kc session is
created, no claude process is spawned, and no real suite runs.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_loop.py` or via pytest.
"""

import contextlib
import copy
import fcntl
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
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from datetime import UTC  # noqa: E402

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
import loop_git  # noqa: E402
import loop_halts  # noqa: E402
import loop_locks  # noqa: E402
import plan_rulings  # noqa: E402
import plugin_install  # noqa: E402
import role_verdicts  # noqa: E402
import run_questions  # noqa: E402
import run_report  # noqa: E402
import spec_repo_push  # noqa: E402
import step_lists  # noqa: E402
import testkit_fixes  # noqa: E402
from close_out_store import append_entry  # noqa: E402
from loop_errors import Halted  # noqa: E402
from tail_prompts import (  # noqa: E402
    FAILED_CRITERIA_NUDGE_PROMPT,
    GENERATION_RIDER_DELIVERED,
    MECHANICAL_RESIDUE,
    PUSH_CHECK_LINE,
    STARTS_LINE,
    STARTS_ROW,
    VERDICTS_NUDGE_PROMPT,
    WRAP_UP_LANDING_CONSEQUENCE,
    WRAP_UP_LEFT_OUT_CONSEQUENCE,
)
from testkit_detached_run import exit_record, run_record  # noqa: E402
from testkit_diffs import (  # noqa: E402
    LEDGER_SUMMARY,
    OWN,
    OWN_LINE,
    SECRET_PATH,
    SECRET_TEXT,
    SHA_D,
    assert_no_secret_on_disk,
    one_line_diff,
    own_commits,
    secret_change,
    secret_removal,
    unread_lines,
)
from testkit_doc_gate import (  # noqa: E402
    BACK,
    FRONT,
    OF_BOTH,
    doc_gate,
    doc_measured,
    gate_record,
    in_the_split,
    log_of,
    selecting_tail,
    suite_greens,
)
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
    describing,
    kc_time,
    oom_entry,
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
    outputs_of,
    split_components,
)
from testkit_git import (  # noqa: E402
    commit_file,
    edit,
    local_commit,
    plain_git,
    pushed,
    real_log,
    sh,
    with_origin,
)
from testkit_locks import ago, driver_record, live_process  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    TIMED_OUT,
    WEEKLY_LIMIT_TEXT,
    FetchingLoop,
    RealGitLoop,
    ScriptedLoop,
    SpawningLoop,
    SpawningRealLoop,
    V,
    call,
    dry_run_from,
    dry_run_repo,
    halt_file,
    raises_the_halt,
    run_real,
    run_to_exit,
    same_repos,
    wait,
)
from testkit_measured import (  # noqa: E402  # noqa: E402
    SELECTING_RC,
    SelectingLoop,
    names_tests,
    one_suite,
    selecting_run,
)
from testkit_phase import (  # noqa: E402
    cuts_and_commits,
    gated_specs,
    real_code_slice,
    specs_as_target,
    specs_phase,
)
from testkit_script import (  # noqa: E402
    FIXER_IN_SLICE,
    FIXER_ISSUES,
    FIXER_UNPLACED,
    RED_TAIL,
    VERDICT_TAIL,
    coded,
    committing_in,
    fixer_commits,
    mends,
    pushes_the_slice,
    records_verdicts,
    rewrites_rc,  # noqa: E402
    )
from testkit_slice import (  # noqa: E402
    DOC_SELECTING_RC,
    DOCS,
    GITHUB,
    MIGRATIONS_RC,
    NO_WRAP_UP,
    PASSED,
    SETUP_ARGV,
    T_OLD,
    T_RACE,
    T_SORT,
    append_phase,
    component_argv,
    creating_plan,
    doc_phase_resume,
    doc_run,
    entries_in_full,
    entry_of_store,
    flat,
    green_sweep,
    held_sibling_slice,
    kc_lists,
    kc_said,
    landed_in,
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
    reported,
    resume_state,
    review_diff,
    reviews_of,
    rows_of,
    ruled_plan,
    sibling_phase_slice,
    tail_world,
    the_one_entry,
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
    whys,
)
from testkit_sweep import (  # noqa: E402
    API,
    EVERY,
    counted,
    kc_pytest_out,
    run_sweep,
    tail_repo,
    verbs,
)
from testkit_verdicts import (  # noqa: E402
    BLOCKER,
    FAILED,
    SHA_A,
    SHA_B,
    SHA_B2,
    SHA_C,
    bump_row,
    ledger,
)
from testkit_wrap_up import SW1, W1, WRAP, WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- Secret data in the diffs agents read (AIWF-51) ---------------------------
#
# Slice 050 removed five Secrets, and the doc-writer's diff file and the
# reviewer's own `git diff` carried every CA key and password into their
# transcripts. The fakes' diffs are shaped as git writes them, and the blobs
# the redactor reads at both ends of a range come from `FakeGit.blobs`.

def test_the_doc_phase_diff_stubs_secret_data_and_ignores_itself():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.stat = (f" {SECRET_PATH} | 8 --------\n"
                           " 1 file changed, 8 deletions(-)")
        r.fake_git.diff = secret_removal()
        r.fake_git.blobs = {("base123", SECRET_PATH): SECRET_TEXT}
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert (out_dir / ".gitignore").read_text() == "*\n"
        text = (out_dir / "repo.diff").read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n\n"
                               f" {SECRET_PATH} | 8 --------\n")
        lines = text.splitlines()
        assert "-[Secret ca-key: 2 data lines]" in lines
        assert "-kind: Secret" in lines and "-data:" in lines
        assert text.endswith("-data:\n-[Secret ca-key: 2 data lines]\n")
        assert ("show", f"base123:{SECRET_PATH}") in [
            c for _, c in r.fake_git.calls]
        assert_no_secret_on_disk(slice_dir)
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("and this file already is that. Every line inside a `kind: "
                "Secret`'s `data:` or `stringData:` is a `[Secret <name>: N "
                "data lines]` stub there: a doc needs no more of it, so never "
                "read it back from git or the files themselves.") \
            in " ".join(prompt.split())
        assert (f"doc phase: 2 Secret data line(s) stubbed in "
                f"{out_dir / 'repo.diff'}") in (slice_dir / "log.txt").read_text()


def test_a_doc_phase_diff_it_cannot_redact_bails_and_writes_none_of_it():
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.stat = (f" {SECRET_PATH} | 5 -----\n"
                           " 1 file changed, 5 deletions(-)")
        r.fake_git.diff = secret_removal(flow)
        r.fake_git.blobs = {("base123", SECRET_PATH): flow}
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "redaction"
        assert bail["question"] is False and bail["phase"] is None
        assert f"{SECRET_PATH} (old side), line 5" in bail["details"]
        assert (f"in base123..abc123 of {repo}; the driver hands no agent a "
                "diff it could not redact") in bail["details"]
        assert "doc-writer" not in [s[0] for s in r.spawned]
        assert not list((slice_dir / "doc_phase").rglob("*.diff"))
        assert_no_secret_on_disk(slice_dir)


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


# -- Acceptance's prompt ------------------------------------------------------

def test_test_phase_prompt_routes_sub_bar_findings_to_the_report():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"],
            V["doc_done"],
            ("test-agent", {"outcome": "clean", "summary": "ok",
                            "cards": ["cosmetic: banner typo"]}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert f"close-out report is {slice_dir / 'close-out.md'}" in prompt
        assert "goes in the close-out report" in prompt
        assert "`cards`" not in prompt
        assert "cards" not in load_state(slice_dir)


def test_test_phase_prompt_states_devlock_and_procedure_doc():
    """The devlock only in a project that has one."""
    for devlock in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(devlock=devlock))
            (slice_dir.parent.parent / "scripts").mkdir()
            script = [V["exec_done"], V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r) == 0
            prompt = flat(agent_prompt(r))
            assert f"read {repo / 'test-plan.md'} and execute it" in prompt
            assert ("The driver holds the devlock" in prompt) is devlock
            assert ("Pushing and rolling dev for this slice's verification is "
                    "pre-authorized") in prompt
            assert "Running a promotion pipeline is operator-gated" in prompt
            assert "verification.json" in prompt


# -- the gate after the full test run -----------------------------------------

def test_doc_gate_sweeps_lint_build_test_fail_fast():
    """A gate after the full test run carries the same three verbs, per
    component as that runs them (AIWF-313), and fail-fast: it exists to go
    green or hand one red log to the fixer, not to report."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []

        def fake_exec(argv, log_file):
            calls.append(argv[2])
            log_file.write(f"{argv[2]} ran\n")
            return 1 if argv[2] == "build" else 0

        loop._doc_gate_exec = fake_exec
        ds = {"gate_runs": 0}
        green, log_path = loop._run_doc_gate(ds)
        assert not green
        assert calls == ["lint", "build"], "fail-fast: test never ran"
        text = log_path.read_text()
        assert f"$ kc project lint --project {PROJECT}" in text
        assert f"$ kc project build --project {PROJECT}" in text
        assert "$ kc project test" not in text

        calls.clear()
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            argv[2]) or 0
        green, _ = loop._run_doc_gate(ds)
        assert green and calls == ["lint", "build", "test"]


def test_doc_gate_goes_on_past_a_verb_that_ran_nothing():
    """A repo whose components define no lint statement is not red — a nudge
    would hand the writer a failure it cannot fix."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []
        rcs = {"lint": 3}
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            argv[2]) or rcs.get(argv[2], 0)
        ds = {"gate_runs": 0}
        passed, log_path = loop._run_doc_gate(ds)
        assert passed and calls == ["lint", "build", "test"]
        assert f"nothing ran: {PROJECT} defines no lint statement" \
            in log_path.read_text()
        assert loop.state["history"][-1]["outcome"] == "green"
        rcs.update(build=3, test=3)
        passed, _ = loop._run_doc_gate(ds)
        assert passed
        assert loop.state["history"][-1]["outcome"] == "nothing_ran"
        rcs.update(test=1)
        passed, _ = loop._run_doc_gate(ds)
        assert not passed
        assert loop.state["history"][-1]["outcome"] == "red"


# -- the gate after the full test run, in another repo ------------------------

def test_a_gate_ruling_in_a_sibling_waives_its_tests_and_no_lint_or_build():
    """On one component, that one's; on the repo, every one's. Until then
    either kept the whole of the wrap-up's gate there from running."""
    for ruled, waived in (("backend", ["backend"]),
                          ("whole", ["root", "frontend", "backend",
                                     "worker"])):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp)
            r.git = types.MethodType(RunLoop.git, r)
            ran = []
            r._wrap_up_gate_exec = lambda argv, cwd, log_file, env=None, \
                ran=ran: (ran.append(f"{argv[4]} {argv[2]}") or 0)
            r.repo_root = Path(tmp) / "primary"
            sh(repo, "checkout", "-q", "-b", WRAP)
            for rel in ("frontend/App.tsx", "backend/api.py",
                        "backend/worker/job.py", "setup.cfg"):
                edit(repo, rel, "changed = 1\n")
            sh(repo, "checkout", "-q", "main")
            ruling = plan_rulings.parse_rulings(
                "## Driver rulings\n\n- gate "
                f"{ruled} — none — CI has it\n")[0][0]
            target = gate_commands.ResolvedTarget(
                ruled, "sibling" if ruled == "whole" else "project", repo,
                None, repo)
            r._current_rulings = lambda ruling=ruling, target=target: [
                (ruling, target)]
            with patched(kc_environment, load_project_dirs=split_components):
                assert r._wrap_up_sibling_gate(repo, WRAP, "main")[0]
            assert ran == [name for name in EVERY
                           if name not in [f"{c} test" for c in waived]]


def test_the_gate_of_another_repo_is_that_repos_own():
    """Delivery gates each repo of the run by the one gate: its commands run
    there, over what changed there since its greens, its tests select where
    its own `.aiworkflowrc` says so, and its greens stand there."""
    for config, selects in ((DOC_SELECTING_RC, True), (rc(), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp, config=config)
            r.git = types.MethodType(RunLoop.git, r)
            r.repo_root = Path(tmp) / "primary"     # `repo` is a sibling
            r.repo_root.mkdir()
            edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
            ran = []

            def execs(argv, log_file, env=None, root=None, ran=ran):
                ran.append((f"{argv[4]} {argv[2]}", root, dict(env or {})))
                return 0
            r._doc_gate_exec = execs
            ds = {"gate_runs": 4}
            with patched(kc_environment, load_project_dirs=split_components):
                def gate(r=r, ds=ds, repo=repo):
                    return RunLoop._run_doc_gate(
                        r, ds, "delivery_gate", "delivery-gate", "[delivery]",
                        at={}, root=repo)
                green, log = gate()
                assert green and log.name == "delivery_gate_r5.log"
                assert [name for name, *_ in ran] == [
                    "backend lint", "backend build", "backend test"]
                assert {root for _, root, _ in ran} == {repo}
                given = ran[-1][2]
                assert failed_tests.FAILED_TESTS_ENV in given
                assert (failed_tests.CHANGED_FILES_ENV in given) is selects
                if selects:
                    assert Path(given[failed_tests.CHANGED_FILES_ENV]).read_text() \
                        == "backend/api.py\n"
                row = r.state["history"][-1]
                assert (row["role"], row["round"], row["repo"]) == (
                    "delivery-gate", 5, str(repo))
                ran.clear()
                assert gate()[0] and ran == [], "green on this very tree"


# -- a gate after the full test run that runs a selection (AIWF-345) ------------
#
# What the run writes after its full test run has a gate of its own
# (`_run_doc_gate`), whose suites are its slowest part. A project that turns
# `[doc_gate] selection` on has each `kc project test` such a gate runs given
# the paths changed since that suite last went green whole, and its own test
# command selects; the project's CI is the next full run. A red over a selection
# is measured before its fix round, as a phase gate's is.

BOTH_SELECTING_RC = SELECTING_RC + "\n[doc_gate]\nselection = true\n"


def test_a_doc_gate_that_selects_nothing_is_as_it_was():
    """The switch unstated, stated false, and the phase gate's alone: the
    seam is given the command and its log, nothing of a selection is written,
    kept or said, a red is not measured, and the green after it is one of the
    suite."""
    off = rc() + "\n[doc_gate]\nselection = false\n"
    logs = []
    for config in (rc(), off, SELECTING_RC):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config, suites={
                ("frontend", "gate"): [(1, [T_SORT]), (0, [])]})
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_measured(r, ds) == (False, None)
            assert doc_gate(r, ds) == (True, ["frontend test"])
            assert r.doc_runs == [("frontend lint", ()), ("frontend build", ()),
                                  ("frontend test", ()), ("frontend test", ())]
            assert r.base_runs == [] == r.base_setups
            assert ds == {"gate_runs": 2}
            assert ("frontend", "doc-gate r2") in suite_greens(r)
            assert not any("selection" in h for h in r.state["history"])
            assert not [p.name for p in r.slice_dir.glob("doc_*")
                        if p.name not in ("doc_gate_r1.log",
                                          "doc_gate_r2.log")]
            log = log_of(r)
            assert ("[doc-phase] gate #1 running (kc project lint + build + "
                    "test, over what changed since each component's last "
                    "green)\n") in log
            assert (" — frontend lint, frontend build → GREEN; frontend test "
                    "→ RED; not run, an earlier green standing: root lint, "
                    "backend lint, worker lint, root build, backend build, "
                    "worker build, root test (sweep r1)\n") in log
            assert "a selection" not in log and "measured" not in log
            logs.append(re.sub(r"\d+s|\S*/tmp\S*|\[?\d\d:\d\d:\d\d\]?", "",
                               log))
    assert len(set(logs)) == 1, "the three log the same lines"


def test_a_doc_gate_gives_its_tests_the_paths_changed_since_the_sweep():
    """Every path of the repo that differs from the tree the sweep went green
    on, whoever's it is: an edit, a deletion, both ends of a rename, a page.
    A suite none of whose files changed takes the sweep's green."""
    for config in (DOC_SELECTING_RC, BOTH_SELECTING_RC):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config,
                                     files={"frontend/old.ts": "old\n"})
            swept = sh(repo, "rev-parse", "HEAD^{tree}")
            (repo / "frontend/old.ts").unlink()
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            (repo / "backend/api.py").rename(repo / "backend/caf\u00e9 api.py")
            edit(repo, "docs/page.md", "page, edited\n")
            ds = gate_record(r)
            green, calls = doc_gate(r, ds)
            assert green and calls == verbs("root", "frontend", "backend")[:6] \
                + ["frontend test", "backend test"]
            paths = ["backend/api.py", "backend/caf\u00e9 api.py",
                     "docs/page.md", "frontend/App.tsx", "frontend/old.ts"]
            assert r.selections == [(c, "gate", (paths, []))
                                    for c in ("frontend", "backend")]
            # beside the gate's log, by its component; no writer named a test
            out = r.slice_dir / "doc_gate_r1"
            envs = {c: {"DEV_FAILED_TESTS": f"{out}_{c}_failed-tests.txt",
                        "DEV_CHANGED_FILES": f"{out}_{c}_changed-files.txt",
                        "DEV_NAMED_TESTS": f"{out}_named-tests.txt"}
                    for c in ("frontend", "backend")}
            assert [given for _, given in r.doc_runs] == [()] * 6 + [
                (envs["frontend"],), (envs["backend"],)]
            named = Path(f"{out}_named-tests.txt")
            assert named.is_file() and named.read_text() == ""
            by = {cmd: {"changed": envs[c]["DEV_CHANGED_FILES"],
                        "named": str(named), "paths": 5, "since": "sweep r1",
                        "tree": swept}
                  for cmd, c in ((FRONT, "frontend"), (BACK, "backend"))}
            row = r.state["history"][-1]
            assert row["selection"] == {"repo": str(repo.resolve()),
                                        "cmds": [FRONT, BACK], "by": by}
            assert row["reused"]["kc project test --project worker"] \
                == "sweep r1"
            assert load_state(r.slice_dir)["wrap_up"]["gate_selection"] == by
            log = log_of(r)
            assert ("over what changed since each component's last green, its "
                    "tests a selection)\n") in log
            assert (" — root lint, frontend lint, backend lint, root build, "
                    "frontend build, backend build, frontend test (a "
                    "selection, by 5 path(s) changed since sweep r1), backend "
                    "test (a selection, by 5 path(s) changed since sweep r1) "
                    "→ GREEN; not run, an earlier green standing: worker lint, "
                    "worker build, root test, worker test (sweep r1)\n") in log
            assert (f"$ {FRONT}\n→ a selection, by "
                    f"{envs['frontend']['DEV_CHANGED_FILES']} and {named}\n") \
                in Path(f"{out}.log").read_text()


def test_a_selected_green_stands_for_the_same_tree_alone():
    """It is no green of the suite: the gate's own next run on that very tree
    takes it, a further commit has the suite run over everything since the
    sweep, and a sweep runs it whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        tree = sh(repo, "rev-parse", "HEAD^{tree}")
        ds = gate_record(r)
        assert doc_gate(r, ds) == (True, verbs("frontend"))
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert ("frontend", "lint", "doc-gate r1") in [
            (g["component"], g["verb"], g["run"])
            for g in r.state["gate_greens"]]
        assert ds["selected_greens"] == {FRONT: {
            "tree": tree, "outcome": "green", "run": "doc-gate r1",
            "log": str(r.slice_dir / "doc_gate_r1.log")}}

        assert doc_gate(r, ds) == (True, [])
        row = r.state["history"][-1]
        assert row["reused"][FRONT] == "doc-gate r1"
        assert row["outcome"] == "green" and "selection" not in row
        assert log_of(r).splitlines()[-1].endswith(
            "frontend lint, frontend build (doc-gate r1); "
            "frontend test (doc-gate r1, a selection)")
        assert (f"$ {FRONT} → not run: GREEN in doc-gate r1, over a selection, "
                "on the same tree (its output: ") \
            in (r.slice_dir / "doc_gate_r2.log").read_text()

        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        r.selections.clear()
        green, calls = doc_gate(r, ds)
        assert green and calls == ["backend lint", "backend build",
                                   "frontend test", "backend test"]
        paths = ["backend/api.py", "frontend/App.tsx"]
        assert r.selections == [(c, "gate", (paths, []))
                                for c in ("frontend", "backend")]
        assert r.state["history"][-1]["selection"]["by"][FRONT]["since"] \
            == "sweep r1"

        r.selections.clear()
        sweep, _ = run_sweep(r, repo, split_components(repo),
                             sh(repo, "rev-parse", "HEAD"))
        assert sweep["outcome"] == "green"
        assert r.selections == [(c, "sweep", None) for c in (
            "root", "frontend", "backend", "worker")]
        assert doc_gate(r, ds) == (True, [])
        assert r.state["history"][-1]["reused"][FRONT] == "sweep r2"
        assert "frontend test (doc-gate" not in log_of(r).splitlines()[-1]


def test_a_suite_with_no_full_green_since_the_sweep_runs_whole():
    """The sweep left it red, or it ran nothing there: whole, with its list
    of failing tests alone, saying why; and that green, one of the suite, is
    what its next selection is taken from, while a suite the sweep had green
    is held against the sweep still."""
    why = "no full green of it since the full test run"
    for swept in ({("frontend", "sweep"): [(1, None)],
                   ("frontend", "sweep again"): [(1, None)]},
                  {("frontend", "sweep"): [(3, None)]}):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=swept)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_gate(r, ds) == (True, verbs("frontend"))
            assert r.selections == [("frontend", "gate", None)]
            out = r.slice_dir / "doc_gate_r1"
            assert r.doc_runs[-1] == ("frontend test", ({
                "DEV_FAILED_TESTS": f"{out}_frontend_failed-tests.txt"},))
            assert f", frontend test (whole: {why}) → GREEN" in log_of(r)
            assert (f"$ {FRONT}\n→ the whole suite: {why}\n") \
                in Path(f"{out}.log").read_text()
            assert "selection" not in r.state["history"][-1]
            assert ds["selected_greens"] == {} == ds["gate_selection"]
            assert ("frontend", "doc-gate r1") in suite_greens(r)

            edit(repo, "frontend/Page.tsx", "page\n")
            edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
            r.selections.clear()
            assert doc_gate(r, ds)[0]
            assert r.selections == [
                ("frontend", "gate", (["backend/api.py", "frontend/Page.tsx"],
                                      [])),
                ("backend", "gate", (["backend/api.py", "frontend/App.tsx",
                                      "frontend/Page.tsx"], []))]
            assert ("frontend test (a selection, by 2 path(s) changed since "
                    "doc-gate r1), backend test (a selection, by 3 path(s) "
                    "changed since sweep r1) → GREEN") in log_of(r)


def test_a_repo_no_sweep_took_in_runs_every_suite_whole():
    """And goes on doing so: no gate's own green says what another
    component's change did to a suite (`_since_sweep`)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        r.state.pop("gate_sweep")
        ds = gate_record(r)
        for n, text in ((1, "app, fixed\n"), (2, "app, fixed again\n")):
            edit(repo, "frontend/App.tsx", text)
            r.selections.clear()
            assert doc_gate(r, ds) == (True, EVERY)
            assert r.selections == [(c, "gate", None) for c in (
                "root", "frontend", "backend", "worker")]
            assert ("frontend", f"doc-gate r{n}") in suite_greens(r)
            assert ds["selected_greens"] == {}


def test_what_a_selection_cannot_be_read_of_runs_the_suite_whole():
    """A tree git cannot hash or no longer has, and a red run's paths that are
    gone. A name that is no UTF-8 is listed as git has it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        log_path = r.slice_dir / "x.log"
        odd = b"frontend/\xff.ts"
        edit(repo, os.fsdecode(odd), "odd\n")
        tree = sh(repo, "rev-parse", "HEAD^{tree}")
        assert r._doc_selection("frontend", None, log_path) == (
            None, "git could not read the tree")
        selection, why = r._doc_selection("frontend", tree, log_path)
        assert why == "" and selection["paths"] == 1
        assert Path(selection["changed"]).read_bytes() == odd + b"\n"
        # joined to a red run's, each path once
        red = {"changed": str(Path(tmp) / "red.txt")}
        Path(red["changed"]).write_bytes(odd + b"\nbackend/api.py\n")
        joined, _ = r._doc_selection("frontend", tree, log_path, red)
        assert joined["paths"] == 2
        assert Path(joined["changed"]).read_bytes() \
            == b"backend/api.py\n" + odd + b"\n"
        Path(red["changed"]).unlink()
        selection, why = r._doc_selection("frontend", tree, log_path, red)
        assert selection is None
        assert why.startswith("the red run's paths could not be read: ")
        # through the gate: a green on a tree git no longer has
        for g in r.state["gate_greens"]:
            g["tree"] = "0" * 40
        r.state["gate_sweep"]["trees"] = {str(repo.resolve()): "0" * 40}
        assert doc_gate(r, gate_record(r)) == (True, EVERY)
        assert ("frontend test (whole: git could not compare it with sweep "
                "r1's: `git diff-tree ") in log_of(r)
        assert ("frontend", "doc-gate r1") in suite_greens(r)


def test_the_doc_gates_switch_is_its_own_and_the_phase_gates_apart():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ".aiworkflowrc"
        for text, phase, doc in (
                (rc(), False, False), (SELECTING_RC, True, False),
                (DOC_SELECTING_RC, False, True),
                (BOTH_SELECTING_RC, True, True), (None, False, False),
                (DOC_SELECTING_RC + "what = 1\n", False, False)):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            assert RunLoop._gate_selects(Path(tmp)) is phase, text
            assert RunLoop._doc_gate_selects(Path(tmp)) is doc, text
    # the phase gate and the full test run of a repo whose gates after that
    # alone select: a writer's named tests go nowhere, and a red of the full
    # test run is no selection's
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [names_tests(T_SORT), *RED_TAIL], config=DOC_SELECTING_RC,
            suites={(PROJECT, "sweep"): [(1, None)]}, tree=None)
        assert code == 0 and not r.script
        assert [s[1:] for s in r.selections] == [
            ("gate", None), ("sweep", None), ("sweep again", None)]
        state = load_state(slice_dir)
        assert "selection_reds" not in state
        assert "gate_selection" not in state["phases"]["1"]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert gate_commands.SELECTION_HINT not in writer


def test_the_phase_gates_switch_never_has_the_doc_gate_or_the_wrap_ups_select():
    """In a repo whose phase gates select, on a phase's own green: every verb
    runs, the test with no variable of a selection. On the fixes pass's
    commits it has none of the driver's; on the wrap-up's it lists its reds,
    which say whose they are. The gates after the full test run have a switch
    of their own (AIWF-345)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        r.state = {"history": [], "phases": {}, "bases": {str(repo): "main"}}
        ps = r._phase_state("1")
        ps["named_tests"] = [T_SORT]
        outputs = outputs_of(r)
        outputs.mkdir(parents=True)
        r.project_dirs = {PROJECT: repo}
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                PROJECT: Path(cwd)}):
            assert r._run_gate("1", ps, outputs, r._resolve_target(PROJECT),
                               "base123")[0]
            assert [s[2] for s in r.selections] == [([], [T_SORT])]
            for n, at in enumerate((None, {})):
                r.state["gate_greens"].clear()
                assert RunLoop._run_doc_gate(r, {"gate_runs": n}, at=at)[0]
        listed = slice_dir / f"doc_gate_r2_{PROJECT}_failed-tests.txt"
        assert [env for argv, env in r.kc_envs if argv[2] == "test"][1:] \
            == [None, {"DEV_FAILED_TESTS": str(listed)}]


def test_no_gate_but_the_primary_repos_doc_gate_selects():
    """The wrap-up's gate in another repo, with the switch on in that repo's
    own file, and a sweep: the suites whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, BOTH_SELECTING_RC)
        assert {tuple(env) for *_, env in r.swept_envs} == {
            (failed_tests.FAILED_TESTS_ENV,)}
        # `repo` stands for a sibling: the primary is elsewhere
        r.repo_root = Path(tmp) / "primary"
        r._wrap_up_gate_exec = types.MethodType(RunLoop._wrap_up_gate_exec, r)
        sh(repo, "checkout", "-q", "-b", WRAP)
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        sh(repo, "checkout", "-q", "main")
        # it has the suite list its reds, which say whose they are
        listed = r.slice_dir / "wrap_up_gate_r1_backend_failed-tests.txt"
        r.kc_envs.clear()
        r.selections.clear()
        r.state["gate_greens"] = [g for g in r.state["gate_greens"]
                                  if g["run"] == "sweep r1"]
        with in_the_split(r):
            assert r._wrap_up_sibling_gate(repo, WRAP, "main", at={})[0]
        assert r.kc_envs == [
            (["kc", "project", verb, "--project", "backend"],
             {"DEV_FAILED_TESTS": str(listed)} if verb == "test" else None)
            for verb in gate_commands.SWEEP_VERBS]
        assert r.selections == [("backend", "gate", None)]
        assert ("backend", "wrap-up-gate r1") in suite_greens(r)
        assert not list(r.slice_dir.rglob("*_changed-files.txt"))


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


def test_the_gate_after_a_fix_covers_the_paths_it_was_red_over():
    """A fix that takes a change back drops its path from what changed since
    the full green, and by the rest alone the red test could be left out. The
    gate is Delivery's, and the red is measured before the fix, by runs that
    are no gate's."""
    config = DOC_SELECTING_RC + "\n[push]\nenabled = false\n"
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, config, suites=one_suite(
            [(1, [T_SORT]), (0, [])], component="frontend",
            tree=[(1, [T_SORT])], base=[(0, [])]))
        for args in (["init", "-b", "main"],
                     ["commit", "--allow-empty", "-m", "init"]):
            sh(Path(tmp) / "specs", *args)
        close_out_store.init_report(r.slice_dir)
        r.state.update(bases={str(repo): "main"}, phases={})
        r.script.append(("test-fixer", {"outcome": "clean", "summary": "back"},
                         lambda _: edit(repo, "backend/api.py", API)))
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))

        def ran():
            """The suites a round of Delivery runs, and what each went by."""
            r.selections.clear()
            with in_the_split(r):
                assert r._deliver() is False
            return r.selections

        both = ("frontend", "gate", (["backend/api.py", "frontend/App.tsx"],
                                     []))
        assert ran() == [both, ("frontend", "tree", None),
                         ("frontend", "base", None), both]
        assert not r.script
        # with no red behind it, a gate goes by its own paths again
        edit(repo, "frontend/App.tsx", "app, fixed twice\n")
        assert ran() == [("frontend", "gate", (["frontend/App.tsx"], []))]


def test_a_doc_gate_stopped_by_a_timeout_keeps_its_selected_greens():
    """In the wrap-up a timeout is a red (AIWF-176): the run again on the
    same tree is of the suite that timed out and what it never reached."""
    def late():
        raise subprocess.TimeoutExpired(["kc"], driver_config.GATE_TIMEOUT)

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={("backend", "gate"): [late]})
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        ds = gate_record(r)
        with in_the_split(r):
            green, log_path, timed_out = r._wrap_up_doc_gate(ds)
        assert (green, timed_out) == (False, True)
        assert log_path == r.slice_dir / "doc_gate_r1.log"
        assert list(ds["selected_greens"]) == [FRONT]
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert ("backend", "build", "doc-gate r1") in [
            (g["component"], g["verb"], g["run"])
            for g in r.state["gate_greens"]]
        # what it selected by is on record, for the run without its commits
        assert list(ds["gate_selection"]) == [FRONT, BACK]
        assert "gate_red" not in ds
        assert doc_gate(r, ds) == (True, ["backend test"])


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


def test_a_test_a_ruling_waives_is_said_to_run_neither_selected_nor_whole():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        ruled_plan(r.slice_dir,
                   "gate frontend — Jenkins — suites need Postgres")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        r.project_dirs = split_components(repo)
        ds = gate_record(r)
        assert doc_gate(r, ds) == (True, ["frontend lint", "frontend build"])
        assert "selection" not in r.state["history"][-1]
        assert ds["selected_greens"] == {} == ds["gate_selection"]
        assert "; frontend test → WAIVED; not run, " in log_of(r)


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


# -- origin taken before the dev lease (AIWF-319) -----------------------------
#
# PilotApp slice 094 waited 69 minutes for the dev lease with another slice's
# push already on origin, and then rebased and ran its whole gate under it.
# Where a project with a lease turns `[devlock] take_origin` on, the driver
# takes a moved origin and sweeps the result before it takes the lease, and
# again while it waits. Real git, with a real origin and a real flock.

def leased_slice(tmp, config=None):
    """`real_code_slice` for a project with a lease, `test_phase` and
    `take_origin` on, or with `config`, and no doc phase: a run ends at its
    Acceptance, which pushes."""
    slice_dir, repo, other = real_code_slice(tmp, push=True)
    (repo / ".aiworkflowrc").write_text(
        rc(doc=False, devlock=True, take_origin=True) if config is None
        else config)
    sh(repo, "commit", "-qam", "a lease and a test phase")
    sh(repo, "push", "-q", "origin", "main")
    sh(other, "pull", "-q")
    (Path(tmp) / "specs" / "scripts").mkdir()
    return slice_dir, repo, other


@contextlib.contextmanager
def lease_held_elsewhere(slice_dir):
    """Another slice's hold on the lease, its holder note beside it; yields
    the call that lets it go."""
    scripts = slice_dir.parent.parent / "scripts"
    fd = os.open(scripts / ".devlock.lock", os.O_RDWR | os.O_CREAT, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    (scripts / "dev-holder").write_text("session: someone else\n")
    try:
        yield lambda: fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


class LeasedLoop(FetchingLoop):
    """FetchingLoop that notes, per sweep, the head it ran on and whether the
    lease was held; `in_sweep` has a call to make inside sweep `n`."""

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.swept = []       # (sweep, the code repo's head, lease held)
        self.in_sweep = {}
        self.fetched = []     # whether the lease was held, per fetch

    def _fetch_origin(self, root):
        self.fetched.append(self.devlock.held)
        super()._fetch_origin(root)

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        n = self.state["sweep_runs"]
        if verb == "lint":
            self.swept.append((n, sh(root, "rev-parse", "HEAD"),
                               self.devlock.held))
            if n in self.in_sweep:
                self.in_sweep[n]()
        return super()._run_sweep_cmd(root, component, verb, out_dir,
                                      component_dir)


def pushes_main(loop):
    """An acceptance round's effect: what the slice committed reaches
    origin."""
    sh(loop.repo_root, "push", "-q", "origin", "main")


def leased_script(*also, test=(pushes_main,)):
    """One phase, its review and a clean acceptance round; `also` runs in the
    reviewer's session, after the full run it was handed."""
    def reviews(loop):
        for step in also:
            step()

    def tests(loop):
        for step in test:
            step(loop)

    return [(*V["exec_done"], cuts_and_commits({})),
            (*V["review_signoff"], reviews), (*V["test_clean"], tests)]


def agent_prompt(r, nth=0):
    """The nth acceptance round's dispatch."""
    return [p for role, p in r.prompts if role == "test-agent"][nth]


@contextlib.contextmanager
def slept_clock(loop, *steps):
    """The loop's sleeps move the clock and nothing else: `time.monotonic` is
    ahead by what it slept, and the nth sleep makes `steps`' nth call."""
    real, skew, todo = time.monotonic, [0.0], list(steps)

    def sleep(seconds):
        loop.sleeps.append(seconds)
        skew[0] += seconds
        if todo:
            (todo.pop(0) or (lambda: None))()

    loop._sleep = sleep
    with patched(time, monotonic=lambda: real() + skew[0]):
        yield


def test_a_moved_origin_is_taken_and_swept_before_the_lease_and_the_agent_told():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []
        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n")),
            lambda: tips.append(pushed(other, "src/two.py", "two = 2\n"))),
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        tip = tips[-1]
        head = sh(repo, "rev-parse", "main")
        # the slice's phase over origin's tip, pushed as it was swept
        assert sh(repo, "rev-parse", "main~1") == tip
        assert sh(repo, "rev-parse", "origin/main") == head
        assert [(n, sha == head, held) for n, sha, held in r.swept] == [
            (1, False, False), (2, True, False)], (
            "swept again, on what was pushed, before the lease was taken")
        # origin's commits may have changed what the repo installs
        assert [cwd for _, cwd, _ in r.setup_runs] == [repo.resolve()] * 2
        [row] = load_state(slice_dir)["test_origin"]
        assert row == {"round": 1, "repo": str(repo), "base": "main",
                       "origin": tip, "own": 1, "behind": 2,
                       "how": "rebased", "head": head, "sweep": 2}
        assert (f"- {repo}: origin/main had moved on by 2 commit(s), and "
                "before this session the driver rebased main onto origin/main "
                f"at `{tip[:12]}` and ran the gate sweep below on the "
                "result, so the rebase there and the gate after it that your "
                "procedure doc orders are owed only where origin has moved "
                "since.") in flat(agent_prompt(r))
        assert not any("before this session the driver" in p
                       for role, p in r.prompts if role != "test-agent")
        log = (slice_dir / "log.txt").read_text()
        assert ("[origin] main and origin/main had diverged in repo (1 "
                "commit(s) local, 2 on origin) — main rebased onto "
                "origin/main, ") in log
        assert log.index("[origin] main and") < log.index(
            "devlock ACQUIRED")


def test_an_origin_that_stood_still_costs_no_sweep_and_no_word():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = leased_slice(tmp)
        r = LeasedLoop(slice_dir, leased_script(), repo_root=repo)
        assert run_to_exit(r) == 0
        assert [n for n, *_ in r.swept] == [1]
        assert "test_origin" not in load_state(slice_dir)
        assert "origin/main" not in agent_prompt(r)


def test_with_the_switch_off_a_moved_origin_is_the_test_agents_alone():
    """As before there was a switch: no fetch before the round's own, no
    take, no setup or sweep again, no key and not a word in the dispatch, and
    a wait that polls and nothing else, however long."""
    if shutil.which("git") is None:
        return
    for config, leased in ((rc(doc=False, devlock=True), True),
                           (rc(doc=False), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp, config)
            seen = {}

            def moves(repo=repo, other=other, seen=seen):
                seen["was"] = sh(repo, "rev-parse", "main")
                seen["loop"].fetched.clear()
                pushed(other, "src/one.py", "one = 1\n")

            def rebases(loop, repo=repo, seen=seen):
                seen["head"] = sh(repo, "rev-parse", "main")
                seen["fetched"] = list(loop.fetched)
                sh(repo, "rebase", "-q", "origin/main")

            r = seen["loop"] = LeasedLoop(slice_dir, leased_script(
                moves, test=(rebases, pushes_main)), repo_root=repo)
            polls = 3 * loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL
            with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                    r, *[None] * (polls - 1), lets_go):
                assert run_to_exit(r) == 0
            assert seen["head"] == seen["was"], config
            assert seen["fetched"] == [leased], "the round's own, one repo"
            assert r.sleeps == [loop_locks.DEVLOCK_POLL] * (
                polls if leased else 0)
            assert [n for n, *_ in r.swept] == [1]
            assert len(r.setup_runs) == 1
            assert "test_origin" not in load_state(slice_dir)
            assert "origin/main" not in agent_prompt(r)


def test_a_conflict_before_the_test_phase_is_left_whole_and_the_agent_told_why():
    """Both sides rewrote the runbook: the rebase is aborted, base and tree
    as they were, nothing is swept again, and the dispatch says the rebase is
    the agent's."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        seen = {}

        def writes(loop):
            (repo / "docs" / "runbook.md").write_text("restart: the slice\n")
            sh(repo, "commit", "-qam", "P1: the runbook")

        def looks(loop):
            seen["head"] = sh(repo, "rev-parse", "HEAD")
            seen["branch"] = sh(repo, "rev-parse", "--abbrev-ref", "HEAD")
            seen["dirty"] = sh(repo, "status", "--porcelain")
            sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")

        script = leased_script(
            lambda: seen.update(
                was=sh(repo, "rev-parse", "main"),
                tip=pushed(other, "docs/runbook.md", "restart: theirs\n")),
            test=(looks, pushes_main))
        script[0] = (*V["exec_done"], writes)
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert (seen["head"], seen["branch"], seen["dirty"]) \
            == (seen["was"], "main", "")
        assert [n for n, *_ in r.swept] == [1]
        [row] = load_state(slice_dir)["test_origin"]
        why = ("git's rebase did not finish, and the tree stands as it did "
               "(CONFLICT (content): Merge conflict in docs/runbook.md)")
        assert row == {"round": 1, "repo": str(repo), "base": "main",
                       "origin": seen["tip"], "own": 1, "behind": 1,
                       "how": "left", "head": seen["was"], "why": why}
        assert (f"- {repo}: origin/main holds 1 commit(s) the local main "
                f"lacks, up to `{seen['tip'][:12]}`, and the driver left them "
                f"out: {why}. The rebase there that your procedure doc orders "
                "is yours, and so is the gate after it.") \
            in flat(agent_prompt(r))


def origin_loop(slice_dir, repo, *more, loop=FetchingLoop):
    """A loop at Acceptance's door over the code repo, and the repos in
    `more`: their bases on record, nothing else run."""
    r = loop(slice_dir, [], repo_root=repo)
    r.project_dirs = {PROJECT: repo}
    r.state = {"phases": {}, "bases": {str(root): "main"
                                       for root in (repo, *more)}}
    return r


def test_migrations_on_both_sides_leave_the_base_before_anything_moves():
    """A test agent renumbers the slice's then, which the driver cannot. One
    side's alone are no collision, and that origin is taken."""
    if shutil.which("git") is None:
        return
    for mine, theirs, taken in (
            ("db/versions/0023_mine.py", "db/versions/0023_theirs.py", False),
            ("src/mine.py", "db/versions/0023_theirs.py", True),
            ("db/versions/0023_mine.py", "src/theirs.py", True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            with open(repo / ".aiworkflowrc", "a") as rc_file:
                rc_file.write(MIGRATIONS_RC)
            sh(repo, "commit", "-qam", "migrations named")
            sh(repo, "push", "-q", "origin", "main")
            sh(other, "pull", "-q")
            was = local_commit(repo, mine)
            tip = pushed(other, theirs, "revision = '0023'\n")
            r = origin_loop(slice_dir, repo)
            assert r._take_test_origin() is taken, (mine, theirs)
            [row] = r.state["test_origin"]
            if taken:
                assert row["how"] == "rebased"
                assert sh(repo, "rev-parse", "main~1") == tip
                continue
            assert sh(repo, "rev-parse", "main") == was
            assert sh(repo, "reflog", "main", "--format=%gs").splitlines()[0] \
                == f"commit: local: {mine}", "nothing moved it and back"
            assert (row["how"], row["why"]) == (
                "left", f"both sides add migrations, origin {theirs} and the "
                        f"slice {mine}")
            assert f"not moved: both sides add migrations, origin {theirs}" \
                in (slice_dir / "log.txt").read_text()


def test_the_take_before_the_test_phase_passes_over_what_no_push_will_carry():
    """A repo the plan holds, one with no commit of its own, a spec repo with
    an origin of its own that moved: untouched, and none is on record. And
    a project that does not push has the switch off, whatever it says."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        specs_other = with_origin(tmp, specs)
        r = origin_loop(slice_dir, repo, specs)
        before = sh(repo, "rev-parse", "main")
        pushed(other, "src/one.py", "one = 1\n")
        pushed(specs_other, "notes.md", "elsewhere\n")
        spec_commit = local_commit(specs, "mine.md")
        assert r._take_test_origin() is False      # nothing of its own
        assert sh(repo, "rev-parse", "main") == before
        mine = local_commit(repo, "src/local.py")
        plan = slice_dir / "plan.md"
        text = plan.read_text()
        plan.write_text(text + f"\n## Push holds\n\n- {PROJECT} — prd rolls "
                               "on this push\n")
        assert r._take_test_origin() is False      # held
        assert sh(repo, "rev-parse", "main") == mine
        assert sh(specs, "rev-parse", "main") == spec_commit
        assert "test_origin" not in r.state and not r.setup_runs
        plan.write_text(text)
        assert r._take_test_origin() is True
        assert r._takes_origin() is True
        (repo / ".aiworkflowrc").write_text(
            rc(doc=False, push=False, devlock=True, take_origin=True))
        assert origin_loop(slice_dir, repo)._takes_origin() is False


def test_a_shared_repos_base_is_merged_with_origin_before_the_test_phase():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        local = local_commit(repo, "src/local.py")
        tip = pushed(other, "src/one.py", "one = 1\n")
        r = origin_loop(slice_dir, repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {repo.resolve()}):
            assert r._take_test_origin() is True
        assert sh(repo, "rev-parse", "main^1", "main^2").splitlines() \
            == [local, tip]
        assert sh(repo, "log", "-1", "--format=%s", "main") \
            == "slice 074: merge origin/main before the push"
        # a repo no sweep covers still owes its own gate
        r.state["gate_sweep"] = {"commits": {}}
        assert ("before this session the driver merged origin/main into main "
                f"at `{tip[:12]}`, so the rebase there that your procedure "
                "doc orders is owed only where origin has moved since; no "
                "gate sweep covers that repo, so its gate is still yours.") \
            in flat(r._test_origin_line(1))


def test_an_abort_that_does_not_put_the_base_back_stops_the_run():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        was = sh(repo, "rev-parse", "main")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        inner = r.git
        r.git = lambda *args, **kw: ("" if "--abort" in args
                                     else inner(*args, **kw))
        try:
            r._take_test_origin()
        except Bailout as e:
            assert e.reason == "blocked"
            assert f"put main back at {was} there" in e.details
        else:
            raise AssertionError("went on over a base half taken")
        # a phase's start goes on, as it does with the switch off
        sh(repo, "rebase", "--abort")
        assert r._sync_base("1", repo, "main") is None


def test_a_fetch_that_fails_before_the_test_phase_leaves_the_refs_it_has():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        local_commit(repo, "src/local.py")
        tip = pushed(other, "src/one.py", "one = 1\n")
        sh(repo, "fetch", "-q")
        pushed(other, "src/two.py", "two = 2\n")
        r = origin_loop(slice_dir, repo)

        def no_network(root):
            raise Bailout("protocol_failure", details="git fetch origin "
                                                      "failed:\nno route")

        r._fetch_origin = no_network
        assert r._take_test_origin() is True
        assert sh(repo, "rev-parse", "main~1") == tip
        assert ("[origin] not fetched in repo, the refs it has "
                "stand — git fetch origin failed: no route") \
            in (slice_dir / "log.txt").read_text()


def test_the_wait_for_the_lease_takes_each_origin_that_moves_and_sweeps_it():
    """Origin moves before the wait and once in it. The second is met at the
    next look, DEVLOCK_WORK_EVERY on, and swept while the other slice still
    holds the lease, which is taken as that sweep ends."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []
        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n"))),
            repo_root=repo)
        with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                r, lambda: tips.append(
                    pushed(other, "src/two.py", "two = 2\n"))):
            r.in_sweep[3] = lets_go
            assert run_to_exit(r) == 0
        polls = loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL
        assert r.sleeps == [loop_locks.DEVLOCK_POLL] * polls, (
            "no sleep between the sweep's end and the lease")
        head = sh(repo, "rev-parse", "main")
        assert sh(repo, "rev-parse", "main~1") == tips[1]
        assert [(n, held) for n, _, held in r.swept] == [
            (1, False), (2, False), (3, False)]
        assert r.swept[2][1] == head
        rows = load_state(slice_dir)["test_origin"]
        assert [(row["origin"], row["own"], row["behind"], row["sweep"])
                for row in rows] == [(tips[0], 1, 1, 2), (tips[1], 1, 1, 3)]
        # one sentence a repo: where it stands now
        prompt = flat(agent_prompt(r))
        assert prompt.count("before this session the driver") == 1
        assert f"at `{tips[1][:12]}` and ran the gate sweep below" in prompt


def test_a_base_left_in_the_wait_is_not_tried_again_on_the_same_commits():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        assert not r._take_test_origin() and not r._take_test_origin()
        log = (slice_dir / "log.txt").read_text()
        assert log.count("not moved") == 1
        assert len(r.state["test_origin"]) == 1
        # a resume tries it, and has nothing to add to the record
        again = origin_loop(slice_dir, repo)
        again.state = r.state
        assert not again._take_test_origin()
        assert (slice_dir / "log.txt").read_text().count("not moved") == 2
        assert len(r.state["test_origin"]) == 1
        # origin moving is another try: it took its line back, and is taken
        tip = pushed(other, "docs/runbook.md", "restart: by hand\n")
        assert r._take_test_origin()
        assert [(row["how"], row["behind"]) for row in r.state["test_origin"]] \
            == [("left", 1), ("rebased", 2)]
        assert sh(repo, "rev-parse", "main~1") == tip


def test_a_halt_stops_the_run_before_an_origin_is_taken():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            halt_file(tmp) as halt:
        slice_dir, repo, other = leased_slice(tmp)
        was = local_commit(repo, "src/local.py")
        r = origin_loop(slice_dir, repo)
        halt.touch()
        assert r._take_test_origin() is False    # nothing to take, no stop
        pushed(other, "src/one.py", "one = 1\n")
        try:
            r._take_test_origin()
        except Halted as e:
            assert e.where == "before taking origin"
        else:
            raise AssertionError("took origin over the halt")
        assert sh(repo, "rev-parse", "main") == was


def test_a_red_on_a_taken_origin_is_routed_before_the_lease_over_a_stop_too():
    """The sweep on the taken head goes red while another slice holds the
    lease: nobody waits for it, and no acceptance round is handed the red. The
    run is killed as the test-fixer is to have it, and the resume gives it the
    red of that record, with no second take; then the sweep on its commit, and
    the lease."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []

        def killed(*args):
            raise KeyboardInterrupt

        def fixes(loop):
            loop.sweep_reds.clear()
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "the test follows origin")

        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n")))[:2],
            repo_root=repo)
        r._sweep_fixer_prompt = killed
        r.in_sweep[2] = lambda: r.sweep_reds.add((PROJECT, "test"))
        with lease_held_elsewhere(slice_dir), slept_clock(r), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        assert not r.script and r.sleeps == []
        state = load_state(slice_dir)
        [row] = state["test_origin"]
        assert (row["origin"], row["sweep"]) == (tips[0], 2)
        assert state["gate_sweep"]["outcome"] == "red"

        r2 = LeasedLoop(slice_dir, [
            ("test-fixer", {"outcome": "clean", "summary": "followed it"},
             fixes), (*V["test_clean"], pushes_main)],
                        resume=True, repo_root=repo,
                        sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == ["test-fixer",
                                                     "test-agent"]
        assert [(n, held) for n, _, held in r2.swept] == [(3, False)]
        assert load_state(slice_dir)["test_origin"] == [row]
        prompt = agent_prompt(r2)
        assert f"{PROJECT} test → GREEN" in prompt
        assert "before this session the driver rebased main onto" \
            in flat(prompt)


def test_a_red_met_in_the_wait_for_the_lease_ends_the_wait():
    """Origin moves once more while another slice holds the lease, and breaks
    a suite. Its fixer needs no lease, so it has the red at once and not when
    that slice lets go, up to hours on; then the wait begins again."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        held = []

        def fixes(loop):
            held.append(loop.devlock.held)
            loop.sweep_reds.clear()
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "the test follows origin")
            lets_go()

        script = leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))
        script.insert(2, ("test-fixer", {"outcome": "clean",
                                         "summary": "followed it"}, fixes))
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        r.in_sweep[3] = lambda: r.sweep_reds.add((PROJECT, "test"))
        with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                r, lambda: pushed(other, "src/two.py", "two = 2\n")):
            assert run_to_exit(r) == 0
        assert r.sleeps == [loop_locks.DEVLOCK_POLL] * (
            loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL)
        assert held == [False]
        assert [role for role, *_ in r.spawned][2:] == ["test-fixer",
                                                        "test-agent"]
        assert [(n, was) for n, _, was in r.swept] == [
            (n, False) for n in (1, 2, 3, 4)]


def green_run_over(r, *repos):
    """A green full run on record over `repos` as they stand."""
    r.state.update(history=[], sweep_runs=1, gate_sweep={
        "run": 1, "outcome": "green", "green": True, "results": [],
        "commits": {str(root): sh(root, "rev-parse", "HEAD")
                    for root in repos}})


def test_origin_taken_into_a_repo_the_full_run_never_had_has_it_made_again():
    """A phase after the green run was the first to touch the sibling, so the
    run has no commit of it. Origin's commits there reach the push through
    the suites as they do anywhere."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = leased_slice(tmp)
        sib = Path(tmp) / "Sibling"
        (sib / ".kubecoder").mkdir(parents=True)
        (sib / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
        sh(sib, "init", "-q", "-b", "main")
        sh(sib, "add", "-A")
        sh(sib, "commit", "-qm", "init")
        other = with_origin(tmp, sib)
        r = origin_loop(slice_dir, repo, sib, loop=LeasedLoop)
        green_run_over(r, repo)
        assert r._full_run_for_push() and not r.swept, "it stands"
        local_commit(sib, "chart.yaml")
        pushed(other, "theirs.yaml", "theirs\n")
        assert r._take_test_origin() is True
        assert r._full_run_for_push()
        assert [(n, head) for n, head, _ in r.swept] == [
            (2, sh(sib, "rev-parse", "HEAD"))], "the sibling alone"
        assert set(r.state["gate_sweep"]["commits"]) == {str(repo), str(sib)}
        # a repo with no manifest has nothing for a run to cover
        shutil.rmtree(sib / ".kubecoder")
        r.state["gate_sweep"]["origin_since"] = [str(sib)]
        assert r._full_run_for_push() and len(r.swept) == 1


def test_a_run_made_again_for_origin_covers_the_repos_it_came_into():
    """Any other repo's rows, commit and trees stand as the run before had
    them, a red one the driver noted among them; so do the greens a later gate
    recorded there, which that repo's next gate takes. Of a run that held a
    red still, nothing stands."""
    if shutil.which("git") is None:
        return
    for red in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, _ = leased_slice(tmp)
            sib = Path(tmp) / "Sibling"
            (sib / ".kubecoder").mkdir(parents=True)
            (sib / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
            sh(sib, "init", "-q", "-b", "main")
            sh(sib, "add", "-A")
            sh(sib, "commit", "-qm", "init")
            other = with_origin(tmp, sib)
            r = origin_loop(slice_dir, repo, sib, loop=LeasedLoop)
            r.state.update(history=[], run_phase="delivery")
            heads = r._sweep_heads([repo, sib])
            with contextlib.redirect_stdout(io.StringIO()):
                first = r._run_gate_sweep([repo, sib], heads)
                # what a gate since had green, on a tree of its own
                local_commit(repo, "src/fix.py")
                tree, argv = r._tree_now(repo), component_argv(PROJECT)
                r._note_greens(repo, tree, [(argv, "green", "log")],
                               "delivery-gate r1")
                if red:
                    first["results"][0].update(outcome="red", verb="lint")
                local_commit(sib, "chart.yaml")
                pushed(other, "theirs.yaml", "theirs\n")
                assert r._take_test_origin()
                r.swept.clear()
                assert r._full_run_for_push()
            again = r.state["gate_sweep"]
            ran = {str(sib), str(repo)} if red else {str(sib)}
            assert {head for _, head, _ in r.swept} == {
                sh(root, "rev-parse", "HEAD") for root in ran}
            assert again["run"] == 2
            assert r.state["run_phase"] == "delivery", "the wait's own"
            if red:
                assert "since" not in again
                continue
            assert again["commits"] == {
                str(repo): heads[str(repo)],
                str(sib): sh(sib, "rev-parse", "HEAD")}
            assert again["since"] == {str(repo.resolve()): 1}
            assert [row for row in again["results"]
                    if row["repo"] == str(repo)] == [
                row for row in first["results"] if row["repo"] == str(repo)]
            found = next(r._since_sweep(
                str(repo.resolve()), PROJECT, "test",
                r._green_rows(str(repo.resolve()), PROJECT, "test")))
            assert found[0] == tree and found[1]["run"] == "delivery-gate r1"


def test_the_commit_before_the_slice_is_on_origins_side_once_it_is_taken():
    """Held against the one its first phase was cut from, a red origin's
    commits brought would be the slice's own (review of W2)."""
    if shutil.which("git") is None:
        return
    for before, merged in ((False, False), (True, False), (False, True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            if before:          # one of the operator's own, never pushed
                local_commit(repo, "src/older.py")
            start = sh(repo, "rev-parse", "main")
            mine = local_commit(repo, "src/slice.py")
            r = origin_loop(slice_dir, repo)
            r.state["phases"] = {"1": {"status": "merged", "landed": {
                "root": str(repo), "base": start, "head": mine}}}
            assert r._slice_start(repo) == start
            tip = pushed(other, "src/one.py", "one = 1\n")
            r._works_in_worktree = lambda root, merged=merged: merged
            assert r._take_test_origin()
            now = r._slice_start(repo)
            assert now == (sh(repo, "rev-parse", "main~1") if before else tip)
            names = sh(repo, "ls-tree", "-r", "--name-only", now).split()
            assert "src/one.py" in names and "src/slice.py" not in names
            assert ("src/older.py" in names) is before
            assert r._starts_line().count(now) == 1
            # once the slice is on origin, no later commit there is without it
            sh(repo, "push", "-q", "origin", "main")
            local_commit(repo, "src/more.py")
            sh(other, "pull", "-q", "--rebase")
            pushed(other, "src/two.py", "two = 2\n")
            assert r._take_test_origin()
            assert r._slice_start(repo) == now


def test_origins_mark_is_on_record_before_the_base_moves():
    """Taken before the lease or at a phase's start, rebased or
    fast-forwarded: the full run is owed again, over a stop the moment git is
    done too, and is not where git left the base."""
    if shutil.which("git") is None:
        return
    for own, take in (
            (True, lambda r, repo: r._take_test_origin()),
            (True, lambda r, repo: r._sync_base("2", repo, "main")),
            (False, lambda r, repo: r._sync_base("2", repo, "main"))):
        for stopped in (False, True):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                slice_dir, repo, other = leased_slice(tmp)
                if own:
                    local_commit(repo, "src/local.py")
                tip = pushed(other, "src/one.py", "one = 1\n")
                sh(repo, "fetch", "-q")
                r = origin_loop(slice_dir, repo)
                green_run_over(r, repo)
                attempt = r._git_attempt

                def killed(*args, attempt=attempt, **kw):
                    attempt(*args, **kw)
                    raise KeyboardInterrupt
                if stopped:
                    r._git_attempt = killed
                with contextlib.suppress(KeyboardInterrupt):
                    take(r, repo)
                assert sh(repo, "rev-parse", "main~1" if own else "main") \
                    == tip
                assert load_state(slice_dir)["gate_sweep"]["origin_since"] \
                    == [str(repo)], (own, stopped)
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        green_run_over(r, repo)
        assert r._take_test_origin() is False
        assert "origin_since" not in load_state(slice_dir)["gate_sweep"]
        # nor at a phase's start over a file the fast-forward would overwrite
        sh(repo, "reset", "-q", "--hard", "main~1")
        (repo / "docs" / "runbook.md").write_text("restart: uncommitted\n")
        r._sync_base("2", repo, "main")
        assert "origin_since" not in load_state(slice_dir)["gate_sweep"]


def test_a_stop_between_the_take_and_its_sweep_is_swept_by_the_resume():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)

        def interrupts():
            raise KeyboardInterrupt

        r = LeasedLoop(slice_dir, leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))[:2],
            repo_root=repo)
        r.in_sweep[2] = interrupts
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        assert load_state(slice_dir)["test_origin"][0]["sweep"] is None

        r2 = LeasedLoop(slice_dir, [(*V["test_clean"], pushes_main)],
                        resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [n for n, *_ in r2.swept] == [3]
        assert load_state(slice_dir)["test_origin"][0]["sweep"] == 3
        assert "before this session the driver" in flat(agent_prompt(r2))


def test_a_findings_re_entry_takes_origin_again_and_is_told_of_that_alone():
    """What moved since is taken in and run before the push of the finding's
    phase, and before the lease that push takes."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        seen = {}

        def fixes(loop):
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "P2: the fix")

        def moves(loop):
            seen["was"] = sh(repo, "rev-parse", "main")
            pushed(other, "src/two.py", "two = 2\n")

        def second_round(loop):
            seen["head"] = sh(repo, "rev-parse", "main")
            pushes_main(loop)

        script = leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))[:2] + [
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("2", "The gap")),
            (*V["exec_done"], fixes), (*V["review_signoff"], moves),
            (*V["test_clean"], second_round)]
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert seen["head"] != seen["was"]
        rows = load_state(slice_dir)["test_origin"]
        assert [row["round"] for row in rows] == [1, 2]
        assert r.swept[-1] == (3, seen["head"], False), "the lease is free"
        first, second = (flat(agent_prompt(r, n)) for n in (0, 1))
        assert f"at `{rows[0]['origin'][:12]}`" in first
        assert f"at `{rows[1]['origin'][:12]}`" in second
        assert rows[0]["origin"][:12] not in second


def test_a_reattached_test_round_keeps_the_trees_its_session_works_in():
    """A driver that died under a test-agent session: the resume waits for
    that session under the lease, and takes nothing under it. A round that
    never got one is dispatched fresh, under the number it banked, and is
    told."""
    if shutil.which("git") is None:
        return
    for session in ("sess-1", None):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            holder = Path(tmp) / "specs" / "scripts" / "dev-holder"

            def stops(loop, slice_dir=slice_dir, session=session):
                loop.state["in_flight"] = {
                    "phase": None, "role": "test-agent", "round": 1,
                    "verdict_path": str(slice_dir
                                        / "test_phase_result_r1.json"),
                    "session": session, "started_at": "t"}
                loop._save_state()
                raise KeyboardInterrupt

            r = FetchingLoop(slice_dir, [
                (*V["exec_done"], cuts_and_commits({})), V["review_signoff"],
                (*V["test_clean"], stops)], repo_root=repo)
            assert run_to_exit(r) == 130
            pushed(other, "src/one.py", "one = 1\n")
            held = []
            r = FetchingLoop(slice_dir, [
                (*V["test_clean"], lambda loop, held=held, holder=holder,
                 repo=repo: (held.append(holder.exists()), sh(
                     repo, "pull", "-q", "--rebase"),
                     sh(repo, "push", "-q")))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script and held == [True]
            assert [s[4] for s in r.spawned] == [session]
            state = load_state(slice_dir)
            assert state["test_rounds"] == 1
            assert [row["round"] for row in state.get("test_origin") or []] \
                == ([] if session else [1])


def test_the_agent_is_told_nothing_a_hand_has_changed_since():
    """A base left for a conflict, then rebased by hand while the run stood
    stopped: no rebase is owed, and none is said to be."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        was = sh(repo, "rev-parse", "main")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        r.state["gate_sweep"] = {"commits": {str(repo): was}}
        assert not r._take_test_origin()
        assert "the driver left them" in flat(r._test_origin_line(1))
        sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")
        assert r._test_origin_line(1) == ""


# -- the verdict check: every criterion has its verdict before the push -------
#
# Before the push check the driver reads verification.json for a verdict on
# every criterion (`_assert_verdicts`), after the acceptance round that goes on
# to it. One nudge to that session, then the run stops `unverified`.

def test_a_clean_test_round_is_nudged_once_for_its_missing_verdicts_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        write_criteria(slice_dir, PASSED, PASSED, {},
                       {"owed_after": "../HelmCharts"})
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role, **kw):
            nudges.append((prompt, session_id, label, role, kw))
            if "have no verdict" in prompt:   # the session records them
                data = json.loads(r.verification_path.read_text())
                data["items"][2].update(PASSED)
                data["items"][3].update(verdict="owed",
                                        rationale="The offline half is shown.")
                r.verification_path.write_text(json.dumps(data))
            else:                             # and pushes
                r.fake_git.unpushed.clear()

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 2
        prompt, session_id, label, role, kw = nudges[0]
        assert (session_id, label, role) == ("sess-test", "[acceptance]",
                                             "test-agent")
        assert kw == {"timeout": driver_config.TIMEOUTS["test-agent"]}
        assert prompt == VERDICTS_NUDGE_PROMPT.format(
            verification_path=slice_dir / "verification.json",
            gaps="- V03: no verdict\n- V04: no verdict")
        assert ("This is the one nudge: a criterion still without its verdict "
                "after it stops the run.") in flat(prompt)
        assert "is not on origin" in nudges[1][0], "the push check after it"
        log = (slice_dir / "log.txt").read_text()
        assert ("[acceptance] criteria without a verdict the driver accepts: "
                "V03: no verdict; V04: no verdict") in log
        assert ("[acceptance] every criterion in verification.json has its "
                "verdict (3 pass, 1 owed)") in log


def test_criteria_still_without_a_verdict_stop_the_run_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        write_criteria(slice_dir, PASSED, {},
                       {"verdict": "pass", "rationale": "It works."})
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []
        r._nudge = lambda prompt, *a, **kw: nudges.append(prompt)
        assert run_to_exit(r) == 3
        assert len(nudges) == 1 and "have no verdict" in nudges[0]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unverified" and bail["question"] is False
        assert bail["details"] == (
            "acceptance left criteria in verification.json without a "
            "verdict the driver accepts after a nudge — V02: no verdict; V03: "
            "`pass` with no evidence. A criterion takes `pass` or `fail` with "
            "a rationale and evidence, or `owed` with `owed_after` and a "
            "rationale. The resume runs acceptance again.")
        log = (slice_dir / "log.txt").read_text()
        assert "unpushed work" not in log, "the push check never ran"
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        # The resume runs acceptance again, and its round goes on.
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], records_verdicts)],
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert load_state(slice_dir)["test_rounds"] == 2


def test_a_test_round_that_appends_a_phase_is_not_checked_and_one_that_appends_none_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        write_criteria(slice_dir, {})
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "broken"},
                   append_phase("2", "Fix the flow")),
                  V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "findings",
                                  "summary": "sub-bar only"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        nudges = []

        def fake_nudge(prompt, *a, **kw):
            nudges.append(prompt)
            records_verdicts(r)

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert not r.script
        assert len(nudges) == 1 and "- V01: no verdict" in nudges[0]
        log = (slice_dir / "log.txt").read_text()
        assert log.index("appended no phase") < log.index(
            "[acceptance] criteria without a verdict")


def failed_round(slice_dir, repo, *then, answer="clean", correct=None):
    """A slice whose acceptance round answers `answer` over V02 ruled `fail`;
    the nudge does `correct(loop, verdict_path)`. Returns (the loop, the nudges
    as (prompt, session, label, role, kw))."""
    write_criteria(slice_dir, PASSED, FAILED,
                   {"owed_after": "../HelmCharts", "verdict": "owed",
                    "rationale": "The offline half is shown."})
    r = ScriptedLoop(slice_dir, [
        V["exec_done"], V["review_signoff"], V["doc_done"],
        ("test-agent", {"outcome": answer, "summary": "18 pass, 1 fail"}),
        *then], repo_root=repo)
    nudges = []

    def fake_nudge(prompt, cwd, session_id, label, role, **kw):
        nudges.append((prompt, session_id, label, role, kw))
        if correct:
            correct(r, slice_dir / "test_phase_result_r1.json")

    r._nudge = fake_nudge
    return r, nudges


def test_a_clean_test_round_over_a_failed_criterion_comes_back_as_findings():
    """AIWF-315, PilotApp slice 094: V04 and V20 were `fail` behind a
    `clean`, and the slice went on. The round's session is told to correct
    one or the other; the phase it appends re-enters the loop as any
    finding's does, spending a generation."""
    commit = {"repo": "/work/Specs", "sha": "a" * 40}

    def append(r, verdict_path):
        append_phase("2", "Count the message sent again")(r)
        verdict_path.write_text(json.dumps({
            "outcome": "findings", "summary": "V02 is short",
            "why": "V02 fails on a message sent again", "commits": [commit]}))

    for answer in ("clean", "findings"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, nudges = failed_round(
                slice_dir, repo, V["exec_done"], V["review_signoff"],
                *VERDICT_TAIL, answer=answer, correct=append)
            assert run_to_exit(r) == 0 and not r.script
            [(prompt, session_id, label, role, kw)] = nudges
            assert (session_id, label, role) == (
                "sess-test", "[acceptance]", "test-agent")
            assert kw == {"timeout": driver_config.TIMEOUTS["test-agent"]}
            assert prompt == FAILED_CRITERIA_NUDGE_PROMPT.format(
                verification_path=slice_dir / "verification.json",
                plan_path=slice_dir / "plan.md",
                verdict_path=slice_dir / "test_phase_result_r1.json",
                failed="- V02: A first message sent again is not counted.")
            state = load_state(slice_dir)
            assert state["generation"] == 1 and state["test_rounds"] == 2
            assert state["phases"]["2"]["status"] == "merged"
            assert whys(state)["acceptance-2"] == "V02 fails on a message sent again"
            row = next(h for h in state["history"]
                       if h["role"] == "test-agent")
            assert (row["outcome"], row["summary"],
                    row["failed_criteria"]) == (
                "findings", "V02 is short", ["V02"])
            assert state["base_dispatches"][0]["commits"] == [commit]
            log = (slice_dir / "log.txt").read_text()
            assert ("[acceptance] a clean pass over failed criteria is "
                    "refused: V02") in log
            assert ("[acceptance] the failed criteria come back as P2") in log


def test_a_failed_criterion_whose_verdict_was_wrong_goes_on_as_clean():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, nudges = failed_round(slice_dir, repo,
                                 correct=lambda r, _: records_verdicts(r))
        assert run_to_exit(r) == 0 and not r.script
        assert len(nudges) == 1
        state = load_state(slice_dir)
        assert state["test_rounds"] == 1 and state["generation"] == 0
        assert ("[acceptance] no criterion is ruled `fail` after the nudge "
                "(3 pass)") in (slice_dir / "log.txt").read_text()


def test_a_criterion_still_failed_after_the_nudge_stops_the_run_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, nudges = failed_round(slice_dir, repo)
        r.fake_git.unpushed[str(repo)] = "1"
        assert run_to_exit(r) == 3
        assert len(nudges) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unverified" and bail["question"] is False
        assert bail["details"] == (
            "acceptance handed back a clean pass over criteria without a "
            "passing verdict after a nudge — V02: `fail`, A first message "
            "sent again is not counted. A failed criterion is a finding, "
            "which becomes a phase, or its verdict is wrong; a ruling in the "
            "plan that accepts what it fails on rewords the criterion. The "
            "resume runs acceptance again.")
        assert load_state(slice_dir)["run_phase"] == "acceptance"
        assert "unpushed work" not in (
            slice_dir / "log.txt").read_text(), "the push check never ran"
        try:       # no session to nudge: no second word to wait for
            r._settle_failed(None, slice_dir / "test_phase_result_r1.json", 1,
                             {}, {"outcome": "clean"})
            raise AssertionError("went on")
        except Bailout as e:
            assert "; no session to nudge — V02: `fail`" in e.details
        assert len(nudges) == 1
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], records_verdicts)],
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["test_rounds"] == 2


def test_a_nudge_over_a_failed_criterion_may_answer_with_a_stop_or_a_gap():
    """An `action` or a `blocked` stops the run as a first answer's would; a
    verdict corrected into one the driver does not accept is no way out."""
    def answers(outcome):
        return lambda r, path: path.write_text(json.dumps(
            {"outcome": outcome, "summary": "log in on the dev stage"}))

    def unproven(r, _):
        write_criteria(r.slice_dir, PASSED,
                       dict(FAILED, verdict="owed"), PASSED)

    for correct, code, reason in ((answers("action"), 4, "run_action"),
                                  (answers("blocked"), 3, "blocked"),
                                  (unproven, 3, "unverified")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, _ = failed_round(slice_dir, repo, correct=correct)
            assert run_to_exit(r) == code, reason
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == reason
            if reason == "unverified":
                assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_the_test_phase_is_told_a_criterion_it_fails_becomes_a_phase():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = flat(next(p for role, p in r.prompts
                           if role == "test-agent"))
        assert ("A criterion the slice falls short of clears it in every "
                "generation, whether or not a phase delivered its work: the "
                "driver takes no clean pass over a criterion ruled `fail`."
                ) in prompt


# -- the push check: every repo the slice touched is on its origin ------------
#
# Nothing in the driver pushes a code phase — `_run_phase` ff-merges locally
# in whichever repo the phase targeted — so the push is Acceptance's, per
# its procedure doc. A reviewed-but-unpushed sibling commit never reaches the
# deploy it was meant for (one run's dev roll crash-looped that way), so the
# driver checks once Acceptance is over.

def test_unpushed_sibling_is_nudged_back_to_the_test_session():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append((session_id, prompt))
            r.fake_git.unpushed.clear()   # the nudged session pushes

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1
        session_id, prompt = nudges[0]
        assert session_id == "sess-test", "the test agent's own session"
        assert str(sib) in prompt and "1 commit(s)" in prompt
        assert "Do not start other work" in prompt
        # the check probed the sibling, not just the invoking repo
        assert any(str(root) == str(sib) and c[0] == "rev-list"
                   for root, c in r.fake_git.calls)


def test_still_unpushed_past_the_cap_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "3"
        nudges = []
        r._nudge = lambda *a, **kw: nudges.append(a)
        assert run_to_exit(r) == 3
        cap = driver_config.PUSH_NUDGE_CAP
        assert len(nudges) == cap
        # each nudge says which it is of the cap, and what follows it
        for n, (prompt, *_) in enumerate(nudges, 1):
            assert (f"This is push nudge {n} of {cap}: work still unpushed "
                    "after the last one stops the run.") in flat(prompt), n
        # and the test agent's own dispatch said so before it reported
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert (f"{flat(PUSH_CHECK_LINE.format(cap=cap))}"
                in test_prompt)
        assert ("A repo that does not is nudged back to this session, at "
                f"most {cap} times; still unpushed after the last nudge, the "
                "run stops.") in test_prompt
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unpushed" and bail["question"] is False
        assert str(sib) in bail["details"] and "3 commit(s)" in bail["details"]
        assert load_state(slice_dir)["run_phase"] == "acceptance"
        assert not r.fake_git.mutations("push")


def test_a_repo_with_no_origin_branch_at_all_counts_as_unpushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.no_origin.add(str(sib))
        prompts = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            prompts.append(prompt)
            r.fake_git.no_origin.clear()

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(prompts) == 1 and "no origin/main at all" in prompts[0]


def test_push_check_skips_the_spec_repo():
    """The spec repo's commits are the slice's own record — the run pushes
    them itself (`_push_spec`) and nothing deploys from them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        specs = specs_phase(slice_dir, tmp)
        r.fake_git.unpushed[str(specs)] = "4"
        r._nudge = lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("the spec repo must not be push-checked"))
        assert run_to_exit(r) == 0
        # never probed against origin (it is still fetched at phase start,
        # like any target repo the driver points an agent at, and the merge
        # still measures the branch against its LOCAL base)
        assert not [c for root, c in r.fake_git.calls
                    if c[0] == "rev-list" and str(root) == str(specs)
                    and any(a.startswith("origin/") for a in c)]


def test_clean_test_phase_checks_the_invoking_repo_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "2"
        r._nudge = lambda *a, **kw: None
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unpushed" and str(repo) in bail["details"]


# -- the doc phase: its prompt and its diff -----------------------------------

def test_doc_phase_prompt_states_diff_files_digest_verbs_and_doc():
    """The doc-writer's dispatch carries the driver's deterministic facts:
    the diff on disk per repo, a section per merged phase (stat, then that
    phase's own diff, over the range the phase landed — never the base
    branch, and never HEAD, which is the doc branch), the whole-plan digest
    with every done-record, the close-out verbs' argument shapes, and the
    branch it works on."""
    def done_record(loop):
        loop.plan_path.write_text(
            loop.plan_path.read_text().rstrip("\n")
            + "\n\n**Done (P1).** Shipped the thing; the flag is `--x`.\n")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "slice.md").write_text("# S\n\nnot the writer's\n")
        script = [(*V["exec_done"], done_record), V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
                           "@@ -1 +1 @@\n-x\n+y")
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "doc-plan.md" in prompt
        assert "phase/074-docs" in prompt
        assert "Never push" in prompt
        # the diff file: stat on top, then the diff, over P1's landed range
        diff_file = slice_dir / "doc_phase" / "repo.diff"
        text = diff_file.read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n")
        assert text.index(" a.py | 2 +-") < text.index("diff --git a/a.py")
        assert (f"- {repo}: {diff_file} (P1: "
                "1 file changed, 1 insertion(+), 1 deletion(-))") in prompt
        assert [c for _, c in r.fake_git.calls
                if c[:2] == ("diff", "base123..abc123")]
        assert not [c for _, c in r.fake_git.calls if c[0] == "diff"
                    and any("main" in a or "HEAD" in a for a in c)]
        # the whole-plan digest, with the done-record and not the intent
        assert "# Orientation digest — the whole slice" in prompt
        assert "**Done (P1).** Shipped the thing" in prompt
        assert "not the writer's" not in prompt
        assert "slice.md is not your input" in prompt
        # the close-out verbs' argument shapes, from the tool's own parser,
        # once each — all in the dispatch line
        assert prompt.count("close_out.py append <close-out.md> --kind {") == 1
        assert "--consequence: what an operator or user experiences" in prompt
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        # where the repo stood before the slice, for a test-fixer's measure
        starts = STARTS_LINE.format(
            rows=STARTS_ROW.format(root=repo, sha="base123"))
        assert f"- {line}\n{starts}- Work on branch" in prompt
        assert "The other verbs" not in prompt
        assert prompt.count("close_out.py note <close-out.md> <id> --by BY") == 1
        assert prompt.count("close_out.py strike <close-out.md> <id>") == 1
        assert "close_out.py strike <close-out.md> <id> --reason REASON" in prompt
        assert ("--reason: why — resolved/refuted names the commit and the "
                "re-run") in prompt
        # the report is rendered, never written by hand: no Summary, no Focus
        assert "Focus" not in prompt and "Summary" not in prompt


def test_doc_phase_prompt_gives_the_spec_check_over_the_writers_own_files():
    """AIWF-249: the doc-writer edits the spec repo on its base branch in the
    shared tree, beside other runs' files and this run's own record. Its
    dispatch names the spec check over the files it changed, against the
    spec repo's HEAD as the writer found it — recorded in the phase's state
    at the first dispatch, and kept by a resume."""
    tool = plugin_install.TOOLS_DIR / "spec_check.py"

    def command(specs, sha):
        return (f"`python3 {tool} --base {sha} {specs} --paths "
                "<each file you changed there>`")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.refs[str(specs)] = {"main": "spechead1"}
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert command(specs, "spechead1") in prompt
        assert f"A doc edit in the spec repo, {specs}, is checked" in prompt
        assert load_state(slice_dir)["doc_phase"]["spec_base"] == "spechead1"

    # A resume into the writer keeps the base the first dispatch recorded,
    # though the spec repo's HEAD moved since.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        state = load_state(slice_dir)
        state["doc_phase"].update(spec_base="spechead1")
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        r.fake_git.refs[str(specs)] = {"main": "spechead2"}
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert command(specs, "spechead1") in prompt
        assert "spechead2" not in prompt
        assert load_state(slice_dir)["doc_phase"]["spec_base"] == "spechead1"


def test_doc_phase_diff_rows_name_unchanged_repos_without_a_file():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {repo}: no changes (P1)" in prompt
        # the folder's own .gitignore, and no diff file
        assert [f.name for f in (slice_dir / "doc_phase").iterdir()] == [
            ".gitignore"]


def test_doc_diffs_are_per_repo_and_hold_the_specs_slices_tree_out():
    """A slice landing in two repos gets a file per repo, each named after
    the phase that landed there — and in the specs repo the `slices/` tree is
    held out, so the driver's own run record and every parallel session's
    stay out of the shipped diff."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Code")
            + "\n" + phase_section("2", "Contract", specs_as_target(tmp)))
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert sorted(f.name for f in out_dir.glob("*.diff")) == [
            "repo.diff", "specs.diff"]
        assert (out_dir / "repo.diff").read_text().startswith(
            f"{repo} — P1: git diff base123..abc123\n")
        assert (out_dir / "specs.diff").read_text().startswith(
            f"{specs} — P2: git diff base123..abc123\n")
        specs_diffs = [c for root, c in r.fake_git.calls
                       if c[0] == "diff" and str(root) == str(specs)]
        assert specs_diffs, "the specs repo's diff was never read"
        assert all(":(exclude)slices" in c for c in specs_diffs)
        # the exclusion is scoped to the repo that holds the slice folder
        assert all("--" not in c for root, c in r.fake_git.calls
                   if c[0] == "diff" and str(root) == str(repo))
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {repo}: {out_dir / 'repo.diff'} (P1: " in prompt
        assert f"- {specs}: {out_dir / 'specs.diff'} (P2: " in prompt


def test_doc_diff_file_carries_a_section_per_phase_in_merge_order():
    """Two phases in one repo share a file — a section each, in the order
    they merged, because the ranges are not contiguous once another lane's
    merges sit between them. The row names both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert [f.name for f in out_dir.glob("*.diff")] == ["repo.diff"]
        text = (out_dir / "repo.diff").read_text()
        assert text.index("— P1: git diff") < text.index("— P2: git diff")
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("(P1: 1 file changed, 1 insertion(+), 1 deletion(-); "
                "P2: 1 file changed, 1 insertion(+), 1 deletion(-))") in prompt


def test_doc_diffs_hold_a_phases_never_print_paths_out():
    """A phase's `Never print:` paths are held out of the doc phase's diff
    file as they are out of the slice review's, and the row says so: until
    0.10.147 the doc-writer alone was handed those files in full."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[(
            "1", "Keys", PROJECT, False,
            "Never print: secrets/ca.yaml, `keys/x.pem`\n")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        assert (slice_dir / "doc_phase" / "repo.diff").exists()
        excludes = (":(exclude)secrets/ca.yaml", ":(exclude)keys/x.pem")
        diffs = [c for root, c in r.fake_git.calls
                 if c[0] == "diff" and "base123..abc123" in c[1:3]
                 and str(root) == str(repo)]
        assert diffs, "the landed range was never diffed"
        assert all(c[-2:] == excludes for c in diffs), diffs
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("held out of it, because plan.md marks them never to print: "
                "`secrets/ca.yaml`, `keys/x.pem`.") in " ".join(prompt.split())


def test_a_merged_phase_without_a_landed_range_is_named_in_the_rows():
    """A phase merged under a plugin before 0.9.16, or in the crash window
    between the ff-merge and the record, has no range to diff — after a
    fast-forward the pre-merge base sha is unrecoverable. The driver says so
    in the dispatch rather than inventing a range."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = {
            "slice": "074_test_slice", "created_at": "t",
            "orchestrator": None, "run_phase": "docs", "tail": 2,
            "bases": {str(repo): "main"}, "known_phases": ["1"],
            "phases": {"1": {"status": "merged", "stage": None,
                             "branch": None, "target": PROJECT,
                             "executor_rounds": 1, "gate_fix_rounds": 0,
                             "review_rounds": 1, "gate_runs": 1,
                             "gate_green_commit": "abc123",
                             "gate_green_log": "x",
                             "reviewed_head": "abc123"}},
            "generation": 0, "test_rounds": 0,
            "in_flight": None, "history": [],
            "wrap_up": NO_WRAP_UP, "doc_phase": doc_run(),
        }
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "- P1: merged with no range on record" in prompt
        assert not [c for _, c in r.fake_git.calls if c[0] == "diff"]
        assert not list((slice_dir / "doc_phase").glob("*.diff"))


# -- a phase's commits outside its Target in the doc diff (AIWF-67) -----------
#
# Ansible slice 057's P6 and P7 each corrected a runbook in /work/Ansible, the
# repo P3 landed in, and listed the commit in their `Review:` ledgers beside
# commits in /work/scratch/TerraformState, which no phase targets. Ansible's
# doc diff carried P3's section alone: the corrections were on the doc branch
# and went undocumented.

def test_a_ledgers_commits_join_the_doc_diff_after_the_landed_sections():
    """Slice 057's shape: P1 lands in the repo, and so does P2, whose ledger
    gained a commit there, one in a clone no phase targets, the first again
    under a path inside the repo, and one P1's range already carries. A
    pair the ledger held when P2 began is not P2's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Roles", PROJECT, True),
            ("2", "Runbook", PROJECT, True, "Review: ledger.md\n")])
        tf = Path(tmp) / "scratch" / "TerraformState"
        tf.mkdir(parents=True)
        roles = repo / "roles"
        roles.mkdir()
        (slice_dir / "ledger.md").write_text(ledger(
            ("Old", "/work/scratch/Old", SHA_B2),
            ("Ansible", str(repo), SHA_A),
            ("TerraformState", str(tf), SHA_B),
            ("Ansible", str(roles), SHA_A),
            ("Ansible", str(repo), SHA_C)))
        doc_phase_resume(slice_dir, repo, {
            "1": landed_in(repo, "base123", "abc123"),
            "2": {**landed_in(repo, "abc123", "def456"),
                  "review_set_start": [["/work/scratch/Old", SHA_B2]],
                  "review_set_ambiguous_start": []}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo), str(roles): str(repo),
                       str(tf): str(tf)}
        g.parents = {SHA_A: "a1" * 20, SHA_B: "b1" * 20, SHA_C: "c1" * 20}
        # P1's range carries SHA_C: its head reaches it, its base does not
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diffs = [one_line_diff(name)
                   for name in ("p1.py", "p2.py", "runbook.md", "main.tf")]
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert sorted(f.name for f in out_dir.glob("*.diff")) == [
            "TerraformState.diff", "repo.diff"]
        text = (out_dir / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123",
            f"{repo} — P2: git diff abc123..def456",
            f"{repo} — P2, ledger ledger.md: git diff a1a1a1a1a1a1.."
            f"{SHA_A[:12]}"]
        assert text.endswith(f"{SHA_A[:12]}\n\n{g.stat}\n\n"
                             + one_line_diff("runbook.md") + "\n")
        assert (out_dir / "TerraformState.diff").read_text() == (
            f"{tf} — P2, ledger ledger.md: git diff b1b1b1b1b1b1.."
            f"{SHA_B[:12]}\n\n{g.stat}\n\n" + one_line_diff("main.tf") + "\n")
        # the pair from before P2 and the commit P1's range carries are
        # diffed nowhere
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            SHA_B2 in a or SHA_C in a for a in c)]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {out_dir / 'repo.diff'} (P1: {LEDGER_SUMMARY}; "
                f"P2: {LEDGER_SUMMARY}; P2 ledger {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n"
                f"- {tf}: {out_dir / 'TerraformState.diff'} (P2 ledger "
                f"{SHA_B[:12]}: {LEDGER_SUMMARY}) — no phase's Target: "
                "nothing pushes a doc edit there, so a doc this needs goes in "
                "the close-out report\n- The plan is") in prompt
        assert "/work/scratch/Old" not in prompt


def test_ledger_lines_the_driver_cannot_diff_are_named_and_in_no_file():
    """A gained line naming a path that is no checkout (missing, or a plain
    directory), a commit its clone does not have, a root commit, or more
    than one commit is a row of its own after the phases' rows — P2 merged
    with no range on record, and its ledger is read all the same. A line
    naming two commits the ledger held when P2 began is not P2's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Roles", PROJECT, True),
            ("2", "Runbook", PROJECT, True, "Review: ledger.md\n")])
        gone, plain = Path(tmp) / "gone", Path(tmp) / "plain"
        plain.mkdir()
        (slice_dir / "ledger.md").write_text(
            ledger(("Gone", str(gone), SHA_A), ("Plain", str(plain), SHA_A),
                   ("Ansible", str(repo), SHA_B),
                   ("Ansible", str(repo), SHA_C))
            + bump_row(str(repo), SHA_B2, SHA_A)
            + bump_row("/work/scratch/Old", SHA_B, SHA_B2))
        doc_phase_resume(slice_dir, repo, {
            "1": landed_in(repo, "base123", "abc123"),
            "2": {"review_set_start": [], "review_set_ambiguous_start": [
                ["/work/scratch/Old", [SHA_B, SHA_B2]]]}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo), str(plain): ""}
        g.parents = {SHA_A: "a1" * 20}   # SHA_C has none: a root commit
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        tail = "so its changes are not in the files above"
        assert (f"- {repo}: {slice_dir / 'doc_phase' / 'repo.diff'} (P1: "
                f"{LEDGER_SUMMARY})\n"
                "- P2: merged with no range on record (an earlier plugin "
                "version, a resume past a crash at its merge, or its commits "
                "rewritten by hand) — its changes are not in the files "
                "above\n"
                f"- P2: {gone} {SHA_A} in ledger.md — not a git checkout, "
                f"{tail}\n"
                f"- P2: {plain} {SHA_A} in ledger.md — not a git checkout, "
                f"{tail}\n"
                f"- P2: {repo} {SHA_B} in ledger.md — no such commit there, "
                f"{tail}\n"
                f"- P2: {repo} {SHA_C} in ledger.md — a root commit, with no "
                f"parent to diff against, {tail}\n"
                f"- P2: ledger.md names more than one commit for {repo} on one "
                f"line ({SHA_B2}, {SHA_A}) — the driver cannot tell which is "
                "the phase's, so none of them is in the files above\n"
                "- The plan is") in prompt
        assert "/work/scratch/Old" not in prompt
        assert [f.name for f in (slice_dir / "doc_phase").glob("*.diff")] == [
            "repo.diff"]
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert text.count(f"{repo} — ") == 1
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            sha in a for a in c for sha in (SHA_A, SHA_B, SHA_C, SHA_B2))]
        log = (slice_dir / "log.txt").read_text()
        assert (f"doc phase: P2 ledger ledger.md: {gone} {SHA_A} — not a git "
                "checkout; its changes are not in the diff files\n") in log
        assert (f"doc phase: P2 ledger ledger.md: {repo} {SHA_C} — a root "
                "commit, with no parent to diff against; its changes are not "
                "in the diff files\n") in log
        assert (f"doc phase: P2 ledger ledger.md names more than one commit "
                f"for {repo} on one line ({SHA_B2}, {SHA_A}); none of them is "
                "in the diff files\n") in log


def test_a_ledger_section_is_redacted_over_its_commit_and_parent():
    """The redactor reads a ledger section's blobs at the commit's parent and
    at the commit itself. P1's own range came out empty, and the repo still
    gets a file for its ledger commit, and no `no changes` row."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Rotate", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("Ansible", str(repo), SHA_A)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        parent = "a1" * 20
        g.toplevels = {str(repo): str(repo)}
        g.parents = {SHA_A: parent}
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
        g.stats = {"base123..abc123": ""}
        g.stat = f" {SECRET_PATH} | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = diff
        g.blobs = {(parent, SECRET_PATH): old, (SHA_A, SECRET_PATH): new}
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        text = path.read_text()
        assert text.startswith(
            f"{repo} — P1, ledger ledger.md: git diff {parent[:12]}.."
            f"{SHA_A[:12]}\n\n {SECRET_PATH} | 2 +-\n")
        assert text.splitlines()[-3:] == [
            "-[Secret ca-key: 1 data line]", "+[Secret ca-key: 1 data line]",
            " [Secret ca-key: 1 data line]"]
        shows = [c for _, c in g.calls if c[0] == "show"]
        assert ("show", f"{parent}:{SECRET_PATH}") in shows
        assert ("show", f"{SHA_A}:{SECRET_PATH}") in shows
        assert_no_secret_on_disk(slice_dir)
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1 ledger {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt
        assert f"- {repo}: no changes" not in prompt
        assert (f"doc phase: 3 Secret data line(s) stubbed in {path}"
                in (slice_dir / "log.txt").read_text())


# -- the slice's own commits after its phases in the doc diff (AIWF-260/285) --
#
# PilotApp slice 066: a session at the tail committed a schema, docstring and
# OpenAPI reword straight on main. No phase's range and no ledger carried it,
# so the doc diff had no section for it and the doc-writer found it by
# `git log` (AIWF-260). The section that closes each file now credits a
# commit by the sha its maker reported, never by a range over the base
# (AIWF-285): in slice 072 other Pilot sessions committed to the shared spec
# tree inside the ranges of the run's own rounds, and in slice 069 the test
# round's rebase rewrote main under its own range.

SHA_OTHER = "0e" * 20


def with_state(slice_dir, **extra):
    """The resumed state `doc_phase_resume` wrote, with `extra` over it."""
    state = load_state(slice_dir)
    state.update(extra)
    (slice_dir / "state.json").write_text(json.dumps(state))


def test_only_the_commits_each_round_reported_are_credited_on_a_shared_base():
    """Slice 072's shape: another session commits on main while the full
    run's test-fixer works, and again while the acceptance round does. The
    fixer reports its commit in the repo, the acceptance round one there and
    one in the spec repo, and those are all the closing sections hold, the
    fixer's in the doc phase's first run and the acceptance round's in the one
    that follows its phase: what the other session put on main is in no
    section, and no range over the base is read for it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = str(loop_git.spec_root_for(slice_dir))

        def another_session(head):
            def effect(loop):
                loop.fake_git.head = head
                loop.sweep_reds.clear()
            return effect

        def appends(loop):
            another_session(SHA_C)(loop)
            append_phase("2", "The gap")(loop)

        tested = [*reported(specs, SHA_B2), *reported(repo, SHA_B)]
        script = [V["exec_done"],
                  ("test-fixer", {"outcome": "clean", "summary": "reworded",
                                  "commits": reported(repo, SHA_A)},
                   another_session(SHA_OTHER)), V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "a gap",
                                  "commits": tested}, appends),
                  V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         sweep_reds={(PROJECT, "test")})
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_B2)}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("x.py")
        assert run_to_exit(r) == 0 and not r.script
        assert [(rec["role"], rec["round"], rec.get("commits"))
                for rec in load_state(slice_dir)["base_dispatches"]] == [
            ("test-fixer", 1, reported(repo, SHA_A)),
            ("test-agent", 1, tested), ("test-agent", 2, None)]
        first, second = slice_dir / "doc_phase", slice_dir / "doc_phase/r2"
        for out_dir, own in (
                (first, (SHA_A, "the test-fixer on a full test run's red (r1)")),
                (second, (SHA_B, "the test agent (acceptance r1)"))):
            text = (out_dir / "repo.diff").read_text()
            assert [line for line in text.splitlines()
                    if line.startswith(f"{repo} — ")][1:] == [
                f"{repo} — {OWN}"]
            assert text.endswith(own_commits(repo, (*own, g.stat, g.diff)))
            assert text.count(", made by ") == 1
        assert not (first / "specs.diff").exists()
        assert (second / "specs.diff").read_text() == own_commits(
            specs, (SHA_B2, "the test agent (acceptance r1)", g.stat, g.diff))
        # the other session's commits are in no file, and no range over the
        # base was listed
        for path in first.rglob("*.diff"):
            for sha in (SHA_OTHER, SHA_C):
                assert f"commit {sha[:12]}" not in path.read_text()
        assert not [c for _, c in g.calls if c[0] == "rev-list"
                    and "--first-parent" in c]
        prompts = [p for role, p in r.prompts if role == "doc-writer"]
        assert (f"- {repo}: {first / 'repo.diff'} (P1: {LEDGER_SUMMARY}; "
                f"test-fixer r1 {SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                "- The plan is") in prompts[0]
        assert (f"- {repo}: {second / 'repo.diff'} (P2: {LEDGER_SUMMARY}; "
                f"acceptance r1 {SHA_B[:12]}: {LEDGER_SUMMARY})\n"
                f"- {specs}: {second / 'specs.diff'} (acceptance r1 "
                f"{SHA_B2[:12]}: {LEDGER_SUMMARY})\n- The plan is") \
            in prompts[1]
        assert ("this run is for P2, merged since. The files below carry that "
                "work, and the slice's own commits since the docs were last "
                "written.") in flat(prompts[1])


def test_the_sweep_fixers_commits_are_the_doc_diffs_and_none_taken_back():
    """In dispatch order, before the acceptance round that followed it, by the
    sha it reported; one the driver took back is credited nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "One", PROJECT, True)])
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1, "sweep": 1, "as": "clean",
             "repo": str(repo), "component": PROJECT,
             "commits": reported(repo, SHA_A)},
            {"role": "test-fixer", "round": 2, "sweep": 2, "as": "issues",
             "repo": str(repo), "component": "other", "commits": []},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_B)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True,
                         repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B)}
        stat = g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diffs = [one_line_diff(n) for n in ("p1.py", "fix.py", "c.py")]
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert text.endswith(own_commits(
            repo,
            (SHA_A, "the test-fixer on a full test run's red (r1)", stat,
             one_line_diff("fix.py")),
            (SHA_B, "the test agent (acceptance r1)", stat,
             one_line_diff("c.py"))))
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"; test-fixer r1 {SHA_A[:12]}: {LEDGER_SUMMARY}; " in prompt
        assert "test-fixer r2" not in prompt


def test_a_rebase_and_its_fixes_the_test_round_reported_close_the_file():
    """Slice 069's shape: the test round rebased main onto origin,
    rewriting the phases' and the test-fixer's commits, then committed
    the renumbering of the slice's migrations and two test fixes, and the
    round reported all three. They close the file after P1 — and so does
    the fixer's commit from before the rebase, which main no longer
    carries: a reported commit is held to no branch's history."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Migrations", PROJECT,
                                                   True)])
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1,
             "commits": reported(repo, SHA_A)},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_B, SHA_C, SHA_B2)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.head = "rebased1"   # main as the rebase left it, carrying none
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_C,
                                                   SHA_B2)}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        names = ("p1.py", "fixer.py", "renumber.py", "fix1.py", "fix2.py")
        g.diffs = [one_line_diff(name) for name in names]
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123", f"{repo} — {OWN}"]
        tested = "the test agent (acceptance r1)"
        assert text.endswith(own_commits(
            repo,
            (SHA_A, "the test-fixer on a full test run's red (r1)", g.stat,
             one_line_diff("fixer.py")),
            (SHA_B, tested, g.stat, one_line_diff("renumber.py")),
            (SHA_C, tested, g.stat, one_line_diff("fix1.py")),
            (SHA_B2, tested, g.stat, one_line_diff("fix2.py"))))
        log = (slice_dir / "log.txt").read_text()
        assert "rewritten" not in log and "not in the diff files" not in log


def test_the_slices_own_commits_are_one_section_closing_the_file():
    """After P1's landing and its ledger commit, one section closes the
    file: a block per reported commit in dispatch order, the full runs'
    test-fixers and the acceptance rounds as they came, and the dispatch row a
    summary per commit. A round that left no commit adds nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Schema", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("App", str(repo), SHA_D)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        with_state(slice_dir, base_dispatches=[
            {"role": role, "round": n, "commits": reported(repo, *shas)}
            for role, n, shas in (
                ("test-fixer", 1, (SHA_A,)), ("test-fixer", 2, ()),
                ("test-agent", 1, (SHA_B,)), ("test-fixer", 3, (SHA_B2,)),
                ("test-agent", 2, (SHA_C,)))])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_B2,
                                                   SHA_C, SHA_D)}
        stat = g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        names = ("p1.py", "ledger.py", "fixer.py", "tested.py", "again.py",
                 "late.py")
        g.diffs = [one_line_diff(name) for name in names]
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        assert path.read_text() == "\n".join([
            f"{repo} — P1: git diff base123..abc123\n\n{stat}\n\n"
            + one_line_diff("p1.py") + "\n",
            f"{repo} — P1, ledger ledger.md: git diff {'d4' * 6}.."
            f"{SHA_D[:12]}\n\n{stat}\n\n" + one_line_diff("ledger.py") + "\n",
            own_commits(
                repo,
                (SHA_A, "the test-fixer on a full test run's red (r1)", stat,
                 one_line_diff("fixer.py")),
                (SHA_B, "the test agent (acceptance r1)", stat,
                 one_line_diff("tested.py")),
                (SHA_B2, "the test-fixer on a full test run's red (r3)", stat,
                 one_line_diff("again.py")),
                (SHA_C, "the test agent (acceptance r2)", stat,
                 one_line_diff("late.py")))])
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; P1 ledger "
                f"{SHA_D[:12]}: {LEDGER_SUMMARY}; test-fixer r1 {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY}; acceptance r1 {SHA_B[:12]}: "
                f"{LEDGER_SUMMARY}; test-fixer r3 {SHA_B2[:12]}: "
                f"{LEDGER_SUMMARY}; acceptance r2 {SHA_C[:12]}: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt
        assert ("and, closing the file, a section for the slice's own commits "
                "after its phases: each commit the full test run's test-fixer, "
                "the wrap-up or a test-agent round made") in flat(prompt)


def test_a_reported_commit_a_phase_or_the_ledger_carries_is_not_repeated():
    """A reported commit P1's range carries, one the ledger lists, and one
    an earlier entry already named have their sections already: each is in
    the file once."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Schema", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("App", str(repo), SHA_D)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1,
             "commits": reported(repo, SHA_C, SHA_A)},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_D, SHA_A, SHA_B)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_C,
                                                   SHA_D)}
        # P1's range carries SHA_C: its head reaches it, its base does not
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith("commit ")] == [
            f"commit {SHA_A[:12]}, made by the test-fixer on a full test run's "
            f"red (r1): git diff {'96' * 6}..{SHA_A[:12]}",
            f"commit {SHA_B[:12]}, made by the test agent (acceptance r1): "
            f"git diff {'4e' * 6}..{SHA_B[:12]}"]
        diffs = [c for _, c in g.calls if c[0] == "diff"]
        assert not [c for c in diffs if any(SHA_C in a for a in c)]
        # the ledger's section and the first entry's block, a stat and a
        # diff each
        for sha in (SHA_D, SHA_A):
            read = [c for c in diffs
                    if any(a.endswith(f"..{sha}") for a in c)]
            assert [c[1].startswith("--stat") for c in read][:2] == [
                True, False]
            # the run's last look at what no review read takes the stat alone
            assert all(c[1].startswith("--stat") for c in read[2:])


def test_reported_commits_the_driver_cannot_credit_are_rows_and_no_section():
    """A merge commit, a sha the repo lacks, a root commit, a path that is
    no checkout and entries that name no repo and sha are a row each, after
    the repo's; so is a round whose verdict reported no list, and one with
    no `commits` on record — an older plugin's {before, after} record. The
    one readable commit closes the file."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Code", PROJECT,
                                                   True)])
        gone = Path(tmp) / "gone"
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        unreadable = [{"repo": str(repo)}, {"repo": str(repo), "sha": "HEAD"},
                      "abc"]
        with_state(slice_dir, base_dispatches=[
            {"role": "test-agent", "round": 1,
             "commits": [*reported(repo, SHA_B2, SHA_B, SHA_C),
                         *reported(gone, SHA_A), *unreadable,
                         *reported(repo, SHA_A)]},
            {"role": "test-fixer", "round": 1, "commits": None},
            {"role": "test-agent", "round": 2, "before": {str(repo): "0" * 40},
             "after": {str(repo): "1" * 40}}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {SHA_A: "96" * 20, SHA_B2: "25" * 20}   # SHA_C: a root
        g.merges.add(SHA_B2)
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        tail = "so its changes are not in the files above"
        lost = "any commit it made is not in the files above"
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; acceptance r1 "
                f"{SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                f"- acceptance r1: {repo} {SHA_B2} — a merge commit, whose diff "
                f"would carry the branch it brought in, {tail}\n"
                f"- acceptance r1: {repo} {SHA_B} — no such commit there, {tail}\n"
                f"- acceptance r1: {repo} {SHA_C} — a root commit, with no parent "
                f"to diff against, {tail}\n"
                f"- acceptance r1: {gone} {SHA_A} — not a git checkout, {tail}\n"
                + "".join(f"- acceptance r1: {json.dumps(entry)} — unreadable: not "
                          f"a repo's path and a commit's sha, {tail}\n"
                          for entry in unreadable)
                + f"- test-fixer r1: its verdict reported no `commits` list — "
                f"{lost}\n"
                "- acceptance r2: no commits on record (the round handed back "
                "no verdict, or an earlier plugin version recorded it) — "
                f"{lost}\n- The plan is") in prompt
        text = path.read_text()
        assert text.endswith(own_commits(
            repo, (SHA_A, "the test agent (acceptance r1)", g.stat,
                   g.diff)))
        assert text.count("commit ") == 1
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            sha in a for a in c for sha in (SHA_B, SHA_B2, SHA_C))]
        log = (slice_dir / "log.txt").read_text()
        assert (f"doc phase: acceptance r1: {repo} {SHA_B2} — a merge commit, "
                "whose diff would carry the branch it brought in; its changes "
                "are not in the diff files\n") in log
        assert ("doc phase: acceptance r2 has no commits on record — any "
                "commit it made is not in the diff files\n") in log
        assert ("doc phase: test-fixer r1's verdict reported no `commits` "
                "list — any commit it made is not in the diff files\n") in log


def test_a_reported_commit_only_to_slices_gets_no_section_and_no_row():
    """In the spec repo the `slices/` tree is held out of a reported
    commit's diff too: one that touched only the run's record comes out
    empty, and a repo whose reported commits all did gets no file and no
    row."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Code", PROJECT,
                                                   True)])
        specs = (Path(tmp) / "specs").resolve()
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir,
                   bases={str(repo): "main", str(specs): "main"},
                   base_dispatches=[{"role": "test-agent", "round": 1,
                                     "commits": reported(specs, SHA_A)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.parents = {SHA_A: "a1" * 20}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.stats = {f"{'a1' * 20}..{SHA_A}": ""}
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        assert [f.name for f in (slice_dir / "doc_phase").glob("*.diff")] == [
            "repo.diff"]
        assert ("diff", "--stat=100", f"{'a1' * 20}..{SHA_A}", "--", ".",
                ":(exclude)slices") in [c for _, c in g.calls]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {specs}" not in prompt and "test phase r1" not in prompt
        assert (f"- {repo}: {slice_dir / 'doc_phase' / 'repo.diff'} (P1: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt


def base_dispatch_slice(tmp):
    """A slice whose one phase lands in a sibling the test agent must push,
    the run's dispatch records read as each session sees them on disk."""
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    seen = []

    def moves(head):
        def effect(loop):
            seen.append(copy.deepcopy(
                load_state(slice_dir).get("base_dispatches")))
            loop.fake_git.head = head
        return effect
    return slice_dir, repo, sib, seen, moves


def test_a_base_dispatch_is_on_disk_before_its_session_with_no_commits():
    """An acceptance round's record is written before the session with no
    `commits`, and takes the commits its verdict reported — again from its
    verdict file once the push check's nudge is over, which the nudge told the
    session to add its own commit to."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib, seen, moves = base_dispatch_slice(tmp)
        first = reported(repo, SHA_A)
        tested = reported(sib, SHA_B)
        rebased = [*tested, *reported(sib, SHA_C)]
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "-",
                                  "commits": first},
                   lambda loop: (moves("tested1")(loop),
                                 append_phase("2", "More")(loop))),
                  V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "clean", "summary": "-",
                                  "commits": tested}, moves("tested2"))]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        verdict_path = slice_dir / "test_phase_result_r2.json"
        nudges = []

        def nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            verdict_path.write_text(json.dumps(
                {"outcome": "clean", "summary": "-", "commits": rebased}))
            r.fake_git.unpushed.clear()

        r._nudge = nudge
        assert run_to_exit(r) == 0
        one = {"role": "test-agent", "round": 1}
        assert seen[0] == [one]
        one["commits"] = first
        assert seen[1] == [one, {"role": "test-agent", "round": 2}]
        assert load_state(slice_dir)["base_dispatches"] == [
            one, {"role": "test-agent", "round": 2, "commits": rebased}]
        [prompt] = nudges
        assert ("Do not start other work. A commit this makes — a rebase's, a "
                "fix's — goes into `commits` in your verdict file, "
                f"{verdict_path}, as well.") in flat(prompt)


def test_a_base_dispatch_takes_a_bails_commits_and_none_at_an_interrupt():
    """A bail is the round's end: the commits its verdict reported are on
    record. An interrupt hands back no verdict, so an acceptance round the
    driver was stopped in before it heard a session keeps no `commits`, and the
    resume's round is a record of its own."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib, seen, moves = base_dispatch_slice(tmp)

        def stopped(loop):
            moves("tested1")(loop)
            raise KeyboardInterrupt

        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  (*V["test_clean"], stopped)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 130
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1}]

        blocked = ("test-agent", {"outcome": "blocked", "summary": "stuck",
                                  "commits": reported(sib, SHA_B)},
                   moves("tested2"))
        r = ScriptedLoop(slice_dir, [blocked], resume=True, repo_root=repo)
        r.fake_git.head = "tested1"
        assert run_to_exit(r) == 3
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1},
            {"role": "test-agent", "round": 2,
             "commits": reported(sib, SHA_B)}]


def test_a_reattached_test_round_keeps_one_record_and_takes_its_commits():
    """The interrupted acceptance round's record was written before its
    session: the reattach finds it by role and round, and it takes the commits
    the verdict the reattached session wrote reports."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "acceptance", test_rounds=1, base_dispatches=[
            {"role": "test-agent", "round": 1}], **green_sweep(repo))
        state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(slice_dir / "test_phase_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = SpawningLoop(slice_dir,
                         [("test-agent", {"outcome": "clean", "summary": "ok",
                                          "commits": reported(repo, SHA_A)},
                           fixer_commits("tested1"))],
                         resume=True, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert ("test-agent", "sess-crashed",
                driver_config.TIMEOUTS["test-agent"]) in r.session_resumes
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_A)}]


# -- the doc phase: its branch and its landing --------------------------------

def test_doc_phase_runs_on_branch_and_driver_lands_it():
    """Merged into the local base with no gate and no push, whatever the base
    has that origin lacks: it is ahead by the whole slice."""
    for config in (rc(), rc(push=False), rc(test=False, push=False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            ahead = []

            def on_its_branch(loop, ahead=ahead, repo=repo):
                ahead.append(loop.fake_git.branch_at[str(repo)])

            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"],
                (*V["doc_done"], on_its_branch), V["test_clean"]],
                repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert ahead == [DOCS]
            assert r.doc_gate_calls == []
            calls = [c for root, c in r.fake_git.calls if root == repo]
            cut = calls.index(("checkout", "-b", DOCS, "main"))
            assert calls[calls.index(("rebase", "main"), cut) + 1:][:4] == [
                ("rev-list", "--reverse", f"main..{DOCS}"),
                ("checkout", "main"), ("merge", "--ff-only", DOCS),
                ("branch", "-D", DOCS)]
            assert ("rebase", "origin/main") not in calls
            assert pushes(r) == []
            assert load_state(slice_dir)["doc_phase"]["stage"] == "done"


def test_a_doc_branch_that_does_not_rebase_onto_the_base_blocks():
    """A commit made on the base by hand while the run stood stopped at the
    landing, in the docs' way: the rebase is undone, and nothing merged."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.branches.add(DOCS)
        r.fake_git.fails.add(("rebase", "main"))
        try:
            r._land_doc_branch(doc_run("landing"), DOCS, "main")
        except Bailout as exc:
            assert exc.reason == "blocked"
            assert (f"the doc branch {DOCS} does not rebase cleanly onto "
                    "main") in exc.details
        else:
            raise AssertionError("a conflict must bail")
        assert [c for _, c in r.fake_git.mutations("rebase")] == [
            ("rebase", "main"), ("rebase", "--abort")]
        for verb in ("merge", "push"):
            assert not r.fake_git.mutations(verb), f"{verb} ran anyway"


def test_a_primary_left_dirty_at_the_docs_landing_stops_the_run():
    """Nothing is merged over work no commit holds. The resume, once it is
    gone, lands the docs that stand on their branch."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, doc_phase=doc_run(
            "landing", phases=["1"], session="sess-old"))
        for left, code in ((" M src/app.py", 3), ("", 0)):
            r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                             repo_root=repo)
            r.fake_git.branches.add(DOCS)
            r.fake_git.dirty_roots[str(repo)] = left
            assert run_to_exit(r) == code
            assert [c for _, c in r.fake_git.mutations("merge")] == (
                [] if left else [("merge", "--ff-only", DOCS)])
            if left:
                bail = json.loads((slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "protocol_failure"
                assert "worktree dirty at doc landing" in bail["details"]
                assert not r.spawned


def test_a_resume_at_the_doc_landing_goes_on_from_where_it_stood():
    """A stop on either side of the merge: the branch is landed, or is gone
    and was. No session writes the docs again, and Acceptance follows."""
    for standing in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            with_state(slice_dir, doc_phase=doc_run(
                "landing", phases=["1"], session="sess-old"))
            r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                             repo_root=repo)
            if standing:
                r.fake_git.branches.add(DOCS)
            assert run_to_exit(r) == 0 and not r.script
            assert [c for _, c in r.fake_git.mutations("merge")] == (
                [("merge", "--ff-only", DOCS)] if standing else [])
            assert not pushes(r)
            assert load_state(slice_dir)["doc_phase"]["stage"] == "done"


def test_an_interrupted_doc_writer_is_reattached_to_its_branch():
    """What it committed there stands: the branch is not cut again, and the
    run it is in keeps the phases it was handed. With no session to go back
    to, the branch is cut anew."""
    for session in ("sess-crashed", None):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            with_state(slice_dir, doc_phase=doc_run(
                phases=["1"], spec_base="s0"),
                in_flight={
                    "phase": None, "role": "doc-writer", "round": 1,
                    "verdict_path": str(slice_dir / "doc_phase_result.json"),
                    "session": session, "started_at": "t"} if session
                else None)
            r = SpawningLoop(slice_dir, [V["doc_done"], V["test_clean"]],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add(DOCS)
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script
            calls = [c for _, c in r.fake_git.calls]
            if session:
                assert ("doc-writer", "sess-crashed",
                        driver_config.TIMEOUTS["doc-writer"]) in r.session_resumes
                assert calls.index(("checkout", DOCS)) < calls.index(
                    ("merge", "--ff-only", DOCS))
                assert ("checkout", "-b", DOCS, "main") not in calls
                assert calls.count(("branch", "-D", DOCS)) == 1, "the landing"
            else:
                assert calls.index(("branch", "-D", DOCS)) < calls.index(
                    ("checkout", "-b", DOCS, "main"))
            assert load_state(slice_dir)["doc_phase"]["phases"] == ["1"]


def test_a_phase_a_stop_added_in_the_docs_has_a_run_of_them_of_its_own():
    """The run the stop fell in is finished before that phase runs: its
    session reattached, its verdict on disk taken, or its branch landed. The
    phase's own review and run of the docs follow."""
    for stage, session, wrote in (
            ("writer", "sess-crashed", False), ("writer", "sess-hung", True),
            ("writer", None, True), ("landing", None, False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                      ("2", "Added")])
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            verdict_path = slice_dir / "doc_phase_result.json"
            if wrote:
                verdict_path.write_text(json.dumps(V["doc_done"][1]))
            with_state(slice_dir, **green_sweep(repo), doc_phase=doc_run(
                stage, phases=["1"], spec_base="s0"), in_flight={
                    "phase": None, "role": "doc-writer", "round": 1,
                    "verdict_path": str(verdict_path),
                    "session": session, "started_at": "t"}
                if stage == "writer" else None)
            r = SpawningLoop(slice_dir, [
                *([V["doc_done"]] if stage == "writer" and not wrote else []),
                V["exec_done"], V["review_signoff"], *TAIL], resume=True,
                repo_root=repo)
            r.fake_git.branches.add(DOCS)
            landed = []
            r.announce = lambda text, r=r, landed=landed: landed.append(
                len(r.fake_git.mutations("merge"))) \
                if text.startswith("P2 code-writer") else None
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script, stage
            assert landed == [1], "the docs landed before the phase ran"
            ds = load_state(slice_dir)["doc_phase"]
            assert (ds["run"], ds["stage"], ds["phases"]) == (2, "done", ["2"])
            assert [run["phases"] for run in ds["earlier"]] == [["1"]]


def test_a_red_phase_is_in_the_docs_as_any_phase_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], FIXER_IN_SLICE, (*V["exec_done"], mends()),
            V["review_signoff"], *TAIL], repo_root=repo,
            sweep_reds={(PROJECT, "test")})
        r.fake_git.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        r.fake_git.diff = one_line_diff("a.py")
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert list(state["red_phases"]) == ["2"]
        assert state["doc_phase"]["phases"] == ["1", "2"]
        path = slice_dir / "doc_phase" / "repo.diff"
        assert [line.partition(": git diff")[0]
                for line in path.read_text().splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1", f"{repo} — P2"]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; "
                f"P2: {LEDGER_SUMMARY})\n") in prompt


def test_a_siblings_doc_commits_go_out_with_the_slices_own_push():
    """The doc branch exists in the primary repo only, so a doc edit in
    another repo of the slice is a commit on its base: the push check finds
    it with the rest of the slice's work there, and with `test_phase` off the
    driver's own push takes it."""
    for test in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            (repo / ".aiworkflowrc").write_text(rc(test=test))
            commits_there = (*V["doc_done"], lambda loop, sib=sib: (
                loop.fake_git.unpushed.update({str(sib): "2"})))
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], commits_there,
                V["test_clean"]], repo_root=repo)
            nudges = []

            def nudge(prompt, *a, r=r, nudges=nudges, **kw):
                nudges.append(prompt)
                r.fake_git.unpushed.clear()

            r._nudge = nudge
            assert run_to_exit(r) == 0 and not r.script
            if test:
                assert len(nudges) == 1 and f"{sib}" in nudges[0]
                assert "2 commit(s)" in nudges[0] and pushes(r) == []
            else:
                assert not nudges
                assert sorted(pushes(r)) == sorted([(str(repo), "main"),
                                                    (str(sib), "main")])
            # the writer was told where such an edit goes
            prompt = flat(next(p for role, p in r.prompts
                               if role == "doc-writer"))
            assert f"which is checked out in {repo} — the one repo" in prompt
            assert ("is committed on the base branch checked out there, never "
                    "on a new branch.") in prompt
            assert "Never push" in prompt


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

def documents(*edits, also=()):
    """A doc-writer's step: a commit per edit, (root, rel, text, subject),
    each reported in its verdict; then each of `also`, called with the
    loop."""
    verdict = {**V["doc_done"][1], "commits": []}

    def effect(loop):
        for root, *edit in edits:  # noqa: F402
            committing_in(root, *edit)(loop)
            verdict["commits"] += reported(root, sh(root, "rev-parse", "HEAD"))
        for step in also:
            step(loop)
    return "doc-writer", verdict, effect


def reworded(slice_dir):
    """The wrap-up's: the criterion worded as the plan has it."""
    path = slice_dir / "verification.json"
    path.write_text(path.read_text().replace("says 5", "says 6"))


def wraps_up(repo, sib, *also):
    """The wrap-up's session in the world: B1 fixed in each repo and struck,
    the criterion reworded, then each of `also`."""
    def effect(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up")
        reworded(loop.slice_dir)
        for step in also:
            step(loop)
    return (WRAP_DONE, committing_in(
        repo, "app.py", "app = 3\n", "B1: the page", committing_in(
            sib, "chart.yaml", "chart: 3\n", "B1: the chart", effect)))


def criterion(slice_dir):
    [item] = json.loads(
        (slice_dir / "verification.json").read_text())["items"]
    return item["description"]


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


def test_the_docs_run_again_for_what_merges_after_them():
    """The first run is handed every phase and the wrap-up's commits; the one
    behind a phase the acceptance round appended, that phase alone, with the
    commits of the run before it as context. The docs land locally each time,
    and the test agent finds the whole slice unpushed. No review reads the
    wrap-up's commits, and no line says that one owed it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        behind = []

        def tests(loop):
            behind.append([sh(root, "rev-list", "--count",
                              "origin/main..main") for root in (repo, sib)])

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib),
            documents((repo, "docs/app.md", "the app\n", "docs: the app"),
                      (sib, "docs/chart.md", "the chart\n",
                       "docs: the chart"),
                      (specs, "app.md", "ruled\n", "docs: the decision")),
            ("test-agent", {"outcome": "findings", "summary": "a gap",
                            "commits": []},
             lambda loop: (tests(loop), pushes_the_slice(repo, sib)(loop),
                           append_phase("3", "The gap")(loop))),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/gap.md", "the gap\n",
                                           "docs: the gap")),
            ("test-agent", {"outcome": "clean", "summary": "ok",
                            "commits": []},
             lambda loop: (tests(loop), pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.wrap_up_sessions) == 1
        # each commit on its base in the order the run made it, and nothing
        # on an origin until the test agent put it there
        assert real_log(repo) == [
            "docs: the gap", "P3: the gap", "docs: the app", "B1: the page",
            "P1: the app", "init"]
        assert real_log(sib) == ["docs: the chart", "B1: the chart",
                                 "P2: the chart", "init"]
        assert behind == [["3", "3"], ["2", "0"]]
        assert sh(repo, "branch", "--list", DOCS) == ""

        # the first run's files: the phases, and the wrap-up closing each
        docs = slice_dir / "doc_phase"
        fixed = {root: sh(root, "log", "--format=%H", "--grep=^B1:")
                 for root in (repo, sib)}
        for root, phase in ((repo, "P1"), (sib, "P2")):
            text = (docs / f"{root.name}.diff").read_text()
            assert [line.partition(": git diff")[0]
                    for line in text.splitlines()
                    if line.startswith((f"{root} — ", "commit "))] == [
                f"{root} — {phase}", f"{root} — {OWN}",
                f"commit {fixed[root][:12]}, made by the wrap-up"]
        first, second = (p for role, p in r.prompts if role == "doc-writer")
        assert f"; wrap-up {fixed[repo][:12]}: " in first
        assert first.startswith("The phases of slice 074_test_slice are "
                                "merged and reviewed, and nothing of it\n")
        assert "docs were written before" not in first
        # the second's, beside them: P3 and nothing else
        assert sorted(p.name for p in (docs / "r2").iterdir()) == ["repo.diff"]
        text = (docs / "r2" / "repo.diff").read_text()
        assert text.startswith(f"{repo} — P3: git diff ") and "gap = 0" in text
        assert OWN not in text and "app = 3" not in text
        assert (docs / ".gitignore").read_text() == "*\n"
        assert second.startswith("Phases of slice 074_test_slice merged after "
                                 "its docs were written, and are\nreviewed.")
        words = {repo: "app", sib: "chart", specs: "decision"}
        made = {root: sh(root, "log", "-1", "--format=%H",
                         f"--grep=^docs: the {word}")
                for root, word in words.items()}
        assert "this run is for P3, merged\n  since. " in second
        rows = "\n".join(f"  - {root}: {made[root][:12]} docs: the {word}"
                         for root, word in words.items())
        assert f"It committed:\n{rows}\n- The slice's shipped work" in second
        assert ("bring it up to date in every repo it committed in, as in one "
                "a diff row names") in flat(second)
        assert str(docs / "r2" / "repo.diff") in second
        assert f"{slice_dir / 'doc_phase_result.json'}." in first
        assert f"{slice_dir / 'doc_phase_result_r2.json'}." in second

        state = load_state(slice_dir)
        ds = state["doc_phase"]
        assert (ds["run"], ds["stage"], ds["phases"]) == (2, "done", ["3"])
        [before] = ds["earlier"]
        assert (before["run"], before["phases"]) == (1, ["1", "2"])
        assert before["commits"] == [{"repo": str(root), "sha": made[root]}
                                     for root in words]
        assert [c["sha"] for c in ds["commits"]] == [
            sh(repo, "log", "-1", "--format=%H", "--grep=^docs: the gap")]
        assert [(rec["role"], rec["commits"])
                for rec in state["base_dispatches"]] == [
            ("wrap-up", [{"repo": str(root), "sha": fixed[root]}
                         for root in (repo, sib)]),
            ("test-agent", []), ("test-agent", [])]
        # the wrap-up's commits are in no review's files, and named nowhere
        assert "made by the wrap-up" not in review_diff(slice_dir, 2)
        assert OWN_LINE not in flat(reviews_of(r)[1])
        assert unread_lines(slice_dir) == []
        assert criterion(slice_dir) == "The page says 6."


def test_a_phase_that_landed_nothing_has_the_docs_run_no_second_time():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             lambda loop: (pushes_the_slice(repo, sib)(loop),
                           append_phase("3", "Nothing to change")(loop))),
            V["exec_done"], V["review_signoff"], V["test_clean"]],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        landed = state["phases"]["3"]["landed"]
        assert landed["base"] == landed["head"]
        assert state["doc_phase"]["run"] == 1


def test_a_run_of_the_docs_is_credited_with_the_commits_it_reported():
    """Another session commits to the shared sibling while the docs are
    written: the next run is told of the writer's own commits alone. A
    verdict with no list credits what the doc branch held and nothing else,
    and the log says so; an entry that names no commit is logged too."""
    for lists in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)

            def elsewhere(loop, sib=sib):
                commit_file(sib, "other.txt", "theirs\n", "another session's")

            role, verdict, effect = documents(
                (repo, "docs/app.md", "the app\n", "docs: the app"),
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[elsewhere])
            verdict["commits"].append({"repo": str(sib), "sha": "HEAD"})
            r = RealGitLoop(slice_dir, [
                *(step[:2] for step in coded(repo, sib)),
                (role, verdict if lists else V["doc_done"][1], effect),
                ("test-agent", {"outcome": "findings", "summary": "a gap",
                                "commits": []}, append_phase("3", "The gap")),
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo)
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib: {
                    sib.resolve()}):
                assert run_to_exit(r) == 0 and not r.script
            assert "another session's" in real_log(sib)
            [before] = load_state(slice_dir)["doc_phase"]["earlier"]
            assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                    for c in before["commits"]] == [
                "docs: the app", *(["docs: the chart"] if lists else [])]
            second = [p for role, p in r.prompts if role == "doc-writer"][1]
            assert "another session's" not in second
            log = (slice_dir / "log.txt").read_text()
            if lists:
                assert ('the doc-writer reported {"repo": "' + str(sib)
                        + '", "sha": "HEAD"} — unreadable') in log
            else:
                assert ("doc phase: the doc-writer's verdict reported no "
                        "`commits` list — any commit it made outside "
                        f"{repo} is credited to nobody") in log


def test_a_question_in_the_docs_keeps_what_the_writer_committed_elsewhere():
    """Its doc branch is cut anew for the writer after the answer, so what it
    held there is nobody's. Its commit on the sibling's base stands."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp, config=rc(test=False,
                                                            push=False))
        asks_first = documents(
            (repo, "docs/app.md", "half\n", "docs: half the app"),
            (sib, "docs/chart.md", "the chart\n", "docs: the chart"))
        asks_first[1].update(outcome="question", summary="Which page?")
        r = RealGitLoop(slice_dir, [*coded(repo, sib), asks_first],
                        repo_root=repo)
        assert run_to_exit(r) == 4
        r2 = RealGitLoop(slice_dir, [documents(), VERDICT_TAIL[1]],
                         resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert real_log(repo) == ["P1: the app", "init"]
        assert load_state(slice_dir)["doc_phase"]["commits"] == reported(
            sib, sh(sib, "rev-parse", "HEAD"))


def test_a_kill_around_the_docs_merge_keeps_their_commits_on_record():
    """Merged, the branch has no range left to read them off; not yet merged,
    they are read again and on record once. Nor does the resume hold the
    writer to a sibling that went dirty over the stop: it had left that one
    clean."""
    for at, merged in ((("branch", "-D", DOCS), True),
                       (("merge", "--ff-only", DOCS), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            # the doc branch says what it holds, reported or not
            r = RealGitLoop(slice_dir, [*coded(repo, sib), documents(
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[committing_in(repo, "docs/app.md", "the app\n",
                                    "docs: the app")])], repo_root=repo)

            def git(*args, root=None, check=True, real=r.git, at=at):
                if args == at:
                    raise KeyboardInterrupt
                return real(*args, root=root, check=check)

            r.git = git
            assert run_to_exit(r) == 130
            assert (real_log(repo)[0] == "docs: the app") == merged
            (sib / "chart.yaml").write_text("by hand\n")
            r2 = RealGitLoop(slice_dir, [
                (*V["test_clean"], pushes_the_slice(repo, sib))], resume=True,
                repo_root=repo)
            assert run_to_exit(r2) == 0 and not r2.script
            assert real_log(repo)[0] == "docs: the app"
            assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                    for c in load_state(slice_dir)["doc_phase"]["commits"]] \
                == ["docs: the app", "docs: the chart"]


def test_a_phase_with_commits_in_its_ledger_alone_has_the_docs_run_again():
    """P3 lands nothing in its Target, and its `Review:` file gains a line
    for a commit in the sibling: the run after it holds that commit. So does
    a line naming two, which the driver cannot tell apart and found in the
    sibling's base itself. P4 landed nothing and added no line: no run is owed
    it, and none is handed it."""
    for twice in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            ledger = specs / "ledger.md"

            def adds(pid, title, ledger=ledger):
                def effect(loop):
                    append_phase(pid, title)(loop)
                    loop.plan_path.write_text(loop.plan_path.read_text()
                                              + f"\nReview: {ledger}\n")
                return effect

            def corrects(loop, sib=sib, specs=specs, ledger=ledger,
                         twice=twice):
                shas = []
                for n in range(2 if twice else 1):
                    commit_file(sib, "runbook.md", f"restart: {n}\n",
                                "P3: the runbook")
                    shas.append(sh(sib, "rev-parse", "HEAD"))
                commit_file(specs, "ledger.md",
                            f"- `{sib}` {' '.join(shas)}\n", "ledger")

            finds = ("test-agent", {"outcome": "findings", "summary": "a gap",
                                    "commits": []})
            r = RealGitLoop(slice_dir, [
                *coded(repo, sib), V["doc_done"],
                (*finds, adds("3", "The runbook")),
                (*V["exec_done"], corrects), V["review_signoff"],
                V["doc_done"], (*finds, adds("4", "Nothing to change")),
                V["exec_done"], V["review_signoff"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            for pid in ("3", "4"):
                landed = state["phases"][pid]["landed"]
                assert landed["base"] == landed["head"]
            ds = state["doc_phase"]
            assert (ds["run"], ds["phases"]) == (2, ["3"])
            second = [p for role, p in r.prompts if role == "doc-writer"][1]
            path = slice_dir / "doc_phase" / "r2" / "Sibling.diff"
            if twice:
                assert path.read_text().count("NO VERDICT NAMES") == 2
                assert "names more than one commit" not in second
            else:
                assert path.read_text().startswith(
                    f"{sib} — P3, ledger {ledger}: git diff ")
                assert f"- {sib}: {path} (P3 ledger " in second


def documented(tmp, leaves, before=None, shared=False):
    """The world with nothing for the wrap-up, `test_phase` off and no push,
    and a doc-writer that ends by doing `leaves` to the sibling; `before` is
    done to it as the review ends. Returns (slice, code repo, sibling, `go`),
    where `go` runs it, or resumes it over `script`, and returns the loop, its
    exit code and the nudges it sent, each of which only does `hears`."""
    slice_dir, repo, sib, _ = tail_world(tmp, config=rc(test=False,
                                                        push=False))
    close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="the test")
    [*phases, review] = coded(repo, sib)
    if shared:   # its phase works in a worktree, not where `coded` commits
        phases = [step[:2] for step in phases]
    if before:
        review = (*review, lambda loop: before(sib))

    def go(script=None, hears=None, **kw):
        r = RealGitLoop(slice_dir, [
            *phases, review, documents(
                (repo, "docs/app.md", "the app\n", "docs: the app"),
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[lambda loop: leaves(sib)]), VERDICT_TAIL[1]]
            if script is None else script, repo_root=repo, **kw)
        nudges = []

        def nudge(prompt, cwd, session, label, role, **kw):
            nudges.append((prompt, Path(cwd), session, role))
            if hears:
                hears(r)

        r._nudge = nudge
        with patched(kc_environment, shared_repo_dirs=lambda: (
                {sib.resolve()} if shared else set())):
            return r, run_to_exit(r), nudges

    return slice_dir, repo, sib, go


def half_a_page(root):
    (root / "chart.yaml").write_text("chart: 2 # half a page\n")


def test_a_sibling_the_doc_writer_left_dirty_is_put_to_it_and_then_stops_the_run():
    """One commit nudge, whose commit is the run's like any other the
    verdict reports. Still dirty after it, the run stops before the docs
    land, and the resume lands them with no second writer."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, half_a_page)

        def commits_it(loop):
            sh(sib, "commit", "-qam", "docs: the leftover")
            loop._doc_verdict_path(1).write_text(json.dumps({
                **V["doc_done"][1], "commits": reported(
                    sib, *sh(sib, "log", "-2", "--reverse",
                             "--format=%H").split())}))

        r, code, [(prompt, cwd, session, role)] = go(hears=commits_it)
        assert code == 0 and not r.script
        assert (cwd, session, role) == (sib, "sess-test", "doc-writer")
        assert f"uncommitted changes in the working tree {sib}." in prompt
        assert real_log(sib)[0] == "docs: the leftover"
        assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                for c in load_state(slice_dir)["doc_phase"]["commits"]] == [
            "docs: the app", "docs: the chart", "docs: the leftover"]

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, half_a_page)
        _, code, nudges = go()
        assert code == 3 and len(nudges) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert (f"doc-writer left uncommitted changes in {sib} after a commit "
                "nudge") in bail["details"]
        assert "docs: the app" not in real_log(repo)
        sh(sib, "checkout", "-q", "chart.yaml")
        r, code, nudges = go(VERDICT_TAIL[1:], resume=True)
        assert code == 0 and not nudges
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert real_log(repo)[0] == "docs: the app"


def test_a_sibling_the_doc_writer_left_on_a_branch_of_its_own_stops_the_run():
    """The commit there would go out with no push. Taken into the base, the
    resume lands the docs."""
    def branches(root):
        sh(root, "checkout", "-qb", "docs-of-mine")
        commit_file(root, "more.md", "more\n", "docs: more of the chart")

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, branches)
        _, code, nudges = go()
        assert code == 3 and not nudges
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert (f"the doc-writer left {sib} on docs-of-mine, not main"
                in bail["details"])
        assert "docs: the app" not in real_log(repo)
        sh(sib, "checkout", "-q", "main")
        sh(sib, "merge", "-q", "--ff-only", "docs-of-mine")
        r, code, _ = go(VERDICT_TAIL[1:], resume=True)
        assert code == 0
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert real_log(repo)[0] == "docs: the app"
        assert real_log(sib)[0] == "docs: more of the chart"


def ends_with(repos, *steps):
    """What a doc-writer of `documented` ends by doing in the code repo: each
    of `steps`, a git command's words, or a (file, subject) it commits."""
    def leaves(_):
        for step in steps:
            if isinstance(step, tuple):
                commit_file(repos[0], step[0], "more\n", step[1])
            else:
                sh(repos[0], *step.split())
    return leaves


def test_a_doc_writer_that_ends_off_its_branch_with_all_of_it_out_stops_nothing():
    """Back on the base, detached at its branch's tip, or with it merged into
    the base: all it committed is on a branch that goes out."""
    for steps in (["checkout -q main"], ["checkout -q --detach"],
                  ["checkout -qb docs-of-mine"],
                  ["checkout -q main", f"merge -q {DOCS}",
                   f"branch -qD {DOCS}"]):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            repos = []
            slice_dir, repo, sib, go = documented(tmp, ends_with(repos, *steps))
            repos.append(repo)
            r, code, nudges = go()
            assert code == 0 and not r.script and not nudges, steps
            assert real_log(repo) == ["docs: the app", "P1: the app", "init"]
            assert sh(repo, "branch", "--show-current") == "main"


def test_a_doc_writer_that_ends_off_its_branch_with_a_commit_there_stops_the_run():
    """In the primary repo the driver lands the doc branch and no other. The
    resume looks again, and stops again until the commit is on that branch, a
    pick of it too, or the branch that has it is gone."""
    more = ("more.md", "docs: more of the app")
    for steps, on, said in (
            (["checkout -qb docs-of-mine", more], "docs-of-mine", ""),
            (["checkout -qb phase/074-docs-2", more], "phase/074-docs-2", ""),
            (["checkout -q --detach", more], "aside/074-docs",
             "a detached head, now the branch ")):
        for settles, landed in (
                (lambda repo, on: sh(repo, "branch", "-f", DOCS, on), True),
                (lambda repo, on: (sh(repo, "checkout", "-q", DOCS),
                                   sh(repo, "cherry-pick", on)), True),
                (lambda repo, on: (sh(repo, "checkout", "-q", "main"),
                                   sh(repo, "branch", "-D", on)), False)):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                repos = []
                slice_dir, repo, sib, go = documented(
                    tmp, ends_with(repos, *steps))
                repos.append(repo)
                _, code, nudges = go()
                sha = sh(repo, "rev-parse", on)
                for again in (False, True):
                    if again:
                        r, code, nudges = go([], resume=True)
                        assert not r.spawned
                    assert code == 3 and not nudges
                    bail = json.loads((slice_dir / "bailout.json").read_text())
                    assert bail["reason"] == "protocol_failure"
                    assert (f"left {repo} on {said}{on}, not {DOCS}, "
                            f"and 1 commit(s) there are on neither {DOCS} nor "
                            f"main: {sha[:12]}.") in bail["details"]
                    assert real_log(repo) == ["P1: the app", "init"]
                settles(repo, on)
                r, code, _ = go(VERDICT_TAIL[1:], resume=True)
                assert code == 0 and not r.script
                assert real_log(repo) == [
                    *(["docs: more of the app"] if landed else []),
                    "docs: the app", "P1: the app", "init"]


def test_a_doc_writer_that_renamed_its_branch_stops_the_run():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repos = []
        slice_dir, repo, sib, go = documented(
            tmp, ends_with(repos, "branch -m docs/app-pages"))
        repos.append(repo)
        for kw in ({}, {"script": [], "resume": True}):
            assert go(**kw)[1] == 3
            details = json.loads(
                (slice_dir / "bailout.json").read_text())["details"]
            assert f"on docs/app-pages, not {DOCS}, which is gone" in details
            assert f"Name docs/app-pages {DOCS} again" in details
        sh(repo, "branch", "-m", DOCS)
        assert go(VERDICT_TAIL[1:], resume=True)[1] == 0
        assert real_log(repo)[0] == "docs: the app"


def test_a_sibling_left_off_its_base_with_nothing_there_is_put_back_on_it():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(
            tmp, lambda root: sh(root, "checkout", "-qb", "docs-of-mine"))
        r, code, _ = go()
        assert code == 0 and not r.script
        assert sh(sib, "branch", "--show-current") == "main"
        assert real_log(sib)[0] == "docs: the chart"


def test_a_repo_a_phase_brought_in_over_a_stop_in_the_docs_is_looked_at():
    """The next writer is held to it as to the others: what it leaves there is
    put to it, and a commit off the base stops the run."""
    def branches(root):
        sh(root, "checkout", "-qb", "docs-of-mine")
        commit_file(root, "more.md", "more\n", "docs: more")

    for leaves, nudged, code in ((half_a_page, 1, 3), (branches, 0, 3)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, lambda root: None)
            infra = make_sibling(tmp, "Infra")
            shutil.rmtree(infra / ".git")
            (infra / "chart.yaml").write_text("chart: 1\n")
            sh(infra, "init", "-q", "-b", "main")
            sh(infra, "add", "-A")
            sh(infra, "commit", "-qm", "init")
            [*phases, review] = coded(repo, sib)
            r, ended, _ = go([*phases, review, (
                "doc-writer", {"outcome": "question", "summary": "which?"})])
            assert ended == 4
            append_phase("3", "Added over the stop", "../Infra")(r)
            r, ended, nudges = go([
                (*V["exec_done"], committing_in(infra, "gap.tf", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"],
                (*V["doc_done"], lambda loop, leaves=leaves, infra=infra:
                 leaves(infra))], resume=True)
            assert (ended, len(nudges)) == (code, nudged), leaves
            assert str(infra) in json.loads(
                (slice_dir / "bailout.json").read_text())["details"]


def test_docs_switched_off_over_a_stop_leave_the_primary_on_its_base():
    """What Delivery gates and pushes. Docs that waited to land do land; of an
    interrupted writer's, which none will write again, nothing is lost."""
    for stage in ("writer", "landing"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, half_a_page)
            if stage == "landing":
                assert go()[1] == 3
                sh(sib, "checkout", "-q", "chart.yaml")
            else:
                stopped_in_the_docs(slice_dir, repo, sib, "sess-crashed")
                (slice_dir / "plan.md").write_text(
                    (slice_dir / "plan.md").read_text().partition("### P3")[0])
            commit_file(repo, ".aiworkflowrc",
                        rc(test=False, doc=False, push=False), "docs: off")
            r, code, _ = go(VERDICT_TAIL[1:], resume=True)
            assert code == 0 and not r.script
            assert sh(repo, "branch", "--show-current") == "main"
            assert not sh(repo, "branch", "--list", DOCS)
            if stage == "landing":
                assert real_log(repo) == ["docs: the app", "docs: off",
                                          "P1: the app", "init"]
                assert put_asides(slice_dir) == ([], [])
            else:
                assert real_log(repo) == ["P1: the app", "init"]
                [row], [event] = put_asides(slice_dir)
                assert [c["subject"] for c in row["commits"]] == [
                    "docs: the app", "docs: off"]
            assert not load_state(slice_dir)["in_flight"]


def test_a_sibling_that_was_unsettled_before_the_docs_is_not_the_writers():
    """Nor is a shared one: its tree is every session's."""
    def branches(root):
        sh(root, "checkout", "-qb", "by-hand")

    for before, leaves, shared in (
            (half_a_page, lambda root: None, False),
            (branches, lambda root: None, False),
            (None, half_a_page, True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, leaves, before, shared)
            r, code, nudges = go()
            assert code == 0 and not r.script and not nudges
            assert real_log(repo)[0] == "docs: the app"


def stopped_in_the_docs(slice_dir, repo, sib, session, *left,
                        target=PROJECT):
    """The world's run up to a stop in its doc-writer, whose session has
    committed a page and left what `left`, called with the loop, does; then
    the phase P3 on `target`, added over the stop."""
    def stops(loop):
        raise KeyboardInterrupt

    r = RealGitLoop(slice_dir, [
        *coded(repo, sib),
        (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                       "docs: the app", *left, stops))],
        repo_root=repo)
    assert run_to_exit(r) == 130
    assert sh(repo, "branch", "--show-current") == DOCS
    with_state(slice_dir, in_flight={
        "phase": None, "role": "doc-writer", "round": 1,
        "verdict_path": str(slice_dir / "doc_phase_result.json"),
        "session": session, "started_at": "t"})
    append_phase("3", "Added over the stop", target)(r)


def test_docs_a_stop_interrupted_land_before_a_phase_it_added_runs():
    """The reattached writer finishes and commits what it had begun, so none
    of it is in that phase's commit, which the docs' next run is for."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(
            slice_dir, repo, sib, "sess-crashed",
            lambda loop: (repo / "docs" / "half.md").write_text("half\n"))
        r = RealGitLoop(slice_dir, [
            (*V["doc_done"], lambda loop: commit_file(
                repo, "docs/half.md", "whole\n", "docs: the rest")),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/gap.md", "the gap\n",
                                           "docs: the gap")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: the gap", "P3: the gap",
                                  "docs: the rest", "docs: the app",
                                  "P1: the app", "init"]
        ds = load_state(slice_dir)["doc_phase"]
        [before] = ds["earlier"]
        assert (before["phases"], ds["phases"]) == (["1", "2"], ["3"])
        assert [[sh(repo, "log", "-1", "--format=%s", c["sha"])
                 for c in run["commits"]] for run in (before, ds)] == [
            ["docs: the app", "docs: the rest"], ["docs: the gap"]]


def test_a_doc_writer_with_nothing_to_finish_leaves_nothing_to_a_phase():
    """A new page, and one it had committed and was editing: its round starts
    afresh behind the phase the stop added, which finds the code repo clean
    and off the doc branch, one on the sibling too. What the round left goes
    with the branch."""
    for page, target in (("half.md", PROJECT), ("app.md", PROJECT),
                         ("half.md", "../Sibling")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            stopped_in_the_docs(
                slice_dir, repo, sib, None,
                lambda loop, repo=repo, page=page: (
                    repo / "docs" / page).write_text("half\n"),
                target=target)
            where, on = ((repo, "phase/074-P3") if target == PROJECT
                         else (sib, "main"))
            found = []

            def codes(loop, repo=repo, where=where, found=found):
                found.append((sh(repo, "status", "--porcelain"),
                              (repo / "docs").exists(),
                              sh(repo, "branch", "--show-current")))
                commit_file(where, "gap.py", "gap = 0\n", "P3: the gap")

            r = RealGitLoop(slice_dir, [
                (*V["exec_done"], codes), V["review_signoff"],
                (*V["doc_done"], committing_in(
                    repo, "docs/app.md", "the app\n", "docs: all of it")),
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert found == [("", False, on)]
            assert real_log(repo) == [
                "docs: all of it", *(["P3: the gap"] if where == repo else []),
                "P1: the app", "init"]
            ds = load_state(slice_dir)["doc_phase"]
            assert (ds["run"], ds["phases"]) == (1, ["1", "2", "3"])
            rows, [event] = put_asides(slice_dir)       # and asks nobody
            assert all(row["cut"] for row in rows)
            assert any("half" in "".join(
                path.read_text() for path in (slice_dir / "set-aside").rglob("*")
                if path.is_file()) for _ in rows)
            assert close_out_routes.route(event)[0] == "record"


def halted_before(tmp, slice_dir, repo, sib, over_the_halt, step="docs",
                  **resumed):
    """The world run up to Pilot's halt, which stands before the doc-writer's
    session, or the wrap-up's; `over_the_halt` done; then the resume, to its
    end. Its loop."""
    with halt_file(tmp) as halt:
        [*phases, review] = coded(repo, sib)
        if step == "docs":
            close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="the test")
        r = SpawningRealLoop(slice_dir, [*phases, (
            *review, raises_the_halt(halt))], repo_root=repo)
        assert run_real(r) == 7
        assert sh(repo, "branch", "--show-current") == {
            "docs": DOCS, "wrap-up": WRAP}[step]
        over_the_halt(r)
        halt.unlink()
        r2 = SpawningRealLoop(slice_dir, [
            (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                           "docs: the app")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, **resumed)
        assert run_real(r2) == 0 and not r2.script
        return r2


def test_what_was_done_by_hand_over_a_halt_before_the_docs_is_kept():
    """No writer had begun, so a commit made on the doc branch the tree stood
    on goes out with the slice. An edit is set aside, in the sibling too, and
    not put to the writer as its own; the report asks the operator about it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = halted_before(tmp, slice_dir, repo, sib, lambda loop: commit_file(
            repo, "hotfix.py", "by = 'hand'\n", "a hotfix by hand"))
        assert real_log(repo) == ["docs: the app", "a hotfix by hand",
                                  "P1: the app", "init"]
        assert put_asides(slice_dir) == ([], [])

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def edits(loop):
            (repo / "app.py").write_text("app = 2\nby = 'hand'\n")
            (repo / "new.py").write_text("by = 'hand'\n")
            (sib / "chart.yaml").write_text("chart: 2 # by hand\n")

        r = halted_before(tmp, slice_dir, repo, sib, edits)
        for root, page in ((repo, "docs: the app"), (sib, "P2: the chart")):
            assert real_log(root)[0] == page
            assert not sh(root, "status", "--porcelain")
        rows, [event] = put_asides(slice_dir)
        assert [(row["step"], row["repo"], row["files"]) for row in rows] == [
            ("stop", str(sib), 0), ("stop", str(repo), 1)]
        aside = slice_dir / "set-aside"
        assert "+by = 'hand'" in (aside / "stop-repo.patch").read_text()
        assert (aside / "stop-repo-untracked" / "new.py").exists()
        assert "+chart: 2 # by hand" in (
            aside / "stop-Sibling.patch").read_text()
        body = "\n".join(event["body"])
        assert event["headline"] == (
            "Work in Sibling and repo that the run cannot tell for its own "
            "was put aside")
        for said in (str(repo), "`set-aside/stop-repo.patch`", str(sib),
                     "`set-aside/stop-Sibling.patch`"):
            assert said in body
        assert event["headline"] in (slice_dir / "close-out.md").read_text()
        writer = next(p for role, p in r.prompts if role == "doc-writer")
        assert "aside" not in writer


def test_what_was_committed_by_hand_over_a_stop_in_the_docs_is_kept():
    """On top of the interrupted writer's page, which no verdict lists: the
    branch the two keep is named in the log and in the report, for the operator,
    and it is no loss of the run's own."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None, target="../Sibling")
        sha = commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(sib, "gap.yaml", "gap: 0\n",
                                            "P3: the gap")),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["P1: the app", "init"]
        assert real_log(repo, "aside/074-docs")[0] == "by hand"
        [row], [event] = put_asides(slice_dir)
        assert [c["subject"] for c in row["commits"]] == [
            "docs: the app", "by hand"]
        assert close_out_routes.route(event)[0] == "operator:risk"
        said = "\n".join(event["body"])
        assert "`aside/074-docs`" in said and f"`{sha[:12]}` by hand" in said
        assert "aside/074-docs" in (slice_dir / "log.txt").read_text()


def test_work_on_the_base_over_a_stop_in_the_docs_stays_off_the_doc_branch():
    """Somebody who went back to the base over the stop: what they committed
    there stays there, the doc branch alone is cut anew, and an edit they left
    is theirs, not the next writer's to commit."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None, target="../Sibling")
        sh(repo, "checkout", "-q", "main")
        commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        (repo / "app.py").write_text("app = 2  # an experiment\n")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(sib, "gap.yaml", "gap: 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                           "docs: all of it")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: all of it", "by hand", "P1: the app",
                                  "init"]
        rows, _ = put_asides(slice_dir)
        [page] = [row for row in rows if "branch" in row]
        assert page["cut"] and page["branch"] == "aside/074-docs"
        [row] = [row for row in rows if "patch" in row]
        assert "an experiment" in Path(row["patch"]).read_text()


def test_a_phase_stopped_behind_the_docs_keeps_its_tree():
    """The docs start over once their phase is done, and are no reason to
    touch the tree its interrupted session goes back to."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None)

        def stops(loop):
            (repo / "app.py").write_text("half = 'done'\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, [(*V["exec_done"], stops)], resume=True,
                        repo_root=repo)
        assert run_to_exit(r) == 130
        with_state(slice_dir, in_flight={
            "phase": "3", "role": "code-writer", "round": 1,
            "verdict_path": str(slice_dir / "phases" / "P3"
                                / "executor_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"})
        found = []

        def finishes(loop):
            found.append((repo / "app.py").read_text())
            sh(repo, "commit", "-qam", "P3: the gap")

        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], finishes), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert r.spawned[0][4] == "sess-crashed"
        assert found == ["half = 'done'\n"]
        [page], _ = put_asides(slice_dir)       # its commit, and no edit
        assert page["cut"] and page["branch"] == "aside/074-docs"


def test_a_doc_writers_half_page_in_a_sibling_is_set_aside():
    """The writer timed out with one there, and the stop added a phase in that
    repo: neither its writer nor the next doc-writer is left to commit it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(
            slice_dir, repo, sib, None,
            lambda loop: half_a_page(sib), target="../Sibling")
        found = []

        def codes(loop):
            found.append(sh(sib, "status", "--porcelain"))
            commit_file(sib, "gap.yaml", "gap: 0\n", "P3: the gap")

        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], codes), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        r._nudge = None     # nobody is asked to commit it
        assert run_to_exit(r) == 0 and not r.script
        assert found == [""]
        assert real_log(sib) == ["P3: the gap", "P2: the chart", "init"]
        [page, row], [event] = put_asides(slice_dir)
        assert (page["repo"], page["cut"]) == (str(repo), True)
        assert (row["repo"], row["step"]) == (str(sib), "docs")
        assert "half a page" in Path(row["patch"]).read_text()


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


def test_an_edit_by_hand_is_not_put_to_a_doc_writer_that_is_taken_up_again():
    """The stop found the sibling clean, so what is there at the resume is not
    its session's: nobody nudges it to commit that. What the session left
    uncommitted itself, it finds as it was."""
    for left in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            stopped_in_the_docs(
                slice_dir, repo, sib, "sess-crashed",
                *([lambda loop, sib=sib: half_a_page(sib)] if left else []))
            if not left:
                (sib / "chart.yaml").write_text("chart: 2 # by hand\n")

            def finishes(loop, sib=sib, left=left):
                assert bool(sh(sib, "status", "--porcelain")) is left
                if left:
                    sh(sib, "commit", "-qam", "docs: the chart")

            r = RealGitLoop(slice_dir, [
                (*V["doc_done"], finishes),
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo)
            r._nudge = None
            assert run_to_exit(r) == 0 and not r.script
            assert real_log(sib)[0] == ("docs: the chart" if left
                                        else "P2: the chart")
            assert len(put_asides(slice_dir)[0]) == (0 if left else 1)


def test_the_pages_of_a_doc_writer_that_was_taken_up_again_are_still_its_own():
    """It had committed one before the stop and none after, and then hands back
    `blocked`. Taken for a commit by hand, the page went into the base, and out,
    beside those of the writer that starts afresh."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, "sess-crashed")
        r = RealGitLoop(slice_dir, [("doc-writer", {
            "outcome": "blocked", "summary": "the guide is down"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 3
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                              "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/all.md", "all\n",
                                             "docs: all of it")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: all of it", "P3: the gap",
                                    "P1: the app", "init"]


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

def test_a_project_that_runs_no_test_phase_is_pushed_and_its_criteria_ruled():
    """The driver owes the push, since no procedure doc makes it. Then nothing
    but a session rules the criteria, and it is told of no push, no rebase, no
    lease and no stage: it goes by the code and the suites."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, devlock=True))
        (slice_dir.parent.parent / "scripts").mkdir()
        ruled_plan(slice_dir, "prd app — roll prd once dev verifies")
        out = []
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            (*V["test_clean"], lambda loop: out.extend(pushes(loop)))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert out == [(str(repo), "main")], "delivered before it is ruled on"
        prompt = flat(agent_prompt(r))
        assert ("This project runs no test phase and has no procedure doc for "
                "one, so rule the slice's acceptance criteria from the code "
                "and the suites.") in prompt
        assert ("push, deploy and promote nothing. Deterministic facts from "
                "the driver: - The slice folder is ") in prompt
        assert "- The driver delivers this slice: - " in prompt
        assert "nobody knows how its build ended, if it has one" in prompt
        assert "loop-tail gate sweep" in prompt
        for word in ("devlock", "rebase", "pre-authorized", "test-plan.md",
                     "procedure doc orders", "promotion pipeline",
                     "is nudged back"):
            assert word not in prompt, word
        assert "prd authorized" not in load_report(slice_dir), "not applied"
        state = load_state(slice_dir)
        assert (state["run_phase"], state["test_rounds"]) == ("done", 1)
        assert [(s["code"], s["state"]) for s in state["progress"]][-1] == (
            "acceptance", "done")


def test_with_no_test_phase_a_criterion_holds_the_run_as_in_any_project():
    """One nobody ruled on stops it after a nudge, and one the slice falls
    short of is a phase, which is delivered and ruled on in its turn."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        write_criteria(slice_dir, PASSED, {})
        coded = [V["exec_done"], V["review_signoff"]]
        r = ScriptedLoop(slice_dir, [*coded, V["test_clean"]], repo_root=repo)
        nudges = []
        r._nudge = lambda prompt, *a, **kw: nudges.append(prompt)
        assert run_to_exit(r) == 3 and len(nudges) == 1
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "unverified"
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        def finds(loop):
            append_phase("2", "Meet V02")(loop)
            write_criteria(slice_dir, PASSED, {
                "verdict": "fail", "rationale": "It does not.",
                "evidence": ["src/app.py: `ok = False`"]})
        r = ScriptedLoop(slice_dir, [
            ("test-agent", {"outcome": "findings", "summary": "V02"}, finds),
            *coded, (*V["test_clean"], records_verdicts)],
            resume=True, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "1"
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert (state["generation"], state["test_rounds"]) == (1, 3)
        assert [role for role, *_ in r.spawned] == [
            "test-agent", "code-writer", "code-reviewer", "test-agent"]


def test_a_project_with_no_doc_phase_ends_when_the_test_phase_is_clean():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(doc=False))
        script = [V["exec_done"], V["review_signoff"],
                  V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not [role for role, *_ in r.spawned if role == "doc-writer"]
        assert load_state(slice_dir)["run_phase"] == "done"


def test_a_project_that_runs_neither_phase_still_pushes_what_it_committed():
    """The Ansible shape: phases merge, the driver pushes, and the criteria
    are ruled."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "test-agent"]
        assert (str(repo), "main") in pushes(r)


def test_the_drivers_own_push_honours_a_plan_hold():
    """With `test_phase` off the driver is the pusher, so the plan's holds bind
    it exactly as they bind the test agent — reported, never pushed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        (slice_dir / "plan.md").write_text(
            f"# plan\n\n## Push holds\n\n- {PROJECT} — prd rolls on this "
            "push\n\n" + phase_section("1", "First phase"))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == []
        assert "Push repo by hand when its hold lifts" in load_report(slice_dir)


def test_a_project_that_never_pushes_reports_no_outstanding_keystroke():
    """A standing mode is not an outstanding action: `push.enabled = false`
    says every run stays local, so there is nothing for the operator to do
    later — unlike a plan hold, which is one slice's exception."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert "hold lifts" not in load_report(slice_dir)


def test_the_test_dispatch_names_the_push_check_only_where_one_runs():
    """The push check and its nudges bind the test agent only where the
    project pushes; a project that never pushes runs no check, so its
    dispatch says nothing of one."""
    said = "the driver checks that every repo this slice committed to"
    for push in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(push=push))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], repo_root=repo)
            assert run_to_exit(r) == 0
            test_prompt = flat(next(p for role, p in r.prompts
                                    if role == "test-agent"))
            assert (said in test_prompt) is push, push


def test_push_disabled_leaves_every_commit_local():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == []


def test_with_no_test_phase_the_drivers_push_takes_the_devlock():
    """The stage is the project's, whoever pushes to it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        at_push = watch_push_holder(r, scripts_dir / "dev-holder")
        assert run_to_exit(r) == 0
        assert at_push == [True]
        assert not (scripts_dir / "dev-holder").exists(), "let go at the end"


def test_with_no_test_phase_and_no_push_the_session_takes_no_lease():
    """It checks no stage, and nothing of the slice's reaches one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False, devlock=True))
        (slice_dir.parent.parent / "scripts").mkdir()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     V["test_clean"]], repo_root=repo)
        seeded = []
        r.on_start = lambda: seeded.extend(load_state(slice_dir)["progress"])
        assert run_to_exit(r) == 0 and not r.script
        assert seeded[-1]["code"] == "acceptance", \
            "its step is known from the start"
        assert "devlock ACQUIRED" not in (slice_dir / "log.txt").read_text()
        prompt = agent_prompt(r)
        assert "Pushing is this phase's" not in prompt
        assert GENERATION_RIDER_DELIVERED in prompt


def test_a_repo_with_no_aiworkflowrc_cannot_be_driven():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".aiworkflowrc").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


# A phase that switches `[push] enabled = true` on — every project's first
# deploy slice does — got no push check: `cfg` is read once, at the run's start
# (AIWF-80). The driver reads `push.enabled` again at each push point — the
# push check, and its own push with `test_phase` off — and nothing else in the
# config.

def test_a_phase_that_switches_push_on_gets_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(push=False))
        script = [(*V["exec_done"], rewrites_rc(rc())), V["review_signoff"],
                  *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "3"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            r.fake_git.unpushed.clear()   # the nudged session pushes

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1 and "3 commit(s)" in nudges[0]
        assert pushes(r) == []


def test_a_phase_that_switches_push_on_without_a_test_phase_gets_the_drivers_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [(*V["exec_done"], rewrites_rc(rc(test=False, doc=False))),
                  V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == [(str(repo), "main")]
        assert r.cfg.takes_origin is False and r._takes_origin() is True


def test_a_phase_that_switches_push_off_gets_no_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [(*V["exec_done"], rewrites_rc(rc(push=False))),
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        # pushing, this would be nudged
        r.fake_git.unpushed[str(repo)] = "3"
        r._nudge = lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("a project that stopped pushing is not nudged"))
        assert run_to_exit(r) == 0
        assert pushes(r) == []


def test_a_config_broken_mid_run_bails_at_the_push_check_and_resumes():
    """Not the exit 2 a config broken before the run gives: the run's own
    work broke it, so fixing the file and resuming is the way out. Broken by
    the review, after Refactoring read it, Delivery is the next to read it;
    broken by the test agent, the push check behind that session."""
    broken = rewrites_rc(rc() + "[push]\nenable = false\n")
    for script, stage in (
            ([(*V["review_signoff"], broken), *TAIL], "delivery"),
            ([V["review_signoff"], V["doc_done"], (*V["test_clean"], broken)],
             "acceptance")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], *script],
                             repo_root=repo)
            assert run_to_exit(r) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert "unknown key(s): `enable`" in bail["details"]
            assert "`push.enabled`" in bail["details"]
            assert "fix it, then resume" in bail["details"]
            assert load_state(slice_dir)["run_phase"] == stage
            assert pushes(r) == []

            (repo / ".aiworkflowrc").write_text(rc())
            r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                              repo_root=repo)
            assert run_to_exit(r2) == 0
            assert load_state(slice_dir)["run_phase"] == "done"


def test_a_phase_that_switches_the_doc_phase_off_still_gets_it():
    """Only `push.enabled` is read again: the rest of the config is the one
    the run started with."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [(*V["exec_done"], rewrites_rc(rc(doc=False))),
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert [role for role, *_ in r.spawned][-2:] == ["doc-writer",
                                                         "test-agent"]


# -- the devlock --------------------------------------------------------------

def watch_push_holder(loop, holder):
    """Wrap the loop's git so every `git push` records whether the devlock's
    holder note was in place at the moment of the push."""
    inner = loop.git
    seen = []

    def watching(*args, **kwargs):
        if args and args[0] == "push":
            seen.append(holder.exists())
        return inner(*args, **kwargs)

    loop.git = watching
    return seen


def test_devlock_held_for_the_test_phase_only():
    """What is written before the push, the wrap-up's fixes and the docs, is
    written with the lease free, and nothing of the driver's goes out before
    Acceptance or after it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        plant_waiting(slice_dir)
        events = []

        def wraps(loop):
            events.append(("wrap-up", (scripts_dir / "dev-holder").exists()))

        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "done", "summary": "ok"},
             lambda loop: events.append(
                 ("doc", (scripts_dir / "dev-holder").exists()))),
            ("test-agent", {"outcome": "clean", "summary": "ok"},
             lambda loop: events.append(
                 ("test", (scripts_dir / "dev-holder").exists()))),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wraps)])
        at_push = watch_push_holder(r, scripts_dir / "dev-holder")
        assert run_to_exit(r) == 0
        assert events == [("wrap-up", False), ("doc", False), ("test", True)]
        assert at_push == []
        assert not (scripts_dir / "dev-holder").exists(), "released at end"
        log = (slice_dir / "log.txt").read_text()
        assert [line.split("devlock ACQUIRED ")[1]
                for line in log.splitlines()
                if "devlock ACQUIRED" in line] == ["(slice 074 acceptance)"]
        assert log.count("devlock released") == 1


def test_the_devlock_is_free_while_what_a_test_round_found_is_written():
    """The phase, its review and the docs can take an hour and more, on a
    stage that carries the slice's push already (C4 of the tail's redesign).
    A phase the plan gained beside a clean round is the same."""
    for outcome in ("findings", "clean"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
            holder = slice_dir.parent.parent / "scripts" / "dev-holder"
            holder.parent.mkdir()
            held = []

            def notes(name, *also, held=held, holder=holder):
                def effect(loop):
                    held.append((name, holder.exists()))
                    for step in also:
                        step(loop)
                return effect

            script = [
                V["exec_done"], V["review_signoff"], V["doc_done"],
                ("test-agent", {"outcome": outcome, "summary": "a gap"},
                 notes("test", append_phase("2", "The gap"))),
                (*V["exec_done"], notes("code")),
                (*V["review_signoff"], notes("review")),
                (*V["doc_done"], notes("docs")),
                (*V["test_clean"], notes("test"))]
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert held == [("test", True), ("code", False),
                            ("review", False), ("docs", False),
                            ("test", True)], outcome
            assert not holder.exists()


def test_devlock_released_on_bail():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        assert not (scripts_dir / "dev-holder").exists()


def test_devlock_unconfigured_is_a_noop():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)   # the default rc names no lease
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.devlock.configured


def test_a_stop_in_the_waits_work_leaves_the_lease_to_its_holder():
    """Whatever ends the wait, this lock is not held after it, so the run's
    release does not take the other holder's note away."""
    for stop in (Bailout("timeout"), KeyboardInterrupt()):
        with tempfile.TemporaryDirectory() as tmp:
            lease, holder = Path(tmp) / "devlock.lease", Path(tmp) / "dev-holder"
            holder.write_text("session: someone else\n")
            fd = os.open(lease, os.O_RDWR | os.O_CREAT, 0o644)
            fcntl.flock(fd, fcntl.LOCK_EX)

            def work(stop=stop):
                raise stop

            try:
                lock = loop_locks.DevLock(lease)
                try:
                    lock.acquire("test phase", lambda m: None,
                                 lambda s: None, work=work)
                except (Bailout, KeyboardInterrupt) as e:
                    assert e is stop
                else:
                    raise AssertionError("the wait went on")
                assert not lock.held
                lock.release(lambda m: None)
                assert holder.read_text() == "session: someone else\n"
            finally:
                os.close(fd)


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


def test_a_bail_in_the_test_stage_resumes_into_the_test_phase():
    """The same re-entry one stage later: a bail in Acceptance resumes into
    Acceptance, on the full test run and the docs it has."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == ["test-agent"]
        assert r2.sweep_calls == []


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


# -- a run role's action (AIWF-266) -------------------------------------------
#
# The code-writer and the test agent hand back `action` for an act outside
# the run: the run bails `run_action`, exit 4, and its document's ask is an
# `action` whose Done carries the paste-back.

def test_a_test_agents_action_bails_run_action_and_its_resume_reruns_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "renders" / "P1").mkdir(parents=True)
        (slice_dir / "renders" / "P1" / "a.png").write_bytes(b"x")
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "action",
                                  "summary": "Run the plan Job at abc123.",
                                  "paste_back": "its last line",
                                  "renders": ["renders/P1/a.png"]})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "run_action" and bail["question"] is True
        assert bail["phase"] is None and bail["attach"] == []
        doc = Path(bail["document"]).read_text()
        assert ("## The test agent's action\n\nRun the plan Job at abc123."
                "\n\n**What to paste back:** its last line\n\n"
                "```action id=A1\n```") in doc, doc
        assert "Open the render" not in doc
        assert ("The run of slice 074 stopped on an action that has to be "
                "done outside the run.") in doc.replace("\n", " ")
        state = load_state(slice_dir)
        assert state["run_phase"] == "acceptance"
        assert state["why_next"] == {"acceptance": step_lists.ACTION_WHY}

        # The paste-back is in plan.md's rulings; the resume re-runs
        # Acceptance, its round opening on the action it follows.
        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [s[0] for s in r2.spawned] == ["test-agent"]
        state = load_state(slice_dir)
        assert state["test_rounds"] == 2
        assert whys(state)["acceptance-2"] == step_lists.ACTION_WHY
        assert not state["why_next"]


def _git_in(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_the_run_removes_a_scratch_clone_with_nothing_of_its_own():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bare = root / "remote.git"
        _git_in(root, "init", "--bare", "-b", "main", str(bare))
        clones = {}
        for name in ("Clean", "Ahead", "Dirty"):
            clone = root / "scratch" / name
            _git_in(root, "clone", str(bare), str(clone))
            _git_in(clone, "config", "user.email", "t@t")
            _git_in(clone, "config", "user.name", "t")
            (clone / "f").write_text(name)
            _git_in(clone, "add", "f")
            _git_in(clone, "commit", "-m", name)
            clones[name] = clone
        _git_in(clones["Clean"], "push", "origin", "HEAD:refs/heads/clean")
        _git_in(clones["Clean"], "fetch", "origin")
        (clones["Dirty"] / "f").write_text("changed")
        _git_in(clones["Dirty"], "push", "origin", "HEAD:refs/heads/dirty")
        _git_in(clones["Dirty"], "fetch", "origin")
        assert loop_git.scratch_clone_findings(clones["Clean"]) == []
        assert loop_git.scratch_clone_findings(clones["Ahead"]) == [
            "1 commit(s) on its branches are on no remote"]
        assert loop_git.scratch_clone_findings(clones["Dirty"]) == [
            "its tree has changes"]

        slice_dir, repo = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        loop = ScriptedLoop(slice_dir, [], repo_root=repo)
        loop.state = {"scratch_clones_reported": [str(c) for c in clones.values()]}
        for clone in clones.values():
            close_out_store.append_entry(
                slice_dir, "event", f"The driver left a scratch clone at {clone} "
                f"(`Target: github:acme/{clone.name}`)", "b", consequence="none")
        loop._remove_scratch_clones()
        assert not clones["Clean"].exists()
        assert clones["Ahead"].is_dir() and clones["Dirty"].is_dir()
        notes = {e["headline"].split("scratch/")[1].split(" ")[0]:
                 " ".join(e["notes"][-1]["text"])
                 for e in json.loads((slice_dir / "close-out.json").read_text())["entries"]}
        assert notes["Clean"].startswith("Removed by the run loop at the run's end")
        assert notes["Ahead"] == ("Left in place at the run's end: 1 commit(s) on its "
                                  "branches are on no remote.")
        assert notes["Dirty"] == "Left in place at the run's end: its tree has changes."


# -- a gate that meets a missing tool or service ------------------------------

def test_a_doc_gate_command_that_meets_a_missing_tool_is_unrunnable():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []

        def fake_exec(argv, log_file):
            calls.append(argv[2])
            if argv[2] == "lint":
                log_file.write(CEXEC_MISSING)
                return 1
            # a later red that is not the tool's is still red
            log_file.write("ordinary failure\n")
            return 1 if argv[2] == "test" else 0

        loop._doc_gate_exec = fake_exec
        passed, log_path = loop._run_doc_gate({"gate_runs": 0})
        assert calls == ["lint", "build", "test"], "lint was not fail-fast"
        assert not passed
        text = log_path.read_text()
        assert "→ UNRUNNABLE: cexec tool `aac-tools`" in text
        calls.clear()

        def only_the_tool(argv, log_file):
            calls.append(argv[2])
            if argv[2] != "lint":
                return 0
            log_file.write(CEXEC_MISSING)
            return 1

        loop._doc_gate_exec = only_the_tool
        passed, _ = loop._run_doc_gate({"gate_runs": 1})
        assert passed and calls == ["lint", "build", "test"]
        assert loop.state["history"][-1]["outcome"] == "green"


# -- a tool container lost, and the gates beyond the phase gate (AIWF-259) ------
#
# PilotApp slice 066's sweep row read `PilotApp/frontend test → RED
# (reproduced)` when the modern-app tool container had died at its 8Gi limit:
# the loop-tail sweep, the doc gate and the wrap-up gate never asked, and kc
# keeps no termination for a tool container — cexec's lost-connection line at
# the end of the command's output is its one sign. Every gate now reads both,
# and a killed sweep row names the kill and is not re-run.

def lost_on_test(argv, log_file):
    """A gate run after the full test run whose `kc project test` loses the
    modern-app tool container; lint and build green."""
    if argv[2] != "test":
        return 0
    log_file.write("> vitest run\n" + LOST_LINE)
    return 1


def test_a_doc_gate_red_whose_container_was_killed_bails_for_the_operator():
    for kill in ("tool", "service"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            loop = RunLoop(slice_dir, resume=False)
            loop.repo_root = repo
            loop.state = {"history": []}
            services = []
            if kill == "tool":
                loop._doc_gate_exec = lost_on_test
            else:
                def kills(argv, log_file, _s=services):
                    if argv[2] != "test":
                        return 0
                    _s.append(oom_entry(kc_time(datetime.now(UTC))))
                    return 1
                loop._doc_gate_exec = kills
            with describing(lambda _s=services: _s):
                try:
                    loop._run_doc_gate({"gate_runs": 0})
                except Bailout as e:
                    bail = e
                else:
                    raise AssertionError("a killed doc gate must bail")
            assert (bail.reason, bail.phase, bail.question) \
                == ("service_oom_killed", None, True)
            log_path = slice_dir / "doc_gate_r1.log"
            cmd = f"kc project test --project {PROJECT}"
            assert f"during `{cmd}` (output in {log_path})" in bail.details
            said = ("modern-app tool container lost mid-run" if kill == "tool"
                    else "postgres OOMKilled at 1Gi")
            assert (f"] {said} while `{cmd}` ran — the environment's, not the "
                    "commits': the run stops for the operator") \
                in (slice_dir / "log.txt").read_text()
            assert f"→ RED: {said} — " in log_path.read_text()
    # an accept ruling over the red: accepted, and kc is never asked
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        accept = types.SimpleNamespace(why="the operator's")
        loop._covering = lambda rulings, root, component: (
            accept if rulings else None)
        loop._report_ruling = lambda ruling, where: None
        loop._doc_gate_exec = lost_on_test
        asked = []
        with open(slice_dir / "g.log", "w") as log_file, \
                describing([], asked):
            assert loop._doc_gate_cmd(
                ["kc", "project", "test", "--project", PROJECT], "test",
                PROJECT, [(types.SimpleNamespace(kind="accept", verb="test"),
                           None)], log_file, slice_dir / "g.log") == "accepted"
        assert asked == []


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

def test_a_doc_gate_keeps_the_tests_each_component_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}

        def fake_exec(argv, log_file):
            if argv[2] == "test":
                log_file.write(kc_pytest_out("backend", 12)
                               + kc_pytest_out("frontend", 5))
            else:
                log_file.write("==== 3 passed in 0.1s ====\n")
            return 0

        loop._doc_gate_exec = fake_exec
        green, log_path = loop._run_doc_gate({"gate_runs": 0})
        assert green
        row = loop.state["history"][-1]
        assert row["outcome"] == "green"
        assert row["test_counts"] == [counted(repo, "backend", 12),
                                      counted(repo, "frontend", 5)]
        kept = json.loads((rec.of(slice_dir) / "gates" / "doc-gate_1.json")
                          .read_text())
        assert kept == {**row, "log": str(log_path)}
        # a test that counted nothing: no field
        loop._doc_gate_exec = lambda argv, log_file: 0
        assert loop._run_doc_gate({"gate_runs": 0})[0]
        assert "test_counts" not in loop.state["history"][-1]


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
