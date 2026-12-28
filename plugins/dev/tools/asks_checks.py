#!/usr/bin/env python3
"""What an ask may hold, and every fault of one: the vocabulary of a store's asks,
as much of the Markdown around them as Pilot's reader reads, and the checks.

asks.py holds the store and the command, asks_document.py the document. Both take
AskError and the names of the fields from here. A leaf: stdlib only, and it imports
nothing of the plugin's.

**Refused of a document, with every fault named** (`problems`): one with no ask; two
asks with one id; a key the kind does not take; `recommend` naming no option; `options`
beside `proposal`; two options with one label; a heading or a block in the
prose, or a fence it leaves open; a first heading that repeats the title,
which Pilot would read as the title's own and so leave the ask without its
section.

**An author's text.** `init`, `append`, `amend` and `note` also refuse a
line cited by its number outside a fenced block, `path:12` or `path:12-30`,
and, outside a fenced block or a backtick span, a quote that holds an
escaped double quote or ends in an opening parenthesis or quote mark
(`citation_problems`; the rule is `docs/spec-tree.md` § Citing a line).
`append` and `amend` refuse a `--proposal` of more than one line or longer
than `PROPOSAL_MAX` (`proposal_problems`): in Pilot a proposal is the label
of the decision's one Agree row, and the line the closed block shows as the
answer. `init` and `amend` refuse a context of more than one line, and a line
of the opening longer than `OPENING_MAX` (`opening_problems`): the evidence
is `grounding.md`'s, and a pick the operator could rule the other way is an
ask, never a sentence of the opening. The functions the loops import check
none of these: a driver's text quotes tool output.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterator

KINDS = ("decision", "question", "action")
_ARTICLE = {"decision": "a", "question": "a", "action": "an"}

# What each kind's block takes, of the keys a stage writes; `type` and
# `because` are Pilot's own confirmation and never a stage's.
TAKES = {
    "decision": ("options", "recommend", "proposal", "check"),
    "question": ("default",),
    "action": ("options", "check"),
}
# The keys in the order the format skill's table lists them.
BLOCK_KEYS = ("options", "recommend", "proposal", "default", "check")
DUES = ("merge", "test", "push", "close")
# How long a proposal an author's CLI takes may be (`proposal_problems`): in
# Pilot a proposal is the label of the decision's one Agree row, and the line
# its closed block shows as the answer.
PROPOSAL_MAX = 300
# The opening an author gives in typed fields, in place of free paragraphs of
# context: the premises that do not hold, what the work leaves out, its size.
# The render builds the paragraphs before the first ask from them.
OPENING_FIELDS = ("premises", "out_of_scope", "size")
PREMISE_PARTS = ("premise", "fact", "changes")
SIZE_FIELDS = ("phases", "repos", "tests")
# How long a line of the opening, the context's one line among them, an
# author's CLI takes (`opening_problems`).
OPENING_MAX = 300
ANSWER_KEYS = ("answer", "by", "at", "note", "via", "to", "done")
VIAS = ("app", "chat", "recommended", "autopilot")
DEFERRED = "deferred"
CLAIM = "Pilot does it"
AGENT = "agent"

ENTRY_FIELDS = ("id", "kind", "put_at", "headline", "body", *BLOCK_KEYS, "due", "notes",
                "answer_lines")
FRAME_FIELDS = ("title", "summary", "step", "for", "context", *OPENING_FIELDS)
STORE_FIELDS = (*FRAME_FIELDS, "entries")

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Pilot's reader (PilotApp `docs/block-dsl.md`), as far as the render and
# the read-back need it.
_FENCE = re.compile(r"(?P<indent> {0,3})(?P<marker>`{3,}|~{3,})(?P<info>.*)")
_HEADING = re.compile(
    r" {0,3}(?P<marks>#{1,6})(?:[ \t]+(?P<text>.*?))?(?:[ \t]+#+)?[ \t]*"
)
_LOCAL_ID = re.compile(r"id\s*=\s*(?P<id>\S+)")
_CARRIES_ID = re.compile(r"(?:^|\s)id\s*=")
_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"
)
_KEY_LINE = re.compile(r"(?P<key>[A-Za-z_][A-Za-z0-9_-]*):(?:[ \t]+(?P<rest>.*?))?[ \t]*")
_BREAKS = "\n\r\x85\u2028\u2029"
_UNSTORABLE = re.compile(r"[\x00\ud800-\udfff]")
_NON_PRINTABLE = re.compile(
    "[^\x09\x0a\x0d\x20-\x7e\x85\xa0-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
)

# A line cited by its number (`citation_problems`): a path-like token, then
# `:<digits>` and an optional range, not inside a URL and not followed by a
# path, nor by `.<digit>`: `name:9.0` is a container image's tag
# (`mcr.microsoft.com/dotnet/aspnet:9.0`), not a line. `_cites_a_file`
# decides whether the token is a file.
_LINE_CITATION = re.compile(
    r"(?<![\w/.:~-])(?P<path>(?:[\w.~-]+/)*[\w.-]*[\w-]):\d+(?:[-\u2013]\d+)?"
    r"(?![\w/]|\.\d)"
)
# A Markdown code span (`citation_problems`): a run of backticks and what
# follows it up to a run of the same length, across a line break too. A span
# is code as it stands, so a quote inside it is never checked.
_CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)", re.DOTALL)
# A quote (`citation_problems`): a straight double-quoted span, read
# escape-aware, so a `\"` inside it does not close it. It runs over a line
# break inside its paragraph, since a sentence quoted whole wraps in the
# author's text too, and never past a blank line or into a line that opens a
# block of its own: a list item, a table row, a heading or a blockquote.
_QUOTE = re.compile(
    r'"(?P<text>(?:[^"\\\n]|\\.|\n(?![ \t]*(?:\n|\Z|[-*+]\s|\d+[.)]\s|[|#>])))*)"'
)
# What a `'` or a backtick ending a quote follows when it closes the quote's
# last word rather than opens one (`_cut_short`): a word character or closing
# punctuation.
_CLOSES = re.compile(r"[\w.,;:!?)\]}%]")
_EXTENSION = re.compile(r"\.([A-Za-z][A-Za-z0-9]{0,5})$")
_EXTENSIONLESS = frozenset((
    "Makefile", "Dockerfile", "Containerfile", "Jenkinsfile", "Procfile", "Justfile",
    "Vagrantfile", "Gemfile", "Rakefile", "Caddyfile", "Tiltfile",
))
_HOST_SUFFIXES = frozenset((
    "com", "org", "net", "nl", "io", "home", "local", "lan", "internal", "svc", "cluster",
))


class AskError(Exception):
    """A store, an entry or a document the tool refuses; the message names
    every fault."""


def _refuse(what: str, found: list[str]) -> None:
    if found:
        raise AskError(what + ":\n" + "\n".join(f"- {f}" for f in found))


# ---------------------------------------------------------------- checks

def _text_problems(value, what: str, *, one_line: bool) -> list[str]:
    if not isinstance(value, str) or not value.strip():
        return [f"{what} is empty"]
    found = []
    if one_line and any(c in value.strip() for c in _BREAKS):
        found.append(f"{what} is more than one line")
    if _UNSTORABLE.search(value):
        found.append(f"{what} holds a NUL or a lone surrogate, which no record holds")
    return found


def _closing(lines: list[str], opening: int, marker: str) -> int | None:
    closing = re.compile(rf" {{0,3}}{re.escape(marker[0])}{{{len(marker)},}}[ \t]*")
    return next((i for i in range(opening + 1, len(lines)) if closing.fullmatch(lines[i])),
                None)


def _opening(line: str) -> re.Match | None:
    """A fence's opening line as Pilot reads one: a backtick fence whose info
    string holds a backtick is none."""
    m = _FENCE.fullmatch(line)
    if m is None or (m["marker"][0] == "`" and "`" in m["info"]):
        return None
    return m


def _is_heading(line: str) -> bool:
    m = _HEADING.fullmatch(line)
    return m is not None and bool(m["text"] and m["text"].strip())


def _markdown_problems(text: str, what: str) -> list[str]:
    """What prose would do to the document around it: a heading would end
    the ask's section, a block would be a second ask, a fence left open would
    swallow the block."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    found: list[str] = []
    i = 0
    while i < len(lines):
        m = _opening(lines[i])
        if m is not None:
            info = m["info"].strip()
            word = info.split(maxsplit=1)[0] if info else ""
            if word.lower() in KINDS or _CARRIES_ID.search(info):
                found.append(f"{what} holds a block (`{lines[i].strip()}`): an ask's "
                             "block is the store's to render")
            close = _closing(lines, i, m["marker"])
            if close is None:
                found.append(f"{what} opens a fence it does not close "
                             f"(`{lines[i].strip()}`), which would swallow the block")
                break
            i = close + 1
            continue
        if _is_heading(lines[i]):
            found.append(f"{what} holds a heading (`{lines[i].strip()}`): an ask's "
                         "sub-structure is run-in heads (`**Cost.** …`) and lists")
        i += 1
    return found


