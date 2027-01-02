"""Tests for fixes_questions.py: each question the fixes pass stops on, what it offers and
recommends, and what an answer to it does.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_questions.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import delivery_checks  # noqa: E402
import kc_environment  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, T1, T2, fixer, fixes, lists_red  # noqa: E402
from testkit_fixes import FIXES, doing  # noqa: E402
from testkit_fixes_delivery import (  # noqa: E402
    AGAIN,
    APP,
    CHECKED,
    GO,
    LEAVE,
    SIB,
    TWO,
    conf,
    enters,
    fix,
    fixing,
    labels,
    raises,
)
from testkit_git import commit_file, sh  # noqa: E402
from testkit_slice import flat, load_state  # noqa: E402


def of_a_phase(ask):
    """Whether an option speaks of one: the fixes' branch is named as one."""
    return "phase" in json.dumps(ask["options"]).replace(FIXES, "")


# -- a check that holds the push -----------------------------------------------

def test_a_check_that_holds_the_push_stops_the_pass_until_it_passes():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.steps == [f"{SCAN} {APP}"] and p.out(APP) == []
        assert labels(p.ask) == ["Clear it", "Accept it", LEAVE]
        assert p.ask["options"][:2] == [delivery_checks.CLEAR, delivery_checks.ACCEPT]
        assert p.ask["recommend"] == "Clear it"
        # nobody but the check lets a push past it
        p.refused(("go-on", "it is nothing"))
        p.stops(4, "delivery_hold", commands={SCAN: [1]})
        assert p.steps == [f"{SCAN} {APP}"] and p.out(APP) == []
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{SCAN} {APP}", f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_fix_cannot_take_the_check_off_its_own_push():
    """The driver reads the table as it starts, so the second launch had none."""
    def unchecks(repo):
        def effect(loop):
            commit_file(repo, ".aiworkflowrc", conf(), "B1: the table, edited")
        return effect

    for fixes_in in (APP, SIB):
        with fixing(conf(app=("before", "follow"), sib=("before", "follow")),
                    fixes=(("B1", fixes_in),), commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold", also=[unchecks(p.repos[APP])]
                    if fixes_in == APP else [])
            if fixes_in == SIB:         # an edit nobody committed
                (p.repos[APP] / ".aiworkflowrc").write_text(conf())
            p.stops(4, "delivery_hold", commands={SCAN: [1]})
            assert p.out(fixes_in) == []


# -- an entry owed before the push ---------------------------------------------

def test_an_entry_the_passs_session_owes_before_the_push_stops_it():
    for owes in ({"due": "push"}, {"area": "sensitive"}):
        with fixing() as p:
            p.stops(4, "owed_hold", also=[enters(**owes)])
            assert not p.steps and p.out(APP) == []
            [entry] = p.entered()
            assert p.ask["id"] == entry["id"]
            assert labels(p.ask) == [LEAVE, GO]
            assert p.ask["recommend"] == LEAVE
            # it holds until somebody clears it
            p.stops(4, "owed_hold")
            assert not p.steps
            close_out_edits.add_note(p.slice_dir, entry["id"], "run-slice",
                                     "The operator: they are public.", clears="push")
            assert p.delivers() == {"B1": "landed"}
            assert p.out(APP) == [fix("B1")]


def test_a_sensitive_entry_on_a_repo_no_phase_landed_in_stops_the_pass_too():
    """The run has the repo for a commit that a phase made beside its Target,
    and the pass pushes its fix there."""
    def plant(slice_dir):
        state = load_state(slice_dir)
        root = Path(state["phases"].pop("2")["landed"]["root"])
        sha = commit_file(root, "chart.yaml", "P1's\n", "P1: the chart")
        sh(root, "push", "-q")
        state["phases"]["1"]["outside_commits"] = [
            {"repo": str(root), "sha": sha}]
        (slice_dir / "state.json").write_text(json.dumps(state))

    for label in (SIB, f"../{SIB}"):
        with fixing(fixes=(("B1", SIB),), plant=plant) as p:
            p.stops(4, "owed_hold", also=[enters(area="sensitive", repo=label)])
            assert p.out(SIB) == [], label


def test_leaving_the_fixes_out_over_an_owed_entry_keeps_the_entry():
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(due="push")])
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"))
        [entry] = p.entered()
        assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()


