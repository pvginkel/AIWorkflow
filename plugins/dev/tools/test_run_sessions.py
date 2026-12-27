"""Tests for run_sessions.py — a role's session, by the driver's own `_spawn` over a faked kc:
the wait at a session limit, the nudges and what each one saves, the flags and the timeout of
a dispatch, and the report's entries committed before it.
"""

import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import driver_config  # noqa: E402
import kc_session  # noqa: E402
import loop_halts  # noqa: E402
import role_verdicts  # noqa: E402
from close_out_store import init_report, store_path  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_kc_session import FAKE_CLAUDE_JSON, _create_args, promoted_home  # noqa: E402
from testkit_loop import (  # noqa: E402
    SESSION_LIMIT_TEXT,
    TAIL,
    TIMED_OUT,
    ScriptedLoop,
    SpawningLoop,
    V,
    run_to_exit,
)
from testkit_plugin_install import OURS  # noqa: E402
from testkit_script import (  # noqa: E402
    FIXER_ISSUES,
    SWALLOWED,
    VERDICT_TAIL,
    commits,
    dirties,
    exited_with,
    timed_out_after,
)
from testkit_slice import (  # noqa: E402
    load_report,  # noqa: E402
    load_state,
    make_slice,
    plant_waiting,
    resume_state,
    sibling_phase_slice,
)
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402


# AIWF-87: the driver's own entries were left in the store to ride the
# report's next commit — a role's, which stages the store by name and so
# carried them too (a P9 code-reviewer's commit held the loop's E1). The
# driver commits the store before every dispatch that finds it changed. The
# fake sees only the spec repo's pathspec commits, so a test marks the store
# committed where a real run's commits would have left it so.
def store_committed(loop):
    """The store as it stands is the one the spec repo's last commit holds."""
    store = store_path(loop.slice_dir)
    loop.fake_git.specs_committed[str(store)] = store.read_text()


def committed_entry_ids(loop):
    """The ids of the entries the spec repo's last commit of the store
    holds — none before one."""
    text = loop.fake_git.specs_committed.get(
        str(store_path(loop.slice_dir)))
    return [e["id"] for e in json.loads(text)["entries"]] if text else []


def stopped_in_p1(slice_dir):
    """The planned report in place, and a run that stopped in P1's executor
    with the stop not entered yet — its resume enters it at the first
    dispatch."""
    init_report(slice_dir)
    state = resume_state(PROJECT, stage="executor")
    state["bailouts"] = [
        {"reason": "blocked", "phase": "1", "question": False,
         "ts": "2026-10-20T08:00:00.000000+02:00", "run_phase": "phases",
         "details": "no creds for the registry"}]
    (slice_dir / "state.json").write_text(json.dumps(state))


BEFORE_P1_WRITER = "slice 074: close-out report before P1 code-writer"


