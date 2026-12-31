"""Tests for run_greens.py — a gate's command that an earlier green of the run stands for: on
the same tree, over a change that a suite does not read, and, after the full test run, over
one that is no file of its component.
"""

import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import kc_environment  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_gate import (  # noqa: E402
    TREE,
    KcExitLoop,
    apps_components,
    gate_rows,
    outputs_of,
    split_components,
    suite_writes,
    tree_is,
)
from testkit_git import edit, plain_git, sh  # noqa: E402
from testkit_loop import TAIL, V, run_to_exit  # noqa: E402
from testkit_slice import component_argv, lint_argv, load_state, make_slice, rc  # noqa: E402
from testkit_sweep import (  # noqa: E402
    API,
    EVERY,
    SweepRunLoop,
    doc_gate_runs,
    greens_repo,
    run_sweep,
    sweep_block_of,
    sweep_row,
    tail_gate,
    tail_repo,
    verbs,
)
from testkit_wrap_up import WRAP  # noqa: E402

# -- a green taken from an earlier gate on the same tree (AIWF-142) -----------
#
# Every gate the driver runs records each command that went green or ran
# nothing on the tree it ran on, and a later gate on that tree takes it in
# place of running the command.

def test_a_gate_takes_an_earlier_gates_green_on_the_same_tree():
    """AIWF-142: a command an earlier gate of this run ran green, or that
    ran nothing, on the tree a gate is to run on is not run again — not by
    the next phase's gate, not by the sweep — and the history row maps it
    to that run."""
    app, lint = component_argv(PROJECT), lint_argv(PROJECT)
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                  ("2", "Second")])
        r = KcExitLoop(slice_dir, [V["exec_done"], V["exec_done"], V["review_signoff"],
                                   *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        # P1's gate ran the test and the lint; P2's, on the same tree, ran
        # nothing, and is green as P1's was
        assert [argv for argv, _, _ in r.phase_gate_order] == [app, lint]
        p1_log = outputs_of(r) / "gate_r1.log"
        rows = gate_rows(slice_dir)
        assert [(h["phase"], h["outcome"], h.get("reused")) for h in rows] == [
            ("1", "green", None),
            ("2", "green", {" ".join(app): "P1 gate r1",
                            " ".join(lint): "P1 gate r1"})]
        assert load_state(slice_dir)["phases"]["2"]["gate_green_commit"] \
            == r.fake_git.head
        narration = (slice_dir / "log.txt").read_text()
        assert (f"[P2] `{' '.join(app)}` not run: GREEN in P1 gate r1, on the "
                f"same tree (its output: {p1_log})") in narration
        assert (f"[P2] `{' '.join(lint)}` not run: nothing ran in P1 gate r1, "
                "on the same tree") in narration
        # the sweep took them too, and ran the build alone
        assert [argv for argv, _, _ in r.kc_runs[2:]] == [
            ["kc", "project", "build", "--project", PROJECT]]


# -- a green of this run taken in place of a run (AIWF-142) ---------------------
#
# Slice 034's doc gate ran lint, build and test for 575 s over a diff of docs
# alone, minutes after the sweep had run them green; slice 033 re-ran the whole
# sweep for 6.6 minutes after two small edits at the tail. Every gate records
# what it ran green, with the content hash of the tree it ran on, and a later
# gate takes it: on the same tree, and a `test` across Markdown files, or Python
# comments and formatting, alone (AIWF-223).

def test_a_doc_gate_over_docs_alone_after_a_green_sweep_reruns_no_suite():
    lint, build, test = (f"kc project {verb} --project {PROJECT}"
                         for verb in ("lint", "build", "test"))
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = greens_repo(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo)
        sweep, _ = run_sweep(r, repo)
        assert sweep["outcome"] == "green"
        # the doc phase commits a page of docs
        (repo / "doc-plan.md").write_text("doc procedure, updated\n")
        sh(repo, "commit", "-qam", "docs")
        calls = doc_gate_runs(r)
        ds = {"gate_runs": 0}
        green, log_path = RunLoop._run_doc_gate(r, ds)
        # a docs build or a Markdown lint reads the page: those run; the
        # suites are the sweep's
        assert green and calls == [lint, build]
        row = r.state["history"][-1]
        assert (row["role"], row["outcome"]) == ("doc-gate", "green")
        assert row["reused"] == {test: "sweep r1"}
        said = (f"$ {test} → not run: GREEN in sweep r1, only Markdown, or "
                "Python comments and formatting, changed since (its output: ")
        assert said in log_path.read_text()
        assert (f" — {PROJECT} lint, {PROJECT} build → GREEN; not run, an "
                f"earlier green standing: {PROJECT} test (sweep r1)\n") \
            in (slice_dir / "log.txt").read_text()
        # the same tree once more, as the re-run of a red has it: nothing
        # runs
        calls.clear()
        green, _ = RunLoop._run_doc_gate(r, ds)
        assert green and calls == []
        assert r.state["history"][-1]["reused"] == {
            lint: "doc-gate r1", build: "doc-gate r1", test: "sweep r1"}
        # a Python comment leaves the parsed tree as it was: lint and build
        # read it, the suites are still the sweep's
        (repo / "app.py").write_text("# the app\nprint('app')\n")
        sh(repo, "commit", "-qam", "a comment")
        calls.clear()
        green, log_path = RunLoop._run_doc_gate(r, ds)
        assert green and calls == [lint, build]
        assert r.state["history"][-1]["reused"] == {test: "sweep r1"}
        assert said in log_path.read_text()
        # a change to code: everything runs
        (repo / "app.py").write_text("# the app\nprint('the app')\n")
        sh(repo, "commit", "-qam", "code")
        calls.clear()
        green, _ = RunLoop._run_doc_gate(r, ds)
        assert green and calls == [lint, build, test]
        assert "reused" not in r.state["history"][-1]


def test_a_sweep_takes_an_earlier_green_and_never_a_red():
    lint, build, test = (["kc", "project", verb, "--project", PROJECT]
                         for verb in ("lint", "build", "test"))
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = greens_repo(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "lint"): [1]})
        run_sweep(r, repo)
        # the same tree: the red lint runs again, the greens are taken
        r.sweep_argvs.clear()
        sweep, _ = run_sweep(r, repo)
        assert r.sweep_argvs == [lint]
        assert sweep["outcome"] == "green"
        assert sweep_row(sweep, PROJECT)["reused"] == "sweep r1"
        assert sweep_row(sweep, PROJECT)["log"] == str(
            slice_dir / "sweeps" / "r1" / f"repo_{PROJECT}_test.log")
        assert "reused" not in sweep_row(sweep, PROJECT, "lint")
        row = r.state["history"][-1]
        assert row["reused"] == {f"repo/{PROJECT} build": "sweep r1",
                                 f"repo/{PROJECT} test": "sweep r1"}
        assert row["summary"] == "3 command(s) (2 reused from an earlier run)"
        block = sweep_block_of(r, sweep)
        assert f"  - {PROJECT} test → GREEN (reused from sweep r1) — " in block
        # a commit edits the test plan alone: the suite is taken across it,
        # lint and build run
        (repo / "test-plan.md").write_text("test procedure, edited\n")
        sh(repo, "commit", "-qam", "test plan")
        r.sweep_argvs.clear()
        sweep, _ = run_sweep(r, repo)
        assert r.sweep_argvs == [lint, build]
        assert sweep_row(sweep, PROJECT)["reused"] == "sweep r1"
        # the app gains a function with a docstring: code, so the suite runs
        (repo / "app.py").write_text(
            'def main():\n    """Print the app."""\n    print("app")\n')
        sh(repo, "commit", "-qam", "a function")
        r.sweep_argvs.clear()
        run_sweep(r, repo)
        assert r.sweep_argvs == [lint, build, test]
        # a comment and a blank line after that green: the suite is taken
        # across them, lint and build run (AIWF-223)
        (repo / "app.py").write_text(
            '# the app\n\ndef main():\n    """Print the app."""\n\n'
            '    print("app")  # to stdout\n')
        sh(repo, "commit", "-qam", "a comment")
        r.sweep_argvs.clear()
        sweep, _ = run_sweep(r, repo)
        assert r.sweep_argvs == [lint, build]
        assert sweep_row(sweep, PROJECT)["reused"] == "sweep r4"
        # the docstring re-wrapped is a change: the suite runs
        (repo / "app.py").write_text(
            '# the app\n\ndef main():\n    """Print\n    the app."""\n\n'
            '    print("app")  # to stdout\n')
        sh(repo, "commit", "-qam", "a docstring")
        r.sweep_argvs.clear()
        run_sweep(r, repo)
        assert r.sweep_argvs == [lint, build, test]
        # a suite that leaves a file in the tree ran on a tree that is gone:
        # nothing of that run is taken later
        (repo / "app.py").write_text("print('app 2')\n")
        sh(repo, "commit", "-qam", "code")
        r.sweep_steps[(PROJECT, "test")] = [
            suite_writes(0, {repo / "leftover.txt": "x"})]
        r.sweep_argvs.clear()
        run_sweep(r, repo)
        assert r.sweep_argvs == [lint, build, test]
        r.sweep_argvs.clear()
        run_sweep(r, repo)
        assert r.sweep_argvs == [lint, build, test]


