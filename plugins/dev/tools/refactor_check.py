#!/usr/bin/env python3
"""The refactor check — what in a repo owes a refactor.

One function, `check`, answers it for one repo with its own `.aiworkflowrc`,
and nothing outside this module knows how it is measured: preflight refuses
planning on its findings and warns on them before a run, and the run loop
appends a phase that splits them and counts again after it. A caller acts on
findings and never counts for itself, so a new kind of finding comes in here
and changes no caller.

A finding is a file, the kind of problem, the measured value and the bar it
is over. A kind carries its own text: the phase a writer fixes its findings
by, with its brief, and the decision the operator is asked for a finding a
writer left as it was. There is one kind:

- **`file_lines`**, a file over the line limit of the `[refactor]` table
  (`project_config.py`): a tracked file its `paths` match and its `exclude`
  does not, in the repo, or one its `spec_paths` match in the spec repo, whose
  physical lines are more than `max_lines`. A file the project's
  `[[file_classes]]` class as `generated` is left out, the rules tried in the
  file's order and the first that matches winning, as the labeller tries
  them; they are the code repo's, so they class none of the spec repo's
  pages.

    findings = refactor_check.check(repo_root)    # [] where no table is set
    refactor_check.describe(findings[0])          # "`a.py`: 1,512 lines, ..."

    python3 refactor_check.py [--root <repo>]

The command counts for the repo at `--root`, by default the git toplevel of
the directory it is run from, and prints one `describe` line per finding.
It exits 0 when it finds nothing, 1 when it finds something, and 2 when it
cannot count: a config that does not load, or a CheckError, whose message
goes to stderr with what git said.

The check reads the config when it is called, not when its caller started: a
slice whose last phase adds the table is checked by its own run.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_files  # noqa: E402
import project_config  # noqa: E402

# Where a finding's file is: the repo the check was called for, or its spec
# repo. A finding's `path` is relative to that repo's root.
REPO = "repo"
SPEC = "spec"

# The one kind of finding: a file over the line limit.
FILE_LINES = "file_lines"


class CheckError(Exception):
    """The check could not count: git refused a glob of the table, or the
    spec repo is not there. Its message is operator-facing and names the
    key to fix; `output` is what git said, verbatim."""

    def __init__(self, message: str, output: str = ""):
        super().__init__(message)
        self.output = output.rstrip("\n")


@dataclass(frozen=True)
class Finding:
    """One thing that owes a refactor: `path` in `repo` (REPO or SPEC) has
    the measured `value` of `kind`, over its `bar`."""

    repo: str
    path: str
    kind: str
    value: int
    bar: int


def _two_thirds(bar: int) -> int:
    """What a split aims for: about two thirds of the limit, so the file has
    room to grow before it crosses again."""
    return round(bar * 2 / 3)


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


@dataclass(frozen=True)
class Decision:
    """The operator's decision on a finding a writer left as it was: its
    `headline`, the question; `why`, the recommendation and its ground;
    `consequence`, what is met while it stands; `options`, each a label and
    its line, a `fix now` the run's fixes pass makes once ruled; and the
    option it `recommend`s."""

    headline: str
    why: str
    consequence: str
    options: list[tuple[str, str]]
    recommend: str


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


@dataclass(frozen=True)
class Kind:
    """A kind of finding, with what its callers need of it: `noun`, the
    findings it lists; `title`, the phase that fixes them; `brief`, that
    phase's instructions; `waiver`, the change to the table that stops
    holding one finding to its bar; `left_over`, the operator's decision on
    a finding a writer left as it was."""

    name: str
    noun: str
    title: str
    brief: Callable[[int], list[str]]
    waiver: Callable[[Finding], str]
    left_over: Callable[[Finding], Decision]


KINDS = {
    FILE_LINES: Kind(
        name=FILE_LINES,
        noun="Files over {bar:,} lines",
        title="Split the files over {bar:,} lines in {target}",
        brief=_lines_brief,
        waiver=_lines_waiver,
        left_over=_lines_left_over,
    ),
}


def describe(finding: Finding) -> str:
    """One finding on one line: where it is, what was measured, its bar."""
    where = "the spec repo's " if finding.repo == SPEC else ""
    return (f"{where}`{finding.path}`: {finding.value:,} lines, over the "
            f"limit of {finding.bar:,}")


def phase_title(target: str, findings: list[Finding]) -> str:
    """The title of the phase that fixes `findings` in `target` — its kind's,
    the first finding's where they are of several kinds."""
    first = findings[0]
    return KINDS[first.kind].title.format(bar=first.bar, target=target)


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


def _git_files(root: Path, include: tuple[str, ...], exclude: tuple[str, ...],
               key: str) -> list[str]:
    """The tracked files of `root` that `include` matches and `exclude` does
    not, as `git ls-files` names them."""
    spec = [f":(top,glob){g}" for g in include]
    spec += [f":(top,glob,exclude){g}" for g in exclude]
    result = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", *spec],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise CheckError(
            f"`git ls-files` in {root} refused the globs of `{key}` in "
            f"`.aiworkflowrc`'s `[refactor]` table. Fix the glob it names.",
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


def check(root: Path, *, spec_root: Path | None = None) -> list[Finding]:
    """What in the repo at `root`, and in its spec repo, owes a refactor,
    by its `.aiworkflowrc` as it reads now: the repo's findings first, then
    the spec repo's, each in path order. [] where the config sets no
    `[refactor]` table. `spec_root` stands in for the config's `spec_repo`,
    for a caller whose spec tree is checked out elsewhere. Raises
    project_config.ConfigError for a config that does not load, CheckError
    where it cannot count."""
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
        return 2
    for finding in findings:
        print(describe(finding))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
