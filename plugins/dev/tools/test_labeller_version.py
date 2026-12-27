"""Tests for labeller_version — the labeller's own version, and the check that a change to
the labeller's code is not released without a bump of it (docs/labeller.md § Running it).

The labeller's code is the closure of `labeller.py`'s imports among the tools: every module of
the tools folder it imports, at any depth, lazy imports included, tests left out. A file of it
changed since the release this tree stands on (the merge base with `origin/main`) needs
`labeller_version.py`'s VERSION above the release's. The release that first carries
`labeller_version.py` has nothing to compare with and passes.

The check's cases run in temp repos; the real check runs on this repo, and is skipped when it
has no `origin/main` to stand on.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_version.py` or via pytest.
"""

import ast
import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("labeller_version", _HERE / "labeller_version.py")
lv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lv)

REPO = _HERE.parents[2]
TOOLS = "plugins/dev/tools"
VERSION_FILE = f"{TOOLS}/labeller_version.py"
_VERSION_RE = re.compile(r'^VERSION = "(\d+\.\d+\.\d+)"$', re.M)


# ---------------------------------------------------------------------------
# The check


def code_closure(tools_dir) -> list[str]:
    """The file names of the labeller's code: `labeller.py` and every module of `tools_dir`
    it imports, at any depth and wherever in a module the import stands; no test file."""
    tools_dir = Path(tools_dir)
    seen: set[str] = set()
    todo = ["labeller.py"]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        tree = ast.parse((tools_dir / name).read_text(), filename=name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module]
            else:
                continue
            for module in modules:
                file = module.split(".")[0] + ".py"
                if not file.startswith("test_") and (tools_dir / file).is_file():
                    todo.append(file)
    return sorted(seen)


def _git(repo, *args) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                              text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None


def base_ref(repo) -> str | None:
    """The release this tree stands on: its merge base with `origin/main`; None without git
    or without `origin/main`."""
    done = _git(repo, "merge-base", "HEAD", "origin/main")
    if done is None or done.returncode != 0 or not done.stdout.strip():
        return None
    return done.stdout.strip()


def _parse(text: str | None) -> str | None:
    match = _VERSION_RE.search(text or "")
    return match.group(1) if match else None


def version_at(repo, ref) -> str | None:
    """VERSION as `labeller_version.py` has it at `ref`; None where the file is not there."""
    done = _git(repo, "show", f"{ref}:{VERSION_FILE}")
    if done is None or done.returncode != 0:
        return None
    return _parse(done.stdout)


