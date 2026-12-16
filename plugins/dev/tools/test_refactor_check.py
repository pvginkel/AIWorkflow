"""Tests for the refactor check — what in a repo owes a refactor.

The subject is `refactor_check.check` over real git repos in a temporary
directory, and the text its callers build a phase and an entry from.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_refactor_check.py` or via pytest.
"""

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
_spec = importlib.util.spec_from_file_location(
    "refactor_check", _HERE / "refactor_check.py")
refactor_check = importlib.util.module_from_spec(_spec)
# Registered before exec: @dataclass resolves its annotations through
# sys.modules[cls.__module__], which a bare spec-load leaves unset.
sys.modules["refactor_check"] = refactor_check
_spec.loader.exec_module(refactor_check)
project_config = refactor_check.project_config


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True,
                   capture_output=True)


def repo(path: Path, files: dict[str, int | str], untracked=()) -> Path:
    """A git repo at `path` with `files` committed — a count is a file of
    that many lines, a string its text — and `untracked` left uncommitted."""
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    for name, body in files.items():
        f = path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body if isinstance(body, str)
                     else "".join(f"line {i}\n" for i in range(body)))
    git(path, "add", "-A")
    for name in untracked:
        (path / name).write_text("x\n" * 50)
    return path


def config(root: Path, text: str) -> None:
    (root / project_config.CONFIG_NAME).write_text(text)


def found(findings):
    return [(f.repo, f.path, f.value) for f in findings]


def test_no_table_holds_no_file_to_a_limit():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"big.py": 5000})
        config(root, "")
        assert refactor_check.check(root) == []


def test_a_tracked_file_its_paths_match_over_the_limit_is_a_finding():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {
            "a/big.py": 11, "a/at.py": 10, "a/small.py": 3,
            "a/big.txt": 40, "b/old/big.py": 40, "deep/x/y/z.md": 12,
            "gen/api.py": 40, "gen/keep.py": 40,
        }, untracked=["a/untracked.py"])
        config(root, '[refactor]\nmax_lines = 10\n'
               'paths = ["**/*.py", "**/*.md"]\nexclude = ["b/old/**"]\n'
               '[[file_classes]]\nclass = "code"\npaths = ["gen/keep.py"]\n'
               '[[file_classes]]\nclass = "generated"\npaths = ["gen/**"]\n')
        findings = refactor_check.check(root)
        # untracked, excluded, generated, at the limit and other suffixes are
        # not; the first file-class rule that matches decides
        assert found(findings) == [("repo", "a/big.py", 11),
                                   ("repo", "deep/x/y/z.md", 12),
                                   ("repo", "gen/keep.py", 40)], found(findings)
        assert {(f.kind, f.bar) for f in findings} == {("file_lines", 10)}


def test_a_last_line_with_no_newline_is_a_line():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": "1\n2\n3", "b.py": "1\n2\n",
                                        "c.py": ""})
        config(root, '[refactor]\nmax_lines = 2\npaths = ["*.py"]\n')
        assert found(refactor_check.check(root)) == [("repo", "a.py", 3)]


def test_the_spec_repos_pages_are_counted_through_spec_paths():
    with tempfile.TemporaryDirectory() as tmp:
        repo(Path(tmp) / "Specs", {
            "design/database.md": 30, "design/database/a.md": 31,
            "design/other.md": 50, "slices/x/plan.md": 50})
        root = repo(Path(tmp) / "app", {"a.py": 40})
        config(root, 'spec_repo = "../Specs"\n[refactor]\nmax_lines = 20\n'
               'paths = ["*.md"]\n'
               'spec_paths = ["design/database.md", "design/database/**/*.md"]\n')
        assert found(refactor_check.check(root)) == [
            ("spec", "design/database.md", 30),
            ("spec", "design/database/a.md", 31)]
        # a spec tree checked out elsewhere stands in for `spec_repo`
        other = repo(Path(tmp) / "elsewhere", {"design/database.md": 25})
        assert found(refactor_check.check(root, spec_root=other)) == [
            ("spec", "design/database.md", 25)]


def test_spec_paths_with_no_spec_repo_to_count_in_is_an_error():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 1})
        config(root, 'spec_repo = "../Missing"\n[refactor]\nmax_lines = 20\n'
               'paths = ["*.py"]\nspec_paths = ["design/*.md"]\n')
        try:
            refactor_check.check(root)
        except refactor_check.CheckError as e:
            assert "no git repo" in str(e) and "Missing" in str(e), e
        else:
            raise AssertionError("a spec repo that is not there counted")


def test_the_config_is_read_when_the_check_is_called():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 40})
        config(root, "")
        assert refactor_check.check(root) == []
        config(root, '[refactor]\nmax_lines = 20\npaths = ["*.py"]\n')
        assert found(refactor_check.check(root)) == [("repo", "a.py", 40)]


