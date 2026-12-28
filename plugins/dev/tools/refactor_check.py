#!/usr/bin/env python3
"""The refactor check — what in a repo owes a refactor.

One function, `check`, answers it for one repo with its own `.aiworkflowrc`,
and nothing outside this module knows how it is measured: preflight refuses
planning on its findings and warns on them before a run, and the run loop
appends a phase that fixes them and counts again after it. A caller acts on
findings and never counts for itself, so a new kind of finding comes in here
and changes no caller.

A finding is a file, the kind of problem, the measured value and the bar it
is at or over. A kind carries its own text: the phase a writer fixes its
findings by, with its brief, and the decision the operator is asked for a
finding a writer left as it was. There are three kinds, each by the
`[refactor]` table (`project_config.py`):

- **`file_lines`**, a file over the line limit: a tracked file its `paths`
  match and its `exclude` does not, in the repo, or one its `spec_paths`
  match in the spec repo, whose physical lines are more than `max_lines`.
- **`function_complexity`**, a function of the repo whose cognitive
  complexity, as qlty counts it, is at or over `function_complexity`.
- **`identical_code`**, the same code in two or more places of one app of the
  repo, as qlty finds it: one finding for each app with copies of a group, of
  its own copies alone. The apps are those `kc project list` gives
  (`repo_apps.py`), and a repo with no manifest is one app.

A file the project's `[[file_classes]]` class as `generated` is left out of
all three, the rules tried in the file's order and the first that matches
winning, as the labeller tries them; they are the code repo's, so they class
none of the spec repo's pages.

The last two are qlty's smells, which the check runs only where the table
sets `qlty = true`, and on the code repo alone. qlty comes with the
environment's image, KubeCoder's dev image, at whatever release the image
carries; the check finds it on the PATH, writes qlty's config,
`.qlty/qlty.toml`, from the table before each run, with `/.qlty/` in the
repo's info/exclude so that git ignores it, and runs `qlty smells` from the
repo root. Of what qlty finds it keeps a file git tracks
that is no migration and not generated, as the line count does, and drops
what the table's `allow` allows.

    findings = refactor_check.check(repo_root)    # [] where no table is set
    refactor_check.describe(findings[0])          # "`a.py`: 1,512 lines, ..."

    python3 refactor_check.py [--root <repo>]

The command counts for the repo at `--root`, by default the git toplevel of
the directory it is run from, and prints one `describe` line per finding.
It exits 0 when it finds nothing, 1 when it finds something, and 2 when it
cannot count: a config that does not load, or a CheckError, whose message
goes to stderr with what git, kc or qlty said, and its fix where it has one.

The check reads the config when it is called, not when its caller started: a
slice whose last phase adds the table is checked by its own run.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import labeller_files  # noqa: E402
import project_config  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from repo_apps import RepoApps  # noqa: E402

# Where a finding's file is: the repo the check was called for, or its spec
# repo. A finding's `path` is relative to that repo's root.
REPO = "repo"
SPEC = "spec"

# The kinds of finding: a file over the line limit, and qlty's two smells.
FILE_LINES = "file_lines"
FUNCTION_COMPLEXITY = "function_complexity"
IDENTICAL_CODE = "identical_code"

# qlty: the binary, on the PATH, and the run of its smells, from the repo
# root. No version is pinned or checked: qlty floats with the image.
QLTY_BIN = "qlty"
QLTY_ARGV = [QLTY_BIN, "smells", "--all", "--json", "--no-snippets", "--quiet"]
QLTY_TIMEOUT = 900
# The CheckError where the table asks for qlty and the PATH has none.
QLTY_MISSING = ("The `[refactor]` table asks for qlty (`qlty = true`), and "
                "`qlty` is not on this environment's PATH.")
QLTY_MISSING_FIX = ("This environment's image lacks qlty, which KubeCoder's "
                    "dev image carries: `kc env restart` starts the "
                    "environment on the image's latest build. Where that "
                    "build lacks qlty too, the image is to get it.")
# qlty's config, which the check writes, and the info/exclude line that
# keeps it out of git.
QLTY_DIR = ".qlty"
QLTY_CONFIG = ".qlty/qlty.toml"
QLTY_IGNORE = "/.qlty/"
# qlty's rule keys for the two smells the check reads.
QLTY_FUNCTION = "function-complexity"
QLTY_IDENTICAL = "identical-code"
# qlty's other smells, which the check switches off.
QLTY_OFF = ("file_complexity", "similar_code", "boolean_logic",
            "nested_control_flow", "function_parameters", "return_statements")
# The fix of the CheckError where kc cannot list the repo's components.
COMPONENTS_FIX = (f"Correct `{kc_environment.MANIFEST_REL}` so that `kc "
                  "project list` gives the components: the check looks for "
                  "identical code within each app, and their names and "
                  "folders say which apps there are.")
# What the check keeps of what git or qlty said, for a CheckError's output.
SAID_LIMIT = 4000


class CheckError(Exception):
    """The check could not count: git refused a glob of the table, the spec
    repo is not there, kc could not list the components, or qlty is not there
    or could not run. Its message is operator-facing and names the key to fix;
    `output` is what git, kc or qlty said, verbatim; `fix`, where set, is what
    fixes it."""

    def __init__(self, message: str, output: str = "", *, fix: str = ""):
        super().__init__(message)
        self.output = output.rstrip("\n")
        self.fix = fix


@dataclass(frozen=True)
class Finding:
    """One thing that owes a refactor: `path` in `repo` (REPO or SPEC) has
    the measured `value` of `kind`, at or over its `bar`. A function's has
    its name, `function`, and its lines, `line` to `end`; identical code's
    has the lines of its first copy and `others`, each other copy as
    `"<path>:<line>-<end>"`."""

    repo: str
    path: str
    kind: str
    value: int
    bar: int
    function: str = ""
    line: int = 0
    end: int = 0
    others: tuple[str, ...] = ()


def record(finding: Finding) -> dict:
    """`finding` as JSON keeps it, every field, `others` a list."""
    data = dataclasses.asdict(finding)
    data["others"] = list(finding.others)
    return data


def of_record(data: dict) -> Finding:
    """The finding a `record` holds. A field the record lacks, as one
    written before the field was added does, takes its default, and a key
    that is no field is passed over."""
    fields = {f.name: data[f.name] for f in dataclasses.fields(Finding)
              if f.name in data}
    if "others" in fields:
        fields["others"] = tuple(fields["others"])
    return Finding(**fields)


def _join(items: list[str]) -> str:
    """`a`, `a and b`, `a, b and c`."""
    if len(items) < 2:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _span(line: int, end: int) -> str:
    """`lines 10–90`, or `line 10` for one; "" where the line is unknown."""
    if not line:
        return ""
    return f"line {line}" if end <= line else f"lines {line}–{end}"


def _copies(finding: Finding) -> list[tuple[str, int, int]]:
    """Every copy of identical code, its first first: (path, line, end)."""
    copies = [(finding.path, finding.line, finding.end)]
    for other in finding.others:
        path, _, lines = other.rpartition(":")
        start, _, end = lines.partition("-")
        copies.append((path, int(start or 0), int(end or start or 0)))
    return copies


def _at(path: str, line: int, end: int) -> str:
    span = _span(line, end)
    return f"`{path}` {span}" if span else f"`{path}`"


def _two_thirds(bar: int) -> int:
    """What a split aims for: about two thirds of the limit, so the file has
    room to grow before it crosses again."""
    return round(bar * 2 / 3)


@dataclass(frozen=True)
class Decision:
    """The operator's decision on a finding a writer left as it was: its
    `headline`, the question; `why`, the recommendation and its ground;
    `consequence`, what is met while it stands; `options`, each a label and
    its line, a `fix now` the run's fixes pass makes once ruled; and the
    option it `recommend`s. The headline is the finding's own: no two
    findings share one."""

    headline: str
    why: str
    consequence: str
    options: list[tuple[str, str]]
    recommend: str


# -- file_lines ---------------------------------------------------------------

def _lines_describe(finding: Finding) -> str:
    where = "the spec repo's " if finding.repo == SPEC else ""
    return (f"{where}`{finding.path}`: {finding.value:,} lines, over the "
            f"limit of {finding.bar:,}")


def _lines_short(finding: Finding) -> str:
    return f"`{finding.path}`"


def _lines_brief(bar: int) -> list[str]:
    return [
        "Behaviour does not change.",
        "Split along the code's own seams, such as a class, a feature or a "
        "route group, and split the tests to mirror the code.",
        f"Each file comes out at about {_two_thirds(bar):,} lines, two thirds "
        f"of the limit, so that it does not cross again on its next edit.",
        "No `_part2` files, and no file left over the limit.",
        "Move text with a tool, such as a script that cuts by line range or "
        "`git mv`, and never retype it.",
        "A split test file keeps every test: the tests collected are the same "
        "before and after.",
        "Every import, reference and link follows the move.",
        "Nothing else changes.",
        "A file that is one unit and should stay whole, such as a table: "
        "split what you can, and say in your handover which file you left "
        "over the limit and why.",
    ]


def _lines_waiver(finding: Finding) -> str:
    """How the table stops holding one file to the limit."""
    if finding.repo == SPEC:
        return (f"narrow `spec_paths` in `.aiworkflowrc`'s `[refactor]` table "
                f"so that it no longer names `{finding.path}`")
    return (f"add `\"{finding.path}\"` to `exclude` in `.aiworkflowrc`'s "
            f"`[refactor]` table")


def _lines_left_over(finding: Finding) -> Decision:
    where = "the spec repo's " if finding.repo == SPEC else ""
    keep, split = "Exclude it", "Split it"
    return Decision(
        headline=(f"Exclude {where}`{finding.path}` from the line limit, or "
                  f"split it?"),
        why=("Excluding it is recommended. The writer that read the file left "
             "it over the limit, which the split brief allows only for a file "
             "that is one unit and should stay whole."),
        consequence=("preflight refuses every planning of this project on the "
                     "file until it is split or the `[refactor]` table no "
                     "longer holds it."),
        options=[(keep, f"Fix now: {_lines_waiver(finding)}. The file stays "
                        f"whole, and the check no longer counts it."),
                 (split, "Fix now: the fixes pass splits it under the split "
                         "brief, gated, with no review of the split.")],
        recommend=keep)


# -- function_complexity ------------------------------------------------------

def _function_describe(finding: Finding) -> str:
    span = _span(finding.line, finding.end)
    return (f"`{finding.path}`, `{finding.function}`"
            + (f" ({span})" if span else "")
            + f": complexity {finding.value}, at or over the bar of "
              f"{finding.bar}")


def _function_short(finding: Finding) -> str:
    return f"`{finding.path}` `{finding.function}`"


def _function_brief(bar: int) -> list[str]:
    return [
        "Behaviour does not change.",
        "Cut the function along the jobs it does: each job a function named "
        "for it, and the function left calling them.",
        f"Each function comes out under complexity {bar}, qlty's cognitive "
        f"complexity.",
        "No test changes, but one that names a private helper the cut moves "
        "or renames.",
        "A function that does one job and reads best whole, such as a "
        "dispatch table: cut what you can, and say in your handover which "
        "function you left at or over the bar and why.",
        "Nothing else changes.",
    ]


def _function_waiver(finding: Finding) -> str:
    """How the table lets one function stand."""
    entry = (project_config.ALLOW_FUNCTION, finding.path, finding.function)
    return (f"add `{project_config.allow_toml(entry)}` to `allow` in "
            f"`.aiworkflowrc`'s `[refactor]` table")


def _function_left_over(finding: Finding) -> Decision:
    keep, cut = "Allow it", "Cut it"
    span = _span(finding.line, finding.line)
    return Decision(
        headline=(f"Allow `{finding.function}` in `{finding.path}`"
                  + (f" ({span})" if span else "")
                  + " to stay whole, or cut it?"),
        why=("Allowing it is recommended. The writer that read the function "
             "left it at or over the bar, which the brief allows only for a "
             "function that does one job and reads best whole."),
        consequence=("preflight refuses every planning of this project on the "
                     "function until it is cut or the `[refactor]` table "
                     "allows it."),
        options=[(keep, f"Fix now: {_function_waiver(finding)}. The function "
                        f"stays whole, and the check no longer reports it."),
                 (cut, "Fix now: the fixes pass cuts it under the brief, "
                       "gated, with no review of the cut.")],
        recommend=keep)


# -- identical_code -----------------------------------------------------------

def _identical_describe(finding: Finding) -> str:
    first, *others = _copies(finding)
    return (f"{_at(*first)}: identical to "
            + _join([_at(*other) for other in others]))


def _identical_short(finding: Finding) -> str:
    return f"`{finding.path}` (identical code)"


def _identical_brief(bar: int) -> list[str]:
    return [
        "Behaviour does not change.",
        "One copy stays, and every caller uses it: the copy goes where its "
        "callers can share it, the module they have in common or a new one "
        "beside them.",
        "No test changes, but one that names a private helper the merge "
        "moves.",
        "Copies that must stay apart: leave them, and say in your handover "
        "which and why.",
        "Nothing else changes.",
    ]


def _identical_files(finding: Finding) -> tuple[str, ...]:
    return tuple(sorted({path for path, _, _ in _copies(finding)}))


def _identical_waiver(finding: Finding) -> str:
    """How the table lets one group of copies stand: by its files."""
    entry = (project_config.ALLOW_IDENTICAL, _identical_files(finding))
    return (f"add `{project_config.allow_toml(entry)}` to `allow` in "
            f"`.aiworkflowrc`'s `[refactor]` table")


def _identical_left_over(finding: Finding) -> Decision:
    keep, merge = "Allow it", "Merge it"
    where = _join([f"`{path}`" + (f" (line {line})" if line else "")
                   for path, line, _ in _copies(finding)])
    return Decision(
        headline=f"Allow the identical code in {where}, or merge it?",
        why=("Allowing it is recommended. The writer that read the copies "
             "left them, which the brief allows only for copies that must "
             "stay apart."),
        consequence=("preflight refuses every planning of this project on the "
                     "copies until they are merged or the `[refactor]` table "
                     "allows them."),
        options=[(keep, f"Fix now: {_identical_waiver(finding)}. The copies "
                        f"stay, and the check no longer reports them."),
                 (merge, "Fix now: the fixes pass merges it under the brief, "
                         "gated, with no review of the merge.")],
        recommend=keep)


@dataclass(frozen=True)
class Kind:
    """A kind of finding, with what its callers need of it: `noun`, the
    findings it lists; `title`, the action of the phase that fixes them;
    `brief`, that phase's instructions; `waiver`, the change to the table
    that stops holding one finding to its bar; `left_over`, the operator's
    decision on a finding a writer left as it was; `describe`, a finding on
    one line; `short`, a finding as a log names it."""

    name: str
    noun: str
    title: str
    brief: Callable[[int], list[str]]
    waiver: Callable[[Finding], str]
    left_over: Callable[[Finding], Decision]
    describe: Callable[[Finding], str]
    short: Callable[[Finding], str]


KINDS = {
    FILE_LINES: Kind(
        name=FILE_LINES,
        noun="Files over {bar:,} lines",
        title="Split the files over {bar:,} lines",
        brief=_lines_brief,
        waiver=_lines_waiver,
        left_over=_lines_left_over,
        describe=_lines_describe,
        short=_lines_short,
    ),
    FUNCTION_COMPLEXITY: Kind(
        name=FUNCTION_COMPLEXITY,
        noun="Functions at complexity {bar} or over",
        title="Cut the functions at complexity {bar} or over",
        brief=_function_brief,
        waiver=_function_waiver,
        left_over=_function_left_over,
        describe=_function_describe,
        short=_function_short,
    ),
    IDENTICAL_CODE: Kind(
        name=IDENTICAL_CODE,
        noun="Identical code",
        title="Merge the identical code",
        brief=_identical_brief,
        waiver=_identical_waiver,
        left_over=_identical_left_over,
        describe=_identical_describe,
        short=_identical_short,
    ),
}


def describe(finding: Finding) -> str:
    """One finding on one line: where it is, what was measured, its bar."""
    return KINDS[finding.kind].describe(finding)


def short(finding: Finding) -> str:
    """One finding as a log line lists it: its file, and what in it."""
    return KINDS[finding.kind].short(finding)


def phase_title(target: str, findings: list[Finding]) -> str:
    """The title of the phase that fixes `findings` in `target`: the action
    of each kind present, in KINDS order, `A, b and c in <target>`."""
    actions = []
    for kind in KINDS.values():
        mine = [f for f in findings if f.kind == kind.name]
        if mine:
            action = kind.title.format(bar=mine[0].bar)
            actions.append(action if not actions
                           else action[:1].lower() + action[1:])
    return f"{_join(actions)} in {target}"


def phase_text(findings: list[Finding]) -> str:
    """The body of the phase that fixes `findings`, below its `Target:`
    line: per kind, the findings it lists, then its brief."""
    blocks = []
    for kind in KINDS.values():
        mine = [f for f in findings if f.kind == kind.name]
        if not mine:
            continue
        bar = mine[0].bar
        listing = "\n".join(f"- {describe(f)}" for f in mine)
        brief = "\n".join(f"- {line}" for line in kind.brief(bar))
        blocks.append(f"{kind.noun.format(bar=bar)}:\n\n{listing}\n\n"
                      f"The brief:\n\n{brief}")
    return "\n\n".join(blocks)


def waiver(finding: Finding) -> str:
    """The change to the table that stops holding `finding` to its bar."""
    return KINDS[finding.kind].waiver(finding)


def left_over(finding: Finding) -> Decision:
    """The operator's decision on `finding`, which a writer left as it was
    after the phase that was to fix it."""
    return KINDS[finding.kind].left_over(finding)


# -- the line count -----------------------------------------------------------

def _git_files(root: Path, include: tuple[str, ...], exclude: tuple[str, ...],
               key: str, table: str = "refactor") -> list[str]:
    """The tracked files of `root` that `include` matches and `exclude` does
    not, as `git ls-files` names them: every tracked file `exclude` does not
    match where `include` is empty."""
    spec = [f":(top,glob){g}" for g in include]
    spec += [f":(top,glob,exclude){g}" for g in exclude]
    result = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", *spec],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise CheckError(
            f"`git ls-files` in {root} refused the globs of `{key}` in "
            f"`.aiworkflowrc`'s `[{table}]` table. Fix the glob it names.",
            result.stderr)
    return [name for name in result.stdout.split("\0") if name]


def _lines(path: Path) -> int | None:
    """The physical lines of a regular file: its newlines, and one more for
    a last line with none. None for what is not a regular file here — a
    symlink, a submodule, a file deleted from the tree."""
    if path.is_symlink() or not path.is_file():
        return None
    data = path.read_bytes()
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def _generated(cfg: project_config.ProjectConfig):
    """Whether a repo path is one the project's `[[file_classes]]` class as
    `generated`: the first of its rules to match decides."""
    rules = [(r["class"], labeller_files.compile_patterns(r["paths"]))
             for r in cfg.file_classes]

    def generated(name: str) -> bool:
        for cls, regex in rules:
            if regex.fullmatch(name):
                return cls == "generated"
        return False
    return generated


def _over(root: Path, names, bar: int, repo: str) -> list[Finding]:
    found = []
    for name in names:
        count = _lines(root / name)
        if count is not None and count > bar:
            found.append(Finding(repo=repo, path=name, kind=FILE_LINES,
                                 value=count, bar=bar))
    return found


# -- qlty's smells ------------------------------------------------------------

def _said(*streams: str) -> str:
    """What git or qlty said on `streams`, as a CheckError's output keeps
    it."""
    text = "\n".join(s.strip() for s in streams if s and s.strip())
    return text if len(text) <= SAID_LIMIT else text[:SAID_LIMIT] + "\n…"


def _find_qlty() -> str | None:
    """Where `qlty` is on the PATH; None where it is not."""
    return shutil.which(QLTY_BIN)


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise CheckError(f"`git {' '.join(args)}` in {root} failed.",
                         result.stderr or result.stdout)
    return result.stdout


def _qlty_pattern(pattern: str) -> str:
    """A `[[file_classes]]` pattern as a glob of qlty's: a pattern with no
    `/` matches the basename anywhere (`labeller_files.pattern_regex`)."""
    pattern = pattern.strip().lstrip("/")
    return pattern if "/" in pattern else f"**/{pattern}"


def _toml_list(key: str, values) -> list[str]:
    if not values:
        return [f"{key} = []"]
    return [f"{key} = [", *(f"  {json.dumps(v)}," for v in values), "]"]


def qlty_toml(cfg: project_config.ProjectConfig) -> str:
    """qlty's config for the repo, from its `[refactor]` table: the two
    smells the check reads, at the table's bars, every other smell off, and
    the migrations and the generated files left out. qlty's
    `exclude_patterns` replaces its own defaults."""
    table = cfg.refactor
    excludes = [*cfg.migration_paths,
                *(_qlty_pattern(p) for rule in cfg.file_classes
                  if rule["class"] == "generated" for p in rule["paths"])]
    lines = [
        "# The dev plugin's refactor check writes this file before each run "
        "of qlty,",
        "# from .aiworkflowrc's [refactor] table, and git ignores it "
        "(info/exclude).",
        'config_version = "0"',
        "",
        *_toml_list("exclude_patterns", list(dict.fromkeys(excludes))),
        "",
        *_toml_list("test_patterns", table.test_patterns),
        "",
        "[smells.function_complexity]",
        "enabled = true",
        f"threshold = {table.function_complexity}",
        "",
        "[smells.identical_code]",
        f"enabled = {'true' if table.identical_code else 'false'}",
    ]
    for smell in QLTY_OFF:
        lines += ["", f"[smells.{smell}]", "enabled = false"]
    return "\n".join(lines) + "\n"


def _write_qlty_config(root: Path, cfg: project_config.ProjectConfig) -> None:
    """`.qlty/qlty.toml` written from the table, `/.qlty/` in the repo's
    info/exclude first, so that the tree is as clean after the write as it
    was before. CheckError where git tracks `.qlty/`: the config is the
    plugin's to write, and the table's to set."""
    if _git(root, "ls-files", "--", QLTY_DIR).strip():
        raise CheckError(
            f"git tracks `{QLTY_DIR}/` in {root}, where the refactor check "
            f"writes qlty's config itself before each run, from "
            f"`.aiworkflowrc`'s `[refactor]` table.",
            fix=f"Remove `{QLTY_DIR}/` from git (`git rm -r --cached "
                f"{QLTY_DIR}`) and commit; set what it held in the "
                f"`[refactor]` table.")
    exclude = Path(_git(root, "rev-parse", "--git-path",
                        "info/exclude").strip())
    if not exclude.is_absolute():
        exclude = root / exclude
    text = exclude.read_text() if exclude.is_file() else ""
    if QLTY_IGNORE not in (line.strip() for line in text.splitlines()):
        exclude.parent.mkdir(parents=True, exist_ok=True)
        if text and not text.endswith("\n"):
            text += "\n"
        exclude.write_text(f"{text}{QLTY_IGNORE}\n")
    (root / QLTY_DIR).mkdir(exist_ok=True)
    (root / QLTY_CONFIG).write_text(qlty_toml(cfg))


def _run_qlty(root: Path) -> subprocess.CompletedProcess:
    """qlty's smells over the repo at `root`, run from it: qlty walks from
    the cwd, and names its paths from the repo root."""
    return subprocess.run(QLTY_ARGV, cwd=root, capture_output=True, text=True,
                          timeout=QLTY_TIMEOUT)


def _qlty_issues(root: Path) -> list[dict]:
    """What qlty finds in the repo at `root`, its JSON issues. CheckError
    where it does not run, fails, or answers no list."""
    cmd = " ".join(QLTY_ARGV)
    see = (f"Run `{cmd}` in {root} to see qlty's error, and fix what it "
           f"names: a check that cannot count does not pass.")
    try:
        result = _run_qlty(root)
    except subprocess.TimeoutExpired:
        raise CheckError(f"qlty did not finish in {root} within "
                         f"{QLTY_TIMEOUT} seconds.", fix=see) from None
    except OSError as e:
        raise CheckError(f"qlty could not run in {root}: `{cmd}`: {e}.",
                         fix=see) from None
    if result.returncode != 0:
        raise CheckError(f"qlty could not run in {root} "
                         f"(rc={result.returncode}).",
                         _said(result.stderr, result.stdout), fix=see)
    try:
        issues = json.loads(result.stdout)
    except ValueError as e:
        raise CheckError(f"qlty gave no JSON in {root}: {e}.",
                         _said(result.stderr, result.stdout),
                         fix=see) from None
    if not isinstance(issues, list):
        raise CheckError(f"qlty gave no list of issues in {root}.",
                         _said(result.stdout), fix=see)
    return [issue for issue in issues if isinstance(issue, dict)]


def _int(value) -> int:
    """A number of qlty's, which may come as a float; 0 where it is none."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _location(data) -> tuple[str, int, int] | None:
    """A qlty location as (path, line, end); None where it names no path."""
    if not isinstance(data, dict) or not isinstance(data.get("path"), str):
        return None
    lines = data.get("range") if isinstance(data.get("range"), dict) else {}
    start = _int(lines.get("startLine"))
    return data["path"], start, _int(lines.get("endLine")) or start


