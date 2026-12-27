"""Tests for delivery_gate.py: the gate before a push over each repo's components, and the road of
its red.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_gate.py` or via pytest.
"""

import contextlib
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import close_out_store  # noqa: E402
import delivery_gate  # noqa: E402
import delivery_rounds  # noqa: E402
import failed_tests  # noqa: E402
import kc_environment  # noqa: E402
import loop_git  # noqa: E402
import red_run  # noqa: E402
from testkit_delivery import (  # noqa: E402
    APP_TEST,
    FOLLOW,
    T1,
    T2,
    BuildLoop,
    GatingLoop,
    door,
    entries,
    fixer,
    fixes,
    lists_red,
    prompts,
    quiet,
)
from testkit_driver import patched  # noqa: E402
from testkit_git import edit, local_commit, sh  # noqa: E402
from testkit_slice import DOC_SELECTING_RC, flat, kc_lists, the_one_entry  # noqa: E402


def test_a_gates_red_goes_to_the_fixer_once_a_round_and_then_to_the_operator():
    for verdict, effect in (("issues", None), ("clean", fixes())):
        with door(script=[fixer(verdict, "in_slice", effect)],
                  delivery_gates=[False, False], ahead=("App",)) as d:
            bail = d.stops("red_question")
            assert d.r.did.count("test-fixer") == 1
            assert not d.rows
            ask = bail.asks[0]
            assert ask["recommend"] == "Fix it in a phase"
            assert "The test-fixer took it, and it is not settled" \
                in ask["body"]
            assert "What the phase did" not in ask["body"]
            assert "its push with it" in ask["options"][1]["line"]
            [prompt] = prompts(d.r, "test-fixer")
            said = flat(prompt)
            assert "The driver's gate right before slice 074_test_slice's " \
                "push is red on one suite" in said
            assert "stops the run: the operator is asked" in said
            # answered with no ruling: one phase, whatever a run comes to now
            r = d.again()
            assert d.deliver() is True and not r.script
            assert r.did == [], "a green gate would drop the answer"
            [rec] = r.state["red_phases"].values()
            assert rec["sweep"] == "Delivery r1's gate" and rec["appended"]


def test_a_fixer_blocked_on_a_gates_red_that_passes_again_holds_nothing_up():
    """The gate runs once more on the same tree, where nothing had it do so,
    and its green is the slice's: the push goes out, with the event."""
    with door(script=[fixer("blocked", summary="port 5432 is taken")],
              delivery_gates=[False, True], ahead=("App",)) as d:
        assert d.deliver() is False and d.out(d.app)
        assert d.r.did[:3] == ["gate App", "test-fixer", "gate App"]
        [rec] = [rec for rec in d.r.state["base_dispatches"]
                 if rec["role"] == "test-fixer"]
        assert (rec["outcome"], rec["as"]) == ("blocked", "issues")
        assert "red_question" not in d.r.state
        [event] = entries(d, "was blocked on")
        assert event["kind"] == "event"
        assert event["headline"] == (
            "The test-fixer was blocked on App/app's red in Delivery r1's gate, "
            "which then passed, and the run went on")
        assert "port 5432 is taken" in flat("\n".join(event["body"]))
        # nobody works the report after the wrap-up: it is the operator's
        assert close_out_routes.route(event)[0] == "card:author"


def test_the_hold_is_read_again_behind_a_blocked_fixer_too():
    """The session entered what the push must not carry, and the gate passed
    without it: that push went out (L10 of the last review)."""
    def enters(loop):
        close_out_store.append_entry(
            loop.slice_dir, "defect", "A password stands in a commit", "x",
            consequence="a stranger reads it", provenance="read — test-fixer",
            by="test-fixer", due="push", labels={
                "trigger": "ordinary-condition", "impact": "broken",
                "signal": "silent", "fix": "design", "area": "plain",
                "repo": "App"})
    for outcome, gates in (("blocked", [False, True]), ("clean", [False])):
        with door(script=[(*fixer(outcome), enters)], delivery_gates=gates,
                  ahead=("App",)) as d:
            if outcome == "clean":
                d.r.script = [(*fixer(outcome), lambda loop: (
                    enters(loop), fixes()(loop)))]
            d.stops("owed_hold")
            assert not d.out(d.app), outcome


