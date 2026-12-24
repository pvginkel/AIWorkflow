#!/usr/bin/env python3
"""The slice's own commits rewritten by hand over a stop, and the driver's
record moved onto what they became.

A slice review can find something in a commit that must never go out and that
no later commit takes back: a secret, or what the project's rule for a public
repository forbids. No fix phase settles that. On the operator's answer the
run-slice session takes it out of the commit that has it, in commits origin
does not have, and writes the ruling `- rewrite R<n> <ids> — <why>`
(${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § Slice review). The resume then funds
no fix phase for those findings.

The driver names the slice's commits by their shas: each phase's landed range,
and what the run's own rounds reported. Left as they were, the doc phase would
be handed the diff of the old commits, with the very text that was taken out.
So each of them follows the rewrite here (`follow`). A rewrite keeps a commit's
author and author date, as a rebase, an amend and a cherry-pick do, and by those
it is found again. A range whose ends are not found goes off the record, where
every reader says that it has none: what was taken out is handed to nobody.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from pathlib import Path


def heads(loop) -> dict[str, str]:
    """Where each repo's base stands as the question is asked, {root: sha}:
    what `happened` holds the resume against."""
    return {str(root): loop.git("rev-parse", f"refs/heads/{base}", root=root)
            for root, base in loop._touched_roots()}


def happened(loop, was: dict[str, str]) -> list[Path]:
    """The repos whose base lost what a commit of it said when it stood at
    `was`: no commit there has its author and date, its message and the lines it
    changed. One added on top leaves what is under it, and a rebase, the
    driver's own among them, moves commits and changes none: neither took
    anything out."""
    out = []
    for root, base in loop._touched_roots():
        old = was.get(str(root))
        if old is None:
            continue
        if took_out(loop, root, old, base):
            out.append(root)
    return out


def lost(loop, root: Path, old: str, base: str) -> list[str]:
    """The commits of `old` that nothing on `base` says any more, whatever sha a
    rebase gave the others."""
    gone, now = ({sha: _said(loop, root, sha) for sha in loop.git(
        "rev-list", "--no-merges", one, f"^{other}", root=root,
        check=False).split()} for one, other in ((old, base), (base, old)))
    return [sha for sha, said in gone.items() if said not in now.values()]


def took_out(loop, root: Path, old: str, base: str) -> bool:
    """Whether `base` lost something of the commits of `old`, one that was
    cleared out of the clone with what it held among them."""
    return not loop.git_ok("cat-file", "-e", f"{old}^{{commit}}", root=root) \
        or bool(lost(loop, root, old, base))


def became(loop, root: Path, line: str, sha: str) -> str | None:
    """The commit on the branch `line` that `sha` is by now, None where no one
    commit is it."""
    now = _Commits(loop, root, line, sha).became(sha)
    return now if now and loop._work_is_in(line, now, root) else None


def _said(loop, root: Path, sha: str) -> str:
    return "\n".join(line for line in loop.git(
        "show", "-U0", "--binary", "--format=%an <%ae> %at%n%B", sha, root=root,
        check=False).splitlines() if not line.startswith(("index ", "@@ ")))


def over_a_stop(loop, was: dict[str, str]) -> None:
    """The record follows what somebody rewrote by hand over any stop, whether
    or not a ruling says so, `was` where the driver before this one left each
    base (over_a_stop.py). Else the docs are written from the old commits, with
    what was taken out of them."""
    if any(not loop._work_is_in(base, was[str(root)], root)
           for root, base in loop._touched_roots() if str(root) in was):
        follow(loop, was)


def follow(loop, was: dict[str, str]) -> None:
    """Every commit of the slice's on record that its base no longer holds,
    moved to the one that took its place, `was` where each base stood before
    (`heads`). A shared repo is passed over: other sessions stand on its
    commits, so nobody rewrites them there. A reported commit that git cannot
    read stays as it is: a session named one that never was, and the diff files
    say so. A phase's range whose commits are gone, cleared out of the clone with
    what they carried, goes off the record as one that is not found."""
    for root, base in loop._touched_roots():
        if loop._is_shared(root) or str(root) not in was:
            continue
        start = loop._slice_start(root)
        new = _Commits(loop, root, base, was[str(root)])
        if start is not None and loop._work_is_in(base, start, root):
            # a range that goes off the record moves the slice's start with it
            loop.state.setdefault("slice_starts", {})[str(root)] = start
        for pid, landed in loop._landed()[0]:
            if _same(landed["root"], root) and not new.holds(landed["head"]):
                _move_range(loop, pid, landed, new)
        for rec in _reported(loop):
            if _same(rec["repo"], root) and new.reads(rec["sha"]) \
                    and not new.holds(rec["sha"]):
                now = new.became(rec["sha"])
                loop.log(f"[rewrite] {rec['sha'][:12]} in {root.name} is "
                         + (now[:12] if now else "in no commit any more"))
                rec["sha"] = now
    for rec in [*_rounds(loop), *loop.state["phases"].values(),
                loop.state.get("review") or {}]:
        for key in ("commits", "own_commits", "outside_commits"):
            if isinstance(rec.get(key), list):
                rec[key] = [entry for entry in rec[key] if not (
                    isinstance(entry, dict) and "sha" in entry
                    and entry["sha"] is None)]
    loop._save_state()


def _same(one, other) -> bool:
    return Path(one).resolve() == Path(other).resolve()


def _rounds(loop) -> list[dict]:
    return [rec for rec in loop.state.get("base_dispatches") or []
            if isinstance(rec, dict)]


def _reported(loop) -> list[dict]:
    """The commits the run's own rounds reported, those its phases made
    outside their Targets, and those of the first a slice
    review was handed: each record with its `repo` and `sha`."""
    held = [entry for rec in _rounds(loop)
            for entry in rec.get("commits") or []]
    held += [entry for ps in loop.state["phases"].values()
             for entry in ps.get("outside_commits") or []]
    held += (loop.state.get("review") or {}).get("own_commits") or []
    return [entry for entry in held if isinstance(entry, dict)
            and all(entry.get(key) and isinstance(entry[key], str)
                    for key in ("repo", "sha"))]


def _move_range(loop, pid: str, landed: dict, new: "_Commits") -> None:
    """A phase's landed range on the commits its first and its last became.
    One that merged origin's commits is not looked for: its first may be
    origin's."""
    root = Path(landed["root"])
    olds = loop.git("rev-list", "--reverse",
                    f"{landed['base']}..{landed['head']}", root=root,
                    check=False).split()
    first, last = ((new.became(olds[0]), new.became(olds[-1]))
                   if olds and not landed.get("origin") else (None, None))
    if first and last:
        landed.update(base=loop.git("rev-parse", f"{first}^", root=root),
                      head=last)
        loop.log(f"[rewrite] P{pid} landed as {landed['base'][:12]}.."
                 f"{last[:12]} in {root.name} now")
        return
    del loop.state["phases"][pid]["landed"]
    loop.log(f"[rewrite] P{pid}'s commits in {root.name} are not to be found "
             "after the rewrite: its range is off the record")


