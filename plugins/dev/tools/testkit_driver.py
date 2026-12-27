"""The driver as every suite has it: loaded once a process, with what would reach
the machine stubbed.

A stub stands here and nowhere else, with one value for all the suites, on the
module that defines the name, and the function it replaces is saved right above
it. A suite that needs another answer swaps it for the length of a `with`
(`patched`). Whatever takes a name of the driver's takes it from here, or
imports this file beside the script that does: the stubs are set as it loads.
Stdlib only.
"""

import contextlib
import os
import tempfile
from pathlib import Path

import close_out_store
import pilot_client
import run_loop

# What `run_loop.run_kc_session` is before any test patches it
# (`ScriptedLoop.run` refuses to call it).
REAL_KC_SESSION = run_loop.run_kc_session
RunLoop = run_loop.RunLoop
Bailout = run_loop.Bailout
parse_plan = run_loop.parse_plan
parse_rulings = run_loop.parse_rulings

# The driver reads the component set from `kc project list` in run(). The
# suite has no kc, so that seam is stubbed with a single component whose cwd
# is the repo root — every session the loop would spawn is faked anyway.
PROJECT = "app"
run_loop.load_project_dirs = lambda cwd: {PROJECT: Path(cwd)}

# The tool check reads the pod's running tool containers from `kc env
# describe`. The suite's pod is stubbed as running `python` alone; the tests
# of the check script their own (`running`).
RUNNING = {"python"}
REAL_RUNNING_TOOLS = run_loop.running_tools
run_loop.running_tools = lambda: set(RUNNING)
# The service check reads the pod's services from the same describe; the
# suite's pod runs none (as this environment's does), and no fixture's config
# declares one but the service tests' own.
RUNNING_SERVICES: set[str] = set()
REAL_RUNNING_SERVICES = run_loop.running_services
run_loop.running_services = lambda: set(RUNNING_SERVICES)
# A red gate asks the same describe whether a service was OOM-killed while it
# ran (AIWF-139); the suite's pod has killed none, and the tests of the check
# script their kills (`describing`).
REAL_OOM_KILLED_SERVICES = run_loop.oom_killed_services
run_loop.oom_killed_services = lambda since: []
# Which repos kc marks shared comes from the same describe; the suite's
# environment shares none, and the tests of a shared repo's phase say which
# of theirs is.
REAL_SHARED_REPO_DIRS = run_loop.shared_repo_dirs
run_loop.shared_repo_dirs = lambda: set()
# So do the repos config.yaml declares, asked when a repo-path Target is
# missing; the suite's environment declares none, so a missing Target reads
# as a wrong path, and the tests of one not cloned yet say which it is.
REAL_DECLARED_REPO_DIRS = run_loop.declared_repo_dirs
run_loop.declared_repo_dirs = lambda: {}
# A shared repo's phase works in a worktree under WORKTREE_ROOT. Never the
# pod's own scratch root from the suite: the scripted loops point it into
# their test's tmp dir for the run (`ScriptedLoop.run`), and this is the
# floor under any call that goes round them.
run_loop.WORKTREE_ROOT = (Path(tempfile.gettempdir())
                          / "aiworkflow-suite-worktrees")

# spawn_flags copies the promoted MCP servers out of the user-level
# ~/.claude.json. That seam is stubbed with a home that does not exist, so no
# test reads or writes the operator's own files; nothing is promoted and the
# flags are the bare trim. The tests that exercise the promotion point the
# seam at a throwaway home of their own (`promoted_home`).
NO_HOME = Path(tempfile.gettempdir()) / "aiworkflow-suite-no-home"
run_loop._user_home = lambda: NO_HOME

# The version guard reads Claude Code's installed_plugins.json, which on the
# machine running the suite names whatever is installed there — not this
# tree's version. Pointed at a file that does not exist, the guard fails open;
# the tests that exercise it write their own (`installed`).
run_loop.INSTALLED_PLUGINS = NO_HOME / "installed_plugins.json"
# The suite's loops run from this checkout, which the guard lets pass as a
# --plugin-dir run's (runs_from_checkout). Stood in for an install here, so
# the guard's tests see it bail; the tests of a checkout point it elsewhere.
run_loop.PLUGINS_HOME = run_loop.TOOLS_DIR.parent.parent
# The run records go under the installed plugin's data folder, which is in
# the plugin home: this checkout's `plugins/` above, the operator's own on a
# test that points it back. Stubbed as a folder that cannot be told, so no
# loop of the suite keeps records; the tests of the records give theirs a
# folder in their own tmp dir (`records_in`).
REAL_PLUGIN_DATA_DIR = run_loop.plugin_data_dir
run_loop.plugin_data_dir = lambda tools_dir=None: None

# Pilot's halt file is the host's (`/work/...`): a pod running the suite while
# a halt holds would halt every run in it. Pointed at a file that does not
# exist; the tests of the halt make one of their own (`halt_file`).
run_loop.HALT_FILE = NO_HOME / "quota-limit-halt-requested"


# `wait` publishes a run's steps to the Pilot its session's environment names
# (`PILOT_MCP_URL`), and a pod running the suite inside a Pilot session has
# one. The opener seam is pointed at a refusal, so no test reaches it; the
# tests of the publishing put a fake of their own there (`pilot`).
def _no_pilot(request, timeout=None):
    raise AssertionError(f"a test reached Pilot at {request.full_url}")


pilot_client.OPENER = _no_pilot

# The day the close-out report dates what it writes is the one the suite was loaded on: a
# test asks for it more than once, and midnight can fall between two of its calls.
_DAY = close_out_store._today()
close_out_store._today = lambda: _DAY


class patched(contextlib.ContextDecorator):
    """Swap module attributes for the duration of a `with` block — the tests
    run under pytest and standalone, so no fixtures."""

    def __init__(self, module, **attrs):
        self.module = module
        self.attrs = attrs
        self.saved = {}

    def __enter__(self):
        for name, value in self.attrs.items():
            self.saved[name] = getattr(self.module, name)
            setattr(self.module, name, value)
        return self

    def __exit__(self, *exc):
        for name, value in self.saved.items():
            setattr(self.module, name, value)
        return False


@contextlib.contextmanager
def environ(**values):
    saved = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