def test_a_fixer_blocked_on_a_gates_red_that_stands_stops_the_run():
    """Red again on the second run, or in the measurement's already, which has
    the gate run no third time."""
    alone = {"older": False, "passed": False, "regate": None, "red": APP_TEST,
             "text": "red alone too",
             "tests": [{"test": T1, "tree": "red", "base": "green"}]}
    whole = {**alone, "tests": None, "regate": "red"}
    for measured, runs in ((None, 2), (alone, 1), (whole, 1)):
        with door(script=[fixer("blocked")], delivery_gates=[False] * 2,
                  ahead=("App",)) as d:
            d.r._measure_doc_red = lambda ds, log, m=measured, **gate: m
            bail = d.stops("blocked", question=False)
            assert "App/app" in bail.details
            assert d.r.did == ["gate App", "test-fixer", "gate App"][:runs + 1]
            assert not d.rows and entries(d) == []
            # what blocked it put right, the red has its round again
            d.r._measure_doc_red = lambda ds, log, **gate: None
            r = d.again([fixer("clean", effect=fixes())],
                        delivery_gates=[False])
            assert d.deliver() is False and not r.script and d.out(d.app)


def test_a_second_run_that_stops_on_another_command_says_what_it_came_to():
    """The gate is fail-fast: of a suite it never reached it says nothing."""
    for reached in (True, False):
        with door(delivery_gates=[False], ahead=("App",)) as d:
            rnd = delivery_rounds._open_round(d.r)
            row = delivery_gate._gate_row(d.r, rnd, d.app, APP_TEST,
                                          d.slice_dir / "gate.log")
            d.r._save_state()
            d.r.gate_cmd = "kc project test --project web"
            if reached:
                tree = d.r._tree_now(d.app)
                d.r._note_greens(d.app, tree, [(APP_TEST.split(), "green",
                                                "/logs/gate")], "gate r2")
            assert quiet(lambda r=d.r, rnd=rnd, row=row:
                         delivery_gate._passes(r, rnd, row)) is reached


def test_a_red_the_gate_measured_as_passing_is_not_run_a_third_time():
    passed = {"older": False, "passed": True, "regate": "green", "tests": None,
              "red": APP_TEST, "text": "green on the gate's second run"}
    with door(script=[fixer("blocked")], delivery_gates=[False],
              ahead=("App",)) as d:
        d.r._measure_doc_red = lambda ds, log, **gate: passed
        assert d.deliver() is False and d.out(d.app)
        # the gate goes on from there, with nothing asked of it once more
        assert "the gate runs once more" not in (
            d.slice_dir / "log.txt").read_text()
        assert len(entries(d, "was blocked on")) == 1


def test_a_suite_that_had_its_phase_is_asked_about_though_its_fixer_was_blocked():
    with door(script=[fixer("blocked")], delivery_gates=[False, True],
              ahead=("App",)) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": "app",
                      "verb": "test"}]}}
        bail = d.stops("red_question")
        [ask] = bail.asks
        assert "P8 was appended for it" in ask["body"]
        assert entries(d, "was blocked on") == []
        # and as what it is, red once and green on the gate's second run
        assert ask["headline"].endswith("app test red now and then")
        assert "passed when the gate ran again on the same tree" in ask["body"]
        assert "fails on the slice's tree" not in ask["body"]
        assert ask["recommend"] == "Go on"
        assert "green on a second run of the same tree" in flat(bail.details)


