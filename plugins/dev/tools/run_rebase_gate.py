#!/usr/bin/env python3
"""The gate that a push rests on after a rebase that Acceptance's session made itself, as its
dispatch has it where the pushes are its own: for each repo the command that names it
(rebase_gate.py), with the slice's apps there, those that only a gate ran, and what tested each of
them last.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import shlex
from pathlib import Path

import delivery_repos
import delivery_told
import kc_environment
from close_out_text import _join
from kc_environment import MANIFEST_REL
from loop_errors import Bailout
from plugin_install import TOOLS_DIR
from repo_apps import ROOT_APP, RepoApps, app_of
from tail_prompts import REBASE_GATE_BLOCK, REBASE_GATE_ROW, REBASE_GATE_TESTED


class RunRebaseGate:
    """What `RunLoop` has Acceptance's session gate after a rebase."""

    def _rebase_gate_block(self) -> str:
        """The dispatch's `{rebase_block}`: a row for each repo of the run that
        the plan does not hold, one with nothing to push yet too, since the
        session may commit there. Empty where the plan holds them all."""
        ran = {root: self._only_gates_ran(root)
               for root, _ in self._touched_roots()}
        without = self._without_the_slice()
        rows = [REBASE_GATE_ROW.format(
                    root=root,
                    command=self._rebase_gate_command(root, ran, without),
                    tested=self._tested_last(root, ran[root]))
                for root, _ in delivery_repos._repos(self)]
        return (REBASE_GATE_BLOCK.format(rows="\n".join(rows)) if rows
                else "")

    def _rebase_gate_command(self, root: Path, ran: dict[Path, list[str]],
                             without: list[str]) -> str:
        """The command for the repo at `root`, ready but for the head before
        the rebase. Beside it stand the run's other repos that list a component
        whose files `root` holds, each with those of the slice's apps there
        that have one. `ran` is, by its repo, each app that a gate ran and the
        full test run did not (`_only_gates_ran`): it has those of `root` and
        of the repos beside it. `without` is `_without_the_slice`'s, whole: an
        app that comes in with the rebase can have its files in any of these
        repos."""
        beside, by_gate = [], [(root, ran[root])]
        for other, _ in self._touched_roots():
            its = {app_of(name) for name, repo in
                   self._held_elsewhere(other).items()
                   if repo and Path(repo).resolve() == root.resolve()}
            if its and other != root:
                beside += ["--beside", str(other), *(
                    name for name in self._slices_components(other)
                    if app_of(name) in its)]
                by_gate.append((other, [app for app in ran[other]
                                        if app in its]))
        mine = list(self._slices_components(root))
        return " ".join(filter(None, (
            shlex.join(["python3", str(TOOLS_DIR / "rebase_gate.py"),
                        str(root)]),
            "--before <the head before the rebase>",
            shlex.join([*(["--slice", *mine] if mine else []), *beside, *(
                word for repo, apps in by_gate if apps
                for word in ("--gate-ran", str(repo), *apps)), *without]))))

    def _without_the_slice(self) -> list[str]:
        """What the command tells by where the slice's change is after the
        rebase: for each repo of the run that it changed, the tree that would
        stand there now but for that, and the head (`_slices_own`). Where the
        driver cannot tell, which the log says, the command goes by what is not
        on origin yet."""
        out: list[str] = []
        for root, _ in self._touched_roots():
            try:
                own = self._slices_own(root)
            except (ValueError, Bailout) as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[acceptance] {Path(root).name}: an app that others "
                         "move a change of the slice's into is named after a "
                         "rebase of the session's only where the change is not "
                         "on origin before it, since the driver cannot tell "
                         f"what the slice changed there: {why}")
                continue
            if own:
                out += ["--without", str(root), *own]
        return out

    def _slices_components(self, root: Path) -> dict[str, int | None]:
        """Each component of the slice's apps in the repo at `root`, with the
        full test run that ran it last. They are the apps that this run is of,
        one that a merge left as it was among them, and none that it left out
        or that came after it. Where it never took the repo in, with None for a
        run, they are those that the slice changed there and those that the
        plan names, or every one where the driver cannot tell what it
        changed."""
        sweep = self.state["gate_sweep"]
        had = self._components_had(sweep, root)
        if had or self._left_out_rows(sweep, root):
            return had
        if not (root / MANIFEST_REL).is_file():
            return {}
        apps = RepoApps(kc_environment.load_project_dirs(root), root)
        mine = self._apps_of_the_slice(root, apps)
        return {name: None for name in apps.dirs if app_of(name) in mine}

    def _components_had(self, sweep: dict, root: Path) -> dict[str, int]:
        """Each component of the repo at `root` that the full test run `sweep`
        has results of, its own or an earlier run's, with the run that they are
        of."""
        run = (sweep.get("since") or {}).get(str(Path(root).resolve()),
                                             sweep["run"])
        had = {row["component"]: run for row in sweep["results"]
               if row["repo"] == str(root)}
        return had | {name: row["run"] for row in self._kept_rows(sweep, root)
                      for name in row["components"]}

    def _apps_of_the_slice(self, root: Path, apps: RepoApps) -> set[str]:
        """The apps of the repo at `root` that the slice changed and those
        that its plan names: all of them where the driver cannot tell, which
        the log says, and in a run that began before an app could be left
        out."""
        if not (apps.several and self.state.get("by_app")):
            return set(apps.parts)
        try:
            changed = self._apps_slice_changed(root, apps)
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[acceptance] {Path(root).name}: every app counts as "
                     "the slice's for a rebase of the session's, since the "
                     f"driver cannot tell what it changed there: {why}")
            return set(apps.parts)
        return changed | {named.app for named in self._named_apps()
                          if named.root.resolve() == apps.root}

    # -- the apps that only a gate ran -----------------------------------------

    def _only_gates_ran(self, root: Path) -> list[str]:
        """The apps of the repo at `root` that the full test run on record did
        not run and that a gate after it did: those that it left out
        (`_gate_ran_since`), then those that came after it (`_added_since`)."""
        if not (root / MANIFEST_REL).is_file():
            return []
        return [*self._gate_ran_since(root), *self._added_since(root)]

    def _added_since(self, root: Path) -> list[str]:
        """The apps of the repo at `root` that came after the full test run on
        record, which neither ran nor left out one of them, but for those that
        origin alone brought (`_origins_apps`). A gate that meets such an app
        has no green of it, and runs it whole. None where that run never took
        the repo in: what the slice has there is `_slices_components`'s."""
        sweep = self.state["gate_sweep"]
        known = {*map(app_of, self._components_had(sweep, root)),
                 *(row["app"] for row in self._left_out_rows(sweep, root))}
        if not known:
            return []
        apps = RepoApps(kc_environment.load_project_dirs(root), root)
        new = [app for app in apps.parts if app not in known]
        origins = self._origins_apps(sweep, root, apps, new, "HEAD")
        return [app for app in new if app not in origins]

    def _tested_last(self, root: Path, ran: list[str]) -> str:
        """The run that tested each of the slice's apps in the repo at `root`
        last, and each of `ran` (`_only_gates_ran`), for what the session
        writes of one that is not tested on what it pushes. Empty in a repo of
        one app, where none is told of."""
        by_run: dict[int | None, list[str]] = {}
        for name, run in self._slices_components(root).items():
            by_run.setdefault(run, []).append(app_of(name))
        if not ran and not any(app != ROOT_APP for apps in by_run.values()
                               for app in apps):
            return ""
        gate = delivery_told._last_gates(self).get(str(root))
        log = delivery_told._gate_log(self, gate) if gate else None
        said = [f"{', '.join(dict.fromkeys(apps))} in "
                + (f"full test run r{run}" if run is not None else
                   "the driver's gate before the push"
                   + (f", {log}" if log else ""))
                for run, apps in by_run.items()]
        if ran:
            said.append(f"{', '.join(ran)} in a gate of the driver's after the "
                        "full test run"
                        + (", which the log of the one before the push names, "
                           f"{log}" if log else ""))
        return REBASE_GATE_TESTED.format(runs=_join(said))
