"""Tests for history_rewrite.py: what becomes of the driver's record of a phase, of the docs and of
a test-fixer's round where their commits are not found again behind a rewrite. Git is real.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_history_rewrite_follow.py` or via
pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import history_rewrite  # noqa: E402
import owed  # noqa: E402
import slice_commits  # noqa: E402
from testkit_delivery import conf, door  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_history_rewrite import ASKS, LEAK, PRIVATE, handed, write  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import MIGRATIONS_RC, append_phase  # noqa: E402


def lands(d, pid, *files, root=None, target=PROJECT, theirs=False):
    """Phase `pid` merged in `root`, a commit a file, `{path: text}`, each a
    second of its own long ago. With `theirs` its branch took a commit of
    origin's in between."""
    root = root or d.app
    base, origin, held = d.head(root), None, d.r.state["phases"]
    for n, (path, text) in enumerate(files):
        write(root, path, text)
        sh(root, "commit", "-qm", f"P{pid}: {path}",
           "--date", f"2001-0{pid}-0{n + 1}T00:00:00Z")
        if theirs and not n:
            far = {d.app: d.app_far, d.deploy: d.deploy_far}[root]
            sh(far, "pull", "-q", "--rebase", "origin", "main")
            origin = pushed(far, f"src/theirs{pid}.py", "x = 1\n")
            sh(root, "fetch", "-q", "origin")
            sh(root, "merge", "-q", "--no-edit", "origin/main")
    if pid not in held:
        append_phase(pid, f"Phase {pid}", target)(d.r)
    held[pid] = {"status": "merged", "target": target, "landed": {
        "root": str(root), "base": base, "head": d.head(root),
        **({"origin": origin} if origin else {})}}


def pulls(d, root):
    far = {d.app: d.app_far, d.deploy: d.deploy_far}[root]
    sh(far, "pull", "-q", "--rebase", "origin", "main")
    pushed(far, "src/over_the_stop.py", "x = 2\n")
    sh(root, "pull", "-q", "--rebase", "origin", "main")


def squashes(d, root, onto="origin/main"):
    sh(root, "reset", "-q", "--soft", onto)
    sh(root, "commit", "-qm", "by hand: all in one")


def redates(d, root):
    sh(root, "rebase", "-q", "--ignore-date", "--force-rebase", "origin/main")


def squashes_the_last(d, root):
    squashes(d, root, "main~2")


def drops_the_last(d, root):
    sh(root, "reset", "-q", "--hard", "main~1")


def turns_round(d, root):
    """Each commit on top of the one that was above it."""
    shas = sh(root, "rev-list", "origin/main..main").split()
    sh(root, "reset", "-q", "--hard", "origin/main")
    for sha in shas:
        sh(root, "cherry-pick", sha)


def prunes(d, root):
    redates(d, root)
    sh(root, "reflog", "expire", "--expire=now", "--all")
    sh(root, "gc", "-q", "--prune=now")


def follows(d, does, root):
    """The record as the next driver finds it, behind what `does` did to the
    base over the stop: `over_a_stop.look`'s last step."""
    was = history_rewrite.heads(d.r)
    does(d, root)
    history_rewrite.over_a_stop(d.r, was)


def given(d, *subject):
    """What the review of the phases `subject` is handed, and what the docs
    are, each as text."""
    rows, *_ = d.r._write_review_diffs(7, list(subject))
    read = "".join(path.read_text() for path in
                   (d.slice_dir / "review" / "diff_r7").glob("*.diff"))
    return "\n".join(rows) + read, handed(d, d.r)


FIRST, SECOND, THIRD = (
    (f"src/{name}.py", f"{name.upper()} = 1\n") for name in ("a", "b", "c"))
MIGRATES = conf() + MIGRATIONS_RC


def test_no_rewrite_takes_a_phase_off_the_record():
    """Its range had no first and last any more, nothing took its place, and it
    went out with exit 0, read by no review. Each reader of a range has its
    commits as the base has them, and nothing of origin's."""
    for theirs, does, goes in (
            (True, pulls, ()), (False, squashes, ()), (False, redates, ()),
            (False, squashes_the_last, ()), (False, drops_the_last, (THIRD,)),
            (False, turns_round, ()), (False, prunes, ()), (True, prunes, ()),
            (True, squashes, ())):
        with door(MIGRATES, ahead=()) as d:
            start = d.head(d.app)
            lands(d, "1", FIRST, ("db/versions/1.py", "M = 1\n"), SECOND,
                  THIRD, theirs=theirs)
            d.r.state["phases"]["1"]["mended"] = [
                d.head(d.app, "main~1" if does is drops_the_last else "main")]
            follows(d, does, d.app)
            why = (does.__name__, theirs)
            assert slice_commits.unnamed(d.r, d.app, "main", start) == [], why
            for text in (*given(d, "1"), d.r._phase_digest("9")):
                for path, _ in (FIRST, SECOND, THIRD):
                    assert (path in text) is ((path, _) not in goes), why
                assert "theirs1.py" not in text, why
                assert "over_the_stop.py" not in text, why
            assert d.r._slice_migrations(d.app) == ["db/versions/1.py"], why
            assert d.r._slice_start(d.app) == start, why
            # by its old name, which a squash and a new date take away
            assert bool(owed._in_phases(d.r)) is (does in (
                pulls, drops_the_last, turns_round)), why
            assert set(slice_commits.shas(
                d.r, d.app, slice_commits.made(d.r, ["1"]))) == set(sh(
                    d.app, "rev-list", "--no-merges", "main",
                    "^origin/main").split()), why


