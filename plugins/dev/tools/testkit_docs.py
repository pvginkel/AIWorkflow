"""The doc-writer over real git: what its session writes, and the world's run up to a stop in it or
to Pilot's halt before it. Stdlib only.
"""

import close_out_edits
from testkit_driver import PROJECT
from testkit_git import sh
from testkit_loop import (
    RealGitLoop,
    SpawningRealLoop,
    V,
    halt_file,
    raises_the_halt,
    run_real,
    run_to_exit,
)
from testkit_script import coded, committing_in, pushes_the_slice
from testkit_slice import DOCS, append_phase, reported, with_state
from testkit_wrap_up import WRAP


def documents(*edits, also=()):
    """A doc-writer's step: a commit per edit, (root, rel, text, subject),
    each reported in its verdict; then each of `also`, called with the
    loop."""
    verdict = {**V["doc_done"][1], "commits": []}

    def effect(loop):
        for root, *edit in edits:  # noqa: F402
            committing_in(root, *edit)(loop)
            verdict["commits"] += reported(root, sh(root, "rev-parse", "HEAD"))
        for step in also:
            step(loop)
    return "doc-writer", verdict, effect


def half_a_page(root):
    (root / "chart.yaml").write_text("chart: 2 # half a page\n")


def stopped_in_the_docs(slice_dir, repo, sib, session, *left,
                        target=PROJECT):
    """The world's run up to a stop in its doc-writer, whose session has
    committed a page and left what `left`, called with the loop, does; then
    the phase P3 on `target`, added over the stop."""
    def stops(loop):
        raise KeyboardInterrupt

    r = RealGitLoop(slice_dir, [
        *coded(repo, sib),
        (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                       "docs: the app", *left, stops))],
        repo_root=repo)
    assert run_to_exit(r) == 130
    assert sh(repo, "branch", "--show-current") == DOCS
    with_state(slice_dir, in_flight={
        "phase": None, "role": "doc-writer", "round": 1,
        "verdict_path": str(slice_dir / "doc_phase_result.json"),
        "session": session, "started_at": "t"})
    append_phase("3", "Added over the stop", target)(r)


def halted_before(tmp, slice_dir, repo, sib, over_the_halt, step="docs",
                  **resumed):
    """The world run up to Pilot's halt, which stands before the doc-writer's
    session, or the wrap-up's; `over_the_halt` done; then the resume, to its
    end. Its loop."""
    with halt_file(tmp) as halt:
        [*phases, review] = coded(repo, sib)
        if step == "docs":
            close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="the test")
        r = SpawningRealLoop(slice_dir, [*phases, (
            *review, raises_the_halt(halt))], repo_root=repo)
        assert run_real(r) == 7
        assert sh(repo, "branch", "--show-current") == {
            "docs": DOCS, "wrap-up": WRAP}[step]
        over_the_halt(r)
        halt.unlink()
        r2 = SpawningRealLoop(slice_dir, [
            (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                           "docs: the app")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, **resumed)
        assert run_real(r2) == 0 and not r2.script
        return r2
