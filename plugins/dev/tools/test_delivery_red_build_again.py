"""Tests for delivery_red_build.py: a build that is red after another one was, on the same thing or
on something else, and what the run says and does of each.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_red_build_again.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import red_run  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    T1,
    T2,
    T3,
    BuildLoop,
    GatingLoop,
    door,
    fixer,
    fixes,
    lists_red,
    prompts,
    quiet,
)
from testkit_driver import patched  # noqa: E402
from testkit_slice import flat, kc_lists, load_state  # noqa: E402

IMAGE, SUITE = "Build the image", "Test the app"


class Suites(BuildLoop):
    """BuildLoop whose components each have tests of their own, `has`, which pass here but for
    those of `red_here`."""

    has, red_here = {"app": (T1, T2, T3)}, ()

    def _sweep_exec(self, argv, root, log_path, env=None):
        mine = [test for test in Path(env["DEV_RERUN_TESTS"]).read_text().splitlines()
                if test in self.has[argv[4]]]
        reds = [test for test in mine if test in self.red_here]
        Path(log_path).write_text(f"{len(mine)} passed in 0.10s\n" if mine else "ran\n")
        Path(env["DEV_FAILED_TESTS"]).write_text("".join(f"{test}\n" for test in reds))
        return "red" if reds else "green", None


@contextlib.contextmanager
def builds(*reds, fixers=(), has=Suites.has, red_here=(), **kw):
    """App at Delivery's door, each of its builds red on one of `reds` in turn, `lists_red`'s."""
    with patched(kc_environment, load_project_dirs=kc_lists(App=list(has))), door(
            loop=type("Loop", (Suites,), {"has": has, "red_here": red_here}), ahead=("App",),
            script=list(fixers), commands={FOLLOW: list(reds)}, **kw) as d:
        yield d


OURS = fixer("issues", "in_slice")          # which makes the red a phase's


def merge_last(d):
    """The red phase appended last, run and merged with a commit in App: its id."""
    pid = list(d.r.state["red_phases"])[-1]
    d.merges(pid, d.app, f"src/p{pid}.py")
    return pid


def section(d, pid):
    """Phase `pid`'s section of the plan."""
    return flat((d.slice_dir / "plan.md").read_text().split(f"### P{pid} ")[1].split("\n### ")[0])


def rows_on(d):
    return [[row["on"] for row in rec["rows"]] for rec in d.r.state["red_phases"].values()]


# -- a build behind a red phase --------------------------------------------------

def test_every_build_red_on_something_else_has_a_fixer_and_a_phase_of_its_own():
    """PilotApp's slice 108: an image that did not build, then one flaky test, then another. Each
    time the run stopped and said that the phase had not fixed "it"."""
    with builds(lists_red(), lists_red(T1), lists_red(T2), lists_red(T1), fixers=[OURS] * 3,
                has={"app": (T2,), "web": (T1,)}) as d:
        for n in (1, 2, 3):
            assert d.deliver() is True and d.r.did.count("test-fixer") == n
            merge_last(d)
        assert rows_on(d) == [[{"tests": [], "stages": []}], [{"tests": [T1], "stages": []}],
                              [{"tests": [T2], "stages": []}]]
        # each in the failing test's component
        assert [rec["target"] for rec in d.r.state["red_phases"].values()][1:] == ["web", "app"]
        for pid in ("3", "4"):
            assert "appended for it" not in section(d, pid)
            assert "red again" not in section(d, pid)
        # and the first of the two back again is the operator's, with its own phase named
        bail = d.stops("red_question")
        assert d.r.did.count("test-fixer") == 3
        [ask] = bail.asks
        assert "P3 was appended for it, and Delivery r4's build of App at " in flat(ask["body"])
        assert "is red on it again. I recommend one further phase" in flat(ask["body"])
        assert ask["options"][0]["line"].startswith("One further phase in `web`")


