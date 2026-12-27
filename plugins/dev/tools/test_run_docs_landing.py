"""Tests for run_docs_landing.py: the doc branch merged, the commits the writer made elsewhere, and
a repo or a branch it left otherwise than it should.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_docs_landing.py` or via pytest.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import kc_environment  # noqa: E402
from testkit_docs import documents, half_a_page, stopped_in_the_docs  # noqa: E402
from testkit_driver import Bailout, patched  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import VERDICT_TAIL, coded, committing_in, pushes_the_slice  # noqa: E402
from testkit_slice import (  # noqa: E402
    DOCS,
    append_phase,
    doc_phase_resume,
    doc_run,
    flat,
    landed_in,
    load_state,
    make_sibling,
    make_slice,
    pushes,
    put_asides,
    rc,
    reported,
    sibling_phase_slice,
    tail_world,
    with_state,
)

# -- the doc phase: its branch and its landing --------------------------------

def test_doc_phase_runs_on_branch_and_driver_lands_it():
    """Merged into the local base with no gate and no push, whatever the base
    has that origin lacks: it is ahead by the whole slice."""
    for config in (rc(), rc(push=False), rc(test=False, push=False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            ahead = []

            def on_its_branch(loop, ahead=ahead, repo=repo):
                ahead.append(loop.fake_git.branch_at[str(repo)])

            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"],
                (*V["doc_done"], on_its_branch), V["test_clean"]],
                repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert ahead == [DOCS]
            assert r.doc_gate_calls == []
            calls = [c for root, c in r.fake_git.calls if root == repo]
            cut = calls.index(("checkout", "-b", DOCS, "main"))
            assert calls[calls.index(("rebase", "main"), cut) + 1:][:4] == [
                ("rev-list", "--reverse", f"main..{DOCS}"),
                ("checkout", "main"), ("merge", "--ff-only", DOCS),
                ("branch", "-D", DOCS)]
            assert ("rebase", "origin/main") not in calls
            assert pushes(r) == []
            assert load_state(slice_dir)["doc_phase"]["stage"] == "done"


def test_a_doc_branch_that_does_not_rebase_onto_the_base_blocks():
    """A commit made on the base by hand while the run stood stopped at the
    landing, in the docs' way: the rebase is undone, and nothing merged."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.branches.add(DOCS)
        r.fake_git.fails.add(("rebase", "main"))
        try:
            r._land_doc_branch(doc_run("landing"), DOCS, "main")
        except Bailout as exc:
            assert exc.reason == "blocked"
            assert (f"the doc branch {DOCS} does not rebase cleanly onto "
                    "main") in exc.details
        else:
            raise AssertionError("a conflict must bail")
        assert [c for _, c in r.fake_git.mutations("rebase")] == [
            ("rebase", "main"), ("rebase", "--abort")]
        for verb in ("merge", "push"):
            assert not r.fake_git.mutations(verb), f"{verb} ran anyway"


