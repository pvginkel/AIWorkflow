"""Tests for plan_rulings — `## Push holds`, `## Apps that run too` and `## Driver rulings` as
the run loop parses them.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_plan_rulings.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from plan_rulings import (  # noqa: E402
    parse_extra_apps,
    parse_push_holds,
    parse_rulings,
)


def test_parse_push_holds_reads_the_section_only():
    text = (
        "# Plan\n\n## Push holds\n\n"
        "<!-- Optional; usually absent.\n"
        "     `- ../Repo — why` — the driver reports it held. -->\n\n"
        "- ../HelmCharts — a push deploys dev and prd together\n"
        "- `../Other` — **bold and backticks are decoration**\n\n"
        "## Not in scope\n\n- ../NotHeld — this bullet is another section\n"
        "\n### P1 — First\n\nTarget: app\n"
    )
    holds, errors = parse_push_holds(text)
    assert errors == []
    assert holds == [
        ("../HelmCharts", "a push deploys dev and prd together"),
        ("../Other", "**bold and backticks are decoration**"),
    ]


def test_parse_push_holds_errors():
    """A bullet the parser cannot read is an error, never a skip: a hold it
    misses silently is a repo the driver pushes."""
    text = ("## Push holds\n\n"
            "prose about the holds is fine\n\n"
            "- ../HelmCharts because prd rolls\n"
            "- ../Chart —\n"
            "- ../Twice — first\n"
            "- ../Twice — again\n")
    holds, errors = parse_push_holds(text)
    assert [t for t, _ in holds] == ["../Twice"]
    joined = "\n".join(errors)
    assert "is not a push hold" in joined
    assert "../HelmCharts because prd rolls" in joined
    assert "`../Twice` is held twice" in joined


def test_parse_push_holds_whatever_its_heading_says_behind_its_words():
    """The repo was pushed then, with no word of the hold."""
    for head in ("## Push holds (ruled 2026-12-28)", "## Push holds:",
                 "## **Push holds**", "## push holds — the operator's"):
        assert parse_push_holds(f"{head}\n\n- ../Held — not yet\n") == (
            [("../Held", "not yet")], []), head
        # and what it cannot read there is an error, as under the bare one
        assert len(parse_push_holds(f"{head}\n\n- ../Held\n")[1]) == 1, head
    assert parse_push_holds("## Push holdings\n\n- ../Held — no\n") == ([], [])


def test_parse_push_holds_absent_section():
    assert parse_push_holds("# Plan\n\n### P1 — X\n\nTarget: app\n") == (
        [], [])


def test_parse_extra_apps_reads_the_section_only():
    text = (
        "# Plan\n\n## Push holds\n\n- ../Held — not an app\n\n"
        "## Apps that run too\n\n"
        "<!-- Optional. `- <app> — <what would break>`\n"
        "- commented — out -->\n\n"
        "The library drops two props:\n\n"
        "- core — its pages pass `dense`,\n  which is gone\n"
        "* **`../PilotApp:projects`** — reads /api/apps — by hand\n\n"
        "## Not in scope\n\n- docs — this bullet is another section's\n"
        "\n### P1 — First\n\nTarget: app\n\n- agents — nor this one\n")
    assert parse_extra_apps(text) == ([
        ("core", "its pages pass `dense`,"),
        ("../PilotApp:projects", "reads /api/apps — by hand")], [])
    # and under a heading that says more behind its words
    assert parse_extra_apps("## Apps that run too (R13)\n\n- core — why\n"
                            ) == ([("core", "why")], [])


def test_parse_extra_apps_errors():
    """What names an app in a way the driver does not read is an error: the
    app would be left out with nobody told."""
    text = ("## Apps that run too\n\n"
            "- core\n"
            "- core —\n"
            "- core because pilot-ui drops a prop\n"
            "- core, projects — both use it\n"
            "+ core — another list\n"
            "1. core — a numbered one\n"
            "- agents — this one is read\n")
    rows, errors = parse_extra_apps(text)
    assert rows == [("agents", "this one is read")]
    assert [e.partition(":")[0] for e in errors] == [
        f"line {n}" for n in range(3, 9)]
    assert all("names no app that runs too" in e for e in errors)
    rows, [error] = parse_extra_apps("## Apps that run too\n\n"
                                     "Core uses what pilot-ui drops.\n")
    assert rows == [] and error.startswith("line 3: ")
    assert "in a row of its own" in error


def test_parse_extra_apps_absent_or_empty_section():
    for text in ("# Plan\n\n### P1 — X\n\nTarget: app\n",
                 "## Apps that run too\n\n<!-- none -->\n\n## Phases\n"):
        assert parse_extra_apps(text) == ([], [])


def test_parse_rulings_reads_each_kind_and_the_section_only():
    text = (
        "# Plan\n\n## Requirements / rulings\n\n- gate app — not — here\n\n"
        "## Driver rulings\n\n"
        "<!-- Optional. `- gate <target> — <substitute> — <why>` -->\n\n"
        "prose about the rulings is fine\n\n"
        "- gate ../ElectronicsInventory — Jenkins validation build — "
        "suites need Postgres + MinIO — not declared here\n"
        "- gate `web` — none — no environment runs it\n"
        "- accept ../Ansible lint — red before this slice, ANS-99\n"
        "- accept **`backend`** `test` — flaky upstream fixture, ANS-101\n"
        "- prd ../Ansible — roll prd once dev verifies (operator, "
        "2026-09-26)\n\n"
        "## Push holds\n\n- gate app — not — a ruling\n"
        "\n### P1 — First\n\nTarget: app\n")
    rulings, errors = parse_rulings(text)
    assert errors == []
    got = [(r.kind, r.target, r.verb, r.substitute, r.why) for r in rulings]
    assert got == [
        ("gate", "../ElectronicsInventory", "test",
         "Jenkins validation build",
         "suites need Postgres + MinIO — not declared here"),
        ("gate", "web", "test", None, "no environment runs it"),
        ("accept", "../Ansible", "lint", None, "red before this slice, ANS-99"),
        ("accept", "backend", "test", None, "flaky upstream fixture, ANS-101"),
        ("prd", "../Ansible", None, None,
         "roll prd once dev verifies (operator, 2026-09-26)"),
    ]
    assert rulings[1].substitute_text == "no substitute"
    assert [r.key for r in rulings][2:] == [
        "accept ../Ansible lint", "accept backend test", "prd ../Ansible"]


def test_parse_rulings_errors():
    """A bullet the parser cannot read is an error, never a skip: a ruling
    it misses silently is a gate the driver runs anyway."""
    text = ("## Driver rulings\n\n"
            "- waive app — Jenkins — why\n"
            "- gate app — Jenkins\n"
            "- accept app deploy — not a sweep verb\n"
            "- accept app — no verb\n"
            "- prd app\n"
            "- prd ../A — first\n"
            "- prd ../A — again\n"
            "- accept app lint — one\n"
            "- accept app build — another verb is another ruling\n")
    rulings, errors = parse_rulings(text)
    assert [r.key for r in rulings] == [
        "prd ../A", "accept app lint", "accept app build"]
    joined = "\n".join(errors)
    for bad in ("waive app — Jenkins — why", "gate app — Jenkins",
                "accept app deploy", "accept app — no verb", "- prd app`"):
        assert bad in joined, bad
    assert joined.count("is not a driver ruling") == 5
    assert "`prd ../A` is ruled twice" in joined


def test_parse_rulings_whatever_its_heading_says_behind_its_words():
    for head in ("## Driver rulings (R1's answer)", "## Driver rulings:",
                 "## **Driver rulings**", "## driver rulings — two of them"):
        rulings, errors = parse_rulings(f"{head}\n\n- prd ../A — go\n- prd\n")
        assert [r.key for r in rulings] == ["prd ../A"], head
        assert len(errors) == 1, head


def test_parse_rulings_absent_section():
    assert parse_rulings("# Plan\n\n### P1 — X\n\nTarget: app\n") == ([], [])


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
