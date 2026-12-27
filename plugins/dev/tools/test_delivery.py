"""Tests for delivery.py: a round of the slice's push by the driver, step by
step to its end, over the scripted loop of testkit_loop.py and the slice at
Delivery's door of testkit_delivery.py. Each step has a suite of its own,
test_delivery_<subject>.py. Git is real where a push, a rebase or a rejected
ref is the point, each repo with a bare origin of its own; no session, no
suite and none of a project's commands runs but where a test starts one itself.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery.py` or via pytest.
"""

import contextlib
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import delivery_rounds  # noqa: E402
import pilot_steps  # noqa: E402
import run_tail  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    T1,
    BuildLoop,
    conf,
    door,
    fixer,
    fixes,
    lists_red,
    quiet,
    steps,
)
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_loop import V, halt_file, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    NO_WRAP_UP,
    append_phase,
    flat,
    load_state,
)

# -- one repo at a time, each followed to its end ------------------------------

def test_each_repo_is_pushed_and_followed_to_its_end_before_the_next():
    with door() as d:
        assert d.deliver() is False
        assert d.r.did == ["gate App", "gate Deploy", "gate App", "gate Deploy",
                           "push App", f"{FOLLOW} App",
                           "gate App", "gate Deploy", "push Deploy",
                           f"{FOLLOW} Deploy", "gate App", "gate Deploy"]
        assert d.out(d.app) and d.out(d.deploy)
        assert d.r.leased == [True] * 4 and d.r.devlock.held, (
            "the test phase needs it next")
        [rnd] = d.rounds
        assert rnd["outcome"] == "delivered"
        assert [(Path(row["repo"]).name, row["pushed"], row["outcome"],
                 row["from"], row["commit"]) for row in rnd["pushes"]] == [
            ("App", True, "delivered", d.start[d.app], d.head(d.app)),
            ("Deploy", True, "delivered", d.start[d.deploy],
             d.head(d.deploy))]
        assert d.r.state["run_phase"] == "delivery"


def test_a_commit_the_first_repos_build_made_is_taken_in_before_the_next_push():
    """PilotApp's build pins its images in PilotDeploy, whose push would be
    rejected. The suites run again in that repo alone: PilotApp's, already
    built, have nothing to say of the pins."""
    with door() as d:
        d.r.commands[FOLLOW] = [
            lambda *_: pushed(d.deploy_far, "pins.yaml", "dev-7\n") and 0]
        assert d.deliver() is False
        assert d.r.did[4:] == [
            "push App", f"{FOLLOW} App", "gate App", "gate Deploy",
            "sweep Deploy", "gate App", "gate Deploy", "push Deploy",
            f"{FOLLOW} Deploy", "gate App", "gate Deploy"]
        assert d.out(d.deploy) and (d.deploy / "pins.yaml").exists()
        assert sh(d.deploy, "rev-list", "--count", "main") == "3"


def test_a_project_that_never_pushes_is_gated_and_checked_and_no_more():
    with door(conf(app=("before", "follow"), deploy=(), push=False)) as d:
        assert d.deliver() is False
        assert d.r.did == ["gate App", "gate Deploy", f"{SCAN} App"]
        assert d.rounds[-1]["outcome"] == "kept"
        assert not d.r.devlock.held and not d.out(d.app)


# -- origin, the lease and the plan, looked at up to the push ------------------

def test_an_origin_that_moves_in_the_wait_for_the_lease_or_after_is_taken():
    with door(ahead=("App",)) as d:
        tips = []

        def moves(loop):
            tips.append(pushed(d.app_far, f"src/{len(tips)}.py", "x = 1\n"))
        # during the first pass, and right after the lease is taken
        d.r.gate_at = {1: moves, 5: moves}
        assert d.deliver() is False
        assert d.r.did.index("sweep App") < d.r.did.index("push App")
        assert d.r.did.count("sweep App") == 2 and d.r.did.count(
            "push App") == 1
        assert sh(d.app, "rev-parse", "main~1") == tips[1]
        assert d.out(d.app)
        assert d.r.state["run_phase"] == "delivery"


