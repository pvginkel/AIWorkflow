#!/usr/bin/env python3
"""What a gate takes in: the components that the phase's diff touches, and those a root with
no tests or no lint hands them to; the changed paths and the named tests of a gate that runs a
selection; the lints that a ruling accepts; and whether it owes the spec check or the migration
check.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Iterable
from pathlib import Path

import kc_environment
import loop_git
import project_config
from gate_commands import (
    ROOT_COMPONENT,
    ResolvedTarget,
    migration_check_argv,
    owned_files,
    spec_check_argv,
    touched_components,
)
from loop_git import glob_pathspecs
from plan_rulings import Ruling
from repo_apps import ROOT_APP, RepoApps


class RunGateScope:
    """What `RunLoop`'s gates cover."""

    @staticmethod
    def _apps_of(target: ResolvedTarget) -> RepoApps:
        """The apps of the repo that lists a component Target, by kc's list in
        the tree its gate runs on."""
        return RepoApps(kc_environment.load_project_dirs(target.gate_cwd),
                        target.work_root)

    def _handed_on(self, phase_id: str, target: ResolvedTarget,
                   what: str) -> list[str]:
        """The components that a `Target: root` which declares no `what`,
        "tests" or "lint", hands them to: the root app's others, in manifest
        order, which in a repo of one app are all that kc lists beside root.
        Empty where root is the only one."""
        apps = self._apps_of(target)
        others = [name for name in apps.parts.get(ROOT_APP, ())
                  if name != target.name]
        if others:
            whose = ("those of the root app's other components"
                     if apps.several else "every component's")
            self.log(f"[P{phase_id}] root declares no {what}, so the gate runs "
                     f"{whose}, each a command of its own: "
                     + ", ".join(others))
        return others

    def _lint_accepts(self) -> list[tuple[Ruling, ResolvedTarget]]:
        """The accept rulings on `lint` as plan.md stands now: the phase
        gate's lint they cover is not run (AIWF-105)."""
        return [(r, t) for r, t in self._current_rulings()
                if r.kind == "accept" and r.verb == "lint"]

    def _target_lint_ruling(self, accepts: list,
                            target: ResolvedTarget) -> Ruling | None:
        """The accept ruling that keeps the Target's own lint from running,
        if any — a whole repo's by any ruling in it."""
        return self._covering(accepts, target.git_root,
                              target.name if target.kind == "project" else None)

    @staticmethod
    def _rc_switch(work: Path, name: str) -> bool:
        """The switch `name` of the `.aiworkflowrc` in the tree at `work`: off
        where there is none, or none that loads."""
        work = Path(work)
        if not project_config.config_path(work).is_file():
            return False
        try:
            return getattr(project_config.load(work), name)
        except project_config.ConfigError:
            return False

    @classmethod
    def _gate_selects(cls, work: Path) -> bool:
        """Whether the repo whose tree is at `work` has its phase gates run a
        selection of its tests (`[phase_gate] selection`, AIWF-318): read
        from that tree's own `.aiworkflowrc`, since the statement that
        selects is that tree's too, a sibling repo's or a clone's by its own
        file. Off where there is none, or none that loads: the gate then runs
        the suites whole, which a selection only shortens."""
        return cls._rc_switch(work, "gate_selection")

    @classmethod
    def _doc_gate_selects(cls, work: Path) -> bool:
        """Whether a gate after the full test run, in the repo whose tree is
        at `work`, runs a selection of its tests (`[doc_gate] selection`,
        AIWF-345), read as `_gate_selects` reads the phase gates' switch and
        apart from it."""
        return cls._rc_switch(work, "doc_gate_selection")

    @staticmethod
    def _selection_files(log_path: Path, changed: Iterable[str],
                         named: Iterable[str],
                         component: str | None = None) -> dict[str, str]:
        """The two files a gate run logged in `log_path` selects by, written
        beside that log: `changed`, the paths, `component`'s own where they
        are one command's, and `named`, the tests. Absolute paths."""
        log_path = Path(log_path).absolute()
        own = f"_{component}" if component else ""
        files = {}
        for key, stem, lines in (("changed", f"{own}_changed-files", changed),
                                 ("named", "_named-tests", named)):
            path = log_path.with_name(f"{log_path.stem}{stem}.txt")
            path.write_text("".join(f"{line}\n" for line in lines),
                            errors="surrogateescape")
            files[key] = str(path)
        return files

    def _write_selection(self, ps: dict, target: ResolvedTarget,
                         merge_base: str, log_path: Path
                         ) -> dict[str, str] | None:
        """What a phase gate logged in `log_path` gives its `kc project test`
        commands to select by, written beside that log for this run alone:
        `changed`, the file CHANGED_FILES_ENV names, the paths of the diff its
        components are taken from — `<merge_base>..HEAD` in the phase's tree,
        relative to the repo's root, both ends of a rename among them
        (`_touched_components`) — and `named`, the file NAMED_TESTS_ENV
        names, every test the phase's code-writers named so far
        (`_keep_named_tests`). Absolute paths. None where the repo's gates do
        not select, or the gate runs no kc command.

        A phase whose branch merged origin's commits (`_origin_merged`) has
        the paths that differ between the origin commit it took in and its
        head instead, and that commit as `origin`: the slice's own changes,
        those of its earlier phases among them, which now stand on origin's.
        What origin's commits changed was tested where they were made, and
        the full test run has the suites whole on the two together."""
        if target.gate_argv is None \
                or not self._gate_selects(target.work_root):
            return None
        origin = self._origin_merged(
            target.work_root, self._base_branch(target.git_root), merge_base)
        # -z, so that git quotes no name
        changed = [name for name in self.git_raw(
            "diff", "--name-only", "--no-renames", "-z",
            f"{origin or merge_base}..HEAD",
            root=target.work_root).split("\0") if name]
        files = self._selection_files(log_path, changed,
                                      ps.get("named_tests") or [])
        return {**files, "origin": origin} if origin else files

    def _spec_check_argv(self, target: ResolvedTarget,
                         merge_base: str) -> list[str] | None:
        """The spec check a phase on `target` opens its gate with — over
        the phase's tree, against `merge_base`, the base the review reads
        as the caller just re-took it — or None for a phase on any repo
        other than the spec repo (AIWF-68)."""
        if not self._is_spec_root(target.git_root):
            return None
        return spec_check_argv(merge_base, target.work_root)

    def _migration_paths(self, target: ResolvedTarget) -> tuple[str, ...]:
        """`.aiworkflowrc`'s `migrations.paths` for a phase on `target`
        (AIWF-140): the file describes the repo it sits in, so they hold for
        a Target in the invoking repo, and none for any other."""
        if Path(target.git_root).resolve() != Path(self.repo_root).resolve():
            return ()
        return self.cfg.migration_paths

    def _migration_check(self, target: ResolvedTarget, merge_base: str,
                         owed: list[str] | None = None
                         ) -> tuple[list[str], list[str], list[str]] | None:
        """(the migration check's command, the migrations the phase adds,
        the slice's own it is owed for) when the phase's diff —
        `<merge_base>..HEAD` in its tree, the range its reviewer reads —
        adds a file under
        `migrations.paths`, or its start took origin over the slice's own
        migrations (`owed`, `_owed_migrations`), else None (AIWF-140).
        Added alone, never edited or deleted: a new migration is what makes
        a new head. `--no-renames`, so a migration the phase renumbered by
        a rename is added under its new name."""
        globs = self._migration_paths(target)
        if not globs or not self.cfg.migration_check:
            return None
        added = [name.strip() for name in self.git(
            "diff", "--name-only", "--no-renames", "--diff-filter=A",
            f"{merge_base}..HEAD", "--", *glob_pathspecs(globs),
            root=target.work_root).splitlines() if name.strip()]
        if not added and not owed:
            return None
        return (migration_check_argv(self.cfg.migration_check), added,
                list(owed or []))

    def _has_gate(self, target: ResolvedTarget) -> bool:
        """Whether a phase on `target` has a deterministic gate: a command
        of its own, or the spec check, which a spec-repo phase has with a
        manifest or without one."""
        return (target.gate_argv is not None
                or self._is_spec_root(target.git_root))

    @staticmethod
    def _gates_touched(target: ResolvedTarget) -> bool:
        """Whether this Target's gate also runs the components its diff
        touches (AIWF-91): every component, `root` included — in the
        invoking repo or a sibling's, worked in place or in a shared repo's
        worktree. Root's own gate is the manifest's statement for root, not
        the repo whole (AIWF-154 — a root phase made a Go change under
        KubeCoder's worker/ and gated green without the worker's suite);
        only a repo path or a GitHub clone gates the repo whole. Where the
        manifest lists root alone, `touched_components` yields nothing."""
        return target.kind == "project"

    def _touched_components(self, phase_id: str, target: ResolvedTarget,
                            merge_base: str,
                            components: dict[str, Path]) -> list[str]:
        """The components other than the Target that the phase's diff
        touches, in manifest order (`touched_components`). The diff is
        `<merge_base>..HEAD` in the phase's tree — the range its reviewer
        reads, from the merge base the caller just re-took (AIWF-104) — and
        `components` are kc's list there (`_apps_of`), so one the
        phase registered is seen, and the `[[component_paths]]` of the
        `.aiworkflowrc` there (`_component_paths_owned`). Where a file goes
        to no component — none holds it, kc lists no root and no component
        at the repo root takes it — no gate covers it, and the log says so.
        `--no-renames` names both ends of a rename, so a file moved out of a
        component touches it."""
        changed = self.git("diff", "--name-only", "--no-renames",
                           f"{merge_base}..HEAD", root=target.work_root)
        owned = self._component_paths_owned(
            f"[P{phase_id}]", Path(target.work_root), components,
            f"{merge_base}..HEAD")
        touched, uncovered = touched_components(
            components, target.work_root, changed, target.name, owned=owned)
        if uncovered:
            self.log(f"[P{phase_id}] the phase's diff touches files no "
                     "component takes and kc lists no root — no gate "
                     "covers them")
        return touched

    def _component_paths_owned(self, label: str, work: Path,
                               components: dict[str, Path], *between: str
                               ) -> dict[str, set[str]]:
        """Each component that names its paths in the `.aiworkflowrc` of the
        tree at `work` → the files of a diff there, `between` as git takes
        it (a phase's `<merge_base>..HEAD`, two trees), those paths match
        (AIWF-243, `owned_files`): read from the tree the gate runs on, as
        kc's list is. The names are as the caller's own list has them: of a
        range as git quotes them, of two trees as they are
        (`loop_git.changed_names`). Where the tree has no `.aiworkflowrc`, no
        component names its paths; where its file does not load, none does
        either, and one log line, headed `label`, says why — the gate goes on
        without them, never bails."""
        if not project_config.config_path(work).is_file():
            return {}
        try:
            entries = project_config.load(work).component_paths
        except project_config.ConfigError as e:
            first = next((line.strip() for line in str(e).splitlines()
                          if line.strip()), type(e).__name__)
            self.log(f"{label} the .aiworkflowrc in the gate's tree does not "
                     "load, so the gate takes no `[[component_paths]]`: "
                     f"{first}")
            return {}
        if len(between) == 2:
            return owned_files(
                entries, components, work,
                lambda globs: loop_git.changed_names(work, *between, *globs))
        return owned_files(entries, components, work, lambda globs: [
            name.strip() for name in self.git(
                "diff", "--name-only", "--no-renames", *between, "--", *globs,
                root=work).splitlines() if name.strip()])

    @staticmethod
    def _is_root(target: ResolvedTarget) -> bool:
        """`Target: root` — the component the plan's authors mean as the
        repo as a whole, its own gate taken in two steps, the components its
        diff touches beside it (`_run_gate`, AIWF-154)."""
        return target.kind == "project" and target.name == ROOT_COMPONENT
