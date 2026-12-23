"""Tests for plan_loop.PlanLoop — the structural write→review round.

Sessions and git are faked: each test scripts the sequence of (role, verdict)
pairs it expects the loop to request and asserts on transitions, exits, and
the persisted plan_state.json. No kc session is created, no claude process
is spawned.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_plan_loop.py` or via pytest.
"""

import contextlib
import fcntl
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "plan_loop", Path(__file__).resolve().parent / "plan_loop.py"
)
plan_loop = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plan_loop)
PlanLoop = plan_loop.PlanLoop
VERDICTS = plan_loop.VERDICTS
# What `plan_loop.run_kc_session` is before any test patches it
# (`SessionLoop._spawn` refuses to reach it).
REAL_KC_SESSION = plan_loop.run_kc_session
# The run loop's module, as the plan loop imported it: the seams below and
# the guards' globals are read there.
run_loop = plan_loop.run_loop

# spawn_flags (the run loop's, shared) copies the promoted MCP servers out of
# the user-level ~/.claude.json. That seam is stubbed with a home that does
# not exist, so no test reads or writes the operator's own files; the one test
# that asserts the flags points it at a throwaway home of its own.
run_loop._user_home = lambda: Path(tempfile.gettempdir()) / "planloop-no-home"

# The version guard reads Claude Code's installed_plugins.json, which on the
# machine running the suite names whatever is installed there — not this
# tree's version. Pointed at a file that does not exist, the guard fails open;
# the tests that exercise it write their own (`installed`).
run_loop.INSTALLED_PLUGINS = (Path(tempfile.gettempdir()) / "planloop-no-home"
                              / "installed_plugins.json")
# The suite's loops run from this checkout, which the guard lets pass as a
# --plugin-dir run's (run_loop.runs_from_checkout). Stood in for an install
# here, so the guard's tests see it bail; the test of a checkout moves it.
run_loop.PLUGINS_HOME = run_loop.TOOLS_DIR.parent.parent
# The run records go under the installed plugin's data folder, which is in
# the plugin home: this checkout's `plugins/` above. Stubbed as a folder that
# cannot be told, so no loop of the suite keeps records; the tests of the
# records give theirs a folder in their own tmp dir.
REAL_PLUGIN_DATA_DIR = run_loop.plugin_data_dir
run_loop.plugin_data_dir = lambda tools_dir=None: None

# Pilot's halt file is the host's (`/work/...`): a pod running the suite while
# a halt holds would halt every loop in it. Pointed at a file that does not
# exist; the tests of the halt make one of their own (`halt_file`).
run_loop.HALT_FILE = (Path(tempfile.gettempdir()) / "planloop-no-home"
                      / "quota-limit-halt-requested")

# The GO check's tool scan reads the pod's tool containers from `kc env
# describe`; stubbed as running `python` alone. Its service scan reads the
# pod's services from the same describe; stubbed as running none.
run_loop.running_tools = lambda: {"python"}
run_loop.running_services = lambda: set()


# `wait` publishes a loop's steps to the Pilot its session's environment names
# (`PILOT_MCP_URL`), and a pod running the suite inside a Pilot session has
# one. The opener seam is pointed at a refusal, so no test reaches it; the
# test of the publishing puts a fake of its own there.
def _no_pilot(request, timeout=None):
    raise AssertionError(f"a test reached Pilot at {request.full_url}")


run_loop.pilot_progress.OPENER = _no_pilot

PLAN_HEADER = """\
# Test slice — plan

Slice 099 in one line.

## Requirements / rulings

1. The operator's first requirement, verbatim.

## Ordering constraints

None.
"""

PHASE_BLOCK = """
## Phases

### P1 — First phase

Target: app

Outcome: the thing works.
"""


class ScriptedLoop(PlanLoop):
    """PlanLoop with _spawn replaced by a script of steps.

    A step is `(role, verdict)` or `(role, verdict, effect)`, where `effect`
    is called with the loop and stands in for what the session would have
    written to the slice folder. The scripted spawn writes the verdict file
    like a real session would — the GO gate re-reads it from disk.
    """

    def __init__(self, slice_dir, script, step=None, spec_top="/specs",
                 nudge_effect=None):
        super().__init__(Path(slice_dir), step=step)
        self.script = list(script)
        self.spawned = []   # (role, round, outcome)
        self.prompts = []   # (role, prompt)
        self.nudges = []    # (role, prompt), each a resume of the session
        # What a nudged session does, given the loop: a hand-back fixed, or
        # nothing.
        self.nudge_effect = nudge_effect
        self.git_calls = []  # every git invocation, as its argv tuple
        self.branch = "main"  # what the spec repo is checked out on
        # What `rev-parse --show-toplevel` answers.
        self.spec_top = spec_top

    def _assert_agents(self):
        pass

    def git(self, *args):
        self.git_calls.append(args)
        if args[0] == "status":
            return ""
        if args == ("rev-parse", "--show-toplevel"):
            return self.spec_top
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            return self.branch
        if args[0] == "rev-parse":
            return "sha123"
        return ""

    def git_raw(self, *args):
        # The scripted git answers both, so a subclass's scripted porcelain
        # reaches the real parse.
        return self.git(*args)

    def _spawn(self, role, prompt, verdict_path, round_, kind=None):
        # The real _spawn's preamble, kept in step: the spec tree is shared,
        # and a dispatch onto someone else's branch commits the plan there.
        self._assert_on_base()
        self._assert_current()
        assert self.script, f"unexpected extra spawn: {role} r{round_}"
        step = self.script.pop(0)
        want_role, verdict = step[0], step[1]
        assert role == want_role, (
            f"expected spawn of {want_role}, loop asked for {role} "
            f"r{round_}"
        )
        assert verdict["outcome"] in VERDICTS[role]
        Path(verdict_path).write_text(json.dumps(verdict))
        self.prompts.append((role, prompt))
        self.spawned.append((role, round_, verdict["outcome"]))
        self._session = "sess-test"
        self._record(role, round_, verdict["outcome"],
                     verdict.get("summary", ""), "sess-test", 1)
        if len(step) > 2:
            step[2](self)
        return verdict

    def _nudge(self, prompt, session_id, label, role):
        assert session_id == "sess-test"
        self.nudges.append((role, prompt))
        if self.nudge_effect is not None:
            self.nudge_effect(self)


def make_slice(tmp, phases=False):
    slice_dir = Path(tmp) / "099_test_slice"
    slice_dir.mkdir(parents=True)
    (slice_dir / "slice.md").write_text("# test slice\n")
    (slice_dir / "plan.md").write_text(
        PLAN_HEADER + (PHASE_BLOCK if phases else ""))
    return slice_dir


def write_phases(loop):
    """What a done writer pass leaves behind: the plan completed with
    phases, and verification.json authored."""
    loop.plan_path.write_text(PLAN_HEADER + PHASE_BLOCK)
    (loop.slice_dir / "verification.json").write_text('{"items": []}\n')


def run_to_exit(loop):
    try:
        loop.run()
    except SystemExit as e:
        return e.code
    raise AssertionError("run() must exit")


def load_state(slice_dir):
    return json.loads((slice_dir / "plan_state.json").read_text())


def asks_questions(*questions):
    """What a writer's `questions` pass leaves: its hand-back, for the round
    the loop drew."""
    def effect(loop):
        w = loop.state["writer_rounds"]
        (loop.slice_dir / f"plan_questions_r{w}.json").write_text(
            json.dumps({"questions": list(questions)}))
    return effect


def finds(*findings):
    """What a review that does not `go` leaves beside its prose: the
    findings that need a ruling, for the round the loop drew."""
    def effect(loop):
        r = loop.state["review_rounds"]
        (loop.slice_dir / f"plan_review_r{r}.json").write_text(
            json.dumps({"findings": list(findings)}))
    return effect


QUESTION = {
    "headline": "Keep the sessions in Postgres or in Redis",
    "body": "The plan stores a session per sign-in. Postgres is already a "
            "service here; Redis is not.",
    "options": [{"label": "Postgres", "line": "one store, no new service"},
                {"label": "Redis", "line": "faster expiry, a new service"}],
    "recommend": "Postgres",
}
BLOCKING = {
    "class": "blocking",
    "headline": "Requirement 1 has no criterion",
    "body": "slice.md's requirement 1 is in no item of verification.json.",
    "proposal": "verification.json carries requirement 1 as a criterion, in "
                "the operator's words.",
}
OPERATOR = {
    "class": "operator",
    "headline": "Slice 031 and this plan build the login page differently",
    "body": "Both plans carry the login page; each specifies it otherwise.",
    "options": [{"label": "As 031 says", "line": "a form with a magic link"},
                {"label": "As this plan says", "line": "a password form"}],
}

W_DONE = ("plan-writer", {"outcome": "done", "summary": "written"},
          write_phases)
W_Q = ("plan-writer", {"outcome": "questions", "summary": "need a ruling"},
       asks_questions(QUESTION))
R_GO = ("plan-reviewer", {"outcome": "go", "summary": "clean"})
# A review the operator rules on: a choice, and a gap the fix pass closes
# with the ruling.
R_ISSUES = ("plan-reviewer", {"outcome": "issues",
                              "summary": "a choice and a gap"},
            finds(OPERATOR, BLOCKING))
# A review of gaps alone, which goes on to the fix pass with no ruling.
R_GAPS = ("plan-reviewer", {"outcome": "issues", "summary": "one gap"},
          finds(BLOCKING))
R_Q = ("plan-reviewer", {"outcome": "questions",
                         "summary": "undecided semantics"}, finds(OPERATOR))


def test_fresh_slice_happy_path():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 0
        assert not loop.script
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]
        state = load_state(slice_dir)
        assert state["phase"] == "done"
        assert state["review_rounds"] == 1
        writer_prompt = loop.prompts[0][1]
        assert "requirements/rulings section is" in writer_prompt
        assert "keep the operator's words in it verbatim" in writer_prompt
        assert "Target:" in writer_prompt


