"""Tests for the refactor check — what in a repo owes a refactor.

The subject is `refactor_check.check` over real git repos in a temporary
directory, and the text its callers build a phase and an entry from. qlty is
faked: the module's `_find_qlty` and `_run_qlty` are replaced, or a fake
`qlty` stands first on PATH, or a PATH holds none; the real one is never run.
kc is faked the same two ways, by `kc_environment.load_project_dirs` or a `kc`
on PATH.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_refactor_check.py` or via pytest.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import kc_environment  # noqa: E402
import refactor_check  # noqa: E402
from testkit_driver import Bailout, patched  # noqa: E402
from testkit_gate import apps_components  # noqa: E402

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


# -- qlty's smells -------------------------------------------------------------

QLTY_RC = '[refactor]\nmax_lines = 1000\npaths = ["**/*.py"]\nqlty = true\n'


def commit(root):
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")


def git_out(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True).stdout


def function_issue(path, name, count, start=10, end=90, fingerprint=True):
    """qlty's issue for a function at or over the bar, as `--json` gives it:
    camelCase, empty fields left out."""
    issue = {
        "tool": "qlty", "driver": "structure",
        "ruleKey": "function-complexity",
        "message": f"Function with high complexity (count = {count}): {name}",
        "level": "LEVEL_MEDIUM", "language": "LANGUAGE_PYTHON",
        "category": "CATEGORY_STRUCTURE", "value": count,
        "location": {"path": path, "range": {
            "startLine": start, "startColumn": 1, "endLine": end,
            "endColumn": 20, "startByte": 100, "endByte": 2000}},
        "properties": {"actual": count, "threshold": 35},
        "mode": "MODE_BLOCK",
    }
    if fingerprint:
        issue["partialFingerprints"] = {"function.name": name}
    return issue


def identical_issues(copies, lines=28, mass=81, digest="9a1f"):
    """qlty's issues for one group of identical code: one at each copy
    `(path, start line)`, with the others beside it. The numbers of its
    properties come as floats."""
    def where(path, start):
        return {"path": path, "range": {"startLine": start,
                                        "endLine": start + lines - 1}}
    issues = []
    for i, (path, start) in enumerate(copies):
        properties = {"mass": float(mass), "threshold": 15.0,
                      "actual": float(lines), "count": float(len(copies))}
        if digest is not None:
            properties["structural_hash"] = digest
        issues.append({
            "tool": "qlty", "driver": "duplication",
            "ruleKey": "identical-code",
            "message": f"Found {lines} lines of identical code in "
                       f"{len(copies)} locations (mass = {mass})",
            "level": "LEVEL_MEDIUM", "language": "LANGUAGE_PYTHON",
            "category": "CATEGORY_DUPLICATION", "value": lines,
            "location": where(path, start),
            "otherLocations": [where(p, n) for j, (p, n) in enumerate(copies)
                               if j != i],
            "properties": properties,
        })
    return issues


def answered(issues=(), returncode=0, stderr="", stdout=None):
    """qlty's run as `_run_qlty` returns it: a blank line, then the JSON."""
    out = ("\n" + json.dumps(list(issues), indent=2) + "\n"
           if stdout is None else stdout)
    return subprocess.CompletedProcess(refactor_check.QLTY_ARGV, returncode,
                                       out, stderr)


@contextlib.contextmanager
def qlty(answer=(), present=True):
    """`_find_qlty` finding qlty on the PATH where `present`, and `_run_qlty`
    answering `answer` — the issues, a CompletedProcess, or an exception it
    raises. Yields the calls: `which` for each look on the PATH, and the
    root of each run of qlty."""
    calls = []

    def find():
        calls.append("which")
        return "/usr/local/bin/qlty" if present else None

    def run(root):
        calls.append(Path(root))
        if isinstance(answer, BaseException):
            raise answer
        if isinstance(answer, subprocess.CompletedProcess):
            return answer
        return answered(answer)
    saved = refactor_check._find_qlty, refactor_check._run_qlty
    refactor_check._find_qlty, refactor_check._run_qlty = find, run
    try:
        yield calls
    finally:
        refactor_check._find_qlty, refactor_check._run_qlty = saved


