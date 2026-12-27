"""Tests for delivery_checks.py: the project's checks before a push, the range they read, a commit
that somebody took off origin, and what an answer let out.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_checks.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import delivery_checks  # noqa: E402
import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
import testkit_delivery  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    SCANNED,
    conf,
    door,
    entries,
    logged,
    rewrites_the_table,
    told_of,
)
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_git import commit_file, local_commit, pushed, sh  # noqa: E402
from testkit_slice import flat  # noqa: E402


def force(clone, sha):
    sh(clone, "push", "-q", "--force", "origin", f"{sha}:refs/heads/main")


def drops(d, bad):
    """Somebody takes `bad` off Deploy's origin again."""
    return lambda *_: force(d.deploy_far, f"{bad}^") or 0


def drops_and_goes_on(d, bad):
    def does(*_):
        sh(d.deploy_far, "reset", "-q", "--hard", f"{bad}^")
        commit_file(d.deploy_far, "on.yaml", "on\n", "origin goes on")
        force(d.deploy_far, "HEAD")
        return 0
    return does


def deletes(d, bad):
    bare = sh(d.deploy, "remote", "get-url", "origin")
    return lambda *_: sh(bare, "update-ref", "-d", "refs/heads/main") and 0 or 0


def test_what_somebody_took_off_origin_is_never_put_back():
    """Another slice's commit, which the base stands on. The checks had read
    what the slice puts on top, and the push took both: a credential that its
    author had taken off origin was back there, with exit 0 (L7 of the last
    review). That a check knows nothing of it is no licence."""
    for does, checked, says in (
            (drops, ("before",), "elsewhere: credential.yaml"),
            (drops, (), "elsewhere: credential.yaml"),
            (drops_and_goes_on, ("before",), "elsewhere: credential.yaml"),
            (deletes, ("before",), "origin has no main")):
        with door(conf(deploy=(*checked, "follow"))) as d:
            bad = pushed(d.deploy_far, "credential.yaml", "x\n")
            d.r.commands[FOLLOW] = [does(d, bad)]
            bail = d.stops("blocked", question=False)
            assert says in bail.details, bail.details
            assert [Path(row["repo"]).name for row in d.rows] == ["App"]
            there = sh(d.deploy_far, "ls-remote", "origin", "refs/heads/main")
            assert bad not in there
            if does is deletes:
                force(d.deploy_far, bad)
            else:       # off the base too, and the rest goes out
                sh(d.deploy, "fetch", "-q")
                mine = sh(d.deploy, "log", "-1", "--format=%H",
                          "--grep=local: src/slice.py")
                sh(d.deploy, "reset", "-q", "--hard", "origin/main")
                sh(d.deploy, "cherry-pick", mine)
            d.again()
            assert d.deliver() is False and d.out(d.deploy)
            assert does is deletes or "credential" not in sh(
                d.deploy, "log", "--format=%s", "origin/main")


def test_a_repo_that_is_out_already_is_not_pushed_again_over_a_rewind():
    """Somebody took the slice's own commit off again."""
    with door(plan="## Push order\n\n- ../Deploy\n- app") as d:
        def takes(*_):
            force(d.deploy_far, d.start[d.deploy])
            return 0
        d.r.commands[FOLLOW] = [0, takes]
        bail = d.stops("blocked", question=False)
        assert "local: src/slice.py" in bail.details
        assert sh(d.deploy_far, "ls-remote", "origin",
                  "refs/heads/main").split()[0] == d.start[d.deploy]


def test_what_was_rebased_on_origin_is_not_taken_off_it():
    """Its commits stand there under other shas, and the base's go out."""
    with door(ahead=("App",)) as d:
        was = pushed(d.deploy_far, "one.yaml", "x\n")
        sh(d.deploy, "pull", "-q", "origin", "main")
        local_commit(d.deploy, "src/slice.py")

        def rebases(*_):
            sh(d.deploy_far, "reset", "-q", "--hard", f"{was}^")
            commit_file(d.deploy_far, "under.yaml", "x\n", "under it")
            sh(d.deploy_far, "cherry-pick", was)
            force(d.deploy_far, "HEAD")
            return 0
        d.r.commands[FOLLOW] = [rebases]
        assert d.deliver() is False and d.out(d.deploy)
        assert sh(d.deploy, "log", "--format=%s", "origin/main").count(
            "elsewhere: one.yaml") == 1


