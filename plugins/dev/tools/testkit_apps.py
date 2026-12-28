"""A slice at its full test run in a repo with several apps, over real git: the repos and what
each lists, its phases and its other commits, the run and the gates after it with only kc's
process scripted. Stdlib only.
"""

import contextlib
import io
import shutil
import tempfile
import types
from pathlib import Path

import kc_environment
import loop_git
from gate_commands import gate_cmd_key
from testkit_driver import RunLoop, patched
from testkit_gate import apps_components
from testkit_git import plain_git, sh
from testkit_loop import run_to_exit
from testkit_slice import make_slice
from testkit_sweep import SweepRunLoop

VERBS = ("lint", "build", "test")
EVERY_APP = ["root", "core", "projects", "docs"]

# a file for each folder that `apps_components` has, and one that is no component's
FILES = ("README.md", "libs/pilot-ui/button.ts", "apps/dependencies.toml",
         "apps/core/backend/api.py", "apps/core/frontend/App.tsx",
         "apps/core/libs/chat/chat.ts", "apps/core/docs/page.md",
         "apps/projects/backend/api.py", "docs/page.md")


def of(*parts):
    """Every command of the components `parts`, as a gate goes over them."""
    return [("repo", part, verb) for verb in VERBS for part in parts]


class AppsLoop(SweepRunLoop):
    """SweepRunLoop over real git. `ran` is every command of a full test run
    and of a gate after it, as (the repo's name, component, verb), the
    component None for a whole repo's, and `reds` those of them that are
    red."""

    _run_doc_gate = RunLoop._run_doc_gate

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        for name in ("git", "git_ok", "git_raw"):
            setattr(self, name, types.MethodType(getattr(RunLoop, name), self))
        self.ran, self.reds = [], set()

    def _fetch_origin(self, root):
        pass

    def _git_attempt(self, *args, root):
        return RunLoop._git_attempt(self, *args, root=root)

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        return self._gate_exec(argv, cwd, log_file, env)

    def _gate_exec(self, argv, cwd, log_file, env=None):
        key = (Path(cwd).name, *gate_cmd_key(argv))
        self.ran.append(key)
        log_file.write(f"{' '.join(argv)}\n")
        return 1 if key in self.reds else 0


