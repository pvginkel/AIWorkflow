#!/usr/bin/env python3
"""Tests for fixes_delivery.py: the fixes pass's delivery as a whole, one that
stands stopped, the operator's two answers to it, and a kill. Each step of it
has a suite of its own, test_fixes_<subject>.py. All of them run over the
scripted loop of testkit_loop.py and Delivery's own (testkit_delivery.py), in
real git, each repo with a bare origin; no session, no suite and none of a
project's commands runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_delivery.py` or via pytest.
"""

import contextlib
import itertools
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out_edits  # noqa: E402
import fixes_events  # noqa: E402
import fixes_round  # noqa: E402
import loop_halts  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    dies_unasked,
    fixer,
    left_running,
    lists_red,
    quiet,
)
from testkit_driver import patched, run_loop  # noqa: E402
from testkit_fixes import FIXES, reports  # noqa: E402
from testkit_fixes_delivery import (  # noqa: E402
    AGAIN,
    APP,
    CHECKED,
    GO,
    LEAVE,
    SIB,
    TWO,
    Killed,
    PassLoop,
    conf,
    enters,
    fix,
    fixing,
    labels,
    page,
    raises,
    refuses,
)
from testkit_git import local_commit, sh  # noqa: E402
from testkit_loop import run_to_exit  # noqa: E402

# -- delivered -----------------------------------------------------------------

def test_the_fixes_are_gated_pushed_and_followed_repo_by_repo():
    with fixing(fixes=TWO) as p:
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {SIB}", f"{FOLLOW} {SIB}",
                           f"push {APP}", f"{FOLLOW} {APP}"]
        assert p.r.leased == [True] * 4
        for eid, repo in TWO:
            assert p.out(repo) == [fix(eid)]
            assert not sh(p.repos[repo], "branch", "--list", FIXES)
            assert p.entry(eid)["strike"]["commit"] == p.head(repo)
            did = p.did(eid)
            assert "the fixes pass's gate green over it (delivery_gate_r" in did
            assert "pushed, its build and its rollout followed to their end" \
                in did
        assert (p.fx["outcome"], p.fx["reason"]) == ("landed", None)
        assert p.lines()[1:] == [f"landed: B1 {p.head(SIB)}",
                                 f"landed: B2 {p.head(APP)}"]


def test_a_repo_the_plan_holds_is_neither_branched_nor_pushed():
    with fixing(plan=f"## Push holds\n\n- ../{SIB} — the operator's") as p:
        held = local_commit(p.repos[SIB], "kept.yaml")
        branches = []
        assert p.delivers(also=[lambda _: branches.append(
            sh(p.repos[SIB], "branch", "--list", FIXES))]) == {"B1": "landed"}
        assert branches == [""] and str(p.repos[SIB]) not in p.fx["repos"]
        assert f"gate {SIB}" not in p.r.did and p.out(SIB) == []
        assert p.head(SIB) == held


def test_a_fix_in_the_spec_repo_alone_makes_no_round():
    with fixing() as p:
        assert p.delivers(wrap_ups=[(reports(p.made), page(p))]) == {
            "B1": "landed"}
        assert not p.r.did and not p.state["delivery"]["rounds"]
        assert p.fx["entries"]["B1"]["commit"] == p.made[0][1]
        assert "no gate of the fixes pass covers the spec repo" in p.did("B1")
        for repo in (APP, SIB):
            assert p.head(repo) == p.start[repo]
            assert not sh(p.repos[repo], "branch", "--list", FIXES)


def test_a_pass_is_told_from_the_run_before_it():
    """The run pushed that repo too, and gated it. Nothing of that is the
    pass's: its red leaves the fix out, with no push of the pass's."""
    def ran(p):
        state, root = p.state, str(p.repos[APP])
        state["delivery"] = {
            "gate_runs": 4, "gates": {}, "unsettled": {}, "rounds": [{
                "round": 1, "merged": 2, "accepted": [], "checks": [],
                "reds": [], "refused": {}, "outcome": "delivered",
                "why": None, "pushes": [{
                    "repo": root, "base": "main", "from": p.start[APP],
                    "commit": p.start[APP], "pushed": True, "push": None,
                    "follow": None, "outcome": "delivered"}]}]}
        (p.slice_dir / "state.json").write_text(json.dumps(state))
    with fixing(delivery_gates=[False] * 2,
                script=[fixer("issues", "in_slice")]) as p:
        ran(p)
        assert p.delivers() == {"B1": "carded"}
        assert p.out(APP) == [] and p.pushes == [(APP, True, "delivered")]
        assert "on origin" not in p.card("B1")
    with fixing() as p:
        ran(p)
        assert p.delivers() == {"B1": "landed"}
        assert "gate green over it (delivery_gate_r" in p.did("B1")


