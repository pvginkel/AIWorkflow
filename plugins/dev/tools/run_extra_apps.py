#!/usr/bin/env python3
"""The apps that the plan has run too, its `## Apps that run too`: each resolved to its
repository and held against the apps that one has, read from plan.md again at every point of
use. plan_rulings.py parses the section.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path
from typing import NamedTuple

import github_target
import kc_environment
from kc_environment import MANIFEST_REL
from loop_errors import Bailout
from plan_phases import Phase, parse_plan, split_repo
from plan_rulings import parse_extra_apps
from repo_apps import RepoApps, app_of


class ExtraApp(NamedTuple):
    """An app whose tests the full test run owes whether or not the slice
    changes it."""
    named: str      # as the plan names it
    root: Path      # its repository, as the run names it
    app: str
    why: str


class RunExtraApps:
    """`RunLoop`'s reading of the apps that the plan has run too."""

    def _extra_apps(self, text: str) -> tuple[list[ExtraApp], list[str]]:
        """(the apps that the plan `text` has run too, structure errors). An
        error, as a push hold's is: a repository that the run does not take
        in, an app that its repository does not have, and one app named twice,
        under two names of its repository among them."""
        rows, errors = parse_extra_apps(text)
        if not rows:
            return [], errors
        phases, _ = parse_plan(text)
        roots = self._extra_app_roots()
        extra: list[ExtraApp] = []
        for named, why in rows:
            try:
                root, app = self._extra_app(named, roots, phases)
            except ValueError as e:
                errors.append(f"app that runs too `{named}`: {e}")
                continue
            if any((root, app) == (other.root, other.app) for other in extra):
                errors.append(f"app that runs too `{named}`: it is named twice")
                continue
            extra.append(ExtraApp(named, root, app, why))
        return extra, errors

    def _extra_app_roots(self) -> dict[Path, Path]:
        """The repositories whose apps a plan can name, those that the full
        test run takes in: the one the run starts from, whether or not a phase
        works in it, each that a phase targets, and the run's others
        (`_tool_roots`), the spec repo left out. Resolved → as the run names
        it."""
        roots = {self.repo_root.resolve(): self.repo_root}
        for root in self._tool_roots():
            if not self._is_spec_root(root):
                roots.setdefault(Path(root).resolve(), Path(root))
        return roots

    def _extra_app(self, named: str, roots: dict[Path, Path],
                   phases: list[Phase]) -> tuple[Path, str]:
        """(the repository, the app) that a row names: `<app>` of the
        repository the run starts from, or `<repo path>:<app>`. Raises
        ValueError, a fix-it message, for one that `roots` or the repository
        does not have. An app whose first component a pending phase of
        `phases` creates is one it has."""
        repo, app = split_repo(named)
        # the path alone, so that no repository is cloned for a row in error
        at = (github_target.clone_path(repo) if github_target.is_github(repo)
              else self.repo_root / repo).resolve()
        if at not in roots:
            raise ValueError(
                f"the full test run does not take in {at}. It takes in the "
                "repository the run starts from and those that a phase "
                "targets, but for the spec repository, and one that this "
                "environment checks out goes by its path, `../<Repo>`")
        if github_target.is_github(repo):
            self._resolve_target(repo)      # refused where the clone is another's
        if not app:
            raise ValueError(f"it names a repository and no app of it "
                             f"(`{repo}:<app>`)")
        listed: dict[str, Path] = {}
        if (at / MANIFEST_REL).is_file():
            try:
                listed = kc_environment.load_project_dirs(at)
            except Bailout as e:
                raise ValueError(e.details) from None
        apps = [*RepoApps(listed, at).parts, *self._apps_to_come(at, phases)]
        if app in apps:
            return roots[at], app
        if app in listed:
            raise ValueError(
                f"`{app}` is a component of {at}, and an app runs whole: name "
                f"its app, `{named.removesuffix(app)}{app_of(app)}`")
        raise ValueError(
            f"{at} has no app `{app}`: "
            + (f"its apps are {', '.join(dict.fromkeys(apps))}" if apps
               else "it has no components"))

    def _apps_to_come(self, at: Path, phases: list[Phase]) -> list[str]:
        """The apps of the components that a pending phase has still to create
        in the repository `at`."""
        return [app_of(name) for i, phase in enumerate(phases)
                if phase.creates and not phase.done
                and self._creating_repo(phases, i) == at
                for name in phase.creates]
