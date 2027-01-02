"""Tests for run_gate_fixer.py: the test-fixer on a red phase gate, and what is made of its
hand-back.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import red_measurement  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import (  # noqa: E402
    APP_TEST,
    base_add,
    base_tree,
    fixer_prompt,
    fixer_rows,
    gate_fix_prompts,
    outputs_of,
)
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_measured import FIXED, listing_run, measurement, one_suite  # noqa: E402
from testkit_phase import DEAD_ROUND_DIFF, commits_round, dead_round_in, set_aside_dir  # noqa: E402
from testkit_script import FIXER_FIXES, FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    DEBRIEF_ASK,
    T_SORT,
    component_argv,
    flat,
    load_state,
    make_slice,
    phase_section,
    resume_state,
)
from testkit_step_lists import whys  # noqa: E402
from testkit_verdicts import HANDOVER  # noqa: E402


def test_a_red_the_fixer_fixes_is_gated_again_and_spends_no_writer_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        # the gate, its re-gate (red again), the gate on the fixer's commit
        assert r.gate_calls == [("1", False), ("1", False), ("1", True)]
        # the merge base measured in a worktree of its own, never in the
        # phase's tree
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert (repo, base_add(r)) in r.fake_git.calls
        assert not [c for _, c in r.fake_git.mutations("checkout")
                    if "--detach" in c or "base123" in c]
        assert not base_tree(r).exists() and not r.fake_git.worktrees
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == "fixer1"
        assert "gate_fix_open" not in ps
        [m] = ps["measurements"]
        cmd = f"kc project test --project {PROJECT}"
        outputs = slice_dir / "phases" / "P1"
        assert m["round"] == 1 and m["red"] == [cmd]
        assert m["regate"] == {cmd: "red"} and m["base"] == {cmd: "green"}
        assert m["base_sha"] == "base123" and m["older"] is False
        assert m["logs"] == {"gate": str(outputs / "gate_r1.log"),
                             "regate": str(outputs / "gate_r2.log"),
                             "base": str(outputs / "measure_r1_base.log")}
        assert (f"{cmd} on the base\n"
                in (outputs / "measure_r1_base.log").read_text())
        assert m["fixer"] == {
            "verdict": str(outputs / "gate_fixer_result_r1.json"),
            "outcome": "clean", "as": "clean", "summary": "fixed the race",
            "head_before": "abc123", "taken_back": 0}
        # its own history row, the phase's, for the run records and the labeller
        [row] = fixer_rows(slice_dir)
        assert (row["phase"], row["round"], row["outcome"]) \
            == ("1", 1, "clean")
        assert row["head_before"] == "abc123" and "taken_back" not in row
        # no step of its own, and no why left for the next step
        assert [s["code"] for s in state["progress"]][:2] \
            == ["P1.code", "sweep"]
        assert not (state.get("why_next") or {})
        prompt = flat(fixer_prompt(r))
        assert prompt.startswith(
            "The gate for phase P1 of slice 074_test_slice went red, and you "
            "take it first (branch phase/074-P1).")
        assert (f"`{cmd}` went red in 2 of 2 runs on the tree (the gate and "
                "its re-gate) and green on the merge base base123: the "
                "phase's red. A test the phase added has no run on the base "
                "to compare, and is the phase's by that alone.") in prompt
        assert (f"so do not run `{cmd}` whole yourself: the failing tests "
                "repeated green is your fix holding, and a red lint or check "
                "run over what it flagged.") in prompt
        assert ("The commit before the phase's work is base123: the base "
                "your rule 4 measures against.") in prompt
        assert str(outputs / "gate_fixer_result_r1.json") in prompt
        assert DEBRIEF_ASK in prompt and '"debrief": "<your debrief>"' \
            in fixer_prompt(r)


def test_a_fixers_issues_go_to_the_writers_fix_round_with_its_hand_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert [role for role, *_ in r.spawned][:4] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer"]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 2
        [fix] = gate_fix_prompts(r)
        outputs = slice_dir / "phases" / "P1"
        assert ("The driver's measurement: `kc project test --project "
                f"{PROJECT}` went red in 2 of 2 runs on the tree") in fix
        assert ("The test-fixer took this red first and handed it back as "
                "issues: the phase's change broke it. Its verdict is "
                f"{outputs / 'gate_fixer_result_r1.json'}.\n") in fix
        assert f"its output is in {outputs / 'gate_r1.log'}." in flat(fix)
        # the writer's round, not the fixer, gets the why, on its code step
        assert whys(state)["P1.code-2"] \
            == f"The gate went red: kc project test --project {PROJECT}"


def test_a_fixers_clean_with_no_commit_is_the_writers_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        idle = ("test-fixer", {"outcome": "clean", "summary": "green now"})
        r = ScriptedLoop(slice_dir, [V["exec_done"], idle, V["exec_done"],
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        why = "it answered clean and committed nothing — a re-run to green " \
              "is no fix"
        [fix] = gate_fix_prompts(r)
        assert f"handed it back as issues: {why}. Its verdict is" in fix
        [row] = fixer_rows(slice_dir)
        assert row["outcome"] == "clean" and row["as"] == "issues"
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert (m["fixer"]["outcome"], m["fixer"]["as"]) == ("clean", "issues")
        assert f"its `clean` is taken as `issues`: {why}" \
            in (slice_dir / "log.txt").read_text()


def test_a_fixer_that_hands_back_issues_has_its_commits_taken_back():
    def commits_and_hands_back(loop):
        loop.fake_git.head = "fixer2"
        loop.fake_git.ahead["abc123..HEAD"] = "2"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        unsettled = ("test-fixer", {"outcome": "issues",
                                    "summary": "a race in the product"},
                     commits_and_hands_back)
        r = ScriptedLoop(slice_dir, [V["exec_done"], unsettled,
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert (repo, ("reset", "--hard", "abc123")) \
            in r.fake_git.mutations("reset")
        [row] = fixer_rows(slice_dir)
        assert row["taken_back"] == 2 and "as" not in row
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["fixer"]["taken_back"] == 2
        assert ("[P1] [test-fixer] the test-fixer answered `issues` and left 2 "
                "commit(s) — taken back: a hand-back that is not clean leaves "
                "no commit") in (slice_dir / "log.txt").read_text()
        assert "issues: a race in the product. Its verdict" \
            in gate_fix_prompts(r)[0]


def test_a_fixer_that_leaves_the_branch_is_checked_back_and_its_clean_is_issues():
    def wanders(loop):
        loop.fake_git.branch_at[str(loop.repo_root)] = "elsewhere"
        loop.fake_git.head = "fixer3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"],
            ("test-fixer", {"outcome": "clean", "summary": "fixed"}, wanders),
            V["exec_done"], V["review_signoff"], *TAIL],
            repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert r.fake_git.branch_at[str(repo)] in ("phase/074-P1", "main")
        calls = [c for root, c in r.fake_git.calls if root == repo]
        back = calls.index(("checkout", "phase/074-P1"),
                           calls.index(base_add(r)) + 1)
        assert ("reset", "--hard", "abc123") in calls[back:]
        assert ("a fix off the phase's branch is none"
                in gate_fix_prompts(r)[0])
        assert "it left " + str(repo) + " on elsewhere, not phase/074-P1" \
            in (slice_dir / "log.txt").read_text()


def test_a_fixers_missing_verdict_is_issues_never_a_bail():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lost = ("test-fixer", {"outcome": "blocked",
                               "summary": "test-fixer wrote no verdict",
                               "_protocol_failure": True})
        r = ScriptedLoop(slice_dir, [V["exec_done"], lost, V["exec_done"],
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert ("issues: it handed back no valid verdict: test-fixer wrote no "
                "verdict. Its verdict is") in gate_fix_prompts(r)[0]


def test_a_fixers_clean_on_a_dirty_tree_takes_the_commit_nudge():
    """The real `_spawn`: the fixer's session, then the commit nudge of a
    `clean` it left uncommitted, in its own session; its history row names
    the transcript the run records and the labeller read."""
    def edits(loop):
        loop.fake_git.dirty = " M tests/test_list.py"

    def commits_it(loop):
        loop.fake_git.dirty = ""
        loop.fake_git.head = "fixer5"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("test-fixer", {"outcome": "clean", "summary": "fixed"},
                   edits),
                  ("test-fixer", "committed", commits_it),   # the nudge
                  V["review_signoff"], *TAIL]
        r = SpawningLoop(slice_dir, script, repo_root=repo,
                         gates=[False, True])
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == "fixer5"
        [row] = fixer_rows(slice_dir)
        assert (row["phase"], row["round"], row["outcome"]) == ("1", 1, "clean")
        assert row["session"] == "sess-2" and row["transcript"]
        assert "[P1] [test-fixer] committed its leftovers on the nudge" \
            in (slice_dir / "log.txt").read_text()


def test_a_fixers_blocked_bails_blocked_with_its_summary():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        def commits_one(loop):
            loop.fake_git.head = "fixer4"
            loop.fake_git.ahead["abc123..HEAD"] = "1"

        stuck = ("test-fixer", {"outcome": "blocked",
                                "summary": "the harness cannot start"},
                 commits_one)
        r = ScriptedLoop(slice_dir, [V["exec_done"], stuck], repo_root=repo,
                         gates=[False])
        assert run_to_exit(r) == 3 and not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert bail["details"] == "the harness cannot start"
        assert (repo, ("reset", "--hard", "abc123")) \
            in r.fake_git.mutations("reset")
        assert fixer_rows(slice_dir)[0]["taken_back"] == 1
        assert "gate_fix_open" not in load_state(slice_dir)["phases"]["1"]


def test_the_fixer_reads_the_phase_section_and_the_writers_handover():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            phase_section("1", "Sort the list", body="Sort it by name.\n"),
            ("2", "Later")])
        handed = ("code-writer", {"outcome": "done", "summary": "built",
                                  "handover": HANDOVER})
        r = ScriptedLoop(slice_dir, [handed, FIXER_FIXES, V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        prompt = fixer_prompt(r)
        assert ("- The phase's section of the plan:\n"
                "  ### P1 — Sort the list\n\n  Target: app\n\n"
                "  Sort it by name.\n") in prompt
        assert "P2 — Later" not in prompt
        assert ("break:\n  Code-writer round 1:\n"
                "  - changed on purpose: the list sorts by name — the plan "
                "line: P1: sort the list by name\n"
                "  - expected to break: test_list_order — the list sorts by "
                "name\n") in prompt
        assert load_state(slice_dir)["phases"]["1"]["handovers"] == {
            "1": HANDOVER}
    # none, or one off-shape: logged, and the fixer told there is none
    for verdict, why in (({"outcome": "done", "summary": "built"},
                          "its verdict carries none"),
                         ({"outcome": "done", "summary": "built",
                           "handover": {"changed": "sorted"}},
                          "its `changed` is not a list")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict),
                                         FIXER_FIXES, V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gates=[False, True])
            assert run_to_exit(r) == 0 and not r.script
            assert ("break:\n  (the code-writer gave no handover)\n"
                    in fixer_prompt(r))
            assert load_state(slice_dir)["phases"]["1"]["handovers"] \
                == {"1": None}
            assert ("[P1] code-writer round 1 gave no handover the test-fixer "
                    f"can read — {why}") in (slice_dir / "log.txt").read_text()


def test_a_resume_during_the_fixer_gates_again_and_redoes_the_round():
    """The fixer is never reattached: the tree is set aside and reset, the
    gate runs again first, and the banked round is measured again and its
    fixer dispatched afresh — no second round banked."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="gate")
        state["phases"]["1"].update(gate_fix_rounds=1, gate_fix_open=1,
                                    gate_runs=2)
        verdict = slice_dir / "phases" / "P1" / "gate_fixer_result_r1.json"
        state["in_flight"] = {"phase": "1", "role": "test-fixer", "round": 1,
                              "verdict_path": str(verdict),
                              "session": "sess-dead", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [(*FIXER_ISSUES, commits_round(repo)),
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         resume=True, repo_root=repo, gates=[False, True])
        r.fake_git.branches.add("phase/074-P1")
        dead_round_in(r, repo)
        assert run_to_exit(r) == 0 and not r.script
        fixer = next(s for s in r.spawned if s[0] == "test-fixer")
        assert fixer[2] == 1 and fixer[4] is None, "dispatched afresh"
        assert (repo, ("reset", "--hard", "HEAD")) \
            in r.fake_git.mutations("reset")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1
        assert [m["round"] for m in ps["measurements"]] == [1]
        # what the dead fixer left uncommitted is set aside under its name,
        # and the next writer is told whose it was
        patch = set_aside_dir(slice_dir) / "fixer-r1.patch"
        assert patch.read_text() == DEAD_ROUND_DIFF
        [fix] = gate_fix_prompts(r)
        assert ("The test-fixer of gate-fix round 1 of this phase died with "
                "uncommitted work, and the resume set it aside") in flat(fix)
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] the interrupted test-fixer (gate-fix round 1) is not "
                "reattached — the gate runs again first") in log
        assert "[P1] gate-fix round 1 died before its fix" in log


