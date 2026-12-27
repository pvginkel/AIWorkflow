"""Preflight over a stand-in for the `subprocess` module: main() for one profile, a check
expected to bail, the sync over a fixed list of repos, and the repos on disk that the checks look
for. Stdlib only.
"""

import contextlib
import fcntl
import io
import json
import os
import subprocess
import tempfile
import types
from pathlib import Path

import github_target
import kc_environment
import preflight
import preflight_answer
import preflight_config
import preflight_git
import preflight_kc
import preflight_refactor
import preflight_repos
import preflight_slice
import preflight_sync
import project_config
from testkit_driver import patched

# The sync also walks the workflow's scratch clones under /work/scratch. The
# suites point that root at a directory that does not exist, so no test sees
# the pod's own clones; the tests about them patch in a root of their own.
github_target.SCRATCH_ROOT = (Path(tempfile.gettempdir())
                              / "preflight-suite-no-scratch")


class fake_subprocess:
    """Stands in for the `subprocess` module: records argv, replays a result."""

    def __init__(self, returncode=0, stdout="", stderr=""):
        self.result = (returncode, stdout, stderr)
        self.calls = []

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        code, out, err = self.result
        return subprocess.CompletedProcess(argv, code, out, err)


def argv_has(tokens, argv):
    """Do these tokens appear in argv, in order (not necessarily adjacent)?"""
    rest = iter(argv)
    return all(any(token == seen for seen in rest) for token in tokens)


class scripted_subprocess:
    """Stands in for the `subprocess` module across a multi-command sequence:
    records every argv in `.calls` and answers each call from `(matcher,
    (rc, stdout, stderr))` rules, first match wins, `(0, "", "")` by default.

    A matcher is a token or a tuple of tokens that must appear in the argv in
    order — `"fetch"` answers every fetch, `("/work/Specs", "rebase")` only one
    repo's. A list of answers is given out one call at a time, its last one
    repeated — a repo that changes between two looks."""

    def __init__(self, rules=()):
        self.rules = [((m,) if isinstance(m, str) else tuple(m), r)
                      for m, r in rules]
        self.calls = []

    def run(self, argv, **kwargs):
        argv = list(argv)
        self.calls.append(argv)
        for tokens, answer in self.rules:
            if argv_has(tokens, argv):
                if isinstance(answer, list):
                    answer = answer.pop(0) if len(answer) > 1 else answer[0]
                return subprocess.CompletedProcess(argv, *answer)
        return subprocess.CompletedProcess(argv, 0, "", "")

    def called(self, *tokens):
        return any(argv_has(tokens, argv) for argv in self.calls)


def _main(profile, subproc, slice_=None, as_json=False):
    """main() for one profile (and `--slice`, `--json`) with `kc` on PATH and
    a stubbed subprocess: (exit_code, stdout, stderr), exit_code None when it
    passed."""
    stdout, stderr = io.StringIO(), io.StringIO()
    kc_on_path = types.SimpleNamespace(which=lambda name: "/usr/local/bin/kc")
    argv = types.SimpleNamespace(profile=profile, slice=slice_, json=as_json)
    parser = types.SimpleNamespace(
        add_argument=lambda *a, **k: None, parse_args=lambda: argv)
    fake_argparse = types.SimpleNamespace(ArgumentParser=lambda **k: parser)
    with patched(preflight_kc, subprocess=subproc, shutil=kc_on_path), \
            patched(preflight_git, subprocess=subproc), \
            patched(preflight, argparse=fake_argparse):
        with contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr):
            try:
                preflight.main()
            except SystemExit as exit_:
                return exit_.code, stdout.getvalue(), stderr.getvalue()
    return None, stdout.getvalue(), stderr.getvalue()


@contextlib.contextmanager
def stubbed(**stubs):
    """Each of `stubs`, for the length of a `with`, in the place of the check
    of its name, in the one module that has it."""
    with contextlib.ExitStack() as stack:
        for name, stub in stubs.items():
            [module] = [m for m in (preflight_config, preflight_git, preflight_kc,
                                    preflight_refactor, preflight_repos,
                                    preflight_slice, preflight_sync)
                        if hasattr(m, name)]
            stack.enter_context(patched(module, **{name: stub}))
        yield


def run_main(profile, subproc, slice_=None):
    """main() as `_main` gives it, as (exit_code, stderr)."""
    code, _, stderr = _main(profile, subproc, slice_)
    return code, stderr


DAEMON_DOWN = ("worker daemon:  FAILED (unreachable: connection refused)\n"
               "controller:     ok (reachable, authenticated)\n")


