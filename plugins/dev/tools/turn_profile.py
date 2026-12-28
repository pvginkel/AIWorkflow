#!/usr/bin/env python3
"""What each turn of a session did: every turn in exactly one class.

`turn_replay.py` reads a transcript into ordered turns (usage, tool calls, the
results they got). This module puts every turn in exactly one class by what
its calls did (`turn_steps.py`), counts the read ops chained inside one Bash
command, and marks the read turns a perfect batcher would have folded into the
one before them, with the condition that decided each (`batchable_why`, one
code of BATCHABLE_WHYS).

The classes, first match in this order when a turn mixes calls:

    dispatch · edit · gate · commit · record · retry · fumble · wait ·
    git-inspect · orient-read · work-read · think · other

`edit` and `record` are the same op split by what it wrote (plan.md, a
done-record, a verdict, a review round, an ask or a close-out entry is a
`record`; a turn that writes both is an `edit`); `orient-read` and `work-read`
are the same op split at the session's first edit — counting the edits made
through the shell (a heredoc'd python rewrite, `sed -i`, a `>` redirection
into anything but a scratch file), which is how a session spawned with
--dangerously-skip-permissions is told to work, and which no tool name reveals.

`retry` and `fumble` are lower bounds: the order means a retried edit counts as
an `edit` and a re-run gate as a `gate`. Failure is read from a result's text
(`usage:`, or `command not found` on a line shaped like a diagnostic) as well
as its `is_error` flag, since the loop's commands end in `2>&1` and fail with
exit 0 — but a grep that matched nothing, a probe answered `No such file`, a
loop wait's exit code and an operator's refusal are no failures. A turn with no
tool call is `think`, except the session's last, its hand-back (`record`), and
one that waits on work it left running in the background (`wait`).

`classify_turns(turns, first_edit_turn(turns))` over
`turn_replay.replay(path)["turns"]` is the interface: one record per turn, its
class and read count. Nothing here reads a slice directory; the caller says
what the session's role makes of its turns through two flags, both off by
default, which `turn_flags(role)` gives for a role: `reads_are_work` (no
orientation — every read is the work, as a reviewer's are) and `plan_is_edit`
(plan.md is the work, not a record, as a plan author's is).

The labeller's engine (labeller_engine.py) reads a transcript from a byte on,
and so takes `classify_turns` resumable: `TurnClassifier` is it a turn at a
time, with its state as JSON. The research tools under `docs/research/tools/`
build their analyses on it. Stdlib-only, and not a command: it has no `main()`.
"""

import re
from functools import lru_cache
from pathlib import Path

from turn_shell import _blank, _seg_prog, _split
from turn_steps import (
    BASH_PATH_RE,
    DISPATCH_TOOLS,
    GIT_READ,
    HELP_RE,
    NOOP_PROGS,
    READ_PROGS,
    READ_TOOLS,
    WRITE_TOOLS,
    _args,
    _bash,
    _BashFacts,
    bash_read_count,
    bash_read_paths,
    tool_op,
    turn_ops,
)

TURN_CLASSES = ("dispatch", "edit", "gate", "commit", "record", "retry",
                "fumble", "wait", "git-inspect", "orient-read", "work-read",
                "think", "other")
# Why a read-class turn is or is not batchable: the first condition that
# decides it, in the order the classifier tests them. Exactly one per
# orient-read, work-read or git-inspect turn, as its `batchable_why`; the code
# alone gives both verdicts (`run-start` neither, `independent` both, the rest
# `batchable` but not `batchable_strict`). (code, name, description) — the
# position is the order.
BATCHABLE_WHYS = (
    ("run-start", "First read of its run",
     "The first read of a run of reads: nothing to batch it with."),
    ("independent", "Independent",
     "A later read of its run whose every file was already in the context a turn "
     "earlier and none of them touched by the turn before: it could have gone "
     "with the reads before it."),
    ("no-concrete-file", "Names no concrete file",
     "A later read of its run with a read that names no file: a search, a "
     "listing or a shell read whose file could not be told, so its target may "
     "have come from the turn before."),
    ("file-not-known", "File not yet in context",
     "A later read of its run that opens a file not yet in the context a turn "
     "earlier: the turn before may have shown it where to look."),
    ("file-touched-before", "File the turn before touched",
     "A later read of its run that opens a file the turn before read or "
     "searched: it needed that turn's result to know where to look."),
)
BATCHABLE_WHY_CODES = tuple(code for code, _, _ in BATCHABLE_WHYS)