def test_origin_is_taken_in_a_project_that_names_no_lease():
    with door(conf(lease=False), ahead=("App",)) as d:
        theirs = pushed(d.app_far, "src/theirs.py", "x = 1\n")
        assert d.deliver() is False and d.out(d.app)
        assert sh(d.app, "rev-parse", "main~1") == theirs
        assert d.r.did.count("sweep App") == 1


def test_the_run_is_in_the_delivery_while_it_waits_for_the_lease():
    """After a full run made for origin's commits too, which the record said
    the run was still in (review of W3, advisory 18)."""
    with door(ahead=("App",)) as d:
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        seen = []

        def acquire(purpose, work=None):
            seen.append(load_state(d.slice_dir)["run_phase"])
            raise Halted("waiting for the devlock (delivery)")
        d.r._acquire_devlock = acquire
        with contextlib.suppress(Halted):
            d.deliver()
        assert d.r.state["gate_sweep"]["run"] == 2
        assert seen == ["delivery"]


def test_a_red_on_what_origin_brought_sends_the_run_back_with_no_lease():
    for held in (False, True):
        with door(ahead=("App",)) as d:
            def moves(loop, d=d):
                pushed(d.app_far, "src/theirs.py", "x = 1\n")
                loop.sweep_reds.add((PROJECT, "test"))
            d.r.gate_at = {3 if held else 1: moves}
            assert d.deliver() is True
            assert not d.r.devlock.held and not d.out(d.app)
            assert d.rounds[-1]["outcome"] == "back"
            # a resume goes to the full test run, which routes it
            assert d.r.state["run_phase"] == "sweep"


def test_a_red_on_origins_commits_is_routed_where_they_came_in_and_no_further():
    """The docs moved App since the full run. Its rows stand all the same, and
    so they do in the run after the fix."""
    with door() as d:
        local_commit(d.app, "docs/x.md")
        pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        d.r.sweep_reds.add((PROJECT, "test"))
        assert d.deliver() is True
        d.r.script = [fixer("clean", "in_slice", fixes(root=d.deploy))]
        assert quiet(d.r._full_test_run) is False
        assert [step for step in d.r.did if step.startswith(("sweep", "test-"))
                ] == ["sweep Deploy", "test-fixer", "sweep Deploy"]
        assert d.r.state["sweep_runs"] == 3, "the door's, and these two"
        assert d.deliver() is False and d.out(d.deploy)


def test_a_red_on_what_origin_brought_is_routed_whatever_else_moved():
    """The run made for origin's commits was made again in place of it, green,
    where the full run never had the other repo, and where another session
    committed in a shared one meanwhile."""
    for shared in (False, True):
        with door() as d:
            if shared:
                d.r._is_shared = lambda root, d=d: Path(root) == d.deploy
            else:
                sweep = d.r.state["gate_sweep"]
                del sweep["commits"][str(d.deploy)], sweep["results"][1]
            pushed(d.app_far, "src/theirs.py", "x\n")
            d.r.sweep_reds.add((PROJECT, "test"))
            real = d.r._run_sweep_cmd

            def once(root, component, verb, *a, d=d, real=real,
                     shared=shared, **kw):
                row = real(root, component, verb, *a, **kw)
                if verb == "test" and d.r.sweep_reds:
                    d.r.sweep_reds.clear()
                    if shared:
                        local_commit(d.deploy, "docs/theirs.md")
                return row
            d.r._run_sweep_cmd = once
            assert d.deliver() is True
            d.r.script, runs = [fixer("issues", "before_slice")], \
                d.r.state["sweep_runs"]
            assert quiet(d.r._full_test_run) is False
            assert not d.r.script and d.r.state["sweep_runs"] == runs
            assert len(d.r.state["noted_reds"]) == 1


def test_what_origin_brought_is_run_whole_before_the_gate_meets_it():
    """A phase's start took it in. A red of it is measured against origin's
    side there, where the gate's would stop the run."""
    with door(ahead=("App",)) as d:
        d.r.state["gate_sweep"]["origin_since"] = [str(d.app)]
        d.r.sweep_reds.add((PROJECT, "test"))
        assert d.deliver() is True
        assert d.r.did == ["sweep App"]


