#!/usr/bin/env python3
"""The sync: every repo of the environment pulled onto its own origin before a slice is planned or
run. It destroys nothing, and a repo with uncommitted work is refused, never pulled over
(docs/preflight.md, "Notes on the sync").

Planning blocks only on the repos it may touch: the target repo, the spec repo, and every repo a
Target of the `--slice` plan names. Any other repo's refusal is a `warning:` line and the sync goes
on; a repo that vanished mid-sync, or whose GitHub origin is gone, is skipped. Run refuses them
all.
"""

from pathlib import Path

import github_target
import preflight_git
import project_config
from preflight_answer import Refusal, fail, note
from preflight_git import (
    _ahead_behind,
    _fetch,
    _git,
    _index_lock,
    _lost_race,
    _uncommitted,
    current_branch,
)
from preflight_repos import refuse_phase_branch


def sync_roots(root: Path,
               cfg: project_config.ProjectConfig | None) -> list[Path]:
    """Every checkout the sync covers: the target repo, then the environment's
    other repos, then the spec repo, then the workflow's scratch clones.

    In a KubeCoder pod the environment's repos are all checked out beside the
    target (`/work/<Repo>`), which is the layout `.aiworkflowrc` already encodes
    (`spec_repo = "../Specs"`) — so the siblings *are* the environment. A `.git`
    that is a file, not a directory, is a worktree and still a checkout. The
    scratch clones are the ones a `github:` Target had the workflow clone or
    adopt (`github_target.scratch_clones`); they get the siblings' treatment.
    Deduped by resolved path, so a spec repo that is also a sibling is synced
    once.
    """
    roots = [root]
    seen = {root.resolve()}
    for d in sorted(root.parent.iterdir()):
        if not d.is_dir() or not (d / ".git").exists():
            continue
        if d.resolve() in seen:
            continue
        seen.add(d.resolve())
        roots.append(d)
    if cfg is not None and cfg.spec_repo is not None:
        if cfg.spec_repo.resolve() not in seen:
            seen.add(cfg.spec_repo.resolve())
            roots.append(cfg.spec_repo)
    for d in github_target.scratch_clones():
        if d.resolve() not in seen:
            seen.add(d.resolve())
            roots.append(d)
    return roots


# A dirty tree may be another process's pull caught mid-checkout — a sibling
# is half-applied for a moment, and "commit or stash" would capture that. So a
# repo found behind and dirty is looked at once more after this wait (seconds).
DIRTY_RECHECK_WAIT = 2

# What GitHub answers a fetch from a repo that was deleted or moved:
# `remote: Repository not found.`, then `fatal: repository '<url>' not found`.
ORIGIN_GONE_MARKER = "repository not found"


def _origin_gone(repo: Path) -> str:
    """The note for a repo whose GitHub origin no longer exists."""
    name, path = repo.name, str(repo)
    line = (f"`{name}` ({path}) was not synced — its origin reports "
            f"\"Repository not found\", so the repo was deleted or moved on "
            f"GitHub; planning goes on without it.")
    if _git(["-C", path, "config", "--get",
             github_target.MARK_KEY]).stdout.strip():
        line += (f" It is a workflow scratch clone: `git -C {path} config "
                 f"--unset {github_target.MARK_KEY}` unmarks it.")
    return line


def _passed_over(repo: Path, refusal: Refusal) -> str:
    """The note for a refusal in a repo planning does not block on."""
    return (f"{refusal.summary} Not synced, as the slice's plan "
            f"targets no part of `{repo.name}`: planning goes on, and "
            f"`/dev:run-slice`'s preflight refuses it until it is resolved.")