def test_the_loop_creates_and_commits_the_close_out_report_first():
    """The plan loop is the first to run on a slice, so it is the one that
    creates the report — its store, before the first dispatch, committed by
    name — and every dispatch names it. A rerun leaves the existing store
    alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        report = slice_dir / "close-out.md"
        store = slice_dir / "close-out.json"
        seen_at_spawn = []

        def writer_effect(loop):
            seen_at_spawn.append(store.exists())
            write_phases(loop)

        loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writer_effect), R_ISSUES])
        assert run_to_exit(loop) == 4
        assert seen_at_spawn == [True], "the report predates the first dispatch"
        assert not (slice_dir / "close-out-record.md").exists(), "the run renders it"
        assert not report.exists()
        assert json.loads(store.read_text())["entries"] == []
        assert ("add", str(store)) in loop.git_calls
        commits = [c for c in loop.git_calls if c[:1] == ("commit",)]
        assert commits == [("commit", "-m", "slice 099: close-out report")]
        for role, prompt in loop.prompts:
            assert f"close-out report is {report}" in prompt, role
        # The rerun (fix pass) finds the store and neither recreates nor
        # recommits it; the writer's fix dispatch names it too.
        close_out.append_entry(slice_dir, "decision", "planning asked", "b",
                               consequence="the rollout waits on it")
        rerun = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(rerun) == 0
        assert "D1 — planning asked" in close_out.list_view(slice_dir)
        assert not [c for c in rerun.git_calls if c[:1] == ("commit",)]
        assert f"close-out report is {report}" in rerun.prompts[0][1]


def test_the_loop_renders_no_report_at_any_exit():
    """What planning appends stays in the store — at a questions exit, at a
    bail, at exit 0 — and nothing is rendered beside it: the report is the
    run's to render, so a stop leaves no close-out.md or record in the
    folder, which the promotion would otherwise find untracked."""
    def appends(what):
        def effect(loop):
            write_phases(loop)
            asks_questions(QUESTION)(loop)
            close_out.append_entry(loop.slice_dir, "event", what, "b",
                                   consequence="none")
        return effect

    def nothing_rendered():
        return not any((slice_dir / name).exists()
                       for name in ("close-out.md", "close-out-record.md"))

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "questions",
                                                         "summary": "q"},
                                         appends("asked the operator"))])
        assert run_to_exit(loop) == 4
        assert "E1 — asked the operator" in close_out.list_view(slice_dir)
        assert nothing_rendered()
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]
        assert "close-out rendered" not in (slice_dir / "plan_log.txt").read_text()

        def fails(loop):
            appends("the run bailed")(loop)
            raise plan_loop.Bailout("protocol_failure", details="scripted")

        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"}, fails)])
        assert run_to_exit(loop) == 3
        assert "E2 — the run bailed" in close_out.list_view(slice_dir)
        assert nothing_rendered()
        assert not commits(loop)


def test_report_creation_failure_is_a_bail_not_a_traceback():
    """The report's git work runs under the loop's bail handler: a failing
    commit in the shared spec tree writes plan_bailout.json (exit 3)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)

        class GitFailsToCommit(ScriptedLoop):
            def git(self, *args):
                if args[:1] == ("commit",):
                    raise plan_loop.Bailout(
                        "protocol_failure", details="git commit failed: index.lock")
                return super().git(*args)

        loop = GitFailsToCommit(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "index.lock" in bail["details"]
        assert not loop.spawned, "nothing is dispatched without the report"


def test_announce_lines_mark_pass_starts(capsys):
    """stdout carries one terse timestamped line per pass start and the
    final verdict — the watching caller's progress feed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 0
        lines = [ln for ln in capsys.readouterr().out.splitlines() if ln]
        assert lines, "the loop announced nothing"
        assert all(re.match(r"^\[\d\d:\d\d:\d\d\] ", ln) for ln in lines)
        joined = "\n".join(lines)
        assert "plan-writer r1" in joined
        assert "plan-reviewer r1" in joined
        assert "plan complete" in joined


def test_review_issues_exit_for_adjudication_then_one_fix_pass():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
        assert run_to_exit(loop) == 4
        state = load_state(slice_dir)
        assert state["phase"] == "adjudicating"
        assert state["pending_review"] == 1
        # The rerun once the findings are ruled: exactly one writer fix pass, no
        # confirming review.
        loop2 = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop2) == 0
        assert not loop2.script
        assert [s[0] for s in loop2.spawned] == ["plan-writer"]
        assert load_state(slice_dir)["review_rounds"] == 1
        fix_prompt = loop2.prompts[0][1]
        assert "plan_review_r1.md" in fix_prompt
        assert "rulings recorded in plan.md supersede" in fix_prompt


def test_a_review_of_gaps_alone_ends_in_the_writers_fix_pass_not_exit_4():
    """A gap — a blocking finding that says its disposition, with no options
    to choose between — needs no product choice: a review of gaps alone goes
    on to the one writer fix pass in the same run, with no document and no
    exit 4, and no review follows the pass."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GAPS, W_DONE])
        code, out, _ = quiet(loop)
        assert code == 0
        assert not loop.script
        assert loop.spawned == [("plan-writer", 1, "done"),
                                ("plan-reviewer", 1, "issues"),
                                ("plan-writer", 2, "done")]
        assert not (slice_dir / "asks").exists()
        assert "document:" not in out
        state = load_state(slice_dir)
        assert (state["phase"], state["pending_review"], state["review_ruled"],
                state["exit"]["code"]) == ("done", 1, False, 0)
        fix_prompt = loop.prompts[2][1]
        assert "plan_review_r1.md" in fix_prompt
        assert ("findings on slice 099_test_slice's plan are gaps that\n"
                "need no ruling") in fix_prompt
        assert "The operator has ruled" not in fix_prompt
        assert ("[plan-reviewer r1] 1 gap(s) need no ruling — the writer's "
                "fix pass closes them\n") in (slice_dir / "plan_log.txt").read_text()


def test_a_review_with_a_choice_puts_the_choice_alone_and_the_fix_pass_closes_its_gap():
    """The finding with options exits 4 as the document's one ask; the gap
    beside it stays out of the document and goes to the fix pass the ruling
    drives. A state from before the gaps' route reads as a ruled review."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES]))[0] == 4
        store = asks.load(slice_dir / "asks" / "1-plan-review.md")
        assert [e["headline"] for e in store["entries"]] == [OPERATOR["headline"]]
        state = load_state(slice_dir)
        assert (state["phase"], state["review_ruled"]) == ("adjudicating", True)
        assert "[plan-reviewer r1] 1 gap(s) need no ruling" in \
            (slice_dir / "plan_log.txt").read_text()
        del state["review_ruled"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        loop = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop) == 0
        assert loop.prompts[0][1].startswith(
            "The operator has ruled on the plan-reviewer's findings on slice\n"
            "099_test_slice's plan. Slice folder: ")


def test_a_gap_fix_pass_resumed_after_its_questions_still_has_no_ruling_behind_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_DONE, R_GAPS, W_Q]))[0] == 4
        assert load_state(slice_dir)["phase"] == "questions"
        loop = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop) == 0
        prompt = loop.prompts[0][1]
        assert "are gaps that\nneed no ruling" in prompt
        assert "plan_questions_r2.json" in prompt
        assert "rulings section now holds the answers" in prompt


def test_plan_edits_during_adjudication_still_dispatch_the_fix_pass():
    """Regression, Triage #460 + #511 — the loop must not infer "the fixes
    are in" from the plan's content.

    The adjudication procedure REQUIRES the rulings to be written before the
    rerun, and a reversed ruling routinely falsifies an ordering or
    not-in-scope bullet, so those edits are normal plan maintenance. The old
    hash heuristic read every one of them as applied fixes, set phase=done
    and exited 0 with the unfixed phases — silently. Nested `####`
    subheadings inside the rulings section were a second way in: the strip
    stopped at the first one, so the rest of the rulings counted too.
    """
    edits = {
        "flat rulings only": lambda t: t.replace(
            "1. The operator's first requirement, verbatim.",
            "1. The operator's first requirement, verbatim.\n"
            "- Ruling (2026-08-02): both mechanisms overturned; use the "
            "existing watch."),
        "rulings carrying #### subheadings": lambda t: t.replace(
            "1. The operator's first requirement, verbatim.",
            "#### Shape\n\n1. The operator's first requirement, verbatim.\n\n"
            "#### The daemon\n\n- Ruling (2026-08-06): keep the poll."),
        "ordering constraints rewritten": lambda t: t.replace(
            "## Ordering constraints\n\nNone.",
            "## Ordering constraints\n\nP1 before P2."),
        "a not-in-scope bullet falsified by a ruling": lambda t: t.replace(
            "## Ordering constraints",
            "## Not in scope\n\n- The codegen change (declined).\n\n"
            "## Ordering constraints"),
    }
    for label, edit in edits.items():
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
            assert run_to_exit(loop) == 4
            plan = slice_dir / "plan.md"
            plan.write_text(edit(plan.read_text()))
            loop2 = ScriptedLoop(slice_dir, [W_DONE])
            assert run_to_exit(loop2) == 0
            assert [s[0] for s in loop2.spawned] == ["plan-writer"], (
                f"{label}: the fix pass it feeds was suppressed")
            assert "rulings recorded in plan.md supersede" in \
                loop2.prompts[0][1]


def test_writer_questions_pause_and_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_Q])
        assert run_to_exit(loop) == 4
        state = load_state(slice_dir)
        assert state["pending_questions"].endswith("plan_questions_r1.json")
        loop2 = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop2) == 0
        resumed_prompt = loop2.prompts[0][1]
        assert "plan_questions_r1.json" in resumed_prompt
        assert "rulings section now holds the answers" in resumed_prompt
        assert load_state(slice_dir)["pending_questions"] is None


def test_reviewer_questions_route_to_adjudication_like_issues():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_Q])
        assert run_to_exit(loop) == 4
        state = load_state(slice_dir)
        assert state["phase"] == "adjudicating"
        assert state["pending_review"] == 1
        loop2 = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop2) == 0
        assert [s[0] for s in loop2.spawned] == ["plan-writer"]
        assert "plan_review_r1.md" in loop2.prompts[0][1]


# -- exit 4: the hand-backs as a document Pilot reads -------------------------

asks = plan_loop.asks


def quiet(loop):
    """The loop run to its exit with stdout and stderr captured: (code,
    stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = run_to_exit(loop)
    return code, out.getvalue(), err.getvalue()


def test_writer_questions_exit_with_a_document_for_the_session_to_register():
    """A `questions` pass puts its hand-back to the operator as a document
    in asks/, rendered through asks.py — a decision where the writer gave
    options, its recommendation kept — names it on stdout and in the exit
    record, carries the plan task as `step`, and commits nothing of it: the
    session commits what it registers."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_Q], step="t7")
        code, out, err = quiet(loop)
        assert code == 4
        document = slice_dir / "asks" / "1-plan-questions.md"
        assert f"document: {document}" in out.splitlines()
        assert "QUESTIONS PENDING (plan-writer r1)" in err
        record = load_state(slice_dir)["exit"]
        assert record["code"] == 4
        assert record["reason"] == "questions"
        assert record["document"] == str(document)
        store = asks.load(document)
        assert store["title"] == "Slice 099: the plan-writer's questions"
        assert store["step"] == "t7"
        assert "pass r1 on slice 099's plan" in store["context"][0]
        assert [(e["id"], e["kind"], e["headline"], e.get("recommend"))
                for e in store["entries"]] == [
            ("D1", "decision", QUESTION["headline"], "Postgres")]
        assert {bid: (b["kind"], b["lines"]) for bid, b in
                asks.read_back(document.read_text()).items()} == {
            "D1": ("decision", {})}
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]


def test_review_findings_put_one_ask_each_and_leave_the_advisory_in_the_review():
    """An operator-decidable finding goes as a decision on its options with
    no winner named, or as a question where it gives none, and a blocking
    one with options as a decision on them; a gap, a blocking finding on the
    reviewer's disposition, goes to the writer's fix pass, and an advisory
    note stays in the prose review."""
    advisory = {"class": "advisory", "headline": "P1 runs long",
                "body": "It could split."}
    open_fact = {"class": "operator", "headline": "Which tenant owns the data",
                 "body": "Neither slice.md nor the code says."}
    choice = {"class": "blocking", "headline": "P1 and P2 both build the queue",
              "body": "Each phase's outcome carries the queue.",
              "options": [{"label": "P1", "line": "the producer builds it"},
                          {"label": "P2", "line": "the consumer builds it"}]}
    review = ("plan-reviewer", {"outcome": "issues", "summary": "x"},
              finds(OPERATOR, BLOCKING, choice, advisory, open_fact))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        code, out, _ = quiet(ScriptedLoop(slice_dir, [W_DONE, review]))
        assert code == 4
        document = slice_dir / "asks" / "1-plan-review.md"
        assert f"document: {document}" in out.splitlines()
        store = asks.load(document)
        assert store["title"] == "Slice 099: the plan review's findings"
        assert store["summary"] == ("Slice 099's plan waits on 3 rulings "
                                    "before the plan loop can go on")
        assert store["context"] == []
        assert document.read_text().split("---\n", 2)[2].startswith(
            f"\n## {OPERATOR['headline']}\n")
        assert "step" not in store
        entries = [{k: e.get(k) for k in ("id", "kind", "headline",
                                         "proposal", "recommend")}
                   for e in store["entries"]]
        assert entries == [
            {"id": "D1", "kind": "decision", "headline": OPERATOR["headline"],
             "proposal": None, "recommend": None},
            {"id": "D2", "kind": "decision", "headline": choice["headline"],
             "proposal": None, "recommend": None},
            {"id": "Q1", "kind": "question", "headline": open_fact["headline"],
             "proposal": None, "recommend": None}]
        assert load_state(slice_dir)["exit"]["reason"] == "review"


def test_the_plan_task_is_kept_for_the_reruns_that_do_not_give_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_Q], step="t3"))[0] == 4
        code, _, _ = quiet(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES]))
        assert code == 4
        assert asks.load(slice_dir / "asks" / "2-plan-review.md")["step"] == "t3"
        assert load_state(slice_dir)["step"] == "t3"


def test_a_faulty_hand_back_is_nudged_once_then_put():
    """A hand-back the operator cannot be shown goes back to the session
    that wrote it, once, with its faults; fixed, the exit goes on."""
    missing = ("plan-writer", {"outcome": "questions", "summary": "q"})
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [missing],
                            nudge_effect=asks_questions(QUESTION))
        assert quiet(loop)[0] == 4
        assert [role for role, _ in loop.nudges] == ["plan-writer"]
        nudge = loop.nudges[0][1]
        assert "plan_questions_r1.json cannot go to the operator" in nudge
        assert "- plan_questions_r1.json is not there" in nudge
        assert (slice_dir / "asks" / "1-plan-questions.md").exists()


def test_a_hand_back_still_faulty_after_its_nudge_bails():
    headed = dict(QUESTION, body="Context.\n\n## A heading\n\nMore.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "questions", "summary": "q"},
             asks_questions(headed))])
        assert quiet(loop)[0] == 3
        assert len(loop.nudges) == 1
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"].startswith(
            "plan-writer's hand-back plan_questions_r1.json cannot go to the "
            "operator after a nudge:\n- questions 1: ")
        assert "heading" in bail["details"]
        assert not (slice_dir / "asks").exists()
        assert load_state(slice_dir)["exit"] == {
            "code": 3, "ts": load_state(slice_dir)["exit"]["ts"],
            "reason": "protocol_failure"}


def test_read_handback_names_every_fault():
    def faults(role, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "handback.json"
            path.write_text(data if isinstance(data, str) else json.dumps(data))
            return plan_loop.read_handback(role, path)

    assert faults("plan-writer", "{not json")[1][0].startswith(
        "handback.json is no JSON")
    assert faults("plan-writer", {"questions": "one"})[1] == [
        'handback.json is no {"questions": [...]}']
    assert faults("plan-writer", {"questions": []})[1] == [
        "handback.json holds no question that needs a ruling"]
    _, found = faults("plan-writer", {"questions": [
        dict(QUESTION, recommend="MySQL"),
        {"headline": "x", "body": "y", "why": "z"},
        {"headline": "", "body": "y"}]})
    assert len(found) == 3
    assert "recommend: MySQL" in found[0] and found[0].startswith("questions 1:")
    assert found[1] == "questions 2: no field why"
    assert found[2].startswith("questions 3:")
    entries, found = faults("plan-reviewer", {"findings": [
        {"class": "blocking", "headline": "h", "body": "b"},
        {"class": "nit", "headline": "h", "body": "b"},
        {"class": "advisory", "headline": "h", "body": "b"}]})
    assert entries == []
    assert found == [
        "findings 1: a blocking finding says its disposition, as a "
        "`proposal` or `options`",
        "findings 2: `class` is blocking, operator or advisory, not 'nit'"]
    entries, found = faults("plan-reviewer", {"findings": [
        {"class": "advisory", "headline": "h", "body": "b"}]})
    assert (entries, found) == (
        [], ["handback.json holds no finding that needs a ruling"])
    entries, found = faults("plan-writer", {"questions": [
        {"headline": "Name the queue", "body": "b",
         "options": ["jobs", "work"]}]})
    assert found == []
    assert entries == [{"kind": "decision", "headline": "Name the queue",
                        "body": "b", "options": ["jobs", "work"]}]


def test_existing_phased_plan_enters_at_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        assert loop.spawned[0][0] == "plan-reviewer"


def test_writer_blocked_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(
            slice_dir,
            [("plan-writer", {"outcome": "blocked", "summary": "no repo"})])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"


def test_go_without_verdict_on_file_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)

        def eat_verdict(loop):
            (slice_dir / "plan_review_result_r1.json").unlink()

        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO + (eat_verdict,)])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "without the review on file" in bail["details"]


def test_go_with_unparseable_plan_bails():
    """A GO whose plan is not a drivable phase queue must not exit 0 — the
    run loop's preflight would reject it later and colder."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        # the writer reports done but leaves the seeded header (no phases)
        w_no_phases = ("plan-writer", {"outcome": "done", "summary": "done"})
        loop = ScriptedLoop(slice_dir, [w_no_phases, R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        assert "phases" in bail["details"]


def test_rerun_after_done_stays_done():
    """Post-GO corrections are the session's own plan edits — a rerun of a
    completed loop spawns nothing and exits 0."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        assert run_to_exit(loop) == 0
        loop2 = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop2) == 0
        assert not loop2.spawned


def test_missing_slice_md_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "099_test_slice"
        slice_dir.mkdir()
        (slice_dir / "plan.md").write_text(PLAN_HEADER)
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 2


def test_missing_plan_md_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "099_test_slice"
        slice_dir.mkdir()
        (slice_dir / "slice.md").write_text("# s\n")
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 2


class DirtyGitLoop(ScriptedLoop):
    """ScriptedLoop whose specs-repo status reports scripted porcelain -z
    output, exercising the real dirty-path parsing."""

    def __init__(self, slice_dir, script, porcelain=""):
        super().__init__(slice_dir, script)
        self.porcelain = porcelain

    def git(self, *args):
        if args[0] == "status":
            return self.porcelain
        return super().git(*args)


def test_dirty_slice_folder_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [],
                            porcelain=" M specs/099/notes.md\0")
        assert run_to_exit(loop) == 2


def test_loop_owned_files_pass_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        porcelain = ("?? specs/099/plan_log.txt\0"
                     "?? specs/099/plan_state.json\0"
                     "?? specs/099/plan_bailout.json\0"
                     "?? specs/099/plan_debrief.json\0")
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO], porcelain=porcelain)
        assert run_to_exit(loop) == 0


def test_the_rendered_report_passes_preflight_and_the_store_does_not():
    """close-out.md is the loop's own render, left modified by an exit that
    commits nothing — the rerun after a questions exit must not refuse on
    it. The store is an agent's commit: left uncommitted, it is caught."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                            porcelain=" M specs/099/close-out.md\0")
        assert run_to_exit(loop) == 0
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [],
                            porcelain=" M specs/099/close-out.json\0")
        assert run_to_exit(loop) == 2


def test_dirty_paths_parse_spaces_and_renames():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        porcelain = ("R  specs/099/new name.md\0specs/099/old.md\0"
                     " M specs/099/plan_log.txt\0"
                     "?? specs/099/a file.md\0")
        loop = DirtyGitLoop(slice_dir, [], porcelain=porcelain)
        dirty = loop._slice_dirty_paths()
        assert dirty == ["specs/099/new name.md", "specs/099/a file.md"]


def test_the_loops_lock_is_not_uncommitted_work():
    """plan.lock stays in the slice folder, emptied, once a loop lets it go
    — untracked, and the loop's own, so the rerun does not refuse on it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                            porcelain="?? specs/099/plan.lock\0")
        assert loop._slice_dirty_paths() == []
        assert run_to_exit(loop) == 0


# -- one plan loop per slice --------------------------------------------------
#
# A project's environments share the spec repo's mount, so the flock on
# plan.lock reaches across them where `ps` does not. A second loop is refused
# before it reads or writes anything, naming the holder from the lock's note.

@contextlib.contextmanager
def environment_id(value):
    """The pod's KUBECODER_ENVIRONMENT_ID for the block; None unsets it."""
    saved = os.environ.pop("KUBECODER_ENVIRONMENT_ID", None)
    if value is not None:
        os.environ["KUBECODER_ENVIRONMENT_ID"] = value
    try:
        yield
    finally:
        os.environ.pop("KUBECODER_ENVIRONMENT_ID", None)
        if saved is not None:
            os.environ["KUBECODER_ENVIRONMENT_ID"] = saved


def held_by(slice_dir, name, environment):
    """`name` in the slice folder, held as a live loop in `environment`
    holds it — a SliceLock of its own, beside the loop under test."""
    lock = run_loop.SliceLock(slice_dir / name)
    with environment_id(environment):
        assert lock.acquire() is None
    return lock


def folder_bytes(slice_dir):
    return {p.name: p.read_bytes() for p in slice_dir.iterdir()
            if p.is_file() and not p.name.endswith(".lock")}


def test_a_second_plan_loop_on_the_slice_is_refused_naming_the_holder():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        # what the first loop has written so far
        (slice_dir / "plan_state.json").write_text('{"phase": "writing"}\n')
        (slice_dir / "plan_log.txt").write_text("[03:00:00] the first loop\n")
        before = folder_bytes(slice_dir)
        first = held_by(slice_dir, "plan.lock", "env-a")
        try:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(loop) == 2
            text = err.getvalue()
            assert "another plan loop is running this slice" in text
            assert "  environment: env-a" in text
            assert f"  host: {run_loop.socket.gethostname()}" in text
            assert f"  pid: {os.getpid()}" in text
            assert "  heartbeat: " in text
            assert "another environment" in text
            # nothing read, dispatched or written
            assert not loop.spawned and not loop.git_calls
            assert folder_bytes(slice_dir) == before
            assert run_loop.lock_held(slice_dir / "plan.lock")
        finally:
            first.release()


def test_a_plan_loop_under_a_live_run_is_refused_and_lets_its_lock_go():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        before = folder_bytes(slice_dir)
        run = held_by(slice_dir, "run.lock", "env-b")
        try:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(loop) == 2
            text = err.getvalue()
            assert f"{slice_dir / 'run.lock'} is held — a run loop is " \
                   "running this slice" in text
            assert "  environment: env-b" in text
            assert "rewrites the queue it is executing" in text
            assert not loop.spawned and not loop.git_calls
            assert folder_bytes(slice_dir) == before
            assert not run_loop.lock_held(slice_dir / "plan.lock")
        finally:
            run.release()
        # the run over, the loop walks in
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0


def test_the_plan_loop_records_its_driver_and_lets_the_lock_go_at_every_exit():
    """plan_state.json says where the loop runs, on every run, and the lock
    is held for the whole run and free after it — whatever the exit. The
    loop only probes run.lock: it never creates it."""
    def look(loop):
        seen.append((run_loop.lock_held(slice_dir / "plan.lock"),
                     load_state(slice_dir)["driver"]))
        write_phases(loop)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []
        with environment_id("env-a"):
            loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], look), R_GO])
            assert run_to_exit(loop) == 0
        driver = load_state(slice_dir)["driver"]
        assert seen == [(True, driver)]
        assert driver == {"environment": "env-a",
                          "host": run_loop.socket.gethostname(),
                          "pid": os.getpid(), "started": driver["started"]}
        assert not run_loop.lock_held(slice_dir / "plan.lock")
        assert (slice_dir / "plan.lock").read_text() == ""
        assert not (slice_dir / "run.lock").exists()

    def interrupt(loop):
        raise KeyboardInterrupt

    blocked = ("plan-writer", {"outcome": "blocked", "summary": "no"})
    for script, code in [([W_Q], 4), ([blocked], 3),
                         ([(*W_DONE[:2], interrupt)], 130)]:
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, script)
            with contextlib.redirect_stderr(io.StringIO()), \
                    environment_id(None):
                assert run_to_exit(loop) == code
            assert not run_loop.lock_held(slice_dir / "plan.lock"), code
            assert (slice_dir / "plan.lock").read_text() == "", code
            assert load_state(slice_dir)["driver"]["environment"] is None

    # a rerun's driver replaces the one before it
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stderr(io.StringIO()), \
                environment_id("env-a"):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        first = load_state(slice_dir)["driver"]
        with environment_id("env-b"):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        rerun = load_state(slice_dir)["driver"]
        assert first["environment"] == "env-a"
        assert rerun["environment"] == "env-b"
        assert rerun["started"] != first["started"]


def status_lines(slice_dir):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        plan_loop.cmd_status(type("Args", (), {"slice_dir": str(slice_dir)})())
    return out.getvalue().splitlines()


def test_status_names_the_driver_and_whether_it_runs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stderr(io.StringIO()), \
                environment_id("env-a"):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        driver = load_state(slice_dir)["driver"]
        named = (f"driver: env env-a  host {driver['host']}  "
                 f"pid {driver['pid']}  started {driver['started']}")
        assert status_lines(slice_dir)[1] == f"  {named} — not running"
        live = held_by(slice_dir, "plan.lock", "env-a")
        try:
            beat = run_loop.note_fields(
                (slice_dir / "plan.lock").read_text())["heartbeat"]
            assert status_lines(slice_dir)[1] == \
                f"  {named} — running, heartbeat {beat}"
        finally:
            live.release()
        # a plan_state.json from before the record
        state = load_state(slice_dir)
        del state["driver"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert status_lines(slice_dir)[1] == \
            "  driver: (not recorded) — not running"


def test_dispatch_passes_model_and_effort_explicitly():
    """Both planning dispatches carry the trim and the promoted MCP servers —
    `spawn_flags` is the run loop's, shared, so the planners spawn with
    fieldnotes and nothing else of the operator's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        calls = []
        home = Path(tmp) / "home"
        home.mkdir()
        (home / ".claude.json").write_text(json.dumps({"mcpServers": {
            "fieldnotes": {"type": "http", "url": "https://fn.invalid/mcp"},
            "youtrack": {"type": "http", "url": "https://yt.invalid/mcp"},
        }}))

        loop = PlanLoop(slice_dir)
        loop._assert_agents = lambda: None
        loop.git = lambda *args: ("" if args[0] == "status"
                                  else "/specs"
                                  if args == ("rev-parse", "--show-toplevel")
                                  else "sha123")
        loop.git_raw = loop.git

        def fake_session(prompt, cwd, timeout, agent=None, model=None,
                         effort=None, resume_session=None, extra_env=None,
                         flags=None, progress=None, on_session=None):
            calls.append((agent, model, effort, list(flags or ())))
            result = plan_loop.run_loop_result = type(
                "R", (), {"session_id": "sess-1", "result_text": "",
                          "is_error": False})()
            # write the verdict a real session would
            if agent == "plan-writer":
                write_phases(loop)
                (slice_dir / "plan_writer_result_r1.json").write_text(
                    '{"outcome": "done", "summary": "ok"}')
            else:
                (slice_dir / "plan_review_result_r1.json").write_text(
                    '{"outcome": "go", "summary": "ok"}')
            return 0, result

        original = plan_loop.run_kc_session
        original_home = run_loop._user_home
        plan_loop.run_kc_session = fake_session
        run_loop._user_home = lambda: home
        run_loop._PROMOTED_MCP.clear()
        try:
            code = run_to_exit(loop)
        finally:
            plan_loop.run_kc_session = original
            run_loop._user_home = original_home
            run_loop._PROMOTED_MCP.clear()
        assert code == 0
        promoted = home / run_loop.PROMOTED_MCP_FILE
        assert json.loads(promoted.read_text()) == {"mcpServers": {
            "fieldnotes": {"type": "http", "url": "https://fn.invalid/mcp"}}}
        trim = ["--disable-slash-commands", "--strict-mcp-config",
                "--disable-fleet-admin", "--mcp-config", str(promoted)]
        assert calls == [("plan-writer", "opus", "xhigh", trim),
                         ("plan-reviewer", "opus", "xhigh", trim)]


def test_dispatches_carry_the_change_discipline_pointer():
    """Every planning dispatch names the project's change-discipline doc
    (.aiworkflowrc's design_philosophy) — the planners bind plans to the
    same rules execution is held to (Triage #738: the plan roles were the
    only dispatches never told the doc exists)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        root = Path(tmp) / "repo"
        root.mkdir()
        (root / ".aiworkflowrc").write_text(
            'design_philosophy = "docs/conventions/change-discipline.md"\n')
        loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
        loop.repo_root = root
        assert run_to_exit(loop) == 4
        # the rerun's fix pass carries it too — all three prompt templates
        loop2 = ScriptedLoop(slice_dir, [W_DONE])
        loop2.repo_root = root
        assert run_to_exit(loop2) == 0
        doc = str(root / "docs/conventions/change-discipline.md")
        assert len(loop.prompts + loop2.prompts) == 3
        for role, prompt in loop.prompts + loop2.prompts:
            assert f"change-discipline doc is {doc}" in prompt, role


def test_no_design_philosophy_means_no_pointer_line():
    """No .aiworkflowrc (or none naming design_philosophy) degrades to no
    line — the plan loop reads the config for nothing else, and preflight
    owns validating it, so it must never die on it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        root = Path(tmp) / "repo"
        root.mkdir()  # no .aiworkflowrc at all
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        loop.repo_root = root
        assert run_to_exit(loop) == 0
        for role, prompt in loop.prompts:
            assert "change-discipline" not in prompt, role


# -- the exit-0 seed: Outstanding actions the plan already owes ---------------
#
# AIWF-14: a ruled push hold, and the criteria that wait on it, reached the
# report only when a completion consult happened to notice. The loop enters
# them itself at exit 0 — once, however often it reruns.

close_out = sys.modules[plan_loop.ReportError.__module__]

HOLD_SECTION = """
## Push holds

- ../HelmCharts — Ruling Q1: the chart bump rides the operator's own release.
"""


def criterion(vid, description, owed_after=None, **words):
    """A verification.json item; `words` its `owed_act`, `owed_how` and
    `owed_work`, by their names without the prefix."""
    item = {"id": vid, "area": "deploy", "description": description,
            "verdict": None, "rationale": "", "evidence": []}
    if owed_after is not None:
        item["owed_after"] = owed_after
    item.update({f"owed_{key}": text for key, text in words.items()})
    return item


def plans(holds, items):
    """A writer effect: the plan completed with `holds` as its `## Push
    holds` section, and verification.json holding `items`."""
    def effect(loop):
        loop.plan_path.write_text(PLAN_HEADER + holds + PHASE_BLOCK)
        (loop.slice_dir / "verification.json").write_text(
            json.dumps({"items": items}, indent=2) + "\n")
    return effect


def outstanding(slice_dir):
    """The actions part of `close_out.py list`."""
    view = close_out.list_view(slice_dir)
    return view.split("## decision")[0]


def entries_in_full(slice_dir):
    """Every entry in full, as `close_out.py show` prints it — the rendered
    report carries the ask alone; the body and the Provenance are the
    store's."""
    ids = [eid for eid, _ in close_out.live_entries(slice_dir, "action")]
    return close_out.show_view(slice_dir, ids)


def commits(loop):
    return [c for c in loop.git_calls if c[:1] == ("commit",)]


SEED_COMMIT = ("commit", "-m", "slice 099: seed close-out outstanding actions")


def test_a_push_hold_is_seeded_once_naming_the_criteria_owed_after_it():
    items = [criterion("V01", "The app serves the new route."),
             criterion("V02", "The dev cluster runs the new chart.",
                       owed_after="../HelmCharts"),
             criterion("V13", "Rolling back the chart restores the old "
                              "route without a manual step.",
                       owed_after="../HelmCharts/")]
    writer = ("plan-writer", {"outcome": "done", "summary": "written"},
              plans(HOLD_SECTION, items))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        report = slice_dir / "close-out.md"
        loop = ScriptedLoop(slice_dir, [writer, R_ISSUES])
        assert run_to_exit(loop) == 4
        assert "Push HelmCharts" not in close_out.list_view(slice_dir), "exit 0 only"
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]

        fix = ScriptedLoop(slice_dir, [writer])
        assert run_to_exit(fix) == 0
        assert outstanding(slice_dir) == (
            "## action\n"
            "A1 — Push HelmCharts by hand when its hold lifts\n"
            "    Consequence: until you push it, nothing HelmCharts deploys "
            "carries the slice, and V02, V13 stay unproven.\n")
        close_out.render_report(slice_dir)   # the run's render, which shows it
        text = report.read_text()
        assert ("**Proposal:** Push it when the hold lifts, then say so: the "
                "session settles V02, V13 after the push.") in " ".join(text.split())
        full = entries_in_full(slice_dir)
        assert ("`plan.md`'s `## Push holds` section holds `../HelmCharts`: "
                "Ruling Q1: the chart bump rides the operator's own "
                "release.") in full
        assert "stay open until the push lands" in full
        assert "- V02 — The dev cluster runs the new chart." in full
        assert "- V13 — Rolling back the chart" in full
        assert "V01" not in full
        assert ("**Provenance:** read — `plan.md`'s `## Push holds` and "
                "`verification.json`'s `owed_after`, seeded by the plan "
                "loop") in full
        assert ("add", str(slice_dir / "close-out.json")) in fix.git_calls
        assert commits(fix) == [SEED_COMMIT]
        log = (slice_dir / "plan_log.txt").read_text()
        assert "close-out A1: Push HelmCharts by hand when its hold lifts" in log

        # A rerun of the finished loop enters nothing twice, commits nothing.
        again = ScriptedLoop(slice_dir, [])
        assert run_to_exit(again) == 0
        close_out.render_report(slice_dir)
        assert report.read_text() == text
        assert not commits(again)


def test_a_github_hold_is_named_as_its_clone_without_cloning_it():
    """The run loop's push check names a `github:` target's repo by its
    scratch clone's directory; the seed names it the same, from the path
    alone — the plan loop never clones."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [])

        def no_clone(*args, **kwargs):
            raise AssertionError("the plan loop cloned")

        saved = plan_loop.github_target.ensure_clone
        plan_loop.github_target.ensure_clone = no_clone
        try:
            assert loop._held_repo_name("github:acme/Widget") == "Widget"
            assert loop._held_repo_name("github:acme/Widget.git") == "Widget"
        finally:
            plan_loop.github_target.ensure_clone = saved


def test_a_criterion_that_words_no_act_is_headed_by_what_it_is_owed_after():
    """As every plan completed before 0.10.178 has it: one action per
    `owed_after`, uncut; a held component names the code repo, as the run
    loop would."""
    long_wait = ("the operator rotates the Vault root token and re-runs the "
                 "cluster bootstrap by hand against the production estate")
    items = [criterion("V05", "Pods resolve the new internal zone.",
                       owed_after="the operator's DNS cutover"),
             criterion("V07", "The bootstrap reads the new token.",
                       owed_after=long_wait)]
    holds = "\n## Push holds\n\n- app — Ruling Q2: ships with the next tag.\n"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans(holds, items)), R_GO])
        loop.repo_root = Path(tmp) / "CodeRepo"
        assert run_to_exit(loop) == 0
        view = outstanding(slice_dir)
        assert view.startswith(
            "## action\n"
            "A1 — Push CodeRepo by hand when its hold lifts\n"
            "    Consequence: until you push it, nothing CodeRepo deploys "
            "carries the slice.\n"
            "A2 — Settle V05 after the operator's DNS cutover\n"
            "    Consequence: V05 stays unproven until then; the test phase "
            "does not settle it.\n"
            f"A3 — Settle V07 after {long_wait}\n"), view
        close_out.render_report(slice_dir)   # the run's render, which shows it
        text = (slice_dir / "close-out.md").read_text()
        assert "**Proposal:** Push it when the hold lifts.\n" in text
        full = entries_in_full(slice_dir)
        for vid in ("V05", "V07"):
            # the same on every owed-after action: the store's, not the page's
            proposal = (f"**Proposal:** When that has happened, say so: the session "
                        f"settles {vid} in verification.json.")
            assert proposal in full and proposal not in text
        # the page names the criterion by its area, with what it waits on in full
        assert "## Settle V05 (deploy) after the operator's DNS cutover\n" in text
        assert f"## Settle V07 (deploy) after {long_wait}\n" in text
        assert "- V05 — Pods resolve the new internal zone." in full
        assert "marks V05 owed after: the operator's DNS cutover." in full
        assert f"marks V07 owed after: {long_wait}." in full
        assert ("**Provenance:** read — `plan.md`'s `## Push holds`, seeded "
                "by the plan loop") in full
        assert commits(loop)[-1] == SEED_COMMIT
        # The rerun knows each by the criterion it settles.
        again = ScriptedLoop(slice_dir, [])
        again.repo_root = loop.repo_root
        assert run_to_exit(again) == 0
        close_out.render_report(slice_dir)
        assert (slice_dir / "close-out.md").read_text() == text


PHONE = "the update's install on the phone"
PHONE_ACT = "Install the app's next update on the phone, from the app itself"
PHONE_HOW = ("1. Rebuild `MyDownloads/Client` with no code change.\n"
             "2. Open the app on the phone and accept the update.\n\n"
             "It worked when the app opens again with the new build number. The app "
             "closing without an 'App installed' screen is no failure.")


def test_criteria_that_share_an_act_get_one_action_in_the_writers_words():
    """AIWF-326: the heading is the writer's `owed_act`, whole, the body its
    `owed_how`, and `settle` finds the action by its field."""
    items = [criterion("V01", "The update installs without a parse error.",
                       owed_after=PHONE, act=PHONE_ACT, how=PHONE_HOW),
             criterion("V02", "The list loads."),
             criterion("V03", "It installs at the first try.", owed_after=PHONE),
             criterion("V04", "No version needs the Jenkins APK.",
                       owed_after=f"`{PHONE}`")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans("", items)), R_GO])
        assert run_to_exit(loop) == 0
        assert loop.nudges == []
        assert outstanding(slice_dir) == (
            f"## action\nA1 — {PHONE_ACT}\n"
            "    Consequence: V01, V03, V04 stay unproven until then; the test "
            "phase does not settle them.\n")
        (entry,) = json.loads((slice_dir / "close-out.json").read_text())["entries"]
        assert entry["settles"] == ["V01", "V03", "V04"]
        assert "\n".join(entry["body"]) == (
            f"{PHONE_HOW}\n\nWhat has to hold once it is done:\n\n"
            "- V01 — The update installs without a parse error.\n"
            "- V03 — It installs at the first try.\n"
            "- V04 — No version needs the Jenkins APK.")
        assert entry["proposal"] == (
            "When that has happened, say so: the session settles V01, V03, V04 "
            "in verification.json.")
        close_out.render_report(slice_dir)
        text = (slice_dir / "close-out.md").read_text()
        assert f"## {PHONE_ACT}\n" in text and "**Settles:** V01, V03, V04\n" in text
        # what is the same on every such action stays off the page
        assert "say so: the session" not in text and "stay unproven" not in text
        for vid in ("V01", "V03"):
            close_out.settle_criterion(slice_dir, vid, "pass", ["installed"])
        assert close_out.live_ids(slice_dir) == {"A1"}
        close_out.settle_criterion(slice_dir, "V04", "pass", ["installed"])
        assert close_out.live_ids(slice_dir) == set()


def test_work_after_the_act_is_the_actions_proposal():
    """Saying the act has happened settles nothing where a measurement has to
    follow: the proposal names that work, and the rest is the word's."""
    trial = ("card: once production runs the slice, put the trial's five "
             "questions to it in fresh sessions and settle V02 with the counts")
    promote = {"owed_after": "the promotion", "act": "Promote the slice to production",
               "how": "Build `App/Promote-PRD` with the slice's last commit."}
    items = [criterion("V02", "Five answers of five are right.", **promote, work=trial),
             criterion("V03", "Production runs the slice.", owed_after="the promotion"),
             criterion("V05", "The chart rolls out in a minute.",
                       owed_after="../HelmCharts", work="card: time the rollout")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans(HOLD_SECTION, items)), R_GO])
        assert run_to_exit(loop) == 0
        assert loop.nudges == []
        hold, act = json.loads((slice_dir / "close-out.json").read_text())["entries"]
        assert (hold["settles"], act["settles"]) == (["V05"], ["V02", "V03"])
        assert hold["proposal"] == "Push it when the hold lifts. card: time the rollout."
        assert act["proposal"] == (
            f"{trial}. Your word that it has happened settles V03: the session "
            "writes it into verification.json.")
        # it asks for something of its own, so the page carries it
        close_out.render_report(slice_dir)
        assert f"**Proposal:** {act['proposal']}\n" in (
            slice_dir / "close-out.md").read_text()