def test_a_red_its_blocked_fixer_places_in_the_slice_is_the_operators():
    """The suite passed on the second run, and the slice went out: nothing
    outside it was the cause (blocking 3 of the review of W6b)."""
    said = "red 3 of 5 here, 0 of 5 before the slice: its new cache is shared"
    with door(script=[fixer("blocked", "in_slice", summary=said)],
              delivery_gates=[False, True], ahead=("App",)) as d:
        [ask] = d.stops("red_question").asks
        assert not d.rows and entries(d, "was blocked on") == []
        assert ask["headline"].endswith("app test red now and then")
        body = flat(ask["body"])
        for words in ("passed when the gate ran again on the same tree",
                      "was blocked, and places the red in the slice", said):
            assert words in body, words
        assert "fails on the slice's tree" not in body
        assert ask["recommend"] == "Fix it in a phase"
        # answered with no ruling: that phase, though the gate is green now
        r = d.again()
        assert d.deliver() is True and r.did == []
        [rec] = r.state["red_phases"].values()
        assert rec["target"] == "app" and rec["appended"]


def test_a_kill_behind_a_blocked_fixer_loses_neither_its_second_run_nor_the_event():
    """The driver dies between the fixer's verdict and what it makes of it."""
    with door(script=[fixer("blocked")], delivery_gates=[False],
              ahead=("App",)) as d:
        def dies(*args, **kw):
            raise KeyboardInterrupt
        d.r._check_fixer = dies
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        (d.slice_dir / "test_fixer_result_r1.json").write_text(json.dumps(
            {"outcome": "blocked", "summary": "port 5432 is taken"}))
        r = d.again(delivery_gates=[True])
        quiet(r._finish_delivery_fixer)
        assert r.did == ["gate App"], "its second run"
        assert len(entries(d, "was blocked on")) == 1
        assert d.deliver() is False and d.out(d.app)
        assert "test-fixer" not in r.did
        assert len(entries(d, "was blocked on")) == 1


def test_an_answer_holds_for_the_tree_it_was_asked_on_and_a_ruling_is_one():
    """A fix of the operator's own, and `Go on`: neither has a phase."""
    for ruled in (False, True):
        with door(script=[fixer("issues", "in_slice")],
                  delivery_gates=[False], ahead=("App",)) as d:
            d.stops("red_question")
            plan = d.slice_dir / "plan.md"
            if ruled:
                plan.write_text(plan.read_text().replace(
                    "## Phases\n", "## Driver rulings\n\n- accept app test — "
                                   "go on\n\n## Phases\n"))
            else:
                local_commit(d.app, "src/by_hand.py")
            r = d.again()
            assert d.deliver() is False and d.out(d.app)
            assert "red_phases" not in r.state
            assert "red_question" not in r.state


def test_a_gates_lint_or_build_and_a_shared_repos_suite_get_a_phase():
    for cmd, shared in (("kc project lint --project app", False),
                        ("kc project build --project app", False),
                        (APP_TEST, True)):
        with door(delivery_gates=[True, False], ahead=("Deploy",)) as d:
            d.r.gate_cmd = cmd
            d.r._is_shared = lambda root, d=d, shared=shared: (
                shared and Path(root) == d.deploy)
            assert d.deliver() is True and not d.r.spawned
            [(pid, rec)] = d.r.state["red_phases"].items()
            assert rec["target"] == "../Deploy"
            # red again once that phase merged: the operator's, not a second
            d.r.state["phases"][pid] = {"status": "merged",
                                        "target": "../Deploy"}
            text = (d.slice_dir / "plan.md").read_text()
            (d.slice_dir / "plan.md").write_text(text.replace(
                "in ../Deploy", "in ../Deploy ✅ DONE 2026-12-23"))
            d.r.delivery_gates[:] = [True, False]
            bail = d.stops("red_question")
            assert bail.asks[0]["recommend"] == "Fix once more"


def noted_red(d, *tests, of=1):
    """The full test run of `d` noted App's suite, red on `tests`; or the
    build `of` names did."""
    out = d.slice_dir / "sweeps" / "r1"
    out.mkdir(parents=True)
    log = out / "App_app_test.log"
    log.write_text("red\n")
    failed_tests.failed_tests_path(log, "app").write_text(
        "".join(f"{name}\n" for name in tests))
    d.r.state["noted_reds"] = [{
        "repo": str(d.app), "component": "app", "sweep": of, "entry": "B9",
        "placed": "before_slice", "head": "older", "logs": [str(log)]}]


