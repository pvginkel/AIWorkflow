"""Tests for run_doc_gate.py: the gate after the full test run, in the primary repo and in another
one, and a red of it that is the environment's.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_doc_gate.py` or via pytest.
"""

import json
import sys
import tempfile
import types
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
import plan_rulings  # noqa: E402
from testkit_doc_gate import lost_on_test  # noqa: E402
from testkit_driver import PROJECT, Bailout, RunLoop, patched  # noqa: E402
from testkit_environment import describing, kc_time, oom_entry  # noqa: E402
from testkit_gate import CEXEC_MISSING, split_components  # noqa: E402
from testkit_git import edit, plain_git, sh  # noqa: E402
from testkit_slice import DOC_SELECTING_RC, make_slice, rc, records_in  # noqa: E402
from testkit_sweep import API, EVERY, counted, kc_pytest_out, tail_repo  # noqa: E402
from testkit_wrap_up import WRAP  # noqa: E402

# -- the gate after the full test run -----------------------------------------

def test_doc_gate_sweeps_lint_build_test_fail_fast():
    """A gate after the full test run carries the same three verbs, per
    component as that runs them (AIWF-313), and fail-fast: it exists to go
    green or hand one red log to the fixer, not to report."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []

        def fake_exec(argv, log_file):
            calls.append(argv[2])
            log_file.write(f"{argv[2]} ran\n")
            return 1 if argv[2] == "build" else 0

        loop._doc_gate_exec = fake_exec
        ds = {"gate_runs": 0}
        green, log_path = loop._run_doc_gate(ds)
        assert not green
        assert calls == ["lint", "build"], "fail-fast: test never ran"
        text = log_path.read_text()
        assert f"$ kc project lint --project {PROJECT}" in text
        assert f"$ kc project build --project {PROJECT}" in text
        assert "$ kc project test" not in text

        calls.clear()
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            argv[2]) or 0
        green, _ = loop._run_doc_gate(ds)
        assert green and calls == ["lint", "build", "test"]


def test_doc_gate_goes_on_past_a_verb_that_ran_nothing():
    """A repo whose components define no lint statement is not red — a nudge
    would hand the writer a failure it cannot fix."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []
        rcs = {"lint": 3}
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            argv[2]) or rcs.get(argv[2], 0)
        ds = {"gate_runs": 0}
        passed, log_path = loop._run_doc_gate(ds)
        assert passed and calls == ["lint", "build", "test"]
        assert f"nothing ran: {PROJECT} defines no lint statement" \
            in log_path.read_text()
        assert loop.state["history"][-1]["outcome"] == "green"
        rcs.update(build=3, test=3)
        passed, _ = loop._run_doc_gate(ds)
        assert passed
        assert loop.state["history"][-1]["outcome"] == "nothing_ran"
        rcs.update(test=1)
        passed, _ = loop._run_doc_gate(ds)
        assert not passed
        assert loop.state["history"][-1]["outcome"] == "red"


# -- the gate after the full test run, in another repo ------------------------

def test_a_gate_ruling_in_a_sibling_waives_its_tests_and_no_lint_or_build():
    """On one component, that one's; on the repo, every one's. Until then
    either kept the whole of the wrap-up's gate there from running."""
    for ruled, waived in (("backend", ["backend"]),
                          ("whole", ["root", "frontend", "backend",
                                     "worker"])):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp)
            r.git = types.MethodType(RunLoop.git, r)
            ran = []
            r._wrap_up_gate_exec = lambda argv, cwd, log_file, env=None, \
                ran=ran: (ran.append(f"{argv[4]} {argv[2]}") or 0)
            r.repo_root = Path(tmp) / "primary"
            sh(repo, "checkout", "-q", "-b", WRAP)
            for rel in ("frontend/App.tsx", "backend/api.py",
                        "backend/worker/job.py", "setup.cfg"):
                edit(repo, rel, "changed = 1\n")
            sh(repo, "checkout", "-q", "main")
            ruling = plan_rulings.parse_rulings(
                "## Driver rulings\n\n- gate "
                f"{ruled} — none — CI has it\n")[0][0]
            target = gate_commands.ResolvedTarget(
                ruled, "sibling" if ruled == "whole" else "project", repo,
                None, repo)
            r._current_rulings = lambda ruling=ruling, target=target: [
                (ruling, target)]
            with patched(kc_environment, load_project_dirs=split_components):
                assert r._wrap_up_sibling_gate(repo, WRAP, "main")[0]
            assert ran == [name for name in EVERY
                           if name not in [f"{c} test" for c in waived]]


