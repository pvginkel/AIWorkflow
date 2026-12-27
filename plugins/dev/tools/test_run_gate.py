"""Tests for run_gate.py — a phase's gate by the driver's own code, kc's exit codes scripted:
what each code comes to, a root with no tests of its own, and the lint beside each test.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import kc_environment  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import (  # noqa: E402
    ACCEPT_BACKEND_LINT,
    BARE_LINT_ARGV,
    ROOT_ARGV,
    ROOT_LINT_ARGV,
    KcExitLoop,
    base_tree,
    gate_entry,
    gate_rows,
    linting,
    outputs_of,
    root_components,
    split_components,
    touched_gate_run,
)
from testkit_loop import TAIL, V, run_to_exit  # noqa: E402
from testkit_measured import FIXED, listing_run, measurement, one_suite  # noqa: E402
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_RACE,
    T_SORT,
    component_argv,
    entries_in_full,
    lint_argv,
    load_state,
    make_slice,
    phase_section,
    ruled_plan,
)
from testkit_step_lists import still_clock  # noqa: E402

# -- kc's "nothing ran" exit code (KC-81) --------------------------------------
#
# `kc project test|build|lint` exits 3 when its selection holds no statement
# for the verb. Read as red, a target with no tests spawned fix rounds that
# could fix nothing and bailed `gate_red`; read as green, the sweep claimed a
# lint no component defines.

def test_the_drivers_gate_reads_kcs_exit_codes():
    """0 green (recorded), 1 red (a fix round), 2 a usage error (a driver
    bug, never a red suite)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])
        assert run_to_exit(r) == 0
        assert not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        assert r.kc_runs[0][:2] == (["kc", "project", "test", "--project",
                                     PROJECT], repo)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                       gate_rcs=[2])
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"


def test_a_gate_that_ran_nothing_proceeds_unverified_without_a_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, gate_rcs=[3, 3])
        assert run_to_exit(r) == 0
        assert not r.script, "no fix round was spawned"
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["status"] == "merged" and ps["gate_fix_rounds"] == 0
        assert ps["gate_green_commit"] is None
        # the gate stage's run and the merge stage's re-gate (no green on
        # record at the head) both ran nothing, and neither bailed
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "gate"] == ["nothing_ran", "nothing_ran"]
        assert f"{PROJECT} defines no tests — proceeding" \
            in (slice_dir / "log.txt").read_text()


# -- `Target: root`: root's own tests, else every component's (AIWF-26) -------
#
# FieldnotesApp's root declares no `test:` on purpose, so `--project root`
# exited 3 and every root phase passed unverified; KubeCoder's root owns the
# whole Python gate, where every component's suite would run beside it. The
# gate runs root's own first and every other component's only when it ran
# nothing, each a command of its own (AIWF-358).

def root_gate_run(tmp, script, gate_rcs, lint_rcs=()):
    slice_dir, repo = make_slice(tmp, phases=[("1", "First phase", "root")])
    r = KcExitLoop(slice_dir, script, repo_root=repo, gate_rcs=gate_rcs,
                   lint_rcs=lint_rcs)
    with patched(kc_environment, load_project_dirs=root_components):
        code = run_to_exit(r)
    return slice_dir, repo, r, code


@still_clock
def test_a_root_gate_that_ran_nothing_runs_every_components_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [3, 0])
        assert code == 0 and not r.script
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] == [
            (ROOT_ARGV, repo), (component_argv(PROJECT), repo)]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_green_commit"] == r.fake_git.head
        assert ps["gate_cmd"] == "kc project test --project root"
        # one gate run, one history row, one log holding both commands; the
        # row's summary is the suite's, not that root has none
        [row] = [h for h in state["history"] if h["role"] == "gate"]
        assert row["outcome"] == "green"
        assert row["summary"] == f"kc project test --project {PROJECT}: exit 0"
        log = Path(ps["gate_green_log"]).read_text()
        assert log.index("--project root: exit 3") < log.index(
            "=== root declares no tests: `kc project test --project "
            f"{PROJECT}` ===") < log.index(f"--project {PROJECT}: exit 0")
        narration = (slice_dir / "log.txt").read_text()
        assert ("[P1] root declares no tests, so the gate runs every "
                f"component's, each a command of its own: {PROJECT}\n") \
            in narration
        assert ("(0s, kc project test --project root nothing ran; kc project "
                f"test --project {PROJECT} GREEN)") in narration