def test_a_primary_left_dirty_at_the_docs_landing_stops_the_run():
    """Nothing is merged over work no commit holds. The resume, once it is
    gone, lands the docs that stand on their branch."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, doc_phase=doc_run(
            "landing", phases=["1"], session="sess-old"))
        for left, code in ((" M src/app.py", 3), ("", 0)):
            r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                             repo_root=repo)
            r.fake_git.branches.add(DOCS)
            r.fake_git.dirty_roots[str(repo)] = left
            assert run_to_exit(r) == code
            assert [c for _, c in r.fake_git.mutations("merge")] == (
                [] if left else [("merge", "--ff-only", DOCS)])
            if left:
                bail = json.loads((slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "protocol_failure"
                assert "worktree dirty at doc landing" in bail["details"]
                assert not r.spawned


def test_a_resume_at_the_doc_landing_goes_on_from_where_it_stood():
    """A stop on either side of the merge: the branch is landed, or is gone
    and was. No session writes the docs again, and Acceptance follows."""
    for standing in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            with_state(slice_dir, doc_phase=doc_run(
                "landing", phases=["1"], session="sess-old"))
            r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                             repo_root=repo)
            if standing:
                r.fake_git.branches.add(DOCS)
            assert run_to_exit(r) == 0 and not r.script
            assert [c for _, c in r.fake_git.mutations("merge")] == (
                [("merge", "--ff-only", DOCS)] if standing else [])
            assert not pushes(r)
            assert load_state(slice_dir)["doc_phase"]["stage"] == "done"


def test_a_siblings_doc_commits_go_out_with_the_slices_own_push():
    """The doc branch exists in the primary repo only, so a doc edit in
    another repo of the slice is a commit on its base: the push check finds
    it with the rest of the slice's work there, and with `test_phase` off the
    driver's own push takes it."""
    for test in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            (repo / ".aiworkflowrc").write_text(rc(test=test))
            commits_there = (*V["doc_done"], lambda loop, sib=sib: (
                loop.fake_git.unpushed.update({str(sib): "2"})))
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], commits_there,
                V["test_clean"]], repo_root=repo)
            nudges = []

            def nudge(prompt, *a, r=r, nudges=nudges, **kw):
                nudges.append(prompt)
                r.fake_git.unpushed.clear()

            r._nudge = nudge
            assert run_to_exit(r) == 0 and not r.script
            if test:
                assert len(nudges) == 1 and f"{sib}" in nudges[0]
                assert "2 commit(s)" in nudges[0] and pushes(r) == []
            else:
                assert not nudges
                assert sorted(pushes(r)) == sorted([(str(repo), "main"),
                                                    (str(sib), "main")])
            # the writer was told where such an edit goes
            prompt = flat(next(p for role, p in r.prompts
                               if role == "doc-writer"))
            assert f"which is checked out in {repo} — the one repo" in prompt
            assert ("is committed on the base branch checked out there, never "
                    "on a new branch.") in prompt
            assert "Never push" in prompt


# -- what the doc-writer leaves in each repo, over real git -------------------

def test_a_run_of_the_docs_is_credited_with_the_commits_it_reported():
    """Another session commits to the shared sibling while the docs are
    written: the next run is told of the writer's own commits alone. A
    verdict with no list credits what the doc branch held and nothing else,
    and the log says so; an entry that names no commit is logged too."""
    for lists in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)

            def elsewhere(loop, sib=sib):
                commit_file(sib, "other.txt", "theirs\n", "another session's")

            role, verdict, effect = documents(
                (repo, "docs/app.md", "the app\n", "docs: the app"),
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[elsewhere])
            verdict["commits"].append({"repo": str(sib), "sha": "HEAD"})
            r = RealGitLoop(slice_dir, [
                *(step[:2] for step in coded(repo, sib)),
                (role, verdict if lists else V["doc_done"][1], effect),
                ("test-agent", {"outcome": "findings", "summary": "a gap",
                                "commits": []}, append_phase("3", "The gap")),
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo)
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib: {
                    sib.resolve()}):
                assert run_to_exit(r) == 0 and not r.script
            assert "another session's" in real_log(sib)
            [before] = load_state(slice_dir)["doc_phase"]["earlier"]
            assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                    for c in before["commits"]] == [
                "docs: the app", *(["docs: the chart"] if lists else [])]
            second = [p for role, p in r.prompts if role == "doc-writer"][1]
            assert "another session's" not in second
            log = (slice_dir / "log.txt").read_text()
            if lists:
                assert ('the doc-writer reported {"repo": "' + str(sib)
                        + '", "sha": "HEAD"} — unreadable') in log
            else:
                assert ("doc phase: the doc-writer's verdict reported no "
                        "`commits` list — any commit it made outside "
                        f"{repo} is credited to nobody") in log


