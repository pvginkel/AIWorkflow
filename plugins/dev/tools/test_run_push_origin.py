"""Tests for run_push_origin.py: a moved origin taken before the push, in the wait for the lease
too, and what the acceptance round is told of it.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_push_origin.py` or via pytest.
"""

import contextlib
import fcntl
import io
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import loop_locks  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_gate import apps_components  # noqa: E402
from testkit_git import local_commit, plain_git, pushed, sh, with_origin  # noqa: E402
from testkit_lease import LeasedLoop, leased_slice, origin_loop  # noqa: E402
from testkit_loop import FetchingLoop, V, agent_prompt, halt_file, run_to_exit  # noqa: E402
from testkit_phase import cuts_and_commits  # noqa: E402
from testkit_slice import MIGRATIONS_RC, append_phase, flat, load_state, rc  # noqa: E402

# -- origin taken before the dev lease (AIWF-319) -----------------------------
#
# PilotApp slice 094 waited 69 minutes for the dev lease with another slice's
# push already on origin, and then rebased and ran its whole gate under it.
# Where a project with a lease turns `[devlock] take_origin` on, the driver
# takes a moved origin and sweeps the result before it takes the lease, and
# again while it waits. Real git, with a real origin and a real flock.

@contextlib.contextmanager
def lease_held_elsewhere(slice_dir):
    """Another slice's hold on the lease, its holder note beside it; yields
    the call that lets it go."""
    scripts = slice_dir.parent.parent / "scripts"
    fd = os.open(scripts / ".devlock.lock", os.O_RDWR | os.O_CREAT, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    (scripts / "dev-holder").write_text("session: someone else\n")
    try:
        yield lambda: fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def pushes_main(loop):
    """An acceptance round's effect: what the slice committed reaches
    origin."""
    sh(loop.repo_root, "push", "-q", "origin", "main")


def leased_script(*also, test=(pushes_main,)):
    """One phase, its review and a clean acceptance round; `also` runs in the
    reviewer's session, after the full run it was handed."""
    def reviews(loop):
        for step in also:
            step()

    def tests(loop):
        for step in test:
            step(loop)

    return [(*V["exec_done"], cuts_and_commits({})),
            (*V["review_signoff"], reviews), (*V["test_clean"], tests)]


@contextlib.contextmanager
def slept_clock(loop, *steps):
    """The loop's sleeps move the clock and nothing else: `time.monotonic` is
    ahead by what it slept, and the nth sleep makes `steps`' nth call."""
    real, skew, todo = time.monotonic, [0.0], list(steps)

    def sleep(seconds):
        loop.sleeps.append(seconds)
        skew[0] += seconds
        if todo:
            (todo.pop(0) or (lambda: None))()

    loop._sleep = sleep
    with patched(time, monotonic=lambda: real() + skew[0]):
        yield


def test_a_moved_origin_is_taken_and_swept_before_the_lease_and_the_agent_told():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []
        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n")),
            lambda: tips.append(pushed(other, "src/two.py", "two = 2\n"))),
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        tip = tips[-1]
        head = sh(repo, "rev-parse", "main")
        # the slice's phase over origin's tip, pushed as it was swept
        assert sh(repo, "rev-parse", "main~1") == tip
        assert sh(repo, "rev-parse", "origin/main") == head
        assert [(n, sha == head, held) for n, sha, held in r.swept] == [
            (1, False, False), (2, True, False)], (
            "swept again, on what was pushed, before the lease was taken")
        # origin's commits may have changed what the repo installs
        assert [cwd for _, cwd, _ in r.setup_runs] == [repo.resolve()] * 2
        [row] = load_state(slice_dir)["test_origin"]
        assert row == {"round": 1, "repo": str(repo), "base": "main",
                       "origin": tip, "own": 1, "behind": 2,
                       "how": "rebased", "head": head, "sweep": 2}
        assert (f"- {repo}: origin/main had moved on by 2 commit(s), and "
                "before this session the driver rebased main onto origin/main "
                f"at `{tip[:12]}` and ran the gate sweep below on the "
                "result, so the rebase there that your procedure doc orders is "
                "owed only where origin has moved since, and after it the gate "
                "of what the command given for that repo names."
                ) in flat(agent_prompt(r))
        assert not any("before this session the driver" in p
                       for role, p in r.prompts if role != "test-agent")
        log = (slice_dir / "log.txt").read_text()
        assert ("[origin] main and origin/main had diverged in repo (1 "
                "commit(s) local, 2 on origin) — main rebased onto "
                "origin/main, ") in log
        assert log.index("[origin] main and") < log.index(
            "devlock ACQUIRED")


