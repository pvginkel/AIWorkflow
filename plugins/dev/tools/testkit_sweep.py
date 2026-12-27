"""The driver's own full test run, only kc's process behind it scripted, and the gate after
it. Stdlib only.
"""

import contextlib
import io
import subprocess
from pathlib import Path

import driver_config
import kc_environment
from testkit_driver import PROJECT, patched
from testkit_gate import KcExitLoop
from testkit_git import sh
from testkit_loop import TIMED_OUT
from testkit_slice import make_slice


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
