"""Tests for delivery_rollouts.py: a rollout that failed, until somebody sees it come through, with
its entry in the close-out report; and a push that a later one overtook.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_rollouts.py` or via pytest.
"""

import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import delivery_rollouts  # noqa: E402
import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    T1,
    BuildLoop,
    broken_by,
    by_hand,
    conf,
    door,
    entries,
    fixer,
    lists_red,
    live,
    prompts,
    quiet,
    steps,
    third,
)
from testkit_driver import patched  # noqa: E402
from testkit_git import local_commit  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import entries_in_full, flat  # noqa: E402


def test_a_failed_rollout_is_the_test_phases_first_fact_and_the_rest_waits():
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        assert d.out(d.app) and not d.out(d.deploy)
        said = delivery_told.told(d.r)
        assert said.startswith("- First: the rollout of App did not come")
        assert "its build green and its ROLLOUT FAILED" in flat(said)
        assert f"- {d.deploy}: NOT PUSHED YET" in said
        # the driver's own entry, which the session amends to what it found
        log = d.rows[0]["follow"]["log"]
        report = entries_in_full(d.slice_dir)
        assert (f"See to the rollout of App at {d.head(d.app)[:12]}: it did not "
                "come through") in report
        assert f"output: {log}" in report
        assert f"> {FOLLOW}: its output" in report
        # found right after all: the loop owes the rest a round of its own
        assert delivery_rounds.owes(d.r) and not d.r._all_out()
        delivery_rounds.tested(d.r)
        assert d.deliver() is False
        assert d.out(d.deploy) and d.r._all_out()
        assert d.r.did.count("push App") == 1, "that push is ruled on"


def test_a_failed_rollout_is_one_event_whatever_stops_the_run_behind_it():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        d.r.state["delivery"]["rounds"][-1]["outcome"] = None   # killed there
        del d.r.state["delivery"]["rounds"][-1]["pushes"][-1]["event"]
        d.r._save_state()
        d.again()
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        assert [e["id"] for e in entries(d, "rollout of App")] == [
            d.rows[0]["event"]]


def test_with_no_test_phase_a_failed_rollout_is_looked_at_before_the_rest():
    """The next repo went out at once, and the run ended with an empty report
    (review of W4)."""
    with door(conf(test=False)) as d:
        seen = []

        def looks(loop):
            seen.append("push Deploy" in loop.did)
        clean = (*V["test_clean"], looks)
        assert d.runs([clean, clean], commands={FOLLOW: [2]}) == 0
        assert seen == [False, True] and d.out(d.deploy)
        first, last = map(flat, prompts(d.r, "test-agent"))
        assert "- First: the rollout of App did not come through" in first
        assert "- The driver delivers this slice: - " in first
        assert "procedure doc orders" not in first + last
        [entry] = entries(d, "the rollout of App at")
        assert "the rollout came through" in entry["strike"]["reason"]


# -- a rollout that failed, at the run's end -----------------------------------

def test_a_rollout_that_stays_broken_is_the_operators_at_the_runs_end():
    """The run ended clean with nothing in the document the operator reads, nor
    of what the session had found (review of W5)."""
    for config in (None, conf(test=False)):
        with door(config, ahead=("App",)) as d:
            def finds(loop):
                [entry] = entries(d, "the rollout of App")
                close_out_edits.amend_entry(
                    loop.slice_dir, entry["id"], amended_by="test-agent",
                    note="looked", body="The registry refuses the pull.")
            assert d.runs([(*V["test_clean"], finds)],
                          commands={FOLLOW: [2]}) == 0
            page = (d.slice_dir / "close-out.md").read_text()
            assert "## See to the rollout of App at" in page
            assert "The registry refuses the pull." in page
            assert "```action id=" in page and "Not reached" not in page
            said = flat(prompts(d.r, "test-agent")[0])
            assert "come through, as told below" in said
            assert "It is a finding. What the slice caused" in said
            assert "no `note` on that reaches them" in said


def test_a_rollout_a_later_push_cured_is_not_put_to_the_operator():
    """The driver looks at it again once everything is out, and tells the next
    session what came of it."""
    for again, exits in ((0, "through"), (2, "broken")):
        with door() as d:
            clean = V["test_clean"]
            assert d.runs([clean, clean],
                          commands={FOLLOW: [2, 0, again]}) == 0
            assert steps(d) == [
                "push App", f"{FOLLOW} App", "test-agent", "push Deploy",
                f"{FOLLOW} Deploy", f"{FOLLOW} App", "test-agent"]
            [entry] = entries(d, "the rollout of App")
            _, last = map(flat, prompts(d.r, "test-agent"))
            if exits == "through":
                assert "the rollout came through" in entry["strike"]["reason"]
                assert not (d.slice_dir / "close-out.md").exists()
                assert "First: the rollout" not in last
                assert "its rollout, which had failed, come through" in last
            else:
                assert not entry["strike"]
                assert "still not come through" in " ".join(
                    entry["notes"][-1]["text"])
                assert "looked at it again once everything else was" in last


