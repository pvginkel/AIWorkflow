"""Tests for run_sweep_command.py: one command of the full test run, what stopped it short, the
files its suite left and the tests it counted.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_output  # noqa: E402
import labeller_summaries  # noqa: E402
from sweep_prompts import SWEEP_STANCE_NONE  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_environment import KC_DOWN, LOST_LINE, describing, kc_time, oom_entry  # noqa: E402
from testkit_gate import APP_TEST, LONG_AGO, MissingToolLoop, suite_writes  # noqa: E402
from testkit_git import sh  # noqa: E402
from testkit_labeller_tools import kc_apps  # noqa: E402
from testkit_loop import TAIL, V, run_to_exit  # noqa: E402
from testkit_slice import load_state, make_slice, records_in, reviews_of  # noqa: E402
from testkit_sweep import (  # noqa: E402
    KcCountsLoop,
    SweepRunLoop,
    counted,
    kc_pytest_out,
    red_facts_of,
    run_sweep,
    sweep_block_of,
    sweep_row,
)

# -- a test row of the full test run keeps its files; a red one re-runs (AIWF-94)
#
# The sweep kept kc's lines alone. A ModernAppTemplate repo's frontend suite
# overwrote the backend's test_results.md at the repo root; a session's own
# re-run deleted Playwright's test-results/ minutes after; and nothing said
# whether a red reproduced — a flake got a phase appended, and another
# "flake" was a real bug. Every test row now keeps the files its run wrote,
# and a red one re-runs once and stays red either way: whole here, where the
# suite lists no failing tests.

def test_each_test_row_keeps_the_test_results_md_its_own_run_wrote():
    """ModernAppTemplate: backend and frontend both write the repo root's
    test_results.md, so each is copied before the next suite runs; a
    component whose suite writes none is never handed another's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        root_md = repo / gate_output.TEST_RESULTS_NAME
        stale = repo / "worker" / gate_output.TEST_RESULTS_NAME
        stale.parent.mkdir()
        stale.write_text("worker: from some earlier run")
        os.utime(stale, (LONG_AGO, LONG_AGO))
        components = {"backend": repo / "backend",
                      "frontend": repo / "frontend",
                      "worker": repo / "worker"}
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("backend", "test"): [
                suite_writes(1, {root_md: "backend: test_login failed"}),
                suite_writes(1, {root_md: "backend: test_login failed again"})],
            ("frontend", "test"): [
                suite_writes(0, {root_md: "frontend: all passed"})],
        })
        sweep, _ = run_sweep(r, repo, components)
        out_dir = slice_dir / "sweeps" / "r1"
        backend = sweep_row(sweep, "backend")
        kept = out_dir / "repo_backend_test_results.md"
        kept_rerun = out_dir / "repo_backend_test_results_rerun.md"
        assert backend["artifacts"] == [str(kept)]
        assert kept.read_text() == "backend: test_login failed"
        assert backend["rerun"]["artifacts"] == [str(kept_rerun)]
        assert kept_rerun.read_text() == "backend: test_login failed again"
        # a green row keeps its own too
        frontend = sweep_row(sweep, "frontend")
        assert frontend["artifacts"] == [
            str(out_dir / "repo_frontend_test_results.md")]
        assert (out_dir / "repo_frontend_test_results.md").read_text() \
            == "frontend: all passed"
        # the worker's suite wrote nothing: neither its own stale file nor
        # the frontend's, a moment old at the root, is its
        assert sweep_row(sweep, "worker")["artifacts"] == []
        assert not (out_dir / "repo_worker_test_results.md").exists()
        # whoever has the red is told of its row's copies, no other row's
        evidence, _ = red_facts_of(r, sweep, "backend")
        assert evidence[-1] == f"- copied: {kept}, {kept_rerun}"


def test_the_component_directory_is_looked_in_before_the_repo_root():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        name = gate_output.TEST_RESULTS_NAME
        components = {"docs": repo / "docs", "legacy": repo / "legacy"}
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("docs", "test"): [suite_writes(0, {
                repo / "docs" / name: "docs: its own",
                repo / name: "docs: at the root"})],
            # written by the run, but back-dated: older than its start
            ("legacy", "test"): [suite_writes(
                0, {repo / "legacy" / name: "legacy: back-dated"},
                mtime=LONG_AGO)],
        })
        sweep, _ = run_sweep(r, repo, components)
        out_dir = slice_dir / "sweeps" / "r1"
        assert (out_dir / "repo_docs_test_results.md").read_text() \
            == "docs: its own"
        assert sweep_row(sweep, "legacy")["artifacts"] == []


