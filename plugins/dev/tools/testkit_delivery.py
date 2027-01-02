"""A slice at Delivery's door, in real git with a bare origin for each repo: the
loop that takes it through, the project's `[delivery]` table and its commands,
what a test-fixer does there, what another hand pushes, and what is read of a
round behind it. Stdlib only.
"""

import contextlib
import io
import itertools
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import delivery_record
import delivery_told
import loop_git
from loop_errors import Bailout
from testkit_driver import PROJECT, RunLoop, patched
from testkit_git import local_commit, plain_git, sh, with_origin
from testkit_loop import FetchingLoop, run_to_exit
from testkit_project_command import fence
from testkit_slice import load_state, make_slice, rc

APP_TEST = "kc project test --project app"
FOLLOW, WRAP, SCAN = "follow-build", "roll-check -- push", "scan"


def conf(app=("follow",), deploy=("follow",), test=True, take=True, lease=True,
         push=True, table=True):
    """The `.aiworkflowrc` of a project whose `[delivery]` table names the
    given commands for the two repos."""
    named = {"follow": f'follow = "{FOLLOW}"', "push": f'push = "{WRAP}"',
             "before": f'before = ["{SCAN}"]'}
    lines = [rc(test=test, doc=False, push=push)]
    if lease or take:
        lines += ["[devlock]"]
        lines += ['lease = "scripts/.devlock.lock"'] if lease else []
        lines += ["take_origin = true"] if take else []
    if table:
        lines += ["[delivery]", *(named[key] for key in app)]
        if deploy:
            lines += ["[[delivery.repos]]", 'path = "../Deploy"',
                      *(named[key] for key in deploy)]
    return "\n".join(lines) + "\n"


class DoorLoop(FetchingLoop):
    """FetchingLoop that keeps what the driver did in the order it did it:
    `did` has each gate, command, push, sweep and fixer with the repo's name,
    and whether the lease was held is `leased` for each push and command. A
    red of `delivery_gates` is on `gate_cmd`; `gate_at` has a call to make as
    the nth run of the gate starts."""

    gate_cmd = APP_TEST

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.did, self.leased, self.gate_at = [], [], {}

    def _run_doc_gate(self, ds, *args, root=None, at=None, older=None, **kw):
        n = len(self.delivery_gate_calls) + 1
        if n in self.gate_at:
            self.gate_at[n](self)
        self.did.append(f"gate {Path(root or self.repo_root).name}")
        if self.gate_cmd in (older or {}):      # what it is told to pass over
            ds["gate_runs"] += 1
            self.delivery_gate_calls.append((Path(root).name, "older"))
            self._record(None, "delivery-gate", ds["gate_runs"], "green", "",
                         None, 0, extra={"older": older})
            return True, self.slice_dir / "gate.log"
        green, log = super()._run_doc_gate(ds, *args, root=root, at=at,
                                           older=older, **kw)
        if at is not None and not green:
            at["cmd"] = self.gate_cmd
        return green, log

    def _delivery_exec(self, cmd, cwd, env, log_path, halt_where):
        self.did.append(f"{cmd} {Path(cwd).name}")
        self.leased.append(self.devlock.held)
        return super()._delivery_exec(cmd, cwd, env, log_path, halt_where)

    def _git_attempt(self, *args, root):
        if args[0] == "push":
            self.did.append(f"push {Path(root).name}")
            self.leased.append(self.devlock.held)
        return super()._git_attempt(*args, root=root)

    def _run_sweep_cmd(self, root, component, verb, *args, **kw):
        if verb == "lint":
            self.did.append(f"sweep {Path(root).name}")
        return super()._run_sweep_cmd(root, component, verb, *args, **kw)

    def _spawn(self, role, *args, **kw):
        self.did.append(role)
        return super()._spawn(role, *args, **kw)


