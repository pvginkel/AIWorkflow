"""Tests for step_lists — the lists a launch and the close-out's `progress` publish to
Pilot, and the words of why a round repeats.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_step_lists.py` or via pytest.
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import detached_run  # noqa: E402
import loop_git  # noqa: E402
import step_lists  # noqa: E402
from testkit_detached_run import RUNNING_STATE, holding, run_record  # noqa: E402
from testkit_driver import patched, run_loop  # noqa: E402
from testkit_loop import wait  # noqa: E402
from testkit_slice import load_state  # noqa: E402
from testkit_step_lists import close_out_step, fake_clock, pilot, sent_step, steps_of  # noqa: E402
from testkit_verdicts import REVIEW_FINDINGS  # noqa: E402


def test_the_whys_of_a_review_and_a_stop_in_the_loops_words():
    assert step_lists.review_why({"outcome": "issues"}) == \
        "The reviewer found blocking issues"
    assert step_lists.review_why({"outcome": "critical", "findings": [
        dict(REVIEW_FINDINGS[1])]}) == "The reviewer found critical problems"
    assert step_lists.review_why({"outcome": "issues", "findings": [
        "not a finding", dict(REVIEW_FINDINGS[0], summary=" "),
        *REVIEW_FINDINGS]}) == "wrong branch on empty input"
    Bailout = run_loop.Bailout
    assert step_lists.resume_why(Bailout("operator_question", question=True,
                                         details="which?")) == \
        step_lists.QUESTION_WHY
    assert step_lists.resume_why(Bailout("run_action", question=True,
                                         details="run it")) == \
        "Follows what was pasted back on the action the run stopped on"
    assert step_lists.resume_why(Bailout(
        "timeout", details="code-writer exceeded 5400s")) == \
        "The round before ran out of time: code-writer exceeded 5400s"
    assert step_lists.resume_why(Bailout("service_oom_killed", details="x")) \
        == "Resumed after the run stopped: service oom killed"


def test_the_gate_mark_minutes_are_the_repos_and_forty_where_it_sets_none():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        assert step_lists.gate_mark_minutes(root) == 40
        (root / ".aiworkflowrc").write_text("[progress]\ngate_mark_minutes = 7\n")
        assert step_lists.gate_mark_minutes(root) == 7
        # a broken file refuses no publication
        (root / ".aiworkflowrc").write_text("[progress]\ngate_mark_minutes = 0\n")
        assert step_lists.gate_mark_minutes(root) == 40
        if shutil.which("git") is None:
            return
        (root / ".aiworkflowrc").write_text("[progress]\ngate_mark_minutes = 9\n")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / "sub").mkdir()
        with contextlib.chdir(root / "sub"):
            assert step_lists.gate_mark_minutes() == 9
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
        assert step_lists.gate_mark_minutes() == 40


def launch(slice_dir, resume, driver_list, mode="ok"):
    """`run --detach` with a driver that has seeded `driver_list` and
    started on it by the time the launcher reads it: what the launcher
    printed, and what reached Pilot. The repo it runs in is the record's own
    temporary folder, which has no `.aiworkflowrc`: the one the suite is
    started from may have one, whose steps the list would take."""
    def detach(body, log_path):
        state = _read_state(slice_dir)
        state["progress"] = driver_list
        (slice_dir / "state.json").write_text(json.dumps(state))
        return 4242, 0, ""

    out = io.StringIO()
    args = type("Args", (), {
        "slice_dir": str(slice_dir), "resume": resume, "verbose": False,
        "dry_run": False, "detach": True, "step": None,
        "spec_push": False})()
    with pilot(mode) as fake, \
            patched(detached_run, detach=detach), \
            patched(loop_git, _git_toplevel=lambda: slice_dir.parents[1]), \
            contextlib.redirect_stdout(out):
        run_loop.cmd_run(args)
    return out.getvalue(), fake.sent


def _read_state(slice_dir):
    path = slice_dir / "state.json"
    return json.loads(path.read_text()) if path.exists() else {}


def test_a_fresh_detached_run_lists_every_step_pending_before_its_first_wait():
    """AIWF-200: the launcher sends the seeded list with every step pending
    before it hands the run back, whatever the driver started meanwhile, so
    each step stands listed ahead on Pilot's side; the first `wait` sends it
    as it stands. A refused send never fails the launch."""
    driver_list = [
        {"code": "P1.code", "label": "P1 · First", "state": "active",
         "kind": "code-writer", "started": "2026-11-20T09:00:00+01:00",
         "conversations": ["sess-1"]},
        {"code": "P1.review", "label": "P1 · review", "state": "pending",
         "kind": "review"},
        {"code": "sweep", "label": "Full test run", "state": "pending",
         "kind": "sweep"}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp)
        out, sent = launch(slice_dir, False, driver_list)
        assert out.splitlines()[-2].startswith("next: ")
        assert sent == [[
            {"code": "P1.code", "label": "P1 · First", "state": "pending",
             "kind": "code-writer", "marked": False,
             "conversations": ["sess-1"]},
            {"code": "P1.review", "label": "P1 · review", "state": "pending",
             "kind": "review", "marked": False, "conversations": []},
            {"code": "sweep", "label": "Full test run", "state": "pending",
             "kind": "sweep", "marked": False, "conversations": []}]]
        with pilot() as fake, holding(slice_dir):
            assert wait(slice_dir)[0] == detached_run.WAIT_RUNNING
        assert [s["state"] for s in fake.sent[0]] == [
            "active", "pending", "pending"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp)
        out, sent = launch(slice_dir, False, driver_list, mode="refused")
        assert len(sent) == 1 and out.splitlines()[-2].startswith("next: ")
        assert "[launch] Pilot progress not published: Pilot refused it" \
            in (slice_dir / "log.txt").read_text()


def test_a_resumed_detached_run_lists_its_steps_as_they_stood_before_it():
    """AIWF-200's comment: a resume's launcher sends the list state.json
    held before the driver was spawned — done steps done, with their time,
    the step the stop left active still active, the rest pending — not
    what the driver has moved on to since, so a step it starts after the
    launch stood on the work item's first list. One with no list sends
    nothing, and a refused send never fails the launch."""
    stood = [
        {"code": "P1.code", "label": "P1 · First", "state": "done",
         "kind": "code-writer", "duration": 600, "spent": 600,
         "conversations": ["sess-1"]},
        {"code": "P1.review", "label": "P1 · review", "state": "active",
         "kind": "review", "spent": 90, "conversations": ["sess-2"]},
        {"code": "sweep", "label": "Full test run", "state": "pending",
         "kind": "sweep"}]
    moved = [dict(stood[0]), dict(stood[1], state="done", duration=95),
             dict(stood[2], state="active")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=dict(RUNNING_STATE, progress=stood))
        out, sent = launch(slice_dir, True, moved)
        assert out.splitlines()[-2].startswith("next: ")
        assert sent == [[
            {"code": "P1.code", "label": "P1 · First", "state": "done",
             "kind": "code-writer", "duration": 600, "marked": False,
             "conversations": ["sess-1"]},
            {"code": "P1.review", "label": "P1 · review", "state": "active",
             "kind": "review", "marked": False, "conversations": ["sess-2"]},
            {"code": "sweep", "label": "Full test run", "state": "pending",
             "kind": "sweep", "marked": False, "conversations": []}]]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=dict(RUNNING_STATE))
        out, sent = launch(slice_dir, True, steps_of("P1.code",
                                                     state="active"))
        assert sent == [] and out.splitlines()[-2].startswith("next: ")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp, state=dict(RUNNING_STATE, progress=stood))
        out, sent = launch(slice_dir, True, moved, mode="refused")
        assert len(sent) == 1 and out.splitlines()[-2].startswith("next: ")


DONE_RUN = [{"code": "wrap-up", "label": "Wrap-up", "state": "done",
             "kind": "wrap-up", "duration": 50, "spent": 50}]


def done_run(tmp, **extra):
    return run_record(tmp, state={
        "run_phase": "done", "exit": {"code": 0, "ts": "2026-11-15T10:00:00+00:00"},
        "updated_at": "2026-11-15T10:00:00+00:00", "progress": DONE_RUN,
        **extra})


def test_a_continuation_with_no_fixes_pass_publishes_its_close_out_alone():
    """`--close-out pending`, in a call of its own, then `active`, then
    `done` with the seconds between: the continuation's list is the
    close-out's step alone, never the run's, kept in state.json between the
    calls, and the run's record is left as the run left it."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir = done_run(tmp)
        with pilot() as fake:
            assert close_out_step(slice_dir, "pending") == (0, "", "")
            assert close_out_step(slice_dir, "active") == (0, "", "")
            clock[0] += timedelta(minutes=12, seconds=3)
            assert close_out_step(slice_dir, "done") == (0, "", "")
        assert fake.sent == [[sent_step("close-out", "pending")],
                             [sent_step("close-out", "active")],
                             [sent_step("close-out", "done", 723)]]
        state = load_state(slice_dir)
        assert state["progress"] == DONE_RUN
        assert state["updated_at"] == "2026-11-15T10:00:00+00:00"
        [step] = state["close_out_progress"]
        assert (step["code"], step["state"], step["duration"]) == (
            "close-out", "done", 723)
        # a later continuation, a work item of its own, starts a list anew
        with pilot() as fake:
            close_out_step(slice_dir, "pending")
        assert fake.sent == [[sent_step("close-out", "pending")]]


