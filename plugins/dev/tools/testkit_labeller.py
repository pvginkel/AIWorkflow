"""What the labeller's suites build: a transcript as Claude Code writes one, a
data folder of run records, and the list of the labeller's own files. Stdlib
only.
"""

import ast
import json
from pathlib import Path

import turn_replay


def code_closure(tools_dir) -> list[str]:
    """The file names of the labeller's code: `labeller.py` and every module of `tools_dir`
    it imports, at any depth and wherever in a module the import stands; no test file."""
    tools_dir = Path(tools_dir)
    seen: set[str] = set()
    todo = ["labeller.py"]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        tree = ast.parse((tools_dir / name).read_text(), filename=name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module]
            else:
                continue
            for module in modules:
                file = module.split(".")[0] + ".py"
                if not file.startswith("test_") and (tools_dir / file).is_file():
                    todo.append(file)
    return sorted(seen)


OPUS = "claude-opus-5"


def bash(cmd, res="", err=False, bg=False):
    return ("Bash", {"command": cmd, **({"run_in_background": True} if bg else {})}, res, err)


def read(path, res="text"):
    return ("Read", {"file_path": path}, res, False)


def tool(name, inp, res="", err=False):
    return (name, inp, res, err)


class Script:
    """An invented transcript, written as Claude Code writes one."""

    def __init__(self, agent=False):
        self.lines: list[dict] = []
        self.agent = agent
        self.launch = 1
        self.launch_of: dict[str, int] = {}
        self.starts = {1: "2026-11-15T10:00:00Z"}
        self.n = self.k = self.clock = 0
        self.deferred: list[dict] = []
        self.mids: list[str] = []

    def ts(self):
        self.clock += 7
        c = self.clock
        return f"2026-11-15T{10 + c // 3600:02d}:{c // 60 % 60:02d}:{c % 60:02d}Z"

    def _line(self, mid, block, model, ts):
        return {"type": "assistant", "timestamp": ts, "cwd": "/work/Repo",
                "message": {"id": mid, "model": model, "content": [block],
                            "usage": {"input_tokens": 1, "output_tokens": 1}}}

    def turn(self, *tools, text=None, synthetic=False, late=False, results=True):
        """One message, a line per block, then its tools' results (`late`: only after the next
        Call's first line). Returns its tool-use ids."""
        self.n += 1
        mid = f"msg_{self.n:04d}"
        self.mids.append(mid)
        ts = self.ts()
        blocks = [{"type": "text", "text": text}] if text else []
        tids = []
        for name, inp, _, _ in tools:
            self.k += 1
            tids.append(f"toolu_{self.k:04d}")
            blocks.append({"type": "tool_use", "id": tids[-1], "name": name, "input": inp})
        for k, b in enumerate(blocks or [{"type": "text", "text": "…"}]):
            self.lines.append(self._line(
                mid, b, turn_replay.SYNTHETIC_MODEL if synthetic else OPUS, ts))
            if k == 0 and self.deferred:
                self.lines += self.deferred
                self.deferred = []
        self.launch_of[mid] = self.launch
        out = [self.result(tid, res, err) for tid, (_, _, res, err) in zip(tids, tools,
                                                                         strict=True)]
        if results:
            (self.deferred if late else self.lines).extend(out)
        return tids

    def result(self, tid, text, err=False):
        return {"type": "user", "timestamp": self.ts(),
                "message": {"content": [{"type": "tool_result", "tool_use_id": tid,
                                         "content": text, "is_error": err}]}}

    def again(self, mid, *tools, results=True):
        """An assistant line of an earlier message, adding a call to it."""
        tids = []
        for name, inp, res, err in tools:
            self.k += 1
            tids.append(f"toolu_{self.k:04d}")
            self.lines.append(self._line(mid, {"type": "tool_use", "id": tids[-1],
                                               "name": name, "input": inp}, OPUS, self.ts()))
            if results:
                self.lines.append(self.result(tids[-1], res, err))
        return tids

    def unbilled(self, mid):
        """An assistant line of a new message with no usage, which `replay` skips."""
        line = self._line(mid, {"type": "text", "text": "…"}, OPUS, self.ts())
        del line["message"]["usage"]
        self.lines.append(line)

    def prompt(self, text):
        self.lines.append({"type": "user", "timestamp": self.ts(),
                           "message": {"content": text}})

    def note(self, task, tool_use, output):
        self.prompt(f"<task-notification>\n<task-id>{task}</task-id>\n"
                    f"<tool-use-id>{tool_use}</tool-use-id>\n<output-file>{output}</output-file>\n"
                    "<status>completed</status>\n</task-notification>")

    def relaunch(self):
        self.launch += 1
        self.starts[self.launch] = self.ts()

    def data(self) -> bytes:
        lines = self.lines + self.deferred
        return "".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines).encode()