class Apps:
    """The slice, its repo `repo` with the apps of `apps_components`, and any
    repo that `sibling` puts beside it, each with what `kc project list` says
    of it in `lists`. The loop `r` is at the end of its phases."""

    def __init__(self, tmp, config=None):
        self.tmp = Path(tmp).resolve()
        self.slice_dir, self.repo = make_slice(self.tmp, config=config)
        self.lists = {"repo": apps_components}
        self.plan()
        specs = self.tmp / "specs"
        shutil.rmtree(specs / ".git")
        for root, files in ((specs, {}),
                            (self.repo, dict.fromkeys(FILES, "one\n"))):
            self.begin(root, files)
        self.r = AppsLoop(self.slice_dir, [], repo_root=self.repo)
        self.r.state = {
            "slice": self.slice_dir.name, "created_at": "t", "by_app": True,
            "bases": {str(self.repo): "main"}, "phases": {}, "history": [],
            "sweep_runs": 0, "gate_sweep": None, "run_phase": "sweep"}
        self.r.project_dirs = self.components(self.repo)
        self.r._ensure_report()

    def plan(self, *named, phases=(), rulings=()):
        """The plan, with the apps `named` that run too, each `<app> — <why>`,
        the driver `rulings` and the sections `phases`."""
        text = "# plan\n\n"
        for heading, rows in (("Apps that run too", named),
                              ("Driver rulings", rulings)):
            if rows:
                text += f"## {heading}\n\n" + "".join(
                    f"- {row}\n" for row in rows) + "\n"
        (self.slice_dir / "plan.md").write_text(
            text + "## Phases\n\n" + "\n".join(phases))

    def components(self, cwd):
        lists = self.lists.get(Path(cwd).name)
        return lists(cwd) if lists else {"app": Path(cwd)}

    def begin(self, root, files):
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        sh(root, "init", "-q", "-b", "main")
        sh(root, "add", "-A")
        sh(root, "commit", "-qm", "init")

    def sibling(self, name, lists=None, manifest=True, touched=True):
        """One more repo, one of the run's where `touched`."""
        root = self.tmp / name
        root.mkdir()
        if lists:
            self.lists[name] = lists
        self.begin(root, {"a.txt": "one\n", **(
            {".kubecoder/project.yaml": "projects: {}\n"} if manifest else {})})
        if touched:
            self.r.state["bases"][str(root)] = "main"
        return root

    def commit(self, *paths, root=None, text=None, subject="work"):
        """A commit that changes the files at `paths`: its sha."""
        root = root or self.repo
        for path in paths:
            at = root / path
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text((at.read_text() if at.exists() else "") + "more\n"
                          if text is None else text)
        sh(root, "add", "-A")
        sh(root, "commit", "--allow-empty", "-qm", subject)
        return sh(root, "rev-parse", "HEAD")

    def phase(self, pid, *paths, root=None, target="root", **more):
        """Phase `pid`, merged with a commit that changes `paths`."""
        root = root or self.repo
        base = sh(root, "rev-parse", "HEAD")
        head = self.commit(*paths, root=root, subject=f"P{pid}: work")
        self.r.state["phases"][pid] = {
            "status": "merged", "target": target,
            "landed": {"root": str(root), "base": base, "head": head}, **more}
        return base, head

    def take_origin(self, *paths, root=None):
        """A commit of origin's that changes `paths`, taken into the repo as
        the driver takes one: the slice's own rebased onto it, where it has
        any, and the commit before the slice moved. On the record of the full
        test run, which it is owed again for."""
        root = root or self.repo
        start = self.r._slice_start(root)
        if start:
            sh(root, "checkout", "-q", "--detach", start)
        theirs = self.commit(*paths, root=root, subject="origin's")
        if start:
            sh(root, "rebase", "-q", "--onto", theirs, start, "main")
            self.r.state.setdefault("slice_starts", {})[str(root)] = theirs
        self.sweep.setdefault("origin_since", []).append(str(root))

    def full_run(self, made=None):
        """The full test run, where one is owed, or by the call `made`: the
        apps of `repo` that it is of, none where it was not made."""
        self.r.ran.clear()
        was = self.r.state["sweep_runs"]
        self.quietly(made or self.r._ensure_gate_sweep)
        return self.apps_of() if self.r.state["sweep_runs"] > was else []

    def apps_of(self, name="repo", sweep=None):
        """The apps of the repo `name` that the record has rows of, in
        manifest order: a row for each verb of every component of each, or it
        fails."""
        ran = [(name, row["component"], row["verb"])
               for row in (sweep or self.sweep)["results"]
               if Path(row["repo"]).name == name]
        listed = self.components(self.tmp / name)
        by_app = {}
        for part in listed:
            by_app.setdefault(part.partition(":")[0] if ":" in part
                              else "root", []).append(part)
        out = [app for app, parts in by_app.items()
               if any(key[1] in parts for key in ran)]
        assert sorted(ran) == sorted(
            (name, part, verb) for app in out for part in by_app[app]
            for verb in VERBS), ran
        return out

    def gate(self, root=None, ds=None, **kw):
        """One run of a gate after the full test run: (what it ran, its
        history row)."""
        self.r.ran.clear()
        self.quietly(lambda: self.r._run_doc_gate(
            {"gate_runs": 0} if ds is None else ds, root=root, **kw))
        return list(self.r.ran), self.r.state["history"][-1]

    def left_out(self, sweep=None):
        """The apps on record as left out, by the name of their repo."""
        out = {}
        for row in (sweep or self.sweep).get("left_out", ()):
            out.setdefault(Path(row["repo"]).name, []).append(row["app"])
        return out

    @property
    def sweep(self):
        return self.r.state["gate_sweep"]

    @property
    def log(self):
        return (self.slice_dir / "log.txt").read_text()

    def quietly(self, call):
        with contextlib.redirect_stdout(io.StringIO()):
            return call()

    @staticmethod
    def exits(loop):
        """The whole of the real `run()`: its exit code."""
        return run_to_exit(loop)


@contextlib.contextmanager
def apps(**kw):
    """An `Apps`, its git real and what kc lists its own."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        world = Apps(tmp, **kw)
        with patched(kc_environment, load_project_dirs=world.components), \
                patched(loop_git, WORKTREE_ROOT=world.tmp / "worktrees"):
            yield world
