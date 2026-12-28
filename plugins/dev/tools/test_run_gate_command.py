"""Tests for run_gate_command.py — a gate's command and what it leaves: kc's full output in the
gate's log, the tests it counted, the environment it was given, and a red suite's
`test-results/`, copied.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
import gate_output  # noqa: E402
import kc_environment  # noqa: E402
from run_prompts import GATE_COPIED_LINE  # noqa: E402
from testkit_driver import PROJECT, Bailout, RunLoop, patched  # noqa: E402
from testkit_gate import (  # noqa: E402
    BARE_ARGV,
    BARE_LINT_ARGV,
    CEXEC_MISSING,
    FULL_TAIL,
    LONG_AGO,
    MIGRATION_ARGV,
    ROOT_ARGV,
    ROOT_LINT_ARGV,
    SMALL_CAP,
    TREE,
    KcExitLoop,
    KcFullOutputLoop,
    base_tree,
    fixer_prompt,
    gate_fix_prompts,
    gate_rows,
    kc_full_log,
    outputs_of,
    root_components,
    split_components,
    suite_writes,
    tree_is,
)
from testkit_labeller_tools import kc_apps  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import FIXER_FIXES, FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    KC_FULL_NAME,
    component_argv,
    lint_argv,
    load_state,
    make_sibling,
    make_slice,
    records_in,
    resume_state,
    rows_of,
)
from testkit_sweep import KcCountsLoop, counted, kc_pytest_out  # noqa: E402

# -- kc's full output inlined into the gate log (AIWF-85) ---------------------
#
# `kc project test` prints a status line and the last few lines per
# statement, and closes on `full output: /tmp/kc/project/test-….log` — a file
# kc keeps for 20 runs and a restart loses. The reviewer, told the gate log
# holds the full output, had to open /tmp; the driver now appends that file.

def test_the_gate_log_inlines_kcs_full_output_after_kcs_own_lines():
    """The history row's summary stays kc's own last line, never the
    inlined file's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        full = kc_full_log(tmp, "test-20261021T010554Z-653.log",
                           "collected 12 items\nlast line of the full log\n")
        r = KcFullOutputLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gate_rcs=[0],
                             full_outputs=[full])
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        log = Path(state["phases"]["1"]["gate_green_log"]).read_text()
        lint = " ".join(lint_argv(PROJECT))
        assert log == (f"kc project test --project {PROJECT}: exit 0\n"
                       f"full output: {full}\n"
                       f"\n=== kc's full output ({full}) ===\n"
                       "collected 12 items\nlast line of the full log\n"
                       f"\n=== `{lint}` from {repo} ===\n{lint}: exit 3\n")
        row = next(h for h in state["history"] if h["role"] == "gate")
        assert row["summary"] == f"full output: {full}"


FULL_HEAD = "collected 99 it\n"                     # 16 bytes


