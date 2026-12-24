"""Tests for the refactor slice — the slice `/dev:refactor` writes and runs.

The subject is `refactor_slice.py`'s two verbs, run as the stage runs them,
over real git repos in a temporary directory: a code repo whose
`.aiworkflowrc` names a sibling spec repo with `slices/` and a README. What
it writes is held to what its readers take: run_loop's plan parser, its
verification.json schema and its reading of slice.md, and close_slice's
check.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_refactor_slice.py` or via pytest.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    # Registered before exec: @dataclass resolves its annotations through
    # sys.modules[cls.__module__], which a bare spec-load leaves unset.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


refactor_slice = _load("refactor_slice")
refactor_check = refactor_slice.refactor_check
# The shared copy, never a second one in sys.modules: other suites patch
# it (test_close_out.py keeps the run records out of the plugin's data).
import run_loop  # noqa: E402

TOOL = _HERE / "refactor_slice.py"
CHECK = _HERE / "refactor_check.py"

README = """# Specs

The slices of the project.

## Pending

- **004** — Other: a slice filed before

## Completed

- **002** — Old: done
"""

CONFIG = ('spec_repo = "../Specs"\n[refactor]\nmax_lines = 20\n'
          'paths = ["**/*.py"]\nexclude = ["vendor/**", "gen/*.py"]\n'
          'spec_paths = ["design/*.md"]\n')

FOUND = [
    "`a.py`: 40 lines, over the limit of 20",
    "`pkg/b.py`: 25 lines, over the limit of 20",
    "the spec repo's `design/big.md`: 30 lines, over the limit of 20",
]


def git(root, *args) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True).stdout


def lines_of(count: int) -> str:
    return "".join(f"line {i}\n" for i in range(count))


def put(root: Path, files: dict[str, int | str]) -> None:
    for name, body in files.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body if isinstance(body, str) else lines_of(body))


def repos(tmp, *, config=CONFIG, readme=README) -> tuple[Path, Path]:
    """(the code repo, its spec repo): the code repo's files tracked, the
    spec repo's committed, with slice 004 in its backlog and the
    allocator's files git-ignored as /dev:onboard scaffolds them."""
    tmp = Path(tmp)
    spec = tmp / "Specs"
    spec.mkdir()
    git(spec, "init", "-q")
    git(spec, "config", "user.name", "Test")
    git(spec, "config", "user.email", "test@example.com")
    put(spec, {"README.md": readme, "design/big.md": 30, "design/notes.md": 5,
               ".gitignore": "slices/.next-slice\nslices/.slice-alloc.lock\n",
               "slices/backlog/004_other/slice.md": "# Other\n\nFiled.\n"})
    git(spec, "add", "-A")
    git(spec, "commit", "-q", "-m", "init")
    code = tmp / "app"
    code.mkdir()
    git(code, "init", "-q")
    put(code, {"a.py": 40, "pkg/b.py": 25, "c.py": 3, "vendor/v.py": 90,
               "gen/g.py": 90, ".aiworkflowrc": config})
    git(code, "add", "-A")
    return code, spec


