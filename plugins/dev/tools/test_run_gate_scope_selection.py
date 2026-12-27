"""Tests for run_gate_scope.py — a phase gate that runs a selection of the tests: the paths and
the names it is given, whose switch it reads, and what its green and its red then stand for.
"""

import json
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
from testkit_driver import PROJECT, RunLoop  # noqa: E402
from testkit_gate import (  # noqa: E402
    APP_TEST,
    TREE,
    gate_rows,
    outputs_of,
    split_components,
    tree_is,
)
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, V, run_to_exit  # noqa: E402
from testkit_measured import (  # noqa: E402
    SELECTING_RC,
    SELECTION_ENVS,
    SelectingLoop,
    measurement,
    names_tests,
    one_suite,
    selecting_run,
)
from testkit_script import DONE, FIXER_FIXES, FIXER_ISSUES, sweep_fix  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    T_SORT,
    append_phase,
    component_argv,
    lint_argv,
    load_state,
    make_slice,
    rc,
    resume_state,
)

# -- a phase gate that runs a selection of the tests (AIWF-318) ---------------
#
# Over 22 PilotApp slices 261 gate runs of both full suites, 23 minutes each
# under a lock every environment shares, found eight real reds. A project that
# turns `[phase_gate] selection` on has its phase gates given what the phase
# changed and the tests its writers named, and its own test command selects;
# the full suites run once, at the sweep.

def changes(*paths):
    """A step's effect: the phase's diff is over `paths` from here on."""
    def effect(loop):
        loop.fake_git.diff_files = "\n".join(paths)
    return effect


def test_a_gate_that_selects_nothing_is_as_it_was():
    """The switch off, unstated or stated: no variable, no file, no state key
    and no log line of a selection, whatever the writer's verdict names, over
    a red measured whole and a red sweep, which lists its reds, runs them
    alone and has its fixer as in any repo; and a gate's green is the
    sweep's."""
    off = rc() + "\n[phase_gate]\nselection = false\n"
    logs = []
    for config in (rc(), off):
        for tests in ([T_SORT], "not a list"):
            with tempfile.TemporaryDirectory() as tmp:
                slice_dir, r, code = selecting_run(
                    tmp, [("code-writer", {**DONE, "tests": tests}),
                          FIXER_FIXES, sweep_fix(head="fixer2"),
                          V["review_signoff"], *TAIL],
                    config=config, touched=["frontend/a.ts", "backend/b.py"],
                    target="frontend", components=split_components, suites={
                        **one_suite([(1, None), (1, None)],
                                    component="frontend"),
                        ("worker", "sweep"): [(1, [T_RACE])]})
                assert code == 0 and not r.script
                assert [s[:2] for s in r.selections] == [
                    ("frontend", "gate"), ("backend", "gate"),
                    ("frontend", "gate"), ("frontend", "whole base"),
                    ("frontend", "gate"),
                    ("root", "sweep"), ("worker", "sweep"),
                    ("worker", "sweep alone"), ("worker", "sweep again"),
                    ("worker", "sweep")]
                assert not any(selected for *_, selected in r.selections)
                listing = {failed_tests.FAILED_TESTS_ENV}
                alone = {*listing, failed_tests.RERUN_TESTS_ENV}
                assert all(set(env or ()) <= alone for _, env in r.kc_envs)
                assert not any(env for argv, env in r.kc_envs
                               if argv[2] != "test")
                assert [set(env) for *_, env in r.swept_envs] == [
                    listing, listing, alone, listing, listing]
                state = load_state(slice_dir)
                text = json.dumps(state)
                for key in ("gate_selection", "named_tests",
                            "selection_reds", '"selection"'):
                    assert key not in text, key
                assert not [p for p in slice_dir.rglob("*") if p.name.endswith(
                    ("_changed-files.txt", "_named-tests.txt"))]
                log = (slice_dir / "log.txt").read_text()
                assert "selection" not in log and "named no tests" not in log
                [m] = state["phases"]["1"]["measurements"]
                assert "selection" not in m["text"]
                logs.append(re.sub(
                    r"\d+s|\S*/tmp\S*|\[?\d\d:\d\d(:\d\d)?\]?|\d{4}-\d\d-\d\d",
                    "", log))
    assert len(set(logs)) == 1, "the four runs log the same lines"


