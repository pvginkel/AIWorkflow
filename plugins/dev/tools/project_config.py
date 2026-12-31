#!/usr/bin/env python3
"""The project config — `.aiworkflowrc` at the target repo root.

One file per repo carries every fact the pipeline reads about a project: where
its spec repo is, which procedure docs its phases execute, and which phases it
runs at all. It replaced four machine-read `CLAUDE.md` lines, which put the same
facts in a file every agent loads every turn and left the pipeline with two
config surfaces once phases became optional.

TOML, parsed with `tomllib` (read-only, stdlib). Nothing writes this file —
`/dev:onboard` scaffolds it and the operator maintains it by hand.

    spec_repo = "../KestrelSpecs"
    design_philosophy = "docs/conventions/change-discipline.md"

    [test_phase]
    enabled = true
    strategy = "docs/operations/slice-test-plan.md"

    [doc_phase]
    enabled = true
    plan = "docs/operations/slice-doc-plan.md"

    [devlock]
    lease = "scripts/.devlock.lock"
    take_origin = true

    [push]
    enabled = true
    deploys = true

    [migrations]
    paths = ["backend/app/migrations/versions/*.py"]
    check = "<a command that exits 0 while the migrations have one head>"

    [progress]
    gate_mark_minutes = 40

    [phase_gate]
    selection = true

    [doc_gate]
    selection = true

    [refactor]
    max_lines = 1000
    paths = ["**/*.py", "**/*.ts", "**/*.md"]
    exclude = ["backend/alembic/**"]
    spec_paths = ["design/database.md", "design/database/**/*.md"]

    [[file_classes]]
    class = "generated"
    paths = ["backend/openapi-cache/**"]

    [[component_paths]]
    component = "architecture"
    paths = ["*/architecture.yaml"]

    [apps]
    libraries = "<a command that prints which libraries each app uses>"

    [delivery]
    before = ["<a command that exits 0 where the push may go>"]
    push = "<a command that makes the push itself>"
    follow = "<a command that follows the pushed commit to its end>"
    others = ["<a check before a push of a repo with no entry here>"]

    [[delivery.repos]]
    path = "../KestrelDeploy"
    follow = "<the same, for the sibling repo>"

Paths are absolute or relative to the repo root, except `devlock.lease`, which
is relative to the **spec repo** — the lease is the one key whose subject is
that repo, and it is shared by every code repo contending for the one dev
instance — and `migrations.paths` and `component_paths.paths`, git glob
pathspecs relative to the repo root (`*` stays within a directory, `**/`
crosses any number of them).

`[devlock] take_origin`, false where unstated, has the run loop take a moved
origin into the repos a slice works in, and test the result, before it pushes
them and, where the project names a lease, before it takes that and while it
waits for it. It does nothing in a project that does not push. The loop leaves
a repo where origin's migrations meet the slice's own to the acceptance
session, and knows a migration by `[migrations]` alone.

`[migrations]` is the project's migration check, for the phases whose Target is
this repo: when a phase's diff adds a file under one of `paths`, or its start
took origin's commits in over the slice's own migrations, the run loop's phase
gate runs `check` with `sh -c` from the phase's tree, and any exit but 0 is a
red gate. The check is the project's — the pipeline names no migration
tool — and with no table no phase runs one. Both keys, or neither.

`[refactor]` holds the files its `paths` name, less its `exclude`, to its
`max_lines`, and with them the spec repo's pages its `spec_paths` name:
`refactor_check.py` counts them, preflight refuses planning on a file over the
limit and the run loop splits one. `max_lines` is a positive whole number and
`paths` one or more globs, both required; `exclude` and `spec_paths` are
optional. `paths` and `exclude` are git glob pathspecs relative to the repo
root, as `migrations.paths` are; `spec_paths` are relative to the **spec
repo**, as `devlock.lease` is, since the spec repo has no `.aiworkflowrc` of
its own. With no table, no file is held to a limit.

`qlty = true` in `[refactor]` adds qlty's two smells to the check, on the
repo's source alone: a function at or over `function_complexity` (35 where
unstated), and identical code in two or more places while `identical_code`
(true where unstated). `test_patterns`, globs, name the test files qlty leaves
out (`DEFAULT_TEST_PATTERNS` where unstated), and `allow` the findings it lets
stand, each an inline table: `{ path = "<file>", function = "<name>" }` for a
function, `{ identical = ["<file>", ...] }` for identical code in exactly those
files. The four are accepted, and do nothing, while `qlty` is false.

`[progress] gate_mark_minutes` is how long a code round's own gate runs may
take before Pilot shows the round's step marked (`pilot_steps.py`): a
positive whole number of minutes, GATE_MARK_MINUTES where unstated.

`[phase_gate] selection`, false where unstated, has the run loop's phase gates
in this repo run a selection of its tests, the full suites once, at the full
test run: the gate's `kc project test` is given the paths the phase changed and
the tests its writers named (`failed_tests.CHANGED_FILES_ENV`, `NAMED_TESTS_ENV`),
and the project's own statement selects. Nothing here can tell whether it does.

`[doc_gate] selection`, false where unstated, has the run loop's gates after
the full test run do the same, by the paths changed since each suite last went
green whole. It is a switch of its own, and neither needs the other: a
project's statement reads the same two variables at every gate, but a red a
phase gate's selection misses shows at the full test run, and one a later
gate's misses shows in the project's CI, after the push. The table is no part
of `[doc_phase]`: its gates are those on what the run writes after its full
test run, on the wrap-up's commits, before every push of Delivery's and in the
fixes pass.

`[[file_classes]]` is the project's own file-class rules, which the loops
copy into the run records for the labeller (`project-contract.md` § File
classes has the grammar); this module checks their shape alone, `class` one
of FILE_CLASSES and `paths` one or more non-empty strings.

`[[component_paths]]` names the files a `kc project list` component whose cwd
is the repo root owns, for the run loop's phase gate. Unnamed, such a component
is gated, beside root, for every file of a phase's diff that no deeper
component holds; named, for exactly the files its `paths` match, wherever they
sit, and for no other. `root` names none — it takes every file no other
component holds — and a component is named once. Preflight checks that each is
listed at the repo root and that each glob matches a tracked file.

`[apps] libraries` is the command that says what each app of a repo with several
uses outside its own files, from which `app_changes.py` tells which apps a
change touches. It asks the command and holds the answer to the contract.

`[delivery]` names the project's own commands around a push of the slice's
repos: `before`, one or more checks run in order, any exit but 0 holding the
push; `push`, a wrapper that makes the push itself, in place of `git push`; and
`follow`, which follows the pushed commit's build and rollout to their end. The
table's own keys are the primary repo's, and each `[[delivery.repos]]` holds
those of the sibling repo its `path` names. `others` is the checks run before a
push of any repo that has no entry, one the project could not name included,
since an entry needs its clone. A command is run with `sh -c` from
the root of the repo being pushed. The table names at least one command, and
each entry its `path` and at least one. The spec repo gets no entry: the run
loop pushes it after each session, never in a delivery.

One `follow`, whichever repo names it, has the run loop deliver the slice where
otherwise the acceptance session does, by its procedure doc
(`ProjectConfig.follows`). So a project with `test_phase` on names no `push`
without a `follow`. The table needs `take_origin = true` beside it, since the
run loop takes a moved origin in before it pushes. With `push.enabled` false the
`before` checks run and nothing is pushed or followed. Preflight checks that
each `path` is a git checkout.

Defaults are the pipeline's full behaviour, so a repo that names only its
pointers runs every phase: `test_phase.enabled`, `doc_phase.enabled` and
`push.enabled` are all true when unstated. So is `push.deploys`, whether a
run's push deploys something — the project's dev stage rolled, a build
triggered: a push not known to be harmless is taken as one that deploys, which
Pilot's grants hold back while auto pilot is off (`/dev:run-slice` asks first).
Six are off when unstated: the devlock, since a lease that is not named cannot
be taken, `devlock.take_origin`, whose project should name its migrations,
`phase_gate.selection` and `doc_gate.selection`, which take a test statement
that selects, and `apps.libraries` and `[delivery]`, whose commands are the
project's to write.

Unknown keys and tables are rejected rather than ignored, so a typo
(`enable = false`) fails loudly instead of silently running a phase the project
meant to switch off.

This module validates **shape** and resolves paths. Whether a pointer's target
has to exist is per-command and belongs to preflight (see `preflight.md`).
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_NAME = ".aiworkflowrc"

# The full key set, table by table. Anything outside it is a typo or a key from
# a newer plugin — either way the project hears about it.
_ROOT_KEYS = {"spec_repo", "design_philosophy"}
# The arrays of tables, each table's key set.
_ARRAYS = {"file_classes": {"class", "paths"},
           "component_paths": {"component", "paths"}}
# The classes a `[[file_classes]]` rule may give a file, the labeller's.
FILE_CLASSES = ("code", "test", "docs", "spec", "generated", "record")
_TABLES = {
    "test_phase": {"enabled", "strategy"},
    "doc_phase": {"enabled", "plan"},
    "devlock": {"lease", "take_origin"},
    "push": {"enabled", "deploys"},
    "migrations": {"paths", "check"},
    "progress": {"gate_mark_minutes"},
    "phase_gate": {"selection"},
    "doc_gate": {"selection"},
    "apps": {"libraries"},
    "refactor": {"max_lines", "paths", "exclude", "spec_paths", "qlty",
                 "function_complexity", "identical_code", "test_patterns",
                 "allow"},
    "delivery": {"before", "push", "follow", "others", "repos"},
}
# The key set of a `[[delivery.repos]]` entry.
_DELIVERY_REPO_KEYS = ("path", "before", "push", "follow")
# A code round's gate minutes past which its step is marked, where the file
# sets none — pilot_steps.GATE_MARK_MINUTES, the operator's 40 (D3).
GATE_MARK_MINUTES = 40
# `[refactor]`'s qlty bar where it states none: a function's cognitive
# complexity at or over it is a finding.
FUNCTION_COMPLEXITY = 35
# The files qlty leaves out of its smells as tests, where `[refactor]` names
# none: qlty's own defaults.
DEFAULT_TEST_PATTERNS = ("**/tests/**", "**/*.test.*", "**/*.spec.*")
# The two kinds of `[refactor]`'s `allow` entry, as Refactor.allow holds them:
# (ALLOW_FUNCTION, path, name) and (ALLOW_IDENTICAL, (file, ...)), the files
# sorted and each once.
ALLOW_FUNCTION = "function"
ALLOW_IDENTICAL = "identical"


class ConfigError(Exception):
    """The config is missing, unparseable, or names something unknown. Its
    message is operator-facing: what is wrong and the exact line that fixes
    it."""


@dataclass(frozen=True)
class Refactor:
    """`[refactor]`: the limit and the globs of the files held to it."""

    # the most physical lines a file it names may have
    max_lines: int
    # glob pathspecs relative to the repo root: the files held to the limit,
    # and those of them left out — () where it names none
    paths: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    # glob pathspecs relative to the spec repo: its pages held to the limit
    spec_paths: tuple[str, ...] = ()
    # whether the check runs qlty's smells too, and their bars: the
    # complexity a function may not reach, and whether identical code counts
    qlty: bool = False
    function_complexity: int = FUNCTION_COMPLEXITY
    identical_code: bool = True
    # the globs of the files qlty takes for tests and leaves out
    test_patterns: tuple[str, ...] = DEFAULT_TEST_PATTERNS
    # the qlty findings allowed to stand, each (ALLOW_FUNCTION, path, name)
    # or (ALLOW_IDENTICAL, files) — () where it allows none
    allow: tuple[tuple, ...] = ()


@dataclass(frozen=True)
class RepoDelivery:
    """One repo's commands of `[delivery]`, each run with `sh -c` from
    `root`."""

    # the repo's root, resolved
    root: Path
    # the checks run in order before a push, any exit but 0 holding it — ()
    # where it names none
    before: tuple[str, ...] = ()
    # the wrapper that makes the push — None for `git push`
    push: str | None = None
    # what follows the pushed commit to its end — None where nothing does
    follow: str | None = None


@dataclass(frozen=True)
class ProjectConfig:
    """One repo's pipeline contract, paths resolved against the repo root."""

    root: Path
    path: Path
    spec_repo: Path | None
    design_philosophy: Path | None
    test_phase: bool
    test_strategy: Path | None
    doc_phase: bool
    doc_plan: Path | None
    devlock_lease: Path | None
    push: bool
    push_deploys: bool
    # whether the file sets `deploys`, or push_deploys is the default's
    push_deploys_stated: bool
    # `[migrations]`: the glob pathspecs a phase's added file is a migration
    # under, relative to the repo root, and the command that checks the
    # migration head — () and None where the project names no check
    migration_paths: tuple[str, ...] = ()
    migration_check: str | None = None
    # `[[file_classes]]`: the project's file-class rules in the file's order,
    # each `{"class": ..., "paths": [...]}` — () where it states none
    file_classes: tuple[dict, ...] = ()
    # `[[component_paths]]`: each component that names the files it owns, in
    # the file's order, with its glob pathspecs relative to the repo root —
    # () where it names none
    component_paths: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # `[progress] gate_mark_minutes`: the minutes of a code round's own gate
    # runs past which Pilot shows its step marked
    gate_mark_minutes: int = GATE_MARK_MINUTES
    # `[phase_gate] selection`: whether a phase gate in this repo runs a
    # selection of its tests, the full suites left to the full test run
    gate_selection: bool = False
    # `[doc_gate] selection`: whether the gates after the full test run in this
    # repo run one too
    doc_gate_selection: bool = False
    # `[apps] libraries`: the command that prints what each app uses outside its
    # own files — None where the project names none
    app_libraries: str | None = None
    # `[devlock] take_origin`, and false where the project pushes nothing;
    # `takes_origin` is what the run loop does
    take_origin: bool = False
    # `[refactor]`: the line limit and the files held to it — None where the
    # project holds none
    refactor: Refactor | None = None
    # `[delivery]`: the primary repo's commands first, where it names any,
    # then each sibling's in the file's order — () with no table
    delivery: tuple[RepoDelivery, ...] = ()
    # `[delivery] others`: the checks before a push of any repo with no entry
    delivery_others: tuple[str, ...] = ()

    def delivery_for(self, root: Path) -> RepoDelivery:
        """The commands `[delivery]` names for the repo at `root`, or, for one
        it has no entry for, the checks it names for the others."""
        return _entry_for(self.delivery, self.delivery_others, root)

    def unchecked(self, root: Path) -> str | None:
        """Why a push of the repo at `root` goes out with no check of the
        project's, in a project that has some, as the dry run, the log and
        Acceptance's dispatch say it; None where it has one. An entry with no
        `before` may mean it, which is not for the driver to tell."""
        if self.delivery_for(root).before or not (
                self.delivery_others
                or any(entry.before for entry in self.delivery)):
            return None
        return ("`[delivery]` has an entry for it that names no `before`"
                if root.resolve() in [entry.root for entry in self.delivery]
                else "`[delivery]` has no entry for it and names no `others`")

    @property
    def takes_origin(self) -> bool:
        """Whether the run loop takes a moved origin into the slice's repos
        before it pushes them: where the project has it on, and where it
        pushes with `test_phase` off. Nobody but the driver takes origin there,
        and git refuses a push over a moved one."""
        return self.take_origin or (not self.test_phase and self.push)

    @property
    def follows(self) -> bool:
        """Whether any repo names a `follow`, which has the run loop deliver
        the slice and not the acceptance session."""
        return any(entry.follow for entry in self.delivery)