# -- only what changed is run again (AIWF-313) ----------------------------------
#
# PilotApp slices 075–094: the doc gate ran the bare verbs, so the backend's
# suite ran for 10 minutes behind a commit to the frontend, and the sweep after
# two re-wrapped docstrings ran every suite for 34.

def test_a_sweep_over_a_docstring_runs_the_suite_that_holds_it_alone():
    """The sweep after a commit of formatting: a docstring can be what a test
    of its own component reads, so that suite runs, and no other does. Lint
    and build read every file and run as before."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        edit(repo, "backend/api.py", API.replace(
            '"""Return x, doubled."""', '"""Return x,\n    doubled."""'))
        edit(repo, "docs/page.md", "page, edited\n")
        r.sweep_argvs.clear()
        sweep, _ = run_sweep(r, repo, split_components(repo))
        ran = [(argv[4], argv[2]) for argv in r.sweep_argvs]
        assert [c for c, verb in ran if verb == "test"] == ["backend"]
        assert len([c for c, verb in ran if verb != "test"]) == 8
        assert sweep["outcome"] == "green"
        assert sweep_row(sweep, "frontend")["reused"] == "sweep r1"
        assert ("[full test run] repo/frontend test → not run: GREEN in sweep r1, only "
                "Markdown, Python comments and formatting, and docstrings "
                "outside frontend, changed since") \
            in (r.slice_dir / "log.txt").read_text()
        # code in one component: every suite runs, since the sweep is what
        # shows what one component's change does to another
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        r.sweep_argvs.clear()
        run_sweep(r, repo, split_components(repo))
        assert [argv[4] for argv in r.sweep_argvs if argv[2] == "test"] == [
            "root", "frontend", "backend", "worker"]


def test_a_file_of_a_root_with_no_tests_has_every_suite_run_at_the_tail():
    """root took it, had nothing to run, and no other green fell: a fix in a
    file that both suites read went out tested by nobody (review of W4's
    fixes). What a suite cannot read, a page say, still costs none."""
    for declares in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp)
            [green] = [g for g in r.state["gate_greens"]
                       if (g["component"], g["verb"]) == ("root", "test")]
            green["outcome"] = "green" if declares else "nothing_ran"
            ds = {"gate_runs": 0}
            edit(repo, "docs/page.md", "page, edited\n")
            _, calls = tail_gate(r, ds)
            assert calls == ["root lint", "root build"]
            edit(repo, "lib.py", "LIMIT = 6\n")
            _, calls = tail_gate(r, ds)
            assert calls == ["root lint", "root build"] + [
                f"{c} test" for c in (("root",) if declares else (
                    "root", "frontend", "backend", "worker"))]


def test_a_tail_gate_runs_only_the_components_changed_since_their_green():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        ds = {"gate_runs": 0}
        # a doc page is root's, and no suite reads it; the wrap-up's fix is
        # the frontend's
        edit(repo, "docs/page.md", "page, edited\n")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        green, calls = tail_gate(r, ds)
        assert green and calls == ["root lint", "frontend lint", "root build",
                                   "frontend build", "frontend test"]
        row = r.state["history"][-1]
        assert row["reused"] == {
            f"kc project {verb} --project {c}": "sweep r1"
            for verb, c in (("lint", "backend"), ("lint", "worker"),
                            ("build", "backend"), ("build", "worker"),
                            ("test", "root"), ("test", "backend"),
                            ("test", "worker"))}
        log = (r.slice_dir / "doc_gate_r1.log").read_text()
        assert ("$ kc project test --project backend → not run: GREEN in sweep "
                "r1, nothing of backend changed since (its output: ") in log
        assert (" — root lint, frontend lint, root build, frontend build, "
                "frontend test → GREEN; not run, an earlier green standing: "
                "backend lint, worker lint, backend build, worker build, root "
                "test, backend test, worker test (sweep r1)\n") \
            in (r.slice_dir / "log.txt").read_text()
        # a later change is held against that gate's greens too: the
        # frontend's is this gate's now, and only the worker, nested in the
        # backend's directory, has a file that changed
        edit(repo, "backend/worker/job.py", "run = 2\n")
        green, calls = tail_gate(r, ds)
        assert green and calls == verbs("worker")
        assert r.state["history"][-1]["reused"][
            "kc project test --project frontend"] == "doc-gate r1"
        # the same tree again: nothing
        assert tail_gate(r, ds) == (True, [])


def test_a_tail_gate_re_run_after_a_red_runs_what_was_not_green():
    """Fail-fast, and each command a record of its own: the wrap-up stage's
    second run on the same tree (AIWF-143) is of the red and of what the
    first never reached."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        ds = {"gate_runs": 0}
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        green, calls = tail_gate(r, ds, red={"frontend test"})
        assert not green and calls == [
            "frontend lint", "backend lint", "frontend build", "backend build",
            "frontend test"]
        green, calls = tail_gate(r, ds)
        assert green and calls == ["frontend test", "backend test"]
        # the commits taken back: the tree is the sweep's, and nothing runs
        sh(repo, "revert", "--no-edit", "HEAD", "HEAD~1")
        assert tail_gate(r, ds) == (True, [])


