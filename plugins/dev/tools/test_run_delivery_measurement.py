"""Tests for run_delivery_measurement.py: a red gate over a selection, measured on the tree and on
that of the suite's last full green.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
from testkit_doc_gate import (  # noqa: E402
    BACK,
    FRONT,
    OF_BOTH,
    doc_gate,
    doc_measured,
    gate_record,
    log_of,
    selecting_tail,
    suite_greens,
)
from testkit_gate import LONG_AGO, split_components, suite_writes  # noqa: E402
from testkit_git import edit, plain_git, sh  # noqa: E402
from testkit_measured import one_suite  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    T_SORT,
    component_argv,
    entries_in_full,
    flat,
    load_state,
    ruled_plan,
    the_one_entry,
)
from testkit_sweep import API  # noqa: E402


def worktrees_of(repo):
    return [line for line in sh(repo, "worktree", "list",
                                "--porcelain").splitlines()
            if line.startswith("worktree ")]


def test_a_doc_gates_red_older_than_the_commits_is_a_card_request():
    """Its failing test is red alone on the tree and on the sweep's, and the
    gate's second run is green: measured as older, a card request in the
    close-out."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites=one_suite(
            [(1, [T_OLD]), (0, [])], component="frontend",
            tree=[(1, [T_OLD])], base=[(1, [T_OLD])]))
        slice_dir = r.slice_dir
        close_out_store.init_report(slice_dir)
        swept = sh(repo, "rev-parse", "HEAD")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        ds = gate_record(r)
        green, m = doc_measured(r, ds)
        given = (["frontend/App.tsx"], [])
        assert r.selections == [
            ("frontend", "gate", given), ("frontend", "tree", None),
            ("frontend", "base", None), ("frontend", "gate", given)]
        assert not green and ds["gate_runs"] == 2
        assert load_state(slice_dir)["wrap_up"]["measurements"] == [m]
        assert len(worktrees_of(repo)) == 1
        logs = {"gate": str(slice_dir / "doc_gate_r1.log"),
                "rerun_tree": str(slice_dir / "delivery_measure_repo_r1_rerun_tree.log"),
                "rerun_base": str(slice_dir / "delivery_measure_repo_r1_rerun_base.log"),
                "regate": str(slice_dir / "doc_gate_r2.log")}
        text = m.pop("text")
        assert m == {
            "round": 1, "red": FRONT, "since": "sweep r1",
            "base_sha": swept, "tests": [
                {"test": T_OLD, "tree": "red", "base": "red",
                 "placed": "older"}],
            "list": str(slice_dir / "doc_gate_r1_frontend_failed-tests.txt"),
            "regate": "green", "base": None, "passed": True, "logs": logs,
            "copied": [], "older": True}
        assert (f"`{T_OLD}` red there too: older than those commits. The gate "
                "ran again and came to GREEN.") in text
        # no selection's green, and nothing the measurement ran, is recorded
        assert {run for _, run in suite_greens(r)} == {"sweep r1"}
        entry, route = the_one_entry(slice_dir)
        assert route == "card:author" and entry["kind"] == "defect"
        assert entry["headline"] == (
            "repo/frontend's tests went red before the push and on the tree "
            "of their last full green alike, and green on the gate's second "
            "run")
        shown = flat(entries_in_full(slice_dir))
        assert (f"The gate before the push went red on `{FRONT}` in repo. "
                "Its failing "
                f"test was `{T_OLD}`, run alone there: red on {swept}, the "
                "tree sweep r1 had the whole suite green on, so the red is "
                "older than the commits the gate was on.") in shown
        assert "No fix round ran, and the slice went on to its push." \
            in shown
        for what, log in (("the gate's run", logs["gate"]),
                          ("its second run", logs["regate"]),
                          ("the run on the last green tree",
                           logs["rerun_base"])):
            assert f"{what}: {log}" in shown
        assert "card: make the tests of repo/frontend deterministic" in shown