def _entry_for(entries: tuple[RepoDelivery, ...], others: tuple[str, ...],
               root: Path) -> RepoDelivery:
    root = root.resolve()
    return next((entry for entry in entries if entry.root == root),
                RepoDelivery(root, before=others))


def config_path(root: Path) -> Path:
    return root / CONFIG_NAME


def _resolve(base: Path, value: str) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else (base / p)


def _string(table: dict, key: str, where: str, path: Path) -> str | None:
    value = table.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(
            f"`{where}` in {path} must be a non-empty string (got "
            f"{value!r}).")
    return value.strip()


def _bool(table: dict, key: str, where: str, path: Path, default: bool) -> bool:
    value = table.get(key)
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ConfigError(
            f"`{where}` in {path} must be true or false (got {value!r}).")
    return value


def _minutes(table: dict, key: str, where: str, path: Path,
             default: int) -> int:
    """A positive whole number of minutes, `default` where unstated."""
    value = table.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(
            f"`{where}` in {path} must be a positive whole number of minutes "
            f"(got {value!r}) — write it as `{key} = 40`.")
    return value


def _strings(table: dict, key: str, where: str, path: Path) -> tuple[str, ...]:
    """One or more strings, none of them empty."""
    value = table.get(key)
    if not isinstance(value, list) or not value or not all(
            isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(
            f"`{where}` in {path} must be a list of one or more non-empty "
            f"strings (got {value!r}).")
    return tuple(v.strip() for v in value)


def _globs(table: dict, key: str, where: str, path: Path) -> tuple[str, ...]:
    """One or more glob pathspecs relative to the repo root — none of them
    empty, none absolute."""
    value = _strings(table, key, where, path)
    absolute = [v for v in value if Path(v).is_absolute()]
    if absolute:
        raise ConfigError(
            f"`{where}` in {path} names "
            + ", ".join(f"`{v}`" for v in absolute)
            + " — its globs are relative to the repo root.")
    return value


def allow_toml(entry: tuple) -> str:
    """An entry of Refactor.allow as `.aiworkflowrc` writes it, an inline
    table."""
    if entry[0] == ALLOW_FUNCTION:
        return (f"{{ path = {json.dumps(entry[1])}, function = "
                f"{json.dumps(entry[2])} }}")
    return ("{ identical = ["
            + ", ".join(json.dumps(f) for f in entry[1]) + "] }")


def _allow(table: dict, path: Path) -> tuple[tuple, ...]:
    """`refactor.allow`, checked: a list of inline tables, each exactly a
    `path` and a `function`, or exactly `identical`, a list of one or more
    files — every string non-empty."""
    value = table.get("allow", [])
    if not isinstance(value, list):
        raise ConfigError(
            f"`refactor.allow` in {path} must be a list of inline tables "
            f"(got {value!r}).")
    form = ('`{ path = "<file>", function = "<name>" }` or '
            '`{ identical = ["<file>", "<file>"] }`')

    def text(v) -> bool:
        return isinstance(v, str) and bool(v.strip())

    entries: list[tuple] = []
    for n, entry in enumerate(value, 1):
        keys = set(entry) if isinstance(entry, dict) else None
        if keys == {"path", "function"} and text(entry["path"]) \
                and text(entry["function"]):
            entries.append((ALLOW_FUNCTION, entry["path"].strip(),
                            entry["function"].strip()))
        elif keys == {"identical"} and isinstance(entry["identical"], list) \
                and entry["identical"] and all(map(text, entry["identical"])):
            files = sorted({f.strip() for f in entry["identical"]})
            entries.append((ALLOW_IDENTICAL, tuple(files)))
        else:
            raise ConfigError(
                f"Entry {n} of `refactor.allow` in {path} is {entry!r}; write "
                f"it as {form}, with no other key and no empty string.")
    return tuple(entries)


def _refactor(table: dict, path: Path) -> Refactor:
    """`[refactor]`, checked: `max_lines` a positive whole number and `paths`
    its globs, both required; `exclude` and `spec_paths` globs where given;
    the qlty keys where given, `function_complexity` a positive whole number,
    `qlty` and `identical_code` true or false, `test_patterns` globs, and
    `allow` its entries (`_allow`)."""
    missing = [k for k in ("max_lines", "paths") if k not in table]
    if missing:
        raise ConfigError(
            f"`[refactor]` in {path} needs `max_lines` and `paths`, and has no "
            + " and no ".join(f"`{k}`" for k in missing)
            + ". Name both, or delete the table — with none, no file is held "
            "to a limit.")
    limit = table["max_lines"]
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ConfigError(
            f"`refactor.max_lines` in {path} must be a positive whole number "
            f"of lines (got {limit!r}) — write it as `max_lines = 1000`.")
    bar = table.get("function_complexity", FUNCTION_COMPLEXITY)
    if isinstance(bar, bool) or not isinstance(bar, int) or bar < 1:
        raise ConfigError(
            f"`refactor.function_complexity` in {path} must be a positive "
            f"whole number (got {bar!r}) — write it as "
            f"`function_complexity = {FUNCTION_COMPLEXITY}`.")
    return Refactor(
        max_lines=limit,
        paths=_globs(table, "paths", "refactor.paths", path),
        exclude=(_globs(table, "exclude", "refactor.exclude", path)
                 if "exclude" in table else ()),
        spec_paths=(_globs(table, "spec_paths", "refactor.spec_paths", path)
                    if "spec_paths" in table else ()),
        qlty=_bool(table, "qlty", "refactor.qlty", path, False),
        function_complexity=bar,
        identical_code=_bool(table, "identical_code", "refactor.identical_code",
                             path, True),
        test_patterns=(_globs(table, "test_patterns", "refactor.test_patterns",
                              path)
                       if "test_patterns" in table else DEFAULT_TEST_PATTERNS),
        allow=_allow(table, path))


def _table(data: dict, name: str, path: Path) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ConfigError(
            f"`{name}` in {path} must be a table — write it as `[{name}]` "
            f"with its keys beneath.")
    unknown = sorted(set(value) - _TABLES[name])
    if unknown:
        raise ConfigError(
            f"`[{name}]` in {path} has unknown key(s): "
            + ", ".join(f"`{k}`" for k in unknown)
            + ". Known keys: " + ", ".join(f"`{k}`" for k in sorted(_TABLES[name]))
            + ".")
    return value


def _file_classes(data: dict, path: Path) -> tuple[dict, ...]:
    """`[[file_classes]]`, checked: an array of tables, each with a `class`
    of FILE_CLASSES and `paths` a list of one or more non-empty strings, no
    other key. Its patterns are the labeller's to apply, so nothing here
    reads them as globs."""
    value = data.get("file_classes", [])
    if not isinstance(value, list) or not all(isinstance(t, dict) for t in value):
        raise ConfigError(
            f"`file_classes` in {path} must be an array of tables — write each "
            f"rule as `[[file_classes]]` with its `class` and `paths` beneath.")
    rules = []
    for n, table in enumerate(value, 1):
        where = f"`[[file_classes]]` {n} in {path}"
        unknown = sorted(set(table) - _ARRAYS["file_classes"])
        if unknown:
            raise ConfigError(
                f"{where} has unknown key(s): "
                + ", ".join(f"`{k}`" for k in unknown)
                + ". Known keys: `class`, `paths`.")
        cls = table.get("class")
        if cls not in FILE_CLASSES:
            raise ConfigError(
                f"{where} has `class = {cls!r}`; it is one of "
                + ", ".join(f"`{c}`" for c in FILE_CLASSES) + ".")
        paths = table.get("paths")
        if not isinstance(paths, list) or not paths or not all(
                isinstance(p, str) and p.strip() for p in paths):
            raise ConfigError(
                f"{where} needs `paths`, a list of one or more non-empty "
                f"strings (got {paths!r}).")
        rules.append({"class": cls, "paths": [p.strip() for p in paths]})
    return tuple(rules)


def _component_paths(data: dict, path: Path
                     ) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """`[[component_paths]]`, checked: an array of tables, each a
    `component`, a non-empty string, and `paths`, its globs (`_globs`), no
    other key; no component twice, and never `root`."""
    value = data.get("component_paths", [])
    if not isinstance(value, list) or not all(isinstance(t, dict) for t in value):
        raise ConfigError(
            f"`component_paths` in {path} must be an array of tables — write "
            f"each entry as `[[component_paths]]` with its `component` and "
            f"`paths` beneath.")
    entries: list[tuple[str, tuple[str, ...]]] = []
    for n, table in enumerate(value, 1):
        where = f"`[[component_paths]]` {n} in {path}"
        unknown = sorted(set(table) - _ARRAYS["component_paths"])
        if unknown:
            raise ConfigError(
                f"{where} has unknown key(s): "
                + ", ".join(f"`{k}`" for k in unknown)
                + ". Known keys: `component`, `paths`.")
        component = table.get("component")
        if not isinstance(component, str) or not component.strip():
            raise ConfigError(
                f"{where} needs `component`, the non-empty name of a `kc "
                f"project list` component (got {component!r}).")
        component = component.strip()
        if component == "root":
            raise ConfigError(
                f"{where} names `root`, which names no paths: root takes "
                f"every file no other component holds. Delete the entry.")
        if any(name == component for name, _ in entries):
            raise ConfigError(
                f"{where} names `{component}` again. Give each component one "
                f"entry, with all of its globs in its `paths`.")
        # `_globs` backticks `where`: its message names "`component_paths.
        # paths` of `<component>`", the entry it is about
        entries.append((component, _globs(
            table, "paths", f"component_paths.paths` of `{component}", path)))
    return tuple(entries)


def _commands(table: dict, root: Path, name: str, of: str,
              path: Path) -> RepoDelivery:
    """The commands `table` gives the repo at `root`, checked. A message
    names a key of it as `<name>.<key>`, then `of`."""
    return RepoDelivery(
        root=root.resolve(),
        before=(_strings(table, "before", f"{name}.before{of}", path)
                if "before" in table else ()),
        push=_string(table, "push", f"{name}.push{of}", path),
        follow=_string(table, "follow", f"{name}.follow{of}", path))


def _delivery(table: dict, root: Path, spec_repo: Path | None,
              path: Path) -> tuple[RepoDelivery, ...]:
    """`[delivery]`, checked: the primary repo's commands where it names any,
    then `repos`, an array of tables, each a `path` and one command or more,
    no other key; no repo twice, and never the primary or the spec repo. A
    table with no command at all is refused, `others` a command here."""
    own = _commands(table, root, "delivery", "", path)
    entries = [own] if own != RepoDelivery(own.root) else []
    repos = table.get("repos", [])
    if not isinstance(repos, list) or not all(isinstance(t, dict) for t in repos):
        raise ConfigError(
            f"`delivery.repos` in {path} must be an array of tables — write "
            f"each entry as `[[delivery.repos]]` with its `path` and its "
            f"commands beneath.")
    for n, repo in enumerate(repos, 1):
        where = f"`[[delivery.repos]]` {n} in {path}"
        unknown = sorted(set(repo) - set(_DELIVERY_REPO_KEYS))
        if unknown:
            raise ConfigError(
                f"{where} has unknown key(s): "
                + ", ".join(f"`{k}`" for k in unknown)
                + ". Known keys: "
                + ", ".join(f"`{k}`" for k in _DELIVERY_REPO_KEYS) + ".")
        value = repo.get("path")
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(
                f"{where} needs `path`, the non-empty path of a sibling repo, "
                f"absolute or relative to the repo root (got {value!r}).")
        value = value.strip()
        # `_string` and `_strings` backtick the name they are given: their
        # message reads "`delivery.repos.push` of `<path>`"
        entry = _commands(repo, _resolve(root, value), "delivery.repos",
                          f"` of `{value}", path)
        if entry.root == own.root:
            raise ConfigError(
                f"{where} names `{value}`, this repo itself, whose commands "
                f"are the table's own keys. Move them up under `[delivery]`, "
                f"and delete the entry.")
        if spec_repo and entry.root == spec_repo.resolve():
            raise ConfigError(
                f"{where} names `{value}`, the spec repo, which the run loop "
                f"pushes after each session and never in a delivery. Delete "
                f"the entry.")
        if any(entry.root == other.root for other in entries):
            raise ConfigError(
                f"{where} names `{value}` again. Give each repo one entry, "
                f"with all of its commands in it.")
        if entry == RepoDelivery(entry.root):
            raise ConfigError(
                f"{where} names `{value}` and no command. Give it a `before`, "
                f"a `push` or a `follow`, or delete the entry.")
        entries.append(entry)
    if not entries and "others" not in table:
        raise ConfigError(
            f"`[delivery]` in {path} names no command. Give it a `before`, a "
            f"`push` or a `follow`, `others`, or a `[[delivery.repos]]` entry "
            f"with one, or delete the table.")
    return tuple(entries)


@dataclass(frozen=True)
class Checks:
    """The checks before a push that one version of the file names: `entries`
    the repos it has an entry for, `others` the checks of every other."""
    entries: tuple[RepoDelivery, ...] = ()
    others: tuple[str, ...] = ()

    def of(self, root: Path) -> tuple[str, ...]:
        """Those of a push of the repo at `root`."""
        return _entry_for(self.entries, self.others, root).before


def checks_in(text: str, root: Path, where: Path) -> Checks:
    """The checks that the `[delivery]` table of `text` names: a
    `.aiworkflowrc` of the repo at `root` as a commit has it, which `where` says
    in a ConfigError. Nothing else of the file is read, since a key of another
    plugin's in it has no say in this."""
    try:
        table = tomllib.loads(text).get("delivery")
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{where} is not valid TOML: {e}") from None
    if table is None:
        return Checks()
    if not isinstance(table, dict):
        raise ConfigError(f"`delivery` in {where} is no table.")
    return Checks(_delivery(table, root, None, where),
                  _strings(table, "others", "delivery.others", where)
                  if "others" in table else ())


def load(root: Path) -> ProjectConfig:
    """Parse and validate the repo's `.aiworkflowrc`. Raises ConfigError with
    an operator-facing message; never returns a partially-valid config."""
    path = config_path(root)
    if not path.is_file():
        raise ConfigError(
            f"No {CONFIG_NAME} at {root}. Every repo the pipeline drives "
            f"describes itself in one, at the repo root:\n\n"
            f"    spec_repo = \"<path to the spec/planning repo>\"\n"
            f"    design_philosophy = \"<path to the change-discipline doc>\"\n\n"
            f"    [test_phase]\n"
            f"    strategy = \"<path to the slice-testing-strategy doc>\"\n\n"
            f"    [doc_phase]\n"
            f"    plan = \"<path to the slice-doc-plan doc>\"\n")
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} is not valid TOML: {e}") from None
    except OSError as e:
        raise ConfigError(f"{path} could not be read: {e}") from None

    unknown = sorted(set(data) - _ROOT_KEYS - set(_TABLES) - set(_ARRAYS))
    if unknown:
        raise ConfigError(
            f"{path} has unknown top-level key(s): "
            + ", ".join(f"`{k}`" for k in unknown)
            + ". Known: " + ", ".join(f"`{k}`" for k in sorted(_ROOT_KEYS))
            + ", the tables "
            + ", ".join(f"`[{t}]`" for t in sorted(_TABLES))
            + " and the arrays "
            + ", ".join(f"`[[{a}]]`" for a in sorted(_ARRAYS)) + ".")

    spec_value = _string(data, "spec_repo", "spec_repo", path)
    philosophy = _string(data, "design_philosophy", "design_philosophy", path)

    test_tbl = _table(data, "test_phase", path)
    doc_tbl = _table(data, "doc_phase", path)
    lock_tbl = _table(data, "devlock", path)
    push_tbl = _table(data, "push", path)
    migrations_tbl = _table(data, "migrations", path)
    progress_tbl = _table(data, "progress", path)
    gate_tbl = _table(data, "phase_gate", path)
    doc_gate_tbl = _table(data, "doc_gate", path)
    apps_tbl = _table(data, "apps", path)
    refactor_tbl = _table(data, "refactor", path)
    delivery_tbl = _table(data, "delivery", path)

    test_on = _bool(test_tbl, "enabled", "test_phase.enabled", path, True)
    doc_on = _bool(doc_tbl, "enabled", "doc_phase.enabled", path, True)
    push_on = _bool(push_tbl, "enabled", "push.enabled", path, True)
    deploys = _bool(push_tbl, "deploys", "push.deploys", path, True)
    selection = _bool(gate_tbl, "selection", "phase_gate.selection", path,
                      False)
    doc_selection = _bool(doc_gate_tbl, "selection", "doc_gate.selection",
                          path, False)
    strategy = _string(test_tbl, "strategy", "test_phase.strategy", path)
    doc_plan = _string(doc_tbl, "plan", "doc_phase.plan", path)
    lease = _string(lock_tbl, "lease", "devlock.lease", path)
    take_origin = _bool(lock_tbl, "take_origin", "devlock.take_origin", path,
                        False)

    # A pointer under a switched-off phase is not ignored: it reads as "this
    # project has a testing strategy" to whoever opens the file next, and the
    # phase silently never runs. One of the two is wrong — say which.
    for table, key, on, pointer in (("test_phase", "strategy", test_on, strategy),
                                    ("doc_phase", "plan", doc_on, doc_plan)):
        if pointer and not on:
            raise ConfigError(
                f"`[{table}]` in {path} is disabled but still names "
                f"`{key}`. Delete the pointer, or set `enabled = true` — a "
                f"phase cannot be off and have a procedure doc.")

    # Whether a push deploys is a fact about the pushes a run makes; with
    # none, the key says something the file does not do.
    if "deploys" in push_tbl and not push_on:
        raise ConfigError(
            f"`[push]` in {path} is disabled but still sets `deploys`. Delete "
            f"it, or set `enabled = true` — a run that pushes nothing deploys "
            f"nothing.")

    # Paths with no check never run one, and a check with no paths is never
    # asked to: either half alone is a check that silently never runs.
    migration_paths: tuple[str, ...] = ()
    migration_check = None
    if "migrations" in data:
        missing = [k for k in ("paths", "check") if k not in migrations_tbl]
        if missing:
            raise ConfigError(
                f"`[migrations]` in {path} needs both `paths` and `check`, "
                "and has no " + " and no ".join(f"`{k}`" for k in missing)
                + ". Name both, or delete the table — with none, no phase "
                "runs a migration check.")
        migration_paths = _globs(migrations_tbl, "paths", "migrations.paths",
                                 path)
        migration_check = _string(migrations_tbl, "check", "migrations.check",
                                  path)

    file_classes = _file_classes(data, path)
    component_paths = _component_paths(data, path)
    gate_mark = _minutes(progress_tbl, "gate_mark_minutes",
                         "progress.gate_mark_minutes", path, GATE_MARK_MINUTES)

    refactor = _refactor(refactor_tbl, path) if "refactor" in data else None
    # Like the lease, the spec pages have nowhere to resolve against without
    # the spec repo: a check that silently counts none of them.
    if refactor and refactor.spec_paths and not spec_value:
        raise ConfigError(
            f"`refactor.spec_paths` in {path} are relative to the spec repo, "
            f"but `spec_repo` is not set. Add it, or delete `spec_paths`.")

    # The lease lives in the spec repo — the shared mount every contending repo
    # can see — so a lease named with nowhere to resolve it against is broken,
    # not a devlock that quietly never engages.
    if lease and not spec_value:
        raise ConfigError(
            f"`devlock.lease` in {path} is relative to the spec repo, but "
            f"`spec_repo` is not set. Add it, or make the lease an absolute "
            f"path.")

    spec_repo = _resolve(root, spec_value) if spec_value else None

    delivery: tuple[RepoDelivery, ...] = ()
    others: tuple[str, ...] = ()
    if "delivery" in data:
        delivery = _delivery(delivery_tbl, root, spec_repo, path)
        if "others" in delivery_tbl:
            others = _strings(delivery_tbl, "others", "delivery.others", path)
        # What a delivery pushes has been tested with the commits a moved
        # origin brought.
        if not take_origin:
            raise ConfigError(
                f"`[delivery]` in {path} needs `take_origin = true` under "
                f"`[devlock]`: the run loop takes a moved origin in before it "
                f"pushes. Add it, or delete the table.")
        # A push the procedure doc makes never reaches the wrapper: a wrapper
        # that silently never runs.
        if test_on and push_on and any(e.push for e in delivery) \
                and not any(e.follow for e in delivery):
            raise ConfigError(
                f"`[delivery]` in {path} names a `push` and no `follow`, in a "
                f"project with `test_phase` on. With no `follow` the "
                f"acceptance session makes the pushes, by its procedure doc, "
                f"and the `push` command never runs. Add a `follow`, or delete "
                f"`push`.")

    return ProjectConfig(
        root=root,
        path=path,
        spec_repo=spec_repo,
        design_philosophy=_resolve(root, philosophy) if philosophy else None,
        test_phase=test_on,
        test_strategy=_resolve(root, strategy) if strategy else None,
        doc_phase=doc_on,
        doc_plan=_resolve(root, doc_plan) if doc_plan else None,
        devlock_lease=_resolve(spec_repo, lease) if lease else None,
        push=push_on,
        push_deploys=push_on and deploys,
        push_deploys_stated="deploys" in push_tbl,
        migration_paths=migration_paths,
        migration_check=migration_check,
        file_classes=file_classes,
        component_paths=component_paths,
        gate_mark_minutes=gate_mark,
        gate_selection=selection,
        doc_gate_selection=doc_selection,
        app_libraries=_string(apps_tbl, "libraries", "apps.libraries", path),
        take_origin=take_origin and push_on,
        refactor=refactor,
        delivery=delivery,
        delivery_others=others,
    )
