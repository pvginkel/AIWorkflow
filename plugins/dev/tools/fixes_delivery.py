#!/usr/bin/env python3
"""The fixes pass's delivery (${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § The
fixes pass): what the operator ruled `fix now`, committed on branches of the
pass's own, taken into each base, gated, checked, pushed and followed to the
end of its build and its rollout, by the steps of a round of Delivery's
(delivery.py).

The run is over by then, so the round has no phase a red could go to and no
session that looks at the stage after it. Two rules take their place:

- **What is not on origin yet can be left out.** A red that is the fixes' and
  that the test-fixer does not settle, a gate past its time twice, an origin the
  driver cannot take in: each base goes back to where it stood without them, the
  branch keeps them, and every entry whose fix is not on origin comes back as a
  card (`FixesLeftOut`). Nobody is asked.
- **What only the operator can rule on stops the pass** (exit 4, a document):
  a check of the project's that holds the push, an entry owed before it, a red
  build and a failed rollout. So does an error outside the code (exit 3), a push
  that is refused or a command that cannot tell. The bases keep the fixes, and
  the pass's own command takes it up where it stood: with nothing it tries
  again, with `--go-on` it goes on over the red build or the failed rollout, and
  with `--leave-out` it ends, what is not on origin left out.

The pass pushes its own commits alone: `RunLoop._pass_repos` holds the repos
it has some in while it delivers, and the driver's methods take those for the
run's. Everything is on record in state.json's `fixes`, each round in
`delivery`, before it is acted on. Everything here takes the `RunLoop` it works
for as `loop`, and reaches the driver through its methods alone (loop_errors.py
says why). Stdlib only.
"""

import contextlib
import re
from pathlib import Path

import delivery
import owed
import put_aside
import red_run
from close_out import (
    ReportError,
    _join,
    _read_store,
    find_by_headline,
    strike_entry,
)
from loop_errors import Bailout, FixesLeftOut

# The stage of `fixes` the round is in, and the operator's two answers that the
# pass's command carries (`RunLoop.fixes_answer`).
STAGE = "delivery"
GO_ON, LEAVE_OUT = "go-on", "leave-out"
# The stops `--go-on` goes on over, each about a push that is out.
ROLLOUT = "rollout_failed"
GONE_OVER = ("delivery_red", ROLLOUT)
# How a round of the pass's ends beside delivery.py's own ways: what was not on
# origin left out.
LEFT = "left_out"


# -- the pass's repos, and where each stands -----------------------------------

@contextlib.contextmanager
def _scoped(loop, fx: dict):
    """The driver's methods held to the repos the pass has commits in."""
    loop._pass_repos = {key: info for key, info in fx["repos"].items()
                        if info["commits"]}
    try:
        yield
    finally:
        loop._pass_repos = None


def _shas(loop, root: Path, since: str, tip: str) -> list[list[str]]:
    out = loop.git("log", "--reverse", "--format=%H%x1f%s", f"{since}..{tip}",
                   root=root)
    return [line.split("\x1f", 1) for line in out.splitlines()
            if "\x1f" in line]


def stands(info: dict) -> bool:
    """Whether what a repo has of the pass stays there though it is left out."""
    return bool(info.get("shared") or info.get("stands"))


def names_entry(subject: str, eid: str) -> bool:
    """Whether a commit's subject names close-out entry `eid` as a whole
    token — `B3:`, `(B3)`, `B3,` name B3; `B30` and `AB3` do not. The
    wrap-up's commits carry their entry's id in the subject."""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(eid)}(?![A-Za-z0-9])",
                     subject or "") is not None


def match_by_subject(old: list, new: list) -> dict[str, str]:
    """{old sha: new sha} for commits a rebase rewrote, `old` and `new` each
    `[sha, subject]` in order: each old commit to the first new one not yet
    taken with its subject. One the rebase dropped maps to nothing."""
    taken: set[int] = set()
    out: dict[str, str] = {}
    for sha, subject in old:
        for i, (new_sha, new_subject) in enumerate(new):
            if i not in taken and new_subject == subject:
                taken.add(i)
                out[sha] = new_sha
                break
    return out


def _upstream(loop, root: Path, info: dict) -> str:
    """The commit the pass's own stand on in `root`: the last one its base
    shares with origin, or, in a project that does not push, the one the
    branch was cut from."""
    cut, base = info["cut"], info["base"]
    if info.get("shared") or not loop._push_on():
        return cut
    fork = loop.git("merge-base", f"refs/remotes/origin/{base}", base,
                    root=root, check=False)
    return fork if fork and loop.git_ok("merge-base", "--is-ancestor", cut,
                                        fork, root=root) else cut


