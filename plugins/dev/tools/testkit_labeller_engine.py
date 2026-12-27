"""What the suites over the labeller's engine share: the engine with Part 2 and Part 3 stood in
for, a labelling as the collector asks for one and as Pilot merges it, and the invented corpus.

Part 2's tie and records and Part 3's rules are stood in for (`Tie`, `Records`, `StubTools`)
with the shapes `labeller_records` and `labeller_tools` give, so the engine's own matter is what
is tested. The engine is loaded by its path, as a copy of these suites alone, so that the
stand-in for Part 3 reaches no other suite. Stdlib only.
"""

import copy
import importlib.util
import json
import random
import re
import tempfile
from pathlib import Path

from testkit_labeller import Script, bash, bg_started, read, s_subagent, s_waits, s_work, tool

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("labeller_engine", _HERE / "labeller_engine.py")
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)


# -- stand-ins for Part 2 and Part 3 ------------------------------------------

class Tie:
    """Part 2's tie, as far as the engine reads it."""

    def __init__(self, rule=None, role=None, units=None, anchors=(), adopted_group=None):
        self.rule, self.role, self.anchors = rule, role, tuple(anchors)
        self.adopted_group, self.named = adopted_group, ()
        self._units = units or {}

    def unit_for(self, started_at):
        return self._units.get(started_at)


class Records:
    def __init__(self, rows=None):
        self.rows = rows or {}

    def unit_rows(self, keys):
        return [self.rows.get(k, {"key": k}) for k in keys]

    def stage_rows(self, stage_key):
        return [{"key": stage_key}, {"key": f"{stage_key}|sweep|1"}]

    def test_runs(self, stage_key):
        return []


SUMMARY_ROW_RE = re.compile(r"^(\S+) #(\d+) (\S+)$", re.M)


class StubTools:
    """Part 3's `tool_labels`, `ci_builds` and `digest_sections` in its shapes, on a few
    invented commands: `pytest` is a test suite, `track_build.py <job>` a CI wait, `git` git;
    a summary is `=== Build tracking summary ===` and `<job> #<n> <RESULT>` rows."""

    ADD_ALL_ONLY_IN_SPEC_REPO = False

    @staticmethod
    def tool_labels(name, inp, result, ctx):
        text = result if isinstance(result, str) else "".join(
            b.get("text", "") for b in result or [] if isinstance(b, dict))
        cmd = str(inp.get("command") or "") if name == "Bash" else ""
        bg = bool(inp.get("run_in_background"))
        out = {"command_class": None, "effect_kind": None, "effect_subject": None, "rules": [],
               "events": [], "test_runs": [], "test_suites": [], "ci_wait": None,
               "ci_builds": [], "ci_summaries": [], "background": None,
               "reads": {"paths": [], "task_ids": []}}
        words = cmd.split()
        if "track_build.py" in cmd:
            job = words[words.index("track_build.py") + 1]
            out["command_class"] = "ci_wait"
            out["ci_wait"] = {"job": job, "named": [{"job": job, "commit": "c0ffee1"}],
                              "background": bg}
        elif "pytest" in cmd:
            out["command_class"] = "test_suite"
            m = re.search(r"(\d+) passed", text)
            if m and not bg:
                out["test_runs"] = [{"suite": "Repo/pytest", "passed": "failed" not in text,
                                     "tests": int(m.group(1)), "retries_allowed": 0,
                                     "started_at": ctx["requested_at"],
                                     "ended_at": ctx["result_at"], "failures": []}]
                out["test_suites"] = [{"code": "Repo/pytest", "name": "Repo pytest"}]
            if ctx["is_error"] or "failed" in text:
                out["events"] = [{"kind": "gate_red", "at": ctx["result_at"], "detail": "pytest"}]
        elif cmd.startswith("git "):
            out["command_class"] = "git"
        if words[:1] == ["tail"] and any(w in ctx["background_writes"] for w in words):
            out["rules"] = ["no_tail_on_background_log"]
        if name.endswith("__create_issue") and not ctx["is_error"]:
            out["effect_kind"], out["effect_subject"] = "card_created", text.strip()
        if bg:
            tid = re.search(r"with ID: (\w+)", text)
            f = re.search(r"written to: (\S+?)\.(?=\s|$)", text)
            writes = [f.group(1)] if f else []
            writes += re.findall(r">\s*(\S+)", cmd)
            out["background"] = {"task_id": tid.group(1) if tid else None,
                                 "output_file": f.group(1) if f else None, "writes": writes}
        if name == "Read":
            out["reads"]["paths"] = [inp.get("file_path")]
        elif name == "TaskOutput":
            out["reads"]["task_ids"] = [inp.get("task_id")]
        elif words[:1] in (["cat"], ["tail"]):
            out["reads"]["paths"] = [w for w in words[1:] if "/" in w]
        for block in text.split("=== Build tracking summary ===")[1:]:
            builds = [{"job": j, "number": int(n), "result": r, "queued_at": None,
                       "started_at": None, "ended_at": None}
                      for j, n, r in SUMMARY_ROW_RE.findall(block)]
            if builds:
                out["ci_summaries"].append({"job": builds[0]["job"], "builds": builds})
        if out["ci_wait"] and not bg:
            out["ci_builds"] = [b for s in out["ci_summaries"]
                                for b in StubTools.ci_builds(out["ci_wait"], s, ctx["result_at"])]
        return out

    @staticmethod
    def ci_builds(wait, summary, returned_at):
        named = {n["job"]: n["commit"] for n in wait["named"]}
        return [{**b, "commit": named.get(b["job"]), "deployed_at": returned_at}
                for b in summary["builds"]]

    @staticmethod
    def digest_sections(text):
        m = re.search(r"^# Orientation digest —", text, re.M)
        if not m:
            return []
        return [{"name": h, "characters": len(h)}
                for h in re.findall(r"^## (.+)$", text[m.start():], re.M)]


