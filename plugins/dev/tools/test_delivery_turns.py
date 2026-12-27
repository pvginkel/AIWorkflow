"""Tests for delivery_turns.py: which repo goes out next, behind a rollout that failed and behind a
red build whose fix is in another repo.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_turns.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_gate  # noqa: E402
import delivery_road  # noqa: E402
import delivery_rollouts  # noqa: E402
import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
import loop_halts  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    T1,
    BuildLoop,
    broken_by,
    by_hand,
    conf,
    door,
    fixer,
    lists_red,
    live,
    prompts,
    red_app,
    steps,
    third,
)
from testkit_driver import patched  # noqa: E402
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import flat, load_state  # noqa: E402

# -- behind a rollout that failed ---------------------------------------------

def test_a_phase_or_a_commit_since_a_failed_rollout_is_an_answer_to_it():
    """The operator's own fix over the stop has to go out to be one."""
    for answers in (lambda d: d.merges("2", d.app),
                    lambda d: local_commit(d.deploy, "chart/fix.yaml")):
        with door() as d:
            d.r.commands[FOLLOW] = [2]
            assert d.deliver() is False
            assert d.deliver() is False and not d.out(d.deploy)
            answers(d)
            assert d.deliver() is False
            assert d.out(d.app) and d.out(d.deploy)


def test_nothing_else_goes_out_over_a_failed_rollout_nobody_has_looked_at():
    """A stop in Acceptance, at its door, and right as the failure was put
    on record: the resume starts with Acceptance, or with the session that
    rules the criteria where the project has `test_phase` off."""
    blocked = ("test-agent", {"outcome": "blocked", "summary": "it is down"})

    def halts(loop):
        raise Halted("before the test phase")

    for config, stopped in ((None, "blocked"), (None, "halted"),
                            (None, "killed"), (conf(test=False), "blocked")):
        with door(config) as d:
            script = [blocked] if stopped == "blocked" else [
                (*V["test_clean"], halts)]
            code = d.runs(script, commands={FOLLOW: [2]})
            assert code == (3 if stopped == "blocked"
                            else loop_halts.EXIT_HALTED)
            assert d.r.did.count("push Deploy") == 0
            d.r.state = load_state(d.slice_dir)
            if stopped == "killed":
                d.r.state["delivery"]["rounds"][-1]["outcome"] = None
                d.r.state["in_flight"] = None
            seen = []
            clean = (*V["test_clean"], lambda loop, seen=seen: seen.append(
                list(loop.did)))
            assert d.runs([clean, clean], at=d.r.state["run_phase"]) == 0
            assert "push Deploy" not in seen[0]
            assert "push Deploy" in seen[1] and d.out(d.deploy), stopped


def test_only_an_answer_to_a_failed_rollout_goes_out_before_a_session_looks():
    """A note committed in one repo sent every other one out."""
    for again, through in ((2, False), (0, True)):
        with door() as d:
            site = third(d)
            d.r.commands[FOLLOW] = [2]
            assert d.deliver() is False and not d.out(d.deploy)
            local_commit(site, "docs/note.md")
            d.r.did.clear()
            d.r.commands[FOLLOW] = [again]
            assert d.deliver() is False
            # then the rollout itself, and the others only once it came through
            assert steps(d)[:2] == ["push Site", f"{FOLLOW} App"]
            assert d.out(d.deploy) is through
            assert d.rounds[-1]["outcome"] == (
                "delivered" if through else "rollout_failed")
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        d.merges("2")           # which committed nothing
        d.r.did.clear()
        assert d.deliver() is False and d.r.did == []


def test_what_is_held_back_over_a_stop_in_the_answers_round_stays_so():
    """The resume does not take the round for an ordinary one."""
    with door() as d:
        site = third(d)
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        local_commit(site, "docs/note.md")
        with patched(delivery_rollouts, _again=lambda *a: 1 / 0):
            try:
                d.deliver()
            except ZeroDivisionError:
                pass
        assert d.out(site) and d.rounds[-1]["outcome"] is None
        d.again(commands={FOLLOW: [2]})
        assert d.deliver() is False and not d.out(d.deploy)
        assert steps(d) == [f"{FOLLOW} App"]


