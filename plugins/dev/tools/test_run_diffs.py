"""Tests for run_diffs.py — the pairs of a phase's `Review:` file as the phase began, read from
a state that has none.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_driver import RunLoop  # noqa: E402


def test_a_snapshot_less_phase_state_counts_every_pair():
    """A phase begun on a plugin that took no snapshot reads as an empty
    baseline; an off-shape entry is skipped, never a crash."""
    read = RunLoop._review_set_start
    assert read({}) == set() and read({"review_set_start": None}) == set()
    assert read({"review_set_start": [["/c", "abc1234"], ["/x"], "junk",
                                      [1, 2]]}) == {("/c", "abc1234")}


def test_a_snapshot_less_phase_state_flags_every_line_naming_two_commits():
    read = RunLoop._review_set_ambiguous_start
    assert read({}) == set()
    assert read({"review_set_ambiguous_start": None}) == set()
    assert read({"review_set_ambiguous_start": [
        ["/c", ["abc1234", "def5678"]], ["/x"], "junk", [1, ["abc1234"]],
        ["/y", "abc1234"], ["/z", ["abc1234", 5]]]}) == {
        ("/c", ("abc1234", "def5678"))}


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
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