class Door:
    """A slice at Delivery's door: its phase merged and its full test run
    green, one unpushed commit in App and one in the sibling Deploy, both with
    a bare origin and another clone of it (`app_far`, `deploy_far`) to push
    from as others do."""

    def __init__(self, tmp, config=None, plan="", loop=DoorLoop, script=(),
                 ahead=("App", "Deploy"), **kw):
        tmp = Path(tmp).resolve()
        slice_dir, made = make_slice(tmp, phases=[
            ("1", "First phase", PROJECT, True, "**Done (P1).** It is.\n")])
        self.slice_dir = slice_dir
        self.app = made.rename(tmp / "App")
        (self.app / ".aiworkflowrc").write_text(
            conf() if config is None else config)
        self.deploy = tmp / "Deploy"
        (self.deploy / ".kubecoder").mkdir(parents=True)
        (self.deploy / ".kubecoder" / "project.yaml").write_text(
            "projects: {}\n")
        (tmp / "specs" / "scripts").mkdir()
        if plan:
            text = (slice_dir / "plan.md").read_text()
            (slice_dir / "plan.md").write_text(
                text.replace("## Phases\n", f"{plan}\n\n## Phases\n"))
        shutil.rmtree(tmp / "specs" / ".git")
        for where in (tmp / "specs", self.app, self.deploy):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init")
        self.app_far = with_origin(tmp, self.app)
        self.deploy_far = with_origin(tmp, self.deploy)
        self.start = {root: self.head(root) for root in (self.app, self.deploy)}
        for root in (self.app, self.deploy):
            if root.name in ahead:
                local_commit(root, "src/slice.py")
        self.r = self.loop(script, loop=loop, **kw)
        self.r.state = {
            "slice": slice_dir.name, "history": [], "sweep_runs": 1,
            "run_phase": "docs", "tail": 2, "generation": 0, "test_rounds": 0,
            "in_flight": None, "bailouts": [], "known_phases": ["1"],
            "rulings_reported": [], "appended_phases": [],
            "bases": {str(self.app): "main", str(self.deploy): "main"},
            "phases": {"1": {"status": "merged", "target": PROJECT,
                             "landed": {"root": str(self.app),
                                        "base": self.start[self.app],
                                        "head": self.head(self.app)}}},
            "gate_sweep": {
                "run": 1, "outcome": "green", "green": True,
                "commits": {str(self.app): self.head(self.app),
                            str(self.deploy): self.head(self.deploy)},
                "results": [self.row(root) for root in
                            (self.app, self.deploy)]}}
        self.r._owned = self.r._owns_state = True
        self.r._ensure_report()
        self.r._save_state()

    def loop(self, script=(), loop=DoorLoop, **kw):
        r = loop(self.slice_dir, list(script), repo_root=self.app, **kw)
        r.project_dirs = {PROJECT: self.app}
        return r

    def again(self, script=(), **kw):
        """A resume's loop, on the state the one before it saved."""
        self.r.devlock.release(lambda *_: None)
        r = self.loop(script, resume=True, loop=type(self.r), **kw)
        r.state = load_state(self.slice_dir)
        r._owns_state = True
        self.r = r
        return r

    @staticmethod
    def row(root):
        return {"repo": str(root), "component": PROJECT, "verb": "test",
                "outcome": "green", "green": True, "log": f"/logs/{root.name}",
                "duration_s": 0}

    @staticmethod
    def head(root, ref="main"):
        return sh(root, "rev-parse", ref)

    def out(self, root):
        """Whether origin has the repo's base as it stands."""
        sh(root, "fetch", "-q")
        return self.head(root) == self.head(root, "origin/main")

    @property
    def rounds(self):
        return self.r.state["delivery"]["rounds"]

    @property
    def rows(self):
        return [row for rnd in self.rounds for row in rnd["pushes"]]

    def deliver(self):
        return quiet(lambda: self.r._deliver())

    def merges(self, pid, root=None, path="src/fix.py"):
        """Phase `pid` of the plan, run and merged, with a commit in `root`
        where it made one."""
        state = self.r.state
        target = (state.get("red_phases") or {}).get(pid, {}).get(
            "target", PROJECT)
        rec = state["phases"][pid] = {"status": "merged", "target": target}
        if root is not None:
            was = self.head(root)
            rec["landed"] = {"root": str(root), "base": was,
                             "head": local_commit(root, path)}
        plan = self.slice_dir / "plan.md"
        plan.write_text("".join(
            line.rstrip("\n") + " ✅ DONE 2026-12-23\n"
            if line.startswith(f"### P{pid} ") else line
            for line in plan.read_text().splitlines(keepends=True)))
        self.r._save_state()

    def runs(self, script=(), at="delivery", **kw):
        """The whole of the real `run()`, resumed from `run_phase` `at` over
        the state as it is: its exit code."""
        state = self.r.state
        state["run_phase"] = at
        state.setdefault("review", {
            "runs": 1, "cycle": 1, "round": 0, "reviewed": ["1"],
            "fix_phases": {}, "unfunded": [], "question": None})
        for ps in state["phases"].values():
            for key in ("executor_rounds", "gate_runs", "review_rounds",
                        "fix_rounds", "test_fix_rounds"):
                ps.setdefault(key, 1)
        self.r._save_state()
        self.r.devlock.release(lambda *_: None)
        self.r._slice_lock.release()
        self.r = self.loop(script, resume=True, loop=type(self.r), **kw)
        return quiet(lambda: run_to_exit(self.r))

    def stops(self, reason, question=True):
        """Delivery bails for `reason`, as the run's top level takes it."""
        try:
            self.deliver()
        except Bailout as bail:
            assert (bail.reason, bail.question) == (reason, question), (
                bail.reason, bail.details)
            self.r.devlock.release(lambda *_: None)
            stop = bail
            with contextlib.suppress(SystemExit):
                quiet(lambda: self.r._bail(stop))
            return stop
        raise AssertionError(f"it did not stop on {reason}")


