"""Tests for run_docs.py: a stop in the docs or before them, over real git, and what then becomes
of the writer's pages and of what was done by hand.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_docs_stops.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
from testkit_docs import half_a_page, halted_before, stopped_in_the_docs  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import RealGitLoop, V, run_to_exit  # noqa: E402
from testkit_script import committing_in, pushes_the_slice  # noqa: E402
from testkit_slice import load_state, put_asides, tail_world, with_state  # noqa: E402


def test_docs_a_stop_interrupted_land_before_a_phase_it_added_runs():
    """The reattached writer finishes and commits what it had begun, so none
    of it is in that phase's commit, which the docs' next run is for."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(
            slice_dir, repo, sib, "sess-crashed",
            lambda loop: (repo / "docs" / "half.md").write_text("half\n"))
        r = RealGitLoop(slice_dir, [
            (*V["doc_done"], lambda loop: commit_file(
                repo, "docs/half.md", "whole\n", "docs: the rest")),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/gap.md", "the gap\n",
                                           "docs: the gap")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: the gap", "P3: the gap",
                                  "docs: the rest", "docs: the app",
                                  "P1: the app", "init"]
        ds = load_state(slice_dir)["doc_phase"]
        [before] = ds["earlier"]
        assert (before["phases"], ds["phases"]) == (["1", "2"], ["3"])
        assert [[sh(repo, "log", "-1", "--format=%s", c["sha"])
                 for c in run["commits"]] for run in (before, ds)] == [
            ["docs: the app", "docs: the rest"], ["docs: the gap"]]


