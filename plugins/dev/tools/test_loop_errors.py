"""Tests for loop_errors — the leaf that holds the run loop's bail and
Pilot's halt.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_loop_errors.py` or via pytest.
"""

import ast
import importlib.util
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def _driver():
    """A fresh copy of run_loop, loaded by path."""
    spec = importlib.util.spec_from_file_location(
        "run_loop", TOOLS / "run_loop.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_copy_of_the_driver_catches_the_leafs_classes():
    one, other = _driver(), _driver()
    leaf = sys.modules["loop_errors"]
    assert one.RunLoop is not other.RunLoop
    # the module that catches them, for each copy's class
    one, other = (sys.modules[c.RunLoop._run.__module__] for c in (one, other))
    for name in ("Bailout", "Halted"):
        assert getattr(one, name) is getattr(leaf, name), name
        assert getattr(other, name) is getattr(leaf, name), name


def test_it_is_a_leaf():
    tree = ast.parse((TOOLS / "loop_errors.py").read_text())
    assert not [n for n in ast.walk(tree)
                if isinstance(n, (ast.Import, ast.ImportFrom))]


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
