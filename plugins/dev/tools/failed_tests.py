#!/usr/bin/env python3
"""The tests that went red in a gate: the variables that a project's test command reads and
the lists it writes for them, and what the runs on the tree and on its base show of the
tests in those lists. Stdlib only.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from gate_commands import gate_cmd_key, is_test_cmd

# The contract with a project's own test command that has a red phase gate,
# and a red suite of the full test run, measured on its failing tests alone
# (AIWF-314): two variables the driver sets on `kc project test`, which hands
# them to the project's statement. FAILED_TESTS_ENV names the file a run that
# completes writes every test that went red in it to, one name per line, a
# test that passed on its retry included, and an empty file where none did.
# RERUN_TESTS_ENV names such a file, and the run then executes the tests in it
# alone. A project that reads neither writes no file, and its red is measured
# by full runs. A name is the project's: the driver compares it with other
# names and reads nothing in it.
FAILED_TESTS_ENV = "DEV_FAILED_TESTS"
# What a project's `follow` command has beside it (docs/project-contract.md §
# `follow`): the file for the stages of a red build that failed, a name a line.
# A build that lists no test is known by them (same_red.py).
FAILED_STAGES_ENV = "DEV_FAILED_STAGES"
RERUN_TESTS_ENV = "DEV_RERUN_TESTS"

# The contract with a project whose phase gates run a selection of its tests,
# the full suites once a slice at the full test run (`.aiworkflowrc`'s
# `[phase_gate] selection`, AIWF-318): two more variables, on a phase gate's
# `kc project test` alone. CHANGED_FILES_ENV names a file of the paths the phase
# changed, relative to the repo's root, one per line, those it deleted among
# them, or the slice's where the phase merged origin's commits (AIWF-358);
# NAMED_TESTS_ENV one of the tests its code-writers named, one per line,
# empty where they named none. What runs for them is the project's own: the
# driver reads neither a path nor a name. Never beside RERUN_TESTS_ENV. The
# gates after the full test run set the same two where `[doc_gate] selection`
# is on (AIWF-345): the paths changed since the suite's last full green, and no
# named test.
CHANGED_FILES_ENV = "DEV_CHANGED_FILES"
NAMED_TESTS_ENV = "DEV_NAMED_TESTS"

# The most failing tests a red is measured on alone; over it, full runs
# measure it. It guards against a suite broken wholesale — its database gone,
# an import that fails — whose list is hundreds of tests: repeated on one
# process they outlast the whole suite on all its workers, and the full runs
# show that one cause as well. A red a phase or a flake made is well under it:
# the reds counted in PilotApp's gate logs, slices 061 to 082, were 1 to 8
# tests each.
RERUN_TESTS_CAP = 25

# A red command's outcome on the merge base, as the measurement of a red
# phase gate records it (`RunLoop._base_run`) and its log and narration name
# it: kc's three; a red there that nothing tells from the tree's, and one that
# is not the tree's, on other tests or before a test ran (`red_on_base`); and
# four that are no measurement of the suite at all, as a red that ran no test
# is none. So `red` alone says that the tree's red is the base's too.
BASE_OUTCOME_LABELS = {"green": "GREEN", "red": "RED",
                       "nothing_ran": "nothing ran",
                       "unread": "RED, its tests not named",
                       "other_red": "RED, on other tests",
                       "no_test_ran": "RED with no test run, no measurement",
                       "not_run": "not run",
                       "unrunnable": "unrunnable (tool missing)",
                       "timeout": "timed out",
                       "oom_killed": ("cut short by a service killed for "
                                      "memory or a tool container lost")}


def failed_tests_path(log_path: Path, component: str | None) -> Path:
    """Where a `kc project test` whose output goes to `log_path` lists the
    tests that went red in it (FAILED_TESTS_ENV): beside that log, a file per
    command — `component` None for the bare one. Absolute, since the
    project's statement runs from a directory of its own."""
    log_path = Path(log_path).absolute()
    named = f"_{component}" if component else ""
    return log_path.with_name(f"{log_path.stem}{named}_failed-tests.txt")


