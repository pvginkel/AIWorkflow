#!/usr/bin/env python3
"""What the driver takes out of a repo, put aside first.

A round that is taken back, and a step that starts over, take their repos back
to where they began: a branch is deleted, a tree is cleaned, a base is reset.
People work in those checkouts meanwhile, while a session is at work there and
over a stop, which can stand for hours. Nothing in a tree says whose an edit is,
and only a round's verdict says which commits are its own.

So this is the one place through which the driver discards:

- **Nothing uncommitted goes without a copy**, whoever left it: a patch and
  copies of the new files, in the slice folder's `set-aside/`.
- **No commit goes that the round's verdict does not list**: it keeps a branch,
  `aside/<slice>-<step>`.

The driver deletes neither. Each is a row of state.json's `put_aside`, on disk
before anything goes. **The operator is told of each once**, since nobody reads
the log: by what reports the round, where that names the place (`said`), as the
event of a wrap-up that was left out, a card, the entry on a red or a question
do; and else by one event of the close-out report over all that nobody named
(`report`). What stood there as a round was cut short is most likely that
round's own, half done, so an event over nothing else asks nobody anything. See
${CLAUDE_PLUGIN_ROOT}/docs/runner-state.md § Resume and crash recovery.

A step calls `leave` for the branch it cuts anew, `back` for the one it takes
back, `tree` for a checkout it only needs clean, `head` before it leaves one, and
`keep` before it resets a base. Everything here takes the `RunLoop` it works for
as `loop`, and reaches the driver through its methods alone (loop_errors.py says
why). Stdlib only.
"""

import contextlib
import json
import shutil
from collections.abc import Collection, Iterable, Sequence
from pathlib import Path

from close_out_store import ReportError, _read_store
from loop_errors import Bailout

# What each step was doing when it met the work, as its event says it.
STEPS = {
    "stop": "as the run was taken up after a stop",
    "found": "as the run came to work there",
    "gate": "while a phase's gate ran, whose tests may have left it there",
    "docs": "as the doc phase started over after a stop",
    "wrap-up": "as the wrap-up was left out or started over",
    "test-fixer": "as the test-fixer's round was started over or taken back",
    "fixes": "as the fixes pass was started over or left out",
}
# The `entry` of a row that the project's tests left, as an earlier one that the
# operator was told of (over_a_stop.py, `in_a_gate`).
TESTS = "tests"
# An event of the driver's describes no problem and goes to the record, which
# is opened when something is in doubt, and so does this one over what a round
# that was cut short had left. Over anything else it comes to the operator: a
# person's work is missing from what goes out, and only they can say so.
LABELS = {"trigger": "ordinary-condition", "impact": "severe",
          "signal": "loud", "fix": "design", "area": "plain", "repo": "none"}
# How many of the commits put aside in one repo its event names.
NAMED = 10


# -- what a round of the run's left ---------------------------------------------

def own(loop, root: Path, branch: str, since: str,
        before: Collection[str] = ()) -> dict | None:
    """What stands in `root` as a round of the run's own ends, for `leave` to
    tell from what comes after: the `commits` on `branch` since the sha
    `since`, with those `before`, an earlier part of the round's; and the
    `tree` with what is uncommitted there, None for a clean one. None where git
    cannot say, and then nothing there is known for the run's."""
    try:
        return {"commits": [*before, *over(loop, root, since, branch)],
                "tree": loop._tree_now(root) if loop._worktree_dirty(root)
                else None}
    except Exception as e:
        loop.log(f"[aside] what the round left in {Path(root).name} was not "
                 f"read ({_why(e)})")
        return None


def over(loop, root: Path, since: str, tip: str,
         but: Sequence[str] = ()) -> list[str]:
    """The commits `tip` has and neither `since` nor any ref of `but` does,
    oldest first."""
    return loop.git("rev-list", "--reverse", f"{since}..{tip}",
                    *(f"^{ref}" for ref in but), root=root).split()