def test_a_tail_gate_stopped_by_a_timeout_keeps_what_went_green():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        ds = {"gate_runs": 0}
        edit(repo, "frontend/App.tsx", "app, fixed\n")

        def late(argv, log_file):
            if argv[2] == "test":
                raise subprocess.TimeoutExpired(argv, driver_config.GATE_TIMEOUT)
            return 0

        r._doc_gate_exec = late
        with patched(kc_environment, load_project_dirs=split_components):
            green, _, timed_out = RunLoop._wrap_up_doc_gate(
                types.SimpleNamespace(
                    _run_doc_gate=lambda *a, **kw: RunLoop._run_doc_gate(
                        r, *a, **kw),
                    log=r.log, slice_dir=r.slice_dir), ds)
        assert (green, timed_out) == (False, True)
        assert tail_gate(r, ds) == (True, ["frontend test"])


def test_a_tail_gate_runs_in_full_what_it_cannot_attribute():
    # no sweep before it
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        r.state.pop("gate_sweep")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        assert tail_gate(r, {"gate_runs": 0}) == (True, EVERY)
    # the manifest, which holds every component's commands
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        edit(repo, ".kubecoder/project.yaml", "projects: {a: {}}\n")
        assert tail_gate(r, {"gate_runs": 0}) == (True, EVERY)
    # a file no component takes: kc lists no root
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)

        def rootless(cwd):
            return {c: d for c, d in split_components(cwd).items()
                    if c != "root"}

        edit(repo, "Makefile", "all:\n")
        rest = verbs("frontend", "backend", "worker")
        assert tail_gate(r, {"gate_runs": 0}, rootless) == (True, rest)
        # and a component whose directory is outside the repo
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))

        def outside(cwd):
            return {**rootless(cwd), "frontend": Path(tmp) / "elsewhere"}

        assert tail_gate(r, {"gate_runs": 1}, outside) == (
            True, verbs("frontend", "backend"))
    # a tree git no longer has
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        for g in r.state["gate_greens"]:
            g["tree"] = "0" * 40
        r.state["gate_sweep"]["trees"] = {str(repo.resolve()): "0" * 40}
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        assert tail_gate(r, {"gate_runs": 0}) == (True, EVERY)


