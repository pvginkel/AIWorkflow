"""Tests for run_doc_gate.py: that gate's tests over a selection, by what changed since a suite's
last full green.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_doc_gate_selection.py` or via pytest.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
from testkit_doc_gate import (  # noqa: E402
    BACK,
    FRONT,
    doc_gate,
    doc_measured,
    gate_record,
    in_the_split,
    log_of,
    selecting_tail,
    suite_greens,
)
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_fixes import (  # noqa: E402
    FIXES_DONE,
    FixesLoop,
    fix_in,
    fixes_to_exit,
    fixes_world,
    ruled_fix,
)
from testkit_gate import (  # noqa: E402
    APP_TEST,  # noqa: E402
    outputs_of,
    split_components,
)
from testkit_git import (  # noqa: E402
    commit_file,  # noqa: E402
    edit,
    plain_git,
    sh,
)
from testkit_measured import (  # noqa: E402
    SELECTING_RC,
    SelectingLoop,
    names_tests,
    one_suite,
    selecting_run,
)
from testkit_script import RED_TAIL  # noqa: E402
from testkit_slice import (  # noqa: E402
    DOC_SELECTING_RC,
    T_SORT,
    load_state,
    make_slice,
    rc,
    ruled_plan,
)
from testkit_step_lists import still_clock  # noqa: E402
from testkit_sweep import API, EVERY, run_sweep, verbs  # noqa: E402
from testkit_wrap_up import WRAP  # noqa: E402

# -- a gate after the full test run that runs a selection (AIWF-345) ------------
#
# What the run writes after its full test run has a gate of its own
# (`_run_doc_gate`), whose suites are its slowest part. A project that turns
# `[doc_gate] selection` on has each `kc project test` such a gate runs given
# the paths changed since that suite last went green whole, and its own test
# command selects; the project's CI is the next full run. A red over a selection
# is measured before its fix round, as a phase gate's is.

BOTH_SELECTING_RC = SELECTING_RC + "\n[doc_gate]\nselection = true\n"


def test_a_doc_gate_that_selects_nothing_is_as_it_was():
    """The switch unstated, stated false, and the phase gate's alone: the
    seam is given the command and its log, nothing of a selection is written,
    kept or said, a red is not measured, and the green after it is one of the
    suite."""
    off = rc() + "\n[doc_gate]\nselection = false\n"
    logs = []
    for config in (rc(), off, SELECTING_RC):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config, suites={
                ("frontend", "gate"): [(1, [T_SORT]), (0, [])]})
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_measured(r, ds) == (False, None)
            assert doc_gate(r, ds) == (True, ["frontend test"])
            assert r.doc_runs == [("frontend lint", ()), ("frontend build", ()),
                                  ("frontend test", ()), ("frontend test", ())]
            assert r.base_runs == [] == r.base_setups
            assert ds == {"gate_runs": 2}
            assert ("frontend", "doc-gate r2") in suite_greens(r)
            assert not any("selection" in h for h in r.state["history"])
            assert not [p.name for p in r.slice_dir.glob("doc_*")
                        if p.name not in ("doc_gate_r1.log",
                                          "doc_gate_r2.log")]
            log = log_of(r)
            assert ("[doc-phase] gate #1 running (kc project lint + build + "
                    "test, over what changed since each component's last "
                    "green)\n") in log
            assert (" — frontend lint, frontend build → GREEN; frontend test "
                    "→ RED; not run, an earlier green standing: root lint, "
                    "backend lint, worker lint, root build, backend build, "
                    "worker build, root test (sweep r1)\n") in log
            assert "a selection" not in log and "measured" not in log
            logs.append(re.sub(r"\d+s|\S*/tmp\S*|\[?\d\d:\d\d:\d\d\]?", "",
                               log))
    assert len(set(logs)) == 1, "the three log the same lines"


def test_a_doc_gate_gives_its_tests_the_paths_changed_since_the_sweep():
    """Every path of the repo that differs from the tree the sweep went green
    on, whoever's it is: an edit, a deletion, both ends of a rename, a page.
    A suite none of whose files changed takes the sweep's green."""
    for config in (DOC_SELECTING_RC, BOTH_SELECTING_RC):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config,
                                     files={"frontend/old.ts": "old\n"})
            swept = sh(repo, "rev-parse", "HEAD^{tree}")
            (repo / "frontend/old.ts").unlink()
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            (repo / "backend/api.py").rename(repo / "backend/caf\u00e9 api.py")
            edit(repo, "docs/page.md", "page, edited\n")
            ds = gate_record(r)
            green, calls = doc_gate(r, ds)
            assert green and calls == verbs("root", "frontend", "backend")[:6] \
                + ["frontend test", "backend test"]
            paths = ["backend/api.py", "backend/caf\u00e9 api.py",
                     "docs/page.md", "frontend/App.tsx", "frontend/old.ts"]
            assert r.selections == [(c, "gate", (paths, []))
                                    for c in ("frontend", "backend")]
            # beside the gate's log, by its component; no writer named a test
            out = r.slice_dir / "doc_gate_r1"
            envs = {c: {"DEV_FAILED_TESTS": f"{out}_{c}_failed-tests.txt",
                        "DEV_CHANGED_FILES": f"{out}_{c}_changed-files.txt",
                        "DEV_NAMED_TESTS": f"{out}_named-tests.txt"}
                    for c in ("frontend", "backend")}
            assert [given for _, given in r.doc_runs] == [()] * 6 + [
                (envs["frontend"],), (envs["backend"],)]
            named = Path(f"{out}_named-tests.txt")
            assert named.is_file() and named.read_text() == ""
            by = {cmd: {"changed": envs[c]["DEV_CHANGED_FILES"],
                        "named": str(named), "paths": 5, "since": "sweep r1",
                        "tree": swept}
                  for cmd, c in ((FRONT, "frontend"), (BACK, "backend"))}
            row = r.state["history"][-1]
            assert row["selection"] == {"repo": str(repo.resolve()),
                                        "cmds": [FRONT, BACK], "by": by}
            assert row["reused"]["kc project test --project worker"] \
                == "sweep r1"
            assert load_state(r.slice_dir)["wrap_up"]["gate_selection"] == by
            log = log_of(r)
            assert ("over what changed since each component's last green, its "
                    "tests a selection)\n") in log
            assert (" — root lint, frontend lint, backend lint, root build, "
                    "frontend build, backend build, frontend test (a "
                    "selection, by 5 path(s) changed since sweep r1), backend "
                    "test (a selection, by 5 path(s) changed since sweep r1) "
                    "→ GREEN; not run, an earlier green standing: worker lint, "
                    "worker build, root test, worker test (sweep r1)\n") in log
            assert (f"$ {FRONT}\n→ a selection, by "
                    f"{envs['frontend']['DEV_CHANGED_FILES']} and {named}\n") \
                in Path(f"{out}.log").read_text()