def test_a_selecting_gate_gives_its_tests_the_paths_and_the_named_tests():
    """Each gate run's files hold what the phase changed by then and every
    test a round of its writers named, once and in the first-named order; the
    fix round's gate sees the fix round's; the lint is given neither."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [names_tests(T_SORT, T_RACE + "  ", T_SORT), FIXER_ISSUES,
                  names_tests(T_OLD, T_RACE,
                              then=changes("app.py", "gone.py", "new.py")),
                  V["review_signoff"], *TAIL],
            touched=["app.py", "gone.py"],
            suites=one_suite([(1, [T_SORT])], tree=[(1, [T_SORT])]))
        assert code == 0 and not r.script
        first = (["app.py", "gone.py"], [T_SORT, T_RACE])
        second = (["app.py", "gone.py", "new.py"], [T_SORT, T_RACE, T_OLD])
        assert r.selections == [
            (PROJECT, "gate", first), (PROJECT, "tree", None),
            (PROJECT, "base", None), (PROJECT, "gate", second),
            (PROJECT, "sweep", None)]
        outputs = outputs_of(r)
        files = [{"changed": str(outputs / f"gate_r{n}_changed-files.txt"),
                  "named": str(outputs / f"gate_r{n}_named-tests.txt")}
                 for n in (1, 2)]
        assert Path(files[0]["named"]).read_text() == f"{T_SORT}\n{T_RACE}\n"
        # beside the list of the failing tests, on the gate's test alone
        gates = [(argv, env) for argv, env in r.kc_envs
                 if set(env or ()) & set(SELECTION_ENVS)]
        assert gates == [(component_argv(PROJECT), {
            "DEV_FAILED_TESTS": str(
                outputs / f"gate_r{n}_{PROJECT}_failed-tests.txt"),
            "DEV_CHANGED_FILES": files[n - 1]["changed"],
            "DEV_NAMED_TESTS": files[n - 1]["named"]}) for n in (1, 2)]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["named_tests"] == [T_SORT, T_RACE, T_OLD]
        assert ps["gate_selection"] == files[1]
        assert ps["gate_green_commit"] == r.fake_git.head
        assert [h["selection"] for h in gate_rows(slice_dir)] == [
            {"repo": str(r.repo_root.resolve()), "cmds": [APP_TEST], **f}
            for f in files]
        log = (slice_dir / "log.txt").read_text()
        assert (f"its tests a selection, by {files[0]['changed']} and "
                f"{files[0]['named']}\n") in log


def test_a_phase_whose_writers_named_no_test_gives_an_empty_list():
    """Absent, empty, or off-shape, which is logged and refuses no verdict."""
    unread = "[P1] code-writer round 1 named no tests the gate can take"
    for tests, why in ((None, None), ([], None),
                       ("tests/a.py", "it is not a list"),
                       ({"a": 1}, "it is not a list"),
                       ([T_SORT, 3], "an entry is no non-empty string"),
                       ([T_SORT, " "], "an entry is no non-empty string"),
                       (["a\nb"], "a name holds a line break")):
        verdict = {**DONE, **({} if tests is None else {"tests": tests})}
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = selecting_run(
                tmp, [("code-writer", verdict), V["review_signoff"], *TAIL])
            assert code == 0 and not r.script, tests
            assert r.selections[0] == (PROJECT, "gate", (["app.py"], []))
            assert "named_tests" not in load_state(slice_dir)["phases"]["1"]
            log = (slice_dir / "log.txt").read_text()
            assert (f"{unread} — its verdict's `tests`: {why}\n" in log) \
                is (why is not None), tests
            assert (unread in log) is (why is not None)
    assert failed_tests.named_tests_problem([T_SORT, "b\n"]) is None


def test_a_run_begun_before_the_selection_resumes_with_no_named_tests():
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="gate")))
        r = SelectingLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                          repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.diff_files = "app.py"
        assert run_to_exit(r) == 0 and not r.script
        assert r.selections == [(PROJECT, "gate", (["app.py"], [])),
                                (PROJECT, "sweep", None)]


def test_a_selected_green_is_no_later_gates():
    """The phase merges on it, and the sweep runs the suite whole on the very
    same tree; the lint it ran beside it is the sweep's, as ever."""
    app, lint = component_argv(PROJECT), lint_argv(PROJECT)
    for config, runs in ((SELECTING_RC, ["gate", "sweep"]),
                         (rc(), ["gate"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = selecting_run(
                tmp, [V["exec_done"], V["review_signoff"], *TAIL],
                config=config, lint_rcs=[0])
            assert code == 0 and not r.script
            assert [s[1] for s in r.selections] == runs
            state = load_state(slice_dir)
            assert state["phases"]["1"]["status"] == "merged"
            assert state["phases"]["1"]["gate_green_commit"] == r.fake_git.head
            assert {g["verb"]: g["run"] for g in state["gate_greens"]} == {
                "lint": "P1 gate r1", "build": "sweep r1",
                "test": "sweep r1" if len(runs) == 2 else "P1 gate r1"}
            assert [argv for argv, _ in r.kc_envs].count(lint) == 1
            assert [argv for argv, _ in r.kc_envs].count(app) == len(runs)


def test_a_full_green_on_the_tree_stands_for_a_gate_that_selects():
    """What the sweep ran whole is taken by a phase appended after it on the
    same tree; nothing of that gate ran over a selection."""
    with tempfile.TemporaryDirectory() as tmp:
        appends = ("test-agent", {"outcome": "findings", "summary": "more"},
                   append_phase("2", "Second"))
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], V["review_signoff"], V["doc_done"], appends,
                  V["exec_done"], V["review_signoff"], *TAIL])
        assert code == 0 and not r.script
        assert [s[1] for s in r.selections] == ["gate", "sweep"]
        rows = gate_rows(slice_dir)
        assert rows[1]["phase"] == "2" and rows[1]["outcome"] == "green"
        assert rows[1]["reused"][APP_TEST] == "sweep r1"
        assert "selection" in rows[0] and "selection" not in rows[1]


