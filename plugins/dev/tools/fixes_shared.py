#!/usr/bin/env python3
"""The fixes pass in a tree that other sessions share: which of the commits there are its own, by
its session's word, and what is said of one of which nobody can tell.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from pathlib import Path

import slice_commits
from fixes_commits import names_entry
from fixes_fate import _shas


def naming(loop, fx: dict, root: Path) -> list[list[str]]:
    """The commits that came into the base of `root`, a repo that other sessions
    share, the spec repo among them, since the pass first began (`since`), and
    that have the id of one of its entries in their subject: each its sha and
    that subject. It does not say whose they are, since each slice has a B1. In
    the spec repo one that changes nothing outside `slices/` is no fix, but a
    slice's record, this one's or another's."""
    since = fx["since"].get(str(root))
    return [[c.sha, c.subject] for c in slice_commits.log(
        loop, root, f"{since}..{loop._base_branch(root)}")
        if any(names_entry(c.subject, eid) for eid in fx["entries"])
        and _is_a_fix(loop, root, c.sha)] if since else []


def _is_a_fix(loop, root: Path, sha: str) -> bool:
    return not loop._is_spec_root(root) or any(
        not name.startswith("slices/")
        for name in slice_commits.files(loop, root, sha))


def read_shared(loop, fx: dict, verdict: dict | None) -> None:
    """What the pass made in the trees that other sessions share. **A commit
    there is the pass's where the verdict of its session reports it**
    (`commits`), whatever sha it has by now, and no other is. A repo of code
    that has one gets a record in `repos`, and goes out with the others. The
    spec repo's are `spec_commits`: the driver pushes that one after each
    session.

    `verdict` is None where the session did not end well. Then nobody can say
    whose a commit is that names an entry, and so it is where the list is
    missing or has a line that names no commit. Such a one is neither pushed
    nor lost: it stays where it is, on record as `unsure`, and its entry comes
    back as a card that names it (`unsure`)."""
    told = verdict.get("commits") if verdict else None
    read = [loop._reported_commit(entry) for entry in told] \
        if isinstance(told, list) else ["no list"]
    fx["spec_commits"], fx["unsure"] = [], {}
    for key, since in fx["since"].items():
        root = Path(key)
        if (fx["repos"].get(key) or {}).get("branch"):
            continue                    # shared no more, as this attempt began
        found = naming(loop, fx, root)
        mine = slice_commits.same(
            loop, root, [at[2] for at in read if not isinstance(at, str)
                         and Path(at[0]).resolve() == root.resolve()],
            [sha for sha, _ in found])
        commits = [row for row in found if row[0] in mine]
        if len(commits) < len(found) and any(isinstance(at, str)
                                             for at in read):
            fx["unsure"][key] = [row for row in found if row not in commits]
        if loop._is_spec_root(root):
            fx["spec_commits"] = commits
        elif commits:
            fx["repos"][key] = {
                "branch": None, "base": loop._base_branch(root),
                "shared": True, "cut": since, "commits": commits,
                "landed": None, "pushed": False}
        else:
            fx["repos"].pop(key, None)
    loop._save_state()


def of_an_older_plugin(loop, fx: dict) -> None:
    """A pass that a plugin up to 0.10.187 was stopped in, taken up behind its
    session: that one took the spec repo's commits by their subjects alone, and
    asked its session for no list. So nobody can say whose they are."""
    if "unsure" not in fx:
        spec = loop.spec_root
        fx["unsure"] = {str(spec): [
            row for row in fx.get("spec_commits") or ()
            if _is_a_fix(loop, spec, row[0])]}
        fx["spec_commits"] = []


def unsure(fx: dict, eid: str) -> str:
    """What the card of entry `eid` says of the commits on record as `unsure`
    that name it, empty where there are none."""
    said = []
    for key, rows in (fx.get("unsure") or {}).items():
        shas = [sha for sha, subject in rows if names_entry(subject, eid)]
        if shas:
            one = len(shas) == 1
            said.append(
                f"{_shas(shas)} in {Path(key).name}, which sessions share, "
                f"{'has' if one else 'have'} this entry's id in the subject and "
                f"{'stays' if one else 'stay'} there. Read whether "
                f"{'it is' if one else 'they are'} the fix, a part of it or "
                "another slice's work")
    return ". ".join(said)
