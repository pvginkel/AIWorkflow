#!/usr/bin/env python3
"""The questions the fixes pass stops on, each with its document: an entry owed before the push, a
push that nobody was asked about, a check that holds it, a red build and a failed rollout. And what
such a document says of the fixes that wait.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from pathlib import Path

import check_table
import delivery_checks
import delivery_commands
import delivery_red_build
import delivery_repos
import delivery_rollouts
import let_out
import owed
import push_ask
import red_run
from close_out_store import ReportError, _read_store
from close_out_text import _join
from fixes_commits import _pushes, _read, names_entry
from loop_errors import Bailout
from project_command import tail as _tail

# The stops `--go-on` goes on over, each about a push that is out.
RED, ROLLOUT = "delivery_red", "rollout_failed"
GONE_OVER = (RED, ROLLOUT)


def _or_left_out(loop, fx: dict, stop: Bailout) -> Bailout:
    """A stop over the environment that asks the operator, with the way out
    that ends the pass beside it."""
    for ask in stop.asks or () if stop.question else ():
        ask.setdefault("options", [DONE]).append(_leave(loop, fx))
    return stop


PUSH = "Push them"
DONE = {"label": "Done", "line": "The pass goes on from where it stopped."}


def _ids(fx: dict, waiting: list[str]) -> str:
    """The entries with a commit that waits in `waiting`, empty for none: a
    test-fixer's commit is no entry's."""
    ids = _entries(fx, waiting, waiting=True)
    return _join(ids) if ids else ""


def _entries(fx: dict, repos=None, waiting: bool = False) -> list[str]:
    """The entries whose fixes are in `repos`, all the pass's where None; given
    `waiting`, those with a commit that is not on origin."""
    subjects = [subject for key, info in fx["repos"].items()
                if repos is None or key in repos
                for sha, subject in info["commits"]
                if not waiting or sha not in info.get("out", ())]
    return [eid for eid in fx["entries"]
            if any(names_entry(subject, eid) for subject in subjects)]


def _named(loop, fx: dict, repos=None, waiting: bool = False) -> str:
    """The same entries as a question's body names them, each with what it
    says: the operator reads it cold."""
    said = {entry["id"]: owed._told(entry)["headline"]
            for entry in _read_store(loop.slice_dir)["entries"]}
    named = [f"\"{said.get(eid) or 'a fix'}\" ({eid})"
             for eid in _entries(fx, repos, waiting)]
    return _join(named) if named else "the pass's"


def _waiting(loop) -> list[str]:
    """The repos with something of the pass's that is not on origin."""
    return [key for key, info in loop._pass_repos.items()
            if not info["pushed"]]


def _leave(loop, fx: dict) -> dict:
    """The option that ends the pass: `--leave-out`."""
    waiting = _waiting(loop)
    own = [key for key in waiting if not fx["repos"][key].get("shared")]
    ids = _ids(fx, waiting)
    line = (f"What is not on origin{f', {ids},' if ids else ''} stays on a "
            "branch of its own"
            + (" and comes back to you as a card that names it." if ids else
               ".") if own else "Nothing more of the pass goes out.")
    if len(own) < len(waiting):
        line += (" What is committed in a shared repo stays there, and goes out "
                 "with that repo's next push.")
    if any(info["out"] for info in loop._pass_repos.values()):
        line += " What is on origin stays there."
    return {"label": "Leave the fixes out", "line": line}


def _where(fx: dict, keys: list[str]) -> str:
    """Where the fixes of these repos stand while they wait, for whoever puts
    something right by hand."""
    own = [key for key in keys if not fx["repos"][key].get("shared")]
    shared = [Path(key).name for key in keys if key not in own]
    said = []
    if own:
        info = fx["repos"][own[0]]
        said.append(
            f"The fixes stand on the branch `{info['branch']}` in "
            f"{_join([Path(key).name for key in own])}, and the base branch is "
            "without them. What has to come out of a commit comes out there, "
            "and what is committed there goes out with them.")
    if shared:
        said.append(f"In {_join(shared)}, a tree that sessions share, they "
                    "stand on the branch that is checked out there, and "
                    "anybody's push there takes them out meanwhile.")
    return " ".join(said)


