"""Tests for history_rewrite — a finding of the slice review taken out of the
commit that has it, on the operator's answer, and the run that goes on over
the rewritten history. Git is real; the sessions are test_run_loop.py's.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_history_rewrite.py` or via
pytest.
"""

import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import history_rewrite  # noqa: E402
import test_run_loop as t  # noqa: E402
from test_delivery import conf, door, prompts  # noqa: E402
from test_run_loop import V, sh  # noqa: E402

PRIVATE = "what the invented customer wrote"
LEAK = {"id": "F1", "target": t.PROJECT, "severity": "Blocker",
        "impact": "blocking", "category": "functional",
        "anchor": "contradiction", "summary": "notes.md quotes a private chat"}
BUG = dict(LEAK, id="F2", anchor="failing-test", summary="the row is lost")


def write(repo, path, text):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    sh(repo, "add", path)


def leaks(d):
    """Phase 1 as it landed: a commit that carries the private text, in a
    file and in its message, and one after it."""
    base = d.head(d.app)
    write(d.app, "notes.md", f"{PRIVATE}\n")
    write(d.app, "src/slice.py", "ONE = 1\n")
    sh(d.app, "commit", "-qm", f"The slice's code, after {PRIVATE!r}")
    write(d.app, "src/more.py", "TWO = 2\n")
    sh(d.app, "commit", "-qm", "More of it")
    d.r.state["phases"]["1"]["landed"] = {
        "root": str(d.app), "base": base, "head": d.head(d.app)}
    d.r.state["gate_sweep"]["commits"][str(d.app)] = d.head(d.app)
    d.r.state["review"] = {
        "runs": 0, "cycle": 0, "round": 0, "reviewed": [], "fix_phases": {},
        "unfunded": [], "question": None}
    d.r._save_state()


def take_out(d):
    """By hand, as the session does it: the first commit with an example of
    its own in place of the text, and the second on top of it."""
    first, last = sh(d.app, "rev-parse", "main~1", "main").split()
    sh(d.app, "checkout", "-q", "--detach", f"{first}~1")
    sh(d.app, "cherry-pick", first)
    write(d.app, "notes.md", "an example\n")
    sh(d.app, "commit", "-q", "--amend", "-m", "The slice's code")
    sh(d.app, "cherry-pick", last)
    sh(d.app, "checkout", "-q", "-B", "main")


def rules(d, *rulings):
    plan = d.slice_dir / "plan.md"
    plan.write_text(plan.read_text().replace(
        "## Phases\n", "## Driver rulings\n\n" + "".join(
            f"- {ruling}\n" for ruling in rulings) + "\n## Phases\n"))
    sh(d.slice_dir, "add", "-A")
    sh(d.slice_dir, "commit", "-qm", "the operator's answer")


def asked(d, *findings):
    """The run up to the review's question, and its bail."""
    leaks(d)
    assert d.runs([t.reviewed(*findings, outcome="critical")],
                  at="review") == 4
    bail = json.loads((d.slice_dir / "bailout.json").read_text())
    assert bail["reason"] == "review_question"
    return bail


def handed(d, loop):
    """Every file the doc phase would write from, as text."""
    ds = {"run": 1, "phases": ["1"], "rounds": 0, "commits": [], "earlier": []}
    loop._write_doc_diffs(ds)
    return "".join(path.read_text()
                   for path in (d.slice_dir / "doc_phase").glob("*.diff"))


def test_what_was_taken_out_of_its_commit_gets_no_fix_phase():
    """No option of the stop took it out, and once the commits were rewritten
    by hand the resume funded a fix phase for it all the same (review of
    P1)."""
    with door(conf()) as d:
        asked(d, LEAK)
        assert PRIVATE in handed(d, d.r)
        first = d.head(d.app)
        take_out(d)
        rules(d, "rewrite R1 F1 — take it out")
        assert d.runs([V["test_clean"]], at="review") == 0
        assert not d.r.script and not prompts(d.r, "code-writer")
        assert "Resolve slice review" not in (
            d.slice_dir / "plan.md").read_text()
        state = t.load_state(d.slice_dir)
        assert state["review"]["question"] is None
        # it went out without the text, and nobody is handed the old commits
        assert d.out(d.app)
        assert PRIVATE not in sh(d.app, "log", "-p", "origin/main")
        landed = state["phases"]["1"]["landed"]
        assert landed["head"] == d.head(d.app) != first
        assert sh(d.app, "rev-list", "--count",
                  f"{landed['base']}..{landed['head']}") == "2"
        assert "ONE = 1" in handed(d, d.r) and PRIVATE not in handed(d, d.r)
        report = t.flat(t.entries_in_full(d.slice_dir))
        assert "Slice review 1's F1 was taken out of the history" in report
        assert "`- rewrite R1 F1 — take it out`" in report
        assert "findings unresolved" not in report


def test_what_else_the_review_asked_for_still_gets_its_fix_phase():
    with door(conf()) as d:
        asked(d, LEAK, BUG)
        take_out(d)
        rules(d, "rewrite R1 F1 — take it out")
        code = d.runs([(*V["exec_done"], lambda loop: t.local_commit(
            loop.repo_root, "src/fix.py")), V["review_signoff"],
            V["test_clean"]], at="review")
        assert code == 0 and not d.r.script
        [(_, fix)] = t.load_state(
            d.slice_dir)["review"]["fix_phases"].items()
        assert fix["ids"] == ["F2"]