# ---------------------------------------------------------------------------
# One turn's calls: the files they read, whether one failed, what a retry repeats.
# ---------------------------------------------------------------------------

QUIET_EXIT_PROGS = {"grep", "egrep", "fgrep", "rg", "ag", "git grep", "diff", "cmp",
                    "test", "[", "[[", "ls", "git diff"}
FAIL_RE = re.compile(r"^usage:|^error:|^\s*usage:\s|\berror: (unrecognized|invalid|"
                     r"argument|the following)|command not found|No such file or directory"
                     r"|not recognized|invalid choice|unrecognized (option|arguments)"
                     r"|Traceback \(most recent call last\)|Permission denied", re.M)
FAIL_MARK_RE = re.compile(r"\berror: (?:unrecognized|invalid|argument|the following)"
                          r"|command not found|No such file or directory|not recognized"
                          r"|invalid choice|unrecognized (?:option|arguments)|Permission denied")
DIAG_LINE_RE = re.compile(r"^(?:[\w./+-]+: |\s*[\w.]*Error\b|ERROR\b)")
GREP_LINE_RE = re.compile(r"^[\w./+-]+[:-]\d+[:-]")
EXIT_RE = re.compile(r"^Exit code (\d+)")
WAIT_EXIT_RE = re.compile(r"(?:run_loop|plan_loop|long_run)\.py[\"']?\s+"
                          r"(?:wait\b|gate\b[^;&|\n]*\s--wait\b)|\btrack_build")
REJECTED_RE = re.compile(r"^The user doesn't want to proceed")
ASYNC_RE = re.compile(r"Async agent launched|running in the background")
LAUNCH_RE = re.compile(r"--detach\b|long_run\.py[\"']?\s+start\b")


def _read_targets(t: dict) -> tuple[list[str], bool]:
    """The concrete files a read turn opened, and whether every read it did
    resolved to one (a `grep -rn pat .`, an `ls` or a tool search does not)."""
    paths: list[str] = []
    resolved = True
    for rec in t["tools"]:
        if rec["name"] == "Read":
            paths.append(str(Path(rec["key"])))
        elif rec["name"] == "Bash":
            cmd = rec.get("cmd") or ""
            got = bash_read_paths(cmd)
            paths += [str(Path(p)) for p in got]
            n_reads = bash_read_count(cmd)
            if len(got) < n_reads:
                resolved = False
        elif rec["name"] in READ_TOOLS or tool_op(rec["name"]) == "read":
            resolved = False
    return paths, (resolved and bool(paths))


def _touched_files(t: dict) -> list[str]:
    """The files a read turn read or searched: its read targets, the source-ish
    paths its Bash commands name (a `grep -n pat file` too, which
    `bash_read_paths` leaves out), and the path after a Grep or Glob key's last
    ` in ` when it names a file (`.` and a directory without an extension do
    not)."""
    paths, _ = _read_targets(t)
    for rec in t["tools"]:
        if rec["name"] == "Bash":
            paths += [str(Path(m.group(0)))
                      for m in BASH_PATH_RE.finditer(rec.get("cmd") or "")]
        elif rec["name"] in ("Grep", "Glob"):
            p = rec["key"].rpartition(" in ")[2]
            if Path(p).suffix:
                paths.append(str(Path(p)))
    return paths


def _same_file(a: str, b: str) -> bool:
    """Whether two normalised paths name one file: equal, or the same basename
    with one side relative — transcripts mix `/work/X/tests/a.py` and
    `tests/a.py` as the cwd varies."""
    pa, pb = Path(a), Path(b)
    return a == b or (pa.name == pb.name and not (pa.is_absolute() and pb.is_absolute()))


