"""A red assertion in a helper file (testkit_*.py) says what its two sides were, as
one in a suite does: pytest does that by itself for test_*.py alone."""

from pathlib import Path

import pytest

pytest.register_assert_rewrite(
    *(file.stem for file in Path(__file__).resolve().parent.glob("testkit_*.py")))
