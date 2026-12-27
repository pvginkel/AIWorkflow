"""Tests for run_review_diffs.py: the diff files a slice review reads, and which of the run's own
commits it is handed.
"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from plan_phases import parse_plan  # noqa: E402
from run_prompts import REVIEW_EMPTY_ROW, REVIEW_OWN_COMMITS  # noqa: E402
from testkit_diffs import (  # noqa: E402
    LEDGER_SUMMARY,
    OWN,
    OWN_LINE,
    SECRET_PATH,
    SHA_D,
    UNREAD,
    assert_no_secret_on_disk,
    one_line_diff,
    own_commits,
    secret_change,
    secret_removal,
    unread_lines,
)
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import TREE, tree_is  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import SWEEP_RED, SelectingLoop, selecting_run  # noqa: E402
from testkit_script import sweep_fix  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    flat,
    load_state,
    make_slice,
    rc,
    reported,
    review_diff,
    reviews_of,
)
from testkit_verdicts import SHA_A, SHA_B, SHA_B2, SHA_C, bump_row, ledger  # noqa: E402

# -- the review set: a phase's work outside its Target (AIWF-37) ---------------
#
# Ansible slice 036 (Target: root) committed its work into thirteen
# /work/scratch clones, listed in a ledger beside the plan; its reviewer was
# handed root's empty range and a GREEN about a suite the phase never touched.

def review_set_slice(tmp, review="Review: ledger.md\n"):
    return make_slice(tmp, phases=[("1", "Migrate", PROJECT, False, review)])


def writes(path, text):
    """A script step's effect: the session wrote `text` to `path`."""
    def effect(loop):
        Path(path).write_text(text)
    return effect


def test_the_slice_review_reads_a_phases_ledger_commits_beside_its_range():
    """AIWF-37 and AIWF-290: the commits a phase's `Review:` file gained
    since the phase began are sections of the slice review's diff, each in
    its clone's file; a pair the file held before the phase is not the
    phase's. The sweep ran in no ledger clone, and the review is told so."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = review_set_slice(tmp)
        path = slice_dir / "ledger.md"
        a, b = Path(tmp) / "scratch" / "A", Path(tmp) / "scratch" / "B"
        a.mkdir(parents=True)
        b.mkdir(parents=True)
        path.write_text(ledger(("A", str(a), SHA_A)))
        mine = ledger(("A", str(a), SHA_A), ("B", str(b), SHA_B))
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], writes(path, mine)), V["review_signoff"],
            *TAIL], repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(a): str(a), str(b): str(b)}
        g.parents = {SHA_A: "a1" * 20, SHA_B: "b1" * 20}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["phases"]["1"]["review_set_start"] == [
            [str(a), SHA_A]]
        out = slice_dir / "review" / "diff_r1"
        assert sorted(f.name for f in out.glob("*.diff")) == [
            "B.diff", "repo.diff"]
        assert (out / "B.diff").read_text().startswith(
            f"{b} — P1, ledger ledger.md: git diff b1b1b1b1b1b1.."
            f"{SHA_B[:12]}\n\n{g.stat}\n\n")
        assert (out / "repo.diff").read_text().startswith(
            f"{repo} — P1: git diff base123..abc123\n")
        prompt = reviews_of(r)[0]
        flat = " ".join(prompt.split())
        assert (f"- {b}: {out / 'B.diff'} (P1, ledger ledger.md: "
                f"{LEDGER_SUMMARY})") in prompt
        assert SHA_A[:12] not in prompt
        assert f"the driver ran no suite in {b}, so their test state" in flat
        assert "\n\n\n" not in prompt


def test_a_phase_that_changed_nothing_the_driver_can_diff_is_named():
    """An Ansible phase's work once sat in thirteen scratch clones while its
    Target's range was empty: a phase with no diff and no ledger commit is a
    row the review is asked to settle."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = reviews_of(r)[0]
        assert REVIEW_EMPTY_ROW.format(
            phase_id="1", target=PROJECT) in prompt
        assert not list((slice_dir / "review" / "diff_r1").glob("*.diff"))
        assert "ran no suite in" not in prompt


