"""turn_profile.py — the class of each turn of a session, and the reads that could have been
batched.

The tests build turn dicts directly, `_t(i, *calls)`, or replay a transcript written into a temp
dir (`testkit_turns.py`). No agent is spawned.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import turn_profile  # noqa: E402
from testkit_turns import (  # noqa: E402
    _assistant,
    _call,
    _classes,
    _cls,
    _replay,
    _result,
    _session_records,
    _str_user,
    _t,
    _use,
)


def _classify(rep, **flags):
    """A replayed session's turn records, its first edit found with the same
    flags, as a caller of classify_turns does."""
    turns = rep["turns"]
    return turn_profile.classify_turns(turns, turn_profile.first_edit_turn(turns, **flags), **flags)


# -- the turn classes -------------------------------------------------------

def test_work_beats_the_reads_that_led_to_it():
    """First match wins: a turn that read and then edited is an edit."""
    assert _classes(_t(1, _call("Bash", cmd="cat run_loop.py"),
                       _call("Edit", key="run_loop.py"))) == ["edit"]
    assert _classes(_t(1, _call("Bash", cmd="cat x.py && kc project test"))) == ["gate"]
    assert _classes(_t(1, _call("Bash", cmd="git add -A && git commit -m x"))) == ["commit"]


def test_writing_the_plan_or_a_verdict_is_a_record_not_an_edit():
    assert _classes(_t(1, _call("Edit", key="/s/170/plan.md"))) == ["record"]
    assert _classes(_t(1, _call("Write", key="/s/170/phases/P1/result.json"))) == ["record"]
    # a turn that writes both is the edit it also was
    assert _classes(_t(1, _call("Edit", key="/s/170/plan.md"),
                       _call("Edit", key="run_loop.py"))) == ["edit"]


def test_orientation_ends_at_the_first_edit():
    turns = [_t(1, _call("Bash", cmd="cat plan.md")),
             _t(2, _call("Edit", key="run_loop.py")),
             _t(3, _call("Bash", cmd="cat run_loop.py"))]
    assert _classes(*turns, first_edit=2) == ["orient-read", "edit", "work-read"]
    # no edit at all: everything the session read was orientation
    assert _classes(turns[0], turns[2]) == ["orient-read", "orient-read"]


def test_a_failed_call_is_a_fumble_and_repeating_it_is_a_retry():
    """The loop's commands end in `2>&1`, so failure is read from the text."""
    bad = _call("Bash", cmd="close_out.py /s/170/close-out.md list",
                res="usage: close_out.py [-h] slice_dir ...")
    help_ = _call("Bash", cmd="close_out.py --help", res="usage: close_out.py [-h]")
    ok = _call("Bash", cmd="close_out.py /s/170 list", res="B1 ...")
    # reading a tool's help first is a read: its `usage:` is the answer
    assert _classes(_t(1, help_), _t(2)) == ["orient-read", "record"]
    # re-running the same tool within two turns of its failure is the retry —
    # reading its help after failing counts there too, not as a second fumble
    assert _classes(_t(1, bad), _t(2, help_), _t(3, ok)) == ["fumble", "retry", "retry"]
    assert turn_profile.classify_turns([_t(1, bad)], None)[0]["fumble_key"] == "close_out.py"


def test_the_quiet_classes():
    assert _classes(_t(1), _t(2)) == ["think", "record"]
    assert _cls("sleep 30") == "wait"
    assert _cls("git diff --stat") == "git-inspect"
    assert _classes(_t(1, _call("Agent", key="Explore: find callers"))) == ["dispatch"]
    assert _cls("curl -s localhost:8080/health") == "orient-read"
    assert _cls("cexec python uv run tools/pilot.py items list") == "other"


