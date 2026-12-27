"""Tests for labeller_ties — which Work Unit each Launch of a transcript carried out, by the tie
that the run records give it.

Every data folder is a temp dir built from small invented records. Nothing reads or writes the
real home.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_ties.py` or via pytest.
"""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_labeller import RUN_HISTORY, K, build, run_state, ts  # noqa: E402
from testkit_labeller_records import MAIN, conv, data_folder, load  # noqa: E402


def test_a_dispatch_is_tied_by_its_rows_window():
    with data_folder() as data:
        history = copy.deepcopy(RUN_HISTORY)
        history[0]["session"] = history[9]["session"] = "same"   # two rounds, one session
        build(data, run=run_state(history))
        records, _ = load(data)
        tie = records.tie(conv("same"), MAIN)
        assert tie.rule == "dispatch" and tie.role == "code-writer" and not tie.is_anchor
        assert set(tie.units) == {f"{K}|run|P1|code-writer|1", f"{K}|run|P2|code-writer|1"}
        assert tie.unit_for("2026-11-01T09:04:30Z") == f"{K}|run|P1|code-writer|1"
        assert tie.unit_for("2026-11-01T09:12:00Z") == f"{K}|run|P2|code-writer|1"
        assert tie.unit_for("2026-11-01T08:00:00Z") == f"{K}|run|P1|code-writer|1"
        assert tie.unit_for("2026-11-01T12:00:00Z") is None


def test_a_running_round_ties_the_launch_after_every_row():
    with data_folder() as data:
        inflight = {"phase": "2", "role": "code-writer", "round": 1, "session": "cw-4",
                    "started_at": ts(21)}
        build(data, run=run_state(copy.deepcopy(RUN_HISTORY[:10]), in_flight=inflight,
                                  run_phase="phases", exit=None))
        records, _ = load(data)
        tie = records.tie(conv("cw-4"), MAIN)
        assert tie.unit_for("2026-11-01T09:19:30Z") == f"{K}|run|P2|code-writer|1"
        assert tie.unit_for("2026-11-01T09:21:10Z") == f"{K}|run|P2|code-writer|1.2"


def test_a_stage_session_is_its_stage_and_its_anchor():
    with data_folder() as data:
        records, _ = load(data)
        tie = records.tie(conv("orch-run"), MAIN)
        assert (tie.rule, tie.role, tie.anchors) == ("stage", "orchestrator:run", (f"{K}|run",))
        assert tie.unit_for("2026-11-01T09:30:00Z") == f"{K}|run"
        assert records.tie(conv("orch-plan"), MAIN).role == "orchestrator:plan"


def test_a_clarification_launch_is_the_slices():
    with data_folder() as data:
        records, _ = load(data)
        sessions = [{"id": "s1", "kind": "work", "created_at": "2026-11-01T09:00:00Z",
                     "brief": "/dev:run-slice 001_one", "repo": "Foo", "clarification": False},
                    {"id": "s2", "kind": "work", "created_at": "2026-11-01T09:30:00Z",
                     "brief": "clarify", "repo": "Foo", "clarification": True},
                    {"id": "s3", "kind": "work", "created_at": "2026-11-01T09:40:00Z",
                     "brief": "go on", "repo": "Foo", "clarification": False}]
        tie = records.tie(conv("orch-run", sessions), MAIN)
        assert tie.unit_for("2026-11-01T09:10:00Z") == f"{K}|run"
        assert tie.unit_for("2026-11-01T09:29:57Z") == K          # within the 5 s
        assert tie.unit_for("2026-11-01T09:45:00Z") == f"{K}|run"
        assert K in tie.units


def test_a_hand_run_stage_anchors_on_its_first_rows_session():
    with data_folder() as data:
        build(data, run=run_state(copy.deepcopy(RUN_HISTORY), orchestrator=None))
        records, _ = load(data)
        assert records.tie(conv("cw-1"), MAIN).anchors == (f"{K}|run",)
        assert records.tie(conv("cw-2"), MAIN).anchors == ()


def test_a_pilot_stage_before_its_loop_names_no_unit():
    with data_folder() as data:
        records, _ = load(data)
        sessions = [{"id": "s", "kind": "work", "created_at": "2026-11-01T09:00:00Z",
                     "brief": "/dev:plan-slice 009_nine", "repo": "Foo", "clarification": False}]
        tie = records.tie(conv("new-conv", sessions), MAIN)
        assert tie.units == () and tie.role == "orchestrator:plan"
        assert tie.unit_for("2026-11-01T09:00:00Z") is None


def test_a_sub_agent_carries_no_unit():
    with data_folder() as data:
        records, _ = load(data)
        tie = records.tie(conv("cw-1"), {"agent_id": "a1", "agent_type": "Explore"})
        assert tie.role == "subagent:Explore" and tie.units == () and tie.anchors == ()
        assert tie.slices == (K,) and tie.unit_for("2026-11-01T09:04:30Z") is None


def test_a_chat_or_unknown_session_ties_nothing():
    with data_folder() as data:
        records, _ = load(data)
        chat = [{"id": "c", "kind": "chat", "created_at": "2026-11-01T09:00:00Z",
                 "brief": "hello", "repo": "Foo", "clarification": False}]
        for c in (conv("chat-conv", chat), conv("someone")):
            tie = records.tie(c, MAIN)
            assert tie.units == () and tie.role is None and tie.adopted_group is None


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
