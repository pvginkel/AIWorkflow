#!/usr/bin/env python3
"""The project's checks before a push: the range each reads, the stop on one that holds the push,
a hit that an answer let out, a commit that somebody took off origin, and a repo that no check
reads. Which checks a push has, check_table.py says.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from pathlib import Path

import check_table
import project_config
import slice_commits
from close_out_store import ReportError, _read_store
from delivery_commands import _command, _exited
from delivery_record import _record, _rounds
from delivery_repos import _ends, _going, _unpushed
from delivery_road import Road
from loop_errors import Bailout
from project_command import tail as _tail


def _range(ends: tuple[str | None, str]) -> str:
    return f"{ends[0] or ''}..{ends[1]}"


def _as_read(loop, root: Path, base: str, stood: dict[str, str],
             read: dict[str, str]) -> bool:
    """Whether a push of `root` now would carry what this pass gated, the commit
    it `stood` at, and the very range its checks `read`. Origin's end counts as
    much as the base's: where somebody took a commit off origin's branch since,
    the same commit carries more than was read."""
    ends = _ends(loop, root, base)
    return ends[1] == stood.get(str(root)) and _range(ends) == read.get(
        str(root))


def _checks(loop, rnd: dict, road: Road) -> dict[str, str]:
    """The project's checks (check_table.py), on every repo a push is owed in,
    over the range it would carry; one that passed on that range in this round
    is not run again. The first that exits other than 0 holds the push and stops
    the run (`delivery_hold`): what it found may be in a commit, and the driver
    takes no commit out of merged history. Returned is the range that was read
    in each repo, where no check is named too: nothing else goes out
    (`_as_read`)."""
    check_table.taken_up(loop)
    read: dict[str, str] = {}
    for root, base in _going(loop):
        if str(root) not in rnd.get("only", (str(root),)):
            continue
        _taken_off(loop, root, base)
        ends = _ends(loop, root, base)
        over = _range(ends)
        before = check_table.before(loop, root)
        if not before:
            _say_unread(loop, rnd, root)
        for n, cmd in enumerate(before, 1):
            ran = next((c for c in rnd["checks"]
                        if (c["repo"], c["cmd"], c["range"], c["exit"])
                        == (str(root), cmd, over, 0)), None)
            if ran is None:
                loop._halt_point(f"before the check of {root.name}'s push")
                ran = _command(loop, rnd, root, base, ends, f"before-{n}", cmd)
                rnd["checks"].append({"repo": str(root), "range": over, **ran})
                loop._save_state()
                if ran["exit"] != 0:
                    road.hold(loop, root, base, ran, over)
            # of one on record too: a stop can fall between the two
            _let_out(loop, root, ran, ends[1])
        read[str(root)] = over
    return read


def _taken_off(loop, root: Path, base: str) -> None:
    """Stop the run where a push of `root` would give origin's `base` a commit
    that it had once and has no more: somebody took it off there, by a forced
    push or with the branch, and that can be for what is in it, which no check
    has to know. Known by git's own log of origin's branch, and as any commit
    is, since the driver's take of what origin went on to gives it another
    sha."""
    line, (tip, _) = loop._line(root, base), _ends(loop, root, base)
    if tip is None:
        return
    code, there = loop._git_attempt("ls-remote", "origin", f"refs/heads/{base}",
                                    root=root)
    if code == 0 and not there.strip():
        raise Bailout("blocked", details=(
            f"origin has no {base} in {root} any more, and it stood at "
            f"{tip[:12]} there. This push would make it anew, with all it held. "
            "Put the branch back on origin where it is to be there, then "
            "resume."))
    had = list(dict.fromkeys(loop.git(
        "log", "-g", "--format=%H", f"refs/remotes/origin/{base}", root=root,
        check=False).split()))
    off = loop.git("rev-list", "--no-merges", "--ignore-missing", *had,
                   f"^{tip}", root=root, check=False).split() if had else []
    if not off:
        return
    # rebased on origin, it is there still
    here = {sha for old in had for sha in loop.git(
        "rev-list", "--no-merges", tip, f"^{old}", root=root,
        check=False).split()}
    off = set(off) - {
        sha for sha in off if slice_commits.same(loop, root, [sha], here)}
    back = slice_commits.same(loop, root, off, _unpushed(loop, root, base))
    if back:
        raise Bailout("blocked", details=(
            f"origin's {base} in {root} had {len(back)} commit(s) that somebody "
            f"has taken off it since. {line} here still has them, so this push "
            "would put them back:\n"
            + "\n".join(f"- {c.sha[:12]} {c.subject}" for c in slice_commits.log(
                loop, root, "--no-walk=sorted", *sorted(back)))
            + "\nWhether they go out again is for whoever took them off to say. "
            f"Take them off {line} (`git rebase --onto`), or push them by hand "
            "where they are to go out, then resume."))


def _say_unread(loop, rnd: dict, root: Path) -> None:
    """The log's line on a push that no check of the project's reads, once a
    round, whoever makes it: the dispatch has its own (`told`)."""
    why, said = check_table.unread(loop, root), rnd.setdefault("unread", [])
    if why and str(root) not in said and loop._push_on():
        said.append(str(root))
        loop._save_state()
        loop.log(f"[delivery] no check of the project's reads {root}'s push: "
                 f"{why}")


# How a check says that an answer to an earlier stop let a hit of it out
# (docs/project-contract.md § Delivery).
LET_OUT = "ACCEPTED"
# By which the entry comes to the operator (close_out_routes.py's table): nothing
# else would show an answer that is not theirs.
LET_OUT_LABELS = {"trigger": "fault", "impact": "severe", "signal": "silent"}


def _let_out(loop, root: Path, ran: dict, head: str) -> None:
    """The hits that a check passed on an answer, entered for the operator in
    the close-out report, each once: the answer is read by the check and by
    nobody else, and one that is not theirs would let a secret out with no word
    of it anywhere they look."""
    try:
        text = Path(ran["log"]).read_text(errors="replace")
    except OSError:
        return
    said = _record(loop).setdefault("let_through", {}).setdefault(
        str(root), [])
    new = [line for line in dict.fromkeys(
               ln.strip() for ln in text.splitlines())
           if line.startswith(LET_OUT) and line not in said]
    if not new:
        return
    headline = (f"{len(new)} hit{'s' if len(new) > 1 else ''} of the check "
                f"before {root.name}'s push went out on an answer, up to "
                f"{head[:12]}")
    quoted = [f"> {line}" for line in new]
    # two repos' checks can print the very same line
    found = (f"The project's check before a push of {root.name} found "
             "something and let it out, because an answer in the slice's "
             "documents accepts it:")
    try:
        # a stop can fall between the entry and the record of its lines
        there = any({found, *quoted} <= set(entry.get("body") or ())
                    for entry in _read_store(loop.slice_dir)["entries"])
    except ReportError:
        there = False           # `_report` says that it cannot be written
    if there or loop._report(
            "Notable events", headline,
            f"{found}\n\n" + "\n".join(quoted)
            + "\n\nThe check takes the answer from the document it stands in, "
            f"whoever wrote it there. Its whole output: {ran['log']}.",
            consequence="what those lines name is on origin with the push. "
                        "Where an answer is not yours, it has to be treated as "
                        "public.",
            proposal="close, where each of these answers is yours",
            provenance=f"witnessed — `{ran['cmd']}`, {_exited(ran)}",
            labels=LET_OUT_LABELS):
        said += new
        loop._save_state()


def unread(loop, roots: list[Path]) -> dict[Path, str]:
    """The repos of a run over `roots`, those a plan targets, that no check of
    the project's reads before their push, in a project that has some, each with
    why (`ProjectConfig.unchecked`): a dry run names them. The primary repo is
    always one of the run's, since the docs are written there. None where
    nothing is pushed, or where the project's file cannot be read, which is
    preflight's to say: a dry run judges the plan alone."""
    try:
        cfg = project_config.load(loop.repo_root)
    except project_config.ConfigError:
        return {}
    run = {root.resolve(): root for root in (*roots, loop.repo_root)}
    return {root: why for root in run.values()
            if cfg.push and (why := cfg.unchecked(root))
            and not loop._is_spec_root(root)}


