"""The driver's loop with its sessions scripted: the loops themselves, the steps
of a script, and a run or a command of the driver followed to its exit. Stdlib
only.
"""

import contextlib
import io
import json
import re
import subprocess
import types
from pathlib import Path

import detached_run
import driver_config
import kc_session
import loop_git
import loop_halts
import over_a_stop
import project_config
from loop_errors import Bailout
from testkit_driver import REAL_KC_SESSION, RunLoop, patched, run_loop
from testkit_git import FakeGit, sh
from testkit_slice import reported


class ScriptedLoop(RunLoop):
    """RunLoop with _spawn replaced by a script of (role, verdict[, effect])
    steps and the test gate replaced by a scripted green/red sequence
    (default green once the sequence is exhausted). `effect` is called with
    the loop and stands in for what the session would have done on disk.

    A red gate's measurement re-gates the tree and runs the red commands on
    the merge base: the re-gate answers from `regates` (red once spent: the
    red reproduces), the base worktree's `kc project setup` from
    `base_setup_rcs` (0 once spent), each command on the base from
    `base_gates` (green once spent: the red is the phase's), so a red goes
    to the test-fixer unless a test says otherwise."""

    def __init__(self, slice_dir, script, resume=False, gates=None,
                 doc_gates=None, repo_root=None, sweep_reds=None,
                 wrap_ups=None, wrap_gates=None, setup_rcs=None,
                 regates=None, base_gates=None, base_setup_rcs=None,
                 bare_gates=None, delivery_gates=None, commands=None,
                 ask_push=None):
        super().__init__(Path(slice_dir), resume=resume, ask_push=ask_push)
        if repo_root is not None:
            self.repo_root = Path(repo_root)
        # Delivery's gate, green once spent: red or green per run, over the
        # repos in turn. And the project's delivery commands: what each run
        # of one comes to, an exit code, None for one past the driver's cap,
        # or a call given (loop, env, log path) that returns either; 0 once
        # its list is spent. Keyed by the command.
        self.delivery_gates = list(delivery_gates or [])
        self.delivery_gate_calls = []              # (repo, green)
        self.commands = {cmd: list(ends) for cmd, ends in
                         (commands or {}).items()}
        self.command_calls = []                    # (cmd, cwd, env)
        self.script = list(script)
        self.spawned = []    # (role, phase, round, outcome)
        self.prompts = []    # (role, prompt)
        self.gates = list(gates or [])
        self.regates = list(regates or [])
        self.base_gates = list(base_gates or [])
        self.base_runs = []   # (argv, cwd) of each command run on the base
        # The merge base worktree's `kc project setup`: an exit code or an
        # exception to raise per measurement, in order (0 once spent).
        self.base_setup_rcs = list(base_setup_rcs or [])
        self.base_setups = []   # (argv, cwd) of each
        self.gate_calls = []
        self.gate_merge_bases = []   # the review range's base each gate took
        self.doc_gates = list(doc_gates or [])
        self.doc_gate_calls = []
        self.sweep_reds = set(sweep_reds or [])   # (component, verb) → red
        self.sweep_calls = []                     # (root, component, verb)
        self.fake_git = FakeGit(
            spec_root=str(loop_git.spec_root_for(self.slice_dir) or ""))
        # With `test_phase` off nobody but the driver pushes.
        with contextlib.suppress(project_config.ConfigError):
            self.fake_git.counts_landings = not project_config.load(
                self.repo_root).test_phase
        self.git = self.fake_git
        self.git_ok = self.fake_git.ok
        self.git_raw = self.fake_git.raw
        self.sleeps = []
        self.gate_cwds = []   # where each scripted gate ran
        # A shared repo's phase worktrees go under the test's own tmp dir.
        spec_root = loop_git.spec_root_for(self.slice_dir)
        self.worktree_root = ((spec_root.parent if spec_root
                               else self.slice_dir) / "scratch" / "worktrees")
        # The wrap-up is dispatched through a path of its own, straight to
        # `run_kc_session` — never `_spawn` — so its sessions are faked at
        # that seam (`run`): a script of (payload[, effect]) steps, and a
        # wrap-up nobody scripted answers `done` having done nothing.
        self.wrap_ups = list(wrap_ups or [])
        self.wrap_up_sessions = []
        # The wrap-up's gate in a sibling: each `test` green, or red; its lint
        # and its build are green, and not among the calls.
        self.wrap_gates = list(wrap_gates or [])
        self.wrap_gate_calls = []                  # (argv, cwd)
        # The wrap-up's run of a red command on the primary's base, without
        # its commits: green (once spent), red, or "timeout".
        self.bare_gates = list(bare_gates or [])
        self.bare_gate_calls = []                  # argv
        # The run-start `kc project setup`: an exit code or an exception to
        # raise per run, in order (0 once spent).
        self.setup_rcs = list(setup_rcs or [])
        self.setup_runs = []                       # (argv, cwd, spawns so far)

    @contextlib.contextmanager
    def _faked_sessions(self):
        outer = kc_session.run_kc_session

        def route(prompt, cwd, timeout, agent=None, **kw):
            if agent == "wrap-up":
                return self._wrap_up_session(prompt, cwd, timeout,
                                             agent=agent, **kw)
            # No loop under test reaches the real thing: a dispatch path
            # that goes round `_spawn` and that no test faked would start an
            # agent from the suite.
            assert outer is not REAL_KC_SESSION, (
                f"a test reached the real run_kc_session (agent {agent!r})")
            return outer(prompt, cwd, timeout, agent=agent, **kw)

        with patched(kc_session, run_kc_session=route), \
                patched(loop_git, WORKTREE_ROOT=self.worktree_root):
            yield

    def _stand(self, *args):
        """No row beside a repo whose git is scripted (RealGitLoop has it)."""

    def run(self):
        with self._faked_sessions():
            return super().run()

    def fixes(self):
        with self._faked_sessions():
            return super().fixes()

    def _wrap_up_session(self, prompt, cwd, timeout, agent=None, model=None,
                         effort=None, resume_session=None, extra_env=None,
                         flags=None, progress=None, on_session=None):
        step = (self.wrap_ups.pop(0) if self.wrap_ups
                else ({"outcome": "done", "summary": "nothing to do"},))
        payload = step[0]
        self.wrap_up_sessions.append({
            "prompt": prompt, "cwd": cwd, "timeout": timeout, "agent": agent,
            "model": model, "effort": effort, "flags": list(flags or ()),
            "resume": resume_session, "env": dict(extra_env or {})})
        result = kc_session.SessionResult()
        result.session_id = f"sess-wrap-{len(self.wrap_up_sessions)}"
        if on_session:
            on_session(result.session_id)
        # what the session did on disk, whatever it answered after
        if len(step) > 1:
            step[1](self)
        if callable(payload):       # a verdict that says what it did
            payload = payload()
        # the verdict file the dispatch names: the first wrap-up's, or the
        # fixes pass's
        named = re.search(r"Write your verdict to (\S+\.json)", prompt)
        verdict_path = (Path(named.group(1)) if named
                        else self.slice_dir / "wrap_up_result.json")
        if payload is TIMED_OUT:
            raise subprocess.TimeoutExpired("kc", timeout)
        if isinstance(payload, tuple) and payload[0] is TIMED_OUT:
            verdict_path.write_text(json.dumps(payload[1]))
            raise subprocess.TimeoutExpired("kc", timeout)
        if payload in (SESSION_LIMIT_TEXT, WEEKLY_LIMIT_TEXT):
            result.error_text = payload   # a failed turn's, and no reply
            return 1, result
        if isinstance(payload, str):
            result.result_text = payload
            return 1, result
        verdict_path.write_text(json.dumps(payload))
        result.result_text = payload.get("summary") or "verdict written"
        return 0, result

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        if argv[2] != "test":
            return 0
        green = self.wrap_gates.pop(0) if self.wrap_gates else True
        self.wrap_gate_calls.append((list(argv), str(cwd)))
        log_file.write("wrap-up gate output\n")
        return 0 if green else 1

    def _delivery_exec(self, cmd, cwd, env, log_path, halt_where):
        self.command_calls.append((cmd, Path(cwd), dict(env)))
        log_path.write_text(f"{cmd}: its output\n")
        ends = self.commands.get(cmd)
        end = ends.pop(0) if ends else 0
        return end(self, env, log_path) if callable(end) else end

    def _doc_gate_exec(self, argv, log_file, env=None, root=None):
        green = self.bare_gates.pop(0) if self.bare_gates else True
        self.bare_gate_calls.append(list(argv))
        if green == "timeout":
            raise subprocess.TimeoutExpired(argv, driver_config.GATE_TIMEOUT)
        log_file.write("on the base\n")
        return 0 if green else 1

    def _setup_exec(self, argv, cwd, log_file):
        self.setup_runs.append((list(argv), Path(cwd), len(self.spawned)))
        rc_ = self.setup_rcs.pop(0) if self.setup_rcs else 0
        if isinstance(rc_, BaseException):
            raise rc_
        log_file.write(f"{' '.join(argv)}: exit {rc_}\n")
        return rc_

    def _sleep(self, seconds):
        self.sleeps.append(seconds)

    def _assert_agents(self):
        pass  # the real assertion has its own unit test

    def _git_attempt(self, *args, root):
        self.git(*args, root=root, check=False)
        return (self.fake_git.attempts.pop(0) if self.fake_git.attempts
                else (0, "Fast-forward"))

    def _run_gate(self, phase_id, ps, outputs, target, merge_base,
                  rerun=None):
        if target.gate_argv is None:
            return True, None
        self.gate_merge_bases.append(merge_base)
        ps["gate_runs"] += 1
        if rerun is not None:
            green = self.regates.pop(0) if self.regates else False
        else:
            green = self.gates.pop(0) if self.gates else True
        self.gate_calls.append((phase_id, green))
        self.gate_cwds.append(Path(target.gate_cwd))
        log_path = outputs / f"gate_r{ps['gate_runs']}.log"
        log_path.write_text("gate output\n")
        if green:
            ps["gate_green_commit"] = self.git("rev-parse", "HEAD",
                                               root=target.work_root)
            ps["gate_green_log"] = str(log_path)
        self._record(phase_id, "gate", ps["gate_runs"],
                     "green" if green else "red", "", None, 0)
        return green, log_path

    def _base_setup_exec(self, argv, cwd, log_file):
        self.base_setups.append((list(argv), Path(cwd)))
        rc_ = self.base_setup_rcs.pop(0) if self.base_setup_rcs else 0
        if isinstance(rc_, BaseException):
            raise rc_
        log_file.write(f"{' '.join(argv)}: exit {rc_}\n")
        return rc_

    def _base_exec(self, argv, cwd, log_file, env=None):
        green = self.base_gates.pop(0) if self.base_gates else True
        self.base_runs.append((list(argv), Path(cwd)))
        log_file.write(f"{' '.join(argv)} on the base\n")
        return 0 if green is True else 1 if green is False else green

    def _run_doc_gate(self, ds, stem="doc_gate", role="doc-gate", label=None,
                      also=None, older=None, at=None, root=None):
        ds["gate_runs"] += 1
        if at is not None:
            at["cmd"] = "kc project test --project app"
        if role == "delivery-gate":
            green = self.delivery_gates.pop(0) if self.delivery_gates else True
            self.delivery_gate_calls.append((Path(root).name, green))
        else:
            green = self.doc_gates.pop(0) if self.doc_gates else True
            self.doc_gate_calls.append(green)
        log_path = self.slice_dir / f"{stem}_r{ds['gate_runs']}.log"
        log_path.write_text("doc gate output\n")
        if green == "timeout":
            # as the real `_doc_gate_cmd` stops on a command past the cap
            raise Bailout(
                "timeout", details="doc gate `kc project test` exceeded "
                          f"{driver_config.GATE_TIMEOUT}s (output in {log_path})")
        self._record(None, role, ds["gate_runs"],
                     "green" if green else "red", "", None, 0)
        return green, log_path

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        green = (component, verb) not in self.sweep_reds
        self.sweep_calls.append((str(root), component, verb))
        log_path = out_dir / f"{root.name}_{component}_{verb}.log"
        log_path.write_text("sweep output\n")
        return {"repo": str(root), "component": component, "verb": verb,
                "outcome": "green" if green else "red", "green": green,
                "log": str(log_path), "duration_s": 0}

    def _spawn(self, role, prompt, cwd, verdict_path, phase_id, round_,
               agent=None, display=None, kind=None, cycle=None):
        # The real _spawn's preamble, kept in step so the scripted loop
        # exercises the resume's stop entries, the salvage of an interrupted
        # round, and the spec tree's base assertion.
        self._report_bailouts()
        verdict_path = Path(verdict_path)
        salvaged = self._salvage_reattach(role, phase_id, verdict_path, "[t]")
        if salvaged is not None:
            verdict, session = salvaged
            self.state["in_flight"] = self._reattach
            self._record(phase_id, role, round_, verdict["outcome"],
                         verdict.get("summary", ""), session, 0)
            return verdict, session
        self._assert_spec_on_base()
        self._assert_current()
        prompt, resume_session = self._resolve_reattach(
            role, phase_id, prompt, verdict_path, "[t]")
        self.state["in_flight"] = self._reattach    # nothing dies in here
        assert self.script, f"unexpected extra spawn: {role} (P{phase_id})"
        step = self.script.pop(0)
        want_role, verdict = step[0], step[1]
        self.prompts.append((role, prompt))
        assert role == want_role, (
            f"expected spawn of {want_role}, driver asked for {role} "
            f"(P{phase_id}, round {round_})"
        )
        self.spawned.append((role, phase_id, round_, verdict["outcome"],
                             resume_session))
        self._record(phase_id, role, round_, verdict["outcome"],
                     verdict.get("summary", ""), "sess-test", 1,
                     extra={**{k: verdict[k] for k in ("findings", "refuted")
                               if verdict.get(k)},
                            **({"cycle_round": cycle} if cycle else {})})
        if len(step) > 2:
            step[2](self)
        return verdict, "sess-test"


