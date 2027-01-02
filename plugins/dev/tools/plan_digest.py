#!/usr/bin/env python3
"""The digest of plan.md that a phase's writer and the doc-writer get in their dispatch, and
the done-records it carries. Stdlib only.
"""

import re

from plan_phases import HEADING_RE, ITEM_RE, Phase, parse_plan

# ---------------------------------------------------------------------------
# The phase digest — the writer's orientation, rendered into its dispatch
# from what the driver already holds: the plan as it stands (rulings land
# mid-run, so it is rebuilt per round), verification.json, the slice's
# intent paragraph, and git. The plan stays the writer's to edit; the digest
# is what it reads instead of the whole file.
# ---------------------------------------------------------------------------

# The done-record's opener — `**Done (P<id>).**` (`**Done (r1).**`, `**Done
# (<date>).**`: the parenthesis is free). Universal before it was written
# down (296 of 296 done phases across both spec repos, 2026-08-23); the digest
# reads a done phase's record from that line to the end of its section. A
# done phase without one contributes its whole section — bounded by the
# ~a-page contract, never skipped.
DONE_RECORD_RE = re.compile(r"^\s*\*\*Done\b")
# The record's second marker: the `Later phases:` line that opens the list a
# following phase's writer needs. Accepted plain or bold, colon optional.
LATER_PHASES_RE = re.compile(r"^\s*\**Later phases\**:?\**\s*$", re.I)
# The plan's prose sections the digest carries verbatim, by `##` heading
# prefix (case-insensitive): the requirements/rulings (authoritative on
# intent), the requirements that go without a criterion with the record that
# lets each (the doc-writer's warrant for doc work routed to it), and what the
# slice leaves out.
DIGEST_SECTIONS = ("requirements", "without a criterion", "not in scope")
# `git diff --stat` rows kept per repo before the digest elides the middle.
DIGEST_STAT_LINES = 40


def plan_sections(text: str) -> tuple[str, dict[str, list[str]]]:
    """(the plan's title line without its `# `, `##` section heading → its
    lines including the heading). A section runs to the next `##` heading
    or to the first phase heading (`###`) — the phases are not prose."""
    title = ""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.startswith("## "):
            current = line[3:].strip()
            sections[current] = [line]
        elif HEADING_RE.match(line):
            current = None
        elif current is not None:
            sections[current].append(line)
    return title, sections


def slice_intent(slice_text: str) -> str:
    """The first paragraph of slice.md after its frontmatter and title — the
    slice's intent in the triage session's words. Empty when the file has
    none."""
    lines = slice_text.splitlines()
    start = 0
    if lines and lines[0] == "---":
        # A frontmatter block (the tracker id triage filed the slice under).
        # An opener with no closer is not frontmatter at all — a document that
        # starts on a horizontal rule — so it is read from the top as before.
        close = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
        if close is not None:
            start = close + 1
            while start < len(lines) and not lines[start].strip():
                start += 1
    if start < len(lines) and lines[start].startswith("# "):
        start += 1
    para: list[str] = []
    for line in lines[start:]:
        if line.strip():
            para.append(line)
        elif para:
            break
    return "\n".join(para)


def done_record(phase: Phase) -> list[str]:
    """A done phase's record: from its `**Done` opener to the end of the
    section, or the whole section when no opener is there."""
    body = phase.body
    for i, line in enumerate(body):
        if DONE_RECORD_RE.match(line):
            body = body[i:]
            break
    return _strip_blank(body)


def done_record_summary(phase: Phase) -> list[str] | None:
    """A done phase's record reduced to its two summary parts: the opener
    paragraph (what landed and the tests run) and the `Later phases:`
    list right after it (what is settled, what a later phase may use or is
    owed). None when the record has no opener, or no `Later phases:` list
    behind the opener — there is nothing to reduce, so the caller carries
    the record whole.

    Blank lines between the label and its list are skipped. Only a list item
    counts behind them: other text there is the record's own, and the label
    has nothing behind it.

    The record is the phase's own story: rounds, witnessed reds, the gate
    line. A later phase's writer needs none of that, only the outcome and
    what it inherits — so the summary is what its digest receives. The whole
    record stays in the plan for the reviewer and the doc phase."""
    record = done_record(phase)
    if not record or not DONE_RECORD_RE.match(record[0]):
        return None
    i = 0
    opener: list[str] = []
    while i < len(record) and record[i].strip():
        opener.append(record[i])
        i += 1
    while i < len(record) and not record[i].strip():
        i += 1
    if i >= len(record) or not LATER_PHASES_RE.match(record[i]):
        return None
    label, i = record[i], i + 1
    first = i
    while i < len(record) and not record[i].strip():
        i += 1
    if i >= len(record) or (i > first and not ITEM_RE.match(record[i])):
        return None
    listed: list[str] = []
    while i < len(record) and record[i].strip():
        listed.append(record[i])
        i += 1
    return [*opener, "", label, *listed]