def a_config(**over):
    """A ProjectConfig with nothing on disk — these checks are about which
    fields the profile consults, not about the files they name."""
    fields = {"root": Path("/repo"), "path": Path("/repo/.aiworkflowrc"),
              "spec_repo": None, "design_philosophy": None,
              "test_phase": True, "test_strategy": None,
              "doc_phase": True, "doc_plan": None,
              "devlock_lease": None, "push": True, "push_deploys": True,
              "push_deploys_stated": False}
    fields.update(over)
    return project_config.ProjectConfig(**fields)


def refused(fn, *args):
    """Run a check expected to bail; return (code, message)."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            fn(*args)
    except SystemExit as e:
        return e.code, err.getvalue()
    raise AssertionError(f"{fn.__name__} passed where it should have bailed")


APP = Path("/work/App")


def repo_rules(counts, dirty="", first=()):
    """What a healthy repo answers: its upstream, its ahead/behind counts and
    its porcelain status (`symbolic-ref` and everything else take the stub's
    default rc 0). `first` goes in front, for the one call a test breaks."""
    return [*first,
            (("rev-parse", "@{u}"), (0, "origin/main\n", "")),
            ("rev-list", (0, counts, "")),
            (("status", "--porcelain"), (0, dirty, ""))]


@contextlib.contextmanager
def synced(subproc, roots=(APP,)):
    """Patch preflight for a `check_synced` run over a fixed repo list — the
    repo set is `sync_roots`' business, so no filesystem is touched here —
    and with no real wait: a test that counts the waits patches `_sleep`
    again inside."""
    with patched(preflight_git, subprocess=subproc,
                 _sleep=lambda seconds: None), \
            patched(preflight_sync, sync_roots=lambda root, cfg: list(roots)):
        yield


def _checkout(path):
    (path / ".git").mkdir(parents=True)
    return path


@contextlib.contextmanager
def held_run_lock(lock, note):
    """Hold `lock` the way the run loop's SliceLock does — an exclusive flock
    on a read-write fd, the holder's note written into it — for the block."""
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.write(fd, note.encode())
        yield
    finally:
        os.close(fd)


def a_spec_repo(tmp, *slices):
    """A spec repo on disk with these slice folders (paths under `slices/`)
    and a git dir."""
    spec = Path(tmp) / "Specs"
    for rel in slices:
        (spec / "slices" / rel).mkdir(parents=True)
    (spec / "slices").mkdir(parents=True, exist_ok=True)
    (spec / ".git").mkdir()
    return spec


HOLDER = "host: env-b\npid: 4242\nstarted: 2026-09-24T10:00:00+00:00\n"

SIB = Path("/work/Sib")
OTHER = Path("/work/Other")
CONFLICT = (1, "", "CONFLICT (content): in app.py\n")


def planned(subproc, roots, strict, cfg=None):
    """check_synced under plan over `roots`, the repos in `strict` blocking;
    returns what it printed (it must not bail)."""
    out = io.StringIO()
    with synced(subproc, roots=roots), contextlib.redirect_stdout(out):
        preflight_sync.check_synced(roots[0], cfg, {p.resolve() for p in strict})
    return out.getvalue()


def passed_over(said, name):
    """One warning line for `name`, saying why planning went on."""
    assert said.count("\n") == 1, said
    assert said.startswith(f"warning: `{name}` "), said
    assert "plan targets no part of" in said and "planning goes on" in said
    assert "`/dev:run-slice`'s preflight refuses it" in said


def declared(*dirs):
    """What `kc_environment.declared_repo_dirs` answers with `dirs` declared."""
    return lambda: {Path(d).resolve(): f"https://github.com/acme/{Path(d).name}"
                    for d in dirs}


def cloning_main(profile, app, cfg, slice_, declares):
    """main() with every check but the clone check stubbed out, and kc's
    declared repos answered by `declares`. Returns (exit_code, stderr)."""
    quiet = {name: (lambda *a, **k: None) for name in (
        "check_kc", "check_kc_status", "check_manifest", "check_pointer",
        "remove_spec_tree_guard", "check_phase_pointers", "check_devlock",
        "check_clean_tree", "check_synced", "check_refactor",
        "check_baseline_build")}
    with stubbed(repo_root=lambda: app,
                 load_config=lambda root: cfg, **quiet), \
            patched(kc_environment, declared_repo_dirs=declares):
        return run_main(profile, fake_subprocess(), slice_)


def failure_of(fn, *args):
    """Run a check expected to fail; return its Failure."""
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            fn(*args)
    except preflight_answer.Failure as failure:
        return failure
    raise AssertionError(f"{fn.__name__} passed where it should have failed")


def run_json(profile, subproc, slice_=None):
    """main() under --json: (exit_code, the object on stdout, stderr)."""
    code, stdout, stderr = _main(profile, subproc, slice_, as_json=True)
    return code, json.loads(stdout), stderr