def test_a_red_the_full_run_noted_holds_nothing_up_and_has_one_entry():
    """On another commit, where the note does not stand: known by its tests.
    One red now that was not then is another red."""
    for now, passes in (([T1], True), ([T1, T2], False)):
        with door(delivery_gates=[False, True, False],
                  script=[fixer("issues", "in_slice")], ahead=("App",)) as d:
            noted_red(d, T1)
            real = d.r._run_doc_gate

            def lists(ds, *args, real=real, now=now, **kw):
                green, log = real(ds, *args, **kw)
                if not green:
                    failed_tests.failed_tests_path(log, "app").write_text(
                        "".join(f"{name}\n" for name in now))
                return green, log
            d.r._run_doc_gate = lists
            if not passes:
                d.stops("red_question")
                continue
            d.r.delivery_gates[:] = [False]
            assert d.deliver() is False and d.out(d.app)
            assert not d.r.spawned
            [accepted] = d.rounds[-1]["accepted"]
            assert accepted["why"] == "the full test run noted that very red"
            assert json.loads((d.slice_dir / "close-out.json").read_text()
                              )["entries"] == []


def test_a_red_only_a_build_had_is_no_red_the_full_run_noted():
    """The operator had it fixed in the slice, and the gate finds it still
    there. Nor does a build's note take the place of the full run's."""
    with door(delivery_gates=[False], ahead=("App",),
              script=[fixer("issues", "in_slice")]) as d:
        noted_red(d, T1, of="Delivery r1's build of App at 0123456789ab")
        real = d.r._run_doc_gate

        def lists(ds, *args, **kw):
            green, log = real(ds, *args, **kw)
            failed_tests.failed_tests_path(log, "app").write_text(f"{T1}\n")
            return green, log
        d.r._run_doc_gate = lists
        d.stops("red_question")
        assert not d.rows
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=("App",),
              script=[fixer("issues", "before_slice")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        noted_red(d, T2)
        d.stops("delivery_red")
        full, build = d.r.state["noted_reds"]
        assert full["sweep"] == 1 and build["sweep"].startswith("Delivery")
        assert build["entry"] == full["entry"], "one entry a suite"
        assert red_run.full_run_notes(d.r.state) == [full]


def test_a_suite_that_had_its_red_phase_is_asked_about_older_or_not():
    with door(delivery_gates=[False], ahead=("App",),
              script=[fixer("issues", "before_slice")]) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": "app",
                      "verb": "test"}]}}
        told = []
        d.r._report_older_doc_red = lambda m, root, asked=False: told.append(
            asked)
        d.r._measure_doc_red = lambda ds, log, **gate: {
            "older": True, "text": "older", "red": APP_TEST}
        [ask] = d.stops("red_question").asks
        assert "P8 was appended for it" in ask["body"]
        # and by what was measured: it passed on a second run
        assert ask["headline"].endswith("app test red now and then")
        assert "older than what the slice wrote since" in ask["body"]
        assert "fails on the slice's tree" not in ask["body"]
        assert ask["recommend"] == "Go on" and told == [True]


def test_another_sessions_uncommitted_edit_in_a_shared_repo_buys_no_phase():
    """What goes out is the commit: its gate runs on that alone."""
    for green, passes in ((True, True), (False, False)):
        with door(delivery_gates=[True, False], ahead=("Deploy",),
                  base_gates=[green]) as d:
            d.r._is_shared = lambda root, d=d: Path(root) == d.deploy
            (d.deploy / "half-done.yaml").write_text("x\n")
            with patched(loop_git, WORKTREE_ROOT=d.r.worktree_root):
                assert d.deliver() is not passes
            [(_, cwd)] = d.r.base_runs
            assert cwd != d.deploy
            assert ("red_phases" in d.r.state) is not passes