def test_a_commit_outside_a_target_follows_the_rewrite_too():
    """What its phase reported is what the review and the docs are handed."""
    with door(conf()) as d:
        leaks(d)
        phase = d.r.state["phases"]["1"]
        old = sh(d.app, "rev-parse", "main~1")
        phase["outside_commits"] = [{"repo": str(d.app), "sha": old}]
        d.r.state["phases"]["2"] = {
            "status": "merged", "target": "../Deploy",
            "outside_commits": phase.pop("outside_commits")}
        d.r._save_state()
        asked_on = history_rewrite.heads(d.r)
        take_out(d)
        history_rewrite.follow(d.r, asked_on)
        [made] = d.r.state["phases"]["2"]["outside_commits"]
        assert made["sha"] == sh(d.app, "rev-parse", "main~1") != old


def test_a_ruling_over_a_history_nobody_rewrote_stops_the_run():
    """The text would go out on the word that it is gone."""
    with door(conf()) as d:
        asked(d, LEAK)
        t.local_commit(d.app, "src/more.py")
        rules(d, "rewrite R1 F1 — take it out")
        assert d.runs([], at="review") == 3
        bail = json.loads((d.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "still holds the commits that review read" in bail["details"]
        assert not d.out(d.app)


def test_the_stop_offers_it_for_a_critical_alone():
    call = t.run_loop.review_call
    for verdict, n, offered in (
            ({"outcome": "critical", "findings": [LEAK]}, 1, True),
            ({"outcome": "issues", "findings": [LEAK]}, 3, False)):
        ask = t.run_loop.review_question_ask(
            1, n, call(n, verdict), "review/code_review_r1.md",
            critical=verdict["outcome"] == "critical")
        labels = [option["label"] for option in ask["options"]]
        assert labels == ["Fix once more", *(["Take it out"] if offered
                                             else []), "Go on",
                          "Stop the slice"]
        assert t.run_loop.asks.entry_problems(dict(ask, id="1")) == []


def test_a_rewrite_ruling_names_its_review_and_the_findings():
    text = ("## Driver rulings\n\n- rewrite R1 F1, `F3` — take both out\n"
            "- proceed R1 — the rest is fine\n- rewrite R2 — no finding\n")
    rulings, errors = t.parse_rulings(text)
    assert [(r.key, r.review, r.findings, r.why) for r in rulings] == [
        ("rewrite R1", 1, ("F1", "F3"), "take both out"),
        ("proceed R1", 1, (), "the rest is fine")]
    assert len(errors) == 1 and "`- rewrite R2 — no finding`" in errors[0]
    assert "`- rewrite R<n> <finding ids> — <why>`" in errors[0]


def test_what_the_rounds_reported_follows_and_a_lost_commit_goes_off_record():
    with door(conf()) as d:
        leaks(d)
        head, state = d.head(d.app), d.r.state
        state["base_dispatches"] = [{"role": "test-fixer", "round": 1,
                                     "commits": [{"repo": str(d.app),
                                                  "sha": head}]}]
        state["review"]["own_commits"] = [
            {"repo": str(d.app), "sha": head, "review": 1}]
        was = history_rewrite.heads(d.r)
        assert not history_rewrite.happened(d.r, was)
        start = state["phases"]["1"]["landed"]["base"]
        take_out(d)
        assert history_rewrite.happened(d.r, was)
        history_rewrite.follow(d.r, was)
        [made] = state["base_dispatches"][0]["commits"]
        assert made["sha"] == d.head(d.app)
        assert state["review"]["own_commits"][0]["sha"] == d.head(d.app)
        # made anew, with no date of the old ones: nobody can tell which it is
        was = history_rewrite.heads(d.r)
        sh(d.app, "reset", "-q", "--soft", start)
        sh(d.app, "commit", "-q", "--date", "2001-01-01T00:00:00Z", "-m", "one")
        history_rewrite.follow(d.r, was)
        assert "landed" not in state["phases"]["1"]
        assert state["base_dispatches"][0]["commits"] == []
        assert state["review"]["own_commits"] == []
        assert state["slice_starts"] == {str(d.app): start}


def test_a_commit_that_git_cannot_read_ends_no_resume():
    """A session named one that never was, or cleared what the old commits
    carried out of the clone with them: each resume stopped on git's error. The
    first keeps its row in the diff files, and what went off its range is off
    the record as after any rewrite."""
    for pruned in (False, True):
        with door(conf()) as d:
            leaks(d)
            gone = d.head(d.app)
            d.r.state["phases"]["1"]["outside_commits"] = [
                {"repo": str(d.app), "sha": "f" * 40},
                {"repo": str(d.app), "sha": ["a", "list"]}]
            was = history_rewrite.heads(d.r)
            take_out(d)
            if pruned:
                sh(d.app, "reflog", "expire", "--expire=now", "--all")
                sh(d.app, "gc", "-q", "--prune=now")
                assert not d.r.git_ok("cat-file", "-e", gone, root=d.app)
            history_rewrite.follow(d.r, was)
            phase = d.r.state["phases"]["1"]
            assert [made["sha"] for made in phase["outside_commits"]] == [
                "f" * 40, ["a", "list"]]
            assert ("landed" in phase) is not pruned


def test_a_shared_repo_keeps_its_record():
    with door(conf()) as d:
        leaks(d)
        d.r._is_shared = lambda root: Path(root) == d.app
        landed = dict(d.r.state["phases"]["1"]["landed"])
        was = history_rewrite.heads(d.r)
        take_out(d)
        history_rewrite.follow(d.r, was)
        assert d.r.state["phases"]["1"]["landed"] == landed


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
