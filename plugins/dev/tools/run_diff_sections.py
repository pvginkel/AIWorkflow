#!/usr/bin/env python3
"""What the doc phase's diff files and a slice review's are made of alike: a section over a range,
the commits that phases made outside their Targets, and those of the run's own rounds.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import slice_commits
from named_commits import OutsideCommit, OwnCommit, _commit_entry
from plan_phases import Phase, parse_plan
from tail_prompts import OWN_COMMITS_HEADER


class RunDiffSections:
    """The sections of the diff files that `RunLoop` writes."""

    def _unranged_row(self, pid: str) -> str:
        """The dispatch row of merged phase `pid`, which has no landed range on
        record. What a rewrite made of its commits is on record all the same,
        its own or a later phase's (`history_rewrite.follow`)."""
        return (f"- P{pid}: merged with no range on record (an earlier plugin "
                "version, a resume past a crash at its merge, or its commits "
                "rewritten by hand) — "
                + ("what came into the base and no verdict names is in the "
                   "files above, a section per commit, this phase's changes "
                   "among it where they are there"
                   if any(at.found for at in slice_commits.made(self)) else
                   "its changes are not in the files above"))

    def _section_spec(self, repo: str, held: Sequence[str]) -> list[str]:
        """The pathspec a section over `repo` is diffed with: the workflow's
        bookkeeping (`_bookkeeping_pathspec`) and `held`'s paths out of it,
        and none where there is neither."""
        pathspec = self._bookkeeping_pathspec(Path(repo))
        excludes = [f":(exclude){p}" for p in held]
        return (["--", *(pathspec or ["."]), *excludes]
                if pathspec or excludes else [])

    def _section_stat(self, repo: str, base: str, head: str,
                      held: Sequence[str] = ()) -> str:
        """The `git diff --stat` that opens a section over `base..head`;
        empty where the range changed nothing but what is held out."""
        return self.git("diff", "--stat=100", f"{base}..{head}",
                        *self._section_spec(repo, held), root=Path(repo),
                        check=False)

    def _section_diff(self, repo: str, base: str, head: str,
                      held: Sequence[str],
                      phase_id: str | None = None) -> tuple[str, str, int]:
        """A section over `base..head` of `repo`: its stat
        (`_section_stat`), its diff redacted (`_redact`, whose bail
        `phase_id` rides) and how many Secret data lines were stubbed. No
        stat is no section, and nothing is diffed."""
        stat = self._section_stat(repo, base, head, held)
        if not stat:
            return "", "", 0
        diff, stubbed = self._redact(
            self.git_raw("diff", f"{base}..{head}",
                         *self._section_spec(repo, held), root=Path(repo),
                         check=False),
            base, head, Path(repo), phase_id)
        return stat, diff.rstrip("\n"), stubbed

    @staticmethod
    def _diff_path(out_dir: Path, repo: str, used: set[str]) -> Path:
        """Where `repo`'s diff file goes in `out_dir`: named for the repo,
        and numbered where another of the files, whose names `used` has,
        is."""
        name = Path(repo).name or "repo"
        n = 1
        while name in used:
            n += 1
            name = f"{Path(repo).name or 'repo'}-{n}"
        used.add(name)
        return out_dir / f"{name}.diff"

    @staticmethod
    def _under_repos(commits: Sequence[OwnCommit],
                     named: dict[Path, str]) -> dict[str, list[OwnCommit]]:
        """`commits` by the repo whose file closes with them: the one
        `named` has under the commit's root, resolved, and a repo it does
        not have joins it under that root."""
        out: dict[str, list[OwnCommit]] = {}
        for commit in commits:
            out.setdefault(named.setdefault(
                Path(commit.repo).resolve(), commit.repo), []).append(commit)
        return out

    def _own_commits_section(
            self, repo: str, commits: Sequence[OwnCommit],
            held: Sequence[str]) -> tuple[str, dict[OwnCommit, str], int]:
        """The section that closes `repo`'s diff file: the run's own
        `commits` there, a block each, headed by the commit and its maker
        and diffed over its parent, `held`'s paths out of all of them.
        Beside it, each commit with a block and its summary in the repo's
        row, and how many Secret data lines were stubbed. A commit that
        comes out empty has no block, and with no block there is no
        section."""
        blocks: list[str] = []
        summaries: dict[OwnCommit, str] = {}
        stubbed = 0
        for commit in commits:
            base, head = commit.parent, commit.sha
            stat, diff, count = self._section_diff(repo, base, head, held)
            if not stat:
                continue
            stubbed += count
            blocks.append(
                f"commit {head[:12]}, made by {commit.who}: git diff "
                f"{base[:12]}..{head[:12]}\n\n{stat}\n\n{diff}\n")
            summaries[commit] = (f"{commit.tag} {head[:12]}: "
                                 f"{stat.splitlines()[-1].strip()}")
        section = (f"{repo} — {OWN_COMMITS_HEADER}\n\n" + "\n".join(blocks)
                   if blocks else "")
        return section, summaries, stubbed

    def _outside_commits(self, ranged: list[tuple[str, dict]],
                         only: set[str] | None = None,
                         who: str = "doc phase"
                         ) -> tuple[list[OutsideCommit], list[str]]:
        """The commits merged phases made outside their Targets, for the doc
        and slice review diff files: per phase in state order — of `only`,
        where given — the pairs its `Review:` file gained since the phase
        began, in ledger order, then those its writers' verdicts reported
        (`_keep_outside`, AIWF-342). A commit one of `ranged`'s ranges in that
        repo carries is left to that range's section, and one an earlier line
        named is not repeated. Apart, the dispatch rows of what the driver
        cannot diff — no checkout, no such commit, a root commit, a merge
        commit a writer reported, a report that names none, or more than one
        commit on a gained line, of which it found none itself — each logged
        under `who`. A plan that cannot
        be read holds no ledger."""
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            return [], []
        by_id: dict[str, Phase] = {}
        for phase in phases:
            by_id.setdefault(phase.id, phase)
        commits: list[OutsideCommit] = []
        rows: list[str] = []
        seen: set[tuple[Path, str]] = set()
        every = tuple(dict.fromkeys(
            path for pid, ps in self.state["phases"].items()
            if ps.get("status") == "merged" and pid in by_id
            for path in by_id[pid].never_print or ()))
        for pid, ps in self.state["phases"].items():
            phase = by_id.get(pid)
            if ps.get("status") != "merged" or phase is None \
                    or (only is not None and pid not in only):
                continue
            listed, ambiguous = self._review_set_now(phase) or ([], [])
            gained, unread = self._gained_commits(phase, ps, listed, who)
            reported, lost = self._reported_outside(phase, ps, who)
            rows += unread + lost
            for named, found, (top, parent, sha) in gained + reported:
                key = Path(top).resolve()
                if (key, sha) in seen:
                    continue
                seen.add((key, sha))
                if not self._in_landed(ranged, top, sha):
                    commits.append(OutsideCommit(
                        key, top, pid, named, parent, sha,
                        # whose work is in one that nobody named, nobody can say
                        every if found else tuple(phase.never_print or ()),
                        found))
            rows += self._unclear_ledger_lines(phase, ps, ambiguous, commits,
                                               who)
        return commits, rows

    def _gained_commits(self, phase: Phase, ps: dict,
                       listed: list[tuple[str, str]], who: str
                       ) -> tuple[list[tuple[str, bool, tuple[str, str, str]]],
                                  list[str]]:
        """The pairs `phase`'s `Review:` file, which has `listed` now, gained
        since the phase began, as `_outside_commits` takes a commit: (how the
        phase named it, whether the driver found it itself, the commit as
        `_ledger_commit` resolves it). Apart, the rows of those the driver
        cannot diff."""
        gained: list[tuple[str, bool, tuple[str, str, str]]] = []
        rows: list[str] = []
        start = self._review_set_start(ps)
        for clone, sha in listed:
            if (clone, sha) in start:
                continue
            resolved = self._ledger_commit(clone, sha)
            if isinstance(resolved, str):
                rows.append(f"- P{phase.id}: {clone} {sha} in {phase.review} — "
                            f"{resolved}, so its changes are not in the "
                            "files above")
                self.log(f"{who}: P{phase.id} ledger {phase.review}: "
                         f"{clone} {sha} — {resolved}; its changes are "
                         "not in the diff files")
                continue
            gained.append((f"ledger {phase.review}", False, resolved))
        return gained, rows

    def _reported_outside(self, phase: Phase, ps: dict, who: str
                          ) -> tuple[list[tuple[str, bool,
                                                tuple[str, str, str]]],
                                     list[str]]:
        """The commits outside its Target that `phase`'s verdicts reported,
        and those the driver found in the base itself, in `_gained_commits`'s
        form."""
        reported: list[tuple[str, bool, tuple[str, str, str]]] = []
        rows: list[str] = []
        for entry in ps.get("outside_commits") or ():
            resolved = self._reported_commit(entry)
            if isinstance(resolved, str):
                what = (f"{entry['repo']} {entry['sha']}"
                        if _commit_entry(entry)
                        else json.dumps(entry)[:120])
                rows.append(self._lost_commit(OwnCommit(
                    "", f"P{phase.id}, a commit its writer reported outside "
                        "its Target", "", "", what, lost=resolved), who))
            else:
                reported.append(("", bool(entry.get("unreported")), resolved))
        return reported, rows

    def _unclear_ledger_lines(self, phase: Phase, ps: dict,
                              ambiguous: list[tuple[str, tuple[str, ...]]],
                              commits: Sequence[OutsideCommit],
                              who: str) -> list[str]:
        """The rows of the lines `phase`'s `Review:` file gained that name
        more than one commit, of which none is among `commits`."""
        rows: list[str] = []
        start = self._review_set_ambiguous_start(ps)
        for clone, shas in ambiguous:
            if (clone, shas) in start or any(
                    made.sha.startswith(sha) for made in commits
                    for sha in shas):
                continue
            rows.append(
                f"- P{phase.id}: {phase.review} names more than one commit "
                f"for {clone} on one line ({', '.join(shas)}) — the "
                "driver cannot tell which is the phase's, so none of "
                "them is in the files above")
            self.log(f"{who}: P{phase.id} ledger {phase.review} names more "
                     f"than one commit for {clone} on one line "
                     f"({', '.join(shas)}); none of them is in the diff "
                     "files")
        return rows

    def _ledger_commit(self, clone: str,
                       sha: str) -> tuple[str, str, str] | str:
        """A ledger pair as the doc diff reads it — (the clone's git root,
        the commit's parent, the commit's full sha) — or why it cannot be:
        a path that is no checkout (a missing one included: git cannot run
        there at all), a sha the clone does not have, or a root commit."""
        if not Path(clone).is_dir():
            return "not a git checkout"
        top = self.git("rev-parse", "--show-toplevel", root=Path(clone),
                       check=False)
        if not top:
            return "not a git checkout"
        full = self.git("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}",
                        root=Path(top), check=False)
        if not full:
            return "no such commit there"
        parent = self.git("rev-parse", "--verify", "--quiet", f"{full}^",
                          root=Path(top), check=False)
        if not parent:
            return "a root commit, with no parent to diff against"
        return top, parent, full

    def _lost_commit(self, commit: OwnCommit, who: str) -> str:
        """The dispatch row of a reported commit the driver cannot diff,
        logged under `who`."""
        self.log(f"{who}: {commit.tag}: {commit.name} — {commit.lost}; its "
                 "changes are not in the diff files")
        return (f"- {commit.tag}: {commit.name} — {commit.lost}, so its "
                "changes are not in the files above")

    def _own_commits(
            self, ranged: list[tuple[str, dict]],
    ) -> list[tuple[str, dict, list[OwnCommit]]]:
        """The slice's own commits after its phases, per round in dispatch
        order (`_base_dispatch_log`): (its tag, its record, an OwnCommit per
        entry of the `commits` its verdict reported), none where the record
        has no such list. The doc phase's diff files close with them, and a
        slice review's with those no earlier one was handed.

        A commit is credited by the sha the round reported and nothing else
        (AIWF-285). No range over the base, no HEAD compared: in PilotApp
        slice 072 other Pilot sessions committed to the shared spec tree
        inside the ranges of the run's own rounds, and those ranges
        headed some 3,200 lines of theirs as the rounds' own; in slice 069
        the test round rebased main onto origin, its range
        no longer started on its end's history, and its renumbering commit
        and its two fixes were left out — a range that took them in would
        have taken origin's 34 commits by others with them. Nor is a
        reported commit held to be on the base: slice 069's tail reported
        a commit the rebase rewrote after it, and that commit still shows
        the change that shipped.

        An entry is resolved as a ledger pair is (`_ledger_commit`), and
        one the driver cannot diff says why (`lost`): no checkout, no such
        commit, a root commit, a merge commit — whose diff against its first
        parent would carry the branch it brought in — or an entry that names
        no repo and sha. A commit one of `ranged`'s ranges in that repo
        carries, or one an earlier entry named, is not repeated."""
        seen: set[tuple[Path, str]] = set()
        rounds: list[tuple[str, dict, list[OwnCommit]]] = []
        for who, tag, rec in self._base_dispatch_log():
            made: list[OwnCommit] = []
            rounds.append((tag, rec, made))
            reported = rec.get("commits")
            for entry in reported if isinstance(reported, list) else ():
                resolved = self._reported_commit(entry)
                if isinstance(resolved, str):
                    repo, sha = ((entry["repo"], entry["sha"])
                                 if _commit_entry(entry) else ("", ""))
                    made.append(OwnCommit(
                        who, tag, repo, sha, lost=resolved,
                        name=(f"{repo} {sha}" if sha
                              else json.dumps(entry)[:120])))
                    continue
                top, parent, sha = resolved
                key = Path(top).resolve()
                if (key, sha) in seen:
                    continue
                seen.add((key, sha))
                if self._in_landed(ranged, top, sha):
                    continue
                made.append(OwnCommit(who, tag, top, sha, f"{top} {sha}",
                                      parent))
        return rounds

    def _reported_commit(self, entry: object) -> tuple[str, str, str] | str:
        """An entry of a round's reported `commits` as the diff files read it
        — (the repo's git root, the commit's parent, its full sha), as
        `_ledger_commit` resolves a ledger pair — or why it cannot be: that
        function's reasons, an entry that is no {repo, sha} pair, or a
        merge commit."""
        if not _commit_entry(entry):
            return "unreadable: not a repo's path and a commit's sha"
        resolved = self._ledger_commit(entry["repo"], entry["sha"])
        if isinstance(resolved, str):
            return resolved
        top, _, sha = resolved
        if self.git("rev-parse", "--verify", "--quiet", f"{sha}^2",
                    root=Path(top), check=False):
            return ("a merge commit, whose diff would carry the branch it "
                    "brought in")
        return resolved

    def _base_dispatch_log(self) -> list[tuple[str, str, dict]]:
        """This run's own rounds on the base branches, in dispatch order, as
        (who, tag, its record, whose `commits` the diff files credit): the
        test agent's rounds, the test-fixer's on a red of the full test
        run and the wrap-up that landed (`_base_dispatch`)."""
        out: list[tuple[str, str, dict]] = []
        for rec in self.state.get("base_dispatches") or []:
            if not isinstance(rec, dict):
                continue
            n = rec.get("round")
            if rec.get("role") == "test-agent":
                out.append((f"the test agent (acceptance r{n})",
                            f"acceptance r{n}", rec))
            elif rec.get("role") == "test-fixer":
                out.append((f"the test-fixer on a full test run's red (r{n})",
                            f"test-fixer r{n}", rec))
            elif rec.get("role") == "wrap-up":
                out.append(("the wrap-up", "wrap-up", rec))
        return out