def _read(loop, fx: dict) -> None:
    """Where each repo of the pass stands, on record as a pass over the steps
    begins: `commits`, the pass's own under the shas they have now, which a
    rebase onto origin rewrites, a test-fixer's and the driver's among them;
    `without`, the commit they stand on; and `tip`, the base's."""
    for key, info in loop._pass_repos.items():
        root = Path(key)
        info["pushed"] = info["pushed"] or any(
            row["pushed"] and row["repo"] == key for row in _pushes(loop, fx))
        up = _upstream(loop, root, info)
        if not info.get("shared"):
            made = _shas(loop, root, up, info["base"])
            _find(fx, key, info, made)
            theirs = info.get("theirs") or []
            now = match_by_subject(theirs, made)
            info["theirs"] = [[now.get(sha, sha), said] for sha, said in theirs]
            info["commits"] += [c for c in made if c not in info["commits"]
                                and c not in info["theirs"]]
        if not info["pushed"]:
            info["without"] = up
        info["tip"] = loop.git("rev-parse", info["base"], root=root)
    loop._save_state()


def _find(fx: dict, key: str, info: dict, made: list,
          own: list | tuple = ()) -> list[str]:
    """`commits` under the shas they have among `made`, the commits a base
    has: the same sha, else the same subject, else, among `own`, those of
    `made` that nobody has pushed, the id of the same entry, for one reworded
    by hand. Returns the shas of those that are not there."""
    lost = [c for c in info["commits"] if c not in made]
    free = [c for c in made if c not in info["commits"]]
    now = match_by_subject(lost, free)
    for sha, subject in lost:
        for other, said in own if sha not in now else ():
            if [other, said] in free and other not in now.values() and any(
                    names_entry(subject, eid) and names_entry(said, eid)
                    for eid in fx["entries"]):
                now[sha] = other
                break
    names = dict(made)
    info["commits"] = [[now.get(sha, sha), names.get(now.get(sha), subject)]
                       for sha, subject in info["commits"]]
    for repos in fx["picked"].values():
        for pair in repos.get(key) or ():
            pair[1] = now.get(pair[1], pair[1])
    return [sha for sha, _ in lost if sha not in now]


def _pushes(loop, fx: dict) -> list[dict]:
    """The pushes the pass made, in order."""
    return [row for rnd in delivery._rounds(loop)[fx["rounds_before"]:]
            for row in rnd["pushes"]]


def gated(loop, fx: dict, key: str) -> str | None:
    """The log of the last green run of the pass's gate over a repo, None
    where none ran there."""
    primary = str(loop.repo_root)
    rows = [row for row in loop.state["history"]
            if row.get("role") == "delivery-gate" and row["outcome"] == "green"
            and row["round"] > fx.get("gates_before", row["round"])
            and row.get("repo", primary) == key]
    return f"delivery_gate_r{rows[-1]['round']}.log" if rows else None


def went(loop, fx: dict, key: str) -> str:
    """How the pass's last push of a repo ended, for the record of a fix."""
    row = next((row for row in reversed(_pushes(loop, fx))
                if row["repo"] == key and row["pushed"]), None)
    if row is None:
        return ("pushed by another hand" if fx["repos"][key]["pushed"]
                else "not pushed")
    return "pushed, " + {
        delivery.ALL: "its build and its rollout followed to their end",
        delivery.PUSHED: "with no command that follows what it starts",
        delivery.FAILED: "its build green and its rollout failed",
        delivery.ACCEPTED: "its build red, and gone on over at the operator's "
                           "word",
        delivery.RED: "its build red",
    }.get(row["outcome"], "and not followed to the end of its build")


# -- the stage ------------------------------------------------------------------

def refusal(state: dict, answer: tuple[str, str] | None) -> str | None:
    """Why the pass does not take the operator's `answer` its command
    carries, None where it does."""
    if answer is None:
        return None
    fx = state.get("fixes")
    fx = fx if isinstance(fx, dict) else {}
    if fx.get("stage") != STAGE:
        return (f"--{answer[0]} answers a stop of the pass's delivery, and it "
                f"is at {fx.get('stage') or 'no stage'}")
    stops = fx.get("stops") or [{}]
    if answer[0] == GO_ON and stops[-1].get("reason") not in GONE_OVER:
        return ("--go-on goes on over a red build or a failed rollout, and the "
                f"pass stopped on {stops[-1].get('reason') or 'neither'}")
    return None


