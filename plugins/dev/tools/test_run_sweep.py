"""Tests for run_sweep.py: the full test run, what it covers, what it came to, and the reds it puts
on record in a repo whose phase gates run a selection.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_commands  # noqa: E402
from sweep_prompts import SWEEP_STANCE_NONE  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import APP_TEST, KcExitLoop, split_components  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import SELECTING_RC, SelectingLoop, selecting_run  # noqa: E402
from testkit_script import FIXER_UNPLACED, RED_TAIL  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    T_SORT,
    component_argv,
    flat,
    load_state,
    make_sibling,
    make_slice,
    phase_section,
    reviews_of,
    ruled_plan,
)
from testkit_sweep import sweep_row  # noqa: E402

# -- a red sweep after phase gates that ran a selection (AIWF-318) ------------

def test_a_red_sweep_after_gates_that_selected_is_on_record():
    """The command, its tests, the gates that ran it over a selection and its
    re-run's outcome, which is its failing tests' alone where it listed any. A
    suite no phase gate ran says so, one that lists nothing has no tests, a
    red lint is none of it, and a sweep again adds to the record."""
    touched = ["frontend/a.ts", "backend/b.py"]
    front, back, worker = (" ".join(component_argv(c)) for c in (
        "frontend", "backend", "worker"))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], FIXER_UNPLACED, FIXER_UNPLACED, *RED_TAIL],
            touched, setup=lambda lp: ruled_plan(
                lp.slice_dir, "accept root lint — red on the base too",
                body=phase_section("1", "First phase", "frontend")),
            target="frontend", components=split_components, suites={
                ("frontend", "sweep"): [(1, [T_RACE, T_SORT])],
                ("frontend", "sweep alone"): [(1, [T_RACE])],
                ("frontend", "sweep base"): [(1, [T_RACE])],
                ("backend", "sweep"): [(1, None)],
                ("worker", "sweep"): [(1, [T_OLD])]},
            sweep_rcs={("root", "lint"): 1})
        assert code == 0 and not r.script
        assert [s for s in r.selections[2:] if s[2]] == []
        repo = str(r.repo_root)
        assert load_state(slice_dir)["selection_reds"] == [
            {"sweep": 1, "repo": repo, "cmd": front,
             "tests": [T_RACE, T_SORT], "gates": ["P1 gate r1"],
             "rerun": "red", "fixer": "issues"},
            {"sweep": 1, "repo": repo, "cmd": back, "tests": None,
             "gates": ["P1 gate r1"], "rerun": "green", "fixer": "issues"},
            {"sweep": 1, "repo": repo, "cmd": worker, "tests": [T_OLD],
             "gates": [], "rerun": "green", "fixer": "issues"}]
        # the first run lists its reds beside its log and is given no more,
        # and so does the whole re-run of a suite that listed none
        sweeps = slice_dir / "sweeps" / "r1"
        first = [next(env for argv, env in r.kc_envs[4:]
                      if argv == component_argv(c))
                 for c in ("frontend", "backend")]
        assert first == [{"DEV_FAILED_TESTS": str(
            sweeps / f"repo_{c}_test_{c}_failed-tests.txt")}
            for c in ("frontend", "backend")]
        assert [env for argv, env in r.kc_envs[4:]
                if argv == component_argv("backend")][1:] == [
            {"DEV_FAILED_TESTS": str(sweeps / "repo_backend_test_rerun_"
                                              "backend_failed-tests.txt")}]
        assert not [env for argv, env in r.kc_envs if argv[2] != "test" and env]
        row = sweep_row(load_state(slice_dir)["gate_sweep"], "frontend")
        assert row["outcome"] == "red" and row["rerun"]["outcome"] == "red"
        assert set(row) == {"repo", "component", "verb", "outcome", "green",
                            "log", "duration_s", "artifacts", "rerun"}
        log = (slice_dir / "log.txt").read_text()
        assert ("[full test run] repo/frontend test went red after phase gates over a "
                f"selection of it (P1 gate r1): `{T_RACE}`, `{T_SORT}`\n") in log
        assert ("[full test run] repo/backend test went red after phase gates over a "
                "selection of it (P1 gate r1): it listed no tests\n") in log
        assert ("[full test run] repo/worker test went red and no phase gate ran a "
                f"selection of it: `{T_OLD}`\n") in log
        r._note_selection_red(2, row)
        assert [x["sweep"] for x in r.state["selection_reds"]] == [1, 1, 1, 2]


def test_a_sweep_row_that_is_no_test_gone_red_is_not_on_record():
    """A green one, a lint's red, and a red a container's kill cut short."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red", "log": str(Path(tmp) / "x.log")}
        for over in ({"outcome": "green"}, {"verb": "lint"},
                     {"killed": [{"name": "postgres"}]}):
            r._note_selection_red(1, {**row, **over})
        assert "selection_reds" not in r.state
        r._note_selection_red(1, row)
        assert r.state["selection_reds"] == [
            {"sweep": 1, "repo": str(repo), "cmd": APP_TEST, "tests": None,
             "gates": [], "rerun": None}]