def test_what_a_failed_rollout_holds_back_in_a_shared_repo_is_the_slices_alone():
    """Another session's commit there answers nothing: it would send the rest
    out before anybody has looked. A phase's does. And once a session has
    looked, the slice's go out: the run would end clean over them."""
    for phase in (False, True):
        with door() as d:
            d.r._is_shared = lambda root, d=d: Path(root) == d.deploy
            d.merges("2", d.deploy, "chart/slice.yaml")
            d.r.commands[FOLLOW] = [2]
            assert d.deliver() is False
            local_commit(d.deploy, "docs/theirs.md")
            if phase:
                d.merges("3", d.deploy, "chart/fix.yaml")
            assert d.deliver() is False and d.out(d.deploy) is phase
            if not phase:
                delivery_rounds.tested(d.r)
                assert delivery_rounds.owes(d.r)
                assert d.deliver() is False and d.out(d.deploy)


def test_a_push_of_docs_lets_no_other_repo_go_before_a_session_looked():
    with door() as d:
        first = d.head(d.app)
        d.r.commands = broken_by(first)
        assert d.deliver() is False
        local_commit(d.app, "docs/by-hand.md")
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App", f"{FOLLOW} App"]
        assert not d.out(d.deploy)
        assert d.rounds[-1]["outcome"] == "rollout_failed"


def test_the_docs_own_commit_is_no_answer_to_a_failed_rollout():
    """Deploy's rollout fails with App and Site to go. A phase in Site is an
    answer, and the page written behind it in App is none."""
    with door() as d:
        site = third(d)
        d.r.commands = broken_by(d.head(d.app))
        assert d.deliver() is False
        d.merges("2", site)
        d.r.state["doc_phase"] = {"stage": "done", "commits": [
            {"repo": str(d.deploy),
             "sha": local_commit(d.deploy, "docs/page.md")}]}
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push Site", f"{FOLLOW} App"]
        assert d.rounds[-1]["only"] == [str(site)] and not d.out(d.deploy)


def test_a_cure_pushed_by_hand_in_the_failed_repo_is_an_answer():
    """Committed and pushed over the session's `blocked`, before the driver saw
    it stand there: nothing followed it, and the run ended on the old push."""
    blocked = ("test-agent", {"outcome": "blocked", "summary": "it is down"})
    for config in (None, conf(test=False)):
        with door(config) as d:
            first = d.head(d.app)
            assert d.runs([blocked], commands=broken_by(first)) == 3
            d.r.state = load_state(d.slice_dir)
            cure = local_commit(d.app, "src/cure.py")
            by_hand(d.app)
            assert d.runs([V["test_clean"]], at=d.r.state["run_phase"]) == 0
            assert steps(d) == [
                f"{FOLLOW} App", f"{FOLLOW} App", "push Deploy",
                f"{FOLLOW} Deploy", "test-agent"], "and no full test run"
            assert not live(d)
            last = prompts(d.r, "test-agent")[-1]
            line = next(ln for ln in last.splitlines()
                        if f"{d.app}: `{cure[:12]}`" in ln)
            assert "it was not the driver that pushed it" in line
            assert "its rollout, which had failed, come through" in last


def test_a_build_that_was_red_already_is_no_answer_to_a_failed_rollout():
    """It waits for its fix, whose own rollout failed: a session comes first."""
    with red_app(ahead=("App",)) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.again(commands={FOLLOW: [2]})
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        d.r.did.clear()
        assert d.deliver() is False and d.r.did == []


