"""Tests for run_state — the exit a run records, the run records it keeps beside its
state, and the debrief of each dispatch.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_state.py` or via pytest.
"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import debrief  # noqa: E402
import driver_config  # noqa: E402
import kc_session  # noqa: E402
import loop_locks  # noqa: E402
import plan_phases  # noqa: E402
import sweep_prompts  # noqa: E402
from testkit_detached_run import exit_record  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_fixes import (  # noqa: E402
    FIXES_DONE,
    FixesLoop,
    doing,
    fix_in,
    fixes_to_exit,
    fixes_world,
    ruled_fix,
)
from testkit_gate import KcExitLoop, gate_rows, outputs_of  # noqa: E402
from testkit_git import plain_git  # noqa: E402
from testkit_loop import (  # noqa: E402
    SESSION_LIMIT_TEXT,
    TAIL,
    TIMED_OUT,
    ScriptedLoop,
    SpawningLoop,
    V,
    run_to_exit,
)
from testkit_loop_log import THEIRS, replaced  # noqa: E402
from testkit_plugin_install import OURS  # noqa: E402
from testkit_script import (  # noqa: E402
    DONE,
    FIXER_ISSUES,
    SWALLOWED,
    VERDICT_TAIL,
    commits,
    dirties,
    fixes_the_suite,
    write_review_file,
)
from testkit_slice import (  # noqa: E402
    DEBRIEF_ASK,
    debrief_rows,
    flat,
    load_state,
    make_slice,
    plant_waiting,
    records_in,
    resume_state,
    reviewed,
    rows_of,
    sibling_phase_slice,
)
from testkit_sweep import SweepRunLoop, doc_gate_runs, greens_repo, run_sweep  # noqa: E402
from testkit_verdicts import BLOCKER, REVIEW_FINDINGS  # noqa: E402
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- the exit record ----------------------------------------------------------

def test_every_exit_goes_on_record_in_state_json_last():
    def interrupt(loop):
        raise KeyboardInterrupt

    def crash(loop):
        raise RuntimeError("unexpected")

    cases = [
        ([V["exec_done"], V["review_signoff"], *TAIL], 0),
        ([("code-writer", {"outcome": "blocked", "summary": "broken"})], 3),
        ([("code-writer", {"outcome": "question", "summary": "which?"})], 4),
        ([(*V["exec_done"], interrupt)], 130),
    ]
    for script, code in cases:
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            with contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(io.StringIO()):
                assert run_to_exit(r) == code
            record = exit_record(slice_dir)
            assert record["code"] == code, (code, record)
            assert datetime.fromisoformat(record["ts"])
            if code in (3, 4):
                # written after bailout.json, never before it
                bail = slice_dir / "bailout.json"
                assert bail.stat().st_mtime_ns <= \
                    (slice_dir / "state.json").stat().st_mtime_ns
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], crash)],
                         repo_root=repo)
        try:
            r.run()
        except RuntimeError:
            pass
        else:
            raise AssertionError("the crash did not propagate")
        assert exit_record(slice_dir)["code"] == 1
        # the lock is let go whatever the exit
        assert not loop_locks.lock_held(slice_dir / "run.lock")


def test_a_fresh_run_refused_at_preflight_writes_no_state():
    """A refused fresh run that wrote a state.json would make the next
    attempt a --resume of a run that never started."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.dirty = " M src/app.py"
        started = []
        r.on_start = lambda: started.append(True)
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 2
        assert not (slice_dir / "state.json").exists()
        assert not started


# -- the debrief ----------------------------------------------------------------
#
# Every role the run dispatches is asked for a debrief at its hand-back, in
# the operator's words, and the driver keeps each dispatch's as an entry of
# its own in debrief.json, in the order dispatched, beside a full test run's
# result (debrief.py).

def test_every_role_the_run_dispatches_is_asked_for_its_debrief():
    agents = kc_session.AGENTS_DIR
    for role in ("code-writer", "code-reviewer", "test-agent", "doc-writer",
                 "wrap-up"):
        text = flat((agents / f"{role}.md").read_text())
        assert text.count(DEBRIEF_ASK) == 1, role
        assert '"debrief": "your debrief"' in text, role
    # the test-fixer is also a sub-agent of the test and doc phases, whose
    # own sub-agents give none: the sweep's dispatch asks it, never its file
    assert "debrief" not in (agents / "test-fixer.md").read_text()
    prompt = sweep_prompts.SWEEP_FIXER_PROMPT
    assert flat(prompt).count(DEBRIEF_ASK) == 1
    assert '"debrief": "<your debrief>"' in prompt


