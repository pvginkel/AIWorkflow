"""Tests for run_prompts — the run loop's text, apart from the driver. What a
filled prompt says is test_run_loop.py's.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_prompts.py` or via pytest.
"""

import ast
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
TREE = ast.parse((TOOLS / "run_prompts.py").read_text())


def test_it_is_a_leaf():
    imported = {name.split(".")[0] for n in ast.walk(TREE)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module or ""]
                             if isinstance(n, ast.ImportFrom) else [])}
    assert imported <= set(sys.stdlib_module_names), imported


def test_no_text_is_left_behind():
    """Every name defined here is one run_loop imports or another here reads:
    the linter flags an import the driver stopped using, and nothing flags
    the text behind it."""
    defined = {t.id for n in TREE.body if isinstance(n, ast.Assign)
               for t in n.targets if isinstance(t, ast.Name)}
    defined |= {n.name for n in TREE.body if isinstance(n, ast.FunctionDef)}
    read = {n.id for n in ast.walk(TREE)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    driver = ast.parse((TOOLS / "run_loop.py").read_text())
    read |= {a.name for n in driver.body
             if isinstance(n, ast.ImportFrom) and n.module == "run_prompts"
             for a in n.names}
    assert defined <= read, sorted(defined - read)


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
