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
again, and a build is followed again on the commit it is of.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import contextlib
import os
import re
import signal
import subprocess
import time
from pathlib import Path
from typing import NamedTuple

import red_run
from loop_errors import Bailout
from run_prompts import (
    DELIVERED_BLOCK,
    DELIVERED_FAILED,
    DELIVERED_HELD,
    DELIVERED_NOTHING,
    DELIVERED_PART_BLOCK,
    DELIVERED_ROW,
    DELIVERY_CHECKS_BLOCK,
)

# What a delivery command's environment holds beside the driver's own
# (docs/project-contract.md § Delivery). A `follow` command gets the file for a
# red build's failing tests too, under the name every gate's test command has
# it by (`RunLoop._delivery_tests`).
PROJECT_ENV = "DEV_PROJECT_ROOT"
REPO_ENV = "DEV_PUSH_REPO"
BRANCH_ENV = "DEV_PUSH_BRANCH"
COMMIT_ENV = "DEV_PUSH_COMMIT"
RANGE_ENV = "DEV_PUSH_RANGE"
DIR_ENV = "DEV_DELIVERY_DIR"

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

# How a round ended (`outcome`): each push followed to its end; the last one's
# rollout failed; the test phase's session pushes; the project does not push;
# or the run has something to write first.
ALL, FAILED, BY_AGENT, KEPT, BACK = (
    "delivered", "rollout_failed", "agent", "kept", "back")
# And how a push did: followed to its end, or pushed with nothing to follow it
# by; its build red, or its rollout failed; one a later push of the repo
# overtook before it was followed; and one that did not go out.
PUSHED, RED, OVERTAKEN, NOT_PUSHED = (
    "pushed", "build_red", "overtaken", "not_pushed")


# -- the order the plan gives the pushes --------------------------------------

ORDER_RE = re.compile(r"^##\s+Push order\s*$", re.IGNORECASE)
BY_HAND_RE = re.compile(r"^\s*[-*]\s+\**by hand\**\s+—\s+(\S.*?)\s*$",
                        re.IGNORECASE)
ORDER_ROW_RE = re.compile(r"^\s*[-*]\s+\**`?(\S+?)`?\**(?:\s+—\s+\S.*)?$")


def parse_order(text: str) -> tuple[list[str], str | None, list[str]]:
    """(the targets in the order their repos are pushed, why the slice is
    delivered by hand or None, structure errors) from plan.md's `## Push
    order`. A bullet is a target as a phase writes its `Target:`, with or
    without ` — <why>`, or `by hand — <why>`. Prose and comments are ignored,
    and a bullet that is neither is an error: an order the driver missed is a
    push made too early."""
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
        if not in_section or not line.lstrip().startswith(("- ", "* ")):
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
    return loop.state.setdefault(
        "delivery", {"gate_runs": 0, "gates": {}, "rounds": []})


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
    """Whether the loop goes round again before it ends: the driver delivered,
    and a repo has commits origin lacks. A failed rollout kept the repos after
    it from being pushed, and a session can commit after the push."""
    return by_driver(loop) and loop._push_on() and any(
        _ahead(loop, root, base) for root, base in _repos(loop))


# -- the repos, and what each would push ---------------------------------------

def _repos(loop) -> list[tuple[Path, str]]:
    """The code repos of the run the plan does not hold, each with its base:
    those the plan's order names in that order, then the others by path."""
    named = [root.resolve() for root in _plan_order(loop).roots]
    held = loop._held_roots()
    repos = [(root, base) for root, base in loop._touched_roots()
             if str(root) not in held]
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
    push on its own. `halt_where` names the wait to Pilot's halt, which ends
    it; without one the halt waits for the command."""
    deadline = time.monotonic() + COMMAND_TIMEOUT
    with open(log_path, "w") as log_file:
        proc = subprocess.Popen(
            ["sh", "-c", cmd], cwd=cwd, env={**os.environ, **env},
            stdout=log_file, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                with contextlib.suppress(subprocess.TimeoutExpired):
                    return proc.wait(timeout=min(POLL_S, left))
                if halt_where:
                    loop._halt_point(halt_where)
        finally:
            _end(proc)


def _end(proc: subprocess.Popen) -> None:
    """Every process of `proc`'s session, asked to end and then made to; one
    it left running in the background after its own exit among them."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, sig)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=10)
            return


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
    return (f"exit {ran['exit']}" if ran["exit"] is not None
            else "no exit within the driver's cap")