def deliver(loop, fx: dict) -> None:
    """The stage from wherever a stop left it to its end: every repo's fixes on
    origin, or left out. A stop leaves here as a Bailout or a Halted, the stage
    still open; a leave-out does not."""
    if "rounds_before" not in fx:
        fx["rounds_before"] = len(delivery._rounds(loop))
        fx["gates_before"] = delivery._record(loop)["gate_runs"]
        for rnd in delivery._rounds(loop)[-1:]:
            if rnd["outcome"] is None:
                delivery._over(loop, rnd, delivery.BACK, "the run ended")
    with _scoped(loop, fx):
        if not loop._pass_repos:
            loop.log("[fixes] no commit in any code repo — nothing to gate, "
                     "land or push there")
        delivery.end_left(loop)
        _look(loop, fx)
        if any(info["commits"] for info in loop._pass_repos.values()) \
                and not fx.get("reason"):
            try:
                _assert_unmoved(loop)
                delivery.finish_open_round(loop)
                _take_in(loop)
                _round(loop, fx)
            except FixesLeftOut as out:
                fx["reason"] = " ".join(out.reason.split())
                loop._save_state()
                loop.log("[fixes] what is not on origin is left out: "
                         f"{fx['reason']}")
        _settle(loop, fx)
        _close_events(loop, fx)
    put_aside.report(loop)


def take(loop, answer: tuple[str, str] | None) -> None:
    """The operator's answer to the stop the pass is taken up from, on record
    before anything else is done: the command that `wait` names next, should
    this one be cut short, carries none. Going on is about the push the pass
    stopped on, whatever was looked at since, and the same words given twice
    say it once."""
    if answer is None:
        return
    fx, (what, words) = loop.state["fixes"], answer
    if what == LEAVE_OUT:
        fx["reason"] = " ".join(f"the operator left it out: {words}".split())
    else:
        at = fx.pop("asked_on", None)
        rows = [row for row in _pushes(loop, fx)
                if [row["repo"], row["commit"]] == at]
        if rows and rows[-1]["outcome"] != delivery.ALL:
            red = any(row["outcome"] == delivery.RED for row in rows)
            for row in rows:
                row["went_on"] = words
                delivery._ended(loop, row,
                                delivery.ACCEPTED if red else delivery.FAILED)
    loop._save_state()
    loop.log(f"[fixes] the operator's answer: {what}, \"{words}\"")


def _look(loop, fx: dict) -> None:
    """What became of each base over a stop. The pass's commits are looked for
    in it and on origin: one that is in neither was taken out by hand (`gone`),
    and once origin has them, whoever pushed them, they are `pushed`. What the
    base has beside them is somebody else's (`theirs`), a person's or another
    run's: it goes out with the fixes, and they are not taken out from under
    it."""
    pushing = loop._push_on()
    for key, info in loop._pass_repos.items():
        root, base = Path(key), info["base"]
        if pushing:
            try:
                loop._fetch_origin(root)
            except Bailout as e:
                loop.log(f"[fixes] origin not fetched in {root.name}: "
                         + " ".join(e.details.split())[:300])
        if not info.get("tip") or info.get("kept"):
            continue
        there, up = f"refs/remotes/origin/{base}", _upstream(loop, root, info)
        own = _shas(loop, root, up, base)
        out = (_shas(loop, root, info["cut"], there) if pushing and loop.git_ok(
            "rev-parse", "--verify", "--quiet", there, root=root) else [])
        made = _shas(loop, root, info["cut"], base)
        lost = _find(fx, key, info, made + [c for c in out if c not in made],
                     own)
        info.setdefault("gone", []).extend(
            c for c in info["commits"] if c[0] in lost)
        info["commits"] = [c for c in info["commits"] if c[0] not in lost]
        info["pushed"] = info["pushed"] or bool(info["commits"]) and all(
            c in out for c in info["commits"])
        info["theirs"] = ([] if info.get("shared") else
                          [c for c in own if c not in info["commits"]])
    loop._save_state()


def _assert_unmoved(loop) -> None:
    """Stops the pass where a repo of its own stands on another run's branch:
    a test-fixer's round would work on it, and nothing here moves it."""
    for key, info in loop._pass_repos.items():
        at = loop._current_branch(Path(key))
        if not info.get("shared") and at not in (info["base"],
                                                 info["branch"]):
            raise Bailout("blocked", details=f"{key} is on {at}, not "
                          f"{info['base']}: another run's branch, which the "
                          "fixes pass does not move. Take the pass up once it "
                          "is back.")


