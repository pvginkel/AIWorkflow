"""Tests for run_plan — plan.md loaded again before each phase: a broken one handed back to
its author, and the phases and repos the run knows from it.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_plan.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import append_phase, load_state, make_sibling, make_slice  # noqa: E402

# -- plan-doc bookkeeping -----------------------------------------------------

def test_appended_phase_is_picked_up_next_iteration():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        # the executor for P1 appends P2 mid-run (a settlement its work
        # surfaced); the driver picks it up before the full test run
        script = [
            ("code-writer", {"outcome": "done", "summary": "built"},
             append_phase("2", "Appended by executor")),
            V["exec_done"], V["review_signoff"],
            *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert state["known_phases"] == ["1", "2"]
        assert state["phases"]["2"]["status"] == "merged"
        # mid-run appends by the executor are not a follow-up generation
        assert state["generation"] == 0


def test_malformed_plan_edit_is_nudged_back_to_its_author():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def break_plan(loop):
            with open(loop.plan_path, "a") as f:
                f.write("\n### P2 broken heading\n")

        script = [
            ("code-writer", {"outcome": "done", "summary": "built"},
             break_plan),
            V["review_signoff"], *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append((session_id, prompt))
            # the nudged session repairs its edit
            text = r.plan_path.read_text().replace(
                "### P2 broken heading\n", "")
            r.plan_path.write_text(text)

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1
        session_id, prompt = nudges[0]
        assert session_id == "sess-test"
        assert "not a phase heading" in prompt
        assert "plan doc now" in prompt


def test_plan_still_broken_after_nudge_is_an_operator_question():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def break_plan(loop):
            with open(loop.plan_path, "a") as f:
                f.write("\n### P2 broken heading\n")

        script = [("code-writer", {"outcome": "done", "summary": "b"},
                   break_plan)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r._nudge = lambda *a, **kw: None   # the nudge fixes nothing
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "plan_doc" and bail["question"] is True


def test_broken_plan_on_fresh_start_is_a_precondition_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        with open(slice_dir / "plan.md", "a") as f:
            f.write("\n### P2 — No target phase\n\nbody\n")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_operator_broken_plan_on_resume_is_an_operator_question():
    """Structure errors with no session in the history (the operator's own
    edit, found on resume — preflight does not re-run) go straight to the
    operator."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        with open(slice_dir / "plan.md", "a") as f:
            f.write("\n### P2 — No target phase\n\nbody\n")
        state = {
            "slice": "074_test_slice", "created_at": "t",
            "orchestrator": None, "run_phase": "phases",
            "bases": {}, "known_phases": [],
            "phases": {}, "generation": 0, "test_rounds": 0,
            "in_flight": None, "history": [],
        }
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        assert "P2 has no `Target:` line" in bail["details"]


def test_vanished_phase_is_flagged():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])

        def drop_p2(loop):
            text = loop.plan_path.read_text()
            loop.plan_path.write_text(text.split("### P2")[0])

        script = [("code-writer", {"outcome": "done", "summary": "b"},
                   drop_p2)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r._nudge = lambda *a, **kw: None
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert "P2 vanished" in bail["details"]


def test_unknown_target_is_a_plan_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "X", "nosuch")])
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert "neither a `kc project list` component" in bail["details"]


def test_plan_load_re_reads_the_component_set():
    """Resolution sees the manifest as it stands, not the run's opening
    snapshot — _load_plan runs after every phase merge."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "Use the new one", "newcomp")])
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        components = {PROJECT: Path(repo)}
        with patched(kc_environment,
                     load_project_dirs=lambda cwd: dict(components)):
            try:
                r._load_plan()
            except Bailout as e:
                assert e.reason == "plan_doc"
            else:
                raise AssertionError("an unknown component must not parse")
            assert set(r.project_dirs) == {PROJECT}
            components["newcomp"] = Path(repo)   # the phase registered it
            phases = r._load_plan()
        assert [p.id for p in phases] == ["1"]
        assert set(r.project_dirs) == {PROJECT, "newcomp"}


def test_target_roots_are_the_pending_phases_repos_as_the_last_load_resolved():
    """state.json's `target_roots` is what the close-out routes read for a
    repo a phase still in its rounds targets: every pending phase's resolved
    root — started or not — replaced at every plan load, so a phase that is
    done drops out (its `landed` root stands for it)."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "App change", PROJECT),
            ("2", "Chart change", "../Sibling"),
        ])
        both = sorted([str(repo), str(sib.resolve())])
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "blocked",
                                                       "summary": "no creds"})],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        # bailed in P1's rounds: P1's repo and P2's, which has not begun
        state = load_state(slice_dir)
        assert state["phases"]["1"]["landed"] is None
        assert "2" not in state["phases"]
        assert state["target_roots"] == both
        seen = []
        script = [
            V["exec_done"], ("code-writer", {"outcome": "done", "summary": "built"},
             lambda loop: seen.append(list(loop.state["target_roots"]))),
            V["review_signoff"], *TAIL,
        ]
        r2 = ScriptedLoop(slice_dir, script, resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        # in P2's rounds P1 is done: its repo is gone from the list, not kept
        assert seen == [[str(sib.resolve())]]
        state = load_state(slice_dir)
        assert state["phases"]["1"]["landed"]["root"] == str(repo)
        assert state["target_roots"] == []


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