# -- a round -------------------------------------------------------------------

def deliver(loop) -> bool:
    """One round of Delivery. True where the loop goes round again, with the
    lease let go: a red phase was appended, the full test run is red on what
    origin brought, or the plan gained a phase. False once the slice is
    delivered as far as the driver takes it, and the test phase is next.

    The hold is read when the round starts, and again after a test-fixer's
    round, whose session writes in the report too. Everything else is gone
    over in each pass and costs nothing where nothing changed: a gate's
    greens stand on the trees they ran on, and a check on its range."""
    loop.state["run_phase"] = "delivery"
    rnd = _open_round(loop)
    hold = True
    while True:
        if hold:
            loop._owed_hold()
            hold = False
        gate = _gate(loop, rnd)
        if gate == PHASES:
            return _back(loop, rnd, "the gate's red has a phase")
        if gate == FIXED:
            hold = True
            continue
        _checks(loop, rnd)
        if not loop._push_on():
            loop.log("[delivery] the project does not push — the slice's "
                     "commits stay local")
            return _over(loop, rnd, KEPT)
        took = loop._takes_origin() and loop._take_test_origin()
        if not loop._full_run_for_push():
            return _back(loop, rnd, "the full test run is red on what origin "
                                    "brought")
        if took:
            continue
        if loop.devlock.configured and not loop.devlock.held:
            if not loop._acquire_devlock(
                    "delivery", loop._origin_while_waiting
                    if loop._takes_origin() else None):
                return _back(loop, rnd, "the full test run is red on what "
                                        "origin brought during the wait for "
                                        "the devlock")
            continue        # origin may have moved up to here
        if not rnd["pushes"] and loop._has_unfinished_phase():
            return _back(loop, rnd, f"the plan gained {loop._unfinished_ids()}")
        if why := _agents_why(loop):
            return _over(loop, rnd, BY_AGENT, why)
        owed = _next(loop)
        if owed is None:
            _report_holds(loop)
            return _over(loop, rnd, ALL)
        ended = _send(loop, rnd, *owed)
        if ended == PHASES:
            return _back(loop, rnd, "the build's red has a phase")
        if ended == FAILED:
            if not _going(loop):
                _report_holds(loop)
            return _over(loop, rnd, FAILED)
        hold = ended == FIXED


def _agents_why(loop) -> str | None:
    """Why the test phase's session delivers this round; None where the driver
    does. A project with no test phase has no such session: there a repo the
    driver cannot take origin into stops the run."""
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
    held = loop._held_roots()
    for root, base in loop._touched_roots():
        if str(root) in held and _ahead(loop, root, base):
            loop._report_hold(root, held[str(root)])


# -- the gate ------------------------------------------------------------------

# What a red came to, of the gate's or of a build: the test-fixer committed a
# fix, or a red phase was appended.
FIXED, PHASES = "fixed", "phases"