def test_a_red_selection_measured_whole_is_that_selection_again():
    """No list of the failing tests: the re-gate and the merge base's run
    have the red gate's own two files; the green component's selection
    stands in the re-gate, not run again; and the green the re-gate comes to
    is the phase's and no later gate's."""
    touched = ["frontend/a.ts", "backend/b.py"]
    back = " ".join(component_argv("backend"))
    front = " ".join(component_argv("frontend"))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [names_tests(T_SORT), V["review_signoff"], *TAIL], touched,
            target="frontend", components=split_components,
            suites=one_suite([(1, None), (0, None)], component="backend",
                             whole_base=[(1, None)]))
        assert code == 0 and not r.script
        given = (touched, [T_SORT])
        assert r.selections[:4] == [
            ("frontend", "gate", given), ("backend", "gate", given),
            ("backend", "gate", given), ("backend", "whole base", given)]
        # the sweep ran both whole
        assert {s for s in r.selections[4:] if s[0] != "root"} >= {
            ("frontend", "sweep", None), ("backend", "sweep", None)}
        outputs = outputs_of(r)
        one = str(outputs / "gate_r1_changed-files.txt")
        assert [env["DEV_CHANGED_FILES"] for _, env in r.kc_envs
                if set(env or ()) & set(SELECTION_ENVS)] == [one] * 4
        assert not (outputs / "gate_r2_changed-files.txt").exists()
        m = measurement(slice_dir)
        assert m["older"] is True and m["regate"] == {back: "green"}
        rows = gate_rows(slice_dir)
        assert rows[1]["reused"][front] == "P1 gate r1"
        assert rows[0]["selection"]["cmds"] == [front, back]
        assert rows[1]["selection"]["cmds"] == [back]
        assert ("\"Whole\", above, is that selection, not every test. Their "
                "output:") in m["text"]
        assert f"DEV_CHANGED_FILES={one} and DEV_NAMED_TESTS=" in m["text"]
        assert load_state(slice_dir)["phases"]["1"]["gate_green_log"] \
            == str(outputs / "gate_r2.log")
        assert not [g for g in load_state(slice_dir)["gate_greens"]
                    if g["verb"] == "test" and g["run"].startswith("P1")]


