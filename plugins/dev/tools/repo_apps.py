#!/usr/bin/env python3
"""The apps of a repository, from the names and folders that `kc project list` gives its
components and from nothing else: which apps there are, which one a component is of, what an
app's folder is, and whose a file is.

A component is named `<app>:<part>`, and one without a colon is the root app's: `root` itself,
and the libraries at the top level. So a repository with no colon in its names is one app, and
what is asked here has the answer for it that needs no apps.

A leaf. Stdlib only.
"""

import os
from pathlib import Path

# The app of every component whose name has no colon, and of every file that no other app's
# folder holds. The component of the same name takes the files that no other one does.
ROOT_APP = "root"


def app_of(component: str) -> str:
    """The app that `component` is of: what stands before its name's first colon."""
    app, colon, _ = component.partition(":")
    return app if colon else ROOT_APP


class RepoApps:
    """The apps of the repository at `root`, whose components `kc project list` gives as
    `components`, each with its directory."""

    def __init__(self, components: dict[str, Path], root: Path):
        self.root = Path(root).resolve()
        # each component → its directory, in manifest order
        self.dirs = {name: Path(cwd).resolve() for name, cwd in components.items()}
        # each app that has a component → its components, both in manifest order
        self.parts: dict[str, list[str]] = {}
        for name in components:
            self.parts.setdefault(app_of(name), []).append(name)
        # each app that has a folder beyond its components' own → that folder
        self.folders = self._folders()

    @property
    def several(self) -> bool:
        """Whether the repository has an app beside the root's."""
        return any(app != ROOT_APP for app in self.parts)

    def takers(self, path: str) -> list[str]:
        """The components that take the file at `path`, relative to the repository, by where it
        lies, in manifest order: those whose directory holds it most deeply. In an app's folder
        and in none of its components, that is every component of the app. Empty where no
        directory below the repository's root holds the file; `root` is never among them."""
        file = self.root / path
        held = {name: at for name, at in self.dirs.items()
                if name != ROOT_APP and at != self.root
                and at.is_relative_to(self.root) and file.is_relative_to(at)}
        folders = {app: at for app, at in self.folders.items()
                   if file.is_relative_to(at)}
        deepest = max((len(at.parts) for at in (*held.values(), *folders.values())),
                      default=0)
        took = {name for name, at in held.items() if len(at.parts) == deepest}
        for app, at in folders.items():
            if len(at.parts) == deepest and app not in {app_of(name) for name in took}:
                took.update(self.parts[app])
        return [name for name in self.dirs if name in took]

    def apps_of(self, path: str) -> list[str]:
        """The apps that the file at `path`, relative to the repository, is of: the one whose
        folder, or whose component, holds it most deeply, the root app where none does. They are
        several only where two apps have a component in one directory, or one's component is in
        the other's folder itself."""
        return list(dict.fromkeys(map(app_of, self.takers(path)))) or [ROOT_APP]

    def _folders(self) -> dict[str, Path]:
        """Each app but the root's → its folder, the nearest one that holds the directories of
        its components. It has none where that is the repository's root; where another app comes
        to the same folder, which is then the one's it is named after; and where a component of
        it lies in another app's folder that is inside it. A component whose files another
        repository holds has no say."""
        dirs = {app: {at for name in names
                      if (at := self.dirs[name]).is_relative_to(self.root)}
                for app, names in self.parts.items() if app != ROOT_APP}
        nearest = {app: at for app in dirs
                   if (at := self._nearest(app, dirs[app])) is not None}
        claimed = list(nearest.values())
        own = [(app, at) for app, at in nearest.items()
               if at.name == app or claimed.count(at) == 1]
        folders: dict[str, Path] = {}
        # the deepest first, so that every folder inside this one is known
        for app, at in sorted(own, key=lambda claim: -len(claim[1].parts)):
            inside = [other for other in folders.values() if other.is_relative_to(at)]
            if not any(part.is_relative_to(other) for part in dirs[app] for other in inside):
                folders[app] = at
        return folders

    def _nearest(self, app: str, dirs: set[Path]) -> Path | None:
        """The nearest folder that holds `dirs`, below the repository's root, else None. The
        one directory that all of an app's components run from is that folder where it is named
        after the app, and otherwise the folder above it is."""
        if not dirs:
            return None
        at = Path(os.path.commonpath(dirs))
        if len(dirs) == 1 and at.name != app:
            at = at.parent
        return at if at != self.root and at.is_relative_to(self.root) else None
