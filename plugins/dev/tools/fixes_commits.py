#!/usr/bin/env python3
"""The fixes pass's commits, and what became of each, read off git: the sha it has by now, whether
origin has it, and who took it out, or took its change back.

What became of an entry is read off origin, commit by commit (`_read`): of two fixes in one repo,
or of one fix in two, each half is recorded as it is. **A fix is where its change is**, whatever the
commits are called (`slice_commits.stands`).

`RunLoop._pass_repos` holds the repos with commits of the pass's while it delivers, and the driver's
methods take those for the run's.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

import contextlib
import re
from pathlib import Path

import delivery_record
import slice_commits
from slice_commits import LIKELY, SURE, Commit, match


@contextlib.contextmanager
def _scoped(loop, fx: dict):
    """The driver's methods held to the repos the pass has commits in."""
    _hold_to(loop, fx)
    try:
        yield
    finally:
        loop._pass_repos = None


def _hold_to(loop, fx: dict) -> None:
    loop._pass_repos = {key: info for key, info in fx["repos"].items()
                        if info["commits"]}


def names_entry(subject: str, eid: str) -> bool:
    """Whether a commit's subject names close-out entry `eid` as a whole
    token — `B3:`, `(B3)`, `B3,` name B3; `B30` and `AB3` do not. The
    wrap-up's commits carry their entry's id in the subject. A revert names
    what it takes back, and is no fix of it."""
    return not (subject or "").startswith('Revert "') and re.search(
        rf"(?<![A-Za-z0-9]){re.escape(eid)}(?![A-Za-z0-9])",
        subject or "") is not None


def _in(loop, root: Path, sha: str, *refs: str) -> bool:
    """Whether any of `refs` that is there holds the commit."""
    return any(loop.git_ok("merge-base", "--is-ancestor", sha, ref, root=root)
               for ref in refs)


def _origins(loop, root: Path, info: dict) -> str | None:
    """Origin's branch of the base as the last fetch left it, None where the
    project does not push or origin has none."""
    ref = f"refs/remotes/origin/{info['base']}"
    return ref if loop._push_on() and loop.git_ok(
        "rev-parse", "--verify", "--quiet", ref, root=root) else None


def _upstream(loop, root: Path, info: dict) -> str:
    """The commit the pass's own stand on in `root`: the last one their branch
    shares with origin, or, in a project that does not push, the one the branch
    was cut from."""
    cut, there = info["cut"], _origins(loop, root, info)
    if info.get("shared") or there is None:
        return cut
    fork = loop.git("merge-base", there, loop._line(root, info["base"]),
                    root=root, check=False)
    return fork if fork and _in(loop, root, cut, fork) else cut


def _read(loop, fx: dict) -> None:
    """Where the pass stands in each repo, on record before anything is done:
    `commits`, its own under the shas they have now, with what the test-fixer,
    the driver or a person added on its branch; `out`, those of them that
    origin has, whoever pushed them; `gone`, those that somebody took out by
    hand; `there`, those whose change origin had by a commit of its own, which
    is named; `undone`, by which commit each that is there no more in effect was
    taken back; `without`, the commit they stand on; and `tip`, the branch's.
    One that was left out (`left`) and that somebody pushed since is the pass's
    again. What a test-fixer's open round made is not on record before the
    driver ruled on it, since it can take that back.

    A commit that a rewrite left under another sha is known by who made it and
    when (slice_commits.py), and on the pass's own part of the branch by its
    subject too. One that is there under no name is looked for by its change
    (`_change_of`)."""
    fixing = [] if fx.get("reason") else _fixing(loop)
    for key, info in fx["repos"].items():
        root = Path(key)
        there = _origins(loop, root, info)
        origins = slice_commits.log(loop, root, f"{info['cut']}..{there}") if there else []
        tip = _tip(loop, root, info, there)
        info.update(_known_now(loop, fx, key, info, tip, there, origins),
                    tip=tip or None)
        # a branch that keeps what was left out is the pass's no longer
        if tip and not info.get("shared") and key not in fixing and (
                info["commits"] or not info["left"]):
            own = slice_commits.log(loop, root, f"{_upstream(loop, root, info)}..{tip}")
            twice = match(own, origins, SURE)
            info["commits"] += [
                [c.sha, c.subject] for c in own if c.sha not in twice
                and c.sha not in {sha for sha, _ in info["commits"]}]
        _read_out(loop, fx, key, info, tip, there)
    _hold_to(loop, fx)
    loop._save_state()


