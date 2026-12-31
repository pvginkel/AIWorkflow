#!/usr/bin/env python3
"""What the loops ask of git where `RunLoop.git` and its Bailout do not fit: a repo's
root, the tree its files make and what changed between two trees, the paths in a merge's
way, and what a scratch clone still holds.

`WORKTREE_ROOT` is where a shared repo's phase works. Stdlib only.
"""

import ast
import functools
import os
import shutil
import subprocess
import sys
import tempfile
import warnings
from collections.abc import Iterator
from pathlib import Path

import github_target


def scratch_clone_findings(clone: Path) -> list[str]:
    """What keeps a scratch clone from being removed: changes in its tree, a
    stash, a commit on a branch that no remote has, a linked worktree, or a
    git that cannot tell. None, and it holds nothing of its own."""
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(clone), *args], capture_output=True,
                              text=True, timeout=60, check=False)

    found = []
    try:
        status = git("status", "--porcelain")
        if status.returncode != 0:
            return [f"`git status` failed ({status.stderr.strip() or status.returncode})"]
        if status.stdout.strip():
            found.append("its tree has changes")
        if git("stash", "list").stdout.strip():
            found.append("it holds a stash")
        ahead = git("log", "--branches", "--not", "--remotes", "--oneline")
        if ahead.returncode != 0:
            found.append("git could not tell its branches from its remotes")
        elif ahead.stdout.strip():
            n = len(ahead.stdout.strip().splitlines())
            found.append(f"{n} commit(s) on its branches are on no remote")
        trees = git("worktree", "list", "--porcelain").stdout
        if trees.count("worktree ") > 1:
            found.append("it has linked worktrees")
    except (OSError, subprocess.TimeoutExpired) as e:
        found.append(f"git could not read it ({e})")
    return found


def spec_root_for(slice_dir: Path) -> Path | None:
    """The spec repo root: the parent of the `slices/` tree the slice sits in
    (`slices/NNN_slug`, `slices/backlog/NNN_slug`, … all resolve the same)."""
    for parent in slice_dir.parents:
        if parent.name == "slices":
            return parent.parent
    return None


def _git_toplevel() -> Path:
    """The target repo's root, from `git rev-parse --show-toplevel` in the
    process cwd — not from __file__, which locates the plugin the driver
    ships in, never the repo being run."""
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print("Error: not inside a git repository (run the slice from the "
              "target repo).", file=sys.stderr)
        sys.exit(2)
    return Path(result.stdout.strip())


def glob_pathspecs(globs) -> list[str]:
    """`.aiworkflowrc`'s glob paths — `migrations.paths` (AIWF-140), a
    `[[component_paths]]` entry's `paths` (AIWF-243) — as the pathspecs git
    matches them by: globs from the top of the tree, where `*` stays within
    a directory and `**/` crosses any number of them. Preflight lists what
    each matches; the phase gate asks which of them a phase's diff adds or
    touches."""
    return [f":(top,glob){g}" for g in globs]


def _git_in(root: Path, *args: str, env: dict | None = None) -> str:
    """`git <args>` in `root`, its stdout stripped; ValueError carrying git's
    own message when it fails. For callers outside the driver — and one
    inside it that needs an environment of its own — where `RunLoop.git`
    and its Bailout do not fit."""
    try:
        result = subprocess.run(["git", *args], cwd=str(root), env=env,
                                capture_output=True, text=True)
    except OSError as e:   # no such directory, no git
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{e}") from None
    if result.returncode != 0:
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def content_tree(root: Path) -> str:
    """git's tree id of what the working tree at `root` holds now: tracked
    files as they are on disk, and untracked files git does not ignore —
    the tree `git add -A` and a commit would make. So it equals
    `HEAD^{tree}` on a clean tree, committing what is there leaves it as it
    was, and ignored files and timestamps are no part of it: it changes
    exactly when the content a gate would run on does.

    Hashed through a copy of the index, never the index itself — the
    driver hashes a tree an agent may be working in, and staging behind
    its back would change what it commits. A linked worktree's index is its own,
    which `--git-path` names. No index yet is an empty one. ValueError,
    with git's message, when git cannot say."""
    root = Path(root)
    index = Path(_git_in(root, "rev-parse", "--git-path", "index"))
    if not index.is_absolute():
        index = root / index
    try:
        with tempfile.TemporaryDirectory(prefix="content-tree-") as tmp:
            scratch = Path(tmp) / "index"
            if index.is_file():
                shutil.copyfile(index, scratch)
            env = {**os.environ, "GIT_INDEX_FILE": str(scratch)}
            _git_in(root, "add", "-A", env=env)
            return _git_in(root, "write-tree", env=env)
    except OSError as e:
        raise ValueError(f"the index of {root} could not be copied: "
                         f"{e}") from None