def _outside_fences(text: str) -> Iterator[str]:
    """The lines of `text` outside its fenced blocks; an unclosed fence
    holds the rest."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    i = 0
    while i < len(lines):
        m = _opening(lines[i])
        if m is not None:
            close = _closing(lines, i, m["marker"])
            if close is None:
                return
            i = close + 1
            continue
        yield lines[i]
        i += 1


def _cites_a_file(path: str) -> bool:
    """Whether what stands before `:<digits>` is a file: a path with a `/`,
    a name with an extension, or a build file with none — never a host and
    its port, a clock time or a ratio."""
    name = path.rsplit("/", 1)[-1]
    if "/" in path or name.split(".", 1)[0] in _EXTENSIONLESS:
        return True
    m = _EXTENSION.search(name)
    return m is not None and m[1].lower() not in _HOST_SUFFIXES


def _cut_short(quote: str) -> bool:
    """Whether a quote ends in an opening parenthesis or quote mark: `(`,
    `‘` or `“`, or a `'` or a backtick that opens — one that follows neither
    a word character nor closing punctuation. A quote of the mark alone is
    no citation."""
    text = quote.strip()
    if len(text) < 2:
        return False
    if text[-1] in "(‘“":
        return True
    return text[-1] in "'`" and not _CLOSES.fullmatch(text[-2])


def citation_problems(text, what: str) -> list[str]:
    """A line cited by its number in an author's text, outside a fenced
    block: `path:12`, `path:12-30`. The number has moved by the time another
    session reads the text. Outside a fenced block and a backtick span, a
    quote that holds an escaped double quote, or that ends in an opening
    parenthesis or quote mark: a code line written as a string literal, or
    cut short at its first inner double quote, neither of which is the
    source's line. The rule is the plugin's `docs/spec-tree.md` § Citing a line.
    The CLIs that take an author's text refuse one — `asks.py`'s and
    `close_out.py`'s — and a driver's own text, which quotes tool output, is
    never checked."""
    if not isinstance(text, str):
        return []
    found: list[str] = []
    lines = list(_outside_fences(text))
    for line in lines:
        for m in _LINE_CITATION.finditer(line):
            if _cites_a_file(m["path"]):
                found.append(
                    f"{what} cites a line by its number (`{m[0]}`), which will have moved "
                    f"when the next session reads it: cite `{m['path']}` and quote the line "
                    "itself (docs/spec-tree.md § Citing a line); a command's output goes in "
                    "a fenced block, which this check passes")
    # A span gives way to a space, its line breaks kept, so the quotes around
    # it pair as they would without it.
    prose = _CODE_SPAN.sub(lambda m: " " + "\n" * m[0].count("\n"), "\n".join(lines))
    for m in _QUOTE.finditer(prose):
        quote = " ".join(m["text"].split())
        if '\\"' in quote:
            found.append(
                f'{what} quotes "{quote}" with a backslash before a double quote, which '
                "no source line holds, so no search finds it: quote a code line that "
                "holds double quotes in a backtick span, as it stands in the file "
                "(docs/spec-tree.md § Citing a line)")
        elif _cut_short(quote):
            found.append(
                f'{what} quotes "{quote}", which ends in an opening parenthesis or quote '
                "mark, as a code line cut short at its first inner double quote does: "
                "quote the line in a backtick span, as it stands in the file "
                "(docs/spec-tree.md § Citing a line)")
    return found


def _cli_citations(fields: dict) -> list[str]:
    """`citation_problems` over an author's text as the CLI takes it: a
    value, a list of them (`--context`), or a list of lists (`--option`'s
    label and line). A field not given is not checked, so an amend is
    checked on what it changes."""
    found: list[str] = []
    for what, value in fields.items():
        items = value if isinstance(value, list) else [value]
        for item in items:
            for text in item if isinstance(item, list) else [item]:
                found += citation_problems(text, what)
    return found


def proposal_problems(text, what: str) -> list[str]:
    """A proposal an author's CLI refuses: more than one line, or longer
    than `PROPOSAL_MAX`. It says what Agree does, in a ruling's words; what
    it rests on is the ask's body. `asks.py`'s CLI and `close_out.py`'s
    check it; a driver's own text is never checked."""
    if not isinstance(text, str):
        return []
    said = text.strip()
    if "\n" in said:
        return [f"{what} is one line: what Agree does, in a ruling's words — what it "
                "rests on goes into the body"]
    if len(said) > PROPOSAL_MAX:
        return [f"{what} is {len(said)} characters, and a proposal is a line of at most "
                f"{PROPOSAL_MAX}: what Agree does, in a ruling's words — what it rests "
                "on goes into the body"]
    return []


