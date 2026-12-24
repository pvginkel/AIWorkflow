#!/usr/bin/env python3
"""Tests for fixes_delivery — the fixes pass's delivery: what the operator ruled
`fix now`, gated, checked, pushed and followed by the driver, and what the pass
does at each place where that stops. Over the scripted loop of test_run_loop.py
and Delivery's own (test_delivery.py), in real git, each repo with a bare
origin; no session, no suite and none of a project's commands runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_delivery.py` or via pytest.
"""

import contextlib
import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import asks  # noqa: E402
import close_out  # noqa: E402
import delivery  # noqa: E402
import fixes_delivery  # noqa: E402
import test_delivery as d  # noqa: E402
import test_run_loop as t  # noqa: E402
from loop_errors import Bailout, Halted  # noqa: E402
from test_delivery import FOLLOW, SCAN, T1, WRAP, fixer, fixes, lists_red  # noqa: E402
from test_project_command import fence  # noqa: E402
from test_run_loop import patched, sh  # noqa: E402

APP, SIB = "repo", "Sibling"
# A fix in each, the sibling first in the order of their paths.
TWO = (("B1", SIB), ("B2", APP))
AGAIN, GO, LEAVE = "Build it again", "Go on", "Leave the fixes out"


def conf(app=("follow",), sib=("follow",), **kw):
    return d.conf(app=app, deploy=sib, **kw).replace("../Deploy", f"../{SIB}")


CHECKED = conf(app=("before", "follow"))
# Projects whose fixes nothing follows: a table that names no `follow`, no
# table, and one that says nothing of a delivery at all.
BARE = conf(app=("before",), sib=("before",)), conf(table=False), t.rc()


class Killed(BaseException):
    """The driver killed alone, as `kill -9` does it: nothing it would do on
    its way out is done."""


class PassLoop(d.BuildLoop):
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
        self.installed[Path(cwd)] = t.run_loop.content_tree(cwd)
        return super()._setup_exec(argv, cwd, log_file)

    def _is_set_up(self, root, what):
        if (Path(root) / t.run_loop.MANIFEST_REL).is_file() \
                and self.installed.get(Path(root).resolve()) \
                != t.run_loop.content_tree(root):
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
                assert t.ruled_fix(w.slice_dir, f"{eid} reads wrong",
                                   repo=repo) == eid
            if plant is not None:
                plant(w.slice_dir)
            (w.repo / ".aiworkflowrc").write_text(
                conf() if config is None else config)
            sh(w.repo, "commit", "-q", "--allow-empty", "-am",
               "the project's delivery")
            sh(w.repo, "push", "-q")

        self.w = t.fixes_world(tmp, plant=planted, sibling=True,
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
            tip = t.pushed(self.far(repo), path, text)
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
        sh(root, "checkout", "-q", t.FIXES)
        yield root
        sh(root, "checkout", "-q", "main")

    def kept_on_its_branch(self, repo, *subjects, at=None):
        """Whether what was left out is off the base, which stands at `at`, or
        where it stood before the pass, and on the pass's own branch."""
        root = self.repos[repo]
        assert self.head(repo) == (at or self.start[repo])
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        assert not sh(root, "status", "--porcelain")
        branch = self.subjects(repo, t.FIXES)
        assert [s for s in branch if s in subjects] == list(subjects), branch
        return True

    # -- the pass ----------------------------------------------------------

    def session(self, *also):
        files = {APP: "a.txt", SIB: "chart.yaml"}
        return (t.reports(self.made), t.doing(
            *(t.fix_in(self.repos[repo], eid, files[repo])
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
            return d.quiet(lambda: t.fixes_to_exit(self.r))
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
            with patched(fixes_delivery, **{
                    name: unless(getattr(fixes_delivery, name))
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
        return t.load_state(self.slice_dir)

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
        return t.entry_in(self.slice_dir, eid)

    def did(self, eid):
        return self.entry(eid)["ruling"]["did"]

    def card(self, eid):
        """The body of the card an entry came back as."""
        return t.flat(" ".join(self.entry(eid)["restated"]["body"]))

    def entered(self):
        """The entries that came into the report since the pass began."""
        store = json.loads((self.slice_dir / "close-out.json").read_text())
        return [e for e in store["entries"] if e["id"] not in self.fx["known"]]

    def log(self):
        return (self.slice_dir / "log.txt").read_text()

    def lines(self):
        return t.wait(self.slice_dir)[1].splitlines()


@contextlib.contextmanager
def fixing(*args, **kw):
    with tempfile.TemporaryDirectory() as tmp, t.plain_git(), patched(
            t.run_loop, WORKTREE_ROOT=Path(tmp) / "worktrees"), \
            fence(Path(tmp).resolve()):
        yield Pass(tmp, *args, **kw)


def fix(eid):
    """The subject of the session's commit for `eid`."""
    return f"{eid}: the ruled change"


def page(p, eid="B1", told=True, path="design.md"):
    """A session's effect: a page of the spec repo for `eid`, which its verdict
    reports where it is `told`."""
    def effect(loop):
        sha = t.commit_file(p.w.specs, path, f"{eid} says ready\n", fix(eid))
        if told:
            p.made.append((p.w.specs, sha))
    return effect


def labels(ask):
    return [option["label"] for option in ask["options"]]


def of_a_phase(ask):
    """Whether an option speaks of one: the fixes' branch is named as one."""
    return "phase" in json.dumps(ask["options"]).replace(t.FIXES, "")


def raises(what):
    def call(*_):
        raise what
    return call


def enters(headline="Production addresses stand in the commit", **kw):
    """A session's effect: an entry of its own in the report."""
    def effect(loop):
        given = {"section": "defect", "body": "`a.txt` holds two of them.",
                 "consequence": "a stranger reads where production is",
                 "provenance": "read — wrap-up", "by": "wrap-up", **kw}
        close_out.append_entry(
            loop if isinstance(loop, Path) else loop.slice_dir,
            headline=headline, labels={
                "trigger": "ordinary-condition", "impact": "broken",
                "signal": "silent", "fix": "design",
                "area": given.pop("area", "plain"),
                "repo": given.pop("repo", "repo")}, **given)
    return effect


# -- delivered -----------------------------------------------------------------

def test_the_fixes_are_gated_pushed_and_followed_repo_by_repo():
    with fixing(fixes=TWO) as p:
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {SIB}", f"{FOLLOW} {SIB}",
                           f"push {APP}", f"{FOLLOW} {APP}"]
        assert p.r.leased == [True] * 4
        for eid, repo in TWO:
            assert p.out(repo) == [fix(eid)]
            assert not sh(p.repos[repo], "branch", "--list", t.FIXES)
            assert p.entry(eid)["strike"]["commit"] == p.head(repo)
            did = p.did(eid)
            assert "the fixes pass's gate green over it (delivery_gate_r" in did
            assert "pushed, its build and its rollout followed to their end" \
                in did
        assert (p.fx["outcome"], p.fx["reason"]) == ("landed", None)
        assert p.lines()[1:] == [f"landed: B1 {p.head(SIB)}",
                                 f"landed: B2 {p.head(APP)}"]


def test_the_plans_order_is_the_order_the_fixes_go_out_in():
    with fixing(fixes=TWO, plan="## Push order\n\n- app — its image comes "
                                f"first\n- ../{SIB}") as p:
        p.delivers()
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}",
                           f"push {SIB}", f"{FOLLOW} {SIB}"]


def test_a_slice_delivered_by_hand_has_its_fixes_delivered_by_the_driver():
    with fixing(plan="## Push order\n\n- by hand — the stage's first deploy"
                ) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_project_that_names_no_command_to_follow_has_its_fixes_pushed():
    for config in BARE:
        with fixing(config) as p:
            assert p.delivers() == {"B1": "landed"}
            assert p.steps[-1] == f"push {APP}"
            assert p.out(APP) == [fix("B1")]
            assert p.pushes == [(APP, True, "pushed")]
            assert "pass's gate green over it (delivery_gate_r" in p.did("B1")
            assert p.did("B1").endswith(
                "pushed, with no command that follows what it starts")
            assert p.entry("B1")["strike"]["commit"] == p.head(APP)


def test_a_project_that_does_not_push_keeps_its_fixes_and_says_so():
    with fixing(conf(app=("before", "follow"), push=False)) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.r.did == [f"gate {APP}", f"{SCAN} {APP}"]
        assert p.out(APP) == [] and p.subjects(APP) == [fix("B1")]
        assert not sh(p.repos[APP], "branch", "--list", t.FIXES)
        did = p.did("B1")
        assert "gate green over it (delivery_gate_r" in did
        assert "not pushed" in did and "pushed, " not in did
        assert "not on its upstream, so no commit is recorded" in did
        assert not p.entry("B1")["strike"].get("commit")


def test_a_repo_the_plan_holds_is_neither_branched_nor_pushed():
    with fixing(plan=f"## Push holds\n\n- ../{SIB} — the operator's") as p:
        held = t.local_commit(p.repos[SIB], "kept.yaml")
        branches = []
        assert p.delivers(also=[lambda _: branches.append(
            sh(p.repos[SIB], "branch", "--list", t.FIXES))]) == {"B1": "landed"}
        assert branches == [""] and str(p.repos[SIB]) not in p.fx["repos"]
        assert f"gate {SIB}" not in p.r.did and p.out(SIB) == []
        assert p.head(SIB) == held


def test_a_fix_in_the_spec_repo_alone_makes_no_round():
    with fixing() as p:
        assert p.delivers(wrap_ups=[(t.reports(p.made), page(p))]) == {
            "B1": "landed"}
        assert not p.r.did and not p.state["delivery"]["rounds"]
        assert p.fx["entries"]["B1"]["commit"] == p.made[0][1]
        assert "no gate of the fixes pass covers the spec repo" in p.did("B1")
        for repo in (APP, SIB):
            assert p.head(repo) == p.start[repo]
            assert not sh(p.repos[repo], "branch", "--list", t.FIXES)


def test_a_repo_ahead_of_its_origin_with_nothing_of_the_pass_is_left_alone():
    """Another repo of the run that another session committed in: what stands
    there is that session's to gate and to push."""
    with fixing() as p:
        theirs = t.local_commit(p.repos[SIB], "theirs.yaml")
        assert p.delivers() == {"B1": "landed"}
        assert not [step for step in p.r.did if SIB in step]
        assert p.out(SIB) == [] and p.head(SIB) == theirs
        assert p.pushes == [(APP, True, "delivered")]


def test_the_projects_wrapper_makes_the_push_and_origin_says_that_it_did():
    """It exits other than 0 after a push that went out."""
    with fixing(conf(app=("push", "follow")),
                commands={WRAP: [d.pushes(1)]}) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{WRAP} {APP}", f"{FOLLOW} {APP}"]
        assert p.out(APP) == [fix("B1")]


def test_what_the_push_command_found_comes_to_the_operator():
    """A run hands it to acceptance. The pass has none, so it was in the log
    alone (review of P1's last fixes)."""
    finds = d.says(10, "site: down for 94 s", does=d.pushes())

    def killed(*args):
        finds(*args)
        raise Killed

    config = conf(app=("push", "follow"))
    for ends, ended in ((finds, "ended with exit 10"),
                        (killed, "was cut off by a stop")):
        # over a stop behind it, and entered once
        with fixing(config, commands={WRAP: [ends], FOLLOW: [2]}) as p:
            if ends is killed:
                p.killed()
            p.stops(4, "rollout_failed", commands={WRAP: [ends], FOLLOW: [2]})
            assert p.delivers() == {"B1": "landed"}
            assert f"{WRAP} {APP}" not in p.r.did
            [entry] = [e for e in p.entered() if not e.get("strike")]
            assert entry["headline"].endswith(ended)
            assert close_out.route(entry)[0] == "operator:risk"
            assert "> site: down for 94 s" in entry["body"]
            assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()
    # one that found nothing, or that made no push
    for runs, code in (([d.says(0, does=d.pushes())], None), ([d.says(4)] * 3, 3)):
        with fixing(config, commands={WRAP: runs}) as p:
            if code:
                p.stops(3, "blocked")
            p.delivers(answer=("leave-out", "no") if code else None)
            assert not p.entered()


def test_a_first_table_that_origin_brings_is_the_passs_too():
    with fixing(conf(table=False)) as p:
        assert p.delivers(prep=lambda r: r.cfg, also=[
            p.moves(APP, ".aiworkflowrc", conf())]) == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


# -- origin moved --------------------------------------------------------------

def test_an_origin_that_moved_is_taken_in_and_the_fixes_gated_again_on_it():
    """In a project that has the driver take no origin too: its acceptance
    session does that, and the pass has none."""
    for config, gates in ((conf(), 1), (conf(), 2), (
            conf(take=False, lease=False, table=False), 2)):
        with fixing(config) as p:
            theirs, made = [], []
            comes = p.moves(APP, tips=theirs)
            # before the first gate, or as it runs, which makes one more
            given = ({"also": [comes]} if gates == 1 else {"prep":
                     lambda r, comes=comes: r.gate_at.update({1: comes})})
            given.setdefault("also", []).append(
                lambda _, p=p, made=made: made.append(p.head(APP, t.FIXES)))
            assert p.delivers(**given) == {"B1": "landed"}
            now = p.head(APP)
            assert p.head(APP, "main~1") == theirs[0] and now != made[0]
            assert p.out(APP) == ["elsewhere: theirs.txt", fix("B1")]
            assert ((str(p.repos[APP]), made[0]) in p.r.gated) is (gates == 2)
            assert (str(p.repos[APP]), now) in p.r.gated
            assert p.fx["entries"]["B1"]["commit"] == now
            assert p.entry("B1")["strike"]["commit"] == now
            assert now[:12] in p.did("B1")


def test_what_the_first_repos_build_commits_in_the_next_is_taken_in():
    """A green build of the app pins its image in the deploy repo, whose push
    was rejected until that commit is in."""
    with fixing(fixes=TWO) as p:
        assert p.delivers(commands={FOLLOW: [p.moves(APP, "pins.yaml")]}) == {
            "B1": "landed", "B2": "landed"}
        assert p.out(APP) == ["elsewhere: pins.yaml", fix("B2")]
        assert p.fx["entries"]["B2"]["commit"] == p.head(APP)
        assert [step for step in p.steps if step.startswith("push")] == [
            f"push {SIB}", f"push {APP}"]


def setups(p):
    """How often the last process ran `kc project setup`, per repo."""
    ran = [cwd.name for _, cwd, _ in p.r.setup_runs]
    return {name: ran.count(name) for name in (APP, SIB)}


def test_a_session_and_a_gate_find_their_repo_set_up_on_what_is_checked_out():
    """PassLoop holds each of these to it. An install of another tree reads as
    a red of the fixes' (PilotApp's slices 057 and 069)."""
    # origin has a new lock file since the run ended
    with fixing() as p:
        p.moves(APP, "lock")()
        assert p.delivers() == {"B1": "landed"}
        assert setups(p) == {APP: 2, SIB: 1}    # for the session, for the gate
    # it comes while the session works, and the pass is taken up again
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", also=[p.moves(APP, "lock")])
        assert setups(p) == {APP: 2, SIB: 1}    # once for both, origin's and the fix
        assert p.delivers() == {"B1": "landed"}
        assert setups(p) == {APP: 1, SIB: 1}    # nothing changed there since
    # in the middle of the test-fixer's round, whose session is taken up again
    with fixing(delivery_gates=[False] * 2) as p:
        p.ends_at(130, prep=cut_short())
        assert p.delivers(script=[fixer("clean", effect=fixes())]) == {
            "B1": "landed"}
        assert setups(p) == {APP: 2, SIB: 1}    # for that session, for the gate


def test_a_pass_cut_short_as_it_sets_a_repo_up_for_its_session_starts_over():
    """Its branches are cut by then, and nothing is on them."""
    for cut in (KeyboardInterrupt(), Killed()):
        with fixing(fixes=TWO) as p:
            given = {"wrap_ups": [], "setup_rcs": [0, cut]}
            if isinstance(cut, Killed):
                p.killed(**given)
            else:
                assert p.run(**given) == 130
            assert p.fx["stage"] == "cut" and not p.r.wrap_up_sessions
            assert p.delivers(wrap_ups=[p.session()]) == {
                "B1": "landed", "B2": "landed"}


def test_a_landings_commits_are_set_up_before_the_session():
    """They are picked onto the branch first, and may change what a repo
    installs."""
    with tempfile.TemporaryDirectory() as tmp, t.plain_git():
        w = t.left_out_world(tmp)
        eid = t.ruled_fix(w.slice_dir, "the footer")
        r = PassLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (t.FIXES_DONE, t.fix_in(w.repo, eid))])
        assert t.fixes_to_exit(r) == 0
        assert not r.broken and len(r.wrap_up_sessions) == 1
        assert {ent["state"] for ent in t.load_state(w.slice_dir)["fixes"][
            "entries"].values()} == {"landed"}


def test_an_origin_the_fixes_conflict_with_leaves_them_out():
    with fixing() as p:
        assert p.delivers(also=[p.moves(APP, "a.txt", "theirs\n")]) == {
            "B1": "carded"}
        assert not p.steps and p.out(APP) == ["elsewhere: a.txt"]
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "origin moved" in p.card("B1")


def test_a_base_with_commits_origin_lacks_at_the_cut_leaves_the_fixes_out():
    """They are not the pass's to push. What it took into another repo's base
    before it met them is taken out again."""
    with fixing(fixes=TWO) as p:
        own = t.local_commit(p.repos[APP], "own.txt")
        assert p.delivers() == {"B1": "carded", "B2": "carded"}
        assert not p.r.did and p.out(APP) == [] and p.out(SIB) == []
        assert p.kept_on_its_branch(SIB, fix("B1"))
        assert p.kept_on_its_branch(APP, fix("B2"), at=own)
        assert "held commits origin/main lacks" in p.card("B2")


# -- a red gate ----------------------------------------------------------------

def test_a_red_that_is_green_on_the_same_tree_is_nobodys():
    with fixing(delivery_gates=[False]) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.r.did[:2] == [f"gate {APP}"] * 2
        assert not p.r.ran_without and not p.r.spawned and not p.entered()


def test_a_red_that_is_there_without_the_fixes_holds_nothing_up():
    """It is entered once, whatever tree it is met on, and asks for its card:
    nobody reads the report again."""
    with fixing(delivery_gates=[False] * 4, without=[False] * 2) as p:
        theirs = []
        assert p.delivers(prep=lambda r: r.gate_at.update(
            {3: p.moves(APP, tips=theirs)})) == {"B1": "landed"}
        # met before origin's commit came in, and again on it
        assert p.r.ran_without == [(APP, p.start[APP]), (APP, theirs[0])]
        assert not p.r.spawned and p.out(APP)[-1] == fix("B1")
        [entry] = p.entered()
        assert entry["kind"] == "defect" and not entry.get("strike")
        assert entry["proposal"].startswith("card: ")
        assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()


def test_a_red_the_test_fixer_settles_goes_out_with_the_fixes():
    with fixing(delivery_gates=[False] * 2,
                script=[fixer("clean", "in_slice", fixes())]) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.r.ran_without == [(APP, p.start[APP])]
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
        assert p.fx["entries"]["B1"]["commit"] == p.head(APP, "main~1")
        assert p.r.did.index("test-fixer") < p.r.did.index(f"push {APP}")


def test_the_test_fixer_is_told_whose_the_red_is_and_what_becomes_of_it():
    """No phase of the slice made it, and none takes what the round leaves."""
    with fixing(delivery_gates=[False, False],
                script=[fixer("issues", "in_slice")]) as p:
        p.delivers()
        [said] = map(t.flat, d.prompts(p.r, "test-fixer"))
        assert said.startswith("The close-out of slice 074_test_slice is "
                               "answered, and its fixes pass has made")
        assert f"`{p.start[APP]}`, the commit of {t.FIXES} that the fixes " \
            "stand on" in said
        assert f"git diff {p.start[APP]}..{p.head(APP, t.FIXES)}" in said
        assert "leaves the fixes out" in said and "appends a phase" not in said
    with fixing(here=[[T1]], commands={FOLLOW: [lists_red(T1)]},
                script=[fixer("issues", "in_slice")]) as p:
        p.stops(4, "delivery_red")
        [said] = map(t.flat, d.prompts(p.r, "test-fixer"))
        assert "becomes a phase" not in said and "appends a phase" not in said
        assert "the commit before the slice" not in said


def test_a_red_the_test_fixer_leaves_leaves_the_fixes_out():
    with fixing(delivery_gates=[False] * 2,
                script=[fixer("issues", "in_slice",
                              summary="test_page wants the old word")]) as p:
        assert p.delivers() == {"B1": "carded"}
        assert not p.pushes and p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "test_page wants the old word" in p.card("B1")


def test_a_red_after_the_test_fixers_round_has_no_second_one():
    with fixing(delivery_gates=[False] * 4,
                script=[fixer("clean", "in_slice", fixes())]) as p:
        assert p.delivers() == {"B1": "carded"}
        assert p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"), "local: src/fix.py")


def test_a_red_lint_or_build_of_the_fixes_has_no_test_fixer():
    for verb in ("lint", "build"):
        with fixing(delivery_gates=[False] * 2) as p:
            assert p.delivers(prep=lambda r, verb=verb: setattr(
                r, "gate_cmd", f"kc project {verb} --project app")) == {
                    "B1": "carded"}
            assert not p.r.spawned and p.out(APP) == []
            assert p.kept_on_its_branch(APP, fix("B1"))
            assert f"kc project {verb}" in p.card("B1")


def test_a_gate_past_its_time_runs_once_more_and_then_leaves_them_out():
    with fixing(delivery_gates=["timeout"]) as p:
        assert p.delivers() == {"B1": "landed"}
    with fixing(delivery_gates=["timeout"] * 2) as p:
        assert p.delivers() == {"B1": "carded"}
        assert p.r.did == [f"gate {APP}"] * 2 and p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "timed out" in p.card("B1")


def test_a_red_in_the_second_repo_leaves_out_its_fixes_alone():
    """Red on what the first one's build committed there."""
    with fixing(fixes=TWO, script=[fixer("issues", "in_slice")]) as p:
        theirs = []

        def ends(loop, *_):
            p.moves(APP, "pins.yaml", tips=theirs)()
            # both green as they stood, then the second red on the new commit
            loop.delivery_gates[:] = [True] * 3 + [False] * 2
            return 0
        assert p.delivers(commands={FOLLOW: [ends]}) == {
            "B1": "landed", "B2": "carded"}
        assert p.pushes == [(SIB, True, "delivered")]
        assert p.out(SIB) == [fix("B1")] and p.head(SIB) != p.start[SIB]
        assert p.out(APP) == ["elsewhere: pins.yaml"]
        assert p.r.ran_without == [(APP, theirs[0])]
        assert p.kept_on_its_branch(APP, fix("B2"))
        assert p.fx["outcome"] == "partial"


def test_the_lease_is_let_go_while_a_red_of_the_gate_is_looked_into():
    """The second look runs the gate as long again."""
    held = []
    with fixing(delivery_gates=[True, False, False], without=[False]) as p:
        assert p.delivers(prep=lambda r: r.gate_at.update(dict.fromkeys(
            (1, 2, 3), lambda r: held.append(r.devlock.held)))) == {
                "B1": "landed"}
        assert held == [False, True, False]
        assert p.r.ran_without and p.r.leased == [True] * 2


# -- a check that holds the push -----------------------------------------------

def test_a_check_that_holds_the_push_stops_the_pass_until_it_passes():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.steps == [f"{SCAN} {APP}"] and p.out(APP) == []
        assert labels(p.ask) == ["Clear it", "Accept it", LEAVE]
        assert p.ask["options"][:2] == [delivery.CLEAR, delivery.ACCEPT]
        assert p.ask["recommend"] == "Clear it"
        # nobody but the check lets a push past it
        p.refused(("go-on", "it is nothing"))
        p.stops(4, "delivery_hold", commands={SCAN: [1]})
        assert p.steps == [f"{SCAN} {APP}"] and p.out(APP) == []
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{SCAN} {APP}", f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_commit_amended_over_the_hold_goes_out_and_is_the_one_recorded():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        held = p.head(APP, t.FIXES)
        with p.by_hand(APP) as root:
            (root / "a.txt").write_text("a\nwith nothing of production\n")
            sh(root, "commit", "-qa", "--amend", "--no-edit")
        cleared = p.head(APP, t.FIXES)
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == cleared != held
        assert p.fx["entries"]["B1"]["commit"] == cleared
        assert p.entry("B1")["strike"]["commit"] == cleared


def test_a_commit_taken_out_over_the_hold_is_recorded_as_none_that_landed():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers() == {"B1": "carded"}
        assert not p.pushes and p.out(APP) == []
        assert p.head(APP) == p.start[APP]
        assert "was taken out by hand in repo" in p.card("B1")
        assert p.lines()[1].startswith("carded: B1")


def test_one_of_two_commits_taken_out_over_the_hold_is_carded_alone():
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.out(APP) == [fix("B1")]
        assert "was taken out by hand in repo" in p.card("B2")


def test_a_fix_cannot_take_the_check_off_its_own_push():
    """The driver reads the table as it starts, so the second launch had none."""
    def unchecks(repo):
        def effect(loop):
            t.commit_file(repo, ".aiworkflowrc", conf(), "B1: the table, edited")
        return effect

    for fixes_in in (APP, SIB):
        with fixing(conf(app=("before", "follow"), sib=("before", "follow")),
                    fixes=(("B1", fixes_in),), commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold", also=[unchecks(p.repos[APP])]
                    if fixes_in == APP else [])
            if fixes_in == SIB:         # an edit nobody committed
                (p.repos[APP] / ".aiworkflowrc").write_text(conf())
            p.stops(4, "delivery_hold", commands={SCAN: [1]})
            assert p.out(fixes_in) == []


def test_leaving_the_fixes_out_at_the_hold_ends_the_pass():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "not worth it")) == {
            "B1": "carded"}
        assert not p.r.did and p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "not worth it" in p.card("B1")


