"""Tests for run_sweep_course.py: Pilot's halt before a full test run and between its commands, the
run that goes on after it where it stood, and the greens that any stop leaves. Git is real, and no
suite and no session runs.
"""

import contextlib
import io
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_delivery import DoorLoop, door  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import split_components  # noqa: E402
from testkit_git import local_commit, plain_git, pushed, real_log, sh  # noqa: E402
from testkit_lease import LeasedLoop, leased_slice  # noqa: E402
from testkit_loop import RealGitLoop, V, halt_file, run_to_exit  # noqa: E402
from testkit_phase import cuts_and_commits  # noqa: E402
from testkit_script import coded, pushes_the_slice  # noqa: E402
from testkit_slice import load_state, tail_world  # noqa: E402
from testkit_sweep import SweepRunLoop, greens_repo, sweep_row  # noqa: E402


def every(*roots):
    """Each command of a full test run over `roots`, one component each."""
    return [(root.name, verb) for root in roots
            for verb in ("lint", "build", "test")]


class Halts:
    """A loop whose full test run has Pilot's halt begin while its command
    number `halts_in` runs, in `halt`; `ran` is what each command of it was."""

    halts_in = halt = None

    def _run_sweep_cmd(self, root, component, verb, *args, **kw):
        row = super()._run_sweep_cmd(root, component, verb, *args, **kw)
        self.ran = [*getattr(self, "ran", ()), (Path(root).name, verb)]
        if len(self.ran) == self.halts_in:
            self.halt.touch()
        return row


class HaltingLoop(Halts, RealGitLoop):
    """A whole run over real git."""


class HaltingLeasedLoop(Halts, LeasedLoop):
    """The same in a project that takes origin and has a lease."""


class HaltingDoorLoop(Halts, DoorLoop):
    """The same from Delivery's door on."""


def silent(call):
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        return call()


def sweep_rows(state):
    return [h for h in state["history"] if h["role"] == "sweep"]


def steps(state, kind="sweep"):
    """The steps of `kind` that Pilot shows: each code and state."""
    return [(s["code"], s["state"]) for s in state["progress"]
            if s["code"].split("-")[0] == kind]


# -- a whole run ---------------------------------------------------------------

def test_a_halt_before_a_full_test_run_makes_none_of_it():
    """As on PilotApp's slice 089, where it began while a session worked: no
    command runs, and no number is drawn and no step begun. The resume makes
    the run whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            halt_file(tmp) as halt:
        slice_dir, repo, sib, _ = tail_world(tmp)
        first, second, review = coded(repo, sib)

        def works(loop):
            second[2](loop)
            halt.touch()
        r = HaltingLoop(slice_dir, [first, (*second[:2], works)],
                        repo_root=repo)
        assert silent(lambda: run_to_exit(r)) == 7
        state = load_state(slice_dir)
        assert not hasattr(r, "ran") and state["sweep_runs"] == 0
        [stop] = state["halts"]
        assert (stop["at"], stop["run_phase"]) == (
            "before the full test run", "sweep")
        assert steps(state) == [("sweep", "pending")]
        assert "sweep_halted" not in state

        halt.unlink()
        r = HaltingLoop(slice_dir, [review, V["doc_done"], (
            *V["test_clean"], pushes_the_slice(repo, sib))], resume=True,
                        repo_root=repo)
        assert silent(lambda: run_to_exit(r)) == 0 and not r.script
        assert r.ran == every(sib, repo)
        assert [row["round"] for row in sweep_rows(load_state(slice_dir))] \
            == [1]


def test_the_run_goes_on_after_a_halt_where_it_stood():
    """Between two commands of a repo, and between two repos. What ran does
    not run again, and the record, the history and Pilot's step have one run
    under one number, as though nothing had stopped it."""
    for halts_in, at in ((1, f"Sibling/{PROJECT} build"),
                         (3, f"repo/{PROJECT} lint")):
        with tempfile.TemporaryDirectory() as tmp, plain_git(), \
                halt_file(tmp) as halt:
            slice_dir, repo, sib, _ = tail_world(tmp)
            first, second, review = coded(repo, sib)
            r = HaltingLoop(slice_dir, [first, second], repo_root=repo)
            r.halts_in, r.halt = halts_in, halt
            assert silent(lambda r=r: run_to_exit(r)) == 7
            done, left = every(sib, repo)[:halts_in], \
                every(sib, repo)[halts_in:]
            assert r.ran == done
            state = load_state(slice_dir)
            [stop] = state["halts"]
            assert (stop["at"], stop["run_phase"]) == (
                f"in full test run r1, before {at}", "sweep")
            assert state["gate_sweep"] is None and not sweep_rows(state)
            assert steps(state) == [("sweep", "active")]
            assert [(Path(g["repo"]).name, g["verb"])
                    for g in state["gate_greens"]] == done
            began = state["sweep_halted"]["started_at"]

            # what it ran for before the halt is time of the run's too
            state["sweep_halted"]["spent_s"] += 1000
            r.state = state
            r._save_state()
            halt.unlink()
            r = HaltingLoop(slice_dir, [review, V["doc_done"], (
                *V["test_clean"], pushes_the_slice(repo, sib))], resume=True,
                            repo_root=repo)
            assert silent(lambda r=r: run_to_exit(r)) == 0 and not r.script
            assert r.ran == left
            state = load_state(slice_dir)
            assert state["sweep_runs"] == 1 and "sweep_halted" not in state
            sweep = state["gate_sweep"]
            assert (sweep["run"], sweep["outcome"]) == (1, "green")
            assert [(Path(row["repo"]).name, row["verb"])
                    for row in sweep["results"]] == every(sib, repo)
            assert not [row for row in sweep["results"] if "reused" in row]
            [row] = sweep_rows(state)
            assert row["started_at"] == began and "reused" not in row
            assert 1000 <= row["duration_s"] < 1100
            assert row["summary"] == "6 command(s)"
            assert steps(state) == [("sweep", "done")]
            log = (slice_dir / "log.txt").read_text()
            assert (f"[full test run] Sibling/{PROJECT} lint → not run again: "
                    "GREEN before the halt") in log


def test_a_halted_run_goes_on_before_origin_is_taken():
    """Origin moved while the run stood halted. Taken first, as before any
    other full test run, it would leave none of the greens. It comes in before
    the push, and the run made for it is the next one."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            halt_file(tmp) as halt:
        slice_dir, repo, other = leased_slice(tmp)
        r = HaltingLeasedLoop(slice_dir, [
            (*V["exec_done"], cuts_and_commits({}))], repo_root=repo)
        r.halts_in, r.halt = 2, halt
        assert silent(lambda: run_to_exit(r)) == 7
        pushed(other, "src/one.py", "one = 1\n")

        halt.unlink()
        seen = []
        r = HaltingLeasedLoop(slice_dir, [
            (*V["review_signoff"], lambda loop: seen.append(
                (list(loop.ran), real_log(repo)[0]))),
            (*V["test_clean"], lambda loop: sh(
                repo, "push", "-q", "origin", "main"))],
                              resume=True, repo_root=repo)
        assert silent(lambda: run_to_exit(r)) == 0 and not r.script
        assert seen == [([("repo", "test")], "P1: the work")]
        assert r.ran == [("repo", "test"), *every(repo)]
        state = load_state(slice_dir)
        assert [row["round"] for row in sweep_rows(state)] == [1, 2]
        [took] = state["test_origin"]
        assert (took["how"], took["sweep"]) == ("rebased", 2)