def _gate(loop, rnd: dict) -> str | None:
    """The gate over every repo of the run with a kc manifest, on the base as
    it would be pushed: lint, build, and the tests over what changed since
    the full test run (`RunLoop._run_doc_gate`). None once each is green."""
    for root in loop._sweep_targets():
        while red := _gate_run(loop, rnd, root):
            way = _gate_red(loop, rnd, root, *red)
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
    on this tree: a red the full test run noted, or one measured as older than
    what the slice wrote since its suite's last full green.

    Any other is taken as the slice's. A suite goes to the test-fixer, one
    round a round of Delivery's, and what it does not settle is the operator's
    question. A `lint`, a `build` and a suite in a shared repo no fixer may
    take: each gets a red phase, and after that the question."""
    _, _, verb, _, component = cmd.split()
    measured = None
    if verb == "test":
        if loop._noted_again(root, component, log, start):
            return _accept(loop, rnd, root, cmd, log, "the full test run "
                           "noted that very red")
        with _counted(loop, root) as ds:
            measured = loop._measure_doc_red(
                ds, log, **_gate_args(loop, rnd, root))
        if measured and measured["older"]:
            loop._report_older_doc_red(measured, root)
            return _accept(loop, rnd, root, cmd, log,
                           "older than what the slice wrote since")
    row = {"repo": str(root), "component": component, "verb": verb,
           "outcome": "red", "green": False, "log": str(log), "duration_s": 0,
           "delivery": f"r{rnd['round']} gate",
           "measured": measured["text"] if measured else ""}
    run = _keep_run(loop, rnd, f"Delivery r{rnd['round']}'s gate", [row])
    fixable = verb == "test" and not loop._is_shared(root)
    if fixable:
        rec = loop._suite_fixer(row)
        if rec is None or "as" not in rec:
            rec = loop._fix_sweep_red(run["run"], row, rec)
            if rec["as"] == "clean":
                return FIXED
    if (fixable or red_run.phases_for(loop.state, row)) \
            and not red_run.answered(loop, run, row):
        red_run.ask(loop, run, [row])
    red_run.plan(loop, run["run"], [row])
    red_run.append(loop)
    return PHASES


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
    run = {"run": name, "results": rows,
           "commits": loop._sweep_heads(loop._sweep_targets())}
    rnd["reds"] = [kept for kept in rnd["reds"] if kept["run"] != name] + [run]
    loop._save_state()
    return run


def finish_open_round(loop) -> None:
    """A resume's first work on the test-fixer's round a stop left open over
    one of Delivery's reds: finished on the red it was given, before the
    commit it may have made moves the head under the next step."""
    for rnd in _rounds(loop)[-1:]:
        for run in rnd["reds"] if rnd["outcome"] is None else ():
            for row in run["results"]:
                rec = loop._suite_fixer(row)
                if rec is not None and "as" not in rec:
                    loop._fix_sweep_red(run["run"], row, rec)


# -- the project's checks before a push ----------------------------------------

def _checks(loop, rnd: dict) -> None:
    """The project's `before` commands, on every repo a push is owed in, over
    the range it would carry; one that passed on that range in this round is
    not run again. The first that exits other than 0 holds the push and stops
    the run (`delivery_hold`): what it found may be in a commit, and the driver
    takes no commit out of merged history."""
    for root, base in _going(loop):
        ends = _ends(loop, root, base)
        over = f"{ends[0] or ''}..{ends[1]}"
        for n, cmd in enumerate(loop.cfg.delivery_for(root).before, 1):
            if any((c["repo"], c["cmd"], c["range"], c["exit"])
                   == (str(root), cmd, over, 0) for c in rnd["checks"]):
                continue
            loop._halt_point(f"before the check of {root.name}'s push")
            ran = _command(loop, rnd, root, base, ends, f"before-{n}", cmd)
            rnd["checks"].append({"repo": str(root), "range": over, **ran})
            loop._save_state()
            if ran["exit"] != 0:
                _hold(loop, root, base, ran, over)


def _hold(loop, root: Path, base: str, ran: dict, over: str) -> None:
    said = (f"`{ran['cmd']}` in {root}, over {base}'s unpushed commits "
            f"({over}): {_exited(ran)}")
    raise Bailout(
        "delivery_hold", question=True,
        details=f"the project's check before the push holds it. {said} "
                f"(output: {ran['log']}). The resume runs the check again, and "
                "nothing of the slice is pushed before it passes.",
        asks=[{
            "kind": "decision",
            "headline": f"Clear what holds {root.name}'s push, or stop the "
                        "slice",
            "body": f"The project's check before a push did not pass: {said}. "
                    "Nothing of the slice has gone out from that repo.\n\n"
                    "I recommend clearing it. Where the check found something "
                    "in a commit, it has to come out of that commit: a later "
                    "one does not take it back, and the driver rewrites no "
                    "merged history. Where the check itself could not run, "
                    "what stopped it has to be put right.\n\n"
                    f"The end of its output:\n\n{_tail(ran['log'])}",
            "options": [
                {"label": "Clear it",
                 "line": "It is put right by hand, the run resumes, and the "
                         "check runs again before anything goes out."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here, and nothing of that repo "
                         "is pushed."}],
            "recommend": "Clear it"}])


# -- the push, and what it started ---------------------------------------------

def _next(loop) -> tuple[Path, str, dict | None] | None:
    """The first repo in the push order that is owed something: (it, its base,
    its push that has not been followed to its end, or None where it is owed
    the push itself). None where nothing is."""
    for root, base in _repos(loop):
        row = next((row for rnd in reversed(_rounds(loop))
                    for row in reversed(rnd["pushes"])
                    if row["repo"] == str(root)), None)
        ahead = _ahead(loop, root, base)
        if row is not None and row["outcome"] is None:
            if not row["pushed"] and _on_origin(loop, root, row):
                row["pushed"] = True        # a stop fell between the two
                loop._save_state()
                ahead = _ahead(loop, root, base)
            if row["pushed"] and not ahead:
                return root, base, row
            row["outcome"] = (
                NOT_PUSHED if not row["pushed"] else
                RED if (row["follow"] or {}).get("exit") == BUILD_RED
                else OVERTAKEN)
            loop._save_state()
        if ahead:
            return root, base, None
    return None


def _on_origin(loop, root: Path, row: dict) -> bool:
    """Whether the commit of the push `row` is on origin, asked of origin
    itself. That is how the driver knows that a wrapper pushed, whatever it
    exits with: PilotApp's roll check exits other than 0 after a push that went
    out, for a read that failed or a roll that was late."""
    loop._fetch_origin(root)
    return loop.git_ok("merge-base", "--is-ancestor", row["commit"],
                       f"refs/remotes/origin/{row['base']}", root=root)


def _send(loop, rnd: dict, root: Path, base: str, row: dict | None
          ) -> str | None:
    """The push of `root`, unless `row` is one a stop left unfollowed, and
    what it started followed to its end. None where the round goes on, else
    FIXED, PHASES or FAILED."""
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
    return _build_red(loop, rnd, root, row)


def _ended(loop, row: dict, outcome: str) -> None:
    row["outcome"] = outcome
    loop._save_state()


def _push(loop, rnd: dict, root: Path, base: str) -> dict | None:
    """The push of `root`'s base, through the project's wrapper where it names
    one: its row, or None where it did not go out. Then the round takes origin
    again, which most often moved, and pushes once more, PUSH_TRIES in a row
    before the run stops."""
    tip, head = ends = _ends(loop, root, base)
    loop._halt_point(f"before pushing {base} in {root}")
    row = {"repo": str(root), "base": base, "from": tip, "commit": head,
           "pushed": False, "push": None, "follow": None, "outcome": None}
    rnd["pushes"].append(row)
    loop._save_state()
    wrapper = loop.cfg.delivery_for(root).push
    if wrapper:
        row["push"] = _command(loop, rnd, root, base, ends, "push", wrapper)
        row["pushed"] = _on_origin(loop, root, row)
        said = f"`{wrapper}` ended with {_exited(row['push'])}"
        output = f"output in {row['push']['log']}"
    else:
        code, out = loop._git_attempt("push", "origin", base, root=root)
        row["pushed"] = code == 0
        said, output = f"`git push origin {base}` exited {code}", out.strip()
    if row["pushed"]:
        rnd["refused"].pop(str(root), None)
        loop._save_state()
        loop.log(f"[delivery] pushed {base} in {root}, {head[:12]}"
                 + (f" — {said}" if wrapper else ""))
        return row
    row["outcome"] = NOT_PUSHED
    tries = rnd["refused"][str(root)] = rnd["refused"].get(str(root), 0) + 1
    loop.log(f"[delivery] {base} in {root} did not go out, try {tries} of "
             f"{PUSH_TRIES}: {said} — {output[-300:]}")
    if tries >= PUSH_TRIES:
        del rnd["refused"][str(root)]
        loop._save_state()
        raise Bailout(
            "blocked",
            details=f"{base} in {root} did not reach origin in {PUSH_TRIES} "
                    f"tries: {said} ({output[-600:]}). Put right what refuses "
                    "it, then resume: the round goes on from this push.")
    loop._save_state()
    loop._fetch_origin(root)
    if not _left_behind(loop, root, base):
        loop._sleep(PUSH_WAIT)
    return None


def _left_behind(loop, root: Path, base: str) -> bool:
    """Whether origin holds commits `base` lacks."""
    tip, _ = _ends(loop, root, base)
    return tip is not None and not loop.git_ok(
        "merge-base", "--is-ancestor", tip, base, root=root)


def _follow(loop, rnd: dict, root: Path, base: str, row: dict,
            cmd: str) -> None:
    """The project's command waited on until it says how the push ended, on
    the row as `follow`. One that could not tell is run once more, and then
    the run stops: the resume runs it again on the same commit."""
    ends = row["from"], row["commit"]
    for _ in range(2):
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
    raise Bailout(
        "blocked",
        details=f"`{cmd}` could not tell, twice, how the push of "
                f"{row['commit'][:12]} in {root} ended ({_exited(ran)}, output "
                f"in {ran['log']}). The push is out. Put right what kept it "
                "from telling, then resume: it runs again on that commit.")


# -- a red build ---------------------------------------------------------------

def _build_red(loop, rnd: dict, root: Path, row: dict) -> str | None:
    """A red build, sent its way as a red full test run is (red_run.py): the
    tests the project's command listed are run here, and each suite red again
    is a row of that run; with none, the build itself is the one row, for the
    test-fixer with its log. A suite gets one round of the test-fixer's here a
    round of Delivery's, the gate's apart.

    A red the operator's ruling accepts lets the round go on. One that is
    noted does not: the build deployed nothing, and nothing is left to push
    that would start another, so it is the operator's question
    (`delivery_red`). The resume then follows the same commit again, which by
    then may have a new build."""
    name = (f"Delivery r{rnd['round']}'s build of {root.name} at "
            f"{row['commit'][:12]}")
    run = next((kept for kept in rnd["reds"] if kept["run"] == name), None)
    if run is None:
        run = _keep_run(loop, rnd, name, loop._build_rows(
            root, row["commit"], row["follow"],
            f"r{rnd['round']} build"))
    rows = [r for r in run["results"] if not loop._build_accepted(r)]
    if not rows:
        loop.log(f"[delivery] {name} is red, accepted by plan.md's `## Driver "
                 "rulings` — the round goes on")
        return _ended(loop, row, RED)
    if red_run.route(loop, run, rows):
        _ended(loop, row, RED)
        return PHASES
    if loop._sweep_heads([Path(repo) for repo in run["commits"]]) \
            != run["commits"]:
        _ended(loop, row, RED)
        return FIXED
    rnd["reds"].remove(run)
    row["follow"] = {**row["follow"], "exit": None}
    _ask_build(loop, name, root, row, rows)


def _ask_build(loop, name: str, root: Path, row: dict,
               rows: list[dict]) -> None:
    again = [r for r in rows if not red_run.passed_again(r) and r["component"]]
    suites = ", ".join(red_run.suite(r) for r in rows)
    details, body = [], []
    for r in rows:
        evidence, measured = loop._red_facts(r)
        rec = loop._suite_fixer(r)
        body += ["\n".join(evidence)]
        if measured:
            body.append(f"What was measured: {measured}")
        if rec:
            body.append(red_run.fixer_said(rec, name))
        details.append(f"- {red_run.suite(r)}: "
                       + ("red here too, and not the slice's" if r in again
                          else "not red here"))
    fix, build = "Fix it in this slice", "Build it again"
    raise Bailout(
        "delivery_red", question=True,
        details=f"{name} is red, nobody made it the slice's, and nothing is "
                "left to push that would start another build:\n"
                + "\n".join(details)
                + "\nThe resume follows the same commit again.",
        asks=[{
            "kind": "decision",
            "headline": f"How the slice goes on after a red build of "
                        f"{root.name}",
            "body": "\n\n".join([
                f"The build of `{row['commit'][:12]}` is red on {suites}, so "
                "the stage does not run the slice. The test-fixer did not "
                "settle it, and nothing measured makes it this slice's. "
                + ("I recommend fixing it here all the same: the tests are red "
                   "in this environment too, so another build would most "
                   "likely be red as well." if again else
                   "I recommend another build of the same commit: the tests "
                   "do not go red in this environment."), *body]),
            "options": [
                {"label": build,
                 "line": "The build is started again on the same commit, and "
                         "the run follows it."},
                {"label": fix,
                 "line": "One more phase makes it pass. It is reviewed, the "
                         "docs run again, and the slice is pushed again."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here. The push is on origin, "
                         "and its build red."}],
            "recommend": fix if again else build}])


# -- what the test phase's session is told -------------------------------------

def told(loop) -> str:
    """Delivery as the test phase's dispatch carries it: where the driver
    delivered, each repo's last push with how it ended, a failed rollout
    first; where it left the session the rest of a round it had begun, what it
    pushed of it; and under either kind of delivery, what the project's checks
    before the push wrote."""
    rounds = _rounds(loop)
    if not rounds:
        return ""
    last: dict[str, dict] = {}
    checks: dict[tuple, dict] = {}
    for rnd in rounds:
        for row in rnd["pushes"]:
            if row["pushed"]:
                last[row["repo"]] = row
        for check in rnd["checks"]:
            checks[check["repo"], check["cmd"]] = check
    said = ""
    if by_driver(loop):
        failed = [Path(repo).name for repo, row in last.items()
                  if row["outcome"] == FAILED]
        rows = [_told_row(row) for row in last.values()]
        rows += [DELIVERED_HELD.format(root=root, why=why)
                 for root, why in loop._held_roots().items()]
        said = DELIVERED_BLOCK.format(
            first=DELIVERED_FAILED.format(repos=", ".join(failed))
            if failed else "",
            rows="\n".join(rows or [DELIVERED_NOTHING]))
    elif out := [row for row in rounds[-1]["pushes"] if row["pushed"]]:
        said = DELIVERED_PART_BLOCK.format(
            rows="\n".join(map(_told_row, out)))
    if checks:
        said += DELIVERY_CHECKS_BLOCK.format(rows="\n".join(
            f"  - `{c['cmd']}` in {repo}: {c['log']}, and its files in "
            f"{c['dir']}" for (repo, _), c in checks.items()))
    return said


def _told_row(row: dict) -> str:
    ended = {ALL: "its build green and its rollout over",
             PUSHED: "pushed, with no command that follows it",
             FAILED: "its build green and its ROLLOUT FAILED",
             RED: "its BUILD RED, accepted by the operator's ruling"}
    facts = ""
    if row["push"]:
        facts += (f"; the push command `{row['push']['cmd']}` ended with "
                  f"{_exited(row['push'])}, its output in "
                  f"{row['push']['log']}: what it found is yours to rule on")
    if row["follow"]:
        facts += f"; how it was followed is in {row['follow']['log']}"
    return DELIVERED_ROW.format(
        root=row["repo"], commit=row["commit"][:12], base=row["base"],
        ended=ended.get(row["outcome"], "not followed to its end"),
        facts=facts)
