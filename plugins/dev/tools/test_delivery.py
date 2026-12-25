"""Tests for delivery — the slice's push by the driver, and what it started
followed to its end, over the scripted loop of test_run_loop.py. Git is real
where a push, a rebase or a rejected ref is the point, each repo with a bare
origin of its own; no session, no suite and none of a project's commands
runs but where a test starts one itself.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery.py` or via pytest.
"""

import contextlib
import io
import itertools
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out  # noqa: E402
import delivery  # noqa: E402
import pilot_progress  # noqa: E402
import project_command  # noqa: E402
import red_run  # noqa: E402
import run_tail  # noqa: E402
import slice_commits  # noqa: E402
import test_run_loop as t  # noqa: E402
from loop_errors import Bailout, Halted  # noqa: E402
from test_project_command import a_folder, fence  # noqa: E402
from test_run_loop import V, patched, sh  # noqa: E402

APP_TEST = "kc project test --project app"
FOLLOW, WRAP, SCAN = "follow-build", "roll-check -- push", "scan"


def conf(app=("follow",), deploy=("follow",), test=True, take=True, lease=True,
         push=True, table=True):
    """The `.aiworkflowrc` of a project whose `[delivery]` table names the
    given commands for the two repos."""
    named = {"follow": f'follow = "{FOLLOW}"', "push": f'push = "{WRAP}"',
             "before": f'before = ["{SCAN}"]'}
    lines = [t.rc(test=test, doc=False, push=push)]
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