def _take_in(loop) -> None:
    """Each fixes branch taken into its base, a fast-forward and local; one
    taken in before a stop is passed over. The base must not have moved since
    the cut, and the commits the cut stood on must be on origin: the pass
    pushes its own alone."""
    pushing = loop._push_on()
    for key, info in loop._pass_repos.items():
        root, base, name = Path(key), info["base"], Path(key).name
        info.setdefault("without", info["cut"])
        if info.get("shared"):
            continue
        if loop._worktree_dirty(root):
            raise Bailout("blocked", details=f"{root} holds uncommitted "
                          "changes that are not the fixes pass's. Commit them "
                          "elsewhere or put them away, then take the pass up.")
        if pushing and not info["pushed"] and not loop.git_ok(
                "merge-base", "--is-ancestor", info["cut"],
                f"refs/remotes/origin/{base}", root=root):
            raise FixesLeftOut(
                f"{base} in {name} held commits origin/{base} lacks when the "
                "fixes branch was cut, and the pass pushes its own alone")
        if loop._current_branch(root) != base:
            loop.git("checkout", base, root=root)
        if info.get("tip") or info["landed"]:       # by an older plugin's pass
            continue
        if not loop.git("branch", "--list", info["branch"], root=root):
            raise FixesLeftOut(f"{info['branch']} is gone from {name}")
        if not loop.git_ok("merge-base", "--is-ancestor", base, info["branch"],
                           root=root):
            raise FixesLeftOut(f"{base} in {name} moved since the fixes branch "
                               "was cut, so the fixes cannot go in as a "
                               "fast-forward")
        loop.git("merge", "--ff-only", info["branch"], root=root)
        info["tip"] = loop.git("rev-parse", base, root=root)
        loop._save_state()
        loop.log(f"[fixes] {len(info['commits'])} commit(s) of "
                 f"{info['branch']} taken into {base} in {name}")


def _round(loop, fx: dict) -> None:
    """The pass's round of Delivery (delivery.deliver has the run's), which
    stays open over a stop. It differs in four things. It takes a moved origin
    whatever `take_origin` says, since nobody else would, and the gate runs
    again over what that brought, with no full test run. The project's own
    commands deliver, or a plain push does, also where the plan had the slice
    delivered by hand: the pass has no session to do it. It has no plan to look
    at. And a red goes `PASS`'s way."""
    rnd = delivery._open_round(loop)
    if rnd.get("pass") is None:
        rnd["pass"] = "fixes"
        for gate in delivery._record(loop)["gates"].values():
            gate.pop("gate_red", None)      # the run's last, and answered
    _look_again(loop, rnd)
    while True:
        _read(loop, fx)
        if loop._push_on():     # on record before a stop, over which another
            delivery._anything_owed(loop)       # hand may push
        _hold(loop, fx)
        stood = {key: info["tip"] for key, info in loop._pass_repos.items()}
        try:
            if delivery._gate(loop, rnd, PASS) == delivery.FIXED:
                continue
        except Bailout as late:
            if late.reason != "timeout":
                raise
            _late(loop, rnd, stood, late.details)
            continue
        delivery._checks(loop, rnd, PASS)
        if not loop._push_on():
            loop.log("[fixes] the project does not push — the fixes stay local")
            delivery._over(loop, rnd, delivery.KEPT)
            return
        if loop._take_test_origin():
            continue
        if left := delivery._left(loop):
            raise FixesLeftOut("origin moved, and the driver could not take it "
                               "in: " + "; ".join(f"{root.name}, {why}"
                                                  for root, why in left))
        if delivery._anything_owed(loop) and loop.devlock.configured \
                and not loop.devlock.held:
            loop._acquire_devlock("fixes delivery")
            continue            # origin may have moved up to here
        owed_ = delivery._next(loop, rnd)
        if owed_ is None:
            failed = any("went_on" in row and row["outcome"] == delivery.FAILED
                         for row in rnd["pushes"])
            delivery._over(loop, rnd,
                           delivery.FAILED if failed else delivery.ALL)
            return
        root, base, row = owed_
        if row is None and delivery._ends(loop, root, base)[1] \
                != stood[str(root)]:
            continue            # the gate and the checks come first
        if delivery._send(loop, rnd, root, base, row, PASS) == delivery.FAILED:
            _ask_rollout(loop, fx, rnd["pushes"][-1])


def _look_again(loop, rnd: dict) -> None:
    """The push whose rollout failed as the pass stopped, followed once more
    unless the operator went on over it: a rollout that was late, or that was
    put right since, reads as delivered then."""
    for row in rnd["pushes"][-1:]:
        if row["outcome"] == delivery.FAILED and "went_on" not in row:
            delivery._record(loop)["unsettled"][row["repo"]] = {
                "from": row["from"], "commit": row["commit"]}
            loop._save_state()


