"""The plan loop with its sessions scripted or faked, the slice it plans, and what each pass
leaves there: the scripts' usual steps, the hand-backs, a sibling's ruling. Stdlib only.
"""

import contextlib
import io
import json
import subprocess
from pathlib import Path

import detached_run
import kc_session
import loop_locks
import plan_loop
import plugin_install
from plan_loop import PlanLoop
from planning_basics import VERDICTS
from testkit_driver import REAL_KC_SESSION, environment_id, patched
from testkit_loop import call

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


def quiet(loop):
    """The loop run to its exit with stdout and stderr captured: (code,
    stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = run_to_exit(loop)
    return code, out.getvalue(), err.getvalue()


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


def held_by(slice_dir, name, environment):
    """`name` in the slice folder, held as a live loop in `environment`
    holds it — a SliceLock of its own, beside the loop under test."""
    lock = loop_locks.SliceLock(slice_dir / name)
    with environment_id(environment):
        assert lock.acquire() is None
    return lock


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


def commits(loop):
    return [c for c in loop.git_calls if c[:1] == ("commit",)]


SEED_COMMIT = ("commit", "-m", "slice 099: seed close-out outstanding actions")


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
        self.saved = plugin_install.INSTALLED_PLUGINS
        plugin_install.INSTALLED_PLUGINS = self.path
        return self

    def __exit__(self, *exc):
        plugin_install.INSTALLED_PLUGINS = self.saved
        return False


INCOMING = ("- Ruling (2026-11-15), from slice 038's planning: the export "
            "goes through the queue.\n"
            "  > **AIWF-1 — Export through the queue**\n"
            "  >\n"
            "  > The card's description.\n")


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


class RealGitLoop(ScriptedLoop):
    """ScriptedLoop on the real git of the spec repo the test made."""

    def git(self, *args):
        self.git_calls.append(args)
        return PlanLoop.git(self, *args)

    def git_raw(self, *args):
        self.git_calls.append(args)
        return PlanLoop.git_raw(self, *args)


def wait(slice_dir, for_seconds=0):
    """`wait` with no floor under its `--for`, as testkit_loop's."""
    with patched(detached_run, wait_floor=lambda: 0):
        return call(plan_loop.cmd_wait, slice_dir=str(slice_dir),
                    for_seconds=for_seconds)


def plan_record(tmp, exit_=None):
    slice_dir = Path(tmp) / "099_test_slice"
    slice_dir.mkdir()
    state = {"slice": slice_dir.name, "phase": "adjudicating"}
    if exit_ is not None:
        state["exit"] = exit_
    (slice_dir / "plan_state.json").write_text(json.dumps(state))
    return slice_dir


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
        result = kc_session.SessionResult()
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


NO_ANSWER = object()   # a session that never returns


class SessionLoop(ScriptedLoop):
    """ScriptedLoop with the real _spawn: each step's session is faked at
    `run_kc_session`, writing its verdict — none for None — or never
    returning (NO_ANSWER)."""

    def _spawn(self, role, prompt, verdict_path, round_, kind=None):
        # Run outside `run_sessions`, the real _spawn would start an agent.
        assert kc_session.run_kc_session is not REAL_KC_SESSION, (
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
    original = kc_session.run_kc_session
    kc_session.run_kc_session = loop.session
    try:
        return run_to_exit(loop)
    finally:
        kc_session.run_kc_session = original


def records_in(tmp):
    """(the data folder, the patch pointing the run records at it)."""
    data = Path(tmp) / "plugin-data"
    return data, patched(plugin_install,
                         plugin_data_dir=lambda tools_dir=None: data)


def spec_slice(tmp):
    """make_slice in a spec repo's `slices/` tree, where the records find
    its spec repo."""
    return make_slice(Path(tmp) / "Specs" / "slices")


def step_of(slice_dir, code):
    return next(s for s in load_state(slice_dir)["progress"]
                if s["code"] == code)
