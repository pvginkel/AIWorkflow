"""The driver's own full test run, only kc's process behind it scripted, and the gate after
it. Stdlib only.
"""

import contextlib
import io
import subprocess
from pathlib import Path

import driver_config
import gate_commands
import kc_environment
from testkit_driver import PROJECT, RunLoop, patched
from testkit_gate import KcExitLoop, split_components
from testkit_git import sh
from testkit_loop import TIMED_OUT
from testkit_slice import KC_FULL_NAME, make_slice


class SweepRunLoop(KcExitLoop):
    """KcExitLoop whose sweep commands are scripted per (component, verb)
    as a list of steps, one per run in order (exit 0 once spent): an exit
    code, TIMED_OUT, or a callable standing in for the suite — it does on
    disk what the suite would and returns the exit code."""

    def __init__(self, slice_dir, script, sweep_steps=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.sweep_steps = {k: list(v) for k, v in (sweep_steps or {}).items()}
        self.sweep_argvs = []

    def _gate_exec(self, argv, cwd, log_file, env=None):
        if not self._sweeping:
            return super()._gate_exec(argv, cwd, log_file, env)
        steps = self.sweep_steps.get((argv[4], argv[2]), [])
        step = steps.pop(0) if steps else 0
        self.sweep_argvs.append(list(argv))
        if step is TIMED_OUT:
            raise subprocess.TimeoutExpired(argv, driver_config.GATE_TIMEOUT)
        rc_ = step() if callable(step) else step
        log_file.write(f"{' '.join(argv)}: exit {rc_}\n")
        return rc_


def run_sweep(loop, repo, components=None, head="abc123def4567"):
    """One full test run over `repo`, outside a run, with `components` as `kc
    project list` gives them (the suite's one component at the repo root
    by default) and `head` as the commit it runs on: the sweep record and
    what it announced."""
    loop.state.setdefault("history", [])
    out = io.StringIO()
    listed = components or {PROJECT: Path(repo)}
    with patched(kc_environment, load_project_dirs=lambda cwd: dict(listed)), \
            contextlib.redirect_stdout(out):
        sweep = loop._run_gate_sweep([repo], {str(repo): head})
    return sweep, out.getvalue()


def greens_repo(tmp):
    """A slice and its repo under real git, code and docs committed."""
    slice_dir, repo = make_slice(tmp)
    (repo / "app.py").write_text("print('app')\n")
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", "init")
    return slice_dir, repo


def doc_gate_runs(loop):
    """What a gate after the full test run runs from here on, each command as
    a string."""
    calls = []
    loop._doc_gate_exec = lambda argv, log_file: calls.append(
        " ".join(argv)) or 0
    return calls


def sweep_block_of(r, sweep):
    """The full test run as the review's and Acceptance's dispatches carry
    it."""
    return r._sweep_block(sweep, "GREEN-STANCE")


def sweep_row(sweep, component, verb="test"):
    return next(row for row in sweep["results"]
                if row["component"] == component and row["verb"] == verb)


API = ('def get(x):\n    """Return x, doubled."""\n    return x * 2\n')


def tail_repo(tmp, config=None, files=None, loop=None,
              components=split_components, **kw):
    """A slice and its repo under real git, laid out as split_components
    lists it, `files` beside, swept once over `components`, green unless
    `kw`, the loop's own, scripts another: (the loop, the repo)."""
    slice_dir, repo = make_slice(tmp, config=config)
    for rel, text in (("frontend/App.tsx", "app\n"), ("backend/api.py", API),
                      ("backend/worker/job.py", "run = 1\n"),
                      ("docs/page.md", "page\n"), *(files or {}).items()):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", "init")
    r = (loop or SweepRunLoop)(slice_dir, [], repo_root=repo, **kw)
    r._spec_root = (Path(tmp) / "specs").resolve()
    r.state["bases"] = {str(repo): "main"}
    run_sweep(r, repo, components(repo), sh(repo, "rev-parse", "HEAD"))
    return r, repo


def tail_gate(r, ds, components=split_components, red=()):
    """One run of a gate after the full test run, the driver's own: (green, the
    commands it ran as `<component> <verb>`), the ones in `red` red."""
    calls = []

    def fake_exec(argv, log_file):
        calls.append(f"{argv[4]} {argv[2]}")
        return 1 if calls[-1] in red else 0

    r._doc_gate_exec = fake_exec
    with patched(kc_environment, load_project_dirs=components):
        green, _ = RunLoop._run_doc_gate(r, ds)
    return green, calls


def verbs(*components):
    return [f"{c} {v}" for v in ("lint", "build", "test") for c in components]


EVERY = verbs("root", "frontend", "backend", "worker")


def kc_pytest_out(component, tests, full="/tmp/kc/project/" + KC_FULL_NAME):
    """What `kc project test` prints for one component whose pytest ran
    `tests` tests green: its head, the runner's summary, its full output."""
    return (f"{component}: cexec x uv run pytest    [  OK  ]\n"
            f"==== {tests} passed in 1.0s ====\n"
            f"full output: {full}\n")


def counted(repo, component, tests, passed=True):
    return {"repo": Path(repo).name, "component": component, "tests": tests,
            "passed": passed}


class KcCountsLoop(SweepRunLoop):
    """SweepRunLoop whose kc runs print, after their exit line, what
    `outputs` holds for their (component, verb) — the component None for a
    whole-repo command."""

    def __init__(self, slice_dir, script, outputs=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.outputs = dict(outputs or {})

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        text = self.outputs.get(gate_commands.gate_cmd_key(argv))
        if text:
            log_file.write(text)
        return rc_


def sweep_fixer_records(state):
    return [rec for rec in state.get("base_dispatches") or []
            if rec["role"] == "test-fixer"]


def red_facts_of(r, sweep, component=PROJECT):
    """What a red phase, the operator's question and a noted red's close-out
    entry say of a red row: (the lines of its runs' files, the driver's
    measurement)."""
    return r._red_facts(sweep_row(sweep, component))