def test_a_noted_red_is_passed_over_in_its_own_suite_and_no_other():
    """The same test can be red in another component, or in another repo's of
    the same name, and the runs of some projects name no test."""
    for now in ([T1], None):
        with door(delivery_gates=[False], ahead=("App",),
                  script=[fixer("issues", "in_slice")]) as d:
            noted_red(d, T1)
            [rec] = d.r.state["noted_reds"]
            d.r.state["noted_reds"] = [{**rec, "component": "other"},
                                       {**rec, "repo": str(d.deploy)}]
            if now is None:
                failed_tests.failed_tests_path(
                    Path(rec["logs"][0]), "app").unlink()
            real = d.r._run_doc_gate

            def lists(ds, *args, real=real, now=now, **kw):
                green, log = real(ds, *args, **kw)
                if now and not green:
                    failed_tests.failed_tests_path(log, "app").write_text(
                        "".join(f"{name}\n" for name in now))
                return green, log
            d.r._run_doc_gate = lists
            d.stops("red_question")
            assert d.r.did.count("test-fixer") == 1 and not d.rows


def test_a_red_older_than_what_the_slice_wrote_is_entered_and_passed_over():
    """On the tree it was measured on alone: the fix of another repo's red
    does not change that one, origin's commits do."""
    with door(delivery_gates=[False], ahead=("App",)) as d:
        given = []
        d.r._measure_doc_red = lambda ds, log, **gate: given.append(gate) or {
            "older": True, "text": "measured", "red": APP_TEST}
        d.r._report_older_doc_red = lambda m, root: given.append(root)
        assert d.deliver() is False and d.out(d.app)
        gate, root = given
        assert root == d.app and gate["root"] == d.app
        assert gate["role"] == "delivery-gate"
        assert d.r.delivery_gate_calls[1] == ("App", "older")
        d.r.state["delivery"]["rounds"][-1]["accepted"][0]["tree"] = "another"
        assert delivery_gate._gate_args(d.r, d.rounds[-1], d.app)["older"] == {}


def test_a_measured_red_is_told_to_the_fixer_as_it_was_measured():
    with door(delivery_gates=[False], ahead=("App",),
              script=[fixer("clean", effect=fixes())]) as d:
        d.r._measure_doc_red = lambda ds, log, **gate: {
            "older": False, "text": "red on the tree, green there",
            "red": APP_TEST}
        assert d.deliver() is False
        [prompt] = prompts(d.r, "test-fixer")
        assert "- The driver's measurement: red on the tree, green there" \
            in prompt


def test_the_gate_counts_its_runs_over_every_repo():
    """So that no two of them share a log or a history row's number."""
    with door() as d:
        assert d.deliver() is False
        rows = [row["round"] for row in d.r.state["history"]
                if row["role"] == "delivery-gate"]
        assert rows == list(range(1, len(d.r.delivery_gate_calls) + 1))


@contextlib.contextmanager
def gating(suites=None, deploy=("chart",), **kw):
    """`door` over a GatingLoop, its Deploy with components of its own, `deploy`,
    that no other repo has."""
    with patched(kc_environment,
                 load_project_dirs=kc_lists(Deploy=list(deploy))), \
            door(loop=GatingLoop, suites=suites, **kw) as d:
        yield d


def selects(d, *components):
    """Deploy's gate selects over a commit of the slice's, each of its suites
    whole and green on the one before: a red there is measured."""
    edit(d.deploy, ".aiworkflowrc", DOC_SELECTING_RC)
    tree, key = sh(d.deploy, "rev-parse", "HEAD^{tree}"), str(d.deploy)
    d.r.state["gate_sweep"]["trees"] = {key: tree}
    d.r.state["gate_greens"] = [{
        "repo": key, "component": name, "verb": "test", "tree": tree,
        "outcome": "green", "run": "sweep r1", "log": "/logs/Deploy",
        "sweep": 1} for name in components]
    local_commit(d.deploy, "src/slice.py")