def test_a_selected_green_stands_for_the_same_tree_alone():
    """It is no green of the suite: the gate's own next run on that very tree
    takes it, a further commit has the suite run over everything since the
    sweep, and a sweep runs it whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        tree = sh(repo, "rev-parse", "HEAD^{tree}")
        ds = gate_record(r)
        assert doc_gate(r, ds) == (True, verbs("frontend"))
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert ("frontend", "lint", "doc-gate r1") in [
            (g["component"], g["verb"], g["run"])
            for g in r.state["gate_greens"]]
        assert ds["selected_greens"] == {FRONT: {
            "tree": tree, "outcome": "green", "run": "doc-gate r1",
            "log": str(r.slice_dir / "doc_gate_r1.log")}}

        assert doc_gate(r, ds) == (True, [])
        row = r.state["history"][-1]
        assert row["reused"][FRONT] == "doc-gate r1"
        assert row["outcome"] == "green" and "selection" not in row
        assert log_of(r).splitlines()[-1].endswith(
            "frontend lint, frontend build (doc-gate r1); "
            "frontend test (doc-gate r1, a selection)")
        assert (f"$ {FRONT} → not run: GREEN in doc-gate r1, over a selection, "
                "on the same tree (its output: ") \
            in (r.slice_dir / "doc_gate_r2.log").read_text()

        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        r.selections.clear()
        green, calls = doc_gate(r, ds)
        assert green and calls == ["backend lint", "backend build",
                                   "frontend test", "backend test"]
        paths = ["backend/api.py", "frontend/App.tsx"]
        assert r.selections == [(c, "gate", (paths, []))
                                for c in ("frontend", "backend")]
        assert r.state["history"][-1]["selection"]["by"][FRONT]["since"] \
            == "sweep r1"

        r.selections.clear()
        sweep, _ = run_sweep(r, repo, split_components(repo),
                             sh(repo, "rev-parse", "HEAD"))
        assert sweep["outcome"] == "green"
        assert r.selections == [(c, "sweep", None) for c in (
            "root", "frontend", "backend", "worker")]
        assert doc_gate(r, ds) == (True, [])
        assert r.state["history"][-1]["reused"][FRONT] == "sweep r2"
        assert "frontend test (doc-gate" not in log_of(r).splitlines()[-1]


def test_a_suite_with_no_full_green_since_the_sweep_runs_whole():
    """The sweep left it red, or it ran nothing there: whole, with its list
    of failing tests alone, saying why; and that green, one of the suite, is
    what its next selection is taken from, while a suite the sweep had green
    is held against the sweep still."""
    why = "no full green of it since the full test run"
    for swept in ({("frontend", "sweep"): [(1, None)],
                   ("frontend", "sweep again"): [(1, None)]},
                  {("frontend", "sweep"): [(3, None)]}):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=swept)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_gate(r, ds) == (True, verbs("frontend"))
            assert r.selections == [("frontend", "gate", None)]
            out = r.slice_dir / "doc_gate_r1"
            assert r.doc_runs[-1] == ("frontend test", ({
                "DEV_FAILED_TESTS": f"{out}_frontend_failed-tests.txt"},))
            assert f", frontend test (whole: {why}) → GREEN" in log_of(r)
            assert (f"$ {FRONT}\n→ the whole suite: {why}\n") \
                in Path(f"{out}.log").read_text()
            assert "selection" not in r.state["history"][-1]
            assert ds["selected_greens"] == {} == ds["gate_selection"]
            assert ("frontend", "doc-gate r1") in suite_greens(r)

            edit(repo, "frontend/Page.tsx", "page\n")
            edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
            r.selections.clear()
            assert doc_gate(r, ds)[0]
            assert r.selections == [
                ("frontend", "gate", (["backend/api.py", "frontend/Page.tsx"],
                                      [])),
                ("backend", "gate", (["backend/api.py", "frontend/App.tsx",
                                      "frontend/Page.tsx"], []))]
            assert ("frontend test (a selection, by 2 path(s) changed since "
                    "doc-gate r1), backend test (a selection, by 3 path(s) "
                    "changed since sweep r1) → GREEN") in log_of(r)


def test_a_repo_no_sweep_took_in_runs_every_suite_whole():
    """And goes on doing so: no gate's own green says what another
    component's change did to a suite (`_since_sweep`)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        r.state.pop("gate_sweep")
        ds = gate_record(r)
        for n, text in ((1, "app, fixed\n"), (2, "app, fixed again\n")):
            edit(repo, "frontend/App.tsx", text)
            r.selections.clear()
            assert doc_gate(r, ds) == (True, EVERY)
            assert r.selections == [(c, "gate", None) for c in (
                "root", "frontend", "backend", "worker")]
            assert ("frontend", f"doc-gate r{n}") in suite_greens(r)
            assert ds["selected_greens"] == {}


