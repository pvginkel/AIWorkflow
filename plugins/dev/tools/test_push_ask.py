#!/usr/bin/env python3
"""Tests for push_ask — with no grant for a push that deploys, no repo goes out
that the operator was not asked about. Over Delivery's own world
(testkit_delivery.py), in real git; no session and none of a project's commands
runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_push_ask.py` or via pytest.
"""

import contextlib
import io
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import push_ask  # noqa: E402
import testkit_fixes_delivery  # noqa: E402
from testkit_delivery import conf, door  # noqa: E402
from testkit_driver import PROJECT, patched, run_loop  # noqa: E402
from testkit_fixes_delivery import APP, LEAVE, SIB, fix, fixing, labels  # noqa: E402
from testkit_git import commit_file, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import load_state  # noqa: E402

BY_HAND = "## Push order\n\n- by hand — the stage's first deploy"


def launched(d, *said, **kw):
    """The driver of `d`, taken up by a launch that says `said` of the grant."""
    d.again(**kw)
    [d.r.ask_push] = said or (None,)
    push_ask.launched(d.r)
    d.r._save_state()
    return d


def asks(d):
    [ask] = d.stops("push_ask").asks
    assert not d.r.did, "before anything of it ran"
    return ask


def test_a_repo_that_nobody_was_asked_about_stops_the_run_before_its_push():
    """A phase had committed in it outside its Target, or a finding's phase had
    it: with auto pilot off it went out as any other (L6 of the last review)."""
    with door() as d:
        ask = asks(launched(d, [PROJECT]))
        assert "Deploy, which you were not asked about" in ask["headline"]
        assert "you were asked about App" in ask["body"]
        assert "- Deploy: local: src/slice.py" in ask["body"], ask["body"]
        assert "does not say whether a push deploys" in ask["body"]
        assert ask["proposal"] == "Push this slice's commits in Deploy, and " \
                                  "deploy it"
        # a launch that says nothing opens nothing
        asks(launched(d))
        assert d.r.state["push_ask"] == [PROJECT]
        # agreed to, beside what the start had
        launched(d, ["../Deploy"])
        assert d.r.state["push_ask"] == [PROJECT, "../Deploy"]
        assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)


def test_one_that_they_hold_is_passed_over_and_the_rest_goes_out():
    with door() as d:
        asks(launched(d, [PROJECT]))
        path = d.slice_dir / "plan.md"
        path.write_text(path.read_text().replace(
            "## Phases\n", "## Push holds\n\n- ../Deploy — 'not yet'\n\n"
                           "## Phases\n"))
        launched(d)
        assert d.deliver() is False
        assert d.out(d.app) and not d.out(d.deploy)


def test_with_the_grant_nothing_is_asked_and_nothing_is_on_record():
    with door() as d:
        launched(d)
        assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)
        assert "push_ask" not in d.r.state
    with door() as d:       # a brief that has it by now lifts an earlier one
        asks(launched(d, [PROJECT]))
        launched(d, False)
        assert "push_ask" not in d.r.state
        assert d.deliver() is False and d.out(d.deploy)


def test_a_push_that_deploys_nothing_is_not_asked_about():
    text = conf(deploy=()).replace("[push]\n", "[push]\ndeploys = false\n")
    if "deploys" not in text:
        text += "[push]\ndeploys = false\n"
    with door(text) as d:
        launched(d, [])
        assert d.deliver() is False and d.out(d.app)


def test_a_phase_that_switches_the_pushes_on_has_them_asked_first():
    """The start asked nothing, since the project pushed nothing then."""
    with door(conf(push=False, table=False, take=False, lease=False),
              ahead=("App",)) as d:
        launched(d, [])
        assert not d.r.cfg.push, "read as the driver starts"
        (d.app / ".aiworkflowrc").write_text(conf())
        sh(d.app, "commit", "-qam", "the pushes, on")
        ask = asks(d)
        assert "App, which deploys" in ask["headline"]
        assert "there was no push to ask you about" in ask["body"]


def test_it_comes_before_a_session_pushes_too():
    with door(plan=BY_HAND) as d:
        asks(launched(d, [PROJECT]))


def test_the_answer_reaches_the_run_over_its_launch():
    """The whole of the real `run()`: launched, stopped, and taken up again."""
    with door() as d:
        assert d.runs(ask_push=[PROJECT]) == 4
        assert "push" in Path(load_state(d.slice_dir)["bailouts"][-1][
            "document"]).name
        assert d.runs() == 4
        assert d.runs([V["test_clean"]], ask_push=["../Deploy"]) == 0
        assert d.out(d.deploy)


