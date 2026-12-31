#!/usr/bin/env python3
"""What origin's commits leave to be tested again, in a repo whose project says what each of its
apps uses (app_changes.py): of a full test run made again there, which apps run and which one
stays as an earlier run left it (`kept` in state.json's `gate_sweep`); and of a gate after it, what
of an app is the slice's own change, with what origin brought laid on the tree it is held against.

Nothing here takes an app that was left as it was for tested on the merged tree. In any other repo,
and where the driver cannot tell, run_sweep_apps.py and run_left_out.py go on as they do without
this.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import tempfile
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import app_changes
import kc_environment
import loop_git
import slice_commits
from close_out_text import _join
from gate_commands import gate_cmd_key
from kc_environment import MANIFEST_REL
from loop_errors import Bailout
from repo_apps import RepoApps, app_of


@dataclass
class AppsAgain:
    """What a full test run made again does with each app of one repo."""
    runs: dict[str, str]        # an app that runs: why, in words for the log
    # the record of each that stays as an earlier run left it (`_stood`)
    kept: list[dict] = field(default_factory=list)
    out: list[str] = field(default_factory=list)    # the apps left out


@dataclass
class RepoAgain:
    """One repo as such a run finds it, for `_app_again` to go by."""
    root: Path
    apps: RepoApps
    before: dict        # the record of the run before (`_sweep_before`)
    tree: str           # what stands there now
    # made for origin's commits alone, and otherwise as today's runs are
    origin: bool
    # whether it is made in this repo, and not only in one that holds files of
    # a component listed here
    here: bool
    # the apps the run before had, each with its record and the trees that
    # record goes by, origin's commits since laid on them
    stood: dict[str, tuple[dict, dict[str, str]]] = field(default_factory=dict)
    uses: dict = field(default_factory=dict)        # app_changes.libraries


class RunSweepMerge:
    """What `RunLoop` tests again for origin's commits."""

    # -- the record ------------------------------------------------------------

    @staticmethod
    def _kept_rows(sweep: dict, root: Path | str) -> list[dict]:
        """The apps of the repo at `root` that a merge left as an earlier run
        had them, as the record of the full test run `sweep` has them."""
        here = Path(root).resolve()
        return [row for row in sweep.get("kept") or ()
                if Path(row["repo"]).resolve() == here]

    def _kept_row(self, root: Path | str, component: str | None
                  ) -> dict | None:
        """That record of `component`'s app, None where the run on record ran
        the app or left it out."""
        return next((row for row in self._kept_rows(
            self.state.get("gate_sweep") or {}, root)
            if component is not None and row["app"] == app_of(component)),
            None)

    @staticmethod
    def _rows_on_record(sweep: dict) -> list[tuple[list[dict], dict | None]]:
        """Every row of the full test run `sweep`, with the commits it ran on:
        its own, then those of each app left as it was."""
        return [(sweep.get("results") or [], sweep.get("commits")),
                *((row["results"], row["commits"])
                  for row in sweep.get("kept") or ())]

    def _open_rows(self, rows: list[dict], commits: dict | None) -> bool:
        """Whether one of these rows has a run owed to it wherever it stands:
        a red that no ruling accepts and nobody noted, or a waiver that was
        withdrawn."""
        return any(outcome == "red" or (outcome == "waived" and ruling is None)
                   for outcome, ruling in self._ruled_rows(rows, commits))

    def _kept_open(self, sweep: dict) -> bool:
        """Whether an app left as it was has such a row by now: it is of a tree
        that is gone, so the suite runs before anything is done about it."""
        return any(self._open_rows(row["results"], row["commits"])
                   for row in sweep.get("kept") or ())

    @staticmethod
    def _kept_said(rows: Iterable[dict], named: bool = False) -> str:
        """The apps `rows` left as they were, as the log and the history have
        them, `named` with their repo."""
        return "not tested on the merged tree: " + ", ".join(
            (f"{Path(row['repo']).name}'s " if named else "")
            + f"{row['app']} (its results are full test run r{row['run']}'s, "
            f"on {row['commits'][row['repo']][:12]})" for row in rows)

    @staticmethod
    def _gate_kept_said(kept: dict[str, str]) -> str:
        """The commands of a gate that are not run and whose results are from
        before a merge, `kept`, each to its run: as its closing line names
        them."""
        by_run: dict[str, list[str]] = {}
        for cmd, run in kept.items():
            component, verb = gate_cmd_key(cmd.split())
            by_run.setdefault(run, []).append(f"{component} {verb}")
        return ("not run, and not tested on the merged tree, the last result "
                "from before it: " + "; ".join(
                    f"{', '.join(names)} ({run})"
                    for run, names in by_run.items()))

    @staticmethod
    def _kept_by_repo(rows: Iterable[dict]) -> dict[str, dict[str, dict]]:
        """The apps `rows` by their repo, each with the run and the commit its
        results are of: the history row's."""
        by_repo: dict[str, dict[str, dict]] = {}
        for row in rows:
            by_repo.setdefault(row["repo"], {})[row["app"]] = {
                "run": row["run"], "commit": row["commits"][row["repo"]]}
        return by_repo

    # -- the run made again ----------------------------------------------------

    def _apps_again(self, targets: Sequence[Path],
                    only: Collection[str] | None, origin: bool
                    ) -> dict[str, AppsAgain]:
        """What a full test run made again, in the repos `only` (None: in every
        one), does with the apps of each of `targets` whose project says what
        they use, and into which commits of origin's came or in which a merge
        had left an app as it was. It is made for origin's commits alone where
        `origin`. Of one that is not in here, `_apps_to_run` and `_only_in`
        say."""
        out = {}
        for root in targets:
            holders = {repo for repo in self._held_elsewhere(root).values()
                       if repo}
            here = only is None or str(root) in only
            if (here or holders.intersection(only)) \
                    and self._known_before(root):
                again = self._again_in(root, origin, here)
                if again is not None:
                    out[str(root)] = again
        return out

    def _known_before(self, root: Path) -> bool:
        """Whether the run before took in the repo at `root`, or origin's
        commits came into it since."""
        before = self._sweep_before()
        return str(root) in (before.get("commits") or {}) \
            or str(root) in (before.get("origin_since") or ())

    def _again_in(self, root: Path, origin: bool, here: bool
                  ) -> AppsAgain | None:
        """`_apps_again` for the repo at `root`, None where it is not a case of
        it. A repo of one app and a project that names no command are none, and
        nothing says so. Where the answer cannot be had, or the driver cannot
        tell what origin brought, the log does."""
        if not app_changes.says(root):
            return None
        apps = RepoApps(kc_environment.load_project_dirs(root), root)
        if not apps.several:
            return None
        said = (f"[full test run] {Path(root).name}: no app is spared a run "
                "for origin's commits, since ")
        try:
            at = self._as_it_stands(root, apps, origin, here)
            if at is None:
                return None
            if not self.state.get("by_app"):
                self.log(f"{said}the run began on a plugin that left no app out "
                         "of its full test run")
                return None
            at.uses = app_changes.libraries(root)
            if at.uses is None:
                return None
            again = self._each_app(at)
        except app_changes.NoAnswer as e:
            self.log(f"{said}nobody can tell what its apps use: {e}")
            return None
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"{said}the driver cannot tell what origin brought from "
                     f"what the slice changed: {why}")
            return None
        self.log(f"[full test run] {Path(root).name}: " + "; ".join(filter(
            None, (
                ", ".join(f"{app} runs ({why})"
                          for app, why in again.runs.items()),
                self._kept_said(again.kept) if again.kept else "",
                f"left out: {', '.join(again.out)}, nothing of which the slice "
                "changed" if again.out else ""))))
        return again

    def _as_it_stands(self, root: Path, apps: RepoApps, origin: bool,
                      here: bool) -> RepoAgain | None:
        """What `_each_app` goes by in the repo at `root`, None where origin
        brought nothing since the run before and no merge had left an app of it
        as it was: that run is made again as any."""
        before, tree = self._sweep_before(), self._tree_now(root)
        if tree is None:
            raise ValueError("git cannot read its tree")
        at = RepoAgain(root, apps, before, tree, origin, here)
        if str(root) not in (before.get("commits") or {}):
            return at
        kept = self._kept_rows(before, root)
        for row in (*self._stood(before, root), *kept):
            at.stood[row["app"]] = row, {
                repo: self._with_origin(repo, commit, self._stood_on(row, repo))
                for repo, commit in row["commits"].items()}
        was = self._left_out_on(before, root)
        came = self._left_out_laid(before, root) != (
            was, self._left_out_rows(before, root)) or any(
            laid[repo] != self._stood_on(row, repo)
            for row, laid in at.stood.values() for repo in laid)
        return at if came or kept else None

    def _stood(self, before: dict, root: Path) -> list[dict]:
        """Each app of the repo at `root` that the full test run `before` has
        rows of, as the record of one that a merge leaves as it was: its
        `components`, the `run` and the `commits` its rows are of, the repo's
        and that of each other one that holds the files of a component, the
        repo's `tree` then, and those rows as `results`. ValueError where the
        record has not got all that."""
        key, rows = str(root), {}
        for row in before.get("results") or ():
            if row["repo"] == key:
                rows.setdefault(app_of(row["component"]), []).append(row)
        tree = self._left_out_on(before, root) if rows else None
        run = (before.get("since") or {}).get(str(Path(root).resolve()),
                                              before["run"])
        out = []
        for app, own in rows.items():
            repos = dict.fromkeys(
                [key, *(row["held"] for row in own if row.get("held"))])
            missing = [repo for repo in repos if repo not in before["commits"]]
            if missing:
                raise ValueError(f"full test run r{run} kept no commit of "
                                 f"{Path(missing[0]).name}")
            out.append({
                "repo": key, "app": app,
                "components": list(dict.fromkeys(
                    row["component"] for row in own)),
                "run": run,
                "commits": {repo: before["commits"][repo] for repo in repos},
                "tree": tree, "results": own})
        return out

    def _stood_on(self, row: dict, repo: str) -> str:
        """The tree of `repo` that the rows of the app `row` ran on."""
        return row["tree"] if repo == row["repo"] else self.git(
            "rev-parse", f"{row['commits'][repo]}^{{tree}}", root=Path(repo))

    def _each_app(self, at: RepoAgain) -> AppsAgain:
        """Each app of the repo, in manifest order: it runs, stays as it was, or
        is left out. An app that the run before had stays unless there is a
        reason to run it (`_why_had`), and any other is left out unless there is
        one (`_why_others`)."""
        why = {app: self._why_had(at, app) for app in at.stood
               if app in at.apps.parts}
        why |= {app: reason for app, reason in self._why_others(at).items()
                if app not in why}
        for red in at.before.get("red_since") or ():
            if red["repo"] == str(at.root):
                app = app_of(gate_cmd_key(red["cmd"].split())[0])
                why[app] = why.get(app) or "red under the wrap-up's gate"
        again = AppsAgain({app: why[app] for app in at.apps.parts
                           if why.get(app)})
        for app in at.apps.parts:
            if app in again.runs:
                continue
            if app in at.stood:
                again.kept.append(at.stood[app][0])
            else:
                again.out.append(app)
        return again

    def _why_had(self, at: RepoAgain, app: str) -> str | None:
        """Why an app that the run before had, or had left as it was, runs now;
        None where it stays as it is. It is held against the trees its own rows
        ran on, so that nothing of an earlier merge is passed over. A run that
        is not made for origin's commits alone has every app that the run
        before ran, and one that was left as it was then once anything of it, or
        that it uses, changed since."""
        row, laid = at.stood[app]
        ran = f"full test run r{row['run']}"
        if set(row["components"]) != set(at.apps.parts[app]):
            return f"its components are not those that {ran} had"
        if self._open_rows(row["results"], row["commits"]):
            return f"{ran} has a red or a waiver of it that no ruling covers"
        stays = row in self._kept_rows(at.before, at.root)
        if not (at.origin or stays) and at.here:
            return f"in {ran} too"
        held = [Path(repo).name for repo, tree in laid.items()
                if repo != row["repo"] and tree != self._stood_on(row, repo)]
        why = (f"{_join(held)} changed, which holds files of it" if held
               else self._touched(at, row["tree"], laid[row["repo"]], app))
        if why:
            return f"origin's commits since {ran}: {why}"
        if at.origin:
            return None
        last = at.before["commits"]
        moved = [Path(repo).name for repo in laid if repo != row["repo"]
                 and self._tree_now(Path(repo)) != self.git(
                     "rev-parse", f"{last.get(repo, row['commits'][repo])}"
                     "^{tree}", root=Path(repo))]
        why = (f"{_join(moved)} changed, which holds files of it" if moved
               else self._touched(at, self._left_out_on(at.before, at.root),
                                  at.tree, app) if stays else None)
        return why and f"since full test run r{at.before['run']}: {why}"

    @staticmethod
    def _touched(at: RepoAgain, old: str, new: str, app: str) -> str | None:
        """Why the change between the trees `old` and `new` touches `app`, by
        its own files and by what the project says it uses."""
        return app_changes.touched(at.apps, old, new, at.uses).get(app)

    def _why_others(self, at: RepoAgain) -> dict[str, str]:
        """Why an app runs that the run before left out, or that nobody had
        run: it holds a change of the slice's, also one that origin moved there
        since (`_slices_own`), something changed it since that is not origin's,
        the slice added it, or the plan names it. A run that was dropped has no
        rows any more, and what it did not leave out it had."""
        before, root = at.before, at.root
        ran = f"full test run r{before.get('run')}"
        out = {row["app"] for row in self._left_out_rows(before, root)}
        why = dict.fromkeys(
            self._apps_slice_changed(root, at.apps, self._slices_own),
            "changed by the slice")
        if str(root) in (before.get("commits") or {}):
            was, rows = self._left_out_laid(before, root)
            why |= dict.fromkeys(
                self._apps_from(root, at.apps, was, rows, at.tree),
                f"changed since {ran}, and not by origin alone")
            new, said = set(at.apps.parts) - out - at.stood.keys(), "in {} too"
            if "results" in before:
                new -= self._origins_apps(before, root, at.apps, new, at.tree)
                said = "it came after {}, and not by origin alone"
            why = dict.fromkeys(new, said.format(ran)) | why
        for named in self._named_apps():
            if named.root.resolve() == at.apps.root:
                why.setdefault(named.app, "named by the plan")
        return why

    def _again_or_out(self, sweep, root: Path, components: dict[str, Path],
                      tree: str | None) -> set[str]:
        """The apps of the repo at `root` that `sweep`, a full test run over
        `tree`, does not run, each on its record: left out, or left as it
        was."""
        again = sweep.again.get(str(root))
        if again is None:
            out = self._sweep_leaves_out(root, components, tree)
        else:
            apps = RepoApps(components, root)
            out = [self._left_out_row(root, app, apps) for app in again.out]
            sweep.kept += again.kept
        kept = again.kept if again else []
        sweep.left_out += out
        sweep.fresh.update(repo for row in out for repo in
                           row.get("held") or ())
        sweep.fresh.update(repo for row in kept for repo in row["commits"]
                           if repo != row["repo"])
        return {row["app"] for row in (*out, *kept)}

    # -- what is the slice's own -----------------------------------------------

    def _with_origin(self, repo: Path | str, was: str, tree: str,
                     now: str = "HEAD") -> str:
        """`tree`, which stood in `repo` at its commit `was`, with all that
        origin brought up to `now` laid on it (`slice_commits.brought`): what
        still differs from what stands there is no change of origin's.
        ValueError where git cannot say."""
        root = Path(repo)
        try:
            now = self.git("rev-parse", now, root=root)
            if now == was:
                return tree
            for old, new in slice_commits.brought(self, root, was, now):
                tree = loop_git.laid(root, old, new, tree)
        except Bailout as e:
            raise ValueError(e.details) from None
        return tree

    def _slices_own(self, root: Path) -> tuple[str, str] | None:
        """`_slice_work` in the repo at `root`, with what origin brought since
        laid on the tree before that work. What differs between the two is the
        slice's own then, in the file that holds it by now: neither what a
        session took in of origin's, which moves no start of the slice's, nor
        what others pushed on top of the slice's commits."""
        work = self._slice_work(root)
        if work is None:
            return None
        start, now = work
        return self._with_origin(root, start, self.git(
            "rev-parse", f"{start}^{{tree}}", root=root), now), now

    def _origins_apps(self, sweep: dict, root: Path, apps: RepoApps,
                      new: Collection[str], tree: str) -> set[str]:
        """Those of the apps `new` of the repo at `root`, which came after the
        full test run `sweep`, that origin alone brought up to `tree`: listed by
        the manifest as origin's commits leave it on that run's tree, with no
        file that anybody else changed since, and with no change of the slice's
        from before that run. Where the driver cannot tell, none, which the log
        says."""
        if not new:
            return set()
        try:
            was = self._left_out_on(sweep, root)
            laid = self._with_origin(root, sweep["commits"][str(root)], was)
            if laid == was:
                return set()
            return (set(new) & self._apps_listed_on(root, laid)) \
                - self._apps_between(root, apps, laid, tree) \
                - self._apps_slice_changed(root, apps, self._slices_own)
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[apps] {Path(root).name}: every app that came after "
                     f"full test run r{sweep['run']} counts as the slice's, "
                     "since the driver cannot tell what origin brought: "
                     f"{why}")
            return set()

    @staticmethod
    def _apps_listed_on(root: Path, tree: str) -> set[str]:
        """The apps of the repo at `root` by its manifest on `tree`, which is
        checked out nowhere: kc needs that one file to list them. ValueError or
        a Bailout where there is none, or kc cannot read it."""
        with tempfile.TemporaryDirectory(prefix="manifest-") as tmp:
            at = Path(tmp) / Path(root).name
            (at / MANIFEST_REL).parent.mkdir(parents=True)
            (at / MANIFEST_REL).write_bytes(loop_git._git_bytes(
                root, "show", f"{tree}:{MANIFEST_REL}"))
            return set(map(app_of, kc_environment.load_project_dirs(at)))

    def _left_out_laid(self, sweep: dict, root: Path) -> tuple[str, list[dict]]:
        """The tree on which the full test run `sweep` left out apps of the repo
        at `root`, and their records, with what origin brought since laid on
        that tree and on those of the other repos that hold files of one."""
        commits = sweep["commits"]
        return self._with_origin(
            root, commits[str(root)], self._left_out_on(sweep, root)), [
            {**row, "held": {
                repo: self._with_origin(repo, commits[repo], tree)
                if repo in commits else tree
                for repo, tree in row["held"].items()}} if row.get("held")
            else row for row in self._left_out_rows(sweep, root)]

    def _left_out_but_for_origin(self, sweep: dict, root: Path, apps: RepoApps
                                 ) -> tuple[str, list[dict], set[str]]:
        """What a gate after the full test run `sweep` holds the apps that it
        left out of the repo at `root` against: that run's tree and their
        records, and in a repo whose project says what its apps use
        `_left_out_laid`'s, so that an app which origin alone changed is none
        that changed. With them, there, the apps that hold a change of the
        slice's (`_slices_own`), which are none of those. A project's answer
        that cannot be had spares none, and the log says so."""
        plain = (self._left_out_on(sweep, root),
                 self._left_out_rows(sweep, root))
        if not app_changes.says(root):
            return *plain, set()
        said = (f"[gate] {Path(root).name}: an app that origin changed since "
                "the full test run is not left out, since ")
        try:
            laid = self._left_out_laid(sweep, root)
            if laid != plain and app_changes.libraries(root) is not None:
                return *laid, self._apps_slice_changed(root, apps,
                                                       self._slices_own)
        except app_changes.NoAnswer as e:
            self.log(f"{said}nobody can tell what its apps use: {e}")
        except (ValueError, Bailout) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"{said}the driver cannot tell what origin brought: {why}")
        return *plain, set()

    def _before_merge(self, root: Path | str, component: str | None, tree: str,
                      found: dict | None) -> dict | None:
        """What a gate after the full test run `found` standing for a command
        of `component` on `tree`. Where a merge left the component's app as it
        was and that result is from before, it is marked so (`before`): the
        command is not run for it, and nobody has it for green on the merged
        tree."""
        kept = self._kept_row(root, component)
        if found is None or kept is None or found["tree"] == tree \
                or not self._older_than_run(root, found):
            return found
        return {**found, "before": True, "why": (
            "which was before the merge: not tested on the merged tree, where "
            "origin brought nothing that its app goes by, and the slice "
            "changed nothing of it since")}

    def _older_than_run(self, root: Path | str, green: dict) -> bool:
        """Whether `green` is from before the full test run on record had the
        repo at `root` in hand last."""
        sweep = self.state["gate_sweep"]
        return (green.get("sweep") or 0) < (sweep.get("since") or {}).get(
            str(Path(root).resolve()), sweep["run"])

    def _green_with_origin(self, repo: str, component: str, tree: str,
                           green: dict) -> str:
        """What a gate after the full test run holds `component`'s files
        against where its `green` stands on `tree`: that tree, and of an app
        that a merge left as it was, with what origin brought up to the run that
        left it so. What came in was held against the app there, and what comes
        in later is a change to the gate as any."""
        kept = self._kept_row(repo, component)
        if kept is None or not self._older_than_run(repo, green):
            return tree
        key = kept["repo"]
        between = (key, kept["commits"][key],
                   self.state["gate_sweep"]["commits"][key], tree)
        if between not in self._laid_on:
            was, now = between[1:3]
            try:
                self._laid_on[between] = self._with_origin(key, was, tree, now)
            except ValueError:
                return tree
        return self._laid_on[between]

    def _moved_since_it_ran(self, root: Path, component: str,
                            heads: dict[str, str]) -> list[str]:
        """The repos of `heads` that stood elsewhere as the full test run on
        record was made, or, for a component of an app that a merge left as it
        was, as the last run of that was."""
        moved = self._moved_since_sweep(heads)
        kept = self._kept_row(root, component)
        return moved if kept is None else list(dict.fromkeys([
            *moved, *(repo for repo, sha in kept["commits"].items()
                      if heads.get(repo) != sha)]))