def test_close_out_start_lists_the_step_then_starts_it_in_one_call():
    """`--close-out start` is `pending` then `active`: two publications, the
    pending one first, so that Pilot holds the step listed ahead of its
    start — and a later continuation's `start` begins a list anew, as its
    `pending` did. `done` after it times the step from the start."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir = done_run(tmp, close_out_progress=[
            {"code": "close-out", "label": "Close-out", "state": "done",
             "kind": "close-out", "duration": 60},
            {"code": "fixes", "label": "Fixes", "state": "done",
             "kind": "fixes", "duration": 30}])
        with pilot() as fake:
            assert close_out_step(slice_dir, "start") == (0, "", "")
            [step] = load_state(slice_dir)["close_out_progress"]
            assert (step["code"], step["state"]) == ("close-out", "active")
            clock[0] += timedelta(minutes=2)
            assert close_out_step(slice_dir, "done") == (0, "", "")
        assert fake.sent == [[sent_step("close-out", "pending")],
                             [sent_step("close-out", "active")],
                             [sent_step("close-out", "done", 120)]]
        state = load_state(slice_dir)
        assert state["progress"] == DONE_RUN
        assert state["updated_at"] == "2026-11-15T10:00:00+00:00"
    # refused under a running driver, as every other value is
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = done_run(tmp)
        with pilot() as fake, holding(slice_dir):
            code, out, err = close_out_step(slice_dir, "start")
        assert (code, out, fake.sent) == (2, "", [])
        assert "close_out_progress" not in load_state(slice_dir)


def test_progress_takes_start_and_the_three_states_and_nothing_else():
    parsed = []
    for value in ("start", "pending", "active", "done"):
        argv = ["run_loop.py", "progress", "/s/074_x", "--close-out", value]
        with patched(step_lists, cmd_progress=lambda args: parsed.append(args)), \
                patched(sys, argv=argv):
            run_loop.main()
    assert [a.close_out for a in parsed] == ["start", "pending", "active",
                                             "done"]
    for argv in (["/s/074_x", "--close-out", "begun"], ["/s/074_x"]):
        with patched(sys, argv=["run_loop.py", "progress", *argv]), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                run_loop.main()
            except SystemExit as e:
                assert e.code == 2, argv
            else:
                raise AssertionError(f"{argv} was taken")
    assert "--close-out start|done|pending|active" in run_loop.__doc__


def test_a_close_out_done_with_no_active_before_it_carries_no_duration():
    for first in (None, "pending"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = done_run(tmp)
            with pilot() as fake:
                if first:
                    close_out_step(slice_dir, first)
                assert close_out_step(slice_dir, "done") == (0, "", "")
            assert fake.sent[-1] == [sent_step("close-out", "done")]


def test_close_out_progress_is_refused_under_a_running_driver_or_no_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = done_run(tmp)
        with pilot() as fake, holding(slice_dir):
            code, out, err = close_out_step(slice_dir, "done")
        assert (code, out, fake.sent) == (2, "", [])
        assert "run.lock is held" in err
        assert "close_out_progress" not in load_state(slice_dir)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(tmp)
        code, _, err = close_out_step(slice_dir, "pending")
        assert code == 2 and "state.json" in err


def launch_fixes(slice_dir, driver_state):
    """`fixes --detach` with a pass that has written `driver_state`'s lists
    by the time the launcher could read them: what reached Pilot."""
    def detach(body, log_path):
        state = _read_state(slice_dir)
        state.update(driver_state)
        (slice_dir / "state.json").write_text(json.dumps(state))
        return 4242, 0, ""

    out = io.StringIO()
    args = type("Args", (), {"slice_dir": str(slice_dir), "verbose": False,
                             "detach": True, "spec_push": False,
                             "go_on": None, "leave_out": None})()
    with pilot() as fake, patched(detached_run, detach=detach), \
            contextlib.redirect_stdout(out):
        run_loop.cmd_fixes(args)
    assert out.getvalue().splitlines()[-2].startswith("next: ")
    return fake.sent


def test_the_fixes_launcher_adds_fixes_pending_to_the_continuations_list():
    """D2: before it hands back, the fixes pass's launcher publishes the
    continuation's list as it stood before the pass was spawned, `fixes`
    pending after the close-out, whatever the pass started meanwhile; a
    relaunch keeps the one `fixes` step as an earlier attempt left it, and
    a state from before the continuation's list moves a pass's step still
    in flight over from the run's."""
    active = {"code": "close-out", "label": "Close-out", "state": "active",
              "kind": "close-out", "started": "2026-11-20T09:00:00+01:00"}
    begun = {"close_out_progress": [
        dict(active, paused="fixes"),
        {"code": "fixes", "label": "Fixes", "state": "active", "kind": "fixes",
         "started": "2026-11-20T09:05:00+01:00"}]}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = done_run(tmp, close_out_progress=[active])
        assert launch_fixes(slice_dir, begun) == [[
            sent_step("close-out", "active"), sent_step("fixes", "pending")]]
    with tempfile.TemporaryDirectory() as tmp:
        left = {"code": "fixes", "label": "Fixes", "state": "active",
                "kind": "fixes", "spent": 40,
                "conversations": ["sess-wrap-1"]}
        slice_dir = done_run(tmp, close_out_progress=[active, left])
        assert launch_fixes(slice_dir, begun) == [[
            sent_step("close-out", "active"),
            sent_step("fixes", "active", conversations=["sess-wrap-1"])]]
    with tempfile.TemporaryDirectory() as tmp:
        old = {"code": "fixes", "label": "Fixes", "state": "active",
               "kind": "fixes"}
        slice_dir = done_run(tmp)
        state = load_state(slice_dir)
        state["progress"] = DONE_RUN + [old]
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert launch_fixes(slice_dir, {}) == [[sent_step("fixes", "active")]]


