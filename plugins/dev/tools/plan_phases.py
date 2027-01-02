#!/usr/bin/env python3
"""plan.md as the run loop reads it, and what it writes there: its phases, one phase's own
scope, the paths and the targets a phase names, the plan's size, the stamp of a phase that
landed, and the sections appended after the last one. Stdlib only.
"""

import os
import re
from collections.abc import Callable
from pathlib import Path

import github_target
from loop_basics import _read_json

# ---------------------------------------------------------------------------
# Plan parsing — `### P<id> — <title>` headings, ids [A-Za-z0-9]+, document
# order authoritative. Every ### heading in the plan is a phase heading;
# done-records live under the heading without introducing new ###s.
# ---------------------------------------------------------------------------

HEADING_RE = re.compile(r"^###\s+(.*)$")
PHASE_RE = re.compile(r"^###\s+P([A-Za-z0-9]+)\s+—\s+(.+?)\s*$")
DONE_STAMP_RE = re.compile(r"✅\s*DONE\b")
TARGET_RE = re.compile(r"^\s*\**Target\**\s*:\**\s*`?([^`]+?)`?\s*$")
# One component, or several with commas between them, each perhaps in
# backticks: they are split out of the whole value (`Phase.resolve_target`).
CREATES_RE = re.compile(r"^\s*\**Creates\**\s*:\**\s*"
                        r"(`?[^`,]+`?(?:\s*,\s*`?[^`,]+`?)*),?\s*$")
REVIEW_RE = re.compile(r"^\s*\**Review\**\s*:\**\s*`?([^`]+?)`?\s*$")
# Several paths, each perhaps in backticks or quotes: they are split out of
# the whole value (`Phase.resolve_target`), not captured one by one.
NEVER_PRINT_RE = re.compile(r"^\s*\**Never print\**\s*:\**\s*(.+?)\s*$")
# An item of any Markdown list. Its number has two digits at most: a line of
# prose may open with a year or the number of a slice.
ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d{1,2}[.)])\s")


class Phase:
    def __init__(self, id_: str, title: str, line_no: int):
        self.id = id_
        self.title = title       # includes any ✅ DONE stamp text
        self.line_no = line_no   # 0-based index of the heading line
        self.body: list[str] = []
        self.done = bool(DONE_STAMP_RE.search(title))
        self.target: str | None = None
        self.creates: list[str] = []
        self.review: str | None = None
        self.never_print: list[str] | None = None

    def resolve_target(self) -> None:
        """`Target:` and the optional `Creates:`, `Review:` and `Never
        print:`, in the same styles a plan writes them. The first line of
        each kind wins, but for `Creates:`, where every line counts: a phase
        that generates a monorepo registers `root`, `backend` and `frontend`
        at once (AIWF-332). `Creates:` declares that this phase REGISTERS
        that component in the manifest: the name cannot be in `kc project
        list` until the phase has run, so resolution and validation are told
        to expect it rather than calling it a typo. `Review:` names a file in
        the slice folder listing work the phase commits outside its Target —
        clones it commits into and leaves unpushed — whose commits the
        slice review's diff carries (`review_set_pairs`). `Never print:`
        lists paths, relative to the Target's root, whose content must never
        reach a transcript: the driver's review and gate-fixer diffs hold
        them out (`_write_review_diffs`, `_review_secrets`)."""
        for line in self.body:
            if self.target is None:
                match = TARGET_RE.match(line)
                if match:
                    self.target = match.group(1).strip()
                    continue
            match = CREATES_RE.match(line)
            if match:
                names = [n.strip().strip("`").strip()
                         for n in match.group(1).split(",")]
                self.creates.extend(n for n in dict.fromkeys(names)
                                    if n and n not in self.creates)
                continue
            if self.review is None:
                match = REVIEW_RE.match(line)
                if match:
                    self.review = match.group(1).strip()
                    continue
            if self.never_print is None:
                match = NEVER_PRINT_RE.match(line)
                if match:
                    paths = [p.strip("`'\"")
                             for p in re.split(r"[,\s]+", match.group(1))]
                    self.never_print = [p for p in paths if p] or None