def test_a_ledger_line_the_slice_review_cannot_diff_is_a_row_and_in_no_file():
    """Slice 055's shape (AIWF-62): a bump row naming its parent after the
    phase's commit is no pair, and a clone that is no checkout cannot be
    diffed; each is a row for the reviewer to settle."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = review_set_slice(tmp)
        path = slice_dir / "ledger.md"
        mine = (ledger(("A", "/work/scratch/A", SHA_A))
                + bump_row("/work/scratch/B", SHA_B, SHA_B2))
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], writes(path, mine)), V["review_signoff"],
            *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = " ".join(reviews_of(r)[0].split())
        assert (f"- P1: /work/scratch/A {SHA_A} in ledger.md — not a git "
                "checkout, so its changes are not in the files above") in prompt
        assert (f"- P1: ledger.md names more than one commit for "
                f"/work/scratch/B on one line ({SHA_B}, {SHA_B2}) — the "
                "driver cannot tell which is the phase's") in prompt
        assert "A row naming a commit of a phase's, or a `Review:` line, the " \
            "driver could not diff is yours to settle" in prompt
        log = (slice_dir / "log.txt").read_text()
        assert ("slice review: P1 ledger ledger.md names more than one commit "
                "for /work/scratch/B on one line") in log


# -- Secret data, and the paths never to print --------------------------------

def test_a_review_range_with_secret_data_is_handed_over_redacted():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
        r.fake_git.stat = (f" {SECRET_PATH} | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = diff
        r.fake_git.blobs = {("base123", SECRET_PATH): old,
                            ("abc123", SECRET_PATH): new}
        assert run_to_exit(r) == 0
        path = slice_dir / "review" / "diff_r1" / "repo.diff"
        text = path.read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n\n"
                               f" {SECRET_PATH} | 2 +-\n")
        # the section heading git took from the file is dropped
        assert text.splitlines()[-7:] == [
            "@@ -4,5 +4,5 @@", "   name: ca-key", " type: Opaque", " data:",
            "-[Secret ca-key: 1 data line]", "+[Secret ca-key: 1 data line]",
            " [Secret ca-key: 1 data line]"]
        assert_no_secret_on_disk(slice_dir)
        prompt = reviews_of(r)[0]
        assert f"- {repo}: {path} (P1: 1 file changed" in prompt
        assert "`[Secret <name>: N data lines]` stub:\n\n" in prompt
        assert "never to print" not in prompt
        assert (f"slice review 1: P1 in {repo} — 3 Secret data line(s) "
                "stubbed") in (slice_dir / "log.txt").read_text()


def test_never_print_paths_are_parsed_held_out_and_given_the_safe_shape():
    phases, errors = parse_plan(
        "### P1 — Keys\n\n**Target:** app\n"
        "**Never print:** `secrets/ca.yaml`, keys/x.pem\n"
        "Never print: later.yaml\n\n"
        "### P2 — None\n\nTarget: app\n")
    assert not errors
    assert [p.never_print for p in phases] == [
        ["secrets/ca.yaml", "keys/x.pem"], None]
    spec = ("--", ".", ":(exclude)secrets/ca.yaml", ":(exclude)keys/x.pem")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[(
            "1", "Keys", PROJECT, False,
            "Never print: secrets/ca.yaml, `keys/x.pem`\n")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00",
                                       path="deploy/app.yaml")
        r.fake_git.stat = (" deploy/app.yaml | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diffs = [diff]
        r.fake_git.blobs = {("base123", "deploy/app.yaml"): old,
                            ("abc123", "deploy/app.yaml"): new}
        assert run_to_exit(r) == 0
        prompt = reviews_of(r)[0]
        flat = " ".join(prompt.split())
        assert ("stub, and these paths, which plan.md marks never to print, "
                "held out of it: `secrets/ca.yaml`, `keys/x.pem`.") in flat
        assert ("with `-- . ':(exclude)secrets/ca.yaml' "
                "':(exclude)keys/x.pem'` in place of `-- <path>`") in flat
        calls = [c for _, c in r.fake_git.calls]
        assert ("diff", "--stat=100", "base123..abc123", *spec) in calls
        assert ("diff", "base123..abc123", *spec) in calls
        assert_no_secret_on_disk(slice_dir)


def test_a_review_range_it_cannot_redact_bails_before_the_reviewer():
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    for blobs, why in (({("base123", SECRET_PATH): flow},
                        f"{SECRET_PATH} (old side), line 5"),
                       ({}, f"{SECRET_PATH} (old side): the blob at base123 "
                            "could not be read")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], repo_root=repo)
            r.fake_git.stat = (f" {SECRET_PATH} | 5 -----\n"
                               " 1 file changed, 5 deletions(-)")
            r.fake_git.diff = secret_removal(flow)
            r.fake_git.blobs = blobs
            assert run_to_exit(r) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "redaction" and bail["phase"] == "1"
            assert bail["question"] is False
            assert why in bail["details"]
            assert (f"in base123..abc123 of {repo}; the driver hands no agent "
                    "a diff it could not redact") in bail["details"]
            assert [s[0] for s in r.spawned] == ["code-writer"]
            assert not list((slice_dir / "review").rglob("*.diff"))
            assert_no_secret_on_disk(slice_dir)


# -- the run's own commits in the slice review's diff --------------------------
#
# No phase's range carries what an acceptance round or a sweep's test-fixer
# commits on a base branch, and the slice review read the phases' ranges alone.
# The fixer's on a sweep's red comes before the first review and changes what a
# test asserts. A review's files now close as the doc phase's do, with those of
# these commits no earlier review was handed.

def rounds_commit(loop, *shas):
    """The fake git of a run whose rounds report `shas` in its repo: each a
    commit with a parent, and every diff the one line."""
    g = loop.fake_git
    g.toplevels[str(loop.repo_root)] = str(loop.repo_root)
    g.parents.update({sha: sha[:2] * 20 for sha in shas})
    g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
    g.diff = one_line_diff("a.py")


def agent_round(outcome, commits, *effect):
    """An acceptance round that reports `commits`."""
    return ("test-agent", {"outcome": outcome, "summary": "one gap",
                           "commits": commits}, *effect)


def handed(slice_dir):
    """The run's own commits on the review's record: (review, repo, sha)."""
    return [(rec["review"], rec["repo"], rec["sha"])
            for rec in load_state(slice_dir)["review"].get("own_commits", [])]


def test_the_first_review_reads_what_the_sweeps_fixer_committed():
    """The fixer's commit on the first sweep's red is on the base before any
    review: the first review's file closes with it as the doc phase's does,
    its row and one sentence name it, and the record says it was handed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(SHA_A), V["review_signoff"],
                  *TAIL], suites=SWEEP_RED,
            setup=lambda loop: rounds_commit(loop, SHA_A))
        assert code == 0 and not r.script
        repo, g = r.repo_root, r.fake_git
        text = review_diff(slice_dir, 1)
        closing = own_commits(repo, (
            SHA_A, "the test-fixer on a full test run's red (r1)", g.stat, g.diff))
        assert text == (f"{repo} — P1: git diff base123..abc123\n\n{g.stat}"
                        f"\n\n{g.diff}\n\n{closing}")
        assert (slice_dir / "doc_phase" / "repo.diff").read_text() == text
        [prompt] = reviews_of(r)
        path = slice_dir / "review" / "diff_r1" / "repo.diff"
        assert (f"\n\n- {repo}: {path} (P1: {LEDGER_SUMMARY}; test-fixer r1 "
                f"{SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                f"{REVIEW_OWN_COMMITS}\n"
                "Read the diff from those files") in prompt
        assert "\n\n\n" not in prompt
        assert handed(slice_dir) == [(1, str(repo), SHA_A)]
        assert unread_lines(slice_dir) == []


