"""Tests for delivery_commands.py: what a command of the project's has in its environment and where
it runs, its cap, Pilot's halt, and the end of one that a killed driver left running.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_commands.py` or via pytest.
"""

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_commands  # noqa: E402
import project_command  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    WRAP,
    DoorLoop,
    conf,
    door,
    left_running,
    quiet,
)
from testkit_driver import RunLoop, patched  # noqa: E402
from testkit_git import sh  # noqa: E402
from testkit_loop import V, halt_file  # noqa: E402
from testkit_project_command import a_folder  # noqa: E402
from testkit_slice import rc  # noqa: E402


def ignored(root, path):
    """`path` in `root`, there and no edit of anybody's."""
    with open(root / ".git" / "info" / "exclude", "a") as f:
        f.write(f"{path}\n")


def test_a_command_runs_in_its_repo_with_the_push_in_its_environment():
    with door(conf(app=("before", "push", "follow")),
              ahead=("App",)) as d:
        d.r.commands[WRAP] = [lambda loop, env, log: sh(
            env["DEV_PUSH_REPO"], "push", "-q", "origin", "main") and 0 or 0]
        assert d.deliver() is False
        head, folder = d.head(d.app), d.slice_dir / "delivery" / "r1"
        assert [cmd for cmd, *_ in d.r.command_calls] == [SCAN, WRAP, FOLLOW]
        for (_, cwd, env), what in zip(d.r.command_calls,
                                       ("before-1", "push", "follow"),
                                       strict=True):
            own = folder / f"App_{what}"
            assert cwd == d.app and own.is_dir()
            tests, stages = (env.pop(f"DEV_FAILED_{of}", None)
                             for of in ("TESTS", "STAGES"))
            assert env == {
                "DEV_PROJECT_ROOT": str(d.app), "DEV_PUSH_REPO": str(d.app),
                "DEV_PUSH_BRANCH": "main", "DEV_PUSH_COMMIT": head,
                "DEV_PUSH_RANGE": f"{d.start[d.app]}..{head}",
                "DEV_DELIVERY_DIR": str(own)}
            assert (tests, stages) == ((
                str(folder / "App_follow_failed-tests.txt"),
                str(folder / "App_follow_failed-stages.txt"))
                if what == "follow" else (None, None))
            assert (folder / f"App_{what}.log").is_file()


def test_a_followed_build_begins_with_neither_list():
    """One left there would name what an earlier build was red on."""
    with door(ahead=("App",)) as d:
        log = d.slice_dir / "App_follow.log"
        for path in d.r._build_lists(log).values():
            Path(path).write_text("old\n")
        assert not any(Path(path).exists()
                       for path in d.r._build_lists(log).values())


def test_a_sibling_runs_the_commands_its_own_entry_names():
    with door(conf(app=("follow",), deploy=("before",)), ahead=("Deploy",)
              ) as d:
        assert d.deliver() is False
        assert [(cmd, cwd.name) for cmd, cwd, _ in d.r.command_calls] == [
            (SCAN, "Deploy")]
        # nothing follows its build: the push is the end of it
        assert [row["outcome"] for row in d.rows] == ["pushed"]


def test_a_siblings_wrapper_is_told_to_push_the_sibling():
    """One script can push every repo of a project, and pushes the one it is
    given: another's commits would stay in the pod."""
    with door(conf(deploy=("push", "follow"))) as d:
        given = []

        def pushes(loop, env, log):
            given.append((env["DEV_PUSH_REPO"], env["DEV_PROJECT_ROOT"]))
            sh(env["DEV_PUSH_REPO"], "push", "-q", "origin", "main")
            return 0
        d.r.commands[WRAP] = [pushes]
        assert d.deliver() is False and d.out(d.deploy)
        assert given == [(str(d.deploy), str(d.app))]


# -- the commands themselves ---------------------------------------------------

class Bare:
    """What `execute` takes of a loop: Pilot's halt."""

    def __init__(self, halts=False):
        self.halts = halts

    def _halt_point(self, where):
        if self.halts:
            raise Halted(where)