E.TOOLS = StubTools


# -- the fixture builder -----------------------------------------------------

SUMMARY = "=== Build tracking summary ===\n{job} #{n} SUCCESS\n{job}-deploy #{m} SUCCESS\n"


# -- labelling, as the collector asks and as Pilot merges ---------------------

def _calls_in(data: bytes) -> list[str]:
    """The Calls the collector reads in a file as it stood: every message id, in the order
    of its first line."""
    out: list[str] = []
    for piece in data.split(b"\n"):
        try:
            o = json.loads(piece.decode("utf-8", "replace").strip())
        except json.JSONDecodeError:
            continue
        mid = (o.get("message") or {}).get("id") if isinstance(o, dict) else None
        if isinstance(o, dict) and o.get("type") == "assistant" and mid and mid not in out:
            out.append(mid)
    return out


def _conversation(sessions=(), documents=()):
    return {"session_id": "sess-1", "sessions": list(sessions), "documents": list(documents)}


def _item(path, data, script, mode="whole", prev=None, conversation=None, pilot=frozenset()):
    ids = _calls_in(data)
    agent = "agent-1" if script.agent else None
    calls = [{"id": m, "position": k + 1,
              **({} if agent else {"launch": script.launch_of[m]})} for k, m in enumerate(ids)]
    used = sorted({script.launch_of[m] for m in ids})
    launches = [] if agent else [{"n": n, "started_at": script.starts[n]} for n in used]
    it = {"session_id": "sess-1", "agent_id": agent, "path": "p/sess-1.jsonl", "file": str(path),
          "mode": mode, "stamp": "1:stamp", "pilot": pilot,
          "conversation": conversation or _conversation(),
          "launches": launches, "calls": calls}
    if mode == "appended":
        b = prev["boundary"]
        pos = ids.index(b["call"]) if b["call"] in ids else 0
        first = calls[pos].get("launch")
        it.update({"from": b, "checkpoint": prev["checkpoint"], "calls": calls[pos:],
                   "launches": [x for x in launches if first is None or x["n"] >= first]})
    return it


def _label(path, data, script, tie=None, records=None, **kw):
    path.write_bytes(data)
    item = _item(path, data, script, **kw)
    return E.label_one(item, tie or Tie(), records or Records()), item


def _owners(data):
    own = {}
    for piece in data.split(b"\n"):
        try:
            o = json.loads(piece)
        except json.JSONDecodeError:
            continue
        if isinstance(o, dict) and o.get("type") == "assistant":
            for b in o["message"]["content"]:
                if b.get("type") == "tool_use":
                    own.setdefault(b["id"], o["message"]["id"])
    return own


def _merge(acc, ans, handed, owner):
    """Pilot's merge: the labels of the Calls before the boundary kept, those of the handed
    Calls and every Segment from the boundary's on replaced."""
    new = copy.deepcopy(ans["labels"])
    if acc is None:
        return new
    out = {"calls": [c for c in acc["calls"] if c["id"] not in handed] + new["calls"]}
    first = min((s["position"] for s in new["segments"]), default=10 ** 9)
    out["segments"] = [s for s in acc["segments"] if s["position"] < first] + new["segments"]
    for f in ("events", "context_parts"):
        out[f] = [r for r in acc[f] if r["call"] not in handed] + new[f]
    for f in ("tool_calls", "test_runs", "ci_waits"):
        out[f] = [r for r in acc[f] if owner.get(r["tool_use_id"]) not in handed] + new[f]
    n0 = min((x["n"] for x in new["launches"]), default=10 ** 9)
    out["launches"] = [x for x in acc["launches"] if x["n"] < n0] + new["launches"]
    out["transcript"], out["documents"] = new["transcript"], new["documents"]
    return out


