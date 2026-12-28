"""The driver's own gate with only kc's process behind it scripted, a phase run through it,
what its commands print and leave behind, a repo's components with the paths they name, and,
of the rounds on a red, the prompts, the test-fixer's history rows and the merge base's
worktree. Stdlib only.
"""

import os
import socket
from pathlib import Path

import kc_environment
import loop_git
from testkit_driver import PROJECT, RunLoop, patched
from testkit_loop import ScriptedLoop, run_to_exit
from testkit_phase import gated_specs, specs_phase, specs_worktree
from testkit_slice import (
    component_argv,
    lint_argv,
    load_state,
    make_slice,
    phase_section,
    ruled_plan,
)


def dockerimages_components(cwd):
    cwd = Path(cwd)
    return {"backup-server": cwd / "backup-server" / "src",
            "architecture": cwd, "git-sync": cwd / "git-sync",
            "webhook-relay": cwd / "webhook-relay" / "src"}


ARCH_YAML = "git-sync/architecture.yaml"

# kc's full output past the cap, in bytes the tests can write by hand: a
# 16-byte head, a 32-byte tail (AIWF-131).
SMALL_CAP = {"FULL_OUTPUT_HEAD": 16, "FULL_OUTPUT_TAIL": 32}

FULL_TAIL = "tail-line-abcde\n== 12 passed ==\n"   # 32 bytes

APP_TEST = f"kc project test --project {PROJECT}"

GOLDEN_EXIT = ("Exit: /wt/RecipeImportServerSpecs/golden holds no kept card.",
               "! _pytest.outcomes.Exit: /wt/golden holds no kept card. !")
COVERAGE_BAR = ("FAIL Required test coverage of 80% not reached. Total "
                "coverage: 79.12%", "==== 88 passed in 83.74s ====")


class KcExitLoop(ScriptedLoop):
    """ScriptedLoop running the driver's OWN phase gate and sweep command —
    only the kc process behind them is scripted, by exit code: `gate_rcs` in
    order for the phase gate's every other command (0 once spent),
    `lint_rcs` in order for its `kc project lint` commands (3 once spent: a
    project with no lint to run, so a test that scripts none sees the gate
    it always did), `sweep_rcs` by (component, verb) for the full test run
    (0 when absent)."""

    _run_gate = RunLoop._run_gate
    _run_sweep_cmd = RunLoop._run_sweep_cmd
    _doc_gate_exec = RunLoop._doc_gate_exec

    def __init__(self, slice_dir, script, gate_rcs=(), sweep_rcs=None,
                 lint_rcs=(), **kw):
        super().__init__(slice_dir, script, **kw)
        self.gate_rcs = list(gate_rcs)
        self.lint_rcs = list(lint_rcs)
        self.sweep_rcs = dict(sweep_rcs or {})
        self.kc_runs = []    # (argv, cwd, rc)
        # kc_runs' phase-gate rows, sweep apart: its lint commands apart from
        # the rest, and every one of them in the order run
        self.phase_gate_runs = []
        self.phase_lint_runs = []
        self.phase_gate_order = []
        self._sweeping = False

    def _run_gate_sweep(self, targets, heads, only=None):
        self._sweeping = True
        try:
            return super()._run_gate_sweep(targets, heads, only=only)
        finally:
            self._sweeping = False

    def _gate_exec(self, argv, cwd, log_file, env=None):
        lint = argv[:3] == ["kc", "project", "lint"]
        if self._sweeping:
            rc_ = self.sweep_rcs.get((argv[4], argv[2]), 0)
        elif lint:
            rc_ = self.lint_rcs.pop(0) if self.lint_rcs else 3
        else:
            rc_ = self.gate_rcs.pop(0) if self.gate_rcs else 0
        self.kc_runs.append((list(argv), Path(cwd), rc_))
        if not self._sweeping:
            (self.phase_lint_runs if lint
             else self.phase_gate_runs).append(self.kc_runs[-1])
            self.phase_gate_order.append(self.kc_runs[-1])
        log_file.write(f"{' '.join(argv)}: exit {rc_}\n")
        return rc_


def outputs_of(loop, pid="1"):
    return loop.slice_dir / "phases" / f"P{pid}"


def gate_rows(slice_dir):
    return [h for h in load_state(slice_dir)["history"] if h["role"] == "gate"]


def root_components(cwd):
    return {PROJECT: Path(cwd), "root": Path(cwd)}


ROOT_ARGV = ["kc", "project", "test", "--project", "root"]
BARE_ARGV = ["kc", "project", "test"]
ROOT_LINT_ARGV = ["kc", "project", "lint", "--project", "root"]
BARE_LINT_ARGV = ["kc", "project", "lint"]


def split_components(cwd):
    """A manifest whose components sit in directories of their own — one
    nested in another's — beside root, in manifest order."""
    cwd = Path(cwd)
    return {"root": cwd, "frontend": cwd / "frontend",
            "backend": cwd / "backend", "worker": cwd / "backend" / "worker"}


def apps_components(cwd):
    """A manifest of several apps: the root's, with a library at the top level;
    Core, with a component of the docs' in its folder; and Projects."""
    cwd = Path(cwd)
    return {"root": cwd, "pilot-ui": cwd / "libs" / "pilot-ui",
            "core:backend": cwd / "apps" / "core" / "backend",
            "core:frontend": cwd / "apps" / "core" / "frontend",
            "projects:backend": cwd / "apps" / "projects" / "backend",
            "docs:core": cwd / "apps" / "core" / "docs",
            "docs:root": cwd / "docs"}


