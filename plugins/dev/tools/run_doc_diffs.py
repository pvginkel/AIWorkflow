#!/usr/bin/env python3
"""The diff files the doc-writer writes from, one per repo: a section per phase that its run is
handed, and the commits that the run's own rounds made after the phases.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

from loop_errors import Bailout
from named_commits import OutsideCommit, OwnCommit
from plan_phases import parse_plan
from run_prompts import HELD_WHOLE_ROW
from tail_prompts import DOC_HELD_OUT


class RunDocDiffs:
    """What `RunLoop` hands the doc-writer."""

    def _doc_never_print(
            self, ranged: list[tuple[str, dict]]) -> dict[Path, list[str]]:
        """{a repo, resolved: the `Never print:` paths of every phase that
        landed there, one whose range a rewrite put off the record too}, in the
        order they merged. A path is relative to its phase's
        Target, so it is held out of that repo's sections alone; held out
        of all of them, because a later phase, a fix phase, a red phase or
        an acceptance round may touch the same file without the line."""
        try:
            phases = {p.id: p for p in parse_plan(self.plan_path.read_text())[0]}
        except OSError:
            return {}
        held: dict[Path, list[str]] = {}
        roots = {pid: Path(landed["root"]) for pid, landed in ranged}
        for pid, ps in self.state["phases"].items():
            paths = phases[pid].never_print if pid in phases else None
            if not paths or ps.get("status") != "merged":
                continue
            if pid not in roots:    # its range is off the record: its Target's
                try:
                    roots[pid] = Path(self._resolve_target(
                        ps.get("target") or phases[pid].target).git_root)
                except (ValueError, Bailout):
                    continue
            mine = held.setdefault(roots[pid].resolve(), [])
            mine.extend(p for p in paths if p not in mine)
        return held

    def _write_doc_diffs(self, ds: dict) -> list[str]:
        """What this run of the doc phase, `ds`, writes from, one file per
        repo under `<slice>/doc_phase/`, a later run's under `r<N>/` there: a
        section per merged phase it is handed (`phases`) — `git diff --stat`
        at the top of each, then that phase's own diff. The slice's first run
        is handed all of it; a later one, what merged since.

        The ranges are the phases' own landed ranges, never the base branch
        since the slice began: in parallel lanes that range carries whatever
        the other lanes merged meanwhile. The spec repo's `slices/` tree is
        held out, so the driver's own run record and every other slice's
        folder stay out of the diff — and no range reaches the doc branch, so
        a redispatched writer's own commits never read as shipped work. A
        section per phase rather than one range per repo: once another lane's
        merges sit between this slice's commits, its phases' ranges are not
        contiguous.

        A phase's commits outside its Target are in too — those its writer
        reported and the pairs its
        `Review:` file gained since it began, the reviewer's set
        (`_outside_commits`), each a section after its repo's landings:
        Ansible slice 057's two runbook corrections were on the doc branch
        and in no section (AIWF-67). A repo no phase targets gets a file and
        a row saying nothing pushes a doc edit there, so a doc it needs goes
        in the close-out report.

        So are the slice's own commits after its phases — each commit the
        test-agent rounds and the full test run's test-fixer
        reported making, in its verdict's `commits`, and each the wrap-up
        landed (`_doc_dispatch_commits`), of the rounds no earlier run was
        handed (`rounds`) — in one section closing each repo's file, a block
        per commit headed by the commit and its maker (AIWF-260):
        PilotApp slice 066's tail reworded a schema on main, and the
        doc-writer found it by `git log`. A commit is credited by the sha
        its maker reported and nothing else, never by a range over the base
        (AIWF-285): in slice 072 other Pilot sessions committed to the
        shared spec tree inside the ranges of the run's own rounds,
        and some 3,200 lines of theirs were headed as the slice's, and in
        slice 069 the test round's rebase rewrote main under its own range,
        so its renumbering and its fixes were in no section.

        Returns the dispatch rows — the file and each phase's and commit's
        stat summary line, one row per repo; a repo whose phases all came
        out empty gets a row and no file, and a merged phase with no range
        on record gets a row of its own, as does a ledger line the driver
        cannot diff, a reported commit it cannot, and a round with no
        commits on record. The writer reads hunks by path from the file: in
        the sessions read, a per-file `git diff` past the tool's output
        limit was persisted and read back in two turns, and one 26 k-char
        diff was sliced three times.

        Every section is redacted (`_redact`, AIWF-51): slice 050's file
        carried five removed Secrets' CA keys and passwords to the writer.
        A section the redactor cannot redact stops the run before that
        repo's file is written. Every `Never print:` path a landed phase
        names is held out of each section of its repo's file, the commits'
        outside a Target and the reported ones' too (`_doc_never_print`), and
        out of a commit outside its Target the phase's own: until 0.10.147
        the doc-writer alone got those files in full. The folder ignores
        itself (`.gitignore`), so no `git add -A` in the spec repo commits
        a diff."""
        folder = self.slice_dir / "doc_phase"
        out_dir = folder / f"r{ds['run']}" if ds["run"] > 1 else folder
        out_dir.mkdir(parents=True, exist_ok=True)
        (folder / ".gitignore").write_text("*\n")
        only = set(ds["phases"])
        ranged, unranged = self._landed()
        # Per repo, each section's (header label, row label, base, head, what
        # is held out of it beside what is out of the whole file): the
        # landings in merge order, then the commits outside a Target.
        by_repo: dict[str, list[tuple[str, str, str, str, tuple]]] = {}
        for pid, landed in ranged:
            if pid in only:
                by_repo.setdefault(landed["root"], []).append(
                    (f"P{pid}", f"P{pid}", landed["base"], landed["head"],
                     ()))
        outside, unhandled = self._outside_commits(ranged, only)
        # Such a commit, or a reported one, joins the file of the repo a phase
        # landed in, matched resolved; a repo none landed in gets a file
        # after theirs.
        named: dict[Path, str] = {}
        for repo in by_repo:
            named.setdefault(Path(repo).resolve(), repo)
        for made in outside:
            by_repo.setdefault(named.setdefault(made.key, made.repo),
                               []).append(
                (made.label, made.tag, made.parent, made.sha, made.held))
        # Then the reported commits, whose blocks make the one section that
        # closes the file. One that comes out empty touched `slices/` alone:
        # no block, and no row says so.
        reported, unreported = self._doc_dispatch_commits(ranged, outside, ds)
        own = self._under_repos(reported, named)
        for repo in own:
            by_repo.setdefault(repo, [])
        targets = {Path(key).resolve() for key in self.state.get("bases", {})}
        held = self._doc_never_print(ranged)
        rows: list[str] = []
        held_rows: list[str] = []
        used: set[str] = set()
        for repo, items in by_repo.items():
            held_here = list(held.get(Path(repo).resolve(), []))
            for *_, held_too in items:
                held_here += [p for p in held_too if p not in held_here]
            sections, summaries, held_whole, stubbed = self._doc_sections(
                repo, items, held_here)
            held_rows += held_whole
            closing, blocks, count = self._own_commits_section(
                repo, own.get(repo, []), held_here)
            if closing:
                stubbed += count
                sections.append(closing)
                summaries += blocks.values()
            if not sections:
                ids = ", ".join(tag for _, tag, *_ in items)
                if ids:
                    rows.append(f"- {repo}: no changes ({ids})")
                continue
            path = self._diff_path(out_dir, repo, used)
            path.write_text("\n".join(sections))
            if stubbed:
                self.log(f"doc phase: {stubbed} Secret data line(s) stubbed "
                         f"in {path}")
            row = f"- {repo}: {path} ({'; '.join(summaries)})"
            if held_here:
                row += DOC_HELD_OUT.format(paths=", ".join(
                    f"`{p}`" for p in held_here))
            if Path(repo).resolve() not in targets:
                row += (" — no phase's Target: nothing pushes a doc edit "
                        "there, so a doc this needs goes in the close-out "
                        "report")
            rows.append(row)
        for pid in (p for p in unranged if p in only):
            rows.append(self._unranged_row(pid))
            self.log(f"doc phase: {rows[-1].removeprefix('- ')}")
        return rows + held_rows + unhandled + unreported

    def _doc_sections(
            self, repo: str, items: list[tuple[str, str, str, str, tuple]],
            held: list[str],
    ) -> tuple[list[str], list[str], list[str], int]:
        """The sections of `repo`'s doc diff file over `items`, `held`'s paths
        out of each: the sections, each one's summary for the repo's row, a
        row for each that has nothing but what is held out, and how many
        Secret data lines were stubbed."""
        sections: list[str] = []
        summaries: list[str] = []
        held_rows: list[str] = []
        stubbed = 0
        for label, tag, base, head, _ in items:
            stat, diff, count = self._section_diff(repo, base, head, held)
            if not stat:
                if held and self._section_stat(repo, base, head):
                    held_rows.append(HELD_WHOLE_ROW.format(
                        what=label, repo=repo, base=base[:12],
                        head=head[:12]))
                continue
            stubbed += count
            sections.append(
                f"{repo} — {label}: git diff {base[:12]}..{head[:12]}"
                f"\n\n{stat}\n\n{diff}\n")
            summaries.append(f"{tag}: {stat.splitlines()[-1].strip()}")
        return sections, summaries, held_rows, stubbed

    def _doc_dispatch_commits(
            self, ranged: list[tuple[str, dict]],
            outside: list[OutsideCommit], ds: dict,
    ) -> tuple[list[OwnCommit], list[str]]:
        """The slice's own commits after its phases (`_own_commits`) for the
        closing section of the doc diff files of `ds`, one a phase made
        `outside` its Target left to its own section: those of the rounds on record that the run
        of the doc phase before it was not handed, their count kept in its
        `rounds`. Apart, the dispatch rows of what the driver cannot
        credit, each logged: an entry it cannot diff (`_lost_commit`), and a
        round with no `commits` on record — it handed back no verdict, or an
        earlier plugin version recorded it — or whose verdict carried no
        list."""
        listed = {(made.key, made.sha) for made in outside}
        commits: list[OwnCommit] = []
        rows: list[str] = []
        lost = "any commit it made is not in the files above"
        rounds = self._own_commits(ranged)
        since = ds["earlier"][-1]["rounds"] if ds["earlier"] else 0
        ds["rounds"] = len(rounds)
        for tag, rec, made in rounds[since:]:
            if "commits" not in rec:
                rows.append(f"- {tag}: no commits on record (the round handed "
                            "back no verdict, or an earlier plugin version "
                            f"recorded it) — {lost}")
                self.log(f"doc phase: {tag} has no commits on record — any "
                         "commit it made is not in the diff files")
            elif not isinstance(rec["commits"], list):
                rows.append(f"- {tag}: its verdict reported no `commits` list "
                            f"— {lost}")
                self.log(f"doc phase: {tag}'s verdict reported no `commits` "
                         "list — any commit it made is not in the diff files")
            for commit in made:
                if commit.lost:
                    rows.append(self._lost_commit(commit, "doc phase"))
                elif (Path(commit.repo).resolve(), commit.sha) not in listed:
                    commits.append(commit)
        return commits, rows