class SpawningLoop(ScriptedLoop):
    """ScriptedLoop with the REAL _spawn — `run_kc_session` is faked instead,
    so everything inside _spawn (verdict reading, nudges, the session-limit
    wait) is exercised. A script step is the usual (role, verdict dict), or
    (role, text) for a session that produced only that text and no verdict.
    A nudge consumes a step of its own; answer it with SWALLOWED (or "") for
    a send the harness ate for its stopped-task recovery — which, for a
    verdict nudge, buys a mid-wait recovery resume of the same session."""

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.sessions = []
        self.session_prompts = []
        self.session_flags = []
        self.session_resumes = []   # (role, resume_session, timeout)
        self.session_envs = []      # (role, extra_env)
        self._pending = None

    def _spawn(self, role, prompt, cwd, verdict_path, phase_id, round_,
               agent=None, display=None, kind=None, cycle=None):
        self._pending = (role, Path(verdict_path))
        verdict, session = RunLoop._spawn(
            self, role, prompt, cwd, Path(verdict_path), phase_id, round_,
            agent=agent, display=display, kind=kind, cycle=cycle)
        self.prompts.append((role, prompt))
        self.spawned.append((role, phase_id, round_, verdict["outcome"],
                             None))
        return verdict, session

    def run_kc_session(self, prompt, cwd, timeout, agent=None, model=None,
                       effort=None, resume_session=None, extra_env=None,
                       flags=None, progress=None, on_session=None):
        role, verdict_path = self._pending
        assert self.script, f"unexpected extra session: {role}"
        step = self.script.pop(0)
        want_role, payload = step[0], step[1]
        assert role == want_role, (
            f"expected a {want_role} session, driver ran {role}")
        self.sessions.append((role, payload, model, effort))
        self.session_prompts.append((role, prompt))
        self.session_flags.append((role, list(flags or ())))
        self.session_resumes.append((role, resume_session, timeout))
        self.session_envs.append((role, dict(extra_env or {})))
        result = kc_session.SessionResult()
        result.session_id = f"sess-{len(self.sessions)}"
        if on_session:
            on_session(result.session_id)
        if payload is TIMED_OUT:
            raise subprocess.TimeoutExpired("kc", timeout)
        if isinstance(payload, tuple) and payload[0] is TIMED_OUT:
            verdict_path.write_text(json.dumps(payload[1]))
            raise subprocess.TimeoutExpired("kc", timeout)
        if isinstance(payload, tuple) and payload[0] is EXITED:
            _, returncode, verdict = payload
            verdict_path.write_text(json.dumps(verdict))
            result.result_text = verdict.get("summary") or "verdict written"
        elif payload in (SESSION_LIMIT_TEXT, WEEKLY_LIMIT_TEXT):
            result.error_text = payload   # a failed turn's, and no reply
            returncode = 1
        elif isinstance(payload, str):
            result.result_text = payload
            returncode = 1
        else:
            verdict_path.write_text(json.dumps(payload))
            # A real turn always answers with something; an empty response is
            # the harness's no-op, so the default here is never empty.
            result.result_text = payload.get("summary") or "verdict written"
            returncode = 0
        # The effect runs either way: what a session left on disk is as much
        # a fact about one that wrote no verdict as about one that did.
        if len(step) > 2:
            step[2](self)
        return returncode, result


