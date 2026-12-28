#!/usr/bin/env python3
"""What a role hands back for the operator to rule, and the exit 4 that puts it to them: the
hand-back (plan_questions_rN.json, plan_review_rN.json) rendered through asks.py into the slice's
asks/, one ask per question or finding, for the session to register with Pilot (docs/pilot.md).

A review finding that is a gap (`is_gap`: blocking, no options to choose between) needs no product
choice and never reaches the operator: it goes to the writer's fix pass, and a review of gaps alone
goes on to it with no exit.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
import sys
from pathlib import Path

import asks
import asks_checks
from loop_basics import _read_json
from planning_basics import Bailout
from planning_prompts import HANDBACK_NUDGE_PROMPT
from run_questions import render_asks_document

# The findings of a review that come to the operator, by the class the
# reviewer gives each in plan_review_rN.json; an advisory note stays in the
# prose review.
FINDING_CLASSES = ("blocking", "operator")


def is_gap(finding: dict) -> bool:
    """Whether a review finding is a gap: a `blocking` one that says its
    disposition as a `proposal`, with no `options` to choose between. A gap
    needs no product choice, so it goes to the writer's fix pass and never
    to the operator; an `operator` finding, or any with options, is the
    operator's to rule."""
    return finding.get("class") == "blocking" and not finding.get("options")


# ---------------------------------------------------------------------------
# The hand-backs. A `questions` verdict's plan_questions_rN.json and an
# `issues` or `questions` review's plan_review_rN.json are what the loop puts
# to the operator: each entry one ask of the exit's document.
# ---------------------------------------------------------------------------

_HANDBACK = {
    "plan-writer": ("questions", {"headline", "body", "options", "recommend",
                                  "proposal"}),
    "plan-reviewer": ("findings", {"class", "headline", "body", "options",
                                   "recommend", "proposal"}),
}


def _items(key: str, path: Path) -> tuple[list, list[str]]:
    """(the entries of a hand-back file as they stand, the fault that keeps the
    file from being read)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"{path.name} is not there"]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        return [], [f"{path.name} is no JSON: {e}"]
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [], [f'{path.name} is no {{"{key}": [...]}}']
    return items, []


def _item_fault(role: str, item, who: str) -> str | None:
    """What keeps an entry from being read as an ask: its shape, and of a
    review's finding its class and the disposition a `blocking` one says."""
    if not isinstance(item, dict):
        return f"{who} is no object"
    unknown = sorted(set(item) - _HANDBACK[role][1])
    if unknown:
        return f"{who}: no field {', '.join(unknown)}"
    cls = item.get("class")
    if role != "plan-reviewer" or cls == "advisory":
        return None
    if cls not in FINDING_CLASSES:
        return (f"{who}: `class` is blocking, operator or "
                f"advisory, not {cls!r}")
    if cls == "blocking" and not (item.get("proposal")
                                  or item.get("options")):
        return (f"{who}: a blocking finding says its "
                "disposition, as a `proposal` or `options`")
    return None


def _as_ask(scratch: dict, item: dict) -> dict:
    """An entry as the ask it puts, checked as asks.py will render it, by
    `scratch`, the store that takes it."""
    block = {k: item[k] for k in ("options", "recommend", "proposal")
             if item.get(k) not in (None, "", [])}
    kind = "decision" if ("options" in block or "proposal" in block) \
        else "question"
    asks.append(scratch, kind, item.get("headline"), item.get("body"),
                **block)
    return {"kind": kind, "headline": item["headline"],
            "body": item["body"], **block}


def read_handback(role: str, path: Path) -> tuple[list[dict], list[str]]:
    """(asks, faults) of a role's hand-back file. An entry is one ask: a
    decision where it gives `options` (with an optional `recommend`) or a
    `proposal`, a question otherwise. Of a review, a `blocking` finding must
    say its disposition, as a proposal or options, an `operator` one may
    leave the choice open, and an `advisory` one is left in the prose
    review; a review's ask keeps its `class`, which `is_gap` reads. Every
    ask is checked as asks.py will render it, so a hand-back without faults
    is a document that renders."""
    key = _HANDBACK[role][0]
    items, found = _items(key, path)
    if found:
        return [], found
    out: list[dict] = []
    scratch = asks.new_store("a hand-back")
    for n, item in enumerate(items, 1):
        who = f"{key} {n}"
        fault = _item_fault(role, item, who)
        if fault:
            found.append(fault)
            continue
        if item.get("class") == "advisory":
            continue
        try:
            ask = _as_ask(scratch, item)
        except (asks_checks.AskError, AttributeError, TypeError) as e:
            found.append(f"{who}: {e}")
            continue
        if role == "plan-reviewer":
            ask["class"] = item["class"]
        out.append(ask)
    if not out and not found:
        found.append(f"{path.name} holds no {key[:-1]} that needs a ruling")
    return out, found


