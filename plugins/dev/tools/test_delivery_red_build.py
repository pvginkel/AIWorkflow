"""Tests for delivery_red_build.py: a red build's road, the operator's question on it, and the same
commit built again.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_red_build.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_red_build  # noqa: E402
import delivery_rollouts  # noqa: E402
import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
import kc_environment  # noqa: E402
import testkit_delivery  # noqa: E402
from loop_errors import Bailout, Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    T1,
    T2,
    WRAP,
    BuildLoop,
    by_hand,
    conf,
    dies_unasked,
    door,
    entries,
    fixer,
    fixes,
    lists_red,
    prompts,
    pushes,
    quiet,
    red_app,
    steps,
    told_of,
)
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import flat, kc_lists, the_one_entry  # noqa: E402

# -- a red build ---------------------------------------------------------------

def test_a_red_build_a_fixer_settles_is_pushed_and_built_again():
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", fixes())],
              commands={FOLLOW: [lists_red(T1, T2)]}) as d:
        first = d.head(d.app)
        assert d.deliver() is False
        did = [step for step in d.r.did if not step.startswith("gate Deploy")]
        assert did[2:] == [
            "push App", f"{FOLLOW} App", "tests App", "test-fixer", "gate App",
            "gate App", "push App", f"{FOLLOW} App", "gate App"]
        assert d.out(d.app)
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]
        assert len(d.rounds) == 1
        # each test placed on the commit before the slice, by one run there
        assert d.r.ran_there == [d.start[d.app]]
        [prompt] = prompts(d.r, "test-fixer")
        said = flat(prompt)
        assert f"the build of App that push started, of `{first[:12]}`, is " \
            "red. You take it first." in said
        assert "went red again when the driver ran those it listed alone" \
            in said
        assert "went red in the build on 1 test" in said
        assert "pushes it and follows its build" in said
        assert "one such round a red, however many builds this round of the " \
            "delivery makes" in said


def test_a_red_build_the_slice_made_is_a_red_phase_with_the_lease_let_go():
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is True
        assert not d.r.devlock.held
        assert d.rounds[-1]["outcome"] == "back"
        [(pid, rec)] = d.r.state["red_phases"].items()
        name = f"Delivery r1's build of App at {d.head(d.app)[:12]}"
        assert rec["sweep"] == name and rec["appended"]
        plan = (d.slice_dir / "plan.md").read_text()
        assert f"### P{pid} — Resolve the red of {name} in app" in plan
        assert "pushed and built again" in flat(plan)
        # the full test run is not owed for it: the next build is the second
        assert not d.r._full_run_owed()


def test_a_suite_red_in_the_next_build_too_gets_a_phase_and_no_second_fixer():
    with door(loop=BuildLoop, here=[[T1], [T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", fixes())],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        assert d.deliver() is True
        assert d.r.did.count("test-fixer") == 1
        assert [row["outcome"] for row in d.rows] == ["build_red"] * 2
        [rec] = d.r.state["red_phases"].values()
        assert rec["target"] == "app"


def test_a_red_no_run_here_shows_is_the_fixers_with_the_builds_log():
    """Every listed test passes here, the build left no list, or what it lists
    cannot run: the build is the one row, and the fixer has its log."""
    many = [f"t{n}" for n in range(26)]
    for here, tests, said in (
            ([[]], (T1,), "every test it listed passed when the driver ran "
                          "them alone in this environment"),
            ([], (), "it left no list of them in DEV_FAILED_TESTS"),
            ([], many, "it listed 26, over the 25 the driver runs alone"),
            ([None], (T1,), "app's run left no DEV_FAILED_TESTS list")):
        with door(loop=BuildLoop, here=here, ahead=("App",),
                  script=[fixer("clean", "in_slice", fixes())],
                  commands={FOLLOW: [lists_red(*tests)]}) as d:
            assert d.deliver() is False
            assert [row["outcome"] for row in d.rows] == [
                "build_red", "delivered"]
            [prompt] = prompts(d.r, "test-fixer")
            assert said in flat(prompt), said
            assert str(d.slice_dir / "delivery" / "r1" / "App_follow.log") \
                in prompt
            assert not d.r.ran_there


def test_a_fixer_blocked_on_a_build_whose_tests_pass_here_is_the_operators():
    """Nothing goes on over it: the build deployed nothing. The question holds
    the fixer's words, so no event tells them a second time."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("blocked", summary="the node is down")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        [ask] = d.stops("delivery_red").asks
        assert "the node is down" in ask["body"]
        assert entries(d, "was blocked on") == []