def test_a_cure_pushed_by_hand_under_a_page_is_an_answer_too():
    """What stands unpushed in that repo is the docs' own commit, and is none."""
    with door() as d:
        first = d.head(d.app)
        d.r.commands = broken_by(first)
        assert d.deliver() is False
        local_commit(d.app, "src/cure.py")
        by_hand(d.app)
        d.r.state["doc_phase"] = {"stage": "done", "commits": [
            {"repo": str(d.app), "sha": local_commit(d.app, "docs/p.md")}]}
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d)[-1] == f"{FOLLOW} App" and "push App" in steps(d)
        assert not d.out(d.deploy)


def test_what_a_failed_rollout_holds_back_waits_out_a_round_that_went_back():
    """Nobody has looked at the rollout. An answer to it is committed, whose gate
    is red and has its phase: the round after that one sent Deploy out."""
    with door() as x:
        site = third(x)
        x.r.commands[FOLLOW] = [2]
        assert x.deliver() is False
        local_commit(site, "src/answer.py")
        with patched(delivery_gate, _gate=lambda *a: delivery_road.PHASES):
            assert x.deliver() is True
        x.merges("9", site, "src/fix9.py")
        x.r.did.clear()
        x.r.commands[FOLLOW] = [2]
        assert x.deliver() is False
        assert steps(x) == ["push Site", f"{FOLLOW} App"]
        assert not x.out(x.deploy)


# -- the fix of a red build in another repo -----------------------------------

