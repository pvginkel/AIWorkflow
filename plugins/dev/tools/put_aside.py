#!/usr/bin/env python3
"""What the run finds in a repo and cannot tell for its own, put aside.

A step that starts over after a stop takes its repos back to where it began:
the branch its round worked on is deleted, a tree is cleaned, a base is reset.
A run stands stopped for hours at a time, with each repo on the branch it had,
and people work there meanwhile. A resume threw away a hotfix committed on the
doc branch and the edit beside it, and nobody was told.

So nothing goes but what a round of the run's own is known to have left there
(`own`, taken as the round ends, at a stop too). Commits keep a branch of their
own, `aside/<slice>-<step>`, and uncommitted work goes as a patch and copies
into the slice folder's `set-aside/`; the driver deletes neither. Each is a row
of state.json's `put_aside`, on disk before anything goes, and what one step
put aside is one event of the close-out report, which comes to the operator:
nobody reads the log (${CLAUDE_PLUGIN_ROOT}/docs/runner-state.md § Resume).

A step calls `leave` for the branch it cuts anew, `tree` for a checkout it only
needs clean and `keep` before it resets a base, then `report`. Everything here
takes the `RunLoop` it works for as `loop`, and reaches the driver through its
methods alone (loop_errors.py says why). Stdlib only.
"""

import shutil
from collections.abc import Collection, Iterable, Sequence
from pathlib import Path

from close_out import ReportError, _read_store
from loop_errors import Bailout

# What each step was doing when it met the work, as its event says it.
STEPS = {
    "docs": "as the doc phase started over after a stop",
    "wrap-up": "as the wrap-up was undone or started over",
    "test-fixer": "as the test-fixer's round was started over or taken back",
    "fixes": "as the fixes pass was started over or left out",
}
# An event of the driver's describes no problem and goes to the record, which
# is opened when something is in doubt. This one comes to the operator: a
# person's work is missing from what goes out, and only they can say so.
LABELS = {"trigger": "ordinary-condition", "impact": "severe",
          "signal": "loud", "fix": "design", "area": "plain", "repo": "none"}
# How many of the commits put aside in one repo its event names.
NAMED = 10


# -- what a round of the run's left ---------------------------------------------

def own(loop, root: Path, branch: str, since: str,
        before: Collection[str] = ()) -> dict | None:
    """What stands in `root` as a round of the run's own ends, for `leave` to
    tell from what comes after: the `commits` it made on `branch` since the
    sha `since`, with those `before`, an earlier part of the round's; and the
    `tree` it left uncommitted there, None for a clean one. None where git
    cannot say, and then nothing there is known for the run's."""
    try:
        return {"commits": [*before, *over(loop, root, since, branch)],
                "tree": loop._tree_now(root) if loop._worktree_dirty(root)
                else None}
    except Exception as e:
        loop.log(f"[aside] what the round left in {Path(root).name} was not "
                 f"read ({_why(e)})")
        return None


def clean(loop, roots: Iterable[Path | str]) -> list[str]:
    """Those of `roots` that hold no uncommitted work as a round ends: what is
    there when its session is taken up again is somebody else's."""
    try:
        return [str(root) for root in roots
                if not loop._worktree_dirty(Path(root))]
    except Exception as e:
        loop.log(f"[aside] the repos were not looked at ({_why(e)})")
        return []


def over(loop, root: Path, since: str, tip: str,
         but: Sequence[str] = ()) -> list[str]:
    """The commits `tip` has and neither `since` nor any ref of `but` does,
    oldest first."""
    return loop.git("rev-list", "--reverse", f"{since}..{tip}",
                    *(f"^{ref}" for ref in but), root=root).split()


# -- putting it aside -----------------------------------------------------------