def test_an_older_red_gates_its_selection_again():
    """Every failing test placed before the phase: the gate runs again for
    the phase's green, over the selection it was red on."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [names_tests(T_SORT), V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_OLD])], base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        given = (["app.py"], [T_SORT])
        assert r.selections == [
            (PROJECT, "gate", given), (PROJECT, "tree", None),
            (PROJECT, "base", None), (PROJECT, "gate", given),
            (PROJECT, "sweep", None)]
        assert measurement(slice_dir)["older"] is True


def test_the_merges_re_gate_selects_as_the_phases_gate_did():
    """A gate that ran nothing records no green, so the merge gates again:
    its own files, and no command that ran over them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], tree=None,
            suites=one_suite([(3, None), (3, None)]))
        assert code == 0 and not r.script
        given = (["app.py"], [])
        assert r.selections[:2] == [(PROJECT, "gate", given)] * 2
        assert [env["DEV_CHANGED_FILES"] for argv, env in r.kc_envs
                if set(env or ()) & set(SELECTION_ENVS)] == [
            str(outputs_of(r) / f"gate_r{n}_changed-files.txt")
            for n in (1, 2)]
        assert not any("selection" in h for h in gate_rows(slice_dir))


def test_the_changed_paths_are_gits_own_whole():
    """Over real git, from the merge base to the branch's head: a deleted
    file, both ends of a rename, a name git would quote; nothing the base
    gained since, and nothing uncommitted."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        for name in ("gone.py", "sub/old name.py", "kept.py"):
            (repo / name).parent.mkdir(exist_ok=True)
            (repo / name).write_text(f"the text of {name}\n" * 5)
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        base = sh(repo, "rev-parse", "HEAD")
        sh(repo, "checkout", "-q", "-b", "phase/074-P1")
        (repo / "gone.py").unlink()
        (repo / "sub" / "old name.py").rename(repo / "sub" / "caf\u00e9.py")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "P1")
        (repo / "kept.py").write_text("uncommitted\n")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main"}}
        target = types.SimpleNamespace(gate_argv=component_argv(PROJECT),
                                       work_root=repo, git_root=repo)
        log_path = Path(tmp) / "gate_r3.log"
        files = r._write_selection({"named_tests": [T_RACE]}, target, base,
                                   log_path)
        assert files == {"changed": str(Path(tmp) / "gate_r3_changed-files.txt"),
                         "named": str(Path(tmp) / "gate_r3_named-tests.txt")}
        assert Path(files["changed"]).read_text() \
            == "gone.py\nsub/caf\u00e9.py\nsub/old name.py\n"
        assert Path(files["named"]).read_text() == f"{T_RACE}\n"
        # no kc command to give them to: the spec check alone
        target.gate_argv = None
        assert r._write_selection({}, target, base, log_path) is None


def test_the_switch_is_the_gates_own_trees():
    """A sibling's gate selects by the sibling's `.aiworkflowrc`, never the
    invoking repo's; none, or one that does not load, selects nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        for text, on in ((SELECTING_RC, True), (rc(), False), (None, False),
                         (SELECTING_RC + "what = 1\n", False),
                         ("[phase_gate\n", False)):
            path = Path(tmp) / ".aiworkflowrc"
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            assert RunLoop._gate_selects(Path(tmp)) is on, text
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC,
                                     phases=[("1", "First", "../Sib")])
        sibling = Path(tmp) / "Sib"
        (sibling / ".kubecoder").mkdir(parents=True)
        (sibling / ".git").mkdir()
        (sibling / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
        r = SelectingLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert r.selections[0] == (None, "gate", None)
        # the sweep has the tests of both list their reds
        assert {(where, *env) for where, _, env in r.swept_envs} == {
            ("repo", "DEV_FAILED_TESTS"), ("Sib", "DEV_FAILED_TESTS")}


def test_each_component_of_a_root_with_no_tests_runs_over_the_selection():
    """They are its gate, and whole they are what the selection is there to
    save (AIWF-358)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL],
            touched=["frontend/a.ts"], target="root",
            components=split_components,
            suites={("root", "gate"): [(3, None)]})
        assert code == 0 and not r.script
        assert [s for s in r.selections if s[1] == "gate"] == [
            (c, "gate", (["frontend/a.ts"], []))
            for c in ("root", "frontend", "backend", "worker")]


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