def put_tree(root: Path, now: str, left: str) -> None:
    """The working tree at `root`, which holds the tree `now` (`content_tree`),
    made to hold the tree `left`, through an index of its own. ValueError, with
    git's message, when git cannot."""
    try:
        with tempfile.TemporaryDirectory(prefix="content-tree-") as tmp:
            env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
            _git_in(root, "read-tree", now, env=env)
            _git_in(root, "update-index", "-q", "--refresh", env=env)
            _git_in(root, "read-tree", "-m", "-u", now, left, env=env)
    except OSError as e:
        raise ValueError(f"the tree of {root} could not be put back: "
                         f"{e}") from None


def _git_bytes(root: Path, *args: str) -> bytes:
    """`git <args>` in `root`, its stdout as git wrote it: a blob's bytes,
    from which `ast.parse` reads a coding cookie, and paths whatever their
    encoding. ValueError carrying git's own message when it fails, as
    `_git_in`'s."""
    try:
        result = subprocess.run(["git", *args], cwd=str(root),
                                capture_output=True)
    except OSError as e:   # no such directory, no git
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{e}") from None
    if result.returncode != 0:
        said = (result.stderr or result.stdout).decode(errors="replace")
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{said.strip()}")
    return result.stdout


def _without_docstrings(tree: ast.Module) -> ast.Module:
    """`tree` with every docstring taken out of it, the module's own, a
    class's and a function's."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)) \
                and ast.get_docstring(node, clean=False) is not None:
            del node.body[0]
    return tree


def _python_change(root: Path, old_blob: bytes, new_blob: bytes) -> str:
    """What changed between two Python blobs, by their parsed trees as
    `ast.dump` writes them, with no line numbers and no type comments:
    `text`, the same tree; `docstring`, the same but for what docstrings
    say; else `code`, a blob that does not parse among it. A warning the
    parse raises (an invalid escape) is no concern of a gate's, so none
    reaches the driver's output."""
    old, new = (_git_bytes(root, "cat-file", "blob", blob.decode())
                for blob in (old_blob, new_blob))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            before, after = ast.parse(old), ast.parse(new)
            if ast.dump(before) == ast.dump(after):
                return "text"
            same = (ast.dump(_without_docstrings(before))
                    == ast.dump(_without_docstrings(after)))
            return "docstring" if same else "code"
    except (SyntaxError, ValueError, RecursionError):
        return "code"


def changed_files(root: Path, old: str, new: str
                  ) -> Iterator[tuple[str, str]]:
    """The files that differ between the trees `old` and `new` of the repo
    at `root`, each with what a suite could make of the change: `text` for
    a Markdown file (`.md`) and for a Python file (`.py`) whose parsed tree
    is the same, `docstring` for one that differs in docstrings alone,
    `code` for anything else (a `.py` added, deleted, changed in mode or not
    parsing, a TypeScript comment). Both ends of a rename are named, so a
    file renamed to Markdown is a change. The `code` its modes and its name
    tell come first, before any blob is read, so that a caller who stops at
    the first pays for no parse. ValueError where git cannot say."""
    # raw, NUL-separated: `:<mode> <mode> <blob> <blob> <status>`, the path
    fields = _git_bytes(root, "diff-tree", "-r", "-z", "--no-renames",
                        old, new).split(b"\0")
    text, python = [], []
    for meta, path in zip(fields[0::2], fields[1::2], strict=False):
        old_mode, new_mode, old_blob, new_blob, _ = meta.lstrip(b":").split()
        name = os.fsdecode(path)
        if path.endswith(b".md"):
            text.append(name)
        elif (path.endswith(b".py") and old_mode == new_mode
                and old_mode.startswith(b"100")):
            python.append((name, old_blob, new_blob))
        else:
            yield name, "code"
    for name, old_blob, new_blob in python:
        yield name, _python_change(root, old_blob, new_blob)
    for name in text:
        yield name, "text"


def changed_names(root: Path, old: str, new: str,
                  *pathspecs: str) -> tuple[str, ...]:
    """The files that differ between the trees or commits `old` and `new` of
    the repo at `root`, those that `pathspecs` match where any is given,
    whatever the change is and both ends of a rename, with no blob read.
    ValueError where git cannot say."""
    return tuple(os.fsdecode(path) for path in _git_bytes(
        root, "diff-tree", "-r", "-z", "--no-renames", "--name-only", old,
        new, "--", *pathspecs).split(b"\0") if path)