class DoorLoop(t.FetchingLoop):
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
        slice_dir, made = t.make_slice(tmp, phases=[
            ("1", "First phase", t.PROJECT, True, "**Done (P1).** It is.\n")])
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
        t.shutil.rmtree(tmp / "specs" / ".git")
        for where in (tmp / "specs", self.app, self.deploy):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init")
        self.app_far = t.with_origin(tmp, self.app)
        self.deploy_far = t.with_origin(tmp, self.deploy)
        self.start = {root: self.head(root) for root in (self.app, self.deploy)}
        for root in (self.app, self.deploy):
            if root.name in ahead:
                t.local_commit(root, "src/slice.py")
        self.r = self.loop(script, loop=loop, **kw)
        self.r.state = {
            "slice": slice_dir.name, "history": [], "sweep_runs": 1,
            "run_phase": "docs", "tail": 2, "generation": 0, "test_rounds": 0,
            "in_flight": None, "bailouts": [], "known_phases": ["1"],
            "rulings_reported": [], "appended_phases": [],
            "bases": {str(self.app): "main", str(self.deploy): "main"},
            "phases": {"1": {"status": "merged", "target": t.PROJECT,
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
        r.project_dirs = {t.PROJECT: self.app}
        return r

    def again(self, script=(), **kw):
        """A resume's loop, on the state the one before it saved."""
        self.r.devlock.release(lambda *_: None)
        r = self.loop(script, resume=True, loop=type(self.r), **kw)
        r.state = t.load_state(self.slice_dir)
        r._owns_state = True
        self.r = r
        return r

    @staticmethod
    def row(root):
        return {"repo": str(root), "component": t.PROJECT, "verb": "test",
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
            "target", t.PROJECT)
        rec = state["phases"][pid] = {"status": "merged", "target": target}
        if root is not None:
            was = self.head(root)
            rec["landed"] = {"root": str(root), "base": was,
                             "head": t.local_commit(root, path)}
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
        return quiet(lambda: t.run_to_exit(self.r))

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
    with tempfile.TemporaryDirectory() as tmp, t.plain_git(), patched(
            t.run_loop, WORKTREE_ROOT=Path(tmp) / "worktrees"), \
            fence(Path(tmp).resolve()):
        yield Door(tmp, *args, **kw)


def ignored(root, path):
    """`path` in `root`, there and no edit of anybody's."""
    with open(root / ".git" / "info" / "exclude", "a") as f:
        f.write(f"{path}\n")


def lists_red(*tests, commit=None):
    """A `follow` that finds the build red on `tests`."""
    def ends(loop, env, log_path):
        if tests:
            Path(env["DEV_FAILED_TESTS"]).write_text(
                "".join(f"{name}\n" for name in tests))
        return 1
    return ends


def fixes(path="src/fix.py", root=None):
    """A test-fixer's effect: a commit on the base it was handed."""
    def effect(loop):
        t.local_commit(Path(root or loop.repo_root), path)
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


# -- whose checkout it is ------------------------------------------------------

def test_no_run_works_in_a_checkout_that_stands_on_another_runs_branch():
    """The slice stood at a question, and another one's fixes pass was stopped in
    its test-fixer's round: its branch is checked out with that round's edits.
    The run was resumed there, had its own fixer commit on it, took its base to
    the other's red fix and pushed it (blocking 2 of the review of W6's
    fixes)."""
    for branch, whose in (("phase/075-fixes", "the fixes pass of slice 075"),
                          ("phase/075-P2", "the run of slice 075")):
        with door(ahead=("App",)) as d:
            base = d.head(d.app)
            sh(d.app, "checkout", "-q", "-b", branch)
            t.local_commit(d.app, "src/theirs.py")
            (d.app / "src" / "half.py").write_text("half\n")
            assert d.runs() == 3
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "blocked" and whose in bail["details"]
            assert not d.r.did and d.head(d.app) == base
            assert (d.app / "src" / "half.py").exists()
            assert sh(d.app, "rev-parse", "--abbrev-ref", "HEAD") == branch
            # and goes on once the checkout is back
            (d.app / "src" / "half.py").unlink()
            sh(d.app, "checkout", "-q", "main")
            assert d.runs([V["test_clean"]]) == 0, logged(d, "")[-20:]
            assert d.out(d.app) and d.head(d.app) == base


def test_a_run_under_way_stops_where_another_takes_its_checkout():
    """Both drivers alive: a pass takes its branch while this run's docs are
    written in the primary repo, or its phases elsewhere."""
    def taken(loop):
        sh(d.deploy, "checkout", "-q", "-b", "phase/075-fixes")

    with door(ahead=("App",)) as d:
        d.r.state["phases"]["2"] = {"status": "pending", "target": "../Deploy"}
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().rstrip() + "\n\n### P2 — the chart\n"
                        "Target: ../Deploy\n\nThe chart has it.\n")
        taken(d.r)
        d.r._save_state()
        d.r.resume = True
        try:
            quiet(lambda: d.r._run_phase(next(
                p for p in d.r._load_plan() if p.id == "2")))
        except Bailout as bail:
            assert bail.reason == "blocked"
            assert "the fixes pass of slice 075" in bail.details
        else:
            raise AssertionError("the phase ran on the other's branch")


# -- one repo at a time, each followed to its end ------------------------------

def test_each_repo_is_pushed_and_followed_to_its_end_before_the_next():
    with door() as d:
        assert d.deliver() is False
        assert d.r.did == ["gate App", "gate Deploy", "gate App", "gate Deploy",
                           "push App", f"{FOLLOW} App",
                           "gate App", "gate Deploy", "push Deploy",
                           f"{FOLLOW} Deploy", "gate App", "gate Deploy"]
        assert d.out(d.app) and d.out(d.deploy)
        assert d.r.leased == [True] * 4 and d.r.devlock.held, (
            "the test phase needs it next")
        [rnd] = d.rounds
        assert rnd["outcome"] == "delivered"
        assert [(Path(row["repo"]).name, row["pushed"], row["outcome"],
                 row["from"], row["commit"]) for row in rnd["pushes"]] == [
            ("App", True, "delivered", d.start[d.app], d.head(d.app)),
            ("Deploy", True, "delivered", d.start[d.deploy],
             d.head(d.deploy))]
        assert d.r.state["run_phase"] == "delivery"


def test_a_command_runs_in_its_repo_with_the_push_in_its_environment():
    with door(conf(app=("before", "push", "follow")),
              ahead=("App",)) as d:
        d.r.commands[WRAP] = [lambda loop, env, log: sh(
            env["DEV_PUSH_REPO"], "push", "-q", "origin", "main") and 0 or 0]
        assert d.deliver() is False
        head, folder = d.head(d.app), d.slice_dir / "delivery" / "r1"
        assert [cmd for cmd, *_ in d.r.command_calls] == [SCAN, WRAP, FOLLOW]
        for (_, cwd, env), what in zip(d.r.command_calls,
                                       ("before-1", "push", "follow"),
                                       strict=True):
            own = folder / f"App_{what}"
            assert cwd == d.app and own.is_dir()
            tests = env.pop("DEV_FAILED_TESTS", None)
            assert env == {
                "DEV_PROJECT_ROOT": str(d.app), "DEV_PUSH_REPO": str(d.app),
                "DEV_PUSH_BRANCH": "main", "DEV_PUSH_COMMIT": head,
                "DEV_PUSH_RANGE": f"{d.start[d.app]}..{head}",
                "DEV_DELIVERY_DIR": str(own)}
            assert tests == (str(folder / "App_follow_failed-tests.txt")
                             if what == "follow" else None)
            assert (folder / f"App_{what}.log").is_file()


def test_a_sibling_runs_the_commands_its_own_entry_names():
    with door(conf(app=("follow",), deploy=("before",)), ahead=("Deploy",)
              ) as d:
        assert d.deliver() is False
        assert [(cmd, cwd.name) for cmd, cwd, _ in d.r.command_calls] == [
            (SCAN, "Deploy")]
        # nothing follows its build: the push is the end of it
        assert [row["outcome"] for row in d.rows] == ["pushed"]


def test_a_siblings_wrapper_is_told_to_push_the_sibling():
    """One script can push every repo of a project, and pushes the one it is
    given: another's commits would stay in the pod."""
    with door(conf(deploy=("push", "follow"))) as d:
        given = []

        def pushes(loop, env, log):
            given.append((env["DEV_PUSH_REPO"], env["DEV_PROJECT_ROOT"]))
            sh(env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
            return 0
        d.r.commands[WRAP] = [pushes]
        assert d.deliver() is False and d.out(d.deploy)
        assert given == [(str(d.deploy), str(d.app))]


def test_the_plans_order_is_the_pushes_order():
    with door(plan="## Push order\n\n- ../Deploy — its key is pinned\n- app") \
            as d:
        assert d.deliver() is False
        assert [Path(row["repo"]).name for row in d.rows] == ["Deploy", "App"]
    # one it leaves out goes after those it names
    with door(plan="## Push order\n\n- ../Deploy") as d:
        assert d.deliver() is False
        assert [Path(row["repo"]).name for row in d.rows] == ["Deploy", "App"]


def test_a_commit_the_first_repos_build_made_is_taken_in_before_the_next_push():
    """PilotApp's build pins its images in PilotDeploy, whose push would be
    rejected. The suites run again in that repo alone: PilotApp's, already
    built, have nothing to say of the pins."""
    with door() as d:
        d.r.commands[FOLLOW] = [
            lambda *_: t.pushed(d.deploy_far, "pins.yaml", "dev-7\n") and 0]
        assert d.deliver() is False
        assert d.r.did[4:] == [
            "push App", f"{FOLLOW} App", "gate App", "gate Deploy",
            "sweep Deploy", "gate App", "gate Deploy", "push Deploy",
            f"{FOLLOW} Deploy", "gate App", "gate Deploy"]
        assert d.out(d.deploy) and (d.deploy / "pins.yaml").exists()
        assert sh(d.deploy, "rev-list", "--count", "main") == "3"


def test_a_base_origin_has_no_branch_of_is_owed_its_push_whole():
    """A repo's first push. Its range is the commit alone: a check cannot read
    one that starts at a commit there is not."""
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        bare = sh(d.app, "remote", "get-url", "origin")
        sh(bare, "update-ref", "-d", "refs/heads/main")
        sh(d.app, "update-ref", "-d", "refs/remotes/origin/main")
        assert d.deliver() is False and d.out(d.app)
        assert [row["outcome"] for row in d.rows] == ["delivered"]
        assert {env["DEV_PUSH_RANGE"] for _, _, env in d.r.command_calls} == {
            d.head(d.app)}


def test_a_held_repo_is_reported_and_keeps_no_other_from_its_push():
    """App comes first in the order and is held (review of W3, advisory 23)."""
    with door(plan="## Push holds\n\n- app — the operator's") as d:
        assert d.deliver() is False
        assert not d.out(d.app) and d.out(d.deploy)
        entries = json.loads((d.slice_dir / "close-out.json").read_text()
                             )["entries"]
        assert [e["headline"] for e in entries] == [
            "Push App by hand when its hold lifts"]


def test_a_project_that_never_pushes_is_gated_and_checked_and_no_more():
    with door(conf(app=("before", "follow"), deploy=(), push=False)) as d:
        assert d.deliver() is False
        assert d.r.did == ["gate App", "gate Deploy", f"{SCAN} App"]
        assert d.rounds[-1]["outcome"] == "kept"
        assert not d.r.devlock.held and not d.out(d.app)


# -- origin, the lease and the plan, looked at up to the push ------------------

def test_an_origin_that_moves_in_the_wait_for_the_lease_or_after_is_taken():
    with door(ahead=("App",)) as d:
        tips = []

        def moves(loop):
            tips.append(t.pushed(d.app_far, f"src/{len(tips)}.py", "x = 1\n"))
        # during the first pass, and right after the lease is taken
        d.r.gate_at = {1: moves, 5: moves}
        assert d.deliver() is False
        assert d.r.did.index("sweep App") < d.r.did.index("push App")
        assert d.r.did.count("sweep App") == 2 and d.r.did.count(
            "push App") == 1
        assert sh(d.app, "rev-parse", "main~1") == tips[1]
        assert d.out(d.app)
        assert d.r.state["run_phase"] == "delivery"


def force(clone, sha):
    sh(clone, "push", "-q", "--force", "origin", f"{sha}:refs/heads/main")


def drops(d, bad):
    """Somebody takes `bad` off Deploy's origin again."""
    return lambda *_: force(d.deploy_far, f"{bad}^") or 0


def drops_and_goes_on(d, bad):
    def does(*_):
        sh(d.deploy_far, "reset", "-q", "--hard", f"{bad}^")
        t.commit_file(d.deploy_far, "on.yaml", "on\n", "origin goes on")
        force(d.deploy_far, "HEAD")
        return 0
    return does


def deletes(d, bad):
    bare = sh(d.deploy, "remote", "get-url", "origin")
    return lambda *_: sh(bare, "update-ref", "-d", "refs/heads/main") and 0 or 0


def test_what_somebody_took_off_origin_is_never_put_back():
    """Another slice's commit, which the base stands on. The checks had read
    what the slice puts on top, and the push took both: a credential that its
    author had taken off origin was back there, with exit 0 (L7 of the last
    review). That a check knows nothing of it is no licence."""
    for does, checked, says in (
            (drops, ("before",), "elsewhere: credential.yaml"),
            (drops, (), "elsewhere: credential.yaml"),
            (drops_and_goes_on, ("before",), "elsewhere: credential.yaml"),
            (deletes, ("before",), "origin has no main")):
        with door(conf(deploy=(*checked, "follow"))) as d:
            bad = t.pushed(d.deploy_far, "credential.yaml", "x\n")
            d.r.commands[FOLLOW] = [does(d, bad)]
            bail = d.stops("blocked", question=False)
            assert says in bail.details, bail.details
            assert [Path(row["repo"]).name for row in d.rows] == ["App"]
            there = sh(d.deploy_far, "ls-remote", "origin", "refs/heads/main")
            assert bad not in there
            if does is deletes:
                force(d.deploy_far, bad)
            else:       # off the base too, and the rest goes out
                sh(d.deploy, "fetch", "-q")
                mine = sh(d.deploy, "log", "-1", "--format=%H",
                          "--grep=local: src/slice.py")
                sh(d.deploy, "reset", "-q", "--hard", "origin/main")
                sh(d.deploy, "cherry-pick", mine)
            d.again()
            assert d.deliver() is False and d.out(d.deploy)
            assert does is deletes or "credential" not in sh(
                d.deploy, "log", "--format=%s", "origin/main")


def test_a_repo_that_is_out_already_is_not_pushed_again_over_a_rewind():
    """Somebody took the slice's own commit off again."""
    with door(plan="## Push order\n\n- ../Deploy\n- app") as d:
        def takes(*_):
            force(d.deploy_far, d.start[d.deploy])
            return 0
        d.r.commands[FOLLOW] = [0, takes]
        bail = d.stops("blocked", question=False)
        assert "local: src/slice.py" in bail.details
        assert sh(d.deploy_far, "ls-remote", "origin",
                  "refs/heads/main").split()[0] == d.start[d.deploy]


def test_what_was_rebased_on_origin_is_not_taken_off_it():
    """Its commits stand there under other shas, and the base's go out."""
    with door(ahead=("App",)) as d:
        was = t.pushed(d.deploy_far, "one.yaml", "x\n")
        sh(d.deploy, "pull", "-q", "origin", "main")
        t.local_commit(d.deploy, "src/slice.py")

        def rebases(*_):
            sh(d.deploy_far, "reset", "-q", "--hard", f"{was}^")
            t.commit_file(d.deploy_far, "under.yaml", "x\n", "under it")
            sh(d.deploy_far, "cherry-pick", was)
            force(d.deploy_far, "HEAD")
            return 0
        d.r.commands[FOLLOW] = [rebases]
        assert d.deliver() is False and d.out(d.deploy)
        assert sh(d.deploy, "log", "--format=%s", "origin/main").count(
            "elsewhere: one.yaml") == 1


def test_a_push_goes_out_over_the_very_range_that_was_read():
    """Whatever moved between: here origin's end, by a commit that the base
    has none of."""
    read = []

    def scan(loop, env, log):
        read.append(env["DEV_PUSH_RANGE"])
        return 0
    with door(conf(deploy=("before", "follow"))) as d:
        d.r.commands[SCAN] = [scan] * 9
        d.r.commands[FOLLOW] = [lambda *_: t.pushed(
            d.deploy_far, "pins.yaml", "dev-7\n") and 0 or 0]
        assert d.deliver() is False
        [row] = [row for row in d.rows if row["repo"] == str(d.deploy)]
        assert f"{row['from']}..{row['commit']}" in read


def test_origin_is_taken_in_a_project_that_names_no_lease():
    with door(conf(lease=False), ahead=("App",)) as d:
        theirs = t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
        assert d.deliver() is False and d.out(d.app)
        assert sh(d.app, "rev-parse", "main~1") == theirs
        assert d.r.did.count("sweep App") == 1


def test_the_run_is_in_the_delivery_while_it_waits_for_the_lease():
    """After a full run made for origin's commits too, which the record said
    the run was still in (review of W3, advisory 18)."""
    with door(ahead=("App",)) as d:
        t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
        seen = []

        def acquire(purpose, work=None):
            seen.append(t.load_state(d.slice_dir)["run_phase"])
            raise Halted("waiting for the devlock (delivery)")
        d.r._acquire_devlock = acquire
        with contextlib.suppress(Halted):
            d.deliver()
        assert d.r.state["gate_sweep"]["run"] == 2
        assert seen == ["delivery"]


def test_a_red_on_what_origin_brought_sends_the_run_back_with_no_lease():
    for held in (False, True):
        with door(ahead=("App",)) as d:
            def moves(loop, d=d):
                t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
                loop.sweep_reds.add((t.PROJECT, "test"))
            d.r.gate_at = {3 if held else 1: moves}
            assert d.deliver() is True
            assert not d.r.devlock.held and not d.out(d.app)
            assert d.rounds[-1]["outcome"] == "back"
            # a resume goes to the full test run, which routes it
            assert d.r.state["run_phase"] == "sweep"


def test_a_red_on_origins_commits_is_routed_where_they_came_in_and_no_further():
    """The docs moved App since the full run. Its rows stand all the same, and
    so they do in the run after the fix."""
    with door() as d:
        t.local_commit(d.app, "docs/x.md")
        t.pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        d.r.sweep_reds.add((t.PROJECT, "test"))
        assert d.deliver() is True
        d.r.script = [fixer("clean", "in_slice", fixes(root=d.deploy))]
        assert quiet(d.r._full_test_run) is False
        assert [step for step in d.r.did if step.startswith(("sweep", "test-"))
                ] == ["sweep Deploy", "test-fixer", "sweep Deploy"]
        assert d.r.state["sweep_runs"] == 3, "the door's, and these two"
        assert d.deliver() is False and d.out(d.deploy)


def test_what_origin_brought_is_run_whole_before_the_gate_meets_it():
    """A phase's start took it in. A red of it is measured against origin's
    side there, where the gate's would stop the run."""
    with door(ahead=("App",)) as d:
        d.r.state["gate_sweep"]["origin_since"] = [str(d.app)]
        d.r.sweep_reds.add((t.PROJECT, "test"))
        assert d.deliver() is True
        assert d.r.did == ["sweep App"]


def test_a_phase_gained_while_a_build_ran_comes_before_the_test_phase():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [
            lambda *_: t.append_phase("2", "Found late")(d.r) or 0]
        assert d.deliver() is True and d.out(d.app)
        assert d.rounds[-1]["why"] == "the plan gained P2"
        assert not d.r.devlock.held


def test_a_phase_the_plan_gained_runs_before_anything_goes_out():
    """Added in the wait for the lease, the last of the moments the plan was
    not read at (review of W2's fixes, advisory 6)."""
    with door() as d:
        real = d.r._acquire_devlock

        def acquire(purpose, work=None):
            t.append_phase("2", "Found late")(d.r)
            return real(purpose, work)
        d.r._acquire_devlock = acquire
        assert d.deliver() is True
        assert not d.rows and not d.r.devlock.held
        assert d.rounds[-1]["why"] == "the plan gained P2"


def test_with_no_test_phase_the_driver_takes_origin_and_pushes():
    """A project with no table and no switch: nobody else pushes there, and
    git refused the push over a moved origin (review of W3, advisory 15)."""
    with door(conf(test=False, table=False, take=False, lease=False)) as d:
        t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
        assert d.deliver() is False
        assert d.out(d.app) and d.out(d.deploy)
        assert [row["outcome"] for row in d.rows] == ["pushed", "pushed"]
    with door(conf(test=False, table=False, take=False, lease=False)) as d:
        t.pushed(d.app_far, "src/slice.py", "theirs\n")       # a conflict
        bail = d.stops("blocked", question=False)
        assert "did not take it in" in bail.details and str(d.app) \
            in bail.details
        assert not d.rows


# -- a push that does not go out ------------------------------------------------

def test_a_push_origin_moved_under_is_made_again_on_what_it_moved_to():
    with door(ahead=("App",)) as d:
        real, raced = d.r._git_attempt, []

        def attempt(*args, root):
            if args[0] == "push" and not raced:
                raced.append(t.pushed(d.app_far, "src/theirs.py", "x = 1\n"))
            return real(*args, root=root)
        d.r._git_attempt = attempt
        assert d.deliver() is False
        assert d.out(d.app) and (d.app / "src" / "theirs.py").exists()
        assert [(row["pushed"], row["outcome"]) for row in d.rows] == [
            (False, "not_pushed"), (True, "delivered")]
        assert d.r.sleeps == [], "origin had moved: nothing to wait for"


def test_a_push_that_never_goes_out_stops_the_run_and_a_resume_makes_it():
    with door(ahead=("App",)) as d:
        real = d.r._git_attempt
        d.r._git_attempt = lambda *args, root: (
            (1, "remote: no") if args[0] == "push" else real(*args, root=root))
        bail = d.stops("blocked", question=False)
        assert "did not reach origin in 3 tries" in bail.details
        assert "remote: no" in bail.details
        assert d.r.sleeps == [delivery.PUSH_WAIT] * 2
        assert len(d.rows) == 3 and d.rounds[0]["outcome"] is None
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert len(d.rounds) == 1 and r.did.count("push App") == 1


def test_the_tries_of_a_push_start_over_at_a_resume_and_once_one_went_out():
    """A round with a red build in it pushes the same repo twice, and may meet
    a moved origin each time."""
    with door(loop=BuildLoop, ahead=("App",)) as d:
        refused = [1, 1, 1, 1, 1, 0, 1, 1, 0]

        def refuses(r):
            real = r._git_attempt
            r._git_attempt = lambda *args, root: (
                (1, "remote: no") if args[0] == "push" and refused.pop(0)
                else real(*args, root=root))
        refuses(d.r)
        d.stops("blocked", question=False)
        assert len(refused) == 6
        refuses(d.again([fixer("clean", "in_slice", fixes())], here=[[T1]],
                        commands={FOLLOW: [lists_red(T1)]}))
        assert d.deliver() is False and d.out(d.app) and not refused


def test_whether_a_wrapper_pushed_is_read_off_origin_never_off_its_exit():
    """PilotApp's roll check exits 1 for a read that failed and 2 for a late
    roll after a push that went out, and 4 where it made none."""
    def pushes(code):
        return lambda loop, env, log: sh(
            env["DEV_PUSH_REPO"], "push", "-q", "origin",
            env["DEV_PUSH_BRANCH"]) and code or code

    config = conf(app=("push", "follow"))
    with door(config, ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False
        [row] = d.rows
        assert row["pushed"] and row["outcome"] == "delivered"
        assert row["push"]["exit"] == 1
        said = t.flat(delivery.told(d.r))
        assert f"`{WRAP}` ended with exit 1" in said
        assert "what it found is yours to rule on" in said
    # not run on it: what it looks at across the push nobody saw
    with door(config, ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(0)]
        assert d.deliver() is False
        d.rows[-1]["push"] = None
        assert f"`{WRAP}` was not run on it" in t.flat(delivery.told(d.r))
    # a success said over a push that was not made, and one a roll held up
    with door(config, ahead=("App",)) as d:
        d.r.commands[WRAP] = [0, 4, pushes(0)]
        assert d.deliver() is False and d.out(d.app)
        assert [row["pushed"] for row in d.rows] == [False, False, True]
        assert d.r.sleeps == [delivery.PUSH_WAIT] * 2
        assert d.r.did.count(f"{FOLLOW} App") == 1


def test_a_plain_push_whose_connection_drops_after_the_ref_moved_is_out():
    with door(ahead=("App",)) as d:
        real = d.r._git_attempt

        def attempt(*args, root):
            code, out = real(*args, root=root)
            return (1, "the remote end hung up") if args[0] == "push" else (
                code, out)
        d.r._git_attempt = attempt
        assert d.deliver() is False
        assert d.r.did.count("push App") == 1
        assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_what_another_hand_pushed_is_followed_and_told_as_theirs():
    """The operator, after three refusals, and the acceptance session, in a
    round it delivered: the build is theirs too, and a red of it is routed."""
    def refused(d):
        real = d.r._git_attempt
        d.r._git_attempt = lambda *args, root: (
            (1, "no") if args[0] == "push" else real(*args, root=root))
        d.stops("blocked", question=False)

    def conflicts(d):
        t.pushed(d.app_far, "src/slice.py", "theirs\n")
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        sh(d.app, "rebase", "-q", "-X", "theirs", "origin/main")

    for left in (refused, conflicts):
        with door(ahead=("App",)) as d:
            left(d)
            sh(d.app, "push", "-q", "origin", "main")
            r = d.again()
            assert d.deliver() is False
            assert "push App" not in r.did
            assert r.did.count(f"{FOLLOW} App") == 1
            row = d.rows[-1]
            assert (row["commit"], row["outcome"]) == (
                d.head(d.app), "delivered")
            assert r.command_calls[-1][2]["DEV_PUSH_COMMIT"] == row["commit"]
            said = t.flat(delivery.told(r))
            assert "it was not the driver that pushed it" in said
            assert "NOT FOLLOWED" not in said
            # and once followed it is owed nothing more
            assert d.deliver() is False
            assert r.did.count(f"{FOLLOW} App") == 1


def test_a_session_is_told_of_an_earlier_ones_push_that_nobody_followed():
    """The rest of the slice is its to deliver again: origin conflicts in the
    other repo still."""
    with door() as d:
        t.pushed(d.deploy_far, "src/slice.py", "theirs\n")
        assert d.deliver() is False
        sh(d.app, "push", "-q", "origin", "main")
        d.again()
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        out = t.flat(delivery.told(d.r).split("These are out already")[1])
        assert f"{d.app}: `{d.head(d.app)[:12]}` is on origin/main, NOT " \
            "FOLLOWED" in out
        assert str(d.deploy) not in out


def test_an_origin_that_cannot_be_reached_is_asked_again_and_then_stops():
    """After a refused push, and after a wrapper that may have pushed: then
    nothing is pushed twice."""
    config = conf(app=("push", "follow"))
    for down, stops in ((1, False), (9, True)):
        with door(config, ahead=("App",)) as d:
            real, tries = d.r._fetch_origin, []

            def fetch(root, d=d, real=real, tries=tries, down=down):
                if f"{WRAP} App" in d.r.did and len(tries) < down:
                    tries.append(root)
                    raise Bailout("git_failed", details="no route to host")
                return real(root)
            d.r._fetch_origin = fetch
            d.r.commands[WRAP] = [lambda loop, env, log: sh(
                env["DEV_PUSH_REPO"], "push", "-q", "origin", "main") and 0]
            if stops:
                bail = d.stops("blocked", question=False)
                assert "did not reach origin in 3 tries" in bail.details
                assert d.rows[-1]["outcome"] is None
                d.again()
            assert d.deliver() is False
            assert sum(cmd == WRAP for cmd, *_ in d.r.command_calls) == (
                0 if stops else 1)
            assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_a_repo_held_once_its_push_is_out_is_followed_and_not_said_to_be_held():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [3, 3]
        d.stops("blocked", question=False)
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Push holds\n\n- app — the operator's\n\n"
                           "## Phases\n"))
        r = d.again()
        assert d.deliver() is False
        assert r.did.count(f"{FOLLOW} App") == 1
        assert [row["outcome"] for row in d.rows] == ["delivered"]
        assert "held by the plan" not in delivery.told(r)


def test_a_commit_made_while_the_checks_run_is_gated_and_checked_first():
    """A shared repo with no lease: another session commits there."""
    with door(conf(app=("before", "follow"), lease=False), ahead=("App",)
              ) as d:
        d.r.commands[SCAN] = [
            lambda *_: t.local_commit(d.app, "src/theirs.py") and 0]
        assert d.deliver() is False
        assert d.r.did[:4] == ["gate App", "gate Deploy", f"{SCAN} App",
                               "gate App"]
        ranges = [env["DEV_PUSH_RANGE"].split("..")[1]
                  for cmd, _, env in d.r.command_calls if cmd == SCAN]
        assert len(set(ranges)) == 2 and ranges[-1] == d.head(d.app)
        assert [row["commit"] for row in d.rows] == [d.head(d.app)]


def test_the_lease_is_not_taken_for_nothing():
    """With no push to make and none to wait for, whoever needs the stage
    takes it."""
    for ahead, taken in ((("App",), True), ((), False)):
        with door(conf(test=False), ahead=ahead) as d:
            assert d.deliver() is False
            assert d.r.devlock.held is taken


def test_a_session_that_commits_behind_every_delivery_is_stopped():
    """Whatever became of the rollouts: twelve of twelve such sessions had
    their push and their round where each one failed. And another session's
    commit in a shared repo starts no round."""
    for ends in (0, 2):
        with door(ahead=("App",)) as d:
            d.r.commands[FOLLOW] = [ends] * 9
            for n in range(3):
                assert d.deliver() is False
                delivery.tested(d.r)
                t.local_commit(d.app, f"src/late{n}.py")
                if n < 2:
                    assert delivery.owes(d.r)
            try:
                delivery.owes(d.r)
            except Bailout as bail:
                assert bail.reason == "blocked" and str(d.app) in bail.details
            else:
                raise AssertionError("it goes on for ever")
            # the operator looked: they go out, and may do so twice again
            assert d.deliver() is False and d.out(d.app)
            t.local_commit(d.app, "src/later.py")
            assert delivery.owes(d.r)
    with door() as d:       # what a failed rollout kept back counts for none
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False and not d.out(d.deploy)
        delivery.tested(d.r)
        t.local_commit(d.app, "src/late.py")
        assert delivery.owes(d.r)
        assert d.r.state["delivery"].get("behind", 0) == 0
    with door(ahead=("Deploy",)) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        assert d.deliver() is False
        sha = t.local_commit(d.deploy, "docs/theirs.md")
        assert not delivery.owes(d.r)
        d.r.state["base_dispatches"] = [{"role": "test-agent", "round": 1,
                                         "commits": [{"repo": str(d.deploy),
                                                      "sha": sha}]}]
        assert delivery.owes(d.r)


# -- the project's checks ------------------------------------------------------

def test_a_check_that_fails_holds_the_push_until_it_passes():
    config = conf(app=("before", "follow"))
    with door(config) as d:
        d.r.commands[SCAN] = [1]
        bail = d.stops("delivery_hold")
        assert "Nothing" in bail.asks[0]["body"] and f"> {SCAN}: its output" \
            in bail.asks[0]["body"]
        assert not d.rows and not d.out(d.app)
        saved = json.loads((d.slice_dir / "bailout.json").read_text())
        assert Path(saved["document"]).is_file()
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert r.did.count(f"{SCAN} App") == 1


def test_a_repo_the_table_has_no_entry_for_is_checked_too_or_said_not_to_be():
    """It went out unread, and no line said so (review of P1)."""
    others = conf(app=("before", "follow"), deploy=()).replace(
        "[delivery]\n", f'[delivery]\nothers = ["{SCAN} the others"]\n')
    with door(others) as d:
        d.r.commands[f"{SCAN} the others"] = [1, 0]
        [ask] = d.stops("delivery_hold").asks
        assert "Deploy" in ask["headline"] and not d.out(d.deploy)
        r = d.again(commands={f"{SCAN} the others": [0]})
        assert d.deliver() is False and d.out(d.deploy)
        assert f"{SCAN} the others App" not in r.did
        assert "NO CHECK" not in delivery.told(r)
    with door(conf(app=("before", "follow"), deploy=())) as d:
        assert d.deliver() is False and d.out(d.deploy)
        said = "NO CHECK of the project's read what it carried"
        assert said in told_of(d, d.deploy)[0]
        assert said not in told_of(d, d.app)[0]
        assert f"no check of the project's reads {d.deploy}'s push" in (
            d.slice_dir / "log.txt").read_text()
        assert list(delivery.unread(d.r, [d.app, d.deploy])) == [d.deploy]


def rewrites_the_table(d, config, commit=True):
    """The slice's own edit of the project's file, on the base or left in the
    tree, and the driver started again on it."""
    (d.app / ".aiworkflowrc").write_text(config)
    if commit:
        sh(d.app, "commit", "-qam", "the table, edited")
    d.r._save_state()
    return d.again()


SCANNED = conf(app=("before", "follow"), deploy=("before", "follow"))


def test_a_check_a_slice_took_off_the_table_still_runs_before_its_push():
    """The driver reads the file off the tree as it starts, so an edit there
    took the scan off an entry with nobody asked (review of P1)."""
    for edited in (conf(deploy=("before", "follow")),       # one entry's
                   conf(app=("before", "follow")),          # a sibling's
                   conf(),                                  # both
                   conf(table=False)):                      # the table
        for commit in (True, False):
            with door(SCANNED) as d:
                r = rewrites_the_table(d, edited, commit)
                r.commands[SCAN] = [1]
                d.stops("delivery_hold")
                assert not d.out(d.app) and not d.out(d.deploy), edited


def test_a_repos_new_entry_does_not_take_the_others_checks_off_it():
    with door(conf(app=("before", "follow"), deploy=()).replace(
            "[delivery]\n", f'[delivery]\nothers = ["{SCAN} the others"]\n')
            ) as d:
        r = rewrites_the_table(d, conf(app=("before", "follow")))
        r.commands[f"{SCAN} the others"] = [1]
        [ask] = d.stops("delivery_hold").asks
        assert "Deploy" in ask["headline"] and not d.out(d.deploy)


def test_the_checks_of_the_slices_start_hold_once_origin_has_its_table():
    """App's push takes the edited table to origin before Deploy goes out."""
    with door(SCANNED) as d:
        r = rewrites_the_table(d, conf())
        r.commands[SCAN] = [0, 0, 1]        # App's, Deploy's; App has followed
        r.gate_at = {5: lambda loop: t.local_commit(d.deploy, "src/more.py")}
        d.stops("delivery_hold")
        assert d.out(d.app) and not d.out(d.deploy)
        r = d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")
        assert not d.out(d.deploy)
        d.again()
        assert d.deliver() is False and d.out(d.deploy)


def test_a_check_the_slice_adds_runs_beside_the_ones_it_found():
    other = SCANNED.replace(f'["{SCAN}"]', '["scan --all"]')
    with door(SCANNED) as d:
        r = rewrites_the_table(d, other)
        assert d.deliver() is False
        assert r.did.index(f"{SCAN} App") < r.did.index("scan --all App")
        assert f"{SCAN} Deploy" in r.did and "scan --all Deploy" in r.did
    # the project's first table: nothing stood there before it
    with door(conf(table=False)) as d:
        r = rewrites_the_table(d, SCANNED)
        r.commands[SCAN] = [1]
        d.stops("delivery_hold")


def test_the_stop_on_a_check_no_longer_in_the_file_says_so():
    said = "This check is no longer in `.aiworkflowrc`"
    with door(SCANNED, commands={SCAN: [1]}) as d:
        [ask] = d.stops("delivery_hold").asks
        assert said not in ask["body"]
        r = rewrites_the_table(d, conf())
        r.commands[SCAN] = [1]
        [ask] = d.stops("delivery_hold").asks
        assert said in ask["body"]
        assert "takes it from, this tree or origin" in t.flat(ask["body"])


def test_with_no_phase_in_the_primary_repo_the_table_is_the_one_origin_had():
    """A doc-writer's or a test-fixer's edit is the slice's too."""
    with door(SCANNED) as d:
        d.r.state["phases"]["1"]["landed"] = {
            "root": str(d.deploy), "base": d.start[d.deploy],
            "head": d.head(d.deploy)}
        r = rewrites_the_table(d, conf())
        r.commands[SCAN] = [0, 0]
        assert d.deliver() is False
        assert r.did.count(f"{SCAN} App") == r.did.count(f"{SCAN} Deploy") == 1
        assert d.r.state["delivery"]["table_at"] == d.start[d.app]
        # origin has the edited table by now
        t.local_commit(d.deploy, "src/later.py")
        d.r._save_state()
        d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")


def test_a_table_that_never_read_before_the_slice_is_none_and_that_is_said():
    """Nobody can mend a commit that is out, so a stop on one was for good."""
    with door("[delivery") as d:
        d.r.project_dirs = {t.PROJECT: d.app}
        r = rewrites_the_table(d, conf(app=("before", "follow")))
        assert d.deliver() is False and d.out(d.app)
        assert r.did.count(f"{SCAN} App") == 1
        [said] = [line for line in (d.slice_dir / "log.txt").read_text()
                  .splitlines() if "is not valid TOML" in line
                  and "[delivery]" in line]
        assert "taken for none" in said


def test_a_hit_that_is_nothing_is_accepted_by_the_operators_answer_alone():
    """The document said that what was found has to come out of its commit,
    whatever it was. Who clears a hit that is none is the operator, and the
    check itself reads it: the driver passes none over (review of P1)."""
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [1]
        [ask] = d.stops("delivery_hold").asks
        assert [o["label"] for o in ask["options"]] == [
            "Clear it", "Accept it", "Stop the slice"]
        assert ask["recommend"] == "Clear it"
        body = t.flat(ask["body"])
        assert "a later commit leaves it in the history" in body
        assert "Where it is nothing that has to stay back, accept it" in body
        assert "runs again and reads this answer" in ask["options"][1]["line"]
        # whatever was answered, the check has the last word
        r = d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")
        assert r.did.count(f"{SCAN} App") == 1 and not d.rows


def test_a_check_that_holds_a_later_push_does_not_say_nothing_went_out():
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [0, 1]
        d.r.commands[FOLLOW] = [
            lambda *_: t.local_commit(d.app, "src/later.py") and 0]
        body = d.stops("delivery_hold").asks[0]["body"]
        assert "Nothing of the slice has gone out" not in body
        assert "before is on origin, and these commits are not" in body


def test_a_check_past_its_cap_holds_the_push_too():
    with door(conf(app=("before", "follow"))) as d:
        d.r.commands[SCAN] = [None]
        assert "no exit within the driver's cap" in \
            d.stops("delivery_hold").details


def test_every_check_runs_in_order_and_any_exit_but_0_holds_the_push():
    """A crash of the check and a command that is not there among them: what
    it would have found is not known."""
    config = conf(app=("before", "follow")).replace(
        f'["{SCAN}"]', f'["{SCAN}", "licences"]')
    with door(config, ahead=("App",)) as d:
        d.r.commands["licences"] = [2]
        d.stops("delivery_hold")
        assert [cmd for cmd, *_ in d.r.command_calls] == [SCAN, "licences"]
        for code in (127, -9):
            d.again(commands={"licences": [code]})
            d.stops("delivery_hold")
            assert not d.rows and not d.out(d.app)
        d.again()
        assert d.deliver() is False and d.out(d.app)


def test_the_next_repo_is_gated_and_checked_as_the_first_ones_build_left_it():
    """A green PilotApp build pins its images in PilotDeploy: what was gated
    and checked there before the first push is not what goes out."""
    def pins(loop, d):
        t.pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        return 0

    # a check that passed on the range before finds something in this one
    with door(conf(deploy=("before", "follow"))) as d:
        d.r.commands.update({FOLLOW: [lambda loop, *_: pins(loop, d)],
                             SCAN: [0, 1]})
        d.stops("delivery_hold")
        assert d.out(d.app) and not d.out(d.deploy)
        first, second = [env["DEV_PUSH_RANGE"] for cmd, _, env
                         in d.r.command_calls if cmd == SCAN]
        assert first != second

    # and a lint that was green there before is red, which no fixer takes
    with door() as d:
        def breaks_the_lint(loop, *_):
            loop.gate_cmd = "kc project lint --project app"
            loop.delivery_gates[:] = [True, False]
            return pins(loop, d)
        d.r.commands[FOLLOW] = [breaks_the_lint]
        assert d.deliver() is True
        assert d.out(d.app) and not d.out(d.deploy)
        assert d.rounds[-1]["outcome"] == "back" and not d.r.devlock.held
        [rec] = d.r.state["red_phases"].values()
        assert (rec["target"], rec["rows"][0]["verb"]) == ("../Deploy", "lint")


def test_a_check_stands_on_its_range_and_runs_again_on_another():
    """No commit goes out unread: origin's rebase, and a fix after it, make
    another range."""
    with door(conf(app=("before", "follow"), deploy=("before", "follow"))
              ) as d:
        d.r.gate_at = {3: lambda loop: t.pushed(
            d.app_far, "src/theirs.py", "x = 1\n")}
        assert d.deliver() is False
        ranges = [(cwd.name, env["DEV_PUSH_RANGE"])
                  for cmd, cwd, env in d.r.command_calls if cmd == SCAN]
        assert [name for name, _ in ranges] == ["App", "Deploy", "App"]
        assert ranges[0][1] != ranges[2][1]
        assert ranges[2][1].endswith(f"..{d.head(d.app)}")


def test_the_hold_is_the_first_step_and_a_fixers_round_has_it_read_again():
    with door(script=[fixer("clean", effect=fixes())], ahead=("App",),
              delivery_gates=[False]) as d:
        d.r._owed_hold = lambda: d.r.did.append("hold")
        assert d.deliver() is False
        assert d.r.did[:4] == ["hold", "gate App", "test-fixer", "hold"]
        assert d.r.did.count("hold") == 2


def test_a_fixers_commit_in_the_gate_leaves_what_was_cleared_for_the_push():
    """The hold is read again behind it, and passes: the entry names the very
    test it mended (review of W3's fixes, blocking 7)."""
    with door(ahead=("App",), delivery_gates=[False], script=[fixer(
            "clean", "before_slice", fixes("tests/test_race.py"))]) as d:
        eid = close_out.append_entry(
            d.slice_dir, "defect", "A timing-dependent test went red once",
            "`tests/test_race.py` waits 50 ms.", by="code-reviewer R1",
            labels={"area": "sensitive", "repo": "App"})
        close_out.add_note(d.slice_dir, eid, "wrap-up", "A flake.",
                           clears="push")
        d.r.state["wrap_up"] = {"outcome": "landed", "store": "s",
                                "entries": [eid]}
        assert d.deliver() is False and d.out(d.app)
        assert d.r.did[:2] == ["gate App", "test-fixer"]
        [entry] = close_out._read_store(d.slice_dir)["entries"]
        assert f"commit `{d.head(d.app)[:12]}` changed" in \
            entry["notes"][-1]["text"][0]


def test_the_hold_is_read_again_after_a_red_builds_fixer():
    """Its session writes in the report as the gate's fixer does, and what it
    wrote there may be owed before the next push."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", fixes())],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r._owed_hold = lambda: d.r.did.append("hold")
        assert d.deliver() is False and d.out(d.app)
        did = d.r.did[d.r.did.index("test-fixer"):]
        assert "hold" in did[:did.index("push App")]


def test_a_byte_that_is_no_text_in_a_checks_output_ends_no_run():
    """The driver quotes that output and looks for an answer in it: an error
    there would come back at each resume, in place of the question."""
    def prints(code):
        return lambda loop, env, log: log.write_bytes(b"\xff found\n") * 0 + code
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [prints(1)]
        [ask] = d.stops("delivery_hold").asks
        assert "found" in ask["body"]
        d.again(commands={SCAN: [prints(0)]})
        assert d.deliver() is False and d.out(d.app)


NO_ENTRY = "`[delivery]` has no entry for it and names no `others`"
NO_BEFORE = "`[delivery]` has an entry for it that names no `before`"


def test_a_repo_that_goes_out_unread_is_named_each_round_whoever_pushes_it():
    """The log's line and the dispatch's were written of the driver's own push
    alone (review of the driver's fixes)."""
    by_hand = "## Push order\n\n- by hand — the stage's first deploy"
    for config, plan in ((conf(app=("before",), deploy=()), ""),
                         (conf(app=("before", "follow"), deploy=()), by_hand),
                         (conf(app=("before", "follow"), deploy=()), "")):
        with door(config, plan=plan) as d:
            for n in (1, 2):
                assert d.deliver() is False
                lines = logged(d, "no check of the project's reads")
                assert len(lines) == n and all(
                    f"{d.deploy}'s push: {NO_ENTRY}" in ln for ln in lines)
                [told] = [ln for ln in delivery.told(d.r).splitlines()
                          if "NO CHECK of the project's read" in ln]
                assert str(d.deploy) in told and NO_ENTRY in told
                delivery.tested(d.r)
                t.local_commit(d.deploy, f"src/more{n}.py")


def test_an_entry_that_names_no_check_is_named_beside_those_that_do():
    """It may mean that its repo needs none, and nobody can tell that from one
    that was forgotten."""
    others = conf(app=("follow",), deploy=("follow",)).replace(
        "[delivery]\n", f'[delivery]\nbefore = ["{SCAN}"]\n'
        f'others = ["{SCAN} the others"]\n')
    for config in (conf(app=("before", "follow")), others):
        with door(config) as d:
            assert d.deliver() is False and d.out(d.deploy)
            assert f"read what it carried: {NO_BEFORE}" in told_of(
                d, d.deploy)[0]
            assert NO_BEFORE in logged(d, f"reads {d.deploy}'s push")[0]
            assert delivery.unread(d.r, [d.app, d.deploy]) == {
                d.deploy: NO_BEFORE}


def test_a_dry_run_names_the_primary_repo_too_where_the_docs_go_out_unread():
    for app, why in (((), NO_ENTRY), (("follow",), NO_BEFORE)):
        with door(conf(app=app, deploy=("before", "follow"))) as d:
            assert delivery.unread(d.r, [d.deploy]) == {d.app: why}
    with door(conf(app=(), deploy=("before",), push=False)) as d:
        assert delivery.unread(d.r, [d.deploy]) == {}, "nothing goes out"


# -- where the acceptance session delivers -------------------------------------

def test_the_session_delivers_where_the_driver_cannot():
    by_hand = "## Push order\n\n- by hand — the stage's first deploy"

    def conflicts(d):
        t.pushed(d.app_far, "src/slice.py", "theirs\n")

    for config, plan, before, why in (
            (conf(app=("before",), deploy=()), "", None,
             "the project names no command that follows a build"),
            (conf(app=("before", "follow")), by_hand, None,
             "the plan has it delivered by hand: the stage's first deploy"),
            (conf(app=("before", "follow")), "", conflicts,
             "origin was not taken in: App, git's rebase did not finish")):
        with door(config, plan=plan) as d:
            if before:
                before(d)
            assert d.deliver() is False
            assert d.rounds[-1]["outcome"] == "agent"
            assert d.rounds[-1]["why"].startswith(why), d.rounds[-1]["why"]
            assert not d.rows and d.r.devlock.held
            assert f"{SCAN} App" in d.r.did, "gated and checked all the same"
            assert not delivery.by_driver(d.r)
            said = delivery.told(d.r)
            assert "What the project's checks before the push wrote" in said
            assert "The driver delivers" not in said


def test_a_repo_origin_is_left_out_of_mid_round_is_the_sessions_and_it_is_told():
    """The first repo's build commits what the second cannot be rebased
    onto."""
    with door() as d:
        d.r.commands[FOLLOW] = [
            lambda *_: t.pushed(d.deploy_far, "src/slice.py", "theirs\n") and 0]
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        assert d.out(d.app) and not d.out(d.deploy)
        out = f"{d.app}: `{d.head(d.app)[:12]}` is on origin/main"
        said = t.flat(delivery.told(d.r))
        assert "This slice's pushes, and the waits for what they start, are " \
            "yours: origin was not taken in: Deploy" in said
        assert "These are out already" in said and out in said
        # a round after a stop pushed nothing itself, and says it too
        d.r.state["delivery"]["rounds"][-1]["outcome"] = "agent"
        d.again()
        assert d.deliver() is False and not d.rounds[-1]["pushes"]
        assert out in t.flat(delivery.told(d.r))


def pushes(code=0):
    """A wrapper that makes the push and then exits `code`."""
    def makes(loop, env, log_path):
        sh(env["DEV_PUSH_REPO"], "push", "-q", "origin",
           f"{env['DEV_PUSH_COMMIT']}:refs/heads/{env['DEV_PUSH_BRANCH']}")
        return code
    return makes


def told_of(d, root):
    """The dispatch's lines on the pushes of `root`: the last one's, then
    each earlier one's."""
    lines = delivery.told(d.r).splitlines()
    at = next(n for n, ln in enumerate(lines)
              if ln.startswith(f"  - {root}: "))
    return [lines[at], *itertools.takewhile(
        lambda ln: ln.startswith("    - before it"), lines[at + 1:])]


def test_every_push_no_test_round_has_ruled_on_is_told_with_its_findings():
    """PilotApp's code went out, the stage rolled and the wrapper found a
    failed read. Acceptance answered `blocked`, and what put that right was a
    push whose build skipped its work: the next session read of that one
    alone, and in its log that no deployed check is owed (review of P1)."""
    with door(conf(app=("before", "push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1), pushes(8), pushes()]
        assert d.deliver() is False         # and its acceptance round is blocked
        first = d.head(d.app)
        second = t.local_commit(d.app, "docs/page.md")
        assert d.deliver() is False
        assert len(d.rounds) == 2
        last, before = told_of(d, d.app)
        assert f"`{second[:12]}` is on origin/main" in last
        assert "ended with exit 8" in last
        assert before.startswith(f"    - before it, `{first[:12]}`")
        rolled = d.rows[0]
        assert "ended with exit 1" in before
        for ran in ("push", "follow"):
            assert rolled[ran]["log"] in before
        assert "speaks of that push alone" in t.flat(delivery.told(d.r))
        # what a check recorded before each of the two
        checks = delivery.told(d.r).split("checks before the push wrote")[1]
        for sha, check in zip((first, second), (
                rnd["checks"][-1] for rnd in d.rounds), strict=True):
            assert f"up to `{sha[:12]}`: {check['log']}" in checks
        # an acceptance round ruled on both, and their findings are ruled on
        # with them
        delivery.tested(d.r)
        third = t.local_commit(d.app, "docs/more.md")
        assert d.deliver() is False
        last, *earlier = told_of(d, d.app)
        assert third[:12] in last
        assert [sha[:12] in line for sha, line in zip(
            (second, first), earlier, strict=True)] == [True, True]
        assert all("an earlier test round ruled on it" in line
                   and ".log" not in line for line in earlier)
        checks = delivery.told(d.r).split("checks before the push wrote")[1]
        assert first[:12] not in checks and third[:12] in checks


def test_a_session_that_pushes_the_rest_is_told_what_is_out_of_the_same_repo():
    """The driver's first push rolled the stage, and the next one is the
    session's, since origin conflicts by then."""
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False         # its acceptance round is blocked
        first = d.head(d.app)
        sh(d.app_far, "pull", "-q")
        t.pushed(d.app_far, "src/page.py", "theirs\n")
        t.local_commit(d.app, "src/page.py")
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        said = delivery.told(d.r)
        assert "These are out already, and no push" not in said
        more = said.split("These went out of repos you push more of")[1]
        assert f"{d.app}: `{first[:12]}` is on origin/main" in more
        assert "ended with exit 1" in more


def test_a_red_build_of_the_drivers_is_told_once_to_a_session_that_delivers():
    with door(loop=BuildLoop, here=[[T1]],
              script=[fixer("issues", "in_slice", target="../Deploy")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is True
        [pid] = d.r.state["red_phases"]
        d.merges(pid, d.deploy)
        t.pushed(d.deploy_far, "src/slice.py", "theirs\n")
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        out = delivery.told(d.r).split("These are out already")[1]
        assert out.count(d.head(d.app)[:12]) == 1
        assert "its BUILD RED" in out and "not the driver" not in out


def test_two_pushes_of_one_round_are_both_told():
    """A docs commit that mends a red job goes out behind the push that
    rolled."""
    with door(conf(app=("push", "follow")), loop=BuildLoop, here=[[]],
              ahead=("App",),
              script=[fixer("clean", "in_slice", fixes("docs/model.yaml"))],
              commands={WRAP: [pushes(1), pushes(8)],
                        FOLLOW: [lists_red(T1)]}) as d:
        first = d.head(d.app)
        assert d.deliver() is False
        last, before = told_of(d, d.app)
        assert "nothing red" in last and "ended with exit 8" in last
        assert f"`{first[:12]}`: its BUILD RED" in before
        assert "ended with exit 1" in before


def test_the_session_that_delivers_is_told_why_and_in_what_order():
    order = "## Push order\n\n- ../Deploy — its key is pinned\n- app"
    for config, plan, says, silent in (
            (conf(app=("before",), deploy=()), order,
             ("names no command that follows a build", "PLACE"), ()),
            (conf(), order + "\n- by hand — the stage's first deploy",
             ("delivered by hand: the stage's first deploy", "PLACE"), ()),
            (conf(app=("before",), deploy=()),
             "## Push order\n\n- by hand — the stage's first deploy",
             ("delivered by hand: the stage's first deploy.",),
             ("the order they go out in",)),
            # nothing out of the ordinary: the procedure doc says it all
            (conf(app=("before",), deploy=()), "", (),
             ("are yours", "## Push order"))):
        with door(config, plan=plan) as d:
            assert d.deliver() is False
            assert d.rounds[-1]["outcome"] == "agent"
            said = t.flat(delivery.told(d.r))
            for part in says:
                assert part.replace("PLACE", f"the order they go out in: "
                                    f"{d.deploy}, then {d.app}.") in said
            assert not any(part in said for part in silent)


def test_a_repo_nothing_follows_is_the_sessions_to_wait_for():
    with door(conf(app=("follow",), deploy=("before",))) as d:
        assert d.deliver() is False
        by_repo = {line.split(":")[0].strip("- "): line
                   for line in delivery.told(d.r).splitlines()
                   if "is on origin" in line}
        assert "NO COMMAND FOLLOWS" in by_repo[str(d.deploy)]
        assert "a wait your procedure doc orders for it is yours" in \
            by_repo[str(d.deploy)]
        assert "is yours" not in by_repo[str(d.app)]


def test_the_projects_first_table_is_gone_by_once_the_run_has_it():
    """Origin brings it while the slice runs, and the session delivered with no
    word of why (review of P1's last fixes). A resume would have read it."""
    with door(conf(table=False)) as d:
        assert not d.r.cfg.follows, "as the driver started"
        t.pushed(d.app_far, ".aiworkflowrc", conf(app=("before", "follow")))
        assert d.deliver() is False
        assert [row["outcome"] for row in d.rows] == ["delivered"] * 2
        assert d.r.did.index(f"{SCAN} App") < d.r.did.index("push App") \
            < d.r.did.index(f"{FOLLOW} App")
        assert len(logged(d, "the run goes by it from here on")) == 1
    # one that was there stays as it was read then
    with door() as d:
        assert d.r.cfg.follows
        t.pushed(d.app_far, ".aiworkflowrc", conf().replace(FOLLOW, "another"))
        assert d.deliver() is False
        assert f"{FOLLOW} App" in d.r.did and "another App" not in d.r.did


def test_a_first_table_that_rests_on_another_lease_waits_for_the_next_start():
    with door(conf(table=False, lease=False)) as d:
        assert not d.r.cfg.follows
        t.pushed(d.app_far, ".aiworkflowrc", conf())
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent" and not d.rows
        why = ("`.aiworkflowrc` gained its `[delivery]` table after this driver "
               "started, and its `lease` is not what the driver started with")
        assert f"are yours: {why}" in t.flat(delivery.told(d.r))
        assert logged(d, f"[delivery] {why}")
        d.again()
        assert d.deliver() is False
        assert [row["outcome"] for row in d.rows] == ["delivered"] * 2


# -- how the follow command says it ended --------------------------------------

def test_a_command_that_cannot_tell_is_run_once_more_and_then_the_run_stops():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [3, None, 9]
        bail = d.stops("blocked", question=False)
        assert "could not tell, twice" in bail.details
        assert "no exit within the driver's cap" in bail.details
        assert d.r.did.count("push App") == 1
        # the push is out: the resume follows the same commit, and pushes none
        r = d.again(commands={FOLLOW: [7, 0]})
        assert d.deliver() is False
        assert "push App" not in r.did and r.did.count(f"{FOLLOW} App") == 2
        assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_a_command_that_hung_to_the_drivers_cap_is_not_started_again():
    """It would hold the lease for as long once more."""
    for config, cmd in ((conf(), FOLLOW),
                        (conf(app=("push", "follow")), WRAP)):
        with door(config, ahead=("App",)) as d:
            d.r.commands[cmd] = [None]
            bail = d.stops("blocked", question=False)
            assert "no exit within the driver's cap of 3 hours" in bail.details
            assert d.r.did.count(f"{cmd} App") == 1


def test_a_failed_rollout_is_the_test_phases_first_fact_and_the_rest_waits():
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        assert d.out(d.app) and not d.out(d.deploy)
        said = delivery.told(d.r)
        assert said.startswith("- First: the rollout of App did not come")
        assert "its build green and its ROLLOUT FAILED" in t.flat(said)
        assert f"- {d.deploy}: NOT PUSHED YET" in said
        # the driver's own entry, which the session amends to what it found
        log = d.rows[0]["follow"]["log"]
        report = t.entries_in_full(d.slice_dir)
        assert (f"See to the rollout of App at {d.head(d.app)[:12]}: it did not "
                "come through") in report
        assert f"output: {log}" in report
        assert f"> {FOLLOW}: its output" in report
        # found right after all: the loop owes the rest a round of its own
        assert delivery.owes(d.r) and not d.r._all_out()
        delivery.tested(d.r)
        assert d.deliver() is False
        assert d.out(d.deploy) and d.r._all_out()
        assert d.r.did.count("push App") == 1, "that push is ruled on"


def test_a_failed_rollout_is_one_event_whatever_stops_the_run_behind_it():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        d.r.state["delivery"]["rounds"][-1]["outcome"] = None   # killed there
        del d.r.state["delivery"]["rounds"][-1]["pushes"][-1]["event"]
        d.r._save_state()
        d.again()
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        assert [e["id"] for e in entries(d, "rollout of App")] == [
            d.rows[0]["event"]]


def test_a_criterion_can_wait_for_a_push_that_is_still_to_come():
    """`owed` with no `owed_after`, while a failed rollout keeps a repo back
    that it needs, and no longer once that repo is out. The lease is kept
    between the two rounds: nothing is left but a push."""
    def rules(**verdict):
        return (*V["test_clean"], lambda loop: t.write_criteria(
            loop.slice_dir, t.PASSED, verdict))
    waits = rules(verdict="owed", rationale="It needs Deploy's push.")
    for second, code in ((rules(**t.PASSED), 0), (waits, 3)):
        with door() as d, patched(DoorLoop, _nudge=lambda *a, **kw: None):
            assert d.runs([waits, second], commands={FOLLOW: [2]}) == code
            assert not d.r.script and d.out(d.deploy)
            first, last = prompts(d.r, "test-agent")
            assert "that needs them is `owed` here, its rationale naming" in \
                t.flat(first)
            assert "NOT PUSHED YET" not in last
            assert (d.slice_dir / "log.txt").read_text().count(
                "devlock ACQUIRED") == 1
            if code:
                bail = json.loads((d.slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "unverified"
                assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_with_no_test_phase_a_failed_rollout_is_looked_at_before_the_rest():
    """The next repo went out at once, and the run ended with an empty report
    (review of W4)."""
    with door(conf(test=False)) as d:
        seen = []

        def looks(loop):
            seen.append("push Deploy" in loop.did)
        clean = (*V["test_clean"], looks)
        assert d.runs([clean, clean], commands={FOLLOW: [2]}) == 0
        assert seen == [False, True] and d.out(d.deploy)
        first, last = map(t.flat, prompts(d.r, "test-agent"))
        assert "- First: the rollout of App did not come through" in first
        assert "- The driver delivers this slice: - " in first
        assert "procedure doc orders" not in first + last
        [entry] = entries(d, "the rollout of App at")
        assert "the rollout came through" in entry["strike"]["reason"]


def test_a_session_behind_the_drivers_delivery_is_told_of_no_push_of_its_own():
    """No push, no rebase and no residue fixed on the spot, since a commit
    there starts another delivery. A session that pushes is told as before."""
    mine = ("Pushing is this phase's, production included",
            "Pushing and rolling dev for this slice's verification",
            "that push is this phase's", "after a rebase still applies",
            "Fix it in this session")
    theirs = ("What your procedure doc has you do on dev for this slice's "
              "verification is pre-authorized",
              "make no push of your own, and no rebase before one",
              "is neither appended nor fixed here")
    both = ("The driver holds the devlock, and dev is this slice's meanwhile.",
            "Running a promotion pipeline is operator-gated",
            "the substitute named is the evidence to cite for each",
            "do not re-run them to confirm it",
            "the docs and the delivery again, and another round")
    plan = "## Driver rulings\n\n- gate app — the CI build — no database here"
    for config, told, silent in ((conf(), theirs, mine),
                                 (conf(table=False), mine, theirs)):
        with door(config, plan=plan) as d:
            d.r.fake_git.unpushed.clear()
            d.r._assert_pushed = lambda *a: None
            assert d.deliver() is False
            d.r._acquire_devlock("acceptance")
            said = t.flat(d.r._test_prompt(1, d.slice_dir / "r1.json"))
            for words in (*told, *both):
                assert words in said, words
            for words in silent:
                assert words not in said, words


def test_a_phase_or_a_commit_since_a_failed_rollout_is_an_answer_to_it():
    """The operator's own fix over the stop has to go out to be one."""
    for answers in (lambda d: d.merges("2", d.app),
                    lambda d: t.local_commit(d.deploy, "chart/fix.yaml")):
        with door() as d:
            d.r.commands[FOLLOW] = [2]
            assert d.deliver() is False
            assert d.deliver() is False and not d.out(d.deploy)
            answers(d)
            assert d.deliver() is False
            assert d.out(d.app) and d.out(d.deploy)


def test_nothing_else_goes_out_over_a_failed_rollout_nobody_has_looked_at():
    """A stop in Acceptance, at its door, and right as the failure was put
    on record: the resume starts with Acceptance, or with the session that
    rules the criteria where the project has `test_phase` off."""
    blocked = ("test-agent", {"outcome": "blocked", "summary": "it is down"})

    def halts(loop):
        raise Halted("before the test phase")

    for config, stopped in ((None, "blocked"), (None, "halted"),
                            (None, "killed"), (conf(test=False), "blocked")):
        with door(config) as d:
            script = [blocked] if stopped == "blocked" else [
                (*V["test_clean"], halts)]
            code = d.runs(script, commands={FOLLOW: [2]})
            assert code == (3 if stopped == "blocked"
                            else t.run_loop.EXIT_HALTED)
            assert d.r.did.count("push Deploy") == 0
            d.r.state = t.load_state(d.slice_dir)
            if stopped == "killed":
                d.r.state["delivery"]["rounds"][-1]["outcome"] = None
                d.r.state["in_flight"] = None
            seen = []
            clean = (*V["test_clean"], lambda loop, seen=seen: seen.append(
                list(loop.did)))
            assert d.runs([clean, clean], at=d.r.state["run_phase"]) == 0
            assert "push Deploy" not in seen[0]
            assert "push Deploy" in seen[1] and d.out(d.deploy), stopped


def test_a_stop_that_no_document_carries_quotes_the_end_of_the_output():
    """The session reads such a stop in bailout.json alone, and a command says
    the way out in its last line (review of P1's last fixes)."""
    way_out = "nothing builds this repo: start it by hand, then resume"
    for cmd in (FOLLOW, WRAP):
        with door(conf(app=("push", "follow")), ahead=("App",)) as d:
            d.r.commands[WRAP] = [pushes()]
            d.r.commands[cmd] = [says(4, "looking", way_out)] * 3
            bail = d.stops("blocked", question=False)
            assert bail.details.endswith(
                f"The end of its output:\n\n> looking\n> {way_out}")
            assert way_out in json.loads(
                (d.slice_dir / "bailout.json").read_text())["details"]


def test_a_wrapper_that_a_stop_left_at_work_is_told_with_its_log():
    """The driver alone was killed: its wrapper went on to the end of what it
    checks, and the session read that it was cut short, with no word of the log
    (review of P1's last fixes)."""
    def killed(loop, env, log_path):
        says(0, "the site was down for 40 s", does=pushes())(
            loop, env, log_path)
        raise KeyboardInterrupt
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [killed]
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        r = d.again()
        assert d.deliver() is False and f"{WRAP} App" not in r.did
        [line] = told_of(d, d.app)
        at = d.slice_dir / "delivery" / "r1" / "App_push"
        assert f"stopped while the push command `{WRAP}` was at work" in line
        assert f"is in {at}.log, and its files in {at}" in line
        assert "cut short" not in line and "ended with" not in line


# -- a red build ---------------------------------------------------------------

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


T1, T2 = "a.spec › adds", "b.spec › sorts"


def test_a_red_build_a_fixer_settles_is_pushed_and_built_again():
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", fixes())],
              commands={FOLLOW: [lists_red(T1, T2)]}) as d:
        first = d.head(d.app)
        assert d.deliver() is False
        did = [step for step in d.r.did if not step.startswith("gate Deploy")]
        assert did[2:] == [
            "push App", f"{FOLLOW} App", "tests App", "test-fixer", "gate App",
            "gate App", "push App", f"{FOLLOW} App", "gate App"]
        assert d.out(d.app)
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]
        assert len(d.rounds) == 1
        # each test placed on the commit before the slice, by one run there
        assert d.r.ran_there == [d.start[d.app]]
        [prompt] = prompts(d.r, "test-fixer")
        said = t.flat(prompt)
        assert f"the build of App that push started, of `{first[:12]}`, is " \
            "red. You take it first." in said
        assert "went red again when the driver ran those it listed alone" \
            in said
        assert "went red in the build on 1 test" in said
        assert "pushes it and follows its build" in said
        assert "one such round a round of the delivery" in said


def test_a_red_build_the_slice_made_is_a_red_phase_with_the_lease_let_go():
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is True
        assert not d.r.devlock.held
        assert d.rounds[-1]["outcome"] == "back"
        [(pid, rec)] = d.r.state["red_phases"].items()
        name = f"Delivery r1's build of App at {d.head(d.app)[:12]}"
        assert rec["sweep"] == name and rec["appended"]
        plan = (d.slice_dir / "plan.md").read_text()
        assert f"### P{pid} — Resolve the red of {name} in app" in plan
        assert "pushed and built again" in t.flat(plan)
        # the full test run is not owed for it: the next build is the second
        assert not d.r._full_run_owed()


def test_a_suite_red_in_the_next_build_too_gets_a_phase_and_no_second_fixer():
    with door(loop=BuildLoop, here=[[T1], [T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", fixes())],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        assert d.deliver() is True
        assert d.r.did.count("test-fixer") == 1
        assert [row["outcome"] for row in d.rows] == ["build_red"] * 2
        [rec] = d.r.state["red_phases"].values()
        assert rec["target"] == "app"


def test_a_red_no_run_here_shows_is_the_fixers_with_the_builds_log():
    """Every listed test passes here, the build left no list, or what it lists
    cannot run: the build is the one row, and the fixer has its log."""
    many = [f"t{n}" for n in range(26)]
    for here, tests, said in (
            ([[]], (T1,), "every test it listed passed when the driver ran "
                          "them alone in this environment"),
            ([], (), "it left no list of them in DEV_FAILED_TESTS"),
            ([], many, "it listed 26, over the 25 the driver runs alone"),
            ([None], (T1,), "app's run left no DEV_FAILED_TESTS list")):
        with door(loop=BuildLoop, here=here, ahead=("App",),
                  script=[fixer("clean", "in_slice", fixes())],
                  commands={FOLLOW: [lists_red(*tests)]}) as d:
            assert d.deliver() is False
            assert [row["outcome"] for row in d.rows] == [
                "build_red", "delivered"]
            [prompt] = prompts(d.r, "test-fixer")
            assert said in t.flat(prompt), said
            assert str(d.slice_dir / "delivery" / "r1" / "App_follow.log") \
                in prompt
            assert not d.r.ran_there


def test_a_fixer_blocked_on_a_build_whose_tests_pass_here_is_the_operators():
    """Nothing goes on over it: the build deployed nothing. The question holds
    the fixer's words, so no event tells them a second time."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("blocked", summary="the node is down")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        [ask] = d.stops("delivery_red").asks
        assert "the node is down" in ask["body"]
        assert entries(d, "was blocked on") == []


class Suites(BuildLoop):
    """BuildLoop whose components each have a run of their own: `each` is
    {component: (outcome, the tests it lists as red, or None for one that
    leaves no list, how many tests it counts, or its summary)}."""

    each = {}

    def _sweep_exec(self, argv, root, log_path, env=None):
        name = argv[4]
        self.did.append(f"tests {name}")
        outcome, reds, count = self.each[name]
        Path(log_path).write_text(
            count if isinstance(count, str) else
            f"{count} passed in 0.10s\n" if count else "ran\n")
        if reds is not None:
            Path(env["DEV_FAILED_TESTS"]).write_text(
                "".join(f"{name}\n" for name in reds))
        return outcome, None


def build_rows(each, *tests, plan="", manifest=True):
    """What a build of App that listed `tests` comes to here."""
    with door(loop=Suites, ahead=("App",), plan=plan) as d, patched(
            t.run_loop, load_project_dirs=lambda cwd: dict.fromkeys(
                each, Path(cwd))):
        d.r.each, d.r.project_dirs = each, dict.fromkeys(each, d.app)
        if not manifest:
            (d.app / ".kubecoder" / "project.yaml").unlink()
        own = d.slice_dir / "follow"
        own.mkdir()
        log = d.slice_dir / "follow.log"
        log.write_text("red\n")
        t.run_loop.failed_tests_path(log, None).write_text(
            "".join(f"{name}\n" for name in tests))
        rows = quiet(lambda: d.r._build_rows(
            d.app, d.head(d.app), {"log": str(log), "dir": str(own)}, "r1"))
        return rows, d.r.did


def test_a_component_that_reads_neither_variable_does_not_spoil_the_rerun():
    [row], _ = build_rows({"app": ("green", [], 1),
                           "collector": ("green", None, 0)}, T1)
    assert red_run.passed_again(row) and row["build"]["why"] is None


def test_a_listed_test_nothing_here_ran_did_not_pass():
    for each, tests, why in (
            ({"app": ("green", [], 0)}, (T1,),
             "no run here shows that a component has them"),
            ({"app": ("green", [], 1), "collector": ("green", None, 0)},
             (T1, T2), "1 of the 2 it listed ran here, and passed"),
            ({"app": ("green", [], 1), "web": ("red", None, 3)}, (T1, T2),
             "1 of the 2 it listed ran here, and passed; web's run left no "
             "DEV_FAILED_TESTS list"),
            # what a run counts is not what it passed, nor each test's turn
            ({"app": ("green", [], "2 skipped in 0.10s")}, (T1, T2),
             "no run here shows that a component has them"),
            ({"app": ("green", [], " Test Files  1 passed | 3 skipped (4)\n"
                      "      Tests  1 passed | 240 skipped (241)")}, (T1, T2),
             "1 of the 2 it listed ran here, and passed"),
            ({"app": ("green", [], 5)}, (T1, T2),
             "the runs here counted 5 passes for the 2 it listed, which does "
             "not say that each ran")):
        [row], _ = build_rows(each, *tests)
        assert row["build"]["why"] == why and not red_run.passed_again(row)


def test_a_suite_the_plan_waives_is_not_run_for_a_build():
    waived = "## Driver rulings\n\n- gate web — none — its stage is gone"
    [row], did = build_rows({"app": ("green", [], 1), "web": ("red", [T2], 1)},
                            T1, T2, plan=waived)
    assert did == ["tests app"] and row["component"] is None
    assert "web's tests are waived by the plan" in row["build"]["why"]


def test_a_red_build_of_a_repo_with_no_manifest_is_routed():
    [row], did = build_rows({"app": ("green", [], 1)}, T1, manifest=False)
    assert not did and "no kc manifest" in row["build"]["why"]
    with door(loop=BuildLoop, ahead=("Deploy",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red()]}) as d:
        (d.deploy / ".kubecoder" / "project.yaml").unlink()
        sh(d.deploy, "commit", "-qam", "no manifest")
        d.stops("delivery_red")


def test_what_is_said_of_a_red_build_is_what_was_seen_of_it():
    """Another build where nothing says that the code is at fault; and a red
    that did not run here is not said to have passed, nor to be a test's."""
    listed = BuildLoop, [[]], lists_red(T1)
    for (loop, here, follow), says, headline in (
            (listed, "every test it listed passed here",
             "App's build went red on tests that pass outside it"),
            ((BuildLoop, [], lists_red()), "nothing shows that the code",
             "App's build went red, and nobody could show on what")):
        with door(loop=loop, here=here, ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [follow]}) as d:
            bail = d.stops("delivery_red")
            body = t.flat(bail.asks[0]["body"])
            assert says in body and bail.asks[0]["recommend"] == \
                "Build it again"
            assert "do not go red" not in body
            entry, _ = t.the_one_entry(d.slice_dir)
            assert entry["headline"] == headline
            assert "tests fail" not in json.dumps(entry)
    # a shared repo's suite has no fixer, so none failed to settle it
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r._is_shared = lambda root: Path(root) == d.app
        body = d.stops("delivery_red").asks[0]["body"]
        assert "test-fixer" not in body and "Nothing measured" in body


def test_going_on_over_a_build_that_named_no_test_says_what_it_accepts():
    with door(loop=BuildLoop, ahead=("App",),
              commands={FOLLOW: [lists_red()]}) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": None,
                      "verb": "test"}]}}
        [ask] = d.stops("red_question").asks
        assert "accepts any red test of App for the rest of the run" in \
            ask["options"][1]["line"]
        # a ruling on a `root` that the repo lists covers that alone
        d.r._row_ruled = lambda row: "root"
        d.r.state.pop("red_question")
        [ask] = d.stops("red_question").asks
        assert "accepts any red test of App's `root` for the rest" in \
            ask["options"][1]["line"]


def test_a_red_build_nobody_makes_the_slices_is_the_operators_question():
    """It is noted, with its card asked for, but the build deployed nothing,
    and there is nothing left to push that would start another."""
    for here, there, recommended in (
            ([[]], [], "Build it again"),
            ([[T1]], [[T1]], "Fix it in this slice")):
        with door(loop=BuildLoop, here=here, there=there, ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [lists_red(T1)]}) as d:
            bail = d.stops("delivery_red")
            assert bail.asks[0]["recommend"] == recommended
            entry, route = t.the_one_entry(d.slice_dir)
            assert route == "card:author", entry["headline"]
            assert "red_phases" not in d.r.state
            # built again: the same commit is followed, and not pushed
            r = d.again()
            assert d.deliver() is False
            assert "push App" not in r.did and r.did.count(
                f"{FOLLOW} App") == 1
            assert [row["outcome"] for row in d.rows] == [
                "build_red", "delivered"]


def test_a_build_the_operator_wants_again_is_a_push_under_the_lease():
    """Started by hand before the resume, it rolled the stage under the
    acceptance of whichever slice had taken the lease the stop let go, with
    no roll check, and the session then read the red build's exit beside a
    commit that was delivered (review of P1)."""
    with door(conf(app=("before", "push", "follow")), loop=BuildLoop,
              here=[[]], ahead=("App",), script=[fixer("issues", "unplaced")],
              commands={WRAP: [pushes(6)], FOLLOW: [lists_red(T1)]}) as d:
        red = d.head(d.app)
        [ask] = d.stops("delivery_red").asks
        build = ask["options"][0]
        assert build["label"] == ask["recommend"] == "Build it again"
        assert "The driver pushes an empty commit on top" in build["line"]
        r = d.again(commands={WRAP: [pushes()], FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False and not r.spawned
        # looked at once more, in case somebody had it built, and then built
        # by a push like any other: gated, checked, watched and followed
        assert [step for step in r.did if "Deploy" not in step] == [
            "gate App", "gate App", f"{FOLLOW} App", "gate App",
            f"{SCAN} App", f"{WRAP} App", f"{FOLLOW} App", "gate App"]
        assert all(r.leased)
        again = d.head(d.app)
        assert sh(d.app, "rev-parse", "main^") == red and d.out(d.app)
        assert not sh(d.app, "diff", "--stat", red, again)
        assert d.rows[-1]["commit"] == again
        assert d.rows[-1]["outcome"] == "delivered"
        last, before = told_of(d, d.app)
        assert "ended with exit 0" in last and "nothing red" in last
        assert f"`{red[:12]}`: its BUILD RED" in before


def test_a_build_that_was_built_again_by_hand_is_not_built_once_more():
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        red = d.head(d.app)
        d.stops("delivery_red")
        r = d.again()                       # green by the time it resumes
        assert d.deliver() is False
        assert "push App" not in r.did and d.head(d.app) == red


def test_a_code_red_in_two_builds_is_asked_about_as_that():
    """And the second time the operator has it built, a third push."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again([fixer("issues", "unplaced")], here=[[]],
                    commands={FOLLOW: [lists_red(T1)] * 2})
        [ask] = d.stops("delivery_red").asks
        assert r.did.count("push App") == 1
        assert ask["recommend"] == "Fix it in this slice"
        assert "a second build of the same code was red" in ask["body"]
        r = d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False and r.did.count("push App") == 1


def dies_unasked(mark="asks"):
    """The driver gone between a red build's record and the stop on it: as
    `mark` is saved, `asks` with the build's, `asked` with whatever the driver
    saves first on its way to the stop's."""
    def prep(loop):
        real = loop._save_state

        def save():
            real()
            if not loop.state.get("bailouts") and any(
                    mark in row for rnd in delivery._rounds(loop)
                    for row in rnd["pushes"]):
                raise KeyboardInterrupt
        loop._save_state = save
    return prep


def test_a_question_on_a_red_build_that_nobody_was_asked_is_asked():
    """And nothing is built again on it: that would be their answer. The red
    is the one the test-fixer had."""
    for mark in ("asks", "asked"):
        with door(loop=BuildLoop, here=[[]], ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [lists_red(T1)]}) as d:
            dies_unasked(mark)(d.r)
            with contextlib.suppress(KeyboardInterrupt, Bailout):
                d.deliver()
            with contextlib.suppress(KeyboardInterrupt):
                d.r._save_state()
            r = d.again(here=[[]], commands={FOLLOW: [lists_red(T1)]})
            [ask] = d.stops("delivery_red").asks
            assert "push App" not in r.did and not r.spawned
            assert ask["recommend"] == "Build it again"
            r = d.again(commands={FOLLOW: [lists_red(T1)]})
            assert d.deliver() is False and r.did.count("push App") == 1


def test_a_build_nobody_can_mend_here_is_built_again_once_it_was_put_right():
    """The test-fixer answers `blocked`: a registry was down, a node was
    gone. The resume starts the build that shows it is back."""
    with door(loop=BuildLoop, ahead=("App",), script=[fixer("blocked")],
              commands={FOLLOW: [lists_red()]}) as d:
        d.stops("blocked", question=False)
        r = d.again(commands={FOLLOW: [lists_red()]})
        assert d.deliver() is False and not r.spawned
        assert r.did.count("push App") == 1 and all(r.leased)


def test_a_phase_since_the_question_is_the_answer_and_no_build_is_started():
    """It found nothing to change here, so the operator is asked again."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again([fixer("issues", "unplaced")], here=[[]],
                    commands={FOLLOW: [lists_red(T1)]})
        d.merges("2")
        d.stops("delivery_red")
        assert "push App" not in r.did


def test_the_lease_is_let_go_while_a_red_is_looked_into():
    """The test-fixer's round can take an hour, on a stage a red build left as
    it was; a red phase lets the lease go all along (review of P1)."""
    held = []

    def works(loop):
        held.append(loop.devlock.held)
        fixes()(loop)
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("clean", "in_slice", works)],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is False
        assert held == [False]
        assert d.r.leased == [True] * 4 and d.r.devlock.held
    held.clear()
    # the next repo's gate, once the first push went out
    with door(script=[fixer("clean", "in_slice", works)],
              delivery_gates=[True] * 4 + [False]) as d:
        assert d.deliver() is False and d.out(d.deploy)
        assert held == [False], d.r.did
        assert d.r.did.index("push App") < d.r.did.index("test-fixer")
        assert all(d.r.leased) and d.r.devlock.held


def test_the_phase_the_operator_adds_for_it_is_a_round_of_its_own():
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again()
        t.local_commit(d.app, "src/p2.py")
        r.state["phases"]["2"] = {"status": "merged", "target": t.PROJECT}
        assert d.deliver() is False
        assert [rnd["outcome"] for rnd in d.rounds] == ["back", "delivered"]
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]
        assert r.did.count(f"{FOLLOW} App") == 1


def test_a_suite_red_again_after_its_phase_is_asked_and_a_ruling_lets_it_be():
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": "app",
                      "verb": "test"}]}}
        bail = d.stops("red_question")
        assert "the slice goes on to its acceptance" in \
            bail.asks[0]["options"][1]["line"]
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Driver rulings\n\n- accept app test — go on\n\n"
                           "## Phases\n"))
        r = d.again()
        assert d.deliver() is False
        assert r.did.count(f"{FOLLOW} App") == 0 and not r.script
        assert [row["outcome"] for row in d.rows] == ["red_accepted"]
        assert "BUILD RED, accepted by the operator's ruling" in \
            delivery.told(r)


def test_a_red_phase_that_changed_nothing_in_the_repo_leaves_the_build_red():
    """Its contract has it change no code for a red it does not see. The
    commit is followed again: green by now, or red and the operator's."""
    for later, stops in (([0], False), ([lists_red(T1)], True)):
        with door(loop=BuildLoop, here=[[T1], [T1]], ahead=("App",),
                  script=[fixer("issues", "in_slice")],
                  commands={FOLLOW: [lists_red(T1), *later]}) as d:
            assert d.deliver() is True
            [pid] = d.r.state["red_phases"]
            d.merges(pid)
            if not stops:
                assert d.deliver() is False
                assert [row["outcome"] for row in d.rows] == [
                    "build_red", "delivered"]
                assert d.r.did.count("push App") == 1
                continue
            [ask] = d.stops("delivery_red").asks
            assert f"P{pid} was appended for it, and nothing more is left " \
                "to push in App" in t.flat(ask["body"])
            assert ask["recommend"] == "Build it again"
            assert "it has had none since that phase" in t.flat(ask["body"])
            # built again: red as well, and then green
            r = d.again(here=[[T1]], commands={FOLLOW: [lists_red(T1)] * 2})
            [ask] = d.stops("delivery_red").asks
            assert r.did.count("push App") == 1
            assert ask["recommend"] == "Fix it in this slice"
            r = d.again()
            assert d.deliver() is False and r.did.count(f"{FOLLOW} App") == 1
            assert "accepted" not in delivery.told(r)


def test_no_other_repo_goes_out_ahead_of_its_turn_over_a_red_build():
    """Deploy comes after App, and no phase since the red put anything in it."""
    with door(loop=BuildLoop, here=[[T1], [T1]],
              script=[fixer("issues", "in_slice")],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"])
        d.stops("delivery_red")
        assert not d.out(d.deploy)


def test_a_run_whose_red_phase_changes_nothing_does_not_end_as_delivered():
    def commits_nothing(loop):
        loop.fake_git.counts_landings = False
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            fixer("issues", "in_slice", target="app"),
            (*V["exec_done"], commits_nothing), V["review_signoff"]],
            commands={FOLLOW: [lists_red(), lists_red()]})
        assert quiet(lambda: t.run_to_exit(r)) == 4 and not r.script
        assert [b["reason"] for b in t.load_state(slice_dir)["bailouts"]] == [
            "delivery_red"]


def test_a_fix_in_another_repo_goes_out_before_the_build_is_looked_at_again():
    """Whatever the order says: the build cannot be green without it."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="../Deploy")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        assert d.deliver() is True
        [(pid, rec)] = d.r.state["red_phases"].items()
        assert rec["target"] == "../Deploy"
        d.merges(pid, d.deploy)
        d.r.did.clear()
        assert d.deliver() is False
        assert [step for step in d.r.did if not step.startswith("gate")] == [
            "push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App"]
        assert d.rows[-1]["commit"] == d.head(d.app)


def test_no_other_repos_commit_makes_a_red_build_settled():
    """Another session's, in a shared repo while the fixer works, and origin's,
    taken in as the run resumes."""
    def theirs(loop):
        t.local_commit(loop.repo_root.parent / "Deploy", "docs/theirs.md")

    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced", theirs)],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.stops("delivery_red")
    with door(loop=BuildLoop, here=[[]], commands={FOLLOW: [lists_red(T1)]}
              ) as d:
        def killed(*args):
            raise KeyboardInterrupt
        d.r._sweep_fixer_prompt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        t.pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        r = d.again([fixer("issues", "unplaced")])
        quiet(r._finish_sweep_fixer)
        d.stops("delivery_red")
        assert "sweep Deploy" in r.did and not d.out(d.deploy)


def test_a_build_is_followed_again_once_what_blocked_its_fixer_is_put_right():
    """Asked for its fixer's round in Delivery, and for one a stop left open."""
    with door(loop=BuildLoop, ahead=("App",), script=[fixer("blocked")],
              commands={FOLLOW: [lists_red()]}) as d:
        d.stops("blocked", question=False)
        r = d.again()
        assert d.deliver() is False and not r.spawned
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]
    with door(loop=BuildLoop, ahead=("App",),
              commands={FOLLOW: [lists_red()]}) as d:
        def killed(*args):
            raise KeyboardInterrupt
        d.r._sweep_fixer_prompt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        r = d.again([fixer("blocked")])
        with contextlib.suppress(Bailout):
            quiet(r._finish_sweep_fixer)
        r = d.again()
        quiet(r._finish_sweep_fixer)
        assert d.deliver() is False and not r.spawned
        assert r.did.count(f"{FOLLOW} App") == 1


def test_the_build_the_operator_asked_for_has_a_fixer_of_its_own():
    """Red on another test now, which the slice broke: the round on the first
    build's red says nothing of it."""
    with door(loop=BuildLoop, here=[[T1], [T2]], there=[[T1], []],
              ahead=("App",), script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        r = d.again([fixer("issues", "in_slice")], here=[[T2]],
                    commands={FOLLOW: [lists_red(T1), lists_red(T2)]})
        assert d.deliver() is True and not r.script
        [rec] = r.state["red_phases"].values()
        assert rec["sweep"] == ("Delivery r1's build 2 of App at "
                                f"{d.head(d.app)[:12]}")


def test_the_red_of_a_build_is_noted_as_a_builds():
    """What the entry's card asks for, and what the question says ran here."""
    for here, tests, says, card in (
            ([], (), "- App: none of it could be run here: it left no list",
             "find what turned App's build red"),
            ([[T1]], (T1,), "- App/app: red here too",
             "make App/app's tests pass every time")):
        with door(loop=BuildLoop, here=here, there=here, ahead=("App",),
                  script=[fixer("issues", "unplaced")],
                  commands={FOLLOW: [lists_red(*tests)]}) as d:
            assert says in d.stops("delivery_red").details
            entry, _ = t.the_one_entry(d.slice_dir)
            assert card in entry["proposal"]
            assert ("one that does holds up the slice" in entry["consequence"]
                    ) is (not tests)
            assert "went on past it" not in entry["consequence"]


def test_a_ruling_on_one_suite_accepts_no_build_that_named_no_test():
    """Nobody knows what that build is red on. One on the whole repo does."""
    for ruled, goes_on in (("../Deploy:chart", False), ("../Deploy", True)):
        with patched(t.run_loop,
                     load_project_dirs=t.kc_lists(Deploy=["chart"])), door(
                loop=BuildLoop, ahead=("Deploy",),
                script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red()]},
                plan=f"## Driver rulings\n\n- accept {ruled} test — "
                     "flaky") as d:
            if goes_on:
                assert d.deliver() is False
                assert [row["outcome"] for row in d.rows] == ["red_accepted"]
            else:
                d.stops("delivery_red")


def test_a_later_look_at_one_build_is_no_second_build():
    """The operator's phase was in another repo, so the same commit is looked at
    again behind it. Nothing had built it a second time, and the question said
    so and recommended a phase (review of the driver's next fixes)."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        d.stops("delivery_red")
        d.merges("2", d.deploy)
        r = d.again([fixer("issues", "unplaced")], here=[[]],
                    commands={FOLLOW: [0, lists_red(T1)]})
        [ask] = d.stops("delivery_red").asks
        assert "push App" not in r.did and f"{FOLLOW} App" in r.did
        assert "second build" not in ask["body"]
        assert ask["recommend"] == "Build it again"


def test_the_question_on_a_red_build_quotes_the_command_that_followed_it():
    """The build of a repo can have more than one job, and the command knows
    which one was red. The question said that nothing shows that the stage runs
    the slice (review of P1's last fixes)."""
    known = "the stage runs the slice: the red is in the image's second job"
    red = says(1, "waiting", known)
    for had, reason in ((False, "delivery_red"), (True, "red_question")):
        with door(loop=BuildLoop, ahead=("App",),
                  script=[] if had else [fixer("issues", "unplaced")],
                  commands={FOLLOW: [red]}) as d:
            if had:
                d.r.state["red_phases"] = {"8": {
                    "target": "app", "sweep": 1, "appended": True,
                    "rows": [{"repo": str(d.app), "component": None,
                              "verb": "test"}]}}
            [ask] = d.stops(reason).asks
            assert ("The end of what the command that followed the build "
                    f"printed:\n\n> waiting\n> {known}") in ask["body"]
            assert "nothing says" not in ask["body"]


# -- what a repo is owed, whoever pushed it ------------------------------------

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
    t.with_origin(root.parent, root)
    t.local_commit(root, "src/slice.py")
    d.r.state["bases"][str(root)] = "main"
    d.r._save_state()
    return root


def test_a_push_of_another_hand_behind_a_failed_rollout_is_followed():
    """The operator's, over the session's `blocked`, or another session's while
    it works: the run ended with that build followed by nobody (review of W4's
    fixes)."""
    blocked = ("test-agent", {"outcome": "blocked", "summary": "it is down"})
    clean = V["test_clean"]
    for config in (None, conf(test=False)):
        with door(config) as d:
            assert d.runs([blocked], commands={FOLLOW: [2]}) == 3
            d.r.state = t.load_state(d.slice_dir)
            by_hand(d.deploy)
            assert d.runs([clean], at=d.r.state["run_phase"]) == 0
            # its own build first, then what it may have cured, then the session
            assert steps(d) == [f"{FOLLOW} Deploy", f"{FOLLOW} App",
                                "test-agent"]
            assert "it was not the driver that pushed it" in \
                prompts(d.r, "test-agent")[-1]
        with door(config) as d:
            pushes_it = (*clean, lambda loop, d=d: by_hand(d.deploy))
            assert d.runs([pushes_it, clean], commands={FOLLOW: [2]}) == 0
            assert steps(d)[-4:] == ["test-agent", f"{FOLLOW} Deploy",
                                     f"{FOLLOW} App", "test-agent"]


def test_a_red_build_is_followed_again_behind_its_fixs_failed_rollout():
    """App's build waits for a fix in Deploy, whose rollout fails: the run
    ended clean over App's red build."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="../Deploy")],
              commands={FOLLOW: [lists_red(T1), 2]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        # the session can leave what needs App to the round after it
        assert f"- {d.app}: NOT DELIVERED YET" in delivery.told(d.r)
        assert delivery.waits(d.r)
        delivery.tested(d.r)
        assert delivery.owes(d.r)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", f"{FOLLOW} Deploy"]
        assert d.r._all_out()


def test_a_push_of_another_hand_carries_no_finding_of_the_drivers():
    """The session rebased what the driver had pushed: the wrapper's exit was
    told of a commit it never ran on, or no line said that it had not run."""
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False
        delivery.tested(d.r)
        t.local_commit(d.app, "src/theirs.py")
        delivery.note(d.r)
        by_hand(d.app)
        assert d.deliver() is False
        app, before = told_of(d, d.app)
        assert "exit 1" not in app
        assert f"the push command `{WRAP}` was not run on it" in app
        assert d.start[d.app][:12] not in before


def test_a_project_that_does_not_push_says_so_to_its_session():
    """It was told that pushing is its own, production included."""
    with door(conf(push=False)) as d:
        assert d.deliver() is False
        said = t.flat(d.r._test_prompt(1, d.slice_dir / "r1.json"))
        assert "This project does not push (`push.enabled`)" in said
        assert "Pushing is this phase's" not in said
        assert "after a rebase still applies" not in said


def test_a_red_on_what_origin_brought_is_routed_whatever_else_moved():
    """The run made for origin's commits was made again in place of it, green,
    where the full run never had the other repo, and where another session
    committed in a shared one meanwhile."""
    for shared in (False, True):
        with door() as d:
            if shared:
                d.r._is_shared = lambda root, d=d: Path(root) == d.deploy
            else:
                sweep = d.r.state["gate_sweep"]
                del sweep["commits"][str(d.deploy)], sweep["results"][1]
            t.pushed(d.app_far, "src/theirs.py", "x\n")
            d.r.sweep_reds.add((t.PROJECT, "test"))
            real = d.r._run_sweep_cmd

            def once(root, component, verb, *a, d=d, real=real,
                     shared=shared, **kw):
                row = real(root, component, verb, *a, **kw)
                if verb == "test" and d.r.sweep_reds:
                    d.r.sweep_reds.clear()
                    if shared:
                        t.local_commit(d.deploy, "docs/theirs.md")
                return row
            d.r._run_sweep_cmd = once
            assert d.deliver() is True
            d.r.script, runs = [fixer("issues", "before_slice")], \
                d.r.state["sweep_runs"]
            assert quiet(d.r._full_test_run) is False
            assert not d.r.script and d.r.state["sweep_runs"] == runs
            assert len(d.r.state["noted_reds"]) == 1


def test_an_answer_that_a_commit_overtook_is_said_to_be_dropped():
    with door(script=[fixer("issues", "in_slice")],
              delivery_gates=[False]) as d:
        d.stops("red_question")
        t.local_commit(d.deploy, "docs/note.md")
        d.again()
        assert d.deliver() is False and d.out(d.app)
        assert "no phase is appended for the answer" in t.flat(
            (d.slice_dir / "log.txt").read_text())


def test_a_session_with_no_procedure_has_the_gates_logs():
    """It rules from the suites, and the full test run's are of an older
    tree."""
    with door(conf(test=False)) as d:
        assert d.deliver() is False
        d.r._record(None, "delivery-gate", 7, "green", "", None, 0)
        d.r._record(None, "delivery-gate", 8, "green", "", None, 0,
                    extra={"repo": str(d.deploy)})
        said = delivery.told(d.r)
        for root, n in ((d.app, 7), (d.deploy, 8)):
            assert (f"  - {root}: green, its output in "
                    f"{d.slice_dir}/delivery_gate_r{n}.log") in said


def test_the_build_again_of_a_shared_repo_goes_out_as_the_slices():
    """The driver's own empty commit is on nobody's report: it was taken for
    another session's, the red commit was followed once more, and the run
    stopped on git at every resume."""
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=(),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        def shared(root):
            return Path(root) == d.app
        d.r._is_shared = shared
        d.merges("2", d.app)
        d.stops("delivery_red")
        red = d.head(d.app)
        d.again(commands={FOLLOW: [lists_red(T1)]})
        d.r._is_shared = shared
        assert d.deliver() is False and d.out(d.app)
        assert d.head(d.app, "main~1") == red
        assert steps(d) == [f"{FOLLOW} App", "push App", f"{FOLLOW} App"]


def test_a_push_made_before_a_round_came_to_it_is_followed():
    """Over the stop on a check, and of a repo the plan holds: nobody followed
    the build, and the session was told that nothing was left to push."""
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [1]
        d.stops("delivery_hold")
        by_hand(d.app)
        d.again()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"], "and no full test run"
        assert "it was not the driver that pushed it" in delivery.told(d.r)
    hold = "## Push holds\n\n- ../Deploy — its cluster is down"
    for lifted in (False, True):
        with door(plan=hold) as d:
            assert d.deliver() is False and not d.out(d.deploy)
            delivery.tested(d.r)
            by_hand(d.deploy)
            if lifted:
                plan = d.slice_dir / "plan.md"
                plan.write_text(plan.read_text().replace(hold, ""))
            assert delivery.owes(d.r)
            d.r.did.clear()
            assert d.deliver() is False
            assert steps(d) == [f"{FOLLOW} Deploy"]


def test_a_repo_is_owed_a_follow_from_when_a_step_lands_a_commit_there():
    """In a shared repo another session's push can carry it out before Delivery
    looks."""
    seen = []

    def looks(loop):
        seen.append(dict((loop.state.get("delivery") or {}).get(
            "unsettled") or {}))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], (*V["review_signoff"], looks), V["test_clean"]])
        assert quiet(lambda: t.run_to_exit(r)) == 0
        assert list(seen[0]) == [str(repo)]


def test_what_a_shared_repo_holds_of_others_is_none_of_the_slices():
    """Another session's commit there is neither pushed nor followed, and a
    commit of the slice's under it is followed where it stands on origin."""
    with door() as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.merges("2", d.deploy, "chart/slice.yaml")
        assert d.deliver() is False and d.out(d.deploy)
        delivery.tested(d.r)
        t.local_commit(d.deploy, "docs/theirs.md")
        assert not delivery.owes(d.r)
        d.merges("3", d.app)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App"]
        # and one that another session pushes, theirs unpushed on top
        d.merges("4", d.deploy, "chart/more.yaml")
        delivery.note(d.r)
        mine = d.head(d.deploy)
        by_hand(d.deploy)
        t.local_commit(d.deploy, "docs/theirs-too.md")
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} Deploy"]
        assert d.rows[-1]["commit"] == mine


def test_only_an_answer_to_a_failed_rollout_goes_out_before_a_session_looks():
    """A note committed in one repo sent every other one out."""
    for again, through in ((2, False), (0, True)):
        with door() as d:
            site = third(d)
            d.r.commands[FOLLOW] = [2]
            assert d.deliver() is False and not d.out(d.deploy)
            t.local_commit(site, "docs/note.md")
            d.r.did.clear()
            d.r.commands[FOLLOW] = [again]
            assert d.deliver() is False
            # then the rollout itself, and the others only once it came through
            assert steps(d)[:2] == ["push Site", f"{FOLLOW} App"]
            assert d.out(d.deploy) is through
            assert d.rounds[-1]["outcome"] == (
                "delivered" if through else "rollout_failed")
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        d.merges("2")           # which committed nothing
        d.r.did.clear()
        assert d.deliver() is False and d.r.did == []


def test_what_is_held_back_over_a_stop_in_the_answers_round_stays_so():
    """The resume does not take the round for an ordinary one."""
    with door() as d:
        site = third(d)
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        t.local_commit(site, "docs/note.md")
        with patched(delivery, _again=lambda *a: 1 / 0):
            try:
                d.deliver()
            except ZeroDivisionError:
                pass
        assert d.out(site) and d.rounds[-1]["outcome"] is None
        d.again(commands={FOLLOW: [2]})
        assert d.deliver() is False and not d.out(d.deploy)
        assert steps(d) == [f"{FOLLOW} App"]


def test_a_commit_a_phase_made_outside_its_target_is_the_slices_to_push():
    """P2 worked on App and made a commit in Deploy, which sessions share."""
    with door(ahead=()) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        made = t.local_commit(d.deploy, "chart.yaml")
        assert not delivery._slices(d.r, d.deploy, "main")
        d.r.state["phases"]["2"] = {
            "status": "merged", "target": t.PROJECT, "outside_commits": [
                {"repo": str(d.deploy), "sha": made}, "no commit"]}
        assert slice_commits.own(d.r, d.deploy) == {made}
        assert delivery._slices(d.r, d.deploy, "main")


def test_what_a_failed_rollout_holds_back_in_a_shared_repo_is_the_slices_alone():
    """Another session's commit there answers nothing: it would send the rest
    out before anybody has looked. A phase's does. And once a session has
    looked, the slice's go out: the run would end clean over them."""
    for phase in (False, True):
        with door() as d:
            d.r._is_shared = lambda root, d=d: Path(root) == d.deploy
            d.merges("2", d.deploy, "chart/slice.yaml")
            d.r.commands[FOLLOW] = [2]
            assert d.deliver() is False
            t.local_commit(d.deploy, "docs/theirs.md")
            if phase:
                d.merges("3", d.deploy, "chart/fix.yaml")
            assert d.deliver() is False and d.out(d.deploy) is phase
            if not phase:
                delivery.tested(d.r)
                assert delivery.owes(d.r)
                assert d.deliver() is False and d.out(d.deploy)


def test_a_repo_held_since_its_push_is_followed_under_the_lease():
    """Its rollout is still to come, and after a stop another slice could have
    the stage by then."""
    def killed(*_):
        raise KeyboardInterrupt
    with door(ahead=("App",), commands={FOLLOW: [killed]}) as d:
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Push holds\n\n- app — not now\n\n"
                           "## Phases\n"))
        r = d.again()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and r.leased == [True]


# -- a rollout that failed, at the run's end -----------------------------------

def test_a_rollout_that_stays_broken_is_the_operators_at_the_runs_end():
    """The run ended clean with nothing in the document the operator reads, nor
    of what the session had found (review of W5)."""
    for config in (None, conf(test=False)):
        with door(config, ahead=("App",)) as d:
            def finds(loop):
                [entry] = entries(d, "the rollout of App")
                close_out.amend_entry(
                    loop.slice_dir, entry["id"], amended_by="test-agent",
                    note="looked", body="The registry refuses the pull.")
            assert d.runs([(*V["test_clean"], finds)],
                          commands={FOLLOW: [2]}) == 0
            page = (d.slice_dir / "close-out.md").read_text()
            assert "## See to the rollout of App at" in page
            assert "The registry refuses the pull." in page
            assert "```action id=" in page and "Not reached" not in page
            said = t.flat(prompts(d.r, "test-agent")[0])
            assert "come through, as told below" in said
            assert "It is a finding. What the slice caused" in said
            assert "no `note` on that reaches them" in said


def test_a_rollout_a_later_push_cured_is_not_put_to_the_operator():
    """The driver looks at it again once everything is out, and tells the next
    session what came of it."""
    for again, exits in ((0, "through"), (2, "broken")):
        with door() as d:
            clean = V["test_clean"]
            assert d.runs([clean, clean],
                          commands={FOLLOW: [2, 0, again]}) == 0
            assert steps(d) == [
                "push App", f"{FOLLOW} App", "test-agent", "push Deploy",
                f"{FOLLOW} Deploy", f"{FOLLOW} App", "test-agent"]
            [entry] = entries(d, "the rollout of App")
            _, last = map(t.flat, prompts(d.r, "test-agent"))
            if exits == "through":
                assert "the rollout came through" in entry["strike"]["reason"]
                assert not (d.slice_dir / "close-out.md").exists()
                assert "First: the rollout" not in last
                assert "its rollout, which had failed, come through" in last
            else:
                assert not entry["strike"]
                assert "still not come through" in " ".join(
                    entry["notes"][-1]["text"])
                assert "looked at it again once everything else was" in last


def test_each_broken_rollout_is_looked_at_again_whatever_the_first_shows():
    """The first one still broken ended the round, and the other was put to the
    operator though it had come through."""
    with door() as d:
        third(d)
        for ends in ([2], [2], [2, 0]):
            d.r.commands[FOLLOW] = ends
            assert d.deliver() is False
            assert d.rounds[-1]["outcome"] == "rollout_failed"
            delivery.tested(d.r)
        assert steps(d)[-3:] == ["push Site", f"{FOLLOW} App",
                                 f"{FOLLOW} Deploy"]
        app, deploy = entries(d, "the rollout of")
        assert "of App" in app["headline"] and not app["strike"]
        assert "came through" in deploy["strike"]["reason"]
        assert d.r._all_out()


def test_a_repos_later_push_takes_its_earlier_rollouts_entry_off():
    """The fix of a phase: what the operator is told of is the last push."""
    with door(ahead=("App",)) as d:
        for n, code in enumerate((2, 2, 0)):
            if n:
                d.merges(str(n + 1), d.app, f"src/fix{n}.py")
            d.r.commands[FOLLOW] = [code]
            assert d.deliver() is False
            delivery.tested(d.r)
            live = [e for e in entries(d, "the rollout of App")
                    if not e["strike"]]
            assert [d.head(d.app)[:12] in e["headline"] for e in live] == (
                [True] if code else [])


def test_a_push_an_ended_test_round_had_is_no_news_to_the_next():
    """The last push of a repo that a second round pushes nothing in: its
    wrapper's finding was the first session's to rule on."""
    with door(conf(app=("push", "follow"))) as d:
        d.r.commands[WRAP] = [pushes(1)]
        assert d.deliver() is False
        assert "exit 1" in told_of(d, d.app)[0]
        delivery.tested(d.r)
        d.merges("2", d.deploy, "chart/fix.yaml")
        assert d.deliver() is False
        [app] = told_of(d, d.app)
        assert "(an earlier test round ruled on it) is on origin" in app
        assert "with nothing red" in app and "exit 1" not in app
        assert "earlier test round" not in told_of(d, d.deploy)[0]
    # nor is it where that push was looked at again since: its end alone is
    with door(conf(app=("push", "follow"))) as d:
        d.r.commands[WRAP] = [pushes(1)]
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        delivery.tested(d.r)
        assert d.deliver() is False
        [app] = told_of(d, d.app)
        assert "had failed, come through since" in app and "exit 1" not in app
        assert "App_follow.log" in app


def test_with_no_test_phase_a_broken_rollout_is_looked_at_under_the_lease():
    """Its session is sent to the stage, which another slice could hold by the
    time of a resume."""
    with door(conf(test=False), ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        d.again()
        held = []
        d.r._test_phase = lambda: held.append(d.r.devlock.held)
        quiet(d.r._acceptance)
        assert held == [True]


def test_an_owed_verdict_to_a_push_that_is_out_is_ruled_by_the_next_round():
    """One with an `owed_after` too, whose own `owed` it is not."""
    waits = {"verdict": "owed", "owed_after": "the release",
             "rationale": "It needs Deploy's push."}
    release = {**waits, "rationale": "Shown but for the release."}
    for second, code in ((waits, 3), (release, 0)):
        with door() as d, patched(DoorLoop, _nudge=lambda *a, **kw: None):
            def rules(verdict):
                return (*V["test_clean"], lambda loop: t.write_criteria(
                    loop.slice_dir, t.PASSED, verdict))
            assert d.runs([rules(waits), rules(second)],
                          commands={FOLLOW: [2]}) == code
            if code:
                bail = json.loads((d.slice_dir / "bailout.json").read_text())
                assert "V02: `owed` still to a push that is out" in \
                    bail["details"]
    # and one that the nudge over a `fail` had corrected to it
    fails = {"verdict": "fail", "owed_after": "the release",
             "rationale": "Not there.", "evidence": ["a look"]}

    def corrects(loop, *args, **kw):
        t.write_criteria(loop.slice_dir, t.PASSED, waits)
    with door() as d, patched(DoorLoop, _nudge=corrects):
        script = [(*V["test_clean"], lambda loop, verdict=verdict:
                   t.write_criteria(loop.slice_dir, t.PASSED, verdict))
                  for verdict in (fails, waits)]
        assert d.runs(script, commands={FOLLOW: [2]}) == 3


def test_a_held_repo_is_reported_behind_a_failed_rollout_too():
    """With nothing else left to push, no later round says so."""
    with door(plan="## Push holds\n\n- ../Deploy — the operator's") as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        assert entries(d, "Push Deploy by hand when its hold lifts")


def rules_v02(**verdict):
    """A clean acceptance round that rules V02 so."""
    return (*V["test_clean"], lambda loop: t.write_criteria(
        loop.slice_dir, t.PASSED, verdict))


WAITS = {"verdict": "owed", "rationale": "It needs Deploy's push."}


def test_no_criterion_waits_for_a_push_where_nothing_is_left_to_push():
    """The rollout failed, and no round comes after this one: the run would
    end clean over a criterion that nobody ruled."""
    with door(ahead=("App",)) as d, patched(DoorLoop,
                                            _nudge=lambda *a, **kw: None):
        assert d.runs([rules_v02(**WAITS)], commands={FOLLOW: [2]}) == 3
        bail = json.loads((d.slice_dir / "bailout.json").read_text())
        assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_a_nudge_can_have_a_criterion_wait_for_the_push_to_come():
    """Ruled by nobody at first, or `fail` for what the push would bring."""
    def corrects(loop, *args, **kw):
        t.write_criteria(loop.slice_dir, t.PASSED, WAITS)
    for first in ({}, {"verdict": "fail", "rationale": "It is not there.",
                       "evidence": ["the stage"]}):
        with door() as d, patched(DoorLoop, _nudge=corrects):
            assert d.runs([rules_v02(**first), rules_v02(**t.PASSED)],
                          commands={FOLLOW: [2]}) == 0
            assert d.out(d.deploy) and not d.r.script


def test_what_the_session_of_an_acceptance_acts_on_is_in_its_dispatch():
    """Behind a failed rollout, in a project with `test_phase` off, and in one
    that does not push."""
    behind = (
        "what the stage runs now, and why, before you check anything on it",
        "the driver looks at that rollout again behind it",
        "clears the bar below and becomes a phase",
        "answer `action` where a step of a person's mends it, and else `blocked`",
        "`amend` it to what you found", "`strike` it with what shows that",
        "so is each wait for a build or a rollout",
        # of the repo to be pushed, and of the one to be followed
        "the push it waits for; that round rules it",
        "a criterion that needs it is `owed` to that",
        # of a precondition
        "Read whether each still holds",
        "where one does not, and a criterion needs it, answer `action`",
        # of the residue
        "a commit behind the delivery costs more than it mends",
        "out of the report too, but for words that would mislead whoever",
        # of what each command left
        "App_before-1.log, and its files in {folder}/App_before-1",
        "App_push.log and its files in {folder}/App_push: what it found is "
        "yours to rule on",
        "App_follow.log, its files in {folder}/App_follow")
    for config, told in (
            (conf(app=("before", "push", "follow")), behind),
            (conf(test=False), (
                "Evidence is a path with the line quoted, or a command and "
                "what it printed",
                "Run what a criterion needs run in this environment",
                "and no more: push, deploy and promote nothing")),
            (conf(push=False), (
                "no push is yours", "stays local, and no stage carries it"))):
        with door(config) as d:
            third(d)
            d.r.commands.update({WRAP: [pushes()], FOLLOW: [2]})
            met = close_out.append_entry(
                d.slice_dir, "action", "Put a player there", "At its last "
                "track.", due="test")
            close_out.strike_entry(d.slice_dir, met, "done", by="run-slice")
            assert d.deliver() is False
            by_hand(d.deploy)
            said = t.flat(d.r._test_prompt(2, d.slice_dir / "r2.json"))
            for words in told:
                assert words.format(folder=d.slice_dir / "delivery" / "r1") \
                    in said, words


# -- a red build that a stop or another repo comes into ------------------------

def test_a_red_build_left_open_is_followed_again_once_a_phase_ran():
    """Every answer to its question bought a phase and the same question, with
    the build green by then: a stop fell as the phase went into the plan, or
    the operator added one of their own over the question."""
    def killed(*args):
        raise KeyboardInterrupt
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="app")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        with patched(t.RunLoop, _append_phases=killed), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        d.again()
        quiet(d.r._finish_sweep_fixer)
        d.merges(*d.r.state["red_phases"])      # which changes nothing
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and d.r._all_out()
    with door(loop=BuildLoop, here=[[T1], [T1]], ahead=("App",),
              script=[fixer("issues", "in_slice", target="app")],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.app)
        d.stops("red_question")
        d.again()
        d.merges("9")
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and d.r._all_out()


def red_suites(d):
    """The component each red phase on record is for, in their order."""
    return [row["component"] for rec in d.r.state["red_phases"].values()
            for row in rec["rows"]]


def test_a_second_suites_phase_outlives_a_stop_in_its_fixer():
    """The first one's was on record, and closed the round on the resume."""
    two = patched(t.run_loop,
                  load_project_dirs=t.kc_lists(App=["app", "web"]))

    def halts(loop):
        raise Halted("the usage limit")
    with two, door(loop=BuildLoop, here=[[T1], [T2]], ahead=("App",), script=[
            fixer("issues", "in_slice", target="app"),
            fixer("issues", "in_slice", target="web", effect=halts)],
            commands={FOLLOW: [lists_red(T1, T2)]}) as d:
        with contextlib.suppress(Halted):
            d.deliver()
        d.again()       # whose verdict was written by then
        quiet(d.r._finish_sweep_fixer)
        assert red_suites(d) == ["app", "web"]


def test_a_suite_that_shows_red_in_a_second_build_has_its_own_road():
    """The question credited it with the first one's phase, and no fixer had
    looked at it."""
    two = patched(t.run_loop,
                  load_project_dirs=t.kc_lists(App=["app", "web"]))
    with two, door(loop=BuildLoop, here=[[T1], [], [T1], [T2]], ahead=("App",),
                   script=[fixer("issues", "in_slice", target="app"),
                           fixer("issues", "in_slice", target="web")],
                   commands={FOLLOW: [lists_red(T1), lists_red(T1, T2)]}) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"])
        assert d.deliver() is True and not d.r.script
        assert red_suites(d) == ["app", "web"]


def test_a_repo_held_over_its_red_build_is_asked_about_again():
    """The hold is no answer to it: the round ended as delivered."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              script=[fixer("issues", "unplaced")],
              commands={FOLLOW: [lists_red(T1), lists_red(T1)]}) as d:
        d.stops("delivery_red")
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Push holds\n\n- app — not now\n\n## Phases\n"))
        d.again(script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red(T1)]})
        [ask] = d.stops("delivery_red").asks
        assert "lift the hold to have one" in ask["body"]
        assert d.head(d.app) == d.head(d.app, "origin/main"), "no commit made"


ORDERED = "## Push order\n\n- app — its image first\n- ../Deploy"


def test_a_fix_in_another_repo_goes_first_with_a_commit_behind_the_red_build():
    """The docs of its phase are enough of one: the red repo went out again
    without the fix. And a fix somebody commits there by hand is one too."""
    for asked in (False, True):
        with door(loop=BuildLoop, here=[[] if asked else [T1]],
                  ahead=("App",), plan=ORDERED,
                  script=[fixer("issues", "unplaced" if asked else "in_slice",
                                target="../Deploy")],
                  commands={FOLLOW: [lists_red(T1)]}) as d:
            if asked:
                d.stops("delivery_red")
                t.local_commit(d.deploy, "chart/fix.yaml")
            else:
                assert d.deliver() is True
                d.merges(*d.r.state["red_phases"], d.deploy)
            t.local_commit(d.app, "docs/fix.md")
            d.again()
            assert d.deliver() is False
            assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy", "push App",
                                f"{FOLLOW} App"]


def test_a_fix_that_takes_more_out_ahead_of_the_plans_order_is_asked_about():
    """Deploy's chart waits for App's image, and holds the fix of App's build:
    all of it went out, with no word of the order."""
    def red(**kw):
        return door(loop=BuildLoop, here=[[T1], [T1]], script=[
            fixer("issues", "in_slice", target="../Deploy")],
            commands={FOLLOW: [lists_red(T1)]}, **kw)

    def fixed(d):
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)

    with red(plan=ORDERED) as d:
        fixed(d)
        [ask] = d.stops("delivery_red").asks
        assert ask["recommend"] == "Push Deploy first"
        fix, along = ask["body"].split("would take along:")
        assert "local: src/slice.py" in along and "src/fix.py" not in along
        assert "local: src/fix.py" in fix and "committed in Deploy" in fix
        assert d.head(d.deploy)[:12] in ask["options"][1]["line"]
        assert not d.out(d.deploy)
        # a plain resume is that answer, and the red build asks nothing more
        d.again(commands={FOLLOW: [0, lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [
            "push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App", "push App",
            f"{FOLLOW} App"]
    with red(plan=ORDERED) as d:
        fixed(d)
        d.stops("delivery_red")
        # or the operator puts the fix there alone, and the rest keeps its turn
        fix = d.head(d.deploy)
        sh(d.deploy_far, "fetch", "-q", str(d.deploy), "main")
        sh(d.deploy_far, "cherry-pick", fix)
        sh(d.deploy_far, "push", "-q", "origin", "main")
        d.again(commands={FOLLOW: [0, lists_red(T1)]})
        assert d.deliver() is False
        assert [s for s in steps(d) if not s.startswith("sweep")] == [
            f"{FOLLOW} Deploy", f"{FOLLOW} App", "push App", f"{FOLLOW} App",
            "push Deploy", f"{FOLLOW} Deploy"]
    with red() as d:            # no order to go by, so nothing to ask
        fixed(d)
        assert d.deliver() is False
        assert steps(d)[-3:] == ["push Deploy", f"{FOLLOW} Deploy",
                                 f"{FOLLOW} App"]


# -- origin's commits that came in by another way ------------------------------

# -- how a push ended says that of its own commit alone ------------------------

def broken_by(*commits):
    """The `follow` commands of a stage that `commits` broke: each says 2 of
    one of those whenever it is asked, and 0 of any other, a page of docs'
    among them."""
    return {FOLLOW: [lambda loop, env, log: 2 if env["DEV_PUSH_COMMIT"]
                     in commits else 0] * 12}


def live(d, words="the rollout of"):
    return [e for e in entries(d, words) if not e["strike"]]


def test_a_push_of_docs_is_no_cure_of_a_broken_rollout():
    """Its build has nothing to do, so its good end says nothing of the stage:
    the operator's entry was struck, and the broken push was never looked at
    again."""
    for config in (None, conf(test=False)):
        with door(config) as d:
            first = d.head(d.app)
            clean = V["test_clean"]
            page = (*clean, lambda loop, d=d: t.local_commit(
                d.app, "docs/page.md"))
            assert d.runs([page, clean], commands=broken_by(first)) == 0
            assert steps(d) == [
                "push App", f"{FOLLOW} App", "test-agent", "push App",
                f"{FOLLOW} App", "push Deploy", f"{FOLLOW} Deploy",
                f"{FOLLOW} App", "test-agent"]
            [entry] = live(d)
            assert first[:12] in entry["headline"]
            assert not any(note.get("history") for note in entry["notes"]), (
                "nor was it struck and put back")
            assert "## See to the rollout of App at" in (
                d.slice_dir / "close-out.md").read_text()
            last = t.flat(prompts(d.r, "test-agent")[-1])
            assert "First: the rollout of App did not come through" in last
            # the last push first, though the other was looked at behind it
            assert last.index(d.head(d.app)[:12]) < last.index(first[:12])


def test_a_push_of_docs_lets_no_other_repo_go_before_a_session_looked():
    with door() as d:
        first = d.head(d.app)
        d.r.commands = broken_by(first)
        assert d.deliver() is False
        t.local_commit(d.app, "docs/by-hand.md")
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App", f"{FOLLOW} App"]
        assert not d.out(d.deploy)
        assert d.rounds[-1]["outcome"] == "rollout_failed"


def test_the_docs_own_commit_is_no_answer_to_a_failed_rollout():
    """Deploy's rollout fails with App and Site to go. A phase in Site is an
    answer, and the page written behind it in App is none."""
    with door() as d:
        site = third(d)
        d.r.commands = broken_by(d.head(d.app))
        assert d.deliver() is False
        d.merges("2", site)
        d.r.state["doc_phase"] = {"stage": "done", "commits": [
            {"repo": str(d.deploy),
             "sha": t.local_commit(d.deploy, "docs/page.md")}]}
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push Site", f"{FOLLOW} App"]
        assert d.rounds[-1]["only"] == [str(site)] and not d.out(d.deploy)


def test_a_cure_pushed_by_hand_in_the_failed_repo_is_an_answer():
    """Committed and pushed over the session's `blocked`, before the driver saw
    it stand there: nothing followed it, and the run ended on the old push."""
    blocked = ("test-agent", {"outcome": "blocked", "summary": "it is down"})
    for config in (None, conf(test=False)):
        with door(config) as d:
            first = d.head(d.app)
            assert d.runs([blocked], commands=broken_by(first)) == 3
            d.r.state = t.load_state(d.slice_dir)
            cure = t.local_commit(d.app, "src/cure.py")
            by_hand(d.app)
            assert d.runs([V["test_clean"]], at=d.r.state["run_phase"]) == 0
            assert steps(d) == [
                f"{FOLLOW} App", f"{FOLLOW} App", "push Deploy",
                f"{FOLLOW} Deploy", "test-agent"], "and no full test run"
            assert not live(d)
            last = prompts(d.r, "test-agent")[-1]
            line = next(ln for ln in last.splitlines()
                        if f"{d.app}: `{cure[:12]}`" in ln)
            assert "it was not the driver that pushed it" in line
            assert "its rollout, which had failed, come through" in last


def test_a_build_that_was_red_already_is_no_answer_to_a_failed_rollout():
    """It waits for its fix, whose own rollout failed: a session comes first."""
    with red_app(ahead=("App",)) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.again(commands={FOLLOW: [2]})
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        d.r.did.clear()
        assert d.deliver() is False and d.r.did == []


def test_a_cure_pushed_by_hand_under_a_page_is_an_answer_too():
    """What stands unpushed in that repo is the docs' own commit, and is none."""
    with door() as d:
        first = d.head(d.app)
        d.r.commands = broken_by(first)
        assert d.deliver() is False
        t.local_commit(d.app, "src/cure.py")
        by_hand(d.app)
        d.r.state["doc_phase"] = {"stage": "done", "commits": [
            {"repo": str(d.app), "sha": t.local_commit(d.app, "docs/p.md")}]}
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d)[-1] == f"{FOLLOW} App" and "push App" in steps(d)
        assert not d.out(d.deploy)