def test_a_doc_writer_with_nothing_to_finish_leaves_nothing_to_a_phase():
    """A new page, and one it had committed and was editing: its round starts
    afresh behind the phase the stop added, which finds the code repo clean
    and off the doc branch, one on the sibling too. What the round left goes
    with the branch."""
    for page, target in (("half.md", PROJECT), ("app.md", PROJECT),
                         ("half.md", "../Sibling")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            stopped_in_the_docs(
                slice_dir, repo, sib, None,
                lambda loop, repo=repo, page=page: (
                    repo / "docs" / page).write_text("half\n"),
                target=target)
            where, on = ((repo, "phase/074-P3") if target == PROJECT
                         else (sib, "main"))
            found = []

            def codes(loop, repo=repo, where=where, found=found):
                found.append((sh(repo, "status", "--porcelain"),
                              (repo / "docs").exists(),
                              sh(repo, "branch", "--show-current")))
                commit_file(where, "gap.py", "gap = 0\n", "P3: the gap")

            r = RealGitLoop(slice_dir, [
                (*V["exec_done"], codes), V["review_signoff"],
                (*V["doc_done"], committing_in(
                    repo, "docs/app.md", "the app\n", "docs: all of it")),
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert found == [("", False, on)]
            assert real_log(repo) == [
                "docs: all of it", *(["P3: the gap"] if where == repo else []),
                "P1: the app", "init"]
            ds = load_state(slice_dir)["doc_phase"]
            assert (ds["run"], ds["phases"]) == (1, ["1", "2", "3"])
            rows, [event] = put_asides(slice_dir)       # and asks nobody
            assert all(row["cut"] for row in rows)
            assert any("half" in "".join(
                path.read_text() for path in (slice_dir / "set-aside").rglob("*")
                if path.is_file()) for _ in rows)
            assert close_out_routes.route(event)[0] == "record"


def test_what_was_done_by_hand_over_a_halt_before_the_docs_is_kept():
    """No writer had begun, so a commit made on the doc branch the tree stood
    on goes out with the slice. An edit is set aside, in the sibling too, and
    not put to the writer as its own; the report asks the operator about it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = halted_before(tmp, slice_dir, repo, sib, lambda loop: commit_file(
            repo, "hotfix.py", "by = 'hand'\n", "a hotfix by hand"))
        assert real_log(repo) == ["docs: the app", "a hotfix by hand",
                                  "P1: the app", "init"]
        assert put_asides(slice_dir) == ([], [])

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def edits(loop):
            (repo / "app.py").write_text("app = 2\nby = 'hand'\n")
            (repo / "new.py").write_text("by = 'hand'\n")
            (sib / "chart.yaml").write_text("chart: 2 # by hand\n")

        r = halted_before(tmp, slice_dir, repo, sib, edits)
        for root, page in ((repo, "docs: the app"), (sib, "P2: the chart")):
            assert real_log(root)[0] == page
            assert not sh(root, "status", "--porcelain")
        rows, [event] = put_asides(slice_dir)
        assert [(row["step"], row["repo"], row["files"]) for row in rows] == [
            ("stop", str(sib), 0), ("stop", str(repo), 1)]
        aside = slice_dir / "set-aside"
        assert "+by = 'hand'" in (aside / "stop-repo.patch").read_text()
        assert (aside / "stop-repo-untracked" / "new.py").exists()
        assert "+chart: 2 # by hand" in (
            aside / "stop-Sibling.patch").read_text()
        body = "\n".join(event["body"])
        assert event["headline"] == (
            "Work in Sibling and repo that the run cannot tell for its own "
            "was put aside")
        for said in (str(repo), "`set-aside/stop-repo.patch`", str(sib),
                     "`set-aside/stop-Sibling.patch`"):
            assert said in body
        assert event["headline"] in (slice_dir / "close-out.md").read_text()
        writer = next(p for role, p in r.prompts if role == "doc-writer")
        assert "aside" not in writer


def test_what_was_committed_by_hand_over_a_stop_in_the_docs_is_kept():
    """On top of the interrupted writer's page, which no verdict lists: the
    branch the two keep is named in the log and in the report, for the operator,
    and it is no loss of the run's own."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None, target="../Sibling")
        sha = commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(sib, "gap.yaml", "gap: 0\n",
                                            "P3: the gap")),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["P1: the app", "init"]
        assert real_log(repo, "aside/074-docs")[0] == "by hand"
        [row], [event] = put_asides(slice_dir)
        assert [c["subject"] for c in row["commits"]] == [
            "docs: the app", "by hand"]
        assert close_out_routes.route(event)[0] == "operator:risk"
        said = "\n".join(event["body"])
        assert "`aside/074-docs`" in said and f"`{sha[:12]}` by hand" in said
        assert "aside/074-docs" in (slice_dir / "log.txt").read_text()


def test_work_on_the_base_over_a_stop_in_the_docs_stays_off_the_doc_branch():
    """Somebody who went back to the base over the stop: what they committed
    there stays there, the doc branch alone is cut anew, and an edit they left
    is theirs, not the next writer's to commit."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None, target="../Sibling")
        sh(repo, "checkout", "-q", "main")
        commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        (repo / "app.py").write_text("app = 2  # an experiment\n")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(sib, "gap.yaml", "gap: 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                           "docs: all of it")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: all of it", "by hand", "P1: the app",
                                  "init"]
        rows, _ = put_asides(slice_dir)
        [page] = [row for row in rows if "branch" in row]
        assert page["cut"] and page["branch"] == "aside/074-docs"
        [row] = [row for row in rows if "patch" in row]
        assert "an experiment" in Path(row["patch"]).read_text()


def test_a_phase_stopped_behind_the_docs_keeps_its_tree():
    """The docs start over once their phase is done, and are no reason to
    touch the tree its interrupted session goes back to."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None)

        def stops(loop):
            (repo / "app.py").write_text("half = 'done'\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, [(*V["exec_done"], stops)], resume=True,
                        repo_root=repo)
        assert run_to_exit(r) == 130
        with_state(slice_dir, in_flight={
            "phase": "3", "role": "code-writer", "round": 1,
            "verdict_path": str(slice_dir / "phases" / "P3"
                                / "executor_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"})
        found = []

        def finishes(loop):
            found.append((repo / "app.py").read_text())
            sh(repo, "commit", "-qam", "P3: the gap")

        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], finishes), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert r.spawned[0][4] == "sess-crashed"
        assert found == ["half = 'done'\n"]
        [page], _ = put_asides(slice_dir)       # its commit, and no edit
        assert page["cut"] and page["branch"] == "aside/074-docs"


def test_a_doc_writers_half_page_in_a_sibling_is_set_aside():
    """The writer timed out with one there, and the stop added a phase in that
    repo: neither its writer nor the next doc-writer is left to commit it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(
            slice_dir, repo, sib, None,
            lambda loop: half_a_page(sib), target="../Sibling")
        found = []

        def codes(loop):
            found.append(sh(sib, "status", "--porcelain"))
            commit_file(sib, "gap.yaml", "gap: 0\n", "P3: the gap")

        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], codes), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        r._nudge = None     # nobody is asked to commit it
        assert run_to_exit(r) == 0 and not r.script
        assert found == [""]
        assert real_log(sib) == ["P3: the gap", "P2: the chart", "init"]
        [page, row], [event] = put_asides(slice_dir)
        assert (page["repo"], page["cut"]) == (str(repo), True)
        assert (row["repo"], row["step"]) == (str(sib), "docs")
        assert "half a page" in Path(row["patch"]).read_text()


def test_an_edit_by_hand_is_not_put_to_a_doc_writer_that_is_taken_up_again():
    """The stop found the sibling clean, so what is there at the resume is not
    its session's: nobody nudges it to commit that. What the session left
    uncommitted itself, it finds as it was."""
    for left in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            stopped_in_the_docs(
                slice_dir, repo, sib, "sess-crashed",
                *([lambda loop, sib=sib: half_a_page(sib)] if left else []))
            if not left:
                (sib / "chart.yaml").write_text("chart: 2 # by hand\n")

            def finishes(loop, sib=sib, left=left):
                assert bool(sh(sib, "status", "--porcelain")) is left
                if left:
                    sh(sib, "commit", "-qam", "docs: the chart")

            r = RealGitLoop(slice_dir, [
                (*V["doc_done"], finishes),
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo)
            r._nudge = None
            assert run_to_exit(r) == 0 and not r.script
            assert real_log(sib)[0] == ("docs: the chart" if left
                                        else "P2: the chart")
            assert len(put_asides(slice_dir)[0]) == (0 if left else 1)


def test_the_pages_of_a_doc_writer_that_was_taken_up_again_are_still_its_own():
    """It had committed one before the stop and none after, and then hands back
    `blocked`. Taken for a commit by hand, the page went into the base, and out,
    beside those of the writer that starts afresh."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, "sess-crashed")
        r = RealGitLoop(slice_dir, [("doc-writer", {
            "outcome": "blocked", "summary": "the guide is down"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 3
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                              "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/all.md", "all\n",
                                             "docs: all of it")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: all of it", "P3: the gap",
                                    "P1: the app", "init"]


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
