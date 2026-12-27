"""A slice's commits in real git, and those that a phase's verdict leaves out.
Stdlib only.
"""

import contextlib
import json
import shutil
import tempfile
from pathlib import Path

from testkit_delivery import conf, quiet
from testkit_driver import PROJECT
from testkit_git import plain_git, sh, with_origin
from testkit_loop import FetchingLoop, V, run_to_exit
from testkit_slice import make_sibling, make_slice


def change(root, path, text, subject=None):
    file = Path(root) / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    sh(root, "add", path)
    sh(root, "commit", "-qm", subject or f"changes {path}")
    return sh(root, "rev-parse", "HEAD")


def entry(root, sha, **more):
    return {"repo": str(root), "sha": sha, **more}


@contextlib.contextmanager
def world(tail=(), body="", phases=None, origins=True, **config):
    """A slice whose P1 works on App, with a sibling Lib that no phase targets
    but where `phases` says so. Yields (what a run of the script is, App, Lib,
    the slice's folder)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        tmp = Path(tmp).resolve()
        slice_dir, repo = make_slice(
            tmp, phases=phases or [("1", "Backend", PROJECT, False, body)],
            config=conf(deploy=(), lease=False, **config))
        lib = make_sibling(tmp, name="Lib")
        specs = tmp / "specs"
        shutil.rmtree(lib / ".git", ignore_errors=True)
        shutil.rmtree(specs / ".git")
        for where in (specs, repo, lib):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init", "--allow-empty")
        with_origin(tmp, repo)
        if origins:
            with_origin(tmp, lib)

        def run(script, cls=FetchingLoop, **kw):
            r = cls(slice_dir, script, repo_root=repo, **kw)
            code = quiet(lambda: run_to_exit(r))
            r._slice_lock.release()
            return r, code
        yield run, repo, lib, slice_dir


def writes(repo, elsewhere, report=True):
    """The code-writer: a commit on its branch in `repo`, and one in
    `elsewhere`, which its verdict names given `report`."""
    verdict = {**V["exec_done"][1]}

    def effect(loop):
        change(repo, "src/work.py", "done\n")
        sha = change(elsewhere, "src/fix.py", "fixed\n", "fix it next door")
        if report:
            verdict["commits"] = [entry(elsewhere, sha)]
            for path in loop.slice_dir.glob("phases/P1/executor_result_r1.json"):
                path.write_text(json.dumps(verdict))    # the real `_spawn`'s
    return ("code-writer", verdict, effect)