# -- putting it aside -----------------------------------------------------------

def leave(loop, step: str, root: Path, branch: str, base: str,
          mine: dict | None, its: Collection[str] = (), cut: bool = False,
          take: bool = True) -> None:
    """`root` off `branch`, which `step` cuts anew, and onto `base`, and the
    branch deleted. Of what stood there as the round ended (`mine`, by `own`)
    the commits go that are `its`: those its verdict lists, or that the driver
    itself made. A round that was `cut` short has no verdict to list any.

    With no commit there as the round ended, one made there since is one the
    slice goes out with: the base takes it, a fast-forward, where it can and
    where `take` lets it. The fixes pass does not: it pushes its own commits
    alone."""
    if loop._current_branch(root) == branch:
        tree(loop, step, root, mine if cut else None)
        loop.git("checkout", base, root=root)
    if not loop.git("branch", "--list", branch, root=root):
        return
    stood = set(mine["commits"]) if mine else set()
    theirs = [sha for sha in over(loop, root, base, branch)
              if sha not in stood or sha not in its]
    if theirs and mine and not stood and take \
            and _taken(loop, root, branch, base):
        loop.log(f"[aside] {len(theirs)} commit(s) made on {branch} in "
                 f"{root.name}, none by the run: taken into {base}, and they "
                 "go out with the slice")
    elif theirs:
        keep(loop, step, root, theirs, branch,
             cut=cut and stood.issuperset(theirs))
    loop.git("branch", "-D", branch, root=root)


def back(loop, step: str, root: Path, to: str,
         its: Collection[str] = ()) -> list[dict]:
    """The branch that is checked out in `root` back at the commit `to`, where
    a round found it, and the tree clean: what the round left there is taken
    back. The commits that are not `its`, by its verdict, may be anybody's.
    Returns the rows of what was put aside, for its report (`said`)."""
    rows = [tree(loop, step, root)]
    if theirs := [sha for sha in over(loop, root, to, "HEAD")
                  if sha not in its]:
        rows.append(keep(loop, step, root, theirs, "HEAD"))
    if loop.git("rev-parse", "HEAD", root=root) != to:
        loop.git("reset", "--hard", to, root=root)
    return [row for row in rows if row]


def _taken(loop, root: Path, branch: str, base: str) -> bool:
    if loop._current_branch(root) != base or not loop.git_ok(
            "merge-base", "--is-ancestor", base, branch, root=root):
        return False
    loop.git("merge", "--ff-only", branch, root=root)
    return True


def tree(loop, step: str, root: Path, mine: dict | None = None) -> dict | None:
    """The checkout at `root` clean, what was uncommitted there copied first
    (`save`): tracked edits are reset to HEAD, and files that git does not
    ignore and does not track removed, never an ignored one. `mine` is what a
    round that was cut short is known to have left there. Returns the row, None
    where there was nothing."""
    if not loop._worktree_dirty(root):
        return None
    cut = bool(mine and mine.get("tree")
               and mine["tree"] == loop._tree_now(root))
    kept = save(loop, root, loop.slice_dir / "set-aside",
                f"{step}-{root.name}", taken=_stems(loop))
    row = _row(loop, step, root, **kept, **({"cut": True} if cut else {}))
    loop.log(f"[aside] uncommitted work in {root.name} set aside: "
             f"{kept['patch']}"
             + (f", {kept['files']} new file(s) in {kept['untracked']}"
                if kept["untracked"] else ""))
    loop._reset_tracked(root)
    if loop._worktree_dirty(root):
        pathspec = loop._bookkeeping_pathspec(root)
        loop.git("clean", "-fd", *(["--", *pathspec] if pathspec else []),
                 root=root)
    return row


