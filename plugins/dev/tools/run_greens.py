#!/usr/bin/env python3
"""The gate commands that a run has green on record, and whether one of them stands for a
command on the tree as it is now: on the same tree, over a change that the command does not
read, or, after the full test run, over one that touches none of the component's files. Which
changes a suite does not read is loop_git.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import hashlib
from collections.abc import Iterator, Sequence
from pathlib import Path

import held_elsewhere
import kc_environment
import loop_git
from gate_commands import GATE_OUTCOME_LABELS, ROOT_COMPONENT, gate_cmd_key, touched_components
from kc_environment import MANIFEST_REL
from loop_errors import Bailout
from loop_git import behaviour_unchanged, every_changed_file, text_changes
from repo_apps import ROOT_APP, app_of


class RunGreens:
    """`RunLoop`'s greens, kept and taken."""

    # -- a green taken from an earlier run (AIWF-142) --------------------------
    #
    # Slice 034's doc gate ran lint, build and test for 575 s over a diff of
    # docs alone, minutes after the sweep had run them green; slice 033's
    # sweep ran again for 6.6 minutes after a one-line comment edit. Every
    # gate the driver runs records each command that went green or ran
    # nothing, with the content hash of the tree it ran on (`content_tree`,
    # AIWF-93's), in `state["gate_greens"]`; a later gate takes it in place
    # of running the command (`_earlier_green`). A phase gate's test over a
    # selection is no green of the suite, and is never recorded (AIWF-318),
    # nor is one of a gate after the full test run (AIWF-345).

    def _tree_now(self, root: Path) -> str | None:
        """`content_tree` of `root`, None where git cannot say: the gate then
        takes nothing from an earlier run and leaves nothing for a later
        one."""
        try:
            return loop_git.content_tree(root)
        except ValueError:
            return None

    def _green_of(self, root: Path, component: str | None, verb: str,
                  tree: str, work_root: Path | None = None,
                  tail: bool = False) -> dict | None:
        """The latest record of `kc project <verb>` for `component` (None:
        the whole repo's command) at `root` that stands on `tree`, with
        `why` it stands; else None. It stands:

        - on the tree it ran on;
        - for a `test`, across a change of Markdown, or of Python comments
          and formatting, alone (`behaviour_unchanged`);
        - for a `test`, across a change of those and of docstrings, where no
          file whose docstring changed is `component`'s: what a suite reads
          of a docstring, it reads of its own component's (AIWF-313: slice
          088's second sweep ran every suite for 34 minutes over two
          re-wrapped docstrings of the backend's);
        - at the tail (`tail`: the wrap-up's gate, Delivery's and the fixes
          pass's), across any change that touches none of
          `component`'s files, for every verb (AIWF-313).

        The tail's rule is a phase gate's, which runs the components its
        diff touches: a component's green says nothing of what another
        component's change does to it. What says that is the sweep, which
        runs every component of the apps it is of on one tree, so a green
        counts here from the last sweep on alone: one that sweep took or ran,
        or one a gate after it ran (`_since_sweep`). An app that sweep left
        out is not tested against the change, and of it only what a gate
        after it ran counts at the tail, by any of these."""
        repo = str(Path(root).resolve())
        rows = self._green_rows(repo, component, verb)
        if tail:
            rows = self._greens_since(repo, component, rows)
        for g in rows:
            if g.get("tree") == tree:
                return {**g, "why": "on the same tree"}
        if verb == "test":
            for g in rows:
                if behaviour_unchanged(repo, g.get("tree") or "", tree):
                    return {**g, "why": "only Markdown, or Python comments "
                                        "and formatting, changed since"}
        if component is None:
            return None
        if verb == "test":
            for g in rows:
                old = g.get("tree") or ""
                docstrings = text_changes(repo, old, tree)
                if docstrings and self._not_in(component, repo, docstrings,
                                               old, tree, work_root):
                    return {**g, "why": "only Markdown, Python comments and "
                                        "formatting, and docstrings outside "
                                        f"{component}, changed since"}
        if tail:
            for old, g in self._since_sweep(repo, component, verb, rows):
                if self._component_same(
                        component, verb, repo, self._green_with_origin(
                            repo, component, old, g), tree, work_root):
                    return {**g, "why": f"nothing of {component} changed "
                                        "since"}
        return None

    def _green_rows(self, repo: str, component: str | None,
                    verb: str) -> list[dict]:
        """The records of `kc project <verb>` for `component` in `repo`, the
        latest first."""
        return [g for g in reversed(self.state.get("gate_greens") or [])
                if (g.get("repo"), g.get("component"), g.get("verb"))
                == (repo, component, verb)]

    def _since_sweep(self, repo: str, component: str, verb: str,
                     rows: list[dict]) -> Iterator[tuple[str, dict]]:
        """The greens among `rows` — `component`'s `verb`, the latest first
        — that count from the run's last sweep on, each with the tree it
        stands on: those that sweep or a later gate ran, on their own, then
        the one the sweep took from an earlier gate, on the sweep's. Nothing
        where no sweep of this run took the repo in, nor for a command it
        left red, or of an app it left out, which no gate has run green
        since. An app that a merge left as it was has its own last run in that
        one's place (`_kept_row`)."""
        sweep = self.state.get("gate_sweep") or {}
        swept = (sweep.get("trees") or {}).get(repo)
        if not swept:
            return
        # the run that took this repo in, where a later one was made for
        # origin's commits in others (`_full_run_for_push`)
        since = (sweep.get("since") or {}).get(repo, sweep.get("run"))
        if kept := self._kept_row(repo, component):
            swept, since = kept["tree"], kept["run"]
        for g in rows:
            if (g.get("sweep") or 0) >= since:
                yield g["tree"], g
        if self._was_left_out(repo, component):
            return
        taken = self._green_of(Path(repo), component, verb, swept)
        if taken is not None:
            yield swept, taken

    def _component_same(self, component: str, verb: str, repo: str, old: str,
                        new: str, work_root: Path | None = None) -> bool:
        """Whether none of `component`'s files changed between the trees
        `old` and `new` of `repo` — for a `test`, none but for text
        (`changed_files`), which it takes a green across in any
        component. Under a `root` that declares no tests, a file that is
        root's alone is every other component's of the root app for a `test`,
        as a phase gate there has theirs for its own: nothing else would test
        it."""
        try:
            files = [name for name, kind
                     in every_changed_file(Path(repo), old, new)
                     if verb != "test" or kind != "text"]
        except ValueError:
            return False
        return self._not_in(component, repo, files, old, new, work_root,
                            roots=verb == "test"
                            and self._root_ran_no_test(repo))

    def _root_ran_no_test(self, repo: str) -> bool:
        """Whether `kc project test --project root` of `repo` found nothing to
        run when it last came to an end in this run, which is how a gate knows
        a root that declares no tests."""
        last = next(iter(self._green_rows(repo, ROOT_COMPONENT, "test")), {})
        return last.get("outcome") == "nothing_ran"

    def _not_in(self, component: str, repo: str, files: Sequence[str],
                old: str, new: str, work_root: Path | None = None,
                roots: bool = False) -> bool:
        """Whether none of `files`, among those that differ between the trees
        `old` and `new` of `repo`, is `component`'s, as the phase gate maps
        a diff (`touched_components`, `[[component_paths]]` included). False
        for a component whose directory is not in the repo, and where kc
        cannot give the list. What no one component can be held to is the root
        app's, so False too for each of its components, which are all there
        are in a repo of one app: the repo's manifest, which holds the
        commands; a file no component takes; and, given `roots`, what is
        `root`'s. `work_root` is where the tree `new` is, when that is not the
        repo's own checkout."""
        work = Path(work_root or repo)
        if not files:
            return True
        of_root = app_of(component) == ROOT_APP
        if of_root and str(MANIFEST_REL) in files:
            return False
        try:
            components = kc_environment.load_project_dirs(work)
        except Exception:   # kc cannot list them
            return False
        cwd = components.get(component)
        if cwd is None or not Path(cwd).resolve().is_relative_to(
                work.resolve()):
            return False
        touched, uncovered = touched_components(
            components, work, "\n".join(files), "",
            owned=self._component_paths_owned("[gate]", work, components,
                                              old, new))
        return component not in touched and not (
            of_root and (uncovered or (roots and ROOT_COMPONENT in touched)))

    def _earlier_green(self, root: Path, argv: list[str], tree: str | None,
                       work_root: Path | None = None,
                       tail: bool = False) -> dict | None:
        """What stands for the gate command `argv` at `root` on `tree`: a
        green — or a "nothing ran" — of the same command recorded earlier in
        this run, where `_green_of` says it stands, by the tail's rule too
        where the gate is one of the tail's (`tail`). A `lint` or `build`
        reads Markdown, comments and formatting (a docs build, a Markdown
        lint, a formatter's check), so but for the tail's rule it is taken
        on the same tree alone. The whole repo's command (`kc project
        <verb>`, bare) is every component's: it is taken from a run of it,
        or else from each component's own, where every one stands. A red is
        never recorded, so never taken. None where nothing stands, and
        without a tree. The record: `outcome`, the `run` it came from, its
        `log` (None for each component's own) and `why` it stands; and
        `before` where it is no green of the merged tree, but the last result
        of an app that a merge left as it was (`_before_merge`). `root` is
        the repo's own checkout, which names it whatever tree the gate runs
        in; `work_root`, where that tree is when it is elsewhere (a shared
        repo's worktree), lists its components. A component whose files
        another repo holds goes by that repo's tree and not by `tree`
        (`_green_elsewhere`)."""
        key = gate_cmd_key(argv)
        if key is None or not tree:
            return None
        component, verb = key
        away = self._held_elsewhere(work_root or root)

        def own(component: str | None) -> dict | None:
            found = (self._green_elsewhere(root, component, verb,
                                           away[component], work_root, tail)
                     if component in away else
                     self._green_of(root, component, verb, tree, work_root,
                                    tail))
            return self._before_merge(root, component, tree, found) \
                if tail else found
        # the bare command ran the suites of another repo's files too
        found = own(component) if component is not None or not away else None
        if found is not None or component is not None:
            return found
        try:
            components = list(kc_environment.load_project_dirs(Path(work_root or root)))
        except Exception:   # kc cannot list them: nothing stands
            return None
        parts = [own(c) for c in components]
        if not parts or None in parts or any(p.get("before") for p in parts):
            return None
        whys = list(dict.fromkeys(p["why"] for p in parts))
        if len(whys) > 1 and "on the same tree" in whys:
            whys.remove("on the same tree")
        return {"outcome": ("green" if any(p["outcome"] == "green"
                                           for p in parts) else "nothing_ran"),
                "run": ", ".join(dict.fromkeys(p["run"] for p in parts)),
                "log": None,
                "why": "each component's own, " + "; ".join(whys)}

    def _held_elsewhere(self, root: Path) -> dict[str, str | None]:
        """The components of the repo at `root` whose files another repo holds
        (held_elsewhere.py): each → that repo as the run's record names it,
        None where no checkout holds them. kc is asked once for a manifest as
        it stands: empty without one, or where kc cannot list it."""
        root = Path(root)
        try:
            manifest = (root / MANIFEST_REL).read_bytes()
        except OSError:
            return {}
        known = self._elsewhere.get(str(root))
        if known is None or known[0] != manifest:
            try:
                known = (manifest, held_elsewhere.outside(
                    kc_environment.load_project_dirs(root), root))
            except Bailout:
                return {}
            self._elsewhere[str(root)] = known
        if not known[1]:
            return {}
        keys = {Path(key).resolve(): key
                for key in self.state.get("bases") or ()}
        return {name: (keys.get(repo, str(repo)) if (
                           repo := held_elsewhere.repo_of(cwd)) else None)
                for name, cwd in known[1].items()}

    def _stands_elsewhere(self, root: Path, repo: str | None,
                          work_root: Path | None = None
                          ) -> tuple[str, str] | None:
        """What a green of a component of `root` that `repo` holds the files of
        stands on: that repo's tree, and the manifest of `root`, which has the
        command. None where either cannot be read."""
        tree = self._tree_now(Path(repo)) if repo is not None else None
        try:
            manifest = (Path(work_root or root) / MANIFEST_REL).read_bytes()
        except OSError:
            return None
        return ((tree, hashlib.sha256(manifest).hexdigest()[:16]) if tree
                else None)

    def _green_elsewhere(self, root: Path, component: str, verb: str,
                         repo: str | None, work_root: Path | None = None,
                         tail: bool = False) -> dict | None:
        """`_green_of` for a component whose files `repo` holds (AIWF-337): its
        green stands on that repo's tree, whatever moved in `root`, which only
        lists it. RecipeImportServer's `client` stood on a green of its own
        while RecipeImportClient had moved a whole phase. It stands across a
        change of Markdown, or of Python comments and formatting, alone too,
        and across nothing else: which files are the component's is that repo's
        to say. Its command is the manifest's of `root`, so a change to that
        file is one for it; but at the tail (`tail`) one of the root app's
        alone (`_not_in`). What it was held against is kept for `_note_greens`, which
        records the run that comes of this where that still stands."""
        here = str(Path(root).resolve())
        at = self._stands_elsewhere(root, repo, work_root)
        self._looked_on[here, component, verb] = at
        if at is None:
            return None
        tree, manifest = at
        rows = self._green_rows(here, component, verb)
        if tail:
            rows = self._greens_since(here, component, rows)
        rows = [g for g in rows if g.get("manifest") == manifest
                or (tail and app_of(component) != ROOT_APP)]
        name = Path(repo).name
        for g in rows:
            if g["tree"] == tree:
                return {**g, "why": f"on the same tree of {name}, which holds "
                                    "its files"}
        for g in rows if verb == "test" else ():
            if behaviour_unchanged(repo, g["tree"], tree):
                return {**g, "why": "only Markdown, or Python comments and "
                                    f"formatting, changed in {name}, which "
                                    "holds its files, since"}
        return None

    @staticmethod
    def _earlier_said(found: dict) -> str:
        """An earlier green as a gate's log and the narration say it."""
        return (f"{GATE_OUTCOME_LABELS[found['outcome']]} in {found['run']}, "
                f"{found['why']}"
                + (f" (its output: {found['log']})" if found.get("log") else ""))

    def _note_greens(self, root: Path, tree: str | None,
                     ran: list[tuple[list[str], str, str]], run: str,
                     work_root: Path | None = None,
                     ended: str | None | bool = False) -> None:
        """Record each gate command in `ran` — (argv, outcome, log) — that
        went green or ran nothing on `tree`, the tree of the repo at `root`
        (in `work_root`, where it is elsewhere) when the run began, or, in
        the full test run, which notes each as it ends, the command, as
        `run`'s (the history row's role and round, as the narration names
        it), for a later gate to take (`_earlier_green`), with the number of
        the run's last sweep as `sweep`: that sweep's own, or run since it
        (`_since_sweep`). Only where the
        tree is still `tree` — `ended`, where the caller has just hashed
        it: a suite that changed it ran on a tree that is not there any
        more. A command an earlier run stood for is not in `ran`; a red is
        never recorded.

        One of a component whose files another repo holds is recorded on that
        repo's tree, with the `manifest` its command is from
        (`_green_elsewhere`), and a bare command that ran one beside others is
        not recorded at all."""
        kept = [(gate_cmd_key(argv), outcome, log) for argv, outcome, log in ran
                if gate_cmd_key(argv) is not None
                and outcome in ("green", "nothing_ran")]
        if not tree or not kept:
            return
        if ended is False:
            ended = self._tree_now(work_root or root)
        if ended != tree:
            return
        repo = str(Path(root).resolve())
        greens = self.state.setdefault("gate_greens", [])
        away = self._held_elsewhere(work_root or root)
        for (component, verb), outcome, log in kept:
            on, by = tree, {}
            if component in away:
                at = self._stands_elsewhere(root, away[component], work_root)
                if at is None or at != self._looked_on.get(
                        (repo, component, verb)):
                    continue
                on, by = at[0], {"manifest": at[1]}
            elif component is None and away:
                continue
            greens[:] = [g for g in greens
                         if (g.get("repo"), g.get("component"), g.get("verb"),
                             g.get("tree")) != (repo, component, verb, on)]
            greens.append({"repo": repo, "component": component, "verb": verb,
                           "tree": on, **by, "outcome": outcome, "run": run,
                           "log": str(log),
                           "sweep": self.state.get("sweep_runs", 0)})
        self._save_state()