def test_each_dispatch_is_an_entry_of_its_own_in_the_order_dispatched():
    findings = [dict(REVIEW_FINDINGS[0], severity="Blocker")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First phase")])
        plant_waiting(slice_dir)
        script = [
            ("code-writer", {"outcome": "done", "summary": "built",
                             "debrief": "  Went well.\n\nMostly.\n"}),
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": findings,
                               "debrief": "One gap."}),
            ("code-writer", {"outcome": "done", "summary": "fixed",
                             "debrief": "Fair catch."}),
            ("code-reviewer", {"outcome": "issues", "summary": "again",
                               "findings": findings}),
            ("code-writer", {"outcome": "done", "summary": "fixed again",
                             "debrief": "Done now."}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok",
                               "debrief": "Clean."}),
            ("doc-writer", {"outcome": "done", "summary": "docs",
                            "debrief": "Small docs."}),
            ("test-agent", {"outcome": "clean", "summary": "ok",
                            "debrief": "All green."}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo, wrap_ups=[(
            {"outcome": "done", "summary": "left it", "left": ["B1"],
             "debrief": "Quiet one."},)])
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script and r.wrap_up_sessions
        phase = "P1 · First phase"
        fix = "P{} · Resolve slice review {}'s findings in app"
        assert debrief_rows(slice_dir) == [
            (phase, 1, "Code writer", "Went well.\n\nMostly.", None, None),
            ("Full test run", 1, "Full test run", None, True, None),
            ("Slice review", 1, "Code reviewer", "One gap.", None, None),
            (fix.format(2, 1), 1, "Code writer", "Fair catch.", None, None),
            ("Slice review", 2, "Code reviewer", None, None,
             "wrong branch on empty input"),
            (fix.format(3, 2), 1, "Code writer", "Done now.", None, None),
            ("Slice review", 3, "Code reviewer", "Clean.", None,
             "wrong branch on empty input"),
            ("Wrap-up", 1, "Wrap-up", "Quiet one.", None, None),
            ("Doc phase", 1, "Doc writer", "Small docs.", None, None),
            ("Acceptance", 1, "Test agent", "All green.", None, None)]
        entries = debrief.read(slice_dir / debrief.RUN_FILE)
        assert all(isinstance(e["duration"], int) for e in entries)
        assert [e["step"] for e in entries][:7] == [
            "P1.code", "sweep", "review", "P2.code", "review-2", "P3.code",
            "review-3"]
        # never a field of the history row
        state = load_state(slice_dir)
        assert not any("debrief" in row for row in state["history"])


