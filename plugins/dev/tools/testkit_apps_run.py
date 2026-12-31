"""The trial of a repository with several apps: whole runs of the driver over one made up for it,
from the first phase to the push. It has a root, a library at the top level, two apps, and a group
of docs with a component in the folder of one of them.

Git is real, each repo with an origin of its own, and the sessions are scripted. So is kc's
process, but the manifest in each repo is one that the real kc lists as the script does, and runs
to the same exit codes. Stdlib only.
"""

import contextlib
import json
import tempfile
from pathlib import Path

import kc_environment
import loop_git
from gate_commands import KC_NOTHING_RAN, gate_cmd_key
from repo_apps import app_of
from testkit_apps import VERBS, Apps, AppsLoop
from testkit_delivery import FOLLOW, quiet
from testkit_driver import RunLoop, patched
from testkit_git import moved, plain_git, pushed, sh, with_origin
from testkit_loop import FetchingLoop, V
from testkit_project_command import fence
from testkit_slice import load_state, phase_section, rc

# The verbs that a component declares, where that is not every one: a root whose tests are its
# library's, and docs that are checked and not built.
DECLARES = {"root": ("lint",), "pilot-ui": ("lint", "test"),
            "docs:core": ("test",), "docs:root": ("test",)}

# A project that delivers by the driver, takes in a moved origin, and has its gates run a
# selection of each suite, so that none of their greens stands for a suite in the full test run.
CONFIG = rc(take_origin=True) + f"""
[phase_gate]
selection = true

[doc_gate]
selection = true

[delivery]
follow = "{FOLLOW}"

[[delivery.repos]]
path = "../Chart"
follow = "{FOLLOW}"
"""

# What the apps use, where the trial is of a project that says so: the library at the top level is
# Core's too, and Core's own one the Projects app's.
USES = {"root": [], "core": ["libs/pilot-ui"],
        "projects": ["apps/core/libs/chat"], "docs": []}

OLDER = "0.11.1"        # a version of the plugin that knew no app
SPARED_NONE = "0.11.2"  # one that left no app as it was


def says(answer=USES):
    """The part of an `.aiworkflowrc` that names a command which prints
    `answer`."""
    command = f"echo '{json.dumps(answer)}'"
    return f"\n[apps]\nlibraries = {json.dumps(command)}\n"


def manifest(components, root):
    """The `.kubecoder/project.yaml` of the repo at `root` that has kc list
    `components`, with a statement for each verb that one declares."""
    return "projects:\n" + "".join(
        f'  "{name}":\n    cwd: {cwd.relative_to(root)}\n' + "".join(
            f"    {verb}: echo {verb} of {name}\n"
            for verb in DECLARES.get(name, VERBS))
        for name, cwd in components.items())


