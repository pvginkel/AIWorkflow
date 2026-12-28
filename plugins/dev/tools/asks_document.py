#!/usr/bin/env python3
"""An asks store as the document Pilot reads: its render, and the read-back of the
answer lines Pilot wrote into it.

Text in, text out: asks.py reads and writes the files. Stdlib only.

**The render.** The front matter (`title`; `summary` on a document of more
than one ask, where it is required; `step`; `for`), the context, the
opening built from its typed fields — the premises that do not hold, the
size, what is left out, each under a run-in head, a list where there are
several — then per entry `## <headline>`, the body, the notes as paragraphs
with a run-in head, and the block last, its keys in the format skill's
order. The headline, the body, the context and the notes are written as
given but for every `<` outside code and autolinks, escaped `\\<` (`escape_tags`), so that a viewer
that passes HTML through shows the words instead of a tag; the front matter
and the block's values, plain text in Pilot, are written as they are. A value
is written plain where YAML reads it back as written, double-quoted with
escapes where it would not, and as a literal block over several lines.
What is refused instead, asks_checks.py says.

**The read-back.** `read_back` finds each block by its fence's info string, as
Pilot's reader does, and reads the answer lines (`answer`, `by`, `at`,
`note`, `via`, `to`, `done`) with a parser of the subset the record writes:
`key: value` scalars, plain or quoted, and a literal block. Nothing else of
the document is read, and the lines are read as written, a value trimmed and an
empty one absent. The grammar whole is PilotApp's `docs/block-dsl.md`.
"""

from __future__ import annotations

import re

from asks_checks import (
    _ARTICLE,
    _BREAKS,
    _CARRIES_ID,
    _KEY_LINE,
    _LOCAL_ID,
    _NON_PRINTABLE,
    _TIME,
    _UNSTORABLE,
    ANSWER_KEYS,
    BLOCK_KEYS,
    DEFERRED,
    KINDS,
    PREMISE_PARTS,
    VIAS,
    AskError,
    _closing,
    _opening,
    _refuse,
    problems,
)

# ---------------------------------------------------------------- YAML out

def _plain(value: str) -> bool:
    """Whether YAML, with no implicit typing, reads `value` written plain
    back as written."""
    if not value or value != value.strip() or _NON_PRINTABLE.search(value):
        return False
    if any(c in value for c in "\t\ufeff" + _BREAKS):
        return False
    if value[0] in "#&*!|>'\"%@`[]{},":
        return False
    if value[0] in "-?:" and (len(value) == 1 or value[1] == " "):
        return False
    if value.startswith(("---", "...")):
        return False
    return ": " not in value and " #" not in value and not value.endswith(":")


_ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t",
            "\x85": "\\x85", "\u2028": "\\u2028", "\u2029": "\\u2029",
            "\ufeff": "\\ufeff"}


