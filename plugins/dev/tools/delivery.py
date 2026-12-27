#!/usr/bin/env python3
"""Delivery: the slice's one push, by the driver, and what the push started
followed to its end (${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § Delivery). No
session waits on a build or a rollout.

`deliver` is one round. It passes over the same steps until a pass changed
nothing, so that what is pushed is what was gated, checked and held against
origin as it stands: the hold (owed.py), the gate over what the slice wrote
since its full test run, the project's own checks over the range to be pushed,
origin's commits taken in, the dev lease. Then it pushes the first repo that is
owed one and follows its build, and passes over all of it again before the
next, since a build can commit into the next repo itself: a green PilotApp
build pins its images in PilotDeploy, whose push is then rejected until that
commit is taken in.

The commands are the project's, `.aiworkflowrc`'s `[delivery]` table
(project_config.py), each run by `sh -c` in the repo that is pushed. Where the
project names no command that follows a build, where the plan says the slice is
delivered by hand, and where the driver could not take origin in, the
acceptance session pushes and waits instead, as its procedure doc says.

Everything is on record in state.json's `delivery` before it is acted on, so a
resume goes on where the round stood: a push that reached origin is not made
again, and a build is followed again on the commit it is of. A commit someone
else pushed has a build too, so what a repo is owed goes by every push that
took the slice's commits out, the driver's and those that git's log of origin's
branch has beside them (`_take_in`). Whose a commit is, slice_commits.py says.

**How a push ended says that of its own commit alone.** A command that follows
one exits 0 as well where there was nothing to build, so a push of docs is no
word on the one before it. A rollout that failed is over once a look at that
very commit says so (`_broken`), and one that a later push overtook before it
was followed is looked at behind that push (`_unseen`).

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import contextlib
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import another_run
import check_table
import over_a_stop
import pilot_steps
import project_command
import project_config
import push_ask
import red_run
import run_tail
import slice_commits
from close_out_edits import add_note, strike_entry, unstrike_entry
from close_out_store import ReportError, _read_store, find_by_headline
from loop_errors import Bailout
from project_command import DIR_ENV
from project_command import tail as _tail
from tail_prompts import (
    DELIVERED_BARE_BLOCK,
    DELIVERED_BEFORE,
    DELIVERED_BLOCK,
    DELIVERED_EARLIER,
    DELIVERED_FAILED,
    DELIVERED_FAILED_AGAIN,
    DELIVERED_FAILED_ENTRY,
    DELIVERED_FAILED_ONCE,
    DELIVERED_FAILED_TO_COME,
    DELIVERED_HAD,
    DELIVERED_HELD,
    DELIVERED_NOTHING,
    DELIVERED_PART_BLOCK,
    DELIVERED_RED_LEFT,
    DELIVERED_ROW,
    DELIVERED_SO_FAR_BLOCK,
    DELIVERED_UNFOLLOWED,
    DELIVERED_WAITS,
    DELIVERY_CHECK_ROW,
    DELIVERY_CHECKS_BLOCK,
    DELIVERY_GATE_ROW,
    DELIVERY_GATES_BLOCK,
    DELIVERY_KEPT,
    DELIVERY_ORDER,
    DELIVERY_UNREAD_ROW,
    DELIVERY_YOURS,
)

# What a delivery command's environment holds beside the driver's own
# (docs/project-contract.md § Delivery), and DIR_ENV. A `follow` command gets
# the file for a red build's failing tests too, under the name every gate's test
# command has it by (`RunLoop._delivery_tests`).
PROJECT_ENV = "DEV_PROJECT_ROOT"
REPO_ENV = "DEV_PUSH_REPO"
BRANCH_ENV = "DEV_PUSH_BRANCH"
COMMIT_ENV = "DEV_PUSH_COMMIT"
RANGE_ENV = "DEV_PUSH_RANGE"

# A `follow` command's exits; any other says that it could not tell.
DELIVERED, BUILD_RED, ROLLOUT_FAILED = 0, 1, 2
FOLLOW_SAID = {DELIVERED: "delivered", BUILD_RED: "the build is red",
               ROLLOUT_FAILED: "the rollout failed"}

# The driver's own cap on one command, past which it is ended. The project's
# command has deadlines of its own, the build's and the roll's. This one is for
# a command that hangs.
COMMAND_TIMEOUT = 3 * 3600
# How often a `follow` is looked at for Pilot's halt while it runs.
POLL_S = 15
# How often a push that did not go out is made in a round before the run
# stops, and the pause before the next where origin had not moved: a wrapper
# may want the rollout before it over first.
PUSH_TRIES = 3
PUSH_WAIT = 60
# How many rounds in a row may carry nothing but what the acceptance session
# committed behind the one before: each costs a push, a build and an acceptance
# round.
BEHIND_CAP = 2

# How a round ended (`outcome`): each push followed to its end; the last one's
# rollout failed; the acceptance session pushes; the project does not push;
# or the run has something to write first.
ALL, FAILED, BY_AGENT, KEPT, BACK = (
    "delivered", "rollout_failed", "agent", "kept", "back")
# And how a push did: followed to its end, or pushed with nothing to follow it
# by; its build red, with something still to be done about it, or accepted by
# the operator's ruling; its rollout failed; one a later push of the repo
# overtook before it was followed; and one that did not go out.
PUSHED, RED, ACCEPTED, OVERTAKEN, NOT_PUSHED = (
    "pushed", "build_red", "red_accepted", "overtaken", "not_pushed")
# The outcomes that end what a repo's commits are owed.
SETTLED = (ALL, PUSHED, ACCEPTED, FAILED)


# -- the order the plan gives the pushes --------------------------------------

ORDER_RE = re.compile(r"^##\s+\**Push order\b(.*)$", re.IGNORECASE)
BY_HAND_RE = re.compile(r"^\s*[-*]\s+\**by hand\**\s+—\s+(\S.*?)\s*$",
                        re.IGNORECASE)
ORDER_ROW_RE = re.compile(r"^\s*[-*]\s+\**`?(\S+?)`?\**(?:\s+—\s+\S.*)?$")
# An item of any Markdown list, of which a row is a `-` or `*` one. Its number
# has two digits at most: a line of prose may open with a year or the number
# of a slice.
ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d{1,2}[.)])\s")
# A delivery by hand that no row says: in prose, or as the why of one repo.
HAND_SAID_RE = re.compile(r"\bby[ -]hand\b", re.IGNORECASE)
HAND_OF_ONE_RE = re.compile(r"^\s*[-*]\s+\S+\s+—\s+\**by[ -]hand\b",
                            re.IGNORECASE)
COMMENT_RE = re.compile(r"<!--.*?-->")


def parse_order(text: str) -> tuple[list[str], str | None, list[str]]:
    """(the targets in the order their repos are pushed, why the slice is
    delivered by hand or None, structure errors) from plan.md's `## Push
    order`, whatever its heading says behind those two words. A bullet is a
    target as a phase writes its `Target:`, with or without ` — <why>`, or
    `by hand — <why>`. Prose and comments are ignored, and a line indented
    under a row is that row's.

    What the driver would read as another order than was written is an error,
    since an order it missed is a push made too early: a bullet that is
    neither, an item of a numbered or `+` list, a row under another row, a
    section of prose alone, `by hand` said in no row of its own, and a comment
    that the section does not close."""
    targets: list[str] = []
    by_hand: str | None = None
    errors: list[str] = []
    prose = said = None     # the first line of prose, and that says `by hand`
    row_at = None           # how far the last row is indented
    in_section, opened = False, 0       # the line a comment began on
    for n, line in enumerate(text.splitlines(), 1):
        if opened and in_section and line.startswith("## "):
            errors.append(_unclosed(opened))
            opened = 0
        if opened:
            if "-->" not in line:
                continue
            line, opened = line.partition("-->")[2], 0
        if in_section or line.lstrip().startswith("<!--"):
            line = COMMENT_RE.sub("", line)
            if "<!--" in line:
                line, opened = line.partition("<!--")[0], n
            line = line.rstrip()
        if line.startswith("#"):
            head = ORDER_RE.match(line)
            in_section, row_at = bool(head), None
            if head and HAND_SAID_RE.search(head.group(1)):
                said = said or n
            continue
        if not in_section or not line.strip():
            continue
        wide = line.expandtabs(4)
        at = len(wide) - len(wide.lstrip())
        if not ITEM_RE.match(line):
            if row_at is None or at <= row_at:
                prose, row_at = prose or n, None
                if HAND_SAID_RE.search(line):
                    said = said or n
            continue
        if row_at is not None and at >= row_at + 2:
            errors.append(
                f"line {n}: `{line.strip()}` is a row under another row, and "
                "the push order is one list, in the order the repos go out "
                "(`- <target>`)")
            continue
        row_at = at
        hand, row = BY_HAND_RE.match(line), ORDER_ROW_RE.match(line)
        if hand and by_hand is None:
            by_hand = hand.group(1)
        elif hand:
            errors.append(f"line {n}: the slice is said to be delivered by "
                          "hand twice")
        elif not row:
            errors.append(
                f"line {n}: `{line.strip()}` is no row of the push order "
                "(`- <target>`, written as a phase writes its `Target:`, or "
                "`- by hand — <why>`, em dash)")
        elif HAND_OF_ONE_RE.match(line):
            errors.append(f"line {n}: `{line.strip()}` has one repo go out by "
                          f"hand, and {HAND_ROW}")
        elif row.group(1) in targets:
            errors.append(f"line {n}: `{row.group(1)}` is in the push order "
                          "twice")
        else:
            targets.append(row.group(1))
    if opened and in_section:
        errors.append(_unclosed(opened))
    if said and by_hand is None:
        errors.append(f"line {said}: the push order says `by hand` in no row of "
                      f"its own, and {HAND_ROW}. Where that is not meant, say "
                      "it in other words")
    if prose and not (targets or by_hand or errors):
        errors.append(f"line {prose}: the push order names no repo in a row "
                      "of its own (`- <target>`), and the driver reads its "
                      "rows alone")
    return targets, by_hand, errors


# What an error on a delivery by hand says of the row that has one.
HAND_ROW = ("it is `- by hand — <why>` (em dash) that has the acceptance "
            "session deliver the slice")


def _unclosed(n: int) -> str:
    return (f"line {n}: a comment in the push order is not closed before the "
            "section ends, and the driver reads nothing behind its start")


class Order(NamedTuple):
    roots: list[Path]        # the repos named, in the plan's order
    by_hand: str | None      # why the acceptance session delivers
    errors: list[str]


def read_order(loop, text: str) -> Order:
    """`## Push order` with its targets resolved to their repos. An error, as
    a push hold's is: a target that does not resolve, a repo named twice, the
    spec repo, which the driver pushes after each session, and a delivery by
    hand in a project with no session to make it."""
    targets, by_hand, errors = parse_order(text)
    roots: list[Path] = []
    for target in targets:
        try:
            root = Path(loop._resolve_target(target, held=True).git_root)
        except ValueError as e:
            errors.append(f"push order `{target}`: {e}")
            continue
        if loop._is_spec_root(root):
            errors.append(f"push order `{target}`: the driver pushes the spec "
                          "repo after each session, in no order")
        elif root.resolve() in [r.resolve() for r in roots]:
            errors.append(f"push order `{target}`: {root.name} is in it "
                          "already, under another name")
        else:
            roots.append(root)
    if by_hand and not loop.cfg.test_phase:
        errors.append("the push order says the slice is delivered by hand, "
                      "and the project has `test_phase` off, so no session "
                      "would deliver it")
    return Order(roots, by_hand, errors)


def order_problems(loop, text: str, roots: list[Path]) -> list[str]:
    """What a dry run says of the push order beside its errors, `roots` the
    repos the plan's phases target: a repo the run does not work in, and, in
    an order, one of the run's that it leaves out. The primary repo is always
    the run's, since the docs are written there."""
    order = read_order(loop, text)
    if not order.roots:
        return order.errors
    run = {root.resolve(): root for root in (*roots, loop.repo_root)
           if not loop._is_spec_root(root)}
    named = {root.resolve() for root in order.roots}
    held = {Path(key).resolve() for key in loop._push_holds(text)[0]}
    owed = {root.resolve() for root in roots} & set(run)
    return (order.errors
            + [f"the push order names {root}, and no phase targets it"
               for root in order.roots if root.resolve() not in run]
            + [f"the push order leaves out {run[root]}, which a phase targets"
               for root in sorted(owed - named - held)])


def _plan_order(loop) -> Order:
    """The order as the plan stands now, as the holds are read: one the
    operator adds over a stop counts at the resume. A plan that cannot be read
    gives none, and `_load_plan` says why."""
    try:
        return read_order(loop, loop.plan_path.read_text())
    except OSError:
        return Order([], None, [])


# -- the record: state.json's `delivery` ---------------------------------------

def _record(loop) -> dict:
    """`unsettled` is, per repo, the two ends of the range a push of it would
    have carried when the driver last saw commits of the slice's there that
    origin lacked (`note`): there until a push that carries them is followed to
    its end, whoever made that push."""
    return loop.state.setdefault(
        "delivery", {"gate_runs": 0, "gates": {}, "unsettled": {},
                     "rounds": []})


def _rounds(loop) -> list[dict]:
    held = loop.state.get("delivery")
    return held["rounds"] if isinstance(held, dict) else []


def _merged(loop) -> int:
    return sum(1 for ps in loop.state["phases"].values()
               if ps.get("status") == "merged")