def test_the_drivers_entries_are_committed_before_the_next_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        stopped_in_p1(slice_dir)
        seen = {}

        def appends_and_commits(loop):
            g, store = loop.fake_git, store_path(loop.slice_dir)
            seen["spawned"] = (list(g.specs_commits),
                               g.specs_committed.get(str(store))
                               == store.read_text(),
                               committed_entry_ids(loop))
            # the role's own entry, the store committed by name
            close_out_store.append_entry(loop.slice_dir, "defect", "the writer's",
                                         "body", consequence="c")
            loop.specs_git("add", "--", str(store))
            loop.specs_git("commit", "-m", "slice 074: P1 built", "--",
                           str(store))
            seen["role"] = committed_entry_ids(loop)

        def reviews(loop):
            seen["review"] = list(loop.fake_git.specs_commits)

        script = [("code-writer", {"outcome": "done", "summary": "built"},
                   appends_and_commits),
                  ("code-reviewer", {"outcome": "signoff", "summary": "ok"},
                   reviews),
                  *TAIL]
        r = SpawningLoop(slice_dir, script, resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        store_committed(r)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        # the resume's stop entry, committed on its own before the writer ran
        assert seen["spawned"] == ([BEFORE_P1_WRITER], True, ["E1"])
        # so the writer's commit of the store adds its own entry, nothing else
        assert seen["role"] == ["E1", "B1"]
        # the store it committed is no reason for another commit
        assert seen["review"] == [BEFORE_P1_WRITER, "slice 074: P1 built"]
        # the line names the files the commit took, the store alone here
        log = (slice_dir / "log.txt").read_text()
        assert f"[close-out] committed close-out.json: {BEFORE_P1_WRITER}" in log


def test_a_render_changed_alone_is_not_committed_before_a_dispatch():
    """A dispatch that finds the store unchanged commits nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        init_report(slice_dir)
        seen = []

        def looks(loop):
            seen.append((list(loop.fake_git.specs_commits),
                         loop.report_path.exists()))

        r = SpawningLoop(slice_dir, [("code-writer", {
            "outcome": "blocked", "summary": "no creds"}, looks)],
            repo_root=repo)
        store_committed(r)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert seen == [([], False)]


def test_a_report_commit_that_fails_before_a_dispatch_is_logged_not_fatal():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        stopped_in_p1(slice_dir)
        seen = []
        r = SpawningLoop(slice_dir, [
            ("code-writer", {"outcome": "done", "summary": "built"},
             lambda loop: seen.append(list(loop.fake_git.specs_commits))),
            V["review_signoff"], *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        store_committed(r)
        r.fake_git.fails.add((
            "-C", str(r.slice_dir), "commit", "-m", BEFORE_P1_WRITER, "--",
            str(store_path(r.slice_dir))))
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        # the writer ran all the same, with the stop entry uncommitted
        assert r.sessions[0][0] == "code-writer" and seen == [[]]
        log = (slice_dir / "log.txt").read_text()
        assert (f"[close-out] report not committed before P1 code-writer "
                f"(git -C {r.slice_dir} commit -m {BEFORE_P1_WRITER} --"
                in log)
        assert "failed) — the driver's entries ride its commit" in log
        # the next dispatch commits what that one could not
        assert r.fake_git.specs_commits[0] == \
            "slice 074: close-out report before slice review"

    # Any error, not a Bailout alone, is logged the same way.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        init_report(slice_dir)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)

        def breaks(message, label="[wrap-up]"):
            raise OSError("disk full")

        r._commit_report = breaks
        r._commit_own_entries("the test-agent nudge")
        assert ("[close-out] report not committed before the test-agent "
                "nudge (OSError: disk full)"
                in (slice_dir / "log.txt").read_text())


def test_a_nudge_commits_the_drivers_entries_before_it_resumes_the_session():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        ids = []

        def tests_then_the_driver_writes(loop):
            store_committed(loop)   # the test agent committed the store
            # an entry the driver writes after the round, before the nudge
            ids.append(loop._report("Notable events", "a driver event",
                                    "body", consequence="none"))

        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"],
            V["doc_done"], (*V["test_clean"], tests_then_the_driver_writes)],
            repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        seen = []

        def resumed(prompt, cwd, timeout, agent=None, resume_session=None,
                    **kw):
            g, store = r.fake_git, store_path(r.slice_dir)
            seen.append((resume_session, list(g.specs_commits),
                         g.specs_committed.get(str(store))
                         == store.read_text()))
            g.unpushed.clear()   # the nudged session pushes
            result = kc_session.SessionResult()
            result.session_id = resume_session
            result.result_text = "pushed"
            return 0, result

        with patched(kc_session, run_kc_session=resumed):
            assert run_to_exit(r) == 0
        assert seen == [("sess-test", ["slice 074: close-out report before "
                                       "the test-agent nudge"], True)]
        assert ids[0] in committed_entry_ids(r)


# -- protocol machinery (SpawningLoop: the real _spawn) -----------------------

def test_session_limit_waits_then_redispatches_the_same_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", SESSION_LIMIT_TEXT),   # killed by the window
            ("code-writer", {"outcome": "done", "summary": "built"}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        # one sleep to the stated reset, looking for Pilot's halt file
        # every HALT_POLL seconds on the way
        assert 0 < sum(r.sleeps) <= 12 * 3600
        assert max(r.sleeps) <= loop_halts.HALT_POLL
        state = load_state(slice_dir)
        assert state["phases"]["1"]["executor_rounds"] == 1, (
            "a session-limit kill spends no round")
        limits = [h for h in state["history"]
                  if h["outcome"] == "session_limit"]
        assert len(limits) == 1


def test_missing_verdict_gets_one_nudge_then_counts_blocked():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", "did some work, forgot the verdict")]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        nudges = []
        # Falsy: a nudge that was not swallowed asks for no recovery.
        r._nudge = lambda prompt, cwd, sid, label, role, **kw: (
            nudges.append(prompt))
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert len(nudges) == 1
        assert "verdict" in nudges[0]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "missing/unparseable" in bail["details"]


def test_a_swallowed_verdict_nudge_resumes_the_session_to_recover_its_wait():
    """#843 (slice 209): the doc-writer had four survey sub-agents out; the
    fourth's completion landed mid-turn and died with the process, so the
    session ended with no verdict and the first send back into it was eaten
    by the CLI's stopped-task bookkeeping ("No response requested."). That
    no-op is the tell: the session was cut mid-wait, and the verdict nudge's
    "do not start new work" leaves it nothing legal to do. The driver resumes
    it with the recovery prompt instead — under the role's own timeout, so it
    can retrieve the lost report and finish the round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict"),
            ("code-writer", SWALLOWED),
            ("code-writer", {"outcome": "done",
                             "summary": "recovered the survey, then finished"}),
            V["review_signoff"], *TAIL,
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        writer_prompts = [p for role, p in r.session_prompts
                          if role == "code-writer"]
        assert len(writer_prompts) == 3, "the round, the nudge, the recovery"
        assert writer_prompts[1].startswith("Your session ended without")
        assert writer_prompts[2].startswith(
            "Your session ended while it was waiting")
        # The recovery is a resume of the same session, dispatched with the
        # role's own timeout rather than the nudge's short one.
        resumes = [(sid, timeout) for role, sid, timeout in r.session_resumes
                   if role == "code-writer"]
        assert resumes[0] == (None, driver_config.TIMEOUTS["code-writer"])
        assert resumes[1] == ("sess-1", driver_config.NUDGE_TIMEOUT)
        assert resumes[2] == ("sess-1", driver_config.TIMEOUTS["code-writer"])
        state = load_state(slice_dir)
        outcomes = [(h["role"], h["outcome"]) for h in state["history"]]
        assert ("code-writer", "done") in outcomes
        assert ("code-writer", "blocked") not in outcomes
        assert state["phases"]["1"]["status"] == "merged"
        row = next(h for h in state["history"]
                   if (h["role"], h["outcome"]) == ("code-writer", "done"))
        assert isinstance(row["duration_s"], int), (
            "the round is timed with its recovery resume folded in")
        log = (slice_dir / "log.txt").read_text()
        assert "cut mid-wait" in log
        assert "sending it once more" not in log, (
            "the verdict nudge recovers instead of repeating itself")


def test_a_verdict_nudge_answered_with_no_turn_at_all_recovers_the_same_way():
    """Slice 201's shape of the same signal: the swallowed resume produced no
    assistant turn at all, so the response is empty rather than the recovery's
    stock sentence. Empty means the same thing — a session cut mid-wait — and
    buys the same recovery resume."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict"),
            ("code-writer", ""),
            ("code-writer", {"outcome": "done", "summary": "verdict written"}),
            V["review_signoff"], *TAIL,
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        writer_prompts = [p for role, p in r.session_prompts
                          if role == "code-writer"]
        assert len(writer_prompts) == 3
        assert writer_prompts[2].startswith(
            "Your session ended while it was waiting")
        assert ("code-writer", "done") in [
            (h["role"], h["outcome"])
            for h in load_state(slice_dir)["history"]]
        assert "cut mid-wait" in (slice_dir / "log.txt").read_text()


def test_a_recovered_session_that_still_writes_nothing_gets_the_nudge_again():
    """A recovery resume owes a verdict like any other session. This one ends
    without one, but its verdict nudge lands (no no-op) and writes it — so the
    round counts on that verdict, one recovery in."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict"),
            ("code-writer", SWALLOWED),                     # → recovery 1
            ("code-writer", "recovered the report, forgot the verdict again"),
            ("code-writer", {"outcome": "done", "summary": "verdict at last"}),
            V["review_signoff"], *TAIL,
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        writer_prompts = [p for role, p in r.session_prompts
                          if role == "code-writer"]
        assert len(writer_prompts) == 4, (
            "the round, the nudge, the recovery, the nudge again")
        assert writer_prompts[3] == writer_prompts[1]
        log = (slice_dir / "log.txt").read_text()
        assert log.count("cut mid-wait") == 1
        outcomes = [(h["role"], h["outcome"])
                    for h in load_state(slice_dir)["history"]]
        assert ("code-writer", "done") in outcomes
        assert ("code-writer", "blocked") not in outcomes


