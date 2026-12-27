"""Tests for run_acceptance.py: Acceptance's dispatch, with the project's procedure doc and without
one, and an answer that stops the run.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_acceptance.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import step_lists  # noqa: E402
from tail_prompts import GENERATION_RIDER_DELIVERED  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, agent_prompt, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    flat,
    load_report,
    load_state,
    make_slice,
    pushes,
    rc,
    ruled_plan,
)
from testkit_step_lists import whys  # noqa: E402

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


# -- Acceptance where the project has no test phase, or no push ---------------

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


# -- a round that stops the run -----------------------------------------------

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
