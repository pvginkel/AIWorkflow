"""labeller_tools.py — the labeller's rules of one Tool Call (labeller-rules.md, Part 3): its
effects, the host rules it breached, its background task and what it read, a red gate, and a
digest's sections.

Every fixture is invented: the project `Orchard`, its deploy repo, its jobs and its tests exist
nowhere.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_tools  # noqa: E402
from testkit_labeller_tools import (  # noqa: E402
    BG_RESULT,
    KC_TWO,
    PYTEST_FAIL,
    PYTEST_PASS,
    REPO,
    T1,
    _bash,
    _cls,
    _ctx,
)

# -- effects --------------------------------------------------------------------

def _mcp(name, inp, result, **kw):
    return labeller_tools.tool_labels(name, inp, result, _ctx(**kw))


def test_a_created_card_takes_its_id_from_the_result():
    out = _mcp("mcp__youtrack__create_issue", {"project": "OR", "summary": "x"},
               [{"type": "text", "text": '{"id":"OR-41"}'}])
    assert (out["effect_kind"], out["effect_subject"]) == ("card_created", "OR-41")
    out = _mcp("mcp__tracker__create_issue", {}, '{"id":"OR-42"}')       # any server's name
    assert (out["effect_kind"], out["effect_subject"]) == ("card_created", "OR-42")


def test_an_updated_or_commented_card_takes_its_id_from_the_input():
    for tool in ("mcp__youtrack__update_issue", "mcp__youtrack__add_comment"):
        out = _mcp(tool, {"id": "OR-7", "text": "x"}, '{"id":"OR-7","comment_id":"7-1"}')
        assert (out["effect_kind"], out["effect_subject"]) == ("card_updated", "OR-7")


def test_a_fieldnote_is_posted_only_where_the_result_names_a_new_one():
    out = _mcp("mcp__fieldnotes__post", {"text": "x"}, '{"id":"01ABC"}')
    assert (out["effect_kind"], out["effect_subject"]) == ("fieldnote_posted", "01ABC")
    matched = _mcp("mcp__fieldnotes__post", {"text": "x"},
                   '{"id":null,"candidates":[{"id":"01OLD"}]}')
    assert matched["effect_kind"] is None


def test_a_registered_document_takes_its_path():
    path = "/work/OrchardSpecs/slices/backlog/003_x/asks/1-requirements.md"
    out = _mcp("mcp__pilot__register_document", {"path": path}, '{"id":"d-1"}')
    assert (out["effect_kind"], out["effect_subject"]) == ("document_registered", path)


def test_a_failed_call_has_no_effect():
    out = _mcp("mcp__youtrack__create_issue", {}, "Error: project not found", is_error=True)
    assert out["effect_kind"] is None
    out = _mcp("mcp__youtrack__update_issue", {"id": "OR-1"}, '{"error":"no such issue"}')
    assert out["effect_kind"] is None


def test_a_push_that_exited_zero_is_a_push():
    out = _bash("git push origin main", "To github.com:x/Orchard.git\n   1a2b..3c4d  main -> main")
    assert (out["effect_kind"], out["effect_subject"]) == ("push", None)
    assert out["command_class"] == "git"
    assert _bash("git push", "Exit code 1\n! [rejected] main -> main (fetch first)",
                 is_error=True)["effect_kind"] is None
    assert _bash("git push --dry-run", "")["effect_kind"] is None
    assert _bash("git push; echo done", " ! [rejected]        main -> main (non-fast-forward)\n"
                 "error: failed to push some refs\ndone")["effect_kind"] is None
    assert _bash("echo 'git push later'", "git push later")["effect_kind"] is None


# -- rules --------------------------------------------------------------------

def test_a_poll_loop_breaches_no_sleep_poll_and_a_settle_sleep_does_not():
    for cmd in ("while true; do kc env describe; sleep 20; done",
                "until curl -s localhost:8080; do sleep 2; done",
                "for i in 1 2 3; do curl -s x && break; sleep 5; done",
                "timeout 60 bash -c 'while ! curl -s x; do sleep 1; done'"):
        assert _bash(cmd)["rules"] == ["no_sleep_poll"], cmd
    for cmd in ("kc project test; sleep 5", "sleep 30", "sleep 3 && curl -s localhost:8080",
                "for f in a b; do sleep 1; done", "for f in a b; do echo $f; done; sleep 2",
                "cat <<'EOF'\nwhile true; do sleep 1; x; done\nEOF"):
        assert _bash(cmd)["rules"] == [], cmd
    assert _cls("sleep 3 && curl -s localhost:8080") == "sleep_poll"


def test_staging_everything_breaches_no_git_add_all():
    spec = {"cwd": "/work/OrchardSpecs", "spec_repos": frozenset({"OrchardSpecs"})}
    for cmd in ("git add -A", "git add --all", "git add .", "git -C /work/OrchardSpecs add -A",
                "git commit -am 'x'", "git commit -a -m x", "git commit --all -m x",
                "cd /work/OrchardSpecs && git add -A && git commit -m x"):
        assert "no_git_add_all" in _bash(cmd, **spec)["rules"], cmd
    for cmd in ("git add a.py b.py", "git commit -m 'a.' -- a.py", "git commit --amend",
                "git commit -m add", "echo 'git add -A'"):
        assert "no_git_add_all" not in _bash(cmd, **spec)["rules"], cmd


def test_staging_everything_counts_only_in_a_spec_repo():
    """D10: a breach only where the tree is a spec repo's, its linked worktree included."""
    repos = frozenset({"OrchardSpecs"})
    assert _bash("cd /work/Orchard && git add -A", spec_repos=repos)["rules"] == []
    assert _bash("git add -A", spec_repos=repos)["rules"] == []          # the cwd, a code repo
    assert _bash("cd /work/OrchardSpecs && git add -A", spec_repos=repos)["rules"] == \
        ["no_git_add_all"]
    assert _bash("git -C /work/scratch/worktrees/OrchardSpecs/P2 add .",
                 spec_repos=repos)["rules"] == ["no_git_add_all"]
    assert _bash("cd /work/OrchardSpecs && git add -A")["rules"] == []   # no spec repo known