# -- an entry owed before the push ---------------------------------------------

def test_an_entry_the_passs_session_owes_before_the_push_stops_it():
    for owes in ({"due": "push"}, {"area": "sensitive"}):
        with fixing() as p:
            p.stops(4, "owed_hold", also=[enters(**owes)])
            assert not p.steps and p.out(APP) == []
            [entry] = p.entered()
            assert p.ask["id"] == entry["id"]
            assert labels(p.ask) == [LEAVE, GO]
            assert p.ask["recommend"] == LEAVE
            # it holds until somebody clears it
            p.stops(4, "owed_hold")
            assert not p.steps
            close_out.add_note(p.slice_dir, entry["id"], "run-slice",
                               "The operator: they are public.", clears="push")
            assert p.delivers() == {"B1": "landed"}
            assert p.out(APP) == [fix("B1")]


def test_a_sensitive_entry_on_a_repo_no_phase_landed_in_stops_the_pass_too():
    """The run has the repo for a commit that a phase made beside its Target,
    and the pass pushes its fix there."""
    def plant(slice_dir):
        state = t.load_state(slice_dir)
        root = Path(state["phases"].pop("2")["landed"]["root"])
        sha = t.commit_file(root, "chart.yaml", "P1's\n", "P1: the chart")
        sh(root, "push", "-q")
        state["phases"]["1"]["outside_commits"] = [
            {"repo": str(root), "sha": sha}]
        (slice_dir / "state.json").write_text(json.dumps(state))

    for label in (SIB, f"../{SIB}"):
        with fixing(fixes=(("B1", SIB),), plant=plant) as p:
            p.stops(4, "owed_hold", also=[enters(area="sensitive", repo=label)])
            assert p.out(SIB) == [], label


def test_leaving_the_fixes_out_over_an_owed_entry_keeps_the_entry():
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(due="push")])
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"))
        [entry] = p.entered()
        assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()


def test_an_entry_from_before_the_pass_never_stops_it():
    """The operator was asked before the slice went out, or has answered the
    report, a sensitive one nobody ruled on included."""
    def plant(slice_dir):
        enters("An address stood there before", area="sensitive")(slice_dir)
        enters("Owed since the run", due="push")(slice_dir)
    with fixing(plant=plant) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.fx["known"] == ["B1", "B2", "B3"]
        assert p.lines()[1:] == [f"landed: B1 {p.head(APP)}"]