def apps_repo(tmp, components=apps_components):
    """A repo of several apps under real git, swept once green over all of
    them."""
    return tail_repo(tmp, components=components, files={
        "Jenkinsfile": "node {}\n", "libs/pilot-ui/index.ts": "ui\n",
        "apps/core/backend/api.py": API, "apps/core/libs/chat.py": API,
        "apps/projects/backend/api.py": API, "apps/core/docs/page.md": "page\n"})


def test_the_root_apps_changes_run_the_root_apps_components_at_the_tail():
    """What is no one component's, the manifest that holds every command among
    it, is every one's of the root app and of no other."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = apps_repo(tmp)
        ds = {"gate_runs": 0}
        edit(repo, ".kubecoder/project.yaml", "projects: {a: {}}\n")
        assert tail_gate(r, ds, apps_components) == (
            True, verbs("root", "pilot-ui"))
        # beside a change of an app's own
        edit(repo, ".kubecoder/project.yaml", "projects: {b: {}}\n")
        edit(repo, "apps/projects/backend/api.py", API.replace("x * 2", "x + x"))
        assert tail_gate(r, ds, apps_components) == (
            True, verbs("root", "pilot-ui", "projects:backend"))
        # a file of root's own is root's
        edit(repo, "Jenkinsfile", "node { sh 'x' }\n")
        assert tail_gate(r, ds, apps_components) == (True, verbs("root"))
        # and a library that is a component of its own is that component's
        edit(repo, "libs/pilot-ui/index.ts", "ui, edited\n")
        assert tail_gate(r, ds, apps_components) == (True, verbs("pilot-ui"))
    # a file no component takes: kc lists no root
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def rootless(cwd):
            return {c: d for c, d in apps_components(cwd).items()
                    if c != "root"}

        r, repo = apps_repo(tmp, rootless)
        edit(repo, "Makefile", "all:\n")
        assert tail_gate(r, {"gate_runs": 0}, rootless) == (
            True, verbs("pilot-ui"))


def test_a_file_of_an_app_outside_its_components_runs_the_app_at_the_tail():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = apps_repo(tmp)
        ds = {"gate_runs": 0}
        edit(repo, "apps/core/libs/chat.py", API.replace("x * 2", "x + x"))
        assert tail_gate(r, ds, apps_components) == (
            True, verbs("core:backend", "core:frontend"))
        # a page of the docs' component in that folder is the component's
        edit(repo, "apps/core/docs/page.md", "page, edited\n")
        assert tail_gate(r, ds, apps_components) == (
            True, ["docs:core lint", "docs:core build"])


def test_a_root_with_no_tests_has_the_root_apps_others_tested_at_the_tail():
    for declares in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = apps_repo(tmp)
            [green] = [g for g in r.state["gate_greens"]
                       if (g["component"], g["verb"]) == ("root", "test")]
            green["outcome"] = "green" if declares else "nothing_ran"
            edit(repo, "lib.py", "LIMIT = 6\n")
            _, calls = tail_gate(r, {"gate_runs": 0}, apps_components)
            assert calls == ["root lint", "root build", "root test"] + (
                [] if declares else ["pilot-ui test"])


def test_a_repo_of_one_component_is_gated_whole_on_any_change():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = greens_repo(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo)
        run_sweep(r, repo)
        edit(repo, "app.py", "print('the app')\n")
        one = {PROJECT: repo}
        assert tail_gate(r, {"gate_runs": 0}, lambda cwd: dict(one)) == (
            True, verbs(PROJECT))


def test_a_green_older_than_the_last_sweep_counts_only_as_that_sweep_took_it():
    """A component's own green says nothing of what another's change does to
    it: the sweep does. A suite the last sweep left red is run again at the
    tail whatever its phase's gate said before, though none of its files
    changed since."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        # sweep r1 green; the backend's code changes; sweep r2 leaves the
        # frontend's suite red, a flake the driver noted
        r, repo = tail_repo(tmp)
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        r.sweep_steps[("frontend", "test")] = [1, 0]
        sweep, _ = run_sweep(r, repo, split_components(repo))
        assert sweep["outcome"] == "red"
        edit(repo, "docs/page.md", "page, edited\n")
        ds = {"gate_runs": 0}
        green, calls = tail_gate(r, ds)
        assert green and calls == ["root lint", "root build", "frontend test"]
        # that gate's green is the frontend's from here on
        edit(repo, "backend/api.py", API.replace("x * 2", "2 * x"))
        green, calls = tail_gate(r, ds)
        assert green and calls == verbs("backend")

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        # sweep r2 takes the suites across a change of Markdown, so its green
        # is sweep r1's: still the last sweep's word on them
        r, repo = tail_repo(tmp)
        edit(repo, "docs/page.md", "page, edited\n")
        run_sweep(r, repo, split_components(repo))
        assert {g["run"] for g in r.state["gate_greens"]
                if g["verb"] == "test"} == {"sweep r1"}
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        green, calls = tail_gate(r, {"gate_runs": 0})
        assert green and calls == verbs("frontend")
        assert r.state["history"][-1]["reused"][
            "kc project test --project backend"] == "sweep r1"