def test_a_question_in_the_docs_keeps_what_the_writer_committed_elsewhere():
    """Its doc branch is cut anew for the writer after the answer, so what it
    held there is nobody's. Its commit on the sibling's base stands."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp, config=rc(test=False,
                                                            push=False))
        asks_first = documents(
            (repo, "docs/app.md", "half\n", "docs: half the app"),
            (sib, "docs/chart.md", "the chart\n", "docs: the chart"))
        asks_first[1].update(outcome="question", summary="Which page?")
        r = RealGitLoop(slice_dir, [*coded(repo, sib), asks_first],
                        repo_root=repo)
        assert run_to_exit(r) == 4
        r2 = RealGitLoop(slice_dir, [documents(), VERDICT_TAIL[1]],
                         resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert real_log(repo) == ["P1: the app", "init"]
        assert load_state(slice_dir)["doc_phase"]["commits"] == reported(
            sib, sh(sib, "rev-parse", "HEAD"))


def test_a_kill_around_the_docs_merge_keeps_their_commits_on_record():
    """Merged, the branch has no range left to read them off; not yet merged,
    they are read again and on record once. Nor does the resume hold the
    writer to a sibling that went dirty over the stop: it had left that one
    clean."""
    for at, merged in ((("branch", "-D", DOCS), True),
                       (("merge", "--ff-only", DOCS), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            # the doc branch says what it holds, reported or not
            r = RealGitLoop(slice_dir, [*coded(repo, sib), documents(
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[committing_in(repo, "docs/app.md", "the app\n",
                                    "docs: the app")])], repo_root=repo)

            def git(*args, root=None, check=True, real=r.git, at=at):
                if args == at:
                    raise KeyboardInterrupt
                return real(*args, root=root, check=check)

            r.git = git
            assert run_to_exit(r) == 130
            assert (real_log(repo)[0] == "docs: the app") == merged
            (sib / "chart.yaml").write_text("by hand\n")
            r2 = RealGitLoop(slice_dir, [
                (*V["test_clean"], pushes_the_slice(repo, sib))], resume=True,
                repo_root=repo)
            assert run_to_exit(r2) == 0 and not r2.script
            assert real_log(repo)[0] == "docs: the app"
            assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                    for c in load_state(slice_dir)["doc_phase"]["commits"]] \
                == ["docs: the app", "docs: the chart"]


def documented(tmp, leaves, before=None, shared=False):
    """The world with nothing for the wrap-up, `test_phase` off and no push,
    and a doc-writer that ends by doing `leaves` to the sibling; `before` is
    done to it as the review ends. Returns (slice, code repo, sibling, `go`),
    where `go` runs it, or resumes it over `script`, and returns the loop, its
    exit code and the nudges it sent, each of which only does `hears`."""
    slice_dir, repo, sib, _ = tail_world(tmp, config=rc(test=False,
                                                        push=False))
    close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="the test")
    [*phases, review] = coded(repo, sib)
    if shared:   # its phase works in a worktree, not where `coded` commits
        phases = [step[:2] for step in phases]
    if before:
        review = (*review, lambda loop: before(sib))

    def go(script=None, hears=None, **kw):
        r = RealGitLoop(slice_dir, [
            *phases, review, documents(
                (repo, "docs/app.md", "the app\n", "docs: the app"),
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[lambda loop: leaves(sib)]), VERDICT_TAIL[1]]
            if script is None else script, repo_root=repo, **kw)
        nudges = []

        def nudge(prompt, cwd, session, label, role, **kw):
            nudges.append((prompt, Path(cwd), session, role))
            if hears:
                hears(r)

        r._nudge = nudge
        with patched(kc_environment, shared_repo_dirs=lambda: (
                {sib.resolve()} if shared else set())):
            return r, run_to_exit(r), nudges

    return slice_dir, repo, sib, go


def test_a_sibling_the_doc_writer_left_dirty_is_put_to_it_and_then_stops_the_run():
    """One commit nudge, whose commit is the run's like any other the
    verdict reports. Still dirty after it, the run stops before the docs
    land, and the resume lands them with no second writer."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, half_a_page)

        def commits_it(loop):
            sh(sib, "commit", "-qam", "docs: the leftover")
            loop._doc_verdict_path(1).write_text(json.dumps({
                **V["doc_done"][1], "commits": reported(
                    sib, *sh(sib, "log", "-2", "--reverse",
                             "--format=%H").split())}))

        r, code, [(prompt, cwd, session, role)] = go(hears=commits_it)
        assert code == 0 and not r.script
        assert (cwd, session, role) == (sib, "sess-test", "doc-writer")
        assert f"uncommitted changes in the working tree {sib}." in prompt
        assert real_log(sib)[0] == "docs: the leftover"
        assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                for c in load_state(slice_dir)["doc_phase"]["commits"]] == [
            "docs: the app", "docs: the chart", "docs: the leftover"]

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, half_a_page)
        _, code, nudges = go()
        assert code == 3 and len(nudges) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert (f"doc-writer left uncommitted changes in {sib} after a commit "
                "nudge") in bail["details"]
        assert "docs: the app" not in real_log(repo)
        sh(sib, "checkout", "-q", "chart.yaml")
        r, code, nudges = go(VERDICT_TAIL[1:], resume=True)
        assert code == 0 and not nudges
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert real_log(repo)[0] == "docs: the app"