def test_mid_wait_recoveries_stop_at_the_cap():
    """LOST_WAIT_CAP recoveries per round, then the nudge falls back to its
    same-prompt retry and the round is the protocol failure it always was.
    The bail says how many recoveries were spent getting there."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict"),
            ("code-writer", SWALLOWED),                  # → recovery 1
            ("code-writer", "resumed, still no verdict"),
            ("code-writer", SWALLOWED),                  # → recovery 2
            ("code-writer", "resumed again, still no verdict"),
            ("code-writer", SWALLOWED),                  # at the cap: retry
            ("code-writer", SWALLOWED),                  # the same prompt
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert not r.script
        writer_prompts = [p for role, p in r.session_prompts
                          if role == "code-writer"]
        assert len(writer_prompts) == 7
        assert len([p for p in writer_prompts
                    if p.startswith("Your session ended while it was "
                                    "waiting")]) == driver_config.LOST_WAIT_CAP
        assert writer_prompts[6] == writer_prompts[5], "the same prompt again"
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "missing/unparseable" in bail["details"]
        assert "2 mid-wait recoveries" in bail["details"]
        log = (slice_dir / "log.txt").read_text()
        assert log.count("sending it once more") == 1
        assert log.count("cut mid-wait") == driver_config.LOST_WAIT_CAP


def test_verdict_written_on_the_commit_nudge_is_salvaged():
    """#809: the writer ended rc!=0 with no verdict and a dirty tree. The
    verdict nudge produced nothing, but the commit nudge got the session to
    commit AND write a valid verdict — that verdict is the round's, so the
    phase proceeds instead of bailing on a stale `blocked`."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict", dirties()),
            ("code-writer", "the verdict nudge produced nothing"),
            ("code-writer", {"outcome": "done", "summary": "committed it"},
             commits),
            V["review_signoff"], *TAIL,
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        writer_prompts = [p for role, p in r.session_prompts
                          if role == "code-writer"]
        assert len(writer_prompts) == 3, "the round, then exactly two nudges"
        assert writer_prompts[1].startswith("Your session ended without")
        assert writer_prompts[2].startswith("Your session ended leaving")
        assert r.gate_calls, "the phase went on to its gate"
        state = load_state(slice_dir)
        outcomes = [(h["role"], h["outcome"]) for h in state["history"]]
        assert ("code-writer", "done") in outcomes
        assert ("code-writer", "blocked") not in outcomes, (
            "the history row carries the salvaged verdict, not the "
            "driver's protocol-failure ruling")
        assert state["phases"]["1"]["status"] == "merged"
        assert "wrote its verdict on the commit nudge — salvaged" in (
            slice_dir / "log.txt").read_text()


