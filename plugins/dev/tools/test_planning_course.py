"""Tests for planning_course: a planning from its lock to its end. The close-out report is made
before the first pass, a start that has no slice.md, no plan.md or another loop on the slice is
refused, a rerun of a plan that is done stays done, and Pilot's halt and the account's usage limit
stop the loop where the rerun goes on.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_course.py` or via pytest.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import kc_session  # noqa: E402
import loop_halts  # noqa: E402
import loop_locks  # noqa: E402
import planning_basics  # noqa: E402
from testkit_driver import environment_id, patched  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    PLAN_HEADER,
    QUESTION,
    R_GO,
    R_ISSUES,
    W_DONE,
    W_Q,
    ScriptedLoop,
    asks_questions,
    commits,
    held_by,
    load_state,
    make_slice,
    run_to_exit,
    spawning_loop,
    wait,
    write_phases,
)


def test_fresh_slice_happy_path():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 0
        assert not loop.script
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]
        state = load_state(slice_dir)
        assert state["phase"] == "done"
        assert state["review_rounds"] == 1
        writer_prompt = loop.prompts[0][1]
        assert "requirements/rulings section is" in writer_prompt
        assert "keep the operator's words in it verbatim" in writer_prompt
        assert "Target:" in writer_prompt


def test_the_loop_creates_and_commits_the_close_out_report_first():
    """The plan loop is the first to run on a slice, so it is the one that
    creates the report — its store, before the first dispatch, committed by
    name — and every dispatch names it. A rerun leaves the existing store
    alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        report = slice_dir / "close-out.md"
        store = slice_dir / "close-out.json"
        seen_at_spawn = []

        def writer_effect(loop):
            seen_at_spawn.append(store.exists())
            write_phases(loop)

        loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writer_effect), R_ISSUES])
        assert run_to_exit(loop) == 4
        assert seen_at_spawn == [True], "the report predates the first dispatch"
        assert not (slice_dir / "close-out-record.md").exists(), "the run renders it"
        assert not report.exists()
        assert json.loads(store.read_text())["entries"] == []
        assert ("add", str(store)) in loop.git_calls
        commits = [c for c in loop.git_calls if c[:1] == ("commit",)]
        assert commits == [("commit", "-m", "slice 099: close-out report")]
        for role, prompt in loop.prompts:
            assert f"close-out report is {report}" in prompt, role
        # The rerun (fix pass) finds the store and neither recreates nor
        # recommits it; the writer's fix dispatch names it too.
        close_out_store.append_entry(slice_dir, "decision", "planning asked", "b",
                                     consequence="the rollout waits on it")
        rerun = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(rerun) == 0
        assert "D1 — planning asked" in close_out_worklist.list_view(slice_dir)
        assert not [c for c in rerun.git_calls if c[:1] == ("commit",)]
        assert f"close-out report is {report}" in rerun.prompts[0][1]


def test_the_loop_renders_no_report_at_any_exit():
    """What planning appends stays in the store — at a questions exit, at a
    bail, at exit 0 — and nothing is rendered beside it: the report is the
    run's to render, so a stop leaves no close-out.md or record in the
    folder, which the promotion would otherwise find untracked."""
    def appends(what):
        def effect(loop):
            write_phases(loop)
            asks_questions(QUESTION)(loop)
            close_out_store.append_entry(loop.slice_dir, "event", what, "b",
                                         consequence="none")
        return effect

    def nothing_rendered():
        return not any((slice_dir / name).exists()
                       for name in ("close-out.md", "close-out-record.md"))

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "questions",
                                                         "summary": "q"},
                                         appends("asked the operator"))])
        assert run_to_exit(loop) == 4
        assert "E1 — asked the operator" in close_out_worklist.list_view(slice_dir)
        assert nothing_rendered()
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]
        assert "close-out rendered" not in (slice_dir / "plan_log.txt").read_text()

        def fails(loop):
            appends("the run bailed")(loop)
            raise planning_basics.Bailout("protocol_failure", details="scripted")

        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"}, fails)])
        assert run_to_exit(loop) == 3
        assert "E2 — the run bailed" in close_out_worklist.list_view(slice_dir)
        assert nothing_rendered()
        assert not commits(loop)


