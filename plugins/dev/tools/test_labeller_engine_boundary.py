"""Tests for labeller_engine — the boundary: what holds it back, the background CI waits still
open there, and the checkpoint an appended request goes on from.

Every transcript is invented, written by `Script` the way Claude Code writes one.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_engine_boundary.py` or via pytest.
"""

import copy
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_labeller import Script, bash, bg_started, read, s_work, tool  # noqa: E402
from testkit_labeller_engine import (  # noqa: E402
    SUMMARY,
    E,
    Records,
    Tie,
    _call_starts,
    _check_parts,
    _col,
    _in_parts,
    _item,
    _label,
    _norm,
    _whole,
    s_ci,
)

# -- background CI waits --------------------------------------------------------

def test_background_ci_waits_are_matched_left_unread_or_cut_off():
    ans = _whole(s_ci())
    waits = {(w["tool_use_id"], w["job"], w["number"]) for w in ans["labels"]["ci_waits"]}
    assert waits == {("toolu_0001", "App/Build", 7), ("toolu_0001", "App/Build-deploy", 3),
                     ("toolu_0004", "App/Build", 8), ("toolu_0004", "App/Build-deploy", 4),
                     ("toolu_0006", "Lib/Build", 2), ("toolu_0006", "Lib/Build-deploy", 1),
                     ("toolu_0033", "App/Build", 10), ("toolu_0033", "App/Build-deploy", 6)}
    # past its 20 Calls (toolu_0008) and across a Launch (toolu_0031): no CI Build
    builds = {(b["job"], b["number"]): b for b in ans["ci_builds"]}
    assert ("App/Build", 9) not in builds and ("Lib/Build", 3) not in builds
    assert builds[("App/Build", 7)]["commit"] == "c0ffee1"
    # the wait returned at its notification
    note = next(x for x in s_ci().lines if "<task-id>ta</task-id>" in json.dumps(x))
    assert builds[("App/Build", 7)]["deployed_at"] == note["timestamp"]


def _bound(k):
    """A background wait whose summary is read in the result of the k-th Call after its
    notification."""
    s = Script()
    s.prompt("Ship.")
    (t,) = s.turn(bash("track_build.py App/Build", bg_started("t1"), bg=True))
    s.note("t1", t, "/tmp/tasks/t1.output")
    for j in range(k - 1):
        s.turn(bash(f"git log -{j + 1}", "log"))
    s.turn(bash("cat /tmp/tasks/t1.output", SUMMARY.format(job="App/Build", n=1, m=1)))
    s.turn(text="Done.")
    return s


def test_a_background_wait_is_read_within_20_calls_of_its_notification():
    assert len(_whole(_bound(20))["labels"]["ci_waits"]) == 2
    assert _whole(_bound(21))["labels"]["ci_waits"] == []
    _check_parts(_bound(21), randoms=1)


def test_a_wait_matched_after_a_later_wait_on_its_job_opened_holds_the_boundary():
    """The summary is the first wait's, by its task; had the part begun at the second wait,
    the summary would have gone to it by its job."""
    s = Script()
    s.prompt("Ship.")
    s.turn(bash("track_build.py App/Build", bg_started("t1"), bg=True))
    s.turn(bash("track_build.py App/Build", bg_started("t2"), bg=True))
    s.turn(tool("TaskOutput", {"task_id": "t1"}, SUMMARY.format(job="App/Build", n=1, m=1)))
    ans = _whole(s)
    assert {w["tool_use_id"] for w in ans["labels"]["ci_waits"]} == {"toolu_0001"}
    assert ans["boundary"]["call"] == "msg_0001"
    s.turn(tool("TaskOutput", {"task_id": "t2"}, SUMMARY.format(job="App/Build", n=2, m=2)))
    _check_parts(s)


def test_a_background_task_ends_with_its_launch():
    s = Script()
    s.prompt("Go.")
    s.turn(bash("make all > /tmp/build.log", bg_started("b9"), bg=True))
    s.turn(text="Waiting.")
    s.relaunch()
    s.prompt("Resumed.")
    s.turn(bash("tail -3 /tmp/build.log", "..."))
    s.turn(text="Done.")
    assert _whole(s)["labels"]["tool_calls"] == []
    _check_parts(s)