def head(loop, step: str, root: Path) -> dict | None:
    """A branch for what was committed on a detached head and is on none, before
    the next checkout leaves it to the reflog: its row, None where there is
    nothing of the kind."""
    loose = loop.git("rev-list", "--reverse", "HEAD", "--not", "--branches",
                     "--remotes", root=root, check=False).split() \
        if loop._current_branch(root) == "HEAD" else ()
    return keep(loop, step, root, loose, "HEAD") if loose else None


def beside(loop, step: str, root: Path, left: str, now: str) -> None:
    """What came into the checkout at `root` beside the uncommitted work that
    is to stay there: the tree is `now`, and goes back to `left`, both as
    `content_tree` names them. The difference goes aside, as a patch on
    `left`."""
    out = loop.slice_dir / "set-aside"
    patch, _ = _place(out, f"{step}-{root.name}", _stems(loop))
    loop.git("diff", *_WHOLE, f"--output={patch}", left, now, root=root)
    _row(loop, step, root, patch=str(patch), untracked=None, files=0,
         **_staged(loop, root, patch))
    loop.log(f"[aside] what came into {root.name} beside the uncommitted work "
             f"that a session had left there is set aside: {patch}")
    loop._put_tree(root, now, left)
    # nobody can say who staged what: all of it is in the tree, and nothing that
    # was put aside goes along with the session's next commit
    loop.git("reset", "-q", root=root)