def test_a_later_review_is_handed_only_the_commits_no_earlier_one_was():
    """A review of fix phases gets none of what the first one had, and one
    of a phase the acceptance round appended gets that round's commit alone.
    The commits after the last review start no review: one line names them once
    Acceptance is over. The doc phase's runs are handed them likewise,
    each round's once."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(SHA_A), V["review_issues"],
                  V["exec_done"], V["review_signoff"], V["doc_done"],
                  agent_round("findings", reported(repo, SHA_B),
                              append_phase("3", "More")),
                  V["exec_done"], V["review_signoff"], V["doc_done"],
                  agent_round("clean", reported(repo, SHA_C, SHA_D))],
            suites=SWEEP_RED,
            setup=lambda loop: rounds_commit(loop, SHA_A, SHA_B, SHA_C,
                                             SHA_D))
        assert code == 0 and not r.script
        texts = [review_diff(slice_dir, n) for n in (1, 2, 3)]
        assert [[sha for sha in (SHA_A, SHA_B, SHA_C, SHA_D)
                 if f"commit {sha[:12]}, made by" in text]
                for text in texts] == [[SHA_A], [], [SHA_B]]
        assert [OWN in text for text in texts] == [True, False, True]
        assert [OWN_LINE in flat(prompt) for prompt in reviews_of(r)] == [
            True, False, True]
        assert handed(slice_dir) == [(1, str(repo), SHA_A),
                                     (3, str(repo), SHA_B)]
        assert unread_lines(slice_dir) == [
            f"{UNREAD} the run made after the phases it reviewed: acceptance "
            f"r2: {repo} {SHA_C}; acceptance r2: {repo} {SHA_D}"]
        docs = slice_dir / "doc_phase"
        assert [[sha for sha in (SHA_A, SHA_B, SHA_C, SHA_D)
                 if f"commit {sha[:12]}, made by" in path.read_text()]
                for path in (docs / "repo.diff", docs / "r2" / "repo.diff")] \
            == [[SHA_A], [SHA_B]]


def test_a_review_dispatched_again_is_handed_the_same_commits():
    """A review that answered `blocked`, and one its run was killed in, are
    dispatched again under their number by the resume, with the commits the
    first dispatch was handed — on record once."""
    def killed(loop):
        raise KeyboardInterrupt

    for step, code in (
            (("code-reviewer", {"outcome": "blocked", "summary": "stuck"}), 3),
            ((*V["review_signoff"], killed), 130)):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stderr(io.StringIO()):
                slice_dir, r, stopped = selecting_run(
                    tmp, [V["exec_done"], sweep_fix(SHA_A), step],
                    suites=SWEEP_RED,
                    setup=lambda loop: rounds_commit(loop, SHA_A))
            assert stopped == code
            repo, first = r.repo_root, review_diff(slice_dir, 1)
            assert f"commit {SHA_A[:12]}, made by" in first
            assert handed(slice_dir) == [(1, str(repo), SHA_A)]
            shutil.rmtree(slice_dir / "review" / "diff_r1")
            r = SelectingLoop(slice_dir, [V["review_signoff"], *TAIL],
                              repo_root=repo, resume=True)
            rounds_commit(r, SHA_A)
            r.fake_git.head = "fixer1"
            with tree_is(TREE):
                assert run_to_exit(r) == 0 and not r.script
            assert review_diff(slice_dir, 1) == first
            [prompt] = reviews_of(r)
            assert f"; test-fixer r1 {SHA_A[:12]}: " in prompt
            assert OWN_LINE in flat(prompt)
            assert handed(slice_dir) == [(1, str(repo), SHA_A)]
            assert unread_lines(slice_dir) == []


def test_a_repo_with_the_rounds_commits_alone_gets_a_file_and_a_lost_one_a_row():
    """An acceptance round commits in the spec repo, which no phase targets:
    its file holds the closing section alone, `slices/` held out. A commit the
    repo lacks, a path that is no checkout and an entry that names no commit
    are a row each, logged under the review; the two that name one are handed
    with their row and not named to the next review."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs, gone = (Path(tmp) / "specs").resolve(), Path(tmp) / "gone"
        lost = [*reported(repo, SHA_B), *reported(gone, SHA_C)]
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", [*lost, "abc", *reported(specs, SHA_A)],
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", [], append_phase("3", "Third")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        g = r.fake_git
        rounds_commit(r, SHA_A)
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        assert run_to_exit(r) == 0 and not r.script
        out = slice_dir / "review" / "diff_r2"
        assert sorted(f.name for f in out.glob("*.diff")) == [
            "repo.diff", "specs.diff"]
        assert review_diff(slice_dir, 2, "specs") == own_commits(specs, (
            SHA_A, "the test agent (acceptance r1)", g.stat, g.diff))
        assert ("diff", f"{'96' * 20}..{SHA_A}", "--", ".",
                ":(exclude)slices") in [c for _, c in g.calls]
        first, second, third = reviews_of(r)
        tail = "so its changes are not in the files above\n"
        assert (f"- {repo}: {out / 'repo.diff'} (P2: {LEDGER_SUMMARY})\n"
                f"- {specs}: {out / 'specs.diff'} (acceptance r1 {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n"
                f"- acceptance r1: {repo} {SHA_B} — no such commit there, {tail}"
                f"- acceptance r1: {gone} {SHA_C} — not a git checkout, {tail}"
                "- acceptance r1: \"abc\" — unreadable: not a repo's path and a "
                f"commit's sha, {tail}{REVIEW_OWN_COMMITS}") in second
        for sha in (SHA_A, SHA_B, SHA_C):
            assert sha[:12] not in first and sha[:12] not in third
        assert handed(slice_dir) == [
            (2, str(repo), SHA_B), (2, str(gone), SHA_C),
            (2, str(specs), SHA_A)]
        log = (slice_dir / "log.txt").read_text()
        assert (f"slice review 2: acceptance r1: {gone} {SHA_C} — not a git "
                "checkout; its changes are not in the diff files\n") in log
        assert unread_lines(slice_dir) == []