def test_no_other_repo_goes_out_ahead_of_its_turn_over_a_red_build():
    """Deploy comes after App, and no phase since the red put anything in it."""
    with door(loop=BuildLoop, here=[[T1], [T1]],
              script=[fixer("issues", "in_slice")],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"])
        d.stops("delivery_red")
        assert not d.out(d.deploy)


def test_a_fix_in_another_repo_goes_out_before_the_build_is_looked_at_again():
    """Whatever the order says: the build cannot be green without it."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="../Deploy")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is True
        [(pid, rec)] = d.r.state["red_phases"].items()
        assert rec["target"] == "../Deploy"
        d.merges(pid, d.deploy)
        d.r.did.clear()
        assert d.deliver() is False
        assert [step for step in d.r.did if not step.startswith("gate")] == [
            "push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App"]
        assert d.rows[-1]["commit"] == d.head(d.app)


def test_a_red_build_is_followed_again_behind_its_fixs_failed_rollout():
    """App's build waits for a fix in Deploy, whose rollout fails: the run
    ended clean over App's red build."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="../Deploy")],
              commands={FOLLOW: [lists_red(T1), 2]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        # the session can leave what needs App to the round after it
        assert f"- {d.app}: NOT DELIVERED YET" in delivery_told.told(d.r)
        assert delivery_rounds.waits(d.r)
        delivery_rounds.tested(d.r)
        assert delivery_rounds.owes(d.r)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", f"{FOLLOW} Deploy"]
        assert d.r._all_out()


ORDERED = "## Push order\n\n- app — its image first\n- ../Deploy"


def test_a_fix_in_another_repo_goes_first_with_a_commit_behind_the_red_build():
    """The docs of its phase are enough of one: the red repo went out again
    without the fix. And a fix somebody commits there by hand is one too."""
    for asked in (False, True):
        with door(loop=BuildLoop, here=[[] if asked else [T1]],
                  ahead=("App",), plan=ORDERED,
                  script=[fixer("issues", "unplaced" if asked else "in_slice",
                                target="../Deploy")],
                  commands={FOLLOW: [lists_red(T1)]}) as d:
            if asked:
                d.stops("delivery_red")
                local_commit(d.deploy, "chart/fix.yaml")
            else:
                assert d.deliver() is True
                d.merges(*d.r.state["red_phases"], d.deploy)
            local_commit(d.app, "docs/fix.md")
            d.again()
            assert d.deliver() is False
            assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy", "push App",
                                f"{FOLLOW} App"]


def test_a_fix_that_takes_more_out_ahead_of_the_plans_order_is_asked_about():
    """Deploy's chart waits for App's image, and holds the fix of App's build:
    all of it went out, with no word of the order."""
    def red(**kw):
        return door(loop=BuildLoop, here=[[T1], [T1]], script=[
            fixer("issues", "in_slice", target="../Deploy")],
            commands={FOLLOW: [lists_red(T1)]}, **kw)

    def fixed(d):
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)

    with red(plan=ORDERED) as d:
        fixed(d)
        [ask] = d.stops("delivery_red").asks
        assert ask["recommend"] == "Push Deploy first"
        fix, along = ask["body"].split("would take along:")
        assert "local: src/slice.py" in along and "src/fix.py" not in along
        assert "local: src/fix.py" in fix and "committed in Deploy" in fix
        assert d.head(d.deploy)[:12] in ask["options"][1]["line"]
        assert not d.out(d.deploy)
        # a plain resume is that answer, and the red build asks nothing more
        d.again(commands={FOLLOW: [0, lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [
            "push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App", "push App",
            f"{FOLLOW} App"]
    with red(plan=ORDERED) as d:
        fixed(d)
        d.stops("delivery_red")
        # or the operator puts the fix there alone, and the rest keeps its turn
        fix = d.head(d.deploy)
        sh(d.deploy_far, "fetch", "-q", str(d.deploy), "main")
        sh(d.deploy_far, "cherry-pick", fix)
        sh(d.deploy_far, "push", "-q", "origin", "main")
        d.again(commands={FOLLOW: [0, lists_red(T1)]})
        assert d.deliver() is False
        assert [s for s in steps(d) if not s.startswith("sweep")] == [
            f"{FOLLOW} Deploy", f"{FOLLOW} App", "push App", f"{FOLLOW} App",
            "push Deploy", f"{FOLLOW} Deploy"]
    with red() as d:            # no order to go by, so nothing to ask
        fixed(d)
        assert d.deliver() is False
        assert steps(d)[-3:] == ["push Deploy", f"{FOLLOW} Deploy",
                                 f"{FOLLOW} App"]


# -- whose commit a fix is -----------------------------------------------------

CHART = "image: one\nreplicas: 1\nhost: app\nkey: none\nport: 80\n"


def with_a_chart(d):
    """A chart in Deploy that origin has, and the slice's change of its key."""
    sh(d.deploy, "reset", "-q", "--hard", "origin/main")
    (d.deploy / "chart.yaml").write_text(CHART)
    sh(d.deploy, "add", "-A")
    sh(d.deploy, "commit", "-qm", "a chart")
    by_hand(d.deploy)
    (d.deploy / "chart.yaml").write_text(CHART.replace("none", "the slice's"))
    sh(d.deploy, "commit", "-qam", "the slice's key")


def pins(d):
    """Another slice's green build pins its image in Deploy, close enough above
    the slice's own change that a rebase gives that another patch."""
    sh(d.deploy_far, "pull", "-q", "--rebase")
    pushed(d.deploy_far, "chart.yaml", CHART.replace("image: one", "image: two"))


def test_a_rebase_makes_no_commit_of_the_slices_somebodys_fix():
    """Its shas are others then, and its patches where a line beside one moved:
    Deploy went out first, "it holds the fix", and nobody had fixed anything."""
    with red_app(plan=ORDERED, placed="unplaced") as d:
        with_a_chart(d)
        d.stops("delivery_red")
        pins(d)
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert [s for s in steps(d) if not s.startswith("sweep")] == [
            f"{FOLLOW} App", "push App", f"{FOLLOW} App", "push Deploy",
            f"{FOLLOW} Deploy"]


def test_a_fix_beside_what_a_rebase_changed_is_asked_about_and_named():
    """With the fix in Deploy too, the question was not asked."""
    with red_app(plan=ORDERED) as d:
        with_a_chart(d)
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        pins(d)
        stop = d.stops("delivery_red")
        [ask] = stop.asks
        fix, along = ask["body"].split("would take along:")
        assert "local: src/fix.py" in fix and "the slice's key" in along
        assert "with 1 other commit" in stop.details
        assert d.head(d.deploy)[:12] in ask["options"][1]["line"]


def test_the_docs_commit_in_the_other_repo_is_not_the_fix():
    """The fix is in App itself, and origin moved in Deploy."""
    with red_app(plan=ORDERED) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.app)
        d.r.state["doc_phase"] = {"stage": "done", "commits": [
            {"repo": str(d.deploy),
             "sha": local_commit(d.deploy, "docs/page.md")}]}
        pushed(d.deploy_far, "src/theirs.py", "x = 1\n")
        d.r._save_state()
        d.again()
        assert d.deliver() is False
        assert [s for s in steps(d) if s.startswith("push")] == [
            "push App", "push Deploy"]


def test_a_commit_by_hand_is_said_to_be_what_may_be_the_fix():
    """Nobody but the person who made it knows what it is for."""
    with red_app(plan=ORDERED, placed="unplaced") as d:
        d.stops("delivery_red")
        sha = local_commit(d.deploy, "docs/unrelated.md")
        d.again()
        [ask] = d.stops("delivery_red").asks
        assert "somebody committed what may be its fix in Deploy" in \
            flat(ask["body"])
        assert f"(`{sha[:12]}`)" in ask["options"][1]["line"]


def test_a_fix_that_had_to_wait_goes_first_once_it_can():
    """The plan held Deploy; the red repo was followed again meanwhile, and the
    fix was not looked for before that look any more."""
    hold = "## Push holds\n\n- ../Deploy — its cluster is down"
    with red_app(plan=hold, ahead=("App",)) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.again(commands={FOLLOW: [lists_red(T1)]}, here=[[T1]])
        d.stops("delivery_red")
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(hold, ""))
        d.again()
        assert d.deliver() is False
        assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App"]


def test_a_phase_added_for_a_red_build_counts_beside_another_reds_phase():
    """App's gate had a red phase merged behind the red build too, and the
    operator's phase in Deploy was looked for in vain."""
    with red_app(plan=ORDERED, ahead=("App",), placed="unplaced") as d:
        d.stops("delivery_red")
        d.r.state["red_phases"] = {"2": {
            "target": "app", "sweep": "Delivery r1's gate", "appended": True,
            "rows": [{"repo": str(d.app), "component": "app", "verb": "test",
                      "evidence": [], "measured": "", "fixer": None,
                      "after": []}]}}
        d.merges("2", d.app)
        d.merges("3", d.deploy, "chart/fix.yaml")
        d.again()
        assert d.deliver() is False
        assert [s for s in steps(d) if s.startswith("push")] == [
            "push Deploy", "push App"]


def test_what_mends_another_red_or_is_another_sessions_is_no_fix():
    """A red phase of Deploy's own gate, and in a shared Deploy what another
    session commits there: neither goes out ahead of App, nor is asked about."""
    for shared in (False, True):
        with red_app(plan=ORDERED, placed="unplaced") as d:
            def is_shared(root, d=d, on=shared):
                return on and Path(root) == d.deploy
            d.r._is_shared = is_shared
            if shared:
                d.r.state["phases"]["1"]["outside_commits"] = [
                    {"repo": str(d.deploy), "sha": d.head(d.deploy)}]
            d.stops("delivery_red")
            if shared:
                local_commit(d.deploy, "docs/theirs.md")
            else:
                d.r.state["red_phases"] = {"2": {
                    "target": "../Deploy", "sweep": "Delivery r1's gate",
                    "appended": True, "rows": [{
                        "repo": str(d.deploy), "component": "app",
                        "verb": "test", "evidence": [], "measured": "",
                        "fixer": None, "after": []}]}}
                d.merges("2", d.deploy)
            d.r._save_state()
            d.again(commands={FOLLOW: [0]})
            d.r._is_shared = is_shared
            assert d.deliver() is False
            assert steps(d) == [f"{FOLLOW} App", "push Deploy",
                                f"{FOLLOW} Deploy"], shared


def test_a_red_build_is_over_once_a_later_one_was_green():
    """What came into another repo while it was red is no fix by then."""
    with red_app(plan=ORDERED, placed="unplaced") as d:
        d.stops("delivery_red")
        d.again(commands={FOLLOW: [lists_red(T1), 0]})
        assert d.deliver() is False and d.out(d.deploy)
        delivery_rounds.tested(d.r)
        local_commit(d.app, "src/more.py")
        local_commit(d.deploy, "chart/more.yaml")
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App", "push Deploy",
                            f"{FOLLOW} Deploy"]