def test_what_a_selection_cannot_be_read_of_runs_the_suite_whole():
    """A tree git cannot hash or no longer has, and a red run's paths that are
    gone. A name that is no UTF-8 is listed as git has it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        log_path = r.slice_dir / "x.log"
        odd = b"frontend/\xff.ts"
        edit(repo, os.fsdecode(odd), "odd\n")
        tree = sh(repo, "rev-parse", "HEAD^{tree}")
        assert r._doc_selection("frontend", None, log_path) == (
            None, "git could not read the tree")
        selection, why = r._doc_selection("frontend", tree, log_path)
        assert why == "" and selection["paths"] == 1
        assert Path(selection["changed"]).read_bytes() == odd + b"\n"
        # joined to a red run's, each path once
        red = {"changed": str(Path(tmp) / "red.txt")}
        Path(red["changed"]).write_bytes(odd + b"\nbackend/api.py\n")
        joined, _ = r._doc_selection("frontend", tree, log_path, red)
        assert joined["paths"] == 2
        assert Path(joined["changed"]).read_bytes() \
            == b"backend/api.py\n" + odd + b"\n"
        Path(red["changed"]).unlink()
        selection, why = r._doc_selection("frontend", tree, log_path, red)
        assert selection is None
        assert why.startswith("the red run's paths could not be read: ")
        # through the gate: a green on a tree git no longer has
        for g in r.state["gate_greens"]:
            g["tree"] = "0" * 40
        r.state["gate_sweep"]["trees"] = {str(repo.resolve()): "0" * 40}
        assert doc_gate(r, gate_record(r)) == (True, EVERY)
        assert ("frontend test (whole: git could not compare it with sweep "
                "r1's: `git diff-tree ") in log_of(r)
        assert ("frontend", "doc-gate r1") in suite_greens(r)


def test_the_doc_gates_switch_is_its_own_and_the_phase_gates_apart():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ".aiworkflowrc"
        for text, phase, doc in (
                (rc(), False, False), (SELECTING_RC, True, False),
                (DOC_SELECTING_RC, False, True),
                (BOTH_SELECTING_RC, True, True), (None, False, False),
                (DOC_SELECTING_RC + "what = 1\n", False, False)):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            assert RunLoop._gate_selects(Path(tmp)) is phase, text
            assert RunLoop._doc_gate_selects(Path(tmp)) is doc, text
    # the phase gate and the full test run of a repo whose gates after that
    # alone select: a writer's named tests go nowhere, and a red of the full
    # test run is no selection's
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [names_tests(T_SORT), *RED_TAIL], config=DOC_SELECTING_RC,
            suites={(PROJECT, "sweep"): [(1, None)]}, tree=None)
        assert code == 0 and not r.script
        assert [s[1:] for s in r.selections] == [
            ("gate", None), ("sweep", None), ("sweep again", None)]
        state = load_state(slice_dir)
        assert "selection_reds" not in state
        assert "gate_selection" not in state["phases"]["1"]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert gate_commands.SELECTION_HINT not in writer


def test_the_phase_gates_switch_never_has_the_doc_gate_or_the_wrap_ups_select():
    """In a repo whose phase gates select, on a phase's own green: every verb
    runs, the test with no variable of a selection. On the fixes pass's
    commits it has none of the driver's; on the wrap-up's it lists its reds,
    which say whose they are. The gates after the full test run have a switch
    of their own (AIWF-345)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        r.state = {"history": [], "phases": {}, "bases": {str(repo): "main"}}
        ps = r._phase_state("1")
        ps["named_tests"] = [T_SORT]
        outputs = outputs_of(r)
        outputs.mkdir(parents=True)
        r.project_dirs = {PROJECT: repo}
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                PROJECT: Path(cwd)}):
            assert r._run_gate("1", ps, outputs, r._resolve_target(PROJECT),
                               "base123")[0]
            assert [s[2] for s in r.selections] == [([], [T_SORT])]
            for n, at in enumerate((None, {})):
                r.state["gate_greens"].clear()
                assert RunLoop._run_doc_gate(r, {"gate_runs": n}, at=at)[0]
        listed = slice_dir / f"doc_gate_r2_{PROJECT}_failed-tests.txt"
        assert [env for argv, env in r.kc_envs if argv[2] == "test"][1:] \
            == [None, {"DEV_FAILED_TESTS": str(listed)}]