def test_a_build_is_red_on_the_same_thing_by_its_tests_or_else_its_stages():
    nothing = "Neither build named a test or a stage, so nothing says that it is the same red."
    for first, then, same, said in (
            (lists_red(T1), lists_red(T2), False, ""),
            (lists_red(stages=[IMAGE]), lists_red(T1, stages=[SUITE]), False, ""),
            (lists_red(T1, stages=[SUITE]), lists_red(stages=[IMAGE]), False, ""),
            (lists_red(T1, stages=[SUITE]), lists_red(stages=[SUITE]), False, ""),
            (lists_red(), lists_red(T1), False, ""),
            (lists_red(T1), lists_red(), False, ""),
            (lists_red(stages=[IMAGE]), lists_red(stages=[SUITE]), False, ""),
            (lists_red(stages=[IMAGE]), lists_red(stages=[IMAGE]), True, "on it again. I "),
            (lists_red(), lists_red(), True, f"on it again. {nothing} I recommend"),
            (lists_red(T1, T2), lists_red(T2), True, "on it again. I recommend")):
        with builds(first, then, fixers=[OURS] * (1 if same else 2)) as d:
            assert d.deliver() is True
            merge_last(d)
            if same:
                [ask] = d.stops("red_question").asks
                assert said in flat(ask["body"]), ask["body"]
            else:
                assert d.deliver() is True and not d.r.script
                assert list(d.r.state["red_phases"]) == ["2", "3"]
                assert "red again" not in section(d, "3")


def test_a_list_that_shares_a_test_is_the_same_red_and_what_is_new_in_it_is_said():
    """In the ask, in the stop's own words and in the phase that the answer funds."""
    with builds(lists_red(T1, T2), lists_red(T2, T3), fixers=[OURS]) as d:
        d.deliver()
        merge_last(d)
        bail = d.stops("red_question")
        new = f"No phase was for `{T3}`, red beside it."
        assert f"is red on it again. {new} I recommend one further" in flat(bail.asks[0]["body"])
        assert new.rstrip(".") in bail.details
        d.again()
        assert d.deliver() is True
        assert f"P2 was appended for it before this one, and it is red again. {new} The " \
            "operator funded this phase" in section(d, "3")
        assert rows_on(d)[1] == [{"tests": [T2, T3], "stages": []}]


def test_a_suites_red_here_is_another_one_on_another_test():
    """Of one component in both builds, which was all that the run compared."""
    for then, same in ((T2, False), (T1, True)):
        with builds(lists_red(T1), lists_red(then), fixers=[OURS] * (1 if same else 2),
                    red_here=(T1, T2)) as d:
            assert d.deliver() is True
            merge_last(d)
            if same:
                d.stops("red_question")
            else:
                assert d.deliver() is True and not d.r.script
                assert [rec["target"] for rec in d.r.state["red_phases"].values()] == ["app"] * 2


def test_a_phase_for_another_runs_red_was_for_a_builds_where_they_share_a_test():
    """The phase of a full test run's red, or of the gate's, in the suite that the build shows red,
    whether the test goes red here or not."""
    for named in (1, "Delivery r1's gate"):
        for tests, here, same in (((T1,), (T1, T2), True), ((T1,), (), True),
                                  ((T2,), (T1, T2), False), ((), (T1, T2), False)):
            with builds(lists_red(T1), fixers=[] if same else [OURS], red_here=here) as d:
                d.r.state["red_phases"] = {"8": {
                    "target": "app", "sweep": named, "appended": True,
                    "rows": [{"repo": str(d.app), "component": "app", "verb": "test",
                              "on": {"tests": list(tests)}}]}}
                if same:
                    assert "P8 was appended for it" in d.stops("red_question").asks[0]["body"]
                else:
                    assert d.deliver() is True and not d.r.script


def test_a_gates_red_after_a_builds_phase_is_held_against_its_tests_too():
    """The phase of a build says nothing of another test of its suite."""
    for then, had in ((T1, True), (T2, False)):
        with door(loop=GatingLoop, ahead=("App",), suites={"app": [[then]]},
                  script=[OURS]) as d:
            d.r.state["red_phases"] = {"8": {
                "target": "app", "sweep": "Delivery r1's build of App at abc", "appended": True,
                "rows": [{"repo": str(d.app), "component": "app", "verb": "test",
                          "on": {"tests": [T1], "stages": []}}]}}
            [ask] = d.stops("red_question").asks
            assert ("P8 was appended for it" in ask["body"]) is had
            assert ("The test-fixer took it" in ask["body"]) is not had
            d.again()
            assert d.deliver() is True
            assert rows_on(d)[-1] == [{"tests": [then]}]


# -- two builds in one round -----------------------------------------------------