def test_an_action_the_session_owes_is_struck_once_its_check_holds():
    def owes(path):
        return enters("Put the key there", section="action", due="push",
                      check=f"file ../specs:{path}", proposal="Put it there.")
    with fixing() as p:
        assert p.delivers(also=[owes("design.md")]) == {"B1": "landed"}
        [entry] = p.entered()
        assert entry["strike"]["by"] == "the run loop"
        assert p.lines()[1:] == [f"landed: B1 {p.head(APP)}"]
    with fixing() as p:
        p.stops(4, "owed_hold", also=[owes("key.txt")])
        assert p.ask["kind"] == "action" and p.out(APP) == []
        (p.w.specs / "key.txt").write_text("k\n")
        assert p.delivers() == {"B1": "landed"}


def test_what_the_test_fixer_enters_is_held_against_the_push_too():
    with fixing(delivery_gates=[False] * 2, script=[fixer(
            "clean", "in_slice", t.doing(fixes(), enters(due="push")))]) as p:
        p.stops(4, "owed_hold")
        assert p.out(APP) == [] and not p.steps[1:]


# -- a red build ---------------------------------------------------------------

def test_a_red_build_the_test_fixer_settles_is_built_again_with_its_commit():
    with fixing(here=[[T1]], script=[fixer("clean", "in_slice", fixes())],
                commands={FOLLOW: [lists_red(T1)]}) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}", f"tests {APP}",
                           "test-fixer", f"push {APP}", f"{FOLLOW} {APP}"]
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
        assert p.pushes == [(APP, True, "build_red"), (APP, True, "delivered")]
        assert p.fx["entries"]["B1"]["commit"] == p.head(APP, "main~1")
        assert "followed to their end" in p.did("B1")


def test_a_red_build_nobody_settles_is_asked_about_and_makes_no_phase():
    """Another build is worth it where nothing is red here."""
    for here, tests, placed, recommend in (
            ([], (), "unplaced", AGAIN),
            ([[]], (T1,), "unplaced", AGAIN),
            ([[T1]], (T1,), "in_slice", GO)):
        with fixing(here=here, script=[fixer("issues", placed)],
                    commands={FOLLOW: [lists_red(*tests)]}) as p:
            p.stops(4, "delivery_red")
            assert p.out(APP) == [fix("B1")]
            assert labels(p.ask) == [AGAIN, GO], "nothing waits to be left out"
            assert p.ask["recommend"] == recommend
            assert not of_a_phase(p.ask)
            assert set(p.state["phases"]) == {"1", "2"}


def test_a_red_build_is_looked_at_again_before_another_is_started():
    red = {"script": [fixer("issues", "unplaced")],
           "commands": {FOLLOW: [lists_red()]}}
    with fixing(**red) as p:
        p.stops(4, "delivery_red")
        made = p.head(APP)
        # somebody had it built, or it was a race: green by now
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == made
        assert "followed to their end" in p.did("B1")
    with fixing(**red) as p:
        p.stops(4, "delivery_red")
        made = p.head(APP)
        assert p.delivers(commands={FOLLOW: [lists_red()]}) == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}", f"push {APP}", f"{FOLLOW} {APP}"]
        assert p.head(APP, "main~1") == made and len(p.out(APP)) == 2
        assert not sh(p.repos[APP], "diff", "--stat", made, "main")
        assert p.fx["entries"]["B1"]["commit"] == made
        assert "followed to their end" in p.did("B1")


def test_a_second_red_build_of_the_same_code_is_worth_no_third():
    red = {"script": [fixer("issues", "unplaced")]}
    with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
        p.stops(4, "delivery_red")
        assert p.ask["recommend"] == AGAIN
        p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()] * 2}, **red)
        assert p.ask["recommend"] == GO and labels(p.ask) == [AGAIN, GO]
        assert "second build of the same code" in t.flat(p.ask["body"])
        assert p.delivers(answer=("go-on", "card it")) == {"B1": "landed"}
        assert not p.steps
        assert "its build red, and gone on over" in p.did("B1")


def test_going_on_over_a_red_build_pushes_the_repo_behind_it():
    with fixing(fixes=TWO, script=[fixer("issues", "unplaced")],
                commands={FOLLOW: [lists_red()]}) as p:
        p.stops(4, "delivery_red")
        assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
        assert labels(p.ask) == [AGAIN, GO, LEAVE]
        assert not of_a_phase(p.ask)
        assert p.delivers(answer=("go-on", "I card the red")) == {
            "B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its build red, and gone on over at the operator's word" in \
            p.did("B1")
        assert "followed to their end" in p.did("B2")


# -- a failed rollout ----------------------------------------------------------

def test_a_failed_rollout_is_followed_again_and_the_next_repo_waits():
    """However often it is looked at, one event tells of it, and it is struck
    once the pass is over: the operator was asked."""
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        for look in range(3):
            p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
            assert p.steps == [f"push {SIB}"] * (not look) + [f"{FOLLOW} {SIB}"]
            assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
            assert labels(p.ask) == ["Look again", GO, LEAVE]
            assert p.ask["recommend"] == "Look again"
            [event] = p.entered()
            assert event["kind"] == "event" and not event.get("strike")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"{FOLLOW} {SIB}", f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its build and its rollout followed to their end" in p.did("B1")
        [event] = p.entered()
        assert event["strike"]["by"] == "the run loop"
        assert p.lines()[1:] == [f"landed: B1 {p.head(SIB)}",
                                 f"landed: B2 {p.head(APP)}"]


def test_a_rollout_of_the_runs_own_is_not_looked_at_again_by_the_pass():
    """The operator read of it in the report they answered, and a good end of
    the pass's own push in that repo would have had it asked about once more."""
    with fixing() as p:
        root, old = p.repos[APP], p.head(APP)
        state = p.state
        state["delivery"] = {
            "gate_runs": 0, "gates": {}, "unsettled": {}, "rounds": [{
                "round": 1, "started_at": "", "merged": 1, "accepted": [],
                "checks": [], "reds": [], "refused": {}, "why": None,
                "outcome": "rollout_failed", "pushes": [{
                    "repo": str(root), "base": "main", "pushed": True,
                    "from": None, "commit": old, "push": None,
                    "follow": {"cmd": FOLLOW, "exit": 2, "log": "", "dir": ""},
                    "outcome": "rollout_failed"}]}]}
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        p.delivers()
        followed = [env["DEV_PUSH_COMMIT"]
                    for cmd, _, env in p.r.command_calls if cmd == FOLLOW]
        assert followed == [p.head(APP)] and old not in followed


def test_going_on_over_a_failed_rollout_pushes_the_other_repo():
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        assert p.delivers(answer=("go-on", "the node is down")) == {
            "B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its build green and its rollout failed" in p.did("B1")
        assert "followed to their end" in p.did("B2")
        [event] = p.entered()
        assert "the node is down" in event["strike"]["reason"]
        assert p.state["delivery"]["rounds"][-1]["outcome"] == "rollout_failed"


def test_nothing_is_offered_to_be_left_out_once_every_repo_is_out():
    with fixing(commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        assert labels(p.ask) == ["Look again", GO]
        assert p.delivers(answer=("go-on", "fine")) == {"B1": "landed"}
        assert not p.steps
        assert "its rollout failed" in p.did("B1")


# -- an error outside the code -------------------------------------------------

def refuses(loop):
    real = loop._git_attempt
    loop._git_attempt = lambda *args, root: (
        (1, "remote: no") if args[0] == "push" else real(*args, root=root))


def test_a_push_that_is_refused_stops_the_pass_and_the_next_command_makes_it():
    with fixing() as p:
        assert "did not reach origin in 3 tries" in p.stops(
            3, "blocked", prep=refuses)["details"]
        assert p.waits_on_its_branch(APP, fix("B1"))
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_command_that_cannot_tell_is_run_again_and_nothing_is_pushed_twice():
    with fixing(commands={FOLLOW: [3, 3]}) as p:
        p.stops(3, "blocked")
        assert p.steps == [f"push {APP}"] + [f"{FOLLOW} {APP}"] * 2
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert p.pushes == [(APP, True, "delivered")]


def test_the_stop_of_a_command_that_cannot_tell_quotes_its_last_words():
    with fixing(commands={FOLLOW: [d.says(3, "start the build by hand")] * 2}
                ) as p:
        assert p.stops(3, "blocked")["details"].endswith(
            "\n\n> start the build by hand")


def test_a_start_that_pilots_halt_refuses_ends_what_the_pass_had_left():
    with fixing(commands={FOLLOW: [3, 3]}) as p, tempfile.TemporaryDirectory(
            ) as tmp:
        p.stops(3, "blocked")
        halt = Path(tmp) / "halt"
        halt.write_text("")
        with patched(t.run_loop, HALT_FILE=halt), d.left_running(
                p.slice_dir) as left:
            before = p.log()
            assert p.run() == 7 and not p.r.did
            assert left.poll() is not None or left.wait(timeout=1)
            assert p.log() == before


def test_a_test_fixer_that_is_blocked_stops_the_pass():
    """Something outside the tree. Once it is put right the red has its round
    again, or is gone."""
    red = {"delivery_gates": [False] * 2, "script": [fixer("blocked")]}
    with fixing(**red) as p:
        p.stops(3, "blocked")
        assert p.waits_on_its_branch(APP, fix("B1"))
        assert p.delivers() == {"B1": "landed"}
    with fixing(**red) as p:
        p.stops(3, "blocked")
        assert p.delivers(
            delivery_gates=[False] * 2,
            script=[fixer("clean", "in_slice", fixes())]) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
    # and on a red build
    with fixing(commands={FOLLOW: [lists_red()]}, script=[fixer("blocked")]
                ) as p:
        p.stops(3, "blocked")
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]


def test_a_lease_that_does_not_come_free_stops_the_pass():
    with fixing() as p:
        p.stops(3, "devlock_timeout", prep=lambda r: setattr(
            r, "_acquire_devlock",
            raises(Bailout("devlock_timeout", details="held for an hour"))))
        assert not p.steps and p.out(APP) == []
        assert p.delivers() == {"B1": "landed"}


def test_the_halt_and_an_interrupt_leave_the_pass_to_its_own_command():
    for cut, code in ((Halted("while the build ran"), 7),
                      (KeyboardInterrupt(), 130)):
        with fixing(fixes=TWO, commands={FOLLOW: [raises(cut)]}) as p:
            p.ends_at(code)
            assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
            assert p.delivers() == {"B1": "landed", "B2": "landed"}
            assert p.steps == [f"{FOLLOW} {SIB}",
                               f"push {APP}", f"{FOLLOW} {APP}"]


def test_pilots_halt_before_the_push_keeps_everything_here():
    with fixing() as p, tempfile.TemporaryDirectory() as tmp:
        halt = Path(tmp) / "halt"
        with patched(t.run_loop, HALT_FILE=halt):
            p.ends_at(7, prep=lambda r: r.gate_at.update(
                {1: lambda _: halt.write_text("")}))
            assert p.waits_on_its_branch(APP, fix("B1"))
            assert p.run() == 7 and not p.r.did, "the halt holds"
            halt.unlink()
            assert p.delivers() == {"B1": "landed"}


# -- the operator's two answers ------------------------------------------------

def test_leaving_out_keeps_what_is_on_origin():
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        assert p.delivers(answer=("leave-out", "the chart is wrong too")) == {
            "B1": "landed", "B2": "carded"}
        assert not p.r.did
        assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
        assert p.head(SIB) != p.start[SIB]
        assert "its rollout failed" in p.did("B1")
        assert p.kept_on_its_branch(APP, fix("B2"))
        assert "the chart is wrong too" in p.card("B2")
        assert not sh(p.repos[SIB], "branch", "--list", t.FIXES)


def test_an_answer_with_no_word_beside_it_is_that_answer():
    """An option can be picked alone. The plain command, for which it was
    taken, pushed what the operator had just left out."""
    red = {"commands": {FOLLOW: [lists_red()]},
           "script": [fixer("issues", "unplaced")]}

    def command(p, *given):
        """The pass's own command, its options read as `main` reads them."""
        got = []
        with patched(t.run_loop.RunLoop, fixes=lambda loop: got.append(
                loop.fixes_answer)), patched(t.sys, argv=[
                    "run_loop.py", "fixes", str(p.slice_dir), *given]):
            d.quiet(t.run_loop.main)
        return got[0]

    for option, states in ((LEAVE, {"B1": "landed", "B2": "carded"}),
                           (GO, {"B1": "landed", "B2": "landed"})):
        with fixing(fixes=TWO, **red) as p:
            p.stops(4, "delivery_red")
            assert option in labels(p.ask)
            answer = command(p, "--leave-out" if option == LEAVE else
                             "--go-on", "")
            assert answer and command(p) is None
            assert p.delivers(answer=answer) == states
            assert (p.out(APP) == []) is (option == LEAVE)
            assert f"push {SIB}" not in p.r.did, "and no build made again"
            if option == LEAVE:
                assert "the operator left it out" in p.card("B2")


def test_an_answer_whose_command_does_not_start_the_pass_is_kept():
    """Pilot's halt stood, or the spec repo was off its base. The command after
    it carries no answer: it pushed what the operator had just left out, and
    asked them again about the build they had gone on over."""
    answers = ((("leave-out", "a card for it"), "carded"),
               (("go-on", "a card for it"), "landed"))
    for halted, (answer, came) in itertools.product((True, False), answers):
        with fixing(fixes=TWO, commands={FOLLOW: [lists_red()]},
                    script=[fixer("issues", "unplaced")]) as p, \
                tempfile.TemporaryDirectory() as tmp:
            p.stops(4, "delivery_red")
            halt = Path(tmp) / "halt"
            if halted:
                halt.write_text("")
            else:
                sh(p.w.specs, "checkout", "-q", "-b", "elsewhere")
            with patched(t.run_loop, HALT_FILE=halt):
                assert p.run(answer=answer) == (7 if halted else 3)
            assert not p.r.did
            if not halted:
                sh(p.w.specs, "checkout", "-q", "main")
            assert p.delivers(commands={FOLLOW: [
                0 if came == "landed" else lists_red()]}) == {
                    "B1": "landed", "B2": came}
            assert f"{FOLLOW} {SIB}" not in p.r.did, "the build is gone on over"
            assert (p.out(APP) == []) is (came == "carded")


def test_an_answer_is_refused_where_the_pass_is_not_in_its_delivery():
    answers = ("go-on", "fine"), ("leave-out", "no")
    with fixing() as p:
        for answer in answers:          # no pass began
            p.refused(answer)
        assert "fixes" not in p.state
        p.r = None
        assert p.run(also=[raises(KeyboardInterrupt())]) == 130
        for answer in answers:          # cut short in its session
            p.refused(answer)
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        for answer in answers:          # over
            p.refused(answer)


def test_going_on_is_refused_at_a_stop_that_no_push_is_behind():
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(due="push")])
        p.refused(("go-on", "it is public"))
        [entry] = p.entered()
        close_out.add_note(p.slice_dir, entry["id"], "run-slice", "Public.",
                           clears="push")
        p.stops(3, "blocked", prep=refuses)
        p.refused(("go-on", "push it"))
        assert p.delivers() == {"B1": "landed"}


