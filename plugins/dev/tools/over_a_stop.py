#!/usr/bin/env python3
"""What somebody else did in the run's repos: over a stop, and while it works.

A run stands stopped for hours, and people work in its checkouts meanwhile, on
the very branches that a session of the run's was stopped on. What they did
there is theirs, wherever the stop fell. No step can tell that by itself: each
finds a commit or an edit and takes it for its session's, or throws it away with
what that session is taken back for.

So it is told in one place, at three moments.

**As the run comes to work in a repo** (`clear`): before it cuts a phase's branch
or the docs' there, and as each pass of Delivery begins, which gates what is
checked out. No session of the run's is at work in it by then, so nothing that
is uncommitted there is the run's, and no branch but the base has a claim to be
checked out. That holds for a repo that a later phase is the first to take up, and
for what came in while the driver worked in another.

**Over a stop** (`look`), by one comparison, since a session may have been cut
short. A driver that ends takes down how it leaves each repo (`take_down`, `stood`
in state.json): the branch and the commit that are checked out, where the base
stands, and the tree with what is uncommitted in it. The next driver's first work
is to hold what it finds against that, before a session, a gate or an install
runs.

**While a phase's gate runs** (`in_a_gate`): no session is at work on the phase's
branch, so an edit that came in there is put aside before the one that fixes the
red, or as the driver stops there. The branch is the phase's, so a commit there is
too.

At the first two:

- **An edit** is put aside (put_aside.py), and the operator is told. What the
  stopped session had left uncommitted stays as it was, for that session.
- **A commit** stays where it was made, and goes out with the slice. Of a
  test-fixer's round that is still open it is no part: the round is counted from
  behind it, so that taking the round back leaves it (`fixer`).
- **A commit on a detached head**, which no branch has, gets one.
- **Another branch that is checked out** is somebody's own, and stays theirs: the
  one that the driver left checked out is again, so that no gate, push or session
  takes theirs for the slice's.
- **A base that somebody rewrote** has the run's record follow
  (history_rewrite.py), whether or not a ruling says so. A phase, a wrap-up or
  docs that are under way were cut from it as it was: while their branch holds a
  commit that somebody took off the base, the run stops, since the merge would
  bring that back. A test-fixer's open round is counted from the commit that took
  the place of the one it began behind.

**A driver that was killed took nothing down.** Then nobody can tell a session's
half-done work from an edit, and all of it is put aside. The session that is
taken up again is told where, since it knows its own (`told`). Whether a base was
rewritten is told by where the run last had it in hand (`base_left`).

A phase's own branch is looked at for an edit alone, and what is committed on it is
the phase's, and reviewed. With no session to go back to, its next writer is told
of what a dead round left there (`RunLoop._set_aside`), and the operator where the
phase merges with none. The wrap-up's is not looked at, which starts over and
knows its own, nor a repo that sessions share.
The fixes pass goes by `fixer` alone. Everything here takes the `RunLoop` it
works for as `loop`, and reaches the driver through its methods alone
(loop_errors.py says why). Stdlib only.
"""

import contextlib
from collections.abc import Iterable
from pathlib import Path

import history_rewrite
import put_aside
import slice_commits
from loop_errors import Bailout

STEP, FOUND, GATE = "stop", "found", "gate"     # of put_aside.STEPS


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
                **stands(loop, root),
                "base": loop.git("rev-parse", f"refs/heads/{base}", root=root)}
    return out


def stands(loop, root: Path) -> dict:
    """What is checked out in `root`, with what is uncommitted there."""
    return {"branch": loop._current_branch(root),
            "head": loop.git("rev-parse", "HEAD", root=root),
            "tree": loop._tree_now(root)}


def in_a_gate(loop, root: Path, stood: dict) -> None:
    """What came into a phase's checkout at `root` while its gate ran, which had
    begun on `stood` (`stands`), put aside before the session that fixes the red:
    nobody of the run's was at work there, and that session would commit it as
    its own. What a dead round had left there stays, as its next writer is told.

    The gate's own tests can have left it, and they do so round after round. So
    of new files alone, which an earlier gate had left there too, nobody is told
    once more: an event a round would hide the one over an edit."""
    now, before = loop._tree_now(root), len(loop.state.get("put_aside") or ())
    if not stood["tree"] or not now:
        return
    known = {path for row in loop.state.get("put_aside") or ()
             if (row["step"], row["repo"]) == (GATE, str(root))
             for path in row.get("new") or ()}
    _edits(loop, root, stood, loop._current_branch(root), GATE)
    for row in (loop.state.get("put_aside") or [])[before:]:
        new, alone = _new(loop, root, stood["tree"], now)
        row["new"] = sorted(new)
        if alone and known.issuperset(new):
            row["entry"] = put_aside.TESTS
            loop.log(f"[aside] {', '.join(row['new'])} in {root.name} was left "
                     "by an earlier gate too: the tests do that")
        loop._save_state()