def test_what_is_said_of_a_red_build_is_what_was_seen_of_it():
    """Another build where nothing says that the code is at fault; and a red
    that did not run here is not said to have passed, nor to be a test's."""
    listed = BuildLoop, [[]], lists_red(T1)
    for (loop, here, follow), says, headline in (
            (listed, "every test it listed passed here",
             "App's build went red on tests that pass outside it"),
            ((BuildLoop, [], lists_red()), "nothing shows that the code",
             "App's build went red, and nobody could show on what")):
        with door(loop=loop, here=here, ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [follow]}) as d:
            bail = d.stops("delivery_red")
            body = flat(bail.asks[0]["body"])
            assert says in body and bail.asks[0]["recommend"] == \
                "Build it again"
            assert "do not go red" not in body
            entry, _ = the_one_entry(d.slice_dir)
            assert entry["headline"] == headline
            assert "tests fail" not in json.dumps(entry)
    # a shared repo's suite has no fixer, so none failed to settle it
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r._is_shared = lambda root: Path(root) == d.app
        body = d.stops("delivery_red").asks[0]["body"]
        assert "test-fixer" not in body and "Nothing measured" in body


def test_going_on_over_a_build_that_named_no_test_says_what_it_accepts():
    with door(loop=BuildLoop, ahead=("App",),
              commands={FOLLOW: [lists_red()]}) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": None,
                      "verb": "test"}]}}
        [ask] = d.stops("red_question").asks
        assert "accepts any red test of App for the rest of the run" in \
            ask["options"][1]["line"]
        # a ruling on a `root` that the repo lists covers that alone
        d.r._row_ruled = lambda row: "root"
        d.r.state.pop("red_question")
        [ask] = d.stops("red_question").asks
        assert "accepts any red test of App's `root` for the rest" in \
            ask["options"][1]["line"]


def test_a_red_build_nobody_makes_the_slices_is_the_operators_question():
    """It is noted, with its card asked for, but the build deployed nothing,
    and there is nothing left to push that would start another."""
    for here, there, recommended in (
            ([[]], [], "Build it again"),
            ([[T1]], [[T1]], "Fix it in this slice")):
        with door(loop=BuildLoop, here=here, there=there, ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [lists_red(T1)]}) as d:
            bail = d.stops("delivery_red")
            assert bail.asks[0]["recommend"] == recommended
            entry, route = the_one_entry(d.slice_dir)
            assert route == "card:author", entry["headline"]
            assert "red_phases" not in d.r.state
            # built again: the same commit is followed, and not pushed
            r = d.again()
            assert d.deliver() is False
            assert "push App" not in r.did and r.did.count(
                f"{FOLLOW} App") == 1
            assert [row["outcome"] for row in d.rows] == [
                "build_red", "delivered"]


