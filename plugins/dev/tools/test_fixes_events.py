"""Tests for fixes_events.py: the entry on what the project's push command found, and on a commit
that did not go out with the fixes.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_events.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import testkit_delivery  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, WRAP, pushes  # noqa: E402
from testkit_fixes_delivery import APP, CHECKED, Killed, conf, fix, fixing  # noqa: E402
from testkit_git import local_commit  # noqa: E402


def test_what_the_push_command_found_comes_to_the_operator():
    """A run hands it to acceptance. The pass has none, so it was in the log
    alone (review of P1's last fixes)."""
    finds = testkit_delivery.says(10, "site: down for 94 s", does=pushes())

    def killed(*args):
        finds(*args)
        raise Killed

    config = conf(app=("push", "follow"))
    for ends, ended in ((finds, "ended with exit 10"),
                        (killed, "was cut off by a stop")):
        # over a stop behind it, and entered once
        with fixing(config, commands={WRAP: [ends], FOLLOW: [2]}) as p:
            if ends is killed:
                p.killed()
            p.stops(4, "rollout_failed", commands={WRAP: [ends], FOLLOW: [2]})
            assert p.delivers() == {"B1": "landed"}
            assert f"{WRAP} {APP}" not in p.r.did
            [entry] = [e for e in p.entered() if not e.get("strike")]
            assert entry["headline"].endswith(ended)
            assert close_out_routes.route(entry)[0] == "operator:risk"
            assert "> site: down for 94 s" in entry["body"]
            assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()
    # one that found nothing, or that made no push
    for runs, code in (([testkit_delivery.says(0, does=pushes())], None),
                       ([testkit_delivery.says(4)] * 3, 3)):
        with fixing(config, commands={WRAP: runs}) as p:
            if code:
                p.stops(3, "blocked")
            p.delivers(answer=("leave-out", "no") if code else None)
            assert not p.entered()


def test_the_pass_pushes_nothing_that_somebody_committed_on_the_base():
    """A run that stands stopped there, whose phase nobody has reviewed. The
    fixes go out beside it, and the operator, who may have meant that commit to
    go with them, is told that it did not."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        theirs = local_commit(p.repos[APP], "phase.txt")
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == theirs
        [entry] = p.entered()
        assert "local: phase.txt" in " ".join(entry["body"])
        assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        theirs = local_commit(p.repos[APP], "phase.txt")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"), at=theirs)
        assert "next push" not in p.card("B1")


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