def _function_name(issue: dict) -> str:
    """A function's name: qlty's fingerprint of it, else the end of its
    message, `... (count = 36): foo`."""
    prints = issue.get("partialFingerprints")
    name = prints.get("function.name") if isinstance(prints, dict) else None
    if isinstance(name, str) and name:
        return name
    message = issue.get("message")
    return message.rpartition("): ")[2] if isinstance(message, str) else ""


def _functions(issues: list[dict], keep: set[str],
               table: project_config.Refactor) -> list[Finding]:
    allowed = {(entry[1], entry[2]) for entry in table.allow
               if entry[0] == project_config.ALLOW_FUNCTION}
    found = []
    for issue in issues:
        if issue.get("ruleKey") != QLTY_FUNCTION:
            continue
        where = _location(issue.get("location"))
        if where is None or where[0] not in keep:
            continue
        name = _function_name(issue)
        if (where[0], name) in allowed:
            continue
        props = issue.get("properties")
        props = props if isinstance(props, dict) else {}
        found.append(Finding(
            repo=REPO, path=where[0], kind=FUNCTION_COMPLEXITY,
            value=_int(issue.get("value") or props.get("actual")),
            bar=table.function_complexity, function=name, line=where[1],
            end=where[2]))
    return sorted(found, key=lambda f: (f.path, f.line, f.function))


