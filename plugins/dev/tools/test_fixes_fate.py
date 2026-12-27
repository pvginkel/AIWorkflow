"""Tests for fixes_fate.py: what the card of a fix says of its half that is on origin, or in the
spec repo.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_fate.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_delivery import FOLLOW, SCAN, fixer  # noqa: E402
from testkit_fixes import FIXES, fix_in  # noqa: E402
from testkit_fixes_delivery import APP, CHECKED, SIB, fix, fixing, page  # noqa: E402


def in_both(p):
    """The fix of `B1` has a half in each repo."""
    return [fix_in(p.repos[APP], "B1", "a.txt")]


def test_a_fix_with_one_half_on_origin_says_so_on_its_card():
    """Left out by a red gate, and by the operator."""
    def ends(p):
        def call(loop, *_):
            p.moves(APP, "pins.yaml")()
            loop.delivery_gates[:] = [True] * 3 + [False] * 2
            return 0
        return call
    for red in (True, False):
        with fixing(fixes=(("B1", SIB),),
                    script=[fixer("issues", "in_slice")] * red) as p:
            if red:
                assert p.run(also=in_both(p), commands={
                    FOLLOW: [ends(p)]}) == 0
            else:
                p.stops(4, "rollout_failed", also=in_both(p),
                        commands={FOLLOW: [2]})
                assert p.run(answer=("leave-out", "leave it")) == 0
            assert p.out(SIB) == [fix("B1")]
            assert fix("B1") not in p.out(APP)
            card = p.card("B1")
            assert "only a part of it is on origin, " \
                f"`{p.head(SIB)[:12]}` in {SIB}" in card
            assert f"is on the branch `{FIXES}` in {APP}" in card
            assert ("its rollout failed" in card) is not red
            assert not p.did("B1")


def test_a_half_in_the_spec_repo_is_on_the_card_of_the_other_half():
    """Left out by a red gate, and by the operator (blocking 6 of the review of
    W6's fixes)."""
    for red in (True, False):
        with fixing(CHECKED, commands={SCAN: [1]},
                    script=[fixer("issues", "in_slice")] * red) as p:
            if red:
                assert p.run(also=[page(p), lambda loop: loop.delivery_gates
                                   .extend([False] * 2)]) == 0
            else:
                p.stops(4, "delivery_hold", also=[page(p)])
                assert p.run(answer=("leave-out", "leave it")) == 0
            assert p.fx["entries"]["B1"]["state"] == "carded"
            card = p.card("B1")
            assert f"`{p.made[0][1][:12]}` in {p.w.specs.name}" in card
            assert f"is on the branch `{FIXES}` in {APP}" in card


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