def test_a_full_output_over_the_cap_keeps_its_head_and_its_tail():
    """Slice 030's gate logs were 35 MB, nearly all kc's full output: past
    the cap the log takes its head, a line saying how much was cut, and its
    tail — which ends on the output's own last line, the runner's summary.
    The history row's summary stays kc's own last line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        full = kc_full_log(tmp, "test-huge.log",
                           FULL_HEAD + "cut me\n" + FULL_TAIL)
        r = KcFullOutputLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gate_rcs=[0],
                             full_outputs=[full])
        with patched(gate_output, **SMALL_CAP):
            assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        log = Path(state["phases"]["1"]["gate_green_log"]).read_text()
        lint = " ".join(lint_argv(PROJECT))
        assert log == (f"kc project test --project {PROJECT}: exit 0\n"
                       f"full output: {full}\n"
                       f"\n=== kc's full output ({full}) ===\n"
                       + FULL_HEAD
                       + "=== … 7 bytes of kc's full output cut here: the "
                       "first 16 bytes and the last 32 bytes are kept ===\n"
                       + FULL_TAIL
                       + f"\n=== `{lint}` from {repo} ===\n{lint}: exit 3\n")
        assert "cut me" not in log
        row = next(h for h in state["history"] if h["role"] == "gate")
        assert row["summary"] == f"full output: {full}"


def test_a_full_output_of_exactly_the_cap_is_inlined_whole():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        full = kc_full_log(tmp, "test-cap.log", FULL_HEAD + FULL_TAIL)
        r = KcFullOutputLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gate_rcs=[0],
                             full_outputs=[full])
        with patched(gate_output, **SMALL_CAP):
            assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        log = Path(state["phases"]["1"]["gate_green_log"]).read_text()
        assert (f"\n=== kc's full output ({full}) ===\n"
                + FULL_HEAD + FULL_TAIL + "\n=== `") in log
        assert "cut here" not in log


def test_a_full_output_file_that_is_gone_is_said_and_not_inlined():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        gone = str(Path(tmp) / "test-rotated-out.log")
        r = KcFullOutputLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gate_rcs=[0],
                             full_outputs=[gone])
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        log = Path(state["phases"]["1"]["gate_green_log"]).read_text()
        assert (f"full output: {gone}\n\n=== kc's full output ({gone}) is "
                "gone — not inlined ===\n\n=== `kc project lint") in log
        row = next(h for h in state["history"] if h["role"] == "gate")
        assert row["summary"] == f"full output: {gone}"


def test_the_missing_tool_scan_never_reads_the_inlined_full_output():
    """A red whose kc lines are clean is a fix round, even when a failing
    test's full output quotes cexec's missing-tool line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        full = kc_full_log(tmp, "test-red.log",
                           f"FAILED test_cexec_message\n{CEXEC_MISSING}")
        r = KcFullOutputLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                         V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gate_rcs=[1, 1, 0],
                             full_outputs=[full, full])
        assert run_to_exit(r) == 0
        assert not r.script
        assert not (slice_dir / "bailout.json").exists()
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1
        red_log = Path(ps["gate_green_log"]).with_name("gate_r1.log")
        assert f"=== kc's full output ({full}) ===\n" \
            f"FAILED test_cexec_message\n{CEXEC_MISSING}" in red_log.read_text()


def test_each_gate_command_inlines_its_own_full_output():
    """A command's pointer search starts where it began: the first one's
    pointer and its inlined file are never inlined again, whether a later one
    has a pointer of its own or none."""
    app = component_argv(PROJECT)
    for later in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First phase",
                                                       "root")])
            root_full = kc_full_log(tmp, "test-root.log", "ROOT-FULL\n")
            lint_full = kc_full_log(tmp, "lint-root.log", "LINT-FULL\n")
            app_full = kc_full_log(tmp, "test-app.log", "APP-FULL\n")
            r = KcFullOutputLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo, gate_rcs=[3, 0], lint_rcs=[0],
                full_outputs=[root_full, *([lint_full, app_full] if later
                                           else [])])
            with patched(kc_environment, load_project_dirs=root_components):
                assert run_to_exit(r) == 0
            assert [argv for argv, _, _ in r.phase_gate_order] == [
                ROOT_ARGV, ROOT_LINT_ARGV, app]
            state = load_state(slice_dir)
            log = Path(state["phases"]["1"]["gate_green_log"]).read_text()
            marks = ["--project root: exit 3", f"full output: {root_full}",
                     f"=== kc's full output ({root_full}) ===", "ROOT-FULL",
                     "=== `kc project lint --project root`",
                     f"=== root declares no tests: `{' '.join(app)}` ===",
                     f"--project {PROJECT}: exit 0"]
            if later:
                marks += [f"full output: {app_full}",
                          f"=== kc's full output ({app_full}) ===",
                          "APP-FULL"]
                row = next(h for h in state["history"] if h["role"] == "gate")
                assert row["summary"] == f"full output: {app_full}"
            at = [log.index(mark) for mark in marks]
            assert at == sorted(at)
            assert log.count("=== kc's full output") == (3 if later else 1)
            assert log.count("ROOT-FULL") == 1


