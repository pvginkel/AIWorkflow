#!/usr/bin/env python3
"""What a push rests on after a rebase that the acceptance session made itself: the components
whose gate that session owes on the head it pushes, and the apps that are not tested there: those of
the slice's that it is spared, each that only a gate of the driver's ran, and each other one that a
change of the slice's is in by now. Its dispatch has the command ready for each repository
(run_rebase_gate.py). It runs no gate.

It goes by the code that the driver goes by after a merge of its own (app_changes.py;
docs/run-tail.md § Full test run), for the change between the head before the rebase and the head
that is checked out:

- in a repository with several apps whose project says what they use, each of the slice's apps that
  the change touches is gated, whole, and no other app;
- in any other, each component whose files differ is, as a gate maps a diff;
- where the project's answer cannot be had, both are: every app of the slice's may use what came in.

An app that the slice's full test run did not run, and that a gate of the driver's ran since, is
none of the slice's here, so it is never gated whole: that run left it out and something of it
changed later, or it came after the run. In a repository whose project names a command for what its
apps use, it is named as not tested on this head, with what of it came in, but for the components of
it that are gated by themselves.

So is each other app that holds a change of the slice's on this head (`SlicesChange`): one that
others moved the change into, or one that a commit of the session's own changed or added.

A component that another repository of the run lists, and whose files this one holds, has every
change of this one for a change of its files, as it has in the driver's run.

Usage:
    rebase_gate.py <repo> --before <head> [--slice <component> ...]
                   [--beside <repo> [<component> ...]] ... [--gate-ran <repo> <app> ...] ...
                   [--without <repo> <tree> <head>] ...

`--slice` has each component of the slice's apps in the repository. `--beside` is another repository
of the run that lists a component whose files are in this one, with each component of those of the
slice's apps there that have one. `--gate-ran` has the apps of one of these repositories that the
full test run did not run and a gate ran since. `--without` has, for a repository of the run that
the slice changed, what stood there at a head of before the rebase but for the slice's change.

Exit codes: 0 the answer is printed · 2 there is none to give, stderr says why. Stdlib only.
"""

import argparse
import sys
from collections.abc import Callable, Collection, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

import app_changes
import held_elsewhere
import kc_environment
import loop_git
import project_config
import slice_commits
from gate_commands import touched_components
from kc_environment import MANIFEST_REL
from loop_errors import Bailout
from repo_apps import RepoApps, app_of
from run_repos import RunRepos


class Owed(NamedTuple):
    """What is gated in one repository, and what is not."""
    apps: RepoApps
    whole: dict[str, str]   # an app that is gated whole: why
    alone: dict[str, str]   # a component that is gated by itself: why
    spared: list[str]       # the slice's apps that are not gated
    # an app that a gate ran and the full test run did not: what of it came in
    gate_ran: dict[str, str]
    # any other app that holds a change of the slice's now: the same
    holds: dict[str, str]
    gone: list[str]         # those given that the repository has no more
    unknown: str = ""       # why nobody can tell what its apps use
    # why nobody can tell which apps hold one: `holds` has each that may
    unsure: str = ""


class SlicesChange(RunRepos):
    """Where the slice's change is once the repository `repo`, which stood at
    `before`, is rebased: in the files that hold it by now, whoever moved them.
    `without` has, by its repository, each tree that stood at a head but for
    that change, and the head. It is the driver's `_slices_own`
    (run_sweep_merge.py), by the driver's git and with no run at hand."""

    def __init__(self, repo: Path, before: str,
                 without: Iterable[tuple[Path, str, str]]):
        self.state, self._shared = {}, None     # what RunRepos goes by
        self.repo, self.before = repo, before
        self.without = {Path(root).resolve(): (tree, head)
                        for root, tree, head in without}

    def holders(self, apps: RepoApps, among: Iterable[str]
                ) -> tuple[set[str], str]:
        """Those of the apps `among` of a repository that hold a change of the
        slice's now. Where nobody can tell, all of them, with why."""
        try:
            return self._holders(apps).intersection(among), ""
        except (ValueError, Bailout) as e:
            return set(among), e.details if isinstance(e, Bailout) else str(e)

    def _holders(self, apps: RepoApps) -> set[str]:
        """Every app that does: by its files, by files of a component that
        another repository holds, or by being listed since."""
        tree, names = self._changed(apps.root)
        out = app_changes.holders(apps, names, _owned(apps, tree, "HEAD")
                                  if names else {})
        if str(MANIFEST_REL) in names:
            out |= apps.parts.keys() - app_changes.listed_on(apps.root, tree)
        return out | {
            app_of(name) for name, cwd in held_elsewhere.outside(
                apps.dirs, apps.root).items()
            if (at := held_elsewhere.repo_of(cwd)) and self._changed(at)[1]}

    def _changed(self, root: Path) -> tuple[str, tuple[str, ...]]:
        """(what would stand in the repository at `root` now but for the
        slice's change, the files that differ from it there): none in a
        repository that it is given nothing of."""
        if root != self.repo and root not in self.without:
            return "HEAD", ()
        base = self._current_branch(root)
        ref = f"refs/remotes/origin/{base}"
        if not self.git_ok("rev-parse", "--verify", "--quiet", ref, root=root):
            raise ValueError(f"{root} has no origin/{base}")
        if root in self.without:
            tree, was = self.without[root]
        else:
            was = self.git("merge-base", self.before, ref, root=root)
            tree = self.git("rev-parse", f"{was}^{{tree}}", root=root)
        for old, new in slice_commits.brought_by(
                self, root, ref, was, "HEAD",
                lambda among: self._slices(root, base, was, among)):
            tree = loop_git.laid(root, old, new, tree)
        return tree, loop_git.changed_names(root, tree, "HEAD")

    def _slices(self, root: Path, base: str, was: str,
                among: list[str]) -> set[str]:
        """Those of the commits `among`, which origin has over `was`, that are
        the slice's: each that stood here and was not on origin, whatever sha
        the rebase gave it, and each that was pushed from here since, but for a
        checkout that other sessions push from too."""
        heads = [was, *([self.before] if root == self.repo else [])]
        ours = slice_commits.same(self, root, self.git(
            "rev-list", *heads, f"^refs/remotes/origin/{base}", root=root
        ).split(), among)
        pushed = slice_commits.sent(self, root, base, since=was) & {*among}
        return ours if pushed <= ours or self._is_shared(root) \
            else ours | pushed