def cannot_count(root):
    try:
        refactor_check.check(root)
    except refactor_check.CheckError as e:
        return e
    raise AssertionError("a check that cannot count counted")


def smells(findings):
    return [(f.kind, f.path, f.function, f.line, f.end, f.others, f.value,
             f.bar) for f in findings if f.kind != "file_lines"]


def fake_tool(bin_dir: Path, name: str, script: str) -> None:
    tool = bin_dir / name
    tool.write_text("#!/bin/sh\n" + script)
    tool.chmod(0o755)


@contextlib.contextmanager
def on_path(bin_dir: Path, *, alone: bool = False):
    """`bin_dir` first on PATH, or, `alone`, the whole of it."""
    saved = os.environ["PATH"]
    os.environ["PATH"] = (str(bin_dir) if alone
                          else f"{bin_dir}{os.pathsep}{saved}")
    try:
        yield
    finally:
        os.environ["PATH"] = saved


def test_with_qlty_off_qlty_is_neither_looked_for_nor_run():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 40})
        config(root, '[refactor]\nmax_lines = 20\npaths = ["*.py"]\n'
               'function_complexity = 10\n')
        with qlty(AssertionError("qlty ran")) as calls:
            assert found(refactor_check.check(root)) == [("repo", "a.py", 40)]
        assert calls == []
        assert not (root / ".qlty").exists()


def test_qlty_asked_for_and_not_on_the_path_is_an_error_with_its_fix():
    """The fix says the image lacks qlty, and names no tool container."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 4})
        config(root, QLTY_RC)
        with qlty(AssertionError("qlty ran"), present=False) as calls:
            e = cannot_count(root)
        assert calls == ["which"]
        assert str(e) == ("The `[refactor]` table asks for qlty (`qlty = "
                          "true`), and `qlty` is not on this environment's "
                          "PATH.")
        assert e.fix == ("This environment's image lacks qlty, which "
                         "KubeCoder's dev image carries: `kc env restart` "
                         "starts the environment on the image's latest "
                         "build. Where that build lacks qlty too, the image "
                         "is to get it.")
        assert "use: qlty" not in e.fix and "tool container" not in e.fix
        assert not (root / ".qlty").exists()


def test_qlty_is_found_on_the_path_or_not_at_all():
    """A fake `qlty` on PATH is found there; a PATH that holds none finds
    none."""
    with tempfile.TemporaryDirectory() as tmp:
        with_qlty, without = Path(tmp) / "with", Path(tmp) / "without"
        with_qlty.mkdir()
        without.mkdir()
        fake_tool(with_qlty, "qlty", "exit 0\n")
        with on_path(with_qlty, alone=True):
            assert refactor_check._find_qlty() == str(with_qlty / "qlty")
        with on_path(without, alone=True):
            assert refactor_check._find_qlty() is None


def test_qlty_is_run_from_the_path_at_the_repo_root():
    """A fake `qlty` first on PATH: the run is `qlty smells`, no `cexec`,
    from the root, so that its paths are the repo's."""
    with tempfile.TemporaryDirectory() as tmp:
        bin_dir = Path(tmp) / "bin"
        bin_dir.mkdir()
        root = repo(Path(tmp) / "app", {"a.py": 4})
        said = Path(tmp) / "said"
        fake_tool(bin_dir, "qlty", f'pwd -P > {said}\necho "$@" >> {said}\n'
                                   'printf "\\n[]\\n"\n')
        with on_path(bin_dir):
            result = refactor_check._run_qlty(root)
        assert (result.returncode, result.stdout) == (0, "\n[]\n")
        assert said.read_text().splitlines() == [
            str(root.resolve()),
            "smells --all --json --no-snippets --quiet"]