def test_a_dispatch_with_no_debrief_or_no_verdict_is_an_entry_with_neither():
    with tempfile.TemporaryDirectory() as tmp:
        # timed out: its time is the role's timeout
        slice_dir, repo = make_slice(tmp, phases=[("1", "First phase")])
        r = SpawningLoop(slice_dir, [("code-writer", TIMED_OUT)],
                         repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        [entry] = debrief.read(slice_dir / debrief.RUN_FILE)
        assert entry == {"section": "P1 · First phase", "round": 1,
                         "role": "Code writer",
                         "duration": driver_config.TIMEOUTS["code-writer"],
                         "step": "P1.code"}
    with tempfile.TemporaryDirectory() as tmp:
        # no verdict after its nudge
        slice_dir, repo = make_slice(tmp, phases=[("1", "First phase")])
        r = SpawningLoop(slice_dir, [("code-writer", "forgot the verdict")],
                         repo_root=repo)
        r._nudge = lambda prompt, cwd, sid, label, role, **kw: None
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        [entry] = debrief.read(slice_dir / debrief.RUN_FILE)
        assert (entry["role"], "words" in entry, "passed" in entry) == (
            "Code writer", False, False)
    with tempfile.TemporaryDirectory() as tmp:
        # a session limit is the same round dispatched again: one entry
        slice_dir, repo = make_slice(tmp, phases=[("1", "First phase")])
        r = SpawningLoop(slice_dir, [
            ("code-writer", SESSION_LIMIT_TEXT),
            ("code-writer", {"outcome": "blocked", "summary": "no creds",
                             "debrief": "Stuck on access."})],
            repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert debrief_rows(slice_dir) == [
            ("P1 · First phase", 1, "Code writer", "Stuck on access.", None,
             None)]


def test_a_verdict_salvaged_on_the_commit_nudge_gives_the_rounds_words():
    """The commit nudge's verdict is the round's (`_salvage_nudged_verdict`):
    the round's entry takes its debrief, as its history row takes its
    outcome."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First phase")])
        script = [
            ("code-writer", "did the work, forgot the verdict", dirties()),
            ("code-writer", "the verdict nudge produced nothing"),
            ("code-writer", {"outcome": "done", "summary": "committed it",
                             "debrief": "Forgot the verdict, then wrote it."},
             commits),
            V["review_signoff"],
            ("doc-writer", "wrote the pages, forgot the verdict", dirties()),
            ("doc-writer", "the verdict nudge produced nothing"),
            ("doc-writer", {"outcome": "done", "summary": "docs committed",
                            "debrief": "Late, but there."}, commits),
            V["test_clean"],
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        rows = debrief_rows(slice_dir)
        assert ("P1 · First phase", 1, "Code writer",
                "Forgot the verdict, then wrote it.", None, None) in rows
        assert ("Doc phase", 1, "Doc writer", "Late, but there.", None,
                None) in rows
        assert len(rows) == len(debrief.read(
            slice_dir / debrief.RUN_FILE)), "one entry a dispatch"
        assert [row[2] for row in rows].count("Code writer") == 1


def test_the_wrap_ups_timeout_and_invalid_verdict_are_entries_with_neither():
    for payload in (TIMED_OUT, {"outcome": "finished", "summary": "?",
                                "debrief": "Odd one."}):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], repo_root=repo,
                             wrap_ups=[(payload,)])
            assert run_to_exit(r) == 0
            [entry] = [e for e in debrief.read(
                slice_dir / debrief.RUN_FILE)
                if e["role"] == "Wrap-up"]
            assert entry["section"] == "Wrap-up" and "passed" not in entry
            if payload is TIMED_OUT:
                assert "words" not in entry
                assert entry["duration"] == driver_config.TIMEOUTS["wrap-up"]
            else:
                assert entry["words"] == "Odd one."


def test_a_sweeps_entry_is_its_result_and_a_test_fixer_is_the_checks():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("test-fixer", {"outcome": "clean", "summary": "awaited it",
                                  "debrief": "Felt like a patch."},
                   fixes_the_suite),
                  V["review_signoff"], *TAIL]
        r = SpawningLoop(slice_dir, script, repo_root=repo,
                         sweep_reds={(PROJECT, "test")})
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        check = [row for row in debrief_rows(slice_dir)
                 if row[0] == "Full test run"]
        why = next(s["why"] for s in load_state(slice_dir)["progress"]
                   if s["code"] == "sweep-2")
        assert check == [
            ("Full test run", 1, "Full test run", None, False, None),
            ("Full test run", 1, "Test fixer", "Felt like a patch.", None,
             None),
            ("Full test run", 2, "Full test run", None, True, why)]
        fixer = next(p for role, p in r.session_prompts
                     if role == "test-fixer")
        assert DEBRIEF_ASK in flat(fixer)
    with tempfile.TemporaryDirectory() as tmp:
        # a sweep in which nothing ran has neither words nor a result
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r._run_sweep_cmd = lambda root, component, verb, out_dir, \
            component_dir=None: {"repo": str(root), "component": component,
                                 "verb": verb, "outcome": "nothing_ran",
                                 "green": False, "log": None,
                                 "duration_s": 0}
        run_sweep(r, repo)
        [entry] = debrief.read(slice_dir / debrief.RUN_FILE)
        assert (entry["section"], entry["role"], "passed" in entry,
                "words" in entry) == ("Full test run", "Full test run",
                                      False, False)


# -- the run records (AIWF-183, AIWF-185, AIWF-187) ----------------------------
#
# What the driver keeps of a run for a reader of every slice of the home at
# once — in the installed plugin's data folder, a folder per slice under its
# spec repo's name: the state whole at every save, every gate's record, every
# sweep's. And the facts each history row carries of its round.

def iso(stamp):
    return datetime.fromisoformat(stamp)


def test_the_run_records_hold_the_state_whole_at_every_save():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        folder = rec.of(slice_dir)
        seen = []

        def compares(loop):
            seen.append(json.loads((folder / "state.json").read_text())
                        == json.loads((slice_dir / "state.json").read_text()))

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], compares),
                                     (*V["review_signoff"], compares),
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert seen == [True, True]
        # the exit record, the run's last write, is in it too
        mirror = json.loads((folder / "state.json").read_text())
        assert mirror == load_state(slice_dir)
        assert mirror["exit"]["code"] == 0
        log = (slice_dir / "log.txt").read_text()
        assert log.count("[records] run records kept in") == 1
        assert f"[records] run records kept in {folder}\n" in log


def test_a_run_with_no_data_folder_keeps_no_records_and_says_so_once():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert log.count("[records] no run records kept: the installed "
                         "plugin's data folder cannot be told") == 1


def test_run_records_that_cannot_be_written_never_stop_a_run_and_say_so_once():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        rec.data.write_text("a file where the folder would be\n")
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        assert state["phases"]["1"]["status"] == "merged"
        assert state["exit"]["code"] == 0
        log = (slice_dir / "log.txt").read_text()
        failed = [line for line in log.splitlines()
                  if "not written to the run records" in line]
        assert len(failed) == 1, failed
        assert f"[records] state.json not written to the run records in " \
               f"{rec.of(slice_dir)} (" in failed[0]


def test_the_run_keeps_the_slices_card_title_and_plan_and_the_projects_rules_at_its_start():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First"), ("2", "Second")])
        (slice_dir / "slice.md").write_text(
            "---\nissue: AIWF-157\n---\n# The labeller's card\n")
        (slice_dir / "verification.json").write_text(
            json.dumps({"items": [{"id": "V01"}, {"id": "V02"}, {"id": "V03"}]}))
        with open(repo / ".aiworkflowrc", "a") as f:
            f.write('\n[[file_classes]]\nclass = "generated"\npaths = ["gen/**"]\n')
        at_start = []
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], lambda lp: at_start.append(json.loads(
                (rec.of(slice_dir) / "slice.json").read_text()))),
            V["exec_done"], V["review_signoff"],
            *VERDICT_TAIL],
            repo_root=repo)
        assert run_to_exit(r) == 0
        facts = at_start[0]
        assert {k: facts[k] for k in ("slice", "card", "title", "plan")} == {
            "slice": slice_dir.name, "card": "AIWF-157", "title": "The labeller's card",
            "plan": {"phases": 2, "acceptance_criteria": 3}}
        assert facts["plugin_version"] == OURS and iso(facts["updated_at"])
        rules = json.loads((rec.data / "projects" / "repo.json").read_text())
        assert (rules["repo"], rules["file_classes"]) == (
            "repo", [{"class": "generated", "paths": ["gen/**"]}])


def test_the_run_keeps_a_plan_size_the_planning_wrote_and_counts_no_appended_phase():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "slice.md").write_text("# No card here\n")
        folder = rec.of(slice_dir)
        folder.mkdir(parents=True)
        planned = {"phases": 7, "acceptance_criteria": 9}
        (folder / "slice.json").write_text(json.dumps({"plan": planned, "x": 1}))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        facts = json.loads((folder / "slice.json").read_text())
        assert (facts["plan"], facts["x"], facts["card"], facts["title"]) == (
            planned, 1, None, "No card here")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, phases=[("1", "First"), ("2", "Appended")])
        assert plan_phases.plan_size(slice_dir, ["2"]) == {
            "phases": 1, "acceptance_criteria": 0}
        (slice_dir / "verification.json").unlink()
        assert plan_phases.plan_size(slice_dir) is None, "no criteria to count"


class SpawningGateLoop(SpawningLoop, KcExitLoop):
    """SpawningLoop running the driver's own phase gate and sweep, as
    KcExitLoop does: every row of a phase is the driver's own."""


def test_every_history_row_says_when_it_began_and_what_ran_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],                      # first, gate red
                  FIXER_ISSUES,                        # the red's fixer
                  V["exec_done"],                      # gate-fix
                  V["review_issues"], V["exec_done"],  # review-fix
                  reviewed(BLOCKER), V["exec_done"],   # review-fix
                  V["review_signoff"], *TAIL]
        r = SpawningGateLoop(slice_dir, script, repo_root=repo,
                             gate_rcs=[1, 1, 0])
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        # the run's first plugin stays the state's; each row names its own
        assert state["plugin_version"] == OURS
        for row in state["history"]:
            assert row["plugin_version"] == OURS, row
            # the scripted gates' rows have no start
            if row["role"] in ("doc-gate", "delivery-gate"):
                continue
            assert iso(row["started_at"]) <= iso(row["ts"]), row
        writer = rows_of(slice_dir, "code-writer")
        assert [h["kind"] for h in writer] == [
            "first", "gate-fix", "review-fix", "review-fix"]
        for role, rows in (("code-writer", writer),
                           ("code-reviewer", rows_of(slice_dir, "code-reviewer")),
                           ("test-fixer", rows_of(slice_dir, "test-fixer")),
                           ("test-agent", rows_of(slice_dir, "test-agent")),
                           ("doc-writer", rows_of(slice_dir, "doc-writer"))):
            assert rows, role
            for row in rows:
                assert (row["model"], row["effort"]) == driver_config.MODELS[role]
                if role != "code-writer":
                    assert "kind" not in row, row
        assert rows_of(slice_dir, "test-agent")[0]["effort"] is None
        [fixer] = rows_of(slice_dir, "test-fixer")
        assert (fixer["phase"], fixer["round"]) == ("1", 1)
        # a row no agent produced: the driver's gates and its sweep
        for role in ("gate", "sweep"):
            rows = rows_of(slice_dir, role)
            assert rows, role
            for row in rows:
                assert row["model"] is None and row["effort"] is None
                assert "kind" not in row
                assert iso(row["started_at"]) <= iso(row["ts"])


