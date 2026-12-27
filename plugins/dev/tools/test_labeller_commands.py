"""Tests for labeller_commands — the command class of a Bash command, by docs/labeller-rules.md's
list.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_commands.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_labeller_tools import _cls  # noqa: E402


def test_each_rule_of_the_command_class_list():
    cases = {
        "timeout 3600 track_build.py Orchard/Build-Main --hash 1a2b3c4": "ci_wait",
        "python3 ~/.local/bin/track_build.py Orchard --buildnr 12": "ci_wait",
        "python3 /x/plugins/dev/tools/run_loop.py wait --slice 7": "chunked_wait",
        '"/x/tools/plan_loop.py" wait': "chunked_wait",
        "python3 /x/tools/long_run.py wait --id 3": "chunked_wait",
        "python3 /x/tools/run_loop.py gate P2": "gate",
        "python3 /x/tools/spec_check.py --slice 7": "gate",
        "kc project test --project backend": "test_suite",
        "pytest -q tests/": "test_suite",
        "python3 -m pytest -x": "test_suite",
        "cd sidecar && go test ./...": "test_suite",
        "npx playwright test tests/a.spec.ts": "test_suite",
        "pnpm -C frontend exec playwright test": "test_suite",
        "npm test": "test_suite",
        "npm run test -- --watch=false": "test_suite",
        "pnpm --dir frontend test": "test_suite",
        "uv run --with pytest python3 tools/test_a.py": "test_suite",
        "vitest run": "test_suite",
        "npx vitest --run src/": "test_suite",
        "pnpm -C frontend exec vitest run": "test_suite",
        "node --test tests/": "test_suite",
        "node --experimental-strip-types --test": "test_suite",
        "yarn test": "test_suite",
        "yarn --cwd web run test:unit": "test_suite",
        "yarn workspace web test": "test_suite",
        "node scripts/build.js --test": None,
        "kc project lint": "gate",
        "kc project build --project frontend": "gate",
        "uv run ruff check .": "gate",
        "mypy app": "gate",
        "pnpm exec tsc --noEmit": "gate",
        "golangci-lint run": "gate",
        "ansible-lint site.yml": "gate",
        "sleep 30": "sleep_poll",
        "until curl -s localhost:8080; do sleep 2; done": "sleep_poll",
        "git -C /work/Orchard status": "git",
        "ls -la": None,
        "python3 tools/test_a.py": None,
    }
    for cmd, want in cases.items():
        assert _cls(cmd) == want, (cmd, _cls(cmd))


def test_the_first_rule_that_holds_decides():
    assert _cls("git pull && kc project test; sleep 5") == "test_suite"
    assert _cls("kc project lint && kc project test") == "test_suite"
    assert _cls("sleep 60; track_build.py Orchard --hash abcd123") == "ci_wait"
    assert _cls("git add x && python3 /x/run_loop.py gate P1") == "gate"
    assert _cls("ruff check . && uv run --with pytest pytest") == "test_suite"


def test_wrappers_hide_no_program():
    assert _cls("cexec python uv run --with pytest pytest plugins -q") == "test_suite"
    assert _cls("cexec go sh -c 'cd /work/Orchard/sidecar && go test ./...'") == "test_suite"
    assert _cls("FOO=1 timeout -k 5 600 env BAR=2 pytest") == "test_suite"
    assert _cls("cd /tmp && timeout 1500 track_build.py Orchard --hash abcd123 > /tmp/t.log 2>&1"
                ) == "ci_wait"


def test_a_program_named_in_quoted_text_or_a_heredoc_does_not_count():
    assert _cls("echo 'run pytest and go test later'") is None
    assert _cls('git commit -m "run kc project test before sleep 5"') == "git"
    assert _cls("cat > /tmp/notes.md <<'EOF'\npytest -q\nsleep 30\ntrack_build.py X\nEOF") is None
    assert _cls("grep -n 'track_build.py' docs/x.md") is None


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
