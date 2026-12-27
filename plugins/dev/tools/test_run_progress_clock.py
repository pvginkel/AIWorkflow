"""Tests for run_progress — a step's conversations, what counts as its time, and the mark
of a gate that runs long.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_progress_clock.py` or via pytest.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import detached_run  # noqa: E402
import kc_session  # noqa: E402
import step_lists  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched, run_loop  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit, wait  # noqa: E402
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    green_sweep,
    load_state,
    make_slice,
    merged_state,
    plant_waiting,
    rc,
    resume_state,
)
from testkit_step_lists import advancing, fake_clock, pilot, progress_of  # noqa: E402
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- a step's conversations, its whole duration and its gate mark --------------

def step_on_disk(slice_dir, code):
    return next(s for s in load_state(slice_dir)["progress"]
                if s["code"] == code)


def conversations_on_disk(slice_dir):
    """Each step's conversations as `wait` would find them now."""
    return {s["code"]: s["conversations"]
            for s in load_state(slice_dir)["progress"]
            if s.get("conversations")}


def test_each_rounds_session_is_on_its_step_while_the_round_runs():
    """AIWF-184/188: a round's session is on its step from the moment the
    loop notes it, on disk for the next `wait` — the writer's, the gate's
    test-fixer's in the code step, the reviewer's, Acceptance's and the
    doc phase's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []

        def noting(loop):
            seen.append(conversations_on_disk(loop.slice_dir))

        script = [
            ("code-writer", {"outcome": "done", "summary": "built"}, noting),
            (*FIXER_ISSUES, noting),
            ("code-writer", {"outcome": "done", "summary": "fixed"}, noting),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"},
             noting),
            ("doc-writer", {"outcome": "done", "summary": "ok"}, noting),
            ("test-agent", {"outcome": "clean", "summary": "ok"}, noting)]
        r = SpawningLoop(slice_dir, script, repo_root=repo,
                         gates=[False, True])
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        code = {"P1.code": ["sess-1"]}
        fixed = {"P1.code": ["sess-1", "sess-2"]}
        assert seen == [
            code, fixed, fixed | {"P1.code-2": ["sess-3"]},
            fixed | {"P1.code-2": ["sess-3"], "review": ["sess-4"]},
            fixed | {"P1.code-2": ["sess-3"], "review": ["sess-4"],
                     "docs": ["sess-5"]},
            fixed | {"P1.code-2": ["sess-3"], "review": ["sess-4"],
                     "docs": ["sess-5"], "acceptance": ["sess-6"]}]
        # the sweep spawns no session of its own
        assert "sweep" not in conversations_on_disk(slice_dir)


def test_the_wrap_ups_session_is_on_its_step_while_it_runs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plant_waiting(slice_dir)
        seen = []
        r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(
                             repo, then=lambda loop: seen.append(
                                 conversations_on_disk(loop.slice_dir))))])
        assert run_to_exit(r) == 0
        assert seen == [{"wrap-up": ["sess-wrap-1"]}]
        assert step_on_disk(slice_dir, "wrap-up")["conversations"] == [
            "sess-wrap-1"]


def test_a_usage_halts_sleep_is_no_time_of_the_step_it_falls_in():
    """AIWF-198: the step's clock stands paused through the session-limit
    sleep and runs again for the redispatch; its duration is the two
    sessions' time alone. The limit resets three hours from now, not at a
    fixed hour: the sleep to it is by the real clock."""
    resets = (datetime.now() + timedelta(hours=3)).strftime("%I:%M%p")
    limit = f"You've hit your session limit · resets {resets}"
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", limit, advancing(clock, 60)),
            ("code-writer", {"outcome": "done", "summary": "built"},
             advancing(clock, 300)),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"},
             advancing(clock, 30)),
            ("doc-writer", {"outcome": "done", "summary": "ok"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"})]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        paused = []

        def sleep(seconds):
            r.sleeps.append(seconds)
            paused.append(step_on_disk(slice_dir, "P1.code").get("paused"))
            clock[0] += timedelta(seconds=seconds)

        r._sleep = sleep
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert sum(r.sleeps) > 3600
        assert set(paused) == {step_lists.USAGE_HALT}
        progress = load_state(slice_dir)["progress"]
        assert [(s["code"], s["duration"]) for s in progress[:3]] == [
            ("P1.code", 360), ("sweep", 0), ("review", 30)]
        assert not any("paused" in s for s in progress)


def test_a_stop_banks_its_step_and_the_wait_on_the_operator_is_not_its_time():
    """The exit banks the active step's clock; the days the run then stands
    stopped are not the step's, and the resume counts on from what it ran."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "stop"},
             advancing(clock, 100))], repo_root=repo)
        assert run_to_exit(r) == 3
        test = step_on_disk(slice_dir, "acceptance")
        assert test["state"] == "active" and test["spent"] == 100
        assert "started" not in test
        clock[0] += timedelta(days=2)    # the operator answers
        r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert step_on_disk(slice_dir, "acceptance")["duration"] == 100