def _diagnosed(text: str, probe: bool = False, help_: bool = False) -> bool:
    """A failure marker on a line shaped like a diagnostic — `usage:`, a
    traceback, `error: …`, or `command not found` and the like after a
    `<prog>: ` or an `…Error` — never one inside content, such as a grep
    match's `path:NN:` line. A help call's `usage:` is its answer, and a
    probe's `No such file` is too: a call that only reads, or a read program
    (`ls: cannot access …`) inside one that does more."""
    for line in text.splitlines():
        if line.startswith(("Traceback (most recent call last)", "error:")):
            return True
        if not help_ and re.match(r"\s*usage:", line):
            return True
        if GREP_LINE_RE.match(line) or not (m := DIAG_LINE_RE.match(line)):
            continue
        reader = probe or m.group(0)[:-2] in READ_PROGS
        for mark in FAIL_MARK_RE.finditer(line):
            if not (reader and mark.group(0) == "No such file or directory"):
                return True
    return False


def _last_prog(f: _BashFacts) -> str:
    """The program at the end of the call's last pipeline: its exit status
    is the call's."""
    stages = _split(f.commands[-1], pipes=True) if f.commands else []
    return _seg_prog(stages[-1]) if stages else ""


@lru_cache(maxsize=16_384)
def _help_cmd(cmd: str) -> bool:
    return any(HELP_RE.search(_blank(c)) for c in _bash(cmd).commands)


def _is_help(rec: dict) -> bool:
    """Whether a call asked a program for its help text."""
    return rec["name"] == "Bash" and _help_cmd(rec.get("cmd") or "")


def _failed(rec: dict) -> bool:
    """Whether a call failed. An operator's refusal is no failure; nor is a
    grep or diff that found nothing, a loop wait reporting its exit code, or
    a probe that answered `No such file` — a call whose ops all read or do
    nothing ignores its `is_error` flag. Otherwise failure is the flag, or a
    marker on a diagnostic line of the result, since the loop's commands end
    in `2>&1` and fail with exit 0."""
    head = rec.get("res_head", "")
    if REJECTED_RE.match(head):
        return False
    if rec["name"] != "Bash":
        return bool(rec.get("is_error")) or _diagnosed(head)
    cmd = rec.get("cmd") or ""
    f = _bash(cmd)
    probe = all(op in ("read", "git-read", "noop") for op in f.ops)
    help_ = _is_help(rec)
    if rec.get("is_error"):
        m = EXIT_RE.match(head)
        code = int(m.group(1)) if m else None
        if code in (4, 5, 6, 7) and WAIT_EXIT_RE.search(cmd):
            return False
        if code in (1, 2) and _last_prog(f) in QUIET_EXIT_PROGS \
                and not _diagnosed(head[m.end():], help_=help_):
            return False
        if not probe:
            return True
    return _diagnosed(head, probe=probe, help_=help_)


def _progs(rec: dict) -> set[str]:
    """The programs a call ran — a python invocation as its script, since
    `python3 <plugin>/close_out.py` is close_out.py and not python3."""
    if rec["name"] != "Bash":
        return {rec["name"]}
    out = set()
    for c in _bash(rec.get("cmd") or "").commands:
        prog = _seg_prog(c)
        if prog.startswith("python"):
            m = re.search(r"([\w.-]+\.py)\b", c)
            prog = m.group(1) if m else prog
        if prog and prog not in NOOP_PROGS:
            out.add(prog)
    return out


def _sigs(rec: dict) -> set[str]:
    """What a retry has to repeat. A compound command's programs are separate
    signatures — `close_out.py … ; git status` is retried by re-running
    close_out.py alone; a python invocation signs as its script; and a read
    signs per file it named (`sed -n … a.ts` is not retried by reading
    b.ts), or as its whole command when it names none."""
    if rec["name"] != "Bash":
        return {f"{rec['name']}:{rec['key']}"}
    out = set()
    for c in _bash(rec.get("cmd") or "").commands:
        stages = _split(c, pipes=True)
        first = stages[0] if stages else c
        prog = _seg_prog(first)
        if prog.startswith("python"):
            m = re.search(r"([\w.-]+\.py)\b", first)
            prog = m.group(1) if m else prog
        if not prog or prog in NOOP_PROGS:
            continue
        if prog in READ_PROGS or prog in GIT_READ:
            paths = [w for w in _args(_blank(first)) if w not in (".", "..")
                     and ("/" in w or re.search(r"\.\w{1,6}$", w))]
            out |= ({f"{prog}:{p.rstrip('/').rsplit('/', 1)[-1]}" for p in paths}
                    or {f"{prog}:{' '.join(first.split())}"})
        else:
            out.add(prog)
    return out


