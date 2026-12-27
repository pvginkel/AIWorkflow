"""The fixes pass on its way through Delivery: a slice whose run is over, run one
process at a time, the loop that holds the driver to what is so of every pass,
and what a session, a test-fixer and a person do in one. Stdlib only.
"""

import contextlib
import json
import sys
import tempfile
from pathlib import Path

import asks
import close_out_store
import fixes_take_up
import kc_environment
import loop_git
import testkit_delivery
from testkit_delivery import SCAN, BuildLoop, fixer, fixes, quiet
from testkit_driver import patched
from testkit_fixes import (
    FIXES,
    FIXES_DONE,
    doing,
    entry_in,
    fix_in,
    fixes_to_exit,
    fixes_world,
    reports,
    ruled_fix,
)
from testkit_git import commit_file, plain_git, pushed, sh
from testkit_loop import wait
from testkit_project_command import fence
from testkit_slice import flat, load_state

APP, SIB = "repo", "Sibling"

AGAIN, GO, LEAVE = "Build it again", "Go on", "Leave the fixes out"


def conf(app=("follow",), sib=("follow",), **kw):
    return testkit_delivery.conf(app=app, deploy=sib, **kw).replace("../Deploy", f"../{SIB}")


class Killed(BaseException):
    """The driver killed alone, as `kill -9` does it: nothing it would do on
    its way out is done."""


class PassLoop(BuildLoop):
    """BuildLoop for the fixes pass. `without` has, per run of a red command on
    the commit the fixes stand on, whether it is green there (green once
    spent). It holds the driver to what is so of every pass whatever the test:
    `broken` names a push of a commit no gate let through, or of a range that
    the project's check did not pass, a push made or followed without the
    lease, and a session or a gate in a repo that was last set up on another
    tree than the one it works on."""

    gate_cmd = "kc project test --project app"

    def __init__(self, *args, without=(), **kw):
        super().__init__(*args, **kw)
        self.without, self.ran_without = list(without), []
        self.gated, self.checked, self.broken = set(), set(), []
        self.installed = {}     # repo -> the tree it was last set up on

    def _setup_exec(self, argv, cwd, log_file):
        self.installed[Path(cwd)] = loop_git.content_tree(cwd)
        return super()._setup_exec(argv, cwd, log_file)

    def _is_set_up(self, root, what):
        if (Path(root) / kc_environment.MANIFEST_REL).is_file() \
                and self.installed.get(Path(root).resolve()) \
                != loop_git.content_tree(root):
            self.broken.append(f"{what} in {root}, set up on another tree")

    def _wrap_up_session(self, *args, **kw):
        for root in self.state["fixes"]["repos"]:
            self._is_set_up(root, "the session")
        return super()._wrap_up_session(*args, **kw)

    def _spawn(self, role, prompt, cwd, *args, **kw):
        self._is_set_up(cwd, f"a {role}")
        return super()._spawn(role, prompt, cwd, *args, **kw)

    def _base_run(self, phase_id, target, sha, red, log_path, *args, **kw):
        if phase_id != "without":
            return super()._base_run(phase_id, target, sha, red, log_path,
                                     *args, **kw)
        self.ran_without.append((Path(target.git_root).name, sha))
        Path(log_path).write_text("without the fixes\n")
        green = self.without.pop(0) if self.without else True
        return dict.fromkeys(red, "green" if green else "red")

    def _run_doc_gate(self, ds, *args, root=None, **kw):
        self._is_set_up(root, "a gate")
        green, log = super()._run_doc_gate(ds, *args, root=root, **kw)
        if not self._is_primary(root):      # as the real one's row names it
            self.state["history"][-1]["repo"] = str(root)
        if green:
            self.gated.add((str(root), sh(root, "rev-parse", "HEAD")))
        return green, log

    def _has_lease(self, what):
        if self.devlock.configured and not self.devlock.held:
            self.broken.append(f"{what} without the lease")

    def _delivery_exec(self, cmd, cwd, env, log_path, halt_where):
        if cmd != SCAN:
            self._has_lease(f"{cmd} {cwd}")
        code = super()._delivery_exec(cmd, cwd, env, log_path, halt_where)
        if cmd == SCAN and code == 0:
            self.checked.add((str(cwd), env["DEV_PUSH_RANGE"]))
        return code

    def _git_attempt(self, *args, root):
        if args[0] == "push":
            self._has_lease(f"the push of {root}")
            at = str(root), args[2].partition(":")[0]
            if at not in self.gated:
                self.broken.append(f"{at} pushed with no gate over it")
            over = f"{sh(root, 'rev-parse', 'origin/main')}..{at[1]}"
            if self.cfg.delivery_for(root).before \
                    and (at[0], over) not in self.checked:
                self.broken.append(f"{over} of {root} pushed past the check")
        return super()._git_attempt(*args, root=root)

    def _record_exit(self, code, extra=None):
        if not isinstance(sys.exception(), Killed):
            super()._record_exit(code, extra)


