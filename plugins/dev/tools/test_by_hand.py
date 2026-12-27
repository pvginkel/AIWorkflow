#!/usr/bin/env python3
"""Tests for by_hand — what the operator is told of the project's checks where a
push is theirs to make. Over Delivery's own world (testkit_delivery.py) and the
whole runs of testkit_slice_commits.py, in real git; no session runs, and of the
commands only those that a test pastes as the operator would.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_by_hand.py` or via pytest.
"""

import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import asks_checks  # noqa: E402
import by_hand  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
import planning_owed  # noqa: E402
from testkit_check_table import BARE, LICENCES, TWO, WAITING, edits  # noqa: E402
from testkit_delivery import SCAN, SCANNED, conf, door, entries, quiet  # noqa: E402
from testkit_git import local_commit, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_plan_loop import ScriptedLoop, make_slice  # noqa: E402
from testkit_slice import load_state  # noqa: E402
from testkit_slice_commits import world, writes  # noqa: E402

HOLD = "## Push holds\n\n- ../Deploy — its cluster is down"
PUSH = "Push Deploy by hand when its hold lifts"
NONE = ("**Before you push.** Nothing has read these commits for what must not "
        "go out: the project names no check ")
SOME = "**Before you push.** The project's checks have not read these commits"
NO_TABLE = conf(app=(), deploy=(), lease=False, table=False)


def held(d):
    """The one action on the held repo."""
    [entry] = entries(d, PUSH)
    return entry


def read(entry):
    """The entry's text as the operator reads it."""
    return "\n".join((entry.get("restated") or entry)["body"])


def lines(text):
    """The checks in it, as they are to be pasted."""
    return [line for line in text.splitlines() if line.startswith("sh -c ")]


def pasted(text):
    """What the lines of the checks print, in the operator's own shell."""
    code = text.split("```sh\n")[1].split("\n```")[0]
    return subprocess.run(["bash", "-c", code], capture_output=True, text=True,
                          cwd="/").stdout.splitlines()


# -- the paragraph -------------------------------------------------------------

def test_the_lines_run_each_check_as_the_driver_would():
    """From the repo's root, over what the push carries, each in a shell of its
    own. Any that does not exit 0 leaves the last line out."""
    seen = ("""test "$PWD" = "$DEV_PUSH_REPO" && test -d "$DEV_DELIVERY_DIR" """
            """&& git log --format='%s' "$DEV_PUSH_RANGE" && """
            """echo "$DEV_PUSH_BRANCH $DEV_PUSH_COMMIT" && """
            """basename "$DEV_PROJECT_ROOT"; exit 0""")
    finds = 'git log -p "$DEV_PUSH_RANGE" | grep -q live && exit 1; exit 0'
    with door(ahead=("App",)) as d:
        root = d.deploy.rename(d.deploy.with_name("The Deploy"))
        tip = local_commit(root, "chart/keys.yaml")
        said = by_hand.told(root, d.app, [seen, finds], None)
        assert said.startswith(SOME) and str(root) in said
        assert pasted(said) == ["local: chart/keys.yaml", f"main {tip}", "App",
                                "clear"]
        (root / "chart/keys.yaml").write_text("live\n")
        sh(root, "commit", "-qam", "the key")
        assert "clear" not in pasted(said)


def test_a_project_with_no_check_for_the_repo_is_said_to_have_none():
    with door(NO_TABLE) as d:
        assert by_hand.at_planning(d.app, d.deploy) == f"{NONE}before a push."
        (d.app / ".aiworkflowrc").write_text(conf(app=("before",)))
        assert by_hand.at_planning(d.app, d.deploy) == (
            f"{NONE}for a push of Deploy (`[delivery]` has an entry for it that "
            "names no `before`).")
        assert by_hand.at_planning(d.app, d.app).startswith(SOME)
        (d.app / ".aiworkflowrc").write_text("[delivery\n")
        assert by_hand.at_planning(d.app, d.app) == ""


# -- a repo that the plan holds ------------------------------------------------

def test_a_held_repos_action_names_the_checks_that_have_not_read_it():
    """The project scans, and the action sent the operator to push what nothing
    had read, with no word of it."""
    for config, opens, cmds in ((SCANNED, SOME, [f"sh -c {SCAN} &&"]),
                                (NO_TABLE, NONE, [])):
        with door(config, plan=HOLD) as d:
            assert d.deliver() is False and not d.out(d.deploy)
            if config is NO_TABLE:      # its session pushes, and hands back
                sh(d.app, "push", "-q", "origin", "main")
                quiet(lambda d=d: d.r._assert_pushed("s", Path("v.json")))
            text = read(held(d))
            assert opens in text and lines(text) == cmds
            assert not asks_checks._markdown_problems(text, "the text")


def seeded(d, home=None):
    """The hold's action as planning enters it."""
    loop = ScriptedLoop(d.slice_dir, [])
    loop.repo_root = home or d.app
    close_out_edits.seed_action(d.slice_dir, **loop._push_action(
        "Deploy", [("../Deploy", "its cluster is down")], []))
    return held(d)


def test_the_action_that_planning_seeds_names_them_too():
    with door(SCANNED, plan=HOLD) as d:
        assert lines(read(seeded(d))) == [f"sh -c {SCAN} &&"]
    with tempfile.TemporaryDirectory() as tmp:      # no file, no word of any
        loop = ScriptedLoop(make_slice(tmp), [])
        loop.repo_root = Path(tmp)
        for target in ("../Deploy", "github:acme/Widget", "github:no"):
            assert by_hand.LEAD not in loop._push_action(
                "Deploy", [(target, "why")], [])["body"]