def test_a_phase_whose_history_was_pulled_over_a_stop_is_reviewed():
    """A plain `git pull --rebase`, over the whole run."""
    with door(conf(), ahead=()) as d:
        lands(d, "1", FIRST, SECOND, theirs=True)
        d.r.state["review"] = {
            "runs": 0, "cycle": 0, "round": 0, "fix_phases": {}, "reviewed": [],
            "unfunded": [], "question": None}
        append_phase("2", "The chart has it", "../Deploy")(d.r)
        assert d.runs([ASKS], at="phases") == 4
        pulls(d, d.app)
        assert d.runs([(*V["exec_done"], lambda loop: local_commit(
            d.deploy, "values.yaml")), V["review_signoff"], V["test_clean"]],
            at="phases") == 0
        [read] = (d.slice_dir / "review").rglob("App.diff")
        assert "A = 1" in read.read_text() and "B = 1" in read.read_text()
        assert "theirs1.py" not in read.read_text() and d.out(d.app)


def test_what_was_taken_out_of_a_range_with_origins_commits_is_handed_to_nobody():
    """Kept as it was, the range had the reviewer read the text again."""
    for theirs in (True, False):
        with door(conf(), ahead=()) as d:
            lands(d, "1", ("notes.md", f"{PRIVATE}\n"), SECOND, theirs=theirs)
            second = d.head(d.app)

            def takes_out(d, root, second=second):
                sh(root, "reset", "-q", "--hard", "origin/main")
                write(root, "notes.md", "an example\n")
                sh(root, "commit", "-qm", "said another way")
                sh(root, "cherry-pick", second)

            follows(d, takes_out, d.app)
            for text in given(d, "1"):
                assert "an example" in text and "B = 1" in text
                assert PRIVATE not in text


def test_one_commit_made_of_two_phases_is_the_later_ones():
    """And holds out what either says is never to be printed, also where that was
    committed outside its Target: whose work is in it nobody can say."""
    secret = ("conf/keys.env", f"{PRIVATE}\n")
    for outside in (False, True):
        with door(conf(), ahead=()) as d:
            plan = d.slice_dir / "plan.md"
            plan.write_text(plan.read_text().replace(
                f"Target: {PROJECT}\n",
                f"Target: {PROJECT}\nNever print: conf/keys.env\n"))
            root = d.deploy if outside else d.app
            lands(d, "1", secret, root=root)
            phases = d.r.state["phases"]
            if outside:
                made = phases["1"].pop("landed")
                phases["1"]["outside_commits"] = [
                    {"repo": str(root), "sha": made["head"]}]
            lands(d, "2", SECOND, root=root,
                  target="../Deploy" if outside else PROJECT)
            follows(d, squashes, root)
            assert not phases["1"].get("outside_commits")
            assert phases["2"]["outside_commits"] == [
                {"repo": str(root), "sha": d.head(root), "unreported": True}]
            read, docs = given(d, "1", "2")
            for text in (read, docs):
                assert "B = 1" in text and PRIVATE not in text
            assert ("- P1: merged with no range on record (an earlier plugin "
                    "version, a resume past a crash at its merge, or its "
                    "commits rewritten by hand) — what came into the base and "
                    "no verdict names is in the files above") in read


def test_a_commit_outside_a_target_that_has_no_name_any_more_stays_on_record():
    """Its phase's, whose own range nobody touched."""
    with door(conf(), ahead=()) as d:
        lands(d, "1", FIRST)
        lands(d, "2", SECOND, root=d.deploy, target="../Deploy")
        phases = d.r.state["phases"]
        phases["1"]["outside_commits"] = [
            {"repo": str(d.deploy), "sha": phases.pop("2")["landed"]["head"]}]
        landed = dict(phases["1"]["landed"])
        follows(d, redates, d.deploy)
        assert phases["1"]["outside_commits"] == [
            {"repo": str(d.deploy), "sha": d.head(d.deploy), "unreported": True}]
        assert phases["1"]["landed"] == landed
        assert all("B = 1" in text for text in given(d, "1"))


def test_a_second_rewrite_has_what_the_first_put_down_follow():
    with door(conf(), ahead=()) as d:
        start = d.head(d.app)
        lands(d, "1", FIRST, SECOND, THIRD)
        for n, does in enumerate((squashes_the_last, pulls, squashes)):
            follows(d, does, d.app)
            there = sh(d.app, "rev-list", "--reverse", "main",
                       "^origin/main").split()
            assert [made["sha"] for made in d.r.state["phases"]["1"][
                "outside_commits"]] == there, n
            assert all("C = 1" in text for text in given(d, "1"))
        assert d.r._slice_start(d.app) == start