def review_findings(path: Path) -> list[dict]:
    """The findings of a review's hand-back file as its history row keeps
    them: each finding's `class` and `headline`, and whether it is a gap
    (`is_gap`); none where the file is not there or holds no `findings`
    list. The file as the reviewer last wrote it, faults and all — what the
    review found, not what reached the operator."""
    data = _read_json(path)
    items = data.get("findings") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [{"class": item.get("class"), "headline": item.get("headline"),
             "gap": is_gap(item)}
            for item in items if isinstance(item, dict)]


class PlanningHandback:
    """`PlanLoop`'s hand-backs, and its exits with a document."""

    def _keep_review_findings(self, path: Path, round_: int) -> None:
        """The findings of review round `round_`'s hand-back file
        (`review_findings`) on that round's plan-reviewer row, saved; a
        `go`, which writes no file, gives its row none."""
        findings = review_findings(path)
        if not findings:
            return
        for row in reversed(self.state.get("history") or []):
            if row.get("role") == "plan-reviewer" and row.get("round") == round_:
                row["findings"] = findings
                self._save_state()
                return

    def _handback(self, role: str, path: Path, round_: int) -> list[dict]:
        """The asks a `questions` or `issues` verdict's hand-back file puts,
        each checked as asks.py will render it. A file with faults gets one
        nudge to the session that wrote it, then a bail: an ask the operator
        cannot be shown is a stop nobody can answer."""
        label = f"[{role} r{round_}]"
        entries, faults = read_handback(role, path)
        nudged = False
        if faults and self._session:
            self.log(f"{label} hand-back {path.name}: {len(faults)} fault(s)")
            self._nudge(HANDBACK_NUDGE_PROMPT.format(
                path=path, faults="\n".join(f"- {f}" for f in faults)),
                self._session, label, role)
            nudged = True
            dirty = self._slice_dirty_paths()
            if dirty:
                raise Bailout(
                    "protocol_failure",
                    details=f"{role} left the slice folder uncommitted after "
                            "its hand-back nudge: " + ", ".join(dirty))
            entries, faults = read_handback(role, path)
        if faults:
            raise Bailout(
                "protocol_failure",
                details=f"{role}'s hand-back {path.name} cannot go to the "
                        "operator" + (" after a nudge" if nudged else "")
                        + ":\n" + "\n".join(f"- {f}" for f in faults))
        return entries

    def _exit_questions(self, entries: list[dict], round_: int,
                        initial: bool) -> None:
        pass_ = "pass" if initial else "fix pass"
        self._exit_with_document(
            "plan-questions", "the plan-writer's questions", entries,
            [f"The plan-writer's {pass_} r{round_} on slice "
             f"{self.slice_num}'s plan stopped on what only you can rule. "
             "Your answers go into plan.md's rulings section in your words, "
             "and the plan loop resumes the pass with them."],
            "questions", f"QUESTIONS PENDING (plan-writer r{round_})")

    def _exit_adjudication(self, entries: list[dict], round_: int) -> None:
        """The review's document opens on its first ask: no context."""
        self._exit_with_document(
            "plan-review", "the plan review's findings", entries, [],
            "review", f"REVIEW PENDING RULINGS (plan-reviewer r{round_})")

    def _exit_with_document(self, slug: str, what: str, entries: list[dict],
                            context: list[str], reason: str,
                            headline: str) -> None:
        """Exit 4 with the asks as a document in the slice's asks/, for the
        session to register with Pilot (docs/pilot.md § The documents): its
        path on stdout and in the exit record. Nothing is committed — the
        session commits what it registers. A document that cannot be written
        is logged, and the exit stands without it."""
        document = None
        try:
            document = str(render_asks_document(
                self.slice_dir, slug, f"Slice {self.slice_num}: {what}",
                self.state.get("step"),
                # A document of one ask carries no summary (document-format).
                (f"Slice {self.slice_num}'s plan waits on {len(entries)} "
                 "rulings before the plan loop can go on"
                 if len(entries) > 1 else None),
                context, entries))
        except (asks_checks.AskError, OSError) as e:
            self.log(f"{headline}: the document was not written: {e}")
        self._exit_facts = {"reason": reason, "document": document}
        self.log(f"{headline} — {document or 'no document'}")
        if document:
            print(f"document: {document}", flush=True)
        print(f"{headline} — register the document; its answers go into "
              "plan.md's rulings section, then rerun.", file=sys.stderr)
        sys.exit(4)
