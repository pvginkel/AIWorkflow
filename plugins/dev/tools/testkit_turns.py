"""What the suites over a transcript's turns build: a stream-json transcript in a temp dir,
exactly as Claude Code writes one (each assistant message logged several times, tool results
arriving in the next user message), and a turn as the classifier takes it, `_t(i, *calls)`, because
what a class depends on is the tool calls and their results, not how they were logged. Stdlib only.
"""

import json
import tempfile
from pathlib import Path

import turn_profile
import turn_replay

OPUS = "claude-opus-5"


# -- transcript fixtures ----------------------------------------------------

def _assistant(mid, blocks=(), ts="2026-08-23T10:00:00Z", model=OPUS, **usage):
    u = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0,
         "cache_read_input_tokens": 0}
    u.update(usage)
    return {"type": "assistant", "timestamp": ts,
            "message": {"id": mid, "model": model, "content": list(blocks),
                        "usage": u}}


def _use(name, tid, **inp):
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def _result(tid, text="", is_error=False):
    return {"type": "user", "timestamp": "2026-08-23T10:00:01Z",
            "message": {"content": [{"type": "tool_result", "tool_use_id": tid,
                                     "content": text, "is_error": is_error}]}}


def _text_user(text, **flags):
    return {"type": "user", "timestamp": "2026-08-23T10:00:01Z", **flags,
            "message": {"content": [{"type": "text", "text": text}]}}


def _str_user(text, **flags):
    return {"type": "user", "timestamp": "2026-08-23T10:00:01Z", **flags,
            "message": {"content": text}}


def _replay(records):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "session.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
        return turn_replay.replay(path)


# -- turn fixtures for the classifier ---------------------------------------

def _call(name, key="", cmd="", res="", is_error=False):
    return {"name": name, "key": key or cmd[:160], "id": None, "cmd": cmd,
            "result_chars": len(res), "is_error": is_error, "res_head": res[:600]}


def _t(i, *calls, res_paths=(), **extra):
    return {"i": i, "tools": list(calls), "res_paths": set(res_paths), **extra}


def _classes(*turns, first_edit=None, **flags):
    return [r["cls"] for r in turn_profile.classify_turns(list(turns), first_edit, **flags)]


def _cls(cmd, res="", is_error=False):
    """The class of a one-call turn running `cmd`, followed by a closing
    tool-less turn (so the call's turn is not the session's last)."""
    return _classes(_t(1, _call("Bash", cmd=cmd, res=res, is_error=is_error)), _t(2))[0]


def _session_records():
    """Nine turns: three orientation reads, an edit, a gate, a fumble, its
    retry, a commit and the hand-back."""
    ctx = {"cache_read_input_tokens": 30_000}
    return [
        _assistant("m1", [_use("Bash", "t1", command="cat plan.md")],
                   input_tokens=1_000, output_tokens=100),
        _result("t1", "# plan"),
        _assistant("m2", [_use("Bash", "t2", command="cat run_loop.py")],
                   output_tokens=100, **ctx),
        _result("t2", "code"),
        _assistant("m3", [_use("Bash", "t3", command="cat plan.md")],
                   output_tokens=100, **ctx),
        _result("t3", "# plan"),
        _assistant("m4", [_use("Edit", "t4", file_path="run_loop.py")],
                   output_tokens=100, **ctx),
        _result("t4", "ok"),
        _assistant("m5", [_use("Bash", "t5", command="kc project test")],
                   output_tokens=100, **ctx),
        _result("t5", "OK"),
        _assistant("m6", [_use("Bash", "t6", command="close_out.py rep.md list")],
                   output_tokens=100, **ctx),
        _result("t6", "usage: close_out.py [-h] slice_dir"),
        _assistant("m7", [_use("Bash", "t7", command="close_out.py /s/170 list")],
                   output_tokens=100, **ctx),
        _result("t7", "B1"),
        _assistant("m8", [_use("Bash", "t8", command="git commit -am x")],
                   output_tokens=100, **ctx),
        _result("t8", "1 file changed"),
        _assistant("m9", [], output_tokens=100, **ctx),
    ]