@functools.cache
def every_changed_file(root: Path, old: str, new: str
                       ) -> tuple[tuple[str, str], ...]:
    """`changed_files`, whole, and read once: a pair of trees never changes,
    and a gate asks it for every component and verb. A ValueError is not
    kept."""
    return tuple(changed_files(root, old, new))


@functools.cache
def laid(root: Path, was: str, now: str, tree: str) -> str:
    """The tree that `tree`, one of the repo at `root`, becomes with what
    changed between `was` and `now` laid on it, as a merge lays it. A file in
    which the two meet is like neither there, also one that the one side has
    and the other took away or moved (`_like_neither`). ValueError, with git's
    message, when git cannot say."""
    args = ("merge-tree", "--write-tree", "--no-messages", "--name-only", "-z",
            f"--merge-base={was}", tree, now)
    result = subprocess.run(["git", *args], cwd=str(root), capture_output=True)
    if result.returncode not in (0, 1):     # 1: some file is in conflict
        said = (result.stderr or result.stdout).decode(errors="replace")
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{said.strip()}")
    at, *met = filter(None, map(os.fsdecode, result.stdout.split(b"\0")))
    return _like_neither(root, at, met) if met else at


def _like_neither(root: Path, tree: str, names: list[str]) -> str:
    """`tree`, one of the repo at `root`, with one of git's marks for all that
    each file of `names` says, which no side of a merge has. ValueError, with
    git's message, when git cannot."""
    with tempfile.TemporaryDirectory(prefix="laid-") as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        (Path(tmp) / "mark").write_text("<<<<<<<\n")
        mark = _git_in(root, "hash-object", "-w", "--no-filters",
                       str(Path(tmp) / "mark"))
        _git_in(root, "read-tree", tree, env=env)
        for name in names:
            _git_in(root, "update-index", "--add", "--replace", "--cacheinfo",
                    f"100644,{mark},{name}", env=env)
        return _git_in(root, "write-tree", env=env)


# text_changes' answers: a pair of trees never changes, so neither does it.
_TEXT_CHANGES: dict[tuple[str, str, str], tuple[str, ...] | None] = {}


def text_changes(root: Path | str, old: str, new: str
                 ) -> tuple[str, ...] | None:
    """The change between the trees `old` and `new` of the repo at `root`
    where it is one of text alone (`changed_files`): the Python files whose
    docstrings it changed, none for Markdown and for Python comments and
    formatting. None where it changes anything else, where nothing changed
    at all, and where git cannot say."""
    key = (str(root), old, new)
    if key not in _TEXT_CHANGES:
        docstrings: list[str] = []
        kind = None
        try:
            for name, kind in changed_files(Path(root), old, new):
                if kind == "code":
                    break
                if kind == "docstring":
                    docstrings.append(name)
        except ValueError:
            return None
        _TEXT_CHANGES[key] = (None if kind in (None, "code")
                              else tuple(docstrings))
    return _TEXT_CHANGES[key]


def behaviour_unchanged(root: Path | str, old: str, new: str) -> bool:
    """Whether nothing a suite runs differs between the trees `old` and
    `new` of the repo at `root`: the change across which a gate takes an
    earlier green `test` whatever it touches (AIWF-142, AIWF-223), Markdown,
    and Python comments and formatting. A docstring is a change: it is a
    string in the parsed tree, and it can be behaviour, as an endpoint's is
    its OpenAPI description. So a green stands across one only for the
    components that do not hold it (`RunLoop._green_of`)."""
    return text_changes(root, old, new) == ()


def overwritten_paths(output: str) -> list[str]:
    """The paths a refused `git merge` names as standing in its way — local
    changes, staged or not, or untracked files it would overwrite: the
    indented lines under git's "… would be overwritten by merge:" (a tab
    before each, or two spaces from the ort strategy's own refusal)."""
    paths: list[str] = []
    taking = False
    for line in output.splitlines():
        if "would be overwritten by merge" in line:
            taking = True
            continue
        if taking and line[:1] in ("\t", " ") and line.strip():
            paths.append(line.strip())
            continue
        taking = False
    return list(dict.fromkeys(paths))


# Where a shared repo's phase works: `<root>/<repo name>/<NNN>-P<id>`, a
# linked worktree on its phase branch. Per environment, beside the scratch
# clones (whose sync walks them by their mark, so it never takes one of these
# for a clone), and on /work, so the cexec sidecars see it and a restart
# keeps it.
WORKTREE_ROOT = github_target.SCRATCH_ROOT / "worktrees"
# Attempts at a shared repo's merge (`RunLoop._merge_shared`): each sweep of
# another writer's edit in the way, or wait out a concurrent git's
# index.lock, costs one.
MERGE_ATTEMPTS = 5
# The wait before a merge retried over another git process's index.lock.
INDEX_LOCK_WAIT = 2