def test_a_doc_gates_red_the_commits_brought_is_measured_as_theirs():
    """Red alone on the tree and green on the last green tree is the
    commits', and red in neither is red beside the gate's other tests: both
    are measured as the commits', told which, with no second gate run."""
    for tree, base, placed, said in (
            ([T_SORT], [], "phase",
             f"`{T_SORT}` red on the tree and green there: the red of the "
             "commits since (a test they added has no run there to compare, "
             "and is theirs by that alone)"),
            ([], [], "suite_only",
             f"`{T_SORT}` red in neither: red only beside the gate's other "
             "tests, which a pass alone does not make green")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=one_suite(
                [(1, [T_SORT])], component="frontend",
                tree=[(int(bool(tree)), tree)], base=[(0, base)]))
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            green, m = doc_measured(r, ds)
            assert r.selections == [
                ("frontend", "gate", (["frontend/App.tsx"], [])),
                ("frontend", "tree", None), ("frontend", "base", None)]
            assert not green and ds["measurements"] == [m]
            assert [t["placed"] for t in m["tests"]] == [placed]
            assert (m["older"], m["passed"], m["regate"], m["base"]) == (
                False, False, None, None)
            assert ds["gate_runs"] == 1
            out = r.slice_dir / "doc_gate_r1"
            assert m["text"] == (
                f"`{FRONT}` went red on 1 test, which the driver ran again "
                f"alone on the tree and on {m['base_sha'][:12]}, the tree of "
                f"its last full green (sweep r1): {said}. Its test command "
                "runs a selection of the project's tests, with "
                f"DEV_CHANGED_FILES={out}_frontend_changed-files.txt and "
                f"DEV_NAMED_TESTS={out}_named-tests.txt set. With "
                f"DEV_RERUN_TESTS={out}_frontend_failed-tests.txt set in place "
                "of those two, it runs the failing tests alone. Their output: "
                f"the gate's in {out}.log, the failing tests' alone on the "
                f"tree in {r.slice_dir}/delivery_measure_repo_r1_rerun_tree.log, theirs "
                f"on the last green tree in {r.slice_dir}/"
                "delivery_measure_repo_r1_rerun_base.log.")
            assert f"[delivery] measured: {m['text']}\n" in log_of(r)
            assert not (r.slice_dir / "close-out.json").exists()


def test_an_older_red_beside_another_or_red_again_is_the_commits():
    """One test of the commits' among older ones, and every test older while
    the gate's second run is red: not older, and no entry."""
    # a second gate run is owed only where every test is older
    for suites, placed, regate in (
            (one_suite([(1, [T_OLD, T_SORT])], component="frontend",
                       tree=[(1, [T_OLD, T_SORT])], base=[(1, [T_OLD])]),
             ["older", "phase"], None),
            (one_suite([(1, [T_OLD]), (1, [T_OLD])], component="frontend",
                       tree=[(1, [T_OLD])], base=[(1, [T_OLD])]),
             ["older"], "red")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=suites)
            close_out_store.init_report(r.slice_dir)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            green, m = doc_measured(r, ds)
            assert not green and ds["measurements"] == [m]
            assert [t["placed"] for t in m["tests"]] == placed
            assert (m["older"], m["regate"]) == (False, regate)
            assert ("The gate ran again and came to RED." in m["text"]) \
                is (regate == "red")
            assert entries_in_full(r.slice_dir) == ""
    # the same red older twice: the entry is there once
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites=one_suite(
            [(1, [T_OLD]), (0, [])] * 2, component="frontend",
            tree=[(1, [T_OLD])] * 2, base=[(1, [T_OLD])] * 2))
        close_out_store.init_report(r.slice_dir)
        ds = gate_record(r)
        for text in ("app, fixed\n", "app, fixed again\n"):
            edit(repo, "frontend/App.tsx", text)
            assert doc_measured(r, ds)[1]["older"] is True
        assert [m["round"] for m in ds["measurements"]] == [1, 2]
        the_one_entry(r.slice_dir)
        assert ("[delivery] the close-out report already says repo/frontend's "
                "red is older than the commits — no second entry\n") \
            in log_of(r)