def parse_plan(text: str) -> tuple[list[Phase], list[str]]:
    """(phases in document order, structure errors). Errors name what a
    fixing session needs: the offending heading or phase and what is wrong.
    A DONE phase is not required to still carry a Target — only work the
    driver may yet dispatch needs one."""
    phases: list[Phase] = []
    errors: list[str] = []
    current: Phase | None = None
    for line_no, line in enumerate(text.splitlines()):
        heading = HEADING_RE.match(line)
        if heading:
            match = PHASE_RE.match(line)
            if not match:
                errors.append(
                    f"line {line_no + 1}: `### {heading.group(1)}` is not a "
                    "phase heading (`### P<id> — <title>`, id [A-Za-z0-9]+)")
                current = None
                continue
            current = Phase(match.group(1), match.group(2), line_no)
            phases.append(current)
        elif current is not None:
            current.body.append(line)
    seen: set[str] = set()
    for phase in phases:
        if phase.id in seen:
            errors.append(f"phase id P{phase.id} appears more than once "
                          "(ids are labels, but they must be unique)")
        seen.add(phase.id)
        phase.resolve_target()
        if not phase.done and not phase.target:
            errors.append(f"phase P{phase.id} has no `Target:` line")
        # git refuses one, and a diff that it refuses reads as no change
        errors += [f"phase P{phase.id}'s `Never print:` names `{path}`, which "
                   "leads out of its Target's repo: a path in another repo is "
                   "written from that repo's own root"
                   for path in phase.never_print or ()
                   if path.startswith("/")
                   or os.path.normpath(path).split("/")[0] == ".."]
    return phases, errors


# The headings that end a phase's section: any `#`–`###`. A `####` inside a
# phase is its own, as parse_plan reads it.
SECTION_HEADING_RE = re.compile(r"^#{1,3}\s")


def phase_scope(plan_text: str, phase_id: str) -> str:
    """The plan as phase `phase_id`'s own: its section, plus everything no
    phase's section holds — the title, requirements/rulings, `## Driver
    rulings`, a not-in-scope after the phases — with every other phase cut.
    A section runs from its `###` heading to the next heading at `###` or
    above, so a `##` after the last phase is the plan's again (parse_plan
    carries it in that phase's body; it reads phases, not prose)."""
    kept: list[str] = []
    owner: str | None = None
    for line in plan_text.splitlines():
        if SECTION_HEADING_RE.match(line):
            match = PHASE_RE.match(line)
            owner = match.group(1) if match else None
        if owner is None or owner == phase_id:
            kept.append(line)
    return "\n".join(kept)


def phase_section_text(plan_text: str, phase_id: str) -> str:
    """Phase `phase_id`'s own section of the plan, its heading first, as
    phase_scope bounds it — empty where the plan has no such phase."""
    kept: list[str] = []
    owner: str | None = None
    for line in plan_text.splitlines():
        if SECTION_HEADING_RE.match(line):
            match = PHASE_RE.match(line)
            owner = match.group(1) if match else None
        if owner == phase_id:
            kept.append(line)
    return "\n".join(kept).strip("\n")


# What a path under the spec repo's slice tree looks like in a phase's text
# (AIWF-168): `slices/` opening a path, or after the spec repo's own name
# (`../PilotAppSpecs/slices/…`, `/work/PilotAppSpecs/slices/…`) — never after
# another directory, where `src/store/slices/` is a code tree's — with a name
# after it: the tree itself (`the slices/ tree`, `slices/**`) is no file a
# phase delivers. Built per spec repo name; the path is group 1.
SLICE_TREE_PATH = (r"(?:(?<![\w./-])|(?<![\w.-]){spec}/)"
                   r"(slices/[\w.-][^\s`'\"()<>\[\]{{}}|,;]*)")
