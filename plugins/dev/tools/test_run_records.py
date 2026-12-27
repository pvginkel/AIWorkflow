"""Tests for run_records — where a slice's records are, and what slice.md says of the slice.
What a run writes there is in test_run_state.py.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_records.py` or via pytest.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_records  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402


def test_a_slices_records_are_named_for_its_spec_repo_and_its_folder():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec = Path(tmp) / "checkout-of-specs"
        spec.mkdir()
        sh(spec, "init", "-q", "-b", "main")
        sh(spec, "remote", "add", "origin",
           "git@github.com:owner/PilotAppSpecs.git")
        data = Path(tmp) / "data"
        want = data / "runs" / "PilotAppSpecs" / "012_the_slice"
        # the same folder wherever the slice sits as it moves
        for bucket in ("backlog", "active", "completed"):
            slice_dir = spec / "slices" / bucket / "012_the_slice"
            slice_dir.mkdir(parents=True)
            assert run_records.run_records_dir(slice_dir, data_dir=data) == want
        sh(spec, "remote", "set-url", "origin",
           "https://github.com/owner/OtherSpecs/")
        assert run_records.run_records_dir(slice_dir, data_dir=data) == \
            data / "runs" / "OtherSpecs" / "012_the_slice"
        sh(spec, "remote", "remove", "origin")
        assert run_records.run_records_dir(slice_dir, data_dir=data) == \
            data / "runs" / "checkout-of-specs" / "012_the_slice"
        # no data folder (the suite's), no records
        assert run_records.run_records_dir(slice_dir) is None


def test_a_slices_card_is_its_front_matters_issue_line_and_its_title_its_first_heading():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        assert run_records.slice_card_and_title(folder) == {}, "no slice.md, no facts"
        md = folder / "slice.md"
        md.write_text("---\nneeds: 044\nissue:  P-12, P-13 \n# not the title\n---\n"
                      "## Asks\n\n# The title #1\n\n# A later heading\n")
        assert run_records.slice_card_and_title(folder) == {
            "card": "P-12, P-13", "title": "The title #1"}, "as given, unchecked"
        md.write_text("---\nissue: P-12\n# never closed\n")
        assert run_records.slice_card_and_title(folder) == {
            "card": None, "title": "never closed"}, "no front matter: its lines are prose"
        md.write_text("issue: P-12\n\nNo heading at all.\n")
        assert run_records.slice_card_and_title(folder) == {"card": None}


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
