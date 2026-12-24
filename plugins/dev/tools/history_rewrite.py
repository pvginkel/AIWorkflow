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
it is found again.

**Nothing of the slice's is off the record for it.** Commits that were squashed
or given a new date are known by nothing, and a range that has origin's commits
in it has no first and last. Then what the base has over the slice's start, that
origin did not bring and no record has, is what they became, and it goes on the
record that lost them (`_put_down`): a phase's as commits that no verdict names,
which the review, the docs and the hold read as they read any. The old commits
are handed to nobody.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from pathlib import Path

import slice_commits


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
    (`heads`), and what took the place of those that are not found put down in
    their stead (`_put_down`). A shared repo is passed over: other sessions stand
    on its commits, so nobody rewrites them there. A reported commit that git
    cannot read stays as it is: a session named one that never was, or it was
    cleared out of the clone with what it carried, and the diff files say so."""
    for root, base in loop._touched_roots():
        if loop._is_shared(root) or str(root) not in was:
            continue
        start = _start(loop, root, base)
        if start is not None:
            # by itself: a range that goes off the record had it until now
            loop.state.setdefault("slice_starts", {})[str(root)] = start
        new = _Commits(loop, root, base, was[str(root)])
        lost = [(rec, key, gone) for rec, key in _lists(loop)
                if (gone := _move_list(loop, rec, key, new))
                and key != HANDED]
        moved = []
        for pid, landed in loop._landed()[0]:
            if _same(landed["root"], root) and not new.holds(landed["head"]):
                olds = _in_range(loop, landed)
                (moved if _move_range(loop, pid, landed, olds, new) else lost
                 ).append((loop.state["phases"][pid], OUTSIDE, olds))
        if start is not None and not new.holds(was[str(root)]):
            _put_down(loop, root, base, start, moved, lost)
    loop._save_state()


def _start(loop, root: Path, base: str) -> str | None:
    """The commit before the slice in `root` as the rewrite left it: the one on
    record where `base` has it, the one that took its place, for a base with
    commits of before the slice that were on no origin, or else the last commit
    that both histories have, which is origin's where git has dropped the old
    one. None where the slice made nothing there."""
    start = loop._slice_start(root)
    if start is None or loop._work_is_in(base, start, root):
        return start
    since = loop.git("rev-list", base, f"^{start}", root=root,
                     check=False).split()
    return next(iter(slice_commits.same(loop, root, [start], since)), None) \
        or next(filter(None, (loop.git("merge-base", ref, base, root=root,
                                       check=False)
                              for ref in (start, f"refs/remotes/origin/{base}"))),
                None)


def _same(one, other) -> bool:
    return Path(one).resolve() == Path(other).resolve()


# What a phase made outside its Target, and what a slice review was handed, by
# the names that their lists have in state.json. The rounds' are `commits`.
OUTSIDE, HANDED = "outside_commits", "own_commits"


def _lists(loop) -> list[tuple[dict, str]]:
    """Each record that names commits one by one, with the key it has them under:
    those the run's own rounds reported, those of each run of the docs, what the
    slice reviews were handed of them, and those its phases made outside their
    Targets."""
    docs = loop.state.get("doc_phase") or {}
    held = [*((rec, "commits") for rec in
              loop.state.get("base_dispatches") or ()),
            *((run, "commits") for run in (*docs.get("earlier", ()), docs)),
            (loop.state.get("review") or {}, HANDED),
            *((ps, OUTSIDE) for ps in loop.state["phases"].values())]
    return [(rec, key) for rec, key in held
            if isinstance(rec, dict) and isinstance(rec.get(key), list)]


def _move_list(loop, rec: dict, key: str, new: "_Commits") -> list[str]:
    """The commits of one record's list moved to what they became, and one that
    is in no commit any more taken off it. Returns those that were lost, one that
    git cannot read among them."""
    gone = []
    for entry in list(rec[key]):
        if not (isinstance(entry, dict) and all(
                entry.get(part) and isinstance(entry[part], str)
                for part in ("repo", "sha"))) \
                or not _same(entry["repo"], new.root):
            continue
        sha = entry["sha"]
        if not new.reads(sha):
            gone.append(sha)
        elif not new.holds(sha):
            now = new.became(sha)
            loop.log(f"[rewrite] {sha[:12]} in {new.root.name} is "
                     + (now[:12] if now else "in no commit any more"))
            if now:
                entry["sha"] = now
            else:
                gone.append(sha)
                rec[key] = [other for other in rec[key] if other is not entry]
    return gone


def _in_range(loop, landed: dict) -> list[str]:
    """The commits of a phase's landed range, the oldest first, without what it
    merged of origin's. None where git has dropped them."""
    return loop.git(
        "rev-list", "--reverse", landed["head"], f"^{landed['base']}",
        *([f"^{landed['origin']}"] if landed.get("origin") else []),
        root=Path(landed["root"]), check=False).split()


def _move_range(loop, pid: str, landed: dict, olds: list[str],
                new: "_Commits") -> bool:
    """A phase's landed range, the commits `olds`, on what its first and its last
    became, or off the record: whether it was moved. One that merged origin's
    commits is not looked for: its first may be origin's."""
    first, last = ((new.became(olds[0]), new.became(olds[-1]))
                   if olds and not landed.get("origin") else (None, None))
    if first and last and loop._work_is_in(last, first, new.root):
        landed.update(base=loop.git("rev-parse", f"{first}^", root=new.root),
                      head=last)
        loop.log(f"[rewrite] P{pid} landed as {landed['base'][:12]}.."
                 f"{last[:12]} in {new.root.name} now")
        return True
    del loop.state["phases"][pid]["landed"]
    loop.log(f"[rewrite] P{pid}'s commits in {new.root.name} are not to be "
             "found after the rewrite: its range is off the record")
    return False


def _put_down(loop, root: Path, base: str, start: str,
              moved: list[tuple[dict, str, list[str]]],
              lost: list[tuple[dict, str, list[str]]]) -> None:
    """What `base` has over the slice's `start` that no record has (`unnamed`),
    on the record whose commit of old it is, or else on the last one that `lost`
    any, a phase's before a round's: each a record, its key and its old commits,
    as those are whose range was `moved`, which can have left a commit behind.
    With nothing lost, what is there is a person's, and goes on record as the
    next phase merges (`slice_commits.find`)."""
    for sha in slice_commits.unnamed(loop, root, base, start) \
            if moved or lost else ():
        rec, key, _ = next(
            (at for at in (*lost, *moved)
             if slice_commits.same(loop, root, at[2], [sha])),
            lost[-1] if lost else (None, None, None))
        if rec is None:
            continue
        rec.setdefault(key, []).append({
            "repo": str(root), "sha": sha,
            **({"unreported": True} if key == OUTSIDE else {})})
        whose = next((f"P{pid}'s" for pid, ps in loop.state["phases"].items()
                      if ps is rec), "one of the run's own rounds'")
        loop.log(f"[rewrite] {sha[:12]} in {root.name} is on no record: it goes "
                 f"on {whose}, whose commits are not all to be found")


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
