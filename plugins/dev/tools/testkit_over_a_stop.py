"""A slice's whole run at Delivery's door, stopped in one of its rounds and taken
up again, over real git, and what became of an edit that somebody made there.
Stdlib only.
"""

import contextlib
from pathlib import Path

import close_out_routes
import kc_session
import loop_git
from testkit_delivery import DoorLoop, conf, door, quiet
from testkit_driver import PROJECT, patched
from testkit_git import sh
from testkit_loop import SpawningLoop, V, run_to_exit
from testkit_slice import append_phase, put_asides

CHART = ".kubecoder/project.yaml"      # what Deploy has of its own

SUITE = (PROJECT, "test")
# A project with a doc phase beside its delivery.
CONF = conf().replace("[doc_phase]\nenabled = false",
                      '[doc_phase]\nplan = "doc-plan.md"')
AS_LEFT = "The working tree is exactly as you left it."


class Loop(SpawningLoop, DoorLoop):
    """Delivery's loop with the real `_spawn`, so that a round a stop cut short
    is on record as the driver leaves it. A red suite is App's. `prep` is a call
    made with the loop before it runs."""

    def __init__(self, slice_dir, script, prep=None, **kw):
        super().__init__(slice_dir, script, **kw)
        if prep:
            prep(self)

    def run(self):
        with patched(kc_session, run_kc_session=self.run_kc_session):
            return super().run()

    def _run_sweep_cmd(self, root, *args, **kw):
        reds = self.sweep_reds
        if Path(root) != self.repo_root:
            self.sweep_reds = set()
        try:
            return super()._run_sweep_cmd(root, *args, **kw)
        finally:
            self.sweep_reds = reds

    def _nudge(self, prompt, cwd, *args, **kw):
        """A session that is told to commit what is there does."""
        commits_all(Path(cwd))(self)


@contextlib.contextmanager
def the_run(**kw):
    """A run at Delivery's door, one commit in App to go out and none in
    Deploy, in a project with a doc phase."""
    with door(config=CONF, loop=Loop, ahead=("App",), **kw) as d:
        yield d


def gone(*does, killed=False):
    """An effect: the driver ends there, behind what `does` did: at an
    interrupt, or `killed`, with nothing more on disk."""
    def effect(loop, *args, **kw):
        for step in does:
            step(loop)
        if killed:
            loop._save_state = loop._record_exit = lambda *a, **kw: None
        raise KeyboardInterrupt
    return effect


def cut(name, does=(), **kw):
    """A `prep`: the driver ends where it calls its method `name`, behind what
    `does` did."""
    def prep(loop):
        setattr(loop, name, lambda *args, **more: gone(*does, **kw)(loop))
    return prep


def at_work(role, *does, **kw):
    """The session of `role` that the driver ends in."""
    return role, "", gone(*does, **kw)


def resumed(d, script=(), **kw):
    """The next driver, on what the one before it left on disk: its exit code."""
    d.r = d.loop(script, resume=True, loop=Loop, **kw)
    return quiet(lambda: run_to_exit(d.r))


def commits_all(root, path="src/fix.py"):
    """An effect: a session's file, committed with all else that is there."""
    def effect(loop):
        (root / path).parent.mkdir(exist_ok=True)
        (root / path).write_text("the session's\n")
        sh(root, "add", "-A")
        sh(root, "commit", "-qm", f"session: {path}")
        loop.sweep_reds.clear()
    return effect


def stopped_at(d, at, script=(), **kw):
    """The run from `at`, which is the full test run, red in App, or Delivery,
    its first gate red, up to where `script` or `prep` ends its driver."""
    if at == "sweep":
        d.r.state["gate_sweep"] = None
        kw = {"sweep_reds": {SUITE}, **kw}
    else:
        script, kw = [V["doc_done"], *script], {"delivery_gates": [False], **kw}
    code = d.runs(script, at=at, **kw)
    assert not d.r.script
    return code


def stands(root):
    """What is uncommitted in `root`, what of it is staged, and all it holds."""
    return (sh(root, "status", "--porcelain"), sh(root, "diff", "--cached"),
            loop_git.content_tree(root))


def is_aside_alone(d, root, text):
    """What was edited by hand in `root`, `text`, is in one patch that the
    report asks the operator about, and in no commit and no tree."""
    [row], [event] = put_asides(d.slice_dir)
    assert row["repo"] == str(root)
    assert f"+{text}" in Path(row["patch"]).read_text()
    assert Path(row["patch"]).name in "\n".join(event["body"])
    assert close_out_routes.route(event)[0] == "operator:risk"
    assert not sh(root, "log", "--all", f"-S{text}", "--format=%s")
    assert not sh(root, "status", "--porcelain")


def rest(at):
    """The sessions of the run behind a test-fixer's round there."""
    return [*([V["doc_done"]] if at == "sweep" else []), V["test_clean"]]


def phase_two(d):
    append_phase("2", "More")(d.r)