def test_a_tail_gate_reads_the_paths_a_component_names():
    """`[[component_paths]]`, as at a phase gate: a component at the repo
    root takes the files its paths match, and no other of the root's."""
    config = rc() + ('\n[[component_paths]]\ncomponent = "manual"\n'
                     'paths = ["docs/**"]\n')

    def listed(cwd):
        return {**split_components(cwd), "manual": Path(cwd)}

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp, config=config)
        r.git = types.MethodType(RunLoop.git, r)
        run_sweep(r, repo, listed(repo))
        edit(repo, "notes.txt", "a note\n")
        ds = {"gate_runs": 0}
        assert tail_gate(r, ds, listed) == (True, verbs("root"))
        # a name that git quotes for a terminal is matched as it is
        for page in ("docs/page.md", "docs/café/page.md"):
            edit(repo, page, "page, edited\n")
            assert tail_gate(r, ds, listed) == (
                True, ["root lint", "manual lint", "root build",
                       "manual build"]), page


def test_a_sibling_gate_runs_only_the_components_the_wrap_up_changed():
    """Its lint, its build and its test, as the primary's gate runs them."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = tail_repo(tmp)
        r.git = types.MethodType(RunLoop.git, r)
        ran = []
        r._wrap_up_gate_exec = lambda argv, cwd, log_file, env=None: (
            ran.append(f"{argv[4]} {argv[2]}") or 0)
        # `repo` stands for a sibling: the primary is elsewhere
        r.repo_root = Path(tmp) / "primary"
        sh(repo, "checkout", "-q", "-b", WRAP)
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        edit(repo, "docs/page.md", "page, edited\n")
        sh(repo, "checkout", "-q", "main")
        with patched(kc_environment, load_project_dirs=split_components):
            green, where = r._wrap_up_sibling_gate(repo, WRAP, "main")
            # the page is the root's, whose suite reads no Markdown
            assert green and ran == [
                "root lint", "backend lint", "root build", "backend build",
                "backend test"]
            row = r.state["history"][-1]
            assert (row["role"], row["outcome"], row["repo"]) == (
                "wrap-up-gate", "green", str(repo))
            assert row["reused"] == {
                f"kc project {name[1]} --project {name[0]}": "sweep r1"
                for name in map(str.split, EVERY)
                if " ".join(name) not in ran}
            assert ("$ kc project test --project frontend → not run: GREEN in "
                    "sweep r1, nothing of frontend changed since") \
                in Path(where).read_text()
            # its green stands for the next gate on the same tree
            ran.clear()
            assert r._wrap_up_sibling_gate(repo, WRAP, "main")[0]
            assert ran == []
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"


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
