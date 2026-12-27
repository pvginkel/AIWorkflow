"""Tests for run_sweep_fixer.py: the test-fixer's round on a red suite of the full test run, what
it is told, and what it leaves on the base.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failed_tests  # noqa: E402
import red_measurement  # noqa: E402
import red_run  # noqa: E402
import sweep_prompts  # noqa: E402
from sweep_prompts import (  # noqa: E402
    BEFORE_KNOWN,
    BEFORE_UNKNOWN,
    SWEEP_AGAIN_LISTED,
    SWEEP_AGAIN_PASSED,
    SWEEP_AGAIN_UNREAD,
    SWEEP_AGAIN_WHOLE,
)
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import APP_TEST, fixer_prompt, fixer_rows, split_components  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, V, fixer_in  # noqa: E402
from testkit_measured import (  # noqa: E402
    SELECTING_RC,
    SWEEP_RED,
    SWEEP_RED_MARK,
    SelectingLoop,
    listing_run,
    selecting_run,
    suite_steps,
    told_of_a_sweep_row,
)
from testkit_script import DONE, sweep_fix  # noqa: E402
from testkit_slice import (  # noqa: E402
    DEBRIEF_ASK,
    T_OLD,
    T_RACE,
    T_SORT,
    flat,
    landed_in,
    load_state,
    make_slice,
    put_asides,
    rc,
    reported,
    tail_world,
)
from testkit_step_lists import progress_of, whys  # noqa: E402
from testkit_sweep import sweep_fixer_records  # noqa: E402
from testkit_verdicts import HANDOVER  # noqa: E402

# -- a red suite of the full test run: the test-fixer first (AIWF-318) --------
#
# With the full suites run once, at the sweep, that is where a test the
# slice's change left behind first goes red. A phase for it is about half an
# hour; the test-fixer takes it first, once per suite per run, and only what
# it hands back as the slice's own is a red phase's (red_run.py).

def test_a_sweeps_red_goes_to_the_test_fixer_and_its_fix_is_swept_again():
    """Its `clean` is swept again and reviewed as a green sweep: no phase for
    the red, no generation, no close-out entry."""
    with tempfile.TemporaryDirectory() as tmp:
        active = []
        role, verdict, commits_it = sweep_fix()
        fixer = (role, verdict, lambda lp: (
            active.append([c for c, s in progress_of(lp.state)
                           if s == "active"]), commits_it(lp)))
        handed = ("code-writer", {**DONE, "handover": HANDOVER})
        slice_dir, r, code = selecting_run(
            tmp, [handed, fixer, V["review_signoff"], *TAIL],
            suites=SWEEP_RED)
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "test-fixer", "code-reviewer", "doc-writer",
            "test-agent"]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 2 and state["generation"] == 0
        assert state["gate_sweep"]["outcome"] == "green"
        assert state["gate_sweep"]["commits"] == {str(r.repo_root): "fixer1"}
        path = str(slice_dir / "test_fixer_result_r1.json")
        assert sweep_fixer_records(state) == [{
            "role": "test-fixer", "round": 1, "sweep": 1,
            "repo": str(r.repo_root), "component": PROJECT,
            "tests": [T_SORT], "head_before": "abc123", "verdict": path,
            "outcome": "clean", "as": "clean", "summary": "the new order",
            "taken_back": 0, "placed": "in_slice", "target": PROJECT,
            "commits": reported(r.repo_root, "f1" * 20)}]
        assert not {"red_phases", "noted_reds"} & set(state)
        assert state["test_fixer_rounds"] == 1
        [red] = state["selection_reds"]
        assert (red["sweep"], red["tests"], red["rerun"], red["fixer"]) \
            == (1, [T_SORT], "red", "clean")
        [row] = fixer_rows(slice_dir)
        assert (row["phase"], row["round"], row["outcome"],
                row["head_before"]) == (None, 1, "clean", "abc123")
        assert "as" not in row and "taken_back" not in row
        # inside the sweep's own step, and the sweep after it says why
        assert active == [["sweep"]]
        assert [c for c, _ in progress_of(state)] == [
            "P1.code", "sweep", "sweep-2", "review", "wrap-up", "docs",
            "delivery", "acceptance"]
        assert whys(state) == {"sweep-2": (
            "The test-fixer committed in repo on full test run 1's red, so the "
            "full test run is made again")}
        # the review and Acceptance read a green run, nothing beside it
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            assert f"{PROJECT} test → GREEN" in prompt
            assert "RED" not in prompt.partition("test → GREEN")[0]
            assert "marked noted" not in prompt
        log = (slice_dir / "log.txt").read_text()
        assert (f"[test-fixer] repo/{PROJECT} test: {SWEEP_RED_MARK} — the "
                "test-fixer takes it (r1)\n") in log
        assert (f"[test-fixer] repo/{PROJECT} test → `clean`: the full test "
                "run starts again on its commit\n") in log


def test_the_sweeps_fixer_is_told_the_red_and_what_the_slice_changed():
    with tempfile.TemporaryDirectory() as tmp:
        handed = ("code-writer", {**DONE, "handover": HANDOVER})
        slice_dir, r, code = selecting_run(
            tmp, [handed, sweep_fix(), V["review_signoff"], *TAIL],
            suites=SWEEP_RED)
        assert code == 0
        prompt, repo = fixer_prompt(r), r.repo_root
        text = flat(prompt)
        sweeps = slice_dir / "sweeps" / "r1"
        assert text.startswith(
            "The full test run of slice 074_test_slice, the driver's run of "
            "every suite once the plan's phases have merged, is red on one "
            f"suite, and you take it first. The plan: {slice_dir / 'plan.md'}.")
        assert f"- `{APP_TEST}`, run in {repo} on main, went red" in text
        listed = sweeps / f"repo_{PROJECT}_test_{PROJECT}_failed-tests.txt"
        alone, before = (sweeps / f"repo_{PROJECT}_test_rerun_{where}"
                         for where in ("tree", "base"))
        assert ("What the runs left, copied before anything else ran:\n"
                f"  - the full test run: {sweeps / f'repo_{PROJECT}_test.log'}\n"
                f"  - the tests it listed as red: {listed}\n"
                f"  - its re-run ({SWEEP_RED_MARK}): {alone}.log, its reds in "
                f"{alone}_{PROJECT}_failed-tests.txt\n"
                "  - the same tests on the commit before the slice, base123: "
                f"{before}.log, its reds in "
                f"{before}_{PROJECT}_failed-tests.txt\n"
                "- The driver's measurement: ") in prompt.replace(
                    "What the\n  runs", "What the runs")
        assert ("red again when the driver ran its failing tests alone once "
                "more on the same tree.") in text
        assert f"The tests that run listed as red: `{T_SORT}`." in text
        assert ("ran a selection of the project's tests, never its whole "
                "suites: P1 gate r1 ran part of this one. So this run is "
                "most likely the first of these tests on the slice's work."
                ) in text
        assert (f"expected that to break:\n  P1, on `{PROJECT}`:\n"
                "    Code-writer round 1:\n"
                "    - changed on purpose: the list sorts by name — the plan "
                "line: P1: sort the list by name\n"
                "    - expected to break: test_list_order — the list sorts by "
                "name\n") in prompt
        assert (f"- The slice's work in {repo}, each phase's own:\n"
                "  - P1: git diff base123..abc123\n- The base") in prompt
        assert ("The base your rule 4 measures against is "
                + BEFORE_KNOWN.format(
                    sha="base123", base_branch="main") + ".") in text
        assert f"Commit on main in {repo}, the branch the run was on" in text
        assert f"so do not run `{APP_TEST}` whole yourself" in text
        assert str(slice_dir / "test_fixer_result_r1.json") in prompt
        assert f'"commits": [{{"repo": "{repo}",' in prompt
        # where the red is and where its fix belongs, on every hand-back
        assert '"placed": "before_slice" | "in_slice" | "unplaced",' in prompt
        assert (f"It is `{PROJECT}` where the fault is in the suite's own"
                in text)
        assert DEBRIEF_ASK in text and '"debrief": "<your debrief>"' in prompt


def test_the_sweeps_fixer_is_told_what_is_not_on_record():
    """Every merged phase's handover, wherever it landed, and the landed
    ranges in the red's repo alone; a phase with no range on record, no list,
    no gate of that suite, no word of the gates where they do not select, no
    base."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC, phases=[
            ("1", "One", PROJECT, True, "Never print: keys.txt\n"),
            ("2", "Two", "../Sib", True, "Never print: other.txt\n"),
            ("3", "Three", PROJECT, True)])
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        merged = {"status": "merged", "target": PROJECT}
        r.state = {"phases": {
            "1": {**merged, **landed_in(repo, "a1", "a2"),
                  "handovers": {"1": HANDOVER}},
            "2": {**merged, "target": "../Sib",
                  **landed_in(Path(tmp) / "Sib", "b1", "b2")},
            "3": merged, "4": {"status": "pending", "target": PROJECT}}}
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "log": str(Path(tmp) / "t.log")}
        prompt = r._sweep_fixer_prompt(row, "main", {}, None, 1,
                                       Path(tmp) / "v.json")
        assert ("  P2, on `../Sib`:\n    (the code-writer gave no handover)\n"
                f"  P3, on `{PROJECT}`:\n") in prompt
        assert "P4" not in prompt
        assert ("  - P1: git diff a1..a2\n"
                f"  - P3, on `{PROJECT}`: merged with no range on record — "
                "find its commits in `git log`\n") in prompt
        assert "b1..b2" not in prompt and "other.txt" not in prompt
        assert "plan.md marks `keys.txt` never to print. Run" in prompt
        assert "listed as red: it listed none, so read them in its output." \
            in flat(prompt)
        assert "whole suites: none of them ran this one." in flat(prompt)
        # a suite broken wholesale is not listed whole
        many = [f"t{i}" for i in range(failed_tests.RERUN_TESTS_CAP + 3)]
        prompt = r._sweep_fixer_prompt(row, "main", None, many, 1,
                                       Path(tmp) / "v.json")
        assert "phase gates" not in prompt
        assert (f"`{many[-4]}` and 3 more, all in "
                f"{Path(tmp) / f't_{PROJECT}_failed-tests.txt'}.") in prompt
        assert many[-3] not in prompt
        r.state["phases"] = {}
        bare = r._sweep_fixer_prompt(row, "main", None, None, 1,
                                     Path(tmp) / "v.json")
        assert "  - (no phase of the slice landed in it)\n- The base" in bare
        assert BEFORE_UNKNOWN.format(base_branch="main") in bare