def keep(loop, step: str, root: Path, shas: Sequence[str], tip: str,
         cut: bool = False) -> dict:
    """The commits `shas` of `root`, which are about to lose the branch they
    are on, put aside: the row. `cut` says that all of them stood there as a
    round was cut short."""
    name = name_tip(loop, step, root, shas, tip)
    # on record already where a kill fell before the reset behind it
    return next((row for row in _rows(loop) if (
        row["repo"], row.get("branch")) == (str(root), name)), None) or _row(
        loop, step, root, branch=name, commits=[
            {"sha": sha, "subject": loop.git("log", "-1", "--format=%s", sha,
                                             root=root, check=False)}
            for sha in shas], **({"cut": True} if cut else {}))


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
    branches the driver checks out, cuts anew and deletes. One that a row names
    is not free, though somebody deleted it: the report has told of that one."""
    first = name = f"aside/{loop.slice_num}-{step}"
    n, taken = 1, {row.get("branch") for row in _rows(loop)
                   if row["repo"] == str(root)}
    while name in taken or loop.git("branch", "--list", name, root=root):
        n += 1
        name = f"{first}-{n}"
    return name


# A diff that `git apply` takes whatever the repo's own configuration makes of
# one.
_WHOLE = ("--binary", "--no-ext-diff", "--no-textconv", "--no-color")


def _stems(loop) -> set[str]:
    """The names that the patches on record have."""
    return {Path(row["patch"]).stem for row in _rows(loop) if row.get("patch")}


def _place(out: Path, first: str, taken: Collection[str] = ()
           ) -> tuple[Path, Path]:
    """The patch file and the folder of copies that are free in `out`, by the
    name `first`, or `first-2` where that is there or `taken`. The folder ignores
    itself, as `doc_phase/` does: a patch is git's raw answer, Secret data and
    all."""
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n")
    stem, n = first, 1
    while (stem in taken or (out / f"{stem}.patch").exists()
           or (out / f"{stem}-untracked").exists()):
        n += 1
        stem = f"{first}-{n}"
    return out / f"{stem}.patch", out / f"{stem}-untracked"


def _staged(loop, root: Path, patch: Path, spec: Sequence[str] = ()
            ) -> dict[str, str]:
    """A version that was staged and then edited over, which is in no file any
    more, kept beside `patch` as a patch of its own: `staged`, or nothing where
    there is none."""
    over, cached = (set(filter(None, loop.git(
        "diff", *how, "--name-only", *spec, root=root).split("\n")))
        for how in ((), ("--cached",)))
    if not over & cached:
        return {}
    at = patch.with_name(f"{patch.stem}-staged.patch")
    loop.git("diff", *_WHOLE, "--cached", f"--output={at}", "HEAD", *spec,
             root=root)
    return {"staged": str(at)}


def save(loop, root: Path, out: Path, first: str,
         phase: str | None = None, taken: Collection[str] = ()) -> dict:
    """What `root` holds uncommitted, copied under `out` by the name `first`
    (`_place`): its `git diff HEAD` as a `patch`, and its untracked `files`, how
    many, as copies in `untracked`, None with none. Nothing in the tree
    changes. A save that fails stops the run, before anything is reset. `phase`
    is the one whose dead round left it (`RunLoop._set_aside`)."""
    pathspec = loop._bookkeeping_pathspec(root)
    spec = ["--", *pathspec] if pathspec else []
    try:
        patch, copies = _place(out, first, taken)
        loop.git("diff", *_WHOLE, f"--output={patch}", "HEAD", *spec, root=root)
        staged = _staged(loop, root, patch, spec)
        files = [f for f in loop.git_raw(
            "ls-files", "--others", "--exclude-standard", "-z", *spec,
            root=root).split("\0") if f]
        untracked = copies if files else None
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
            details="the driver could not set "
                    + ("the dead round's " if phase else "the ")
                    + f"uncommitted work in {root} aside under {out} "
                      f"({_why(e)}) — nothing was reset, and the work is "
                      "still in the tree") from None
    return {"patch": str(patch),
            "untracked": str(untracked) if untracked else None,
            "files": len(files), **staged,
            **({"empty": True} if patch.exists() and not patch.stat().st_size
               else {})}


# -- the record, and how the operator hears of it --------------------------------

def _rows(loop) -> list[dict]:
    return loop.state.get("put_aside") or []


def _row(loop, step: str, root: Path, **what) -> dict:
    row = {"step": step, "repo": str(root), **what, "entry": None}
    loop.state.setdefault("put_aside", []).append(row)
    loop._save_state()
    return row


def said(rows: Iterable[dict]) -> str:
    """The sentence by which a round's own report names what of it was put
    aside, empty where nothing was."""
    told = "; ".join(f"from {Path(row['repo']).name}, {place(row)}"
                     for row in rows)
    return told and f"Set aside, the session's own or somebody's: {told}."


def untold(loop, step: str | None = None) -> list[dict]:
    """The rows, of `step` where that is given, that nothing has told the
    operator of yet."""
    return [row for row in _rows(loop) if not row.get("entry")
            and step in (None, row["step"])]


def lines(loop, step: str) -> list[str]:
    """Those rows as an event lists them, for the one that is about to."""
    return list(map(_told, untold(loop, step)))


def unseen(loop, root: Path, ps: dict) -> None:
    """What a resume set aside for the next writer of the phase `ps` in `root`
    (`RunLoop._set_aside`), where it merged with none: in the event too, since
    nobody was told of it."""
    if not (kept := ps.pop("set_aside", None)):
        return
    loop.state.setdefault("put_aside", []).extend(
        {"step": "stop", "repo": str(root), "entry": None,
         **{key: rec[key] for key in ("patch", "untracked", "files", "staged",
                                      "empty") if key in rec}}
        for rec in kept)
    loop._save_state()
    report(loop)


def report(loop) -> None:
    """The operator told of whatever was put aside: where an entry of the
    report or a stop they were shown names its place, that is what tells
    (`entry`), and one event tells of all the rest. A kill between a row and
    that leaves it to the next call."""
    rows = untold(loop)
    if not rows:
        return
    texts = _shown(loop)
    for row in rows:
        row["entry"] = next((name for name, text in texts if all(
            part in text for part in _named(row))), None)
    if rows := [row for row in rows if not row["entry"]]:
        where = " and ".join(dict.fromkeys(
            Path(row["repo"]).name for row in rows))
        told = "\n".join(map(_told, rows))
        eid = loop._report(
            "Notable events",
            f"What a round had left in {where} as it was cut short is kept",
            "The round starts afresh, or is left out, so what stood there as "
            "its session ended is in no commit of the slice's. It is most "
            "likely the session's own work, half done, and a person's where "
            f"somebody worked there beside it. The run deletes none of it.\n\n{told}",
            consequence="none for the slice, whose steps are made again.",
            provenance="witnessed — the driver, before it reset each repo",
        ) if all(row.get("cut") for row in rows) else loop._report(
            "Notable events",
            f"Work in {where} that the run cannot tell for its own was put "
            "aside",
            "The run came to work there, or took a repo back to where a round "
            "or a step began, and found work that nothing says is its own: made "
            "by hand, beside a session or while the run stood stopped, or left "
            "by a session or by the project's tests. The slice goes out without "
            f"it, and the run deletes none of it.\n\n{told}",
            consequence="what was made there by hand is not in what this slice "
                        "delivers.",
            provenance="witnessed — the driver, before it reset each repo",
            proposal="Leave it where it is. If any of it is yours, say what is "
                     "to become of it.",
            labels=dict(LABELS))
        for row in rows:
            row["entry"] = eid
    loop._save_state()


def _shown(loop) -> list[tuple[str, str]]:
    """What the operator reads: (its name, its text) of each entry of the
    report, the newest first, and of each stop's question or bail."""
    out = []
    with contextlib.suppress(ReportError):      # `_report` says that it is broken
        out += [(entry["id"], json.dumps(entry, ensure_ascii=False))
                for entry in reversed(_read_store(loop.slice_dir)["entries"])]
    for stop in [*(loop.state.get("bailouts") or ()),
                 *((loop.state.get("fixes") or {}).get("stops") or ())]:
        if not isinstance(stop, dict):
            continue
        text = str(stop.get("details") or "")
        with contextlib.suppress(OSError):
            text += Path(stop["document"]).read_text() \
                if stop.get("document") else ""
        out.append((f"the stop of {stop.get('ts')}", text))
    return out