def test_an_answer_given_twice_is_about_the_push_it_was_given_for():
    """The command cut short behind the first repo's red rollout, and run again
    as it was: the second one's rollout is no part of what they answered."""
    answer = "go-on", "the node is down"
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        p.ends_at(130, answer=answer,
                  commands={FOLLOW: [raises(KeyboardInterrupt())]})
        assert p.out(APP) == [fix("B2")]
        p.stops(4, "rollout_failed", answer=answer, commands={FOLLOW: [2]})
        # and is looked at again, as any that nobody went on over
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert "its rollout failed" in p.did("B1")
        assert "followed to their end" in p.did("B2")


def test_an_answer_outlives_a_stop_behind_it():
    """The push behind the one it is about is refused: the command that takes
    the pass up from there carries no answer, and asks for none again."""
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        p.stops(3, "blocked", answer=("go-on", "the node is down"),
                prep=refuses)
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its rollout failed" in p.did("B1")


def test_leaving_out_holds_once_its_command_was_started():
    """Cut short in the setup of its repos. The command that `wait` names from
    then on carries no answer, and pushed what they had said to leave out."""
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        p.ends_at(130, answer=("leave-out", "the chart is wrong too"),
                  setup_rcs=[KeyboardInterrupt()])
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.out(APP) == [] and "chart is wrong too" in p.card("B2")


def test_going_on_after_a_look_that_was_cut_short_is_no_other_look():
    """The answer is about the push the pass stopped on. A second look at it
    that was cut short has said nothing new."""
    for end, reason, fixers in ((2, "rollout_failed", 0),
                                (lists_red(), "delivery_red", 1)):
        with fixing(commands={FOLLOW: [end]}, script=[
                fixer("issues", "unplaced")] * fixers) as p:
            p.stops(4, reason)
            p.ends_at(130, commands={FOLLOW: [raises(KeyboardInterrupt())]})
            assert p.delivers(answer=("go-on", "fine"), commands={
                FOLLOW: [end]}) == {"B1": "landed"}, reason
            assert f"push {APP}" not in p.steps


# -- what a person did over a stop ---------------------------------------------

def test_a_commit_made_on_the_fixes_branch_over_a_stop_goes_out_with_them():
    """The document says that what is put right is put right there."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert t.FIXES in p.ask["body"]
        with p.by_hand(APP) as root:
            t.local_commit(root, "cleared.txt")
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: cleared.txt"]
    # and stays on it with them where they are left out
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            t.local_commit(root, "cleared.txt")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"), "local: cleared.txt")
        assert f"is on the branch `{t.FIXES}` in repo" in p.card("B1")


def test_the_pass_pushes_nothing_that_somebody_committed_on_the_base():
    """A run that stands stopped there, whose phase nobody has reviewed. The
    fixes go out beside it, and the operator, who may have meant that commit to
    go with them, is told that it did not."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        theirs = t.local_commit(p.repos[APP], "phase.txt")
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == theirs
        [entry] = p.entered()
        assert "local: phase.txt" in " ".join(entry["body"])
        assert f"asks: {entry['id']} — {entry['headline']}" in p.lines()
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        theirs = t.local_commit(p.repos[APP], "phase.txt")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"), at=theirs)
        assert "next push" not in p.card("B1")


def test_a_commit_made_by_hand_behind_a_push_is_told_of_where_it_stays_here():
    """The document says that what is committed on the fixes branch goes out with
    them. Behind a push that did, it went on a branch beside, and the log alone
    said where."""
    with fixing(fixes=TWO, commands={FOLLOW: [lists_red()]},
                script=[fixer("issues", "unplaced")]) as p:
        p.stops(4, "delivery_red")
        with p.by_hand(SIB) as root:
            theirs = t.local_commit(root, "mine.txt")
        assert p.delivers(answer=("leave-out", "no")) == {
            "B1": "landed", "B2": "carded"}
        assert p.out(SIB) == [fix("B1")]
        assert p.head(SIB, "aside/074-fixes") == theirs
        [event] = p.entered()
        body = " ".join(event["body"])
        assert f"on the branch `aside/074-fixes`, `{theirs[:12]}`" in body
        assert f"asks: {event['id']} — {event['headline']}" in p.lines()


def amended_and_left_out(p, *how):
    """The fix amended by hand over the stop, and then left out: its subject."""
    p.stops(4, "delivery_hold")
    with p.by_hand(APP) as root:
        (root / "a.txt").write_text("a\nwith no address\n")
        sh(root, "commit", "-qa", "--amend", *how)
    [subject] = p.subjects(APP, t.FIXES)
    assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
    assert p.head(APP, t.FIXES)[:12] in p.card("B1")
    return subject


def test_a_fix_amended_or_reworded_over_a_stop_is_the_one_its_card_names():
    """What the check found may be in it still."""
    for how in (("--no-edit",), ("-m", "B1: the change, no address"),
                ("-m", "the change, no address")):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            subject = amended_and_left_out(p, *how)
            assert p.out(APP) == [] and p.kept_on_its_branch(APP, subject)


def mending(digits=40):
    """A test-fixer's round that commits, its verdict naming the commit by so
    much of its sha."""
    made = []

    def mends(loop):
        fixes()(loop)
        made.append({"repo": str(loop.repo_root), "sha": sh(
            loop.repo_root, "rev-parse", "HEAD")[:digits]})
    return fixer("clean", "in_slice", mends, commits=made)


def test_a_test_fixers_commit_that_did_not_go_out_is_no_other_hands():
    """Made on a red build of what is on origin, and held by the check: it is
    the pass's own, and goes with what is left out. The build is asked about
    all the same."""
    with fixing(conf(app=("before", "follow")),
                commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                script=[mending()]) as p:
        p.stops(4, "delivery_hold")
        first = p.head(APP)
        assert p.subjects(APP) == [fix("B1")]
        assert p.subjects(APP, t.FIXES) == [fix("B1"), "local: src/fix.py"]
        assert "comes back to you" not in p.ask["options"][-1]["line"]
        p.stops(4, "delivery_red", answer=("leave-out", "no"),
                commands={FOLLOW: [lists_red()]})
        assert "aside/074-fixes" in p.ask["body"]
        assert p.delivers(answer=("go-on", "a card for it")) == {
            "B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == first
        assert p.subjects(APP, "aside/074-fixes") == [
            fix("B1"), "local: src/fix.py"]
        assert "its build red, and gone on over" in p.did("B1")
        assert not p.entered(), "nor is it told of as somebody's work"


def test_a_test_fixers_commit_is_known_by_whatever_sha_it_has():
    """By a short one, and where origin moved over the hold and it was rebased.
    A person's beside it is told of, and that one alone: it was named as
    somebody's work too."""
    for digits, moved in ((12, False), (40, True)):
        with fixing(conf(app=("before", "follow")),
                    commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                    script=[mending(digits)]) as p:
            p.stops(4, "delivery_hold")
            with p.by_hand(APP) as root:
                t.local_commit(root, "mine.txt")
            if moved:       # and the check holds what was rebased onto it
                p.moves(APP)()
                p.stops(4, "delivery_hold", commands={SCAN: [1]})
            p.stops(4, "delivery_red", answer=("leave-out", "no"),
                    commands={FOLLOW: [lists_red()]})
            assert p.delivers(answer=("go-on", "a card for it")) == {
                "B1": "landed"}
            [event] = p.entered()
            told = " ".join(event["body"])
            assert "local: mine.txt" in told and "src/fix.py" not in told


def shares(p):
    """The sibling is a repo that sessions share: the pass commits on its base,
    and another session does too. What the pass's session does."""
    state = p.state
    state["shared_repos"] = [str(p.repos[SIB])]
    (p.slice_dir / "state.json").write_text(json.dumps(state))

    def session(loop):
        t.fix_in(p.repos[APP], "B2")(loop)
        p.made.append((p.repos[SIB], t.commit_file(
            p.repos[SIB], "chart.yaml", "new\n", fix("B1"))))
        t.commit_file(p.repos[SIB], "other.yaml", "o\n", "another session's")
    return [(t.reports(p.made), session)]


def test_a_fix_in_a_repo_that_sessions_share_goes_out_from_its_base():
    with fixing(fixes=TWO) as p:
        assert p.delivers(wrap_ups=shares(p)) == {
            "B1": "landed", "B2": "landed"}
        assert p.out(SIB) == [fix("B1"), "another session's"]
        assert p.fx["entries"]["B1"]["commit"] == p.head(SIB, "main~1")


def test_a_fix_in_a_repo_that_sessions_share_stays_there_though_left_out():
    with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=shares(p))
        made = p.head(SIB, "main~1")
        assert p.delivers(answer=("leave-out", "no")) == {
            "B1": "carded", "B2": "carded"}
        assert p.subjects(SIB) == [fix("B1"), "another session's"]
        assert p.out(SIB) == [] and p.kept_on_its_branch(APP, fix("B2"))
        assert f"`{made[:12]}` stays on main in {SIB}" in p.card("B1")
        assert "next push there" in p.card("B1")
        assert "next push" not in p.card("B2")


# -- whose a commit is in a tree that other sessions share ---------------------

def theirs(root, eid, path="theirs.txt", text="half done\n"):
    """An effect, or a hand's act: the session of another slice, which has an
    entry of the same id, commits its own work for it."""
    def effect(*_):
        (root / path).parent.mkdir(exist_ok=True)
        return t.commit_file(root, path, text, f"{eid}: the export has a header")
    return effect


def names(p, eid, sha, where):
    """Whether the card of `eid` has the commit, as one that may be the fix."""
    return (f"`{sha[:12]}` in {where}, which sessions share, has this entry's id "
            "in the subject and stays there") in p.card(eid)


def test_a_page_of_a_session_that_did_not_end_well_settles_no_entry():
    """The half in the code was not made yet, and is nowhere. The card has the
    reason and that commit, also where the verdict reported it."""
    for ended, said in ((None, "the session timed out"),
                        ("blocked", "it answered blocked: no database"),
                        ("done", f"it left uncommitted changes in {APP}")):
        with fixing() as p:
            def edits(loop, p=p, ended=ended):
                if ended == "done":
                    (p.repos[APP] / "a.txt").write_text("the other half\n")

            assert p.delivers(wrap_ups=[(t.TIMED_OUT if ended is None else t.reports(
                p.made, {"outcome": ended, "summary": "no database"}),
                t.doing(page(p), edits))]) == {"B1": "carded"}
            assert said in p.card("B1"), p.card("B1")
            assert names(p, "B1", p.made[0][1], "specs")


def test_another_slices_commit_for_its_own_entry_settles_none_of_the_passs():
    """Each slice has a B1. In 3 of 18 slices with a pass such a one was taken
    for the fix, each time what another close-out wrote in its slice's folder."""
    for ended in (t.TIMED_OUT, t.reports([])):
        for path in ("pages.md", "slices/081_x.json"):
            with fixing() as p:
                sha = []
                assert p.delivers(wrap_ups=[(ended, lambda loop, p=p, path=path,
                    sha=sha: sha.append(theirs(p.w.specs, "B1", path)()))]) == {
                        "B1": "carded"}
                # the session that ended well says that it is not its own
                assert names(p, "B1", sha[0], "specs") is (
                    ended is t.TIMED_OUT and path == "pages.md")


def test_a_slices_record_in_the_spec_repo_is_no_fix_though_it_is_reported():
    """The session lists the store's commit too, which can name an entry."""
    with fixing() as p:
        assert p.delivers(wrap_ups=[(t.reports(p.made), page(
            p, path=f"{p.slice_dir.relative_to(p.w.specs)}/notes.md"))]) == {
                "B1": "carded"}
        assert p.fx["spec_commits"] == [] and p.fx["unsure"] == {}


def test_another_slices_commit_in_a_shared_repo_of_code_is_not_pushed():
    with fixing(fixes=(("B1", APP),)) as p:
        shares(p)
        assert p.delivers(also=[theirs(p.repos[SIB], "B1")]) == {"B1": "landed"}
        assert p.out(SIB) == [] and p.pushes == [(APP, True, "delivered")]


def test_a_fix_that_was_taken_out_of_a_shared_repo_is_no_commit_of_theirs():
    """Over a stop, with one for their own entry of that id in its place: beside
    it, on the same lines, and with all that the fix changed."""
    for path, text in (("theirs.txt", "half done\n"), ("chart.yaml", "half\n"),
                       ("chart.yaml", "new\nhalf done\n"),
                       ("chart.yaml", "new\n")):
        with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold", wrap_ups=shares(p))
            sh(p.repos[SIB], "reset", "-q", "--hard", p.start[SIB])
            theirs(p.repos[SIB], "B1", path, text)()
            assert p.delivers() == {"B1": "carded", "B2": "landed"}, (path, text)
            assert p.out(SIB) == [] and "taken out by hand" in p.card("B1")
            assert not p.entry("B1").get("strike")


def test_a_fix_that_another_slices_commit_took_back_in_a_shared_repo_is_carded():
    """For their own entry of that id: it is no other way to make this fix."""
    with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=shares(p))
        theirs(p.repos[SIB], "B1", "chart.yaml", "chart\n")()
        assert p.run() == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert "was taken back by" in p.card("B1")