class _Commits:
    """The commits a base holds since before the slice, what is on origin of
    them too, found by who wrote them and when. The subject tells two of one
    second apart. A commit whose message was rewritten is found without it,
    among those that no old commit has the subject of."""

    def __init__(self, loop, root: Path, base: str, was: str):
        self.loop, self.root, self.base = loop, root, base
        start = loop._slice_start(root)
        self.old, self.new = (self._read(end, *([f"^{start}"] if start else []))
                              for end in (was, base))

    def _read(self, *what: str) -> dict[str, tuple[str, str]]:
        """{sha: (its author with the date, its subject)}."""
        out = self.loop.git("log", "--format=%H%x00%an <%ae> %at%x00%s", *what,
                            root=self.root, check=False)
        rows = (line.split("\0") for line in out.splitlines())
        return {sha: (who, subject) for sha, who, subject in rows}

    def reads(self, sha: str) -> bool:
        return self.loop.git_ok("cat-file", "-e", f"{sha}^{{commit}}",
                                root=self.root)

    def holds(self, sha: str) -> bool:
        return self.loop._work_is_in(self.base, sha, self.root)

    def became(self, sha: str) -> str | None:
        """The one commit that `sha` is now, itself where git cannot say, None
        where none or several can be."""
        stamp = next(iter(self._read("-1", sha).values()), None)
        if stamp is None:
            return sha
        found = ([new for new, its in self.new.items() if its == stamp]
                 or [new for new, its in self.new.items()
                     if its[0] == stamp[0] and its not in self.old.values()])
        return found[0] if len(found) == 1 else None