class TrialLoop(AppsLoop):
    """AppsLoop that fetches origin. `steps` is what each gate and each full
    test run ran, in order, as (`P<id>`, `full` or the gate's role, its
    commands), and `sweeps` the record of each full test run as it was made.
    `older` is a version of the plugin that the run began on: before the apps,
    OLDER, as that began one."""

    _fetch_origin = FetchingLoop._fetch_origin
    _stand = RunLoop._stand

    def __init__(self, slice_dir, script, older=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.older, self.steps, self.sweeps = older, [], []

    def _new_state(self):
        state = super()._new_state()
        if self.older:
            state["plugin_version"] = self.older
        if self.older == OLDER:
            del state["by_app"]
        return state

    def _gate_exec(self, argv, cwd, log_file, env=None):
        red = super()._gate_exec(argv, cwd, log_file, env)
        component, verb = gate_cmd_key(argv)
        return red or (0 if verb in DECLARES.get(component, VERBS)
                       else KC_NOTHING_RAN)

    @contextlib.contextmanager
    def _step(self, name):
        at = len(self.ran)
        yield
        self.steps.append((name, self.ran[at:]))

    def _run_gate(self, phase_id, *args, **kw):
        with self._step(f"P{phase_id}"):
            return super()._run_gate(phase_id, *args, **kw)

    def _run_gate_sweep(self, *args, **kw):
        with self._step("full"):
            sweep = super()._run_gate_sweep(*args, **kw)
        self.sweeps.append(json.loads(json.dumps(sweep)))
        return sweep

    def _run_doc_gate(self, ds, *args, role="doc-gate", **kw):
        with self._step(role):
            return super()._run_doc_gate(ds, *args, role=role, **kw)


class Trial(Apps):
    """An `Apps` whose slice is at its start. `far` has another clone of each
    repo by its name, for what others push, and `r` is the loop of the last
    run."""

    def __init__(self, tmp, more=""):
        self.far = {}
        super().__init__(tmp, config=CONFIG + more)
        (self.slice_dir / "state.json").unlink(missing_ok=True)

    def begin(self, root, files):
        lists = self.lists.get(root.name)
        if lists is None:       # the spec repo
            super().begin(root, files)
            return
        super().begin(root, {**files, str(kc_environment.MANIFEST_REL):
                             manifest(lists(root), root)})
        self.far[root.name] = with_origin(self.tmp, root)

    # -- what a session or somebody else does --------------------------------------

    def writes(self, *paths, root=None):
        """A session's effect: a commit that changes `paths`."""
        return lambda loop: self.commit(*paths, root=root)

    def others_push(self, path, text="theirs\n", and_=None):
        """A session's effect: meanwhile somebody pushes a change of `path`,
        beside the session's own effect `and_`."""
        def effect(loop):
            far = self.far["repo"]
            sh(far, "pull", "-q", "--ff-only")
            pushed(far, path, text)
            if and_ is not None:
                and_(loop)
        return effect

    def others_move(self, old, new, adds=None):
        """A session's effect: meanwhile somebody moves the file `old` to `new`,
        with the components `adds`, each with its folder, in the manifest: kc
        lists them where that is checked out."""
        listed = str(kc_environment.MANIFEST_REL)

        def effect(loop):
            far, was = self.far["repo"], self.lists["repo"]

            def every(cwd):
                return {**was(cwd), **{name: Path(cwd) / at
                                       for name, at in (adds or {}).items()}}

            self.lists["repo"] = lambda cwd: every(cwd) if all(
                f'"{name}"' in (Path(cwd) / listed).read_text()
                for name in adds or {}) else was(cwd)
            sh(far, "pull", "-q", "--ff-only")
            moved(far, old, new, **{listed: manifest(every(far), far)})
        return effect

    def names(self, *named):
        """A session's effect: meanwhile the plan gains the apps `named`, each
        `<app> — <why>`."""
        def effect(loop):
            text = loop.plan_path.read_text()
            loop.plan_path.write_text(text.replace(
                "## Phases\n", "## Apps that run too\n\n" + "".join(
                    f"- {row}\n" for row in named) + "\n## Phases\n"))
        return effect

    # -- a run ---------------------------------------------------------------------

    def runs(self, target, wrote, named=(), review=None, docs=None):
        """A whole run of one phase on `target`, whose session does `wrote`,
        the plan naming the apps `named`: the review's and the docs' sessions
        do `review` and `docs`. It ends with everything pushed."""
        self.plan(*named, phases=[phase_section("1", "The work", target)])
        assert self.starts([
            (*V[step], *([does] if does else [])) for step, does in (
                ("exec_done", wrote), ("review_signoff", review),
                ("doc_done", docs), ("test_clean", None))
        ]) == 0, self.log[-3000:]
        self.all_out()

    def starts(self, script, **kw):
        """The whole of the real `run()` over the sessions of `script`, or its
        resume: its exit code."""
        self.r = TrialLoop(self.slice_dir, script, repo_root=self.repo, **kw)
        code = quiet(lambda: self.exits(self.r))
        assert not self.r.script, (code, self.log[-3000:])
        return code

    def all_out(self):
        """The driver delivered, and each repo's origin has its base."""
        state = load_state(self.slice_dir)
        assert state["delivery"]["rounds"][-1]["outcome"] == "delivered"
        for name in self.far:
            root = self.tmp / name
            sh(root, "fetch", "-q")
            assert sh(root, "rev-parse", "main") == sh(
                root, "rev-parse", "origin/main"), name

    # -- what it ran ---------------------------------------------------------------

    def full_runs(self, name="repo"):
        """The apps of the repo `name` that each full test run was of, every
        component of each. One left as an earlier run had it is none."""
        return [self.apps_of(name, sweep) for sweep in self.r.sweeps]

    def ran_in(self, step, name="repo"):
        """What the steps called `step` ran in the repo `name`."""
        return [key for called, keys in self.r.steps if called == step
                for key in keys if key[0] == name]

    def before_push(self, name="repo"):
        """The gate before the push in the repo `name`, over its passes: (what
        it ran, the apps that it left out in the last one)."""
        rows = [row for row in load_state(self.slice_dir)["history"]
                if row["role"] == "delivery-gate"
                and row.get("repo", str(self.repo)) == str(self.tmp / name)]
        return self.ran_in("delivery-gate", name), rows[-1].get("left_out", [])

    def apps_run(self, name="repo"):
        """The apps of the repo `name` that anything ran of in the whole run,
        by a component's name."""
        return {app_of(part) for repo, part, _ in self.r.ran
                if repo == name and part}


@contextlib.contextmanager
def trial(more=""):
    """A `Trial`, its git real and what kc lists its own, with `more` in its
    repo's `.aiworkflowrc`."""
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fence(Path(tmp).resolve()):
        t = Trial(tmp, more)
        with patched(kc_environment, load_project_dirs=t.components), \
                patched(loop_git, WORKTREE_ROOT=t.tmp / "worktrees"):
            yield t
