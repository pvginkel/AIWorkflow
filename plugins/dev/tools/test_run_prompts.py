"""Tests for run_prompts, sweep_prompts and tail_prompts — the run loop's text,
apart from the driver. What a filled prompt says is for the suites of the
steps that dispatch it.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_prompts.py` or via pytest.
"""

import ast
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
MODULES = ("run_prompts", "sweep_prompts", "tail_prompts")
# The three as one, since none of them takes a name from another.
TREE = ast.Module([n for name in MODULES
                   for n in ast.parse((TOOLS / f"{name}.py").read_text()).body], [])


def test_it_is_a_leaf():
    imported = {name.split(".")[0] for n in ast.walk(TREE)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module or ""]
                             if isinstance(n, ast.ImportFrom) else [])}
    assert imported <= set(sys.stdlib_module_names), imported


def taken_from_here():
    """Every name a module of the plugin's imports from here: the driver, and
    a step in a module of its own (red_run.py)."""
    return {a.name for path in TOOLS.glob("*.py")
            if not path.name.startswith("test_")
            for n in ast.parse(path.read_text()).body
            if isinstance(n, ast.ImportFrom) and n.module in MODULES
            for a in n.names}


def test_no_text_is_left_behind():
    """Every name defined here is one a module takes or another here reads:
    the linter flags an import a module stopped using, and nothing flags the
    text behind it."""
    defined = {t.id for n in TREE.body if isinstance(n, ast.Assign)
               for t in n.targets if isinstance(t, ast.Name)}
    defined |= {n.name for n in TREE.body if isinstance(n, ast.FunctionDef)}
    read = {n.id for n in ast.walk(TREE)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    read |= taken_from_here()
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