def test_a_red_component_after_an_empty_root_is_a_red_gate():
    app = component_argv(PROJECT)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            [3, 1, 3, 1, 3, 0])
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert state["phases"]["1"]["gate_fix_rounds"] == 1
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "gate"] == ["red", "red", "green"]
        # its red measured on the merge base, and nothing else there
        assert r.base_runs == [(app, base_tree(r))]
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert (f"The gate went red on `{' '.join(app)}`;"
                in writers[1].replace("\n", " "))
        # the one review came after the fix round's green, never the red
        reviews = [p for role, p in r.prompts if role == "code-reviewer"]
        assert len(reviews) == 1
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            ROOT_ARGV, app] * 3
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(
            tmp, [V["exec_done"]]
            + [FIXER_ISSUES, V["exec_done"]] * driver_config.GATE_FIX_CAP,
            [3, 1] * (2 * driver_config.GATE_FIX_CAP + 1))
        assert code == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "gate_red"
        assert not any(role == "code-reviewer" for role, _ in r.prompts)
        assert load_state(slice_dir)["phases"]["1"]["gate_green_commit"] \
            is None


def test_a_root_with_no_tests_measures_the_red_components_alone():
    """Two of three components go red apart: the re-gate runs those two and
    takes the green one's, the merge base runs them and nothing else, and
    each lists its failing tests in a file of its own."""
    front, back, worker = ("frontend", "backend", "worker")
    root = {("root", "gate"): [(3, None)] * 3}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, ["backend/app/api.py"], "root", split_components,
            suites={**root,
                    **one_suite([(1, None), (1, None)], component=front),
                    **one_suite([(1, None), (0, None)], component=worker)})
        assert code == 0 and not r.script
        assert [run[:2] for run in r.test_runs] == [
            ("root", "gate"), (front, "gate"), (back, "gate"),
            (worker, "gate"),
            (front, "gate"), (worker, "gate"),
            (front, "whole base"), (worker, "whole base"),
            # the gate after the fix, on the same tree
            (front, "gate")]
        m = measurement(slice_dir)
        reds = [" ".join(component_argv(c)) for c in (front, worker)]
        assert m["red"] == list(m["full_runs"]) == list(m["base"]) == reds
        assert m["regate"] == dict(zip(reds, ("red", "green"), strict=True))
        reused = gate_rows(slice_dir)[1]["reused"]
        assert {c: run for c, run in reused.items() if " test" in c} \
            == dict.fromkeys([" ".join(ROOT_ARGV),
                              " ".join(component_argv(back))], "P1 gate r1")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, (), "root", split_components, suites={
                **root,
                **one_suite([(1, [T_RACE])], tree=[(1, [T_RACE])],
                            component=front),
                **one_suite([(1, [T_SORT])], base=[(1, [T_SORT])],
                            component=worker)})
        assert code == 0 and not r.script
        assert r.test_runs[:8] == [
            ("root", "gate", None), (front, "gate", None),
            (back, "gate", None), (worker, "gate", None),
            (front, "tree", [T_RACE]), (worker, "tree", [T_SORT]),
            (front, "base", [T_RACE]), (worker, "base", [T_SORT])]
        assert {p.name for p in outputs_of(r).glob("gate_r1_*")} == {
            f"gate_r1_{c}_failed-tests.txt" for c in (front, back, worker)}


def test_each_component_of_a_root_with_no_tests_has_its_own_timeout():
    """One that runs past GATE_TIMEOUT is named, not the whole repo."""
    def hangs():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"]], (), "root", split_components, suites={
                ("root", "gate"): [(3, None)],
                ("backend", "gate"): [hangs]})
        assert code == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "timeout"
        assert ("gate `kc project test --project backend` exceeded "
                f"{driver_config.GATE_TIMEOUT}s") in bail["details"]


