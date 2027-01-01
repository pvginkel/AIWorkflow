"""Tests for run_sessions.py — the halts: Pilot's halt file at each safe point of a run, and a
usage limit that no wait covers, wherever a session meets it. With what the resume then goes
on with.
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

import detached_run  # noqa: E402
import kc_session  # noqa: E402
import loop_halts  # noqa: E402
from testkit_driver import patched, run_loop  # noqa: E402
from testkit_fixes import FixesLoop, fixes_to_exit, fixes_world, ruled_fix  # noqa: E402
from testkit_git import plain_git  # noqa: E402
from testkit_loop import (  # noqa: E402
    SESSION_LIMIT_TEXT,
    TAIL,
    WEEKLY_LIMIT_TEXT,
    ScriptedLoop,
    SpawningLoop,
    V,
    halt_file,
    raises_the_halt,
    run_to_exit,
    same_repos,
)
from testkit_script import CLEAN, DONE, SIGNOFF, fixer_commits  # noqa: E402
from testkit_slice import (  # noqa: E402
    load_state,
    make_slice,
    plant_waiting,
    pushes,
    rc,
    sibling_phase_slice,
)
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- Pilot's halt: the halt file, the safe points, exit 7 --------------------
#
# Pilot writes its halt file while a usage halt or the project's pause holds
# (docs/pilot.md § The nudge and the halt). The run stops at its next safe
# point — nothing in flight — with state.json current, exits 7, and the
# resume carries on from where it stood once the file is gone.

def test_a_halt_at_the_start_runs_nothing_and_records_nothing():
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp)
        halt.touch()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(r) == 7
        assert not r.spawned
        assert not (slice_dir / "state.json").exists(), (
            "a refused start leaves no record: the next start is not a "
            "--resume")
        assert f"Halted: {halt} is present" in err.getvalue()

        # A resume refused the same way leaves the record as it stood.
        state = {"slice": "074_test_slice", "exit": {"code": 7, "ts": "t"},
                 "halts": [{"at": "before P2", "run_phase": "phases",
                            "ts": "t"}]}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        assert load_state(slice_dir) == state


def test_a_halt_between_phases_stops_before_the_next_and_the_resume_goes_on():
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                  ("2", "Second")])
        script = [(*V["exec_done"], raises_the_halt(halt))]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        assert [(role, pid) for role, pid, *_ in r.spawned] == [
            ("code-writer", "1")]
        state = load_state(slice_dir)
        assert state["exit"]["code"] == 7
        assert state["run_phase"] == "phases"
        [stop] = state["halts"]
        assert (stop["at"], stop["run_phase"]) == ("before P2", "phases")
        assert state["phases"]["1"]["status"] == "merged"
        assert "2" not in state["phases"]
        assert not state.get("bailouts")
        assert not (slice_dir / "bailout.json").exists()
        assert f"HALTED before P2: {halt} is present" in \
            (slice_dir / "log.txt").read_text()

        halt.unlink()
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert r2.spawned[0][:3] == ("code-writer", "2", 1)
        assert load_state(slice_dir)["review"]["reviewed"] == ["1", "2"]
        assert load_state(slice_dir)["halts"] == [stop]


def test_a_halt_before_a_session_banks_its_round_for_the_resume():
    """The round's number is drawn and the in-flight record written before
    the halt point, as before an interrupt at the same place: the resume
    dispatches it fresh, under the same number, with nothing counted twice."""
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "done", "summary": "built"})]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        swept = r._run_sweep_cmd

        def halts(root, component, verb, *args):
            if verb == "test":      # the last command before the review
                halt.touch()
            return swept(root, component, verb, *args)
        r._run_sweep_cmd = halts
        with patched(kc_session, run_kc_session=r.run_kc_session), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        state = load_state(slice_dir)
        flight = state["in_flight"]
        assert (flight["role"], flight["phase"], flight["round"],
                flight["session"]) == ("code-reviewer", None, 1, None)
        assert state["halts"][-1]["at"] == \
            "before the [slice review] session"
        assert "code-reviewer" not in [h["role"] for h in state["history"]]
        assert "[slice review] session starting" not in \
            (slice_dir / "log.txt").read_text()

        halt.unlink()
        script = [("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
                  ("doc-writer", {"outcome": "done", "summary": "ok"}),
                  ("test-agent", {"outcome": "clean", "summary": "ok"})]
        r2 = SpawningLoop(slice_dir, script, resume=True, repo_root=repo)
        # the repo as the halted run left it: the writer's commit on P1
        r2.fake_git = r2.git = r.fake_git
        r2.git_ok, r2.git_raw = r.fake_git.ok, r.fake_git.raw
        with patched(kc_session, run_kc_session=r2.run_kc_session):
            assert run_to_exit(r2) == 0
        assert r2.session_resumes[0][:2] == ("code-reviewer", None), (
            "dispatched fresh: there was no session to reattach")
        state = load_state(slice_dir)
        assert state["review"]["runs"] == 1
        assert state["phases"]["1"]["executor_rounds"] == 1


def test_a_halt_ends_the_session_limit_sleep_and_stops_before_the_redispatch():
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [("code-writer", SESSION_LIMIT_TEXT)],
                         repo_root=repo)

        def sleep(seconds):
            r.sleeps.append(seconds)
            halt.touch()   # Pilot's halt begins during the wait

        r._sleep = sleep
        with patched(kc_session, run_kc_session=r.run_kc_session), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        assert r.sleeps == [loop_halts.HALT_POLL], (
            "the file is looked for before every step of the sleep")
        state = load_state(slice_dir)
        assert state["in_flight"]["round"] == 1
        assert state["phases"]["1"]["executor_rounds"] == 1
        assert state["halts"][-1]["at"] == \
            "before the [P1] [code-writer] session"
        log = (slice_dir / "log.txt").read_text()
        assert "halt requested — the session-limit sleep ends early" in log


# -- a usage limit no wait covers: the driver's own halt (AIWF-327) ----------
#
# PilotApp slice 074 P4 (2026-12-10): the weekly limit ended the code-writer's
# session before Pilot had written its halt file. The driver spent the nudge
# and two recoveries on it, bailed `blocked`, and the stage was sent to
# diagnose it.

def limited(slice_dir, script, resume_of=None, **kw):
    """A SpawningLoop run to its exit, `resume_of` the one it resumes: (the
    loop, its exit code, what it printed on stderr)."""
    r = SpawningLoop(slice_dir, script, resume=resume_of is not None, **kw)
    if resume_of is not None:   # the repo as that run left it
        r.fake_git = r.git = resume_of.fake_git
        r.git_ok, r.git_raw = r.fake_git.ok, r.fake_git.raw
    err = io.StringIO()
    with patched(kc_session, run_kc_session=r.run_kc_session), \
            contextlib.redirect_stderr(err):
        code = run_to_exit(r)
    return r, code, err.getvalue()


def halted_at_the_limit(slice_dir, where):
    """The record of the run's last halt, checked: at `where`, with the
    notice and its reset, and no bail beside it."""
    state = load_state(slice_dir)
    stop = state["halts"][-1]
    assert (stop["at"], stop["limit"]) == (where, WEEKLY_LIMIT_TEXT)
    reset = datetime.fromisoformat(stop["resets_at"])
    assert reset == loop_halts.parse_session_limit_reset(WEEKLY_LIMIT_TEXT)
    assert state["exit"]["code"] == 7 and not state.get("bailouts")
    assert not (slice_dir / "bailout.json").exists()
    return stop


def test_the_weekly_limit_halts_the_run_and_the_resume_takes_the_round_up():
    """The session that met it, one its verdict nudge met it in, and a resume
    before the reset: exit 7 with no nudge, no wait and no bail, and then the
    same round, in the same session."""
    for first in ([("code-writer", WEEKLY_LIMIT_TEXT)],
                  [("code-writer", "worked, and forgot the verdict"),
                   ("code-writer", WEEKLY_LIMIT_TEXT)]):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, code, err = limited(slice_dir, first, repo_root=repo)
            assert code == 7 and not r.script and r.sleeps == []
            nudged = len(first) == 2
            stop = halted_at_the_limit(slice_dir, (
                "in a nudge of the [P1] [code-writer] session" if nudged
                else "in the [P1] [code-writer] session"))
            state = load_state(slice_dir)
            assert (stop["run_phase"], state["history"]) == ("phases", [])
            # the session's id is its first one: a nudge learns no other
            flight = state["in_flight"]
            assert (flight["role"], flight["phase"], flight["round"],
                    flight["session"]) == ("code-writer", "1", 1, "sess-1")
            said = (f"the account's usage limit ended the session "
                    f"({WEEKLY_LIMIT_TEXT})")
            lifts = f"once it has reset, {stop['resets_at']}"
            assert f"HALTED {stop['at']}: {said} — state.json is current; " \
                f"resume with --resume {lifts}\n" \
                in (slice_dir / "log.txt").read_text()
            assert f"Halted {stop['at']}: {said} — resume with --resume " \
                f"{lifts}." in err
            assert detached_run._ended_lines(7, slice_dir) == [
                "ended: exit 7",
                f"halted: {stop['at']} — the account's usage limit, resets "
                f"{stop['resets_at']}: {WEEKLY_LIMIT_TEXT}"]

            # too early: the same halt again, and nothing drawn
            r, code, _ = limited(slice_dir, [
                ("code-writer", WEEKLY_LIMIT_TEXT)], r, repo_root=repo)
            assert code == 7
            assert r.session_resumes[0][:2] == ("code-writer", "sess-1")
            halted_at_the_limit(slice_dir, "in the [P1] [code-writer] session")

            r, code, _ = limited(slice_dir, [
                ("code-writer", DONE), ("code-reviewer", SIGNOFF),
                ("doc-writer", DONE), ("test-agent", CLEAN)],
                r, repo_root=repo)
            assert code == 0 and not r.script
            assert r.session_resumes[0][:2] == ("code-writer", "sess-1")
            assert "was interrupted mid-run" in r.session_prompts[0][1]
            state = load_state(slice_dir)
            assert state["phases"]["1"]["executor_rounds"] == 1
            assert [(h["round"], h["outcome"]) for h in state["history"]
                    if h["role"] == "code-writer"] == [(1, "done")]
            assert len(state["halts"]) == 2


def test_the_weekly_limit_counts_no_round_of_any_role():
    """The review, Acceptance and the doc-writer, each met by the limit
    once."""
    script = [("code-writer", DONE), ("code-reviewer", SIGNOFF),
              ("doc-writer", DONE), ("test-agent", CLEAN)]
    for i, (role, _) in enumerate(script[1:], 1):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, code, _ = limited(
                slice_dir, [*script[:i], (role, WEEKLY_LIMIT_TEXT)],
                repo_root=repo)
            assert code == 7 and not r.script, role
            r, code, _ = limited(slice_dir, script[i:], r, repo_root=repo)
            assert code == 0 and not r.script, role
            resumed = r.session_resumes[0][1]
            assert resumed is not None, role
            state = load_state(slice_dir)
            assert [h["outcome"] for h in state["history"]
                    if h["role"] == role] == [script[i][1]["outcome"]]
            assert (state["review"]["runs"], state["test_rounds"],
                    state["phases"]["1"]["executor_rounds"]) == (1, 1, 1)


def test_the_weekly_limit_in_a_role_never_reattached_dispatches_it_afresh():
    """A phase gate's test-fixer: the gate is red again on the resume, and a
    new session takes the same round, with the prompt of a first dispatch."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, code, _ = limited(slice_dir, [
            ("code-writer", DONE), ("test-fixer", WEEKLY_LIMIT_TEXT)],
            repo_root=repo, gates=[False])
        assert code == 7 and not r.script
        halted_at_the_limit(slice_dir, "in the [P1] [test-fixer] session")
        flight = load_state(slice_dir)["in_flight"]
        assert (flight["role"], flight["round"], flight["session"]) == (
            "test-fixer", 1, "sess-2")
        r, code, _ = limited(slice_dir, [
            ("test-fixer", CLEAN, fixer_commits()),
            ("code-reviewer", SIGNOFF), ("doc-writer", DONE),
            ("test-agent", CLEAN)], r, repo_root=repo, gates=[False])
        assert code == 0 and not r.script
        assert r.session_resumes[0][:2] == ("test-fixer", None)
        assert "was interrupted mid-run" not in r.session_prompts[0][1]
        assert [(h["round"], h["outcome"])
                for h in load_state(slice_dir)["history"]
                if h["role"] == "test-fixer"] == [(1, "clean")]