SESSION_LIMIT_TEXT = ("You've hit your session limit · resets 10:10pm "
                      "(Europe/Amsterdam)")
WEEKLY_LIMIT_TEXT = ("You've hit your weekly limit · resets 11am "
                     "(Europe/Amsterdam)")
TIMED_OUT = object()   # a script step whose session never returns
EXITED = object()      # a script step whose session returns a chosen rc


def run_to_exit(loop):
    try:
        loop.run()
    except SystemExit as e:
        return e.code
    raise AssertionError("run() did not exit")


V = {
    "exec_done": ("code-writer", {"outcome": "done", "summary": "built"}),
    "review_signoff": ("code-reviewer", {"outcome": "signoff",
                                         "summary": "ok"}),
    "review_issues": ("code-reviewer", {"outcome": "issues",
                                        "summary": "gaps"}),
    "test_clean": ("test-agent", {"outcome": "clean",
                                  "summary": "all verified"}),
    "doc_done": ("doc-writer", {"outcome": "done", "summary": "docs done"}),
}

# The tail every completed slice runs after its review: docs → test. The
# wrap-up before them is not scripted here (`ScriptedLoop.wrap_ups`).
TAIL = [V["doc_done"], V["test_clean"]]


class RealGitLoop(ScriptedLoop):
    """ScriptedLoop over real git. Nothing is fetched: the repos have no
    origin."""

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.git = types.MethodType(RunLoop.git, self)
        self.git_ok = types.MethodType(RunLoop.git_ok, self)
        self.git_raw = types.MethodType(RunLoop.git_raw, self)

    def _fetch_origin(self, root):
        pass

    def _stand(self, *args):
        RunLoop._stand(self, *args)

    def _git_attempt(self, *args, root):
        return RunLoop._git_attempt(self, *args, root=root)


