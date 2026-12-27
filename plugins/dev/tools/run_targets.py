#!/usr/bin/env python3
"""What a phase's `Target:` stands for: a component of the invoking repo, or of a sibling's,
a repo's path or a GitHub clone; and what stands in the way of one, such as a component that a
phase has still to create, or that another repo has too.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import os
from collections.abc import Sequence
from pathlib import Path

import github_target
import held_elsewhere
import kc_environment
from gate_commands import ROOT_COMPONENT, ResolvedTarget, component_gate_argv
from kc_environment import TargetNotCloned, not_cloned_message
from loop_basics import _read_json
from loop_errors import Bailout
from plan_phases import Phase, creation_claim, is_repo_path


class RunTargets:
    """`RunLoop`'s Targets, resolved."""

    def _plan_targets(self, phases: list[Phase]
                      ) -> tuple[list[str], list[str], list[str]]:
        """(the repo roots the pending phases' Targets resolve to, sorted and
        unique, errors, not cloned). An error is a pending phase whose Target
        does not resolve — unless the plan says a phase creates it and that
        phase has not run yet, which is no error and no root — or would land
        in the wrong repo (`_pending_root`). A Target the environment declares
        and has not cloned (TargetNotCloned) is no plan error either: it goes
        in the third list, in the same `phase P<id>:` form, for `_load_plan`
        to stop on."""
        roots: set[str] = set()
        errors = []
        not_cloned = []
        for index, phase in enumerate(phases):
            if phase.done or not phase.target:
                continue
            try:
                root = self._pending_root(phases, index)
            except ValueError as e:
                (not_cloned if isinstance(e, TargetNotCloned)
                 else errors).append(f"phase P{phase.id}: {e}")
                continue
            if root is not None:
                roots.add(str(root))
        return sorted(roots), errors, not_cloned

    def _pending_root(self, phases: list[Phase], index: int) -> Path | None:
        """The repo root pending phase `index`'s Target resolves to as the
        plan stands, None for a component a phase has still to create.
        Raises ValueError, a fix-it message, for one that does not resolve.

        A name the plan declares and another repo already has
        (`_creates_clash`) fails every dry run. The run goes on where the
        name is the invoking repo's by the time the phase runs, since that
        repo's component shadows any sibling's: it has the name already, as
        the Target of a fix phase the driver appends may, or a phase that
        runs first, this one or an earlier, creates it there. Anywhere else
        the phase would land in a sibling, and the run stops: a phase stamped
        done whose component never appeared here is one such (AIWF-332)."""
        clash = self._creates_clash(phases, index)
        if clash is not None:
            claimer, home, having = clash
            here = self.repo_root.resolve()
            if having == [here] or (home == here and not claimer.done
                                    and claimer in phases[:index + 1]):
                return self.repo_root
            raise ValueError(self._clash_problem(phases[index], *clash))
        phase = phases[index]
        try:
            return self._resolve_target(
                phase.target or "", creates=phase.creates).git_root
        except held_elsewhere.FilesElsewhere:
            raise
        except ValueError:
            creator, false_claim = creation_claim(phases, index)
            if creator is not None:
                return None
            if false_claim:
                raise ValueError(false_claim) from None
            raise

    def _sibling_repos(self) -> list[Path]:
        """The environment's other repos with a kc manifest: every git
        checkout beside the invoking repo (a `.git` file is a worktree, still
        a checkout) that carries `.kubecoder/project.yaml`. In a KubeCoder
        pod every repo of the environment is checked out side by side under
        /work — the layout preflight's sync walks and `../Repo` Targets
        already assume."""
        primary = self.repo_root.resolve()
        try:
            beside = sorted(self.repo_root.parent.iterdir())
        except OSError:
            return []
        return [d.resolve() for d in beside
                if d.is_dir() and d.resolve() != primary
                and (d / ".git").exists()
                and (d / ".kubecoder" / "project.yaml").is_file()]

    def _sibling_component_owners(self) -> dict[str, list[Path]]:
        """Component name → the sibling repos whose `kc project list` has it.

        Read only once a Target misses the invoking repo's own set, and kept
        until `_load_plan` re-reads the manifests. kc reads each manifest,
        from that repo's root, as it does the invoking one. A sibling kc
        cannot list is skipped with a log line and named in the not-found
        error, never a bail: the name the plan wants may live in another
        sibling, and one that does not stays a plan problem the plan's
        author can fix."""
        if self._sibling_owners is None:
            owners: dict[str, list[Path]] = {}
            self._siblings_listed, self._siblings_unlisted = [], []
            for sibling in self._sibling_repos():
                try:
                    components = kc_environment.load_project_dirs(sibling)
                except Bailout as e:
                    self._siblings_unlisted.append(sibling.name)
                    self.log(f"sibling components: {sibling.name} skipped — "
                             f"{e.details}")
                    continue
                self._siblings_listed.append(sibling.name)
                for name, cwd in components.items():
                    owners.setdefault(name, []).append(sibling)
                    self._sibling_dirs[str(sibling), name] = cwd
            self._sibling_owners = owners
        return self._sibling_owners

    def _creating_repo(self, phases: list[Phase], index: int) -> Path | None:
        """The repo phase `index` registers its `Creates:` components in: the
        one its Target will resolve to when it runs, resolved here with
        nothing cloned or checked, so a done phase's is told as well. None
        for a Target that names no one repo."""
        phase = phases[index]
        target = phase.target or ""
        if github_target.is_github(target):
            try:
                return github_target.clone_path(target).resolve()
            except ValueError:
                return None
        if is_repo_path(target):
            return (self.repo_root / target).resolve()
        if target in self.project_dirs or target in phase.creates:
            return self.repo_root.resolve()
        for earlier in reversed(range(index)):
            if target in phases[earlier].creates:
                return self._creating_repo(phases, earlier)
        owners = self._sibling_component_owners().get(target, [])
        return owners[0] if len(owners) == 1 else None

    def _creates_clash(self, phases: list[Phase], index: int
                       ) -> tuple[Phase, Path, list[Path]] | None:
        """For a phase whose Target is a component the plan declares with
        `Creates:`, where another repo already has one of that name
        (AIWF-332): (the declaring phase, the repo it creates it in, the
        repos that have the name now). None where that repo alone has it, or
        none does yet. 3DHouse slice 001's P1 was to generate the app and
        its `root`, and the deploy repo beside it already had a `root`: the
        dry run resolved three phases of app work there and passed.

        Several siblings with the name are a clash like one. The invoking
        repo's own component is one too where a phase before this creates
        its namesake in a sibling, since this phase may mean either. Its
        `root` never is: a phase that gives a sibling its first manifest
        declares one (plan-template.md), and `Target: root` is this repo's.

        The declaring phase is, of those up to this one, the last that
        creates the name in the invoking repo, which shadows the rest, else
        the last. With none up to this one, it is the first after it, unless
        the invoking repo has the name itself: it keeps meaning that one."""
        target = phases[index].target or ""
        own = target in self.project_dirs
        if is_repo_path(target) or (own and target == ROOT_COMPONENT):
            return None
        claims = [i for i, p in enumerate(phases) if target in p.creates]
        claims = ([i for i in claims if i <= index]
                  or ([] if own else claims[:1]))
        if not claims:
            return None
        here = self.repo_root.resolve()
        homes = [(phases[i], self._creating_repo(phases, i)) for i in claims]
        claimer, home = next((c for c in reversed(homes) if c[1] == here),
                             homes[-1])
        having = ([here] if own
                  else self._sibling_component_owners().get(target, []))
        if home is None or all(repo == home for repo in having):
            return None
        return claimer, home, having

    def _clash_problem(self, phase: Phase, claimer: Phase, home: Path,
                       having: list[Path]) -> str:
        """The plan problem for `phase`'s Target in a `_creates_clash`: both
        paths, and the Target to write for each repo it could mean. Nearly
        every repo has a `root`, so a new repo beside one meets this at
        once."""
        def spelled(repo: Path) -> str:
            if repo.parent == self.repo_root.resolve().parent:
                return f"`Target: ../{repo.name}`"
            named = claimer.target or ""
            return f"`Target: {named if is_repo_path(named) else repo}`"

        who = "it" if claimer is phase else f"phase P{claimer.id}"
        problem = (
            f"Target `{phase.target}` is already a component of "
            f"{' and '.join(str(repo) for repo in having)}, and {who} "
            f"declares `Creates: {phase.target}` in {home}. The name alone "
            "does not say which repo this phase works in, so write the "
            "repo's path as its Target: "
            + " or ".join(dict.fromkeys(map(spelled, [home, *having])))
            + ". A `Creates:` line stays as it is")
        if claimer.done and home not in having:
            problem += (f". P{claimer.id} is stamped ✅ DONE and `kc project "
                        f"list` in {home} does not know that component: "
                        "register it in that manifest if a phase needs it")
        return problem

    def _component_target(self, name: str, root: Path, cwd: Path | None,
                          ruled: bool) -> ResolvedTarget:
        """Component `name` of the repo at `root` as a Target. One whose `cwd`
        lies outside that repo is none (AIWF-337): the phase would be branched,
        reviewed and pushed in the repo that lists it. Its suite is still a row
        of the full test run there, so a ruling may name it (`ruled`)."""
        away = (held_elsewhere.outside({name: cwd}, root)
                if cwd is not None and not ruled else {})
        if away:
            raise held_elsewhere.FilesElsewhere(held_elsewhere.refusal(
                name, Path(root), away[name], self.repo_root))
        return ResolvedTarget(name, "project", root,
                              component_gate_argv(name), root)

    def _resolve_target(self, target: str, creates: Sequence[str] = (),
                        held: bool = False, ruled: bool = False
                        ) -> ResolvedTarget:
        """A `kc project list` component, a sibling repo path, or a GitHub
        repo (`github:<owner>/<repo>`, cloned into the scratch root by
        `github_target.ensure_clone` and a sibling path from then on).
        Raises ValueError with a fix-it message for anything else.

        The invoking repo's components come first and shadow any sibling's
        (every repo has a `root`, and `Target: root` means this one's). A
        bare name that misses them is looked up in the sibling repos'
        components: found in exactly one, it is that repo's component —
        branched, merged and pushed there like a sibling path, gated per
        component from that repo's root; found in several, the plan has to
        say which repo.

        A component whose files another repo holds is refused, wherever it is
        listed, but for a ruling's target (`ruled`, `_component_target`).

        `creates` is the caller's phase's own `Creates:` declarations: a phase
        that registers its own target resolves optimistically, because the
        executor registers the component mid-phase and the gate runs after —
        by then the argv below is right. `_run_phase` and the run's plan
        check (`_pending_root`) pass it; every other caller (push holds, the
        dry run) stays strict. The optimism is the invoking repo's: a
        component a phase registers in a sibling is declared on that phase
        (`Target: ../Repo`, `Creates:`), and the later phases that target it
        resolve here once it is listed.

        `held` is a `## Push holds` entry's resolution (`_push_holds`, the
        dry run). A run commits to a held repo whether or not a phase
        targets it — a ledger phase's `/work/scratch` clones are targeted by
        none — so a held GitHub clone that exists is the run's own: checked,
        never synced, as `_owns_clone` makes a Target's. Synced, it is
        refused for the commits origin lacks once the run has committed
        there, and the hold becomes a plan structure error. A held clone
        that does not exist yet is cloned, as for a Target."""
        self_created = target in creates and not is_repo_path(target)
        if target in self.project_dirs or self_created:
            return self._component_target(
                target, self.repo_root, self.project_dirs.get(target), ruled)
        if github_target.is_github(target):
            # Cloned (or synced) once; from here it is a sibling path.
            owned = self._owns_clone(target) or (
                held and github_target.clone_path(target).exists())
            path = github_target.ensure_clone(target, owned=owned)
            return self._repo_path_target(target, path.resolve())
        if target.startswith(("../", "/")):
            path = (self.repo_root / target).resolve() \
                if not target.startswith("/") else Path(target)
            return self._repo_path_target(target, path)
        owners = self._sibling_component_owners().get(target, [])
        if len(owners) == 1:
            return self._component_target(
                target, owners[0],
                self._sibling_dirs.get((str(owners[0]), target)), ruled)
        if owners:
            # one that lists it over another repo's files is not the one to name
            own = [r for r in owners if not held_elsewhere.outside(
                {target: self._sibling_dirs[str(r), target]}, r)]
            raise ValueError(
                f"Target `{target}` is a component of several sibling repos "
                f"({', '.join(r.name for r in owners)}) — write the repo "
                f"path instead (`../{(own or owners)[0].name}`)")
        searched = ", ".join(self._siblings_listed) or "none"
        if self._siblings_unlisted:
            searched += ("; `kc project list` failed in "
                         + ", ".join(self._siblings_unlisted))
        raise ValueError(
            f"Target `{target}` is neither a `kc project list` component "
            f"({', '.join(sorted(self.project_dirs)) or 'none found'}) nor "
            "a sibling repo path (`../Repo`), and no sibling repo's "
            f"components have it (siblings searched: {searched})")

    @staticmethod
    def _repo_path_target(target: str, path: Path) -> ResolvedTarget:
        """A whole repo at `path` as a Target — a sibling path, or a GitHub
        target's clone. One that is missing because config.yaml declares it
        and the pod has not cloned it raises TargetNotCloned; kc is asked
        only then, and when it cannot answer the plain messages stand."""
        if not path.is_dir() or not (path / ".git").exists():
            message = not_cloned_message(target, path)
            if message:
                raise TargetNotCloned(message)
        if not path.is_dir():
            raise ValueError(f"Target `{target}` is not an existing "
                             "directory")
        if not (path / ".git").exists():
            raise ValueError(f"Target `{target}` is not a git repo")
        # A sibling with its own manifest gates through kc from its own
        # root; one without has no deterministic gate — the reviewer is
        # told the state is unverified. The manifest is looked for at gate
        # time, in the phase's tree (`ResolvedTarget.gate_argv`).
        return ResolvedTarget(target, "sibling", path, None, path,
                              manifest_gate=True)

    def _owns_clone(self, target: str) -> bool:
        """Is this GitHub target's clone one of this slice's run's repos
        (`state["bases"]`)? Then its base may carry the run's merged,
        unpushed phases, and resolution checks the clone without syncing
        it. A dry run holds no state of its own and reads the run's from
        disk, so one started mid-run leaves the live run's clone alone."""
        try:
            key = str(github_target.clone_path(target).resolve())
        except ValueError:
            return False
        state = self.state or _read_json(self.state_path)
        bases = state.get("bases") if isinstance(state, dict) else None
        return isinstance(bases, dict) and key in bases

    def _spec_target(self) -> str:
        """The spec repo as a plan's `Target:` names it."""
        return self._path_target(self.spec_root)

    def _path_target(self, root: Path) -> str:
        """The repo at `root` as a plan's `Target:` names it: its path from
        the stage repo, `../<Repo>`."""
        rel = os.path.relpath(root, self.repo_root.resolve())
        return rel if rel.startswith("../") else str(root)

    @staticmethod
    def _target_text(named) -> str:
        """A Target as an agent wrote it, bare; "" for anything but text."""
        return (named.strip().strip("`").strip() if isinstance(named, str)
                else "")

    def _known_target(self, named, ruled: bool = False) -> str | None:
        """`named` as a plan's `Target:` line would carry it, or a ruling
        (`ruled`), where it is one the driver resolves; None where it is
        not."""
        text = self._target_text(named)
        if not text:
            return None
        try:
            self._resolve_target(text, ruled=ruled)
        except (ValueError, Bailout):
            return None
        return text
