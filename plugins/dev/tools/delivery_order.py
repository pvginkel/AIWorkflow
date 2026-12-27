#!/usr/bin/env python3
"""The order the plan gives the pushes, plan.md's `## Push order`: its parse, its targets as repos,
and what a dry run says of it.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

import re
from pathlib import Path
from typing import NamedTuple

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