def _late(loop, rnd: dict, stood: dict, details: str) -> None:
    """A gate past its time, once more on the same trees, and then the fixes
    are left out."""
    if stood in rnd.setdefault("late", []):
        raise FixesLeftOut("the fixes were made, and the gate timed out on "
                           f"them twice ({details})")
    rnd["late"].append(stood)
    loop._save_state()
    loop.log("[fixes] the gate timed out with the fixes — once more on the "
             f"same tree before they are left out ({details})")


# -- a red ----------------------------------------------------------------------

def _gate_red(loop, rnd: dict, root: Path, cmd: str, log: Path,
              start: int) -> str | None:
    """A red of the pass's gate. None where the gate goes on over it: run once
    more on the same tree first, then passed over where a run's gate would
    (`delivery._passed_over`), or where the same command is red on the commit
    the fixes stand on. Any other is theirs: the test-fixer has a round where
    it is a suite of the pass's own repo, and what stands after it leaves the
    fixes out."""
    again = rnd.setdefault("again", [])
    at = [str(root), cmd, loop._tree_now(root)]
    if at not in again:
        again.append(at)
        loop._save_state()
        loop.log(f"[fixes] `{cmd}` in {root.name} is red with the fixes — once "
                 "more on the same tree before anything is concluded")
        return None
    row = delivery._gate_row(loop, rnd, root, cmd, log)
    if delivery._passed_over(loop, rnd, root, row, cmd, log, start, True):
        return None
    run = delivery._keep_run(loop, rnd, f"the fixes pass's gate, round "
                             f"{rnd['round']}", [row])
    if "held" in row:
        return _held_red(loop, rnd, root, row, cmd, log)
    outcome, bare = loop._red_without(root, cmd, log, start)
    if outcome == "red":
        _report_older(loop, root, row, cmd,
                      "and once more on the commit they stand on, so it is "
                      "older than they are",
                      f"\n- the run without them: {bare}")
        delivery._accept(loop, rnd, root, cmd, log,
                         f"red without the fixes too ({bare})")
        return None
    said = ""
    if delivery._fixable(loop, row):
        if delivery._fixer_settles(loop, run, row):
            return delivery.FIXED
        rec = loop._suite_fixer(row)
        said = (". " + red_run.fixer_said(rec, run["run"])) if rec else ""
    raise FixesLeftOut(
        # the logs by their names: the slice's folder moves as it is closed
        f"the fixes were made, and `{cmd}` in {root.name} is red with them on "
        f"two runs ({log.name})"
        + (f" and green without them ({bare.name})" if outcome == "green" else
           f", and nothing shows it red without them ({bare.name})") + said)


def _held_red(loop, rnd: dict, root: Path, row: dict, cmd: str,
              log: Path) -> None:
    """A red of a component of `root` whose files another repo holds. No run
    without the fixes can be made of one: a worktree of `root` has none of
    those files. So it is the fixes' where they changed that repo, and else it
    is not."""
    held = Path(row["held"]).name if row["held"] else "no repo"
    if row["held"] in loop._pass_repos:
        raise FixesLeftOut(
            f"the fixes were made, and `{cmd}` in {root.name}, whose files are "
            f"in {held}, is red with them on two runs ({log.name})")
    _report_older(loop, root, row, cmd,
                  f"and its files are in {held}, which they did not change")
    delivery._accept(loop, rnd, root, cmd, log,
                     f"its files are in {held}, which the fixes did not change")


def _report_older(loop, root: Path, row: dict, cmd: str, why: str,
                  more: str = "") -> None:
    """The entry of a red the fixes did not make, once a command: `why` that is
    known, and `more` of what the runs left."""
    verb, name = row["verb"], red_run.suite(row)
    headline = f"{name}'s {verb} is red without the fixes pass's commits too"
    if find_by_headline(loop.slice_dir, "defect", headline):
        return
    loop._report(
        "defect", headline,
        f"`{cmd}` went red twice in {root.name} with the fixes in, {why}. The "
        "slice's full test run did not leave it red.\n\n"
        f"- the run with the fixes: {row['log']}{more}",
        consequence=f"this {verb} goes red in any run, a phase's gate, a full "
                    "test run or CI, until it is fixed. The fixes went out "
                    "past it.",
        provenance="witnessed — the fixes pass's gate",
        proposal=f"card: make {name}'s {verb} pass, starting from the runs "
                 "above",
        labels=loop._noted_labels(row))