def test_commit_nudge_that_writes_no_verdict_still_counts_blocked():
    """The other half: a commit nudge that cleans the tree and leaves no
    verdict changes nothing — the protocol failure stands."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict", dirties()),
            ("code-writer", "the verdict nudge produced nothing"),
            ("code-writer", "committed, still no verdict", commits),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "missing/unparseable" in bail["details"]
        state = load_state(slice_dir)
        assert ("code-writer", "blocked") in [
            (h["role"], h["outcome"]) for h in state["history"]]
        assert "salvaged" not in (slice_dir / "log.txt").read_text()


def test_a_swallowed_commit_nudge_is_sent_once_more():
    """The same-prompt retry survives where it belongs: the commit nudge's
    session has already done its work, so a send the harness eats is just an
    ask that never arrived — repeat it. Only the verdict nudge reads the
    no-op as a session cut mid-wait."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", "did the work, forgot the verdict", dirties()),
            ("code-writer", "the verdict nudge produced nothing"),
            ("code-writer", SWALLOWED),          # the commit nudge, eaten
            ("code-writer", {"outcome": "done", "summary": "committed it"},
             commits),
            V["review_signoff"], *TAIL,
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        writer_prompts = [p for role, p in r.session_prompts
                          if role == "code-writer"]
        assert len(writer_prompts) == 4
        assert writer_prompts[1].startswith("Your session ended without")
        assert writer_prompts[2].startswith("Your session ended leaving")
        assert writer_prompts[3] == writer_prompts[2], "the same prompt again"
        log = (slice_dir / "log.txt").read_text()
        assert log.count("sending it once more") == 1
        assert "cut mid-wait" not in log
        outcomes = [(h["role"], h["outcome"])
                    for h in load_state(slice_dir)["history"]]
        assert ("code-writer", "done") in outcomes
        assert ("code-writer", "blocked") not in outcomes