def test_a_halt_in_the_run_that_delivery_makes_for_origins_commits():
    """It is no exception to the safe points. The step of Delivery stands
    still, nobody holds the lease, and the resume goes on with that run, in
    the repo origin came into alone, before it takes what reached origin
    since."""
    with halted_in_delivery() as (d, halt):
        state = d.r.state
        [stop] = state["halts"]
        assert (stop["at"], stop["run_phase"]) == (
            f"in full test run r2, before App/{PROJECT} build", "sweep")
        assert d.r.ran == [("App", "lint")] and not d.r.devlock.held
        assert state["gate_sweep"]["run"] == 1
        assert state["test_origin"][0]["sweep"] is None
        assert steps(state) == [("sweep", "done"), ("sweep-2", "active")]
        assert steps(state, "delivery") == [("delivery", "active")]

        pushed(d.app_far, "src/later.py", "y = 1\n")
        halt.unlink()
        assert d.runs([V["test_clean"]], at="sweep") == 0
        assert d.out(d.app)
        assert d.r.ran == [("App", "build"), ("App", "test"),
                           *every(d.app)]
        state = d.r.state
        assert [row["round"] for row in sweep_rows(state)] == [2, 3]
        assert [row["sweep"] for row in state["test_origin"]] == [2, 3]
        assert steps(state) == [("sweep", "done"), ("sweep-2", "done"),
                                ("sweep-3", "done")]
        assert steps(state, "delivery") == [("delivery", "done")]


@contextlib.contextmanager
def halted_in_delivery():
    """The door, its run halted behind the first command of the full test run
    that it makes for origin's commits, and the halt file."""
    with door(loop=HaltingDoorLoop, ahead=("App",)) as d, \
            halt_file(d.slice_dir.parent) as halt:
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        loop = d.loop

        def halting(script=(), **kw):
            r = loop(script, **kw)
            r.halts_in, r.halt = 1, halt
            return r
        d.loop = halting
        assert d.runs([]) == 7
        d.loop = loop
        yield d, halt


# -- the run alone ---------------------------------------------------------------

class CourseLoop(Halts, SweepRunLoop):
    """A full test run by itself, each command scripted."""