def test_a_failed_read_does_not_make_a_read_of_another_file_a_retry():
    bad = _call("Bash", cmd="sed -n 1,40p src/a.ts", res="usage: sed [-n] script [file]",
                is_error=True)
    other = _call("Bash", cmd="sed -n 1,40p src/b.ts", res="export const b = 1")
    again = _call("Bash", cmd="sed -n 1,20p src/a.ts", res="export const a = 1")
    assert _classes(_t(1, bad), _t(2, other), _t(3)) == ["fumble", "orient-read", "record"]
    assert _classes(_t(1, bad), _t(2, again), _t(3)) == ["fumble", "retry", "record"]
    # two cexec calls run two different programs
    bad = _call("Bash", cmd="cexec python uv run tools/pilot.py x",
                res="error: invalid choice: 'x'")
    go = _call("Bash", cmd="cexec go go build ./...", res="")
    assert _classes(_t(1, bad), _t(2, go), _t(3))[1] == "other"


def test_a_search_that_found_nothing_is_no_failure():
    for cmd in ("grep -rn foo src", "kc project test 2>&1 | grep -c FAIL", "git diff --quiet",
                "diff a b", "[ -f x ]", "ls missing"):
        assert not turn_profile._failed(
            _call("Bash", cmd=cmd, res="Exit code 1", is_error=True)), cmd
    # but not when the program said why
    assert turn_profile._failed(_call("Bash", cmd="python3 x.py | grep y", is_error=True,
                                      res="Exit code 2\ngrep: invalid option -- 'y'\nusage: grep"))


def test_a_loop_wait_reporting_its_exit_code_is_no_failure():
    for cmd in ("python3 /p/run_loop.py wait /s; echo $?", "python3 /p/plan_loop.py wait /s",
                "python3 /p/long_run.py wait /tmp/lr --for 240",
                "python3 /p/run_loop.py gate /s/spec.json --wait",
                "timeout 3000 track_build.py App --hash abc"):
        for code in (4, 5, 6, 7):
            rec = _call("Bash", cmd=cmd, res=f"Exit code {code}\nended", is_error=True)
            assert not turn_profile._failed(rec), (cmd, code)
    assert turn_profile._failed(_call("Bash", cmd="python3 /p/run_loop.py wait /s", is_error=True,
                                      res="Exit code 3\nerror: no state"))


def test_a_probe_answered_no_such_file_did_not_fail():
    """A call that only reads ignores its error flag and `No such file`: the
    answer to a probe, not a misused tool — as is a read program's own
    `No such file` inside a call that does more."""
    for cmd, res in (("cat /s/result.json", "cat: /s/result.json: No such file or directory"),
                     ("ls /s/P1", "ls: cannot access '/s/P1': No such file or directory"),
                     ("git show HEAD:a.py", "fatal: path 'a.py' does not exist")):
        rec = _call("Bash", cmd=cmd, res=f"Exit code 2\n{res}", is_error=True)
        assert not turn_profile._failed(rec), cmd
        assert _classes(_t(1, rec), _t(2))[0] in ("orient-read", "git-inspect")
    assert not turn_profile._failed(_call(
        "Bash", cmd="ls /s/state.json; python3 /p/run_loop.py run /s --detach",
        res="ls: cannot access '/s/state.json': No such file or directory\ndetached"))
    assert turn_profile._failed(_call("Bash", cmd="python3 x.py", res=(
        "python3: can't open file '/w/x.py': [Errno 2] No such file or directory")))
    # a probe that misused its program still fumbled
    assert turn_profile._failed(_call("Bash", cmd="sed -n --foo a", res="usage: sed [-n] ..."))


def test_a_failure_marker_counts_on_a_diagnostic_line_only():
    grep_hit = "src/run.py:120:    raise SystemExit('command not found')"
    assert not turn_profile._failed(
        _call("Bash", cmd="grep -n 'not found' src/run.py", res=grep_hit))
    assert not turn_profile._failed(_call("Bash", cmd="python3 /p/close_out.py show /s B1",
                                          res="B1 — the gate says No such file or directory"))
    for res in ("/bin/bash: line 1: foo: command not found",
                "cexec: error: unrecognized arguments: --bar",
                "PermissionError: [Errno 13] Permission denied: 'x'",
                "Traceback (most recent call last):\n  File ..."):
        assert turn_profile._failed(_call("Bash", cmd="foo --bar", res=res)), res