def test_the_slices_secret_data_reaches_the_sweeps_fixer_stubbed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC,
                                     phases=[("1", "One", PROJECT, True)])
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {"1": {"status": "merged", "target": PROJECT,
                                    **landed_in(repo, "a1", "a2")}}}
        r.fake_git.diff_files = "k8s/ca.yaml"
        r._redact = lambda text, base, head, root, pid=None: ("STUBBED", 2)
        out = Path(tmp) / "r1"
        out.mkdir()
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "log": str(out / "t.log")}
        prompt = r._sweep_fixer_prompt(row, "main", None, None, 4,
                                       Path(tmp) / "v.json")
        assert "STUBBED" in (out / "test_fixer_r4.diff").read_text()
        assert f"{out / 'test_fixer_r4.diff'} holds `git diff --stat`" \
            in flat(prompt)
        assert (f"[test-fixer] handed {out / 'test_fixer_r4.diff'}: 2 Secret "
                "data line(s) stubbed") in (slice_dir / "log.txt").read_text()


def test_the_sweeps_fixer_leaves_no_commit_on_the_base_it_did_not_settle():
    """Over real git: its commit, its edit and its new file are gone from the
    base branch the sweep ran on, and an ignored file stays."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        (repo / ".gitignore").write_text("cache/\n")
        (repo / "test_a.py").write_text("one\n")
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        head = sh(repo, "rev-parse", "HEAD")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        (repo / "test_a.py").write_text("two\n")
        sh(repo, "commit", "-qam", "a guess")
        (repo / "test_a.py").write_text("three\n")
        (repo / "new.py").write_text("x\n")
        (repo / "cache").mkdir()
        (repo / "cache" / "kept").write_text("x\n")
        fixer = r._check_fixer(None, repo, "main", head,
                               {"outcome": "issues", "summary": "a race"},
                               None, Path(tmp) / "v.json")
        assert (fixer["as"], fixer["taken_back"]) == ("issues", 1)
        assert sh(repo, "rev-parse", "main") == head
        assert sh(repo, "status", "--porcelain") == ""
        assert (repo / "test_a.py").read_text() == "one\n"
        assert (repo / "cache" / "kept").exists()
        # a `clean` off the base is none
        sh(repo, "checkout", "-qb", "elsewhere")
        (repo / "test_a.py").write_text("four\n")
        sh(repo, "commit", "-qam", "off the base")
        fixer = r._check_fixer(None, repo, "main", head,
                               {"outcome": "clean", "summary": "fixed"},
                               None, Path(tmp) / "v.json")
        assert fixer["as"] == "issues" and fixer["taken_back"] == 0
        assert "a fix off the branch the full test run was on is none" \
            in fixer["summary"]
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        assert "[test-fixer] it left " in (slice_dir / "log.txt").read_text()


def test_two_reds_of_one_sweep_have_a_round_each_and_one_sweep_after_them():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(),
                  sweep_fix("f2" * 20, "fixer2"), V["review_signoff"], *TAIL],
            target="frontend", components=split_components, suites={
                (name, where): [(1, [T_SORT])]
                for name in ("frontend", "backend")
                for where in ("sweep", "sweep alone")},
            touched=["frontend/a.ts"])
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert [(rec["component"], rec["head_before"])
                for rec in sweep_fixer_records(state)] == [
            ("frontend", "abc123"), ("backend", "fixer1")]
        assert state["sweep_runs"] == 2


def test_a_red_suite_has_its_fixer_whatever_its_re_run_came_to():
    """A re-run red again, one that passed, that timed out or ran nothing, and
    a row older than re-runs: a pass is no measurement (slice 039), and
    neither is any other. A row a ruling covers, a noted one and a green one
    are no red."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        taken = []
        r._fix_sweep_red = lambda n, row, rec: taken.append(
            row.get("rerun")) or {"as": "clean", "sweep": n}
        r.state = {}
        sweep = {"run": 1, "commits": {str(repo): "before-the-fix"}}
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red"}
        reruns = [{"outcome": "red"}, {"outcome": "green"},
                  {"outcome": "timeout"}, {"outcome": "nothing_ran"}, None]
        for rerun in reruns:
            assert red_run.course(
                r, sweep, {**row, "rerun": rerun}) == red_run.FIXED
        assert taken == reruns
        rows = [row] * 5
        outcomes = ["accepted", "waived", "noted", "green", "red"]
        r._ruled_rows = lambda *a: [(o, None) for o in outcomes]
        assert len(r._sweep_reds({"results": rows})) == 1


