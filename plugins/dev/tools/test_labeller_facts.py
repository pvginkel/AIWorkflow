"""Tests for labeller_facts — what a main transcript's own content holds for the adoption rules.

The transcript is invented, written into a temp dir.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_facts.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_facts  # noqa: E402


def test_read_facts_on_an_invented_transcript():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.jsonl"
        lines = [
            {"type": "user", "cwd": "/work/Foo", "entrypoint": "cli",
             "message": {"content": "<command-name>/clear</command-name>"}},
            {"type": "user", "cwd": "/work/Foo", "entrypoint": "cli",
             "message": {"content": "<command-message>dev:run-slice</command-message>\n"
                                    "<command-name>/dev:run-slice</command-name>\n"
                                    "<command-args>001</command-args>"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "id": "t1", "input": {
                    "command": "cd /work/Foo && timeout 900 python3 \"/x/tools/run_loop.py\" "
                               "run /work/FooSpecs/slices/001_one --detach"}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
            {"type": "assistant", "timestamp": "2026-10-01T09:00:05Z", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "id": "t2", "input": {
                    "command": "cd /work/FooSpecs && git commit -m \"Triage:  file\n"
                               "slice 001\" -- slices"}}]}},
        ]
        path.write_text("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines))
        got = labeller_facts.read_facts(path)
        assert got["commits"] == [["2026-10-01T09:00:05Z",
                                   '-m "Triage: file slice 001" -- slices']]
        assert got["cwd"] == "/work/Foo" and got["entrypoint"] == "cli"
        assert got["first_cmd"] == ["dev:run-slice", "001"]
        assert [x[:2] for x in got["loops"]] == [["run_loop", "run"]]
        assert "001_one" in got["loops"][0][2]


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
