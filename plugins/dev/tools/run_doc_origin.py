#!/usr/bin/env python3
"""What the doc-writer is told of origin: in each repo it writes docs in, how many commits origin
holds that its checkout lacks, why the driver left them out, and which docs they changed.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

from loop_errors import Bailout
from tail_prompts import (
    DOC_ORIGIN_DOCS,
    DOC_ORIGIN_LINE,
    DOC_ORIGIN_NO_DOCS,
    DOC_ORIGIN_NOTHING_OWN,
    DOC_ORIGIN_OFF,
    DOC_ORIGIN_PLAN,
    DOC_ORIGIN_SINCE,
    DOC_ORIGIN_SINCE_LEFT,
    DOC_ORIGIN_UNTRIED,
)

# What counts as a doc among the files origin changed, by its suffix: a `docs`
# folder holds scripts and data as well. The project's doc plan counts whatever
# it is called.
DOC_SUFFIXES = (".md", ".mdx", ".markdown", ".rst", ".adoc")
# How many of them a dispatch names, as a code-writer's does (`_origin_ahead_line`).
DOCS_NAMED = 20


class RunDocOrigin:
    """What `RunLoop` tells the doc-writer of origin's commits."""

    def _doc_origin_lines(self, branch: str) -> str:
        """DOC_PHASE_PROMPT's `{origin_lines}`: a line for each code repo of
        the slice whose origin holds commits that what the writer writes on
        lacks, empty where none does. In the primary repo that is the doc
        branch, `branch`; in any other, where a doc edit is committed on the
        base, the base.

        Each repo is fetched first, as before a code-writer and an acceptance
        session, and nothing is moved. A fetch that fails is a log line, and
        the refs the last one left are counted."""
        primary, lines = Path(self.repo_root).resolve(), []
        for root, base in self._touched_roots():
            try:
                self._fetch_origin(root)
            except Bailout as e:
                self.log(f"[doc-phase] origin not fetched in {root.name}, "
                         "the refs it has stand — "
                         + " ".join(e.details.split())[:300])
            lines.append(self._doc_origin_line(
                root, base,
                branch if Path(root).resolve() == primary else base))
        return "".join(lines)

    def _doc_origin_line(self, root: Path, base: str, line: str) -> str:
        """DOC_ORIGIN_LINE for the repo at `root`, whose branch `line` the
        docs are written on; empty where `origin/<base>` holds no commit that
        it lacks."""
        tip = self.git("rev-parse", "--verify", "--quiet",
                       f"refs/remotes/origin/{base}", root=root, check=False)
        behind = self._commits_lacked(root, tip, line) if tip else 0
        if not behind:
            return ""
        return DOC_ORIGIN_LINE.format(
            root=root, base=base, behind=behind, line=line, origin=tip[:12],
            why=self._why_origin_left(root, base, line, tip),
            docs=self._docs_on_origin(root, line, tip))

    def _commits_lacked(self, root: Path, tip: str, *held: str) -> int:
        """How many commits `tip` has that none of `held` has."""
        return int(self.git("rev-list", "--count", tip,
                            *(f"^{ref}" for ref in held), root=root) or 0)

    def _why_origin_left(self, root: Path, base: str, line: str,
                         tip: str) -> str:
        """Why `line` lacks commits of origin's, which stands at `tip`, as far
        as the driver knows: that it takes none into that repo, in
        `_onto_origin`'s words; else what came of the last time it set out to
        (`_last_try`); else, with none on record, when it would have."""
        held = self._held_roots().get(str(root))
        if held is not None:
            return f"the plan holds its push ({held})"
        if not self.cfg.push:
            return "the project does not push"
        tried = self._last_try(root)
        if tried is not None:
            return self._why_by_last_try(root, line, tip, tried)
        if not self.cfg.takes_origin:
            return DOC_ORIGIN_OFF
        if not self._commits_lacked(root, base, tip):
            return DOC_ORIGIN_NOTHING_OWN.format(base=base)
        return DOC_ORIGIN_UNTRIED

    def _last_try(self, root: Path) -> dict | None:
        """The last time the driver set out to take origin into `root`, at a
        phase's start or before a full test run or a push (`origin_tried`);
        None where it never did. A run that an older plugin began has those of
        the second kind alone (`test_origin`)."""
        tried = (self.state.get("origin_tried") or {}).get(str(root))
        return tried or next(
            (row for row in reversed(self.state.get("test_origin") or [])
             if row["repo"] == str(root)), None)

    def _why_by_last_try(self, root: Path, line: str, tip: str,
                         tried: dict) -> str:
        """`_why_origin_left` by `tried`: the reason it was left for, with how
        many commits have come in since. Where `line` has what that try was of,
        taken by the driver then or by hand later, they all have."""
        why, origin = tried.get("why"), tried["origin"]
        if why is None or self.git_ok("merge-base", "--is-ancestor", origin,
                                      line, root=root):
            return DOC_ORIGIN_SINCE.format(
                took="took" if why is None else "tried to take",
                origin=origin[:12])
        later = self._commits_lacked(root, tip, line, origin)
        return why + (DOC_ORIGIN_SINCE_LEFT.format(later=later) if later
                      else "")

    def _docs_on_origin(self, root: Path, line: str, tip: str) -> str:
        """Which docs the commits that `line` lacks changed, DOCS_NAMED of
        them by path and the number of the rest: the project's doc plan first,
        which the writer executes, then the others in git's order. One that
        was moved has both its paths."""
        here, plan = Path(root).resolve(), Path(self.cfg.doc_plan).resolve()
        plan = str(plan.relative_to(here)) if plan.is_relative_to(here) else ""
        docs = sorted(
            (path for path in self.git(
                "diff", "--name-only", "--no-renames", "-z",
                f"{line}...{tip}", root=root).split("\0") if path
             and (path == plan or path.lower().endswith(DOC_SUFFIXES))),
            key=lambda path: path != plan)      # the plan first, no other moved
        if not docs:
            return DOC_ORIGIN_NO_DOCS
        named = [f"`{path}`" + (DOC_ORIGIN_PLAN if path == plan else "")
                 for path in docs[:DOCS_NAMED]]
        more = len(docs) - len(named)
        return DOC_ORIGIN_DOCS.format(
            count=len(docs),
            named=", ".join(named) + (f" and {more} more" if more else ""))