def test_a_flaky_red_has_the_same_round_and_its_fix_is_swept_again():
    """The driver's re-run passed: the fixer has the red all the same, told
    that the pass is no measurement, and its fix is swept as any."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites={(PROJECT, "sweep"): [(1, [T_RACE])],
                    (PROJECT, "sweep alone"): [(0, [])]})
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert (rec["as"], rec["round"], rec["tests"]) == ("clean", 1,
                                                           [T_RACE])
        assert state["selection_reds"][0]["fixer"] == "clean"
        assert rec["commits"] == reported(r.repo_root, "f1" * 20)
        assert state["sweep_runs"] == 2 and state["generation"] == 0
        assert not {"noted_reds", "red_phases"} & set(state)
        assert not json.loads((slice_dir / "close-out.json").read_text())[
            "entries"], "a settled flake asks for no card"
        assert ("went red, and " + SWEEP_AGAIN_PASSED + ".") \
            in flat(fixer_prompt(r))


def test_a_red_where_the_gates_do_not_select_has_its_fixer_too():
    """Every phase gate ran the whole suite there, and the red still goes to
    the test-fixer first: told nothing of a selection, and `selection_reds`,
    which judges the choice to select, holds nothing of it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            ("app.py",), config=rc(), loop=SelectingLoop, suites=SWEEP_RED,
            tree=None)
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert "selection_reds" not in state
        [rec] = sweep_fixer_records(state)
        assert (rec["as"], rec["sweep"], rec["tests"]) == ("clean", 1,
                                                           [T_SORT])
        assert state["sweep_runs"] == 2
        text = flat(fixer_prompt(r))
        assert f"The tests that run listed as red: `{T_SORT}`. - The" in text
        assert "phase gates" not in text


