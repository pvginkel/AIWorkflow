#!/usr/bin/env python3
"""The checks on `.aiworkflowrc`: it loads, its pointers are set and point at something, what its
tables name exists, a lease's directory, a glob's files, a component, a checkout, and the command
that says what each app uses gives an answer. project_config.py has the schema.

A phase the project switched off is not checked: its pointer is absent by contract, and checking
it would make an optional phase mandatory again.
"""

from pathlib import Path

import app_changes
import loop_git
import preflight_kc
import project_config
from preflight_answer import CONFIG_FIX, CONTRACT_DOC, fail, note
from preflight_git import _git

# Each pointer the config can carry: what it points at, whether that is a
# directory, and the TOML that sets it. The `when` field names the switch that
# makes it required — None meaning "always, for this profile".
POINTERS = {
    "spec_repo": ("the spec/slices repo (a directory)", True,
                  'spec_repo = "<path>"'),
    "design_philosophy": ("the project's design-philosophy / change-discipline "
                          "doc (a file)", False,
                          'design_philosophy = "<path>"'),
    "test_phase.strategy": ("the project's slice-testing-strategy doc (a file)",
                            False, '[test_phase]\n    strategy = "<path>"'),
    "doc_phase.plan": ("the project's slice-doc-plan doc (a file)", False,
                       '[doc_phase]\n    plan = "<path>"'),
}


def load_config(root: Path) -> project_config.ProjectConfig:
    """The config itself is a contract check: absent, unparseable or naming an
    unknown key all bail with the schema in the message."""
    try:
        return project_config.load(root)
    except project_config.ConfigError as e:
        fail(1, "config", str(e), CONFIG_FIX)


def check_pointer(cfg: project_config.ProjectConfig, key: str) -> None:
    """One `.aiworkflowrc` pointer: set, and its target on disk."""
    what, expect_dir, snippet = POINTERS[key]
    target = {
        "spec_repo": cfg.spec_repo,
        "design_philosophy": cfg.design_philosophy,
        "test_phase.strategy": cfg.test_strategy,
        "doc_phase.plan": cfg.doc_plan,
    }[key]
    if target is None:
        fail(1, key, f"Missing required `{key}` in {cfg.path}.",
             f"Add it, pointing at {what}:\n\n"
             f"    {snippet}\n\n"
             f"The full project contract is {CONTRACT_DOC}.")
    ok = target.is_dir() if expect_dir else target.is_file()
    if not ok:
        kind = "directory" if expect_dir else "file"
        fail(1, key,
             f"`{key}` in {cfg.path} points to {target}, which is not an "
             f"existing {kind}.",
             f"Correct the path (the project contract: {CONTRACT_DOC}).")


def check_phase_pointers(cfg: project_config.ProjectConfig) -> None:
    """The two optional phases: checked only when the project runs them. A
    phase switched off has no procedure doc to point at, by contract."""
    if cfg.test_phase:
        check_pointer(cfg, "test_phase.strategy")
    if cfg.doc_phase:
        check_pointer(cfg, "doc_phase.plan")


def check_devlock(cfg: project_config.ProjectConfig) -> None:
    """A named lease must be somewhere the driver can create it. The lock file
    itself is created on demand (its content is irrelevant — the flock is on
    the inode), so only its directory has to exist; a typo'd path would
    otherwise take a lock nothing else contends for, coordinating nothing.

    Where the run loop takes a moved origin (`takes_origin`, with a lease or
    without) and no `[migrations]` says what a migration is, a note: the loop
    cannot tell a repo where both sides add migrations, whose origin it would
    leave out."""
    if cfg.devlock_lease is not None \
            and not cfg.devlock_lease.parent.is_dir():
        fail(1, "devlock",
             f"`devlock.lease` in {cfg.path} resolves to "
             f"{cfg.devlock_lease}, whose directory does not exist.",
             f"Point it at a directory that exists: the lease is relative to "
             f"the spec repo and must sit where every contending repo can see "
             f"it (the project contract: {CONTRACT_DOC}).")
    if cfg.takes_origin and not cfg.migration_paths:
        note("devlock",
             f"{cfg.path} has no `[migrations]` table, so the run loop, which "
             "takes a moved origin in before it pushes, takes it whatever "
             "migrations both sides carry")


