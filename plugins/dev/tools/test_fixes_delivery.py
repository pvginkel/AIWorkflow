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
import json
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
    spent). It holds the driver to what is so of every push whatever the test:
    `broken` names a push of a commit no gate let through, or that the
    project's check did not pass, and a push made or followed without the
    lease."""

    gate_cmd = "kc project test --project app"

    def __init__(self, *args, without=(), **kw):
        super().__init__(*args, **kw)
        self.without, self.ran_without = list(without), []
        self.gated, self.checked, self.broken = set(), set(), []

    def _base_run(self, phase_id, target, sha, red, log_path, *args, **kw):
        if phase_id != "without":
            return super()._base_run(phase_id, target, sha, red, log_path,
                                     *args, **kw)
        self.ran_without.append((Path(target.git_root).name, sha))
        Path(log_path).write_text("without the fixes\n")
        green = self.without.pop(0) if self.without else True
        return dict.fromkeys(red, "green" if green else "red")

    def _run_doc_gate(self, ds, *args, root=None, **kw):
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
            self.checked.add((str(cwd), env["DEV_PUSH_COMMIT"]))
        return code

    def _git_attempt(self, *args, root):
        if args[0] == "push":
            self._has_lease(f"the push of {root}")
            at = str(root), sh(root, "rev-parse", args[2])
            if at not in self.gated:
                self.broken.append(f"{at} pushed with no gate over it")
            if self.cfg.delivery_for(root).before and at not in self.checked:
                self.broken.append(f"{at} pushed past the check")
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
        return (t.FIXES_DONE, t.doing(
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
        try:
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
            t.run_loop, WORKTREE_ROOT=Path(tmp) / "worktrees"):
        yield Pass(tmp, *args, **kw)


def fix(eid):
    """The subject of the session's commit for `eid`."""
    return f"{eid}: the ruled change"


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
                "area": given.pop("area", "plain"), "repo": "repo"}, **given)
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
        made = []

        def writes(loop):
            made.append(t.commit_file(p.w.specs, "design.md", "it says ready\n",
                                      fix("B1")))
        assert p.delivers(wrap_ups=[(t.FIXES_DONE, writes)]) == {"B1": "landed"}
        assert not p.r.did and not p.state["delivery"]["rounds"]
        assert p.fx["entries"]["B1"]["commit"] == made[0]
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
    def pushes(loop, env, log_path):
        sh(env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
        return 1

    with fixing(conf(app=("push", "follow")), commands={WRAP: [pushes]}) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{WRAP} {APP}", f"{FOLLOW} {APP}"]
        assert p.out(APP) == [fix("B1")]


# -- origin moved --------------------------------------------------------------

def test_an_origin_that_moved_is_taken_in_and_the_fixes_gated_again_on_it():
    """In a project that has the driver take no origin too: its test phase's
    session does that, and the pass has none."""
    for config in (conf(), conf(take=False, lease=False, table=False)):
        with fixing(config) as p:
            theirs, made = [], []
            assert p.delivers(also=[
                p.moves(APP, tips=theirs),
                lambda _, p=p, made=made: made.append(p.head(APP, t.FIXES))
            ]) == {"B1": "landed"}
            now = p.head(APP)
            assert p.head(APP, "main~1") == theirs[0] and now != made[0]
            assert p.out(APP) == ["elsewhere: theirs.txt", fix("B1")]
            # one gate before origin came in, and at least one after it
            assert p.r.did[:2] == [f"gate {APP}"] * 2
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
        assert f"`{p.start[APP]}`, the commit of main that the fixes stand on" \
            in said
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
    """Red on what the first one's build committed there, which its base keeps:
    it is on origin."""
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
        assert p.kept_on_its_branch(APP, fix("B2"), at=theirs[0])
        assert p.fx["outcome"] == "partial"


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
        held = p.head(APP)
        (p.repos[APP] / "a.txt").write_text("a\nwith nothing of production\n")
        sh(p.repos[APP], "commit", "-qa", "--amend", "--no-edit")
        cleared = p.head(APP)
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == cleared != held
        assert p.fx["entries"]["B1"]["commit"] == cleared
        assert p.entry("B1")["strike"]["commit"] == cleared


def test_a_commit_taken_out_over_the_hold_is_recorded_as_none_that_landed():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers() == {"B1": "carded"}
        assert not p.pushes and p.out(APP) == []
        assert p.head(APP) == p.start[APP]
        assert "taken out of the base" in p.card("B1")
        assert p.lines()[1].startswith("carded: B1")


def test_one_of_two_commits_taken_out_over_the_hold_is_carded_alone():
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.out(APP) == [fix("B1")]
        assert "taken out of the base" in p.card("B2")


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
        assert p.out(APP) == [] and p.subjects(APP) == [fix("B1")]
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_command_that_cannot_tell_is_run_again_and_nothing_is_pushed_twice():
    with fixing(commands={FOLLOW: [3, 3]}) as p:
        p.stops(3, "blocked")
        assert p.steps == [f"push {APP}"] + [f"{FOLLOW} {APP}"] * 2
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert p.pushes == [(APP, True, "delivered")]


def test_a_test_fixer_that_is_blocked_stops_the_pass():
    """Something outside the tree. Once it is put right the red has its round
    again, or is gone."""
    red = {"delivery_gates": [False] * 2, "script": [fixer("blocked")]}
    with fixing(**red) as p:
        p.stops(3, "blocked")
        assert p.out(APP) == [] and p.subjects(APP) == [fix("B1")]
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
            assert p.out(APP) == [] and p.subjects(APP) == [fix("B1")]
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

def test_a_commit_made_on_the_base_over_a_stop_goes_out_with_the_fixes():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        t.local_commit(p.repos[APP], "hotfix.txt")
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: hotfix.txt"]
        assert not p.entered() and not sh(p.repos[APP], "branch", "--list",
                                          "aside/*")


def test_fixes_that_another_commit_stands_on_stay_though_left_out():
    """By the operator's word, and by a red the command taken up again met:
    taking them out would rewrite what somebody else made."""
    for kw in ({"answer": ("leave-out", "no")},
               {"delivery_gates": [False] * 2,
                "script": [fixer("issues", "in_slice")]}):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold")
            made, hotfix = p.head(APP), t.local_commit(p.repos[APP], "hot.txt")
            assert p.delivers(**kw) == {"B1": "carded"}
            assert p.head(APP) == hotfix and p.out(APP) == []
            assert p.fx["repos"][str(p.repos[APP])]["stands"] is True
            assert not p.entered() and not sh(p.repos[APP], "branch", "--list",
                                              "aside/*")
            assert "stays on the base branch" in p.card("B1")
            assert f"goes out with the next push there: `{made[:12]}` in " \
                f"{APP}" in p.card("B1")


def test_a_commit_taken_off_again_over_a_later_stop_holds_no_fix_in_the_base():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        t.local_commit(p.repos[APP], "hot.txt")
        p.stops(4, "delivery_hold", commands={SCAN: [1]})
        sh(p.repos[APP], "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"))