def test_report_creation_failure_is_a_bail_not_a_traceback():
    """The report's git work runs under the loop's bail handler: a failing
    commit in the shared spec tree writes plan_bailout.json (exit 3)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)

        class GitFailsToCommit(ScriptedLoop):
            def git(self, *args):
                if args[:1] == ("commit",):
                    raise planning_basics.Bailout(
                        "protocol_failure", details="git commit failed: index.lock")
                return super().git(*args)

        loop = GitFailsToCommit(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "index.lock" in bail["details"]
        assert not loop.spawned, "nothing is dispatched without the report"


def test_rerun_after_done_stays_done():
    """Post-GO corrections are the session's own plan edits — a rerun of a
    completed loop spawns nothing and exits 0."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 0
        loop2 = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop2) == 0
        assert not loop2.spawned


def test_missing_slice_md_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "099_test_slice"
        slice_dir.mkdir()
        (slice_dir / "plan.md").write_text(PLAN_HEADER)
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 2


def test_missing_plan_md_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "099_test_slice"
        slice_dir.mkdir()
        (slice_dir / "slice.md").write_text("# s\n")
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 2


# -- one plan loop per slice --------------------------------------------------
#
# A project's environments share the spec repo's mount, so the flock on
# plan.lock reaches across them where `ps` does not. A second loop is refused
# before it reads or writes anything, naming the holder from the lock's note.

def folder_bytes(slice_dir):
    return {p.name: p.read_bytes() for p in slice_dir.iterdir()
            if p.is_file() and not p.name.endswith(".lock")}


def test_a_second_plan_loop_on_the_slice_is_refused_naming_the_holder():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        # what the first loop has written so far
        (slice_dir / "plan_state.json").write_text('{"phase": "writing"}\n')
        (slice_dir / "plan_log.txt").write_text("[03:00:00] the first loop\n")
        before = folder_bytes(slice_dir)
        first = held_by(slice_dir, "plan.lock", "env-a")
        try:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(loop) == 2
            text = err.getvalue()
            assert "another plan loop is running this slice" in text
            assert "  environment: env-a" in text
            assert f"  host: {loop_locks.socket.gethostname()}" in text
            assert f"  pid: {os.getpid()}" in text
            assert "  heartbeat: " in text
            assert "another environment" in text
            # nothing read, dispatched or written
            assert not loop.spawned and not loop.git_calls
            assert folder_bytes(slice_dir) == before
            assert loop_locks.lock_held(slice_dir / "plan.lock")
        finally:
            first.release()


def test_a_plan_loop_under_a_live_run_is_refused_and_lets_its_lock_go():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        before = folder_bytes(slice_dir)
        run = held_by(slice_dir, "run.lock", "env-b")
        try:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(loop) == 2
            text = err.getvalue()
            assert f"{slice_dir / 'run.lock'} is held — a run loop is " \
                   "running this slice" in text
            assert "  environment: env-b" in text
            assert "rewrites the queue it is executing" in text
            assert not loop.spawned and not loop.git_calls
            assert folder_bytes(slice_dir) == before
            assert not loop_locks.lock_held(slice_dir / "plan.lock")
        finally:
            run.release()
        # the run over, the loop walks in
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0