def _named(row: dict) -> list[str]:
    """What a text that tells of the row has in it (`place`). A branch alone is
    not enough: a text can name it for another commit that is on it."""
    if "branch" in row:
        return [f"`{row['branch']}`", *(f"`{c['sha'][:12]}`"
                                        for c in row["commits"][:NAMED])]
    return ["/".join(Path(at).parts[-2:]) + "`" for at in (
        None if row.get("empty") else row["patch"], row["untracked"],
        row.get("staged")) if at]


def _told(row: dict) -> str:
    """One row as an event lists it: the repo, when, what and where."""
    return (f"- `{row['repo']}`, {STEPS.get(row['step'], row['step'])}: "
            + place(row))


def place(row: dict) -> str:
    """What was put aside, and where it is."""
    if "branch" in row:
        commits = row["commits"]
        named = [f"`{c['sha'][:12]}` {c['subject']}".rstrip()
                 for c in commits[:NAMED]]
        if len(commits) > NAMED:
            named.append(f"{len(commits) - NAMED} more")
        return f"on the branch `{row['branch']}`, " + "; ".join(named)
    # by its place in the slice's folder, which moves when the slice closes: what
    # was set aside for a phase's writer is in the phase's own (`unseen`)
    held = Path(row["patch"])
    parts = held.parent.parts[-3:]
    folder = ("the slice folder's `"
              + "/".join(parts if parts[0] == "phases" else parts[-1:]) + "/")
    return "; ".join(
        [*([] if row.get("empty") else      # `git apply` refuses a patch of none
           [f"uncommitted edits, in {folder}{held.name}`, which `git apply` "
            "takes"]),
         *([f"{row['files']} new file(s), in {folder}"
            f"{Path(row['untracked']).name}`"] if row["untracked"] else []),
         *([f"what was staged and then edited over, in {folder}"
            f"{Path(row['staged']).name}`"] if row.get("staged") else [])])


def _why(e: Exception) -> str:
    return e.details if isinstance(e, Bailout) else str(e)