def test_owed_faults_name_what_the_operator_is_not_told():
    ok = {"act": "Promote it", "how": "Run the job."}
    held = {"../HelmCharts"}
    for items, faults in (
            ([criterion("V01", "d")], []),
            ([criterion("V01", "d", "the promotion", **ok),
              criterion("V02", "d", "the promotion")], []),
            # word for word the same act said twice is one act
            ([criterion("V01", "d", "the promotion", **ok),
              criterion("V02", "d", "the promotion", **ok)], []),
            ([criterion("V01", "d", "../HelmCharts/", work="card: time it")], []),
            ([criterion("V01", "d", "the promotion"), criterion("V02", "d", "the promotion")],
             ["V01, V02, owed after `the promotion`: no `owed_act`",
              "V01, V02, owed after `the promotion`: no `owed_how`"]),
            ([criterion("V01", "d", "the promotion", **ok),
              criterion("V02", "d", "the promotion", act="Ship it")],
             ["V01, V02, owed after `the promotion`: 2 different `owed_act`s for one act"]),
            ([criterion("V01", "d", "../HelmCharts", act="Push it")],
             ["V01, owed after `../HelmCharts`: a held push, which the loop words, "
              "takes no `owed_act` or `owed_how`"]),
            ([criterion("V01", "d", act="Push it")], ["V01: `owed_act` without `owed_after`"]),
            ([criterion("V01", "d", "the promotion", **ok, work=["a", "b"])],
             ["V01: `owed_work` holds no text"])):
        assert plan_loop.owed_faults(items, held) == faults, items


def test_an_act_nobody_worded_goes_back_to_the_writer_once_and_never_bails():
    bare = [criterion("V05", "Pods resolve the zone.", owed_after="the DNS cutover")]
    worded = [criterion("V05", "Pods resolve the zone.", owed_after="the DNS cutover",
                        act="Switch the zone's DNS over", how="Apply `dns/`.")]
    for fixed, headline in ((worded, "Switch the zone's DNS over"),
                            (bare, "Settle V05 after the DNS cutover")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(
                slice_dir, [("plan-writer", {"outcome": "done"}, plans("", bare)), R_GO],
                nudge_effect=plans("", fixed))
            assert run_to_exit(loop) == 0
            ((role, prompt),) = loop.nudges
            assert role == "plan-writer"
            assert "- V05, owed after `the DNS cutover`: no `owed_act`\n" in prompt
            assert str(plan_loop.PLAN_TEMPLATE_DOC) in prompt
            assert plan_loop.PLAN_TEMPLATE_DOC.is_file()
            assert close_out.live_entries(slice_dir, "action") == [("A1", headline)]
            log = (slice_dir / "plan_log.txt").read_text()
            assert ("not worded after a nudge: V05" in log) == (fixed is bare)


def _reseed(slice_dir, items, holds=""):
    """A finished loop run again on a plan that holds `items` now."""
    plans(holds, items)(ScriptedLoop(slice_dir, []))
    again = ScriptedLoop(slice_dir, [])
    assert run_to_exit(again) == 0
    return again, json.loads((slice_dir / "close-out.json").read_text())["entries"]


def test_a_replan_brings_a_seeded_action_to_the_plans_words():
    cutover = {"owed_after": "the DNS cutover", "act": "Switch the zone's DNS over",
               "how": "Apply `dns/`."}
    v05 = criterion("V05", "Pods resolve the zone.", **cutover)
    v06 = criterion("V06", "The old zone is gone.", owed_after="the DNS cutover")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans("", [v05])), R_GO])
        assert run_to_exit(loop) == 0
        # a criterion more on the act: the same action settles it too
        again, (a1,) = _reseed(slice_dir, [v05, v06])
        assert commits(again) == [SEED_COMMIT]
        assert a1["settles"] == ["V05", "V06"] and "- V06 — The old zone" in a1["body"][-1]
        assert a1["notes"][-1]["by"] == "the plan loop"
        assert "settles — was: V05" in a1["notes"][-1]["text"]
        # the act reworded, with nobody's words on the entry: reworded there
        reworded = dict(v05, owed_act="Move the zone to the new DNS server")
        _, (a1,) = _reseed(slice_dir, [reworded, v06])
        assert a1["headline"] == "Move the zone to the new DNS server"
        # once somebody corrected it, their words stay while the criteria do
        close_out.amend_entry(slice_dir, "A1", amended_by="operator", note="clearer",
                              headline="Move the zone")
        again, (a1,) = _reseed(slice_dir, [v05, v06])
        assert a1["headline"] == "Move the zone" and not commits(again)
        # struck, it is not brought back; a criterion it does not settle is asked
        close_out.strike_entry(slice_dir, "A1", "moved", by="operator")
        again, entries = _reseed(slice_dir, [v05, v06])
        assert len(entries) == 1 and not commits(again)
        v07 = criterion("V07", "The TTL is an hour.", owed_after="the DNS cutover")
        _, (a1, a2) = _reseed(slice_dir, [v05, v06, v07])
        assert a1["strike"]["reason"] == "moved" and a2["settles"] == ["V07"]


def test_actions_seeded_before_the_field_are_joined_not_doubled():
    """A store of a plugin before 0.10.178, planned again: its one action per
    criterion becomes the one per act, and one somebody wrote on stays."""
    words = {"act": "Switch the zone's DNS over", "how": "Apply `dns/`."}
    items = [criterion("V05", "a", "the DNS cutover", **words),
             criterion("V06", "b", "the DNS cutover"),
             criterion("V07", "c", "the DNS cutover")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans("", [])), R_GO])
        assert run_to_exit(loop) == 0
        for vid in ("V05", "V06", "V07"):
            close_out.append_entry(
                slice_dir, "action", f"Settle {vid} after the DNS cutover", f"{vid} — d",
                consequence=f"{vid} stays unproven until then; the test phase does not "
                            "settle it.",
                provenance="read — `verification.json`'s `owed_after`, seeded by the "
                           "plan loop",
                proposal=f"When that has happened, say so: the session settles {vid} in "
                         "verification.json.")
        close_out.add_note(slice_dir, "A3", "plan-writer", "the TTL is what takes long")
        _, (a1, a2, a3) = _reseed(slice_dir, items)
        assert a1["headline"] == words["act"] and a1["settles"] == ["V05", "V06", "V07"]
        assert a2["strike"]["reason"] == "the same act as A1, which settles its criteria"
        assert a3["strike"] is None
        again, entries = _reseed(slice_dir, items)
        assert entries == [a1, a2, a3] and not commits(again)


def test_two_holds_of_one_repo_are_one_push():
    holds = ("\n## Push holds\n\n- app — Ruling Q2: ships with the next tag.\n"
             "- web — Ruling Q3: after the app.\n")
    items = [criterion("V01", "The app runs.", owed_after="app"),
             criterion("V02", "The site runs.", owed_after="web")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans(holds, items)), R_GO])
        loop.repo_root = Path(tmp) / "CodeRepo"
        assert run_to_exit(loop) == 0
        (entry,) = json.loads((slice_dir / "close-out.json").read_text())["entries"]
        assert entry["headline"] == "Push CodeRepo by hand when its hold lifts"
        assert entry["settles"] == ["V01", "V02"]
        body = "\n".join(entry["body"])
        assert "holds `app`: Ruling Q2" in body and "holds `web`: Ruling Q3" in body


def test_no_hold_and_nothing_owed_leaves_the_report_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []

        def writer_effect(loop):
            seen.append((slice_dir / "close-out.json").read_text())
            plans("", [criterion("V01", "The app serves the new route.")])(loop)

        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         writer_effect), R_GO])
        assert run_to_exit(loop) == 0
        assert (slice_dir / "close-out.json").read_text() == seen[0]
        assert not (slice_dir / "close-out.md").exists()
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]


def test_a_struck_entry_with_the_seeded_headline_is_not_entered_again():
    """Striking is how the operator or the completion consult settled it —
    a replan must not bring it back."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        close_out.append_entry(
            slice_dir, "Outstanding actions",
            "Push HelmCharts by hand when its hold lifts", "pushed",
            consequence="none", provenance="read")
        close_out.strike_entry(slice_dir, "A1", "pushed 2026-09-20",
                               by="operator")
        before = (slice_dir / "close-out.json").read_text()
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done"},
             plans(HOLD_SECTION, [criterion("V02", "Runs the new chart.",
                                            owed_after="../HelmCharts")])),
            R_GO])
        assert run_to_exit(loop) == 0
        assert (slice_dir / "close-out.json").read_text() == before
        assert not commits(loop)
        log = (slice_dir / "plan_log.txt").read_text()
        assert "close-out A1 already holds: Push HelmCharts" in log


def test_a_report_that_refuses_the_seed_is_logged_not_a_failed_plan():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "close-out.json").write_text("{ not json\n")
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done"}, plans(HOLD_SECTION, [])),
            R_GO])
        assert run_to_exit(loop) == 0
        assert not commits(loop)
        log = (slice_dir / "plan_log.txt").read_text()
        assert "close-out entry not written (" in log
        assert "is not valid JSON" in log


def test_the_seed_commits_on_the_base_branch_only():
    """The seed writes into the shared tree like every other commit of the
    loop's: a tree moved off the base bails before anything is appended."""
    def moves_the_tree(loop):
        loop.branch = "phase/191-P3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done"}, plans(HOLD_SECTION, [])),
            R_GO + (moves_the_tree,)])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on phase/191-P3, not main" in bail["details"]
        assert "Push HelmCharts" not in close_out.list_view(slice_dir)
        # Back on base, the rerun (phase done) seeds it.
        rerun = ScriptedLoop(slice_dir, [])
        assert run_to_exit(rerun) == 0
        assert "A1 — Push HelmCharts by hand" in close_out.list_view(slice_dir)
        assert commits(rerun) == [SEED_COMMIT]


# -- the shared spec tree ----------------------------------------------------
#
# The loop runs IN the spec repo, one working tree shared with every parallel
# session — other plan loops, run loops, the operator's own. Everything this
# loop writes (plan.md, verification.json, close-out.md)
# lands on whatever branch that tree is on.

def test_the_loop_records_the_branch_it_started_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        loop.branch = "trunk"
        assert run_to_exit(loop) == 0
        assert load_state(slice_dir)["base"] == "trunk"


def test_a_phase_branch_is_never_recorded_as_the_base():
    """A run loop left it there when it bailed; planning onto it would
    commit this slice's plan into another slice's work."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [])
        loop.branch = "phase/191-P3"
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "phase/191-P3, a phase branch" in bail["details"]
        assert not loop.spawned
        assert load_state(slice_dir)["base"] is None


def test_a_tree_moved_off_the_base_bails_before_the_next_dispatch():
    def moves_the_tree(loop):
        write_phases(loop)
        loop.branch = "phase/191-P3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(
            slice_dir, [("plan-writer", {"outcome": "done",
                                         "summary": "written"},
                         moves_the_tree), R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on phase/191-P3, not main" in bail["details"]
        assert [s[0] for s in loop.spawned] == ["plan-writer"]


# -- the installed-plugin and verification-key guards -----------------------

OURS = run_loop.plugin_version()


class installed:
    """installed_plugins.json in `tmp`, naming `version` for this plugin
    (None: no entry for it) beside a kubecoder install holding `skills`,
    with the loop's guard pointed at it for the `with` block. `set` rewrites
    it — the marketplace updating mid-run."""

    def __init__(self, tmp, version, skills=()):
        self.path = Path(tmp) / "installed_plugins.json"
        self.install = Path(tmp) / "cache" / "aiworkflow" / "dev"
        self.kubecoder = Path(tmp) / "cache" / "kubecoder-config" / "0.8"
        for name in skills:
            (self.kubecoder / "skills" / name).mkdir(parents=True)
            (self.kubecoder / "skills" / name / "SKILL.md").write_text(name)
        self.set(version)

    def set(self, version):
        plugins = {"kubecoder@kubecoder-config": [
            {"scope": "user", "installPath": str(self.kubecoder),
             "version": "0.8"}]}
        if version is not None:
            plugins["dev@aiworkflow"] = [{
                "scope": "user", "version": version,
                "installPath": str(self.install / version)}]
        self.path.write_text(json.dumps({"version": 2, "plugins": plugins}))

    def __enter__(self):
        self.saved = run_loop.INSTALLED_PLUGINS
        run_loop.INSTALLED_PLUGINS = self.path
        return self

    def __exit__(self, *exc):
        run_loop.INSTALLED_PLUGINS = self.saved
        return False


def test_a_plugin_version_mismatch_bails_before_the_first_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, "0.0.1") as inst:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            assert run_to_exit(loop) == 3
            assert not loop.spawned
            bail = json.loads((slice_dir / "plan_bailout.json").read_text())
            assert bail["reason"] == "plugin_version"
            assert f"runs plugin {OURS}" in bail["details"]
            assert "installed plugin is 0.0.1" in bail["details"]
            assert str(inst.install / "0.0.1" / "tools" / "plan_loop.py") \
                in bail["details"]
            assert "plan_state.json" in bail["details"]

            inst.set(OURS)
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            assert run_to_exit(loop) == 0, "the relaunch picks the run up"


def test_the_first_pass_carries_no_why_a_stop_before_it_left():
    """A bail before the loop's first pass leaves its line waiting; the
    first pass opens no repeat round, so its step takes it off and carries
    none."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, "0.0.1") as inst:
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 3
            assert load_state(slice_dir)["why_next"] == \
                "Resumed after the loop stopped: plugin version"
            inst.set(OURS)
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        state = load_state(slice_dir)
        assert [s["code"] for s in state["progress"]] == ["ground", "write",
                                                          "review"]
        assert [s.get("why") for s in state["progress"]] == [None] * 3
        assert "why_next" not in state