def test_the_gates_fixer_is_told_how_to_run_a_list_where_the_driver_ran_one():
    """By the run on the phase's tree, whatever the merge base's came to: a
    base from before the project read the variable proves nothing against it.
    Nothing where that run measured nothing, or no list was run."""
    lint = f"kc project lint --project {PROJECT}"
    red = (1, [T_SORT])
    # a full measurement gates the tree again, red, before the fixer
    for gates, tree, base, worked in (
            ([red], [red], (), True), ([red], (), (), True),
            ([red, red], [red], [(1, None)], True),
            ([red, red], [(1, None)], (), False),
            ([(1, None), red], (), (), False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, suites=one_suite(gates, tree=tree, base=base))
            assert code == 0 and not r.script
            m, prompt = measurement(slice_dir), flat(fixer_prompt(r))
            path = str(outputs_of(r) / f"gate_r1_{PROJECT}_failed-tests.txt")
            assert m.get("lists") == ({APP_TEST: path} if worked else None)
            assert ("DEV_RERUN_TESTS" in prompt) is worked
            assert (f" - `DEV_RERUN_TESTS=<file> {APP_TEST}`, run from "
                    f"{r.repo_root}, runs only the tests named in `<file>`, "
                    "repeated on one process. The driver's own list is "
                    f"{path}. A list of yours is written the same way: one "
                    "name a line, as that file has them. - The phase's "
                    "section of the plan:" in prompt) is worked
    # the lint's own fixer: no command that takes a list went red
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(tmp, FIXED, lint_rcs=[1, 1, 0])
        assert code == 0 and measurement(slice_dir)["red"] == [lint]
        assert "DEV_RERUN_TESTS" not in fixer_prompt(r)
    # two suites: each command with the list that is its own
    assert flat(red_measurement.rerun_list_line({"a b": "/1", "c": "/2"}, "/w")) == (
        "- `DEV_RERUN_TESTS=<file> a b` and `DEV_RERUN_TESTS=<file> c`, run "
        "from /w, each run only the tests named in `<file>`, repeated on one "
        "process. The driver's own list is /1 for `a b`; /2 for `c`. A list "
        "of yours is written the same way: one name a line, as that file has "
        "them.")
    assert red_measurement.rerun_list_line({}, "/w") == ""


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
