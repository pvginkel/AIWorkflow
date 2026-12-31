#!/usr/bin/env python3
"""What the acceptance session is told of Delivery: each repo's pushes with how they ended, a failed
rollout first, what is still to come, and what the checks before the pushes wrote.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from collections.abc import Iterable
from pathlib import Path

import check_table
from delivery_commands import _exited
from delivery_order import _plan_order
from delivery_record import (
    ACCEPTED,
    ALL,
    BY_AGENT,
    FAILED,
    FOLLOW,
    KEPT,
    PUSH,
    PUSHED,
    RED,
    _record,
    _rounds,
)
from delivery_red_build import _red_left, _reds
from delivery_repos import _going, _held_back, _out_there, _repos, _standing
from delivery_rollouts import _broken, _unseen
from delivery_rounds import NO_FOLLOW, by_driver
from gate_commands import gate_cmd_key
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
    DELIVERY_GATE_KEPT,
    DELIVERY_GATE_LEFT_OUT,
    DELIVERY_GATE_ROW,
    DELIVERY_GATES_BLOCK,
    DELIVERY_KEPT,
    DELIVERY_ORDER,
    DELIVERY_UNREAD_ROW,
    DELIVERY_YOURS,
)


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
    return [DELIVERY_GATE_ROW.format(root=repo, outcome=row["outcome"],
                                     log=_gate_log(loop, row))
            + (DELIVERY_GATE_LEFT_OUT.format(apps=", ".join(row["left_out"]))
               if row.get("left_out") else "")
            + (DELIVERY_GATE_KEPT.format(cmds=_by_component(row["kept"]))
               if row.get("kept") else "")
            for repo, row in sorted(_last_gates(loop).items())]


def _last_gates(loop) -> dict[str, dict]:
    """The history row of the last run of the gate before the push, by its
    repo."""
    return {row.get("repo", str(loop.repo_root)): row
            for row in loop.state["history"]
            if row.get("role") == "delivery-gate"}


def _gate_log(loop, row: dict) -> Path:
    """The log of that run."""
    return loop.slice_dir / f"delivery_gate_r{row['round']}.log"


def _by_component(cmds: Iterable[str]) -> str:
    """The gate commands `cmds` as each component with its verbs."""
    verbs: dict[str, list[str]] = {}
    for cmd in cmds:
        component, verb = gate_cmd_key(cmd.split())
        verbs.setdefault(component, []).append(verb)
    return ", ".join(f"{component} ({', '.join(ran)})"
                     for component, ran in verbs.items())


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
