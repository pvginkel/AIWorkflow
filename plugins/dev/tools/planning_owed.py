#!/usr/bin/env python3
"""The actions a plan owes the operator: one entry per `## Push holds` repo, listing the criteria
verification.json marks `owed_after` that push, and one per other act a criterion is owed after, in
the plan-writer's words (`owed_act`, `owed_how`, `owed_work`). Criteria that do not word their act
go back to the writer's session once. At exit 0 the loop enters each action into the slice's
close-out report, once, however often it reruns. It renders nothing: the report is the run's to
render, and registering it the run's continuation.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
import textwrap
from pathlib import Path

import by_hand
import github_target
from close_out_edits import SEEDED, seed_action
from close_out_store import ReportError, store_path
from plan_rulings import parse_push_holds
from planning_basics import Bailout
from planning_prompts import OWED_NUDGE_PROMPT

PLAN_TEMPLATE_DOC = Path(__file__).resolve().parents[1] / "docs" / "plan-template.md"

# The width a criterion quoted in a push hold's action is shortened to.
SEED_CRITERION_WIDTH = 100

# How a criterion words the act it waits on (docs/plan-template.md
# § verification.json): the act, how to do it, and the work after it.
OWED_TEXTS = ("owed_act", "owed_how", "owed_work")


def _target_key(target: str) -> str:
    """A hold target or an `owed_after` as the seed compares them — the
    backticks and trailing slash a hand-written one may carry set aside."""
    return target.strip().strip("`").strip().rstrip("/")


def _owed_text(item: dict, key: str) -> str:
    """A text the plan-writer gave a criterion, its outer blanks off; empty
    where it gave none, or no text."""
    value = item.get(key)
    return value.strip() if isinstance(value, str) else ""


def owed_groups(items: list[dict]) -> dict[str, list[dict]]:
    """The criteria marked `owed_after`, by the act they wait on
    (`_target_key` of the `owed_after`, on one line), each in file order."""
    groups: dict[str, list[dict]] = {}
    for item in items:
        after = " ".join(_owed_text(item, "owed_after").split())
        if after:
            groups.setdefault(_target_key(after), []).append(item)
    return groups


def _ids(items: list[dict]) -> list[str]:
    return [str(item.get("id") or "?") for item in items]


def _owed_words(owed: list[dict], headline: str = "") -> list[str]:
    """What the criteria sharing an act say of it, a paragraph each and none
    twice: each one's `owed_act` but the action's `headline`, and its
    `owed_how`, whole."""
    texts = [text for item in owed
             for text in (_owed_text(item, "owed_act"), _owed_text(item, "owed_how"))]
    return [text for text in dict.fromkeys(texts)
            if text and " ".join(text.split()) != headline]


def _owed_proposal(owed: list[dict], stock: str, act: str = "") -> str:
    """The proposal of an owed act: `stock`, which asks for the operator's
    word that it has happened; or, where settling a criterion is work after
    the act, `act`, that work, and what their word settles of the rest."""
    works = list(dict.fromkeys(
        work for item in owed
        if (work := " ".join(_owed_text(item, "owed_work").split()))))
    if not works:
        return stock
    rest = _ids([item for item in owed if not _owed_text(item, "owed_work")])
    said = [work if work.endswith((".", "!", "?")) else f"{work}."
            for work in works]
    if rest:
        said.append("Your word that it has happened settles "
                    f"{', '.join(rest)}: the session writes it into "
                    "verification.json.")
    return " ".join([act, *said] if act else said)


def owed_faults(items: list[dict], held: set[str]) -> list[str]:
    """What keeps the criteria's own words from seeding the actions they are
    owed after, one line each; `held` are the push holds' targets, by
    `_target_key`. An act takes its `owed_act` and its `owed_how` from any
    of the criteria that share it, and a held push takes neither, since the
    loop words that act itself."""
    faults: list[str] = []
    for item in items:
        vid = item.get("id") or "?"
        for key in OWED_TEXTS:
            if key not in item:
                continue
            if not _owed_text(item, key):
                faults.append(f"{vid}: `{key}` holds no text")
            elif not _owed_text(item, "owed_after"):
                faults.append(f"{vid}: `{key}` without `owed_after`")
    for after, group in owed_groups(items).items():
        who = f"{', '.join(_ids(group))}, owed after `{after}`"
        acts = {_owed_text(item, "owed_act") for item in group} - {""}
        how = any(_owed_text(item, "owed_how") for item in group)
        if after in held:
            if acts or how:
                faults.append(f"{who}: a held push, which the loop words, "
                              "takes no `owed_act` or `owed_how`")
            continue
        if not acts:
            faults.append(f"{who}: no `owed_act`")
        elif len(acts) > 1:
            faults.append(f"{who}: {len(acts)} different `owed_act`s for one act")
        if not how:
            faults.append(f"{who}: no `owed_how`")
    return faults


class PlanningOwed:
    """`PlanLoop`'s seed of the actions the plan already owes."""

    def _owed_faults(self) -> list[str]:
        """`owed_faults` of the plan as it stands; an unreadable plan is the
        GO check's to report."""
        try:
            holds, _ = parse_push_holds(self.plan_path.read_text())
        except OSError:
            holds = []
        return owed_faults(self._criteria(),
                           {_target_key(target) for target, _ in holds})

    def _check_owed(self, round_: int) -> None:
        """Criteria that do not word the act they are owed after go back to
        the writer's session once. What is still missing is logged, never a
        bail: the seed then heads the action by its `owed_after`."""
        faults = self._owed_faults()
        if not faults or not self._session:
            return
        label = f"[plan-writer r{round_}]"
        self.log(f"{label} verification.json: {len(faults)} fault(s) in what "
                 "the operator is asked to do")
        self._nudge(OWED_NUDGE_PROMPT.format(
            path=self.slice_dir / "verification.json",
            faults="\n".join(f"- {fault}" for fault in faults),
            contract=PLAN_TEMPLATE_DOC),
            self._session, label, "plan-writer")
        dirty = self._slice_dirty_paths()
        if dirty:
            raise Bailout(
                "protocol_failure",
                details="plan-writer left the slice folder uncommitted after "
                        "its owed-action nudge: " + ", ".join(dirty))
        for fault in self._owed_faults():
            self.log(f"{label} not worded after a nudge: {fault}")

    def _held_repo_name(self, target: str) -> str:
        """The held repo's directory name as the run loop's push check names
        it: that of `_held_root`. The seeded headline is then the one that
        check would write, so it finds this entry instead of adding its own."""
        root = self._held_root(target)
        return target if root is None else root.name

    def _held_root(self, target: str) -> Path | None:
        """Where the held repo is, as the run loop has it
        (`_resolve_target(target).git_root`): a sibling path, resolved against
        the code repo; a GitHub target's clone (the path alone — nothing is
        cloned here), None for one that does not read; a component's, the code
        repo."""
        if github_target.is_github(target):
            try:
                return github_target.clone_path(target)
            except ValueError:
                return None
        if target.startswith("/"):
            return Path(target)
        if target.startswith("../"):
            return (self.repo_root / target).resolve()
        return self.repo_root

    def _criteria(self) -> list[dict]:
        """verification.json's items, as far as they read — the seed is a
        convenience at exit 0, not a second check of the file."""
        try:
            items = json.loads(
                (self.slice_dir / "verification.json").read_text()
            ).get("items", [])
        except (OSError, ValueError, AttributeError):
            return []
        if not isinstance(items, list):
            return []
        return [item for item in items if isinstance(item, dict)]

    def _owed_actions(self) -> list[dict]:
        """The actions the plan owes the operator, as it stands at exit 0,
        each as `seed_action` takes it: one per repo `## Push holds` holds,
        with the criteria verification.json marks `owed_after` that push; one
        per other act a criterion is `owed_after`, with every criterion that
        shares it."""
        try:
            holds, errors = parse_push_holds(self.plan_path.read_text())
        except OSError:
            holds, errors = [], []
        for error in errors:
            self.log(f"push holds: {error} — not seeded")
        groups = owed_groups(self._criteria())
        pushes: dict[str, list[tuple[str, str]]] = {}
        for target, why in holds:
            pushes.setdefault(self._held_repo_name(target), []).append(
                (target, why))
        held = {_target_key(target) for target, _ in holds}
        return [
            *(self._push_action(name, of, [
                item for target, _ in of
                for item in groups.get(_target_key(target), [])])
              for name, of in pushes.items()),
            *(self._act_action(group) for after, group in groups.items()
              if after not in held)]

    def _push_action(self, name: str, holds: list[tuple[str, str]],
                     owed: list[dict]) -> dict:
        """The action of a held repo: the push is the act, and its headline
        the one the run loop's push check looks for. Its last paragraph is on
        the project's checks, which that one brings up to date (by_hand.py)."""
        def row(item: dict) -> str:
            desc = " ".join(_owed_text(item, "description").split())
            short = textwrap.shorten(desc, SEED_CRITERION_WIDTH,
                                     placeholder=" …")
            return f"- {item.get('id') or '?'}" + (f" — {short}" if desc else "")

        body = [f"`plan.md`'s `## Push holds` section holds `{target}`: {why}"
                for target, why in holds]
        consequence = f"until you push it, nothing {name} deploys carries the slice"
        provenance = "read — `plan.md`'s `## Push holds`"
        proposal = "Push it when the hold lifts."
        if owed:
            ids = ", ".join(_ids(owed))
            body += [*_owed_words(owed),
                     "Criteria owed after that push — the run cannot prove "
                     "them, so they stay open until the push lands and are "
                     "settled after it:",
                     "\n".join(row(item) for item in owed)]
            consequence += (f", and {ids} "
                            + ("stays" if len(owed) == 1 else "stay")
                            + " unproven")
            provenance += " and `verification.json`'s `owed_after`"
            proposal = _owed_proposal(
                owed, "Push it when the hold lifts, then say so: the session "
                      f"settles {ids} after the push.", proposal)
        root = self._held_root(holds[0][0])
        if root is not None and (
                said := by_hand.at_planning(self.repo_root, root)):
            body.append(said)
        return {"headline": f"Push {name} by hand when its hold lifts",
                "body": "\n\n".join(body), "consequence": consequence + ".",
                "provenance": f"{provenance}, {SEEDED}", "proposal": proposal,
                "settles": _ids(owed), "push": True}

    @staticmethod
    def _act_action(owed: list[dict]) -> dict:
        """The action of any other act, for the criteria that share it: its
        headline the `owed_act`, whole, its body the `owed_how` and what has
        to hold once it is done. Criteria that word no act, as those of a plan
        completed before 0.10.178, are headed by their `owed_after`."""
        ids = ", ".join(_ids(owed))
        after = " ".join(_owed_text(owed[0], "owed_after").split())
        one = len(owed) == 1
        act = next((" ".join(text.split()) for item in owed
                    if (text := _owed_text(item, "owed_act"))), "")
        words = _owed_words(owed, act)
        if not act:
            words.append(f"`verification.json` marks {ids} owed after: {after}. "
                         "The run cannot take that action; settle "
                         f"{'the criterion' if one else 'the criteria'} once "
                         "it has happened.")
        rows = [f"- {item.get('id') or '?'} — "
                + " ".join(_owed_text(item, "description").split())
                for item in owed if _owed_text(item, "description")]
        if rows:
            words.append("What has to hold once it is done:\n\n" + "\n".join(rows))
        return {
            "headline": act or f"Settle {ids} after {after}",
            "body": "\n\n".join(words),
            "consequence": f"{ids} {'stays' if one else 'stay'} unproven until "
                           "then; acceptance does not settle "
                           f"{'it' if one else 'them'}.",
            "provenance": f"read — `verification.json`'s `owed_after`, {SEEDED}",
            "proposal": _owed_proposal(
                owed, "When that has happened, say so: the session settles "
                      f"{ids} in verification.json."),
            "settles": _ids(owed)}

    def _seed_outstanding(self) -> None:
        """At exit 0, enter the actions the plan already owes into the
        close-out report, so the operator's runbook does not hang on
        a later role noticing them. One the report already holds is not
        entered again (`seed_action`): the loop reruns after questions and
        adjudication, and a slice may be replanned. What changed is committed
        under the same branch check as `_ensure_report`; a report that
        refuses an entry is logged, never a failed plan."""
        actions = self._owed_actions()
        if not actions:
            return
        self._assert_on_base()
        seeded = 0
        for action in actions:
            headline = action["headline"]
            try:
                eid, did = seed_action(self.slice_dir, **action)
            except ReportError as e:
                self.log(f"close-out entry not written ({e}): {headline}")
                continue
            if did == "held":
                self.log(f"close-out {eid} already holds: {headline}")
                continue
            seeded += 1
            self.log(f"close-out {eid}: {headline}"
                     + (" (the plan changed)" if did == "amended" else ""))
        if seeded:
            self.git("add", str(store_path(self.slice_dir)))
            self.git("commit", "-m",
                     f"slice {self.slice_num}: seed close-out "
                     "outstanding actions")
            self._push_spec()