# A path with a line number after it (`…/slice.md:318`) cites what a phase
# read; it plans no change there.
LINE_CITATION_RE = re.compile(r":\d")


def slice_tree_paths(phase: Phase, spec_name: str) -> list[str]:
    """The paths under the slice tree that `phase`'s own text names — its
    title and its section, up to the next heading at `###` or above, as
    phase_scope bounds it — each once, in the order named (AIWF-168). The
    driver takes every change a spec-repo phase makes under `slices/` back
    out at its merge (`_revert_slice_tree`), so on a phase targeting the
    spec repo each is a change planned where it never lands. PilotApp slice
    037's P17 had the run edit the slice's own slice.md, under a criterion
    no run could earn; only the plan review caught it. A line citation is
    not one (LINE_CITATION_RE); `spec_name` is the spec repo's directory
    name."""
    pattern = re.compile(SLICE_TREE_PATH.format(spec=re.escape(spec_name)))
    lines = [phase.title]
    for line in phase.body:
        if SECTION_HEADING_RE.match(line):
            break
        lines.append(line)
    found: list[str] = []
    for line in lines:
        for match in pattern.finditer(line):
            path = match.group(1).rstrip(".:*")
            if not LINE_CITATION_RE.search(path) and path not in found:
                found.append(path)
    return found


def slice_tree_problem(paths: list[str]) -> str:
    """The dry run's plan problem for a spec-repo phase naming `paths`
    (`slice_tree_paths`)."""
    named = ", ".join(f"`{path}`" for path in paths)
    return (f"its text names {named}, under the spec repo's slice tree — the "
            "driver takes every change a spec-repo phase makes under "
            "`slices/` back out at its merge, so a change planned there "
            "never lands and a criterion resting on it is never earned. Make "
            "a correction to the slice's own files in planning, or leave it "
            "to the wrap-up; a file the phase only reads is cited with its "
            "line (`<path>:<line>`).")


def is_repo_path(target: str) -> bool:
    """A Target naming a whole repo — a sibling path (`../Repo`, absolute)
    or a GitHub repo the driver clones (`github:<owner>/<repo>`) — rather
    than a `kc project list` component."""
    return target.startswith(("../", "/")) or github_target.is_github(target)


def split_repo(target: str) -> tuple[str, str]:
    """(the repo `target` names, written as a `Target:` writes one, "" for
    none; what it names in that repo, "" for the repo whole):
    `../Repo:core:backend` is `core:backend` of `../Repo`. The repo ends at
    the first colon after it, `github:`'s own not counted, since a
    component's name has colons too."""
    if not is_repo_path(target):
        return "", target
    prefix = github_target.PREFIX if github_target.is_github(target) else ""
    repo, _, name = target[len(prefix):].partition(":")
    return prefix + repo, name


def creation_claim(phases: list[Phase],
                   index: int) -> tuple[Phase | None, str | None]:
    """For a phase whose `Target:` did not resolve: (the phase that still
    has to create it, an error). A phase creates its own target, or an
    EARLIER one does — a later phase runs too late to help. While that
    claimer is pending the unknown name is expected, not wrong; once it is
    stamped DONE and `kc project list` still does not know the name, the
    claim was false and both phases are named. (None, None) means nothing in
    the plan claims the name — the caller's own error stands."""
    target = phases[index].target
    if not target or is_repo_path(target):
        # `Creates:` only ever names a component; a repo path either exists
        # (or clones) or it doesn't, and no declaration changes that.
        return None, None
    claimers = [p for p in phases[:index + 1] if target in p.creates]
    pending = [p for p in claimers if not p.done]
    if pending:
        return pending[0], None
    if claimers:
        return None, (
            f"Target `{target}` is declared `Creates:` by phase "
            f"P{claimers[-1].id}, which is stamped ✅ DONE — but `kc project "
            "list` does not know that component (the component set was just "
            "re-read). Register it in the manifest, or fix the name.")
    return None, None