def test_a_sibling_the_doc_writer_left_on_a_branch_of_its_own_stops_the_run():
    """The commit there would go out with no push. Taken into the base, the
    resume lands the docs."""
    def branches(root):
        sh(root, "checkout", "-qb", "docs-of-mine")
        commit_file(root, "more.md", "more\n", "docs: more of the chart")

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, branches)
        _, code, nudges = go()
        assert code == 3 and not nudges
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert (f"the doc-writer left {sib} on docs-of-mine, not main"
                in bail["details"])
        assert "docs: the app" not in real_log(repo)
        sh(sib, "checkout", "-q", "main")
        sh(sib, "merge", "-q", "--ff-only", "docs-of-mine")
        r, code, _ = go(VERDICT_TAIL[1:], resume=True)
        assert code == 0
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert real_log(repo)[0] == "docs: the app"
        assert real_log(sib)[0] == "docs: more of the chart"


def ends_with(repos, *steps):
    """What a doc-writer of `documented` ends by doing in the code repo: each
    of `steps`, a git command's words, or a (file, subject) it commits."""
    def leaves(_):
        for step in steps:
            if isinstance(step, tuple):
                commit_file(repos[0], step[0], "more\n", step[1])
            else:
                sh(repos[0], *step.split())
    return leaves


def test_a_doc_writer_that_ends_off_its_branch_with_all_of_it_out_stops_nothing():
    """Back on the base, detached at its branch's tip, or with it merged into
    the base: all it committed is on a branch that goes out."""
    for steps in (["checkout -q main"], ["checkout -q --detach"],
                  ["checkout -qb docs-of-mine"],
                  ["checkout -q main", f"merge -q {DOCS}",
                   f"branch -qD {DOCS}"]):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            repos = []
            slice_dir, repo, sib, go = documented(tmp, ends_with(repos, *steps))
            repos.append(repo)
            r, code, nudges = go()
            assert code == 0 and not r.script and not nudges, steps
            assert real_log(repo) == ["docs: the app", "P1: the app", "init"]
            assert sh(repo, "branch", "--show-current") == "main"


def test_a_doc_writer_that_ends_off_its_branch_with_a_commit_there_stops_the_run():
    """In the primary repo the driver lands the doc branch and no other. The
    resume looks again, and stops again until the commit is on that branch, a
    pick of it too, or the branch that has it is gone."""
    more = ("more.md", "docs: more of the app")
    for steps, on, said in (
            (["checkout -qb docs-of-mine", more], "docs-of-mine", ""),
            (["checkout -qb phase/074-docs-2", more], "phase/074-docs-2", ""),
            (["checkout -q --detach", more], "aside/074-docs",
             "a detached head, now the branch ")):
        for settles, landed in (
                (lambda repo, on: sh(repo, "branch", "-f", DOCS, on), True),
                (lambda repo, on: (sh(repo, "checkout", "-q", DOCS),
                                   sh(repo, "cherry-pick", on)), True),
                (lambda repo, on: (sh(repo, "checkout", "-q", "main"),
                                   sh(repo, "branch", "-D", on)), False)):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                repos = []
                slice_dir, repo, sib, go = documented(
                    tmp, ends_with(repos, *steps))
                repos.append(repo)
                _, code, nudges = go()
                sha = sh(repo, "rev-parse", on)
                for again in (False, True):
                    if again:
                        r, code, nudges = go([], resume=True)
                        assert not r.spawned
                    assert code == 3 and not nudges
                    bail = json.loads((slice_dir / "bailout.json").read_text())
                    assert bail["reason"] == "protocol_failure"
                    assert (f"left {repo} on {said}{on}, not {DOCS}, "
                            f"and 1 commit(s) there are on neither {DOCS} nor "
                            f"main: {sha[:12]}.") in bail["details"]
                    assert real_log(repo) == ["P1: the app", "init"]
                settles(repo, on)
                r, code, _ = go(VERDICT_TAIL[1:], resume=True)
                assert code == 0 and not r.script
                assert real_log(repo) == [
                    *(["docs: more of the app"] if landed else []),
                    "docs: the app", "P1: the app", "init"]