def test_a_red_of_the_whole_suite_alone_goes_to_the_test_fixer_first():
    """Reproduced by the whole re-run: the fixer is told that the tests pass
    alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites=suite_steps((1, [T_RACE]), again=[(1, [T_RACE])]))
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned][:3] == [
            "code-writer", "test-fixer", "code-reviewer"]
        assert load_state(slice_dir)["selection_reds"][0]["fixer"] == "clean"
        prompt = flat(fixer_prompt(r))
        assert "red again when the driver ran it once more on the same" \
            in prompt
        assert flat(f"`{T_RACE}` green alone.") in prompt
        assert flat(sweep_prompts.SWEEP_SUITE_ONLY.format(tests=f"`{T_RACE}`")) \
            in prompt


def test_the_sweeps_fixer_is_told_what_the_driver_ran_alone():
    """Where each test's red belongs, or that nothing placed it; how to run a
    list of their own; the runs' logs and lists."""
    base = {"sha": "base123", "log": "/s/t_rerun_base.log", "duration_s": 3}
    placed = [{"test": T_SORT, "tree": "red", "base": "red",
               "placed": "older"}]
    alone = [{"test": T_SORT, "tree": "red"}, {"test": T_RACE, "tree": "green"}]
    for tests, extra, said in (
            (placed, {"base": base},
             "1 test, which the driver ran again alone on the same tree and on "
             f"base123, the commit before the slice: `{T_SORT}` red on that "
             "commit: older than the slice by this measurement. "
             + sweep_prompts.SWEEP_MEASURED),
            (alone, {},
             f"2 tests, which the driver ran again alone on the same tree: "
             f"`{T_SORT}` red again; `{T_RACE}` green alone. "
             + sweep_prompts.SWEEP_NOT_PLACED.format(tests="them"))):
        with tempfile.TemporaryDirectory() as tmp:
            prompt, repo = told_of_a_sweep_row(tmp, {"rerun": {
                "outcome": "red", "log": "/s/t_rerun_tree.log",
                "duration_s": 3, "artifacts": [], "list": "/s/list.txt",
                "tests": tests, **extra}})
            assert (f" - The driver's measurement: `{APP_TEST}` went red "
                    f"in the full test run on {flat(said)} - "
                    "`DEV_RERUN_TESTS=<file> "
                    f"{APP_TEST}`, run from {repo}, runs only the tests "
                    "named in `<file>`, repeated on one process. The "
                    "driver's own list is /s/list.txt. A list of yours is "
                    "written the same way: one name a line, as that file "
                    "has them. ") in prompt
            assert "- the tests it listed as red: /s/list.txt " in prompt
            assert (f"/s/t_rerun_tree.log, its reds in /s/t_rerun_tree_"
                    f"{PROJECT}_failed-tests.txt") in prompt
            assert ("- the same tests on the commit before the slice, "
                    "base123: /s/t_rerun_base.log, its reds in "
                    f"/s/t_rerun_base_{PROJECT}_failed-tests.txt"
                    in prompt) is bool(extra)
            assert f"went red, and {SWEEP_AGAIN_LISTED}. " in prompt