def bg_started(task):
    return (f"Command running in background with ID: {task}. Output is being written to: "
            f"/tmp/tasks/{task}.output. You will be notified when it completes.")


def s_work():
    """Reads, an edit, a gate, a fumble, its retry, a commit and the hand-back."""
    s = Script()
    s.prompt("Do the phase.")
    s.turn(read("/work/Repo/plan.md"))
    s.turn(bash("cat run_loop.py", "code"), bash("cat x.py", "code"))
    s.turn(tool("Edit", {"file_path": "run_loop.py"}, "ok"))
    s.turn(bash("uv run pytest -q", "3 passed in 0.1s"))
    s.turn(bash("close_out.py rep.md list", "usage: close_out.py [-h] slice_dir"))
    s.turn(bash("close_out.py /s/170 list", "B1"))
    s.turn(bash("git commit -am x", "1 file changed"))
    s.turn(text="Done.")
    return s


def s_waits():
    """A person's prompt, a sub-agent, a background task and its notification."""
    s = Script()
    s.prompt("Start.")
    s.turn(tool("Agent", {"subagent_type": "Explore", "description": "find"}, "found it"))
    s.turn(bash("uv run pytest -q", bg_started("b1"), bg=True))
    s.turn(text="Waiting.")
    s.note("b1", "toolu_0002", "/tmp/tasks/b1.output")
    s.turn(tool("TaskOutput", {"task_id": "b1"}, "4 passed in 1s"))
    s.turn(text="Anything else?")
    s.prompt("Yes, the docs.")
    s.turn(read("/work/Repo/README.md"))
    return s


def s_subagent():
    s = Script(agent=True)
    s.prompt("Find the callers of run().")
    s.turn(tool("Grep", {"pattern": "run(", "path": "."}, "a.py:3:run()"))
    s.turn(read("/work/Repo/a.py"))
    s.turn(text="They are in a.py.")
    return s


SPEC = "FooSpecs"
GROUPS = """# hand-edited
spec_repo = "FooSpecs"
repo = "Foo"
environment = "someone-foo"

[[project]]
name = "First"
summary = "the first group"
slices = ["002_two", "001_one"]
"""


def ts(minute: int, second: int = 0) -> str:
    return f"2026-11-01T10:{minute:02d}:{second:02d}+01:00"


def row(minute, role, rnd=1, outcome="done", phase=None, session=None, **kw) -> dict:
    out = {"ts": ts(minute), "phase": phase, "role": role, "round": rnd, "outcome": outcome,
           "summary": "invented", "session": session,
           "transcript": f"/home/x/.claude/projects/-work-Foo/{session}.jsonl" if session
           else None, "duration_s": 60}
    out.update(kw)
    return out


def run_state(history, **kw) -> dict:
    out = {"slice": "001_one", "created_at": ts(0), "updated_at": ts(59),
           "plugin_version": "0.10.80", "orchestrator": {"session": "orch-run", "transcript": "x"},
           "run_phase": "done", "known_phases": ["1", "2"], "appended_phases": [],
           "phases": {"1": {"status": "merged", "target": "backend",
                            "landed": {"root": "/work/Foo", "base": "a", "head": "b"}},
                      "2": {"status": "merged", "target": "backend"}},
           "progress": [{"code": "P1.code", "label": "P1 · The first thing", "state": "done"}],
           "in_flight": None, "exit": {"code": 0, "ts": ts(58)}, "history": history}
    out.update(kw)
    return out