@contextlib.contextmanager
def gate(loop, root: Path):
    """A phase's gate, or the measurement of its red, at `root`. A stop in the
    middle of it puts aside what came in (`in_a_gate`) before the driver takes
    down how it leaves the tree: the next one would find an edit there as this
    one had left it, and hand it to the phase's writer. Yields how the tree
    stood."""
    stood = stands(loop, root)
    try:
        yield stood
    except BaseException:
        with contextlib.suppress(Bailout, OSError):
            in_a_gate(loop, root, stood)
        raise


def _new(loop, root: Path, was: str, now: str) -> tuple[set[str], bool]:
    """What the tree `now` has and `was` has not, a new folder by its own name,
    and whether that is all that differs."""
    def differ(*how):
        return loop.git("diff-tree", "-r", "--no-renames", "--name-only", *how,
                        was, now, root=root).splitlines()
    new = set(differ("-t", "--diff-filter=A"))
    return ({path for path in new if path.rpartition("/")[0] not in new},
            not differ("--diff-filter=a"))


def clear(loop, roots: Iterable[Path] | None = None) -> None:
    """Each of the run's repos, or of `roots`, as the run comes to work in it:
    its base checked out and nothing uncommitted there, and where that base stands
    on record. A repo that sessions share is every session's, and is left."""
    for root in roots or [root for root, _ in loop._touched_roots()]:
        loop._assert_own_checkouts([root])
        if loop._works_in_worktree(root) or not (root / ".git").exists():
            continue
        on = loop._current_branch(root)
        put_aside.head(loop, FOUND, root)
        aside(loop, root, step=FOUND)
        _back(loop, root, on, loop._base_branch(root), "[aside]")
        slice_commits.leave_base(loop, root)
    put_aside.report(loop)


def look(loop) -> None:
    """A resume's first work in its repos. What it goes by is off the record as
    it begins: a driver killed in the middle of it leaves the next one with
    nothing to go by, and that one takes all it finds for somebody else's. What
    can stop the run comes before that."""
    was = loop.state.get("stood") or {}
    stood_at = _bases(loop, was)
    _brought_back(loop, stood_at)
    for root, base in _roots(loop):
        fixer(loop, root, loop._line(root, base), was.get(str(root)))
    loop.state.pop("stood", None)
    loop._save_state()
    for root, base in _roots(loop):
        stood, on = was.get(str(root)), loop._current_branch(root)
        if step := _own_step(loop, on):
            if step == "P" and (stood and stood["branch"] == on
                                or _writer_waits(loop, on)):
                _edits(loop, root, stood, on)
            continue
        put_aside.head(loop, STEP, root)
        _edits(loop, root, stood if a_rounds(loop, root) else None, on)
        _back(loop, root, on, _left_on(loop, root, base, stood, on), "[resume]")
    put_aside.report(loop)
    history_rewrite.over_a_stop(loop, stood_at)
    for root, base in _roots(loop):
        if not _open_rounds(loop, root):    # whose commits may be taken back
            slice_commits.leave_base(loop, root, base)


def _back(loop, root: Path, on: str, back: str, label: str) -> None:
    """The branch `back` checked out in `root`, where `on` is: somebody's own,
    which stays as it is."""
    if back != on:
        loop.git("checkout", back, root=root)
        loop.log(f"{label} {root.name} was on "
                 f"{'a detached head' if on == 'HEAD' else on}: {back} "
                 "checked out again")


def _writer_waits(loop, branch: str) -> bool:
    """Whether the phase on whose `branch` a repo stands has a code-writer's
    session to go back to."""
    pid = branch.removeprefix(f"phase/{loop.slice_num}-P")
    return bool((loop._pending_reattach("code-writer", pid) or {}).get("session"))


def _bases(loop, was: dict[str, dict]) -> dict[str, str]:
    """Where the base of each repo stood before the stop, {root: sha}. Of a
    driver that was killed there is where the run last had it in hand,
    `base_left`, or `base_seen` in a state that an older plugin wrote. The
    driver, or a session, may have rebased the base onto origin since, which
    takes nothing off it: so that commit is one to go by only where something of
    it is gone."""
    out, state = {}, loop.state
    left = {**{key: sha for key, (_, sha) in (
        state.get("base_seen") or {}).items()}, **(state.get("base_left") or {})}
    for root, base in _roots(loop):
        key = str(root)
        if key in was:
            out[key] = was[key]["base"]
        elif key in left and not loop._work_is_in(base, left[key], root) \
                and history_rewrite.took_out(loop, root, left[key], base):
            out[key] = left[key]
    return out


