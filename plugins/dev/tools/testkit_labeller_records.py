"""What the suites over the labeller's run records build beside `testkit_labeller.py`: a data folder
with one slice's records in it, a run's record whose steps after the phases are today's, and the
tie and the stamp of one conversation. Stdlib only.
"""

import contextlib
import copy
import tempfile
from pathlib import Path

import labeller_records
from testkit_labeller import (
    GROUPS,
    PLAN_HISTORY,
    RUN_HISTORY,
    SLICE_JSON,
    SPEC,
    build,
    plan_state,
    row,
    run_state,
    ts,
    write,
)

# RUN_HISTORY of a run whose steps after the phases are today's: P3 to P5 are red phases, of full
# test run 2 (run 1 timed out and left no row), of Delivery's gate and of a build, P6 another
# that merged with P5; the last four rows are the fixes pass's.
TAIL_HISTORY = [
    row(1, "code-writer", 1, "done", "1", "cw-1", kind="first"),
    row(2, "gate", 1, "green", "1"),
    row(4, "sweep", 2, "red"),
    row(5, "test-fixer", 1, "issues", None, "tf-1"),
    row(6, "code-writer", 1, "done", "3", "cw-3", kind="red-fix"),
    row(7, "gate", 1, "green", "3"),
    row(8, "sweep", 3, "green"),
    row(9, "code-reviewer", 1, "signoff", None, "cr-1", findings=[]),
    row(10, "wrap-up", 1, "done", None, "wu-1", kind="first"),
    row(11, "doc-writer", 1, "done", None, "dw-1"),
    row(12, "delivery-gate", 1, "red"),
    row(13, "delivery-gate", 2, "green"),
    row(14, "test-fixer", 2, "issues", None, "tf-2"),
    row(15, "code-writer", 1, "done", "4", "cw-4", kind="red-fix"),
    row(16, "gate", 1, "green", "4"),
    row(17, "code-reviewer", 2, "signoff", None, "cr-2", findings=[]),
    row(18, "doc-writer", 2, "done", None, "dw-2"),
    row(19, "delivery-gate", 3, "green"),
    row(20, "test-fixer", 3, "issues", None, "tf-3"),
    row(21, "code-writer", 1, "done", "5", "cw-5", kind="red-fix"),
    row(22, "gate", 1, "green", "5"),
    row(23, "code-writer", 1, "done", "6", "cw-6", kind="first"),
    row(24, "gate", 1, "green", "6"),
    row(25, "code-reviewer", 3, "signoff", None, "cr-3", findings=[]),
    row(26, "doc-writer", 3, "question", None, "dw-3"),
    row(27, "doc-writer", 3, "done", None, "dw-4"),
    row(28, "delivery-gate", 4, "green"),
    row(29, "test-agent", 1, "action", None, "ta-1"),
    row(30, "delivery-gate", 5, "green"),
    row(31, "sweep", 4, "red"),
    row(32, "test-fixer", 4, "clean", None, "tf-4"),
    row(33, "sweep", 5, "green"),
    row(34, "delivery-gate", 6, "green"),
    row(35, "test-agent", 2, "blocked", None, "ta-2"),
    row(36, "delivery-gate", 7, "green"),
    row(37, "test-agent", 3, "clean", None, "ta-3"),
    row(50, "wrap-up", 2, "done", None, "wu-2", kind="fixes"),
    row(51, "delivery-gate", 8, "red"),
    row(52, "test-fixer", 5, "clean", None, "tf-5"),
    row(53, "delivery-gate", 9, "green"),
]


def tail_state(history=None, **kw) -> dict:
    red = {"rows": [], "appended": True}
    fixer = {"role": "test-fixer", "repo": "/work/Foo", "component": "backend"}
    out = run_state(
        copy.deepcopy(TAIL_HISTORY if history is None else history), tail=2,
        known_phases=list("123456"), appended_phases=list("3456"),
        phases={p: {"status": "merged", "target": "backend"} for p in "123456"},
        red_phases={"3": {"target": "backend", "sweep": 2, **red},
                    "4": {"target": "backend", "sweep": "Delivery r1's gate", **red},
                    "5": {"target": "backend", "sweep": "Delivery r2's build of Foo at ab12",
                          **red}},
        base_dispatches=[
            {**fixer, "round": 1, "sweep": 2, "as": "issues"},
            {**fixer, "round": 2, "sweep": "Delivery r1's gate", "delivery": "r1 gate"},
            {**fixer, "round": 3, "sweep": "Delivery r2's build of Foo at ab12",
             "delivery": "r2 build"},
            {"role": "test-agent", "round": 1}, {**fixer, "round": 4, "sweep": 4},
            {"role": "test-agent", "round": 2}, {"role": "test-agent", "round": 3},
            {**fixer, "round": 5, "sweep": "the fixes pass's gate, round 4",
             "delivery": "r4 gate"}],
        doc_phase={"run": 3, "stage": "done", "phases": ["6", "5"], "rounds": 0, "commits": [],
                   "earlier": [
                       {"run": 1, "phases": ["1", "2", "3"], "rounds": 0, "commits": []},
                       {"run": 2, "phases": ["4"], "rounds": 0, "commits": []}]},
        fixes={"started_at": ts(49)})
    out.update(kw)
    return out


@contextlib.contextmanager
def data_folder(full=True):
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        data.mkdir()
        if full:
            build(data, run=run_state(copy.deepcopy(RUN_HISTORY)),
                  plan=plan_state(copy.deepcopy(PLAN_HISTORY)), facts=SLICE_JSON)
            write(data / "groups" / f"{SPEC}.toml", GROUPS)
        yield data


def load(data: Path, blob=None):
    return labeller_records.Records.load(data, blob)


def conv(sid, sessions=(), documents=()) -> dict:
    return {"session_id": sid, "sessions": list(sessions), "documents": list(documents),
            "transcripts": []}


MAIN = {"agent_id": None}


def ctx(c, t, pilot=frozenset()):
    return {"conversation": c, "transcript": t, "pilot": pilot}


def stamp_of(records, sid, transcript=MAIN, sessions=()):
    c = conv(sid, sessions)
    tie = records.tie(c, transcript)
    return records.stamp(tie, ctx(c, transcript))
