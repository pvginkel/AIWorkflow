"""Tests for loop_log — the log a loop writes to is the file at its path, whatever another session
does there.

Stdlib only; runs standalone and under pytest. The loops' own tests of it are in test_run_state.py,
test_planning_state.py and, for a detached driver's stderr, test_detached_run.py.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_loop_log.py` or via pytest.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loop_log  # noqa: E402
from testkit_git import plain_git  # noqa: E402
from testkit_loop_log import THEIRS, replaced  # noqa: E402


def test_a_line_is_on_disk_as_it_is_written_behind_what_was_there():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "log.txt"
        path.write_text("an earlier run\n")
        with loop_log.open_log(path) as log:
            log.write("one \u2192 two\n")
            assert path.read_text() == "an earlier run\none \u2192 two\n"
            log.write("a lone surrogate \udcff\n")
        assert path.read_text().endswith("a lone surrogate \\udcff\n")


def test_a_log_replaced_under_its_writer_is_opened_anew_each_time():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "log.txt"
        with loop_log.open_log(path) as log:
            log.write("one\n")
            with replaced(path) as was:
                log.write("two\n")
                assert was.read() == "one\n"
            assert path.read_text() == THEIRS + "two\n"
            with replaced(path, "") as was:
                log.write("three\n")
                assert was.read() == THEIRS + "two\n"
            assert path.read_text() == "three\n"


def test_a_log_that_is_gone_is_made_again():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "log.txt"
        with loop_log.open_log(path) as log:
            log.write("one\n")
            path.unlink()
            log.write("two\n")
        assert path.read_text() == "two\n"


def test_a_log_whose_folder_was_moved_goes_on_in_the_file_that_was_open():
    with tempfile.TemporaryDirectory() as tmp:
        folder, moved = Path(tmp) / "backlog", Path(tmp) / "completed"
        folder.mkdir()
        with loop_log.open_log(folder / "log.txt") as log:
            log.write("one\n")
            folder.rename(moved)
            log.write("two\n")
        assert not folder.exists()
        assert (moved / "log.txt").read_text() == "one\ntwo\n"


def test_a_log_git_stashed_and_put_back_has_every_line():
    def git(*args):
        subprocess.run(["git", "-C", tmp, *args], check=True, capture_output=True)

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        git("init", "-q")
        path = Path(tmp) / "log.txt"
        with loop_log.open_log(path) as log:
            log.write("one\n")
            git("add", "log.txt")
            git("commit", "-qm", "the log is tracked")
            log.write("two\n")
            opened = os.stat(path).st_ino
            git("stash")
            git("stash", "pop")
            assert os.stat(path).st_ino != opened
            log.write("three\n")
        assert path.read_text() == "one\ntwo\nthree\n"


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