def test_an_open_ci_wait_holds_the_boundary_at_its_call():
    s = Script()
    s.prompt("Ship.")
    (t,) = s.turn(bash("track_build.py App/Build", bg_started("t1"), bg=True))
    s.turn(bash("git status", "clean"))
    s.turn(bash("git log", "log"))
    assert _whole(s)["boundary"]["call"] == "msg_0001"
    s.note("t1", t, "/tmp/tasks/t1.output")
    s.turn(bash("cat /tmp/tasks/t1.output", SUMMARY.format(job="App/Build", n=1, m=1)))
    s.turn(text="Shipped.")
    assert _whole(s)["boundary"]["call"] == "msg_0005"
    _check_parts(s)


# -- the boundary and the checkpoint ------------------------------------------

def test_the_boundary_is_the_last_call_and_its_first_line():
    s = s_work()
    ans = _whole(s)
    data = s.data()
    assert ans["boundary"] == {"call": "msg_0008", "byte": _call_starts(data)[-1]}
    ck = E.decode_checkpoint(ans["checkpoint"], E._version())
    assert ck["turns"] == 7 and ck["segment"] == [5, "records"]
    assert ans["checkpoint"].startswith(f"1:{E._version()}:")


def test_a_late_line_holds_the_boundary_back_to_the_call_it_touched():
    s = Script()
    s.prompt("Go.")
    s.turn(bash("uv run pytest -q", "2 passed in 1s"), late=True)
    s.turn(text="Waiting.")
    full = s.data()
    with tempfile.TemporaryDirectory() as d:
        ans, _ = _label(Path(d) / "t.jsonl", full, s)
    assert ans["boundary"]["call"] == "msg_0001"


def test_an_earlier_message_that_gains_a_call_holds_the_boundary_back_to_it():
    """A call added to an earlier message after a later one began, whose result comes in a
    later part: the earlier Call was not settled, and the part goes on from it."""
    s = Script()
    s.prompt("Go.")
    s.turn(read("/work/Repo/a.py"))
    s.turn(read("/work/Repo/b.py"))
    (t,) = s.again("msg_0001", bash("make x", ""), results=False)
    cut = len(s.data())
    s.lines.append(s.result(t, "Exit code 2\nmake: *** No rule to make target 'x'.", True))
    s.turn(text="Done.")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.jsonl"
        first, _ = _label(path, s.data()[:cut], s)
        assert first["boundary"]["call"] == "msg_0001"
        got, whys = _in_parts(path, s.data(), s, [cut])
    assert not whys
    assert _norm(got) == _norm(_whole(s)["labels"])
    assert _col(_whole(s))[0] == "fumble"


def test_a_call_whose_first_line_is_unbilled_goes_on_from_that_line():
    """Its turn opens at a later line; what comes between touches the turn before it (the
    notification marks it), and the parts still agree with the whole."""
    s = Script()
    s.prompt("Go.")
    s.turn(bash("make x", "Command running in background with ID: b1.", bg=True))
    s.turn(text="Waiting.")
    s.unbilled("msg_0003")
    cut = len(s.data())
    s.note("b1", "toolu_0001", "/tmp/tasks/b1.output")
    s.n = 2
    s.turn(read("/work/Repo/a.py"))
    s.turn(text="Done.")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.jsonl"
        first, _ = _label(path, s.data()[:cut], s)
        assert first["boundary"]["call"] == "msg_0002"
        got, whys = _in_parts(path, s.data(), s, [cut])
        # the whole file but its last Call: the unbilled line opened no turn of its own
        mid, _ = _label(path, s.data()[:_call_starts(s.data())[-1]], s)
        assert mid["boundary"]["call"] == "msg_0003"
    assert not whys
    assert _norm(got) == _norm(_whole(s)["labels"])
    assert _col(_whole(s))[:3] == ["other", "wait", "orient-read"]
    _check_parts(s)


def test_a_transcript_with_no_counted_call_has_no_boundary():
    s = Script()
    s.prompt("Hello.")
    s.turn(text="API Error", synthetic=True)
    ans = _whole(s)
    assert ans["boundary"] is None and ans["checkpoint"] is None
    assert ans["labels"]["segments"] == [{"position": 1, "kind": "work"}]
    assert _whole(Script())["labels"]["calls"] == []


