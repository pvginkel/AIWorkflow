#!/usr/bin/env python3
"""The test runners' summaries in a text: pytest, Playwright, vitest, `go test` and `node --test`,
and those of a `kc project` output by its component (docs/labeller-rules.md § Test Runs and CI
Builds).

    parse_test_summaries(text)             -> every test runner summary in a text
    kc_test_counts(text, component)        -> a `kc project test` output's counts, per component

A name a suite replaces is read through this module, as `labeller_summaries.kc_test_counts(…)`.
The driver reads its gate logs with both (`gate_output.py`); a Tool Call's Test Runs are
`labeller_tools.py`'s. Stdlib only.
"""

import re
from dataclasses import dataclass

from labeller_builds import ANSI_RE

# ---------------------------------------------------------------------------
# Test runner summaries.
# ---------------------------------------------------------------------------

# pytest's last line, plain (`-q`) or between `=` rules, xdist's the same.
PYTEST_LINE_RE = re.compile(
    r"^\s*=*\s*(?P<counts>(?:\d+ (?:passed|failed|errors?|skipped|xfailed|xpassed|warnings?"
    r"|deselected|rerun)(?:, )?)+|no tests ran)(?: in [\d.]+s(?: \([\d:]+\))?)\s*=*\s*$")
PYTEST_COUNT_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed|rerun)\b")
PYTEST_FAIL_RES = [
    re.compile(r"^\s*(?P<kind>FAILED|ERROR) (?P<name>\S+::\S+|\S+\.py)(?: - (?P<why>.*))?$"),
    re.compile(r"^\s*(?:\[gw\d+\]\s+)?(?:\[\s*\d+%\]\s+)?(?P<kind>FAILED|ERROR)"
               r" (?P<name>\S+::\S+)"),
    re.compile(r"^\s*(?P<name>\S+::\S+) (?P<kind>FAILED|ERROR)\b"),
]
PYTEST_FLAKY_RE = re.compile(r"^\s*FLAKY (?P<name>\S+)")
PYTEST_NOT_RERUN_RE = re.compile(r"^\s*NOT RERUN (?P<name>\S+)")
PYTEST_RERUN_RES = [
    re.compile(r"^\s*(?:\[gw\d+\]\s+)?(?:\[\s*\d+%\]\s+)?RERUN (?P<name>\S+::\S+)"),
    re.compile(r"^\s*(?P<name>\S+::\S+) RERUN\b"),
]
PW_COUNT_RE = re.compile(r"^(?P<indent>\s*)(?P<n>\d+) (?P<what>passed|failed|flaky|skipped"
                         r"|did not run|interrupted)(?: \([^)]*\))?\s*$")
PW_TEST_RE = re.compile(r"^\s+(?:\[[^\]]+\] › )?(?P<file>[^\s›]+?):\d+:\d+ › (?P<title>.+?)\s*$")
PW_RESULT_RE = re.compile(r"^\s*(?:✘|✓|×|✔|-|ok|x)\s+\d+\s+(?:\[[^\]]+\] › )?"
                          r"(?P<file>[^\s›]+?):\d+:\d+ › (?P<title>.+?)"
                          r"(?: \(retry #(?P<retry>\d+)\))?(?: \([\d.]+m?s\))?\s*$")
VITEST_TESTS_RE = re.compile(r"^\s*Tests\s+(?P<body>\d+ \w+(?: \| \d+ \w+)*)\s+\((?P<total>\d+)\)"
                             r"\s*$")
VITEST_FAIL_RE = re.compile(r"^\s*FAIL\s+(?P<file>\S+\.(?:test|spec)\.[cm]?[jt]sx?)"
                            r"(?:\s+>\s+(?P<title>.+?))?(?:\s+\[[^\]]*\])?\s*$")
GO_PKG_RE = re.compile(r"^\s*(?P<status>ok|FAIL)\s+(?P<pkg>\S+)\s+"
                       r"(?:[\d.]+s|\(cached\)|\[[^\]]+\])")