def _quoted(value: str) -> str:
    out = []
    for ch in value:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif _NON_PRINTABLE.match(ch):
            out.append(f"\\x{ord(ch):02x}" if ord(ch) < 0x100 else f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def scalar(value: str) -> str:
    """`value`, trimmed, as one line of YAML that reads back as written:
    plain where YAML allows, else double-quoted with escapes."""
    value = value.strip()
    return value if _plain(value) else _quoted(value)


def _literal(value: str) -> bool:
    """Whether a value of several lines goes as a literal block: none of its
    lines ends in a blank, which the block would keep only by accident, and
    none holds a tab or a character YAML breaks a line at or cannot print,
    which Pilot's own writer double-quotes."""
    return ("\n" in value and not any(c in value for c in "\t\ufeff" + _BREAKS[1:])
            and not _NON_PRINTABLE.search(value)
            and not any(line != line.rstrip() for line in value.split("\n")))


def key_value(key: str, value: str) -> list[str]:
    """`key: value` as block YAML: a literal block over several lines, its
    lines four spaces in, past the three a closing fence may have."""
    value = value.strip()
    if _literal(value):
        return [f"{key}: |"] + [f"    {line}" if line else "" for line in value.split("\n")]
    return [f"{key}: {scalar(value)}"]


# ---------------------------------------------------------------- render

# What `escape_tags` stops at in a paragraph: a backslash escape (`\` and an
# ASCII punctuation character), a backtick run, a `<`.
_INLINE = re.compile(r"\\[!-/:-@\[-`{-~]|`+|<")
_BACKTICKS = re.compile(r"`+")
# CommonMark's autolinks: `<scheme:…>` and `<address@host>`.
_AUTOLINK = re.compile(
    r"<(?:[A-Za-z][A-Za-z0-9+.-]{1,31}:[^\x00-\x20\x7f<>]*"
    r"|[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*)>"
)


def _escape_inline(text: str) -> str:
    """One paragraph's `<`s escaped, its code spans, autolinks and backslash
    escapes as written: whichever starts first holds, as CommonMark reads
    them, and a backtick run with no run of its length after it is text."""
    out: list[str] = []
    pos = 0
    while (m := _INLINE.search(text, pos)) is not None:
        out.append(text[pos:m.start()])
        token = m.group(0)
        if token == "<":
            link = _AUTOLINK.match(text, m.start())
            end = m.end() if link is None else link.end()
            out.append("\\<" if link is None else link.group(0))
        elif token[0] == "`":
            close = next((c for c in _BACKTICKS.finditer(text, m.end())
                          if len(c.group(0)) == len(token)), None)
            end = m.end() if close is None else close.end()
            out.append(text[m.start():end])
        else:
            end = m.end()
            out.append(token)
        pos = end
    out.append(text[pos:])
    return "".join(out)


def escape_tags(text: str) -> str:
    """An author's Markdown with every `<` escaped (`\\<`), so that a viewer
    that passes HTML through, as VSCode's and GitHub's do, shows the words
    and does not swallow them as a tag; Pilot draws a `<` as text either way,
    and `\\<` as `<`. Left as written: a fenced block, found as Pilot's reader
    finds one, an unclosed fence holding the rest; a code span, read as
    CommonMark reads one within a paragraph, over its line breaks; an
    autolink; and a backslash escape, so that `\\<` stays one and a second
    pass changes nothing. An indented code block is not told from prose: a
    `<` in one is escaped too. Nothing but a `<` is ever escaped."""
    lines = text.split("\n")
    bare = [line.removesuffix("\r") for line in lines]
    out: list[str] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            out.extend(_escape_inline("\n".join(paragraph)).split("\n"))
            paragraph.clear()

    i = 0
    while i < len(lines):
        m = _opening(bare[i])
        if m is not None:
            flush()
            close = _closing(bare, i, m["marker"])
            end = len(lines) if close is None else close + 1
            out.extend(lines[i:end])
            i = end
            continue
        if bare[i].strip():
            paragraph.append(lines[i])
        else:
            flush()
            out.append(lines[i])
        i += 1
    flush()
    return "\n".join(out)


def _paragraph(text: str) -> list[str]:
    return [*text.strip("\n").rstrip().split("\n"), ""]


def _block(entry: dict, *, answers: bool = False) -> list[str]:
    lines = [f"```{entry['kind']} id={entry['id']}"]
    for key in BLOCK_KEYS:
        if key not in entry:
            continue
        if key == "options":
            lines.append("options:")
            for opt in entry["options"]:
                label, line = opt["label"].strip(), (opt.get("line") or "").strip()
                item = f"{scalar(label)}: {scalar(line)}" if line else scalar(label)
                lines.append(f"  - {item}")
        else:
            lines += key_value(key, entry[key])
    if answers:
        for key, value in (entry.get("answer_lines") or {}).items():
            lines += key_value(key, value)
    return [*lines, "```"]


def section(entry: dict, *, answers: bool = False) -> list[str]:
    """One ask as the document shows it: its heading, its body, its notes,
    its block last; with `answers`, the answer lines read back. The heading,
    the body and the notes are Markdown and escaped (`escape_tags`); the
    block's values are plain text in Pilot and written as they are."""
    lines = [f"## {escape_tags(entry['headline'].strip())}", "",
             *_paragraph(escape_tags(entry["body"]))]
    for note in entry.get("notes") or ():
        lines += _paragraph(escape_tags(f"**{note['by'].strip()}, {note['date']}.** "
                                        f"{note['text'].strip()}"))
    return [*lines, *_block(entry, answers=answers), ""]


def _and(items: list[str]) -> str:
    items = [i.strip() for i in items]
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _run_in(head: str, heads: str, items: list[str]) -> list[str]:
    """One item as a paragraph under its run-in head, several as a list
    under the plural head."""
    if len(items) == 1:
        return _paragraph(escape_tags(f"**{head}.** {items[0]}"))
    return [f"**{heads}.**", "", *(f"- {escape_tags(i)}" for i in items), ""]


def _opening_lines(store: dict) -> list[str]:
    """The opening built from the typed fields, before the first ask: the
    premises that do not hold, each its premise, its fact and what it
    changes; the size, and the existing tests that change under a head of
    their own; what the work leaves out."""
    lines: list[str] = []
    premises = [" ".join(p[part].strip() for part in PREMISE_PARTS)
                for p in store.get("premises") or ()]
    if premises:
        lines += _run_in("A premise that does not hold", "Premises that do not hold",
                         premises)
    size = store.get("size")
    if size:
        n = size["phases"]
        said = f"**The size.** About {n} phase{'' if n == 1 else 's'}, over {_and(size['repos'])}."
        lines += _paragraph(escape_tags(said))
        if size.get("tests"):
            lines += _paragraph(escape_tags(f"**The existing tests that change.** "
                                            f"{size['tests'].strip()}"))
    left = [line.strip() for line in store.get("out_of_scope") or ()]
    if left:
        lines += _run_in("Left out of this slice", "Left out of this slice", left)
    return lines


def render(store: dict) -> str:
    """The document's text; AskError naming every fault while there are any."""
    _refuse("the document cannot be rendered", problems(store))
    entries = store["entries"]
    lines = ["---", f"title: {scalar(store['title'])}"]
    if len(entries) > 1:
        lines.append(f"summary: {scalar(store['summary'])}")
    for key in ("step", "for"):
        if key in store:
            lines.append(f"{key}: {scalar(store[key])}")
    lines += ["---", ""]
    for paragraph in store.get("context", []):
        lines += _paragraph(escape_tags(paragraph))
    lines += _opening_lines(store)
    for entry in entries:
        lines += section(entry)
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------- read-back

_DQ = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v",
       "f": "\f", "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\",
       "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029"}