def test_the_sweeps_fixer_is_told_what_the_suite_did_after_its_tests_passed():
    """The whole re-run after a list with no red: only a test red in both
    whole runs passes alone and fails in the suite; the others, and all where
    the re-run says nothing of them, nothing placed. The list is the fixer's
    to run either way, and what the re-run itself came to opens it."""
    tests = [{"test": name, "tree": "green", "placed": "suite_only"}
             for name in (T_SORT, T_OLD)]
    none = sweep_prompts.SWEEP_NOT_PLACED.format(tests="them")
    for outcome, reds, said in (
            ("red", [T_SORT, T_OLD],
             f"RED, `{T_SORT}`, `{T_OLD}` red in both whole runs. "
             + sweep_prompts.SWEEP_SUITE_ONLY.format(
                 tests=f"`{T_SORT}`, `{T_OLD}`")),
            ("red", ["new one", T_OLD],
             f"RED, `{T_OLD}` red in both whole runs; `{T_SORT}` red in the "
             "first only; `new one` red in the re-run only. "
             + sweep_prompts.SWEEP_SUITE_ONLY.format(tests=f"`{T_OLD}`") + " "
             + sweep_prompts.SWEEP_NOT_PLACED.format(
                 tests=f"`{T_SORT}`, `new one`")),
            ("red", ["new one"],
             f"RED, `{T_SORT}`, `{T_OLD}` red in the first only; `new one` "
             "red in the re-run only. " + none),
            ("red", None, "RED. " + none),
            ("green", [], "GREEN. " + none),
            ("timeout", None, "timed out. " + none)):
        with tempfile.TemporaryDirectory() as tmp:
            row = {"rerun": {
                "outcome": outcome, "log": "/s/t_rerun.log", "duration_s": 3,
                "reds": reds, "artifacts": [], "list": "/s/list.txt",
                "tests": tests,
                "alone": {"log": "/s/t_rerun_tree.log", "duration_s": 1}}}
            prompt, repo = told_of_a_sweep_row(tmp, row)
            again = (f", its reds in /s/t_rerun_{PROJECT}_failed-tests.txt"
                     if reds else "")
            assert (" - the full test run: /s/t.log - the tests it listed "
                    "as red: /s/list.txt - those tests alone, none red "
                    "again: /s/t_rerun_tree.log - its re-run "
                    f"({red_measurement.rerun_mark(row)}): /s/t_rerun.log{again}"
                    f" - The driver's measurement: `{APP_TEST}` went red "
                    "in the full test run on 2 tests, which the driver ran again "
                    f"alone on the same tree: `{T_SORT}`, `{T_OLD}` green "
                    f"alone. The whole suite then ran again: {said} - "
                    f"`DEV_RERUN_TESTS=<file> {APP_TEST}`, run from {repo}"
                    ", runs only") in prompt, (outcome, reds)
            assert "The driver's own list is /s/list.txt." in prompt
            opens = {"red": SWEEP_AGAIN_WHOLE,
                     "green": SWEEP_AGAIN_PASSED,
                     "timeout": SWEEP_AGAIN_UNREAD.format(
                         mark=red_measurement.rerun_mark(row))}[outcome]
            assert f"went red, and {opens}. " in prompt


def test_a_test_fixers_round_takes_nobody_elses_commit_back():
    """An `issues` leaves no commit of its own on the base, which are those
    its verdict reports. One made beside them has a branch before the base goes
    back, and so has everything where the verdict reports none."""
    for lists in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, _, sib, _ = tail_world(tmp)

            def works(loop, sib=sib, lists=lists):
                mine = commit_file(sib, "test.yaml", "a try\n", "a try")
                commit_file(sib, "values.yaml", "by hand\n", "by hand")
                return [mine] if lists else []

            rec = fixer_in(sib, slice_dir, works)
            assert (rec["as"], rec["taken_back"]) == ("issues", 2)
            assert real_log(sib) == ["init"]
            [row], [event] = put_asides(slice_dir)
            assert [c["subject"] for c in row["commits"]] == [
                *([] if lists else ["a try"]), "by hand"]
            assert real_log(sib, "aside/074-test-fixer")[0] == "by hand"
            # for whatever reports the round to say
            assert event is None and "`aside/074-test-fixer`" in rec["summary"]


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