def _norm(labels):
    return {f: sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))
            for f, rows in labels.items()}


def _in_parts(path, full, script, cuts, **kw):
    """The file grown through `cuts`, labelled whole first and then from each boundary on,
    the answer `whole` labelled whole again as the collector does; the merged labels and the
    `why`s met on the way."""
    owner = _owners(full)
    acc = prev = None
    whys = []
    for c in [*cuts, len(full)]:
        data = full[:c]
        if prev is None or prev["boundary"] is None:
            ans, item = _label(path, data, script, **kw)
        else:
            ans, item = _label(path, data, script, mode="appended", prev=prev, **kw)
            if ans["answer"] == "whole":
                whys.append(ans["why"])
                ans, item = _label(path, data, script, **kw)
                acc = None
        assert ans["answer"] == "labels"
        acc = _merge(acc, ans, {x["id"] for x in item["calls"]}, owner)
        prev = ans
    return acc, whys


def _call_starts(full: bytes) -> list[int]:
    out, seen, off = [], set(), 0
    for piece in full.split(b"\n"):
        try:
            o = json.loads(piece)
        except json.JSONDecodeError:
            o = None
        if isinstance(o, dict) and o.get("type") == "assistant":
            mid = o["message"]["id"]
            if mid not in seen:
                seen.add(mid)
                out.append(off)
        off += len(piece) + 1
    return out


def _check_parts(script, seed=0, randoms=4, allowed=(), **kw):
    """Whole == parts, cut just before every Call's first line and at random bytes, two and
    three cuts at a time. Returns the whole answer."""
    full = script.data()
    rnd = random.Random(seed)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sess-1.jsonl"
        whole, _ = _label(path, full, script, **kw)
        want = _norm(whole["labels"])
        cuts = [[c] for c in _call_starts(full)[1:]]
        cuts += [sorted(rnd.sample(range(1, len(full)), k)) for k in (2, 3) * randoms]
        for cs in cuts:
            got, whys = _in_parts(path, full, script, cs, **kw)
            assert set(whys) <= set(allowed), (cs, whys)
            assert _norm(got) == want, cs
    return whole


def _whole(script, **kw):
    with tempfile.TemporaryDirectory() as d:
        return _label(Path(d) / "sess-1.jsonl", script.data(), script, **kw)[0]


def _col(ans, field="call_class"):
    return [c[field] for c in ans["labels"]["calls"]]


# -- the invented corpus ------------------------------------------------------

def s_ci():
    """Background CI waits: one read through TaskOutput, one through its output file, one
    by its job alone, one left past its 20 Calls, one cut off by a later Launch."""
    s = Script()
    s.prompt("Ship it.")
    (a,) = s.turn(bash("track_build.py App/Build --hash c0ffee1", bg_started("ta"), bg=True))
    s.turn(bash("git status", "clean"))
    s.note("ta", a, "/tmp/tasks/ta.output")
    s.turn(tool("TaskOutput", {"task_id": "ta"}, SUMMARY.format(job="App/Build", n=7, m=3)))
    (b,) = s.turn(bash("track_build.py App/Build --hash c0ffee2", bg_started("tb"), bg=True))
    s.note("tb", b, "/tmp/tasks/tb.output")
    s.turn(bash("tail -5 /tmp/tasks/tb.output", SUMMARY.format(job="App/Build", n=8, m=4)))
    s.turn(bash("track_build.py Lib/Build --hash c0ffee3", bg_started("tc"), bg=True))
    s.turn(bash("cat elsewhere.log", SUMMARY.format(job="Lib/Build", n=2, m=1)))
    (d,) = s.turn(bash("track_build.py App/Build", bg_started("td"), bg=True))
    s.note("td", d, "/tmp/tasks/td.output")
    for k in range(21):
        s.turn(bash(f"git log -{k + 1}", "log"))
    s.turn(bash("cat /tmp/tasks/td.output", SUMMARY.format(job="App/Build", n=9, m=5)))
    s.turn(bash("track_build.py Lib/Build", bg_started("te"), bg=True))
    s.turn(text="Waiting for the build.")
    s.relaunch()
    s.prompt("Resumed.")
    s.turn(bash("cat /tmp/tasks/te.output", SUMMARY.format(job="Lib/Build", n=3, m=2)))
    s.turn(bash("track_build.py App/Build --hash c0ffee4",
                SUMMARY.format(job="App/Build", n=10, m=6)))
    return s