def test_a_verdict_that_does_not_say_what_it_made_takes_no_commit_there():
    """With no list, and with one that has a line which names no commit. By a
    subject nothing is pushed, and nothing is struck."""
    for told in ({}, {"commits": "one in Sibling"}, {"commits": ["HEAD"]},
                 {"commits": [{"repo": "/nowhere", "sha": "abcdef0"}]}):
        with fixing(fixes=TWO) as p:
            [(_, session)] = shares(p)
            assert p.delivers(wrap_ups=[(
                lambda told=told: {**t.FIXES_DONE, **told}, session)]) == {
                    "B1": "carded", "B2": "landed"}
            assert p.out(SIB) == [] and names(p, "B1", p.made[0][1], SIB)
            assert "does not say which commits it made" in p.card("B1")


def test_half_a_fix_that_no_verdict_reports_is_on_the_card_of_the_other_half():
    with fixing() as p:
        assert p.run(wrap_ups=[(t.FIXES_DONE, t.doing(
            t.fix_in(p.repos[APP], "B1"), page(p)))]) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert p.out(APP) == [fix("B1")]
        assert (f"what is known of it is on origin, `{p.head(APP)[:12]}` in {APP}"
                in p.card("B1"))
        assert names(p, "B1", p.made[0][1], "specs")


def test_a_reported_commit_is_known_under_the_sha_that_a_rewrite_gave_it():
    """Another session rebases the shared tree's base onto its origin before
    this one hands back."""
    with fixing() as p:
        def rewritten(loop):
            sh(p.w.specs, "commit", "-q", "--amend", "-m", fix("B1"),
               "-m", "Rebased.")
        assert p.delivers(wrap_ups=[(t.reports(p.made), t.doing(
            page(p), rewritten))]) == {"B1": "landed"}
        now = sh(p.w.specs, "log", "-1", "--format=%H", "--", "design.md")
        assert p.fx["entries"]["B1"]["commit"] == now != p.made[0][1]


def test_a_fix_in_the_spec_repo_lands_though_another_entrys_code_is_red():
    """PilotApp's slice 069. The session ended well, and the red is not this
    entry's."""
    with fixing(fixes=(("B1", APP), ("B2", APP)), delivery_gates=[False] * 2,
                script=[fixer("issues", "in_slice")]) as p:
        assert p.delivers(wrap_ups=[(t.reports(p.made), t.doing(
            page(p), t.fix_in(p.repos[APP], "B2")))]) == {
                "B1": "landed", "B2": "carded"}
        assert p.fx["entries"]["B1"]["commit"] == p.made[0][1]


def test_a_fix_in_the_spec_repo_that_was_taken_back_over_a_stop_is_carded():
    """By a revert, and by a rewrite that drops it."""
    for dropped in (False, True):
        with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                    commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold", wrap_ups=[(t.reports(p.made), t.doing(
                page(p), t.fix_in(p.repos[APP], "B2")))])
            sha = p.made[0][1]
            sh(p.w.specs, *(("rebase", "-q", "--autostash", "--onto", f"{sha}~1",
                             sha) if dropped else ("revert", "--no-edit", sha)))
            assert p.delivers() == {"B1": "carded", "B2": "landed"}
            assert (f"what `{sha[:12]}` changed in specs was taken back since"
                    in p.card("B1").lower())


def test_an_older_plugins_pass_takes_no_commit_by_its_subject_either():
    """0.10.187 did, and asked its session for no list. Stopped in its landing,
    the entry comes back as a card that names the commit, and the others are
    delivered. Stopped before it, the session of the pass that starts over is
    told of the commit, and says whose it is."""
    new = ("rounds_before", "gates_before", "branch", "noted", "known", "since",
           "unsure")
    with fixing(fixes=(("B1", APP), ("B2", APP), ("B3", APP))) as p:
        with patched(fixes_delivery, _look=raises(KeyboardInterrupt())):
            p.ends_at(130, wrap_ups=[(t.reports(p.made), t.doing(
                t.fix_in(p.repos[APP], "B2"), page(p)))])
        state = p.state
        record = theirs(p.w.specs, "B3", "slices/081_x.json")()
        state["fixes"]["stage"] = "landing"
        state["fixes"]["entries"]["B1"].update(state="pending")
        state["fixes"]["spec_commits"].append([record, "B3: theirs"])
        for key in new:
            state["fixes"].pop(key, None)
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        assert p.delivers() == {"B1": "carded", "B2": "landed", "B3": "carded"}
        assert names(p, "B1", p.made[0][1], "specs")
        assert record[:12] not in p.card("B3")
    with fixing() as p:
        assert p.run(wrap_ups=[(t.FIXES_DONE, t.doing(
            page(p), raises(KeyboardInterrupt())))]) == 130
        state = p.state
        for key in new:
            state["fixes"].pop(key, None)
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        assert p.delivers(wrap_ups=[(t.reports(p.made),)]) == {"B1": "landed"}
        assert f"`{p.made[0][1][:12]}` in {p.w.specs}: {fix('B1')}" \
            in p.r.wrap_up_sessions[0]["prompt"]


def test_another_runs_checkout_is_not_moved():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        root = p.repos[APP]
        p.stops(4, "delivery_hold")
        sh(root, "checkout", "-q", "-b", "phase/080-p1", p.start[APP])
        p.stops(3, "blocked")
        assert not p.r.did and p.subjects(APP) == []
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "phase/080-p1"
        # left out, its edits stay
        (root / "b.txt").write_text("another run's edit\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.head(APP) == p.start[APP] == p.head(APP, "HEAD")
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "phase/080-p1"
        assert (root / "b.txt").read_text() == "another run's edit\n"
        assert p.subjects(APP, t.FIXES) == [fix("B1")]
        assert not (p.slice_dir / "set-aside").exists()


def pushed_by_hand(p):
    """The fixes branch brought onto a moved origin and pushed by a person,
    from another clone: the fix's new sha."""
    root, far = p.repos[APP], p.far(APP)
    p.moves(APP)()
    sh(far, "fetch", "-q", str(root), t.FIXES)
    sh(far, "cherry-pick", "FETCH_HEAD")
    sh(far, "push", "-q")
    return sh(far, "rev-parse", "HEAD")


def test_a_fix_somebody_rebased_and_pushed_is_recorded_as_origin_has_it():
    """Behind a check that held it, and behind a push that was refused. It is
    followed as any push."""
    for config, kw, stop in (
            (CHECKED, {"commands": {SCAN: [1]}}, (4, "delivery_hold")),
            (conf(), {"prep": refuses}, (3, "blocked"))):
        with fixing(config) as p:
            p.stops(*stop, **kw)
            made = p.head(APP, t.FIXES)
            now = pushed_by_hand(p)
            assert now != made
            assert p.delivers() == {"B1": "landed"}
            assert p.steps == [f"{FOLLOW} {APP}"]
            assert p.fx["entries"]["B1"]["commit"] == now
            assert "not on its upstream" not in p.did("B1")
            assert p.head(APP) == now


def test_a_push_somebody_makes_by_hand_over_a_stop_is_followed_too():
    """What is followed is every commit that reached origin, whoever pushed it:
    here before the driver had come as far as a push of its own."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "push", "-q", "origin", f"{t.FIXES}:main")
        p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert p.delivers() == {"B1": "landed"}
        assert "followed to their end" in p.did("B1")


def test_what_was_left_out_is_owed_no_follow_by_a_later_pass():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert not p.state["delivery"]["unsettled"]


def test_a_fix_somebody_pushed_is_not_left_out_any_more():
    """What is on origin can not be: the answer came too late."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        now = pushed_by_hand(p)
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "landed"}
        assert p.fx["entries"]["B1"]["commit"] == now
        assert p.steps == [f"{FOLLOW} {APP}"]


def test_edits_left_in_the_tree_over_a_stop_are_never_lost():
    def edited(p):
        return (p.repos[APP] / "b.txt").read_text() == "b, by hand\n"

    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert str(p.repos[APP]) in p.stops(3, "blocked")["details"]
        assert edited(p) and not p.r.did and p.out(APP) == []
        sh(p.repos[APP], "stash", "-q")
        assert p.delivers() == {"B1": "landed"}
    # left out, those on the base stay where they are
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert edited(p) and not p.entered()
    # and those on the fixes branch are kept beside the slice
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "checkout", "-q", t.FIXES)
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"))
        [patch] = (p.slice_dir / "set-aside").glob("*.patch")
        assert "+b, by hand" in patch.read_text()
        [event] = p.entered()
        assert "uncommitted edits" in " ".join(event["body"])


# -- who made what ---------------------------------------------------------------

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


def test_a_test_fixers_round_that_was_cut_short_is_taken_up():
    """Behind its commit. The round is finished on the red it was given, and a
    commit that settled nothing is taken back, off the branch and not only off
    what goes out."""
    for ends, came in ((fixer("issues", "in_slice"), "carded"),
                       (fixer("clean", "in_slice"), "landed")):
        with fixing(delivery_gates=[False] * 2) as p:
            p.ends_at(130, prep=cut_short(fixes()))
            # its session may be at work there still
            assert sh(p.repos[APP], "rev-parse", "--abbrev-ref",
                      "HEAD") == t.FIXES
            assert p.subjects(APP) == [], "nothing of it is on the base"
            assert p.subjects(APP, t.FIXES) == [fix("B1"), "local: src/fix.py"]
            assert p.delivers(script=[ends], delivery_gates=[
                came == "landed"]) == {"B1": came}
            assert p.r.did.count("test-fixer") == 1
            made = [fix("B1"), "local: src/fix.py"]
            if came == "landed":
                assert p.out(APP) == made
            else:
                assert p.kept_on_its_branch(APP, fix("B1"))
                assert p.subjects(APP, t.FIXES) == made[:1]
                assert not p.fx["repos"][str(p.repos[APP])]["gone"]
    # left out in its stead, the branch keeps both
    with fixing(delivery_gates=[False] * 2) as p:
        p.ends_at(130, prep=cut_short(fixes()))
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"), "local: src/fix.py")


def half_done(loop):
    """What a session has in its tree as it is stopped, committed nowhere."""
    (loop.repo_root / "half.txt").write_text("the session's\n")


def test_an_edit_made_over_a_stop_in_a_test_fixers_round_stops_the_pass():
    """Its branch stays checked out for the session, and an edit there was taken
    for that session's: gone with the round where that ended `issues`."""
    for left in ((), (half_done,)):
        with fixing(delivery_gates=[False] * 2) as p:
            root = p.repos[APP]
            p.ends_at(130, prep=cut_short(*left))
            assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == t.FIXES
            (root / "b.txt").write_text("b, by hand\n")
            for _ in range(2):      # until it is seen to
                assert str(root) in p.stops(3, "blocked")["details"]
                assert not p.r.did and not p.r.prompts
                assert (root / "b.txt").read_text() == "b, by hand\n"
            sh(root, "checkout", "-q", "b.txt")
            seen = []

            def looks(loop, seen=seen):
                seen.append((loop.repo_root / "half.txt").exists())
            assert p.delivers(delivery_gates=[False], script=[
                fixer("issues", "in_slice", looks)]) == {"B1": "carded"}
            assert seen == [bool(left)], "the session has its own work still"
            assert p.kept_on_its_branch(APP, fix("B1")) and not p.entered()


def test_a_commit_made_over_a_stop_in_a_test_fixers_round_stays():
    """Whatever the round ends in: what is taken back with it is its own."""
    mine = [fix("B1"), "local: mine.txt"]
    for ends, came in (("issues", "carded"), ("clean", "landed")):
        with fixing(delivery_gates=[False] * 2) as p:
            p.ends_at(130, prep=cut_short())
            t.local_commit(p.repos[APP], "mine.txt")
            assert p.delivers(
                delivery_gates=[ends == "clean"] * 2,
                script=[fixer(ends, "in_slice", fixes())]) == {"B1": came}
            if ends == "issues":
                assert p.kept_on_its_branch(APP, *mine)
                assert p.subjects(APP, t.FIXES) == mine
            else:
                assert p.out(APP) == [*mine, "local: src/fix.py"]


def test_a_fix_amended_over_a_stop_in_a_test_fixers_round_stays_amended():
    """The round that ended `issues` put the first version back, what the person
    had taken out in it, and the card named that one."""
    with fixing(delivery_gates=[False] * 2) as p:
        root = p.repos[APP]
        p.ends_at(130, prep=cut_short())
        (root / "a.txt").write_text("a\nwith no address\n")
        sh(root, "commit", "-qa", "--amend", "--no-edit")
        now = p.head(APP, t.FIXES)
        assert p.delivers(delivery_gates=[False] * 2, script=[
            fixer("issues", "in_slice", fixes())]) == {"B1": "carded"}
        assert p.head(APP, t.FIXES) == now
        assert f"`{now[:12]}` is on the branch `{t.FIXES}`" in p.card("B1")


def test_a_commit_made_beside_a_sessions_half_done_work_stops_nothing():
    """The stop said of the session's own work that it was somebody's, and so
    did the next one. An edit that the person left beside it is told from it."""
    with fixing(delivery_gates=[False] * 2) as p:
        root = p.repos[APP]
        p.ends_at(130, prep=cut_short(half_done))
        t.local_commit(root, "mine.txt")
        (root / "b.txt").write_text("b, by hand\n")
        p.stops(3, "blocked")
        assert not p.r.prompts
        sh(root, "checkout", "-q", "b.txt")
        assert p.delivers(script=[fixer("clean", "in_slice", t.doing(
            lambda _: (root / "half.txt").unlink(), fixes()))]) == {
                "B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: mine.txt", "local: src/fix.py"]
        assert not p.entered(), "nothing was put aside"


def test_a_stop_on_another_repo_leaves_what_is_known_of_a_round():
    """An edit on App's base stopped the pass before it had come to Sibling, and
    with that nobody knew any more how the round there had stood: a commit made
    over the interrupt was taken back as the test-fixer's."""
    with fixing(fixes=TWO, delivery_gates=[False] * 2) as p:
        sib, app = p.repos[SIB], p.repos[APP]
        p.ends_at(130, prep=cut_short())
        t.local_commit(sib, "mine.txt")
        (app / "b.txt").write_text("b, by hand\n")
        assert str(app) in p.stops(3, "blocked")["details"]
        sh(app, "checkout", "-q", "b.txt")
        assert p.delivers(delivery_gates=[False] * 2, script=[
            fixer("issues", "in_slice", fixes(root=sib))]) == {
                "B1": "carded", "B2": "carded"}
        assert p.subjects(SIB, t.FIXES) == [fix("B1"), "local: mine.txt"]