def _repo_apps(root: Path) -> RepoApps:
    """The apps of the repo at `root`, the root app alone where it has no
    manifest. CheckError where kc cannot list the components of one it has."""
    if not (root / kc_environment.MANIFEST_REL).is_file():
        return RepoApps({}, root)
    try:
        return RepoApps(kc_environment.load_project_dirs(root), root)
    except (Bailout, OSError) as e:
        raise CheckError(f"kc could not list the components of {root}.",
                         getattr(e, "details", "") or str(e),
                         fix=COMPONENTS_FIX) from None


def _copy_groups(issues: list[dict]) -> list[dict]:
    """The groups of copies in qlty's `issues`, each its `copies`, the value
    qlty gave at each and at most, and the bar. qlty reports a group of N
    copies as N issues, one at each copy with the others beside it, and the
    group is its structural hash, or its locations where it has none."""
    groups: dict[tuple, dict] = {}
    for issue in issues:
        if issue.get("ruleKey") != QLTY_IDENTICAL:
            continue
        props = issue.get("properties")
        props = props if isinstance(props, dict) else {}
        here = _location(issue.get("location"))
        others = issue.get("otherLocations")
        copies = {where for where in [here, *map(_location, others
                                                 if isinstance(others, list)
                                                 else ())]
                  if where is not None}
        digest = props.get("structural_hash")
        key = (("hash", str(digest)) if digest not in (None, "")
               else ("at", frozenset(copies)))
        group = groups.setdefault(key, {"copies": set(), "values": {},
                                        "value": 0, "bar": 0})
        group["copies"] |= copies
        value = _int(issue.get("value") or props.get("actual"))
        if here is not None:
            group["values"][here] = value
        group["value"] = max(group["value"], value)
        group["bar"] = group["bar"] or _int(props.get("threshold"))
    return list(groups.values())


