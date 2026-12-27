"""Tests for run_branch.py: a phase's branch against its record, and its merge base.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import plugin_install  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import gate_diffs, gate_rows, touched_gate_run  # noqa: E402
from testkit_git import commit_file, local_commit, plain_git, pushed, sh  # noqa: E402
from testkit_loop import TAIL, FetchingLoop, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import SelectingLoop  # noqa: E402
from testkit_phase import cuts_and_commits, moved_base, real_code_slice  # noqa: E402
from testkit_script import DONE, coded, pushes_the_slice  # noqa: E402
from testkit_slice import (  # noqa: E402
    load_state,
    make_slice,
    rc,
    resume_state,
    review_diff,
    reviews_of,
    tail_world,
)

# -- a writer that moves the merge base (AIWF-104) ----------------------------
#
# PilotApp slice 020 P3: the writer rebased its branch onto a moved base inside
# its round, and the driver, still on the merge base it took when the phase
# began, gated the frontend suite of the base's own commits — red, and the
# writer handed back blocked. The driver re-takes the merge base at every read.

OLD_MB = "7bfad05c1234" + "5" * 28
NEW_MB = "9fab4cb01234" + "6" * 28
MOVED_LINE = ("[P1] merge base moved 7bfad05c1234 → 9fab4cb01234 — "
              "phase/074-P1 was rebased onto or merged main; the phase's "
              "range is re-taken")


def moves_the_merge_base(to, head=None):
    """A code-writer step's effect: it rebased its branch onto a moved base,
    or merged the base into it — the branch's merge base is now `to`, and
    its head `head` where given."""
    def effect(loop):
        loop.fake_git.merge_base = to
        if head is not None:
            loop.fake_git.head = head
    return effect


def test_a_writer_that_moves_the_merge_base_moves_the_phases_range():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [("code-writer", DONE, moves_the_merge_base(NEW_MB)),
                  V["review_signoff"], *TAIL], [],
            ["frontend/src/App.tsx", "backend/app/api.py"],
            setup=lambda loop: setattr(loop.fake_git, "merge_base", OLD_MB))
        assert code == 0 and not r.script
        # the gate's touched components and the landed record both read
        # the range from the merge base the writer left
        assert [c[-1] for c in gate_diffs(r)] == [f"{NEW_MB}..HEAD"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["landed"]["base"] == NEW_MB
        log = (slice_dir / "log.txt").read_text()
        assert log.count(MOVED_LINE) == 1, log
        # the first read, when the phase began, logged nothing
        assert log.index("[P1] start (") < log.index(MOVED_LINE) \
            < log.index("[P1] gate #1 running (")


def merge_base_is_the_branch_once_merged(loop):
    """The fake git answering `merge-base <base> <branch>` as git does once
    the branch is in the base: with the branch's own head."""
    fake = loop.fake_git

    def git(*args, root=None, check=True):
        if args[0] == "merge-base" and fake.mutations("merge"):
            fake.calls.append((root, args))
            return fake.head
        return fake(*args, root=root, check=check)

    loop.git = git


def test_the_landed_base_is_the_merge_base_before_the_merge():
    """The landed record's base is re-taken at the merge (AIWF-104), and
    taken before it: after the merge, the merge base is the branch's head,
    and the range would be empty."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.merge_base = NEW_MB
        merge_base_is_the_branch_once_merged(r)
        assert run_to_exit(r) == 0
        assert r.fake_git.mutations("merge")
        assert load_state(slice_dir)["phases"]["1"]["landed"] == {
            "root": str(repo), "base": NEW_MB, "head": "abc123"}


# -- the branch under the record ----------------------------------------------

def test_a_recorded_commit_off_the_branch_bails_rather_than_rebuilding():
    """The branch is there but no longer carries the commit the driver saw
    green on it: something rebuilt it under the run."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["phases"]["1"]["gate_green_commit"] = "abc123"
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("abc123")
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "lost_work" and bail["phase"] == "1"
        assert "abc123" in bail["details"]
        assert not r.spawned and not r.fake_git.mutations("checkout")