def test_a_command_is_a_shells_with_its_output_and_its_exit_kept():
    with a_folder() as folder:
        log = folder / "out.log"
        assert delivery_commands.execute(
            Bare(), 'echo "$DEV_PUSH_BRANCH in $(pwd)"; echo no >&2; exit 7',
            folder, {"DEV_PUSH_BRANCH": "main"}, log, None) == 7
        assert log.read_text() == f"main in {folder}\nno\n"


def test_a_command_is_ended_with_what_it_started():
    """At the driver's cap, at Pilot's halt where the command only waits, and
    after its own exit: a wrapper left behind would push on its own, one under
    `timeout` too, which leaves the process group of its shell."""
    for cmd, cap, halts, end in (
            ("timeout 60 sh -c 'sleep 0.8; touch late'", 0.2, False, None),
            ("(sleep 0.8; touch late) & sleep 5", 0.2, False, None),
            ("(sleep 0.8; touch late) & sleep 5", 60, True, "halted"),
            ("(sleep 0.8; touch late) & exit 0", 60, False, 0)):
        with a_folder() as folder, patched(
                delivery_commands, COMMAND_TIMEOUT=cap, POLL_S=0.1):
            t0 = time.monotonic()
            try:
                came = delivery_commands.execute(Bare(halts), cmd, folder, {},
                                                 folder / "log", "in the wait")
            except Halted as e:
                came = "halted"
                assert e.where == "in the wait"
            assert came == end and time.monotonic() - t0 < 3
            time.sleep(1)
            assert not (folder / "late").exists(), cmd


def test_what_a_driver_killed_alone_left_running_is_ended_before_anything():
    """Its wrapper would push the main the resume is about to rebase."""
    with door(ahead=("App",)) as d, left_running(d.slice_dir) as left:
        quiet(d.r._finish_sweep_fixer)
        assert left.poll() is not None or left.wait(timeout=1)


def test_it_is_ended_before_the_resume_installs_anything():
    """It pushed while `kc project setup` ran, with nobody holding the lease
    (review of W4's fixes)."""
    with door() as d:
        did = []
        with patched(delivery_commands, end_left=lambda loop: did.append("ended")), \
                patched(DoorLoop, _assert_tools=lambda self: did.append(
                    "tools"), _setup_targets=lambda self: did.append("setup")):
            assert d.runs([V["test_clean"]]) == 0
        assert did[:3] == ["ended", "tools", "setup"]


def test_a_wrapper_is_let_finish_over_a_halt():
    with a_folder() as folder, patched(delivery_commands, POLL_S=0.05):
        assert delivery_commands.execute(Bare(halts=True), "sleep 0.3; exit 4",
                                         folder, {}, folder / "log", None) == 4


def test_a_start_that_pilots_halt_refuses_ends_what_was_left_running():
    """It exited before it looked, and a wrapper pushes under the halt too
    (review of the driver's next fixes). Nothing is written: the next start
    counts the killed driver's step up to the log's last line."""
    with door(ahead=("App",)) as d, halt_file(d.app.parent) as halt, \
            left_running(d.slice_dir) as left:
        d.r.log("the last line of the driver that was killed")
        d.r.state["run_phase"] = "delivery"
        d.r._save_state()
        d.r._slice_lock.release()
        halt.touch()
        before = [(d.slice_dir / name).read_bytes()
                  for name in ("log.txt", "state.json")]
        assert d.runs([]) == 7
        assert left.poll() is not None or left.wait(timeout=1)
        assert (d.slice_dir / "log.txt").read_bytes() == before[0]


def test_nothing_of_this_suite_ends_what_it_did_not_start():
    """Each real run of the module stands inside the other suite's fence: the
    containers of a pod share its processes."""
    other = subprocess.Popen(["sleep", "30"], cwd="/", start_new_session=True)
    try:
        stat = project_command._stat(other.pid)
        proc = project_command.Process(
            other.pid, int(stat[4]), int(stat[6]), int(stat[22]), None)
        for fenced in (door, a_folder):
            try:
                with fenced():
                    project_command._send(proc, project_command.signal.SIGTERM)
            except AssertionError as e:
                assert "did not start" in str(e)
            else:
                raise AssertionError("it was let through")
            time.sleep(0.05)
            assert other.poll() is None
    finally:
        other.kill()
        other.wait()