def gate_entry(name, outcome, lint=None):
    """`name`'s `gate_projects` entry: its test's outcome, and the lint's
    beside it — kc's "nothing ran" unless given, as KcExitLoop's lint
    answers unscripted, and waived with a waived test."""
    lint = lint or ("waived" if outcome == "waived" else "nothing_ran")
    return {"project": name, "cmd": " ".join(component_argv(name)),
            "outcome": outcome,
            "lint": {"cmd": " ".join(lint_argv(name)), "outcome": lint}}


def touched_gate_run(tmp, script, gate_rcs, touched, target="frontend",
                     rulings=(), components=split_components, setup=None,
                     config=None):
    """One phase on `target` whose diff touches the files `touched`, gated
    by the driver's own gate over scripted kc exit codes; `config` is the
    repo's `.aiworkflowrc`, `rc()`'s where None."""
    slice_dir, repo = make_slice(tmp, phases=[("1", "First phase", target)],
                                 config=config)
    if rulings:
        ruled_plan(slice_dir, *rulings,
                   body=phase_section("1", "First phase", target))
    r = KcExitLoop(slice_dir, script, repo_root=repo, gate_rcs=gate_rcs)
    r.fake_git.diff_files = "\n".join(touched)
    if setup is not None:
        setup(r)
    with patched(kc_environment, load_project_dirs=components):
        code = run_to_exit(r)
    return slice_dir, repo, r, code


def gate_diffs(loop):
    """The `diff --name-only` calls the phase gate made for its touched
    components — `<base>..HEAD`, where the reviewer's secrets scan reads
    `<base>..<sha>`."""
    return [c for _, c in loop.fake_git.calls
            if c[:3] == ("diff", "--name-only", "--no-renames")
            and c[-1].endswith("..HEAD")]


TREE = "7ee0" * 10        # what a stubbed content_tree answers


def tree_is(tree):
    return patched(loop_git, content_tree=lambda root: tree)


def linting(*rcs):
    """touched_gate_run's `setup`: the gate's lint commands exit with `rcs`
    in order."""
    return lambda loop: setattr(loop, "lint_rcs", list(rcs))


ACCEPT_BACKEND_LINT = "accept backend lint — red before this slice, ANS-99"


def spec_gate_run(tmp, script, gate_rcs=(), manifest=False):
    """One phase on the spec repo, in its worktree, gated by the driver's
    own gate over scripted exit codes: (the slice, the worktree, the loop,
    the exit code)."""
    slice_dir, repo = make_slice(tmp)
    if manifest:
        gated_specs(tmp)
    specs_phase(slice_dir, tmp)
    r = KcExitLoop(slice_dir, script, repo_root=repo, gate_rcs=gate_rcs)
    code = run_to_exit(r)
    return slice_dir, specs_worktree(r), r, code


MIGRATION_ARGV = ["sh", "-c", "heads-are-one"]


class KcFullOutputLoop(KcExitLoop):
    """KcExitLoop whose phase-gate kc runs close the way kc's do, on a
    `full output:` line — naming `full_outputs` in order, one per run, and
    none once spent."""

    def __init__(self, slice_dir, script, full_outputs=(), **kw):
        super().__init__(slice_dir, script, **kw)
        self.full_outputs = list(full_outputs)

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        if not self._sweeping and self.full_outputs:
            log_file.write(f"full output: {self.full_outputs.pop(0)}\n")
        return rc_


def kc_full_log(tmp, name, text):
    path = Path(tmp) / name
    path.write_text(text)
    return str(path)


def fixer_prompt(loop):
    return next(p for role, p in loop.prompts if role == "test-fixer")


def base_tree(loop, repo="repo", pid="1"):
    """Where the loop measures P<pid>'s merge base: a worktree of `repo`'s
    own, beside a shared repo's phase worktree."""
    return loop.worktree_root / repo / f"074-P{pid}-merge-base"


LONG_AGO = 1_600_000_000   # an mtime from 2020: a file no run here wrote


def suite_writes(rc_, files, mtime=None):
    """A sweep step: the suite writes `files` ({path: text or bytes}) and
    exits `rc_`; `mtime` back-dates what it wrote."""
    def step():
        for path, content in files.items():
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content)
            if mtime is not None:
                os.utime(path, (mtime, mtime))
        return rc_
    return step


CEXEC_MISSING = ('cexec: tool "aac-tools" is not available in this '
                 "environment; the tools it has are: python; if you just "
                 "added it to .kubecoder/config.yaml, run `kc env restart` "
                 "to apply it\n")


class MissingToolLoop(KcExitLoop):
    """KcExitLoop whose red kc runs print cexec's missing-tool line."""

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        if rc_ == 1:
            log_file.write(CEXEC_MISSING)
        return rc_


def gate_fix_prompts(r):
    """The prompts of the code-writer's gate fix rounds, in order."""
    return [p for role, p in r.prompts
            if role == "code-writer" and p.startswith("The gate for phase")]


def fixer_rows(slice_dir):
    return [h for h in load_state(slice_dir)["history"]
            if h["role"] == "test-fixer"]


def base_add(loop, repo="repo", pid="1", sha="base123"):
    """The `git worktree add` of P<pid>'s merge base worktree, locked."""
    reason = (f"slice 074 P{pid}, its merge base's measurement: "
              f"{os.environ.get('KUBECODER_ENVIRONMENT_ID') or '?'} "
              f"{socket.gethostname()} pid {os.getpid()}")
    return ("worktree", "add", "--detach", "--lock", "--reason", reason,
            str(base_tree(loop, repo, pid)), sha)
