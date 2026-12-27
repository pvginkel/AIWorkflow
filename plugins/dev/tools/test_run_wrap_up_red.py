"""Tests for run_wrap_up_red.py: whose a red under the wrap-up's gate is, by the run without its
commits, by the lists of red tests and by what the full test run noted; and the entry on it.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_wrap_up_red.py` or via pytest.
"""

import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import close_out_slices  # noqa: E402
import close_out_store  # noqa: E402
import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import loop_errors  # noqa: E402
from testkit_doc_gate import (  # noqa: E402
    BACK,
    FRONT,
    OF_BOTH,
    doc_gate,
    gate_record,
    in_the_split,
    log_of,
    selecting_tail,
    suite_greens,
)
from testkit_driver import PROJECT, RunLoop  # noqa: E402
from testkit_gate import APP_TEST, COVERAGE_BAR  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import ScriptedLoop, run_to_exit  # noqa: E402
from testkit_script import FIXER_UNPLACED  # noqa: E402
from testkit_slice import (  # noqa: E402
    DOC_SELECTING_RC,
    T_OLD,
    T_RACE,
    T_SORT,
    entries_in_full,
    flat,
    kc_said,
    load_state,
    plant_waiting,
    pytest_red,
    rc,
    sibling_phase_slice,
    the_one_entry,
)
from testkit_sweep import verbs  # noqa: E402
from testkit_wrap_up import (  # noqa: E402
    SW1,
    W1,
    WRAP,
    WRAP_DONE,
    left_out_event,
    main_of,
    wrap_script,
    wrap_up_branches,
    wrap_up_fixes,
    wrap_up_gated,
)

# -- the wrap-up's gate over a selection (AIWF-345) ---------------------------

OF_BASE = ["frontend/App.tsx"]


def noted_red(r, repo, component, listed=None, printed=""):
    """The red the full test run noted for a suite: the tests its run listed,
    None where it left no list, and what it printed."""
    log = r.slice_dir / f"noted_{Path(repo).name}_{component}.log"
    log.write_text(printed)
    if listed is not None:
        failed_tests.failed_tests_path(log, component).write_text(
            "".join(f"{test}\n" for test in listed))
    r.state["noted_reds"] = [{
        "repo": str(repo), "component": component, "sweep": 1, "head": "h1",
        "entry": "B9", "logs": [str(log)]}]