def test_a_push_goes_out_over_the_very_range_that_was_read():
    """Whatever moved between: here origin's end, by a commit that the base
    has none of."""
    read = []

    def scan(loop, env, log):
        read.append(env["DEV_PUSH_RANGE"])
        return 0
    with door(conf(deploy=("before", "follow"))) as d:
        d.r.commands[SCAN] = [scan] * 9
        d.r.commands[FOLLOW] = [lambda *_: pushed(
            d.deploy_far, "pins.yaml", "dev-7\n") and 0 or 0]
        assert d.deliver() is False
        [row] = [row for row in d.rows if row["repo"] == str(d.deploy)]
        assert f"{row['from']}..{row['commit']}" in read


def test_a_commit_made_while_the_checks_run_is_gated_and_checked_first():
    """A shared repo with no lease: another session commits there."""
    with door(conf(app=("before", "follow"), lease=False), ahead=("App",)
              ) as d:
        d.r.commands[SCAN] = [
            lambda *_: local_commit(d.app, "src/theirs.py") and 0]
        assert d.deliver() is False
        assert d.r.did[:4] == ["gate App", "gate Deploy", f"{SCAN} App",
                               "gate App"]
        ranges = [env["DEV_PUSH_RANGE"].split("..")[1]
                  for cmd, _, env in d.r.command_calls if cmd == SCAN]
        assert len(set(ranges)) == 2 and ranges[-1] == d.head(d.app)
        assert [row["commit"] for row in d.rows] == [d.head(d.app)]


# -- the project's checks ------------------------------------------------------

def test_a_check_that_fails_holds_the_push_until_it_passes():
    config = conf(app=("before", "follow"))
    with door(config) as d:
        d.r.commands[SCAN] = [1]
        bail = d.stops("delivery_hold")
        assert "Nothing" in bail.asks[0]["body"] and f"> {SCAN}: its output" \
            in bail.asks[0]["body"]
        assert not d.rows and not d.out(d.app)
        saved = json.loads((d.slice_dir / "bailout.json").read_text())
        assert Path(saved["document"]).is_file()
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert r.did.count(f"{SCAN} App") == 1


def test_a_repo_the_table_has_no_entry_for_is_checked_too_or_said_not_to_be():
    """It went out unread, and no line said so (review of P1)."""
    others = conf(app=("before", "follow"), deploy=()).replace(
        "[delivery]\n", f'[delivery]\nothers = ["{SCAN} the others"]\n')
    with door(others) as d:
        d.r.commands[f"{SCAN} the others"] = [1, 0]
        [ask] = d.stops("delivery_hold").asks
        assert "Deploy" in ask["headline"] and not d.out(d.deploy)
        r = d.again(commands={f"{SCAN} the others": [0]})
        assert d.deliver() is False and d.out(d.deploy)
        assert f"{SCAN} the others App" not in r.did
        assert "NO CHECK" not in delivery_told.told(r)
    with door(conf(app=("before", "follow"), deploy=())) as d:
        assert d.deliver() is False and d.out(d.deploy)
        said = "NO CHECK of the project's read what it carried"
        assert said in told_of(d, d.deploy)[0]
        assert said not in told_of(d, d.app)[0]
        assert f"no check of the project's reads {d.deploy}'s push" in (
            d.slice_dir / "log.txt").read_text()
        assert list(delivery_checks.unread(d.r, [d.app, d.deploy])) == [d.deploy]


def test_a_check_a_slice_took_off_the_table_still_runs_before_its_push():
    """The driver reads the file off the tree as it starts, so an edit there
    took the scan off an entry with nobody asked (review of P1)."""
    for edited in (conf(deploy=("before", "follow")),       # one entry's
                   conf(app=("before", "follow")),          # a sibling's
                   conf(),                                  # both
                   conf(table=False)):                      # the table
        for commit in (True, False):
            with door(SCANNED) as d:
                r = rewrites_the_table(d, edited, commit)
                r.commands[SCAN] = [1]
                d.stops("delivery_hold")
                assert not d.out(d.app) and not d.out(d.deploy), edited


def test_a_repos_new_entry_does_not_take_the_others_checks_off_it():
    with door(conf(app=("before", "follow"), deploy=()).replace(
            "[delivery]\n", f'[delivery]\nothers = ["{SCAN} the others"]\n')
            ) as d:
        r = rewrites_the_table(d, conf(app=("before", "follow")))
        r.commands[f"{SCAN} the others"] = [1]
        [ask] = d.stops("delivery_hold").asks
        assert "Deploy" in ask["headline"] and not d.out(d.deploy)


