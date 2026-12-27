"""Tests for run_sweep_fixer.py: a round of the test-fixer that a stop cut short, or that stops the
run, and what the resume makes of it.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import kc_session  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import TREE, fixer_prompt, fixer_rows, tree_is  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    TIMED_OUT,
    SpawningLoop,
    V,
    fixer_in,
    halt_file,
    run_to_exit,
)
from testkit_measured import (  # noqa: E402
    SELECTING_RC,
    SWEEP_RED,
    SelectingLoop,
    selecting_run,
    suite_steps,
)
from testkit_script import sweep_fix  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_SORT,
    debrief_rows,
    flat,
    load_state,
    make_slice,
    put_asides,
    reported,
    tail_world,
)
from testkit_sweep import sweep_fixer_records, sweep_row  # noqa: E402
from testkit_verdicts import SHA_A  # noqa: E402


class SpawningSelectingLoop(SpawningLoop, SelectingLoop):
    """SelectingLoop with the real `_spawn`, its sessions faked."""


def spawning_selecting(slice_dir, repo, script, resume=False, **kw):
    """One run, or a resume, of a SpawningSelectingLoop: (the loop, its exit
    code)."""
    r = SpawningSelectingLoop(slice_dir, script, repo_root=repo,
                              resume=resume, **kw)
    return r, run_spawning(r)


def run_spawning(r):
    with patched(kc_session, run_kc_session=r.run_kc_session), tree_is(TREE), \
            contextlib.redirect_stderr(io.StringIO()):
        return run_to_exit(r)


def test_a_blocked_sweep_fixer_stops_the_run_and_the_resume_sweeps_again():
    """It bails as a phase gate's does, its commit taken back. What blocked it
    is outside the tree, so the resume sweeps again on the same commit: green,
    the run goes on; red again, the suite has its round then, a `blocked` one
    being none, and what that hands back is what the red phase is told."""
    def commits_one(loop):
        loop.fake_git.head = "fixer4"
        loop.fake_git.ahead["abc123..HEAD"] = "1"

    stuck = ("test-fixer", {"outcome": "blocked",
                            "summary": "the harness cannot start"},
             commits_one)
    again = ("test-fixer", {"outcome": "issues", "summary": "a race"})
    for suites, tail in (({}, [V["review_signoff"], *TAIL]),
                         (SWEEP_RED, [again, V["exec_done"],
                                      V["review_signoff"], *TAIL])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = selecting_run(
                tmp, [V["exec_done"], stuck], suites=SWEEP_RED)
            assert code == 3 and not r.script
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", None)
            assert bail["details"] == (
                f"the test-fixer on repo/{PROJECT} test, red in full test run "
                "r1: the harness cannot start")
            assert (r.repo_root, ("reset", "--hard", "abc123")) \
                in r.fake_git.mutations("reset")
            state = load_state(slice_dir)
            [rec] = sweep_fixer_records(state)
            assert (rec["as"], rec["taken_back"], rec["commits"]) \
                == ("blocked", 1, [])
            assert state["selection_reds"][0]["fixer"] == "blocked"

            r = SelectingLoop(slice_dir, tail, repo_root=r.repo_root,
                              resume=True, suites=suites)
            with tree_is(TREE):
                assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            assert state["sweep_runs"] == (3 if suites else 2)
            assert [(rec["round"], rec["sweep"], rec["as"])
                    for rec in sweep_fixer_records(state)] == [
                (1, 1, "blocked"), *([(2, 2, "issues")] if suites else [])]
            text = (slice_dir / "plan.md").read_text()
            assert "the harness cannot start" not in text
            assert ("- The test-fixer's round (r2) answered `issues`: a race\n"
                    in text) is bool(suites)


def test_a_resume_mid_fixer_finishes_the_round_before_anything_sweeps():
    """The run is killed in the sweep's fixer, its commit already on the base:
    the resume reattaches its session under the same number before a sweep
    could replace the red it was on, and only then sweeps again."""
    def killed(loop):
        loop.fake_git.head = "fixer1"
        raise KeyboardInterrupt

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r1, code = spawning_selecting(
            slice_dir, repo, [V["exec_done"],
                              ("test-fixer", "working", killed)],
            suites=SWEEP_RED)
        assert code == 130 and not r1.script
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert "as" not in rec and rec["head_before"] == "abc123"
        assert state["in_flight"]["session"] == "sess-2"

        r = SpawningSelectingLoop(
            slice_dir, [sweep_fix(repo=repo), V["review_signoff"], *TAIL],
            repo_root=repo, resume=True)
        r.fake_git.head = "fixer1"
        swept_by_then = []
        real = r._check_fixer
        r._check_fixer = lambda *a: (
            swept_by_then.append(r.state["sweep_runs"]), real(*a))[1]
        assert run_spawning(r) == 0 and not r.script
        assert swept_by_then == [1]
        assert ("test-fixer", "sess-2", driver_config.TIMEOUTS["test-fixer"]) \
            in r.session_resumes
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert (rec["round"], rec["as"], rec["head_before"],
                rec["commits"]) == (1, "clean", "abc123",
                                    reported(repo, "f1" * 20))
        assert state["selection_reds"][0]["fixer"] == "clean"
        assert state["sweep_runs"] == 2 and state["test_fixer_rounds"] == 1
        # one step and one debrief section for the sweep and its fixer
        code, sweep, again = state["progress"][:3]
        assert (sweep["code"], sweep["state"], sweep["conversations"]) \
            == ("sweep", "done", ["sess-2", "sess-1"])
        assert "conversations" not in again and again["code"] == "sweep-2"
        assert [row[:3] for row in debrief_rows(slice_dir)][1:4] == [
            ("Full test run", 1, "Full test run"),
            ("Full test run", 1, "Test fixer"),
            ("Full test run", 2, "Full test run")]


def test_a_resume_takes_a_fixers_verdict_already_given_and_never_a_second():
    """Killed after the verdict was on disk, then killed once the round was
    ruled on and before the driver acted on it: no session either time. A
    round nothing was dispatched for runs under its own number."""
    def killed(loop):
        loop.fake_git.head = "fixer1"
        raise KeyboardInterrupt

    clean = {"outcome": "clean", "summary": "the new order",
             "commits": reported("/r", SHA_A)}
    for ruled in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
            _, code = spawning_selecting(
                slice_dir, repo, [V["exec_done"],
                                  ("test-fixer", clean, killed)],
                suites=SWEEP_RED)
            assert code == 130
            if ruled:
                state = load_state(slice_dir)
                state["in_flight"] = None
                state["history"].append({
                    "role": "test-fixer", "phase": None, "round": 1,
                    "outcome": "clean", "summary": "the new order",
                    "session": "sess-2", "duration_s": 1, "ts": "t"})
                (slice_dir / "state.json").write_text(json.dumps(state))
            r = SpawningSelectingLoop(slice_dir, [V["review_signoff"], *TAIL],
                                      repo_root=repo, resume=True)
            r.fake_git.head = "fixer1"
            assert run_spawning(r) == 0 and not r.script
            assert "test-fixer" not in [role for role, *_ in r.session_prompts]
            state = load_state(slice_dir)
            [rec] = sweep_fixer_records(state)
            assert (rec["as"], rec["commits"]) == ("clean", clean["commits"])
            assert state["sweep_runs"] == 2
            [row] = fixer_rows(slice_dir)
            assert row["head_before"] == "abc123"
            assert ("round r1 was over when the run stopped — not dispatched "
                    "again" in (slice_dir / "log.txt").read_text()) is ruled
    # ruled on with no verdict on disk: the protocol failure it was
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        row = {"role": "test-fixer", "phase": None, "round": 1,
               "outcome": "blocked", "summary": "no verdict", "session": "s"}
        r.state = {"history": [row]}
        assert r._ruled_fixer(1) == (
            {"outcome": "blocked", "_protocol_failure": True,
             "summary": "no verdict"}, "s")
        assert r._ruled_fixer(2) is None
        r.state["history"].append({**row, "outcome": "session_limit"})
        assert r._ruled_fixer(1) is None, "it was to be dispatched again"


def test_a_resume_of_a_fixer_never_dispatched_runs_its_round():
    """The halt came between the record and the session: the resume dispatches
    the same round, once, and its commits are credited."""
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SpawningSelectingLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                                  suites=SWEEP_RED)
        real = r._sweep_fixer_prompt
        r._sweep_fixer_prompt = lambda *a: (halt.touch(), real(*a))[1]
        assert run_spawning(r) == 7 and not r.script
        [rec] = sweep_fixer_records(load_state(slice_dir))
        assert rec["round"] == 1 and "as" not in rec
        halt.unlink()
        r, code = spawning_selecting(
            slice_dir, repo, [sweep_fix(repo=repo), V["review_signoff"],
                              *TAIL], resume=True)
        assert code == 0 and not r.script
        [rec] = sweep_fixer_records(load_state(slice_dir))
        assert (rec["round"], rec["as"], rec["commits"]) \
            == (1, "clean", reported(repo, "f1" * 20))
        assert r.session_resumes[0][:2] == ("test-fixer", None)


def test_a_sweep_fixer_out_of_time_is_over_and_its_red_is_a_phases():
    """The timeout bails as any session's does, what the round left taken
    back first; the resume dispatches no second one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SpawningSelectingLoop(
            slice_dir, [V["exec_done"], ("test-fixer", TIMED_OUT)],
            repo_root=repo, suites=SWEEP_RED)
        real = r.run_kc_session

        def commits_first(*args, **kw):
            if r._pending[0] == "test-fixer":
                r.fake_git.head = "fixer9"
                r.fake_git.ahead["abc123..HEAD"] = "1"
            return real(*args, **kw)

        r.run_kc_session = commits_first
        assert run_spawning(r) == 3 and not r.script
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "timeout"
        assert (repo, ("reset", "--hard", "abc123")) \
            in r.fake_git.mutations("reset")
        [rec] = sweep_fixer_records(load_state(slice_dir))
        assert (rec["as"], rec["taken_back"], rec["commits"]) \
            == ("issues", 1, [])
        assert rec["placed"] is None, "nobody measured it"
        r, code = spawning_selecting(
            slice_dir, repo, [V["exec_done"], V["review_signoff"], *TAIL],
            resume=True)
        assert code == 0 and not r.script
        assert ("answered `issues`: no verdict: test-fixer exceeded 3600s"
                in (slice_dir / "plan.md").read_text())
        assert load_state(slice_dir)["sweep_runs"] == 2