class FetchingLoop(RealGitLoop):
    """RealGitLoop that fetches every repo with an origin, as the driver
    does."""

    def _fetch_origin(self, root):
        if sh(root, "remote"):
            RunLoop._fetch_origin(self, root)


def fixer_in(sib, slice_dir, works, rec=None):
    """The test-fixer's round on a red of the full run's in the sibling, over
    real git, taken up from `rec` where a stop left it open: the session does
    `works`, a call given the loop, and answers `issues` with the commits that
    returns. Returns the round's record."""
    verdict = {"outcome": "issues", "placed": "in_slice", "commits": [],
               "summary": "the slice's"}

    def session(loop):
        verdict["commits"] = reported(sib, *works(loop))

    r = RealGitLoop(slice_dir, [("test-fixer", verdict, session)],
                    repo_root=sib.parent / "repo")
    r.state = {"history": [], "bases": {str(sib): "main"}, "phases": {},
               "base_dispatches": [rec] if rec else [],
               "gate_sweep": {"run": 1}, "test_fixer_rounds": 1}
    r._sweep_fixer_prompt = lambda *args: "fix it"
    if rec:
        over_a_stop.look(r)        # a resume's first work
    return r._fix_sweep_red(1, {
        "repo": str(sib), "component": "chart", "verb": "test",
        "outcome": "red", "log": str(slice_dir / "a.log")}, rec)