def test_the_variables_reach_one_command_and_never_the_drivers_environment():
    """The real subprocess seam: `env` is over the driver's own environment
    for the command it is given with, and the next one has none of it."""
    show = ["sh", "-c", 'echo "[$DEV_FAILED_TESTS|$DEV_RERUN_TESTS|$HOME]"']
    # what the next command has of them: the driver's own, where this suite
    # is itself a gate's run
    own, given = (os.environ.get(name, "") for name in (
        failed_tests.FAILED_TESTS_ENV, failed_tests.RERUN_TESTS_ENV))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RunLoop(slice_dir, resume=False)
        log_path = Path(tmp) / "gate_r1.log"
        env = failed_tests.failed_tests_env(component_argv(PROJECT), log_path,
                                            Path("/lists/one.txt"))
        before, home = dict(os.environ), os.environ.get("HOME", "")
        with open(log_path, "w") as log_file:
            assert r._gate_exec(show, repo, log_file, env) == 0
            assert r._gate_exec(show, repo, log_file) == 0
            assert r._base_exec(show, repo, log_file, env) == 0
        assert dict(os.environ) == before
        listed = Path(tmp).absolute() / f"gate_r1_{PROJECT}_failed-tests.txt"
        assert log_path.read_text() == (
            f"[{listed}|/lists/one.txt|{home}]\n"
            f"[{own}|{given}|{home}]\n"
            f"[{listed}|/lists/one.txt|{home}]\n")
    for argv in (lint_argv(PROJECT), BARE_LINT_ARGV,
                 ["kc", "project", "build"], MIGRATION_ARGV):
        assert failed_tests.failed_tests_env(argv, log_path) is None


# -- a red phase gate keeps what its suites left in test-results/ (AIWF-238) --
#
# The phase gate kept its log alone, and the measurement's re-gate and the
# test-fixer's own runs empty Playwright's test-results/: the failing tests'
# error-context.md, screenshot and logs were gone before anyone read them. A
# red `kc project test` of the phase gate now has what it wrote there copied
# beside its log, as a sweep test row does; the merge base's run copies none.

class GateWritesLoop(KcExitLoop):
    """KcExitLoop whose phase-gate `gate_rcs`, and ScriptedLoop's
    `base_gates` for the merge base's run, may hold a callable standing in
    for the suite (`suite_writes`): it does on disk what the suite would and
    returns the exit code."""

    def _gate_exec(self, argv, cwd, log_file, env=None):
        if not self._sweeping and argv[:3] != ["kc", "project", "lint"] \
                and self.gate_rcs and callable(self.gate_rcs[0]):
            self.gate_rcs[0] = self.gate_rcs[0]()
        return super()._gate_exec(argv, cwd, log_file, env)

    def _base_exec(self, argv, cwd, log_file, env=None):
        if self.base_gates and callable(self.base_gates[0]):
            self.base_gates[0] = self.base_gates[0]()
        return super()._base_exec(argv, cwd, log_file, env)


def kept_gate_run(tmp, script, gate_rcs, touched=(), target="frontend",
                  setup=None, **kw):
    """One phase on `target` of split_components' manifest, gated by the
    driver's own gate over `gate_rcs`; its diff touches `touched`. The repo
    is tmp/repo, so a step can name its files before it exists; `setup`
    runs once it does."""
    slice_dir, repo = make_slice(tmp, phases=[("1", "First phase", target)])
    r = GateWritesLoop(slice_dir, script, repo_root=repo, gate_rcs=gate_rcs,
                       **kw)
    r.fake_git.diff_files = "\n".join(touched)
    if setup is not None:
        setup(r)
    with patched(kc_environment, load_project_dirs=split_components):
        code = run_to_exit(r)
    return slice_dir, repo, r, code