def test_a_red_phase_that_fixes_the_build_outside_its_target_has_that_go_first():
    """Its writer found the fault next door and reported the commit: the build
    was asked for again and again without it, and no document named Deploy."""
    with red_app(ahead=("App",)) as d:
        assert d.deliver() is True
        [pid] = d.r.state["red_phases"]
        d.merges(pid)
        fix = local_commit(d.deploy, "chart/fix.yaml")
        d.r.state["phases"][pid]["outside_commits"] = [
            {"repo": str(d.deploy), "sha": fix}]
        d.r._save_state()
        d.again()
        assert d.deliver() is False
        assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App"]


def test_a_fix_whose_own_build_is_red_is_seen_to_before_the_first_one():
    """The answer on Deploy was dropped, since App stands first in the order and
    was asked about again, once per answer."""
    with red_app(ahead=("App",)) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.again(commands={FOLLOW: [lists_red(T1)]}, here=[[]],
                script=[fixer("issues", "unplaced")])
        assert "red build of Deploy" in \
            d.stops("delivery_red").asks[0]["headline"]
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [
            f"{FOLLOW} Deploy", "push Deploy", f"{FOLLOW} Deploy",
            f"{FOLLOW} App"]


def test_a_fix_put_on_origin_out_of_another_clone_is_followed_too():
    """Alone, as the question over the order offers it: no log of this checkout
    has that push, and its build was followed by nobody."""
    with red_app(plan=ORDERED) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.stops("delivery_red")
        sh(d.deploy_far, "fetch", "-q", str(d.deploy), "main")
        sh(d.deploy_far, "cherry-pick", d.head(d.deploy))
        sh(d.deploy_far, "push", "-q", "origin", "main")
        fix = d.head(d.deploy_far)
        d.again()
        assert d.deliver() is False
        assert steps(d).index(f"{FOLLOW} Deploy") < \
            steps(d).index(f"{FOLLOW} App")
        [row] = [row for row in d.rows if row["commit"] == fix]
        assert (row["by"], row["outcome"]) == ("another hand", "delivered")


def test_with_no_red_build_a_later_round_keeps_the_plans_order():
    with door(plan=ORDERED) as d:
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        d.merges("2", d.deploy, "chart/more.yaml")
        d.merges("3", d.app)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App", "push Deploy",
                            f"{FOLLOW} Deploy"]


def test_a_shared_repos_commit_is_the_slices_under_another_sha():
    """Another session pulls with a rebase: the slice's commit was never pushed,
    with exit 0. And the question over the order counts the slice's alone."""
    with door(ahead=("App",)) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.merges("2", d.deploy, "chart/slice.yaml")
        pushed(d.deploy_far, "src/theirs.py", "x = 1\n")
        sh(d.deploy, "pull", "-q", "--rebase")
        assert d.deliver() is False
        assert d.out(d.deploy) and "push Deploy" in steps(d)
    with red_app(plan=ORDERED) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.r.state["phases"]["1"]["outside_commits"] = [
            {"repo": str(d.deploy), "sha": d.head(d.deploy)}]
        local_commit(d.deploy, "docs/theirs.md")
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        [ask] = d.stops("delivery_red").asks
        along = ask["body"].split("would take along:")[1]
        assert "local: src/slice.py" in along and "theirs" not in along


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
