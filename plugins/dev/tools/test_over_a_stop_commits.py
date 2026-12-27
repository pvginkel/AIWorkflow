"""Tests for over_a_stop.py: what a person committed, rewrote or checked out in the run's repos
while it stood stopped, in a round of a test-fixer's above all. Git is real.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_over_a_stop_commits.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import testkit_delivery  # noqa: E402
from testkit_delivery import entries, fixer, prompts  # noqa: E402
from testkit_fixes_delivery import APP, cut_short, fix, fixing  # noqa: E402
from testkit_git import local_commit, real_log, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_over_a_stop import (  # noqa: E402
    AS_LEFT,
    SUITE,
    at_work,
    commits_all,
    cut,
    gone,
    is_aside_alone,
    rest,
    resumed,
    stopped_at,
    the_run,
)
from testkit_slice import load_state, put_asides, reported  # noqa: E402


def test_a_commit_over_a_stop_in_a_test_fixers_round_is_no_part_of_it():
    """Its session had committed nothing as it was stopped. The round was taken
    back from where it began, and the commit with it, also one that amended what
    stood there. One made on top of the session's own cannot stay without that,
    and has a branch."""
    for at, begun, amends in (
            ("sweep", False, False), ("delivery", False, False),
            ("sweep", False, True), ("sweep", True, False)):
        with the_run() as d:
            def tries(loop, d=d):
                commits_all(d.app, "src/a_try.py")(loop)

            assert stopped_at(d, at, [at_work(
                "test-fixer", *([tries] if begun else []))]) == 130
            if amends:
                (d.app / "src" / "slice.py").write_text("amended by hand\n")
                sh(d.app, "commit", "-qa", "--amend", "-m", "amended")
            else:
                local_commit(d.app, "src/by_hand.py")
            sha = d.head(d.app)

            def hands_back(loop, d=d, begun=begun):
                if not begun:
                    tries(loop)
                mine = sh(d.app, "log", "--format=%H", "--grep=^session:")
                (d.slice_dir / "test_fixer_result_r1.json").write_text(
                    json.dumps({"outcome": "issues", "placed": "unplaced",
                                "summary": "measured",
                                "commits": reported(d.app, mine)}))

            assert resumed(
                d, [fixer("issues", "unplaced", hands_back), *rest(at)],
                **({"sweep_reds": {SUITE}} if at == "sweep" else {})
            ) == 0 and not d.r.script
            assert real_log(d.app, "origin/main") == [
                *(["amended"] if amends else
                  [*([] if begun else ["local: src/by_hand.py"]),
                   "local: src/slice.py"]), "init"]
            assert [c["sha"] for row in put_asides(d.slice_dir)[0]
                    for c in row["commits"]] == ([sha] if begun else [])


def amended_below(root, *words, path="src/slice.py"):
    """The slice's commit in `root`, the first over origin's, with another text
    at `path`, and what stood on it on top again, as an interactive rebase leaves
    it."""
    first, *on_top = sh(root, "rev-list", "--reverse", "origin/main..HEAD").split()
    on = sh(root, "rev-parse", "--abbrev-ref", "HEAD")
    sh(root, "checkout", "-q", "--detach", first)
    (root / path).write_text("taken out by hand\n")
    sh(root, "commit", "-qa", "--amend", *(words or ["--no-edit"]))
    for sha in on_top:
        sh(root, "cherry-pick", sha)
    sh(root, "checkout", "-q", "-B", on)


def hands_back(d, outcome="issues"):
    """The test-fixer, taken up again: its attempt is its own by the sha that the
    rewrite gave it."""
    def effect(loop):
        mine = sh(d.app, "log", "--format=%H", "--grep=^session:")
        [verdict] = d.slice_dir.glob("test_fixer_result_r*.json")
        verdict.write_text(json.dumps({
            "outcome": outcome, "placed": "unplaced", "summary": "measured",
            "commits": reported(d.app, mine)}))
        loop.sweep_reds.clear()
    return fixer(outcome, "unplaced", effect)


def test_a_test_fixers_round_puts_back_no_history_that_was_rewritten():
    """It was taken back to where it had begun, and the text that somebody had
    taken out of the slice's commit went out: behind a commit of the session's, or
    after a kill, with one or without."""
    for at, killed, tried in (
            ("sweep", False, True), ("sweep", True, True),
            ("sweep", True, False), ("delivery", False, True),
            ("delivery", True, True)):
        with the_run() as d:
            assert stopped_at(d, at, [at_work("test-fixer", *(
                [commits_all(d.app, "src/a_try.py")] if tried else []),
                killed=killed)]) == 130
            amended_below(d.app)
            assert resumed(d, [hands_back(d), *rest(at)], **(
                {"sweep_reds": {SUITE}} if at == "sweep" else {})) == 0, (
                at, killed, tried)
            assert real_log(d.app, "origin/main") == ["local: src/slice.py",
                                                      "init"]
            assert sh(d.app, "show", "origin/main:src/slice.py") \
                == "taken out by hand"
            assert put_asides(d.slice_dir) == ([], [])


def test_a_round_whose_beginning_nobody_can_find_stops_the_run():
    """Another author's date and other words: which commit it is by now is the
    operator's to say. What the last driver took down stands until then."""
    with the_run() as d:
        assert stopped_at(d, "sweep", [at_work(
            "test-fixer", commits_all(d.app, "src/a_try.py"),
            lambda loop: sh(d.app, "commit", "-q", "--amend", "--no-edit",
                            "--date", "2002-01-01T00:00:00Z"))]) == 130
        stood = load_state(d.slice_dir)["stood"]
        amended_below(d.app, "-m", "in other words", "--date",
                      "2001-01-01T00:00:00Z")
        for _ in range(2):
            assert resumed(d, sweep_reds={SUITE}) == 3
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "blocked"
            assert "`head_before`" in bail["details"]
            state = load_state(d.slice_dir)
            assert state["stood"] == stood
        state["base_dispatches"][-1]["head_before"] = d.head(d.app, "main~1")
        (d.slice_dir / "state.json").write_text(json.dumps(state))
        assert resumed(d, [hands_back(d), *rest("sweep")],
                       sweep_reds={SUITE}) == 0 and not d.r.script
        assert real_log(d.app, "origin/main") == ["in other words", "init"]


