#!/usr/bin/env python3
"""The commits that a session names outside its phase's branch: those of a verdict's
`commits`, and the clone and commit pairs of a phase's `Review:` file. Stdlib only.
"""

import re
from pathlib import Path
from typing import NamedTuple


def _commit_entry(entry: object) -> bool:
    """Whether an entry of a verdict's `commits` reads as one: a repo's
    path and a commit's sha, in hex — a ref (`HEAD`, a branch) names
    whatever stands there when it is read, not the commit the session
    made."""
    return (isinstance(entry, dict)
            and isinstance(entry.get("repo"), str) and bool(entry["repo"])
            and isinstance(entry.get("sha"), str)
            and re.fullmatch(r"[0-9a-fA-F]{7,64}", entry["sha"]) is not None)


class OwnCommit(NamedTuple):
    """A commit one of the run's own rounds on the base branches reported
    making (`_own_commits`). `who` is its maker as its block in a diff file
    is headed, `tag` as a row names it. `repo` is its repo's git root, `sha`
    its full sha and `parent` the commit it is diffed over; `name` is the
    two of them as a row or a log line gives them. `lost` says why the
    driver cannot diff it, empty where it can: `repo` and `sha` are then as
    reported, or both empty for an entry that names no commit, whose text
    `name` is."""
    who: str
    tag: str
    repo: str
    sha: str
    name: str
    parent: str = ""
    lost: str = ""


class OutsideCommit(NamedTuple):
    """A commit a phase made outside its Target (`_outside_commits`): `key` is
    its repo's git root, resolved, `repo` that root, `phase` the phase's id,
    `parent` what the commit `sha` is diffed over, and `held` the phase's
    `Never print:` paths. `named` is where the phase named it: `ledger
    <file>`, its `Review:` file, or empty for its writer's verdict. `found` is
    one that nobody named, and that the driver found in the base as the phase
    merged (slice_commits.py) or once its commits were rewritten
    (history_rewrite.py): `held` is every phase's paths then."""
    key: Path
    repo: str
    phase: str
    named: str
    parent: str
    sha: str
    held: tuple[str, ...]
    found: bool = False

    @property
    def label(self) -> str:
        """Its section's, in a diff file."""
        return f"P{self.phase}, " + (
            self.named or ("a commit that came into the base by its merge, or "
                           "as its commits were rewritten by hand, and that NO "
                           "VERDICT NAMES, its writer's or one made by hand"
                           if self.found
                           else "a commit outside its Target"))

    @property
    def tag(self) -> str:
        """What a row names it by."""
        how = ("ledger" if self.named else
               "no verdict names" if self.found else "outside its Target")
        return f"P{self.phase} {how} {self.sha[:12]}"


# A review-set file's clone/commit pairs (AIWF-37). Ansible slice 036 did its
# work as unpushed commits in thirteen /work/scratch clones, listed in a
# ledger beside the plan, and the reviewer was handed the Target's empty
# range. The file's shape is its writer's: any line carrying an absolute path
# and a commit sha is a pair, so a table row and a bullet both read, and a
# header, separator or prose line carries at most one of the two. A sha is
# 7–40 lowercase hex with a digit in it — a hex-spelled word is not one. A
# line naming two commits is not guessed at: Ansible slice 055's rows named
# each bump's parent after it, and the last-sha rule handed the reviewer the
# parents (AIWF-62).
REVIEW_SHA_RE = re.compile(r"(?=[a-f]*\d)[0-9a-f]{7,40}")


def _review_set_lines(text: str) -> list[tuple[str, list[str]]]:
    """Each line of a `Review:` file carrying a clone and a commit: its
    first absolute path and its distinct shas, in line order. Two shas are
    one commit when one is a prefix of the other — a short and a full form —
    and the longer is kept."""
    lines: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        tokens = [token.lstrip("`'\"(<[").rstrip("`'\")>],.;:")
                  for token in re.split(r"[\s|]+", line)]
        clone = next((t for t in tokens
                      if t.startswith("/") and len(t) > 1), None)
        shas: list[str] = []
        for token in tokens:
            if not REVIEW_SHA_RE.fullmatch(token):
                continue
            same = next((i for i, sha in enumerate(shas)
                         if sha.startswith(token) or token.startswith(sha)),
                        None)
            if same is None:
                shas.append(token)
            elif len(token) > len(shas[same]):
                shas[same] = token
        if clone and shas:
            lines.append((clone, shas))
    return lines


def review_set_pairs(text: str) -> list[tuple[str, str]]:
    """The (clone, sha) pairs in a `Review:` file, in order, each once: a
    line's first absolute path with the one commit it names. Several rows
    sharing one clone and commit are one pair; a clone whose commit was
    amended, listed with its new sha, is a new one. A line naming two or
    more distinct commits is no pair (`review_set_ambiguous`)."""
    pairs: list[tuple[str, str]] = []
    for clone, shas in _review_set_lines(text):
        if len(shas) == 1 and (clone, shas[0]) not in pairs:
            pairs.append((clone, shas[0]))
    return pairs


def review_set_ambiguous(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """The lines of a `Review:` file naming two or more distinct commits —
    (clone, the line's shas in line order) — in order, each once."""
    lines: list[tuple[str, tuple[str, ...]]] = []
    for clone, shas in _review_set_lines(text):
        if len(shas) > 1 and (clone, tuple(shas)) not in lines:
            lines.append((clone, tuple(shas)))
    return lines