def _tuple(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def unbumped_change(repo, base) -> str | None:
    """What is wrong when the labeller's code changed since `base` and its version did not
    rise above `base`'s; None when it is right, or when `base` has no labeller version."""
    repo = Path(repo)
    paths = [f"{TOOLS}/{name}" for name in code_closure(repo / TOOLS)]
    diff = _git(repo, "diff", "--name-only", base, "--", *paths)
    untracked = _git(repo, "ls-files", "--others", "--exclude-standard", "--", *paths)
    if diff is None or untracked is None or diff.returncode or untracked.returncode:
        raise RuntimeError(f"git cannot compare the tree with {base}")
    changed = sorted({*diff.stdout.split(), *untracked.stdout.split()})
    if not changed:
        return None
    released = version_at(repo, base)
    if released is None:
        return None
    try:
        now = _parse((repo / VERSION_FILE).read_text())
    except OSError:
        now = None
    if now is not None and _tuple(now) > _tuple(released):
        return None
    short = _git(repo, "rev-parse", "--short", base)
    short = short.stdout.strip() if short is not None and short.returncode == 0 else base
    return (f"the labeller's code changed since {short} ({', '.join(changed)}) and its "
            f"version is still {now or 'unreadable'}, not above that release's {released}: "
            "bump labeller_version.py's VERSION — a major where the labels already given are "
            "no longer right, else a minor or a patch (docs/change-discipline.md "
            "§ The labeller's version)")


# ---------------------------------------------------------------------------
# The version


def test_the_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", lv.VERSION)
    assert _parse((_HERE / "labeller_version.py").read_text()) == lv.VERSION


def test_major_is_the_leading_field():
    assert lv.major("1.2.3") == "1"
    assert lv.major("0.10.99") == "0"
    assert lv.major("12.0.0") == "12"
    assert lv.major(lv.VERSION) == lv.VERSION.split(".")[0]


def test_the_closure_holds_every_labeller_module_and_what_they_import():
    closure = code_closure(_HERE)
    labeller = {p.name for p in _HERE.glob("labeller*.py")}
    assert labeller <= set(closure)
    assert {"labeller_version.py", "turn_profile.py"} <= set(closure)
    assert not any(name.startswith("test_") for name in closure)
    assert "run_loop.py" not in closure


# ---------------------------------------------------------------------------
# The check, in temp repos


def _run(repo, *args):
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _write(repo, rel, text):
    path = Path(repo) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


TREE = {
    f"{TOOLS}/labeller.py": "import labeller_version\n\n\ndef main():\n"
                            "    import labeller_engine\n    return labeller_engine\n",
    f"{TOOLS}/labeller_engine.py": "import turn_profile\n",
    f"{TOOLS}/turn_profile.py": "X = 1\n",
    f"{TOOLS}/run_loop.py": "Y = 1\n",
    "plugins/dev/.claude-plugin/plugin.json": '{"name": "dev", "version": "0.1.0"}\n',
}


def _released(tmp, version="1.0.0"):
    """A repo whose HEAD is the release `origin/main` names; without labeller_version.py
    when `version` is None."""
    repo = Path(tmp)
    _run(repo, "init", "-q", "-b", "main")
    for rel, text in TREE.items():
        _write(repo, rel, text)
    if version is not None:
        _set_version(repo, version)
    _run(repo, "add", "-A")
    _run(repo, "commit", "-q", "-m", "release")
    _run(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def _set_version(repo, version):
    _write(repo, VERSION_FILE, f'"""The version."""\n\nVERSION = "{version}"\n')


def _check(repo):
    base = base_ref(repo)
    assert base is not None
    return unbumped_change(repo, base)


def test_nothing_changed_passes():
    with tempfile.TemporaryDirectory() as tmp:
        assert _check(_released(tmp)) is None


def test_an_edit_to_the_labellers_code_without_a_bump_fails_uncommitted_and_committed():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _released(tmp)
        _write(repo, f"{TOOLS}/labeller_engine.py", "import turn_profile\nZ = 2\n")
        message = _check(repo)
        assert message and f"{TOOLS}/labeller_engine.py" in message
        assert "bump labeller_version.py's VERSION" in message and "1.0.0" in message
        _run(repo, "commit", "-q", "-am", "edit")
        message = _check(repo)
        assert message and f"{TOOLS}/labeller_engine.py" in message


def test_an_edit_to_a_module_the_labeller_imports_fails():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _released(tmp)
        _write(repo, f"{TOOLS}/turn_profile.py", "X = 2\n")
        message = _check(repo)
        assert message and f"{TOOLS}/turn_profile.py" in message


def test_an_edit_with_a_patch_a_minor_or_a_major_passes():
    for version in ("1.0.1", "1.1.0", "2.0.0"):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _released(tmp)
            _write(repo, f"{TOOLS}/labeller_engine.py", "import turn_profile\nZ = 2\n")
            _set_version(repo, version)
            assert _check(repo) is None, version


def test_an_edit_with_the_version_unchanged_or_lowered_fails():
    for version in ("1.0.0", "0.9.9"):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _released(tmp)
            _write(repo, f"{TOOLS}/labeller_engine.py", "import turn_profile\nZ = 2\n")
            _set_version(repo, version)
            message = _check(repo)
            assert message and f"{TOOLS}/labeller_engine.py" in message, version


def test_a_plugin_release_alone_passes():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _released(tmp)
        _write(repo, "plugins/dev/.claude-plugin/plugin.json",
               '{"name": "dev", "version": "0.2.0"}\n')
        _write(repo, f"{TOOLS}/run_loop.py", "Y = 2\n")
        _run(repo, "commit", "-q", "-am", "plugin release")
        assert _check(repo) is None


def test_a_new_untracked_module_the_labeller_imports_fails():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _released(tmp)
        _write(repo, f"{TOOLS}/labeller_new.py", "W = 1\n")
        _write(repo, f"{TOOLS}/labeller.py", TREE[f"{TOOLS}/labeller.py"] + "import labeller_new\n")
        message = _check(repo)
        assert message and f"{TOOLS}/labeller_new.py" in message
        assert f"{TOOLS}/labeller.py" in message


def test_a_base_without_the_labellers_version_passes():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _released(tmp, version=None)
        _set_version(repo, "1.0.0")
        _write(repo, f"{TOOLS}/labeller_engine.py", "import turn_profile\nZ = 2\n")
        assert version_at(repo, base_ref(repo)) is None
        assert _check(repo) is None


def test_no_origin_main_is_no_base():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _run(repo, "init", "-q", "-b", "main")
        assert base_ref(repo) is None


# ---------------------------------------------------------------------------
# The check, on this repo


def test_the_labellers_code_is_not_changed_without_a_bump_of_its_version():
    base = base_ref(REPO)
    if base is None:
        raise unittest.SkipTest("no origin/main to compare this tree with")
    message = unbumped_change(REPO, base)
    assert message is None, message


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = skipped = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except unittest.SkipTest as e:
            skipped += 1
            print(f"skip {_fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures - skipped} passed, {failures} failed, {skipped} skipped")
    if failures:
        sys.exit(1)
