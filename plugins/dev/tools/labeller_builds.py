#!/usr/bin/env python3
"""`track_build.py` as the labeller reads it: the summary it prints, and the job and commit a step
that runs it names (docs/labeller-rules.md § Test Runs and CI Builds).

The CI Build rows that a summary gives the wait it is matched to are `labeller_tools.py`'s.
Stdlib only.
"""

import re

from labeller_commands import TRACK_BUILD_RE, _Stage, _words

BUILD_RESULTS = ("SUCCESS", "FAILURE", "ABORTED", "UNSTABLE", "NOT_BUILT")

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")      # a terminal's colours
SUMMARY_HEAD = "=== Build tracking summary ==="
FOLLOW_HEAD = "=== Argo CD follow ==="
LINE_NO_RE = re.compile(r"^\s*\d+(?:\t|→)")
ROW_RE = re.compile(r"^(?P<job>\S+)\s+#(?P<number>\d+)\s+(?P<result>\S+)\s+"
                    r"(?P<duration>\d+m\d{2}s)(?:\s+(?P<url>\S+))?\s*$")
TIMES_RE = re.compile(r"^\s+↳ queued (?P<queued>\S+)\s+started (?P<started>\S+)"
                      r"\s+ended (?P<ended>\S+)\s*$")
HANDOFF_RE = re.compile(r"^(?P<repo>\S+) (?P<what>.+) \((?P<job>\S+) #(?P<number>\d+)\)\s*$")
APP_RE = re.compile(r"^  (?P<app>\S+)\s{2,}(?P<state>.+?)\s{2,}(?P<detail>.*)$")
ROLL_RE = re.compile(r"^\s+↳ (?:sync (?P<sync_start>\S+)–(?P<sync_end>\S+), )?"
                     r"roll ended (?P<roll_ended>\S+)\s*$")
SUPERSEDED_RE = re.compile(r"^\s+- (?:(?P<job>\S+) )?#(?P<old>\d+) superseded by #(?P<new>\d+)")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")


def _iso(s: str | None) -> str | None:
    return s if s and ISO_RE.match(s) else None


def parse_track_summary(text: str) -> list[dict]:
    """Every `track_build.py` summary in a text, in order. Each is

        {"job": the first row's job,
         "builds": [{"job", "number", "result", "queued_at", "started_at", "ended_at"}],
         "superseded": [{"job", "old", "new"}],     # job None: the tracked build's own
         "result": the build section's `Result:` line,
         "follow": None or {"handoffs": [{"repo", "pushed", "job", "number",
                                          "apps": [{"app", "state", "sync_started_at",
                                                    "sync_ended_at", "roll_ended_at"}]}],
                            "result": its first `Result:` line, "rolled": bool}}

    A summary from before DI-42 has no `↳ queued` line, so its times are None, as is a `?`.
    Lines a Read tool numbered (`  12→…`) are read without their numbers."""
    lines = ANSI_RE.sub("", text).splitlines()
    if any(LINE_NO_RE.match(ln) and ln.endswith(SUMMARY_HEAD) for ln in lines):
        lines = [LINE_NO_RE.sub("", ln, count=1) for ln in lines]
    heads = [i for i, ln in enumerate(lines) if ln.strip() == SUMMARY_HEAD]
    out: list[dict] = []
    for k, h in enumerate(heads):
        end = heads[k + 1] if k + 1 < len(heads) else len(lines)
        out.append(_parse_one_summary(lines[h + 1:end]))
    return [s for s in out if s["builds"]]


def _parse_one_summary(lines: list[str]) -> dict:
    builds: list[dict] = []
    superseded: list[dict] = []
    result = None
    i = 0
    while i < len(lines) and lines[i].strip():
        m = ROW_RE.match(lines[i])
        if m:
            word = m.group("result")
            builds.append({"job": m.group("job"), "number": int(m.group("number")),
                           "result": word if word in BUILD_RESULTS else None,
                           "queued_at": None, "started_at": None, "ended_at": None})
        elif builds and (t := TIMES_RE.match(lines[i])):
            builds[-1].update(queued_at=_iso(t.group("queued")),
                              started_at=_iso(t.group("started")),
                              ended_at=_iso(t.group("ended")))
        i += 1
    follow_at = None
    for j in range(i, len(lines)):
        ln = lines[j]
        if (s := SUPERSEDED_RE.match(ln)):
            superseded.append({"job": s.group("job"), "old": int(s.group("old")),
                               "new": int(s.group("new"))})
        elif ln.startswith("Result: ") and result is None:
            result = ln[len("Result: "):].strip()
        elif ln.strip() == FOLLOW_HEAD:
            follow_at = j
            break
    follow = _parse_follow(lines[follow_at + 1:]) if follow_at is not None else None
    return {"job": builds[0]["job"] if builds else None, "builds": builds,
            "superseded": superseded, "result": result, "follow": follow}


def _parse_follow(lines: list[str]) -> dict:
    handoffs: list[dict] = []
    result = None
    for ln in lines:
        if not ln.strip():
            continue
        if ln.startswith("Result: "):
            result = result or ln[len("Result: "):].strip()
            continue
        if result is not None:
            continue                      # past the section's results: the clone hints, …
        if not ln.startswith(" ") and (h := HANDOFF_RE.match(ln)):
            what = h.group("what")
            pushed = " pushed to " in f" {what} " and "nothing pushed" not in what
            handoffs.append({"repo": h.group("repo"), "pushed": pushed,
                             "job": h.group("job"), "number": int(h.group("number")),
                             "apps": []})
        elif handoffs and (r := ROLL_RE.match(ln)) and handoffs[-1]["apps"]:
            handoffs[-1]["apps"][-1].update(sync_started_at=_iso(r.group("sync_start")),
                                            sync_ended_at=_iso(r.group("sync_end")),
                                            roll_ended_at=_iso(r.group("roll_ended")))
        elif handoffs and not ln.lstrip().startswith("↳") and (a := APP_RE.match(ln)):
            handoffs[-1]["apps"].append({"app": a.group("app"), "state": a.group("state").strip(),
                                         "sync_started_at": None, "sync_ended_at": None,
                                         "roll_ended_at": None})
    return {"handoffs": handoffs, "result": result,
            "rolled": bool(result and result.startswith("rolled"))}


HASH_RE = re.compile(r"^[0-9a-fA-F]{4,40}$")
_TB_VALUED = {"--hash", "--buildnr", "--url", "--user", "--token-env", "--poll-interval",
              "--appear-timeout", "--trigger-timeout", "--pickup-timeout", "--roll-timeout",
              "--log-dir"}


def _track_build_args(stage: _Stage) -> dict:
    """The job (the positional) and the commit (`--hash`) a `track_build.py` step names."""
    m = TRACK_BUILD_RE.match(stage.text)
    words = _words(stage.text[m.end():]) if m else []
    job = commit = None
    deploy = False
    i = 0
    while i < len(words):
        w = words[i]
        if w == "--deploy":
            deploy = True
            i += 4
            continue
        key, eq, val = w.partition("=")
        if key in _TB_VALUED:
            if not eq:
                val = words[i + 1] if i + 1 < len(words) else ""
                i += 1
            if key == "--hash":
                commit = val if HASH_RE.match(val) else None
        elif not w.startswith("-") and job is None and not re.fullmatch(r"\d*(?:>>?|<|&>)\S*", w):
            job = w
        elif re.fullmatch(r"\d*(?:>>?|&>)", w):
            i += 1                        # a redirection and its target
        i += 1
    return {"job": None if deploy else job, "commit": None if deploy else commit}
