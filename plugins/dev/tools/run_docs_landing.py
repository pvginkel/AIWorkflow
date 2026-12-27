#!/usr/bin/env python3
"""What the doc-writer leaves, from the end of its round to the docs in the base: the branch and the
repos it ended on, the commits it is credited with, and the merge, a local one.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
from pathlib import Path

import put_aside
from loop_basics import _read_json
from loop_errors import Bailout
from role_verdicts import _verdict_valid


class RunDocsLanding:
    """How `RunLoop` lands the docs, or puts them aside."""

    def _land_docs(self, ds: dict) -> None:
        """The run of the docs `ds` from its writer's end to its own. A stage
        of its own, so a stop or a crash on either side of the merge resumes
        into it: a branch that is gone was merged."""
        root, branch = self.repo_root, self._doc_branch()
        base = self._base_branch(root)
        self._assert_docs_whole(ds, root, branch, base)
        self._settle_doc_siblings(ds)
        self._land_doc_branch(ds, branch, base)
        ds["stage"] = "done"
        self._save_state()
        self._progress_done()

    def _leave_doc_branch(self) -> None:
        """The primary repo off the doc branch and on its base, for a
        doc-writer's round that is dispatched afresh: its branch is cut anew
        then, so what the last one committed there goes, and what it left
        uncommitted. A phase that runs first would commit that, and would be
        gated and reviewed on the doc branch where its Target is another repo.

        The pages go that the round's verdict lists, one that asked something
        among them. Whatever else is there is put aside (put_aside.py), or the
        base takes it, and so is what is uncommitted in a sibling, since
        neither that phase's writer nor the next doc-writer is to commit it as
        its own."""
        ds = self.state["doc_phase"]
        root = self.repo_root
        verdict = _read_json(self._doc_verdict_path(ds["run"]))
        put_aside.leave(self, "docs", root, self._doc_branch(),
                        self._base_branch(root), ds.get("own"),
                        self._listed(verdict),
                        cut=not _verdict_valid("doc-writer", verdict))
        for repo in map(Path, ds.get("watched") or ()):
            # a phase's own tree, whose round may be taken up, stays
            if not self._current_branch(repo).startswith(
                    f"phase/{self.slice_num}-P"):
                put_aside.tree(self, "docs", repo)
        put_aside.report(self)

    def _docs_ended_on(self, root: Path, branch: str,
                       base: str) -> str | None:
        """The branch the doc-writer left the primary repo on, None for its
        own and for the base, which both go out. A detached head that holds a
        commit neither has gets a branch: nothing else would name it."""
        on = self._current_branch(root)
        if on != "HEAD":
            return on if on not in (branch, base) else None
        if not self._docs_missing(root, "HEAD", base, branch):
            return None
        on = put_aside.branch_name(self, "docs", root)
        self.git("branch", on, "HEAD", root=root)
        return on

    def _docs_missing(self, root: Path, on: str, base: str,
                      branch: str | None = None) -> list[str]:
        """The commits `on` holds that neither `base` nor `branch`, where it
        is there, does, oldest first. One that was picked onto either is
        there, under another sha."""
        refs = [base, *([branch] if branch and self.git(
            "branch", "--list", branch, root=root) else [])]
        first, *others = [self.git(
            "rev-list", "--reverse", "--cherry-pick", "--right-only",
            f"{ref}...{on}", root=root).split() for ref in refs]
        return [sha for sha in first if all(sha in lacks for lacks in others)]

    def _assert_docs_whole(self, ds: dict, root: Path, branch: str,
                           base: str) -> None:
        """Before the docs land: nothing the doc-writer committed in the
        primary repo is on another branch alone, the one it ended on
        (`ended_on`), since the driver lands the doc branch and no other. The
        resume looks again. A branch that is gone by then was renamed back or
        dropped by hand."""
        on = ds.get("ended_on")
        if not on or not self.git("branch", "--list", on, root=root):
            return
        missing = self._docs_missing(root, on, base, branch)
        if not missing:
            return
        there = self.git("branch", "--list", branch, root=root)
        raise Bailout(
            "protocol_failure",
            details=f"the doc-writer left {root} on "
                    + (f"a detached head, now the branch {on}"
                       if on.startswith("aside/") else on)
                    + f", not {branch}"
                    + ("" if there else ", which is gone")
                    + f", and {len(missing)} commit(s) there are on neither "
                      f"{branch} nor {base}: "
                    + ", ".join(sha[:12] for sha in missing)
                    + (f". Take them into {branch}" if there
                       else f". Name {on} {branch} again")
                    + f", or give {on} another name to land the docs without "
                      "them, then resume")

    def _credit_docs(self, ds: dict, verdict: dict) -> None:
        """Add to `ds`'s `commits` those its doc-writer's `verdict` reports
        outside the primary repo, whose doc branch says what was made there
        (`_land_doc_branch`). A commit is credited as reported and never by a
        range over a base, as an acceptance round's is (`_own_commits`,
        AIWF-285): other sessions commit to a shared repo's base while the
        writer works. An entry that names no commit the driver can read is
        logged."""
        listed = verdict.get("commits")
        if not isinstance(listed, list):
            self.log("doc phase: the doc-writer's verdict reported no "
                     "`commits` list — any commit it made outside "
                     f"{self.repo_root} is credited to nobody")
            return
        for entry in listed:
            found = self._reported_commit(entry)
            if isinstance(found, str):
                self.log("doc phase: the doc-writer reported "
                         f"{json.dumps(entry)[:120]} — {found}; it is "
                         "credited to nobody")
                continue
            made = {"repo": found[0], "sha": found[2]}
            if not self._is_primary(Path(found[0])) \
                    and made not in ds["commits"]:
                ds["commits"].append(made)

    def _settle_doc_siblings(self, ds: dict) -> None:
        """Before the docs land: each other code repo of the slice the writer
        found clean and on its base (`watched`) is so again, since the doc
        edits it makes there are commits on that base. Uncommitted work gets
        the commit nudge, whose commit joins those the verdict file reports.
        What is still uncommitted after it stops the run, and so does a
        checkout off its base: whatever the writer committed there would go
        out with no push. The resume looks again, and lands the docs."""
        for repo, base in self._touched_roots():
            if str(repo) not in ds.get("watched", ()):
                continue
            if self._worktree_dirty(repo):
                self._ensure_committed(None, "doc-writer", ds["session"], repo)
                given = _read_json(self._doc_verdict_path(ds["run"]))
                if isinstance(given, dict) and "commits" in given:
                    self._credit_docs(ds, given)
            cur = self._current_branch(repo)
            if cur != base and not self._docs_missing(repo, "HEAD", base):
                self.git("checkout", base, root=repo)
            elif cur != base:
                raise Bailout(
                    "protocol_failure",
                    details=f"the doc-writer left {repo} on {cur}, not {base} "
                            f"— take what it committed there into {base}, "
                            f"check {base} out, then resume")
        ds["watched"] = []
        self._save_state()

    def _land_doc_branch(self, ds: dict, branch: str, base: str) -> None:
        """Merge the doc branch into the base, a fast-forward and local:
        nothing is pushed here. A base that a stop let move, a commit made by
        hand meanwhile, has the branch rebased onto it first. No branch is one
        merged before a crash.

        The branch is the writer's own, so what it holds over the base is what
        this run of the doc phase, `ds`, committed in the primary repo,
        whatever its verdict reports there: a rebase gives those commits new
        shas. It goes on record before the merge, which leaves no range to
        read it off."""
        root = self.repo_root
        if self._worktree_dirty(root):
            raise Bailout(
                "protocol_failure",
                details="worktree dirty at doc landing — an agent left "
                        "changes outside its commit boundary")
        if not self.git("branch", "--list", branch, root=root):
            return
        self.git("checkout", branch, root=root)
        try:
            self.git("rebase", base, root=root)
        except Bailout:
            self.git("rebase", "--abort", root=root, check=False)
            raise Bailout(
                "blocked",
                details=f"the doc branch {branch} does not rebase cleanly "
                        f"onto {base} — resolve by hand, then resume",
            ) from None
        made = self.git("rev-list", "--reverse", f"{base}..{branch}",
                        root=root).split()
        if made:
            ds["commits"] = [
                *({"repo": str(root), "sha": sha} for sha in made),
                *(c for c in ds["commits"]
                  if not self._is_primary(Path(c["repo"])))]
            self._save_state()
        self.git("checkout", base, root=root)
        self.git("merge", "--ff-only", branch, root=root)
        self.git("branch", "-D", branch, root=root)
        self.log(f"[doc-phase] merged into {base} — it goes out with the "
                 "slice's push")