def test_a_red_test_row_keeps_its_test_results_dir_within_the_cap():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        results = repo / "frontend" / gate_output.TEST_RESULTS_DIR
        old = results / "old-run" / "trace.zip"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"t" * 20)
        os.utime(old, (LONG_AGO, LONG_AGO))
        spec = results / "login-spec-chromium"
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {spec / "error-context.md": "x" * 10,
                                 spec / "test-failed-1.png": b"p" * 50,
                                 spec / "video.webm": b"v" * 500}),
                suite_writes(1, {spec / "error-context.md": "again"})],
        })
        with patched(gate_output, TEST_RESULTS_DIR_CAP=100):
            sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        out_dir = slice_dir / "sweeps" / "r1"
        row = sweep_row(sweep, "frontend")
        kept = out_dir / "repo_frontend_test-results"
        assert row["artifacts"] == [str(kept)]
        copied = kept / "login-spec-chromium"
        assert (copied / "error-context.md").read_text() == "x" * 10
        assert (copied / "test-failed-1.png").is_file()
        # the cap: the smallest first, the video left out and logged
        assert not (copied / "video.webm").exists()
        log = (slice_dir / "log.txt").read_text()
        assert f"{results} is over the" in log and "MB cap" in log
        assert ("2 file(s) copied, a failed test's first, smallest first; "
                "1 (0.0 MB) left out") in log
        # a file no run here wrote is not this one's
        assert not (kept / "old-run").exists()
        # still red on its re-run: that run's own files, in a folder of its own
        kept_rerun = out_dir / "repo_frontend_test-results_rerun"
        assert row["rerun"]["artifacts"] == [str(kept_rerun)]
        assert sorted(p.name for p in kept_rerun.rglob("*") if p.is_file()) \
            == [".gitignore", "error-context.md"]
        assert (kept_rerun / "login-spec-chromium"
                / "error-context.md").read_text() == "again"


def test_a_failed_tests_files_are_copied_before_smaller_passing_ones():
    """AIWF-170: PilotApp slice 038's sweep r2 left the failing test's
    backend.log out while passing tests' smaller logs filled the cap. A
    folder holding error-context.md is a failed test's: its files go first,
    its largest included, and the passing tests' fill what is left."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        results = repo / "frontend" / gate_output.TEST_RESULTS_DIR
        failed = results / "late-spec-chromium"
        passed = [results / f"early-spec-{n}-chromium" for n in range(3)]
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {
                    failed / "error-context.md": "e" * 10,
                    failed / "backend.log": b"b" * 60,
                    failed / "attachments" / "frontend.log": b"f" * 5,
                    **{spec / "backend.log": b"p" * 20 for spec in passed}}),
                0],
        })
        with patched(gate_output, TEST_RESULTS_DIR_CAP=100):
            sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        kept = slice_dir / "sweeps" / "r1" / "repo_frontend_test-results"
        assert sweep_row(sweep, "frontend")["artifacts"] == [str(kept)]
        # the failed test's three files, 75 bytes, its largest — larger
        # than any passing test's — among them, a subfolder's file too
        copied = kept / "late-spec-chromium"
        assert (copied / "backend.log").read_bytes() == b"b" * 60
        assert (copied / "error-context.md").is_file()
        assert (copied / "attachments" / "frontend.log").is_file()
        # one passing test's 20 bytes fit in the 25 left; two are left out
        left = [spec.name for spec in passed
                if not (kept / spec.name / "backend.log").exists()]
        assert len(left) == 2
        log = (slice_dir / "log.txt").read_text()
        assert ("4 file(s) copied, a failed test's first, smallest first; "
                "2 (0.0 MB) left out") in log


def test_a_kept_test_results_dir_ignores_itself_in_the_spec_repo():
    """The slice folder's sweep logs are committed with it; the copied
    test-results/ are evidence for this run, not record — and may hold
    videos and traces. The test_results.md copies, small text, stay."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = Path(tmp) / "specs"
        shutil.rmtree(specs / ".git")
        sh(specs, "init", "-q", "-b", "main")
        spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        md = repo / gate_output.TEST_RESULTS_NAME
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {spec / "error-context.md": "failed",
                                 spec / ".gitignore": "!*\n", md: "1 failed"}),
                suite_writes(1, {spec / "error-context.md": "failed again",
                                 md: "1 failed again"})],
        })
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        out_dir = slice_dir / "sweeps" / "r1"
        for name in ("repo_frontend_test-results",
                     "repo_frontend_test-results_rerun"):
            assert (out_dir / name / ".gitignore").read_text() == "*\n"
        status = sh(specs, "status", "--porcelain", "--untracked-files=all")
        assert "test-results" not in status
        assert "sweeps/r1/repo_frontend_test_results.md" in status
        assert "sweeps/r1/repo_frontend_test_results_rerun.md" in status
        assert "sweeps/r1/repo_frontend_test.log" in status


