#!/usr/bin/env python3
"""What a push rests on after a rebase that the acceptance session made itself: the components
whose gate that session owes on the head it pushes, and the apps that are not tested there: those of
the slice's that it is spared, and each that only a gate of the driver's ran. Its dispatch has the
command ready for each repository (run_rebase_gate.py). It runs no gate.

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

A component that another repository of the run lists, and whose files this one holds, has every
change of this one for a change of its files, as it has in the driver's run.

Usage:
    rebase_gate.py <repo> --before <head> [--slice <component> ...]
                   [--beside <repo> [<component> ...]] ... [--gate-ran <repo> <app> ...] ...

`--slice` has each component of the slice's apps in the repository. `--beside` is another repository
of the run that lists a component whose files are in this one, with each component of those of the
slice's apps there that have one. `--gate-ran` has the apps of one of these repositories that the
full test run did not run and a gate ran since.

Exit codes: 0 the answer is printed · 2 there is none to give, stderr says why. Stdlib only.
"""

import argparse
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

import app_changes
import held_elsewhere
import kc_environment
import loop_git
import project_config
from gate_commands import touched_components
from kc_environment import MANIFEST_REL
from loop_errors import Bailout
from repo_apps import RepoApps, app_of


class Owed(NamedTuple):
    """What is gated in one repository, and what is not."""
    apps: RepoApps
    whole: dict[str, str]   # an app that is gated whole: why
    alone: dict[str, str]   # a component that is gated by itself: why
    spared: list[str]       # the slice's apps that are not gated
    # an app that a gate ran and the full test run did not: what of it came in
    gate_ran: dict[str, str]
    gone: list[str]         # those of both that the repository has no more
    unknown: str = ""       # why nobody can tell what its apps use


def owed(repo: Path, before: str, mine: Iterable[str],
         beside: Iterable[tuple[Path, Iterable[str]]] = (),
         ran: Iterable[tuple[Path, Sequence[str]]] = ()
         ) -> tuple[str, str, list[Owed]]:
    """(the head before the rebase, the one that is there now, what is gated
    for the change between them): in `repo`, where the slice's apps have the
    components `mine`, and in each other repository of `beside`, with those of
    the slice's apps there. `ran` has the apps of each of these that the full
    test run did not run and a gate ran since. ValueError or a Bailout where
    nobody can say."""
    repo = Path(repo).resolve()
    by_gate = {Path(root).resolve(): apps for root, apps in ran}
    old, new = (loop_git._git_in(repo, "rev-parse", "--verify",
                                 f"{end}^{{commit}}") for end in (before, "HEAD"))
    if old == new:
        raise ValueError(f"{repo} stands at {new[:12]}, the head given as the "
                         "one before the rebase. Ask once the rebase is made, "
                         "with the head from before it")
    apps = _apps(repo)
    out = [_owed(apps, mine, by_gate.get(repo, ()), _differ(apps, old, new),
                 lambda uses: app_changes.touched(apps, old, new, uses))]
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
                for name in held}))
    return old, new, out


def _apps(root: Path) -> RepoApps:
    """The apps of the repository at `root`, none where it has no manifest."""
    return RepoApps(kc_environment.load_project_dirs(root)
                    if (root / MANIFEST_REL).is_file() else {}, root)


def _differ(apps: RepoApps, old: str, new: str) -> dict[str, str]:
    """Each component of which a file differs between the commits `old` and
    `new`, as a gate maps a diff, with why. Where the `.aiworkflowrc` does not
    load, no component names its paths, as in a gate."""
    try:
        owned = app_changes.owned(apps, old, new)
    except project_config.ConfigError:
        owned = {}
    names = loop_git.changed_names(apps.root, old, new)
    touched, _ = touched_components(apps.dirs, apps.root, "\n".join(names), "",
                                    owned=owned)
    return dict.fromkeys(touched, "its files differ between the two heads")


def _owed(apps: RepoApps, mine: Iterable[str], ran: Sequence[str],
          differ: dict[str, str],
          touched: Callable[[dict], dict[str, str]]) -> Owed:
    """What is gated in the repository of `apps`, where the slice's have the
    components `mine`: those of these apps that `touched` gives for what the
    project says they use, or, where it says nothing, the components
    `differ`. The apps `ran`, which a gate ran and the full test run did not,
    are none of the slice's here. Each is told of but where every component of
    it is gated for its own files."""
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
        return Owed(apps, {}, differ, [], {}, [])
    why = (dict.fromkeys([*had, *ran], "it may use what came in") if unknown
           else touched(uses))
    for app, parts in had.items():
        if parts != set(apps.parts.get(app, ())):
            why.setdefault(app, "it has other components by now than were "
                                "tested")
    whole = {app: why[app] for app in apps.parts if app in had and app in why}
    alone = {name: said for name, said in differ.items()
             if unknown and app_of(name) not in whole}
    return Owed(
        apps, whole, alone,
        [app for app in apps.parts if app in had and app not in why],
        {app: why.get(app, "nothing that came in is a file of it or of a "
                           "library it uses")
         for app, parts in apps.parts.items()
         if app in ran and not alone.keys() >= set(parts)},
        [app for app in (*had, *ran) if app not in apps.parts], unknown)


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
        if each.gate_ran:
            lines.append(f"Not gated for what came in, and not tested on this "
                         f"head, in {root}. The slice's full test run ran none "
                         "of these, and a gate of the driver's ran them "
                         "since:")
            for app, why in each.gate_ran.items():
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
    args = parser.parse_args(argv)
    try:
        print(told(*owed(args.repo, args.before, args.slice, *(
            [(Path(root), names) for root, *names in given]
            for given in (args.beside, args.gate_ran)))))
    except (ValueError, Bailout) as e:
        said = e.details if isinstance(e, Bailout) else e
        print(f"Error: {said}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
