#!/usr/bin/env python3
"""Preflight — the gate a pipeline command runs as step one.

Profiles (``--for triage|plan|run``) check exactly what that command needs. The
run profile is the full gate; the runner does NOT re-run preflight, so
``/dev:run-slice`` is where a broken project is caught.

Contract, expressed over `kc` primitives plus the repo's `.aiworkflowrc` (see
${CLAUDE_PLUGIN_ROOT}/docs/project-contract.md and `project_config.py` for the
schema):

| Check                                                                    | triage | plan | run |
|--------------------------------------------------------------------------|:------:|:----:|:---:|
| kc on PATH                                                               |   x    |  x   |  x  |
| Control plane healthy (kc status)                                        |        |  x   |  x  |
| Manifest valid (kc project list >=1 component, no app called `github`)   |        |  x   |  x  |
| `.aiworkflowrc` present and valid                                        |   x    |  x   |  x  |
| `spec_repo` set, directory exists                                        |   x    |  x   |  x  |
| Retired spec-tree guard removed (spec repo)                              |   x    |  x   |  x  |
| `design_philosophy` set, file exists                                     |        |      |  x  |
| `test_phase.strategy` set + exists, when on                              |        |      |  x  |
| `doc_phase.plan` set + exists, when on                                   |        |      |  x  |
| `devlock.lease` resolvable, when set                                     |        |      |  x  |
| Each `migrations.paths` glob matches, when set                           |        |      |  x  |
| Each `[[component_paths]]` listed at the root, its globs match, when set |        |      |  x  |
| Each `[[delivery.repos]]` path is a git checkout, when set               |        |      |  x  |
| Declared Target repos cloned (`--slice` only)                            |        |  x   |  x  |
| Clean working tree                                                       |        |      |  x  |
| Synced with origin (ff / rebase; refuse dirty)                           |        |  x*  |  x  |
| Every `needs:` slice completed (`--slice` only)                          |        |  x   |     |
| Nothing over the `[refactor]` bars, when set (run: a warning only)       |        |  x   |  x  |
| The command of `[apps] libraries` gives an answer, when set              |        |      |  x  |
| No kc-`shared` repo's manifest declares a setup (a warning only)         |        |      |  x  |
| Baseline `kc project setup`, then `kc project build`                     |        |      |  x  |

* Planning blocks only on the repos it may touch: the target repo, the spec
repo, and every repo a Target of the `--slice` plan names (preflight_sync.py).

This file is the command, with the checks of each profile in their order. What
a check does stands in a module by its subject, `preflight_<subject>.py`, whose
docstring says what is in it, and preflight_answer.py has how each of them
answers.

Three steps *act* rather than check. The sync pulls a clean base onto its own
origin, which destroys nothing. The guard removal deletes the pre-commit hook
an older plugin installed in the spec repo's git dir — only a hook carrying the
guard's marker; anyone else's is left alone. Under run, the baseline's `kc
project setup` installs what the repo's lockfiles ask for before the build.

**Silent on success** (exit 0) — but for the notes: a line when it removed that
hook, a `warning:` line under plan for each repo the sync passed over (*,
above), and under run one with what the refactor check found, one for each
kc-`shared` repo whose manifest declares a setup, which no phase worktree gets
(`check_shared_setup`), one when the run loop takes a moved origin and no
`[migrations]` names the project's (`check_devlock`), and one when the
baseline's setup was red or timed out and its build green. A failure stops
at the first check that fails, its message on stderr; with `--json`, stdout
carries one object instead, pass or fail, for a stage to render into an
`action` document (docs/preflight.md, "Output"). Exit codes:

    0  pass
    1  contract violation (the project must fix something)
    2  environment broken (kc missing / control plane down / not in a git repo)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preflight_answer  # noqa: E402
import preflight_config  # noqa: E402
import preflight_git  # noqa: E402
import preflight_kc  # noqa: E402
import preflight_refactor  # noqa: E402
import preflight_repos  # noqa: E402
import preflight_slice  # noqa: E402
import preflight_sync  # noqa: E402
import project_config  # noqa: E402
from preflight_answer import Failure  # noqa: E402
from preflight_slice import strict_repos  # noqa: E402

# Triage deliberately has no `kc_status`: it dispatches nothing and touches no
# kc surface — it is intake, doable without the repo. Gating it on live
# controller reachability would fail work that needs none of it.
PROFILES = {
    "triage": ["kc", "config", "spec_repo", "spec_tree_guard"],
    "plan": ["kc", "kc_status", "manifest", "config", "spec_repo",
             "spec_tree_guard", "targets_cloned", "synced", "ready_to_plan",
             "refactor"],
    "run": ["kc", "kc_status", "manifest", "config", "spec_repo",
            "spec_tree_guard", "design_philosophy", "phase_pointers",
            "devlock", "migrations", "component_paths", "delivery",
            "targets_cloned", "clean_tree", "synced", "refactor", "apps",
            "shared_setup", "baseline_build"],
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--for", dest="profile", required=True,
                        choices=sorted(PROFILES), help="which command's profile to run")
    parser.add_argument("--slice", metavar="N|NAME|PATH",
                        help="plan and run: the slice (its number, its "
                             "folder's name or its folder's path) "
                             "whose plan's Targets must not name a repo the "
                             "environment declares and has not cloned; under "
                             "plan, its Targets may also block the sync")
    parser.add_argument("--json", action="store_true",
                        help="print one JSON object on stdout, pass or fail: "
                             "the notes, and a failure's check, fact, fix "
                             "and output")
    args = parser.parse_args()
    if args.slice is not None and args.profile not in ("plan", "run"):
        parser.error("--slice applies to --for plan and --for run only")
    if not args.json:
        run_profile(args)
        return
    preflight_answer.NOTES = []
    try:
        try:
            cfg = run_profile(args)
        except Failure as failure:
            report = {"result": "fail", "profile": args.profile,
                      **failure.data(), "notes": preflight_answer.NOTES}
            print(json.dumps(report, indent=2))
            raise
        report = {"result": "pass", "profile": args.profile, "notes": preflight_answer.NOTES}
        if args.profile == "run" and cfg is not None:
            # What the run's pushes are, for the stage that asks before a
            # push that deploys while Pilot's auto pilot is off.
            report["push"] = {"enabled": cfg.push, "deploys": cfg.push_deploys,
                              "deploys_stated": cfg.push_deploys_stated}
            # That the run's phase gates select their tests; no key where
            # they run them all.
            if cfg.gate_selection:
                report["phase_gate"] = {"selection": True}
            # The same of its gates after the full test run.
            if cfg.doc_gate_selection:
                report["doc_gate"] = {"selection": True}
            # That the run takes a moved origin before it pushes; no key
            # where it takes none.
            if cfg.takes_origin:
                report["devlock"] = {"take_origin": True}
            # The repos that name each command of `[delivery]`; no key for a
            # command none names, nor without the table.
            if cfg.delivery or cfg.delivery_others:
                named = {command: [entry.root.name for entry in cfg.delivery
                                   if getattr(entry, command)]
                         for command in ("before", "push", "follow")}
                report["delivery"] = {
                    **{command: repos for command, repos in named.items()
                       if repos},
                    # and whether a repo with no entry has its push checked
                    "others": bool(cfg.delivery_others)}
        print(json.dumps(report, indent=2))
    finally:
        preflight_answer.NOTES = None


def run_profile(args) -> project_config.ProjectConfig | None:
    """The profile's checks in order; a Failure at the first that fails.
    Returns the project's config, where the profile loads it."""
    checks = PROFILES[args.profile]

    # kc first (env gate), before anything that shells out to it; the control
    # plane next — both are environment, and neither needs the repo.
    if "kc" in checks:
        preflight_kc.check_kc()
    if "kc_status" in checks:
        preflight_kc.check_kc_status()
    root = preflight_git.repo_root()
    if "manifest" in checks:
        preflight_kc.check_manifest(root)
    cfg = preflight_config.load_config(root) if "config" in checks else None
    if "spec_repo" in checks:
        preflight_config.check_pointer(cfg, "spec_repo")
    if "spec_tree_guard" in checks:
        preflight_repos.remove_spec_tree_guard(cfg)
    if "design_philosophy" in checks:
        preflight_config.check_pointer(cfg, "design_philosophy")
    if "phase_pointers" in checks:
        preflight_config.check_phase_pointers(cfg)
    if "devlock" in checks:
        preflight_config.check_devlock(cfg)
    if "migrations" in checks:
        preflight_config.check_migrations(root, cfg)
    if "component_paths" in checks:
        preflight_config.check_component_paths(root, cfg)
    if "delivery" in checks:
        preflight_config.check_delivery(cfg)
    if "targets_cloned" in checks:
        preflight_slice.check_targets_cloned(root, cfg, args.slice)
    if "clean_tree" in checks:
        preflight_repos.check_clean_tree(root, cfg)
    if "synced" in checks:
        strict = (strict_repos(root, cfg, args.slice)
                  if args.profile == "plan" else None)
        preflight_sync.check_synced(root, cfg, strict)
    if "ready_to_plan" in checks:
        preflight_slice.check_ready_to_plan(cfg, args.slice)
    if "refactor" in checks:
        preflight_refactor.check_refactor(root, planning=args.profile == "plan")
    if "apps" in checks:
        preflight_config.check_apps(root)
    if "shared_setup" in checks:
        preflight_kc.check_shared_setup()
    if "baseline_build" in checks:
        preflight_kc.check_baseline_build(root)
    # Silent on success, but for the notes.
    return cfg


if __name__ == "__main__":
    main()