def test_a_branch_somebody_checked_out_over_a_stop_stays_theirs():
    """The run's own is checked out again. The test-fixer committed on theirs,
    and Delivery's gate ran on it in place of what goes out."""
    for at in ("sweep", "delivery"):
        with the_run() as d:
            assert stopped_at(
                d, at, [at_work("test-fixer")] if at == "sweep" else (),
                prep=lambda loop: loop.gate_at.update({1: gone()})) == 130
            sh(d.app, "checkout", "-q", "-b", "mine")
            local_commit(d.app, "src/mine.py")
            on = []

            def sees(loop, d=d, on=on):
                on.append(sh(d.app, "branch", "--show-current"))

            assert resumed(
                d, [*([fixer("clean", "in_slice", commits_all(d.app))]
                      if at == "sweep" else []), *rest(at)],
                prep=lambda loop, sees=sees: loop.gate_at.update({1: sees}),
                **({"sweep_reds": {SUITE}} if at == "sweep" else {})
            ) == 0 and not d.r.script
            assert on == ["main"]
            assert real_log(d.app, "origin/main") == [
                *(["session: src/fix.py"] if at == "sweep" else []),
                "local: src/slice.py", "init"]
            assert real_log(d.app, "mine") == [
                "local: src/mine.py", "local: src/slice.py", "init"]
            assert put_asides(d.slice_dir) == ([], [])


def test_a_checkout_left_on_an_older_commit_loses_none_of_the_slices():
    """A look at one, over a stop before the test-fixer had a session: its round
    was counted from there, and its `issues` set the base back to that."""
    with the_run() as d:
        assert stopped_at(d, "sweep", prep=cut("run_kc_session")) == 130
        sh(d.app, "checkout", "-q", "--detach", "main~1")
        assert resumed(d, [fixer("issues", "unplaced"), *rest("sweep")],
                       sweep_reds={SUITE}) == 0 and not d.r.script
        assert real_log(d.app, "origin/main") == ["local: src/slice.py",
                                                  "init"]
        assert sh(d.app, "branch", "--show-current") == "main"
        assert put_asides(d.slice_dir) == ([], [])


def test_a_commit_on_a_detached_head_over_a_stop_has_a_branch():
    """On none, it was gone with the next checkout and nobody was told."""
    with the_run() as d:
        assert d.runs([at_work("doc-writer")], at="docs") == 130
        sh(d.app, "checkout", "-q", "--detach")
        sha = local_commit(d.app, "src/by_hand.py")
        assert resumed(d, [(*V["doc_done"], commits_all(d.app, "docs/app.md")),
                           V["test_clean"]]) == 0 and not d.r.script
        assert real_log(d.app, "origin/main") == [
            "session: docs/app.md", "local: src/slice.py", "init"]
        [row], [event] = put_asides(d.slice_dir)
        assert d.head(d.app, row["branch"]) == sha
        assert row["branch"] in "\n".join(event["body"])
        assert close_out_routes.route(event)[0] == "operator:risk"


