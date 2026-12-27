#!/usr/bin/env python3
"""What a checkout must not have about it before a slice starts: the retired spec-tree guard, which
is removed, a run loop's phase branch checked out, and uncommitted changes in the target repo.
"""

import fcntl
import os
import re
from pathlib import Path

import project_config
from preflight_answer import Refusal, fail, note
from preflight_git import _git, current_branch
from preflight_slice import find_slice_dir

# ---------------------------------------------------------------------------
# The retired spec-tree guard. Plugins 0.9.86–0.9.92 installed a pre-commit
# hook in the spec repo's git dir that refused a commit on a `phase/*` branch
# the committing session's environment did not name — a phase then branched
# the shared spec tree in place. From 0.9.93 such a phase works in a linked
# worktree of its own, whose commits are on its phase branch and run the
# shared git dir's hooks, so the guard would refuse every one of them. Every
# profile removes it; an environment still on an older plugin puts it back at
# its own preflight until it is updated, and the next preflight here removes
# it again.
# ---------------------------------------------------------------------------

GUARD_MARKER = "# aiworkflow spec-tree guard"


def remove_spec_tree_guard(cfg: project_config.ProjectConfig | None) -> None:
    """Delete the spec repo's pre-commit hook where git looks for it
    (`core.hooksPath` honoured) when it is the retired guard — its text
    carries GUARD_MARKER — and say so in one line. A hook without the marker
    is someone else's and is left alone; no hook, no spec repo, or a spec
    repo that is no git repo is nothing to do. A guard that cannot be
    deleted is an environment failure (exit 2): every commit a spec-repo
    phase makes in its worktree would meet it."""
    if cfg is None or cfg.spec_repo is None:
        return
    where = _git(["-C", str(cfg.spec_repo), "rev-parse", "--git-path",
                  "hooks/pre-commit"])
    if where.returncode != 0 or not where.stdout.strip():
        return
    target = Path(where.stdout.strip())
    if not target.is_absolute():
        target = cfg.spec_repo / target
    try:
        text = target.read_text(errors="replace")
    except OSError:
        return
    if GUARD_MARKER not in text:
        return
    try:
        target.unlink()
    except OSError as e:
        fail(2, "spec_tree_guard",
             f"Could not remove the retired spec-tree guard {target} ({e}): "
             f"a phase on the spec repo works in a worktree of its own, and "
             f"the guard refuses its commits there.",
             f"Delete {target}.")
    note("spec_tree_guard",
         f"removed the retired spec-tree guard {target} — a phase on the "
         f"spec repo works in a worktree of its own, and the guard would "
         f"refuse its commits there", warning=False)


# ---------------------------------------------------------------------------
# A repo on a run loop's phase branch. The loop checks `phase/<slice>-P<id>`
# (the doc phase: `phase/<slice>-docs`) out in the phase's target repo — a
# shared repo and the spec repo in a worktree of their own instead — and
# checks the base back out once the phase merges, or at a bail. Met here, the
# branch is usually a live run's, often another environment's: pushing it,
# tracking it or checking something else out changes that run's branch under
# it. So such a repo is refused before any
# other check looks at it, naming the run when its run.lock is held.
# ---------------------------------------------------------------------------

PHASE_BRANCH = re.compile(r"phase/(\d+)-")


def run_lock_holder(lock: Path) -> str | None:
    """The holder's note when a live driver holds `lock`, else None.

    A probe that must not disturb the holder: opened read-only and never
    created, so the note is neither truncated nor rewritten; a shared lock
    tried non-blocking, released at once (the window where a starting driver
    would find it busy is that one call)."""
    try:
        fd = os.open(lock, os.O_RDONLY)
    except OSError:
        return None  # no run.lock — no run has held it
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            note = os.read(fd, 4096).decode(errors="replace").strip()
            return note or "(no holder note)"
        fcntl.flock(fd, fcntl.LOCK_UN)
        return None
    finally:
        os.close(fd)


def _indented(note: str) -> str:
    return "\n".join(f"  {line}" for line in note.splitlines())


def refuse_phase_branch(repo: Path, branch: str | None,
                        cfg: project_config.ProjectConfig | None) -> None:
    """Refuse (a Refusal, exit 1) a repo on a `phase/` branch — telling a
    live run's branch from one a bail left, and never advising a push or an
    upstream."""
    if branch is None or not branch.startswith("phase/"):
        return
    name, path = repo.name, str(repo)
    match = PHASE_BRANCH.match(branch)
    num = match.group(1) if match else None
    spec = cfg.spec_repo if cfg is not None else None
    slice_dir = find_slice_dir(spec, num) if spec and num else None
    head = f"`{name}` ({path}) is on `{branch}`"

    if slice_dir is None:
        whose = f" for slice {num}" if num else ""
        where = f" under {spec / 'slices'}" if spec and num else ""
        raise Refusal(
            1,
            f"{head}, a run loop's phase branch{whose} — not a branch to "
            f"push or track. Preflight found no slice folder{where} to tell "
            f"whether that run is live.",
            f"If it is, wait for its phase to merge (the run checks the base "
            f"branch back out itself); if it is not, once any work on the "
            f"branch is committed, check `{name}`'s base branch back out.")

    lock = slice_dir / "run.lock"
    holder = run_lock_holder(lock)
    if holder is None:
        raise Refusal(
            1,
            f"{head}, a phase branch left by slice {num}'s run "
            f"({slice_dir}), which is not running — nothing holds its "
            f"run.lock. A bail leaves the branch checked out; the slice's "
            f"log.txt says why.",
            f"Once any work on the branch is committed, check `{name}`'s base "
            f"branch back out. Never push a phase branch or give it an "
            f"upstream: it is the run's own.")

    live = (f"{head}, the phase branch of slice {num}'s run ({slice_dir}), "
            f"and that run is live")
    raise Refusal(
        1,
        f"{live} — {lock} is held by:\n{_indented(holder)}\n"
        f"The run checked this branch out for its phase and checks the base "
        f"branch back out itself once the phase merges.",
        f"Wait for that. Do not set an upstream, push, or check anything out "
        f"in `{name}` meanwhile — each would change a live run's branch "
        f"under it.",
        summary=f"{live} ({lock} is held).")


def check_clean_tree(root: Path,
                     cfg: project_config.ProjectConfig | None = None) -> None:
    # A dirty tree on a phase branch is most likely a live run's writer at
    # work — "commit or stash" is the one advice that must not reach it.
    try:
        refuse_phase_branch(root, current_branch(root), cfg)
    except Refusal as refusal:
        fail(refusal.code, "clean_tree", refusal.fact, refusal.fix,
             refusal.output)
    result = _git(["-C", str(root), "status", "--porcelain"])
    if result.stdout.strip():
        fail(1, "clean_tree",
             f"The working tree of {root} has uncommitted changes, and a "
             f"dirty tree is never the run's to clean up.",
             "Commit or stash them before the slice runs.",
             result.stdout.rstrip("\n"))
