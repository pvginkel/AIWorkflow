"""Tests for run_fixes.py: the fixes pass begun, refused, stopped and started over, and the steps it
publishes.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_fixes.py` or via pytest.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_fixes  # noqa: E402
import close_out_store  # noqa: E402
import kc_environment  # noqa: E402
import loop_halts  # noqa: E402
from testkit_delivery import SCAN  # noqa: E402
from testkit_doc_gate import lost_on_test  # noqa: E402
from testkit_driver import Bailout, RunLoop, patched, run_loop  # noqa: E402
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
    ruled_fix,
    takes_back,
)
from testkit_fixes_delivery import (  # noqa: E402
    APP,
    CHECKED,
    Killed,
    PassLoop,
    enters,
    fix,
    fixing,
    holds_two,
    raises,
)
from testkit_git import commit_file, plain_git, sh  # noqa: E402
from testkit_locks import driver_record, live_process  # noqa: E402
from testkit_loop import wait  # noqa: E402
from testkit_slice import load_state, write_criteria  # noqa: E402
from testkit_step_lists import advancing, close_out_step, fake_clock, pilot, sent_step  # noqa: E402
from testkit_wrap_up import wording, words  # noqa: E402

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


# -- a pass that is over ------------------------------------------------------

def test_an_interrupt_behind_the_end_begins_no_other_pass():
    """The window between the pass's last word and its exit. One killed as it
    starts is not over, though the pass before it was."""
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(due="push")])
        real = run_loop.RunLoop._fixes_end

        def end(loop, fx):
            real(loop, fx)
            raise KeyboardInterrupt
        with patched(PassLoop, _fixes_end=end):
            assert p.run(answer=("leave-out", "a password")) == 130
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "carded"}
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        close_out_fixes.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        with patched(kc_environment, load_project_dirs=raises(Killed())):
            p.killed(wrap_ups=[p.session()])
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}


def test_a_fix_that_was_left_out_is_made_again_on_a_new_mark_alone():
    """Until its card is filed the entry stands there `fix now`. A pass that
    began meanwhile made it once more and pushed it, past the answer that had
    left it out."""
    both = (("B1", APP), ("B2", APP))
    with fixing(CHECKED, fixes=both, commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        assert p.delivers(answer=("leave-out", "a password")) == {
            "B1": "carded", "B2": "carded"}
        # the plain command, as one that was started twice
        assert p.run(wrap_ups=[p.session()]) == 0
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        # and a pass for the one that the operator ruled on once more
        close_out_fixes.fix_now_entry(p.slice_dir, "B2", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[(FIXES_DONE, fix_in(
            p.repos[APP], "B2", "b.txt"))]) == {"B2": "landed"}
        assert p.out(APP) == [fix("B2")]
        assert p.entry("B1")["wrap_up"]["outcome"] == "card"


def test_an_entry_the_session_made_a_card_of_is_left_to_that_card():
    """The next pass had a session make the very fix that this one had handed
    back, and pushed it. A new mark has it made."""
    with fixing() as p:
        assert p.delivers(wrap_ups=[(FIXES_DONE, takes_back("B1"))]) == {
            "B1": "carded"}
        assert p.run(wrap_ups=[p.session()]) == 0
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        close_out_fixes.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}


def test_a_kill_behind_the_end_begins_no_other_pass():
    """What it had carded is marked `fix now` still, and a pass begun again
    landed what they had just left out."""
    def dies(loop):
        real = loop._fixes_end

        def end(fx):
            real(fx)
            raise Killed
        loop._fixes_end = end

    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        p.killed(answer=("leave-out", "no"), prep=dies)
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "carded"}
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        # the continuation's next pass is one all the same
        close_out_fixes.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}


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