def _fumble_key(rec: dict) -> str:
    """A fumble, generalised to the interface that was fumbled."""
    if rec["name"] != "Bash":
        return rec["name"]
    cmds = _bash(rec.get("cmd") or "").commands or (rec.get("cmd") or "",)
    cmd = (next((c for c in cmds if HELP_RE.search(_blank(c))), None)
           or next((c for c in cmds if _seg_prog(c) and _seg_prog(c) not in NOOP_PROGS),
                   cmds[0]))
    cmd = re.sub(r"\S*/([\w.-]+\.py)", r"\1", " ".join(cmd.split()))
    m = re.match(r"(?:python3?\s+)?([\w.-]+)\s*([a-z][\w-]*)?", cmd)
    if not m:
        return cmd[:40]
    return f"{m.group(1)} {m.group(2) or ''}".strip()


def _launched(t: dict) -> bool:
    """Whether a turn left work running in the background: a Bash call run
    in the background, an agent launched asynchronously, a `--detach` or
    long_run.py start."""
    for rec in t["tools"]:
        if rec.get("background"):
            return True
        if rec["name"] in DISPATCH_TOOLS and ASYNC_RE.search(rec.get("res_head", "")):
            return True
        if rec["name"] == "Bash" and LAUNCH_RE.search(rec.get("cmd") or ""):
            return True
    return False


READ_CLASSES = ("orient-read", "work-read", "git-inspect")