def test_no_gate_but_the_primary_repos_doc_gate_selects():
    """The wrap-up's gate in another repo, with the switch on in that repo's
    own file, and a sweep: the suites whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, BOTH_SELECTING_RC)
        assert {tuple(env) for *_, env in r.swept_envs} == {
            (failed_tests.FAILED_TESTS_ENV,)}
        # `repo` stands for a sibling: the primary is elsewhere
        r.repo_root = Path(tmp) / "primary"
        r._wrap_up_gate_exec = types.MethodType(RunLoop._wrap_up_gate_exec, r)
        sh(repo, "checkout", "-q", "-b", WRAP)
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        sh(repo, "checkout", "-q", "main")
        # it has the suite list its reds, which say whose they are
        listed = r.slice_dir / "wrap_up_gate_r1_backend_failed-tests.txt"
        r.kc_envs.clear()
        r.selections.clear()
        r.state["gate_greens"] = [g for g in r.state["gate_greens"]
                                  if g["run"] == "sweep r1"]
        with in_the_split(r):
            assert r._wrap_up_sibling_gate(repo, WRAP, "main", at={})[0]
        assert r.kc_envs == [
            (["kc", "project", verb, "--project", "backend"],
             {"DEV_FAILED_TESTS": str(listed)} if verb == "test" else None)
            for verb in gate_commands.SWEEP_VERBS]
        assert r.selections == [("backend", "gate", None)]
        assert ("backend", "wrap-up-gate r1") in suite_greens(r)
        assert not list(r.slice_dir.rglob("*_changed-files.txt"))


def test_the_gate_after_a_fix_covers_the_paths_it_was_red_over():
    """A fix that takes a change back drops its path from what changed since
    the full green, and by the rest alone the red test could be left out. The
    gate is Delivery's, and the red is measured before the fix, by runs that
    are no gate's."""
    config = DOC_SELECTING_RC + "\n[push]\nenabled = false\n"
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, config, suites=one_suite(
            [(1, [T_SORT]), (0, [])], component="frontend",
            tree=[(1, [T_SORT])], base=[(0, [])]))
        for args in (["init", "-b", "main"],
                     ["commit", "--allow-empty", "-m", "init"]):
            sh(Path(tmp) / "specs", *args)
        close_out_store.init_report(r.slice_dir)
        r.state.update(bases={str(repo): "main"}, phases={})
        r.script.append(("test-fixer", {"outcome": "clean", "summary": "back"},
                         lambda _: edit(repo, "backend/api.py", API)))
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))

        def ran():
            """The suites a round of Delivery runs, and what each went by."""
            r.selections.clear()
            with in_the_split(r):
                assert r._deliver() is False
            return r.selections

        both = ("frontend", "gate", (["backend/api.py", "frontend/App.tsx"],
                                     []))
        assert ran() == [both, ("frontend", "tree", None),
                         ("frontend", "base", None), both]
        assert not r.script
        # with no red behind it, a gate goes by its own paths again
        edit(repo, "frontend/App.tsx", "app, fixed twice\n")
        assert ran() == [("frontend", "gate", (["frontend/App.tsx"], []))]


