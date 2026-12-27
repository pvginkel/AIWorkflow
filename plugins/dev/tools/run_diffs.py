#!/usr/bin/env python3
"""What an agent is given of the commits it reads: the pairs that a phase's `Review:` file
lists, now and as the phase began, and a test-fixer's ranges with the Secret data stubbed and
the never-print paths held out. redact_secrets.py does the stubbing.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import shlex
from pathlib import Path

from named_commits import review_set_ambiguous, review_set_pairs
from plan_phases import Phase
from plugin_install import TOOLS_DIR
from redact_secrets import is_examined
from run_prompts import NEVER_PRINT_NOTE, REVIEW_SECRETS_NOTE


class RunDiffs:
    """What `RunLoop` hands on of a phase's commits."""

    def _review_set_now(self, phase: Phase) -> tuple[
            list[tuple[str, str]], list[tuple[str, tuple[str, ...]]]] | None:
        """The pairs `phase`'s `Review:` file lists now and its lines naming
        more than one commit — None when the phase declares none or the
        file cannot be read (missing, mostly: the phase writes it)."""
        if phase.review is None:
            return None
        try:
            text = (self.slice_dir / phase.review).read_text()
        except (OSError, ValueError):
            return None
        return review_set_pairs(text), review_set_ambiguous(text)

    @staticmethod
    def _review_set_start(ps: dict) -> set[tuple[str, str]]:
        """The pairs the phase's `Review:` file held when the phase began.
        Read leniently: no snapshot (a phase begun on a plugin that took
        none) or an entry off-shape is an empty baseline — every pair then
        counts as the phase's, which over-reports rather than hides work."""
        start = ps.get("review_set_start")
        if not isinstance(start, list):
            return set()
        return {(p[0], p[1]) for p in start
                if isinstance(p, list) and len(p) == 2
                and all(isinstance(x, str) for x in p)}

    @staticmethod
    def _review_set_ambiguous_start(
            ps: dict) -> set[tuple[str, tuple[str, ...]]]:
        """The lines naming more than one commit the phase's `Review:` file
        held when the phase began, read as leniently as `_review_set_start`:
        no snapshot or an off-shape entry is skipped, and every such line
        then counts as the phase's."""
        start = ps.get("review_set_ambiguous_start")
        if not isinstance(start, list):
            return set()
        return {(e[0], tuple(e[1])) for e in start
                if isinstance(e, list) and len(e) == 2
                and isinstance(e[0], str) and isinstance(e[1], list)
                and all(isinstance(sha, str) for sha in e[1])}

    def _review_secrets(self, never: list[str], outputs: Path, r: int,
                        root: Path, ranges: list[tuple[str, str]],
                        phase_id: str | None = None,
                        stem: str = "gate_fixer",
                        who: str = "test-fixer") -> str:
        """The Secret and never-print paragraphs of a test-fixer's dispatch
        that reads `ranges` (AIWF-51) — each ending in its blank line — or
        empty: the gate's, over phase `phase_id`'s range, or a sweep red's,
        over every phase's in that repo. `never` is those phases' never-print
        paths.

        A range that changes Secret data is written out redacted to
        `<stem>_r<N>.diff` beside the round's files, and the fixer reads
        that instead of running `git diff` — which would print the values
        before it knew what the diff held. Telling costs a `--name-only`:
        only a range touching a file the redactor examines is diffed and
        redacted, so a range of code alone costs nothing more.
        `--no-renames` names both ends of a rename, so a manifest renamed
        to a suffix the redactor skips is still seen. The
        never-print paths are held out of every diff the driver takes — not
        of the stats, whose names are fine to show — and the fixer is given
        the commands that print none of their content. A range the redactor
        cannot redact stops the run here, before the fixer is spawned."""
        excludes = [f":(exclude){p}" for p in never]
        spec = ["--", ".", *excludes] if excludes else []
        redacted: dict[tuple[str, str], str] = {}
        stubbed = 0
        for base, head in ranges:
            names = self.git("diff", "--name-only", "--no-renames",
                             f"{base}..{head}", *spec, root=root)
            # a name git C-quoted (core.quotePath) ends in its quote
            if any(is_examined(name.strip().strip('"'))
                   for name in names.splitlines()):
                redacted[(base, head)], count = self._redact(
                    self.git_raw("diff", f"{base}..{head}", *spec, root=root),
                    base, head, root, phase_id)
                stubbed += count
        named = " and ".join(f"`{base}..{head}`" for base, head in ranges)
        tool = TOOLS_DIR / "redact_secrets.py"
        notes = ""
        if stubbed:
            sections = []
            for base, head in ranges:
                if (base, head) not in redacted:
                    redacted[(base, head)], _ = self._redact(
                        self.git_raw("diff", f"{base}..{head}", *spec,
                                     root=root),
                        base, head, root, phase_id)
                stat = self.git("diff", "--stat=100", f"{base}..{head}",
                                root=root)
                diff = redacted[(base, head)].rstrip("\n")
                sections.append(
                    f"{root} — git diff {base[:12]}..{head[:12]}"
                    f"\n\n{stat}\n\n{diff}\n")
            path = outputs / f"{stem}_r{r}.diff"
            path.write_text("\n".join(sections))
            self.log((f"[P{phase_id}] {who}" if phase_id else f"[{who}]")
                     + f" handed {path}: {stubbed} Secret data line(s) stubbed")
            notes += REVIEW_SECRETS_NOTE.format(
                path=path, ranges=named, root=root, tool=tool,
                held_out=(", the never-print paths below held out"
                          if never else ""))
        if never:
            notes += NEVER_PRINT_NOTE.format(
                paths=", ".join(f"`{p}`" for p in never), root=root,
                excludes=" ".join(shlex.quote(e) for e in excludes),
                tool=tool, ranges=named)
        return notes
