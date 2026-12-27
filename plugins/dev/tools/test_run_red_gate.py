"""Tests for run_red_gate.py: the road of a red phase gate, round by round.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import red_measurement  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import fixer_prompt  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import listing_run, one_suite  # noqa: E402
from testkit_script import FIXER_FIXES, FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_RACE,
    entries_in_full,
    flat,
    load_state,
    make_slice,
    the_one_entry,
)

# -- a red phase gate: measured, then the test-fixer, then the writer --------
#
# The code-writer no longer gates itself. A red gate is measured by the
# driver — the red commands again on the tree, and once on the merge base —
# and goes to the Sonnet test-fixer with that measurement and the writer's
# handover; only what the fixer hands back as issues reaches an Opus round.

def test_red_gate_spawns_fresh_executor_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], FIXER_ISSUES,   # initial, the fixer,
                  V["exec_done"], V["review_signoff"], *TAIL]   # gate fix
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        # the gate, the measurement's re-gate, the gate after the fix round
        assert r.gate_calls == [("1", False), ("1", False), ("1", True)]
        fix_prompt = [p for role, p in r.prompts if role == "code-writer"][1]
        assert "gate_r1.log" in fix_prompt and "red" in fix_prompt
        assert "without weakening" in fix_prompt
        state = load_state(slice_dir)
        assert state["phases"]["1"]["gate_fix_rounds"] == 1
        assert state["phases"]["1"]["executor_rounds"] == 2


def test_gate_fix_cap_bails_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        cap = driver_config.GATE_FIX_CAP
        script = [V["exec_done"]] + [FIXER_ISSUES, V["exec_done"]] * cap
        r = ScriptedLoop(slice_dir, script, gates=[False] * (cap + 1),
                         repo_root=repo)
        assert run_to_exit(r) == 3
        assert not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "gate_red"
        assert bail["phase"] == "1"
        assert not bail["question"]
        assert f"after {cap} gate-fix rounds" in bail["details"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == cap
        assert [m["round"] for m in ps["measurements"]] == [1, 2, 3]
        # the fixer and the writer of every round are told which round
        # it is of the cap, and what a red after the last one does
        for role in ("test-fixer", "code-writer"):
            fixes = [flat(p) for who, p in r.prompts if who == role]
            fixes = fixes[1:] if role == "code-writer" else fixes
            assert len(fixes) == cap, role
            for n, prompt in enumerate(fixes, 1):
                assert (f"This is gate-fix round {n} of {cap}: a gate still "
                        f"red after round {cap} stops the run.") in prompt, \
                    (role, n)


def test_a_green_first_gate_dispatches_no_fixer_and_measures_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        assert r.gate_calls == [("1", True)] and r.base_runs == []
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 0
        assert "measurements" not in ps and "gate_fix_open" not in ps
        assert not list((slice_dir / "phases" / "P1").glob("measure_r*"))


PORT_CLASH = ("test-fixer", {"outcome": "blocked",
                             "summary": "port 5432 is taken by the harness"})


def blocked_event(slice_dir):
    """The one event of a test-fixer blocked on a red that passed, and where
    the table sends it."""
    entry, route = the_one_entry(slice_dir)
    assert entry["kind"] == "event"
    assert "port 5432 is taken by the harness" in flat("\n".join(entry["body"]))
    return entry, route


def test_a_fixer_blocked_on_a_gates_red_that_passed_its_re_gate_stops_nothing():
    """PilotApp slice 080's P10 stopped for an hour on a port clash in the test
    harness, its re-gate green (AIWF-335)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], PORT_CLASH,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False], regates=[True],
                         base_gates=[True])
        assert run_to_exit(r) == 0 and not r.script
        # the measurement's re-gate is the phase's green: none runs after it
        assert r.gate_calls == [("1", False), ("1", True)]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        assert "gate_fix_open" not in ps
        [m] = ps["measurements"]
        assert (m["older"], m["passed"], m["fixer"]["as"]) \
            == (False, True, "blocked")
        entry, route = blocked_event(slice_dir)
        assert entry["headline"] == (
            f"The test-fixer was blocked on {repo.name}/{PROJECT}'s red in "
            "P1's gate, which then passed, and the run went on")
        # the wrap-up looks whether what blocked it has its card
        assert route == "wrap-up:look"
        shown = entries_in_full(slice_dir)
        for log in ("gate_r1.log", "gate_r2.log"):
            assert str(slice_dir / "phases" / "P1" / log) in shown


def test_a_gates_red_that_passed_alone_has_its_gate_once_more_for_a_blocked_fixer():
    """The failing tests alone are no green of the gate. Red again there, or
    on the tree alone, the fixer's `blocked` stops the run."""
    whole = ["gate", "tree", "base", "gate"]
    for gate, tree, ran, code in (
            ([(1, [T_RACE])], (), whole, 0),
            ([(1, [T_RACE]), (1, [T_RACE])], (), whole, 3),
            ([(1, [T_RACE])], [(1, [T_RACE])], whole[:3], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, ended = listing_run(
                tmp, [V["exec_done"], PORT_CLASH,
                      *([V["review_signoff"], *TAIL] if code == 0 else [])],
                suites=one_suite(gate, tree=tree))
            assert (ended, r.script) == (code, []), ran
            assert [run[1] for run in r.test_runs] == ran
            ps = load_state(slice_dir)["phases"]["1"]
            assert "gate_fix_open" not in ps
            if code == 0:
                assert ps["gate_green_commit"] == r.fake_git.head
                assert ps["gate_green_log"].endswith("gate_r2.log")
                assert T_RACE in blocked_event(slice_dir)[0]["headline"] \
                    + "\n".join(blocked_event(slice_dir)[0]["body"])
                continue
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", "1")
            assert bail["details"].startswith(PORT_CLASH[1]["summary"])
            assert ("gate_r2.log" in bail["details"]) == (ran == whole)
            assert not json.loads((slice_dir / "close-out.json").read_text())[
                "entries"]


def test_a_red_older_than_the_phase_skips_the_fixer_and_asks_for_a_card():
    """Green on the re-gate and red on the merge base: the red was there
    before the phase. No fixer, no writer round; the re-gate's green is the
    phase's gate, and the close-out report asks for the suite's card."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False], regates=[True],
                         base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        [m] = ps["measurements"]
        assert m["older"] is True and "fixer" not in m
        entry, route = the_one_entry(slice_dir)
        assert entry["kind"] == "defect" and route == "card:author"
        assert entry["headline"] == (
            f"{repo.name}/{PROJECT}'s tests went red on P1's gate and on the "
            "merge base alike, and green on its re-gate")
        assert entry["labels"] == {**red_measurement.FLAKE_LABELS,
                                   "repo": repo.name}
        assert entry["proposal"].startswith("card: make the tests of ")
        shown = entries_in_full(slice_dir)
        outputs = slice_dir / "phases" / "P1"
        for log in ("gate_r1.log", "gate_r2.log", "measure_r1_base.log"):
            assert str(outputs / log) in shown
        assert f"`kc project test --project {PROJECT}`" in shown
        assert "witnessed — P1's gate, gate-fix round 1" in shown


def test_a_red_on_the_base_that_the_re_gate_reproduces_goes_to_the_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True],
                         regates=[False], base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert ("red in 2 of 2 runs on the tree (the gate and its re-gate) and "
                "red on the merge base base123 too, and nothing there or here "
                "names a test that went red: nothing here says whether it is "
                "older than the phase.") in flat(fixer_prompt(r))
        assert "went red on P1's gate and on the merge base alike" \
            not in entries_in_full(slice_dir)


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