def test_the_build_of_a_fix_that_is_red_on_another_test_has_its_own_fixer():
    """Both in one round of Delivery, where a suite had one round of the test-fixer's: the second
    red was called what that round had not settled."""
    clean = fixer("clean", "in_slice", fixes())
    with builds(lists_red(T1), lists_red(T2), lists_red(T1),
                fixers=[clean, fixer("clean", "in_slice", fixes("src/other.py")), OURS]) as d:
        d.stops("delivery_red")
        assert d.r.did.count("test-fixer") == 2, "T1's had one"
        d.r.script.clear()
        assert [rec["on"]["tests"] for rec in d.r.state["base_dispatches"]
                if rec["role"] == "test-fixer"] == [[T1], [T2]]
        said = flat(prompts(d.r, "test-fixer")[0])
        assert "This suite gets one such round a red, however many builds this round of the " \
            "delivery makes." in said


def test_a_second_build_of_the_same_code_that_is_red_on_something_else_is_no_proof():
    """As after `Build it again`: what it shows is new, and a fixer looks at it first."""
    theirs = fixer("issues", "unplaced")
    for then, back in ((T2, False), (T1, True)):
        with builds(lists_red(T1), fixers=[theirs]) as d:
            d.stops("delivery_red")
            r = d.again([theirs], commands={FOLLOW: [lists_red(T1), lists_red(then)]})
            [ask] = d.stops("delivery_red").asks
            assert r.did.count("push App") == 1 and not r.script
            body = flat(ask["body"])
            assert ask["recommend"] == ("Fix it in this slice" if back else "Build it again")
            assert ("a second build of the same code was red on it too" in body) is back
            assert ("A build of the same code before this one was red on something else, so this "
                    "red is a new one. I recommend another build of the same commit" in body
                    ) is not back


def test_a_second_build_red_on_something_else_is_not_the_phases_that_changed_nothing():
    """The phase of the first red left the code as it was, and the operator had it built again."""
    with builds(lists_red(T1), lists_red(T1), fixers=[OURS]) as d:
        d.deliver()
        d.merges("2")
        assert "P2 was appended for it, and nothing more is left" in flat(
            d.stops("delivery_red").asks[0]["body"])
        r = d.again([fixer("issues", "unplaced")],
                    commands={FOLLOW: [lists_red(T1), lists_red(T2)]})
        [ask] = d.stops("delivery_red").asks
        assert not r.script and "P2" not in ask["body"]
        assert "The test-fixer did not settle it" in ask["body"]
        # and the first one back beside the second has its phase named, and what is new
        d.again(commands={FOLLOW: [lists_red(T2), lists_red(T1, T3)]})
        [ask] = d.stops("delivery_red").asks
        assert f"left to push in App. No phase was for `{T3}`, red beside it. I recommend " \
            "fixing it here" in flat(ask["body"])


# -- the answer ------------------------------------------------------------------

def test_an_answer_funds_a_phase_for_the_red_it_was_given_on_and_no_other():
    with builds(lists_red(T1), lists_red(T1), fixers=[OURS]) as d:
        d.deliver()
        merge_last(d)
        d.stops("red_question")
        r = d.again([OURS], commands={FOLLOW: [lists_red(T2), lists_red(T1)]})
        assert d.deliver() is True          # acted on with no build
        assert r.script and rows_on(d)[1] == [{"tests": [T1], "stages": []}]
        merge_last(d)
        assert d.deliver() is True and not r.script, "another red has its fixer"
        assert "red again" not in section(d, "4")
        merge_last(d)
        assert "P2 and P3 were appended for it" in d.stops("red_question").asks[0]["body"]


class Alone:
    """What `answered` asks of a loop."""

    def __init__(self, question):
        self.state = {"red_question": question}

    def _is_shared(self, root):
        return False


def test_an_answer_on_a_builds_red_holds_for_that_build():
    """Whatever run has the same suite red on the same commits; the other runs' reds are their
    suite, as they were, and so is a question that an older plugin put."""
    name, commits = "Delivery r1's build of App at abc", {"/work/App": "abc"}
    row = {"repo": "/work/App", "component": "app", "verb": "test"}
    for asked, of_build, run, builds_row, holds in (
            (name, True, name, True, True),
            (name, True, "Delivery r1's build 2 of App at abc", True, False),
            (1, False, name, True, False),
            ("Delivery r1's gate", False, name, True, False),
            (name, True, 2, False, False),
            (name, True, "Delivery r1's gate", False, False),
            ("Delivery r1's gate", False, 2, False, True),
            (name, False, name, True, True)):
        loop = Alone({"sweep": asked, "commits": commits, "rows": [["/work/App", "app", "test"]],
                      **({"build": True} if of_build else {})})
        assert red_run.answered(
            loop, {"run": run, "commits": commits},
            {**row, **({"build": {"tests": [T1]}} if builds_row else {})}) is holds, (asked, run)