def opening_problems(context, premises, out_of_scope, tests) -> list[str]:
    """What an author's CLI refuses of a document's opening: a context of
    more than one line, and any line of it longer than `OPENING_MAX`. The
    opening is the typed fields; the context is the one line they do not
    say, and the evidence is `grounding.md`'s. A field not given is not
    checked; a driver's own text is never checked."""
    found: list[str] = []
    context = context or []
    said = [c.strip() for c in context if isinstance(c, str)]
    if len(context) > 1 or any(c in s for s in said for c in _BREAKS):
        found.append("the context is one line: what the opening's fields — the premises, "
                     "what is left out, the size — do not say; the evidence is "
                     "grounding.md's, never the document's")
    lines = [("the context", s) for s in said]
    for n, parts in enumerate(premises or (), 1):
        lines += [(f"premise {n}'s {part}", value.strip())
                  for part, value in zip(PREMISE_PARTS, parts, strict=False)]
    lines += [(f"out-of-scope line {n}", v.strip()) for n, v in enumerate(out_of_scope or (), 1)]
    if isinstance(tests, str):
        lines.append(("the size's tests", tests.strip()))
    found += [f"{what} is {len(value)} characters, and a line of the opening is at most "
              f"{OPENING_MAX}: a sentence, its evidence left to grounding.md"
              for what, value in lines if len(value) > OPENING_MAX]
    return found