def test_each_broken_rollout_is_looked_at_again_whatever_the_first_shows():
    """The first one still broken ended the round, and the other was put to the
    operator though it had come through."""
    with door() as d:
        third(d)
        for ends in ([2], [2], [2, 0]):
            d.r.commands[FOLLOW] = ends
            assert d.deliver() is False
            assert d.rounds[-1]["outcome"] == "rollout_failed"
            delivery_rounds.tested(d.r)
        assert steps(d)[-3:] == ["push Site", f"{FOLLOW} App",
                                 f"{FOLLOW} Deploy"]
        app, deploy = entries(d, "the rollout of")
        assert "of App" in app["headline"] and not app["strike"]
        assert "came through" in deploy["strike"]["reason"]
        assert d.r._all_out()


def test_a_repos_later_push_takes_its_earlier_rollouts_entry_off():
    """The fix of a phase: what the operator is told of is the last push."""
    with door(ahead=("App",)) as d:
        for n, code in enumerate((2, 2, 0)):
            if n:
                d.merges(str(n + 1), d.app, f"src/fix{n}.py")
            d.r.commands[FOLLOW] = [code]
            assert d.deliver() is False
            delivery_rounds.tested(d.r)
            live = [e for e in entries(d, "the rollout of App")
                    if not e["strike"]]
            assert [d.head(d.app)[:12] in e["headline"] for e in live] == (
                [True] if code else [])