def s_launches():
    """Three Launches, synthetic messages between Calls, leading and at the end."""
    s = Script()
    s.turn(text="API Error: overloaded", synthetic=True)
    s.prompt("Run the phase.\n\n# Orientation digest — P1\n## Plan (p)\nx\n## Files\ny\n")
    s.turn(read("/work/Repo/a.py"))
    s.turn(text="API Error: overloaded", synthetic=True)
    s.turn(read("/work/Repo/b.py"))
    s.turn(text="Question for the operator.")
    s.relaunch()
    s.prompt("The ruling.\n\n# Orientation digest — P1\n## Ruling\nz\n")
    s.turn(tool("Edit", {"file_path": "/work/Repo/a.py"}, "ok"))
    s.turn(text="Done.")
    s.relaunch()
    s.prompt("Again.")
    s.turn(bash("git diff", "diff"))
    s.turn(text="API Error", synthetic=True)
    return s


def s_late():
    """A result that arrives after the next Call began, and an earlier message that gains a
    call after a later one began: the parts answer `whole` where they reach behind."""
    s = Script()
    s.prompt("Go.")
    s.turn(bash("uv run pytest -q", "1 failed, 2 passed in 1s", err=True), late=True)
    s.turn(bash("uv run pytest -q", "3 passed in 1s"))
    s.turn(read("/work/Repo/c.py"))
    s.again("msg_0002", bash("cat later.py", "x"))
    s.turn(bash("sleep 1", "ok"), results=False)
    s.turn(read("/work/Repo/d.py"))
    s.turn(text="Done.")
    return s


def s_tail():
    """A tail of a file a background task of the same Launch is still writing."""
    s = Script()
    s.prompt("Go.")
    (t,) = s.turn(bash("make all > /tmp/build.log", bg_started("b9"), bg=True))
    s.turn(bash("tail -3 /tmp/build.log", "..."))
    s.note("b9", t, "/tmp/tasks/b9.output")
    s.turn(bash("tail -3 /tmp/build.log", "done"))
    s.turn(text="Built.")
    return s


POOL = [
    lambda s: s.turn(read(f"/work/Repo/{random.choice('abc')}.py")),
    lambda s: s.turn(bash("cat a.py", "x"), bash("cat b.py", "y")),
    lambda s: s.turn(tool("Edit", {"file_path": "a.py"}, "ok")),
    lambda s: s.turn(bash("uv run pytest -q", "1 failed, 4 passed in 2s", err=True)),
    lambda s: s.turn(bash("uv run pytest -q", "5 passed in 2s")),
    lambda s: s.turn(bash("close_out.py rep.md list", "usage: close_out.py [-h] x")),
    lambda s: s.turn(bash("git commit -am x", "ok")),
    lambda s: s.turn(text="Thinking."),
    lambda s: s.turn(tool("Agent", {"subagent_type": "Explore", "description": "x"}, "r")),
    lambda s: s.turn(tool("mcp__tracker__create_issue", {"summary": "x"}, "CARD-1")),
    lambda s: s.turn(text="Overloaded", synthetic=True),
    lambda s: s.prompt("Carry on."),
    lambda s: s.turn(bash("sleep 30", "")),
    lambda s: s.turn(bash("git diff", "d"), late=True),
]


def s_random(seed, agent=False):
    """Random sessions from the pool: background tasks and CI waits, notifications, reads
    of their output, prompts and Launches among them."""
    rnd = random.Random(seed)
    random.seed(seed)
    s = Script(agent=agent)
    s.prompt("Begin.")
    tasks = 0
    for _ in range(rnd.randint(4, 40)):
        x = rnd.random()
        if x < 0.08:
            tasks += 1
            job = rnd.choice(("App/Build", "Lib/Build"))
            (t,) = s.turn(bash(f"track_build.py {job}", bg_started(f"t{tasks}"), bg=True))
            if rnd.random() < 0.7:
                s.note(f"t{tasks}", t, f"/tmp/tasks/t{tasks}.output")
            if rnd.random() < 0.7:
                how = rnd.choice(("TaskOutput", "cat", "other"))
                text = SUMMARY.format(job=job, n=tasks, m=tasks)
                if how == "TaskOutput":
                    s.turn(tool("TaskOutput", {"task_id": f"t{tasks}"}, text))
                elif how == "cat":
                    s.turn(bash(f"cat /tmp/tasks/t{tasks}.output", text))
                else:
                    s.turn(bash("cat out.log", text))
        elif x < 0.12 and not agent:
            s.relaunch()
            s.prompt("Again.")
        else:
            rnd.choice(POOL)(s)
    s.turn(text="Done.")
    return s


CORPUS = {"work": s_work, "waits": s_waits, "ci": s_ci, "launches": s_launches,
          "tail": s_tail, "subagent": s_subagent}