def test_a_commit_of_before_the_slice_is_not_taken_for_one_of_it():
    """The base held one that was on no origin. The rewrite moved it too, and the
    slice's start with it; where git has dropped the old one, nobody can tell, and
    it is read as well."""
    for does in (pulls, squashes_the_last, prunes):
        with door(conf(), ahead=()) as d:
            write(d.app, "older.py", "0\n")
            sh(d.app, "commit", "-qm", "older", "--date", "2000-01-01T00:00:00Z")
            was = d.head(d.app)
            lands(d, "1", FIRST, SECOND, THIRD)
            follows(d, does, d.app)
            older = sh(d.app, "log", "--format=%H", "--grep=^older$", "main")
            assert (older == was) is (does is squashes_the_last)
            start = d.r._slice_start(d.app)
            assert start == (older if does is not prunes else
                             d.head(d.app, "origin/main"))
            for text in given(d, "1"):
                assert "A = 1" in text and "C = 1" in text
                assert ("older.py" in text) is (does is prunes)


def test_with_nothing_lost_a_commit_made_by_hand_waits_for_the_next_phase():
    """It is a person's, and goes on record as any does. Here a commit of the
    slice's was reworded under it, which keeps its date."""
    with door(conf(), ahead=()) as d:
        lands(d, "1", FIRST, SECOND)

        def rewords(d, root):
            sh(root, "commit", "-q", "--amend", "-m", "in other words")
            local_commit(root, "src/by_hand.py")

        follows(d, rewords, d.app)
        assert "outside_commits" not in d.r.state["phases"]["1"]
        landed = d.r.state["phases"]["1"]["landed"]
        assert landed["head"] == d.head(d.app, "main~1")


def of_the_docs(d):
    """Behind phase 1, which is on origin: a test-fixer's commit and one of each
    of two runs of the docs, the first with the text in it."""
    lands(d, "1", FIRST)
    sh(d.app, "push", "-q", "origin", "main")
    lands(d, "2", ("fix.py", "1\n"), ("page.md", f"{PRIVATE}\n"),
          ("again.md", "x\n"))
    state = d.r.state
    del state["phases"]["2"]
    fix, page, again = ([{"repo": str(d.app), "sha": d.head(d.app, at)}]
                        for at in ("main~2", "main~1", "main"))
    state["base_dispatches"] = [
        {"role": "test-fixer", "round": 1, "commits": fix}]
    state["doc_phase"] = {
        "run": 2, "stage": "writer", "phases": ["1"], "rounds": 1,
        "commits": again, "earlier": [
            {"run": 1, "phases": ["1"], "rounds": 1, "commits": page}]}
    return state["base_dispatches"][0], state["doc_phase"]["earlier"][0], \
        state["doc_phase"]


def test_the_docs_own_commits_follow_a_rewrite():
    """They did not, and the second run of the docs was handed the one that the
    text had been taken out of."""
    with door(conf(), ahead=()) as d:
        records, last = of_the_docs(d), d.head(d.app)

        def takes_out(d, root):
            sh(root, "reset", "-q", "--hard", "main~1")
            write(root, "page.md", "an example\n")
            sh(root, "commit", "-q", "--amend", "-m", "the page")
            sh(root, "cherry-pick", last)

        follows(d, takes_out, d.app)
        now = sh(d.app, "rev-list", "--reverse", "main", "^origin/main").split()
        assert [[c["sha"] for c in rec["commits"]] for rec in records] == [
            [sha] for sha in now]
        assert f"{now[1][:12]} the page" in d.r._doc_again(records[2])


def test_what_becomes_of_a_rounds_commit_or_the_docs_stays_on_their_record():
    """No phase lost one, so none has it put down to it."""
    with door(conf(), ahead=()) as d:
        fixer, _, docs = of_the_docs(d)
        for rec, at in ((docs, "main"), (fixer, "main~2")):
            def redates_one(d, root, at=at):
                above = sh(root, "rev-list", "--reverse", f"{at}..main").split()
                sh(root, "reset", "-q", "--hard", at)
                sh(root, "commit", "-q", "--amend", "-m", f"{at}, anew",
                   "--date=now")
                for sha in above:
                    sh(root, "cherry-pick", sha)

            follows(d, redates_one, d.app)
            assert [c["sha"] for c in rec["commits"]] == [d.head(d.app, at)]
        assert "outside_commits" not in d.r.state["phases"]["1"]


def test_a_rewritten_phase_makes_no_other_repo_a_findings_own():
    """Its commits are on record as those outside a Target are, and its Target
    is where they stand all the same: a finding on App was taken out by any
    rewrite of Deploy."""
    with door(conf(), ahead=()) as d:
        lands(d, "1", FIRST)
        lands(d, "2", SECOND, root=d.deploy, target="../Deploy")
        follows(d, redates, d.deploy)
        assert "landed" not in d.r.state["phases"]["2"]
        assert d.r._finding_repos(LEAK, {"subject": ["1", "2"]}, {
            str(d.app): "", str(d.deploy): ""}) == [d.app]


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
