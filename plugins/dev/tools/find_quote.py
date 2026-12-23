#!/usr/bin/env python3
"""Find where a quoted line stands in its source: the check of a citation, for whoever
writes one, follows one or reviews one (docs/spec-tree.md § Citing a line).

A quote is compared with the file with whitespace and line breaks collapsed on both
sides: any run of either in the quote matches any run of either in the file, so a
sentence that wraps in its source is found whole, however the quote itself is wrapped.
Nothing else is collapsed. Case and punctuation count, and so does the marker that opens
each line of a blockquote or a comment.

For each quote, in the order given, it prints a row per place it stands: the line, or
the first and the last of the lines it spans, then the quote. More than one row says
that the quote is not unique in its file.

Usage:
    find_quote.py <file> '<quote>' ['<quote>' ...]
    find_quote.py <file> - <<'EOF'      one quote, read from stdin: a quote that
                                        holds a single quote needs no escaping

Exit codes: 0 every quote found · 1 a quote the file does not hold, each named on
stderr · 2 usage: the file missing, a quote with nothing in it.
"""

import argparse
import re
import sys
from pathlib import Path


def collapse(text: str) -> str:
    """`text` with every run of whitespace, line breaks included, one space."""
    return " ".join(text.split())


def places(source: str, quote: str) -> list[tuple[int, int]]:
    """The 1-based first and last line of each place `quote` stands in `source`."""
    words = [re.escape(word) for word in quote.split()]
    if not words:
        return []
    found = []
    for match in re.finditer(r"\s+".join(words), source):
        first = source.count("\n", 0, match.start()) + 1
        found.append((first, first + match[0].count("\n")))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Find where a quoted line stands in its source, whitespace and line "
                    "breaks collapsed.")
    parser.add_argument("file", help="the file the citation names")
    parser.add_argument("quote", nargs="+",
                        help="the line as quoted, one argument each; `-` alone reads one "
                             "quote from stdin")
    args = parser.parse_args(argv)
    quotes = [sys.stdin.read()] if args.quote == ["-"] else args.quote
    if not all(quote.strip() for quote in quotes):
        print("Error: a quote with nothing in it", file=sys.stderr)
        return 2
    try:
        source = Path(args.file).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"Error: {args.file} could not be read: {exc.strerror}", file=sys.stderr)
        return 2
    missing = 0
    for quote in quotes:
        found = places(source, quote)
        for first, last in found:
            lines = f"line {first}" if first == last else f"lines {first}-{last}"
            print(f"{lines}: {collapse(quote)}", flush=True)
        if not found:
            missing += 1
            print(f"not in {args.file}: {collapse(quote)}", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