def test_a_root_gate_with_tests_of_its_own_never_runs_the_whole_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0])
        assert code == 0
        assert [argv for argv, _, _ in r.phase_gate_runs] == [ROOT_ARGV]


def test_a_component_gate_that_ran_nothing_never_falls_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, gate_rcs=[3, 3])
        assert run_to_exit(r) == 0
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            ["kc", "project", "test", "--project", PROJECT]] * 2
        assert "whole repo" not in (slice_dir / "log.txt").read_text()


# -- the lint beside the test (AIWF-105) ---------------------------------------
#
# PilotApp slices 008 P10 and 020 P9: the phase gate ran frontend's Playwright
# suite alone, so its `pnpm check` (eslint, `tsc -b`, knip) was never gated,
# while the plans said tsc was green at the phase's gate and the reviewer was
# told not to re-run it. Every project the gate tests is linted beside it.

LINT_TOUCHED = ["frontend/src/App.tsx", "backend/app/api.py"]


@still_clock
def test_the_gate_lints_every_project_it_tests():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 0],
            LINT_TOUCHED, setup=linting(0, 0))
        assert code == 0 and not r.script
        # each project's test, then its lint: the Target first
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_order] == [
            (component_argv("frontend"), repo), (lint_argv("frontend"), repo),
            (component_argv("backend"), repo), (lint_argv("backend"), repo)]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_projects"] == [gate_entry("frontend", "green", "green"),
                                       gate_entry("backend", "green", "green")]
        # the history row records the run's projects, lint beside test
        rows = [h for h in state["history"] if h["role"] == "gate"]
        assert [h["outcome"] for h in rows] == ["green"]
        assert rows[0]["projects"] == ps["gate_projects"]
        log = Path(ps["gate_green_log"]).read_text()
        marks = [log.index(m) for m in (
            "kc project test --project frontend: exit 0",
            f"=== `kc project lint --project frontend` from {repo} ===",
            "kc project lint --project frontend: exit 0",
            "=== the phase's diff touches backend: `kc project test "
            "--project backend` ===",
            "kc project test --project backend: exit 0",
            "=== the phase's diff touches backend: `kc project lint "
            "--project backend` ===",
            "kc project lint --project backend: exit 0")]
        assert marks == sorted(marks)
        # the reviewer is told both ran clean, and not to re-run either
        assert ("(0s, kc project test --project frontend GREEN; kc project "
                "lint --project frontend GREEN; kc project test --project "
                "backend GREEN; kc project lint --project backend GREEN)") \
            in (slice_dir / "log.txt").read_text()


def test_a_red_lint_is_a_red_gate_and_its_fix_round_names_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            [0] * 6, LINT_TOUCHED, setup=linting(0, 1, 0, 1, 0, 0))
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert state["phases"]["1"]["gate_fix_rounds"] == 1
        rows = [h for h in state["history"] if h["role"] == "gate"]
        assert [h["outcome"] for h in rows] == ["red", "red", "green"]
        # a red lint is measured on the merge base as a red test is
        assert r.base_runs == [(lint_argv("backend"), base_tree(r))]
        assert rows[0]["summary"] == "kc project lint --project backend: exit 1"
        assert rows[0]["projects"][1] == gate_entry("backend", "green", "red")
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert ("The gate went red on `kc project lint --project backend`; "
                "its output is in") in writers[1].replace("\n", " ")
        reviews = [p for role, p in r.prompts if role == "code-reviewer"]
        assert len(reviews) == 1, "the review came after the fix round's green"
    # a red lint reds a gate whose tests ran nothing
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[3, 3, 3, 3], lint_rcs=[1, 1])
        assert run_to_exit(r) == 0 and not r.script
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "nothing_ran", "nothing_ran"]
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert (f"The gate went red on `kc project lint --project {PROJECT}`;"
                in writers[1].replace("\n", " "))


