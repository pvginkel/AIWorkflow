#!/usr/bin/env python3
"""The refactor slice — the slice `/dev:refactor` writes and runs.

`/dev:refactor` is the ad hoc refactoring run, the fix preflight names when
the refactor check finds more over the bars of `.aiworkflowrc`'s
`[refactor]` table than a plain commit fixes. Its slice has no plan loop: this
tool writes it in the project's spec repo, from the check's findings, and the
run loop runs it. Its `plan.md` has no phases, because the run's refactoring
counts when the run starts and appends one split phase per Target. The words
are the same for every such run; nothing here counts lines or knows a kind of
finding, and every kind-specific word comes from `refactor_check`
(`KINDS[kind].noun`, `describe`), so a new kind there changes nothing here.

Run from the code repo, whose git toplevel is the repo checked (`--root`
names another):

    refactor_slice.py write [--json] [--root <repo>]
    refactor_slice.py issue <slice-dir> <id>

`write` runs the check. Where it finds nothing, it writes and commits
nothing. Otherwise it takes the slice's number from
`allocate-next-slice.sh`, writes `slices/<NNN>_refactor/` with `slice.md`,
`plan.md` and `verification.json`, adds the slice's line to the spec README's
`## Pending` section, and commits those paths by name in the spec repo
(`docs/spec-tree.md`). `slices/.next-slice`, the allocator's counter, is
host-local and git-ignored, so no commit holds it. It prints `slice: <path>`,
or with `--json` the slice's path, number, title, card title and findings,
`"slice": null` where there is nothing to run.

`issue` writes the slice card's id into `slice.md`'s front matter as
`issue: <id>`, the line the run loop reads the card from, and commits it.

Exit codes: 0 done, or nothing to write · 2 the check cannot count, the
config does not load, the spec repo cannot take the slice, or git refused;
the message is on stderr, nothing is committed, and the spec tree is left as
it was found.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import close_slice  # noqa: E402
import project_config  # noqa: E402
import refactor_check  # noqa: E402

ALLOCATE = _HERE / "allocate-next-slice.sh"
CHECK = _HERE / "refactor_check.py"

# The folder's slug, after its number.
SLUG = "refactor"

# The run's two requirements: the same for every such run, and the plan's
# and the criteria's words too.
REQUIREMENTS = (
    "Nothing the `[refactor]` table holds is over its bar, in the repo or in "
    "the spec repo, but what a writer leaves as the brief allows, such as a "
    "file that is one unit, which the run asks the operator about.",
    "Every suite is green.",
)

FRONT_MATTER_FENCE = "---"
ISSUE_KEY = "issue"
NUMBER_RE = re.compile(r"^(\d+)(?:_|$)")
CARD_ID_RE = re.compile(r"^\S+$")


class SliceError(Exception):
    """The slice cannot be written or changed. Its message is
    operator-facing: what failed and what fixes it."""


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise SliceError(f"`git {' '.join(args)}` in {root} failed: "
                         f"{result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def _toplevel(start: Path) -> Path:
    try:
        return Path(_git(start, "rev-parse", "--show-toplevel").strip())
    except SliceError:
        raise SliceError(f"{start} is in no git repo. Run from the code "
                         f"repo, or name it with --root.") from None


def _commit(root: Path, paths: list[str], message: str) -> None:
    """Commit `paths` of the repo at `root` by name, and nothing else."""
    _git(root, "add", "--", *paths)
    _git(root, "commit", "-q", "-m", message, "--", *paths)


def _by_kind(findings: list[refactor_check.Finding]):
    """Each present kind, in `KINDS` order, with its findings."""
    for kind in refactor_check.KINDS.values():
        mine = [f for f in findings if f.kind == kind.name]
        if mine:
            yield kind, mine


def _noun(kind: refactor_check.Kind, mine: list[refactor_check.Finding]) -> str:
    return kind.noun.format(bar=mine[0].bar)


def title(findings: list[refactor_check.Finding]) -> str:
    """`Refactor: ` and each present kind's noun, first letter lowercased."""
    nouns = [_noun(kind, mine) for kind, mine in _by_kind(findings)]
    return "Refactor: " + ", ".join(n[:1].lower() + n[1:] for n in nouns)


def _found(findings: list[refactor_check.Finding]) -> str:
    blocks = []
    for kind, mine in _by_kind(findings):
        listing = "\n".join(f"- {refactor_check.describe(f)}" for f in mine)
        blocks.append(f"{_noun(kind, mine)}:\n\n{listing}")
    return "\n\n".join(blocks)