def test_a_struck_entry_of_a_rollout_is_put_back_where_it_fails_again():
    """The phase that was to cure it strikes it, as its writer is told to. Where
    the strike is the operator's own answer it stands, and the second failure
    has an entry of its own."""
    for by_operator in (False, True):
        with door() as d:
            d.r.commands = broken_by(d.head(d.app))
            assert d.deliver() is False
            delivery.tested(d.r)
            [entry] = live(d)
            close_out.strike_entry(d.slice_dir, entry["id"], "P2 mends it",
                                   by="code-writer")
            if by_operator:
                with patched(delivery, unstrike_entry=refuses):
                    assert d.deliver() is False
            else:
                assert d.deliver() is False
            [now] = live(d)
            assert (now["id"] == entry["id"]) is not by_operator
            assert (now["headline"] == entry["headline"]) is not by_operator
            assert d.rows[-1]["event"] == now["id"]


def refuses(*args, **kw):
    raise close_out.ReportError("struck on the operator's ruling, which stands")


def test_the_entry_of_a_rollout_is_known_whatever_its_headline_says():
    with door() as d:
        d.r.commands = broken_by(d.head(d.app))
        assert d.deliver() is False
        delivery.tested(d.r)
        [entry] = live(d)
        close_out.amend_entry(d.slice_dir, entry["id"], amended_by="test-agent",
                              note="looked", headline="The registry is full")
        assert d.deliver() is False
        assert [e["id"] for e in entries(d)] == [entry["id"]]