def test_a_doc_gate_stopped_by_a_timeout_keeps_its_selected_greens():
    """In the wrap-up a timeout is a red (AIWF-176): the run again on the
    same tree is of the suite that timed out and what it never reached."""
    def late():
        raise subprocess.TimeoutExpired(["kc"], driver_config.GATE_TIMEOUT)

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={("backend", "gate"): [late]})
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        ds = gate_record(r)
        with in_the_split(r):
            green, log_path, timed_out = r._wrap_up_doc_gate(ds)
        assert (green, timed_out) == (False, True)
        assert log_path == r.slice_dir / "doc_gate_r1.log"
        assert list(ds["selected_greens"]) == [FRONT]
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert ("backend", "build", "doc-gate r1") in [
            (g["component"], g["verb"], g["run"])
            for g in r.state["gate_greens"]]
        # what it selected by is on record, for the run without its commits
        assert list(ds["gate_selection"]) == [FRONT, BACK]
        assert "gate_red" not in ds
        assert doc_gate(r, ds) == (True, ["backend test"])


def test_a_test_a_ruling_waives_is_said_to_run_neither_selected_nor_whole():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        ruled_plan(r.slice_dir,
                   "gate frontend — Jenkins — suites need Postgres")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        r.project_dirs = split_components(repo)
        ds = gate_record(r)
        assert doc_gate(r, ds) == (True, ["frontend lint", "frontend build"])
        assert "selection" not in r.state["history"][-1]
        assert ds["selected_greens"] == {} == ds["gate_selection"]
        assert "; frontend test → WAIVED; not run, " in log_of(r)


