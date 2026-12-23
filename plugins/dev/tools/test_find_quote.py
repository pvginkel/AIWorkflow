"""Tests for find_quote — the check that holds a quoted line against its source with
whitespace and line breaks collapsed (docs/spec-tree.md § Citing a line).

Stdlib only, like the workflow's other suites.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_find_quote.py` or via pytest.
"""

import contextlib
import importlib.util
import io
import sys
import tempfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "find_quote", Path(__file__).resolve().parent / "find_quote.py"
)
find_quote = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(find_quote)

SOURCE = """\
# A page

A sentence that wraps in its source at about
100 columns can be quoted whole. The next one
stands on one line.

- an item whose text
  is indented where it wraps

> A ruling that wraps
> inside its blockquote.

\tcall(a,  "b")
The next one
stands on one line.
"""


def run_cli(*args, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    was, sys.stdin = sys.stdin, io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = find_quote.main([str(arg) for arg in args])
            except SystemExit as exc:
                code = exc.code
    finally:
        sys.stdin = was
    return code, out.getvalue(), err.getvalue()


def with_source(check):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.md"
        path.write_text(SOURCE, encoding="utf-8")
        check(path)


def test_a_wrapped_sentence_is_found_whole_however_the_quote_wraps():
    whole = "A sentence that wraps in its source at about 100 columns can be quoted whole."
    for quote in (whole, whole.replace("wraps in", "wraps\n  in"), whole.replace(" ", "  ")):
        assert find_quote.places(SOURCE, quote) == [(3, 4)], quote
    # an indented continuation is a line break like any other
    assert find_quote.places(SOURCE, "an item whose text is indented") == [(7, 8)]


def test_a_fragment_on_one_line_is_found_and_every_place_is_given():
    assert find_quote.places(SOURCE, "can be quoted whole") == [(4, 4)]
    assert find_quote.places(SOURCE, 'call(a, "b")') == [(13, 13)]
    assert find_quote.places(SOURCE, "The next one stands on one line.") == [(4, 5), (14, 15)]


def test_only_whitespace_is_collapsed():
    for quote in ("a sentence that wraps",                      # case
                  "A sentence that wraps, in its source",       # punctuation
                  "Asentence that wraps",                       # whitespace that is not there
                  "A ruling that wraps inside its blockquote",  # the marker of each line
                  "A sentence … quoted whole",                  # an elision
                  "sentence.that"):                             # no pattern, but its words
        assert find_quote.places(SOURCE, quote) == [], quote
    assert find_quote.places(SOURCE, "A ruling that wraps > inside") == [(10, 11)]


def test_the_cli_gives_a_row_per_place_and_names_what_the_file_does_not_hold():
    def check(path):
        code, out, err = run_cli(path, "quoted whole", "wraps in its source at about\n100")
        assert (code, err) == (0, "")
        assert out == ("line 4: quoted whole\n"
                       "lines 3-4: wraps in its source at about 100\n")
        code, out, err = run_cli(path, "The next one", "not there")
        assert code == 1
        assert out == "line 4: The next one\nline 14: The next one\n"
        assert err == f"not in {path}: not there\n"
    with_source(check)


def test_the_cli_reads_one_quote_from_stdin():
    def check(path):
        code, out, _ = run_cli(path, "-", stdin='call(a, "b")\n')
        assert (code, out) == (0, 'line 13: call(a, "b")\n')
    with_source(check)


def test_a_missing_file_and_an_empty_quote_are_usage_errors():
    def check(path):
        code, out, err = run_cli(path.with_name("nope.md"), "x")
        assert (code, out) == (2, "") and "nope.md could not be read" in err, err
        for args, stdin in (((path, "x", " "), ""), ((path, "-"), "\n")):
            code, out, err = run_cli(*args, stdin=stdin)
            assert (code, out, err) == (2, "", "Error: a quote with nothing in it\n"), args
        assert run_cli(path)[0] == 2
    with_source(check)


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
