"""Tests for gate_commands — the components whose files a phase touched.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_gate_commands.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_commands  # noqa: E402
from testkit_gate import ARCH_YAML, apps_components, dockerimages_components  # noqa: E402


def kubecoder_components(cwd):
    cwd = Path(cwd)
    return {"root": cwd, "worker": cwd / "worker",
            "vscode-extension": cwd / "vscode-extension",
            "vscode-desktop": cwd / "vscode-desktop", "manual": cwd}


def test_a_file_no_deeper_component_holds_is_roots_and_every_root_cwd_components():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        components = kubecoder_components(repo)
        assert gate_commands.touched_components(
            components, repo, "controller/tests/test_podcomposer.py\n",
            "worker") == (["root", "manual"], False)
        # a deeper component's file is that component's alone
        assert gate_commands.touched_components(
            components, repo, "worker/main.go\n", "root") == (["worker"], False)
        assert gate_commands.touched_components(
            components, repo, "bot/x.py\n", "manual") == (["root"], False)


def test_a_component_that_names_its_paths_owns_exactly_the_files_they_match():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        components = dockerimages_components(repo)
        owned = {"architecture": {ARCH_YAML}}
        # beside the deeper component that holds the file, in manifest order
        assert gate_commands.touched_components(
            components, repo, ARCH_YAML, "git-sync",
            owned=owned) == (["architecture"], False)
        assert gate_commands.touched_components(
            components, repo, ARCH_YAML, "backup-server",
            owned=owned) == (["architecture", "git-sync"], False)
        # naming its paths, it leaves the catch-all: with no root listed, a
        # root-level file goes to no component
        assert gate_commands.touched_components(
            components, repo, "README.md\n", "git-sync",
            owned={"architecture": set()}) == ([], True)
        # naming none, it shares the catch-all
        assert gate_commands.touched_components(
            components, repo, "README.md\n", "git-sync") \
            == (["architecture"], False)


def test_a_file_in_an_apps_folder_is_that_apps_and_no_longer_roots():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        components = {**apps_components(repo), "core:e2e-lint": repo}
        # core has a component at the repo root now, so it has no folder
        assert gate_commands.touched_components(
            components, repo, "apps/core/libs/chat.py\n", "") == (
                ["root", "core:e2e-lint"], False)
        del components["core:e2e-lint"]
        core = ["core:backend", "core:frontend"]
        assert gate_commands.touched_components(
            components, repo, "apps/core/libs/chat.py\n", "") == (core, False)
        assert gate_commands.touched_components(
            components, repo, "apps/core/libs/chat.py\n", "core:backend") \
            == (["core:frontend"], False)
        # beside a component that names it, which runs from the repo root
        components["manual"] = repo
        assert gate_commands.touched_components(
            components, repo, "apps/core/libs/chat.py\n", "",
            owned={"manual": {"apps/core/libs/chat.py"}}) == (
                [*core, "manual"], False)
        # what no app's folder holds goes where it went
        assert gate_commands.touched_components(
            components, repo, "apps/dependencies.toml\n", "") == (
                ["root", "manual"], False)


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