def leave(loop, step: str, root: Path, branch: str, base: str,
          mine: dict | None, take: bool = True) -> None:
    """`root` off `branch`, which `step` cuts anew, and onto `base`, and the
    branch deleted. What the round left there goes, `mine` (`own`); what stands
    there beside it is put aside. With no commit of the round's on the branch,
    one made there by hand is one the slice goes out with: the base takes it,
    a fast-forward, where it can and where `take` lets it. The fixes pass does
    not: it pushes its own commits alone."""
    if loop._current_branch(root) == branch:
        tree(loop, step, root, mine)
        loop.git("checkout", base, root=root)
    if not loop.git("branch", "--list", branch, root=root):
        return
    known = set(mine["commits"]) if mine else set()
    theirs = [sha for sha in over(loop, root, base, branch)
              if sha not in known]
    if theirs and mine and not known and take \
            and _taken(loop, root, branch, base):
        loop.log(f"[aside] {len(theirs)} commit(s) made on {branch} in "
                 f"{root.name}, none by the run: taken into {base}, and they "
                 "go out with the slice")
    elif theirs:
        keep(loop, step, root, theirs, branch)
    loop.git("branch", "-D", branch, root=root)


def _taken(loop, root: Path, branch: str, base: str) -> bool:
    if loop._current_branch(root) != base or not loop.git_ok(
            "merge-base", "--is-ancestor", base, branch, root=root):
        return False
    loop.git("merge", "--ff-only", branch, root=root)
    return True


def tree(loop, step: str, root: Path, mine: dict | None = None) -> None:
    """The checkout at `root` clean. What the run's round is known to have
    left uncommitted there is discarded (`mine`), anything else put aside
    first (`save`)."""
    if not loop._worktree_dirty(root):
        return
    if mine and mine["tree"] and mine["tree"] == loop._tree_now(root):
        loop.log(f"[aside] what the interrupted round left uncommitted in "
                 f"{root.name} is discarded: it starts afresh")
    else:
        kept = save(loop, root, loop.slice_dir / "set-aside",
                    f"{step}-{root.name}")
        _row(loop, step, root, **kept)
        loop.log(f"[aside] uncommitted work in {root.name} set aside: "
                 f"{kept['patch']}"
                 + (f", {kept['files']} new file(s) in {kept['untracked']}"
                    if kept["untracked"] else ""))
    loop._discard_uncommitted(root)


def keep(loop, step: str, root: Path, shas: Sequence[str], tip: str) -> None:
    """The commits `shas` of `root`, which are about to lose the branch they
    are on, put aside."""
    name = name_tip(loop, step, root, shas, tip)
    if any((row["repo"], row.get("branch")) == (str(root), name)
           for row in loop.state.get("put_aside") or ()):
        return      # and told: a kill fell before the reset behind it
    _row(loop, step, root, branch=name, commits=[
        {"sha": sha, "subject": loop.git("log", "-1", "--format=%s", sha,
                                         root=root, check=False)}
        for sha in shas])


def name_tip(loop, step: str, root: Path, shas: Sequence[str],
             tip: str) -> str:
    """A branch at `tip`, which carries `shas`: its name, which the caller
    puts in an event of its own. One a kill left there already is it."""
    held = loop.git("branch", "--list", f"aside/{loop.slice_num}-{step}*",
                    "--points-at", tip, "--format=%(refname:short)",
                    root=root).split()
    if held:
        return held[0]
    name = branch_name(loop, step, root)
    loop.git("branch", name, tip, root=root)
    loop.log(f"[aside] {len(shas)} commit(s) in {root.name} the run cannot "
             f"tell for its own are kept on {name}")
    return name


def branch_name(loop, step: str, root: Path) -> str:
    """The first free `aside/<slice>-<step>`, `…-2`: outside `phase/`, whose
    branches the driver checks out, cuts anew and deletes."""
    first = name = f"aside/{loop.slice_num}-{step}"
    n = 1
    while loop.git("branch", "--list", name, root=root):
        n += 1
        name = f"{first}-{n}"
    return name