def test_a_build_the_operator_wants_again_is_a_push_under_the_lease():
    """Started by hand before the resume, it rolled the stage under the
    acceptance of whichever slice had taken the lease the stop let go, with
    no roll check, and the session then read the red build's exit beside a
    commit that was delivered (review of P1)."""
    with door(conf(app=("before", "push", "follow")), loop=BuildLoop,
              here=[[]], ahead=("App",), script=[fixer("issues", "unplaced")],
              commands={WRAP: [pushes(6)], FOLLOW: [lists_red(T1)]}) as d:
        red = d.head(d.app)
        [ask] = d.stops("delivery_red").asks
        build = ask["options"][0]
        assert build["label"] == ask["recommend"] == "Build it again"
        assert "The driver pushes an empty commit on top" in build["line"]
        r = d.again(commands={WRAP: [pushes()], FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False and not r.spawned
        # looked at once more, in case somebody had it built, and then built
        # by a push like any other: gated, checked, watched and followed
        assert [step for step in r.did if "Deploy" not in step] == [
            "gate App", "gate App", f"{FOLLOW} App", "gate App",
            f"{SCAN} App", f"{WRAP} App", f"{FOLLOW} App", "gate App"]
        assert all(r.leased)
        again = d.head(d.app)
        assert sh(d.app, "rev-parse", "main^") == red and d.out(d.app)
        assert not sh(d.app, "diff", "--stat", red, again)
        assert d.rows[-1]["commit"] == again
        assert d.rows[-1]["outcome"] == "delivered"
        last, before = told_of(d, d.app)
        assert "ended with exit 0" in last and "nothing red" in last
        assert f"`{red[:12]}`: its BUILD RED" in before


def test_a_build_that_was_built_again_by_hand_is_not_built_once_more():
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        red = d.head(d.app)
        d.stops("delivery_red")
        r = d.again()                       # green by the time it resumes
        assert d.deliver() is False
        assert "push App" not in r.did and d.head(d.app) == red


def test_a_code_red_in_two_builds_is_asked_about_as_that():
    """And the second time the operator has it built, a third push."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again([fixer("issues", "unplaced")], here=[[]],
                    commands={FOLLOW: [lists_red(T1)] * 2})
        [ask] = d.stops("delivery_red").asks
        assert r.did.count("push App") == 1
        assert ask["recommend"] == "Fix it in this slice"
        assert "a second build of the same code was red" in ask["body"]
        r = d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False and r.did.count("push App") == 1


def test_a_question_on_a_red_build_that_nobody_was_asked_is_asked():
    """And nothing is built again on it: that would be their answer. The red
    is the one the test-fixer had."""
    for mark in ("asks", "asked"):
        with door(loop=BuildLoop, here=[[]], ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [lists_red(T1)]}) as d:
            dies_unasked(mark)(d.r)
            with contextlib.suppress(KeyboardInterrupt, Bailout):
                d.deliver()
            with contextlib.suppress(KeyboardInterrupt):
                d.r._save_state()
            r = d.again(here=[[]], commands={FOLLOW: [lists_red(T1)]})
            [ask] = d.stops("delivery_red").asks
            assert "push App" not in r.did and not r.spawned
            assert ask["recommend"] == "Build it again"
            r = d.again(commands={FOLLOW: [lists_red(T1)]})
            assert d.deliver() is False and r.did.count("push App") == 1


def test_a_build_nobody_can_mend_here_is_built_again_once_it_was_put_right():
    """The test-fixer answers `blocked`: a registry was down, a node was
    gone. The resume starts the build that shows it is back."""
    with door(loop=BuildLoop, ahead=("App",), script=[fixer("blocked")],
              commands={FOLLOW: [lists_red()]}) as d:
        d.stops("blocked", question=False)
        r = d.again(commands={FOLLOW: [lists_red()]})
        assert d.deliver() is False and not r.spawned
        assert r.did.count("push App") == 1 and all(r.leased)


def test_a_phase_since_the_question_is_the_answer_and_no_build_is_started():
    """It found nothing to change here, so the operator is asked again."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again([fixer("issues", "unplaced")], here=[[]],
                    commands={FOLLOW: [lists_red(T1)]})
        d.merges("2")
        d.stops("delivery_red")
        assert "push App" not in r.did


def test_the_lease_is_let_go_while_a_red_is_looked_into():
    """The test-fixer's round can take an hour, on a stage a red build left as
    it was; a red phase lets the lease go all along (review of P1)."""
    held = []

    def works(loop):
        held.append(loop.devlock.held)
        fixes()(loop)
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", works)],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is False
        assert held == [False]
        assert d.r.leased == [True] * 4 and d.r.devlock.held
    held.clear()
    # the next repo's gate, once the first push went out
    with door(script=[fixer("clean", "in_slice", works)],
              delivery_gates=[True] * 4 + [False]) as d:
        assert d.deliver() is False and d.out(d.deploy)
        assert held == [False], d.r.did
        assert d.r.did.index("push App") < d.r.did.index("test-fixer")
        assert all(d.r.leased) and d.r.devlock.held


def test_the_phase_the_operator_adds_for_it_is_a_round_of_its_own():
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again()
        local_commit(d.app, "src/p2.py")
        r.state["phases"]["2"] = {"status": "merged", "target": PROJECT}
        assert d.deliver() is False
        assert [rnd["outcome"] for rnd in d.rounds] == ["back", "delivered"]
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]
        assert r.did.count(f"{FOLLOW} App") == 1