def test_a_landed_phases_never_print_paths_are_out_of_the_closing_section():
    """P1's `Never print:` line, reviewed before the acceptance round
    committed, holds its paths out of that commit's block, and the second
    review's dispatch names them; P2's own section is as it was."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Keys", PROJECT, False, "Never print: keys/x.pem\n")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", reported(repo, SHA_A),
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        rounds_commit(r, SHA_A)
        assert run_to_exit(r) == 0 and not r.script
        first, second = reviews_of(r)
        for prompt in (first, second):
            assert ("which plan.md marks never to print, held out of it: "
                    "`keys/x.pem`.") in flat(prompt)
            assert "with `-- . ':(exclude)keys/x.pem'` in place" \
                in flat(prompt)
        calls = [c for _, c in r.fake_git.calls if c[0] == "diff"]
        mine = [c for c in calls if f"{'96' * 20}..{SHA_A}" in c]
        # a stat and a diff for the review, and for the doc phase
        assert len(mine) == 4
        assert all(c[-3:] == ("--", ".", ":(exclude)keys/x.pem") for c in mine)
        assert ("diff", "base123..abc123") in calls


def test_the_rounds_commits_reach_the_reviewer_redacted_or_not_at_all():
    """A Secret's data in an acceptance round's commit is stubbed over the
    commit and its parent. One the redactor cannot redact stops the run before
    the reviewer, the repo's file unwritten and nothing on record as handed."""
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    changed, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
    parent = "96" * 20
    for diff, blobs in (
            (changed, {(parent, SECRET_PATH): old, (SHA_A, SECRET_PATH): new}),
            (secret_removal(flow), {(parent, SECRET_PATH): flow})):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], V["doc_done"],
                agent_round("findings", reported(repo, SHA_A),
                            append_phase("2", "Second")),
                V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
            rounds_commit(r, SHA_A)
            # P1 to its review and to the docs; P2 and the acceptance round's
            # commit to the review of theirs
            r.fake_git.diffs = [*[one_line_diff("a.py")] * 3, diff]
            r.fake_git.blobs = blobs
            code = run_to_exit(r)
            assert_no_secret_on_disk(slice_dir)
            log = (slice_dir / "log.txt").read_text()
            if diff is changed:
                assert code == 0
                assert review_diff(slice_dir, 2).splitlines()[-3:] == [
                    "-[Secret ca-key: 1 data line]",
                    "+[Secret ca-key: 1 data line]",
                    " [Secret ca-key: 1 data line]"]
                assert (f"slice review 2: the slice's own commits in {repo} — "
                        "3 Secret data line(s) stubbed\n") in log
                continue
            assert code == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("redaction", None)
            assert f"in {parent}..{SHA_A} of {repo}; the driver" \
                in bail["details"]
            assert len(reviews_of(r)) == 1
            assert not (slice_dir / "review" / "diff_r2" / "repo.diff").exists()
            assert handed(slice_dir) == []


