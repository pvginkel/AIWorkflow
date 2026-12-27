#!/usr/bin/env python3
"""The range each merged phase landed, and the commit each repo stood on before the slice, which
origin's commits move once they are taken in.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import slice_commits
from plugin_install import TOOLS_DIR
from sweep_prompts import FIXES_WORK_LINE
from tail_prompts import STARTS_LINE, STARTS_ROW


class RunLanded:
    """What `RunLoop`'s phases landed, and over which commit."""

    def _landed(self) -> tuple[list[tuple[str, dict]], list[str]]:
        """Every merged phase's landed range — (id, {root, base, head}) in
        the order the phases merged (state order is first-run order) — and,
        apart, the ids of merged phases with no range on record: merged under
        a plugin before 0.9.16, or landed in the crash window between the
        ff-merge and the record (the reconcile path)."""
        ranged: list[tuple[str, dict]] = []
        unranged: list[str] = []
        for pid, ps in self.state["phases"].items():
            if ps.get("status") != "merged":
                continue
            landed = ps.get("landed")
            if isinstance(landed, dict) and landed.get("root") \
                    and landed.get("base") and landed.get("head"):
                ranged.append((pid, landed))
            else:
                unranged.append(pid)
        return ranged, unranged

    def _slice_starts(self) -> dict[str, str]:
        """Where each repo a merged phase made something in stood before the
        slice: {its root, as the first record there has it: the commit under
        that} — the first landed range or commit outside a Target per repo, in
        merge order (`slice_commits.made`), roots compared resolved; or, where
        origin was taken in since, the commit the slice's work follows now
        (`_move_start`). A test-fixer measures a red against it (BEFORE_KNOWN,
        STARTS_LINE). A repo whose phases all merged with no range on record
        has no row, nor has the spec repo for a commit outside a Target, where
        every session commits. While the fixes pass delivers, the commit its
        own work stands on."""
        if self._pass_repos is not None:
            return {key: info["without"]
                    for key, info in self._pass_repos.items()}
        moved = {Path(root).resolve(): sha for root, sha in
                 (self.state.get("slice_starts") or {}).items()}
        starts: dict[str, str] = {}
        seen: set[Path] = set()
        landed = {pid: at["root"] for pid, at in self._landed()[0]}
        for at in slice_commits.made(self):
            root = at.root.resolve()
            if root not in seen and (str(at.root) == landed.get(at.phase)
                                     or not self._is_spec_root(at.root)):
                seen.add(root)
                starts[str(at.root)] = moved.get(root, at.base)
        return starts

    def _move_start(self, root: Path, was: str, tip: str, now: str,
                    merged: bool) -> None:
        """Origin's `tip` taken into the base of `root`, which stood at `was`
        and stands at `now`: the commit before the slice is on origin's side
        of it from here on (state.json's `slice_starts`). Held against the one
        its first phase was cut from, a red that origin's commits brought
        would be the slice's. It is `tip`, or the last of the commits the base
        had before the slice and had not pushed, where the rebase put it, each
        known again whatever sha it has (`slice_commits.same`), since the rebase
        drops one that origin has and every merge;
        `merged` in, those are behind the merge, and it is `tip`. A fix that
        somebody put on origin out of another clone is the slice's, and it is
        the commit under that. Left where
        it was for a repo no phase landed in, and once origin has commits of
        the slice's own, since then no commit of origin's is without them. The
        fixes pass keeps its own (`fixes_delivery._read`)."""
        if self._pass_repos is not None:
            return
        start = self._slice_start(root) if self.state.get("phases") else None
        if start is None:
            return
        fork = self.git("merge-base", tip, was, root=root)
        if fork != start and not self.git_ok("merge-base", "--is-ancestor",
                                             fork, start, root=root):
            return
        older = self.git("rev-list", f"{fork}..{start}", root=root).split()
        came = self.git("rev-list", f"{start}..{tip}", root=root).split()
        stood = self.git("rev-list", f"{tip}..{now}", root=root).split()
        put = slice_commits.same(self, root, older, stood) if older \
            and not merged else set()
        ours = slice_commits.mine(self, root, came)
        if ours:
            first = [sha for sha in came if sha in ours][-1]
            tip = self.git("rev-parse", f"{first}^", root=root)
        elif put:
            tip = next(sha for sha in stood if sha in put)
        self.state.setdefault("slice_starts", {})[str(root)] = tip
        self._save_state()

    def _slice_start(self, root: Path) -> str | None:
        """`_slice_starts`' commit for `root`, compared resolved."""
        here = Path(root).resolve()
        return next((sha for where, sha in self._slice_starts().items()
                     if Path(where).resolve() == here), None)

    def _starts_line(self) -> str:
        """The test and doc phases' STARTS_LINE, or "" with no landing on
        record."""
        starts = self._slice_starts()
        if not starts:
            return ""
        return STARTS_LINE.format(rows="\n".join(
            STARTS_ROW.format(root=root, sha=sha)
            for root, sha in starts.items()))

    def _landed_here(self, root: Path
                     ) -> tuple[list[tuple[str, str]], list[str]]:
        """The ranges of what the merged phases made in `root`, in merge order,
        each commit outside a Target one of its own, and
        the lines that name them, each phase's own and never the base branch
        since the slice began, which in parallel lanes carries the other
        lanes' merges. A merged phase with no range on record, whichever repo
        it is in, is a line saying so."""
        _, unranged = self._landed()
        here = [(at.phase, at.base, at.head)
                for at in slice_commits.made(self)
                if at.root.resolve() == Path(root).resolve()]
        lines = [f"- P{pid}: git diff {base}..{head}"
                 for pid, base, head in here]
        lines += [f"- P{pid}, on "
                  f"`{self.state['phases'][pid].get('target') or '?'}`: "
                  "merged with no range on record — find its commits in "
                  "`git log`" for pid in unranged]
        for key, info in (self._pass_repos or {}).items():
            if Path(key).resolve() == Path(root).resolve():
                head = self.git("rev-parse", self._line(root, info["base"]),
                                root=root)
                here.append((None, info["without"], head))
                lines.append(FIXES_WORK_LINE.format(
                    base=info["without"], head=head, slice_dir=self.slice_dir,
                    tool=TOOLS_DIR / "close_out.py"))
        return ([(base, head) for _, base, head in here],
                lines or ["- (no phase of the slice landed in it)"])

    def _never_print_here(self, root: Path) -> list[str]:
        """The `Never print:` paths of the phases that landed in `root`
        (`_doc_never_print`)."""
        return self._doc_never_print(self._landed()[0]).get(
            Path(root).resolve(), [])

    def _in_landed(self, ranged: list[tuple[str, dict]], repo: str | Path,
                   sha: str) -> bool:
        """Whether one of the phases' landed ranges in `repo` carries
        `sha`."""
        root = Path(repo)
        return any(Path(landed["root"]).resolve() == root.resolve()
                   and self._work_is_in(landed["head"], sha, root)
                   and not self._work_is_in(landed["base"], sha, root)
                   for _, landed in ranged)

    def _phase_roots(self) -> list[Path]:
        """The repos the slice's merged phases landed in, each once, in the
        order the phases merged, and those of the run's that one committed in
        outside its Target. A phase merged with no range on record
        names its repo through its Target."""
        ranged, unranged = self._landed()
        roots = [Path(landed["root"]) for _, landed in ranged]
        roots += [root for root, _ in self._touched_roots()
                  if root.resolve() in {at.root.resolve() for at in
                                        slice_commits.made(self)}]
        for pid in unranged:
            target = (self.state["phases"].get(pid) or {}).get("target")
            if not target:
                continue
            try:
                roots.append(self._resolve_target(target).git_root)
            except ValueError as e:
                self.log(f"[wrap-up] P{pid}'s repo not resolved ({e})")
        out: list[Path] = []
        seen: set[Path] = set()
        for root in roots:
            if root.resolve() not in seen:
                seen.add(root.resolve())
                out.append(root)
        return out
