"""Tests for run_appended_phases.py: the generations of the phases that acceptance rounds
append.
"""

import json
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
from testkit_driver import RunLoop  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import GEN_BAR_OPENING, append_phase, flat, load_state, make_slice  # noqa: E402
from testkit_step_lists import whys  # noqa: E402

# -- follow-up generations ----------------------------------------------------

def test_generation_bar_carries_trivia_rider():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert GEN_BAR_OPENING in test_prompt
        assert "mechanical residue" in test_prompt
        # the rider promises no cover the loop does not have: nothing sweeps
        # that commit, and a push of Acceptance's own may carry it
        assert ("The driver's full test run does not run again for that "
                "commit, and a push your own procedure doc orders may carry "
                "it") in test_prompt


def test_each_generation_bar_names_the_cap_and_what_follows_it():
    """The test agent is told which follow-up generation of the cap it
    appends in, and that work appended past the last stops the run for the
    operator."""
    cap = driver_config.GENERATION_CAP

    def bar(generation):
        return flat(RunLoop._generation_bar(
            types.SimpleNamespace(state={"generation": generation}), True))

    first, second, spent = map(bar, range(3))
    assert first.startswith(
        f"{GEN_BAR_OPENING} {cap} follow-up generations, and work appended "
        "past the last one stops the run for the operator. Append a phase "
        "only for")
    assert second.startswith(
        f"What you append now is the second follow-up generation of at most "
        f"{cap}: append blocking work only")
    assert "A generation after this one bails to the operator" in second
    assert spent.startswith(
        f"The {cap} follow-up generations are spent: a phase you append now "
        "stops the run for the operator.")
    assert bar(3) == spent
    assert "{" not in first + second + spent


def test_test_phase_findings_loop_with_rising_bar_then_third_generation_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "broken flow"},
             append_phase("f1", "Fix the flow")),                # gen 1
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "still off"},
             append_phase("f2", "Fix again")),                   # gen 2
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "more"},
             append_phase("f3", "Never absorbed")),              # gen 3 → bail
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.script
        # the docs follow every phase a round appended
        assert [n for role, _, n, *_ in r.spawned if role == "doc-writer"] \
            == [1, 2, 3]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "generation_exhausted"
        assert bail["question"] is True
        test_prompts = [p for role, p in r.prompts if role == "test-agent"]
        assert GEN_BAR_OPENING in flat(test_prompts[0])
        assert "blocking work only" in test_prompts[1]
        state = load_state(slice_dir)
        assert state["generation"] == 3


def test_a_clean_round_beside_an_operators_phase_spends_no_generation():
    """The bar counts what Acceptance itself found. A phase the operator
    added while the third round ran clean runs, and Acceptance after it,
    with both generations spent."""
    code = [V["exec_done"], V["review_signoff"], V["doc_done"]]

    def finds(pid):
        return ("test-agent", {"outcome": "findings", "summary": "broken"},
                append_phase(pid, "A gap"))

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            *code, finds("2"), *code, finds("3"), *code,
            (*V["test_clean"], append_phase("4", "The operator's")),
            *code, V["test_clean"]], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert (state["generation"], state["test_rounds"]) == (2, 4)
        assert state["phases"]["4"]["status"] == "merged"
        assert whys(state)["acceptance-4"] == (
            "The plan gained P4 while acceptance ran")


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
