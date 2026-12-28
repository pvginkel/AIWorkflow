#!/usr/bin/env python3
"""Three of the `##` sections of plan.md that the run loop acts on: `## Push holds`, the repos it
does not push; `## Apps that run too`, the apps whose tests the slice owes though it changes
nothing of them; and `## Driver rulings`, where the operator overrides a rule of the loop.
Stdlib only.
"""

import re
from collections.abc import Iterator

from gate_commands import SWEEP_VERBS

# Whatever a heading says behind its words, since a section that is passed over
# is a held repo pushed, an app whose tests nobody runs, or a gate run that the
# operator waived.
PUSH_HOLDS_RE = re.compile(r"^##\s+\**Push holds\b", re.IGNORECASE)
EXTRA_APPS_RE = re.compile(r"^##\s+\**Apps that run too\b", re.IGNORECASE)
# A push hold or an extra app: what it names, and why.
NAMED_ROW_RE = re.compile(r"^\s*[-*]\s+\**`?(\S+?)`?\**\s+—\s+(\S.*?)\s*$")
# An item of a list that is none of `-` or `*`.
OTHER_ITEM_RE = re.compile(r"^\s*(?:\+|\d{1,2}[.)])\s")
DRIVER_RULINGS_RE = re.compile(r"^##\s+\**Driver rulings\b", re.IGNORECASE)
RULING_BULLET_RE = re.compile(r"^\s*[-*]\s+(\S+)\s+(.*?)\s*$")
RULING_TARGET_RE = re.compile(r"^\**`?(\S+?)`?\**$")
RULING_ACCEPT_RE = re.compile(r"^\**`?(\S+?)`?\**\s+`?(\S+?)`?$")
RULING_REVIEW_RE = re.compile(r"^\**`?R(\d+)`?\**$")
# A `rewrite` ruling's head: the review, then the ids of its findings.
RULING_REWRITE_RE = re.compile(r"^\**`?R(\d+)`?\**\s+(.*\S)$")
RULING_SEP_RE = re.compile(r"\s+—\s+")


def _section(text: str, heading: re.Pattern) -> Iterator[tuple[int, str]]:
    """The lines under the heading of plan.md that `heading` matches, each with
    its number, comments left out."""
    in_section = in_comment = False
    for line_no, line in enumerate(text.splitlines(), 1):
        if in_comment:
            in_comment = "-->" not in line
        elif line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
        elif line.startswith("#"):
            in_section = bool(heading.match(line))
        elif in_section:
            yield line_no, line


def _is_bullet(line: str) -> bool:
    return line.lstrip().startswith(("-", "*"))