def test_a_doc_writer_that_renamed_its_branch_stops_the_run():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repos = []
        slice_dir, repo, sib, go = documented(
            tmp, ends_with(repos, "branch -m docs/app-pages"))
        repos.append(repo)
        for kw in ({}, {"script": [], "resume": True}):
            assert go(**kw)[1] == 3
            details = json.loads(
                (slice_dir / "bailout.json").read_text())["details"]
            assert f"on docs/app-pages, not {DOCS}, which is gone" in details
            assert f"Name docs/app-pages {DOCS} again" in details
        sh(repo, "branch", "-m", DOCS)
        assert go(VERDICT_TAIL[1:], resume=True)[1] == 0
        assert real_log(repo)[0] == "docs: the app"


def test_a_sibling_left_off_its_base_with_nothing_there_is_put_back_on_it():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(
            tmp, lambda root: sh(root, "checkout", "-qb", "docs-of-mine"))
        r, code, _ = go()
        assert code == 0 and not r.script
        assert sh(sib, "branch", "--show-current") == "main"
        assert real_log(sib)[0] == "docs: the chart"


def test_a_repo_a_phase_brought_in_over_a_stop_in_the_docs_is_looked_at():
    """The next writer is held to it as to the others: what it leaves there is
    put to it, and a commit off the base stops the run."""
    def branches(root):
        sh(root, "checkout", "-qb", "docs-of-mine")
        commit_file(root, "more.md", "more\n", "docs: more")

    for leaves, nudged, code in ((half_a_page, 1, 3), (branches, 0, 3)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, lambda root: None)
            infra = make_sibling(tmp, "Infra")
            shutil.rmtree(infra / ".git")
            (infra / "chart.yaml").write_text("chart: 1\n")
            sh(infra, "init", "-q", "-b", "main")
            sh(infra, "add", "-A")
            sh(infra, "commit", "-qm", "init")
            [*phases, review] = coded(repo, sib)
            r, ended, _ = go([*phases, review, (
                "doc-writer", {"outcome": "question", "summary": "which?"})])
            assert ended == 4
            append_phase("3", "Added over the stop", "../Infra")(r)
            r, ended, nudges = go([
                (*V["exec_done"], committing_in(infra, "gap.tf", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"],
                (*V["doc_done"], lambda loop, leaves=leaves, infra=infra:
                 leaves(infra))], resume=True)
            assert (ended, len(nudges)) == (code, nudged), leaves
            assert str(infra) in json.loads(
                (slice_dir / "bailout.json").read_text())["details"]


def test_docs_switched_off_over_a_stop_leave_the_primary_on_its_base():
    """What Delivery gates and pushes. Docs that waited to land do land; of an
    interrupted writer's, which none will write again, nothing is lost."""
    for stage in ("writer", "landing"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, half_a_page)
            if stage == "landing":
                assert go()[1] == 3
                sh(sib, "checkout", "-q", "chart.yaml")
            else:
                stopped_in_the_docs(slice_dir, repo, sib, "sess-crashed")
                (slice_dir / "plan.md").write_text(
                    (slice_dir / "plan.md").read_text().partition("### P3")[0])
            commit_file(repo, ".aiworkflowrc",
                        rc(test=False, doc=False, push=False), "docs: off")
            r, code, _ = go(VERDICT_TAIL[1:], resume=True)
            assert code == 0 and not r.script
            assert sh(repo, "branch", "--show-current") == "main"
            assert not sh(repo, "branch", "--list", DOCS)
            if stage == "landing":
                assert real_log(repo) == ["docs: the app", "docs: off",
                                          "P1: the app", "init"]
                assert put_asides(slice_dir) == ([], [])
            else:
                assert real_log(repo) == ["P1: the app", "init"]
                [row], [event] = put_asides(slice_dir)
                assert [c["subject"] for c in row["commits"]] == [
                    "docs: the app", "docs: off"]
            assert not load_state(slice_dir)["in_flight"]


def test_a_sibling_that_was_unsettled_before_the_docs_is_not_the_writers():
    """Nor is a shared one: its tree is every session's."""
    def branches(root):
        sh(root, "checkout", "-qb", "by-hand")

    for before, leaves, shared in (
            (half_a_page, lambda root: None, False),
            (branches, lambda root: None, False),
            (None, half_a_page, True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, leaves, before, shared)
            r, code, nudges = go()
            assert code == 0 and not r.script and not nudges
            assert real_log(repo)[0] == "docs: the app"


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
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