def test_the_gate_of_another_repo_is_that_repos_own():
    """Delivery gates each repo of the run by the one gate: its commands run
    there, over what changed there since its greens, its tests select where
    its own `.aiworkflowrc` says so, and its greens stand there."""
    for config, selects in ((DOC_SELECTING_RC, True), (rc(), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp, config=config)
            r.git = types.MethodType(RunLoop.git, r)
            r.repo_root = Path(tmp) / "primary"     # `repo` is a sibling
            r.repo_root.mkdir()
            edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
            ran = []

            def execs(argv, log_file, env=None, root=None, ran=ran):
                ran.append((f"{argv[4]} {argv[2]}", root, dict(env or {})))
                return 0
            r._doc_gate_exec = execs
            ds = {"gate_runs": 4}
            with patched(kc_environment, load_project_dirs=split_components):
                def gate(r=r, ds=ds, repo=repo):
                    return RunLoop._run_doc_gate(
                        r, ds, "delivery_gate", "delivery-gate", "[delivery]",
                        at={}, root=repo)
                green, log = gate()
                assert green and log.name == "delivery_gate_r5.log"
                assert [name for name, *_ in ran] == [
                    "backend lint", "backend build", "backend test"]
                assert {root for _, root, _ in ran} == {repo}
                given = ran[-1][2]
                assert failed_tests.FAILED_TESTS_ENV in given
                assert (failed_tests.CHANGED_FILES_ENV in given) is selects
                if selects:
                    assert Path(given[failed_tests.CHANGED_FILES_ENV]).read_text() \
                        == "backend/api.py\n"
                row = r.state["history"][-1]
                assert (row["role"], row["round"], row["repo"]) == (
                    "delivery-gate", 5, str(repo))
                ran.clear()
                assert gate()[0] and ran == [], "green on this very tree"


# -- a gate that meets a missing tool or service ------------------------------

def test_a_doc_gate_command_that_meets_a_missing_tool_is_unrunnable():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []

        def fake_exec(argv, log_file):
            calls.append(argv[2])
            if argv[2] == "lint":
                log_file.write(CEXEC_MISSING)
                return 1
            # a later red that is not the tool's is still red
            log_file.write("ordinary failure\n")
            return 1 if argv[2] == "test" else 0

        loop._doc_gate_exec = fake_exec
        passed, log_path = loop._run_doc_gate({"gate_runs": 0})
        assert calls == ["lint", "build", "test"], "lint was not fail-fast"
        assert not passed
        text = log_path.read_text()
        assert "→ UNRUNNABLE: cexec tool `aac-tools`" in text
        calls.clear()

        def only_the_tool(argv, log_file):
            calls.append(argv[2])
            if argv[2] != "lint":
                return 0
            log_file.write(CEXEC_MISSING)
            return 1

        loop._doc_gate_exec = only_the_tool
        passed, _ = loop._run_doc_gate({"gate_runs": 1})
        assert passed and calls == ["lint", "build", "test"]
        assert loop.state["history"][-1]["outcome"] == "green"


# -- a container lost under it (AIWF-259) -------------------------------------

def test_a_doc_gate_red_whose_container_was_killed_bails_for_the_operator():
    for kill in ("tool", "service"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            loop = RunLoop(slice_dir, resume=False)
            loop.repo_root = repo
            loop.state = {"history": []}
            services = []
            if kill == "tool":
                loop._doc_gate_exec = lost_on_test
            else:
                def kills(argv, log_file, _s=services):
                    if argv[2] != "test":
                        return 0
                    _s.append(oom_entry(kc_time(datetime.now(UTC))))
                    return 1
                loop._doc_gate_exec = kills
            with describing(lambda _s=services: _s):
                try:
                    loop._run_doc_gate({"gate_runs": 0})
                except Bailout as e:
                    bail = e
                else:
                    raise AssertionError("a killed doc gate must bail")
            assert (bail.reason, bail.phase, bail.question) \
                == ("service_oom_killed", None, True)
            log_path = slice_dir / "doc_gate_r1.log"
            cmd = f"kc project test --project {PROJECT}"
            assert f"during `{cmd}` (output in {log_path})" in bail.details
            said = ("modern-app tool container lost mid-run" if kill == "tool"
                    else "postgres OOMKilled at 1Gi")
            assert (f"] {said} while `{cmd}` ran — the environment's, not the "
                    "commits': the run stops for the operator") \
                in (slice_dir / "log.txt").read_text()
            assert f"→ RED: {said} — " in log_path.read_text()
    # an accept ruling over the red: accepted, and kc is never asked
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        accept = types.SimpleNamespace(why="the operator's")
        loop._covering = lambda rulings, root, component: (
            accept if rulings else None)
        loop._report_ruling = lambda ruling, where: None
        loop._doc_gate_exec = lost_on_test
        asked = []
        with open(slice_dir / "g.log", "w") as log_file, \
                describing([], asked):
            assert loop._doc_gate_cmd(
                ["kc", "project", "test", "--project", PROJECT], "test",
                PROJECT, [(types.SimpleNamespace(kind="accept", verb="test"),
                           None)], log_file, slice_dir / "g.log") == "accepted"
        assert asked == []


# -- the tests it counted (D7) ------------------------------------------------

def test_a_doc_gate_keeps_the_tests_each_component_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}

        def fake_exec(argv, log_file):
            if argv[2] == "test":
                log_file.write(kc_pytest_out("backend", 12)
                               + kc_pytest_out("frontend", 5))
            else:
                log_file.write("==== 3 passed in 0.1s ====\n")
            return 0

        loop._doc_gate_exec = fake_exec
        green, log_path = loop._run_doc_gate({"gate_runs": 0})
        assert green
        row = loop.state["history"][-1]
        assert row["outcome"] == "green"
        assert row["test_counts"] == [counted(repo, "backend", 12),
                                      counted(repo, "frontend", 5)]
        kept = json.loads((rec.of(slice_dir) / "gates" / "doc-gate_1.json")
                          .read_text())
        assert kept == {**row, "log": str(log_path)}
        # a test that counted nothing: no field
        loop._doc_gate_exec = lambda argv, log_file: 0
        assert loop._run_doc_gate({"gate_runs": 0})[0]
        assert "test_counts" not in loop.state["history"][-1]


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