def failed_stages_path(log_path: Path) -> Path:
    """Where the `follow` command whose output goes to `log_path` names the
    failed stages of a red build (FAILED_STAGES_ENV), beside that log. Read as
    a list of tests is (`read_failed_tests`)."""
    log_path = Path(log_path).absolute()
    return log_path.with_name(f"{log_path.stem}_failed-stages.txt")


def failed_tests_env(argv: Sequence[str], log_path: Path,
                     rerun: Path | None = None,
                     selection: dict | None = None) -> dict[str, str] | None:
    """The variables a `kc project test` whose output goes to `log_path`
    runs with, over the driver's own: FAILED_TESTS_ENV, its file removed
    first so that a list read after the run is that run's, and, where it runs
    the tests listed in `rerun` alone, RERUN_TESTS_ENV, or else, where the
    phase's gate runs a `selection` (`RunLoop._write_selection`),
    CHANGED_FILES_ENV and NAMED_TESTS_ENV. None for any other command."""
    if not is_test_cmd(argv):
        return None
    path = failed_tests_path(log_path, gate_cmd_key(argv)[0])
    path.unlink(missing_ok=True)
    env = {FAILED_TESTS_ENV: str(path)}
    if rerun is not None:
        env[RERUN_TESTS_ENV] = str(rerun)
    elif selection:
        env[CHANGED_FILES_ENV] = selection["changed"]
        env[NAMED_TESTS_ENV] = selection["named"]
    return env


def named_tests_problem(tests) -> str | None:
    """What keeps a code-writer verdict's `tests` from being the names
    NAMED_TESTS_ENV's file holds, a line each; None when nothing does."""
    if not isinstance(tests, list):
        return "it is not a list"
    if not all(isinstance(t, str) and t.strip() for t in tests):
        return "an entry is no non-empty string"
    if any("\n" in t.rstrip() for t in tests):
        return "a name holds a line break"
    return None