def test_the_run_without_the_wrap_ups_commits_selects_by_the_paths_of_both():
    """Its green has to say that the tests that were red with them are green
    without them, so it runs live, over its own tree's paths and the red
    run's, though an earlier selection was green on that very tree."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={("frontend", "gate"): [
            (0, []), (1, [T_SORT]), (1, [T_SORT]), (0, [])]})
        wrap_up_branches(repo)
        wu = gate_record(r)
        assert doc_gate(r, wu) == (True, verbs("frontend"))
        assert wu["selected_greens"][FRONT]["run"] == "doc-gate r1"
        assert wrap_up_gated(r, wu) == (
            f"`{FRONT}` in repo is red with its commits on two runs, and is "
            f"green without them (output in {r.slice_dir}/doc_gate_r3.log)")
        assert r.selections == [
            ("frontend", "gate", (paths, []))
            for paths in (OF_BASE, OF_BOTH, OF_BOTH, OF_BOTH)]
        row = r.state["history"][-1]
        assert (row["role"], row["outcome"], row["without"], row["repo"]) == (
            "wrap-up-gate", "green", FRONT, str(repo))
        # its green stands for no other gate
        assert wu["selected_greens"][FRONT]["run"] == "doc-gate r1"
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        # the red is the wrap-up's here, and nothing of it is measured
        assert r.base_runs == [] and "measurements" not in wu
        # one red with its commits and then green: no run without them
        r.suites[("frontend", "gate")] = [(1, [T_SORT]), (0, [])]
        wu["selected_greens"].clear()
        assert wrap_up_gated(r, wu) is None
        assert r.state["history"][-1]["role"] == "doc-gate"


def test_a_red_without_the_wrap_ups_commits_too_is_passed_over():
    """Red over the paths of both on the base as well, with a list of the
    failing tests or none: the base's, and the gate goes on to the suite
    behind it."""
    for names in (None, [T_SORT]):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites={
                ("frontend", "gate"): [(1, names)] * 3})
            wrap_up_branches(repo)
            wu = gate_record(r)
            assert wrap_up_gated(r, wu) is None
            assert r.selections == [
                ("frontend", "gate", (OF_BOTH, []))] * 3 + [
                ("backend", "gate", (OF_BOTH, []))]
            bare = str(r.slice_dir / "wrap_up_gate_r1.log")
            assert wu["base_reds"] == [{
                "repo": str(repo), "cmd": FRONT, "tests": names,
                "head": sh(repo, "rev-parse", "main"), "moved": [str(repo)],
                "logs": [
                    str(r.slice_dir / "doc_gate_r1.log"),
                    str(r.slice_dir / "doc_gate_r2.log"), bare]}]
            row = r.state["history"][-1]
            assert (row["role"], row["outcome"], row["older"]) == (
                "doc-gate", "green", {FRONT: bare})
            assert (f"$ {FRONT} → not run: its red is not these commits' "
                    f"({bare})\n") in (
                        r.slice_dir / "doc_gate_r3.log").read_text()
            assert r.base_runs == [] and "measurements" not in wu


def test_a_lint_the_base_fails_too_is_passed_over_as_a_suite_is():
    """It has no list of tests, and its selection is none: run live on the
    base, and in the report as the lint it is."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, reds=["backend lint"])
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        wu = gate_record(r)
        noted_red(r, repo, "backend")
        assert wrap_up_gated(r, wu) is None
        assert [name for name, _ in r.doc_runs] == [
            "frontend lint", *["backend lint"] * 3, "frontend build",
            "backend build", "frontend test", "backend test"]
        [red] = wu["base_reds"]
        assert (red["cmd"], red["tests"]) == (
            "kc project lint --project backend", None)
        assert "noted" not in red, "the suite's note is no word on its lint"
        r._report_base_red(red)
        r._report_base_red(red)
        entry, route = the_one_entry(r.slice_dir)
        assert route == "card:author"
        assert entry["headline"] == (
            "repo/backend's lint was red under the wrap-up's gate, and "
            "without the wrap-up's commits too")


# -- a red held against the run without the wrap-up's commits -----------------