def quiet(call):
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        return call()


@contextlib.contextmanager
def door(*args, **kw):
    with tempfile.TemporaryDirectory() as tmp, plain_git(), patched(
            loop_git, WORKTREE_ROOT=Path(tmp) / "worktrees"), \
            fence(Path(tmp).resolve()):
        yield Door(tmp, *args, **kw)


def lists_red(*tests, stages=()):
    """A `follow` that finds the build red on `tests`, in `stages`."""
    def ends(loop, env, log_path):
        for names, key in ((tests, "DEV_FAILED_TESTS"),
                           (stages, "DEV_FAILED_STAGES")):
            if names:
                Path(env[key]).write_text(
                    "".join(f"{name}\n" for name in names))
        return 1
    return ends


def fixes(path="src/fix.py", root=None):
    """A test-fixer's effect: a commit on the base it was handed."""
    def effect(loop):
        local_commit(Path(root or loop.repo_root), path)
        loop.sweep_reds.clear()
    return effect


def fixer(outcome, placed=None, effect=None, **more):
    verdict = {"outcome": outcome, "summary": "measured", **more,
               **({"placed": placed} if placed else {})}
    return ("test-fixer", verdict, *([effect] if effect else []))


def says(code, *lines, does=None):
    """A command of the project's that prints `lines` and exits `code`, behind
    what `does`, another one, did."""
    def runs(loop, env, log_path):
        if does is not None:
            does(loop, env, log_path)
        log_path.write_text("".join(f"{line}\n" for line in lines))
        return code
    return runs


def logged(d, words):
    """The log's lines that hold `words`."""
    return [ln for ln in (d.slice_dir / "log.txt").read_text().splitlines()
            if words in ln]


def entries(d, words=""):
    """The close-out report's entries whose headline holds `words`."""
    return [e for e in json.loads(
        (d.slice_dir / "close-out.json").read_text())["entries"]
        if words in e["headline"]]


def prompts(loop, role):
    return [p for r, p in loop.prompts if r == role]


def rewrites_the_table(d, config, commit=True):
    """The slice's own edit of the project's file, on the base or left in the
    tree, and the driver started again on it."""
    (d.app / ".aiworkflowrc").write_text(config)
    if commit:
        sh(d.app, "commit", "-qam", "the table, edited")
    d.r._save_state()
    return d.again()


SCANNED = conf(app=("before", "follow"), deploy=("before", "follow"))


def pushes(code=0):
    """A wrapper that makes the push and then exits `code`."""
    def makes(loop, env, log_path):
        sh(env["DEV_PUSH_REPO"], "push", "-q", "origin",
           f"{env['DEV_PUSH_COMMIT']}:refs/heads/{env['DEV_PUSH_BRANCH']}")
        return code
    return makes


class BuildLoop(DoorLoop):
    """DoorLoop whose run of a red build's tests in this environment is
    scripted: `here` has, per run, the tests of the list that go red on the
    slice's tree, and `there` those red on the commit before it (none once
    spent). `ran_there` is the commit each such run was on."""

    def __init__(self, *args, here=(), there=(), **kw):
        super().__init__(*args, **kw)
        self.here, self.there = list(here), list(there)
        self.ran_there = []

    def _sweep_exec(self, argv, root, log_path, env=None):
        self.did.append(f"tests {Path(root).name}")
        reds = self.here.pop(0) if self.here else ()
        return self._lists(reds, env, log_path), None

    @staticmethod
    def _lists(reds, env, log_path):
        given = Path(env["DEV_RERUN_TESTS"]).read_text().splitlines()
        Path(log_path).write_text(f"{len(given)} passed in 0.10s\n")
        if reds is None:
            return "red"        # it broke before it could tell
        Path(env["DEV_FAILED_TESTS"]).write_text(
            "".join(f"{name}\n" for name in reds))
        return "red" if reds else "green"

    def _base_exec(self, argv, cwd, log_file, env=None):
        self.ran_there.append(sh(cwd, "rev-parse", "HEAD"))
        reds = self.there.pop(0) if self.there else ()
        Path(env["DEV_FAILED_TESTS"]).write_text(
            "".join(f"{name}\n" for name in reds))
        return 1 if reds else 0