def _open_round(loop) -> dict:
    """The round that stands open where a stop left one and no phase merged
    since, else a new one. `accepted` is the reds its gate passes over
    (`_accept`), `checks` the project's checks it ran, `reds` the runs whose
    red it routed, `pushes` its pushes, and `refused` how often in a row a
    repo's push did not go out. `only` is the repos it pushes while nobody has
    looked at a failed rollout (`_answers`), and `stood` where each repo stood
    as the driver's part of it was over (`_stands`)."""
    rounds = _record(loop)["rounds"]
    merged = _merged(loop)
    if rounds and rounds[-1]["outcome"] is None:
        if rounds[-1]["merged"] == merged:
            return rounds[-1]
        _known_red(loop, rounds[-1])
        rounds[-1].update(outcome=BACK, why="a phase merged since it stopped")
    record = _record(loop)
    if not rounds or rounds[-1]["merged"] != merged:
        record["behind"] = 0
    elif rounds[-1].get("behind") or _left_by_session(loop, rounds[-1]):
        _not_too_often(loop, left_over(loop))   # a stop fell before `owes`
        record["behind"] = record.get("behind", 0) + 1
    rnd = {"round": len(rounds) + 1, "started_at": loop._now(),
           "merged": merged, "accepted": [], "checks": [], "reds": [],
           "pushes": [], "refused": {}, "outcome": None, "why": None}
    rounds.append(rnd)
    loop._save_state()
    loop.log(f"[delivery] round {rnd['round']}")
    return rnd


def _left_by_session(loop, last: dict) -> bool:
    """Whether a repo holds what an acceptance round committed behind the round
    `last`, whose end left nothing owed there. A stop can fall between that
    session and the question whether the loop goes round again (`owes`)."""
    if last["outcome"] not in (ALL, FAILED):
        return False
    made = [c for _, rec, by in loop._own_commits(loop._landed()[0])
            if rec.get("role") == "test-agent" for c in by if not c.lost]
    for root, base in loop._touched_roots():
        was, owed = (last.get("stood") or {}).get(str(root), (None, None))
        mine = [c.sha for c in made
                if Path(c.repo).resolve() == root.resolve()]
        if was and not owed and slice_commits.same(
                loop, root, mine, _since(loop, root, base, was)):
            return True
    return False


def _known_red(loop, rnd: dict) -> None:
    """A build of the round's that a stop fell behind once it was known to be
    red, put down as that as the round ends: no other push of its repo's may
    come to close it."""
    for row in rnd["pushes"]:
        if row["outcome"] is None \
                and (row["follow"] or {}).get("exit") == BUILD_RED:
            _ended(loop, row, RED)


def _over(loop, rnd: dict, outcome: str, why: str | None = None) -> bool:
    _known_red(loop, rnd)
    rnd.update(outcome=outcome, why=why)
    if outcome in (ALL, FAILED):
        rnd["stood"] = _stands(loop)
    loop._save_state()
    loop.log(f"[delivery] round {rnd['round']} over: {outcome}"
             + (f" — {why}" if why else ""))
    return outcome == BACK


def _back(loop, rnd: dict, why: str) -> bool:
    """The round over with something of the slice's still to be written: the
    loop goes round again, with the lease let go while it writes."""
    loop.devlock.release(loop.log)
    return _over(loop, rnd, BACK, why)


def by_driver(loop) -> bool:
    """Whether the driver delivered in the last round, so that the acceptance
    session owes no push and no wait, and no push check follows it."""
    rounds = _rounds(loop)
    return bool(rounds) and rounds[-1]["outcome"] in (ALL, FAILED)


def left_over(loop) -> list[Path]:
    """The repos the driver still owes something in a run it delivers: a push,
    or the wait for one that is out. None where the project does not push, by
    the switch as it stands now."""
    if not loop._push_on():
        return []
    return [root for root, base in _repos(loop, out=True)
            if _standing(loop, root, base)[1]]


def owes(loop) -> bool:
    """Whether the loop goes round again before it ends: the pushes are the
    driver's, and a repo is still owed one, or the wait for one that is out. A
    failed rollout kept what is behind it back, another hand can push while a
    session works, and a session can commit after the push. So it does behind
    a round that the session delivered over a red build of the driver's
    (`_red_left`). More than BEHIND_CAP rounds in a row for what a session
    commits stop the run, since one that commits each time would never let it
    end: each is counted as it opens (`_open_round`)."""
    if loop.cfg.test_phase and not by_driver(loop) and not _red_left(loop):
        return False
    left = left_over(loop)
    if not left:
        return False
    rounds = _rounds(loop)
    stood = (rounds[-1].get("stood") or {}) if rounds else {}
    if any(stood.get(str(root), (None, None))[1] for root in left):
        return True         # it was owed before the session started
    _not_too_often(loop, left)
    if rounds:
        rounds[-1]["behind"] = True
        loop._save_state()
    return True


def _not_too_often(loop, left: list[Path]) -> None:
    """The stop on what a session commits behind one delivery more than
    BEHIND_CAP rounds in a row carried."""
    record = _record(loop)
    if record.get("behind", 0) < BEHIND_CAP:
        return
    # The resume's round is on somebody's word. Saved with the stop's own
    # record: a run killed before that has stopped for nobody.
    record["behind"] = -1
    raise Bailout(
        "blocked",
        details=f"commits came in behind {BEHIND_CAP + 1} deliveries in a "
                f"row, now in {', '.join(map(str, left))}, and each has "
                "its own push, build and acceptance round. Where it is the "
                "acceptance session that makes them, see why it goes on "
                "committing, then resume: they are gated and pushed as "
                "they stand.")


def waits(loop) -> bool:
    """Whether a failed rollout, or a red build in a round that the session
    delivers, kept something back that a round after this acceptance round
    still pushes or follows, with another acceptance round behind it: a
    criterion that needs it is `owed` to that."""
    return (any(rnd["outcome"] == FAILED for rnd in _rounds(loop)[-1:])
            or _red_left(loop)) and bool(left_over(loop))


def tested(loop) -> None:
    """Acceptance ruled on what the last round delivered. A failed rollout
    holds the other repos' pushes until then (`_unlooked`)."""
    for rnd in _rounds(loop)[-1:]:
        rnd["tested"] = loop.state["test_rounds"]
        loop._save_state()
        check_table.tell(loop)      # of a push that its session made


# -- a failed rollout ----------------------------------------------------------

def _broken(loop) -> list[dict]:
    """The rollouts that failed and that nobody has seen come through since, one
    a repo: the last of its pushes to fail, whose look covers those before it.
    It is over once that very commit is followed to a good end. A later push's
    good end says nothing of it, since there may have been nothing to build. In
    the fixes pass its own alone: the run's was put to the operator."""
    last: dict[str, dict] = {}
    rounds = _rounds(loop) if loop._pass_repos is None else \
        _rounds(loop)[loop.state["fixes"].get("rounds_before", 0):]
    for rnd in rounds:
        for row in rnd["pushes"]:
            was = last.get(row["repo"])
            if row["pushed"] and row["outcome"] == FAILED:
                last[row["repo"]] = row
            elif was and row["outcome"] == ALL \
                    and row["commit"] == was["commit"]:
                del last[row["repo"]]
    return list(last.values())


def broken(loop) -> bool:
    """Whether the stage is still behind a rollout that failed, by the last
    that was seen of it."""
    return bool(_broken(loop))


def _unlooked(loop) -> dict | None:
    """The round that ended on a failed rollout nobody has looked at yet: a
    stop came before the acceptance session, or ended it. That session comes
    first then, and the repos still to be pushed after it. None once a session
    has looked, or once every such rollout came through."""
    for rnd in reversed(_rounds(loop)):
        if "tested" in rnd or rnd["outcome"] in (ALL, BY_AGENT, KEPT):
            return None
        if rnd["outcome"] == FAILED:
            return rnd if _broken(loop) else None
    return None


def _answers(loop, failed: dict) -> list[str]:
    """The repos that hold somebody's answer to the failed rollout the round
    `failed` ended on: what a phase or a person committed there since
    (`_remedies`), and a push somebody made since. Each has to go out, or to be
    followed, to be one; no other repo's turn has come. What another session of
    the run's committed is no answer, a page of docs above all, nor what others
    commit in a shared repo."""
    out = []
    for root, base in _repos(loop, out=True):
        was, owed = (failed.get("stood") or {}).get(str(root), (None, None))
        now = _standing(loop, root, base)[1]
        if now and (now == FOLLOW != owed or _remedies(
                loop, root, base, was, _since_round(loop, failed))):
            out.append(str(root))
    return out


def _since_round(loop, rnd: dict) -> list[str]:
    """The phases that merged since the round `rnd` began."""
    return [pid for pid, ps in loop.state["phases"].items()
            if ps.get("status") == "merged"][rnd["merged"]:]


def _remedies(loop, root: Path, base: str, was: str | None,
              phases: list[str]) -> set[str]:
    """The commits in `root` that can mend what went wrong while its base stood
    at `was`: they came in since, and one of `phases` made them or nobody of the
    run did, so that a person has. What the docs, the wrap-up or a test-fixer
    committed since mends nothing."""
    new = _since(loop, root, base, was)
    theirs = slice_commits.shas(loop, root, slice_commits.made(loop, phases))
    return slice_commits.same(loop, root, theirs, new) | (
        set(new) - slice_commits.mine(loop, root, new, found=False))


def _failed_in(loop, rnd: dict) -> list[dict]:
    """The rollouts that this round saw fail, a second time among them."""
    mine = [id(row) for row in rnd["pushes"]]
    return [row for row in _broken(loop) if id(row) in mine]


def _seen_failing(loop, rnd: dict) -> bool:
    """Whether the rollout this round saw fail last had failed in one before:
    then it is no news, and every other broken one is looked at again too
    before the round is over."""
    last = rnd["pushes"][-1]
    return any(row["outcome"] == FAILED and (row["repo"], row["commit"])
               == (last["repo"], last["commit"])
               for was in _rounds(loop) if was is not rnd
               for row in was["pushes"])


def _again(loop, rnd: dict) -> dict | None:
    """A push to be looked at once more now that whatever else was to go out
    has: one that nobody followed to its end (`_unseen`), or one whose rollout
    failed in a round before this one, of which one of those pushes, or a phase,
    may have been the cure. Such a look starts no build, and says at once that
    the stage is well. A repo that the plan holds has it too: what is out there
    is out."""
    mine = [id(row) for row in rnd["pushes"]]
    repos = {str(root) for root, _ in loop._touched_roots()}
    return next((row for row in [
                    *_unseen(loop), *(row for row in _broken(loop)
                                      if id(row) not in mine)]
                 if row["repo"] in repos and loop.cfg.delivery_for(Path(row["repo"])).follow), None)


def _unseen(loop) -> list[dict]:
    """The pushes that a later one of their repo overtook before they were
    followed, the last one first. The end of the later one is no word on them:
    a page of docs builds nothing. None in the fixes pass, where the operator
    can have answered for one."""
    if loop._pass_repos is not None:
        return []
    rows = [row for rnd in _rounds(loop) for row in rnd["pushes"]
            if row["pushed"]]
    ended = {(row["repo"], row["commit"]) for row in rows
             if row["outcome"] in (*SETTLED, RED)}
    return [row for row in reversed(rows) if row["outcome"] == OVERTAKEN
            and (row["repo"], row["commit"]) not in ended]


# -- the repos, and what each would push ---------------------------------------

def _repos(loop, out: bool = False) -> list[tuple[Path, str]]:
    """The code repos of the run the plan does not hold, each with its base:
    those the plan's order names in that order, then the others by path. Given
    `out`, a held one that has something out too, by whoever pushed it: what
    that push started is still to be followed."""
    named = [root.resolve() for root in _plan_order(loop).roots]
    held = loop._held_roots()
    repos = [(root, base) for root, base in loop._touched_roots()
             if str(root) not in held or (out and (
                 _open_push(loop, root) or _hands(loop, root, base)
                 or _standing(loop, root, base)[1] == FOLLOW))]
    return sorted(repos, key=lambda repo: (
        named.index(repo[0].resolve()) if repo[0].resolve() in named
        else len(named)))


def _ahead(loop, root: Path, base: str) -> bool:
    """Whether what is to go out to `base` (`RunLoop._line`) holds commits
    `origin` does not, by the refs the last fetch left; a base origin has no
    branch of is ahead whole."""
    if not loop.git("rev-parse", "--verify", "--quiet", f"origin/{base}",
                    root=root, check=False):
        return True
    return loop.git("rev-list", "--count",
                    f"origin/{base}..{loop._line(root, base)}",
                    root=root) not in ("", "0")


def _going(loop) -> list[tuple[Path, str]]:
    return [(root, base) for root, base in _repos(loop)
            if _slices(loop, root, base)]


def _out_there(loop, root: Path, base: str) -> str:
    """The last commit of `base` that origin has: `base` itself, or, in a shared
    repo where another session's commits stand on what is out, the one below
    them."""
    return (loop.git("merge-base", f"refs/remotes/origin/{base}",
                     loop._line(root, base), root=root)
            if _ahead(loop, root, base)
            else _ends(loop, root, base)[1])


def seen(loop, root: Path) -> list[str]:
    """The commits of `root` the driver pushed, or saw standing there unpushed:
    what they hold is no news to it."""
    record = loop.state.get("delivery") or {}
    last = (record.get("unsettled") or {}).get(str(root))
    return [row["commit"] for rnd in _rounds(loop) for row in rnd["pushes"]
            if row["repo"] == str(root) and row["pushed"]] + (
        [last["commit"]] if last else [])


