#!/usr/bin/env python3
"""Small things of text that the close-out report's modules share: a line collapsed or
wrapped, a list in words, whether a Consequence says `none`, and an author's Markdown
as the document carries it. A leaf: stdlib only, and it imports nothing of the plugin's.
"""

import re
import string
import textwrap

_MARKUP = string.punctuation + "—–…“”‘’"


def _collapse(text: str | None) -> str:
    return " ".join((text or "").split())


def _lines(text: str) -> list[str]:
    """Text as the store keeps it: one string per line, the outer blank
    lines and trailing spaces taken off."""
    lines = [line.rstrip() for line in (text or "").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _plural(n: int, noun: str, plural: str | None = None) -> str:
    return f"{n} {noun if n == 1 else (plural or noun + 's')}"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def opens_with_none(consequence: str | None) -> bool:
    """Whether a Consequence line says `none`: its first word, any case, with
    markup and punctuation stripped."""
    words = (consequence or "").split()
    return bool(words) and words[0].strip(_MARKUP).lower() == "none"


HEADER_WIDTH = 96


def _wrap(line: str) -> list[str]:
    """A line wrapped at the report's width; a ` · ` separator stays with
    the word before it, so no line opens with one."""
    glued = line.replace(" · ", " · ")
    return [part.replace(" ", " ")
            for part in textwrap.wrap(glued, width=HEADER_WIDTH,
                                      break_long_words=False,
                                      break_on_hyphens=False)] or [line]


_FENCE_LINE_RE = re.compile(r" {0,3}(`{3,}|~{3,})")
_HEADING_LINE_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")


def _prose(lines: list[str]) -> str:
    """An author's text as the document carries it: a line Markdown reads as
    a heading, outside a fence, has its first `#` escaped, so that it stays
    the author's text and does not end the ask's section."""
    out: list[str] = []
    fence: str | None = None
    for line in lines:
        if fence is None:
            m = _FENCE_LINE_RE.match(line)
            if m:
                fence = m.group(1)
            elif _HEADING_LINE_RE.match(line) and line.strip("# \t"):
                line = line.replace("#", "\\#", 1)
        elif re.fullmatch(rf" {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*", line):
            fence = None
        out.append(line)
    return "\n".join(out).strip("\n")