def _sync_repo(repo: Path, cfg: project_config.ProjectConfig | None,
               planning: bool) -> str | None:
    """One repo's sync (check_synced). Raises a Refusal where the repo is not
    synced; returns the note a repo skipped under plan gets, if any."""
    name, path = repo.name, str(repo)
    branch_name = current_branch(repo)
    if branch_name is None:
        return None  # detached HEAD — nothing to pull onto
    refuse_phase_branch(repo, branch_name, cfg)
    tracking = _git(["-C", path, "rev-parse", "--abbrev-ref",
                     "--symbolic-full-name", "@{u}"])
    if tracking.returncode != 0:
        raise Refusal(
            1,
            f"`{name}` ({path}) is on `{branch_name}`, a branch with no "
            f"upstream — preflight syncs every repo of the environment "
            f"with its origin before a slice starts, and a repo it skipped "
            f"would report green having synced nothing.",
            f"Set the tracking ref (`git -C {path} branch "
            f"--set-upstream-to=origin/{branch_name}`) or push the branch "
            f"with `-u`.")
    upstream = tracking.stdout.strip()
    remote = upstream.split("/", 1)[0]

    fetched, attempts = _fetch(path, remote)
    if fetched.returncode != 0:
        if planning and not (repo / ".git").exists():
            return None  # the checkout (or the whole dir) vanished mid-sync
        if planning and ORIGIN_GONE_MARKER in (
                (fetched.stderr or "") + (fetched.stdout or "")).lower():
            return _origin_gone(repo)
        if _lost_race(fetched):
            why = (f" Another session in this pod was updating the same "
                   f"clone's refs at the same moment — git's ref-update "
                   f"race, not a network or credentials problem; preflight "
                   f"tried {attempts} times.")
            fix = "Run preflight again: a rerun normally clears the race."
        else:
            why = ""
            fix = ("Make the remote reachable from this pod (network, "
                   "credentials).")
        output = fetched.stderr or fetched.stdout
        raise Refusal(
            2,
            f"`git fetch {remote}` failed in `{name}` ({path}) "
            f"(rc={fetched.returncode}). Preflight syncs every repo of the "
            f"environment with its origin before a slice starts.{why}",
            fix, output.rstrip("\n"))

    counts = _ahead_behind(path)
    if counts is None or counts[1] == 0:
        return None  # nothing countable, up to date, or ahead only
    ahead, behind = counts

    status = _uncommitted(path)
    if status.strip():
        # Another process's pull may be mid-checkout: look once more after a
        # wait, and a held index lock at either look is that process.
        lock = _index_lock(repo)
        locked = lock is not None and lock.exists()
        preflight_git._sleep(DIRTY_RECHECK_WAIT)
        counts = _ahead_behind(path)
        if counts is None or counts[1] == 0:
            return None  # whatever was pulling brought it up to date
        ahead, behind = counts
        status = _uncommitted(path)
        locked = locked or (lock is not None and lock.exists())
        if status.strip() and locked:
            raise Refusal(
                1,
                f"`{name}` ({path}) is {behind} behind {upstream} and has "
                f"uncommitted changes while another git process works in it "
                f"— its index lock {lock} was held as preflight looked.",
                "Committing or stashing now would capture that process's "
                "half-applied work, so don't: wait for it to finish.",
                status.rstrip("\n"))
        if status.strip():
            raise Refusal(
                1,
                f"`{name}` ({path}) is {behind} behind {upstream} and has "
                f"uncommitted changes — preflight will not pull over them.",
                "Commit or stash them, or pull by hand.",
                status.rstrip("\n"))

    if ahead == 0:
        merged = _git(["-C", path, "merge", "--ff-only", "--quiet", "@{u}"])
        if merged.returncode != 0:
            raise Refusal(
                1,
                f"`{name}` ({path}) is {behind} behind {upstream} but "
                f"`git merge --ff-only` refused it (rc={merged.returncode}).",
                "Bring it up to date by hand.",
                (merged.stderr or merged.stdout).rstrip("\n"))
        return None

    rebased = _git(["-C", path, "rebase", "--quiet", "@{u}"])
    if rebased.returncode != 0:
        _git(["-C", path, "rebase", "--abort"])
        tail = (rebased.stdout + rebased.stderr).strip().splitlines()[-20:]
        raise Refusal(
            1,
            f"`{name}` ({path}) has {ahead} local commits that do not "
            f"rebase onto {upstream} ({behind} behind). The rebase was "
            f"aborted, so the repo stands where it did.",
            "Resolve it by hand, by a rebase or a merge.",
            "\n".join(tail))
    return None


def check_synced(root: Path, cfg: project_config.ProjectConfig | None,
                 strict: set[Path] | None = None) -> None:
    """Bring every repo of the environment up to date with its origin.

    The *checked-out* branch is what gets synced, in the target repo and in
    every sibling: the run loop records whatever branch it finds the first time
    it sees a repo (`slice_commits.watch`), so the checked-out branch is the base
    the slice will build on — no fixed `main` is assumed. A repo with a detached
    HEAD has nothing to pull onto and is skipped; a repo on a run loop's phase
    branch is refused first (`refuse_phase_branch`), upstream or not; any other
    branch with no upstream is refused, naming the repo and the branch —
    skipped, it would report green having synced nothing.

    Behind and clean fast-forwards; behind with local commits rebases, and a
    rebase that conflicts is aborted (leaving the repo as it was) and handed to
    the operator. Ahead-only is left alone — unpushed commits are the
    operator's, and the run loop pushes after its last phase. A repo with
    uncommitted changes is refused rather than pulled over — after a second
    look DIRTY_RECHECK_WAIT later, since another process's pull is dirty for a
    moment; one whose index lock was held is told to wait, never to commit or
    stash. An untracked run.lock is not uncommitted work (RUN_LOCK).

    `strict` is the plan profile's set of repos that may block (strict_repos,
    resolved paths); None, the run profile, makes every repo strict. Under
    plan any other repo's refusal is one note and the sync goes on, and
    every repo, strict or not, is skipped when it vanished mid-sync
    (silently) or its GitHub origin is gone (with a note).
    """
    for repo in sync_roots(root, cfg):
        try:
            warning = _sync_repo(repo, cfg, planning=strict is not None)
        except Refusal as refusal:
            if strict is None or repo.resolve() in strict:
                fail(refusal.code, "synced", refusal.fact, refusal.fix,
                     refusal.output)
            warning = _passed_over(repo, refusal)
        if warning:
            note("synced", warning)