def test_an_origin_that_stood_still_costs_no_sweep_and_no_word():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = leased_slice(tmp)
        r = LeasedLoop(slice_dir, leased_script(), repo_root=repo)
        assert run_to_exit(r) == 0
        assert [n for n, *_ in r.swept] == [1]
        assert "test_origin" not in load_state(slice_dir)
        assert "origin/main" not in agent_prompt(r)


def test_with_the_switch_off_a_moved_origin_is_the_test_agents_alone():
    """As before there was a switch: no fetch before the round's own, no
    take, no setup or sweep again, no key and not a word in the dispatch, and
    a wait that polls and nothing else, however long."""
    if shutil.which("git") is None:
        return
    for config, leased in ((rc(doc=False, devlock=True), True),
                           (rc(doc=False), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp, config)
            seen = {}

            def moves(repo=repo, other=other, seen=seen):
                seen["was"] = sh(repo, "rev-parse", "main")
                seen["loop"].fetched.clear()
                pushed(other, "src/one.py", "one = 1\n")

            def rebases(loop, repo=repo, seen=seen):
                seen["head"] = sh(repo, "rev-parse", "main")
                seen["fetched"] = list(loop.fetched)
                sh(repo, "rebase", "-q", "origin/main")

            r = seen["loop"] = LeasedLoop(slice_dir, leased_script(
                moves, test=(rebases, pushes_main)), repo_root=repo)
            polls = 3 * loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL
            with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                    r, *[None] * (polls - 1), lets_go):
                assert run_to_exit(r) == 0
            assert seen["head"] == seen["was"], config
            assert seen["fetched"] == [leased], "the round's own, one repo"
            assert r.sleeps == [loop_locks.DEVLOCK_POLL] * (
                polls if leased else 0)
            assert [n for n, *_ in r.swept] == [1]
            assert len(r.setup_runs) == 1
            assert "test_origin" not in load_state(slice_dir)
            assert "origin/main" not in agent_prompt(r)


