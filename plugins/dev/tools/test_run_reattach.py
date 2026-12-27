"""Tests for run_reattach.py — a round that a stop cut short, taken up by the resume: its
session reattached or its verdict read, under the number it had, before a phase that the plan
gained beside it.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import kc_session  # noqa: E402
from run_prompts import REATTACH_PROMPT, REATTACH_TREE  # noqa: E402
from testkit_delivery import door  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    flat,
    green_sweep,
    load_state,
    make_slice,
    merged_state,
    pushes,
    rc,
    resume_state,
)
from testkit_step_lists import whys  # noqa: E402
from testkit_verdicts import MAJOR  # noqa: E402


def test_resume_reattaches_the_in_flight_session():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        # simulate a crashed run: state.json with an in-flight executor
        state = {
            "slice": "074_test_slice", "created_at": "t",
            "orchestrator": None, "run_phase": "phases",
            "bases": {}, "known_phases": ["1"],
            "phases": {"1": {"status": "in_progress", "stage": "executor",
                             "branch": "phase/074-P1", "target": PROJECT,
                             "executor_rounds": 1, "gate_fix_rounds": 0,
                             "review_rounds": 0, "gate_runs": 0,
                             "gate_green_commit": None,
                             "gate_green_log": None,
                             "reviewed_head": None}},
            "generation": 0, "test_rounds": 0,
            "in_flight": {"phase": "1", "role": "code-writer", "round": 1,
                          "verdict_path": "x", "session": "sess-crashed"},
            "history": [],
        }
        (slice_dir / "state.json").write_text(json.dumps(state))
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        role, phase, round_, outcome, resumed = r.spawned[0]
        assert role == "code-writer" and resumed == "sess-crashed"
        # the reattached round keeps its number: no new round was banked, so
        # the resumed session is asked for the file its own round owns
        assert load_state(slice_dir)["phases"]["1"]["executor_rounds"] == 1
        assert round_ == 1
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert "executor_result_r1.json" in prompt


def test_resume_salvages_a_test_phase_verdict_the_hung_round_had_written():
    """#957: the test agent wrote `clean`, and `kc session send` hung after
    the turn had ended. The verdict on disk is that round's — a resume reads
    it rather than paying for the whole verification a second time."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        verdict_path = slice_dir / "test_phase_result_r1.json"
        verdict_path.write_text('{"outcome": "clean", "summary": "verified"}')
        state = merged_state(repo, "acceptance", test_rounds=1, **green_sweep(repo))
        state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(verdict_path), "session": None,
            "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = SpawningLoop(slice_dir, [], resume=True, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert r.sessions == [], (
            "the finished test round was dispatched again")
        state = load_state(slice_dir)
        assert state["test_rounds"] == 1
        assert ("test-agent", 1, "clean", None) in [
            (h["role"], h["round"], h["outcome"], h["session"])
            for h in state["history"]]
        assert "salvaged, no session dispatched" \
            in (slice_dir / "log.txt").read_text()


