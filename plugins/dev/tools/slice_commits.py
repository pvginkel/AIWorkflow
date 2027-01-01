#!/usr/bin/env python3
"""Which commits are the slice's, and which pushes took them out.

The driver asks both all along a run: is a commit a fix that somebody made for
a red build, is it another session's in a shared repo, did it come in with
origin, was it pushed and by whom. Each is answered here once.

**A commit is known by its author, the second it was made in and its subject**
(`same`), which a rebase, a cherry-pick and an amend keep, and never by its sha
or by what it changes alone: the driver rebases a base onto a moved origin, a
session and a person do too, and a neighbouring line that origin changed gives
the same commit another patch. One whose message somebody rewrote is another
commit here.

**The slice's own are those the run has on record** (`own`): what its phases
landed, what they committed outside their Targets, what its other sessions
reported. A session can leave one out of its verdict, and a person commits by
hand. In a repo no other session shares, the driver finds those itself as each
phase merges (`find`), by what came into the base that is on no record and that
origin did not bring. In a shared repo, the spec repo among them, other
sessions' commits come the whole time, and a verdict is all there is to go by.

**What was pushed from here is in git's own log of origin's branch** (`pushes`):
each push out of a checkout is a line of it, whoever made it. What came there by
a fetch was pushed elsewhere, and is origin's: `brought` tells what of a base
that is, over a stretch of its history.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import NamedTuple


class Commit(NamedTuple):
    sha: str
    subject: str
    stamp: str      # its author and when, which a rebase and an amend keep


def log(loop, root: Path, *what: str) -> list[Commit]:
    """The commits `git log` lists for `what`, the oldest first."""
    out = loop.git("log", "--reverse", "--format=%H%x1f%s%x1f%ae %at", *what,
                   root=root, check=False)
    return [Commit(*line.split("\x1f")) for line in out.splitlines()
            if line.count("\x1f") == 2]


# How a commit is known again after a rewrite, the surest first. The first two
# hold anywhere, and the others on a branch of the run's own alone: somebody
# else's commit can have the subject of one of ours.
SURE = (lambda c: c.sha, lambda c: (c.stamp, c.subject))
LIKELY = (lambda c: c.stamp, lambda c: c.subject)


def match(old: list[Commit], new: list[Commit], keys) -> dict[str, Commit]:
    """{old sha: what it is now} for the commits a rewrite left, by the first of
    `keys` under which each finds one that no other has taken. One that went
    maps to nothing."""
    out: dict[str, Commit] = {}
    free = list(new)
    for key in keys:
        for was in old:
            if was.sha in out:
                continue
            now = next((c for c in free if key(c) == key(was)), None)
            if now is not None:
                free.remove(now)
                out[was.sha] = now
    return out


def same(loop, root: Path, old: Iterable[str], new: Iterable[str]) -> set[str]:
    """Those of the commits `new` that are one of `old`, whatever sha a rewrite
    gave it. Two on one line of history are two commits, however alike."""
    old, new = set(old), list(new)
    found = old.intersection(new)
    gone, rest = old - found, [sha for sha in new if sha not in found]
    if not gone or not rest:
        return found
    was, now = (log(loop, root, "--no-walk", "--ignore-missing", *shas)
                for shas in (sorted(gone), rest))
    return found | {
        c.sha for sha, c in match(was, now, SURE[1:]).items()
        if not any(loop.git_ok("merge-base", "--is-ancestor", one, other,
                               root=root)
                   for one, other in ((sha, c.sha), (c.sha, sha)))}


def stands(loop, root: Path, sha: str, tree: str) -> bool | None:
    """Whether what the commit `sha` changed is in `tree`, by laying the change
    on it once more: True where that changes nothing, and False where it brings
    the whole of it back, so that nothing of it is there. None where it brings a
    part, or does not go on: somebody has changed some of it since. A commit's
    name says none of this: one that was reverted is on its branch still, and
    one whose change origin had already is on none."""
    if loop.git("rev-list", "--count", "--no-walk", "--max-parents=1",
                "--min-parents=1", sha, root=root, check=False) != "1":
        return True             # a merge, or a commit with nothing before it
    code, out = loop._git_attempt(
        "merge-tree", "--write-tree", "--no-messages",
        f"--merge-base={sha}^", tree, sha, root=root)
    if code == 0 and out == loop.git("rev-parse", f"{tree}^{{tree}}", root=root):
        return True
    return False if code == 0 and lines(loop, root, tree, out) == lines(
        loop, root, f"{sha}^", sha) else None


def lines(loop, root: Path, was: str, now: str) -> list[str]:
    """The lines that differ between two trees, whatever stands around them."""
    return [line for line in loop.git(
        "diff", "-U0", "--binary", "--no-ext-diff", "--no-renames", was, now,
        root=root
    ).splitlines() if not line.startswith(("@@", "index "))]


def files(loop, root: Path, sha: str) -> list[str]:
    """The files that the commit `sha` changed."""
    return [name for name in loop.git(
        "show", "--name-only", "--no-renames", "--format=", "-z", sha,
        root=root, check=False).split("\0") if name]


def changed_in(loop, root: Path, sha: str, *what: str) -> list[Commit]:
    """The commits of `what`, the oldest first, that touch a file which `sha`
    changed."""
    names = files(loop, root, sha)
    return log(loop, root, *what, "--", *names) if names else []


# -- the record ----------------------------------------------------------------

class Made(NamedTuple):
    """What a merged phase made in one repo: the range it landed there, or one
    commit outside its Target. `found` is one that no verdict names (`find`)."""
    phase: str
    root: Path
    base: str
    head: str
    origin: str | None = None       # origin's commit its branch merged
    found: bool = False


def made(loop, pids: Iterable[str] | None = None) -> list[Made]:
    """What the merged phases made, of `pids` where that is given, in the order
    they merged: each one's commits outside its Target, then what it landed. An
    entry of a verdict that names no commit the repo has is none."""
    out = []
    for pid, ps in loop.state["phases"].items():
        if ps.get("status") != "merged" or (
                pids is not None and pid not in pids):
            continue
        for entry in ps.get("outside_commits") or ():
            at = loop._reported_commit(entry)
            if not isinstance(at, str):
                out.append(Made(pid, Path(at[0]), at[1], at[2],
                                found=bool(entry.get("unreported"))))
        at = ps.get("landed")
        if isinstance(at, dict) and at.get("root") and at.get("base") \
                and at.get("head"):
            out.append(Made(pid, Path(at["root"]), at["base"], at["head"],
                            at.get("origin")))
    return out


def shas(loop, root: Path, ranges: Iterable[Made]) -> set[str]:
    """The commits of those of `ranges` that are in `root`, without what one
    merged of origin's."""
    here, out = Path(root).resolve(), set()
    for at in ranges:
        if at.root.resolve() == here:
            out.update(loop.git(
                "rev-list", at.head, f"^{at.base}",
                *([f"^{at.origin}"] if at.origin else []),
                root=root, check=False).split())
    return out