def test_a_fixes_pass_ending_banks_its_step_and_runs_the_close_out_again():
    """`fixes_ended`, at the pass's end, its exit or a killed driver's last
    sign of life: `fixes` banked up to it and the close-out's clock, paused
    for the pass, running from it; with no time known, the open stretch
    dropped and the close-out left paused. `take_close_out_steps` moves a
    pass's step still in flight over from the run's list of an older state,
    and leaves one an earlier continuation finished."""
    t0 = datetime(2026, 11, 20, 9, 0).astimezone()
    at = (t0 + timedelta(seconds=90)).isoformat()
    steps = [{"code": "close-out", "label": "Close-out", "state": "active",
              "spent": 10, "paused": "fixes"},
             {"code": "fixes", "label": "Fixes", "state": "active",
              "spent": 5, "started": t0.isoformat()}]
    close, fixes = step_lists.fixes_ended(steps, at)
    assert (close["started"], close.get("paused"), close["spent"]) == (
        at, None, 10)
    assert (fixes["spent"], fixes.get("started")) == (95, None)
    close, fixes = step_lists.fixes_ended(steps, None)
    assert (close["paused"], fixes["spent"], fixes.get("started")) == (
        "fixes", 5, None)
    halted = [dict(steps[0], paused=step_lists.USAGE_HALT)]
    assert step_lists.fixes_ended(halted, at) == halted
    old = {"code": "fixes", "label": "Fixes", "state": "active"}
    state = {"progress": DONE_RUN + [old]}
    assert step_lists.take_close_out_steps(state) == [old]
    assert state["progress"] == DONE_RUN
    state = {"progress": DONE_RUN + [dict(old, state="done")]}
    assert step_lists.take_close_out_steps(state) == []
    assert len(state["progress"]) == 2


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