def test_a_tail_of_a_file_a_running_background_task_writes():
    writing = frozenset({"/tmp/claude-1/tasks/b1.output", "/tmp/orchard-track.log"})
    for cmd in ("tail -20 /tmp/claude-1/tasks/b1.output", "tail -n 5 /tmp/orchard-track.log",
                "cd /tmp && tail -f orchard-track.log"):
        assert _bash(cmd, background_writes=writing)["rules"] == ["no_tail_on_background_log"]
    assert _bash("tail -20 /tmp/other.log", background_writes=writing)["rules"] == []
    assert _bash("cat /tmp/orchard-track.log", background_writes=writing)["rules"] == []
    assert _bash("tail -20 /tmp/orchard-track.log")["rules"] == []      # that task has ended


# -- background tasks and reads -----------------------------------------------

def test_a_background_call_names_its_task_and_what_it_writes():
    out = _bash("cd /tmp && timeout 1500 track_build.py Orchard --hash abcd123 > track.log 2>&1",
                BG_RESULT, background=True)
    assert out["background"] == {
        "task_id": "b7q2x9k",
        "output_file": "/tmp/claude-1000/-work-Orchard/s1/tasks/b7q2x9k.output",
        "writes": ["/tmp/claude-1000/-work-Orchard/s1/tasks/b7q2x9k.output", "/tmp/track.log"]}
    assert _bash("ls")["background"] is None


