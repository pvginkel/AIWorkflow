"""Tests for delivery_push.py: a push that does not go out, what tells whether it did, and the
command that follows it to its end.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_push.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_push  # noqa: E402
import delivery_told  # noqa: E402
import testkit_delivery  # noqa: E402
from loop_errors import Bailout, Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    T1,
    WRAP,
    BuildLoop,
    conf,
    door,
    fixer,
    fixes,
    lists_red,
    pushes,
    quiet,
)
from testkit_git import pushed, sh  # noqa: E402
from testkit_slice import flat, load_state  # noqa: E402

# -- a push that does not go out ------------------------------------------------

def test_a_push_origin_moved_under_is_made_again_on_what_it_moved_to():
    with door(ahead=("App",)) as d:
        real, raced = d.r._git_attempt, []

        def attempt(*args, root):
            if args[0] == "push" and not raced:
                raced.append(pushed(d.app_far, "src/theirs.py", "x = 1\n"))
            return real(*args, root=root)
        d.r._git_attempt = attempt
        assert d.deliver() is False
        assert d.out(d.app) and (d.app / "src" / "theirs.py").exists()
        assert [(row["pushed"], row["outcome"]) for row in d.rows] == [
            (False, "not_pushed"), (True, "delivered")]
        assert d.r.sleeps == [], "origin had moved: nothing to wait for"


def test_a_push_that_never_goes_out_stops_the_run_and_a_resume_makes_it():
    with door(ahead=("App",)) as d:
        real = d.r._git_attempt
        d.r._git_attempt = lambda *args, root: (
            (1, "remote: no") if args[0] == "push" else real(*args, root=root))
        bail = d.stops("blocked", question=False)
        assert "did not reach origin in 3 tries" in bail.details
        assert "remote: no" in bail.details
        assert d.r.sleeps == [delivery_push.PUSH_WAIT] * 2
        assert len(d.rows) == 3 and d.rounds[0]["outcome"] is None
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert len(d.rounds) == 1 and r.did.count("push App") == 1


def test_the_tries_of_a_push_start_over_at_a_resume_and_once_one_went_out():
    """A round with a red build in it pushes the same repo twice, and may meet
    a moved origin each time."""
    with door(loop=BuildLoop, ahead=("App",)) as d:
        refused = [1, 1, 1, 1, 1, 0, 1, 1, 0]

        def refuses(r):
            real = r._git_attempt
            r._git_attempt = lambda *args, root: (
                (1, "remote: no") if args[0] == "push" and refused.pop(0)
                else real(*args, root=root))
        refuses(d.r)
        d.stops("blocked", question=False)
        assert len(refused) == 6
        refuses(d.again([fixer("clean", "in_slice", fixes())], here=[[T1]],
                        commands={FOLLOW: [lists_red(T1)]}))
        assert d.deliver() is False and d.out(d.app) and not refused


def test_whether_a_wrapper_pushed_is_read_off_origin_never_off_its_exit():
    """PilotApp's roll check exits 1 for a read that failed and 2 for a late
    roll after a push that went out, and 4 where it made none."""
    def pushes(code):
        return lambda loop, env, log: sh(
            env["DEV_PUSH_REPO"], "push", "-q", "origin",
            env["DEV_PUSH_BRANCH"]) and code or code

    config = conf(app=("push", "follow"))
    with door(config, ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False
        [row] = d.rows
        assert row["pushed"] and row["outcome"] == "delivered"
        assert row["push"]["exit"] == 1
        said = flat(delivery_told.told(d.r))
        assert f"`{WRAP}` ended with exit 1" in said
        assert "what it found is yours to rule on" in said
    # not run on it: what it looks at across the push nobody saw
    with door(config, ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(0)]
        assert d.deliver() is False
        d.rows[-1]["push"] = None
        assert f"`{WRAP}` was not run on it" in flat(delivery_told.told(d.r))
    # a success said over a push that was not made, and one a roll held up
    with door(config, ahead=("App",)) as d:
        d.r.commands[WRAP] = [0, 4, pushes(0)]
        assert d.deliver() is False and d.out(d.app)
        assert [row["pushed"] for row in d.rows] == [False, False, True]
        assert d.r.sleeps == [delivery_push.PUSH_WAIT] * 2
        assert d.r.did.count(f"{FOLLOW} App") == 1


def test_a_plain_push_whose_connection_drops_after_the_ref_moved_is_out():
    with door(ahead=("App",)) as d:
        real = d.r._git_attempt

        def attempt(*args, root):
            code, out = real(*args, root=root)
            return (1, "the remote end hung up") if args[0] == "push" else (
                code, out)
        d.r._git_attempt = attempt
        assert d.deliver() is False
        assert d.r.did.count("push App") == 1
        assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_an_origin_that_cannot_be_reached_is_asked_again_and_then_stops():
    """After a refused push, and after a wrapper that may have pushed: then
    nothing is pushed twice."""
    config = conf(app=("push", "follow"))
    for down, stops in ((1, False), (9, True)):
        with door(config, ahead=("App",)) as d:
            real, tries = d.r._fetch_origin, []

            def fetch(root, d=d, real=real, tries=tries, down=down):
                if f"{WRAP} App" in d.r.did and len(tries) < down:
                    tries.append(root)
                    raise Bailout("git_failed", details="no route to host")
                return real(root)
            d.r._fetch_origin = fetch
            d.r.commands[WRAP] = [lambda loop, env, log: sh(
                env["DEV_PUSH_REPO"], "push", "-q", "origin", "main") and 0]
            if stops:
                bail = d.stops("blocked", question=False)
                assert "did not reach origin in 3 tries" in bail.details
                assert d.rows[-1]["outcome"] is None
                d.again()
            assert d.deliver() is False
            assert sum(cmd == WRAP for cmd, *_ in d.r.command_calls) == (
                0 if stops else 1)
            assert [row["outcome"] for row in d.rows] == ["delivered"]


# -- how the follow command says it ended --------------------------------------

def test_a_command_that_cannot_tell_is_run_once_more_and_then_the_run_stops():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [3, None, 9]
        bail = d.stops("blocked", question=False)
        assert "could not tell, twice" in bail.details
        assert "no exit within the driver's cap" in bail.details
        assert d.r.did.count("push App") == 1
        # the push is out: the resume follows the same commit, and pushes none
        r = d.again(commands={FOLLOW: [7, 0]})
        assert d.deliver() is False
        assert "push App" not in r.did and r.did.count(f"{FOLLOW} App") == 2
        assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_a_command_that_hung_to_the_drivers_cap_is_not_started_again():
    """It would hold the lease for as long once more."""
    for config, cmd in ((conf(), FOLLOW),
                        (conf(app=("push", "follow")), WRAP)):
        with door(config, ahead=("App",)) as d:
            d.r.commands[cmd] = [None]
            bail = d.stops("blocked", question=False)
            assert "no exit within the driver's cap of 3 hours" in bail.details
            assert d.r.did.count(f"{cmd} App") == 1


def test_a_stop_that_no_document_carries_quotes_the_end_of_the_output():
    """The session reads such a stop in bailout.json alone, and a command says
    the way out in its last line (review of P1's last fixes)."""
    way_out = "nothing builds this repo: start it by hand, then resume"
    for cmd in (FOLLOW, WRAP):
        with door(conf(app=("push", "follow")), ahead=("App",)) as d:
            d.r.commands[WRAP] = [pushes()]
            d.r.commands[cmd] = [testkit_delivery.says(4, "looking", way_out)] * 3
            bail = d.stops("blocked", question=False)
            assert bail.details.endswith(
                f"The end of its output:\n\n> looking\n> {way_out}")
            assert way_out in json.loads(
                (d.slice_dir / "bailout.json").read_text())["details"]


# -- a stop, and the resume ----------------------------------------------------

def test_a_push_a_stop_fell_behind_is_not_made_again():
    """Killed inside the wrapper: origin says whether it had pushed."""
    for went in (True, False):
        with door(conf(app=("push", "follow")), ahead=("App",)) as d:
            def killed(loop, env, log, went=went):
                if went:
                    sh(env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
                raise KeyboardInterrupt
            d.r.commands[WRAP] = [killed]
            with contextlib.suppress(KeyboardInterrupt):
                d.deliver()
            assert load_state(d.slice_dir)["delivery"]["rounds"][0][
                "pushes"][0]["pushed"] is False
            r = d.again(commands={WRAP: [lambda loop, env, log: sh(
                env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
                and 0 or 0]})
            assert d.deliver() is False and d.out(d.app)
            assert r.did.count(f"{WRAP} App") == (0 if went else 1)
            assert r.did.count(f"{FOLLOW} App") == 1
            assert d.rows[-1]["outcome"] == "delivered"


def test_pilots_halt_ends_the_wait_on_a_build_and_the_resume_waits_again():
    with door(ahead=("App",)) as d:
        def halted(loop, env, log):
            raise Halted("while it followed")
        d.r.commands[FOLLOW] = [halted]
        try:
            d.deliver()
        except Halted:
            pass
        else:
            raise AssertionError("the halt did not pass")
        assert d.rows[0]["pushed"] and d.rows[0]["outcome"] is None
        r = d.again()
        assert d.deliver() is False
        assert "push App" not in r.did
        assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_a_red_build_a_stop_cut_short_is_not_followed_again():
    """The build is over and its red known: the resume goes on with its road,
    on the runs that placed it."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        def killed(*args):
            raise KeyboardInterrupt
        d.r._sweep_fixer_prompt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        r = d.again([fixer("clean", "in_slice", fixes())])
        quiet(r._finish_sweep_fixer)        # the resume's first work
        assert r.did == ["test-fixer"]
        assert d.deliver() is False
        assert "tests App" not in r.did and r.did.count("test-fixer") == 1
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]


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