def test_a_test_rerun_that_passes_keeps_no_test_results_dir():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {spec / "error-context.md": "failed"}),
                suite_writes(0, {spec / "trace.zip": b"passed"})],
        })
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        row = sweep_row(sweep, "frontend")
        assert row["rerun"]["outcome"] == "green"
        assert row["rerun"]["artifacts"] == []
        out_dir = slice_dir / "sweeps" / "r1"
        assert not (out_dir / "repo_frontend_test-results_rerun").exists()


def test_a_red_test_row_without_a_test_results_dir_is_no_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / "frontend" / gate_output.TEST_RESULTS_DIR).mkdir(parents=True)
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [1, 1], ("backend", "test"): [1, 1]})
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend",
                                       "backend": repo / "backend"})
        for component in ("frontend", "backend"):   # empty, then missing
            row = sweep_row(sweep, component)
            assert row["artifacts"] == [] and row["rerun"]["artifacts"] == []
        assert not list((slice_dir / "sweeps" / "r1").glob("*test-results*"))


def test_a_green_test_row_does_not_rerun_or_keep_its_test_results_dir():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(0, {spec / "trace.zip": b"t",
                                 repo / gate_output.TEST_RESULTS_NAME: "ok"})]})
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        assert r.sweep_argvs.count(
            ["kc", "project", "test", "--project", "frontend"]) == 1
        row = sweep_row(sweep, "frontend")
        assert row["outcome"] == "green" and "rerun" not in row
        out_dir = slice_dir / "sweeps" / "r1"
        assert row["artifacts"] == [str(out_dir
                                        / "repo_frontend_test_results.md")]
        assert not (out_dir / "repo_frontend_test-results").exists()


def test_lint_and_build_rows_never_rerun_or_keep_files():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        spec = repo / gate_output.TEST_RESULTS_DIR / "a-spec"
        md = repo / gate_output.TEST_RESULTS_NAME
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            (PROJECT, "lint"): [suite_writes(1, {md: "lint", spec / "l": "l"})],
            (PROJECT, "build"): [suite_writes(1, {md: "b", spec / "b": "b"})]})
        sweep, out = run_sweep(r, repo)
        for verb in ("lint", "build"):
            assert r.sweep_argvs.count(
                ["kc", "project", verb, "--project", PROJECT]) == 1
            row = sweep_row(sweep, PROJECT, verb)
            assert row["outcome"] == "red"
            assert "rerun" not in row and "artifacts" not in row
        assert not list((slice_dir / "sweeps" / "r1").glob("*test_results*"))
        assert not list((slice_dir / "sweeps" / "r1").glob("*test-results*"))
        assert f"RED (repo/{PROJECT} lint, repo/{PROJECT} build)" in out
        lint = sweep_row(sweep, PROJECT, "lint")
        assert r._red_facts(lint) == ([f"- the full test run: {lint['log']}"],
                                      "")


# -- a row that a missing tool or a container's kill cut short (AIWF-259) -----

def test_a_sweep_row_that_meets_a_missing_tool_is_unrunnable_not_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = MissingToolLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                        *TAIL],
                            repo_root=repo,
                            sweep_rcs={(PROJECT, "build"): 1})
        assert run_to_exit(r) == 0
        sweep = load_state(slice_dir)["gate_sweep"]
        build = next(row for row in sweep["results"]
                     if row["verb"] == "build")
        assert build["outcome"] == "unrunnable" and build["green"] is False
        assert build["tool"] == "aac-tools"
        assert sweep["outcome"] == "green"
        # nothing else ran green: the sweep proved nothing, never red
        block = sweep_block_of(r, {**sweep, "results": [build]})
        assert SWEEP_STANCE_NONE in block
        assert "GREEN-STANCE" not in block
        [review] = reviews_of(r)
        assert (f"{PROJECT} build → UNRUNNABLE (tool missing) — cexec tool "
                "`aac-tools` is not in this environment") in review
        assert "An UNRUNNABLE row did not run" in review
        row = next(h for h in load_state(slice_dir)["history"]
                   if h["role"] == "sweep")
        assert "1 unrunnable — tool missing" in row["summary"]