class Pass:
    """A slice whose run is over and whose close-out is answered: `fixes` maps
    each entry ruled `fix now`, in order, to the repo its fix goes in, and the
    session commits each one there. `plan` is what plan.md says beside its
    phases, and `plant`, given the slice's folder, enters what the report holds
    beside them. `run` is the pass's command, a process of its own each time."""

    def __init__(self, tmp, config=None, fixes=(("B1", APP),), plan="",
                 plant=None, **kw):
        self.fixes, self.kw = dict(fixes), kw

        def planted(w):
            for eid, repo in fixes:
                assert ruled_fix(w.slice_dir, f"{eid} reads wrong",
                                 repo=repo) == eid
            if plant is not None:
                plant(w.slice_dir)
            (w.repo / ".aiworkflowrc").write_text(
                conf() if config is None else config)
            sh(w.repo, "commit", "-q", "--allow-empty", "-am",
               "the project's delivery")
            sh(w.repo, "push", "-q")

        self.w = fixes_world(tmp, plant=planted, sibling=True,
                             holds=f"\n{plan}\n" if plan else "")
        self.slice_dir = self.w.slice_dir
        self.repos = {APP: self.w.repo, SIB: self.w.sib}
        (self.w.specs / "scripts").mkdir(exist_ok=True)
        self.start = {name: self.head(name) for name in self.repos}
        self.plan = (self.slice_dir / "plan.md").read_text()
        self.r = None
        self.made = []      # what the session reports of a tree others share

    # -- git ---------------------------------------------------------------

    def head(self, repo, ref="main"):
        return sh(self.repos[repo], "rev-parse", ref)

    def out(self, repo):
        """The subjects of what origin has of the repo since the pass began."""
        root = self.repos[repo]
        sh(root, "fetch", "-q", "origin")
        return self.subjects(repo, "origin/main")

    def subjects(self, repo, ref="main"):
        return sh(self.repos[repo], "log", "--reverse", "--format=%s",
                  f"{self.start[repo]}..{ref}").splitlines()

    def far(self, repo):
        """Another clone of the repo's origin, to push from as others do."""
        path = self.w.specs.parent / "far" / repo
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            sh(path.parent, "clone", "-q",
               sh(self.repos[repo], "remote", "get-url", "origin"), str(path))
        sh(path, "pull", "-q")
        return path

    def moves(self, repo, path="theirs.txt", text="x\n", tips=None):
        """A call that has origin gain a commit of somebody else's, for a
        session's effect, a gate or a command: it answers 0."""
        def call(*_):
            tip = pushed(self.far(repo), path, text)
            if tips is not None:
                tips.append(tip)
            return 0
        return call

    def waits_on_its_branch(self, repo, *subjects):
        """Whether what is not on origin yet is off the base, which nothing of
        the pass is on, and on the pass's own branch: so it is at every stop."""
        assert self.kept_on_its_branch(repo, *subjects)
        assert self.out(repo) == []
        return True

    @contextlib.contextmanager
    def by_hand(self, repo):
        """What a person does on the pass's branch over a stop: its checkout,
        back on the base after."""
        root = self.repos[repo]
        sh(root, "checkout", "-q", FIXES)
        yield root
        sh(root, "checkout", "-q", "main")

    def kept_on_its_branch(self, repo, *subjects, at=None):
        """Whether what was left out is off the base, which stands at `at`, or
        where it stood before the pass, and on the pass's own branch."""
        root = self.repos[repo]
        assert self.head(repo) == (at or self.start[repo])
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        assert not sh(root, "status", "--porcelain")
        branch = self.subjects(repo, FIXES)
        assert [s for s in branch if s in subjects] == list(subjects), branch
        return True

    # -- the pass ----------------------------------------------------------

    def session(self, *also):
        files = {APP: "a.txt", SIB: "chart.yaml"}
        return (reports(self.made), doing(
            *(fix_in(self.repos[repo], eid, files[repo])
              for eid, repo in self.fixes.items()), *also))

    def run(self, answer=None, also=(), wrap_ups=None, prep=None, **kw):
        """The pass's command to its exit code. The first run has the session,
        which does `also` behind its fixes; a later one takes the pass up and
        dispatches none, unless `wrap_ups` has one for it. `prep` is given the
        loop before it starts."""
        given = wrap_ups if wrap_ups is not None else (
            [self.session(*also)] if self.r is None else [])
        kw = {**self.kw, **kw}
        self.kw = {}
        self.r = PassLoop(self.slice_dir, kw.pop("script", ()),
                          repo_root=self.w.repo, wrap_ups=given, **kw)
        self.r.fixes_answer = answer
        if prep is not None:
            prep(self.r)
        try:
            return quiet(lambda: fixes_to_exit(self.r))
        finally:
            assert not self.r.broken, self.r.broken
            assert len(self.r.wrap_up_sessions) <= len(given)
            # the slice is over: nothing of the pass is a phase of it
            assert (self.slice_dir / "plan.md").read_text() == self.plan
            assert not self.state.get("red_phases")

    def at_rest(self):
        """What is so of every end and of every stop."""
        assert self.state["run_phase"] == "done"
        assert not self.r.devlock.held
        assert not self.r.script, "a test-fixer nobody asked for"

    def delivers(self, **kw):
        """The pass to its end: what became of each entry."""
        assert self.run(**kw) == 0, self.log()[-3000:]
        self.at_rest()
        assert self.fx["stage"] == "done"
        assert not (self.slice_dir / "bailout.json").exists()
        states = {}
        for eid, ent in self.fx["entries"].items():
            states[eid], entry = ent["state"], self.entry(eid)
            repo = self.fixes[eid]
            there = self.r.cfg.push and fix(eid) in self.out(repo)
            if ent["state"] == "landed":
                assert entry["ruling"]["did"].startswith("fixed in the fixes")
                if there:       # as origin has it, whatever rewrote it
                    assert ent["commit"] == entry["strike"]["commit"]
                    assert sh(self.repos[repo], "merge-base", ent["commit"],
                              "origin/main") == ent["commit"]
            else:
                assert not there, f"{eid} is carded, and origin has it"
                assert not entry["ruling"]["did"] and not entry.get("strike")
                assert entry["wrap_up"]["outcome"] == "card"
        return states

    def stops(self, code, reason, **kw):
        """The pass stops there, still in its delivery: its bailout.json."""
        assert self.run(**kw) == code, self.log()[-3000:]
        self.at_rest()
        assert self.bail["reason"] == reason, self.bail
        assert self.bail["question"] is (code == 4)
        assert self.fx["stage"] == "delivery"
        assert self.fx["stops"][-1]["reason"] == reason
        return self.bail

    def ends_at(self, code, **kw):
        """The pass cut short with no question and no error of its own."""
        assert self.run(**kw) == code, self.log()[-3000:]
        self.at_rest()
        assert self.fx["stage"] == "delivery"
        assert not (self.slice_dir / "bailout.json").exists()

    def killed(self, **kw):
        def unless(real):
            return lambda *args: (None if isinstance(sys.exception(), Killed)
                                  else real(*args))
        try:
            with patched(fixes_take_up, **{
                    name: unless(getattr(fixes_take_up, name))
                    for name in ("_stand_down",)}):
                self.run(**kw)
        except Killed:
            self.r.devlock.release(lambda *_: None)     # as its end does
            assert self.state.get("exit") is None
        else:
            raise AssertionError("it was not killed")

    def refused(self, answer):
        """The pass does not take `answer`: nothing it says is anywhere, and
        what is on disk is as it was."""
        def stands():
            return {path.relative_to(self.slice_dir): path.read_bytes()
                    for path in self.slice_dir.rglob("*") if path.is_file()}
        before, heads = stands(), {r: self.head(r) for r in self.repos}
        assert self.run(answer=answer) == 2
        assert not self.r.did and not self.r.wrap_up_sessions
        assert stands() == before
        assert {r: self.head(r) for r in self.repos} == heads

    # -- what it left ------------------------------------------------------

    @property
    def state(self):
        return load_state(self.slice_dir)

    @property
    def fx(self):
        return self.state["fixes"]

    @property
    def bail(self):
        return json.loads((self.slice_dir / "bailout.json").read_text())

    @property
    def ask(self):
        """The one ask of the stop's document."""
        [ask] = asks.load(self.bail["document"])["entries"]
        return ask

    @property
    def steps(self):
        """What the last process did, its gates left out."""
        return [step for step in self.r.did if not step.startswith("gate ")]

    @property
    def pushes(self):
        """Each push on record as (repo, whether it went out, how it ended)."""
        return [(Path(row["repo"]).name, row["pushed"], row["outcome"])
                for rnd in self.state["delivery"]["rounds"]
                for row in rnd["pushes"]]

    def entry(self, eid):
        return entry_in(self.slice_dir, eid)

    def did(self, eid):
        return self.entry(eid)["ruling"]["did"]

    def card(self, eid):
        """The body of the card an entry came back as."""
        return flat(" ".join(self.entry(eid)["restated"]["body"]))

    def entered(self):
        """The entries that came into the report since the pass began."""
        store = json.loads((self.slice_dir / "close-out.json").read_text())
        return [e for e in store["entries"] if e["id"] not in self.fx["known"]]

    def log(self):
        return (self.slice_dir / "log.txt").read_text()

    def lines(self):
        return wait(self.slice_dir)[1].splitlines()