def _brought_back(loop, was: dict[str, str]) -> None:
    """Stops the run (`blocked`) where the branch of a step under way holds a
    commit that somebody took off its base over the stop, `was` where each base
    stood (`_bases`)."""
    state = loop.state
    steps = [f"P{pid}" for pid, ps in state["phases"].items()
             if ps.get("status") == "in_progress"]
    steps += ["wrap-up"] * (
        (state.get("wrap_up") or {"outcome": "none"}).get("outcome") is None)
    steps += ["docs"] * ((state.get("doc_phase") or {}).get("stage")
                         in ("writer", "landing"))
    for root, base in _roots(loop):
        at = was.get(str(root))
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


def _edits(loop, root: Path, stood: dict | None, on: str,
           step: str = STEP) -> None:
    """What is uncommitted in `root` and was not as the driver before this one
    ended, or as a gate began, put aside."""
    if not loop._worktree_dirty(root) or stood and as_left(loop, root, stood):
        return
    now, left = loop._tree_now(root), stood and stood["tree"]
    if left and now and [on, loop.git("rev-parse", "HEAD", root=root)] == [
            stood["branch"], stood["head"]] and left != loop.git(
                "rev-parse", "HEAD^{tree}", root=root):
        # beside what the session had left there
        put_aside.beside(loop, step, root, left, now)
    else:
        aside(loop, root, step=step, known=bool(left) and left == loop.git(
            "rev-parse", f"{stood['head']}^{{tree}}", root=root, check=False))


def a_rounds(loop, root: Path) -> bool:
    """Whether what the driver left uncommitted in `root` can be the run's: a
    session was open, or the driver had not seen to what one had left there, the
    docs' or a test-fixer's. Else an edit was there before the stop."""
    docs = loop.state.get("doc_phase") or {}
    return bool(
        (loop._reattach or {}).get("session")
        or docs.get("stage") in ("writer", "landing") and (
            loop._is_primary(root) or str(root) in (docs.get("watched") or ()))
        or any(loop._fixer_row(None, rec["round"])
               for rec in _open_rounds(loop, root)))


def _open_rounds(loop, root: Path) -> list[dict]:
    """The test-fixer's rounds in `root` that the driver has not ruled on."""
    return [rec for rec in loop.state.get("base_dispatches") or ()
            if isinstance(rec, dict) and "as" not in rec
            and not rec.get("settled")
            and (rec.get("role"), rec.get("repo")) == ("test-fixer", str(root))]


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


def aside(loop, root: Path, known: bool = False, step: str = STEP) -> None:
    """All that is uncommitted in `root` put aside, and the session that is
    taken up again told of it, unless it is `known` that none of it is its."""
    before = len(loop.state.get("put_aside") or ())
    put_aside.tree(loop, step, root)
    if not known and loop._reattach is not None:
        loop._reattach.setdefault("aside", []).extend(
            (loop.state.get("put_aside") or [])[before:])
        loop._save_state()


def fixer(loop, root: Path, line: str, stood: dict | None) -> None:
    """The test-fixer's round that a stop left open in `root`, on the branch
    `line`, counted from where it began, as the branch has that by now: from
    behind what somebody committed there since, where its session had committed
    nothing as it was stopped, and from the commit that took the place of a
    rewritten one. Taken back to the old one, the round would bring back what
    somebody took out of the history. Where nobody can say which commit that is,
    the run stops (`blocked`)."""
    for rec in _open_rounds(loop, root):
        began, r = rec["head_before"], rec["round"]
        if stood and stood["head"] == began:
            now = loop.git("rev-parse", f"refs/heads/{line}", root=root)
        elif loop._work_is_in(line, began, root) or (
                loop._ruled_fixer(r) is None
                and not loop._to_finish("test-fixer")):
            continue            # with no session, it begins where the branch is
        else:
            now = history_rewrite.became(loop, root, line, began)
        if now is None:
            raise Bailout("blocked", details=(
                f"{line} in {root} was rewritten over the stop, and round r{r} "
                f"of the test-fixer began behind {began[:12]}, which no commit "
                "there has the author, date and subject of. Taken back to that, "
                "the round would bring back what was taken out. In "
                f"{loop.state_path}, set the `head_before` of that round, in "
                "`base_dispatches`, to the commit that stands in its place, "
                "then resume."))
        if now != began:
            rec["head_before"] = now
            loop._save_state()
            loop.log(f"[test-fixer] r{r} in {root.name} is counted from "
                     f"{now[:12]}, where it had begun behind {began[:12]}: what "
                     "came in below is no part of the round")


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
