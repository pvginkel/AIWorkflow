"""Tests for fixes_reds.py: a red of the fixes pass's gate and of a build, whose it is, and what
the test-fixer makes of it.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_reds.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_delivery import FOLLOW, T1, fixer, fixes, lists_red, prompts  # noqa: E402
from testkit_fixes import FIXES  # noqa: E402
from testkit_fixes_delivery import APP, fix, fixing  # noqa: E402
from testkit_slice import flat, load_state  # noqa: E402

# -- a red gate ----------------------------------------------------------------

def test_a_red_that_is_green_on_the_same_tree_is_nobodys():
    with fixing(delivery_gates=[False]) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.r.did[:2] == [f"gate {APP}"] * 2
        assert not p.r.ran_without and not p.r.spawned and not p.entered()


def test_a_red_that_is_there_without_the_fixes_holds_nothing_up():
    """It is entered once, whatever tree it is met on, and asks for its card:
    nobody reads the report again."""
    with fixing(delivery_gates=[False] * 4, without=[False] * 2) as p:
        theirs = []
        assert p.delivers(prep=lambda r: r.gate_at.update(
            {3: p.moves(APP, tips=theirs)})) == {"B1": "landed"}
        # met before origin's commit came in, and again on it
        assert p.r.ran_without == [(APP, p.start[APP]), (APP, theirs[0])]
        assert not p.r.spawned and p.out(APP)[-1] == fix("B1")
        [entry] = p.entered()
        assert entry["kind"] == "defect" and not entry.get("strike")
        assert entry["proposal"].startswith("card: ")
        assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()


def test_its_entry_says_what_the_full_test_run_made_of_it():
    """That run did not leave it red, or never ran it, where it left the
    component's app out."""
    for left_out, said in (
            ([], "The slice's full test run did not leave it red."),
            (["core"], "The slice's full test run did not leave it red."),
            (["root"], "The slice's full test run did not run it, since it "
                       "left that app out.")):
        with fixing(delivery_gates=[False] * 2, without=[False]) as p:
            state = load_state(p.slice_dir)
            state["gate_sweep"] = {"run": 1, "results": [], "left_out": [
                {"repo": str(p.repos[APP]), "app": app, "components": []}
                for app in left_out]}
            (p.slice_dir / "state.json").write_text(json.dumps(state))
            assert p.delivers() == {"B1": "landed"}
            [entry] = p.entered()
            assert said in flat(" ".join(entry["body"])), left_out


def test_a_red_the_test_fixer_settles_goes_out_with_the_fixes():
    with fixing(delivery_gates=[False] * 2,
                script=[fixer("clean", "in_slice", fixes())]) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.r.ran_without == [(APP, p.start[APP])]
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
        assert p.fx["entries"]["B1"]["commit"] == p.head(APP, "main~1")
        assert p.r.did.index("test-fixer") < p.r.did.index(f"push {APP}")


def test_the_test_fixer_is_told_whose_the_red_is_and_what_becomes_of_it():
    """No phase of the slice made it, and none takes what the round leaves."""
    with fixing(delivery_gates=[False, False],
                script=[fixer("issues", "in_slice")]) as p:
        p.delivers()
        [said] = map(flat, prompts(p.r, "test-fixer"))
        assert said.startswith("The close-out of slice 074_test_slice is "
                               "answered, and its fixes pass has made")
        assert f"`{p.start[APP]}`, the commit of {FIXES} that the fixes " \
            "stand on" in said
        assert f"git diff {p.start[APP]}..{p.head(APP, FIXES)}" in said
        assert "leaves the fixes out" in said and "appends a phase" not in said
    with fixing(here=[[T1]], commands={FOLLOW: [lists_red(T1)]},
                script=[fixer("issues", "in_slice")]) as p:
        p.stops(4, "delivery_red")
        [said] = map(flat, prompts(p.r, "test-fixer"))
        assert "becomes a phase" not in said and "appends a phase" not in said
        assert "the commit before the slice" not in said


def test_a_red_the_test_fixer_leaves_leaves_the_fixes_out():
    with fixing(delivery_gates=[False] * 2,
                script=[fixer("issues", "in_slice",
                              summary="test_page wants the old word")]) as p:
        assert p.delivers() == {"B1": "carded"}
        assert not p.pushes and p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "test_page wants the old word" in p.card("B1")


