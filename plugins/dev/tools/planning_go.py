#!/usr/bin/env python3
"""The gate before exit 0: the review's verdict is on file, the plan parses as run_loop.py's phase
queue and cites no scratch clone, and this environment has the tools, the services and the secrets
it takes to run the plan.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import os
import re
from pathlib import Path

import github_target
import kc_environment
import loop_basics
import run_needs
from gate_commands import ResolvedTarget
from loop_basics import _read_json
from plan_phases import is_repo_path, parse_plan
from plan_rulings import parse_rulings
from planning_basics import VERDICTS, Bailout
from planning_scratch import scratch_citations, scratch_details

# The secrets an environment's `.kubecoder/config.yaml` declares, held against
# the pod's at GO (AIWF-331). RecipeImportServer slice 003's planning pushed
# three `secrets:` entries, and nothing noticed that its own pod, started
# before them, had none: the plan-writer found out by running `env`. The two
# keys are KubeCoder's: `secrets:`, a mapping of a variable's name to a catalog
# key, and `secretFiles:`, a list of catalog keys, each a file of that name in
# SECRET_FILES_DIR. `kc env describe` lists neither, so the pod is asked
# itself, for the variable's name and the file's path alone: no value is read.
SECRET_ITEM_RE = re.compile(r"[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?\s*:(?:\s|$)")
SECRET_FILES_DIR = Path("/run/secrets")


def config_secrets(text: str) -> tuple[set[str], set[str]]:
    """The secrets an environment's `.kubecoder/config.yaml` declares: the
    variables its `secrets:` mapping names, and the catalog keys its
    `secretFiles:` list names. The line scan `kc_environment.config_services`
    makes: comments skipped, each key's lines ending at the next top-level
    key."""
    names: set[str] = set()
    files: set[str] = set()
    key = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            key = stripped.split("#")[0].strip()
        elif key == "secrets:":
            if match := SECRET_ITEM_RE.match(stripped):
                names.add(match.group(1))
        elif key == "secretFiles:":
            if match := kc_environment.SERVICE_ITEM_RE.match(stripped):
                files.add(match.group(1))
    return names, files


def secrets_check(rulings: list, host_root: Path, relaunch: str) -> str | None:
    """The missing-secrets message (a bail's `details`), None when the pod has
    every secret the host's environment config declares. The host's alone, as
    for services: its config is the pod's. It is held whatever the plan
    targets, since a secret reaches every command the pod runs and nothing
    says which of them needs it, unless the rulings waive the host whole
    (`run_needs.tools_waived`). A variable set to an empty value counts as set:
    a restart, the fix this names, would not change it."""
    host = Path(host_root).resolve()
    config = host / kc_environment.ENV_CONFIG_REL
    names, files = config_secrets(loop_basics._read_text(config))
    missing = [f"- {name} — declared under `secrets:`, not set in this pod"
               for name in sorted(names) if name not in os.environ]
    missing += [f"- {SECRET_FILES_DIR / key} — declared under `secretFiles:`, "
                "not in this pod"
                for key in sorted(files)
                if not (SECRET_FILES_DIR / key).exists()]
    if not missing or run_needs.tools_waived(host, rulings):
        return None
    return "\n".join([
        f"{config} declares secrets this pod does not have (it predates those "
        "lines; `kc env restart` applies them):", *missing,
        "The restart ends every session in the environment, so this is the "
        f"operator's; {relaunch}. To plan without them instead, waive the "
        "repo's gates in plan.md's `## Driver rulings` (`gate`, and `accept` "
        "for lint and build)."])


class PlanningGo:
    """`PlanLoop`'s exit-0 gate."""

    def _verify_review_on_file(self) -> None:
        """Exit 0 is refused without a reviewer verdict on file: the review
        is the only check of the plan against slice.md. The exit-0 path
        re-reads the verdict from disk rather than trusting its own state."""
        r = self.state.get("pending_review") or self.state["review_rounds"]
        verdict = _read_json(
            self.slice_dir / f"plan_review_result_r{r}.json")
        if not verdict or verdict.get("outcome") not in \
                VERDICTS["plan-reviewer"]:
            raise Bailout(
                "protocol_failure",
                details=f"phase is done but plan_review_result_r{r}.json "
                        "does not hold a reviewer verdict — exit 0 is "
                        "refused without the review on file")

    def _verify_plan_parses(self) -> None:
        """The GO'd plan must be the queue run_loop.py can drive, citing no
        scratch clone (scratch_citations)."""
        try:
            text = self.plan_path.read_text()
        except OSError as e:
            raise Bailout("plan_doc",
                          details=f"plan.md unreadable at GO: {e}") from None
        phases, errors = parse_plan(text)
        if errors:
            raise Bailout(
                "plan_doc",
                details="the GO'd plan does not parse as a phase queue:\n"
                        + "\n".join(f"- {e}" for e in errors))
        if not phases:
            raise Bailout("plan_doc",
                          details="the GO'd plan contains no "
                                  "`### P<id> — <title>` phases")
        hits = scratch_citations(text)
        if hits:
            raise Bailout("plan_doc", details=scratch_details(
                "the GO'd plan cites a scratch clone", hits))
        self._verify_environment(phases, text)

    def _verify_environment(self, phases: list, text: str) -> None:
        """The GO'd plan's Target repos must not call a tool container this
        pod does not run, nor the host declare a service it does not run
        (another Target repo's are named to the fix round of a gate gone
        red there) (`run_needs.tools_check` and `run_needs.services_check`,
        the run loop's own startup checks), nor a secret it does not have
        (`secrets_check`, this loop's alone) — asked now, while the slice is
        with the operator, rather than when the run loop starts it. A Target maps to
        its repo as `_held_repo_name` maps it, without kc; a GitHub target
        not cloned yet is skipped (the run loop checks its clone)."""
        roots = [root for phase in phases
                 if not phase.done and phase.target
                 and (root := self._target_root(phase.target)) is not None]
        rulings, _ = parse_rulings(text)
        resolved = []
        for ruling in rulings:
            if ruling.kind == "merge":   # a phase, not a target
                continue
            root = self._target_root(ruling.target)
            if root is not None:
                kind = ("sibling" if is_repo_path(ruling.target)
                        else "project")
                resolved.append((ruling, ResolvedTarget(
                    ruling.target, kind, root, None, root)))
        relaunch = "rerun the plan loop once the environment runs them"
        details = run_needs.tools_check(roots, resolved, self.repo_root,
                                        self.log, relaunch=relaunch)
        if details:
            raise Bailout("missing_tools", details=details)
        details = run_needs.services_check(roots, resolved, self.repo_root,
                                           self.log, relaunch=relaunch)
        if details:
            raise Bailout("missing_services", details=details)
        details = secrets_check(resolved, self.repo_root, "rerun the plan "
                                "loop once the environment has them")
        if details:
            raise Bailout("missing_secrets", details=details)

    def _target_root(self, target: str) -> Path | None:
        """The repo a Target lands in, as `_held_repo_name` reads it — None
        for a GitHub target whose clone is not on disk."""
        if github_target.is_github(target):
            try:
                path = github_target.clone_path(target)
            except ValueError:
                return None
            return path if path.is_dir() else None
        if target.startswith("/"):
            return Path(target)
        if target.startswith("../"):
            return (self.repo_root / target).resolve()
        return self.repo_root