def call(cmd, **args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            cmd(type("Args", (), args)())
        except SystemExit as e:
            return e.code, out.getvalue(), err.getvalue()
    raise AssertionError(f"{cmd.__name__} did not exit")


def wait(slice_dir, for_seconds=0):
    """`wait` with no floor under its `--for`, so a test on a live driver
    need not wait one out."""
    with patched(detached_run, wait_floor=lambda: 0):
        return call(run_loop.cmd_wait, slice_dir=str(slice_dir),
                    for_seconds=for_seconds)


@contextlib.contextmanager
def halt_file(tmp):
    """The halt file's path for this test, pointed at by the module — absent
    until the test (or a script step's effect) touches it."""
    path = Path(tmp) / "quota-limit-halt-requested"
    with patched(loop_halts, HALT_FILE=path):
        yield path


def dry_run_repo(tmp):
    """The code repo a dry run resolves in — one with a kc manifest, as the
    repo a slice runs from always has."""
    root = Path(tmp) / "repo"
    (root / ".kubecoder").mkdir(parents=True)
    (root / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
    return root


def dry_run_from(loop, repo_root):
    """(exit code, stdout, stderr) of a dry run started in `repo_root`."""
    loop.repo_root = Path(repo_root)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            run_loop.cmd_dry_run(loop)
        except SystemExit as e:
            return e.code, out.getvalue(), err.getvalue()
    return 0, out.getvalue(), err.getvalue()


def same_repos(loop, before):
    """The repos a stopped loop, `before`, left, for the one that resumes
    it."""
    for name in ("refs", "parents", "branch_at", "dirty_roots", "toplevels",
                 "spec_head", "specs_committed", "spec_snapshots"):
        setattr(loop.fake_git, name, getattr(before.fake_git, name))


def raises_the_halt(path):
    """A script step's effect: Pilot's halt begins while the session works."""
    def effect(loop):
        path.touch()
    return effect


class SpawningRealLoop(SpawningLoop, RealGitLoop):
    """RealGitLoop with the real `_spawn`, its sessions faked."""


def run_real(r):
    """`r`'s run or resume with its sessions faked: its exit code."""
    with patched(kc_session, run_kc_session=r.run_kc_session), \
            contextlib.redirect_stderr(io.StringIO()):
        return run_to_exit(r)


def roles(loop):
    return [role for role, *_ in loop.spawned]


def agent_prompt(r, nth=0):
    """The nth acceptance round's dispatch."""
    return [p for role, p in r.prompts if role == "test-agent"][nth]