def test_a_verdict_written_before_the_limit_stands():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def wrote(loop):
            loop._pending[1].write_text(json.dumps(DONE))

        r, code, _ = limited(slice_dir, [
            ("code-writer", WEEKLY_LIMIT_TEXT, wrote),
            ("code-reviewer", WEEKLY_LIMIT_TEXT)], repo_root=repo)
        assert code == 7 and not r.script
        halted_at_the_limit(slice_dir, "in the [slice review] session")
        assert [h["outcome"] for h in load_state(slice_dir)["history"]
                if h["role"] == "code-writer"] == ["done"]


def test_the_weekly_limit_in_the_wrap_up_leaves_it_for_the_resume():
    """No soft failure and no leave-out: the stage starts over."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WEEKLY_LIMIT_TEXT,)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        halted_at_the_limit(slice_dir, "in the [wrap-up] session")
        state = load_state(slice_dir)
        assert state["run_phase"] == "wrap-up"
        assert state["wrap_up"]["outcome"] is None and not state["in_flight"]
        r2 = ScriptedLoop(slice_dir, r.script, resume=True, repo_root=repo,
                          wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        same_repos(r2, r)
        assert run_to_exit(r2) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"


def test_the_weekly_limit_halts_the_fixes_pass_and_the_same_command_goes_on():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(WEEKLY_LIMIT_TEXT,)])
        with contextlib.redirect_stderr(io.StringIO()) as err:
            assert fixes_to_exit(r) == 7
        stop = halted_at_the_limit(w.slice_dir, "in the [fixes] session")
        assert stop["run_phase"] == "fixes"
        assert "— run `fixes` again once it has reset, " in err.getvalue()
        assert run_loop._wait_ended({"code": 7, "pass": "fixes"},
                                    w.slice_dir) == [
            "ended: exit 7",
            f"halted: in the [fixes] session — the account's usage limit, "
            f"resets {stop['resets_at']}: {WEEKLY_LIMIT_TEXT}"]
        assert load_state(w.slice_dir)["fixes"]["stage"] == "dispatch"


def test_a_halt_before_a_push_leaves_it_for_the_resume():
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp, config=rc(test=False))
        script = [V["exec_done"], V["review_signoff"],
                  (*V["doc_done"], raises_the_halt(halt))]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        assert pushes(r) == []
        assert load_state(slice_dir)["halts"][-1]["at"] == \
            f"before pushing main in {repo}"

        halt.unlink()
        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        r2.fake_git.unpushed[str(repo)] = "2"
        assert run_to_exit(r2) == 0
        assert pushes(r2) == [(str(repo), "main")]


def test_a_halt_passes_the_wrap_ups_leave_out_and_the_resume_starts_it_over():
    """Halted is a BaseException, as an interrupt is: the wrap-up's
    leave-out, which catches every Exception, does not swallow it."""
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        script = wrap_script(repo, sib)
        role, verdict, model = script[1]

        def hands_back(loop):
            model(loop)
            halt.touch()

        script[1] = (role, verdict, hands_back)
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 7
        assert not r.wrap_up_sessions
        state = load_state(slice_dir)
        assert state["run_phase"] == "wrap-up"
        assert state["wrap_up"]["outcome"] is None, "not left out"
        assert state["halts"][-1]["at"] == "before the [wrap-up] session"

        halt.unlink()
        r2 = ScriptedLoop(slice_dir, r.script, resume=True, repo_root=repo,
                          wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        same_repos(r2, r)
        assert run_to_exit(r2) == 0
        assert len(r2.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"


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