def _table(table: project_config.Refactor | None) -> str:
    """The `[refactor]` table as project_config loaded it, a line per
    field: globs backticked, `allow`'s entries as the file writes them, an
    empty set of either `none`, a switch `true` or `false`."""
    if table is None:
        return "none"
    lines = []
    for field in dataclasses.fields(table):
        value = getattr(table, field.name)
        if isinstance(value, tuple):
            shown = ", ".join(
                f"`{project_config.allow_toml(v) if isinstance(v, tuple) else v}`"
                for v in value) or "none"
        elif isinstance(value, bool):
            shown = "true" if value else "false"
        else:
            shown = str(value)
        lines.append(f"- `{field.name}`: {shown}")
    return "\n".join(lines)


def slice_text(findings: list[refactor_check.Finding],
               table: project_config.Refactor | None) -> str:
    return f"""# {title(findings)}

Fix what the refactor check finds over the bars of `.aiworkflowrc`'s `[refactor]` table, which preflight refuses planning on while it finds anything. Behaviour does not change.

This is an ad hoc refactoring run, `/dev:refactor`, with no plan loop: its plan has no phases, and the run's refactoring appends one per Target from its own count when the run starts.

## Requirements

1. {REQUIREMENTS[0]}
2. {REQUIREMENTS[1]}

These are the ad hoc refactoring run's own, the same for every such run, and not an operator's words.

## Found when the slice was written

{_found(findings)}

The run counts again when it starts, and its phases fix what that count finds.

## The table

{_table(table)}
"""  # noqa: E501


def plan_text(number: str, findings: list[refactor_check.Finding]) -> str:
    return f"""# Slice {number} — {title(findings)}

The plan of an ad hoc refactoring run, `/dev:refactor`. It has no phases of its own: the run's refactoring counts when the run starts, appends one phase per Target with its kind's brief, and counts again once they have merged.

## Requirements / rulings

- R1: {REQUIREMENTS[0]}
- R2: {REQUIREMENTS[1]}
"""  # noqa: E501


def verification() -> dict:
    """The run's two criteria, unearned. No `owed_after`: the run settles
    both (`docs/plan-template.md` § verification.json)."""
    def item(vid: str, area: str, description: str) -> dict:
        return {"id": vid, "area": area, "description": description,
                "verdict": None, "rationale": "", "evidence": []}
    return {"items": [
        item("V01", "refactor",
             f"{REQUIREMENTS[0]} `python3 {CHECK}`, run from the code repo, "
             f"prints what is over."),
        item("V02", "suites", REQUIREMENTS[1]),
    ]}


def readme_line(number: str, findings: list[refactor_check.Finding]) -> str:
    return (f"- **{number}** — {title(findings)}: the ad hoc refactoring run, "
            f"{len(findings)} found when it was written")


def _pending(readme: Path) -> tuple[str, list[str], int]:
    """The README's text, its lines, and where a new Pending line goes —
    after the section's last entry, above the heading that ends it, as the
    close-out reads the section (close_slice.py)."""
    if not readme.is_file():
        raise SliceError(f"the spec README is not there: {readme}")
    text = readme.read_text(encoding="utf-8")
    lines = text.splitlines()
    try:
        start, end = close_slice.section_bounds(lines,
                                                close_slice.PENDING_HEADING)
    except close_slice.Precondition as e:
        raise SliceError(f"{e}: {readme}. Add the section, which lists the "
                         f"slices still to run, and write again.") from None
    return text, lines, close_slice.last_entry_end(lines, start, end)


def _spaced(lines: list[str], at: int, entry: str) -> list[str]:
    """`entry` as inserted at `at`: a blank line before it where it would
    follow a heading or prose, and after it where a heading would follow."""
    block = [entry]
    before = lines[at - 1] if at > 0 else ""
    if before.strip() and not (close_slice.BULLET_RE.match(before)
                               or close_slice.CONTINUATION_RE.match(before)):
        block.insert(0, "")
    if at < len(lines) and close_slice.HEADING_RE.match(lines[at]):
        block.append("")
    return block


def _allocate(spec: Path) -> str:
    result = subprocess.run(["bash", str(ALLOCATE), str(spec)],
                            capture_output=True, text=True)
    number = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"\d{3}", number):
        raise SliceError(f"allocate-next-slice.sh gave no number for {spec}: "
                         f"{result.stderr.strip() or number}")
    return number