def test_a_stop_between_a_cure_and_its_strike_leaves_no_entry_open():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        delivery.tested(d.r)
        t.local_commit(d.deploy, "chart/fix.yaml")

        def killed(*args, **kw):
            raise KeyboardInterrupt

        with patched(delivery, strike_entry=killed), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert live(d)
        d.again()
        assert d.deliver() is False
        assert not live(d) and d.rounds[-1]["outcome"] == "delivered"


def test_what_a_later_push_overtook_is_followed_behind_it():
    """The driver's own push, halted in its follow, and one by hand over the
    stop on a check, each with a page of docs on top by the resume."""
    for hand in (False, True):
        config = conf(app=("before", "follow")) if hand else None
        with door(config, ahead=("App",)) as d:
            first = d.head(d.app)
            if hand:
                d.r.commands[SCAN] = [1]
                d.stops("delivery_hold")
                by_hand(d.app)
            else:
                def halts(*_, **kw):
                    raise Halted("the test stops it")
                d.r.commands[FOLLOW] = [halts]
                with contextlib.suppress(Halted):
                    d.deliver()
            t.local_commit(d.app, "docs/page.md")
            d.again(commands=broken_by(first))
            assert d.deliver() is False
            assert steps(d)[-3:] == ["push App", f"{FOLLOW} App",
                                     f"{FOLLOW} App"]
            [entry] = live(d)
            assert first[:12] in entry["headline"]