def _within_apps(copies: list[tuple[str, int, int]],
                 apps: RepoApps) -> list[list[tuple[str, int, int]]]:
    """One group's `copies` as each app with two or more of them has them,
    and once where two apps hold the same ones."""
    of_app: dict[str, list[tuple[str, int, int]]] = {}
    for copy in copies:
        for app in apps.apps_of(copy[0]):
            of_app.setdefault(app, []).append(copy)
    found = []
    for mine in of_app.values():
        if len(mine) > 1 and mine not in found:
            found.append(mine)
    return found


def _identical(issues: list[dict], keep: set[str], apps: RepoApps,
               table: project_config.Refactor) -> list[Finding]:
    """One finding per group of copies and app that has two or more of them,
    less the ones whose files `allow` names."""
    allowed = {entry[1] for entry in table.allow
               if entry[0] == project_config.ALLOW_IDENTICAL}
    found = []
    for group in _copy_groups(issues):
        kept = sorted(c for c in group["copies"] if c[0] in keep)
        for copies in _within_apps(kept, apps):
            if tuple(sorted({path for path, _, _ in copies})) in allowed:
                continue
            (path, line, end), *rest = copies
            found.append(Finding(
                repo=REPO, path=path, kind=IDENTICAL_CODE,
                value=group["values"].get((path, line, end), group["value"]),
                bar=group["bar"], line=line, end=end,
                others=tuple(f"{p}:{s}-{e}" for p, s, e in rest)))
    return sorted(found, key=lambda f: (f.path, f.line, f.others))