def owed(repo: Path, before: str, mine: Iterable[str],
         beside: Iterable[tuple[Path, Iterable[str]]] = (),
         ran: Iterable[tuple[Path, Sequence[str]]] = (),
         without: Iterable[tuple[Path, str, str]] = ()
         ) -> tuple[str, str, list[Owed]]:
    """(the head before the rebase, the one that is there now, what is gated
    for the change between them): in `repo`, where the slice's apps have the
    components `mine`, and in each other repository of `beside`, with those of
    the slice's apps there. `ran` has the apps of each of these that the full
    test run did not run and a gate ran since, and `without` is
    `SlicesChange`'s. ValueError or a Bailout where nobody can say."""
    repo = Path(repo).resolve()
    by_gate = {Path(root).resolve(): apps for root, apps in ran}
    old, new = (loop_git._git_in(repo, "rev-parse", "--verify",
                                 f"{end}^{{commit}}") for end in (before, "HEAD"))
    if old == new:
        raise ValueError(f"{repo} stands at {new[:12]}, the head given as the "
                         "one before the rebase. Ask once the rebase is made, "
                         "with the head from before it")
    apps, change = _apps(repo), SlicesChange(repo, old, without)
    out = [_owed(apps, mine, by_gate.get(repo, ()), _differ(apps, old, new),
                 lambda uses: app_changes.touched(apps, old, new, uses),
                 lambda: change.holders(apps, apps.parts))]
    came = bool(loop_git.changed_names(repo, old, new))
    for other, theirs in beside:
        its = _apps(Path(other).resolve())
        why = f"{repo.name} changed, which holds its files"
        held = {name: why for name, cwd in held_elsewhere.outside(
                    its.dirs, its.root).items()
                if came and held_elsewhere.repo_of(cwd) == repo}
        out.append(_owed(
            its, theirs, by_gate.get(its.root, ()), held,
            lambda _, held=held: {
                app_of(name): f"{repo.name} changed, which holds files of it"
                for name in held},
            lambda its=its, held=held: change.holders(
                its, set(map(app_of, held)))))
    return old, new, out


def _apps(root: Path) -> RepoApps:
    """The apps of the repository at `root`, none where it has no manifest."""
    return RepoApps(kc_environment.load_project_dirs(root)
                    if (root / MANIFEST_REL).is_file() else {}, root)


def _differ(apps: RepoApps, old: str, new: str) -> dict[str, str]:
    """Each component of which a file differs between the commits `old` and
    `new`, as a gate maps a diff, with why."""
    names = loop_git.changed_names(apps.root, old, new)
    touched, _ = touched_components(apps.dirs, apps.root, "\n".join(names), "",
                                    owned=_owned(apps, old, new))
    return dict.fromkeys(touched, "its files differ between the two heads")


def _owned(apps: RepoApps, old: str, new: str) -> dict[str, set[str]]:
    """`app_changes.owned`. Where the `.aiworkflowrc` does not load, no
    component names its paths, as in a gate."""
    try:
        return app_changes.owned(apps, old, new)
    except project_config.ConfigError:
        return {}