def test_an_operators_refusal_is_what_the_call_attempted():
    no = "The user doesn't want to proceed with this tool use. The tool use was rejected."
    assert not turn_profile._failed(
        _call("Bash", cmd="sed -i 's/a/b/' x.py", res=no, is_error=True))
    assert _cls("sed -i 's/a/b/' x.py", res=no, is_error=True) == "edit"
    assert _classes(_t(1, _call("Edit", key="x.py", res=no, is_error=True)), _t(2))[0] == "edit"


def test_a_tool_other_than_bash_goes_by_its_name():
    def one(name):
        return _classes(_t(1, _call(name)), _t(2))[0]
    assert one("ToolSearch") == "orient-read" and one("Skill") == "orient-read"
    assert one("ListAgents") == "orient-read"
    assert one("SendMessage") == "dispatch"
    assert one("mcp__kubecoder-fleet__start_headless_session") == "dispatch"
    assert one("mcp__kubecoder-fleet__send_session_message") == "dispatch"
    for name in ("Monitor", "ScheduleWakeup", "TaskOutput", "BashOutput"):
        assert one(name) == "wait", name
    for name in ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"):
        assert one(name) == "think", name
    for name in ("mcp__youtrack__update_issue", "mcp__fieldnotes__post",
                 "mcp__pilot__register_document", "mcp__kubecoder-worker__notification",
                 "mcp__trello__add_card_to_list"):
        assert one(name) == "record", name
    for name in ("mcp__jenkins__getBuildLog", "mcp__youtrack__search_issues",
                 "mcp__gitblit__read_file", "mcp__jenkins__whoAmI"):
        assert one(name) == "orient-read", name
    assert one("mcp__kubecoder-worker__queue_resume_nudge") == "other"
    assert one("AskUserQuestion") == "other"
    # a noop tool beside work is the work
    assert _classes(_t(1, _call("TodoWrite"), _call("Read", key="a.py")), _t(2))[0] == (
        "orient-read")


def test_the_workflows_records_are_records():
    for path in ("/s/phases/P1/code_review_r1.md", "/s/phases/P2/plan_review_r3.json",
                 "/s/verification.json", "/s/asks/2-the-plan.json", "/s/asks/2-the-plan.md",
                 "/s/close-out.json", "/s/close-out.md", "/s/phases/P1/result_r2.json"):
        assert _classes(_t(1, _call("Write", key=path)), _t(2))[0] == "record", path
    assert _cls("cat > /s/phases/P1/code_review_r1.md <<'EOF'\n# r1\nEOF") == "record"


def test_a_turn_that_writes_a_record_and_code_is_an_edit():
    """Whatever wrote the record — a close-out entry beside an Edit is still
    the edit it also was."""
    assert _classes(_t(1, _call("Bash", cmd="python3 /p/close_out.py append /s --headline x"),
                       _call("Edit", key="run_loop.py")), _t(2))[0] == "edit"
    assert _classes(_t(1, _call("Write", key="/s/phases/P1/result.json"),
                       _call("Bash", cmd="python3 - <<'PY'\nopen('x', 'w').write('a')\nPY")),
                    _t(2))[0] == "edit"