_DQ_HEX = {"x": 2, "u": 4, "U": 8}


def _fold(text: str, i: int, out: list[tuple[str, bool]]) -> int:
    """A line break inside a quoted value, at `text[i]`: the blanks before it
    dropped, the next lines' leading blanks dropped, one break read as a
    space and each empty line after it as a newline. Returns the index after."""
    while out and out[-1][0] in " \t" and not out[-1][1]:
        out.pop()
    i += 1
    breaks = 0
    while True:
        j = i
        while j < len(text) and text[j] in " \t":
            j += 1
        if j < len(text) and text[j] == "\n":
            breaks += 1
            i = j + 1
            continue
        out.append(("\n" * breaks if breaks else " ", True))
        return j


def _after_quote(text: str, i: int, where: str) -> None:
    rest = text[i:].split("\n")
    if rest[0].strip() and not re.fullmatch(r"[ \t]+#.*", rest[0]):
        raise AskError(f"{where}: `{rest[0].strip()}` after the closing quote")
    if any(line.strip() and not line.strip().startswith("#") for line in rest[1:]):
        raise AskError(f"{where}: more after the quoted value")


def _double_quoted(text: str, where: str) -> str:
    out: list[tuple[str, bool]] = []
    i = 1
    while True:
        if i >= len(text):
            raise AskError(f"{where}: the double-quoted value is not closed")
        ch = text[i]
        if ch == '"':
            break
        if ch == "\n":
            i = _fold(text, i, out)
            continue
        if ch != "\\":
            out.append((ch, False))
            i += 1
            continue
        esc = text[i + 1] if i + 1 < len(text) else ""
        if esc == "\n":     # an escaped line break joins the lines with nothing
            i += 2
            while i < len(text) and text[i] in " \t":
                i += 1
        elif esc in _DQ:
            out.append((_DQ[esc], True))
            i += 2
        elif esc in _DQ_HEX:
            digits = text[i + 2:i + 2 + _DQ_HEX[esc]]
            if not re.fullmatch(rf"[0-9A-Fa-f]{{{_DQ_HEX[esc]}}}", digits):
                raise AskError(f"{where}: `\\{esc}{digits}` is no escape")
            out.append((chr(int(digits, 16)), True))
            i += 2 + _DQ_HEX[esc]
        else:
            raise AskError(f"{where}: `\\{esc}` is no escape")
    _after_quote(text, i + 1, where)
    return "".join(ch for ch, _ in out)