def test_a_killed_drivers_round_counts_whole_up_to_its_last_sign_of_life():
    """No exit on record: the stretch the dead driver's step ran is banked
    up to log.txt's last write, read before the resume writes a line, and so
    is the gate it left running; a clean exit's banked time stands as it is
    whatever the log says."""
    t0 = datetime(2026, 11, 1, 9, 0).astimezone()
    for killed in (True, False):
        with tempfile.TemporaryDirectory() as tmp, \
                fake_clock(t0 + timedelta(days=1)):
            slice_dir, repo = make_slice(tmp)
            state = resume_state(PROJECT, stage="gate")
            step = {"code": "P1.code", "label": "P1 · First",
                    "state": "active", "spent": 120, "kind": "code-writer"}
            if killed:
                step.update(started=t0.isoformat(),
                            gate_started=(t0 + timedelta(seconds=500))
                            .isoformat())
            else:
                state["exit"] = {"code": 4, "ts": t0.isoformat()}
            state["progress"] = [
                step, {"code": "P1.review", "label": "P1 · review",
                       "state": "pending"}]
            (slice_dir / "state.json").write_text(json.dumps(state))
            log = slice_dir / "log.txt"
            log.write_text("[09:10:00] [P1] the gate runs\n")
            seen = (t0 + timedelta(seconds=600)).timestamp()
            os.utime(log, (seen, seen))
            r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add("phase/074-P1")
            assert run_to_exit(r) == 0
            done = step_on_disk(slice_dir, "P1.code")
            if killed:
                assert done["duration"] == 120 + 600, done
                assert done["gate_s"] == 100
            else:
                assert done["duration"] == 120, done
            assert "gate_started" not in done


def test_a_sweep_and_a_review_the_run_goes_past_are_done_unrun():
    """AIWF-199: a seeded sweep or review the run never takes — here the full
    run on record stands, and every phase was reviewed by the plugin that
    merged it — is done with no time of its own, as an unrun wrap-up is; the
    steps that ran have theirs."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "sweep", **green_sweep(repo), progress=[
            {"code": "P1.code", "label": "P1 · First", "state": "done"},
            {"code": "P1.review", "label": "P1 · review", "state": "done"},
            *[{"code": c, "label": c, "state": "pending"}
              for c in ("sweep", "review", "wrap-up", "docs", "delivery",
                        "acceptance")]])
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL,
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [s[0] for s in r.spawned] == ["doc-writer", "test-agent"]
        assert r.sweep_calls == []
        progress = load_state(slice_dir)["progress"]
        assert progress_of(load_state(slice_dir)) == [
            (c, "done") for c in ("P1.code", "P1.review", "sweep", "review",
                                  "wrap-up", "docs", "delivery",
                                  "acceptance")]
        durations = {s["code"]: s.get("duration") for s in progress}
        assert [c for c, spent in durations.items() if spent is None] == [
            "P1.code", "P1.review", "sweep", "review", "wrap-up"]
        assert all(isinstance(durations[c], int)
                   for c in ("docs", "delivery", "acceptance"))


def test_a_code_round_long_in_its_gate_is_marked_from_the_gate_on_and_into_done():
    """D3: a `wait` while the gate runs marks the round's step as soon as
    the gate has run past the repo's `gate_mark_minutes`, and the mark is
    kept on the step to its done publication. The review is not marked."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir, repo = make_slice(
            tmp, config=rc() + "[progress]\ngate_mark_minutes = 1\n")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        real = r._run_gate
        published = []

        def publish_now():
            with pilot() as fake:
                code, _, _ = wait(slice_dir)
            assert code == detached_run.WAIT_RUNNING
            step = next(s for s in fake.sent[0] if s["code"] == "P1.code")
            published.append((step["state"], step["marked"]))

        def gate(*args, **kwargs):
            clock[0] += timedelta(seconds=30)
            publish_now()                     # half a minute in
            clock[0] += timedelta(seconds=60)
            publish_now()                     # past the minute
            return real(*args, **kwargs)

        r._run_gate = gate
        with patched(step_lists, gate_mark_minutes=lambda root=None: 1):
            assert run_to_exit(r) == 0
            with pilot() as fake:
                wait(slice_dir)
        assert published == [("active", False), ("active", True)]
        done = step_on_disk(slice_dir, "P1.code")
        assert (done["marked"], done["gate_s"], done["duration"]) == (
            True, 90, 90)
        [sent] = [s for s in fake.sent[-1] if s["code"] == "P1.code"]
        assert (sent["state"], sent["marked"], sent["duration"]) == (
            "done", True, 90)
        assert not step_on_disk(slice_dir, "review").get("marked")


def test_a_rounds_gate_time_is_its_gates_its_re_gate_and_its_run_on_the_base():
    """What counts toward the mark: the driver's own gate runs in the round
    — the gate, the measurement's re-gate and its run on the merge base —
    and not the test-fixer's session, which is the round's time all the
    same."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], (*FIXER_ISSUES, advancing(clock, 100)),
            V["exec_done"], V["review_signoff"], *TAIL],
            gates=[False, True], repo_root=repo)
        gate, base = r._run_gate, r._base_exec

        def timed(real, seconds):
            def run(*args, **kwargs):
                clock[0] += timedelta(seconds=seconds)
                return real(*args, **kwargs)
            return run

        r._run_gate, r._base_exec = timed(gate, 10), timed(base, 20)
        assert run_to_exit(r) == 0
        first = step_on_disk(slice_dir, "P1.code")
        assert (first["gate_s"], first["duration"]) == (40, 140)
        assert step_on_disk(slice_dir, "P1.code-2")["gate_s"] == 10


def test_a_dry_run_writes_no_list():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert not e.code, f"the dry run exited {e.code}"
        assert not (slice_dir / "state.json").exists()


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