def amended_and_left_out(p, *how):
    """The fix amended by hand over the stop, and then left out: its subject."""
    p.stops(4, "delivery_hold")
    (p.repos[APP] / "a.txt").write_text("a\nwith no address\n")
    sh(p.repos[APP], "commit", "-qa", "--amend", *how)
    [subject] = p.subjects(APP)
    assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
    return subject


def test_a_fix_amended_over_a_stop_comes_out_of_the_base():
    """What the check found may be in it still, and would go out with the next
    push of that repo."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        subject = amended_and_left_out(p, "--no-edit")
        assert p.out(APP) == [] and p.kept_on_its_branch(APP, subject)


def test_a_fix_reworded_over_a_stop_comes_out_of_the_base_too():
    """Its subject names its entry still, which is how the record knows it."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        subject = amended_and_left_out(p, "-m", "B1: the change, no address")
        assert p.out(APP) == [] and p.kept_on_its_branch(APP, subject)


def test_a_test_fixers_commit_that_did_not_go_out_is_no_other_hands():
    """Made on a red build of what is on origin, and held by the check: it is
    the pass's own, and goes with what is left out."""
    with fixing(conf(app=("before", "follow")),
                commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                script=[fixer("clean", "in_slice", fixes())]) as p:
        p.stops(4, "delivery_hold")
        first = p.head(APP, "main~1")
        assert p.subjects(APP) == [fix("B1"), "local: src/fix.py"]
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")]
        assert p.kept_on_its_branch(APP, "local: src/fix.py", at=first)