def test_a_branch_gone_with_its_work_merged_is_stamped_not_redone():
    """The crash window between the ff-merge and the state write. The work is
    in the base branch, so the resume finishes the bookkeeping instead of
    rebuilding the branch and spending a round redoing the phase."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="merging")
        state["phases"]["1"]["gate_green_commit"] = "abc123"
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                         repo_root=repo)
        r.fake_git.merged.add("abc123")
        assert run_to_exit(r) == 0
        assert [s[0] for s in r.spawned] == ["code-reviewer", "doc-writer",
                                             "test-agent"]
        assert "✅ DONE" in (slice_dir / "plan.md").read_text()
        assert load_state(slice_dir)["phases"]["1"]["status"] == "merged"


def test_a_kill_right_behind_a_phases_merge_keeps_the_range_it_landed():
    """The driver's own fast-forward, and the merge into a shared repo: the
    range was on record before either, so the review and the docs have the
    phase's diff."""
    for shared, pid in ((False, "1"), (True, "2")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            branch = f"phase/074-P{pid}"

            def merged(args, branch=branch):
                if args[0] == "merge" and branch in args:
                    raise KeyboardInterrupt

            def chart(loop, sib=sib, shared=shared):
                where = (Path(loop.state["phases"]["2"]["worktree"])
                         if shared else sib)
                commit_file(where, "chart.yaml", "chart: 2\n", "P2: the chart")

            steps = [coded(repo, sib)[0], (*V["exec_done"], chart),
                     V["review_signoff"], V["doc_done"],
                     (*V["test_clean"], pushes_the_slice(repo, sib))]
            r = RealGitLoop(slice_dir, steps, repo_root=repo)
            git, attempt = r.git, r._git_attempt

            def ran(*args, git=git, merged=merged, **kw):
                out = git(*args, **kw)
                merged(args)
                return out

            def attempted(*args, attempt=attempt, merged=merged, **kw):
                out = attempt(*args, **kw)
                merged(args)
                return out

            r.git, r._git_attempt = ran, attempted
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib, on=shared: (
                    {sib.resolve()} if on else set())):
                assert run_to_exit(r) == 130
                assert load_state(slice_dir)["phases"][pid]["landed"] is None
                r2 = RealGitLoop(slice_dir, r.script, resume=True,
                                 repo_root=repo)
                assert run_to_exit(r2) == 0 and not r2.script
            landed = load_state(slice_dir)["phases"][pid]["landed"]
            root = sib if shared else repo
            assert landed == {"root": str(root),
                              "base": sh(root, "rev-parse", "main~1"),
                              "head": sh(root, "rev-parse", "main")}
            assert "landing" not in load_state(slice_dir)["phases"][pid]
            for role in ("code-reviewer", "doc-writer"):
                prompt = next(p for who, p in r2.prompts if who == role)
                assert "no range on record" not in prompt
                assert f"P{pid}: 1 file changed" in prompt


def test_a_pending_phase_never_deletes_a_branch_the_run_cannot_account_for():
    """`git branch -D` on a name the record knows nothing about, carrying
    commits the base has not got, would drop them without a word."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.ahead["main..phase/074-P1"] = "2"
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "lost_work"
        assert "2 commit(s)" in bail["details"]
        assert not [c for _, c in r.fake_git.mutations("branch")
                    if c[1] == "-D"]


# -- a phase that merges origin itself (AIWF-358) -----------------------------
#
# PilotApp slice 091: origin had 60 commits the driver could not take, and P7
# merged them. Its gate selected tests by the 231 paths those commits changed,
# and ran past the hour; its section of the review's diff was all of them.

class MergesOriginLoop(SelectingLoop, FetchingLoop):
    """SelectingLoop over real git, its repos with an origin."""


def merges_origin(resolved=None, own=None):
    """A code-writer round: origin/main merged into the phase's branch, the
    runbook's conflict resolved to `resolved` where there is one, then a
    commit of `own` ({path: text})."""
    def effect(loop):
        repo = loop.repo_root
        merged = subprocess.run(
            ["git", "merge", "-q", "--no-edit", "origin/main"], cwd=repo,
            capture_output=True, text=True)
        assert (merged.returncode == 1) is (resolved is not None), merged
        if resolved is not None:
            (repo / "docs" / "runbook.md").write_text(resolved)
            sh(repo, "commit", "-qam", "merge origin/main")
        for path, text in (own or {}).items():
            (repo / path).write_text(text)
            sh(repo, "add", path)
            sh(repo, "commit", "-qm", f"P1: {path}")
    return (*V["exec_done"], effect)


def moved_origin_run(tmp, writer, runbook="restart: locally\n"):
    """One phase over a main with the slice's earlier work on it (src/local.py
    and the runbook) and an origin two commits ahead, src/other.py and the
    runbook again, in a repo whose phase gates select. The slice dir, the
    loop, what main and origin/main were at the phase's start."""
    slice_dir, repo, other = real_code_slice(tmp)
    (repo / ".aiworkflowrc").write_text(
        rc(test=False, doc=False, push=False)
        + "\n[phase_gate]\nselection = true\n")
    sh(repo, "commit", "-qam", "its gates select")
    sh(repo, "push", "-q")
    sh(other, "pull", "-q")
    (repo / "docs" / "runbook.md").write_text(runbook)
    base = local_commit(repo, "src/local.py")
    if sh(repo, "status", "--porcelain"):
        sh(repo, "commit", "-qam", "local: runbook")
        base = sh(repo, "rev-parse", "HEAD")
    pushed(other, "docs/runbook.md", "restart: the script\n")
    tip = pushed(other, "src/other.py", "other\n")
    r = MergesOriginLoop(
        slice_dir, [writer, V["review_signoff"], V["test_clean"]],
        repo_root=repo)
    with patched(kc_environment, load_project_dirs=lambda cwd: {
            PROJECT: Path(cwd)}):
        assert run_to_exit(r) == 0 and not r.script
    return slice_dir, r, base, tip


