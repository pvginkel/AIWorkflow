"""Tests for turn_shell — the steps a Bash command is split into.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_turn_shell.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import turn_shell  # noqa: E402


def test_a_command_splits_into_steps_but_not_inside_quotes_or_heredocs():
    assert turn_shell.bash_segments("cat a.py; cat b.py && grep x c.py") == [
        "cat a.py", "cat b.py", "grep x c.py"]
    assert turn_shell.bash_segments("close_out.py append --headline 'a; b'") == [
        "close_out.py append --headline 'a; b'"]
    assert len(turn_shell.bash_segments(
        "python3 - <<'PY'\nimport os; os.remove('x')\nPY")) == 1


def test_a_step_splits_where_the_shell_does():
    assert turn_shell.bash_segments('echo "a \\"b; c\\" d"; cat x.py') == [
        'echo "a \\"b; c\\" d"', "cat x.py"]
    assert turn_shell.bash_segments("X=$(cd a; ls) && cat b.py") == ["X=$(cd a; ls)", "cat b.py"]
    assert turn_shell.bash_segments("# what's next\nkc project lint") == ["kc project lint"]
    assert turn_shell.bash_segments("pnpm dev & sleep 5") == ["pnpm dev", "sleep 5"]
    assert turn_shell.bash_segments("kc project test > /tmp/t.log 2>&1") == [
        "kc project test > /tmp/t.log 2>&1"]


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