def _unpushed(loop, root: Path, base: str, *only: str) -> list[str]:
    """The commits `base` holds that origin lacks, by the last fetch; `only`
    is what else `git rev-list` goes by."""
    tip, line = _ends(loop, root, base)[0], loop._line(root, base)
    return loop.git("rev-list", *only,
                    f"origin/{base}..{line}" if tip else line,
                    root=root).split()


def _slices(loop, root: Path, base: str) -> bool:
    """Whether what `base` holds over its origin is the slice's to push. In a
    shared repo other sessions commit too, and push what they committed: there
    it is only where a commit of the slice's own is among it."""
    if not _ahead(loop, root, base):
        return False
    return not loop._is_shared(root) or bool(slice_commits.mine(
        loop, root, _unpushed(loop, root, base)))


def _since(loop, root: Path, base: str, was: str | None) -> list[str]:
    """The commits of the slice's that `base` holds and that were not there at
    `was`, on origin by now or not, whatever sha a rebase gave the others since;
    for a repo that was none of the run's by then, what origin lacks. In a repo
    that no session shares they are all but origin's."""
    new = slice_commits.came(loop, root, base, was) if was and loop.git_ok(
        "cat-file", "-e", f"{was}^{{commit}}", root=root) else \
        _unpushed(loop, root, base)
    if not loop._is_shared(root):
        return new
    mine = slice_commits.mine(loop, root, new)
    return [sha for sha in new if sha in mine]


def _hands(loop, root: Path, base: str) -> list[slice_commits.Push]:
    """The pushes that carry the slice and that no round has on record, the
    first one first: an operator's over a stop, a session's in a round of its
    own, another session's out of a shared repo. Once the slice is out in a repo
    that nobody shares, whatever is pushed there out of this checkout stands on
    it, and can be the cure of what its push started."""
    if loop._pass_repos is not None or not loop.cfg.follows:
        return []
    rows = {row["commit"] for rnd in _rounds(loop) for row in rnd["pushes"]
            if row["repo"] == str(root)
            and (row["pushed"] or row["outcome"] is None)}
    out, found = False, []
    for push in slice_commits.pushes(loop, root, base):
        if push.commit in rows:
            out = True
        elif (out and not loop._is_shared(root)) or slice_commits.mine(
                loop, root, slice_commits.carried(loop, root, push)):
            found.append(push)
            out = True
    late = slice_commits.beyond(loop, root, base, [
        *rows, *(push.commit for push in found)])
    return [*found, late] if late else found


def _take_in(loop, rnd: dict) -> None:
    """Each push that somebody else made (`_hands`), a row of the round's as one
    of the driver's own: the last one is followed next, and what it overtook
    behind it (`_unseen`)."""
    for root, base in loop._touched_roots():
        key = str(root)
        if key not in rnd.get("only", (key,)):
            continue
        for push in _hands(loop, root, base):
            _, last = _last_push(loop, root)
            if last is not None and last["outcome"] is None:
                last["pushed"] = last["pushed"] or loop.git_ok(
                    "merge-base", "--is-ancestor", last["commit"],
                    push.commit, root=root)
                _close(loop, last)
            rnd["pushes"].append({
                "repo": key, "base": base, "pushed": True, "push": None,
                "follow": None, "outcome": None, "from": push.before,
                "commit": push.commit, "by": "another hand"})
            _record(loop)["unsettled"].setdefault(
                key, {"from": push.before, "commit": push.commit})
            loop._save_state()
            loop.log(f"[delivery] {push.commit[:12]} of {root.name} was pushed "
                     "by another hand")


def _standing(loop, root: Path, base: str) -> tuple[str, str | None]:
    """(the commit `base` stands at, what the slice is owed there): the push of
    what origin lacks, the follow of what is out and came to no end yet, or
    None."""
    return (_ends(loop, root, base)[1],
            PUSH if _slices(loop, root, base) else
            FOLLOW if str(root) in (loop.state.get("delivery") or {}).get(
                "unsettled", ()) or _hands(loop, root, base) or any(
                    row["repo"] == str(root) for row in _unseen(loop))
            else None)


def _stands(loop) -> dict[str, list]:
    """Every repo of the run as it stands (`_standing`), kept in the record for
    what comes in after."""
    return {str(root): list(_standing(loop, root, base))
            for root, base in loop._touched_roots()}


def note(loop) -> None:
    """Each repo that holds commits of the slice's origin lacks, on record as
    owed a follow (`unsettled`), a held one too, as each step of the run lands
    something and in every pass of a round before anything else. A push out of
    this checkout is found by git's own log whatever stands here (`_hands`);
    this is for one that no log of this checkout has, a clone made anew among
    them.

    What origin has that came in since the full test run by another way than
    the driver's take goes on that run's record first
    (`RunLoop._note_origin_come`): from here on it stands among what the driver
    saw in the base."""
    for root, base in loop._touched_roots():
        if loop._pass_repos is None:
            loop._note_origin_come(root, base)
        unsettled = _record(loop)["unsettled"]
        waits = _slices(loop, root, base)
        loop._stand(root)
        if not waits:
            continue
        ends = dict(zip(("from", "commit"), _ends(loop, root, base),
                        strict=True))
        if unsettled.get(str(root)) != ends:
            unsettled[str(root)] = ends
            loop._save_state()


def stand(loop, root: Path | None = None, landing: dict | None = None
          ) -> None:
    """The run's row beside `root`, or beside every repo it works in
    (`check_table.keep`): as a start finds them, before a merge puts `landing`
    there, as each step lands something, and as a stop or the end leaves them. A
    run that an older plugin began gets its rows at its next start."""
    _record(loop)
    for each in [root] if root else [at for at, _ in loop._touched_roots()]:
        check_table.keep(loop, each, landing)


def _ends(loop, root: Path, base: str) -> tuple[str | None, str]:
    """(origin's commit or None, that of what goes out, `RunLoop._line`): the
    two ends of the range a push of `root` would carry."""
    return (loop.git("rev-parse", "--verify", "--quiet",
                     f"refs/remotes/origin/{base}", root=root, check=False)
            or None,
            loop.git("rev-parse", f"refs/heads/{loop._line(root, base)}",
                     root=root))


# -- the project's commands ----------------------------------------------------

def _command(loop, rnd: dict, root: Path, base: str, ends: tuple, what: str,
             cmd: str, halts: bool = False, lists: bool = False,
             on: dict | None = None) -> dict:
    """One of the project's commands run on `root`'s push: {cmd, exit, log,
    dir}, `exit` None for one ended at COMMAND_TIMEOUT. Its output is
    `delivery/r<N>/<Repo>_<what>.log` in the slice folder, a second run's
    `…_2.log`, and the folder of that name is the command's own. Given
    `lists`, it has the file for a red build's failing tests as well. Given
    `halts`, Pilot's halt ends it: a `follow` only reads, and can be started
    again. Given `on`, the row of the push it makes, it is on record there as
    `cut` while it runs: a stop leaves its log and its files named."""
    where = loop.slice_dir / "delivery" / f"r{rnd['round']}"
    where.mkdir(parents=True, exist_ok=True)
    n, name = 1, f"{root.name}_{what}"
    while (where / f"{name}.log").exists():
        n += 1
        name = f"{root.name}_{what}_{n}"
    log_path, own = where / f"{name}.log", where / name
    own.mkdir(exist_ok=True)
    tip, head = ends
    env = {PROJECT_ENV: str(loop.repo_root), REPO_ENV: str(root),
           BRANCH_ENV: base, COMMIT_ENV: head,
           RANGE_ENV: f"{tip}..{head}" if tip else head, DIR_ENV: str(own),
           **(loop._delivery_tests(log_path) if lists else {})}
    ran = {"cmd": cmd, "exit": None, "log": str(log_path), "dir": str(own)}
    if on is not None:
        on[what] = {**ran, "cut": True}
        loop._save_state()
    loop.log(f"[delivery] {root.name}: `{cmd}` ({what}) started, its output in "
             f"{log_path}")
    t0 = time.monotonic()
    code = loop._delivery_exec(
        cmd, root, env, log_path,
        f"while `{cmd}` followed {root.name}'s build" if halts else None)
    loop.log(f"[delivery] {root.name}: `{cmd}` ({what}) → "
             + (f"ended at the driver's {COMMAND_TIMEOUT}s cap" if code is None
                else f"exit {code}")
             + f" ({int(time.monotonic() - t0)}s)")
    return {**ran, "exit": code}


def execute(loop, cmd: str, cwd: Path, env: dict[str, str], log_path: Path,
            halt_where: str | None) -> int | None:
    """`cmd` through `sh -c` from `cwd`, `env` over the driver's own, its
    output into `log_path`: its exit code, None where it outlived
    COMMAND_TIMEOUT. It is ended with everything it started where the driver
    stops waiting for it, for whatever reason: a wrapper left behind would
    push on its own (project_command.py). `halt_where` names the wait to
    Pilot's halt, which ends it; without one the halt waits for the command."""
    return project_command.run(
        cmd, cwd, env, log_path, COMMAND_TIMEOUT, POLL_S,
        (lambda: loop._halt_point(halt_where)) if halt_where else None)


def _exited(ran: dict) -> str:
    return (f"exit {ran['exit']}" if ran["exit"] is not None else
            f"no exit within the driver's cap of {COMMAND_TIMEOUT // 3600} "
            "hours")


# -- a round -------------------------------------------------------------------

class Road(NamedTuple):
    """What a step of a round comes to where a run and the fixes pass part
    (fixes_delivery.py). A run has phases for a red to go to, and a session
    that looks at the stage behind the push; the pass has neither. `RUN` is the
    run's."""
    gate_red: Callable      # a red of the gate, sent its way (`_gate_red`)
    build_red: Callable     # a build's reds: whether phases were appended
    hold: Callable          # the stop on a check of the project's (`_hold`)
    ask_build: Callable     # the stop on a red build (`_ask_build`)


def _round_why(loop, rnd: dict) -> str | None:
    """What the round `rnd` follows, as Pilot shows it with the round's step:
    what sent the one before back to the code, the phases that merged since,
    a rollout that failed, a commit that came in behind, or a stop. None for
    the first."""
    earlier = _rounds(loop)[:rnd["round"] - 1]
    if not earlier:
        return None
    last = earlier[-1]
    merged = [pid for pid, ps in loop.state["phases"].items()
              if ps.get("status") == "merged"][last["merged"]:]
    after = f"Follows {', '.join(f'P{pid}' for pid in merged)}" if merged \
        else "Goes over it again"
    if last["outcome"] == BACK and last["why"]:
        return f"{after}: {last['why']}"
    if last["outcome"] == FAILED:
        return f"{after}: the last rollout failed"
    if merged:
        return after
    if left_over(loop):
        return "Commits came in behind the last one"
    return f"{after}: the run stopped after the last one"


def deliver(loop) -> bool:
    """One round of Delivery (`_deliver`), under a step of its own for Pilot
    where it opens or takes up a round."""
    again = _deliver(loop)
    step = pilot_steps.active_step(loop.state.get(loop._steps_key))
    if step and pilot_steps.split_code(step["code"])[1] == "delivery":
        loop._progress_done()
    return again