def test_a_turn_without_a_tool_call():
    """The session's last is its hand-back; one that waits on work left
    running in the background is a wait; any other is thinking."""
    assert _classes(_t(1, _call("Read", key="a.py")), _t(2), _t(3)) == [
        "orient-read", "think", "record"]
    bg = _call("Bash", cmd="kc project test", is_error=False)
    bg["background"] = True
    assert _classes(_t(1, bg), _t(2), _t(3)) == ["gate", "wait", "record"]
    agent = _call("Agent", key="general-purpose: x",
                  res="Async agent launched successfully. agentId: a1")
    assert _classes(_t(1, agent), _t(2), _t(3)) == ["dispatch", "wait", "record"]
    detach = _call("Bash", cmd="python3 /p/run_loop.py run /s --detach")
    assert _classes(_t(1, detach), _t(2), _t(3)) == ["dispatch", "wait", "record"]
    assert _classes(_t(1, _call("Read", key="a.py")), _t(2, notified=True), _t(3)) == [
        "orient-read", "wait", "record"]


def test_a_notification_after_a_tool_less_turn_makes_it_a_wait():
    rep = _replay([
        _assistant("m1", [_use("Bash", "t1", command="kc project test",
                               run_in_background=True)]),
        _result("t1", "Command running in background with ID: b1"),
        _assistant("m2", [{"type": "text", "text": "waiting"}]),
        _str_user("<task-notification><task-id>b1</task-id></task-notification>"),
        _assistant("m3", [_use("Bash", "t3", command="cat /tmp/out")]),
        _result("t3", "ok"),
        _assistant("m4", [{"type": "text", "text": "anything else?"}]),
        _str_user("yes, go on"),
        _assistant("m5", [{"type": "text", "text": "done"}]),
    ])
    assert [t["notified"] for t in rep["turns"]] == [False, True, False, False, False]
    classes = [r["cls"] for r in _classify(rep)]
    assert classes == ["gate", "wait", "orient-read", "think", "record"]


def test_a_reviewers_reads_are_its_work():
    """reads_are_work: no orientation — every read turn, a git-inspect one
    too, is a work-read, and the first turn is where orientation ends."""
    rep = _replay(_session_records())
    classes = [r["cls"] for r in _classify(rep, reads_are_work=True)]
    assert classes[:3] == ["work-read"] * 3
    assert turn_profile.first_edit_turn(rep["turns"], reads_are_work=True) == 1
    assert _classes(_t(1, _call("Bash", cmd="git diff a..b")), _t(2),
                    first_edit=1, reads_are_work=True)[0] == "work-read"
    assert turn_profile.first_edit_turn(
        [_t(5, _call("Read", key="a")), _t(6)], reads_are_work=True) == 5
    # off by default: the same session orients
    assert [r["cls"] for r in _classify(rep)][:3] == ["orient-read"] * 3


def test_a_plan_authors_plan_is_its_work():
    """plan_is_edit: a write to plan.md is an edit — unless it wrote a
    done-record — and it ends orientation."""
    plan = _call("Edit", key="/s/plan.md")
    done = {**_call("Edit", key="/s/plan.md"), "done": True}
    turns = [_t(1, _call("Read", key="/s/slice.md")), _t(2, plan), _t(3, done), _t(4)]
    assert _classes(*turns, first_edit=2, plan_is_edit=True) == [
        "orient-read", "edit", "record", "record"]
    assert turn_profile.first_edit_turn(turns, plan_is_edit=True) == 2
    assert turn_profile.first_edit_turn(turns) is None
    assert _classes(*turns) == ["orient-read", "record", "record", "record"]
    sed = _call("Bash", cmd="sed -i 's/a/b/' /s/plan.md")
    assert _classes(_t(1, sed), _t(2), plan_is_edit=True)[0] == "edit"
    assert _classes(_t(1, _call("Write", key="/s/verification.json")), _t(2),
                    plan_is_edit=True)[0] == "record"


# -- batching ---------------------------------------------------------------

def test_a_run_of_read_turns_folds_into_its_first_turn():
    out = turn_profile.classify_turns(
        [_t(1, _call("Bash", cmd="cat a.py")),
         _t(2, _call("Bash", cmd="cat b.py")),
         _t(3, _call("Bash", cmd="cat c.py")),
         _t(4, _call("Edit", key="a.py"))], 4)
    assert [r.get("batchable", False) for r in out] == [False, True, True, False]


