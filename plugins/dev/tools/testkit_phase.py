"""One phase in the repo it works in: the specs repo, which is worked on in a worktree, faked
or over real git, and the code repo over real git; with what its writer does there, what a
round that died left uncommitted, and a base that moved meanwhile. Stdlib only.
"""

import shutil
from pathlib import Path

import gate_commands
import kc_environment
from testkit_driver import PROJECT, patched
from testkit_git import sh, with_origin
from testkit_loop import RealGitLoop, V, run_to_exit
from testkit_slice import make_slice, phase_section, rc


def specs_as_target(tmp):
    """make_slice's specs tree, made resolvable as a sibling Target."""
    (Path(tmp) / "specs" / ".git").mkdir(parents=True, exist_ok=True)
    return "../specs"


def specs_phase(slice_dir, tmp, title="Contract slimming"):
    (slice_dir / "plan.md").write_text(
        "# plan\n\n" + phase_section("1", title, specs_as_target(tmp)))
    return (Path(tmp) / "specs").resolve()


def gated_specs(tmp):
    """The spec tree with a manifest of its own, so its phase has a gate."""
    (Path(tmp) / "specs" / ".kubecoder").mkdir(exist_ok=True)
    (Path(tmp) / "specs" / ".kubecoder" / "project.yaml").write_text(
        "projects: {}\n")


def specs_worktree(loop, pid="1"):
    """Where the fake loop puts P<pid>'s worktree of the specs repo."""
    return loop.worktree_root / "specs" / f"074-P{pid}"


# A dead round's work as `git diff HEAD` answers it — the trailing blank
# context line and the final newline are what `git apply` reads, so the
# set-aside keeps them.
DEAD_ROUND_DIFF = ("diff --git a/src/api.py b/src/api.py\n"
                   "--- a/src/api.py\n+++ b/src/api.py\n"
                   "@@ -1,2 +1,3 @@\n def handler():\n+    return 1\n \n")


def set_aside_dir(slice_dir):
    return slice_dir / "phases" / "P1" / "set-aside"


def commits_round(root):
    """A code-writer effect: the round commits its work, leaving `root`
    clean — the fake's `reset` leaves an unmodelled tree as it found it."""
    def effect(loop):
        loop.fake_git.dirty_roots[str(root)] = ""
    return effect


def dead_round_in(loop, root, untracked=()):
    """`root` as a round that died uncommitted left it: DEAD_ROUND_DIFF
    tracked, and `untracked` on disk (path → text)."""
    lines = [" M src/api.py"] + [f"?? {p}" for p in untracked]
    loop.fake_git.dirty_roots[str(root)] = "\n".join(lines) + "\n"
    loop.fake_git.uncommitted[str(root)] = DEAD_ROUND_DIFF
    loop.fake_git.untracked[str(root)] = list(untracked)
    for rel, text in dict(untracked).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)


def real_shared_slice(tmp, body=""):
    """A slice whose one phase targets the specs repo, over real git: the
    specs and the code repo each a repo with everything committed on main,
    the specs carrying a manifest (so the phase has a gate) and api.md, ten
    lines the phase and the other writers of these tests edit. The project
    runs neither a test nor a doc phase and never pushes, so one session
    follows its slice review, the one that rules the criteria."""
    slice_dir, repo = make_slice(
        tmp, phases=[("1", "Contract", "../specs", False, body)],
        config=rc(test=False, doc=False, push=False))
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    gated_specs(tmp)
    (specs / "api.md").write_text("".join(f"line {n}\n" for n in range(1, 11)))
    for where in (specs, repo):
        sh(where, "init", "-q", "-b", "main")
        sh(where, "add", "-A")
        sh(where, "commit", "-qm", "init")
    return slice_dir, repo, specs


def edit_line(path, n, text):
    lines = path.read_text().splitlines(keepends=True)
    lines[n - 1] = text + "\n"
    path.write_text("".join(lines))


def phase_work(*also):
    """A script step's effect: the writer changes api.md's first line in its
    worktree and commits it; then each of `also`, called with the loop."""
    def effect(loop):
        work = Path(loop.state["phases"]["1"]["worktree"])
        edit_line(work / "api.md", 1, "line 1, the phase's")
        sh(work, "commit", "-qam", "P1: the contract")
        for step in also:
            step(loop)
    return effect


def shared_run(slice_dir, repo, specs, *also, loop=RealGitLoop, **kw):
    """One phase on the shared specs repo, its writer doing `phase_work`."""
    r = loop(slice_dir, [(*V["exec_done"], phase_work(*also)),
                         V["review_signoff"], V["test_clean"]],
             repo_root=repo, **kw)
    with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
        code = run_to_exit(r)
    return r, code


def real_code_slice(tmp, push=False):
    """A slice whose one phase works on the code repo in place and names
    `docs/runbook.md`, over real git: the specs and the code repo committed
    on main, the code repo with an origin and another clone of it (the
    third value). One session follows its slice review, the one that rules the
    criteria — and, with `push`, the driver's own push before it, the project's
    `test_phase` off."""
    slice_dir, repo = make_slice(
        tmp, phases=[("1", "Runbook", PROJECT, False,
                      "Rewrite the restart section of `docs/runbook.md`.\n")],
        config=rc(test=False, doc=False, push=push))
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    (repo / "docs").mkdir()
    (repo / "docs" / "runbook.md").write_text("restart: by hand\n")
    for where in (specs, repo):
        sh(where, "init", "-q", "-b", "main")
        sh(where, "add", "-A")
        sh(where, "commit", "-qm", "init")
    return slice_dir, repo, with_origin(tmp, repo)


def cuts_and_commits(seen):
    """A script step's effect: the writer notes the commit its branch was
    cut from, then commits its work on the branch."""
    def effect(loop):
        repo = loop.repo_root
        seen["cut_from"] = sh(repo, "rev-parse", "HEAD")
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src" / "work.py").write_text("the phase's\n")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "P1: the work")
    return effect


def spec_check_cmd(work, base="base123"):
    """The spec check a spec-repo phase's gate opens with (AIWF-68), as a
    command line: the plugin's own tool, against the review's base."""
    return " ".join(gate_commands.spec_check_argv(base, Path(work)))


def spec_check_hint(work, base="base123"):
    return gate_commands.SPEC_CHECK_HINT.format(argv=spec_check_cmd(work, base))


def moved_base(loop, count, rebased_to="new222", branch="phase/074-P1"):
    """A base branch that gained `count` commits while the phase ran, and the
    sha the phase branch takes when it rebases onto it."""
    loop.fake_git.ahead[f"{branch}..main"] = count
    loop.fake_git.revs[branch] = "old111"
    loop.fake_git.rebased_head = rebased_to