def test_a_plugin_dir_run_passes_the_version_guard_and_says_so_once():
    """From a checkout (`--plugin-dir`), agents of the installed version are
    the run's premise: the plan loop goes on, with one line in its log."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        saved = run_loop.PLUGINS_HOME
        run_loop.PLUGINS_HOME = Path(tmp) / "plugins-home"
        try:
            with installed(tmp, "0.0.1"):
                loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
                assert run_to_exit(loop) == 0
        finally:
            run_loop.PLUGINS_HOME = saved
        said = [line for line in
                (slice_dir / "plan_log.txt").read_text().splitlines()
                if "[plugin]" in line]
        assert len(said) == 1, said
        assert f"runs plugin {OURS} from a checkout" in said[0]
        assert "load the installed 0.0.1" in said[0]


def test_the_relaunch_after_a_plugin_version_bail_needs_no_hand_cleanup():
    """The bail leaves plan_bailout.json, plan_state.json, plan_log.txt and
    the let-go plan.lock untracked in the slice folder; the relaunch from
    the installed path starts on them as they are — the real cleanliness
    parse passes the loop's own files — and clears the stale bail record
    itself."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, "0.0.1") as inst:
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 3
            left = sorted(p.name for p in slice_dir.iterdir()
                          if p.name in plan_loop.LOOP_OWNED_FILES)
            assert left == ["plan.lock", "plan_bailout.json",
                            "plan_log.txt", "plan_state.json"]

            inst.set(OURS)
            porcelain = "".join(f"?? specs/099/{name}\0" for name in left)
            loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                                porcelain=porcelain)
            assert run_to_exit(loop) == 0
            assert [s[0] for s in loop.spawned] == ["plan-writer",
                                                    "plan-reviewer"]
            assert not (slice_dir / "plan_bailout.json").exists()


def test_a_matching_or_unknown_installed_plugin_proceeds():
    for version in (OURS, None, "absent"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            with installed(tmp, version) as inst:
                if version == "absent":
                    inst.path.unlink()
                loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
                assert run_to_exit(loop) == 0, version


def install_mid_writer(writes_verdict):
    """Run the real _spawn with a writer session that updates the installed
    plugin; return (sessions run, the bail)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        sessions = []
        loop = PlanLoop(slice_dir)
        loop._assert_agents = lambda: None
        loop.git = lambda *args: (
            "" if args[0] == "status"
            else "/specs" if args == ("rev-parse", "--show-toplevel")
            else "sha123")
        loop.git_raw = loop.git
        with installed(tmp, OURS) as inst:

            def fake_session(prompt, cwd, timeout, agent=None, model=None,
                             effort=None, resume_session=None, extra_env=None,
                             flags=None, progress=None, on_session=None):
                sessions.append((agent, resume_session))
                write_phases(loop)
                if writes_verdict:
                    (slice_dir / "plan_writer_result_r1.json").write_text(
                        '{"outcome": "done", "summary": "ok"}')
                inst.set("9.9.9")
                return 0, type("R", (), {"session_id": "sess-1",
                                         "result_text": "",
                                         "is_error": False})()

            original = plan_loop.run_kc_session
            plan_loop.run_kc_session = fake_session
            try:
                assert run_to_exit(loop) == 3
            finally:
                plan_loop.run_kc_session = original
        return sessions, json.loads(
            (slice_dir / "plan_bailout.json").read_text())


def test_an_install_mid_run_bails_before_the_next_dispatch_or_nudge():
    """The real _spawn: the writer's pass updates the installed plugin, so
    the reviewer's dispatch — or, when the writer left no verdict, the
    verdict nudge — never goes out."""
    for writes_verdict in (True, False):
        sessions, bail = install_mid_writer(writes_verdict)
        assert sessions == [("plan-writer", None)], writes_verdict
        assert bail["reason"] == "plugin_version"
        assert "installed plugin is 9.9.9" in bail["details"]


# -- the skills the slice names (AIWF-56) -------------------------------------

def test_a_skill_the_slice_names_reaches_the_planners():
    """The planners have no Skill tool either: a skill slice.md or plan.md
    names is handed over as its installed file — both writer passes and the
    review — a blank line closing the list before the close-out line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "slice.md").write_text(
            "# test slice\n\nThe Jenkinsfile follows "
            "`kubecoder:jenkins-pipelines`; mind `origin:main`.\n")
        with installed(tmp, OURS, skills=("jenkins-pipelines",)) as inst:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
            assert run_to_exit(loop) == 4
            loop2 = ScriptedLoop(slice_dir, [W_DONE])
            assert run_to_exit(loop2) == 0
        skill = inst.kubecoder / "skills" / "jenkins-pipelines" / "SKILL.md"
        line = ("\nSkills this slice names. This session has no Skill tool: "
                "each skill is the\nfile named here — read it before the "
                "work it governs.\n"
                f"- `kubecoder:jenkins-pipelines`: {skill}\n\n"
                "The slice's close-out report is ")
        prompts = loop.prompts + loop2.prompts
        assert [role for role, _ in prompts] == [
            "plan-writer", "plan-reviewer", "plan-writer"]
        for role, prompt in prompts:
            assert prompt.count(line) == 1, role
        log = (slice_dir / "plan_log.txt").read_text()
        for label in ("[plan-writer r1]", "[plan-reviewer r1]",
                      "[plan-writer r2]"):
            assert f"{label} skills named — kubecoder:jenkins-pipelines\n" \
                in log, label


def test_a_slice_naming_no_skill_dispatches_the_planners_as_before():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, OURS, skills=("jenkins-pipelines",)):
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            assert run_to_exit(loop) == 0
        for role, prompt in loop.prompts:
            assert "Skills this slice names" not in prompt, role
        assert "skills named" not in (slice_dir / "plan_log.txt").read_text()


def writes_items(*items):
    def effect(loop):
        write_phases(loop)
        (loop.slice_dir / "verification.json").write_text(
            json.dumps({"items": list(items)}))
    return effect


def test_an_unknown_verification_key_bails():
    """Before the next dispatch, and before the exit-0 seed reads the file
    when the last pass wrote it."""
    unknown = dict(criterion("V02", "it works"), surprise=1)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done", "summary": "w"},
             writes_items(criterion("V01", "fine"), unknown)), R_GO])
        assert run_to_exit(loop) == 3
        assert [s[0] for s in loop.spawned] == ["plan-writer"]
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "V02 `surprise`" in bail["details"]
        assert "V01" not in bail["details"]

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            W_DONE, (*R_GO, writes_items(unknown))])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "V02 `surprise`" in bail["details"]
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]


def test_the_full_verification_schema_proceeds():
    item = criterion("V01", "it works", owed_after="the promotion",
                     act="Promote it", how="Run the job.", work="card: measure it")
    assert set(item) == run_loop.VERIFICATION_ITEM_KEYS
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done", "summary": "w"},
             writes_items(item)), R_GO])
        assert run_to_exit(loop) == 0


# -- the GO check's tool scan (AIWF-24) -----------------------------------------

def tool_plan(tmp, *rulings):
    """A GO'd plan whose one phase targets a repo (by absolute path) whose
    manifest calls `aac-tools`, a tool the stubbed pod does not run."""
    deploy = Path(tmp) / "Deploy"
    (deploy / ".kubecoder").mkdir(parents=True)
    (deploy / ".kubecoder" / "project.yaml").write_text(
        "projects:\n  - name: root\n    test: cexec aac-tools check\n")
    block = PHASE_BLOCK.replace("Target: app", f"Target: {deploy}")
    ruled = ("\n## Driver rulings\n\n" + "".join(f"- {r}\n" for r in rulings)
             if rulings else "")

    def write(loop):
        loop.plan_path.write_text(PLAN_HEADER + ruled + block)
        (loop.slice_dir / "verification.json").write_text('{"items": []}\n')

    return ("plan-writer", {"outcome": "done", "summary": "written"}, write)


def test_go_with_a_target_calling_a_missing_tool_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [tool_plan(tmp), R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_tools"
        assert "- aac-tools — called by Deploy/.kubecoder/project.yaml" \
            in bail["details"]
        assert "rerun the plan loop once the environment runs them" \
            in bail["details"]


def test_go_takes_a_merge_ruling_for_no_repos_waiver():
    """A `merge P<id>` ruling names a phase, not a target: the GO check's
    tool scan passes it by, and the missing tool still bails."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [tool_plan(tmp, "merge P1 — ship it"),
                                        R_GO])
        seen = []
        real = run_loop.tools_check

        def tools_check(roots, rulings, *a, **kw):
            seen.append([r.kind for r, _ in rulings])
            return real(roots, rulings, *a, **kw)

        run_loop.tools_check = tools_check
        try:
            assert run_to_exit(loop) == 3
        finally:
            run_loop.tools_check = real
        assert seen == [[]]
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_tools"


def test_go_proceeds_past_a_repo_the_rulings_waive_whole():
    with tempfile.TemporaryDirectory() as tmp:
        deploy = Path(tmp) / "Deploy"
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [tool_plan(
            tmp, f"gate {deploy} — none — no aac-tools here",
            f"accept {deploy} lint — no aac-tools here",
            f"accept {deploy} build — no aac-tools here"), R_GO])
        saved = run_loop.load_project_dirs
        run_loop.load_project_dirs = lambda cwd: {"root": Path(cwd)}
        try:
            assert run_to_exit(loop) == 0
        finally:
            run_loop.load_project_dirs = saved


# -- the GO check's service scan (AIWF-38) --------------------------------------

def service_plan(tmp, *rulings):
    """`tool_plan`'s GO'd plan, its target repo calling no tool but
    declaring `postgres` and `s3storage` in its environment config —
    services the stubbed pod does not run."""
    step = tool_plan(tmp, *rulings)
    kubecoder = Path(tmp) / "Deploy" / ".kubecoder"
    (kubecoder / "project.yaml").write_text("projects: []\n")
    (kubecoder / "config.yaml").write_text(
        "services:\n  - postgres\n  - use: s3storage\n    expose: [9000]\n")
    return step


def test_go_with_a_sibling_declaring_unrun_services_proceeds_without_asking():
    """Another repo's config declares services for its own workspace, and
    nothing says which its gates use: not read at GO — no warning, kc not
    asked — and the run loop names them to the fix round of a red gate
    there (AIWF-75, AIWF-131, AIWF-133)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(tmp), R_GO])
        asked = []
        with patched(run_loop,
                     running_services=lambda: asked.append(1) or set()):
            assert run_to_exit(loop) == 0
        assert not (slice_dir / "plan_bailout.json").exists()
        assert asked == []
        assert "services not held" \
            not in (slice_dir / "plan_log.txt").read_text()


def host_with_services(loop, tmp):
    """Point the loop at a host repo whose environment config declares
    `postgres`, a service the stubbed pod does not run."""
    root = Path(tmp) / "repo"
    (root / ".kubecoder").mkdir(parents=True)
    (root / ".kubecoder" / "config.yaml").write_text("services:\n  - postgres\n")
    loop.repo_root = root


def host_plan(*rulings):
    """A GO'd plan whose one phase targets the host's `app`, with
    `rulings` under `## Driver rulings`."""
    ruled = ("\n## Driver rulings\n\n" + "".join(f"- {r}\n" for r in rulings)
             if rulings else "")

    def write(loop):
        loop.plan_path.write_text(PLAN_HEADER + ruled + PHASE_BLOCK)
        (loop.slice_dir / "verification.json").write_text('{"items": []}\n')

    return ("plan-writer", {"outcome": "done", "summary": "written"}, write)


def test_go_with_a_host_declaring_a_missing_service_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [host_plan(), R_GO])
        host_with_services(loop, tmp)
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_services"
        assert "- postgres — declared by repo/.kubecoder/config.yaml" \
            in bail["details"]
        assert "`kc env restart` applies it" in bail["details"]
        assert "rerun the plan loop once the environment runs them" \
            in bail["details"]


def test_go_proceeds_past_a_service_repo_the_rulings_waive_whole():
    # a waived sibling is not warned about: nothing runs its suites
    with tempfile.TemporaryDirectory() as tmp:
        deploy = Path(tmp) / "Deploy"
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(
            tmp, f"gate {deploy} — none — no postgres here",
            f"accept {deploy} lint — no postgres here",
            f"accept {deploy} build — no postgres here"), R_GO])
        saved = run_loop.load_project_dirs
        run_loop.load_project_dirs = lambda cwd: {"root": Path(cwd)}
        try:
            assert run_to_exit(loop) == 0
        finally:
            run_loop.load_project_dirs = saved
        assert "services not held" \
            not in (slice_dir / "plan_log.txt").read_text()
    # a waived host is not held; one verb left unwaived still holds it
    waivers = ("gate app — none — no postgres here",
               "accept app lint — no postgres here",
               "accept app build — no postgres here")
    for rulings, code in ((waivers, 0), (waivers[:2], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [host_plan(*rulings), R_GO])
            host_with_services(loop, tmp)
            saved = run_loop.load_project_dirs
            run_loop.load_project_dirs = lambda cwd: {"app": Path(cwd)}
            try:
                assert run_to_exit(loop) == code, rulings
            finally:
                run_loop.load_project_dirs = saved


# -- the GO check's secret scan (AIWF-331) --------------------------------------

SECRETS_CONFIG = """\
secrets:
  # a comment: not a name
  PLAN_LOOP_TEST_KEY: some-catalog-key  # a comment after

  "PLAN_LOOP_TEST_TOKEN": 'other-key'
secretFiles:
  - vault-password
  - "ssh.key"  # quoted
tools:
  - use: python
env:
  - name: PLAN_LOOP_TEST_PLAIN
    value: x
"""


def test_the_config_scan_reads_the_secrets_by_variable_and_by_file():
    assert plan_loop.config_secrets(SECRETS_CONFIG) == (
        {"PLAN_LOOP_TEST_KEY", "PLAN_LOOP_TEST_TOKEN"},
        {"vault-password", "ssh.key"})
    assert plan_loop.config_secrets("services:\n  - postgres\n") == (set(), set())
    assert plan_loop.config_secrets("") == (set(), set())


@contextlib.contextmanager
def pod_secrets(tmp, *files, **variables):
    """A pod that has `variables` set and `files` under its secrets folder,
    and none of SECRETS_CONFIG's others."""
    folder = Path(tmp) / "run-secrets"
    folder.mkdir()
    for name in files:
        (folder / name).write_text("the value of a file")
    saved = dict(os.environ)
    for name in plan_loop.config_secrets(SECRETS_CONFIG)[0]:
        os.environ.pop(name, None)
    os.environ.update(variables)
    try:
        with patched(plan_loop, SECRET_FILES_DIR=folder):
            yield folder
    finally:
        os.environ.clear()
        os.environ.update(saved)


def host_with_secrets(loop, tmp):
    root = Path(tmp) / "repo"
    (root / ".kubecoder").mkdir(parents=True)
    (root / ".kubecoder" / "config.yaml").write_text(SECRETS_CONFIG)
    loop.repo_root = root


def test_go_with_a_declared_secret_the_pod_lacks_bails_and_shows_no_value():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [host_plan(), R_GO])
        host_with_secrets(loop, tmp)
        with pod_secrets(tmp, "vault-password",
                         PLAN_LOOP_TEST_KEY="the value of a variable") as folder:
            assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_secrets"
        assert "- PLAN_LOOP_TEST_TOKEN — declared under `secrets:`" \
            in bail["details"]
        assert f"- {folder}/ssh.key — declared under `secretFiles:`" \
            in bail["details"]
        # what the pod has is not named as missing
        assert "PLAN_LOOP_TEST_KEY" not in bail["details"]
        assert "vault-password" not in bail["details"]
        assert "`kc env restart` applies them" in bail["details"]
        assert "rerun the plan loop once the environment has them" \
            in bail["details"]
        for written in slice_dir.rglob("*"):
            assert not written.is_file() \
                or "the value of a" not in written.read_text()


def test_go_proceeds_with_every_declared_secret_there():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [host_plan(), R_GO])
        host_with_secrets(loop, tmp)
        # an empty value is set: a restart would not fill it
        with pod_secrets(tmp, "vault-password", "ssh.key",
                         PLAN_LOOP_TEST_KEY="v", PLAN_LOOP_TEST_TOKEN=""):
            assert run_to_exit(loop) == 0
        assert not (slice_dir / "plan_bailout.json").exists()


def test_go_holds_the_hosts_secrets_whatever_the_plan_targets():
    """A phase in a deploy repo may need the secret the host declares; the
    secrets a sibling declares are its own workspace's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(tmp), R_GO])
        host_with_secrets(loop, tmp)
        with pod_secrets(tmp):
            assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_secrets"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(tmp), R_GO])
        (Path(tmp) / "Deploy" / ".kubecoder" / "config.yaml").write_text(
            SECRETS_CONFIG)
        with pod_secrets(tmp):
            assert run_to_exit(loop) == 0


def test_go_proceeds_past_the_secrets_of_a_host_the_rulings_waive_whole():
    waivers = ("gate app — none — no keys here",
               "accept app lint — no keys here",
               "accept app build — no keys here")
    for rulings, code in ((waivers, 0), (waivers[:2], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [host_plan(*rulings), R_GO])
            host_with_secrets(loop, tmp)
            with pod_secrets(tmp), patched(
                    run_loop, load_project_dirs=lambda cwd: {"app": Path(cwd)}):
                assert run_to_exit(loop) == code


# -- a plan cites no scratch clone (AIWF-162) -----------------------------------
#
# A scratch clone is this environment's, and the run may start in another: a
# plan cites another repository as `github:<owner>/<Repo>`.

def test_scratch_citations_finds_both_marks_by_line():
    plan = "\n".join([
        "# Slice 099 — plan",
        "",
        "Clone at /work/scratch/Widget.",
        "",
        "### P1 — First",
        "",
        "Target: ../scratch/Widget",
        "  - reads ../scratch/Widget/setup.py",
        "Not a mark: ../scratchpad.",
        ""])
    assert plan_loop.scratch_citations(plan) == [
        (3, "Clone at /work/scratch/Widget."),
        (7, "Target: ../scratch/Widget"),
        (8, "- reads ../scratch/Widget/setup.py")]
    assert plan_loop.scratch_citations(PLAN_HEADER + PHASE_BLOCK) == []


def test_scratch_citations_pass_a_line_naming_no_clone():
    """AIWF-252: the scratch root named alone, a `<placeholder>` or an
    ellipsis where the clone's name goes cites no clone, so the three record
    lines that could not be quoted pass, while a real name after the root,
    with a path in it or not, is still a citation."""
    plan = "\n".join([
        "# Slice 099 — plan",
        "",
        "- Anything else has none: `/work` itself, `/work/scratch`, `/tmp`.",
        "- Reach a repo the environment lacks at `/work/scratch/<Repo>`.",
        "- Grounding: a path under `/work/scratch` places on no Repository.",
        "- A `/work/scratch/<Repo>/setup.py` or `../scratch/<Repo>` path names a clone.",
        "- A `/work/scratch/…` or `../scratch/...` path names a clone.",
        "- Not a clone: /work/scratchpad/x.",
        "- A clone: `/work/scratch/Notifications`.",
        ""])
    assert plan_loop.scratch_citations(plan) == [
        (9, "- A clone: `/work/scratch/Notifications`.")]


def test_scratch_citations_skip_a_done_phase_alone():
    """A done phase's done-record cites the run's own work files; its
    section ends at the next heading at `###` or above, so a `## Push holds`
    after a done last phase is scanned, as the header and a phase not done
    are."""
    plan = "\n".join([
        "# Slice 099 — plan",                                          # 1
        "",
        "Built in /work/scratch/067-p1.",                              # 3
        "",
        "### P1 — First ✅ DONE",                                       # 5
        "",
        "Target: app",
        "",
        "**Done 2026-11-14.** Mutated with /work/scratch/067-p1/mutate.py.",
        "",
        "#### Notes",
        "",
        "Ran /work/scratch/067-p1/run.sh.",                            # 13
        "",
        "### P2 — Second",                                             # 15
        "",
        "Target: github:acme/Widget",
        "",
        "Reads /work/scratch/Widget/setup.py.",                        # 19
        "",
        "### P3 — Third ✅ DONE",                                       # 21
        "",
        "**Done.** Left /work/scratch/067-p3/out.txt.",                # 23
        "",
        "## Push holds",
        "",
        "- ../scratch/NewsfilterDeploy — the operator pushes it.",     # 27
        ""])
    assert plan_loop.scratch_citations(plan) == [
        (3, "Built in /work/scratch/067-p1."),
        (19, "Reads /work/scratch/Widget/setup.py."),
        (27, "- ../scratch/NewsfilterDeploy — the operator pushes it.")]


def test_scratch_citations_scan_a_plan_that_does_not_parse():
    # no phase at all: the whole text
    assert plan_loop.scratch_citations(
        "### Notes\n\nSee /work/scratch/X.\n") == [(3, "See /work/scratch/X.")]
    # a phase with no Target: still a phase, still skipped when done
    assert plan_loop.scratch_citations(
        "### P1 — One ✅ DONE\n\nIn /work/scratch/a.\n\n### P2 — Two\n\n"
        "In /work/scratch/b.\n") == [(7, "In /work/scratch/b.")]


SCRATCH_LINE = "Outcome: the thing works, as /work/scratch/Widget/api.md says."


def writes_scratch(loop):
    """A done writer pass whose plan cites a scratch clone in a phase's
    prose."""
    write_phases(loop)
    loop.plan_path.write_text(PLAN_HEADER + PHASE_BLOCK.replace(
        "Outcome: the thing works.", SCRATCH_LINE))


def scratch_line_no(slice_dir):
    return ((slice_dir / "plan.md").read_text().splitlines()
            .index(SCRATCH_LINE) + 1)


def test_a_plan_citing_a_scratch_clone_is_nudged_once_then_goes_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(
            slice_dir,
            [("plan-writer", {"outcome": "done", "summary": "w"},
              writes_scratch), R_GO])
        line_no = []

        def fix(loop):
            line_no.append(scratch_line_no(slice_dir))
            write_phases(loop)

        loop.nudge_effect = fix
        assert run_to_exit(loop) == 0
        assert [role for role, _ in loop.nudges] == ["plan-writer"]
        nudge = loop.nudges[0][1]
        assert nudge.startswith(
            "plan.md cites a scratch clone on these lines:\n"
            f"- line {line_no[0]}: {SCRATCH_LINE}\n")
        assert "`github:<owner>/<Repo>`" in nudge
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]
        assert ("[plan-writer r1] plan.md cites a scratch path: 1 line(s)\n"
                in (slice_dir / "plan_log.txt").read_text())


def test_a_scratch_citation_surviving_its_nudge_bails_and_the_rerun_goes_on():
    """The fix pass's check bails `plan_doc` with the line; its state was
    saved first, so the rerun after a hand fix takes the next step, here
    the GO, with no pass again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            W_DONE, R_GAPS,
            ("plan-writer", {"outcome": "done", "summary": "w"},
             writes_scratch)])
        assert run_to_exit(loop) == 3
        assert len(loop.nudges) == 1
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        assert bail["details"].startswith(
            "plan.md cites a scratch clone after a nudge — another repository "
            "is cited as `github:<owner>/<Repo>`")
        assert bail["details"].endswith(
            f"\n- line {scratch_line_no(slice_dir)}: {SCRATCH_LINE}")
        assert load_state(slice_dir)["phase"] == "done"
        write_phases(loop)
        again = ScriptedLoop(slice_dir, [])
        assert run_to_exit(again) == 0
        assert not again.spawned