def test_a_red_on_record_at_a_stop_gets_its_fixer_on_the_resume():
    """The run is killed once the sweep's red is on record and before anything
    took it: the resume takes that record as it stands, the fixer first."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        with tree_is(TREE), contextlib.redirect_stderr(io.StringIO()):
            r = SelectingLoop(slice_dir, [V["exec_done"]],
                              repo_root=repo, suites=SWEEP_RED)

            def killed(sweep):
                raise KeyboardInterrupt

            r._sweep_reds = killed
            assert run_to_exit(r) == 130
            assert "base_dispatches" not in load_state(slice_dir)
            r = SelectingLoop(slice_dir, [sweep_fix(), V["review_signoff"],
                                          *TAIL], repo_root=repo, resume=True)
            assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 2
        assert [(d["role"], d["round"]) for d in state["base_dispatches"]] \
            == [("test-fixer", 1), ("test-agent", 1)]


def test_another_reds_interrupted_session_is_never_this_ones():
    """Every sweep fixer has the one role: a reattach the round on another
    red left, which the run has gone past, is dropped before a new round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites=SWEEP_RED, setup=lambda lp: setattr(lp, "_reattach", {
                "role": "test-fixer", "phase": None, "round": 7,
                "session": "sess-other", "verdict_path": "/elsewhere.json"}))
        assert code == 0
        fixer = next(s for s in r.spawned if s[0] == "test-fixer")
        assert fixer[4] is None, "a session of its own"