def own(loop, root: Path, found: bool = True) -> set[str]:
    """The slice's commits in `root` on record, by the shas they have there:
    what its phases made, what its other sessions reported, and the empty ones
    the driver has a red commit built again by. Without `found`, those that no
    session reported are left out: a person may have made them. While the fixes
    pass delivers, the pass's alone."""
    if loop._pass_repos is not None:
        return {sha for sha, _ in loop._pass_repos[str(root)]["commits"]}
    return _of_the_run(loop, root, found)


def _of_the_run(loop, root: Path, found: bool = True) -> set[str]:
    """`own`, also while the fixes pass delivers."""
    here = Path(root).resolve()
    out = shas(loop, root, [at for at in made(loop) if found or not at.found])
    docs = loop.state.get("doc_phase") or {}
    delivered = loop.state.get("delivery") or {}
    reported = [(c.repo, c.sha) for _, _, by in loop._own_commits(
        loop._landed()[0]) for c in by] + [
        (c["repo"], c["sha"]) for ran in (docs, *docs.get("earlier", ()))
        for c in ran.get("commits") or ()] + [
        (row["repo"], row["again"]) for rnd in delivered.get("rounds") or ()
        for row in rnd["pushes"] if "again" in row]
    return out | {sha for repo, sha in reported
                  if repo and Path(repo).resolve() == here}