class RealCommandsLoop(DoorLoop):
    """DoorLoop that runs the project's commands."""

    _delivery_exec = RunLoop._delivery_exec


def test_a_projects_own_scripts_deliver_both_repos():
    """The three commands as a project writes them, a sibling's entry reaching
    the primary's scripts: a scan of the range, a wrapper whose exit says
    nothing of its push, and one that follows the commit it is given."""
    config = "\n".join([
        rc(doc=False), "[devlock]", "take_origin = true", "[delivery]",
        'before = ["sh scripts/scan.sh"]', 'push = "sh scripts/push.sh"',
        'follow = "sh scripts/follow.sh"', "[[delivery.repos]]",
        'path = "../Deploy"',
        'before = ["sh $DEV_PROJECT_ROOT/scripts/scan.sh"]',
        'follow = "sh $DEV_PROJECT_ROOT/scripts/follow.sh"']) + "\n"
    scripts = {
        "scan.sh": 'git log --format=%s "$DEV_PUSH_RANGE" '
                   '> "$DEV_DELIVERY_DIR/read"\n',
        "push.sh": 'git push -q origin "$DEV_PUSH_BRANCH"\nexit 3\n',
        "follow.sh": 'git fetch -q && test "$(git rev-parse '
                     '"origin/$DEV_PUSH_BRANCH")" = "$DEV_PUSH_COMMIT"\n'}
    with door(config, loop=RealCommandsLoop) as d:
        ignored(d.app, "scripts/")
        for name, text in scripts.items():
            (d.app / "scripts").mkdir(exist_ok=True)
            (d.app / "scripts" / name).write_text(text)
        assert d.deliver() is False, d.rounds
        assert [(row["pushed"], row["outcome"]) for row in d.rows] == [
            (True, "delivered")] * 2
        assert d.rows[0]["push"]["exit"] == 3 and d.rows[1]["push"] is None
        assert d.out(d.app) and d.out(d.deploy)
        for name in ("App", "Deploy"):
            assert (d.slice_dir / "delivery" / "r1" / f"{name}_before-1"
                    / "read").read_text() == "local: src/slice.py\n"


def test_pilots_halt_ends_a_follow_and_waits_for_a_check_and_a_push():
    """A `follow` only reads, for an hour and more, and is started again. A
    wrapper cut short may or may not have pushed."""
    config = "\n".join([
        rc(doc=False), "[devlock]", "take_origin = true", "[delivery]",
        'before = ["sh scripts/run.sh before"]',
        'push = "sh scripts/run.sh push"',
        'follow = "sh scripts/run.sh follow"']) + "\n"
    with door(config, loop=RealCommandsLoop, ahead=("App",)) as d, \
            halt_file(d.app.parent) as halt, patched(delivery_commands, POLL_S=0.05):
        during, done = d.app.parent / "during", d.app.parent / "done"
        (d.app / "scripts").mkdir()
        ignored(d.app, "scripts/")
        (d.app / "scripts" / "run.sh").write_text(
            f'[ "$(cat {during})" != "$1" ] || touch {halt}\n'
            f'if [ "$1" = follow ] && [ -e {halt} ]; then sleep 5; fi\n'
            "sleep 0.2\n"
            '[ "$1" != push ] || git push -q origin main\n'
            f'echo "$1" >> {done}\n')
        for what, finished in (("before", ["before"]),
                               ("push", ["before", "push"]),
                               ("follow", ["before", "push"])):
            during.write_text(what)
            try:
                d.deliver()
            except Halted:
                pass
            else:
                raise AssertionError(f"no halt in {what}")
            assert done.read_text().split() == finished, what
            assert d.out(d.app) is ("push" in finished)
            halt.unlink()
            d.again()
        during.write_text("")
        assert d.deliver() is False
        assert done.read_text().split() == ["before", "push", "follow"]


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