@contextlib.contextmanager
def fixing(*args, **kw):
    with tempfile.TemporaryDirectory() as tmp, plain_git(), patched(
            loop_git, WORKTREE_ROOT=Path(tmp) / "worktrees"), \
            fence(Path(tmp).resolve()):
        yield Pass(tmp, *args, **kw)


def fix(eid):
    """The subject of the session's commit for `eid`."""
    return f"{eid}: the ruled change"


def labels(ask):
    return [option["label"] for option in ask["options"]]


def enters(headline="Production addresses stand in the commit", **kw):
    """A session's effect: an entry of its own in the report."""
    def effect(loop):
        given = {"section": "defect", "body": "`a.txt` holds two of them.",
                 "consequence": "a stranger reads where production is",
                 "provenance": "read — wrap-up", "by": "wrap-up", **kw}
        close_out_store.append_entry(
            loop if isinstance(loop, Path) else loop.slice_dir,
            headline=headline, labels={
                "trigger": "ordinary-condition", "impact": "broken",
                "signal": "silent", "fix": "design",
                "area": given.pop("area", "plain"),
                "repo": given.pop("repo", "repo")}, **given)
    return effect


def cut_short(*effects, by=KeyboardInterrupt):
    """The driver interrupted in a test-fixer's session, behind what that did,
    or gone `by` a kill: the session is on record as in flight, and its round
    has no row."""
    def prep(loop):
        def spawn(role, prompt, cwd, verdict_path, phase, round_, **_):
            loop.state["in_flight"] = {
                "role": role, "phase": phase, "round": round_,
                "session": "sess-cut", "verdict_path": str(verdict_path)}
            loop._save_state()
            for effect in effects:
                effect(loop)
            raise by
        loop._spawn = spawn
    return prep