def test_a_review_leaves_a_commit_it_reads_elsewhere_to_that_section():
    """A commit P1's range carries was read with P1, and one P1's ledger
    lists is in its ledger section: neither gets a block, a sentence or a
    line at the run's end, and the ledger's is on record."""
    with tempfile.TemporaryDirectory() as tmp:
        listed = Path(tmp) / "specs/slices/074_test_slice/ledger.md"
        slice_dir, repo = review_set_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], writes(listed, ledger(("App", str(repo),
                                                     SHA_A)))),
            V["review_signoff"], V["doc_done"],
            agent_round("findings", reported(repo, SHA_C),
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        g = r.fake_git
        rounds_commit(r, SHA_A, SHA_C)
        dispatch = r._dispatch_review

        def as_dispatched(rv, n, *args):
            if n == 1:      # a round reported what P1's ledger lists
                r.state["base_dispatches"] = [
                    {"role": "test-fixer", "round": 1, "as": "clean",
                     "commits": reported(repo, SHA_A)}]
            else:           # P2 landed on P1's head
                r.state["phases"]["2"]["landed"].update(base="abc123",
                                                        head="def456")
            return dispatch(rv, n, *args)

        r._dispatch_review = as_dispatched
        # P1's range alone carries SHA_C
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        assert run_to_exit(r) == 0 and not r.script
        text = review_diff(slice_dir, 1)
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123",
            f"{repo} — P1, ledger ledger.md: git diff {'96' * 6}.."
            f"{SHA_A[:12]}"]
        assert OWN not in review_diff(slice_dir, 2)
        assert not [p for p in reviews_of(r) if OWN_LINE in flat(p)]
        assert handed(slice_dir) == [(1, str(repo), SHA_A)]
        assert unread_lines(slice_dir) == []


