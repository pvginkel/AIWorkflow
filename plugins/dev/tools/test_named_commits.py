"""Tests for named_commits — the clone and commit pairs of a phase's `Review:` file.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_named_commits.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import named_commits  # noqa: E402
from testkit_verdicts import SHA_A, SHA_B, SHA_B2, SHA_C, bump_row, ledger  # noqa: E402


def test_review_set_pairs_reads_clone_and_sha_off_any_line():
    text = ledger(("A", "/work/scratch/A", SHA_A),
                  ("B", "/work/scratch/B", SHA_B),
                  # a second file in B's one commit: the same pair
                  ("B", "/work/scratch/B", SHA_B)) + "\n".join([
        "| D | Jobs/D | `/work/scratch/D` | `main` | `Jenkinsfile` | — |",
        "Prose naming /work/scratch/E and no commit at all.",
        "A commit alone: 1234abc, with no clone.",
        "- /work/scratch/F (deadbeef, then f00d123),",
        "|`/work/scratch/G`|`main`|`abc1234`|",
    ])
    assert named_commits.review_set_pairs(text) == [
        ("/work/scratch/A", SHA_A), ("/work/scratch/B", SHA_B),
        # the last sha on the line; a hex word with no digit is no sha
        ("/work/scratch/F", "f00d123"),
        # a table written without spaces
        ("/work/scratch/G", "abc1234")]
    assert named_commits.review_set_pairs("") == []


def test_a_line_naming_two_commits_is_no_pair():
    """Slice 055's rows named each bump and then its parent, and the last
    sha handed the reviewer the parent (AIWF-62). A short and a full form
    of one commit are one commit."""
    text = (ledger(("A", "/work/scratch/A", SHA_A))
            + bump_row("/work/scratch/B", SHA_B, SHA_B2)
            + f"- /work/scratch/C: {SHA_C[:7]} ({SHA_C})\n"
            + f"- /work/scratch/D: {SHA_A}, then {SHA_A[:9]}\n")
    assert named_commits.review_set_pairs(text) == [
        ("/work/scratch/A", SHA_A), ("/work/scratch/C", SHA_C),
        ("/work/scratch/D", SHA_A)]


def test_review_set_ambiguous_reads_the_lines_naming_two_commits():
    text = (ledger(("A", "/work/scratch/A", SHA_A))
            + bump_row("/work/scratch/B", SHA_B, SHA_B2)
            # the same row again: one line
            + bump_row("/work/scratch/B", SHA_B, SHA_B2)
            + f"- /work/scratch/C: {SHA_C[:7]} ({SHA_C})\n"
            # a short form, a second commit, the full form: two commits,
            # each where it first appears, the longer form kept
            + f"- /work/scratch/E: {SHA_C[:8]}, 1234abc, {SHA_C}\n")
    assert named_commits.review_set_ambiguous(text) == [
        ("/work/scratch/B", (SHA_B, SHA_B2)),
        ("/work/scratch/E", (SHA_C, "1234abc"))]
    assert named_commits.review_set_ambiguous("") == []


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