def test_qlty_that_cannot_run_is_an_error_with_what_it_said():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 4})
        config(root, QLTY_RC)
        failed = answered(returncode=99, stdout="",
                          stderr="Error: No qlty config found\n")
        with qlty(failed) as calls:
            e = cannot_count(root)
        assert calls == ["which", root]
        assert str(e) == f"qlty could not run in {root} (rc=99)."
        assert e.output == "Error: No qlty config found"
        assert e.fix.startswith(
            "Run `qlty smells --all --json --no-snippets --quiet` "
            f"in {root} to see qlty's error")
        assert "a check that cannot count does not pass" in e.fix
        for raised, says in (
                (subprocess.TimeoutExpired(refactor_check.QLTY_ARGV, 900),
                 "did not finish"),
                (FileNotFoundError("qlty"), "could not run")):
            with qlty(raised):
                e = cannot_count(root)
            assert says in str(e) and e.fix, e


def test_qlty_answering_no_list_of_issues_is_an_error():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 4})
        config(root, QLTY_RC)
        for stdout, says in (("\nAnalyzing all targets...\n", "gave no JSON"),
                             ("", "gave no JSON"),
                             ('\n{"issues": []}\n', "no list of issues")):
            with qlty(answered(stdout=stdout)):
                e = cannot_count(root)
            assert says in str(e) and e.fix, (stdout, e)


def test_a_qlty_folder_git_tracks_is_an_error():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {
            "a.py": 4, ".qlty/qlty.toml": 'config_version = "0"\n'})
        config(root, QLTY_RC)
        with qlty() as calls:
            e = cannot_count(root)
        assert calls == ["which"]
        assert "git tracks `.qlty/`" in str(e), e
        assert "git rm -r --cached .qlty" in e.fix
        assert (root / ".qlty/qlty.toml").read_text() == 'config_version = "0"\n'


def test_the_check_writes_qltys_config_from_the_table_and_git_ignores_it():
    """The table's bars and test patterns, every other smell off, the
    migrations and the generated files left out in qlty's globs; written
    each call, ignored through info/exclude once, the tree left clean, in a
    linked worktree too, whose info/exclude is the repo's."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 4})
        config(root, QLTY_RC + 'function_complexity = 20\n'
               'identical_code = false\ntest_patterns = ["spec/**"]\n'
               '[migrations]\npaths = ["db/versions/*.py"]\ncheck = "true"\n'
               '[[file_classes]]\nclass = "code"\npaths = ["keep/**"]\n'
               '[[file_classes]]\nclass = "generated"\n'
               'paths = ["gen/**", "*.lock", "/api/out/**"]\n')
        commit(root)
        exclude = root / ".git/info/exclude"
        before = exclude.read_text()
        with qlty() as calls:
            assert refactor_check.check(root) == []
            assert refactor_check.check(root) == []
        assert calls == ["which", root, "which", root]
        assert exclude.read_text() == before + "/.qlty/\n"
        assert git_out(root, "status", "--porcelain") == ""
        assert (root / ".qlty/qlty.toml").read_text().startswith(
            "# The dev plugin's refactor check writes this file")
        with open(root / ".qlty/qlty.toml", "rb") as f:
            written = tomllib.load(f)
        assert written.pop("smells") == {
            "function_complexity": {"enabled": True, "threshold": 20},
            "identical_code": {"enabled": False},
            **{name: {"enabled": False} for name in refactor_check.QLTY_OFF}}
        assert written == {
            "config_version": "0",
            "exclude_patterns": ["db/versions/*.py", "gen/**", "**/*.lock",
                                 "api/out/**"],
            "test_patterns": ["spec/**"]}

        # a linked worktree's info/exclude is the repo's own
        exclude.write_text(before.rstrip("\n"))
        tree = Path(tmp) / "tree"
        git(root, "worktree", "add", "-q", str(tree))
        with qlty():
            refactor_check.check(tree)
        assert exclude.read_text() == before + "/.qlty/\n"
        assert (tree / ".qlty/qlty.toml").is_file()
        assert git_out(tree, "status", "--porcelain") == ""


def test_a_table_with_no_excludes_writes_an_empty_list_and_qltys_defaults():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 4})
        config(root, QLTY_RC)
        with qlty():
            refactor_check.check(root)
        with open(root / ".qlty/qlty.toml", "rb") as f:
            written = tomllib.load(f)
        assert written["exclude_patterns"] == []
        assert written["test_patterns"] == [
            "**/tests/**", "**/*.test.*", "**/*.spec.*"]
        assert written["smells"]["function_complexity"] == {
            "enabled": True, "threshold": 35}
        assert written["smells"]["identical_code"] == {"enabled": True}


def test_a_function_at_or_over_the_bar_is_a_finding_named_by_qlty():
    """Its name from qlty's fingerprint, else the end of its message; its
    lines, its count, and the table's bar."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"src/a.py": 4, "src/b.py": 4})
        config(root, QLTY_RC)
        with qlty([function_issue("src/b.py", "run", 35, 3, 40,
                                  fingerprint=False),
                   function_issue("src/a.py", "handle", 41.0)]):
            findings = refactor_check.check(root)
        assert smells(findings) == [
            ("function_complexity", "src/a.py", "handle", 10, 90, (), 41, 35),
            ("function_complexity", "src/b.py", "run", 3, 40, (), 35, 35)]
        assert all(f.repo == "repo" for f in findings)