# -- a red that passes here ------------------------------------------------------

def test_a_red_that_passes_here_is_its_components_and_links_the_run_that_ran_it():
    """And not the first component's, which ran none of its tests."""
    for has, target, linked in (
            ({"app": (T3,), "web": (T1, T2)}, "web", ["web"]),
            # a phase has one Target, and the two hold one test each
            ({"app": (T1,), "site": (T3,), "web": (T2,)}, None, ["app", "web"])):
        with builds(lists_red(T1, T2), lists_red(T1, T2), fixers=[OURS], has=has) as d:
            d.deliver()
            rec = d.r.state["red_phases"]["2"]
            whole = d.r._path_target(d.app)
            assert rec["target"] == (target or whole)
            merge_last(d)
            [ask] = d.stops("red_question").asks
            runs = d.slice_dir / "delivery" / "r2" / "App_follow"
            for component in has:
                line = f"- those tests alone here, in `{component}`, {2 if target else 1} " \
                    f"passed: {runs / f'App_{component}_test.log'}"
                for text in (ask["body"], "\n".join(rec["rows"][0]["evidence"]).replace(
                        "/r1/", "/r2/")):
                    assert (line in text) is (component in linked), text
                    assert text.count("those tests alone here") == len(linked)
            # what `Go on` accepts is the repo's, as it was
            assert "any red test of App for the rest of the run" in ask["options"][1]["line"]


def test_the_target_of_a_red_whose_component_another_repo_holds_is_that_repo():
    with builds() as d:
        d.r._held_elsewhere = lambda root: {"web": str(d.deploy)}
        for component, target in (("app", "app"), ("web", d.r._path_target(d.deploy))):
            assert d.r._row_target({
                "repo": str(d.app), "component": None, "verb": "test",
                "build": {"tests": [T1], "ran": [{"component": component, "tests": 1}]}}) == target


def test_the_stages_a_build_names_are_in_what_it_left():
    with builds(lists_red(stages=[IMAGE, SUITE]), fixers=[fixer("issues", "unplaced")]) as d:
        [ask] = d.stops("delivery_red").asks
        said = f"- the stages it named as failed: `{IMAGE}`, `{SUITE}`"
        assert said in ask["body"] and said in flat(prompts(d.r, "test-fixer")[0])


# -- over a stop -----------------------------------------------------------------

def test_another_red_whose_fixer_a_stop_cut_short_has_its_phase_on_the_resume():
    def halts(loop):
        raise Halted("the usage limit")
    with builds(lists_red(T1), lists_red(T2), red_here=(T1, T2),
                fixers=[OURS, fixer("issues", "in_slice", effect=halts)]) as d:
        d.deliver()
        merge_last(d)
        with contextlib.suppress(Halted):
            d.deliver()
        d.again()           # the red is the slice's by the driver's own runs
        quiet(d.r._finish_sweep_fixer)
        assert [on["tests"] for [on] in rows_on(d)] == [[T1], [T2]]


def test_a_run_that_an_older_plugin_began_goes_on_as_it_did():
    """Its record has neither what a red is known by nor a build's stages and runs: the same suite
    red again is the operator's, and nothing fails on it."""
    with builds(lists_red(T1), lists_red(T2), fixers=[OURS]) as d:
        d.deliver()
        merge_last(d)

        def older():
            path = d.slice_dir / "state.json"
            state = load_state(d.slice_dir)
            for rec in state["red_phases"].values():
                for row in rec["rows"]:
                    row.pop("on", None)
            for rec in state["base_dispatches"]:
                rec.pop("on", None)
            for rnd in state["delivery"]["rounds"]:
                for row in (row for run in rnd["reds"] for row in run["results"]):
                    row["build"].pop("stages", None)
                    row["build"].pop("ran", None)
            state.get("red_question", {}).pop("build", None)
            path.write_text(json.dumps(state))
        older()
        d.again(commands={FOLLOW: [lists_red(T2)]})
        assert "P2 was appended for it" in d.stops("red_question").asks[0]["body"]
        older()
        d.again()
        assert d.deliver() is True
        assert "P2 was appended for it before this one, and it is red again. The operator" \
            in section(d, "3")
        assert "- those tests alone here (flaky: passed on re-run): " in "\n".join(
            d.r.state["red_phases"]["3"]["rows"][0]["evidence"])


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