def test_what_puts_a_blocked_fixer_right_over_the_gates_second_run_stays():
    """The gate runs again while the round stands open on record, and stopped
    there. The resume took the round back once more: the commit that lets the
    gate through was off the base, and an edit was thrown away (blocking 1 of
    the review of W6b)."""
    for ends in ("timeout", gone(), gone(killed=True)):
        with the_run() as d:
            past = ends == "timeout"
            assert stopped_at(
                d, "delivery", [fixer("blocked")],
                delivery_gates=[False, *(["timeout"] if past else [])],
                prep=lambda loop, at=({} if past else {2: ends}):
                    loop.gate_at.update(at)) == (3 if past else 130)
            local_commit(d.app, "src/by_hand.py")
            assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
            assert real_log(d.app, "origin/main") == [
                "local: src/by_hand.py", "local: src/slice.py", "init"]
            assert put_asides(d.slice_dir) == ([], [])
            # the green is that commit's, and no second look at the red
            assert not entries(d, "was blocked on")

    # behind that run's green, which is not made again and has its event
    with the_run() as d:
        assert stopped_at(d, "delivery", [fixer("blocked")],
                          delivery_gates=[False, True],
                          prep=cut("_mark_fixer_row", killed=True)) == 130
        (d.app / "src" / "slice.py").write_text("by hand\n")
        assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
        is_aside_alone(d, d.app, "by hand")
        assert len(entries(d, "was blocked on")) == 1
    # also where a commit moved the tree since: the resume ended on it
    for killed in (True, False):
        with the_run() as d:
            assert stopped_at(d, "delivery", [fixer("blocked")],
                              delivery_gates=[False, True],
                              prep=cut("_mark_fixer_row", killed=killed)) == 130
            local_commit(d.app, "src/by_hand.py")
            assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
            assert real_log(d.app, "origin/main")[0] == \
                "local: src/by_hand.py"
            assert len(entries(d, "was blocked on")) == 1


def test_a_stop_in_the_fixes_pass_is_looked_over_in_its_test_fixers_round():
    """The round was finished over whatever lay on the pass's branch by then: a
    commit was taken back with it, and an edit thrown away. What a person left
    there stops the pass, at each command until they put it away, and after a
    kill, where nobody can tell whose it is, the session is told where it
    went."""
    ends = {"script": [fixer("issues", "in_slice")], "delivery_gates": [False]}
    for left in ("a commit", "an edit", "an edit, killed"):
        with fixing(delivery_gates=[False] * 2) as p:
            root, killed = p.repos[APP], left.endswith("killed")
            for _ in range(2):      # as the last driver left it, not the first
                p.ends_at(130, prep=cut_short())
            if left == "a commit":
                local_commit(root, "src/by_hand.py")
            else:
                (root / "b.txt").write_text("by hand\n")
            if killed:
                forgets(p)
            if left == "an edit":
                for _ in range(2):
                    assert str(root) in p.stops(3, "blocked")["details"]
                    assert (root / "b.txt").read_text() == "by hand\n"
                sh(root, "stash", "-q")
            if left == "a commit":      # the gate is green on it
                assert p.delivers(**ends) == {"B1": "landed"}
                assert p.out(APP) == [fix("B1"), "local: src/by_hand.py"]
            else:
                assert p.delivers(**ends) == {"B1": "carded"}
                assert p.kept_on_its_branch(APP, fix("B1"))
            [prompt] = prompts(p.r, "test-fixer")
            assert (AS_LEFT in prompt) is not killed
            rows, _ = put_asides(p.slice_dir)
            assert len(rows) == killed
            for row in rows:
                assert "+by hand" in Path(row["patch"]).read_text()
                assert row["patch"] in prompt


def forgets(p):
    """The driver of the pass was killed: it took nothing down."""
    state = p.state
    del state["exit"]
    state.pop("stood", None)
    (p.slice_dir / "state.json").write_text(json.dumps(state))


def test_the_fixes_passs_branch_gets_no_text_back_that_was_taken_out_of_it():
    """Its test-fixer's round was taken back to the old commit of the fix."""
    for killed in (False, True):
        with fixing(delivery_gates=[False] * 2) as p:
            p.ends_at(130, prep=cut_short(testkit_delivery.fixes()))
            amended_below(p.repos[APP], path="a.txt")
            if killed:
                forgets(p)
            # the gate is green on what they made of it
            assert p.delivers(script=[fixer("issues", "in_slice")]) \
                == {"B1": "landed"}
            assert p.out(APP) == [fix("B1")]
            assert sh(p.repos[APP], "show", "origin/main:a.txt") \
                == "taken out by hand"


def test_an_edit_there_as_the_pass_stopped_with_no_session_open_stops_it():
    def edits_and_ends(loop):
        def spawn(*_, **kw):
            (loop.repo_root / "b.txt").write_text("by hand\n")
            raise KeyboardInterrupt
        loop._spawn = spawn

    with fixing(delivery_gates=[False] * 2) as p:
        p.ends_at(130, prep=edits_and_ends)
        for _ in range(2):
            assert "uncommitted changes" in p.stops(3, "blocked")["details"]
            assert (p.repos[APP] / "b.txt").read_text() == "by hand\n"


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