def parse_push_holds(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(held target → why, structure errors) from `## Push holds`. A repo
    listed there is one this slice must not push: the push check reports it
    held instead of nudging the test session and bailing. Prose and comments
    in the section are ignored; a bullet that is not a hold is a structure
    error, because a hold the driver silently missed is a repo it would
    push."""
    holds: list[tuple[str, str]] = []
    errors: list[str] = []
    seen: set[str] = set()
    for line_no, line in _section(text, PUSH_HOLDS_RE):
        if not _is_bullet(line):
            continue
        match = NAMED_ROW_RE.match(line)
        if not match:
            errors.append(
                f"line {line_no}: `{line.strip()}` is not a push hold "
                "(`- <target> — <why>`, em dash, target written as a phase "
                "writes its `Target:`)")
            continue
        target, why = match.group(1).strip(), match.group(2).strip()
        if target in seen:
            errors.append(f"line {line_no}: `{target}` is held twice")
            continue
        seen.add(target)
        holds.append((target, why))
    return holds, errors


def parse_extra_apps(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(app, as the plan names it → why, structure errors) from `## Apps that
    run too`: the apps whose tests the full test run owes beside those of the
    apps the slice changes. Prose beside a row and comments are ignored. What
    names an app in a way the driver does not read is an error, since the app
    would be left out with nobody told: a list item that is no such row, and a
    section of prose alone."""
    rows: list[tuple[str, str]] = []
    errors: list[str] = []
    prose = 0       # the first line of it
    for line_no, line in _section(text, EXTRA_APPS_RE):
        if not (_is_bullet(line) or OTHER_ITEM_RE.match(line)):
            if line.strip():
                prose = prose or line_no
            continue
        match = NAMED_ROW_RE.match(line)
        if match:
            rows.append((match.group(1), match.group(2)))
        else:
            errors.append(
                f"line {line_no}: `{line.strip()}` names no app that runs too "
                "(`- <app> — <what would break>`, em dash, an app of another "
                "repo as `<repo path>:<app>`)")
    if prose and not (rows or errors):
        errors.append(f"line {prose}: the section names no app that runs too "
                      "in a row of its own (`- <app> — <what would break>`), "
                      "and the driver reads its rows alone")
    return rows, errors


class Ruling:
    """One `## Driver rulings` bullet: the operator overriding a fixed rule
    of the loop for one target, or for one slice review. `gate` waives the phase
    gate and the full test run's `test` row (`substitute` names what proves it
    instead, None for none); `accept` lets a red row of the full test run, or
    of a gate after it, through for one verb; `prd` authorizes Acceptance to
    run the promotion pipeline for the target (a push needs no ruling,
    production included). `proceed` names a slice review, not a target
    (`review`): where that review would ask the operator (`review_call`), the
    slice goes on with its findings recorded instead. `rewrite` names one too,
    with those of its `findings` that were taken out of the commits that had
    them (history_rewrite.py): they get no fix phase."""

    def __init__(self, kind: str, target: str, why: str,
                 verb: str | None = None, substitute: str | None = None,
                 text: str = "", findings: tuple[str, ...] = ()):
        self.kind = kind
        self.target = target
        self.why = why
        # the verb the ruling governs: a gate ruling is the `test` gate
        self.verb = "test" if kind == "gate" else verb
        self.substitute = substitute
        self.text = text
        self.findings = findings

    @property
    def key(self) -> str:
        """Identity for duplicates and the close-out's once-per-run record."""
        return " ".join(p for p in (self.kind, self.target,
                                    self.verb if self.kind == "accept"
                                    else None) if p)

    @property
    def substitute_text(self) -> str:
        return self.substitute or "no substitute"

    @property
    def review(self) -> int | None:
        """The slice review a `proceed` or a `rewrite` ruling names; None for
        every other kind."""
        return (int(self.target[1:]) if self.kind in ("proceed", "rewrite")
                else None)


RULING_GRAMMAR = (
    "`- gate <target> — <substitute or none> — <why>`, "
    f"`- accept <target> <{'|'.join(SWEEP_VERBS)}> — <why>` or "
    "`- prd <target> — <why>` or `- proceed R<n> — <why>` or "
    "`- rewrite R<n> <finding ids> — <why>`; em dashes, target "
    "written as a phase writes its `Target:`, or `<repo path>:<component>` "
    "for one component of that repo")


def parse_rulings(text: str) -> tuple[list[Ruling], list[str]]:
    """(rulings, structure errors) from `## Driver rulings`. Read like
    `## Push holds`: prose and comments ignored, and every bullet that is not
    a ruling is an error — a ruling the driver silently missed is a gate it
    runs anyway, and the run deadlocks on a red the operator already
    ruled on."""
    rulings: list[Ruling] = []
    errors: list[str] = []
    seen: set[str] = set()
    for line_no, line in _section(text, DRIVER_RULINGS_RE):
        if not _is_bullet(line):
            continue
        ruling = _parse_ruling(line)
        if ruling is None:
            errors.append(f"line {line_no}: `{line.strip()}` is not a "
                          f"driver ruling ({RULING_GRAMMAR})")
            continue
        if ruling.key in seen:
            errors.append(f"line {line_no}: `{ruling.key}` is ruled "
                          "twice")
            continue
        seen.add(ruling.key)
        rulings.append(ruling)
    return rulings, errors


def _parse_ruling(line: str) -> Ruling | None:
    """One bullet as a Ruling, None when it does not parse. The why is the
    last field and may carry em dashes of its own."""
    bullet = RULING_BULLET_RE.match(line)
    if not bullet:
        return None
    kind, rest = bullet.group(1).strip("*`").lower(), bullet.group(2)
    fields = {"gate": 3, "accept": 2, "prd": 2, "proceed": 2,
              "rewrite": 2}.get(kind)
    if fields is None:
        return None
    parts = [p.strip() for p in RULING_SEP_RE.split(rest, fields - 1)]
    if len(parts) != fields or not all(parts):
        return None
    head, why = parts[0], parts[-1]
    if kind == "accept":
        match = RULING_ACCEPT_RE.match(head)
        if not match or match.group(2) not in SWEEP_VERBS:
            return None
        return Ruling(kind, match.group(1), why, verb=match.group(2),
                      text=line.strip())
    if kind == "proceed":
        match = RULING_REVIEW_RE.match(head)
        return (Ruling(kind, f"R{int(match.group(1))}", why, text=line.strip())
                if match else None)
    if kind == "rewrite":
        match = RULING_REWRITE_RE.match(head)
        return (Ruling(kind, f"R{int(match.group(1))}", why, text=line.strip(),
                       findings=tuple(re.findall(r"[^\s,`]+", match.group(2))))
                if match else None)
    match = RULING_TARGET_RE.match(head)
    if not match:
        return None
    substitute = None
    if kind == "gate" and parts[1].strip("`").lower() != "none":
        substitute = parts[1]
    return Ruling(kind, match.group(1), why, substitute=substitute,
                  text=line.strip())
