#!/usr/bin/env python3
"""The diff files the slice review reads: a section per phase, what a phase that merged origin
did itself, and the commits the run's own rounds made that no review has read yet.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import re
import shlex
from collections.abc import Sequence
from pathlib import Path

import red_run
from close_out_text import _join
from named_commits import OutsideCommit, OwnCommit
from plan_phases import parse_plan
from run_prompts import (
    HELD_WHOLE_ROW,
    REVIEW_EMPTY_ROW,
    REVIEW_HELD_OUT,
    REVIEW_OWN_COMMITS,
    REVIEW_RED_EMPTY_ROW,
)

# A section of the review's to write: (its label, its phase, what its head is
# diffed against, its head, the paths held out of it).
ReviewItem = tuple[str, str, str, str, Sequence[str]]


class RunReviewDiffs:
    """What `RunLoop`'s slice review is handed of the commits."""

    def _write_review_diffs(self, n: int,
                            subject: list[str]) -> tuple[list[str], str, str,
                                                         list[str]]:
        """The diff slice review `n` reads, one file per repo under
        `<slice>/review/diff_r<n>/`, a section per phase of `subject`:
        `git diff --stat`, then the phase's own diff over the range it
        landed — never the base branch since the slice began, which in
        parallel lanes carries the other lanes' merges, and of a phase that
        merged origin what it did itself (`_own_side`) — and the commits it
        made outside its Target (`_outside_commits`).
        Every section is redacted (`_redact`, AIWF-51), a phase's `Never
        print:` paths held out of its sections, and out of one over a commit
        outside its Target those of the phases that landed in that repo too,
        and the spec repo's
        `slices/` tree held out (`_bookkeeping_pathspec`); a section the
        redactor cannot redact stops the run before the reviewer is
        spawned. The folder ignores itself, so no `git add -A` commits it.

        A repo's file closes, as the doc phase's does, with the commits the
        run's own rounds made on its base branch and no earlier review was
        handed (`_review_own_commits`, `_own_commits_section`), and a repo
        with those alone gets a file for them. What the review is handed of
        them goes on its record once the files are written (`_note_handed`).

        Returns the prompt's rows — a file per repo with each section's
        stat line; a phase that changed nothing the driver could diff, a
        merged phase with no range on record, a ledger line or a reported
        commit it cannot diff, or whose every change is held out — the
        never-print clause, the line on the
        closing sections, empty where the review is handed no such commit,
        and the repos of the commits outside a Target that the sweep did not
        run in."""
        out_dir = self.review_dir / f"diff_r{n}"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / ".gitignore").write_text("*\n")
        try:
            phases = {p.id: p for p in parse_plan(self.plan_path.read_text())[0]}
        except OSError:
            phases = {}
        merged, unranged = self._landed()
        ranged = [(pid, landed) for pid, landed in merged if pid in subject]
        never: dict[str, list[str]] = {
            pid: list(phases[pid].never_print or [])
            for pid in subject if pid in phases}
        by_repo, named, notes = self._review_landings(n, ranged, never)
        outside, outside_rows = self._outside_commits(
            ranged, only=set(subject), who="slice review")
        held_there = self._doc_never_print(merged)
        held_paths = [p for pid in subject for p in never.get(pid, [])]
        for made in outside:
            held = [*made.held, *held_there.get(made.key, [])]
            by_repo.setdefault(named.setdefault(made.key, made.repo),
                               []).append(
                (made.label, made.phase, made.parent, made.sha, held))
            held_paths += held
        clones = self._unswept(outside)
        # after the phases': a commit both name stays in the phase's section
        reported, handed, own_rows = self._review_own_commits(
            n, merged, outside)
        own = self._under_repos(reported, named)
        for repo in own:
            by_repo.setdefault(repo, [])
        rows: list[str] = []
        held_rows: list[str] = []
        shown: set[str] = set()
        used: set[str] = set()
        closed = False
        for repo, items in by_repo.items():
            sections, summaries, held_whole, seen = self._review_sections(
                n, repo, items, notes)
            held_rows += held_whole
            shown |= seen
            held = held_there.get(Path(repo).resolve(), [])
            closing, blocks, stubbed = self._own_commits_section(
                repo, own.get(repo, []), held)
            if closing:
                if stubbed:
                    self.log(f"slice review {n}: the slice's own commits in "
                             f"{repo} — {stubbed} Secret data line(s) stubbed")
                closed = True
                sections.append(closing)
                summaries += blocks.values()
                handed += list(blocks)
                held_paths += held
            if not sections:
                continue
            path = self._diff_path(out_dir, repo, used)
            path.write_text("\n".join(sections))
            rows.append(f"- {repo}: {path} ({'; '.join(summaries)})")
        rows += held_rows + outside_rows + own_rows
        rows += self._bare_phase_rows(subject, unranged, shown)
        held_paths = list(dict.fromkeys(held_paths))
        held_out = (REVIEW_HELD_OUT.format(
            paths=", ".join(f"`{p}`" for p in held_paths),
            excludes=" ".join(shlex.quote(f":(exclude){p}")
                              for p in held_paths))
            if held_paths else "")
        self._note_handed(n, handed)
        self.log(f"slice review {n}: diff written to {out_dir} "
                 f"({len(used)} repo file(s))")
        return (rows, held_out,
                REVIEW_OWN_COMMITS if closed or own_rows else "", clones)

    def _review_landings(
            self, n: int, ranged: list[tuple[str, dict]],
            never: dict[str, list[str]],
    ) -> tuple[dict[str, list[ReviewItem]], dict[Path, str], dict[str, str]]:
        """What the `ranged` phases landed, as slice review `n`'s files take
        it: the sections to write by repo, the repo of each root, resolved,
        and the note that opens a section, by its label (`_own_side`). `never`
        is each phase's `Never print:` paths."""
        by_repo: dict[str, list[ReviewItem]] = {}
        named: dict[Path, str] = {}
        notes: dict[str, str] = {}
        for pid, landed in ranged:
            label, base, note = self._own_side(f"slice review {n}", pid,
                                               landed)
            if note:
                notes[label] = note
            by_repo.setdefault(landed["root"], []).append(
                (label, pid, base, landed["head"], never.get(pid, [])))
            named.setdefault(Path(landed["root"]).resolve(), landed["root"])
        return by_repo, named, notes

    def _unswept(self, outside: list[OutsideCommit]) -> list[str]:
        """The repos of the commits `outside` a Target that the full test run
        did not run in."""
        targets = self._sweep_targets()
        swept = {Path(root).resolve() for root in targets} | {
            Path(repo).resolve() for root in targets
            for repo in self._held_elsewhere(root).values() if repo}
        return list(dict.fromkeys(made.repo for made in outside
                                  if made.key not in swept))

    def _review_sections(
            self, n: int, repo: str, items: list[ReviewItem],
            notes: dict[str, str],
    ) -> tuple[list[str], list[str], list[str], set[str]]:
        """The sections of `repo`'s file of slice review `n` over `items`: the
        sections, each one's summary for the repo's row, a row for each that
        has nothing but what is held out, and the phases that either is
        about."""
        sections: list[str] = []
        summaries: list[str] = []
        held_rows: list[str] = []
        shown: set[str] = set()
        for label, pid, base, head, held in items:
            stat, diff, stubbed = self._section_diff(repo, base, head,
                                                     held, pid)
            note = notes.get(label, "")
            if note:
                stat = stat or "The phase made no edit of its own."
            if not stat:
                if held and self._section_stat(repo, base, head):
                    shown.add(pid)
                    held_rows.append(HELD_WHOLE_ROW.format(
                        what=label, repo=repo, base=base[:12],
                        head=head[:12]))
                continue
            shown.add(pid)
            if stubbed:
                self.log(f"slice review {n}: {label} in {repo} — "
                         f"{stubbed} Secret data line(s) stubbed")
            sections.append(
                f"{repo} — {label}: git diff {base[:12]}..{head[:12]}"
                f"\n\n{note}{stat}\n\n{diff}\n")
            summaries.append(f"{label}: {stat.splitlines()[-1].strip()}")
        return sections, summaries, held_rows, shown

    def _bare_phase_rows(self, subject: list[str], unranged: list[str],
                         shown: set[str]) -> list[str]:
        """A row for each phase of `subject` that no section or row has
        `shown`: one with no range on record, a fix phase that refuted its
        findings, a red phase, or one that changed nothing."""
        rows: list[str] = []
        for pid in subject:
            if pid in unranged:
                rows.append(self._unranged_row(pid))
            elif pid not in shown:
                fix = self._fix_phase(pid) or {}
                if fix.get("refuted"):
                    rows.append(
                        f"- P{pid}: changed nothing — the fix phase refuted "
                        f"{_join(list(fix['refuted']))} (the refutation is "
                        f"appended to review {fix.get('review')})")
                elif red_run.phase(self.state, pid):
                    rows.append(REVIEW_RED_EMPTY_ROW.format(phase_id=pid))
                else:
                    rows.append(REVIEW_EMPTY_ROW.format(
                        phase_id=pid,
                        target=self.state["phases"][pid].get("target")))
        return rows

    def _own_side(self, who: str, pid: str,
                  landed: dict) -> tuple[str, str, str]:
        """How a diff file's section over phase `pid`'s `landed` range is
        labelled, what the phase's head is diffed against there, and what
        the section says before its stat: the range's base and nothing, but
        for a phase whose branch merged origin's commits (`origin`, AIWF-358).

        That range is all of origin's commits and the phase's work among
        them: 172 files in PilotApp slice 052's P19, 22 of them the phase's.
        Its head is diffed against git's own merge of the range's base and
        origin's commit instead, a tree `git merge-tree` writes: what is left
        is the conflict resolutions and the phase's own edits, whatever
        commits hold them. A conflict stands in that tree with its markers,
        so the diff shows a side the resolution dropped, which a diff against
        either side alone does not. The conflicts git named are listed, since
        one resolved as git left it (a file one side deleted) shows no diff.
        Where git writes no such tree the section is over the whole range,
        and the narration, as `who`, says so."""
        origin, base = landed.get("origin"), landed["base"]
        if not origin:
            return f"P{pid}", base, ""
        root = Path(landed["root"])
        rc, out = self._git_attempt("merge-tree", "--write-tree", base, origin,
                                    root=root)
        tree = out.partition("\n")[0].strip()
        if rc not in (0, 1) or not re.fullmatch(r"[0-9a-f]{40,64}", tree):
            self.log(f"warning: {who}: P{pid} merged origin's {origin[:12]}, "
                     "and git could not redo that merge, so its section holds "
                     "origin's commits too — " + " ".join(out.split())[:300])
            return f"P{pid}", base, ""
        count = self.git("rev-list", "--count", f"{base}..{origin}", root=root)
        conflicts = [line for line in out.splitlines()
                     if line.startswith("CONFLICT")]
        note = (f"P{pid} merged origin's {origin[:12]} into its branch. This "
                "section leaves origin's commits out: it is the phase's head "
                f"against git's own merge of {base[:12]} and {origin[:12]}, "
                "which is what the phase did itself, its conflict resolutions "
                "and its own edits. Origin's commits are context, not review "
                "scope.")
        if conflicts:
            note += (" A conflict is on the removed lines as git marks it, "
                     "the slice's side first, then origin's; a line of either "
                     "that is not removed is one the phase kept. The "
                     "conflicts git found:\n\n" + "\n".join(conflicts))
        else:
            note += " Git found no conflict."
        return (f"P{pid}, what it did itself beside the {count} commit(s) of "
                "origin's it merged", tree, note + "\n\n")

    def _review_own_commits(
            self, n: int, merged: list[tuple[str, dict]],
            outside: list[OutsideCommit],
    ) -> tuple[list[OwnCommit], list[OwnCommit], list[str]]:
        """The run's own commits (`_own_commits`) slice review `n` is handed:
        those on record as it is dispatched that no other review was
        (`_handed_commits`), so a review dispatched again under its number
        gets the same ones again. (Those for its files' closing sections;
        those it is handed otherwise, by the section of one `outside` a Target
        or a row; the rows, one per commit the driver cannot diff, logged.)

        A round that reported no list of commits is no row here, as it is
        for the doc phase: it names no commit the review could be handed
        once. The wrap-up's commits are none of them: what it fixes has no
        reviewer (wrap-up.md)."""
        before = self._handed_commits(but=n)
        listed = {(made.key, made.sha) for made in outside}
        commits: list[OwnCommit] = []
        otherwise: list[OwnCommit] = []
        rows: list[str] = []
        for _, rec, made in self._own_commits(merged):
            if rec.get("role") == "wrap-up":
                continue
            for commit in made:
                if (commit.repo, commit.sha) in before:
                    continue
                if commit.lost:
                    rows.append(self._lost_commit(commit, f"slice review {n}"))
                    otherwise.append(commit)
                elif (Path(commit.repo).resolve(), commit.sha) in listed:
                    otherwise.append(commit)
                else:
                    commits.append(commit)
        return commits, otherwise, rows

    def _handed_commits(self, but: int | None = None) -> set[tuple[str, str]]:
        """The run's own commits the slice reviews were handed, each (repo,
        sha) as `_own_commits` names it — left out those review `but` was."""
        rv = self.state.get("review")
        handed = rv.get("own_commits") if isinstance(rv, dict) else None
        return {(rec.get("repo"), rec.get("sha")) for rec in handed or []
                if isinstance(rec, dict) and rec.get("review") != but}

    def _note_handed(self, n: int, commits: Sequence[OwnCommit]) -> None:
        """What slice review `n` is handed of the run's own commits, on its
        record (`own_commits`: {repo, sha, review}) before its session, in
        place of what an earlier dispatch under its number was. An entry that
        names no commit is on none, and a run with no such commit has no
        key."""
        rv = self._review_state()
        noted = [rec for rec in rv.get("own_commits") or []
                 if isinstance(rec, dict) and rec.get("review") != n]
        noted += [{"repo": commit.repo, "sha": commit.sha, "review": n}
                  for commit in commits if commit.sha]
        if noted or "own_commits" in rv:
            rv["own_commits"] = noted
            self._save_state()

    def _log_unread_commits(self) -> None:
        """One log line, once Acceptance is over, naming the run's own
        commits no slice review was handed. Nothing more is done for them: a
        review runs for a merged phase no review has read, so what an
        acceptance round commits after the last one goes unread. A
        commit that touched the spec repo's `slices/` tree alone is not
        named: no review reads that tree. Nor is one of the wrap-up's, which
        no review is meant to read (wrap-up.md)."""
        handed = self._handed_commits()
        unread = [f"{commit.tag}: {commit.name}"
                  for _, rec, made in self._own_commits(self._landed()[0])
                  if rec.get("role") != "wrap-up"
                  for commit in made
                  if commit.sha and (commit.repo, commit.sha) not in handed
                  and (commit.lost or self._section_stat(
                      commit.repo, commit.parent, commit.sha))]
        if unread:
            self.log("no slice review read these commits the run made after "
                     "the phases it reviewed: " + "; ".join(unread))
