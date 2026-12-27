#!/usr/bin/env python3
"""A ruling that another slice's planning sends this one, or an entry that another slice's
close-out folds into it (close_out_fold.py), once the preparer has seeded plan.md: its requirements
still open, or the loop running. It is <slice>/incoming_rulings.md, committed by its sender. Before
every writer pass, the first one included, and once more at the end, the loop moves its text to the
end of plan.md's rulings section, deletes it and commits both by name; a fold at the end takes one
more writer pass, unreviewed, as the fix pass is.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import re

import loop_basics
from plan_phases import SECTION_HEADING_RE
from planning_basics import Bailout

# A ruling another slice's planning sends this slice while its loop runs
# (AIWF-169): the sender commits it here by name, never into plan.md, which
# is this loop's writer's, and the loop folds it into plan.md's rulings
# section (`_fold_incoming`). What the fold reads: a Markdown heading, which
# the file may not hold; a code fence, which hides one; the rulings
# section's heading, as the digest's DIGEST_SECTIONS prefix reads it; and
# the slice a ruling's bullet names as its sender.
INCOMING_RULINGS = "incoming_rulings.md"
MD_HEADING_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
RULINGS_HEADING_RE = re.compile(r"^## +requirements\b", re.I)
RULING_FROM_RE = re.compile(r"\bfrom slice (\d{3,})\b", re.I)


def unfenced(lines: list[str]) -> list[bool]:
    """Per line, whether it stands outside a fenced code block; a fence's
    own lines are inside it. A fence closes on a run of its own character
    at least as long as the one that opened it, alone on its line."""
    out: list[bool] = []
    fence: str | None = None
    for line in lines:
        match = FENCE_RE.match(line)
        if fence is None:
            if match:
                fence = match.group(1)
            out.append(match is None)
            continue
        out.append(False)
        if (match and match.group(1)[0] == fence[0]
                and len(match.group(1)) >= len(fence)
                and line.strip() == match.group(1)):
            fence = None
    return out


def incoming_rulings(text: str) -> tuple[str, tuple[int, str] | None, int,
                                         list[str]]:
    """What the fold takes from an incoming_rulings.md: its text, stripped
    of leading and trailing blank lines; its first heading outside a fenced
    block, as (1-based line number, the line), or None; how many rulings it
    holds, its top-level `- ` bullets outside a fence; and the slices those
    bullets say they come from, each once, in the order named."""
    lines = text.splitlines()
    outside = unfenced(lines)
    heading = next(((n + 1, line) for n, line in enumerate(lines)
                    if outside[n] and MD_HEADING_RE.match(line)), None)
    bullets = [line for n, line in enumerate(lines)
               if outside[n] and line.startswith("- ")]
    senders: list[str] = []
    for line in bullets:
        for number in RULING_FROM_RE.findall(line):
            if number not in senders:
                senders.append(number)
    kept = [n for n, line in enumerate(lines) if line.strip()]
    body = "\n".join(lines[kept[0]:kept[-1] + 1]) if kept else ""
    return body, heading, len(bullets), senders


def fold_into_rulings(plan: str, rulings: str) -> str | None:
    """`plan` with `rulings` at the end of its `## Requirements / rulings`
    section as it stands: after the section's last non-blank line, a blank
    line between, and before the heading that ends it — the next heading
    at `###` or above outside a fence (plan_phases.SECTION_HEADING_RE), where
    the digest stops reading the section too. None for a plan without the
    section."""
    lines = plan.splitlines()
    outside = unfenced(lines)
    start = next((n for n, line in enumerate(lines)
                  if outside[n] and RULINGS_HEADING_RE.match(line)), None)
    if start is None:
        return None
    end = next((n for n in range(start + 1, len(lines))
                if outside[n] and SECTION_HEADING_RE.match(lines[n])),
               len(lines))
    last = max(n for n in range(start, end) if lines[n].strip())
    tail = lines[end:]
    return "\n".join(lines[:last + 1] + [""] + rulings.splitlines()
                     + ([""] + tail if tail else [])) + "\n"


def rulings_said(count: int, senders: list[str]) -> str:
    """`2 rulings from slices 038, 041` — a fold's take, for its log line,
    its commit and `status`."""
    said = f"{count} ruling{'' if count == 1 else 's'}"
    if senders:
        said += (f" from slice{'s' if len(senders) > 1 else ''} "
                 + ", ".join(senders))
    return said


class PlanningIncoming:
    """`PlanLoop`'s fold of another slice's rulings."""

    def _fold_incoming(self, before: str) -> dict | None:
        """Fold <slice>/incoming_rulings.md, where its sender committed it,
        into the end of plan.md's rulings section (`fold_into_rulings`),
        delete it, and commit the two by name — `git rm` of the file, the
        plan added, a commit of those paths alone, so nothing another
        session staged in the shared tree rides along — then push. An
        untracked or modified file is a session still writing it: left this
        time, logged. An empty one is deleted and committed, nothing folded.
        A heading in the file, or a plan without the section, bails before
        anything is written. Each fold is a row of plan_state.json's
        `folded_rulings`; `before` names what it came before — the next
        writer pass, or the exit. The row, when rulings were folded."""
        path = self.slice_dir / INCOMING_RULINGS
        if not path.exists():
            return None
        status = self.git("status", "--porcelain", "-z", "--ignored",
                          "--untracked-files=all", "--", str(path))
        if status:
            how = {"??": "is untracked", "!!": "is ignored by git"}.get(
                status[:2], f"has uncommitted changes ({status[:2].strip()})")
            self.log(f"[rulings] {INCOMING_RULINGS} {how} — left alone this "
                     "time: the loop folds only a file its sender committed")
            return None
        try:
            text = path.read_text(encoding="utf-8")
            plan = self.plan_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise Bailout("protocol_failure",
                          details=f"{path} could not be folded: {e}") from None
        rulings, heading, count, senders = incoming_rulings(text)
        if heading is not None:
            raise Bailout(
                "protocol_failure",
                details=f"{path} holds a Markdown heading on line "
                        f"{heading[0]}: `{heading[1].strip()}` — its text "
                        "joins plan.md's rulings section as it stands, and a "
                        "heading breaks the plan's sections. Its rulings are "
                        "bullets, what one quotes of a card under it as a "
                        "blockquote indented two spaces: rewrite it, commit "
                        "it and rerun")
        folded = fold_into_rulings(plan, rulings) if rulings else plan
        if folded is None:
            raise Bailout(
                "protocol_failure",
                details=f"{self.plan_path} has no `## Requirements / rulings` "
                        f"section for {path} to fold into — restore it and "
                        "rerun")
        self._assert_on_base()
        paths = [str(path)]
        if rulings:
            self.plan_path.write_text(folded, encoding="utf-8")
            paths.append(str(self.plan_path))
        path.unlink()
        self.git("rm", "-q", "--", str(path))
        if rulings:
            self.git("add", "--", str(self.plan_path))
        said = rulings_said(count, senders)
        self.git("commit", "-m",
                 f"slice {self.slice_num}: fold {said} into plan.md's rulings"
                 if rulings else
                 f"slice {self.slice_num}: drop an empty {INCOMING_RULINGS}",
                 "--", *paths)
        sha = self.git("rev-parse", "HEAD")
        row = {"ts": loop_basics._now_iso(), "commit": sha, "rulings": count,
               "from": senders, "before": before}
        self.state.setdefault("folded_rulings", []).append(row)
        self._save_state()
        if rulings:
            self.log(f"[rulings] {INCOMING_RULINGS} folded into plan.md's "
                     f"rulings section before {before}: {said} — commit "
                     f"{sha[:12]}")
        else:
            self.log(f"[rulings] {INCOMING_RULINGS} is empty — deleted, "
                     f"nothing folded — commit {sha[:12]}")
        self._push_spec()
        return row if rulings else None
