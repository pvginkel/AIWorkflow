#!/usr/bin/env python3
"""What the slice's pushes took out, which the hold asks nothing about again.

The hold (owed.py) asks before a push about what that push would carry. A run
pushes more than once: its repos go out one after the other, and a finding of
Acceptance is a phase of its own, whose commit goes out behind the first
ones. By then what an entry describes is on origin, the hold having let it
through, and `Fix it first` is advice that comes too late. So the driver keeps
how things stood when the hold last passed (`owed_passed` in state.json): the
entries that were live, and per repo the slice's own commits that were still to
go out.

**An entry goes out with each repo it names, one by one** (`_named`, `_out`):
the one its label names and those that hold a file it names. `let_out` has them
per entry, each with how many notes the entry had, and the entry is asked about
again before the first push of one that is not among them. One that names
neither goes out with all that had something to go out, once each has. What was
written on an entry since can still be about the next push (`raised`).

**An entry of the acceptance session is written on what is deployed**, and
comes to the operator as written. So it counts as let out from the start, but
for a repo that had something to go out and has it still.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import re
from collections.abc import Callable
from pathlib import Path

import slice_commits
from close_out_entry import RUN_LOOP
from close_out_labels import effective_labels, names_repo, repo_key
from close_out_worklist import OWED_ON, names_file

# How the acceptance session signs an entry: its role, or its step's name.
TESTER_RE = re.compile(r"(the )?(test[- ](agent|phase)|acceptance)\b", re.I)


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
    and in each repo what of the slice's is still to go out, where the plan
    holds its push too: somebody can make it by hand, or lift the hold."""
    repos = {}
    for root, base in loop._touched_roots():
        commits = _unpushed(loop, root, base)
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


def _label(entry: dict) -> str | None:
    return (effective_labels(entry) or {}).get("repo")


def _named(entry: dict, repos: dict[str, set[str]]) -> set[str]:
    """Those of `repos`, each with the paths it holds, that the entry names, by
    its label or by a file in its text."""
    label = repo_key(_label(entry))
    return {key for key, paths in repos.items() if repo_key(key) == label
            or any(names_file(entry, path, Path(key).name) for path in paths)}


def _paths(loop, repos: dict[str, str]) -> dict[str, set[str]]:
    """Per repo of `repos`, each with its base, the files it has, and those a
    commit still to go out has that a later one took away."""
    out = {}
    for key, base in repos.items():
        root = Path(key)
        line, origin = loop._line(root, base), _origins(loop, root, base)
        out[key] = {path for listed in (
            ("ls-tree", "-r", "--name-only", "-z", line),
            ("log", "--format=", "--name-only", "--no-renames", "-z", line,
             *([f"^{origin}"] if origin else [])))
            for path in loop.git(*listed, root=root, check=False).split("\0")
            if path}
    return out


def look(loop, entries: list[dict]) -> None:
    """What went out since the hold last passed: which of `entries`, the
    report's, went with it, and with which repos."""
    stood = loop.state.get("owed_passed")
    if not stood:
        return
    waits = {key for key, at in stood["repos"].items()
             if not _out(loop, Path(key), at)}
    gone, held = stood["repos"].keys() - waits, loop._held_roots().keys()
    repos = _paths(loop, {
        **{key: at["base"] for key, at in stood["repos"].items()},
        **{str(root): base for root, base in loop._touched_roots()}})
    for entry in entries:
        notes = stood["notes"].get(entry["id"])
        testers = TESTER_RE.match(entry.get("by") or entry.get("author") or "")
        if testers and notes is None:   # entered since, with what it wrote on it
            notes = next((n for n, note in enumerate(entry["notes"])
                          if not TESTER_RE.match(note["by"])),
                         len(entry["notes"]))
        named = _named(entry, repos)
        nowhere = not named and not names_repo(_label(entry))
        if notes is None or (nowhere and waits - held):
            continue
        went = (repos.keys() - waits if testers else
                gone if nowhere else named & gone)
        if went:
            loop.state.setdefault("let_out", {}).setdefault(
                entry["id"], {}).update(dict.fromkeys(sorted(went), notes))
    loop._save_state()


def to_come(loop) -> Callable[[dict], bool]:
    """Whether an entry is about a push still to come: it went out with none so
    far, something new was written on it since it did (`raised`), or it names a
    repo that has something to go out and that it has not gone out with. A repo
    whose push the plan holds has none to come before the hold is lifted."""
    let_out = loop.state.get("let_out") or {}
    held = loop._held_roots()
    waits = _paths(loop, {
        str(root): base for root, base in loop._touched_roots()
        if str(root) not in held and _unpushed(loop, root, base)
    } if let_out else {})

    def comes(entry: dict) -> bool:
        went = let_out.get(entry["id"])
        return not went or raised(entry, max(went.values())) or any(
            key not in went or raised(entry, went[key])
            for key in _named(entry, waits))
    return comes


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