class TurnClassifier:
    """`classify_turns` one turn at a time, and resumable: `step` classes the
    next turn from what the turns before it left, and `state()` is that, as
    JSON, for `TurnClassifier(state=…)` to go on from. Stepping a list of
    turns gives what `classify_turns` gives for it, cut anywhere.

    What a turn's class reads of the turns before it is all the state holds:
    the failed calls' signatures and programs of the two turns before (retry,
    fumble), whether the turn before left work running and what it read or
    searched, the paths in context (lagged one turn, as `known` and `pending`),
    the first edit's turn and the place in a run of reads. `first_edit_turn`
    is `classify_turns`' argument; left at "auto" it is the first turn stepped
    whose ops hold an edit, which is `first_edit_turn(turns)` for the turns
    read so far. `last` marks the session's last turn, which only a turn with
    no tool call reads."""

    def __init__(self, *, reads_are_work: bool = False, plan_is_edit: bool = False,
                 first_edit_turn: int | None | str = "auto", state: dict | None = None):
        self.reads_are_work = reads_are_work
        self.plan_is_edit = plan_is_edit
        self.auto = first_edit_turn == "auto"
        self.first_edit = None if self.auto else first_edit_turn
        self.known: set[str] = set()      # paths in context, lagged one turn
        self.pending: list[set[str]] = []  # result paths not yet 'known'
        self.run = 0                       # read-class turns just before this one
        self.prev: list[dict] = []         # the two turns before: what they left
        self._prev_turn: dict | None = None
        if state is not None:
            self._load(state)

    def _load(self, st: dict) -> None:
        self.reads_are_work, self.plan_is_edit = bool(st["flags"][0]), bool(st["flags"][1])
        self.auto, self.first_edit = bool(st["auto"]), st["first_edit"]
        self.known = set(st["known"])
        self.pending = [set(x) for x in st["pending"]]
        self.run = int(st["run"])
        self.prev = [{"sigs": set(p["sigs"]), "progs": set(p["progs"]),
                      "launched": bool(p.get("launched")), "touched": p.get("touched")}
                     for p in st["prev"]]

    def state(self) -> dict:
        """What the next `step` reads, as JSON (sorted, so equal states dump
        equal)."""
        prev = []
        for k, p in enumerate(self.prev):
            last = k == len(self.prev) - 1
            prev.append({"sigs": sorted(p["sigs"]), "progs": sorted(p["progs"]),
                         **({"launched": p["launched"], "touched": self._touched()}
                            if last else {})})
        return {"flags": [self.reads_are_work, self.plan_is_edit], "auto": self.auto,
                "first_edit": self.first_edit, "known": sorted(self.known),
                "pending": [sorted(x) for x in self.pending], "run": self.run, "prev": prev}

    def _touched(self) -> list[str]:
        p = self.prev[-1] if self.prev else None
        if p is None:
            return []
        if p["touched"] is None:
            p["touched"] = _touched_files(self._prev_turn) if self._prev_turn else []
        return p["touched"]

    def step(self, t: dict, *, last: bool = False) -> dict:
        """The record of turn `t`, the next one: as `classify_turns` gives it."""
        ops, targets, reads = turn_ops(t, plan_is_edit=self.plan_is_edit)
        opset = set(ops)
        bad = self._bad_call(t)
        cls = self._class_of(t, opset, bad, last)
        rec = {"i": t["i"], "cls": cls, "reads": reads}
        if cls in ("retry", "fumble"):
            rec["fumble_key"] = _fumble_key(bad) if bad else ""
        if cls in READ_CLASSES:
            rec.update(self._batching(t))
            self.run += 1
        else:
            self.run = 0
        if self.auto and self.first_edit is None and "edit" in opset:
            self.first_edit = t["i"]
        self._take_context(t, targets)
        failed = [r for r in t["tools"] if _failed(r)]
        self.prev = self.prev[-1:] + [{
            "sigs": set().union(*(_sigs(r) for r in failed)),
            "progs": set().union(*(_progs(r) for r in failed)),
            "launched": _launched(t), "touched": None}]
        self._prev_turn = t
        return rec

    def _bad_call(self, t: dict) -> dict | None:
        """The turn's first call that failed, or that asked for the help of a program which failed
        in the two turns before."""
        progs_before: set[str] = set().union(*(p["progs"] for p in self.prev))
        return next((r for r in t["tools"] if _failed(r)
                     or (progs_before and _is_help(r) and _progs(r) & progs_before)), None)

    def _is_retry(self, t: dict) -> bool:
        """Whether a call of the turn repeats one that failed in the two turns before."""
        sigs_before: set[str] = set().union(*(p["sigs"] for p in self.prev))
        return bool(sigs_before) and any(_sigs(r) & sigs_before for r in t["tools"])

    def _class_of(self, t: dict, opset: set[str], bad: dict | None, last: bool) -> str:
        """The turn's class: the first of TURN_CLASSES' order that its calls give."""
        if not t["tools"]:
            launched_before = bool(self.prev) and self.prev[-1]["launched"]
            return ("record" if last else
                    "wait" if t.get("notified") or launched_before else
                    "think")
        if "dispatch" in opset:
            return "dispatch"
        if "edit" in opset:
            return "edit"
        if "gate" in opset:
            return "gate"
        if "git-mutate" in opset:
            return "commit"
        if "record" in opset:
            return "record"
        if self._is_retry(t):
            return "retry"
        if bad is not None:
            return "fumble"
        if "wait" in opset:
            return "wait"
        if opset <= {"read", "git-read", "noop"} and opset & {"read", "git-read"}:
            return self._read_class(t, opset)
        if opset == {"noop"} and all(r["name"] != "Bash" for r in t["tools"]):
            return "think"
        return "other"

    def _read_class(self, t: dict, opset: set[str]) -> str:
        """The class of a turn that only read."""
        if self.reads_are_work:
            return "work-read"
        if "read" not in opset:
            return "git-inspect"
        return ("orient-read" if self.first_edit is None or t["i"] < self.first_edit
                else "work-read")

    def _batching(self, t: dict) -> dict:
        """A read-class turn's batching verdicts, and the condition that decided them.

        Batchable runs: consecutive read-only turns. Perfect batching would fold each run into its
        first turn. A strict one is also independent: every file it opens was in context, and none
        is one the turn before it read or searched, whose result may have shown it where to look.
        The first turn of a run is `run-start` whatever its independence said; a later one keeps
        the strict condition that decided it (BATCHABLE_WHYS)."""
        paths, resolved = _read_targets(t)
        prev = self._touched()
        why = ("no-concrete-file" if not resolved else
               "file-not-known" if not all(p in self.known for p in paths) else
               "file-touched-before" if any(_same_file(p, q) for p in paths for q in prev) else
               "independent")
        later = self.run > 0
        return {"batchable_why": why if later else "run-start",
                "independent": why == "independent", "batchable": later,
                "batchable_strict": later and why == "independent"}

    def _take_context(self, t: dict, targets: list[str]) -> None:
        """What the turn put into context. It lags by one turn: what turn i's result revealed is
        only 'known' from turn i+2, so a read at i+1 that used it is not independent."""
        self.known.update(str(Path(p)) for p in (targets or []))
        for rr in t["tools"]:
            self.known.update(str(Path(p)) for p in bash_read_paths(rr.get("cmd") or ""))
            if rr["name"] in WRITE_TOOLS or rr["name"] == "Read":
                self.known.add(str(Path(rr["key"])))
        if self.pending:
            self.known.update(self.pending.pop(0))
        self.pending.append(set(t.get("res_paths") or ()))


