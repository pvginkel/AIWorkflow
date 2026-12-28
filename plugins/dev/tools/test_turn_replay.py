"""Tests for turn_replay — a transcript read into its turns, their usage, calls and results.

Each writes a stream-json transcript into a temp dir. No agent is spawned.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_turn_replay.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import turn_replay  # noqa: E402
from testkit_turns import (  # noqa: E402
    OPUS,
    _assistant,
    _replay,
    _result,
    _session_records,
    _str_user,
    _text_user,
    _use,
)


def test_repeated_message_ids_are_one_turn_with_all_its_calls():
    """The stream logs an assistant message once per block; usage is counted
    once and the tool calls accumulate onto the same turn."""
    rep = _replay([
        _assistant("m1", [_use("Bash", "t1", command="cat a.py")],
                   input_tokens=10, cache_read_input_tokens=1_000),
        _assistant("m1", [_use("Bash", "t2", command="cat b.py")],
                   input_tokens=10, cache_read_input_tokens=1_000),
        _result("t1", "line\n"),
        _result("t2", "other\n"),
    ])
    (turn,) = rep["turns"]
    assert [c["cmd"] for c in turn["tools"]] == ["cat a.py", "cat b.py"]
    assert turn["ctx"] == 1_010          # input + cache_read + cache_write
    assert turn["result_chars"] == len("line\n") + len("other\n")


def test_results_attach_to_their_call_and_reveal_their_paths():
    rep = _replay([
        _assistant("m1", [_use("Grep", "t1", pattern="def run", path="tools")],
                   input_tokens=5),
        _result("t1", "tools/run_loop.py:120:def run()\n"),
    ])
    (turn,) = rep["turns"]
    assert turn["tools"][0]["is_error"] is False
    assert "tools/run_loop.py" in {str(p) for p in turn["res_paths"]}


def test_a_turns_results_give_it_so_many_paths_and_no_more():
    """The cap is the turn's: a long listing fills it, and what comes after it
    in the listing or in the turn's next result is not kept."""
    cap = turn_replay.RESULT_PATH_CAP
    listed = [f"src/f{i}.py" for i in range(cap + 5)]
    rep = _replay([
        _assistant("m1", [_use("Bash", "t1", command="git ls-files"),
                          _use("Bash", "t2", command="ls")], input_tokens=5),
        _result("t1", "\n".join(listed)),
        _result("t2", "late.py\n"),
    ])
    (turn,) = rep["turns"]
    assert turn["res_paths"] == set(listed[:cap])


def test_an_error_result_is_flagged_on_the_call():
    rep = _replay([
        _assistant("m1", [_use("Bash", "t1", command="close_out.py report.md list")]),
        _result("t1", "usage: close_out.py [-h] ...", is_error=True),
    ])
    assert rep["turns"][0]["tools"][0]["is_error"] is True


def test_injected_text_is_not_an_operator_prompt():
    rep = _replay([
        _assistant("m1", [], output_tokens=5),
        _text_user("<system-reminder>plan.md changed</system-reminder>"),
        _text_user("carry on"),
    ])
    assert rep["user_prompts"] == 1
    assert rep["injected_chars"] > 0


def test_a_message_without_usage_is_not_a_turn():
    rep = _replay([{"type": "assistant", "timestamp": "2026-08-23T10:00:00Z",
                    "message": {"id": "m1", "model": OPUS, "content": []}}])
    assert rep["turns"] == []


def test_a_record_ends_at_a_newline_only():
    """A U+2028/U+2029 inside a JSON string, or a lone carriage return between
    its tokens, does not cut the record: the turn on that line is replayed."""
    first = _assistant("m1", [{"type": "text", "text": "one two three"}],
                       output_tokens=5)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "session.jsonl"
        path.write_text(json.dumps(first, ensure_ascii=False).replace(", ", ",\r", 1)
                        + "\n" + json.dumps(_assistant("m2", output_tokens=7)) + "\n",
                        newline="")
        rep = turn_replay.replay(path)
    assert [t["out"] for t in rep["turns"]] == [5, 7]
    assert rep["turns"][0]["text_chars"] == len("one two three")