def test_a_scratch_citation_with_no_session_to_nudge_bails():
    def no_session(loop):
        writes_scratch(loop)
        loop._session = None

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done", "summary": "w"}, no_session)])
        assert run_to_exit(loop) == 3
        assert loop.nudges == []
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        assert bail["details"].startswith(
            "plan.md cites a scratch clone — another repository")
        assert load_state(slice_dir)["phase"] == "reviewing"


def test_a_scratch_nudge_leaving_the_slice_folder_dirty_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [
            ("plan-writer", {"outcome": "done", "summary": "w"},
             writes_scratch)])

        def leave_dirty(loop):
            write_phases(loop)
            loop.porcelain = " M specs/099/plan.md\0"

        loop.nudge_effect = leave_dirty
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"] == (
            "plan-writer left the slice folder uncommitted after its scratch "
            "nudge: specs/099/plan.md")


def test_go_with_a_plan_citing_a_scratch_clone_bails():
    """A plan entering at review (a reset re-plan) has no writer pass to
    nudge: GO bails on a phase not done citing a scratch clone, and passes
    a done phase's done-record citing one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        (slice_dir / "plan.md").write_text(PLAN_HEADER + PHASE_BLOCK.replace(
            "Target: app", "Target: ../scratch/Widget"))
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 3
        assert loop.nudges == []
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        line_no = (PLAN_HEADER + PHASE_BLOCK).splitlines().index(
            "Target: app") + 1
        assert bail["details"] == plan_loop.scratch_details(
            "the GO'd plan cites a scratch clone",
            [(line_no, "Target: ../scratch/Widget")])
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        (slice_dir / "plan.md").write_text(
            PLAN_HEADER + "\n## Phases\n\n### P1 — First phase ✅ DONE\n\n"
            "Target: app\n\n**Done.** Mutated in /work/scratch/099-p1/m.py.\n"
            "\n### P2 — Second phase\n\nTarget: app\n")
        assert run_to_exit(ScriptedLoop(slice_dir, [R_GO])) == 0


# -- a ruling from a sibling slice (AIWF-169) -----------------------------------
#
# Another slice's planning that rules a change to this slice while its loop
# runs commits it as incoming_rulings.md in this folder: this plan.md is the
# writer's. The loop folds it into the rulings section before every writer
# pass, and once more at the end, where one more writer pass takes it in.

INCOMING = ("- Ruling (2026-11-15), from slice 038's planning: the export "
            "goes through the queue.\n"
            "  > **AIWF-1 — Export through the queue**\n"
            "  >\n"
            "  > The card's description.\n")
SECOND = INCOMING.replace("038", "041").replace("the queue", "a batch")


def folded(*rulings):
    """PLAN_HEADER with `rulings` at the end of its rulings section."""
    return PLAN_HEADER.replace(
        "verbatim.\n\n## Ordering",
        "verbatim.\n\n" + "\n".join(rulings) + "\n## Ordering")


def send(slice_dir, text=INCOMING):
    """What the sending slice's session leaves: the file, committed — the
    fake git reports the folder clean."""
    (Path(slice_dir) / "incoming_rulings.md").write_text(text)


def sends(text):
    return lambda loop: send(loop.slice_dir, text)


def sees_plan(seen, then=None):
    """A done writer pass that keeps what plan.md held when it started, and
    adds the phases where it had none, its rulings kept."""
    def effect(loop):
        seen.append(loop.plan_path.read_text())
        if "### P1" not in seen[-1]:
            loop.plan_path.write_text(seen[-1] + PHASE_BLOCK)
            (loop.slice_dir / "verification.json").write_text('{"items": []}\n')
        if then is not None:
            then(loop)
    return effect


def took(seen, then=None):
    return ("plan-writer", {"outcome": "done", "summary": "w"},
            sees_plan(seen, then))


def rulings_log(slice_dir):
    return [line.split("] ", 1)[1] for line in
            (slice_dir / "plan_log.txt").read_text().splitlines()
            if "[rulings]" in line]


def test_a_sibling_slices_ruling_is_folded_in_before_the_first_writer_pass():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir, "\n  \n" + INCOMING + "\n\n")
        seen = []
        loop = ScriptedLoop(slice_dir, [took(seen), R_GO])
        assert run_to_exit(loop) == 0
        assert seen == [folded(INCOMING)]
        assert not (slice_dir / "incoming_rulings.md").exists()
        rulings = str(loop.slice_dir / "incoming_rulings.md")
        plan = str(loop.plan_path)
        assert [c for c in loop.git_calls if c[0] in ("rm", "add", "commit")] \
            == [("add", str(loop.slice_dir / "close-out.json")),
                ("commit", "-m", "slice 099: close-out report"),
                ("rm", "-q", "--", rulings), ("add", "--", plan),
                ("commit", "-m", "slice 099: fold 1 ruling from slice 038 "
                 "into plan.md's rulings", "--", rulings, plan)]
        state = load_state(slice_dir)
        [row] = state["folded_rulings"]
        assert row == {"ts": row["ts"], "commit": "sha123", "rulings": 1,
                       "from": ["038"], "before": "plan-writer r1"}
        assert "fold_pass" not in state
        assert rulings_log(slice_dir) == [
            "[rulings] incoming_rulings.md folded into plan.md's rulings "
            "section before plan-writer r1: 1 ruling from slice 038 — commit "
            "sha123"]
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]


def test_a_sibling_slices_ruling_is_folded_in_before_the_fix_pass():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES]))[0] == 4
        send(slice_dir)
        seen = []
        loop = ScriptedLoop(slice_dir, [took(seen)])
        assert run_to_exit(loop) == 0
        assert seen == [folded(INCOMING) + PHASE_BLOCK]
        assert loop.spawned == [("plan-writer", 2, "done")]
        assert loop.prompts[0][1].startswith(
            "The operator has ruled on the plan-reviewer's findings")
        assert [r["before"] for r in load_state(slice_dir)["folded_rulings"]] \
            == ["plan-writer r2"]


def test_a_ruling_folded_in_at_the_end_takes_one_more_writer_pass_then_done():
    """The review is behind the plan: the fold sends it through one fix
    pass, unreviewed, and back to done; a file arriving during that pass
    takes another, and none after it takes none."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []
        loop = ScriptedLoop(slice_dir, [
            W_DONE, (*R_GO, sends(INCOMING)),
            took(seen, then=sends(SECOND)), took(seen)])
        assert run_to_exit(loop) == 0
        assert loop.spawned == [("plan-writer", 1, "done"),
                                ("plan-reviewer", 1, "go"),
                                ("plan-writer", 2, "done"),
                                ("plan-writer", 3, "done")]
        assert seen == [folded(INCOMING) + PHASE_BLOCK,
                        folded(INCOMING, SECOND) + PHASE_BLOCK]
        prompt = loop.prompts[2][1]
        assert prompt.startswith(
            "Rulings another slice's planning sent were folded into the "
            "rulings section\nof slice 099_test_slice's plan.md after its "
            "review. Slice folder: ")
        assert "plan_review_r1.md" in prompt
        state = load_state(slice_dir)
        assert (state["phase"], state["review_rounds"],
                 state["exit"]["code"]) == ("done", 1, 0)
        assert "fold_pass" not in state
        assert [(r["before"], r["from"]) for r in state["folded_rulings"]] \
            == [("exit", ["038"]), ("exit", ["041"])]
        assert {s["code"]: s.get("why") for s in state["progress"]}[
            "write-2"] == "Follows 1 ruling from slice 038, folded in after " \
                          "the review"
        assert rulings_log(slice_dir).count(
            "[rulings] folded after the review — one more plan-writer fix "
            "pass takes them in, unreviewed") == 2


def test_a_heading_in_the_incoming_rulings_bails_naming_the_file_and_line():
    """A fenced block's `#` is no heading; one outside it is refused before
    anything is written. A plan without the rulings section is refused
    too."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir, "```\n# a shell comment\n```\n" + INCOMING
             + "\n## From slice 038's planning\n")
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"].startswith(
            f"{loop.slice_dir / 'incoming_rulings.md'} holds a Markdown "
            "heading on line 9: `## From slice 038's planning` — ")
        assert (slice_dir / "plan.md").read_text() == PLAN_HEADER
        assert (slice_dir / "incoming_rulings.md").exists()
        assert not [c for c in loop.git_calls if c[0] == "rm"]
        assert load_state(slice_dir)["writer_rounds"] == 0
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            PLAN_HEADER.replace("## Requirements / rulings", "## Rulings"))
        send(slice_dir)
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert (bail["reason"], bail["details"]) == (
            "protocol_failure",
            f"{loop.plan_path} has no `## Requirements / rulings` section for "
            f"{loop.slice_dir / 'incoming_rulings.md'} to fold into — "
            "restore it and rerun")


def test_an_empty_incoming_rulings_is_deleted_and_committed_folding_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir, "\n\n")
        seen = []
        loop = ScriptedLoop(slice_dir, [took(seen), R_GO])
        assert run_to_exit(loop) == 0
        assert seen == [PLAN_HEADER]
        rulings = str(loop.slice_dir / "incoming_rulings.md")
        assert ("commit", "-m", "slice 099: drop an empty incoming_rulings.md",
                "--", rulings) in loop.git_calls
        assert not [c for c in loop.git_calls
                    if c[:2] == ("add", "--")]
        assert rulings_log(slice_dir) == [
            "[rulings] incoming_rulings.md is empty — deleted, nothing folded "
            "— commit sha123"]


def test_an_uncommitted_incoming_rulings_is_left_and_trips_no_cleanliness_check():
    """A file its sender is still writing is neither the loop's to commit
    nor its writer's work left uncommitted: the start passes it by, and so
    does every check after a dispatch (`_slice_dirty_paths`)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir)
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                            porcelain="?? specs/099/incoming_rulings.md\0")
        assert loop._slice_dirty_paths() == []
        assert run_to_exit(loop) == 0
        assert (slice_dir / "incoming_rulings.md").read_text() == INCOMING
        assert not [c for c in loop.git_calls if c[0] == "rm"]
        assert "folded_rulings" not in load_state(slice_dir)
        assert rulings_log(slice_dir) == [
            "[rulings] incoming_rulings.md is untracked — left alone this "
            "time: the loop folds only a file its sender committed"] * 2
        loop.porcelain = " M specs/099/incoming_rulings.md\0"
        loop.state = load_state(slice_dir)
        assert loop._fold_incoming("exit") is None
        assert rulings_log(slice_dir)[-1].startswith(
            "[rulings] incoming_rulings.md has uncommitted changes (M) — ")


class RealGitLoop(ScriptedLoop):
    """ScriptedLoop on the real git of the spec repo the test made."""

    def git(self, *args):
        self.git_calls.append(args)
        return PlanLoop.git(self, *args)

    def git_raw(self, *args):
        self.git_calls.append(args)
        return PlanLoop.git_raw(self, *args)


def test_the_folds_commit_holds_the_file_and_the_plan_alone():
    """The spec tree is shared: what another session staged there stays
    staged, out of the fold's commit."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        specs = Path(tmp) / "specs"
        slice_dir = make_slice(specs)
        plan_loop.init_report(slice_dir)
        send(slice_dir)
        sh(specs, "init", "-q", "-b", "main")
        sh(specs, "add", "-A")
        sh(specs, "commit", "-qm", "init")
        (specs / "theirs.md").write_text("another session's\n")
        sh(specs, "add", "--", "theirs.md")
        seen = []
        loop = RealGitLoop(slice_dir, [took(seen), R_GO])
        loop._push_spec = lambda: None
        assert run_to_exit(loop) == 0
        assert seen == [folded(INCOMING)]
        assert sh(specs, "log", "-1", "--format=%s") == (
            "slice 099: fold 1 ruling from slice 038 into plan.md's rulings")
        assert sh(specs, "show", "--name-status", "--format=",
                  "HEAD").splitlines() == [
            "D\t099_test_slice/incoming_rulings.md",
            "M\t099_test_slice/plan.md"]
        assert sh(specs, "show", "HEAD:099_test_slice/plan.md") == \
            folded(INCOMING).rstrip("\n")
        assert sh(specs, "diff", "--cached", "--name-only") == "theirs.md"
        assert load_state(slice_dir)["folded_rulings"][0]["commit"] == \
            sh(specs, "rev-parse", "HEAD")


def test_an_uncommitted_change_is_named_by_its_whole_path():
    """Real git's porcelain opens on the status column, blank for a change
    in the work tree alone: the first entry's path keeps its first
    character, in the dirty paths and in the start's refusal."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        specs = Path(tmp) / "specs"
        slice_dir = make_slice(specs)
        asks = slice_dir / "asks"
        asks.mkdir()
        (asks / "1-scope.md").write_text("# Scope\n")
        sh(specs, "init", "-q", "-b", "main")
        sh(specs, "add", "-A")
        sh(specs, "commit", "-qm", "init")
        (asks / "1-scope.md").write_text("# Scope\n\nAnswer: yes\n")
        loop = RealGitLoop(slice_dir, [])
        assert loop._slice_dirty_paths() == [
            "099_test_slice/asks/1-scope.md"]
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(loop) == 2
        assert "  099_test_slice/asks/1-scope.md\n" in err.getvalue()
        assert not loop.spawned


# -- the other slices' push holds, the reviewer's alone ------------------------
#
# A scratch clone is one per repo, shared by every slice that targets it: the
# reviewer is shown what the other slices in flight keep unpushed there.

OTHER_HOLDS = (
    "Push holds of the other slices in flight (each plan's `## Push holds`) "
    "—\ncommits each keeps unpushed in that repo until the operator pushes "
    "it:\n")


def sibling(tmp, rel, holds=None):
    """A folder at `<tmp>/<rel>` whose plan.md holds `holds` ((target, why)
    pairs; an empty list for a plan with no `## Push holds` section) — None
    for a folder with no plan.md at all."""
    folder = Path(tmp) / rel
    folder.mkdir(parents=True)
    if holds is not None:
        section = "".join(f"- {target} — {why}\n" for target, why in holds)
        (folder / "plan.md").write_text(
            PLAN_HEADER + ("\n## Push holds\n\n" + section if holds else "")
            + PHASE_BLOCK)
    return folder


def holding_own_push(slice_dir):
    """The loop's own plan, phased, holding a push of its own."""
    (slice_dir / "plan.md").write_text(PLAN_HEADER + HOLD_SECTION + PHASE_BLOCK)


def test_the_review_lists_the_push_holds_of_the_other_slices_in_flight():
    """A pending slice and one being planned each hold a push: the review
    names both, labelled by their folder under slices/, target and why as
    written, after the close-out line; no writer pass carries them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        sibling(tmp, "050_x", [("github:pvginkel/StepCaDeploy",
                                "Ruling Q1: the CA rides the next release.")])
        sibling(tmp, "backlog/054_y", [("../scratch/NewsfilterDeploy",
                                        "the operator pushes it by hand.")])
        loop = ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])
        assert run_to_exit(loop) == 4
        loop2 = ScriptedLoop(slice_dir, [W_DONE])
        assert run_to_exit(loop2) == 0
        prompts = loop.prompts + loop2.prompts
        assert [role for role, _ in prompts] == [
            "plan-writer", "plan-reviewer", "plan-writer"]
        block = (
            plan_loop.dispatch_line(loop.report_path) + "\n\n" + OTHER_HOLDS
            + "- 050_x: github:pvginkel/StepCaDeploy — Ruling Q1: the CA "
              "rides the next release.\n"
            + "- backlog/054_y: ../scratch/NewsfilterDeploy — the operator "
              "pushes it by hand.\n"
            + "\nWrite your review to ")
        assert prompts[1][1].count(block) == 1
        for role, prompt in (prompts[0], prompts[2]):
            assert "Push holds of the other slices" not in prompt, role
            assert "StepCaDeploy" not in prompt, role
        log = (slice_dir / "plan_log.txt").read_text()
        assert ("[plan-reviewer r1] other slices' push holds — 2 from 2 "
                "slice(s)\n") in log


def test_only_the_other_pending_and_backlog_slices_holds_are_listed():
    """The loop's own holds, a slice holding nothing, a slice folder with no
    plan, a folder that is no slice, and the completed and deferred slices
    contribute nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        holding_own_push(slice_dir)
        sibling(tmp, "050_x", [("app", "held for the release.")])
        sibling(tmp, "051_no_holds", [])
        sibling(tmp, "052_no_plan")
        sibling(tmp, "notes", [("../NotesRepo", "not a slice.")])
        sibling(tmp, "backlog/notes", [("../BacklogNotes", "not a slice.")])
        sibling(tmp, "completed/040_z", [("../DoneRepo", "shipped.")])
        sibling(tmp, "deferred/041_w", [("../LaterRepo", "parked.")])
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        [(role, reviewer)] = loop.prompts
        assert role == "plan-reviewer"
        assert (OTHER_HOLDS + "- 050_x: app — held for the release.\n\n"
                "Write your review to ") in reviewer
        for absent in ("HelmCharts", "051_no_holds", "052_no_plan",
                       "NotesRepo", "BacklogNotes", "DoneRepo", "LaterRepo"):
            assert absent not in reviewer, absent
        log = (slice_dir / "plan_log.txt").read_text()
        assert ("[plan-reviewer r1] other slices' push holds — 1 from 1 "
                "slice(s)\n") in log


def test_a_slice_planned_in_the_backlog_sees_the_pending_slices_holds():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(Path(tmp) / "backlog")
        holding_own_push(slice_dir)
        sibling(tmp, "050_x", [("app", "held for the release.")])
        sibling(tmp, "backlog/054_y", [("../Other", "held too.")])
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        [(_, reviewer)] = loop.prompts
        assert (OTHER_HOLDS + "- 050_x: app — held for the release.\n"
                "- backlog/054_y: ../Other — held too.\n\n"
                "Write your review to ") in reviewer
        assert "HelmCharts" not in reviewer