def test_a_conflict_before_the_test_phase_is_left_whole_and_the_agent_told_why():
    """Both sides rewrote the runbook: the rebase is aborted, base and tree
    as they were, nothing is swept again, and the dispatch says the rebase is
    the agent's."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        seen = {}

        def writes(loop):
            (repo / "docs" / "runbook.md").write_text("restart: the slice\n")
            sh(repo, "commit", "-qam", "P1: the runbook")

        def looks(loop):
            seen["head"] = sh(repo, "rev-parse", "HEAD")
            seen["branch"] = sh(repo, "rev-parse", "--abbrev-ref", "HEAD")
            seen["dirty"] = sh(repo, "status", "--porcelain")
            sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")

        script = leased_script(
            lambda: seen.update(
                was=sh(repo, "rev-parse", "main"),
                tip=pushed(other, "docs/runbook.md", "restart: theirs\n")),
            test=(looks, pushes_main))
        script[0] = (*V["exec_done"], writes)
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert (seen["head"], seen["branch"], seen["dirty"]) \
            == (seen["was"], "main", "")
        assert [n for n, *_ in r.swept] == [1]
        [row] = load_state(slice_dir)["test_origin"]
        why = ("git's rebase did not finish, and the tree stands as it did "
               "(CONFLICT (content): Merge conflict in docs/runbook.md)")
        assert row == {"round": 1, "repo": str(repo), "base": "main",
                       "origin": seen["tip"], "own": 1, "behind": 1,
                       "how": "left", "head": seen["was"], "why": why}
        assert (f"- {repo}: origin/main holds 1 commit(s) the local main "
                f"lacks, up to `{seen['tip'][:12]}`, and the driver left them "
                f"out: {why}. The rebase there that your procedure doc orders "
                "is yours, and so is the gate after it, of what the command "
                "given for that repo names.") \
            in flat(agent_prompt(r))


def test_migrations_on_both_sides_leave_the_base_before_anything_moves():
    """A test agent renumbers the slice's then, which the driver cannot. One
    side's alone are no collision, and that origin is taken."""
    if shutil.which("git") is None:
        return
    for mine, theirs, taken in (
            ("db/versions/0023_mine.py", "db/versions/0023_theirs.py", False),
            ("src/mine.py", "db/versions/0023_theirs.py", True),
            ("db/versions/0023_mine.py", "src/theirs.py", True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            with open(repo / ".aiworkflowrc", "a") as rc_file:
                rc_file.write(MIGRATIONS_RC)
            sh(repo, "commit", "-qam", "migrations named")
            sh(repo, "push", "-q", "origin", "main")
            sh(other, "pull", "-q")
            was = local_commit(repo, mine)
            tip = pushed(other, theirs, "revision = '0023'\n")
            r = origin_loop(slice_dir, repo)
            assert r._take_test_origin() is taken, (mine, theirs)
            [row] = r.state["test_origin"]
            if taken:
                assert row["how"] == "rebased"
                assert sh(repo, "rev-parse", "main~1") == tip
                continue
            assert sh(repo, "rev-parse", "main") == was
            assert sh(repo, "reflog", "main", "--format=%gs").splitlines()[0] \
                == f"commit: local: {mine}", "nothing moved it and back"
            assert (row["how"], row["why"]) == (
                "left", f"both sides add migrations, origin {theirs} and the "
                        f"slice {mine}")
            assert f"not moved: both sides add migrations, origin {theirs}" \
                in (slice_dir / "log.txt").read_text()


def test_migrations_on_both_sides_leave_the_base_only_within_one_app():
    """Each app numbers its own, so origin's in one app are taken over the
    slice's in another. An app's are those in its folder, the root app's those
    in none, and the reason names no migration of an app where one side has
    none."""
    if shutil.which("git") is None:
        return
    core, core_two, core_jobs = (
        "apps/core/backend/versions/0012_mine.py",
        "apps/core/backend/versions/0012_theirs.py",
        "apps/core/jobs/versions/0012_theirs.py")
    projects, projects_two, root = (
        "apps/projects/backend/versions/0012_mine.py",
        "apps/projects/backend/versions/0012_theirs.py",
        "db/versions/0012_theirs.py")
    for mine, theirs, left in (
            ([core], [projects_two], None),
            ([core, projects], [root], None),
            ([core, projects], [core_two, root], ([core_two], [core])),
            ([core], [core_jobs], ([core_jobs], [core])),
            ([core, projects], [core_two, projects_two, root],
             ([core_two, projects_two], [core, projects]))):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            with open(repo / ".aiworkflowrc", "a") as rc_file:
                rc_file.write('[migrations]\npaths = ["**/versions/*.py"]\n'
                              'check = "heads-are-one"\n')
            sh(repo, "commit", "-qam", "migrations named")
            sh(repo, "push", "-q", "origin", "main")
            sh(other, "pull", "-q")
            for name in mine:
                was = local_commit(repo, name)
            for name in theirs:
                tip = pushed(other, name, "revision = '0012'\n")
            r = origin_loop(slice_dir, repo)
            with patched(kc_environment, load_project_dirs=apps_components):
                assert r._take_test_origin() is (left is None), (mine, theirs)
            [row] = r.state["test_origin"]
            if left is None:
                assert row["how"] == "rebased"
                assert sh(repo, "rev-parse", f"main~{len(mine)}") == tip
                continue
            assert sh(repo, "rev-parse", "main") == was
            assert (row["how"], row["why"]) == (
                "left", f"both sides add migrations, origin "
                        f"{', '.join(left[0])} and the slice "
                        f"{', '.join(left[1])}")


def test_the_take_before_the_test_phase_passes_over_what_no_push_will_carry():
    """A repo the plan holds, one with no commit of its own, a spec repo with
    an origin of its own that moved: untouched, and none is on record. And
    a project that does not push has the switch off, whatever it says."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        specs_other = with_origin(tmp, specs)
        r = origin_loop(slice_dir, repo, specs)
        before = sh(repo, "rev-parse", "main")
        pushed(other, "src/one.py", "one = 1\n")
        pushed(specs_other, "notes.md", "elsewhere\n")
        spec_commit = local_commit(specs, "mine.md")
        assert r._take_test_origin() is False      # nothing of its own
        assert sh(repo, "rev-parse", "main") == before
        mine = local_commit(repo, "src/local.py")
        plan = slice_dir / "plan.md"
        text = plan.read_text()
        plan.write_text(text + f"\n## Push holds\n\n- {PROJECT} — prd rolls "
                               "on this push\n")
        assert r._take_test_origin() is False      # held
        assert sh(repo, "rev-parse", "main") == mine
        assert sh(specs, "rev-parse", "main") == spec_commit
        assert "test_origin" not in r.state and not r.setup_runs
        plan.write_text(text)
        assert r._take_test_origin() is True
        assert r._takes_origin() is True
        (repo / ".aiworkflowrc").write_text(
            rc(doc=False, push=False, devlock=True, take_origin=True))
        assert origin_loop(slice_dir, repo)._takes_origin() is False


def test_a_shared_repos_base_is_merged_with_origin_before_the_test_phase():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        local = local_commit(repo, "src/local.py")
        tip = pushed(other, "src/one.py", "one = 1\n")
        r = origin_loop(slice_dir, repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {repo.resolve()}):
            assert r._take_test_origin() is True
        assert sh(repo, "rev-parse", "main^1", "main^2").splitlines() \
            == [local, tip]
        assert sh(repo, "log", "-1", "--format=%s", "main") \
            == "slice 074: merge origin/main before the push"
        # a repo no sweep covers still has the project's own checks
        r.state["gate_sweep"] = {"commits": {}}
        assert ("before this session the driver merged origin/main into main "
                f"at `{tip[:12]}`, so the rebase there that your procedure "
                "doc orders is owed only where origin has moved since, and "
                "after it the gate of what the command given for that repo "
                "names. No gate sweep covers that repo, so what else your "
                "procedure doc has you check there is still yours.") \
            in flat(r._test_origin_line(1))


def test_an_abort_that_does_not_put_the_base_back_stops_the_run():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        was = sh(repo, "rev-parse", "main")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        inner = r.git
        r.git = lambda *args, **kw: ("" if "--abort" in args
                                     else inner(*args, **kw))
        try:
            r._take_test_origin()
        except Bailout as e:
            assert e.reason == "blocked"
            assert f"put main back at {was} there" in e.details
        else:
            raise AssertionError("went on over a base half taken")
        # a phase's start goes on, as it does with the switch off
        sh(repo, "rebase", "--abort")
        assert r._sync_base("1", repo, "main") is None


def test_a_fetch_that_fails_before_the_test_phase_leaves_the_refs_it_has():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        local_commit(repo, "src/local.py")
        tip = pushed(other, "src/one.py", "one = 1\n")
        sh(repo, "fetch", "-q")
        pushed(other, "src/two.py", "two = 2\n")
        r = origin_loop(slice_dir, repo)

        def no_network(root):
            raise Bailout("protocol_failure", details="git fetch origin "
                                                      "failed:\nno route")

        r._fetch_origin = no_network
        assert r._take_test_origin() is True
        assert sh(repo, "rev-parse", "main~1") == tip
        assert ("[origin] not fetched in repo, the refs it has "
                "stand — git fetch origin failed: no route") \
            in (slice_dir / "log.txt").read_text()


def test_the_wait_for_the_lease_takes_each_origin_that_moves_and_sweeps_it():
    """Origin moves before the wait and once in it. The second is met at the
    next look, DEVLOCK_WORK_EVERY on, and swept while the other slice still
    holds the lease, which is taken as that sweep ends."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []
        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n"))),
            repo_root=repo)
        with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                r, lambda: tips.append(
                    pushed(other, "src/two.py", "two = 2\n"))):
            r.in_sweep[3] = lets_go
            assert run_to_exit(r) == 0
        polls = loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL
        assert r.sleeps == [loop_locks.DEVLOCK_POLL] * polls, (
            "no sleep between the sweep's end and the lease")
        head = sh(repo, "rev-parse", "main")
        assert sh(repo, "rev-parse", "main~1") == tips[1]
        assert [(n, held) for n, _, held in r.swept] == [
            (1, False), (2, False), (3, False)]
        assert r.swept[2][1] == head
        rows = load_state(slice_dir)["test_origin"]
        assert [(row["origin"], row["own"], row["behind"], row["sweep"])
                for row in rows] == [(tips[0], 1, 1, 2), (tips[1], 1, 1, 3)]
        # one sentence a repo: where it stands now
        prompt = flat(agent_prompt(r))
        assert prompt.count("before this session the driver") == 1
        assert f"at `{tips[1][:12]}` and ran the gate sweep below" in prompt


