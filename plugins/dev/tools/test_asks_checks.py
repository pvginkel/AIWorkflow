"""Tests for asks_checks — what an ask may hold, and what is refused of a store and of an
author's text.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_asks_checks.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import asks_checks  # noqa: E402
import asks_document  # noqa: E402
from asks_checks import AskError  # noqa: E402
from testkit_asks import T1, every_kind  # noqa: E402


def test_render_refuses_what_pilot_would_refuse():
    cases = [
        (lambda s: s["entries"].append(dict(s["entries"][0])), "two asks with the id D1"),
        (lambda s: s["entries"][0].update(recommend="Rack"),
         "`recommend: Rack` names no option"),
        (lambda s: s["entries"][1].update(options=[{"label": "a"}]),
         "`options` or `recommend` beside `proposal`"),
        (lambda s: s["entries"][2].update(options=[{"label": "a"}]),
         "a question takes no `options`"),
        (lambda s: s["entries"][0].update(body="Text.\n\n## A heading"), "holds a heading"),
        (lambda s: s["entries"][0].update(body="```question id=Q9\n```"), "holds a block"),
        (lambda s: s["entries"][0].update(body="```python\nx = 1"), "does not close"),
        (lambda s: s["context"].append("# Heading"), "context paragraph 2 holds a heading"),
        (lambda s: s.pop("summary"), "a document of more than one ask has a `summary`"),
        (lambda s: s.update(title="Which layout the phone gets"),
         "the first ask's headline repeats the title"),
        (lambda s: s["entries"].clear(), "no ask"),
        (lambda s: s["entries"][4].update(due="deploy"), "`due` is one of"),
        (lambda s: s["entries"][2].update(due="test"), "a question takes no `due`"),
        (lambda s: s["entries"][0].update(headline="Use C #"), "ends in `#`"),
        (lambda s: s["entries"][0]["options"].append({"label": " Tabs "}),
         "two options with the label `Tabs`"),
        (lambda s: s["entries"][0]["options"].append({"label": "a\nb"}),
         "an option's label is more than one line"),
        (lambda s: s["entries"][0].update(colour="red"), "no field `colour`"),
        (lambda s: s["entries"][3].update(default="a\x00b"), "holds a NUL"),
        (lambda s: s.update(title=""), "the title is empty"),
        (lambda s: s["entries"][1].pop("proposal"),
         "a decision carries `options` or a `proposal`"),
    ]
    for change, says in cases:
        store = every_kind()
        change(store)
        try:
            asks_document.render(store)
        except AskError as e:
            assert says in str(e), (says, str(e))
        else:
            raise AssertionError(says)


def test_a_put_time_that_is_no_offset_aware_iso_time_is_refused():
    entry = {"id": "Q1", "kind": "question", "headline": "H", "body": "B."}
    assert asks_checks.entry_problems({**entry, "put_at": T1}) == []
    for bad in ("yesterday", "2026-11-15T09:30:00", 1731660000):
        assert any("`put_at" in f
                   for f in asks_checks.entry_problems({**entry, "put_at": bad})), bad


CITED = [
    "see telegram.py:257-279 for it",
    "`run_loop.py:2256`",
    "in plugins/dev/tools/asks.py:12.",
    "scripts/deploy:40",
    "Makefile:12",
    "Jenkinsfile.architecture:3",
    "foo.py:12:5, the column",
]
NOT_CITED = [
    "at 10:30 today",
    "2026-10-30T09:18Z",
    "https://pilot-dev.home:8080/x",
    "http://host.example.com:443",
    "pilot-dev.home:8080 refuses",
    "10.0.0.1:5432",
    "a ratio of 3:1",
    "`file:line` citations",
    "file repo:plugins/x.py",
    "D1:2",
    "the gate failed:\n\n```\ntests/test_x.py:45: AssertionError\n```",
    "the line `def run_kc_session(` in plugins/dev/tools/run_loop.py",
    "dotnet/aspnet:9.0",
    "FROM mcr.microsoft.com/dotnet/aspnet:9.0.1 AS runtime",
]


def test_a_line_cited_by_its_number_is_a_fault_and_what_is_not_one_passes():
    for text in CITED:
        found = asks_checks.citation_problems(text, "the body")
        assert len(found) == 1 and "cites a line by its number" in found[0], (text, found)
        assert "spec-tree.md § Citing a line" in found[0]
    for text in NOT_CITED:
        assert asks_checks.citation_problems(text, "the body") == [], text
    assert asks_checks.citation_problems(None, "x") == []


QUOTED_ESCAPED = [
    'the Grounding cites Foo.csproj "<PackageReference Include=\\"MQTTnet\\" '
    'Version=\\"5.0.1.1416\\" />"',
    '"$\\"intercom/client/{DeviceId}/set/red_led\\","',
    'Foo.csproj "<PackageReference\nInclude=\\"MQTTnet\\" />"',
    # escaped and ending in `(`: the one finding is the escape's
    'it calls "f(\\"x\\", ("',
]
QUOTED_CUT_SHORT = [
    'Conversation.cs "var now = DateTime.Now.ToString(" sets it',
    '"x = \'"',
    '"f(\'"',
    'the label is "print(“"',
    # cut short on the author's second line
    'Conversation.cs "var now =\nDateTime.Now.ToString(" sets it',
    'the call "s.replace(‘"',
    '"x = `"',
]
QUOTED_FINE = [
    'Conversation.cs `var now = DateTime.Now.ToString("f", culture);`',
    '`"say \\"hi\\""`',
    'a span ``"x(``, and another `"y\\"`',
    'it holds:\n\n```\n"say \\"hi\\""\nvar now = "DateTime.Now.ToString("\n```',
    '"the users\'"',
    '"say \'hi\'"',
    'the "(" in the regex',
    'a lone "\'" mark',
    '"foo(x)" and "Bad data from there never crashes or restarts the display."',
    'the call "`run(`" is code',
    "no quotes at all",
    # a sentence quoted whole wraps in the author's text too
    'the page says "a sentence that wraps\nin its source" and the plan says ("another")',
    # a mark left open ends with its paragraph, its list item or its table row
    '- a 5" panel\n- it says "x" and ("y")',
    'a 5" panel\n\nIt says "x" and ("y")',
    '| 5" |\n| "x" and ("y") |',
]


def test_a_quote_escaped_or_cut_short_is_a_fault_and_one_in_a_code_span_passes():
    for texts, says in [(QUOTED_ESCAPED, "with a backslash before a double quote"),
                        (QUOTED_CUT_SHORT, "ends in an opening parenthesis or quote mark")]:
        for text in texts:
            found = asks_checks.citation_problems(text, "the body")
            assert len(found) == 1 and says in found[0], (text, found)
            assert "spec-tree.md § Citing a line" in found[0]
    for text in QUOTED_FINE:
        assert asks_checks.citation_problems(text, "the body") == [], text
    # the finding names the quote as written
    found = asks_checks.citation_problems(QUOTED_CUT_SHORT[0], "the body")
    assert found[0].startswith('the body quotes "var now = DateTime.Now.ToString(", '), found
    # one finding per fault, a line number among them
    found = asks_checks.citation_problems('see x.py:3, "a\\"b" and "f(" too', "the body")
    assert len(found) == 3, found
    assert found[0].startswith("the body cites a line by its number (`x.py:3`)"), found
    assert found[1].startswith('the body quotes "a\\"b" with a backslash'), found
    assert found[2].startswith('the body quotes "f(", which ends in an opening'), found


def test_the_frame_refuses_a_malformed_opening():
    for opening, says in [
        ({"premises": [{"premise": "A.", "fact": "B."}]}, "premise 1 is not its premise"),
        ({"premises": [{"premise": "A.", "fact": "B\nC.", "changes": "D."}]},
         "premise 1's fact is more than one line"),
        ({"premises": "A."}, "`premises` is no list"),
        ({"out_of_scope": [""]}, "out-of-scope line 1 is empty"),
        ({"size": {"phases": 0, "repos": ["P"]}}, "`phases` is no count"),
        ({"size": {"phases": True, "repos": ["P"]}}, "`phases` is no count"),
        ({"size": {"phases": 2}}, "the size names no repository"),
        ({"size": {"phases": 2, "repos": ["P"], "cost": "x"}}, "the size has no field `cost`"),
    ]:
        try:
            asks.new_store("T", **opening)
        except AskError as e:
            assert says in str(e), (opening, str(e))
        else:
            raise AssertionError(f"{opening} was taken")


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
