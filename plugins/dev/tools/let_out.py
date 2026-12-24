#!/usr/bin/env python3
"""What the slice's pushes took out, which the hold asks nothing about again.

The hold (owed.py) asks before a push about what that push would carry. A run
pushes more than once: its repos go out one after the other, and a finding of
the test phase is a phase of its own, whose commit goes out behind the first
ones. By then what an entry describes is on origin, the hold having let it
through, and `Fix it first` is advice that comes too late. So the driver keeps
how things stood when the hold last passed (`owed_passed` in state.json): the
entries that were live, and per repo the slice's own commits that were still to
go out.

**An entry is out once every repo it can be about is** (`_about`, `_out`): the
one its label names and those that hold a file it names, or, where it names
neither, all that had something to go out. It is `let_out` then, with how many
notes it had. What was written on it since can still be about the next push
(`raised`).

**An entry of the test phase's session is written on what is deployed**, and
comes to the operator as written. So it counts as let out from the start,
unless it is about a repo that was to go out and has not.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import re
from pathlib import Path

import slice_commits
from close_out import OWED_ON, RUN_LOOP, effective_labels, names_file

# How the test phase's session signs an entry: its role, or its step's name.
TESTER_RE = re.compile(r"(the )?(test[- ](agent|phase)|acceptance)\b", re.I)

# What a `repo` label says that names none.
NO_REPO = (None, "none", "unknown")


def _origins(loop, root: Path, base: str) -> str:
    """Origin's `base` by the last fetch, "" for a branch it has not."""
    return loop.git("rev-parse", "--verify", "--quiet",
                    f"refs/remotes/origin/{base}", root=root, check=False)


def _commits(loop, root: Path, tip: str, but: str) -> list[str]:
    return loop.git("rev-list", "--no-merges", tip, *([f"^{but}"] if but else
                                                      []),
                    root=root, check=False).split() if tip else []


def _unpushed(loop, root: Path, base: str) -> list[str]:
    """The slice's commits in `root` that origin lacks: in a shared repo, where
    other sessions commit too, those the run has on record."""
    shas = _commits(loop, root, loop._line(root, base),
                    _origins(loop, root, base))
    if not loop._is_shared(root):
        return shas
    mine = slice_commits.mine(loop, root, shas)
    return [sha for sha in shas if sha in mine]


def passed(loop, entries: list[dict]) -> None:
    """The hold passes: every live entry of `entries`, the report's, on record,
    and in each repo the plan does not hold what of the slice's is still to go
    out."""
    held, repos = loop._held_roots(), {}
    for root, base in loop._touched_roots():
        commits = [] if str(root) in held else _unpushed(loop, root, base)
        if commits:
            repos[str(root)] = {
                "base": base, "commits": commits,
                "origin": _origins(loop, root, base),
                "pushes": len(slice_commits.pushes(loop, root, base))}
    loop.state["owed_passed"] = {
        "repos": repos,
        "notes": {entry["id"]: len(entry["notes"]) for entry in entries
                  if not entry.get("strike")}}
    loop._save_state()


def _out(loop, root: Path, at: dict) -> bool:
    """Whether what stood in `root` to go out as the hold passed has gone,
    whoever pushed it: origin has each commit, under whatever sha a rebase gave
    it, or a push went out of this checkout and none of them was left behind,
    where somebody wrote them anew first."""
    base, commits = at["base"], at["commits"]
    there = _commits(loop, root, _origins(loop, root, base), at["origin"])
    if len(slice_commits.same(loop, root, commits, there)) == len(commits):
        return True
    return len(slice_commits.pushes(loop, root, base)) > at["pushes"] and \
        not slice_commits.same(loop, root, commits,
                               _unpushed(loop, root, base))


def _about(entry: dict, repos: dict[str, list[str]]) -> set[str]:
    """Those of `repos`, each with the paths it holds, that the entry can be
    about: the one its label names and those with a file its text names, or all
    of them where it names neither. None where its label names another."""
    label = (effective_labels(entry) or {}).get("repo")
    named = {key for key, paths in repos.items()
             if Path(key).name == label
             or any(names_file(entry, path, Path(key).name) for path in paths)}
    return named or (set(repos) if label in NO_REPO else set())


def look(loop, entries: list[dict]) -> None:
    """What went out since the hold last passed: each entry of `entries`, the
    report's, that no repo still to go out holds back is let out."""
    stood = loop.state.get("owed_passed")
    if not stood:
        return
    waits = {key for key, at in stood["repos"].items()
             if not _out(loop, Path(key), at)}
    repos = {key: loop.git("ls-tree", "-r", "--name-only", "-z",
                           loop._line(Path(key), at["base"]), root=Path(key),
                           check=False).split("\0")
             for key, at in stood["repos"].items()}
    for entry in entries:
        about = _about(entry, repos)
        notes = stood["notes"].get(entry["id"])
        if TESTER_RE.match(entry.get("by") or entry.get("author") or ""):
            if notes is None:       # entered since, with what it wrote on it
                notes = next((n for n, note in enumerate(entry["notes"])
                              if not TESTER_RE.match(note["by"])),
                             len(entry["notes"]))
        elif notes is None or not about:
            continue
        if not about & waits:
            loop.state.setdefault("let_out", {})[entry["id"]] = notes
    loop._save_state()


def holds(loop, entry: dict) -> bool:
    """Whether the entry is about a push still to come."""
    notes = (loop.state.get("let_out") or {}).get(entry["id"])
    return notes is None or raised(entry, notes)


def raised(entry: dict, notes: int) -> bool:
    """Whether what was written on the entry since it had `notes` notes says
    something new of what it holds up: an amendment, which makes it another
    fact, a note that an unpushed commit holds it, a corrected label that an
    entry is owed on, or a strike taken off that a phase had made since."""
    return any(note.get("history") == "amend"
               or (note.get("unsettled") == "push" and not note.get("history"))
               or OWED_ON & (note.get("relabel") or {}).keys()
               or (note.get("history") == "strike" and note["by"] != RUN_LOOP)
               for note in entry["notes"][notes:])