def test_a_base_left_in_the_wait_is_not_tried_again_on_the_same_commits():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        assert not r._take_test_origin() and not r._take_test_origin()
        log = (slice_dir / "log.txt").read_text()
        assert log.count("not moved") == 1
        assert len(r.state["test_origin"]) == 1
        # a resume tries it, and has nothing to add to the record
        again = origin_loop(slice_dir, repo)
        again.state = r.state
        assert not again._take_test_origin()
        assert (slice_dir / "log.txt").read_text().count("not moved") == 2
        assert len(r.state["test_origin"]) == 1
        # origin moving is another try: it took its line back, and is taken
        tip = pushed(other, "docs/runbook.md", "restart: by hand\n")
        assert r._take_test_origin()
        assert [(row["how"], row["behind"]) for row in r.state["test_origin"]] \
            == [("left", 1), ("rebased", 2)]
        assert sh(repo, "rev-parse", "main~1") == tip


def test_a_halt_stops_the_run_before_an_origin_is_taken():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            halt_file(tmp) as halt:
        slice_dir, repo, other = leased_slice(tmp)
        was = local_commit(repo, "src/local.py")
        r = origin_loop(slice_dir, repo)
        halt.touch()
        assert r._take_test_origin() is False    # nothing to take, no stop
        pushed(other, "src/one.py", "one = 1\n")
        try:
            r._take_test_origin()
        except Halted as e:
            assert e.where == "before taking origin"
        else:
            raise AssertionError("took origin over the halt")
        assert sh(repo, "rev-parse", "main") == was


