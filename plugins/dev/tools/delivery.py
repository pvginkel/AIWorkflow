#!/usr/bin/env python3
"""Delivery: the slice's one push, by the driver, and what the push started
followed to its end (${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § After the last
phase, *Delivery*). No session waits on a build or a rollout.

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
delivered by hand, and where the driver could not take origin in, the test
phase's session pushes and waits instead, as its procedure doc says.

Everything is on record in state.json's `delivery` before it is acted on, so a
resume goes on where the round stood: a push that reached origin is not made
again, and a build is followed again on the commit it is of. What a repo is
owed is read off that record and off origin (`_owed`), never off the push the
driver made alone: a commit someone else pushed has a build too.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import contextlib
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import project_command
import project_config
import red_run
from loop_errors import Bailout
from project_command import DIR_ENV
from run_prompts import (
    DELIVERED_BARE_BLOCK,
    DELIVERED_BEFORE,
    DELIVERED_BLOCK,
    DELIVERED_EARLIER,
    DELIVERED_FAILED,
    DELIVERED_HAD,
    DELIVERED_HELD,
    DELIVERED_NOTHING,
    DELIVERED_PART_BLOCK,
    DELIVERED_ROW,
    DELIVERED_SO_FAR_BLOCK,
    DELIVERED_WAITS,
    DELIVERY_CHECK_ROW,
    DELIVERY_CHECKS_BLOCK,
    DELIVERY_ORDER,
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
# command has a deadline of its own, the build's and the roll's: PilotApp's
# are 80 and 85 minutes. This one is for a command that hangs.
COMMAND_TIMEOUT = 3 * 3600
# How often a `follow` is looked at for Pilot's halt while it runs.
POLL_S = 15
# How often a push that did not go out is made in a round before the run
# stops, and the pause before the next where origin had not moved: a wrapper
# may want the rollout before it over first.
PUSH_TRIES = 3
PUSH_WAIT = 60
# How many rounds in a row may carry nothing but what the test phase's session
# committed behind the one before: each costs a push, a build and a test round.
BEHIND_CAP = 2

# How a round ended (`outcome`): each push followed to its end; the last one's
# rollout failed; the test phase's session pushes; the project does not push;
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

ORDER_RE = re.compile(r"^##\s+Push order\s*$", re.IGNORECASE)
BY_HAND_RE = re.compile(r"^\s*[-*]\s+\**by hand\**\s+—\s+(\S.*?)\s*$",
                        re.IGNORECASE)
ORDER_ROW_RE = re.compile(r"^\s*[-*]\s+\**`?(\S+?)`?\**(?:\s+—\s+\S.*)?$")
# An item of any Markdown list, of which a row is a `-` or `*` one. Its number
# has two digits at most: a line of prose may open with a year or the number
# of a slice.
ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d{1,2}[.)])\s")


def parse_order(text: str) -> tuple[list[str], str | None, list[str]]:
    """(the targets in the order their repos are pushed, why the slice is
    delivered by hand or None, structure errors) from plan.md's `## Push
    order`. A bullet is a target as a phase writes its `Target:`, with or
    without ` — <why>`, or `by hand — <why>`. Prose and comments are ignored.
    A bullet that is neither is an error, and so is an item of a numbered or
    `+` list: an order the driver missed is a push made too early."""
    targets: list[str] = []
    by_hand: str | None = None
    errors: list[str] = []
    in_section = in_comment = False
    for n, line in enumerate(text.splitlines(), 1):
        if in_comment or line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if line.startswith("#"):
            in_section = bool(ORDER_RE.match(line))
            continue
        if not in_section or not ITEM_RE.match(line):
            continue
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
        elif row.group(1) in targets:
            errors.append(f"line {n}: `{row.group(1)}` is in the push order "
                          "twice")
        else:
            targets.append(row.group(1))
    return targets, by_hand, errors


class Order(NamedTuple):
    roots: list[Path]        # the repos named, in the plan's order
    by_hand: str | None      # why the test phase's session delivers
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
                      "and the project runs no test phase, whose session "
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
    have carried when the driver last saw it ahead of origin: there until a
    push that carries it is followed to its end, whoever made that push."""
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
    repo's push did not go out."""
    rounds = _record(loop)["rounds"]
    merged = _merged(loop)
    if rounds and rounds[-1]["outcome"] is None:
        if rounds[-1]["merged"] == merged:
            return rounds[-1]
        rounds[-1].update(outcome=BACK, why="a phase merged since it stopped")
    if not rounds or rounds[-1]["merged"] != merged:
        _record(loop)["behind"] = 0
    rnd = {"round": len(rounds) + 1, "started_at": loop._now(),
           "merged": merged, "accepted": [], "checks": [], "reds": [],
           "pushes": [], "refused": {}, "outcome": None, "why": None}
    rounds.append(rnd)
    loop._save_state()
    loop.log(f"[delivery] round {rnd['round']}")
    return rnd


def _over(loop, rnd: dict, outcome: str, why: str | None = None) -> bool:
    rnd.update(outcome=outcome, why=why)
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
    """Whether the driver delivered in the last round, so that the test
    phase's session owes no push and no wait, and no push check follows it."""
    rounds = _rounds(loop)
    return bool(rounds) and rounds[-1]["outcome"] in (ALL, FAILED)


def owes(loop) -> bool:
    """Whether the loop goes round again before it ends: the pushes are the
    driver's, and a repo has commits of the slice's that origin lacks. A failed rollout
    kept the repos after it from being pushed, and a session can commit after
    the push. More than BEHIND_CAP rounds in a row for the latter stop the
    run, since a session that commits each time would never let it end."""
    if not loop._push_on() or (loop.cfg.test_phase and not by_driver(loop)):
        return False
    left = [root for root, base in _repos(loop) if _slices(loop, root, base)]
    if not left:
        return False
    if any(rnd["outcome"] == ALL for rnd in _rounds(loop)[-1:]):
        record = _record(loop)
        record["behind"] = record.get("behind", 0) + 1
        over = record["behind"] > BEHIND_CAP
        if over:
            record["behind"] = 0
        loop._save_state()
        if over:
            raise Bailout(
                "blocked",
                details="the test phase's session has left commits behind "
                        f"{BEHIND_CAP + 1} deliveries in a row, now in "
                        + ", ".join(map(str, left))
                        + ", and each has its own push, build and test round. "
                          "See why it goes on committing, then resume: they "
                          "are gated and pushed as they stand.")
    return True


def waits(loop) -> bool:
    """Whether a push of the slice's is still to come behind a failed rollout,
    with a test round after it: a criterion that needs it is `owed` to it."""
    return any(rnd["outcome"] == FAILED for rnd in _rounds(loop)[-1:]) \
        and any(_slices(loop, root, base) for root, base in _repos(loop))


def tested(loop) -> None:
    """The test phase ruled on what the last round delivered. A failed rollout
    holds the other repos' pushes until then (`_unlooked`)."""
    for rnd in _rounds(loop)[-1:]:
        rnd["tested"] = loop.state["test_rounds"]
        loop._save_state()


def _unlooked(loop) -> bool:
    """Whether the last round ended on a failed rollout nobody has looked at
    yet: a stop came before the test phase's session, or ended it. That
    session comes first then, and the repos still to be pushed after it. A
    phase merged since, or a commit the driver has not seen before, is
    somebody's answer to it, which has to go out to be one."""
    if not any(rnd["outcome"] == FAILED and "tested" not in rnd
               and rnd["merged"] == _merged(loop)
               for rnd in _rounds(loop)[-1:]):
        return False
    seen = _record(loop)["unsettled"]
    return not any(
        _ends(loop, root, base)[1] != seen.get(str(root), {}).get("commit")
        for root, base in _going(loop) if not loop._is_shared(root))


# -- the repos, and what each would push ---------------------------------------

def _repos(loop, out: bool = False) -> list[tuple[Path, str]]:
    """The code repos of the run the plan does not hold, each with its base:
    those the plan's order names in that order, then the others by path. Given
    `out`, one the plan came to hold after its push went out too: what that
    push started is still to be followed."""
    named = [root.resolve() for root in _plan_order(loop).roots]
    held = loop._held_roots()
    repos = [(root, base) for root, base in loop._touched_roots()
             if str(root) not in held or (out and _open_push(loop, root))]
    return sorted(repos, key=lambda repo: (
        named.index(repo[0].resolve()) if repo[0].resolve() in named
        else len(named)))


def _ahead(loop, root: Path, base: str) -> bool:
    """Whether `base` holds commits `origin` does not, by the refs the last
    fetch left; a base origin has no branch of is ahead whole."""
    if not loop.git("rev-parse", "--verify", "--quiet", f"origin/{base}",
                    root=root, check=False):
        return True
    return loop.git("rev-list", "--count", f"origin/{base}..{base}",
                    root=root) not in ("", "0")


def _going(loop) -> list[tuple[Path, str]]:
    return [(root, base) for root, base in _repos(loop)
            if _ahead(loop, root, base)]


def _slices(loop, root: Path, base: str) -> bool:
    """Whether what `base` holds over its origin is the slice's. In a shared
    repo other sessions commit too, and push what they committed: there it is
    what a round of this run found unpushed and has not settled, or a commit
    one of the run's own sessions reported."""
    if not _ahead(loop, root, base):
        return False
    if not loop._is_shared(root) or str(root) in _record(loop)["unsettled"]:
        return True
    range_ = (f"origin/{base}..{base}" if _ends(loop, root, base)[0]
              else base)
    unpushed = set(loop.git("rev-list", range_, root=root).split())
    return any(commit.sha in unpushed for _, _, made
               in loop._own_commits(loop._landed()[0]) for commit in made)


def _ends(loop, root: Path, base: str) -> tuple[str | None, str]:
    """(origin's commit or None, the base's): the two ends of the range a push
    of `root` would carry."""
    return (loop.git("rev-parse", "--verify", "--quiet",
                     f"refs/remotes/origin/{base}", root=root, check=False)
            or None,
            loop.git("rev-parse", f"refs/heads/{base}", root=root))


# -- the project's commands ----------------------------------------------------

def _command(loop, rnd: dict, root: Path, base: str, ends: tuple, what: str,
             cmd: str, halts: bool = False, lists: bool = False) -> dict:
    """One of the project's commands run on `root`'s push: {cmd, exit, log,
    dir}, `exit` None for one ended at COMMAND_TIMEOUT. Its output is
    `delivery/r<N>/<Repo>_<what>.log` in the slice folder, a second run's
    `…_2.log`, and the folder of that name is the command's own. Given
    `lists`, it has the file for a red build's failing tests as well. Given
    `halts`, Pilot's halt ends it: a `follow` only reads, and can be started
    again."""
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
    return {"cmd": cmd, "exit": code, "log": str(log_path), "dir": str(own)}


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


def _tail(log: str, lines: int = 40, chars: int = 4000) -> str:
    """The end of a command's output as a document quotes it."""
    try:
        text = Path(log).read_text(errors="replace")
    except OSError:
        return "> (its output cannot be read)"
    said = "\n".join([ln.rstrip() for ln in text.splitlines()
                      if ln.strip()][-lines:])[-chars:]
    return ("\n".join(f"> {ln}".rstrip() for ln in said.split("\n"))
            if said else "> (it printed nothing)")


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


def deliver(loop) -> bool:
    """One round of Delivery. True where the loop goes round again, with the
    lease let go: a red phase was appended, the full test run is red on what
    origin brought, or the plan gained a phase. False once the slice is
    delivered as far as the driver takes it, and the test phase is next.

    The hold is read when the round starts, and again after a test-fixer's
    round, whose session writes in the report too. Everything else is gone
    over in each pass and costs nothing where nothing changed: a gate's
    greens stand on the trees they ran on, and a check on its range."""
    if _unlooked(loop):
        loop.log("[delivery] the last rollout failed and no test round has "
                 "ruled on it: the test phase comes before the other pushes")
        return False
    loop.state["run_phase"] = "delivery"
    rnd = _open_round(loop)
    if any(row["outcome"] == FAILED for row in rnd["pushes"][-1:]):
        return _failed(loop, rnd)       # a stop fell before the round's end
    if _answered(loop, rnd):
        return _back(loop, rnd, "the operator's answer is a phase")
    hold = True
    while True:
        if hold:
            loop._owed_hold()
            hold = False
        if loop._push_on() and (loop.state.get("gate_sweep") or {}).get(
                "origin_since") and not loop._full_run_for_push():
            return _back(loop, rnd, ORIGIN_RED)
        stood = {str(root): _ends(loop, root, base)[1]
                 for root, base in _repos(loop)}
        gate = _gate(loop, rnd, RUN)
        if gate == PHASES:
            return _back(loop, rnd, "the gate's red has a phase")
        if gate == FIXED:
            hold = True
            continue
        _checks(loop, rnd, RUN)
        if not loop._push_on():
            loop.log("[delivery] the project does not push — the slice's "
                     "commits stay local")
            return _over(loop, rnd, KEPT)
        took = loop._takes_origin() and loop._take_test_origin()
        if not loop._full_run_for_push():
            return _back(loop, rnd, ORIGIN_RED)
        if took:
            continue
        if _anything_owed(loop) and loop.devlock.configured \
                and not loop.devlock.held:
            if not loop._acquire_devlock(
                    "delivery", loop._origin_while_waiting
                    if loop._takes_origin() else None):
                return _back(loop, rnd, f"{ORIGIN_RED} during the wait for "
                                        "the devlock")
            continue        # origin may have moved up to here
        if not rnd["pushes"] and loop._has_unfinished_phase():
            return _back(loop, rnd, f"the plan gained {loop._unfinished_ids()}")
        if why := _agents_why(loop):
            return _over(loop, rnd, BY_AGENT, why)
        owed = _next(loop, rnd)
        if owed is None:
            _report_holds(loop)
            if loop._has_unfinished_phase():
                return _back(loop, rnd,
                             f"the plan gained {loop._unfinished_ids()}")
            return _over(loop, rnd, ALL)
        root, base, row = owed
        if row is None and _ends(loop, root, base)[1] != stood.get(str(root)):
            loop.log(f"[delivery] {base} moved in {root.name} since the gate "
                     "and the checks: they come first")
            continue
        ended = _send(loop, rnd, root, base, row, RUN)
        if ended == PHASES:
            return _back(loop, rnd, "the build's red has a phase")
        if ended == FAILED:
            return _failed(loop, rnd)
        hold = ended == FIXED


ORIGIN_RED = "the full test run is red on what origin brought"


def _failed(loop, rnd: dict) -> bool:
    """The round over on a failed rollout, which is an event of the close-out
    report: the run goes on over it, and may end `clean` behind it."""
    _rollout_event(loop, rnd["pushes"][-1],
                   "none by itself — acceptance looks at what the stage runs "
                   "before anything else of the slice is pushed, and what it "
                   "found is noted here.")
    if not _going(loop):
        _report_holds(loop)
    return _over(loop, rnd, FAILED)


def _rollout_event(loop, row: dict, consequence: str) -> None:
    """The event of the push `row`, whose rollout failed, once a push."""
    if "event" not in row:
        name, commit = Path(row["repo"]).name, row["commit"][:12]
        row["event"] = loop._report(
            "Notable events", f"The rollout of {name} at {commit} failed",
            f"The slice's push of `{commit}` in `{row['repo']}` is on origin "
            f"with its build green, and `{row['follow']['cmd']}` says that "
            "its rollout failed or did not come (output: "
            f"{row['follow']['log']}).\n\nThe end of that output:\n\n"
            + _tail(row["follow"]["log"]),
            consequence=consequence,
            provenance="witnessed — the project's command that follows a "
                       f"push, {_exited(row['follow'])}")
        loop._save_state()


def _anything_owed(loop) -> bool:
    """Whether a push or the wait for one is still to come, which is what the
    lease is for: a push of the driver's or, where the session delivers, of
    the session's. With neither, the test phase takes it itself. Each repo
    that is ahead of its origin goes on record as `unsettled` here, in every
    pass that comes this far."""
    unsettled = _record(loop)["unsettled"]
    for root, base in _going(loop):
        ends = dict(zip(("from", "commit"), _ends(loop, root, base),
                        strict=True))
        if unsettled.get(str(root)) != ends:
            unsettled[str(root)] = ends
            loop._save_state()
    return any(str(root) in unsettled for root, _ in _repos(loop, out=True))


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


def _agents_why(loop) -> str | None:
    """Why the test phase's session delivers this round; None where the driver
    does. In a project that runs no test phase the session has no procedure
    to deliver by: there a repo the driver cannot take origin into stops the
    run."""
    left = _left(loop)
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
    if not loop.cfg.follows:
        return "the project names no command that follows a build"
    if by_hand := _plan_order(loop).by_hand:
        return f"the plan has it delivered by hand: {by_hand}"
    if left:
        return "origin was not taken in: " + "; ".join(
            f"{root.name}, {why}" for root, why in left)
    return None


def _left(loop) -> list[tuple[Path, str]]:
    """The repos owed a push whose origin holds commits their base lacks,
    after the driver's take: each with why it left them out."""
    out = []
    for root, base in _going(loop):
        tip, _ = _ends(loop, root, base)
        if tip is None or loop.git_ok("merge-base", "--is-ancestor", tip,
                                      base, root=root):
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
    the full test run (`RunLoop._run_doc_gate`). None once each is green."""
    for root in loop._sweep_targets():
        while red := _gate_run(loop, rnd, root):
            way = road.gate_red(loop, rnd, root, *red)
            if way is not None:
                return way
    return None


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


def _gate_args(loop, rnd: dict, root: Path) -> dict:
    """What each run of the gate in `root` is given: its names, and the reds
    this round passes over on the tree as it is."""
    tree = loop._tree_now(root)
    return {"stem": "delivery_gate", "role": "delivery-gate",
            "label": "[delivery]", "root": root,
            "older": {rec["cmd"]: rec["log"] for rec in rnd["accepted"]
                      if (rec["repo"], rec["tree"]) == (str(root), tree)}}


def _gate_run(loop, rnd: dict, root: Path) -> tuple[str, Path, int] | None:
    """One run of the gate in `root`: None where it is green, else the command
    it stopped on, the log and the byte its output starts at. A run after a
    red one goes over the paths of both (`_red_doc_selection`): a fix can take
    a change back and leave the red test out of its own selection."""
    at: dict = {}
    with _counted(loop, root) as ds:
        green, log = loop._run_doc_gate(
            ds, at=at, **_gate_args(loop, rnd, root),
            **loop._red_doc_selection(ds))
    return None if green else (at["cmd"], Path(log), at.get("start", 0))


def _gate_red(loop, rnd: dict, root: Path, cmd: str, log: Path,
              start: int) -> str | None:
    """A red of the gate, sent its way. None where the gate goes on over it,
    on this tree (`_passed_over`). A suite that had its red phase is not let
    through as older: red again after it is the operator's.

    Any other is taken as the slice's. A suite goes to the test-fixer, one
    round a round of Delivery's, and what it does not settle is the operator's
    question. A `lint`, a `build` and a suite in a shared repo no fixer may
    take: each gets a red phase, and after that the question."""
    row = _gate_row(rnd, root, cmd, log)
    had = red_run.phases_for(loop.state, row)
    if _passed_over(loop, rnd, root, row, cmd, log, start, not had):
        return None
    run = _keep_run(loop, rnd, f"Delivery r{rnd['round']}'s gate", [row])
    fixable = _fixable(loop, row)
    if fixable and _fixer_settles(loop, run, row):
        return FIXED
    if (fixable or had) and not red_run.answered(loop, run, row):
        red_run.ask(loop, run, [row])
    red_run.plan(loop, run["run"], [row])
    red_run.append(loop)
    return PHASES


def _gate_row(rnd: dict, root: Path, cmd: str, log: Path) -> dict:
    """A red command of the gate as red_run.py routes a red."""
    _, _, verb, _, component = cmd.split()
    return {"repo": str(root), "component": component, "verb": verb,
            "outcome": "red", "green": False, "log": str(log), "duration_s": 0,
            "delivery": f"r{rnd['round']} gate", "measured": ""}


def _passed_over(loop, rnd: dict, root: Path, row: dict, cmd: str, log: Path,
                 start: int, older: bool) -> bool:
    """Whether the gate goes on over the red `row`: one the full test run
    noted, one measured as older than what the slice wrote since its suite's
    last full green, where `older` lets that count, or one of another
    session's uncommitted edit in a shared repo. What was measured is on the
    row either way."""
    if row["verb"] == "test":
        if loop._noted_again(root, row["component"], log, start):
            _accept(loop, rnd, root, cmd, log,
                    "the full test run noted that very red")
            return True
        with _counted(loop, root) as ds:
            measured = loop._measure_doc_red(
                ds, log, **_gate_args(loop, rnd, root))
        if measured and measured["older"] and older:
            loop._report_older_doc_red(measured, root)
            _accept(loop, rnd, root, cmd, log,
                    "older than what the slice wrote since")
            return True
        row["measured"] = measured["text"] if measured else ""
    if loop._green_on_commit(root, cmd, log):
        _accept(loop, rnd, root, cmd, log, "green on the commit alone: "
                "it is of another session's uncommitted edit")
        return True
    return False


def _fixable(loop, row: dict) -> bool:
    return row["verb"] == "test" and not loop._is_shared(Path(row["repo"]))


def _fixer_settles(loop, run: dict, row: dict) -> bool:
    """The test-fixer's round on a red suite of the gate, one a round of
    Delivery's: whether it left a fix now. The lease is let go first, since the
    round can take an hour."""
    rec = loop._suite_fixer(row)
    if rec is not None and "as" in rec:
        return False
    loop.devlock.release(loop.log)
    return loop._fix_sweep_red(run["run"], row, rec)["as"] == "clean"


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


def end_left(loop) -> None:
    """A command of the project's that outlived a driver killed alone ended,
    before it can push what a resume is about to change."""
    folder = loop.slice_dir / "delivery"
    if folder.is_dir() and (left := project_command.end_left(DIR_ENV, folder)):
        loop.log("[delivery] ended what the driver before this one had left "
                 f"running: pid {', '.join(map(str, left))}")


def finish_open_round(loop) -> None:
    """A resume's first work: what a killed driver left running is ended
    (`end_left`). Then the test-fixer's round a stop left open over one of
    Delivery's reds is finished on the red it was given, before the commit it
    may have made moves the head under the next step."""
    end_left(loop)
    for rnd in _rounds(loop)[-1:]:
        for run in rnd["reds"] if rnd["outcome"] is None else ():
            for row in run["results"]:
                rec = loop._suite_fixer(row)
                if rec is not None and "as" not in rec:
                    with _looked_at_again(loop, _push_of(rnd, run)):
                        loop._fix_sweep_red(run["run"], row, rec)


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

def _table_was(loop, root: Path) -> tuple[str, ...]:
    """The checks the project's table had for a push of `root` before the slice,
    or before the fixes pass's own commits. The driver reads the table off the
    working tree as it starts, and an agent can have changed it there: a slice
    can add a check to its own push, and take none off (`_before`). The commit
    is the one the slice's work follows in the primary repo (`_slice_start`),
    or, with no phase landed there, the last it shared with origin when the
    driver first asked: once a push is out, origin has the slice's table."""
    home, name = loop.repo_root, project_config.CONFIG_NAME
    was = loop._slice_start(home)
    if was is None:
        held = (_record(loop) if loop._pass_repos is None
                else loop.state["fixes"])
        if "table_at" not in held:
            base = loop._base_branch(home)
            held["table_at"] = loop.git(
                "merge-base", f"refs/remotes/origin/{base}", base, root=home,
                check=False) or None
            loop._save_state()
        was = held["table_at"]
    if was is None or not loop.git_ok("cat-file", "-e", f"{was}:{name}",
                                      root=home):
        return ()
    try:
        return project_config.checks_in(
            loop.git_raw("show", f"{was}:{name}", root=home), home,
            Path(f"{name} at {was[:12]}"))(root)
    except project_config.ConfigError as e:
        raise Bailout(
            "protocol_failure",
            details=f"the project's checks before a push cannot be read as "
                    f"they were before the slice, and nothing is pushed "
                    f"without them: {e}") from None


def _before(loop, root: Path) -> list[str]:
    """The checks before a push of `root`: those the table had before the slice
    (`_table_was`), then what the table has beside them now."""
    return list(dict.fromkeys(
        [*_table_was(loop, root), *loop.cfg.delivery_for(root).before]))


def _unread(loop, root: Path) -> bool:
    """Whether a push of `root` goes out with no check of the project's."""
    return loop.cfg.unchecked(root) and not _table_was(loop, root)


def _dropped(loop, root: Path, cmd: str) -> str:
    """What the stop on a check says of one that the slice took off the table,
    empty for any other."""
    if cmd in loop.cfg.delivery_for(root).before:
        return ""
    return (f"This check is no longer in `{project_config.CONFIG_NAME}`: it was "
            "changed or taken out since the slice began. It still runs before "
            "the slice's own pushes, and what the file says now counts from the "
            "next slice on. Where that was meant and the check cannot run any "
            "more, what it runs is put back until the next slice, or you push "
            "the branch by hand.\n\n")


def _checks(loop, rnd: dict, road: Road) -> None:
    """The project's checks (`_before`), on every repo a push is owed in, over
    the range it would carry; one that passed on that range in this round is
    not run again. The first that exits other than 0 holds the push and stops
    the run (`delivery_hold`): what it found may be in a commit, and the driver
    takes no commit out of merged history."""
    for root, base in _going(loop):
        ends = _ends(loop, root, base)
        over = f"{ends[0] or ''}..{ends[1]}"
        for n, cmd in enumerate(_before(loop, root), 1):
            if any((c["repo"], c["cmd"], c["range"], c["exit"])
                   == (str(root), cmd, over, 0) for c in rnd["checks"]):
                continue
            loop._halt_point(f"before the check of {root.name}'s push")
            ran = _command(loop, rnd, root, base, ends, f"before-{n}", cmd)
            rnd["checks"].append({"repo": str(root), "range": over, **ran})
            loop._save_state()
            if ran["exit"] != 0:
                road.hold(loop, root, base, ran, over)


def unread(loop, roots: list[Path]) -> list[Path]:
    """Those of `roots`, repos a plan targets, that no check of the project's
    reads before their push, in a project that has checks for its others
    (`ProjectConfig.unchecked`): a dry run names them. None where the
    project's file cannot be read, which is preflight's to say: a dry run
    judges the plan alone."""
    try:
        cfg = project_config.load(loop.repo_root)
    except project_config.ConfigError:
        return []
    return [root for root in roots if cfg.unchecked(root)
            and not loop._is_spec_root(root)]


def _held_said(root: Path, base: str, ran: dict, over: str) -> str:
    return (f"`{ran['cmd']}` in {root}, over {base}'s unpushed commits "
            f"({over}): {_exited(ran)}")


# The two answers to a check that holds a push which the check goes by, in a
# run and in the fixes pass alike. One that takes the second knows it by its
# label (project-contract.md § Delivery).
CLEAR = {"label": "Clear it",
         "line": "It is put right by hand, and the check runs again before "
                 "anything goes out."}
ACCEPT = {"label": "Accept it",
          "line": "Nothing it found has to stay back. The check runs again and "
                  "reads this answer, and one that takes none holds the push "
                  "once more."}


def _hold(loop, root: Path, base: str, ran: dict, over: str) -> None:
    said = _held_said(root, base, ran, over)
    out = any(row["pushed"] and row["repo"] == str(root)
              for rnd in _rounds(loop) for row in rnd["pushes"])
    raise Bailout(
        "delivery_hold", question=True,
        details=f"the project's check before the push holds it. {said} "
                f"(output: {ran['log']}). The resume runs the check again, and "
                "nothing more of the slice is pushed before it passes.",
        asks=[{
            "kind": "decision",
            "headline": f"Clear what holds {root.name}'s push, or stop the "
                        "slice",
            "body": f"The project's check before a push did not pass: {said}. "
                    + ("What the slice pushed from that repo before is on "
                       "origin, and these commits are not.\n\n" if out else
                       "Nothing of the slice has gone out from that repo.\n\n")
                    + _dropped(loop, root, ran["cmd"]) + HOLD_ADVICE
                    + f"The end of its output:\n\n{_tail(ran['log'])}",
            "options": [
                CLEAR, ACCEPT,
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
    right, or the build the operator asked for. A fix in another repo goes
    out first, whatever the order says, since no build is green without it."""
    repos = _repos(loop, out=True)
    for root, base in repos:
        owed, row = _owed(loop, rnd, root, base)
        if owed is None:
            continue
        if owed != AFRESH:
            return root, base, row
        red = row is not None and row["outcome"] == RED
        for other, its_base in repos if red else ():
            if other.resolve() in _landed_since(loop, root):
                first, its_row = _owed(loop, rnd, other, its_base)
                if first in (PUSH, FOLLOW):
                    return other, its_base, its_row
        return root, base, _afresh(loop, rnd, root, base, row)
    return None


def _afresh(loop, rnd: dict, root: Path, base: str,
            row: dict | None) -> dict:
    """A push to follow for a commit that is on origin and was not followed to
    its end, `row` the repo's last push: that same commit's again, or, where
    the base has gone on, that of whoever pushed what it holds now."""
    head = _ends(loop, root, base)[1]
    was = row if row is not None and row["pushed"] else {"push": None}
    if was.get("commit") == head:
        mine = {key: was[key] for key in ("from", "commit", "by") if key in was}
    else:
        seen = _record(loop)["unsettled"][str(root)]
        mine = {"from": seen["from"], "commit": head, "by": "another hand"}
    fresh = {"repo": str(root), "base": base, "pushed": True,
             "push": was["push"], "follow": None, "outcome": None, **mine}
    rnd["pushes"].append(fresh)
    loop._save_state()
    loop.log(f"[delivery] {head[:12]} of {root.name} is on origin"
             + (", pushed by another hand" if "by" in fresh else "")
             + ", and was not followed to a green build: followed now")
    return fresh


def _owed(loop, rnd: dict, root: Path, base: str
          ) -> tuple[str | None, dict | None]:
    """What `root` is owed, and its last push. A push on record with no
    outcome is closed here where a later commit overtook it, and origin is
    asked about one a stop fell behind."""
    _, row = _last_push(loop, root)
    held = str(root) in loop._held_roots()
    if row is not None and row["outcome"] is None:
        if not row["pushed"]:
            while (out := _on_origin(loop, root, row)) is None:
                _refused(loop, rnd, root, base, "nobody can say whether the "
                         "push went out", "origin could not be reached")
            row["pushed"] = out     # a stop fell between the two
            loop._save_state()
        if row["pushed"] and (held or not _ahead(loop, root, base)):
            return FOLLOW, row
        _ended(loop, row, NOT_PUSHED if not row["pushed"] else
               RED if (row["follow"] or {}).get("exit") == BUILD_RED
               else OVERTAKEN)
    if held:
        return None, row
    if _ahead(loop, root, base):
        return PUSH, None
    if str(root) in _record(loop)["unsettled"]:
        return AFRESH, row
    return None, row


def _landed_since(loop, root: Path) -> set[Path]:
    """The repos a phase put commits in since the round `root`'s last push was
    made in began."""
    rnd, _ = _last_push(loop, root)
    since = [ps.get("landed") or {} for ps in loop.state["phases"].values()
             if ps.get("status") == "merged"][rnd["merged"] if rnd else 0:]
    return {Path(at["root"]).resolve() for at in since
            if at.get("root") and at.get("base") != at.get("head")}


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
    conf = loop.cfg.delivery_for(root)
    if not conf.follow:
        return _ended(loop, row, PUSHED)
    if (row["follow"] or {}).get("exit") != BUILD_RED:
        _follow(loop, rnd, root, base, row, conf.follow)
    code = row["follow"]["exit"]
    if code == DELIVERED:
        return _ended(loop, row, ALL)
    if code == ROLLOUT_FAILED:
        _ended(loop, row, FAILED)
        return FAILED
    return _build_red(loop, rnd, root, row, road)


def _ended(loop, row: dict, outcome: str) -> None:
    row["outcome"] = outcome
    if outcome in SETTLED:
        _record(loop)["unsettled"].pop(row["repo"], None)
    loop._save_state()


def _push(loop, rnd: dict, root: Path, base: str) -> dict | None:
    """The push of `root`'s base, through the project's wrapper where it names
    one: its row, or None where it did not go out, or nobody can say. Then the
    round takes origin again, which most often moved, and pushes once more
    (`_refused`)."""
    tip, head = ends = _ends(loop, root, base)
    loop._halt_point(f"before pushing {base} in {root}")
    if _unread(loop, root):
        loop.log(f"[delivery] no check of the project's reads {root}'s push: "
                 "`[delivery]` has no entry for it and names none in `others`")
    row = {"repo": str(root), "base": base, "from": tip, "commit": head,
           "pushed": False, "push": None, "follow": None, "outcome": None}
    rnd["pushes"].append(row)
    loop._save_state()
    wrapper = loop.cfg.delivery_for(root).push
    if wrapper:
        row["push"] = _command(loop, rnd, root, base, ends, "push", wrapper)
        out = _on_origin(loop, root, row)
        said = f"`{wrapper}` ended with {_exited(row['push'])}"
        output = f"output in {row['push']['log']}"
    else:
        code, printed = loop._git_attempt("push", "origin", base, root=root)
        out = code == 0 or _on_origin(loop, root, row)
        said, output = (f"`git push origin {base}` exited {code}",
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
    _refused(loop, rnd, root, base, said, output,
             hung=bool(wrapper) and row["push"]["exit"] is None)
    return None


def _refused(loop, rnd: dict, root: Path, base: str, said: str, output: str,
             hung: bool = False) -> None:
    """One more try of `root`'s push that did not go out, or that origin could
    not be asked about: PUSH_TRIES in a row stop the run, and so does the
    first that `hung` to the driver's cap, which a second would too. A pause
    before the next where origin has not moved."""
    tries = rnd["refused"][str(root)] = rnd["refused"].get(str(root), 0) + 1
    loop.log(f"[delivery] {base} in {root} did not go out, try {tries} of "
             f"{PUSH_TRIES}: {said} — {output[-300:]}")
    if hung or tries >= PUSH_TRIES:
        del rnd["refused"][str(root)]
        loop._save_state()
        raise Bailout(
            "blocked",
            details=f"{base} in {root} did not reach origin in {tries} "
                    f"{'try' if tries == 1 else 'tries'}: {said} "
                    f"({output[-600:]}). Put right what refuses "
                    "it, then resume: the round goes on from this push.")
    loop._save_state()
    if not _left_behind(loop, root, base):
        loop._sleep(PUSH_WAIT)


def _left_behind(loop, root: Path, base: str) -> bool:
    """Whether origin holds commits `base` lacks."""
    tip, _ = _ends(loop, root, base)
    return tip is not None and not loop.git_ok(
        "merge-base", "--is-ancestor", tip, base, root=root)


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
                "from telling, then resume: it runs again on that commit.")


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
    (`delivery_red`). So is one of a commit whose code was red before and had
    its red phase: that phase found nothing to change in this repo, and a
    second would find no more. The resume follows the same commit afresh, and
    where it is still red with nothing merged since, the operator wants it
    built again (`_build_again`).

    The lease is let go before anything looks into the red: a red build left
    the stage as it was, and a test-fixer's round can take an hour."""
    before = [other for kept in _rounds(loop) for other in kept["pushes"]
              if other is not row and other["repo"] == row["repo"]
              and other["outcome"] == RED and "again" not in other
              and _tree(loop, root, other) == _tree(loop, root, row)]
    asked = next((other for other in reversed(before)
                  if other["commit"] == row["commit"]
                  and other.get("asked") == _merged(loop)), None)
    if asked and not _waived(loop, asked):
        _build_again(loop, root, row)
        return FIXED
    nth = 1 + sum(1 for other in before if other in rnd["pushes"])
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
    if not (before and any(red_run.phases_for(loop.state, r) for r in rows)):
        with _looked_at_again(loop, row):
            phased = road.build_red(loop, run, rows)
        if phased or any(red_run.fixed(loop, run, r, loop._suite_fixer(r))
                         for r in rows):
            _ended(loop, row, RED)
            return PHASES if phased else FIXED
    row["asked"] = _merged(loop)
    _ended(loop, row, RED)
    road.ask_build(loop, name, root, row, rows,
                   any("asked" in other for other in before))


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
    """The red commit of `push` built again, by an empty commit on top of it,
    which goes out as any other: a push has the lease, its wrapper watches the
    roll and its build is followed. A build somebody started by hand has none
    of the three. Made of the base's tree and not through the index, which
    may hold another session's work in a shared repo."""
    base, was = push["base"], push["commit"]
    made = loop.git(
        "commit-tree", f"{was}^{{tree}}", "-p", was, "-m",
        f"Build {was[:12]} again, whose build was red (slice "
        f"{loop.slice_num})", root=root)
    loop.git("update-ref", f"refs/heads/{base}", made, was, root=root)
    push["again"] = made        # a second look at that build, not another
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
    its body's paragraphs, a line of details per row, and whether a test-fixer
    had it."""
    body, details, fixer = [], [], False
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
    phased = [pid for r in rows for pid in red_run.phases_for(loop.state, r)]
    done = (f"{red_run.phases_said(phased)}, and nothing more is left to push "
            f"in {root.name}" if phased else
            "The test-fixer did not settle it, and nothing measured makes it "
            "this slice's" if fixer else
            "Nothing measured makes it this slice's")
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
                f"The build of `{row['commit'][:12]}` is red on {suites}, so "
                f"nothing says that the stage runs the slice. {done}. {why}",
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


# -- what the test phase's session is told -------------------------------------

def told(loop) -> str:
    """Delivery as the test phase's dispatch carries it. Where the driver
    delivered: each repo's pushes with how they ended (`_told_repo`), a failed
    rollout first, and the repos not pushed yet. Where the session does: why,
    the plan's order, and what is out already. Under either, what the
    project's checks before the pushes wrote."""
    rounds = _rounds(loop)
    if not rounds:
        return ""
    out, had = _out(rounds)
    ahead = {str(root) for root, _ in _going(loop)}
    said = ""
    if by_driver(loop):
        failed = [Path(repo).name for repo, pushes in out.items()
                  if pushes[-1]["outcome"] == FAILED]
        rows = _told_repos(loop, out.values(), had)
        rows += [DELIVERED_WAITS.format(root=root)
                 for root, base in _going(loop) if _slices(loop, root, base)]
        rows += [DELIVERED_HELD.format(root=root, why=why)
                 for root, why in _held_back(loop)]
        said = (DELIVERED_BLOCK if loop.cfg.test_phase
                else DELIVERED_BARE_BLOCK).format(
            first=DELIVERED_FAILED.format(repos=", ".join(failed))
            if failed else "",
            rows="\n".join(rows or [DELIVERED_NOTHING]))
    elif rounds[-1]["outcome"] == BY_AGENT:
        order = _plan_order(loop)
        if order.roots or loop.cfg.follows:
            said = DELIVERY_YOURS.format(
                why=rounds[-1]["why"],
                order=DELIVERY_ORDER.format(order=", then ".join(
                    map(str, order.roots))) if order.roots else "")
        if loop.cfg.follows:        # an earlier session's own push
            for root, base in _repos(loop):
                head = _ends(loop, root, base)[1]
                pushes = out.setdefault(str(root), [])
                if str(root) in _record(loop)["unsettled"] \
                        and str(root) not in ahead and head not in [
                            row["commit"] for row in pushes]:
                    pushes.append({
                        "repo": str(root), "base": base, "by": "another hand",
                        "commit": head, "push": None, "follow": None,
                        "outcome": None})
        for block, more in ((DELIVERED_PART_BLOCK, False),
                            (DELIVERED_SO_FAR_BLOCK, True)):
            if rows := _told_repos(
                    loop, [pushes for repo, pushes in out.items()
                           if pushes and (repo in ahead) is more], had):
                said += block.format(rows="\n".join(rows))
    if checks := _told_checks(rounds, had):
        said += DELIVERY_CHECKS_BLOCK.format(rows="\n".join(checks))
    return said


def _out(rounds: list[dict]) -> tuple[dict[str, list[dict]], set[tuple]]:
    """(each repo's pushes that reached origin, in the order they went out,
    one row a commit, as it was last followed; the repo and commit of those
    that a test round which ended was handed). A session is told of all of
    them: the last one's build may have had nothing to do, and then what rolled
    the stage, what its wrapper found and what was recorded before it are an
    earlier one's."""
    ruled = max((n for n, rnd in enumerate(rounds) if "tested" in rnd),
                default=-1)
    out: dict[str, dict[str, dict]] = {}
    had = set()
    for n, rnd in enumerate(rounds):
        for row in rnd["pushes"]:
            if row["pushed"]:
                mine = out.setdefault(row["repo"], {})
                mine.pop(row["commit"], None)
                mine[row["commit"]] = row
                at = row["repo"], row["commit"]
                (had.add if n <= ruled else had.discard)(at)
    return {repo: list(rows.values()) for repo, rows in out.items()}, had


def _told_repos(loop, repos, had: set[tuple]) -> list[str]:
    """The rows on `repos`, each the list of its pushes: the last one's, then
    each one's before it, the latest first."""
    rows, earlier = [], False
    for pushes in repos:
        *before, last = pushes
        rows.append(_told_row(loop, last))
        rows += [_told_row(loop, row, before=True,
                           had=(row["repo"], row["commit"]) in had)
                 for row in reversed(before)]
        earlier = earlier or bool(before)
    return [*rows, *([DELIVERED_EARLIER] if earlier else [])]


def _told_checks(rounds: list[dict], had: set[tuple]) -> list[str]:
    """A row per check of the project's and per range that went out and no
    test round has ruled on, and the last run of each check whatever it was
    over."""
    ran = [check for rnd in rounds for check in rnd["checks"]]
    last = {(c["repo"], c["cmd"]): c for c in ran}
    out = {(row["repo"], f"{row['from'] or ''}..{row['commit']}")
           for rnd in rounds for row in rnd["pushes"]
           if row["pushed"] and (row["repo"], row["commit"]) not in had}
    shown = {(c["repo"], c["cmd"], c["range"]): c for c in ran
             if (c["repo"], c["range"]) in out
             or c is last[c["repo"], c["cmd"]]}
    return [DELIVERY_CHECK_ROW.format(
                cmd=c["cmd"], root=c["repo"], log=c["log"], dir=c["dir"],
                commit=c["range"].partition("..")[2][:12])
            for c in shown.values()]


def _held_back(loop) -> list[tuple[Path, str]]:
    """The repos the plan holds that have commits origin lacks, each with its
    reason. One held after its push went out holds nothing back."""
    held = loop._held_roots()
    return [(root, held[str(root)]) for root, base in loop._touched_roots()
            if str(root) in held and _ahead(loop, root, base)]


def _told_row(loop, row: dict, before: bool = False,
              had: bool = False) -> str:
    """A push as the session is told of it: a repo's last one, or one `before`
    it, of which the end alone is said where a test round `had` it."""
    ended = {ALL: "and what the push started is over, with nothing red",
             PUSHED: "and NO COMMAND FOLLOWS what a push of this repo starts: "
                     + ("a wait your procedure doc orders for it is yours"
                        if loop.cfg.test_phase else
                        "nobody knows how its build ended, if it has one"),
             FAILED: "its build green and its ROLLOUT FAILED or never came",
             RED: "its BUILD RED",
             ACCEPTED: "its BUILD RED, accepted by the operator's ruling"
             }.get(row["outcome"], "NOT FOLLOWED to the end of its build")
    facts = ""
    if had:
        pass
    elif row["push"]:
        facts += (f"; the push command `{row['push']['cmd']}` ended with "
                  f"{_exited(row['push'])}, its output in "
                  f"{row['push']['log']} and its files in "
                  f"{row['push']['dir']}: what it found is yours to rule on")
    elif "by" not in row and (
            cmd := loop.cfg.delivery_for(Path(row["repo"])).push):
        facts += (f"; the push command `{cmd}` was cut short by a stop of the "
                  "run, so what it looks at across a push nobody saw: that is "
                  "yours to look at")
    if row["follow"] and not had:
        facts += (f"; what the command that followed it said is in "
                  f"{row['follow']['log']}, its files in "
                  f"{row['follow']['dir']}")
    if "by" in row:
        facts += "; it was not the driver that pushed it"
    if not had and _unread(loop, Path(row["repo"])):
        facts += "; NO CHECK of the project's read what it carried"
    facts = {"commit": row["commit"][:12], "ended": ended, "facts": facts}
    if before:
        return DELIVERED_BEFORE.format(**{
            **facts, "had": DELIVERED_HAD if had else "",
            "ended": ended.removeprefix("and ")})
    return DELIVERED_ROW.format(root=row["repo"], base=row["base"], **facts)