def test_a_streamed_message_counts_the_output_of_its_last_record():
    """A sub-agent transcript logs one message in several records whose
    output_tokens grow; the turn keeps the first record's input and cache
    tokens, the most output any record reports, and the last stop reason."""
    rep = _replay([
        _assistant("m1", [{"type": "text", "text": "a"}], input_tokens=10,
                   cache_read_input_tokens=1_000, output_tokens=21),
        {**_assistant("m1", [_use("Bash", "t1", command="cat a.py")], input_tokens=10,
                      cache_read_input_tokens=1_000, output_tokens=384,
                      output_tokens_details={"thinking_tokens": 200})},
        _result("t1", "x"),
    ])
    (turn,) = rep["turns"]
    assert turn["out"] == 384 and turn["think"] == 200
    assert turn["input"] == 10 and turn["cr"] == 1_000


def test_the_last_stop_reason_given_is_the_turns():
    first = _assistant("m1", [{"type": "text", "text": "a"}], output_tokens=5)
    last = _assistant("m1", [_use("Bash", "t1", command="ls")], output_tokens=9)
    last["message"]["stop_reason"] = "tool_use"
    (turn,) = _replay([first, last])["turns"]
    assert turn["stop"] == "tool_use"


def test_a_synthetic_message_is_no_turn():
    rep = _replay([
        _assistant("m1", [], cache_read_input_tokens=30_000),
        _assistant("m2", [], model="<synthetic>"),
        _assistant("m3", [], cache_read_input_tokens=30_000),
    ])
    assert [t["i"] for t in rep["turns"]] == [1, 2]


def test_only_the_operators_texts_are_prompts():
    """A task notification, a meta record, a local command and its output,
    an interruption and a compact summary are Claude Code's bookkeeping; a
    skill the operator invoked is one prompt."""
    rep = _replay([
        _assistant("m1", [], output_tokens=5),
        _str_user("<task-notification><task-id>b1</task-id></task-notification>"),
        _text_user("<task-notification>done</task-notification>"),
        _str_user("Base directory for this skill: …", isMeta=True),
        _str_user("<command-name>/clear</command-name>\n<command-message>clear"
                  "</command-message>\n<command-args></command-args>"),
        _str_user("<local-command-caveat>Caveat: …</local-command-caveat>", isMeta=True),
        _str_user("<local-command-stdout>Disconnected</local-command-stdout>"),
        _text_user("[Request interrupted by user]"),
        _str_user("This session is being continued …", isCompactSummary=True),
        _str_user("<command-message>run-slice</command-message>\n"
                  "<command-name>/run-slice</command-name>\n<command-args>047</command-args>"),
        _str_user("carry on"),
    ])
    assert rep["user_prompts"] == 2


def test_a_call_run_in_the_background_and_a_done_record_are_kept_on_the_call():
    (turn,) = _replay([
        _assistant("m1", [_use("Bash", "t1", command="kc project test",
                               run_in_background=True),
                          _use("Edit", "t2", file_path="/s/plan.md",
                               new_string="**Done (P3).** the gate landed")]),
    ])["turns"]
    assert [r["background"] for r in turn["tools"]] == [True, False]
    assert [r["done"] for r in turn["tools"]] == [False, True]


def test_replay_is_its_reader_fed_a_record_at_a_time():
    records = _session_records() + [_text_user("go on"), 7, "x"]
    r = turn_replay.Replay()
    for rec in records:
        r.feed(json.loads(json.dumps(rec)))
    assert r.result() == _replay(_session_records() + [_text_user("go on")])


def test_a_turns_cache_writes_keep_their_one_hour_part():
    """The replay keeps a turn's cache writes whole and their 1-hour part."""
    rep = _replay([_assistant(
        "m1", model="claude-opus-5-5", cache_creation_input_tokens=1_000_000,
        cache_creation={"ephemeral_5m_input_tokens": 400_000,
                        "ephemeral_1h_input_tokens": 600_000})])
    (t,) = rep["turns"]
    assert t["cw"] == 1_000_000 and t["cw1h"] == 600_000
    (t,) = _replay([_assistant("m1", cache_creation_input_tokens=5_000)])["turns"]
    assert t["cw"] == 5_000 and t["cw1h"] == 0


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
