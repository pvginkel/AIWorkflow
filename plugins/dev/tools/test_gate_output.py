"""Tests for gate_output — kc's full output, cut into a gate's log.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_gate_output.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_output  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_gate import FULL_TAIL, SMALL_CAP  # noqa: E402


def test_the_cut_line_has_its_own_line_and_the_cap_is_counted_in_bytes():
    """A head that ends mid-line still puts the cut line on a line of its
    own; a cut through a multi-byte character costs that character, not the
    inline; the real cap reads as 256 KiB and 1 MiB."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "full.log"
        # 15 bytes, then a 2-byte é the head's 16th byte splits
        path.write_bytes(b"abcdefghijklmno" + "é".encode()
                         + b"m" * 40 + FULL_TAIL.encode())
        with patched(gate_output, **SMALL_CAP):
            text = gate_output._full_output_text(path)
        assert text == ("abcdefghijklmno\ufffd\n"
                        "=== … 41 bytes of kc's full output cut here: the "
                        "first 16 bytes and the last 32 bytes are kept ===\n"
                        + FULL_TAIL)
        assert gate_output._byte_size(gate_output.FULL_OUTPUT_HEAD) == "256 KiB"
        assert gate_output._byte_size(gate_output.FULL_OUTPUT_TAIL) == "1 MiB"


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