def test_a_group_of_identical_code_is_one_finding_at_its_first_copy():
    """qlty gives a group of N copies as N issues: one finding for each
    group, at its first copy in path and line order, the others beside it;
    keyed by the structural hash, or by the copies where there is none.
    Another rule's issue is no finding."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", dict.fromkeys(
            ("a.py", "b.py", "c.py", "d.py", "e.py"), 4))
        config(root, QLTY_RC)
        issues = [*identical_issues([("b.py", 40), ("a.py", 1)]),
                  *identical_issues([("d.py", 7), ("c.py", 5), ("a.py", 100)],
                                    lines=12, digest="77c0"),
                  *identical_issues([("e.py", 1), ("e.py", 50)], lines=20,
                                    digest=None),
                  {"ruleKey": "similar-code", "location": {"path": "a.py"}}]
        with qlty(issues):
            findings = refactor_check.check(root)
        assert smells(findings) == [
            ("identical_code", "a.py", "", 1, 28, ("b.py:40-67",), 28, 15),
            ("identical_code", "a.py", "", 100, 111,
             ("c.py:5-16", "d.py:7-18"), 12, 15),
            ("identical_code", "e.py", "", 1, 20, ("e.py:50-69",), 20, 15)]


def test_identical_code_switched_off_is_no_finding():
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {"a.py": 4, "b.py": 4})
        config(root, QLTY_RC + "identical_code = false\n")
        with qlty(identical_issues([("a.py", 1), ("b.py", 1)])):
            assert refactor_check.check(root) == []


def test_qltys_findings_are_of_the_files_the_line_count_would_take():
    """qlty walks the disk: an untracked file, a migration and a generated
    file are dropped as the line count drops them, the first file-class rule
    that matches deciding, and a group left with fewer than two copies with
    them."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {
            "a.py": 4, "b.py": 4, "db/versions/001.py": 4, "gen/api.py": 4,
            "gen/keep.py": 4}, untracked=["new.py"])
        config(root, QLTY_RC +
               '[migrations]\npaths = ["db/versions/*.py"]\ncheck = "true"\n'
               '[[file_classes]]\nclass = "code"\npaths = ["gen/keep.py"]\n'
               '[[file_classes]]\nclass = "generated"\npaths = ["gen/**"]\n')
        issues = [function_issue(path, "f", 50) for path in (
            "a.py", "new.py", "db/versions/001.py", "gen/api.py",
            "gen/keep.py")]
        issues += identical_issues([("a.py", 1), ("b.py", 1),
                                    ("gen/api.py", 1)])
        issues += identical_issues([("a.py", 60), ("new.py", 1)], digest="2")
        issues += identical_issues([("b.py", 60), ("db/versions/001.py", 1)],
                                   digest="3")
        with qlty(issues):
            findings = refactor_check.check(root)
        assert [(f.kind, f.path, f.others) for f in findings] == [
            ("function_complexity", "a.py", ()),
            ("function_complexity", "gen/keep.py", ()),
            ("identical_code", "a.py", ("b.py:1-28",))]