def _deliver(loop) -> bool:
    """One round of Delivery. True where the loop goes round again, with the
    lease let go: a red phase was appended, the full test run is red on what
    origin brought, or the plan gained a phase. False once the slice is
    delivered as far as the driver takes it, and Acceptance is next.

    The hold is read when the round starts, and again after any round of a
    test-fixer's, whose session writes in the report too. Everything else is
    gone over in each pass and costs nothing where nothing changed: a gate's
    greens stand on the trees they ran on, and a check on its range. Whose
    commits go out, and whether the operator was asked about the repo, is part
    of the hold: it holds for a session that delivers too.

    While nobody has looked at a failed rollout, the round is of the repos that
    hold an answer to it alone (`only`). Once they are out that rollout is
    looked at again: come through, the others have their turn in the same
    round, and else Acceptance is next."""
    for left in _rounds(loop)[-1:]:
        if left["outcome"] is None and any(
                row["outcome"] == FAILED for row in left["pushes"][-1:]):
            return _failed(loop, left)      # a stop fell before its end
    failed = _unlooked(loop)
    only = _answers(loop, failed) if failed else []
    if failed and not only and _rounds(loop)[-1] is failed:
        loop.log("[delivery] the last rollout failed and no acceptance round "
                 "has ruled on it: acceptance comes before the other pushes")
        return False
    loop.state["run_phase"] = "delivery"
    rnd = _open_round(loop)
    loop._progress_start("delivery", rnd["round"],
                         run_tail.label("delivery", rnd["round"]),
                         why=_round_why(loop, rnd))
    if failed:
        rnd["only"] = sorted({*rnd.get("only", ()), *only})
        loop.log("[delivery] nobody has looked at the failed rollout yet: "
                 + (", ".join(Path(repo).name for repo in rnd["only"])
                    or "nothing")
                 + " goes out as an answer to it, and no other repo before it "
                   "is looked at again")
    if _answered(loop, rnd):
        return _back(loop, rnd, "the operator's answer is a phase")
    hold = True
    while True:
        over_a_stop.clear(loop)     # the gate reads what is checked out
        _first_table(loop, rnd)
        note(loop)
        _take_in(loop, rnd)
        if hold:
            loop._owed_hold()
            hold = False
        pushes = loop._push_on()
        if pushes:
            going = [(root, base) for root, base in _going(loop)
                     if str(root) in rnd.get("only", (str(root),))]
            another_run.hold(loop, going)
            push_ask.hold(loop, going)
        if pushes and (loop.state.get("gate_sweep") or {}).get(
                "origin_since") and not loop._full_run_for_push():
            return _back(loop, rnd, ORIGIN_RED)
        stood = {str(root): _ends(loop, root, base)[1]
                 for root, base in _repos(loop)}
        fixers = loop.state.get("test_fixer_rounds", 0)
        gate = _gate(loop, rnd, RUN)
        if gate == PHASES:
            return _back(loop, rnd, "the gate's red has a phase")
        if gate == FIXED or loop.state.get("test_fixer_rounds", 0) != fixers:
            hold = True
            continue
        read = _checks(loop, rnd, RUN)
        if not loop._push_on():
            loop.log("[delivery] the project does not push — the slice's "
                     "commits stay local")
            return _over(loop, rnd, KEPT)
        took = loop._takes_origin() and loop._take_test_origin()
        if not loop._full_run_for_push():
            return _back(loop, rnd, ORIGIN_RED)
        if took:
            continue
        if _anything_owed(loop, rnd) and loop.devlock.configured \
                and not loop.devlock.held:
            if not loop._acquire_devlock(
                    "delivery", loop._origin_while_waiting
                    if loop._takes_origin() else None):
                return _back(loop, rnd, f"{ORIGIN_RED} during the wait for "
                                        "the devlock")
            continue        # origin may have moved up to here
        if not rnd["pushes"] and loop._has_unfinished_phase():
            return _back(loop, rnd, f"the plan gained {loop._unfinished_ids()}")
        if why := _agents_why(loop, rnd):
            return _over(loop, rnd, BY_AGENT, why)
        owed = _next(loop, rnd)
        if owed is None and _failed_in(loop, rnd):
            return _failed(loop, rnd)
        if owed is None and "only" in rnd:
            del rnd["only"]
            loop._save_state()
            loop.log("[delivery] the rollout that had failed came through: "
                     "the other repos have their turn")
            continue
        if owed is None:
            _report_holds(loop)
            if loop._has_unfinished_phase():
                return _back(loop, rnd,
                             f"the plan gained {loop._unfinished_ids()}")
            return _over(loop, rnd, ALL)
        root, base, row = owed
        if row is None and not _as_read(loop, root, base, stood, read):
            loop.log(f"[delivery] {base} moved in {root.name}, or its origin "
                     "did, since the gate and the checks: they come first")
            continue
        ended = _send(loop, rnd, root, base, row, RUN)
        if ended == PHASES:
            return _back(loop, rnd, "the build's red has a phase")
        if ended == FAILED and not (_seen_failing(loop, rnd)
                                    and _again(loop, rnd)):
            return _failed(loop, rnd)
        hold = ended == FIXED


ORIGIN_RED = "the full test run is red on what origin brought"


def _failed(loop, rnd: dict) -> bool:
    """The round over on a failed rollout. It is an action of the operator's in
    the close-out report from here on, one a repo, unless a later push or a
    second look shows that it came through (`_came_through`), or a session
    does: the run goes on over it, and may end behind it."""
    for row in _failed_in(loop, rnd):
        name = Path(row["repo"]).name
        _strike_rollouts(loop, row, but=True, why=(
            f"{name} was pushed again since, at {row['commit'][:12]}, and that "
            "rollout has an entry of its own"))
        _rollout_entry(
            loop, row, "Outstanding actions",
            f"See to the rollout of {name} at {row['commit'][:12]}: it did not "
            "come through",
            "the stage may still run what it ran before the slice.",
            "Put right what stops it. The slice's push is on origin, and "
            "nothing more of it is left to push there.")
    if not _going(loop):
        _report_holds(loop)
    return _over(loop, rnd, FAILED)


def _rollout_entry(loop, row: dict, kind: str, headline: str,
                   consequence: str, proposal: str | None = None) -> None:
    """The entry of the push `row`, whose rollout failed, one a commit, known by
    what the push before it has on record, since its headline can be amended. A
    second look that found no more is a note on it, and puts it back where
    somebody struck it for a cure that was none. Where that strike is the
    operator's own answer it stands, and the failure has a new entry."""
    if row.get("event"):
        return
    name, commit = Path(row["repo"]).name, row["commit"][:12]
    ran = row["follow"]
    again = (f"`{ran['cmd']}` was run again on the same push once what "
             "else there was to push was out, and the rollout has "
             f"still not come through (output: {ran['log']})")
    eid = next((was["event"] for rnd in reversed(_rounds(loop))
                for was in reversed(rnd["pushes"]) if was.get("event")
                and (was["repo"], was["commit"])
                == (row["repo"], row["commit"])), None)
    try:
        if eid is None:
            # a stop can fall between the entry and the row's record of it
            eid = find_by_headline(loop.slice_dir, kind, headline)
        elif _struck(loop, eid):
            unstrike_entry(loop.slice_dir, eid, "the run loop", again)
        else:
            add_note(loop.slice_dir, eid, "the run loop", f"{again}.")
    except ReportError:
        eid, headline = None, f"{headline}, seen again behind a later push"
    row["event"] = eid or loop._report(
        kind, headline,
        f"The slice's push of `{commit}` in {name} is on origin with its "
        f"build green, and `{ran['cmd']}` says that its rollout failed or did "
        f"not come (output: {ran['log']}).\n\nThe end of that output:\n\n"
        + _tail(ran["log"]),
        consequence=consequence, proposal=proposal,
        provenance="witnessed — the project's command that follows a push, "
                   f"{_exited(ran)}")
    loop._save_state()


def _came_through(loop, row: dict) -> None:
    """The push `row` came to a good end: where its rollout had failed, what
    that left for the operator is struck, and no other push's entry
    (`_broken`). The fixes pass strikes its own at its end, and a run's entry
    was answered by then."""
    if loop._pass_repos is None:
        _strike_rollouts(loop, row, why=(
            f"the rollout came through: `{(row['follow'] or {}).get('cmd')}` "
            f"says that {Path(row['repo']).name} at {row['commit'][:12]} is "
            "delivered"))


def _strike_rollouts(loop, row: dict, why: str, but: bool = False) -> None:
    """The entry of the failed rollout of `row`'s commit struck, or, given `but`,
    those of its repo's other commits."""
    for eid in dict.fromkeys(
            was["event"] for rnd in _rounds(loop) for was in rnd["pushes"]
            if was["repo"] == row["repo"] and was.get("event")
            and (was["commit"] != row["commit"]) is but):
        try:
            if _struck(loop, eid):
                continue
            strike_entry(loop.slice_dir, eid, why, by="the run loop")
            loop.log(f"[delivery] close-out {eid} struck: {why}")
        except ReportError as e:
            loop.log(f"[delivery] close-out {eid} not struck ({e})")


def _struck(loop, eid: str) -> bool:
    return any(entry["id"] == eid and entry.get("strike")
               for entry in _read_store(loop.slice_dir)["entries"])


def _anything_owed(loop, rnd: dict | None = None) -> bool:
    """Whether a push or the wait for one is still to come, which is what the
    lease is for: a push of the driver's or, where the session delivers, of
    the session's, or a second look at a rollout that failed. With none of
    them, Acceptance takes it itself."""
    note(loop)
    return any(_standing(loop, root, base)[1]
               for root, base in _repos(loop, out=True)) or bool(
        rnd is not None and _again(loop, rnd))


def _answered(loop, rnd: dict) -> bool:
    """The operator's answer to a question on a red of this round's, acted on
    before anything runs again: a run that happens to pass now would drop the
    phase they asked for. True where one was appended. The answer holds for
    the tree the question was asked on, and a ruling in the plan is the other
    answer, which the gate and the build's road read there."""
    asked = loop.state.get("red_question") or {}
    if isinstance(asked.get("sweep"), int) or not asked:
        return False
    run = next((r for r in rnd["reds"] if r["run"] == asked["sweep"]), None)
    rows = [row for row in (run or {}).get("results") or ()
            if list(red_run.key(row)) in asked["rows"] and not _ruled(loop, row)]
    now = {**(run or {}), "commits": loop._sweep_heads(
        [Path(repo) for repo in (run or {}).get("commits") or ()])}
    push = _push_of(rnd, run) if run else None
    if rows and all(red_run.answered(loop, now, row) for row in rows):
        red_run.plan(loop, run["run"], rows)
        if push is not None:
            _ended(loop, push, RED)
        red_run.append(loop)
        return True
    if rows:
        loop.log(f"[delivery] {', '.join(map(red_run.suite, rows))}: a commit "
                 "was made since the question on its red, so no phase is "
                 "appended for the answer, and what the "
                 + ("build" if push is not None else "gate")
                 + " comes to now decides")
    loop.state.pop("red_question")
    if rows and push is not None:
        push["outcome"] = RED       # something was done about it: look again
    loop._save_state()
    return False


def _ruled(loop, row: dict) -> bool:
    """Whether the plan's rulings cover this red now, the gate's or a
    build's."""
    return (loop._build_accepted(row) if "build" in row
            else loop._ruled_rows([row])[0][0] != "red")


def _agents_why(loop, rnd: dict) -> str | None:
    """Why the acceptance session delivers this round; None where the driver
    does. In a project with `test_phase` off the session has no procedure
    to deliver by: there a repo the driver cannot take origin into stops the
    run."""
    left = _left(loop, rnd.get("only"))
    if not loop.cfg.test_phase:
        if left:
            raise Bailout(
                "blocked",
                details="the slice cannot be pushed: origin has moved, and "
                        "the driver did not take it in — "
                        + "; ".join(f"{root}: {why}" for root, why in left)
                        + ". Bring each base onto its origin by hand, then "
                          "resume.")
        return None
    if by_hand := _plan_order(loop).by_hand:
        return f"the plan has it delivered by hand: {by_hand}"
    if not loop.cfg.follows:
        return rnd.get("table") or NO_FOLLOW
    if left:
        return "origin was not taken in: " + "; ".join(
            f"{root.name}, {why}" for root, why in left)
    return None


NO_FOLLOW = "the project names no command that follows a build"


def _first_table(loop, rnd: dict) -> None:
    """The project's first `[delivery]` table gone by from here on, where the
    file gained it since the driver started (`check_table.take_first`). Where it
    has to wait for the next start, why is on the round as `table`, for the log
    and for the session that delivers in its place."""
    why = check_table.take_first(loop)
    if why and why != rnd.get("table"):
        rnd["table"] = why
        loop._save_state()
        loop.log(f"[delivery] {why}")


def _left(loop, only: list[str] | None = None) -> list[tuple[Path, str]]:
    """The repos owed a push, of `only` where that is given, whose origin holds
    commits their base lacks, after the driver's take: each with why it left
    them out."""
    out = []
    for root, base in _going(loop):
        tip, _ = _ends(loop, root, base)
        if tip is None or (only is not None and str(root) not in only) \
                or loop.git_ok("merge-base", "--is-ancestor", tip,
                               loop._line(root, base), root=root):
            continue
        why = next((row["why"] for row in
                    reversed(loop.state.get("test_origin") or [])
                    if row["repo"] == str(root) and row["how"] == "left"),
                   "the driver takes no origin in this project")
        out.append((root, why))
    return out


def _report_holds(loop) -> None:
    """The repos the plan holds with commits of the slice's, once the others
    are out, as the push check reports them."""
    for root, why in _held_back(loop):
        loop._report_hold(root, why)


# -- the gate ------------------------------------------------------------------

# What a red came to, of the gate's or of a build: the test-fixer committed a
# fix, or a red phase was appended.
FIXED, PHASES = "fixed", "phases"


def _gate(loop, rnd: dict, road: Road) -> str | None:
    """The gate over every repo of the run with a kc manifest, on the base as
    it would be pushed: lint, build, and the tests over what changed since
    the full test run (`RunLoop._run_doc_gate`). None once each is green. In a
    round of `only` some of them the others have it before their own push, but
    for the components whose files one of these holds (`_gated`)."""
    for root, within in _gated(loop, rnd):
        while red := _met(loop, rnd, root) or _gate_run(loop, rnd, root,
                                                        within):
            way = road.gate_red(loop, rnd, root, *red)
            if way is not None:
                return way
    return None


def _gated(loop, rnd: dict) -> list[tuple[Path, set[str] | None]]:
    """What the gate of this round runs (`RunLoop._run_in`): every repo of the
    run with a manifest, or those of `only` in a round of some, or those the
    fixes pass has commits in. Beside them, of each other repo the slice
    touched, the components whose files one of these holds (AIWF-337): the
    commits that go out are what those suites test, and no other gate has
    them."""
    targets = loop._sweep_targets()
    if loop._pass_repos is None:
        return [ran for ran in loop._run_in(targets, rnd.get("only"))
                if ran[1] is None or ran[1]]
    mine = {root.resolve() for root in targets}
    others = [root for key in sorted(loop.state["bases"])
              if (root := Path(key)).resolve() not in mine
              and not loop._is_spec_root(root)]
    return [(root, None) for root in targets] + [
        ran for ran in loop._run_in(others, loop._pass_repos) if ran[1]]


@contextlib.contextmanager
def _counted(loop, root: Path):
    """The gate's record of `root` (`RunLoop._run_doc_gate`'s `ds`), its runs
    counted over all the repos, so that no two share a log or a history
    row's number."""
    record = _record(loop)
    ds = record["gates"].setdefault(str(root), {})
    ds["gate_runs"] = record["gate_runs"]
    try:
        yield ds
    finally:
        record["gate_runs"] = ds["gate_runs"]