def _tip(loop, root: Path, info: dict, there: str | None) -> str:
    """Where the pass's branch stands in `root`, or the base, once it landed
    for good and is deleted. Empty for a branch that is gone where origin has
    the base (`there`)."""
    branch = info.get("branch") or info["base"]
    tip = loop.git("rev-parse", "--verify", "--quiet",
                   f"refs/heads/{branch}", root=root, check=False)
    if not tip and there is None:       # landed for good, and deleted
        tip = loop.git("rev-parse", info["base"], root=root)
    return tip


def _known_now(loop, fx: dict, key: str, info: dict, tip: str,
               there: str | None, origins: list[Commit]) -> dict[str, list]:
    """Each commit on the record of the repo `key` under what it is now, as
    `_read` has the record: its `commits`, `gone`, `left` and `there`.
    `origins` are the commits that origin's branch (`there`) gained since the
    pass's was cut. A pick on record follows its commit's sha."""
    root = Path(key)
    # the pass's own part: what the branch holds of origin's is not its
    made = slice_commits.log(loop, root, f"{info['cut']}..{tip}", *(
        [f"^{there}"] if there else [])) if tip else []
    known = [(sha, said, part) for part in ("commits", "gone", "left")
             for sha, said in info.get(part, ())]
    was = {part: [c for sha, _, of in known if of == part
                  for c in slice_commits.log(loop, root, "-1", sha)]
           for part in ("commits", "gone", "left")}
    pushed = match([c for part in was.values() for c in part], origins,
                   SURE)
    here = _found(was, pushed, made, bool(info.get("shared")))
    rebased = info.pop("rebased", False)
    found: dict[str, list] = {"commits": [], "gone": [], "left": [],
                              "there": info.get("there", [])}
    for sha, said, part in known:
        now = pushed.get(sha) or here.get(sha)
        if now is None and part == "commits":
            now = _change_of(loop, fx, root, info, (sha, said), tip, there,
                             made, {**pushed, **here}, rebased)
        if isinstance(now, str):
            found["there"].append([sha, said, now])
            continue
        if now is None:
            found["left" if part == "left" else "gone"].append([sha, said])
            continue
        found["commits"].append([now.sha, _subject(fx, said, now.subject)])
        for repos in fx["picked"].values():
            for pair in repos.get(key) or ():
                pair[1] = now.sha if pair[1] == sha else pair[1]
    return found


def _read_out(loop, fx: dict, key: str, info: dict, tip: str,
              there: str | None) -> None:
    """What of the repo's `commits` origin has, and which were taken back, on
    its record (`_read`): `out`, `pushed`, `undone` and `without`, and what is
    out by no push of the driver's owed a follow."""
    root = Path(key)
    out = [sha for sha, _ in info["commits"]
           if there and _in(loop, root, sha, there)]
    info["out"] = list(dict.fromkeys(out))
    info["pushed"] = bool(out) and len(out) == len(info["commits"])
    info["undone"] = {
        row[0]: by for row in info["commits"]
        if (at := there if row[0] in out else tip)
        and (by := _taken_back(loop, fx, root, row, at,
                               bool(info.get("shared"))))}
    if not out:
        info["without"] = _upstream(loop, root, info) if tip else info["cut"]
    info.setdefault("without", info["cut"])
    if out:
        _owe_follow(loop, fx, key, info)


def _change_of(loop, fx: dict, root: Path, info: dict, was: tuple[str, str],
               tip: str, there: str | None, made: list[Commit],
               taken: dict[str, Commit], rebased: bool
               ) -> Commit | str | None:
    """What stands for `was`, (sha, subject), a commit of the pass's that is
    under no name on the branch nor on origin. The commit of the pass's own that
    somebody made in its place for the same entry, or that they squashed it
    into. Or the sha of one of origin's, which had the same change already: a
    rebase of the driver's own (`rebased`) drops a commit for nothing else. None
    where somebody took it out. Another slice's commit never stands for it by
    what it is called: each slice has a B1. So in a repo that sessions share,
    where theirs stand beside the pass's, origin alone is asked, and by the
    change alone."""
    sha, said = was
    if info.get("shared"):
        made, tip = [], there
    held = {c.sha for c in taken.values()}
    again = next((c for c in made if c.sha not in held for eid in fx["entries"]
                  if names_entry(said, eid) and names_entry(c.subject, eid)),
                 None)
    if again or not tip:
        return again
    stands = rebased or slice_commits.stands(loop, root, sha, tip)
    if stands is False:
        return None
    before = {c.sha: old for old, c in taken.items()}
    own = {c.sha for c in made} | held
    into = None if rebased else next(
        (c for c in reversed(slice_commits.changed_in(
            loop, root, sha, f"{info['cut']}..{tip}")) if c.sha in own
         and (c.sha not in before or _gained(loop, root, sha, before[c.sha],
                                             c.sha))), None)
    if into or not stands:
        return into
    theirs = slice_commits.changed_in(loop, root, sha,
                                      f"{info['cut']}..{there or tip}")
    return next((c.sha for c in theirs if slice_commits.stands(
        loop, root, sha, c.sha)), theirs[-1].sha if theirs else there or tip)