def test_a_fix_phases_writer_rounds_are_review_fix_rounds():
    """A fix phase's every writer round is a `review-fix` round: the first,
    the one resumed after its writer's question, and one the operator
    funded on the driver's own review question (before 0.10.145 that was a
    `ruling` round of the reviewed phase)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "issues", "summary": "gaps"},
                   write_review_file("# Review r1\n")),
                  ("code-writer", {"outcome": "question",
                                   "summary": "which mount point?"})]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 4
        r2 = SpawningLoop(slice_dir, [
            ("code-writer", {"outcome": "done", "summary": "ruling applied"}),
            V["review_signoff"], *TAIL], resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P2")
        with patched(kc_session, run_kc_session=r2.run_kc_session):
            assert run_to_exit(r2) == 0
        assert [(h["phase"], h["kind"], h["outcome"])
                for h in rows_of(slice_dir, "code-writer")] == [
            ("1", "first", "done"), ("2", "review-fix", "question"),
            ("2", "review-fix", "done")]
    # the fix phase the operator funds after the driver's own question
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [V["exec_done"],
                                     reviewed(BLOCKER, outcome="critical")],
                         repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 4
        r2 = SpawningLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        with patched(kc_session, run_kc_session=r2.run_kc_session):
            assert run_to_exit(r2) == 0
        assert [(h["phase"], h["kind"], h["outcome"])
                for h in rows_of(slice_dir, "code-writer")] == [
            ("1", "first", "done"), ("2", "review-fix", "done")]


def test_a_reattached_round_keeps_when_it_began_its_kind_and_its_model():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="gate")
        state["phases"]["1"].update(executor_rounds=2, gate_fix_rounds=1)
        began = "2026-11-01T10:00:00+01:00"
        state["in_flight"] = {
            "phase": "1", "role": "code-writer", "round": 2,
            "verdict_path": str(slice_dir / "phases" / "P1"
                                / "executor_result_r2.json"),
            "session": "sess-crashed", "started_at": began,
            "model": "opus", "effort": "xhigh", "kind": "gate-fix"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        seen = []
        r = SpawningLoop(slice_dir, [
            ("code-writer", DONE,
             lambda loop: seen.append(dict(loop.state["in_flight"]))),
            V["review_signoff"], *TAIL],
            resume=True, repo_root=repo, gates=[False, True])
        r.fake_git.branches.add("phase/074-P1")
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert r.session_resumes[0][:2] == ("code-writer", "sess-crashed")
        # the resumed round's in-flight record keeps them for a crash again
        assert (seen[0]["started_at"], seen[0]["kind"], seen[0]["model"]) \
            == (began, "gate-fix", "opus")
        [row] = rows_of(slice_dir, "code-writer")
        assert (row["round"], row["started_at"], row["kind"], row["model"],
                row["effort"]) == (2, began, "gate-fix", "opus", "xhigh")


def test_an_old_state_resumes_and_its_salvaged_round_takes_todays_facts():
    """A state from before the rows' new keys: its rows are left as they
    are, its first plugin stays, and an interrupted round's record without
    them gets the call site's kind and MODELS' model."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        outputs = slice_dir / "phases" / "P1"
        outputs.mkdir(parents=True)
        verdict_path = outputs / "executor_result_r1.json"
        verdict_path.write_text('{"outcome": "done", "summary": "built"}')
        state = resume_state(PROJECT, stage="executor")
        old_row = {"ts": "t0", "phase": "1", "role": "code-writer", "round": 1,
                   "outcome": "done", "summary": "", "session": None,
                   "transcript": None, "duration_s": 1}
        state.update(plugin_version="0.0.1", history=[dict(old_row)])
        state["in_flight"] = {
            "phase": "1", "role": "code-writer", "round": 1,
            "verdict_path": str(verdict_path), "session": "sess-hung",
            "started_at": "2026-11-01T09:00:00+01:00"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = SpawningLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        assert state["plugin_version"] == "0.0.1"
        assert state["history"][0] == old_row
        _, row = rows_of(slice_dir, "code-writer")
        assert (row["session"], row["started_at"], row["kind"], row["model"],
                row["effort"], row["plugin_version"]) == (
            "sess-hung", "2026-11-01T09:00:00+01:00", "first",
            *driver_config.MODELS["code-writer"], OURS)


def test_a_recovered_round_began_at_its_first_session_a_redispatch_at_its_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []

        def starts(loop):
            seen.append(loop.state["in_flight"]["started_at"])

        script = [("code-writer", "did the work, forgot the verdict", starts),
                  ("code-writer", SWALLOWED),
                  ("code-writer", DONE, starts),
                  ("code-reviewer", SESSION_LIMIT_TEXT, starts),
                  ("code-reviewer", {"outcome": "signoff", "summary": "ok"},
                   starts),
                  *TAIL]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        # the recovery resume is the same round: it began with the first
        assert seen[0] == seen[1]
        [writer] = rows_of(slice_dir, "code-writer")
        assert writer["started_at"] == seen[0]
        # the session limit's row is its attempt's; the redispatch, its own
        limit, review = rows_of(slice_dir, "code-reviewer")
        assert limit["outcome"] == "session_limit"
        assert (limit["started_at"], review["started_at"]) == (seen[2], seen[3])
        assert iso(seen[3]) >= iso(seen[2])
        assert (limit["model"], limit["effort"]) == \
            driver_config.MODELS["code-reviewer"]


def test_the_wrap_ups_rows_are_its_first_dispatchs_and_its_gate_is_kept():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        [row] = rows_of(slice_dir, "wrap-up")
        assert (row["kind"], row["model"], row["effort"]) == (
            "first", *driver_config.MODELS["wrap-up"])
        assert iso(row["started_at"]) <= iso(row["ts"])
        [gate] = rows_of(slice_dir, "wrap-up-gate")
        assert gate["model"] is None and "kind" not in gate
        kept = json.loads((rec.of(slice_dir) / "gates"
                           / "wrap-up-gate_1.json").read_text())
        assert kept == {**gate,
                        "log": str(slice_dir / "wrap_up_gate_r1.log")}


def test_the_fixes_pass_rows_are_its_kind_and_its_gate_is_kept():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            records_in(tmp) as rec:
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the chart pins the old tag",
                      repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        class Loop(FixesLoop):
            _run_doc_gate = RunLoop._run_doc_gate

        r = Loop(w.slice_dir, [], repo_root=w.repo,
                 wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                              fix_in(w.sib, "B2",
                                                     "chart.yaml")))])
        assert fixes_to_exit(r) == 0
        [row] = rows_of(w.slice_dir, "wrap-up")
        assert (row["kind"], row["model"]) == (
            "fixes", driver_config.MODELS["wrap-up"][0])
        gate = rows_of(w.slice_dir, "delivery-gate")[0]
        kept = json.loads((rec.of(w.slice_dir) / "gates"
                           / "delivery-gate_1.json").read_text())
        assert kept == {**gate,
                        "log": str(w.slice_dir / "delivery_gate_r1.log")}
        # the pass's own saves are mirrored, its exit record last
        assert json.loads((rec.of(w.slice_dir) / "state.json").read_text()) \
            == load_state(w.slice_dir)