COPIED_SAID = "What the red suites left in their test-results/ folders"


def test_a_red_gate_keeps_what_its_suite_left_in_test_results():
    """Copied as soon as the gate is red, before the re-gate empties the
    folder: the failed test's files first within the cap, never a file no
    run of the gate wrote. The re-gate's red keeps its own; the measurement
    names both, and so do the test-fixer's and the writer's prompts."""
    with tempfile.TemporaryDirectory() as tmp:
        results = Path(tmp) / "repo" / "frontend" / gate_output.TEST_RESULTS_DIR
        failed = results / "login-spec-chromium"
        passed = results / "list-spec-chromium"

        def stale(r):
            old = results / "old-run" / "trace.zip"
            old.parent.mkdir(parents=True)
            old.write_bytes(b"t" * 20)
            os.utime(old, (LONG_AGO, LONG_AGO))

        red = suite_writes(1, {failed / "error-context.md": "e" * 10,
                               failed / "test-failed-1.png": b"p" * 30,
                               failed / "backend.log": b"b" * 50,
                               passed / "backend.log": b"q" * 20})
        again = suite_writes(1, {failed / "error-context.md": "again"})
        with patched(gate_output, TEST_RESULTS_DIR_CAP=100):
            slice_dir, repo, r, code = kept_gate_run(
                tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                      V["review_signoff"], *TAIL],
                [red, again, 0], setup=stale)
        assert code == 0 and not r.script
        outputs = outputs_of(r)
        kept = outputs / "gate_r1_frontend_test-results"
        kept_again = outputs / "gate_r2_frontend_test-results"
        assert (kept / ".gitignore").read_text() == "*\n"
        copied = kept / "login-spec-chromium"
        assert (copied / "error-context.md").read_text() == "e" * 10
        assert (copied / "test-failed-1.png").read_bytes() == b"p" * 30
        assert (copied / "backend.log").read_bytes() == b"b" * 50
        # the cap: the failed test's 90 bytes first, the passing test's 20
        # left out; and a file no run of the gate wrote is not its
        assert not (kept / "list-spec-chromium").exists()
        assert not (kept / "old-run").exists()
        # the re-gate's red: what it wrote alone, in a folder of its own
        assert sorted(str(p.relative_to(kept_again))
                      for p in kept_again.rglob("*") if p.is_file()) == [
            ".gitignore", "login-spec-chromium/error-context.md"]
        assert (kept_again / "login-spec-chromium"
                / "error-context.md").read_text() == "again"
        rows = gate_rows(slice_dir)
        assert [h["outcome"] for h in rows] == ["red", "red", "green"]
        assert rows[0]["projects"][0]["artifacts"] == [str(kept)]
        assert rows[1]["projects"][0]["artifacts"] == [str(kept_again)]
        assert "artifacts" not in rows[2]["projects"][0]
        ps = load_state(slice_dir)["phases"]["1"]
        [m] = ps["measurements"]
        assert m["copied"] == [str(kept), str(kept_again)]
        line = GATE_COPIED_LINE.format(paths=f"{kept}, {kept_again}")
        assert (f"first failing statement.\n- {line}\n- The driver's "
                "measurement:") in fixer_prompt(r)
        [fix] = gate_fix_prompts(r)
        assert (f"Its verdict is {outputs / 'gate_fixer_result_r1.json'}.\n"
                f"{line}\n\nMake the gate green") in fix
        log = (slice_dir / "log.txt").read_text()
        cmd = "kc project test --project frontend"
        assert f"[P1] `{cmd}`: copied gate_r1_frontend_test-results\n" in log
        assert f"[P1] `{cmd}`: copied gate_r2_frontend_test-results\n" in log
        assert (f"[P1] `{cmd}`: {results} is over the {100 / 2**20:g} MB cap "
                "— 3 file(s) copied, a failed test's first, smallest first; 1 "
                "(0.0 MB) left out") in log