def test_a_suite_red_again_after_its_phase_is_asked_and_a_ruling_lets_it_be():
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": "app",
                      "verb": "test"}]}}
        bail = d.stops("red_question")
        assert "the slice goes on to its acceptance" in \
            bail.asks[0]["options"][1]["line"]
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Driver rulings\n\n- accept app test — go on\n\n"
                           "## Phases\n"))
        r = d.again()
        assert d.deliver() is False
        assert r.did.count(f"{FOLLOW} App") == 0 and not r.script
        assert [row["outcome"] for row in d.rows] == ["red_accepted"]
        assert "BUILD RED, accepted by the operator's ruling" in \
            delivery_told.told(r)


def test_a_red_phase_that_changed_nothing_in_the_repo_leaves_the_build_red():
    """Its contract has it change no code for a red it does not see. The
    commit is followed again: green by now, or red and the operator's."""
    for later, stops in (([0], False), ([lists_red(T1)], True)):
        with door(loop=BuildLoop, here=[[T1], [T1]], ahead=("App",),
                  script=[fixer("issues", "in_slice")],
                  commands={FOLLOW: [lists_red(T1), *later]}) as d:
            assert d.deliver() is True
            [pid] = d.r.state["red_phases"]
            d.merges(pid)
            if not stops:
                assert d.deliver() is False
                assert [row["outcome"] for row in d.rows] == [
                    "build_red", "delivered"]
                assert d.r.did.count("push App") == 1
                continue
            [ask] = d.stops("delivery_red").asks
            assert f"P{pid} was appended for it, and nothing more is left " \
                "to push in App" in flat(ask["body"])
            assert ask["recommend"] == "Build it again"
            assert "it has had none since that phase" in flat(ask["body"])
            # built again: red as well, and then green
            r = d.again(here=[[T1]], commands={FOLLOW: [lists_red(T1)] * 2})
            [ask] = d.stops("delivery_red").asks
            assert r.did.count("push App") == 1
            assert ask["recommend"] == "Fix it in this slice"
            r = d.again()
            assert d.deliver() is False and r.did.count(f"{FOLLOW} App") == 1
            assert "accepted" not in delivery_told.told(r)


def test_no_other_repos_commit_makes_a_red_build_settled():
    """Another session's, in a shared repo while the fixer works, and origin's,
    taken in as the run resumes."""
    def theirs(loop):
        local_commit(loop.repo_root.parent / "Deploy", "docs/theirs.md")

    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced", theirs)],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.stops("delivery_red")
    with door(loop=BuildLoop, here=[[]], commands={FOLLOW: [lists_red(T1)]}
              ) as d:
        def killed(*args):
            raise KeyboardInterrupt
        d.r._sweep_fixer_prompt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        r = d.again([fixer("issues", "unplaced")])
        quiet(r._finish_sweep_fixer)
        d.stops("delivery_red")
        assert "sweep Deploy" in r.did and not d.out(d.deploy)


def test_a_build_is_followed_again_once_what_blocked_its_fixer_is_put_right():
    """Asked for its fixer's round in Delivery, and for one a stop left open."""
    with door(loop=BuildLoop, ahead=("App",), script=[fixer("blocked")],
              commands={FOLLOW: [lists_red()]}) as d:
        d.stops("blocked", question=False)
        r = d.again()
        assert d.deliver() is False and not r.spawned
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]
    with door(loop=BuildLoop, ahead=("App",),
              commands={FOLLOW: [lists_red()]}) as d:
        def killed(*args):
            raise KeyboardInterrupt
        d.r._sweep_fixer_prompt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        r = d.again([fixer("blocked")])
        with contextlib.suppress(Bailout):
            quiet(r._finish_sweep_fixer)
        r = d.again()
        quiet(r._finish_sweep_fixer)
        assert d.deliver() is False and not r.spawned
        assert r.did.count(f"{FOLLOW} App") == 1