def test_a_phase_gained_while_a_build_ran_comes_before_the_test_phase():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [
            lambda *_: append_phase("2", "Found late")(d.r) or 0]
        assert d.deliver() is True and d.out(d.app)
        assert d.rounds[-1]["why"] == "the plan gained P2"
        assert not d.r.devlock.held


def test_a_phase_the_plan_gained_runs_before_anything_goes_out():
    """Added in the wait for the lease, the last of the moments the plan was
    not read at (review of W2's fixes, advisory 6)."""
    with door() as d:
        real = d.r._acquire_devlock

        def acquire(purpose, work=None):
            append_phase("2", "Found late")(d.r)
            return real(purpose, work)
        d.r._acquire_devlock = acquire
        assert d.deliver() is True
        assert not d.rows and not d.r.devlock.held
        assert d.rounds[-1]["why"] == "the plan gained P2"


def test_with_no_test_phase_the_driver_takes_origin_and_pushes():
    """A project with no table and no switch: nobody else pushes there, and
    git refused the push over a moved origin (review of W3, advisory 15)."""
    with door(conf(test=False, table=False, take=False, lease=False)) as d:
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        assert d.deliver() is False
        assert d.out(d.app) and d.out(d.deploy)
        assert [row["outcome"] for row in d.rows] == ["pushed", "pushed"]
    with door(conf(test=False, table=False, take=False, lease=False)) as d:
        pushed(d.app_far, "src/slice.py", "theirs\n")       # a conflict
        bail = d.stops("blocked", question=False)
        assert "did not take it in" in bail.details and str(d.app) \
            in bail.details
        assert not d.rows


# -- the hold, and behind a test-fixer's round again --------------------------

def test_the_hold_is_the_first_step_and_a_fixers_round_has_it_read_again():
    with door(script=[fixer("clean", effect=fixes())], ahead=("App",),
              delivery_gates=[False]) as d:
        d.r._owed_hold = lambda: d.r.did.append("hold")
        assert d.deliver() is False
        assert d.r.did[:4] == ["hold", "gate App", "test-fixer", "hold"]
        assert d.r.did.count("hold") == 2


def test_a_fixers_commit_in_the_gate_leaves_what_was_cleared_for_the_push():
    """The hold is read again behind it, and passes: the entry names the very
    test it mended (review of W3's fixes, blocking 7)."""
    with door(ahead=("App",), delivery_gates=[False], script=[fixer(
            "clean", "before_slice", fixes("tests/test_race.py"))]) as d:
        eid = close_out_store.append_entry(
            d.slice_dir, "defect", "A timing-dependent test went red once",
            "`tests/test_race.py` waits 50 ms.", by="code-reviewer R1",
            labels={"area": "sensitive", "repo": "App"})
        close_out_edits.add_note(d.slice_dir, eid, "wrap-up", "A flake.",
                                 clears="push")
        d.r.state["wrap_up"] = {"outcome": "landed", "store": "s",
                                "entries": [eid]}
        assert d.deliver() is False and d.out(d.app)
        assert d.r.did[:2] == ["gate App", "test-fixer"]
        [entry] = close_out_store._read_store(d.slice_dir)["entries"]
        assert f"commit `{d.head(d.app)[:12]}` changed" in \
            entry["notes"][-1]["text"][0]


