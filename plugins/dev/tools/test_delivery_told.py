"""Tests for delivery_told.py: what an acceptance session is told of the pushes, of what is still
to come, and of what is its own to do.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_told.py` or via pytest.
"""

import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import delivery_repos  # noqa: E402
import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
import testkit_delivery  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    T1,
    WRAP,
    BuildLoop,
    by_hand,
    conf,
    door,
    fixer,
    fixes,
    lists_red,
    pushes,
    third,
    told_of,
)
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_slice import flat  # noqa: E402


def test_a_session_is_told_of_an_earlier_ones_push_that_nobody_followed():
    """The rest of the slice is its to deliver again: origin conflicts in the
    other repo still."""
    with door() as d:
        pushed(d.deploy_far, "src/slice.py", "theirs\n")
        assert d.deliver() is False
        sh(d.app, "push", "-q", "origin", "main")
        d.again()
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        out = flat(delivery_told.told(d.r).split("These are out already")[1])
        assert f"{d.app}: `{d.head(d.app)[:12]}` is on origin/main, NOT " \
            "FOLLOWED" in out
        assert str(d.deploy) not in out


def test_every_push_no_test_round_has_ruled_on_is_told_with_its_findings():
    """PilotApp's code went out, the stage rolled and the wrapper found a
    failed read. Acceptance answered `blocked`, and what put that right was a
    push whose build skipped its work: the next session read of that one
    alone, and in its log that no deployed check is owed (review of P1)."""
    with door(conf(app=("before", "push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1), pushes(8), pushes()]
        assert d.deliver() is False         # and its acceptance round is blocked
        first = d.head(d.app)
        second = local_commit(d.app, "docs/page.md")
        assert d.deliver() is False
        assert len(d.rounds) == 2
        last, before = told_of(d, d.app)
        assert f"`{second[:12]}` is on origin/main" in last
        assert "ended with exit 8" in last
        assert before.startswith(f"    - before it, `{first[:12]}`")
        rolled = d.rows[0]
        assert "ended with exit 1" in before
        for ran in ("push", "follow"):
            assert rolled[ran]["log"] in before
        assert "speaks of that push alone" in flat(delivery_told.told(d.r))
        # what a check recorded before each of the two
        checks = delivery_told.told(d.r).split("checks before the push wrote")[1]
        for sha, check in zip((first, second), (
                rnd["checks"][-1] for rnd in d.rounds), strict=True):
            assert f"up to `{sha[:12]}`: {check['log']}" in checks
        # an acceptance round ruled on both, and their findings are ruled on
        # with them
        delivery_rounds.tested(d.r)
        third = local_commit(d.app, "docs/more.md")
        assert d.deliver() is False
        last, *earlier = told_of(d, d.app)
        assert third[:12] in last
        assert [sha[:12] in line for sha, line in zip(
            (second, first), earlier, strict=True)] == [True, True]
        assert all("an earlier test round ruled on it" in line
                   and ".log" not in line for line in earlier)
        checks = delivery_told.told(d.r).split("checks before the push wrote")[1]
        assert first[:12] not in checks and third[:12] in checks


def test_a_session_that_pushes_the_rest_is_told_what_is_out_of_the_same_repo():
    """The driver's first push rolled the stage, and the next one is the
    session's, since origin conflicts by then."""
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False         # its acceptance round is blocked
        first = d.head(d.app)
        sh(d.app_far, "pull", "-q")
        pushed(d.app_far, "src/page.py", "theirs\n")
        local_commit(d.app, "src/page.py")
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        said = delivery_told.told(d.r)
        assert "These are out already, and no push" not in said
        more = said.split("These went out of repos you push more of")[1]
        assert f"{d.app}: `{first[:12]}` is on origin/main" in more
        assert "ended with exit 1" in more


def test_a_red_build_of_the_drivers_is_told_once_to_a_session_that_delivers():
    with door(loop=BuildLoop, here=[[T1]],
              script=[fixer("issues", "in_slice", target="../Deploy")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is True
        [pid] = d.r.state["red_phases"]
        d.merges(pid, d.deploy)
        pushed(d.deploy_far, "src/slice.py", "theirs\n")
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        out = delivery_told.told(d.r).split("These are out already")[1]
        assert out.count(d.head(d.app)[:12]) == 1
        assert "its BUILD RED" in out and "not the driver" not in out


def test_two_pushes_of_one_round_are_both_told():
    """A docs commit that mends a red job goes out behind the push that
    rolled."""
    with door(conf(app=("push", "follow")), loop=BuildLoop, here=[[]],
              ahead=("App",),
              script=[fixer("clean", "in_slice", fixes("docs/model.yaml"))],
              commands={WRAP: [pushes(1), pushes(8)],
                        FOLLOW: [lists_red(T1)]}) as d:
        first = d.head(d.app)
        assert d.deliver() is False
        last, before = told_of(d, d.app)
        assert "nothing red" in last and "ended with exit 8" in last
        assert f"`{first[:12]}`: its BUILD RED" in before
        assert "ended with exit 1" in before


def test_the_session_that_delivers_is_told_why_and_in_what_order():
    order = "## Push order\n\n- ../Deploy — its key is pinned\n- app"
    for config, plan, says, silent in (
            (conf(app=("before",), deploy=()), order,
             ("names no command that follows a build", "PLACE"), ()),
            (conf(), order + "\n- by hand — the stage's first deploy",
             ("delivered by hand: the stage's first deploy", "PLACE"), ()),
            (conf(app=("before",), deploy=()),
             "## Push order\n\n- by hand — the stage's first deploy",
             ("delivered by hand: the stage's first deploy.",),
             ("the order they go out in",)),
            # nothing out of the ordinary: the procedure doc says it all
            (conf(app=("before",), deploy=()), "", (),
             ("are yours", "## Push order"))):
        with door(config, plan=plan) as d:
            assert d.deliver() is False
            assert d.rounds[-1]["outcome"] == "agent"
            said = flat(delivery_told.told(d.r))
            for part in says:
                assert part.replace("PLACE", f"the order they go out in: "
                                    f"{d.deploy}, then {d.app}.") in said
            assert not any(part in said for part in silent)


def test_a_repo_nothing_follows_is_the_sessions_to_wait_for():
    with door(conf(app=("follow",), deploy=("before",))) as d:
        assert d.deliver() is False
        by_repo = {line.split(":")[0].strip("- "): line
                   for line in delivery_told.told(d.r).splitlines()
                   if "is on origin" in line}
        assert "NO COMMAND FOLLOWS" in by_repo[str(d.deploy)]
        assert "a wait your procedure doc orders for it is yours" in \
            by_repo[str(d.deploy)]
        assert "is yours" not in by_repo[str(d.app)]


def test_a_session_behind_the_drivers_delivery_is_told_of_no_push_of_its_own():
    """No push, no rebase and no residue fixed on the spot, since a commit
    there starts another delivery. A session that pushes is told as before."""
    mine = ("Pushing is this phase's, production included",
            "Pushing and rolling dev for this slice's verification",
            "that push is this phase's", "After a rebase of yours the push",
            "A rebase produces a tree nothing has run against",
            "Fix it in this session")
    theirs = ("What your procedure doc has you do on dev for this slice's "
              "verification is pre-authorized",
              "make no push of your own, and no rebase before one",
              "is neither appended nor fixed here")
    both = ("The driver holds the devlock, and dev is this slice's meanwhile.",
            "Running a promotion pipeline is operator-gated",
            "the substitute named is the evidence to cite for each",
            "do not re-run them to confirm it",
            "the docs and the delivery again, and another round")
    plan = "## Driver rulings\n\n- gate app — the CI build — no database here"
    for config, told, silent in ((conf(), theirs, mine),
                                 (conf(table=False), mine, theirs)):
        with door(config, plan=plan) as d:
            d.r.fake_git.unpushed.clear()
            d.r._assert_pushed = lambda *a: None
            assert d.deliver() is False
            d.r._acquire_devlock("acceptance")
            said = flat(d.r._test_prompt(1, d.slice_dir / "r1.json"))
            for words in (*told, *both):
                assert words in said, words
            for words in silent:
                assert words not in said, words


def test_a_wrapper_that_a_stop_left_at_work_is_told_with_its_log():
    """The driver alone was killed: its wrapper went on to the end of what it
    checks, and the session read that it was cut short, with no word of the log
    (review of P1's last fixes)."""
    def killed(loop, env, log_path):
        testkit_delivery.says(0, "the site was down for 40 s", does=pushes())(
            loop, env, log_path)
        raise KeyboardInterrupt
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [killed]
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        r = d.again()
        assert d.deliver() is False and f"{WRAP} App" not in r.did
        [line] = told_of(d, d.app)
        at = d.slice_dir / "delivery" / "r1" / "App_push"
        assert f"stopped while the push command `{WRAP}` was at work" in line
        assert f"is in {at}.log, and its files in {at}" in line
        assert "cut short" not in line and "ended with" not in line


def test_a_push_of_another_hand_carries_no_finding_of_the_drivers():
    """The session rebased what the driver had pushed: the wrapper's exit was
    told of a commit it never ran on, or no line said that it had not run."""
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        local_commit(d.app, "src/theirs.py")
        delivery_repos.note(d.r)
        by_hand(d.app)
        assert d.deliver() is False
        app, before = told_of(d, d.app)
        assert "exit 1" not in app
        assert f"the push command `{WRAP}` was not run on it" in app
        assert d.start[d.app][:12] not in before


def test_a_project_that_does_not_push_says_so_to_its_session():
    """It was told that pushing is its own, production included."""
    with door(conf(push=False)) as d:
        assert d.deliver() is False
        said = flat(d.r._test_prompt(1, d.slice_dir / "r1.json"))
        assert "This project does not push (`push.enabled`)" in said
        assert "Pushing is this phase's" not in said
        assert "after a rebase still applies" not in said


def test_a_session_with_no_procedure_has_the_gates_logs():
    """It rules from the suites, and the full test run's are of an older
    tree."""
    with door(conf(test=False)) as d:
        assert d.deliver() is False
        d.r._record(None, "delivery-gate", 7, "green", "", None, 0)
        d.r._record(None, "delivery-gate", 8, "green", "", None, 0,
                    extra={"repo": str(d.deploy)})
        said = delivery_told.told(d.r)
        for root, n in ((d.app, 7), (d.deploy, 8)):
            assert (f"  - {root}: green, its output in "
                    f"{d.slice_dir}/delivery_gate_r{n}.log") in said


def test_a_push_an_ended_test_round_had_is_no_news_to_the_next():
    """The last push of a repo that a second round pushes nothing in: its
    wrapper's finding was the first session's to rule on."""
    with door(conf(app=("push", "follow"))) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False
        assert "exit 1" in told_of(d, d.app)[0]
        delivery_rounds.tested(d.r)
        d.merges("2", d.deploy, "chart/fix.yaml")
        assert d.deliver() is False
        [app] = told_of(d, d.app)
        assert "(an earlier test round ruled on it) is on origin" in app
        assert "with nothing red" in app and "exit 1" not in app
        assert "earlier test round" not in told_of(d, d.deploy)[0]
    # nor is it where that push was looked at again since: its end alone is
    with door(conf(app=("push", "follow"))) as d:
        d.r.commands[WRAP] = [pushes(1)]
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        assert d.deliver() is False
        [app] = told_of(d, d.app)
        assert "had failed, come through since" in app and "exit 1" not in app
        assert "App_follow.log" in app


def test_what_the_session_of_an_acceptance_acts_on_is_in_its_dispatch():
    """Behind a failed rollout, in a project with `test_phase` off, and in one
    that does not push."""
    behind = (
        "what the stage runs now, and why, before you check anything on it",
        "the driver looks at that rollout again behind it",
        "clears the bar below and becomes a phase",
        "answer `action` where a step of a person's mends it, and else `blocked`",
        "`amend` it to what you found", "`strike` it with what shows that",
        "so is each wait for a build or a rollout",
        # of the repo to be pushed, and of the one to be followed
        "the push it waits for; that round rules it",
        "a criterion that needs it is `owed` to that",
        # of a precondition
        "Read whether each still holds",
        "where one does not, and a criterion needs it, answer `action`",
        # of the residue
        "a commit behind the delivery costs more than it mends",
        "out of the report too, but for words that would mislead whoever",
        # of what each command left
        "App_before-1.log, and its files in {folder}/App_before-1",
        "App_push.log and its files in {folder}/App_push: what it found is "
        "yours to rule on",
        "App_follow.log, its files in {folder}/App_follow")
    for config, told in (
            (conf(app=("before", "push", "follow")), behind),
            (conf(test=False), (
                "Evidence is a path with the line quoted, or a command and "
                "what it printed",
                "Run what a criterion needs run in this environment",
                "and no more: push, deploy and promote nothing")),
            (conf(push=False), (
                "no push is yours", "stays local, and no stage carries it"))):
        with door(config) as d:
            third(d)
            d.r.commands.update({WRAP: [pushes()], FOLLOW: [2]})
            met = close_out_store.append_entry(
                d.slice_dir, "action", "Put a player there", "At its last "
                "track.", due="test")
            close_out_edits.strike_entry(d.slice_dir, met, "done", by="run-slice")
            assert d.deliver() is False
            by_hand(d.deploy)
            said = flat(d.r._test_prompt(2, d.slice_dir / "r2.json"))
            for words in told:
                assert words.format(folder=d.slice_dir / "delivery" / "r1") \
                    in said, words


def test_a_push_by_hand_is_told_though_the_driver_pushed_on_top_of_it():
    """The dispatch had the driver's commit of docs alone, and not that a push
    before it rolled the stage."""
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [1, 1, 1]
        d.stops("blocked", question=False)
        first = d.head(d.app)
        by_hand(d.app)
        local_commit(d.app, "docs/page.md")
        d.again(commands={WRAP: [pushes()]})
        assert d.deliver() is False
        last, before = told_of(d, d.app)
        assert d.head(d.app)[:12] in last and "not the driver" not in last
        assert first[:12] in before and "it was not the driver that" in before
        assert "What the stage runs came with all of a repo's pushes" in \
            delivery_told.told(d.r)


def test_pushes_turned_off_over_a_stop_are_not_promised():
    """The dispatch had Deploy's push to come, and asked for an `owed` that the
    check on the verdicts then refused."""
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        assert "NOT PUSHED YET" in delivery_told.told(d.r)
        rc = d.app / ".aiworkflowrc"
        rc.write_text(conf(push=False))
        assert "NOT PUSHED YET" not in delivery_told.told(d.r)
        assert not delivery_rounds.waits(d.r)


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