def test_with_no_test_phase_a_broken_rollout_is_looked_at_under_the_lease():
    """Its session is sent to the stage, which another slice could hold by the
    time of a resume."""
    with door(conf(test=False), ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        d.again()
        held = []
        d.r._test_phase = lambda: held.append(d.r.devlock.held)
        quiet(d.r._acceptance)
        assert held == [True]


def test_a_held_repo_is_reported_behind_a_failed_rollout_too():
    """With nothing else left to push, no later round says so."""
    with door(plan="## Push holds\n\n- ../Deploy — the operator's") as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        assert entries(d, "Push Deploy by hand when its hold lifts")


# -- how a push ended says that of its own commit alone ------------------------

def test_a_push_of_docs_is_no_cure_of_a_broken_rollout():
    """Its build has nothing to do, so its good end says nothing of the stage:
    the operator's entry was struck, and the broken push was never looked at
    again."""
    for config in (None, conf(test=False)):
        with door(config) as d:
            first = d.head(d.app)
            clean = V["test_clean"]
            page = (*clean, lambda loop, d=d: local_commit(
                d.app, "docs/page.md"))
            assert d.runs([page, clean], commands=broken_by(first)) == 0
            assert steps(d) == [
                "push App", f"{FOLLOW} App", "test-agent", "push App",
                f"{FOLLOW} App", "push Deploy", f"{FOLLOW} Deploy",
                f"{FOLLOW} App", "test-agent"]
            [entry] = live(d)
            assert first[:12] in entry["headline"]
            assert not any(note.get("history") for note in entry["notes"]), (
                "nor was it struck and put back")
            assert "## See to the rollout of App at" in (
                d.slice_dir / "close-out.md").read_text()
            last = flat(prompts(d.r, "test-agent")[-1])
            assert "First: the rollout of App did not come through" in last
            # the last push first, though the other was looked at behind it
            assert last.index(d.head(d.app)[:12]) < last.index(first[:12])


def test_a_struck_entry_of_a_rollout_is_put_back_where_it_fails_again():
    """The phase that was to cure it strikes it, as its writer is told to. Where
    the strike is the operator's own answer it stands, and the second failure
    has an entry of its own."""
    for by_operator in (False, True):
        with door() as d:
            d.r.commands = broken_by(d.head(d.app))
            assert d.deliver() is False
            delivery_rounds.tested(d.r)
            [entry] = live(d)
            close_out_edits.strike_entry(d.slice_dir, entry["id"], "P2 mends it",
                                         by="code-writer")
            if by_operator:
                with patched(delivery_rollouts, unstrike_entry=refuses):
                    assert d.deliver() is False
            else:
                assert d.deliver() is False
            [now] = live(d)
            assert (now["id"] == entry["id"]) is not by_operator
            assert (now["headline"] == entry["headline"]) is not by_operator
            assert d.rows[-1]["event"] == now["id"]


def refuses(*args, **kw):
    raise close_out_store.ReportError("struck on the operator's ruling, which stands")


def test_the_entry_of_a_rollout_is_known_whatever_its_headline_says():
    with door() as d:
        d.r.commands = broken_by(d.head(d.app))
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        [entry] = live(d)
        close_out_edits.amend_entry(d.slice_dir, entry["id"], amended_by="test-agent",
                                    note="looked", headline="The registry is full")
        assert d.deliver() is False
        assert [e["id"] for e in entries(d)] == [entry["id"]]


def test_a_stop_between_a_cure_and_its_strike_leaves_no_entry_open():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        local_commit(d.deploy, "chart/fix.yaml")

        def killed(*args, **kw):
            raise KeyboardInterrupt

        with patched(delivery_rollouts, strike_entry=killed), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert live(d)
        d.again()
        assert d.deliver() is False
        assert not live(d) and d.rounds[-1]["outcome"] == "delivered"


def test_what_a_later_push_overtook_is_followed_behind_it():
    """The driver's own push, halted in its follow, and one by hand over the
    stop on a check, each with a page of docs on top by the resume."""
    for hand in (False, True):
        config = conf(app=("before", "follow")) if hand else None
        with door(config, ahead=("App",)) as d:
            first = d.head(d.app)
            if hand:
                d.r.commands[SCAN] = [1]
                d.stops("delivery_hold")
                by_hand(d.app)
            else:
                def halts(*_, **kw):
                    raise Halted("the test stops it")
                d.r.commands[FOLLOW] = [halts]
                with contextlib.suppress(Halted):
                    d.deliver()
            local_commit(d.app, "docs/page.md")
            d.again(commands=broken_by(first))
            assert d.deliver() is False
            assert steps(d)[-3:] == ["push App", f"{FOLLOW} App",
                                     f"{FOLLOW} App"]
            [entry] = live(d)
            assert first[:12] in entry["headline"]


def test_what_a_push_by_hand_overtook_is_followed_behind_it():
    with door(ahead=("App",)) as d:
        first = d.head(d.app)

        def halts(*_, **kw):
            raise Halted("the test stops it")
        d.r.commands[FOLLOW] = [halts]
        with contextlib.suppress(Halted):
            d.deliver()
        local_commit(d.app, "docs/page.md")
        by_hand(d.app)
        d.again(commands=broken_by(first))
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", f"{FOLLOW} App"]
        assert first[:12] in live(d)[0]["headline"]


def test_a_red_build_of_a_push_by_hand_is_no_less_owed():
    with door(conf(app=("before", "follow")), loop=BuildLoop,
              ahead=("App",)) as d:
        d.r.commands[SCAN] = [1]
        d.stops("delivery_hold")
        by_hand(d.app)
        d.again([fixer("issues", "unplaced")], here=[[]],
                commands={FOLLOW: [lists_red(T1)]})
        d.stops("delivery_red")
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", f"{SCAN} App", "push App",
                            f"{FOLLOW} App"]
    # nor of one that went out before the driver saw its commit standing there
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]},
              script=[fixer("issues", "unplaced")]) as d:
        by_hand(d.app)
        d.stops("delivery_red")
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", "push App", f"{FOLLOW} App"]


def test_no_run_ends_before_an_overtaken_push_was_looked_at():
    """The last repo's rollout failed, so the round was over before that look,
    and with nothing left to push so was the run."""
    with door() as d:
        first = d.head(d.app)
        by_hand(d.app)
        local_commit(d.app, "docs/page.md")
        clean = V["test_clean"]
        assert d.runs([clean, clean],
                      commands=broken_by(d.head(d.deploy))) == 0
        followed = [env["DEV_PUSH_COMMIT"]
                    for cmd, _, env in d.r.command_calls if cmd == FOLLOW]
        assert first in followed
        told = flat(prompts(d.r, "test-agent")[0])
        assert f"NOT DELIVERED YET, though `{first[:12]}`" in told


def test_the_second_look_at_a_rollout_has_the_lease_and_outlives_a_kill():
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        d.r.devlock.release(lambda *_: None)

        def killed(*args):
            raise KeyboardInterrupt
        d.r.commands[FOLLOW] = [0, killed]
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert d.r.leased[-1] is True
        d.again(commands={FOLLOW: [0]})
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and not live(d)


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
