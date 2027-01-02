#!/usr/bin/env python3
"""Whether two reds are the same one: what decides that a red had its red phase, and is the
operator's question, or is another, with a test-fixer's round and a phase of its own (red_run.py).

A red of the full test run, or of the gate before a push, is known by its suite: repo, component
and verb (`key`). A build's is not. It is one row with no component wherever none of its tests goes
red here, so that an image that did not build and a flaky test were the same red (AIWF-444). It is
known by what the build named: its failed tests, or its failed stages where it listed no test
(`red_on`). Two reds of which one at least is a build's are the same where they share one of those
(`same`). Stdlib only.
"""

from pathlib import Path

from failed_tests import failed_tests_path, read_failed_tests
from red_measurement import _ticked_some

# What a red is known by where a build's is one of two, in the order it counts.
NAMED = ("tests", "stages")


def key(row: dict) -> tuple[str, str | None, str]:
    """The suite, lint or build that a row is of."""
    return row["repo"], row["component"], row["verb"]


def red_on(row: dict) -> dict[str, list[str]] | None:
    """What a red row names as red, as a red phase and a test-fixer's round keep it (`on`): its
    `tests`, those its run and its re-run listed, or of a build those that went red again in the
    row's component here, or that it listed where none did. A build's has its `stages` too, left
    empty where it listed a test: what it is red on is then that. None for what an older plugin
    kept of a row, which has neither this nor a log."""
    if "on" in row:
        return row["on"]
    if "log" not in row:
        return None
    build, rerun = row.get("build"), row.get("rerun") or {}
    if build is None:
        listed = read_failed_tests(failed_tests_path(
            Path(row["log"]), row["component"])) if row["verb"] == "test" else None
        return {"tests": list(dict.fromkeys([*(listed or ()), *(rerun.get("reds") or ())]))}
    tests = ([test["test"] for test in rerun.get("tests") or ()] if row["component"]
             else build["tests"])
    return {"tests": list(tests),
            "stages": [] if build["tests"] else list(build.get("stages") or ())}


def _by_name(*ons: dict | None) -> bool:
    """Whether these are held against one another by what they name: one is a build's, and none is
    of an older plugin's record."""
    return None not in ons and any("stages" in on for on in ons)


def same(had: dict, row: dict) -> bool:
    """Whether `row` is the red that `had` was, a row or what a red phase or a test-fixer's round
    kept of one. Where neither is a build's, or an older plugin kept `had`, the suite says so.

    Else one shared test does, or one shared stage where neither lists a test. A build that names
    tests and one that names none are two reds: a test that failed again would be listed again. Two
    that name nothing, as of a project that names nothing, are one. Two components that both showed
    their red here are two suites, whatever their tests are called."""
    was, on = red_on(had), red_on(row)
    if not _by_name(was, on):
        return key(had) == key(row)
    if (had["repo"], had["verb"]) != (row["repo"], row["verb"]) or (
            had["component"] and row["component"] and had["component"] != row["component"]):
        return False
    for kind in NAMED:
        if on.get(kind) or was.get(kind):
            return not set(on.get(kind) or ()).isdisjoint(was.get(kind) or ())
    return key(had) == key(row)


def beside(had: list[dict], row: dict) -> str:
    """The sentence, behind a space, that goes with `row` where `had`, rows of red phases, are the
    same red: what it names that no phase was for, or that nothing says it is the same. Empty where
    the phases were for all of it, and where the suite alone made them the same."""
    on, before = red_on(row), [red_on(was) for was in had]
    if not had or not _by_name(on, *before):
        return ""
    for kind in NAMED:
        if on.get(kind):
            known = {name for was in before for name in was.get(kind) or ()}
            new = [name for name in on[kind] if name not in known]
            return f" No phase was for {_ticked_some(new)}, red beside it." if new else ""
    return " Neither build named a test or a stage, so nothing says that it is the same red."


def ran_in(row: dict) -> str | None:
    """The component whose tests a build is red on though none of them goes red here: the one that
    ran them all. None where two ran some, or where fewer ran than the build listed: then some are
    of a component nobody can tell."""
    build = row.get("build") or {}
    ran = build.get("ran") or ()
    return (ran[0]["component"] if not row["component"] and len(ran) == 1
            and ran[0]["tests"] >= len(build["tests"]) else None)