def test_a_red_the_base_has_too_is_a_card_request_and_the_wrap_up_lands():
    """Red twice with the wrap-up's commits and once without them, in the
    primary and in a sibling: each gate goes on past the command, and the
    report names the suite, once, with the three logs."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False] * 3, doc_gates=[False] * 2,
                         bare_gates=[False])
        assert run_to_exit(r) == 0
        assert r.doc_gate_calls == [False, False, True]
        # the sibling's one component is passed over: nothing left to run
        assert len(r.wrap_gate_calls) == 3
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        assert not left_out_event(slice_dir)
        state = load_state(slice_dir)
        wu = state["wrap_up"]
        assert wu["outcome"] == "landed"
        # the full test run was made on those very bases: it stands
        assert state["sweep_runs"] == 1
        logs = {"Sibling": [f"wrap_up_gate_r{n}.log" for n in (1, 2, 3)],
                "repo": ["doc_gate_r1.log", "doc_gate_r2.log",
                         "wrap_up_gate_r5.log"]}
        assert [(Path(red["repo"]).name, red["cmd"],
                 [Path(log).name for log in red["logs"]])
                for red in wu["base_reds"]] == [
            (name, APP_TEST, logs[name]) for name in ("Sibling", "repo")]
        store = json.loads((slice_dir / "close-out.json").read_text())
        defects = [e for e in store["entries"] if e["kind"] == "defect"
                   and e["id"] != "B1"]
        assert [e["headline"] for e in defects] == [
            f"{name}/{PROJECT}'s test was red under the wrap-up's gate, and "
            "without the wrap-up's commits too" for name in logs]
        for entry, name in zip(defects, logs, strict=True):
            assert close_out_routes.route(entry, close_out_slices.touched_repos(
                slice_dir))[0] == "card:author"
            assert entry["proposal"].startswith(
                f"card: make {name}/{PROJECT}'s test pass every time")
            assert ("The full test run before it did not leave this red, so "
                    "it is a flake, or something in the environment went "
                    "wrong since.") in flat("\n".join(entry["body"]))
            for log in logs[name]:
                assert str(slice_dir / log) in "\n".join(entry["body"])
        assert (f"[wrap-up] `{APP_TEST}` in repo is red without its commits "
                f"too ({slice_dir / 'wrap_up_gate_r5.log'}) — the base's red, "
                "and the wrap-up is not left out over it") \
            in (slice_dir / "log.txt").read_text()


def test_a_suite_the_full_run_noted_keeps_no_wrap_up_out_and_has_one_entry():
    """In the primary repo and in a sibling: red with the wrap-up's commits
    and without them, as the full test run left it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        script = wrap_script(repo, sib)
        r = ScriptedLoop(
            slice_dir, [script[0], FIXER_UNPLACED, FIXER_UNPLACED,
                        *script[1:]], repo_root=repo,
            sweep_reds={(PROJECT, "test")},
            wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
            wrap_gates=[False] * 3, doc_gates=[False] * 2, bare_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        noted = {Path(rec["repo"]).name: rec["entry"]
                 for rec in state["noted_reds"]}
        assert sorted(noted) == ["Sibling", "repo"]
        assert state["wrap_up"]["outcome"] == "landed"
        assert len(state["wrap_up"]["base_reds"]) == 2
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert {e["id"] for e in store["entries"] if e["kind"] == "defect"} \
            == {"B1", *noted.values()}
        for name in noted:
            assert (f"[wrap-up] {name}/{PROJECT}'s red is the one the full "
                    "test run noted — no second entry") \
                in (slice_dir / "log.txt").read_text()


def test_a_base_red_is_entered_also_where_the_wrap_up_is_left_out():
    """For another red, its own in the primary repo: the store goes back, and
    the sibling's red, the base's, is in the report all the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False] * 3, doc_gates=[False] * 2)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert f"`{APP_TEST}` in repo is red with its commits" \
            in left_out_event(slice_dir)[0]["headline"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]
                if e["kind"] == "defect" and e["id"] != "B1"] == [
            f"Sibling/{PROJECT}'s test was red under the wrap-up's gate, and "
            "without the wrap-up's commits too"]


def past_the_gates_time():
    raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)


def wrap_up_judged(tmp, runs, config=None, primary=True, prints=(),
                   noted=None):
    """The wrap-up's gate over a backend suite that goes as `runs` do, two
    with its commits and one without them, each printing its text of `prints`,
    behind a frontend's that says what it counted: (the loop, the repo, the
    wrap-up's record, why it was left out, None where it was not). `noted` is
    the red the full test run noted there, as `noted_red` is given it, and
    under `of` the name of the repo it is of, where that is another."""
    r, repo = selecting_tail(tmp, config or rc(), suites={
        ("backend", "gate"): list(runs)})
    wrap_up_branches(repo)
    if not primary:     # `repo` stands for a sibling
        r.repo_root = Path(tmp) / "primary"
        r._wrap_up_gate_exec = types.MethodType(RunLoop._wrap_up_gate_exec, r)
    texts, real = list(prints), r._runs

    def printing(where, argv, cwd, log_file, env):
        rc_ = real(where, argv, cwd, log_file, env)
        if argv[2:] == ["test", "--project", "frontend"]:
            log_file.write(kc_said("frontend", "  OK  ",
                                   "==== 88 passed in 80.1s ===="))
        elif argv[2] == "test" and texts:
            log_file.write(texts.pop(0))
        return rc_

    r._runs = printing
    wu, reason = gate_record(r), None
    if noted is not None:
        noted = dict(noted)
        noted_red(r, repo.with_name(noted.pop("of", repo.name)), "backend",
                  **noted)
    try:
        with in_the_split(r):
            r._wrap_up_gate(wu, repo, WRAP, "main")
    except loop_errors.WrapUpLeftOut as e:
        reason = e.reason
    # live on the base, though the sweep's green on its tree stands for any
    # other gate there
    assert [c for c, *_ in r.test_runs].count("backend") == 3
    assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    return r, repo, wu, reason


EVERY_GATE = ((rc(), True), (DOC_SELECTING_RC, True), (rc(), False))


def test_a_test_red_only_with_the_wrap_ups_commits_leaves_it_out():
    """The suite is red without them too, and that alone says nothing: the
    base's run has to show the very red as its own. By the lists, a test red
    both times with the commits is red there; where a run left no list, the
    two are held against that run as a phase gate's are against the merge
    base's. A run there that stopped before its list, or ran out of time,
    measured nothing."""
    passed = f"and without them `{T_SORT}` passed"
    nothing = "and the run without them {}, so nothing shows it as older"
    red = "is red with its commits on two runs, "
    for runs, why in (
            ([(1, [T_SORT, T_OLD]), (1, [T_OLD, T_SORT]), (1, [T_OLD])],
             red + passed),
            # they broke a test, and the base's run stopped before its list
            ([(1, [T_SORT])] * 2 + [(1, None)],
             red + nothing.format("listed no failing test")),
            ([(1, [T_SORT])] * 2 + [past_the_gates_time],
             red + nothing.format("timed out")),
            # they broke the suite before its first test; the base's has an
            # older red
            ([(1, None)] * 2 + [(1, [T_OLD])],
             red + nothing.format("went red on other tests")),
            ([(1, None), (1, [T_SORT]), (1, [T_OLD])],
             red + nothing.format("went red on other tests")),
            ([(1, [T_SORT]), (1, None), (1, None)],
             red + nothing.format("went red without a sign that it ran a "
                                  "test")),
            # one symptom with them and another without
            ([past_the_gates_time] * 2 + [(1, [T_OLD])],
             "timed out with its commits on two runs, "
             + nothing.format("went red in its time")),
            ([(1, [T_SORT]), past_the_gates_time, past_the_gates_time],
             "went red and timed out with its commits, "
             + nothing.format("timed out")),
            # a red the base shows as its own, beside a flake in the first
            # run, in the second or in each
            ([(1, [T_SORT, T_OLD]), (1, [T_OLD]), (1, [T_OLD, T_RACE])], None),
            ([(1, [T_OLD]), (1, [T_OLD, T_SORT]), (1, [T_OLD])], None),
            ([(1, [T_OLD, T_RACE]), (1, [T_OLD, T_SORT]), (1, [T_OLD])], None),
            ([(1, None)] * 3, None), ([past_the_gates_time] * 3, None)):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(tmp, runs, config,
                                                     primary)
                logs = r.slice_dir
                last = logs / (("doc_gate" if primary else "wrap_up_gate")
                               + "_r2.log")
                bare = logs / f"wrap_up_gate_r{1 if primary else 3}.log"
                if why is None:
                    assert reason is None, reason
                    [base] = wu["base_reds"]
                    assert "flaky" not in base
                    assert base["tests"] == (
                        runs[-1][1] if isinstance(runs[-1], tuple) else None)
                    continue
                assert reason == (f"`{BACK}` in repo {why} (output in {last} "
                                  f"and {bare})")
                assert "base_reds" not in wu


def test_a_red_no_test_had_twice_with_the_wrap_ups_commits_is_nobodys():
    """PilotApp slice 084's: two runs red on two flakes. The commits stay
    whatever the run without them came to, and the report asks for the suite's
    card."""
    for bare in ((0, []), (1, [T_OLD]), (1, None), past_the_gates_time):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(
                    tmp, [(1, [T_SORT]), (1, [T_RACE]), bare], config, primary)
                assert reason is None, reason
                [red] = wu["base_reds"]
                assert red["flaky"] == [[T_SORT], [T_RACE]]
                assert (f"[wrap-up] `{BACK}` in repo went red on other tests "
                        "each time with its commits, and on none twice ("
                        f"{red['logs'][-1]} is the run without them) — "
                        "nobody's red, and the wrap-up is not left out over it"
                        ) in log_of(r)
                close_out_store.init_report(r.slice_dir)
                # a fix phase moved the base since: a flake is one all the same
                r._wrap_up_decide(wu, "landed")
                assert "red_since" not in r.state["gate_sweep"]
                entry, route = the_one_entry(r.slice_dir)
                assert route == "card:author"
                assert entry["headline"] == (
                    "repo/backend's test was red under the wrap-up's gate, on "
                    "other tests each time")
                said = flat("\n".join(entry["body"]))
                assert flat(
                    f"first on `{T_SORT}`, then on `{T_RACE}`. No test was red "
                    "in both runs, so the red is not the wrap-up's, and those "
                    "tests are flaky.") in said
                assert (f"Red without the commits: `{T_OLD}`." in said) \
                    is (bare == (1, [T_OLD]))


def test_without_a_list_the_runners_summary_says_whose_a_red_is():
    """The names its runner prints, whole from kc's file of the output: kc's
    own lines are the last few alone, the same in every run here. Each of the
    two runs with the commits has to be the base's red."""
    def printed(tmp, names):
        full = Path(tmp) / f"full-{len(list(Path(tmp).glob('full-*')))}.log"
        said = pytest_red(*names) if names else COVERAGE_BAR
        full.write_text("\n".join(said) + "\n")
        last = [f"    FAILED {T_OLD} - assert 0\n"] if names else []
        return (f"backend: uv run pytest    [FAILED]\n{''.join(last)}"
                f"    {said[-1]}\nfull output: {full}\n")

    both, bar = [T_SORT, T_OLD], None
    for lists, prints, broke in (
            # one of them red on its coverage bar alone, which names none
            ([None] * 3, ([T_SORT], [T_SORT], bar), True),
            ([None] * 3, (bar, bar, [T_OLD]), True),
            ([None] * 3, (bar, bar, bar), False),
            ([None] * 3, (both, both, [T_OLD]), True),
            ([None] * 3, (both, both, both), False),
            ([None, [T_SORT], [T_OLD]], ([T_OLD], [T_SORT], [T_OLD]), True)):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                *_, wu, reason = wrap_up_judged(
                    tmp, [(1, names) for names in lists], config, primary,
                    prints=[printed(tmp, names) for names in prints])
                assert (reason is not None) is broke, reason
                assert ("base_reds" in wu) is not broke
                assert not broke or ("the run without them went red on other "
                                     "tests") in reason


def test_a_test_the_full_run_noted_is_nobodys_under_the_wrap_ups_gate():
    """A flake of that run's, red twice with the commits and green once
    without them, is no work of theirs: it has its entry, and has no full run
    made again. A test beside it that they alone turned red still leaves them
    out; one the base has too gets an entry for itself. A note that names no
    test spares none: nothing says that the red is that one."""
    def printed(*names):
        return kc_said("backend", "FAILED", *pytest_red(*names))

    red, green = (1, [T_RACE]), (0, [])
    both = (1, [T_RACE, T_SORT])
    unlisted = [(1, None), (1, None), (0, None)]
    summed_up = [printed(T_SORT)] * 2 + [""]
    for runs, noted, prints, comes in (
            ([red, red, green], {"listed": [T_RACE]}, (), "noted"),
            ([red, red, red], {"listed": [T_RACE, T_OLD]}, (), "noted"),
            ([red, red, past_the_gates_time], {"listed": [T_RACE]}, (),
             "entered"),
            ([both, both, (1, [T_SORT])], {"listed": [T_RACE]}, (), "entered"),
            ([red, (1, [T_OLD]), green], {"listed": [T_RACE, T_OLD]}, (),
             "noted"),
            ([red, (1, [T_OLD]), green], {"listed": [T_RACE]}, (), "flaky"),
            ([both, both, green], {"listed": [T_RACE]}, (), "left out"),
            ([both, both, (1, [T_RACE])], {"listed": [T_RACE]}, (),
             "left out"),
            ([red, red, green], {"of": "Other", "listed": [T_RACE]}, (),
             "left out"),
            # by its runner's names, in a project that lists none
            (unlisted, {"printed": printed(T_SORT)}, summed_up, "noted"),
            (unlisted, {"printed": printed(T_OLD)}, summed_up, "left out"),
            (unlisted, {}, summed_up, "left out"),
            (unlisted, {}, (), "left out"),
            # a hang is no red that run noted, which stops on its own
            ([past_the_gates_time] * 3, {}, (), "entered")):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(tmp, runs, config,
                                                     primary, prints, noted)
                assert (reason is not None) is (comes == "left out"), reason
                if reason:
                    assert "base_reds" not in wu
                    continue
                [base] = wu["base_reds"]
                assert base.get("noted", False) is (comes == "noted")
                close_out_store.init_report(r.slice_dir)
                r._wrap_up_decide(wu, "landed")
                # a fix phase moved the base since
                owed = "red_since" in r.state["gate_sweep"]
                assert owed is (comes == "entered")
                if comes == "noted":
                    assert ("[wrap-up] repo/backend's red is the one the full "
                            "test run noted — no second entry") in log_of(r)
                if comes != "flaky":
                    assert entries_in_full(r.slice_dir) == ""


def test_a_red_on_another_test_of_a_noted_suite_has_an_entry_of_its_own():
    """That run's note is on record for one test, and the base is red on
    another: one entry more, which names that one alone."""
    said = "Red without the commits: `{}`."
    for noted, runs, prints, named in (
            ({"listed": [T_RACE]}, [(1, [T_RACE, T_OLD])] * 3, (), T_OLD),
            ({"printed": kc_said("backend", "FAILED", *pytest_red(T_SORT))},
             [(1, None)] * 3, [kc_said("backend", "FAILED", *pytest_red(
                 T_SORT, T_OLD))] * 3, T_OLD)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo, wu, reason = wrap_up_judged(tmp, runs, prints=prints,
                                                 noted=noted)
            assert reason is None, reason
            [red] = wu["base_reds"]
            assert "noted" not in red
            close_out_store.init_report(r.slice_dir)
            red.pop("moved", None)  # as on the commit that run was made on
            r._wrap_up_decide(wu, "landed")
            entry, route = the_one_entry(r.slice_dir)
            assert route == "card:author"
            body = flat("\n".join(entry["body"]))
            assert said.format(named) in body
            assert ("What the full test run noted of this suite has an entry "
                    "of its own.") in body
            assert T_RACE not in body and T_SORT not in body


def test_a_red_the_base_has_too_hides_no_red_of_the_wrap_ups_behind_it():
    """Two components changed in one repo: the first's suite is red without
    the commits too, the second's by them alone."""
    for config, primary in EVERY_GATE:
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config, suites={
                ("frontend", "gate"): [(1, [T_OLD])] * 3,
                ("backend", "gate"): [(1, [T_SORT])] * 2 + [(0, [])]})
            wrap_up_branches(repo)
            if not primary:
                r.repo_root = Path(tmp) / "primary"
                r._wrap_up_gate_exec = types.MethodType(
                    RunLoop._wrap_up_gate_exec, r)
            wu = gate_record(r)
            try:
                with in_the_split(r):
                    r._wrap_up_gate(wu, repo, WRAP, "main")
                raise AssertionError("it landed")
            except loop_errors.WrapUpLeftOut as e:
                assert e.reason.startswith(
                    f"`{BACK}` in repo is red with its commits on two runs, "
                    "and is green without them (")
            assert [red["cmd"] for red in wu["base_reds"]] == [FRONT]


def test_what_a_run_past_its_time_listed_says_nothing_of_the_red():
    """Two runs with the commits hang, a flake listed before each does, and
    another each time: that is a hang of theirs and no two flakes."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, rc())
        wrap_up_branches(repo)
        flakes = [T_SORT, T_RACE]

        def runs(where, argv, cwd, log_file, env):
            if argv[2:] != ["test", "--project", "backend"] or sh(
                    repo, "rev-parse", "--abbrev-ref", "HEAD") != WRAP:
                return 0
            Path(env[failed_tests.FAILED_TESTS_ENV]).write_text(
                f"{flakes.pop(0)}\n")
            past_the_gates_time()

        r._runs = runs
        reason = wrap_up_gated(r, gate_record(r))
        assert not flakes and reason.startswith(
            f"`{BACK}` in repo timed out with its commits on two runs, and is "
            "green without them (")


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