# -- a pass that stands stopped -----------------------------------------------

def test_a_start_that_pilots_halt_refuses_ends_what_the_pass_had_left():
    with fixing(commands={FOLLOW: [3, 3]}) as p, tempfile.TemporaryDirectory(
            ) as tmp:
        p.stops(3, "blocked")
        halt = Path(tmp) / "halt"
        halt.write_text("")
        with patched(loop_halts, HALT_FILE=halt), left_running(
                p.slice_dir) as left:
            before = p.log()
            assert p.run() == 7 and not p.r.did
            assert left.poll() is not None or left.wait(timeout=1)
            assert p.log() == before


def test_the_halt_and_an_interrupt_leave_the_pass_to_its_own_command():
    for cut, code in ((Halted("while the build ran"), 7),
                      (KeyboardInterrupt(), 130)):
        with fixing(fixes=TWO, commands={FOLLOW: [raises(cut)]}) as p:
            p.ends_at(code)
            assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
            assert p.delivers() == {"B1": "landed", "B2": "landed"}
            assert p.steps == [f"{FOLLOW} {SIB}",
                               f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_halt_as_the_build_is_followed_leaves_the_follow_owed():
    with fixing(fixes=TWO, commands={FOLLOW: [raises(Halted("there"))]}) as p:
        p.ends_at(7)
        p.moves(APP, "a.txt", "theirs\n")()
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.steps == [f"{FOLLOW} {SIB}"]
        assert "followed to their end" in p.did("B1")


def test_pilots_halt_before_the_push_keeps_everything_here():
    with fixing() as p, tempfile.TemporaryDirectory() as tmp:
        halt = Path(tmp) / "halt"
        with patched(loop_halts, HALT_FILE=halt):
            p.ends_at(7, prep=lambda r: r.gate_at.update(
                {1: lambda _: halt.write_text("")}))
            assert p.waits_on_its_branch(APP, fix("B1"))
            assert p.run() == 7 and not p.r.did, "the halt holds"
            halt.unlink()
            assert p.delivers() == {"B1": "landed"}


def test_a_run_is_not_resumed_over_a_pass_that_stands_stopped():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        before = (p.slice_dir / "state.json").read_text()
        loop = PassLoop(p.slice_dir, (), resume=True, repo_root=p.w.repo)
        assert quiet(lambda: run_to_exit(loop)) == 2
        assert (p.slice_dir / "state.json").read_text() == before
        assert p.delivers() == {"B1": "landed"}


# -- the operator's two answers ------------------------------------------------

def test_leaving_out_keeps_what_is_on_origin():
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        assert p.delivers(answer=("leave-out", "the chart is wrong too")) == {
            "B1": "landed", "B2": "carded"}
        assert not p.r.did
        assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
        assert p.head(SIB) != p.start[SIB]
        assert "its rollout failed" in p.did("B1")
        assert p.kept_on_its_branch(APP, fix("B2"))
        assert "the chart is wrong too" in p.card("B2")
        assert not sh(p.repos[SIB], "branch", "--list", FIXES)


def test_an_answer_with_no_word_beside_it_is_that_answer():
    """An option can be picked alone. The plain command, for which it was
    taken, pushed what the operator had just left out."""
    red = {"commands": {FOLLOW: [lists_red()]},
           "script": [fixer("issues", "unplaced")]}

    def command(p, *given):
        """The pass's own command, its options read as `main` reads them."""
        got = []
        with patched(run_loop.RunLoop, fixes=lambda loop: got.append(
                loop.fixes_answer)), patched(sys, argv=[
                    "run_loop.py", "fixes", str(p.slice_dir), *given]):
            quiet(run_loop.main)
        return got[0]

    for option, states in ((LEAVE, {"B1": "landed", "B2": "carded"}),
                           (GO, {"B1": "landed", "B2": "landed"})):
        with fixing(fixes=TWO, **red) as p:
            p.stops(4, "delivery_red")
            assert option in labels(p.ask)
            answer = command(p, "--leave-out" if option == LEAVE else
                             "--go-on", "")
            assert answer and command(p) is None
            assert p.delivers(answer=answer) == states
            assert (p.out(APP) == []) is (option == LEAVE)
            assert f"push {SIB}" not in p.r.did, "and no build made again"
            if option == LEAVE:
                assert "the operator left it out" in p.card("B2")


def test_an_answer_whose_command_does_not_start_the_pass_is_kept():
    """Pilot's halt stood, or the spec repo was off its base. The command after
    it carries no answer: it pushed what the operator had just left out, and
    asked them again about the build they had gone on over."""
    answers = ((("leave-out", "a card for it"), "carded"),
               (("go-on", "a card for it"), "landed"))
    for halted, (answer, came) in itertools.product((True, False), answers):
        with fixing(fixes=TWO, commands={FOLLOW: [lists_red()]},
                    script=[fixer("issues", "unplaced")]) as p, \
                tempfile.TemporaryDirectory() as tmp:
            p.stops(4, "delivery_red")
            halt = Path(tmp) / "halt"
            if halted:
                halt.write_text("")
            else:
                sh(p.w.specs, "checkout", "-q", "-b", "elsewhere")
            with patched(loop_halts, HALT_FILE=halt):
                assert p.run(answer=answer) == (7 if halted else 3)
            assert not p.r.did
            if not halted:
                sh(p.w.specs, "checkout", "-q", "main")
            assert p.delivers(commands={FOLLOW: [
                0 if came == "landed" else lists_red()]}) == {
                    "B1": "landed", "B2": came}
            assert f"{FOLLOW} {SIB}" not in p.r.did, "the build is gone on over"
            assert (p.out(APP) == []) is (came == "carded")


def test_an_answer_is_refused_where_the_pass_is_not_in_its_delivery():
    answers = ("go-on", "fine"), ("leave-out", "no")
    with fixing() as p:
        for answer in answers:          # no pass began
            p.refused(answer)
        assert "fixes" not in p.state
        p.r = None
        assert p.run(also=[raises(KeyboardInterrupt())]) == 130
        for answer in answers:          # cut short in its session
            p.refused(answer)
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        for answer in answers:          # over
            p.refused(answer)


def test_going_on_is_refused_at_a_stop_that_no_push_is_behind():
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(due="push")])
        p.refused(("go-on", "it is public"))
        [entry] = p.entered()
        close_out_edits.add_note(p.slice_dir, entry["id"], "run-slice", "Public.",
                                 clears="push")
        p.stops(3, "blocked", prep=refuses)
        p.refused(("go-on", "push it"))
        assert p.delivers() == {"B1": "landed"}