def test_a_doc_gates_red_with_no_list_is_measured_by_its_selection_again():
    """No list of the failing tests, or an empty one: the gate itself runs
    again on the tree, taking the greens it had, and the selection runs on
    the last green tree by the red gate's own two files. Red there and green
    on the tree is older; else it is the commits', and its text says what the
    run there came to."""
    for names, why in ((None, "the gate's run left no DEV_FAILED_TESTS list"),
                       ([], "the gate's run went red with an empty "
                            "DEV_FAILED_TESTS list")):
        for base, setup, said in (
                ((1, names), 0, "RED, its tests not named on {there}. Nothing "
                                "tells the two reds apart: taken as older "
                                "than the commits since."),
                ((0, None), 0, "GREEN on {there}. The red is the commits' "
                               "since."),
                (None, 1, "not run on {there}. Nothing there weighs it: take "
                          "it as the commits' since.")):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo = selecting_tail(
                    tmp, base_setup_rcs=[setup], suites=one_suite(
                        [(1, names), (0, None)], component="backend",
                        whole_base=[base] if base else []))
                close_out_store.init_report(r.slice_dir)
                edit(repo, "frontend/App.tsx", "app, fixed\n")
                edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
                ds = gate_record(r)
                green, m = doc_measured(r, ds)
                given = (OF_BOTH, [])
                assert r.selections == [
                    ("frontend", "gate", given), ("backend", "gate", given),
                    ("backend", "gate", given),
                    *([("backend", "whole base", given)] if base else [])]
                if base:
                    _, env = r.kc_envs[-1]
                    out = r.slice_dir / "doc_gate_r1"
                    assert (env["DEV_CHANGED_FILES"], env["DEV_NAMED_TESTS"]) \
                        == (f"{out}_backend_changed-files.txt",
                            f"{out}_named-tests.txt")
                assert not green and ds["measurements"] == [m]
                assert m["tests"] is None and m["full_runs"] == why
                assert m["list"] is None and m["regate"] == "green"
                assert m["older"] is (base == (1, names))
                there = (f"{m['base_sha'][:12]}, the tree of its last full "
                         "green (sweep r1)")
                assert (f"The driver ran `{BACK}` again, over the same "
                        "selection: GREEN on the tree, "
                        + said.format(there=there)
                        + " The gate ran again and came to GREEN.") in m["text"]
                assert "DEV_RERUN_TESTS" not in m["text"]
                assert (f"[delivery] `{BACK}` measured by its selection "
                        f"again: {why}\n") in log_of(r)
                if m["older"]:
                    the_one_entry(r.slice_dir)
                    assert ("The same selection of its tests ran there: red on "
                            f"{m['base_sha']}") in flat(
                                entries_in_full(r.slice_dir))
                else:
                    assert entries_in_full(r.slice_dir) == ""


def test_a_doc_gates_red_the_last_green_tree_has_not_is_the_commits():
    """The selection's whole run on the last green tree, red there on other
    tests or before it ran one: never older, and the measurement says so."""
    for names, outcome, said in (
            ([T_OLD], "other_red",
             "RED, on other tests on {there}. The red is the commits' "
             "since."),
            (None, "no_test_ran",
             "RED with no test run, no measurement on {there}. Nothing there "
             "weighs it: take it as the commits' since.")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=one_suite(
                [(1, [T_SORT]), (0, [])], component="frontend",
                tree=[(1, [T_SORT])], base=[(1, None)],
                whole_base=[(1, names)]))
            close_out_store.init_report(r.slice_dir)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            green, m = doc_measured(r, ds)
            assert not green and ds["measurements"] == [m]
            assert (m["regate"], m["base"], m["passed"], m["older"]) \
                == ("green", outcome, True, False)
            there = (f"{m['base_sha'][:12]}, the tree of its last full green "
                     "(sweep r1)")
            assert said.format(there=there) in m["text"]
            assert entries_in_full(r.slice_dir) == ""