def test_the_checks_of_the_slices_start_hold_once_origin_has_its_table():
    """App's push takes the edited table to origin before Deploy goes out."""
    with door(SCANNED) as d:
        r = rewrites_the_table(d, conf())
        r.commands[SCAN] = [0, 0, 1]        # App's, Deploy's; App has followed
        r.gate_at = {5: lambda loop: local_commit(d.deploy, "src/more.py")}
        d.stops("delivery_hold")
        assert d.out(d.app) and not d.out(d.deploy)
        r = d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")
        assert not d.out(d.deploy)
        d.again()
        assert d.deliver() is False and d.out(d.deploy)


def test_a_check_the_slice_adds_runs_beside_the_ones_it_found():
    other = SCANNED.replace(f'["{SCAN}"]', '["scan --all"]')
    with door(SCANNED) as d:
        r = rewrites_the_table(d, other)
        assert d.deliver() is False
        assert r.did.index(f"{SCAN} App") < r.did.index("scan --all App")
        assert f"{SCAN} Deploy" in r.did and "scan --all Deploy" in r.did
    # the project's first table: nothing stood there before it
    with door(conf(table=False)) as d:
        r = rewrites_the_table(d, SCANNED)
        r.commands[SCAN] = [1]
        d.stops("delivery_hold")


def test_the_stop_on_a_check_no_longer_in_the_file_says_so():
    said = "This check is no longer in `.aiworkflowrc`"
    with door(SCANNED, commands={SCAN: [1]}) as d:
        [ask] = d.stops("delivery_hold").asks
        assert said not in ask["body"]
        r = rewrites_the_table(d, conf())
        r.commands[SCAN] = [1]
        [ask] = d.stops("delivery_hold").asks
        assert said in ask["body"]
        assert "takes it from, this tree or origin" in flat(ask["body"])


def test_with_no_phase_in_the_primary_repo_the_table_is_the_one_origin_had():
    """A doc-writer's or a test-fixer's edit is the slice's too."""
    with door(SCANNED) as d:
        d.r.state["phases"]["1"]["landed"] = {
            "root": str(d.deploy), "base": d.start[d.deploy],
            "head": d.head(d.deploy)}
        r = rewrites_the_table(d, conf())
        r.commands[SCAN] = [0, 0]
        assert d.deliver() is False
        assert r.did.count(f"{SCAN} App") == r.did.count(f"{SCAN} Deploy") == 1
        assert d.r.state["delivery"]["table_at"] == d.start[d.app]
        # origin has the edited table by now
        local_commit(d.deploy, "src/later.py")
        d.r._save_state()
        d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")


def test_a_table_that_never_read_before_the_slice_is_none_and_that_is_said():
    """Nobody can mend a commit that is out, so a stop on one was for good."""
    with door("[delivery") as d:
        d.r.project_dirs = {PROJECT: d.app}
        r = rewrites_the_table(d, conf(app=("before", "follow")))
        assert d.deliver() is False and d.out(d.app)
        assert r.did.count(f"{SCAN} App") == 1
        [said] = [line for line in (d.slice_dir / "log.txt").read_text()
                  .splitlines() if "is not valid TOML" in line
                  and "[delivery]" in line]
        assert "taken for none" in said


def test_a_hit_that_is_nothing_is_accepted_by_the_operators_answer_alone():
    """The document said that what was found has to come out of its commit,
    whatever it was. Who clears a hit that is none is the operator, and the
    check itself reads it: the driver passes none over (review of P1)."""
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [1]
        [ask] = d.stops("delivery_hold").asks
        assert [o["label"] for o in ask["options"]] == [
            "Clear it", "Accept it", "Stop the slice"]
        assert ask["recommend"] == "Clear it"
        body = flat(ask["body"])
        assert "a later commit leaves it in the history" in body
        assert "Where it is nothing that has to stay back, accept it" in body
        assert "runs again and reads this answer" in ask["options"][1]["line"]
        # whatever was answered, the check has the last word
        r = d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")
        assert r.did.count(f"{SCAN} App") == 1 and not d.rows


def test_a_check_that_holds_a_later_push_does_not_say_nothing_went_out():
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [0, 1]
        d.r.commands[FOLLOW] = [
            lambda *_: local_commit(d.app, "src/later.py") and 0]
        body = d.stops("delivery_hold").asks[0]["body"]
        assert "Nothing of the slice has gone out" not in body
        assert "before is on origin, and these commits are not" in body