def test_an_answer_given_twice_is_about_the_push_it_was_given_for():
    """The command cut short behind the first repo's red rollout, and run again
    as it was: the second one's rollout is no part of what they answered."""
    answer = "go-on", "the node is down"
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        p.ends_at(130, answer=answer,
                  commands={FOLLOW: [raises(KeyboardInterrupt())]})
        assert p.out(APP) == [fix("B2")]
        p.stops(4, "rollout_failed", answer=answer, commands={FOLLOW: [2]})
        # and is looked at again, as any that nobody went on over
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert "its rollout failed" in p.did("B1")
        assert "followed to their end" in p.did("B2")


def test_an_answer_outlives_a_stop_behind_it():
    """The push behind the one it is about is refused: the command that takes
    the pass up from there carries no answer, and asks for none again."""
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        p.stops(3, "blocked", answer=("go-on", "the node is down"),
                prep=refuses)
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its rollout failed" in p.did("B1")


def test_leaving_out_holds_once_its_command_was_started():
    """Cut short in the setup of its repos. The command that `wait` names from
    then on carries no answer, and pushed what they had said to leave out."""
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        p.ends_at(130, answer=("leave-out", "the chart is wrong too"),
                  setup_rcs=[KeyboardInterrupt()])
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.out(APP) == [] and "chart is wrong too" in p.card("B2")