def test_what_a_push_by_hand_overtook_is_followed_behind_it():
    with door(ahead=("App",)) as d:
        first = d.head(d.app)

        def halts(*_, **kw):
            raise Halted("the test stops it")
        d.r.commands[FOLLOW] = [halts]
        with contextlib.suppress(Halted):
            d.deliver()
        t.local_commit(d.app, "docs/page.md")
        by_hand(d.app)
        d.again(commands=broken_by(first))
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", f"{FOLLOW} App"]
        assert first[:12] in live(d)[0]["headline"]


def test_a_red_build_of_a_push_by_hand_is_no_less_owed():
    with door(conf(app=("before", "follow")), loop=BuildLoop,
              ahead=("App",)) as d:
        d.r.commands[SCAN] = [1]
        d.stops("delivery_hold")
        by_hand(d.app)
        d.again([fixer("issues", "unplaced")], here=[[]],
                commands={FOLLOW: [lists_red(T1)]})
        d.stops("delivery_red")
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", f"{SCAN} App", "push App",
                            f"{FOLLOW} App"]
    # nor of one that went out before the driver saw its commit standing there
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]},
              script=[fixer("issues", "unplaced")]) as d:
        by_hand(d.app)
        d.stops("delivery_red")
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App", "push App", f"{FOLLOW} App"]


def test_no_run_ends_before_an_overtaken_push_was_looked_at():
    """The last repo's rollout failed, so the round was over before that look,
    and with nothing left to push so was the run."""
    with door() as d:
        first = d.head(d.app)
        by_hand(d.app)
        t.local_commit(d.app, "docs/page.md")
        clean = V["test_clean"]
        assert d.runs([clean, clean],
                      commands=broken_by(d.head(d.deploy))) == 0
        followed = [env["DEV_PUSH_COMMIT"]
                    for cmd, _, env in d.r.command_calls if cmd == FOLLOW]
        assert first in followed
        told = t.flat(prompts(d.r, "test-agent")[0])
        assert f"NOT DELIVERED YET, though `{first[:12]}`" in told


def test_the_second_look_at_a_rollout_has_the_lease_and_outlives_a_kill():
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        delivery.tested(d.r)
        d.r.devlock.release(lambda *_: None)

        def killed(*args):
            raise KeyboardInterrupt
        d.r.commands[FOLLOW] = [0, killed]
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert d.r.leased[-1] is True
        d.again(commands={FOLLOW: [0]})
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and not live(d)


# -- a push that the driver did not make ---------------------------------------

def test_a_push_by_hand_is_told_though_the_driver_pushed_on_top_of_it():
    """The dispatch had the driver's commit of docs alone, and not that a push
    before it rolled the stage."""
    with door(conf(app=("push", "follow")), ahead=("App",)) as d:
        d.r.commands[WRAP] = [1, 1, 1]
        d.stops("blocked", question=False)
        first = d.head(d.app)
        by_hand(d.app)
        t.local_commit(d.app, "docs/page.md")
        d.again(commands={WRAP: [pushes()]})
        assert d.deliver() is False
        last, before = told_of(d, d.app)
        assert d.head(d.app)[:12] in last and "not the driver" not in last
        assert first[:12] in before and "it was not the driver that" in before
        assert "What the stage runs came with all of a repo's pushes" in \
            delivery.told(d.r)


def test_what_a_step_commits_and_somebody_pushes_before_its_end_is_followed():
    """The driver looks at what origin lacks as each step ends, and by then
    there was nothing: a phase's commit, the wrap-up's and the docs'."""
    def lands(d, role):
        if role == "phase":
            d.merges("2", d.deploy)
            return
        sha = t.local_commit(d.deploy, "docs/page.md")
        made = [{"repo": str(d.deploy), "sha": sha}]
        if role == "wrap-up":
            d.r.state["base_dispatches"] = [
                {"role": role, "round": 1, "commits": made}]
        else:
            d.r.state["doc_phase"] = {"stage": "done", "commits": made}

    for shared in (False, True):
        for role in ("phase", "wrap-up", "docs"):
            with door(ahead=("App",)) as d:
                d.r._is_shared = lambda root, d=d, on=shared: (
                    on and Path(root) == d.deploy)
                lands(d, role)
                by_hand(d.deploy)
                assert d.deliver() is False
                assert steps(d) == ["push App", f"{FOLLOW} App",
                                    f"{FOLLOW} Deploy"], (role, shared)
                assert ["by" in row for row in d.rows
                        if row["repo"] == str(d.deploy)] == [True]


def test_another_sessions_push_out_of_a_shared_repo_is_none_of_the_slices():
    with door(ahead=("App",)) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        t.local_commit(d.deploy, "docs/theirs.md")
        by_hand(d.deploy)
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App"]
        assert not delivery.owes(d.r)
        # nor is one behind the slice's own, which is out by then
        d.merges("2", d.deploy)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy"]
        delivery.tested(d.r)
        t.local_commit(d.deploy, "docs/theirs-too.md")
        by_hand(d.deploy)
        assert not delivery.owes(d.r)


def test_a_held_repo_that_is_out_in_part_is_followed():
    """Its first commit is pushed by hand and a second one lands: the run ended
    with that build followed by nobody."""
    hold = "## Push holds\n\n- ../Deploy — its cluster is down"
    for late in (False, True):
        with door(plan=hold) as d:
            d.merges("2", d.deploy, "chart/one.yaml")
            if late:
                assert d.deliver() is False
                delivery.tested(d.r)
            by_hand(d.deploy)
            d.merges("3", d.deploy, "chart/more.yaml")
            assert not late or delivery.owes(d.r)
            d.r.did.clear()
            assert d.deliver() is False
            assert f"{FOLLOW} Deploy" in steps(d) and not d.out(d.deploy)
            assert entries(d, "Push Deploy by hand when its hold lifts")


def test_a_push_the_session_makes_behind_the_drivers_is_followed():
    """Its dispatch asks for none, and nobody watched that build."""
    with door(ahead=("App",)) as d:
        clean = V["test_clean"]
        more = (*clean, lambda loop: (
            t.local_commit(d.app, "src/late.py"), by_hand(d.app)))
        assert d.runs([more, clean]) == 0
        assert steps(d) == ["push App", f"{FOLLOW} App", "test-agent",
                            f"{FOLLOW} App", "test-agent"]
        assert d.rows[-1]["by"] == "another hand"


def test_pushes_turned_off_over_a_stop_are_not_promised():
    """The dispatch had Deploy's push to come, and asked for an `owed` that the
    check on the verdicts then refused."""
    with door() as d:
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False
        assert "NOT PUSHED YET" in delivery.told(d.r)
        rc = d.app / ".aiworkflowrc"
        rc.write_text(conf(push=False))
        assert "NOT PUSHED YET" not in delivery.told(d.r)
        assert not delivery.waits(d.r)