GO_TEST_RE = re.compile(r"^\s*--- (?P<status>PASS|FAIL|SKIP): (?P<name>[^\s/]+) \(")
GO_VERBOSE_RE = re.compile(r"^\s*(?:=== RUN|--- PASS:)")
NODE_COUNT_RE = re.compile(r"^\s*ℹ (?P<what>tests|fail) (?P<n>\d+)\s*$")
RED_MARK = "🔁 The run is red"
GREP_N_RE = re.compile(r"^\d+[:-](?=\S)")     # a `grep -n` of a log: `336:===== 3 failed …`


@dataclass
class Summary:
    """One test runner's summary in a result: `line` is where it ends, for kc's grouping."""

    runner: str
    line: int
    tests: int
    failed: bool
    failures: list[dict]                # {"test", "attempts", "flaky"}
    retries: int | None = None          # the most retries the output shows a test taking


def parse_test_summaries(text: str) -> list[Summary]:
    """Every test runner summary in a text: pytest (plain and xdist, the detect-flakes mode's
    section with it), Playwright's list reporter, vitest, `go test` and `node --test`. A line a
    `grep -n` numbered is read without its number, and the text without its colours."""
    text = ANSI_RE.sub("", text)
    lines = [GREP_N_RE.sub("", ln, count=1) for ln in text.splitlines()]
    red = RED_MARK in text
    return sorted(_pytest(lines, red) + _playwright(lines, red) + _vitest(lines) + _go(lines)
                  + _node(lines), key=lambda s: s.line)


def _pytest(lines: list[str], red: bool) -> list[Summary]:
    out: list[Summary] = []
    start = 0
    for i, ln in enumerate(lines):
        m = PYTEST_LINE_RE.match(ln)
        if not m:
            continue
        counts = _pytest_counts(m.group("counts"))
        names = _pytest_names(lines[start:i])
        start = i + 1
        retries = _pytest_retries(counts, names)
        tests = sum(counts.get(k, 0) for k in ("passed", "failed", "errors", "skipped",
                                               "xfailed", "xpassed"))
        bad = counts.get("failed", 0) + counts.get("errors", 0) > 0 or bool(names.flaky and red)
        out.append(Summary("pytest", i, tests, bad, _pytest_failures(names, retries), retries))
    return out


def _pytest_counts(text: str) -> dict[str, int]:
    """The counts of pytest's last line, by their word."""
    counts: dict[str, int] = {}
    for n, word in PYTEST_COUNT_RE.findall(text):
        word = "errors" if word == "error" else word
        counts[word] = counts.get(word, 0) + int(n)
    return counts


@dataclass
class _PytestNames:
    """The tests that the lines before a pytest summary name: those that failed, those that a
    later attempt passed, the failed ones never run again, and the reruns of each."""

    failed: dict[str, None]
    flaky: dict[str, None]
    not_rerun: set[str]
    reruns: dict[str, int]


def _pytest_names(region: list[str]) -> _PytestNames:
    got = _PytestNames({}, {}, set(), {})
    for r in region:
        if (f := PYTEST_FLAKY_RE.match(r)):
            got.flaky[f.group("name")] = None
        elif (f := PYTEST_NOT_RERUN_RE.match(r)):
            got.not_rerun.add(f.group("name"))
            got.failed[f.group("name")] = None
        elif (f := _first_match(PYTEST_RERUN_RES, r)):
            got.reruns[f.group("name")] = got.reruns.get(f.group("name"), 0) + 1
        elif (f := _first_match(PYTEST_FAIL_RES, r)):
            got.failed[f.group("name")] = None
    for name in got.flaky:
        got.failed.pop(name, None)
    return got


def _first_match(patterns: list[re.Pattern], text: str) -> re.Match | None:
    for rx in patterns:
        if (m := rx.match(text)):
            return m
    return None


def _pytest_retries(counts: dict[str, int], names: _PytestNames) -> int | None:
    """The most retries the output shows a test taking; None where it does not say."""
    if names.reruns:
        return max(names.reruns.values())
    total_reruns = counts.get("rerun", 0)
    every = [n for n in names.failed if n not in names.not_rerun]
    if total_reruns and every and not names.flaky:
        # Every rerun went to a test that failed every attempt: they took one count each.
        return total_reruns // len(every) if total_reruns % len(every) == 0 else None
    return None