def test_doc_writer_verdict_on_the_commit_nudge_is_salvaged():
    """The doc phase's writer takes the same salvage, on
    doc_phase_result.json."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", "wrote the pages, forgot the verdict", dirties()),
            ("doc-writer", "the verdict nudge produced nothing"),
            ("doc-writer", {"outcome": "done", "summary": "docs committed"},
             commits),
            V["test_clean"],
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        doc_prompts = [p for role, p in r.session_prompts
                       if role == "doc-writer"]
        assert len(doc_prompts) == 3, "the round, then exactly two nudges"
        state = load_state(slice_dir)
        assert state["doc_phase"]["stage"] == "done"
        outcomes = [(h["role"], h["outcome"]) for h in state["history"]]
        assert ("doc-writer", "done") in outcomes
        assert ("doc-writer", "blocked") not in outcomes
        assert "wrote its verdict on the commit nudge — salvaged" in (
            slice_dir / "log.txt").read_text()


def test_dispatch_passes_model_and_effort_explicitly():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "b"}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        by_role = {role: (model, effort)
                   for role, _, model, effort in r.sessions}
        assert by_role["code-writer"] == ("opus", "xhigh")
        assert by_role["code-reviewer"] == ("opus", "xhigh")
        assert by_role["doc-writer"] == ("opus", "xhigh")
        assert by_role["test-agent"] == ("sonnet", None)


def test_dispatch_trims_the_prefix_per_role():
    """Every dispatch passes `--disable-slash-commands`; every role but the
    test-agent — the one that drives CI through the operator's Jenkins MCP
    server — also passes `--strict-mcp-config` plus the `--mcp-config` naming
    the promoted servers, so it spawns with those and nothing else. Nudges
    carry the resumed role's flags: a prefix that differs from the original's
    misses the cache."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "b"}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        home = promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON)
        with home, patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
            by_role = dict(r.session_flags)
            for role in ("code-writer", "code-reviewer", "doc-writer"):
                assert by_role[role] == [
                    "--disable-slash-commands", "--strict-mcp-config",
                    "--disable-fleet-admin",
                    "--mcp-config", str(home.config_path)], role
            assert by_role["test-agent"] == ["--disable-slash-commands"]
            assert kc_session.spawn_flags(None) \
                == kc_session.spawn_flags("code-writer")
            assert "--strict-mcp-config" not in kc_session.spawn_flags(
                "test-agent")
    # No promoted server anywhere: the flags are what they were before the
    # promotion existed, and the test-agent's are untouched either way.
    assert kc_session.spawn_flags("code-writer") == ["--disable-slash-commands",
                                                     "--strict-mcp-config",
                                                     "--disable-fleet-admin"]
    assert kc_session.spawn_flags("test-agent") == ["--disable-slash-commands"]


