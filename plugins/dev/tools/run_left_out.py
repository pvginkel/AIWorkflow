#!/usr/bin/env python3
"""An app that the full test run left out: whether it still is, for the gates after that run;
what has it run after all; and that nothing takes it for green.

Which apps a run leaves out is run_sweep_apps.py's, and what of an app origin alone changed
run_sweep_merge.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

import kc_environment
import loop_git
from gate_commands import touched_components
from loop_errors import Bailout
from repo_apps import ROOT_APP, RepoApps, app_of


class LeftOut(NamedTuple):
    """An app that a gate after the full test run leaves out (`_still_left_out`)."""
    parts: list[str]        # its components that the gate would run
    origins: bool = False   # origin changed it since, and nothing else did


class RunLeftOut:
    """`RunLoop`'s apps that its full test run left out."""

    # -- the record ------------------------------------------------------------

    @staticmethod
    def _left_out_rows(sweep: dict, root: Path | str) -> list[dict]:
        """The apps of the repo at `root` that the full test run `sweep` left
        out, as its record has them (`_sweep_leaves_out`)."""
        here = Path(root).resolve()
        return [row for row in sweep.get("left_out") or ()
                if Path(row["repo"]).resolve() == here]

    @staticmethod
    def _left_out_by_repo(rows: Iterable[dict]) -> dict[str, list[str]]:
        """The apps of the `rows`, by their repo."""
        by_repo: dict[str, list[str]] = {}
        for row in rows:
            by_repo.setdefault(row["repo"], []).append(row["app"])
        return by_repo

    @staticmethod
    def _left_out_on(sweep: dict, root: Path | str) -> str:
        """The tree of the repo at `root` that the full test run `sweep` was
        on, which its left-out apps are held against. ValueError where its
        record has none."""
        was = (sweep.get("trees") or {}).get(str(Path(root).resolve()))
        if not was:
            raise ValueError(f"full test run r{sweep.get('run')} kept no tree "
                             "of it")
        return was

    @staticmethod
    def _apps_left_said(left: dict[str, LeftOut]) -> str:
        """The apps `left` out of a gate, as its closing line names them."""
        same = [app for app, out in left.items() if not out.origins]
        origins = [app for app, out in left.items() if out.origins]
        return "; ".join(filter(None, (
            f"left out, nothing changed since the full test run: "
            f"{', '.join(same)}" if same else "",
            f"left out, only origin changed them since the full test run: "
            f"{', '.join(origins)}" if origins else "")))

    def _ran_whole(self) -> bool:
        """Whether the full test run on record left no app out, and none as an
        earlier one had it, so that a dispatch may say that it is of every
        suite."""
        sweep = self.state.get("gate_sweep") or {}
        return not (sweep.get("left_out") or sweep.get("kept"))

    def _drop_sweep(self) -> None:
        """The full test run taken off the record, to be made again on a tree
        that did not move. Of a repo with several apps the next one still has
        to know which this one ran, so that is kept (`sweep_dropped`)."""
        sweep = self.state.get("gate_sweep") or {}
        if self.state.get("by_app") and (
                sweep.get("left_out") or sweep.get("kept") or any(
                    app_of(row["component"]) != ROOT_APP
                    for row in sweep.get("results") or ())):
            self.state["sweep_dropped"] = {
                key: sweep[key] for key in (
                    "run", "commits", "trees", "left_out", "kept",
                    "origin_since", "red_since") if key in sweep}
        self.state["gate_sweep"] = None

    def _sweep_before(self) -> dict:
        """The full test run that one made now follows: the one on record, or
        what is kept of one that was dropped. Empty for the first."""
        return (self.state.get("gate_sweep")
                or self.state.get("sweep_dropped") or {})

    # -- whether an app still is left out --------------------------------------

    def _apps_since(self, sweep: dict, root: Path, apps: RepoApps,
                    tree: str) -> set[str]:
        """The apps of the repo at `root` of which something changed between
        the full test run `sweep` and `tree`, text alone too. ValueError or a
        Bailout where git cannot say."""
        return self._apps_from(root, apps, self._left_out_on(sweep, root),
                               self._left_out_rows(sweep, root), tree)

    def _apps_from(self, root: Path, apps: RepoApps, was: str,
                   rows: Iterable[dict], tree: str) -> set[str]:
        """The apps of the repo at `root` of which something differs between
        the trees `was` and `tree`, and those of the left-out `rows` for which
        it does in another repo."""
        return self._apps_between(root, apps, was, tree) | {
            row["app"] for row in rows if self._held_moved(row)}

    def _held_moved(self, row: dict,
                    among: Collection[str] | None = None) -> bool:
        """Whether a repo that holds the files of a component of the left-out
        app `row`, one of `among` where that is given, has another tree than
        it had, or one git cannot read."""
        return any(tree is None or self._tree_now(Path(repo)) != tree
                   for repo, tree in (row.get("held") or {}).items()
                   if among is None or repo in among)

    def _still_left_out(self, root: Path, components: dict[str, Path],
                        tree: str | None) -> dict[str, LeftOut]:
        """What a gate after the full test run leaves out of the repo at
        `root`, on `tree`, each app with its components: an app that run left
        out, while nothing of it changed since, or nothing but what origin
        brought where the project says what its apps use, with no change of the
        slice's in that (`_left_out_but_for_origin`). After any other change of
        it none of its components has a green to stand on, and all of them run.
        One that runs from the repo's root is a gate's all the same for a file
        that is no app's, and runs by itself then (`touched_components`)."""
        sweep = self.state.get("gate_sweep") or {}
        rows = self._left_out_rows(sweep, root)
        if not rows or tree is None:
            return {}
        apps = RepoApps(components, root)
        try:
            was, stood, mine = self._left_out_but_for_origin(sweep, root, apps)
            changed = mine | self._apps_from(root, apps, was, stood, tree)
            origins = (set() if was == self._left_out_on(sweep, root)
                       and stood == rows
                       else self._apps_since(sweep, root, apps, tree))
            touched, _ = touched_components(
                components, apps.root,
                "\n".join(loop_git.changed_names(apps.root, was, tree)), "",
                owned=self._component_paths_owned(
                    "[gate]", apps.root, apps.dirs, was, tree))
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[gate] {apps.root.name}: no app is left out, since "
                     "the driver cannot tell what changed since the full test "
                     f"run: {why}")
            return {}
        out = {row["app"]: LeftOut(
                   [name for name in apps.parts.get(row["app"], ())
                    if name not in touched], row["app"] in origins)
               for row in rows if row["app"] not in changed}
        return {app: left for app, left in out.items() if left.parts}

    def _gate_leaves_out(self, root: Path, components: Collection[str],
                         left: dict[str, LeftOut], log_file) -> list[str]:
        """The `components` that a gate in the repo at `root` runs, without
        those of the apps `left` out, each of which has a line in the gate's
        log."""
        sweep = self.state.get("gate_sweep") or {}
        run = (sweep.get("since") or {}).get(str(Path(root).resolve()),
                                             sweep.get("run"))
        for app, (names, origins) in left.items():
            log_file.write(f"{app} → left out, no green: full test run r{run} "
                           "did not run it, and "
                           + ("only origin changed it" if origins
                              else "nothing of it changed")
                           + f" since ({', '.join(names)})\n")
        out = {name for names, _ in left.values() for name in names}
        return [name for name in components if name not in out]

    def _gate_ran_since(self, root: Path) -> list[str]:
        """The apps of the repo at `root` that the full test run on record left
        out and that a gate after it runs whole by now, for what changed of
        them since (`_still_left_out`). Where the driver cannot tell they are
        all that it left out, as such a gate then has them."""
        sweep = self.state.get("gate_sweep") or {}
        rows = self._left_out_rows(sweep, root)
        if not rows:
            return []
        apps = RepoApps(kc_environment.load_project_dirs(root), root)
        try:
            was, stood, mine = self._left_out_but_for_origin(sweep, root, apps)
            changed = mine | self._apps_from(root, apps, was, stood, "HEAD")
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[acceptance] {apps.root.name}: every app that the full "
                     "test run left out counts as run by a gate since, since "
                     f"the driver cannot tell what changed there: {why}")
            return [row["app"] for row in rows]
        return [row["app"] for row in rows if row["app"] in changed]

    # -- never a green ---------------------------------------------------------

    def _was_left_out(self, root: Path | str, component: str | None) -> bool:
        """Whether the full test run on record left out the app that
        `component` of the repo at `root` is of."""
        return component is not None and any(
            row["app"] == app_of(component) for row in self._left_out_rows(
                self.state.get("gate_sweep") or {}, root))

    def _greens_since(self, repo: str, component: str | None,
                      rows: Iterable[dict]) -> list[dict]:
        """Those of the greens `rows`, `component`'s, that a gate after the
        full test run may go by: all of them, but where that run left its app
        out those that a gate had since. One from before it says nothing of
        why the app was left out, and nobody looked at it then."""
        if not self._was_left_out(repo, component):
            return list(rows)
        sweep = self.state["gate_sweep"]
        since = (sweep.get("since") or {}).get(repo, sweep["run"])
        return [g for g in rows if (g.get("sweep") or 0) >= since]

    # -- what has one run after all --------------------------------------------

    def _asked_since(self) -> set[str]:
        """The repos in which the full test run on record left out an app that
        the plan names by now: it is owed again there."""
        out = (self.state.get("gate_sweep") or {}).get("left_out")
        named = {(each.root.resolve(), each.app)
                 for each in self._named_apps()} if out else ()
        return {row["repo"] for row in out or ()
                if (Path(row["repo"]).resolve(), row["app"]) in named}

    def _only_in(self, targets: Sequence[Path], only: Collection[str] | None,
                 again: Collection[str] = ()) -> set[str] | None:
        """The repos in which a full test run is made again for the commits
        in those of `only`: they, and each in which an app was left out that
        one of them changed since, by holding the files of a component. That
        app runs whole, on the repo as it stands, and so does one that a merge
        left as it was and that has files in one of them. Of a repo in `again`,
        what runs is known already (`_apps_again`), and the run is made
        there."""
        if only is None:
            return None
        sweep = self.state.get("gate_sweep") or {}
        return {*only, *again} | {
            str(root) for root in targets if str(root) not in again and (
                any(self._held_moved(row, only)
                    for row in self._left_out_rows(sweep, root))
                or any(set(row["commits"]) & set(only)
                       for row in self._kept_rows(sweep, root)))}

    def _whole_apps(self, root: Path, names: set[str]) -> set[str]:
        """The components `names` of the repo at `root`, with every other one
        of an app of theirs that the full test run left out: such an app is
        run whole."""
        out = {app_of(name) for name in names
               if self._was_left_out(root, name)}
        return names | {name for name in (
            kc_environment.load_project_dirs(root) if out else ())
            if app_of(name) in out}