def shares(p):
    """The sibling is a repo that sessions share: the pass commits on its base,
    and another session does too. What the pass's session does."""
    state = p.state
    state["shared_repos"] = [str(p.repos[SIB])]
    (p.slice_dir / "state.json").write_text(json.dumps(state))

    def session(loop):
        t.fix_in(p.repos[APP], "B2")(loop)
        t.commit_file(p.repos[SIB], "chart.yaml", "new\n", fix("B1"))
        t.commit_file(p.repos[SIB], "other.yaml", "o\n", "another session's")
    return [(t.FIXES_DONE, session)]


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
        assert f"next push there: `{made[:12]}` in {SIB}" in p.card("B1")
        assert "next push" not in p.card("B2")


def test_another_runs_checkout_is_not_moved():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        root = p.repos[APP]
        p.stops(4, "delivery_hold")
        sh(root, "checkout", "-q", "-b", "phase/080-p1", p.start[APP])
        p.stops(3, "blocked")
        assert not p.r.did and p.subjects(APP) == [fix("B1")]
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "phase/080-p1"
        # left out, the base goes back under it, and its edits stay
        (root / "b.txt").write_text("another run's edit\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.head(APP) == p.start[APP] == p.head(APP, "HEAD")
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "phase/080-p1"
        assert (root / "b.txt").read_text() == "another run's edit\n"
        assert p.subjects(APP, t.FIXES) == [fix("B1")]
        assert not (p.slice_dir / "set-aside").exists()


def another_run_pushes(p):
    """Another run in the same checkout: it takes a moved origin under what
    stands on the base, commits on top and pushes the whole. The fix's new
    sha."""
    root = p.repos[APP]
    p.moves(APP)()
    t.local_commit(root, "their_work.txt")
    sh(root, "pull", "-q", "--rebase", "origin", "main")
    sh(root, "push", "-q", "origin", "main")
    return p.head(APP, "main~1")


def test_a_fix_another_run_rebased_and_pushed_is_recorded_as_origin_has_it():
    """Behind a check that held it, and behind a push that was refused."""
    for config, kw, stop in (
            (CHECKED, {"commands": {SCAN: [1]}}, (4, "delivery_hold")),
            (conf(), {"prep": refuses}, (3, "blocked"))):
        with fixing(config) as p:
            p.stops(*stop, **kw)
            made = p.head(APP)
            now = another_run_pushes(p)
            assert now != made
            assert p.delivers() == {"B1": "landed"}
            assert f"push {APP}" not in p.steps
            assert p.fx["entries"]["B1"]["commit"] == now
            assert "not on its upstream" not in p.did("B1")


def test_a_push_somebody_makes_by_hand_over_a_stop_is_followed_too():
    """What is followed is every commit that reached origin, whoever pushed it:
    here before the driver had come as far as a push of its own."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "push", "-q", "origin", "main")
        p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert p.delivers() == {"B1": "landed"}
        assert "followed to their end" in p.did("B1")


def test_what_was_left_out_is_owed_no_follow_by_a_later_pass():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert not p.state["delivery"]["unsettled"]


def test_a_fix_another_run_pushed_is_not_left_out_any_more():
    """What is on origin can not be: the answer came too late."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        now = another_run_pushes(p)
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "landed"}
        assert p.fx["entries"]["B1"]["commit"] == now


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
    # left out over them: out of the tree, and kept beside the slice
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"))
        [patch] = (p.slice_dir / "set-aside").glob("*.patch")
        assert "+b, by hand" in patch.read_text()
        [event] = p.entered()
        assert "uncommitted edits" in " ".join(event["body"])


# -- a kill --------------------------------------------------------------------

def test_a_kill_between_the_merge_and_the_first_round_loses_nothing():
    with fixing(fixes=TWO) as p:
        with patched(fixes_delivery, _round=raises(Killed())):
            p.killed()
        assert p.subjects(APP) == [fix("B2")] and p.out(APP) == []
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
        made = p.head(APP)
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == made
        assert p.pushes == [(APP, True, "delivered")]
        assert p.entry("B1")["strike"]["commit"] == made
        assert p.lines()[1:] == [f"landed: B1 {made}"]


def test_a_kill_as_the_fixes_are_taken_out_is_finished_by_the_next_command():
    """Between the branch that keeps them and the base going back."""
    def dies(loop):
        real = loop.git

        def git(*args, root=None, check=True):
            if args[:2] == ("reset", "--hard"):
                raise Killed
            return real(*args, root=root, check=check)
        loop.git = git

    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        p.killed(answer=("leave-out", "no"), prep=dies)
        assert p.subjects(APP) == [fix("B1")]
        assert p.delivers() == {"B1": "carded"}
        assert not p.r.did and p.kept_on_its_branch(APP, fix("B1"))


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