def test_the_wrap_up_is_dispatched_with_its_own_config():
    """The role the wrap-up stage hands `spawn_flags` is the one
    ROLE_MCP_SERVERS names, so its session spawns with Jenkins."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON) as home:
            assert run_to_exit(r) == 0
            [session] = r.wrap_up_sessions
            assert session["flags"] == [
                "--disable-slash-commands", "--strict-mcp-config",
                "--disable-fleet-admin",
                "--mcp-config",
                str(home.home / kc_session.promoted_mcp_file("wrap-up"))]


def test_announce_lines_mark_job_starts():
    """stdout carries one terse timestamped line per job start / phase
    merge / close-out — the watching caller's progress feed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "b"}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        out = io.StringIO()
        with patched(kc_session, run_kc_session=r.run_kc_session), \
                contextlib.redirect_stdout(out):
            assert run_to_exit(r) == 0
        lines = [ln for ln in out.getvalue().splitlines() if ln]
        assert lines, "the run announced nothing"
        assert all(re.match(r"^\[\d\d:\d\d:\d\d\] ", ln) for ln in lines)
        joined = "\n".join(lines)
        assert "P1 code-writer r1" in joined
        assert "slice review r1" in joined
        assert "P1 merged" in joined
        assert "acceptance" in joined
        assert "doc-phase" in joined
        assert "complete:" in joined


def test_timed_out_session_bails_without_reattach():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", TIMED_OUT)]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "timeout"
        state = load_state(slice_dir)
        assert state["in_flight"] is None, "a stuck session never reattaches"


def test_timed_out_session_keeps_a_verdict_it_had_already_written():
    """The turn wedged after the agent finished: the verdict on disk is this
    round's (every dispatch unlinks it first), so the round counts rather
    than throwing away work that is already committed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", timed_out_after({"outcome": "done",
                                             "summary": "built, then wedged"})),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        nudges = []
        r._nudge = lambda prompt, cwd, sid, label, role: nudges.append(prompt)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script, "the salvaged round was re-dispatched"
        assert not nudges, "a complete verdict needs no nudge"
        assert not (slice_dir / "bailout.json").exists()
        state = load_state(slice_dir)
        assert state["in_flight"] is None, "a stuck session never reattaches"
        assert ("code-writer", "done") in [
            (h["role"], h["outcome"]) for h in state["history"]]


def test_a_valid_verdict_counts_when_the_session_exits_nonzero():
    """The timeout salvage's twin (#957): the verdict file is unlinked at
    dispatch, so a valid one on disk is this round's however the session
    ended — a SIGTERM'd worker, a send the harness lost after the turn.
    Ruling it `blocked` threw away a committed round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", exited_with(143, {"outcome": "done",
                                              "summary": "built, then cut"})),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        nudges = []
        r._nudge = lambda prompt, cwd, sid, label, role, retry=True: \
            nudges.append(prompt)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not nudges, "a complete verdict needs no nudge"
        assert not (slice_dir / "bailout.json").exists()
        assert ("code-writer", "done") in [
            (h["role"], h["outcome"])
            for h in load_state(slice_dir)["history"]]
        assert ("session ended rc=143 but had written "
                "executor_result_r1.json — salvaged") \
            in (slice_dir / "log.txt").read_text()