def test_strict_batching_keeps_only_the_reads_that_did_not_need_the_last_one():
    """Turn 2 reads a file turn 1's result named — it could not have been
    batched with it. Turn 3 re-reads what was already in context."""
    out = turn_profile.classify_turns(
        [_t(1, _call("Bash", cmd="cat a.py"), res_paths=["b.py"]),
         _t(2, _call("Bash", cmd="cat b.py")),
         _t(3, _call("Bash", cmd="cat a.py")),
         _t(4, _call("Edit", key="a.py"))], 4)
    assert [r.get("batchable", False) for r in out] == [False, True, True, False]
    assert [r.get("batchable_strict", False) for r in out] == [False, False, True, False]


def test_a_read_of_the_file_the_last_turn_searched_is_not_strictly_batchable():
    """Turn 2 reads lines turn 1's grep found. The file was known since turn 0,
    but turn 2 needed turn 1's result to know where to look."""
    out = turn_profile.classify_turns(
        [_t(0, _call("Read", key="tests/a.py")),
         _t(1, _call("Bash", cmd='grep -n "x" tests/a.py')),
         _t(2, _call("Bash", cmd="sed -n 2470,2520p tests/a.py")),
         _t(3, _call("Edit", key="tests/a.py"))], 3)
    assert out[2]["batchable"] is True and out[2]["batchable_strict"] is False


def test_a_read_of_the_file_the_last_grep_tool_searched_is_not_strictly_batchable():
    out = turn_profile.classify_turns(
        [_t(0, _call("Read", key="tests/a.py")),
         _t(1, _call("Grep", key="x in tests/a.py")),
         _t(2, _call("Read", key="tests/a.py")),
         _t(3, _call("Edit", key="tests/a.py"))], 3)
    assert out[2]["batchable"] is True and out[2]["batchable_strict"] is False


def test_a_relative_path_matches_the_last_turns_absolute_one_by_basename():
    out = turn_profile.classify_turns(
        [_t(0, _call("Read", key="tests/a.py")),
         _t(1, _call("Read", key="/work/X/tests/a.py")),
         _t(2, _call("Bash", cmd="sed -n 1,20p tests/a.py")),
         _t(3, _call("Edit", key="tests/a.py"))], 3)
    assert out[2]["batchable"] is True and out[2]["batchable_strict"] is False


def test_a_search_is_never_strictly_batchable():
    """A grep's target is a pattern, not a path already in context."""
    out = turn_profile.classify_turns(
        [_t(1, _call("Read", key="a.py")),
         _t(2, _call("Grep", key="run in .")),
         _t(3, _call("Edit", key="a.py"))], 3)
    assert out[1]["batchable"] is True and out[1]["batchable_strict"] is False


def _whys(out):
    return [r.get("batchable_why") for r in out]


def test_the_first_read_of_a_run_is_run_start_even_when_independent():
    out = turn_profile.classify_turns(
        [_t(1, _call("Edit", key="a.py")),
         _t(2, _call("Edit", key="b.py")),
         _t(3, _call("Bash", cmd="cat a.py")),
         _t(4, _call("Edit", key="a.py"))], 1)
    assert _whys(out) == [None, None, "run-start", None]
    assert out[2]["independent"] is True and out[2]["batchable"] is False


def test_a_later_read_of_files_in_context_is_independent():
    out = turn_profile.classify_turns(
        [_t(0, _call("Read", key="a.py")),
         _t(1, _call("Read", key="b.py")),
         _t(2, _call("Read", key="a.py")),
         _t(3, _call("Edit", key="a.py"))], 3)
    assert _whys(out) == ["run-start", "file-not-known", "independent", None]
    assert out[2]["batchable_strict"] is True


def test_a_later_read_that_names_no_concrete_file_says_so():
    out = turn_profile.classify_turns(
        [_t(1, _call("Read", key="a.py")),
         _t(2, _call("Grep", key="run in .")),
         _t(3, _call("Bash", cmd="ls src")),
         _t(4, _call("Edit", key="a.py"))], 4)
    assert _whys(out) == ["run-start", "no-concrete-file", "no-concrete-file", None]