def test_what_a_call_read():
    assert _bash("cat /tmp/track.log | tail -40")["reads"] == {
        "paths": ["/tmp/track.log"], "task_ids": []}
    reads = _bash("tail -12 /tmp/track.log; date")["reads"]
    assert reads == {"paths": ["/tmp/track.log"], "task_ids": []}
    out = labeller_tools.tool_labels("TaskOutput", {"task_id": "b7q2x9k", "block": True}, "",
                                     _ctx())
    assert out["reads"] == {"paths": [], "task_ids": ["b7q2x9k"]}
    out = labeller_tools.tool_labels("BashOutput", {"bash_id": "b7q2x9k"}, "", _ctx())
    assert out["reads"]["task_ids"] == ["b7q2x9k"]
    out = labeller_tools.tool_labels("Read", {"file_path": "/tmp/x/tasks/b7q2x9k.output"}, "",
                                     _ctx())
    assert out["reads"]["paths"] == ["/tmp/x/tasks/b7q2x9k.output"]


# -- the CI Builds of a wait ----------------------------------------------------

def test_deployed_at_is_the_wait_s_return_until_o5_is_ruled_otherwise():
    assert labeller_tools.deployed_at(
        "2026-11-15T10:10:20Z", "2026-11-15T10:10:14Z") == "2026-11-15T10:10:20Z"


# -- gate_red ---------------------------------------------------------------------

def test_a_red_gate_or_suite_is_an_event():
    out = _bash("cd /work/Orchard && kc project test --project frontend 2>&1 | tail -30",
                "Exit code 1\n" + KC_TWO, is_error=True)
    assert out["events"] == [{"kind": "gate_red", "at": T1, "detail": "frontend test"}]
    assert _bash("uv run ruff check .", "Exit code 1\nE501", is_error=True)["events"] == [
        {"kind": "gate_red", "at": T1, "detail": "ruff"}]
    assert _bash("python3 /x/run_loop.py gate P1", "Exit code 2\nred",
                 is_error=True)["events"][0]["detail"] == "run_loop.py gate"
    assert _bash("pytest", "Exit code 1\n" + PYTEST_FAIL)["events"][0]["detail"] == "pytest"
    assert _bash("pytest", PYTEST_PASS)["events"] == []
    assert _bash("git status", "Exit code 128\nfatal", is_error=True)["events"] == []


# -- digest sections ----------------------------------------------------------------

DIGEST = """\
You are the code-writer for phase P2 of slice 003_rows.

---

# Orientation digest — phase P2

**Slice.** Rows in the orchard

The orchard shows its rows.

## Requirements

- R1 rows are listed.

## Your phase

### P2 — The row list

Target: frontend

```
## not a heading, a fenced line
```

## Settled by earlier phases (their done-record summaries)

### P1 — The rows' API

Done.
"""


def test_a_digest_gives_one_part_per_section():
    parts = labeller_tools.digest_sections(DIGEST)
    assert [p["name"] for p in parts] == ["Requirements", "Your phase",
                                          "Settled by earlier phases"]
    assert parts[0]["characters"] == len("## Requirements\n\n- R1 rows are listed.")
    block = DIGEST[DIGEST.index("## Your phase"):DIGEST.index("## Settled")].rstrip("\n")
    assert parts[1]["characters"] == len(block)
    assert parts[2]["characters"] == len(DIGEST[DIGEST.index("## Settled"):].rstrip("\n"))


def test_no_digest_no_parts():
    assert labeller_tools.digest_sections("## Requirements\n\nno digest here\n") == []
    assert labeller_tools.digest_sections("") == []


# -- the context ------------------------------------------------------------------

def test_the_context_may_come_as_a_mapping():
    out = labeller_tools.tool_labels("Bash", {"command": "tail -3 /tmp/a.log"}, "",
                                     {"cwd": REPO, "background_writes": ["/tmp/a.log"]})
    assert out["rules"] == ["no_tail_on_background_log"]
    assert labeller_tools.tool_labels("Bash", {"command": "ls"}, None)["command_class"] is None


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