def _single_quoted(text: str, where: str) -> str:
    out: list[tuple[str, bool]] = []
    i = 1
    while True:
        if i >= len(text):
            raise AskError(f"{where}: the single-quoted value is not closed")
        ch = text[i]
        if ch == "'":
            if text[i + 1:i + 2] == "'":
                out.append(("'", True))
                i += 2
                continue
            break
        if ch == "\n":
            i = _fold(text, i, out)
            continue
        out.append((ch, False))
        i += 1
    _after_quote(text, i + 1, where)
    return "".join(ch for ch, _ in out)


def _plain_part(text: str, where: str) -> str:
    text = re.split(r"[ \t]#", text, maxsplit=1)[0].strip()
    if ": " in text or text.endswith(":"):
        raise AskError(f"{where}: `{text}` holds `: `, which YAML reads as a mapping; "
                       "quote the value")
    return text


def _literal_block(rest: str, more: list[str], base: int, where: str) -> str:
    """The value of a literal block, `rest` its header (`|`)."""
    header = re.fullmatch(r"\|(?:([1-9])[-+]?|[-+]([1-9])?)?(?:[ \t]+#.*)?", rest)
    if header is None:
        raise AskError(f"{where}: `{rest}` is no literal block's header")
    given = header[1] or header[2]
    first = next((line for line in more if line.strip()), None)
    if first is None:
        return ""
    indent = base + int(given) if given else len(first) - len(first.lstrip(" "))
    if indent <= base:
        raise AskError(f"{where}: the literal block's lines stand no further in "
                       "than its key")
    lines = []
    for line in more:
        if not line.strip():
            lines.append(line[indent:])
        elif len(line) - len(line.lstrip(" ")) < indent:
            raise AskError(f"{where}: a line of the literal block stands left of "
                           "its first")
        else:
            lines.append(line[indent:])
    return "\n".join(lines).strip()


def _plain_scalar(rest: str, more: list[str], where: str) -> str:
    """The value of a scalar written plain, its lines folded: a line break is a
    space, and each empty line a newline."""
    value = _plain_part(rest, where) if rest and not rest.startswith("#") else ""
    blanks = 0
    for line in more:
        part = line.strip()
        if not part:
            blanks += 1
            continue
        if part.startswith("#"):
            break
        if part == "-" or part.startswith("- "):
            raise AskError(f"{where}: a list where one value is wanted")
        if not value and _KEY_LINE.fullmatch(part):
            raise AskError(f"{where}: a mapping where one value is wanted")
        part = _plain_part(part, where)
        value = value + ("\n" * blanks if blanks else " ") + part if value else part
        blanks = 0
    return value.strip()


def _value(rest: str, more: list[str], base: int, where: str) -> str:
    """One answer line's value, from the rest of its key's line and the lines
    under it: the subset the record writes, a plain or quoted scalar or a
    literal block, read as written."""
    rest = rest.strip()
    if rest.startswith("|"):
        return _literal_block(rest, more, base, where)
    if rest.startswith(">"):
        raise AskError(f"{where}: a folded value (`>`) is not read; write a value of "
                       "several lines as a literal block (`|`)")
    text = "\n".join([rest, *more])
    if rest.startswith('"'):
        return _double_quoted(text, where).strip()
    if rest.startswith("'"):
        return _single_quoted(text, where).strip()
    if rest[:1] in ("[", "{"):
        raise AskError(f"{where}: a list or a mapping where one value is wanted")
    if rest[:1] in ("&", "*", "!"):
        raise AskError(f"{where}: an anchor, an alias or a tag is not read; write the "
                       "value plain or quoted")
    if rest[:1] and (rest[0] in ",]}%@`" or (rest[0] in "-?:" and rest[1:2] in ("", " "))):
        raise AskError(f"{where}: `{rest}` cannot be written plain; quote it")
    return _plain_scalar(rest, more, where)