def _gate_args(loop, rnd: dict, root: Path,
               within: set[str] | None = None) -> dict:
    """What each run of the gate in `root` is given: its names, the components
    it runs where that is not every one, and the reds this round passes over on
    the tree as it is."""
    tree = loop._tree_now(root)
    return {"stem": "delivery_gate", "role": "delivery-gate",
            "label": "[delivery]", "root": root,
            **({} if within is None else {"within": within}),
            "older": {rec["cmd"]: rec["log"] for rec in rnd["accepted"]
                      if (rec["repo"], rec["tree"]) == (str(root), tree)}}


def _gate_run(loop, rnd: dict, root: Path, within: set[str] | None = None
              ) -> tuple[str, Path, int] | None:
    """One run of the gate in `root`: None where it is green, else the command
    it stopped on, the log and the byte its output starts at. A run after a
    red one goes over the paths of both (`_red_doc_selection`): a fix can take
    a change back and leave the red test out of its own selection."""
    at: dict = {}
    with _counted(loop, root) as ds:
        green, log = loop._run_doc_gate(
            ds, at=at, **_gate_args(loop, rnd, root, within),
            **loop._red_doc_selection(ds))
    return None if green else (at["cmd"], Path(log), at.get("start", 0))


def _meet(loop, rnd: dict, root: Path, cmd: str, log: Path | str,
          start: int) -> None:
    """The red of another command `cmd`, on which a second look at one red
    ended: kept as `met`, one a repo, so that the gate takes it as a red of its
    own (`_met`). Run once more first, a flake there would be green and nobody
    told."""
    rnd.setdefault("met", {})[str(root)] = {
        "tree": loop._tree_now(root), "cmd": cmd, "log": str(log),
        "start": start}
    loop._save_state()


def _met(loop, rnd: dict, root: Path) -> tuple[str, Path, int] | None:
    """That red, as `_gate_run` gives one, once the gate comes to its repo:
    while that is as it was, and no ruling of the plan's covers the red."""
    met = rnd.get("met", {}).pop(str(root), None)
    if met is None:
        return None
    log = Path(met["log"])
    if met["tree"] != loop._tree_now(root) or _ruled(
            loop, _gate_row(loop, rnd, root, met["cmd"], log)):
        return None
    return met["cmd"], log, met["start"]


def _gate_red(loop, rnd: dict, root: Path, cmd: str, log: Path,
              start: int) -> str | None:
    """A red of the gate, sent its way. None where the gate goes on over it,
    on this tree (`_passed_over`). A suite that had its red phase is not let
    through as older: red again after it is the operator's.

    Any other is taken as the slice's. A suite goes to the test-fixer, one
    round a round of Delivery's, and what it does not settle is the operator's
    question. A `lint`, a `build` and a suite in a shared repo no fixer may
    take: each gets a red phase, and after that the question.

    A fixer that answers `blocked` stops the run, but on a red that the gate
    passes on the same tree (`_passes`): the gate goes on over that one, with
    an event (AIWF-335). Not where the fixer places it in the slice: then
    nothing outside the slice is the cause, and it is the operator's."""
    row = _gate_row(loop, rnd, root, cmd, log)
    had = red_run.phases_for(loop.state, row)
    if _passed_over(loop, rnd, root, row, cmd, log, start, not had):
        return None
    run = _keep_run(loop, rnd, f"Delivery r{rnd['round']}'s gate", [row])
    fixable = _fixable(loop, row)
    if fixable and _fixer_settles(loop, run, row,
                                  lambda: _passes(loop, rnd, row)):
        return FIXED
    if row.get("passed") and not had and (
            loop._suite_fixer(row)["placed"] != "in_slice"):
        _tell_blocked(loop, run, row)
        return None
    if (fixable or had) and not red_run.answered(loop, run, row):
        red_run.ask(loop, run, [row])
    red_run.plan(loop, run["run"], [row])
    red_run.append(loop)
    return PHASES


def _gate_row(loop, rnd: dict, root: Path, cmd: str, log: Path) -> dict:
    """A red command of the gate as red_run.py routes a red."""
    _, _, verb, _, component = cmd.split()
    away = loop._held_elsewhere(root)
    return {"repo": str(root), "component": component, "verb": verb,
            "outcome": "red", "green": False, "log": str(log), "duration_s": 0,
            "delivery": f"r{rnd['round']} gate", "measured": "",
            **({"held": away[component]} if component in away else {})}


def _passed_over(loop, rnd: dict, root: Path, row: dict, cmd: str, log: Path,
                 start: int, older: bool) -> bool:
    """Whether the gate goes on over the red `row`: one the full test run
    noted, one measured as older than what the slice wrote since its suite's
    last full green, where `older` lets that count, or one of another
    session's uncommitted edit in a shared repo. What was measured is on the
    row either way, and an older one has its entry. The lease is let go before
    anything runs to tell: that can take as long as the gate did."""
    if row["verb"] == "test" and loop._noted_again(
            root, row["component"], log, start):
        _accept(loop, rnd, root, cmd, log,
                "the full test run noted that very red")
        return True
    loop.devlock.release(loop.log)
    if row["verb"] == "test":
        with _counted(loop, root) as ds:
            measured = loop._measure_doc_red(
                ds, log, **_gate_args(loop, rnd, root))
        row["second"] = _second_look(measured)
        if measured and measured.get("met"):
            _meet(loop, rnd, root, *measured["met"])
        if measured and measured["older"]:
            if older:
                loop._report_older_doc_red(measured, root)
                _accept(loop, rnd, root, cmd, log,
                        "older than what the slice wrote since")
                return True
            loop._report_older_doc_red(measured, root, asked=True)
            row["older"] = True         # for the question's words
        row["measured"] = measured["text"] if measured else ""
    if loop._green_on_commit(root, cmd, log):
        _accept(loop, rnd, root, cmd, log, "green on the commit alone: "
                "it is of another session's uncommitted edit")
        return True
    return False


def _second_look(measured: dict | None) -> str | None:
    """What the measurement of a red of the gate saw of it on the same tree:
    `red` again, the failing tests alone or the gate's second run; `green`, that
    second run, also one that ended on another command's red behind it; None
    where nothing ran the gate again."""
    if measured is None:
        return None
    if measured.get("regate") == "red" or any(
            test["tree"] == "red" for test in measured.get("tests") or ()):
        return "red"
    return measured.get("regate")


def _passes(loop, rnd: dict, row: dict) -> bool:
    """Whether the red suite `row` of the gate is green on the same tree, asked
    where its test-fixer answered `blocked`: by the measurement, or, where
    nothing ran the gate again, by one more run of it here. A red of another
    command there is met as the gate goes on (`_meet`). It is on the row as
    `passed`."""
    if row.get("second") is None:
        root, cmd = Path(row["repo"]), red_run.command(row)
        loop.log("[delivery] the test-fixer is blocked on a red that nothing "
                 f"ran again: the gate runs once more in {root.name}, on the "
                 "same tree")
        red = _gate_run(loop, rnd, root)
        if red and red[0] != cmd:
            _meet(loop, rnd, root, *red)
        row["second"] = "green" if red is None or (
            red[0] != cmd and _green_now(loop, root, cmd)) else "red"
    row["passed"] = row["second"] == "green"
    loop._save_state()
    return row["passed"]


def _green_now(loop, root: Path, cmd: str) -> bool:
    """Whether a gate had the test command `cmd` green on `root` as it is: a
    gate that stopped on another command need not have come to this one."""
    tree = loop._tree_now(root)
    own = (_record(loop)["gates"][str(root)].get("selected_greens")
           or {}).get(cmd) or {}
    return tree is not None and (
        own.get("tree") == tree
        or loop._earlier_green(root, cmd.split(), tree) is not None)


def _tell_blocked(loop, run: dict, row: dict) -> None:
    """The event of a red of the gate its test-fixer was blocked on and the gate
    passed. Nobody works the report by now, so it asks for the card that the
    table alone would not."""
    rec, name = loop._suite_fixer(row), red_run.suite(row)
    red_run.report_blocked(
        loop, name, run["run"], [
            f"`{red_run.command(row)}` went red in {run['run']}, and passed "
            "when the gate ran again on the same tree.",
            red_run.fixer_said(rec, run["run"]),
            "\n".join(loop._red_facts(row)[0])],
        consequence="the same red can come back at any gate, a full test "
                    "run's or CI's, until what blocked the test-fixer is put "
                    "right. The slice goes out past it, its gate green.",
        provenance=f"witnessed — {run['run']}, test-fixer r{rec['round']}",
        proposal=f"card: put right what blocked the test-fixer on {name}'s "
                 "tests, unless it has its card already",
        labels=loop._noted_labels(row))


def _fixable(loop, row: dict) -> bool:
    """Whether a test-fixer may take the red: a suite's, in a repo that no
    other session shares and that holds the suite's files."""
    return (row["verb"] == "test" and "held" not in row
            and not loop._is_shared(Path(row["repo"])))


def _fixer_settles(loop, run: dict, row: dict,
                   passes: Callable[[], bool] | None = None) -> bool:
    """The test-fixer's round on a red suite of the gate, one a round of
    Delivery's: whether it left a fix now. The lease is let go first, since the
    round can take an hour. `passes` is what a `blocked` one is asked
    (`RunLoop._fix_sweep_red`); the fixes pass gives none, whose gate has run
    twice on the same tree before a fixer sees its red."""
    rec = loop._suite_fixer(row)
    if rec is not None and "as" in rec:
        return False
    loop.devlock.release(loop.log)
    return loop._fix_sweep_red(run["run"], row, rec, passes)["as"] == "clean"


def _accept(loop, rnd: dict, root: Path, cmd: str, log: Path,
            why: str) -> None:
    """The gate goes on over this red, on this tree alone: a later commit is a
    tree nobody judged it on."""
    rnd["accepted"].append({"repo": str(root), "cmd": cmd,
                            "tree": loop._tree_now(root), "log": str(log),
                            "why": why})
    loop._save_state()
    loop.log(f"[delivery] `{cmd}` in {root.name} is red and holds nothing up: "
             f"{why} ({log})")


def _keep_run(loop, rnd: dict, name: str, rows: list[dict]) -> dict:
    """A red run of Delivery's as red_run.py routes one, on record under its
    name before anything is done about it, so that a round a stop cuts short
    is finished on the same red (`finish_open_round`)."""
    roots = [*loop._sweep_targets(), *(Path(row["repo"]) for row in rows)]
    run = {"run": name, "results": rows,
           "commits": loop._sweep_heads(list(dict.fromkeys(roots)))}
    rnd["reds"] = [kept for kept in rnd["reds"] if kept["run"] != name] + [run]
    loop._save_state()
    return run


def end_left(loop, say: Callable[[str], None] | None = None) -> None:
    """A command of the project's that outlived a driver killed alone ended,
    before it can push what a resume is about to change. `say` takes the lines
    on it in the log's place, for a start that Pilot's halt keeps from being a
    run: it writes none."""
    say = say or loop.log
    folder = loop.slice_dir / "delivery"
    if not folder.is_dir():
        return
    ended, stuck = project_command.end_left(DIR_ENV, folder)
    if ended:
        say("[delivery] ended what the driver before this one had left "
            f"running: pid {', '.join(map(str, ended))}")
    if stuck:
        say("[delivery] could not end what the driver before this one had "
            f"left running: pid {', '.join(map(str, stuck))}. It may still "
            "push")


def finish_open_round(loop) -> None:
    """A resume's first work: what a killed driver left running is ended
    (`end_left`). Then the test-fixer's round a stop left open over one of
    Delivery's reds is finished on the red it was given, before the commit it
    may have made moves the head under the next step. Of a build's red that it
    leaves the slice's the phase goes on record here, since what it measured is
    known to nobody once another suite's phase, on record already, has closed
    the round. A gate's is the operator's question, or has its event where the
    fixer was blocked and the gate passes, and the fixes pass has no phases."""
    end_left(loop)
    for rnd in _rounds(loop)[-1:]:
        for run in rnd["reds"] if rnd["outcome"] is None else ():
            for row in run["results"]:
                rec, push = loop._suite_fixer(row), _push_of(rnd, run)
                if rec is None:
                    continue
                gate = push is None and loop._pass_repos is None
                if "as" not in rec:
                    with _looked_at_again(loop, push):
                        loop._fix_sweep_red(
                            run["run"], row, rec,
                            (lambda rnd=rnd, row=row: _passes(loop, rnd, row))
                            if gate else None)
                if gate and row.get("passed") \
                        and not red_run.phases_for(loop.state, row):
                    _tell_blocked(loop, run, row)
                if push is not None and push["outcome"] is None \
                        and loop._pass_repos is None \
                        and not red_run.phases_for(loop.state, row) \
                        and red_run.course(loop, run, row) == red_run.PHASE:
                    red_run.plan(loop, run["run"], [row])


def _push_of(rnd: dict, run: dict) -> dict | None:
    """The push whose build the red `run` of this round is, None for a run of
    its gate. A build's rows have the log of the command that followed it."""
    logs = {row["log"] for row in run["results"] if "build" in row}
    return next((row for row in rnd["pushes"]
                 if (row["follow"] or {}).get("log") in logs), None)


@contextlib.contextmanager
def _looked_at_again(loop, push: dict | None):
    """A test-fixer that answers `blocked` on a build names something outside
    the tree. Its push is closed as red, and once that is put right the resume
    follows the commit afresh (`_owed`), and has it built again where nobody
    did (`_build_again`)."""
    try:
        yield
    except Bailout as bail:
        if push is not None and bail.reason == "blocked":
            push["asked"] = _merged(loop)
            _ended(loop, push, RED)
        raise


# -- the project's checks before a push ----------------------------------------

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


# -- the push, and what it started ---------------------------------------------