@still_clock
def test_the_fixes_passes_gate_selects():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            commit_file(w.repo, ".aiworkflowrc", DOC_SELECTING_RC, "selects")
            sh(w.repo, "push", "-q")
            # the run's last sweep, green on the tree the pass starts from
            tree, repo = sh(w.repo, "rev-parse", "HEAD^{tree}"), str(w.repo)
            state = load_state(w.slice_dir)
            state.update(sweep_runs=1, gate_sweep={
                "run": 1, "commits": {repo: sh(w.repo, "rev-parse", "HEAD")},
                "outcome": "green", "green": True, "trees": {repo: tree},
                "results": []}, gate_greens=[
                {"repo": repo, "component": PROJECT, "verb": verb,
                 "tree": tree, "outcome": "green", "run": "sweep r1",
                 "log": "x.log", "sweep": 1} for verb in gate_commands.SWEEP_VERBS])
            (w.slice_dir / "state.json").write_text(json.dumps(state))

        w = fixes_world(tmp, plant=plant)
        given = []

        class Loop(FixesLoop):
            _run_doc_gate = RunLoop._run_doc_gate

            def _doc_gate_exec(self, argv, log_file, *env):
                given.append((argv[2], *env))
                return 0

        r = Loop(w.slice_dir, [], repo_root=w.repo,
                 wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        out = w.slice_dir / "delivery_gate_r1"
        changed = Path(f"{out}_{PROJECT}_changed-files.txt")
        assert given == [("lint",), ("build",), ("test", {
            "DEV_FAILED_TESTS": f"{out}_{PROJECT}_failed-tests.txt",
            "DEV_CHANGED_FILES": str(changed),
            "DEV_NAMED_TESTS": f"{out}_named-tests.txt"})]
        assert changed.read_text() == "a.txt\n"
        state = load_state(w.slice_dir)
        row = next(h for h in state["history"] if h["role"] == "delivery-gate")
        assert row["outcome"] == "green"
        assert row["selection"]["by"][APP_TEST]["since"] == "sweep r1"
        assert state["delivery"]["gates"][str(w.repo)]["selected_greens"][
            APP_TEST]["run"] == "delivery-gate r1"
        assert (f"[delivery] gate #1 → GREEN (0s) — {PROJECT} lint, {PROJECT} "
                f"build, {PROJECT} test (a selection, by 1 path(s) changed "
                "since sweep r1) → GREEN\n") in log_of(r)
        assert sh(w.repo, "log", "-1", "--format=%s", "main") \
            == "B1: the ruled change"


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