def test_a_clone_made_anew_still_has_its_last_push_followed():
    """No log of git's says who pushed it then: what stood there unpushed is on
    record for this, and is saved as the step ends."""
    with door(ahead=("App",)) as d:
        delivery.note(d.r)
        by_hand(d.app)
        sh(d.app, "reflog", "expire", "--expire=now", "--all")
        d.again()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"]
        assert d.rows[-1]["by"] == "another hand"


def test_the_stop_on_commits_behind_deliveries_comes_whatever_stopped_between():
    """A stop between a session's round and the question whether the loop goes
    round again had the count start over."""
    with door(ahead=("App",)) as d:
        for n in range(3):
            assert d.deliver() is False
            delivery.tested(d.r)
            sha = t.local_commit(d.app, f"src/behind{n}.py")
            d.r.state.setdefault("base_dispatches", []).append(
                {"role": "test-agent", "round": n + 1, "commits": [
                    {"repo": str(d.app), "sha": sha}]})
        # each round but the first opened with no such question before it, and
        # so would the next one, or the question is asked as ever
        d.r._save_state()
        for asks in (d.deliver, lambda: delivery.owes(d.r)):
            d.r.state = t.load_state(d.slice_dir)
            try:
                asks()
            except Bailout as bail:
                assert "commits came in behind 3 deliveries" in bail.details
            else:
                raise AssertionError("it did not stop")
        # a person's own commit over a stop is none of them
        assert d.deliver() is False
        t.local_commit(d.app, "src/by-hand.py")
        assert d.deliver() is False
        assert d.r.state["delivery"]["behind"] == 0


def test_the_commits_of_a_round_whose_verdict_nobody_read_are_read_by_a_resume():
    with door(ahead=("App",)) as d:
        d.r.state["base_dispatches"] = [{"role": "test-agent", "round": 1}]
        made = [{"repo": str(d.app), "sha": d.head(d.app)}]
        (d.slice_dir / "test_phase_result_r1.json").write_text(
            json.dumps({"outcome": "clean", "commits": made}))
        d.r.state["test_rounds"] = 1
        assert d.runs([V["test_clean"]]) == 0
        assert t.load_state(d.slice_dir)["base_dispatches"][0][
            "commits"] == made


# -- whose commit a fix is -----------------------------------------------------

def red_app(**kw):
    """App's build is red, by its own order ahead of Deploy's chart, and its
    red phase is the test-fixer's to place: in Deploy, given `placed`."""
    placed = kw.pop("placed", "in_slice")
    return door(loop=BuildLoop, here=[[T1] if placed == "in_slice" else []] * 9,
                script=[fixer("issues", placed, target="../Deploy")] * 3,
                commands={FOLLOW: [lists_red(T1)]}, **kw)


CHART = "image: one\nreplicas: 1\nhost: app\nkey: none\nport: 80\n"


def with_a_chart(d):
    """A chart in Deploy that origin has, and the slice's change of its key."""
    sh(d.deploy, "reset", "-q", "--hard", "origin/main")
    (d.deploy / "chart.yaml").write_text(CHART)
    sh(d.deploy, "add", "-A")
    sh(d.deploy, "commit", "-qm", "a chart")
    by_hand(d.deploy)
    (d.deploy / "chart.yaml").write_text(CHART.replace("none", "the slice's"))
    sh(d.deploy, "commit", "-qam", "the slice's key")


def pins(d):
    """Another slice's green build pins its image in Deploy, close enough above
    the slice's own change that a rebase gives that another patch."""
    sh(d.deploy_far, "pull", "-q", "--rebase")
    t.pushed(d.deploy_far, "chart.yaml", CHART.replace("image: one", "image: two"))


def test_a_rebase_makes_no_commit_of_the_slices_somebodys_fix():
    """Its shas are others then, and its patches where a line beside one moved:
    Deploy went out first, "it holds the fix", and nobody had fixed anything."""
    with red_app(plan=ORDERED, placed="unplaced") as d:
        with_a_chart(d)
        d.stops("delivery_red")
        pins(d)
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert [s for s in steps(d) if not s.startswith("sweep")] == [
            f"{FOLLOW} App", "push App", f"{FOLLOW} App", "push Deploy",
            f"{FOLLOW} Deploy"]


def test_a_fix_beside_what_a_rebase_changed_is_asked_about_and_named():
    """With the fix in Deploy too, the question was not asked."""
    with red_app(plan=ORDERED) as d:
        with_a_chart(d)
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        pins(d)
        stop = d.stops("delivery_red")
        [ask] = stop.asks
        fix, along = ask["body"].split("would take along:")
        assert "local: src/fix.py" in fix and "the slice's key" in along
        assert "with 1 other commit" in stop.details
        assert d.head(d.deploy)[:12] in ask["options"][1]["line"]


def test_the_docs_commit_in_the_other_repo_is_not_the_fix():
    """The fix is in App itself, and origin moved in Deploy."""
    with red_app(plan=ORDERED) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.app)
        d.r.state["doc_phase"] = {"stage": "done", "commits": [
            {"repo": str(d.deploy),
             "sha": t.local_commit(d.deploy, "docs/page.md")}]}
        t.pushed(d.deploy_far, "src/theirs.py", "x = 1\n")
        d.r._save_state()
        d.again()
        assert d.deliver() is False
        assert [s for s in steps(d) if s.startswith("push")] == [
            "push App", "push Deploy"]


def test_a_commit_by_hand_is_said_to_be_what_may_be_the_fix():
    """Nobody but the person who made it knows what it is for."""
    with red_app(plan=ORDERED, placed="unplaced") as d:
        d.stops("delivery_red")
        sha = t.local_commit(d.deploy, "docs/unrelated.md")
        d.again()
        [ask] = d.stops("delivery_red").asks
        assert "somebody committed what may be its fix in Deploy" in \
            t.flat(ask["body"])
        assert f"(`{sha[:12]}`)" in ask["options"][1]["line"]


def test_a_fix_that_had_to_wait_goes_first_once_it_can():
    """The plan held Deploy; the red repo was followed again meanwhile, and the
    fix was not looked for before that look any more."""
    hold = "## Push holds\n\n- ../Deploy — its cluster is down"
    with red_app(plan=hold, ahead=("App",)) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.again(commands={FOLLOW: [lists_red(T1)]}, here=[[T1]])
        d.stops("delivery_red")
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(hold, ""))
        d.again()
        assert d.deliver() is False
        assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App"]


def test_a_phase_added_for_a_red_build_counts_beside_another_reds_phase():
    """App's gate had a red phase merged behind the red build too, and the
    operator's phase in Deploy was looked for in vain."""
    with red_app(plan=ORDERED, ahead=("App",), placed="unplaced") as d:
        d.stops("delivery_red")
        d.r.state["red_phases"] = {"2": {
            "target": "app", "sweep": "Delivery r1's gate", "appended": True,
            "rows": [{"repo": str(d.app), "component": "app", "verb": "test",
                      "evidence": [], "measured": "", "fixer": None,
                      "after": []}]}}
        d.merges("2", d.app)
        d.merges("3", d.deploy, "chart/fix.yaml")
        d.again()
        assert d.deliver() is False
        assert [s for s in steps(d) if s.startswith("push")] == [
            "push Deploy", "push App"]


def test_what_mends_another_red_or_is_another_sessions_is_no_fix():
    """A red phase of Deploy's own gate, and in a shared Deploy what another
    session commits there: neither goes out ahead of App, nor is asked about."""
    for shared in (False, True):
        with red_app(plan=ORDERED, placed="unplaced") as d:
            def is_shared(root, d=d, on=shared):
                return on and Path(root) == d.deploy
            d.r._is_shared = is_shared
            if shared:
                d.r.state["phases"]["1"]["outside_commits"] = [
                    {"repo": str(d.deploy), "sha": d.head(d.deploy)}]
            d.stops("delivery_red")
            if shared:
                t.local_commit(d.deploy, "docs/theirs.md")
            else:
                d.r.state["red_phases"] = {"2": {
                    "target": "../Deploy", "sweep": "Delivery r1's gate",
                    "appended": True, "rows": [{
                        "repo": str(d.deploy), "component": "app",
                        "verb": "test", "evidence": [], "measured": "",
                        "fixer": None, "after": []}]}}
                d.merges("2", d.deploy)
            d.r._save_state()
            d.again(commands={FOLLOW: [0]})
            d.r._is_shared = is_shared
            assert d.deliver() is False
            assert steps(d) == [f"{FOLLOW} App", "push Deploy",
                                f"{FOLLOW} Deploy"], shared


def test_a_red_build_is_over_once_a_later_one_was_green():
    """What came into another repo while it was red is no fix by then."""
    with red_app(plan=ORDERED, placed="unplaced") as d:
        d.stops("delivery_red")
        d.again(commands={FOLLOW: [lists_red(T1), 0]})
        assert d.deliver() is False and d.out(d.deploy)
        delivery.tested(d.r)
        t.local_commit(d.app, "src/more.py")
        t.local_commit(d.deploy, "chart/more.yaml")
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App", "push Deploy",
                            f"{FOLLOW} Deploy"]


def test_a_red_phase_that_fixes_the_build_outside_its_target_has_that_go_first():
    """Its writer found the fault next door and reported the commit: the build
    was asked for again and again without it, and no document named Deploy."""
    with red_app(ahead=("App",)) as d:
        assert d.deliver() is True
        [pid] = d.r.state["red_phases"]
        d.merges(pid)
        fix = t.local_commit(d.deploy, "chart/fix.yaml")
        d.r.state["phases"][pid]["outside_commits"] = [
            {"repo": str(d.deploy), "sha": fix}]
        d.r._save_state()
        d.again()
        assert d.deliver() is False
        assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy", f"{FOLLOW} App"]


def test_a_fix_whose_own_build_is_red_is_seen_to_before_the_first_one():
    """The answer on Deploy was dropped, since App stands first in the order and
    was asked about again, once per answer."""
    with red_app(ahead=("App",)) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.again(commands={FOLLOW: [lists_red(T1)]}, here=[[]],
                script=[fixer("issues", "unplaced")])
        assert "red build of Deploy" in \
            d.stops("delivery_red").asks[0]["headline"]
        d.again(commands={FOLLOW: [lists_red(T1)]})
        assert d.deliver() is False
        assert steps(d) == [
            f"{FOLLOW} Deploy", "push Deploy", f"{FOLLOW} Deploy",
            f"{FOLLOW} App"]


def test_a_fix_put_on_origin_out_of_another_clone_is_followed_too():
    """Alone, as the question over the order offers it: no log of this checkout
    has that push, and its build was followed by nobody."""
    with red_app(plan=ORDERED) as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        d.stops("delivery_red")
        sh(d.deploy_far, "fetch", "-q", str(d.deploy), "main")
        sh(d.deploy_far, "cherry-pick", d.head(d.deploy))
        sh(d.deploy_far, "push", "-q", "origin", "main")
        fix = d.head(d.deploy_far)
        d.again()
        assert d.deliver() is False
        assert steps(d).index(f"{FOLLOW} Deploy") < \
            steps(d).index(f"{FOLLOW} App")
        [row] = [row for row in d.rows if row["commit"] == fix]
        assert (row["by"], row["outcome"]) == ("another hand", "delivered")


def test_with_no_red_build_a_later_round_keeps_the_plans_order():
    with door(plan=ORDERED) as d:
        assert d.deliver() is False
        delivery.tested(d.r)
        d.merges("2", d.deploy, "chart/more.yaml")
        d.merges("3", d.app)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App", "push Deploy",
                            f"{FOLLOW} Deploy"]


def test_a_red_build_behind_a_round_the_session_delivers_is_the_drivers_still():
    """Deploy's origin conflicts, so the session takes the fix out, and nobody
    had App built again: the run ended with exit 0 over its red build."""
    def takes_it_out(d):
        def effect(loop):
            sh(d.deploy, "rebase", "-q", "-X", "theirs", "origin/main")
            by_hand(d.deploy)
        return effect

    with red_app() as d:
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        t.pushed(d.deploy_far, "src/slice.py", "theirs\n")
        waits = (*V["test_clean"], takes_it_out(d))
        assert d.runs([V["review_signoff"], waits, V["test_clean"]]) == 0
        assert steps(d) == ["code-reviewer", "test-agent", "sweep Deploy",
                            f"{FOLLOW} Deploy", f"{FOLLOW} App", "test-agent"]
        first, last = map(t.flat, prompts(d.r, "test-agent"))
        assert "Nothing you push has App built again" in first
        assert "a criterion that needs it is `owed` to that" in first
        assert "BUILD RED" not in last
        assert not d.r.state["delivery"]["unsettled"]


def test_a_build_known_to_be_red_as_a_stop_fell_is_told_as_that():
    """Killed before it was routed, with the resume's round the session's: the
    dispatch had it as not followed, and the run ended over it."""
    with door(loop=BuildLoop, here=[[T1]]) as d:
        def killed(*args, **kw):
            raise KeyboardInterrupt
        d.r.commands[FOLLOW] = [lists_red(T1)]
        with patched(delivery, _build_red=killed), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        t.pushed(d.deploy_far, "src/slice.py", "theirs\n")
        d.again()
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        assert "its BUILD RED" in delivery.told(d.r)
        assert delivery.waits(d.r)


def test_a_take_of_origin_that_a_kill_cut_short_is_taken_back():
    """The rebase stood under way in the repo, and the next phase there could
    not be begun. An edit made on top of it went with the abort."""
    with door(ahead=("Deploy",)) as d:
        t.pushed(d.deploy_far, "src/slice.py", "theirs\n")
        real = d.r._git_attempt

        def killed(*args, root):
            done = real(*args, root=root)
            if args[0] == "rebase":
                raise KeyboardInterrupt
            return done
        d.r._git_attempt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert d.r._merge_under_way(d.deploy)
        (d.deploy / ".kubecoder" / "project.yaml").write_text("by hand\n")
        seen = []
        clean = (*V["test_clean"], lambda loop: (
            seen.append(loop._merge_under_way(d.deploy)),
            sh(d.deploy, "rebase", "-q", "-X", "theirs", "origin/main"),
            by_hand(d.deploy)))
        assert d.runs([clean]) == 0 and seen == [False]
        assert "taking" not in t.load_state(d.slice_dir)
        patch = d.slice_dir / "set-aside" / "stop-Deploy.patch"
        assert "+by hand" in patch.read_text()
        assert patch.name in str(entries(d, "was put aside"))


def test_a_shared_repos_commit_is_the_slices_under_another_sha():
    """Another session pulls with a rebase: the slice's commit was never pushed,
    with exit 0. And the question over the order counts the slice's alone."""
    with door(ahead=("App",)) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.merges("2", d.deploy, "chart/slice.yaml")
        t.pushed(d.deploy_far, "src/theirs.py", "x = 1\n")
        sh(d.deploy, "pull", "-q", "--rebase")
        assert d.deliver() is False
        assert d.out(d.deploy) and "push Deploy" in steps(d)
    with red_app(plan=ORDERED) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.r.state["phases"]["1"]["outside_commits"] = [
            {"repo": str(d.deploy), "sha": d.head(d.deploy)}]
        t.local_commit(d.deploy, "docs/theirs.md")
        assert d.deliver() is True
        d.merges(*d.r.state["red_phases"], d.deploy)
        [ask] = d.stops("delivery_red").asks
        along = ask["body"].split("would take along:")[1]
        assert "local: src/slice.py" in along and "theirs" not in along


def test_a_base_that_moved_during_the_last_look_is_built_by_its_own_push():
    """The empty commit was made for the red one alone, and git refused to move
    the base over the commit that stood there by then."""
    for shared in (False, True):
        with red_app(ahead=("App",), placed="unplaced") as d:
            d.stops("delivery_red")

            def moves(loop, env, log, d=d):
                t.local_commit(d.app, "src/in-the-look.py")
                return lists_red(T1)(loop, env, log)
            d.again(commands={FOLLOW: [moves]})
            d.r._is_shared = lambda root, on=shared: on
            assert d.deliver() is False and d.out(d.app)
            subjects = sh(d.app, "log", "--format=%s", "origin/main")
            assert ("Build " in subjects) is shared
            assert steps(d) == [f"{FOLLOW} App", "push App", f"{FOLLOW} App"]


def test_the_build_again_carries_nothing_that_stands_beside_it():
    """Another session's staged work in a shared repo."""
    with red_app(ahead=("App",), placed="unplaced") as d:
        d.stops("delivery_red")
        (d.app / "src" / "staged.py").write_text("half\n")
        sh(d.app, "add", "src/staged.py")
        d.again(commands={FOLLOW: [lists_red(T1)]})
        d.r._is_shared = lambda root: True
        assert d.deliver() is False and d.out(d.app)
        assert not sh(d.app, "show", "--name-only", "--format=", "HEAD")
        assert "src/staged.py" in sh(d.app, "diff", "--cached", "--name-only")


def test_a_kill_behind_the_empty_commit_makes_no_second_one():
    for shared in (False, True):
        with red_app(ahead=("App",), placed="unplaced") as d:
            d.r.state["phases"]["1"]["landed"]["head"] = d.head(d.app)
            d.stops("delivery_red")
            real = delivery._ended

            def killed(loop, row, outcome, real=real):
                if "again" in row:
                    raise KeyboardInterrupt
                real(loop, row, outcome)
            d.again(commands={FOLLOW: [lists_red(T1)]})
            d.r._is_shared = lambda root, on=shared: on
            with patched(delivery, _ended=killed), \
                    contextlib.suppress(KeyboardInterrupt):
                d.deliver()
            d.again()
            d.r._is_shared = lambda root, on=shared: on
            assert d.deliver() is False and d.out(d.app)
            assert sh(d.app, "log", "--format=%s").count("Build ") == 1


def test_origins_commits_a_hand_merged_have_the_full_run_made_again():
    """They went out on the gate alone, which runs what changed."""
    for how in ("rebase", "merge"):
        with door() as d:
            t.pushed(d.app_far, "src/theirs.py", "x\n")
            sh(d.app, "pull", "-q", *(["--rebase"] if how == "rebase" else [
                "--no-rebase", "--no-edit"]), "origin", "main")
            assert d.deliver() is False and d.out(d.app)
            assert steps(d)[0] == "sweep App", how
            assert "sweep Deploy" not in d.r.did


def test_origins_commits_a_phase_merged_have_the_full_run_made_again():
    with door() as d:
        d.r._about_to_land({}, d.app, d.start[d.app], d.head(d.app),
                           "0123abc")
        assert d.r.state["gate_sweep"]["origin_since"] == [str(d.app)]
        assert d.deliver() is False and steps(d)[0] == "sweep App"


# -- what an answer let out ------------------------------------------------------

def test_a_hit_that_an_answer_let_out_is_entered_for_the_operator():
    """Nobody but the check reads the answer, which may not be theirs."""
    def passes(*lines):
        def says(loop, env, log_path):
            Path(log_path).write_text("".join(f"{ln}\n" for ln in lines))
            return 0
        return says
    one, two = "ACCEPTED a1 in src/a.py: `Accept it`", "ACCEPTED b2: yes"
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [passes("2 commits read", one)]
        assert d.deliver() is False
        [entry] = entries(d, "went out on an answer")
        assert f"> {one}" in entry["body"]
        assert not any("2 commits read" in ln for ln in entry["body"])
        assert close_out.route(entry)[0] == "operator:risk"
        # the same hit in the next range is no news, another one is
        delivery.tested(d.r)
        d.merges("2", d.app)
        d.r.commands[SCAN] = [passes(one, two)]
        assert d.deliver() is False
        _, entry = entries(d, "went out on an answer")
        assert f"> {two}" in entry["body"] and f"> {one}" not in entry["body"]
        # killed behind the entry, before the record of its lines
        del d.r.state["delivery"]["let_through"]
        d.r.commands[SCAN] = [passes(two)]
        d.merges("3", d.app, "src/more.py")
        assert d.deliver() is False
        assert len(entries(d, "went out on an answer")) == 2


def test_a_hit_that_two_repos_checks_print_alike_is_entered_for_each():
    hit = "ACCEPTED src/slice.py: `Accept it`"
    with door(SCANNED) as d:
        d.r.commands[SCAN] = [says(0, hit)] * 2
        assert d.deliver() is False and d.out(d.deploy)
        assert [next(name for name in ("App", "Deploy")
                     if f"before {name}'s push" in e["headline"])
                for e in entries(d, "went out on an answer")] == [
            "App", "Deploy"]


def test_a_stop_behind_a_check_loses_no_hit_that_an_answer_let_out():
    """It fell between the check's record and the entry."""
    def dies(*args):
        raise KeyboardInterrupt
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [says(0, "ACCEPTED a1: `Accept it`")]
        with patched(delivery, _let_out=dies), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert not entries(d, "went out on an answer")
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert f"{SCAN} App" not in r.did, "it stands on its range"
        assert len(entries(d, "went out on an answer")) == 1


# -- the gate's red ------------------------------------------------------------

def test_a_gates_red_goes_to_the_fixer_once_a_round_and_then_to_the_operator():
    for verdict, effect in (("issues", None), ("clean", fixes())):
        with door(script=[fixer(verdict, "in_slice", effect)],
                  delivery_gates=[False, False], ahead=("App",)) as d:
            bail = d.stops("red_question")
            assert d.r.did.count("test-fixer") == 1
            assert not d.rows
            ask = bail.asks[0]
            assert ask["recommend"] == "Fix it in a phase"
            assert "The test-fixer took it, and it is not settled" \
                in ask["body"]
            assert "What the phase did" not in ask["body"]
            assert "its push with it" in ask["options"][1]["line"]
            [prompt] = prompts(d.r, "test-fixer")
            said = t.flat(prompt)
            assert "The driver's gate right before slice 074_test_slice's " \
                "push is red on one suite" in said
            assert "stops the run: the operator is asked" in said
            # answered with no ruling: one phase, whatever a run comes to now
            r = d.again()
            assert d.deliver() is True and not r.script
            assert r.did == [], "a green gate would drop the answer"
            [rec] = r.state["red_phases"].values()
            assert rec["sweep"] == "Delivery r1's gate" and rec["appended"]


def test_a_fixer_blocked_on_a_gates_red_that_passes_again_holds_nothing_up():
    """The gate runs once more on the same tree, where nothing had it do so,
    and its green is the slice's: the push goes out, with the event."""
    with door(script=[fixer("blocked", summary="port 5432 is taken")],
              delivery_gates=[False, True], ahead=("App",)) as d:
        assert d.deliver() is False and d.out(d.app)
        assert d.r.did[:3] == ["gate App", "test-fixer", "gate App"]
        [rec] = [rec for rec in d.r.state["base_dispatches"]
                 if rec["role"] == "test-fixer"]
        assert (rec["outcome"], rec["as"]) == ("blocked", "issues")
        assert "red_question" not in d.r.state
        [event] = entries(d, "was blocked on")
        assert event["kind"] == "event"
        assert event["headline"] == (
            "The test-fixer was blocked on App/app's red in Delivery r1's gate, "
            "which then passed, and the run went on")
        assert "port 5432 is taken" in t.flat("\n".join(event["body"]))
        # nobody works the report after the wrap-up: it is the operator's
        assert close_out.route(event)[0] == "card:author"


def test_the_hold_is_read_again_behind_a_blocked_fixer_too():
    """The session entered what the push must not carry, and the gate passed
    without it: that push went out (L10 of the last review)."""
    def enters(loop):
        close_out.append_entry(
            loop.slice_dir, "defect", "A password stands in a commit", "x",
            consequence="a stranger reads it", provenance="read — test-fixer",
            by="test-fixer", due="push", labels={
                "trigger": "ordinary-condition", "impact": "broken",
                "signal": "silent", "fix": "design", "area": "plain",
                "repo": "App"})
    for outcome, gates in (("blocked", [False, True]), ("clean", [False])):
        with door(script=[(*fixer(outcome), enters)], delivery_gates=gates,
                  ahead=("App",)) as d:
            if outcome == "clean":
                d.r.script = [(*fixer(outcome), lambda loop: (
                    enters(loop), fixes()(loop)))]
            d.stops("owed_hold")
            assert not d.out(d.app), outcome


def test_a_fixer_blocked_on_a_gates_red_that_stands_stops_the_run():
    """Red again on the second run, or in the measurement's already, which has
    the gate run no third time."""
    alone = {"older": False, "passed": False, "regate": None, "red": APP_TEST,
             "text": "red alone too",
             "tests": [{"test": T1, "tree": "red", "base": "green"}]}
    whole = {**alone, "tests": None, "regate": "red"}
    for measured, runs in ((None, 2), (alone, 1), (whole, 1)):
        with door(script=[fixer("blocked")], delivery_gates=[False] * 2,
                  ahead=("App",)) as d:
            d.r._measure_doc_red = lambda ds, log, m=measured, **gate: m
            bail = d.stops("blocked", question=False)
            assert "App/app" in bail.details
            assert d.r.did == ["gate App", "test-fixer", "gate App"][:runs + 1]
            assert not d.rows and entries(d) == []
            # what blocked it put right, the red has its round again
            d.r._measure_doc_red = lambda ds, log, **gate: None
            r = d.again([fixer("clean", effect=fixes())],
                        delivery_gates=[False])
            assert d.deliver() is False and not r.script and d.out(d.app)


def test_a_second_run_that_stops_on_another_command_says_what_it_came_to():
    """The gate is fail-fast: of a suite it never reached it says nothing."""
    for reached in (True, False):
        with door(delivery_gates=[False], ahead=("App",)) as d:
            rnd = delivery._open_round(d.r)
            row = delivery._gate_row(d.r, rnd, d.app, APP_TEST,
                                     d.slice_dir / "gate.log")
            d.r._save_state()
            d.r.gate_cmd = "kc project test --project web"
            if reached:
                tree = d.r._tree_now(d.app)
                d.r._note_greens(d.app, tree, [(APP_TEST.split(), "green",
                                                "/logs/gate")], "gate r2")
            assert quiet(lambda r=d.r, rnd=rnd, row=row:
                         delivery._passes(r, rnd, row)) is reached


def test_a_red_the_gate_measured_as_passing_is_not_run_a_third_time():
    passed = {"older": False, "passed": True, "regate": "green", "tests": None,
              "red": APP_TEST, "text": "green on the gate's second run"}
    with door(script=[fixer("blocked")], delivery_gates=[False],
              ahead=("App",)) as d:
        d.r._measure_doc_red = lambda ds, log, **gate: passed
        assert d.deliver() is False and d.out(d.app)
        # the gate goes on from there, with nothing asked of it once more
        assert "the gate runs once more" not in (
            d.slice_dir / "log.txt").read_text()
        assert len(entries(d, "was blocked on")) == 1