# What a repo is owed (`_owed`): the push itself, the wait on one that is out,
# or that wait afresh, on a commit whose build went red.
PUSH, FOLLOW, AFRESH = "push", "follow", "afresh"


def _last_push(loop, root: Path) -> tuple[dict, dict] | tuple[None, None]:
    """The last push of `root` on record, and the round it was made in."""
    return next(((rnd, row) for rnd in reversed(_rounds(loop))
                 for row in reversed(rnd["pushes"])
                 if row["repo"] == str(root)), (None, None))


def _open_push(loop, root: Path) -> bool:
    """Whether a push of `root` went out and has not been followed to its
    end."""
    _, row = _last_push(loop, root)
    return row is not None and row["pushed"] and row["outcome"] is None


def _next(loop, rnd: dict) -> tuple[Path, str, dict | None] | None:
    """The first repo in the push order that is owed something: (it, its base,
    its push to follow, or None where it is owed the push itself). None where
    nothing is.

    A commit whose build went red is followed afresh once nothing of its own
    repo's is left to push: a phase that found nothing to change there, one
    whose fix went into another repo, what a `blocked` test-fixer named put
    right, or the build the operator asked for. A fix in another repo goes out
    ahead of whatever that repo is owed itself (`_fix_first`).

    Once everything is out, a push that nobody followed to its end, and a rollout
    that failed in a round before this one, are looked at (`_again`)."""
    for root, base in _repos(loop, out=True):
        if str(root) not in rnd.get("only", (str(root),)):
            continue
        owed, row = _owed(loop, rnd, root, base)
        if owed is None:
            continue
        if owed != FOLLOW and (first := _fix_first(loop, rnd, root)):
            return first
        if owed != AFRESH:
            return root, base, row
        return root, base, _afresh(loop, rnd, root, base, row)
    if row := _again(loop, rnd):
        root, base = Path(row["repo"]), row["base"]
        _record(loop)["unsettled"][row["repo"]] = {
            "from": row["from"], "commit": row["commit"]}
        return root, base, _afresh(loop, rnd, root, base, row)
    return None


def _afresh(loop, rnd: dict, root: Path, base: str,
            row: dict | None) -> dict:
    """A push to follow for a commit that is on origin and was not followed to
    its end, `row` the repo's last push: that same commit's again, with what
    the command that pushed it said, or, where origin has gone on, that of
    whoever pushed what it holds of the base now."""
    head = _out_there(loop, root, base)
    was = row if row is not None and row["pushed"] else {}
    failed = was.get("outcome") == FAILED
    if was.get("commit") == head or was.get("outcome") in (FAILED, OVERTAKEN):
        head = was["commit"]
        mine = {key: was[key] for key in ("from", "commit", "by", "push")
                if key in was}
    else:
        seen = _record(loop)["unsettled"][str(root)]
        mine = {"from": seen["from"], "commit": head, "by": "another hand"}
    fresh = {"repo": str(root), "base": base, "pushed": True,
             "push": None, "follow": None, "outcome": None, **mine}
    rnd["pushes"].append(fresh)
    loop._save_state()
    loop.log(f"[delivery] {head[:12]} of {root.name} is on origin"
             + (", pushed by another hand" if "by" in fresh else "")
             + (", and its rollout failed: looked at again now that the rest "
                "is out" if failed else
                ", and a later push overtook it before it was followed: "
                "followed now" if was.get("outcome") == OVERTAKEN else
                ", and was not followed to a green build: followed now"))
    return fresh


def _owed(loop, rnd: dict, root: Path, base: str
          ) -> tuple[str | None, dict | None]:
    """What `root` is owed, and its last push. A push on record with no
    outcome is closed here where a later commit overtook it, or where the round
    it is of is over: its commit is then followed afresh, as a push of this
    round, by which alone an answer or a test-fixer finds the build a red is
    of. Origin is asked about one a stop fell behind."""
    _, row = _last_push(loop, root)
    held = str(root) in loop._held_roots()
    more = _slices(loop, root, base)
    if row is not None and row["outcome"] is None:
        if not row["pushed"]:
            while (out := _on_origin(loop, root, row)) is None:
                _refused(loop, rnd, root, base, "nobody can say whether the "
                         "push went out", "origin could not be reached")
            row["pushed"] = out     # a stop fell between the two
            loop._save_state()
            more = _slices(loop, root, base)
        if row["pushed"] and (held or not more) and any(
                row is mine for mine in rnd["pushes"]):
            return FOLLOW, row
        _close(loop, row)
    if more:
        return (None if held else PUSH), None
    if str(root) in _record(loop)["unsettled"]:
        return AFRESH, row
    return None, row


def _close(loop, row: dict) -> None:
    """The end of a push that a later one overtook, or whose round is over."""
    _ended(loop, row, NOT_PUSHED if not row["pushed"] else
           RED if (row["follow"] or {}).get("exit") == BUILD_RED else OVERTAKEN)


# -- a red build's fix in another repo -----------------------------------------

def _reds(loop, root: Path) -> list[tuple[dict, dict]]:
    """The red builds of `root` that no good end came after, each with the round
    it was pushed in, the first one first. Later pushes that did not go out or
    were overtaken say nothing of them."""
    out: list[tuple[dict, dict]] = []
    for rnd in _rounds(loop):
        for row in rnd["pushes"]:
            if row["repo"] == str(root) and row["outcome"] == RED:
                out.append((rnd, row))
            elif row["repo"] == str(root) and row["outcome"] in SETTLED:
                out = []
    return out


def _red_left(loop) -> bool:
    """Whether a red build is open behind a round that the acceptance session
    delivers since origin could not be taken in: the session pushes what is
    left, and the driver alone has a commit built again."""
    rounds = _rounds(loop)
    return bool(rounds) and rounds[-1]["outcome"] == BY_AGENT \
        and loop.cfg.follows and not _plan_order(loop).by_hand \
        and any(_reds(loop, root) for root, _ in _repos(loop, out=True))


def _menders(loop, reds: list[tuple[dict, dict]]) -> list[str]:
    """The phases that can hold the fix of a build that has been red since the
    first of `reds`: each that merged since, but for a red phase of another
    red."""
    runs = {run["run"] for rnd, red in reds for run in rnd["reds"]
            if _push_of(rnd, run) is red}
    return [pid for pid in _since_round(loop, reds[0][0])
            if (rec := red_run.phase(loop.state, pid)) is None
            or rec["sweep"] in runs]


def _fix_first(loop, rnd: dict, root: Path
               ) -> tuple[Path, str, dict | None] | None:
    """The repo that goes out before `root` is owed anything more, as `_next`
    gives it: `root`'s build is red and the fix is in that repo, a phase's or one
    that somebody committed there by hand (`_remedies`), and has come to no good
    end there yet: it is still to be pushed or followed, or its own build is red.
    No build of `root`'s is green without it, so it goes first whatever the
    plan's order says. The fix is looked for from the first of `root`'s red
    builds in a row on: a later look at the same red finds it there already.

    What else is unpushed there goes out with it, but where somebody put the fix
    on origin alone: then that push is followed first. Where the plan has `root`
    ahead of that repo, those commits may need the build that is red, which is
    what the order is for: then the operator is asked once
    (`_ask_order`)."""
    reds = _reds(loop, root)
    if not reds or loop._pass_repos is not None:
        return None
    phases = _menders(loop, reds)
    order = [named.resolve() for named in _plan_order(loop).roots]
    for other, base in _repos(loop, out=True):
        if other == root or str(other) not in rnd.get("only", (str(other),)):
            continue
        was = (reds[0][1].get("stood") or {}).get(str(other), (None, None))[0]
        if not (fix := _remedies(loop, other, base, was, phases)):
            continue
        ahead = _unpushed(loop, other, base, "--no-merges")
        _, last = _last_push(loop, other)
        if fix.isdisjoint(ahead) and not (
                last and last["pushed"] and last["outcome"] == RED):
            # it is out already, and the rest of that repo has its own turn
            if last and last["pushed"] and last["outcome"] is None:
                return other, base, last if any(
                    last is mine for mine in rnd["pushes"]) else _afresh(
                        loop, rnd, other, base, last)
            continue
        owed, row = _owed(loop, rnd, other, base)
        if owed is None:
            continue
        since = _since(loop, other, base, was)
        rest = [sha for sha in ahead if sha not in since
                and (not loop._is_shared(other)
                     or slice_commits.mine(loop, other, [sha]))]
        here = order.index(root.resolve()) if root.resolve() in order else None
        there = order.index(other.resolve()) if other.resolve() in order \
            else len(order)
        if rest and here is not None and here < there and not any(
                str(other) in red.get("ahead_of_order", ())
                for _, red in reds):
            _ask_order(loop, root, reds[-1][1], other,
                       [sha for sha in ahead if sha in fix], rest)
        loop.log(f"[delivery] {other.name} comes before {root.name}, whose "
                 "build is red: it holds the fix")
        return other, base, (_afresh(loop, rnd, other, base, row)
                             if owed == AFRESH else row)
    return None


def _ask_order(loop, root: Path, red: dict, other: Path, fix: list[str],
               rest: list[str]) -> None:
    """Stop the run where what can be the `fix` of `root`'s red build is in
    `other`, with commits that the plan's order has go out after `root` (exit
    4). It costs no stop more: `other`'s push starts no build of `root`'s, so
    the run would stop on that red build behind it, and here the answer is given
    for both (`asked`, by which the resume has it built again). A plain resume
    is the recommendation."""
    def named(shas: list[str]) -> str:
        return "\n".join(
            "- " + loop.git("log", "-1", "--format=%s (`%h`)", sha, root=other)
            for sha in shas[:10]) + (f"\n- and {len(shas) - 10} more"
                                     if len(shas) > 10 else "")

    count = f"{len(rest)} other commit{'s' if len(rest) > 1 else ''}"
    # a phase was made for the red; what a person committed says not why
    phased = slice_commits.mine(loop, other, fix, found=False)
    what = ("Its fix was committed in" if phased else
            "Since then somebody committed what may be its fix in")
    those = "that one commit" if len(fix) == 1 else "those commits"
    stop = Bailout(
        "delivery_red", question=True,
        details=f"the build of {red['commit'][:12]} in {root} is red, and "
                f"{'its fix' if phased else 'what may be its fix'} is in "
                f"{other}, unpushed ({', '.join(sha[:12] for sha in fix)}), "
                f"with {count} of the slice's "
                f"that plan.md's `## Push order` has go out after {root.name}. "
                f"The resume pushes {other.name} first, unless the fix is on "
                f"origin by then, and has {root.name} built again.",
        asks=[{
            "kind": "decision",
            "headline": f"Push {other.name} ahead of {root.name}, whose build "
                        "waits for a fix there",
            "body": f"The build of {root.name} is red. {what} "
                    f"{other.name}:\n\n{named(fix)}\n\n"
                    f"No build of {root.name} is green before its fix is on "
                    "origin. The plan has "
                    f"{root.name} go out and build first, and {other.name} "
                    f"holds {count} that would go out with it.\n\n"
                    f"I recommend pushing {other.name} first: it is the one "
                    "way that needs nothing of you. What it takes along may "
                    f"need the build of {root.name} that is still to come. "
                    "Its rollout then fails until that build is out, and that "
                    "costs one more round of acceptance.\n\n"
                    f"What {other.name} would take along:\n\n{named(rest)}",
            "options": [
                {"label": f"Push {other.name} first",
                 "line": f"All of it goes out, ahead of the plan's order. Then "
                         f"the driver has {root.name} built again."},
                {"label": "I push the fix alone",
                 "line": f"You put {those} ("
                         + ", ".join(f"`{sha[:12]}`" for sha in fix)
                         + f") on {other.name}'s origin. "
                         f"The driver then has {root.name} built again, and "
                         f"the rest of {other.name} goes out after it."},
                {"label": "Stop the slice",
                 "line": f"The run stays stopped here, with {root.name}'s push "
                         "on origin and its build red."}],
            "recommend": f"Push {other.name} first"}])
    # saved with the bail's own record: a run killed before that asked nobody
    red.setdefault("ahead_of_order", []).append(str(other))
    _asks(loop, red)
    raise stop


def _stops(loop) -> list[dict]:
    """The stops on record, the run's, or the fixes pass's while it
    delivers."""
    return (loop.state.get("bailouts") if loop._pass_repos is None
            else loop.state["fixes"].get("stops")) or []


def _asks(loop, row: dict) -> None:
    """The red build of `row` is what the stop now on its way asks about:
    `asked`, how many phases had merged, and `stop`, which one on record that
    is."""
    row.update(asked=_merged(loop), stop=len(_stops(loop)) + 1)


def _asked(loop, row: dict) -> bool:
    """Whether the operator was asked about the red build of `row`. A driver
    that was stopped before the stop was on record, or before its exit put the
    question (`RunLoop._note_untold`), asked nobody, and nobody's answer is
    another build."""
    stops, n = _stops(loop), row.get("stop", 0)
    return "asked" in row and len(stops) >= n and not (
        n and stops[n - 1].get("untold"))


def _on_origin(loop, root: Path, row: dict) -> bool | None:
    """Whether the commit of the push `row` is on origin, asked of origin
    itself; None where it cannot be reached. That is how the driver knows that
    a push went out, whatever the command that made it exits with: PilotApp's
    roll check exits other than 0 after a push that went out, for a read that
    failed or a roll that was late, and a `git push` whose connection drops
    once the ref has moved says that it failed."""
    try:
        loop._fetch_origin(root)
    except Bailout as e:
        loop.log(f"[delivery] {root.name}: origin could not be asked — "
                 + " ".join(e.details.split())[:300])
        return None
    return loop.git_ok("merge-base", "--is-ancestor", row["commit"],
                       f"refs/remotes/origin/{row['base']}", root=root)