def test_each_repos_gate_runs_there_over_its_own_components_once_a_tree():
    with gating() as d:
        assert d.deliver() is False and d.out(d.deploy)
        assert d.r.ran == [
            (repo, component, verb)
            for repo, component in (("App", "app"), ("Deploy", "chart"))
            for verb in ("lint", "build", "test")]


def test_the_gate_in_a_sibling_goes_by_the_rulings_on_that_sibling():
    for ruling, runs in (("accept ../Deploy test — its cluster is down", True),
                         ("gate ../Deploy — none — no cluster here", False)):
        with gating({"chart": [[T1]] * 9}, ahead=("Deploy",),
                    plan=f"## Driver rulings\n\n- {ruling}") as d:
            assert d.deliver() is False and d.out(d.deploy), ruling
            assert (("Deploy", "chart", "test") in d.r.ran) is runs


def test_a_siblings_red_over_a_selection_is_measured_in_the_sibling():
    """Red on the tree of its last full green too, it is older than what the
    slice wrote since only where the gate's second run is green, and that is
    the sibling's gate: the primary's, green all along, says nothing of it."""
    for second, older in (([], True), ([T1], False)):
        # the gate, its red test alone on the tree and on the last green one
        suites = {"chart": [[T1], [T1], [T1], second]}
        with gating(suites, ahead=(),
                    script=[] if older else [fixer("issues", "in_slice")]
                    ) as d:
            selects(d, "chart")
            if older:
                assert d.deliver() is False and d.out(d.deploy)
                entry, _ = the_one_entry(d.slice_dir)
                assert "Deploy/chart" in entry["headline"]
            else:
                d.stops("red_question")
                assert not d.rows
            assert not suites["chart"], "each of the four was run"


def test_another_suites_red_in_a_second_look_is_met_as_the_gates_own():
    """The gate stops at its first red. The suite in question passed, the one
    behind it went red there, and the slice went out with nobody told, or, red
    twice, with an event that it had passed (blocking 2 of the review of W6b).
    The second look is the driver's, or the measurement's, whose run of the
    failing test alone is red on another."""
    for measured, stands in itertools.product((False, True), repeat=2):
        reds = {"chart": [[T1], [T2]][:1 + measured],
                "web": [[T2]] * (1 + stands)}
        with gating(reds, deploy=("chart", "web"),
                    ahead=() if measured else ("Deploy",),
                    script=[fixer("blocked")] * 2) as d:
            if measured:
                selects(d, "chart", "web")
            if stands:
                bail = d.stops("blocked", question=False)
                assert "Deploy/web" in bail.details and not d.rows
            else:
                assert d.deliver() is False and d.out(d.deploy)
            assert [rec["component"] for rec in d.r.state["base_dispatches"]
                    if rec["role"] == "test-fixer"] == ["chart", "web"]
            assert len(entries(d, "blocked on Deploy/chart's red")) == 1
            assert len(entries(d, "blocked on Deploy/web's red")) == (
                not stands)
            assert not reds["web"], "each of its reds was met"


def had_its_phase(d, root, component):
    """The suite had its red phase: red again, it is the operator's to rule."""
    d.r.state["red_phases"] = {"8": {
        "target": component, "sweep": 1, "appended": True,
        "rows": [{"repo": str(root), "component": component,
                  "verb": "test"}]}}


def lets_go_on(d, *components):
    """The operator's `Go on`, for each of these suites."""
    plan = d.slice_dir / "plan.md"
    plan.write_text(plan.read_text().replace(
        "## Phases\n", "## Driver rulings\n\n" + "".join(
            f"- accept {name} test — go on\n" for name in components)
        + "\n## Phases\n"))


