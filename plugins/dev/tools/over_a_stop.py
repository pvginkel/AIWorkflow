#!/usr/bin/env python3
"""What came into the run's repos while it stood stopped.

A run stands stopped for hours, and people work in its checkouts meanwhile, on
the very branches that a session of the run's was stopped on. What they did
there is theirs, wherever the stop fell. No step can tell that by itself: each
finds a commit or an edit and takes it for its session's, or throws it away with
what that session is taken back for.

So it is told in one place, by one comparison. A driver that ends takes down how
it leaves each repo (`take_down`, `stood` in state.json): the branch and the
commit that are checked out, where the base stands, and the tree with what is
uncommitted in it. The next driver's first work is to hold what it finds against
that (`look`), before a session, a gate or an install runs:

- **An edit** is put aside (put_aside.py), and the operator is told. What the
  stopped session had left uncommitted stays as it was, for that session.
- **A commit** stays where it was made, and goes out with the slice. Of a
  test-fixer's round that is still open it is no part: the round is counted from
  behind it, so that taking the round back leaves it.
- **A commit on a detached head**, which no branch has, gets one.
- **Another branch that is checked out** is somebody's own, and stays theirs: the
  one that the driver left checked out is again, so that no gate, push or session
  takes theirs for the slice's.
- **A base that somebody rewrote** has the run's record follow
  (history_rewrite.py), whether or not a ruling says so. A phase, a wrap-up or
  docs that are under way were cut from it as it was: while their branch holds a
  commit that somebody took off the base, the run stops, since the merge would
  bring that back.

**A driver that was killed took nothing down.** Then nobody can tell a session's
half-done work from an edit, and all of it is put aside. The session that is
taken up again is told where, since it knows its own (`told`).

A phase's own branch is looked at for an edit alone, and not after a kill: its
next writer is told of what a dead round left there (`RunLoop._set_aside`), and
what is committed on it is the phase's, and reviewed. The wrap-up's is not, which
starts over and knows its own, nor a repo that sessions share.
The fixes pass goes by `fixer` alone. Everything here takes the `RunLoop` it
works for as `loop`, and reaches the driver through its methods alone
(loop_errors.py says why). Stdlib only.
"""

import contextlib
from pathlib import Path

import history_rewrite
import put_aside
import slice_commits
from loop_errors import Bailout

STEP = "stop"       # of put_aside.STEPS


def _roots(loop) -> list[tuple[Path, str]]:
    return [(root, base) for root, base in loop._touched_roots()
            if not loop._is_shared(root) and (root / ".git").exists()]


def _own_step(loop, branch: str) -> str | None:
    """`P` for a phase's branch and `wrap-up` for that one's, which see to their
    own, None for any other."""
    mine = f"phase/{loop.slice_num}-"
    return next((step for step in ("P", "wrap-up")
                 if branch.startswith(mine + step)), None)


def take_down(loop) -> dict[str, dict]:
    """How the driver leaves each repo, as it ends. One it cannot read is left
    out, and so is known by nobody. Never a failure: it may not mask the exit."""
    out = {}
    for root, base in _roots(loop):
        with contextlib.suppress(Bailout, OSError):
            out[str(root)] = {
                "branch": loop._current_branch(root),
                "head": loop.git("rev-parse", "HEAD", root=root),
                "base": loop.git("rev-parse", f"refs/heads/{base}", root=root),
                "tree": loop._tree_now(root)}
    return out


def look(loop) -> None:
    """A resume's first work in its repos. What it goes by is off the record as
    it begins: a driver killed in the middle of it leaves the next one with
    nothing to go by, and that one takes all it finds for somebody else's."""
    _brought_back(loop, loop.state.get("stood") or {})
    was = loop.state.pop("stood", None)
    loop._save_state()
    for root, base in _roots(loop):
        stood, on = (was or {}).get(str(root)), loop._current_branch(root)
        if step := _own_step(loop, on):
            if step == "P" and stood and stood["branch"] == on:
                _edits(loop, root, stood, on)
            continue
        _name_head(loop, root, on)
        _edits(loop, root, stood, on)
        back = _left_on(loop, root, base, stood, on)
        if back != on:
            loop.git("checkout", back, root=root)
            loop.log(f"[resume] {root.name} was on "
                     f"{'a detached head' if on == 'HEAD' else on}: {back} "
                     "checked out again")
        fixer(loop, root, stood)
    put_aside.report(loop)
    history_rewrite.over_a_stop(loop, {
        key: at["base"] for key, at in (was or {}).items()})