def test_going_on_after_a_look_that_was_cut_short_is_no_other_look():
    """The answer is about the push the pass stopped on. A second look at it
    that was cut short has said nothing new."""
    for end, reason, fixers in ((2, "rollout_failed", 0),
                                (lists_red(), "delivery_red", 1)):
        with fixing(commands={FOLLOW: [end]}, script=[
                fixer("issues", "unplaced")] * fixers) as p:
            p.stops(4, reason)
            p.ends_at(130, commands={FOLLOW: [raises(KeyboardInterrupt())]})
            assert p.delivers(answer=("go-on", "fine"), commands={
                FOLLOW: [end]}) == {"B1": "landed"}, reason
            assert f"push {APP}" not in p.steps


def test_going_on_over_a_rollout_says_nothing_of_a_red_build_before_it():
    """Somebody had it built again by hand, and the same commit was green."""
    with fixing(commands={FOLLOW: [lists_red()]},
                script=[fixer("issues", "unplaced")]) as p:
        p.stops(4, "delivery_red")
        p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
        assert p.delivers(answer=("go-on", "the node is down")) == {
            "B1": "landed"}
        assert "its build green and its rollout failed" in p.did("B1")


def test_a_follow_that_never_tells_is_not_asked_for_again_once_left_out():
    with fixing(fixes=TWO, commands={FOLLOW: [3, 3]}) as p:
        p.stops(3, "blocked")
        assert p.delivers(answer=("leave-out", "leave it")) == {
            "B1": "landed", "B2": "carded"}
        assert not p.r.did
        assert "not followed to the end of its build" in p.did("B1")


# -- a kill --------------------------------------------------------------------

def test_a_kill_before_the_first_round_loses_nothing():
    with fixing(fixes=TWO) as p:
        with patched(fixes_round, _round=raises(Killed())):
            p.killed()
        assert p.subjects(APP) == [] == p.out(APP)
        assert p.subjects(APP, FIXES) == [fix("B2")]
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(SIB) == [fix("B1")] and p.out(APP) == [fix("B2")]


def test_a_kill_before_a_question_on_a_red_build_has_it_asked():
    red = {"script": [fixer("issues", "unplaced")]}
    with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
        assert p.run(prep=dies_unasked()) == 130
        p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()]})
        assert p.out(APP) == [fix("B1")] and not p.r.spawned
        assert p.ask["recommend"] == AGAIN


def test_an_interrupt_between_a_questions_record_and_its_exit_has_it_put():
    """The stop is on record and its document written, and nobody registered
    it: the plain command is no answer to it, and starts no build."""
    red = {"script": [fixer("issues", "unplaced")]}
    for cut in (KeyboardInterrupt(), Killed()):
        def dies(loop, cut=cut):
            real = loop._save_state

            def save():
                real()
                if (loop.state.get("fixes") or {}).get("stops"):
                    raise cut
            loop._save_state = save
        with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
            if isinstance(cut, Killed):
                p.killed(prep=dies)
            else:
                with contextlib.suppress(KeyboardInterrupt):
                    p.run(prep=dies)
                assert p.state["exit"]["code"] == 130
            p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()]})
            assert p.out(APP) == [fix("B1")] and not p.r.spawned
            assert p.delivers(commands={FOLLOW: [lists_red(), 0]}) == {
                "B1": "landed"}
            assert len(p.out(APP)) == 2, "and now it is their answer"


def test_a_kill_behind_the_round_looks_at_nothing_again():
    """As the events of a failed rollout are struck, with the branches gone or
    kept by then: in a project that does not push, too."""
    dies = {"_close_events": raises(Killed())}
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        with patched(fixes_events, **dies):
            p.killed(answer=("leave-out", "the chart is wrong too"))
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert not p.r.did and len(p.state["delivery"]["rounds"]) == 1
    with fixing(conf(push=False)) as p:
        with patched(fixes_events, **dies):
            p.killed()
        assert p.delivers() == {"B1": "landed"} and not p.r.did
        assert p.subjects(APP) == [fix("B1")]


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