def _keys(body: list[str], first: int, bid: str) -> tuple[list[list], int]:
    """(the keys of one block's body in order, each `[key, the rest of its
    line, the lines under it, its line's number]`; how far they are
    indented)."""
    start = next((i for i, line in enumerate(body)
                  if line.strip() and not line.strip().startswith("#")), None)
    if start is None:
        return [], 0
    base = len(body[start]) - len(body[start].lstrip(" "))
    entries: list[list] = []
    current: list | None = None
    seen: set[str] = set()
    for n, line in enumerate(body[start:], first + start):
        where = f"block {bid}, line {n}"
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        if not stripped:
            if current is not None:
                current[2].append(line)
        elif indent > base or (indent == base and current is not None
                               and (stripped == "-" or stripped.startswith("- "))):
            if current is None:
                raise AskError(f"{where}: `{stripped}` belongs to no key")
            current[2].append(line)
        elif indent < base:
            raise AskError(f"{where}: `{stripped}` stands left of the block's first key")
        elif stripped.startswith("#"):
            current = None
        else:
            m = _KEY_LINE.fullmatch(line[indent:])
            if m is None:
                raise AskError(f"{where}: `{stripped}` is no `key: value` line")
            if m["key"] in seen:
                raise AskError(f"{where}: `{m['key']}` is written twice")
            seen.add(m["key"])
            current = [m["key"], m["rest"] or "", [], n]
            entries.append(current)
    return entries, base


def _refuse_answer(found: dict[str, str], where: str) -> None:
    """Refuses a deferral without its `to` or a `to` without one, a `via` that is
    none of VIAS, and a time that is none."""
    if (found.get("answer") == DEFERRED) != ("to" in found):
        raise AskError(f"{where}: `answer: deferred` goes with a `to`, and a `to` with it")
    if "via" in found and found["via"] not in VIAS:
        raise AskError(f"{where}: `via: {found['via']}` is not one of {', '.join(VIAS)}")
    for key in ("at", "done"):
        if key in found and not _TIME.fullmatch(found[key]):
            raise AskError(f"{where}: `{key}: {found[key]}` is no date and time")


def _answer_lines(body: list[str], first: int, bid: str) -> dict[str, str]:
    """The answer lines of one block's body, read as written. `first` is the
    body's first line in the file, for the messages."""
    entries, base = _keys(body, first, bid)
    found: dict[str, str] = {}
    for key, rest, more, number in entries:
        if key in ANSWER_KEYS:
            where = f"block {bid}, line {number}, `{key}`"
            value = _value(rest, more, base, where)
            if _UNSTORABLE.search(value):
                raise AskError(f"{where}: a NUL or a lone surrogate, which no record holds")
            if value:
                found[key] = value
    _refuse_answer(found, f"block {bid}")
    return found


def _body_start(lines: list[str]) -> int:
    """The first line after the front matter, as Pilot reads one: a first
    line `---` and a later `---` closing it."""
    if not lines or lines[0].rstrip() != "---":
        return 0
    close = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    return 0 if close is None else close + 1


def read_back(text: str) -> dict[str, dict]:
    """Every block of a document, in order, by its local id: `{kind, line,
    lines}`, `lines` its answer lines. AskError where Pilot would find a
    fault in a block or a fence, or where an answer line is not in the subset
    the record writes."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    found: dict[str, dict] = {}
    i = _body_start(lines)
    while i < len(lines):
        m = _opening(lines[i])
        if m is None:
            i += 1
            continue
        close = _closing(lines, i, m["marker"])
        if close is None:
            raise AskError(f"line {i + 1}: a fence opened with {m['marker']} is not closed")
        info = m["info"].strip()
        word = info.split(maxsplit=1)[0] if info else ""
        if word in KINDS:
            local = _LOCAL_ID.fullmatch(info[len(word):].strip())
            if local is None:
                raise AskError(f"line {i + 1}: {_ARTICLE[word]} {word} block without "
                               "`id=<id>`")
            bid = local["id"]
            if bid in found:
                raise AskError(f"line {i + 1}: a second block {bid}")
            indent = len(m["indent"])
            body = [line[min(indent, len(line) - len(line.lstrip(" "))):]
                    for line in lines[i + 1:close]]
            found[bid] = {"kind": word, "line": i + 1,
                          "lines": _answer_lines(body, i + 2, bid)}
        elif word.lower() in KINDS or _CARRIES_ID.search(info):
            raise AskError(f"line {i + 1}: `{info}` is a fault to Pilot: a block's kind "
                           "is decision, question or action, in lower case")
        i = close + 1
    return found