@contextlib.contextmanager
def alone(steps=None):
    """A slice's repo with the components of `split_components`, `go` a full
    test run over it, by a fresh driver on the state the last one left, and
    the halt file: `go(halts_in, steps)` is (the loop, the record, or None for
    a run that was stopped)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            halt_file(tmp) as halt, \
            patched(kc_environment, load_project_dirs=split_components):
        slice_dir, repo = greens_repo(tmp)

        def go(halts_in=None, steps=None):
            halt.unlink(missing_ok=True)
            r = CourseLoop(slice_dir, [], repo_root=repo, sweep_steps=steps)
            if (slice_dir / "state.json").exists():
                r.state = load_state(slice_dir)
            r.state.setdefault("history", [])
            r.halts_in, r.halt = halts_in, halt
            sweep = None
            with contextlib.suppress(Halted, KeyboardInterrupt):
                sweep = silent(lambda: r._run_gate_sweep(
                    [repo], {str(repo): sh(repo, "rev-parse", "HEAD")}))
            r.did = [f"{argv[4]} {argv[2]}" for argv in r.sweep_argvs]
            return r, sweep
        yield repo, go


# the order of a full test run: a component's three verbs, then the next one's
ORDER = [f"{c} {v}" for c in ("root", "frontend", "backend", "worker")
         for v in ("lint", "build", "test")]


def test_a_red_met_before_a_halt_is_the_runs_when_it_goes_on():
    """With its re-run and its files. The suite would pass by now, and does not
    run again: the record has it red, for the road of every red."""
    with alone() as (_, go):
        r, _ = go(6, {("frontend", "test"): [1, 1]})
        assert r.did == [*ORDER[:6], "frontend test"]
        [was] = [row for row in r.state["sweep_halted"]["rows"]
                 if row["outcome"] == "red"]
        assert was["rerun"]["outcome"] == "red"
        assert "frontend test" not in greens_of(r)

        r, sweep = go()
        assert r.did == ORDER[6:]
        assert (sweep["run"], sweep["outcome"]) == (1, "red")
        assert sweep_row(sweep, "frontend") == was
        assert [f"{row['component']} {row['verb']}"
                for row in sweep["results"]] == ORDER


def test_a_run_halted_twice_keeps_what_ran_before_either_halt():
    with alone() as (_, go):
        go(1, {("root", "lint"): [1]})
        r, _ = go(4)
        assert r.did == ORDER[1:5]
        assert len(r.state["sweep_halted"]["rows"]) == 5
        r, sweep = go()
        assert r.did == ORDER[5:]
        assert (sweep["run"], sweep["outcome"]) == (1, "red")
        assert sweep_row(sweep, "root", "lint")["outcome"] == "red"


def test_a_red_from_before_a_halt_runs_again_once_a_repo_moved():
    """Somebody may have seen to it, as over a run that is done. So the run is
    a new one, and takes the greens that the change leaves."""
    with alone() as (repo, go):
        go(3, {("root", "build"): [1]})
        local_commit(repo, "page.md")
        r, sweep = go()
        assert r.did == [cmd for cmd in ORDER if cmd != "root test"]
        assert (sweep["run"], sweep["outcome"]) == (2, "green")
        assert sweep_row(sweep, "root")["reused"] == "sweep r1"
        assert "sweep_halted" not in r.state


def greens_of(r):
    return [f"{g['component']} {g['verb']}" for g in r.state["gate_greens"]]


def killed():
    raise KeyboardInterrupt


def test_any_other_stop_leaves_the_greens_of_the_commands_that_ran():
    """A kill in a command: the run after it is a new one, under the next
    number, which takes each of them. A red runs again, since whoever resumes
    may have put right what it came from."""
    with alone() as (_, go):
        r, sweep = go(steps={("root", "build"): [1],
                             ("frontend", "lint"): [killed]})
        assert sweep is None and "sweep_halted" not in r.state
        assert r.did == ORDER[:4] and greens_of(r) == ["root lint",
                                                       "root test"]
        r, sweep = go()
        assert r.did == ["root build", *ORDER[3:]]
        assert (sweep["run"], sweep["outcome"]) == (2, "green")
        assert [f"{row['component']} {row['verb']}"
                for row in sweep["results"] if row.get("reused")] == [
            "root lint", "root test"]


def test_a_green_is_kept_on_the_tree_that_its_command_began_on():
    """A suite that changes a file is none, and neither is the one that puts
    the file back. Those before it, between and after it are, each on the tree
    it found."""
    with alone() as (repo, go):
        page = repo / "app.py"
        was = page.read_text()

        def writes(text):
            return lambda: page.write_text(text) and 0
        r, _ = go(steps={("root", "build"): [writes("changed = 1\n")],
                         ("frontend", "build"): [writes(was)]})
        assert r.did == ORDER
        assert greens_of(r) == [cmd for cmd in ORDER if cmd not in (
            "root build", "frontend build")]
        trees = {cmd: g["tree"] for cmd, g in
                 zip(greens_of(r), r.state["gate_greens"], strict=True)}
        between = {"root test", "frontend lint"}
        assert {trees[cmd] for cmd in trees if cmd not in between} == {
            sh(repo, "rev-parse", "HEAD^{tree}")}
        assert len({trees[cmd] for cmd in between}) == 1
        assert trees["root test"] != trees["root lint"]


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