def tool(*args, cwd):
    proc = subprocess.run([sys.executable, str(TOOL), *map(str, args)],
                          cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def write(code):
    rc, out, err = tool("write", "--json", cwd=code)
    assert rc == 0, (rc, out, err)
    return json.loads(out)


def commits(spec) -> int:
    return int(git(spec, "rev-list", "--count", "HEAD"))


def section(text: str, heading: str) -> list[str]:
    lines = text.splitlines()
    start = lines.index(heading) + 1
    end = next((i for i in range(start, len(lines))
                if lines[i].startswith("#")), len(lines))
    return lines[start:end]


SLICE_MD = """# Refactor: files over 20 lines

Fix what the refactor check finds over the bars of `.aiworkflowrc`'s `[refactor]` table, which preflight refuses planning on while it finds anything. Behaviour does not change.

This is an ad hoc refactoring run, `/dev:refactor`, with no plan loop: its plan has no phases, and the run's refactoring appends one per Target from its own count when the run starts.

## Requirements

1. Nothing the `[refactor]` table holds is over its bar, in the repo or in the spec repo, but what a writer leaves as the brief allows, such as a file that is one unit, which the run asks the operator about.
2. Every suite is green.

These are the ad hoc refactoring run's own, the same for every such run, and not an operator's words.

## Found when the slice was written

Files over 20 lines:

- `a.py`: 40 lines, over the limit of 20
- `pkg/b.py`: 25 lines, over the limit of 20
- the spec repo's `design/big.md`: 30 lines, over the limit of 20

The run counts again when it starts, and its phases fix what that count finds.

## The table

- `max_lines`: 20
- `paths`: `**/*.py`
- `exclude`: `vendor/**`, `gen/*.py`
- `spec_paths`: `design/*.md`
- `qlty`: false
- `function_complexity`: 35
- `identical_code`: true
- `test_patterns`: `**/tests/**`, `**/*.test.*`, `**/*.spec.*`
- `allow`: none
"""  # noqa: E501

PLAN_MD = """# Slice 005 — Refactor: files over 20 lines

The plan of an ad hoc refactoring run, `/dev:refactor`. It has no phases of its own: the run's refactoring counts when the run starts, appends one phase per Target with its kind's brief, and counts again once they have merged.

## Requirements / rulings

- R1: Nothing the `[refactor]` table holds is over its bar, in the repo or in the spec repo, but what a writer leaves as the brief allows, such as a file that is one unit, which the run asks the operator about.
- R2: Every suite is green.
"""  # noqa: E501


def test_nothing_over_the_bars_writes_and_commits_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        code, spec = repos(tmp, config=CONFIG.replace("max_lines = 20",
                                                      "max_lines = 100"))
        before = commits(spec)
        rc, out, err = tool("write", "--json", cwd=code)
        assert (rc, err) == (0, ""), (rc, err)
        assert json.loads(out) == {"slice": None, "findings": []}
        assert tool("write", cwd=code) == (
            0, "nothing: the refactor check finds nothing over the "
               "[refactor] table's bars\n", "")
        assert commits(spec) == before
        assert sorted(p.name for p in (spec / "slices").iterdir()) == ["backlog"]
        assert not (spec / "slices" / ".next-slice").exists()


def test_a_write_holds_the_findings_in_three_files_and_one_commit():
    with tempfile.TemporaryDirectory() as tmp:
        code, spec = repos(tmp)
        (spec / "design" / "notes.md").write_text("another session's edit\n")
        (spec / "scratch.txt").write_text("untracked\n")
        before = commits(spec)
        result = write(code / "pkg")    # the cwd's git toplevel is the root
        folder = spec / "slices" / "005_refactor"
        assert result == {
            "slice": str(folder.resolve()), "number": "005",
            "title": "Refactor: files over 20 lines",
            "card_title": "[005] Refactor: files over 20 lines",
            "findings": FOUND}, result
        assert sorted(p.name for p in folder.iterdir()) == [
            "plan.md", "slice.md", "verification.json"]
        assert (folder / "slice.md").read_text() == SLICE_MD
        assert (folder / "plan.md").read_text() == PLAN_MD

        readme = (spec / "README.md").read_text()
        assert section(readme, "## Pending") == [
            "", "- **004** — Other: a slice filed before",
            "- **005** — Refactor: files over 20 lines: the ad hoc refactoring "
            "run, 3 found when it was written", ""], readme
        assert section(readme, "## Completed") == ["", "- **002** — Old: done"]

        assert commits(spec) == before + 1
        shown = git(spec, "show", "--name-only", "--format=%s", "HEAD").split("\n")
        assert shown[0] == ("slice 005: Refactor: files over 20 lines, written "
                            "by /dev:refactor"), shown
        assert sorted(filter(None, shown[1:])) == [
            "README.md", "slices/005_refactor/plan.md",
            "slices/005_refactor/slice.md",
            "slices/005_refactor/verification.json"], shown
        # the unrelated dirty files stay as they were, and the counter is
        # host-local
        assert git(spec, "status", "--porcelain").splitlines() == [
            " M design/notes.md", "?? scratch.txt"]
        assert (spec / "design" / "notes.md").read_text() == \
            "another session's edit\n"
        assert (spec / "slices" / ".next-slice").read_text() == "006\n"
        assert git(spec, "ls-files", "slices/.next-slice") == ""


def test_the_plan_parses_to_no_phases_and_no_errors():
    with tempfile.TemporaryDirectory() as tmp:
        code, _ = repos(tmp)
        folder = Path(write(code)["slice"])
        assert run_loop.parse_plan((folder / "plan.md").read_text()) == ([], [])


def test_the_criteria_hold_the_schemas_keys_and_name_the_check():
    with tempfile.TemporaryDirectory() as tmp:
        code, _ = repos(tmp)
        folder = Path(write(code)["slice"])
        items = json.loads((folder / "verification.json").read_text())["items"]
        # every key of the schema but the `owed_` ones, which a criterion the
        # run settles leaves out (plan-template.md § verification.json)
        for item in items:
            assert set(item) == {key for key in run_loop.VERIFICATION_ITEM_KEYS
                                 if not key.startswith("owed_")}
            assert (item["verdict"], item["rationale"], item["evidence"]) == \
                (None, "", [])
        run_loop.assert_verification_keys(folder)
        assert [(i["id"], i["area"]) for i in items] == [
            ("V01", "refactor"), ("V02", "suites")]
        assert items[0]["description"] == (
            "Nothing the `[refactor]` table holds is over its bar, in the repo "
            "or in the spec repo, but what a writer leaves as the brief allows, "
            "such as a file that is one unit, which the run asks the operator "
            "about. "
            f"`python3 {CHECK}`, run from the code repo, prints what is over.")
        assert items[1]["description"] == "Every suite is green."


def test_close_slices_check_passes_on_the_written_slice():
    with tempfile.TemporaryDirectory() as tmp:
        code, _ = repos(tmp)
        folder = write(code)["slice"]
        proc = subprocess.run([sys.executable, str(_HERE / "close_slice.py"),
                               "--check", folder], capture_output=True,
                              text=True)
        assert proc.returncode == 0, proc.stderr
        assert "close-out would succeed" in proc.stdout


def test_two_writes_take_two_numbers():
    with tempfile.TemporaryDirectory() as tmp:
        code, spec = repos(tmp, config=CONFIG.replace(
            'exclude = ["vendor/**", "gen/*.py"]\n', ""))
        first, second = write(code), write(code)
        assert (first["number"], second["number"]) == ("005", "006")
        # with no `exclude`, vendor/ and gen/ are over too
        assert first["findings"] == second["findings"]
        assert len(first["findings"]) == 5, first["findings"]
        pending = section((spec / "README.md").read_text(), "## Pending")
        assert [line[:10] for line in pending if line] == [
            "- **004** ", "- **005** ", "- **006** "], pending
        slice_md = (Path(second["slice"]) / "slice.md").read_text()
        assert "- `exclude`: none\n" in slice_md, slice_md
        assert git(spec, "log", "--format=%s", "-2").splitlines() == [
            f"slice {n}: Refactor: files over 20 lines, written by /dev:refactor"
            for n in ("006", "005")]


def test_issue_opens_front_matter_the_run_loop_reads_the_card_from():
    with tempfile.TemporaryDirectory() as tmp:
        code, spec = repos(tmp)
        folder = Path(write(code)["slice"])
        rc, out, err = tool("issue", folder, "AIWF-9", cwd=tmp)
        assert (rc, err) == (0, ""), (rc, err)
        text = (folder / "slice.md").read_text()
        assert text == "---\nissue: AIWF-9\n---\n\n" + SLICE_MD
        assert run_loop.slice_card_and_title(folder) == {
            "card": "AIWF-9", "title": "Refactor: files over 20 lines"}
        assert run_loop.slice_intent(text).startswith(
            "Fix what the refactor check finds")
        shown = git(spec, "show", "--name-only", "--format=%s", "HEAD").split()
        assert shown[:4] == ["slice", "005:", "its", "card"], shown
        assert shown[4:] == ["AIWF-9", "slices/005_refactor/slice.md"], shown
        # naming the same card again changes nothing and commits nothing
        before = commits(spec)
        assert tool("issue", folder, "AIWF-9", cwd=tmp)[0] == 0
        assert commits(spec) == before


def test_issue_replaces_the_card_in_front_matter_and_keeps_the_rest():
    with tempfile.TemporaryDirectory() as tmp:
        _, spec = repos(tmp)
        folder = spec / "slices" / "007_other"
        put(folder, {"slice.md": "---\nissue: OLD-1\nneeds: 003\n---\n\n# T\n",
                     "keep.md": "uncommitted\n"})
        git(spec, "add", "--", "slices/007_other/slice.md")
        git(spec, "commit", "-q", "-m", "slice 007")
        assert tool("issue", folder, "NEW-2", cwd=spec)[0] == 0
        assert (folder / "slice.md").read_text() == \
            "---\nissue: NEW-2\nneeds: 003\n---\n\n# T\n"
        assert run_loop.slice_card_and_title(folder)["card"] == "NEW-2"
        assert git(spec, "log", "-1", "--format=%s") == \
            "slice 007: its card NEW-2\n"
        assert git(spec, "status", "--porcelain").splitlines() == [
            "?? slices/007_other/keep.md"]
        # front matter with no `issue:` takes it at its top
        (folder / "slice.md").write_text("---\nneeds: 003\n---\n\n# T\n")
        assert tool("issue", folder, "NEW-3", cwd=spec)[0] == 0
        assert (folder / "slice.md").read_text() == \
            "---\nissue: NEW-3\nneeds: 003\n---\n\n# T\n"
        assert run_loop.slice_card_and_title(folder)["card"] == "NEW-3"


def test_issue_on_a_folder_with_no_slice_md_is_an_error():
    with tempfile.TemporaryDirectory() as tmp:
        _, spec = repos(tmp)
        folder = spec / "slices" / "008_empty"
        folder.mkdir()
        rc, out, err = tool("issue", folder, "AIWF-1", cwd=spec)
        assert (rc, out) == (2, ""), (rc, out)
        assert "no slice.md" in err, err


def test_a_config_that_does_not_load_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        code, spec = repos(tmp, config=CONFIG.replace("max_lines = 20",
                                                      "max_lines = 0"))
        before = commits(spec)
        rc, out, err = tool("write", "--json", cwd=code)
        assert (rc, out) == (2, ""), (rc, out)
        assert "positive whole number" in err, err
        assert commits(spec) == before
        assert not (spec / "slices" / ".next-slice").exists()
        assert sorted(p.name for p in (spec / "slices").iterdir()) == ["backlog"]


def test_a_readme_with_no_pending_section_allocates_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        readme = README.replace("## Pending\n\n- **004** — Other: a slice "
                                "filed before\n\n", "")
        code, spec = repos(tmp, readme=readme)
        before = commits(spec)
        rc, out, err = tool("write", cwd=code)
        assert (rc, out) == (2, ""), (rc, out)
        assert "## Pending" in err, err
        assert commits(spec) == before
        assert not (spec / "slices" / ".next-slice").exists()
        assert sorted(p.name for p in (spec / "slices").iterdir()) == ["backlog"]
        assert (spec / "README.md").read_text() == readme


def test_a_commit_git_refuses_leaves_the_spec_tree_as_found():
    with tempfile.TemporaryDirectory() as tmp:
        code, spec = repos(tmp)
        hook = spec / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho refused >&2\nexit 1\n")
        hook.chmod(0o755)
        before = commits(spec)
        readme = (spec / "README.md").read_text()
        rc, out, err = tool("write", cwd=code)
        assert (rc, out) == (2, ""), (rc, out)
        assert "refused" in err, err
        assert commits(spec) == before
        assert sorted(p.name for p in (spec / "slices").iterdir()
                      if not p.name.startswith(".")) == ["backlog"]
        assert (spec / "README.md").read_text() == readme
        assert git(spec, "status", "--porcelain", "--untracked-files=no") == ""


def test_an_empty_pending_section_takes_the_line_between_blank_lines():
    with tempfile.TemporaryDirectory() as tmp:
        readme = README.replace("- **004** — Other: a slice filed before\n\n", "")
        code, spec = repos(tmp, readme=readme)
        write(code)
        assert section((spec / "README.md").read_text(), "## Pending") == [
            "", "- **005** — Refactor: files over 20 lines: the ad hoc "
            "refactoring run, 3 found when it was written", ""]


def test_the_words_of_each_kind_come_from_the_check():
    """A kind the check adds changes nothing here: the title and the
    findings take its noun, in KINDS order, and `describe`'s line."""
    lines = refactor_check.Finding("repo", "a.py", "file_lines", 1512, 1000)
    assert refactor_slice.title([lines]) == "Refactor: files over 1,000 lines"
    kinds = refactor_check.KINDS
    other = refactor_check.Kind(name="other", noun="Functions over {bar:,} paths",
                                title="", brief=None, waiver=None,
                                left_over=None,
                                describe=lambda f: f"`{f.path}`: {f.value} paths",
                                short=None)
    refactor_check.KINDS = {"other": other, **kinds}
    try:
        odd = refactor_check.Finding("repo", "b.py", "other", 30, 25)
        assert refactor_slice.title([lines, odd]) == \
            "Refactor: functions over 25 paths, files over 1,000 lines"
        text = refactor_slice.slice_text([lines, odd], None)
        assert ("Functions over 25 paths:\n\n- " + refactor_check.describe(odd)
                + "\n\nFiles over 1,000 lines:\n\n- "
                + refactor_check.describe(lines) + "\n") in text, text
    finally:
        refactor_check.KINDS = kinds


def test_the_table_shows_the_qlty_keys_as_the_file_writes_them():
    table = refactor_slice.project_config.Refactor(
        max_lines=1000, paths=("**/*.py",), qlty=True, function_complexity=40,
        identical_code=False, test_patterns=("tests/**",),
        allow=(("function", "a.py", "run"), ("identical", ("a.py", "b.py"))))
    assert refactor_slice._table(table).splitlines()[4:] == [
        "- `qlty`: true",
        "- `function_complexity`: 40",
        "- `identical_code`: false",
        "- `test_patterns`: `tests/**`",
        '- `allow`: `{ path = "a.py", function = "run" }`, '
        '`{ identical = ["a.py", "b.py"] }`']


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