# -- the fixes pass ------------------------------------------------------------

BOTH = (("B1", APP), ("B2", SIB))


def said(what):
    """What the pass's launch says of the grant."""
    def prep(loop):
        loop.ask_push = what
    return prep


def test_the_pass_asks_before_its_first_push_of_a_repo_nobody_was_asked_about():
    """Auto pilot was off, or was switched off since the run: a fix in a repo that
    the run had pushed nothing in went out, and deployed, with no question (left of
    L6)."""
    with fixing(fixes=BOTH) as p:
        # agreed to in the run, by the name that its launch gave
        p.stops(4, "push_ask", prep=said([PROJECT]))
        assert not p.steps and p.out(APP) == p.out(SIB) == []
        assert "Sibling, which deploys" in p.ask["headline"]
        assert '"B2 reads wrong" (B2) `fix now`' in p.ask["body"]
        assert "B1" not in p.ask["body"]
        assert labels(p.ask) == ["Push them", LEAVE]
        assert p.ask["recommend"] == "Push them"
        # a launch that says nothing opens nothing
        p.stops(4, "push_ask")
        assert p.delivers(prep=said(["../Sibling"])) == {
            "B1": "landed", "B2": "landed"}
        assert p.state["push_ask"] == [PROJECT, "../Sibling"]


def test_the_pass_takes_a_no_as_the_fixes_left_out():
    with fixing() as p:
        p.stops(4, "push_ask", prep=said([]))
        assert p.delivers(answer=("leave-out", "not now")) == {"B1": "carded"}
        assert p.out(APP) == [] and "not now" in p.card("B1")
        assert p.kept_on_its_branch(APP, fix("B1"))


def test_the_pass_does_not_ask_about_a_repo_that_the_run_pushed():
    """Nor about one that its acceptance session pushed, where the project names no
    command to follow a build: git's own log has that. A push that somebody else
    made there is none of the run's."""
    def pushed(by_the_run):
        def plant(slice_dir):
            state = load_state(slice_dir)
            landed = state["phases"]["1"]["landed"]
            root = Path(landed["root"])
            sha = commit_file(root, "p1.py", "ONE = 1\n", "P1: the code")
            sh(root, "push", "-q")
            if by_the_run:
                landed["head"] = sha
            (slice_dir / "state.json").write_text(json.dumps(state))
        return plant

    with fixing(plant=pushed(True)) as p:
        assert p.delivers(prep=said([])) == {"B1": "landed"}
        assert "push_ask" in p.state
    with fixing(plant=pushed(False)) as p:
        p.stops(4, "push_ask", prep=said([]))


def test_what_the_driver_pushed_is_known_by_its_own_record_too():
    """A push wrapper that names a URL leaves no line in git's log."""
    with door(ahead=("App",)) as d:
        assert push_ask.went_out(d.r) == []
        assert d.deliver() is False and d.out(d.app)
        sh(d.app, "reflog", "expire", "--expire=now", "--all")
        assert push_ask.went_out(d.r) == [str(d.app)]


def test_a_pass_with_the_grant_is_asked_nothing():
    with fixing(fixes=BOTH) as p:
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert "push_ask" not in p.state
    with fixing(fixes=BOTH) as p:        # its brief has it by now
        p.stops(4, "push_ask", prep=said([PROJECT]))
        assert p.delivers(prep=said(False)) == {"B1": "landed", "B2": "landed"}
        assert "push_ask" not in p.state


def test_a_pass_of_a_project_that_does_not_push_is_asked_nothing():
    with fixing(testkit_fixes_delivery.conf(push=False)) as p:
        assert p.delivers(prep=said([])) == {"B1": "landed"}


# -- the command line ----------------------------------------------------------

def test_the_launch_names_the_repos_on_its_command_line():
    for argv, what in (([], None), (["--ask-push"], []),
                       (["--ask-push", "app", "../Lib"], ["app", "../Lib"]),
                       (["--no-ask-push"], False)):
        for command, more in (("run", ["--resume"]), ("fixes", ["--detach"])):
            given = []
            with patched(run_loop, **{f"cmd_{command}": given.append}), \
                    patched(sys, argv=["run_loop.py", command, "slices/074_x",
                                       *more, "--spec-push", *argv]):
                run_loop.main()
            assert given[0].ask_push == what, command
            assert given[0].slice_dir == "slices/074_x"
    with contextlib.redirect_stderr(io.StringIO()), patched(
            sys, argv=["run_loop.py", "run", "x", "--ask-push", "--no-ask-push"]):
        try:
            run_loop.main()
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError("a launch says one of the two")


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