def test_a_phase_that_merged_origin_selects_by_the_slices_own_changes():
    """What differs from the origin commit it took in: its own work and the
    slice's earlier phases', which now stand on origin's commits, and none of
    what those changed."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, base, tip = moved_origin_run(tmp, merges_origin(
            "restart: both\n", {"src/work.py": "work\n"}))
        ps = load_state(slice_dir)["phases"]["1"]
        assert r.selections[0] == (PROJECT, "gate", (
            ["docs/runbook.md", "src/local.py", "src/work.py"], []))
        assert ps["gate_selection"]["origin"] == tip
        assert gate_rows(slice_dir)[0]["selection"]["origin"] == tip
        assert ps["landed"] == {"root": str(r.repo_root), "base": base,
                                "head": sh(r.repo_root, "rev-parse", "main"),
                                "origin": tip}
        assert ("gate_r1_named-tests.txt, the paths that differ from origin's "
                f"{tip[:12]}, which the phase merged\n") \
            in (slice_dir / "log.txt").read_text()


def test_a_phase_that_merged_nothing_selects_by_its_own_range():
    """Origin is as far ahead, and the phase left it there."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, base, _ = moved_origin_run(
            tmp, (*V["exec_done"], cuts_and_commits({})))
        ps = load_state(slice_dir)["phases"]["1"]
        assert r.selections[0] == (PROJECT, "gate", (["src/work.py"], []))
        assert set(ps["gate_selection"]) == {"changed", "named"}
        head = sh(r.repo_root, "rev-parse", "main")
        assert ps["landed"] == {"root": str(r.repo_root), "base": base,
                                "head": head}
        assert "which the phase merged" not in \
            (slice_dir / "log.txt").read_text()
        assert review_diff(slice_dir, 1).startswith(
            f"{r.repo_root} — P1: git diff {base[:12]}..{head[:12]}\n\n"
            "src/work.py | 1 +\n")