def save(loop, root: Path, out: Path, first: str,
         phase: str | None = None) -> dict:
    """What `root` holds uncommitted, copied under `out` as `first`, or
    `first-2` where that is taken: its `git diff HEAD` as a `patch` `git apply`
    takes (an external diff driver, textconv and colour held off), and its
    untracked `files`, how many, as copies in `untracked`, None with none.
    Nothing in the tree changes. The folder ignores itself, as `doc_phase/`
    does: the patch is git's raw answer, Secret data and all. A save that fails
    stops the run, before anything is reset. `phase` is the one whose dead
    round left it (`RunLoop._set_aside`)."""
    pathspec = loop._bookkeeping_pathspec(root)
    spec = ["--", *pathspec] if pathspec else []
    try:
        out.mkdir(parents=True, exist_ok=True)
        (out / ".gitignore").write_text("*\n")
        stem, n = first, 1
        while ((out / f"{stem}.patch").exists()
               or (out / f"{stem}-untracked").exists()):
            n += 1
            stem = f"{first}-{n}"
        patch = out / f"{stem}.patch"
        loop.git("diff", "--binary", "--no-ext-diff", "--no-textconv",
                 "--no-color", f"--output={patch}", "HEAD", *spec, root=root)
        files = [f for f in loop.git_raw(
            "ls-files", "--others", "--exclude-standard", "-z", *spec,
            root=root).split("\0") if f]
        untracked = out / f"{stem}-untracked" if files else None
        for rel in files:
            src, dst = Path(root) / rel, untracked / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir() and not src.is_symlink():
                shutil.copytree(src, dst, symlinks=True)   # a nested repo
            else:
                shutil.copy2(src, dst, follow_symlinks=False)
    except (Bailout, OSError) as e:
        raise Bailout(
            "protocol_failure", phase=phase,
            details="the resume could not set "
                    + ("the dead round's " if phase else "the ")
                    + f"uncommitted work in {root} aside under {out} "
                      f"({_why(e)}) — nothing was reset, and the work is "
                      "still in the tree") from None
    return {"patch": str(patch),
            "untracked": str(untracked) if untracked else None,
            "files": len(files)}


# -- the record, and its event --------------------------------------------------

def _row(loop, step: str, root: Path, **what) -> None:
    loop.state.setdefault("put_aside", []).append(
        {"step": step, "repo": str(root), **what, "entry": None})
    loop._save_state()


def report(loop) -> None:
    """One event over what was put aside and has none yet. A kill between the
    two leaves it to the resume, which asks here too, and which finds the event
    where the kill fell behind it."""
    rows = [row for row in loop.state.get("put_aside") or ()
            if not row.get("entry")]
    if not rows:
        return
    names = list(dict.fromkeys(Path(row["repo"]).name for row in rows))
    told = list(map(_told, rows))
    eid = _entered(loop, told) or loop._report(
        "Notable events",
        f"Work in {' and '.join(names)} that the run cannot tell for its own was "
        "put aside",
        "The run went back to where a step began, and found work there that it "
        "cannot tell for its own: made by hand while it stood stopped, or left "
        "by a session that was killed. The slice goes out without it, and the "
        "run deletes none of it.\n\n" + "\n".join(told),
        consequence="what was made there by hand is not in what this slice "
                    "delivers.",
        provenance="witnessed — the driver, before it reset each repo",
        proposal="Leave it where it is. If any of it is yours, say what is to "
                 "become of it.",
        labels=dict(LABELS))
    if eid is not None:
        for row in rows:
            row["entry"] = eid
        loop._save_state()


def _entered(loop, told: list[str]) -> str | None:
    """The entry that has these lines already."""
    try:
        return next((entry["id"] for entry in
                     _read_store(loop.slice_dir)["entries"]
                     if set(told) <= set(entry.get("body") or ())), None)
    except ReportError:
        return None             # `_report` says that it cannot be written


def _told(row: dict) -> str:
    """One row as the event lists it: the repo, when, what and where."""
    lead = f"- `{row['repo']}`, {STEPS.get(row['step'], row['step'])}: "
    if "branch" in row:
        commits = row["commits"]
        said = [f"`{c['sha'][:12]}` {c['subject']}".rstrip()
                for c in commits[:NAMED]]
        if len(commits) > NAMED:
            said.append(f"{len(commits) - NAMED} more")
        return f"{lead}on the branch `{row['branch']}`, " + "; ".join(said)
    # by its place in the slice's folder, which moves when the slice closes
    held = Path(row["patch"])
    where = f"{held.parent.name}/{held.name}"
    return (f"{lead}uncommitted edits, in the slice folder's `{where}`, which "
            "`git apply` takes"
            + (f", and {row['files']} new file(s), beside it in "
               f"`{Path(row['untracked']).name}`" if row["untracked"] else ""))


def _why(e: Exception) -> str:
    return e.details if isinstance(e, Bailout) else str(e)