def _smells(root: Path, cfg: project_config.ProjectConfig,
            generated) -> list[Finding]:
    """qlty's two smells in the repo at `root`, by its `[refactor]` table:
    the functions at or over the bar, then the identical code within each
    app, each in path and line order, of the files the line count would
    take — a file git tracks, no migration, not generated — less what
    `allow` allows. kc is asked for the apps only where the table has the
    check look for identical code."""
    if _find_qlty() is None:
        raise CheckError(QLTY_MISSING, fix=QLTY_MISSING_FIX)
    apps = _repo_apps(root) if cfg.refactor.identical_code else None
    _write_qlty_config(root, cfg)
    issues = _qlty_issues(root)
    keep = {name for name in _git_files(root, (), cfg.migration_paths,
                                        "paths", table="migrations")
            if not generated(name)}
    found = _functions(issues, keep, cfg.refactor)
    if apps is not None:
        found += _identical(issues, keep, apps, cfg.refactor)
    return found


def check(root: Path, *, spec_root: Path | None = None) -> list[Finding]:
    """What in the repo at `root`, and in its spec repo, owes a refactor,
    by its `.aiworkflowrc` as it reads now: the repo's findings first — the
    files over the limit, then, where the table runs qlty, the functions at
    or over its bar and the identical code — then the spec repo's, each in
    path order. [] where the config sets no `[refactor]` table. `spec_root`
    stands in for the config's `spec_repo`, for a caller whose spec tree is
    checked out elsewhere. Raises project_config.ConfigError for a config
    that does not load, CheckError where it cannot count."""
    root = Path(root)
    cfg = project_config.load(root)
    table = cfg.refactor
    if table is None:
        return []
    generated = _generated(cfg)
    names = [n for n in _git_files(root, table.paths, table.exclude,
                                   "paths` or `exclude")
             if not generated(n)]
    findings = _over(root, sorted(names), table.max_lines, REPO)
    if table.qlty:
        findings += _smells(root, cfg, generated)
    if table.spec_paths:
        spec = Path(spec_root) if spec_root is not None else cfg.spec_repo
        if spec is None or not (spec / ".git").exists():
            raise CheckError(
                f"`spec_paths` in `.aiworkflowrc`'s `[refactor]` table name "
                f"pages of the spec repo, and there is no git repo at {spec}. "
                f"Point `spec_repo` at it, or clone it.")
        spec_names = _git_files(spec, table.spec_paths, (), "spec_paths")
        findings += _over(spec, sorted(spec_names), table.max_lines, SPEC)
    return findings


def _toplevel(start: Path) -> Path:
    """The git toplevel of `start`; CheckError where it is in no git repo."""
    result = subprocess.run(["git", "-C", str(start), "rev-parse",
                             "--show-toplevel"], capture_output=True, text=True)
    if result.returncode != 0:
        raise CheckError(f"{start} is in no git repo. Run from the code repo, "
                         f"or name it with --root.", result.stderr)
    return Path(result.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print what in a repo owes a refactor, one line per "
                    "finding, by its `.aiworkflowrc`'s `[refactor]` table.")
    parser.add_argument("--root", type=Path,
                        help="the code repo (default: the git toplevel of the "
                             "current directory)")
    args = parser.parse_args(argv)
    try:
        root = args.root if args.root is not None else _toplevel(Path.cwd())
        findings = check(root)
    except project_config.ConfigError as e:
        print(e, file=sys.stderr)
        return 2
    except CheckError as e:
        print(e, file=sys.stderr)
        if e.output:
            print(e.output, file=sys.stderr)
        if e.fix:
            print(e.fix, file=sys.stderr)
        return 2
    for finding in findings:
        print(describe(finding))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