# -- the full test run ----------------------------------------------------------
#
# Slice 152 reached the end of its phases with a manual known-red ("owed to
# the doc phase"), the test agent pushed "to confirm", and CI failed a build
# the tree could never pass. The driver sweeps lint+build+test per component
# once the last phase has merged: a red is routed before the slice review
# starts (red_run.py), never discovered at push time, and a run that holds
# none stands for the rest of the slice and rides the review's and Acceptance's
# dispatches as deterministic fact.

def test_gate_sweep_runs_at_loop_tail_and_is_commit_stamped():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        # per component (the stub manifest has one), per verb, exactly once:
        # the record is the review's and the test dispatch's too
        assert r.sweep_calls == [(str(repo), PROJECT, v)
                                 for v in ("lint", "build", "test")]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        sweep = state["gate_sweep"]
        assert sweep["green"] is True
        assert sweep["commits"] == {str(repo): r.fake_git.head}
        assert len(sweep["results"]) == 3
        assert all(Path(res["log"]).is_file() for res in sweep["results"])


def test_gate_sweep_report_rides_the_review_and_test_dispatches():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        [review] = reviews_of(r)
        assert "loop-tail gate sweep" in review
        assert f"{PROJECT} lint → GREEN" in review
        assert str(slice_dir / "sweeps" / "r1") in review
        assert "do not re-run them to confirm it" in flat(review)
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert f"{PROJECT} test → GREEN" in test_prompt
        assert "do not re-run them to confirm it" in test_prompt
        assert ("A rebase produces a tree nothing has run against, so after "
                "one you run the gate that the command given for that repo "
                "names"
                ) in test_prompt
        assert "a branch whose gates are red is not pushed" in test_prompt


def test_sweep_targets_exclude_the_spec_repo_and_manifestless_repos():
    with tempfile.TemporaryDirectory() as tmp:
        sib_m = make_sibling(tmp, name="WithManifest")
        sib_n = make_sibling(tmp, name="NoManifest", manifest=False)
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(sib_m): "main",
                             str(sib_n): "main", str(specs): "main"}}
        assert sorted(str(t) for t in r._sweep_targets()) \
            == sorted([str(repo), str(sib_m)])


def test_sweep_with_no_targets_reports_unverified():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".kubecoder" / "project.yaml").unlink()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert r.sweep_calls == []
        assert load_state(slice_dir)["gate_sweep"]["results"] == []
        assert "unverified" in reviews_of(r)[0]


def test_a_sweep_row_that_ran_nothing_is_neither_green_nor_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, sweep_rcs={(PROJECT, "lint"): 3})
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        sweep = state["gate_sweep"]
        assert sweep["outcome"] == "green" and sweep["green"] is True
        assert {row["verb"]: (row["outcome"], row["green"])
                for row in sweep["results"]} == {
            "lint": ("nothing_ran", False), "build": ("green", True),
            "test": ("green", True)}
        row = next(h for h in state["history"] if h["role"] == "sweep")
        assert row["outcome"] == "green"
        assert row["summary"] == "3 command(s), 1 of them ran nothing"
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            assert f"{PROJECT} lint → nothing ran — " in prompt
            assert f"{PROJECT} test → GREEN — " in prompt
            flat = prompt.replace("\n", " ")
            assert "Every row that ran is GREEN" in flat
            assert "A `nothing ran` row found nothing to run" in flat


def test_a_sweep_in_which_nothing_ran_reads_as_unverified():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo,
                       sweep_rcs={(PROJECT, verb): 3
                                  for verb in gate_commands.SWEEP_VERBS})
        assert run_to_exit(r) == 0
        sweep = load_state(slice_dir)["gate_sweep"]
        assert sweep["outcome"] == "nothing_ran" and sweep["green"] is False
        [review] = reviews_of(r)
        assert f"{PROJECT} build → nothing ran" in review
        assert SWEEP_STANCE_NONE in review
        assert "GREEN" not in review and "RED row" not in review


def test_a_red_row_beside_one_that_ran_nothing_is_a_red_sweep():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], *RED_TAIL],
                       repo_root=repo, sweep_rcs={(PROJECT, "lint"): 3,
                                                  (PROJECT, "test"): 1})
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["gate_sweep"]["outcome"] == "red"
        assert not r.script, "the red had its fixer"
        [review] = reviews_of(r)
        assert f"{PROJECT} lint → nothing ran" in review
        assert f"{PROJECT} test → RED (reproduced), noted (" in review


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