def test_failing_tests_the_last_green_tree_cannot_run_alone_are_measured_whole():
    """The run on the tree measured and the one there did not: the selection
    again on both, and the text still says how the tests run alone."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites=one_suite(
            [(1, [T_SORT]), (1, [T_SORT])], component="frontend",
            tree=[(1, [T_SORT])], base=[(1, None)], whole_base=[(0, None)]))
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        ds = gate_record(r)
        green, m = doc_measured(r, ds)
        assert [where for _, where, _ in r.selections] == [
            "gate", "tree", "base", "gate", "whole base"]
        assert not green and ds["measurements"] == [m]
        assert m["full_runs"] == ("its failing tests alone on the last green "
                                  "tree left no DEV_FAILED_TESTS list")
        assert (m["tests"], m["regate"], m["base"], m["passed"], m["older"]) \
            == (None, "red", "green", False, False)
        listed = r.slice_dir / "doc_gate_r1_frontend_failed-tests.txt"
        assert m["list"] == str(listed)
        assert f"With DEV_RERUN_TESTS={listed} set in place" in m["text"]


def test_a_doc_gates_red_that_is_no_selections_is_not_measured():
    """A lint, a build, and a suite that ran whole, over a list or none."""
    for kw in ({"reds": ["frontend lint"]}, {"reds": ["frontend build"]},
               {"suites": {("frontend", "sweep"): [(1, None)],
                           ("frontend", "sweep again"): [(1, None)],
                           ("frontend", "gate"): [(1, [T_SORT])]}}):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, **kw)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_measured(r, ds) == (False, None), kw
            assert r.base_runs == [] == r.base_setups
            assert "measurements" not in ds and "gate_red" not in ds
            assert "tree" not in [where for _, where, _ in r.selections]
            assert "measured" not in log_of(r)
            assert ds["gate_runs"] == 1


def test_the_last_green_tree_is_measured_as_it_was_in_a_worktree_gone_after():
    """The sweep's own commit, or, for a suite a later gate had green whole,
    a commit of that gate's tree on no branch: the worktree holds that tree
    and no change, the failing test runs there, and the repo is left as it
    was."""
    red = {"tree": [(1, [T_SORT])], "base": [(0, [])]}
    for later in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            suites = one_suite([*([(0, [])] if later else []), (1, [T_SORT])],
                               component="frontend", **red)
            if later:
                suites.update({("frontend", "sweep"): [(1, None)],
                               ("frontend", "sweep again"): [(1, None)]})
            r, repo = selecting_tail(tmp, suites=suites)
            swept = sh(repo, "rev-parse", "HEAD")
            ds = gate_record(r)
            if later:
                edit(repo, "frontend/App.tsx", "app, fixed\n")
                assert doc_gate(r, ds)[0]
            green = sh(repo, "rev-parse", "HEAD^{tree}")
            edit(repo, "frontend/Page.tsx", "page\n")
            head = sh(repo, "rev-parse", "HEAD")
            branches = sh(repo, "branch", "--list", "--all")
            green_again, m = doc_measured(r, ds)
            assert not green_again and ds["measurements"] == [m]
            assert r.checkouts == [(green, "")]
            work = r.worktree_root / "repo" / "074-doc-gate-base"
            assert r.base_setups == [(["kc", "project", "setup"], work)]
            assert r.base_runs == [(component_argv("frontend"), work)]
            assert m["since"] == ("doc-gate r1" if later else "sweep r1")
            assert sh(repo, "rev-parse", f"{m['base_sha']}^{{tree}}") == green
            assert (m["base_sha"] == swept) is not later
            assert not work.exists()
            assert worktrees_of(repo) == [f"worktree {repo.resolve()}"]
            assert sh(repo, "branch", "--list", "--all") == branches
            assert sh(repo, "rev-parse", "HEAD") == head
            assert sh(repo, "status", "--porcelain") == ""


def test_a_red_doc_gates_test_results_are_copied_before_it_is_measured():
    """What the red run wrote, not what lay there, beside the gate's log; the
    measurement's own run empties the folder after."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def suite(rc_, names, text):
            def step():
                shutil.rmtree(results / "chat", ignore_errors=True)
                (results / "chat").mkdir(parents=True)
                (results / "chat" / "error.md").write_text(text)
                return rc_, names
            return step

        repo_root = Path(tmp) / "repo"
        results = repo_root / "backend" / "test-results"
        r, repo = selecting_tail(
            tmp, files={".gitignore": "test-results/\n"}, suites={
                **one_suite([suite(1, [T_RACE], "the gate's")],
                            component="backend",
                            tree=[suite(1, [T_RACE], "alone")]),
                ("frontend", "gate"): [lambda: (
                    suite_writes(0, {repo_root / "frontend" / "test-results"
                                     / "a.md": "green"})(), [])]})
        suite_writes(0, {results / "stale.md": "an earlier run's"},
                     mtime=LONG_AGO)()
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        ds = gate_record(r)
        _, m = doc_measured(r, ds)
        copy_dir = r.slice_dir / "doc_gate_r1_backend_test-results"
        assert sorted(str(p.relative_to(copy_dir))
                      for p in copy_dir.rglob("*") if p.is_file()) == [
            ".gitignore", "chat/error.md"]
        assert (copy_dir / "chat" / "error.md").read_text() == "the gate's"
        assert (results / "chat" / "error.md").read_text() == "alone"
        assert list(r.slice_dir.glob("*_test-results")) == [copy_dir]
        assert m["copied"] == [str(copy_dir)]
        assert ("What the red suites left in their test-results/ folders was "
                f"copied before anything ran them again: {copy_dir}. ") \
            in m["text"]


def test_a_doc_gates_red_a_ruling_accepts_is_not_measured():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("frontend", "gate"): [(1, [T_OLD])]})
        ruled_plan(r.slice_dir,
                   "accept frontend test — red before this slice, ANS-99")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        r.project_dirs = split_components(repo)
        ds = gate_record(r)
        assert doc_measured(r, ds) == (True, None)
        assert r.selections == [("frontend", "gate",
                                 (["frontend/App.tsx"], []))]
        assert "gate_red" not in ds and "measurements" not in ds
        assert ds["selected_greens"] == {}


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