def test_what_a_kill_left_in_a_test_fixers_round_is_put_aside_and_told():
    """Nobody can tell the session's half-done work from a person's edit: the
    session, which can, is told where all of it is."""
    with fixing(delivery_gates=[False] * 2) as p:
        root = p.repos[APP]
        p.killed(prep=cut_short(half_done, by=Killed))
        (root / "b.txt").write_text("b, by hand\n")
        clean = []
        assert p.delivers(script=[fixer("clean", "in_slice", t.doing(
            lambda _: clean.append(not sh(root, "status", "--porcelain")),
            fixes()))]) == {"B1": "landed"}
        assert clean == [True]
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
        [patch] = (p.slice_dir / "set-aside").glob("*.patch")
        assert "+b, by hand" in patch.read_text()
        [copies] = (p.slice_dir / "set-aside").glob("*-untracked")
        assert (copies / "half.txt").read_text() == "the session's\n"
        [prompt] = d.prompts(p.r, "test-fixer")
        assert f"`{patch}`" in prompt and f"`{copies}`" in prompt
        [event] = p.entered()
        assert patch.name in " ".join(event["body"])
        assert f"asks: {event['id']} — {event['headline']}" in p.lines()


def test_a_pass_is_told_from_the_run_before_it():
    """The run pushed that repo too, and gated it. Nothing of that is the
    pass's: its red leaves the fix out, with no push of the pass's."""
    def ran(p):
        state, root = p.state, str(p.repos[APP])
        state["delivery"] = {
            "gate_runs": 4, "gates": {}, "unsettled": {}, "rounds": [{
                "round": 1, "merged": 2, "accepted": [], "checks": [],
                "reds": [], "refused": {}, "outcome": "delivered",
                "why": None, "pushes": [{
                    "repo": root, "base": "main", "from": p.start[APP],
                    "commit": p.start[APP], "pushed": True, "push": None,
                    "follow": None, "outcome": "delivered"}]}]}
        (p.slice_dir / "state.json").write_text(json.dumps(state))
    with fixing(delivery_gates=[False] * 2,
                script=[fixer("issues", "in_slice")]) as p:
        ran(p)
        assert p.delivers() == {"B1": "carded"}
        assert p.out(APP) == [] and p.pushes == [(APP, True, "delivered")]
        assert "on origin" not in p.card("B1")
    with fixing() as p:
        ran(p)
        assert p.delivers() == {"B1": "landed"}
        assert "gate green over it (delivery_gate_r" in p.did("B1")


def test_a_branch_that_moved_behind_its_gate_is_gated_again():
    """A commit made there while the other repo's gate ran."""
    with fixing(fixes=TWO) as p:
        # the fourth gate is the last one before the first push
        assert p.delivers(prep=lambda r: r.gate_at.update(
            {4: lambda _: t.local_commit(p.repos[SIB], "late.txt")})) == {
                "B1": "landed", "B2": "landed"}
        assert p.out(SIB) == [fix("B1"), "local: late.txt"]


def test_one_of_two_fixes_that_somebody_pushed_does_not_count_for_both():
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        first = p.head(APP, f"{t.FIXES}~1")
        sh(p.repos[APP], "push", "-q", "origin", f"{first}:main")
        assert p.delivers(answer=("leave-out", "no")) == {
            "B1": "landed", "B2": "carded"}
        assert p.fx["entries"]["B1"]["commit"] == first
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == first
        assert "is on the branch `aside/074-fixes`" in p.card("B2")
        assert p.subjects(APP, "aside/074-fixes")[-1] == fix("B2")
    # and one that they dropped as they pushed the other is that
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~1")
            sh(root, "push", "-q", "origin", f"{t.FIXES}:main")
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert "was taken out by hand" in p.card("B2")


def test_a_kill_behind_the_branch_that_was_taken_back_loses_no_word():
    """What was left out is on record before its branch lets go of it: found
    missing there, it would read as taken out by hand."""
    def dies(loop):
        real = loop.git

        def git(*args, root=None, check=True):
            said = real(*args, root=root, check=check)
            if args[:2] == ("branch", "-f"):
                raise Killed
            return said
        loop.git = git

    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "push", "-q", "origin", f"{t.FIXES}~1:main")
        p.killed(answer=("leave-out", "no"), prep=dies)
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert "is on the branch `aside/074-fixes`" in p.card("B2")
        assert "by hand" not in p.card("B2")


def rebase_under_way(root):
    """What a rebase that was cut short leaves."""
    done = subprocess.run(
        ["git", "rebase", "-q", "-i", "origin/main"], cwd=root,
        env={**os.environ, "GIT_SEQUENCE_EDITOR": "sed -i 1ibreak"},
        capture_output=True, check=False)
    assert done.returncode == 0
    assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"


def test_a_rebase_of_the_drivers_that_a_kill_cut_short_is_taken_back():
    """And one that a person has under way there is theirs to end."""
    def dies(loop):
        real = loop._git_attempt

        def attempt(*args, root):
            if args[0] == "rebase":
                rebase_under_way(root)
                raise Killed
            return real(*args, root=root)
        loop._git_attempt = attempt

    with fixing() as p:
        p.killed(also=[p.moves(APP)], prep=dies)
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == ["elsewhere: theirs.txt", fix("B1")]
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        root = p.repos[APP]
        p.stops(4, "delivery_hold")
        sh(root, "checkout", "-q", t.FIXES)
        rebase_under_way(root)
        assert "is on HEAD" in p.stops(3, "blocked")["details"]
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
        sh(root, "rebase", "--continue")
        assert p.delivers() == {"B1": "landed"}


def test_what_a_person_did_there_before_the_delivery_never_goes_out():
    """On the fixes branch of a pass that starts over, and on one of that name
    from before any."""
    with fixing() as p:
        p.r = None
        assert p.run(also=[raises(KeyboardInterrupt())]) == 130
        with p.by_hand(APP) as root:
            t.local_commit(root, "mine.txt")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")]
        assert p.subjects(APP, "aside/074-fixes")[-1] == "local: mine.txt"
    # where the session had made nothing yet, too
    with fixing() as p:
        assert p.run(wrap_ups=[
            (t.FIXES_DONE, raises(KeyboardInterrupt()))]) == 130
        with p.by_hand(APP) as root:
            t.local_commit(root, "mine.txt")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")]
        assert p.subjects(APP, "aside/074-fixes") == ["local: mine.txt"]
    with fixing() as p:
        sh(p.repos[APP], "branch", t.FIXES)
        with p.by_hand(APP) as root:
            t.local_commit(root, "mine.txt")
        assert p.delivers() == {"B1": "landed"} and p.out(APP) == [fix("B1")]
        assert p.subjects(APP, "aside/074-fixes") == ["local: mine.txt"]


def test_a_commit_in_the_slices_own_folder_is_no_fix():
    def notes(loop):
        (loop.slice_dir / "note.md").write_text("x\n")
        sh(loop.spec_root, "add", "-A")
        sh(loop.spec_root, "commit", "-qm", "B1: the store")
    with fixing() as p:
        assert p.run(wrap_ups=[(t.FIXES_DONE, notes)]) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert "no fix and no card request" in p.card("B1")


def test_an_interrupt_behind_the_end_begins_no_other_pass():
    """The window between the pass's last word and its exit. One killed as it
    starts is not over, though the pass before it was."""
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(due="push")])
        real = t.run_loop.RunLoop._fixes_end

        def end(loop, fx):
            real(loop, fx)
            raise KeyboardInterrupt
        with patched(PassLoop, _fixes_end=end):
            assert p.run(answer=("leave-out", "a password")) == 130
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "carded"}
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        close_out.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        with patched(t.run_loop, load_project_dirs=raises(Killed())):
            p.killed(wrap_ups=[p.session()])
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}


# -- what the pass holds back, and what it says of it --------------------------

def says(verb, eid, *args):
    """The session's word on an entry, by the tool its dispatch names."""
    def effect(loop):
        assert close_out.main([verb, str(loop.slice_dir), eid, *args]) == 0
    return effect


SECRET = "the commit of this fix holds a password, which no later one takes out"


def test_what_the_session_writes_on_an_entry_it_fixes_is_held_too():
    """It is a note on that entry, never one of its own. A note that asks for
    nothing holds nothing, nor does what stood there before the pass."""
    def plant(slice_dir):
        with close_out._writing(slice_dir) as store:
            store["entries"][0]["labels"]["area"] = "sensitive"
        close_out.add_note(slice_dir, "B1", "wrap-up", "It names a host.",
                           unsettled="push")

    for effect, held in (
            (says("note", "B1", "--by", "wrap-up", "--unsettled", "push",
                  "--text", SECRET), True),
            (says("note", "B1", "--by", "wrap-up", "--text", "A word."), False)):
        with fixing(plant=plant) as p:
            if not held:
                assert p.delivers(also=[effect]) == {"B1": "landed"}
                continue
            p.stops(4, "owed_hold", also=[effect])
            assert p.ask["id"] == "B1" and SECRET in p.ask["body"]
            assert "It names a host" not in p.ask["body"].split("since:")[1]
            assert p.waits_on_its_branch(APP, fix("B1"))
            close_out.add_note(p.slice_dir, "B1", "run-slice", "Public.",
                               clears="push")
            assert p.delivers() == {"B1": "landed"}
    with fixing() as p:
        p.stops(4, "owed_hold", also=[says(
            "amend", "B1", "--amended-by", "wrap-up", "--note", SECRET,
            "--due", "push")])
        assert p.delivers(answer=("leave-out", "it is one")) == {
            "B1": "carded"}
    with fixing() as p:         # and a label that has it owed says as much
        p.stops(4, "owed_hold", also=[says(
            "relabel", "B1", "--by", "wrap-up", "--note", SECRET,
            "--area", "sensitive")])
        assert p.delivers(answer=("leave-out", "it is one")) == {
            "B1": "carded"}


def test_a_stop_over_an_action_alone_can_be_ended_too():
    with fixing() as p:
        p.stops(4, "owed_hold", also=[enters(
            "Turn the key", section="action", due="push")])
        assert p.ask["kind"] == "action"
        assert labels(p.ask) == ["Done", LEAVE]
        assert p.delivers(answer=("leave-out", "no key")) == {"B1": "carded"}


def test_a_gate_whose_service_ran_out_of_memory_can_be_left_out():
    kill = t.run_loop.oom_killed_bailout(
        None, [{"name": "postgres"}], "`kc project test`", Path("x.log"),
        Path("."))
    with fixing() as p:
        p.stops(4, "service_oom_killed",
                prep=lambda r: r.gate_at.update({1: raises(kill)}))
        assert LEAVE in labels(p.ask)
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}


def in_both(p):
    """The fix of `B1` has a half in each repo."""
    return [t.fix_in(p.repos[APP], "B1", "a.txt")]


def test_a_fix_with_one_half_on_origin_says_so_on_its_card():
    """Left out by a red gate, and by the operator."""
    def ends(p):
        def call(loop, *_):
            p.moves(APP, "pins.yaml")()
            loop.delivery_gates[:] = [True] * 3 + [False] * 2
            return 0
        return call
    for red in (True, False):
        with fixing(fixes=(("B1", SIB),),
                    script=[fixer("issues", "in_slice")] * red) as p:
            if red:
                assert p.run(also=in_both(p), commands={
                    FOLLOW: [ends(p)]}) == 0
            else:
                p.stops(4, "rollout_failed", also=in_both(p),
                        commands={FOLLOW: [2]})
                assert p.run(answer=("leave-out", "leave it")) == 0
            assert p.out(SIB) == [fix("B1")]
            assert fix("B1") not in p.out(APP)
            card = p.card("B1")
            assert "only a part of it is on origin, " \
                f"`{p.head(SIB)[:12]}` in {SIB}" in card
            assert f"is on the branch `{t.FIXES}` in {APP}" in card
            assert ("its rollout failed" in card) is not red
            assert not p.did("B1")


def test_a_squashed_fix_landed_and_a_dropped_one_did_not():
    """Two commits made one to clear what the check held: nothing of either is
    missing on origin."""
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=[(t.FIXES_DONE, t.doing(
            t.fix_in(p.repos[APP], "B1", "a.txt"),
            t.fix_in(p.repos[APP], "B2", "b.txt")))])
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--soft", "HEAD~2")
            sh(root, "commit", "-qm", "both in one")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(APP) == ["both in one"]


def holds_two(p, *files):
    """The pass at its hold with a fix of B1 and one of B2 in the one repo."""
    p.stops(4, "delivery_hold", wrap_ups=[(t.FIXES_DONE, t.doing(*(
        t.fix_in(p.repos[APP], eid, rel)
        for eid, rel in zip(("B1", "B2"), files, strict=True))))])