@still_clock
def test_a_lint_that_ran_nothing_is_skipped_and_a_clean_one_proves_no_tests():
    # frontend has no lint to run: not red, not named, not uncovered
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 0],
            LINT_TOUCHED, setup=linting(3, 0))
        assert code == 0 and not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 0
        assert ps["gate_green_commit"] == r.fake_git.head
        assert ps["gate_projects"] == [
            gate_entry("frontend", "green", "nothing_ran"),
            gate_entry("backend", "green", "green")]
        assert ("(0s, kc project test --project frontend GREEN; kc project "
                "test --project backend GREEN; kc project lint --project "
                "backend GREEN)") in (slice_dir / "log.txt").read_text()
    # a clean lint over tests that ran nothing proves no tests: the gate ran
    # nothing, and the reviewer is told so
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, gate_rcs=[3, 3], lint_rcs=[0, 0])
        assert run_to_exit(r) == 0 and not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_green_commit"] is None


def test_a_root_target_lints_in_the_same_two_steps_as_it_tests():
    script = [V["exec_done"], V["review_signoff"], *TAIL]
    # root's own lint ran nothing: the whole repo's runs, on its own outcome
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(tmp, script, [0], [3, 0])
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV, BARE_LINT_ARGV]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] == [
            {"project": "root", "cmd": " ".join(ROOT_ARGV), "outcome": "green",
             "lint": {"cmd": "kc project lint", "outcome": "green"}}]
        log = Path(ps["gate_green_log"]).read_text()
        assert log.index("--project root: exit 3") < log.index(
            "=== `kc project lint --project root` ran nothing (exit 3) — the "
            "gate lints the whole repo: `kc project lint` ===") \
            < log.index("kc project lint: exit 0")
        assert ("`kc project lint --project root` ran nothing — root declares "
                "no lint, so the gate lints the whole repo: `kc project "
                "lint`") in (slice_dir / "log.txt").read_text()
    # root's own lint ran: the whole repo's never does
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(tmp, script, [0], [0])
        assert code == 0
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV]
    # the whole repo's lint red: a fix round, told so
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = root_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, *script], [3, 0] * 3,
            [3, 1, 3, 1, 3, 0])
        assert code == 0 and not r.script
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "green"]
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert "The gate went red on `kc project lint`;" in writers[1]


def test_a_lint_an_accept_ruling_covers_is_not_run_at_the_phase_gate():
    """An environment that cannot run a repo's lint gets past the sweep and
    the tool check on accept rulings (Ansible slice 033); the phase gate's
    lint honours them too, or every phase there would red on it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 0],
            LINT_TOUCHED, rulings=[ACCEPT_BACKEND_LINT], setup=linting(0))
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            component_argv("frontend"), lint_argv("frontend"),
            component_argv("backend")]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 0
        assert ps["gate_green_commit"] == r.fake_git.head
        assert ps["gate_projects"] == [
            gate_entry("frontend", "green", "green"),
            gate_entry("backend", "green", "accepted")]
        assert ("=== the phase's diff touches backend: `kc project lint "
                "--project backend` not run: plan.md's `## Driver rulings` "
                "accepts its red (red before this slice, ANS-99) ===") \
            in Path(ps["gate_green_log"]).read_text()
        assert ("`kc project lint --project backend` not run — plan.md's `## "
                "Driver rulings` accepts its red (red before this slice, "
                "ANS-99)") in (slice_dir / "log.txt").read_text()
        # reported once, the first time it took effect
        assert state["rulings_reported"] == ["accept backend lint"]
        assert "Red row accepted by ruling: backend lint" \
            in entries_in_full(slice_dir)
    # the Target's own: no lint ran green, so none is called clean
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "accept app lint — red before this slice, ANS-99")
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert r.phase_lint_runs == []
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] == [gate_entry(PROJECT, "green", "accepted")]
    # root's whole-repo step is covered by any ruling in the repo
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First", "root")])
        ruled_plan(slice_dir, "accept app lint — red before this slice, ANS-99",
                   body=phase_section("1", "First", "root"))
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL], repo_root=repo)
        with patched(kc_environment, load_project_dirs=root_components):
            assert run_to_exit(r) == 0
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"][0][
            "lint"] == {"cmd": "kc project lint", "outcome": "accepted"}
    # an accept ruling never covers a test at the phase gate
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            [0, 1, 0, 1, 0, 0], LINT_TOUCHED,
            rulings=["accept backend test — flaky before this slice, ANS-1"])
        assert code == 0 and not r.script
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1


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