def test_the_plan_loop_records_its_driver_and_lets_the_lock_go_at_every_exit():
    """plan_state.json says where the loop runs, on every run, and the lock
    is held for the whole run and free after it — whatever the exit. The
    loop only probes run.lock: it never creates it."""
    def look(loop):
        seen.append((loop_locks.lock_held(slice_dir / "plan.lock"),
                     load_state(slice_dir)["driver"]))
        write_phases(loop)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []
        with environment_id("env-a"):
            loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], look), R_GO])
            assert run_to_exit(loop) == 0
        driver = load_state(slice_dir)["driver"]
        assert seen == [(True, driver)]
        assert driver == {"environment": "env-a",
                          "host": loop_locks.socket.gethostname(),
                          "pid": os.getpid(), "started": driver["started"]}
        assert not loop_locks.lock_held(slice_dir / "plan.lock")
        assert (slice_dir / "plan.lock").read_text() == ""
        assert not (slice_dir / "run.lock").exists()

    def interrupt(loop):
        raise KeyboardInterrupt

    blocked = ("plan-writer", {"outcome": "blocked", "summary": "no"})
    for script, code in [([W_Q], 4), ([blocked], 3),
                         ([(*W_DONE[:2], interrupt)], 130)]:
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, script)
            with contextlib.redirect_stderr(io.StringIO()), \
                    environment_id(None):
                assert run_to_exit(loop) == code
            assert not loop_locks.lock_held(slice_dir / "plan.lock"), code
            assert (slice_dir / "plan.lock").read_text() == "", code
            assert load_state(slice_dir)["driver"]["environment"] is None

    # a rerun's driver replaces the one before it
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stderr(io.StringIO()), \
                environment_id("env-a"):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        first = load_state(slice_dir)["driver"]
        with environment_id("env-b"):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        rerun = load_state(slice_dir)["driver"]
        assert first["environment"] == "env-a"
        assert rerun["environment"] == "env-b"
        assert rerun["started"] != first["started"]


# -- Pilot's halt ------------------------------------------------------------

@contextlib.contextmanager
def halt_file(tmp):
    """The halt file's path for this test, pointed at by the run loop's
    module, whose `halt_requested` the plan loop asks — absent until touched."""
    path = Path(tmp) / "quota-limit-halt-requested"
    saved = loop_halts.HALT_FILE
    loop_halts.HALT_FILE = path
    try:
        yield path
    finally:
        loop_halts.HALT_FILE = saved


def test_a_halt_at_the_start_runs_nothing():
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir = make_slice(tmp)
        halt.touch()
        loop = ScriptedLoop(slice_dir, [])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(loop) == 7
        assert not loop.spawned
        assert not (slice_dir / "plan_state.json").exists()
        assert f"Halted: {halt} is present" in err.getvalue()
        assert not loop_locks.lock_held(slice_dir / "plan.lock")


def test_a_halt_stops_the_loop_between_passes_and_the_rerun_takes_the_next():
    """The pass in flight finishes; the halt is met before the next one draws
    its round, so the rerun dispatches it under the number it would have had."""
    def writes_then_halts(loop):
        write_phases(loop)
        halt.touch()

    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writes_then_halts)])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(loop) == 7
        state = load_state(slice_dir)
        assert state["phase"] == "reviewing"
        assert state["review_rounds"] == 0
        assert "Halted before the plan-reviewer pass" in err.getvalue()
        assert "HALTED before the plan-reviewer pass" in \
            (slice_dir / "plan_log.txt").read_text()
        record = load_state(slice_dir)["exit"]
        assert (record["code"], record["halted"]) == (
            7, "before the plan-reviewer pass")
        assert (slice_dir / "close-out.json").exists(), (
            "the report's store predates the first pass")
        assert not loop_locks.lock_held(slice_dir / "plan.lock")

        halt.unlink()
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        assert loop.spawned == [("plan-reviewer", 1, "go")]


def limited_at(session, role, notice, nudge, events):
    """`session`, a `spawning_loop`'s, but for `role`'s: the account's usage
    limit `notice` ends it, or, with `nudge`, the nudge of one that wrote no
    verdict."""
    def limited(prompt, cwd, timeout, agent=None, **kw):
        if agent != role and (agent or not nudge):
            return session(prompt, cwd, timeout, agent=agent, **kw)
        events.append(("session", agent or "resume"))
        result = kc_session.SessionResult()
        result.session_id = "sess-1"
        if nudge and agent:
            result.result_text = "the plan is written"
            return 0, result
        result.error_text = notice   # a failed turn's, and no reply
        return 1, result

    return limited


