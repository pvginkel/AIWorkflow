#!/usr/bin/env python3
"""Which apps of a repo with several the full test run is of: those that the slice changed, those
that its plan names, and, of a run made again there, those the one before it ran and those that
changed since. What becomes of an app that it leaves out is run_left_out.py's, and what a run made
again is of where the project says what its apps use run_sweep_merge.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Callable
from pathlib import Path

import app_changes
import held_elsewhere
import loop_git
import slice_commits
from gate_commands import gate_cmd_key
from loop_errors import Bailout
from named_commits import _commit_entry
from plan_phases import parse_plan
from repo_apps import RepoApps, app_of
from run_extra_apps import ExtraApp

# The two trees or commits of a repo between which the slice's net diff there
# is, None where it made nothing there.
Work = Callable[[Path], tuple[str, str] | None]


class RunSweepApps:
    """`RunLoop`'s choice of the apps that its full test run is of."""

    def _sweep_leaves_out(self, root: Path, components: dict[str, Path],
                          tree: str | None) -> list[dict]:
        """The apps of the repo at `root`, which lists `components`, that a
        full test run over `tree` leaves out, a row each (`left_out` in
        state.json): the `app`, its `components`, and as `held` the tree of
        each other repo that holds the files of one. None in a repo of one
        app, in a run that began before it could leave one out (`by_app`),
        and where the driver cannot tell what to run, which the log says."""
        apps = RepoApps(components, root)
        if not self.state.get("by_app") or not apps.several:
            return []
        said = f"[full test run] {Path(root).name}"
        try:
            runs = self._apps_to_run(root, apps, tree)
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"{said}: every app runs, since the driver cannot tell "
                     f"what the slice changed there: {why}")
            return []
        out = [app for app in apps.parts if app not in runs]
        self.log(f"{said}: " + "; ".join(filter(None, (
            ", ".join(f"{app} runs ({runs[app]})" for app in apps.parts
                      if app in runs),
            f"left out: {', '.join(out)}, nothing of which the slice changed"
            if out else ""))))
        return [self._left_out_row(root, app, apps) for app in out]

    def _left_out_row(self, root: Path, app: str, apps: RepoApps) -> dict:
        """The record of an app that the full test run leaves out now."""
        held = {repo: self._tree_now(Path(repo))
                for name, repo in self._held_elsewhere(root).items()
                if repo and app_of(name) == app}
        return {"repo": str(root), "app": app, "components": apps.parts[app],
                **({"held": held} if held else {})}

    def _apps_to_run(self, root: Path, apps: RepoApps,
                     tree: str | None) -> dict[str, str]:
        """The apps that a full test run of the repo at `root` over `tree` is
        of, each with why. A run made again there never leaves out one that
        the run before it ran, nor the app of the red it is made for, which
        the diff alone can do: a red phase may have changed nothing, and the
        wrap-up's gate can meet a red of the base's in an app that was left
        out. ValueError or a Bailout where the driver cannot tell."""
        if tree is None:
            raise ValueError("git cannot read its tree")
        key, before = str(root), self._sweep_before()
        ran = f"full test run r{before.get('run')}"
        runs = dict.fromkeys(self._apps_slice_changed(root, apps),
                             "changed by the slice")
        if key in (before.get("commits") or {}):
            out = {row["app"] for row in self._left_out_rows(before, root)}
            kept = {row["app"] for row in self._kept_rows(before, root)}
            for app in apps.parts:
                if app not in out:
                    runs.setdefault(app, f"left as it was by {ran}"
                                    if app in kept else f"in {ran} too")
            for app in self._apps_since(before, root, apps, tree):
                runs.setdefault(app, f"changed since {ran}")
        elif key in (before.get("origin_since") or ()):
            # its first run, for commits of origin's that no run had
            for app in self._apps_between(root, apps, self._first_base(root),
                                          "HEAD"):
                runs.setdefault(app, "changed on origin")
        for named in self._named_apps():
            if named.root.resolve() == apps.root:
                runs.setdefault(named.app, "named by the plan")
        for red in before.get("red_since") or ():
            if red["repo"] == key:
                runs.setdefault(app_of(gate_cmd_key(red["cmd"].split())[0]),
                                "red under the wrap-up's gate")
        return runs

    def _named_apps(self) -> list[ExtraApp]:
        """The apps that the plan has run too, as it stands now. A row in
        error is none of them, and stops the run at the plan's next load."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return []
        return self._extra_apps(text)[0]

    # -- what changed --------------------------------------------------------------

    def _apps_between(self, root: Path, apps: RepoApps, old: str,
                      new: str) -> set[str]:
        """The apps that a change between the trees or commits `old` and `new`
        of the repo at `root` is of: those whose folder holds a file of it,
        and that of each component that names one (`[[component_paths]]`).
        ValueError or a Bailout where git cannot compare the two."""
        names = loop_git.changed_names(apps.root, old, new)
        owned = self._component_paths_owned(
            "[apps]", apps.root, apps.dirs, old, new) if names else {}
        return app_changes.holders(apps, names, owned)

    def _apps_slice_changed(self, root: Path, apps: RepoApps,
                            work: Work | None = None) -> set[str]:
        """The apps of the repo at `root` that the slice changed: by its net
        diff there, and by its work in another repo that holds the files of a
        component. `work` says between which two that diff is, `_slice_work`
        where none is given. ValueError or a Bailout where the driver cannot
        tell."""
        work = work or self._slice_work
        ends = work(root)
        changed = self._apps_between(root, apps, *ends) if ends else set()
        return changed | {
            app_of(name) for name, repo in self._held_elsewhere(root).items()
            if repo and self._slice_changed(Path(repo), work)}

    @staticmethod
    def _slice_changed(repo: Path, work: Work) -> bool:
        """Whether the slice's work changed anything in `repo`, by what `work`
        says of it, True too where the driver cannot tell."""
        try:
            ends = work(repo)
            return bool(ends and loop_git.changed_names(repo, *ends))
        except (ValueError, Bailout):
            return True

    def _slice_work(self, root: Path) -> tuple[str, str] | None:
        """The commit before the slice's work in the repo at `root`, with
        origin's left out, and where that work stands now, None where no
        phase worked there. ValueError where a phase did whose commits are
        not on record, and where the record has a commit of the slice's behind
        that start: either way what is between the two may not be all of
        it."""
        here = Path(root).resolve()
        if any(where in (None, here) for where in self._unrecorded_work()):
            raise ValueError("a phase whose commits are not on record worked "
                             "there, or may have")
        bases = [at.base for at in slice_commits.made(self)
                 if at.root.resolve() == here]
        if not bases:
            return None
        start = self._slice_start(root)
        if start is None:
            raise ValueError("no commit before its work there is on record")
        fork = self.git("merge-base", "--octopus", start, *bases, root=root)
        if slice_commits.mine(self, root, self.git(
                "rev-list", f"{fork}..{start}", root=root).split()):
            raise ValueError(f"a commit of its own is behind {start[:12]}, "
                             "which the record has as the one before its work")
        return (self._past_origin(root, start),
                self.git("rev-parse", "HEAD", root=root))

    def _past_origin(self, root: Path, start: str) -> str:
        """`start`, the commit before the slice's work in the repo at `root`,
        or the commit of origin's that a phase's own branch merged on top of
        it, which `_slice_starts` does not follow. Not where origin has a
        commit of the slice's by then: none of origin's is without it."""
        base = self.state["bases"].get(str(root))
        taken = self._origin_merged(root, base, start) if base else None
        if taken is None or slice_commits.mine(self, root, self.git(
                "rev-list", f"{start}..{taken}", root=root).split()):
            return start
        return taken

    def _first_base(self, root: Path) -> str:
        """The commit that the first work of the slice's on record in the repo
        at `root` was made on, before origin was taken in. ValueError where
        there is none."""
        here = Path(root).resolve()
        for at in slice_commits.made(self):
            if at.root.resolve() == here:
                return at.base
        raise ValueError("no commit before its work there is on record")

    def _unrecorded_work(self) -> list[Path | None]:
        """The repos in which a phase worked whose commits are not on record,
        None for one that nobody can name: a merged phase with no range
        (`_landed`), one that the plan has as done and the run never merged,
        and a commit outside a Target that the driver cannot read."""
        phases = self.state["phases"]
        targets = [phases[pid].get("target") for pid in self._landed()[1]]
        try:
            planned, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            planned = []
        targets += [phase.target for phase in planned if phase.done
                    and phases.get(phase.id, {}).get("status") != "merged"]
        out: list[Path | None] = []
        for target in targets:
            try:
                out.append(self._resolve_target(target or "").git_root
                           .resolve())
            except ValueError:
                out.append(None)
        for ps in phases.values():
            if ps.get("status") != "merged":
                continue
            for entry in ps.get("outside_commits") or ():
                if not isinstance(self._reported_commit(entry), str):
                    continue
                at = Path(entry["repo"]).resolve() if _commit_entry(entry) \
                    else None
                out.append(at and (held_elsewhere.repo_of(at) or at))
        return out
