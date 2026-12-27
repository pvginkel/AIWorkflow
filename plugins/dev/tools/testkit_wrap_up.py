"""A run round its wrap-up: the session's work on disk, and the repos it works in. Stdlib
only.
"""

import json

import close_out_edits
from testkit_loop import V
from testkit_script import committing_in
from testkit_slice import DOCS

WRAP = "phase/074-wrap-up"
WRAP_DONE = {"outcome": "done", "summary": "fixed B1", "fixed": ["B1"],
             "words": ["P2"], "left": [], "unknown_key": "ignored"}


# The commit of `wrap_up_fixes` in the primary repo, and the one in a sibling.
W1, SW1 = "a1" * 20, "5a" * 20


def model_repos(loop, repo, *siblings):
    """FakeGit's ref model for the repos the wrap-up works in, switched on
    at the hand-back before it: each repo's base, its origin level with
    it. The full test run on record was made on those bases."""
    g = loop.fake_git
    for root, base in ((repo, "m0"), *((sib, "s0") for sib in siblings)):
        loop.state["gate_sweep"]["commits"][str(root)] = base
        for rec in loop.state.get("noted_reds") or ():
            if rec["repo"] == str(root):
                rec["head"] = base
        g.refs[str(root)] = {"main": base, "origin/main": base}
        g.dirty_roots[str(root)] = ""
        g.branch_at[str(root)] = "main"
        g.toplevels[str(root)] = str(root)


def pushes_all(loop):
    """The test agent's push, in the ref model: every origin level with its
    base."""
    for refs in loop.fake_git.refs.values():
        refs["origin/main"] = refs["main"]


def wrap_script(repo, *siblings):
    """A run round its wrap-up: the reviewer's hand-back switches the ref
    model on, the doc-writer commits `d1` on its branch, and the test agent
    pushes."""
    return [V["exec_done"],
            (*V["review_signoff"],
             lambda loop: model_repos(loop, repo, *siblings)),
            (*V["doc_done"],
             lambda loop: loop.fake_git.commit_on(repo, DOCS, "d1")),
            (*V["test_clean"], pushes_all)]


def wrap_up_fixes(repo=None, sib=None, then=None):
    """The wrap-up's session on disk: a commit on its branch in each repo
    given, B1 struck naming it — and `then`, whatever else it did."""
    def effect(loop):
        loop.store_at_dispatch = json.loads(
            (loop.slice_dir / "close-out.json").read_text())
        if repo:
            loop.fake_git.commit_on(repo, WRAP, W1)
        if sib:
            loop.fake_git.commit_on(sib, WRAP, SW1)
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up",
                                     commit=W1)
        if then:
            then(loop)
    return effect


def reworded(slice_dir):
    """The wrap-up's: the criterion worded as the plan has it."""
    path = slice_dir / "verification.json"
    path.write_text(path.read_text().replace("says 5", "says 6"))


def wraps_up(repo, sib, *also):
    """The wrap-up's session in the world: B1 fixed in each repo and struck,
    the criterion reworded, then each of `also`."""
    def effect(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up")
        reworded(loop.slice_dir)
        for step in also:
            step(loop)
    return (WRAP_DONE, committing_in(
        repo, "app.py", "app = 3\n", "B1: the page", committing_in(
            sib, "chart.yaml", "chart: 3\n", "B1: the chart", effect)))


def criterion(slice_dir):
    [item] = json.loads(
        (slice_dir / "verification.json").read_text())["items"]
    return item["description"]