def test_the_build_the_operator_asked_for_has_a_fixer_of_its_own():
    """Red on another test now, which the slice broke: the round on the first
    build's red says nothing of it."""
    with door(loop=BuildLoop, here=[[T1], [T2]], there=[[T1], []],
              ahead=("App",), script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again([fixer("issues", "in_slice")], here=[[T2]],
                    commands={FOLLOW: [lists_red(T1), lists_red(T2)]})
        assert d.deliver() is True and not r.script
        [rec] = r.state["red_phases"].values()
        assert rec["sweep"] == ("Delivery r1's build 2 of App at "
                                f"{d.head(d.app)[:12]}")


def test_the_red_of_a_build_is_noted_as_a_builds():
    """What the entry's card asks for, and what the question says ran here."""
    for here, tests, says, card in (
            ([], (), "- App: none of it could be run here: it left no list",
             "find what turned App's build red"),
            ([[T1]], (T1,), "- App/app: red here too",
             "make App/app's tests pass every time")):
        with door(loop=BuildLoop, here=here, there=here, ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [lists_red(*tests)]}) as d:
            assert says in d.stops("delivery_red").details
            entry, _ = the_one_entry(d.slice_dir)
            assert card in entry["proposal"]
            assert ("one that does holds up the slice" in entry["consequence"]
                    ) is (not tests)
            assert "went on past it" not in entry["consequence"]


def test_a_ruling_on_one_suite_accepts_no_build_that_named_no_test():
    """Nobody knows what that build is red on. One on the whole repo does."""
    for ruled, goes_on in (("../Deploy:chart", False), ("../Deploy", True)):
        with patched(kc_environment,
                     load_project_dirs=kc_lists(Deploy=["chart"])), door(
                loop=BuildLoop, ahead=("Deploy",),
                script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red()]},
                plan=f"## Driver rulings\n\n- accept {ruled} test — "
                     "flaky") as d:
            if goes_on:
                assert d.deliver() is False
                assert [row["outcome"] for row in d.rows] == ["red_accepted"]
            else:
                d.stops("delivery_red")


def test_a_later_look_at_one_build_is_no_second_build():
    """The operator's phase was in another repo, so the same commit is looked at
    again behind it. Nothing had built it a second time, and the question said
    so and recommended a phase (review of the driver's next fixes)."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        d.merges("2", d.deploy)
        r = d.again([fixer("issues", "unplaced")], here=[[]],
                    commands={FOLLOW: [0, lists_red(T1)]})
        [ask] = d.stops("delivery_red").asks
        assert "push App" not in r.did and f"{FOLLOW} App" in r.did
        assert "second build" not in ask["body"]
        assert ask["recommend"] == "Build it again"


def test_the_question_on_a_red_build_quotes_the_command_that_followed_it():
    """The build of a repo can have more than one job, and the command knows
    which one was red. The question said that nothing shows that the stage runs
    the slice (review of P1's last fixes)."""
    known = "the stage runs the slice: the red is in the image's second job"
    red = testkit_delivery.says(1, "waiting", known)
    for had, reason in ((False, "delivery_red"), (True, "red_question")):
        with door(loop=BuildLoop, ahead=("App",),
                  script=[] if had else [fixer("issues", "unplaced")],
                  commands={FOLLOW: [red]}) as d:
            if had:
                d.r.state["red_phases"] = {"8": {
                    "target": "app", "sweep": 1, "appended": True,
                    "rows": [{"repo": str(d.app), "component": None,
                              "verb": "test"}]}}
            [ask] = d.stops(reason).asks
            assert ("The end of what the command that followed the build "
                    f"printed:\n\n> waiting\n> {known}") in ask["body"]
            assert "nothing says" not in ask["body"]


def test_the_build_again_of_a_shared_repo_goes_out_as_the_slices():
    """The driver's own empty commit is on nobody's report: it was taken for
    another session's, the red commit was followed once more, and the run
    stopped on git at every resume."""
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=(),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        def shared(root):
            return Path(root) == d.app
        d.r._is_shared = shared
        d.merges("2", d.app)
        d.stops("delivery_red")
        red = d.head(d.app)
        d.again(commands={FOLLOW: [lists_red(T1)]})
        d.r._is_shared = shared
        assert d.deliver() is False and d.out(d.app)
        assert d.head(d.app, "main~1") == red
        assert steps(d) == [f"{FOLLOW} App", "push App", f"{FOLLOW} App"]


# -- a red build that a stop or another repo comes into ------------------------

def test_a_red_build_left_open_is_followed_again_once_a_phase_ran():
    """Every answer to its question bought a phase and the same question, with
    the build green by then: a stop fell as the phase went into the plan, or
    the operator added one of their own over the question."""
    def killed(*args):
        raise KeyboardInterrupt
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="app")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        with patched(RunLoop, _append_phases=killed), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        d.again()
        quiet(d.r._finish_sweep_fixer)
        d.merges(*d.r.state["red_phases"])      # which changes nothing
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and d.r._all_out()
    with door(loop=BuildLoop, here=[[T1], [T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="app")],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.app)
        d.stops("red_question")
        d.again()
        d.merges("9")
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and d.r._all_out()