def test_every_gate_the_driver_runs_on_a_phase_is_kept():
    """The phase's gates, the measurement's re-gate of a red and its run on
    the merge base: each a record of its own, by what ran it."""
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])
        assert run_to_exit(r) == 0
        gates = rec.of(slice_dir) / "gates"
        rows = gate_rows(slice_dir)
        assert [h["outcome"] for h in rows] == ["red", "red", "green"]
        assert sorted(p.name for p in gates.iterdir()) == [
            "P1_gate_1.json", "P1_gate_2.json", "P1_merge-base_1.json",
            "P1_regate_1.json"]
        for name, row in (("P1_gate_1", rows[0]), ("P1_regate_1", rows[1]),
                          ("P1_gate_2", rows[2])):
            kept = json.loads((gates / f"{name}.json").read_text())
            assert kept == {**row, "log": str(outputs_of(r)
                                              / f"gate_r{row['round']}.log")}
        base = json.loads((gates / "P1_merge-base_1.json").read_text())
        [m] = load_state(slice_dir)["phases"]["1"]["measurements"]
        assert (base["phase"], base["round"], base["base_sha"],
                base["outcomes"], base["plugin_version"]) == (
            "1", 1, m["base_sha"], m["base"], OURS)
        assert base["log"] == m["logs"]["base"] == str(
            outputs_of(r) / "measure_r1_base.log")
        assert iso(base["started_at"]) <= iso(base["ts"])
        assert base["duration_s"] >= 0