def test_a_red_on_a_taken_origin_is_routed_before_the_lease_over_a_stop_too():
    """The sweep on the taken head goes red while another slice holds the
    lease: nobody waits for it, and no acceptance round is handed the red. The
    run is killed as the test-fixer is to have it, and the resume gives it the
    red of that record, with no second take; then the sweep on its commit, and
    the lease."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []

        def killed(*args):
            raise KeyboardInterrupt

        def fixes(loop):
            loop.sweep_reds.clear()
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "the test follows origin")

        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n")))[:2],
            repo_root=repo)
        r._sweep_fixer_prompt = killed
        r.in_sweep[2] = lambda: r.sweep_reds.add((PROJECT, "test"))
        with lease_held_elsewhere(slice_dir), slept_clock(r), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        assert not r.script and r.sleeps == []
        state = load_state(slice_dir)
        [row] = state["test_origin"]
        assert (row["origin"], row["sweep"]) == (tips[0], 2)
        assert state["gate_sweep"]["outcome"] == "red"

        r2 = LeasedLoop(slice_dir, [
            ("test-fixer", {"outcome": "clean", "summary": "followed it"},
             fixes), (*V["test_clean"], pushes_main)],
                        resume=True, repo_root=repo,
                        sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == ["test-fixer",
                                                     "test-agent"]
        assert [(n, held) for n, _, held in r2.swept] == [(3, False)]
        assert load_state(slice_dir)["test_origin"] == [row]
        prompt = agent_prompt(r2)
        assert f"{PROJECT} test → GREEN" in prompt
        assert "before this session the driver rebased main onto" \
            in flat(prompt)


def test_a_red_met_in_the_wait_for_the_lease_ends_the_wait():
    """Origin moves once more while another slice holds the lease, and breaks
    a suite. Its fixer needs no lease, so it has the red at once and not when
    that slice lets go, up to hours on; then the wait begins again."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        held = []

        def fixes(loop):
            held.append(loop.devlock.held)
            loop.sweep_reds.clear()
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "the test follows origin")
            lets_go()

        script = leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))
        script.insert(2, ("test-fixer", {"outcome": "clean",
                                         "summary": "followed it"}, fixes))
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        r.in_sweep[3] = lambda: r.sweep_reds.add((PROJECT, "test"))
        with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                r, lambda: pushed(other, "src/two.py", "two = 2\n")):
            assert run_to_exit(r) == 0
        assert r.sleeps == [loop_locks.DEVLOCK_POLL] * (
            loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL)
        assert held == [False]
        assert [role for role, *_ in r.spawned][2:] == ["test-fixer",
                                                        "test-agent"]
        assert [(n, was) for n, _, was in r.swept] == [
            (n, False) for n in (1, 2, 3, 4)]