def test_the_hold_is_read_again_after_a_red_builds_fixer():
    """Its session writes in the report as the gate's fixer does, and what it
    wrote there may be owed before the next push."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", fixes())],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r._owed_hold = lambda: d.r.did.append("hold")
        assert d.deliver() is False and d.out(d.app)
        did = d.r.did[d.r.did.index("test-fixer"):]
        assert "hold" in did[:did.index("push App")]


# -- origin's commits that came in by another way ------------------------------

def test_origins_commits_a_hand_merged_have_the_full_run_made_again():
    """They went out on the gate alone, which runs what changed."""
    for how in ("rebase", "merge"):
        with door() as d:
            pushed(d.app_far, "src/theirs.py", "x\n")
            sh(d.app, "pull", "-q", *(["--rebase"] if how == "rebase" else [
                "--no-rebase", "--no-edit"]), "origin", "main")
            assert d.deliver() is False and d.out(d.app)
            assert steps(d)[0] == "sweep App", how
            assert "sweep Deploy" not in d.r.did


def test_origins_commits_a_phase_merged_have_the_full_run_made_again():
    with door() as d:
        d.r._about_to_land({}, d.app, d.start[d.app], d.head(d.app),
                           "0123abc")
        assert d.r.state["gate_sweep"]["origin_since"] == [str(d.app)]
        assert d.deliver() is False and steps(d)[0] == "sweep App"


# -- a stop, and the resume ---------------------------------------------------

def test_a_run_stopped_with_one_repo_out_goes_on_at_the_next():
    """Killed on the way to the second push, or halted by Pilot at it: the
    resumed run makes that push before its Acceptance, and what the first
    came to stands."""
    for how, exits in (("killed", 130), ("halted", 7)):
        with door() as d, halt_file(d.app.parent) as halt:
            d.r.state.update(
                run_phase="delivery", tail=2, wrap_up=NO_WRAP_UP, review={
                    "runs": 1, "cycle": 1, "round": 0, "reviewed": ["1"],
                    "fix_phases": {}, "unfunded": [], "question": None})
            d.r.state["phases"]["1"]["executor_rounds"] = 1
            d.r._save_state()
            record, left = d.slice_dir / "state.json", []

            def killed(loop, record=record, left=left):
                left.append(record.read_text())
                raise KeyboardInterrupt

            def stops(loop, *_, how=how, halt=halt, killed=killed):
                if how == "halted":
                    halt.touch()
                else:
                    loop.gate_at[len(loop.delivery_gate_calls) + 1] = killed
                return 0
            r = d.again(commands={FOLLOW: [stops]})
            assert quiet(lambda r=r: run_to_exit(r)) == exits
            assert d.out(d.app) and not d.out(d.deploy)
            if how == "killed":     # nothing was written after it
                record.write_text(*left)
            halt.unlink(missing_ok=True)

            r = d.again([V["test_clean"]])
            assert quiet(lambda r=r: run_to_exit(r)) == 0
            assert d.out(d.deploy) and not r.script
            assert [step for step in r.did if not step.startswith("gate ")] \
                == ["push Deploy", f"{FOLLOW} Deploy", "test-agent"]


def test_an_answer_that_a_commit_overtook_is_said_to_be_dropped():
    with door(script=[fixer("issues", "in_slice")],
              delivery_gates=[False]) as d:
        d.stops("red_question")
        local_commit(d.deploy, "docs/note.md")
        d.again()
        assert d.deliver() is False and d.out(d.app)
        assert "no phase is appended for the answer" in flat(
            (d.slice_dir / "log.txt").read_text())


# -- its step in Pilot's list ---------------------------------------------------

def listed(d):
    """The run's list for Pilot as it stands before Delivery."""
    d.r.state["progress"] = pilot_steps.phase_steps(
        "1", "First phase", True) + [
        pilot_steps.finish_step([s], s["code"])[0]
        if s["code"] not in ("delivery", "acceptance") else s
        for s in run_tail.closing_steps(True)]
    d.r._save_state()
    return d


def shown(d, *names):
    """The steps of Delivery's list from `delivery` on: code, state, why, and
    whether its clock stands still."""
    steps = load_state(d.slice_dir)["progress"]
    return [(s["code"], s["state"], s.get("why"), "paused" in s)
            for s in steps if pilot_steps.split_code(s["code"])[1]
            in (names or ("delivery", "acceptance"))]