# A fix in each, the sibling first in the order of their paths.
TWO = (("B1", SIB), ("B2", APP))
CHECKED = conf(app=("before", "follow"))


def page(p, eid="B1", told=True, path="design.md"):
    """A session's effect: a page of the spec repo for `eid`, which its verdict
    reports where it is `told`."""
    def effect(loop):
        sha = commit_file(p.w.specs, path, f"{eid} says ready\n", fix(eid))
        if told:
            p.made.append((p.w.specs, sha))
    return effect


def raises(what):
    def call(*_):
        raise what
    return call


def refuses(loop):
    real = loop._git_attempt
    loop._git_attempt = lambda *args, root: (
        (1, "remote: no") if args[0] == "push" else real(*args, root=root))


def mending(digits=40):
    """A test-fixer's round that commits, its verdict naming the commit by so
    much of its sha."""
    made = []

    def mends(loop):
        fixes()(loop)
        made.append({"repo": str(loop.repo_root), "sha": sh(
            loop.repo_root, "rev-parse", "HEAD")[:digits]})
    return fixer("clean", "in_slice", mends, commits=made)


def shares(p):
    """The sibling is a repo that sessions share: the pass commits on its base,
    and another session does too. What the pass's session does."""
    state = p.state
    state["shared_repos"] = [str(p.repos[SIB])]
    (p.slice_dir / "state.json").write_text(json.dumps(state))

    def session(loop):
        fix_in(p.repos[APP], "B2")(loop)
        p.made.append((p.repos[SIB], commit_file(
            p.repos[SIB], "chart.yaml", "new\n", fix("B1"))))
        commit_file(p.repos[SIB], "other.yaml", "o\n", "another session's")
    return [(reports(p.made), session)]


def holds_two(p, *files):
    """The pass at its hold with a fix of B1 and one of B2 in the one repo."""
    p.stops(4, "delivery_hold", wrap_ups=[(FIXES_DONE, doing(*(
        fix_in(p.repos[APP], eid, rel)
        for eid, rel in zip(("B1", "B2"), files, strict=True))))])