def _send(loop, rnd: dict, root: Path, base: str, row: dict | None,
          road: Road) -> str | None:
    """The push of `root`, unless `row` is one that is out already, and what
    it started followed to its end. None where the round goes on, else FIXED,
    PHASES or FAILED."""
    if row is None:
        row = _push(loop, rnd, root, base)
        if row is None:
            return None         # it did not go out: origin first, then again
    check_table.tell(loop)
    conf = loop.cfg.delivery_for(root)
    if not conf.follow:
        return _ended(loop, row, PUSHED)
    if (row["follow"] or {}).get("exit") != BUILD_RED:   # else a stop fell
        _follow(loop, rnd, root, base, row, conf.follow)
    code = row["follow"]["exit"]
    if code == DELIVERED:
        return _ended(loop, row, ALL)
    if code == ROLLOUT_FAILED:
        _ended(loop, row, FAILED)
        return FAILED
    return _build_red(loop, rnd, root, row, road)


def _ended(loop, row: dict, outcome: str) -> None:
    if outcome == ALL:      # first: a stop between the two has it followed again
        _came_through(loop, row)
    row["outcome"] = outcome
    if outcome in SETTLED:
        _record(loop)["unsettled"].pop(row["repo"], None)
    loop._save_state()


def _push(loop, rnd: dict, root: Path, base: str) -> dict | None:
    """The push of what goes out to `root`'s base, through the project's wrapper
    where it names one: its row, or None where it did not go out, or nobody can
    say. Then the round takes origin again, which most often moved, and pushes
    once more (`_refused`). It is of the commit that was gated and read, and of
    no branch, which somebody may have committed on since."""
    tip, head = ends = _ends(loop, root, base)
    loop._halt_point(f"before pushing {base} in {root}")
    row = {"repo": str(root), "base": base, "from": tip, "commit": head,
           "pushed": False, "push": None, "follow": None, "outcome": None}
    rnd["pushes"].append(row)
    loop._save_state()
    wrapper = loop.cfg.delivery_for(root).push
    if wrapper:
        row["push"] = _command(loop, rnd, root, base, ends, "push", wrapper,
                               on=row)
        out = _on_origin(loop, root, row)
        said = f"`{wrapper}` ended with {_exited(row['push'])}"
        output = f"output in {row['push']['log']}"
    else:
        code, printed = loop._git_attempt(
            "push", "origin", f"{head}:refs/heads/{base}", root=root)
        out = code == 0 or _on_origin(loop, root, row)
        said, output = (f"`git push origin {head[:12]}:{base}` exited {code}",
                        printed.strip())
    row["pushed"] = bool(out)
    if row["pushed"]:
        rnd["refused"].pop(str(root), None)
        loop._save_state()
        loop.log(f"[delivery] pushed {base} in {root}, {head[:12]}"
                 + (f" — {said}" if wrapper or code else ""))
        return row
    if out is not None:         # else origin is asked again (`_owed`)
        row["outcome"] = NOT_PUSHED
    _refused(loop, rnd, root, base, said, output, row["push"])
    return None


def _refused(loop, rnd: dict, root: Path, base: str, said: str, output: str,
             ran: dict | None = None) -> None:
    """One more try of `root`'s push that did not go out, or that origin could
    not be asked about: PUSH_TRIES in a row stop the run, and so does the first
    of a wrapper's, whose run is `ran`, that hung to the driver's cap, which a
    second would too. A pause before the next where origin has not moved."""
    tries = rnd["refused"][str(root)] = rnd["refused"].get(str(root), 0) + 1
    loop.log(f"[delivery] {base} in {root} did not go out, try {tries} of "
             f"{PUSH_TRIES}: {said} — {output[-300:]}")
    if (ran and ran["exit"] is None) or tries >= PUSH_TRIES:
        del rnd["refused"][str(root)]
        loop._save_state()
        raise Bailout(
            "blocked",
            details=f"{base} in {root} did not reach origin in {tries} "
                    f"{'try' if tries == 1 else 'tries'}: {said} "
                    f"({output[-600:]}). Put right what refuses "
                    "it, then resume: the round goes on from this push."
                    + (f"\n\nThe end of its output:\n\n{_tail(ran['log'])}"
                       if ran else ""))
    loop._save_state()
    if not _left_behind(loop, root, base):
        loop._sleep(PUSH_WAIT)


def _left_behind(loop, root: Path, base: str) -> bool:
    """Whether origin holds commits `base` lacks."""
    tip, _ = _ends(loop, root, base)
    return tip is not None and not loop.git_ok(
        "merge-base", "--is-ancestor", tip, loop._line(root, base), root=root)


def _follow(loop, rnd: dict, root: Path, base: str, row: dict,
            cmd: str) -> None:
    """The project's command waited on until it says how the push ended, on
    the row as `follow`. One that could not tell is run once more, but for one
    that hung to the driver's cap, and then the run stops: the resume runs it
    again on the same commit."""
    ends, runs = (row["from"], row["commit"]), 0
    while runs < 2:
        runs += 1
        row["follow"] = None
        loop._save_state()
        ran = _command(loop, rnd, root, base, ends, "follow", cmd,
                       halts=True, lists=True)
        row["follow"] = ran
        loop._save_state()
        if ran["exit"] in FOLLOW_SAID:
            loop.log(f"[delivery] {root.name} at {row['commit'][:12]}: "
                     f"{FOLLOW_SAID[ran['exit']]}")
            return
        if ran["exit"] is None:
            break
    raise Bailout(
        "blocked",
        details=f"`{cmd}` could not tell{', twice,' if runs > 1 else ''} how "
                "the push of "
                f"{row['commit'][:12]} in {root} ended ({_exited(ran)}, output "
                f"in {ran['log']}). The push is out. Put right what kept it "
                "from telling, then resume: it runs again on that commit.\n\n"
                f"The end of its output:\n\n{_tail(ran['log'])}")


# -- a red build ---------------------------------------------------------------

def _build_red(loop, rnd: dict, root: Path, row: dict,
               road: Road) -> str | None:
    """A red build, sent its way as a red full test run is (red_run.py): the
    tests the project's command listed are run here, and each suite red again
    is a row of that run; with none, the build itself is the one row, for the
    test-fixer with its log. A suite gets one round of the test-fixer's here a
    build, the gate's apart.

    A red the operator's ruling accepts lets the round go on. One that is
    noted does not: the build deployed nothing, and nothing is left to push
    that would start another, so it is the operator's question
    (`delivery_red`). So is a suite red in a second build of the same code
    after its red phase: that phase found nothing to change in this repo, and
    a second would find no more. One that shows first in that second build
    still gets its fixer and its phase. The resume follows the same commit
    afresh, and where it is still red with nothing merged since, the operator
    wants it built again (`_build_again`), but for a repo the plan came to hold
    over the stop, whose push would not go out: they are asked again.

    Where every repo stood as the build was found red is kept on its push
    (`stood`): what comes into another one after that can be its fix
    (`_fix_first`).

    The lease is let go before anything looks into the red: a red build left
    the stage as it was, and a test-fixer's round can take an hour."""
    row.setdefault("stood", _stands(loop))
    before = [other for kept in _rounds(loop) for other in kept["pushes"]
              if other is not row and other["repo"] == row["repo"]
              and other["outcome"] == RED and "again" not in other
              and _tree(loop, root, other) == _tree(loop, root, row)]
    asked = next((other for other in reversed(before)
                  if other["commit"] == row["commit"] and _asked(loop, other)
                  and other["asked"] == _merged(loop)), None)
    if asked and not _waived(loop, asked) \
            and str(root) not in loop._held_roots():
        _build_again(loop, root, row)
        return FIXED
    # a question that a kill kept from being put is put on the same red
    nth = 1 + sum(1 for other in before if other in rnd["pushes"]
                  and ("asks" not in other or _asked(loop, other)))
    name = (f"Delivery r{rnd['round']}'s build {nth if nth > 1 else ''}".strip()
            + f" of {root.name} at {row['commit'][:12]}")
    run = next((kept for kept in rnd["reds"] if kept["run"] == name), None)
    if run is None:
        loop.devlock.release(loop.log)
        run = _keep_run(loop, rnd, name, loop._build_rows(
            root, row["commit"], row["follow"],
            f"r{rnd['round']} build" + (f" {nth}" if nth > 1 else "")))
    rows = [r for r in run["results"] if not loop._build_accepted(r)]
    if not rows:
        loop.log(f"[delivery] {name} is red, accepted by plan.md's `## Driver "
                 "rulings` — the round goes on")
        return _ended(loop, row, ACCEPTED)
    loop.devlock.release(loop.log)
    routed = [r for r in rows if not red_run.phases_for(loop.state, r)] \
        if before else rows
    if routed:
        with _looked_at_again(loop, row):
            phased = road.build_red(loop, run, routed)
        if phased or any(red_run.fixed(loop, run, r, loop._suite_fixer(r))
                         for r in rows):
            _ended(loop, row, RED)
            return PHASES if phased else FIXED
    row["asks"] = True
    _ended(loop, row, RED)
    try:
        road.ask_build(loop, name, root, row, rows, any(
            _asked(loop, other) and other["commit"] != row["commit"]
            for other in before))       # a later look is no second build
    except Bailout:
        _asks(loop, row)
        raise


def _tree(loop, root: Path, row: dict) -> str:
    """The code a push of `root` carried, whichever commit brought it: an
    empty commit that has a red one built again is the same."""
    return loop.git("rev-parse", f"{row['commit']}^{{tree}}", root=root)


def _waived(loop, push: dict) -> bool:
    """Whether the plan's rulings accept by now every red of `push`'s build,
    which stopped the run: the operator answered with one."""
    rows = [row for rnd in _rounds(loop) for run in rnd["reds"]
            if _push_of(rnd, run) is push for row in run["results"]]
    return bool(rows) and all(loop._build_accepted(row) for row in rows)


def _build_again(loop, root: Path, push: dict) -> None:
    """The red commit of `push` built again, by an empty commit on top of its
    base, which goes out as any other: a push has the lease, its wrapper watches
    the roll and its build is followed. A build somebody started by hand has
    none of the three. Made of the base's tree and not through the index, which
    may hold another session's work in a shared repo. Where the base has gone on
    since, over the stop or during the last look, what the slice has there to
    push starts that build, and no other commit is made for it."""
    base, was = push["base"], push["commit"]
    line = loop._line(root, base)
    tip = loop.git("rev-parse", f"refs/heads/{line}", root=root)
    if tip != was and _slices(loop, root, base):
        _ended(loop, push, RED)
        loop.log(f"[delivery] {was[:12]} of {root.name} is still red, and "
                 f"{tip[:12]} stands on it by now: its push starts the build")
        return
    made = loop.git(
        "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m",
        f"Build {was[:12]} again, whose build was red (slice "
        f"{loop.slice_num})", root=root)
    push["again"] = made        # a second look at that build, not another
    loop._save_state()          # first: in a shared repo it is ours by this
    loop.git("update-ref", f"refs/heads/{line}", made, tip, root=root)
    _ended(loop, push, RED)
    loop.log(f"[delivery] {was[:12]} of {root.name} is still red, and what the "
             f"run stopped on was answered: built again, by the empty commit "
             f"{made[:12]} on top of it")


def _here(r: dict) -> str:
    """What the driver's own runs of a build's red came to, for the question
    and its details."""
    if r["component"]:
        return "red here too"
    if red_run.passed_again(r):
        return "every test it listed passed here"
    return f"none of it could be run here: {r['build']['why']}"


def _build_facts(loop, name: str, rows: list[dict]
                 ) -> tuple[list[str], list[str], bool]:
    """What is known of a red build nobody settled, for the question on it:
    its body's paragraphs, the end of what the command that followed the build
    said first, since that alone knows what the stage came to; a line of
    details per row; and whether a test-fixer had it."""
    body, details, fixer = [red_run.build_said(rows[0])], [], False
    for r in rows:
        evidence, measured = loop._red_facts(r)
        rec = loop._suite_fixer(r)
        body.append("\n".join(evidence))
        if measured:
            body.append(f"What was measured: {measured}")
        if rec:
            fixer = True
            body.append(red_run.fixer_said(rec, name))
        details.append(f"- {red_run.suite(r)}: {_here(r)}")
    return body, details, fixer


def _why_again(row: dict) -> str:
    """Why another build of the same commit may be green: what the driver's
    own runs of `row`, a red of the build that no component shows here, came
    to."""
    return ("I recommend another build of the same commit: "
            + (f"{_here(row)}, so it may be a race or something of the "
               "build's own." if red_run.passed_again(row) else
               "nothing shows that the code is at fault, and a second build "
               "says whether the red comes back."))


BUILD_AGAIN = {
    "label": "Build it again",
    "line": "The driver pushes an empty commit on top of it, with the devlock "
            "held and the push's own check, and follows the build that starts."}