def test_a_resume_takes_a_whole_re_run_an_older_plugin_recorded():
    """0.10.164 swept and was stopped before the fixer: its row has a re-run
    of the whole suite, and the fixer takes it as that."""
    with tempfile.TemporaryDirectory() as tmp:
        def killed(*args):
            raise KeyboardInterrupt

        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        with tree_is(TREE), contextlib.redirect_stderr(io.StringIO()):
            r = SelectingLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                              suites=suite_steps((1, [T_SORT]),
                                                 alone=[(1, None)],
                                                 again=[(1, None)]))
            r._sweep_reds = killed
            assert run_to_exit(r) == 130
            state = load_state(slice_dir)
            rerun = sweep_row(state["gate_sweep"], PROJECT)["rerun"]
            assert rerun.pop("reds") is None
            assert set(rerun) == {"outcome", "log", "duration_s", "artifacts"}
            (slice_dir / "state.json").write_text(json.dumps(state))
            r = SelectingLoop(slice_dir, [sweep_fix(), V["review_signoff"],
                                          *TAIL], repo_root=repo, resume=True)
            assert run_to_exit(r) == 0 and not r.script
        prompt = flat(fixer_prompt(r))
        assert "when the driver ran it once more on the same tree" in prompt
        assert "its re-run (reproduced): " in prompt
        assert "The driver's measurement" not in prompt


def test_a_test_fixers_round_starts_from_what_was_done_by_hand_over_a_stop():
    """The stop came before it had a session. A commit made on the base since
    then stays on it when the round's own work is taken back, and an edit is
    set aside, not put to the fixer as its own."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, _, sib, _ = tail_world(tmp)
        rec = {"role": "test-fixer", "round": 1, "sweep": 1, "repo": str(sib),
               "component": "chart", "tests": None,
               "head_before": sh(sib, "rev-parse", "HEAD")}
        by_hand = commit_file(sib, "values.yaml", "by hand\n", "by hand")
        (sib / "chart.yaml").write_text("chart: 1  # an experiment\n")
        found = []

        def works(loop):
            found.append(sh(sib, "status", "--porcelain"))
            return [commit_file(sib, "test.yaml", "a try\n", "a try")]

        rec = fixer_in(sib, slice_dir, works, rec)
        assert found == [""]
        assert (rec["head_before"], rec["taken_back"]) == (by_hand, 1)
        assert real_log(sib) == ["by hand", "init"]
        [row], _ = put_asides(slice_dir)
        assert "an experiment" in Path(row["patch"]).read_text()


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