def test_a_check_past_its_cap_holds_the_push_too():
    with door(conf(app=("before", "follow"))) as d:
        d.r.commands[SCAN] = [None]
        assert "no exit within the driver's cap" in \
            d.stops("delivery_hold").details


def test_every_check_runs_in_order_and_any_exit_but_0_holds_the_push():
    """A crash of the check and a command that is not there among them: what
    it would have found is not known."""
    config = conf(app=("before", "follow")).replace(
        f'["{SCAN}"]', f'["{SCAN}", "licences"]')
    with door(config, ahead=("App",)) as d:
        d.r.commands["licences"] = [2]
        d.stops("delivery_hold")
        assert [cmd for cmd, *_ in d.r.command_calls] == [SCAN, "licences"]
        for code in (127, -9):
            d.again(commands={"licences": [code]})
            d.stops("delivery_hold")
            assert not d.rows and not d.out(d.app)
        d.again()
        assert d.deliver() is False and d.out(d.app)


def test_the_next_repo_is_gated_and_checked_as_the_first_ones_build_left_it():
    """A green PilotApp build pins its images in PilotDeploy: what was gated
    and checked there before the first push is not what goes out."""
    def pins(loop, d):
        pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        return 0

    # a check that passed on the range before finds something in this one
    with door(conf(deploy=("before", "follow"))) as d:
        d.r.commands.update({FOLLOW: [lambda loop, *_: pins(loop, d)],
                             SCAN: [0, 1]})
        d.stops("delivery_hold")
        assert d.out(d.app) and not d.out(d.deploy)
        first, second = [env["DEV_PUSH_RANGE"] for cmd, _, env
                         in d.r.command_calls if cmd == SCAN]
        assert first != second

    # and a lint that was green there before is red, which no fixer takes
    with door() as d:
        def breaks_the_lint(loop, *_):
            loop.gate_cmd = "kc project lint --project app"
            loop.delivery_gates[:] = [True, False]
            return pins(loop, d)
        d.r.commands[FOLLOW] = [breaks_the_lint]
        assert d.deliver() is True
        assert d.out(d.app) and not d.out(d.deploy)
        assert d.rounds[-1]["outcome"] == "back" and not d.r.devlock.held
        [rec] = d.r.state["red_phases"].values()
        assert (rec["target"], rec["rows"][0]["verb"]) == ("../Deploy", "lint")


def test_a_check_stands_on_its_range_and_runs_again_on_another():
    """No commit goes out unread: origin's rebase, and a fix after it, make
    another range."""
    with door(conf(app=("before", "follow"), deploy=("before", "follow"))
              ) as d:
        d.r.gate_at = {3: lambda loop: pushed(
            d.app_far, "src/theirs.py", "x = 1\n")}
        assert d.deliver() is False
        ranges = [(cwd.name, env["DEV_PUSH_RANGE"])
                  for cmd, cwd, env in d.r.command_calls if cmd == SCAN]
        assert [name for name, _ in ranges] == ["App", "Deploy", "App"]
        assert ranges[0][1] != ranges[2][1]
        assert ranges[2][1].endswith(f"..{d.head(d.app)}")


def test_a_byte_that_is_no_text_in_a_checks_output_ends_no_run():
    """The driver quotes that output and looks for an answer in it: an error
    there would come back at each resume, in place of the question."""
    def prints(code):
        return lambda loop, env, log: log.write_bytes(b"\xff found\n") * 0 + code
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [prints(1)]
        [ask] = d.stops("delivery_hold").asks
        assert "found" in ask["body"]
        d.again(commands={SCAN: [prints(0)]})
        assert d.deliver() is False and d.out(d.app)


NO_ENTRY = "`[delivery]` has no entry for it and names no `others`"
NO_BEFORE = "`[delivery]` has an entry for it that names no `before`"