def read_failed_tests(path: Path) -> list[str] | None:
    """The tests a run listed at `path`, each once, in its order: a line is
    a name, whole but for trailing whitespace, and a blank line is none. None
    where the run left no file."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return None
    names = (line.rstrip() for line in text.split("\n"))
    return list(dict.fromkeys(name for name in names if name))


def red_tests(cmd: str, gate_log: Path | None, whose: str = "the gate's run"
              ) -> tuple[Path | None, list[str], str | None]:
    """What a red gate command `cmd` can be measured on: the file the gate
    run logged in `gate_log` listed its failing tests in, those tests, and
    None — or why full runs measure it instead, `whose` that run is: the
    gate's, or the sweep's."""
    key = gate_cmd_key(cmd.split())
    if key is None or key[1] != "test":
        return None, [], "it is no `kc project test`, and lists no tests"
    path = failed_tests_path(gate_log, key[0]) if gate_log else None
    names = read_failed_tests(path) if path else None
    why = None
    if names is None:
        why = f"{whose} left no {FAILED_TESTS_ENV} list"
    elif not names:
        why = f"{whose} went red with an empty {FAILED_TESTS_ENV} list"
    elif len(names) > RERUN_TESTS_CAP:
        why = (f"{len(names)} tests went red, over the cap of "
               f"{RERUN_TESTS_CAP}")
    return path, names or [], why


class TreeRun(NamedTuple):
    """What the runs of a red `kc project test` on the tree show of its tests
    (`tree_run`), for its whole run on the base to be held against
    (`red_on_base`)."""

    listed: list[str] | None = None        # the list the red run left
    named: frozenset[str] = frozenset()    # the reds its runner's summary names
    counted: frozenset[str] = frozenset()  # the components it counted tests of
    ran: bool = False     # whether the red run itself shows a test that ran
    lists: bool = False   # whether any of the runs left a list


def tree_run(cmd: str, logs: Sequence[Path | None],
             counts: Sequence[list[dict]] = (),
             named: Iterable[str] = ()) -> TreeRun:
    """What the tree's runs of `cmd` show of its tests: the red run first,
    then its second one, each logged in `logs` and with what its output
    counted in `counts` (`_test_counts`), and the tests the red run's
    summary `named` (`tests_named`). `counted` is the components the red run
    counted red tests of. A red run that counted none has its components from
    both: it may have broken before its first test, where the second did
    not."""
    component = (gate_cmd_key(cmd.split()) or (None, ""))[0]
    lists = [read_failed_tests(failed_tests_path(log, component))
             if log else None for log in logs]
    listed, named = lists[0] if lists else None, frozenset(named)
    first = [c for c in (counts[0] if counts else ()) if c["tests"]]
    counted = ([c for c in first if not c["passed"]]
               or [c for run in counts for c in run if c["tests"]])
    return TreeRun(listed, named,
                   frozenset(c["component"] for c in counted),
                   bool(listed or named or first),
                   any(names is not None for names in lists))


# A whole run's red on the base that says nothing against the tree's being
# older: the same one, or one that nothing tells apart from it (`red_on_base`).
# For a caller with something else to go by, a gate that went green again or a
# red already noted; by itself the second places nothing.
MAYBE_OLDER = ("red", "unread")


def red_on_base(tree: TreeRun, listed: list[str] | None,
                named: Iterable[str], counted: Iterable[str]) -> str:
    """What a red whole run on the base says of the tree's red, by the list
    it left, the tests its runner's summary names and the components it
    counted tests of (AIWF-340).

    `no_test_ran` is a run with no sign of a test where the tree's runs have
    one, so it measured nothing: it listed no red, and it either counted no
    test of a component whose tests the tree's count, or neither counted one
    nor left the list this project's runs leave. RecipeImportServer's golden
    suite reads a checkout beside its repo, which the base's worktree has not
    got, and exits before its first test. That red was called older than the
    phase twice, over a defect of the phase's.

    `other_red` is a red on other tests: one that went red on the tree did
    not there, by the two lists, or by the two summaries where a run left no
    list. Two whole runs go red on different tests often enough: 5 of 36 in
    PilotApp. So is one where one of the two names its reds and the other ran
    its tests and names none, a suite red on its coverage bar alone.

    `red` is the same red. `unread` is one that nothing here tells from the
    tree's: no run names a test, as in a project that lists none and whose
    runner's summary is not one the labeller reads, or the two name theirs in
    two ways, one by its list and one by its summary. The number of tests that
    failed says nothing of which. What it is taken for is the caller's
    (MAYBE_OLDER)."""
    named, counted = frozenset(named), frozenset(counted)
    if not listed and (tree.counted - counted or (
            tree.lists and listed is None and not counted)):
        return "no_test_ran"
    for ours, theirs in ((tree.listed, listed),
                         (tree.named or None, named or None)):
        if ours is not None and theirs is not None and (ours or theirs):
            return ("red" if ours and set(ours) <= set(theirs)
                    else "other_red")
    ours, theirs = tree.listed or tree.named, listed or named
    other = (not theirs and (listed is not None or counted) if ours else
             theirs or counted and not tree.ran)
    return "other_red" if other else "unread"


def rerun_reds(cmd: str, outcome: str | None, log_path: Path,
               names: list[str]) -> tuple[set[str] | None, str | None]:
    """Which of `names` went red in `cmd`'s run on them alone, logged in
    `log_path`, by the list it left; or None and why that run measured
    nothing: it did not come to a green or a red, it left no list (it broke,
    or the tree's project does not read the variables and ran the suite
    whole), or it went red on none of them, so on something its list does not
    say. A name it lists that it was not given is no part of the
    measurement."""
    if outcome not in ("green", "red"):
        return None, ("came to no result: "
                      f"{BASE_OUTCOME_LABELS.get(outcome, outcome)}")
    component = (gate_cmd_key(cmd.split()) or (None, ""))[0]
    found = read_failed_tests(failed_tests_path(log_path, component))
    if found is None:
        return None, f"left no {FAILED_TESTS_ENV} list"
    reds = set(names) & set(found)
    if outcome == "red" and not reds:
        return None, "went red on none of them"
    return reds, None