def test_what_a_branch_merged_of_origin_is_the_last_commit_its_base_lacks():
    """Two merges give the later one; a base that took origin before the
    branch was cut has its commits, and so has a phase cut after a merge
    landed; a repo with no origin has none."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        base = local_commit(repo, "src/local.py")
        sh(repo, "checkout", "-q", "-b", "phase/074-P1")
        for name in ("one", "two"):
            tip = pushed(other, f"src/{name}.py", f"{name}\n")
            assert r._origin_merged(repo, "main", base) != tip
            sh(repo, "fetch", "-q")
            sh(repo, "merge", "-q", "--no-edit", "origin/main")
            assert r._origin_merged(repo, "main", base) == tip
        sh(repo, "checkout", "-q", "main")
        sh(repo, "merge", "-q", "--ff-only", "phase/074-P1")
        base = sh(repo, "rev-parse", "main")
        sh(repo, "checkout", "-q", "-b", "phase/074-P2")
        assert r._origin_merged(repo, "main", base) is None
        local_commit(repo, "src/more.py")
        assert r._origin_merged(repo, "main", base) is None
        sh(repo, "remote", "remove", "origin")
        assert r._origin_merged(repo, "main", base) is None


def test_the_review_reads_what_a_phase_that_merged_origin_did_itself():
    """Its resolutions and its own edits, both sides of a conflict among the
    removed lines; none of origin's commits, nor of the slice's earlier work.
    The section and the prompt's row say so."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, base, tip = moved_origin_run(tmp, merges_origin(
            "restart: both\n", {"src/work.py": "work\n"}))
        repo, text = r.repo_root, review_diff(slice_dir, 1)
        head = sh(repo, "rev-parse", "main")
        assert "src/other.py" in sh(repo, "diff", "--name-only", base, head)
        for name in ("src/other.py", "src/local.py"):
            assert name not in text, name
        for line in ("-restart: locally", "-restart: the script",
                     "+restart: both", "+work"):
            assert f"\n{line}\n" in text, line
        label = ("P1, what it did itself beside the 2 commit(s) of origin's "
                 "it merged")
        tree = text.partition(": git diff ")[2][:12]
        assert text.startswith(
            f"{repo} — {label}: git diff {tree}..{head[:12]}\n\nP1 merged "
            f"origin's {tip[:12]} into its branch. This section leaves "
            "origin's commits out: ")
        assert ("The conflicts git found:\n\nCONFLICT (content): Merge "
                "conflict in docs/runbook.md\n\ndocs/runbook.md | ") in text
        [prompt] = reviews_of(r)
        assert (f"{slice_dir / 'review' / 'diff_r1' / 'repo.diff'} ({label}: "
                "2 files changed, ") in prompt
        # the context command the prompt gives takes the section's range
        got = subprocess.run(
            f"git -C {repo} diff -U9 {tree}..{head[:12]} -- docs | "
            f"python3 {plugin_install.TOOLS_DIR / 'redact_secrets.py'} --root "
            f"{repo} {tree}..{head[:12]}", shell=True, capture_output=True,
            text=True, check=True)
        assert "+restart: both" in got.stdout


def test_a_merge_with_no_edit_of_the_phases_own_has_a_section_that_says_so():
    """Never the row that asks where the phase's work is."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, _, _ = moved_origin_run(tmp, merges_origin(),
                                              runbook="restart: by hand\n")
        text = review_diff(slice_dir, 1)
        assert ("Git found no conflict.\n\nThe phase made no edit of its "
                "own.\n") in text
        assert "diff --git" not in text
        [prompt] = reviews_of(r)
        assert "origin's it merged: The phase made no edit of its own.)" \
            in prompt
        assert "changed nothing in" not in prompt


def test_a_merge_git_cannot_redo_leaves_the_section_the_whole_range():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = real_code_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        base = sh(repo, "rev-parse", "HEAD")
        landed = {"root": str(repo), "base": base, "head": base}
        assert r._own_side("slice review 1", "7", landed) == ("P7", base, "")
        assert not (slice_dir / "log.txt").exists() \
            or "warning" not in (slice_dir / "log.txt").read_text()
        landed["origin"] = "f" * 40
        assert r._own_side("slice review 1", "7", landed) == ("P7", base, "")
        assert ("warning: slice review 1: P7 merged origin's ffffffffffff, "
                "and git could not redo that merge, so its section holds "
                "origin's commits too — ") \
            in (slice_dir / "log.txt").read_text()


# -- a branch rewritten onto its base -----------------------------------------

def test_a_rebase_the_driver_asked_for_is_taken_on_resume():
    """AIWF-7: the driver asked for a rebase and then refused the rebased
    branch as lost work, offering only lossy remedies. Done as asked, the
    merge re-runs the gate over the rewritten commits, and no writer round
    is spent on them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        moved_base(r1, "3")
        r1.fake_git.fails.add(("rebase", "main"))
        assert run_to_exit(r1) == 3
        # The operator rebases by hand: the gated commit is on neither the
        # branch nor the base, and the branch now carries main's tip.
        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P1")
        r2.fake_git.lost.add("abc123")
        r2.fake_git.head = "new333"
        assert run_to_exit(r2) == 0
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged"
        assert "rebase_requested" not in ps
        assert r2.gate_calls == [("1", True)], "the gate re-runs"
        assert ps["gate_green_commit"] == "new333"
        assert [s[0] for s in r2.spawned] == [
            "code-reviewer", "doc-writer", "test-agent"]
        assert ("branch rebased by hand as the driver asked (old111 → "
                "new333); the gate re-runs") \
            in (slice_dir / "log.txt").read_text()