def test_resume_salvages_an_executor_verdict_the_hung_round_had_written():
    """The same hang one round earlier: the writer had committed and written
    `done`, so the resume reviews that work instead of rebuilding it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        outputs = slice_dir / "phases" / "P1"
        outputs.mkdir(parents=True)
        verdict_path = outputs / "executor_result_r1.json"
        verdict_path.write_text('{"outcome": "done", "summary": "built"}')
        state = resume_state(PROJECT, stage="executor")
        state["in_flight"] = {
            "phase": "1", "role": "code-writer", "round": 1,
            "verdict_path": str(verdict_path), "session": "sess-hung",
            "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        script = [("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
                  ("doc-writer", {"outcome": "done", "summary": "ok"}),
                  ("test-agent", {"outcome": "clean", "summary": "ok"})]
        r = SpawningLoop(slice_dir, script, resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert r.sessions[0][0] == "code-reviewer"
        state = load_state(slice_dir)
        assert state["phases"]["1"]["executor_rounds"] == 1
        row = next(h for h in state["history"] if h["role"] == "code-writer")
        assert (row["round"], row["outcome"], row["session"]) \
            == (1, "done", "sess-hung")


def test_a_test_phase_reattach_keeps_its_round():
    """No verdict on disk, so the crashed session is reattached rather than
    salvaged — as round 1, which is the file that session was told to
    write."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "acceptance", test_rounds=1, **green_sweep(repo))
        state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(slice_dir / "test_phase_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = SpawningLoop(slice_dir,
                         [("test-agent", {"outcome": "clean",
                                          "summary": "ok"})],
                         resume=True, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert ("test-agent", "sess-crashed",
                driver_config.TIMEOUTS["test-agent"]) in r.session_resumes
        state = load_state(slice_dir)
        assert state["test_rounds"] == 1
        assert next(h for h in state["history"]
                    if h["role"] == "test-agent")["round"] == 1


def stopped_beside_a_phase(tmp, role, session, verdict=None, **state):
    """A run stopped in a round of `role`, its session's id on record and
    `verdict` written where given, over a phase P2 the plan has gained since:
    (the slice, the code repo)."""
    slice_dir, repo = make_slice(
        tmp, phases=[("1", "First", PROJECT, True), ("2", "Added")])
    run_phase, path = {
        "code-reviewer": ("review", "review/review_result_r1.json"),
        "test-agent": ("acceptance", "test_phase_result_r1.json")}[role]
    verdict_path = slice_dir / path
    verdict_path.parent.mkdir(exist_ok=True)
    if verdict:
        verdict_path.write_text(json.dumps({"summary": "ok", **verdict}))
    (slice_dir / "state.json").write_text(json.dumps(merged_state(
        repo, run_phase, **green_sweep(repo), in_flight={
            "phase": None, "role": role, "round": 1,
            "verdict_path": str(verdict_path), "session": session,
            "started_at": "t"}, **state)))
    return slice_dir, repo


def test_a_stopped_test_round_is_finished_before_a_phase_beside_it():
    """The phase was the operator's, added over the stop, or the round's own:
    the driver died once the session had written `findings` and appended it.
    Either way the round is ruled on over the tree it knows. The phase runs
    then, with its review and its docs, and a fresh round tests it."""
    for session, verdict, generation in (
            ("sess-crashed", None, 0), ("sess-hung", "findings", 1),
            (None, "findings", 1), (None, "clean", 0)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = stopped_beside_a_phase(
                tmp, "test-agent", session, verdict and {"outcome": verdict},
                test_rounds=1)
            r = ScriptedLoop(slice_dir, [
                *([] if verdict else [V["test_clean"]]),
                V["exec_done"], V["review_signoff"], *TAIL],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert [(role, n, reattached) for role, _, n, _, reattached
                    in r.spawned] == [
                *([] if verdict else [("test-agent", 1, session)]),
                ("code-writer", 1, None), ("code-reviewer", 1, None),
                ("doc-writer", 2, None), ("test-agent", 2, None)]
            state = load_state(slice_dir)
            assert (state["generation"], state["test_rounds"]) == (
                generation, 2)
            assert [h["outcome"] for h in state["history"]
                    if h["role"] == "test-agent"] == [
                verdict or "clean", "clean"]


def test_a_stopped_test_round_that_ends_clean_is_the_runs_last():
    """Nothing came beside it: no second round, and no step before it again.
    With `test_phase` switched off over the stop, the push the round's
    session was to make is the driver's, and a round rules on that."""
    for on in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = stopped_beside_a_phase(
                tmp, "test-agent", "sess-crashed", test_rounds=1)
            (repo / ".aiworkflowrc").write_text(rc(test=on))
            plan = slice_dir / "plan.md"
            plan.write_text(plan.read_text().partition("### P2")[0])
            r = ScriptedLoop(slice_dir, [V["test_clean"]] * (1 if on else 2),
                             resume=True, repo_root=repo)
            if not on:
                r.fake_git.unpushed[str(repo)] = "1"
            assert run_to_exit(r) == 0 and not r.script
            assert load_state(slice_dir)["run_phase"] == "done"
            assert pushes(r) == ([] if on else [(str(repo), "main")])


def test_a_session_taken_up_again_is_told_which_phases_the_plan_gained():
    """A test agent that is not told finds the same gap and appends it once
    more. The plan it knew is the one it was dispatched on, whatever a resume
    in between has read since."""
    for known, plan, told in ((["1"], None, True), (["1", "2"], ["1"], True),
                              (["1", "2"], None, False),
                              (["1"], ["1", "2"], False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = stopped_beside_a_phase(
                tmp, "test-agent", "sess-crashed", test_rounds=1,
                known_phases=known)
            state = load_state(slice_dir)
            if plan:
                state["in_flight"]["plan"] = plan
            (slice_dir / "state.json").write_text(json.dumps(state))
            r = SpawningLoop(slice_dir, [
                V["test_clean"], V["exec_done"], V["review_signoff"], *TAIL],
                resume=True, repo_root=repo)
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script
            prompt = flat(r.session_prompts[0][1])
            assert "Your session was interrupted mid-run" in prompt
            assert ("The plan holds phases it did not hold when you were "
                    "dispatched: P2 — Added. " in prompt) is told
            assert "The plan holds phases" not in r.session_prompts[-1][1]


def test_an_interrupted_round_is_taken_up_over_any_number_of_stops():
    """A tool the pod lacks stops the resume before it gets to the round, and
    so does Pilot's halt. Its session is reattached all the same, or the
    verdict it had written taken, a reviewer's `issues` too."""
    def lacks_a_tool():
        raise Bailout("missing_tools", details="a tool is missing")

    review = {"runs": 0, "cycle": 0, "round": 0, "reviewed": [],
              "fix_phases": {}, "unfunded": [], "question": None}
    for role, verdict, kw in (
            ("test-agent", None, {"test_rounds": 1}),
            ("code-reviewer", None, {"review": review}),
            ("code-reviewer", {"outcome": "issues", "findings": [MAJOR]},
             {"review": review})):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = stopped_beside_a_phase(
                tmp, role, "sess-crashed", verdict, **kw)
            for _ in range(2):
                r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
                r._assert_tools = lacks_a_tool
                assert run_to_exit(r) == 3
                assert load_state(slice_dir)["in_flight"]["session"] == \
                    "sess-crashed"
            taken = [] if verdict else [V["test_clean"] if role == "test-agent"
                                        else V["review_signoff"]]
            fix = [V["exec_done"]] if verdict else []
            r = ScriptedLoop(slice_dir, [
                *taken, V["exec_done"], *fix, V["review_signoff"], *TAIL],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            if not verdict:
                assert r.spawned[0][0::4] == (role, "sess-crashed")
            assert load_state(slice_dir)["in_flight"] is None


def test_a_round_that_waits_behind_another_stays_on_record():
    """The operator put a phase before the one that was interrupted, and the
    run is stopped again in it: both sessions are taken up again, the last one
    first."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("9", "Put before it"),
                                                  ("1", "First")])
        state = resume_state(PROJECT, stage="executor")
        state["in_flight"] = {
            "phase": "1", "role": "code-writer", "round": 1,
            "verdict_path": str(slice_dir / "phases" / "P1"
                                / "executor_result_r1.json"),
            "session": "sess-p1", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))

        def stops(loop):
            raise KeyboardInterrupt

        r = SpawningLoop(slice_dir, [(*V["exec_done"], stops)], resume=True,
                         repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 130
        (slice_dir / "phases" / "P9" / "executor_result_r1.json").unlink()
        r = SpawningLoop(slice_dir, [V["exec_done"], V["exec_done"],
                                     V["review_signoff"], *TAIL], resume=True,
                         repo_root=repo)
        r.fake_git.branches |= {"phase/074-P1", "phase/074-P9"}
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0 and not r.script
        assert [session for _, session, _ in r.session_resumes[:2]] == [
            "sess-1", "sess-p1"]


def test_a_round_with_nothing_to_finish_is_dispatched_behind_the_phase():
    """Stopped before its session was heard of: the round starts afresh, over
    the phase too, under the number it banked."""
    for role, docs in (("code-reviewer", [("doc-writer", 1)]),
                       ("test-agent", [("doc-writer", 2)])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = stopped_beside_a_phase(
                tmp, role, None, test_rounds=int(role == "test-agent"))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert [(who, n) for who, _, n, *_ in r.spawned] == [
                ("code-writer", 1), ("code-reviewer", 1), *docs,
                ("test-agent", 1)]


def test_a_stopped_review_is_finished_on_the_phases_it_was_handed():
    """Reattached, or its verdict taken: P2, which the stop added, is no work
    it read, and gets a review of its own; so does the fix phase a finding of
    the first one funds."""
    for session, verdict in (("sess-crashed", None),
                             ("sess-hung", V["review_signoff"][1]),
                             (None, {"outcome": "issues",
                                     "findings": [MAJOR]})):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = stopped_beside_a_phase(
                tmp, "code-reviewer", session, verdict, review={
                    "runs": 0, "cycle": 0, "round": 0, "reviewed": [],
                    "fix_phases": {}, "unfunded": [], "question": None})
            fix = [V["exec_done"]] if session is None else []
            r = ScriptedLoop(slice_dir, [
                *([] if verdict else [V["review_signoff"]]),
                V["exec_done"], *fix, V["review_signoff"], *TAIL],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert [n for role, _, n, *_ in r.spawned
                    if role == "code-reviewer"] == ([2] if verdict else [1, 2])
            prompt = [p for role, p in r.prompts if role == "code-reviewer"][-1]
            assert ("P2 and P3 in `app`" if fix else "P2 in `app`") in prompt
            assert "P1 and P2" not in prompt
            state = load_state(slice_dir)
            assert state["review"]["runs"] == 2
            assert state["review"]["reviewed"] == ["1", "2", *(
                ["3"] if fix else [])]
            assert state["gate_sweep"]["run"] == 1, "the green run stands"


def test_a_reattached_gate_fix_round_keeps_its_numbers():
    """A resume at stage `gate` re-runs the gate first, so an interrupted fix
    round arrives here again — both its counters were banked before the
    crash, and re-banking them spends the cap twice."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="gate")
        state["phases"]["1"].update(executor_rounds=2, gate_fix_rounds=1)
        state["in_flight"] = {
            "phase": "1", "role": "code-writer", "round": 2,
            "verdict_path": str(slice_dir / "phases" / "P1"
                                / "executor_result_r2.json"),
            "session": "sess-crashed", "started_at": "t"}
        # the round's step as it started, and a why waiting for a later one
        state["progress"] = [
            {"code": "P1.code", "label": "P1 · First", "state": "done"},
            {"code": "P1.code-2", "label": "P1 · code 2", "state": "active",
             "why": "The gate went red: kc project test --project app"},
            {"code": "P1.review", "label": "P1 · review", "state": "pending"}]
        state["why_next"] = {"P1": "Not this round's"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo, gates=[False, True])
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        role, _, round_, _, resumed = r.spawned[0]
        assert (role, round_, resumed) == ("code-writer", 2, "sess-crashed")
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert (ps["executor_rounds"], ps["gate_fix_rounds"]) == (2, 1)
        # started again, the round keeps its why and takes none
        assert whys(state) == {
            "P1.code-2": "The gate went red: kc project test --project app"}
        assert not state["why_next"]


def test_the_reattach_prompt_says_the_stop_is_not_an_outcome():
    text = REATTACH_PROMPT.format(
        verdict_path="/v.json", tree=REATTACH_TREE)
    assert "is not an outcome of your work" in text
    assert "never report `blocked`" in text
    assert text.rstrip().endswith("write your verdict to /v.json.")


def test_the_commits_of_a_round_whose_verdict_nobody_read_are_read_by_a_resume():
    with door(ahead=("App",)) as d:
        d.r.state["base_dispatches"] = [{"role": "test-agent", "round": 1}]
        made = [{"repo": str(d.app), "sha": d.head(d.app)}]
        (d.slice_dir / "test_phase_result_r1.json").write_text(
            json.dumps({"outcome": "clean", "commits": made}))
        d.r.state["test_rounds"] = 1
        assert d.runs([V["test_clean"]]) == 0
        assert load_state(d.slice_dir)["base_dispatches"][0][
            "commits"] == made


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