def mine(loop, root: Path, among: Iterable[str], found: bool = True
         ) -> set[str]:
    """Those of the commits `among` that are the slice's (`own`), as they
    are named now."""
    among = list(among)
    return same(loop, root, own(loop, root, found), among) if among else set()


# -- the pushes ----------------------------------------------------------------

class Push(NamedTuple):
    before: str | None      # what origin's branch held, None for a new branch
    commit: str


def _began(loop) -> float:
    """When the run began, 0 where its state does not say."""
    try:
        return datetime.fromisoformat(loop.state["created_at"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return 0


def pushes(loop, root: Path, base: str, since: str | None = None
           ) -> list[Push]:
    """The pushes made to origin's `base` out of this checkout since the slice
    has something there, or since the commit `since`, the first one first,
    whoever made them. What a clone elsewhere pushed is not among them, nor a
    push to a bare URL, of which git keeps no line. The log goes back over
    every slice before this one: it is read down to the first commit that the
    slice's stands on, or, where no phase made anything there, to when the run
    began."""
    rows = [line.split("\x1f") for line in loop.git(
        "log", "-g", "--date=unix", "--format=%H%x1f%gd%x1f%gs",
        f"refs/remotes/origin/{base}", root=root, check=False).splitlines()
        if line.count("\x1f") == 2]
    start, began, out = since or loop._slice_start(root), _began(loop), []
    for n, (sha, at, how) in enumerate(rows):
        if loop.git_ok("merge-base", "--is-ancestor", sha, start, root=root) \
                if start else float(at.rpartition("{")[2].rstrip("}")) < began:
            break
        if how == "update by push":
            out.append(Push(rows[n + 1][0] if n + 1 < len(rows) else None,
                            sha))
    return out[::-1]


def carried(loop, root: Path, push: Push) -> list[str]:
    """The commits a push took to origin, merges among them."""
    return loop.git("rev-list", push.commit,
                    *([f"^{push.before}"] if push.before else []), root=root,
                    check=False).split()


def sent(loop, root: Path, base: str, since: str | None = None) -> set[str]:
    """Every commit that a push out of this checkout took to origin's `base`
    since the run began, or since the commit `since`."""
    return {sha for push in pushes(loop, root, base, since)
            for sha in carried(loop, root, push)}


def beyond(loop, root: Path, base: str, known: Iterable[str]) -> Push | None:
    """The slice's commits that origin's `base` holds and none of the pushes
    `known`, by their commits, carried, as one push of whoever made it: out of
    another clone, since this one's log has no line for it. A fix that the
    operator puts on origin alone goes out so."""
    ref, start = f"refs/remotes/origin/{base}", loop._slice_start(root)
    if start is None or not loop.git_ok("rev-parse", "--verify", "--quiet",
                                        ref, root=root):
        return None
    there = loop.git("rev-list", ref, f"^{start}", *(f"^{sha}" for sha in known),
                     root=root, check=False).split()
    ours = mine(loop, root, there)
    out = [sha for sha in there if sha in ours]
    return Push(loop.git("rev-parse", f"{out[-1]}^", root=root), out[0]) \
        if out else None


# -- what origin brought --------------------------------------------------------

def brought(loop, root: Path, was: str, now: str) -> list[tuple[str, str]]:
    """What came into the base of `root` from origin between its commits `was`
    and `now`, whoever took it in, as pairs of commits that differ by it, the
    oldest first: what others made. What of the slice's is on origin by then is
    not among it, by the run's record and, where no other session works in the
    checkout, by what the run pushed out of that. Empty where the run has no base
    there, or that none on origin. ValueError where git cannot say, and where
    one merge on origin holds commits of both."""
    here = Path(root).resolve()
    base = next((base for key, base in (loop.state.get("bases") or {}).items()
                 if Path(key).resolve() == here), None)
    ref = f"refs/remotes/origin/{base}"
    if base is None or not loop.git_ok("rev-parse", "--verify", "--quiet", ref,
                                       root=root):
        return []
    return brought_by(loop, root, ref, was, now,
                      lambda new: _known(loop, root, base, was, new))


def brought_by(loop, root: Path, ref: str, was: str, now: str,
               mine: Callable[[list[str]], set[str]]) -> list[tuple[str, str]]:
    """`brought`, by `ref`, origin's branch, and by `mine`, which gives those of
    some commits of that branch that are the slice's."""
    fork = loop.git("merge-base", ref, now, root=root, check=False)
    start = fork and loop.git("merge-base", was, fork, root=root, check=False)
    if not start:
        raise ValueError(f"git finds no commit that {was[:12]}, {now[:12]} "
                         f"and {ref.removeprefix('refs/remotes/')} have in "
                         "common")
    new = loop.git("rev-list", fork, f"^{was}", root=root).split()
    ours = mine(new)
    if ours:
        return _others(loop, root, was, fork, ours)
    return [(start, fork)] if new else []


def _known(loop, root: Path, base: str, was: str, among: list[str]
           ) -> set[str]:
    """Those of the commits `among`, which origin's `base` has over `was`, that
    are the slice's."""
    if not among:
        return set()
    its = _of_the_run(loop, root).union(
        sha for key, info in (loop._pass_repos or {}).items()
        if Path(key).resolve() == Path(root).resolve()
        for sha, _ in info["commits"])
    ours = same(loop, root, its, among)
    return ours if loop._is_shared(root) else ours | _went_out(
        loop, root, base, was, set(among) - ours)


def _went_out(loop, root: Path, base: str, was: str, among: set[str]
              ) -> set[str]:
    """Those of the commits `among`, on no record of the slice's, that are its
    own by having been pushed out of this checkout since `was`. While the run
    works nobody else pushes from here. Once it is over the next slice does, so
    in the fixes pass they are those that the base held as the run left it
    (`base_left`), and those that Delivery's rounds pushed, an earlier pass's
    among them. A record without `base_left` tells none of it apart."""
    pushed = sent(loop, root, base, since=was) & among
    here = Path(root).resolve()
    left = next((sha for key, sha in (loop.state.get("base_left") or {}).items()
                 if Path(key).resolve() == here), None)
    if not pushed or left is None or loop._pass_repos is None:
        return pushed
    held = set(loop.git("rev-list", left, f"^{was}", root=root).split())
    for rnd in (loop.state.get("delivery") or {}).get("rounds") or ():
        for row in rnd["pushes"]:
            if row["pushed"] and Path(row["repo"]).resolve() == here:
                held.update(carried(loop, root, Push(row["from"], row["commit"])))
    return same(loop, root, held, pushed)


def _others(loop, root: Path, was: str, fork: str, ours: set[str]
            ) -> list[tuple[str, str]]:
    """`brought` where origin has commits of the slice's too, `ours`: along the
    line that origin's branch went, each stretch that others made."""
    out: list[tuple[str, str]] = []
    for line in loop.git("rev-list", "--first-parent", "--reverse", "--parents",
                         fork, f"^{was}", root=root).splitlines():
        sha, parent = line.split()[:2]
        new = set(loop.git("rev-list", "--no-merges", sha, f"^{parent}",
                           f"^{was}", root=root).split()) or {sha}
        if new <= ours:
            continue
        if new & ours:
            raise ValueError(f"the merge {sha[:12]} on origin holds commits of "
                             "the slice's and of others alike")
        if out and out[-1][1] == parent:
            out[-1] = (out[-1][0], sha)
        else:
            out.append((parent, sha))
    return out


# -- the commits nobody reported -----------------------------------------------

def _watched(loop, root: Path) -> bool:
    return not (loop._is_spec_root(root) or loop._is_shared(root))


def watch(loop, roots: Iterable[Path]) -> None:
    """Where the base of each repo of the slice's stands, on record as the run
    first sees it (`base_seen` in state.json): what comes into it from then on
    is held against the run's record (`find`)."""
    seen = loop.state.setdefault("base_seen", {})
    for root in roots:
        if str(root) in seen or not _watched(loop, root):
            continue
        base = loop.state.get("bases", {}).get(str(root))
        if base is None and no_base(
                loop, root, base := loop._current_branch(root)):
            continue                    # `_base_branch` says so
        seen[str(root)] = [base, loop.git(
            "rev-parse", f"refs/heads/{base}", root=root)]
        loop._save_state()


def leave_base(loop, root: Path, base: str | None = None) -> None:
    """Where the base of `root` stands as the run last had it in hand, on record
    (`base_left` in state.json) as the run comes to work there and as something
    lands there. After a kill a base is held against that (over_a_stop.py): a
    branch is cut from it as it stands here. It is a mark beside `base_seen`,
    which stays where the last phase left it: `find` tells by that one what came
    in since. A fixes pass works on a branch of its own and has none."""
    if loop._pass_repos is not None or not _watched(loop, root):
        return
    left, key = loop.state.setdefault("base_left", {}), str(root)
    now = loop.git("rev-parse", "--verify", "--quiet",
                   f"refs/heads/{base or loop._base_branch(root)}", root=root,
                   check=False)
    if now and left.get(key) != now:
        left[key] = now
        loop._save_state()


def seen_base(loop, root: Path) -> str | None:
    """The branch that `root` stood on as the run first saw it (`watch`): its
    base, whatever somebody has checked out there since."""
    here = Path(root).resolve()
    return next((base for key, (base, _) in (
        loop.state.get("base_seen") or {}).items()
        if Path(key).resolve() == here), None)


def no_base(loop, root: Path, branch: str) -> str | None:
    """Why `branch`, which `root` stands on, is no base for the run, None where
    it is one. A branch with no upstream is somebody's own, and preflight refuses
    it at the run's start by the same test. A repo with no remote has none for any
    branch, and is no such case."""
    if branch == "HEAD":
        return "no branch is checked out there"
    if branch.startswith("phase/"):
        return f"{branch} is checked out there, a phase branch"
    if not loop.git("remote", root=root) or loop.git_ok(
            "rev-parse", "--abbrev-ref", "--symbolic-full-name",
            f"{branch}@{{u}}", root=root):
        return None
    return f"{branch} is checked out there, which has no upstream"


def came(loop, root: Path, base: str, was: str) -> list[str]:
    """The commits `base` holds that it did not at `was`, the oldest first,
    without its merges and without those that origin brought, but for one of the
    slice's that somebody put there out of another clone."""
    fork = loop.git("merge-base", was, base, root=root, check=False)
    if not fork:
        return []
    new = loop.git("rev-list", "--reverse", "--no-merges", f"{fork}..{base}",
                   root=root).split()
    tip = loop.git("rev-parse", "--verify", "--quiet",
                   f"refs/remotes/origin/{base}", root=root, check=False)
    if tip:
        here = sent(loop, root, base).union(loop.git(
            "rev-list", base, f"^{tip}", root=root).split())
        here |= mine(loop, root, [sha for sha in new if sha not in here])
        new = [sha for sha in new if sha in here]
    before = same(loop, root, loop.git(
        "rev-list", f"{fork}..{was}", root=root).split(), new)
    return [sha for sha in new if sha not in before]


def unnamed(loop, root: Path, base: str, was: str) -> list[str]:
    """Those of them that no record of the run has: a session left one out of its
    verdict, somebody made it by hand, or it is what a rewrite made of commits
    that the record had (history_rewrite.py)."""
    new = came(loop, root, base, was)
    ours = mine(loop, root, new)
    return [sha for sha in new if sha not in ours]


def find(loop, pid: str, ps: dict) -> None:
    """Phase `pid` has merged: what came into the base of each repo of the
    slice's since the driver last looked, and that no record of the run has, on
    the phase's own as `outside_commits` with `unreported`. Its writer left it
    out of the verdict, or somebody made it by hand. Either way it goes out
    with the slice, so the review and the docs are handed it (AIWF-342)."""
    seen = loop.state.get("base_seen") or {}
    for key, (base, was) in list(seen.items()):
        root = Path(key)
        leave_base(loop, root, base)
        now = loop.git("rev-parse", "--verify", "--quiet", f"refs/heads/{base}",
                       root=root, check=False)
        if not now or now == was:
            continue
        for sha in unnamed(loop, root, base, was):
            ps.setdefault("outside_commits", []).append(
                {"repo": key, "sha": sha, "unreported": True})
            loop.log(f"[P{pid}] {sha[:12]} came into {base} in {root.name} and "
                     "no session of the run reported it: it goes on the "
                     "phase's record")
        seen[key] = [base, now]
    loop._save_state()