def test_a_cards_list_in_a_verdict_is_logged_and_dropped():
    """A pre-0.5.0 register on an installed clone still emits `cards`; the
    real _spawn takes the verdict, notes the list once, and moves on — no
    protocol failure."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "built",
                             "cards": ["stale line pointer in D31"]}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "docs"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert "verdict carried a `cards` list — ignored" in log
        assert "cards" not in load_state(slice_dir)
        assert "stale line pointer" not in load_report(slice_dir)


def test_a_nudge_is_sent_with_no_agent_named():
    """A nudge resumes a session by its id and names no agent, the verdict's
    and the commit's in both loops alike, so its create carries no `--agent`:
    kc does not validate the name, and would take `dev:None` as one."""
    assert "--agent" not in _create_args()
    assert "--agent" not in _create_args(resume_session="sess-1")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        sent = []

        def session(**kw):
            sent.append(kw)
            result = kc_session.SessionResult()
            result.result_text = "committed"
            return 0, result

        with patched(kc_session, run_kc_session=session):
            r._nudge("commit it", repo, "sess-1", "[t]", "code-writer")
        [nudge] = sent
        assert nudge["resume_session"] == "sess-1"
        assert nudge.get("agent") is None


def test_every_role_is_dispatched_under_its_own_timeout():
    """The line closing a prompt says the timeout run_kc_session is called
    with, so what a role is told is right where the call is: every round of
    a slice, the test-fixer on a red gate and the wrap-up included, passes
    its role's own TIMEOUTS entry."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plant_waiting(slice_dir)
        script = [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = SpawningLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        roles = [role for role, _, _ in r.session_resumes]
        assert roles == ["code-writer", "test-fixer", "code-writer",
                         "code-reviewer", "doc-writer", "test-agent"]
        for role, resume, timeout in r.session_resumes:
            assert (resume, timeout) == (None, driver_config.TIMEOUTS[role]), role
        assert [s["timeout"] for s in r.wrap_up_sessions] == \
            [driver_config.TIMEOUTS["wrap-up"]]


FULL_ITEM = {"id": "V01", "area": "a", "description": "it works",
             "owed_after": "the promotion", "owed_act": "Promote it",
             "owed_how": "Run the job.", "owed_work": "card: measure it",
             "verdict": None, "rationale": "", "evidence": []}


def test_an_unknown_verification_key_bails():
    """A key this driver does not know is one it would silently ignore —
    at startup and when an agent writes one mid-run."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "verification.json").write_text(json.dumps({"items": [
            FULL_ITEM, dict(FULL_ITEM, id="V02", surprise=1, also=2)]}))
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 3
        assert not r.spawned
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "V02 `also`, V02 `surprise`" in bail["details"]
        assert "V01" not in bail["details"]
        assert f"plugin {OURS}" in bail["details"]

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def writes_unknown(loop):
            (slice_dir / "verification.json").write_text(json.dumps(
                {"items": [dict(FULL_ITEM, newer=True)]}))

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], writes_unknown),
                                     V["review_signoff"]], repo_root=repo)
        assert run_to_exit(r) == 3
        assert [s[0] for s in r.spawned] == ["code-writer"]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "V01 `newer`" in bail["details"]


def test_the_full_verification_schema_proceeds():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        assert set(FULL_ITEM) == role_verdicts.VERIFICATION_ITEM_KEYS
        (slice_dir / "verification.json").write_text(
            json.dumps({"items": [FULL_ITEM]}))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *VERDICT_TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script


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