def test_a_run_whose_rounds_made_no_such_commit_is_as_it_was():
    """A commit to the spec repo's `slices/` tree alone comes out empty, and
    an acceptance round that reported no list names none: no section,
    no sentence, no row, no key and no line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", reported(specs, SHA_A),
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("3", "Third")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        rounds_commit(r, SHA_A)
        r.fake_git.stats = {f"{'96' * 20}..{SHA_A}": ""}
        assert run_to_exit(r) == 0 and not r.script
        for n, prompt in enumerate(reviews_of(r), 1):
            out = slice_dir / "review" / f"diff_r{n}"
            assert [f.name for f in out.glob("*.diff")] == ["repo.diff"]
            assert OWN not in review_diff(slice_dir, n)
            assert (f"\n\n- {repo}: {out / 'repo.diff'} (P{n}: "
                    f"{LEDGER_SUMMARY})\n\nRead the diff from") in prompt
        assert set(load_state(slice_dir)["review"]) == {
            "runs", "cycle", "round", "reviewed", "fix_phases", "unfunded",
            "question"}
        assert unread_lines(slice_dir) == []


def test_the_unread_commits_are_named_once_with_or_without_a_doc_phase():
    """In one line, once Acceptance is over, whatever stopped the run
    before that."""
    for config, docs in ((rc(doc=False), []), (None, [V["doc_done"]])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], *docs,
                agent_round("blocked", reported(repo, SHA_A))],
                repo_root=repo)
            rounds_commit(r, SHA_A, SHA_B)
            assert run_to_exit(r) == 3 and not r.script
            assert unread_lines(slice_dir) == []
            r = ScriptedLoop(slice_dir, [
                agent_round("clean", reported(repo, SHA_B))],
                resume=True, repo_root=repo)
            rounds_commit(r, SHA_A, SHA_B)
            assert run_to_exit(r) == 0
            assert unread_lines(slice_dir) == [
                f"{UNREAD} the run made after the phases it reviewed: "
                f"acceptance r1: {repo} {SHA_A}; acceptance r2: {repo} {SHA_B}"]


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