def write(root: Path) -> dict:
    """Write and commit the slice for what the check finds in the repo at
    `root`: its folder, number, title, card title and findings, or `slice`
    None and nothing written where it finds nothing."""
    findings = refactor_check.check(root)
    if not findings:
        return {"slice": None, "findings": []}
    cfg = project_config.load(root)
    spec = cfg.spec_repo
    if spec is None:
        raise SliceError(f"`.aiworkflowrc` at {root} sets no `spec_repo`, "
                         f"where the slice is written.")
    readme = spec / "README.md"
    _pending(readme)    # before a number is taken; read again to write
    number = _allocate(spec)

    folder = spec / "slices" / f"{number}_{SLUG}"
    text, lines, insert_at = _pending(readme)
    rel = folder.relative_to(spec).as_posix()
    the_title = title(findings)
    folder.mkdir()
    try:
        (folder / "slice.md").write_text(slice_text(findings, cfg.refactor),
                                         encoding="utf-8")
        (folder / "plan.md").write_text(plan_text(number, findings),
                                        encoding="utf-8")
        (folder / "verification.json").write_text(
            json.dumps(verification(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        lines[insert_at:insert_at] = _spaced(lines, insert_at,
                                             readme_line(number, findings))
        readme.write_text(
            "\n".join(lines) + ("\n" if text.endswith("\n") else ""),
            encoding="utf-8")
        _commit(spec, [f"{rel}/slice.md", f"{rel}/plan.md",
                       f"{rel}/verification.json", "README.md"],
                f"slice {number}: {the_title}, written by /dev:refactor")
    except BaseException:
        # The shared spec tree is left as it was found: no half-written
        # folder, no Pending line for a slice that is not there.
        subprocess.run(["git", "-C", str(spec), "reset", "-q", "--", rel,
                        "README.md"], capture_output=True)
        shutil.rmtree(folder, ignore_errors=True)
        readme.write_text(text, encoding="utf-8")
        raise
    return {"slice": str(folder.resolve()), "number": number,
            "title": the_title, "card_title": f"[{number}] {the_title}",
            "findings": [refactor_check.describe(f) for f in findings]}


def with_issue(text: str, card: str) -> str:
    """`text` with `issue: <card>` in its front matter: the existing line's
    value replaced, else a line added at the block's top, else a block
    opened at the top of the file. A first `---` that never closes is no
    front matter, as the run loop reads it."""
    lines = text.splitlines(keepends=True)
    close = None
    if lines and lines[0].strip() == FRONT_MATTER_FENCE:
        close = next((i for i in range(1, len(lines))
                      if lines[i].strip() == FRONT_MATTER_FENCE), None)
    if close is None:
        return f"---\n{ISSUE_KEY}: {card}\n---\n\n{text}"
    for i in range(1, close):
        key, sep, _ = lines[i].partition(":")
        if sep and key.strip() == ISSUE_KEY:
            lines[i] = f"{ISSUE_KEY}: {card}\n"
            return "".join(lines)
    lines.insert(1, f"{ISSUE_KEY}: {card}\n")
    return "".join(lines)


def issue(slice_dir: Path, card: str) -> Path:
    """Write the slice card's id into `slice.md` and commit it by name;
    the file's path."""
    if not CARD_ID_RE.match(card):
        raise SliceError(f"{card!r} is no card id: one word, such as AIWF-12.")
    slice_dir = Path(slice_dir).resolve()
    slice_md = slice_dir / "slice.md"
    if not slice_md.is_file():
        raise SliceError(f"{slice_dir} holds no slice.md to name the card in.")
    slice_md.write_text(with_issue(slice_md.read_text(encoding="utf-8"), card),
                        encoding="utf-8")
    root = _toplevel(slice_dir)
    rel = slice_md.relative_to(root.resolve()).as_posix()
    if _git(root, "status", "--porcelain", "--", rel).strip():
        match = NUMBER_RE.match(slice_dir.name)
        number = match.group(1) if match else slice_dir.name
        _commit(root, [rel], f"slice {number}: its card {card}")
    return slice_md


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write and commit the slice /dev:refactor runs.")
    verbs = parser.add_subparsers(dest="verb", required=True)
    w = verbs.add_parser("write", help="write the slice for what the "
                         "refactor check finds, and commit it")
    w.add_argument("--json", action="store_true",
                   help="print the slice as JSON")
    w.add_argument("--root", type=Path,
                   help="the code repo (default: the git toplevel of the "
                        "current directory)")
    i = verbs.add_parser("issue", help="write the slice card's id into "
                         "slice.md, and commit it")
    i.add_argument("slice_dir", type=Path)
    i.add_argument("id")
    args = parser.parse_args(argv)

    try:
        if args.verb == "issue":
            path = issue(args.slice_dir, args.id)
            print(f"{path}: {ISSUE_KEY}: {args.id}")
            return 0
        root = args.root if args.root is not None else _toplevel(Path.cwd())
        result = write(root)
    except (SliceError, project_config.ConfigError) as e:
        print(e, file=sys.stderr)
        return 2
    except refactor_check.CheckError as e:
        print(e, file=sys.stderr)
        if e.output:
            print(e.output, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif result["slice"] is None:
        print("nothing: the refactor check finds nothing over the "
              "[refactor] table's bars")
    else:
        print(f"slice: {result['slice']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