def test_a_round_is_a_step_and_says_what_it_follows():
    with door() as d:
        listed(d)
        d.r.commands[FOLLOW] = [lambda *_: d.steps.append(shown(d)) or 0,
                                2, 0, 0, 0]
        d.steps = []
        assert d.deliver() is False
        assert d.steps == [[("delivery", "active", None, False),
                            ("acceptance", "pending", None, False)]]
        # Deploy's rollout failed: a round after it is one more step
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        delivery_rounds.tested(d.r)
        local_commit(d.app, "src/late.py")
        assert d.deliver() is False
        # and one behind a phase, which it names
        delivery_rounds.tested(d.r)
        d.r.state["phases"]["2"] = {"status": "merged", "target": PROJECT}
        local_commit(d.app, "src/fix.py")
        assert d.deliver() is False
        delivery_rounds.tested(d.r)
        local_commit(d.app, "src/behind.py")
        assert delivery_rounds.owes(d.r) and d.deliver() is False
        # over a stop at acceptance nothing was left to push
        assert d.deliver() is False
        assert shown(d, "delivery") == [
            ("delivery", "done", None, False),
            ("delivery-2", "done",
             "Goes over it again: the last rollout failed", False),
            ("delivery-3", "done", "Follows P2", False),
            ("delivery-4", "done", "Commits came in behind the last one",
             False),
            ("delivery-5", "done",
             "Goes over it again: the run stopped after the last one", False)]
        steps = load_state(d.slice_dir)["progress"]
        assert [s["label"] for s in steps][-6:] == [
            "Delivery", "Delivery 2", "Delivery 3", "Delivery 4",
            "Delivery 5", "Acceptance"]
        assert {s["kind"] for s in steps[-6:-1]} == {"delivery"}


def test_a_round_behind_a_red_build_says_so():
    with door(ahead=("App",)) as d:
        listed(d)
        d.r.commands[FOLLOW] = [lists_red()]
        d.r.script = [fixer("issues", "in_slice", target="app")]
        assert d.deliver() is True
        assert shown(d, "delivery") == [("delivery", "done", None, False)]
        d.merges("2", d.app)
        assert d.deliver() is False
        assert shown(d, "delivery")[-1] == (
            "delivery-2", "done",
            "Follows P2: the build's red has a phase", False)


def test_the_full_run_for_origins_commits_has_the_clock_while_it_runs():
    """Its own step inside Delivery's, whose clock stands still meanwhile and
    goes on after it."""
    with door(ahead=("App",)) as d:
        listed(d)
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        seen, run = [], d.r._run_sweep_cmd

        def sweeps(*args, **kw):
            seen.append(shown(d, "sweep", "delivery"))
            return run(*args, **kw)
        d.r._run_sweep_cmd = sweeps
        after = []
        d.r.commands[FOLLOW] = [lambda *_: after.append(shown(d)[0]) or 0]
        assert d.deliver() is False and d.out(d.app)
        assert seen[0] == [("sweep", "done", None, False),
                           ("delivery", "active", None, True),
                           ("sweep-2", "active", seen[0][2][2], False)]
        assert "Origin was taken in App" in seen[0][2][2]
        assert after == [("delivery", "active", None, False)]
        assert shown(d, "sweep", "delivery")[1:] == [
            ("delivery", "done", None, False),
            ("sweep-2", "done", seen[0][2][2], False)]


def test_a_stop_leaves_the_rounds_step_and_the_resume_takes_it_up():
    """At Pilot's halt in a follow, and in the full run made for origin's
    commits, with the round's clock standing still."""
    for inside in ("follow", "full run"):
        with door(ahead=("App",)) as d:
            listed(d)

            def halts(*_, **kw):
                raise Halted("the test stops it")
            if inside == "follow":
                d.r.commands[FOLLOW] = [halts]
            else:
                pushed(d.app_far, "src/theirs.py", "x = 1\n")
                d.r._run_sweep_cmd = halts
            with contextlib.suppress(Halted):
                d.deliver()
            assert shown(d, "delivery") == [
                ("delivery", "active", None, inside == "full run")], inside
            d.again()
            assert d.deliver() is False and d.out(d.app)
            assert shown(d, "delivery") == [
                ("delivery", "done", None, False)], inside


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