def test_an_entry_from_before_the_pass_never_stops_it():
    """The operator was asked before the slice went out, or has answered the
    report, a sensitive one nobody ruled on included."""
    def plant(slice_dir):
        enters("An address stood there before", area="sensitive")(slice_dir)
        enters("Owed since the run", due="push")(slice_dir)
    with fixing(plant=plant) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.fx["known"] == ["B1", "B2", "B3"]
        assert p.lines()[1:] == [f"landed: B1 {p.head(APP)}"]


def test_an_action_the_session_owes_is_struck_once_its_check_holds():
    def owes(path):
        return enters("Put the key there", section="action", due="push",
                      check=f"file ../specs:{path}", proposal="Put it there.")
    with fixing() as p:
        assert p.delivers(also=[owes("design.md")]) == {"B1": "landed"}
        [entry] = p.entered()
        assert entry["strike"]["by"] == "the run loop"
        assert p.lines()[1:] == [f"landed: B1 {p.head(APP)}"]
    with fixing() as p:
        p.stops(4, "owed_hold", also=[owes("key.txt")])
        assert p.ask["kind"] == "action" and p.out(APP) == []
        (p.w.specs / "key.txt").write_text("k\n")
        assert p.delivers() == {"B1": "landed"}


def test_what_the_test_fixer_enters_is_held_against_the_push_too():
    with fixing(delivery_gates=[False] * 2, script=[fixer(
            "clean", "in_slice", doing(fixes(), enters(due="push")))]) as p:
        p.stops(4, "owed_hold")
        assert p.out(APP) == [] and not p.steps[1:]


def says(verb, eid, *args):
    """The session's word on an entry, by the tool its dispatch names."""
    def effect(loop):
        assert close_out.main([verb, str(loop.slice_dir), eid, *args]) == 0
    return effect


SECRET = "the commit of this fix holds a password, which no later one takes out"


def test_what_the_session_writes_on_an_entry_it_fixes_is_held_too():
    """It is a note on that entry, never one of its own. A note that asks for
    nothing holds nothing, nor does what stood there before the pass."""
    def plant(slice_dir):
        with close_out_store._writing(slice_dir) as store:
            store["entries"][0]["labels"]["area"] = "sensitive"
        close_out_edits.add_note(slice_dir, "B1", "wrap-up", "It names a host.",
                                 unsettled="push")

    for effect, held in (
            (says("note", "B1", "--by", "wrap-up", "--unsettled", "push",
                  "--text", SECRET), True),
            (says("note", "B1", "--by", "wrap-up", "--text", "A word."), False)):
        with fixing(plant=plant) as p:
            if not held:
                assert p.delivers(also=[effect]) == {"B1": "landed"}
                continue
            p.stops(4, "owed_hold", also=[effect])
            assert p.ask["id"] == "B1" and SECRET in p.ask["body"]
            assert "It names a host" not in p.ask["body"].split("since:")[1]
            assert p.waits_on_its_branch(APP, fix("B1"))
            close_out_edits.add_note(p.slice_dir, "B1", "run-slice", "Public.",
                                     clears="push")
            assert p.delivers() == {"B1": "landed"}
    with fixing() as p:
        p.stops(4, "owed_hold", also=[says(
            "amend", "B1", "--amended-by", "wrap-up", "--note", SECRET,
            "--due", "push")])
        assert p.delivers(answer=("leave-out", "it is one")) == {
            "B1": "carded"}
    with fixing() as p:         # and a label that has it owed says as much
        p.stops(4, "owed_hold", also=[says(
            "relabel", "B1", "--by", "wrap-up", "--note", SECRET,
            "--area", "sensitive")])
        assert p.delivers(answer=("leave-out", "it is one")) == {
            "B1": "carded"}


def test_a_stop_over_an_action_alone_can_be_ended_too():
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(
            "Turn the key", section="action", due="push")])
        assert p.ask["kind"] == "action"
        assert labels(p.ask) == ["Done", LEAVE]
        assert p.delivers(answer=("leave-out", "no key")) == {"B1": "carded"}


# -- a red build, and a failed rollout -----------------------------------------