def _build_red(loop, run: dict, rows: list[dict]) -> bool:
    """A red build's rows: each suite has its round of the test-fixer's and
    its place, before the slice or in it, as in a run (`red_run.course`), and
    whatever stands is the operator's. No phase is appended."""
    for row in rows:
        red_run.course(loop, run, row)
    return False


# -- the stops --------------------------------------------------------------------

def _entries(fx: dict, repos=None) -> list[str]:
    """The entries whose fixes are in `repos`, all the pass's where None."""
    subjects = [subject for key, info in fx["repos"].items()
                if repos is None or key in repos
                for _, subject in info["commits"]]
    return [eid for eid in fx["entries"]
            if any(names_entry(subject, eid) for subject in subjects)]


def _ids(fx: dict, repos=None) -> str:
    return _join(_entries(fx, repos)) or "the pass's"


def _named(loop, fx: dict, repos=None) -> str:
    """The same entries as a question's body names them, each with what it
    says: the operator reads it cold."""
    said = {entry["id"]: owed._told(entry)["headline"]
            for entry in _read_store(loop.slice_dir)["entries"]}
    return _join([f"\"{said.get(eid) or 'a fix'}\" ({eid})"
                  for eid in _entries(fx, repos)]) or "the pass's"


def _waiting(loop, fx: dict) -> list[str]:
    """The repos with fixes that are not on origin."""
    return [key for key, info in loop._pass_repos.items()
            if not info["pushed"]]


def _leave(loop, fx: dict) -> dict:
    """The option that ends the pass: `--leave-out`."""
    waiting = _waiting(loop, fx)
    own = [key for key in waiting if not fx["repos"][key].get("shared")]
    line = (f"What is not on origin, {_ids(fx, waiting)}, is taken out of the "
            f"base again, stays on the branch `{loop._fixes_branch()}` and "
            "comes back to you as a card." if own else
            "Nothing more of the pass goes out.")
    if len(own) < len(waiting):
        line += (" What is committed in a shared repo stays there, and goes out "
                 "with that repo's next push.")
    if len(waiting) < len(loop._pass_repos):
        line += " What is on origin stays there."
    return {"label": "Leave the fixes out", "line": line}


def _hold(loop, fx: dict) -> None:
    """Stops the pass (`owed_hold`) on an entry owed before the push that one
    of its own sessions entered. Every other the operator has seen: they were
    asked about it before the slice went out, or have answered the report."""
    if "known" not in fx:
        return      # a pass an older plugin began
    try:
        due = [(entry, {owed.PUSH: why[owed.PUSH]})
               for entry, why in owed._still_owed(loop)
               if owed.PUSH in why and entry["id"] not in fx["known"]
               and not entry.get("ruling")]
        due, failed = owed._unmet(loop, due)
    except ReportError as e:
        raise Bailout("protocol_failure", details="the close-out report cannot "
                      "be read for what the fixes owe before their push "
                      f"({e}) — fix it, then take the pass up") from None
    if not due:
        return
    asks = []
    for entry, why in due:
        told, action = owed._told(entry), entry.get("kind") == "action"
        opening = (
            "Do this before the fixes go out: " if action else
            "I recommend leaving the fixes out: what a push has sent out "
            "cannot be taken back, and this pass has no phase to fix it in. ")
        waits = (f"Their push waits on it, since {owed._marked(entry, why[owed.PUSH])}. "
                 f"It was entered while they were made: {_named(loop, fx)}. "
                 "None of those that wait is on origin.")
        unmet = failed.get(entry["id"]) or ()
        ask = ({"kind": "action", "headline": told["headline"],
                **{key: entry[key] for key in ("options", "check")
                   if entry.get(key)}} if action else
               {"kind": "decision",
                "headline": "Leave the fixes out, or push them with this: "
                            f"{told['headline']}",
                "options": [_leave(loop, fx),
                            {"label": "Go on",
                             "line": "The push goes out with this as it "
                                     "stands, on your word."}],
                "recommend": "Leave the fixes out"})
        asks.append({**ask, "id": entry["id"], "body": "\n\n".join(
            [opening + waits,
             *(["**Not met yet:**\n\n" + "\n".join(f"- {u}" for u in unmet)]
               if unmet else ()),
             *map(owed._kept, owed._section(entry))])})
    raise Bailout(
        "owed_hold", question=True, asks=asks,
        details="owed before the push of the fixes, neither struck nor "
                "cleared: " + ", ".join(entry["id"] for entry, _ in due))