def test_a_suite_that_had_its_phase_is_asked_about_though_its_fixer_was_blocked():
    with door(script=[fixer("blocked")], delivery_gates=[False, True],
              ahead=("App",)) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": "app",
                      "verb": "test"}]}}
        bail = d.stops("red_question")
        [ask] = bail.asks
        assert "P8 was appended for it" in ask["body"]
        assert entries(d, "was blocked on") == []
        # and as what it is, red once and green on the gate's second run
        assert ask["headline"].endswith("app test red now and then")
        assert "passed when the gate ran again on the same tree" in ask["body"]
        assert "fails on the slice's tree" not in ask["body"]
        assert ask["recommend"] == "Go on"
        assert "green on a second run of the same tree" in t.flat(bail.details)


def test_a_red_its_blocked_fixer_places_in_the_slice_is_the_operators():
    """The suite passed on the second run, and the slice went out: nothing
    outside it was the cause (blocking 3 of the review of W6b)."""
    said = "red 3 of 5 here, 0 of 5 before the slice: its new cache is shared"
    with door(script=[fixer("blocked", "in_slice", summary=said)],
              delivery_gates=[False, True], ahead=("App",)) as d:
        [ask] = d.stops("red_question").asks
        assert not d.rows and entries(d, "was blocked on") == []
        assert ask["headline"].endswith("app test red now and then")
        body = t.flat(ask["body"])
        for words in ("passed when the gate ran again on the same tree",
                      "was blocked, and places the red in the slice", said):
            assert words in body, words
        assert "fails on the slice's tree" not in body
        assert ask["recommend"] == "Fix it in a phase"
        # answered with no ruling: that phase, though the gate is green now
        r = d.again()
        assert d.deliver() is True and r.did == []
        [rec] = r.state["red_phases"].values()
        assert rec["target"] == "app" and rec["appended"]


def test_a_kill_behind_a_blocked_fixer_loses_neither_its_second_run_nor_the_event():
    """The driver dies between the fixer's verdict and what it makes of it."""
    with door(script=[fixer("blocked")], delivery_gates=[False],
              ahead=("App",)) as d:
        def dies(*args, **kw):
            raise KeyboardInterrupt
        d.r._check_fixer = dies
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        (d.slice_dir / "test_fixer_result_r1.json").write_text(json.dumps(
            {"outcome": "blocked", "summary": "port 5432 is taken"}))
        r = d.again(delivery_gates=[True])
        quiet(r._finish_delivery_fixer)
        assert r.did == ["gate App"], "its second run"
        assert len(entries(d, "was blocked on")) == 1
        assert d.deliver() is False and d.out(d.app)
        assert "test-fixer" not in r.did
        assert len(entries(d, "was blocked on")) == 1


def test_an_answer_holds_for_the_tree_it_was_asked_on_and_a_ruling_is_one():
    """A fix of the operator's own, and `Go on`: neither has a phase."""
    for ruled in (False, True):
        with door(script=[fixer("issues", "in_slice")],
                  delivery_gates=[False], ahead=("App",)) as d:
            d.stops("red_question")
            plan = d.slice_dir / "plan.md"
            if ruled:
                plan.write_text(plan.read_text().replace(
                    "## Phases\n", "## Driver rulings\n\n- accept app test — "
                                   "go on\n\n## Phases\n"))
            else:
                t.local_commit(d.app, "src/by_hand.py")
            r = d.again()
            assert d.deliver() is False and d.out(d.app)
            assert "red_phases" not in r.state
            assert "red_question" not in r.state


def test_a_gates_lint_or_build_and_a_shared_repos_suite_get_a_phase():
    for cmd, shared in (("kc project lint --project app", False),
                        ("kc project build --project app", False),
                        (APP_TEST, True)):
        with door(delivery_gates=[True, False], ahead=("Deploy",)) as d:
            d.r.gate_cmd = cmd
            d.r._is_shared = lambda root, d=d, shared=shared: (
                shared and Path(root) == d.deploy)
            assert d.deliver() is True and not d.r.spawned
            [(pid, rec)] = d.r.state["red_phases"].items()
            assert rec["target"] == "../Deploy"
            # red again once that phase merged: the operator's, not a second
            d.r.state["phases"][pid] = {"status": "merged",
                                        "target": "../Deploy"}
            text = (d.slice_dir / "plan.md").read_text()
            (d.slice_dir / "plan.md").write_text(text.replace(
                "in ../Deploy", "in ../Deploy ✅ DONE 2026-12-23"))
            d.r.delivery_gates[:] = [True, False]
            bail = d.stops("red_question")
            assert bail.asks[0]["recommend"] == "Fix once more"


def noted_red(d, *tests, of=1):
    """The full test run of `d` noted App's suite, red on `tests`; or the
    build `of` names did."""
    out = d.slice_dir / "sweeps" / "r1"
    out.mkdir(parents=True)
    log = out / "App_app_test.log"
    log.write_text("red\n")
    t.run_loop.failed_tests_path(log, "app").write_text(
        "".join(f"{name}\n" for name in tests))
    d.r.state["noted_reds"] = [{
        "repo": str(d.app), "component": "app", "sweep": of, "entry": "B9",
        "placed": "before_slice", "head": "older", "logs": [str(log)]}]


def test_a_red_the_full_run_noted_holds_nothing_up_and_has_one_entry():
    """On another commit, where the note does not stand: known by its tests.
    One red now that was not then is another red."""
    for now, passes in (([T1], True), ([T1, T2], False)):
        with door(delivery_gates=[False, True, False],
                  script=[fixer("issues", "in_slice")], ahead=("App",)) as d:
            noted_red(d, T1)
            real = d.r._run_doc_gate

            def lists(ds, *args, real=real, now=now, **kw):
                green, log = real(ds, *args, **kw)
                if not green:
                    t.run_loop.failed_tests_path(log, "app").write_text(
                        "".join(f"{name}\n" for name in now))
                return green, log
            d.r._run_doc_gate = lists
            if not passes:
                d.stops("red_question")
                continue
            d.r.delivery_gates[:] = [False]
            assert d.deliver() is False and d.out(d.app)
            assert not d.r.spawned
            [accepted] = d.rounds[-1]["accepted"]
            assert accepted["why"] == "the full test run noted that very red"
            assert json.loads((d.slice_dir / "close-out.json").read_text()
                              )["entries"] == []


def test_a_red_only_a_build_had_is_no_red_the_full_run_noted():
    """The operator had it fixed in the slice, and the gate finds it still
    there. Nor does a build's note take the place of the full run's."""
    with door(delivery_gates=[False], ahead=("App",),
              script=[fixer("issues", "in_slice")]) as d:
        noted_red(d, T1, of="Delivery r1's build of App at 0123456789ab")
        real = d.r._run_doc_gate

        def lists(ds, *args, **kw):
            green, log = real(ds, *args, **kw)
            t.run_loop.failed_tests_path(log, "app").write_text(f"{T1}\n")
            return green, log
        d.r._run_doc_gate = lists
        d.stops("red_question")
        assert not d.rows
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=("App",),
              script=[fixer("issues", "before_slice")],
              commands={FOLLOW: [lists_red(T1)]}) as d:
        noted_red(d, T2)
        d.stops("delivery_red")
        full, build = d.r.state["noted_reds"]
        assert full["sweep"] == 1 and build["sweep"].startswith("Delivery")
        assert build["entry"] == full["entry"], "one entry a suite"
        assert red_run.full_run_notes(d.r.state) == [full]


def test_a_suite_that_had_its_red_phase_is_asked_about_older_or_not():
    with door(delivery_gates=[False], ahead=("App",),
              script=[fixer("issues", "before_slice")]) as d:
        d.r.state["red_phases"] = {"8": {
            "target": "app", "sweep": 1, "appended": True,
            "rows": [{"repo": str(d.app), "component": "app",
                      "verb": "test"}]}}
        told = []
        d.r._report_older_doc_red = lambda m, root, asked=False: told.append(
            asked)
        d.r._measure_doc_red = lambda ds, log, **gate: {
            "older": True, "text": "older", "red": APP_TEST}
        [ask] = d.stops("red_question").asks
        assert "P8 was appended for it" in ask["body"]
        # and by what was measured: it passed on a second run
        assert ask["headline"].endswith("app test red now and then")
        assert "older than what the slice wrote since" in ask["body"]
        assert "fails on the slice's tree" not in ask["body"]
        assert ask["recommend"] == "Go on" and told == [True]


def test_another_sessions_uncommitted_edit_in_a_shared_repo_buys_no_phase():
    """What goes out is the commit: its gate runs on that alone."""
    for green, passes in ((True, True), (False, False)):
        with door(delivery_gates=[True, False], ahead=("Deploy",),
                  base_gates=[green]) as d:
            d.r._is_shared = lambda root, d=d: Path(root) == d.deploy
            (d.deploy / "half-done.yaml").write_text("x\n")
            with patched(t.run_loop, WORKTREE_ROOT=d.r.worktree_root):
                assert d.deliver() is not passes
            [(_, cwd)] = d.r.base_runs
            assert cwd != d.deploy
            assert ("red_phases" in d.r.state) is not passes


def test_a_noted_red_is_passed_over_in_its_own_suite_and_no_other():
    """The same test can be red in another component, or in another repo's of
    the same name, and the runs of some projects name no test."""
    for now in ([T1], None):
        with door(delivery_gates=[False], ahead=("App",),
                  script=[fixer("issues", "in_slice")]) as d:
            noted_red(d, T1)
            [rec] = d.r.state["noted_reds"]
            d.r.state["noted_reds"] = [{**rec, "component": "other"},
                                       {**rec, "repo": str(d.deploy)}]
            if now is None:
                t.run_loop.failed_tests_path(
                    Path(rec["logs"][0]), "app").unlink()
            real = d.r._run_doc_gate

            def lists(ds, *args, real=real, now=now, **kw):
                green, log = real(ds, *args, **kw)
                if now and not green:
                    t.run_loop.failed_tests_path(log, "app").write_text(
                        "".join(f"{name}\n" for name in now))
                return green, log
            d.r._run_doc_gate = lists
            d.stops("red_question")
            assert d.r.did.count("test-fixer") == 1 and not d.rows


def test_a_red_older_than_what_the_slice_wrote_is_entered_and_passed_over():
    """On the tree it was measured on alone: the fix of another repo's red
    does not change that one, origin's commits do."""
    with door(delivery_gates=[False], ahead=("App",)) as d:
        given = []
        d.r._measure_doc_red = lambda ds, log, **gate: given.append(gate) or {
            "older": True, "text": "measured", "red": APP_TEST}
        d.r._report_older_doc_red = lambda m, root: given.append(root)
        assert d.deliver() is False and d.out(d.app)
        gate, root = given
        assert root == d.app and gate["root"] == d.app
        assert gate["role"] == "delivery-gate"
        assert d.r.delivery_gate_calls[1] == ("App", "older")
        d.r.state["delivery"]["rounds"][-1]["accepted"][0]["tree"] = "another"
        assert delivery._gate_args(d.r, d.rounds[-1], d.app)["older"] == {}


def test_a_measured_red_is_told_to_the_fixer_as_it_was_measured():
    with door(delivery_gates=[False], ahead=("App",),
              script=[fixer("clean", effect=fixes())]) as d:
        d.r._measure_doc_red = lambda ds, log, **gate: {
            "older": False, "text": "red on the tree, green there",
            "red": APP_TEST}
        assert d.deliver() is False
        [prompt] = prompts(d.r, "test-fixer")
        assert "- The driver's measurement: red on the tree, green there" \
            in prompt


def test_the_gate_counts_its_runs_over_every_repo():
    """So that no two of them share a log or a history row's number."""
    with door() as d:
        assert d.deliver() is False
        rows = [row["round"] for row in d.r.state["history"]
                if row["role"] == "delivery-gate"]
        assert rows == list(range(1, len(d.r.delivery_gate_calls) + 1))


class GatingLoop(DoorLoop):
    """DoorLoop whose gate and whose measurement of its red are the driver's
    own, each command of them scripted: `suites` has, by component, the tests
    each run of its suite goes red on, in order, whatever tree it is on (none
    once spent), and every other command is green. `ran` is every command:
    (the name of the directory it ran in, the component, the verb)."""

    _run_doc_gate = t.RunLoop._run_doc_gate
    _doc_gate_exec = t.RunLoop._doc_gate_exec
    _base_exec = t.RunLoop._base_exec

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
def gating(suites=None, deploy=("chart",), **kw):
    """`door` over a GatingLoop, its Deploy with components of its own, `deploy`,
    that no other repo has."""
    with patched(t.run_loop,
                 load_project_dirs=t.kc_lists(Deploy=list(deploy))), \
            door(loop=GatingLoop, suites=suites, **kw) as d:
        yield d


def selects(d, *components):
    """Deploy's gate selects over a commit of the slice's, each of its suites
    whole and green on the one before: a red there is measured."""
    t.edit(d.deploy, ".aiworkflowrc", t.DOC_SELECTING_RC)
    tree, key = sh(d.deploy, "rev-parse", "HEAD^{tree}"), str(d.deploy)
    d.r.state["gate_sweep"]["trees"] = {key: tree}
    d.r.state["gate_greens"] = [{
        "repo": key, "component": name, "verb": "test", "tree": tree,
        "outcome": "green", "run": "sweep r1", "log": "/logs/Deploy",
        "sweep": 1} for name in components]
    t.local_commit(d.deploy, "src/slice.py")


def test_each_repos_gate_runs_there_over_its_own_components_once_a_tree():
    with gating() as d:
        assert d.deliver() is False and d.out(d.deploy)
        assert d.r.ran == [
            (repo, component, verb)
            for repo, component in (("App", "app"), ("Deploy", "chart"))
            for verb in ("lint", "build", "test")]


def test_the_gate_in_a_sibling_goes_by_the_rulings_on_that_sibling():
    for ruling, runs in (("accept ../Deploy test — its cluster is down", True),
                         ("gate ../Deploy — none — no cluster here", False)):
        with gating({"chart": [[T1]] * 9}, ahead=("Deploy",),
                    plan=f"## Driver rulings\n\n- {ruling}") as d:
            assert d.deliver() is False and d.out(d.deploy), ruling
            assert (("Deploy", "chart", "test") in d.r.ran) is runs


def test_a_siblings_red_over_a_selection_is_measured_in_the_sibling():
    """Red on the tree of its last full green too, it is older than what the
    slice wrote since only where the gate's second run is green, and that is
    the sibling's gate: the primary's, green all along, says nothing of it."""
    for second, older in (([], True), ([T1], False)):
        # the gate, its red test alone on the tree and on the last green one
        suites = {"chart": [[T1], [T1], [T1], second]}
        with gating(suites, ahead=(),
                    script=[] if older else [fixer("issues", "in_slice")]
                    ) as d:
            selects(d, "chart")
            if older:
                assert d.deliver() is False and d.out(d.deploy)
                entry, _ = t.the_one_entry(d.slice_dir)
                assert "Deploy/chart" in entry["headline"]
            else:
                d.stops("red_question")
                assert not d.rows
            assert not suites["chart"], "each of the four was run"


def test_another_suites_red_in_a_second_look_is_met_as_the_gates_own():
    """The gate stops at its first red. The suite in question passed, the one
    behind it went red there, and the slice went out with nobody told, or, red
    twice, with an event that it had passed (blocking 2 of the review of W6b).
    The second look is the driver's, or the measurement's, whose run of the
    failing test alone is red on another."""
    for measured, stands in itertools.product((False, True), repeat=2):
        reds = {"chart": [[T1], [T2]][:1 + measured],
                "web": [[T2]] * (1 + stands)}
        with gating(reds, deploy=("chart", "web"),
                    ahead=() if measured else ("Deploy",),
                    script=[fixer("blocked")] * 2) as d:
            if measured:
                selects(d, "chart", "web")
            if stands:
                bail = d.stops("blocked", question=False)
                assert "Deploy/web" in bail.details and not d.rows
            else:
                assert d.deliver() is False and d.out(d.deploy)
            assert [rec["component"] for rec in d.r.state["base_dispatches"]
                    if rec["role"] == "test-fixer"] == ["chart", "web"]
            assert len(entries(d, "blocked on Deploy/chart's red")) == 1
            assert len(entries(d, "blocked on Deploy/web's red")) == (
                not stands)
            assert not reds["web"], "each of its reds was met"


def had_its_phase(d, root, component):
    """The suite had its red phase: red again, it is the operator's to rule."""
    d.r.state["red_phases"] = {"8": {
        "target": component, "sweep": 1, "appended": True,
        "rows": [{"repo": str(root), "component": component,
                  "verb": "test"}]}}


def lets_go_on(d, *components):
    """The operator's `Go on`, for each of these suites."""
    plan = d.slice_dir / "plan.md"
    plan.write_text(plan.read_text().replace(
        "## Phases\n", "## Driver rulings\n\n" + "".join(
            f"- accept {name} test — go on\n" for name in components)
        + "\n## Phases\n"))


def test_a_red_met_in_a_second_look_outlives_the_stop_on_the_first():
    """The operator is asked about the one suite, and lets it go on. The other
    one's red is met by the resume, though its suite is green by then, once the
    gate comes to its repo: behind App, a repo with nothing of its own to say,
    it was dropped there. Not where they let that suite go on too."""
    for repo, first, both in (("App", "app", False), ("Deploy", "chart", False),
                              ("Deploy", "chart", True)):
        with patched(t.run_loop, load_project_dirs=t.kc_lists(
                **{repo: [first, "web"]})), door(
                    loop=GatingLoop, ahead=(repo,),
                    suites={first: [[T1]], "web": [[T2]]},
                    script=[fixer("blocked")]) as d:
            root = d.app if repo == "App" else d.deploy
            had_its_phase(d, root, first)
            [ask] = d.stops("red_question").asks
            assert f"{repo}/{first}" in ask["headline"]
            lets_go_on(d, *(first, "web")[:1 + both])
            d.again([] if both else [fixer("clean", effect=fixes(root=root))])
            assert d.deliver() is False and d.out(root)
            asked = prompts(d.r, "test-fixer")
            assert ["--project web" in said for said in asked] == [True] * (
                not both)


def test_a_red_met_in_one_repo_waits_out_another_that_is_met_before_it():
    """Somebody committed in App over the stop, and a second look there ended on
    another suite's red too: that took the place of Deploy's, which then went
    out green and unsaid."""
    with patched(t.run_loop, load_project_dirs=t.kc_lists(
            App=["app", "ui"], Deploy=["chart", "web"])), door(
                loop=GatingLoop, suites={"chart": [[T1]], "web": [[T2]]},
                script=[fixer("blocked")]) as d:
        had_its_phase(d, d.deploy, "chart")
        d.stops("red_question")
        lets_go_on(d, "chart")
        t.local_commit(d.app, "src/by_hand.py")
        d.again([fixer("blocked")] * 3, suites={"app": [[T1]], "ui": [[T2]]})
        assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)
        for suite in ("App/app", "App/ui", "Deploy/web"):
            assert len(entries(d, f"blocked on {suite}'s red")) == 1, suite


def test_a_fixer_is_told_who_has_what_it_hands_back():
    """The operator, of the gate's red, which stops the run; a phase, of a
    build's."""
    asked = "The operator is asked what becomes of it"
    phase = "The driver appends a phase for it"
    for says, other, kw in (
            (asked, phase, {"delivery_gates": [False]}),
            (phase, asked, {"commands": {FOLLOW: [lists_red()]}})):
        with door(loop=BuildLoop, ahead=("App",),
                  script=[fixer("clean", effect=fixes())], **kw) as d:
            assert d.deliver() is False
            [said] = map(t.flat, prompts(d.r, "test-fixer"))
            assert says in said and other not in said


def test_a_file_left_in_the_runs_own_repo_excuses_no_red():
    """No other session edits there: a red that comes out green on a second
    run would go out as one's edit."""
    with door(delivery_gates=[False], ahead=("App",), base_gates=[True],
              script=[fixer("issues", "in_slice")]) as d:
        (d.app / "left.txt").write_text("x\n")
        with patched(t.run_loop, WORKTREE_ROOT=d.r.worktree_root):
            d.stops("red_question")
        assert not d.rows


def test_the_lease_is_let_go_before_a_gates_red_is_measured():
    """Behind a first push the measurement held it, and it can take as long as
    the gate did (review of the driver's fixes)."""
    held = []
    with door(delivery_gates=[True] * 4 + [False]) as d:
        def measures(*args, **kw):
            held.append((d.out(d.app), d.r.devlock.held))
            return {"older": True, "text": "measured", "red": APP_TEST}
        d.r._measure_doc_red = measures
        d.r._report_older_doc_red = lambda *args: None
        assert d.deliver() is False and d.out(d.deploy)
        assert held == [(True, False)]
        assert all(d.r.leased) and d.r.devlock.held, "and taken for the push"
    # a red that needs no run to be told lets go of nothing
    with door(delivery_gates=[True] * 4 + [False]) as d:
        d.r._noted_again = lambda *args: True
        released = []
        real = d.r.devlock.release
        d.r.devlock.release = lambda log: released.append(1) or real(log)
        assert d.deliver() is False and d.out(d.deploy) and not released


# -- a stop, and the resume ----------------------------------------------------