def red_suites(d):
    """The component each red phase on record is for, in their order."""
    return [row["component"] for rec in d.r.state["red_phases"].values()
            for row in rec["rows"]]


def test_a_second_suites_phase_outlives_a_stop_in_its_fixer():
    """The first one's was on record, and closed the round on the resume."""
    two = patched(kc_environment,
                  load_project_dirs=kc_lists(App=["app", "web"]))

    def halts(loop):
        raise Halted("the usage limit")
    with two, door(loop=BuildLoop, here=[[T1], [T2]], ahead=("App",), script=[
            fixer("issues", "in_slice", target="app"),
            fixer("issues", "in_slice", target="web", effect=halts)],
            commands={FOLLOW: [lists_red(T1, T2)]}) as d:
        with contextlib.suppress(Halted):
            d.deliver()
        d.again()       # whose verdict was written by then
        quiet(d.r._finish_sweep_fixer)
        assert red_suites(d) == ["app", "web"]


def test_a_suite_that_shows_red_in_a_second_build_has_its_own_road():
    """The question credited it with the first one's phase, and no fixer had
    looked at it."""
    two = patched(kc_environment,
                  load_project_dirs=kc_lists(App=["app", "web"]))
    with two, door(loop=BuildLoop, here=[[T1], [], [T1], [T2]], ahead=("App",),
                   script=[fixer("issues", "in_slice", target="app"),
                           fixer("issues", "in_slice", target="web")],
                   commands={FOLLOW: [lists_red(T1), lists_red(T1, T2)]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"])
        assert d.deliver() is True and not d.r.script
        assert red_suites(d) == ["app", "web"]


def test_a_repo_held_over_its_red_build_is_asked_about_again():
    """The hold is no answer to it: the round ended as delivered."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        d.stops("delivery_red")
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Push holds\n\n- app — not now\n\n## Phases\n"))
        d.again(script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red(T1)]})
        [ask] = d.stops("delivery_red").asks
        assert "lift the hold to have one" in ask["body"]
        assert d.head(d.app) == d.head(d.app, "origin/main"), "no commit made"


def test_a_red_build_behind_a_round_the_session_delivers_is_the_drivers_still():
    """Deploy's origin conflicts, so the session takes the fix out, and nobody
    had App built again: the run ended with exit 0 over its red build."""
    def takes_it_out(d):
        def effect(loop):
            sh(d.deploy, "rebase", "-q", "-X", "theirs", "origin/main")
            by_hand(d.deploy)
        return effect

    with red_app() as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        pushed(d.deploy_far, "src/slice.py", "theirs\n")
        waits = (*V["test_clean"], takes_it_out(d))
        assert d.runs([V["review_signoff"], waits, V["test_clean"]]) == 0
        assert steps(d) == ["code-reviewer", "test-agent", "sweep Deploy",
                            f"{FOLLOW} Deploy", f"{FOLLOW} App", "test-agent"]
        first, last = map(flat, prompts(d.r, "test-agent"))
        assert "Nothing you push has App built again" in first
        assert "a criterion that needs it is `owed` to that" in first
        assert "BUILD RED" not in last
        assert not d.r.state["delivery"]["unsettled"]


def test_a_build_known_to_be_red_as_a_stop_fell_is_told_as_that():
    """Killed before it was routed, with the resume's round the session's: the
    dispatch had it as not followed, and the run ended over it."""
    with door(loop=BuildLoop, here=[[T1]]) as d:
        def killed(*args, **kw):
            raise KeyboardInterrupt
        d.r.commands[FOLLOW] = [lists_red(T1)]
        with patched(delivery_red_build, _build_red=killed), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        pushed(d.deploy_far, "src/slice.py", "theirs\n")
        d.again()
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        assert "its BUILD RED" in delivery_told.told(d.r)
        assert delivery_rounds.waits(d.r)


def test_a_base_that_moved_during_the_last_look_is_built_by_its_own_push():
    """The empty commit was made for the red one alone, and git refused to move
    the base over the commit that stood there by then."""
    for shared in (False, True):
        with red_app(ahead=("App",), placed="unplaced") as d:
            d.stops("delivery_red")

            def moves(loop, env, log, d=d):
                local_commit(d.app, "src/in-the-look.py")
                return lists_red(T1)(loop, env, log)
            d.again(commands={FOLLOW: [moves]})
            d.r._is_shared = lambda root, on=shared: on
            assert d.deliver() is False and d.out(d.app)
            subjects = sh(d.app, "log", "--format=%s", "origin/main")
            assert ("Build " in subjects) is shared
            assert steps(d) == [f"{FOLLOW} App", "push App", f"{FOLLOW} App"]


def test_the_build_again_carries_nothing_that_stands_beside_it():
    """Another session's staged work in a shared repo."""
    with red_app(ahead=("App",), placed="unplaced") as d:
        d.stops("delivery_red")
        (d.app / "src" / "staged.py").write_text("half\n")
        sh(d.app, "add", "src/staged.py")
        d.again(commands={FOLLOW: [lists_red(T1)]})
        d.r._is_shared = lambda root: True
        assert d.deliver() is False and d.out(d.app)
        assert not sh(d.app, "show", "--name-only", "--format=", "HEAD")
        assert "src/staged.py" in sh(d.app, "diff", "--cached", "--name-only")


def test_a_kill_behind_the_empty_commit_makes_no_second_one():
    for shared in (False, True):
        with red_app(ahead=("App",), placed="unplaced") as d:
            d.r.state["phases"]["1"]["landed"]["head"] = d.head(d.app)
            d.stops("delivery_red")
            real = delivery_rollouts._ended

            def killed(loop, row, outcome, real=real):
                if "again" in row:
                    raise KeyboardInterrupt
                real(loop, row, outcome)
            d.again(commands={FOLLOW: [lists_red(T1)]})
            d.r._is_shared = lambda root, on=shared: on
            with patched(delivery_rollouts, _ended=killed), \
                    contextlib.suppress(KeyboardInterrupt):
                d.deliver()
            d.again()
            d.r._is_shared = lambda root, on=shared: on
            assert d.deliver() is False and d.out(d.app)
            assert sh(d.app, "log", "--format=%s").count("Build ") == 1


def test_a_ruling_that_accepts_a_red_build_has_none_started():
    """The resume went over the same commit, found it red still, and pushed an
    empty one to have it built: the answer to another question."""
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=("App",),
                script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red(T1)]}) as x:
        x.stops("delivery_red")
        plan = x.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Driver rulings\n\n- accept app test — go on\n\n"
                           "## Phases\n"))
        x.again(here=[[T1]], commands={FOLLOW: [lists_red(T1)]})
        assert x.deliver() is False
        assert "push App" not in steps(x)
        assert [row["outcome"] for row in x.rows] == ["build_red",
                                                      "red_accepted"]


def test_a_red_build_is_not_built_again_behind_a_stop_on_something_else():
    """The driver was killed before the question on it was on record, and the
    next one stopped on a command that could not tell. That stop is no question
    on the build, and what resumes it no answer."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
                script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red(T1)]}) as x:
        dies_unasked("asks")(x.r)
        with contextlib.suppress(KeyboardInterrupt, Bailout):
            x.deliver()
        x.again(commands={FOLLOW: [4, 4]})
        x.stops("blocked", question=False)
        x.again(here=[[]], commands={FOLLOW: [lists_red(T1)]})
        x.stops("delivery_red")
        assert "push App" not in steps(x)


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