def _check_hold(loop, root: Path, base: str, ran: dict, over: str) -> None:
    """The stop on a check that holds the push. As in a run nothing passes it
    but the check itself."""
    said = delivery._held_said(root, base, ran, over)
    fx = loop.state["fixes"]
    waits = ("What waits there was committed since the fixes went out, by the "
             "test-fixer or over a stop, and it is not on origin."
             if fx["repos"][str(root)]["pushed"] else
             f"What waits there is {_named(loop, fx, [str(root)])}, ruled "
             "`fix now` and gated, and it is not on origin.")
    raise Bailout(
        "delivery_hold", question=True,
        details=f"the project's check before the push holds the fixes. {said} "
                f"(output: {ran['log']}). The pass taken up again runs the "
                "check again.",
        asks=[{
            "kind": "decision",
            "headline": f"Clear what holds {root.name}'s push, or leave the "
                        "fixes out",
            "body": f"The project's check before a push did not pass: {said}. "
                    f"{waits}\n\n" + delivery._dropped(loop, root, ran["cmd"])
                    + delivery.HOLD_ADVICE
                    + f"The end of its output:\n\n{delivery._tail(ran['log'])}",
            "options": [delivery.CLEAR, delivery.ACCEPT, _leave(loop, fx)],
            "recommend": delivery.CLEAR["label"]}])


def _rest(loop, fx: dict) -> str:
    """What going on over a push means for the repos behind it."""
    waiting = _waiting(loop, fx)
    return (f" Then {_ids(fx, waiting)} goes out, in "
            f"{_join([Path(key).name for key in waiting])}." if waiting else "")


def _ask_build(loop, name: str, root: Path, row: dict, rows: list[dict],
               rebuilt: bool) -> None:
    """The stop on a red build. The recommendation is another build until one
    came out red as well, or the tests are red here too: then a card, since the
    pass has no phase that fixes it."""
    fx = loop.state["fixes"]
    _read(loop, fx)
    fx["asked_on"] = [row["repo"], row["commit"]]
    here = [r for r in rows if r["component"]]
    body, details, fixer = delivery._build_facts(loop, name, rows)
    go_on, build = "Go on", delivery.BUILD_AGAIN["label"]
    why = ("I recommend a card for it: a second build of the same code was "
           "red, so a third would most likely be as well." if rebuilt else
           "I recommend a card for it: the tests are red in this environment "
           "too, so another build would most likely be red as well."
           if here else delivery._why_again(rows[0]))
    raise Bailout(
        "delivery_red", question=True,
        details=f"{name} is red, and the fixes pass has no phase to send it "
                "to:\n" + "\n".join(details)
                + "\nThe pass taken up again follows the same commit, and has "
                  "it built again where it is still red.",
        asks=[{
            "kind": "decision",
            "headline": f"How the fixes go on after a red build of {root.name}",
            "body": "\n\n".join([
                f"{_named(loop, fx, [str(root)])} is on origin, and the build of "
                f"`{row['commit'][:12]}` is red on "
                f"{', '.join(red_run.suite(r) for r in rows)}, so nothing says "
                "that the stage runs it."
                + (" The test-fixer did not settle it." if fixer else "")
                + f" {why}", *body]),
            "options": [
                delivery.BUILD_AGAIN,
                {"label": go_on,
                 "line": "The fixes stay on origin with their build red, and "
                         "the red is filed as a card." + _rest(loop, fx)},
                *([_leave(loop, fx)] if _waiting(loop, fx) else ())],
            "recommend": go_on if rebuilt or here else build}])