def test_the_doc_gates_are_kept_and_a_second_pass_never_replaces_the_first():
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            records_in(tmp) as rec:
        slice_dir, repo = greens_repo(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo)
        r.state.setdefault("history", [])
        doc_gate_runs(r)
        _, log_path = RunLoop._run_doc_gate(r, {"gate_runs": 0})
        doc_row = r.state["history"][-1]
        # two fixes passes, each counting its runs from 1
        for _ in range(2):
            RunLoop._run_doc_gate(r, {"gate_runs": 0}, "fixes_doc_gate",
                                  "fixes-doc-gate", "[fixes]")
        gates = rec.of(slice_dir) / "gates"
        assert sorted(p.name for p in gates.iterdir()) == [
            "doc-gate_1.json", "fixes-doc-gate_1.json",
            "fixes-doc-gate_2.json"]
        assert json.loads((gates / "doc-gate_1.json").read_text()) == {
            **doc_row, "log": str(log_path)}
        assert [json.loads((gates / f"fixes-doc-gate_{n}.json").read_text())[
            "round"] for n in (1, 2)] == [1, 1]


def test_every_sweep_that_ran_is_kept_whole_by_its_run_number():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo)
        sweeps = rec.of(slice_dir) / "sweeps"
        sweep, _ = run_sweep(r, repo)
        first = (sweeps / "r1.json").read_text()
        assert json.loads(first) == sweep
        sweep, _ = run_sweep(r, repo)
        assert sweep["run"] == 2
        assert json.loads((sweeps / "r2.json").read_text()) == sweep
        assert (sweeps / "r1.json").read_text() == first
        row = r.state["history"][-1]
        assert (row["role"], row["round"]) == ("sweep", 2)
        assert iso(row["started_at"]) <= iso(row["ts"])
    # a whole run: the record the state holds is the one kept
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        sweep = load_state(slice_dir)["gate_sweep"]
        assert sorted(p.name for p in (rec.of(slice_dir) / "sweeps").iterdir()) \
            == [f"r{sweep['run']}.json"]
        assert json.loads((rec.of(slice_dir) / "sweeps"
                           / f"r{sweep['run']}.json").read_text()) == sweep


def test_a_log_replaced_under_a_run_has_the_rest_of_the_run():
    """A `git stash` or a pull of another session in the shared spec repo puts
    a new file at log.txt. PilotApp slice 110's run went on writing to the old
    one, and its last 46 minutes were in no file."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        was = []
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], lambda loop: was.append(replaced(loop.log_path))),
            V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert log.startswith(THEIRS)
        assert f"slice {r.slice_name} complete" in log
        with was[0] as old:
            assert "complete" not in old.read()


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