def test_a_later_read_of_a_file_not_yet_in_context_says_so():
    """b.py came back in turn 1's result: known only from turn 3 on."""
    out = turn_profile.classify_turns(
        [_t(1, _call("Bash", cmd="cat a.py"), res_paths=["b.py"]),
         _t(2, _call("Bash", cmd="cat b.py")),
         _t(3, _call("Edit", key="a.py"))], 3)
    assert _whys(out) == ["run-start", "file-not-known", None]


def test_a_later_read_of_the_file_the_turn_before_touched_says_so():
    out = turn_profile.classify_turns(
        [_t(0, _call("Read", key="tests/a.py")),
         _t(1, _call("Bash", cmd='grep -n "x" tests/a.py')),
         _t(2, _call("Bash", cmd="sed -n 2470,2520p tests/a.py")),
         _t(3, _call("Edit", key="tests/a.py"))], 3)
    assert _whys(out) == ["run-start", "no-concrete-file",
                          "file-touched-before", None]


def test_batchable_whys_is_a_closed_ordered_list_with_descriptions():
    assert turn_profile.BATCHABLE_WHY_CODES == (
        "run-start", "independent", "no-concrete-file", "file-not-known",
        "file-touched-before")
    assert all(name and desc.endswith(".") for _, name, desc in turn_profile.BATCHABLE_WHYS)


def test_the_why_alone_tells_both_verdicts_and_leaves_them_unchanged():
    """Over the batching fixtures above and the whole session: every
    read-class turn has one code from the list, the verdicts are the ones
    those tests pin, and the code determines both of them."""
    read = {"orient-read", "work-read", "git-inspect"}
    verdict = {"run-start": (False, False), "independent": (True, True),
               "no-concrete-file": (True, False), "file-not-known": (True, False),
               "file-touched-before": (True, False)}
    cases = [
        ([_t(1, _call("Bash", cmd="cat a.py")), _t(2, _call("Bash", cmd="cat b.py")),
          _t(3, _call("Bash", cmd="cat c.py")), _t(4, _call("Edit", key="a.py"))], 4,
         [False, True, True, False], [False, False, False, False]),
        ([_t(1, _call("Bash", cmd="cat a.py"), res_paths=["b.py"]),
          _t(2, _call("Bash", cmd="cat b.py")), _t(3, _call("Bash", cmd="cat a.py")),
          _t(4, _call("Edit", key="a.py"))], 4,
         [False, True, True, False], [False, False, True, False]),
        ([_t(0, _call("Read", key="tests/a.py")),
          _t(1, _call("Grep", key="x in tests/a.py")),
          _t(2, _call("Read", key="tests/a.py")),
          _t(3, _call("Edit", key="tests/a.py"))], 3,
         [False, True, True, False], [False, False, False, False]),
        ([_t(0, _call("Read", key="tests/a.py")),
          _t(1, _call("Read", key="/work/X/tests/a.py")),
          _t(2, _call("Bash", cmd="sed -n 1,20p tests/a.py")),
          _t(3, _call("Edit", key="tests/a.py"))], 3,
         [False, True, True, False], [False, False, False, False]),
        ([_t(1, _call("Read", key="a.py")), _t(2, _call("Grep", key="run in .")),
          _t(3, _call("Edit", key="a.py"))], 3,
         [False, True, False], [False, False, False]),
    ]
    outs = []
    for turns, fe, loose, strict in cases:
        out = turn_profile.classify_turns(turns, fe)
        assert [r.get("batchable", False) for r in out] == loose
        assert [r.get("batchable_strict", False) for r in out] == strict
        outs += out
    outs += _classify(_replay(_session_records()))
    for r in outs:
        if r["cls"] in read:
            assert r["batchable_why"] in turn_profile.BATCHABLE_WHY_CODES
            assert (r["batchable"], r["batchable_strict"]) == verdict[r["batchable_why"]]
        else:
            assert "batchable_why" not in r