def _pytest_failures(names: _PytestNames, retries: int | None) -> list[dict]:
    """The failed tests and then the flaky ones, each with the attempts it took."""
    reruns = names.reruns
    failures = [{"test": n, "flaky": False,
                 "attempts": 1 if n in names.not_rerun else reruns[n] + 1 if n in reruns
                 else retries + 1 if retries else 1} for n in names.failed]
    return failures + [{"test": n, "flaky": True,
                        "attempts": reruns[n] + 1 if n in reruns else 2} for n in names.flaky]


def _pw_name(file: str, title: str) -> str:
    return f"{file} › {title.strip()}"


def _playwright(lines: list[str], red: bool) -> list[Summary]:
    out: list[Summary] = []
    tries: dict[str, int] = {}
    i = 0
    while i < len(lines):
        if (r := PW_RESULT_RE.match(lines[i])):
            name = _pw_name(r.group("file"), r.group("title"))
            tries[name] = max(tries.get(name, 0), int(r.group("retry") or 0) + 1)
            i += 1
            continue
        m = PW_COUNT_RE.match(lines[i])
        if not m:
            i += 1
            continue
        counts: dict[str, int] = {}
        listed: dict[str, list[str]] = {"failed": [], "flaky": [], "interrupted": []}
        heading = None
        indent = len(m.group("indent"))
        while i < len(lines):
            ln = lines[i]
            c = PW_COUNT_RE.match(ln)
            if c and len(c.group("indent")) == indent:
                heading = c.group("what")
                counts[heading] = counts.get(heading, 0) + int(c.group("n"))
            elif (t := PW_TEST_RE.match(ln)) and len(ln) - len(ln.lstrip()) > indent:
                if heading in listed:
                    listed[heading].append(_pw_name(t.group("file"), t.group("title")))
            else:
                break
            i += 1
        if "passed" not in counts and not listed["failed"] and not listed["flaky"]:
            continue                           # a lone count line, no summary
        # The retries shown: the most a test took, where a test failed or was retried at all.
        shown = max(tries.values()) - 1 if tries else None
        retries = shown if shown is not None and (shown > 0 or listed["failed"]) else None
        failures = [{"test": n, "flaky": False,
                     "attempts": tries.get(n) or ((retries or 0) + 1)}
                    for n in listed["failed"] + listed["interrupted"]]
        failures += [{"test": n, "flaky": True, "attempts": max(tries.get(n, 0), 2)}
                     for n in listed["flaky"]]
        bad = counts.get("failed", 0) + counts.get("interrupted", 0) > 0 or \
            bool(counts.get("flaky") and red)
        out.append(Summary("playwright", i - 1, sum(counts.values()), bad, failures, retries))
        tries = {}
    return out


def _vitest(lines: list[str]) -> list[Summary]:
    out: list[Summary] = []
    start = 0
    for i, ln in enumerate(lines):
        m = VITEST_TESTS_RE.match(ln)
        if not m:
            continue
        failed = sum(int(n) for n, w in re.findall(r"(\d+) (\w+)", m.group("body"))
                     if w == "failed")
        names: dict[str, None] = {}
        for r in lines[start:i]:
            if (f := VITEST_FAIL_RE.match(r)):
                title = f.group("title")
                names[f"{f.group('file')} > {title}" if title else f.group("file")] = None
        start = i + 1
        out.append(Summary("vitest", i, int(m.group("total")), failed > 0,
                           [{"test": n, "attempts": 1, "flaky": False} for n in names]))
    return out