def test_a_repo_that_goes_out_unread_is_named_each_round_whoever_pushes_it():
    """The log's line and the dispatch's were written of the driver's own push
    alone (review of the driver's fixes)."""
    by_hand = "## Push order\n\n- by hand — the stage's first deploy"
    for config, plan in ((conf(app=("before",), deploy=()), ""),
                         (conf(app=("before", "follow"), deploy=()), by_hand),
                         (conf(app=("before", "follow"), deploy=()), "")):
        with door(config, plan=plan) as d:
            for n in (1, 2):
                assert d.deliver() is False
                lines = logged(d, "no check of the project's reads")
                assert len(lines) == n and all(
                    f"{d.deploy}'s push: {NO_ENTRY}" in ln for ln in lines)
                [told] = [ln for ln in delivery_told.told(d.r).splitlines()
                          if "NO CHECK of the project's read" in ln]
                assert str(d.deploy) in told and NO_ENTRY in told
                delivery_rounds.tested(d.r)
                local_commit(d.deploy, f"src/more{n}.py")


def test_an_entry_that_names_no_check_is_named_beside_those_that_do():
    """It may mean that its repo needs none, and nobody can tell that from one
    that was forgotten."""
    others = conf(app=("follow",), deploy=("follow",)).replace(
        "[delivery]\n", f'[delivery]\nbefore = ["{SCAN}"]\n'
        f'others = ["{SCAN} the others"]\n')
    for config in (conf(app=("before", "follow")), others):
        with door(config) as d:
            assert d.deliver() is False and d.out(d.deploy)
            assert f"read what it carried: {NO_BEFORE}" in told_of(
                d, d.deploy)[0]
            assert NO_BEFORE in logged(d, f"reads {d.deploy}'s push")[0]
            assert delivery_checks.unread(d.r, [d.app, d.deploy]) == {
                d.deploy: NO_BEFORE}


def test_a_dry_run_names_the_primary_repo_too_where_the_docs_go_out_unread():
    for app, why in (((), NO_ENTRY), (("follow",), NO_BEFORE)):
        with door(conf(app=app, deploy=("before", "follow"))) as d:
            assert delivery_checks.unread(d.r, [d.deploy]) == {d.app: why}
    with door(conf(app=(), deploy=("before",), push=False)) as d:
        assert delivery_checks.unread(d.r, [d.deploy]) == {}, "nothing goes out"


# -- what an answer let out ------------------------------------------------------

def test_a_hit_that_an_answer_let_out_is_entered_for_the_operator():
    """Nobody but the check reads the answer, which may not be theirs."""
    def passes(*lines):
        def says(loop, env, log_path):
            Path(log_path).write_text("".join(f"{ln}\n" for ln in lines))
            return 0
        return says
    one, two = "ACCEPTED a1 in src/a.py: `Accept it`", "ACCEPTED b2: yes"
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [passes("2 commits read", one)]
        assert d.deliver() is False
        [entry] = entries(d, "went out on an answer")
        assert f"> {one}" in entry["body"]
        assert not any("2 commits read" in ln for ln in entry["body"])
        assert close_out_routes.route(entry)[0] == "operator:risk"
        # the same hit in the next range is no news, another one is
        delivery_rounds.tested(d.r)
        d.merges("2", d.app)
        d.r.commands[SCAN] = [passes(one, two)]
        assert d.deliver() is False
        _, entry = entries(d, "went out on an answer")
        assert f"> {two}" in entry["body"] and f"> {one}" not in entry["body"]
        # killed behind the entry, before the record of its lines
        del d.r.state["delivery"]["let_through"]
        d.r.commands[SCAN] = [passes(two)]
        d.merges("3", d.app, "src/more.py")
        assert d.deliver() is False
        assert len(entries(d, "went out on an answer")) == 2


def test_a_hit_that_two_repos_checks_print_alike_is_entered_for_each():
    hit = "ACCEPTED src/slice.py: `Accept it`"
    with door(SCANNED) as d:
        d.r.commands[SCAN] = [testkit_delivery.says(0, hit)] * 2
        assert d.deliver() is False and d.out(d.deploy)
        assert [next(name for name in ("App", "Deploy")
                     if f"before {name}'s push" in e["headline"])
                for e in entries(d, "went out on an answer")] == [
            "App", "Deploy"]


def test_a_stop_behind_a_check_loses_no_hit_that_an_answer_let_out():
    """It fell between the check's record and the entry."""
    def dies(*args):
        raise KeyboardInterrupt
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [testkit_delivery.says(0, "ACCEPTED a1: `Accept it`")]
        with patched(delivery_checks, _let_out=dies), \
                contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert not entries(d, "went out on an answer")
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert f"{SCAN} App" not in r.did, "it stands on its range"
        assert len(entries(d, "went out on an answer")) == 1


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