class SweepPrintsLoop(SweepRunLoop):
    """SweepRunLoop whose sweep runs print `prints[(component, verb)]` after
    their exit line, the phase gate's printing nothing more; `services` is
    the describe's answer for `describing(lambda: loop.services)`."""

    def __init__(self, slice_dir, script, prints=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.prints = dict(prints or {})
        self.services = []

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        if self._sweeping and (text := self.prints.get((argv[4], argv[2]))):
            log_file.write(text)
        return rc_


def kills_postgres(loop, limit="512Mi"):
    """A sweep step: postgres is OOM-killed at `limit` while the suite runs,
    and the suite goes red."""
    def step():
        loop.services = [oom_entry(kc_time(datetime.now(UTC)),
                                   limit=limit)]
        return 1
    return step


def test_a_sweep_row_a_service_kill_cut_short_names_it_and_is_not_rerun():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [], repo_root=repo)
        r.sweep_steps[(PROJECT, "test")] = [kills_postgres(r), 1]
        asked = []
        with describing(lambda: r.services, asked):
            sweep, out = run_sweep(r, repo)
        test_argv = ["kc", "project", "test", "--project", PROJECT]
        assert r.sweep_argvs.count(test_argv) == 1, "no re-run"
        assert asked == ["services"], "only the red row asked"
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and sweep["outcome"] == "red"
        assert row["killed"] == [{"name": "postgres", "kind": "service",
                                  "memoryLimit": "512Mi"}]
        assert "rerun" not in row and row["artifacts"] == []
        assert (f"full test run r1 → RED (repo/{PROJECT} test (postgres OOMKilled "
                "at 512Mi))") in out
        assert (f"[full test run] repo/{PROJECT} test → RED: postgres OOMKilled at "
                "512Mi (") in (slice_dir / "log.txt").read_text()
        assert r._row_label(row, "red", None) \
            == "RED: postgres OOMKilled at 512Mi"
        # where kc names no limit, the row names none
        r.sweep_steps[(PROJECT, "test")] = [kills_postgres(r, limit=None)]
        with describing(lambda: r.services):
            sweep, _ = run_sweep(r, repo)
        assert r._row_label(sweep_row(sweep, PROJECT), "red", None) \
            == "RED: postgres OOMKilled"