def test_a_stop_between_the_take_and_its_sweep_is_swept_by_the_resume():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)

        def interrupts():
            raise KeyboardInterrupt

        r = LeasedLoop(slice_dir, leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))[:2],
            repo_root=repo)
        r.in_sweep[2] = interrupts
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        assert load_state(slice_dir)["test_origin"][0]["sweep"] is None

        r2 = LeasedLoop(slice_dir, [(*V["test_clean"], pushes_main)],
                        resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [n for n, *_ in r2.swept] == [3]
        assert load_state(slice_dir)["test_origin"][0]["sweep"] == 3
        assert "before this session the driver" in flat(agent_prompt(r2))


def test_a_findings_re_entry_takes_origin_again_and_is_told_of_that_alone():
    """What moved since is taken in and run before the push of the finding's
    phase, and before the lease that push takes."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        seen = {}

        def fixes(loop):
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "P2: the fix")

        def moves(loop):
            seen["was"] = sh(repo, "rev-parse", "main")
            pushed(other, "src/two.py", "two = 2\n")

        def second_round(loop):
            seen["head"] = sh(repo, "rev-parse", "main")
            pushes_main(loop)

        script = leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))[:2] + [
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("2", "The gap")),
            (*V["exec_done"], fixes), (*V["review_signoff"], moves),
            (*V["test_clean"], second_round)]
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert seen["head"] != seen["was"]
        rows = load_state(slice_dir)["test_origin"]
        assert [row["round"] for row in rows] == [1, 2]
        assert r.swept[-1] == (3, seen["head"], False), "the lease is free"
        first, second = (flat(agent_prompt(r, n)) for n in (0, 1))
        assert f"at `{rows[0]['origin'][:12]}`" in first
        assert f"at `{rows[1]['origin'][:12]}`" in second
        assert rows[0]["origin"][:12] not in second


def test_a_reattached_test_round_keeps_the_trees_its_session_works_in():
    """A driver that died under a test-agent session: the resume waits for
    that session under the lease, and takes nothing under it. A round that
    never got one is dispatched fresh, under the number it banked, and is
    told."""
    if shutil.which("git") is None:
        return
    for session in ("sess-1", None):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            holder = Path(tmp) / "specs" / "scripts" / "dev-holder"

            def stops(loop, slice_dir=slice_dir, session=session):
                loop.state["in_flight"] = {
                    "phase": None, "role": "test-agent", "round": 1,
                    "verdict_path": str(slice_dir
                                        / "test_phase_result_r1.json"),
                    "session": session, "started_at": "t"}
                loop._save_state()
                raise KeyboardInterrupt

            r = FetchingLoop(slice_dir, [
                (*V["exec_done"], cuts_and_commits({})), V["review_signoff"],
                (*V["test_clean"], stops)], repo_root=repo)
            assert run_to_exit(r) == 130
            pushed(other, "src/one.py", "one = 1\n")
            held = []
            r = FetchingLoop(slice_dir, [
                (*V["test_clean"], lambda loop, held=held, holder=holder,
                 repo=repo: (held.append(holder.exists()), sh(
                     repo, "pull", "-q", "--rebase"),
                     sh(repo, "push", "-q")))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script and held == [True]
            assert [s[4] for s in r.spawned] == [session]
            state = load_state(slice_dir)
            assert state["test_rounds"] == 1
            assert [row["round"] for row in state.get("test_origin") or []] \
                == ([] if session else [1])


def test_the_agent_is_told_nothing_a_hand_has_changed_since():
    """A base left for a conflict, then rebased by hand while the run stood
    stopped: no rebase is owed, and none is said to be."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        was = sh(repo, "rev-parse", "main")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        r.state["gate_sweep"] = {"commits": {str(repo): was}}
        assert not r._take_test_origin()
        assert "the driver left them" in flat(r._test_origin_line(1))
        sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")
        assert r._test_origin_line(1) == ""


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