def a_pass_at_the_limit(tmp, role, notice, nudge):
    """A plan loop whose `role`'s pass meets the limit, then its rerun."""
    plan, other = "plan.md", "slices/backlog/099_x/slice.md"
    slice_dir = make_slice(tmp)
    done = {"plan-writer": {"outcome": "done", "summary": "ok"},
            "plan-reviewer": {"outcome": "go", "summary": "ok"}}
    events, err = [], io.StringIO()
    loop, session = spawning_loop(slice_dir, done, events)
    loop._slice_dirty_paths = lambda: (
        [plan] if ("session", role) in events else [])
    with patched(kc_session, run_kc_session=limited_at(
            session, role, notice, nudge, events)), \
            contextlib.redirect_stderr(err):
        assert run_to_exit(loop) == 7
    assert [e for e in events if e[0] == "session"][-1] == (
        "session", "resume" if nudge else role), "nothing after the rejection"
    where = (f"in a nudge of the [{role} r1] session" if nudge
             else f"in the [{role} r1] session")
    state = load_state(slice_dir)
    record = state["exit"]
    assert (record["code"], record["left"]) == (7, [plan])
    assert record["halted"].startswith(
        f"{where} — the account's usage limit, resets 20")
    assert record["halted"].endswith(f": {notice}")
    assert f"Halted {where}: the account's usage limit" in err.getvalue()
    assert not (slice_dir / "plan_bailout.json").exists()
    assert state["in_flight"] is None
    writer = role == "plan-writer"
    assert (state["phase"], state["writer_rounds"],
            state["review_rounds"]) == (
        ("writing", 0, 0) if writer else ("reviewing", 1, 0))
    _, out, _ = wait(slice_dir)
    assert out.splitlines() == ["ended: exit 7",
                                f"halted: {record['halted']}"]

    # another file left uncommitted still refuses the rerun
    loop, _ = spawning_loop(slice_dir, done, events)
    loop._slice_dirty_paths = lambda: [plan, other]
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert run_to_exit(loop) == 2
    assert f"  {other}" in err.getvalue()
    assert f"  {plan}" not in err.getvalue()

    events = []
    loop, session = spawning_loop(slice_dir, done, events)
    loop._slice_dirty_paths = lambda: [] if events else [plan]
    with patched(kc_session, run_kc_session=session):
        assert run_to_exit(loop) == 0
    assert [who for what, who in events if what == "session"] == (
        ["plan-writer", "plan-reviewer"] if writer else ["plan-reviewer"])
    state = load_state(slice_dir)
    assert (state["writer_rounds"], state["review_rounds"]) == (1, 1)
    codes = [step["code"] for step in state["progress"]]
    assert len(codes) == len(set(codes)), "no step twice"


def test_a_usage_limit_halts_the_loop_and_gives_the_pass_its_round_back():
    """The weekly limit, and the session limit this loop has no wait for, in
    a pass or in its verdict nudge: exit 7 with the reset, never a bail
    (AIWF-327). What the pass left uncommitted does not refuse the rerun,
    which runs it again under its number."""
    weekly = "You've hit your weekly limit · resets Dec 3, 11am (UTC)"
    session = "You've hit your session limit · resets 10:10pm (UTC)"
    for role, notice, nudge in (("plan-writer", weekly, False),
                                ("plan-writer", session, False),
                                ("plan-writer", weekly, True),
                                ("plan-reviewer", weekly, False)):
        with tempfile.TemporaryDirectory() as tmp:
            a_pass_at_the_limit(tmp, role, notice, nudge)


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