def _gained(loop, root: Path, sha: str, was: str, now: str) -> bool:
    """Whether the commit `was` came to have another content, as `now`, in a
    file that `sha` changed: what somebody squashed into it."""
    def held(at: str, name: str) -> str:
        return loop.git("rev-parse", "--verify", "--quiet", f"{at}:{name}",
                        root=root, check=False)

    return any(held(was, name) != held(now, name)
               for name in slice_commits.files(loop, root, sha))


def _taken_back(loop, fx: dict, root: Path, was: list[str], tree: str,
                shared: bool) -> str | None:
    """The commit that took back the change of `was`, [sha, subject], which
    `tree` holds and whose change is in it no more: a revert, or a test-fixer's.
    None where the change stands, and where a later commit for the same entry
    has another in its place, which in a `shared` repo no subject says."""
    sha, said = was
    if slice_commits.stands(loop, root, sha, tree) is not False:
        return None
    last = next(reversed(slice_commits.changed_in(
        loop, root, sha, f"{sha}..{tree}")), None)
    return None if last is None or not shared and any(
        names_entry(said, eid) and names_entry(last.subject, eid)
        for eid in fx["entries"]) else last.sha


def _fixing(loop) -> list[str]:
    """The repos with a test-fixer's round open."""
    return [rec["repo"] for rec in loop.state.get("base_dispatches") or ()
            if rec.get("role") == "test-fixer" and "as" not in rec]


def _found(was: dict[str, list[Commit]], pushed: dict[str, Commit],
           made: list[Commit], shared: bool) -> dict[str, Commit]:
    """`match` over the branch for what is not on origin. One that was gone is
    back where it is surely that one, and what was left out never is."""
    taken = {c.sha for c in pushed.values()}
    free = [c for c in made if c.sha not in taken]
    out: dict[str, Commit] = {}
    for part, keys in (("commits", SURE), ("gone", SURE),
                       ("commits", () if shared else LIKELY)):
        found = match([c for c in was[part] if c.sha not in {**pushed, **out}],
                      [c for c in free if c not in out.values()], keys)
        said = {c.sha: _named_in(c.subject) for c in was[part]}
        out |= {sha: c for sha, c in found.items()  # another entry's is not it
                if _named_in(c.subject) <= said[sha]}
    return out


def _named_in(subject: str) -> set[str]:
    """The entries that a commit's subject names."""
    return set(re.findall(r"(?<![A-Za-z0-9])[A-Z]\d+(?![A-Za-z0-9])", subject))


def _subject(fx: dict, was: str, now: str) -> str:
    """The subject a commit is known by: the one it has now, unless that lost
    the id of the entry it is for."""
    return now if all(names_entry(now, eid) for eid in fx["entries"]
                      if names_entry(was, eid)) else was


def _owe_follow(loop, fx: dict, key: str, info: dict) -> None:
    """What of the pass is on origin and in no push of the driver's, on record
    as owed a follow: somebody else pushed it, over a stop or before the
    delivery first looked."""
    unsettled = delivery_record._record(loop)["unsettled"]
    pushed = [row["commit"] for row in _pushes(loop, fx)
              if row["repo"] == key and row["pushed"]]
    late = [sha for sha in info["out"]
            if not _in(loop, Path(key), sha, *pushed)]
    if late and key not in unsettled:
        unsettled[key] = {"from": info["without"], "commit": late[-1]}


def _pushes(loop, fx: dict) -> list[dict]:
    """The pushes the pass made, in order."""
    return [row for rnd in delivery_record._rounds(loop)[fx["rounds_before"]:]
            for row in rnd["pushes"]] if "rounds_before" in fx else []
