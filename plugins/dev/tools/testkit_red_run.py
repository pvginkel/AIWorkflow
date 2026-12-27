"""The full test run after the phases, with a red row in it to route: the loop whose rows carry the
facts a test gives them, the steps of its script, and a run stopped on the operator's question.
Stdlib only.
"""

import contextlib
import io

from testkit_loop import ScriptedLoop, V, run_to_exit
from testkit_slice import T_OLD, kc_said, make_slice, pytest_red

RED = ("app", "test")
# The driver's own runs of a red row's failing tests, by where they put it.
TESTS = {
    "in_slice": [{"test": "a.spec › adds", "tree": "red", "base": "green",
                  "placed": "phase"}],
    "before_slice": [{"test": "a.spec › adds", "tree": "red", "base": "red",
                      "placed": "older"}],
}


def rerun(outcome="red", placed=None):
    """A red row's re-run: `outcome`, and where its failing tests ran on the
    commit before the slice as well, where they put it."""
    if placed is None:
        return {"outcome": outcome, "log": "/logs/rerun.log",
                "duration_s": 1, "reds": None}
    return {"outcome": outcome, "log": "/logs/rerun.log", "duration_s": 1,
            "list": "/logs/listed.txt", "tests": TESTS[placed],
            "base": {"sha": "base123", "log": "/logs/base.log",
                     "duration_s": 1}}


def fixer(outcome, placed=None, target=None, summary="measured", effect=None):
    """A test-fixer's step."""
    verdict = {"outcome": outcome, "summary": summary}
    verdict.update({k: v for k, v in (("placed", placed), ("target", target))
                    if v})
    return ("test-fixer", verdict, *([effect] if effect else []))


# What a suite prints of the one test it is red on, as its runner sums it up.
SAYS = kc_said("app", "FAILED", *pytest_red(T_OLD))


class RedLoop(ScriptedLoop):
    """ScriptedLoop whose red sweep rows carry the fields a test gives them:
    `row_facts`, (component, verb) → the row's own; and whose suites print
    `says` where they are red, here as on the commit before the slice."""

    def __init__(self, slice_dir, script, row_facts=None, says="", **kw):
        super().__init__(slice_dir, script, **kw)
        self.row_facts = dict(row_facts or {})
        self.says = says

    def _base_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._base_exec(argv, cwd, log_file, env)
        log_file.write(self.says if rc_ == 1 else "")
        return rc_

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        row = super()._run_sweep_cmd(root, component, verb, out_dir,
                                     component_dir)
        if row["outcome"] == "red":
            row.update(self.row_facts.get((component, verb), {}))
            with open(row["log"], "a") as log_file:
                log_file.write(self.says)
        return row


def fixed(*reds, head=None):
    """A step's effect: the reds are gone, and HEAD at `head` where the step
    committed."""
    def effect(loop):
        loop.sweep_reds -= set(reds)
        if head:
            loop.fake_git.head = head
    return effect


def work(head, *then):
    """A code-writer's round: done, HEAD moved, and what else it did."""
    def effect(loop):
        loop.fake_git.head = head
        for step in then:
            step(loop)
    return (*V["exec_done"], effect)


def ran(loop):
    """The run to its end, its announcements kept off the suite's output."""
    with contextlib.redirect_stdout(io.StringIO()):
        return run_to_exit(loop)


def base_suites(loop):
    """The components whose suite ran whole on the commit before the slice."""
    return [argv[-1] for argv, _ in loop.base_runs]


def asked(tmp, **kw):
    """A run stopped on a suite red again after its red phase."""
    slice_dir, repo = make_slice(tmp)
    r = RedLoop(slice_dir, [
        V["exec_done"], fixer("issues", "in_slice", summary="red 5 of 5"),
        work("red2")], repo_root=repo, sweep_reds={RED}, **kw)
    assert ran(r) == 4
    return slice_dir, repo, r


def reviewed_twice(*effects):
    """A script whose first review funds a fix phase, `effects` its round's."""
    finding = {"id": "F1", "severity": "major", "impact": "blocking",
               "category": "correctness", "anchor": "failing-test",
               "summary": "off by one"}
    return [V["exec_done"],
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": [finding]}),
            work("fix2", *effects), V["review_signoff"]]


ADDED = "\n### P2 — Added\n\nTarget: app\n"


def adds_a_phase(loop):
    """The operator's edit, made while a session runs."""
    loop.plan_path.write_text(loop.plan_path.read_text() + ADDED)