def test_allow_lets_a_function_and_a_group_of_copies_stand():
    """A function by its file and name; a group by its files, all of them,
    once the copies the count would not take are dropped."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", dict.fromkeys(
            ("a.py", "b.py", "c.py", "gen/x.py"), 4))
        config(root, QLTY_RC + 'allow = [\n'
               '  { path = "a.py", function = "table" },\n'
               '  { identical = ["b.py", "a.py"] },\n'
               '  { identical = ["c.py"] },\n'
               ']\n'
               '[[file_classes]]\nclass = "generated"\npaths = ["gen/**"]\n')
        issues = [function_issue("a.py", "table", 60),
                  function_issue("a.py", "other", 60, 100, 160),
                  function_issue("b.py", "table", 60),
                  *identical_issues([("a.py", 1), ("b.py", 1)]),
                  *identical_issues([("a.py", 50), ("b.py", 50),
                                     ("gen/x.py", 1)], digest="2"),
                  *identical_issues([("a.py", 90), ("b.py", 90), ("c.py", 1)],
                                    digest="3"),
                  *identical_issues([("c.py", 1), ("c.py", 40)], digest="4")]
        with qlty(issues):
            findings = refactor_check.check(root)
        assert [(f.kind, f.path, f.function, f.line) for f in findings] == [
            ("function_complexity", "a.py", "other", 100),
            ("function_complexity", "b.py", "table", 10),
            ("identical_code", "a.py", "", 90)]


# A repo whose manifest gives several apps, with the files the copies are in.
MANIFEST = str(kc_environment.MANIFEST_REL)
CORE_API, CORE_WEB, CORE_LIB = ("apps/core/backend/api.py",
                                "apps/core/frontend/web.py",
                                "apps/core/libs/lib.py")
CORE_DOCS = "apps/core/docs/build.py"
PROJECTS_API, PROJECTS_DB = ("apps/projects/backend/api.py",
                             "apps/projects/backend/db.py")
ROOT_LIB, ROOT_SCRIPT = "libs/pilot-ui/lib.py", "scripts/tool.py"
APPS_FILES = {MANIFEST: "projects: {}\n", **dict.fromkeys(
    (CORE_API, CORE_WEB, CORE_LIB, CORE_DOCS, PROJECTS_API, PROJECTS_DB,
     ROOT_LIB, ROOT_SCRIPT), 4)}


def of_apps(issues, *, table="", components=apps_components):
    """What the check finds of `issues` in that repo, `table` added to its
    `[refactor]` table and kc listing `components`."""
    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", APPS_FILES)
        config(root, QLTY_RC + table)
        with qlty(issues), patched(kc_environment,
                                   load_project_dirs=components):
            return refactor_check.check(root)


def test_identical_code_is_looked_for_within_each_app():
    """A group of copies is cut by app, by where each file sits: an app with
    two or more has a finding of its own copies, and one copy in each of two
    apps is none. The root app's copies count among themselves, and a file in
    an app's folder outside its components is the app's."""
    findings = of_apps([
        *identical_issues([(CORE_API, 1), (PROJECTS_API, 1)], digest="1"),
        *identical_issues([(CORE_API, 40), (PROJECTS_API, 40), (CORE_LIB, 1),
                           (PROJECTS_DB, 1), (ROOT_LIB, 1)], digest="2"),
        *identical_issues([(CORE_WEB, 1), (CORE_DOCS, 1), (ROOT_LIB, 40)],
                          digest="3"),
        *identical_issues([(ROOT_LIB, 80), (ROOT_SCRIPT, 1), (CORE_WEB, 40)],
                          digest="4"),
        function_issue(PROJECTS_API, "handle", 41)])
    assert smells(findings) == [
        ("function_complexity", PROJECTS_API, "handle", 10, 90, (), 41, 35),
        ("identical_code", CORE_API, "", 40, 67, (f"{CORE_LIB}:1-28",), 28, 15),
        ("identical_code", PROJECTS_API, "", 40, 67, (f"{PROJECTS_DB}:1-28",),
         28, 15),
        ("identical_code", ROOT_LIB, "", 80, 107, (f"{ROOT_SCRIPT}:1-28",),
         28, 15)]
    core = findings[1]
    for text in (refactor_check.describe(core), refactor_check.waiver(core),
                 refactor_check.phase_text([core]),
                 str(refactor_check.left_over(core))):
        assert CORE_LIB in text and "apps/projects" not in text \
            and ROOT_LIB not in text


def test_a_repo_whose_names_have_no_colon_is_one_app():
    issues = identical_issues([(CORE_API, 1), (PROJECTS_API, 1), (ROOT_LIB, 1)])
    [finding] = of_apps(issues, components=lambda cwd: {
        "root": cwd, "backend": cwd / "apps/core/backend",
        "web": cwd / "apps/projects"})
    assert (finding.path, finding.others) == (
        CORE_API, (f"{PROJECTS_API}:1-28", f"{ROOT_LIB}:1-28"))


def test_copies_that_two_apps_hold_alike_are_one_finding():
    """Two apps with a component each in one folder both hold its files."""
    [finding] = of_apps(
        identical_issues([(PROJECTS_API, 1), (PROJECTS_DB, 1)]),
        components=lambda cwd: {
            **apps_components(cwd), "reports:jobs": cwd / "apps/projects/backend"})
    assert (finding.path, finding.others) == (PROJECTS_API,
                                              (f"{PROJECTS_DB}:1-28",))


def test_allow_is_held_against_the_copies_of_one_app():
    """An entry of one app's files lets its copies stay, wherever else the
    group has some; one that names another app's file too lets none."""
    issues = identical_issues([(CORE_API, 1), (CORE_LIB, 1), (PROJECTS_API, 1),
                               (PROJECTS_DB, 1)])
    for files, left in (((CORE_API, CORE_LIB), [PROJECTS_API]),
                        ((CORE_API, CORE_LIB, PROJECTS_API, PROJECTS_DB),
                         [CORE_API, PROJECTS_API])):
        findings = of_apps(issues, table="allow = [{ identical = "
                                         f"{json.dumps(files)} }}]\n")
        assert [f.path for f in findings] == left