def test_a_sweep_row_whose_tool_container_was_lost_names_it_everywhere():
    """In a run: the announce, the summary and the bail, which is the
    operator's: no session is dispatched on the red, the review does not
    start, and the record goes, so that the resume runs the suites again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                            sweep_steps={(PROJECT, "test"): [1, 1]},
                            prints={(PROJECT, "test"): LOST_LINE})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert run_to_exit(r) == 4
        test_argv = ["kc", "project", "test", "--project", PROJECT]
        assert r.sweep_argvs.count(test_argv) == 1, "no re-run"
        state = load_state(slice_dir)
        assert state["gate_sweep"] is None and state["run_phase"] == "sweep"
        summary = next(h for h in state["history"]
                       if h["role"] == "sweep")["summary"]
        assert summary == f"repo/{PROJECT} test (modern-app tool container " \
                          "lost mid-run)"
        assert (f"full test run r1 → RED (repo/{PROJECT} test (modern-app tool "
                "container lost mid-run))") in out.getvalue()
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"]) == ("service_oom_killed",
                                                      True)
        assert "modern-app" in bail["details"]
        assert f"`{APP_TEST}` in {repo}" in bail["details"]


def test_a_sweep_red_with_no_kill_since_it_began_still_reruns():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [], repo_root=repo,
                            sweep_steps={(PROJECT, "test"): [1, 1]})
        # a kill from before the command began is an earlier run's
        r.services = [oom_entry(kc_time(datetime.now(UTC)
                                        - timedelta(hours=1)))]
        asked = []
        with describing(lambda: r.services, asked):
            sweep, out = run_sweep(r, repo)
        assert asked == ["services"]
        row = sweep_row(sweep, PROJECT)
        assert "killed" not in row and row["rerun"]["outcome"] == "red"
        assert f"full test run r1 → RED (repo/{PROJECT} test (reproduced))" in out
        assert r._row_label(row, "red", None) == "RED (reproduced)"
    # kc not answering: a warning, and the row as before
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [], repo_root=repo,
                            sweep_steps={(PROJECT, "test"): [1, 0]})
        with describing(KC_DOWN):
            sweep, _ = run_sweep(r, repo)
        row = sweep_row(sweep, PROJECT)
        assert "killed" not in row and row["rerun"]["outcome"] == "green"
        assert (f"warning: [full test run] repo/{PROJECT} test's red not checked for a "
                "service killed for memory — `kc env describe --output=json` "
                "failed (rc=1): no pod") in (slice_dir / "log.txt").read_text()


# -- the tests that a row's log counted (D7) ----------------------------------

def counts_raise(text, component=None):
    raise ValueError("the reader broke")


def test_a_sweep_test_row_keeps_the_tests_its_log_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [], repo_root=repo, outputs={
            ("backend", "test"): kc_pytest_out("backend", 12),
            # a summary in a lint's output is never a test count
            ("backend", "lint"): "==== 3 passed in 0.1s ====\n",
            ("frontend", "test"): "frontend: cexec x pnpm test    [  OK  ]\n"})
        sweep, _ = run_sweep(r, repo, {"backend": Path(repo),
                                       "frontend": Path(repo)})
        assert sweep["outcome"] == "green"
        assert sweep_row(sweep, "backend")["test_counts"] == [
            counted(repo, "backend", 12)]
        for component, verb in (("backend", "lint"), ("backend", "build"),
                                ("frontend", "test"), ("frontend", "lint")):
            assert "test_counts" not in sweep_row(sweep, component, verb)
        assert r.state["gate_sweep"] == sweep
        kept = json.loads((rec.of(slice_dir) / "sweeps" / "r1.json")
                          .read_text())
        assert sweep_row(kept, "backend")["test_counts"] == [
            counted(repo, "backend", 12)]


def test_a_sweep_test_row_of_an_apps_component_counts_as_red_what_kc_marks_so():
    """The component's name has a colon, and its suite passed every test."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("core:web", "test"): [1, 1]}, outputs={
            (component, "test"): kc_apps(component)
            for component in ("rows", "core:backend", "core:web")})
        sweep, _ = run_sweep(r, repo, {
            "rows": repo / "rows", "core:backend": repo / "core" / "backend",
            "core:web": repo / "core" / "web"})
        assert sweep_row(sweep, "core:web")["outcome"] == "red"
        assert [row["test_counts"] for row in sweep["results"]
                if row["verb"] == "test"] == [
            [counted(repo, "rows", 2)], [counted(repo, "core:backend", 12)],
            [counted(repo, "core:web", 15, passed=False)]]


def test_a_reader_that_raises_leaves_no_count_and_every_outcome_recorded():
    with tempfile.TemporaryDirectory() as tmp, \
            patched(labeller_summaries, kc_test_counts=counts_raise):
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [], repo_root=repo, outputs={
            (PROJECT, "test"): kc_pytest_out(PROJECT, 12)})
        sweep, _ = run_sweep(r, repo)
        assert sweep["outcome"] == "green"
        assert all("test_counts" not in row for row in sweep["results"])
        r.state["history"] = []
        r._doc_gate_exec = lambda argv, log_file: log_file.write(
            kc_pytest_out(PROJECT, 12)) and 0
        green, _ = RunLoop._run_doc_gate(r, {"gate_runs": 0})
        assert green and r.state["history"][-1]["outcome"] == "green"
        assert "test_counts" not in r.state["history"][-1]
    with tempfile.TemporaryDirectory() as tmp, \
            patched(labeller_summaries, kc_test_counts=counts_raise):
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo, outputs={
            (PROJECT, "test"): kc_pytest_out(PROJECT, 12)})
        assert run_to_exit(r) == 0
        [entry] = load_state(slice_dir)["phases"]["1"]["gate_projects"]
        assert entry["outcome"] == "green" and "test_counts" not in entry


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