def _held_said(root: Path, base: str, ran: dict, over: str) -> str:
    return (f"`{ran['cmd']}` in {root}, over what is to go out to {base} "
            f"({over}): {_exited(ran)}")


# The two answers to a check that holds a push which the check goes by, in a
# run and in the fixes pass alike. One that takes the second knows it by its
# label (project-contract.md § Delivery). On a check that the project's file no
# longer names `check_table.RETIRE` stands in its place.
CLEAR = {"label": "Clear it",
         "line": "It is put right by hand, and the check runs again before "
                 "anything goes out."}
ACCEPT = {"label": "Accept it",
          "line": "Nothing it found has to stay back. The check runs again and "
                  "reads this answer, and one that takes none holds the push "
                  "once more."}


def _hold(loop, root: Path, base: str, ran: dict, over: str) -> None:
    said = _held_said(root, base, ran, over)
    gone = check_table.dropped(loop, root, ran["cmd"])
    out = any(row["pushed"] and row["repo"] == str(root)
              for rnd in _rounds(loop) for row in rnd["pushes"])
    raise Bailout(
        "delivery_hold", question=True,
        details=f"the project's check before the push holds it. {said} "
                f"(output: {ran['log']}). The resume runs the check again, and "
                "nothing more of the slice is pushed before it passes."
                + (check_table.READ_HERE if gone else ""),
        about=check_table.about(root, ran["cmd"], gone),
        asks=[{
            "kind": "decision",
            "headline": f"Clear what holds {root.name}'s push, or stop the "
                        "slice",
            "body": f"The project's check before a push did not pass: {said}. "
                    + ("What the slice pushed from that repo before is on "
                       "origin, and these commits are not.\n\n" if out else
                       "Nothing of the slice has gone out from that repo.\n\n")
                    + (gone or HOLD_ADVICE)
                    + f"The end of its output:\n\n{_tail(ran['log'])}",
            "options": [
                CLEAR, check_table.RETIRE if gone else ACCEPT,
                {"label": "Stop the slice",
                 "line": "The run stays stopped here, and nothing more of that "
                         "repo is pushed."}],
            "recommend": CLEAR["label"]}])


HOLD_ADVICE = (
    "I recommend clearing it. Where the check found something that must not go "
    "out, it has to come out of the commit that has it: a later commit leaves "
    "it in the history, and the driver rewrites no merged history. Where it is "
    "nothing that has to stay back, accept it: nobody but you can. Where the "
    "check itself could not run, what stopped it has to be put right.\n\n")