def _owed(apps: RepoApps, mine: Iterable[str], ran: Sequence[str],
          differ: dict[str, str], touched: Callable[[dict], dict[str, str]],
          holds: Callable[[], tuple[set[str], str]]) -> Owed:
    """What is gated in the repository of `apps`, where the slice's have the
    components `mine`: those of these apps that `touched` gives for what the
    project says they use, or, where it says nothing, the components
    `differ`. The apps `ran`, which a gate ran and the full test run did not,
    are none of the slice's here, nor is any other that `holds` a change of
    the slice's. Each is told of but where every component of it is gated for
    its own files."""
    had: dict[str, set[str]] = {}
    for name in mine:
        had.setdefault(app_of(name), set()).add(name)
    uses, unknown = None, ""
    if apps.several:
        try:
            uses = app_changes.libraries(apps.root)
        except app_changes.NoAnswer as e:
            unknown = str(e)
    if uses is None and not unknown:
        return Owed(apps, {}, differ, [], {}, {}, [])
    now, unsure = holds()
    others = now.difference(had, ran)
    why = (dict.fromkeys([*had, *ran, *others], "it may use what came in")
           if unknown else touched(uses))
    for app, parts in had.items():
        if parts != set(apps.parts.get(app, ())):
            why.setdefault(app, "it has other components by now than were "
                                "tested")
    whole = {app: why[app] for app in apps.parts if app in had and app in why}
    alone = {name: said for name, said in differ.items()
             if unknown and app_of(name) not in whole}

    def untested(named: Collection[str]) -> dict[str, str]:
        return {app: why.get(app, "nothing that came in is a file of it or of "
                                  "a library it uses")
                for app, parts in apps.parts.items()
                if app in named and not alone.keys() >= set(parts)}

    return Owed(
        apps, whole, alone,
        [app for app in apps.parts if app in had and app not in why],
        untested(ran), untested(others),
        [app for app in (*had, *ran) if app not in apps.parts], unknown,
        unsure)


# -- the answer in words -------------------------------------------------------

def told(old: str, new: str, repos: Sequence[Owed]) -> str:
    """The answer as the session reads it."""
    lines = [f"From {old[:12]} to {new[:12]}:"]
    for each in repos:
        root = each.apps.root
        if each.unknown:
            lines.append(f"No app of the slice's is spared in {root}, since "
                         "nobody can tell what the apps there use: "
                         f"{each.unknown}.")
        if each.whole or each.alone:
            lines.append(f"Gate, in {root}:")
            lines += [f"- {app}, whole ({', '.join(each.apps.parts[app])}): "
                      f"{why}" for app, why in each.whole.items()]
            lines += [f"- {name}: {why}" for name, why in each.alone.items()]
        if each.spared:
            lines.append(f"Spared, in {root}: {', '.join(each.spared)}. "
                         "Nothing that came in is a file of theirs or of a "
                         "library they use. Not tested on this head.")
        for named, said in (
                (each.gate_ran, ". The slice's full test run ran none of "
                 "these, and a gate of the driver's ran them since:"),
                (each.holds, ". Nobody can tell whether a change of the "
                 f"slice's is in these by now, since {each.unsure}:"
                 if each.unsure else ", though a change of the slice's is in "
                 "these by now:")):
            if named:
                lines.append("Not gated for what came in, and not tested on "
                             f"this head, in {root}{said}")
            for app, why in named.items():
                rest = [name for name in each.apps.parts[app]
                        if name not in each.alone]
                lines.append(f"- {app} ({', '.join(rest)}): {why}")
        if each.gone:
            lines.append(f"No more in {root}: {', '.join(each.gone)}.")
    if any(each.whole for each in repos):
        lines.append("An app that is gated whole has `kc project lint`, "
                     "`build` and `test` run for each of its components.")
    if not any(each.whole or each.alone for each in repos):
        lines.append("Nothing is to be gated for what came in.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Which components the push after a rebase rests on a gate "
                    "of, and which apps are not tested on what it pushes.")
    parser.add_argument("repo", type=Path, help="the repository, as rebased")
    parser.add_argument("--before", required=True, metavar="HEAD",
                        help="the head before the rebase")
    parser.add_argument("--slice", nargs="*", default=[], metavar="COMPONENT",
                        help="each component of the slice's apps there")
    parser.add_argument("--beside", nargs="+", action="append", default=[],
                        metavar=("REPO", "COMPONENT"),
                        help="another repository that lists a component whose "
                             "files are in this one, and each component of "
                             "those of the slice's apps there that have one")
    parser.add_argument("--gate-ran", nargs="+", action="append", default=[],
                        metavar=("REPO", "APP"),
                        help="one of these repositories, and each app there "
                             "that the full test run did not run and a gate "
                             "of the driver's ran since")
    parser.add_argument("--without", nargs=3, action="append", default=[],
                        metavar=("REPO", "TREE", "HEAD"),
                        help="a repository of the run that the slice changed, "
                             "the tree that stood at a head of before the "
                             "rebase but for that change, and the head")
    args = parser.parse_args(argv)
    try:
        print(told(*owed(args.repo, args.before, args.slice, *(
            [(Path(root), names) for root, *names in given]
            for given in (args.beside, args.gate_ran)), args.without)))
    except (ValueError, Bailout) as e:
        said = e.details if isinstance(e, Bailout) else e
        print(f"Error: {said}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