def test_the_run_brings_the_seeded_checks_to_its_own():
    """The plan was written by the table as it was then, and the run's can have a
    check more. They stand once in what the operator reads, which is the text
    that the wrap-up put in the entry's place where it did."""
    for now, cmds in ((TWO.replace('path = "../Deploy"\nbefore = ["scan"]',
                                   'path = "../Deploy"\nbefore = ["scan", '
                                   f'"{LICENCES}"]'),
                       [f"sh -c {SCAN} &&", f"sh -c {LICENCES} &&"]),
                      (SCANNED + "# a comment\n", [f"sh -c {SCAN} &&"])):
        for told_anew in (None, "kept", "reworded", "dropped"):
            with door(SCANNED, plan=HOLD) as d:
                eid, was = seeded(d)["id"], read(held(d))
                if told_anew:
                    close_out_wrap_up.restate_entry(
                        d.slice_dir, eid, "wrap-up", "Push Deploy, by hand",
                        {"kept": was, "dropped": "Its cluster is down.",
                         "reworded": was.replace(by_hand.LEAD, "First:")}[
                             told_anew] + "\n\nThen say so.")
                edits(d.app, now)
                d.again()
                assert d.deliver() is False and not d.out(d.deploy)
                entry = held(d)
                text = read(entry)
                assert lines(text) == cmds, (told_anew, text)
                assert text.count("DEV_PUSH_RANGE=") == 1
                assert ("Then say so." in text) is bool(told_anew)
                assert ("its cluster is down" in text) is (
                    told_anew != "dropped")
                assert "held as planned" in json.dumps(entry["notes"])


def test_a_later_phases_table_is_in_the_action_too():
    """The action was entered once, by the first delivery. A finding's phase
    adds a check, and the next one has it."""
    with door(SCANNED, plan=HOLD) as d:
        assert d.deliver() is False
        assert lines(read(held(d))) == [f"sh -c {SCAN} &&"]
        notes = len(held(d)["notes"])
        d.r._report_hold(d.deploy, "its cluster is down")
        assert len(held(d)["notes"]) == notes, "nothing changed"
        edits(d.app, SCANNED.replace(
            f'"../Deploy"\nbefore = ["{SCAN}"]',
            f'"../Deploy"\nbefore = ["{LICENCES}"]'))
        d.again()
        assert d.deliver() is False
        # what the slice took off its own pushes stands beside it
        assert lines(read(held(d))) == [f"sh -c {SCAN} &&",
                                        f"sh -c {LICENCES} &&"]
        close_out_edits.strike_entry(d.slice_dir, held(d)["id"], "pushed by hand")
        was = held(d)
        edits(d.app, BARE)
        d.r._report_hold(d.deploy, "its cluster is down")
        assert held(d) == was, "a settled one is left be"


# -- a commit that the run cannot push -----------------------------------------

def test_a_commit_the_run_cannot_push_goes_out_by_hand_with_its_checks_named():
    others = f'others = ["{SCAN}"]'
    for table, opens, cmds in (
            (others, SOME, [f"sh -c {SCAN} &&"]),
            ("", f"{NONE}for a push of Lib (`[delivery]` has no entry for it "
                 "and names no `others`).", [])):
        with world(origins=False, app=("before", "follow")) as (
                run, repo, lib, slice_dir):
            config = repo / ".aiworkflowrc"
            config.write_text(config.read_text().replace(
                "[delivery]", f"[delivery]\n{table}"))
            sh(repo, "commit", "-qam", "the table")
            sh(repo, "push", "-q", "origin", "main")
            r, code = run([writes(repo, lib), V["review_signoff"],
                           V["test_clean"]])
            assert code == 0 and not r.script
            assert str(lib) not in load_state(slice_dir)["bases"]
            [action] = [e for e in close_out_store._read_store(slice_dir)["entries"]
                        if e["headline"].startswith("Take P1's commit ")]
            text = read(action)
            assert opens in text and lines(text) == cmds


def test_what_another_slice_left_there_has_its_checks_named_with_it():
    """The push takes it along. A file of theirs that does not read holds no
    push of the run's there, and stops nothing."""
    with door(SCANNED) as d:
        lib = d.deploy.rename(d.deploy.with_name("Lib"))
        del d.r.state["bases"][str(d.deploy)]
        (lib / WAITING).write_text(json.dumps({
            "073_before 2026-12-01": {"commits": ["0" * 40],
                                      "checks": [LICENCES]}}))
        assert lines(by_hand.in_run(d.r, lib)) == [f"sh -c {LICENCES} &&"]
        (lib / WAITING).write_text("[")
        assert by_hand.in_run(d.r, lib).startswith(NONE)
        assert str(lib) not in d.r.state["bases"]


def test_the_module_reaches_the_driver_through_the_loop_alone():
    """run_loop runs as `__main__` (loop_errors.py says why)."""
    tree = ast.parse((TOOLS / "by_hand.py").read_text())
    imported = {name for n in ast.walk(tree)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module] if isinstance(n, ast.ImportFrom)
                             else [])}
    assert imported == {"check_table", "close_out_edits", "close_out_entry",
                        "close_out_store", "close_out_text", "close_out_wrap_up", "delivery_record",
                        "pathlib", "project_config", "shlex"}
    assert planning_owed.by_hand is by_hand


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