def test_a_red_build_nobody_settles_is_asked_about_and_makes_no_phase():
    """Another build is worth it where nothing is red here."""
    for here, tests, placed, recommend in (
            ([], (), "unplaced", AGAIN),
            ([[]], (T1,), "unplaced", AGAIN),
            ([[T1]], (T1,), "in_slice", GO)):
        with fixing(here=here, script=[fixer("issues", placed)],
                    commands={FOLLOW: [lists_red(*tests)]}) as p:
            p.stops(4, "delivery_red")
            assert p.out(APP) == [fix("B1")]
            assert labels(p.ask) == [AGAIN, GO], "nothing waits to be left out"
            assert p.ask["recommend"] == recommend
            assert not of_a_phase(p.ask)
            assert set(p.state["phases"]) == {"1", "2"}


def test_a_red_build_is_looked_at_again_before_another_is_started():
    red = {"script": [fixer("issues", "unplaced")],
           "commands": {FOLLOW: [lists_red()]}}
    with fixing(**red) as p:
        p.stops(4, "delivery_red")
        made = p.head(APP)
        # somebody had it built, or it was a race: green by now
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == made
        assert "followed to their end" in p.did("B1")
    with fixing(**red) as p:
        p.stops(4, "delivery_red")
        made = p.head(APP)
        assert p.delivers(commands={FOLLOW: [lists_red()]}) == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}", f"push {APP}", f"{FOLLOW} {APP}"]
        assert p.head(APP, "main~1") == made and len(p.out(APP)) == 2
        assert not sh(p.repos[APP], "diff", "--stat", made, "main")
        assert p.fx["entries"]["B1"]["commit"] == made
        assert "followed to their end" in p.did("B1")


def test_a_second_red_build_of_the_same_code_is_worth_no_third():
    red = {"script": [fixer("issues", "unplaced")]}
    with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
        p.stops(4, "delivery_red")
        assert p.ask["recommend"] == AGAIN
        p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()] * 2}, **red)
        assert p.ask["recommend"] == GO and labels(p.ask) == [AGAIN, GO]
        assert "second build of the same code" in flat(p.ask["body"])
        assert p.delivers(answer=("go-on", "card it")) == {"B1": "landed"}
        assert not p.steps
        assert "its build red, and gone on over" in p.did("B1")


def test_a_second_build_red_on_something_else_is_worth_a_third():
    """The test-fixer looks at that red first, and the question says that it is
    a new one."""
    red = {"script": [fixer("issues", "unplaced")]}
    for then, went in ((T2, AGAIN), (T1, GO)):
        with fixing(commands={FOLLOW: [lists_red(T1)]}, **red) as p:
            p.stops(4, "delivery_red")
            p.stops(4, "delivery_red", commands={
                FOLLOW: [lists_red(T1), lists_red(then)]}, **red)
            assert p.r.did.count("test-fixer") == 1
            assert p.ask["recommend"] == went
            assert ("was red on something else, so this red is a new one" in
                    flat(p.ask["body"])) is (then == T2)


def test_going_on_over_a_red_build_pushes_the_repo_behind_it():
    with fixing(fixes=TWO, script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red()]}) as p:
        p.stops(4, "delivery_red")
        assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
        assert labels(p.ask) == [AGAIN, GO, LEAVE]
        assert not of_a_phase(p.ask)
        assert p.delivers(answer=("go-on", "I card the red")) == {
            "B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its build red, and gone on over at the operator's word" in \
            p.did("B1")
        assert "followed to their end" in p.did("B2")


def test_nothing_is_offered_to_be_left_out_once_every_repo_is_out():
    with fixing(commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        assert labels(p.ask) == ["Look again", GO]
        assert p.delivers(answer=("go-on", "fine")) == {"B1": "landed"}
        assert not p.steps
        assert "its rollout failed" in p.did("B1")


# -- a stop over the environment ----------------------------------------------

def test_a_gate_whose_service_ran_out_of_memory_can_be_left_out():
    kill = kc_environment.oom_killed_bailout(
        None, [{"name": "postgres"}], "`kc project test`", Path("x.log"),
        Path("."))
    with fixing() as p:
        p.stops(4, "service_oom_killed",
                prep=lambda r: r.gate_at.update({1: raises(kill)}))
        assert LEAVE in labels(p.ask)
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}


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