def _appended(script, mutate, cut=None):
    """Label the file up to `cut` whole, then ask from its boundary with the request
    changed by `mutate`."""
    full = script.data()
    cut = cut or _call_starts(full)[-2]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.jsonl"
        first, _ = _label(path, full[:cut], script)
        path.write_bytes(full)
        item = _item(path, full, script, mode="appended", prev=first)
        mutate(item)
        return E.label_one(item, Tie(), Records())


def test_an_appended_request_that_cannot_go_on_is_answered_whole():
    s = s_work()

    def whole(why):
        return {"session_id": "sess-1", "agent_id": None, "answer": "whole", "why": why}
    assert _appended(s, lambda it: it.update(
        checkpoint="1:0.0.0:" + it["checkpoint"].split(":", 2)[2])) == whole("checkpoint")
    assert _appended(s, lambda it: it.update(checkpoint="garbage")) == whole("checkpoint")
    assert _appended(s, lambda it: it.update(session_id="sess-2"))["why"] == "checkpoint"
    assert _appended(s, lambda it: it.update(stamp="1:other")) == whole("stamp")

    def moved(it):
        ck = E.decode_checkpoint(it["checkpoint"], E._version())
        ck["boundary"]["byte"] += 1
        it["from"] = ck["boundary"]
        it["checkpoint"] = E.encode_checkpoint(ck, E._version())
    assert _appended(s, moved) == whole("boundary")
    assert _appended(s, lambda it: it.update(calls=it["calls"][1:])) == whole("calls")
    assert _appended(s, lambda it: it["calls"].append(
        {"id": "msg_9999", "position": 99, "launch": 1})) == whole("calls")


def _bumped(version):
    """(patch, minor, major) of `version`, each the next of its kind."""
    x, y, z = (int(n) for n in version.split("."))
    return f"{x}.{y}.{z + 1}", f"{x}.{y + 1}.0", f"{x + 1}.0.0"


def test_a_minor_or_a_patch_goes_on_from_the_checkpoint_and_a_major_labels_whole():
    s = s_work()
    full = s.data()
    cut = _call_starts(full)[-2]
    lv = E.labeller_version
    written = lv.VERSION
    patch, minor, major = _bumped(written)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.jsonl"
        first, _ = _label(path, full[:cut], s)
        assert first["checkpoint"].startswith(f"1:{written}:")
        path.write_bytes(full)
        item = _item(path, full, s, mode="appended", prev=first)
        payload = first["checkpoint"].split(":", 2)[2]
        try:
            for now in (written, patch, minor, major):
                lv.VERSION = now
                ans = E.label_one(copy.deepcopy(item), Tie(), Records())
                if now == major:
                    assert ans == {"session_id": "sess-1", "agent_id": None,
                                   "answer": "whole", "why": "checkpoint"}
                else:
                    assert ans["answer"] == "labels", now
                    assert ans["checkpoint"].startswith(f"1:{now}:")
            lv.VERSION = written
            era = dict(copy.deepcopy(item), checkpoint="1:0.10.99:" + payload)
            assert E.label_one(era, Tie(), Records())["why"] == "checkpoint"
        finally:
            lv.VERSION = written


def test_a_result_owed_at_the_boundary_is_behind():
    s = Script()
    s.prompt("Go.")
    s.turn(bash("uv run pytest -q", "2 passed in 1s"), results=False)
    s.turn(read("/work/Repo/a.py"))
    s.turn(text="Next.")
    cut = len(s.data())
    s.lines.append(s.result("toolu_0001", "2 passed in 1s"))
    s.turn(text="Done.")
    assert _appended(s, lambda it: None, cut=cut)["why"] == "behind"
    _check_parts(s, allowed=("behind",))


def test_a_checkpoint_past_its_cap_is_not_handed_back():
    big = dict.fromkeys(E.CK_KEYS)
    big["owed"] = [f"toolu_{random.getrandbits(64):016x}" for _ in range(30_000)]
    assert E.encode_checkpoint(big, "0.1.0") is None


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