def plan_state(history, **kw) -> dict:
    out = {"slice": "001_one", "created_at": "2026-11-01T09:00:00+01:00", "phase": "done",
           "orchestrator": {"session": "orch-plan", "transcript": "x"},
           "exit": {"code": 0, "ts": "2026-11-01T09:40:00+01:00"}, "history": history}
    out.update(kw)
    return out


PLAN_HISTORY = [
    {"ts": "2026-11-01T09:10:00+01:00", "role": "plan-writer", "round": 1, "outcome": "done",
     "session": "pw-1", "duration_s": 300},
    {"ts": "2026-11-01T09:20:00+01:00", "role": "plan-reviewer", "round": 1,
     "outcome": "issues", "session": "pr-1", "duration_s": 300},
    {"ts": "2026-11-01T09:30:00+01:00", "role": "plan-writer", "round": 2, "outcome": "done",
     "session": "pw-2", "duration_s": 300, "kind": "review-fix"},
    {"ts": "2026-11-01T09:35:00+01:00", "role": "plan-reviewer", "round": 2, "outcome": "go",
     "session": "pr-2", "duration_s": 120},
]

RUN_HISTORY = [
    row(5, "code-writer", 1, "done", "1", "cw-1", kind="first"),
    row(6, "gate", 1, "red", "1"),
    row(8, "test-fixer", 1, "clean", "1", "tf-1"),
    row(10, "code-writer", 2, "done", "1", "cw-2", kind="gate-fix"),
    row(11, "gate", 2, "green", "1"),
    row(13, "code-reviewer", 1, "issues", "1", "cr-1",
        findings=[{"id": "F1"}, {"id": "F2"}]),
    row(15, "code-writer", 3, "done", "1", "cw-3", kind="review-fix"),
    row(16, "gate", 3, "green", "1"),
    row(18, "code-reviewer", 2, "signoff", "1", "cr-2", findings=[]),
    row(20, "code-writer", 1, "question", "2", "cw-4", kind="first"),
    row(22, "code-writer", 1, "done", "2", "cw-5", kind="first"),
    row(23, "gate", 1, "green", "2"),
    row(25, "code-reviewer", 1, "signoff", "2", "cr-3"),
    row(27, "sweep", 1, "red", None),
    row(29, "test-fixer", 1, "clean", None, "tf-2"),
    row(31, "sweep", 2, "green", None),
    row(33, "consult", 1, "complete", None, "co-1", site="completion"),
    row(36, "test-agent", 1, "clean", None, "ta-1"),
    row(40, "doc-writer", 1, "done", None, "dw-1"),
    row(45, "wrap-up", 1, "done", None, "wu-1", kind="first"),
    row(46, "doc-gate", 1, "green", None),
]

SLICE_JSON = {"slice": "001_one", "card": "FOO-7", "title": "001 — The one",
              "plan": {"phases": 2, "acceptance_criteria": 5},
              "close_out": {"entries": 4, "fixed": 1, "carded": 1, "closed": 2},
              "code_review_findings": {"2": {"1": [{"id": "F1"}, {"id": "F2"}, {"id": "F3"}]}},
              "updated_at": ts(0), "plugin_version": "0.10.80"}


def write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc))


def slice_dir(data: Path, slug: str = "001_one", spec: str = SPEC) -> Path:
    return data / "runs" / spec / slug


def build(data: Path, slug="001_one", run=None, plan=None, facts=None, spec=SPEC) -> Path:
    d = slice_dir(data, slug, spec)
    if run is not None:
        write(d / "state.json", run)
    if plan is not None:
        write(d / "plan_state.json", plan)
    if facts is not None:
        write(d / "slice.json", facts)
    return d


K = f"{SPEC}/001_one"