def test_a_manifest_kc_cannot_list_is_an_error_where_identical_code_is_on():
    """Said before qlty runs, with kc's own words; with the kind off, and in a
    repo with no manifest, kc is not asked."""
    def refuses(cwd):
        raise Bailout("protocol_failure", details="yaml: line 3: did not find")

    def missing(cwd):
        raise FileNotFoundError("no such file: 'kc'")

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(Path(tmp) / "app", {MANIFEST: "projects: [\n", "a.py": 4,
                                        "b.py": 4})
        issues = identical_issues([("a.py", 1), ("b.py", 1)])
        config(root, QLTY_RC)
        for lists, said in ((refuses, "yaml: line 3: did not find"),
                            (missing, "no such file: 'kc'")):
            with qlty(issues) as calls, \
                    patched(kc_environment, load_project_dirs=lists):
                e = cannot_count(root)
            assert calls == ["which"]
            assert str(e) == f"kc could not list the components of {root}."
            assert (e.output, e.fix) == (said, refactor_check.COMPONENTS_FIX)
            assert "`.kubecoder/project.yaml`" in e.fix
        with qlty(issues), patched(kc_environment, load_project_dirs=refuses):
            config(root, QLTY_RC + "identical_code = false\n")
            assert refactor_check.check(root) == []
            config(root, QLTY_RC)
            (root / MANIFEST).unlink()
            assert [f.path for f in refactor_check.check(root)] == ["a.py"]