def _hold(loop, fx: dict) -> None:
    """Stops the pass (`owed_hold`) on an entry owed before the push that one
    of its own sessions entered, or that they wrote on since the pass began:
    an entry they fix can turn out to hold the push up. Every other the
    operator has seen: they were asked about it before the slice went out, or
    have answered the report."""
    if "known" not in fx:
        return      # a pass an older plugin began
    noted = fx.get("noted") or {}
    try:
        due = [(entry, {owed.PUSH: why[owed.PUSH]})
               for entry, why in owed._still_owed(loop)
               if owed.PUSH in why and (
                   not entry.get("ruling") if entry["id"] not in fx["known"]
                   else let_out.raised(entry, noted.get(
                       entry["id"], len(entry["notes"]))))]
        due, failed = owed._unmet(loop, due)
    except ReportError as e:
        raise Bailout("protocol_failure", details="the close-out report cannot "
                      "be read for what the fixes owe before their push "
                      f"({e}) — fix it, then take the pass up") from None
    if not due:
        return
    asks = []
    waiting = _waiting(loop)
    leave = _leave(loop, fx)
    for entry, why in due:
        told, action = owed._told(entry), entry.get("kind") == "action"
        opening = (
            "Do this before the fixes go out: " if action else
            "I recommend leaving the fixes out: what a push has sent out "
            "cannot be taken back, and this pass has no phase to fix it in. ")
        waits = (f"Their push waits on it, since {owed._marked(entry, why[owed.PUSH])}. "
                 + ("It was entered" if entry["id"] not in fx["known"] else
                    "That was written on it")
                 + f" while they were made. What waits is "
                 f"{_named(loop, fx, waiting, waiting=True)}. "
                 + _where(fx, waiting))
        unmet = failed.get(entry["id"]) or ()
        own = list(entry.get("options") or ())
        ask = ({"kind": "action", "headline": told["headline"],
                "options": [*(own or [DONE]), leave],
                **({"check": entry["check"]} if entry.get("check") else {})}
               if action else
               {"kind": "decision",
                "headline": "Leave the fixes out, or push them with this: "
                            f"{told['headline']}",
                "options": [leave, {"label": "Go on",
                                    "line": "The push goes out with this as it "
                                            "stands, on your word."}],
                "recommend": leave["label"]})
        asks.append({**ask, "id": entry["id"], "body": "\n\n".join(
            [opening + waits,
             *(["**Not met yet:**\n\n" + "\n".join(f"- {u}" for u in unmet)]
               if unmet else ()),
             *map(owed._kept, owed._section(entry)),
             *(["What was written on it since:\n\n" + "\n\n".join(
                 owed._quote(note["text"])
                 for note in entry["notes"][noted[entry["id"]]:])]
               if entry["id"] in fx["known"] else ()),
             *(["What it offers of its own:\n\n" + "\n".join(
                 f"- {option['label']}: {option['line']}" for option in own)]
               if own and not action else ())])})
    raise Bailout(
        "owed_hold", question=True, asks=asks,
        details="owed before the push of the fixes, neither struck nor "
                "cleared: " + ", ".join(entry["id"] for entry, _ in due))


def _ask_push(loop, fx: dict) -> None:
    """Stops the pass (`push_ask`) before its first push where a fix would go out
    in a repo that the operator agreed to no push of, and that the run did not
    push either: a push that deploys wants their word where no grant has it
    (push_ask.py)."""
    new = [root for root, _ in push_ask.unasked(loop, delivery_repos._going(loop))
           if str(root) not in (fx.get("run_pushed") or ())]
    if not new:
        return
    names, keys = _join([root.name for root in new]), list(map(str, new))
    raise Bailout(
        "push_ask", question=True,
        details=f"nobody was asked about a push of {names}. A fix is to go out "
                "there, the run pushed nothing in it, and no grant covers a push "
                "that deploys. The pass taken up again names it with "
                "`--ask-push`, or ends with `--leave-out`.",
        asks=[{
            "kind": "decision",
            "headline": f"Push the fixes in {names}, which deploys",
            "body": "I recommend it: you ruled "
                    f"{_named(loop, fx, keys, waiting=True)} `fix now`, and "
                    "nothing of that is on a stage before this push. The driver "
                    "gates it first and has the project's checks read it. The "
                    f"slice's run pushed nothing in {names}, so no push there was "
                    f"put to you. {push_ask.deploys(loop)}\n\n"
                    f"{_where(fx, keys)}",
            "options": [{"label": PUSH,
                         "line": f"The fixes in {names} go out once their gate "
                                 "is green, and deploy."}, _leave(loop, fx)],
            "recommend": PUSH}])