def test_no_other_slice_holding_a_push_leaves_the_review_as_it_was():
    """Nothing held elsewhere renders the reviewer's prompt as before the
    block existed — the close-out line, a blank line, the review's paths —
    and logs nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        holding_own_push(slice_dir)
        sibling(tmp, "051_no_holds", [])
        sibling(tmp, "completed/040_z", [("../DoneRepo", "shipped.")])
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        [(_, reviewer)] = loop.prompts
        assert "Push holds of the other slices" not in reviewer
        assert (plan_loop.dispatch_line(loop.report_path)
                + "\n\nWrite your review to ") in reviewer
        assert reviewer == plan_loop.REVIEWER_PROMPT.format(
            slice_name=loop.slice_name, slice_dir=loop.slice_dir,
            philosophy_line=loop._philosophy_line(), skill_line="",
            close_out_line=plan_loop.dispatch_line(loop.report_path),
            other_holds_line="",
            review_path=loop.slice_dir / "plan_review_r1.md",
            findings_path=loop.slice_dir / "plan_review_r1.json",
            verdict_path=loop.slice_dir / "plan_review_result_r1.json")
        assert "push holds —" not in (slice_dir / "plan_log.txt").read_text()


# -- Pilot's halt and `stop` -------------------------------------------------

@contextlib.contextmanager
def halt_file(tmp):
    """The halt file's path for this test, pointed at by the run loop's
    module, whose `halt_requested` the plan loop asks — absent until touched."""
    path = Path(tmp) / "quota-limit-halt-requested"
    saved = run_loop.HALT_FILE
    run_loop.HALT_FILE = path
    try:
        yield path
    finally:
        run_loop.HALT_FILE = saved


def test_a_halt_at_the_start_runs_nothing():
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir = make_slice(tmp)
        halt.touch()
        loop = ScriptedLoop(slice_dir, [])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(loop) == 7
        assert not loop.spawned
        assert not (slice_dir / "plan_state.json").exists()
        assert f"Halted: {halt} is present" in err.getvalue()
        assert not run_loop.lock_held(slice_dir / "plan.lock")


def test_a_halt_stops_the_loop_between_passes_and_the_rerun_takes_the_next():
    """The pass in flight finishes; the halt is met before the next one draws
    its round, so the rerun dispatches it under the number it would have had."""
    def writes_then_halts(loop):
        write_phases(loop)
        halt.touch()

    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writes_then_halts)])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(loop) == 7
        state = load_state(slice_dir)
        assert state["phase"] == "reviewing"
        assert state["review_rounds"] == 0
        assert "Halted before the plan-reviewer pass" in err.getvalue()
        assert "HALTED before the plan-reviewer pass" in \
            (slice_dir / "plan_log.txt").read_text()
        record = load_state(slice_dir)["exit"]
        assert (record["code"], record["halted"]) == (
            7, "before the plan-reviewer pass")
        assert (slice_dir / "close-out.json").exists(), (
            "the report's store predates the first pass")
        assert not run_loop.lock_held(slice_dir / "plan.lock")

        halt.unlink()
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        assert loop.spawned == [("plan-reviewer", 1, "go")]


def limited_at(session, role, notice, nudge, events):
    """`session`, a `spawning_loop`'s, but for `role`'s: the account's usage
    limit `notice` ends it, or, with `nudge`, the nudge of one that wrote no
    verdict."""
    def limited(prompt, cwd, timeout, agent=None, **kw):
        if agent != role and (agent or not nudge):
            return session(prompt, cwd, timeout, agent=agent, **kw)
        events.append(("session", agent or "resume"))
        result = run_loop.SessionResult()
        result.session_id = "sess-1"
        if nudge and agent:
            result.result_text = "the plan is written"
            return 0, result
        result.error_text = notice   # a failed turn's, and no reply
        return 1, result

    return limited


def a_pass_at_the_limit(tmp, role, notice, nudge):
    """A plan loop whose `role`'s pass meets the limit, then its rerun."""
    plan, other = "plan.md", "slices/backlog/099_x/slice.md"
    slice_dir = make_slice(tmp)
    done = {"plan-writer": {"outcome": "done", "summary": "ok"},
            "plan-reviewer": {"outcome": "go", "summary": "ok"}}
    events, err = [], io.StringIO()
    loop, session = spawning_loop(slice_dir, done, events)
    loop._slice_dirty_paths = lambda: (
        [plan] if ("session", role) in events else [])
    with patched(plan_loop, run_kc_session=limited_at(
            session, role, notice, nudge, events)), \
            contextlib.redirect_stderr(err):
        assert run_to_exit(loop) == 7
    assert [e for e in events if e[0] == "session"][-1] == (
        "session", "resume" if nudge else role), "nothing after the rejection"
    where = (f"in a nudge of the [{role} r1] session" if nudge
             else f"in the [{role} r1] session")
    state = load_state(slice_dir)
    record = state["exit"]
    assert (record["code"], record["left"]) == (7, [plan])
    assert record["halted"].startswith(
        f"{where} — the account's usage limit, resets 20")
    assert record["halted"].endswith(f": {notice}")
    assert f"Halted {where}: the account's usage limit" in err.getvalue()
    assert not (slice_dir / "plan_bailout.json").exists()
    assert state["in_flight"] is None
    writer = role == "plan-writer"
    assert (state["phase"], state["writer_rounds"],
            state["review_rounds"]) == (
        ("writing", 0, 0) if writer else ("reviewing", 1, 0))
    _, out, _ = wait(slice_dir)
    assert out.splitlines() == ["ended: exit 7",
                                f"halted: {record['halted']}"]

    # another file left uncommitted still refuses the rerun
    loop, _ = spawning_loop(slice_dir, done, events)
    loop._slice_dirty_paths = lambda: [plan, other]
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert run_to_exit(loop) == 2
    assert f"  {other}" in err.getvalue()
    assert f"  {plan}" not in err.getvalue()

    events = []
    loop, session = spawning_loop(slice_dir, done, events)
    loop._slice_dirty_paths = lambda: [] if events else [plan]
    with patched(plan_loop, run_kc_session=session):
        assert run_to_exit(loop) == 0
    assert [who for what, who in events if what == "session"] == (
        ["plan-writer", "plan-reviewer"] if writer else ["plan-reviewer"])
    state = load_state(slice_dir)
    assert (state["writer_rounds"], state["review_rounds"]) == (1, 1)
    codes = [step["code"] for step in state["progress"]]
    assert len(codes) == len(set(codes)), "no step twice"


def test_a_usage_limit_halts_the_loop_and_gives_the_pass_its_round_back():
    """The weekly limit, and the session limit this loop has no wait for, in
    a pass or in its verdict nudge: exit 7 with the reset, never a bail
    (AIWF-327). What the pass left uncommitted does not refuse the rerun,
    which runs it again under its number."""
    weekly = "You've hit your weekly limit · resets Dec 3, 11am (UTC)"
    session = "You've hit your session limit · resets 10:10pm (UTC)"
    for role, notice, nudge in (("plan-writer", weekly, False),
                                ("plan-writer", session, False),
                                ("plan-writer", weekly, True),
                                ("plan-reviewer", weekly, False)):
        with tempfile.TemporaryDirectory() as tmp:
            a_pass_at_the_limit(tmp, role, notice, nudge)


# A plan loop in miniature: holds plan.lock with the real note's shape, and
# on SIGINT lets it go and exits 130, as PlanLoop.run does.
PLAN_DRIVER_CHILD = """\
import fcntl, os, signal, socket, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)
fd = os.open(os.path.join(sys.argv[1], "plan.lock"), os.O_RDWR | os.O_CREAT)
fcntl.flock(fd, fcntl.LOCK_EX)
os.write(fd, f"host: {socket.gethostname()}\\npid: {os.getpid()}\\n".encode())
try:
    print("ready", flush=True)
    while True:
        time.sleep(0.02)
except KeyboardInterrupt:
    os.ftruncate(fd, 0)
    sys.exit(130)
"""


def stop(slice_dir):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            plan_loop.cmd_stop(type("Args", (), {"slice_dir": str(slice_dir)})())
        except SystemExit as e:
            return e.code, out.getvalue(), err.getvalue()
    raise AssertionError("cmd_stop did not exit")


def test_stop_interrupts_the_plan_loop_and_waits_for_its_lock():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        code, out, _ = stop(slice_dir)
        assert code == 1 and "no driver is running" in out
        assert "plan.lock is free" in out

        child = subprocess.Popen(
            [sys.executable, "-c", PLAN_DRIVER_CHILD, str(slice_dir)],
            stdout=subprocess.PIPE, text=True)
        try:
            assert child.stdout.readline() == "ready\n"
            saved = run_loop.STOP_POLL
            run_loop.STOP_POLL = 0.02
            try:
                code, out, _ = stop(slice_dir)
            finally:
                run_loop.STOP_POLL = saved
            assert child.wait(timeout=10) == 130
        finally:
            child.kill()
            child.wait()
        assert code == 0, out
        assert f"sent SIGINT to the driver (pid {child.pid})" in out
        assert out.splitlines()[-1] == "stopped"
        assert not run_loop.lock_held(slice_dir / "plan.lock")


# -- `run --detach` and `wait` ------------------------------------------------

def call(cmd, **args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            cmd(type("Args", (), args)())
        except SystemExit as e:
            return e.code, out.getvalue(), err.getvalue()
    raise AssertionError(f"{cmd.__name__} did not exit")


def wait(slice_dir, for_seconds=0):
    """`wait` with no floor under its `--for`, as test_run_loop's."""
    with patched(run_loop, wait_floor=lambda: 0):
        return call(plan_loop.cmd_wait, slice_dir=str(slice_dir),
                    for_seconds=for_seconds)


@contextlib.contextmanager
def patched(module, **attrs):
    saved = {name: getattr(module, name) for name in attrs}
    for name, value in attrs.items():
        setattr(module, name, value)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(module, name, value)


def plan_record(tmp, exit_=None):
    slice_dir = Path(tmp) / "099_test_slice"
    slice_dir.mkdir()
    state = {"slice": slice_dir.name, "phase": "adjudicating"}
    if exit_ is not None:
        state["exit"] = exit_
    (slice_dir / "plan_state.json").write_text(json.dumps(state))
    return slice_dir


def test_wait_answers_with_the_exit_and_what_it_leaves():
    """The plan loop's `wait` is the run loop's signal on plan.lock and
    plan_state.json: the exit and, by it, the document to register, the bail
    record, or where a halt stopped — nothing a session reads to decide."""
    with tempfile.TemporaryDirectory() as tmp:
        code, _, err = wait(Path(tmp) / "nope")
        assert code == 2 and "not found" in err
        (Path(tmp) / "099_x").mkdir()
        code, _, err = wait(Path(tmp) / "099_x")
        assert code == 2 and "never started" in err
    cases = [
        ({"code": 4, "ts": "t", "reason": "review",
          "document": "/specs/slices/backlog/099_x/asks/2-plan-review.md"},
         ["ended: exit 4", "reason: review",
          "document: /specs/slices/backlog/099_x/asks/2-plan-review.md"]),
        ({"code": 7, "ts": "t", "halted": "before the plan-writer fix pass"},
         ["ended: exit 7", "halted: before the plan-writer fix pass"]),
        ({"code": 0, "ts": "t"}, ["ended: exit 0"]),
    ]
    for record, lines in cases:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = wait(plan_record(tmp, record))
            assert (code, out.splitlines()) == (0, lines), record
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp, {"code": 3, "ts": "t", "reason": "blocked"})
        code, out, _ = wait(slice_dir)
        assert out.splitlines() == [
            "ended: exit 3", "reason: blocked",
            f"bailout: {os.path.abspath(slice_dir / 'plan_bailout.json')}"]


def test_wait_re_arms_while_the_loop_runs_and_relaunches_one_gone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        where = os.path.abspath(slice_dir)
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            code, out, _ = wait(slice_dir)
        finally:
            os.close(fd)
        assert code == run_loop.WAIT_RUNNING
        assert out.splitlines() == [
            "running", f"next: python3 {plan_loop.SCRIPT} wait {where}",
            run_loop.wait_timeout_line()]
        code, out, _ = wait(slice_dir)
        assert code == run_loop.WAIT_KILLED
        assert out.splitlines() == [
            "gone: the driver left no exit record",
            f"next: python3 {plan_loop.SCRIPT} run {where} --detach"]


def test_wait_running_names_the_pass_and_the_time_in_it():
    started = (datetime.now().astimezone()
               - timedelta(minutes=3, seconds=5)).isoformat()
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        state = load_state(slice_dir)
        state["progress"] = [
            {"code": "write", "label": "Plan · write", "state": "done"},
            {"code": "write-2", "label": "Plan · write 2", "state": "active",
             "started": started},
            {"code": "review", "label": "Plan · review", "state": "pending"}]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with patched(os, environ=env):
                code, out, _ = wait(slice_dir)
        finally:
            os.close(fd)
        assert code == run_loop.WAIT_RUNNING
        assert out.splitlines() == [
            "running: write r2, 3m",
            f"next: python3 {plan_loop.SCRIPT} wait "
            f"{os.path.abspath(slice_dir)}",
            run_loop.wait_timeout_line(env)]


def test_wait_refuses_a_short_for_as_the_run_loops_does():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            code, out, err = call(plan_loop.cmd_wait, for_seconds=10,
                                  slice_dir=str(slice_dir))
        finally:
            os.close(fd)
        assert (code, out) == (2, "")
        assert err.startswith("Error: --for 10 is too short.")
        assert err.splitlines()[-2:] == [
            f"next: python3 {plan_loop.SCRIPT} wait "
            f"{os.path.abspath(slice_dir)}", run_loop.wait_timeout_line()]


def test_wait_with_no_for_waits_the_run_loops_default():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with patched(run_loop, wait_default=lambda: 0):
                code, _, _ = wait(slice_dir, for_seconds=None)
        finally:
            os.close(fd)
        assert code == run_loop.WAIT_RUNNING


def test_the_wait_line_is_followed_by_the_bash_calls_timeout():
    """The line after `next: … wait` is the Bash call's timeout — the cap
    this environment sets, the tool's 600000 without one — and a relaunch
    gets none (AIWF-132's review)."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL", "BASH_MAX_TIMEOUT_MS")}
    for cap, said in (("3600000", "timeout: 3600000"),
                      (None, "timeout: 600000")):
        environ = dict(env, **({} if cap is None
                               else {"BASH_MAX_TIMEOUT_MS": cap}))
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = plan_record(tmp)
            where = os.path.abspath(slice_dir)
            with patched(os, environ=environ):
                fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT,
                             0o644)
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:
                    _, out, _ = wait(slice_dir)
                finally:
                    os.close(fd)
                assert out.splitlines()[1:] == [
                    f"next: python3 {plan_loop.SCRIPT} wait {where}", said]
                _, out, _ = wait(slice_dir)
                assert out.splitlines()[-1] == (
                    f"next: python3 {plan_loop.SCRIPT} run {where} --detach")
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            with patched(os, environ=environ), \
                    patched(run_loop, detach=lambda body, log: (4242, 0, "")):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    plan_loop.cmd_run(type("Args", (), {
                        "slice_dir": str(slice_dir), "verbose": False,
                        "step": None, "detach": True})())
            assert out.getvalue().splitlines()[-2:] == [
                f"next: python3 {plan_loop.SCRIPT} wait "
                f"{os.path.abspath(slice_dir)}", said]


def test_run_detach_names_the_plan_loops_own_stop_and_wait():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with patched(run_loop, detach=lambda body, log: (4242, 0, "")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                plan_loop.cmd_run(type("Args", (), {
                    "slice_dir": str(slice_dir), "verbose": False,
                    "step": None, "detach": True})())
        lines = out.getvalue().splitlines()
        assert lines[1] == ("driver detached: pid 4242 — it outlives this "
                            "shell; `plan_loop.py stop` interrupts it")
        assert lines[2] == (f"next: python3 {plan_loop.SCRIPT} wait "
                            f"{os.path.abspath(slice_dir)}")
        assert lines[3:] == [run_loop.wait_timeout_line()]


def test_a_detached_plan_loop_runs_through_the_real_handshake():
    """Detached, the loop's refusal comes back as the caller's exit, and a
    loop that starts is waited on to its exit record."""
    def detached(loop):
        def body(started):
            loop.on_start = started
            loop.run()
        return run_loop.detach(body, loop.log_path)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        pid, code, text = detached(ScriptedLoop(slice_dir, [W_DONE, R_GO]))
        assert code == 0 and pid, text
        with patched(run_loop, WAIT_POLL=0.02):
            code, out, _ = wait(slice_dir, for_seconds=30)
        assert (code, out.splitlines()) == (0, ["ended: exit 0"])
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "plan.md").unlink()
        pid, code, text = detached(ScriptedLoop(slice_dir, []))
        assert (pid, code) == (None, 2) and "does not exist" in text


# -- the steps Pilot shows ----------------------------------------------------

def progress_of(slice_dir):
    return [(s["code"], s["label"], s["state"])
            for s in load_state(slice_dir)["progress"]]


def test_a_plan_run_seeds_its_steps_and_takes_them_in_order():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        seeded, active = [], []
        loop.on_start = lambda: seeded.append(progress_of(slice_dir))
        real = loop._spawn

        def spawn(role, prompt, verdict_path, round_, **kw):
            active.append([code for code, _, state in progress_of(slice_dir)
                           if state == "active"])
            return real(role, prompt, verdict_path, round_, **kw)
        loop._spawn = spawn
        assert run_to_exit(loop) == 0
        assert seeded == [[("ground", "Plan · ground", "done"),
                           ("write", "Plan · write", "pending"),
                           ("review", "Plan · review", "pending")]]
        assert active == [["write"], ["review"]]
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("write", "Plan · write", "done"),
            ("review", "Plan · review", "done")]


def test_each_pass_carries_the_time_the_loop_started_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        said = []
        real = loop._spawn

        def spawn(role, prompt, verdict_path, round_, **kw):
            said.append(run_loop.pilot_progress.active_summary(
                load_state(slice_dir)["progress"]))
            return real(role, prompt, verdict_path, round_, **kw)
        loop._spawn = spawn
        before = datetime.now().astimezone()
        assert run_to_exit(loop) == 0
        assert said == ["write, <1m", "review, <1m"]
        steps = load_state(slice_dir)["progress"]
        # the grounding ran before the loop: it carries no time of the loop's
        assert "started" not in steps[0]
        times = [datetime.fromisoformat(s["started"]) for s in steps[1:]]
        assert len(times) == 2 and before <= times[0] <= times[1]


def test_a_questions_exit_leaves_its_pass_active_and_the_rerun_takes_write_2():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("write", "Plan · write", "active"),
            ("review", "Plan · review", "pending")]
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("write", "Plan · write", "done"),
            ("write-2", "Plan · write 2", "done"),
            ("review", "Plan · review", "active")]
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE])) == 0
        assert [(c, s) for c, _, s in progress_of(slice_dir)] == [
            ("ground", "done"), ("write", "done"), ("write-2", "done"),
            ("review", "done"), ("write-3", "done")]


def test_a_pass_past_the_first_opens_with_why_the_one_before_left_it():
    def whys(slice_dir):
        return {s["code"]: s.get("why")
                for s in load_state(slice_dir)["progress"]}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        assert load_state(slice_dir)["why_next"] == plan_loop.QUESTIONS_WHY
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE])) == 0
        # the operator's answers, in the loop's words; the review's findings,
        # in the reviewer's: their headlines, every one that came to the pass
        assert whys(slice_dir) == {
            "ground": None, "write": None,
            "write-2": "Follows the operator's answers to the writer's "
                       "questions",
            "review": None,
            "write-3": "Slice 031 and this plan build the login page "
                       "differently; Requirement 1 has no criterion"}
        assert "why_next" not in load_state(slice_dir)
    with tempfile.TemporaryDirectory() as tmp:
        # a review of gaps alone goes on to the fix pass in the same run
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir,
                                        [W_DONE, R_GAPS, W_DONE])) == 0
        assert whys(slice_dir)["write-2"] == "Requirement 1 has no criterion"
    with tempfile.TemporaryDirectory() as tmp:
        # the pass after a stop says so
        slice_dir = make_slice(tmp)
        blocked = ("plan-writer", {"outcome": "blocked", "summary": "no repo"})
        assert run_to_exit(ScriptedLoop(slice_dir, [blocked])) == 3
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert whys(slice_dir) == {
            "ground": None, "write": None,
            "write-2": "Resumed after the loop stopped: blocked",
            "review": None}


def test_a_reset_re_plan_has_no_write_step():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        assert run_to_exit(ScriptedLoop(slice_dir, [R_GO])) == 0
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("review", "Plan · review", "done")]


def test_a_state_from_an_older_plugin_seeds_the_passes_it_ran_done():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        state = load_state(slice_dir)
        del state["progress"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        loop = ScriptedLoop(slice_dir, [W_DONE])
        seeded = []
        loop.on_start = lambda: seeded.append(progress_of(slice_dir))
        assert run_to_exit(loop) == 0
        assert seeded == [[("ground", "Plan · ground", "done"),
                           ("write", "Plan · write", "done"),
                           ("review", "Plan · review", "done")]]
        assert [(c, s) for c, _, s in progress_of(slice_dir)] == [
            ("ground", "done"), ("write", "done"), ("review", "done"),
            ("write-2", "done")]


class FakePilot:
    """Pilot's MCP endpoint at the opener seam: each call's list recorded
    and taken."""

    def __init__(self):
        self.sent = []

    def __call__(self, request, timeout=None):
        steps = json.loads(request.data)["params"]["arguments"]["steps"]
        self.sent.append(steps)
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
            "structuredContent": {"steps": steps}}})
        response = io.BytesIO(f"data: {body}\n\n".encode())
        response.headers = {"Content-Type": "text/event-stream"}
        return response


def test_wait_publishes_the_plan_loops_steps_and_logs_to_plan_log():
    """Each step goes with every field Pilot takes, its kind the plan's —
    the plan's review `plan-review`, apart from the run's `review`."""
    steps = [{"code": "write", "label": "Plan · write", "state": "active"},
             {"code": "review", "label": "Plan · review", "state": "pending"}]
    sent = [dict(steps[0], kind="plan-writer", marked=False, conversations=[]),
            dict(steps[1], kind="plan-review", marked=False, conversations=[])]
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp, {"code": 4, "ts": "t"})
        state = load_state(slice_dir)
        state["progress"] = steps
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        fake = FakePilot()
        with patched(os, environ=dict(env, PILOT_TOKEN="t",
                                      PILOT_MCP_URL="http://pilot.invalid/mcp")), \
                patched(run_loop.pilot_progress, OPENER=fake):
            code, out, _ = wait(slice_dir)
        assert (code, out.splitlines()[0]) == (0, "ended: exit 4")
        assert fake.sent == [sent, sent]
        assert not (slice_dir / "plan_log.txt").exists()
        with patched(os, environ=env):
            code, _, _ = wait(slice_dir)
        assert code == 0
        [line] = (slice_dir / "plan_log.txt").read_text().splitlines()
        assert re.fullmatch(
            r"\[\d\d:\d\d:\d\d\] \[wait\] Pilot progress not published: no "
            r"PILOT_TOKEN/PILOT_MCP_URL in this session's environment", line)
        assert not (slice_dir / "log.txt").exists()


# -- `progress`: the grounding's steps, before the loop exists ---------------

PILOT_URL = "http://pilot.invalid/mcp"


def progress(slice_dir, ground):
    return call(plan_loop.cmd_progress, slice_dir=str(slice_dir), ground=ground)


def no_pilot_env(**extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    return dict(env, **extra)


def grounding(state, duration=None):
    """The three steps `progress` sends, each with every field Pilot takes
    and its kind in the plan; the grounding names no conversation."""
    ground = {"code": "ground", "label": "Plan · ground", "state": state,
              "kind": "plan-grounding"}
    if duration is not None:
        ground["duration"] = duration
    return [dict(ground, marked=False, conversations=[]),
            {"code": "write", "label": "Plan · write", "state": "pending",
             "kind": "plan-writer", "marked": False, "conversations": []},
            {"code": "review", "label": "Plan · review", "state": "pending",
             "kind": "plan-review", "marked": False, "conversations": []}]


def plan_log_lines(slice_dir):
    return (slice_dir / "plan_log.txt").read_text().splitlines()


def test_progress_publishes_the_grounding_steps_and_nothing_else():
    """The plan-slice session's publish before the loop exists: the three
    steps, the grounding in the state given — and no state file, no lock,
    no log line and no output."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        before = sorted(p.name for p in slice_dir.iterdir())
        fake = FakePilot()
        with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                              PILOT_MCP_URL=PILOT_URL)), \
                patched(plan_loop.pilot_progress, OPENER=fake):
            assert progress(slice_dir, "active") == (0, "", "")
            assert progress(slice_dir, "done") == (0, "", "")
        assert fake.sent == [grounding("active"), grounding("done")]
        assert sorted(p.name for p in slice_dir.iterdir()) == before
        assert not (slice_dir / "plan_state.json").exists()