def test_the_findings_come_lines_first_then_functions_then_copies_then_spec():
    with tempfile.TemporaryDirectory() as tmp:
        repo(Path(tmp) / "Specs", {"design/big.md": 30})
        root = repo(Path(tmp) / "app", {"z.py": 30, "a.py": 4, "b.py": 4})
        config(root, 'spec_repo = "../Specs"\n[refactor]\nmax_lines = 20\n'
               'paths = ["*.py"]\nspec_paths = ["design/*.md"]\nqlty = true\n')
        with qlty([*identical_issues([("b.py", 1), ("a.py", 1)]),
                   function_issue("b.py", "g", 40),
                   function_issue("a.py", "f", 40, 50, 99),
                   function_issue("a.py", "e", 40, 1, 40)]):
            findings = refactor_check.check(root)
        assert [(f.repo, f.kind, f.path, f.function) for f in findings] == [
            ("repo", "file_lines", "z.py", ""),
            ("repo", "function_complexity", "a.py", "e"),
            ("repo", "function_complexity", "a.py", "f"),
            ("repo", "function_complexity", "b.py", "g"),
            ("repo", "identical_code", "a.py", ""),
            ("spec", "file_lines", "design/big.md", "")]


FUNCTION = refactor_check.Finding("repo", "src/app.py", "function_complexity",
                                  41, 35, function="handle", line=10, end=90)
COPIES = refactor_check.Finding("repo", "a.py", "identical_code", 28, 15,
                                line=1, end=28,
                                others=("b.py:40-67", "a.py:100-127"))
LINES = refactor_check.Finding("repo", "src/app.py", "file_lines", 1512, 1000)


def test_each_kind_describes_its_findings_in_its_own_words():
    assert refactor_check.describe(FUNCTION) == (
        "`src/app.py`, `handle` (lines 10–90): complexity 41, at or over the "
        "bar of 35")
    assert refactor_check.describe(COPIES) == (
        "`a.py` lines 1–28: identical to `b.py` lines 40–67 and `a.py` lines "
        "100–127")
    assert [refactor_check.short(f) for f in (LINES, FUNCTION, COPIES)] == [
        "`src/app.py`", "`src/app.py` `handle`", "`a.py` (identical code)"]


def test_a_phase_of_several_kinds_has_one_title_and_each_kinds_brief():
    assert refactor_check.phase_title("backend", [COPIES, FUNCTION, LINES]) == (
        "Split the files over 1,000 lines, cut the functions at complexity 35 "
        "or over and merge the identical code in backend")
    assert refactor_check.phase_title("backend", [COPIES]) == \
        "Merge the identical code in backend"
    assert refactor_check.phase_title("root", [FUNCTION, COPIES]) == (
        "Cut the functions at complexity 35 or over and merge the identical "
        "code in root")
    text = refactor_check.phase_text([COPIES, FUNCTION, LINES])
    assert text.index("Files over 1,000 lines:") \
        < text.index("Functions at complexity 35 or over:\n\n- `src/app.py`, "
                     "`handle` (lines 10–90)") \
        < text.index("Identical code:\n\n- `a.py` lines 1–28")
    assert ("- Each function comes out under complexity 35, qlty's cognitive "
            "complexity.") in text
    assert "- One copy stays, and every caller uses it" in text
    assert text.count("- Behaviour does not change.") == 3


