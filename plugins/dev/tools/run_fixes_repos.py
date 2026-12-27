#!/usr/bin/env python3
"""The repos the fixes pass works in: one that the run's end removed cloned again, each set up and
its base brought up to origin's, and a left-out wrap-up's commits picked onto its branch.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import github_target
import put_aside
from close_out_store import store_path
from loop_basics import _clip, _one_line, _read_json
from loop_errors import Bailout, FixesSetupFailed
from plan_phases import parse_plan
from plan_rulings import parse_push_holds


class RunFixesRepos:
    """The repos of `RunLoop`'s fixes pass."""

    def _fixes_free_branch(self, root: Path, branch: str, base: str) -> None:
        """No branch of the pass's name in `root`, for it to cut its own. What
        is on one that is there may be a person's work, and is put aside."""
        if not self.git("branch", "--list", branch, root=root):
            return
        put_aside.leave(self, "fixes", root, branch, base, None, take=False)
        put_aside.report(self)

    def _fixes_setup(self) -> None:
        """`kc project setup` in each repo the pass works in, as at a run's
        start (`_setup_targets`), whose red stays a warning: called before a
        session or a gate of the pass works in them, once what it is to work on
        is checked out. A setup made earlier is on another tree, and a gate
        then goes red on the install and leaves good fixes out. One that raises
        is FixesSetupFailed."""
        try:
            self._setup_targets()
        except Exception as e:
            raise FixesSetupFailed(f"`kc project setup` could not be run: "
                                   f"{_one_line(e)} — fix it, then run the "
                                   "pass again") from e

    def _fixes_repos_there(self) -> None:
        """Each repo the pass works in, on disk, before anything else of the
        pass: the primary, every code repo of the run's `bases` and every repo
        a merged phase landed in, each once. The pass runs after the run's end,
        which removes a scratch clone once nothing in it is the run's alone
        (`_remove_scratch_clones`): a clone the plan names — a phase's
        `github:` Target, done or not, or a `## Push holds` entry — that is
        gone is cloned again, unowned, and put on the base the run recorded
        there.

        The roots come from the run's record, never through
        `_resolve_target`: a gone clone the run recorded resolves owned, and
        `ensure_clone` refuses it. A repo that is gone and is no scratch
        clone of the plan's, or a clone or a checkout that fails, is
        FixesSetupFailed, a line per repo."""
        bases = self.state.get("bases") or {}
        roots: list[Path] = []
        seen: set[Path] = set()
        for root in ([self.repo_root]
                     + [Path(key) for key in sorted(bases)
                        if not self._is_spec_root(Path(key))]
                     + [Path(landed["root"])
                        for _, landed in self._landed()[0]]):
            if root.resolve() not in seen:
                seen.add(root.resolve())
                roots.append(root)
        failed: list[str] = []
        clones: dict[Path, str] | None = None
        for root in roots:
            if (root / ".git").exists():
                continue
            gone = "is gone" if not root.exists() else "is no git checkout"
            if clones is None:
                clones = self._plan_clones()
            target = clones.get(root.resolve())
            if target is None:
                failed.append(f"{root} {gone}, and it is no scratch clone "
                              "the pass clones again — restore it, then run "
                              "the pass again")
                continue
            base = next((b for key, b in bases.items()
                         if Path(key).resolve() == root.resolve()), None)
            try:
                path = github_target.ensure_clone(target, owned=False)
            except (ValueError, OSError) as e:
                failed.append(f"{root} {gone}, and cloning `{target}` there "
                              f"again failed: {_one_line(e)} — clone it "
                              "there, then run the pass again")
                continue
            try:
                if base and self._current_branch(path) != base:
                    self.git("checkout", base, root=path)
            except (Bailout, OSError) as e:
                failed.append(f"{root} is cloned again, and {base}, the "
                              "branch the run recorded there, could not be "
                              f"checked out: {_one_line(e)} — check it out "
                              "there, then run the pass again")
                continue
            self.log(f"[fixes] {root.name} cloned again at {path}"
                     + (f", on {base}" if base else "")
                     + " — the run's end removed it")
        if failed:
            raise FixesSetupFailed("\n".join(failed))

    def _plan_clones(self) -> dict[Path, str]:
        """{the clone's path, resolved: its target} for every `github:`
        target the plan names — a phase's Target, done or not, and a `##
        Push holds` entry — computed, nothing touched."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return {}
        phases, _ = parse_plan(text)
        holds, _ = parse_push_holds(text)
        out: dict[Path, str] = {}
        for target in [p.target for p in phases] + [t for t, _ in holds]:
            if not github_target.is_github(target):
                continue
            try:
                out.setdefault(github_target.clone_path(target).resolve(),
                               target)
            except ValueError:
                continue
        return out

    def _fixes_sync_base(self, root: Path, base: str) -> None:
        """Bring a repo's local base up to `origin/<base>` before the fixes
        branch is cut there, where it is a plain ancestor of it — the
        continuation may come days after the run. Best effort: a fetch that
        fails, or a base with commits of its own, is a log line, and the
        branch is cut from the base as it stands; the landing rebases onto
        a moved origin."""
        try:
            self._fetch_origin(root)
        except Bailout as e:
            self.log(f"[fixes] origin not fetched in {root.name} ({e.details})")
            return
        origin = f"refs/remotes/origin/{base}"
        tip = self.git("rev-parse", "--verify", "--quiet", origin, root=root,
                       check=False)
        if not tip or self.git_ok("merge-base", "--is-ancestor", origin, base,
                                  root=root):
            return
        if not self.git_ok("merge-base", "--is-ancestor", base, origin,
                           root=root):
            self.log(f"[fixes] {base} in {root.name} has diverged from "
                     f"origin/{base} — the branch is cut from {base} as it "
                     "stands")
            return
        rc, out = self._git_attempt("merge", "--ff-only", tip, root=root)
        if rc:
            self.log(f"[fixes] {base} in {root.name} not brought up to "
                     f"origin/{base}: {_clip(out, 200)}")
            return
        self.log(f"[fixes] {base} fast-forwarded to origin/{base} in "
                 f"{root.name}")

    def _fixes_pick(self, fx: dict, eid: str, branch: str) -> None:
        """A left-out wrap-up's landing, ruled `fix now`: per
        repo, the wrap-up's commits (`<cut>..<head>` of its branch, as its
        event's `left_out` names them) cherry-picked onto the fixes branch,
        in order, the map from each to its pick kept in `picked`. A repo the
        pass does not branch, a commit gone, or a pick that conflicts —
        aborted — takes this entry's picks back in every repo, and the entry
        is carded with the reason. The store writes come back only once the
        commits landed (`_fixes_record_landing`)."""
        ent = fx["entries"][eid]
        try:
            entry = next(e for e in (_read_json(store_path(self.slice_dir))
                                     or {}).get("entries") or []
                         if e.get("id") == eid)
        except StopIteration:
            entry = {}
        rows = (entry.get("left_out") or {}).get("branches") or []
        starts: dict[str, str] = {}
        picked: dict[str, list[list[str]]] = {}
        why = None if rows else "its event names no branch to land"
        for row in rows:
            if why:
                break
            key, root = row.get("repo"), Path(row.get("repo") or ".")
            if key not in fx["repos"]:
                held = key in self._held_roots()
                why = (f"the plan holds {root.name}, where its branch is" if held
                       else f"{root.name}, where its branch is, is no repo the "
                            "pass branches")
                break
            head, cut = row.get("head"), row.get("cut")
            if not (head and cut and self.git_ok(
                    "merge-base", "--is-ancestor", cut, head, root=root)):
                why = (f"the wrap-up's commits on {row.get('branch')} in "
                       f"{root.name} are gone ({_clip(str(head), 12)})")
                break
            starts.setdefault(key, self.git("rev-parse", "HEAD", root=root))
            for sha in self.git("rev-list", "--reverse", f"{cut}..{head}",
                                root=root).split():
                rc, out = self._git_attempt("cherry-pick",
                                            "--keep-redundant-commits", sha,
                                            root=root)
                if rc:
                    files = self.git("diff", "--name-only", "--diff-filter=U",
                                     root=root, check=False).split()
                    self._git_attempt("cherry-pick", "--abort", root=root)
                    why = (f"the wrap-up's commit {sha[:12]} does not "
                           f"cherry-pick cleanly onto {branch} in {root.name}"
                           + (f" (conflicts in {', '.join(files)})" if files
                              else f": {_clip(out, 160)}"))
                    break
                picked.setdefault(key, []).append(
                    [sha, self.git("rev-parse", "HEAD", root=root)])
        if why:
            for key, sha in starts.items():
                self.git("reset", "--hard", sha, root=Path(key))
            ent.update(state="carded", card="driver", reason=why)
            self.log(f"[fixes] {eid}: the wrap-up's branches are not picked — "
                     f"{why}")
        else:
            fx["picked"][eid] = picked
            self.log(f"[fixes] {eid}: "
                     + ", ".join(f"{len(rows_)} commit(s) of the wrap-up picked "
                                 f"onto {branch} in {Path(key).name}"
                                 for key, rows_ in picked.items()))
        self._save_state()