def manifest_claimer(phases: list[Phase], index: int,
                     root_of: Callable[[str], Path | None]) -> Phase | None:
    """For a phase whose whole-repo Target has no manifest yet: the phase
    that will add it, None when none will. `Creates:` on a phase of a repo
    without a manifest can only mean the phase writes that manifest, and
    the gate is read at gate time, so from then on the repo is gated. The
    claimer is the earliest pending phase at or before this one — a later
    one runs too late, a DONE one would have left the manifest there by now
    — that declares `Creates:` on a Target resolving to the same repo.
    `root_of` is a Target's resolved repo root, None when it does not
    resolve; a claimer that does not resolve is no claimer."""
    root = root_of(phases[index].target or "")
    if root is None:
        return None
    for phase in phases[:index + 1]:
        if phase.done or not phase.creates or not phase.target:
            continue
        if root_of(phase.target) == root:
            return phase
    return None


def plan_size(slice_dir: Path, appended=()) -> dict | None:
    """The plan's size: its `phases`, as `parse_plan` counts plan.md's, less
    the ones a run appended (`appended`, state.json's `appended_phases`),
    and its `acceptance_criteria`, the items of verification.json. None
    where plan.md does not parse as a phase queue or verification.json
    holds no list of items."""
    try:
        phases, errors = parse_plan((Path(slice_dir) / "plan.md").read_text(
            encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    data = _read_json(Path(slice_dir) / "verification.json")
    items = data.get("items") if isinstance(data, dict) else None
    if errors or not phases or not isinstance(items, list):
        return None
    later = {str(a) for a in appended or ()}
    return {"phases": sum(1 for ph in phases if ph.id not in later),
            "acceptance_criteria": sum(1 for i in items if isinstance(i, dict))}


def stamp_phase(plan_path: Path, phase_id: str, date: str) -> bool:
    """Append `✅ DONE <date>` to the phase's heading line — the driver's
    mechanical stamp, applied after the merge landed.
    Returns False when the heading is not there (the caller re-parses and
    routes that as a vanished phase)."""
    lines = plan_path.read_text().splitlines(keepends=True)
    pattern = re.compile(r"^###\s+P" + re.escape(phase_id) + r"\s+—\s+")
    for i, line in enumerate(lines):
        if pattern.match(line) and not DONE_STAMP_RE.search(line):
            lines[i] = line.rstrip("\n") + f" ✅ DONE {date}\n"
            plan_path.write_text("".join(lines))
            return True
    return False


def phase_ids_after(phases: list["Phase"], taken: set[str], n: int) -> list[str]:
    """`n` ids for phases the driver appends: each the number after the
    plan's highest, skipping one the plan or `taken` already holds."""
    held = {p.id for p in phases} | set(taken)
    top = max((int(m.group(0)) for p in phases
               if (m := re.match(r"\d+", p.id))), default=0)
    ids = []
    for _ in range(n):
        top += 1
        while str(top) in held:
            top += 1
        held.add(str(top))
        ids.append(str(top))
    return ids


def append_phase_sections(text: str, sections: list[str]) -> str:
    """The plan `text` with `sections` after its last phase's section and
    before whatever section follows it."""
    lines = text.splitlines(keepends=True)
    last = max((i for i, line in enumerate(lines)
                if PHASE_RE.match(line)), default=None)
    at = len(lines)
    if last is not None:
        at = next((i for i in range(last + 1, len(lines))
                   if SECTION_HEADING_RE.match(lines[i])), len(lines))
    head = "".join(lines[:at]).rstrip("\n") + "\n\n"
    tail = "".join(lines[at:])
    return head + "\n".join(sections) + ("\n" + tail if tail else "")