def test_each_kind_waives_with_its_own_entry_and_asks_its_own_question():
    assert refactor_check.waiver(FUNCTION) == (
        'add `{ path = "src/app.py", function = "handle" }` to `allow` in '
        "`.aiworkflowrc`'s `[refactor]` table")
    assert refactor_check.waiver(COPIES) == (
        'add `{ identical = ["a.py", "b.py"] }` to `allow` in '
        "`.aiworkflowrc`'s `[refactor]` table")
    for finding, headline, labels, done in (
            (FUNCTION, "Allow `handle` in `src/app.py` (line 10) to stay "
                       "whole, or cut it?", ["Allow it", "Cut it"],
             "the fixes pass cuts it under the brief"),
            (COPIES, "Allow the identical code in `a.py` (line 1), `b.py` "
                     "(line 40) and `a.py` (line 100), or merge it?",
             ["Allow it", "Merge it"],
             "the fixes pass merges it under the brief")):
        decision = refactor_check.left_over(finding)
        assert decision.headline == headline
        assert [label for label, _ in decision.options] == labels
        assert decision.recommend == "Allow it"
        assert decision.why.startswith("Allowing it is recommended.")
        assert decision.consequence.startswith(
            "preflight refuses every planning of this project on the ")
        assert all(line.startswith("Fix now: ") for _, line in decision.options)
        assert refactor_check.waiver(finding) in decision.options[0][1]
        assert done in decision.options[1][1]
    # one headline for each finding: two functions of one name in a file,
    # two groups in the same files
    twin = refactor_check.Finding("repo", "src/app.py", "function_complexity",
                                  50, 35, function="handle", line=200, end=260)
    other = refactor_check.Finding("repo", "a.py", "identical_code", 30, 15,
                                   line=300, end=330,
                                   others=("b.py:1-31", "a.py:400-430"))
    assert len({refactor_check.left_over(f).headline
                for f in (FUNCTION, twin, COPIES, other)}) == 4


def test_a_finding_keeps_every_field_through_its_record():
    """state.json's form, JSON and back, every field kept; a record written
    before the qlty fields (0.10.155) reads as the finding it was."""
    for finding in (LINES, FUNCTION, COPIES):
        data = json.loads(json.dumps(refactor_check.record(finding)))
        assert refactor_check.of_record(data) == finding
        assert refactor_check.of_record({**data, "reported": True}) == finding
    old = {"repo": "repo", "path": "src/app.py", "kind": "file_lines",
           "value": 1512, "bar": 1000, "reported": False}
    assert refactor_check.of_record(old) == LINES


def test_the_command_that_cannot_count_prints_the_checks_fix():
    """A PATH holding git alone, so no qlty: exit 2, the message and then
    the fix on stderr."""
    with tempfile.TemporaryDirectory() as tmp:
        bin_dir = Path(tmp) / "bin"
        bin_dir.mkdir()
        (bin_dir / "git").symlink_to(shutil.which("git"))
        root = repo(Path(tmp) / "app", {"a.py": 4})
        config(root, QLTY_RC)
        with on_path(bin_dir, alone=True):
            code, out, err = cli(cwd=root)
        assert (code, out) == (2, ""), (code, out, err)
        assert err.splitlines() == [refactor_check.QLTY_MISSING,
                                    refactor_check.QLTY_MISSING_FIX], err


def test_the_command_says_what_kc_said_of_a_manifest_it_cannot_list():
    with tempfile.TemporaryDirectory() as tmp:
        bin_dir = Path(tmp) / "bin"
        bin_dir.mkdir()
        fake_tool(bin_dir, "kc", 'echo "no component: $*" >&2\nexit 1\n')
        fake_tool(bin_dir, "qlty", 'printf "\\n[]\\n"\n')
        root = repo(Path(tmp) / "app", {MANIFEST: "projects: [\n", "a.py": 4})
        config(root, QLTY_RC)
        with on_path(bin_dir):
            code, out, err = cli(cwd=root)
        assert (code, out) == (2, ""), (code, out, err)
        assert err.splitlines() == [
            f"kc could not list the components of {root.resolve()}.",
            "`kc project list --output=json` failed (rc=1): no component: "
            "project list --output=json", refactor_check.COMPONENTS_FIX], err


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