T1, T2, T3 = "a.spec › adds", "b.spec › sorts", "c.spec › waits"


def dies_unasked(mark="asks"):
    """The driver gone between a red build's record and the stop on it: as
    `mark` is saved, `asks` with the build's, `asked` with whatever the driver
    saves first on its way to the stop's."""
    def prep(loop):
        real = loop._save_state

        def save():
            real()
            if not loop.state.get("bailouts") and any(
                    mark in row for rnd in delivery_record._rounds(loop)
                    for row in rnd["pushes"]):
                raise KeyboardInterrupt
        loop._save_state = save
    return prep


class GatingLoop(DoorLoop):
    """DoorLoop whose gate and whose measurement of its red are the driver's
    own, each command of them scripted: `suites` has, by component, the tests
    each run of its suite goes red on, in order, whatever tree it is on (none
    once spent), and every other command is green. `ran` is every command:
    (the name of the directory it ran in, the component, the verb)."""

    _run_doc_gate = RunLoop._run_doc_gate
    _doc_gate_exec = RunLoop._doc_gate_exec
    _base_exec = RunLoop._base_exec

    def __init__(self, *args, suites=None, **kw):
        super().__init__(*args, **kw)
        self.suites, self.ran = suites or {}, []

    def _gate_exec(self, argv, cwd, log_file, env=None):
        _, _, verb, _, component = argv
        self.ran.append((Path(cwd).name, component, verb))
        log_file.write("ran\n")
        runs = self.suites.get(component) if verb == "test" else None
        reds = runs.pop(0) if runs else ()
        if env:
            Path(env["DEV_FAILED_TESTS"]).write_text(
                "".join(f"{name}\n" for name in reds))
        return 1 if reds else 0


@contextlib.contextmanager
def left_running(slice_dir):
    """A wrapper of round 1 that outlived the driver it was started by."""
    folder = slice_dir / "delivery" / "r1" / "App_push"
    folder.mkdir(parents=True, exist_ok=True)
    left = subprocess.Popen(
        ["sleep", "30"], start_new_session=True, cwd=folder,
        env={**os.environ, "DEV_DELIVERY_DIR": str(folder)})
    try:
        # its environment can be read a moment after it started
        environ = Path(f"/proc/{left.pid}/environ")
        while str(folder).encode() not in environ.read_bytes():
            time.sleep(0.01)
        yield left
    finally:
        left.kill()
        left.wait()


def told_of(d, root):
    """The dispatch's lines on the pushes of `root`: the last one's, then
    each earlier one's."""
    lines = delivery_told.told(d.r).splitlines()
    at = next(n for n, ln in enumerate(lines)
              if ln.startswith(f"  - {root}: "))
    return [lines[at], *itertools.takewhile(
        lambda ln: ln.startswith("    - before it"), lines[at + 1:])]


def by_hand(root):
    """Somebody else's push of the repo's base as it stands."""
    sh(root, "push", "-q", "origin", "main")


def steps(d):
    """What the driver did but for its gates, whose greens cost nothing."""
    return [step for step in d.r.did if not step.startswith("gate ")]


def third(d, name="Site"):
    """One more repo of the run, with a commit of the slice's to push."""
    root = d.app.parent / name
    (root / ".kubecoder").mkdir(parents=True)
    (root / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
    sh(root, "init", "-q", "-b", "main")
    sh(root, "add", "-A")
    sh(root, "commit", "-qm", "init")
    with_origin(root.parent, root)
    local_commit(root, "src/slice.py")
    d.r.state["bases"][str(root)] = "main"
    d.r._save_state()
    return root


def broken_by(*commits):
    """The `follow` commands of a stage that `commits` broke: each says 2 of
    one of those whenever it is asked, and 0 of any other, a page of docs'
    among them."""
    return {FOLLOW: [lambda loop, env, log: 2 if env["DEV_PUSH_COMMIT"]
                     in commits else 0] * 12}


def live(d, words="the rollout of"):
    return [e for e in entries(d, words) if not e["strike"]]


def red_app(**kw):
    """App's build is red, by its own order ahead of Deploy's chart, and its
    red phase is the test-fixer's to place: in Deploy, given `placed`."""
    placed = kw.pop("placed", "in_slice")
    return door(loop=BuildLoop, here=[[T1] if placed == "in_slice" else []] * 9,
                script=[fixer("issues", placed, target="../Deploy")] * 3,
                commands={FOLLOW: [lists_red(T1)]}, **kw)