def test_progress_leaves_a_running_loops_state_and_lock_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        state = (slice_dir / "plan_state.json").read_bytes()
        fake = FakePilot()
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                                  PILOT_MCP_URL=PILOT_URL)), \
                    patched(plan_loop.pilot_progress, OPENER=fake):
                assert progress(slice_dir, "done") == (0, "", "")
        finally:
            os.close(fd)
        assert fake.sent == [grounding("done")]
        assert (slice_dir / "plan_state.json").read_bytes() == state


def test_progress_with_no_credentials_logs_once_and_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        fake = FakePilot()
        with patched(os, environ=no_pilot_env()), \
                patched(plan_loop.pilot_progress, OPENER=fake):
            assert progress(slice_dir, "active") == (0, "", "")
        assert fake.sent == []
        [line] = plan_log_lines(slice_dir)
        assert re.fullmatch(
            r"\[\d\d:\d\d:\d\d\] \[progress\] Pilot progress not published: "
            r"no PILOT_TOKEN/PILOT_MCP_URL in this session's environment", line)
        assert not (slice_dir / "plan_state.json").exists()


def test_progress_logs_a_refusal_or_no_answer_and_exits_0():
    def refusing(request, timeout=None):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {
            "message": "unknown work item for token t0k"}})
        response = io.BytesIO(f"data: {body}\n\n".encode())
        response.headers = {"Content-Type": "text/event-stream"}
        return response

    def unreachable(request, timeout=None):
        raise urllib.error.URLError("Connection refused")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        env = no_pilot_env(PILOT_TOKEN="t0k", PILOT_MCP_URL=PILOT_URL)
        for opener in (refusing, unreachable):
            with patched(os, environ=env), \
                    patched(plan_loop.pilot_progress, OPENER=opener):
                assert progress(slice_dir, "done") == (0, "", "")
        lines = [line.split("] ", 1)[1] for line in plan_log_lines(slice_dir)]
        assert lines == [
            "[progress] Pilot progress not published: Pilot refused it: "
            "unknown work item for token <token>",
            "[progress] Pilot progress not published: no answer from "
            f"{PILOT_URL}: URLError: Connection refused"]


def test_progress_on_a_missing_slice_dir_exits_2():
    with tempfile.TemporaryDirectory() as tmp:
        missing = Path(tmp) / "099_nope"
        code, out, err = progress(missing, "active")
        assert (code, out) == (2, "") and "not found" in err
        assert not missing.exists()


def test_progress_is_a_subcommand_with_a_required_ground():
    def main(*argv):
        out, err = io.StringIO(), io.StringIO()
        with patched(sys, argv=["plan_loop.py", *argv]), \
                patched(os, environ=no_pilot_env()), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                plan_loop.main()
            except SystemExit as e:
                return e.code, out.getvalue(), err.getvalue()
        raise AssertionError("main did not exit")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert main("progress", str(slice_dir), "--ground", "active") == (
            0, "", "")
        assert len(plan_log_lines(slice_dir)) == 1
        assert main("progress", str(slice_dir), "--ground", "pending") == (
            0, "", "")
        assert len(plan_log_lines(slice_dir)) == 2
        # start is two publications, each missing Pilot alike
        assert main("progress", str(slice_dir), "--ground", "start") == (
            0, "", "")
        assert len(plan_log_lines(slice_dir)) == 4
        for argv in ((str(slice_dir),), (str(slice_dir), "--ground", "begun"),
                     (str(slice_dir), "--ground")):
            code, out, _ = main("progress", *argv)
            assert (code, out) == (2, ""), argv
        assert len(plan_log_lines(slice_dir)) == 4
    assert "--ground start|done|pending|active" in plan_loop.__doc__



# -- the spec repo's push (AIWF-159) -------------------------------------------
#
# The loop pushes the spec repo after each commit of its own and after each
# session it dispatched returns (run_loop.push_spec, whose own tests are the
# run loop's); a push it could not make, or was not permitted to, is
# plan_state.json's `spec_unpushed`.

@contextlib.contextmanager
def plain_git():
    """Real git, isolated from the machine's config, with an identity."""
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "Test",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def sh(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def spec_repo_with_origin(tmp):
    """The spec repo holding the slice folder, committed, its main tracking a
    bare origin's; (slice_dir, specs, origin)."""
    tmp = Path(tmp)
    specs = tmp / "specs"
    slice_dir = make_slice(specs)
    origin = tmp / "origin.git"
    sh(tmp, "init", "-q", "--bare", "-b", "main", str(origin))
    sh(specs, "init", "-q", "-b", "main")
    sh(specs, "add", "-A")
    sh(specs, "commit", "-qm", "init")
    sh(specs, "remote", "add", "origin", str(origin))
    sh(specs, "push", "-q", "-u", "origin", "main")
    return slice_dir, specs, origin


def code_repo(tmp, push=True):
    """The code repo's `.aiworkflowrc`, push on or off; the repo."""
    repo = Path(tmp) / "repo"
    repo.mkdir(exist_ok=True)
    (repo / ".aiworkflowrc").write_text(
        'design_philosophy = "philosophy.md"\n'
        + ("" if push else "\n[push]\nenabled = false\n"))
    return repo


def spec_note(specs, name):
    (specs / name).write_text(f"{name}\n")
    sh(specs, "add", "--", name)
    sh(specs, "commit", "-qm", f"add {name}")
    return sh(specs, "rev-parse", "HEAD")


def test_the_plan_loop_pushes_the_spec_repo_and_records_what_it_could_not():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        slice_dir, specs, origin = spec_repo_with_origin(tmp)
        repo = code_repo(tmp)
        loop = PlanLoop(slice_dir, spec_push=True)
        loop.repo_root = repo
        tip = spec_note(specs, "a.md")
        loop._push_spec()
        assert sh(origin, "rev-parse", "main") == tip
        assert "spec_unpushed" not in loop.state
        # without the grant: recorded, nothing pushed
        loop.spec_push = False
        pushed, tip = tip, spec_note(specs, "b.md")
        loop._push_spec()
        ungranted = ("push not granted: the loop was launched without "
                     "--spec-push")
        first = load_state(slice_dir)["spec_unpushed"]
        assert first == {"tip": tip, "ahead": 1, "environment": "env-a",
                         "since": first["since"], "error": ungranted}
        assert sh(origin, "rev-parse", "main") == pushed
        # push.enabled read afresh: switched off, it is the reason
        code_repo(tmp, push=False)
        loop.spec_push = True
        loop._push_spec()
        disabled = (f"push is disabled: push.enabled = false in "
                    f"{repo}/.aiworkflowrc")
        record = load_state(slice_dir)["spec_unpushed"]
        assert record["error"] == disabled
        assert record["since"] == first["since"]
        assert sh(origin, "rev-parse", "main") == pushed
        # both allow it: pushed, and the record cleared
        code_repo(tmp)
        loop._push_spec()
        assert sh(origin, "rev-parse", "main") == tip
        state = load_state(slice_dir)
        assert "spec_unpushed" not in state and "spec_push" not in state
        lines = [line.split("] ", 1)[1] for line in
                 (slice_dir / "plan_log.txt").read_text().splitlines()
                 if "[spec-push]" in line]
        assert lines == [
            f"[spec-push] not pushed: {ungranted} — tip {tip[:12]}, 1 ahead, "
            "environment env-a",
            f"[spec-push] not pushed: {disabled} — tip {tip[:12]}, 1 ahead, "
            "environment env-a",
            f"[spec-push] pushed {tip[:12]} — spec_unpushed cleared"]



def test_the_plan_loop_pushes_its_recorded_base_never_the_branch_checked_out():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, origin = spec_repo_with_origin(tmp)
        loop = PlanLoop(slice_dir, spec_push=True)
        loop.repo_root = code_repo(tmp)
        loop.state = {"base": "main"}
        base_tip = spec_note(specs, "a.md")
        sh(specs, "checkout", "-q", "-b", "hand")
        sh(specs, "branch", "-q", "--set-upstream-to=origin/main", "hand")
        hand_tip = spec_note(specs, "hand.md")
        loop._push_spec()
        assert sh(origin, "rev-parse", "main") == base_tip
        assert subprocess.run(
            ["git", "cat-file", "-e", f"{hand_tip}^{{commit}}"], cwd=origin,
            capture_output=True).returncode != 0
        assert "spec_unpushed" not in loop.state


def spawning_loop(slice_dir, sessions, events):
    """A PlanLoop with its real `_spawn` and `_nudge`, git and kc faked:
    each session (a nudge's resume included) writes what `sessions` gives
    its agent — a verdict, or None for nothing — and `events` records the
    sessions and the pushes in order."""
    loop = PlanLoop(slice_dir)
    loop._assert_agents = lambda: None
    loop.git = lambda *args: ("" if args[0] == "status" else "/specs"
                              if args == ("rev-parse", "--show-toplevel")
                              else "main" if args[:2] == ("rev-parse",
                                                          "--abbrev-ref")
                              else "sha123")
    loop.git_raw = loop.git
    loop._push_spec = lambda: events.append(
        ("push", (slice_dir / "plan_bailout.json").exists()))

    def session(prompt, cwd, timeout, agent=None, model=None, effort=None,
                resume_session=None, extra_env=None, flags=None,
                progress=None, on_session=None):
        who = agent or "resume"
        events.append(("session", who))
        result = run_loop.SessionResult()
        result.session_id = "sess-1"
        result.result_text = "ok"
        verdict = sessions.get(who)
        if who == "plan-writer" and verdict is not None:
            write_phases(loop)
            (slice_dir / "plan_writer_result_r1.json").write_text(
                json.dumps(verdict))
        elif who == "plan-reviewer":
            (slice_dir / "plan_review_result_r1.json").write_text(
                json.dumps(verdict))
        return 0, result

    return loop, session


def test_the_plan_loop_pushes_after_every_session_and_one_that_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        events = []
        loop, session = spawning_loop(slice_dir, {
            "plan-writer": {"outcome": "done", "summary": "ok"},
            "plan-reviewer": {"outcome": "go", "summary": "ok"}}, events)
        with patched(plan_loop, run_kc_session=session):
            assert run_to_exit(loop) == 0
        # the report's commit, then each session followed by the push
        assert events == [("push", False),
                          ("session", "plan-writer"), ("push", False),
                          ("session", "plan-reviewer"), ("push", False)]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        events = []
        loop, session = spawning_loop(slice_dir, {"plan-writer": None},
                                      events)
        with patched(plan_loop, run_kc_session=session), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(loop) == 3
        # no verdict, nor after its nudge: the nudge pushes, and so does the
        # bailing round, before its stop is written
        assert events == [("push", False),
                          ("session", "plan-writer"),
                          ("session", "resume"), ("push", False),
                          ("push", False)]
        assert (slice_dir / "plan_bailout.json").exists()


def test_the_plan_loop_pushes_after_its_own_commits():
    items = [criterion("V02", "The dev cluster runs the new chart.",
                       owed_after="../HelmCharts")]
    writer = ("plan-writer", {"outcome": "done", "summary": "written"},
              plans(HOLD_SECTION, items))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [writer, R_GO])
        after = []
        loop._push_spec = lambda: after.append((commits(loop) or [None])[-1])
        assert run_to_exit(loop) == 0
        assert after == [("commit", "-m", "slice 099: close-out report"),
                         SEED_COMMIT]


def test_status_prints_what_the_spec_repo_has_unpushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        state = {"slice": slice_dir.name, "phase": "writing",
                 "review_rounds": 0, "writer_rounds": 1, "history": [],
                 "spec_unpushed": {
                     "tip": "fedcba9876543210fedc", "ahead": None,
                     "environment": None,
                     "since": "2026-11-13T03:00:00+01:00",
                     "error": "no upstream for main"}}
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert status_lines(slice_dir)[2] == (
            "  spec repo unpushed since 2026-11-13T03:00:00+01:00: "
            "fedcba987654, ? ahead, environment (unset) — no upstream for "
            "main")
        del state["spec_unpushed"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert not [line for line in status_lines(slice_dir)
                    if "unpushed" in line]


def test_the_spec_push_grant_rides_the_detached_plan_loop():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen, parsed = [], []

        def detach(body, log_path):
            body(lambda: None)   # the grandchild's body, run here
            return 4242, 0, ""

        with patched(run_loop, detach=detach), \
                patched(PlanLoop, run=lambda loop: seen.append(loop.spec_push)), \
                contextlib.redirect_stdout(io.StringIO()):
            for flag in (True, False):
                plan_loop.cmd_run(type("Args", (), {
                    "slice_dir": str(slice_dir), "verbose": False,
                    "step": None, "detach": True, "spec_push": flag})())
        assert seen == [True, False]
        argv = ["plan_loop.py", "run", str(slice_dir), "--spec-push",
                "--detach"]
        with patched(plan_loop, cmd_run=lambda args: parsed.append(args)), \
                patched(sys, argv=argv):
            plan_loop.main()
        assert parsed[0].spec_push is True and parsed[0].detach is True



# -- the debrief ----------------------------------------------------------------
#
# The plan-writer and the plan-reviewer are asked for a debrief at their
# hand-back, and the loop keeps each pass's as an entry of its own in
# plan_debrief.json, beside plan_state.json (debrief.py).

DEBRIEF_ASK = ("Before you hand back, add a debrief: a few lines, in your own "
               "words, on how you feel this went for you.")
NO_ANSWER = object()   # a session that never returns


class SessionLoop(ScriptedLoop):
    """ScriptedLoop with the real _spawn: each step's session is faked at
    `run_kc_session`, writing its verdict — none for None — or never
    returning (NO_ANSWER)."""

    def _spawn(self, role, prompt, verdict_path, round_, kind=None):
        # Run outside `run_sessions`, the real _spawn would start an agent.
        assert plan_loop.run_kc_session is not REAL_KC_SESSION, (
            "a SessionLoop reached the real run_kc_session")
        self._pending = (role, Path(verdict_path))
        self.prompts.append((role, prompt))
        return PlanLoop._spawn(self, role, prompt, verdict_path, round_,
                               kind=kind)

    def session(self, prompt, cwd, timeout, agent=None, **kw):
        role, verdict_path = self._pending
        step = self.script.pop(0)
        assert step[0] == role, (step[0], role)
        result = type("R", (), {"session_id": "sess-test", "result_text": "",
                                "is_error": False})()
        if step[1] is NO_ANSWER:
            raise subprocess.TimeoutExpired("kc", timeout)
        if step[1] is not None:
            verdict_path.write_text(json.dumps(step[1]))
        if len(step) > 2:
            step[2](self)
        return 0, result


def run_sessions(loop):
    original = plan_loop.run_kc_session
    plan_loop.run_kc_session = loop.session
    try:
        return run_to_exit(loop)
    finally:
        plan_loop.run_kc_session = original


def plan_debrief(slice_dir):
    data = json.loads((slice_dir / "plan_debrief.json").read_text())
    return [(e["section"], e["round"], e["role"], e.get("words"),
             e.get("why")) for e in data["entries"]]


def debriefs(step, words):
    return (step[0], dict(step[1], debrief=words), *step[2:])


def test_the_planners_are_asked_for_their_debrief():
    agents = run_loop.AGENTS_DIR
    for role in ("plan-writer", "plan-reviewer"):
        text = " ".join((agents / f"{role}.md").read_text().split())
        assert text.count(DEBRIEF_ASK) == 1, role
        assert '"debrief": "your debrief"' in text, role


def test_each_pass_is_an_entry_of_its_own_beside_the_state_file():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = SessionLoop(slice_dir, [
            debriefs(W_DONE, "Nine phases came out naturally.\n"),
            debriefs(R_ISSUES, "Sound, one gap.")])
        assert run_sessions(loop) == 4
        assert run_sessions(SessionLoop(slice_dir, [
            debriefs(W_DONE, "Quick and fair.")])) == 0
        assert plan_debrief(slice_dir) == [
            ("The plan", 1, "Plan writer", "Nine phases came out naturally.",
             None),
            ("The plan", 1, "Plan reviewer", "Sound, one gap.", None),
            ("The plan", 2, "Plan writer", "Quick and fair.",
             "Slice 031 and this plan build the login page differently; "
             "Requirement 1 has no criterion")]
        entries = json.loads(
            (slice_dir / "plan_debrief.json").read_text())["entries"]
        assert [e["step"] for e in entries] == ["write", "review", "write-2"]
        assert not any("debrief" in row
                       for row in load_state(slice_dir)["history"])


def test_the_planners_are_shown_the_timeout_they_run_under():
    """The plan loop dispatches through the run loop's own
    run_kc_session, which closes every prompt with the timeout the call
    passes (`run_loop.timeout_line`) — so each pass passes its role's own,
    and a nudge NUDGE_TIMEOUT."""
    assert REAL_KC_SESSION is run_loop.run_kc_session
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = SessionLoop(slice_dir, [W_DONE, R_GO])
        timeouts = []
        session = loop.session

        def timed(prompt, cwd, timeout, agent=None, **kw):
            timeouts.append((agent, timeout))
            return session(prompt, cwd, timeout, agent=agent, **kw)

        loop.session = timed
        assert run_sessions(loop) == 0
        assert timeouts == [("plan-writer", plan_loop.TIMEOUTS["plan-writer"]),
                            ("plan-reviewer",
                             plan_loop.TIMEOUTS["plan-reviewer"])]
    assert (plan_loop.TIMEOUTS, plan_loop.NUDGE_TIMEOUT) == (
        {"plan-writer": 7200, "plan-reviewer": 3600}, 900)
    assert run_loop.timeout_line(7200, resumed=False).startswith(
        "This session is stopped 2 hours after it starts.")


def test_a_pass_that_handed_back_no_debrief_or_no_verdict_has_neither():
    for payload, want in ((NO_ANSWER, plan_loop.TIMEOUTS["plan-writer"]),
                          (None, None),
                          ({"outcome": "done", "summary": "written"}, None)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            step = ("plan-writer", payload)
            script = ([(*step, write_phases), R_GO]
                      if isinstance(payload, dict) else [step])
            code = run_sessions(SessionLoop(slice_dir, script))
            assert code == (0 if isinstance(payload, dict) else 3)
            entry = json.loads((slice_dir / "plan_debrief.json").read_text())[
                "entries"][0]
            assert (entry["section"], entry["role"], "words" in entry) == (
                "The plan", "Plan writer", False)
            if want is not None:
                assert entry["duration"] == want



# -- the run records (AIWF-183, AIWF-185) ----------------------------------------
#
# The loop keeps plan_state.json whole in the installed plugin's data folder,
# as the run loop keeps state.json, and every history row says when its pass
# began, what it ran on and, for a writer pass, which kind of pass it was.

def records_in(tmp):
    """(the data folder, the patch pointing the run records at it)."""
    data = Path(tmp) / "plugin-data"
    return data, patched(run_loop,
                         plugin_data_dir=lambda tools_dir=None: data)


def spec_slice(tmp):
    """make_slice in a spec repo's `slices/` tree, where the records find
    its spec repo."""
    return make_slice(Path(tmp) / "Specs" / "slices")


def iso(stamp):
    return datetime.fromisoformat(stamp)


def test_the_run_records_hold_the_plan_state_whole_at_every_save():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        folder = run_loop.run_records_dir(slice_dir, data_dir=data)
        assert folder == data / "runs" / "Specs" / slice_dir.name
        seen = []

        def compares(loop):
            seen.append(json.loads((folder / "plan_state.json").read_text())
                        == load_state(slice_dir))

        def writes_and_compares(loop):
            write_phases(loop)
            compares(loop)

        with patch:
            loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writes_and_compares),
                                            (*R_GO, compares)])
            assert run_to_exit(loop) == 0
        assert seen == [True, True]
        mirror = json.loads((folder / "plan_state.json").read_text())
        assert mirror == load_state(slice_dir)
        assert mirror["exit"]["code"] == 0
        log = (slice_dir / "plan_log.txt").read_text()
        assert log.count("[records] run records kept in") == 1
        assert f"[records] run records kept in {folder}\n" in log


def test_a_plan_run_with_no_data_folder_keeps_no_records_and_says_so_once():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = spec_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        log = (slice_dir / "plan_log.txt").read_text()
        assert log.count("[records] no run records kept: the installed "
                         "plugin's data folder cannot be told") == 1


def test_plan_records_that_cannot_be_written_never_stop_the_loop():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        data.write_text("a file where the folder would be\n")
        slice_dir = spec_slice(tmp)
        with patch:
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert load_state(slice_dir)["exit"]["code"] == 0
        log = (slice_dir / "plan_log.txt").read_text()
        failed = [line for line in log.splitlines()
                  if "not written to the run records" in line]
        assert len(failed) == 1, failed
        assert "[records] plan_state.json not written" in failed[0]


def slice_facts(data, slice_dir):
    return json.loads((run_loop.run_records_dir(slice_dir, data_dir=data)
                       / "slice.json").read_text())


def two_criteria(loop):
    write_phases(loop)
    (loop.slice_dir / "verification.json").write_text(json.dumps(
        {"items": [{"id": "V01"}, {"id": "V02"}]}))