# -- the stepped form -------------------------------------------------------

def _stepped(turns, cut, **kw):
    """`TurnClassifier` over `turns`, its state handed through JSON before
    turn `cut` and stepping resumed from there."""
    c = turn_profile.TurnClassifier(**kw)
    out = []
    for k, t in enumerate(turns):
        if k == cut:
            c = turn_profile.TurnClassifier(state=json.loads(json.dumps(c.state())))
        out.append(c.step(t, last=k == len(turns) - 1))
    return out


def _call_pool():
    """Invented calls that between them reach every class and every
    condition the state carries: failures and their retries, help after a
    failure, work left running, reads of files in and out of context."""
    bg = {**_call("Bash", cmd="kc project test"), "background": True}
    return [
        _call("Bash", cmd="cat a.py"), _call("Bash", cmd="cat b.py"),
        _call("Read", key="a.py"), _call("Read", key="/work/X/b.py"),
        _call("Grep", key="def run in tools/a.py"), _call("Grep", key="x in ."),
        _call("Bash", cmd="sed -n 1,20p tests/c.py"), _call("Bash", cmd="git diff --stat"),
        _call("Edit", key="a.py"), _call("Write", key="/s/170/plan.md"),
        {**_call("Edit", key="/s/plan.md"), "done": True},
        _call("Bash", cmd="kc project test"), _call("Bash", cmd="git commit -am x"),
        _call("Bash", cmd="close_out.py rep.md list", res="usage: close_out.py [-h] x"),
        _call("Bash", cmd="close_out.py --help", res="usage: close_out.py [-h]"),
        _call("Bash", cmd="close_out.py /s/170 list", res="B1"),
        _call("Bash", cmd="sed -n 1,9p src/q.ts", res="sed: q.ts: No such file or directory",
              is_error=True),
        _call("Agent", key="general-purpose: x", res="Async agent launched successfully."),
        _call("Agent", key="Explore: find"), bg, _call("Bash", cmd="sleep 30"),
        _call("TodoWrite"), _call("Bash", cmd="cexec python uv run tools/pilot.py x"),
    ]


def _invented_sessions(n, seed):
    """`n` invented sessions of 1 to 24 turns, some with no tool call, some
    marked notified, results revealing paths."""
    import random
    rnd = random.Random(seed)
    pool = _call_pool()
    paths = ["a.py", "b.py", "tests/c.py", "/work/X/b.py", "src/q.ts"]
    out = []
    for _ in range(n):
        turns = []
        for i in range(1, rnd.randint(1, 24) + 1):
            calls = [] if rnd.random() < 0.2 else rnd.sample(pool, rnd.choice((1, 1, 1, 2, 3)))
            turns.append(_t(i, *[dict(c) for c in calls],
                            res_paths=rnd.sample(paths, rnd.randint(0, 2)),
                            notified=not calls and rnd.random() < 0.4))
        out.append(turns)
    return out


def _suite_sessions():
    """The suite's own sessions: the whole one and the batching fixtures."""
    return [_replay(_session_records())["turns"],
            [_t(1, _call("Bash", cmd="cat a.py"), res_paths=["b.py"]),
             _t(2, _call("Bash", cmd="cat b.py")), _t(3, _call("Bash", cmd="cat a.py")),
             _t(4, _call("Edit", key="a.py"))],
            [_t(0, _call("Read", key="tests/a.py")),
             _t(1, _call("Grep", key="x in tests/a.py")),
             _t(2, _call("Read", key="tests/a.py")), _t(3, _call("Edit", key="tests/a.py"))]]