def test_a_config_that_does_not_load_is_the_configs_error():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 40})
        config(root, '[refactor]\nmax_lines = 0\npaths = ["*.py"]\n')
        try:
            refactor_check.check(root)
        except project_config.ConfigError as e:
            assert "positive whole number" in str(e), e
        else:
            raise AssertionError("a limit of 0 loaded")


def test_the_phase_text_lists_the_findings_and_carries_the_kinds_brief():
    findings = [
        refactor_check.Finding("repo", "backend/app/big.py", "file_lines", 1512, 1000),
        refactor_check.Finding("spec", "design/database.md", "file_lines", 12218, 1000),
    ]
    assert refactor_check.phase_title("backend", findings) == \
        "Split the files over 1,000 lines in backend"
    text = refactor_check.phase_text(findings)
    assert text.startswith("Files over 1,000 lines:\n\n"), text
    assert "- `backend/app/big.py`: 1,512 lines, over the limit of 1,000" in text
    assert "- the spec repo's `design/database.md`: 12,218 lines" in text
    assert "about 667 lines" in text and "never retype it" in text
    assert "Behaviour does not change." in text


def test_a_waiver_names_the_key_that_stops_holding_the_file():
    repo_finding = refactor_check.Finding("repo", "a/table.py", "file_lines", 1200, 1000)
    spec_finding = refactor_check.Finding("spec", "design/x.md", "file_lines", 1200, 1000)
    assert refactor_check.waiver(repo_finding) == (
        "add `\"a/table.py\"` to `exclude` in `.aiworkflowrc`'s `[refactor]` table")
    assert "narrow `spec_paths`" in refactor_check.waiver(spec_finding)


def test_a_finding_left_over_is_a_decision_with_the_waiver_recommended():
    finding = refactor_check.Finding("repo", "a/table.py", "file_lines", 1200, 1000)
    decision = refactor_check.left_over(finding)
    assert decision.headline == \
        "Exclude `a/table.py` from the line limit, or split it?"
    assert [label for label, _ in decision.options] == ["Exclude it", "Split it"]
    assert decision.recommend == "Exclude it"
    assert all(line.startswith("Fix now: ") for _, line in decision.options)
    assert refactor_check.waiver(finding) in decision.options[0][1]
    spec = refactor_check.Finding("spec", "design/x.md", "file_lines", 1200, 1000)
    assert refactor_check.left_over(spec).headline.startswith(
        "Exclude the spec repo's `design/x.md`")


def cli(*args, cwd):
    """The check's command, run as a caller runs it: its exit, stdout and
    stderr."""
    proc = subprocess.run([sys.executable, str(_HERE / "refactor_check.py"),
                           *map(str, args)], cwd=cwd, capture_output=True,
                          text=True)
    return proc.returncode, proc.stdout, proc.stderr


def test_the_command_finding_nothing_prints_nothing_and_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 5})
        config(root, '[refactor]\nmax_lines = 20\npaths = ["*.py"]\n')
        assert cli(cwd=root) == (0, "", "")


def test_the_command_prints_a_line_per_finding_and_exits_1():
    with tempfile.TemporaryDirectory() as tmp:
        repo(Path(tmp) / "Specs", {"design/big.md": 30})
        root = repo(Path(tmp) / "app", {"a.py": 40, "sub/b.py": 25, "c.py": 3})
        config(root, 'spec_repo = "../Specs"\n[refactor]\nmax_lines = 20\n'
               'paths = ["**/*.py"]\nspec_paths = ["design/*.md"]\n')
        # run from a subdirectory: the root is the cwd's git toplevel
        code, out, err = cli(cwd=root / "sub")
        assert (code, err) == (1, ""), (code, err)
        assert out.splitlines() == [
            "`a.py`: 40 lines, over the limit of 20",
            "`sub/b.py`: 25 lines, over the limit of 20",
            "the spec repo's `design/big.md`: 30 lines, over the limit of 20",
        ], out
        # --root names the repo wherever the command runs
        assert cli("--root", root, cwd=tmp)[:2] == (1, out)


def test_the_command_that_cannot_count_exits_2_with_the_message():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 40})
        config(root, '[refactor]\nmax_lines = 0\npaths = ["*.py"]\n')
        code, out, err = cli(cwd=root)
        assert (code, out) == (2, ""), (code, out)
        assert "positive whole number" in err, err
        config(root, 'spec_repo = "../Missing"\n[refactor]\nmax_lines = 20\n'
               'paths = ["*.py"]\nspec_paths = ["design/*.md"]\n')
        code, out, err = cli(cwd=root)
        assert (code, out) == (2, "") and "no git repo" in err, (code, err)
        # outside any git repo there is no toplevel to count in
        code, out, err = cli(cwd=tmp)
        assert (code, out) == (2, "") and "--root" in err, (code, err)


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