def test_a_commit_taken_off_origin_is_not_put_back_by_the_fixes():
    """While the sibling's build ran somebody took a commit off App's origin, on
    which App's fix stands: the branch's push put it back, over a range that no
    check had read (L7 of the last review)."""
    with fixing(conf(app=("before", "follow"), sib=("before", "follow")),
                fixes=(("B1", SIB), ("B2", APP))) as p:
        root, under = p.repos[APP], p.head(APP)
        t.commit_file(root, "key.py", "key\n", "somebody's, before the pass")
        sh(root, "push", "-q", "origin", "main")

        def takes(*_):
            sh(p.far(APP), "push", "-q", "-f", "origin", f"{under}:refs/heads/main")
            return 0
        assert p.run(commands={FOLLOW: [takes]}) == 3
        bail = json.loads((p.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "somebody's, before the pass" in bail["details"]
        assert p.head(APP, "origin/main") == under
        sh(root, "checkout", "-q", "phase/074-fixes")
        sh(root, "rebase", "-q", "--onto", under, "main")
        sh(root, "checkout", "-q", "main")
        sh(root, "reset", "-q", "--hard", under)
        assert p.run() == 0
        assert p.out(APP) == ["B2: fix"] or "somebody's, before the pass" \
            not in p.out(APP), p.out(APP)


def far_commit(p, subject, path="a.txt", text=None):
    """A commit of another session's on origin: its sha."""
    far = p.far(APP)
    was = (far / path).read_text() if (far / path).exists() else ""
    sha = t.commit_file(far, path, was + "theirs\n" if text is None else text,
                        subject)
    sh(far, "push", "-q")
    return sha


def test_a_fix_squashed_into_another_and_put_right_there_landed():
    """What the check held is out of the one commit, which has both fixes: the
    second one's file is not as it was, and nothing of it was taken out."""
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--soft", "HEAD~1")
            (root / "b.txt").write_text("b\nfixed, and no address\n")
            sh(root, "commit", "-qa", "--amend", "--no-edit")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(APP) == [fix("B1")]


def test_a_fix_dropped_beside_one_that_was_amended_did_not_land():
    """In a file of its own, and in the very file the other is in."""
    for rel in ("b.txt", "a.txt"):
        with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                    commands={SCAN: [1]}) as p:
            holds_two(p, "a.txt", rel)
            with p.by_hand(APP) as root:
                sh(root, "reset", "-q", "--hard", "HEAD~1")
                sh(root, "commit", "-q", "--amend", "-m", fix("B1") + ", again")
            assert p.run() == 0
            states = {eid: ent["state"] for eid, ent in
                      p.fx["entries"].items()}
            assert states == {"B1": "landed", "B2": "carded"}
            assert "was taken out by hand" in p.card("B2")


def test_a_dropped_fix_and_a_reworded_one_of_one_second_are_told_apart():
    """A session's command makes both in one, and the first one's card called it
    landed, by the other's commit."""
    with t.environ(GIT_AUTHOR_DATE="2026-12-24T12:00:00Z"), fixing(
            CHECKED, fixes=(("B1", APP), ("B2", APP)),
            commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~2")
            sh(root, "cherry-pick", "ORIG_HEAD")
            sh(root, "commit", "-q", "--amend", "-m", "B2: said another way")
        assert p.run() == 0
        assert {eid: ent["state"] for eid, ent in p.fx["entries"].items()} == {
            "B1": "carded", "B2": "landed"}
        assert "was taken out by hand" in p.card("B1")
        assert p.fx["entries"]["B2"]["commit"] == p.head(APP)


def test_another_slices_commit_for_its_own_b1_is_no_fix_of_this_one():
    """Every slice has a B1. The fix was taken out over the hold, and origin
    brought another slice's (blocking 3 of the review of W6's fixes)."""
    for before in (True, False):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold")
            if before:
                far_commit(p, "B1: the export writes its header once", "e.txt")
            with p.by_hand(APP) as root:
                sh(root, "fetch", "-q")
                sh(root, "reset", "-q", "--hard", "origin/main")
            if not before:
                far_commit(p, "B1: the export writes its header once", "e.txt")
            assert p.delivers() == {"B1": "carded"}
            assert "was taken out by hand" in p.card("B1")
            assert not p.r.did, "nothing of theirs is followed or built again"


def test_a_fix_that_origin_had_already_landed_by_origins_commit():
    """The driver's own rebase drops it, whatever changed beside it since, and
    another slice's B1 is not taken for it."""
    for beside in (None, "a\nfixed for B1\nand a line of theirs\n",
                   "a, theirs\nfixed for B1\n"):
        with fixing() as p:
            was = (p.far(APP) / "a.txt").read_text()

            def there(loop, p=p, was=was, beside=beside):
                far_commit(p, "the same change", text=was + "fixed for B1\n")
                if beside:
                    far_commit(p, "beside it", text=beside)
                far_commit(p, "B1: the export writes its header once", "e.txt")
            assert p.run(also=[there]) == 0
            assert p.fx["entries"]["B1"]["state"] == "landed", p.card("B1")
            made = sh(p.repos[APP], "log", "-1", "--format=%s",
                      p.entry("B1")["strike"]["commit"])
            assert made == "the same change"
            assert "had the same change" in p.did("B1") and not p.r.did
            assert not p.entered()


def test_a_fix_that_was_reverted_did_not_land():
    """On its branch, where the document sends whoever clears a hold, and on
    origin over a red build (blocking 4 of the review of W6's fixes)."""
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        with p.by_hand(APP) as root:
            sh(root, "revert", "--no-edit", "HEAD~1")
            revert = sh(root, "rev-parse", "HEAD")
        assert p.run() == 0
        assert {eid: ent["state"] for eid, ent in p.fx["entries"].items()} == {
            "B1": "carded", "B2": "landed"}
        assert f"was taken back by `{revert[:12]}`" in p.card("B1")
        assert revert[:12] not in p.did("B2")
    with fixing(commands={FOLLOW: [lists_red()]},
                script=[fixer("issues", "unplaced")]) as p:
        p.stops(4, "delivery_red")
        far = p.far(APP)
        sh(far, "revert", "--no-edit", "HEAD")
        sh(far, "push", "-q")
        assert p.run(commands={FOLLOW: [0]}) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert "was taken back by" in p.card("B1")
        assert not p.entry("B1").get("strike")


def test_a_fix_made_again_for_its_entry_landed_by_the_later_commit():
    """Taken back and made another way under the entry's own id, by the session
    or by hand."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            (root / "a.txt").write_text(sh(root, "show", "main:a.txt") + "\n")
            (root / "b.txt").write_text("b\nthe other way\n")
            sh(root, "commit", "-qam", "B1: the other way")
        assert p.run() == 0
        assert p.fx["entries"]["B1"]["state"] == "landed", p.card("B1")


def test_a_half_in_the_spec_repo_is_on_the_card_of_the_other_half():
    """Left out by a red gate, and by the operator (blocking 6 of the review of
    W6's fixes)."""
    for red in (True, False):
        with fixing(CHECKED, commands={SCAN: [1]},
                    script=[fixer("issues", "in_slice")] * red) as p:
            if red:
                assert p.run(also=[page(p), lambda loop: loop.delivery_gates
                                   .extend([False] * 2)]) == 0
            else:
                p.stops(4, "delivery_hold", also=[page(p)])
                assert p.run(answer=("leave-out", "leave it")) == 0
            assert p.fx["entries"]["B1"]["state"] == "carded"
            card = p.card("B1")
            assert f"`{p.made[0][1][:12]}` in {p.w.specs.name}" in card
            assert f"is on the branch `{t.FIXES}` in {APP}" in card


def test_a_commit_on_origin_with_a_fixs_subject_is_not_that_fix():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        far = p.far(APP)
        (far / "theirs.txt").write_text("x\n")
        sh(far, "add", "-A")
        sh(far, "commit", "-qm", fix("B1"), "--author", "Else <else@where>")
        sh(far, "push", "-q")
        with p.by_hand(APP) as root:
            sh(root, "pull", "-q", "--rebase", "origin", "main")
        assert p.run(answer=("leave-out", "no")) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert not p.r.did


def test_a_red_of_a_suite_the_full_run_noted_is_told_from_the_fixes():
    """Nothing the runs left says which test it is, so the run without the
    fixes does. Red there, it has its entry already."""
    def noted(slice_dir):
        state = t.load_state(slice_dir)
        log = slice_dir / "noted.log"
        log.write_text("red\n")
        repo = next(iter(state["bases"]))
        state["noted_reds"] = [{
            "repo": next(k for k in state["bases"] if k.endswith("/repo")),
            "component": "app", "entry": None, "sweep": 1, "head": repo,
            "logs": [str(log)]}]
        (slice_dir / "state.json").write_text(json.dumps(state))

    for green, came in ((True, "carded"), (False, "landed")):
        with fixing(delivery_gates=[False] * 2, without=[green],
                    script=[fixer("issues", "in_slice")] * green) as p:
            noted(p.slice_dir)
            assert p.delivers() == {"B1": came}
            assert p.r.ran_without == [(APP, p.start[APP])]
            assert not p.entered()
            if not green:
                assert "but for `kc project test --project app`, whose red is " \
                    "not the fixes'" in p.did("B1")


def test_a_card_says_what_the_run_without_the_fixes_came_to():
    for came, said in (("green", "and green without them"),
                       ("other_red", "without them it is red on other tests"),
                       ("not_run", "the run without them says nothing of it")):
        with fixing(delivery_gates=[False] * 2) as p:
            assert p.delivers(prep=lambda r, came=came: (
                setattr(r, "gate_cmd", "kc project lint --project app"),
                setattr(r, "_red_without",
                        lambda *a: (came, Path("without.log"))))) == {
                            "B1": "carded"}
            assert said in p.card("B1")


def test_a_red_the_operator_accepted_in_the_run_is_not_the_passs():
    """They let the slice go on to its push with it. A red of that suite
    behind it goes to the test-fixer, and then to them."""
    accept = "## Driver rulings\n\n- accept app test — 'go on'"
    with fixing(plan=accept, here=[[T1]],
                commands={FOLLOW: [lists_red(T1)]},
                script=[fixer("issues", "in_slice")]) as p:
        p.stops(4, "delivery_red")
        assert f"`{T1}`" in p.ask["body"]


# -- a push that is out, whatever is left out behind it ------------------------

def test_what_is_out_is_followed_and_asked_about_though_the_rest_is_left_out():
    """A red build that was to be built again, and a rollout that was to be
    looked at again: the second repo's origin moved in conflict meanwhile."""
    for end, reason, script in (
            (2, "rollout_failed", []),
            (lists_red(), "delivery_red", [fixer("issues", "unplaced")])):
        with fixing(fixes=TWO, commands={FOLLOW: [end]}, script=script) as p:
            p.stops(4, reason)
            p.moves(APP, "a.txt", "theirs\n")()
            p.stops(4, reason, commands={FOLLOW: [end, end]})
            assert "is left out by now" in p.ask["body"]
            assert LEAVE not in labels(p.ask), "nothing waits any more"
            assert p.delivers() == {"B1": "landed", "B2": "carded"}
            assert "followed to their end" in p.did("B1"), reason
            assert p.kept_on_its_branch(APP, fix("B2"))


def test_a_build_nobody_fixed_is_asked_about_where_its_fix_was_left_out():
    """The test-fixer's commit on it turned the lint red. It goes on a branch
    beside, and the pass's own stands on what is out."""
    def gates(loop, *_):
        loop.delivery_gates[:] = [False] * 2
        loop.gate_cmd = "kc project lint --project app"
        return lists_red()(loop, *_)
    with fixing(commands={FOLLOW: [gates, lists_red()]},
                script=[fixer("clean", "in_slice", fixes())]) as p:
        p.stops(4, "delivery_red")
        assert "kc project lint" in p.ask["body"]
        assert "aside/074-fixes" in p.ask["body"]
        assert p.head(APP) == p.head(APP, t.FIXES) == p.head(APP, "origin/main")
        # and is built again by an empty commit, if they say so
        assert p.delivers(commands={FOLLOW: [lists_red(), 0]}) == {
            "B1": "landed"}
        assert p.out(APP)[0] == fix("B1") and len(p.out(APP)) == 2
        assert p.out(APP)[1].startswith("Build ")


def test_an_empty_commit_that_does_not_go_out_leaves_its_build_asked_about():
    """The operator had the build made again, and the gate went red over the
    commit that was to do it."""
    red = {"script": [fixer("issues", "unplaced")]}
    with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
        p.stops(4, "delivery_red")
        out = p.head(APP, "origin/main")

        def ends(loop, *_):
            loop.delivery_gates[:] = [False] * 2
            loop.gate_cmd = "kc project lint --project app"
            return lists_red()(loop, *_)
        p.stops(4, "delivery_red", commands={FOLLOW: [ends, lists_red()]})
        assert f"push {APP}" not in p.steps and p.head(APP) == out
        # and is made again, if they say so once more
        assert p.delivers(commands={FOLLOW: [lists_red(), 0]}) == {
            "B1": "landed"}
        assert p.steps.count(f"push {APP}") == 1
        assert not p.entered(), "the first one was the driver's own"


def test_going_on_over_a_rollout_says_nothing_of_a_red_build_before_it():
    """Somebody had it built again by hand, and the same commit was green."""
    with fixing(commands={FOLLOW: [lists_red()]},
                script=[fixer("issues", "unplaced")]) as p:
        p.stops(4, "delivery_red")
        p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
        assert p.delivers(answer=("go-on", "the node is down")) == {
            "B1": "landed"}
        assert "its build green and its rollout failed" in p.did("B1")


def test_a_halt_as_the_build_is_followed_leaves_the_follow_owed():
    with fixing(fixes=TWO, commands={FOLLOW: [raises(Halted("there"))]}) as p:
        p.ends_at(7)
        p.moves(APP, "a.txt", "theirs\n")()
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.steps == [f"{FOLLOW} {SIB}"]
        assert "followed to their end" in p.did("B1")


def test_a_push_nobody_saw_the_end_of_is_not_left_out_unasked():
    """It went out, its connection dropped, and origin is out of reach still as
    the answer comes: the pass says so, and ends once it can be asked."""
    def dark(loop):
        real = loop._git_attempt

        def attempt(*args, root):
            ended = real(*args, root=root)
            if args[0] == "push":
                sh(root, "update-ref", "refs/remotes/origin/main",
                   p.start[APP])
                loop._fetch_origin = raises(Bailout("git_failure"))
                return 1, "connection reset"
            return ended
        loop._git_attempt = attempt

    def out_of_reach(loop):
        loop._fetch_origin = raises(Bailout("git_failure"))

    with fixing(fixes=(("B1", APP),)) as p:
        p.stops(3, "blocked", prep=dark)
        assert p.head(APP) == p.start[APP]
        said = p.stops(3, "blocked", prep=out_of_reach,
                       answer=("leave-out", "no"))
        assert "nobody can say whether the push" in said["details"]
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert "pushed, its build" in p.did("B1")


def test_a_follow_that_never_tells_is_not_asked_for_again_once_left_out():
    with fixing(fixes=TWO, commands={FOLLOW: [3, 3]}) as p:
        p.stops(3, "blocked")
        assert p.delivers(answer=("leave-out", "leave it")) == {
            "B1": "landed", "B2": "carded"}
        assert not p.r.did
        assert "not followed to the end of its build" in p.did("B1")


def test_a_fix_another_session_pushed_before_the_delivery_looked_is_followed():
    """Out of a repo that sessions share."""
    with fixing(conf(app=("before", "follow")), fixes=TWO) as p:
        [(done, session)] = shares(p)
        assert p.delivers(wrap_ups=[(done, t.doing(session, lambda _: sh(
            p.repos[SIB], "push", "-q", "origin", "main")))]) == {
                "B1": "landed", "B2": "landed"}
        assert f"{FOLLOW} {SIB}" in p.steps
        assert "pushed by another hand, its build" in p.did("B1")
        assert p.entry("B1")["strike"]["commit"]


def test_a_shared_repo_ahead_by_other_sessions_alone_is_not_pushed():
    with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=shares(p))
        sh(p.repos[SIB], "push", "-q", "origin", "main")
        t.commit_file(p.repos[SIB], "third.yaml", "t\n", "a third session's")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(SIB)[-1] == "another session's"


# -- two slices in one environment ---------------------------------------------

def test_another_slices_phase_never_stands_on_what_a_stop_holds():
    """Its phase is cut from the base while the pass stands stopped, and lands
    there once the fixes are left out, or while they still wait."""
    for answered in (True, False):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            root = p.repos[APP]
            p.stops(4, "delivery_hold")
            sh(root, "checkout", "-q", "-b", "phase/075-P1", "main")
            t.local_commit(root, "next.txt")
            if answered:
                assert p.delivers(answer=("leave-out", "a password")) == {
                    "B1": "carded"}
                assert sh(root, "rev-parse", "--abbrev-ref",
                          "HEAD") == "phase/075-P1"
            sh(root, "checkout", "-q", "main")
            sh(root, "merge", "-q", "--ff-only", "phase/075-P1")
            sh(root, "push", "-q", "origin", "main")
            assert p.out(APP) == ["local: next.txt"]
            if not answered:
                assert p.delivers() == {"B1": "landed"}
                assert p.out(APP) == ["local: next.txt", fix("B1")]


def test_a_later_pass_leaves_the_branch_that_a_card_names():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        kept = p.head(APP, t.FIXES)
        close_out.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        assert p.head(APP, t.FIXES) == kept
        assert f"`{kept[:12]}` is on the branch `{t.FIXES}`" in t.flat(
            json.dumps(p.entry("B1")))
        assert not sh(p.repos[APP], "branch", "--list", f"{t.FIXES}-2")


def test_a_fix_that_was_left_out_is_made_again_on_a_new_mark_alone():
    """Until its card is filed the entry stands there `fix now`. A pass that
    began meanwhile made it once more and pushed it, past the answer that had
    left it out."""
    both = (("B1", APP), ("B2", APP))
    with fixing(CHECKED, fixes=both, commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        assert p.delivers(answer=("leave-out", "a password")) == {
            "B1": "carded", "B2": "carded"}
        # the plain command, as one that was started twice
        assert p.run(wrap_ups=[p.session()]) == 0
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        # and a pass for the one that the operator ruled on once more
        close_out.fix_now_entry(p.slice_dir, "B2", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[(t.FIXES_DONE, t.fix_in(
            p.repos[APP], "B2", "b.txt"))]) == {"B2": "landed"}
        assert p.out(APP) == [fix("B2")]
        assert p.entry("B1")["wrap_up"]["outcome"] == "card"


def test_an_entry_the_session_made_a_card_of_is_left_to_that_card():
    """The next pass had a session make the very fix that this one had handed
    back, and pushed it. A new mark has it made."""
    with fixing() as p:
        assert p.delivers(wrap_ups=[(t.FIXES_DONE, t.takes_back("B1"))]) == {
            "B1": "carded"}
        assert p.run(wrap_ups=[p.session()]) == 0
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        close_out.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}


def test_a_run_is_not_resumed_over_a_pass_that_stands_stopped():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        before = (p.slice_dir / "state.json").read_text()
        loop = PassLoop(p.slice_dir, (), resume=True, repo_root=p.w.repo)
        assert d.quiet(lambda: t.run_to_exit(loop)) == 2
        assert (p.slice_dir / "state.json").read_text() == before
        assert p.delivers() == {"B1": "landed"}


# -- a kill --------------------------------------------------------------------

def test_a_landing_that_an_older_plugin_was_stopped_in_is_taken_up():
    """That one took the fixes into the base and pushed it: here between the
    two, and between the push and its record."""
    for pushed in (False, True):
        with fixing() as p:
            with patched(fixes_delivery, _look=raises(KeyboardInterrupt())):
                p.ends_at(130)
            state, root = p.state, p.repos[APP]
            state["fixes"]["stage"] = "landing"
            for key in ("rounds_before", "gates_before", "branch", "noted"):
                state["fixes"].pop(key, None)
            (p.slice_dir / "state.json").write_text(json.dumps(state))
            sh(root, "merge", "-q", "--ff-only", t.FIXES)
            if pushed:
                sh(root, "push", "-q", "origin", "main")
            assert p.delivers() == {"B1": "landed"}
            assert p.out(APP) == [fix("B1")]
            assert p.steps == [f"push {APP}"] * (not pushed) + [
                f"{FOLLOW} {APP}"]


def test_a_kill_before_the_first_round_loses_nothing():
    with fixing(fixes=TWO) as p:
        with patched(fixes_delivery, _round=raises(Killed())):
            p.killed()
        assert p.subjects(APP) == [] == p.out(APP)
        assert p.subjects(APP, t.FIXES) == [fix("B2")]
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(SIB) == [fix("B1")] and p.out(APP) == [fix("B2")]


def test_a_kill_between_a_push_and_its_record_makes_no_second_push():
    def dies(loop):
        real = loop._git_attempt

        def attempt(*args, root):
            ended = real(*args, root=root)
            if args[0] == "push":
                raise Killed
            return ended
        loop._git_attempt = attempt

    with fixing() as p:
        p.killed(prep=dies)
        assert p.out(APP) == [fix("B1")]
        assert p.pushes == [(APP, False, None)]
        made = p.head(APP, "origin/main")
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == made
        assert p.pushes == [(APP, True, "delivered")]
        assert p.entry("B1")["strike"]["commit"] == made
        assert p.lines()[1:] == [f"landed: B1 {made}"]


def dies_at(*command):
    """The driver gone as it comes to a git command."""
    def prep(loop):
        real = loop.git

        def git(*args, root=None, check=True):
            if args[:len(command)] == command:
                raise Killed
            return real(*args, root=root, check=check)
        loop.git = git
    return prep


def test_no_base_has_the_fixes_before_origin_does():
    """What another session finds in a checkout where the pass is at work: as
    the check reads them, as the wrapper pushes them, and after a kill in
    either. What it commits there meanwhile takes nothing of the pass's
    along (blocking 1 of the review of W6's fixes)."""
    bases = []

    def looks(code, then=lambda *_: None):
        def call(loop, env, log_path):
            root = Path(env["DEV_PUSH_REPO"])
            bases.append(sh(root, "log", "-1", "--format=%s", "main"))
            assert sh(root, "rev-parse", "HEAD") == env["DEV_PUSH_COMMIT"]
            then(loop, env, log_path)
            return code
        return call

    def commits(loop, env, log_path):
        """Another session's commit on the base, made without the checkout."""
        root = Path(env["DEV_PUSH_REPO"])
        sh(root, "update-ref", "refs/heads/main", sh(
            root, "commit-tree", "main^{tree}", "-p", "main", "-m", "theirs"))

    both = conf(app=("before", "push", "follow"))
    with fixing(both, commands={
            SCAN: [looks(1, commits)]}) as p:
        p.stops(4, "delivery_hold")
        assert p.subjects(APP) == ["theirs"] and p.out(APP) == []
        assert p.delivers(commands={
            SCAN: [looks(0)], WRAP: [looks(0, d.pushes())]}) == {
                "B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.subjects(APP) == ["theirs"]
    for how in ({SCAN: [raises(Killed())]}, {WRAP: [raises(Killed())]}):
        with fixing(both, commands=how) as p:
            p.killed()
            assert p.subjects(APP) == [] and p.out(APP) == []
            assert p.delivers(commands={WRAP: [d.pushes()]}) == {
                "B1": "landed"}
    assert not [subject for subject in bases if subject == fix("B1")]


def test_a_kill_before_a_question_on_a_red_build_has_it_asked():
    red = {"script": [fixer("issues", "unplaced")]}
    with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
        assert p.run(prep=d.dies_unasked()) == 130
        p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()]})
        assert p.out(APP) == [fix("B1")] and not p.r.spawned
        assert p.ask["recommend"] == AGAIN