def test_a_push_a_stop_fell_behind_is_not_made_again():
    """Killed inside the wrapper: origin says whether it had pushed."""
    for went in (True, False):
        with door(conf(app=("push", "follow")), ahead=("App",)) as d:
            def killed(loop, env, log, went=went):
                if went:
                    sh(env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
                raise KeyboardInterrupt
            d.r.commands[WRAP] = [killed]
            with contextlib.suppress(KeyboardInterrupt):
                d.deliver()
            assert t.load_state(d.slice_dir)["delivery"]["rounds"][0][
                "pushes"][0]["pushed"] is False
            r = d.again(commands={WRAP: [lambda loop, env, log: sh(
                env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
                and 0 or 0]})
            assert d.deliver() is False and d.out(d.app)
            assert r.did.count(f"{WRAP} App") == (0 if went else 1)
            assert r.did.count(f"{FOLLOW} App") == 1
            assert d.rows[-1]["outcome"] == "delivered"


def test_pilots_halt_ends_the_wait_on_a_build_and_the_resume_waits_again():
    with door(ahead=("App",)) as d:
        def halted(loop, env, log):
            raise Halted("while it followed")
        d.r.commands[FOLLOW] = [halted]
        try:
            d.deliver()
        except Halted:
            pass
        else:
            raise AssertionError("the halt did not pass")
        assert d.rows[0]["pushed"] and d.rows[0]["outcome"] is None
        r = d.again()
        assert d.deliver() is False
        assert "push App" not in r.did
        assert [row["outcome"] for row in d.rows] == ["delivered"]


def test_a_run_stopped_with_one_repo_out_goes_on_at_the_next():
    """Killed on the way to the second push, or halted by Pilot at it: the
    resumed run makes that push before its Acceptance, and what the first
    came to stands."""
    for how, exits in (("killed", 130), ("halted", 7)):
        with door() as d, t.halt_file(d.app.parent) as halt:
            d.r.state.update(
                run_phase="delivery", tail=2, wrap_up=t.NO_WRAP_UP, review={
                    "runs": 1, "cycle": 1, "round": 0, "reviewed": ["1"],
                    "fix_phases": {}, "unfunded": [], "question": None})
            d.r.state["phases"]["1"]["executor_rounds"] = 1
            d.r._save_state()
            record, left = d.slice_dir / "state.json", []

            def killed(loop, record=record, left=left):
                left.append(record.read_text())
                raise KeyboardInterrupt

            def stops(loop, *_, how=how, halt=halt, killed=killed):
                if how == "halted":
                    halt.touch()
                else:
                    loop.gate_at[len(loop.delivery_gate_calls) + 1] = killed
                return 0
            r = d.again(commands={FOLLOW: [stops]})
            assert quiet(lambda r=r: t.run_to_exit(r)) == exits
            assert d.out(d.app) and not d.out(d.deploy)
            if how == "killed":     # nothing was written after it
                record.write_text(*left)
            halt.unlink(missing_ok=True)

            r = d.again([V["test_clean"]])
            assert quiet(lambda r=r: t.run_to_exit(r)) == 0
            assert d.out(d.deploy) and not r.script
            assert [step for step in r.did if not step.startswith("gate ")] \
                == ["push Deploy", f"{FOLLOW} Deploy", "test-agent"]


def test_pilots_halt_ends_a_follow_and_waits_for_a_check_and_a_push():
    """A `follow` only reads, for an hour and more, and is started again. A
    wrapper cut short may or may not have pushed."""
    config = "\n".join([
        t.rc(doc=False), "[devlock]", "take_origin = true", "[delivery]",
        'before = ["sh scripts/run.sh before"]',
        'push = "sh scripts/run.sh push"',
        'follow = "sh scripts/run.sh follow"']) + "\n"
    with door(config, loop=RealCommandsLoop, ahead=("App",)) as d, \
            t.halt_file(d.app.parent) as halt, patched(delivery, POLL_S=0.05):
        during, done = d.app.parent / "during", d.app.parent / "done"
        (d.app / "scripts").mkdir()
        ignored(d.app, "scripts/")
        (d.app / "scripts" / "run.sh").write_text(
            f'[ "$(cat {during})" != "$1" ] || touch {halt}\n'
            f'if [ "$1" = follow ] && [ -e {halt} ]; then sleep 5; fi\n'
            "sleep 0.2\n"
            '[ "$1" != push ] || git push -q origin main\n'
            f'echo "$1" >> {done}\n')
        for what, finished in (("before", ["before"]),
                               ("push", ["before", "push"]),
                               ("follow", ["before", "push"])):
            during.write_text(what)
            try:
                d.deliver()
            except Halted:
                pass
            else:
                raise AssertionError(f"no halt in {what}")
            assert done.read_text().split() == finished, what
            assert d.out(d.app) is ("push" in finished)
            halt.unlink()
            d.again()
        during.write_text("")
        assert d.deliver() is False
        assert done.read_text().split() == ["before", "push", "follow"]


def test_a_red_build_a_stop_cut_short_is_not_followed_again():
    """The build is over and its red known: the resume goes on with its road,
    on the runs that placed it."""
    with door(loop=BuildLoop, here=[[T1]], ahead=("App",),
              commands={FOLLOW: [lists_red(T1)]}) as d:
        def killed(*args):
            raise KeyboardInterrupt
        d.r._sweep_fixer_prompt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        r = d.again([fixer("clean", "in_slice", fixes())])
        quiet(r._finish_sweep_fixer)        # the resume's first work
        assert r.did == ["test-fixer"]
        assert d.deliver() is False
        assert "tests App" not in r.did and r.did.count("test-fixer") == 1
        assert [row["outcome"] for row in d.rows] == ["build_red", "delivered"]


# -- the commands themselves ---------------------------------------------------

class Bare:
    """What `execute` takes of a loop: Pilot's halt."""

    def __init__(self, halts=False):
        self.halts = halts

    def _halt_point(self, where):
        if self.halts:
            raise Halted(where)


def test_a_command_is_a_shells_with_its_output_and_its_exit_kept():
    with a_folder() as folder:
        log = folder / "out.log"
        assert delivery.execute(
            Bare(), 'echo "$DEV_PUSH_BRANCH in $(pwd)"; echo no >&2; exit 7',
            folder, {"DEV_PUSH_BRANCH": "main"}, log, None) == 7
        assert log.read_text() == f"main in {folder}\nno\n"


def test_a_command_is_ended_with_what_it_started():
    """At the driver's cap, at Pilot's halt where the command only waits, and
    after its own exit: a wrapper left behind would push on its own, one under
    `timeout` too, which leaves the process group of its shell."""
    for cmd, cap, halts, end in (
            ("timeout 60 sh -c 'sleep 0.8; touch late'", 0.2, False, None),
            ("(sleep 0.8; touch late) & sleep 5", 0.2, False, None),
            ("(sleep 0.8; touch late) & sleep 5", 60, True, "halted"),
            ("(sleep 0.8; touch late) & exit 0", 60, False, 0)):
        with a_folder() as folder, patched(
                delivery, COMMAND_TIMEOUT=cap, POLL_S=0.1):
            t0 = time.monotonic()
            try:
                came = delivery.execute(Bare(halts), cmd, folder, {},
                                        folder / "log", "in the wait")
            except Halted as e:
                came = "halted"
                assert e.where == "in the wait"
            assert came == end and time.monotonic() - t0 < 3
            time.sleep(1)
            assert not (folder / "late").exists(), cmd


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


def test_what_a_driver_killed_alone_left_running_is_ended_before_anything():
    """Its wrapper would push the main the resume is about to rebase."""
    with door(ahead=("App",)) as d, left_running(d.slice_dir) as left:
        quiet(d.r._finish_sweep_fixer)
        assert left.poll() is not None or left.wait(timeout=1)


def test_it_is_ended_before_the_resume_installs_anything():
    """It pushed while `kc project setup` ran, with nobody holding the lease
    (review of W4's fixes)."""
    with door() as d:
        did = []
        with patched(delivery, end_left=lambda loop: did.append("ended")), \
                patched(DoorLoop, _assert_tools=lambda self: did.append(
                    "tools"), _setup_targets=lambda self: did.append("setup")):
            assert d.runs([V["test_clean"]]) == 0
        assert did[:3] == ["ended", "tools", "setup"]


def test_a_wrapper_is_let_finish_over_a_halt():
    with a_folder() as folder, patched(delivery, POLL_S=0.05):
        assert delivery.execute(Bare(halts=True), "sleep 0.3; exit 4",
                                folder, {}, folder / "log", None) == 4


def test_a_start_that_pilots_halt_refuses_ends_what_was_left_running():
    """It exited before it looked, and a wrapper pushes under the halt too
    (review of the driver's next fixes). Nothing is written: the next start
    counts the killed driver's step up to the log's last line."""
    with door(ahead=("App",)) as d, t.halt_file(d.app.parent) as halt, \
            left_running(d.slice_dir) as left:
        d.r.log("the last line of the driver that was killed")
        d.r.state["run_phase"] = "delivery"
        d.r._save_state()
        d.r._slice_lock.release()
        halt.touch()
        before = [(d.slice_dir / name).read_bytes()
                  for name in ("log.txt", "state.json")]
        assert d.runs([]) == 7
        assert left.poll() is not None or left.wait(timeout=1)
        assert (d.slice_dir / "log.txt").read_bytes() == before[0]


def test_nothing_of_this_suite_ends_what_it_did_not_start():
    """Each real run of the module stands inside the other suite's fence: the
    containers of a pod share its processes."""
    other = subprocess.Popen(["sleep", "30"], cwd="/", start_new_session=True)
    try:
        stat = project_command._stat(other.pid)
        proc = project_command.Process(
            other.pid, int(stat[4]), int(stat[6]), int(stat[22]), None)
        for fenced in (door, a_folder):
            try:
                with fenced():
                    project_command._send(proc, project_command.signal.SIGTERM)
            except AssertionError as e:
                assert "did not start" in str(e)
            else:
                raise AssertionError("it was let through")
            time.sleep(0.05)
            assert other.poll() is None
    finally:
        other.kill()
        other.wait()


class RealCommandsLoop(DoorLoop):
    """DoorLoop that runs the project's commands."""

    _delivery_exec = t.RunLoop._delivery_exec


def test_a_projects_own_scripts_deliver_both_repos():
    """The three commands as a project writes them, a sibling's entry reaching
    the primary's scripts: a scan of the range, a wrapper whose exit says
    nothing of its push, and one that follows the commit it is given."""
    config = "\n".join([
        t.rc(doc=False), "[devlock]", "take_origin = true", "[delivery]",
        'before = ["sh scripts/scan.sh"]', 'push = "sh scripts/push.sh"',
        'follow = "sh scripts/follow.sh"', "[[delivery.repos]]",
        'path = "../Deploy"',
        'before = ["sh $DEV_PROJECT_ROOT/scripts/scan.sh"]',
        'follow = "sh $DEV_PROJECT_ROOT/scripts/follow.sh"']) + "\n"
    scripts = {
        "scan.sh": 'git log --format=%s "$DEV_PUSH_RANGE" '
                   '> "$DEV_DELIVERY_DIR/read"\n',
        "push.sh": 'git push -q origin "$DEV_PUSH_BRANCH"\nexit 3\n',
        "follow.sh": 'git fetch -q && test "$(git rev-parse '
                     '"origin/$DEV_PUSH_BRANCH")" = "$DEV_PUSH_COMMIT"\n'}
    with door(config, loop=RealCommandsLoop) as d:
        ignored(d.app, "scripts/")
        for name, text in scripts.items():
            (d.app / "scripts").mkdir(exist_ok=True)
            (d.app / "scripts" / name).write_text(text)
        assert d.deliver() is False, d.rounds
        assert [(row["pushed"], row["outcome"]) for row in d.rows] == [
            (True, "delivered")] * 2
        assert d.rows[0]["push"]["exit"] == 3 and d.rows[1]["push"] is None
        assert d.out(d.app) and d.out(d.deploy)
        for name in ("App", "Deploy"):
            assert (d.slice_dir / "delivery" / "r1" / f"{name}_before-1"
                    / "read").read_text() == "local: src/slice.py\n"


# -- the plan's order ----------------------------------------------------------

def test_the_order_is_read_from_its_section_alone():
    text = ("# Plan\n\n## Push order\n\n<!-- - ../Not — a comment -->\n"
            "Prose is fine.\n- `../Deploy` — the key first\n* **app**\n"
            "- by hand — the first deploy\n\n## Not in scope\n\n- ../Other\n")
    assert delivery.parse_order(text) == (["../Deploy", "app"],
                                          "the first deploy", [])
    assert delivery.parse_order("# Plan\n\n- ../Deploy\n") == ([], None, [])


def test_a_bullet_that_is_no_row_of_the_order_is_an_error():
    text = ("## Push order\n\n- ../Deploy goes first\n- by hand\n- app\n"
            "- app — again\n- by hand — one\n- by hand — two\n")
    targets, by_hand, errors = delivery.parse_order(text)
    assert (targets, by_hand) == (["app"], "one")
    assert [e.split(":")[0] for e in errors] == [
        "line 3", "line 4", "line 6", "line 8"]


def test_an_item_of_another_kind_of_list_is_an_error():
    text = ("## Push order\n\n1. ../Deploy\n2) app — last\n+ app\n"
            "  10. by hand — the first deploy\n- root\n")
    targets, by_hand, errors = delivery.parse_order(text)
    assert (targets, by_hand) == (["root"], None)
    assert [e.split(":")[0] for e in errors] == [
        "line 3", "line 4", "line 5", "line 6"]
    assert "`1. ../Deploy` is no row" in errors[0]
    assert all("`- <target>`" in e for e in errors)
    # nor does a section of prose alone say it
    targets, _, [error] = delivery.parse_order(
        "## Push order\n\n<!-- one row a repo -->\n../Deploy, then app\n")
    assert not targets and error.startswith("line 4: the push order names no")
    assert delivery.parse_order("## Push order\n\n") == ([], None, [])


def test_a_number_that_opens_a_line_of_prose_is_no_item():
    text = ("## Push order\n\nThe chart was split in\n2026. It goes first, as "
            "in slice\n094. Its build takes\n1.5 hours, or\n2 with a roll.\n"
            "- ../Deploy\n")
    assert delivery.parse_order(text) == (["../Deploy"], None, [])


def test_the_headings_tail_and_a_comment_behind_a_row_change_nothing():
    """The order was by path then, with no word of it (review of the driver's
    next fixes)."""
    for head in ("## Push order:", "## Push order (chart first)",
                 "## **Push order**", "## push order — the chart first"):
        assert delivery.parse_order(
            f"{head}\n\n- ../Deploy <!-- its key -->\n- app \n") == (
            ["../Deploy", "app"], None, []), head
    # rows in a comment are none, wherever it begins
    assert delivery.parse_order(
        "## Push order\n\nThe chart first. <!-- it was:\n- app\n"
        "- ../Deploy\n-->\n- ../Deploy\n- app\n") == (
        ["../Deploy", "app"], None, [])


def test_a_delivery_by_hand_that_no_row_says_is_an_error():
    rows = "- ../Deploy\n- app\n"
    for text, line in (
            ("## Push order\n\nBy hand — the first deploy, in this order:\n\n"
             + rows, 3),
            (f"## Push order\n\n{rows}\nDelivered by hand.\n", 6),
            (f"## Push order: by hand\n\n{rows}", 1),
            ("## Push order\n\n- ../Deploy — by hand, the first deploy\n", 3)):
        _, by_hand, [error] = delivery.parse_order(text)
        assert by_hand is None and error.startswith(f"line {line}: "), error
        assert "`- by hand — <why>`" in error
    # said in a row of its own, or of something else under its row
    for text in ("By hand, since\n\n- by hand — the first deploy\n",
                 "- ../Deploy — its key is put there\n  by hand first\n- app\n"):
        assert not delivery.parse_order(f"## Push order\n\n{text}")[2]


def test_a_list_under_a_row_or_an_open_comment_is_an_error():
    """`app` went first, which was to wait for what stands under it."""
    targets, _, [error] = delivery.parse_order(
        "## Push order\n\n- app — once these are out:\n  - ../Deploy\n")
    assert targets == ["app"] and error.startswith("line 4: `- ../Deploy` is a "
                                                   "row under another row")
    # indented alike they are one list, and so are two with prose between
    for text in ("  - ../Deploy\n   - app\n", "- ../Deploy\n\nThen\n\n  - app\n"):
        assert delivery.parse_order(f"## Push order\n\n{text}") == (
            ["../Deploy", "app"], None, [])
    for end in ("", "\n## Phases\n\n<!-- one each -->\n"):
        targets, _, [error] = delivery.parse_order(
            f"## Push order\n\n<!-- the order\n- ../Deploy\n- app\n{end}")
        assert not targets and error.startswith("line 3: a comment")


def test_an_order_the_run_cannot_follow_is_a_plan_problem():
    with door() as d:
        for order, config, said in (
                ("- ../Nowhere", None, "is not an existing directory"),
                ("- app\n- root", None, "`root` is neither"),
                ("- app\n- /{app}", None, "is in it already"),
                ("- ../specs", None, "the driver pushes the spec repo"),
                ("- by hand — x", conf(test=False, table=False),
                 "has `test_phase` off")):
            (d.app / ".aiworkflowrc").write_text(config or conf())
            d.r._cfg = None
            text = "## Push order\n\n" + order.replace(
                "/{app}", str(d.app)) + "\n"
            errors = delivery.read_order(d.r, text).errors
            assert len(errors) == 1 and said in errors[0], (order, errors)
        # and the run stops on it, as on any other
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text() + "\n## Push order\n\n- ../Nowhere\n")
        try:
            quiet(d.r._load_plan)
        except Bailout as bail:
            assert bail.reason == "plan_doc" and "../Nowhere" in bail.details
        else:
            raise AssertionError("an order nobody can follow was let through")


def test_a_dry_run_holds_the_order_against_the_repos_the_phases_target():
    with door() as d:
        def problems(text, *roots):
            return delivery.order_problems(
                d.r, "## Push order\n\n" + text, list(roots))
        assert problems("- ../Deploy\n- app\n", d.app, d.deploy) == []
        # the primary is always the run's: the docs are written there
        assert problems("- ../Deploy\n- app\n", d.deploy) == []
        [left_out] = problems("- app\n", d.app, d.deploy)
        assert "leaves out" in left_out and str(d.deploy) in left_out
        [not_there] = problems("- ../Deploy\n- app\n", d.app)
        assert "no phase targets it" in not_there
        # held is not owed a place, and by hand alone gives no order
        assert problems("- app\n\n## Push holds\n\n- ../Deploy — his\n",
                        d.app, d.deploy) == []
        assert problems("- by hand — the first deploy\n",
                        d.app, d.deploy) == []


# -- a whole run ----------------------------------------------------------------

def whole_run(tmp, config, script, plan="", **kw):
    """A run from its first phase over the scripted loop's fake git, which
    counts what is merged and not pushed."""
    slice_dir, repo = t.make_slice(tmp, config=config)
    if plan:
        text = (slice_dir / "plan.md").read_text()
        (slice_dir / "plan.md").write_text(
            text.replace("## Phases\n", f"{plan}\n\n## Phases\n"))
    (Path(tmp) / "specs" / "scripts").mkdir(exist_ok=True)
    r = t.ScriptedLoop(slice_dir, script, repo_root=repo, **kw)
    r.fake_git.counts_landings = True
    return slice_dir, repo, r


ONE_REPO = conf(deploy=())


def test_a_run_the_driver_delivers_asks_the_test_agent_for_no_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"], V["test_clean"]])
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        assert t.pushes(r) == [(str(repo), "main")]
        [prompt] = prompts(r, "test-agent")
        said = t.flat(prompt)
        assert "The driver delivers this slice, so make no push" in said
        assert "what the push started is over, with nothing red" in said
        assert "has its base branch on origin" not in said
        assert "before this session the driver" not in said
        assert t.load_state(slice_dir)["run_phase"] == "done"


def test_a_finding_goes_out_in_a_round_of_its_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             t.append_phase("2", "The gap")),
            V["exec_done"], V["review_signoff"], V["test_clean"]])
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        assert t.pushes(r) == [(str(repo), "main")] * 2
        state = t.load_state(slice_dir)
        assert [rnd["outcome"] for rnd in state["delivery"]["rounds"]] == [
            "delivered"] * 2


def test_a_commit_the_test_agent_leaves_behind_a_delivery_goes_out_too():
    """Nothing the run made ends in the pod alone: another round takes it,
    with an acceptance round behind it."""
    def commits(loop):
        loop.fake_git.unpushed[str(loop.repo_root)] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            (*V["test_clean"], commits), V["test_clean"]])
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        assert t.pushes(r) == [(str(repo), "main")] * 2


def test_a_commit_a_resumed_test_round_leaves_goes_out_in_a_round_of_its_own():
    """That round is finished before the loop is entered, and the run could
    end on it."""
    def stopped(loop):
        loop.state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(loop.slice_dir / "test_phase_result_r1.json"),
            "session": "sess-stopped", "started_at": "t"}
        loop._save_state()
        raise KeyboardInterrupt

    def commits(loop):
        loop.fake_git.unpushed[str(loop.repo_root)] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"], (*V["test_clean"], stopped)])
        assert quiet(lambda: t.run_to_exit(r)) == 130
        r = t.ScriptedLoop(slice_dir, [(*V["test_clean"], commits),
                                       V["test_clean"]],
                           resume=True, repo_root=repo)
        r.fake_git.counts_landings = True
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        assert t.pushes(r) == [(str(repo), "main")]


def test_a_phase_added_at_the_last_moments_still_runs():
    """In the push check's nudge, and beside a delivery (review of W2's fixes,
    advisory 6): there before the session that would rule on it, in a project
    with `test_phase` off too."""
    late = t.append_phase("2", "Late")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, t.rc(doc=False), [
            V["exec_done"], V["review_signoff"], V["test_clean"],
            V["exec_done"], V["review_signoff"], V["test_clean"]])
        nudged = []

        def nudge(prompt, *args, **kw):
            if not nudged:
                late(r)
            nudged.append(prompt)
            r.fake_git.unpushed.clear()
        r._nudge = nudge
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        assert t.load_state(slice_dir)["phases"]["2"]["status"] == "merged"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(
            tmp, conf(test=False, deploy=()), [
                V["exec_done"], V["review_signoff"],
                V["exec_done"], V["review_signoff"], V["test_clean"]])
        r.commands[FOLLOW] = [lambda *_: late(r) or 0]
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        assert t.pushes(r) == [(str(repo), "main")] * 2


def test_with_no_test_phase_the_lease_is_let_go_for_what_a_finding_needs():
    """Delivery took it, and the phase, its review and the docs run for an
    hour and more."""
    held = []

    def looks(loop):
        held.append(loop.devlock.held)
    with door(conf(test=False), ahead=("App",)) as d:
        assert d.runs([
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             lambda loop: looks(loop) or t.append_phase("2", "It")(loop)),
            (*V["exec_done"], looks), (*V["review_signoff"], looks),
            V["test_clean"]]) == 0
        assert held == [True, False, False]


def test_behind_the_delivery_a_prd_ruling_holds_and_no_rebase_is_owed():
    """That pipeline is still the session's to run. What the driver took of
    origin went out with its push: the line on it speaks of a rebase of the
    session's own."""
    with door(plan="## Driver rulings\n\n- prd app — once dev verifies",
              ahead=("App",)) as d:
        t.pushed(d.app_far, "src/other.py", "other\n")
        assert d.runs([V["test_clean"]]) == 0
        [said] = map(t.flat, prompts(d.r, "test-agent"))
        assert "- app — once dev verifies" in said
        assert entries(d, "prd authorized by ruling: app")
        assert d.r.state["test_origin"] and "the rebase there" not in said


def test_a_red_build_after_the_phase_that_fixes_it_is_not_swept_again():
    """The phase has its review and its gate, and the next build is the second
    full run (the plan's §2.2 and R6)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            fixer("issues", "in_slice", target="app"),
            V["exec_done"], V["review_signoff"], V["test_clean"]],
            commands={FOLLOW: [lists_red()]})
        assert quiet(lambda: t.run_to_exit(r)) == 0 and not r.script
        state = t.load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert [rnd["outcome"] for rnd in state["delivery"]["rounds"]] == [
            "back", "delivered"]
        [writer] = [p for role, p in r.prompts if role == "code-writer"][1:]
        assert "for a red of Delivery r1's build of repo at" in t.flat(writer)
        assert "gates, pushes and builds the slice again" in t.flat(writer)


# -- its step in Pilot's list ---------------------------------------------------

def listed(d):
    """The run's list for Pilot as it stands before Delivery."""
    d.r.state["progress"] = pilot_progress.phase_steps(
        "1", "First phase", True) + [
        pilot_progress.finish_step([s], s["code"])[0]
        if s["code"] not in ("delivery", "acceptance") else s
        for s in run_tail.closing_steps(True)]
    d.r._save_state()
    return d


def shown(d, *names):
    """The steps of Delivery's list from `delivery` on: code, state, why, and
    whether its clock stands still."""
    steps = t.load_state(d.slice_dir)["progress"]
    return [(s["code"], s["state"], s.get("why"), "paused" in s)
            for s in steps if pilot_progress.split_code(s["code"])[1]
            in (names or ("delivery", "acceptance"))]


def test_a_round_is_a_step_and_says_what_it_follows():
    with door() as d:
        listed(d)
        d.r.commands[FOLLOW] = [lambda *_: d.steps.append(shown(d)) or 0,
                                2, 0, 0, 0]
        d.steps = []
        assert d.deliver() is False
        assert d.steps == [[("delivery", "active", None, False),
                            ("acceptance", "pending", None, False)]]
        # Deploy's rollout failed: a round after it is one more step
        assert d.rounds[-1]["outcome"] == "rollout_failed"
        delivery.tested(d.r)
        t.local_commit(d.app, "src/late.py")
        assert d.deliver() is False
        # and one behind a phase, which it names
        delivery.tested(d.r)
        d.r.state["phases"]["2"] = {"status": "merged", "target": t.PROJECT}
        t.local_commit(d.app, "src/fix.py")
        assert d.deliver() is False
        delivery.tested(d.r)
        t.local_commit(d.app, "src/behind.py")
        assert delivery.owes(d.r) and d.deliver() is False
        # over a stop at acceptance nothing was left to push
        assert d.deliver() is False
        assert shown(d, "delivery") == [
            ("delivery", "done", None, False),
            ("delivery-2", "done",
             "Goes over it again: the last rollout failed", False),
            ("delivery-3", "done", "Follows P2", False),
            ("delivery-4", "done", "Commits came in behind the last one",
             False),
            ("delivery-5", "done",
             "Goes over it again: the run stopped after the last one", False)]
        steps = t.load_state(d.slice_dir)["progress"]
        assert [s["label"] for s in steps][-6:] == [
            "Delivery", "Delivery 2", "Delivery 3", "Delivery 4",
            "Delivery 5", "Acceptance"]
        assert {s["kind"] for s in steps[-6:-1]} == {"delivery"}


def test_a_round_behind_a_red_build_says_so():
    with door(ahead=("App",)) as d:
        listed(d)
        d.r.commands[FOLLOW] = [lists_red()]
        d.r.script = [fixer("issues", "in_slice", target="app")]
        assert d.deliver() is True
        assert shown(d, "delivery") == [("delivery", "done", None, False)]
        d.merges("2", d.app)
        assert d.deliver() is False
        assert shown(d, "delivery")[-1] == (
            "delivery-2", "done",
            "Follows P2: the build's red has a phase", False)


def test_the_full_run_for_origins_commits_has_the_clock_while_it_runs():
    """Its own step inside Delivery's, whose clock stands still meanwhile and
    goes on after it."""
    with door(ahead=("App",)) as d:
        listed(d)
        t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
        seen, run = [], d.r._run_sweep_cmd

        def sweeps(*args, **kw):
            seen.append(shown(d, "sweep", "delivery"))
            return run(*args, **kw)
        d.r._run_sweep_cmd = sweeps
        after = []
        d.r.commands[FOLLOW] = [lambda *_: after.append(shown(d)[0]) or 0]
        assert d.deliver() is False and d.out(d.app)
        assert seen[0] == [("sweep", "done", None, False),
                           ("delivery", "active", None, True),
                           ("sweep-2", "active", seen[0][2][2], False)]
        assert "Origin was taken in App" in seen[0][2][2]
        assert after == [("delivery", "active", None, False)]
        assert shown(d, "sweep", "delivery")[1:] == [
            ("delivery", "done", None, False),
            ("sweep-2", "done", seen[0][2][2], False)]


def test_a_stop_leaves_the_rounds_step_and_the_resume_takes_it_up():
    """At Pilot's halt in a follow, and in the full run made for origin's
    commits, with the round's clock standing still."""
    for inside in ("follow", "full run"):
        with door(ahead=("App",)) as d:
            listed(d)

            def halts(*_, **kw):
                raise Halted("the test stops it")
            if inside == "follow":
                d.r.commands[FOLLOW] = [halts]
            else:
                t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
                d.r._run_sweep_cmd = halts
            with contextlib.suppress(Halted):
                d.deliver()
            assert shown(d, "delivery") == [
                ("delivery", "active", None, inside == "full run")], inside
            d.again()
            assert d.deliver() is False and d.out(d.app)
            assert shown(d, "delivery") == [
                ("delivery", "done", None, False)], inside


def test_no_text_of_a_run_is_read_as_a_full_test_run():
    """A red of Delivery's is named by the run it is of, everywhere."""
    assert red_run.run_said(3) == "full test run r3"
    assert red_run.run_said("Delivery r2's gate") == "Delivery r2's gate"
    row = {"repo": "/work/App", "component": None, "verb": "test"}
    assert red_run.suite(row) == "App"
    assert red_run.command(row) == "kc project test"


def test_a_ruling_that_accepts_a_red_build_has_none_started():
    """The resume went over the same commit, found it red still, and pushed an
    empty one to have it built: the answer to another question."""
    with door(loop=BuildLoop, here=[[T1]], there=[[T1]], ahead=("App",),
                script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red(T1)]}) as x:
        x.stops("delivery_red")
        plan = x.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Driver rulings\n\n- accept app test — go on\n\n"
                           "## Phases\n"))
        x.again(here=[[T1]], commands={FOLLOW: [lists_red(T1)]})
        assert x.deliver() is False
        assert "push App" not in steps(x)
        assert [row["outcome"] for row in x.rows] == ["build_red",
                                                      "red_accepted"]


def test_a_red_build_is_not_built_again_behind_a_stop_on_something_else():
    """The driver was killed before the question on it was on record, and the
    next one stopped on a command that could not tell. That stop is no question
    on the build, and what resumes it no answer."""
    with door(loop=BuildLoop, here=[[]], ahead=("App",),
                script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red(T1)]}) as x:
        dies_unasked("asks")(x.r)
        with contextlib.suppress(KeyboardInterrupt, Bailout):
            x.deliver()
        x.again(commands={FOLLOW: [4, 4]})
        x.stops("blocked", question=False)
        x.again(here=[[]], commands={FOLLOW: [lists_red(T1)]})
        x.stops("delivery_red")
        assert "push App" not in steps(x)


def test_what_a_failed_rollout_holds_back_waits_out_a_round_that_went_back():
    """Nobody has looked at the rollout. An answer to it is committed, whose gate
    is red and has its phase: the round after that one sent Deploy out."""
    with door() as x:
        site = third(x)
        x.r.commands[FOLLOW] = [2]
        assert x.deliver() is False
        t.local_commit(site, "src/answer.py")
        with patched(delivery, _gate=lambda *a: delivery.PHASES):
            assert x.deliver() is True
        x.merges("9", site, "src/fix9.py")
        x.r.did.clear()
        x.r.commands[FOLLOW] = [2]
        assert x.deliver() is False
        assert steps(x) == ["push Site", f"{FOLLOW} App"]
        assert not x.out(x.deploy)


def test_a_page_of_an_earlier_run_of_the_docs_goes_out_of_a_shared_repo():
    """A phase came behind it, and the docs of that one had nothing to say
    there: taken for another session's, it was never pushed, and the run ended
    clean."""
    with door(ahead=("App",)) as x:
        x.r._is_shared = lambda root: Path(root) == x.deploy
        page = t.local_commit(x.deploy, "docs/slice.md")
        x.r.state["doc_phase"] = {"commits": [], "earlier": [
            {"commits": [{"repo": str(x.deploy), "sha": page}]}]}
        assert x.deliver() is False
        assert x.r._all_out() and x.out(x.deploy)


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