def test_a_red_after_the_test_fixers_round_has_no_second_one():
    with fixing(delivery_gates=[False] * 4,
                script=[fixer("clean", "in_slice", fixes())]) as p:
        assert p.delivers() == {"B1": "carded"}
        assert p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"), "local: src/fix.py")


def test_a_red_lint_or_build_of_the_fixes_has_no_test_fixer():
    for verb in ("lint", "build"):
        with fixing(delivery_gates=[False] * 2) as p:
            assert p.delivers(prep=lambda r, verb=verb: setattr(
                r, "gate_cmd", f"kc project {verb} --project app")) == {
                    "B1": "carded"}
            assert not p.r.spawned and p.out(APP) == []
            assert p.kept_on_its_branch(APP, fix("B1"))
            assert f"kc project {verb}" in p.card("B1")


def test_the_lease_is_let_go_while_a_red_of_the_gate_is_looked_into():
    """The second look runs the gate as long again."""
    held = []
    with fixing(delivery_gates=[True, False, False], without=[False]) as p:
        assert p.delivers(prep=lambda r: r.gate_at.update(dict.fromkeys(
            (1, 2, 3), lambda r: held.append(r.devlock.held)))) == {
                "B1": "landed"}
        assert held == [False, True, False]
        assert p.r.ran_without and p.r.leased == [True] * 2


def test_a_red_of_a_suite_the_full_run_noted_is_told_from_the_fixes():
    """Nothing the runs left says which test it is, so the run without the
    fixes does. Red there, it has its entry already."""
    def noted(slice_dir):
        state = load_state(slice_dir)
        log = slice_dir / "noted.log"
        log.write_text("red\n")
        repo = next(iter(state["bases"]))
        state["noted_reds"] = [{
            "repo": next(k for k in state["bases"] if k.endswith("/repo")),
            "component": "app", "entry": None, "sweep": 1, "head": repo,
            "logs": [str(log)]}]
        (slice_dir / "state.json").write_text(json.dumps(state))

    for green, came in ((True, "carded"), (False, "landed")):
        with fixing(delivery_gates=[False] * 2, without=[green],
                    script=[fixer("issues", "in_slice")] * green) as p:
            noted(p.slice_dir)
            assert p.delivers() == {"B1": came}
            assert p.r.ran_without == [(APP, p.start[APP])]
            assert not p.entered()
            if not green:
                assert "but for `kc project test --project app`, whose red is " \
                    "not the fixes'" in p.did("B1")


def test_a_card_says_what_the_run_without_the_fixes_came_to():
    for came, said in (("green", "and green without them"),
                       ("other_red", "without them it is red on other tests"),
                       ("not_run", "the run without them says nothing of it")):
        with fixing(delivery_gates=[False] * 2) as p:
            assert p.delivers(prep=lambda r, came=came: (
                setattr(r, "gate_cmd", "kc project lint --project app"),
                setattr(r, "_red_without",
                        lambda *a: (came, Path("without.log"))))) == {
                            "B1": "carded"}
            assert said in p.card("B1")


# -- a red build --------------------------------------------------------------

def test_a_red_build_the_test_fixer_settles_is_built_again_with_its_commit():
    with fixing(here=[[T1]], script=[fixer("clean", "in_slice", fixes())],
                commands={FOLLOW: [lists_red(T1)]}) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}", f"tests {APP}",
                           "test-fixer", f"push {APP}", f"{FOLLOW} {APP}"]
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
        assert p.pushes == [(APP, True, "build_red"), (APP, True, "delivered")]
        assert p.fx["entries"]["B1"]["commit"] == p.head(APP, "main~1")
        assert "followed to their end" in p.did("B1")


def test_a_red_the_operator_accepted_in_the_run_is_not_the_passs():
    """They let the slice go on to its push with it. A red of that suite
    behind it goes to the test-fixer, and then to them."""
    accept = "## Driver rulings\n\n- accept app test — 'go on'"
    with fixing(plan=accept, here=[[T1]],
                commands={FOLLOW: [lists_red(T1)]},
                script=[fixer("issues", "in_slice")]) as p:
        p.stops(4, "delivery_red")
        assert f"`{T1}`" in p.ask["body"]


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