def _ask_rollout(loop, fx: dict, row: dict) -> None:
    """The stop on a failed rollout: nobody but the operator looks at the
    stage behind this pass."""
    _read(loop, fx)
    said = next((was["event"] for was in _pushes(loop, fx) if "event" in was
                 and (was["repo"], was["commit"]) == (row["repo"],
                                                      row["commit"])), None)
    if said:                # the same push, looked at again
        row["event"] = said
    fx["asked_on"] = [row["repo"], row["commit"]]
    name, ran = Path(row["repo"]).name, row["follow"]
    delivery._rollout_entry(
        loop, row, "Notable events",
        f"The rollout of {name} at {row['commit'][:12]} failed",
        "what the stage runs is not known. The fixes pass stopped on it and "
        "asked.")
    raise Bailout(
        ROLLOUT, question=True,
        details=f"{row['commit'][:12]} in {name} is on origin with its build "
                f"green, and its rollout failed or did not come: "
                f"`{ran['cmd']}`, {delivery._exited(ran)} (output: "
                f"{ran['log']}).",
        asks=[{
            "kind": "decision",
            "headline": f"What becomes of the fixes whose rollout in {name} "
                        "failed",
            "body": f"{_named(loop, fx, [row['repo']])} is on origin as "
                    f"`{row['commit'][:12]}` with its build green, and "
                    f"`{ran['cmd']}` says that its rollout failed or did not "
                    "come. I recommend looking again, once you have put right "
                    "what stopped it if anything did: a rollout that was only "
                    "late reads as delivered then.\n\nThe end of its output:"
                    f"\n\n{delivery._tail(ran['log'])}",
            "options": [
                {"label": "Look again",
                 "line": "The driver follows the same push once more. That "
                         "starts no build and pushes nothing."},
                {"label": "Go on",
                 "line": "The fixes are recorded as on origin with their "
                         "rollout failed." + _rest(loop, fx)},
                *([_leave(loop, fx)] if _waiting(loop, fx) else ())],
            "recommend": "Look again"}])


def _close_events(loop, fx: dict) -> None:
    """The events of the pass's failed rollouts struck, each with what became
    of it: the operator was asked about each, and nobody reads the report for
    them again."""
    last = {(row["repo"], row["commit"]): row for row in _pushes(loop, fx)}
    for eid, row in {row["event"]: last[row["repo"], row["commit"]]
                     for row in _pushes(loop, fx) if row.get("event")}.items():
        why = ("the same push, followed again, is delivered"
               if row["outcome"] == delivery.ALL else
               f"the operator went on over it: {row['went_on']}"
               if "went_on" in row else fx.get("reason") or "the pass is over")
        try:
            strike_entry(loop.slice_dir, eid, why, by="the run loop")
        except ReportError as e:
            loop.log(f"[fixes] {eid} not struck ({e})")


PASS = delivery.Road(_gate_red, _build_red, _check_hold, _ask_build)


# -- the end ----------------------------------------------------------------------

def _settle(loop, fx: dict) -> None:
    """Each repo at the end of the stage: with a `reason`, what is not on
    origin taken out of its base again; then what of the pass is in the base,
    on record as `landed`, and the branch deleted where all of it is. Run again
    after a stop it finds the same."""
    branch = loop._fixes_branch()
    if fx.get("reason"):
        for key, info in loop._pass_repos.items():
            if not info.get("shared") and info.get("tip"):
                _take_out(loop, Path(key), info, branch)
        for rnd in delivery._rounds(loop)[fx["rounds_before"]:]:
            if rnd["outcome"] is None:
                delivery._over(loop, rnd, LEFT, fx["reason"])
    for key, info in fx["repos"].items():
        root = Path(key)
        out = info["pushed"] or not fx.get("reason")
        info["landed"] = (loop.git("rev-parse", info["base"], root=root)
                          if out and info["commits"] else None)
        if (info["landed"] or not info["commits"]) and not info.get("shared") \
                and not info.get("kept"):
            with contextlib.suppress(Bailout):
                if loop.git("branch", "--list", branch, root=root) \
                        and loop._current_branch(root) != branch:
                    loop.git("branch", "-D", branch, root=root)
    loop._save_state()


def _take_out(loop, root: Path, info: dict, branch: str) -> None:
    """The commits of the pass that origin lacks taken out of the base of
    `root`: the branch keeps them all, and the base goes back to the commit
    they stand on. Where somebody else's came to stand on them over a stop they
    stay (`stands`), as in a repo that sessions share: taking them out would
    rewrite another's work."""
    base = info["base"]
    tip, up = loop.git("rev-parse", base, root=root), _upstream(loop, root, info)
    if tip == up:
        return
    if info.get("theirs"):
        info["stands"] = True
        loop._save_state()
        loop.log(f"[fixes] {base} in {root.name} is left as it is: "
                 f"{len(info['theirs'])} commit(s) that are not the pass's "
                 "came to stand on it")
        return
    loop.git("branch", "-f", branch, tip, root=root)
    info["kept"] = True
    delivery._record(loop)["unsettled"].pop(str(root), None)
    loop.state.setdefault("fixes_left", {})[str(root)] = tip
    loop._save_state()
    if loop._current_branch(root) == base:
        put_aside.tree(loop, "fixes", root)
        loop.git("reset", "--hard", up, root=root)
    else:                       # another run's branch, which is not moved
        loop.git("branch", "-f", base, up, root=root)
    loop.log(f"[fixes] {base} in {root.name} is back at {up[:12]}, without the "
             f"fixes; {branch} has them")