def test_an_interrupt_between_a_questions_record_and_its_exit_has_it_put():
    """The stop is on record and its document written, and nobody registered
    it: the plain command is no answer to it, and starts no build."""
    red = {"script": [fixer("issues", "unplaced")]}
    for cut in (KeyboardInterrupt(), Killed()):
        def dies(loop, cut=cut):
            real = loop._save_state

            def save():
                real()
                if (loop.state.get("fixes") or {}).get("stops"):
                    raise cut
            loop._save_state = save
        with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
            if isinstance(cut, Killed):
                p.killed(prep=dies)
            else:
                with contextlib.suppress(KeyboardInterrupt):
                    p.run(prep=dies)
                assert p.state["exit"]["code"] == 130
            p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()]})
            assert p.out(APP) == [fix("B1")] and not p.r.spawned
            assert p.delivers(commands={FOLLOW: [lists_red(), 0]}) == {
                "B1": "landed"}
            assert len(p.out(APP)) == 2, "and now it is their answer"


def test_a_kill_as_a_test_fixers_commit_is_left_out_is_finished_later():
    """Between the branch that keeps it and the pass's own going back."""
    with fixing(CHECKED, commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                script=[fixer("clean", "in_slice", fixes())]) as p:
        p.stops(4, "delivery_hold")
        p.killed(answer=("leave-out", "no"), prep=dies_at("branch", "-f"))
        p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()]})
        assert p.subjects(APP, "aside/074-fixes")[-1] == "local: src/fix.py"
        assert not sh(p.repos[APP], "branch", "--list", "aside/074-fixes-2")


def test_a_kill_behind_the_round_looks_at_nothing_again():
    """As the events of a failed rollout are struck, with the branches gone or
    kept by then: in a project that does not push, too."""
    dies = {"_close_events": raises(Killed())}
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        with patched(fixes_delivery, **dies):
            p.killed(answer=("leave-out", "the chart is wrong too"))
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert not p.r.did and len(p.state["delivery"]["rounds"]) == 1
    with fixing(conf(push=False)) as p:
        with patched(fixes_delivery, **dies):
            p.killed()
        assert p.delivers() == {"B1": "landed"} and not p.r.did
        assert p.subjects(APP) == [fix("B1")]


def test_a_kill_behind_the_end_begins_no_other_pass():
    """What it had carded is marked `fix now` still, and a pass begun again
    landed what they had just left out."""
    def dies(loop):
        real = loop._fixes_end

        def end(fx):
            real(fx)
            raise Killed
        loop._fixes_end = end

    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        p.killed(answer=("leave-out", "no"), prep=dies)
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "carded"}
        assert not p.r.wrap_up_sessions and p.out(APP) == []
        # the continuation's next pass is one all the same
        close_out.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}


def test_a_kill_in_the_record_enters_each_fix_once():
    with fixing(fixes=TWO) as p:
        real, done = t.run_loop.fixes_landed, []

        def dies(slice_dir, eid, *args, **kw):
            done.append(eid)
            real(slice_dir, eid, *args, **kw)
            raise Killed
        with patched(t.run_loop, fixes_landed=dies):
            p.killed()
        did = p.did(done[0])
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert not p.r.did and p.did(done[0]) == did
        assert p.fx["entries"]["B1"]["commit"] == p.head(SIB)
        assert p.fx["entries"]["B2"]["commit"] == p.head(APP)


def test_a_fixs_migration_beside_one_of_origins_leaves_the_fixes_out():
    """Two on one parent: the slice's is on the fixes' branch, and the base has
    none to hold origin's against."""
    config = CHECKED + ('\n[migrations]\npaths = ["versions/*.py"]\n'
                          'check = "true"\n')
    with fixing(config, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", also=(lambda loop: t.local_commit(
            p.repos[APP], "versions/0002_fix.py"),))
        p.moves(APP, "versions/0002_theirs.py")()
        assert p.delivers() == {"B1": "carded"}
        assert "both sides add migrations" in p.card("B1")
        assert p.out(APP) == ["elsewhere: versions/0002_theirs.py"]


def test_an_edit_on_the_fixes_branch_that_nobody_committed_stops_the_pass():
    """A person clears what the check found there and forgets the commit: the
    fix went out without their correction."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        root = p.repos[APP]
        sh(root, "checkout", "-q", t.FIXES)
        (root / "a.txt").write_text("the address taken out\n")
        assert "uncommitted changes" in p.stops(3, "blocked")["details"]
        assert (root / "a.txt").read_text() == "the address taken out\n"
        assert p.out(APP) == []


def test_a_landing_with_one_of_its_commits_left_out_is_carded():
    """Somebody pushed the first of the two over a stop, and the operator left
    the rest out. Recorded as landed, nobody hears of the second again."""
    with tempfile.TemporaryDirectory() as tmp, t.plain_git():
        w = t.left_out_world(tmp)
        with patched(fixes_delivery, _round=raises(KeyboardInterrupt)):
            assert t.fixes_to_exit(t.FixesLoop(
                w.slice_dir, [], repo_root=w.repo)) == 130
        left = sh(w.repo, "rev-parse", t.FIXES)
        sh(w.repo, "push", "-q", "origin", f"{t.FIXES}~1:main")
        r = t.FixesLoop(w.slice_dir, [], repo_root=w.repo)
        r.fixes_answer = (fixes_delivery.LEAVE_OUT, "not the second one")
        assert t.fixes_to_exit(r) == 0
        ent = t.load_state(w.slice_dir)["fixes"]["entries"][w.event]
        assert ent["state"] == "carded" and left[:12] in ent["reason"]
        assert not t.entry_in(w.slice_dir, "B2")["strike"]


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