def test_the_plan_keeps_the_slices_card_and_title_at_its_start_and_its_size_at_its_end():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        (slice_dir / "slice.md").write_text(
            "---\nissue: P-371\nneeds: 044\n---\n\n# The workflow's labels\n\n## Asks\n")
        folder = run_loop.run_records_dir(slice_dir, data_dir=data)
        folder.mkdir(parents=True)
        # a key another writer put there stays
        (folder / "slice.json").write_text(json.dumps({"close_out": {"entries": 1}}))
        starts = []
        with patch:
            loop = ScriptedLoop(slice_dir, [
                (*W_DONE[:2], lambda lp: (starts.append(slice_facts(data, slice_dir)),
                                          two_criteria(lp))),
                R_GO])
            assert run_to_exit(loop) == 0
        assert starts[0]["card"] == "P-371" and "plan" not in starts[0]
        facts = slice_facts(data, slice_dir)
        assert {k: facts[k] for k in ("slice", "card", "title", "plan", "close_out")} == {
            "slice": slice_dir.name, "card": "P-371", "title": "The workflow's labels",
            "plan": {"phases": 1, "acceptance_criteria": 2},
            "close_out": {"entries": 1}}
        assert facts["plugin_version"] == OURS and iso(facts["updated_at"])


def test_a_slice_md_with_no_issue_line_names_no_card_and_a_bail_keeps_no_size():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        (slice_dir / "slice.md").write_text("# A slice of no card\n")
        with patch, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        facts = slice_facts(data, slice_dir)
        assert (facts["card"], facts["title"]) == (None, "A slice of no card")
        assert "plan" not in facts


def test_the_plan_copies_the_projects_file_class_rules_whole_at_its_start():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        repo = Path(tmp) / "CodeRepo"
        repo.mkdir()
        rc = repo / ".aiworkflowrc"
        rc.write_text('spec_repo = "../Specs"\n[[file_classes]]\nclass = "generated"\n'
                      'paths = ["backend/openapi-cache/**"]\n')
        rules = data / "projects" / "CodeRepo.json"
        with patch:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            loop.repo_root = repo
            assert run_to_exit(loop) == 0
            kept = json.loads(rules.read_text())
            assert kept["repo"] == "CodeRepo" and kept["plugin_version"] == OURS
            assert kept["file_classes"] == [
                {"class": "generated", "paths": ["backend/openapi-cache/**"]}]
            # a removed rule reaches the labeller: none is `[]`, over the last
            rc.write_text('spec_repo = "../Specs"\n')
            (slice_dir / "plan_state.json").unlink()
            loop = ScriptedLoop(slice_dir, [R_GO])
            loop.repo_root = repo
            assert run_to_exit(loop) == 0
            assert json.loads(rules.read_text())["file_classes"] == []
            # a config that does not load keeps nothing, and says so
            rc.write_text('nonsense = 1\n')
            (slice_dir / "plan_state.json").unlink()
            loop = ScriptedLoop(slice_dir, [R_GO])
            loop.repo_root = repo
            assert run_to_exit(loop) == 0
        assert json.loads(rules.read_text())["file_classes"] == []
        assert "[records] the project's file-class rules not kept" in \
            (slice_dir / "plan_log.txt").read_text()


def test_the_plan_reviewers_row_keeps_its_findings_and_a_go_none():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        row = load_state(slice_dir)["history"][-1]
        assert row["role"] == "plan-reviewer"
        assert row["findings"] == [
            {"class": "operator", "headline": OPERATOR["headline"], "gap": False},
            {"class": "blocking", "headline": BLOCKING["headline"], "gap": True}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert "findings" not in load_state(slice_dir)["history"][-1]


def test_a_review_whose_hand_back_has_faults_still_keeps_what_it_found():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        bad = {"class": "blocking", "headline": "A gap with no disposition",
               "body": "It says no proposal."}
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            code = run_to_exit(ScriptedLoop(slice_dir, [
                W_DONE, ("plan-reviewer", {"outcome": "issues", "summary": "x"},
                         finds(bad))]))
        assert code == 3
        assert load_state(slice_dir)["history"][-1]["findings"] == [
            {"class": "blocking", "headline": "A gap with no disposition", "gap": True}]


def kinds(slice_dir):
    return [(h["role"], h["round"], h.get("kind"))
            for h in load_state(slice_dir)["history"]]


def test_every_plan_row_says_when_its_pass_began_what_ran_it_and_its_kind():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_sessions(SessionLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        # a state from an older plugin: its first plugin and its old rows
        # stay as they are
        state = load_state(slice_dir)
        assert kinds(slice_dir) == [("plan-writer", 1, "first"),
                                    ("plan-reviewer", 1, None)]
        old = {k: state["history"][0][k] for k in (
            "ts", "role", "round", "outcome", "summary", "session",
            "transcript", "duration_s")}
        state.update(plugin_version="0.0.1", history=[old,
                                                       state["history"][1]])
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert run_sessions(SessionLoop(slice_dir, [W_DONE])) == 0
        state = load_state(slice_dir)
        assert state["plugin_version"] == "0.0.1"
        assert state["history"][0] == old
        assert kinds(slice_dir)[1:] == [("plan-reviewer", 1, None),
                                        ("plan-writer", 2, "review-fix")]
        for row in state["history"][1:]:
            assert (row["model"], row["effort"]) == \
                plan_loop.MODELS[row["role"]]
            assert row["plugin_version"] == OURS
            assert iso(row["started_at"]) <= iso(row["ts"])


def test_a_fold_pass_and_a_pass_after_questions_are_their_kinds():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []
        assert run_sessions(SessionLoop(slice_dir, [
            W_DONE, (*R_GO, sends(INCOMING)), took(seen)])) == 0
        assert kinds(slice_dir) == [("plan-writer", 1, "first"),
                                    ("plan-reviewer", 1, None),
                                    ("plan-writer", 2, "fold")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_sessions(SessionLoop(slice_dir, [W_Q])) == 4
        # the pass after the writer's own questions is the pass that asked
        assert run_sessions(SessionLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert kinds(slice_dir) == [("plan-writer", 1, "first"),
                                    ("plan-writer", 2, "first"),
                                    ("plan-reviewer", 1, None)]



# -- the steps' kinds, sessions, durations and first lists (t24) ----------------
#
# The plan's steps carry the plan's kinds (D1), each pass's session from its
# start with plan_state.json's in-flight record (AIWF-184, AIWF-188), a done
# step's whole seconds (AIWF-198), and a launch publishes its list before it
# hands back (AIWF-200).

@contextlib.contextmanager
def fake_clock(start=None):
    """The loop's clock and the list's, standing still but where a test
    moves it on (`clock[0] += ...`)."""
    clock = [start or datetime(2026, 11, 20, 9, 0).astimezone()]
    with patched(plan_loop, _now_iso=lambda: clock[0].isoformat()), \
            patched(plan_loop.pilot_progress, _now=lambda: clock[0]):
        yield clock


def advancing(clock, seconds, then=None):
    """A script step's effect: the session took `seconds` of the clock."""
    def effect(loop):
        clock[0] += timedelta(seconds=seconds)
        if then is not None:
            then(loop)
    return effect


def step_of(slice_dir, code):
    return next(s for s in load_state(slice_dir)["progress"]
                if s["code"] == code)


def test_the_plan_loops_steps_carry_the_plans_kinds():
    """D1: the grounding is `plan-grounding`, a writer pass `plan-writer`
    and a review `plan-review`, never the run's `review` — seeded, started
    and in a round past the first alike."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GAPS, W_DONE])
        seeded = []
        loop.on_start = lambda: seeded.append(
            [(s["code"], s["kind"]) for s in load_state(slice_dir)["progress"]])
        assert run_to_exit(loop) == 0
        assert seeded == [[("ground", "plan-grounding"),
                           ("write", "plan-writer"), ("review", "plan-review")]]
        assert [(s["code"], s["kind"]) for s in
                load_state(slice_dir)["progress"]] == [
            ("ground", "plan-grounding"), ("write", "plan-writer"),
            ("review", "plan-review"), ("write-2", "plan-writer")]


class NotingLoop(SessionLoop):
    """SessionLoop whose sessions are noted as a real one's are, by
    `on_session` while the turn runs, each its own id: what plan_state.json
    held as each session started (`at_start`) and once it was noted
    (`noted`)."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.at_start, self.noted = [], []

    def session(self, prompt, cwd, timeout, agent=None, **kw):
        sid = f"sess-{len(self.noted) + 1}"
        self.at_start.append(load_state(self.slice_dir))
        kw["on_session"](sid)
        self.noted.append(load_state(self.slice_dir))
        code, result = super().session(prompt, cwd, timeout, agent, **kw)
        result.session_id = sid
        return code, result


def test_each_passs_session_is_on_its_step_and_in_flight_from_its_start():
    """AIWF-184/188: a pass is in plan_state.json's `in_flight` from its
    dispatch on, and its session, once noted, on its step and in that record
    while it runs; its ruling drops the record and the step keeps it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = NotingLoop(slice_dir, [W_DONE, R_GO])
        assert run_sessions(loop) == 0
        first, second = loop.at_start
        assert first["in_flight"] == {
            "role": "plan-writer", "round": 1,
            "verdict_path": str(slice_dir / "plan_writer_result_r1.json"),
            "session": None, "started_at": first["in_flight"]["started_at"],
            "model": "opus", "effort": "xhigh", "kind": "first"}
        assert second["in_flight"]["role"] == "plan-reviewer"
        assert second["in_flight"]["kind"] is None
        assert [state["in_flight"]["session"] for state in loop.noted] == [
            "sess-1", "sess-2"]
        assert [{s["code"]: s.get("conversations") for s in state["progress"]
                 if s.get("conversations")} for state in loop.noted] == [
            {"write": ["sess-1"]},
            {"write": ["sess-1"], "review": ["sess-2"]}]
        state = load_state(slice_dir)
        assert state["in_flight"] is None
        assert step_of(slice_dir, "ground").get("conversations") is None
        assert [h["session"] for h in state["history"]] == ["sess-1", "sess-2"]
    with tempfile.TemporaryDirectory() as tmp:
        # a pass that times out takes its record with it
        slice_dir = make_slice(tmp)
        loop = NotingLoop(slice_dir, [("plan-writer", NO_ANSWER)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_sessions(loop) == 3
        assert load_state(slice_dir)["in_flight"] is None
        assert step_of(slice_dir, "write")["conversations"] == ["sess-1"]


def test_a_passs_duration_is_its_own_time_and_the_wait_on_the_operator_is_not():
    """AIWF-198: a step is done with the whole seconds its clock ran; the
    exit banks the open stretch, so the days the loop then stands waiting on
    the operator are no time of the step the next pass finishes."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir = make_slice(tmp)
        asked = ("plan-writer", W_Q[1],
                 advancing(clock, 600, asks_questions(QUESTION)))
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, [asked])) == 4
        write = step_of(slice_dir, "write")
        assert (write["state"], write["spent"]) == ("active", 600)
        assert "started" not in write
        clock[0] += timedelta(days=2)       # the operator answers
        assert run_to_exit(ScriptedLoop(slice_dir, [
            ("plan-writer", W_DONE[1], advancing(clock, 300, write_phases)),
            ("plan-reviewer", R_GO[1], advancing(clock, 100))])) == 0
        durations = {s["code"]: s.get("duration")
                     for s in load_state(slice_dir)["progress"]}
        assert durations == {"ground": None, "write": 600, "write-2": 300,
                             "review": 100}


def test_a_killed_loops_step_counts_up_to_its_last_sign_of_life():
    """No exit on record: the stretch the dead loop's step ran is banked up
    to plan_log.txt's last write, read before the rerun writes a line."""
    t0 = datetime(2026, 11, 1, 9, 0).astimezone()
    with tempfile.TemporaryDirectory() as tmp, \
            fake_clock(t0 + timedelta(days=1)):
        slice_dir = make_slice(tmp)
        (slice_dir / "plan_state.json").write_text(json.dumps({
            "slice": slice_dir.name, "phase": "writing", "base": "main",
            "writer_rounds": 1, "review_rounds": 0, "pending_review": None,
            "pending_questions": None, "history": [],
            "progress": [
                {"code": "ground", "label": "Plan · ground", "state": "done"},
                {"code": "write", "label": "Plan · write", "state": "active",
                 "spent": 30, "started": t0.isoformat()},
                {"code": "review", "label": "Plan · review",
                 "state": "pending"}]}))
        log = slice_dir / "plan_log.txt"
        log.write_text("[09:06:40] [plan-writer r1] session starting\n")
        seen = (t0 + timedelta(seconds=400)).timestamp()
        os.utime(log, (seen, seen))
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert step_of(slice_dir, "write")["duration"] == 30 + 400
        assert step_of(slice_dir, "write-2")["duration"] == 0


# -- the grounding's duration --------------------------------------------------

def test_the_grounding_goes_pending_then_active_then_done_with_its_seconds():
    """AIWF-200 and AIWF-198: `--ground pending` lists the grounding before
    it starts; `active` notes its start in the slice's run records, never
    in the slice folder; `done` sends the seconds from that start and
    clears it."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        before = sorted(p.name for p in slice_dir.iterdir())
        held = run_loop.run_records_dir(slice_dir, data_dir=data) \
            / plan_loop.GROUND_CLOCK
        fake = FakePilot()
        with patch, patched(os, environ=no_pilot_env(
                PILOT_TOKEN="t", PILOT_MCP_URL=PILOT_URL)), \
                patched(plan_loop.pilot_progress, OPENER=fake):
            assert progress(slice_dir, "pending") == (0, "", "")
            assert progress(slice_dir, "active") == (0, "", "")
            assert json.loads(held.read_text()) == {
                "started": clock[0].isoformat()}
            clock[0] += timedelta(minutes=7, seconds=5)
            assert progress(slice_dir, "done") == (0, "", "")
            assert not held.exists()
            # a done with no active before it: no start known, no duration
            assert progress(slice_dir, "done") == (0, "", "")
            # a pending clears a start an abandoned grounding left
            assert progress(slice_dir, "active") == (0, "", "")
            assert progress(slice_dir, "pending") == (0, "", "")
            assert not held.exists()
        assert fake.sent == [grounding("pending"), grounding("active"),
                             grounding("done", duration=425),
                             grounding("done"), grounding("active"),
                             grounding("pending")]
        assert sorted(p.name for p in slice_dir.iterdir()) == before
    with tempfile.TemporaryDirectory() as tmp:
        # no run records to keep the start in: done goes with no duration
        slice_dir = spec_slice(tmp)
        fake = FakePilot()
        with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                              PILOT_MCP_URL=PILOT_URL)), \
                patched(plan_loop.pilot_progress, OPENER=fake):
            progress(slice_dir, "active")
            progress(slice_dir, "done")
        assert fake.sent == [grounding("active"), grounding("done")]


def test_ground_start_and_done_time_the_grounding_and_the_preparer():
    """`--ground start` is `pending`, then `active`, two publications in
    that order so that the grounding stands listed before it starts, then
    the preparer's start noted in plan_debrief.json; `--ground done` makes
    the preparer's entry from that start with the words it gave, then sends
    the grounding done with its seconds — the two calls the skill makes,
    where it made six."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        held = run_loop.run_records_dir(slice_dir, data_dir=data) \
            / plan_loop.GROUND_CLOCK
        debrief_path = slice_dir / "plan_debrief.json"
        fake = FakePilot()
        with patch, patched(plan_loop.debrief, _now=lambda: clock[0]), \
                patched(os, environ=no_pilot_env(
                    PILOT_TOKEN="t", PILOT_MCP_URL=PILOT_URL)), \
                patched(plan_loop.pilot_progress, OPENER=fake):
            assert progress(slice_dir, "start") == (0, "", "")
            assert fake.sent == [grounding("pending"), grounding("active")]
            assert json.loads(held.read_text()) == {
                "started": clock[0].isoformat()}
            assert json.loads(debrief_path.read_text()) == {
                "ground": {"started": clock[0].isoformat()}}
            # the preparer gives its words, and returns 4m10s later
            plan_loop.debrief.ground_words(debrief_path, "Grounded it.")
            clock[0] += timedelta(minutes=4, seconds=10)
            assert progress(slice_dir, "done") == (0, "", "")
            assert fake.sent[2:] == [grounding("done", duration=250)]
            assert not held.exists()
            data_ = json.loads(debrief_path.read_text())
            assert "ground" not in data_
            [entry] = data_["entries"]
            assert (entry["step"], entry["role"], entry["duration"],
                    entry["words"]) == ("ground", "Plan preparer", 250,
                                        "Grounded it.")
            # a second done makes no second entry, and still publishes
            assert progress(slice_dir, "done") == (0, "", "")
            assert len(json.loads(debrief_path.read_text())["entries"]) == 1
            assert fake.sent[3:] == [grounding("done")]
        assert not (slice_dir / "plan_log.txt").exists()


def test_ground_done_after_the_old_skills_debrief_end_makes_no_second_entry():
    """A session still on the skill text before `start` and `done` took the
    debrief's calls: `pending`, `active`, `debrief.py ground --start`, the
    dispatch, `debrief.py ground --end`, then `--ground done`. Its `done`
    finds the end given, makes no entry of its own, and exits 0; `pending`
    and `active` touch no debrief."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        debrief_path = slice_dir / "plan_debrief.json"
        fake = FakePilot()
        with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                              PILOT_MCP_URL=PILOT_URL)), \
                patched(plan_loop.pilot_progress, OPENER=fake):
            assert progress(slice_dir, "pending") == (0, "", "")
            assert progress(slice_dir, "active") == (0, "", "")
            assert not debrief_path.exists()
            assert plan_loop.debrief.main(
                ["ground", str(slice_dir), "--start"]) == 0
            assert plan_loop.debrief.main(
                ["ground", str(slice_dir), "--end"]) == 0
            before = debrief_path.read_text()
            assert progress(slice_dir, "done") == (0, "", "")
        assert debrief_path.read_text() == before
        assert len(json.loads(before)["entries"]) == 1
        assert fake.sent == [grounding("pending"), grounding("active"),
                             grounding("done")]


# -- a launch's first list -----------------------------------------------------

def launch_plan(slice_dir, driver_list, mode="ok"):
    """`run --detach` with a loop that has written `driver_list` and
    started on it by the time the launcher reads the state: what the
    launcher printed, and what reached Pilot."""
    def detach(body, log_path):
        path = slice_dir / "plan_state.json"
        state = json.loads(path.read_text()) if path.exists() else {
            "slice": slice_dir.name}
        state["progress"] = driver_list
        path.write_text(json.dumps(state))
        return 4242, 0, ""

    sent = []

    def opener(request, timeout=None):
        steps = json.loads(request.data)["params"]["arguments"]["steps"]
        sent.append(steps)
        if mode == "refused":
            raise urllib.error.URLError("Connection refused")
        return FakePilot()(request)

    out = io.StringIO()
    with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                          PILOT_MCP_URL=PILOT_URL)), \
            patched(plan_loop.pilot_progress, OPENER=opener), \
            patched(run_loop, detach=detach), contextlib.redirect_stdout(out):
        plan_loop.cmd_run(type("Args", (), {
            "slice_dir": str(slice_dir), "verbose": False, "step": None,
            "detach": True})())
    return out.getvalue(), sent


def test_a_fresh_plan_launch_lists_its_steps_pending_before_it_hands_back():
    """AIWF-200: the launcher sends the loop's seeded list with every step
    not done pending — the grounding stays done — whatever the loop started
    meanwhile, before its `next:` line; a refused send never fails it."""
    begun = [
        {"code": "ground", "label": "Plan · ground", "state": "done",
         "kind": "plan-grounding"},
        {"code": "write", "label": "Plan · write", "state": "active",
         "kind": "plan-writer", "started": "2026-11-20T09:00:00+01:00",
         "conversations": ["sess-1"]},
        {"code": "review", "label": "Plan · review", "state": "pending",
         "kind": "plan-review"}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        out, sent = launch_plan(slice_dir, begun)
        assert out.splitlines()[-2].startswith("next: ")
        assert sent == [[
            {"code": "ground", "label": "Plan · ground", "state": "done",
             "kind": "plan-grounding", "marked": False, "conversations": []},
            {"code": "write", "label": "Plan · write", "state": "pending",
             "kind": "plan-writer", "marked": False,
             "conversations": ["sess-1"]},
            {"code": "review", "label": "Plan · review", "state": "pending",
             "kind": "plan-review", "marked": False, "conversations": []}]]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        out, sent = launch_plan(slice_dir, begun, mode="refused")
        assert len(sent) == 1 and out.splitlines()[-2].startswith("next: ")
        assert "[launch] Pilot progress not published: no answer" in (
            slice_dir / "plan_log.txt").read_text()


def test_a_plan_reruns_launch_lists_its_steps_as_they_stood_before_it():
    """A rerun's launcher sends the list plan_state.json held before the
    loop was spawned: done steps done, the step the stop left active still
    active, the rest pending — not what the loop has moved on to since."""
    stood = [
        {"code": "ground", "label": "Plan · ground", "state": "done",
         "kind": "plan-grounding"},
        {"code": "write", "label": "Plan · write", "state": "done",
         "kind": "plan-writer", "duration": 900, "spent": 900},
        {"code": "review", "label": "Plan · review", "state": "active",
         "kind": "plan-review", "spent": 200, "conversations": ["sess-2"]}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "plan_state.json").write_text(json.dumps({
            "slice": slice_dir.name, "phase": "adjudicating",
            "progress": stood, "exit": {"code": 4, "ts": "t"}}))
        moved = [dict(stood[0]), dict(stood[1]),
                 dict(stood[2], state="done", duration=200),
                 {"code": "write-2", "label": "Plan · write 2",
                  "state": "active", "kind": "plan-writer"}]
        out, sent = launch_plan(slice_dir, moved)
        assert out.splitlines()[-2].startswith("next: ")
        assert sent == [[
            {"code": "ground", "label": "Plan · ground", "state": "done",
             "kind": "plan-grounding", "marked": False, "conversations": []},
            {"code": "write", "label": "Plan · write", "state": "done",
             "kind": "plan-writer", "duration": 900, "marked": False,
             "conversations": []},
            {"code": "review", "label": "Plan · review", "state": "active",
             "kind": "plan-review", "marked": False,
             "conversations": ["sess-2"]}]]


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
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