def rebase_requested_state(**phase):
    state = resume_state(PROJECT, stage="merging")
    state["phases"]["1"].update(gate_green_commit="old111", **phase)
    return state


def test_a_requested_rebase_not_yet_done_asks_again_and_a_reset_branch_is_lost_work():
    ask = {"base": "main", "from": "old111", "ts": "t"}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(rebase_requested_state(rebase_requested=ask)))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("old111")
        r.fake_git.not_in.add(("main", "phase/074-P1"))
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "waits on the rebase the driver asked for" in bail["details"]
        assert "Rebase phase/074-P1 onto main" in bail["details"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["rebase_requested"] == ask
        assert ps["gate_green_commit"] == "old111"
        assert not r.gate_calls and not r.fake_git.mutations("merge")

    # Without the request, a branch with no commit of its own over the base
    # is no rewrite of the work but the work gone: lost work, as before.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(rebase_requested_state()))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("old111")
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "lost_work"
        assert load_state(slice_dir)["phases"]["1"]["gate_green_commit"] \
            == "old111"


def rewritten_branch(tmp, ahead="2"):
    """A loop whose phase 1 has the gate's green `old111` on record, and a
    branch that no longer carries it: rewritten onto `main`, with `ahead`
    commits of its own over it, now at `new333`."""
    slice_dir, repo = make_slice(tmp)
    r = ScriptedLoop(slice_dir, [], repo_root=repo)
    r.state = {"bases": {str(repo): "main"}, "history": [],
               "phases": {"1": {"status": "in_progress", "stage": "executor",
                                "gate_green_commit": "old111"}}}
    r.fake_git.lost.add("old111")
    r.fake_git.ahead["main..phase/074-P1"] = ahead
    r.fake_git.head = "new333"
    return r, repo, slice_dir


def test_a_writers_rewrite_of_the_branch_onto_its_base_is_taken_and_regated():
    """AIWF-295: a writer or a test-fixer that rebased the phase branch onto
    its moved base left the gate's green on neither, and the round bailed
    `lost_work`. Now the record follows the branch: the green is dropped so
    the gate re-runs, and the slice review reads the phase's whole range."""
    with tempfile.TemporaryDirectory() as tmp:
        r, repo, slice_dir = rewritten_branch(tmp)
        ps = r.state["phases"]["1"]
        r._assert_record_still_on("1", ps, repo, "phase/074-P1")
        assert ps["gate_green_commit"] is None
        assert "rebase_requested" not in ps
        assert ("[P1] phase/074-P1 was rewritten onto main under its record "
                "(old111 is not on it, now new333): the gate re-runs, and "
                "the slice review reads the phase's whole range") \
            in (slice_dir / "log.txt").read_text()


def test_a_branch_not_on_its_base_or_with_no_work_of_its_own_is_still_lost():
    """What is taken is a rewrite of the phase's work onto its base. A branch
    that does not carry the base's tip, or a reset that left it no commit of
    its own, is the work gone."""
    for ahead, not_in in (("2", True), ("0", False)):
        with tempfile.TemporaryDirectory() as tmp:
            r, repo, _ = rewritten_branch(tmp, ahead=ahead)
            if not_in:
                r.fake_git.not_in.add(("main", "phase/074-P1"))
            ps = r.state["phases"]["1"]
            try:
                r._assert_record_still_on("1", ps, repo, "phase/074-P1")
            except Bailout as bail:
                assert bail.reason == "lost_work", bail.reason
            else:
                raise AssertionError(f"taken: ahead {ahead}, not_in {not_in}")
            assert ps["gate_green_commit"] == "old111"


def test_a_resume_takes_a_branch_rewritten_onto_its_base_without_a_request():
    """A round that rewrote the branch and died before the driver read it
    back is reconciled the same way on the resume: the gate re-runs at the
    merge, and no writer round is spent."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(rebase_requested_state()))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("old111")
        r.fake_git.ahead["main..phase/074-P1"] = "1"
        r.fake_git.head = "new333"
        assert run_to_exit(r) == 0
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged"
        assert r.gate_calls == [("1", True)], "the gate re-runs"
        assert ps["gate_green_commit"] == "new333"
        assert [s[0] for s in r.spawned] == [
            "code-reviewer", "doc-writer", "test-agent"]
        assert "was rewritten onto main under its record" \
            in (slice_dir / "log.txt").read_text()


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