def test_a_green_gate_copies_nothing_from_test_results():
    with tempfile.TemporaryDirectory() as tmp:
        spec = (Path(tmp) / "repo" / "frontend" / gate_output.TEST_RESULTS_DIR
                / "a-spec")
        slice_dir, repo, r, code = kept_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL],
            [suite_writes(0, {spec / "trace.zip": b"passed"})])
        assert code == 0 and not r.script
        assert (spec / "trace.zip").is_file()
        assert not list(outputs_of(r).glob("*test-results*"))
        [row] = gate_rows(slice_dir)
        assert row["outcome"] == "green"
        assert "artifacts" not in row["projects"][0]
        assert "artifacts" not in \
            load_state(slice_dir)["phases"]["1"]["gate_projects"][0]


def test_a_red_whole_repo_gate_keeps_every_component_that_wrote_files():
    """A whole-repo Target's bare `kc project test` ran every component's
    suite: each component that wrote files keeps them under its own name, in
    kc's order; one that wrote none keeps nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        front = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        back = repo / "backend" / gate_output.TEST_RESULTS_DIR / "b-spec"
        red = suite_writes(1, {front / "error-context.md": "front failed",
                               back / "error-context.md": "back failed"})
        slice_dir, repo, r, code = kept_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [red, 1, 0], target="../repo",
            setup=lambda loop: (loop.repo_root / ".git").mkdir())
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [BARE_ARGV] * 3
        outputs = outputs_of(r)
        kept = [outputs / f"gate_r1_{c}_test-results"
                for c in ("frontend", "backend")]
        assert (kept[0] / "a-spec" / "error-context.md").read_text() \
            == "front failed"
        assert (kept[1] / "b-spec" / "error-context.md").read_text() \
            == "back failed"
        # root's suite and the worker's wrote nothing there; the re-gate's
        # red wrote nothing new
        assert sorted(p.name for p in outputs.glob("*test-results*")) == [
            "gate_r1_backend_test-results", "gate_r1_frontend_test-results"]
        entry = gate_rows(slice_dir)[0]["projects"][0]
        assert (entry["cmd"], entry["artifacts"]) == (
            "kc project test", [str(k) for k in kept])
        [m] = load_state(slice_dir)["phases"]["1"]["measurements"]
        assert m["copied"] == [str(k) for k in kept]


def test_a_red_touched_components_test_keeps_its_results_under_its_name():
    """A touched component's `kc project test --project <c>` covers its own
    folder alone: a file it wrote in the Target's is not copied, nor is
    anything of the Target's green."""
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        repo = Path(tmp) / "repo"
        front = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        back = repo / "backend" / gate_output.TEST_RESULTS_DIR / "b-spec"
        green = suite_writes(0, {front / "trace.zip": b"passed"})
        red = suite_writes(1, {back / "error-context.md": "back failed",
                               front / "late.log": b"not backend's"})
        slice_dir, repo, r, code = kept_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [green, red, 1], touched=["frontend/src/App.tsx",
                                      "backend/app/api.py"])
        assert code == 0 and not r.script
        outputs = outputs_of(r)
        kept = outputs / "gate_r1_backend_test-results"
        assert (kept / "b-spec" / "error-context.md").read_text() \
            == "back failed"
        assert not list(kept.rglob("late.log"))
        assert sorted(p.name for p in outputs.glob("*test-results*")) == [
            "gate_r1_backend_test-results"]
        entries = gate_rows(slice_dir)[0]["projects"]
        assert [(e["project"], e["outcome"], e.get("artifacts"))
                for e in entries] == [("frontend", "green", None),
                                      ("backend", "red", [str(kept)])]
        [m] = load_state(slice_dir)["phases"]["1"]["measurements"]
        assert m["copied"] == [str(kept)]


