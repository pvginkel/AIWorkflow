"""The steps of a scripted run beyond a role's plain verdict (`V`, testkit_loop.py): what a
session leaves behind it, the test-fixer's hand-backs, and the tails that go with them.
Stdlib only.
"""

import json
from pathlib import Path

from testkit_driver import PROJECT
from testkit_git import commit_file, sh
from testkit_loop import EXITED, TAIL, TIMED_OUT, V
from testkit_slice import reported

# The CLI's stopped-task recovery answering a resume in the model's place.
SWALLOWED = "No response requested."


def timed_out_after(verdict):
    """A script step whose session wrote its verdict and *then* wedged: the
    turn never returns, but the work and the verdict are already on disk."""
    return (TIMED_OUT, verdict)


def exited_with(returncode, verdict):
    """A script step whose session wrote its verdict and then died on a
    non-zero exit — a SIGTERM'd worker, a send the harness lost after the
    turn."""
    return (EXITED, returncode, verdict)


def dirties(porcelain=" M src/app.py"):
    """A script step's effect: the session left uncommitted work behind."""
    def effect(loop):
        loop.fake_git.dirty = porcelain
    return effect


def commits(loop):
    """A script step's effect: the session committed — the tree is clean."""
    loop.fake_git.dirty = ""


def records_verdicts(loop):
    """A step's effect: every criterion in verification.json gets a `pass`
    with its rationale and evidence — what the test agent's round records
    before the driver checks."""
    data = json.loads(loop.verification_path.read_text())
    for item in data["items"]:
        item.update(verdict="pass", rationale="Shown.",
                    evidence=["src/app.py: `ok = True`"])
    loop.verification_path.write_text(json.dumps(data))


# TAIL for a slice with criteria: its acceptance round records their verdicts.
VERDICT_TAIL = [V["doc_done"], (*V["test_clean"], records_verdicts)]

# A red phase gate goes to the test-fixer first (`_gate_fixer`): its
# hand-back of a red it leaves to the executor's fix round.
FIXER_ISSUES = ("test-fixer", {"outcome": "issues",
                               "summary": "the phase's change broke it"})

# Its hand-backs of a red of the full test run, by where it put it: a red
# nobody placed is noted, the slice's own becomes a red phase (red_run.py).
FIXER_UNPLACED = ("test-fixer", {"outcome": "issues", "placed": "unplaced",
                                 "summary": "never red here again"})
FIXER_IN_SLICE = ("test-fixer", {"outcome": "issues", "placed": "in_slice",
                                 "summary": "the slice's change broke it"})

# The tail after a red of the full test run that nobody placed: the driver
# notes it, and the slice review, the test and the docs go on over it.
RED_TAIL = [FIXER_UNPLACED, V["review_signoff"], *TAIL]


def mends(*rows):
    """A red phase's effect: its commands (component, verb) are red no more,
    every one of the sweep's where none is named."""
    def effect(loop):
        loop.sweep_reds -= set(rows) or set(loop.sweep_reds)
    return effect


def fixer_commits(head="fixer1"):
    """A test-fixer step's effect: it committed its fix — HEAD moves."""
    def effect(loop):
        loop.fake_git.head = head
    return effect


# The test-fixer's `clean`, its fix committed: the gate runs again on it.
FIXER_FIXES = ("test-fixer", {"outcome": "clean", "summary": "fixed the race"},
               fixer_commits())

DONE = {"outcome": "done", "summary": "built"}


def write_review_file(text="findings\n"):
    def effect(loop):
        reviews = loop.slice_dir / "review"
        reviews.mkdir(parents=True, exist_ok=True)
        (reviews / "code_review_r1.md").write_text(text)
    return effect


def fixes_the_suite(loop):
    """A step's effect: the session committed a fix — HEAD moves — and the
    suite is green on it."""
    loop.fake_git.head = "fix456"
    loop.sweep_reds.discard((PROJECT, "test"))


DONE, SIGNOFF, CLEAN = (
    {"outcome": outcome, "summary": "ok"}
    for outcome in ("done", "signoff", "clean"))


def sweep_fix(sha="f1" * 20, head="fixer1", repo=None):
    """The test-fixer's `clean` on a sweep's red: it committed its fix, and
    its verdict reports the commit, made in `repo`, else in the loop's own
    (which a verdict written before the effect runs cannot take)."""
    verdict = {"outcome": "clean", "summary": "the new order",
               "placed": "in_slice", "target": PROJECT,
               "commits": reported(repo, sha) if repo else []}

    def effect(loop):
        if repo is None:
            verdict["commits"] = reported(loop.repo_root, sha)
        loop.fake_git.head = head
    return ("test-fixer", verdict, effect)


def committing_in(root, rel, text, subject, *also):
    """A step's effect: a commit in `root`, on the branch checked out there,
    then each of `also`, called with the loop."""
    def effect(loop):
        (Path(root) / rel).parent.mkdir(exist_ok=True)
        commit_file(root, rel, text, subject)
        for step in also:
            step(loop)
    return effect


def coded(repo, sib):
    """The world's two phases and their review."""
    return [(*V["exec_done"], committing_in(repo, "app.py", "app = 2\n",
                                            "P1: the app")),
            (*V["exec_done"], committing_in(sib, "chart.yaml", "chart: 2\n",
                                            "P2: the chart")),
            V["review_signoff"]]


def pushes_the_slice(*roots):
    """The test agent's effect: each repo's base on its origin, its criteria
    ruled."""
    def effect(loop):
        for root in roots:
            sh(root, "push", "-q")
        records_verdicts(loop)
    return effect


def rewrites_rc(config):
    """A script step's effect: the session rewrote the repo's
    `.aiworkflowrc`."""
    def effect(loop):
        (loop.repo_root / ".aiworkflowrc").write_text(config)
    return effect