def _options_problems(options, who: str) -> list[str]:
    if not isinstance(options, list) or not options:
        return [f"{who}: `options` is no list of options"]
    found: list[str] = []
    seen: set[str] = set()
    for opt in options:
        if not isinstance(opt, dict) or set(opt) - {"label", "line"}:
            found.append(f"{who}: an option is no {{label, line}}")
            continue
        label = opt.get("label")
        found += _text_problems(label, f"{who}: an option's label", one_line=True)
        if "line" in opt:
            found += _text_problems(opt["line"], f"{who}: the line of option `{label}`",
                                    one_line=True)
        if isinstance(label, str):
            if label.strip() in seen:
                found.append(f"{who}: two options with the label `{label.strip()}`")
            seen.add(label.strip())
    return found


def _is_time(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return dt.datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def _headline_problems(headline, who: str) -> list[str]:
    found = _text_problems(headline, f"{who}: the headline", one_line=True)
    if isinstance(headline, str) and re.search(r"[ \t]#+[ \t]*$", headline):
        found.append(f"{who}: the headline ends in `#`, which Pilot reads as the "
                     "heading's closing marks")
    return found


def _prose_problems(value, what: str) -> list[str]:
    """The faults of a text that the document has as Markdown: an ask's body, or
    a note."""
    found = _text_problems(value, what, one_line=False)
    if isinstance(value, str):
        found += _markdown_problems(value, what)
    return found


def _key_problems(entry: dict, kind: str, who: str) -> list[str]:
    """Each key the ask has that its kind does not take, a `due` that is none of
    DUES, and a `put_at` that is no time."""
    found: list[str] = []
    for key in BLOCK_KEYS:
        if key in entry and key not in TAKES[kind]:
            found.append(f"{who}: {_ARTICLE[kind]} {kind} takes no `{key}`")
    if "due" in entry:
        if kind != "action":
            found.append(f"{who}: {_ARTICLE[kind]} {kind} takes no `due`")
        elif entry["due"] not in DUES:
            found.append(f"{who}: `due` is one of {', '.join(DUES)}, not `{entry['due']}`")
    if "put_at" in entry and not _is_time(entry["put_at"]):
        found.append(f"{who}: `put_at: {entry['put_at']}` is no offset-aware ISO 8601 time")
    return found


def _recommend_problems(entry: dict, who: str) -> list[str]:
    labels = [o.get("label", "").strip() for o in entry.get("options") or ()
              if isinstance(o, dict) and isinstance(o.get("label"), str)]
    if "options" not in entry:
        return [f"{who}: `recommend` with no options"]
    if not isinstance(entry["recommend"], str) or \
            entry["recommend"].strip() not in labels:
        return [f"{who}: `recommend: {entry['recommend']}` names no option"]
    return []


def _choice_problems(entry: dict, kind: str, who: str) -> list[str]:
    """The faults of what the ask puts to choose from: its options, the one it
    recommends, or a proposal in their place."""
    found: list[str] = []
    if "options" in entry:
        found += _options_problems(entry["options"], who)
    if "recommend" in entry:
        found += _recommend_problems(entry, who)
    if "proposal" in entry and ("options" in entry or "recommend" in entry):
        found.append(f"{who}: `options` or `recommend` beside `proposal`")
    if kind == "decision" and "options" not in entry and "proposal" not in entry:
        found.append(f"{who}: a decision carries `options` or a `proposal`")
    return found


def _note_problems(note, who: str) -> list[str]:
    if not isinstance(note, dict) or set(note) != {"by", "date", "text"}:
        return [f"{who}: a note is no {{by, date, text}}"]
    found = _text_problems(note["by"], f"{who}: a note's author", one_line=True)
    if not isinstance(note["date"], str) or not _DATE.fullmatch(note["date"]):
        found.append(f"{who}: a note's date `{note['date']}` is no YYYY-MM-DD")
    return found + _prose_problems(note["text"], f"{who}: a note")


def entry_problems(entry) -> list[str]:
    """Every fault of one ask on its own; the document's faults are
    `problems()`'s."""
    if not isinstance(entry, dict):
        return ["an ask is no mapping"]
    eid, kind = entry.get("id"), entry.get("kind")
    who = f"ask {eid}" if isinstance(eid, str) and eid else "the ask"
    found: list[str] = []
    unknown = [k for k in entry if k not in ENTRY_FIELDS]
    if unknown:
        found.append(f"{who}: no field {', '.join(f'`{k}`' for k in unknown)}")
    if not isinstance(eid, str) or not ID.fullmatch(eid):
        found.append(f"{who}: the id `{eid}` is not letters, digits, `.`, `_` and `-`")
    if kind not in KINDS:
        found.append(f"{who}: the kind `{kind}` is not decision, question or action")
        return found
    found += _headline_problems(entry.get("headline"), who)
    found += _prose_problems(entry.get("body"), f"{who}: the body")
    found += _key_problems(entry, kind, who)
    found += _choice_problems(entry, kind, who)
    for key in ("proposal", "default", "check"):
        if key in entry:
            found += _text_problems(entry[key], f"{who}: `{key}`", one_line=False)
    for note in entry.get("notes") or ():
        found += _note_problems(note, who)
    lines = entry.get("answer_lines")
    if lines is not None and (not isinstance(lines, dict) or set(lines) - set(ANSWER_KEYS)
                              or not all(isinstance(v, str) for v in lines.values())):
        found.append(f"{who}: `answer_lines` is no mapping of answer lines")
    return found


def _frame_problems(store: dict) -> list[str]:
    found: list[str] = []
    unknown = [k for k in store if k not in STORE_FIELDS]
    if unknown:
        found.append(f"the store has no field {', '.join(f'`{k}`' for k in unknown)}")
    found += _text_problems(store.get("title"), "the title", one_line=True)
    for key in ("summary", "step", "for"):
        if key in store:
            found += _text_problems(store[key], f"`{key}`", one_line=True)
    context = store.get("context", [])
    if not isinstance(context, list):
        found.append("the context is no list of paragraphs")
    else:
        for n, paragraph in enumerate(context, 1):
            found += _text_problems(paragraph, f"context paragraph {n}", one_line=False)
            if isinstance(paragraph, str):
                found += _markdown_problems(paragraph, f"context paragraph {n}")
    return found + _opening_problems(store)


def _premises_problems(premises) -> list[str]:
    if not isinstance(premises, list) or not premises:
        return ["`premises` is no list of premises"]
    found: list[str] = []
    for n, premise in enumerate(premises, 1):
        what = f"premise {n}"
        if not isinstance(premise, dict) or set(premise) != set(PREMISE_PARTS):
            found.append(f"{what} is not its {', '.join(PREMISE_PARTS)}")
            continue
        for part in PREMISE_PARTS:
            found += _text_problems(premise[part], f"{what}'s {part}", one_line=True)
    return found


def _out_of_scope_problems(left) -> list[str]:
    if not isinstance(left, list) or not left:
        return ["`out_of_scope` is no list of lines"]
    found: list[str] = []
    for n, line in enumerate(left, 1):
        found += _text_problems(line, f"out-of-scope line {n}", one_line=True)
    return found


def _size_problems(size) -> list[str]:
    if not isinstance(size, dict):
        return ["`size` is not its phases, repos and tests"]
    found: list[str] = []
    unknown = set(size) - set(SIZE_FIELDS)
    if unknown:
        found.append(f"the size has no field {', '.join(f'`{k}`' for k in sorted(unknown))}")
    phases = size.get("phases")
    if isinstance(phases, bool) or not isinstance(phases, int) or phases < 1:
        found.append("the size's `phases` is no count of one or more")
    repos = size.get("repos")
    if not isinstance(repos, list) or not repos:
        found.append("the size names no repository")
    else:
        for n, repo in enumerate(repos, 1):
            found += _text_problems(repo, f"the size's repository {n}", one_line=True)
    if "tests" in size:
        found += _text_problems(size["tests"], "the size's tests", one_line=True)
    return found


def _opening_problems(store: dict) -> list[str]:
    """The typed opening's shape: each premise its three parts, what is left
    out a list of lines, the size its phases, its repositories and the tests
    it changes where given — every value a line."""
    found: list[str] = []
    if "premises" in store:
        found += _premises_problems(store["premises"])
    if "out_of_scope" in store:
        found += _out_of_scope_problems(store["out_of_scope"])
    if "size" in store:
        found += _size_problems(store["size"])
    return found


def problems(store: dict) -> list[str]:
    """Every fault that keeps the store from rendering: the document's, then
    each ask's."""
    found = _frame_problems(store)
    entries = store.get("entries")
    if not isinstance(entries, list) or not entries:
        return [*found, "no ask: a stage with nothing to ask renders no document"]
    seen: set[str] = set()
    for entry in entries:
        found += entry_problems(entry)
        eid = entry.get("id") if isinstance(entry, dict) else None
        if eid in seen:
            found.append(f"two asks with the id {eid}")
        seen.add(eid)
    if len(entries) > 1 and "summary" not in store:
        found.append("a document of more than one ask has a `summary`: what it is "
                     "about, in one line")
    first = entries[0].get("headline") if isinstance(entries[0], dict) else None
    title = store.get("title")
    if isinstance(first, str) and isinstance(title, str) and first.strip() == title.strip():
        found.append(f"the first ask's headline repeats the title, so Pilot reads its "
                     f"heading as the title's own and the ask loses its section: "
                     f"`{title.strip()}`")
    return found