def _check_hold(loop, root: Path, base: str, ran: dict, over: str) -> None:
    """The stop on a check that holds the push. As in a run nothing passes one
    that the file names but the check itself."""
    said = delivery_checks._held_said(root, base, ran, over)
    gone = check_table.dropped(loop, root, ran["cmd"])
    fx, key = loop.state["fixes"], str(root)
    waits = ("What waits there was committed since the fixes went out, by the "
             "test-fixer or over a stop, and it is not on origin."
             if fx["repos"][key]["out"] else
             f"What waits there is {_named(loop, fx, [key])}, ruled "
             "`fix now` and gated, and it is not on origin.")
    raise Bailout(
        "delivery_hold", question=True,
        details=f"the project's check before the push holds the fixes. {said} "
                f"(output: {ran['log']}). The pass taken up again runs the "
                "check again." + (check_table.READ_HERE if gone else ""),
        about=check_table.about(root, ran["cmd"], gone),
        asks=[{
            "kind": "decision",
            "headline": f"Clear what holds {root.name}'s push, or leave the "
                        "fixes out",
            "body": f"The project's check before a push did not pass: {said}. "
                    f"{waits} {_where(fx, [key])}\n\n"
                    + (gone or delivery_checks.HOLD_ADVICE)
                    + f"The end of its output:\n\n{_tail(ran['log'])}",
            "options": [delivery_checks.CLEAR,
                        check_table.RETIRE if gone else delivery_checks.ACCEPT,
                        _leave(loop, fx)],
            "recommend": delivery_checks.CLEAR["label"]}])


def _behind(loop, fx: dict) -> str:
    """What going on over a push means for the repos behind it."""
    waiting = _waiting(loop)
    return (f" Then {_ids(fx, waiting) or 'what waits'} goes out, in "
            f"{_join([Path(key).name for key in waiting])}." if waiting else "")


def _left_beside(fx: dict, key: str) -> list[str]:
    """The paragraph of a question put once something was left out: what that
    was, since the cards say it only behind the pass's end."""
    if not fx.get("reason"):
        return []
    beside = fx["repos"][key].get("kept_on")
    return ["What was not on origin is left out by now, and its entries come "
            f"back as cards: {fx['reason']}."
            + (f" What came behind this push is on the branch `{beside}`."
               if beside else "")]


def _ask_build(loop, name: str, root: Path, row: dict, rows: list[dict],
               came_back: str | None) -> None:
    """The stop on a red build. The recommendation is another build until the
    red came back in one (`delivery_red_build._came_back`), or the tests are
    red here too: then a card, since the pass has no phase that fixes it."""
    fx = loop.state["fixes"]
    _read(loop, fx)
    fx["asked_on"] = [row["repo"], row["commit"]]
    here = [r for r in rows if r["component"]]
    body, details, fixer = delivery_red_build._build_facts(loop, name, rows)
    go_on, build = "Go on", delivery_red_build.BUILD_AGAIN["label"]
    again = came_back == delivery_red_build.SAME
    why = ("I recommend a card for it: a second build of the same code was "
           "red on it too, so a third would most likely be as well." if again else
           "I recommend a card for it: the tests are red in this environment "
           "too, so another build would most likely be red as well."
           if here else delivery_red_build._why_again(rows[0]))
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
                f"{', '.join(red_run.suite(r) for r in rows)}."
                + (" The test-fixer did not settle it." if fixer else "")
                + " " + (delivery_red_build.OTHER_BEFORE
                         if came_back == delivery_red_build.OTHER else "")
                + why, *_left_beside(fx, str(root)), *body]),
            "options": [
                delivery_red_build.BUILD_AGAIN,
                {"label": go_on,
                 "line": "The fixes stay on origin with their build red, and "
                         "the red is filed as a card." + _behind(loop, fx)},
                *([_leave(loop, fx)] if _waiting(loop) else ())],
            "recommend": go_on if again or here else build}])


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
    delivery_rollouts._rollout_entry(
        loop, row, "Notable events",
        f"The rollout of {name} at {row['commit'][:12]} failed",
        "what the stage runs is not known. The fixes pass stopped on it and "
        "asked.")
    raise Bailout(
        ROLLOUT, question=True,
        details=f"{row['commit'][:12]} in {name} is on origin with its build "
                f"green, and its rollout failed or did not come: "
                f"`{ran['cmd']}`, {delivery_commands._exited(ran)} (output: "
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
                    f"\n\n{_tail(ran['log'])}"
                    + "".join(f"\n\n{part}" for part in
                              _left_beside(fx, row["repo"])),
            "options": [
                {"label": "Look again",
                 "line": "The driver follows the same push once more. That "
                         "starts no build and pushes nothing."},
                {"label": "Go on",
                 "line": "The fixes are recorded as on origin with their "
                         "rollout failed." + _behind(loop, fx)},
                *([_leave(loop, fx)] if _waiting(loop) else ())],
            "recommend": "Look again"}])