def check_migrations(root: Path, cfg: project_config.ProjectConfig) -> None:
    """Each of `migrations.paths` must match a file the repo tracks: the
    run loop runs the migration check when a phase's diff adds a file under
    one, so a typo'd glob is a check that silently never runs (AIWF-140).
    The command itself is not run here — it is the phase gate's, on a tree
    that holds a new migration."""
    if not cfg.migration_paths:
        return
    for glob, spec in zip(cfg.migration_paths,
                          loop_git.glob_pathspecs(cfg.migration_paths),
                          strict=True):
        listed = _git(["-C", str(root), "ls-files", "--", spec])
        if listed.returncode != 0:
            fail(1, "migrations",
                 f"`git ls-files` refused `{glob}` from `migrations.paths` in "
                 f"{cfg.path} as a pathspec.",
                 f"Correct the glob (the project contract: {CONTRACT_DOC}).",
                 (listed.stderr or listed.stdout).strip())
        if not listed.stdout.strip():
            fail(1, "migrations",
                 f"`{glob}` in `migrations.paths` in {cfg.path} matches no "
                 f"file {root} tracks, so no phase would ever run the "
                 "migration check.",
                 "Correct the glob — relative to the repo root, `*` within a "
                 "directory and `**/` across them — or delete `[migrations]` "
                 f"(the project contract: {CONTRACT_DOC}).")


def check_component_paths(root: Path,
                          cfg: project_config.ProjectConfig) -> None:
    """Each `[[component_paths]]` entry must name a component kc lists
    whose cwd is the repo root — the run loop's phase gate honours no other
    and passes over it silently — and each of its globs must match a file
    the repo tracks: a typo'd glob is a gate that never fires (AIWF-243)."""
    if not cfg.component_paths:
        return
    listed = {entry["name"]: entry.get("cwd")
              for entry in preflight_kc.list_components(root, "component_paths")}
    for component, globs in cfg.component_paths:
        if component not in listed:
            fail(1, "component_paths",
                 f"`[[component_paths]]` in {cfg.path} names `{component}`, "
                 "which `kc project list` does not list, so no phase gate "
                 "would ever run it for the files it names.",
                 "Name a component the manifest lists, or delete the entry "
                 f"(the project contract: {CONTRACT_DOC}).")
        cwd = listed[component]
        if not cwd or Path(cwd).resolve() != root.resolve():
            fail(1, "component_paths",
                 f"`[[component_paths]]` in {cfg.path} names `{component}`, "
                 f"whose cwd is {cwd}, not the repo root {root}: a component "
                 "deeper in the repo already takes the files under its cwd, "
                 "and only one at the repo root names its paths.",
                 "Delete the entry, or name a component whose cwd is the "
                 f"repo root (the project contract: {CONTRACT_DOC}).")
        for glob, spec in zip(globs, loop_git.glob_pathspecs(globs),
                              strict=True):
            matched = _git(["-C", str(root), "ls-files", "--", spec])
            if matched.returncode != 0:
                fail(1, "component_paths",
                     f"`git ls-files` refused `{glob}` from the `paths` of "
                     f"`{component}` in `[[component_paths]]` in {cfg.path} "
                     "as a pathspec.",
                     f"Correct the glob (the project contract: "
                     f"{CONTRACT_DOC}).",
                     (matched.stderr or matched.stdout).strip())
            if not matched.stdout.strip():
                fail(1, "component_paths",
                     f"`{glob}` in the `paths` of `{component}` in "
                     f"`[[component_paths]]` in {cfg.path} matches no file "
                     f"{root} tracks, so no phase would ever gate "
                     f"`{component}` for it.",
                     "Correct the glob — relative to the repo root, `*` "
                     "within a directory and `**/` across them — or delete "
                     f"it (the project contract: {CONTRACT_DOC}).")


def check_delivery(cfg: project_config.ProjectConfig) -> None:
    """Each `[[delivery.repos]]` path must be the root of a git checkout: a
    typo'd path is a repo whose commands silently never run, since the run
    loop looks a repo's up by its root. The commands themselves are not run
    here — they are the delivery's, on commits about to be pushed."""
    for entry in cfg.delivery:
        if entry.root != cfg.root.resolve() \
                and not (entry.root / ".git").exists():
            fail(1, "delivery",
                 f"`[[delivery.repos]]` in {cfg.path} names {entry.root}, "
                 "which is not a git checkout, so its commands would never "
                 "run.",
                 "Correct its `path` — absolute or relative to the repo root, "
                 "and the root of the checkout — or clone the repo there, or "
                 f"delete the entry (the project contract: {CONTRACT_DOC}).")


def check_apps(root: Path) -> None:
    """The command of `[apps] libraries` must give an answer that keeps the
    contract, on the tree and by the file as the sync left them. A run goes on
    without one, so there only a line of its log would tell of a command that
    never spares an app."""
    try:
        app_changes.libraries(root)
    except app_changes.NoAnswer as e:
        fail(1, "apps",
             f"Nobody can tell what the apps of {root} use, so a run would "
             f"spare none of them: {e}.",
             "Correct the command until it answers as the project contract "
             "says (§ The libraries an app uses), or delete the key: "
             f"{CONTRACT_DOC}.", e.output)