def _brought_back(loop, was: dict[str, dict]) -> None:
    """Stops the run (`blocked`) where the branch of a step under way holds a
    commit that somebody took off its base over the stop. `was` stays on record
    until that is put right."""
    state = loop.state
    steps = [f"P{pid}" for pid, ps in state["phases"].items()
             if ps.get("status") == "in_progress"]
    steps += ["wrap-up"] * (
        (state.get("wrap_up") or {"outcome": "none"}).get("outcome") is None)
    steps += ["docs"] * ((state.get("doc_phase") or {}).get("stage")
                         in ("writer", "landing"))
    for root, base in _roots(loop):
        at = (was.get(str(root)) or {}).get("base")
        gone = set(history_rewrite.lost(loop, root, at, base)) if at else set()
        for step in steps if gone else ():
            branch = f"phase/{loop.slice_num}-{step}"
            if not loop.git("branch", "--list", branch, root=root):
                continue
            back = [sha for sha in loop.git(
                "rev-list", f"{base}..{branch}", root=root).split()
                if sha in gone]
            if back:
                raise Bailout("blocked", phase=(
                    step[1:] if step.startswith("P") else None), details=(
                    f"{base} in {root} was rewritten over the stop, and "
                    f"{branch}, cut from it before, still holds "
                    f"{len(back)} commit(s) that are not on it any more: "
                    + ", ".join(sha[:12] for sha in back[:5])
                    + ". Its merge would bring them back. Take the "
                    f"branch along (`git rebase --onto {base} {at[:12]} "
                    f"{branch}` there), then resume."))


def _left_on(loop, root: Path, base: str, stood: dict | None, on: str) -> str:
    """The branch the run works on in `root`: the one its last driver left
    checked out, and where nobody knows that, the one that is there if it is one
    of the run's, else the base."""
    if stood and stood["branch"] == on:
        return on       # as the driver left it, whatever it is
    for branch in ((stood or {}).get("branch"), on):
        if branch and (branch == base or branch.startswith(
                f"phase/{loop.slice_num}-")) and loop.git(
                    "branch", "--list", branch, root=root):
            return branch
    return base


def _name_head(loop, root: Path, on: str) -> None:
    """A branch for what was committed on a detached head and is on none: the
    next checkout leaves it to the reflog."""
    loose = loop.git("rev-list", "--reverse", "HEAD", "--not", "--branches",
                     "--remotes", root=root, check=False).split() \
        if on == "HEAD" else ()
    if loose:
        put_aside.keep(loop, STEP, root, loose, "HEAD")


def _edits(loop, root: Path, stood: dict | None, on: str) -> None:
    """What is uncommitted in `root` and was not as the driver before this one
    ended, put aside."""
    if not loop._worktree_dirty(root) or stood and as_left(loop, root, stood):
        return
    now, left = loop._tree_now(root), stood and stood["tree"]
    if left and now and [on, loop.git("rev-parse", "HEAD", root=root)] == [
            stood["branch"], stood["head"]] and left != loop.git(
                "rev-parse", "HEAD^{tree}", root=root):
        # beside what the session had left there
        put_aside.beside(loop, STEP, root, left, now)
    else:
        aside(loop, root, known=bool(left) and left == loop.git(
            "rev-parse", f"{stood['head']}^{{tree}}", root=root, check=False))


def as_left(loop, root: Path, stood: dict) -> bool:
    """Whether what is uncommitted in `root` is what the driver before this one
    left there, also under a commit that somebody made beside it on that
    branch."""
    now, left = loop._tree_now(root), stood["tree"]
    if not left or not now or loop._current_branch(root) != stood["branch"]:
        return False
    return now == left or loop.git(
        "rev-parse", "HEAD", root=root) != stood["head"] \
        and slice_commits.lines(loop, root, "HEAD", now) \
        == slice_commits.lines(loop, root, stood["head"], left)


def aside(loop, root: Path, known: bool = False) -> None:
    """All that is uncommitted in `root` put aside, and the session that is
    taken up again told of it, unless it is `known` that none of it is its."""
    before = len(loop.state.get("put_aside") or ())
    put_aside.tree(loop, STEP, root)
    if not known and loop._reattach is not None:
        loop._reattach.setdefault("aside", []).extend(
            (loop.state.get("put_aside") or [])[before:])
        loop._save_state()


def fixer(loop, root: Path, stood: dict | None) -> None:
    """The test-fixer's round that a stop left open in `root` counted from
    behind what somebody committed there since: its session had committed
    nothing as it was stopped."""
    for rec in loop.state.get("base_dispatches") or () if stood else ():
        if not isinstance(rec, dict) or "as" in rec \
                or (rec.get("role"), rec.get("repo"), rec.get("head_before")) \
                != ("test-fixer", str(root), stood["head"]):
            continue
        head = loop.git("rev-parse", "HEAD", root=root)
        if head != stood["head"]:       # added to, or rewritten: by a person
            rec["head_before"] = head
            loop._save_state()
            loop.log(f"[test-fixer] r{rec['round']} was stopped before it "
                     f"committed anything in {root.name}: what stands there "
                     "by now is no part of the round")


def told(record: dict) -> str:
    """What the session of the in-flight `record` is told of what was put aside
    before it is taken up again, empty where its tree is as it left it."""
    return "".join(
        f"\n- `{row['repo']}`: " + ", and ".join(
            [*([] if row.get("empty") else
               [f"`{row['patch']}`, which `git apply` takes"]),
             *([f"the {row['files']} new file(s) in `{row['untracked']}`"]
               if row.get("untracked") else []),
             *([f"`{row['staged']}`, what was staged and then edited over"]
               if row.get("staged") else [])])
        for row in record.get("aside") or () if row.get("patch"))