def _ask_build(loop, name: str, root: Path, row: dict, rows: list[dict],
               rebuilt: bool) -> None:
    """Stop the run on a red build nobody settled (exit 4), `rebuilt` where
    the run stopped on a build of this very code before. The
    recommendation is another build until one came out red as well, but where
    the tests are red here and no phase has looked at them: a phase that
    changed nothing here found nothing, or put its fix in another repo, and
    neither has had a build since."""
    here = [r for r in rows if r["component"]]
    suites = ", ".join(red_run.suite(r) for r in rows)
    body, details, fixer = _build_facts(loop, name, rows)
    had = {red_run.suite(r): red_run.phases_for(loop.state, r) for r in rows}
    phased = [pid for ids in had.values() for pid in ids]
    others = [suite for suite, ids in had.items() if not ids]
    unsettled = ("the test-fixer did not settle it, and nothing measured makes "
                 "it this slice's" if fixer else
                 "nothing measured makes it this slice's")
    done = ("; ".join(
                f"{red_run.phases_said(ids)}" if len(had) == 1 else
                f"{red_run.phases_said(ids).removesuffix('it')}{suite}"
                for suite, ids in had.items() if ids)
            + (f"; of {', '.join(others)}, {unsettled}" if others else "")
            + f", and nothing more is left to push in {root.name}" if phased
            else unsettled[0].upper() + unsettled[1:])
    if str(root) in loop._held_roots():
        done += (". The plan holds that repo by now, so no build can be "
                 "started there: lift the hold to have one")
    fix, build = "Fix it in this slice", BUILD_AGAIN["label"]
    why = ("I recommend fixing it here: a second build of the same code was "
           "red, so a third would most likely be as well." if rebuilt else
           "I recommend another build of the same commit: it has had none "
           "since that phase." if phased else
           "I recommend fixing it here all the same: the tests are red in this "
           "environment too, so another build would most likely be red as well."
           if here else _why_again(rows[0]))
    raise Bailout(
        "delivery_red", question=True,
        details=f"{name} is red, nobody made it the slice's, and nothing is "
                "left to push that would start another build:\n"
                + "\n".join(details)
                + "\nThe resume follows the same commit again, and has it "
                  "built again where it is still red and no phase merged.",
        asks=[{
            "kind": "decision",
            "headline": f"How the slice goes on after a red build of "
                        f"{root.name}",
            "body": "\n\n".join([
                f"The build of `{row['commit'][:12]}` is red on {suites}. "
                f"{done}. {why}",
                *body]),
            "options": [
                BUILD_AGAIN,
                {"label": fix,
                 "line": "One more phase makes it pass. It is reviewed, the "
                         "docs run again, and the slice is pushed again."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here. The push is on origin, "
                         "and its build red."}],
            "recommend": fix if rebuilt or (here and not phased)
            else build}])


RUN = Road(_gate_red, red_run.route, _hold, _ask_build)


# -- what the acceptance session is told ---------------------------------------

def told(loop) -> str:
    """Delivery as Acceptance's dispatch carries it. Where the driver
    delivered: each repo's pushes with how they ended (`_told_repo`), a failed
    rollout first, and what the driver still pushes or follows. Where the
    session does: why, the plan's order, and what is out already. Under
    either, what the project's checks before the pushes wrote."""
    rounds = _rounds(loop)
    if not rounds:
        return ""
    out, had, handed = _out(rounds)
    ahead = {str(root) for root, _ in _going(loop)}
    said = ""
    if by_driver(loop):
        rows = _told_repos(loop, out.values(), had, handed)
        to_come = _told_to_come(loop)
        rows += to_come + [DELIVERED_HELD.format(root=root, why=why)
                           for root, why in _held_back(loop)]
        said = (DELIVERED_BLOCK if loop.cfg.test_phase
                else DELIVERED_BARE_BLOCK).format(
            first=_told_failed(loop, bool(to_come)),
            rows="\n".join(rows or [DELIVERED_NOTHING]))
        if not loop.cfg.test_phase and (gates := _told_gates(loop)):
            said += DELIVERY_GATES_BLOCK.format(rows="\n".join(gates))
    elif rounds[-1]["outcome"] == BY_AGENT:
        order, why = _plan_order(loop), rounds[-1]["why"]
        said = _told_failed(loop, False)
        if order.roots or why != NO_FOLLOW:
            said += DELIVERY_YOURS.format(
                why=why, order=DELIVERY_ORDER.format(order=", then ".join(
                    map(str, order.roots))) if order.roots else "")
        for block, more in ((DELIVERED_PART_BLOCK, False),
                            (DELIVERED_SO_FAR_BLOCK, True)):
            rows = _told_repos(
                loop, [pushes for repo, pushes in out.items()
                       if (repo in ahead) is more], had, handed)
            if not more and _red_left(loop):
                rows.append(DELIVERED_RED_LEFT.format(repos=", ".join(
                    root.name for root, _ in _repos(loop, out=True)
                    if _reds(loop, root))))
            if rows:
                said += block.format(rows="\n".join(rows))
    elif rounds[-1]["outcome"] == KEPT:
        said = _told_failed(loop, False) + DELIVERY_KEPT
        if rows := _told_repos(loop, out.values(), had, handed):
            said += DELIVERED_PART_BLOCK.format(rows="\n".join(rows))
    if checks := _told_checks(rounds, handed) + _told_unread(loop, rounds):
        said += DELIVERY_CHECKS_BLOCK.format(rows="\n".join(checks))
    return said


def _told_failed(loop, to_come: bool) -> str:
    """The dispatch's first fact where the last push of a repo has a rollout
    that failed: whether something still to go out can cure it, or whether it
    was looked at again with everything out, and the entry in the report that
    the operator reads of it."""
    failed = _broken(loop)
    if not failed:
        return ""
    entries = [row["event"] for row in failed if row.get("event")]
    twice = any(sum(row["outcome"] == FAILED and row["commit"] == last["commit"]
                    for rnd in _rounds(loop) for row in rnd["pushes"]) > 1
                for last in failed)
    return DELIVERED_FAILED.format(
        repos=", ".join(Path(row["repo"]).name for row in failed),
        finding=DELIVERED_FAILED_TO_COME if to_come else
        DELIVERED_FAILED_AGAIN if twice else DELIVERED_FAILED_ONCE,
        entry=DELIVERED_FAILED_ENTRY.format(entries=" and ".join(entries))
        if entries else "")


def _told_to_come(loop) -> list[str]:
    """What a round after this acceptance round pushes, and what it follows: a
    commit another hand pushed, or one whose build is red, that no round has
    had come to its end. Nothing where the project does not push, as the switch
    stands now."""
    if not loop._push_on():
        return []
    rows = []
    for root, base in _repos(loop, out=True):
        owed = _standing(loop, root, base)[1]
        if owed == PUSH:
            rows.append(DELIVERED_WAITS.format(root=root))
        elif owed == FOLLOW:
            late = next((row["commit"] for row in _unseen(loop)
                         if row["repo"] == str(root)), None)
            if str(root) in _record(loop)["unsettled"] or late is None:
                late = _out_there(loop, root, base)
            rows.append(DELIVERED_UNFOLLOWED.format(root=root, base=base,
                                                    commit=late[:12]))
    return rows


def _told_gates(loop) -> list[str]:
    """The last run of the gate before the push in each repo it ran in: a
    session with no procedure doc rules from the suites, and the full test
    run's logs are of an older tree."""
    last = {row.get("repo", str(loop.repo_root)): row
            for row in loop.state["history"]
            if row.get("role") == "delivery-gate"}
    return [DELIVERY_GATE_ROW.format(
                root=repo, outcome=row["outcome"],
                log=loop.slice_dir / f"delivery_gate_r{row['round']}.log")
            for repo, row in sorted(last.items())]


def _out(rounds: list[dict]) -> tuple[dict[str, list[dict]], set, set]:
    """(each repo's pushes that reached origin, in the order they went out,
    one row a commit, as it was last followed; the repo and commit of those
    that an acceptance round which ended was handed, as they ended; and of
    those it was handed at all, one that was followed again since among them).
    A session is told of all of them: the last one's build may have had nothing
    to do, and then what rolled the stage, what its wrapper found and what was
    recorded before it are an earlier one's."""
    ruled = max((n for n, rnd in enumerate(rounds) if "tested" in rnd),
                default=-1)
    out: dict[str, dict[str, dict]] = {}
    had, handed = set(), set()
    for n, rnd in enumerate(rounds):
        for row in rnd["pushes"]:
            if row["pushed"]:       # a later look keeps the push's place
                out.setdefault(row["repo"], {})[row["commit"]] = row
                at = row["repo"], row["commit"]
                (had.add if n <= ruled else had.discard)(at)
                if n <= ruled:
                    handed.add(at)
    return ({repo: list(rows.values()) for repo, rows in out.items()}, had,
            handed)


def _told_repos(loop, repos, had: set[tuple], handed: set[tuple]
                ) -> list[str]:
    """The rows on `repos`, each the list of its pushes: the last one's, then
    each one's before it, the latest first."""
    rows, earlier = [], False
    for pushes in repos:
        *before, last = pushes
        rows += [_told_row(loop, row, before=row is not last,
                           had=(row["repo"], row["commit"]) in had,
                           handed=(row["repo"], row["commit"]) in handed)
                 for row in (last, *reversed(before))]
        earlier = earlier or bool(before)
    return [*rows, *([DELIVERED_EARLIER] if earlier else [])]


def _told_checks(rounds: list[dict], handed: set[tuple]) -> list[str]:
    """A row per check of the project's and per range that went out and no
    acceptance round has ruled on, and the last run of each check whatever it
    was over. One that held a push is told by neither: it has run again since,
    or an answer retired it."""
    ran = [check for rnd in rounds for check in rnd["checks"]
           if check["exit"] == 0]
    last = {(c["repo"], c["cmd"]): c for c in ran}
    out = {(row["repo"], f"{row['from'] or ''}..{row['commit']}")
           for rnd in rounds for row in rnd["pushes"]
           if row["pushed"] and (row["repo"], row["commit"]) not in handed}
    shown = {(c["repo"], c["cmd"], c["range"]): c for c in ran
             if (c["repo"], c["range"]) in out
             or c is last[c["repo"], c["cmd"]]}
    return [DELIVERY_CHECK_ROW.format(
                cmd=c["cmd"], root=c["repo"], log=c["log"], dir=c["dir"],
                commit=c["range"].partition("..")[2][:12])
            for c in shown.values()]


def _told_unread(loop, rounds: list[dict]) -> list[str]:
    """A row per repo the session has to push that no check of the project's
    reads. Of a push of the driver's its own row says it (`_told_row`)."""
    if rounds[-1]["outcome"] != BY_AGENT:
        return []
    return [DELIVERY_UNREAD_ROW.format(root=root, why=why)
            for root, _ in _going(loop)
            if (why := check_table.unread(loop, root))]


def _held_back(loop) -> list[tuple[Path, str]]:
    """The repos the plan holds that have commits origin lacks, each with its
    reason. One held after its push went out holds nothing back."""
    held = loop._held_roots()
    return [(root, held[str(root)]) for root, base in loop._touched_roots()
            if str(root) in held and _slices(loop, root, base)]


def _told_row(loop, row: dict, before: bool = False, had: bool = False,
              handed: bool = False) -> str:
    """A push as the session is told of it: a repo's last one, or one `before`
    it, of which the end alone is said where an acceptance round `had` it: what
    its commands found is that round's, ruled on. Of one that was followed
    again since such a round was `handed` it, the new end is news, and what its
    wrapper found is not."""
    late = row["outcome"] == ALL and any(
        was["outcome"] == FAILED and (was["repo"], was["commit"])
        == (row["repo"], row["commit"])
        for rnd in _rounds(loop) for was in rnd["pushes"])
    ended = {ALL: "and what the push started is over, with nothing red"
                  + (", its rollout, which had failed, come through since"
                     if late else ""),
             PUSHED: "and NO COMMAND FOLLOWS what a push of this repo starts"
                     + ("" if had else
                        ": a wait your procedure doc orders for it is yours"
                        if loop.cfg.test_phase else
                        ": nobody knows how its build ended, if it has one"),
             FAILED: "its build green and its ROLLOUT FAILED or never came",
             RED: "its BUILD RED",
             ACCEPTED: "its BUILD RED, accepted by the operator's ruling"
             }.get(row["outcome"], "NOT FOLLOWED to the end of its build")
    facts = ""
    wrapper = loop.cfg.delivery_for(Path(row["repo"])).push
    if handed:
        pass
    elif row["push"] and row["push"].get("cut"):
        facts += (f"; the run was stopped while the push command "
                  f"`{row['push']['cmd']}` was at work, and how it ended is not "
                  "known. What it wrote, to its end or not, is in "
                  f"{row['push']['log']}, and its files in "
                  f"{row['push']['dir']}: what it found is yours to rule on, "
                  "and what it did not come to look at is yours to look at")
    elif row["push"]:
        facts += (f"; the push command `{row['push']['cmd']}` ended with "
                  f"{_exited(row['push'])}, its output in "
                  f"{row['push']['log']} and its files in "
                  f"{row['push']['dir']}: what it found is yours to rule on")
    elif wrapper:
        facts += (f"; the push command `{wrapper}` was not run on it, so what "
                  "it looks at across a push nobody saw: that is yours to look "
                  "at")
    if row["follow"] and not had:
        facts += (f"; what the command that followed it said is in "
                  f"{row['follow']['log']}, its files in "
                  f"{row['follow']['dir']}")
    if "by" in row:
        facts += "; it was not the driver that pushed it"
    if not handed and (why := check_table.unread(loop, Path(row["repo"]))):
        facts += f"; NO CHECK of the project's read what it carried: {why}"
    facts = {"commit": row["commit"][:12], "facts": facts,
             "had": DELIVERED_HAD if had else ""}
    if before:
        return DELIVERED_BEFORE.format(ended=ended.removeprefix("and "),
                                       **facts)
    return DELIVERED_ROW.format(root=row["repo"], base=row["base"],
                                ended=ended, **facts)