def classify_turns(turns: list[dict], first_edit_turn: int | None, *,
                   reads_are_work: bool = False, plan_is_edit: bool = False) -> list[dict]:
    """One class and one read count per turn.

    Classes, first match in this order when a turn mixes calls: dispatch · edit ·
    gate · commit · record · retry · fumble · wait · git-inspect · orient-read ·
    work-read · think · other. `edit` and `record` are the same op split by what
    it wrote (a done-record, verdict or close-out entry is a record; a turn that
    writes both is an edit — `plan_is_edit` makes plan.md an edit), and the
    order means retry/fumble are lower bounds — a retried edit or a re-run gate
    is counted as the work it did. With `reads_are_work` every read turn, a
    git-inspect one too, is a `work-read`. A turn with no tool call is the session's
    hand-back (`record`) when it is the last turn, a `wait` when the session
    had work running in the background (the turn before it launched some, or
    the next thing to arrive was a task notification), and `think` otherwise;
    so is a turn whose only tools do nothing (a todo list).

    Each record is {i, cls, reads}, a retry or fumble's `fumble_key`, and for
    a read-class turn (orient-read, work-read, git-inspect) `independent`,
    `batchable`, `batchable_strict` and `batchable_why`, the code from
    BATCHABLE_WHYS of the first condition that decided the two verdicts.
    `TurnClassifier` is the same, a turn at a time.
    """
    c = TurnClassifier(reads_are_work=reads_are_work, plan_is_edit=plan_is_edit,
                       first_edit_turn=first_edit_turn)
    last = len(turns) - 1
    return [c.step(t, last=i == last) for i, t in enumerate(turns)]


# ---------------------------------------------------------------------------
# What a role makes of its turns, and where its orientation ends.
# ---------------------------------------------------------------------------

# A reviewer's reads are its work, not an orientation before it; a plan
# author's plan.md is its work, not a record. A sub-agent of either type counts.
READS_ARE_WORK_ROLES = {"code-reviewer", "plan-reviewer"}
PLAN_IS_EDIT_ROLES = {"plan-writer", "plan-preparer", "orchestrator:plan"}


def turn_flags(role: str) -> dict[str, bool]:
    """The flags classify_turns and TurnClassifier take for a session of
    `role`: `reads_are_work`, whether its reads are its work rather than an
    orientation before it, and `plan_is_edit`, whether a write to plan.md is
    an edit rather than a record. A `subagent:` or `dev:` prefix is dropped
    first, so a sub-agent of the role counts as the role."""
    r = role.removeprefix("subagent:").removeprefix("dev:")
    return {"reads_are_work": r in READS_ARE_WORK_ROLES,
            "plan_is_edit": r in PLAN_IS_EDIT_ROLES}


def first_edit_turn(turns: list[dict], *, reads_are_work: bool = False,
                    plan_is_edit: bool = False) -> int | None:
    """The turn of the session's first edit — where orientation ends. It sees
    the edits done through the shell as well as the write tools, which for
    some roles is most of them, and it ignores a call that only wrote a
    record (a done-record, a verdict, a close-out entry; with `plan_is_edit`
    plan.md is an edit). With `reads_are_work` there is no orientation: the
    first turn is where it ends."""
    if reads_are_work:
        return turns[0]["i"] if turns else None
    for t in turns:
        if "edit" in turn_ops(t, plan_is_edit=plan_is_edit)[0]:
            return t["i"]
    return None