def test_a_gate_whose_components_kc_cannot_list_copies_nothing():
    """The copies are evidence: a `kc project list` that fails at the gate
    — kc refusing, or no kc at all — is a warning, asked once per gate, and
    the gate's outcome stays its own."""
    for failure in (Bailout("protocol_failure",
                            details="`kc project list --output=json` failed "
                                    "(rc=1): no manifest"),
                    FileNotFoundError(2, "No such file or directory: 'kc'")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First phase",
                                                       "root")])
            spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
            r = GateWritesLoop(slice_dir, [], repo_root=repo, gate_rcs=[
                3, suite_writes(1, {spec / "error-context.md": "failed"})])
            r.state = {"phases": {}, "history": []}
            r.project_dirs = split_components(repo)
            target = r._resolve_target("root")
            calls = []

            def lists(cwd, failure=failure, calls=calls):
                calls.append(Path(cwd))
                if len(calls) == 2:   # the gate's own lists answer
                    raise failure
                return split_components(cwd)

            ps = r._phase_state("1")
            outputs = outputs_of(r)
            outputs.mkdir(parents=True)
            with patched(kc_environment, load_project_dirs=lists):
                passed, _ = r._run_gate("1", ps, outputs, target, "base123")
            assert passed is False
            assert [argv for argv, _, _ in r.phase_gate_runs] == [
                ROOT_ARGV, *(component_argv(c) for c in (
                    "frontend", "backend", "worker"))]
            assert calls == [repo] * 3
            assert (spec / "error-context.md").is_file()
            assert not list(outputs.glob("*test-results*"))
            assert ps["gate_projects"][1]["outcome"] == "red"
            assert all("artifacts" not in p for p in ps["gate_projects"])
            assert r.state["history"][-1]["outcome"] == "red"
            log = (slice_dir / "log.txt").read_text()
            assert log.count("warning: [P1] the components not listed, so a "
                             "red test's test-results/ are not copied — ") == 1


def test_the_merge_base_run_copies_nothing_from_test_results():
    """What the base's run leaves in its worktree's test-results/ is neither
    copied nor left in the phase's tree: the worktree goes with it."""
    with tempfile.TemporaryDirectory() as tmp:
        results = Path(tmp) / "repo" / "frontend" / gate_output.TEST_RESULTS_DIR
        base_results = (Path(tmp) / "scratch" / "worktrees" / "repo"
                        / "074-P1-merge-base" / "frontend"
                        / gate_output.TEST_RESULTS_DIR)
        red = suite_writes(1, {results / "a-spec" / "error-context.md":
                               "the tree's"})
        wrote = []

        def on_base():
            rc_ = suite_writes(1, {base_results / "base-spec"
                                   / "error-context.md": "the base's"})()
            wrote.append((base_results / "base-spec").is_dir())
            return rc_

        slice_dir, repo, r, code = kept_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [red, 1], base_gates=[on_base])
        assert code == 0 and not r.script
        assert r.base_runs == [(component_argv("frontend"), base_tree(r))]
        assert base_results.is_relative_to(base_tree(r))
        assert wrote == [True]
        assert not base_tree(r).exists()
        assert not (results / "base-spec").exists()
        outputs = outputs_of(r)
        kept = outputs / "gate_r1_frontend_test-results"
        assert sorted(p.name for p in outputs.glob("*test-results*")) == [
            kept.name]
        assert not list(outputs.rglob("base-spec"))
        [m] = load_state(slice_dir)["phases"]["1"]["measurements"]
        assert m["base"] == {"kc project test --project frontend": "unread"}
        assert m["copied"] == [str(kept)]