def test_a_red_met_in_a_second_look_outlives_the_stop_on_the_first():
    """The operator is asked about the one suite, and lets it go on. The other
    one's red is met by the resume, though its suite is green by then, once the
    gate comes to its repo: behind App, a repo with nothing of its own to say,
    it was dropped there. Not where they let that suite go on too."""
    for repo, first, both in (("App", "app", False), ("Deploy", "chart", False),
                              ("Deploy", "chart", True)):
        with patched(kc_environment, load_project_dirs=kc_lists(
                **{repo: [first, "web"]})), door(
                    loop=GatingLoop, ahead=(repo,),
                    suites={first: [[T1]], "web": [[T2]]},
                    script=[fixer("blocked")]) as d:
            root = d.app if repo == "App" else d.deploy
            had_its_phase(d, root, first)
            [ask] = d.stops("red_question").asks
            assert f"{repo}/{first}" in ask["headline"]
            lets_go_on(d, *(first, "web")[:1 + both])
            d.again([] if both else [fixer("clean", effect=fixes(root=root))])
            assert d.deliver() is False and d.out(root)
            asked = prompts(d.r, "test-fixer")
            assert ["--project web" in said for said in asked] == [True] * (
                not both)


def test_a_red_met_in_one_repo_waits_out_another_that_is_met_before_it():
    """Somebody committed in App over the stop, and a second look there ended on
    another suite's red too: that took the place of Deploy's, which then went
    out green and unsaid."""
    with patched(kc_environment, load_project_dirs=kc_lists(
            App=["app", "ui"], Deploy=["chart", "web"])), door(
                loop=GatingLoop, suites={"chart": [[T1]], "web": [[T2]]},
                script=[fixer("blocked")]) as d:
        had_its_phase(d, d.deploy, "chart")
        d.stops("red_question")
        lets_go_on(d, "chart")
        local_commit(d.app, "src/by_hand.py")
        d.again([fixer("blocked")] * 3, suites={"app": [[T1]], "ui": [[T2]]})
        assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)
        for suite in ("App/app", "App/ui", "Deploy/web"):
            assert len(entries(d, f"blocked on {suite}'s red")) == 1, suite


def test_a_fixer_is_told_who_has_what_it_hands_back():
    """The operator, of the gate's red, which stops the run; a phase, of a
    build's."""
    asked = "The operator is asked what becomes of it"
    phase = "The driver appends a phase for it"
    for says, other, kw in (
            (asked, phase, {"delivery_gates": [False]}),
            (phase, asked, {"commands": {FOLLOW: [lists_red()]}})):
        with door(loop=BuildLoop, ahead=("App",),
                  script=[fixer("clean", effect=fixes())], **kw) as d:
            assert d.deliver() is False
            [said] = map(flat, prompts(d.r, "test-fixer"))
            assert says in said and other not in said


def test_a_file_left_in_the_runs_own_repo_excuses_no_red():
    """No other session edits there: a red that comes out green on a second
    run would go out as one's edit."""
    with door(delivery_gates=[False], ahead=("App",), base_gates=[True],
              script=[fixer("issues", "in_slice")]) as d:
        (d.app / "left.txt").write_text("x\n")
        with patched(loop_git, WORKTREE_ROOT=d.r.worktree_root):
            d.stops("red_question")
        assert not d.rows


def test_the_lease_is_let_go_before_a_gates_red_is_measured():
    """Behind a first push the measurement held it, and it can take as long as
    the gate did (review of the driver's fixes)."""
    held = []
    with door(delivery_gates=[True] * 4 + [False]) as d:
        def measures(*args, **kw):
            held.append((d.out(d.app), d.r.devlock.held))
            return {"older": True, "text": "measured", "red": APP_TEST}
        d.r._measure_doc_red = measures
        d.r._report_older_doc_red = lambda *args: None
        assert d.deliver() is False and d.out(d.deploy)
        assert held == [(True, False)]
        assert all(d.r.leased) and d.r.devlock.held, "and taken for the push"
    # a red that needs no run to be told lets go of nothing
    with door(delivery_gates=[True] * 4 + [False]) as d:
        d.r._noted_again = lambda *args: True
        released = []
        real = d.r.devlock.release
        d.r.devlock.release = lambda log: released.append(1) or real(log)
        assert d.deliver() is False and d.out(d.deploy) and not released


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