def _go(lines: list[str]) -> list[Summary]:
    pkgs: list[tuple[str, str]] = []
    tests: list[tuple[str, str]] = []
    pending: list[str] = []
    failures: list[dict] = []
    verbose = False
    last = -1
    for i, ln in enumerate(lines):
        if GO_VERBOSE_RE.match(ln):
            verbose = True
        if (t := GO_TEST_RE.match(ln)):
            tests.append((t.group("status"), t.group("name")))
            if t.group("status") == "FAIL":
                pending.append(t.group("name"))
        elif (p := GO_PKG_RE.match(ln)):
            pkgs.append((p.group("status"), p.group("pkg")))
            last = i
            if p.group("status") == "FAIL":
                failures += [{"test": f"{p.group('pkg')}.{n}", "attempts": 1, "flaky": False}
                             for n in pending]
            pending = []
    if not pkgs:
        return []
    failures += [{"test": n, "attempts": 1, "flaky": False} for n in pending]
    # Plain `go test` prints no test count, only a line per package: that is the count then.
    count = len(tests) if verbose else len(pkgs)
    bad = any(s == "FAIL" for s, _ in pkgs) or any(s == "FAIL" for s, _ in tests)
    return [Summary("go", last, count, bad, failures)]


def _node(lines: list[str]) -> list[Summary]:
    out: list[Summary] = []
    tests = None
    for i, ln in enumerate(lines):
        if (m := NODE_COUNT_RE.match(ln)):
            if m.group("what") == "tests":
                tests = int(m.group("n"))
            elif tests is not None:
                out.append(Summary("node", i, tests, int(m.group("n")) > 0, []))
                tests = None
    return out


# kc's line of a component's command. The name is `<app>:<part>`, or has no colon. A number before
# the first colon is a `grep -n`'s, and no app.
KC_HEAD_RE = re.compile(r"^(?!\d+:)(?P<comp>[\w.-]+(?::[\w.-]+)*): (?P<cmd>.+?)\s{2,}"
                        r"\[\s*(?P<mark>[A-Z]+)\s*\]\s*$")
KC_FULL_RE = re.compile(r"^full output: \S*?/(?P<verb>test|lint|build|setup)-\d{8}T")


def _kc_groups(text: str, summaries: list[Summary], tests_only: bool, only: str | None
               ) -> tuple[dict[str, list[Summary]], set[str]]:
    """The runner summaries of a `kc project` output by component, and the components kc marked
    other than OK: a component's `<comp>: <command>    [  OK  ]` heads, and the `full output:
    …/<verb>-<time>.log` that ends each verb's output. `tests_only` reads an output with no
    verb line as the tests'; `only` is the component a summary before any head is."""
    lines = text.splitlines()
    groups: list[tuple[int, int, str | None]] = []   # (first line, last line, verb)
    begin = 0
    for i, ln in enumerate(lines):
        if (m := KC_FULL_RE.match(ln)):
            groups.append((begin, i, m.group("verb")))
            begin = i + 1
    groups.append((begin, len(lines) - 1, None))
    by_comp: dict[str, list[Summary]] = {}
    red: set[str] = set()
    for first, last, verb in groups:
        verb = verb or ("test" if tests_only else None)
        if verb != "test":
            continue
        comp = None
        for i in range(first, last + 1):
            if (h := KC_HEAD_RE.match(lines[i])):
                comp = h.group("comp")
                if h.group("mark") != "OK":
                    red.add(comp)
            for s in summaries:
                if s.line == i:
                    c = comp or only
                    if c:
                        by_comp.setdefault(c, []).append(s)
    return by_comp, red


def kc_test_counts(text: str, component: str | None = None) -> list[dict]:
    """The tests a `kc project test` output counted, per component: `[{"component", "tests",
    "passed"}]`, in kc's order, for the driver's gate and sweep records (D7, ruled 2026-11-16).
    `component` is the `--project` the command named, the component of a summary before any
    head; a component whose output holds no runner's count is not listed. The same reading as
    a Tool Call's Test Runs (`_kc_runs`)."""
    summaries = parse_test_summaries(text)
    if not summaries:
        return []
    by_comp, red = _kc_groups(ANSI_RE.sub("", text), summaries, True, component)
    return [{"component": c, "tests": sum(s.tests for s in items),
             "passed": c not in red and not any(s.failed for s in items)}
            for c, items in by_comp.items()]