def test_the_stepped_form_answers_as_the_whole_one_cut_at_every_turn():
    """TurnClassifier, its state handed through JSON before any turn, gives
    classify_turns' records — with the first edit found as it goes, and with
    the first edit handed to it — under every role's flags."""
    sessions = _suite_sessions() + _invented_sessions(120, seed=7)
    for flags in ({}, {"reads_are_work": True}, {"plan_is_edit": True}):
        for turns in sessions:
            fe = turn_profile.first_edit_turn(turns, **flags)
            whole = turn_profile.classify_turns(turns, fe, **flags)
            for cut in range(len(turns) + 1):
                assert _stepped(turns, cut, **flags) == whole, (flags, cut)
            fixed = turn_profile.classify_turns(turns, 3, **flags)
            assert _stepped(turns, len(turns) // 2, first_edit_turn=3, **flags) == fixed


def test_the_last_flag_changes_only_a_tool_less_turns_class_and_no_state():
    """A tool-less turn stepped as the last is the hand-back; stepped again
    as not the last it is thinking or a wait. Either leaves the same state,
    so a reader may class an open last turn and go on from before it."""
    turns = [_t(1, _call("Bash", cmd="cat a.py")), _t(2)]
    a, b = turn_profile.TurnClassifier(), turn_profile.TurnClassifier()
    a.step(turns[0])
    b.step(turns[0])
    assert a.step(turns[1], last=True)["cls"] == "record"
    assert b.step(turns[1])["cls"] == "think"
    assert a.state() == b.state()


def test_a_state_is_json_and_carries_the_flags():
    c = turn_profile.TurnClassifier(plan_is_edit=True)
    for t in _suite_sessions()[0]:
        c.step(t)
    st = json.loads(json.dumps(c.state()))
    resumed = turn_profile.TurnClassifier(state=st)
    assert (resumed.reads_are_work, resumed.plan_is_edit) == (False, True)
    assert resumed.state() == st


# -- a whole session, and a role's flags ------------------------------------

def test_a_whole_session_classes_as_it_did():
    rep = _replay(_session_records())
    out = _classify(rep)
    assert len(out) == 9
    counts = {}
    for r in out:
        counts[r["cls"]] = counts.get(r["cls"], 0) + 1
    assert counts == {
        "orient-read": 3, "edit": 1, "gate": 1, "fumble": 1, "retry": 1,
        "commit": 1, "record": 1}          # the closing tool-less turn: a hand-back
    assert turn_profile.first_edit_turn(rep["turns"]) == 4
    # 8 calls over 9 turns; 5 read ops — the three `cat`s and both
    # `close_out.py list`, which reads the report
    assert sum(len(t["tools"]) for t in rep["turns"]) == 8
    assert sum(r["reads"] for r in out) == 5
    assert sum(1 for r in out if r.get("batchable")) == 2
    assert sum(1 for r in out if r.get("batchable_strict")) == 1


def test_an_empty_transcript_classes_to_nothing():
    assert _classify({"turns": [], "user_prompts": 0, "injected_chars": 0}) == []
    assert turn_profile.first_edit_turn([]) is None
    assert turn_profile.first_edit_turn([], reads_are_work=True) is None


def test_a_roles_flags():
    """A reviewer's reads are its work; a plan author's plan.md is its work;
    a sub-agent of either counts; every other role takes neither flag."""
    for role in ("code-reviewer", "plan-reviewer", "dev:code-reviewer",
                 "subagent:plan-reviewer", "subagent:dev:code-reviewer"):
        assert turn_profile.turn_flags(role) == {
            "reads_are_work": True, "plan_is_edit": False}, role
    for role in ("plan-writer", "plan-preparer", "orchestrator:plan",
                 "subagent:dev:plan-writer"):
        assert turn_profile.turn_flags(role) == {
            "reads_are_work": False, "plan_is_edit": True}, role
    for role in ("code-writer", "test-agent", "orchestrator:run", "", "dev:subagent:plan-writer"):
        assert turn_profile.turn_flags(role) == {
            "reads_are_work": False, "plan_is_edit": False}, role


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