def test_the_gate_fix_prompts_name_no_copies_where_there_are_none():
    """A red whose suites wrote nothing in test-results/ is measured with
    `copied` empty, and neither prompt names copies; a round measured by an
    older plugin, its measurement without `copied`, is the same — and one
    on record with copies names them to the writer's round it reattaches."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = kept_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL], [1, 1, 0])
        assert code == 0 and not r.script
        [m] = load_state(slice_dir)["phases"]["1"]["measurements"]
        assert m["copied"] == []
        assert ("first failing statement.\n- The driver's measurement:"
                in fixer_prompt(r))
        assert COPIED_SAID not in fixer_prompt(r)
        [fix] = gate_fix_prompts(r)
        assert COPIED_SAID not in fix
        assert ".json.\n\nMake the gate green" in fix
    cmd = f"kc project test --project {PROJECT}"
    for copied in (None, ["/o/gate_r1_app_test-results"]):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            measured = {"round": 1, "red": [cmd], "regate": {cmd: "red"},
                        "base": {cmd: "green"}, "base_sha": "base123",
                        "logs": {"gate": "/o/gate_r1.log",
                                 "regate": "/o/gate_r2.log", "base": None},
                        "older": False, "text": "measured on an old plugin."}
            if copied is not None:
                measured["copied"] = copied
            state = resume_state(PROJECT, stage="gate")
            state["phases"]["1"].update(executor_rounds=2, gate_fix_rounds=1,
                                        gate_runs=2, measurements=[measured])
            state["in_flight"] = {
                "phase": "1", "role": "code-writer", "round": 2,
                "verdict_path": str(slice_dir / "phases" / "P1"
                                    / "executor_result_r2.json"),
                "session": None, "started_at": "t"}
            (slice_dir / "state.json").write_text(json.dumps(state))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             resume=True, repo_root=repo, gates=[False, True])
            r.fake_git.branches.add("phase/074-P1")
            assert run_to_exit(r) == 0 and not r.script
            [fix] = gate_fix_prompts(r)
            assert ("The driver's measurement: measured on an old plugin.\n"
                    in fix)
            if copied is None:
                assert COPIED_SAID not in fix
            else:
                assert (GATE_COPIED_LINE.format(paths=copied[0])
                        + "\n\nMake the gate green") in fix


def test_a_phase_gate_entry_keeps_its_own_tests_count_not_the_inlined_repeat():
    """kc's full output, inlined after the command, repeats the summary: the
    entry counts the command's own lines once. The lint beside it is never
    counted."""
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        full = kc_full_log(tmp, KC_FULL_NAME,
                           "collected 12 items\n==== 12 passed in 1.0s ====\n")
        r = KcCountsLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo, outputs={
            (PROJECT, "test"): kc_pytest_out(PROJECT, 12, full),
            (PROJECT, "lint"): "==== 7 passed in 0.1s ====\n"},
            lint_rcs=[0])
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        log = Path(state["phases"]["1"]["gate_green_log"]).read_text()
        assert log.count("==== 12 passed in 1.0s ====") == 2   # the repeat
        [entry] = state["phases"]["1"]["gate_projects"]
        assert entry["test_counts"] == [counted(repo, PROJECT, 12)]
        assert "test_counts" not in entry["lint"]
        rows = rows_of(slice_dir, "gate")
        assert rows and all(row["projects"][0]["test_counts"]
                            == [counted(repo, PROJECT, 12)] for row in rows)
        kept = json.loads((rec.of(slice_dir) / "gates" / "P1_gate_1.json")
                          .read_text())
        assert kept["projects"][0]["test_counts"] == [
            counted(repo, PROJECT, 12)]


def test_a_whole_repo_gates_entry_counts_each_apps_component_by_itself():
    """The one `kc project test` of the repository holds them all, a library
    at the top level above the two of an app."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First phase", "../Sibling")])
        green = kc_apps().replace("[FAILED]", "[  OK  ]")
        r = KcCountsLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo,
                         outputs={(None, "test"): green})
        assert run_to_exit(r) == 0
        [entry] = load_state(slice_dir)["phases"]["1"]["gate_projects"]
        assert entry["test_counts"] == [
            counted(sib, "rows", 2), counted(sib, "core:backend", 12),
            counted(sib, "core:web", 15)]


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