def records_without_summary(plan_text: str, phase_id: str) -> list[str]:
    """The ids of the done phases before `phase_id` whose record has no
    summary to carry — the digest gives their writer the whole thing. The
    driver logs one line per id and acts no further: a record off-shape is a
    finding for the readout, never a bail."""
    phases, _ = parse_plan(plan_text)
    idx = next((i for i, p in enumerate(phases) if p.id == phase_id), None)
    if idx is None:
        return []
    return [p.id for p in phases[:idx]
            if p.done and done_record_summary(p) is None]


def _strip_blank(lines: list[str]) -> list[str]:
    start, end = 0, len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def _trim_stat(stat: str) -> str:
    lines = stat.splitlines()
    if len(lines) <= DIGEST_STAT_LINES:
        return stat
    kept = lines[:DIGEST_STAT_LINES - 1]
    return "\n".join(kept + [f" … {len(lines) - DIGEST_STAT_LINES} more files",
                             lines[-1]])


def build_phase_digest(plan_text: str, phase_id: str, intent: str,
                       criteria: list[dict], touched: list[tuple[str, str]],
                       ) -> str:
    """The digest for phase `phase_id`, rendered as Markdown for the
    dispatch. `intent` is the slice's intent paragraph (`slice_intent`),
    `criteria` verification.json's items, `touched` one (label, `git diff
    --stat` text) pair per merged phase, the label naming the phase and the
    repo it landed in. Empty parts are left out; a phase the plan does not
    carry digests to the slice parts only (the driver has already parsed the
    plan, so that is a race with an edit, not a structure error)."""
    title, sections = plan_sections(plan_text)
    phases, _ = parse_plan(plan_text)
    out: list[str] = ["---", "", f"# Orientation digest — phase P{phase_id}", ""]
    if title:
        out += [f"**Slice.** {title}", ""]
    if intent:
        out += [intent, ""]
    out += _digest_sections(sections)

    idx = next((i for i, p in enumerate(phases) if p.id == phase_id), None)
    if idx is not None:
        phase = phases[idx]
        out += ["## Your phase", "", f"### P{phase.id} — {phase.title}", ""]
        out += _strip_blank(phase.body) + [""]
        earlier, later = phases[:idx], phases[idx + 1:]
        if earlier:
            out += ["## Settled by earlier phases (their done-record "
                    "summaries)", ""]
            out += _done_records(earlier, summary=True)
        if later:
            out += ["## Later phases (edit them in the plan if your work "
                    "changes them)", ""]
            out += [f"- P{p.id} — {p.title} (Target: {p.target})"
                    for p in later] + [""]
    if criteria:
        out += ["## Acceptance criteria (verification.json — the test phase "
                "checks them off, not you)", ""]
        for item in criteria:
            area = item.get("area")
            tag = f" ({area})" if area else ""
            out.append(f"- {item.get('id', '?')}{tag} — "
                       f"{item.get('description', '')}")
        out.append("")
    if touched:
        out += ["## Files earlier phases touched", ""]
        for repo, diffstat in touched:
            out += [f"{repo}:", "", "```", _trim_stat(diffstat), "```", ""]
    return "\n".join(out).rstrip() + "\n"


def _digest_sections(sections: dict[str, list[str]]) -> list[str]:
    """The plan's prose sections a digest carries verbatim (DIGEST_SECTIONS)."""
    out: list[str] = []
    for name, lines in sections.items():
        if name.lower().startswith(DIGEST_SECTIONS):
            out += _strip_blank(lines) + [""]
    return out


def _done_records(phases: list[Phase], summary: bool = False) -> list[str]:
    """Each phase's heading and its done-record — never its phase text,
    the near-miss distractor; a phase not done yet says so. With `summary`,
    a record that carries one gives its summary instead of the whole thing
    (`done_record_summary`) — what the writer's per-phase digest takes; the
    doc phase's whole-plan digest takes the records entire."""
    out: list[str] = []
    for p in phases:
        out += [f"### P{p.id} — {p.title}", ""]
        if not p.done:
            body = [f"Target: {p.target}", "(not done yet)"]
        elif summary:
            body = done_record_summary(p) or done_record(p)
        else:
            body = done_record(p)
        out += body + [""]
    return out


def build_slice_digest(plan_text: str) -> str:
    """The doc phase's digest of the whole plan: its title, the rulings
    sections, and every phase's done-record. That is all the doc steering
    the plan holds — the diff is the work list — so the writer reads this
    instead of the plan whole (8–18 k tokens read once and carried on every
    later turn, never referenced after the diff walk in the sessions
    read). The plan stays the file it opens for what a record points at."""
    title, sections = plan_sections(plan_text)
    phases, _ = parse_plan(plan_text)
    out: list[str] = ["---", "", "# Orientation digest — the whole slice", ""]
    if title:
        out += [f"**Slice.** {title}", ""]
    out += _digest_sections(sections)
    if phases:
        out += ["## What each phase settled (their done-records)", ""]
        out += _done_records(phases)
    return "\n".join(out).rstrip() + "\n"
