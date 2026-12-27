#!/usr/bin/env python3
"""Git in a run's repos, and how the run stands in each: the base it is on, whether its
phase works in a worktree there, what a dead round left uncommitted, and the way back to the
base at a bail. What the run takes from origin is in run_origin.py, and what the loops ask of
git with no run in loop_git.py.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
from collections.abc import Iterable
from pathlib import Path

import kc_environment
import put_aside
import slice_commits
from loop_errors import Bailout
from loop_git import put_tree, spec_root_for
from redact_secrets import RedactionError, redact


class RunRepos:
    """`RunLoop`'s git, and the repos it works in."""

    def git(self, *args: str, root: Path | None = None,
            check: bool = True) -> str:
        result = subprocess.run(
            ["git", *args], cwd=root or self.repo_root,
            capture_output=True, text=True,
        )
        if check and result.returncode != 0:
            raise Bailout(
                "protocol_failure", details=(
                    f"git {' '.join(args)} failed:\n{result.stderr.strip()}"
                ),
            )
        return result.stdout.strip()

    def git_ok(self, *args: str, root: Path | None = None) -> bool:
        """A git query whose whole answer is its exit status — `merge-base
        --is-ancestor`, which prints nothing and says no by exiting 1 (and
        for an object this repo does not have at all, 128)."""
        return subprocess.run(
            ["git", *args], cwd=root or self.repo_root,
            capture_output=True, text=True,
        ).returncode == 0

    def git_raw(self, *args: str, root: Path | None = None,
                check: bool = True) -> str:
        """`git` with its stdout as git wrote it, for the redactor, which
        reads a blob and a diff line by line: `git`'s strip would shift a
        blob's line numbers by its leading blank lines and cut a diff's
        trailing blank context line, and a text-mode read would split a
        line at a lone `\\r`. Decoded per byte the same way on both sides; a
        failure bails as `git`'s check does."""
        result = subprocess.run(
            ["git", *args], cwd=root or self.repo_root, capture_output=True)
        if check and result.returncode != 0:
            raise Bailout(
                "protocol_failure", details=(
                    f"git {' '.join(args)} failed:\n"
                    f"{result.stderr.decode(errors='replace').strip()}"
                ),
            )
        return result.stdout.decode("utf-8", errors="replace")

    def _redact(self, diff: str, base: str, head: str, root: Path,
                phase_id: str | None = None) -> tuple[str, int]:
        """`diff` — taken over `base..head` in `root` — with its Secret data
        stubbed (`redact_secrets.redact`), and how many lines were; the
        blobs are read at both ends of that range. Fail-closed: a diff the
        redactor cannot redact, or a blob it cannot read, is a `redaction`
        stop, and no agent is handed the diff."""
        def blob(side: str, path: str) -> str:
            rev = base if side == "old" else head
            try:
                return self.git_raw("show", f"{rev}:{path}", root=root)
            except Bailout as e:
                raise RedactionError(
                    f"{path} ({side} side): the blob at {rev} could not be "
                    f"read — {e.details}") from None
        try:
            return redact(diff, blob)
        except RedactionError as e:
            raise Bailout(
                "redaction", phase=phase_id,
                details=f"{e} — in {base}..{head} of {root}; the driver "
                        "hands no agent a diff it could not redact") from None

    def specs_git(self, *args: str) -> str:
        """Git in the specs repo (the slice folder's repo) — used only for
        the driver's own plan.md edits (stamps), staged by name: the specs
        repo is one working tree shared by several parallel sessions."""
        return self.git("-C", str(self.slice_dir), *args)

    def _current_branch(self, root: Path) -> str:
        return self.git("rev-parse", "--abbrev-ref", "HEAD", root=root)

    @property
    def spec_root(self) -> Path:
        """The specs repo's root, asked of git once — the slice folder's own
        repo, whichever way the slice was addressed."""
        if self._spec_root is None:
            self._spec_root = Path(
                self.git("rev-parse", "--show-toplevel",
                         root=self.slice_dir)).resolve()
        return self._spec_root

    def _is_spec_root(self, root: Path) -> bool:
        return Path(root).resolve() == self.spec_root

    def _shared_dirs(self) -> set[Path]:
        """The repos kc marks shared (`shared_repo_dirs`), asked once per
        process and recorded in state.json's `shared_repos` — and a resume
        reads the record rather than asking again, so a phase that began in
        a worktree finishes in one. kc not answering is a stop: without the
        answer a phase could branch a shared tree in place."""
        if self._shared is None:
            recorded = self.state.get("shared_repos")
            if isinstance(recorded, list):
                self._shared = {Path(p) for p in recorded
                                if isinstance(p, str)}
            else:
                try:
                    dirs = kc_environment.shared_repo_dirs()
                except ValueError as e:
                    raise Bailout(
                        "protocol_failure",
                        details="which repos of this environment are shared "
                                f"could not be read: {e}") from None
                self._shared = dirs
                self.state["shared_repos"] = sorted(str(p) for p in dirs)
        return self._shared

    def _is_shared(self, root: Path) -> bool:
        return Path(root).resolve() in self._shared_dirs()

    def _works_in_worktree(self, root: Path) -> bool:
        """Whether a phase targeting `root` works in a linked worktree of its
        own rather than on a branch checked out in `root` itself: a repo kc
        marks shared, and the spec repo whether kc marks it or not — the tree
        holding the slice folder is never branched under the run, which
        writes its record there and asserts it on its base before every
        dispatch (`_assert_spec_on_base`)."""
        return self._is_shared(root) or self._is_spec_root(root)

    def _assert_spec_on_base(self) -> None:
        """The specs repo must be on its base branch before anything commits
        there and before any agent is pointed at it — the stamp, the
        driver's report commits, every dispatch. Whatever branch that tree
        sits on is where this run's stamps, plan edits and close-out entries
        land. The run itself never moves it (a phase on it works in a
        worktree), so a tree off its base is a hand checkout, or a run of a
        plugin before 0.9.93, which still branched it in place."""
        base = self._base_branch(self.spec_root)
        cur = self._current_branch(self.spec_root)
        if cur == base:
            return
        raise Bailout(
            "blocked",
            details=f"the spec repo {self.spec_root} is on {cur}, not {base} "
                    "— a hand checkout, or a run of a plugin before 0.9.93, "
                    f"left it there; check out {base} there and resume")

    def _bookkeeping_pathspec(self, root: Path) -> list[str]:
        """The pathspec holding the workflow's own bookkeeping outside a git
        query of the tree that holds the slice folder — empty for every
        other tree, a phase's worktree included.

        The spec repo's checkout carries the driver's live run record
        (log.txt, state.json, phases/**) and every parallel slice's folder
        beside it. None of that is a slice's deliverable — a slice's product
        is code, docs, or the wire contracts, never the workflow's own
        scratch — so the whole `slices/` tree stays out of these queries.
        Uncommitted work under `slices/` is therefore unchecked here too: an
        agent's plan.md edit rides the next stamp commit."""
        spec_root = spec_root_for(self.slice_dir)
        if spec_root is None:
            return []
        try:
            rel = (spec_root / "slices").relative_to(Path(root).resolve())
        except ValueError:
            return []
        return [".", f":(exclude){rel}"]

    def _worktree_dirty(self, root: Path) -> bool:
        pathspec = self._bookkeeping_pathspec(root)
        args = ("status", "--porcelain", *(["--", *pathspec] if pathspec
                                           else []))
        return bool(self.git(*args, root=root))

    def _set_aside(self, phase_id: str, ps: dict, root: Path) -> None:
        """Save what a dead round left uncommitted in `root` before the
        resume's `_reset_tracked` drops it (AIWF-58): SecretRotator slice
        051's P12 writer hit the session cap with its test edits uncommitted,
        the resume reset them away, and the next writer rebuilt them from
        the dead session's transcript.

        Under the phase's `set-aside/`, named for the phase's last
        code-writer round — the one whose work the tree holds, or the gate's
        test-fixer, `fixer-r<N>` for its gate-fix round, where it was the one
        that died (`_drop_fixer_reattach`) — go its patch and copies of its
        untracked files (put_aside.py, `save`), which stay in the tree:
        `reset --hard` leaves them, and so does this. The record in
        `set_aside` reaches the phase's next code-writer
        (`set_aside_line`)."""
        if not self._worktree_dirty(root):
            return
        fixer = (self._dead_fixer[1] if self._dead_fixer
                 and self._dead_fixer[0] == phase_id else None)
        k = ps["executor_rounds"] if fixer is None else fixer
        kept = put_aside.save(
            self, root, self.slice_dir / "phases" / f"P{phase_id}" / "set-aside",
            f"r{k}" if fixer is None else f"fixer-r{k}", phase_id)
        self.log(f"[P{phase_id}] the dead round's uncommitted work set aside "
                 f"before the reset: {kept['patch']}"
                 + (f"; {kept['files']} untracked file(s) copied to "
                    f"{kept['untracked']} (still in the tree)"
                    if kept["files"] else ""))
        ps.setdefault("set_aside", []).append({
            "round": k, **kept,
            **({"by": "test-fixer"} if fixer is not None else {})})
        self._save_state()

    def _reset_tracked(self, root: Path) -> None:
        """Drop a dead round's uncommitted work before redispatching — a
        plain `reset --hard` in a phase's worktree, where nothing but the
        phase writes; a resume sets the work aside first (`_set_aside`).
        Scoped away from the bookkeeping tree where `root` holds it: `reset
        --hard` would take an agent's uncommitted plan.md edit with it (the
        live log and state are untracked, so neither form touches those)."""
        pathspec = self._bookkeeping_pathspec(root)
        if not pathspec:
            self.git("reset", "--hard", "HEAD", root=root)
            return
        self.git("restore", "--source=HEAD", "--staged", "--worktree", "--",
                 *pathspec, root=root)

    def _touched_roots(self) -> list[tuple[Path, str]]:
        """Every repo this slice has touched, with the base branch it was
        recorded at. `state["bases"]` is the run's own record of what the
        slice touched — better input than a re-parse of the plan's `Target:`
        lines. The spec repo is left out: its commits are the slice's own
        record, the run pushes them itself (`_push_spec`), and nothing
        deploys from them. It is in `bases` on every run, phase target or
        not — the branch check records it there. While the fixes pass
        delivers, the repos it has commits in alone (`_pass_repos`)."""
        if self._pass_repos is not None:
            return [(Path(key), info["base"])
                    for key, info in sorted(self._pass_repos.items())]
        return [(Path(key), base)
                for key, base in sorted(self.state["bases"].items())
                if not self._is_spec_root(Path(key))]

    def _line(self, root: Path, base: str) -> str:
        """The branch of `root` that holds what goes out to `origin/<base>`:
        the base itself, or, while the fixes pass delivers, the pass's own
        branch there (fixes_branches.py)."""
        info = (self._pass_repos or {}).get(str(root)) or {}
        return info.get("branch") or base

    def _base_branch(self, root: Path) -> str:
        """The base branch of a target repo, recorded the first time the loop
        touches that repo (the invoking repo is recorded at init): the one it
        stood on as the run first saw it (`slice_commits.watch`), since a branch
        that somebody has checked out there meanwhile is their own.

        A `phase/` branch is never a base. It is another run's, left checked
        out where that run bailed, and recording it would have this run cut
        its branches from that work and fast-forward its own into it — the
        two slices silently welded together. Nor is a detached head, or a branch
        with no upstream (`slice_commits.no_base`)."""
        key = str(root)
        if key not in self.state["bases"]:
            base = slice_commits.seen_base(self, root) \
                or self._current_branch(root)
            if base.startswith("phase/"):
                raise self._anothers(root, base, "its base branch")
            why = None if self._is_spec_root(root) \
                else slice_commits.no_base(self, root, base)
            if why:
                raise Bailout(
                    "blocked",
                    details=f"the run has no base to work from in {root}: "
                            f"{why}. Check out there the branch that the "
                            "slice's commits are to go on, one with an "
                            "upstream, then resume")
            self.state["bases"][key] = base
            self._save_state()
        return self.state["bases"][key]

    @staticmethod
    def _anothers(root: Path, branch: str, base: str) -> Bailout:
        """The stop on a checkout that stands on another run's branch, with
        whose turn it is."""
        num, _, step = branch.removeprefix("phase/").partition("-")
        whose = ((f"the fixes pass of slice {num} is at work there, or stopped "
                  "in a test-fixer's round. Take that pass up first "
                  "(`run_loop.py fixes <its slice>`)")
                 if step.startswith("fixes") else
                 f"the run of slice {num} left it there as it stopped. Take that "
                 f"run up first, or check {base} out there where it is over")
        return Bailout(
            "blocked",
            details=f"{root} is on {branch}, another run's branch, so what this "
                    f"run did there would be done on that one's work: {whose}, "
                    "then resume")

    def _assert_own_checkouts(self, roots: Iterable[Path] | None = None
                              ) -> None:
        """Every repo of the run's, or each of `roots`, on its base or on a
        branch of this run's own. A stop can stand for days, and a slice's fixes
        pass takes its branch in the same checkouts meanwhile: a gate, a session
        or a commit of this run's would go by that one's commits and edits as
        its own base."""
        for root, base in self._touched_roots() if roots is None else [
                (root, self._base_branch(root)) for root in roots]:
            if self._is_shared(root) or not (root / ".git").exists():
                continue
            cur = self._current_branch(root)
            if cur.startswith("phase/") \
                    and not cur.startswith(f"phase/{self.slice_num}-"):
                raise self._anothers(root, cur, base)

    def _touch(self, phase_id: str, root: Path, sha: str) -> str | None:
        """A repo the phase committed `sha` in beside its Target, one of the
        run's from here on: it has its place in the full test run, the gates and
        the pushes as any other. None, or why it cannot be: its base, by the rule
        of `_base_branch`, is none, has not got the commit or has no origin to go
        out to; or, where no phase targets the repo, it holds what somebody made
        before the phase and has not pushed, which the push would take along. A
        repo that a phase targets may be ahead, as preflight lets it."""
        here = Path(root).resolve()
        if self._is_spec_root(root) or here in {
                Path(key).resolve() for key in self.state["bases"]}:
            return None
        base = slice_commits.seen_base(self, root) \
            or self._current_branch(root)
        if "origin" not in self.git("remote", root=root).split():
            return "that repo has no `origin`"
        why = slice_commits.no_base(self, root, base)
        if why is None and not self._work_is_in(base, sha, root):
            why = f"it is not on {base}, that repo's base"
        if why is None and here not in {
                Path(key).resolve()
                for key in self.state.get("target_roots") or ()}:
            why = self._waits_there(phase_id, root, base)
        if why is None:
            self.state["bases"][str(root)] = base
            self._save_state()
        return why

    def _waits_there(self, phase_id: str, root: Path, base: str) -> str | None:
        """Why a push of `base` would take out what is not the phase's: the
        commits it has over origin that were made before the phase began. Any
        branch of origin's counts, since `base` may have none there yet."""
        try:
            self._fetch_origin(root)
        except Bailout as e:
            self.log(f"[P{phase_id}] origin not fetched in {root.name}, so what "
                     "waits there is told by the refs it has — "
                     + " ".join(e.details.split())[:300])
        older = [f"`{c.sha[:12]}` {c.subject}" for c in slice_commits.log(
                     self, root, base, "--not", "--remotes=origin")
                 if self._older_than_phase(phase_id, root, c.sha)]
        if not older:
            return None
        return (f"{base} there has {len(older)} commit(s) that origin lacks and "
                "that were made before the phase, which would go out with it: "
                + "; ".join(older[:5])
                + (f"; {len(older) - 5} more" if len(older) > 5 else ""))

    def _restore_bases(self) -> None:
        """Put every repo the run touched back on its base branch — run at a
        bail, before the bail record is written.

        A bail is decided after the session that caused it has ended, and
        every resume path checks the branch it needs out again itself, so the
        tree is simply left the way the run found it. A shared repo needs
        nothing here: its phase works in a worktree of its own, which the
        bail leaves for the resume, and the shared checkout never left its
        base. A repo with uncommitted work is left alone: a checkout would
        carry or drop it, and the resume sets it aside before it resets the
        branch (`_set_aside`, put_aside.py). So is a branch this run did not
        create — the only branches it checks out are its own `phase/<slice>-…`, and
        anything else under it is a parallel session's business, not a tree
        state to undo. Nothing here may mask the bail, so a git failure is
        logged and swallowed — naming the branch the tree stays on, since
        that is then not its base."""
        mine = f"phase/{self.slice_num}-"
        for key, base in sorted(self.state.get("bases", {}).items()):
            root = Path(key)
            cur = None
            try:
                cur = self._current_branch(root)
                if cur == base:
                    continue
                if not cur.startswith(mine):
                    self.log(f"[bail] {root.name}: left on {cur}, which this "
                             "run did not check out — not touched")
                    continue
                if self._worktree_dirty(root):
                    self.log(f"[bail] {root.name}: left on {cur} with "
                             "uncommitted work — not touched")
                    continue
                self.git("checkout", base, root=root)
                self.log(f"[bail] {root.name}: left on {cur}, checked {base} "
                         "back out")
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[bail] {root.name}: could not check {base} back "
                         f"out ({why})"
                         + (f" — the tree stays on {cur}; check {base} out "
                            "there by hand" if cur else ""))

    def _put_tree(self, root: Path, now: str, left: str) -> None:
        """`put_tree`, whose failure stops the run: what is not to stay in the
        tree is kept by then, and nothing may run over the two together."""
        try:
            put_tree(root, now, left)
        except ValueError as e:
            raise Bailout("protocol_failure", details=(
                f"{e}. What came into {root} over the stop is kept in the slice "
                "folder's set-aside/, and is in the tree still, beside what the "
                "stopped session had left there: take it out, then resume")
            ) from None

    def _git_attempt(self, *args: str, root: Path) -> tuple[int, str]:
        """A git command whose failure the caller reads rather than bails on
        — its exit code, and stdout and stderr together: `git merge` says
        CONFLICT on one and what stood in its way on the other."""
        result = subprocess.run(["git", *args], cwd=root, capture_output=True,
                                text=True)
        return result.returncode, (result.stdout + result.stderr).strip()

    def _is_primary(self, root: Path) -> bool:
        return Path(root).resolve() == self.repo_root.resolve()
